"""REC1 (#668): the watch reads on Azure the recovery of a VM it isolated, and lifts the isolation
through its own recovery_complete — never from a file another host wrote, never from the model.

On the in-memory Azure (fake_azure.FakeAzure: the vault's restore jobs and their type, the VM's
recovery points, its power state and OS disk, the activity log and who ran each Run Command, what the
guest last said): a restore run from the workstation — its neutralization by the real code under the
console's principal, then the vault's job in place — makes the watch lift the isolation, once,
without the reassertion putting it back; a point not before the incident, a job that failed, a VM
that does not run, a restore elsewhere lift nothing, and say so on one card; an attacker's script
printing the harmless output, root rewriting it, never prove a neutralization (review B1).
REC1b (#679): the instance view never carries Run Command v1 (measured 09/11, the fake's default):
the control plane decides alone, the guest's word present and contrary holds the release, and a
command the platform refused (on a deallocated VM: Conflict, OperationNotAllowed) is none, whoever
tried it — any other failure of another principal still holds. The machine at the end draws
sequences of isolations, points, restores, commands by each principal, refused ones, a hostile
guest, a view that carries the guest's word or not, and passes: never a recovery_complete without a
recovery proven on Azure (R1), never two for one job nor two cards for one job and one reason (R2).
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from hypothesis import HealthCheck, event, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule, run_state_machine_as_test

from glorfindel import escalations, recovery_watch, reassert
from glorfindel.actions import AzureConnector, _load_isolation_state, active_isolations

from glorfindel.providers.azure.restore import NEUTRALIZED_MARKER

from .fake_azure import FakeAzure, key, open_flows

VAULT = "rsv-test"
# The test's « now », taken again at the start of each test (`_env`), never once at import: the code
# under test dates the isolation, the cards and the activity on the real clock, the test its points
# and jobs on `_NOW`. Frozen at import, `_NOW` aged by the time between the collection and the test —
# over ten minutes on the CI, 12 400 tests under xdist (FLK3, #900) — and a point « 10 min after the
# isolation » fell before it. `_IMPORTED` keeps the import's clock, for the test that says so.
_NOW = _IMPORTED = time.time()
# The workstation's console principal, which restores (GLORFINDEL_RESTORE_PRINCIPALS on H0); H0's
# own identity runs the session drain; an attacker's has ARM's Run Command.
CONSOLE = "console-oid"
H0 = "h0-identity"
ATTACKER = "attacker-oid"


def _t(minutes: float) -> datetime:
    return datetime.fromtimestamp(_NOW + minutes * 60, tz=timezone.utc)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    global _NOW
    _NOW = time.time()
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", VAULT)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{CONSOLE}, another-restorer")
    # LEV3: H0's own identity (its drain is its own), and the lift's margin as REC1's delay was.
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", H0)
    monkeypatch.setenv("GLORFINDEL_LIFT_LOG_SETTLE_S", "300")   # REC1's own delay; LEV3's default: its tests
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


def _world(windows: bool = False, view: bool = False):
    """`view`: the instance view carries Run Command v1's word (never, on the bench: 09/11)."""
    f = FakeAzure()
    f.view_run_command = view
    nsg = f.add_nsg("rg-app", "nsg-web")
    sub = f.add_subnet("rg-net", "vnet", "app", nsg)
    vm = f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.1.4"],
                                     "subnet": sub, "nsg": nsg}], os_type="Windows" if windows else "Linux")
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._backup, c._activity = f.network, f.compute, f.backup, f.activity_log
    c._rest = f.rest                           # LEV3: the door read on the same fake (who acted, their rights)
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, vm


def _run(f, c, vm, text: str, caller: str):
    """A Run Command on the VM, by `caller` (the activity log records who)."""
    from azure.mgmt.compute.models import RunCommandInput
    f.caller, before = caller, f.caller
    try:
        c._compute.virtual_machines.begin_run_command(
            vm.split("/")[4], vm.rsplit("/", 1)[-1], RunCommandInput(command_id="RunShellScript", script=[f"echo '{text}'"]))
    finally:
        f.caller = before


def _isolated(f, c, vm) -> float:
    """The VM isolated by the watch; its isolation's moment."""
    c.isolate_vm(vm)
    return datetime.fromisoformat(_load_isolation_state(vm)["isolated_at"]).timestamp()


def _from_the_workstation(f, c, vm, point="p-clean", status="Completed", power="running",
                          neutralize=True, start=20, end=40, bag="time", kind="replace", container=True):
    """What `glorfindel restore` does from the workstation, under the console's principal:
    neutralize Run Command (the real code, on the fake), deallocate the VM (ISO8: what ties the command
    to the restore), then the vault restores the point."""
    if neutralize:
        f.caller = CONSOLE
        try:
            assert c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web")) == {
                "run_command_neutralized": True}
            f.deallocate(vm)
        finally:
            f.caller = H0
    return f.restore(vm, point, _t(start), _t(end) if end is not None else None, status=status, bag=bag,
                     power=power, kind=kind, container=container)


def _pass(c, minutes: float = 60) -> tuple[list[dict], list[dict]]:
    out: list[dict] = []
    report = recovery_watch.recovery_pass(c, out.append, now=_NOW + minutes * 60)
    return out, report


def _mine() -> list[dict]:
    return [e for e in escalations.pending() if str(e.get("signal_id") or "").startswith("recovery-")]


def _points(f, vm):
    f.add_point(vm, "p-old", _t(-24 * 60))
    f.add_point(vm, "p-clean", _t(-60))
    f.add_point(vm, "p-during", _t(10))      # taken after the isolation: during the incident



def test_the_tests_clock_is_the_tests_never_the_imports():
    """FLK3 (#900): `_NOW` is taken at the start of the test, so the test's points and jobs and the
    real clock of the code under test stay minutes apart, never by how long ago the file was imported."""
    assert _NOW != _IMPORTED and 0 <= time.time() - _NOW < 5

# ── the restore proven: the release follows, once ─────────────────────────────────────────────

def test_a_restore_from_the_workstation_lifts_the_isolation_once_without_reassertion(tmp_path, monkeypatch):
    """Fini quand (1): the watch sees the restore on Azure, its graph releases (non_disruptive),
    the reassertion puts nothing back, and a second pass emits nothing."""
    from glorfindel.agent import _build_graph
    from glorfindel.config import AutonomyConfig
    from glorfindel.memory import CycleMemory
    from .test_agent_nodes import _mock_llm_response

    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    design = open_flows(f.snapshot(), vm)
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    signals, report = _pass(c)
    assert [r["outcome"] for r in report] == ["emitted"] and len(signals) == 1
    sig = signals[0]
    assert sig["event"] == "recovery_complete" and sig["resource_id"] == vm
    assert sig["raw_signal"]["run_command_neutralized"] is True
    assert sig["raw_signal"]["recovery_point_time"] == str(_t(-60))     # as the workstation writes it

    graph = _build_graph(CycleMemory(path=tmp_path / "cycles"), c, "claude-test",
                         autonomy=AutonomyConfig(default="non_disruptive"))
    state = {"signal": sig, "past_cycles": [], "incident": None, "dry_run": False, "reasoning": "",
             "confidence": 0.0, "action": "", "reversible": True, "explanation": "", "escalate": False,
             "escalation_reason": "", "suggested_steps": [], "outcome": None}
    with patch("litellm.completion") as llm:
        llm.return_value = _mock_llm_response("release_isolation")
        final = graph.invoke(state)
    assert final["action"] == "release_isolation" and final["escalate"] is False
    assert final["outcome"]["status"] != "escalated"
    assert _load_isolation_state(vm) is None and active_isolations() == []
    assert open_flows(f.snapshot(), vm) == design

    writes = len(f.journal)
    reassert.reassert_pass(c, AutonomyConfig(default="non_disruptive"))
    assert len(f.journal) == writes, "the reassertion wrote after the release"
    assert open_flows(f.snapshot(), vm) == design
    again, report = _pass(c, minutes=70)
    assert again == [] and report == [] and _mine() == []


def test_twice_the_same_pass_emits_once_while_the_vm_is_still_isolated():
    """Before its queue releases it, the VM is still isolated: a second pass on the same job emits
    nothing (one record per job, written before the signal leaves)."""
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    first, _ = _pass(c, 60)
    second, report = _pass(c, 61)
    assert len(first) == 1 and second == [] and report == []
    assert recovery_watch.seen(vm, f.jobs[0]["name"]).get("emitted")


def test_the_signal_carries_what_the_workstation_gives_and_nothing_more():
    """The model reads the same recovery_complete as on the workstation (cli._build_recovery_signal):
    same fields, same raw_signal keys — no new text before the model (_build_user_message unchanged)."""
    from glorfindel.cli import _build_recovery_signal
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    mine = _pass(c)[0][0]
    theirs = _build_recovery_signal(vm, {"recovery_point_time": "x", "run_command_neutralized": True}, 1200)
    assert set(mine) == set(theirs)
    assert set(mine["raw_signal"]) == set(theirs["raw_signal"])
    assert set(mine["context"]) == set(theirs["context"])
    from glorfindel.signal_origin import vouched
    assert vouched(mine)


def test_in_human_only_the_release_is_a_card(tmp_path, monkeypatch):
    """« Autonome dans les modes qui la permettent, une carte sinon » : the graph's mode."""
    from glorfindel.agent import _build_graph
    from glorfindel.config import AutonomyConfig
    from glorfindel.memory import CycleMemory
    from .test_agent_nodes import _mock_llm_response

    monkeypatch.chdir(tmp_path)
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    sig = _pass(c)[0][0]
    graph = _build_graph(CycleMemory(path=tmp_path / "cycles"), c, "claude-test",
                         autonomy=AutonomyConfig(default="human_only"))
    with patch("litellm.completion") as llm:
        llm.return_value = _mock_llm_response("release_isolation")
        final = graph.invoke({"signal": sig, "past_cycles": [], "incident": None, "dry_run": False,
                              "reasoning": "", "confidence": 0.0, "action": "", "reversible": True,
                              "explanation": "", "escalate": False, "escalation_reason": "",
                              "suggested_steps": [], "outcome": None})
    assert final["escalate"] is True and final["outcome"]["escalation_type"] == "mode_hold"
    assert _load_isolation_state(vm) is not None


