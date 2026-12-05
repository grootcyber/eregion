"""BLK1c (#1623): the lift of a block of the Internet held in doubt, and said — the findings of BLK1's review
after its merge, each reproduced here first on the in-memory Azure (tests/unit/fake_azure.py), then fixed.

The sense of every one: a block lifted too soon or without a trace, never a workload cut. The safe sense:
in doubt, the lift is held, and said (the VM's thread, ~/.glorfindel/internet_lifts.jsonl, or the log).
Every identifier is made up (repository public): documentation addresses (RFC 5737), example names. No
Azure, no model.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from glorfindel import internet_blocks, internet_lift, internet_seen

from . import test_internet_blocks as _base
from .test_internet_blocks import (
    A, B, C, LONG_AGO, WEB, WEEK, _blocked_at, _detection, _entry, _notices, _rules, _set_blocked_at,
    _store, _trace,
)

# test_internet_blocks's fixtures, by their own names: the in-memory Azure, glorfindel-config.yaml, the store.
azure, cfg_file, store = _base.azure, _base.cfg_file, _base.store


# ── 1. The right row: the moment of the row that carries the address ──────────────────────────

def test_a_searched_row_dates_its_own_address():
    """M9828: a search fills `detected_data`; its address is noted at that row's moment — never at the first
    row's (another address, days old), nor at the signal's."""
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    old = now - timedelta(days=6)
    signal = {"event": "detection", "timestamp": old.isoformat(), "context": {},
              "raw_signal": {"detected_data": {"SourceIP": A, "TimeGenerated": (now - timedelta(minutes=1)).isoformat()},
                             "first_result_row": {"SourceIP": B, "TimeGenerated": old.isoformat()}}}
    assert internet_seen.note(signal, now=now) == [A, B]
    seen = internet_seen.table(now)["seen"]
    assert seen == {A: (now - timedelta(minutes=1)).isoformat(), B: old.isoformat()}


def test_an_address_with_no_dated_row_is_noted_now_never_older():
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    old = now - timedelta(days=6)
    signal = {"event": "detection", "timestamp": old.isoformat(), "context": {"suspicious_ip": C},
              "raw_signal": {"detected_data": {"SourceIP": A},
                             "first_result_row": {"SourceIP": B, "TimeGenerated": old.isoformat()}}}
    internet_seen.note(signal, now=now)
    seen = internet_seen.table(now)["seen"]
    assert seen == {A: now.isoformat(), B: old.isoformat(), C: now.isoformat()}


# ── 2. A common lock: two writers, and a note during the lift ──────────────────────────────────

_NOTER = textwrap.dedent("""
    import sys
    from datetime import datetime, timezone
    from pathlib import Path
    from glorfindel import internet_seen
    internet_seen.SEEN_FILE = Path(sys.argv[1])
    now = datetime.fromisoformat(sys.argv[3])
    sig = {"event": "detection", "context": {}, "raw_signal": {"first_result_row": {"SourceIP": sys.argv[2],
           "TimeGenerated": now.isoformat()}}}
    assert internet_seen.note(sig, now=now) == [sys.argv[2]]
""")


def test_two_writers_never_lose_a_note(tmp_path, monkeypatch):
    """M9829: one process reads the store and pauses; another notes A meanwhile; the first writes its copy
    with B — A never lost. The note's read-modify-write takes a lock of the file, as `_vm_lock` (L27)."""
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    real, child = internet_seen._load, {}

    def slow_load():
        data = real()
        env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
        child["p"] = subprocess.Popen([sys.executable, "-c", _NOTER, str(internet_seen.SEEN_FILE), A, now.isoformat()],
                                      env=env)
        try:
            child["p"].wait(timeout=2.5)                 # without the lock it notes A now; with it, it waits
        except subprocess.TimeoutExpired:
            pass
        return data

    monkeypatch.setattr(internet_seen, "_load", slow_load)
    internet_seen.note(_detection(B, now), now=now)
    monkeypatch.setattr(internet_seen, "_load", real)
    assert child["p"].wait(timeout=60) == 0
    assert set(internet_seen.table(now)["seen"]) == {A, B}


