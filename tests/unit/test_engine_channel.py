"""CHN1 (#2077): the return channel and the console tie to the Stratus engine's run the detections of its
dedicated subscription — as the watch marked them, never by the tags, never by a window alone.

What is held:
  - the channel signs for its run a detection of the control plane filed on no VM (`unattributed`, AL3) that
    the watch read as the engine's exercise (glorfindel/engine_exercise.py ``signed_run``: the dedicated
    subscription, the engine's window, the reader's enrollment, the engine as the caller — what its card says),
    filed on the window's one target (``/subscriptions/<id>``), covered by the heartbeat; never the same
    detection the watch read `real`, whatever its `why`; never one of the data plane anchored on a VM; a VM's
    detection as before;
  - the channel holds what it is given against the run's window (``_engine_window``): a run passed for a VM's
    window, a window forged on the subscription without its confinement, refused, a fault: nothing signed;
  - the console's three views (the Runs, ``board.cycles_by_run``; the follow, ``follow._first_own``; the
    indicators, ``indicators.decision_of``) attach to its run a card the watch marked, its window the engine's
    and its subscription enrolled as the watch reads it; a card on a VM as before; a card said real, never.
No Azure, no model, no network: the windows are set by each test, the channel is a fake container
(tests/unit/fake_container.py), the key a fixed seed. Placeholders only. Mutants: scripts/mutants/CHN1.py.
"""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from eregion_console import board, follow
from eregion_console import indicators as ind
from eregion_core import exercise, runs_layout, watch_key
from eregion_core import watch_channel as wc
from glorfindel import agent, engine_exercise
from tests.unit import test_engine_exercise as ee
from tests.unit.fake_container import CRED, FakeContainer

URL = "https://exampleaccount.blob.core.windows.net/watch"
WATCH = watch_key.Signer(bytes(range(32)))            # the watch's key, a fixed seed
RUN = "stratus-run"
SUB = f"/subscriptions/{ee.DEDICATED}"
SID = "rule-t1651-v1-ab12cd34"
REAL = ("real", "")


@pytest.fixture()
def env(monkeypatch):
    """The watch configured for the engine, as tests/unit/test_engine_exercise.py's ``env``."""
    for name in ("EREGION_OPERATOR_OBJECT_ID", "GLORFINDEL_SERVICE_PRINCIPALS", "GLORFINDEL_OWN_CALLERS",
                 "AZURE_CLIENT_ID", wc.CHANNEL_ENV):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", ee.DEDICATED)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", ee.BENCH)
    monkeypatch.setenv("EREGION_PROTECTED_SUBSCRIPTIONS", ee.IMLADRIS)
    monkeypatch.setenv("EREGION_STRATUS_OBJECT_ID", ee.ENGINE_OID)
    monkeypatch.setenv("EREGION_STRATUS_CLIENT_ID", ee.ENGINE_APP)
    monkeypatch.setenv("EREGION_INJECTOR_OBJECT_ID", ee.ORODRUIN)
    monkeypatch.setattr(engine_exercise, "_said", set())
    return monkeypatch


def _detection(row=None, *, attribution="unattributed", sid=SID, at=None) -> dict:
    """What the RulePoller dispatches for a row of the control plane (AL1, AL3)."""
    return {**ee._control(row or ee._row(), attribution=attribution, at=at), "event": "detection",
            "signal_id": sid}


def _vm_detection(*, attribution="asset", sid="rule-vm-1", **row) -> dict:
    """A detection inside a VM (the data plane): `asset`, or `unattributed` anchored on an arbitrary VM."""
    return {"resource_id": ee.VM, "timestamp": ee._now().isoformat(), "ttp": "T1486", "event": "detection",
            "signal_id": sid, "context": {"plane": "data", "attribution": attribution, "rule_name": "r"},
            "raw_signal": {"first_result_row": {"Computer": "vm-a", **row}}}


