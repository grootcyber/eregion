"""LEV3 (#690; docs/design/levee-probation.md §3, §4, §5): the ONE rule of the lift after a restore.

The neutral rule (glorfindel/response/lift.py): its cases in order, no verdict before the margin, the
door, the proof of an exercise. The adapter's excuses (door_excuse.py): each caller excused for its own
operations only. The 400 of a tenant without PIM (Jonathan, 02/12). Then the watch on the in-memory
Azure (fake_azure.FakeAzure, the helpers of test_recovery_watch.py): a real incident lifts into
probation, a proven exercise alone, a label without proof or a VM in production as a real incident, a
third party that keeps its rights holds the quarantine with a card until its rights read absent and
lift.settle_s; a hold, `lift_human`, a detection after the restore hold it; the precondition reads the
verdict back; the model's message is the same to the byte; `restore --wait` no longer lifts; a human's
lift reads the restore itself; the hold only a human clears.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

import pytest

from glorfindel import escalations, lift_holds, lift_signals, probation, recovery_watch
from glorfindel.actions import _load_isolation_state
from glorfindel.response.lift import (
    EXERCISE, HOLD, PROBATION, WAIT, LiftFacts, door_verdict, exercise_proof, lift_verdict, prudent_zone)

from . import test_recovery_watch as rw
from .fake_azure import key

ORODRUIN = "orodruin-oid"
THIRD = "0f0f0f0f-0000-4000-8000-000000000001"     # an object id: its assignments tie to it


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


# ── The neutral rule ─────────────────────────────────────────────────────────────────────────────

NOW = 1_800_000_000.0
CLOSED = {"verdict": "closed", "why": [], "third": [], "plan": []}
OPEN = {"verdict": "open", "why": ["x acted and keeps Owner"], "third": [], "plan": ["Verify"]}
PROVEN = {"proven": True, "zone": "bench", "run": "r", "why": "exercise r"}


def _facts(**kw) -> LiftFacts:
    base = dict(now=NOW, job_end=NOW - 1000, settle_s=900, door=CLOSED)
    return LiftFacts(**{**base, **kw})


def test_no_verdict_before_the_end_of_the_job_plus_the_margin():
    assert lift_verdict(_facts(job_end=NOW - 899), lift_human=False).kind == WAIT
    assert lift_verdict(_facts(job_end=None), lift_human=False).kind == WAIT
    assert lift_verdict(_facts(job_end=NOW - 900), lift_human=False).kind == PROBATION


def test_the_cases_in_order_the_first_that_applies():
    """§3.1: each case wins over every one after it."""
    every = dict(recovery_why="neutralization not proven", signals_after=({"rule": "r", "at": "t"},),
                 hold={"by": "console", "at": "t"}, exercise=PROVEN, door=OPEN, reinfected=True,
                 ports={"needed": True, "placed": False, "why": "no room"})
    cleared = [("recovery_why", ""), ("signals_after", ()), ("hold", None), ("exercise", None), ("door", CLOSED),
               ("reinfected", False), ("ports", None)]
    expect = [(HOLD, 1), (HOLD, 2), (HOLD, 3), (EXERCISE, 4), (HOLD, 5), (HOLD, 6), (HOLD, 7), (PROBATION, 8)]
    facts = dict(every)
    for i, (kind, case) in enumerate(expect):
        v = lift_verdict(_facts(**facts), lift_human=False)
        assert (v.kind, v.case) == (kind, case), (i, v)
        if i < len(cleared):
            facts[cleared[i][0]] = cleared[i][1]


def test_lift_human_is_case_three_and_cards_name_the_case():
    v = lift_verdict(_facts(exercise=PROVEN), lift_human=True)
    assert (v.kind, v.case, v.card) == (HOLD, 3, "lift_human") and v.human_only
    door = lift_verdict(_facts(door=OPEN), lift_human=False)
    assert (door.case, door.card) == (5, "lift_door_open") and not door.human_only and "Verify" in door.steps


def test_an_exercise_lifts_without_probation_only_in_bench_or_twin_and_never_as_real():
    assert lift_verdict(_facts(exercise={**PROVEN, "zone": "twin"}), lift_human=False).kind == EXERCISE
    for ex, as_real in (({**PROVEN, "zone": "production"}, False), (PROVEN, True),
                        ({**PROVEN, "proven": False}, False)):
        assert lift_verdict(_facts(exercise=ex, as_real=as_real), lift_human=False).kind == PROBATION


def test_the_original_disks_are_named_in_every_verdict():
    for kw in ({}, {"door": OPEN}, {"exercise": PROVEN}):
        v = lift_verdict(_facts(disks=("/d/os-1",), **kw), lift_human=False)
        assert v.disks == ("/d/os-1",) and any("/d/os-1" in s and "do not delete" in s for s in v.steps)


def test_the_most_prudent_zone():
    assert prudent_zone("bench", "bench") == "bench" and prudent_zone("bench", "twin") == "twin"
    assert prudent_zone("bench", "production") == "production"
    assert prudent_zone("bench", "") == "production" and prudent_zone("Bench") == "production"
    assert prudent_zone() == "production"


def _actor(ids, rights, *excuses, role=""):
    return {"ids": ids, "role": role, "rights": {"verdict": rights, "held": [{"role": "Owner", "scope": "sub",
                                                                               "assignment": "/a/1"}]
                                                  if rights == "held" else []},
            "gestures": [{"operation": "Microsoft.Compute/virtualMachines/extensions/write", "excused": e}
                         for e in excuses]}


def test_the_door_closed_open_or_unreadable():
    assert door_verdict({"verdict": "none", "actors": []})["verdict"] == "closed"
    assert door_verdict({"verdict": "seen", "actors": [_actor(["a"], "held", "glorfindel")]})["verdict"] == "closed"
    assert door_verdict({"verdict": "seen", "actors": [_actor(["a"], "absent", "")]})["verdict"] == "closed"
    held = door_verdict({"verdict": "seen", "actors": [_actor(["a"], "held", "restore", "")]})
    assert held["verdict"] == "open" and any("az role assignment delete --ids /a/1" in s for s in held["plan"])
    assert door_verdict({"verdict": "seen", "actors": [_actor(["a"], "unreadable", "")]})["verdict"] == "unreadable"
    assert door_verdict({"verdict": "unreadable", "actors": [], "unreadable": ["HTTP 500"]})["verdict"] == "unreadable"
    assert door_verdict(None)["verdict"] == "unreadable"
    own = door_verdict({"verdict": "seen", "actors": [_actor(["h0"], "held", "", role="glorfindel")]})
    assert own["verdict"] == "open" and any("credential may be in other hands" in w for w in own["why"])


def test_an_exercise_is_proven_by_three_facts_each_with_its_author():
    window = {"run_id": "r"}
    read = {"verdict": "seen", "actors": [_actor([ORODRUIN], "held", "injector")]}
    ok = dict(window=window, read=read, injectors_known=True, zone_at_isolation="bench", zone_now="bench")
    assert exercise_proof(**ok)["proven"] is True
    assert not exercise_proof(**{**ok, "window": None})["proven"]                         # no window
    assert not exercise_proof(**{**ok, "injectors_known": False})["proven"]               # no identity known
    label = {"verdict": "none", "actors": []}
    assert "label without proof" in exercise_proof(**{**ok, "read": label})["why"]        # the label alone
    third = {"verdict": "seen", "actors": [*read["actors"], _actor(["x"], "absent", "")]}
    assert not exercise_proof(**{**ok, "read": third})["proven"]                          # a third party
    assert not exercise_proof(**{**ok, "read": {"verdict": "unreadable", "actors": []}})["proven"]
    assert not exercise_proof(**{**ok, "zone_now": "production"})["proven"]               # production
    assert not exercise_proof(**{**ok, "zone_at_isolation": ""})["proven"]                # a zone unread


# ── The adapter's excuses (§4.2) ─────────────────────────────────────────────────────────────────

def _excuse(gestures, ids, **kw):
    from glorfindel.providers.azure.door_excuse import excuse_gestures
    read = {"actors": [{"ids": ids, "gestures": [dict(g) for g in gestures]}]}
    base = dict(iso={"isolated_at": "2026-12-01T10:00:00+00:00", "drains_at": ["2026-12-01T10:00:05+00:00"]},
                job_start=datetime(2026, 12, 1, 11, tzinfo=timezone.utc).timestamp(),
                job_end=datetime(2026, 12, 1, 11, 30, tzinfo=timezone.utc).timestamp(),
                own={"h0"}, recorded=frozenset({"/subscriptions/s/resourcegroups/rg/providers/microsoft.network/"
                                                "networkinterfaces/nic"}))
    return [g["excused"] for g in excuse_gestures(read, **{**base, **kw})["actors"][0]["gestures"]]


def _g(op, at="2026-12-01T10:30:00+00:00", resource="/subscriptions/s/resourceGroups/rg/providers/x/vm", **kw):
    return {"operation": op, "at": at, "resource": resource, **kw}


RC = "Microsoft.Compute/virtualMachines/runCommand/action"
NIC_W = "Microsoft.Network/networkInterfaces/write"
VM_W = "Microsoft.Compute/virtualMachines/write"
EXT_W = "Microsoft.Compute/virtualMachines/extensions/write"
NIC = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/networkInterfaces/nic"


def test_glorfindel_is_excused_for_its_operations_on_its_targets_only():
    assert _excuse([_g(NIC_W, resource=NIC)], ["h0"]) == ["glorfindel"]
    assert _excuse([_g(NIC_W, resource=NIC + "2")], ["h0"]) == [""]                  # not its target
    assert _excuse([_g(VM_W)], ["h0"]) == [""]                                        # not its operation
    assert _excuse([_g(RC, at="2026-12-01T10:00:30+00:00")], ["h0"]) == ["glorfindel"]  # its drain
    assert _excuse([_g(RC, at="2026-12-01T12:00:00+00:00")], ["h0"]) == [""]          # outside a drain


def test_glorfindel_is_known_by_its_own_token_without_a_configured_id(monkeypatch):
    """On Imladris the watch runs under its managed identity, no AZURE_CLIENT_ID (SEC11): its own writes
    are known by its token's claims, as AL1 knows them — never a third party's for want of a name."""
    import base64
    from types import SimpleNamespace
    from glorfindel.actions import AzureConnector
    monkeypatch.delenv("GLORFINDEL_OWN_CALLERS", raising=False)
    monkeypatch.delenv("AZURE_CLIENT_ID", raising=False)
    payload = base64.urlsafe_b64encode(json.dumps({"appid": "mi-app", "oid": "mi-oid", "idtyp": "app"})
                                       .encode()).decode().rstrip("=")

    class Cred:
        def get_token(self, scope):
            return SimpleNamespace(token=f"h.{payload}.s")
    c = AzureConnector(dry_run=False)
    c._credential = Cred()
    read = {"actors": [{"ids": ["mi-oid"], "gestures": [_g(NIC_W, resource=NIC)]}]}
    out = c.door_excused(read, iso={"isolated_at": "2026-12-01T10:00:00+00:00"}, job_start=None, job_end=None,
                         recorded=frozenset({NIC.lower()}))
    assert out["actors"][0]["gestures"][0]["excused"] == "glorfindel" and out["actors"][0]["role"] == "glorfindel"


def test_a_restorer_and_azure_backup_are_excused_in_their_moments_only(monkeypatch):
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", "console")
    assert _excuse([_g(RC, at="2026-12-01T10:40:00+00:00")], ["console"]) == ["restore"]   # the neutralization
    assert _excuse([_g(RC, at="2026-12-01T11:40:00+00:00")], ["console"]) == [""]          # after the job
    assert _excuse([_g(VM_W, at="2026-12-01T11:10:00+00:00")], ["console"]) == ["restore"]
    backup = "262044b1-e2ce-469f-a196-69ab7ada62d3"
    assert _excuse([_g(VM_W, at="2026-12-01T11:10:00+00:00")], [backup]) == ["backup"]
    assert _excuse([_g(VM_W, at="2026-12-01T12:10:00+00:00")], [backup]) == [""]
    assert _excuse([_g(RC, at="2026-12-01T11:10:00+00:00")], [backup]) == [""]


def test_orodruin_is_excused_inside_a_window_only(monkeypatch):
    monkeypatch.setenv("GLORFINDEL_INJECTOR_PRINCIPALS", ORODRUIN)
    w = [(datetime(2026, 12, 1, 10, 20, tzinfo=timezone.utc).timestamp(),
          datetime(2026, 12, 1, 10, 40, tzinfo=timezone.utc).timestamp())]
    assert _excuse([_g(RC)], [ORODRUIN], windows=w) == ["injector"]
    assert _excuse([_g(RC, at="2026-12-01T10:50:00+00:00")], [ORODRUIN], windows=w) == [""]
    assert _excuse([_g(RC)], [ORODRUIN]) == [""]


def test_an_expected_caller_only_for_its_operations_never_for_code_or_an_access():
    exp = {VM_W.lower(): {"pipe"}, EXT_W.lower(): {"pipe"}, RC.lower(): {"pipe"}}
    assert _excuse([_g(VM_W)], ["pipe"], expected=exp) == ["expected"]
    assert _excuse([_g(NIC_W, resource=NIC)], ["pipe"], expected=exp) == [""]            # not declared
    assert _excuse([_g(RC)], ["pipe"], expected=exp) == [""]                             # never, Q6
    assert _excuse([_g(EXT_W, extension_type="AzureMonitorLinuxAgent")], ["pipe"], expected=exp) == ["expected"]
    for kind in ("VMAccessForLinux", "AADSSHLoginForLinux", "AADLoginForWindows", "RunCommandLinux", ""):
        assert _excuse([_g(EXT_W, extension_type=kind)], ["pipe"], expected=exp) == [""], kind


def test_the_config_never_declares_an_expected_caller_for_a_run_command(tmp_path):
    from glorfindel.config import ConfigError, load_glorfindel_config
    good = tmp_path / "ok.yaml"
    good.write_text("assets:\n  lift_human: [vm-db-*]\nlift:\n  log_settle_s: 600\n  expected_callers:\n"
                    "    - operation: Microsoft.Compute/virtualMachines/write\n      callers: [Pipe]\n")
    cfg = load_glorfindel_config(good, required=True)
    assert cfg.autonomy.lift_human == ["vm-db-*"] and cfg.lift.log_settle_s == 600
    assert cfg.lift.expected_callers == {"microsoft.compute/virtualmachines/write": ["pipe"]}
    bad = tmp_path / "bad.yaml"
    bad.write_text("lift:\n  expected_callers:\n    - operation: Microsoft.Compute/virtualMachines/runCommand/action\n"
                   "      callers: [x]\n")
    with pytest.raises(ConfigError, match="jamais un appelant attendu"):
        load_glorfindel_config(bad, required=True)
    former = tmp_path / "former.yaml"
    former.write_text("autonomy:\n  lift_human: [web]\n")
    assert load_glorfindel_config(former, required=True).autonomy.lift_human == ["web"]


# ── The 400 of a tenant without PIM (Jonathan, 02/12) ────────────────────────────────────────────

@pytest.mark.parametrize("status,code,verdict", [
    (400, "AadPremiumLicenseRequired", "absent"),
    (400, "BadRequest", "unreadable"), (403, "AuthorizationFailed", "unreadable"),
    (500, "AadPremiumLicenseRequired", "unreadable"), (400, "aadpremiumlicenserequired", "unreadable")])
def test_the_400_of_a_tenant_without_pim_is_none_on_that_exact_code(status, code, verdict):
    f, c, vm = rw._world()
    f.rest_refused["roleEligibilityScheduleInstances"] = (status, code)
    got = c.observed_rights([THIRD], vm, scopes=[vm])
    assert got["verdict"] == verdict, got
    if verdict == "absent":
        assert any("no PIM license" in n for n in got["notes"])


def test_the_400_of_pim_on_a_page_after_the_first_is_unreadable():
    from glorfindel.providers.azure.door import ArmError
    from glorfindel.providers.azure.door_rights import no_pim_license
    assert no_pim_license(ArmError(400, "AadPremiumLicenseRequired", page=1))
    assert not no_pim_license(ArmError(400, "AadPremiumLicenseRequired", page=2))


def test_a_conflict_of_a_disk_access_counts_as_a_gesture():
    """Jonathan, 02/12: `beginGetAccess` refused under the code Conflict is a gesture; only the code
    OperationNotAllowed is a refusal of the platform."""
    f, c, vm = rw._world()
    f.clock = lambda: rw._t(-30)
    rw._isolated(f, c, vm)
    disk = (_load_isolation_state(vm).get("disks_at_isolation") or {}).get("ids") or []
    target = disk[0]
    f.log(target, "Microsoft.Compute/disks/beginGetAccess/action", statuses=("Started", "Failed"), caller=THIRD,
          at=rw._t(-20), failed={"http": "Conflict", "message": '{"error":{"code":"Conflict","message":"x"}}'})
    f.clock = lambda: datetime.now(timezone.utc)
    seen = c.observed_actors(vm, rw._t(-60).isoformat(), until=rw._t(1).isoformat(), disks=disk)
    assert any(THIRD in a["ids"] for a in seen["actors"]), seen


# ── The watch (REC1 + LEV3) on the in-memory Azure ───────────────────────────────────────────────

def _restored(f, c, vm, *, minutes=60):
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    return rw._pass(c, minutes)


def test_a_real_incident_lifts_into_probation_and_the_verdict_is_noted_beside_the_signal():
    f, c, vm = rw._world()
    signals, report = _restored(f, c, vm)
    assert [r["outcome"] for r in report] == ["emitted"], report
    v = recovery_watch.noted_verdict(signals[0]["signal_id"])
    assert v["kind"] == PROBATION and v["case"] == 8
    assert "verdict" not in json.dumps(signals[0]) and "probation" not in json.dumps(signals[0])


def test_no_verdict_before_fifteen_minutes_after_the_job():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)                         # the job ends at +40
    signals, report = rw._pass(c, 54)
    assert signals == [] and report[0]["outcome"] == "wait"
    assert len(rw._pass(c, 56)[0]) == 1


def test_a_proven_exercise_lifts_alone_without_probation(monkeypatch):
    f, c, vm = rw._world()
    rw._an_exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
                    datetime.now(timezone.utc) + timedelta(minutes=10))
    rw._run(f, c, vm, "attack", ORODRUIN)
    signals, _ = _restored(f, c, vm)
    assert recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == EXERCISE


def test_a_label_without_orodruins_gesture_is_a_real_incident(monkeypatch):
    f, c, vm = rw._world()
    rw._an_exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
                    datetime.now(timezone.utc) + timedelta(minutes=10))
    signals, _ = _restored(f, c, vm)                          # the window, no gesture of Orodruin's
    v = recovery_watch.noted_verdict(signals[0]["signal_id"])
    assert v["kind"] == PROBATION and "label without proof" in v["reason"]


@pytest.mark.parametrize("at_isolation,now", [("production", "production"), ("production", "bench"),
                                              ("bench", "production")])
def test_a_vm_in_production_follows_the_real_incidents_rule(monkeypatch, at_isolation, now):
    from eregion_core import exercise
    f, c, vm = rw._world()
    rw._an_exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
                    datetime.now(timezone.utc) + timedelta(minutes=10), zone=at_isolation)
    rw._run(f, c, vm, "attack", ORODRUIN)
    rw._isolated(f, c, vm)
    monkeypatch.setattr(exercise, "zone_of", lambda rid: now)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    signals, _ = rw._pass(c)
    assert recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == PROBATION


def test_orodruin_outside_its_window_is_a_third_party(monkeypatch):
    f, c, vm = rw._world()
    rw._an_exercise(monkeypatch, f, vm, datetime.now(timezone.utc) + timedelta(minutes=50),
                    datetime.now(timezone.utc) + timedelta(minutes=55))
    f.assign("/subscriptions/s", ORODRUIN, "Owner")
    rw._run(f, c, vm, "attack", ORODRUIN)                     # before its window
    signals, report = _restored(f, c, vm)
    assert signals == [] and any(e["escalation_type"] == "lift_door_open" for e in rw._mine())


def test_a_third_party_keeping_its_rights_holds_until_they_are_gone_and_lift_settle_s(monkeypatch):
    f, c, vm = rw._world()
    f.clock = lambda: rw._t(-10)
    f.log(vm + "/extensions/VMAccessForLinux", "Microsoft.Compute/virtualMachines/extensions/write",
          caller=THIRD, at=rw._t(-10))
    owner = f.assign("/subscriptions/s", THIRD, "Owner")
    f.clock = lambda: datetime.now(timezone.utc)
    signals, report = _restored(f, c, vm)
    assert signals == [] and report[0]["outcome"] == "card"
    [card] = [e for e in rw._mine() if e["escalation_type"] == "lift_door_open"]
    assert card["action"] == "review_door" and THIRD in card["reason"]
    assert any("az role assignment delete --ids" in s for s in card["suggested_steps"])
    assert rw._pass(c, 61) == ([], [])                        # still open: the card said once
    f.assignments = [a for a in f.assignments if a["id"] != owner]
    signals, report = rw._pass(c, 62)
    assert signals == [] and report[0]["outcome"] == "wait"   # read closed: lift.settle_s (§4.6)
    assert rw._pass(c, 66)[0] == []
    signals, report = rw._pass(c, 73)
    assert len(signals) == 1 and recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == PROBATION


def test_rights_that_cant_be_read_whole_hold_too():
    f, c, vm = rw._world()
    f.log(vm + "/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-10))
    f.assign("/subscriptions/s", "group-1", "Owner", principal_type="Group")
    signals, report = _restored(f, c, vm)
    assert signals == [] and "not proven closed" in report[0]["detail"]


def test_a_lift_hold_holds_and_only_a_humans_gesture_clears_it():
    f, c, vm = rw._world()
    lift_holds.set_hold(vm, by="console")
    signals, report = _restored(f, c, vm)
    assert signals == [] and any(e["escalation_type"] == "lift_human" for e in rw._mine())
    before = lift_holds.HOLDS_FILE.read_text()
    rw._pass(c, 70)
    assert lift_holds.HOLDS_FILE.read_text() == before         # the watch never clears a hold
    lift_holds.clear_hold(vm)
    assert len(rw._pass(c, 80)[0]) == 1


def test_lift_human_holds(tmp_path, monkeypatch):
    from glorfindel import lift_facts
    from glorfindel.config_lift import LiftConfig
    monkeypatch.setattr(lift_facts, "config", lambda: (LiftConfig(), ["WEB"], ""))
    f, c, vm = rw._world()
    signals, report = _restored(f, c, vm)
    assert signals == [] and any(e["escalation_type"] == "lift_human" for e in rw._mine())


def test_an_unreadable_config_makes_every_lift_human(monkeypatch):
    from glorfindel import config as cfg
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)

    def refuse(*a, **k):
        raise cfg.ConfigError("x")
    monkeypatch.setattr(cfg, "load_glorfindel_config", refuse)
    monkeypatch.setattr(cfg, "resolve_backup_vault", lambda explicit=None: (rw.VAULT, "", ""))
    signals, _ = rw._pass(c)
    assert signals == [] and any(e["escalation_type"] == "lift_human" for e in rw._mine())


def test_a_detection_dated_before_the_end_of_the_job_holds_nothing():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)                          # the job ends at +40
    lift_signals.note({"event": "detection", "resource_id": vm, "timestamp": rw._t(70).isoformat(),
                       "raw_signal": {"first_result_row": {"TimeGenerated": rw._t(35).isoformat()}},
                       "context": {"rule_name": "late-row"}})        # arrived late, dated before the end
    assert len(rw._pass(c)[0]) == 1


def test_a_detection_after_the_restore_holds_the_lift_for_a_human():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    lift_signals.note({"event": "detection", "resource_id": vm, "timestamp": rw._t(70).isoformat(),
                       "raw_signal": {"first_result_row": {"TimeGenerated": rw._t(45).isoformat()}},
                       "context": {"rule_name": "boot-replay"}})
    signals, report = rw._pass(c, 70)
    assert signals == [] and any(e["escalation_type"] == "lift_signal_after_restore" for e in rw._mine())
    assert rw._pass(c, 300)[0] == []                            # never falls alone


# ── The precondition reads the verdict back; the model's message is the same to the byte ─────────

def _recovery(sid="w-1"):
    from glorfindel.signal_origin import vouch
    return vouch({"signal_id": sid, "event": "recovery_complete", "resource_id": "/s/x/vm",
                  "raw_signal": {"run_command_neutralized": True, "recovery_point_time": "2026-12-01 10:00:00"}})


@pytest.mark.parametrize("noted,held", [(None, True), ({"kind": "hold", "case": 5, "reason": "door"}, True),
                                        ({"kind": "probation", "case": 8}, False),
                                        ({"kind": "exercise", "case": 4}, False)])
def test_the_precondition_releases_only_on_a_noted_verdict_that_lifts(noted, held):
    from glorfindel.agent import _apply_release_precondition
    sig = _recovery()
    if noted:
        recovery_watch._note("/s/x/vm", "j", time.time(), {"/s/x/vm"}, signal_id=sig["signal_id"], verdict=noted)
    d = {"escalate": False, "action": "release_isolation"}
    _apply_release_precondition(d, sig)
    assert d["escalate"] is held
    if noted and held:
        assert "cas 5" in d["escalation_reason"]


def test_the_models_message_is_the_same_to_the_byte_with_or_without_the_verdict_and_the_probation():
    from glorfindel.agent import _build_user_message
    sig = _recovery("w-2")
    before = _build_user_message(sig, []).encode()
    recovery_watch._note("/s/x/vm", "j", time.time(), {"/s/x/vm"}, signal_id="w-2",
                         verdict={"kind": "probation", "case": 8, "reason": "r"})
    probation.start("/s/x/vm", verdict={"kind": "probation"}, incident={})
    lift_holds.set_hold("/s/x/vm", by="t")
    assert _build_user_message(sig, []).encode() == before


def test_an_executed_release_on_a_probation_verdict_writes_the_probation_state():
    from glorfindel.release_precondition import after_release
    sig = _recovery("w-3")
    recovery_watch._note("/s/x/vm", "j", time.time(), {"/s/x/vm"}, signal_id="w-3",
                         verdict={"kind": "probation", "case": 8, "reason": "r", "disks": ["/d/1"],
                                  "incident": {"job": "j"}})

    class Inc:
        def forget_facts(self, rid):
            return 0
    after_release(sig, "release_isolation", {"status": "released"}, "/s/x/vm", Inc(), say=print)
    st = probation.load("/s/x/vm")
    assert st["verdict"]["kind"] == "probation" and st["original_disks"] == ["/d/1"]
    assert st["incident"] == {"job": "j"} and "PROBATION · until" in probation.said(st)


# ── A human's lift reads the restore itself ──────────────────────────────────────────────────────

class _Conn:
    def __init__(self, obs=None, error=None):
        self.obs, self.error = obs, error

    def observed_restore(self, rid, since, vault="", vault_rg=""):
        if self.error:
            raise RuntimeError(self.error)
        return self.obs

    def observed_actors(self, *a, **k):
        return {"verdict": "none", "actors": []}


def _iso_state(vm):
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state(vm.rsplit("/", 1)[-1], {"resource_id": vm, "isolated_at": "2026-12-01T10:00:00+00:00",
                                                 "disks_at_isolation": {"ids": ["/d/1"]}})


def test_a_humans_lift_reads_the_restore_itself():
    from glorfindel.human_lift import after, plan
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-h"
    _iso_state(vm)
    none = plan(_Conn({"job": None}), vm)
    assert none["restore"] == "none" and not none["probation"]
    broken = plan(_Conn(error="HTTP 500"), vm)
    assert broken["restore"] == "unreadable" and broken["probation"] and broken["warn"]
    job = {"job": {"name": "j1", "status": "Completed", "start": "2026-12-01T11:00:00+00:00",
                   "end": "2026-12-01T11:30:00+00:00"}, "point": {"time": "2026-11-30T10:00:00+00:00"}}
    read = plan(_Conn(job), vm, now=datetime(2026, 12, 1, 12, tzinfo=timezone.utc).timestamp())
    assert read["restore"] == "read" and read["probation"]
    assert "PROBATION" in after(vm, read, {"status": "released"}, by="cli")
    assert probation.load(vm)["by"] == "cli"
    assert after(vm, none, {"status": "released"}, by="cli") == ""


def test_a_reset_lifts_through_the_same_rule():
    """`glorfindel reset` and the queue's reset lift the quarantine too: a restore read, into probation."""
    from glorfindel.gestures import reset_apply
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-r"
    _iso_state(vm)

    class Conn(_Conn):
        def release_isolation(self, rid):
            return {"status": "released"}
    job = {"job": {"name": "j2", "status": "Completed", "start": "2026-12-01T11:00:00+00:00",
                   "end": "2026-12-01T11:30:00+00:00"}, "point": {"time": "2026-11-30T10:00:00+00:00"}}
    said = []
    assert reset_apply(Conn(job), vm, [{"resource_id": vm}], [], say=said.append) == []
    assert probation.load(vm)["by"] == "reset" and any("PROBATION" in s for s in said)