def test_a_detection_noted_during_the_lift_waits_for_the_deletion(azure):
    """M9830: the lift reads the last detection under the address's lock and holds it to the deletion — a
    note of that address published meanwhile waits for it (then renews nothing: the block is gone, the next
    decision blocks it again), never slips between the reading and the deletion."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    late = _blocked_at(A) + WEEK + timedelta(hours=1)
    [entry] = internet_blocks.recorded()
    real, seen = c.unblock_ip, {}

    def unblock(ip, rid):
        t = threading.Thread(target=internet_seen.note, args=(_detection(A, late),), kwargs={"now": late})
        t.start()
        t.join(timeout=0.5)
        seen["waiting"] = t.is_alive()
        seen["thread"] = t
        return real(ip, rid)

    c.unblock_ip = unblock
    r = internet_lift.lift(c, entry, "due", "expiry", late)
    seen["thread"].join(timeout=10)
    assert seen["waiting"] is True and r["outcome"] == "lifted"
    assert internet_seen.table(late)["seen"].get(A) == late.isoformat()      # noted after it, never lost


# ── 3. The floor bounds every value ───────────────────────────────────────────────────────────

def test_a_store_of_the_former_shape_naming_the_address_lifts_nothing_at_its_migration(azure):
    """M9831: a former store `{address: moment}` naming the blocked address with an old moment — its floor
    written now, the old moment bounded by it: nothing lifted at the migration's pass."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    internet_seen.SEEN_FILE.write_text(json.dumps({A: (_blocked_at(A) - timedelta(days=30)).isoformat()}))
    late = _blocked_at(A) + 2 * WEEK
    assert internet_blocks.expiry_pass(c, late) == [] and _entry(A)


def test_an_old_moment_rewritten_under_a_recent_floor_lifts_nothing_sooner(azure):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    t0 = _blocked_at(A)
    _store(since=t0 + timedelta(days=10), seen={A: (t0 - timedelta(days=30)).isoformat()})
    assert internet_blocks.expiry_pass(c, t0 + timedelta(days=12)) == [] and _entry(A)
    [r] = internet_blocks.expiry_pass(c, t0 + timedelta(days=17, minutes=1))
    assert r["outcome"] == "lifted"


def test_a_detection_replayed_after_its_eviction_never_lowers_its_floor(azure, monkeypatch):
    f, c, nsg = azure
    monkeypatch.setattr(internet_seen, "MAX_ADDRESSES", 1)
    c.block_suspicious_ip(A, WEB)
    t0 = _blocked_at(A)
    seen = t0 + timedelta(days=3)
    internet_seen.note(_detection(A, seen), now=seen)
    internet_seen.note(_detection(B, seen + timedelta(hours=1)), now=seen + timedelta(hours=1))   # A evicted
    monkeypatch.setattr(internet_seen, "MAX_ADDRESSES", 20000)
    internet_seen.note(_detection(A, t0 - timedelta(days=1)), now=seen + timedelta(hours=2))      # replayed, old
    assert internet_blocks.expiry_pass(c, t0 + WEEK + timedelta(minutes=1)) == [] and _entry(A)


def test_a_migration_is_bounded_as_every_write(monkeypatch):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(internet_seen, "MAX_ADDRESSES", 2)
    internet_seen.SEEN_FILE.write_text(json.dumps({ip: (now - timedelta(hours=i)).isoformat()
                                                   for i, ip in enumerate((A, B, C))}))
    assert set(internet_seen.table(now)["seen"]) == {A, B}
    written = json.loads(internet_seen.SEEN_FILE.read_text())
    assert set(written["seen"]) == {A, B} and written["since"] == now.isoformat()


# ── 4. A block placed by hand never expires alone ─────────────────────────────────────────────