def _published(env, signal, *windows, engine_run=None) -> FakeContainer:
    """The watch notes one detection as its dispatcher does (glorfindel/watch/dispatch.py), then ticks."""
    ee._windows(env, *windows)
    c = FakeContainer(URL)
    pub = wc.Publisher(URL, credential=CRED, put=c.put, signer=WATCH, windows=lambda: list(windows),
                       now=ee._now() - timedelta(hours=1))
    pub.note(signal, engine_run=engine_exercise.signed_run(signal) if engine_run is None else engine_run)
    pub.tick(now=ee._now())
    return c


def _delivered(c: FakeContainer) -> dict[str, dict]:
    return {n: json.loads(c.body(n)) for n in c.blobs if n.startswith(f"{wc.DETECTIONS}/")}


def _covers(c: FakeContainer) -> dict:
    return json.loads(c.body(wc.HEARTBEAT))[wc.COVERS]


# ── The channel ──────────────────────────────────────────────────────────────────────────

def test_the_engines_detection_is_signed_for_its_run_on_its_subscription(env):
    signal = _detection()
    c = _published(env, signal, ee._stratus_window())
    assert agent._cycle_source(signal) == ("exercise", RUN)          # what its card says
    [(name, body)] = _delivered(c).items()
    assert name == f"{wc.DETECTIONS}/{RUN}/{SID}.json"
    assert body["resource_id"] == SUB and body["exercise_run"] == RUN and body["ttp"] == "T1651"
    assert wc.ENGINE_RUN not in body                                  # the watch's note, never signed
    assert watch_key.detection_refusal(body, WATCH.public, run_id=RUN, signal_id=SID) == ""
    assert _covers(c) == {RUN: [SID]}


def test_a_row_of_the_window_read_late_is_signed_still(env):
    """The row's own time, as its card (WSUB1b): read past the window's grace, still the engine's exercise."""
    start = ee._now() - timedelta(hours=1)
    window = ee._stratus_window(start=start, end=(start + timedelta(minutes=10)).isoformat())
    late = _detection(ee._row(at=start + timedelta(minutes=5)), at=ee._now())
    assert list(_delivered(_published(env, late, window))) == [f"{wc.DETECTIONS}/{RUN}/{SID}.json"]


def test_the_engines_run_is_the_one_its_card_names(env):
    env.setattr(engine_exercise, "_said", set())
    ee._windows(env, ee._stratus_window())
    assert engine_exercise.signed_run(_detection()) == RUN
    assert engine_exercise.signed_run(_detection(attribution="asset")) == ""
    assert engine_exercise.signed_run({"context": None}) == ""                # never raises


def _unset(env):
    env.delenv("EREGION_STRATUS_SUBSCRIPTION")
    return _detection(), [ee._stratus_window()]


def _unreadable(env):
    env.setenv("EREGION_STRATUS_SUBSCRIPTION", "not-a-subscription")
    return _detection(), [ee._stratus_window()]


def _forbidden(env):
    env.setenv("EREGION_STRATUS_SUBSCRIPTION", ee.BENCH)
    return _detection(ee._row(ee.BENCH)), [ee._stratus_window(sub=ee.BENCH)]


def _not_dedicated(env):
    return _detection(ee._row(ee.ELSEWHERE)), [ee._stratus_window()]


def _window_elsewhere(env):
    """The engine's window on a subscription that is not the dedicated one: never the engine's exercise."""
    return _detection(ee._row(ee.ELSEWHERE)), [ee._stratus_window(sub=ee.ELSEWHERE)]


def _no_confinement(env):
    return _detection(), [ee._stratus_window(confinement=None)]


def _a_fault(env):
    return _detection(), [ee._stratus_window(kind="fault")]


def _another_caller(env):
    return _detection(ee._row(caller=ee.OTHER)), [ee._stratus_window()]


