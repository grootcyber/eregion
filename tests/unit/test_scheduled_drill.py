"""The drill of the week on Orodruin (DRL1a, eregion_core/scheduled_drill.py, docs/design/drill-banc.md
§2.3, §3.1, §3.2): an occurrence refuses in its order — disarmed, drill_changed, off_schedule,
no_permit, permit_mismatch, busy, already_played, too_soon, passive, watch, not_placed, not_bench, isolated,
not_ready, stopped — and nothing reaches the bench before the contract, the watch and the journal.
Plus the schedule's reader (eregion_core/drill.py), the runner's ``zones`` (exercise_plan,
exercise_runner) and the status's ``drill`` (exercise_request).

Every reader is a fake: a fake clock, a fake channel (the permit, its ETag), a fake Azure (the VMs,
their power, their Heartbeat, the start), a fake injector — no Azure, no model, the HOME of the
conftest. The oracles are written here, from the design, never from the code's markers.
"""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from eregion_core import drill as dr
from eregion_core import drill_arming as da
from eregion_core import exercise_request as xr
from eregion_core import exercise_runner as er
from eregion_core import orodruin, runs_layout
from eregion_core import scheduled_drill as sd
from eregion_core.exercise import exercises_dir
from eregion_core.exercise_channel import Changed
from eregion_core.exercise_plan import Target, judge, load_catalog, plan

SUB = "00000000-0000-0000-0000-000000000000"
RG = f"/subscriptions/{SUB}/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/"
GONDOLIN = RG + "vm-celebrimbor-gondolin"
BENCH_RG = {"eregion-target": "celebrimbor"}
BENCH_TAGS = {"eregion-target": "celebrimbor", "eregion-zone": "bench"}
PROD_TAGS = {"eregion-target": "celebrimbor", "eregion-zone": "production"}
# Tuesday 17/11/2026, 19:05 UTC: five minutes into the schedule's window (tue 19:00).
T0 = datetime(2026, 11, 17, 19, 5, tzinfo=timezone.utc)
ARMED_AT = "2026-11-16T10:00:00+00:00"
SHIPPED = dr.shipped_dir() / "banc-hebdo.yaml"
SHA = dr.fingerprint(SHIPPED.read_bytes())
CAP = {"max_injections": 10, "max_run_s": 3600}


@pytest.fixture(autouse=True)
def _bench_subscription(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", SUB)


class Clock:
    def __init__(self, t=T0):
        self.t = t
        self.mono = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += timedelta(seconds=s)
        self.mono += s

    def monotonic(self):
        return self.mono


class Permits:
    """The channel's permit: a document and its ETag; a conditional write over another ETag (or
    over nothing) is refused, as Azure does (412)."""

    def __init__(self, doc=None):
        self.doc, self.etag, self.n = doc, ('"e1"' if doc is not None else ""), 1
        self.writes: list[tuple[dict, str]] = []
        self.reads = 0
        self.before_write = None

    def read(self):
        self.reads += 1
        return (dict(self.doc) if self.doc is not None else None), self.etag

    def write(self, doc, etag):
        if self.before_write:
            self.before_write()
        self.writes.append((doc, etag))
        if self.doc is None or etag != self.etag:
            raise Changed("412")
        self.n += 1
        self.doc, self.etag = dict(doc), f'"e{self.n}"'


class World:
    """Azure as Orodruin's identity reads it, the injector it launches, and the order of it all."""

    def __init__(self, tmp_path, clock, *, tags=BENCH_TAGS, power="deallocated", fresh_after_start=True):
        self.tmp, self.clock = tmp_path, clock
        self.events: list[str] = []
        self.tags = tags
        self.power_state = power
        self.fresh_after_start = fresh_after_start
        self.started: list[str] = []
        self.launched: list[tuple[list[str], dict]] = []
        self.statuses: list[dict] = []
        self.pulses: list[dict] = []
        self.held = ""
        self.watch_says = ""
        self.contract = orodruin.Verdict(orodruin.ARMED, [], dict(CAP))
        self.targets_read = 0
        self.retag_at = None
        self.vms = [{"resource_id": GONDOLIN, "name": "vm-celebrimbor-gondolin", "rg_tags": BENCH_RG,
                     "tags": dict(tags)}]
        self.sessions: list["Session"] = []

    def check(self):
        self.events.append("contract")
        return self.contract

    def watch(self):
        self.events.append("watch")
        return self.watch_says

    def isolated(self, rid):
        self.events.append("isolation")
        return self.held

    def power(self, rid):
        self.events.append("power")
        return self.power_state

    def start(self, rid):
        self.events.append("start")
        self.started.append(rid)
        self.power_state = "running"
        self.started_at = self.clock()
        self.clock.sleep(1)   # the call takes its time: the runner starts after it

    def heartbeat(self, rid):
        if self.power_state != "running":
            return None
        if self.started:
            # Its first beat a minute after its start, never before that minute has come (DRL1j: a
            # beat from the future made a cold start ready only through the clocks' skew).
            first = self.started_at + timedelta(seconds=60)
            return first if self.fresh_after_start and self.clock() >= first else None
        return self.clock() - timedelta(seconds=60)

    def read_target(self, rid):
        self.targets_read += 1
        tags = PROD_TAGS if self.retag_at is not None and self.targets_read >= self.retag_at else self.tags
        return Target(rid, BENCH_RG, dict(tags)), "vm-celebrimbor-gondolin"

    def arm(self, run_id, injector, verdict=None, request=""):
        s = Session(self, run_id, request, verdict)
        self.sessions.append(s)
        return verdict, s

    def popen(self, argv, env=None, pass_fds=()):
        self.events.append("launch")
        self.launched.append((argv, env))
        return Wire(self, argv, env)


class Session:
    def __init__(self, world, run_id, request, verdict):
        self.world, self.run_id, self.request = world, run_id, request
        self.max_injections = verdict.cap["max_injections"]
        self.calls = 0

    def before_call(self, action, target, detail=""):
        self.world.events.append(f"journal:{action}")
        self.calls += 1
        with open(orodruin.audit_path(), "a") as f:
            f.write(json.dumps({"ts": self.world.clock().isoformat(), "run_id": self.run_id,
                                "request": self.request, "action": action, "outcome": "about_to_call"}) + "\n")


class Wire:
    """A wire's injector: its window (naming the request), its report, its journal — then done."""

    def __init__(self, world, argv, env):
        self.world = world
        request = argv[argv.index("--request") + 1]
        own = runs_layout.dir_of("annatar", world.tmp / "runs")
        own.mkdir(parents=True, exist_ok=True)
        xdir = exercises_dir(own)
        xdir.mkdir(parents=True, exist_ok=True)
        rid = f"run-{len(world.launched)}"
        (xdir / f"{rid}.json").write_text(json.dumps({"run_id": rid, "request": request, "targets": [argv[3].lower()]}))
        (own / f"{rid}.json").write_text(json.dumps({"run_id": rid, "result": "PASS"}))
        self.returncode = None

    def wait(self, timeout=None):
        self.returncode = 0
        return 0

    def send_signal(self, sig):
        pass

    def kill(self):
        pass


def _armed(tmp_path, **over) -> Path:
    doc = {"drill": "banc-hebdo", "sha256": SHA, "targets": ["vm-celebrimbor-gondolin"], "armed_at": ARMED_AT,
           "image": "abc123 sha256:00"}
    doc.update(over)
    path = tmp_path / "drill" / "armed.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc))
    return path


def _permit(**over):
    return {"drill": "banc-hebdo", "sha256": SHA, "armed_at": ARMED_AT, **over}


def _occurrence(tmp_path, *, world=None, clock=None, permits=None, armed=True, lock=er.request_lock,
                say=lambda *_: None, **kw):
    clock = clock or Clock()
    world = world or World(tmp_path, clock)
    permits = permits if permits is not None else Permits(_permit())
    if armed:
        _armed(tmp_path)
    occ = sd.Occurrence(
        armed_file=tmp_path / "drill" / "armed.json", catalog=load_catalog(), runs_dir=tmp_path / "runs",
        now=clock, sleep=clock.sleep, monotonic=clock.monotonic, say=say,
        read_permit=permits.read, write_permit=permits.write, publish_pulse=world.pulses.append,
        lock=lock, list_vms=lambda: world.vms, check=world.check, watch=world.watch,
        isolated=world.isolated, power=world.power, start=world.start, heartbeat=world.heartbeat,
        arm=world.arm, read_target=world.read_target, publish_status=lambda s: world.statuses.append(s.to_dict()),
        publish_contract=lambda v: None, popen=world.popen, **kw)
    return occ, world, permits, clock


def _registry(tmp_path) -> list[dict]:
    path = sd.registry_path(tmp_path / "runs")
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


# ── The occurrence that plays ──────────────────────────────────────────────────────────

def test_an_occurrence_starts_its_target_journaled_first_then_plays_and_says_it(tmp_path):
    occ, world, permits, _ = _occurrence(tmp_path)
    out = occ.run()
    assert out["state"] == "played", out
    # The contract and the watch judged, the isolation read, the journal, then the start; the wire last.
    ev = world.events
    assert ev.index("watch") < ev.index("isolation") < ev.index("journal:start_vm") < ev.index("start") \
        < ev.index("launch")
    assert ev.index("contract") < ev.index("start")
    assert world.started == [GONDOLIN]
    assert world.sessions[0].run_id.endswith("-start") and world.sessions[0].request == occ.request.id
    # The permit rewritten as it was, over the very blob read (If-Match).
    assert permits.writes == [(_permit(), '"e1"')]
    # The pulse: played, the occurrence and the request said, nothing of the target.
    pulse = da.read_pulse(world.pulses[-1])
    assert pulse["state"] == "armed" and pulse["last"]["state"] == "played"
    assert pulse["last"]["request"] == occ.request.id and "gondolin" not in json.dumps(pulse)
    assert pulse["next"] == (T0.replace(minute=0) + timedelta(days=7)).isoformat()
    assert json.loads(sd.pulse_path(tmp_path / "runs").read_text()) == pulse


def test_the_start_is_counted_in_the_cap_the_runner_is_given(tmp_path):
    occ, world, _, _ = _occurrence(tmp_path)
    occ.run()
    _, env = world.launched[0]
    # The drill's 6 calls, less the start's: the wire may make 5.
    assert env[orodruin.MAX_INJECTIONS_ENV] == "5"
    assert int(env[orodruin.MAX_RUN_S_ENV]) <= 1800


def test_a_running_target_is_never_started_and_the_wire_keeps_the_drills_cap(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock, power="running")
    occ, world, _, _ = _occurrence(tmp_path, world=world, clock=clock)
    assert occ.run()["state"] == "played"
    assert world.started == [] and "journal:start_vm" not in world.events
    assert world.launched[0][1][orodruin.MAX_INJECTIONS_ENV] == "6"


def test_the_request_status_carries_the_drill_and_its_reader_takes_it(tmp_path):
    occ, world, _, _ = _occurrence(tmp_path)
    occ.run()
    last = world.statuses[-1]
    assert last["drill"] == {"name": "banc-hebdo", "sha256": SHA, "occurrence": T0.replace(minute=0).isoformat()}
    assert xr.read_status(json.loads(json.dumps(last))) == last
    assert last["state"] == "finished" and last["wires"][0]["state"] == "done"


def test_the_wire_runs_under_the_occurrences_lock_never_busy(tmp_path):
    occ, world, _, _ = _occurrence(tmp_path)
    assert occ.run()["state"] == "played"
    assert world.statuses[-1]["codes"] == []
    assert er.LOCK_FD_ENV in world.launched[0][1]
    assert er.LOCK_FD_ENV not in os.environ   # given back as it was


def test_the_registry_is_written_under_the_lock_before_the_judgment(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    seen = []

    def check():
        seen.append(_registry(tmp_path))
        raise RuntimeError("the contract reader crashes")

    world.check = check
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert seen and len(seen[0]) == 1 and seen[0][0]["drill"] == "banc-hebdo"
    # The crash is said, never a silence: failed, its cause, the pulse published; the week spent.
    assert (out["state"], out["code"]) == ("failed", "crashed") and "contract reader crashes" in out["why"]
    last = da.read_pulse(world.pulses[-1])["last"]
    assert (last["state"], last["code"]) == ("failed", "crashed")
    assert len(_registry(tmp_path)) == 1


# ── Refused before the request, in the order of §2.3 ────────────────────────────────

def test_disarmed_nothing_runs_nothing_is_published(tmp_path):
    occ, world, permits, _ = _occurrence(tmp_path, armed=False)
    assert occ.run()["code"] == "disarmed"
    assert world.pulses == [] and permits.reads == 0 and _registry(tmp_path) == []


def test_a_drill_whose_fingerprint_changed_is_refused_until_re_armed(tmp_path):
    occ, world, permits, _ = _occurrence(tmp_path, armed=False)
    _armed(tmp_path, sha256="0" * 64)
    out = occ.run()
    assert out["code"] == "drill_changed"
    assert permits.reads == 0 and permits.writes == [] and world.launched == []
    pulse = da.read_pulse(world.pulses[-1])
    assert pulse["state"] == "disarmed" and pulse["reason"] == "drill_changed"


def test_the_drill_is_read_from_the_image_shipped_layer_never_the_instances(tmp_path, monkeypatch):
    # A drill of the console's instance under the same name never takes the shipped one's place.
    inst = tmp_path / "console-drills"
    inst.mkdir(parents=True, exist_ok=True)
    (inst / "banc-hebdo.yaml").write_text(yaml.safe_dump({
        "name": "banc-hebdo", "author": "operator", "updated": "2026-11-01T00:00:00+00:00",
        "wires": [{"experiment": "T1486", "target": {"name": "vm-celebrimbor-gondolin"}}]}))
    occ, world, *_ = _occurrence(tmp_path)
    assert occ.run()["state"] == "played"
    assert world.launched[0][0][2] == "T1136.001"


def test_a_start_off_its_hour_plays_nothing_and_writes_nothing_before(tmp_path):
    occ, world, permits, _ = _occurrence(tmp_path, clock=Clock(T0 + timedelta(minutes=40)))
    assert occ.run()["code"] == "off_schedule"
    assert permits.reads == 0 and permits.writes == [] and _registry(tmp_path) == []
    assert world.events == []


def test_a_start_by_hand_on_another_day_is_off_schedule(tmp_path):
    occ, *_ = _occurrence(tmp_path, clock=Clock(T0 - timedelta(days=1)))
    assert occ.run()["code"] == "off_schedule"


def test_no_permit_in_the_channel_closes(tmp_path):
    occ, world, permits, _ = _occurrence(tmp_path, permits=Permits(None))
    assert occ.run()["code"] == "no_permit"
    assert permits.writes == [] and _registry(tmp_path) == [] and world.events == []


@pytest.mark.parametrize("doc", [_permit(sha256="1" * 64), _permit(armed_at="2026-11-01T00:00:00+00:00"),
                                 _permit(drill="sentinelle"), {"drill": "banc-hebdo"}])
def test_a_permit_that_is_not_the_armings_is_refused(tmp_path, doc):
    occ, world, permits, _ = _occurrence(tmp_path, permits=Permits(doc))
    assert occ.run()["code"] == "permit_mismatch"
    assert permits.writes == [] and world.launched == []


def test_a_permit_unreadable_is_refused_never_taken_for_present(tmp_path):
    permits = Permits(_permit())
    permits.read = lambda: (_ for _ in ()).throw(RuntimeError("HTTP 403"))
    occ, world, *_ = _occurrence(tmp_path, permits=permits)
    assert occ.run()["code"] == "permit_mismatch" and world.launched == []


def test_a_permit_removed_between_its_read_and_its_rewrite_is_never_recreated(tmp_path):
    permits = Permits(_permit())

    def removed():
        permits.doc, permits.etag = None, ""

    permits.before_write = removed
    occ, world, *_ = _occurrence(tmp_path, permits=permits)
    assert occ.run()["code"] == "no_permit"
    assert permits.doc is None and world.launched == [] and _registry(tmp_path) == []


def test_another_run_holding_the_lock_is_busy_and_the_slot_is_not_spent(tmp_path):
    occ, world, *_ = _occurrence(tmp_path)
    with er.request_lock("campaign C1"):
        out = occ.run()
    assert out["code"] == "busy"
    assert _registry(tmp_path) == [] and world.launched == []


def test_an_occurrence_played_less_than_23_h_ago_is_too_soon(tmp_path):
    """Monday 21:05, 22 h before this Tuesday's slot (a line of an older image: no slot named): one
    occurrence a day at most, whatever the rhythm armed (DRL2a, Q-R3)."""
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"drill": "banc-hebdo", "played": (T0 - timedelta(hours=22)).isoformat()}) + "\n")
    occ, world, *_ = _occurrence(tmp_path)
    out = occ.run()
    assert out["code"] == "too_soon" and "23 h" in out["why"], out
    assert world.launched == [] and len(_registry(tmp_path)) == 1


