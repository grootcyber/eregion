"""WSUB1 (#2052): the watch reads the Stratus engine's window on its dedicated subscription, the caller checked.

What is held:
  - the configuration, read strictly from the watch's own (never from the window): the dedicated subscription
    unset or no GUID marks nothing; AZURE_SUBSCRIPTION_ID unset or malformed, EREGION_PROTECTED_SUBSCRIPTIONS
    malformed, nothing either; the dedicated one equal to the bench's or a protected one (N8), nothing, and
    the watch says it once;
  - a row of the control plane filed on no VM (`unattributed`, AL3) is an exercise only if all hold: its
    subscription (`_ResourceId`, `SubscriptionId`, lower case) is the dedicated one; a believed window of
    confinement `stratus-subscription`, its one target that subscription, a technique, is live at the row's
    time; the reader enrolls it (zone `bench`, `zone_allows`, the chain); the engine made it (its object id,
    else its application, one caller);
  - else real, and the card says why (`not_stratus_exercise`, `who.window`);
  - nothing marked before changes: an Orodruin window (a VM target) reads as before, the engine's identity
    never makes an exercise of it; a signal from inside a VM neither;
  - every reader reads the same answer (the breaker, the budget, the queue).
No Azure, no model: the windows are `eregion_core.exercise.load_windows`, set by each test. Placeholders only.
"""
from __future__ import annotations

import itertools
import logging
from datetime import datetime, timedelta, timezone

import pytest

from eregion_core import exercise
from glorfindel import agent, caller_who, engine_exercise, injector_identity

# Placeholders, never real ids.
DEDICATED = "a1111111-b111-c111-d111-e11111111111"
BENCH = "a2222222-b222-c222-d222-e22222222222"
IMLADRIS = "a3333333-b333-c333-d333-e33333333333"
ELSEWHERE = "a4444444-b444-c444-d444-e44444444444"
ENGINE_OID = "b5555555-c555-d555-e555-f55555555555"
ENGINE_APP = "b6666666-c666-d666-e666-f66666666666"
ORODRUIN = "b7777777-c777-d777-e777-f77777777777"
OTHER = "b8888888-c888-d888-e888-f88888888888"
OPER = "b9999999-c999-d999-e999-f99999999999"
RUN_OP = "MICROSOFT.COMPUTE/VIRTUALMACHINES/RUNCOMMAND/ACTION"

EXERCISE = ("exercise", "stratus-run")
REAL = ("real", "")


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _rid(sub, upper=False):
    rid = (f"/subscriptions/{sub}/resourceGroups/rg-engine/providers/Microsoft.Compute/"
           "virtualMachines/vm-engine")
    return rid.upper() if upper else rid


VM = _rid(BENCH).replace("rg-engine", "rg-bench").replace("vm-engine", "vm-a")


def _stratus_window(run="stratus-run", *, sub=DEDICATED, confinement=exercise.STRATUS_SUBSCRIPTION,
                    targets=None, kind="technique", start=None, **extra):
    start = start or _now() - timedelta(minutes=10)
    w = {"run_id": run, "injector": "annatar", "kind": kind, "experiment": "x",
         "targets": targets if targets is not None else [f"/subscriptions/{sub}"],
         "start": start.isoformat(), "end": None, "destructive": False,
         "expires": (start + timedelta(hours=2)).isoformat(), **extra}
    if confinement is not None:
        w["confinement"] = confinement
    return w


def _vm_window(run="orodruin-run", target=VM):
    start = _now() - timedelta(minutes=10)
    return {"run_id": run, "injector": "annatar", "kind": "technique", "experiment": "x",
            "targets": [target.lower()], "start": start.isoformat(), "end": None,
            "expires": (start + timedelta(hours=2)).isoformat()}


