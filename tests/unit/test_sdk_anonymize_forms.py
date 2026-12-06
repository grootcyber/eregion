"""SDK1c (#1521): the three forms the bench's capture refused on 02/12, where the anonymization must
replace, never refuse — and where it still refuses.

- The bench's tag keys (`eregion`, `project`, `instance`…): Glorfindel's and the closed list of
  Eregion's the repository writes kept, any other replaced; every value replaced unless a word that
  names no one. « a real tag key » was `eregion`, replaced, found again inside `eregion-target`.
- The VM's SSH key, custom data, a CustomScript extension's `script` (a long base64): stand-ins in
  their known fields; the same forms under any other key, refused.
- The marks Glorfindel's rule names end with: recomputed from the stand-in NIC's id when the capture
  met the NIC — in any of its files: a rule's NSG, its rules' listing, rarely list the NIC it names —,
  a stable stand-in otherwise, the names of a NIC never met replaced whole; never the real mark.

No Azure, no network; every « real » value here is made up: zero GUIDs, `example` names out of the
stand-ins' form (`web-example`, never `vm-example-01`).
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import ipaddress
import json
import re
from pathlib import Path

import pytest

from glorfindel.providers.azure.nsg import _nic_mark

from . import sdk_mgmt as m

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "sdk_capture.py"
SUB = "00000000-0000-0000-0000-0000000000a1"          # not of the stand-ins' form: taken for a real one
REAL = {m.SUB: SUB, "rg-example-01": "rg-bench-example", "vm-example-01": "web-example",
        "nic-example-01": "web-example-nic", "nsg-example-01": "web-example-nsg"}


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    m.offline(monkeypatch)


@pytest.fixture(scope="module")
def sc():
    spec = importlib.util.spec_from_file_location("sdk_capture", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _real(op: str) -> dict:
    """A hypothesis body made to look real: its stand-ins given made-up values."""
    text = json.dumps(m.load(op, hypothesis=True))
    for stand_in, real in REAL.items():
        text = text.replace(stand_in, real)
    return json.loads(text)


def _nic_id() -> str:
    return m.body(_real("network.network_interfaces.get"))["id"]


def _rules(*names: str, real: bool = True) -> dict:
    """The NSG's rules listing (made to look real, or the stand-ins'), with Glorfindel's rules of these
    names beside the operator's."""
    cap = _real("network.security_rules.list") if real else m.load("network.security_rules.list", hypothesis=True)
    rules = m.items(cap)
    for i, name in enumerate(names):
        rules.append({"name": name, "id": f"{rules[0]['id'].rsplit('/', 1)[0]}/{name}", "properties": {
            "access": "Deny", "direction": "Inbound", "priority": 101 + i, "protocol": "*",
            "sourceAddressPrefix": "*", "destinationAddressPrefix": "*", "sourcePortRange": "*",
            "destinationPortRange": "*", "description": "Glorfindel — isolation"}})
    return cap


def _text(out: dict) -> str:
    return json.dumps(out).lower()


def _absent(out: dict, *reals: str) -> None:
    text = _text(out)
    for real in reals:
        assert not re.search(r"(?<![a-z0-9])" + re.escape(real.lower()) + r"(?![a-z0-9])", text), real


# ── the tags ────────────────────────────────────────────────────────────────────────────────────

BENCH_TAGS = {"project": "acme-platform", "managed-by": "terraform", "eregion": "test-infra", "instance": "default",
              "eregion-target": "acme-bench-example", "eregion-zone": "bench", "annatar-test": "true",
              "eregion-owner": "jdoe-example", "zone": "west-example"}


