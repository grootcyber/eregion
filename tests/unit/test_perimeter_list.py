"""BLK2b3 (#1822): a subnet's perimeter as one list per NSG, ours (BLK2-Q4 option 2) — behind the switch, off.

docs/design/blocage-groupe.md §8, §14, §16: only these tests turn `grouped_names.GROUPED` on. Off, a perimeter block
writes today's pair per address. On:
- one In/Out pair per NSG, `glorfindel-block-perimeter-<the NSG's fingerprint>`, no name of the customer's;
- an address leaves the list only when every entry holding it there let go (BLK1c redone, M2592);
- every rewrite under the NSG's lock, between processes too (L27);
- each rewrite noted in the journal (L1W): before, after, the address added or removed, the holders — a write read
  as an address's only where it holds that address;
- the intention noted before the PUT; the promotion judged on the list;
- a pair per address moved into the list by the migration (BLK2b4's path): persisted first, I4D, then taken off;
- each member judged again (Q6), a third party's address kept and said (Q3), the list turned refused (Q2), an
  address unknown off the watch's host refused (Q5); BLK1 counts an address of the list once, whoever holds it.

On the in-memory Azure (fake_azure.py). The oracle: the fake's rules, the flows they let through and the state on
disk — never a mark of the code. Documentation addresses (RFC 5737). No Azure, no model.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from glorfindel.providers.azure import grouped_names

from azure.core.exceptions import HttpResponseError

from .fake_azure import Crash, _error, open_flows, vm_id
from . import test_grouped_block as _g
from .test_grouped_block import A, B, C, WEB, X, _entries, _pair, _rules, _sides, _world

home, grouped = _g.home, _g.grouped                # the fixtures: `home` autouse, the switch on

BATCH = vm_id("rg-app", "batch")
LIST = grouped_names.perimeter_base("rg-net", "nsg-subnet")
WHERE = "rg-net/nsg-subnet"


def _list(f, s_nsg) -> tuple[dict | None, dict | None]:
    rules = _rules(f, s_nsg)
    return rules.get(LIST), rules.get(f"{LIST}-out")


def _members(f, s_nsg) -> tuple[set, set]:
    inb, outb = _list(f, s_nsg)
    return (_sides(inb, "source") if inb else set()), (_sides(outb, "destination") if outb else set())


def _perimeter(c, ip, rid=WEB, **kw) -> dict:
    return c.block_suspicious_ip(ip, rid, scope="subnet", **kw)


def _of(rid) -> dict:
    from glorfindel.response.state import _load_block_entries
    return {e["ip"]: e for e in _load_block_entries(rid)}


def _ours(f, nsg) -> list[str]:
    return sorted(n for n in _rules(f, nsg) if n.startswith("glorfindel-"))


def _next(chaos, op: str, phase: str) -> int:
    """The next call of `op` in `phase`: the fault armed for it (the counts run from the world's creation)."""
    return chaos.seen.get((op, phase), 0) + 1


def _journal() -> list[dict]:
    from glorfindel.response.pair_journal import _pair_journal
    path = _pair_journal()
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


# ── Off: today's pair per address ───────────────────────────────────────────────────────────────────────

def test_off_a_perimeter_block_writes_its_pair_per_address_and_no_list():
    f, c, _, s_nsg, _ = _world()
    assert grouped_names.GROUPED is False
    out = _perimeter(c, A)
    assert out["status"] == "blocked", out
    names = _ours(f, s_nsg)
    assert names and not any(grouped_names.is_perimeter_list(n) for n in names), names
    e = _entries()[A]
    assert e["scoped"] is False and not grouped_names.is_perimeter_list(e["rule"])
    assert not {"perimeter_on", "perimeter_from", "perimeter_new"} & set(e)


# ── On: one list per NSG ────────────────────────────────────────────────────────────────────────────────

def test_the_lists_name_is_the_nsgs_fingerprint_alone_and_read_as_no_address():
    from glorfindel.providers.azure.block_names import vm_block_prefix
    for fam, head in ((4, "glorfindel-block-perimeter-"), (6, "glorfindel-block-perimeter6-")):
        name = grouped_names.perimeter_base("rg-Net", "NSG-subnet", fam)
        assert name == grouped_names.perimeter_base("rg-net", "nsg-subnet", fam), "by the NSG, whatever the case"
        assert name.startswith(head) and "nsg" not in name[len(head):] and len(f"{name}-out") <= 80
        for n in (name, f"{name}-out"):
            assert grouped_names.is_perimeter_list(n) and not grouped_names.is_grouped_name(n)
            assert vm_block_prefix(n) is None, n
    assert grouped_names.perimeter_base("rg-net", "nsg-other") != LIST


def test_a_perimeter_block_writes_the_nsgs_list(grouped):
    f, c, _, s_nsg, _ = _world()
    out = _perimeter(c, A)
    assert out["status"] == "blocked", out
    inb, outb = _list(f, s_nsg)
    assert _sides(inb, "source") == {A} and _sides(inb, "destination") == {"*"}
    assert _sides(outb, "destination") == {A} and _sides(outb, "source") == {"*"}
    assert inb["access"] == outb["access"] == "Deny" and 200 <= inb["priority"] <= 999
    assert _ours(f, s_nsg) == [LIST, f"{LIST}-out"], "no pair per address beside the list"
    e = _entries()[A]
    assert e["rule"] == LIST and e["nsg"].lower() == WHERE and e["scoped"] is False
    assert not any(e.get(k) for k in ("perimeter_on", "perimeter_new", "perimeter_from")), e


def test_two_vms_perimeters_share_one_list_on_their_subnets_nsg(grouped):
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _perimeter(c, B, BATCH)
    assert _members(f, s_nsg) == ({A, B}, {A, B})
    assert _ours(f, s_nsg) == [LIST, f"{LIST}-out"]
    assert _of(BATCH)[B]["rule"] == LIST


# ── BLK1c redone: an address leaves only when all its holders let go (M2592) ─────────────────────────────

def test_an_address_leaves_the_list_only_when_all_its_holders_let_go(grouped):
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _perimeter(c, A, BATCH)
    _perimeter(c, B, BATCH)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    assert _members(f, s_nsg) == ({A, B}, {A, B}), "batch still holds A there"
    assert any("batch" in k and A in k for k in out.get("perimeter_kept") or []), out
    assert A not in _entries()
    out = c.unblock_ip(A, BATCH)
    assert _members(f, s_nsg) == ({B}, {B}), out
    c.unblock_ip(B, BATCH)
    assert _list(f, s_nsg) == (None, None), "the last address out deletes the list, never an empty one"


def test_a_lift_with_a_block_file_unreadable_keeps_the_address(grouped, monkeypatch):
    """Its holders unknown (SEC3 N-06, as BLK1c): kept, said — never taken off another VM's perimeter."""
    from glorfindel.providers.azure import perimeter_list
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    monkeypatch.setattr(perimeter_list, "blocks_unread", lambda: ["blocks/other.json"])
    out = c.unblock_ip(A, WEB)
    assert _members(f, s_nsg) == ({A}, {A})
    assert any("can't be read" in k for k in out.get("perimeter_kept") or []), out


# ── L1W redone: the journal ─────────────────────────────────────────────────────────────────────────────

def test_each_rewrite_of_the_list_is_noted_before_after_the_address_and_its_holders(grouped):
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _perimeter(c, B, BATCH)
    c.unblock_ip(A, WEB)
    lines = [x for x in _journal() if x["pair"] == f"{WHERE}/{LIST}"]
    assert [(x["before"], x["after"], x.get("added"), x.get("removed")) for x in lines] == [
        ([], [A], A, None), ([A], [A, B], B, None), ([A, B], [B], None, A)], lines
    # The address added holds already (its intention, noted before the PUT); the one removed, until it is written.
    assert [x["holders"] for x in lines] == [{A: ["web"]}, {A: ["web"], B: ["batch"]}, {A: ["web"], B: ["batch"]}]


def test_a_write_of_the_list_is_an_addresss_only_where_it_holds_it(grouped):
    from glorfindel.response.pair_journal import pair_written_since
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    since = "2000-01-01T00:00:00+00:00"
    k = f"{WHERE}/{LIST}".lower()
    assert pair_written_since({f"{k}|{A}"}, since)
    assert not pair_written_since({f"{k}|{C}"}, since), "another address's write is not this one's"
    _perimeter(c, C, BATCH)
    assert pair_written_since({f"{k}|{C}"}, since)


# ── L27: one lock per NSG, between processes ────────────────────────────────────────────────────────────

_NSG_HOLDER = textwrap.dedent("""
    import sys, time
    from pathlib import Path
    from glorfindel import actions
    iso, ready, stop = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    actions._ISOLATION_STATE_DIR = iso
    with actions._nsg_lock(sys.argv[4]):
        ready.write_text("in")
        deadline = time.monotonic() + 60
        while not stop.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
""")


@pytest.mark.skipif(sys.platform == "win32", reason="flock: POSIX only")
def test_a_lift_waits_for_the_nsgs_lock_another_process_holds(grouped, tmp_path, monkeypatch):
    """Another process (the console, the CLI) holds the subnet NSG's lock: the lift neither reads the holders nor
    writes the list — refused within its wait, said, the address kept, the entry kept for the next try."""
    from glorfindel import actions
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    monkeypatch.setenv("GLORFINDEL_VM_LOCK_WAIT_S", "0.5")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    ready, stop = tmp_path / "held", tmp_path / "let-go"
    holder = subprocess.Popen([sys.executable, "-c", _NSG_HOLDER, str(actions._ISOLATION_STATE_DIR), str(ready),
                               str(stop), WHERE], env=env)
    try:
        deadline = time.monotonic() + 30
        while not ready.exists():
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.05)
        out = c.unblock_ip(A, WEB)
    finally:
        stop.touch()
        assert holder.wait(timeout=60) == 0
    assert _members(f, s_nsg) == ({A}, {A}), out
    assert "busy" in json.dumps(out) and A in _entries(), out
    assert c.unblock_ip(A, WEB)["status"] == "unblocked"
    assert _list(f, s_nsg) == (None, None)