def test_a_block_placed_by_hand_never_expires_nor_falls_for_the_cap(azure, monkeypatch):
    """M9832: the CLI's gesture (`gestures.contain`) writes its provenance at the placement; the expiry and
    the cap read it — kept, counted."""
    from glorfindel import gestures
    f, c, nsg = azure
    gestures.contain(c, "block_suspicious_ip", WEB, ip=A, record=None, drain_followed=False)
    assert _entry(A).get("placed_by") == "manual"
    assert internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK) == [] and _entry(A)
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 0)
    assert internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK) == [] and _entry(A)
    c.block_suspicious_ip(A, WEB)                                   # written again by the watch: still by hand
    assert _entry(A).get("placed_by") == "manual"


def test_a_block_marked_by_hand_since_the_judgement_is_never_lifted(azure):
    from glorfindel.actions import _update_block_entry
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    [entry] = internet_blocks.recorded()
    _update_block_entry(WEB, A, placed_by="manual")
    r = internet_lift.lift(c, entry, "due", "expiry", _blocked_at(A) + 2 * WEEK)
    assert (r["outcome"], r["detail"]) == ("kept", "placed by hand") and _entry(A)


# ── 5. Nothing deleted on what can't be read ──────────────────────────────────────────────────

def _forbidden(what: str):
    from azure.core.exceptions import HttpResponseError
    exc = HttpResponseError(message=f"(AuthorizationFailed) {what}: the client does not have authorization")
    exc.status_code = 403
    return exc


def test_a_vm_that_can_t_be_read_keeps_its_rules(azure):
    """M9833: the VM's read refused — every rule kept, the lift held, said once in its thread and traced."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    before = _rules(f, nsg)
    real = f.compute.virtual_machines.get

    def refused(rg, name, *a, **k):
        raise _forbidden(name)

    f.compute.virtual_machines.get = refused
    late = _blocked_at(A) + 2 * WEEK
    for _ in range(2):
        [r] = internet_blocks.expiry_pass(c, late)
        assert r["outcome"] == "held" and "unreadable" in r["detail"]
    assert _rules(f, nsg) == before and _entry(A)
    [notice] = _notices(internet_lift.HELD_KIND)
    assert notice["level"] == "unknown" and A in notice["text"]
    assert [t["outcome"] for t in _trace()] == ["held"]                       # once until it changes
    f.compute.virtual_machines.get = real
    [r] = internet_blocks.expiry_pass(c, late)
    assert r["outcome"] == "lifted" and _entry(A) == {}


def test_an_nsg_whose_rules_can_t_be_read_keeps_them_even_where_a_delete_would_pass(azure):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    before = _rules(f, nsg)
    real = c._network.security_rules.list

    def listing(rg, name, *a, **k):
        if name == "nsg-web":
            raise _forbidden(name)
        return real(rg, name, *a, **k)

    c._network.security_rules.list = listing
    [r] = internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK)
    assert r["outcome"] == "held" and "rg-app/nsg-web" in r["detail"]
    assert _rules(f, nsg) == before and _entry(A)


# ── 6. The policy read again under the VM's lock ──────────────────────────────────────────────

@contextmanager
def _before_the_lock(monkeypatch, step):
    """`step` run once, as the VM's lock is taken: what changes while the lift waits for it."""
    import glorfindel.actions as actions
    real = actions._vm_lock
    done = []

    @contextmanager
    def lock(name, timeout=None):
        if not done:
            done.append(True)
            step()
        with real(name, timeout=timeout):
            yield

    monkeypatch.setattr(actions, "_vm_lock", lock)
    yield


