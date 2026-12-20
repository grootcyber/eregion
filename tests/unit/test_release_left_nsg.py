"""ISO16 (#1712, R-C04): the release looks for a NIC's isolation rules on an NSG it left.

A VM isolated by rules on its NIC's NSG (A); someone puts another NSG (B) on the NIC in its place — A
not taken off and left bare (D80), replaced. The case the register states, the pair its placement names
left on A, does not happen: the release undoes each placement by its names on the NSG the placement
names, wherever the NIC is now (the first test, green before ISO16, holds it). What did: the release's
sweep — its net for what the state doesn't know (a crash between Azure's write and the state file, the
isolation's other pair it could not take off, I4B) — looked only at the NSGs that govern the NIC now.
A rule of the NIC's isolation left on A under a name no placement holds was out of its sight:
`released`, the state forgotten, and A put back on the NIC (a redeploy, the third party's rollback)
cut the VM off in silence. Now the NSGs the state's placements name, that no longer govern the NIC
nor its subnet, are read by their id (`glorfindel/providers/azure/away.py`, `_left_quarantine_rules`): the
rules proven the NIC's taken off with the sweep's guards, a turned one kept and said, an unreadable
listing `release_partial` naming the NSG and kept for the retry (`nsgs_left`), a 404 nothing there.

On the in-memory Azure (fake_azure.py): no Azure call. Oracles from the fake's world (the rules an NSG
holds, the flows its evaluation lets through) and what the release returns, never a mark of the code.
"""
from __future__ import annotations

import json

import pytest

from glorfindel.actions import AzureConnector

from .fake_azure import FakeAzure, _rule_record, key, nic_id, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")
NIC = nic_id("rg-app1", "web-nic")
BATCH = vm_id("rg-new", "batch")
BATCH_NIC = nic_id("rg-new", "batch-nic")


def _world(monkeypatch, shared: bool = False):
    """web on its NIC's NSG nsg-web (A); nsg-new (B), the customer's other NSG; batch at 10.0.0.5, on A
    too with `shared` (A then governs another VM), else on its own nsg-batch. Isolation by rules."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    a = f.add_nsg("rg-app1", "nsg-web")
    b = f.add_nsg("rg-app1", "nsg-new")
    batch_nsg = a if shared else f.add_nsg("rg-new", "nsg-batch")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": a}])
    f.add_vm("rg-new", "batch", [{"rg": "rg-new", "name": "batch-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                  "nsg": batch_nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, a, b


def _names(n: int) -> str:
    """The NIC's isolation name: 0 its first, 1 its second (I4B)."""
    return AzureConnector()._placement_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[n]


def _put(f, nsg: str, name: str, priority: int, access: str, direction: str, src: str, dst: str) -> None:
    f._put_rule(f.nsgs[key(nsg)], _rule_record(_rule(name, priority, dict(
        access=access, direction=direction, source_address_prefix=src, destination_address_prefix=dst,
        destination_port_range="*"))))


def _unnamed_pair(f, nsg: str) -> str:
    """web-nic's deny pair under its second name on `nsg`, aimed at its address: an isolation the state
    doesn't name (written before a crash cut the state's write, or the other pair the isolation could
    not take off) — the release's sweep is the net for it."""
    name = _names(1)
    _put(f, nsg, name, 120, "Deny", "Inbound", "*", "10.0.0.4")
    _put(f, nsg, f"{name}-out", 120, "Deny", "Outbound", "10.0.0.4", "*")
    return name


def _isolated_then_replaced(monkeypatch, shared: bool = False, unnamed: bool = True):
    """web isolated on A (its placement there), a pair of its own on A that no placement names, then the
    third party puts B on web-nic in A's place (the dicts: not an API write). Returns the world, the
    connector, A, B, the flows web had before anything, and the unnamed pair's name."""
    f, c, a, b = _world(monkeypatch, shared)
    before = open_flows(f.snapshot(), WEB)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    name = _unnamed_pair(f, a) if unnamed else None
    f.nics[key(NIC)]["nsg"] = b
    return f, c, a, b, before, name


