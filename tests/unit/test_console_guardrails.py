"""GRD1 (#1364; Jonathan 30/11, on Imladris: « une section dédiée comme to judge et live feed, genre guardrails … des
couleurs qui se voient et surtout expliquer ce que c'est », then « Tout ce qui borne ou relâche »).

The section GUARDRAILS: the breakers of the actions (DJA1), the model's budget of the day (PRT2: the watch's own count
and bounds — a bound the watch did not write is « limit unknown », a count not read « unknown », never « armed »), and
RELAXED BY YOU: the exceptions accepted (PRT3) and the VMs' exclusions (CFG2). Its head says the state in a word,
coloured; each line its gauge, its state, what it does in plain words; tripped, since when, until when, what is held.
guardrails.js run as it is (tests/unit/js_engine.py); the budget's file read by the console, read only.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
GR = (STATIC / "guardrails.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
_HELPERS = js_engine.take(JS, "_attr")


def _run(state: dict) -> dict:
    return json.loads(js_engine.run(_HELPERS + GR + f"\nemit(JSON.stringify(_grSection({json.dumps(state)})));"))


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _lines(html: str) -> list[tuple[str, str, str]]:
    """(its class, its name, its state's word) for each line."""
    return re.findall(r'<div class="gr-g (\w+)"><div class="gr-gh"><span class="gr-n">([^<]+)</span><span class="gr-s">([^<]+)</span>', html)


ARMED = {"threshold": 5, "window_s": 900, "envelopes": {
    "real": {"state": "armed", "count": 1, "allowed": []}, "exercise": {"state": "armed", "count": 0, "allowed": []}}}
BUDGET = {"state": "ok", "why": "", "day": "2026-11-30", "campaign_limit": 2.0,
          "real": {"spent": 1.9, "limit": 5.0, "tripped": None, "calls": 40},
          "exercise": {"spent": 0.4, "limit": 5.0, "tripped": None, "calls": 8}}


def test_all_armed_in_green_each_saying_what_it_does():
    """M8714: a line without what it does. M8715: the head that says nothing of the state."""
    got = _run({"breaker": ARMED, "model_budget": BUDGET})
    assert (got["word"], got["cls"], got["bad"]) == ("all armed", "ok", 0)
    assert _lines(got["html"]) == [("ok", "ACTION BREAKER · REAL", "ARMED"), ("ok", "ACTION BREAKER · EXERCISES", "ARMED"),
                                   ("ok", "MODEL BUDGET · REAL", "ARMED"), ("ok", "MODEL BUDGET · EXERCISES", "ARMED")]
    t = _text(got["html"])
    assert "1 of 5 gone alone · last 15 min · whole fleet" in t and "$1.90 of $5.00 today (UTC)" in t
    assert "Past 5 isolations or blocks Glorfindel takes alone in 15 min, on the whole fleet" in t
    assert "a busy exercise never stops the real" in t and "decides by its rules alone, without the model" in t
    assert "$2.00 for one campaign" in t and "ⓘ what is this?" in t
    assert "RELAXED BY YOU" not in t                                   # nothing relaxed: no such part


def test_near_its_limit_in_orange():
    """M8716: a breaker at 4 of 5 still said armed, in green — the next one is the last to go alone."""
    warm = {**ARMED, "envelopes": {**ARMED["envelopes"], "real": {"state": "armed", "count": 4, "allowed": []}}}
    budget = {**BUDGET, "real": {**BUDGET["real"], "spent": 3.2}}
    got = _run({"breaker": warm, "model_budget": budget})
    assert (got["word"], got["cls"]) == ("2 near their limit", "warm")
    assert _lines(got["html"])[0] == ("warm", "ACTION BREAKER · REAL", "4 OF 5")
    assert _lines(got["html"])[2] == ("warm", "MODEL BUDGET · REAL", "64 %")


def test_tripped_in_red_since_when_until_when_what_is_held():
    """M8717: a breaker tripped said without what it holds, nor when it re-arms."""
    tripped = {**ARMED, "envelopes": {**ARMED["envelopes"], "real": {
        "state": "tripped", "since": "2026-11-30T10:52:04+00:00", "rearm_at": "2026-11-30T11:07:04+00:00", "held": 3,
        "allowed": [{"rule": "ssh-brute-force", "origin": "203.0.113.50"}]}}}
    got = _run({"breaker": tripped, "model_budget": BUDGET})
    assert (got["word"], got["cls"], got["bad"]) == ("1 tripped", "bad", 1)
    assert _lines(got["html"])[0] == ("bad", "ACTION BREAKER · REAL", "⛔ TRIPPED")
    t = _text(got["html"])
    assert "tripped at 10:52 UTC · re-arms at 11:07 UTC" in t and "3 held as cards since, on their tiles" in t
    assert "Approve one if it is real" in t and "Given back: ssh-brute-force from 203.0.113.50." in t


def test_unreadable_is_held_as_tripped_never_armed():
    unread = {**ARMED, "envelopes": {**ARMED["envelopes"], "exercise": {"state": "unreadable", "why": "PermissionError"}}}
    got = _run({"breaker": unread, "model_budget": BUDGET})
    assert _lines(got["html"])[1] == ("bad", "ACTION BREAKER · EXERCISES", "⛔ UNREADABLE")
    assert got["bad"] == 1 and "held as tripped" in _text(got["html"])
    assert _lines(_run({"model_budget": BUDGET})["html"])[0] == ("unk", "ACTION BREAKER · REAL", "UNKNOWN")   # not sent


def test_a_budget_not_read_is_unknown_never_armed():
    """M8718: the budget's count not read said « armed » — the safe word for what is not known."""
    got = _run({"breaker": ARMED, "model_budget": {"state": "unknown", "why": "its count is of another day (2026-11-29)",
                                                   "real": None, "exercise": None, "campaign_limit": None}})
    assert _lines(got["html"])[2:] == [("unk", "MODEL BUDGET · REAL", "UNKNOWN"), ("unk", "MODEL BUDGET · EXERCISES", "UNKNOWN")]
    assert "its count not read — its count is of another day (2026-11-29)" in _text(got["html"])
    assert (got["word"], got["cls"]) == ("2 unknown", "unk")


def test_a_bound_the_watch_did_not_write_is_unknown_never_this_pages_own():
    """M8719: a bound guessed when the watch wrote none (a watch of before GRD1): the gauge would lie."""
    budget = {**BUDGET, "real": {**BUDGET["real"], "limit": None}}
    got = _run({"breaker": ARMED, "model_budget": budget})
    line = got["html"].split("MODEL BUDGET · REAL", 1)[1].split("MODEL BUDGET · EXERCISES", 1)[0]
    assert "$1.90 spent today · limit unknown (the watch did not write it)" in _text(line) and "gr-money" not in line


def test_a_budget_spent_in_red_until_midnight():
    budget = {**BUDGET, "real": {"spent": 5.02, "limit": 5.0, "tripped": "2026-11-30T09:41:00+00:00", "calls": 120}}
    got = _run({"breaker": ARMED, "model_budget": budget})
    assert _lines(got["html"])[2] == ("bad", "MODEL BUDGET · REAL", "⛔ SPENT") and got["bad"] == 1
    assert "$5.02 of $5.00 today · since 09:41 UTC · until 00:00 UTC" in _text(got["html"])


def test_relaxed_by_you_the_exceptions_and_the_exclusions_in_yellow():
    """M8720: the exceptions accepted out of the section. M8721: the head that does not count what was relaxed."""
    gate = {"vms": {"/s/x/vm-a": {"name": "vm-celebrimbor-gondolin", "set_aside": 9, "live": [
        {"rule": "sudo-privilege-escalation", "account": "apt maintenance", "expires_at": "2026-12-05T10:00:00+00:00"}]}},
        "total": 14, "since": "2026-11-28T08:00:00+00:00", "proposals": 1}
    excl = {"vms": {"vm-core-04": {"all": False, "said": "ignores ssh-brute-force"}}, "count": {"vms": 1}, "error": ""}
    got = _run({"breaker": ARMED, "model_budget": BUDGET, "gate": gate, "exclusions": excl})
    assert got["word"] == "all armed · 2 relaxed"
    assert _lines(got["html"])[4:] == [("rel", "EXCEPTIONS", "1 ACCEPTED"), ("rel", "EXCLUSIONS", "1 VM")]
    t = _text(got["html"])
    assert "RELAXED BY YOU · what Glorfindel lets pass because you said so" in t
    assert "sudo-privilege-escalation · vm-celebrimbor-gondolin · “apt maintenance” until 2026-12-05" in t
    assert "14 detections set aside since 2026-11-28 · 1 proposed, to answer on its card" in t
    assert "vm-core-04 · ignores ssh-brute-force" in t and "set aside for seven days" in t
    unread = _run({"breaker": ARMED, "model_budget": BUDGET, "exclusions": {"error": "rules file not found", "vms": {}}})
    assert _lines(unread["html"])[4] == ("rel", "EXCLUSIONS", "NOT READ") and "exceptions[] not read: rules file not found" in _text(unread["html"])


def test_what_comes_from_outside_is_never_written_raw():
    """#254: a rule's name, an account, a VM's name, a reason — from the watch's files — never run in the page."""
    bad = "<img src=x onerror=alert(1)>"
    st = {"breaker": {"threshold": 5, "envelopes": {"real": {"state": "unreadable", "why": bad},
                                                    "exercise": {"state": "tripped", "since": bad, "rearm_at": bad, "held": bad, "allowed": [{"rule": bad, "origin": bad}]}}},
          "model_budget": {"state": "unknown", "why": bad},
          "gate": {"vms": {bad: {"name": bad, "live": [{"rule": bad, "account": bad, "expires_at": bad}]}}, "total": bad, "since": bad, "proposals": bad},
          "exclusions": {"vms": {bad: {"said": bad}}}}
    html = _run(st)["html"]
    assert "<img" not in html and "&lt;img src=x onerror=alert(1)&gt;" in html


# ── The budget's file, read by the console (config_state.model_budget) ───────────────────────────────────────

def _write(path: Path, **over) -> None:
    raw = {"version": 1, "day": "2026-11-30", "spent": {"real": 1.9, "exercise": 0.4}, "calls": {"real": 40},
           "unknown": {}, "tripped": {}, "limits": {"real": 5.0, "exercise": 5.0, "campaign": 2.0}, **over}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(raw))