@pytest.fixture()
def env(monkeypatch):
    """The watch configured for the engine: its dedicated subscription, the bench's, Imladris's protected, the
    engine's two ids; Orodruin's id. Each test unsets what it does not want."""
    for name in ("EREGION_OPERATOR_OBJECT_ID", "GLORFINDEL_SERVICE_PRINCIPALS", "GLORFINDEL_OWN_CALLERS",
                 "AZURE_CLIENT_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", DEDICATED)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", BENCH)
    monkeypatch.setenv("EREGION_PROTECTED_SUBSCRIPTIONS", IMLADRIS)
    monkeypatch.setenv("EREGION_STRATUS_OBJECT_ID", ENGINE_OID)
    monkeypatch.setenv("EREGION_STRATUS_CLIENT_ID", ENGINE_APP)
    monkeypatch.setenv("EREGION_INJECTOR_OBJECT_ID", ORODRUIN)
    monkeypatch.setattr(engine_exercise, "_said", set())
    return monkeypatch


def _windows(monkeypatch, *windows):
    monkeypatch.setattr(exercise, "load_windows", lambda *a, **k: list(windows))


def _row(sub=DEDICATED, caller=ENGINE_OID, *, upper=False, at=None, **extra):
    row = {"OperationNameValue": RUN_OP, "_ResourceId": _rid(sub, upper),
           "TimeGenerated": (at or _now()).isoformat()}
    if caller:
        row.update(Caller=caller, CallerObjectId=caller)
    return {**row, **extra}


def _control(row, attribution="unattributed", resource_id=None, at=None):
    """A card of the control plane as the RulePoller sends it (AL1, AL3: filed on its group, no VM known)."""
    return {"resource_id": resource_id or _rid(DEDICATED).rsplit("/providers/", 1)[0],
            "timestamp": (at or _now()).isoformat(), "ttp": "T1651",
            "context": {"plane": "control", "attribution": attribution, "rule_name": "a-rule"},
            "raw_signal": {"detection_source": "azure_activity", "first_result_row": row}}


def _why(signal):
    who = agent._card_who(signal, False)
    return who.get("window", {}).get("why", ""), who["marks"]


# ── A. The configuration ──────────────────────────────────────────────────────────────────

def test_the_dedicated_subscription_read_in_lower_case(env):
    env.setenv("EREGION_STRATUS_SUBSCRIPTION", f" {DEDICATED.upper()} ")
    assert engine_exercise.config() == engine_exercise.Config(subscription=DEDICATED, refusal="")


@pytest.mark.parametrize("name, value, refusal", [
    ("EREGION_STRATUS_SUBSCRIPTION", None, engine_exercise.STRATUS_UNSET),
    ("EREGION_STRATUS_SUBSCRIPTION", "  ", engine_exercise.STRATUS_UNSET),
    ("EREGION_STRATUS_SUBSCRIPTION", "not-a-subscription", engine_exercise.STRATUS_UNREADABLE),
    ("EREGION_STRATUS_SUBSCRIPTION", f"{DEDICATED},{ELSEWHERE}", engine_exercise.STRATUS_UNREADABLE),
    ("AZURE_SUBSCRIPTION_ID", None, engine_exercise.PROTECTED_UNREADABLE),
    ("AZURE_SUBSCRIPTION_ID", "bench", engine_exercise.PROTECTED_UNREADABLE),
    ("EREGION_PROTECTED_SUBSCRIPTIONS", f"{IMLADRIS},typo", engine_exercise.PROTECTED_UNREADABLE),
    ("EREGION_STRATUS_SUBSCRIPTION", BENCH.upper(), engine_exercise.STRATUS_FORBIDDEN),
    ("EREGION_PROTECTED_SUBSCRIPTIONS", f"{ELSEWHERE} {DEDICATED.upper()}", engine_exercise.STRATUS_FORBIDDEN),
])
def test_the_configuration_refused_marks_nothing(env, name, value, refusal):
    """A0: the unknown is real — unset, no GUID, the forbidden ones unknown, or one of them (N8)."""
    if value is None:
        env.delenv(name, raising=False)
    else:
        env.setenv(name, value)
    assert engine_exercise.config().refusal == refusal
    sub = BENCH if refusal == engine_exercise.STRATUS_FORBIDDEN and name == "EREGION_STRATUS_SUBSCRIPTION" \
        else DEDICATED
    _windows(env, _stratus_window(sub=sub))
    signal = _control(_row(sub))
    assert agent._cycle_source(signal) == REAL
    assert _why(signal) == (refusal, ["not_stratus_exercise"])


