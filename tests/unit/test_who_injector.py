"""WHO2 (#2021): the injector known on a card of the control plane, and an exercise there only when it made
the operation.

What is held:
  - `known` says « injector » when the caller's object id — else its application — is one of
    EREGION_INJECTOR_OBJECT_ID's, in lower case; Glorfindel's reading first, then the operator's, then the
    injector's; the variable read strictly (an entry that is no object id refuses it all);
  - the card's phrase names a known caller before its id: « Orodruin (injector host, <id>) »;
  - the source of a cycle of the control plane is `exercise` only when a window covers its VM **and** the
    injector made the operation; else `real`, and the card says why (`not_by_injector`, `who.window`);
  - the lot only tightens: over every window × caller × variable, an exercise after it was one before
    (`_window_source`, B2's), and a signal from inside the VM (syslog, Perf: no caller) is judged by its
    window alone, unchanged;
  - every reader of the source reads the same answer (the breaker, the budget, the queue).
No Azure, no model: the windows are `eregion_core.exercise.source_of`, set by each test.
"""
from __future__ import annotations

import itertools

import pytest

from glorfindel import agent, caller_who, injector_identity

SUB = "/subscriptions/00000000-0000-0000-0000-000000000000"
VM = f"{SUB}/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/vm-a"
# Placeholders, never real ids.
INJ = "b3333333-c333-d333-e333-f33333333333"
INJ_APP = "b4444444-c444-d444-e444-f44444444444"
OPER = "c5555555-d555-e555-f555-a55555555555"
OWN = "d6666666-e666-f666-a666-b66666666666"
OTHER = "e7777777-f777-a777-b777-c77777777777"
ELSE = "f8888888-a888-b888-c888-d88888888888"     # another injector's, in the list
RUN_OP = "MICROSOFT.COMPUTE/VIRTUALMACHINES/RUNCOMMAND/ACTION"

EXERCISE = ("exercise", "run-1")
REAL = ("real", "")
UNKNOWN = ("unknown", "")