def test_the_bench_s_tag_keys_are_kept_by_a_closed_list_and_their_values_replaced(sc):
    """The bench's tags, as infra/terraform writes them, and two more: Eregion's keys the repository
    writes kept (`eregion`, `eregion-target`, `eregion-zone`, `managed-by`, `annatar-test`), any other
    replaced — `eregion-owner` too, Eregion's prefix is no pass; every value replaced, unless a word
    that names no one (`bench`, `true`). Nothing refused: `eregion`, `zone` are words of kept keys."""
    vm = _real("compute.virtual_machines.get")
    m.body(vm)["tags"] = dict(BENCH_TAGS)
    out, _a = sc.anonymize({"vm.json": vm}, subscription=SUB)
    tags = m.body(out["vm.json"])["tags"]
    kept = {"managed-by", "eregion", "eregion-target", "eregion-zone", "annatar-test"}
    assert kept <= set(tags) and len(tags) == len(BENCH_TAGS)
    assert all(re.fullmatch(r"tag-example-\d+", k) for k in set(tags) - kept), tags
    assert tags["eregion-zone"] == "bench" and tags["annatar-test"] == "true"
    for key in ("managed-by", "eregion", "eregion-target"):
        assert re.fullmatch(r"text-example-\d+", tags[key]), (key, tags[key])
    _absent(out, "acme-platform", "terraform", "test-infra", "acme-bench-example", "eregion-owner", "jdoe-example",
            "west-example", "project", "instance")
    assert sc.structural(out) == []


def _older(nic_id: str) -> str:
    """The 12 hex an earlier version ended its original's key with (quarantine_origin.py)."""
    return hashlib.sha1(nic_id.rstrip("/").lower().encode()).hexdigest()[:12]


def test_glorfindel_s_tags_keep_their_key_their_mark_replaced(sc):
    """Our quarantine NSG's tags: `managed-by: glorfindel` kept; the original of a NIC under
    `glorfindel-orig-<mark>` — 32 hex, or the 12 an earlier version wrote — keeps its key, the mark the
    stand-in NIC's, its value an NSG's id anonymized, or `none`. Any other key Glorfindel's prefix opens
    (`glorfindel-owner-…`) is someone's: replaced."""
    nic = _real("network.network_interfaces.get")
    nsgs = _real("network.network_security_groups.list_all")
    quarantine = m.named(nsgs, "nsg-glorfindel-quarantine-westeurope")
    nsg_id = m.body(_real("network.network_security_groups.get"))["id"]
    quarantine["tags"] = {"managed-by": "glorfindel", f"glorfindel-orig-{_nic_mark(_nic_id())}": nsg_id,
                          f"glorfindel-orig-{_older(_nic_id())}": "none",
                          "glorfindel-owner-jdoe-example": "kept-example"}
    out, _a = sc.anonymize({"nic.json": nic, "nsgs.json": nsgs}, subscription=SUB)
    tags = m.named(out["nsgs.json"], "nsg-glorfindel-quarantine-westeurope")["tags"]
    fake_nic = m.body(out["nic.json"])["id"]
    assert tags["managed-by"] == "glorfindel"
    assert tags[f"glorfindel-orig-{_nic_mark(fake_nic)}"].endswith("/networkSecurityGroups/nsg-example-01")
    assert tags[f"glorfindel-orig-{_older(fake_nic)}"] == "none"
    assert len(tags) == 4 and any(re.fullmatch(r"tag-example-\d+", k) for k in tags), tags
    _absent(out, _nic_mark(_nic_id()), _older(_nic_id()), "web-example-nsg", "jdoe-example", "kept-example")
    assert sc.structural(out) == []


def test_a_tag_value_holding_an_arm_id_beside_words_is_free_text(sc):
    """A tag's value kept for its ARM id only when it is the id whole (our original's); an id beside
    someone's words is free text: a stand-in, the words gone."""
    vm = _real("compute.virtual_machines.get")
    nsg_id = m.body(_real("network.network_security_groups.get"))["id"]
    m.body(vm)["tags"] = {"owner": f"jdoe-example {nsg_id}", "origin": nsg_id}
    out, _a = sc.anonymize({"vm.json": vm}, subscription=SUB)
    values = sorted(m.body(out["vm.json"])["tags"].values())
    assert values[0].endswith("/networkSecurityGroups/nsg-example-01") and values[0].startswith("/subscriptions/")
    assert re.fullmatch(r"text-example-\d+", values[1]), values
    _absent(out, "jdoe-example")
    assert sc.structural(out) == []