def test_n8_the_bench_named_by_a_window_is_never_marked(env, caplog):
    """Without N8, a window naming the bench's subscription would mark every row of it for 2 h 15: refused
    whole, said once in the watch's log."""
    env.setenv("EREGION_STRATUS_SUBSCRIPTION", BENCH)
    _windows(env, _stratus_window(sub=BENCH))
    with caplog.at_level(logging.WARNING, logger="glorfindel.engine_exercise"):
        for _ in range(3):
            assert agent._cycle_source(_control(_row(BENCH))) == REAL
    said = [r for r in caplog.records if engine_exercise.STRATUS_FORBIDDEN in r.getMessage()]
    assert len(said) == 1 and BENCH not in said[0].getMessage()


def test_the_engine_line_reads_its_object_id_and_its_application_each_on_its_own(env):
    read = injector_identity.from_env()
    named = ("Stratus engine", "dedicated-subscription injector")
    assert read.of(ENGINE_OID.upper()) == read.of("", ENGINE_APP) == named
    assert read.of(ORODRUIN) == ("Orodruin", "injector host")
    # The object id names the caller: a user's token through the engine's application is the user's.
    assert read.of(OTHER, ENGINE_APP) is None
    env.setenv("EREGION_STRATUS_CLIENT_ID", "typo")
    read = injector_identity.from_env()
    assert read.refusal_of("Stratus engine") == "engine_unreadable" and read.of(ENGINE_OID) is None
    # Orodruin's line is read as before, whatever the engine's says.
    assert read.refusal_of("Orodruin") == "" and read.of(ORODRUIN) == ("Orodruin", "injector host")
    env.delenv("EREGION_STRATUS_CLIENT_ID")
    env.delenv("EREGION_STRATUS_OBJECT_ID")
    assert injector_identity.from_env().refusal_of("Stratus engine") == "engine_unset"


def test_an_id_on_two_lines_is_no_ones(env):
    env.setenv("EREGION_STRATUS_OBJECT_ID", ORODRUIN)
    read = injector_identity.from_env()
    assert read.of(ORODRUIN) is None and read.of("", ENGINE_APP) is not None


def test_the_card_names_the_engine(env):
    assert caller_who.named({}, {"Caller": ENGINE_OID, "CallerObjectId": ENGINE_OID}) == (
        f"Stratus engine (dedicated-subscription injector, {ENGINE_OID})")


# ── N4: the reader's enrollment of the subscription ───────────────────────────────────────

def test_the_reader_enrolls_the_dedicated_subscription_alone_zone_bench():
    enrolled = engine_exercise.Enrollment(DEDICATED.upper())
    path = f"/subscriptions/{DEDICATED}"
    assert enrolled(path) and enrolled(path.upper()) and enrolled.zone(path) == "bench"
    assert enrolled.perimeter(path) == ""
    for other in (f"/subscriptions/{BENCH}", _rid(DEDICATED), "", f"{path}/"):
        assert not enrolled(other) and enrolled.perimeter(other) and enrolled.zone(other) == ""
        assert not exercise.zone_allows(_stratus_window(), other, enrolled)
    assert exercise.zone_allows(_stratus_window(), path, enrolled)
    assert not engine_exercise.Enrollment("not-a-guid")(path)


# ── B. Every condition, or real ───────────────────────────────────────────────────────────

def test_the_engines_operation_in_its_window_is_an_exercise(env):
    _windows(env, _stratus_window())
    for row in (_row(), _row(upper=True), _row(caller=None, CallerObjectId=ENGINE_OID),
                _row(caller=None, CallerAppId=ENGINE_APP.upper()),
                _row(SubscriptionId=DEDICATED.upper())):
        signal = _control(row)
        assert agent._cycle_source(signal) == EXERCISE, row
        who = agent._card_who(signal, False)
        assert who["known"] == "injector" and "window" not in who