# ── The intention before the PUT ────────────────────────────────────────────────────────────────────────

def test_the_intention_is_on_disk_before_the_lists_put(grouped):
    """A promotion lies between the write and the entry: from the PUT on, the address has a holder on disk."""
    f, c, _, s_nsg, chaos = _world()
    seen = []
    real = chaos.__call__

    def spy(op, phase, write):
        if op == "rule.write" and phase == "before":
            seen.append(dict(_entries().get(A) or {}))
        return real(op, phase, write)
    f.chaos = spy
    _perimeter(c, A)
    assert seen and all((e.get("perimeter_on") or {}).get("rule") == LIST for e in seen), seen
    assert not {"perimeter_on", "perimeter_new"} & set(_entries()[A])


def test_a_refusal_before_any_put_leaves_no_entry_a_put_that_raised_keeps_its_holder(grouped):
    """Refused before any write (Q2 here): its intention taken off with the entry it made. A PUT that raised —
    landed or not, a process that died after it —: the intention stays, a holder (a card more, never one less),
    lifted by the unblock as any entry."""
    f, c, _, s_nsg, chaos = _world()
    _perimeter(c, A)
    _list(f, s_nsg)[0]["access"] = "Allow"
    with pytest.raises(Exception, match="BLK2-Q2"):
        _perimeter(c, B)
    assert B not in _entries(), "nothing written: its intention taken off"
    _list(f, s_nsg)[0]["access"] = "Deny"
    chaos.arm("rule.write", "before", _next(chaos, "rule.write", "before"),
              _error(HttpResponseError, 400, "(InvalidRequest) refused"))
    with pytest.raises(HttpResponseError):
        _perimeter(c, B)
    assert (_entries()[B].get("perimeter_on") or {}).get("rule") == LIST
    chaos.arm("rule.write", "after", _next(chaos, "rule.write", "after"), Crash("after the PUT"))   # it dies there
    with pytest.raises(Crash):
        _perimeter(c, C)
    assert C in _members(f, s_nsg)[0]
    assert (_entries()[C].get("perimeter_on") or {}).get("rule") == LIST, "written: its holder stays"
    for ip in (B, C):
        c.unblock_ip(ip, WEB)
    assert _members(f, s_nsg) == ({A}, {A}) and set(_entries()) == {A}


