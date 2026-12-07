"""PST1 (#1798, docs/design/file-actions-signee.md §9): read-only (GLORFINDEL_READ_ONLY), the posture of the action
queue says what still passes — the gestures of the local state: verdicts, acknowledgements, Skip (``state_ok``) —
and what does not, the actions (``ok`` false, as before); and it checks the service's key all the same: a key not
pinned, another key, or none drawn, is said with its gesture (``make queue-keys``), never hidden behind read-only.
Nothing widens: the actions stay refused at the watch and greyed on the page (``_writesBlocked``). The console's
start and its page say what the posture says.

FS1b's world (test_action_queue_watch.py): the in-memory Azure, runs/ in tmp, keys from fixed seeds or drawn in a
throwaway HOME — no Azure, no network, no model. Mutants M1972–M1975 (scripts/mutants/PST1.py).
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import eregion_core.action_queue as aq
import eregion_core.watch_key as watch_key

from . import js_engine
from .test_action_queue_async import _status
from .test_action_queue_watch import BOT, CONSOLE, STRANGER, _ask, _card, _console, _untouched, make_world

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def world(tmp_path, monkeypatch):
    return make_world(tmp_path, monkeypatch)


def _posture(world, own=CONSOLE.fingerprint, **kw):
    return aq.posture("console", root=world["root"], fingerprint=own, **kw)


def _read_only(world, pins):
    world["q"].read_only = True
    world["q"].pins = pins
    _status(world)


# ── The posture ──────────────────────────────────────────────────────────────────────

def test_read_only_with_the_key_pinned_says_what_still_passes_and_takes_no_action(world):
    _read_only(world, {"console": CONSOLE.public, "bot": BOT.public})
    held = _posture(world)
    assert held["ok"] is False, "read-only: an action passes"
    assert held["state_ok"] is True and held["read_only"] is True, held
    assert held["why"] == aq.READ_ONLY_PASSES
    assert "actions are not taken" in held["why"] and "verdicts, acknowledgements and Skip still pass" in held["why"]
    assert held["status"]["posture"] != "write"


def test_read_only_without_the_key_pinned_says_the_key_never_read_only_alone(world):
    _read_only(world, {"bot": BOT.public})
    held = _posture(world)
    assert held["ok"] is False and held["state_ok"] is False and held["read_only"] is True, held
    assert "pins no key for the console" in held["why"] and "make queue-keys" in held["why"], held["why"]
    assert held["why"] != aq.READ_ONLY_PASSES


def test_read_only_with_another_key_pinned_says_the_key(world):
    _read_only(world, {"console": STRANGER.public, "bot": BOT.public})
    held = _posture(world)
    assert held["ok"] is False and held["state_ok"] is False and held["read_only"] is True, held
    assert "another key" in held["why"] and "make queue-keys" in held["why"] and aq.KEYS_ENV in held["why"]


def test_read_only_with_no_key_drawn_says_it(world):
    _read_only(world, {"console": CONSOLE.public})
    held = _posture(world, own="")
    assert held["ok"] is False and held["state_ok"] is False and "not drawn yet" in held["why"], held


def test_read_only_and_stale_nothing_passes(world):
    _read_only(world, {"console": CONSOLE.public})
    later = datetime.now(timezone.utc) + timedelta(seconds=aq.STATUS_STALE_S + 5)
    held = _posture(world, now=later)
    assert held["ok"] is False and held["state_ok"] is False and "s old" in held["why"], held


def test_out_of_read_only_nothing_changes(world):
    assert _posture(world) == {"ok": False, "why": _posture(world)["why"], "state_ok": False,
                               "read_only": False, "status": None}       # no status yet
    world["q"].pins = {"console": CONSOLE.public, "bot": BOT.public}
    _status(world)
    held = _posture(world)
    assert held == {"ok": True, "why": "", "state_ok": True, "read_only": False, "status": held["status"]}
    world["q"].pins = {"bot": BOT.public}
    _status(world)
    held = _posture(world)
    assert held["ok"] is False and held["state_ok"] is False and held["read_only"] is False
    assert "pins no key for the console" in held["why"]


def test_read_only_the_watch_still_refuses_an_action_its_posture_says_it(world):
    """Nothing widens: the posture says the state passes, the watch refuses the action all the same."""
    _read_only(world, {"console": CONSOLE.public, "bot": BOT.public})
    assert _posture(world)["state_ok"] is True
    _untouched(world, _ask(world, "isolate_vm", card=_card()), "read_only")


# ── The console: its start, its state ────────────────────────────────────────────────

@pytest.fixture
def console_key(world, monkeypatch):
    pytest.importorskip("fastapi")
    api, client = _console(world, monkeypatch)
    monkeypatch.setenv(aq.FLAG_ENV, "1")
    monkeypatch.delenv(watch_key.KEY_ENV, raising=False)
    return {"api": api, "client": client, "key": aq.load_service_key("console")}


def test_the_start_says_read_only_without_a_cross_when_the_key_is_pinned(world, console_key, capsys):
    _read_only(world, {"console": console_key["key"].public, "bot": BOT.public})
    asyncio.run(console_key["api"]._have_a_queue_key())
    out = capsys.readouterr().out
    assert "✗" not in out, out
    assert f"action queue: {aq.READ_ONLY_PASSES}" in out, out


def test_the_start_says_the_key_with_its_cross_in_read_only(world, console_key, capsys):
    _read_only(world, {"bot": BOT.public})
    asyncio.run(console_key["api"]._have_a_queue_key())
    out = capsys.readouterr().out
    assert "✗ action queue: the watch pins no key for the console" in out and "make queue-keys" in out, out
    _read_only(world, {"console": STRANGER.public})
    asyncio.run(console_key["api"]._have_a_queue_key())
    out = capsys.readouterr().out
    assert "✗ action queue: the watch pins another key for the console" in out, out


def test_the_start_out_of_read_only_is_unchanged(world, console_key, capsys):
    world["q"].pins = {"console": console_key["key"].public}
    _status(world)
    asyncio.run(console_key["api"]._have_a_queue_key())
    out = capsys.readouterr().out
    assert "✗" not in out and "read-only" not in out, out
    world["q"].pins = {"bot": BOT.public}
    _status(world)
    asyncio.run(console_key["api"]._have_a_queue_key())
    assert "✗ action queue: the watch pins no key for the console" in capsys.readouterr().out


def test_the_page_state_carries_the_posture_read_only(world, console_key):
    client = console_key["client"]
    _read_only(world, {"console": console_key["key"].public, "bot": BOT.public})
    q = client.get("/api/state").json()["queue"]
    assert q["on"] is True and q["ok"] is False and q["state_ok"] is True and q["read_only"] is True, q
    assert q["why"] == aq.READ_ONLY_PASSES
    _read_only(world, {"bot": BOT.public})
    q = client.get("/api/state").json()["queue"]
    assert q["ok"] is False and q["state_ok"] is False and "pins no key for the console" in q["why"], q


# ── The page: the actions stay greyed, the key said in the observe banner ────────────

_PAGE = r"""
let _state = null;
const button = action => ({ action, disabled: false, title: '', getAttribute(n) { return n === 'data-on-click' ? action : null; } });
const buttons = [button('confirmRelease'), button('doSnapshot'), button('confirmRestore')];
const root = { querySelectorAll: () => buttons };
FNS
const out = {};
for (const [name, state] of Object.entries(STATES)) {
  _state = state;
  buttons.forEach(b => { b.disabled = false; b.title = ''; });
  _applyReadOnlyGuards(root);
  out[name] = { greyed: buttons.filter(b => b.disabled).map(b => b.action), title: buttons[0].title,
                said: _queueStateSaid() };
}
emit(JSON.stringify(out));
"""


def test_the_page_greys_the_actions_in_read_only_and_says_a_key_not_pinned():
    js = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    fns = js_engine.take(js, "_writesBlocked", "_WRITE_HANDLERS", "_applyReadOnlyGuards", "_queueStateSaid")
    passes = {"on": True, "ok": False, "state_ok": True, "read_only": True, "why": aq.READ_ONLY_PASSES}
    no_key = {"on": True, "ok": False, "state_ok": False, "read_only": True, "why": "the watch pins no key for the console"}
    states = {
        "watch_ro": {"read_only": False, "queue": passes},                      # the watch read-only, the console not
        "both_ro": {"read_only": True, "queue": passes},
        "both_ro_no_key": {"read_only": True, "queue": no_key},
        "writes": {"read_only": False, "queue": {"on": True, "ok": True, "state_ok": True, "read_only": False, "why": ""}},
        "off": {"read_only": False, "queue": {"on": False, "ok": False, "why": aq.QUEUE_OFF_WHY}},
    }
    got = json.loads(js_engine.run(_PAGE.replace("FNS", fns).replace("STATES", json.dumps(states))))
    assert got["watch_ro"]["greyed"] == ["confirmRelease", "doSnapshot"], got       # Restore: its own path
    assert got["watch_ro"]["title"] == "Action queue: " + aq.READ_ONLY_PASSES
    assert got["watch_ro"]["said"] == "" and got["both_ro"]["said"] == "", got
    assert got["both_ro"]["greyed"] == ["confirmRelease", "doSnapshot", "confirmRestore"], got
    assert got["both_ro_no_key"]["greyed"] == ["confirmRelease", "doSnapshot", "confirmRestore"], got
    said = got["both_ro_no_key"]["said"]
    assert said.startswith("⚠ Action queue: the watch pins no key for the console") and "verdicts" in said, said
    assert got["writes"] == {"greyed": [], "title": "", "said": ""}, got
    assert got["off"]["said"] == "", got


def test_the_observe_banner_holds_the_queues_line_written_as_text():
    html = (ROOT / "eregion_console" / "static" / "glorfindel.html").read_text(encoding="utf-8")
    banner = html.split('<div id="observe-banner">', 1)[1].split("</div>", 1)[0]
    assert '<span id="observe-queue" hidden></span>' in banner
    js = (ROOT / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    body = js_engine.take(js, "_updatePosture")
    assert "getElementById('observe-queue')" in body and "queueSaid.textContent = said" in body
    assert "queueSaid.hidden = !said" in body
