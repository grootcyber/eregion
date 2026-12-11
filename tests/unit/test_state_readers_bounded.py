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