def test_a_tag_key_left_real_is_a_leak(sc, monkeypatch):
    """A tag key the anonymization would leave (its replacement broken): `anonymize` raises, « a real
    tag key », never the key — a tag's keys are never taken for words of the structure."""
    vm = _real("compute.virtual_machines.get")
    m.body(vm)["tags"] = {"costcenter-example": "4242"}
    replace = sc.Anonymizer.tag_key
    monkeypatch.setattr(sc.Anonymizer, "tag_key", lambda self, real: (replace(self, real), real)[1])
    with pytest.raises(sc.Leak, match="a real tag key") as exc:
        sc.anonymize({"vm.json": vm}, subscription=SUB)
    assert "costcenter-example" not in str(exc.value)


# ── the SSH key, the custom data, the extension's script ────────────────────────────────────────

SSH = "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQ" + "C" * 300 + " azureuser@web-example"
SCRIPT_B64 = base64.b64encode(b"#!/bin/bash\n# made up for the tests, nothing of the bench\necho example\n" * 4).decode()


def _vm_with_secrets() -> dict:
    vm = _real("compute.virtual_machines.get")
    body = m.body(vm)
    body["properties"]["osProfile"]["linuxConfiguration"]["ssh"] = {"publicKeys": [
        {"path": "/home/azureuser/.ssh/authorized_keys", "keyData": SSH}]}
    body["properties"]["osProfile"]["customData"] = SCRIPT_B64
    body["resources"] = [{"name": "eregion-auditd", "id": f"{body['id']}/extensions/eregion-auditd",
                          "type": "Microsoft.Compute/virtualMachines/extensions", "location": "westeurope",
                          "properties": {"publisher": "Microsoft.Azure.Extensions", "type": "CustomScript",
                                         "typeHandlerVersion": "2.1", "autoUpgradeMinorVersion": True,
                                         "provisioningState": "Succeeded", "settings": {"script": SCRIPT_B64}}}]
    return vm


def test_the_vm_s_ssh_key_custom_data_and_extension_script_come_out_as_stand_ins(sc):
    """The VM's public key (`keyData`), its custom data and its CustomScript extension's `script` — a
    long base64 — replaced in their known fields: nothing refused, nothing of them left."""
    out, _a = sc.anonymize({"vm.json": _vm_with_secrets()}, subscription=SUB)
    body = m.body(out["vm.json"])
    assert body["properties"]["osProfile"]["linuxConfiguration"]["ssh"]["publicKeys"][0]["keyData"] == \
        "ssh-rsa AAAAstand-in"
    assert body["properties"]["osProfile"]["customData"] == "c3RhbmQtaW4="
    assert body["resources"][0]["properties"]["settings"]["script"] == "c3RhbmQtaW4="
    assert SCRIPT_B64[:40] not in json.dumps(out) and "AAAAB3NzaC1yc2E" not in json.dumps(out)
    assert sc.structural(out) == []


@pytest.mark.parametrize("planted, said", [(SSH, "SSH key"), (SCRIPT_B64, "long base64")], ids=["ssh", "base64"])
def test_an_ssh_key_or_a_long_base64_under_any_other_key_is_still_refused(sc, planted, said):
    """The same forms under a key the anonymization does not know (`comment`): never replaced,
    refused — nothing written, the kind said, never the value."""
    vm = _real("compute.virtual_machines.get")
    m.body(vm)["properties"]["comment"] = planted
    with pytest.raises(sc.Leak, match=said) as exc:
        sc.anonymize({"vm.json": vm}, subscription=SUB)
    assert planted[:30] not in str(exc.value)


# ── the marks of Glorfindel's rule names ────────────────────────────────────────────────────────