@pytest.mark.parametrize("cap", [False, True])
def test_an_address_put_in_never_block_while_the_lift_waits_is_kept(azure, cfg_file, monkeypatch, cap):
    """M9834: judged of the Internet, then `never_block` names it before the VM's lock — read again under it,
    kept, for the expiry and for the cap."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    if cap:
        monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 1)
        _set_blocked_at(B, datetime.now(timezone.utc) - timedelta(hours=1))
        _set_blocked_at(A, datetime.now(timezone.utc) - timedelta(hours=2))
        now = datetime.now(timezone.utc)
    else:
        now = _blocked_at(A) + timedelta(days=8)
        _set_blocked_at(B, now)
    with _before_the_lock(monkeypatch, lambda: cfg_file.write_text(f"never_block: [{A}/32]\n")):
        [r] = internet_blocks.expiry_pass(c, now)
    assert (r["ip"], r["outcome"], r["detail"]) == (A, "kept", "no longer of the Internet") and _entry(A)


# ── 7. The cap counted again before each lift; a shared pair as one ───────────────────────────

def _shared(ip, vm, nsg, rule, at):
    from .fake_azure import vm_id
    rg, name = nsg.split("/")
    return {"ip": ip, "resource_id": vm_id("rg", vm), "vm_name": vm, "nsg": nsg, "rule": rule,
            "blocked_at": at.isoformat(), "placements": [{"nsg_rg": rg, "nsg_name": name, "rule": rule}]}


def test_the_cap_never_takes_one_pair_more_than_its_excess(monkeypatch):
    """M9835: three pairs on an NSG capped at two, the oldest a perimeter named by two VMs (the other's entry
    younger than a third block): its pair taken off as one, both its holders lifted — never a second pair."""
    now = datetime.now(timezone.utc)
    p1 = _shared(A, "v1", "rg/sub", "glorfindel-block-perimeter", now - timedelta(days=3))
    p2 = _shared(A, "v2", "rg/sub", "glorfindel-block-perimeter", now)
    own = _shared(B, "v1", "rg/sub", "glorfindel-block-v1", now - timedelta(days=1))
    other = _shared(C, "v1", "rg/sub", "glorfindel-block-v1c", now - timedelta(hours=1))
    every = [p1, p2, own, other]
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 2)
    plan, stuck = internet_blocks.over_cap(every, every, set(), None, now)
    assert sorted(id(e) for e, *_ in plan) == sorted([id(p1), id(p2)]) and stuck == []


def test_a_cap_recovered_before_the_lock_lifts_nothing(azure, monkeypatch):
    from glorfindel.actions import _clear_block_state
    f, c, nsg = azure
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 2)
    for ip in (A, B, C):
        c.block_suspicious_ip(ip, WEB)
    now = datetime.now(timezone.utc)
    _set_blocked_at(A, now - timedelta(days=3))
    _set_blocked_at(B, now - timedelta(days=2))

    def another_lift():
        c.unblock_ip(C, WEB)
        _clear_block_state(WEB, C)

    with _before_the_lock(monkeypatch, another_lift):
        [r] = internet_blocks.expiry_pass(c, now)
    assert (r["ip"], r["kind"], r["outcome"]) == (A, "cap", "kept") and "within its cap" in r["detail"]
    assert _entry(A) and _entry(B)


# ── 8. A lift done is always said and traced ──────────────────────────────────────────────────

def test_a_store_unreadable_after_a_lift_never_hides_it(azure):
    """M9836: the first block lifted, then the store holds a byte that is no UTF-8 — the second read again,
    held; the first said in its VM's thread and traced all the same."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    late = max(_blocked_at(A), _blocked_at(B)) + 2 * WEEK
    real = c.unblock_ip

    def unblock(ip, rid):
        out = real(ip, rid)
        internet_seen.SEEN_FILE.write_bytes(b'{"since": "\xff')
        return out

    c.unblock_ip = unblock
    rows = internet_blocks.expiry_pass(c, late)
    assert sorted(r["outcome"] for r in rows) == ["held", "lifted"]
    held = next(r for r in rows if r["outcome"] == "held")
    assert held["detail"].startswith("internet_seen.json unreadable (not UTF-8")       # read as such, no crash
    lifted = next(r for r in rows if r["outcome"] == "lifted")
    [notice] = _notices(internet_lift.LIFTED_KIND)
    assert lifted["ip"] in notice["text"]
    assert any(t["outcome"] == "lifted" and t["ip"] == lifted["ip"] for t in _trace())


