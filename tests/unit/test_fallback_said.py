"""ISO7a (#1690): what the isolation by rules (the fallback) doesn't cover, said — never « verified ».

The fallback's deny pair is bounded to the NIC's own addresses on an NSG it shares. Five findings of the
isolation's registry (docs/design/registre-isolation.md), each red on main:
- R-A07: an allow of `VirtualNetwork` before the deny, the VNet in a numerically public range — the check read
  `VirtualNetwork` as the private ranges only, and said verified while the neighbours still reached the VM;
- R-A09: a NIC that forwards traffic (`enable_ip_forwarding`) — what it forwards is addressed to others, a deny
  bounded to its own addresses lets it through: said partial, never verified;
- R-A12: a NIC whose ip-configurations sit in two subnets — the deny on the first subnet's NSG leaves the other
  subnet's ip-configuration open: said partial;
- R-A08: another VNet's NIC with the same address behind the same NSG — the bounded deny cuts it too: said on the
  outcome, its card and in the journal, both VMs named, read after the deny is written; the placement unchanged (a
  question open to the maintainer: the registry's R-A08);
- R-C02: the orphan sweep's « partial listing » guard, extended to a subnet's NSG — a NIC the listing misses keeps
  its rule, said; a scale set's NIC, never listed and never ours, out of the comparison.
Nothing here writes more to Azure than main: no rule more, none moved, none taken off.

On the in-memory Azure (tests/unit/fake_azure.py): no cloud call, no model call. Flows read on the fake's NSGs (A0).
"""
from __future__ import annotations

import ipaddress
import logging

import pytest

from glorfindel import actions, escalations, readiness
from glorfindel.actions import AzureConnector

from . import fake_azure
from .fake_azure import AZURE_DNS, AZURE_IMDS, FakeAzure, LATERAL, _rule_record, key, nic_id, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")


def _connector(f: FakeAzure) -> AzureConnector:
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    readiness.record_assessment(readiness._verdict("web", []), WEB)
    return c


def _view(f: FakeAzure) -> dict:
    return {"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}


def _rules(f: FakeAzure) -> dict:
    """Every rule on every NSG, as Azure holds it: what a pass must leave as it is."""
    return {k: dict(g["rules"]) for k, g in f.nsgs.items()}


def _vnet_allow(direction: str, priority: int = 100):
    return _rule(f"allow-vnet-{direction[:2].lower()}", priority, dict(
        access="Allow", direction=direction, source_address_prefix="VirtualNetwork",
        destination_address_prefix="VirtualNetwork", destination_port_range="*"))


def _ways(f: FakeAzure) -> set:
    """web's open ways: (direction, peer, port)."""
    return {fl[2:5] for fl in open_flows(_view(f), WEB)}


def _watch_pass(c, mode="non_disruptive"):
    from glorfindel.cli import console
    from glorfindel.watch.passes import _watch_reassert_pass
    return _watch_reassert_pass(console, c, mode_override=mode)


# ── R-A07: `VirtualNetwork` holds the card's own addresses, whatever their range ───────────────────────────────────

def _vnet_world(monkeypatch, ip: str, allow: bool = True):
    """web (`ip`) behind its subnet's NSG, which allows VirtualNetwork → VirtualNetwork at 100, both ways."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    nsg = f.add_nsg("rg-net", "nsg-subnet", [_vnet_allow("Inbound"), _vnet_allow("Outbound")] if allow else [])
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", nsg)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": [ip], "subnet": subnet}])
    return f, _connector(f)


def test_virtualnetwork_before_the_deny_bypasses_a_vnet_in_a_public_range(monkeypatch):
    """The VNet in 20.40.0.0/16 (numerically public): the allow of VirtualNetwork passes before the deny bounded
    to 20.40.0.4 — the neighbour (10.9.9.9) still reaches web, and web it. Never « verified »: said bypassed, the
    allow named."""
    monkeypatch.setattr(fake_azure, "VNET_EXTRA", [ipaddress.ip_network("20.40.0.0/16")])
    f, c = _vnet_world(monkeypatch, "20.40.0.4")
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert ("in", LATERAL, 22) in _ways(f)                           # Azure lets it through
    v = c.verify_isolation(WEB)
    assert v["verified"] is False
    assert {s["rule"] for s in v["shadowed_by"]} >= {"allow-vnet-in"}
    assert "contournée" in v["error"]


def test_virtualnetwork_before_the_deny_in_a_private_range_is_said_as_before(monkeypatch):
    """The witness: in 10.0.0.0/8, VirtualNetwork always held the address — bypassed, as on main."""
    f, c = _vnet_world(monkeypatch, "10.0.0.4")
    c.isolate_vm(WEB)
    v = c.verify_isolation(WEB)
    assert v["verified"] is False and {s["rule"] for s in v["shadowed_by"]} >= {"allow-vnet-in"}


def test_a_vnet_in_a_public_range_without_an_allow_is_verified(monkeypatch):
    """No allow before the deny: nothing passes, verified — `own_vnet` reads the card's side, nothing more."""
    monkeypatch.setattr(fake_azure, "VNET_EXTRA", [ipaddress.ip_network("20.40.0.0/16")])
    f, c = _vnet_world(monkeypatch, "20.40.0.4", allow=False)
    c.isolate_vm(WEB)
    assert ("in", LATERAL, 22) not in _ways(f)
    assert c.verify_isolation(WEB)["verified"] is True


# ── R-A09: a NIC that forwards traffic ────────────────────────────────────────────────────────────────────────────

def _forwarding_world(monkeypatch, forwarding: bool = True, own_nsg: bool = False):
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", f.add_nsg("rg-net", "nsg-subnet"))
    own = f.add_nsg("rg-app1", "nsg-web") if own_nsg else None
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own, "forwarding": forwarding}])
    return f, _connector(f)


