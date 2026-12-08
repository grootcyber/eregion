"""CTR5 (#1375): the provider interface's contract, whole (docs/design/contrats-publics.md, §3.5; Q9.1).

- An adapter that implements only the interface passes the readiness, saying what it does not verify and
  what it does not follow — a reserve, never « ready ».
- An adapter of another major of the interface is refused.
- A `connector.<name>` the core reads, that the interface does not declare and the closed list out of the
  contract does not name, turns the reading of the core red.
- An example of CONTRIBUTING.md or of the README's guide (docs/guide/extending.md) that diverges from a signature turns red.

No Azure, no LLM: the sample adapter of tests/contracts/fournisseur/ touches no cloud.
"""
from __future__ import annotations

import ast
import inspect
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from glorfindel.providers import interface as itf
from tests.unit import contracts as ct

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "tests" / "contracts" / "fournisseur" / "echantillons" / "adaptateur_1_0.py"
VM = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-sample/providers/"
      "Microsoft.Compute/virtualMachines/vm-sample")


@pytest.fixture(scope="module")
def sample():
    return ct.load_module(SAMPLE)


def _bare(cls, **attrs):
    """An adapter built without its __init__ (no client, no cloud), its attributes set."""
    c = cls.__new__(cls)
    for k, v in attrs.items():
        setattr(c, k, v)
    return c


# ── the readiness, on an adapter of the interface only ───────────────────────────────────────────

def test_an_adapter_of_the_interface_only_passes_the_readiness_saying_what_it_does_not(sample):
    from glorfindel import readiness
    a = readiness.assess(VM, sample.SampleConnector(dry_run=False, read_only=False))
    codes = {r["code"]: r for r in a["reasons"]}
    assert a["verdict"] == "reserve", a                    # it runs, never « ready »
    assert {"provider_unverified", "provider_unfollowed"} <= set(a["reserve_codes"])
    unverified, unfollowed = codes["provider_unverified"]["message"], codes["provider_unfollowed"]["message"]
    assert unverified.startswith("The “sample” adapter does not verify: ") and "never ready" in unverified
    assert unfollowed.startswith("The “sample” adapter does not follow: ")
    for name, phrase in itf.VERIFIES.items():
        assert f"{phrase} (`{name}`)" in unverified, name
    for name in itf.FOLLOWS:
        assert f"`{name}`" in unfollowed, name
    # Its checks' defaults say « not verifiable », as an unread right does.
    assert codes["permissions_unknown"]["level"] == "reserve" and "check_permissions not provided" in \
        codes["permissions_unknown"]["message"]
    assert codes["nsg_unreadable"]["level"] == "reserve"


def test_an_adapter_that_provides_a_hook_is_not_said_for_it(sample):
    class Follows(sample.SampleConnector):
        def follow_drain(self, resource_id, asked_at=None):
            return None

    gaps = itf.unprovided(Follows())
    assert "follow_drain" not in gaps["follows"] and "followed_drains" in gaps["follows"]
    assert gaps["verifies"] == list(itf.VERIFIES)


def test_azure_leaves_nothing_to_the_interface_and_the_readiness_says_nothing_of_it():
    from glorfindel.actions import AzureConnector
    from glorfindel.readiness import provider_gaps
    az = _bare(AzureConnector, dry_run=True, read_only=False, _subscription_id="s")
    assert itf.unprovided(az) == {"verifies": [], "follows": []}
    assert provider_gaps(az) == []
    assert provider_gaps(MagicMock(spec=AzureConnector)) == []
    assert provider_gaps(object()) == []                   # a stand-in reads as Azure, as capabilities_of


def test_aws_says_what_it_does_not_verify_nor_follow_yet():
    from glorfindel.providers.aws.connector import AwsConnector
    gaps = itf.unprovided(AwsConnector(account="111122223333", region="eu-west-1", read_only=False))
    assert "check_permissions" in gaps["verifies"] and "recent_changes" not in gaps["verifies"]
    assert "permission_mode" not in gaps["verifies"] and set(gaps["follows"]) == set(itf.FOLLOWS)