def _iso_on(f, nsg: str) -> list[str]:
    return sorted(n for n in f.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-iso"))


def _web_on(f, nsg: str) -> frozenset:
    """web's flows once `nsg` is put back on its NIC (a redeploy, the third party's rollback)."""
    f.nics[key(NIC)]["nsg"] = nsg
    return open_flows(f.snapshot(), WEB)


# ── the case as the register states it: the placement's pair (green before ISO16) ───────────────────────

def test_the_pair_its_placement_names_goes_from_the_nsg_the_nic_left(monkeypatch):
    """The placement names A and its rules: the release undoes it there, wherever the NIC is now —
    `released`, A empty, A put back opens web as before. R-C04 as stated did not happen; kept."""
    f, c, a, b, before, _ = _isolated_then_replaced(monkeypatch, unnamed=False)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == []
    assert _web_on(f, a) == before


# ── what the sweep missed: a pair of the NIC's on A that no placement names ─────────────────────────────

def test_a_nics_pair_no_placement_names_goes_from_the_nsg_it_left(monkeypatch):
    """Before ISO16: `released`, the pair left on A; A put back cut web off in silence. Taken off now."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == [], _iso_on(f, a)
    assert _web_on(f, a) == before


def test_a_turned_rule_on_the_nsg_the_nic_left_is_kept_and_said(monkeypatch):
    """The unnamed pair's inbound rule turned into an allow toward batch's address, on A — which governs
    batch: taken off, batch loses what it opens (I4B). Kept, said with A named, `release_partial`."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch, shared=True)
    _put(f, a, name, 120, "Allow", "Inbound", "*", "10.0.0.5")
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert name in f.nsgs[key(a)]["rules"]
    said = [s for s in out["failed"] if name in s]
    assert len(said) == 1 and "nsg-web" in said[0] and "gardée" in said[0], out


def test_an_unreadable_left_nsg_is_release_partial_and_looked_at_again(monkeypatch):
    """A's rules can't be listed (a 403, a 429): nothing found is not nothing there (A0) —
    `release_partial` naming A, never `released`. The placement's own undo went through (its names, by
    delete): the partial state keeps A (`nsgs_left`) for the retry, which takes the pair off."""
    from glorfindel.actions import _load_isolation_state
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch)
    real = f.network.security_rules.list

    def refused(rg, nsg):
        if nsg.lower() == "nsg-web":
            raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
        return real(rg, nsg)
    monkeypatch.setattr(f.network.security_rules, "list", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert any("nsg-web" in s and "web-nic" in s for s in out["failed"]), out
    assert _iso_on(f, a) == sorted([name, f"{name}-out"])
    assert _load_isolation_state(WEB)["placements"] == []
    monkeypatch.setattr(f.network.security_rules, "list", real)
    # Between the two: the verification reads A from the partial state too, never « verified » (I3V).
    v = c.verify_release(WEB)
    assert v["verified"] is False and any(name in s and "nsg-web" in s for s in v["still_isolated"]), v
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == [] and _load_isolation_state(WEB) is None
    assert _web_on(f, a) == before


def test_a_left_nsg_deleted_since_is_nothing_there(monkeypatch):
    """A deleted after the NIC left it (a 404): nothing there — `released`."""
    f, c, a, b, before, _ = _isolated_then_replaced(monkeypatch, unnamed=False)
    assert f.delete_nsg(a)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out


def test_no_rule_of_another_moves_on_the_nsg_the_nic_left(monkeypatch):
    """A governs batch now too: batch's own isolation pair there, a customer rule, a deny of the
    customer's aimed at web's address under its own name — none touched; web's unnamed pair alone goes."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch, shared=True)
    assert c.isolate_vm(BATCH)["status"] == "isolated"
    _put(f, a, "customer-deny-web", 300, "Deny", "Inbound", "*", "10.0.0.4")
    _put(f, a, "customer-allow-https", 310, "Allow", "Inbound", "*", "*")
    others = {n: dict(r) for n, r in f.nsgs[key(a)]["rules"].items() if n not in (name, f"{name}-out")}
    others = {n: r for n, r in others.items() if "-web-web-nic-" not in n}
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert {n: r for n, r in f.nsgs[key(a)]["rules"].items()} == others
    assert any("batch" in n for n in others) and "customer-deny-web" in others


def test_no_read_of_more_when_the_nic_left_no_nsg(monkeypatch):
    """The cost: a NIC still on the NSG its placement names — the release lists only the NSGs that
    govern it, each once."""
    f, c, a, b = _world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    real, listed = f.network.security_rules.list, []

    def counted(rg, nsg):
        listed.append(nsg.lower())
        return real(rg, nsg)
    monkeypatch.setattr(f.network.security_rules, "list", counted)
    assert c.release_isolation(WEB)["status"] == "released"
    assert listed == ["nsg-web"], listed


def test_the_verification_and_the_reset_see_the_pair_on_the_nsg_the_nic_left(monkeypatch):
    """verify_release and `reset --from-azure` read the NSG a placement names that the NIC left (I3V):
    the unnamed pair is « still isolated » for one, taken off by the other."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch)
    v = c.verify_release(WEB)
    assert v["verified"] is False and any(name in s for s in v["still_isolated"]), v
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert _iso_on(f, a) == [] and _web_on(f, a) == before


def test_a_nic_held_in_the_quarantine_keeps_its_rules_on_the_nsg_it_comes_back_to(monkeypatch):
    """Isolated by rules on A, then again by our quarantine NSG (its placement on A kept); the quarantine
    undo refused: web-nic stays in it — it has not left A, which comes back with it. Its rules there are
    not read nor taken off (they may be all that cuts it off once back), A kept for the retry
    (`nsgs_left`); the retry, web-nic back on A, takes the pair off with the sweep of the NSGs it carries."""
    from glorfindel.actions import _load_isolation_state
    f, c, a, b = _world(monkeypatch)
    before = open_flows(f.snapshot(), WEB)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    name = _unnamed_pair(f, a)
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG")
    assert c.isolate_vm(WEB)["status"] == "isolated" and "quarantine" in f.nics[key(NIC)]["nsg"]
    real = c._unquarantine

    def refused(*args, **kwargs):
        raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
    monkeypatch.setattr(c, "_unquarantine", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert name in _iso_on(f, a) and f"{name}-out" in _iso_on(f, a)
    assert _load_isolation_state(WEB)["nsgs_left"] == {NIC: [["rg-app1", "nsg-web"]]}
    monkeypatch.setattr(c, "_unquarantine", real)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == [] and open_flows(f.snapshot(), WEB) == before


# ── ISO18 (#1719): a partial release's keys of another shape make the state unreadable, said ─────────────
#
# `quarantines_left` (I3R) and `nsgs_left` (ISO16) say where the retry looks again once the NIC is off the
# NSG: the only record of it. A value of another shape (a hand's edit, a bug of the write) was dropped in
# silence by their readers (away.py) — the state read, nothing there to look at, `verify_release`
# « verified » and the release `released`, the pair left on the NSG. Now the state is unreadable, said
# (`unreadable_states`, the `unreadable_state` card), as one whose `placements` are not a list: kept as it
# is, never `released`. Repaired, the retry takes the normal path.

def _bad(rg: str, nsg: str) -> dict:
    """Shapes Glorfindel never writes for either key, around the NIC and the NSG it left."""
    return {
        "a-string": "x",
        "nsg-as-text": {NIC: f"{rg}/{nsg}"},
        "a-pair-short": {NIC: [[rg]]},
        "a-name-not-text": {NIC: [[rg, 5]]},
        "a-name-empty": {NIC: [[rg, ""]]},
        "a-pair-long": {NIC: [[rg, nsg, "x"]]},
        "no-nic": {"": [[rg, nsg]]},
        "a-list": [[rg, nsg]],
        "null": None,
    }


_KINDS = list(_bad("rg", "nsg"))


def _rewritten(key_name: str, value) -> tuple:
    """The state file's `key_name` set to `value` (a hand, a bug of the write); returns the file and the
    text Glorfindel wrote, to repair it with."""
    from glorfindel.response.state import _ISOLATION_STATE_DIR, _state_file
    sf = _state_file(_ISOLATION_STATE_DIR, WEB)
    text = sf.read_text()
    assert key_name in json.loads(text), text
    sf.write_text(json.dumps({**json.loads(text), key_name: value}))
    return sf, text


def _said_unreadable(c, sf) -> None:
    """The state listed unreadable; the verification never « verified »; the release `release_partial`, the
    file named, kept as it is."""
    from glorfindel.response.state import unreadable_states
    kept = sf.read_text()
    assert unreadable_states() == [f"isolation/{sf.name}"], unreadable_states()
    v = c.verify_release(WEB)
    assert v["verified"] is False, v
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert any(f"isolation/{sf.name}" in s for s in out["failed"]), out
    assert sf.read_text() == kept


def _partial_on_a(monkeypatch):
    """ISO16's partial release: A's listing refused, its placement undone, A kept for the retry
    (`nsgs_left`)."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch)
    real = f.network.security_rules.list

    def refused(rg, nsg):
        if nsg.lower() == "nsg-web":
            raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
        return real(rg, nsg)
    monkeypatch.setattr(f.network.security_rules, "list", refused)
    assert c.release_isolation(WEB)["status"] == "release_partial"
    monkeypatch.setattr(f.network.security_rules, "list", real)
    return f, c, a, before, name


@pytest.mark.parametrize("kind", _KINDS)
def test_an_nsgs_left_of_another_shape_makes_the_state_unreadable_never_released(monkeypatch, kind):
    """The partial state's `nsgs_left` (A, for web-nic) rewritten in another shape: before ISO18, the state
    read with no NSG to look at — « verified », `released`, the pair left on A, and A put back cut web off.
    Now unreadable, said, the pair still on A; repaired, the retry takes it off."""
    f, c, a, before, name = _partial_on_a(monkeypatch)
    sf, text = _rewritten("nsgs_left", _bad("rg-app1", "nsg-web")[kind])
    _said_unreadable(c, sf)
    assert _iso_on(f, a) == sorted([name, f"{name}-out"])
    sf.write_text(text)                                          # repaired by the operator
    assert c.release_isolation(WEB)["status"] == "released"
    assert _iso_on(f, a) == [] and _web_on(f, a) == before


@pytest.mark.parametrize("with_state", [False, True])
@pytest.mark.parametrize("kind", _KINDS + ["a-list-of-pairs"])
def test_a_quarantines_left_of_another_shape_makes_the_state_unreadable_never_released(monkeypatch, kind,
                                                                                         with_state):
    """I3R's partial release (the quarantine NSG web-nic leaves can't be listed, its NSG given back), with a
    state or none (a state without placements: an older version's shape, checked all the same): its
    `quarantines_left` rewritten in another shape — `nsgs_left`'s among them, a list of pairs. Before ISO18,
    the state read with no quarantine NSG to look at: `released`, the pair left there. Now unreadable, said;
    the pair, proven web-nic's, taken off by the read of our quarantine NSG of the region (INV18), the state
    kept; repaired, the retry says `released`."""
    from glorfindel.actions import _clear_isolation_state

    from .test_release_away import _in_quarantine, _iso_on as _q_iso_on, _refuse_listing
    f, c, own, q = _in_quarantine(monkeypatch)
    if not with_state:
        _clear_isolation_state(WEB)
    real = _refuse_listing(monkeypatch, f, q)
    assert c.release_isolation(WEB)["status"] == "release_partial"
    monkeypatch.setattr(f.network.security_rules, "list", real)
    q_rg, q_name = q.split("/")[4], q.rsplit("/", 1)[-1]
    bad = {**_bad(q_rg, q_name), "a-list-of-pairs": {NIC: [[q_rg, q_name]]}}[kind]
    sf, text = _rewritten("quarantines_left", bad)
    pair = _q_iso_on(f, q)
    assert len(pair) == 2 and key(f.nics[key(NIC)]["nsg"]) == key(own)
    _said_unreadable(c, sf)
    assert _q_iso_on(f, q) == []
    sf.write_text(text)
    assert c.release_isolation(WEB)["status"] == "released"
    assert _q_iso_on(f, q) == []


def test_a_state_without_either_key_reads_and_lifts_as_before(monkeypatch):
    """A state written before these keys — an isolation's, and an older version's single-NSG record (no
    placements) beside it on batch: both read, `released`, their rules off, the flows back."""
    from glorfindel.response.state import _ISOLATION_STATE_DIR, unreadable_states
    f, c, a, b = _world(monkeypatch)
    before = {vm: open_flows(f.snapshot(), vm) for vm in (WEB, BATCH)}
    assert c.isolate_vm(WEB)["status"] == "isolated"
    batch_nsg = f.nics[key(BATCH_NIC)]["nsg"]
    old = AzureConnector.ISOLATION_RULE_NAME
    for n, direction in ((old, "Inbound"), (f"{old}-out", "Outbound")):
        _put(f, batch_nsg, n, 150, "Deny", direction, "*", "*")
    (_ISOLATION_STATE_DIR / "batch.json").write_text(json.dumps({
        "resource_id": BATCH, "nsg_rg": "rg-new", "nsg_name": "nsg-batch", "rule_names": [old, f"{old}-out"],
        "bumped": [], "isolated_at": "2026-05-01T00:00:00+00:00"}))
    assert open_flows(f.snapshot(), BATCH) != before[BATCH]
    assert unreadable_states() == []
    for vm in (WEB, BATCH):
        assert c.verify_release(vm)["verified"] is False
        assert c.release_isolation(vm)["status"] == "released"
        assert open_flows(f.snapshot(), vm) == before[vm]


def test_a_state_with_both_keys_as_glorfindel_writes_them_reads_and_lifts_as_before(monkeypatch):
    """ISO16's partial state (`nsgs_left`: A), with a `quarantines_left` of the shape I3R writes beside it
    (an NSG web-nic left, empty since): read, « not verified » while the pair is on A, then `released`, A
    empty, the flows back."""
    from glorfindel.response.state import unreadable_states
    f, c, a, before, name = _partial_on_a(monkeypatch)
    q = f.add_nsg("rg-sec", "nsg-left-before")
    sf, _ = _rewritten("nsgs_left", {NIC: [["rg-app1", "nsg-web"]]})
    sf.write_text(json.dumps({**json.loads(sf.read_text()),
                              "quarantines_left": {NIC: ["rg-sec", q.rsplit("/", 1)[-1]]}}))
    assert unreadable_states() == []
    v = c.verify_release(WEB)
    assert v["verified"] is False and any(name in s for s in v["still_isolated"]), v
    assert c.release_isolation(WEB)["status"] == "released"
    assert _iso_on(f, a) == [] and _web_on(f, a) == before


# ── ISO18 (#1719, r1 of ISO16): what never moves on the NSG the NIC left — green before ISO18 too ────────

def test_another_vm_isolated_through_the_left_nsg_on_its_subnet_keeps_its_isolation(monkeypatch):
    """A, the NSG web-nic left, governs another subnet too, where batch (no NSG of its own) is isolated by
    Glorfindel — its pair on A —, beside a deny of the customer's aimed at batch. web's release takes its
    own unnamed pair off A: batch's pair and the customer's deny stay as they were, batch's flows too."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    a, b = f.add_nsg("rg-app1", "nsg-web"), f.add_nsg("rg-app1", "nsg-new")
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "nsg": a,
                                 "subnet": f.add_subnet("rg-net", "vnet-hub", "app", None)}])
    f.add_vm("rg-new", "batch", [{"rg": "rg-new", "name": "batch-nic", "ips": ["10.0.1.5"], "nsg": None,
                                  "subnet": f.add_subnet("rg-net", "vnet-hub", "batch", a)}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    before = open_flows(f.snapshot(), WEB)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    name = _unnamed_pair(f, a)
    f.nics[key(NIC)]["nsg"] = b
    assert c.isolate_vm(BATCH)["status"] == "isolated"
    _put(f, a, "customer-deny-batch", 300, "Deny", "Inbound", "*", "10.0.1.5")
    others = {n: dict(r) for n, r in f.nsgs[key(a)]["rules"].items() if "-web-web-nic-" not in n}
    assert any("batch" in n and n.startswith("glorfindel-iso") for n in others), others
    assert "customer-deny-batch" in others
    held = open_flows(f.snapshot(), BATCH)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert f.nsgs[key(a)]["rules"] == others
    assert open_flows(f.snapshot(), BATCH) == held
    assert name not in f.nsgs[key(a)]["rules"] and _web_on(f, a) == before


def test_a_block_of_the_vm_on_the_nsg_it_left_is_never_taken_off_by_the_release(monkeypatch):
    """web blocked an address (`glorfindel-block-…`) while A governed its NIC, then was isolated there; B put
    in A's place. The release takes web's isolation off A and only that: the block stays, as it was — a
    block is lifted by an unblock, never by a release."""
    f, c, a, b = _world(monkeypatch)
    assert c.block_suspicious_ip("203.0.113.7", WEB)["status"] == "blocked"
    blocks = {n: dict(r) for n, r in f.nsgs[key(a)]["rules"].items() if n.startswith("glorfindel-block")}
    assert blocks
    assert c.isolate_vm(WEB)["status"] == "isolated"
    _unnamed_pair(f, a)
    f.nics[key(NIC)]["nsg"] = b
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == []
    assert {n: r for n, r in f.nsgs[key(a)]["rules"].items() if n.startswith("glorfindel-block")} == blocks