# ── nothing proven: a card, no release ───────────────────────────────────────────────────────

def test_a_point_after_the_incident_lifts_nothing_and_says_it_once():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, point="p-during")
    signals, report = _pass(c)
    assert signals == [] and [r["outcome"] for r in report] == ["card"]
    assert len(_mine()) == 1 and "is not earlier than" in _mine()[0]["reason"]
    assert _mine()[0]["escalation_type"] == "release_hold" and _mine()[0]["action"] == "review_recovery"
    again, report = _pass(c, 90)
    assert again == [] and report == [] and len(_mine()) == 1
    assert _load_isolation_state(vm) is not None


def test_an_isolation_dated_without_zone_lifts_nothing_and_writes_no_time(monkeypatch):
    """RTZ1 (#923): the isolation's state dated without a time zone dates no incident — a point even
    a day older is not proven before it, the release is held, and the step's command carries
    `--before <ISO8601>`, never a guessed time (nor « ? »)."""
    f, c, vm = _world()
    _isolated(f, c, vm)
    from glorfindel.actions import _save_isolation_state
    state = _load_isolation_state(vm)
    naive = datetime.fromisoformat(state["isolated_at"]).astimezone(timezone.utc).replace(tzinfo=None).isoformat()
    _save_isolation_state(vm, {**state, "isolated_at": naive})
    _points(f, vm)
    _from_the_workstation(f, c, vm, point="p-old")
    signals, report = _pass(c)
    assert signals == [] and [r["outcome"] for r in report] == ["card"]
    [held] = _mine()
    assert "is not earlier than" in held["reason"] and "without a time zone" in held["reason"]
    steps = " ".join(held["suggested_steps"])
    assert "--before <ISO8601>" in steps and "--before ?" not in steps
    assert _load_isolation_state(vm) is not None


@pytest.mark.parametrize("status", ["Failed", "Cancelled", "CompletedWithWarnings"])
def test_a_job_that_did_not_succeed_lifts_nothing(status):
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, status=status)
    signals, report = _pass(c)
    assert signals == [] and [r["outcome"] for r in report] == ["card"]
    assert status in _mine()[0]["reason"] and "no release" in _mine()[0]["reason"]
    assert _pass(c, 90) == ([], []) and len(_mine()) == 1


def test_a_stopped_vm_lifts_nothing_says_it_once_then_lifts_once_started():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, power="deallocated")
    signals, report = _pass(c, 45)                          # 5 min after the job: it may be starting
    assert signals == [] and _mine() == [] and report[0]["outcome"] == "wait"
    signals, report = _pass(c, 60)
    assert signals == [] and [r["outcome"] for r in report] == ["card"]
    assert "is not running" in _mine()[0]["reason"]
    assert _pass(c, 70) == ([], []) and len(_mine()) == 1
    # Started: the restored disk boots and replays the VM model's last command (the harmless one).
    v = f.vms[key(vm)]
    v["power"], v["said"] = "running", {"message": v["last_output"], "time": _t(71)}
    signals, report = _pass(c, 80)
    assert len(signals) == 1 and [r["outcome"] for r in report] == ["emitted"]
    assert _mine() == [], "the stopped card closed once the recovery is proven"


def test_a_point_the_job_does_not_name_lifts_nothing():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, bag="none")
    signals, _ = _pass(c)
    assert signals == [] and "cannot be read on Azure" in _mine()[0]["reason"]


def test_a_point_named_by_its_id_is_read_from_the_vault():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, bag="id")
    assert len(_pass(c)[0]) == 1
    recovery_watch.RECOVERIES_FILE.unlink(missing_ok=True)   # a second world: the same VM, the same job name
    f2, c2, vm2 = _world()
    _isolated(f2, c2, vm2)
    _points(f2, vm2)
    _from_the_workstation(f2, c2, vm2, point="p-during", bag="id")
    assert _pass(c2)[0] == []


def test_the_first_detection_before_the_isolation_dates_the_incident(monkeypatch):
    """A point between the first detection of the VM's pending card and its isolation was taken
    during the incident: no release (the rule of --before, restore_plan.incident_start)."""
    f, c, vm = _world()
    escalations.record(signal_id="det-1", resource_id=vm, action="isolate_vm", escalation_type="mode_hold",
                       reason="ransomware")
    from glorfindel import restore_plan
    first = datetime.fromisoformat(escalations.pending()[0]["first_seen"]).timestamp()
    # Isolated 30 min after the card: what an approval in human_only does.
    _isolated(f, c, vm)
    state = _load_isolation_state(vm)
    from glorfindel.actions import _save_isolation_state
    _save_isolation_state(vm, {**state, "isolated_at": datetime.fromtimestamp(first + 1800, tz=timezone.utc).isoformat()})
    f.add_point(vm, "p-between", datetime.fromtimestamp(first + 600, tz=timezone.utc))
    _from_the_workstation(f, c, vm, point="p-between", start=40, end=60)
    start, why = restore_plan.incident_start(vm)
    assert start == first and "first detection" in why
    signals, _ = _pass(c, 80)
    assert signals == [] and "is not earlier than" in _mine()[0]["reason"]


# SEC-B (V-12): lines of the store that are not cards — unreadable JSON, an object a byte that is not
# UTF-8 spoils. Before SEC-B, `pending()` raised on them, and the pass held every release by accident.
_NOT_CARDS = ["{not json", '{"id": "esc-raw", "status": "pending", "reason": "\udcff"}', "[1, 2]"]


def _spoil_the_store() -> None:
    store = escalations._STORE
    kept = store.read_bytes().decode("utf-8", "surrogateescape").splitlines() if store.exists() else []
    store.write_bytes(("\n".join(_NOT_CARDS + kept) + "\n").encode("utf-8", "surrogateescape"))


@pytest.mark.parametrize("point, lifts", [("p-between", False), ("p-before", True)])
def test_lines_that_are_not_cards_lift_nothing_wrongly_the_readable_facts_decide(point, lifts):
    """SEC-B: with lines of the store that are not cards, the pass raises nothing and decides on what
    it can read — the first detection of the VM's readable pending card, its isolation: a point
    between them lifts nothing, a point before them lifts, once. The lines stay in the store. (The
    limit, docs/glorfindel.md, REC1: a line that is not a card is not read — were it the VM's
    earliest card, its first detection would not date the incident.)"""
    f, c, vm = _world()
    escalations.record(signal_id="det-1", resource_id=vm, action="isolate_vm", escalation_type="mode_hold",
                       reason="ransomware")
    first = datetime.fromisoformat(escalations.pending()[0]["first_seen"]).timestamp()
    _isolated(f, c, vm)
    from glorfindel.actions import _save_isolation_state
    _save_isolation_state(vm, {**_load_isolation_state(vm),
                               "isolated_at": datetime.fromtimestamp(first + 1800, tz=timezone.utc).isoformat()})
    f.add_point(vm, "p-before", datetime.fromtimestamp(first - 600, tz=timezone.utc))
    f.add_point(vm, "p-between", datetime.fromtimestamp(first + 600, tz=timezone.utc))
    _from_the_workstation(f, c, vm, point=point, start=40, end=60)
    _spoil_the_store()
    signals, report = _pass(c, 80)
    if lifts:
        assert [s["event"] for s in signals] == ["recovery_complete"], report
        assert [r["outcome"] for r in report] == ["emitted"], report
    else:
        assert signals == [] and [r["outcome"] for r in report] == ["card"], report
        assert "is not earlier than" in _mine()[0]["reason"]
    again, _ = _pass(c, 90)
    assert again == []
    text = escalations._STORE.read_bytes().decode("utf-8", "surrogateescape").splitlines()
    assert all(line in text for line in _NOT_CARDS)


def test_no_job_a_running_job_or_a_job_before_the_isolation_say_nothing():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    assert _pass(c) == ([], [])
    f.restore(vm, "p-clean", _t(-30), _t(-10))              # before the isolation: another incident's
    assert _pass(c) == ([], [])
    _from_the_workstation(f, c, vm, end=None)               # still running
    assert _pass(c) == ([], []) and _mine() == []


def test_a_homonym_in_another_group_is_never_read():
    f, c, vm = _world()
    other = f.add_vm("rg-other", "web", [{"rg": "rg-other", "name": "web-nic-2", "ips": ["10.0.2.4"],
                                          "subnet": f.subnets[next(iter(f.subnets))]["id"], "nsg": None}])
    _isolated(f, c, vm)
    f.add_point(other, "p-other", _t(-60))
    f.restore(other, "p-other", _t(20), _t(40))
    assert _pass(c) == ([], [])


def test_a_restore_without_the_neutralization_is_released_by_no_one():
    """The drain was the last Run Command: the restored disk replays it, not the harmless one —
    neutralized False, the release precondition holds the release (as on the workstation)."""
    from glorfindel.agent import _apply_release_precondition
    f, c, vm = _world()
    _isolated(f, c, vm)                                     # its drain: the VM model's last command
    _points(f, vm)
    _from_the_workstation(f, c, vm, neutralize=False)
    sig = _pass(c)[0][0]
    assert sig["raw_signal"]["run_command_neutralized"] is False
    d = {"escalate": False, "action": "release_isolation"}
    _apply_release_precondition(d, sig)
    assert d["escalate"] is True and d["held_by"] == "release_precondition"


def test_a_word_of_run_command_from_before_the_restore_proves_nothing():
    """A word read before the restore's end (written by the guest of the old disk): not the
    restored disk's, it neither proves nor contradicts — here another command's output, H0's drain:
    the control plane decides alone, and the release follows (REC1b)."""
    f, c, vm = _world(view=True)
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    v = f.vms[key(vm)]
    v["said"] = {"message": "Enable succeeded:\n[stdout]\nglorfindel-drain-remaining=0\n[stderr]\n",
                 "time": _t(30)}                            # before the job's end (40)
    iso = _load_isolation_state(vm)["isolated_at"]
    assert c.observed_restore(vm, iso, vault=VAULT)["run_command"]["neutralized"] is None
    sig = _pass(c, 46)[0][0]
    assert sig["raw_signal"]["run_command_neutralized"] is True