def test_an_occurrence_played_more_than_23_h_ago_never_stops_this_one(tmp_path):
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"drill": "banc-hebdo", "played": (T0 - timedelta(hours=23, minutes=1)).isoformat()})
                    + "\n")
    occ, *_ = _occurrence(tmp_path)
    assert occ.run()["state"] == "played"
    assert len(_registry(tmp_path)) == 2


def test_a_second_start_in_the_same_window_is_already_played(tmp_path):
    """The registry names the slot the first played: the second start, ten minutes later, is refused
    by its slot (already_played) before the 23 h are counted."""
    occ, world, *_ = _occurrence(tmp_path)
    assert occ.run()["state"] == "played"
    again, world2, *_ = _occurrence(tmp_path, clock=Clock(T0 + timedelta(minutes=10)))
    out = again.run()
    assert out["code"] == "already_played" and T0.replace(minute=0).isoformat(timespec="minutes") in out["why"]
    assert world2.launched == [] and len(_registry(tmp_path)) == 1
    assert da.read_pulse(world2.pulses[-1])["last"]["code"] == "already_played"


def test_last_weeks_occurrence_does_not_stop_this_weeks(tmp_path):
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"drill": "banc-hebdo", "played": (T0 - timedelta(days=7)).isoformat()}) + "\n")
    occ, *_ = _occurrence(tmp_path)
    assert occ.run()["state"] == "played"


def test_a_registry_that_cannot_be_read_plays_nothing(tmp_path):
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True)
    path.write_text("not json\n")
    occ, world, *_ = _occurrence(tmp_path)
    assert occ.run()["code"] == "too_soon" and world.launched == []


def test_two_occurrences_side_by_side_play_once(tmp_path):
    """The registry is read under the lock: the second, started while the first holds it, is busy;
    started after, it reads the first's line — never both reading it empty."""
    first, w1, *_ = _occurrence(tmp_path)
    second, w2, *_ = _occurrence(tmp_path)
    inner = {}

    def launch_then_second(argv, env=None, pass_fds=()):
        # Another process: the descriptor handed down to this one's wire is not its own.
        held = os.environ.pop(er.LOCK_FD_ENV)
        try:
            inner["out"] = second.run()
        finally:
            os.environ[er.LOCK_FD_ENV] = held
        return Wire(w1, argv, env)

    w1.popen = launch_then_second
    first.popen = launch_then_second
    assert first.run()["state"] == "played"
    assert inner["out"]["code"] == "busy"
    assert w2.launched == []


# ── Refused at the judgment, then skipped (§3.1, 2–6) ───────────────────────────────

