"""INV9 (#1777): a bare NIC's block under an earlier version's name, on an NSG that no longer governs it, said at
the unblock — never taken off, never `not_found`.

A NIC with no NSG of its own whose NSG nothing records (its subnet's taken off by someone, no entry placing it:
an earlier version cut off before it wrote the entry) has its block looked for on every NSG of the subscription
(`_unplaced_blocks`, I4B) — by its 128-bit names only. Under its older names (6 or 8 hex of SHA-1, before SEC-H),
the rule stood on the NSG the NIC had left while the unblock said `not_found`: never looked for. It is said now,
with the command that takes it off by hand (`older_left`), the verdict `unblock_partial`, the rule left — no entry
places the NIC, nothing proves it is its own (SEC-H: « taken only when proven, otherwise left and said, on every
path »). On the in-memory Azure (fake_azure.py): no Azure call.
"""
from __future__ import annotations

from glorfindel.actions import AzureConnector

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
