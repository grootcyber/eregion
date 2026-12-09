"""BLK2b4b (#1878, réf. #1822): the grouped migration and the promotion change the form only — the switch still off.

docs/design/blocage-groupe.md §7, §8, §10, §14: behind `grouped_names.GROUPED`, off — only these tests turn it on.
The cases of BLK2b4's triage where, the grouped path on, the migration or the promotion opened a flow:
- On1: an old pair whose NIC side spills past the NIC's current addresses (one of them now another VM's) — kept,
  said, the reprise included; the old perimeter pairs judged the same (`*` on their NIC side, never more);
- On2: the migration deletes only the names it judged (the placement's and its `-out`), never the second name;
- On4: the promotion proves its coverage on the NIC's addresses now and the grouped pair's NIC side read on Azure,
  never the placement's recorded `ips`; either unreadable, the address stays in the grouped pair, said;
- Off1, On3: `migrate_grouped` reads its switch, its dry run and its host before the VM's lock — off, no lock; away
  from the watch (`grouped_host` set), refused, nothing written;
- r5 of BLK2b3, limit 1: the list judged again on the very read the migration writes from (`form_only`).

On the in-memory Azure (fake_azure.py). The oracle: the fake's rules, the flows they let through (`open_flows`)
and the state on disk — neither more open nor more closed. Documentation addresses (RFC 5737). No Azure, no model.
"""
from __future__ import annotations

import json

import pytest

from .fake_azure import INTERNET, Crash, FakeAzure, key, open_flows, vm_id
from . import test_grouped_block as _g
from .test_grouped_block import A, B, NIC_IP, WEB, WEB_NIC, _block_by_hand, _entries, _pair, _put, _rule, _rules, _world

home, grouped = _g.home, _g.grouped                # the fixtures: `home` autouse, the switch on

BATCH = vm_id("rg-app", "batch")
OTHER = "10.0.0.5"                                  # web's second address, then batch's
NEW = "10.0.0.6"                                    # an address web's NIC gains
PROBES = (("in", A, 22), ("out", A, 443), ("in", B, 22), ("out", B, 443), ("in", INTERNET, 22))


def _flows(f, vm=WEB):
    return open_flows(f.snapshot(), vm, PROBES)


def _dump(f) -> str:
    return json.dumps({n: f.nsgs[n]["rules"] for n in sorted(f.nsgs)}, sort_keys=True, default=str)


def _writes(chaos) -> dict:
    return {k: v for k, v in chaos.seen.items() if k[0] in ("rule.write", "rule.delete")}


# ── On1: an old pair that spills past the NIC's addresses ───────────────────────────────────────────────

def _shared_world():
    """web's NIC on nsg-shared with two addresses, A blocked per address (the switch off) on both; then OTHER
    leaves web for batch, whose NIC sits on the same NSG."""
    from glorfindel.actions import AzureConnector
    chaos = _g._Chaos()
    f = FakeAzure(chaos=chaos)
    nsg = f.add_nsg("rg-app", "nsg-shared")
    subnet = f.add_subnet("rg-net", "vnet", "app", f.add_nsg("rg-net", "nsg-subnet"))
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": [NIC_IP, OTHER], "subnet": subnet,
                                 "nsg": nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    c.recent_changes = lambda *a, **k: []
    _block_by_hand(f, nsg, A)
    old = [r for n, r in _rules(f, nsg).items() if n.startswith("glorfindel-")]
    assert len(old) == 2 and all(OTHER in _g._sides(r, "destination" if r["direction"] == "Inbound" else "source")
                                 for r in old), old
    f.nics[key(WEB_NIC)]["ips"] = [NIC_IP]
    f.add_vm("rg-app", "batch", [{"rg": "rg-app", "name": "batch-nic", "ips": [OTHER], "subnet": subnet,
                                   "nsg": nsg}])
    return f, c, nsg, chaos


def test_the_migration_keeps_an_old_pair_whose_nic_side_spills_past_the_nics_addresses(grouped):
    """M5623 (On1): the old pair blocks A for web's former address, now batch's — moved, A would reach batch.
    Kept as it is, nothing written, said; batch's flows and web's the same."""
    f, c, nsg, chaos = _shared_world()
    flows, rules = (_flows(f), _flows(f, BATCH)), _dump(f)
    assert not any(x[2:4] == ("out", A) for x in flows[1]), "batch: A blocked by web's old pair"
    before = _writes(chaos)
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and not out["migrated"], out
    assert any("spills past the NIC's addresses" in k and "nothing written" in k for k in out["kept"]), out
    assert (_flows(f), _flows(f, BATCH)) == flows and _dump(f) == rules and _writes(chaos) == before


