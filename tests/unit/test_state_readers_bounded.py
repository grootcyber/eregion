"""SEC-M (#1990, audit of 04/12, V-18): the state files another service may write — the cards' store, the
notices, the heartbeat, Orodruin's journal and registry, a request, the seen counters, the model's journals, the
console's own files, an old index — read as runs/ is read (eregion_core/channel_reader.py): a regular file only,
never through a link, never waiting on a pipe, at most the ceiling its reader names (docs/fichiers-cles.md,
« Les lecteurs bornés »). A file refused is said — in the log, or « unreadable » where it is shown —, never a crash,
never a stall. And the console's `/api/state` reads them off its event loop: a slow file never stalls the page.

Every read here returns within seconds: a read that blocks on a pipe fails the test, never hangs the suite
(``_quick``). Each FIFO is made in tmp_path. No Azure, no model.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone

import pytest

from eregion_core import channel_reader

QUICK_S = 3
VM = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-a"


def _quick(fn, *fifos):
    """``fn()`` within QUICK_S seconds — else the reader left blocked on a pipe is let go (a writer opens it,
    then closes it: end of file) and the test fails."""
    box: dict = {}

    def run():
        try:
            box["out"] = fn()
        except BaseException as e:      # noqa: BLE001 — given back to the test
            box["exc"] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(QUICK_S)
    if t.is_alive():
        for f in fifos:
            with contextlib.suppress(OSError):
                os.close(os.open(f, os.O_WRONLY | os.O_NONBLOCK))
        t.join(QUICK_S)
        pytest.fail(f"the read did not return within {QUICK_S} s: it blocked on a pipe")
    if "exc" in box:
        raise box["exc"]
    return box.get("out")


def _card(signal_id="s-1"):
    from glorfindel import escalations as esc
    return esc.record(signal_id=signal_id, resource_id=VM, action="snapshot", escalation_type="low_confidence",
                      reason="a decision")


# ── 1. The cards' store ───────────────────────────────────────────────────────────────────────────────────────────

def test_a_pipe_in_place_of_the_cards_never_blocks_a_reader_and_is_said(caplog):
    """M5332: every reader of the store — the watch, the console, the bot — would wait on it for good."""
    from glorfindel import escalations as esc
    os.mkfifo(esc._STORE)
    caplog.set_level(logging.WARNING, logger=esc.log.name)
    assert _quick(esc.pending, esc._STORE) == []
    assert _quick(esc.all_escalations, esc._STORE) == []
    assert "named pipe" in esc.unreadable() and "no card read" in esc.unreadable()
    assert [r.getMessage() for r in caplog.records].count(f"{esc.unreadable()} (SEC-M)") == 1     # said once


def test_a_pipe_holds_no_card_the_next_card_replaces_it():
    """A pipe, a link held no card: the next write replaces the entry (never written through), then it reads."""
    from glorfindel import escalations as esc
    os.mkfifo(esc._STORE)
    card = _quick(_card, esc._STORE)
    assert channel_reader.is_regular(esc._STORE)
    assert [e["id"] for e in esc.pending()] == [card]
    assert esc.unreadable() == ""


def test_the_cards_through_a_link_are_never_read_nor_written_through(tmp_path):
    from glorfindel import escalations as esc
    elsewhere = tmp_path / "elsewhere.jsonl"
    elsewhere.write_text(json.dumps({"id": "abcdef012345", "status": "pending", "resource_id": VM}) + "\n")
    before = elsewhere.read_bytes()
    os.symlink(elsewhere, esc._STORE)
    assert esc.pending() == [] and esc.all_escalations() == []
    assert channel_reader.SYMLINK_REFUSAL in esc.unreadable()
    _card()
    assert channel_reader.is_regular(esc._STORE) and elsewhere.read_bytes() == before


def test_a_store_past_its_ceiling_reads_no_card_and_is_never_rewritten(monkeypatch):
    """M5333: a regular file too large is read by no one, and never rewritten from a read that did not see it
    whole: the writer refuses (StoreUnreadable), the file left as it is, for a human."""
    from glorfindel import escalations as esc
    first = _card("s-1")
    monkeypatch.setattr(channel_reader, "CARDS_BYTES", esc._STORE.stat().st_size - 1)
    before = esc._STORE.read_bytes()
    assert esc.pending() == []
    assert "more than" in esc.unreadable() and "never rewritten" in esc.unreadable()
    for write in (lambda: _card("s-2"), lambda: esc.resolve(first, note="ack")):
        with pytest.raises(esc.StoreUnreadable):
            write()
    assert esc._STORE.read_bytes() == before


def test_a_store_refused_proves_nothing_to_the_orphan_sweep_nor_the_dossier():
    """The readers that decide on an absence (the orphan sweep, the dossier's past cards) read it « not whole »."""
    from glorfindel import escalations as esc
    from glorfindel import orphans
    os.mkfifo(esc._STORE)
    assert _quick(orphans._store_cards, esc._STORE) == (set(), False)


def test_unreadable_forgets_a_store_gone():
    from glorfindel import escalations as esc
    os.mkfifo(esc._STORE)
    esc.pending()
    assert esc.unreadable()
    esc._STORE.unlink()
    assert esc.unreadable() == ""


# ── 1b. The guards that fail closed (SEC-M r2) ─────────────────────────────────────────────────────────────────────

def test_a_store_refused_reads_the_lift_s_door_unreadable_never_one_click():
    """M5383: a store refused read « no card » — the card ``lift_door_open`` gone, the door « not read », the lift
    one click. Strict: the door unreadable, for the server's state and the console's poll alike."""
    from glorfindel import escalations as esc
    from glorfindel import lift_door
    os.mkfifo(esc._STORE)
    s = _quick(lambda: lift_door.state(VM), esc._STORE)
    assert s["door"] == lift_door.UNREADABLE and "named pipe" in s["why"][0]
    assert lift_door.unconfirmed(s["door"], None)
    with pytest.raises(esc.StoreUnreadable):
        _quick(lift_door.read_once, esc._STORE)
    assert esc.pending() == []              # a reader that is no guard still reads none, said by `unreadable`


def test_a_store_refused_is_a_witness_the_breaker_never_starts_afresh():
    """M5384: the breaker's file gone and the store refused — the card it held may be there: held (Unreadable),
    never a breaker started afresh."""
    from glorfindel import action_breaker
    from glorfindel import escalations as esc
    assert not action_breaker.state_path().exists() and not action_breaker.mark_path().exists()
    assert action_breaker.load()["version"] == action_breaker.VERSION            # no store: a fresh breaker
    os.mkfifo(esc._STORE)
    with pytest.raises(action_breaker.Unreadable, match="card store is unreadable"):
        _quick(action_breaker.load, esc._STORE)


def test_card_of_says_why_a_store_refused_has_no_card():
    """A store refused names no card: the reason said, never « no card »."""
    from glorfindel import escalations as esc
    os.mkfifo(esc._STORE)
    with pytest.raises(ValueError, match="no card read: .*named pipe"):
        _quick(lambda: esc.card_of("abcdef01"), esc._STORE)


def test_a_store_refused_never_records_a_posture_gap_acknowledged(monkeypatch):
    """M6348: a posture gap whose card waits, the store refused — read « no card », the gap was recorded
    ``acknowledged`` and never raised again while it lasts, even once the store repaired. Strict: nothing written,
    asked again at the next pass; the store read again, the card still waits: nothing either."""
    from unittest.mock import MagicMock
    from glorfindel import escalations as esc
    from glorfindel.config import GlorfindelConfig
    from glorfindel.posture import PostureChecker, PostureGap
    cid = _card()
    checker = PostureChecker(GlorfindelConfig(), MagicMock(), dry_run=False)
    gap = PostureGap(resource_id=VM, vm_name="vm-a", check="backup_linked", severity="critical", message="m")
    checker._state = {gap.key: {"escalation_id": cid, "status": "pending"}}
    saved: list = []
    monkeypatch.setattr(checker, "_save_state", lambda: saved.append(1))
    os.replace(esc._STORE, esc._STORE.with_name("held.jsonl"))
    os.mkfifo(esc._STORE)
    _quick(lambda: checker._maybe_escalate(gap), esc._STORE)
    assert checker._state[gap.key]["status"] == "pending" and saved == []
    os.unlink(esc._STORE)
    os.replace(esc._STORE.with_name("held.jsonl"), esc._STORE)
    checker._maybe_escalate(gap)
    assert checker._state[gap.key]["status"] == "pending" and saved == []


def test_a_store_refused_refuses_a_human_s_containment(monkeypatch):
    """SEC-M r3: the CLI's containment (``direct_refusal``) cannot rule out a card only anchored on the VM (AL1)
    when the store is refused: refused, said why — never « no card anchored »."""
    from glorfindel import approval, gestures
    from glorfindel import escalations as esc
    monkeypatch.setattr(approval, "in_perimeter", lambda rid: True)
    assert gestures.direct_refusal(VM) == ""
    os.mkfifo(esc._STORE)
    why = _quick(lambda: gestures.direct_refusal(VM), esc._STORE)
    assert "cards cannot be read" in why and "named pipe" in why and "No changes made" in why
    # SEC-M r4: its repair named — a pipe or a link removed, the store at its ceiling by its section.
    assert "a pipe or a link in its place holds no card, remove it" in why and "“Le magasin au plafond (64 Mio)”" in why


def test_a_store_refused_at_the_register_s_first_start_adopts_nothing(capsys):
    """M6333: the register of the watch's cards absent and the store refused — an empty register written would make
    every card of the store another hand's once it reads again. Nothing adopted, nothing written, said; the next
    start adopts the store's cards."""
    from glorfindel import escalations as esc
    from glorfindel import own_cards
    own_cards._file().parent.mkdir(parents=True, exist_ok=True)
    elsewhere = esc._STORE.with_name("held.jsonl")
    cid = _card()
    os.replace(esc._STORE, elsewhere)
    os.mkfifo(esc._STORE)
    _quick(lambda: own_cards.start(esc._store_ids), esc._STORE)
    assert not own_cards._file().exists() and "cards not adopted" in capsys.readouterr().err
    os.unlink(esc._STORE)
    os.replace(elsewhere, esc._STORE)          # the store reads again
    own_cards.start(esc._store_ids)
    assert own_cards.owns(cid) and own_cards._file().exists()
    own_cards.stop()


def test_the_register_waits_for_the_store_then_adopts_it_before_its_next_card():
    """SEC-M r3 (D): the store refused at the register's first start — a card the watch writes meanwhile is kept, the
    register never written while the store is refused; once it reads, the next card adopts the store's cards first,
    then writes the register: no card of the store lost to « another hand's »."""
    from glorfindel import escalations as esc
    from glorfindel import own_cards
    own_cards._file().parent.mkdir(parents=True, exist_ok=True)
    held = esc._STORE.with_name("held.jsonl")
    old = _card()
    os.replace(esc._STORE, held)
    os.mkfifo(esc._STORE)
    try:
        _quick(lambda: own_cards.start(esc._store_ids), esc._STORE)
        _quick(lambda: own_cards.add("card-while-refused"), esc._STORE)
        assert not own_cards._file().exists() and own_cards.owns("card-while-refused")
        os.unlink(esc._STORE)
        os.replace(held, esc._STORE)          # the store reads again
        own_cards.add("card-after")
        assert json.loads(own_cards._file().read_text()) == [old, "card-while-refused", "card-after"]
        own_cards.add("card-next")             # adopted once: the register only grows by its own cards
        assert json.loads(own_cards._file().read_text())[-1] == "card-next" and own_cards.owns(old)
    finally:
        own_cards.stop()


def test_the_past_cards_of_a_dossier_read_unreadable_on_a_store_refused():
    """The dossier's past cards (F3c) on a store refused: « illisible », never « vide »."""
    from glorfindel import dossier, dossier_local
    from glorfindel import escalations as esc
    os.mkfifo(esc._STORE)
    state = {"signal": {"resource_id": VM, "ttp": "T1486", "context": {"rule_name": "ransomware-disk-write"}}}
    f = _quick(lambda: dossier_local._past_cards(state, "2026-11-10T02:35:56+00:00", "2026-11-10T02:40:00+00:00"),
               esc._STORE)
    assert f["etat"] == dossier.ILLISIBLE and "named pipe" in f["pourquoi"]


def test_the_dossiers_cache_holds_under_threads(tmp_path, monkeypatch):
    """M6334: the console reads off its loop, in several threads. One thread finds a dossier in the cache; another
    evicts it before the first moves it to the end — unlocked, a KeyError (a 500). The window is held open on
    purpose (never left to the scheduler): locked, the other thread waits for the first."""
    from eregion_console import dossier_view
    files = []
    for i in range(2):
        f = tmp_path / f"d{i}.json"
        f.write_text(json.dumps({"resource_id": VM, "faits": []}))
        files.append(f)
    in_window, evicted = threading.Event(), threading.Event()

    class HeldOpen(type(dossier_view._CACHE)):
        armed = False

        def get(self, name, default=None):
            hit = super().get(name, default)
            if HeldOpen.armed and name == str(files[0]):
                HeldOpen.armed = False
                in_window.set()             # found: the other thread may now evict it
                evicted.wait(1)             # locked, it cannot before this read is done
            return hit
    monkeypatch.setattr(dossier_view, "_CACHE", HeldOpen())
    monkeypatch.setattr(dossier_view, "CACHE_MAX", 1)
    assert dossier_view._doc(files[0])[1] is not None          # in the cache
    errors: list = []

    def evict():
        in_window.wait(5)
        dossier_view._doc(files[1])                            # the cache holds one: the first evicted
        evicted.set()

    def reread():
        try:
            dossier_view._doc(files[0])
        except Exception as exc:          # noqa: BLE001 — given back to the test
            errors.append(exc)
    HeldOpen.armed = True
    threads = [threading.Thread(target=evict), threading.Thread(target=reread)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert in_window.is_set() and errors == [] and len(dossier_view._CACHE) <= 1


# ── 2. The notices ────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_pipe_in_place_of_the_notices_never_blocks_and_is_said(caplog):
    """M5337: the notices' store read bounded, never on a pipe."""
    from glorfindel import vm_notices
    vm_notices._STORE.parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(vm_notices._STORE)
    caplog.set_level(logging.WARNING, logger=vm_notices.log.name)
    assert _quick(vm_notices._read, vm_notices._STORE) == []
    assert "named pipe" in caplog.text


def test_notices_past_their_ceiling_are_refused(monkeypatch):
    from glorfindel import vm_notices
    vm_notices._STORE.parent.mkdir(parents=True, exist_ok=True)
    vm_notices._STORE.write_text(json.dumps({"key": "k", "kind": "x"}) + "\n")
    assert [n["key"] for n in vm_notices._read()] == ["k"]
    monkeypatch.setattr(vm_notices, "NOTICES_BYTES", 4)
    assert vm_notices._read() == []


# ── 3. The console ────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture()
def client(tmp_path, monkeypatch):
    from .console_client import console
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runs").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return console()


def _off_loop(calls: list, real):
    def read(*a, **kw):
        try:
            asyncio.get_running_loop()
            calls.append("on the loop")
        except RuntimeError:
            calls.append("off the loop")
        return real(*a, **kw)
    return read


def test_the_state_is_read_off_the_console_s_loop(client, monkeypatch):
    """M5334: /api/state reads a dozen files — each one slow, or a pipe, would stall every route of the console."""
    from glorfindel import escalations as esc
    calls: list = []
    monkeypatch.setattr(esc, "pending", _off_loop(calls, esc.pending))
    assert client.get("/api/state").status_code == 200
    assert calls and set(calls) == {"off the loop"}


def test_the_state_says_a_store_refused_never_no_card(client):
    from glorfindel import escalations as esc
    os.mkfifo(esc._STORE)
    state = _quick(lambda: client.get("/api/state").json(), esc._STORE)
    assert state["escalations"] == [] and "named pipe" in state["escalations_unreadable"]
    _card()
    assert client.get("/api/state").json()["escalations_unreadable"] == ""


def test_the_heartbeat_is_read_off_the_loop_and_bounded(client, monkeypatch):
    """M5335: a pipe in place of the heartbeat — the header reads it every 15 s — says « unknown », and why."""
    from eregion_console import api
    from pathlib import Path
    calls: list = []
    monkeypatch.setattr(api, "_heartbeat", _off_loop(calls, api._heartbeat))
    hb = Path.home() / ".glorfindel" / "watch_heartbeat"
    hb.parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(hb)
    w = _quick(lambda: client.get("/api/watch/status").json(), hb)
    assert w["status"] == "unknown" and "named pipe" in w["why"]
    assert calls == ["off the loop"]


VM_NAME = VM.rsplit("/", 1)[-1]


def test_the_action_routes_resolve_their_vm_off_the_loop(client, monkeypatch):
    """M5385: resolving a VM's name reads the isolations, the blocks, the cards and the discovery — on the loop, a
    pipe in one of them held every route of the console at the first click."""
    from eregion_console import api
    calls: list = []
    monkeypatch.setattr(api, "_find_resource_id", _off_loop(calls, lambda vm: None))
    for route in ("release", "hold_lift", "clear_lift_hold", "revert", "snapshot"):
        assert "error" in client.post(f"/api/action/{route}/{VM_NAME}", json={}).json()
    assert "error" in client.post(f"/api/action/unblock/{VM_NAME}?ip=203.0.113.7", json={}).json()
    assert "error" in client.get(f"/api/lift/{VM_NAME}").json()
    assert calls and set(calls) == {"off the loop"}


def test_a_restore_s_card_and_a_vm_s_job_are_read_off_the_loop(client, monkeypatch):
    """M6331, M6332: the restore's card checked (the cards' store) and a VM's job read off the loop."""
    from eregion_console import api
    from glorfindel import jobs
    calls: list = []
    monkeypatch.setattr(api, "_restore_refusal", _off_loop(calls, lambda esc_id, vm: ("refused", "")))
    assert client.get(f"/api/restore/plan/{VM_NAME}?escalation=abcdef01").json() == {"error": "refused"}
    assert client.post(f"/api/action/restore/{VM_NAME}", json={"escalation": "abcdef01"}).json() == \
        {"error": "refused"}
    monkeypatch.setattr(jobs, "get_job", _off_loop(calls, lambda vm: None))
    assert client.get(f"/api/jobs/{VM_NAME}").json() == {}
    assert calls == ["off the loop"] * 3


def test_an_approval_s_refusal_is_read_off_the_loop(client, monkeypatch):
    """M6319: the one-click approval checks its card (its restore's record, a lift's door: the isolations, the
    reprises, the cards' store) — on the loop, a pipe in one of them froze the console at the click."""
    from eregion_console import api
    cid = _card()
    calls: list = []
    monkeypatch.setattr(api, "_approval_refusal", _off_loop(calls, lambda esc, vm: "refused"))
    assert client.post(f"/api/action/approve/{cid}", json={}).json() == {"error": "refused"}
    assert calls == ["off the loop"]


def test_a_restore_s_bounds_and_its_end_are_read_off_the_loop(client, monkeypatch):
    """SEC-M r3: the executor's bounds beside the field (the isolation, the cards), and what a restore leaves behind
    it (its failure noted, its tracking ended) read and written off the loop."""
    from eregion_console import api
    from glorfindel import restore_plan, restore_window
    calls: list = []
    monkeypatch.setenv("EREGION_RESTORE_QUEUE", "1")
    monkeypatch.setattr(api, "_restore_refusal", lambda esc_id, vm: (None, VM))
    monkeypatch.setattr(restore_plan, "proposed_moment", lambda rid, esc: {"before": ""})
    monkeypatch.setattr(restore_window, "said", _off_loop(calls, lambda esc: {"said": "bounds"}))
    assert client.get(f"/api/restore/plan/{VM_NAME}?escalation=abcdef01").json()["bounds"] == {"said": "bounds"}
    monkeypatch.setattr(api.subprocess, "run", lambda *a, **k: type("P", (), {"returncode": 1, "stdout": "no",
                                                                               "stderr": ""})())
    monkeypatch.setattr(api, "_note_restore_failure", _off_loop(calls, lambda *a: None))
    monkeypatch.setattr(api, "_restore_done", _off_loop(calls, lambda *a: None))
    asyncio.run(api._bg_restore(VM, VM_NAME, "2026-11-10T02:35:56+00:00", "abcdef01"))
    assert calls == ["off the loop"] * 3


def test_a_store_refused_purges_no_restore_failure(client):
    """M6349: the restore failures kept for the pending cards — the store refused, read « no card », purged them
    all. Strict: kept, the new one beside them; the store read again, only the pending cards' stay."""
    from eregion_console import api
    from glorfindel import escalations as esc
    api._RESTORE_FAILURES.parent.mkdir(parents=True, exist_ok=True)
    api._RESTORE_FAILURES.write_text(json.dumps({"aaaaaaaa": {"vm_name": "vm-a", "error": "e", "at": "1"}}))
    os.mkfifo(esc._STORE)
    _quick(lambda: api._note_restore_failure("bbbbbbbb", "vm-a", "boom"), esc._STORE)
    assert set(api._restore_failures()) == {"aaaaaaaa", "bbbbbbbb"}
    os.unlink(esc._STORE)
    cid = _card()
    api._note_restore_failure(cid, "vm-a", "boom")
    assert set(api._restore_failures()) == {cid}


def test_the_console_s_restore_files_are_read_bounded(client):
    from eregion_console import api
    api._RESTORE_FAILURES.parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(api._RESTORE_FAILURES)
    assert _quick(api._restore_failures, api._RESTORE_FAILURES) == {}
    os.mkfifo(api._RESTORE_TRACKING)
    assert _quick(api._active_restores, api._RESTORE_TRACKING) == []


def test_the_model_s_budget_through_a_pipe_reads_unknown(client):
    from eregion_console import config_state
    from glorfindel import model_budget as mb
    path = mb._default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(path)
    said = _quick(config_state.model_budget, path)
    assert said["state"] == "unknown" and "unreadable" in said["why"]


def test_the_node_says_the_cards_unreadable_even_without_a_card():
    from pathlib import Path

    from tests.unit import js_engine
    js = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text("utf-8")
    fns = js_engine.take(js, "_isWatchCard", "_watchCards", "_watchNameList", "_watchNames", "_storeRefused",
                         "_watchBand")
    out = json.loads(js_engine.run(fns + r"""
let _state = { escalations: [], escalations_unreadable: 'escalations.jsonl: named pipe — no card read' };
const escTitle = e => e.t, _on = () => '', _attr = x => String(x).replace(/</g, '&lt;');
const Console = { hms: () => '10:00:00' };
const said = _watchBand();
_state.escalations_unreadable = '';
emit(JSON.stringify({ said, none: _watchBand() }));
"""))
    assert 'id="cards-unreadable"' in out["said"] and "named pipe" in out["said"]
    assert out["none"] == ""


# ── 4. Orodruin: its journal, its registry, a request, the seen counters ─────────────────────────────────────────

def test_a_journal_orodruin_cannot_read_leaves_no_call(tmp_path):
    """M5336: the journal counts the calls made against the cap — read through a link, or refused and counted
    none, the cap no longer holds. Refused: no call left, the wires skipped, said."""
    from eregion_core import exercise_runner as er
    from eregion_core import orodruin
    said: list = []
    r = er.Runner(check=lambda: None, watch=lambda: "", runs_dir=tmp_path / "runs", say=said.append)
    elsewhere = tmp_path / "elsewhere.jsonl"
    elsewhere.write_text("")
    os.symlink(elsewhere, orodruin.audit_path())
    since = datetime.now(timezone.utc) - timedelta(minutes=1)
    assert r._calls_used("req-1", since) == er.UNREAD_CALLS
    assert "Orodruin's journal cannot be read" in str(said[-1])
    os.unlink(orodruin.audit_path())
    os.mkfifo(orodruin.audit_path())
    assert _quick(lambda: r._calls_used("req-1", since), orodruin.audit_path()) == er.UNREAD_CALLS
    os.unlink(orodruin.audit_path())
    assert r._calls_used("req-1", since) == 0


def test_a_registry_orodruin_cannot_read_plays_nothing(tmp_path):
    from eregion_core import exercise_request as xr
    from eregion_core import exercise_runner as er
    r = er.Runner(check=lambda: None, watch=lambda: "", runs_dir=tmp_path / "runs", say=lambda *_: None)
    target = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor/providers/"
              "Microsoft.Compute/virtualMachines/vm-celebrimbor-gondolin")
    req = xr.new([("T1110.001", target)], now=datetime.now(timezone.utc))
    r._registry().parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(r._registry())
    code, why = _quick(lambda: r._spent(req), r._registry())
    assert code == "replayed" and "cannot be read" in why and "named pipe" in why


def test_a_request_through_a_pipe_is_refused_at_once(tmp_path):
    from eregion_core import exercise_request as xr
    fifo = tmp_path / "request.json"
    os.mkfifo(fifo)
    with pytest.raises(xr.RequestRefused, match="unreadable"):
        _quick(lambda: xr._load_json(fifo, "the request"), fifo)


def test_the_seen_counters_through_a_pipe_never_block_the_gate(tmp_path, monkeypatch):
    from eregion_core import watch_key
    seen = tmp_path / "seen.json"
    os.mkfifo(seen)
    monkeypatch.setattr(watch_key, "SEEN_FILE", seen)
    assert _quick(lambda: watch_key.remember({"key": "k", "seq": 1, "sig": "s"}), seen) == ""
    assert channel_reader.is_regular(seen)          # replaced by what was read: the counter kept


def test_the_model_s_journal_is_never_read_through_a_link(tmp_path):
    from eregion_core import model_spend
    elsewhere = tmp_path / "elsewhere.jsonl"
    elsewhere.write_text('{"cost": 1}\n')
    os.symlink(elsewhere, tmp_path / "journal.jsonl")
    assert model_spend.Tail(tmp_path / "journal.jsonl").read() == ([], True)
    os.mkfifo(tmp_path / "pipe.jsonl")
    assert _quick(model_spend.Tail(tmp_path / "pipe.jsonl").read, tmp_path / "pipe.jsonl") == ([], True)


# ── 5. The analysis ───────────────────────────────────────────────────────────────────────────────────────────────

def test_the_analysis_reads_the_cards_and_its_triage_bounded(tmp_path):
    from analysis import containment, triage
    fifo = tmp_path / "escalations.jsonl"
    os.mkfifo(fifo)
    assert _quick(lambda: containment.read_cards(fifo), fifo) == []
    out = triage._out(tmp_path)
    out.mkdir(parents=True, exist_ok=True)
    os.mkfifo(out / triage.JSON_NAME)
    with pytest.raises(triage.Unreadable):
        _quick(lambda: triage.load(tmp_path), out / triage.JSON_NAME)


def test_an_old_index_holding_a_pipe_is_refused_never_copied(tmp_path):
    from analysis import index_import
    source = tmp_path / "old"
    source.mkdir()
    (source / "chroma.sqlite3").write_bytes(b"x")
    os.mkfifo(source / "pipe")
    with pytest.raises(index_import.Refused, match="nothing imported"):
        _quick(lambda: index_import._copy(source, tmp_path / "copy"), source / "pipe")