# ── The promotion: the list written, then the VM's pair; the proof judged on the list ───────────────────

def test_a_promotion_takes_the_address_out_of_the_vms_pair_once_the_list_covers_it(grouped):
    f, c, nsg, s_nsg, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}
    out = _perimeter(c, A, replace=True)
    assert _members(f, s_nsg) == ({A}, {A}), out
    assert _sides(_pair(f, nsg)[0], "source") == {B}, out
    e = _entries()[A]
    assert e["rule"] == LIST and e["scoped"] is False and not e.get("placements"), e


# ── The migration: a pair per address into the list (BLK2b4's path) ─────────────────────────────────────

def _old_perimeter(c, ip, rid=WEB):
    grouped_names.GROUPED = False
    try:
        return _perimeter(c, ip, rid)
    finally:
        grouped_names.GROUPED = True


def test_a_perimeter_pair_per_address_moves_into_the_list_persisted_before_it_goes(grouped):
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    old = [n for n in _ours(f, s_nsg) if not grouped_names.is_perimeter_list(n)]
    assert len(old) == 2
    out = c.migrate_grouped(WEB)
    assert out["status"] == "migrated", out
    assert _ours(f, s_nsg) == [LIST, f"{LIST}-out"] and _members(f, s_nsg) == ({A}, {A})
    e = _entries()[A]
    assert e["rule"] == LIST and not (e.get("perimeter_from") or e.get("perimeter_on")), e
    assert c.migrate_grouped(WEB)["status"] == "nothing"