@pytest.mark.parametrize("row, why", [
    (_row(caller=OTHER), "not_engine"),
    (_row(caller=ORODRUIN), "not_engine"),
    (_row(caller=None), "no_caller"),
    (_row(Callers=2), "several_callers"),
    (_row(caller=OPER), "not_engine"),
])
def test_another_caller_in_the_engines_window_is_real_and_said(env, row, why):
    env.setenv("EREGION_OPERATOR_OBJECT_ID", OPER)
    _windows(env, _stratus_window())
    signal = _control(row)
    assert agent._cycle_source(signal) == REAL
    assert _why(signal) == (why, ["not_stratus_exercise"] if why != "several_callers"
                            else ["several_callers", "not_stratus_exercise"])


@pytest.mark.parametrize("unset, why", [
    (("EREGION_STRATUS_OBJECT_ID", "EREGION_STRATUS_CLIENT_ID"), "engine_unset"),
])
def test_the_engine_unknown_is_real(env, unset, why):
    for name in unset:
        env.delenv(name)
    _windows(env, _stratus_window())
    assert agent._cycle_source(_control(_row())) == REAL
    assert _why(_control(_row()))[0] == why
    env.setenv("EREGION_STRATUS_OBJECT_ID", f"{ENGINE_OID},typo")
    assert agent._cycle_source(_control(_row())) == REAL
    assert _why(_control(_row()))[0] == "engine_unreadable"


@pytest.mark.parametrize("window, why", [
    (_stratus_window(confinement=None), "window_not_stratus"),
    (_stratus_window(confinement="subscription"), "window_not_stratus"),
    (_stratus_window(targets=[f"/subscriptions/{DEDICATED}", VM.lower()]), "window_not_stratus"),
    (_stratus_window(kind="fault"), "window_not_stratus"),
])
def test_a_window_on_the_subscription_not_the_engines_is_real(env, window, why):
    _windows(env, window)
    signal = _control(_row())
    assert agent._cycle_source(signal) == REAL and _why(signal) == (why, ["not_stratus_exercise"])


def test_a_window_on_another_subscription_marks_nothing_here(env):
    _windows(env, _stratus_window(sub=ELSEWHERE))
    assert agent._cycle_source(_control(_row())) == REAL and _why(_control(_row())) == ("", [])
    # The row in that other subscription: not the dedicated one, said.
    signal = _control(_row(ELSEWHERE))
    assert agent._cycle_source(signal) == REAL
    assert _why(signal)[0] == "not_the_dedicated_subscription"


def test_a_row_whose_ids_disagree_on_the_subscription_is_real(env):
    _windows(env, _stratus_window())
    for row in (_row(SubscriptionId=ELSEWHERE), _row(ResourceId=_rid(ELSEWHERE)), {"Caller": ENGINE_OID},
                {**_row(), "_ResourceId": "/providers/Microsoft.Foo/bar"}):
        assert agent._cycle_source(_control(row)) == REAL, row


def test_the_window_unbelieved_or_refused_by_its_reader_marks_nothing(env):
    for window in (_stratus_window(refusal="the console refused it"),
                   _stratus_window(run="../x"),
                   _stratus_window(start=_now() + timedelta(hours=1))):
        _windows(env, window)
        assert agent._cycle_source(_control(_row())) == REAL
        assert _why(_control(_row())) == ("", [])


def test_the_row_read_at_its_own_time(env):
    """`live` at the row's TimeGenerated, never the poller's: a row of before the window is real though the
    poller read it in; one inside it, read late (past its grace), an exercise."""
    start = _now() - timedelta(hours=1)
    window = _stratus_window(start=start, end=(start + timedelta(minutes=10)).isoformat())
    _windows(env, window)
    assert agent._cycle_source(_control(_row(at=start - timedelta(minutes=5)))) == REAL
    assert agent._cycle_source(_control(_row(at=start + timedelta(minutes=5)))) == EXERCISE
    late = _control(_row(at=start + timedelta(minutes=5)), at=_now())
    assert agent._cycle_source(late) == EXERCISE
    unread = _row(at=start + timedelta(minutes=5))
    unread["TimeGenerated"] = "Exceptions"
    assert agent._cycle_source(_control(unread)) == REAL      # the poller's time, past the grace