def test_restore_wait_never_responds(monkeypatch):
    """Q5: the code of `restore --wait` no longer builds a recovery_complete nor calls the agent."""
    import inspect
    from glorfindel import cli
    src = inspect.getsource(cli.restore.callback)
    assert "agent.respond" not in src and "_build_recovery_signal" not in src


def test_lift_hold_clear_is_a_humans_gesture_traced(monkeypatch):
    from click.testing import CliRunner
    from glorfindel import cli
    recorded = []
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: recorded.append(a))
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-h"
    r = CliRunner().invoke(cli.cli, ["lift-hold", "set", vm, "--yes"])
    assert r.exit_code == 0 and lift_holds.held(vm)["by"] == "cli"
    r = CliRunner().invoke(cli.cli, ["lift-hold", "clear", vm], input="not-it\n")
    assert lift_holds.held(vm) is not None                       # the name not typed: nothing cleared
    r = CliRunner().invoke(cli.cli, ["lift-hold", "clear", vm], input="vm-h\n")
    assert r.exit_code == 0 and lift_holds.held(vm) is None
    assert [a[0] for a in recorded] == ["hold_lift", "clear_lift_hold"]


def test_an_unreadable_holds_file_is_a_hold():
    lift_holds.HOLDS_FILE.parent.mkdir(parents=True, exist_ok=True)
    lift_holds.HOLDS_FILE.write_text("{not json")
    assert lift_holds.held("/any/vm")["why"] == lift_holds.UNREADABLE
    with pytest.raises(ValueError):
        lift_holds.set_hold("/any/vm", by="x")                  # never written over


def test_the_bot_never_asks_a_hold_nor_its_clearing():
    from eregion_core import action_queue as aq
    assert {"hold_lift", "clear_lift_hold"} <= aq.SERVICE_VERBS["console"]
    assert not {"hold_lift", "clear_lift_hold"} & aq.SERVICE_VERBS["bot"]


def test_the_zone_is_noted_at_the_isolation_the_most_prudent_kept():
    from glorfindel.providers.azure.noted import zone_at_isolation

    class Vm:
        def __init__(self, zone):
            self.tags = {"eregion-zone": zone} if zone else {}
    assert zone_at_isolation(Vm("bench"), None) == "bench"
    assert zone_at_isolation(Vm("bench"), {"zone_at_isolation": "production"}) == "production"
    assert zone_at_isolation(Vm(""), None) == ""
    assert zone_at_isolation(Vm("Bench"), None) == ""
    f, c, vm = rw._world()
    f.vms[key(vm)]["tags"] = {"eregion-zone": "twin"}
    rw._isolated(f, c, vm)
    assert _load_isolation_state(vm)["zone_at_isolation"] == "twin"