def test_a_rule_naming_a_nic_met_in_another_file_is_recomputed_and_check_says_it_clean(sc, tmp_path, monkeypatch):
    """The NIC read in its own file, Glorfindel's isolation on its NSG read in the rules' listing (no
    NIC id there): the rule's mark recomputed by `_nic_mark` from the stand-in NIC's id — its second
    name's too —, and `check` on the folder says it clean."""
    mark = _nic_mark(_nic_id())
    iso, second = f"glorfindel-iso-web-example-web-example-nic-{mark}", f"glorfindel-iso-web-example-web-example-nic-b-{mark}"
    files = {"network.network_interfaces.get.json": _real("network.network_interfaces.get"),
             "network.security_rules.list.json": _rules(iso, second + "-out")}
    out, a = sc.anonymize(files, subscription=SUB)
    fake_id = m.body(out["network.network_interfaces.get.json"])["id"]
    names = [r["name"] for r in m.items(out["network.security_rules.list.json"])]
    assert sc.an._marks(fake_id)[0] == _nic_mark(fake_id)
    assert f"glorfindel-iso-vm-example-01-nic-example-01-{_nic_mark(fake_id)}" in names
    assert f"glorfindel-iso-vm-example-01-nic-example-01-b-{_nic_mark(fake_id)}-out" in names
    _absent(out, mark)
    sc.write(tmp_path, out)
    monkeypatch.delenv("AZURE_SUBSCRIPTION_ID", raising=False)
    monkeypatch.delenv("AZURE_TENANT_ID", raising=False)
    assert sc.main(["check", str(tmp_path)]) == 0


def test_a_mark_of_an_id_naming_something_real_never_passes_the_check(sc):
    """`check` takes a 32 hex for a NIC's mark only from a stand-in NIC's id: the real NIC's id beside
    its real mark — the mark refused as such, not only the id."""
    files = {"nic.json": _real("network.network_interfaces.get"),
             "rules.json": _rules(f"glorfindel-iso-vm-example-01-nic-example-01-{_nic_mark(_nic_id())}")}
    found = sc.structural(files)
    assert any("32 hex" in f for f in found) and any("ARM id" in f for f in found), found


def test_a_rule_naming_a_nic_never_met_gets_stand_ins_never_the_real_mark(sc):
    """A block on a NIC of another group, which the capture never met: its mark a stable stand-in —
    the same in both its names and both its files —, its VM's and NIC's names replaced whole, its
    address the stand-in's; nothing refused, nothing of it left."""
    other = f"/subscriptions/{SUB}/resourceGroups/rg-other-example/providers/Microsoft.Network/networkInterfaces/db-example-nic"
    mark = _nic_mark(other)
    first = f"glorfindel-block-10-42-7-9-db-example-db-example-nic-{mark}"
    files = {"a.json": _rules(first, f"glorfindel-block-10-42-7-9-db-example-db-example-nic-b-{mark}"),
             "b.json": _rules(first)}
    out, a = sc.anonymize(files, subscription=SUB)
    names = [r["name"] for f in ("a.json", "b.json") for r in m.items(out[f]) if r["name"].startswith("glorfindel")]
    stand_in = a.hex32(mark)
    ip = a.ip("10.42.7.9").replace(".", "-")
    assert re.fullmatch(r"0{20}[0-9a-f]{12}", stand_in)
    assert names[0] == names[2] and re.fullmatch(rf"glorfindel-block-{ip}-res-example-\d+-{stand_in}", names[0])
    assert names[1] == names[0].replace(f"-{stand_in}", f"-b-{stand_in}")
    _absent(out, mark, "db-example", "db-example-nic", "10-42-7-9")
    assert sc.structural(out) == []


def test_check_refuses_a_rule_of_glorfindel_that_names_something_real(sc):
    """`check`'s half: a rule of Glorfindel whose names, before its mark, are not stand-ins — refused,
    even with a stand-in mark and its ARM id kept by our prefix."""
    assert sc.structural({"x.json": _rules(real=False)}) == []
    planted = {"x.json": _rules(f"glorfindel-iso-web-example-web-example-nic-{'0' * 31}1", real=False)}
    found = sc.structural(planted)
    assert any("rule of Glorfindel" in f for f in found), found
    assert "web-example" not in " ".join(found)