def _orodruin_calls(env):
    return _detection(ee._row(caller=ee.ORODRUIN)), [ee._stratus_window()]


def _no_caller(env):
    return _detection(ee._row(caller=None)), [ee._stratus_window()]


def _engine_unset(env):
    env.delenv("EREGION_STRATUS_OBJECT_ID")
    env.delenv("EREGION_STRATUS_CLIENT_ID")
    return _detection(), [ee._stratus_window()]


def _protected_unreadable(env):
    env.delenv("AZURE_SUBSCRIPTION_ID")          # the bench's unknown: the forbidden ones are not known
    return _detection(), [ee._stratus_window()]


def _engine_unreadable(env):
    env.setenv("EREGION_STRATUS_OBJECT_ID", "nope")
    return _detection(), [ee._stratus_window()]


def _several_callers(env):
    return _detection(ee._row(Callers=2)), [ee._stratus_window()]


def _before_the_window(env):
    start = ee._now() - timedelta(minutes=10)
    return _detection(ee._row(at=start - timedelta(minutes=5))), [ee._stratus_window(start=start)]


def _refused_by_reader(env):
    now = ee._now()
    return _detection(), [ee._stratus_window(run=RUN if i == 0 else f"r{i}",
                                             start=now - timedelta(hours=2 * i, minutes=10)) for i in range(7)]


# Each case and the `why` its card says — written by hand, one per key of caller_who.WINDOW_WHY the engine's
# window can give (test_each_why_the_engines_window_can_give_has_its_case).
_WHY_CASES = [
    (_unset, "stratus_subscription_unset"),
    (_unreadable, "stratus_subscription_unreadable"),
    (_protected_unreadable, "protected_subscriptions_unreadable"),
    (_forbidden, "stratus_subscription_forbidden"),
    (_not_dedicated, ""),                                   # no window names its subscription: nothing to say
    (_window_elsewhere, "not_the_dedicated_subscription"),
    (_no_confinement, "window_not_stratus"),
    (_a_fault, "window_not_stratus"),
    (_another_caller, "not_engine"),
    (_orodruin_calls, "not_engine"),
    (_no_caller, "no_caller"),
    (_several_callers, "several_callers"),
    (_engine_unset, "engine_unset"),
    (_engine_unreadable, "engine_unreadable"),
    (_before_the_window, ""),                               # no window live at the row's time
    (_refused_by_reader, "window_refused_by_reader"),
]


@pytest.mark.parametrize("case, why", _WHY_CASES)
def test_the_same_detection_the_watch_reads_real_is_never_signed(env, case, why):
    """Whatever its `why` (the configuration, the subscription, the window, the caller, the time, the reader —
    each of caller_who.WINDOW_WHY the engine's window can give, the one its card says): the card says real, the
    channel signs nothing, and the heartbeat vouches for none."""
    signal, windows = case(env)
    ee._windows(env, *windows)
    assert agent._cycle_source(signal) == REAL
    assert ee._why(signal)[0] == why
    assert engine_exercise.signed_run(signal) == ""
    c = _published(env, signal, *windows)
    assert _delivered(c) == {} and not any(_covers(c).values())


def test_each_why_the_engines_window_can_give_has_its_case():
    """TSU1 (#2119): the list above covers every key of caller_who.WINDOW_WHY but the three a VM's window alone
    gives — Orodruin's: `refusal` says NOT_ENGINE, never NOT_INJECTOR, in the engine's window, and its line read
    the engine's (ENGINE_UNSET, ENGINE_UNREADABLE), never Orodruin's (injector_identity.INJECTORS). A key added
    to WINDOW_WHY without its case here is red. Red under M4664."""
    from glorfindel import caller_who, injector_identity
    vm_only = {caller_who.NOT_INJECTOR, injector_identity.UNSET, injector_identity.UNREADABLE}
    assert vm_only <= set(caller_who.WINDOW_WHY)
    assert {why for _, why in _WHY_CASES if why} == set(caller_who.WINDOW_WHY) - vm_only


