"""LEV6 (#1668; docs/design/levee-probation.md §5.3): « as a real incident » — the box of a wire in a
Dagorlad request, carried by Orodruin and its injector to the exercise window, where the watch reads it
(LEV3: ``glorfindel/response/lift.py`` case 4, ``glorfindel/lift_facts.py``).

The request holds it as a strict boolean; Orodruin hands ``--as-real`` to the injector of a ticked wire
only; the injector writes ``as_real: true`` in its window beside the request's id, never without one; the
window frozen at its first read (SEC14) keeps it as it was. At the lift, forged either way, it takes no
guard away: ``true`` where it was not asked gives a probation instead of case 4's lift; omitted, an
exercise still needs the three facts of §5.1. The injector in its proven window stays excused — with or
without the box — and any other caller stays a third party.

No Azure, no model, no injector run for real: the request's files in tmp, the injectors' engines on
their fakes (the conftest's Orodruin, armed), the watch on the in-memory Azure (fake_azure.FakeAzure,
the helpers of test_recovery_watch.py and test_lift.py). The oracles are written here.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from eregion_core import exercise
from eregion_core import exercise_channel as channel
from eregion_core import exercise_request as xr
from eregion_core import exercise_runner as er
from eregion_core.exercise import open_window, source_of
from eregion_core.exercise_plan import load_catalog
from glorfindel import escalations, recovery_watch
from glorfindel.response.lift import EXERCISE, PROBATION

from . import test_annatar_wire as aw
from . import test_exercise_runner as tr
from . import test_recovery_watch as rw
from .test_exercise import VM as LOCAL_VM
from .test_exercise import _at, _local, _write
from .test_gothmog import REQ as GOTHMOG_REQ
from .test_gothmog import VM as GOTHMOG_VM
from .test_gothmog import _window as gothmog_window
from .test_gothmog import bench  # noqa: F401  (the fixture: Gothmog's engine on its in-memory bench)

VM = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor"
      "/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-gondolin")
REQ = "r-20261030T080000Z-abcdef"
NOW = datetime(2026, 10, 30, 7, 52, tzinfo=timezone.utc)
ORODRUIN = "0f0f0f0f-0000-4000-8000-0000000000aa"
THIRD = "0f0f0f0f-0000-4000-8000-000000000001"


@pytest.fixture
def bench_subscription(monkeypatch):
    """SEC11 (R-19): the bench's scope names the subscription of this file's targets."""
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "00000000-0000-0000-0000-000000000000")


# ── The request: a strict boolean, written only when true ──────────────────────────────────────

def _doc(**wire) -> dict:
    return {"id": REQ, "at": NOW.isoformat(),
            "wires": [{"experiment": "T1110.001", "target": VM, "rank": 1, **wire}]}


def test_a_wire_holds_as_real_true_or_false_and_writes_it_only_when_true():
    assert xr.read(_doc(as_real=True)).wires[0].as_real is True
    assert xr.read(_doc(as_real=False)).wires[0].as_real is False
    assert xr.read(_doc()).wires[0].as_real is False
    req = xr.new([("T1110.001", VM), ("vm-shutdown", VM)], now=NOW, as_real=[True, False])
    doc = req.to_dict()
    assert doc["wires"][0]["as_real"] is True and "as_real" not in doc["wires"][1]
    assert xr.read(doc) == req
    assert "as_real" not in json.dumps(xr.new([("T1110.001", VM)], now=NOW).to_dict())


@pytest.mark.parametrize("value", ["true", "false", 1, 0, None, [], {}, 1.0])
def test_an_as_real_not_a_json_boolean_is_refused_never_guessed(value):
    with pytest.raises(xr.RequestRefused, match="as_real is not true or false"):
        xr.read(_doc(as_real=value))
    with pytest.raises(xr.RequestRefused, match="as_real is not true or false"):
        xr.new([("T1110.001", VM)], now=NOW, as_real=[value])


def test_one_box_per_wire_or_the_request_is_refused():
    with pytest.raises(xr.RequestRefused, match="one value per wire"):
        xr.new([("T1110.001", VM), ("vm-shutdown", VM)], now=NOW, as_real=[True])


def test_the_operator_reads_the_box_before_confirming():
    said: list[str] = []
    xr.confirm(xr.read(_doc(as_real=True)), load_catalog(), ask=lambda p: "n", say=said.append)
    assert any("as a real incident" in s for s in said)
    said.clear()
    xr.confirm(xr.read(_doc()), load_catalog(), ask=lambda p: "n", say=said.append)
    assert not any("as a real incident" in s for s in said)


# ── Orodruin: --as-real to the injector of a ticked wire only ──────────────────────────────────

@pytest.mark.parametrize("kind, head", [("technique", ["annatar", "wire"]), ("fault", ["gothmog", "run"])])
def test_argv_carries_as_real_for_a_ticked_wire_only(kind, head):
    e = SimpleNamespace(kind=kind, id="T1110.001" if kind == "technique" else "vm-shutdown")
    ticked, plain = xr.Wire(e.id, VM, 1, True), xr.Wire(e.id, VM, 1)
    argv = er.argv_for(e, ticked, REQ, "vm-celebrimbor-gondolin")
    assert argv[:2] == head and argv.count("--as-real") == 1 and argv[-1] == "--as-real"
    assert argv[argv.index("--request") + 1] == REQ
    assert "--as-real" not in er.argv_for(e, plain, REQ) + er.argv_for(e, plain, REQ, "x")


def test_the_runner_launches_as_real_for_the_ticked_wire_only(tmp_path, bench_subscription):
    r, inj, _, _ = tr._runner(tmp_path)
    req = xr.new([("T1110.001", tr.GONDOLIN), ("vm-shutdown", tr.GONDOLIN)], now=tr.T0, as_real=[False, True])
    assert r.run(req, {}).state == "finished"
    [first, second] = [a for a, _ in inj.launched]
    assert "--as-real" not in first and second[:2] == ["gothmog", "run"] and second[-1] == "--as-real"


# ── The injector: as_real in its window, beside the request's id, never without one ───────────

def test_open_window_writes_as_real_only_with_a_request(tmp_path):
    def opened(**kw):
        return open_window("r1", injector="annatar", kind="technique", experiment="T1110.001",
                           targets=[VM], now=NOW, directory=tmp_path, **kw)
    w = opened(request=REQ, as_real=True)
    assert (w["request"], w["as_real"]) == (REQ, True)
    assert json.loads((tmp_path / "r1.json").read_text())["as_real"] is True
    assert "as_real" not in opened(as_real=True)             # a run alone never carries it
    assert "as_real" not in opened(request=REQ)
    assert "as_real" not in opened(request=REQ, as_real="true")


def test_annatars_engine_opens_its_windows_as_real_for_a_ticked_wire_only():
    from annatar.runner.engine import Engine
    assert Engine(request=REQ, as_real=True)._window_bound()["as_real"] is True
    assert "as_real" not in Engine(request=REQ)._window_bound()
    assert Engine(as_real=True)._window_bound() == {}


def test_annatar_wire_as_real_writes_it_in_the_window(tmp_path, monkeypatch, bench_subscription):
    res, _ = aw._wire(tmp_path, monkeypatch, "T1110.001", aw.RID, "--request", aw.REQ, "--as-real")
    assert res.exit_code == 0, res.output
    [window] = aw._windows()
    assert (window["request"], window["as_real"]) == (aw.REQ, True)


def test_annatar_wire_without_the_box_writes_no_as_real(tmp_path, monkeypatch, bench_subscription):
    res, _ = aw._wire(tmp_path, monkeypatch, "T1110.001", aw.RID, "--request", aw.REQ)
    assert res.exit_code == 0, res.output
    [window] = aw._windows()
    assert window["request"] == aw.REQ and "as_real" not in window


def test_gothmog_as_real_is_a_wires_only():
    from click.testing import CliRunner

    from gothmog.cli import cli
    res = CliRunner().invoke(cli, ["run", "vm-shutdown", "--yes", "--as-real"])
    assert res.exit_code != 0 and "--as-real is a wire's: only with --request" in res.output


def test_a_fault_from_a_ticked_wire_writes_as_real_in_its_window(bench):  # noqa: F811
    _, world, engine = bench
    world()
    out = engine().run("vm-shutdown", skip_confirm=True, request=GOTHMOG_REQ, target=GOTHMOG_VM, as_real=True)
    assert out.result == "PASS", out.report["checks"]
    w = gothmog_window(out.run_id)
    assert (w["request"], w["as_real"]) == (GOTHMOG_REQ, True)


def test_a_fault_without_a_request_never_writes_as_real(bench):  # noqa: F811
    _, world, engine = bench
    world()
    out = engine().run("vm-shutdown", skip_confirm=True, as_real=True)
    assert out.result == "PASS", out.report["checks"]
    assert "as_real" not in gothmog_window(out.run_id) and "request" not in gothmog_window(out.run_id)


# ── SEC14: frozen at the window's first read ───────────────────────────────────────────────────

def test_a_pulled_window_rewritten_with_or_without_as_real_is_refused():
    old = {"run_id": "r1", "start": NOW.isoformat(), "end": None, "targets": [VM.lower()], "request": REQ}
    assert "as_real changed" in channel.rewrite_refusal(old, {**old, "as_real": True})
    assert "as_real changed" in channel.rewrite_refusal({**old, "as_real": True}, old)


@pytest.fixture
def seen_record(tmp_path, monkeypatch):
    """The watch's real record of the windows it saw (off elsewhere in the tests), in tmp."""
    monkeypatch.setattr(exercise, "seen_path", lambda: tmp_path / "glorfindel" / "exercise_seen.json")
    return tmp_path / "glorfindel" / "exercise_seen.json"