def test_a_crash_at_the_old_pairs_delete_keeps_it_noted_the_next_pass_ends_it(grouped):
    f, c, _, s_nsg, chaos = _world()
    _old_perimeter(c, A)
    chaos.arm("rule.delete", "before", 1, Crash("before the old pair's delete"))   # the process dies there
    with pytest.raises(Crash):
        c.migrate_grouped(WEB)
    e = _entries()[A]
    assert e["rule"] == LIST and e["perimeter_from"]["rule"].startswith("glorfindel-block-"), e
    assert len(_ours(f, s_nsg)) == 4, "the list written, the old pair kept: persisted before any removal"
    assert c.migrate_grouped(WEB)["status"] == "migrated"
    assert _ours(f, s_nsg) == [LIST, f"{LIST}-out"] and not _entries()[A].get("perimeter_from")


def test_an_old_perimeter_pair_an_allow_separates_from_the_list_stays_said(grouped):
    """I4D: the old pair at 200, an allow of the address at 201, the list after it — taking the old pair off would
    let the address through: kept, said."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _g._put(f, "rg-net", "nsg-subnet", "allow-partner", _g._rule(201, "Allow", A, "*"))
    out = c.migrate_grouped(WEB)
    assert any("an allow lies between" in k for k in out.get("kept") or []), out
    assert len(_ours(f, s_nsg)) == 4
    assert _entries()[A]["perimeter_from"]


# r1 (F1, F2, F4): the migration and the retirement change the form only — never a flow. Read on batch, behind the
# same subnet NSG: A and the addresses an old pair widened by someone covers too (B in the /24, X in a list).
WAYS = tuple((d, a, p) for a in (A, B, X) for d, p in (("in", 22), ("in", 443), ("out", 22), ("out", 443)))


def _batch_flows(f) -> frozenset:
    return open_flows(f.snapshot(), BATCH, WAYS)


def _old_pair(f, s_nsg) -> tuple[dict, dict]:
    rules = _rules(f, s_nsg)
    inb, outb = sorted(n for n in rules if n.startswith("glorfindel-") and not grouped_names.is_perimeter_list(n))
    return rules[inb], rules[outb]


def _widen(f, s_nsg, how: str) -> None:
    """Someone changed the old pair: more sources, a /24, or narrowed to a port."""
    inb, outb = _old_pair(f, s_nsg)
    if how == "port":
        inb["destination_port_range"] = outb["destination_port_range"] = "22"
        return
    wide = [A, X] if how == "sources" else ["198.51.100.0/24"]
    inb["source_address_prefix"], inb["source_address_prefixes"] = None, wide
    outb["destination_address_prefix"], outb["destination_address_prefixes"] = None, wide


@pytest.mark.parametrize("how", ["sources", "net", "port"])
def test_an_old_perimeter_pair_that_covers_more_than_its_address_is_neither_taken_nor_deleted(grouped, how):
    """M5663 (r1 F1): taken off, a pair that lists more than its address (or narrowed, then written whole) would
    open, or close, what the list doesn't hold — kept as it is, nothing written, said; batch's flows the same."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _widen(f, s_nsg, how)
    flows = _batch_flows(f)
    out = c.migrate_grouped(WEB)
    assert any("not a whole block of" in k for k in out["kept"]), out
    assert _batch_flows(f) == flows and _list(f, s_nsg) == (None, None) and len(_ours(f, s_nsg)) == 2
    assert not _entries()[A].get("perimeter_from") and not _entries()[A].get("perimeter_on")