def test_a_passive_contract_refuses_and_nothing_reaches_the_bench(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    world.contract = orodruin.Verdict(orodruin.PASSIVE, [{"code": "network_open", "detail": "x"}], {})
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    assert occ.run()["code"] == "passive"
    assert world.started == [] and world.launched == [] and "journal:start_vm" not in world.events
    assert world.statuses[-1]["state"] == "refused"
    assert len(_registry(tmp_path)) == 1   # the week is played: a refusal spends it


def test_no_live_watch_is_read_again_ten_minutes_then_refused_before_any_start(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    world.watch_says = "no heartbeat for 3 min"
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    assert occ.run()["code"] == "watch"
    assert clock.t - T0 >= timedelta(minutes=10)
    assert world.started == [] and "isolation" not in world.events


def test_a_watch_back_within_the_ten_minutes_plays(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    calls = {"n": 0}

    def watch():
        calls["n"] += 1
        return "deploying" if calls["n"] < 3 else ""

    world.watch = watch
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    assert occ.run()["state"] == "played"


@pytest.mark.parametrize("vms", [[], "twice"])
def test_a_name_armed_that_is_not_one_enrolled_vm_is_not_placed(tmp_path, vms):
    clock = Clock()
    world = World(tmp_path, clock)
    world.vms = [] if vms == [] else world.vms * 2
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    assert occ.run()["code"] == "not_placed"
    assert world.events == [] and world.launched == []


def test_a_target_in_production_is_not_bench_though_the_production_rule_would_admit_it(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock, tags=PROD_TAGS)
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    assert occ.run()["code"] == "not_bench"
    assert world.started == [] and world.launched == []
    # The production rule alone admits a non-destructive technique there: the drill is stricter.
    t = Target(GONDOLIN, BENCH_RG, dict(PROD_TAGS))
    assert judge("T1136.001", GONDOLIN, t, catalog=load_catalog()).code == ""


def test_a_drill_cap_over_the_declared_one_is_refused(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    world.contract = orodruin.Verdict(orodruin.ARMED, [], {"max_injections": 4, "max_run_s": 3600})
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    assert occ.run()["code"] == "over_cap" and world.launched == [] and world.started == []


def test_a_target_held_by_glorfindel_is_never_started_and_its_wire_skipped(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    world.held = "isolation rule on its NIC"
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert out == {**out, "state": "skipped", "code": "isolated"}
    assert world.started == [] and "power" not in world.events and world.launched == []


def test_a_target_started_without_a_fresh_heartbeat_is_not_ready(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock, fresh_after_start=False)
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert (out["state"], out["code"]) == ("skipped", "not_ready")
    assert world.started == [GONDOLIN] and world.launched == []
    assert clock.t - T0 >= timedelta(minutes=10)


# ── The Heartbeat as ARM answers it (DRL1h, #1897) ────────────────────────────────────
# The answer ARM gave on 08/12 to the drill's very query, measured with a reader's identity, reduced:
# Table_0 the result (``LastSeen``, seven decimals), Table_1 the visualization, Table_2 the query's
# status — its ``Timestamp`` the hour of the query, never a Heartbeat. No identifier kept.
MEASURED = "2026-12-08T19:43:39.7677518Z"
# DRL1i: the beats from the future dropped before the ``max`` — one Heartbeat period of clock skew.
NO_FUTURE = "| where TimeGenerated <= now() + 60s "
_VISUALIZATION = '{"Visualization":null,"Title":null,"Accumulate":false,"Ymin":"NaN","Ymax":"NaN"}'


def _arm_answer(last_seen=MEASURED, *, status_at="2026-12-08T19:44:28.6377935Z"):
    return {"Tables": [
        {"Columns": [{"ColumnName": "LastSeen", "ColumnType": "datetime", "DataType": "DateTime"}],
         "Rows": [[last_seen]], "TableName": "Table_0"},
        {"Columns": [{"ColumnName": "Value", "ColumnType": "string", "DataType": "String"}],
         "Rows": [[_VISUALIZATION]], "TableName": "Table_1"},
        {"Columns": [{"ColumnName": "Timestamp", "ColumnType": "datetime", "DataType": "DateTime"},
                     {"ColumnName": "SeverityName", "ColumnType": "string", "DataType": "String"}],
         "Rows": [[status_at, "Info"], [status_at, "Stats"]], "TableName": "Table_2"},
    ]}


def _direct_answer(last_seen=MEASURED):
    """The same result in the direct API's form (``api.loganalytics.io``): lowercase keys."""
    return {"tables": [{"name": "PrimaryResult", "columns": [{"name": "LastSeen", "type": "datetime"}],
                        "rows": [[last_seen]]}]}


class _Token:
    token = "a-token"


class _Credential:
    def get_token(self, *scopes):
        return _Token()


class _Answer:
    status_code, ok = 200, True

    def __init__(self, body):
        self.body = body
        self.content = json.dumps(body).encode()

    def json(self):
        return self.body


class ArmHttp:
    """``requests`` as ``Arm`` calls it: every call recorded (method, url, api-version, body), the
    answer given by ``answer`` (a body, or a function of nothing)."""

    def __init__(self, answer):
        self.answer = answer
        self.calls: list[tuple] = []

    def post(self, url, headers=None, params=None, timeout=None, **kw):
        self.calls.append(("post", url, dict(params or {}), kw.get("json"), dict(headers or {})))
        return _Answer(self.answer() if callable(self.answer) else self.answer)


def _arm(answer):
    http = ArmHttp(answer)
    return sd.Arm(credential=_Credential(), http=http), http


@pytest.fixture
def _bench_names(monkeypatch):
    monkeypatch.delenv(orodruin.BENCH_RG_ENV, raising=False)
    monkeypatch.delenv(sd.WORKSPACE_ENV, raising=False)


def test_the_heartbeat_is_table_0_of_arms_answer_in_utc_by_the_drills_one_query(_bench_names):
    arm, http = _arm(_arm_answer())
    at = arm.last_heartbeat(GONDOLIN)
    assert at == datetime(2026, 12, 8, 19, 43, 39, 767751, tzinfo=timezone.utc)
    assert at.utcoffset() == timedelta(0)
    [(method, url, params, body, headers)] = http.calls
    assert method == "post"
    assert url == (f"https://management.azure.com/subscriptions/{SUB}/resourceGroups/rg-celebrimbor/providers/"
                   "Microsoft.OperationalInsights/workspaces/law-celebrimbor-amonsul/api/query")
    assert params == {"api-version": "2017-01-01-preview"}
    assert body == {"query": f"Heartbeat | where _ResourceId =~ '{GONDOLIN}' "
                             f"{NO_FUTURE}| summarize LastSeen = max(TimeGenerated)", "timespan": "PT1H"}
    assert headers == {"Authorization": "Bearer a-token"}


def test_the_direct_apis_form_gives_the_same_hour(_bench_names):
    arm, _ = _arm(_direct_answer())
    assert arm.last_heartbeat(GONDOLIN) == datetime(2026, 12, 8, 19, 43, 39, 767751, tzinfo=timezone.utc)


@pytest.mark.parametrize("table_0", [
    {"Columns": [{"ColumnName": "LastSeen"}], "Rows": [[None]]},           # no VM matched: [[null]]
    {"Columns": [{"ColumnName": "LastSeen"}], "Rows": [[""]]},
    {"Columns": [{"ColumnName": "LastSeen"}], "Rows": [["not a time"]]},
    {"Columns": [{"ColumnName": "LastSeen"}], "Rows": []},
    {"Columns": [{"ColumnName": "Other"}], "Rows": [["2026-12-08T19:43:39Z"]]},
    {"Columns": [{"ColumnName": "LastSeen"}], "Rows": [["9999-12-31T23:59:59-01:00"]]},   # DRL1i
], ids=["null", "empty", "unreadable", "no-row", "no-column", "out-of-range-in-utc"])
def test_no_heartbeat_in_table_0_is_none_whatever_the_status_table_says(_bench_names, table_0):
    """ARM's answer when no VM matches (measured on 08/12): Table_0 ``[[null]]`` — and Table_2 still
    holds the query's hour, which is never taken for a Heartbeat."""
    answer = _arm_answer()
    answer["Tables"][0] = {**table_0, "TableName": "Table_0"}
    arm, _ = _arm(answer)
    assert arm.last_heartbeat(GONDOLIN) is None


def test_a_status_table_more_recent_than_table_0_is_never_the_heartbeat(_bench_names):
    arm, _ = _arm(_arm_answer("2026-12-08T18:00:00.0000001Z", status_at="2026-12-08T19:44:28.6377935Z"))
    assert arm.last_heartbeat(GONDOLIN) == datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)


def test_a_time_said_in_another_zone_is_given_back_in_utc(_bench_names):
    arm, _ = _arm(_arm_answer("2026-12-08T20:43:39+01:00"))
    at = arm.last_heartbeat(GONDOLIN)
    assert at == datetime(2026, 12, 8, 19, 43, 39, tzinfo=timezone.utc) and at.utcoffset() == timedelta(0)
    arm, _ = _arm(_arm_answer("2026-12-08T19:43:39"))
    assert arm.last_heartbeat(GONDOLIN) == datetime(2026, 12, 8, 19, 43, 39, tzinfo=timezone.utc)


def _stamp(at: datetime) -> str:
    """A time as ARM writes it: seven decimals, ``Z``."""
    return at.strftime("%Y-%m-%dT%H:%M:%S.%f") + "1Z"


def test_an_occurrence_whose_running_target_beats_plays_it_with_the_real_reader(tmp_path, _bench_names):
    """The occurrence of 08/12, replayed: the target up, its Heartbeat a minute old in ARM's form. Read
    by the drill's own reader (only ``requests`` is fake), the wire plays — it was skipped not_ready."""
    clock = Clock()
    world = World(tmp_path, clock, power="running")
    arm, http = _arm(lambda: _arm_answer(_stamp(clock() - timedelta(seconds=60)),
                                         status_at=_stamp(clock())))
    world.heartbeat = arm.last_heartbeat
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert out["state"] == "played", out
    assert occ.unready == {}
    assert world.started == [] and len(world.launched) == 1
    last = world.statuses[-1]
    assert last["codes"] == [] and [w["state"] for w in last["wires"]] == ["done"]
    assert da.read_pulse(world.pulses[-1])["last"]["state"] == "played"
    assert http.calls and all(c[1].endswith("/api/query") for c in http.calls)


def test_a_target_started_cold_plays_once_its_first_heartbeat_comes(tmp_path, _bench_names):
    """Started by the drill: ``[[null]]`` until its first Heartbeat, 54 s after the start (measured on
    08/12) — the wire plays, well within the 10 min."""
    clock = Clock()
    world = World(tmp_path, clock)

    def answer():
        if world.started and clock() >= world.started_at + timedelta(seconds=54):
            return _arm_answer(_stamp(world.started_at + timedelta(seconds=54)), status_at=_stamp(clock()))
        return _arm_answer(None, status_at=_stamp(clock()))
    arm, _ = _arm(answer)
    world.heartbeat = arm.last_heartbeat
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert out["state"] == "played", out
    assert world.started == [GONDOLIN] and len(world.launched) == 1
    assert clock.t - T0 < timedelta(minutes=10)


def test_a_target_that_never_beats_is_not_ready_though_the_status_table_is_fresh(tmp_path, _bench_names):
    """``[[null]]`` at every read, the query's status always of the minute: the wire is skipped not_ready
    after 10 min — the status table's hour is never a false freshness."""
    clock = Clock()
    world = World(tmp_path, clock, power="running")
    arm, _ = _arm(lambda: _arm_answer(None, status_at=_stamp(clock())))
    world.heartbeat = arm.last_heartbeat
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert (out["state"], out["code"]) == ("skipped", "not_ready"), out
    assert world.launched == [] and world.statuses[-1]["wires"][0]["code"] == "not_ready"
    assert clock.t - T0 >= timedelta(minutes=10)


# ── A Heartbeat fresh at the moment of each decision (DRL1i, #1903) ─────────────────────
# Found by the cross-review of DRL1h: a beat from the future made a target ready, and the floor of a
# running target's freshness stayed the drill's start while the reads were tried again.
TUESDAY_19 = datetime(2026, 12, 15, 19, 0, tzinfo=timezone.utc)


def _skipped_not_ready(out, world):
    assert (out["state"], out["code"]) == ("skipped", "not_ready"), out
    assert world.launched == [] and world.statuses[-1]["wires"][0]["code"] == "not_ready"
    assert da.read_pulse(world.pulses[-1])["last"]["code"] == "not_ready"


def test_a_target_whose_only_beat_is_from_the_future_is_not_ready(tmp_path, _bench_names):
    """Started cold at 19:00:00Z; ARM answers a ``LastSeen`` 5 min ahead of every read (its VM's clock
    runs ahead): never a Heartbeat — the wire is skipped not_ready, whatever ``since`` says."""
    clock = Clock(TUESDAY_19)
    world = World(tmp_path, clock)
    arm, _ = _arm(lambda: _arm_answer(_stamp(clock() + timedelta(minutes=5)) if world.started else None,
                                      status_at=_stamp(clock())))
    world.heartbeat = arm.last_heartbeat
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    _skipped_not_ready(out, world)
    assert world.started == [GONDOLIN]


def test_a_beat_from_the_future_never_hides_a_fresh_one_the_query_drops_it(tmp_path, _bench_names):
    """Two beats in the hour, one 5 min ahead and one a minute old: the query keeps those no later than
    now (+60 s) before its ``max`` — the fake applies the drill's clause as Log Analytics would — and the
    target is ready."""
    clock = Clock(TUESDAY_19)
    world = World(tmp_path, clock, power="running")
    http_ = {}

    def answer():
        query = http_["http"].calls[-1][3]["query"]
        beats = [clock() + timedelta(minutes=5), clock() - timedelta(seconds=60)]
        if NO_FUTURE in query:
            beats = [b for b in beats if b <= clock() + timedelta(seconds=60)]
        return _arm_answer(_stamp(max(beats)), status_at=_stamp(clock()))
    arm, http_["http"] = _arm(answer)
    world.heartbeat = arm.last_heartbeat
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert out["state"] == "played", out
    assert len(world.launched) == 1
    assert all(NO_FUTURE in c[3]["query"] for c in http_["http"].calls)


@pytest.mark.parametrize("ahead, played", [(timedelta(seconds=5), True), (timedelta(seconds=60), True),
                                           (timedelta(minutes=2), False), (timedelta(minutes=5), False)],
                         ids=["5s", "60s", "2min", "5min"])
def test_the_clocks_skew_is_one_heartbeat_period_never_minutes(tmp_path, ahead, played):
    """Orodruin's clock against ``TimeGenerated``: a beat up to 60 s ahead of the decision passes (the
    clocks of Azure differ by well under a second), one minutes ahead is no Heartbeat."""
    clock = Clock(TUESDAY_19)
    world = World(tmp_path, clock, power="running")
    world.heartbeat = lambda rid: clock() + ahead
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    if played:
        assert out["state"] == "played" and len(world.launched) == 1, out
    else:
        _skipped_not_ready(out, world)


def _then(*answers):
    """ARM's answers in turn, the last one again: an exception is raised, a body given."""
    left = list(answers)

    def answer():
        a = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(a, Exception):
            raise a
        return a
    return answer


def test_the_freshness_floor_moves_with_each_read_never_the_drills_start(tmp_path, _bench_names):
    """A target up, the drill at 19:00:00Z, 10 min and 30 s between reads: the first read fails (503),
    the next says 18:50:01Z — at 19:00:30Z a beat 10 min 29 s old, older than the budget then: not ready,
    though it is younger than the 18:50:00Z of the drill's start."""
    clock = Clock(TUESDAY_19)
    world = World(tmp_path, clock, power="running")
    arm, http = _arm(_then(RuntimeError("HTTP 503"), _arm_answer("2026-12-15T18:50:01Z")))
    world.heartbeat = arm.last_heartbeat
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    _skipped_not_ready(out, world)
    assert world.started == [] and len(http.calls) > 2


def test_a_fresh_beat_after_a_stale_one_makes_the_target_ready(tmp_path, _bench_names):
    """The same reads, then a beat 30 s old at 19:01:00Z: ready at the third read, not before."""
    clock = Clock(TUESDAY_19)
    world = World(tmp_path, clock, power="running")
    arm, http = _arm(_then(RuntimeError("HTTP 503"), _arm_answer("2026-12-15T18:50:01Z"),
                           _arm_answer("2026-12-15T19:00:30Z")))
    world.heartbeat = arm.last_heartbeat
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert out["state"] == "played", out
    assert len(world.launched) == 1 and len(http.calls) == 3


# ── A cold start's floor held, and the beat dropped said (DRL1j, #1905) ─────────────────
# Found by the review of DRL1i: no test held a cold start's floor (its start, not the budget alone),
# and a beat read but dropped gave the reason of no beat at all — a skip from a clock read again by hand.


def _dropped(lines):
    return [line for line in lines if "Heartbeat" in line and "dropped" in line]


def _skip_said(lines):
    """The reason the runner says for the wire skipped not_ready."""
    said = [line for line in lines if "skipped — not_ready: vm-celebrimbor-gondolin: " in line]
    assert len(said) == 1, lines
    return said[0]


def test_a_cold_start_never_takes_the_beat_from_before_its_start(tmp_path):
    """gondolin stopped 3 min before the occurrence (a fault of Gothmog's, a stop by hand): its last beat,
    younger than the 10 min budget, is from before the drill started it — no beat of this start. The wire
    is skipped not_ready, never played on a VM whose agent does not beat yet."""
    clock = Clock()
    world = World(tmp_path, clock)            # deallocated: the drill starts it
    world.heartbeat = lambda rid: T0 - timedelta(minutes=3)   # its last beat before it stopped
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert world.started == [GONDOLIN], out
    assert (out["state"], out["code"]) == ("skipped", "not_ready"), out
    assert world.launched == []


def test_a_cold_start_takes_its_first_beat_after_its_start_and_says_the_one_before_dropped(tmp_path):
    """The same stop, then the agent's first beat 90 s after the start: ready at the read that sees it
    (the fourth, 30 s apart), the wire played. The beat from before the start is said once, with the
    floor it misses — the start's hour, 19:05:00Z — and the ceiling of the first read."""
    clock = Clock()
    world = World(tmp_path, clock)
    reads = []

    def heartbeat(rid):
        reads.append(clock())
        first = world.started_at + timedelta(seconds=90)
        return first if clock() >= first else T0 - timedelta(minutes=3)
    world.heartbeat = heartbeat
    lines: list[str] = []
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock, say=lines.append)
    out = occ.run()
    assert out["state"] == "played", out
    assert world.started == [GONDOLIN] and len(world.launched) == 1
    assert world.started_at == T0 and len(reads) == 4
    assert _dropped(lines) == ["[drill] vm-celebrimbor-gondolin: Heartbeat 2026-11-17T19:02:00Z dropped, "
                               "before its floor — floor 2026-11-17T19:05:00Z, now + 60 s 2026-11-17T19:06:01Z"]


def _never_ready(tmp_path, beat):
    """A running target whose every read gives ``beat(now)``: the occurrence, its lines, its reads."""
    clock = Clock(TUESDAY_19)
    world = World(tmp_path, clock, power="running")
    reads = []

    def heartbeat(rid):
        reads.append(clock())
        return beat(clock())
    world.heartbeat = heartbeat
    lines: list[str] = []
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock, say=lines.append)
    out = occ.run()
    _skipped_not_ready(out, world)
    return out, world, lines, reads


def test_a_beat_from_the_future_is_said_once_with_the_ceiling_it_passes(tmp_path):
    """Every read 5 min ahead, 10 min of reads 30 s apart: one line, at the first read (19:00:00Z), the
    beat, its floor and the ceiling it passes — never one at each read; the skip's reason names it."""
    out, world, lines, reads = _never_ready(tmp_path, lambda now: now + timedelta(minutes=5))
    assert len(reads) == 21
    assert _dropped(lines) == ["[drill] vm-celebrimbor-gondolin: Heartbeat 2026-12-15T19:05:00Z dropped, "
                               "after now + 60 s — floor 2026-12-15T18:50:00Z, now + 60 s 2026-12-15T19:01:00Z"]
    why = _skip_said(lines)
    assert "no fresh Heartbeat within 10 min" in why and "after now + 60 s" in why, why
    assert "2026-12-15T19:15:00Z" in why, why     # the last beat read, at 19:10:00Z


def test_a_beat_too_old_is_said_once_with_the_floor_it_misses(tmp_path):
    """Every read 11 min old: one line, the floor of the first read (10 min before it) missed, never the
    ceiling; the skip's reason names it."""
    out, world, lines, reads = _never_ready(tmp_path, lambda now: now - timedelta(minutes=11))
    assert len(reads) == 21
    assert _dropped(lines) == ["[drill] vm-celebrimbor-gondolin: Heartbeat 2026-12-15T18:49:00Z dropped, "
                               "before its floor — floor 2026-12-15T18:50:00Z, now + 60 s 2026-12-15T19:01:00Z"]
    why = _skip_said(lines)
    assert "before its floor" in why and "after now" not in why, why


def test_one_line_per_bound_missed_over_the_whole_wait(tmp_path):
    """§3.1 (DRL1j, held by DRL2f): a line per bound missed over a target's whole wait, never per read —
    reads too old until 19:03, from the future until 19:06, too old again until the end: two lines, one
    per bound, each at the first read that missed it; the reason names the last beat read."""
    def beat(now):
        ahead = TUESDAY_19 + timedelta(minutes=3) <= now < TUESDAY_19 + timedelta(minutes=6)
        return now + timedelta(minutes=5) if ahead else now - timedelta(minutes=11)
    out, world, lines, reads = _never_ready(tmp_path, beat)
    assert len(reads) == 21
    assert _dropped(lines) == [
        "[drill] vm-celebrimbor-gondolin: Heartbeat 2026-12-15T18:49:00Z dropped, before its floor — "
        "floor 2026-12-15T18:50:00Z, now + 60 s 2026-12-15T19:01:00Z",
        "[drill] vm-celebrimbor-gondolin: Heartbeat 2026-12-15T19:08:00Z dropped, after now + 60 s — "
        "floor 2026-12-15T18:53:00Z, now + 60 s 2026-12-15T19:04:00Z"]
    why = _skip_said(lines)
    assert "2026-12-15T18:59:00Z, before its floor" in why, why     # the last beat read, at 19:10:00Z


def test_no_beat_read_keeps_the_reason_of_no_heartbeat_and_says_no_beat_dropped(tmp_path):
    out, world, lines, reads = _never_ready(tmp_path, lambda now: None)
    assert _dropped(lines) == []
    assert _skip_said(lines).endswith("vm-celebrimbor-gondolin: no fresh Heartbeat within 10 min")


def test_a_target_retagged_production_before_its_wire_is_refused_by_the_recheck(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock, power="running")
    world.retag_at = 3   # read at the first judgment, at the run's, then before the wire
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert out["state"] == "skipped" and out["code"] == "refused_now"
    assert world.launched == []


# ── SIGTERM (§3.1, the service's stop) ───────────────────────────────────────────────

class Sleeper:
    """A wire that sleeps: it ends ``after`` seconds after SIGTERM, or never (None)."""

    def __init__(self, clock, after=5.0):
        self.clock, self.after = clock, after
        self.signals, self.killed, self.term_at = [], False, None
        self.returncode = None

    def wait(self, timeout=None):
        if self.killed:
            self.returncode = -9
            return -9
        if self.term_at is not None and self.after is not None and self.clock.mono - self.term_at >= self.after:
            self.returncode = 143
            return 143
        self.clock.sleep(timeout or 1.0)
        if self.on_tick:
            self.on_tick()
        raise subprocess.TimeoutExpired("annatar", timeout)

    on_tick = None

    def send_signal(self, sig):
        self.signals.append(sig)
        self.term_at = self.clock.mono

    def kill(self):
        self.killed = True


def _stopping(tmp_path, after):
    clock = Clock()
    occ, world, _, _ = _occurrence(tmp_path, clock=clock)
    child = Sleeper(clock, after)
    ticks = {"n": 0}

    def tick():
        ticks["n"] += 1
        if ticks["n"] == 3:
            occ.on_term()    # systemd's stop, while the wire is awaited: never a raise
    child.on_tick = tick
    occ.popen = lambda argv, env=None, pass_fds=(): child
    return occ, world, child, clock


def test_sigterm_during_a_wire_is_relayed_awaited_and_the_occurrence_is_stopped(tmp_path):
    import signal
    occ, world, child, clock = _stopping(tmp_path, after=5.0)
    out = occ.run()
    assert out["state"] == "stopped"
    assert child.signals == [signal.SIGTERM] and not child.killed
    # Awaited to its end (its window closed, its cleanup run): never left as the handler raised.
    assert child.returncode == 143
    assert da.read_pulse(world.pulses[-1])["last"]["state"] == "stopped"
    # The request, its wire failed, finished: the runner ran nothing after it.
    assert world.statuses[-1]["state"] == "finished" and world.statuses[-1]["wires"][0]["state"] == "failed"


def test_a_wire_that_ignores_sigterm_is_killed_only_after_75_s(tmp_path):
    occ, world, child, clock = _stopping(tmp_path, after=None)
    out = occ.run()
    assert out["state"] == "stopped" and child.killed
    assert clock.mono - child.term_at >= sd.STOP_WAIT_S


def test_sigterm_outside_a_wire_raises_and_the_occurrence_is_stopped(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    occ, *_ = _occurrence(tmp_path, world=world, clock=clock)
    orig = world.power

    def power(rid):
        occ.on_term()
        return orig(rid)

    occ.power = power
    out = occ.run()
    assert out["state"] == "stopped" and world.started == [] and world.launched == []


def test_sigterm_before_a_wire_launches_nothing(tmp_path):
    occ, world, *_ = _occurrence(tmp_path)
    occ.stop_at = 1.0
    with pytest.raises(sd.Stopped):
        occ.launch(["annatar", "wire", "T1136.001", GONDOLIN, "--request", "r-x"], {})
    assert world.launched == []


def test_the_registry_is_read_once_the_lock_is_held_never_before(tmp_path):
    """Another occurrence played this slot, then released the lock just as this one takes it: read
    under the lock, its line is seen — already_played; read before, both would play."""
    import contextlib
    path = sd.registry_path(tmp_path / "runs")

    @contextlib.contextmanager
    def lock(what):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"drill": "banc-hebdo", "sha256": SHA, "occurrence": T0.replace(minute=0).isoformat(),
                                    "played": (T0 - timedelta(minutes=1)).isoformat()}) + "\n")
        yield 7

    occ, world, *_ = _occurrence(tmp_path, lock=lock)
    out = occ.run()
    assert (out["state"], out["code"]) == ("refused", "already_played"), out
    assert world.launched == [] and world.started == []


