"""GRD1 (#1364; Jonathan 30/11, on Imladris: « une section dédiée comme to judge et live feed, genre guardrails … des
couleurs qui se voient et surtout expliquer ce que c'est », then « Tout ce qui borne ou relâche »).

The section GUARDRAILS: the breakers of the actions (DJA1), the model's budget of the day (PRT2: the watch's own count
and bounds — a bound the watch did not write is « limit unknown », a count not read « unknown », never « armed »), and
RELAXED BY YOU: the exceptions accepted (PRT3) and the VMs' exclusions (CFG2). Its head says the state in a word,
coloured; each line its gauge, its state, what it does in plain words; tripped, since when, until when, what is held.
guardrails.js run as it is (tests/unit/js_engine.py); the budget's file read by the console, read only.
"""
from __future__ import annotations

import html as _html
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
GR = (STATIC / "guardrails.js").read_text(encoding="utf-8")
JS = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
_HELPERS = js_engine.take(JS, "_attr", "_on")


def _run(state: dict) -> dict:
    return json.loads(js_engine.run(_HELPERS + GR + f"\nemit(JSON.stringify(_grSection({json.dumps(state)})));"))


def _text(html: str) -> str:
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip())


_LINE = re.compile(r'<(div|details) class="gr-g (?:gr-row )?(\w+)"[^>]*><(?:div|summary) class="gr-gh"><span class="gr-n">([^<]+)</span>'
                   r'(?:<span class="gr-k">.*?</span>)?<span class="gr-s">([^<]+)</span>')


def _lines(html: str) -> list[tuple[str, str, str]]:
    """(its class, its name, its state's word) for each line — a row at rest or a line open (GRD3)."""
    return [(m.group(2), m.group(3), m.group(4)) for m in _LINE.finditer(html)]


def _forms(html: str) -> list[tuple[str, str]]:
    """(its name, « row » for a row at rest, « open » for a line never hidden) for each line (GRD3)."""
    return [(m.group(3), "row" if m.group(1) == "details" else "open") for m in _LINE.finditer(html)]


ARMED = {"threshold": 5, "window_s": 900, "envelopes": {
    "real": {"state": "armed", "count": 1, "allowed": []}, "exercise": {"state": "armed", "count": 0, "allowed": []}}}
BUDGET = {"state": "ok", "why": "", "day": "2026-11-30", "campaign_limit": 2.0,
          "real": {"spent": 1.9, "limit": 5.0, "tripped": None, "scope": None, "filled": False, "apart": 0, "calls": 40},
          "exercise": {"spent": 0.4, "limit": 5.0, "tripped": None, "scope": None, "filled": False, "apart": 0, "calls": 8}}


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
    assert "showHeld" not in got["html"] and "openWatchCards" not in got["html"]          # nothing tripped: no button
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
    assert "tripped at 10:52 UTC · re-arms at 11:07 UTC" in t and "3 held as cards since." in t
    assert "Approve one if it is real" in t and "Given back: ssh-brute-force from 203.0.113.50." in t
    assert "If the burst goes on, it trips again after 5 more." in t


def test_a_breaker_tripped_leads_to_the_cards_it_held():
    """M8743 (review of Driver): tripped, a button opens TO JUDGE on the cards it held — a click, never a script in the page."""
    held = {"state": "tripped", "since": "2026-11-30T10:52:04+00:00", "rearm_at": "2026-11-30T11:07:04+00:00", "held": 1, "allowed": []}
    got = _run({"breaker": {**ARMED, "envelopes": {"real": {**held, "held": 3}, "exercise": held}}, "model_budget": BUDGET})
    assert ('<button type="button" class="action" data-on-click="showHeld" data-click-args="[&quot;real&quot;]">3 cards held ▸</button>'
            in got["html"])
    assert ('<button type="button" class="action" data-on-click="showHeld" data-click-args="[&quot;exercise&quot;]">1 card held ▸</button>'
            in got["html"])
    assert "onclick" not in got["html"]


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


def _real(**over) -> dict:
    return {**BUDGET, "real": {**BUDGET["real"], **over}}