def test_a_rule_of_glorfindel_written_in_capitals_gets_stand_ins_and_check_reads_it(sc):
    """The rule's prefix in another case (`Glorfindel-Iso-…`): its names replaced all the same, and the
    check refuses them left real."""
    other = f"/subscriptions/{SUB}/resourceGroups/rg-other-example/providers/Microsoft.Network/networkInterfaces/db-example-nic"
    name = f"Glorfindel-Iso-db-example-db-example-nic-{_nic_mark(other)}"
    out, _a = sc.anonymize({"a.json": _rules(name)}, subscription=SUB)
    _absent(out, "db-example", "db-example-nic", _nic_mark(other))
    assert sc.structural(out) == []
    planted = {"x.json": _rules(f"GLORFINDEL-ISO-web-example-web-example-nic-{'0' * 31}1", real=False)}
    assert any("rule of Glorfindel" in f for f in sc.structural(planted))


# ── older and IPv6 rule names (SDK1d) ──────────────────────────────────────────────────────────

V6_EXAMPLE = "2001:db8:1234:5678:9abc:def0:1234:5678"
V6_PREFIX = f"glorfindel-block-{V6_EXAMPLE}"
V6_CUT_HASH = hashlib.sha256(V6_PREFIX.encode()).hexdigest()[:16]
UNSEEN_MARK = _nic_mark(
    f"/subscriptions/{SUB}/resourceGroups/rg-example/providers/Microsoft.Network/networkInterfaces/nic-example"
)


@pytest.mark.parametrize(("rule", "expected", "diagnostic"), [
    pytest.param("glorfindel-iso-web-example-card-example-abcdef", "glorfindel-iso-res-example-01-000001",
                 "VM or NIC name", id="mark-6"),
    pytest.param("GLORFINDEL-BLOCK-192-0-2-9-web-example-card-example-b-abcdef12-out",
                 "glorfindel-block-192-0-2-9-res-example-01-b-00000001-out", "VM or NIC name", id="mark-8"),
    pytest.param("glorfindel-block-198-51-100-9-web-example-out",
                 "glorfindel-block-198-51-100-9-res-example-01-out", "VM or NIC name", id="unmarked-block"),
    pytest.param("glorfindel-isolation-deny-all-web-example-out",
                 "glorfindel-isolation-deny-all-res-example-01-out", "VM or NIC name", id="unmarked-isolation"),
    pytest.param(f"glorfindel-block-2001:db8::1-web-example-card-example-{UNSEEN_MARK}",
                 f"glorfindel-block-2001:db8::1-res-example-01-{1:032x}", "VM or NIC name", id="ipv6-colon"),
    pytest.param(f"glorfindel-block-2001-db8--1-web-example-card-example-b-{UNSEEN_MARK}-out",
                 f"glorfindel-block-2001-db8--1-res-example-01-b-{1:032x}-out", "VM or NIC name", id="ipv6-dashed"),
    pytest.param(f"{V6_PREFIX[:26]}-{V6_CUT_HASH}-{UNSEEN_MARK}",
                 f"glorfindel-block-2001:db8::1-{1:032x}", "cut IPv6 address", id="ipv6-cut"),
    pytest.param(f"{V6_PREFIX[:26]}-{V6_CUT_HASH[:14]}-b-{UNSEEN_MARK}-out",
                 f"glorfindel-block-2001:db8::1-b-{1:032x}-out", "cut IPv6 address", id="ipv6-cut-second"),
])
def test_unseen_rule_forms(sc, rule, expected, diagnostic):
    out, _a = sc.anonymize({"one.json": _rules(rule), "two.json": _rules(rule)}, subscription=SUB)
    for cap in out.values():
        converted = m.items(cap)[-1]
        assert converted["name"] == expected
        assert converted["id"].endswith("/" + expected)
    assert sc.structural(out) == []

    # Plant the original name into a clean capture to exercise the check independently.
    planted = {"rules.json": _rules(rule, real=False)}
    found = sc.structural(planted)
    assert any(diagnostic in message for message in found), found
    assert rule not in " ".join(found)
    if "-abcdef" in rule:
        clean_name = expected.rsplit("-", 1)[0] if not expected.endswith("-out") else expected.rsplit("-", 2)[0]
        real_mark = "abcdef12" if expected.endswith("-out") else "abcdef"
        found = sc.structural({"rules.json": _rules(f"{clean_name}-{real_mark}", real=False)})
        assert any("real NIC mark" in message for message in found), found