def test_the_permit_is_rewritten_by_default_only_over_the_blob_read(tmp_path, monkeypatch):
    """The occurrence's own writer (not a fake): the ETag read handed to the channel as If-Match."""
    from eregion_core import exercise_channel as xc
    seen = {}

    def publish_drill(name, doc, **kw):
        seen.update(name=name, **kw)
        return True

    monkeypatch.setattr(xc, "publish_drill", publish_drill)
    occ = sd.Occurrence(armed_file=tmp_path / "armed.json", catalog=load_catalog(), runs_dir=tmp_path / "runs",
                        power=lambda r: "", start=lambda r: None, heartbeat=lambda r: None)
    occ.write_permit(_permit(), '"e7"')
    assert seen == {"name": xc.PERMIT_BLOB, "if_match": '"e7"'}


def test_a_conditional_write_of_the_channel_sends_if_match_and_a_412_is_changed():
    from types import SimpleNamespace

    from eregion_core import exercise_channel as xc
    cred = SimpleNamespace(get_token=lambda scope: SimpleNamespace(token="tok"))
    sent = []

    def put(url, headers=None, data=None, timeout=None):
        sent.append(headers)
        return SimpleNamespace(ok=False, status_code=412)

    with pytest.raises(Changed):
        xc.publish_drill(xc.PERMIT_BLOB, _permit(), if_match='"e1"', channel="https://storodruin.blob.core.windows.net/exercises",
                         credential=cred, put=put)
    assert sent[0]["If-Match"] == '"e1"'


