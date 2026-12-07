"""ISO22 (#1725): what a release keeps, said — the deny it keeps cuts, the rules a deleted VM leaves.

R-C15 (#390, D79's review): an older version's deny-all (`glorfindel-isolation-deny-all`, on `*`)
holds back a rule of ours someone turned into an allow for another VM given that NSG: the release
keeps the deny (I4C) and named the turned rule, never that the deny itself denies that VM, on every
port of its side. The card now says the deny stays, what it denies on which ports (as long as no rule
before it allows), the VM holding that address today (or that it could not be read), that it holds for
every NIC its NSG governs, and the gesture that takes it off.

On the in-memory Azure (fake_azure.py): no Azure call. The oracles are what the release says and the
fake's rules and flows, unchanged — never a code marker (A0).
"""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

from glorfindel import actions
from glorfindel.actions import AzureConnector
from glorfindel.response.state import _load_isolation_state

from .fake_azure import FakeAzure, key, nic_id, open_flows, vm_id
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
    """The deny-all stays (I4C, as before) and the card says so: it denies 10.0.0.5 on every port,
    inbound from any address, as long as no rule before it allows, the VM holding that address now
    (rg-app1/api), that it holds for every NIC its NSG governs, and how to take it off."""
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
    assert "it denies 10.0.0.5 on every port, inbound from any address, as long as no rule before it allows" \
        in said, said
    assert "it holds for every NIC its NSG governs, not that one alone" in said, said
    assert "held now by VM rg-app1/api (NIC api-nic)" in said, said
    assert "To take it off: deal with the turned rule as said above, then run the release" in said, said
    state = _load_isolation_state(WEB) or {}
    assert any("denies 10.0.0.5 on every port" in x for x in state.get("release_failed") or []), state


def test_a_kept_deny_narrowed_to_one_port_is_never_said_to_cut_every_port(monkeypatch):
    """Someone narrowed the older deny to port 22: it still denies every address on that port (kept,
    as before), and the card says « port 22 », never « every port »."""
    f, c, g = _world(monkeypatch, port="22")
    before = dict(g["rules"])
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    _kept_as_today(g, before)
    said = _said(out)
    assert "it denies 10.0.0.5 on port 22, inbound" in said, said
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


# ── R-C07: the release of a deleted VM with no state ────────────────────────────────────────────────
#
# web isolated on its subnet's NSG (shared with app), then deleted with its NIC, its state lost (a
# crash, a home wiped). Its release knew no NIC to look for (`_known_nics`: the state's), said
# `released` and nothing of the pair named for web-nic left on the subnet's NSG. ISO22 named them;
# since ISO22b (Jonathan's decision of 07/12, Q30 B) it takes them off, `released` kept (Q31 A), and
# `left` says only what could not go (tests/unit/test_gone_rules_taken_off.py: the guards).

APP = vm_id("rg-app2", "app")