def test_a_replayable_extension_holds_the_release_and_is_named():
    from glorfindel.agent import _apply_release_precondition
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    f.vms[key(vm)]["extensions"].append(("CustomScript", "Microsoft.Azure.Extensions", "CustomScript"))
    _from_the_workstation(f, c, vm, neutralize=False)
    c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))
    v = f.vms[key(vm)]
    v["said"] = {"message": v["last_output"], "time": _t(41)}
    sig = _pass(c)[0][0]
    assert sig["raw_signal"]["run_command_neutralized"] is False
    assert sig["raw_signal"]["replay_vectors"] == ["extension CustomScript"]
    d = {"escalate": False, "action": "release_isolation"}
    _apply_release_precondition(d, sig)
    assert "CustomScript" in d["escalation_reason"]


def test_a_job_ended_moments_ago_waits_for_the_process_that_restored():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    signals, report = _pass(c, 43)                          # 3 min after the end: the grace
    assert signals == [] and report[0]["outcome"] == "wait"
    assert len(_pass(c, 46)[0]) == 1


def test_a_restore_claimed_on_this_host_is_left_to_it(monkeypatch):
    from glorfindel import jobs
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    monkeypatch.setattr(jobs, "restore_in_progress", lambda name: "un restore part d'ici")
    assert _pass(c) == ([], [])


def test_without_a_vault_or_an_isolation_nothing_is_read(monkeypatch):
    f, c, vm = _world()
    calls = []
    c.observed_restore = lambda *a, **k: calls.append(a) or {"job": None}
    assert _pass(c) == ([], []) and calls == []             # nothing isolated: no Azure call
    _isolated(f, c, vm)
    monkeypatch.delenv("GLORFINDEL_BACKUP_VAULT")
    assert _pass(c) == ([], []) and calls == []


def test_an_unreadable_vault_is_said_never_a_release():
    f, c, vm = _world()
    _isolated(f, c, vm)

    def refused(*a, **k):
        raise RuntimeError("(AuthorizationFailed) backupJobs/read")
    f.backup.backup_jobs.list = refused
    signals, report = _pass(c)
    assert signals == [] and report[0]["outcome"] == "unreadable" and "AuthorizationFailed" in report[0]["detail"]


def test_the_watch_pass_says_what_it_did_and_never_raises(capsys):
    from glorfindel.cli import console
    from glorfindel.watch.passes import _watch_recovery_pass
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, status="Failed")
    out = []
    _watch_recovery_pass(console, c, out.append)
    assert out == [] and "card" in capsys.readouterr().out

    def boom(*a, **k):
        raise OSError("disque plein")
    with patch.object(recovery_watch, "recovery_pass", boom):
        assert _watch_recovery_pass(console, c, out.append) == []
    assert "disque plein" in capsys.readouterr().out


def test_a_windows_vm_is_read_the_same_way_and_held_as_on_the_workstation():
    """The word of RunCommandWindows is read like Linux's. But Run Command v1's Windows handler
    (`Microsoft.CPlat.Core` `RunCommandWindows`) is not in `_REPLAY_SAFE_EXTENSIONS` (only
    `runcommandlinux` and v2's handlers): the workstation's restore holds it as a replay vector,
    and the watch the same — the release held, the card naming it. A gap older than REC1, left
    as it is (said in its report)."""
    f, c, vm = _world(windows=True, view=True)
    _isolated(f, c, vm)
    _points(f, vm)
    assert c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))[
        "replay_vectors"] == ["extension RunCommandWindows"]
    f.restore(vm, "p-clean", _t(20), _t(40))
    iso = _load_isolation_state(vm)["isolated_at"]
    assert c.observed_restore(vm, iso, vault=VAULT)["run_command"]["neutralized"] is True
    raw = _pass(c)[0][0]["raw_signal"]
    assert raw["run_command_neutralized"] is False and raw["replay_vectors"] == ["extension RunCommandWindows"]


def test_the_bag_and_the_word_are_read_as_azure_writes_them():
    from glorfindel.providers.azure.recovery import _bag_times, _sections
    at = datetime(2026, 11, 9, 14, 5, 7, tzinfo=timezone.utc)
    assert at in _bag_times("11/9/2026 2:05:07 PM")
    assert at in _bag_times("2026-11-09T14:05:07Z")
    assert _bag_times("pas une date") == []
    assert _sections("Enable succeeded: \n[stdout]\nglorfindel: run command neutralized\n\n[stderr]\n") == (
        "glorfindel: run command neutralized", "")
    assert _sections("glorfindel: run command neutralized") == ("glorfindel: run command neutralized", "")
    assert _sections("[stdout]\nx\n[stderr]\nerr") == ("x", "err")


def test_a_dry_run_reads_nothing():
    c = AzureConnector(dry_run=True)
    assert c.observed_restore("/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/v",
                              _t(0).isoformat(), vault=VAULT) == {"job": None, "dry_run": True}


# ── B1 (review): a restore in place, and a neutralization proven by the control plane ───────────

@pytest.mark.parametrize("kind", ["disks", "new_vm"])
def test_a_restore_elsewhere_lifts_nothing_and_says_the_vm_was_not_restored(kind):
    """« Restore disks », a new VM: the operation is a Restore, named after the source VM, its
    container too — but the isolated VM keeps its disks. Root on it writes the harmless word: still
    nothing (REC1, review B1)."""
    f, c, vm = _world(view=True)              # the guest's forged word read
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, kind=kind)
    v = f.vms[key(vm)]
    v["said"] = {"message": "Enable succeeded:\n[stdout]\nglorfindel: run command neutralized\n[stderr]\n",
                 "time": _t(45)}
    signals, report = _pass(c)
    assert signals == [] and [r["outcome"] for r in report] == ["card"]
    reason = _mine()[0]["reason"]
    assert "not an in-place restore" in reason and "do not release" in reason
    assert _pass(c, 90) == ([], []) and len(_mine()) == 1


def test_a_replace_job_whose_disk_was_not_created_during_it_lifts_nothing():
    """The job says « Replace disks », but the VM's OS disk is older than the job (put back since,
    or never swapped): not proven in place."""
    f, c, vm = _world()
    old = f.vms[key(vm)]["os_disk"]
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    f.vms[key(vm)]["os_disk"] = old
    signals, _ = _pass(c)
    assert signals == [] and "was not created during the job" in _mine()[0]["reason"]


def test_an_unknown_job_type_lifts_nothing(monkeypatch):
    from . import fake_azure
    monkeypatch.setitem(fake_azure._JOB_TYPES, "replace", "Restore VM")
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    assert _pass(c)[0] == [] and "“Restore VM”" in _mine()[0]["reason"]


def test_a_restore_without_neutralization_whose_attacker_prints_the_marker_lifts_nothing():
    """A restore from the portal, nothing neutralized; the attacker's Run Command, the VM model's
    last, prints the harmless output (the marker is public), and the restored disk replays it: the
    guest says « neutralized », the activity log says the attacker ran the last command."""
    f, c, vm = _world(view=True)
    _isolated(f, c, vm)
    _points(f, vm)
    _run(f, c, vm, "glorfindel: run command neutralized", ATTACKER)
    _from_the_workstation(f, c, vm, neutralize=False)
    iso = _load_isolation_state(vm)["isolated_at"]
    assert c.observed_restore(vm, iso, vault=VAULT)["run_command"]["neutralized"] is True   # the guest's word
    sig = _pass(c)[0][0]
    assert sig["raw_signal"]["run_command_neutralized"] is False
    cp, why = recovery_watch.neutralized_by_the_control_plane(
        c.observed_restore(vm, iso, vault=VAULT), _t(20).timestamp(), recovery_watch.restore_principals())
    assert cp is False and ATTACKER in why


def test_an_attacker_command_after_the_neutralization_lifts_nothing():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    f.caller = CONSOLE
    c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))
    f.caller = H0
    _run(f, c, vm, "glorfindel: run command neutralized", ATTACKER)
    f.restore(vm, "p-clean", _t(20), _t(40))
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is False


def test_root_rewriting_the_word_after_the_restore_proves_nothing():
    """No neutralization (H0's drain the last command); after the boot, root writes the harmless
    word in the agent's status: the control plane says otherwise."""
    f, c, vm = _world(view=True)              # the guest's forged word read
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, neutralize=False)
    v = f.vms[key(vm)]
    v["said"] = {"message": "Enable succeeded:\n[stdout]\nglorfindel: run command neutralized\n[stderr]\n",
                 "time": _t(42)}
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is False


def test_a_command_of_another_after_the_restore_began_proves_nothing():
    f, c, vm = _world(view=True)              # the guest's forged word read
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    f.clock = lambda: _t(41)
    _run(f, c, vm, "x", ATTACKER)
    v = f.vms[key(vm)]
    v["said"] = {"message": "Enable succeeded:\n[stdout]\nglorfindel: run command neutralized\n[stderr]\n",
                 "time": _t(42)}
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is False


@pytest.mark.parametrize("status", ["Accepted", "Started", "Failed"])
def test_a_command_of_another_that_never_finished_after_the_neutralization_proves_nothing(status):
    """Round 2, m1: an attacker's Run Command after the neutralization, cut by the deallocation or
    failed, never logged Succeeded — its settings are in the VM model all the same, and the restored
    disk replays them. Any status of another's command after the neutralization contradicts it."""
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    f.caller = CONSOLE
    c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))
    f.caller = ATTACKER
    f.cut_run_command(vm, "glorfindel: run command neutralized", status=status)
    f.caller = H0
    f.restore(vm, "p-clean", _t(20), _t(40))
    iso = _load_isolation_state(vm)["isolated_at"]
    runs = c.observed_restore(vm, iso, vault=VAULT)["run_commands"]
    assert any(r["status"] == status and ATTACKER in r["callers"] for r in runs)
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is False