@pytest.mark.parametrize("reader", ["read_permit", "list_vms", "power", "heartbeat"])
def test_sigterm_during_a_read_that_takes_any_error_is_stopped_never_its_refusal(tmp_path, reader):
    """A read that takes ``Exception`` (the permit, the VMs, the power, the Heartbeat) never turns
    systemd's stop into permit_mismatch, not_placed or not_ready."""
    clock = Clock()
    world = World(tmp_path, clock, power="running")
    occ, world, permits, _ = _occurrence(tmp_path, world=world, clock=clock)
    orig = getattr(occ, reader)

    def stopped(*a):
        occ.on_term()
        return orig(*a)

    setattr(occ, reader, stopped)
    out = occ.run()
    assert (out["state"], out["code"]) == ("stopped", "stopped"), out
    assert da.read_pulse(world.pulses[-1])["last"]["state"] == "stopped"
    assert world.launched == []


def test_sigterm_said_by_a_refusal_is_still_stopped(tmp_path):
    """SIGTERM noted, then a refusal that took it (a reader that swallowed it): stopped, the code
    the refusal would have said given after it."""
    occ, world, *_ = _occurrence(tmp_path)

    def vms():
        occ.stop_at = 1.0   # the signal noted, its raise swallowed by a reader
        raise RuntimeError("HTTP 503")

    occ.list_vms = vms
    out = occ.run()
    assert (out["state"], out["code"]) == ("stopped", "stopped")
    assert "HTTP 503" in out["why"] and world.started == []


def test_sigterm_between_the_wires_popen_and_its_handle_is_relayed_never_raised(tmp_path):
    import signal
    clock = Clock()
    occ, world, _, _ = _occurrence(tmp_path, clock=clock)
    child = Sleeper(clock, after=5.0)

    def popen(argv, env=None, pass_fds=()):
        occ.on_term()   # the wire forked, its handle not yet kept: never a raise here
        return child

    occ.popen = popen
    out = occ.run()
    assert out["state"] == "stopped" and child.signals == [signal.SIGTERM] and not child.killed


def test_a_second_sigterm_outside_a_wire_never_raises_from_the_handler(tmp_path):
    occ, *_ = _occurrence(tmp_path)
    with pytest.raises(sd.Stopped):
        occ.on_term()
    occ.on_term()   # the pulse being written: noted, never raised