def test_the_reprise_keeps_an_old_pair_whose_nic_side_spills_past_the_nics_addresses(grouped):
    """M5623 (On1), the reprise: a pass cut off at the old pair's delete while web held both addresses; OTHER
    leaves web for batch, B's block rewrites the grouped pair over web's address alone — it blocks A both ways,
    the reprise's proof. The old pair, now wider than the NIC, is never taken off: kept, said, flows the same."""
    f, c, nsg, chaos = _shared_world()
    f.nics[key(WEB_NIC)]["ips"] = [NIC_IP, OTHER]       # the first pass, web still holding both
    chaos.arm("rule.delete", "before", chaos.seen.get(("rule.delete", "before"), 0) + 1, Crash("cut"))
    with pytest.raises(Crash):
        c.migrate_grouped(WEB)
    assert any(p.get("grouped") for p in _entries()[A]["placements"]), "the grouped placement persisted"
    f.nics[key(WEB_NIC)]["ips"] = [NIC_IP]              # OTHER leaves web for batch
    assert c.block_suspicious_ip(B, WEB)["status"] == "blocked"
    assert _g._sides(_pair(f, nsg)[1], "source") == {NIC_IP}, "the grouped pair over web's address alone"
    flows, rules = (_flows(f), _flows(f, BATCH)), _dump(f)
    assert not any(x[2:4] == ("out", A) for x in flows[1]), "batch: A blocked by web's old pair"
    out = c.migrate_grouped(WEB)
    assert not out["migrated"] and any("spills past the NIC's addresses" in k for k in out["kept"]), out
    assert (_flows(f), _flows(f, BATCH)) == flows and _dump(f) == rules


# ── On2: only the names judged ──────────────────────────────────────────────────────────────────────────

def test_the_migration_never_deletes_a_half_under_the_second_name_it_never_judged(grouped):
    """M5624 (On2): a person wrote a deny under the second name's `-out` (web to B). The migration judged the
    placement's pair alone: it takes that pair off, never the second name's half. Web's flows the same."""
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    second = c._placement_rule_bases(c._block_rule_prefix(A), "web", "web-nic", WEB_NIC)[1]
    _put(f, "rg-app", "nsg-web", f"{second}-out", _rule(3000, "Deny", NIC_IP, B, "Outbound"))
    flows = _flows(f)
    assert not any(x[2:4] == ("out", B) for x in flows), flows
    out = c.migrate_grouped(WEB)
    assert out["status"] == "migrated", out
    assert f"{second}-out".lower() in _rules(f, nsg), "a half it never judged, kept"
    assert _flows(f) == flows


# ── On4: the promotion proved on the NIC as it is now ────────────────────────────────────────────────────

def test_the_promotion_keeps_the_address_for_an_address_the_nic_gained_since(grouped):
    """M5625 (On4): A placed when the NIC held NIC_IP alone; it gains NEW, B's block rewrites the grouped pair over
    both. A customer's allow on the subnet lets NEW reach A before the perimeter: proven on the placement's
    recorded addresses, A would leave the grouped pair and NEW reach it. A stays, said; web's flows the same."""
    f, c, nsg, s_nsg, _ = _world()
    assert c.block_suspicious_ip(A, WEB)["status"] == "blocked"
    f.nics[key(WEB_NIC)]["ips"] = [NIC_IP, NEW]
    assert c.block_suspicious_ip(B, WEB)["status"] == "blocked"
    inb, outb = _pair(f, nsg)
    assert _g._sides(outb, "source") == {NIC_IP, NEW} and A in _g._sides(outb, "destination")
    _put(f, "rg-net", "nsg-subnet", "allow-new-ip-out", _rule(150, "Allow", NEW, A, "Outbound"))
    flows = _flows(f)
    assert not any(x[1:4] == (NEW, "out", A) for x in flows), flows
    out = c.block_suspicious_ip(A, WEB, scope="subnet", replace=True)
    assert A in _g._sides(_pair(f, nsg)[1], "destination"), out
    assert _flows(f) == flows
    assert any("allow-new-ip-out" in g and "stays in the grouped pair" in g for g in out.get("kept_rules") or []), out