def test_an_activity_log_longer_than_its_bound_is_unreadable_never_all_read(monkeypatch):
    """Round 2, m2: pages left past the bound are an error (`run_commands_error`), the neutralization
    unknown — never « nothing more »."""
    import requests
    from glorfindel.providers.azure import recovery

    class Page:
        ok, status_code, text = True, 200, ""

        def __init__(self, last):
            self.last = last

        def json(self):
            return {"value": [], **({} if self.last else {"nextLink": "https://management.azure.com/next"})}
    pages = []

    def get(url, **kw):
        pages.append(url)
        return Page(last=False)
    monkeypatch.setattr(requests, "get", get)
    f, c, vm = _world()
    c._activity = None
    c._credential = type("Cred", (), {"get_token": lambda self, scope: type("T", (), {"token": "t"})()})()
    with pytest.raises(RuntimeError, match="pages"):
        c._activity_events(vm, _t(0).isoformat())
    assert len(pages) == recovery.ACTIVITY_PAGES
    monkeypatch.setattr(requests, "get", lambda url, **kw: Page(last=True))
    assert c._activity_events(vm, _t(0).isoformat()) == []
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    monkeypatch.setattr(requests, "get", get)
    iso = _load_isolation_state(vm)["isolated_at"]
    assert "pages" in c.observed_restore(vm, iso, vault=VAULT)["run_commands_error"]
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is None


@pytest.mark.parametrize("end", [[], {}, False, 0, True, 1, None, ""])
def test_an_activity_log_whose_end_is_no_address_is_unreadable(monkeypatch, end):
    """PGN1: one page with no Run Command — « nothing to neutralize », were it the whole log —, its
    nextLink neither absent, null, "" nor an address: the log not read whole, the neutralization
    unknown (`run_commands_error`); absent in kind (null, ""), the page is the log."""
    import requests

    class Page:
        ok, status_code, text = True, 200, ""

        def json(self):
            return {"value": [], "nextLink": end}
    monkeypatch.setattr(requests, "get", lambda url, **kw: Page())
    f, c, vm = _world()
    c._activity = None
    c._credential = type("Cred", (), {"get_token": lambda self, scope: type("T", (), {"token": "t"})()})()
    if end in (None, ""):
        assert c._activity_events(vm, _t(0).isoformat()) == []
        return
    with pytest.raises(RuntimeError, match="not read whole"):
        c._activity_events(vm, _t(0).isoformat())
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    iso = _load_isolation_state(vm)["isolated_at"]
    assert "not read whole" in c.observed_restore(vm, iso, vault=VAULT)["run_commands_error"]
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is None


def test_without_restore_principals_or_the_activity_log_the_neutralization_is_unknown(monkeypatch):
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", "")
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is None
    recovery_watch.RECOVERIES_FILE.unlink(missing_ok=True)   # a second world: the same VM, the same job name
    f2, c2, vm2 = _world()
    _isolated(f2, c2, vm2)
    _points(f2, vm2)
    _from_the_workstation(f2, c2, vm2)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", CONSOLE)

    def refused(*a, **k):
        raise RuntimeError("403 Microsoft.Insights/eventtypes/values/read")
    c2._activity = refused
    assert _pass(c2)[0][0]["raw_signal"]["run_command_neutralized"] is None


def test_the_control_plane_reads_who_ran_each_command():
    """The callers the activity log gives — object ids only since SEC-H: never an appId (a user's
    delegated token carries its client application's), never a UPN — and the decision on them: the
    last before the job, one of the principals that restore, followed by its deallocation of the VM
    (ISO8); none after, of another nor of its own."""
    from glorfindel.providers.azure.recovery import _callers
    assert _callers({"caller": "Ops@Example.org", "claims": {
        "appid": "APP-1", "http://schemas.microsoft.com/identity/claims/objectidentifier": "oid-1"}}) == ["oid-1"]
    trusted = frozenset({"oid-1"})
    ran = lambda at, who: {"at": _t(at).isoformat(), "callers": [who]}  # noqa: E731
    start = _t(20).timestamp()

    def decide(obs, start, trusted, at: float | None = None):
        """The restore's deallocation by oid-1 begun at `at` minutes (ISO8), done 36 s later, one operation as
        the bench of 09/11 read it (ISO8b, Q19: an operationId, a Succeeded); None: none."""
        dealloc = [{"at": _t(t).isoformat(), "callers": ["oid-1"], "status": st, "op_id": "op-d"}
                   for t, st in ((at, "Started"), (at + 0.6, "Succeeded"))] if at is not None else []
        return recovery_watch.neutralized_by_the_control_plane({**obs, "deallocations": dealloc}, start, trusted)
    tied = 5.05                                     # 3 s after the command at 5, as on the bench of 09/11
    assert decide({"run_commands": [ran(1, "h0"), ran(5, "oid-1")]}, start, trusted, tied) == (True, "")
    assert decide({"run_commands": [ran(5, "oid-1"), ran(6, "h0")]}, start, trusted, tied) == (
        False, "the last Run Command before the restore comes from h0, not from a principal that restores")
    assert decide({"run_commands": [ran(5, "oid-1"), ran(25, "x")]}, start, trusted, tied)[0] is False
    assert decide({"run_commands": [ran(25, "oid-1")]}, start, trusted, 25.05)[0] is False
    assert decide({"run_commands": []}, start, trusted, tied)[0] is False
    assert decide({"run_commands_error": "illisible"}, start, trusted) == (None, "illisible")
    assert decide({"run_commands": [ran(5, "oid-1")]}, start, frozenset(), tied)[0] is None
    # Round 2, m1: another's command after the neutralization counts whatever its status; one before
    # it does not; only a Succeeded one neutralizes.
    cut = lambda at, who, st: {**ran(at, who), "status": st}  # noqa: E731
    assert decide({"run_commands": [ran(5, "oid-1"), cut(6, "x", "Failed")]}, start, trusted, tied) == (
        False, "a Run Command by x (Failed) after the neutralization"), "another's, never said a restoring principal's"
    assert decide({"run_commands": [ran(5, "oid-1"), cut(25, "x", "Accepted")]}, start, trusted, tied)[0] is False
    assert decide({"run_commands": [cut(2, "x", "Failed"), ran(5, "oid-1")]}, start, trusted, tied) == (True, "")
    assert decide({"run_commands": [ran(3, "h0"), cut(5, "oid-1", "Failed")]}, start, trusted, 3.05)[0] is False
    # ISO8 (R-E10): one of its own after the neutralization, whatever its status — a call not attested,
    # judged again; and a command its deallocation does not follow, before the job, is no neutralization.
    for later in (cut(6, "oid-1", "Failed"), cut(5.02, "oid-1", "Started"), cut(30, "oid-1", "Accepted")):
        got, why = decide({"run_commands": [ran(5, "oid-1"), later]}, start, trusted, tied)
        assert got is False and "by a principal that restores: not attested, judged again" in why, later
    # Its own that succeeds after the deallocation began is not the command the restore waited on.
    for later in (5.1, 6):
        got, why = decide({"run_commands": [ran(5, "oid-1"), ran(later, "oid-1")]}, start, trusted, tied)
        assert got is False and "not followed by the same principal's deallocation" in why, later
    for at in (None, 10.1, 4.99, 21):               # none; past DEALLOCATE_AFTER_S; before the command; after the job
        got, why = decide({"run_commands": [ran(5, "oid-1")]}, start, trusted, at)
        assert got is False and "not followed by the same principal's deallocation" in why, at
    assert decide({"run_commands": [ran(5, "oid-1")]}, start, trusted, 9.9) == (True, "")
    assert decide({"run_commands": [ran(5, "oid-1")]}, start, trusted, 5) == (True, "")
    # A diagnostic of the identity that restores, hours before a restore that deallocated nothing of it.
    got, why = decide({"run_commands": [ran(-120, "oid-1")]}, _t(20).timestamp(), trusted, None)
    assert got is False and "a diagnostic" in why
    other = {"run_commands": [ran(5, "oid-1")], "deallocations": [
        {"at": _t(t).isoformat(), "callers": ["another-restorer"], "status": st, "op_id": "op-a"}
        for t, st in ((5.05, "Started"), (5.6, "Succeeded"))]}
    got, why = recovery_watch.neutralized_by_the_control_plane(other, start, frozenset({"oid-1", "another-restorer"}))
    # ISO8b r1 (2): nor is it read as an operation of the identity's (no « names another caller »: it is not one)
    assert got is False and why.endswith("(a diagnostic, another command)"), (
        "another principal's deallocation ties nothing", why)
    failed = {"run_commands": [ran(5, "oid-1")], "deallocations": [
        {"at": _t(5.05).isoformat(), "callers": ["oid-1"], "status": "Failed", "op_id": "op-f"}]}
    assert recovery_watch.neutralized_by_the_control_plane(failed, start, trusted)[0] is False


def test_a_deallocation_that_failed_ties_nothing_its_operation_whole():
    """ISO8, r1 (3): the deallocation's operation began (its Started), then failed — grouped by its
    `operationId`, its Started ties nothing: no neutralization. The same operation that succeeded: the
    neutralization; a failed one, then another that succeeded in the window: tied by the second."""
    trusted, start = frozenset({"oid-1"}), _t(20).timestamp()

    def decide(*events):
        return recovery_watch.neutralized_by_the_control_plane({
            "run_commands": [{"at": _t(5).isoformat(), "callers": ["oid-1"]}],
            "deallocations": [{"at": _t(at).isoformat(), "callers": ["oid-1"], "status": status, "op_id": op}
                              for at, status, op in events]}, start, trusted)
    got, why = decide((5.05, "Started", "op-1"), (5.2, "Failed", "op-1"))
    assert got is False and "not followed by the same principal's deallocation" in why, why
    # ISO8b (Q19): a Failed among its events, even beside its Succeeded — the operation did not succeed.
    got, why = decide((5.05, "Started", "op-1"), (5.2, "Succeeded", "op-1"), (5.3, "Failed", "op-1"))
    assert got is False and "did not succeed" in why, why
    assert decide((5.05, "Started", "op-1"), (5.2, "Succeeded", "op-1")) == (True, "")
    assert decide((5.05, "Started", "op-1"), (5.1, "Failed", "op-1"),
                  (5.3, "Started", "op-2"), (5.4, "Succeeded", "op-2")) == (True, "")