def _shared(monkeypatch):
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    subnet_nsg = f.add_nsg("rg-net", "nsg-subnet")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", subnet_nsg)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": None}])
    f.add_vm("rg-app2", "app", [{"rg": "rg-app2", "name": "app-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                 "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, f.nsgs[key(subnet_nsg)]


def _gone_without_state(f, vm):
    for n in f.vms.pop(key(vm))["nics"]:
        f.nics.pop(key(n))
    actions._clear_isolation_state(vm)


def _ours(g: dict) -> dict:
    return {n: dict(r) for n, r in g["rules"].items() if n.startswith("glorfindel-")}


def test_a_deleted_vm_without_state_takes_off_the_rules_left_for_its_nic(monkeypatch):
    """The fact (R-C07): web gone, its state lost, the pair named for web-nic stays on the subnet's
    NSG. The release still says `released`, takes the pair off (ISO22b) and names it under `taken_off`;
    nothing is `left`, app's flows unchanged."""
    f, c, g = _shared(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    left = _ours(g)
    assert len(left) == 2 and all("web-nic" in n for n in left), sorted(left)
    _gone_without_state(f, WEB)
    flows = _flows(f, APP)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _ours(g) == {}, "a rule of web's stayed"
    assert _flows(f, APP) == flows, "app's flows changed"
    assert "left" not in out, out
    assert sorted(out.get("taken_off") or []) == sorted(f"rg-net/nsg-subnet/{n}" for n in left), out


def test_a_homonyms_rules_are_never_said_the_deleted_vms(monkeypatch):
    """web in another group, web-2 in web's: both isolated on the same NSG, alive. Their names start
    like the deleted web's; their mark is their own NIC's — never taken as web's, never touched."""
    f, c, g = _shared(monkeypatch)
    subnet = next(iter(f.subnets.values()))["id"]
    other = f.add_vm("rg-b", "web", [{"rg": "rg-b", "name": "web-nic", "ips": ["10.0.0.6"], "subnet": subnet,
                                      "nsg": None}])
    web2 = f.add_vm("rg-app1", "web-2", [{"rg": "rg-app1", "name": "2-web-nic", "ips": ["10.0.0.7"],
                                          "subnet": subnet, "nsg": None}])
    for vm in (WEB, other, web2):
        assert c.isolate_vm(vm)["status"] == "isolated"
    # web's own, by the hash of its NIC's id (SEC-H's 128 bits), computed here — not the code's.
    mark = hashlib.sha256(nic_id("rg-app1", "web-nic").lower().encode()).hexdigest()[:32]
    mine = {n for n in _ours(g) if n.removesuffix("-out").endswith(mark)}
    _gone_without_state(f, WEB)
    before = _ours(g)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert len(mine) == 2 and len(before) == 6, sorted(before)
    assert _ours(g) == {n: r for n, r in before.items() if n not in mine}, "a homonym's rule taken off, or changed"
    assert sorted(x.rsplit("/", 1)[-1] for x in out.get("taken_off") or []) == sorted(mine), out
    assert "left" not in out, out


def test_a_nic_kept_on_no_vm_has_its_rules_taken_off(monkeypatch):
    """`az vm delete` keeps the NIC by default, detached: no VM holds it, its rules go as I7S takes a
    known NIC's (ISO22b) — nothing left."""
    f, c, g = _shared(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    f.vms.pop(key(WEB))
    actions._clear_isolation_state(WEB)
    out = c.release_isolation(WEB)
    assert out["status"] == "released" and _ours(g) == {}, out
    assert len(out.get("taken_off") or []) == 2 and "left" not in out, out


def test_an_unreadable_nsg_listing_is_said(monkeypatch):
    """The NSGs can't be listed: nothing found is not nothing there — said."""
    f, c, g = _shared(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    _gone_without_state(f, WEB)

    def refused():
        raise RuntimeError("(AuthorizationFailed) no read on the NSGs")
    monkeypatch.setattr(f.network.network_security_groups, "list_all", refused)
    before = _ours(g)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _ours(g) == before, "the release took a rule off, or changed one"
    said = " ".join(out.get("left") or [])
    assert "were not looked for (NSG listing unreadable" in said, out


def test_a_reading_that_breaks_never_breaks_the_release(monkeypatch):
    """web's NIC kept, read back with a VM reference that is no full ARM id: the reading of the rules
    left breaks. The release answers `released` as before ISO22, takes nothing off, and says the rules
    were not looked for — never an exception in place of the release."""
    f, c, g = _shared(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    f.vms.pop(key(WEB))
    actions._clear_isolation_state(WEB)
    nics, get = f.network.network_interfaces, f.network.network_interfaces.get

    def odd(rg, name):
        n = get(rg, name)
        if name.lower() == "web-nic":
            n.virtual_machine = SimpleNamespace(id="web")
        return n
    monkeypatch.setattr(nics, "get", odd)
    before = _ours(g)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _ours(g) == before, "the release took a rule off, or changed one"
    said = " ".join(out.get("left") or [])
    assert "web deleted: the rules named for NICs no local record names were not looked for" in said, out
