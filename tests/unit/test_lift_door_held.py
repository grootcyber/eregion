"""LEV5c (#1826; docs/design/levee-probation.md, Q5 of 07/12): a VM held before the door — case 1 (the
neutralization not proven), case 2 (a detection after the restore), case 3 (a lift hold, ``lift_human``) — has its
door read all the same: by the watch at its pass (noted, the console and the bot show it) and by a human's lift at
its gesture. The hold stays — it says who lifts, a human —, the door says whether in one click: open or unreadable,
the door's confirmation asked (``--door``, the request's ``door``), never one click; closed, the lift as before. No
autonomous lift changes: the hold's verdict and its card are the same.

The real watch on the in-memory Azure (fake_azure.FakeAzure, the helpers of test_recovery_watch.py), the real plan of
a human's lift (``human_lift.plan``); every identifier is made up; a throwaway HOME (the conftest); no Azure, no
network, no model. Mutants M2530–M2533 (scripts/mutants/LEV5c.py).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import pytest
from click.testing import CliRunner

import eregion_core.action_queue as aq
from glorfindel import cli, escalations, human_lift, lift_door, lift_facts, lift_holds, lift_signals, recovery_watch
from glorfindel.response.lift import HOLD

from . import test_recovery_watch as rw

THIRD = "0f0f0f0f-0000-4000-8000-000000000001"     # an object id: its assignments tie to it
HOLDS = ["a hold", "lift_human", "a detection after the restore", "neutralization not proven"]
CARD = {"a hold": "lift_human", "lift_human": "lift_human", "a detection after the restore":
        "lift_signal_after_restore"}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    rw._NOW = time.time()
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", rw.VAULT)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{rw.CONSOLE}, another-restorer")
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", rw.H0)
    monkeypatch.delenv("GLORFINDEL_LIFT_LOG_SETTLE_S", raising=False)
    monkeypatch.delenv("GLORFINDEL_INJECTOR_PRINCIPALS", raising=False)
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


def _door(f, door: str) -> None:
    """A third party acted on the VM before the restore and keeps Owner (open), or a group keeps it, its members
    unread (unreadable); nobody (closed)."""
    if door == "closed":
        return
    f.clock = lambda: rw._t(-10)
    f.log(f"{_VM[0]}/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD,
          at=rw._t(-10))
    if door == "open":
        f.assign("/subscriptions/s", THIRD, "Owner")
    else:
        f.assign("/subscriptions/s", "group-1", "Owner", principal_type="Group")
    f.clock = lambda: datetime.now(timezone.utc)


_VM: list[str] = [""]


def _held(monkeypatch, hold: str, door: str):
    """The VM isolated, restored from the workstation, held by ``hold``, its door ``door``; the watch's pass at
    +60 minutes (the job ended at +40, the log's margin past)."""
    f, c, vm = rw._world()
    _VM[0] = vm
    _door(f, door)
    if hold == "a hold":
        lift_holds.set_hold(vm, by="console", why="kept")
    if hold == "lift_human":
        from glorfindel.config_lift import LiftConfig
        monkeypatch.setattr(lift_facts, "config", lambda: (LiftConfig(), ["WEB"], ""))
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm, neutralize=hold != "neutralization not proven")
    if hold == "a detection after the restore":
        lift_signals.note({"event": "detection", "resource_id": vm, "timestamp": rw._t(50).isoformat(),
                           "raw_signal": {"first_result_row": {"TimeGenerated": rw._t(45).isoformat()}},
                           "context": {"rule_name": "boot-replay"}})
    signals, report = rw._pass(c, 60)
    return f, c, vm, signals, report


def _hold_kept(hold: str, vm: str, signals: list[dict]) -> None:
    """The hold's verdict and card as before LEV5c: nothing lifted alone."""
    if hold == "neutralization not proven":
        [sig] = signals                                          # emitted as before, the precondition holding it
        v = recovery_watch.noted_verdict(sig["signal_id"])
        assert v["kind"] == HOLD and v["case"] == 1, v
        return
    assert signals == []
    assert any(e["escalation_type"] == CARD[hold] for e in rw._mine())
    assert not any(e["escalation_type"] == "lift_door_open" for e in rw._mine())


# ── 1. The watch reads the door past a hold, the hold kept ────────────────────────────────────────