def test_a_data_plane_detection_anchored_on_a_vm_stays_dropped(env):
    """An `unattributed` row inside a VM names none (AL3): never signed, even with the VM's window — and a run
    passed for it is the VM's window's, never the engine's."""
    env.setattr(exercise, "_enrollment_check", lambda rid: True)
    ee._windows(env, ee._vm_window())
    # Even when its row names Orodruin, which the card keeps an exercise of the VM's window: never the engine's.
    by_orodruin = _vm_detection(attribution="unattributed", Caller=ee.ORODRUIN, CallerObjectId=ee.ORODRUIN)
    assert agent._window_source(by_orodruin) == ("exercise", "orodruin-run")
    for signal in (_vm_detection(attribution="unattributed"), by_orodruin):
        assert engine_exercise.signed_run(signal) == ""
        assert _delivered(_published(env, signal, ee._vm_window())) == {}
    assert _delivered(_published(env, signal, ee._vm_window(), engine_run="orodruin-run")) == {}


def test_a_vm_detection_as_before(env):
    """An `asset` detection goes to each window covering its VM — a run passed with it changes nothing."""
    env.setattr(exercise, "_enrollment_check", lambda rid: True)
    for engine_run in (None, RUN):
        c = _published(env, _vm_detection(), ee._vm_window(), ee._stratus_window(), engine_run=engine_run)
        [(name, body)] = _delivered(c).items()
        assert name == f"{wc.DETECTIONS}/orodruin-run/rule-vm-1.json" and body["resource_id"] == ee.VM


@pytest.mark.parametrize("window", [
    ee._vm_window(RUN),                                                          # a VM's window
    ee._stratus_window(confinement=None),                                       # on the subscription, unconfined
    ee._stratus_window(confinement="vm"),
    ee._stratus_window(targets=[SUB, ee.VM.lower()]),                           # two targets
    ee._stratus_window(targets=[f"{SUB}/resourceGroups/rg-engine"]),             # not a subscription's scope
    ee._stratus_window(kind="fault"),
    ee._stratus_window(refusal="the console refused it"),
    ee._stratus_window(start=ee._now() + timedelta(minutes=10)),                # begun after the detection
    ee._stratus_window(start=ee._now() + timedelta(hours=1)),                   # refused by its reader
])
def test_a_run_forged_for_a_window_not_the_engines_signs_nothing(env, window):
    """The run handed to the channel is held against its window: never a VM's, never a window that is not
    the engine's on a subscription — whatever the watch passed."""
    assert wc._engine_window(RUN, ee._now().isoformat(), [window]) == ""
    assert _delivered(_published(env, _detection(), window, engine_run=RUN)) == {}


def test_a_run_forged_for_another_window_or_none_signs_nothing(env):
    window = ee._stratus_window()
    now = ee._now().isoformat()
    assert wc._engine_window("another-run", now, [window]) == "" and wc._engine_window(RUN, now, [window]) == SUB
    assert wc._engine_window(RUN, "not a time", [window]) == ""
    for forged in ("another-run", "../x", " "):
        assert _delivered(_published(env, _detection(), window, engine_run=forged)) == {}


def test_the_local_channel_writes_the_engines_verdict_on_its_subscription(env, tmp_path):
    env.chdir(tmp_path)
    d = runs_layout.dir_of(runs_layout.VERDICTS)
    d.mkdir(parents=True)
    window = ee._stratus_window()
    ee._windows(env, window)
    pub = wc.LocalVerdicts(d, windows=lambda: [window], now=ee._now() - timedelta(hours=1))
    signal = _detection()
    pub.note(signal, engine_run=engine_exercise.signed_run(signal))
    pub.tick(now=ee._now())
    [path] = list((d / wc.DETECTIONS / RUN).glob("*.json"))
    doc = json.loads(path.read_text())
    assert doc["target"] == SUB and doc["verdict"] == "detected" and wc.verdict_refusal(doc) == ""