def test_the_block_path_never_deletes_an_old_perimeter_pair_that_covers_more(grouped):
    """M5663, M5664 (r1 F1): the address blocked again with the switch on — the list written, the old pair widened
    by someone kept beside it (`_retire_old_perimeter`, which the reprise on `perimeter_from` runs too), said."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _widen(f, s_nsg, "sources")
    flows = _batch_flows(f)
    out = _perimeter(c, A)
    assert out["status"] == "blocked", out
    assert any("not a whole block of" in k for k in out.get("perimeter_from") or []), out
    assert _batch_flows(f) == flows and len(_ours(f, s_nsg)) == 4
    assert _entries()[A]["perimeter_from"], "noted: the next pass judges it again"
    assert c.migrate_grouped(WEB)["status"] == "kept" and _batch_flows(f) == flows


def test_the_migration_never_closes_what_an_allow_before_the_old_pair_lets_through(grouped):
    """M5665 (r1 F2): the old pair at 260, a customer's allow of A on 443 at 250, 200 free for the list — moved
    there, A would no longer reach batch on 443. Kept, said; the flow stays open."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    for r in _old_pair(f, s_nsg):
        r["priority"] = 260
    _g._put(f, "rg-net", "nsg-subnet", "allow-partner", _g._rule(250, "Allow", A, "*", port="443"))
    _g._put(f, "rg-app", "nsg-batch", "allow-https", _g._rule(300, "Allow", "*", "*", port="443"))
    flows = _batch_flows(f)
    assert any(x[2:] == ("in", A, 443) for x in flows), flows
    out = c.migrate_grouped(WEB)
    assert any("it would close more" in k for k in out["kept"]), out
    assert _batch_flows(f) == flows and _list(f, s_nsg) == (None, None)


def test_off_the_watchs_host_the_retirement_keeps_an_old_pair_holding_an_unknown_address(grouped):
    """M5667 (r1 F4): BLK2-Q5 at the old pair's delete too — away from the watch, an address no entry here names
    refuses the removal, said with the watch's own command."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _widen(f, s_nsg, "sources")
    c.grouped_host = "away"
    out = _perimeter(c, A)
    assert any("runs elsewhere" in k and X in k for k in out.get("perimeter_from") or []), out
    assert len(_ours(f, s_nsg)) == 4


def test_off_the_migration_leaves_a_perimeter_pair_as_it_is():
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    before = _ours(f, s_nsg)
    assert c.migrate_grouped(WEB)["status"] in {"nothing", "off"}
    assert _ours(f, s_nsg) == before


# ── The guards ──────────────────────────────────────────────────────────────────────────────────────────

def test_a_member_the_guard_refuses_now_and_azure_lost_is_abandoned_said(grouped, monkeypatch):
    """BLK2-Q6: judged again before it is written — one Azure no longer holds, refused now, is not written again."""
    from glorfindel.response import policy
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _perimeter(c, B)
    inb, outb = _list(f, s_nsg)
    inb["source_address_prefixes"], outb["destination_address_prefixes"] = [A], [A]
    real = policy.blockable_ip

    def guard(ip, *a, **k):
        if ip == B:
            raise ValueError("protected now")
        return real(ip, *a, **k)
    monkeypatch.setattr(policy, "blockable_ip", guard)
    monkeypatch.setattr("glorfindel.providers.azure.grouped_guards.blockable_ip", guard)
    out = _perimeter(c, C)
    assert _members(f, s_nsg) == ({A, C}, {A, C}), out
    assert out.get("abandoned") == [B] and B not in _entries(), out


D = "198.51.100.10"


def _b_lost_and_protected(monkeypatch):
    """web holds A, batch holds B in the list; Azure lost B, the guard refuses it now."""
    from glorfindel.response import policy
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _perimeter(c, B, BATCH)
    inb, outb = _list(f, s_nsg)
    inb["source_address_prefixes"], outb["destination_address_prefixes"] = [A], [A]
    real = policy.blockable_ip

    def guard(ip, *a, **k):
        if ip == B:
            raise ValueError("protected now")
        return real(ip, *a, **k)
    monkeypatch.setattr(policy, "blockable_ip", guard)
    monkeypatch.setattr("glorfindel.providers.azure.grouped_guards.blockable_ip", guard)
    monkeypatch.setattr("glorfindel.providers.azure.blocks.blockable_ip", guard)
    return f, c, s_nsg


def test_a_member_abandoned_is_every_holders_not_only_the_writers(grouped, monkeypatch):
    """M5666 (r1 F3, r2 N2): batch holds B in the list, Azure lost it, the guard refuses it now; web's write
    abandons it — batch's entry said (its card, `held_elsewhere`), written by batch's own path alone (its lock):
    B written again by no holder, web's writes nor batch's, and batch's own write closes its entry."""
    from glorfindel import escalations
    f, c, s_nsg = _b_lost_and_protected(monkeypatch)
    out = _perimeter(c, C)
    assert _members(f, s_nsg) == ({A, C}, {A, C}) and out.get("abandoned") == [B], out
    assert out.get("held_elsewhere") == [f"{B} (batch)"], out
    assert any(B in json.dumps(e) and "batch" in json.dumps(e) and "entry stays" in json.dumps(e)
               for e in escalations.pending())
    assert _perimeter(c, X)["status"] == "blocked" and _members(f, s_nsg) == ({A, C, X}, {A, C, X})
    assert _perimeter(c, D, BATCH)["status"] == "blocked", "batch's own write: its entry abandoned, its lock"
    assert _members(f, s_nsg) == ({A, C, D, X}, {A, C, D, X}) and B not in _of(BATCH), _of(BATCH)
    with pytest.raises(ValueError, match="protected now"):
        _perimeter(c, B, BATCH)                           # a block of it: the guard of every block refuses it
    assert B not in _members(f, s_nsg)[0] | _members(f, s_nsg)[1]