@pytest.mark.parametrize("breaks", ["start", "journal", "cap"])
def test_a_target_whose_start_fails_is_not_ready_and_the_occurrence_is_said(tmp_path, breaks):
    """The start of a target fails (ARM's 409, the journal unwritable, the cap reached): its wire
    skipped not_ready, the request's status and the pulse published — never a crash in silence."""
    clock = Clock()
    world = World(tmp_path, clock)
    if breaks == "start":
        def start(rid):
            world.events.append("start")
            raise RuntimeError("HTTP 409 on POST …/start")
        world.start = start
    else:
        orig = world.arm

        def arm(run_id, injector, verdict=None, request=""):
            v, s = orig(run_id, injector, verdict, request)

            def before_call(*a, **k):
                raise OSError("the journal cannot be written") if breaks == "journal" else \
                    orodruin.CapReached("the cap is reached")
            s.before_call = before_call
            return v, s
        world.arm = arm
    occ, world, *_ = _occurrence(tmp_path, world=world, clock=clock)
    out = occ.run()
    assert (out["state"], out["code"]) == ("skipped", "not_ready"), out
    assert world.launched == []
    assert world.started == [] and ("start" in world.events) == (breaks == "start")
    assert world.statuses[-1]["wires"][0]["code"] == "not_ready"
    assert da.read_pulse(world.pulses[-1])["last"]["code"] == "not_ready"
    # Never journaled, never counted: the start that did not happen leaves the cap whole.
    assert occ.start_calls == (1 if breaks == "start" else 0)


def test_an_occurrence_that_breaks_after_its_registry_is_said_failed(tmp_path):
    clock = Clock()
    world = World(tmp_path, clock)
    occ, world, *_ = _occurrence(tmp_path, world=world, clock=clock)

    def isolated(rid):
        raise KeyError("the isolation's reader broke")

    occ.isolated = isolated
    out = occ.run()
    assert (out["state"], out["code"]) == ("failed", "crashed")
    assert da.read_pulse(world.pulses[-1])["last"]["code"] == "crashed" and world.started == []


def test_a_registry_line_without_its_time_zone_plays_nothing(tmp_path):
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"drill": "banc-hebdo", "sha256": SHA, "occurrence": "",
                                "played": "2026-11-10T19:01:00"}) + "\n")
    occ, world, *_ = _occurrence(tmp_path)
    out = occ.run()
    assert (out["state"], out["code"]) == ("refused", "too_soon") and "time zone" in out["why"]
    assert world.launched == [] and world.started == []


@pytest.mark.parametrize("slot", [None, "", 5, "a slot"])
def test_a_registry_line_whose_slot_holds_no_time_plays_nothing(tmp_path, slot):
    """A line that carries ``occurrence`` with nothing readable in it — null, empty, a number — is a
    registry that cannot be read: nothing plays, the reason said (DRL2d). Only a line without the key,
    of an older image, names no slot."""
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"played": "2026-11-03T19:05:00+00:00", "occurrence": slot}) + "\n")
    occ, world, *_ = _occurrence(tmp_path)
    out = occ.run()
    assert (out["state"], out["code"]) == ("refused", "too_soon"), out
    assert "cannot be read" in out["why"] and repr(slot) in out["why"], out
    assert world.launched == [] and world.started == [] and len(_registry(tmp_path)) == 1
    assert da.read_pulse(world.pulses[-1])["last"]["code"] == "too_soon"


def test_a_registry_line_without_the_slots_key_plays_as_before(tmp_path):
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"played": "2026-11-03T19:05:00+00:00"}) + "\n")
    occ, world, *_ = _occurrence(tmp_path)
    assert occ.run()["state"] == "played"
    assert [r.get("occurrence") for r in _registry(tmp_path)] == [None, T0.replace(minute=0).isoformat()]


def test_the_slots_window_is_checked_again_once_the_lock_is_held(tmp_path):
    """In at 19:29:59, within the slot's 30 min; the permit's rewrite takes 2 s: under the lock it is
    19:30:01, past the window — nothing plays, nothing is registered (DRL2d)."""
    clock = Clock(T0.replace(minute=29, second=59))
    permits = Permits(_permit())
    permits.before_write = lambda: clock.sleep(2)
    occ, world, *_ = _occurrence(tmp_path, clock=clock, permits=permits)
    out = occ.run()
    assert (out["state"], out["code"]) == ("refused", "off_schedule"), out
    assert "19:30:01" in out["why"] and "lock" in out["why"]
    assert _registry(tmp_path) == [] and world.launched == [] and world.started == []
    assert da.read_pulse(world.pulses[-1])["last"]["code"] == "off_schedule"


class Ticking(Clock):
    """A clock that moves one second each time it is read."""

    def __call__(self):
        t = self.t
        self.t += timedelta(seconds=1)
        return t


@pytest.mark.parametrize("second", range(50, 60))
def test_an_occurrence_never_registers_out_of_its_slots_window_whatever_the_clock(tmp_path, second):
    """One read of the clock under the lock for the window, the 23 h and the hour written: whatever
    the clock does in between, the registry never says an hour past the slot's 30 min (DRL2d)."""
    clock = Ticking(T0.replace(minute=29, second=second))
    occ, world, *_ = _occurrence(tmp_path, clock=clock)
    out = occ.run()
    rows = _registry(tmp_path)
    if out["code"] == "off_schedule":
        assert rows == [] and world.launched == []
        return
    assert len(rows) == 1, out
    played = datetime.fromisoformat(rows[0]["played"])
    assert 0 <= (played - T0.replace(minute=0)).total_seconds() <= sd.WINDOW_S, rows


def test_the_dry_check_reads_the_drills_directory_it_is_given(tmp_path):
    other = tmp_path / "drills"
    other.mkdir()
    text = SHIPPED.read_text() + "\n# a comment: another fingerprint\n"
    (other / "banc-hebdo.yaml").write_text(text)
    lines, _ = sd.check("banc-hebdo", [], now=lambda: T0, catalog=load_catalog(), drills_dir=other,
                        contract=lambda: orodruin.Verdict(orodruin.ARMED, [], dict(CAP)),
                        watch=lambda: "", read_permit=lambda: (None, ""))
    assert dr.fingerprint(text.encode())[:12] in lines[0]
    assert SHA[:12] not in lines[0]


# ── The schedule's reader (eregion_core/drill.py) ────────────────────────────────────

def _doc(**over):
    doc = yaml.safe_load(SHIPPED.read_text())
    doc.update(over)
    return doc


def test_the_weekly_drill_reads_with_its_schedule():
    d, sha = dr.loaded(SHIPPED, dr.SHIPPED)
    assert sha == SHA
    assert d.schedule == dr.Schedule("tue", "19:00", 6, 1800)
    assert d.schedule.on_calendar() == "Tue *-*-* 19:00:00 UTC"
    assert d.schedule.occurrence(T0) == T0.replace(minute=0)
    assert d.schedule.occurrence(T0.replace(hour=18)) == T0.replace(minute=0) - timedelta(days=7)


@pytest.mark.parametrize("schedule, said", [
    ({"day": "tuesday", "at": "19:00", "max_injections": 6, "max_run_s": 1800}, "day"),
    ({"day": "tue", "at": "7pm", "max_injections": 6, "max_run_s": 1800}, "HH:MM"),
    ({"day": "tue", "at": "24:00", "max_injections": 6, "max_run_s": 1800}, "HH:MM"),
    ({"day": "tue", "at": "19:00", "max_injections": 21, "max_run_s": 1800}, "CEILING_INJECTIONS"),
    ({"day": "tue", "at": "19:00", "max_injections": 6, "max_run_s": 7201}, "CEILING_RUN_S"),
    ({"day": "tue", "at": "19:00", "max_injections": True, "max_run_s": 1800}, "max_injections"),
    ({"day": "tue", "at": "19:00", "max_injections": 6}, "lacks"),
    ({"day": "tue", "at": "19:00", "max_injections": 6, "max_run_s": 1800, "targets": "all"}, "never holds"),
])
def test_a_schedule_awry_is_refused(schedule, said):
    with pytest.raises(dr.DrillRefused, match=said):
        dr.read(_doc(schedule=schedule), dr.SHIPPED)


@pytest.mark.parametrize("wires, said", [
    ([{"experiment": "T1136.001", "target": {"zone": "production"}}], "bench"),
    ([{"experiment": "T1136.001", "target": {"zone": "twin"}}], "bench"),
    ([{"experiment": "T1486", "target": {"zone": "bench"}}], "not declared non-destructive"),
    ([{"experiment": "T1070.002", "target": {"zone": "bench"}}], "not declared non-destructive"),
    ([{"experiment": "vm-shutdown", "target": {"zone": "bench"}}], "not a technique"),
    ([{"experiment": "T1110.001", "target": {"zone": "bench"}}], "public library"),
    ([{"experiment": "T9999", "target": {"zone": "bench"}}], "catalogue"),
])
def test_a_scheduled_drill_plays_a_public_non_destructive_technique_on_the_bench_alone(wires, said):
    with pytest.raises(dr.DrillRefused, match=said):
        dr.read(_doc(wires=wires), dr.SHIPPED, load_catalog())


def test_only_a_shipped_drill_is_scheduled_and_the_others_shipped_carry_none():
    inst = {"name": "mine", "author": "operator", "updated": "2026-11-01T00:00:00+00:00",
            "schedule": _doc()["schedule"], "wires": [{"experiment": "T1136.001", "target": {"name": "vm-x"}}]}
    with pytest.raises(dr.DrillRefused, match="only a shipped drill"):
        dr.read(inst, dr.INSTANCE)
    for name in ("sentinelle", "bl1-reponse"):
        assert dr.load_file(dr.shipped_dir() / f"{name}.yaml", dr.SHIPPED).schedule is None
        doc = yaml.safe_load((dr.shipped_dir() / f"{name}.yaml").read_text())
        with pytest.raises(dr.DrillRefused):
            dr.read({**doc, "schedule": _doc()["schedule"]}, dr.SHIPPED)


def test_the_fingerprint_is_the_whole_file_byte_for_byte(tmp_path):
    copy = tmp_path / "banc-hebdo.yaml"
    copy.write_bytes(SHIPPED.read_bytes() + b"# a comment\n")
    assert dr.loaded(copy, dr.SHIPPED)[1] != SHA