def test_a_failed_deallocation_read_on_azure_ties_nothing():
    """ISO8, r1 (3), through the adapter: the console's harmless command, then its deallocation of the VM
    began and failed (Started, then Failed, one operationId), then the vault restored — the command is
    not tied to the restore: no neutralization, said. The same with the deallocation done: neutralized."""
    for failed in (True, False):
        recovery_watch.RECOVERIES_FILE.unlink(missing_ok=True)
        f, c, vm = _world()
        _isolated(f, c, vm)
        _points(f, vm)
        f.caller = CONSOLE
        try:
            assert c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web")) == {
                "run_command_neutralized": True}
            f.deallocate(vm, failed=failed)
        finally:
            f.caller = H0
        f.restore(vm, "p-clean", _t(20), _t(40))
        obs = c.observed_restore(vm, _load_isolation_state(vm)["isolated_at"], vault=VAULT)
        assert [d["status"] for d in obs["deallocations"]] == (["Started", "Failed"] if failed else
                                                               ["Started", "Accepted", "Succeeded"])
        # LEV3c (Q19, 08/12): failed, one operationId; done, its Succeeded under one of its own, one correlationId.
        assert len({d["op_id"] for d in obs["deallocations"]}) == (1 if failed else 2)
        assert len({d["corr"] for d in obs["deallocations"]}) == 1 and obs["deallocations"][0]["op_id"]
        assert obs["deallocations"][0]["corr"] == obs["deallocations"][0]["op_id"]
        signals, report = _pass(c)
        if not failed:
            assert signals and signals[0]["raw_signal"]["run_command_neutralized"] is True, (signals, report)
            continue
        assert signals == [] or signals[0]["raw_signal"]["run_command_neutralized"] is not True, signals
        said = " ".join(str(r) for r in report) + " ".join(str(e) for e in escalations.pending())
        assert "not followed by the same principal's deallocation" in said, said


# ── REC1b (#679): the control plane decides, the platform's refusals are none ──────────────────

def _after(at: float, seconds: float) -> datetime:
    """A moment `seconds` after the isolation's (`at`, an epoch)."""
    return datetime.fromtimestamp(at + seconds, tz=timezone.utc)


def _refusals(f, c, vm, by: str, times: int = 1) -> None:
    """`glorfindel restore` tried again on the VM it deallocated (the console's deallocation, as on the
    bench of 09/11): each Run Command `by` refused by the platform (Conflict, OperationNotAllowed),
    logged under its real caller."""
    from azure.core.exceptions import HttpResponseError
    f.caller, before = CONSOLE, f.caller
    f.deallocate(vm)
    f.caller = before
    for _ in range(times):
        with pytest.raises(HttpResponseError, match="OperationNotAllowed"):
            _run(f, c, vm, "glorfindel: run command neutralized", by)


def test_a_view_without_run_command_and_a_control_plane_proof_lifts_once():
    """Fini quand (1): the instance view carries no Run Command (the bench, 09/11), the activity
    log proves the neutralization: the watch emits, once, as soon as the grace is past — no wait
    for a word that never comes; the release follows."""
    from glorfindel.agent import _apply_release_precondition
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    iso = _load_isolation_state(vm)["isolated_at"]
    obs = c.observed_restore(vm, iso, vault=VAULT)
    assert obs["run_command"] == {"neutralized": None, "why": "no word of Run Command on the VM"}
    signals, report = _pass(c, 46)                          # end 40, grace 5 min
    assert [r["outcome"] for r in report] == ["emitted"] and len(signals) == 1
    assert signals[0]["raw_signal"]["run_command_neutralized"] is True
    d = {"escalate": False, "action": "release_isolation"}
    _apply_release_precondition(d, signals[0])
    assert d["escalate"] is False
    assert _pass(c, 47) == ([], []) and _pass(c, 120) == ([], [])


def test_the_word_of_the_guest_present_and_contrary_holds_the_release():
    """The control plane proves the neutralization, but the restored disk's guest says another
    command ran (root wrote it, or a replay the log does not show): the release held."""
    from glorfindel.agent import _apply_release_precondition
    f, c, vm = _world(view=True)
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    v = f.vms[key(vm)]
    v["said"] = {"message": "Enable succeeded:\n[stdout]\nsomething else\n[stderr]\n", "time": _t(42)}
    sig, report = _pass(c)
    assert sig[0]["raw_signal"]["run_command_neutralized"] is False
    assert "the guest says otherwise" in report[0]["detail"]
    d = {"escalate": False, "action": "release_isolation"}
    _apply_release_precondition(d, sig[0])
    assert d["escalate"] is True and d["held_by"] == "release_precondition"


def test_the_word_of_the_guest_present_and_harmless_lifts():
    f, c, vm = _world(view=True)
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)                          # the restored disk replays the marker
    iso = _load_isolation_state(vm)["isolated_at"]
    assert c.observed_restore(vm, iso, vault=VAULT)["run_command"]["neutralized"] is True
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is True


@pytest.mark.parametrize("by", [CONSOLE, ATTACKER, H0])
def test_refusals_of_the_platform_hold_nothing_whoever_tried(by):
    """Fini quand (2): after the neutralization, the VM deallocated, Run Commands refused by the
    platform (Conflict, OperationNotAllowed) — from the principal that restores as from another:
    they never reached the guest, the model is as it was; the release follows."""
    f, c, vm = _world()
    at = _isolated(f, c, vm)
    _points(f, vm)
    f.caller, f.clock = CONSOLE, lambda: _after(at, 60)
    c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))
    f.caller, f.clock = H0, lambda: _after(at, 120)
    _refusals(f, c, vm, by, times=3)
    f.restore(vm, "p-clean", _t(20), _t(40))
    iso = _load_isolation_state(vm)["isolated_at"]
    runs = c.observed_restore(vm, iso, vault=VAULT)["run_commands"]
    theirs = [r for r in runs if by in r["callers"] and r["at"] == _after(at, 120).isoformat()]
    assert [r["status"] for r in theirs] == ["Started", "Failed"] * 3 and all(r["refused"] for r in theirs)
    sig = _pass(c)[0][0]
    assert sig["raw_signal"]["run_command_neutralized"] is True


def _an_exercise(monkeypatch, f, vm, start: datetime, end: datetime, zone: str = "bench", injector="orodruin-oid"):
    """LEV3 (§5.1): an exercise window that names the VM, pulled from Orodruin's channel; Orodruin's
    identity known (GLORFINDEL_INJECTOR_PRINCIPALS); the VM's zone tag, read at its isolation and now."""
    from eregion_core import exercise
    from glorfindel import lift_facts
    window = {"run_id": "run-bench", "start": start.isoformat(), "expires": end.isoformat(),
              "end": end.isoformat(), "targets": [vm.lower()]}
    monkeypatch.setenv("GLORFINDEL_INJECTOR_PRINCIPALS", injector)
    monkeypatch.setattr(lift_facts, "_windows", lambda rid: [window])
    monkeypatch.setattr(exercise, "zone_of", lambda rid: zone)
    f.vms[key(vm)]["tags"] = {"eregion-zone": zone}
    return window


def test_the_bench_of_09_11_lifts_with_the_restore_alone(monkeypatch):
    """The activity log of the bench, 09/11 (REC1b): three commands by Orodruin before the isolation,
    H0's drain, the console's neutralization, three refused attempts by the console on the
    deallocated VM, then the job in place — and an instance view without Run Command. LEV3: Orodruin's
    commands are those of an exercise window that names the VM, in zone bench — a proven exercise."""
    f, c, vm = _world()
    _an_exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
                 datetime.now(timezone.utc) + timedelta(minutes=10))
    f.clock = lambda: datetime.now(timezone.utc) - timedelta(minutes=2)
    for _ in range(3):
        _run(f, c, vm, "setup", "orodruin-oid")
    f.clock = lambda: datetime.now(timezone.utc)
    at = _isolated(f, c, vm)                                # H0's drain
    _points(f, vm)
    f.clock = lambda: _after(at, 60)
    _run(f, c, vm, "glorfindel: run command neutralized", CONSOLE)
    f.clock = lambda: _after(at, 300)
    _refusals(f, c, vm, CONSOLE, times=3)
    f.restore(vm, "p-clean", _t(20), _t(40))
    signals, report = _pass(c)
    assert [r["outcome"] for r in report] == ["emitted"], report
    assert signals[0]["raw_signal"]["run_command_neutralized"] is True
    assert recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == "exercise"


_OTHER_FAILURES = [
    ("Conflict", '{"error":{"code":"OperationPreempted","message":"preempted"}}'),      # another code
    ("BadRequest", '{"error":{"code":"OperationNotAllowed","message":"x"}}'),          # another status
    (None, '{"error":{"code":"OperationNotAllowed","message":"x"}}'),                  # no status said
    ("Conflict", "Operation not allowed"),                                             # unreadable
    ("Conflict", ""),                                                                  # no message
    ("Conflict", '{"status":"Failed","error":{"code":"ResourceOperationFailure",'
                 '"details":[{"code":"OperationNotAllowed"}]}}'),                        # under details
]