def test_a_budget_spent_in_red_until_midnight():
    got = _run({"breaker": ARMED, "model_budget": _real(spent=5.02, tripped="2026-11-30T09:41:00+00:00", scope="all")})
    assert _lines(got["html"])[2] == ("bad", "MODEL BUDGET · REAL", "⛔ SPENT") and got["bad"] == 1
    t = _text(got["html"])
    assert "$5.02 of $5.00 today · since 09:41 UTC · until 00:00 UTC" in t
    assert "Until midnight UTC no detection reaches the model: a grave goes the code's path, an ordinary becomes a card." in t
    assert '<button type="button" class="action" data-on-click="openWatchCards">its card ▸</button>' in got["html"]
    # A bound of 0: spent before the first call (review of Driver).
    zero = _run({"breaker": ARMED, "model_budget": _real(spent=0.0, limit=0.0)})
    assert _lines(zero["html"])[2] == ("bad", "MODEL BUDGET · REAL", "⛔ SPENT") and zero["bad"] == 1


def test_the_ordinaries_spent_the_graves_keeping_their_reserve():
    """M8741 (review of Driver): `real/rest` tripped — the ordinaries' bucket spent, the graves' reserve whole — said
    armed: the commonest trip of the real, and the operator saw nothing."""
    got = _run({"breaker": ARMED, "model_budget": _real(spent=3.6, tripped="2026-11-30T14:03:00+00:00", scope="ordinaries")})
    assert _lines(got["html"])[2] == ("bad", "MODEL BUDGET · REAL", "⛔ ORDINARIES SPENT") and got["bad"] == 1
    t = _text(got["html"])
    assert "$3.60 of $5.00 today · the graves keep their reserve · since 14:03 UTC · until 00:00 UTC" in t
    assert "Until midnight UTC an ordinary detection becomes a card for you; a grave still reaches the model." in t
    nc = _run({"breaker": ARMED, "model_budget": _real(spent=4.1, tripped="2026-11-30T15:00:00+00:00", scope="noncritical")})
    assert _lines(nc["html"])[2] == ("bad", "MODEL BUDGET · REAL", "⛔ SPENT · ESSENTIALS KEPT")
    assert "only a grave on an essential VM still reaches the model" in _text(nc["html"])


def test_a_count_lost_counted_full_said():
    """M8742 (review of Driver): `filled` — the count lost, no journal: full until midnight but for the graves' reserve."""
    budget = {**_real(spent=2.5, tripped="2026-11-30T07:00:00+00:00", scope="ordinaries", filled=True),
              "exercise": {**BUDGET["exercise"], "spent": 5.0, "tripped": "2026-11-30T07:00:00+00:00", "scope": "all", "filled": True}}
    got = _run({"breaker": ARMED, "model_budget": budget})
    assert _lines(got["html"])[2:] == [("bad", "MODEL BUDGET · REAL", "⛔ ORDINARIES SPENT"), ("bad", "MODEL BUDGET · EXERCISES", "⛔ SPENT")]
    assert _text(got["html"]).count("Its count was lost: counted full until midnight but for the graves' reserve.") == 2


def test_the_vms_and_the_campaigns_spent_apart_counted():
    """A VM's day share, a campaign's: spent apart — its own trip, in orange, the envelope still armed."""
    budget = {**_real(apart=2), "exercise": {**BUDGET["exercise"], "apart": 1}}
    got = _run({"breaker": ARMED, "model_budget": budget})
    assert _lines(got["html"])[2:] == [("warm", "MODEL BUDGET · REAL", "2 VMS SPENT"), ("warm", "MODEL BUDGET · EXERCISES", "1 CAMPAIGN SPENT")]
    t = _text(got["html"])
    assert "$1.90 of $5.00 today (UTC) · 2 VMs spent their own share" in t and "1 campaign spent its own share" in t


def test_the_vms_and_the_campaigns_spent_apart_named():
    """M8888 (MBC1, on Imladris 30/11): « 1 VM spent its own share » named none — which VM? Named as the watch wrote it,
    the first three, the others counted; escaped."""
    budget = {**_real(apart=1, apart_names=["vm-celebrimbor-bree"]), "exercise": {**BUDGET["exercise"], "apart": 1, "apart_names": ["camp-0412"]}}
    t = _text(_run({"breaker": ARMED, "model_budget": budget})["html"])
    assert "· vm-celebrimbor-bree spent its own share" in t and "· camp-0412 spent its own share" in t
    many = _run({"breaker": ARMED, "model_budget": _real(apart=5, apart_names=["vm-a", "vm-b", "vm-c"])})
    assert "· vm-a, vm-b, vm-c and 2 more spent their own share" in _text(many["html"])
    bad = _run({"breaker": ARMED, "model_budget": _real(apart=1, apart_names=["<img src=x onerror=alert(1)>"])})["html"]
    assert "<img" not in bad and "&lt;img src=x onerror=alert(1)&gt; spent its own share" in bad