# ── The console's three views ────────────────────────────────────────────────────────────

ENROLLED = engine_exercise.Enrollment(ee.DEDICATED)


def _card(*, source="exercise", run=RUN, attribution="unattributed", at=None, ttp="T1651",
          resource_id=None) -> dict:
    """A cycle as the console slims it (eregion_console/api.py ``_slim_cycle``): filed on the row's group."""
    at = at or ee._now()
    return {"at": (at + timedelta(seconds=20)).isoformat(), "signal_at": at.isoformat(), "event": "detection",
            "ttp": ttp, "resource_id": resource_id or ee._rid(ee.DEDICATED).rsplit("/providers/", 1)[0],
            "attribution": attribution, "action": "snapshot", "source": source, "exercise_run": run}


def test_board_attaches_the_engines_card_to_its_run(monkeypatch):
    monkeypatch.setattr(exercise, "_enrollment_check", lambda rid: True)     # the tags never make it
    card = _card()
    assert board.engine_runs(card, [ee._stratus_window()], ENROLLED) == [RUN]
    # Read late, past the window's grace: its end is the watch's to read, at the row's own time.
    late = _card(at=ee._now() + timedelta(hours=3))
    assert board.engine_runs(late, [ee._stratus_window()], ENROLLED) == [RUN]
    # Begun after the card: never.
    assert board.engine_runs(_card(at=ee._now() - timedelta(hours=1)), [ee._stratus_window()], ENROLLED) == []
    assert board.cycles_by_run([card], [ee._stratus_window()], ENROLLED) == {RUN: [card]}


@pytest.mark.parametrize("card, window, dedicated", [
    (_card(source="real", run=""), ee._stratus_window(), ENROLLED),             # the watch said real
    (_card(source="real"), ee._stratus_window(), ENROLLED),
    (_card(attribution="asset"), ee._stratus_window(), ENROLLED),               # a VM's: covering_runs
    (_card(run="another-run"), ee._stratus_window(), ENROLLED),
    (_card(), ee._stratus_window(), lambda _rid: False),                         # nothing enrolled
    (_card(), ee._stratus_window(sub=ee.ELSEWHERE), ENROLLED),                  # another subscription
    (_card(), ee._stratus_window(confinement=None), ENROLLED),                   # a window forged, unconfined
    (_card(), ee._stratus_window(targets=[SUB, ee.VM.lower()]), ENROLLED),
    (_card(), ee._stratus_window(kind="fault"), ENROLLED),
    (_card(), ee._stratus_window(refusal="refused"), ENROLLED),
    (_card(), ee._stratus_window(start=ee._now() + timedelta(minutes=10)), ENROLLED),   # begun after it
    (_card(), ee._stratus_window(start=ee._now() + timedelta(hours=1)), ENROLLED),
    ({**_card(), "signal_at": "not a time"}, ee._stratus_window(), ENROLLED),
    (_card(), ee._vm_window(RUN), ENROLLED),
])
def test_board_never_attaches_another_card(card, window, dedicated):
    assert board.engine_runs(card, [window], dedicated) == []


def test_board_keeps_a_vms_cards_by_its_windows(monkeypatch):
    monkeypatch.setattr(exercise, "_enrollment_check", lambda rid: True)
    vm_card = _card(source="exercise", run="orodruin-run", attribution="asset", resource_id=ee.VM.lower())
    windows = [ee._vm_window(), ee._stratus_window()]
    assert board.cycles_by_run([vm_card, _card()], windows, ENROLLED) == {"orodruin-run": [vm_card],
                                                                          RUN: [_card()]}
    # A card marked for the engine's run never reaches the VM's run, nor a VM's card the engine's.
    unmarked = _card(source="real", run="")
    assert board.cycles_by_run([unmarked], windows, ENROLLED) == {}