@pytest.fixture()
def env(monkeypatch):
    """No identity known but those a test names."""
    for name in ("EREGION_INJECTOR_OBJECT_ID", "EREGION_OPERATOR_OBJECT_ID", "GLORFINDEL_SERVICE_PRINCIPALS",
                 "GLORFINDEL_OWN_CALLERS", "AZURE_CLIENT_ID", "EREGION_STRATUS_OBJECT_ID", "EREGION_STRATUS_CLIENT_ID"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _window(monkeypatch, window):
    import eregion_core.exercise as exercise
    monkeypatch.setattr(exercise, "source_of", lambda *a, **k: window)


def _control(row, attribution="asset"):
    """A card of the control plane on VM, as the RulePoller sends it (AL1)."""
    return {"resource_id": VM, "timestamp": "2026-12-15T10:00:00Z", "ttp": "T1651",
            "context": {"plane": "control", "attribution": attribution, "rule_name": "run-command-by-another-caller"},
            "raw_signal": {"detection_source": "azure_activity",
                           "first_result_row": {"OperationNameValue": RUN_OP, "_ResourceId": VM, **row}}}


def _inside(row=None):
    """A signal from inside the VM (syslog): no caller, nothing of the control plane."""
    return {"resource_id": VM, "timestamp": "2026-12-15T10:00:00Z", "ttp": "T1486", "context": {},
            "raw_signal": {"detection_source": "azure_monitor",
                           "first_result_row": row or {"Computer": "vm-a", "SyslogMessage": "x"}}}


# ── A. `known`: the injector ──────────────────────────────────────────────────────────────

def test_the_injector_is_known_by_its_object_id_in_lower_case(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ.upper())
    assert caller_who.known((INJ,), False, oid=INJ, app="") == "injector"
    assert caller_who.known((INJ.upper(),), False, oid=f" {INJ.upper()} ", app="") == "injector"
    assert caller_who.known((OTHER,), False, oid=OTHER, app="") == ""


def test_else_by_its_application_never_the_application_over_another_object_id(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ_APP)
    assert caller_who.known((INJ_APP,), False, oid="", app=INJ_APP.upper()) == "injector"
    # The object id names the caller: an application beside it is the tool, not who made it.
    assert caller_who.known((OTHER, INJ_APP), False, oid=OTHER, app=INJ_APP) == ""


def test_glorfindel_then_the_operator_then_the_injector(env):
    """The graver reading wins, should an id be in two lists: the label that makes an exercise is never
    given to an id another list names."""
    env.setenv("EREGION_INJECTOR_OBJECT_ID", f"{INJ},{OPER},{OWN}")
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    env.setenv("GLORFINDEL_OWN_CALLERS", OWN)
    assert caller_who.known((OWN,), False, oid=OWN) == "glorfindel"
    assert caller_who.known((OPER,), False, oid=OPER) == "operator"
    assert caller_who.known((INJ,), True, oid=INJ) == "glorfindel"      # AL1's mark on the row
    assert caller_who.known((INJ,), False, oid=INJ) == "injector"


@pytest.mark.parametrize("raw, refusal", [
    ("", injector_identity.UNSET),
    ("  ,  ", injector_identity.UNSET),
    (f"{INJ},not-an-id", injector_identity.UNREADABLE),
    (f"{INJ} {INJ[:-1]}", injector_identity.UNREADABLE),
])
def test_the_variable_unset_or_unreadable_names_no_injector(env, raw, refusal):
    """Read strictly, as EREGION_OPERATOR_OBJECT_ID: an entry that is no object id refuses the whole list —
    the safe side (A0): no caller is the injector."""
    env.setenv("EREGION_INJECTOR_OBJECT_ID", raw)
    read = injector_identity.from_env()
    assert read.refusal_of("Orodruin") == refusal and read.of(INJ) is None
    assert caller_who.known((INJ,), False, oid=INJ) == ""


def test_a_list_names_each_injector_commas_or_spaces(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", f"{OTHER}, {INJ.upper()}\t{INJ_APP}")
    read = injector_identity.from_env()
    assert read.refusal_of("Orodruin") == "" and read.of(INJ) == read.of(OTHER) == ("Orodruin", "injector host")
    assert read.of("", INJ_APP) == ("Orodruin", "injector host") and read.of("", "") is None


# ── A. The card's phrase ──────────────────────────────────────────────────────────────────

def test_the_phrase_names_a_known_caller_before_its_id(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    env.setenv("GLORFINDEL_OWN_CALLERS", OWN)
    assert caller_who.named({}, {"Caller": INJ, "CallerObjectId": INJ}) == f"Orodruin (injector host, {INJ})"
    assert caller_who.named({}, {"CallerObjectId": INJ}) == (
        f"Orodruin (injector host, the object identity {INJ} (read in Claims, Caller empty))")
    assert caller_who.named({}, {"Caller": "ops@example.org", "CallerObjectId": OPER}) == (
        "an operator (EREGION_OPERATOR_OBJECT_ID, ops@example.org)")
    assert caller_who.named({}, {"Caller": OWN, "CallerObjectId": OWN}) == f"Glorfindel (its own identity, {OWN})"
    assert caller_who.named({}, {"Caller": OTHER, "CallerObjectId": OTHER}) == OTHER
    # Lines that name several callers: no label, as `known`.
    assert caller_who.named({}, {"Caller": INJ, "CallerObjectId": INJ}, several=True) == INJ


def test_the_card_of_the_control_plane_says_by_orodruin(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    assert agent._caller_said({}, {"Caller": INJ, "CallerObjectId": INJ}) == f"Orodruin (injector host, {INJ})"
    assert agent._caller_said({}, {"Caller": INJ, "CallerObjectId": INJ, "Callers": 2}) == INJ


# ── B. The source of a cycle of the control plane ─────────────────────────────────────────

def test_an_exercise_only_when_the_injector_made_it(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    _window(env, EXERCISE)
    assert agent._cycle_source(_control({"Caller": INJ, "CallerObjectId": INJ})) == EXERCISE
    assert agent._cycle_source(_control({"Caller": OTHER, "CallerObjectId": OTHER})) == REAL
    _window(env, REAL)
    assert agent._cycle_source(_control({"Caller": INJ, "CallerObjectId": INJ})) == REAL


@pytest.mark.parametrize("raw, row, why", [
    (INJ, {"Caller": OTHER, "CallerObjectId": OTHER}, "not_injector"),
    (INJ, {}, "no_caller"),
    (INJ, {"Caller": INJ, "CallerObjectId": INJ, "Callers": 2}, "several_callers"),
    ("", {"Caller": INJ, "CallerObjectId": INJ}, "injector_unset"),
    (f"{INJ},x", {"Caller": INJ, "CallerObjectId": INJ}, "injector_unreadable"),
])
def test_in_a_window_not_by_the_injector_the_card_is_real_and_says_why(env, raw, row, why):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", raw)
    _window(env, EXERCISE)
    signal = _control(row)
    assert agent._cycle_source(signal) == REAL
    who = agent._card_who(signal, False)
    assert "not_by_injector" in who["marks"] and who["marks"][-1] == "not_by_injector"
    assert who["window"] == {"run": "run-1", "why": why, "said": caller_who.WINDOW_WHY[why]}
    assert who["window"]["said"].startswith("in an exercise window") and who["window"]["said"].endswith("real")


def test_no_mark_when_the_window_said_nothing_or_the_injector_made_it(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    _window(env, EXERCISE)
    by_injector = agent._card_who(_control({"Caller": INJ, "CallerObjectId": INJ}), False)
    assert by_injector["known"] == "injector" and "window" not in by_injector and by_injector["marks"] == []
    _window(env, REAL)
    other = agent._card_who(_control({"Caller": OTHER, "CallerObjectId": OTHER}), False)
    assert "window" not in other and other["marks"] == []


def test_a_summary_card_is_an_exercise_only_when_every_operation_is_the_injectors(env):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    _window(env, EXERCISE)
    same = [{"Caller": INJ, "CallerObjectId": INJ}, {"Caller": INJ.upper(), "CallerObjectId": INJ.upper()}]
    assert agent._cycle_source(_control({"OmittedOperations": same})) == EXERCISE
    mixed = [{"Caller": INJ, "CallerObjectId": INJ}, {"Caller": OTHER, "CallerObjectId": OTHER}]
    signal = _control({"OmittedOperations": mixed})
    assert agent._cycle_source(signal) == REAL
    assert agent._card_who(signal, False)["window"]["why"] == "several_callers"


def test_a_signal_from_inside_the_vm_keeps_its_window(env):
    """Syslog, Perf: no caller — judged by the window alone, as before WHO2 (docs/glorfindel.md)."""
    for window in (EXERCISE, REAL, UNKNOWN):
        _window(env, window)
        assert agent._cycle_source(_inside()) == window == agent._window_source(_inside())


def test_a_reader_that_fails_is_never_an_exercise(env, monkeypatch):
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    _window(env, EXERCISE)

    def boom(*a, **k):
        raise RuntimeError("unread")
    monkeypatch.setattr(caller_who, "of_card", boom)
    assert agent._cycle_source(_control({"Caller": INJ, "CallerObjectId": INJ})) == UNKNOWN


# ── The lot only tightens ─────────────────────────────────────────────────────────────────

_VARIABLES = {"unset": None, "set": INJ, "upper": INJ.upper(), "both": f"{ELSE} {INJ}",
              "malformed": f"{INJ},nope", "other": ELSE, "operator's": OPER}
_CALLERS = {
    "injector": {"Caller": INJ, "CallerObjectId": INJ},
    "injector, upper": {"Caller": INJ.upper(), "CallerObjectId": INJ.upper()},
    "injector in claims": {"CallerObjectId": INJ},
    "injector's app": {"CallerAppId": INJ},
    "operator": {"Caller": OPER, "CallerObjectId": OPER},
    "glorfindel": {"Caller": OWN, "CallerObjectId": OWN},
    "glorfindel's mark": {"Caller": INJ, "CallerObjectId": INJ, "GlorfindelIdentity": True},
    "another": {"Caller": OTHER, "CallerObjectId": OTHER},
    "a name": {"Caller": "someone@example.org"},
    "none": {},
    "several": {"Caller": INJ, "CallerObjectId": INJ, "Callers": 3},
    "summary, the injector": {"OmittedOperations": [{"CallerObjectId": INJ}, {"CallerObjectId": INJ}]},
    "summary, mixed": {"OmittedOperations": [{"CallerObjectId": INJ}, {"CallerObjectId": OTHER}]},
    "summary, one unnamed": {"OmittedOperations": [{"CallerObjectId": INJ}, {}]},
}
_KINDS = ("asset", "unattributed", "inside")
_WINDOWS = (EXERCISE, REAL, UNKNOWN)
# The cases an exercise stays one: the window said it, one caller, the injector by its ids, the list read.
_INJECTOR_CALLERS = {"injector", "injector, upper", "injector in claims", "injector's app", "summary, the injector"}
_INJECTOR_VARIABLES = {"set", "upper", "both"}


def _signal(kind, row):
    return _inside(row or None) if kind == "inside" else _control(row, attribution=kind)


@pytest.mark.parametrize("variable, caller, kind", list(itertools.product(_VARIABLES, _CALLERS, _KINDS)))
def test_every_window_caller_and_variable_an_exercise_was_one_before(env, variable, caller, kind):
    """The table of the fiche: window × caller × variable × plane. After WHO2 an exercise was one before
    (`_window_source`, B2's alone), on the same run; the only change is exercise → real; inside the VM,
    nothing changes; and the exact cases an exercise stays one."""
    if _VARIABLES[variable] is not None:
        env.setenv("EREGION_INJECTOR_OBJECT_ID", _VARIABLES[variable])
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    env.setenv("GLORFINDEL_OWN_CALLERS", OWN)
    for window in _WINDOWS:
        _window(env, window)
        signal = _signal(kind, _CALLERS[caller])
        before, after = agent._window_source(signal), agent._cycle_source(signal)
        if after[0] == "exercise":
            assert before == after
        assert after in (before, REAL)
        if kind == "inside":
            assert after == before
            continue
        expected = (window == EXERCISE and kind == "asset" and caller in _INJECTOR_CALLERS
                    and variable in _INJECTOR_VARIABLES)
        assert (after == EXERCISE) is expected, (variable, caller, kind, window, after)
        if before == EXERCISE and after == REAL:
            who = agent._card_who(signal, False)
            assert "not_by_injector" in who["marks"] and who["window"]["why"] in caller_who.WINDOW_WHY


# ── Every reader reads the same answer ────────────────────────────────────────────────────

def test_the_breaker_the_budget_and_the_queue_read_the_same_source(env):
    from glorfindel import action_breaker, decision_queue, model_budget
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    _window(env, EXERCISE)
    for row, source in (({"Caller": INJ, "CallerObjectId": INJ}, EXERCISE),
                        ({"Caller": OTHER, "CallerObjectId": OTHER}, REAL)):
        signal = _control(row)
        assert agent._cycle_source(signal) == source
        assert action_breaker.motif(signal)["source"] == source[0]
        assert model_budget._default_source(signal) == source
        assert decision_queue._source(signal) == source[0]


# ── T0I1 (#2039): the watch's line carries `who`, the T0's guard reads it ──────────────────────

@pytest.mark.parametrize("variable, caller, injector", [
    (INJ, INJ, True), (INJ, OTHER, False), (None, INJ, False)])
def test_the_watch_line_carries_who_and_the_t0_guard_reads_the_injectors_gesture(env, tmp_path, variable,
                                                                                   caller, injector):
    """The cycle's line (`_write_debug_record`) keeps WHO1's `who` of a control-plane decision: the T0's
    guard (analysis/containment.py `by_injector`) leaves out the injector's own Run Command — its
    preparation probe — and nothing else: another caller, or the injector's id unset, is a first sight."""
    import json

    from analysis import containment
    if variable:
        env.setenv("EREGION_INJECTOR_OBJECT_ID", variable)
    _window(env, REAL)
    env.chdir(tmp_path)
    signal = {**_control({"Caller": caller, "CallerObjectId": caller}), "event": "detection"}
    signal["context"] = {**signal["context"], "run_id": "watch-t0i1"}
    state = agent._control_plane_decision({"signal": signal})
    assert state["who"]["known"] == ("injector" if injector else "")
    agent._write_debug_record(state)
    (line,) = [json.loads(x) for x in (tmp_path / "runs" / "glorfindel" / "watch-t0i1_debug.jsonl")
               .read_text().splitlines()]
    assert line["who"] == state["who"]
    assert containment.by_injector(line) is injector
    seen = containment.view(line)["seen_at"]
    assert containment.first_sight([line], VM, seen - 60, seen + 60) == (None if injector else seen)


# ── WHO5 (#2079): which injector, on the card ─────────────────────────────────────────────

ENG = "a9999999-b999-c999-d999-e99999999999"       # the Stratus engine's object id, a placeholder
ENG_APP = "a1010101-b101-c101-d101-e10101010101"   # its application, a placeholder
_WHO4_KEYS = ("name", "read_in", "oid", "app", "ip", "at", "status", "marks", "known")


@pytest.fixture()
def lines(env):
    """Orodruin's line and the engine's, each its own ids; the operator and Glorfindel known too."""
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    env.setenv("EREGION_STRATUS_OBJECT_ID", ENG)
    env.setenv("EREGION_STRATUS_CLIENT_ID", ENG_APP)
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    env.setenv("GLORFINDEL_OWN_CALLERS", OWN)
    _window(env, REAL)
    return env


def _who(row):
    return agent._card_who(_control(row), False)


def test_the_card_names_orodruin_or_the_stratus_engine(lines):
    """M2355: `injector` the name of the injector's line — Orodruin by its object id, the engine by its object id,
    then by its application alone; `known` « injector » beside it, as before."""
    for row, name in (({"Caller": INJ, "CallerObjectId": INJ}, "Orodruin"),
                      ({"CallerObjectId": INJ.upper()}, "Orodruin"),
                      ({"Caller": ENG, "CallerObjectId": ENG}, "Stratus engine"),
                      ({"CallerAppId": ENG_APP.upper()}, "Stratus engine")):
        who = _who(row)
        assert (who["known"], who["injector"]) == ("injector", name), row
    assert tuple(who) == (*_WHO4_KEYS, "injector")
    summary = _who({"OmittedOperations": [{"CallerObjectId": ENG}, {"CallerObjectId": ENG.upper()}]})
    assert (summary["known"], summary["injector"]) == ("injector", "Stratus engine")


@pytest.mark.parametrize("row", [
    {"Caller": "ops@example.org", "CallerObjectId": OPER},
    {"Caller": OWN, "CallerObjectId": OWN},
    {"Caller": INJ, "CallerObjectId": INJ, "GlorfindelIdentity": True},
    {"Caller": OTHER, "CallerObjectId": OTHER},
    {"Caller": "someone@example.org"},
    {},
    {"Caller": INJ, "CallerObjectId": INJ, "Callers": 2},
    {"Caller": ENG, "CallerObjectId": ENG, "Callers": 3},
    {"OmittedOperations": [{"CallerObjectId": INJ}, {"CallerObjectId": ENG}]},
    {"OmittedOperations": [{"CallerObjectId": INJ}, {"CallerObjectId": OTHER}]},
], ids=["operator", "glorfindel", "glorfindel's mark", "unknown", "a name", "none", "several", "several, engine",
        "summary, two injectors", "summary, mixed"])
def test_no_injector_named_but_on_an_injectors_card(lines, row):
    """An operator, Glorfindel, an unknown caller, several callers: `injector` is "" — `known` is no injector."""
    who = _who(row)
    assert who["known"] != "injector" and who["injector"] == ""


def test_an_id_of_two_lists_is_never_named_an_injector(lines):
    """The graver reading wins (WHO2): an id the operator's list and an injector's both name is the operator's,
    never an injector's name beside it."""
    lines.setenv("EREGION_INJECTOR_OBJECT_ID", f"{INJ},{OPER},{OWN}")
    assert (_who({"CallerObjectId": OPER})["known"], _who({"CallerObjectId": OPER})["injector"]) == ("operator", "")
    assert (_who({"CallerObjectId": OWN})["known"], _who({"CallerObjectId": OWN})["injector"]) == ("glorfindel", "")


def test_the_name_comes_from_the_reading_that_gave_known_never_a_second(lines, monkeypatch):
    """M2356: one reading of the injectors' lines per card — a second, which could differ (the configuration read
    again between the two), never names the card's injector."""
    answers = iter([("Orodruin", "injector host"), ("Stratus engine", "dedicated-subscription injector")])
    calls = []

    def read(oid, app):
        calls.append((oid, app))
        return next(answers)
    monkeypatch.setattr(caller_who, "_injector", read)
    who = _who({"Caller": INJ, "CallerObjectId": INJ})
    assert (who["known"], who["injector"]) == ("injector", "Orodruin") and len(calls) == 1


@pytest.mark.parametrize("variable", list(_VARIABLES))
def test_the_rest_of_who_is_as_before_injector_only_added(env, variable):
    """Over every caller of the table: `who` but `injector` is WHO4's — its keys in their order, `known` the public
    reading's; `injector` the name of the injector's line exactly when `known` is « injector »."""
    if _VARIABLES[variable] is not None:
        env.setenv("EREGION_INJECTOR_OBJECT_ID", _VARIABLES[variable])
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    env.setenv("GLORFINDEL_OWN_CALLERS", OWN)
    _window(env, REAL)
    read = injector_identity.from_env()
    for caller, row in _CALLERS.items():
        who = _who(row)
        assert tuple(who) == (*_WHO4_KEYS, "injector"), caller
        made = read.of(who["oid"], who["app"])
        assert who["injector"] == (made[0] if who["known"] == "injector" else ""), caller


def test_display_only_the_decision_but_who_unchanged(lines, monkeypatch):
    """No mode, no guard, no action reads `injector`: the decision with the name or without it is the same but its
    `who`, and that `who` differs by its `injector` only; the signal never holds it."""
    signal = {**_control({"Caller": INJ, "CallerObjectId": INJ}), "event": "detection"}
    named = agent._control_plane_decision({"signal": signal})
    monkeypatch.setattr(caller_who, "_name", lambda k, made: "")
    plain = agent._control_plane_decision({"signal": signal})
    assert named["who"]["injector"] == "Orodruin" and plain["who"]["injector"] == ""
    assert {k: v for k, v in named.items() if k != "who"} == {k: v for k, v in plain.items() if k != "who"}
    assert {**named["who"], "injector": ""} == plain["who"]
    assert "injector" not in named["signal"]


# ── WHO6 (#2158): a principal that restores, named on the card ───────────────────────────

RST = "a9999999-b999-c999-d999-e99999999999"      # one of GLORFINDEL_RESTORE_PRINCIPALS (a placeholder)


def test_a_principal_that_restores_is_named_by_its_object_id(env):
    """M7091: GLORFINDEL_RESTORE_PRINCIPALS never read — the caller a bare id again, as on the bench of 21/12."""
    env.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{ELSE.upper()}, {RST.upper()}")
    assert caller_who.known((RST,), False, oid=f" {RST} ") == "restore"
    assert caller_who.named({}, {"Caller": RST, "CallerObjectId": RST}) == (
        f"a principal that restores (GLORFINDEL_RESTORE_PRINCIPALS, {RST})")
    assert agent._caller_said({}, {"CallerObjectId": RST}) == (
        f"a principal that restores (GLORFINDEL_RESTORE_PRINCIPALS, the object identity {RST} "
        "(read in Claims, Caller empty))")
    _window(env, REAL)
    who = agent._card_who(_control({"Caller": RST, "CallerObjectId": RST}), False)
    assert (who["known"], who["injector"], who["oid"], who["marks"]) == ("restore", "", RST, [])
    # Never by its application (SEC-H, as the neutralization): a user signed in through it is not it.
    assert caller_who.known((OTHER, RST), False, oid=OTHER, app=RST) == ""
    assert caller_who.known((RST,), False, oid="", app=RST) == ""
    # Lines that name several callers: no label, as `known`.
    assert caller_who.named({}, {"Caller": RST, "CallerObjectId": RST}, several=True) == RST


def test_the_reading_is_the_neutralizations(env, monkeypatch):
    """One reading of the variable: `recovery_watch.restore_principals`, the neutralization's — never a second
    parse that could differ."""
    from glorfindel import recovery_watch
    monkeypatch.setattr(recovery_watch, "restore_principals", lambda: frozenset({RST}))
    assert caller_who.known((RST,), False, oid=RST.upper()) == "restore"
    monkeypatch.setattr(recovery_watch, "restore_principals", lambda: frozenset())
    env.setenv("GLORFINDEL_RESTORE_PRINCIPALS", RST)
    assert caller_who.known((RST,), False, oid=RST) == ""


@pytest.mark.parametrize("raw", [None, "", " , "])
def test_the_variable_empty_or_absent_changes_nothing(env, raw):
    if raw is not None:
        env.setenv("GLORFINDEL_RESTORE_PRINCIPALS", raw)
    env.setenv("EREGION_INJECTOR_OBJECT_ID", INJ)
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    assert caller_who.known((RST,), False, oid=RST) == ""
    assert caller_who.named({}, {"Caller": RST, "CallerObjectId": RST}) == RST
    assert caller_who.known((OPER,), False, oid=OPER) == "operator"
    assert caller_who.known((INJ,), False, oid=INJ) == "injector"


def test_glorfindel_then_the_operator_then_the_restore(env):
    """M7093: the restore read before Glorfindel — the console's pair, in GLORFINDEL_SERVICE_PRINCIPALS and in the
    restore's list (docs/design/identites.md), said a principal that restores, not Glorfindel's identity."""
    env.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{OWN},{OPER},{RST}")
    env.setenv("GLORFINDEL_SERVICE_PRINCIPALS", OWN)
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    assert caller_who.known((OWN,), False, oid=OWN) == "glorfindel"
    assert caller_who.known((RST,), True, oid=RST) == "glorfindel"            # AL1's mark on the row
    assert caller_who.known((OPER,), False, oid=OPER) == "operator"
    assert caller_who.known((RST,), False, oid=RST) == "restore"
    assert caller_who.named({}, {"Caller": OWN, "CallerObjectId": OWN}) == f"Glorfindel (its own identity, {OWN})"


def test_a_principal_that_restores_and_is_listed_an_injector_is_never_an_exercise(env, tmp_path):
    """M7092: the injector read before the restore — an id both lists name made an exercise, and the T0's guard
    (analysis/containment.py `by_injector`, T0I1) took it for the injector's own gesture."""
    import json

    from analysis import containment
    env.setenv("GLORFINDEL_RESTORE_PRINCIPALS", RST)
    env.setenv("EREGION_INJECTOR_OBJECT_ID", f"{INJ} {RST}")
    assert caller_who.known((RST,), False, oid=RST) == "restore"
    assert caller_who.known((INJ,), False, oid=INJ) == "injector"
    _window(env, EXERCISE)
    signal = _control({"Caller": RST, "CallerObjectId": RST})
    assert agent._cycle_source(signal) == REAL
    who = agent._card_who(signal, False)
    assert who["known"] == "restore" and who["injector"] == ""
    assert "not_by_injector" in who["marks"] and who["window"]["why"] == "not_injector"
    _window(env, REAL)
    env.chdir(tmp_path)
    signal = {**signal, "event": "detection", "context": {**signal["context"], "run_id": "watch-who6"}}
    state = agent._control_plane_decision({"signal": signal})
    agent._write_debug_record(state)
    (line,) = [json.loads(x) for x in (tmp_path / "runs" / "glorfindel" / "watch-who6_debug.jsonl")
               .read_text().splitlines()]
    assert line["who"]["known"] == "restore" and containment.by_injector(line) is False


def test_display_only_the_restore_changes_no_decision(env):
    """No mode, no guard, no action reads `known`: the decision with the restore's list or without it is the same
    but its `who` and the phrase that names the caller; the signal never holds it."""
    _window(env, REAL)
    signal = {**_control({"Caller": RST, "CallerObjectId": RST}), "event": "detection"}
    plain = agent._control_plane_decision({"signal": signal})
    env.setenv("GLORFINDEL_RESTORE_PRINCIPALS", RST)
    named = agent._control_plane_decision({"signal": signal})
    assert named["who"]["known"] == "restore" and plain["who"]["known"] == ""
    assert {**named["who"], "known": ""} == plain["who"]
    said = f"a principal that restores (GLORFINDEL_RESTORE_PRINCIPALS, {RST})"
    differ = {k for k in named if named[k] != plain.get(k)}
    for k in differ - {"who"}:
        assert json_dumps(named[k]).replace(said, RST) == json_dumps(plain[k]), k
    assert "restore" not in json_dumps(named["signal"])


def json_dumps(value) -> str:
    import json
    return json.dumps(value, sort_keys=True, default=str)