def test_a_forwarding_nic_behind_a_shared_nsg_is_said_partial(monkeypatch):
    """web forwards traffic (an appliance): the deny bounded to 10.0.0.4 cuts what is addressed to it, never what
    it forwards. Said partial, the reason given — not « verified », and nothing rewritten for it."""
    f, c = _forwarding_world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    v = c.verify_isolation(WEB)
    assert v["verified"] is False
    assert [g["nic"] for g in v["fallback_gaps"]] == ["web-nic"]
    assert any("forwards traffic" in w for w in v["fallback_gaps"][0]["why"])
    assert "isolation partial" in v["error"] and "forwards traffic" in v["error"]
    assert not v.get("uncovered_nics") and not v.get("missing_rules") and not v.get("shadowed_by")
    before = _rules(f)
    _watch_pass(c)
    assert _rules(f) == before                                       # said, never written over


def test_a_forwarding_nic_on_its_own_nsg_is_said_partial_too(monkeypatch):
    """Its own NSG, not shared: the deny is bounded to its addresses there too (`_scope_to_nic`) — partial."""
    f, c = _forwarding_world(monkeypatch, own_nsg=True)
    c.isolate_vm(WEB)
    v = c.verify_isolation(WEB)
    assert v["verified"] is False and any("forwards traffic" in w for w in v["fallback_gaps"][0]["why"])


def test_an_any_any_pair_and_a_plain_nic_stay_verified(monkeypatch):
    """The witnesses: a pair any/any on its own NSG (an earlier version's) cuts what it forwards too; a NIC that
    doesn't forward is covered by its addresses."""
    f, c = _forwarding_world(monkeypatch, own_nsg=True)
    c.isolate_vm(WEB)
    nsg = f.nsgs[key(f.nics[key(nic_id("rg-app1", "web-nic"))]["nsg"])]
    for name, rec in list(nsg["rules"].items()):
        side = "destination" if rec["direction"].lower() == "inbound" else "source"
        FakeAzure._put_rule(nsg, _rule_record(_rule(name, rec["priority"], dict(
            access="Deny", direction=rec["direction"], destination_port_range="*",
            **{f"{side}_address_prefix": "*", f"{'source' if side == 'destination' else 'destination'}_address_prefix":
               "*"}))))
    v = c.verify_isolation(WEB)
    assert v["verified"] is True and "fallback_gaps" not in v
    f, c = _forwarding_world(monkeypatch, forwarding=False)
    c.isolate_vm(WEB)
    v = c.verify_isolation(WEB)
    assert v["verified"] is True and "fallback_gaps" not in v