def test_the_follow_takes_the_engines_card_as_its_runs_detection():
    window, card = ee._stratus_window(), _card()
    assert follow._first_own(window, "T1651", [card], lambda rid: True, ENROLLED) is card
    assert follow._first_own(window, "T1651", [card], lambda rid: True) is None              # nothing enrolled
    assert follow._first_own(window, "T1651", [_card(source="real")], lambda rid: True, ENROLLED) is None
    assert follow._first_own(window, "T1110.001", [card], lambda rid: True, ENROLLED) is None  # another one
    assert follow._first_own(ee._stratus_window(confinement=None), "T1651", [card], lambda rid: True,
                             ENROLLED) is None


def test_a_request_s_wire_on_the_dedicated_subscription_follows_the_engine_s_card():
    """Through ``follow.follow`` as the API calls it (``dedicated``, eregion_console/api.py ``_follow``): the
    wire's detection is the card the watch marked; without the subscription enrolled, none."""
    rid = "r-20261218T100000Z-abcdef"
    window = ee._stratus_window(experiment="T1651 run-command", request=rid)
    card = _card(at=ee._now() - timedelta(minutes=5))
    wire = {"rank": 1, "experiment": "T1651", "target": SUB}

    def _wire(dedicated):
        out = follow.follow(rid, [wire], None, [window], {RUN: "open"}, [card], {}, [], set(), now=ee._now(),
                            enrolled=lambda _rid: True, dedicated=dedicated)
        [w] = out["wires"]
        return w

    w = _wire(ENROLLED)
    assert w["run"] == RUN and w["decision"]["action"] == "snapshot" and w["detect_s"] == 300.0
    assert _wire(None)["decision"] is None


def test_the_follow_reads_a_vms_card_as_before():
    window = ee._vm_window()
    vm_card = _card(source="", run="", attribution="asset", resource_id=ee.VM.lower(), ttp="T1486")
    assert follow._first_own(window, "T1486", [vm_card], lambda rid: True, ENROLLED) is vm_card
    anchored = {**vm_card, "attribution": "unattributed"}
    assert follow._first_own(window, "T1486", [anchored], lambda rid: True, ENROLLED) is None


def _run(run_id=RUN, *, resource_id=SUB, at=None, ttp="T1651") -> dict:
    at = at or ee._now() - timedelta(seconds=60)
    return {"run_id": run_id, "kind": "technique", "detection": "detected", "latency": 60.0,
            "at": at.timestamp(), "ttp": ttp, "experiment": ttp, "resource_id": resource_id}


def test_the_indicators_take_the_engines_card_for_its_run():
    card = _card()
    assert ind.decision_of(_run(), [card]) is card
    assert ind.decision_of(_run(resource_id=SUB.upper()), [card]) is card
    assert ind.exercise_of(card) == (True, False)


@pytest.mark.parametrize("card", [_card(source="real", run=""), _card(source="real"), _card(run="another-run"),
                                  _card(attribution="asset")])
def test_the_indicators_never_take_an_unmarked_card(card):
    assert ind.decision_of(_run(), [card]) is None


def test_the_indicators_read_a_vms_run_as_before():
    """A run on a VM takes that VM's card alone — never a card the watch marked for the engine elsewhere."""
    vm = ee.VM.lower()
    vm_card = _card(source="", run="", attribution="asset", resource_id=vm)
    assert ind.decision_of(_run("vm-run", resource_id=vm), [vm_card]) is vm_card
    assert ind.decision_of(_run("vm-run", resource_id=vm), [_card(run="vm-run")]) is None


def test_the_indicators_never_infer_an_engines_card_the_watch_said_real():
    """The caller's check is the watch's alone: a card it said real stays real for the indicators."""
    card = _card(source="real", run="")
    assert ind.exercise_of(card, [ee._stratus_window()]) == (False, False)