def test_the_console_says_it_too(monkeypatch, sample):
    pytest.importorskip("fastapi")
    import glorfindel.actions as actions
    import eregion_console.api as api
    monkeypatch.setattr(api, "_resolve_vm", lambda vm: VM)
    monkeypatch.setattr(actions, "AzureConnector", lambda dry_run=False: sample.SampleConnector(dry_run, False))
    a = api._assess_vm("vm-sample")
    said = {r["code"]: r["message"] for r in a["reasons"]}
    assert a["verdict"] == "reserve" and "does not follow" in said["provider_unfollowed"]
    assert "does not verify" in said["provider_unverified"]
    js = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    assert "r.level === 'reserve' ? 'Reserve'" in js and "_attr(r.message)" in js   # each reason, shown


# ── the major ────────────────────────────────────────────────────────────────────────────────────

def _declaring(major):
    caps = itf.ProviderCapabilities("other", (), interface_major=major)

    class Other(itf.CloudConnector):
        CAPABILITIES = caps
    for name in itf.CloudConnector.__abstractmethods__:
        setattr(Other, name, lambda self, *a, **k: {})
    Other.__abstractmethods__ = frozenset()
    return Other


@pytest.mark.parametrize("major", [2, 0, True, "1", None, 1.0])
def test_an_adapter_of_another_major_is_refused(major):
    other = _bare(_declaring(major), dry_run=True, read_only=False, account_id="")
    with pytest.raises(itf.InterfaceRefused, match="refused"):
        itf.capabilities_of(other)
    from glorfindel import readiness
    with pytest.raises(itf.InterfaceRefused):
        readiness.assess(VM, other)


def test_an_adapter_of_this_major_is_read_and_each_adapter_declares_it():
    from glorfindel.providers.aws.capabilities import CAPABILITIES as AWS
    from glorfindel.providers.azure.capabilities import CAPABILITIES as AZURE
    other = _bare(_declaring(itf.INTERFACE_VERSION[0]), dry_run=True, read_only=False, account_id="")
    assert itf.capabilities_of(other).provider == "other"
    assert AZURE.interface_major == AWS.interface_major == itf.INTERFACE_VERSION[0]
    with pytest.raises(TypeError):
        itf.ProviderCapabilities("other", ())               # the major is required: no adapter without it


# ── the adapters hold the interface ──────────────────────────────────────────────────────────────

def test_azure_and_aws_accept_every_call_the_interface_allows_and_set_its_attributes():
    from glorfindel.actions import AzureConnector
    from glorfindel.providers.aws.connector import AwsConnector
    for cls in (AzureConnector, AwsConnector):
        assert ct.adapter_refusals(cls, itf.CloudConnector) == [], cls.__name__
    assert ct.required_attributes(itf.CloudConnector) == ["account_id", "dry_run", "read_only"]
    assert ct.attributes_unset(AzureConnector(dry_run=True, read_only=False), itf.CloudConnector) == []
    assert ct.attributes_unset(AwsConnector(read_only=False), itf.CloudConnector) == []
    assert AzureConnector(dry_run=True, read_only=False).account_id is None      # until its clients are built
    assert _bare(AzureConnector, _subscription_id="s").account_id == "s"
    assert AwsConnector(account="111122223333", read_only=False).account_id == "111122223333"


def test_provided_reads_the_adapters_own_never_the_interfaces_default(sample):
    from glorfindel.actions import AzureConnector
    own, bare = _bare(AzureConnector, dry_run=True), sample.SampleConnector()
    assert itf.provided(own, "follow_drain") is not None
    assert itf.provided(bare, "follow_drain") is None
    assert itf.provided(MagicMock(spec=AzureConnector), "follow_drain") is not None
    assert itf.provided(object(), "follow_drain") is None
    bare.follow_drain = lambda rid, asked_at=None: None    # set on the instance: its own
    assert itf.provided(bare, "follow_drain") is not None
    with pytest.raises(itf.NotProvided, match="not followed"):
        sample.SampleConnector().follow_drain(VM)          # called anyway: it says what it does not do


def _put_back(connector):
    from glorfindel.reassert_gone import refused_elsewhere
    return refused_elsewhere(connector, {"scoped": False, "nsg": "rg-net/nsg-subnet", "resource_id": VM}, "subnet")