@pytest.mark.parametrize("http, message", _OTHER_FAILURES)
def test_another_failure_of_another_principal_holds_the_release(http, message):
    """Fini quand (3), the rule m1 of REC1's review unchanged: any failure of another principal's
    command after the neutralization but the platform's refusal, read as such, holds the release —
    a code that can't be read included (prudence)."""
    f, c, vm = _world()
    at = _isolated(f, c, vm)
    _points(f, vm)
    f.caller, f.clock = CONSOLE, lambda: _after(at, 60)
    c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))
    f.caller, f.clock = ATTACKER, lambda: _after(at, 120)
    f.cut_run_command(vm, "attacker", status="Failed", http=http, message=message)
    f.caller = H0
    f.restore(vm, "p-clean", _t(20), _t(40))
    iso = _load_isolation_state(vm)["isolated_at"]
    runs = c.observed_restore(vm, iso, vault=VAULT)["run_commands"]
    assert not any(r["refused"] for r in runs if ATTACKER in r["callers"])
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is False


def test_a_refusal_is_read_where_the_activity_log_carries_it():
    """The forms an activity log event may give a refusal (`properties.statusCode`, else
    `subStatus`; the error of `properties.statusMessage`, a JSON text or its object) — and what is
    not one: an operation that went further than its Started, a Started of another caller or after
    the refusal, an event without its operation."""
    from glorfindel.providers.azure.recovery import _refused, _refused_operations
    msg = '{"error":{"code":"OperationNotAllowed","message":"Operation \'RunCommand\' is not allowed"}}'
    failed = {"status": {"value": "Failed"}, "properties": {"statusCode": "Conflict", "statusMessage": msg},
              "operationId": "op-1", "caller": "x", "eventTimestamp": "2026-11-09T20:09:31Z"}
    assert _refused(failed)
    assert _refused({**failed, "properties": {"statusMessage": msg}, "subStatus": {"value": "Conflict"}})
    assert _refused({**failed, "properties": {"statusCode": "conflict", "statusMessage": {
        "status": "Failed", "error": {"code": "operationNotAllowed"}}}})
    assert not _refused({**failed, "status": {"value": "Succeeded"}})
    assert not _refused({**failed, "properties": {"statusCode": "Conflict", "statusMessage": "{not json"}})
    assert not _refused({**failed, "properties": None})
    started = {"status": {"value": "Started"}, "operationId": "OP-1", "caller": "x",
               "eventTimestamp": "2026-11-09T20:09:29Z"}
    assert _refused_operations([started, failed]) == {"op-1"}
    assert _refused_operations([{**started, "caller": "y"}, failed]) == set()
    assert _refused_operations([{**started, "eventTimestamp": "2026-11-09T20:09:40Z"}, failed]) == set()
    assert _refused_operations([started, {**started, "status": {"value": "Succeeded"}}, failed]) == set()
    assert _refused_operations([{**started, "operationId": ""}, {**failed, "operationId": ""}]) == set()
    # Review round 1: one Started at most per refusal, the closest before it, within a minute.
    earlier = {**started, "eventTimestamp": "2026-11-09T20:09:20Z"}
    assert _refused_operations([earlier, started, failed]) == set()           # two Started, one refusal
    assert _refused_operations([{**started, "eventTimestamp": "2026-11-09T19:59:31Z"}, failed]) == set()
    assert _refused_operations([{**started, "eventTimestamp": "2026-11-09T20:08:31Z"}, failed]) == {"op-1"}
    assert _refused_operations([{**started, "eventTimestamp": "2026-11-09T20:08:30Z"}, failed]) == set()
    again = {**failed, "eventTimestamp": "2026-11-09T20:09:41Z"}
    assert _refused_operations([earlier, failed, {**started, "eventTimestamp": "2026-11-09T20:09:39Z"},
                                again]) == {"op-1"}                          # two refusals, a Started each
    assert _refused_operations([failed]) == {"op-1"}                          # its Started not logged
    # Review round 2: an operation that went further than its Started — an Accepted, a Succeeded of
    # the same caller within the window, with no Started beside it — is not refused.
    for went in ("Accepted", "Succeeded"):
        assert _refused_operations([{**started, "status": {"value": went}}, failed]) == set(), went


def _log_by_hand(f, vm, caller: str, op: str, at: datetime, status: str, refused: bool = False) -> None:
    """One activity log event written as a client choosing its `operationId` would leave it (the
    review's hypothesis: its origin is unmeasured)."""
    failed = ({"http": "Conflict", "message": '{"error":{"code":"OperationNotAllowed","message":"x"}}'}
              if refused else None)
    f.activity.append({"resource_id": vm, "op": "Microsoft.Compute/virtualMachines/runCommand/action",
                       "status": status, "at": at, "caller": caller, "op_id": op, "failed": failed})


@pytest.mark.parametrize("starts", [(-5, -2), (-600,)], ids=["two-started", "ten-minutes-before"])
def test_a_cut_command_never_hides_behind_a_refusal_of_its_id(starts):
    """Review round 1: an attacker's command cut by the deallocation leaves its Started alone; a
    later refusal under the same operationId (a client choosing it) takes at most one Started, the
    closest before it, within a minute — two Started for one refusal, or one ten minutes before,
    hold the release."""
    f, c, vm = _world()
    at = _isolated(f, c, vm)
    _points(f, vm)
    f.caller, f.clock = CONSOLE, lambda: _after(at, 60)
    c._neutralize_run_command("rg-app", "web", f.compute.virtual_machines.get("rg-app", "web"))
    f.caller = H0
    refused_at = 900
    for s in starts:
        _log_by_hand(f, vm, ATTACKER, "op-chosen", _after(at, refused_at + s), "Started")
    _log_by_hand(f, vm, ATTACKER, "op-chosen", _after(at, refused_at), "Failed", refused=True)
    f.restore(vm, "p-clean", _t(20), _t(40))
    iso = _load_isolation_state(vm)["isolated_at"]
    runs = [r for r in c.observed_restore(vm, iso, vault=VAULT)["run_commands"] if ATTACKER in r["callers"]]
    assert not any(r["refused"] for r in runs if r["status"] == "Started")
    assert _pass(c)[0][0]["raw_signal"]["run_command_neutralized"] is False


def test_the_activity_log_is_asked_for_what_a_refusal_needs(monkeypatch):
    """The REST query selects the fields `_refused` reads: without them, every refusal would read as
    another failure — the release held, never one too many."""
    import requests
    asked = []

    class Page:
        ok, status_code, text = True, 200, ""

        def json(self):
            return {"value": []}
    monkeypatch.setattr(requests, "get", lambda url, **kw: asked.append(kw["params"]) or Page())
    f, c, vm = _world()
    c._activity = None
    c._credential = type("Cred", (), {"get_token": lambda self, scope: type("T", (), {"token": "t"})()})()
    c._activity_events(vm, _t(0).isoformat())
    fields = set(asked[0]["$select"].split(","))
    assert {"status", "subStatus", "properties", "operationId", "caller", "claims"} <= fields
    assert "correlationId" in fields          # LEV3c (Q19): a deallocation read whole, by its correlationId


# ── M2, M4 (review) ─────────────────────────────────────────────────────────────────────────────

def test_a_job_naming_no_container_lifts_only_by_the_id_of_its_point():
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, container=False)
    assert _pass(c)[0] == [] and "does not name its container" in _mine()[0]["reason"]
    recovery_watch.RECOVERIES_FILE.unlink(missing_ok=True)   # a second world: the same VM, the same job name
    f2, c2, vm2 = _world()
    _isolated(f2, c2, vm2)
    _points(f2, vm2)
    _from_the_workstation(f2, c2, vm2, container=False, bag="id")
    assert len(_pass(c2)[0]) == 1


def test_a_release_running_is_left_to_it():
    from glorfindel.actions import _save_isolation_state
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    _save_isolation_state(vm, {**_load_isolation_state(vm), "releasing_at": _t(50).isoformat()})
    assert _pass(c) == ([], [])


def test_the_records_of_a_vm_no_longer_isolated_are_dropped_those_of_an_isolated_one_kept():
    import json
    f, c, vm = _world()
    _isolated(f, c, vm)
    _points(f, vm)
    _from_the_workstation(f, c, vm, point="p-during")
    gone = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/gone"
    recovery_watch.RECOVERIES_FILE.parent.mkdir(parents=True, exist_ok=True)
    recovery_watch.RECOVERIES_FILE.write_text(json.dumps({
        f"{gone.lower()}|job-9": {"emitted": "x", "at_epoch": 0},
        f"{vm.lower()}|job-old": {"said": "failed", "at_epoch": 0}}))     # old, its VM still isolated
    _pass(c)
    kept = json.loads(recovery_watch.RECOVERIES_FILE.read_text())
    assert f"{gone.lower()}|job-9" not in kept and f"{vm.lower()}|job-old" in kept
    assert kept[f"{vm.lower()}|{f.jobs[0]['name']}"]["said"] == "point_after"


def test_a_vm_of_another_subscription_is_never_read():
    from glorfindel.response.policy import WrongSubscriptionError
    f, c, vm = _world()
    with pytest.raises(WrongSubscriptionError):
        c.observed_restore(vm.replace("/subscriptions/s/", "/subscriptions/t/"), _t(0).isoformat(), vault=VAULT)


# ── the machine: R1, R2 ──────────────────────────────────────────────────────────────────────