def test_the_image_catalogue_is_read_again_at_each_occurrence(tmp_path):
    from dataclasses import replace
    catalog = load_catalog()
    catalog["T1136.001"] = replace(catalog["T1136.001"], destructive=True)
    clock = Clock()
    occ, world, permits, _ = _occurrence(tmp_path, clock=clock)
    occ.catalog = catalog
    out = occ.run()
    assert out["code"] in ("drill_changed", "not_eligible")
    assert world.launched == [] and permits.writes == []


# ── The runner's zones and the plan's not_bench (exercise_plan, exercise_runner) ────

def test_the_plan_refuses_a_zone_outside_the_ones_given_and_dg_b_by_default_is_unchanged():
    t = {GONDOLIN.lower(): Target(GONDOLIN, BENCH_RG, dict(PROD_TAGS))}
    catalog = load_catalog()
    assert plan([("T1136.001", GONDOLIN)], t, catalog=catalog)[0].code == ""
    assert plan([("T1136.001", GONDOLIN)], t, catalog=catalog, zones=("bench",))[0].code == "not_bench"
    assert "not_bench" in __import__("eregion_core.exercise_plan", fromlist=["REFUSALS"]).REFUSALS
    assert "not_ready" in er.SKIPS


def test_the_runners_recheck_holds_its_zones_before_each_wire(tmp_path):
    reads = {"n": 0}

    def read_target(rid):
        reads["n"] += 1
        return Target(rid, BENCH_RG, dict(PROD_TAGS if reads["n"] > 1 else BENCH_TAGS)), "vm-celebrimbor-gondolin"

    launched = []
    r = er.Runner(check=lambda: orodruin.Verdict(orodruin.ARMED, [], dict(CAP)), watch=lambda: "",
                  read_target=read_target, fault_targets=lambda: {}, isolated=lambda rid: "",
                  launch=lambda argv, env: launched.append(argv) or 0, publish=lambda s: None,
                  publish_contract=lambda v: None, catalog=load_catalog(), runs_dir=tmp_path / "runs",
                  say=lambda *_: None, zones=("bench",))
    status = r.run(xr.new([("T1136.001", GONDOLIN)]), {})
    assert launched == [] and status.wires[0].code == "refused_now"


def test_a_window_of_a_wire_is_bounded_by_the_time_its_runner_left_it():
    from eregion_core.exercise import MAX_DURATION_S, wire_window_s
    assert wire_window_s({"EREGION_MAX_RUN_S": "1500"}) == 1800
    assert wire_window_s({"EREGION_MAX_RUN_S": str(MAX_DURATION_S)}) == MAX_DURATION_S
    assert wire_window_s({}) == MAX_DURATION_S
    assert wire_window_s({"EREGION_MAX_RUN_S": "x"}) == MAX_DURATION_S


@pytest.mark.parametrize("change", [{"name": "Banc"}, {"sha256": "x"}, {"occurrence": "tuesday"},
                                    {"target": GONDOLIN}])
def test_the_statuss_drill_is_read_exactly(change):
    doc = {"request": "r-20261117T190500Z-abcdef", "state": "finished", "at": T0.isoformat(), "codes": [],
           "wires": [], "drill": {"name": "banc-hebdo", "sha256": SHA, "occurrence": T0.isoformat(), **change}}
    with pytest.raises(xr.RequestRefused):
        xr.read_status(doc)


# ── The arming's documents (eregion_core/drill_arming.py) ───────────────────────────

@pytest.mark.parametrize("targets", [["all"], [], ["ALL"], ["vm-a", "VM-A"], ["/subscriptions/x"]])
def test_an_arming_names_its_vms_never_all(targets):
    with pytest.raises(da.ArmingRefused):
        da.read_armed({"drill": "banc-hebdo", "sha256": SHA, "targets": targets, "armed_at": ARMED_AT, "image": ""})


@pytest.mark.parametrize("value", ["all", "", "vm-a,all", " , "])
def test_targets_all_is_refused_at_the_arming(value):
    with pytest.raises(da.ArmingRefused):
        da.parse_targets(value)


def test_the_permit_is_the_armings_name_fingerprint_and_time_nothing_else():
    armed = {"drill": "banc-hebdo", "sha256": SHA, "targets": ["vm-a"], "armed_at": ARMED_AT, "image": "x"}
    assert da.permit_of(armed) == {"drill": "banc-hebdo", "sha256": SHA, "armed_at": ARMED_AT}
    with pytest.raises(da.ArmingRefused):
        da.read_permit({**da.permit_of(armed), "targets": ["vm-a"]})


# ── The rhythm armed, within the image's cap (DRL2a, docs/design/drill-rythme.md) ─────

# The shipped drill's fingerprint as the bench's arming in place (DRL1) names it: DRL2a changes no
# byte of the file, so that arming keeps playing without a re-arming (Q-R4). A change of the file
# disarms the bench (drill_changed): change this only with a re-arming said in the release.
SHA_DRL1 = "633404592660d5c7b2c39b9210b7abb38b0e7e0e1ded2a5b2707da9c24a38db4"
FRI = T0 + timedelta(days=3)   # Friday 20/11/2026, 19:05 UTC


def _rhythmic(tmp_path, days, at="19:00", *, permit=None, clock=None, world=None):
    """An occurrence under an arming that gives its rhythm (DAYS=, AT=), its permit the arming's
    unless another is given."""
    clock = clock or Clock()
    occ, world, permits, clock = _occurrence(
        tmp_path, armed=False, clock=clock, world=world,
        permits=Permits(permit if permit is not None else _permit(days=days, at=at)))
    _armed(tmp_path, days=days, at=at)
    return occ, world, permits, clock


def test_a_drl1_arming_and_permit_play_at_the_files_rhythm_unchanged(tmp_path):
    """The bench's arming in place (no days, no at) with the new image: Tuesday 19:00, the drill
    file's — nothing to re-arm, its fingerprint the one armed, its pulse without a rhythm."""
    assert SHA == SHA_DRL1
    occ, world, permits, _ = _occurrence(tmp_path)
    out = occ.run()
    assert out["state"] == "played", out
    pulse = da.read_pulse(world.pulses[-1])
    assert "rhythm" not in pulse
    assert pulse["next"] == (T0.replace(minute=0) + timedelta(days=7)).isoformat()
    assert permits.writes == [(_permit(), '"e1"')]
    fp = sd.fingerprint("banc-hebdo")
    assert (fp["sha256"], fp["day"], fp["days"], fp["at"]) == (SHA_DRL1, "tue", ["tue"], "19:00")
    assert fp["on_calendar"] == "Tue *-*-* 19:00:00 UTC"


def test_a_drl1_arming_on_friday_is_off_schedule_and_one_of_tue_fri_plays(tmp_path):
    occ, world, *_ = _occurrence(tmp_path, clock=Clock(FRI))
    out = occ.run()
    assert out["code"] == "off_schedule" and "tue 19:00" in out["why"]
    assert world.events == [] and _registry(tmp_path) == []
    occ, world, *_ = _rhythmic(tmp_path / "b", ["tue"], clock=Clock(FRI))
    assert occ.run()["code"] == "off_schedule"
    occ, world, *_ = _rhythmic(tmp_path / "c", ["tue", "fri"], clock=Clock(FRI))
    assert occ.run()["state"] == "played"
    reg = _registry(tmp_path / "c")
    assert [r["occurrence"] for r in reg] == [FRI.replace(minute=0).isoformat()]


def test_a_rhythm_of_two_days_says_its_next_day_never_a_week_away(tmp_path):
    occ, world, *_ = _rhythmic(tmp_path, ["tue", "fri"])
    assert occ.run()["state"] == "played"
    pulse = da.read_pulse(world.pulses[-1])
    assert pulse["next"] == FRI.replace(minute=0).isoformat()
    assert pulse["rhythm"] == {"days": ["tue", "fri"], "at": "19:00"}
    assert pulse["last"]["occurrence"] == T0.replace(minute=0).isoformat()


def test_a_daily_rhythm_played_22_h_50_ago_on_yesterdays_slot_is_too_soon(tmp_path):
    """Yesterday's slot started late (or a clock that lied): 22 h 50 before this one. Not this slot,
    so never already_played — the 23 h hold it: one a day at most (Q-R3)."""
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"drill": "banc-hebdo", "sha256": SHA,
                                "occurrence": (T0.replace(minute=0) - timedelta(days=1)).isoformat(),
                                "played": (T0 - timedelta(hours=22, minutes=50)).isoformat()}) + "\n")
    occ, world, *_ = _rhythmic(tmp_path, list(dr.DAYS))
    out = occ.run()
    assert (out["state"], out["code"]) == ("refused", "too_soon"), out
    assert world.launched == [] and world.started == [] and len(_registry(tmp_path)) == 1
    assert da.read_pulse(world.pulses[-1])["last"]["code"] == "too_soon"


def test_a_slot_played_is_never_played_again_though_its_line_is_weeks_old(tmp_path):
    """The registry names this very slot, played (a clock that lied) two weeks before it: the 23 h
    are long past, the slot is played — already_played (Q-R3, Q-R6)."""
    path = sd.registry_path(tmp_path / "runs")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"drill": "banc-hebdo", "sha256": SHA, "occurrence": T0.replace(minute=0).isoformat(),
                                "played": (T0 - timedelta(days=14)).isoformat()}) + "\n")
    occ, world, *_ = _occurrence(tmp_path)
    out = occ.run()
    assert (out["state"], out["code"]) == ("refused", "already_played"), out
    assert world.launched == [] and world.started == [] and len(_registry(tmp_path)) == 1


def test_seven_days_armed_play_once_a_day_never_twice(tmp_path):
    every = list(dr.DAYS)
    occ, world, *_ = _rhythmic(tmp_path, every)
    assert occ.run()["state"] == "played"
    again, world2, *_ = _rhythmic(tmp_path, every, clock=Clock(T0 + timedelta(minutes=20)))
    assert again.run()["code"] == "already_played" and world2.launched == []
    nxt, world3, *_ = _rhythmic(tmp_path, every, clock=Clock(T0 + timedelta(days=1)))
    assert nxt.run()["state"] == "played" and world3.launched
    assert [r["occurrence"] for r in _registry(tmp_path)] == [
        T0.replace(minute=0).isoformat(), (T0.replace(minute=0) + timedelta(days=1)).isoformat()]
    assert da.read_pulse(world3.pulses[-1])["next"] == (T0.replace(minute=0) + timedelta(days=2)).isoformat()