def test_a_lift_that_raises_never_hides_the_ones_before(azure, monkeypatch):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    late = max(_blocked_at(A), _blocked_at(B)) + 2 * WEEK
    real, calls = internet_lift.lift, []

    def lift(*a, **k):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("cut")
        return real(*a, **k)

    monkeypatch.setattr(internet_lift, "lift", lift)
    rows = internet_blocks.expiry_pass(c, late)
    assert sorted(r["outcome"] for r in rows) == ["held", "lifted"]
    assert len(_notices(internet_lift.LIFTED_KIND)) == 1 and [t["outcome"] for t in _trace()].count("lifted") == 1


# ── 9. The first pass, an NSG all of the exposed zone ─────────────────────────────────────────

def test_a_first_pass_lifts_nothing_not_even_for_the_cap(azure, monkeypatch):
    """M9837: the pass that writes the store's floor lifts nothing, the cap included; the next one does."""
    f, c, nsg = azure
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 1)
    internet_seen.SEEN_FILE.unlink()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    now = datetime.now(timezone.utc)
    assert internet_blocks.expiry_pass(c, now) == [] and _entry(A) and _entry(B)
    [r] = internet_blocks.expiry_pass(c, now + timedelta(minutes=1))
    assert (r["kind"], r["outcome"]) == ("cap", "lifted")


def test_an_nsg_past_the_cap_all_of_the_exposed_zone_is_said(azure, monkeypatch, caplog):
    from glorfindel.actions import _update_block_entry
    f, c, nsg = azure
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 1)
    for ip in (A, B):
        c.block_suspicious_ip(ip, WEB)
        _update_block_entry(WEB, ip, exposed={"zone": "203.0.113.0/26"})
    assert internet_blocks.recorded()                               # the watch starts its pass
    with caplog.at_level("WARNING", logger="glorfindel.internet_blocks"):
        assert internet_blocks.expiry_pass(c) == []
    assert any("none of the Internet's left to lift: rg-app/nsg-web (2)" in m for m in caplog.messages)


# ── 10. The minors: the log escaped, an offset said in UTC ────────────────────────────────────

def test_an_external_failure_reaches_the_log_escaped(azure, caplog):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    c.unblock_ip = lambda ip, rid: {"status": "unblock_partial", "failed": ["refused\nforged line \x1b[31mred"]}
    with caplog.at_level("WARNING", logger="glorfindel.internet_lift"):
        [r] = internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK)
    assert r["outcome"] == "failed"
    [line] = [m for m in caplog.messages if "not lifted" in m]
    assert "\n" not in line and "\x1b" not in line and "\\x1b" in line and "\\n" in line


def test_a_moment_with_an_offset_is_said_in_utc():
    entry = {"ip": A, "resource_id": WEB, "blocked_at": "2026-12-01T10:00:00+05:30"}
    now = datetime(2026, 12, 9, tzinfo=timezone.utc)
    seen = {"since": LONG_AGO.isoformat(), "seen": {}}
    assert "(the last 2026-12-01 04:30 UTC)" in internet_blocks.due(entry, seen, now)


def test_the_locks_live_next_to_the_store():
    """Redirected with it by the tests' home: never a lock file in the real ~/.glorfindel."""
    assert internet_seen._lock_dir() == internet_seen.SEEN_FILE.parent / "locks"


# ── 11. After the review r1: a pair shared, a note of another address, the cap's unit, the reads ────

def _subnet(monkeypatch):
    """Two VMs on one subnet behind its NSG, none on their NICs: a perimeter's pair, one for both."""
    from glorfindel.actions import AzureConnector

    from .fake_azure import FakeAzure, vm_id
    f = FakeAzure()
    snsg = f.add_nsg("rg-net", "nsg-subnet")
    subnet = f.add_subnet("rg-net", "vnet", "app", snsg)
    for i, name in enumerate(("v1", "v2")):
        f.add_vm("rg-app", name, [{"rg": "rg-app", "name": f"{name}-nic", "ips": [f"10.0.0.{4 + i}"],
                                   "subnet": subnet, "nsg": None}])
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    return f, c, snsg, vm_id("rg-app", "v1"), vm_id("rg-app", "v2")


