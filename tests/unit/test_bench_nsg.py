"""NSGB1 (#1484): an apply of the bench never removes the rules Glorfindel wrote in the subnet's NSG.

Glorfindel writes its blocks and its isolations into the bench subnet's NSG (`glorfindel-*`, priorities
100-999). The NSG declared its two rules inline, without `ignore_changes`: inline rules are
authoritative, so a `make celebrimbor-up` removed every rule absent from the file (51 blocks on 02/12),
silently for Terraform. Since NSGB1, `lifecycle { ignore_changes = [security_rule] }`: the bench's rules
are laid at the NSG's creation, then Terraform no longer compares nor writes back the list of rules. Read from the
files, no Azure, no Terraform needed (the CI's terraform-test job plans the same contract against a fake
azurerm, over an NSG Glorfindel wrote in: infra/terraform/tests/network_nsg.tftest.hcl):
  - the NSG ignores the changes of its list of rules, and of nothing else (its name, place and tags
    stay Terraform's);
  - the bench's two rules stay declared, an allow never in Glorfindel's range (the finding of 05/10: an
    allow at 100 passed before its denies);
  - no `azurerm_network_security_rule` of the module lands on this NSG: inline and separate rules on the
    same NSG overwrite each other (the provider's documentation);
  - the Terraform test exists, starts from an NSG Glorfindel wrote in, and plans the bench over it.
Mutants M9728-M9731 (scripts/mutants/NSGB1.py).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TF = ROOT / "infra/terraform"
NETWORK = TF / "network.tf"
TFTEST = TF / "tests/network_nsg.tftest.hcl"
FIXTURE = TF / "tests/fixtures/nsg_with_glorfindel/main.tf"

# Glorfindel's reserved range for its denies (docs/design/module-isolation-iac.md, docs/azure.md).
GLORFINDEL_RANGE = range(100, 1000)


def _strip_comments(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def _block(text: str, header: str) -> str:
    """The body of the first block whose header matches `header` (a regex ending before `{`)."""
    m = re.search(header + r"\s*\{", text)
    assert m, f"block {header!r} not found"
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[m.end():i - 1]


def _nsg() -> str:
    return _block(_strip_comments(NETWORK.read_text()), r'resource\s+"azurerm_network_security_group"\s+"celebrimbor"')


def _rules(body: str) -> list[dict]:
    rules = []
    for m in re.finditer(r"\bsecurity_rule\s*\{", body):
        inner = _block(body[m.start():], r"\bsecurity_rule")
        rules.append(dict(re.findall(r'^\s*(\w+)\s*=\s*"?([^"\n]*?)"?\s*$', inner, re.M)))
    return rules


def test_the_nsg_ignores_its_list_of_rules_and_nothing_else():
    lifecycle = _block(_nsg(), r"\blifecycle")
    m = re.search(r"ignore_changes\s*=\s*(\S[^\n]*)", lifecycle)
    assert m, "the bench's NSG must ignore the changes of its rules: an apply removes Glorfindel's otherwise"
    assert re.fullmatch(r"\[\s*security_rule\s*\]", m.group(1).strip()), (
        f"ignore_changes = {m.group(1).strip()}: the list of rules alone, its name, place and tags stay Terraform's")


def test_the_bench_rules_stay_declared_an_allow_never_in_glorfindels_range():
    rules = {r["name"]: r for r in _rules(_nsg())}
    assert set(rules) == {"allow-ssh", "deny-inbound-default"}, sorted(rules)
    assert rules["allow-ssh"]["access"] == "Allow" and int(rules["allow-ssh"]["priority"]) == 1000
    assert rules["deny-inbound-default"]["access"] == "Deny" and int(rules["deny-inbound-default"]["priority"]) == 4096
    for name, r in rules.items():
        if r["access"] == "Allow":
            assert int(r["priority"]) not in GLORFINDEL_RANGE, (
                f"{name}: an allow at {r['priority']} passes before Glorfindel's denies (100-999)")


def test_no_separate_rule_lands_on_the_bench_nsg():
    for tf in sorted(TF.glob("*.tf")):
        text = _strip_comments(tf.read_text())
        for m in re.finditer(r'resource\s+"azurerm_network_security_rule"\s+"(\w+)"', text):
            body = _block(text[m.start():], r'resource\s+"azurerm_network_security_rule"\s+"\w+"')
            assert "azurerm_network_security_group.celebrimbor" not in body, (
                f"{tf.name}: azurerm_network_security_rule.{m.group(1)} on the bench's NSG, whose rules are inline: "
                "the two overwrite each other")


def test_the_terraform_test_starts_from_an_nsg_glorfindel_wrote_in():
    fixture = _strip_comments(FIXTURE.read_text())
    names = [r["name"] for r in _rules(_block(fixture, r'resource\s+"azurerm_network_security_group"\s+"celebrimbor"'))]
    assert {"allow-ssh", "deny-inbound-default"} <= set(names)
    assert sum(n.startswith("glorfindel-") for n in names) >= 2, names
    test = _strip_comments(TFTEST.read_text())
    assert 'source = "./tests/fixtures/nsg_with_glorfindel"' in test
    runs = re.findall(r'run\s+"(\w+)"\s*\{', test)
    # The fixture's state, then the bench module planned over it (the same state_key): never applied,
    # vm.tf holds a local-exec (test_workflows.py).
    shared = [r for r in runs if 'state_key = "bench_in_place"' in _block(test, rf'run\s+"{r}"')]
    commands = [re.search(r"command\s*=\s*(\w+)", _block(test, rf'run\s+"{r}"')).group(1) for r in shared]
    assert commands == ["apply", "plan"], list(zip(shared, commands))