def test_the_chain_bounds_the_engines_windows_too(env):
    """The reader's own guard (`covering_runs`: the chain, SEC-A1): windows chained past CHAIN_MAX_S mark the
    subscription no more."""
    now = _now()
    ws = [_stratus_window(run=f"r{i}", start=now - timedelta(hours=2 * i, minutes=10))
          for i in range(0, 7)]
    _windows(env, *ws)
    signal = _control(_row())
    assert agent._cycle_source(signal) == REAL and _why(signal)[0] == "window_refused_by_reader"


def test_a_summary_card_is_an_exercise_only_when_every_operation_is(env):
    _windows(env, _stratus_window())
    op = {"_ResourceId": _rid(DEDICATED), "CallerObjectId": ENGINE_OID, "TimeGenerated": _now().isoformat()}
    summary = {"OperationNameValue": RUN_OP, "_ResourceId": _rid(DEDICATED), "OmittedOperations": [op, op]}
    assert agent._cycle_source(_control(summary)) == EXERCISE
    elsewhere = {**op, "_ResourceId": _rid(ELSEWHERE)}
    assert agent._cycle_source(_control({**summary, "OmittedOperations": [op, elsewhere]})) == REAL
    other = {**op, "CallerObjectId": OTHER}
    assert agent._cycle_source(_control({**summary, "OmittedOperations": [op, other]})) == REAL
    # WSUB1b: another operation's hour is read too — one of before the window leaves the card real.
    before = {**op, "TimeGenerated": (_now() - timedelta(hours=1)).isoformat()}
    assert agent._cycle_source(_control({**summary, "OmittedOperations": [op, before]})) == REAL


# ── Nothing marked before changes ─────────────────────────────────────────────────────────

def _rowcall(caller):
    return {"OperationNameValue": RUN_OP, "_ResourceId": VM, "Caller": caller, "CallerObjectId": caller}


def test_an_orodruin_window_reads_as_before_and_the_engine_never_makes_it_an_exercise(env):
    _windows(env, _vm_window())
    env.setattr(exercise, "is_enrolled", lambda rid: True)
    on_vm = {"resource_id": VM, "timestamp": _now().isoformat(), "ttp": "T1651",
             "context": {"plane": "control", "attribution": "asset", "rule_name": "a-rule"},
             "raw_signal": {"detection_source": "azure_activity"}}
    by = {c: {**on_vm, "raw_signal": {**on_vm["raw_signal"], "first_result_row": _rowcall(c)}}
          for c in (ORODRUIN, ENGINE_OID, OTHER)}
    assert agent._cycle_source(by[ORODRUIN]) == ("exercise", "orodruin-run")
    for c in (ENGINE_OID, OTHER):
        assert agent._cycle_source(by[c]) == REAL
        who = agent._card_who(by[c], False)
        assert who["marks"] == ["not_by_injector"] and who["window"]["why"] == "not_injector"
    # The engine's window names no VM: a row on a VM of the bench is not read by it.
    _windows(env, _stratus_window(sub=BENCH))
    assert agent._cycle_source(by[ORODRUIN]) == REAL


_CONFIGS = {
    "today": {},
    "engine": {"EREGION_STRATUS_SUBSCRIPTION": DEDICATED, "EREGION_STRATUS_OBJECT_ID": ENGINE_OID,
               "EREGION_STRATUS_CLIENT_ID": ENGINE_APP},
    "engine, no ids": {"EREGION_STRATUS_SUBSCRIPTION": DEDICATED},
    "engine on the bench": {"EREGION_STRATUS_SUBSCRIPTION": BENCH, "EREGION_STRATUS_OBJECT_ID": ENGINE_OID},
    "engine, typo": {"EREGION_STRATUS_SUBSCRIPTION": "typo", "EREGION_STRATUS_OBJECT_ID": ENGINE_OID},
}
_WINDOW_KINDS = {
    "none": lambda: [],
    "orodruin's": lambda: [_vm_window()],
    "stratus, dedicated": lambda: [_stratus_window()],
    "stratus, bench": lambda: [_stratus_window(sub=BENCH)],
    "no confinement": lambda: [_stratus_window(confinement=None)],
    "both": lambda: [_vm_window(), _stratus_window()],
}
_ROW_CALLERS = {"engine": ENGINE_OID, "engine's app": None, "orodruin": ORODRUIN, "another": OTHER, "none": ""}
_SUBS = {"dedicated": DEDICATED, "dedicated, upper": DEDICATED.upper(), "bench": BENCH, "elsewhere": ELSEWHERE}
_KINDS = ("unattributed", "asset", "inside")