def test_a_vm_s_graves_share_spent_is_said_apart_named_and_escaped():
    """SEC-O (#1998; review of Driver, 16/12): a VM not essential that spent its graves' share — in orange, named, its
    grave detections said to go the code's path, never « become cards » as an ordinary's; beside a VM's ordinaries'
    share, both said; a name escaped."""
    one = _run({"breaker": ARMED, "model_budget": _real(apart_graves=1, apart_graves_names=["vm-example-01"])})
    assert _lines(one["html"])[2] == ("warm", "MODEL BUDGET · REAL", "1 VM GRAVES SPENT")
    t = _text(one["html"])
    assert "$1.90 of $5.00 today (UTC) · vm-example-01 spent its graves' share: its grave detections go the code's path" in t
    assert "become cards" not in t
    both = _run({"breaker": ARMED, "model_budget": _real(apart=1, apart_names=["vm-a"], apart_graves=4,
                                                         apart_graves_names=["vm-b", "vm-c", "vm-d"])})
    assert _lines(both["html"])[2] == ("warm", "MODEL BUDGET · REAL", "1 VM SPENT · 4 VMS GRAVES SPENT")
    t = _text(both["html"])
    assert ("· vm-a spent its own share · vm-b, vm-c, vm-d and 1 more spent their graves' share: their grave detections "
            "go the code's path") in t
    tripped = _run({"breaker": ARMED, "model_budget": _real(spent=5.0, tripped="2026-11-30T09:41:00+00:00", scope="all",
                                                            apart_graves=2)})
    assert "· until 00:00 UTC · 2 VMs spent their graves' share" in _text(tripped["html"])
    bad = _run({"breaker": ARMED, "model_budget": _real(apart_graves=1, apart_graves_names=["<img src=x onerror=alert(1)>"])})["html"]
    assert "<img" not in bad and "&lt;img src=x onerror=alert(1)&gt; spent its graves' share" in bad


def test_relaxed_by_you_the_exceptions_and_the_exclusions_in_yellow():
    """M8720: the exceptions accepted out of the section. M8721: the head that does not count what was relaxed."""
    gate = {"vms": {"/s/x/vm-a": {"name": "vm-celebrimbor-gondolin", "set_aside": 9, "live": [
        {"rule": "sudo-privilege-escalation", "account": "apt maintenance", "expires_at": "2026-12-05T10:00:00+00:00"}]}},
        "total": 14, "since": "2026-11-28T08:00:00+00:00", "proposals": 1}
    excl = {"vms": {"vm-core-04": {"all": False, "said": "ignores ssh-brute-force"}}, "count": {"vms": 1}, "error": ""}
    got = _run({"breaker": ARMED, "model_budget": BUDGET, "gate": gate, "exclusions": excl})
    assert got["word"] == "all armed · 2 relaxed"
    assert _lines(got["html"])[4:] == [("relw", "EXCEPTIONS", "1 ACCEPTED"), ("rel", "EXCLUSIONS", "1 VM")]   # a proposal waits
    t = _text(got["html"])
    assert "RELAXED BY YOU · what Glorfindel lets pass because you said so" in t
    assert "sudo-privilege-escalation · vm-celebrimbor-gondolin · “apt maintenance” until 2026-12-05" in t
    assert "14 detections set aside since 2026-11-28 · 1 proposed, to answer on its card" in t
    assert "vm-core-04 · ignores ssh-brute-force" in t and "set aside for seven days" in t
    # What they set aside is said while it counts, the last exception gone (review of Driver).
    gone = _run({"breaker": ARMED, "model_budget": BUDGET, "gate": {"vms": {}, "total": 6, "since": "2026-11-28T08:00:00+00:00", "proposals": 0}})
    assert _lines(gone["html"])[4] == ("rel", "EXCEPTIONS", "0 ACCEPTED") and "6 detections set aside since 2026-11-28" in _text(gone["html"])