def test_a_put_back_on_an_adapter_that_cannot_say_the_subnets_nsg_asks_nothing(sample):
    """CTR5b: `perimeter_nsg_now` declared, its default claims nothing — an adapter that keeps it, the put-back
    of a perimeter pair asks nothing, as before (never refused for « no NSG »), and the readiness says it does
    not follow it. Read on the class: a double that answers every name, or holds it on the instance alone, is
    asked nothing either, as before."""
    from glorfindel.actions import AzureConnector
    from glorfindel.providers.aws.connector import AwsConnector
    bare, aws = sample.SampleConnector(), AwsConnector(account="111122223333", read_only=False)
    loose = sample.SampleConnector()
    loose.perimeter_nsg_now = lambda rid: "rg-net/nsg-other"         # on the instance alone
    for double in (bare, aws, MagicMock(), MagicMock(spec=AzureConnector), object(), loose):
        assert itf.provided(double, "perimeter_nsg_now", on_class=True) is None, double
        assert _put_back(double) is None, double
    assert "perimeter_nsg_now" in itf.unprovided(bare)["follows"]
    with pytest.raises(itf.NotProvided, match="not followed"):
        bare.perimeter_nsg_now(VM)                         # called anyway: it says what it does not do


def test_a_put_back_on_an_adapter_that_says_the_subnets_nsg_is_asked(sample):
    from glorfindel.reassert_gone import PairUnread

    class Says(sample.SampleConnector):
        now: str | None | Exception = "rg-net/nsg-subnet"

        def perimeter_nsg_now(self, resource_id):
            if isinstance(self.now, Exception):
                raise self.now
            return self.now

    says = Says()
    assert "perimeter_nsg_now" not in itf.unprovided(says)["follows"]
    assert _put_back(says) is None                         # the NSG its entry records: placed
    says.now = "RG-NET/NSG-OTHER"
    with pytest.raises(RuntimeError, match="refused: the subnet carries RG-NET/NSG-OTHER"):
        _put_back(says)
    says.now = None
    with pytest.raises(RuntimeError, match="refused: the subnet carries no NSG"):
        _put_back(says)
    says.now = TimeoutError("429")
    with pytest.raises(PairUnread, match="cannot be read"):
        _put_back(says)


def test_the_reassertion_passes_on_an_adapter_of_the_interface_only_doing_nothing(sample):
    from glorfindel.dormant_isolations import say_dormant_isolations
    from glorfindel.drain_watch import follow_drains
    from glorfindel.orphans import sweep_orphan_rules
    from glorfindel.reassert_quarantine import _report_altered_quarantines
    c = sample.SampleConnector(dry_run=False, read_only=False)
    report: list = []
    assert sweep_orphan_rules(c, report=report) == [] and say_dormant_isolations(c, []) == []
    follow_drains(c, report)
    _report_altered_quarantines(c, report, None)
    assert report == []


# ── the core reads only what the interface declares ──────────────────────────────────────────────

# A name that holds a connector: `connector`, `self._connector`, `ttl_connector`, `made_connector[0]`.
_RECEIVER = re.compile(r"(^|_)connector$")
_READERS = ("getattr", "hasattr", "provided")
_CORE = ("glorfindel", "eregion_console")


def _receiver(node) -> bool:
    if isinstance(node, ast.Subscript):
        node = node.value
    if isinstance(node, ast.Name):
        return bool(_RECEIVER.search(node.id))
    if isinstance(node, ast.Attribute):
        return bool(_RECEIVER.search(node.attr))
    if isinstance(node, ast.Call):                         # AzureConnector(dry_run=False).vm_os
        f = node.func
        if isinstance(f, ast.Name) and f.id == "type" and len(node.args) == 1:   # type(connector): its class (CTR5b)
            return _receiver(node.args[0])
        return isinstance(f, ast.Name) and f.id.endswith("Connector") or \
            isinstance(f, ast.Attribute) and f.attr.endswith("Connector")
    return False


