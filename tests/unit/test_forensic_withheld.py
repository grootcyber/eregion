"""ISO10b (R-A10, #1829; the maintainer's decision of 07/12, Q14 B): the signal's address, a declared forensic
source, withdrawn from the forensic access of ITS isolation only.

The quarantine NSG is shared by every NIC isolated in its region, its forensic allow is not rewritten: a deny of
the address to the VM's own addresses, before the allow, takes it out for this VM alone. The other forensic
sources stay open, and so does the address for the other VMs in quarantine; the drain no longer spares the
address's sessions; a re-isolation keeps the withdrawal; the release gives it back. Nothing withdrawn on a NIC
is said, never hidden.

The isolations run on the in-memory Azure (tests/unit/fake_azure.py), whose NSGs are evaluated as Azure does
(`_nsg_allows`): no cloud call, no model call. Every assertion reads what the world lets through, what the
drain was asked or what is said — never a marker of the code (A0).
"""
from __future__ import annotations

import pytest

from glorfindel import config
from glorfindel.actions import AzureConnector
from glorfindel.response import forensic_source
from glorfindel.response.state import _load_isolation_state

from .fake_azure import FakeAzure, _nsg_allows, vm_id

WEB, DB = vm_id("rg-app", "web"), vm_id("rg-app", "db")
WEB_IP, DB_IP = "10.0.0.4", "10.0.0.5"
FORENSIC = "198.51.100.7"            # within the declared 198.51.100.0/28
OTHER = "198.51.100.3"               # another forensic host of the same prefix
DECLARED = ("isolation:\n  quarantine_nsg: true\n  forensic_sources: [\"198.51.100.0/28\"]\n"
            "  forensic_ports: [22]\n")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """web and db on one subnet, no NSG of their own: an isolation puts them in the region's quarantine."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text(DECLARED)
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [cfg])
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    for name, ip in (("web", WEB_IP), ("db", DB_IP)):
        f.add_vm("rg-app", name, [{"rg": "rg-app", "name": f"{name}-nic", "ips": [ip], "subnet": subnet,
                                   "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    scripts: dict[str, list[str]] = {}
    run = f.compute.virtual_machines.begin_run_command

    def caught(rg, name, command):
        scripts.setdefault(name, []).append(" ".join(getattr(command, "script", None) or []))
        return run(rg, name, command)
    monkeypatch.setattr(f.compute.virtual_machines, "begin_run_command", caught)
    return f, c, scripts


def _quarantine(f) -> dict:
    [q] = [n for n in f.nsgs.values() if "glorfindel-quarantine-forensic-in" in n["rules"]]
    return q


def _in(f, src: str, dst: str) -> bool:
    """Does the quarantine let `src` reach `dst` on the forensic port, as Azure evaluates it."""
    return _nsg_allows(_quarantine(f), "in", src, dst, 22)


def test_the_signal_address_is_withdrawn_for_this_vm_only(world):
    f, c, _ = world
    out = c.isolate_withholding(WEB, [FORENSIC])
    c.isolate_vm(DB)
    assert out["status"] == "isolated"
    assert not _in(f, FORENSIC, WEB_IP)                  # withdrawn from web's isolation
    assert _in(f, OTHER, WEB_IP)                         # the other forensic sources still let in
    assert _in(f, FORENSIC, DB_IP)                       # the other VM in quarantine untouched
    assert not _in(f, "203.0.113.9", WEB_IP)             # the isolation itself holds
    w = out["forensic_withheld"]
    assert w["addresses"] == [FORENSIC] and len(w["rules"]) == 1 and not w["not_withdrawn"]
    assert _load_isolation_state(WEB)["forensic_withheld"]["addresses"] == [FORENSIC]


def test_the_drain_no_longer_spares_its_sessions(world):
    f, c, scripts = world
    c.isolate_withholding(WEB, [FORENSIC])
    c.isolate_vm(DB)
    assert f"and not dst {FORENSIC}" in scripts["web"][-1], scripts["web"]
    assert "dst 198.51.100.0/28 and ( sport = :22 )" in scripts["web"][-1]    # the others' still spared
    assert FORENSIC not in scripts["db"][-1], scripts["db"]


def test_a_reisolation_keeps_the_withdrawal(world):
    f, c, scripts = world
    c.isolate_withholding(WEB, [FORENSIC])
    again = c.isolate_vm(WEB)                            # the reassertion's put-back, or a gesture again
    assert not _in(f, FORENSIC, WEB_IP) and _in(f, OTHER, WEB_IP)
    assert again["forensic_withheld"]["addresses"] == [FORENSIC]
    assert sum(1 for n in _quarantine(f)["rules"] if n.startswith("glorfindel-quarantine-withheld-")) == 1
    assert f"and not dst {FORENSIC}" in scripts["web"][-1]


def test_the_release_gives_it_back(world):
    f, c, _ = world
    c.isolate_withholding(WEB, [FORENSIC])
    c.isolate_vm(DB)
    assert c.release_isolation(WEB)["status"] == "released"
    assert not any(n.startswith("glorfindel-quarantine-withheld-") for n in _quarantine(f)["rules"])
    assert _in(f, FORENSIC, DB_IP)
    c.isolate_vm(WEB)                                    # isolated anew, nothing asked: the address let in
    assert _in(f, FORENSIC, WEB_IP)


def test_a_deny_not_taken_off_makes_the_release_partial_and_is_retried(world, monkeypatch):
    f, c, _ = world
    c.isolate_withholding(WEB, [FORENSIC])
    real = c._delete_rule

    def refused(rg, nsg, name):
        return "403 refused" if name.startswith("glorfindel-quarantine-withheld-") else real(rg, nsg, name)
    monkeypatch.setattr(c, "_delete_rule", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial"
    assert any("forensic source withheld from this isolation not given back" in x for x in out["failed"])
    assert _load_isolation_state(WEB)["forensic_withheld"]["addresses"] == [FORENSIC]
    monkeypatch.setattr(c, "_delete_rule", real)
    assert c.release_isolation(WEB)["status"] == "released"
    assert not any(n.startswith("glorfindel-quarantine-withheld-") for n in _quarantine(f)["rules"])


def test_a_nic_without_an_address_is_said_not_withdrawn(world):
    _, c, _ = world
    placement = {"kind": "quarantine", "nic_id": "/x/networkInterfaces/web-nic", "ips": [],
                 "nsg_rg": "rg-app", "nsg_name": "nsg-q"}
    w = c._withhold_forensic([placement], [FORENSIC])["forensic_withheld"]
    assert not w["rules"] and w["not_withdrawn"] and "web-nic" in w["not_withdrawn"][0]
    note = forensic_source._withdrawal(FORENSIC, {"forensic_withheld": w, "drain": {"status": "drained"}})
    assert "not withdrawn on web-nic" in note and "the isolation does not hold against it" in note


def test_the_note_says_where_how_to_give_it_back_and_what_the_drain_cut(world):
    _, c, _ = world
    out = forensic_source.isolate(c, WEB, [FORENSIC])
    note = out["forensic_note"]
    assert out["forensic_signal_sources"] == [FORENSIC]
    assert note.startswith(f"the signal's address {FORENSIC} is a declared forensic source: withdrawn from "
                           "the forensic access of this isolation only"), note
    assert "glorfindel-quarantine-withheld-" in note and "the release gives it back" in note
    assert "delete that rule to give it back while the VM stays isolated" in note
    assert "containers, kernel tunnels and UDP not seen" in note


@pytest.mark.parametrize("drain, said", [
    ({"status": "drained"}, "host TCP sessions cut"),
    ({"status": "dry_run"}, "no cut ran"),
    (None, "no cut ran"),
    ({"status": "failed"}, "the cut did not end (failed)"),
])
def test_what_the_drain_did_is_said(drain, said):
    assert said in forensic_source._drain(drain)


class _Plain:
    """A provider without the hook (AWS, an adapter of 1.0): a plain isolation."""

    def __init__(self):
        self.calls = []

    def isolate_vm(self, resource_id):
        self.calls.append(resource_id)
        return {"status": "isolated", "resource_id": resource_id}


def test_without_the_hook_the_isolation_is_plain_and_says_it_does_not_hold():
    c = _Plain()
    out = forensic_source.isolate(c, WEB, [FORENSIC])
    assert c.calls == [WEB]
    assert out["forensic_note"] == forensic_source.NOT_HELD.format(ip=FORENSIC)


def test_nothing_to_withhold_is_a_plain_isolation(world):
    f, c, _ = world
    out = forensic_source.isolate(c, WEB, [])
    assert "forensic_withheld" not in out and "forensic_note" not in out
    assert _in(f, FORENSIC, WEB_IP)


@pytest.mark.parametrize("card, withheld", [
    ({"forensic_signal_sources": [FORENSIC], "forensic_note": "x"}, [FORENSIC]),
    ({"forensic_signal_sources": [FORENSIC], "forensic_sources_unread": "OSError: x"}, []),   # perhaps
    ({"forensic_signal_sources": ["198.51.100.0/28"]}, []),          # a prefix is never withdrawn
    ({}, []),
    (None, []),
])
def test_the_card_names_what_its_approval_withdraws(card, withheld):
    assert forensic_source.withheld_of_card(card) == withheld


def test_a_signal_read_as_perhaps_withdraws_nothing(monkeypatch):
    def unread():
        raise OSError("config unreadable")
    monkeypatch.setattr(config, "load_glorfindel_config", unread)
    assert forensic_source.withheld_of({"context": {"suspicious_ip": FORENSIC}}) == []


def test_the_signal_names_what_the_cycle_withdraws(world):
    assert forensic_source.withheld_of({"context": {"suspicious_ip": FORENSIC}}) == [FORENSIC]
    assert forensic_source.withheld_of({"context": {"suspicious_ip": "203.0.113.9"}}) == []


def test_an_approval_withdraws_what_its_card_said(tmp_path, monkeypatch):
    """The signed file (FS1): the card a human approves names the forensic source (ISO10c) — the watch
    withdraws it as the card said, and its receipt says where."""
    from glorfindel import escalations

    from . import test_action_queue_watch as fs1
    w = fs1.make_world(tmp_path, monkeypatch)
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text(DECLARED)
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [cfg])
    cid = escalations.record(signal_id="watch-rule-1", resource_id=fs1.WEB, action="isolate_vm",
                             escalation_type="mode_hold", reason="held",
                             forensic={"forensic_signal_sources": [FORENSIC], "forensic_note": "said"})
    card = next(e for e in escalations.all_escalations() if e["id"] == cid)
    doc = fs1._ask(w, "isolate_vm", card=card)
    assert [r["state"] for r in w["q"].poll()] == ["done"]
    f = w["fake"]
    assert not _in(f, FORENSIC, "10.0.0.4") and _in(f, OTHER, "10.0.0.4")
    note = fs1._receipt(w, doc)["result"]["forensic_note"]
    assert "withdrawn from the forensic access of this isolation only" in note, note


APP = vm_id("rg-app", "app")
APP_IPS = ("10.0.0.6", "10.0.0.7")


def test_a_partial_isolation_names_the_withdrawal_asked_and_the_next_whole_one_writes_it(world):
    """r1, 3: the isolation that withdraws the address fails on its second NIC (403): partial, nothing withdrawn
    yet. Its state names the address asked; the next whole isolation (the gesture the partial card asks for:
    `isolate_vm` with none asked, as the reassertion calls it) carries it — the deny written, the address no
    longer let in."""
    from azure.core.exceptions import HttpResponseError

    from glorfindel.response.policy import PartialActionError

    from .fake_azure import _error
    f, c, _ = world
    subnet = next(iter(f.subnets.values()))["id"]
    f.add_vm("rg-app", "app", [{"rg": "rg-app", "name": f"app-nic{i}", "ips": [ip], "subnet": subnet, "nsg": None}
                               for i, ip in enumerate(APP_IPS)])
    writes = []

    def chaos(op, phase, write):
        if op == "nic.write" and phase == "before":
            writes.append(1)
            if len(writes) == 2:                     # the second NIC put in quarantine: refused
                raise _error(HttpResponseError, 403, "(AuthorizationFailed) nic.write: refused")
    f.chaos = chaos
    with pytest.raises(PartialActionError):
        c.isolate_withholding(APP, [FORENSIC])
    state = _load_isolation_state(APP)
    assert state.get("partial") and state["forensic_withheld"]["addresses"] == [FORENSIC], state
    assert _in(f, FORENSIC, APP_IPS[0])                  # nothing withdrawn yet: the isolation is partial
    f.chaos = lambda *a: None
    assert c.isolate_vm(APP)["status"] == "isolated"
    assert not any(_in(f, FORENSIC, ip) for ip in APP_IPS) and _in(f, OTHER, APP_IPS[0])
    assert _load_isolation_state(APP)["forensic_withheld"]["addresses"] == [FORENSIC]


def _target(c, vm: str) -> dict:
    (t,) = c._get_vm_nic_targets("rg-app", vm, allow_no_nsg=True)
    return t


def test_the_quarantine_blocks_the_address_withheld(world):
    """r1, 2: the verification of a block reads whether the quarantine cuts the address off the NIC. The
    forensic source withheld from web's isolation: « blocks » there, its deny read on the NSG — still « open »
    for another forensic host, for db in quarantine without it, and once that deny is deleted."""
    f, c, _ = world
    c.isolate_withholding(WEB, [FORENSIC])
    c.isolate_vm(DB)
    web, db = _target(c, "web"), _target(c, "db")
    assert c._quarantine_blocks(web["quarantine"], FORENSIC, {}, web, WEB) == "blocks"
    assert c._quarantine_blocks(web["quarantine"], OTHER, {}, web, WEB) == "open"
    assert c._quarantine_blocks(db["quarantine"], FORENSIC, {}, db, DB) == "open"
    assert c._quarantine_blocks(web["quarantine"], "203.0.113.9", {}, web, WEB) == "blocks"
    for name in [n for n in _quarantine(f)["rules"] if n.startswith("glorfindel-quarantine-withheld-")]:
        del _quarantine(f)["rules"][name]
    assert _in(f, FORENSIC, WEB_IP)
    assert c._quarantine_blocks(web["quarantine"], FORENSIC, {}, web, WEB) == "open"


@pytest.mark.parametrize("weakened", [
    {"source_port_range": "80"},
    {"source_port_range": None, "source_port_ranges": ["80", "443"]},
    {"protocol": "Tcp"},
    {"priority": 125},                                  # after the forensic allow (120): Azure meets the allow first
    {"destination_address_prefixes": ["10.0.0.99"]},   # web's own address no longer among its destinations
])
def test_a_withheld_deny_weakened_by_hand_reads_open(world, weakened):
    """r2, 1: the deny withheld from web's isolation, narrowed by hand (a source port, a protocol, a place after
    the forensic allow, a destination address gone). The forensic allow lets the address in by what the deny no
    longer covers: « open », never « blocks » on a deny that no longer holds as it was written."""
    f, c, _ = world
    c.isolate_withholding(WEB, [FORENSIC])
    web = _target(c, "web")
    assert c._quarantine_blocks(web["quarantine"], FORENSIC, {}, web, WEB) == "blocks"
    [rule] = [r for n, r in _quarantine(f)["rules"].items() if n.startswith("glorfindel-quarantine-withheld-")]
    rule.update(weakened)
    assert c._quarantine_blocks(web["quarantine"], FORENSIC, {}, web, WEB) == "open"


def test_a_block_of_the_address_withheld_reads_held_by_the_quarantine(world):
    """r1, 2, through the verification itself: ops, on its own NSG, blocks the forensic host, then its isolation
    withdraws it (its NSG off the NIC, in quarantine). The quarantine cuts the address off: the block reads held,
    never « open » nor its rules lost behind the quarantine."""
    f, c, _ = world
    subnet = next(iter(f.subnets.values()))["id"]
    nsg = f.add_nsg("rg-app", "nsg-ops")
    ops = vm_id("rg-app", "ops")
    f.add_vm("rg-app", "ops", [{"rg": "rg-app", "name": "ops-nic", "ips": ["10.0.0.8"], "subnet": subnet, "nsg": nsg}])
    assert c.block_suspicious_ip(FORENSIC, ops, scope="vm")["status"] == "blocked"
    assert c.isolate_withholding(ops, [FORENSIC])["status"] == "isolated"
    assert not _in(f, FORENSIC, "10.0.0.8")
    check = c.verify_block_ip(FORENSIC, ops)
    assert check["verified"] is True, check