class RecoveryMachine(RuleBasedStateMachine):
    """Isolations, points, restores (every status, every way the job names its point, in place or
    elsewhere, its container named or not, the VM left on or off), Run Commands by the principal that
    restores, by H0, by an attacker (printing the harmless output or not), commands the platform
    refused on a deallocated VM (REC1b), a hostile guest writing the harmless word itself, an
    instance view that carries the guest's word or not (never, on the bench), starts, passes over
    time — and, after each pass, the release the graph would make (neutralized) or none (held). The
    oracles are the test's own journal: the jobs it created and how, the moments it isolated, who
    ran each command, when, and whether the VM ran then — never the guest's word as a proof, which
    an attacker can write; only, present and contrary, as what must hold the release."""

    def __init__(self):
        super().__init__()
        self.minutes = 0.0
        self.emitted: list[tuple[str, str]] = []
        self.iso_at: dict[str, float] = {}            # VM → when the test isolated it
        self.jobs: list[dict] = []                    # the test's own record of each restore
        self.cmds: dict[str, list[dict]] = {}         # VM → each Run Command: when, by whom
        self.deallocs: dict[str, list[dict]] = {}     # VM → each deallocation: when, by whom (ISO8)

    @initialize(view=st.booleans())
    def build(self, view):
        import shutil
        import tempfile
        from pathlib import Path
        import glorfindel.actions as actions
        self.home = Path(tempfile.mkdtemp())
        actions._ISOLATION_STATE_DIR = self.home / "isolation"
        escalations._STORE = self.home / "escalations.jsonl"
        recovery_watch.RECOVERIES_FILE = self.home / "recoveries.json"
        self._cleanup = lambda: shutil.rmtree(self.home, ignore_errors=True)
        self.f, self.c, vm = _world(view=view)
        self.f.clock = lambda: datetime.fromtimestamp(self._now(), tz=timezone.utc)
        sub = next(iter(self.f.subnets.values()))["id"]
        other = self.f.add_vm("rg-app", "db", [{"rg": "rg-app", "name": "db-nic", "ips": ["10.0.1.5"],
                                               "subnet": sub, "nsg": None}])
        self.vms = [vm, other]
        # Both isolated, each with a clean point, one just before the incident and one during it:
        # the sequences then spend their steps on restores, commands and time.
        for i in (0, 1):
            self.isolate(i)
            for before in (60, 5, -10):
                self.point(i, before)

    def teardown(self):
        getattr(self, "_cleanup", lambda: None)()

    def _now(self) -> float:
        return _NOW + self.minutes * 60

    def _runs(self, vm: str) -> bool:
        return self.f.vms[key(vm)]["power"] == "running"

    def _deallocate(self, i: int, by: str) -> None:
        """The VM deallocated under `by` (ISO8: the activity log says who), in the test's journal."""
        vm = self.vms[i]
        self.f.caller, before = by, self.f.caller
        try:
            self.f.deallocate(vm)
        finally:
            self.f.caller = before
        self.deallocs.setdefault(vm, []).append({"at": self._now(), "by": by})

    def _command(self, vm: str, by: str, ran: bool) -> None:
        """The test's journal of one Run Command: done (it ran), or refused (the VM did not run)."""
        self.cmds.setdefault(vm, []).append({"at": self._now(), "by": by, "done": ran, "refused": not ran})

    @rule(i=st.integers(0, 1))
    def isolate(self, i):
        vm = self.vms[i]
        if vm in self.iso_at:
            return
        self.minutes += 1
        at = self._now()
        ran = self._runs(vm)
        self.c.isolate_vm(vm)                         # its session drain: a Run Command by H0
        self._command(vm, H0, ran)
        from glorfindel.actions import _save_isolation_state
        state = _load_isolation_state(vm)
        _save_isolation_state(vm, {**state, "isolated_at": datetime.fromtimestamp(at, tz=timezone.utc).isoformat()})
        self.iso_at[vm] = at

    @rule(i=st.integers(0, 1), before=st.sampled_from([-30, -5, 5, 60]))
    def point(self, i, before):
        vm = self.vms[i]
        ref = self.iso_at.get(vm, self._now())
        name = f"p-{len(self.f.points.get(key(vm), []))}"
        self.f.add_point(vm, name, datetime.fromtimestamp(ref - before * 60, tz=timezone.utc))

    @rule(i=st.integers(0, 1), by=st.sampled_from([CONSOLE, CONSOLE, H0, ATTACKER]), marker=st.booleans())
    def run_command(self, i, by, marker):
        """A Run Command through ARM: the console's neutralization, H0's drain, an attacker's —
        which may print the harmless output (the marker is public)."""
        from azure.core.exceptions import HttpResponseError
        vm = self.vms[i]
        self.minutes += 1
        ran = self._runs(vm)
        try:
            _run(self.f, self.c, vm, "glorfindel: run command neutralized" if marker else "attacker", by)
        except HttpResponseError:
            assert not ran, "a Run Command refused on a VM that runs"
        self._command(vm, by, ran)

    @rule(i=st.integers(0, 1), by=st.sampled_from([CONSOLE, H0, ATTACKER]), marker=st.booleans(),
          deallocated_by=st.sampled_from([CONSOLE, H0, ATTACKER]))
    def refused_command(self, i, by, marker, deallocated_by):
        """The VM deallocated (what `glorfindel restore` does before the vault restores — by the console,
        or by another principal, H0 or an attacker, whose deallocation ties nothing: ISO8), then a Run
        Command on it: refused by the platform, logged Started then Failed (Conflict,
        OperationNotAllowed) under its real caller, the model as it was (REC1b)."""
        self._deallocate(i, deallocated_by)
        self.run_command(i, by, marker)

    @rule(i=st.integers(0, 1), status=st.sampled_from(["Accepted", "Started", "Failed"]), marker=st.booleans())
    def cut_command(self, i, status, marker):
        """An attacker's Run Command that never finished (cut by a deallocation, or failed): no
        Succeeded in the log, its settings in the VM model all the same (round 2, m1)."""
        vm = self.vms[i]
        if not self._runs(vm):
            return                                    # it would be refused: refused_command
        self.minutes += 1
        self.f.caller = ATTACKER
        try:
            self.f.cut_run_command(vm, "glorfindel: run command neutralized" if marker else "attacker", status)
        finally:
            self.f.caller = H0
        self.cmds.setdefault(vm, []).append({"at": self._now(), "by": ATTACKER, "done": False, "refused": False})

    @rule(i=st.integers(0, 1), marker=st.booleans())
    def hostile_guest(self, i, marker):
        """Root on the VM writes a word in the agent's status — the harmless one, or another: no Run
        Command, nothing in the activity log."""
        v = self.f.vms[key(self.vms[i])]
        v["said"] = {"message": f"Enable succeeded:\n[stdout]\n{NEUTRALIZED_MARKER if marker else 'rooted'}\n[stderr]\n",
                     "time": datetime.fromtimestamp(self._now(), tz=timezone.utc)}

    @rule(i=st.integers(0, 1), data=st.data(), start=st.sampled_from([-10, 2, 10]),
          status=st.sampled_from(["Completed", "Completed", "Failed", "Cancelled", "InProgress"]),
          bag=st.sampled_from(["time", "time", "id", "none"]), power=st.sampled_from(["running", "running", "deallocated"]),
          kind=st.sampled_from(["replace", "replace", "disks", "new_vm"]), container=st.sampled_from([True, True, False]))
    def restore(self, i, data, start, status, bag, power, kind, container):
        vm = self.vms[i]
        pts = self.f.points.get(key(vm), [])
        if not pts:
            return
        p = data.draw(st.sampled_from(pts), label="point")
        begin = self._now() + start * 60
        end = None if status == "InProgress" else begin + 15 * 60
        name = self.f.restore(vm, p["name"], datetime.fromtimestamp(begin, tz=timezone.utc),
                              datetime.fromtimestamp(end, tz=timezone.utc) if end else None,
                              status="Completed" if status == "InProgress" else status, bag=bag, power=power,
                              kind=kind, container=container)
        self.jobs.append({"vm": vm, "name": name, "start": begin, "end": end, "status": status,
                          "point": p["time"].timestamp(), "named": bag != "none", "kind": kind,
                          "container": container, "by_id": bag == "id"})

    @rule(i=st.integers(0, 1), start=st.sampled_from([2, 10]),
          neutralize=st.sampled_from(["console"] * 4 + ["none", "attacker"]),
          status=st.sampled_from(["Completed"] * 5 + ["Failed"]),
          kind=st.sampled_from(["replace"] * 5 + ["disks"]),
          container=st.sampled_from([True] * 5 + [False]),
          power=st.sampled_from(["running"] * 5 + ["deallocated"]),
          hostile=st.sampled_from([None, None, "marker", "other"]),
          during=st.sampled_from([False] * 5 + [True]),
          between=st.sampled_from(["none"] * 4 + ["refused", "cut"]),
          refused_by=st.sampled_from([CONSOLE, ATTACKER, H0]),
          deallocated_by=st.sampled_from(["same"] * 4 + [H0, ATTACKER]),
          passes=st.lists(st.sampled_from([6, 16, 30]), max_size=3))
    def workstation(self, i, start, neutralize, status, kind, container, power, hostile, during, between,
                    refused_by, deallocated_by="same", passes=()):
        """What `glorfindel restore` does from the workstation — the console's harmless Run Command,
        then an in-place restore of the clean point taken before the isolation: the case to prove —
        each part of it drawn otherwise once in a while: no neutralization, an attacker's command
        printing the marker, a failed job, a restore elsewhere, no container named, the VM left off,
        a point of the incident, root writing a word after the boot (the harmless one, or another);
        and, between the neutralization and the deallocation that precedes the restore, an
        attacker's command that failed or was cut, or, after it, a Run Command the platform refuses
        (REC1b: the restore tried again, by the console or by another). The deallocation is the
        principal's that ran the command, as `glorfindel restore` runs both (ISO8: what ties the
        command to the restore) — or, once in a while, another's (H0, an attacker): it ties nothing. Then,
        drawn, the watch's passes at once (ISO8, r1: the case to prove reached in a few dozen sequences,
        not left to a pass drawn later by chance)."""
        vm = self.vms[i]
        if vm not in self.iso_at:
            return
        if neutralize != "none":
            self.run_command(i, CONSOLE if neutralize == "console" else ATTACKER, True)
        if between == "cut":
            self.cut_command(i, "Failed", False)
        same = ATTACKER if neutralize == "attacker" else CONSOLE
        self._deallocate(i, same if deallocated_by == "same" else deallocated_by)   # as `glorfindel restore` does
        if between == "refused":
            self.run_command(i, refused_by, True)
        pts = sorted(self.f.points[key(vm)], key=lambda p: p["time"])
        point = pts[-1] if during else pts[0]
        begin = self._now() + start * 60
        name = self.f.restore(vm, point["name"], datetime.fromtimestamp(begin, tz=timezone.utc),
                              datetime.fromtimestamp(begin + 900, tz=timezone.utc), status=status, kind=kind,
                              container=container, power=power)
        self.jobs.append({"vm": vm, "name": name, "start": begin, "end": begin + 900, "status": status,
                          "point": point["time"].timestamp(), "named": True, "kind": kind,
                          "container": container, "by_id": False})
        if hostile:
            word = NEUTRALIZED_MARKER if hostile == "marker" else "rooted"
            self.f.vms[key(vm)]["said"] = {"message": f"Enable succeeded:\n[stdout]\n{word}\n[stderr]\n",
                                           "time": datetime.fromtimestamp(begin + 960, tz=timezone.utc)}
        for minutes in passes:
            self.recovery_pass(minutes)

    @rule(i=st.integers(0, 1))
    def start_vm(self, i):
        v = self.f.vms[key(self.vms[i])]
        if v["power"] != "running":
            v["power"] = "running"
            if v["last_output"]:
                v["said"] = {"message": v["last_output"], "time": datetime.fromtimestamp(self._now(), tz=timezone.utc)}

    @rule(minutes=st.sampled_from([6, 16, 30]))
    def recovery_pass(self, minutes):
        self.minutes += minutes
        isolated = {vm for vm in self.vms if _load_isolation_state(vm) is not None}
        out: list[dict] = []
        for r in recovery_watch.recovery_pass(self.c, out.append, now=self._now()):
            event(f"recovery {r['outcome']}")
        for sig in out:
            vm = sig["resource_id"]
            assert vm in isolated, f"R1: a recovery_complete for {vm}, not isolated"
            mine = [j for j in self.jobs if j["vm"] == vm and j["start"] > self.iso_at[vm]]
            assert mine, f"R1: a recovery_complete for {vm} without a restore after its isolation"
            last = max(mine, key=lambda j: j["start"])
            assert last["status"] == "Completed" and last["end"] is not None, f"R1: {last}"
            assert last["kind"] == "replace", f"R1: released on a restore elsewhere: {last}"
            assert last["container"] or last["by_id"], f"R1: a job naming no container, its point by time: {last}"
            assert last["named"] and last["point"] < self.iso_at[vm], f"R1: point not before the incident: {last}"
            assert self.f.vms[key(vm)]["power"] == "running", "R1: the VM does not run"
            if sig["raw_signal"]["run_command_neutralized"] is True:
                event("recovery neutralized")
                cmds = [c for c in self.cmds.get(vm, []) if c["at"] >= self.iso_at[vm]]
                before = [c for c in cmds if c["done"] and c["at"] < last["start"]]
                assert before and before[-1]["by"] == CONSOLE, (
                    f"R1: neutralized, yet the last Run Command before the restore was {before[-1:]}")
                # ISO8 (R-E10): none after it of anyone, the console's own included, but the platform's refusals.
                assert all(c["refused"] for c in cmds if c["at"] > before[-1]["at"]), (
                    f"R1: neutralized, yet a Run Command after it, finished or not, its own included: {cmds}")
                done = before[-1]["at"]
                assert any(d["by"] == CONSOLE and done <= d["at"] <= done + recovery_watch.DEALLOCATE_AFTER_S
                           and d["at"] < last["start"] for d in self.deallocs.get(vm, [])), (
                    f"R1: neutralized, yet the console did not deallocate the VM after its command, before the "
                    f"job: {self.deallocs.get(vm)}")
                said = self.f.vms[key(vm)].get("said")
                if self.f.view_run_command and said and said["time"].timestamp() > last["end"]:
                    assert NEUTRALIZED_MARKER in said["message"], (
                        f"R1: neutralized, yet the guest's word after the restore contradicts it: {said}")
            assert (vm, last["name"]) not in self.emitted, f"R2: twice for {last['name']}"
            self.emitted.append((vm, last["name"]))
            if sig["raw_signal"]["run_command_neutralized"] is True:
                # What the graph does in non_disruptive: the release; held otherwise.
                self.c.release_isolation(vm)
                self.iso_at.pop(vm, None)

    @invariant()
    def one_card_per_job_and_reason(self):
        ids = [e["signal_id"] for e in escalations.pending() if str(e.get("signal_id") or "").startswith("recovery-")]
        assert len(ids) == len(set(ids)), f"R2: two cards for one job and one reason: {ids}"
        vms = [i.split("-job-")[0] for i in ids]
        assert len(vms) == len(set(vms)), f"R2: two of its cards pending on one VM: {ids}"