def test_unseen_quarantine_tag_mark(sc):
    original = "glorfindel-orig-abcdef123456"
    cap = {"tags": {original: "none"}}
    out, _a = sc.anonymize({"one.json": cap, "two.json": cap})
    assert list(out.values()) == [{"tags": {"glorfindel-orig-000000000001": "none"}}] * 2
    assert sc.structural(out) == []
    assert sc.structural({"tag.json": cap}) == ["tag.json: a real 12 hex mark in a Glorfindel quarantine tag"]


@pytest.mark.parametrize("rule", ["glorfindel-block-2001-db8--1-ab-web-example",
                                  "glorfindel-block-2001:db8:::1-web-example",
                                  "glorfindel-block-2001:db8::1%card-example"])
def test_check_refuses_an_uncertain_ipv6_rule(sc, rule, tmp_path, capsys):
    captures = {"rules.json": _rules(rule, real=False)}
    with pytest.raises(sc.Leak, match="possible real name or IPv6 address"):
        sc.anonymize(captures)
    sc.write(tmp_path, captures)
    assert sc.main(["check", str(tmp_path)]) == 1
    said = capsys.readouterr().out
    assert "possible real name or IPv6 address" in said
    assert rule not in said


@pytest.mark.parametrize("separator", [":", "-"], ids=["colon", "dashed"])
def test_ipv6_block_address_is_replaced_and_checked(sc, separator, monkeypatch):
    # Both addresses stay in the documentation range even when exercising the remapping branch.
    monkeypatch.setattr(sc.an, "DOC_V6", ipaddress.IPv6Network("2001:db8:ffff::/48"))
    address = "2001:db8::1".replace(":", separator)
    fake = "2001:db8:ffff::1".replace(":", separator)
    rule = f"glorfindel-block-{address}-web-example"
    cap = {"rules.json": _rules(rule, real=False)}
    out, _a = sc.anonymize(cap)
    assert m.items(out["rules.json"])[-1]["name"] == f"glorfindel-block-{fake}-res-example-01"
    assert sc.structural(cap) == ["rules.json: a real IPv6 address in a Glorfindel block"]


def test_an_ipv6_block_s_token_is_replaced_by_its_stand_in_s_and_checked(sc, monkeypatch):
    """ISO19: an IPv6 block is named by a token that is its address whole (block_names.py). Every form —
    a perimeter's, a NIC's with its mark, `-out`, the second name (n + 2^128) — comes out with the token
    of the address's stand-in, never the token nor the address it encodes; a real token is refused."""
    from glorfindel.providers.azure.block_names import block_rule_prefix, v6_second
    monkeypatch.setattr(sc.an, "DOC_V6", ipaddress.IPv6Network("2001:db8:ffff::/48"))
    real, fake = "2001:db8:1234::5", "2001:db8:ffff::1"
    first, second = block_rule_prefix(real), v6_second(f"{block_rule_prefix(real)}-{UNSEEN_MARK}")
    first_fake = block_rule_prefix(fake)
    names = [first, f"{first}-out", f"{first}-{UNSEEN_MARK}", f"{first}-{UNSEEN_MARK}-out", second, f"{second}-out"]
    expected = [first_fake, f"{first_fake}-out", f"{first_fake}-{1:032x}", f"{first_fake}-{1:032x}-out",
                v6_second(f"{first_fake}-{1:032x}"), v6_second(f"{first_fake}-{1:032x}") + "-out"]
    out, _a = sc.anonymize({"rules.json": _rules(*names, real=False)})
    assert [r["name"] for r in m.items(out["rules.json"])[-len(names):]] == expected
    _absent(out, real, first.removeprefix("glorfindel-block-"), second.split("-")[2], UNSEEN_MARK)
    assert sc.structural(out) == []
    for name in names:
        assert "a real IPv6 address in a Glorfindel block" in " ".join(
            sc.structural({"rules.json": _rules(name, real=False)}))


