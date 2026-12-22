"""ISO24 (#392, R-C05): `reset --from-azure` looks away from a NIC it takes out of our quarantine.

The reset reads first, then writes. A NIC in our quarantine whose original is « none » (an isolation found
it bare) is bare only once the reset itself has lifted its quarantine: its bare NICs were counted before,
so a rule of its isolation an earlier release kept on the NSG it carried before (I4C: turned into an allow
for another VM, said then; the state that knew it lost since) was looked for nowhere — `swept` said, the
rule left, the state cleared, nothing said (I3). The release says it (D80): it reads the NICs again after
its writes. And the quarantine NSG the reset takes a NIC out of was not read for that NIC's rules (written
while that NSG had lost our tag, I3R): `swept`, the pair left there. Now the NICs the reset lifts to « none »
are searched as bare ones (`_away_split`, `lifted`), the aperçu says what it finds, and the quarantine NSG
each NIC leaves is read for its rules, taken off only once the NIC is out of it — never a rule of a VM's
other NIC that stays in it (`glorfindel/providers/azure/away.py`, `_reset_originals`).

On the in-memory Azure (fake_azure.py): no Azure call. Oracles: what the reset returns and says, the state
file, the rules an NSG holds and the flows the fake's evaluation lets through — never a mark of the code.
"""
from __future__ import annotations

import pytest

from glorfindel.actions import AzureConnector, _clear_isolation_state, _load_isolation_state

from .fake_azure import FakeAzure, _rule_record, key, nic_id, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")
NIC = nic_id("rg-app1", "web-nic")
TWIN = vm_id("rg-other", "web")                 # a homonym: same VM and NIC names, another group
TWIN_NIC = nic_id("rg-other", "web-nic")


def _connector(f: FakeAzure) -> AzureConnector:
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return c


def _put(f, nsg: str, name: str, priority: int, access: str, direction: str, src: str, dst: str) -> None:
    f._put_rule(f.nsgs[key(nsg)], _rule_record(_rule(name, priority, dict(
        access=access, direction=direction, source_address_prefix=src, destination_address_prefix=dst,
        destination_port_range="*"))))


def _iso(vm: str = "web", nic: str = "web-nic", nid: str = NIC) -> str:
    """The NIC's first isolation name (its hash: no other NIC's)."""
    return AzureConnector()._placement_rule_bases("glorfindel-iso", vm, nic, nid)[0]