@pytest.mark.parametrize("days, at", [
    (["tue", "tue"], "19:00"), (["tue", "fri", "tue"], "19:00"), ([], "19:00"), (list(dr.DAYS) + ["mon"], "19:00"),
    (["fri", "tue"], "19:00"), (["tuesday"], "19:00"), ("tue", "19:00"), (["tue"], "25:00"), (["tue"], "7pm"),
    (["tue"], 1900),
])
def test_an_arming_out_of_the_images_cap_is_disarmed_and_nothing_runs(tmp_path, days, at):
    said = []
    occ, world, permits, _ = _occurrence(tmp_path, armed=False, say=said.append)
    _armed(tmp_path, days=days, at=at)
    out = occ.run()
    assert out["code"] == "disarmed" and "image's cap" in out["why"], out
    assert world.pulses == [] and permits.reads == 0 and _registry(tmp_path) == [] and world.events == []
    assert any("disarmed" in s for s in said)


@pytest.mark.parametrize("over", [{"days": ["tue"]}, {"at": "19:00"}])
def test_an_arming_holding_half_a_rhythm_is_disarmed(tmp_path, over):
    occ, world, *_ = _occurrence(tmp_path, armed=False)
    _armed(tmp_path, **over)
    out = occ.run()
    assert out["code"] == "disarmed" and "both or neither" in out["why"]
    assert world.pulses == []


def test_a_permit_of_another_rhythm_than_the_armings_is_refused_and_says_it(tmp_path):
    """The arming says tue,fri, the permit in the channel tue alone (another arming's, or written by
    hand): never this arming's — the rhythm played is the one both say, else nothing."""
    occ, world, permits, _ = _rhythmic(tmp_path, ["tue", "fri"], permit=_permit(days=["tue"], at="19:00"))
    out = occ.run()
    assert (out["state"], out["code"]) == ("refused", "permit_mismatch"), out
    assert "rhythm (tue 19:00)" in out["why"] and "(tue,fri 19:00)" in out["why"] and "re-arm" in out["why"]
    assert permits.writes == [] and world.launched == [] and _registry(tmp_path) == []


@pytest.mark.parametrize("permit", [_permit(), _permit(days=["tue"], at="20:00")])
def test_a_permit_without_the_armings_rhythm_is_refused(tmp_path, permit):
    occ, world, permits, _ = _rhythmic(tmp_path, ["tue"], permit=permit)
    assert occ.run()["code"] == "permit_mismatch"
    assert permits.writes == [] and world.launched == []


def test_a_drl1_arming_refuses_a_permit_that_holds_a_rhythm(tmp_path):
    occ, world, permits, _ = _occurrence(tmp_path, permits=Permits(_permit(days=["tue"], at="19:00")))
    out = occ.run()
    assert out["code"] == "permit_mismatch" and "the drill file's" in out["why"]
    assert permits.writes == [] and world.launched == []


def test_another_hour_armed_plays_at_its_hour_not_the_files(tmp_path):
    occ, *_ = _rhythmic(tmp_path, ["tue"], "06:30")
    assert occ.run()["code"] == "off_schedule"
    occ, world, *_ = _rhythmic(tmp_path / "b", ["tue"], "06:30", clock=Clock(T0.replace(hour=6, minute=40)))
    assert occ.run()["state"] == "played"
    assert da.read_pulse(world.pulses[-1])["next"] == T0.replace(hour=6, minute=30, day=24).isoformat()


def test_a_schedule_walks_its_days_and_one_day_is_drl1s():
    s = dr.Schedule(("tue", "fri"), "19:00", 6, 1800)
    tue = T0.replace(minute=0)
    assert s.on_calendar() == "Tue,Fri *-*-* 19:00:00 UTC"
    assert s.said() == "tue,fri 19:00" and s.weekdays == (1, 4)
    assert s.occurrence(T0) == tue and s.occurrence(T0 + timedelta(days=2)) == tue
    assert s.occurrence(FRI) == tue + timedelta(days=3)
    assert s.occurrence(tue - timedelta(minutes=1)) == tue - timedelta(days=4)
    assert s.next(tue - timedelta(minutes=1)) == tue
    assert s.next(tue) == tue + timedelta(days=3) and s.next(FRI) == tue + timedelta(days=7)
    with pytest.raises(ValueError):
        _ = s.day
    one = dr.Schedule("tue", "19:00", 6, 1800)
    assert one == dr.Schedule(("tue",), "19:00", 6, 1800) and one.day == "tue" and one.weekday == 1
    assert one.next(T0) == tue + timedelta(days=7) and one.on_calendar() == "Tue *-*-* 19:00:00 UTC"
    every = dr.Schedule(dr.DAYS, "00:00", 6, 1800)
    assert every.next(T0) == T0.replace(day=18, hour=0, minute=0)
    assert one.with_rhythm(["mon", "sun"], "06:00") == dr.Schedule(("mon", "sun"), "06:00", 6, 1800)


@pytest.mark.parametrize("days, at, said", [
    ([], "19:00", "1 to 7"), (list(dr.DAYS) * 2, "19:00", "1 to 7"), ("tue", "19:00", "1 to 7"),
    (["tue", "Fri"], "19:00", "not a day"), (["tue", "tue"], "19:00", "twice"),
    (["fri", "tue"], "19:00", "week's order"), (["tue"], "19:0", "HH:MM"), (["tue"], None, "HH:MM"),
])
def test_a_rhythm_out_of_the_cap_is_refused_said(days, at, said):
    with pytest.raises(dr.DrillRefused, match=said):
        dr.read_rhythm(days, at)


def test_a_rhythm_in_the_cap_reads():
    assert dr.read_rhythm(["tue", "fri"], "19:00") == (("tue", "fri"), "19:00")
    assert dr.read_rhythm(list(dr.DAYS), "23:59") == (dr.DAYS, "23:59")


def test_the_days_an_arming_names_are_read_each_once_in_the_weeks_order():
    assert da.parse_days("Fri, tue") == ["tue", "fri"]
    for value in ("", " , ", "tue,TUE", "tuesday", "tue,xyz"):
        with pytest.raises(da.ArmingRefused):
            da.parse_days(value)


@pytest.mark.parametrize("value", ["tue,,fri", " ,fri", "tue,", ",tue"])
def test_an_empty_day_between_the_commas_is_refused_said(value):
    """A slip in DAYS= is said, never dropped (DRL2d): ``tue,`` does not arm Tuesday alone."""
    with pytest.raises(da.ArmingRefused, match="empty day"):
        da.parse_days(value)


def test_the_days_written_well_read_as_before():
    assert da.parse_days("tue") == ["tue"]
    assert da.parse_days(" tue , FRI ") == ["tue", "fri"]
    assert da.parse_days(",".join(reversed(dr.DAYS))) == list(dr.DAYS)


def test_the_permit_carries_the_armings_rhythm_and_reads_back():
    armed = {"drill": "banc-hebdo", "sha256": SHA, "targets": ["vm-a"], "armed_at": ARMED_AT, "image": "x",
             "days": ["tue", "fri"], "at": "19:00"}
    permit = da.permit_of(da.read_armed(armed))
    assert permit == {"drill": "banc-hebdo", "sha256": SHA, "armed_at": ARMED_AT, "days": ["tue", "fri"], "at": "19:00"}
    assert da.read_permit(permit) == permit and da.permit_differs(permit, armed) == ""
    with pytest.raises(da.ArmingRefused, match="alone"):
        da.read_permit({**_permit(), "days": ["tue"]})
    with pytest.raises(da.ArmingRefused, match="cap"):
        da.read_permit({**_permit(), "days": ["tue", "tue"], "at": "19:00"})


def test_the_pulses_rhythm_is_read_exactly_and_absent_for_drl1():
    base = {"state": "armed", "drill": "banc-hebdo", "sha256": SHA, "next_at": T0.isoformat(), "image": "x",
            "at": T0.isoformat()}
    assert "rhythm" not in da.read_pulse(da.pulse(**base))
    doc = da.pulse(**base, rhythm={"days": ["tue", "fri"], "at": "19:00"})
    assert da.read_pulse(doc)["rhythm"] == {"days": ["tue", "fri"], "at": "19:00"}
    for rhythm in ({"days": ["tue"]}, {"days": ["tue"], "at": "19:00", "x": 1}, {"days": ["fri", "tue"], "at": "19:00"}):
        with pytest.raises(da.ArmingRefused):
            da.read_pulse({**doc, "rhythm": rhythm})


def _check(**kw):
    return sd.check("banc-hebdo", [], now=lambda: T0, catalog=load_catalog(),
                    contract=lambda: orodruin.Verdict(orodruin.ARMED, [], dict(CAP)), watch=lambda: "",
                    read_permit=lambda: (None, ""), **kw)


def test_the_dry_check_says_the_rhythm_given_and_its_next_slot():
    lines, ok = _check()
    assert "tue 19:00 UTC (the drill file's) — next 2026-11-24T19:00" in lines[0] and ok
    lines, ok = _check(days=["tue", "fri"])
    assert "tue,fri 19:00 UTC — next 2026-11-20T19:00" in lines[0] and ok
    lines, ok = _check(at="20:00")
    assert "tue 20:00 UTC — next 2026-11-17T20:00" in lines[0] and ok
    lines, ok = _check(days=["tue", "tue"])
    assert lines == ["✗ the rhythm: out of the image's cap — its days name a day twice: one occurrence a day at most"]
    assert not ok


def test_the_dry_checks_command_refuses_days_awry_before_any_read(capsys):
    assert sd.main(["check", "banc-hebdo", "--days", "tue,tue"]) == 1
    assert "twice" in capsys.readouterr().err
    assert sd.main(["check", "banc-hebdo", "--when", "tue"]) == 2
    assert sd.main(["check", "banc-hebdo", "--days", "tue", "--days", "fri"]) == 2