@pytest.mark.parametrize("cap", [
    {"name": "glorfindel-iso-res-example-01-res-example-02-00ab12"},
    {"name": "glorfindel-iso-res-example-01-res-example-02-0000ab12"},
    {"tags": {"glorfindel-orig-0000000abc12": "none"}},
], ids=["mark-6", "mark-8", "tag-12"])
def test_a_short_real_mark_led_by_zeros_never_passes_for_a_stand_in(sc, cap):
    """A short stand-in keeps two hex digits after its zeros: a real 6-hex mark that merely opens on
    « 00 » (one in 256) is a real mark, never a stand-in (SDK1d, Driver's review)."""
    found = sc.structural({"r.json": cap})
    assert found and all("real" in f for f in found), found


# ── a disk named by Azure, and the path of a refused id (SDK1e, #1591) ───────────────────────────

OS_DISK = "web-example_OsDisk_1_6f2b9c0d1e2f3a4b5c6d7e8f9a0b1c2d"
DATA_DISK = "web-example_disk2_0a1b2c3d4e5f60718293a4b5c6d7e8f9"


def _vm_with_disks() -> dict:
    """The VM's body, its OS disk and a data disk named as Azure names them — `<vm>_OsDisk_1_<32 hex>`,
    `<vm>_disk2_<32 hex>` —, their group in capitals in their ids, as Azure writes it."""
    vm = _real("compute.virtual_machines.get")
    storage = m.body(vm)["properties"]["storageProfile"]
    group = REAL["rg-example-01"]
    disks = storage["osDisk"]["managedDisk"]["id"].rsplit("/", 1)[0]
    assert f"/resourceGroups/{group}/" in disks
    disks = disks.replace(f"/resourceGroups/{group}/", f"/resourceGroups/{group.upper()}/")
    storage["osDisk"] |= {"name": OS_DISK, "managedDisk": {"id": f"{disks}/{OS_DISK}"}}
    storage["dataDisks"] = [{"lun": 0, "name": DATA_DISK, "managedDisk": {"id": f"{disks}/{DATA_DISK}"}}]
    return vm


def test_a_disk_named_by_azure_with_32_hex_is_replaced_whole(sc):
    """The VM's OS disk `<vm>_OsDisk_1_<32 hex>` and its data disk `<vm>_disk2_<32 hex>`, their group in
    capitals: each disk its stand-in, in its name and its id, the group the bench's — never the name
    half replaced (`vm-example-01_OsDisk_1_0…01`, an id refused before SDK1e), never its 32 hex."""
    seeds = {REAL["rg-example-01"]: "rg", REAL["vm-example-01"]: "vm"}
    out, _a = sc.anonymize({"vm.json": _vm_with_disks()}, seeds, SUB)
    storage = m.body(out["vm.json"])["properties"]["storageProfile"]
    os_disk, data_disk = storage["osDisk"], storage["dataDisks"][0]
    assert re.fullmatch(r"disk-example-\d+", os_disk["name"]) and re.fullmatch(r"disk-example-\d+", data_disk["name"])
    assert os_disk["name"] != data_disk["name"]
    for disk in (os_disk, data_disk):
        assert disk["managedDisk"]["id"] == (f"/subscriptions/{m.SUB}/resourceGroups/rg-example-01/providers/"
                                             f"Microsoft.Compute/disks/{disk['name']}")
    _absent(out, OS_DISK, DATA_DISK, OS_DISK.rsplit("_", 1)[1], DATA_DISK.rsplit("_", 1)[1], "web-example",
            REAL["rg-example-01"])
    assert sc.structural(out) == []


