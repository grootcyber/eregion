"""ISO22 (#1725): what a release keeps, said — the deny it keeps cuts, the rules a deleted VM leaves.

R-C15 (#390, D79's review): an older version's deny-all (`glorfindel-isolation-deny-all`, on `*`)
holds back a rule of ours someone turned into an allow for another VM given that NSG: the release
keeps the deny (I4C) and named the turned rule, never that the deny itself cuts that VM, on every
port of its side. The card now says the deny stays, what it cuts on which ports, the VM holding that
address today (or that it could not be read), and the gesture that takes it off.

On the in-memory Azure (fake_azure.py): no Azure call. The oracles are what the release says and the
fake's rules and flows, unchanged — never a code marker (A0).
"""
from __future__ import annotations

import json

from glorfindel import actions
from glorfindel.actions import AzureConnector
from glorfindel.response.state import _load_isolation_state

from .fake_azure import FakeAzure, key, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")
API = vm_id("rg-app1", "api")
FIXED = AzureConnector.ISOLATION_RULE_NAME
TURNED = "glorfindel-block-192-0-2-7-api-nic"


def _deny_all(name: str, direction: str, port: str = "*"):
    return _rule(name, 100, dict(access="Deny", direction=direction, source_address_prefix="*",
                                 destination_address_prefix="*", destination_port_range=port))


def _world(monkeypatch, port: str = "*"):
    """web isolated on its NSG by an older version (the deny-all pair, its single-NSG state); api
    given that NSG since, at 10.0.0.5; a block rule of ours aimed at api (192.0.2.7 → 10.0.0.5)
    turned into an allow by someone. `port`: the inbound deny's ports (a deny narrowed by hand)."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    turned = _rule(TURNED, 200, dict(access="Allow", direction="Inbound", source_address_prefix="192.0.2.7",
                                     destination_address_prefix="10.0.0.5", destination_port_range="*"))
    nsg = f.add_nsg("rg-app1", "nsg-web-nic", [_deny_all(FIXED, "Inbound", port),
                                               _deny_all(f"{FIXED}-out", "Outbound"), turned])
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": nsg}])
    d = actions._ISOLATION_STATE_DIR
    d.mkdir(parents=True, exist_ok=True)
    (d / "web.json").write_text(json.dumps({
        "resource_id": WEB, "nsg_rg": "rg-app1", "nsg_name": "nsg-web-nic", "rule_names": [FIXED, f"{FIXED}-out"],
        "bumped": [], "isolated_at": "2026-05-01T00:00:00+00:00"}))
    f.add_vm("rg-app1", "api", [{"rg": "rg-app1", "name": "api-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                 "nsg": nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, f.nsgs[key(nsg)]


def _flows(f, vm):
    return open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}, vm)


def _said(out: dict) -> str:
    return " ".join(out.get("failed") or [])


def _kept_as_today(g: dict, before: dict) -> None:
    """What the release writes is what it wrote before ISO22: the deny-all kept as it was, its
    `-out` gone (nothing hangs on it), the turned rule untouched — nothing else."""
    assert g["rules"][FIXED] == before[FIXED], "the kept deny was changed"
    assert g["rules"][TURNED] == before[TURNED], "the turned rule was changed"
    assert set(g["rules"]) == set(before) - {f"{FIXED}-out"}, sorted(g["rules"])


def test_the_kept_deny_all_is_said_to_cut_the_vm_holding_the_address_on_every_port(monkeypatch):
    """The deny-all stays (I4C, as before) and the card says so: it cuts 10.0.0.5 on every port,
    inbound from any address, the VM holding that address now (rg-app1/api), and how to take it off."""
    f, c, g = _world(monkeypatch)
    before, flows = dict(g["rules"]), _flows(f, API)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    _kept_as_today(g, before)
    # Inbound, what the kept deny and the turned rule decide: unchanged. Outbound opens with `-out`
    # gone, as before ISO22 (what only that leftover of web's closed — I4 admits it).
    assert {x for x in _flows(f, API) if x[2] == "in"} == {x for x in flows if x[2] == "in"}, "api's inbound changed"
    said = _said(out)
    assert f"{FIXED} gardée" in said and TURNED in said, said
    assert f"This deny ({FIXED}) stays" in said, said
    assert "cuts 10.0.0.5 off on every port, inbound from any address" in said, said
    assert "held now by VM rg-app1/api (NIC api-nic)" in said, said
    assert "To take it off: deal with the turned rule as said above, then run the release" in said, said
    state = _load_isolation_state(WEB) or {}
    assert any("cuts 10.0.0.5 off on every port" in x for x in state.get("release_failed") or []), state


def test_a_kept_deny_narrowed_to_one_port_is_never_said_to_cut_every_port(monkeypatch):
    """Someone narrowed the older deny to port 22: it still cuts every address on that port (kept,
    as before), and the card says « port 22 », never « every port »."""
    f, c, g = _world(monkeypatch, port="22")
    before = dict(g["rules"])
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    _kept_as_today(g, before)
    said = _said(out)
    assert "cuts 10.0.0.5 off on port 22, inbound" in said, said
    assert "every port" not in said, said


def test_an_address_no_read_vm_holds_is_said_as_such(monkeypatch):
    """api's NIC outlived its VM: the listing names no VM for 10.0.0.5. The card says the VM holding
    it could not be read — never a VM it guessed."""
    f, c, g = _world(monkeypatch)
    del f.vms[key(API)]
    before = dict(g["rules"])
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    _kept_as_today(g, before)
    said = _said(out)
    assert "the VM holding it could not be read (NIC api-nic)" in said, said
    assert "held now by VM" not in said, said


def test_nothing_turned_nothing_kept_nothing_said(monkeypatch):
    """Nothing turned behind the deny-all: the release takes the pair off as it always did, and
    says no cut (no deny kept for nothing, A0)."""
    f, c, g = _world(monkeypatch)
    g["rules"].pop(TURNED)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert "This deny" not in json.dumps(out), out