def _signal_of(kind, sub, caller):
    if kind == "inside":
        return {"resource_id": VM, "timestamp": _now().isoformat(), "ttp": "T1486", "context": {},
                "raw_signal": {"detection_source": "azure_monitor",
                               "first_result_row": {"Computer": "vm-a", "SyslogMessage": "x"}}}
    row = {"OperationNameValue": RUN_OP, "TimeGenerated": _now().isoformat(),
           "_ResourceId": VM if kind == "asset" else _rid(sub.lower(), upper=sub.isupper())}
    if caller is None:
        row["CallerAppId"] = ENGINE_APP
    elif caller:
        row.update(Caller=caller, CallerObjectId=caller)
    return _control(row, attribution=kind, resource_id=VM if kind == "asset" else None)


@pytest.mark.parametrize("config, windows, caller, sub, kind",
                         list(itertools.product(_CONFIGS, _WINDOW_KINDS, _ROW_CALLERS, _SUBS, _KINDS)))
def test_window_confinement_subscription_caller_and_variables(env, monkeypatch, config, windows, caller, sub,
                                                              kind):
    """The table of the fiche. An exercise exactly when: the engine configured (a GUID, not the bench's), its
    window on the dedicated subscription, a row filed on no VM there, made by the engine. Everything else as
    before WSUB1: an Orodruin window on a VM (Orodruin's operation only), inside a VM by its window alone; and
    every row filed on no VM real, as before, but on the engine's path."""
    for name in ("EREGION_STRATUS_SUBSCRIPTION", "EREGION_STRATUS_OBJECT_ID", "EREGION_STRATUS_CLIENT_ID"):
        env.delenv(name, raising=False)
    for name, value in _CONFIGS[config].items():
        env.setenv(name, value)
    monkeypatch.setattr(exercise, "is_enrolled", lambda rid: True)
    _windows(env, *_WINDOW_KINDS[windows]())
    signal = _signal_of(kind, _SUBS[sub], _ROW_CALLERS[caller])
    got = agent._cycle_source(signal)
    engine_ok = config == "engine" and caller in ("engine", "engine's app")
    if kind == "unattributed":
        expected = ("exercise", "stratus-run") if (
            engine_ok and windows in ("stratus, dedicated", "both") and sub.startswith("dedicated")) else REAL
    elif kind == "asset":
        expected = ("exercise", "orodruin-run") if (
            windows in ("orodruin's", "both") and caller == "orodruin") else REAL
    else:
        expected = ("exercise", "orodruin-run") if windows in ("orodruin's", "both") else REAL
    assert got == expected, (config, windows, caller, sub, kind, got)
    # It only tightens: an exercise is one its window gave (`_window_source`), on the same run.
    if got[0] == "exercise":
        assert tuple(agent._window_source(signal)) == got
    if config == "today" and kind == "unattributed":
        assert got == REAL           # as before WSUB1: a row filed on no VM, real


# ── Every reader reads the same answer ────────────────────────────────────────────────────

def test_the_breaker_the_budget_and_the_queue_read_the_same_source(env):
    from glorfindel import action_breaker, decision_queue, model_budget
    _windows(env, _stratus_window())
    for row, source in ((_row(), EXERCISE), (_row(caller=OTHER), REAL), (_row(ELSEWHERE), REAL)):
        signal = _control(row)
        assert agent._cycle_source(signal) == source
        assert action_breaker.motif(signal)["source"] == source[0]
        assert model_budget._default_source(signal) == source
        assert decision_queue._source(signal) == source[0]