def _ours(f, nsg: str) -> list[str]:
    return sorted(n for n in f.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-iso"))


def _lifted_to_none(monkeypatch, turned: bool = False, twin: bool = False):
    """web on its NIC's NSG nsg-web (A), batch on A too at 10.0.0.5. web isolated by rules on A; with
    `turned`, its inbound rule turned by someone into an allow toward batch, and a release that kept it
    (`release_partial`, said). Then the state lost, A taken off web's NIC by someone, and web isolated
    again: found bare, it goes into our quarantine, its original « none ». `twin`: a homonym of web (rg-other)
    on A too, isolated by rules there. Returns the world, the connector, A, the quarantine NSG, the flows web
    had before anything."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    a = f.add_nsg("rg-app1", "nsg-web")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": a}])
    f.add_vm("rg-new", "batch", [{"rg": "rg-new", "name": "batch-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                  "nsg": a}])
    if twin:
        f.add_vm("rg-other", "web", [{"rg": "rg-other", "name": "web-nic", "ips": ["10.0.0.6"], "subnet": subnet,
                                      "nsg": a}])
    c = _connector(f)
    before = open_flows(f.snapshot(), WEB)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    if twin:
        assert c.isolate_vm(TWIN)["status"] == "isolated"
    if turned:
        _put(f, a, _iso(), 100, "Allow", "Inbound", "*", "10.0.0.5")
        out = c.release_isolation(WEB)
        assert out["status"] == "release_partial" and any("gardée" in s for s in out["failed"]), out
    _clear_isolation_state(WEB)
    f.nics[key(NIC)]["nsg"] = None
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    q = f.nics[key(NIC)]["nsg"]
    assert "quarantine" in q
    assert _load_isolation_state(WEB)["placements"][0]["original_nsg_id"] is None
    return f, c, a, q, before


# ── #392: a NIC the reset lifts to « none », its rule on the NSG it carried before ─────────────────────────

def test_a_turned_rule_kept_on_the_nsg_the_nic_carried_is_said_never_swept(monkeypatch):
    """On main: `swept`, the rule left on A, the state cleared, nothing said. Now the rule, kept by the
    guard (it opens batch), is said « gardée » with A named; `swept_partial`, the state kept, marked."""
    f, c, a, q, _ = _lifted_to_none(monkeypatch, turned=True)
    out = c.sweep_vm_rules(WEB)
    assert f.nics[key(NIC)]["nsg"] is None                       # out of the quarantine, to « none »
    assert out["status"] == "swept_partial", out
    said = [s for s in out["failed"] if _iso() in s]
    assert len(said) == 1 and "gardée" in said[0] and "nsg-web" in said[0], out
    assert _ours(f, a) == [_iso()]                               # left where it is
    state = _load_isolation_state(WEB)
    assert state is not None and any(_iso() in s for s in state["release_failed"]), state


def test_the_aperçu_says_it_and_writes_nothing(monkeypatch):
    """`--dry-run`: the rule said before the confirmation, as the reset will say it; nothing written —
    the NIC still in quarantine, A as it was, the state as it was."""
    f, c, a, q, _ = _lifted_to_none(monkeypatch, turned=True)
    world, state = f.snapshot(), _load_isolation_state(WEB)
    out = c.sweep_vm_rules(WEB, dry_run=True)
    assert out["status"] == "dry_run", out
    assert any(_iso() in s and "gardée" in s and "nsg-web" in s for s in out["failed"]), out
    assert f.snapshot() == world and _load_isolation_state(WEB) == state


def test_a_deny_pair_left_on_the_nsg_the_nic_carried_goes(monkeypatch):
    """The first isolation's pair, left on A when the state was lost, aimed at web's own address: on main,
    `swept` with the pair left — A put back on web's NIC (a redeploy) cut web off in silence. Taken off now,
    the aperçu naming it first: A put back, web has the flows it had."""
    f, c, a, q, before = _lifted_to_none(monkeypatch)
    assert _ours(f, a) == sorted([_iso(), f"{_iso()}-out"])
    preview = c.sweep_vm_rules(WEB, dry_run=True)
    assert {f"rg-app1/nsg-web/{_iso()}", f"rg-app1/nsg-web/{_iso()}-out"} <= set(preview["deleted"]), preview
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert _ours(f, a) == [] and _load_isolation_state(WEB) is None
    f.nics[key(NIC)]["nsg"] = a
    assert open_flows(f.snapshot(), WEB) == before


# ── the rule that comes first: never more open, never more silent, never more disruptive ──────────────────

def test_a_homonyms_pair_and_a_third_partys_rule_stay(monkeypatch):
    """A homonym of web (same VM and NIC names, another group) isolated on A, and a deny of the customer's
    aimed at web's address under its own name: neither is web's by its mark — both stay as they were; web's
    pair alone goes."""
    f, c, a, q, _ = _lifted_to_none(monkeypatch, twin=True)
    _put(f, a, "customer-deny-web", 300, "Deny", "Inbound", "*", "10.0.0.4")
    twin = _iso("web", "web-nic", TWIN_NIC)
    others = {n: dict(r) for n, r in f.nsgs[key(a)]["rules"].items() if n not in (_iso(), f"{_iso()}-out")}
    assert {twin, f"{twin}-out", "customer-deny-web"} <= set(others)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert {n: dict(r) for n, r in f.nsgs[key(a)]["rules"].items()} == others


def test_an_unreadable_listing_is_said_never_swept(monkeypatch):
    """The subscription's NSGs can't be listed: the lifted NIC's rules looked for nowhere — nothing found
    is not nothing there (A0). Said, the NIC named, `swept_partial`; the state kept; the rule untouched."""
    f, c, a, q, _ = _lifted_to_none(monkeypatch, turned=True)

    def refused():
        raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
    monkeypatch.setattr(f.network.network_security_groups, "list_all", refused)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert any("web-nic" in s and "non cherchées" in s for s in out["failed"]), out
    assert _ours(f, a) == [_iso()] and _load_isolation_state(WEB) is not None


def test_an_unreadable_original_keeps_the_nic_in_quarantine(monkeypatch):
    """Neither the state (lost again) nor our tag (taken off) says web's original: the NIC stays in our
    quarantine, as on main — said, `swept_partial`; nothing looked for in its name away from it, A as it was."""
    f, c, a, q, _ = _lifted_to_none(monkeypatch)
    _clear_isolation_state(WEB)
    f.nsgs[key(q)]["tags"] = {k: v for k, v in f.nsgs[key(q)]["tags"].items() if not k.startswith("glorfindel-orig-")}
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert any("web-nic" in s and "origine illisible" in s for s in out["failed"]), out
    assert key(f.nics[key(NIC)]["nsg"]) == key(q)
    assert _ours(f, a) == sorted([_iso(), f"{_iso()}-out"])


# ── the quarantine NSG the reset takes a NIC out of (I3R's, for the reset) ────────────────────────────────

def _in_quarantine(monkeypatch, turned: bool = False):
    """test_release_away's world (I3R): web in our quarantine, our denies there stripped, its pair written
    on the quarantine NSG while it had lost our tag; `turned`: its inbound rule an allow toward batch, in
    the same quarantine."""
    from .test_release_away import _in_quarantine as world
    return world(monkeypatch, turned=turned)


@pytest.mark.parametrize("state", [True, False], ids=["state kept", "state lost"])
def test_the_reset_takes_off_a_nics_pair_on_the_quarantine_nsg_it_leaves(monkeypatch, state):
    """On main: `swept`, the NIC back on its NSG, its pair left on the quarantine NSG. Taken off now."""
    f, c, own, q = _in_quarantine(monkeypatch)
    if not state:
        _clear_isolation_state(WEB)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    assert _ours(f, q) == []


def test_a_rule_turned_toward_a_vm_still_in_the_quarantine_stays_and_is_said(monkeypatch):
    """web's inbound rule there turned into an allow toward batch, still in that quarantine: taken off,
    batch loses what it opens (I4B). Kept, said « gardée », `swept_partial`; its pair's deny goes."""
    f, c, own, q = _in_quarantine(monkeypatch, turned=True)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert any(_iso() in s and "gardée" in s for s in out["failed"]), out
    assert _iso() in f.nsgs[key(q)]["rules"] and f"{_iso()}-out" not in f.nsgs[key(q)]["rules"]


def test_a_nic_whose_way_out_fails_keeps_its_rules_in_the_quarantine(monkeypatch):
    """Its original deleted by the customer meanwhile: the NIC can't be put back and stays in quarantine —
    its rules there may be all that cuts it off now (our denies stripped): they stay, `swept_partial`."""
    f, c, own, q = _in_quarantine(monkeypatch)
    assert f.delete_nsg(own)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert key(f.nics[key(NIC)]["nsg"]) == key(q)
    assert _ours(f, q) == sorted([_iso(), f"{_iso()}-out"])


def _app_in_quarantine(monkeypatch):
    """app, two NICs (nsg-app1, nsg-app2 their own) in the same quarantine, our denies there stripped, each
    NIC's pair written there. Returns the world, the connector, app, its two NICs, the quarantine NSG, each
    NIC's pair there, each NIC's own NSG."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    nics = [{"rg": "rg-app1", "name": f"app-nic{i}", "ips": [f"10.0.0.{10 + i}"], "subnet": subnet,
             "nsg": f.add_nsg("rg-app1", f"nsg-app{i}")} for i in (1, 2)]
    app = f.add_vm("rg-app1", "app", nics)
    c = _connector(f)
    assert c.isolate_vm(app)["status"] == "isolated"
    one, two = nic_id("rg-app1", "app-nic1"), nic_id("rg-app1", "app-nic2")
    q = f.nics[key(one)]["nsg"]
    assert "quarantine" in q and key(f.nics[key(two)]["nsg"]) == key(q)
    for ours in ("glorfindel-quarantine-deny-in", "glorfindel-quarantine-deny-out"):
        f.nsgs[key(q)]["rules"].pop(ours)
    pairs = {}
    for i, (nid, ip) in enumerate(((one, "10.0.0.11"), (two, "10.0.0.12"))):
        name = _iso("app", nid.rsplit("/", 1)[-1], nid)
        _put(f, q, name, 100 + i, "Deny", "Inbound", "*", ip)
        _put(f, q, f"{name}-out", 100 + i, "Deny", "Outbound", ip, "*")
        pairs[nid] = sorted([name, f"{name}-out"])
    return f, c, app, one, two, q, pairs, {one: nics[0]["nsg"], two: nics[1]["nsg"]}


def _flows_of(world, vm, ip: str) -> set:
    return {p for p in open_flows(world, vm) if ip in str(p)}


def test_a_mate_that_stays_in_the_quarantine_keeps_its_rules_there(monkeypatch):
    """The state lost and our tag of the second NIC taken off: the first goes back to its NSG, the second
    stays in quarantine — its pair, all that cuts it off, stays (never another NIC's from the first's reading
    of that NSG); the first's goes."""
    f, c, app, one, two, q, pairs, _ = _app_in_quarantine(monkeypatch)
    _clear_isolation_state(app)
    f.nsgs[key(q)]["tags"] = {k: v for k, v in f.nsgs[key(q)]["tags"].items()
                              if k not in AzureConnector()._orig_tags(two)}
    held = open_flows(f.snapshot(), app)
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept_partial", out
    assert key(f.nics[key(two)]["nsg"]) == key(q) and key(f.nics[key(one)]["nsg"]) != key(q)
    assert _ours(f, q) == pairs[two], _ours(f, q)
    world = f.snapshot()
    world["nics"][key(one)]["nsg"] = q                           # the second NIC's flows, as they were
    assert _flows_of(world, app, "10.0.0.12") == {p for p in held if "10.0.0.12" in str(p)}


def test_a_mate_in_the_quarantine_keeps_its_pair_when_another_nic_reads_it_from_out_of_sight(monkeypatch):
    """The first NIC put back on its NSG by someone, the state kept (its placement names the quarantine NSG:
    read for it out of sight, I3V); the second's original deleted meanwhile, its way out fails. Before ISO24
    the first NIC's reading of the quarantine took the second's pair off there — the second, still in it, our
    denies stripped, open (`swept_partial` said all the same). Now its pair stays, its flows as they were;
    the first's goes."""
    f, c, app, one, two, q, pairs, own = _app_in_quarantine(monkeypatch)
    f.nics[key(one)]["nsg"] = own[one]
    assert f.delete_nsg(own[two])
    held = _flows_of(f.snapshot(), app, "10.0.0.12")
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept_partial", out
    assert key(f.nics[key(two)]["nsg"]) == key(q)
    assert _ours(f, q) == pairs[two], _ours(f, q)
    assert _flows_of(f.snapshot(), app, "10.0.0.12") == held


def test_a_mates_pair_on_the_quarantine_another_nic_leaves_goes_when_the_mate_is_out_of_it(monkeypatch):
    """The first NIC put back on its NSG by someone, the state lost: nothing names the quarantine for it any
    more. The second leaves the quarantine with the reset, its reading of it finds the first's pair there, on
    an NSG that no longer governs the first (INV2): taken off — `swept`, nothing left there to cut the first
    off once that NSG is put back on it; never `swept` with its pair left."""
    f, c, app, one, two, q, pairs, own = _app_in_quarantine(monkeypatch)
    f.nics[key(one)]["nsg"] = own[one]
    _clear_isolation_state(app)
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept", out
    assert key(f.nics[key(two)]["nsg"]) == key(own[two])
    assert _ours(f, q) == []


@pytest.mark.parametrize("group", ["same", "moved"])
def test_a_mates_pair_goes_when_a_state_names_the_quarantine_for_the_other_nic_alone(monkeypatch, group):
    """N1222a (#2169): as above, but a state is there — the state of a partial isolation
    (`_record_partial_isolation`): one NIC put in our quarantine (here the second), the other failing without
    placing anything (our quarantine refused by a policy, then a 403 on its own NSG), the state naming only the
    NIC placed. Set by hand here, in the shape that function writes (`partial`, `failed_nic`, the placed NIC's
    placement and rule names alone). No placement names the quarantine for the first: the second's reading of
    the NSG it leaves finds the first's pair there (INV2). Since VRS2 (#2174), a state that names no quarantine
    for a NIC reads our quarantine of the configured group for it, as the release: in the `same` group, that
    reading finds the first's pair as well. `moved`: `isolation.quarantine_rg` moved since to rg-new (no
    quarantine NSG there), and a state is no search of the subscription (QSB1) — the second's reading of the NSG
    it leaves is the only one that finds the pair, where M424, M10019 and M10020 are seen. Either way that pair
    taken off — `swept`, the NSG empty of our rules; never `swept` with the first's pair left, nothing naming it
    any more."""
    from glorfindel.response.state import _save_isolation_state
    f, c, app, one, two, q, pairs, own = _app_in_quarantine(monkeypatch)
    if group == "moved":
        c._quarantine_settings = lambda: (True, "rg-new")
    state = _load_isolation_state(app)
    state["placements"] = [p for p in state["placements"] if key(p["nic_id"]) == key(two)]
    assert len(state["placements"]) == 1
    placed = state["placements"][0]
    state.update(partial=True, failed_nic="app-nic1", rule_names=[placed["rule_in"], placed["rule_out"]])
    f.nics[key(one)]["nsg"] = own[one]
    _clear_isolation_state(app)
    _save_isolation_state(app, state)
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept", out
    assert key(f.nics[key(one)]["nsg"]) == key(own[one]) and key(f.nics[key(two)]["nsg"]) == key(own[two])
    assert _ours(f, q) == [], _ours(f, q)


# ── INV14 (#2012): the block of a NIC the reset leaves in our quarantine, its original unreadable ─────────

ATTACKER = "203.0.113.7"


def _block(vm: str = "web", nic: str = "web-nic", nid: str = NIC) -> str:
    """The NIC's first block name for ATTACKER (its hash: no other NIC's)."""
    c = AzureConnector()
    return c._placement_rule_bases(c._block_rule_prefix(ATTACKER), vm, nic, nid)[0]


def _blocks(f, nsg: str) -> list[str]:
    return sorted(n for n in f.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-block-"))


def _blocked_then_unknown(monkeypatch, turned: bool = False):
    """web on A (batch there too, at 10.0.0.5), blocked from ATTACKER: its pair on A; the block's entry lost.
    Then web isolated in our quarantine, and its original forgotten — the state lost, our tag taken off: A is
    named by nothing any more. `turned`: the pair's inbound deny turned by someone into an allow toward batch.
    Returns the world, the connector, A, the quarantine NSG."""
    from glorfindel.actions import _clear_block_state, _load_block_entries
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    a = f.add_nsg("rg-app1", "nsg-web")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": a}])
    f.add_vm("rg-new", "batch", [{"rg": "rg-new", "name": "batch-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                  "nsg": a}])
    c = _connector(f)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="vm", threat_port=22)["status"] == "blocked"
    assert _blocks(f, a) == sorted([_block(), f"{_block()}-out"])
    _clear_block_state(WEB, ATTACKER)
    assert _load_block_entries(WEB) == []
    assert c.isolate_vm(WEB)["status"] == "isolated"
    q = f.nics[key(NIC)]["nsg"]
    assert "quarantine" in q
    _clear_isolation_state(WEB)
    f.nsgs[key(q)]["tags"] = {k: v for k, v in f.nsgs[key(q)]["tags"].items() if not k.startswith("glorfindel-orig-")}
    if turned:
        _put(f, a, _block(), f.nsgs[key(a)]["rules"][_block()]["priority"], "Allow", "Inbound", "*", "10.0.0.5")
    return f, c, a, q


def test_the_reset_takes_off_the_block_of_a_nic_whose_original_is_unknown(monkeypatch):
    """On `main` ea65959d4: `swept_partial` (the original unreadable), the block's pair left on A, named nowhere —
    nothing traced it any more, and A put back on web's NIC by hand found it there. Looked for by its hash now, as
    the unblock does (INV12): taken off, the aperçu naming it first. The NIC stays in our quarantine, the verdict
    partial: its original is still unknown."""
    f, c, a, q = _blocked_then_unknown(monkeypatch)
    preview = c.sweep_vm_rules(WEB, dry_run=True)
    assert {f"rg-app1/nsg-web/{_block()}", f"rg-app1/nsg-web/{_block()}-out"} <= set(preview["deleted"]), preview
    assert _blocks(f, a) == sorted([_block(), f"{_block()}-out"])
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert any("web-nic" in s and "origine illisible" in s for s in out["failed"]), out
    assert {f"rg-app1/nsg-web/{_block()}", f"rg-app1/nsg-web/{_block()}-out"} <= set(out["deleted"]), out
    assert _blocks(f, a) == [] and key(f.nics[key(NIC)]["nsg"]) == key(q)
    # A block's rule is no lift of the quarantine (LEV3): it stays out of `lifts`.
    assert not any("glorfindel-block-" in s for s in out["lifts"]), out


def test_a_turned_block_of_a_nic_whose_original_is_unknown_is_kept_and_said(monkeypatch):
    """Its inbound deny turned into an allow toward batch: taken off, batch loses what it opens (I4B). Kept,
    said « gardée » with A named — on `main`, kept without a word (I3 said); its `-out` deny goes."""
    f, c, a, q = _blocked_then_unknown(monkeypatch, turned=True)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    said = [s for s in out["failed"] if _block() in s]
    assert len(said) == 1 and "gardée" in said[0] and "nsg-web" in said[0], out
    assert _blocks(f, a) == [_block()]


def test_a_homonyms_block_stays_beside_the_nic_whose_original_is_unknown(monkeypatch):
    """A homonym of web (same VM and NIC names, another group) blocked on A too: its pair is not web's by its
    mark — it stays as it was; web's goes."""
    f, c, a, q = _blocked_then_unknown(monkeypatch)
    subnet = f.nics[key(NIC)]["subnet"]
    f.add_vm("rg-other", "web", [{"rg": "rg-other", "name": "web-nic", "ips": ["10.0.0.6"], "subnet": subnet,
                                  "nsg": a}])
    assert c.block_suspicious_ip(ATTACKER, TWIN, scope="vm", threat_port=22)["status"] == "blocked"
    twin = _block("web", "web-nic", TWIN_NIC)
    assert {twin, f"{twin}-out"} <= set(_blocks(f, a))
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert _blocks(f, a) == sorted([twin, f"{twin}-out"])


def test_a_block_under_an_older_name_of_a_nic_whose_original_is_unknown_is_left_and_said(monkeypatch):
    """Its pair written by an earlier version, under its name before SEC-H (6 or 8 hex: shared by NICs whose hash
    met), its entry lost: nothing proves it is web's (older_taken), so it is never taken off on its name alone — left
    on A and said, the command to take it off by hand with it. Without the search by older names for such a NIC,
    it stayed unsaid (I3 said)."""
    f, c, a, q = _blocked_then_unknown(monkeypatch)
    older = c._older_rule_bases(c._block_rule_prefix(ATTACKER), "web", "web-nic", NIC)[0]
    rules = f.nsgs[key(a)]["rules"]
    for new, old in ((_block(), older), (f"{_block()}-out", f"{older}-out")):
        f._put_rule(f.nsgs[key(a)], {**rules.pop(new), "name": old})
    assert _blocks(f, a) == sorted([older, f"{older}-out"])
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert _blocks(f, a) == sorted([older, f"{older}-out"]), "an older name is never taken off on its name alone"
    for name in (older, f"{older}-out"):
        said = [s for s in out["failed"] if f"rg-app1/nsg-web/{name} laissée" in s]
        assert len(said) == 1, out
        assert f"az network nsg rule delete -g rg-app1 --nsg-name nsg-web -n {name}" in said[0], said
    assert key(f.nics[key(NIC)]["nsg"]) == key(q)


def test_an_unreadable_listing_says_the_block_unlooked_for(monkeypatch):
    """The subscription's NSGs can't be listed: the block of the NIC whose original is unknown is looked for
    nowhere — said, the NIC named, never swept; the pair untouched (A0)."""
    f, c, a, q = _blocked_then_unknown(monkeypatch)

    def refused():
        raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
    monkeypatch.setattr(f.network.network_security_groups, "list_all", refused)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert any(s.startswith("web-nic: original NSG unreadable, its block not looked for") for s in out["failed"]), out
    assert _blocks(f, a) == sorted([_block(), f"{_block()}-out"])