@pytest.mark.parametrize("hold", HOLDS)
@pytest.mark.parametrize("door", ["open", "unreadable"])
def test_the_watch_reads_the_door_past_a_hold_and_keeps_the_hold(monkeypatch, hold, door):
    from eregion_console import lift_view
    from glorfindel import bot_lift
    _f, _c, vm, signals, _report = _held(monkeypatch, hold, door)
    _hold_kept(hold, vm, signals)
    s = lift_door.state(vm)
    assert s["door"] == door and s["read_at"], s                # before LEV5c: not_read, one click
    view = lift_view.lift_of(vm)
    assert view["door"] == door and view["one_click"] is False and view["said"] != lift_door.NOT_READ_SAID
    if hold in CARD:
        card = next(e for e in rw._mine() if e["escalation_type"] == CARD[hold])
        assert f"the door reads {door}" in bot_lift.field(card)[1]
    assert lift_door.refusal(vm, None) and lift_door.refusal(vm, door) == ""


@pytest.mark.parametrize("hold", HOLDS)
def test_a_door_read_closed_past_a_hold_still_holds(monkeypatch, hold):
    _f, c, vm, signals, _report = _held(monkeypatch, hold, "closed")
    _hold_kept(hold, vm, signals)
    assert lift_door.state(vm)["door"] == "closed" and lift_door.refusal(vm, None) == ""
    if hold in ("a hold", "lift_human", "a detection after the restore"):
        assert rw._pass(c, 300)[0] == []                         # never falls alone, closed or not


@pytest.mark.parametrize("hold", ["a hold", "a detection after the restore"])
def test_past_a_hold_the_rule_reads_the_door_and_nothing_after_it(monkeypatch, hold):
    """The door read past the hold, and no further: the rule's ports (read live, LEV4) and the reinfection are for a
    verdict the hold has already given — never read for it (a human's lift reads its probation's ports, its own)."""
    after = []
    monkeypatch.setattr(lift_facts, "ports_plan", lambda c, rid: after.append("ports") or {"needed": False})
    monkeypatch.setattr(lift_facts, "reinfected", lambda rid: after.append("reinfected") or False)
    _f, c, vm, signals, _report = _held(monkeypatch, hold, "closed")
    _hold_kept(hold, vm, signals)
    assert lift_door.state(vm)["door"] == "closed" and after == [], after       # the watch's pass
    p = _plan(c, vm)                     # a human's lift reads its probation's ports itself (LEV4), once
    assert p["door"] == "closed" and after == ["ports"], after


def test_a_configuration_unreadable_reads_no_door_past_its_hold(monkeypatch):
    """LEV5b kept: the lift's configuration unread at the watch — every lift human, no door read there (a lift
    reads it as ``unreadable`` at its gesture)."""
    from glorfindel import config as cfg
    f, c, vm = rw._world()
    _VM[0] = vm
    _door(f, "open")
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)

    def refuse(*a, **k):
        raise cfg.ConfigError("x")
    monkeypatch.setattr(cfg, "load_glorfindel_config", refuse)
    monkeypatch.setattr(cfg, "resolve_backup_vault", lambda explicit=None: (rw.VAULT, "", ""))
    signals, _ = rw._pass(c)
    assert signals == [] and any(e["escalation_type"] == "lift_human" for e in rw._mine())
    assert lift_door.state(vm)["door"] == "not_read"


def test_the_door_of_a_neutralization_not_proven_unread_leaves_the_hold_emitted(monkeypatch):
    """The rule failing past case 1: the hold emitted as before, nothing noted of the door."""
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(lift_facts, "judge", boom)
    _f, _c, vm, signals, _report = _held(monkeypatch, "neutralization not proven", "open")
    [sig] = signals
    assert recovery_watch.noted_verdict(sig["signal_id"])["case"] == 1
    assert lift_door.state(vm)["door"] == "not_read"


# ── 2. A human's lift reads the door past the hold: never one click on open or unreadable ─────────

def _plan(c, vm):
    return human_lift.plan(c, vm, now=rw._NOW + 3600)


@pytest.mark.parametrize("hold", ["a hold", "lift_human", "a detection after the restore"])
@pytest.mark.parametrize("door", ["open", "unreadable"])
def test_a_humans_lift_of_a_held_vm_reads_the_door_and_asks_its_confirmation(monkeypatch, hold, door):
    _f, c, vm, _signals, _report = _held(monkeypatch, hold, door)
    p = _plan(c, vm)
    assert p["restore"] == "read" and p["door"] == door, p
    v = p["verdict"] or {}
    assert v.get("kind") == HOLD and v.get("case") in (2, 3), v   # the hold kept: who lifts
    assert any(s.startswith(f"the door, read past the hold, reads {door}") for s in p["said"]), p["said"]
    assert human_lift.door_refused(p, None, vm)                 # never one click
    assert human_lift.door_refused(p, door, vm) == ""           # the door confirmed: the human lifts
    if hold == "a hold":
        assert lift_holds.held(vm)                              # the plan clears nothing