def _of(rid: str, ip: str = A) -> dict:
    from glorfindel.actions import _load_block_entries
    return next((e for e in _load_block_entries(rid) if e["ip"] == ip), {})


def _at(rid: str, at: datetime) -> None:
    from glorfindel.actions import _update_block_entry
    _update_block_entry(rid, A, blocked_at=at.isoformat())


def test_a_pair_shared_with_a_block_placed_by_hand_stays_when_the_other_holder_expires(cfg_file, monkeypatch):
    """M9858 (review r1, 1): v1's perimeter placed by hand, v2's by the watch, one pair on the subnet's NSG —
    v2's expiry would take it off, v1's block with it: v2 kept, said once in its thread and traced."""
    from glorfindel import gestures
    f, c, snsg, v1, v2 = _subnet(monkeypatch)
    gestures.contain(c, "block_suspicious_ip", v1, ip=A, scope="subnet", record=None, drain_followed=False)
    c.block_suspicious_ip(A, v2, scope="subnet")
    before = _rules(f, snsg)
    assert before and _of(v1)["placed_by"] == "manual" and "placed_by" not in _of(v2)
    late = datetime.fromisoformat(_of(v2)["blocked_at"]) + 2 * WEEK
    for _ in range(2):
        [r] = internet_blocks.expiry_pass(c, late)
        assert (r["vm"], r["outcome"]) == ("v2", "kept") and "on v1, placed by hand" in r["detail"]
    assert _rules(f, snsg) == before and _of(v1) and _of(v2)
    [notice] = _notices(internet_lift.HELD_KIND)
    assert notice["resource_id"] == v2 and "kept" in notice["text"] and A in notice["text"]
    assert [t["outcome"] for t in _trace()] == ["kept"]                       # once until it changes


def test_a_pair_shared_with_a_block_not_yet_due_stays_until_both_are(cfg_file, monkeypatch):
    f, c, snsg, v1, v2 = _subnet(monkeypatch)
    c.block_suspicious_ip(A, v1, scope="subnet")
    c.block_suspicious_ip(A, v2, scope="subnet")
    before = _rules(f, snsg)
    t0 = datetime.fromisoformat(_of(v1)["blocked_at"])
    _at(v2, t0 + timedelta(days=5))
    [r] = internet_blocks.expiry_pass(c, t0 + WEEK + timedelta(hours=1))
    assert (r["vm"], r["outcome"]) == ("v1", "kept") and "on v2, not yet due" in r["detail"]
    assert _rules(f, snsg) == before and _of(v1)
    rows = internet_blocks.expiry_pass(c, t0 + 2 * WEEK)
    assert sorted(r["outcome"] for r in rows) == ["lifted", "lifted"] and not _rules(f, snsg) & before


def _same_stripe(ip: str) -> str:
    """Another documentation address (RFC 5737) whose lock's stripe is `ip`'s."""
    return next(o for net in ("192.0.2", "198.51.100", "203.0.113") for i in range(1, 255)
                if (o := f"{net}.{i}") != ip and internet_seen._stripe(o) == internet_seen._stripe(ip))


def test_a_note_of_another_address_never_waits_for_a_lift(azure):
    """M9859 (review r1, 2): the RulePoller notes a detection of another address of the same stripe while a
    lift holds it — noted at once, never held for the lift (its Azure calls, up to minutes); a note of the
    lifted address itself still waits (M9830)."""
    f, c, nsg = azure
    other = _same_stripe(A)
    c.block_suspicious_ip(A, WEB)
    late = _blocked_at(A) + WEEK + timedelta(hours=1)
    [entry] = internet_blocks.recorded()
    real, seen = c.unblock_ip, {}

    def unblock(ip, rid):
        t = threading.Thread(target=internet_seen.note, args=(_detection(other, late),), kwargs={"now": late})
        t.start()
        t.join(timeout=5)
        seen["waited"] = t.is_alive()
        return real(ip, rid)

    c.unblock_ip = unblock
    assert internet_lift.lift(c, entry, "due", "expiry", late)["outcome"] == "lifted"
    assert seen["waited"] is False and internet_seen.table(late)["seen"].get(other) == late.isoformat()