@pytest.mark.parametrize("first, then", [({}, {"as_real": True}), ({"as_real": True}, {})])
def test_a_local_window_seen_then_given_or_stripped_of_as_real_is_believed_no_more(tmp_path, seen_record,
                                                                                   first, then):
    d = tmp_path / "x"
    _write(d, _local(start=_at(0), request=REQ, **first))
    assert len(exercise.load_windows(d, now=_at(1), seen=seen_record)) == 1
    _write(d, _local(start=_at(0), request=REQ, **then))
    assert exercise.load_windows(d, now=_at(2), seen=seen_record) == []


def test_a_window_as_real_still_labels_its_cycles_exercise():
    """The box changes the lift only: the cycles the window covers stay « exercise » (SEC4a, out of the
    model's memory), its run named."""
    open_window("r1", injector="annatar", kind="technique", experiment="T1110.001", targets=[LOCAL_VM],
                now=_at(0), request=REQ, as_real=True)
    assert source_of(LOCAL_VM, _at(5)) == ("exercise", "r1")


# ── The watch: forged either way, the box takes no guard away ─────────────────────────────────

@pytest.fixture
def lift(monkeypatch):
    """test_lift.py's environment: the watch's identities, the vault, the restorers, no card sent."""
    rw._NOW = time.time()
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", rw.VAULT)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{rw.CONSOLE}, another-restorer")
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", rw.H0)
    monkeypatch.delenv("GLORFINDEL_LIFT_LOG_SETTLE_S", raising=False)
    monkeypatch.delenv("GLORFINDEL_INJECTOR_PRINCIPALS", raising=False)
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