def test_an_abandon_never_writes_another_vms_state_without_its_lock(grouped, monkeypatch):
    """M5669 (r2 N2): batch's lock held by another thread — web's write abandons B, batch's: batch's state is not
    written while its lock is held (one writer per VM, `_vm_lock`); nothing of web's write waits for it."""
    import threading
    from glorfindel.response.locks import _vm_lock
    f, c, s_nsg = _b_lost_and_protected(monkeypatch)
    before = json.dumps(_of(BATCH), sort_keys=True)
    held, done = threading.Event(), threading.Event()

    def hold():
        with _vm_lock("batch"):
            held.set()
            done.wait(30)
    t = threading.Thread(target=hold)
    t.start()
    try:
        assert held.wait(10)
        out = _perimeter(c, C)
        assert json.dumps(_of(BATCH), sort_keys=True) == before, "batch's state written under another's lock"
    finally:
        done.set()
        t.join(10)
    assert out.get("abandoned") == [B] and _members(f, s_nsg) == ({A, C}, {A, C}), out


def test_the_migration_writes_back_no_member_azure_lost_in_any_mode(grouped):
    """M5668 (r2 N1): the migration runs in every mode, human_only included — the form only: what Azure holds in
    the list now, half by half, plus the address moved in, never the state's members. Batch's B, its list deleted
    on Azure by someone, stays off: the reassertion's to judge, by batch's mode. Batch's flows the same."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _perimeter(c, B, BATCH)
    assert _members(f, s_nsg) == ({B}, {B})
    for n in (LIST, f"{LIST}-out"):
        del _rules(f, s_nsg)[n]                           # a customer removed the list
    flows = _batch_flows(f)
    assert any(x[2:4] == ("out", B) for x in flows), flows
    out = c.migrate_grouped(WEB)
    assert out["status"] == "migrated", out
    assert _members(f, s_nsg) == ({A}, {A}) and _batch_flows(f) == flows
    assert B in _of(BATCH), "batch's entry left as it is: the reassertion's to judge"


def _narrow(lst: tuple, how: str) -> None:
    """Someone narrowed the list, on both its rules: to a port, to a protocol, or its other side to web's NIC."""
    inb, outb = lst
    if how == "port":
        inb["destination_port_range"] = outb["destination_port_range"] = "22"
    elif how == "protocol":
        inb["protocol"] = outb["protocol"] = "Udp"
    else:
        inb["destination_address_prefix"], inb["destination_address_prefixes"] = _g.NIC_IP, None
        outb["source_address_prefix"], outb["source_address_prefixes"] = _g.NIC_IP, None


@pytest.mark.parametrize("how", ["port", "protocol", "side"])
def test_the_migration_never_widens_a_list_someone_narrowed(grouped, how):
    """M5672 (r3 N3): the migration writes the list whole — every protocol and port, `*` on its other side. A list
    someone narrowed (a port, a protocol, its other side) would be widened: a flow closed in every mode, human_only
    included. Kept as it is, nothing written, said: the reassertion's to judge. Batch's flows the same."""
    from glorfindel.config import AutonomyConfig
    from glorfindel.response.grouped_migration import migrate_pass
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _perimeter(c, B, BATCH)
    _narrow(_list(f, s_nsg), how)
    flows, rules = _batch_flows(f), json.dumps(_rules(f, s_nsg), sort_keys=True, default=str)
    assert any(x[2:] == ("out", B, 443) for x in flows), flows
    autonomy = AutonomyConfig()
    assert autonomy.resolve("web") == "human_only"
    assert migrate_pass(c, autonomy) == []
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and not out["migrated"], out
    assert any("the list's form changed by someone" in k and "reassertion's to judge" in k for k in out["kept"]), out
    assert _batch_flows(f) == flows and json.dumps(_rules(f, s_nsg), sort_keys=True, default=str) == rules
    e = _entries()[A]
    assert not (e.get("perimeter_from") or e.get("perimeter_on")) and e["rule"] != LIST, e