def test_a_mark_left_by_a_lift_cut_short_holds_no_note():
    """A lift killed while it held its stripe leaves its mark: the stripe free, the note clears it — never
    waits its 120 s."""
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    mark = internet_seen._lifting_file(internet_seen._stripe(A))
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text(A)
    assert internet_seen.note(_detection(A, now), now=now) == [A] and not mark.exists()


def test_the_cap_s_unit_stops_at_its_first_member_not_lifted(cfg_file, monkeypatch):
    """M9860 (review r1, 5): a perimeter's pair, its two holders lifted together for the cap — the first held
    (its VM unreadable), the second kept, said: never the pair taken off by the one after."""
    f, c, snsg, v1, v2 = _subnet(monkeypatch)
    c.block_suspicious_ip(A, v1, scope="subnet")
    c.block_suspicious_ip(A, v2, scope="subnet")
    before = _rules(f, snsg)
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 0)
    real = c.lift_unreadable
    c.lift_unreadable = lambda ip, rid: "VM v1 unreadable (refused)" if rid == v1 else real(ip, rid)
    plan = [(_of(v1) | {"vm_name": "v1"}, "cap", "cap", "rg-net/nsg-subnet"),
            (_of(v2) | {"vm_name": "v2"}, "cap", "cap", "rg-net/nsg-subnet")]
    rows = internet_lift.lift_all(c, plan, datetime.now(timezone.utc))
    assert [(r["vm"], r["outcome"]) for r in rows] == [("v1", "held"), ("v2", "kept")]
    assert "of its unit not lifted" in rows[1]["detail"] and _rules(f, snsg) == before
    assert {t["outcome"] for t in _trace()} == {"held", "kept"}