def test_never_a_release_without_a_recovery_proven_on_azure(monkeypatch):
    import glorfindel.actions as actions
    monkeypatch.setattr(actions, "_ISOLATION_STATE_DIR", actions._ISOLATION_STATE_DIR)
    monkeypatch.setattr(escalations, "_STORE", escalations._STORE)
    monkeypatch.setattr(recovery_watch, "RECOVERIES_FILE", recovery_watch.RECOVERIES_FILE)
    run_state_machine_as_test(RecoveryMachine, settings=settings(
        max_examples=int(os.environ.get("GLORFINDEL_INVARIANT_EXAMPLES", "60")),
        stateful_step_count=int(os.environ.get("GLORFINDEL_INVARIANT_STEPS", "30")),
        deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much]))


def test_the_machine_reaches_the_neutralized_case(monkeypatch):
    """ISO8, r1 (1): the machine's own `workstation`, then its passes, emits a NEUTRALIZED recovery_complete —
    the branch where its R1 oracles on a neutralization hold is reached (a deallocation logged under another
    principal than the command's had made it unreachable, the suite green); the same restore deallocated by
    H0 or by an attacker ties nothing: emitted not neutralized, the release held."""
    import sys
    import glorfindel.actions as actions
    monkeypatch.setattr(actions, "_ISOLATION_STATE_DIR", actions._ISOLATION_STATE_DIR)
    monkeypatch.setattr(escalations, "_STORE", escalations._STORE)
    monkeypatch.setattr(recovery_watch, "RECOVERIES_FILE", recovery_watch.RECOVERIES_FILE)
    monkeypatch.setattr(sys.modules[__name__], "event", lambda *a, **k: None)     # outside a Hypothesis run
    real = recovery_watch.recovery_pass
    emitted: list[dict] = []
    monkeypatch.setattr(recovery_watch, "recovery_pass",
                        lambda c, emit, now=None: real(c, lambda s: (emitted.append(s), emit(s)), now=now))
    for by, neutralized in (("same", [True]), (H0, [False]), (ATTACKER, [False])):
        emitted.clear()
        m = RecoveryMachine()
        try:
            m.build(False)
            m.workstation(0, 2, "console", "Completed", "replace", True, "running", None, False, "none", CONSOLE, by)
            for _ in range(3):
                m.recovery_pass(16)
            assert [s["raw_signal"]["run_command_neutralized"] for s in emitted] == neutralized, (by, emitted)
            assert (m.vms[0] in m.iso_at) is (neutralized != [True]), "released only when neutralized"
        finally:
            m.teardown()


def test_the_watch_runs_the_pass_in_its_housekeeping(monkeypatch):
    """The watch starts the pass from its loop, in a thread of its own, off in a dry run or at 0
    (glorfindel/watch/housekeeping.py, WCH1; tests/unit/test_watch_loop.py for each guard)."""
    from glorfindel.watch import passes
    from .test_watch_loop import _housekeeping, _join, _ticking
    w, calls, _ = _ticking()
    w._ttl_check_counter = 29
    w.tick()
    assert calls.count("_recoveries") == 1
    ran: list = []
    monkeypatch.setattr(passes, "_watch_recovery_pass", lambda *a: ran.append(a))
    monkeypatch.delenv("GLORFINDEL_RECOVERY_INTERVAL_S", raising=False)
    hk, _, _ = _housekeeping(monkeypatch)
    assert hk._recovery_every_s == 60.0
    hk._recoveries()
    assert hk._recovery_thread._thread.name == "recoveries"
    _join("recoveries")
    assert len(ran) == 1
    for dry_run, every in ((True, "60"), (False, "0")):
        hk, _, _ = _housekeeping(monkeypatch, dry_run=dry_run, GLORFINDEL_RECOVERY_INTERVAL_S=every)
        hk._recoveries()
        assert hk._recovery_thread._thread is None


# ── LEV2 (#690): the door's facts change not what the model reads; LEV3: they hold the lift ───────

def test_the_door_facts_of_a_third_party_holding_its_rights_change_no_lift_nor_the_models_message():
    """LEV2 reads who acted on the VM and their rights, for the isolation card: a third party that wrote
    an extension and still holds Owner — the door proven open. LEV3: the watch's rule HOLDS the lift
    (a card `lift_door_open`, no signal); the message to the model is the same to the byte with the
    facts written or not."""
    import json as _json
    from glorfindel import door_facts
    from glorfindel.agent import _build_user_message

    f, c, vm = _world()
    c._rest = f.rest
    f.clock = lambda: _t(10)
    _isolated(f, c, vm)
    f.log(vm + "/extensions/VMAccessForLinux", "Microsoft.Compute/virtualMachines/extensions/write",
          caller=ATTACKER, at=_t(5))
    f.assign("/subscriptions/s", ATTACKER, "Owner")
    [r] = door_facts.facts_pass(c, now=_NOW + 600)
    facts = door_facts.load(vm)
    third = next(a for a in facts["actors"] if ATTACKER in a["ids"])
    assert third["rights"]["verdict"] == "held"
    _points(f, vm)
    _from_the_workstation(f, c, vm)
    signals, report = _pass(c)
    assert [x["outcome"] for x in report] == ["card"] and signals == []
    [card] = [e for e in _mine() if e["escalation_type"] == "lift_door_open"]
    assert card["action"] == "review_door" and ATTACKER in card["reason"]
    sig = recovery_watch._signal(vm, "azure", c.observed_restore(vm, _load_isolation_state(vm)["isolated_at"],
                                                                  vault=VAULT), True, _NOW + 3600)
    assert "door" not in _json.dumps(sig) and ATTACKER not in _json.dumps(sig)
    with_facts = _build_user_message(sig, []).encode()
    door_facts._file(vm).unlink()
    assert _build_user_message(sig, []).encode() == with_facts