NOBODY = "192.0.2.99"                                       # no entry's, no rule's: an address with no link
EVERY_WAY = WAYS + tuple((d, NOBODY, p) for d, p in (("in", 22), ("in", 443), ("out", 22), ("out", 443)))


def _flows(f) -> tuple[frozenset, frozenset]:
    snap = f.snapshot()
    return open_flows(snap, WEB, EVERY_WAY), open_flows(snap, BATCH, EVERY_WAY)


def _turn(f, s_nsg, how: str) -> str:
    """Someone changed one attribute of the list the migration writes (r4 N4, its family): the words it is kept
    with. A direction turned (A: the inbound rule Outbound; B: the outbound one Inbound; both), a member that is no
    address (a wildcard, `any`, a range, an application security group), or its number moved after an allow."""
    from types import SimpleNamespace
    assert all(r.get("priority") not in (300, 800, 900, 950) for r in _rules(f, s_nsg).values())
    for rg, nsg in (("rg-net", "nsg-subnet"), ("rg-app", "nsg-web"), ("rg-app", "nsg-batch")):   # in on 443
        _g._put(f, rg, nsg, "allow-web", _g._rule(950, "Allow", "*", "*", port="443"))
    inb, outb = _list(f, s_nsg)
    if how in ("in_to_out", "both"):
        inb["direction"] = "Outbound"
    if how in ("out_to_in", "both"):
        outb["direction"] = "Inbound"
    if how in ("in_to_out", "out_to_in"):                   # Azure: one number per direction
        (inb if how == "in_to_out" else outb)["priority"] = 300
    if how in ("in_to_out", "out_to_in", "both"):
        return "the list's direction turned by someone"
    if how == "wildcard":
        inb["source_address_prefixes"] = [*inb["source_address_prefixes"], "*"]
    elif how == "any":
        outb["destination_address_prefixes"] = [*outb["destination_address_prefixes"], "any"]
    elif how == "range":
        inb["source_address_prefixes"] = [*inb["source_address_prefixes"], "198.51.100.0/24"]
    elif how == "asg":
        inb["source_address_prefixes"], inb["source_address_prefix"] = None, None
        inb["source_application_security_groups"] = [SimpleNamespace(id="/subscriptions/s/asg-somebody")]
    if how in ("wildcard", "any", "range", "asg"):
        return "something else than addresses"
    _g._put(f, "rg-net", "nsg-subnet", "allow-https", _g._rule(800, "Allow", "*", "*", port="443"))
    inb["priority"] = 900                                   # after the customer's allow: B on 443 let in
    return "the list's number moved by someone"


@pytest.mark.parametrize("how", ["in_to_out", "out_to_in", "both", "wildcard", "any", "range", "asg", "priority"])
def test_the_migration_never_puts_back_what_someone_changed_in_the_list(grouped, how):
    """M5673, M5674 (r4 N4): the migration writes each rule of the list as a block writes it — its direction, every
    protocol and port, its members on the attackers' side, `*` on the other, its number. A rule turned the other
    way would read its other side (`*`) as members: a deny of `*` written, every flow of that side closed behind the
    subnet's NSG, in every mode. A wildcard, a range or a group among the members, a number moved after an allow:
    put back, a flow opened or closed. Kept as it is, nothing written, said — human_only; web's and batch's flows
    the same, an address with no link among the probes."""
    from glorfindel.config import AutonomyConfig
    from glorfindel.response.grouped_migration import migrate_pass
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _perimeter(c, B, BATCH)
    words = _turn(f, s_nsg, how)
    flows, rules = _flows(f), json.dumps(_rules(f, s_nsg), sort_keys=True, default=str)
    autonomy = AutonomyConfig()
    assert autonomy.resolve("web") == "human_only"
    assert migrate_pass(c, autonomy) == []
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and not out["migrated"] and not out["failed"], out
    assert any(words in k and "nothing written" in k for k in out["kept"]), out
    assert _flows(f) == flows and json.dumps(_rules(f, s_nsg), sort_keys=True, default=str) == rules
    e = _entries()[A]
    assert not (e.get("perimeter_from") or e.get("perimeter_on")) and e["rule"] != LIST, e