def test_a_relaxation_not_read_said_in_the_head_and_the_badge():
    """M8744 (review of Driver): an exclusion or an exception not read, and the head said « all armed », the phone's badge
    hidden — what Glorfindel lets pass is then not known."""
    unread = _run({"breaker": ARMED, "model_budget": BUDGET, "exclusions": {"error": "rules file not found", "vms": {}}})
    assert _lines(unread["html"])[4] == ("relw", "EXCLUSIONS", "NOT READ") and "exceptions[] not read: rules file not found" in _text(unread["html"])
    assert (unread["word"], unread["cls"], unread["bad"]) == ("all armed · relaxed unknown", "unk", 1)
    gate = _run({"breaker": ARMED, "model_budget": BUDGET, "gate": {"error": "PermissionError"}})
    assert (gate["word"], gate["bad"]) == ("all armed · relaxed unknown", 1)
    assert _lines(gate["html"])[4] == ("relw", "EXCEPTIONS", "NOT READ")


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


_HELD = [{"id": "a", "escalation_type": "action_breaker", "exercise": False}, {"id": "b", "escalation_type": "mode_hold", "exercise": False},
         {"id": "c", "escalation_type": "action_breaker", "exercise": True}]


def test_to_judge_on_the_cards_the_breaker_held():
    """M8743: TO JUDGE on the cards the action breaker held, those of its envelope; « show all ✕ » lets go."""
    shown = js_engine.take(JS, "_judgeShown")
    run = lambda held: json.loads(js_engine.run(f"let _toJudge = {json.dumps(_HELD)}; let _judgeHeld = {json.dumps(held)};\n"   # noqa: E731
                                                + shown + "\nemit(JSON.stringify(_judgeShown().map(c => c.id)));"))
    assert (run(""), run("real"), run("exercise")) == (["a", "b", "c"], ["a"], ["c"])
    show = JS.split("function showHeld(envelope) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (envelope !== 'real' && envelope !== 'exercise') return;" in show and "mobileTab('judge');" in show
    render = JS.split("function renderToJudge() {", 1)[1].split("\n}\n", 1)[0]
    # JUG7: the shown cards, grouped (judge_group.js), each drawn as before.
    assert "const shown = _judgeShown();" in render and "+ _judgeGroups(shown).map(" in render and "_toJudge.map(c => {" not in render
    assert "_judgeFilterChip(shown.length) + `<label class=\"judge-all\"" in render
    assert "_batch.list.picked = new Set(_target.checked ? _judgeShown().map(c => c.id) : []);" in JS
    actions = JS.split("const ACTIONS = {", 1)[1].split("\n};\n", 1)[0]
    assert "  showHeld, clearJudgeFilter," in actions


def test_the_console_reads_the_watchs_count_and_bounds_read_only():
    """M8722: the console's own bound when the watch wrote none. M8723: a count of another day said armed."""
    from eregion_console import config_state
    from glorfindel import model_budget as mb
    path = mb._default_path()
    assert config_state.model_budget("2026-11-30")["state"] == "unknown"                   # nothing written yet
    _write(path)
    got = config_state.model_budget("2026-11-30")
    assert got["state"] == "ok" and got["real"] == {"spent": 1.9, "limit": 5.0, "tripped": None, "scope": None, "filled": False,
                                                    "apart": 0, "apart_names": [], "apart_graves": 0,
                                                    "apart_graves_names": [], "calls": 40}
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


def test_the_console_reads_each_trip_of_an_envelope():
    """M8741, M8742: tripped as soon as one of its buckets is — the earliest, and the scope; a count filled, the ordinaries'
    scope; the VMs' and the campaigns' shares counted apart, never the envelope tripped for them."""
    from eregion_console import config_state
    from glorfindel import model_budget as mb
    path = mb._default_path()
    _write(path, tripped={"real/rest": "2026-11-30T14:03:00+00:00", "real/noncritical": "2026-11-30T15:00:00+00:00"})
    real = config_state.model_budget("2026-11-30")["real"]
    assert (real["tripped"], real["scope"], real["filled"]) == ("2026-11-30T14:03:00+00:00", "noncritical", False)
    _write(path, tripped={"real/rest": "2026-11-30T14:03:00+00:00"})
    assert config_state.model_budget("2026-11-30")["real"]["scope"] == "ordinaries"
    _write(path, tripped={"real": "2026-11-30T16:00:00+00:00", "real/rest": "2026-11-30T14:03:00+00:00"})
    assert config_state.model_budget("2026-11-30")["real"]["scope"] == "all"
    _write(path, filled="2026-11-30T07:00:00+00:00")
    got = config_state.model_budget("2026-11-30")
    assert (got["real"]["tripped"], got["real"]["scope"], got["real"]["filled"]) == ("2026-11-30T07:00:00+00:00", "ordinaries", True)
    assert (got["exercise"]["tripped"], got["exercise"]["scope"]) == ("2026-11-30T07:00:00+00:00", "all")
    _write(path, tripped={"real/vm/vm-a": "2026-11-30T09:00:00+00:00", "real/vm/vm-b": "2026-11-30T10:00:00+00:00",
                          "exercise/run/r1": "2026-11-30T11:00:00+00:00"})
    got = config_state.model_budget("2026-11-30")
    assert (got["real"]["tripped"], got["real"]["apart"], got["exercise"]["tripped"], got["exercise"]["apart"]) == (None, 2, None, 1)
    # MBC1: named, in order, each bounded, the first three (M8889).
    assert (got["real"]["apart_names"], got["exercise"]["apart_names"]) == (["vm-a", "vm-b"], ["r1"])
    _write(path, tripped={f"real/vm/vm-{c}" + "x" * 80: "2026-11-30T09:00:00+00:00" for c in "dcba"})
    named = config_state.model_budget("2026-11-30")["real"]
    assert named["apart"] == 4 and [n[:4] for n in named["apart_names"]] == ["vm-a", "vm-b", "vm-c"]
    assert {len(n) for n in named["apart_names"]} == {64}
    # SEC-O (#1998): a VM's graves' share spent — counted and named apart, never an ordinary's share, never the envelope.
    _write(path, tripped={"real/grave/vm/vm-b": "2026-11-30T09:00:00+00:00", "real/vm/vm-a": "2026-11-30T09:00:00+00:00",
                          "real/grave/vm/vm-a": "2026-11-30T10:00:00+00:00"})
    got = config_state.model_budget("2026-11-30")
    assert (got["real"]["tripped"], got["real"]["apart"], got["real"]["apart_names"]) == (None, 1, ["vm-a"])
    assert (got["real"]["apart_graves"], got["real"]["apart_graves_names"]) == (2, ["vm-a", "vm-b"])
    assert (got["exercise"]["apart_graves"], got["exercise"]["apart_graves_names"]) == (0, [])


def test_the_state_carries_the_budget():
    pytest.importorskip("fastapi")
    from glorfindel import model_budget as mb

    from .console_client import console
    _write(mb._default_path(), day=datetime.now(timezone.utc).date().isoformat())
    state = console().get("/api/state").json()
    assert state["model_budget"]["state"] == "ok" and state["model_budget"]["real"]["limit"] == 5.0


# ── GRD3 (#1432; Jonathan 01/12, on a mockup): GUARDRAILS compact at rest ───────────────────────────────────────

def test_at_rest_each_guardrail_is_one_row_its_detail_a_click_away():
    """M8990: every line written open, as before — on a screen of 1 430 × 1 120 the budgets went under a scroll. At
    rest each is a row: its name, its count in short, its state; what it counts and does, inside, the same words."""
    got = _run({"breaker": ARMED, "model_budget": BUDGET})
    assert _forms(got["html"]) == [(n, "row") for n in ("ACTION BREAKER · REAL", "ACTION BREAKER · EXERCISES",
                                                         "MODEL BUDGET · REAL", "MODEL BUDGET · EXERCISES")]
    row = got["html"].split('data-k="MODEL BUDGET · REAL">', 1)[1].split("</details>", 1)[0]
    assert '<span class="gr-k"><span class="gr-money"' in row and "</span> $1.90</span>" in row       # M8992: in short
    assert "$1.90 of $5.00 today (UTC)" in _text(row) and "What the model may cost a day (UTC)" in _text(row)   # M8993
    assert "<details" in got["html"] and " open" not in row.split(">", 1)[0]
    unknown = _run({"breaker": ARMED, "model_budget": {**BUDGET, "real": {**BUDGET["real"], "limit": None}}})
    assert "$1.90 · ?" in _text(unknown["html"].split('data-k="MODEL BUDGET · REAL">', 1)[1].split("</details>", 1)[0])
    assert "limit unknown (the watch did not write it)" in _text(unknown["html"])                   # said in full, open


def test_a_line_not_green_is_never_hidden_behind_a_click():
    """M8989: a line near its limit, tripped, unknown or unreadable made a row — a guardrail tripped hidden behind a
    click (Driver's bound). Never a row, whatever its caller passes; open, its detail and its button."""
    warm = {**ARMED, "envelopes": {**ARMED["envelopes"], "real": {"state": "armed", "count": 4, "allowed": []}}}
    tripped = {**ARMED, "envelopes": {**ARMED["envelopes"], "exercise": {
        "state": "tripped", "since": "2026-11-30T10:52:04+00:00", "rearm_at": "2026-11-30T11:07:04+00:00", "held": 2, "allowed": []}}}
    for st, name in (({"breaker": warm, "model_budget": BUDGET}, "ACTION BREAKER · REAL"),
                     ({"breaker": tripped, "model_budget": BUDGET}, "ACTION BREAKER · EXERCISES"),
                     ({"breaker": ARMED, "model_budget": {"state": "unknown", "why": "x"}}, "MODEL BUDGET · REAL"),
                     ({"breaker": ARMED, "model_budget": _real(apart=1, apart_names=["vm-a"])}, "MODEL BUDGET · REAL"),
                     ({"breaker": ARMED, "model_budget": _real(spent=5.02, tripped="2026-11-30T09:41:00+00:00", scope="all")}, "MODEL BUDGET · REAL")):
        forms = dict(_forms(_run(st)["html"]))
        assert forms[name] == "open", (name, forms)
    assert '<button type="button" class="action" data-on-click="showHeld"' in _run({"breaker": tripped, "model_budget": BUDGET})["html"]


def test_a_relaxation_a_row_unless_something_waits_or_it_does_not_read():
    """M9001 (SKY11, the review of GRD3): a proposal to answer made a row — its caller passes its count in short, waiting
    or not; it is _grLine that keeps it open, by its class (relw), never the caller's `short`."""
    gate = {"vms": {"/s/x/vm-a": {"name": "vm-a", "set_aside": 2, "live": [{"rule": "sudo", "account": "apt", "expires_at": "2026-12-05"}]}},
            "total": 2, "since": "2026-11-28T08:00:00+00:00", "proposals": 0}
    excl = {"vms": {"vm-core-04": {"all": False, "said": "ignores ssh-brute-force"}}, "count": {"vms": 1}, "error": ""}
    forms = dict(_forms(_run({"breaker": ARMED, "model_budget": BUDGET, "gate": gate, "exclusions": excl})["html"]))
    assert forms["EXCEPTIONS"] == "row" and forms["EXCLUSIONS"] == "row"
    waits = dict(_forms(_run({"breaker": ARMED, "model_budget": BUDGET, "gate": {**gate, "proposals": 1}})["html"]))
    assert waits["EXCEPTIONS"] == "open"                                           # a proposal to answer: never hidden
    unread = dict(_forms(_run({"breaker": ARMED, "model_budget": BUDGET, "exclusions": {"error": "x", "vms": {}}})["html"]))
    assert unread["EXCLUSIONS"] == "open"
    # SKY11 (the review of GRD3): the exceptions not read, open too — never a row, whatever `short` is passed.
    unread = dict(_forms(_run({"breaker": ARMED, "model_budget": BUDGET, "gate": {"error": "PermissionError"}})["html"]))
    assert unread["EXCEPTIONS"] == "open"



def test_a_row_the_operator_opened_stays_open_across_a_rewrite():
    """M8991: each refresh rewrote the section — a row the operator opened closed under their eyes."""
    body = JS.split("function renderGuardrails() {", 1)[1].split("\n}\n", 1)[0]
    assert ("  const opened = new Set([...list.querySelectorAll('details.gr-row')].filter(d => d.open).map(d => d.dataset.k));\n"
            "  _skyWrite(list, g.html);") in body
    assert "  for (const d of list.querySelectorAll('details.gr-row')) if (opened.has(d.dataset.k)) d.open = true;" in body