def test_a_subnet_nsg_that_can_t_be_read_keeps_the_rules(azure):
    """Review r1, 6: the NSG of a NIC's subnet unread — held, every rule kept."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    before = _rules(f, nsg)

    def refused(nic):
        raise _forbidden("subnet")

    c._subnet_nsg_of = refused
    assert "the NSG of web-nic's subnet unreadable" in c.lift_unreadable(A, WEB)
    [r] = internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK)
    assert r["outcome"] == "held" and _rules(f, nsg) == before and _entry(A)


def test_an_original_nsg_unknown_keeps_the_rules(azure):
    from glorfindel.providers.azure.quarantine import OriginalUnknown
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    before = _rules(f, nsg)

    def unknown(t0, rg):
        raise OriginalUnknown("neither the state nor the tag says it")

    c._original_away = unknown
    assert "the original NSG of web-nic unknown" in c.lift_unreadable(A, WEB)
    [r] = internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK)
    assert r["outcome"] == "held" and _rules(f, nsg) == before and _entry(A)


def test_a_vm_gone_reads_as_gone_its_entry_s_nsg_still_read(azure):
    """A VM in 404 reads as gone (the unblock's sweep of the subscription follows, read at the deletion); the
    NSG its entry names is still read before: unreadable, held."""
    from .fake_azure import not_found
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)

    def gone(rg, name, *a, **k):
        raise not_found(name)

    def refused(rg, name, *a, **k):
        raise _forbidden(name)

    f.compute.virtual_machines.get = gone
    assert c.lift_unreadable(A, WEB) == ""
    c._network.security_rules.list = refused
    assert c.lift_unreadable(A, WEB) == "NSG rg-app/nsg-web unreadable"


def test_an_adapter_without_the_read_holds_every_lift_by_expiry(azure):
    """M9861 (review r1, 6): an adapter that does not provide `lift_unreadable` — the contract's default
    says why, never "readable": the lift held, nothing deleted."""
    from glorfindel.providers.declared import Verifications
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    [entry] = internet_blocks.recorded()
    calls = []

    class Bare(Verifications):
        def unblock_ip(self, ip, rid):
            calls.append(ip)
            return {"status": "unblocked"}

    r = internet_lift.lift(Bare(), entry, "due", "expiry", _blocked_at(A) + 2 * WEEK)
    assert r["outcome"] == "held" and "Bare: lift_unreadable not provided" in r["detail"] and calls == []


# ── 12. After the review r2: a holder that can't be read, a note naming two addresses ────────────

@pytest.mark.parametrize("how", ["unreadable", "set aside"])
def test_a_holder_whose_file_can_t_be_read_holds_the_lift(cfg_file, monkeypatch, how):
    """M9881 (review r2, 1): v1's perimeter placed by hand, v2's by the watch, one pair on the subnet's NSG;
    v1's file unreadable, or set aside (SEC4b) — v1 absent from the blocks read, who holds the pair unknown:
    v2's expiry held, the pair whole, said once in v2's thread (SEC3 N-06: never decided on an absence)."""
    from glorfindel import gestures
    from glorfindel.response import state
    f, c, snsg, v1, v2 = _subnet(monkeypatch)
    gestures.contain(c, "block_suspicious_ip", v1, ip=A, scope="subnet", record=None, drain_followed=False)
    c.block_suspicious_ip(A, v2, scope="subnet")
    before = _rules(f, snsg)
    late = datetime.fromisoformat(_of(v2)["blocked_at"]) + 2 * WEEK
    v1file = state._state_file(state._BLOCK_STATE_DIR, v1)
    if how == "unreadable":
        v1file.write_text("[{not json")
    else:
        (state._BLOCK_STATE_DIR / state.ASIDE_DIR).mkdir(parents=True, exist_ok=True)
        v1file.rename(state._BLOCK_STATE_DIR / state.ASIDE_DIR / v1file.name)
    assert not _of(v1) and any(u.startswith("blocks/") for u in state.unreadable_states())
    for _ in range(2):
        [r] = internet_blocks.expiry_pass(c, late)
        assert (r["vm"], r["outcome"]) == ("v2", "held")
        assert r["detail"] == "a block file can't be read: the holders of its pairs unknown"
    assert _rules(f, snsg) == before and _of(v2)
    [notice] = _notices(internet_lift.HELD_KIND)
    assert notice["resource_id"] == v2 and "the holders of its pairs unknown" in notice["text"]
    assert [t["outcome"] for t in _trace()] == ["held"]                       # once until it changes


def test_a_note_naming_two_addresses_writes_at_once_the_one_not_being_lifted(azure):
    """M9882 (review r2, 2): A's lift holds its stripe, a detection naming A and B waits for it — B written at
    once all the same: B's lift, due before, judged again meanwhile, renewed; A noted once its lift is over."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    assert internet_seen._stripe(A) != internet_seen._stripe(B)
    late = max(_blocked_at(A), _blocked_at(B)) + WEEK + timedelta(hours=1)
    internet_seen.table(late - 2 * WEEK)                                     # the floor, before both
    entry_b = next(e for e in internet_blocks.recorded() if e["ip"] == B)
    before = {n for n in _rules(f, nsg) if B.replace(".", "-") in n}
    sig = {"signal_id": "s", "event": "detection", "resource_id": WEB,
           "raw_signal": {"first_result_row": {"SourceIP": B, "TimeGenerated": late.isoformat()}},
           "context": {"suspicious_ip": A}}
    out: dict = {}
    with internet_seen.address_lock(A, timeout=5):
        t = threading.Thread(target=lambda: out.setdefault("noted", internet_seen.note(sig, now=late)))
        t.start()
        stop = time.monotonic() + 3
        while B not in internet_seen.table(late)["seen"] and time.monotonic() < stop:
            time.sleep(0.02)
        r = internet_lift.lift(c, entry_b, "due", "expiry", late)
        assert t.is_alive() and A not in internet_seen.table(late)["seen"]     # A still waits for its lift
    t.join(5)
    assert (r["outcome"], r["detail"]) == ("renewed", "a detection of the address since")
    assert before and before <= _rules(f, nsg) and _entry(B)
    assert out["noted"] == sorted([A, B]) and internet_seen.table(late)["seen"].get(A) == late.isoformat()