def test_a_reader_that_fails_is_never_an_exercise(env):
    def boom(*a, **k):
        raise RuntimeError("unread")
    env.setattr(exercise, "load_windows", boom)
    assert agent._cycle_source(_control(_row())) == ("unknown", "")


# ── WSUB1b (#2056): a refused configuration said at the watch's start ─────────────────────

_SAID = "the Stratus engine's window marks nothing"


def _start_the_watch(monkeypatch, order: list):
    """Watch.start run whole, every part of it a stand-in but the engine's read: what the start says of it,
    in its order — `order` gets "agent" when the agent is made (the first of the slow parts). In dry run, as every
    test (WSUB1c): the parts it changes are stand-ins, the order proved is the same."""
    from unittest.mock import MagicMock

    from glorfindel.enquiry import interrupteur
    from glorfindel.watch import loop
    for name in ("_startup", "_beat", "_config_tasks", "_networks", "_rules", "_lift_note", "Dispatcher",
                 "RunsChannel", "Housekeeping", "Heartbeat", "Rules"):
        monkeypatch.setattr(loop, name, MagicMock())
    monkeypatch.setattr(agent, "GlorfindelAgent", lambda **k: order.append("agent") or MagicMock())
    monkeypatch.setattr(interrupteur, "refuser", lambda console: None)
    monkeypatch.setattr(loop.Watch, "_start_services", staticmethod(lambda: None))
    monkeypatch.setattr(loop.Watch, "_first_pass", lambda self: None)
    loop.Watch("runs", dry_run=True, model="m", memory_path=None, interval=0, rules_file=None,
               mode_override=None, console=MagicMock(), show_signal=None, show_decision=None).start()


class _Order(logging.Handler):
    def __init__(self, order):
        super().__init__(logging.WARNING)
        self.order = order

    def emit(self, record):
        self.order.append(record.getMessage())


@pytest.fixture()
def started(env, caplog):
    """Start the watch, then return what its log said of the engine, in order with the agent's making."""
    order: list = []
    handler = _Order(order)
    logging.getLogger("glorfindel.engine_exercise").addHandler(handler)

    def start():
        with caplog.at_level(logging.WARNING, logger="glorfindel.engine_exercise"):
            _start_the_watch(env, order)
        return order
    yield start
    logging.getLogger("glorfindel.engine_exercise").removeHandler(handler)


@pytest.mark.parametrize("name, value, refusal", [
    ("EREGION_STRATUS_SUBSCRIPTION", "not-a-subscription", engine_exercise.STRATUS_UNREADABLE),
    ("EREGION_STRATUS_SUBSCRIPTION", BENCH, engine_exercise.STRATUS_FORBIDDEN),
    ("EREGION_STRATUS_SUBSCRIPTION", IMLADRIS.upper(), engine_exercise.STRATUS_FORBIDDEN),
    ("EREGION_PROTECTED_SUBSCRIPTIONS", f"{IMLADRIS},typo", engine_exercise.PROTECTED_UNREADABLE),
    ("AZURE_SUBSCRIPTION_ID", None, engine_exercise.PROTECTED_UNREADABLE),
])
def test_a_refused_configuration_is_said_at_the_start_without_a_signal_once(env, started, name, value,
                                                                             refusal):
    """The modop's check (`docker compose logs watch | grep -c …` gives 0) holds from the start: a refused
    configuration is in the log before the first signal — before the agent is even made — said once, even
    when a signal follows, and never its value."""
    if value is None:
        env.delenv(name, raising=False)
    else:
        env.setenv(name, value)
    order = started()
    said = [m for m in order if _SAID in m]
    assert len(said) == 1 and refusal in said[0]
    assert order.index(said[0]) < order.index("agent")
    for secret in (BENCH, IMLADRIS, IMLADRIS.upper(), "not-a-subscription", "typo"):
        assert secret not in said[0]
    # A signal follows, in the engine's window: read now, real, the line not said again.
    _windows(env, _stratus_window(sub=BENCH if refusal == engine_exercise.STRATUS_FORBIDDEN and value == BENCH
                                  else DEDICATED))
    signal = _control(_row(BENCH if value == BENCH else DEDICATED))
    assert agent._cycle_source(signal) == REAL and _why(signal)[0] == refusal
    assert len([m for m in order if _SAID in m]) == 1