# ── R-A12: ip-configurations in two subnets ───────────────────────────────────────────────────────────────────────

def _two_subnets(monkeypatch, own_nsg: bool = False, second: bool = True):
    """web's NIC: 10.0.0.4 in `app` (nsg-subnet) and 10.0.1.4 in `data` (nsg-data)."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    app = f.add_subnet("rg-net", "vnet-hub", "app", f.add_nsg("rg-net", "nsg-subnet"))
    data = f.add_subnet("rg-net", "vnet-hub", "data", f.add_nsg("rg-net", "nsg-data"))
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "subnet": app,
                                 "ips": ["10.0.0.4", "10.0.1.4"] if second else ["10.0.0.4"],
                                 "ip_subnets": {"10.0.1.4": data} if second else {},
                                 "nsg": f.add_nsg("rg-app1", "nsg-web") if own_nsg else None}])
    return f, _connector(f)


def test_a_nic_in_two_subnets_is_said_partial(monkeypatch):
    """The deny lands on the first subnet's NSG: 10.0.1.4, behind nsg-data, is still reached. Said partial."""
    f, c = _two_subnets(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    flows = {fl[1:5] for fl in open_flows(_view(f), WEB)}
    assert ("10.0.1.4", "in", LATERAL, 22) in flows                 # Azure lets the second through
    assert ("10.0.0.4", "in", LATERAL, 22) not in flows              # the first held
    v = c.verify_isolation(WEB)
    assert v["verified"] is False
    assert any("several subnets" in w and "rg-net/nsg-subnet" in w for w in v["fallback_gaps"][0]["why"])
    before = _rules(f)
    _watch_pass(c)
    assert _rules(f) == before


@pytest.mark.parametrize("own_nsg,second", [(False, False), (True, True)])
def test_one_subnet_or_the_nics_own_nsg_stays_verified(monkeypatch, own_nsg, second):
    """The witnesses: one ip-configuration, or two subnets with the deny on the NIC's own NSG (every
    ip-configuration crosses it)."""
    f, c = _two_subnets(monkeypatch, own_nsg=own_nsg, second=second)
    c.isolate_vm(WEB)
    assert "10.0.1.4" not in {fl[1] for fl in open_flows(_view(f), WEB) if fl[3] not in (AZURE_DNS, AZURE_IMDS)}
    v = c.verify_isolation(WEB)
    assert v["verified"] is True and "fallback_gaps" not in v


# ── R-A08: the same address in another VNet, behind the same NSG ─────────────────────────────────────────────────

def _twin_world(monkeypatch, twin: bool = True):
    """web in vnet-hub/app and twin in vnet-twin/app — both at 10.0.0.4, both behind nsg-subnet."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    nsg = f.add_nsg("rg-net", "nsg-subnet")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", nsg)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet}])
    if twin:
        f.add_vm("rg-app2", "twin", [{"rg": "rg-app2", "name": "twin-nic", "ips": ["10.0.0.4"],
                                      "subnet": f.add_subnet("rg-net", "vnet-twin", "app", nsg)}])
    return f, _connector(f)


def test_the_same_address_in_another_vnet_is_said_both_vms_named(monkeypatch, caplog):
    """The bounded deny for web cuts twin too (an NSG compares addresses, not VNets): said on the outcome, on the
    notification's note and in the journal, both VMs named. The placement as on main: twin still cut (the question
    open to the maintainer, the registry's R-A08)."""
    from glorfindel.agent import _platform_note
    f, c = _twin_world(monkeypatch)
    twin = vm_id("rg-app2", "twin")
    designed = open_flows(_view(f), twin)
    with caplog.at_level(logging.WARNING):
        out = c.isolate_vm(WEB)
    assert out["status"] == "isolated"
    assert [(s["vm"], s["nic"], s["ip"]) for s in out["same_address"]] == [("twin", "twin-nic", "10.0.0.4")]
    note = out["same_address_note"]
    assert "web" in note and "twin" in note and "10.0.0.4" in note and "rg-net/nsg-subnet" in note
    assert note in _platform_note(out)
    assert any("web" in r.getMessage() and "twin" in r.getMessage() for r in caplog.records)
    assert open_flows(_view(f), twin) != designed                    # the placement unchanged: twin cut
    ours = {(k.rsplit("/", 1)[-1], n) for k, g in f.nsgs.items() for n in g["rules"] if n.startswith("glorfindel-")}
    assert len(ours) == 2 and {k for k, _ in ours} == {"nsg-subnet"}  # one pair, where main puts it


def test_the_same_address_is_read_after_the_deny_is_written(monkeypatch):
    """The NSG's associations and the subscription's NICs are read once the deny pair is on Azure: a read that
    changes nothing of the placement (and that a 429 slows down) never delays the containment."""
    f, c = _twin_world(monkeypatch)
    calls = []
    f.chaos = lambda op, phase, write: calls.append(op) if phase == "before" else None
    out = c.isolate_vm(WEB)
    assert [s["vm"] for s in out["same_address"]] == ["twin"]
    writes = [i for i, op in enumerate(calls) if op == "rule.write"]
    assert len(writes) == 2 and max(writes) < calls.index("nsg.get") < calls.index("nic.list")


def test_the_same_address_is_said_on_the_card_of_a_failed_check(monkeypatch):
    """The check fails (an allow of VirtualNetwork before the deny): the card « verification_failed » names twin
    too — not only the announcement of a verified isolation."""
    from glorfindel.agent import escalate_to_human, verify_action
    from .test_agent_nodes import _state
    f, c = _twin_world(monkeypatch)
    nsg = f.nsgs[key(f.subnets[key(f.nics[key(nic_id("rg-app1", "web-nic"))]["subnet"])]["nsg"])]
    for r in (_vnet_allow("Inbound"), _vnet_allow("Outbound")):
        FakeAzure._put_rule(nsg, _rule_record(r))
    out = c.isolate_vm(WEB)
    state = {**_state(action="isolate_vm"), "outcome": out}
    state["signal"] = {**state["signal"], "resource_id": WEB}
    result = verify_action(state, connector=c)
    assert result["outcome"]["verified"] is False and result["escalate"] is True
    escalate_to_human(result)
    [card] = [e for e in escalations.pending() if e.get("escalation_type") == "verification_failed"]
    assert "twin" in card["reason"] and "10.0.0.4" in card["reason"] and "web" in card["reason"]


def test_no_other_vnet_says_nothing(monkeypatch):
    """The witness: nothing behind the NSG outside web's VNet — nothing said, the NICs never listed."""
    f, c = _twin_world(monkeypatch, twin=False)
    calls = []
    real = f.network.network_interfaces.list_all
    monkeypatch.setattr(f.network.network_interfaces, "list_all", lambda: calls.append(1) or real())
    out = c.isolate_vm(WEB)
    assert "same_address" not in out and "same_address_note" not in out and not calls


def test_the_nic_listing_unread_is_said_unknown(monkeypatch):
    """The NIC listing refused: whether twin is cut is not known — said, never « nobody »."""
    f, c = _twin_world(monkeypatch)

    def refused():
        raise RuntimeError("(AuthorizationFailed) networkInterfaces: the client does not have authorization")
    monkeypatch.setattr(f.network.network_interfaces, "list_all", refused)
    out = c.isolate_vm(WEB)
    assert out["status"] == "isolated" and "same_address" not in out
    assert "not known" in out["same_address_note"] and "AuthorizationFailed" in out["same_address_note"]


# ── R-C02: the partial listing's guard, behind a subnet's NSG ─────────────────────────────────────────────────────

def test_a_subnet_nsg_whose_nic_is_missing_from_the_listing_keeps_its_rules(monkeypatch):
    """web isolated behind its subnet's NSG, its state lost; the NIC listing misses web's NIC (no read right on its
    resource group); twin, in another VNet behind the same NSG, holds 10.0.0.4. The NSG names no NIC (a subnet's):
    on main, the rule read as an orphan cutting twin and was taken off — web's isolation with it. The subnet's
    ip-configurations name web's NIC: the listing is partial, the rule kept, said."""
    f, c = _twin_world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    actions._clear_isolation_state(WEB)
    real = f.network.network_interfaces.list_all
    hidden = key(nic_id("rg-app1", "web-nic"))
    monkeypatch.setattr(f.network.network_interfaces, "list_all", lambda: [n for n in real() if key(n.id) != hidden])
    orphans = c.find_orphan_rules()
    assert orphans and all(o["cut"] and o["removable"] is False and "missing from the NIC listing" in o["kept"]
                           and "web-nic" in o["kept"] for o in orphans)
    before = _rules(f)
    _watch_pass(c)
    assert _rules(f) == before                                       # nothing taken off
    cards = [e for e in escalations.all_escalations() if e.get("escalation_type") == "orphan_rule"]
    assert cards and all("missing from the NIC listing" in e["reason"] for e in cards)


def test_a_subnet_nsg_with_every_nic_listed_still_sweeps(monkeypatch):
    """The witness: web deleted (its NIC gone from Azure, not only from the listing), twin cut by its rule — an
    orphan, taken off as on main."""
    f, c = _twin_world(monkeypatch)
    c.isolate_vm(WEB)
    for n in f.vms.pop(key(WEB))["nics"]:
        f.nics.pop(key(n))
    actions._clear_isolation_state(WEB)
    _watch_pass(c)
    assert not any(n.startswith("glorfindel-") for g in f.nsgs.values() for n in g["rules"])


@pytest.mark.parametrize("scale_set", [True, False])
def test_a_scale_set_nic_behind_the_subnet_never_holds_the_sweep(monkeypatch, scale_set):
    """A scale set's ip-configuration in web's subnet (an AKS node pool's): Azure lists it on the subnet, never in
    the NIC listing — and Glorfindel never isolates a scale set. web deleted, twin cut by its rule: the orphan taken
    off, as on main (the legitimate lift goes). The witness: an ordinary NIC missing from the listing keeps the
    rule, said, as before."""
    f, c = _twin_world(monkeypatch)
    hub = f.nics[key(nic_id("rg-app1", "web-nic"))]["subnet"]
    if scale_set:
        f.add_scale_set_ip_config(hub, "rg-aks", "aks-pool")
    else:
        f.add_vm("rg-app3", "batch", [{"rg": "rg-app3", "name": "batch-nic", "ips": ["10.0.0.9"], "subnet": hub}])
        real = f.network.network_interfaces.list_all
        hidden = key(nic_id("rg-app3", "batch-nic"))
        monkeypatch.setattr(f.network.network_interfaces, "list_all",
                            lambda: [n for n in real() if key(n.id) != hidden])
    c.isolate_vm(WEB)
    for n in f.vms.pop(key(WEB))["nics"]:
        f.nics.pop(key(n))
    actions._clear_isolation_state(WEB)
    _watch_pass(c)
    ours = [n for g in f.nsgs.values() for n in g["rules"] if n.startswith("glorfindel-")]
    if scale_set:
        assert not ours                                              # taken off: twin freed
    else:
        assert ours                                                  # kept, said
        cards = [e for e in escalations.all_escalations() if e.get("escalation_type") == "orphan_rule"]
        assert cards and all("missing from the NIC listing" in e["reason"] and "batch-nic" in e["reason"]
                             for e in cards)