def core_reads(source: str, where: str = "<source>") -> dict[str, list[str]]:
    """Each name the code reads of a connector — `connector.<name>`, `getattr(connector, "<name>")`,
    `hasattr`, `provided(connector, "<name>")` —, with where."""
    seen: dict[str, list[str]] = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and _receiver(node.value):
            seen.setdefault(node.attr, []).append(f"{where}:{node.lineno}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _READERS \
                and len(node.args) >= 2 and _receiver(node.args[0]):
            name = node.args[1]
            label = name.value if isinstance(name, ast.Constant) else f"<{ast.unparse(name)}>"
            seen.setdefault(label, []).append(f"{where}:{node.lineno}")
    return seen


def _declared() -> set[str]:
    return set(ct.declared_shape(itf.CloudConnector)) | set(itf.OUT_OF_CONTRACT)


def test_the_core_reads_of_a_connector_only_what_the_interface_declares():
    found: dict[str, list[str]] = {}
    for top in _CORE:
        for path in sorted((ROOT / top).rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("glorfindel/providers/"):
                continue
            for name, at in core_reads(path.read_text(encoding="utf-8"), rel).items():
                found.setdefault(name, []).extend(at)
    undeclared = {n: at for n, at in found.items() if n not in _declared()}
    assert not undeclared, (
        f"the core reads of a connector what the provider interface does not declare: {undeclared} — declare "
        "it in glorfindel/providers/interface.py (or declared.py) with a default that claims nothing, or, "
        "Azure's own, in OUT_OF_CONTRACT (docs/design/contrats-publics.md, §3.5)")
    # What the inventory of 30/11 found (§2.4), read still: the reading sees each kind.
    for name in ("check_permissions", "observed_actors", "follow_drain", "nsg_listing", "dry_run", "read_only",
                 "account_id", "private_ip_owners", "enquiry_reads", "list_backup_items"):
        assert name in found, name
    assert "_subscription_id" not in found


@pytest.mark.parametrize("line", [
    "connector.brand_new()",
    "self._connector.brand_new",
    "getattr(connector, 'brand_new', None)",
    "hasattr(self.connector, 'brand_new')",
    "provided(connector, 'brand_new')",
    "AzureConnector(dry_run=False).brand_new",
    "made_connector[0].brand_new()",
    "ttl_connector.brand_new",
    "getattr(type(connector), 'brand_new', None)",          # read on its class (RSM3's form, CTR5b)
    "type(self._connector).brand_new",
])
def test_a_name_read_without_the_interface_is_seen(line):
    reads = core_reads(line)
    assert "brand_new" in reads and "brand_new" not in _declared()


def test_a_read_on_the_class_of_a_connector_is_seen_and_perimeter_nsg_now_is_declared():
    """CTR5b: the reassertion read `perimeter_nsg_now` on the class, `getattr(type(connector), …)`, unseen by the
    reading of the core and declared nowhere; the reading sees that form now, and the name is declared."""
    assert "perimeter_nsg_now" in core_reads('read = getattr(type(connector), "perimeter_nsg_now", None)')
    assert "type" not in core_reads("type(connector)") and core_reads("type(node).brand_new") == {}
    gone = (ROOT / "glorfindel" / "reassert_gone.py").read_text(encoding="utf-8")
    assert "perimeter_nsg_now" in core_reads(gone) and "perimeter_nsg_now" in _declared()
    assert "perimeter_nsg_now" in itf.FOLLOWS and "perimeter_nsg_now" not in itf.OUT_OF_CONTRACT


def test_out_of_contract_is_closed_and_azures_own():
    from glorfindel.actions import AzureConnector
    assert itf.OUT_OF_CONTRACT == {"explicit_credential", "list_nsgs", "grouped_host"}   # BLK2b2: grouped_host
    assert not itf.OUT_OF_CONTRACT & set(ct.declared_shape(itf.CloudConnector))
    assert hasattr(AzureConnector, "list_nsgs")
    assert hasattr(AzureConnector, "grouped_host")


# ── the docs' examples hold the signatures ───────────────────────────────────────────────────────

_DOCS = {
    "CONTRIBUTING.md": ("## How to add a detection source", "## How to add a cloud provider"),
    "docs/guide/extending.md": ("## Adding a detection source", "## Adding a cloud provider"),   # the README's, DOC15
}
_BASES = {"CloudConnector": itf.CloudConnector, "DetectionConnector": itf.DetectionConnector}


def _sections(text: str, heads) -> list[str]:
    """Each section that opens with one of `heads`, up to the next heading of its level or above — a
    comment inside a code block is no heading."""
    out, lines = [], text.splitlines()
    for head in heads:
        start = next(i for i, line in enumerate(lines) if line.startswith(head))
        level, fenced, body = len(head.split(" ", 1)[0]), False, []
        for line in lines[start + 1:]:
            fenced = fenced != line.startswith("```")
            heading = re.match(r"(#+) ", line)
            if not fenced and not line.startswith("```") and heading and len(heading.group(1)) <= level:
                break
            body.append(line)
        out.append("\n".join(body))
    return out


def _python_blocks(section: str) -> list[str]:
    return re.findall(r"```python\n(.*?)```", section, re.S)


def _norm(text) -> str | None:
    return None if text is None else re.sub(r"\s+", "", str(text))


def example_divergences(block: str) -> list[str]:
    """What a doc's example says that the interface does not: a method of an adapter class whose
    parameters, defaults, annotations or return differ from the interface's, a method the interface
    does not have, a private name of the registry."""
    out = []
    tree = ast.parse(block)
    out += [f"private name {n.id}" for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id.startswith("_")]
    for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        base = next((_BASES[b.id] for b in cls.bases if isinstance(b, ast.Name) and b.id in _BASES), None)
        if base is None:
            continue
        for fn in (n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name != "__init__"):
            real = getattr(base, fn.name, None)
            if real is None:
                out.append(f"{cls.name}.{fn.name}: not in the interface")
                continue
            want = list(inspect.signature(real).parameters.values())
            args = fn.args.posonlyargs + fn.args.args
            defaults = [None] * (len(args) - len(fn.args.defaults)) + list(fn.args.defaults)
            got = list(zip(args, defaults)) + list(zip(fn.args.kwonlyargs, fn.args.kw_defaults))
            if [a.arg for a, _ in got] != [p.name for p in want]:
                out.append(f"{cls.name}.{fn.name}: parameters {[a.arg for a, _ in got]} — the interface's "
                           f"{[p.name for p in want]}")
                continue
            for (a, d), p in zip(got, want):
                if (d is None) != (p.default is p.empty) or (d is not None and ast.literal_eval(d) != p.default):
                    out.append(f"{cls.name}.{fn.name}({a.arg}): default {ast.unparse(d) if d else None} — "
                               f"the interface's {None if p.default is p.empty else repr(p.default)}")
                if a.annotation is not None and _norm(ast.unparse(a.annotation)) != _norm(p.annotation):
                    out.append(f"{cls.name}.{fn.name}({a.arg}): annotated {ast.unparse(a.annotation)} — "
                               f"the interface's {p.annotation}")
            if fn.returns is not None and _norm(ast.unparse(fn.returns)) != _norm(
                    inspect.signature(real).return_annotation):
                out.append(f"{cls.name}.{fn.name}: returns {ast.unparse(fn.returns)}")
    return out


def _examples():
    for doc, heads in _DOCS.items():
        for section in _sections((ROOT / doc).read_text(encoding="utf-8"), heads):
            for block in _python_blocks(section):
                yield doc, block


def test_the_docs_examples_hold_the_interfaces_signatures():
    blocks = list(_examples())
    assert len(blocks) >= 4                                # each section's example read
    for doc, block in blocks:
        assert example_divergences(block) == [], doc


def test_the_contributing_example_lists_every_abstract_method():
    blocks = [b for doc, b in _examples() if doc == "CONTRIBUTING.md" and "(CloudConnector)" in b]
    assert len(blocks) == 1
    written = {n.name for n in ast.walk(ast.parse(blocks[0])) if isinstance(n, ast.FunctionDef)}
    assert set(itf.CloudConnector.__abstractmethods__) <= written
    assert {"dry_run", "read_only", "account_id", "interface_major"} <= set(re.findall(r"\b\w+\b", blocks[0]))


@pytest.mark.parametrize("block, said", [
    ("class P(DetectionConnector):\n    def poll_alert(self, query: str, since: float, timeout_s: float)"
     " -> tuple[float, dict] | None: ...\n", "parameters"),
    ("class A(CloudConnector):\n    def snapshot(self, resource_id: str, vault: str = '', wait: bool = False,"
     " vault_rg: str = '') -> str: ...\n", "default"),
    ("class A(CloudConnector):\n    def unblock_ip(self, ip: int, resource_id: str) -> dict: ...\n", "annotated"),
    ("class A(CloudConnector):\n    def unblock_ip(self, ip: str, resource_id: str) -> str: ...\n", "returns"),
    ("class A(CloudConnector):\n    def teleport(self) -> None: ...\n", "not in the interface"),
    ("_DETECTORS['prometheus'] = PrometheusDetector\n", "private name"),
])
def test_an_example_that_diverges_from_a_signature_is_red(block, said):
    found = example_divergences(block)
    assert found and said in found[0], found