@pytest.mark.parametrize("unset", [True, False])
def test_a_configuration_unset_or_read_says_nothing_at_the_start(env, started, unset):
    if unset:
        env.delenv("EREGION_STRATUS_SUBSCRIPTION")
    order = started()
    assert order == ["agent"]


def test_the_start_read_that_fails_is_said_by_its_kind_and_the_watch_starts(env, started):
    """Never the start stopped by this read: an error is said (its kind, never its text, which may hold a
    value), the watch starts, and nothing is marked — a signal's read that fails is `unknown`."""
    def boom(env=None):
        raise RuntimeError(f"unreadable {DEDICATED}")
    env.setattr(engine_exercise, "config", boom)
    order = started()
    said = [m for m in order if _SAID in m]
    assert order[-1] == "agent" and len(said) == 1
    assert engine_exercise.UNREAD_AT_START in said[0] and "RuntimeError" in said[0] and DEDICATED not in said[0]
    _windows(env, _stratus_window())
    assert agent._cycle_source(_control(_row()))[0] != "exercise"


# ── WSUB1c (#2061): saying the start's error never stops the watch, nor hides what it says ─────────────

def _saying_fails(env, raised: BaseException, *, log_fails: bool = False):
    """The configuration refused (the bench's subscription as the dedicated one) and `_say` that fails saying it —
    the value in its error's text —, then `raised` when the start says that error; with `log_fails`, the log
    itself fails too."""
    env.setenv("EREGION_STRATUS_SUBSCRIPTION", BENCH)

    def broken(refusal, value):
        raise raised if refusal == engine_exercise.UNREAD_AT_START else RuntimeError(f"cannot say {BENCH}")
    env.setattr(engine_exercise, "_say", broken)
    if log_fails:
        from unittest.mock import MagicMock
        env.setattr(engine_exercise, "logger", MagicMock(warning=MagicMock(side_effect=OSError("log full"))))


def test_saying_the_start_s_error_that_fails_is_said_plain_and_the_watch_starts(env, started):
    """`_say` raising never reaches Watch.start: the watch starts, and the line is still said, once — the
    error's kind, never its text nor the value."""
    _saying_fails(env, LookupError(f"cannot say {BENCH} either"))
    order = started()
    said = [m for m in order if _SAID in m]
    assert order[-1] == "agent" and len(said) == 1 and order.index(said[0]) < order.index("agent")
    assert engine_exercise.UNREAD_AT_START in said[0] and "RuntimeError" in said[0]
    assert BENCH not in said[0] and "cannot say" not in said[0]


def test_the_log_that_fails_too_never_stops_the_watch(env, started):
    _saying_fails(env, RuntimeError("cannot say"), log_fails=True)
    assert started() == ["agent"]


def test_a_ctrl_c_while_saying_the_start_s_error_is_never_caught(env, started):
    """Only `Exception`: a Ctrl+C during the start stops it, as ever."""
    _saying_fails(env, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        started()


def test_the_configuration_read_at_the_start_is_never_frozen(env, started):
    """Each signal reads what the environment holds (a restart is the only way it changes): read at the start,
    then changed, the signal reads the change."""
    _windows(env, _stratus_window())
    assert started() == ["agent"]
    assert agent._cycle_source(_control(_row())) == EXERCISE
    env.setenv("EREGION_PROTECTED_SUBSCRIPTIONS", DEDICATED)
    assert agent._cycle_source(_control(_row())) == REAL
    assert _why(_control(_row()))[0] == engine_exercise.STRATUS_FORBIDDEN


def test_the_start_reads_the_engine_s_configuration_once_right_after_its_logs():
    import inspect

    from glorfindel.watch import loop
    src = inspect.getsource(loop.Watch.start)
    assert src.count("_engine_exercise.say_at_start()") == 1
    assert src.index("_setup_logging()") < src.index("say_at_start()") < src.index("GlorfindelAgent(")
    assert "say_at_start" not in inspect.getsource(loop.Watch).replace(src, "")