def test_an_arm_id_naming_something_real_is_refused_with_its_path_never_its_value(sc):
    """`check` on a body left real: each id naming something real is said by its file, its JSON path and
    the type of its refused segment, never a value, nor its 32 hex, nor its group. A key of the path is
    said only when of a schema's form and not a tag's: a tag's key (`costcenter`), a key that is an ARM id
    (`userAssignedIdentities`) or a name with a dash (`web-example`), each holding a real id, said `*`."""
    vm = _vm_with_disks()
    body = m.body(vm)
    identity = (f"/subscriptions/{SUB}/resourceGroups/{REAL['rg-example-01']}/providers/"
                "Microsoft.ManagedIdentity/userAssignedIdentities/web-example-id")
    disk_id = body["properties"]["storageProfile"]["osDisk"]["managedDisk"]["id"]
    body["identity"] = {"type": "UserAssigned", "userAssignedIdentities": {identity: {"note": disk_id}}}
    body["tags"] = {"costcenter": disk_id}
    body["properties"]["web-example"] = {"ref": disk_id}
    found = sc.structural({"vm.json": vm})
    said = "\n".join(found)
    for path in ("responses[0].body.properties.storageProfile.osDisk.managedDisk.id",
                 "responses[0].body.properties.storageProfile.dataDisks[0].managedDisk.id",
                 "responses[0].body.identity.userAssignedIdentities", "responses[0].body.tags.*",
                 "responses[0].body.identity.userAssignedIdentities.*.note", "responses[0].body.properties.*.ref"):
        assert f"vm.json: an ARM id naming something real at {path} (resourcegroups)" in found, found
    for real in (OS_DISK, DATA_DISK, OS_DISK.rsplit("_", 1)[1], "web-example", REAL["rg-example-01"],
                 "costcenter", identity, SUB):
        assert real.lower() not in said.lower(), real
    # The group a stand-in's: the refused segment is the disk's, its type said.
    stand_in = {"x.json": {"id": f"/subscriptions/{m.SUB}/resourceGroups/rg-example-01/providers/"
                                 f"Microsoft.Compute/disks/{OS_DISK}"}}
    assert sc.structural(stand_in) == ["x.json: 32 hex neither a stand-in nor a stand-in NIC's mark",
                                       "x.json: an ARM id naming something real at id (disks)"]


def test_a_refused_segment_of_a_type_the_anonymizer_does_not_know_is_said_another_type(sc):
    """An id of a type outside Azure's types the anonymizer knows — a malformed one in a free text, say:
    the segment taken for its type may be someone's word — is said `(another type)`, never that word."""
    found = sc.structural({"x.json": {"id": f"/subscriptions/{m.SUB}/resourceGroups/rg-example-01/providers/"
                                            "Microsoft.Acme/zorblathwidgets/web-example"}})
    assert found == ["x.json: an ARM id naming something real at id (another type)"], found
    assert "zorblath" not in "\n".join(found).lower()


def test_a_leak_of_another_kind_is_never_crowded_out_by_the_paths_of_refused_ids(sc):
    """A VM's 25 refused disks and a real IPv4: the refusal says the IPv4's kind, at most three paths of
    the file's refused ids and how many more — never the kind evicted by the paths (SDK1e)."""
    vm = _real("compute.virtual_machines.get")
    body = m.body(vm)
    disks = body["properties"]["storageProfile"]["osDisk"]["managedDisk"]["id"].rsplit("/", 1)[0]
    body["properties"]["storageProfile"]["dataDisks"] = [
        {"lun": i, "managedDisk": {"id": f"{disks}/data-{i}"}} for i in range(25)]
    body["properties"]["note"] = "reached from 198.51.200.7"
    found = sc.structural({"vm.json": vm})
    assert sum(1 for f in found if sc.an.ARM_PATH_LEAK in f) > 20, found
    message = sc.an._leak_message(found)
    assert "vm.json: an IPv4 outside the documentation ranges" in message, message
    assert message.count(sc.an.ARM_PATH_LEAK) == 3, message
    assert "vm.json: … and " in message and " more ARM ids naming something real" in message, message


def test_a_name_of_32_hex_alone_stays_to_the_hex_pass(sc):
    """A name made of 32 hex alone is no disk of Azure's: it keeps the 32 hex stand-in wherever it lies,
    as before SDK1e — the pass of whole names holds only a name with 32 hex inside other words."""
    a = sc.Anonymizer()
    hex32 = "6f2b9c0d1e2f3a4b5c6d7e8f9a0b1c2d"
    a.name("res", hex32)
    assert hex32 not in a.hex_names
    assert re.fullmatch(r"abc 0{20}[0-9a-f]{12} def", a.replace(f"abc {hex32} def")), a.replace(f"abc {hex32} def")