def test_the_promotion_keeps_the_address_when_the_nic_cannot_be_read(grouped, monkeypatch):
    """M5625 (On4): the NIC's addresses now unreadable at the proof — not proven, A stays, said."""
    import sys
    f, c, nsg, s_nsg, _ = _world()
    assert c.block_suspicious_ip(A, WEB)["status"] == "blocked"
    flows = _flows(f)
    real = f.network.network_interfaces.get

    def get(rg, name):
        if sys._getframe(1).f_code.co_name == "_now":     # the proof's read alone
            raise RuntimeError("throttled")
        return real(rg, name)
    monkeypatch.setattr(f.network.network_interfaces, "get", get)
    out =c.block_suspicious_ip(A, WEB, scope="subnet", replace=True)
    assert A in _g._sides(_pair(f, nsg)[1], "destination"), out
    assert any("throttled" in g for g in out.get("kept_rules") or []), out
    assert _flows(f) == flows


# ── Off1, On3: the switch, the dry run and the host, read before the lock ──────────────────────────────

def test_off_the_migration_takes_no_lock(monkeypatch):
    """M5626 (Off1): off, `migrate_grouped` returns before the VM's lock — none taken, nothing read nor written."""
    from glorfindel.providers.azure import connector
    f, c, nsg, _, chaos = _world()
    c.block_suspicious_ip(A, WEB)
    calls: list = []
    real = connector._vm_lock
    monkeypatch.setattr(connector, "_vm_lock", lambda *a, **k: calls.append(a) or real(*a, **k))
    rules, seen = _dump(f), dict(chaos.seen)
    assert c.migrate_grouped(WEB)["status"] == "off"
    assert calls == [] and _dump(f) == rules and chaos.seen == seen


def test_in_dry_run_the_migration_takes_no_lock(grouped, monkeypatch):
    """M5626 (Off1): a dry run returns before the lock too."""
    from glorfindel.providers.azure import connector
    f, c, nsg, _, chaos = _world()
    _block_by_hand(f, nsg, A)
    calls: list = []
    monkeypatch.setattr(connector, "_vm_lock", lambda *a, **k: calls.append(a))
    c.dry_run = True
    rules, seen = _dump(f), dict(chaos.seen)
    assert c.migrate_grouped(WEB)["status"] == "dry_run"
    assert calls == [] and _dump(f) == rules and chaos.seen == seen


@pytest.mark.parametrize("host", ["away", "merge"])
def test_off_the_watchs_host_the_migration_is_refused(grouped, monkeypatch, host):
    """M5627 (On3): the migration is the watch's alone (BLK2-Q5) — away from it, refused before the lock, nothing
    read nor written, said."""
    from glorfindel.providers.azure import connector
    f, c, nsg, _, chaos = _world()
    _block_by_hand(f, nsg, A)
    calls: list = []
    real = connector._vm_lock
    monkeypatch.setattr(connector, "_vm_lock", lambda *a, **k: calls.append(a) or real(*a, **k))
    c.grouped_host = host
    rules, seen, flows = _dump(f), dict(chaos.seen), _flows(f)
    out = c.migrate_grouped(WEB)
    assert out["status"] == "refused" and "BLK2-Q5" in out["refused"] and not out["migrated"], out
    assert calls == [] and _dump(f) == rules and chaos.seen == seen and _flows(f) == flows


# ── r5 of BLK2b3, limit 1: the list judged on the read it is written from ──────────────────────────────

def test_the_migration_never_writes_a_list_turned_between_its_two_reads(grouped, monkeypatch):
    """M5629 (r5 of BLK2b3): the list judged whole, then someone turns its inbound rule Outbound before the
    migration reads it again to write it — written from that read, its `*` read as a member, every inbound flow
    behind the subnet's NSG closed. Judged again on that read: nothing written, said; the flows the same."""
    from . import test_perimeter_list as _p
    f, c, _, s_nsg, _ = _world()
    _p._old_perimeter(c, A)
    _p._perimeter(c, B, BATCH)
    real, seen, flows = c._read_pair, [], []

    def read_pair(rg, nsg, names):
        if str(names[0]).lower() == _p.LIST.lower():
            seen.append(names)
            if len(seen) == 2:                          # between the judgment and the write
                _p._turn(f, s_nsg, "in_to_out")
                flows.append((_p._flows(f), _dump(f)))
        return real(rg, nsg, names)
    monkeypatch.setattr(c, "_read_pair", read_pair)
    out = c.migrate_grouped(WEB)
    assert len(seen) >= 2 and flows, (seen, out)
    assert out["failed"] and "the list's direction turned by someone" in out["failed"][0], out
    assert not out["migrated"] and (_p._flows(f), _dump(f)) == flows[0]
    e = _entries()[A]
    assert not (e.get("perimeter_from") or e.get("perimeter_on")) and e["rule"] != _p.LIST, e