def test_the_migration_changes_no_flow_with_a_rule_of_the_list_turned_into_an_allow(grouped):
    """r4 N4's family: the list's inbound rule turned into an allow — refused before any write (BLK2-Q2, the
    reassertion's), said as a failure tried again; the intention let go, no flow changed."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _perimeter(c, B, BATCH)
    _list(f, s_nsg)[0]["access"] = "Allow"
    flows, rules = _flows(f), json.dumps(_rules(f, s_nsg), sort_keys=True, default=str)
    out = c.migrate_grouped(WEB)
    assert out["failed"] and "BLK2-Q2" in out["failed"][0] and not out["migrated"], out
    assert _flows(f) == flows and json.dumps(_rules(f, s_nsg), sort_keys=True, default=str) == rules
    e = _entries()[A]
    assert not (e.get("perimeter_from") or e.get("perimeter_on")) and e["rule"] != LIST, e


@pytest.mark.parametrize("gone", [0, 1])
def test_the_migration_changes_no_flow_with_a_rule_of_the_list_gone(grouped, gone):
    """r4 N4's family: one rule of the list deleted by someone — written again with the moved address alone, which
    its old pair already blocks both ways; the other rule as Azure holds it. No flow changed, web's nor batch's."""
    f, c, _, s_nsg, _ = _world()
    _old_perimeter(c, A)
    _perimeter(c, B, BATCH)
    del _rules(f, s_nsg)[(LIST, f"{LIST}-out")[gone]]
    flows = _flows(f)
    out = c.migrate_grouped(WEB)
    assert out["status"] == "migrated", out
    assert _members(f, s_nsg) == (({A}, {A, B}) if gone == 0 else ({A, B}, {A})) and _flows(f) == flows


def test_a_third_partys_address_in_the_list_is_kept_and_said(grouped):
    """BLK2-Q3: read in the list with no entry, it passes the guards — kept in both rules, said, never adopted."""
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    inb, outb = _list(f, s_nsg)
    inb["source_address_prefixes"], outb["destination_address_prefixes"] = [A, X], [A, X]
    out = _perimeter(c, B, BATCH)
    assert _members(f, s_nsg) == ({A, B, X}, {A, B, X}), out
    assert out["foreign"] == [X] and X not in _entries() and X not in _of(BATCH)
    c.unblock_ip(A, WEB)
    assert _members(f, s_nsg) == ({B, X}, {B, X}), "a lift keeps it too"


def test_a_list_someone_turned_into_an_allow_is_not_written_over_by_an_addition(grouped):
    """BLK2-Q2: refused, nothing written, no entry; the reassertion alone puts it back."""
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _list(f, s_nsg)[0]["access"] = "Allow"
    with pytest.raises(Exception, match="BLK2-Q2"):
        _perimeter(c, B, BATCH)
    assert _list(f, s_nsg)[0]["access"] == "Allow" and B not in _of(BATCH)


def test_off_the_watchs_host_an_address_the_state_doesnt_know_refuses(grouped):
    """BLK2-Q5: the watch is the authority — away from it, an address read in the list that this host's state
    doesn't know refuses the write, nothing written."""
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    inb, outb = _list(f, s_nsg)
    inb["source_address_prefixes"], outb["destination_address_prefixes"] = [A, X], [A, X]
    c.grouped_host = "away"
    with pytest.raises(Exception, match=X):
        _perimeter(c, B, BATCH)
    assert _members(f, s_nsg) == ({A, X}, {A, X}) and B not in _of(BATCH)


def test_blk1_counts_an_address_of_the_list_once_whoever_holds_it(grouped):
    """§10: the list is one pair per address — two VMs holding A there count A once, B on its own."""
    from glorfindel.internet_blocks import _pairs
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _perimeter(c, A, BATCH)
    _perimeter(c, B, BATCH)
    web_a, batch_a, batch_b = _pairs(_entries()[A]), _pairs(_of(BATCH)[A]), _pairs(_of(BATCH)[B])
    assert web_a == batch_a and len(web_a) == 1
    assert batch_b != batch_a and len(batch_b) == 1


def test_the_unblock_reads_no_list_rule_as_a_vm_rule(grouped):
    """The sweep of step 3 reads the NICs' NSGs: the list, every VM's of the subnet, is never taken off by name."""
    f, c, _, s_nsg, _ = _world()
    _perimeter(c, A)
    _perimeter(c, B, BATCH)
    c.unblock_ip(B, BATCH)
    assert _members(f, s_nsg) == ({A}, {A}) and _ours(f, s_nsg) == [LIST, f"{LIST}-out"]