def _exercise(monkeypatch, f, vm, **window):
    now = datetime.now(timezone.utc)
    w = rw._an_exercise(monkeypatch, f, vm, now - timedelta(minutes=5), now + timedelta(minutes=10),
                        injector=ORODRUIN)
    w.update(window)
    return w


def _restored(f, c, vm):
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    return rw._pass(c, 60)


def _verdict(signals):
    assert len(signals) == 1, signals
    return recovery_watch.noted_verdict(signals[0]["signal_id"])


def test_as_real_true_where_not_asked_gives_a_probation_instead_of_case_4(lift, monkeypatch):
    """A proven exercise in bench lifts alone (case 4); the same, its window saying « as a real
    incident », goes through the door then the probation (case 8) — a box forged true is one guard more."""
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, request=REQ, as_real=True)
    rw._run(f, c, vm, "attack", ORODRUIN)
    signals, _ = _restored(f, c, vm)
    v = _verdict(signals)
    assert (v["kind"], v["case"]) == (PROBATION, 8)


def test_the_same_exercise_without_the_box_lifts_by_case_4(lift, monkeypatch):
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, request=REQ)
    rw._run(f, c, vm, "attack", ORODRUIN)
    signals, _ = _restored(f, c, vm)
    v = _verdict(signals)
    assert (v["kind"], v["case"]) == (EXERCISE, 4)


@pytest.mark.parametrize("box", [{}, {"as_real": "false"}, {"as_real": "true"}, {"as_real": False}])
def test_without_the_box_an_exercise_still_needs_the_injectors_gesture(lift, monkeypatch, box):
    """Omitted (or anything but ``true``): the window alone, without Orodruin's gesture, proves nothing —
    a real incident's lift, never case 4 (§5.1)."""
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, request=REQ, **box)
    signals, _ = _restored(f, c, vm)
    v = _verdict(signals)
    assert v["kind"] == PROBATION and "label without proof" in v["reason"]


def test_the_injector_keeping_its_rights_in_its_window_is_no_third_party_as_real(lift, monkeypatch):
    """The box makes the exercise a real incident's path, not Orodruin a stranger: inside its window, in
    bench, its gestures are excused even while it keeps Owner — the door closed, the probation."""
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, request=REQ, as_real=True)
    f.assign("/subscriptions/s", ORODRUIN, "Owner")
    rw._run(f, c, vm, "attack", ORODRUIN)
    signals, _ = _restored(f, c, vm)
    v = _verdict(signals)
    assert (v["kind"], v["case"]) == (PROBATION, 8)
    assert not any(e["escalation_type"] == "lift_door_open" for e in rw._mine())


def test_a_third_party_keeping_its_rights_holds_the_quarantine_as_real(lift, monkeypatch):
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, request=REQ, as_real=True)
    rw._run(f, c, vm, "attack", ORODRUIN)
    f.log(vm + "/extensions/VMAccessForLinux", "Microsoft.Compute/virtualMachines/extensions/write",
          caller=THIRD, at=datetime.now(timezone.utc) - timedelta(minutes=2))
    f.assign("/subscriptions/s", THIRD, "Owner")
    signals, report = _restored(f, c, vm)
    assert signals == [] and report[0]["outcome"] == "card"
    [card] = [e for e in rw._mine() if e["escalation_type"] == "lift_door_open"]
    assert THIRD in card["reason"]