@pytest.mark.parametrize("hold", ["a hold", "a detection after the restore"])
def test_a_humans_lift_of_a_held_vm_whose_door_reads_closed_is_one_click(monkeypatch, hold):
    _f, c, vm, _signals, _report = _held(monkeypatch, hold, "closed")
    p = _plan(c, vm)
    assert p["door"] == "closed" and (p["verdict"] or {}).get("kind") == HOLD
    assert any(s.startswith("the door, read past the hold, reads closed") for s in p["said"])
    assert human_lift.door_refused(p, None, vm) == ""


def test_a_humans_lift_where_case_one_held_the_watch_reads_the_door_too(monkeypatch):
    """Case 1 is the watch's (the neutralization it read); at the gesture the door was read before LEV5c already —
    the same door the watch now notes."""
    _f, c, vm, _signals, _report = _held(monkeypatch, "neutralization not proven", "open")
    p = _plan(c, vm)
    assert p["door"] == "open" == lift_door.state(vm)["door"]
    assert human_lift.door_refused(p, None, vm) and human_lift.door_refused(p, "open", vm) == ""


# ── 3. Every path: the CLI and the queue ──────────────────────────────────────────────────────────

def _wrap(monkeypatch):
    real = human_lift.plan
    monkeypatch.setattr(human_lift, "plan", lambda c, rid, **kw: real(c, rid, **{**kw, "now": rw._NOW + 3600}))


@pytest.mark.parametrize("argv", [["release"], ["reset"]])
def test_the_cli_refuses_one_click_on_a_held_vm_whose_door_reads_open(monkeypatch, argv):
    from glorfindel import gestures
    _f, c, vm, _signals, _report = _held(monkeypatch, "a hold", "open")
    _wrap(monkeypatch)
    ran = []
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda dry_run=False: c)
    monkeypatch.setattr(gestures, "release_needed", lambda conn, rid, **_: True)
    monkeypatch.setattr(gestures, "reset_targets", lambda rid: ([{"resource_id": rid}], []))
    monkeypatch.setattr(human_lift, "engage", lambda rid, lift, by, fn, *a, **k: ran.append(lift.get("door"))
                        or {"status": "x", "failed": [], "deleted": [], "note": ""})
    monkeypatch.setattr(gestures, "reset_apply", lambda conn, rid, i, b, say=None, lift=None, **_:
                        ran.append((lift or {}).get("door")) or [])
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    r = CliRunner().invoke(cli.cli, [argv[0], vm, "--yes"])
    said = " ".join(r.output.split())
    assert r.exit_code != 0 and ran == [] and "the door reads open" in said, r.output
    r = CliRunner().invoke(cli.cli, [argv[0], vm, "--yes", "--door", "open"])
    assert ran == ["open"], r.output


@pytest.mark.parametrize("verb", ["release_isolation", "reset"])
def test_the_queue_refuses_a_held_vm_whose_door_reads_open_unless_the_request_carries_it(monkeypatch, verb):
    from types import SimpleNamespace

    from glorfindel import gestures
    from glorfindel.queue_watch import QueueWatch
    _f, c, vm, _signals, _report = _held(monkeypatch, "lift_human", "open")
    _wrap(monkeypatch)
    done = []
    monkeypatch.setattr(gestures, "release_needed", lambda conn, rid, **_: True)
    monkeypatch.setattr(gestures, "reset_targets", lambda rid: ([{"resource_id": rid}], []))
    monkeypatch.setattr(gestures, "reset_apply", lambda conn, rid, *a, **k: done.append("reset") or [])
    monkeypatch.setattr(gestures, "released", lambda *a, **k: None)
    monkeypatch.setattr(human_lift, "prepare", lambda *a, **k: None)
    monkeypatch.setattr(human_lift, "after", lambda *a, **k: "")
    monkeypatch.setattr(human_lift, "engage", lambda rid, lift, by, fn, *a, **k: done.append(lift.get("door"))
                        or {"status": "released", "failed": [], "deleted": [], "note": ""})
    fake = SimpleNamespace(connector=c, _settle=lambda *a, **k: None, _check=lambda *a, **k: None)
    do = {"release_isolation": QueueWatch._do_release_isolation, "reset": QueueWatch._do_reset}[verb]
    req = SimpleNamespace(resource_id=vm, service="console", verb=verb, by={}, door="")
    with pytest.raises(aq.Refused) as e:
        do(fake, req, None, {})
    assert "the door reads open" in str(e.value) and done == []
    got = do(fake, SimpleNamespace(resource_id=vm, service="console", verb=verb, by={}, door="open"), None, {})
    assert got[0] == "done", got                                 # the door confirmed: the lift goes on
