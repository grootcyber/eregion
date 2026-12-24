"""INV9 (#1777): a bare NIC's block under an earlier version's name, on an NSG that no longer governs it, said at
the unblock — never taken off, never `not_found`.

A NIC with no NSG of its own whose NSG nothing records (its subnet's taken off by someone, no entry placing it:
an earlier version cut off before it wrote the entry) has its block looked for on every NSG of the subscription
(`_unplaced_blocks`, I4B) — by its 128-bit names only. Under its older names (6 or 8 hex of SHA-1, before SEC-H),
the rule stood on the NSG the NIC had left while the unblock said `not_found`: never looked for. It is said now,
with the command that takes it off by hand (`older_left`), the verdict `unblock_partial`, the rule left — no entry
places the NIC, nothing proves it is its own (SEC-H: « taken only when proven, otherwise left and said, on every
path »). On the in-memory Azure (fake_azure.py): no Azure call.

N1224b (#2198): the same search for a bare NIC its block's entry DOES place. The entry says what was written since it
was itself written: the state lost between two blocks, the subnet given another NSG meanwhile, the pair on the first
NSG is in no entry, and `unblocked` was said while it stood there (I7, the Mutants run of 24/12).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from glorfindel import internet_blocks
from glorfindel.actions import AzureConnector
from glorfindel.response.state import _clear_block_state, _load_block_entries

from .fake_azure import ATTACKER, FakeAzure, _rule_record, key, nic_id, vm_id
from .test_invariants import _rule

DB = vm_id("rg-app1", "db")
NIC = nic_id("rg-app1", "db-nic")
IP = "10.0.1.4"


def _world(monkeypatch, governed: bool = False):
    """db, one NIC with no NSG of its own on the data subnet — without an NSG (the customer took nsg-subnet off
    it), or still under it (`governed`). No state: no entry places the NIC."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet")
    f.add_subnet("rg-net", "vnet-hub", "app", s_nsg)
    data = f.add_subnet("rg-net", "vnet-hub", "data", s_nsg if governed else None)
    f.add_vm("rg-app1", "db", [{"rg": "rg-app1", "name": "db-nic", "ips": [IP], "subnet": data, "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, s_nsg


def _pair(f, nsg: str, base: str) -> list[str]:
    """The block's pair under `base` on `nsg`: the attacker denied to and from the NIC's address."""
    rules = f.nsgs[key(nsg)]
    for name, direction, src, dst in ((base, "Inbound", ATTACKER, IP), (f"{base}-out", "Outbound", IP, ATTACKER)):
        f._put_rule(rules, _rule_record(_rule(name, 110, dict(access="Deny", direction=direction,
                                                               source_address_prefix=src, destination_address_prefix=dst,
                                                               destination_port_range="*"))))
    return [base, f"{base}-out"]


def _base(c, older: bool = True) -> str:
    prefix = c._block_rule_prefix(ATTACKER)
    bases = c._older_rule_bases if older else c._placement_rule_bases
    return bases(prefix, "db", "db-nic", NIC)[0]


def _said(out: dict, name: str) -> list[str]:
    return [s for s in out.get("failed") or [] if f"/{name} " in s]


def test_an_older_name_on_the_nsg_a_bare_nic_left_is_said_never_not_found(monkeypatch):
    """The CI's macOS night (#1777): on main, `not_found`, the pair left, nothing said. Said now, each rule once,
    with its NSG, its NIC and the command by hand; the pair left; the unblock partial."""
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _base(c))
    out = c.unblock_ip(ATTACKER, DB)
    assert out["status"] == "unblock_partial", out
    for name in names:
        assert name in f.nsgs[key(s_nsg)]["rules"], "an older name is never taken off on its name alone"
        said = _said(out, name)
        assert len(said) == 1, out
        assert "db-nic" in said[0] and "version antérieure" in said[0], said
        assert f"az network nsg rule delete -g rg-net --nsg-name nsg-subnet -n {name}" in said[0], said


def test_taken_off_by_hand_the_next_unblock_is_done(monkeypatch):
    """The gesture said, done: the next unblock finds nothing left — `not_found`, nothing said."""
    f, c, s_nsg = _world(monkeypatch)
    for name in _pair(f, s_nsg, _base(c)):
        del f.nsgs[key(s_nsg)]["rules"][name]
    out = c.unblock_ip(ATTACKER, DB)
    assert out["status"] == "not_found" and not out.get("failed"), out


def test_said_once_where_the_nics_own_view_reads_it_too(monkeypatch):
    """The NIC still under nsg-subnet: its view says the older pair (`_sweep_block`), the search on every NSG
    reads the same rules — said once each, never twice."""
    f, c, s_nsg = _world(monkeypatch, governed=True)
    names = _pair(f, s_nsg, _base(c))
    out = c.unblock_ip(ATTACKER, DB)
    assert out["status"] == "unblock_partial", out
    for name in names:
        assert len(_said(out, name)) == 1, out


def test_its_128_bit_names_there_are_still_taken_off(monkeypatch):
    """I4B unchanged: under the NIC's 128-bit name, the pair on the NSG it left is taken off — never said."""
    f, c, s_nsg = _world(monkeypatch)
    names = _pair(f, s_nsg, _base(c, older=False))
    out = c.unblock_ip(ATTACKER, DB)
    assert out["status"] == "unblocked", out
    assert not set(names) & set(f.nsgs[key(s_nsg)]["rules"]), sorted(f.nsgs[key(s_nsg)]["rules"])


# ── N1224b (#2198): a bare NIC the entry places, its older pair on an NSG the entry no longer names ──────────

def _blocked_twice(monkeypatch, lost: bool = True):
    """db blocked through its subnet's NSG; the customer puts nsg-subnet-b in its place; the block's entry lost
    (`lost`), db blocked again: a pair on each NSG, the entry naming nsg-subnet-b alone."""
    f, c, s_nsg = _world(monkeypatch, governed=True)
    assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
    b_nsg = f.add_nsg("rg-net", "nsg-subnet-b")
    [data] = [k for k in f.subnets if k.endswith("/data")]
    f.subnets[data]["nsg"] = b_nsg
    if lost:
        _clear_block_state(DB, ATTACKER)
    assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
    base = _base(c, older=False)
    pair = {base, f"{base}-out"}
    assert pair <= set(f.nsgs[key(s_nsg)]["rules"]) and pair <= set(f.nsgs[key(b_nsg)]["rules"])
    [entry] = _load_block_entries(DB)
    assert ("nsg-subnet" in {x["nsg_name"] for x in entry["placements"]}) is not lost
    return f, c, s_nsg, b_nsg, pair


def _refused(f, monkeypatch, after: int = 0) -> dict:
    """The subscription's NSG list refused while `on`, past its `after` first reads."""
    real, sw = f.network.network_security_groups.list_all, {"on": True, "asked": 0}

    def list_all(*a, **k):
        sw["asked"] += 1
        if sw["on"] and sw["asked"] > after:
            raise RuntimeError("(AuthorizationFailed) no list")
        return real(*a, **k)
    monkeypatch.setattr(f.network.network_security_groups, "list_all", list_all)
    return sw


@pytest.mark.parametrize("lost", [True, False])
def test_the_pair_of_the_nsg_before_goes_with_the_unblock(monkeypatch, lost):
    """The Mutants run of 24/12: on main, `unblocked`, the pair left on nsg-subnet, nothing said. Its entry kept
    (`lost` False), both NSGs are in it: unchanged, each rule taken off once."""
    f, c, s_nsg, b_nsg, pair = _blocked_twice(monkeypatch, lost)
    out = c.unblock_ip(ATTACKER, DB)
    assert out["status"] == "unblocked" and not out.get("failed"), out
    for nsg in s_nsg, b_nsg:
        assert not pair & set(f.nsgs[key(nsg)]["rules"]), sorted(f.nsgs[key(nsg)]["rules"])
    assert set(out["deleted_rules"]) == pair, out


def test_the_reset_takes_it_off_too(monkeypatch):
    """`glorfindel reset` never read the entry to choose where it looks (`_away_split`): right before, kept so."""
    f, c, s_nsg, b_nsg, pair = _blocked_twice(monkeypatch)
    c.sweep_vm_rules(DB)
    for nsg in s_nsg, b_nsg:
        assert not pair & set(f.nsgs[key(nsg)]["rules"]), sorted(f.nsgs[key(nsg)]["rules"])


@pytest.mark.parametrize("after, word", [(0, "NSG d'origine inconnu"), (1, "sans NSG à elle")])
def test_a_list_refused_is_never_unblocked_and_the_next_unblock_finishes(monkeypatch, after, word):
    """What can't be looked for is said (A0): partial, the NIC and the reason named, the entry kept; readable again,
    the next unblock takes the older pair off. Read by `_original_away` just before, so refused there first; the
    list refused at the search's own read only (`after`), said too."""
    f, c, s_nsg, _b_nsg, pair = _blocked_twice(monkeypatch)
    sw = _refused(f, monkeypatch, after=1 + after)       # the first: the guard's, over the entry's own rules
    out = c.unblock_ip(ATTACKER, DB)
    assert out["status"] == "unblock_partial", out
    [said] = out["failed"]
    assert f"db-nic : {word}" in said and "AuthorizationFailed" in said and "non vérifié" in said, said
    assert pair <= set(f.nsgs[key(s_nsg)]["rules"]) and _load_block_entries(DB)
    sw["on"] = False
    assert c.unblock_ip(ATTACKER, DB)["status"] == "unblocked"
    assert not pair & set(f.nsgs[key(s_nsg)]["rules"]) and not _load_block_entries(DB)


def test_a_nic_with_its_own_nsg_asks_no_list(monkeypatch):
    """The search is a bare NIC's alone: a NIC with its own NSG is unblocked with the list read once, by the guard
    over the entry's own rules, as before N1224b — and its lift by expiry reads whole with the list refused."""
    f, c, _s_nsg = _world(monkeypatch, governed=True)
    own = f.add_nsg("rg-app1", "nsg-db")
    f.nics[key(NIC)]["nsg"] = own
    assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
    sw = _refused(f, monkeypatch)
    assert c.lift_unreadable(ATTACKER, DB) == "" and sw["asked"] == 0
    sw["on"] = False
    assert c.unblock_ip(ATTACKER, DB)["status"] == "unblocked"
    assert sw["asked"] == 1 and not f.nsgs[key(own)]["rules"]


def test_a_rule_there_another_vm_needs_is_kept_and_said_once(monkeypatch):
    """The older pair's inbound deny turned into an allow by someone, db's address given to another VM since: taken
    off, that VM's flows would change (I4B). Kept, said once, in `kept`; its other half goes."""
    f, c, s_nsg, b_nsg, pair = _blocked_twice(monkeypatch)
    [name] = [n for n in pair if not n.endswith("-out")]
    f.nsgs[key(s_nsg)]["rules"][name]["access"] = "Allow"
    f.nics[key(NIC)]["ips"] = ["10.0.1.9"]
    app = next(k for k in f.subnets if k.endswith("/app"))
    f.add_vm("rg-app1", "new", [{"rg": "rg-app1", "name": "new-nic", "ips": [IP], "subnet": app, "nsg": None}])
    out = c.unblock_ip(ATTACKER, DB)
    assert out["status"] == "unblock_partial", out
    assert len([x for x in out["failed"] if name in x]) == 1 and len(out["kept"]) == 1, out
    assert pair & set(f.nsgs[key(s_nsg)]["rules"]) == {name} and not pair & set(f.nsgs[key(b_nsg)]["rules"]), out


@pytest.mark.parametrize("quarantined, outcome, word", [
    (False, "held", "original NSG of db-nic unknown"), (True, "failed", "db-nic : sans NSG à elle")])
def test_a_lift_by_expiry_never_ends_while_the_list_cant_be_read(monkeypatch, quarantined, outcome, word):
    """BLK1c (#1623): a bare NIC's own NSG is asked for first, on the same list: refused, the lift is held, nothing
    deleted. In our quarantine, isolated with none of its own, the list is read at the deletion alone: a partial
    lift, said, its entry kept, tried again — never `lifted` over the older pair. Readable, both pairs go."""
    f, c, s_nsg, b_nsg, pair = _blocked_twice(monkeypatch)
    if quarantined:
        monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "1")
        assert c.isolate_vm(DB)["status"] == "isolated" and "quarantine" in f.nics[key(NIC)]["nsg"]
    sw = _refused(f, monkeypatch)
    late = datetime.now(timezone.utc) + timedelta(days=15)
    assert internet_blocks.expiry_pass(c) == []           # the pass that gives the store its floor: nothing lifted
    [row] = internet_blocks.expiry_pass(c, late)
    assert row["outcome"] == outcome and word in row["detail"], row
    assert pair <= set(f.nsgs[key(s_nsg)]["rules"]) and _load_block_entries(DB)
    assert quarantined or pair <= set(f.nsgs[key(b_nsg)]["rules"])
    sw["on"] = False
    [row] = internet_blocks.expiry_pass(c, late)
    assert row["outcome"] == "lifted", row
    for nsg in s_nsg, b_nsg:
        assert not pair & set(f.nsgs[key(nsg)]["rules"])