def test_the_console_reads_the_watchs_count_and_bounds_read_only():
    """M8722: the console's own bound when the watch wrote none. M8723: a count of another day said armed."""
    from eregion_console import config_state
    from glorfindel import model_budget as mb
    path = mb._default_path()
    assert config_state.model_budget("2026-11-30")["state"] == "unknown"                   # nothing written yet
    _write(path)
    got = config_state.model_budget("2026-11-30")
    assert got["state"] == "ok" and got["real"] == {"spent": 1.9, "limit": 5.0, "tripped": None, "calls": 40}
    assert got["exercise"]["limit"] == 5.0 and got["campaign_limit"] == 2.0
    before = path.read_text()
    config_state.model_budget("2026-11-30")
    assert path.read_text() == before                                                       # read, never written
    _write(path, limits=None)
    assert config_state.model_budget("2026-11-30")["real"]["limit"] is None                 # never this process's own
    _write(path, day="2026-11-29")
    assert config_state.model_budget("2026-11-30") == {"state": "unknown", "why": "its count is of another day (2026-11-29)",
                                                       "real": None, "exercise": None, "campaign_limit": None}
    _write(path, version=2)
    assert config_state.model_budget("2026-11-30")["why"] == "its count of another form"
    path.write_text("{not json")
    assert config_state.model_budget("2026-11-30")["why"] == "its count unreadable (JSONDecodeError)"
    _write(path, spent={"real": True, "exercise": float("nan")}, limits={"real": -1, "exercise": "5"})
    got = config_state.model_budget("2026-11-30")
    assert got["real"]["spent"] is None and got["real"]["limit"] is None and got["exercise"]["limit"] is None


def test_the_state_carries_the_budget():
    pytest.importorskip("fastapi")
    from glorfindel import model_budget as mb

    from .console_client import console
    _write(mb._default_path(), day=datetime.now(timezone.utc).date().isoformat())
    state = console().get("/api/state").json()
    assert state["model_budget"]["state"] == "ok" and state["model_budget"]["real"]["limit"] == 5.0
