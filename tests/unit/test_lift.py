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

ORODRUIN = "0f0f0f0f-0000-4000-8000-0000000000aa"     # an object id: its rights are read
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


def _no_ports(connector=None):
    """A connector whose VM exposes no administration port (LEV4: the probation's ports rule not needed)."""
    from unittest.mock import MagicMock
    connector = connector or MagicMock()
    connector.dry_run = False
    connector.place_probation_rule.return_value = {"status": "not_needed", "placements": [], "why": "",
                                                   "ports": []}
    connector.plan_probation_rule.return_value = {"needed": False, "placed": True, "why": "", "ports": [],
                                                  "placements": []}
    return connector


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


def _exercise(monkeypatch, f, vm, start, end, zone="bench"):
    return rw._an_exercise(monkeypatch, f, vm, start, end, zone=zone, injector=ORODRUIN)


AT = "2026-12-01T10:30:00+00:00"
SPAN = (datetime(2026, 12, 1, 10, tzinfo=timezone.utc).timestamp(), datetime(2026, 12, 1, 11, tzinfo=timezone.utc).timestamp())


def _actor(ids, rights, *excuses, role=""):
    return {"ids": ids, "role": role, "rights": {"verdict": rights, "held": [{"role": "Owner", "scope": "sub",
                                                                               "assignment": "/a/1"}]
                                                  if rights == "held" else []},
            "gestures": [{"operation": "Microsoft.Compute/virtualMachines/extensions/write", "excused": e, "at": AT}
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
    ok = dict(window=window, read=read, injectors_known=True, zone_at_isolation="bench", zone_now="bench",
              span=SPAN)
    assert exercise_proof(**ok)["proven"] is True
    # Relecture 1: Orodruin's gesture must be inside THE window of the incident — one in another run's
    # window (another span), or no span at all, proves nothing.
    assert not exercise_proof(**{**ok, "span": (SPAN[1] + 60, SPAN[1] + 600)})["proven"]
    assert not exercise_proof(**{**ok, "span": None})["proven"]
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
    neutral = _g(RC, at="2026-12-01T10:40:00+00:00", status="Succeeded", operation_id="op-2")
    assert _excuse([neutral], ["console"]) == ["restore"]                    # the neutralization, no correlationId
    assert _excuse([_g(RC, at="2026-12-01T11:40:00+00:00")], ["console"]) == [""]          # after the job
    # Relecture 1: only the LAST succeeded command before the job is the neutralization — an earlier one of
    # the same principal is a gesture, read like any other.
    earlier = _g(RC, at="2026-12-01T10:20:00+00:00", status="Succeeded", operation_id="op-1")
    assert _excuse([earlier, neutral], ["console"]) == ["", "restore"]
    assert _excuse([_g(RC, at="2026-12-01T10:40:00+00:00", status="Failed", operation_id="op-3")],
                   ["console"]) == [""]                                                    # never succeeded
    assert _excuse([_g(VM_W, at="2026-12-01T11:10:00+00:00")], ["console"]) == ["restore"]
    backup = "262044b1-e2ce-469f-a196-69ab7ada62d3"
    assert _excuse([_g(VM_W, at="2026-12-01T11:10:00+00:00")], [backup]) == ["backup"]
    assert _excuse([_g(VM_W, at="2026-12-01T12:10:00+00:00")], [backup]) == [""]
    assert _excuse([_g(RC, at="2026-12-01T11:10:00+00:00")], [backup]) == [""]


def _measured(op_a="op-a", op_b="op-b", at="2026-12-01T10:40:", status="Succeeded"):
    """The measured form of a neutralization (Q19, 08/12): Started and Accepted under A, the end under B whose
    correlationId is A."""
    return [_g(RC, at=at + "00+00:00", status="Started", operation_id=op_a, correlation_id=op_a),
            _g(RC, at=at + "01+00:00", status="Accepted", operation_id=op_a, correlation_id=op_a),
            _g(RC, at=at + "40+00:00", status=status, operation_id=op_b, correlation_id=op_a)]


def test_the_measured_neutralization_is_excused_whole_by_its_correlation_id(monkeypatch):
    """LEV3c (#1884): its Started and its Accepted, under the operationId its Succeeded names as its
    correlationId, are excused with it — before LEV3c they were a third party's, the door said open."""
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", "console")
    assert _excuse(_measured(), ["console"]) == ["restore"] * 3
    # Another command of the same principal, under another correlationId: a gesture like any other.
    other = _g(RC, at="2026-12-01T10:30:00+00:00", status="Started", operation_id="op-c", correlation_id="op-c")
    assert _excuse([other, *_measured()], ["console"]) == ["", "restore", "restore", "restore"]
    # Another operation that names the same correlationId (a client may set it): never excused.
    shared = _g(RC, at="2026-12-01T10:41:00+00:00", status="Started", operation_id="op-d", correlation_id="op-a")
    assert _excuse([*_measured(), shared], ["console"]) == ["restore", "restore", "restore", ""]
    # Refused: Started and Failed under one operationId — never a neutralization, nothing excused.
    refused = _measured(op_b="op-a", status="Failed")
    assert _excuse(refused, ["console"]) == ["", "", ""]


def test_another_principal_is_never_excused_for_the_neutralization(monkeypatch):
    """LEV3c: the operation of the neutralization is excused for the principal that made its Succeeded alone —
    another, even a declared restorer, under the same operationId, is not."""
    from glorfindel.providers.azure.door_excuse import excuse_gestures
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", "console,another-restorer")
    started, accepted, done = _measured()
    read = {"actors": [{"ids": ["console"], "gestures": [dict(accepted), dict(done)]},
                       {"ids": ["another-restorer"], "gestures": [dict(started)]},
                       {"ids": ["stranger"], "gestures": [dict(started)]}]}
    out = excuse_gestures(read, iso={"isolated_at": "2026-12-01T10:00:00+00:00"},
                          job_start=datetime(2026, 12, 1, 11, tzinfo=timezone.utc).timestamp(),
                          job_end=datetime(2026, 12, 1, 11, 30, tzinfo=timezone.utc).timestamp(),
                          own={"h0"}, recorded=frozenset(), blocks=[])
    assert [[g["excused"] for g in a["gestures"]] for a in out["actors"]] == [["restore", "restore"], [""], [""]]


def test_the_neutralization_excuses_its_started_and_accepted_in_their_window_never_a_failed(monkeypatch):
    """LEV3c, relecture 1 (3): under A, its Started and its Accepted alone, between the isolation and its
    Succeeded; under B, its Succeeded alone. A Failed under A, a Started under A after the Succeeded or before
    the isolation, a Started under B: gestures like any other (were the operationId a client's to choose)."""
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", "console")
    assert _excuse(_measured(), ["console"]) == ["restore"] * 3          # the measured form, whole
    a = dict(operation_id="op-a", correlation_id="op-a")
    failed = _g(RC, at="2026-12-01T10:39:00+00:00", status="Failed", **a)
    late = _g(RC, at="2026-12-01T10:50:00+00:00", status="Started", **a)
    early = _g(RC, at="2026-12-01T09:50:00+00:00", status="Accepted", **a)
    under_b = _g(RC, at="2026-12-01T10:40:30+00:00", status="Started", operation_id="op-b", correlation_id="op-a")
    for gesture in (failed, late, early, under_b):
        assert _excuse([*_measured(), gesture], ["console"]) == ["restore"] * 3 + [""], gesture


def test_the_neutralization_reads_its_ids_whatever_their_case(monkeypatch):
    """LEV3c, relecture 1 (4): the operationId and the correlationId folded as the restore watch folds them
    (recovery._fold) — the two readings of one operation never differ by a case."""
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", "console")
    started, accepted, done = _measured(op_a="OP-A")
    done = {**done, "operation_id": "Op-B", "correlation_id": "op-a", "status": "succeeded"}
    assert _excuse([started, accepted, done], ["console"]) == ["restore"] * 3


def test_the_door_does_not_say_open_for_the_measured_neutralization(monkeypatch):
    """LEV3c, its criterion: the door, read on the measured form, holds no third party's gesture."""
    from glorfindel.providers.azure.door_excuse import excuse_gestures
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", "console")
    read = {"actors": [{"ids": ["console"], "gestures": _measured()}]}
    out = excuse_gestures(read, iso={"isolated_at": "2026-12-01T10:00:00+00:00"},
                          job_start=datetime(2026, 12, 1, 11, tzinfo=timezone.utc).timestamp(),
                          job_end=datetime(2026, 12, 1, 11, 30, tzinfo=timezone.utc).timestamp(),
                          own={"h0"}, recorded=frozenset(), blocks=[])
    assert not [g for a in out["actors"] for g in a["gestures"] if not g["excused"]]
    assert out["actors"][0]["role"] == "restore"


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
    with pytest.raises(ConfigError, match="never an expected caller"):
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


def test_the_door_reads_the_correlation_id_and_drops_a_refused_command():
    """LEV3c (Q19, 08/12): the read asks for `correlationId`, each gesture carries it — the measured
    neutralization's three events under one; a Run Command the platform refused (Started and Failed under one
    operationId, Conflict, OperationNotAllowed) is no gesture."""
    from glorfindel.providers.azure.door import ACTIVITY_SELECT
    assert "correlationId" in ACTIVITY_SELECT.split(",")
    f, c, vm = rw._world()
    f.clock = lambda: rw._t(-30)
    rw._isolated(f, c, vm)
    f.caller = THIRD
    f.clock = lambda: rw._t(-20)
    done = f.log_run_command(vm, ("Started", "Accepted", "Succeeded"))
    f.clock = lambda: rw._t(-10)
    refused = f.log_run_command(vm, ("Started", "Failed"), failed={
        "http": "Conflict", "message": '{"error":{"code":"OperationNotAllowed","message":"x"}}'})
    f.clock = lambda: datetime.now(timezone.utc)
    seen = c.observed_actors(vm, rw._t(-60).isoformat(), until=rw._t(1).isoformat())
    runs = [g for a in seen["actors"] if THIRD in a["ids"] for g in a["gestures"] if "runCommand" in g["operation"]]
    assert sorted(g["status"] for g in runs) == ["Accepted", "Started", "Succeeded"], runs
    assert {g["correlation_id"] for g in runs} == {done}
    assert len({g["operation_id"] for g in runs}) == 2 and refused not in {g["operation_id"] for g in runs}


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
    _exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
                    datetime.now(timezone.utc) + timedelta(minutes=10))
    rw._run(f, c, vm, "attack", ORODRUIN)
    signals, _ = _restored(f, c, vm)
    assert recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == EXERCISE


def test_a_label_without_orodruins_gesture_is_a_real_incident(monkeypatch):
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
                    datetime.now(timezone.utc) + timedelta(minutes=10))
    signals, _ = _restored(f, c, vm)                          # the window, no gesture of Orodruin's
    v = recovery_watch.noted_verdict(signals[0]["signal_id"])
    assert v["kind"] == PROBATION and "label without proof" in v["reason"]


@pytest.mark.parametrize("at_isolation,now", [("production", "production"), ("production", "bench"),
                                              ("bench", "production")])
def test_a_vm_in_production_follows_the_real_incidents_rule(monkeypatch, at_isolation, now):
    """Never an exercise in production; and there Orodruin's identity is a third party like any other
    (relecture 1): without its rights, the door closed, a lift into probation."""
    from eregion_core import exercise
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
              datetime.now(timezone.utc) + timedelta(minutes=10), zone=at_isolation)
    rw._run(f, c, vm, "attack", ORODRUIN)
    rw._isolated(f, c, vm)
    monkeypatch.setattr(exercise, "zone_of", lambda rid: now)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    signals, _ = rw._pass(c)
    assert recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == PROBATION


@pytest.mark.parametrize("at_isolation,now", [("production", "production"), ("bench", "production"),
                                              ("production", "bench")])
def test_orodruin_keeping_its_rights_in_production_holds_the_lift(monkeypatch, at_isolation, now):
    """Opus 1, Codex 5 (relecture 1): in production, inside a window that covers the incident, Orodruin's
    identity acted and keeps Owner — a third party whose door is open: the quarantine stays, a card."""
    from eregion_core import exercise
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
              datetime.now(timezone.utc) + timedelta(minutes=10), zone=at_isolation)
    f.assign("/subscriptions/s", ORODRUIN, "Owner")
    rw._run(f, c, vm, "attack", ORODRUIN)
    rw._isolated(f, c, vm)
    monkeypatch.setattr(exercise, "zone_of", lambda rid: now)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    signals, _ = rw._pass(c)
    assert signals == [] and any(e["escalation_type"] == "lift_door_open" for e in rw._mine())


def test_orodruin_in_another_runs_window_is_a_third_party(monkeypatch):
    """Codex 5: two runs on one VM — the window of the incident, and another; Orodruin's gesture only in
    the other one: no proof of the incident's exercise, and its gesture a third party's."""
    from glorfindel import lift_facts
    f, c, vm = rw._world()
    now = datetime.now(timezone.utc)
    w_incident = {"run_id": "run-a", "start": (now - timedelta(minutes=5)).isoformat(),
                  "expires": (now + timedelta(minutes=10)).isoformat(), "end": (now + timedelta(minutes=10)).isoformat(),
                  "targets": [vm.lower()]}
    w_other = {"run_id": "run-b", "start": (now - timedelta(minutes=90)).isoformat(),
               "expires": (now - timedelta(minutes=60)).isoformat(), "end": (now - timedelta(minutes=60)).isoformat(),
               "targets": [vm.lower()]}
    _exercise(monkeypatch, f, vm, now - timedelta(minutes=5), now + timedelta(minutes=10))
    monkeypatch.setattr(lift_facts, "_windows", lambda rid: [w_incident, w_other])
    f.assign("/subscriptions/s", ORODRUIN, "Owner")
    f.log(vm, "Microsoft.Compute/virtualMachines/runCommand/action", caller=ORODRUIN, at=now - timedelta(minutes=75))
    signals, _ = _restored(f, c, vm)
    assert signals == [] and any(e["escalation_type"] == "lift_door_open" for e in rw._mine())


def test_orodruin_outside_its_window_is_a_third_party(monkeypatch):
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, datetime.now(timezone.utc) + timedelta(minutes=50),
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

VM_P = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-p"
ISO_AT = "2026-12-01T10:00:00+00:00"
JOB_START = "2026-12-01T10:30:00+00:00"
JOB_END = "2026-12-01T11:30:00+00:00"


def _recovery(sid="w-1"):
    from glorfindel.signal_origin import vouch
    return vouch({"signal_id": sid, "event": "recovery_complete", "resource_id": VM_P,
                  "raw_signal": {"run_command_neutralized": True, "recovery_point_time": "2026-12-01 10:00:00"}})


def _bound(sig, kind="probation", case=8, **extra):
    """The VM isolated (its generation), and the watch's verdict noted, tied to the VM, the isolation, the job."""
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state("vm-p", {"resource_id": VM_P, "isolated_at": ISO_AT,
                                   "disks_at_isolation": {"ids": ["/d/1"]}})
    verdict = {"kind": kind, "case": case, "reason": "r", "resource_id": VM_P, "disks": ["/d/1"],
               "incident": {"isolated_at": ISO_AT, "job": "j", "job_start": JOB_START, "job_end": JOB_END}, **extra}
    recovery_watch._note(VM_P, "j", time.time(), {VM_P.lower()}, signal_id=sig["signal_id"], verdict=verdict)
    return verdict


@pytest.mark.parametrize("noted,held", [(None, True), ("hold", True), ("probation", False), ("exercise", False)])
def test_the_precondition_releases_only_on_a_noted_verdict_that_lifts(noted, held):
    from glorfindel.agent import _apply_release_precondition
    sig = _recovery()
    if noted:
        _bound(sig, kind=noted, case=5 if noted == "hold" else 8)
    d = {"escalate": False, "action": "release_isolation"}
    _apply_release_precondition(d, sig)
    assert d["escalate"] is held
    if noted == "hold":
        assert "case 5" in d["escalation_reason"]


@pytest.mark.parametrize("change", ["hold", "lift_human", "detection", "isolated_again", "released", "other_vm"])
def test_a_stale_verdict_holds_at_the_precondition_and_at_the_gesture(monkeypatch, change):
    """Opus 2, Codex 1 (relecture 1): between the verdict and the gesture, a hold set, the VM marked
    lift_human, a detection after the restore, the VM isolated again or released, a verdict of another VM:
    the release is held — at the decision and again at the gesture, nothing written on the network."""
    from glorfindel import lift_facts
    from glorfindel.agent import _apply_release_precondition
    from glorfindel.config_lift import LiftConfig
    from glorfindel.release_precondition import LiftHeld, before_release
    from glorfindel.response.state import _clear_isolation_state, _save_isolation_state
    sig = _recovery("w-s")
    _bound(sig, **({"resource_id": "/subscriptions/s/x/other"} if change == "other_vm" else {}))
    if change == "hold":
        lift_holds.set_hold(VM_P, by="console")
    elif change == "lift_human":
        monkeypatch.setattr(lift_facts, "config", lambda: (LiftConfig(), ["vm-p"], ""))
    elif change == "detection":
        lift_signals.note({"event": "detection", "resource_id": VM_P, "timestamp": "2026-12-01T11:45:00+00:00",
                           "context": {"rule_name": "boot"}})
    elif change == "isolated_again":
        _save_isolation_state("vm-p", {"resource_id": VM_P, "isolated_at": "2026-12-01T12:00:00+00:00"})
    elif change == "released":
        _clear_isolation_state(VM_P)
    d = {"escalate": False, "action": "release_isolation"}
    _apply_release_precondition(d, sig)
    assert d["escalate"] is True and d["held_by"] == "release_precondition"
    with pytest.raises(LiftHeld):
        before_release(sig, VM_P)
    assert probation.load(VM_P) is None                       # nothing prepared: the VM stays isolated


def test_the_gesture_holds_and_writes_nothing_on_the_network(monkeypatch):
    """execute_action: the guards read again at the gesture — a hold set after the decision, no call to
    release_isolation, a card."""
    from unittest.mock import MagicMock
    from glorfindel.agent import execute_action
    sig = _recovery("w-x")
    _bound(sig)
    lift_holds.set_hold(VM_P, by="console")
    connector = MagicMock()
    out = execute_action({"signal": sig, "action": "release_isolation"}, connector=connector, incidents=MagicMock())
    connector.release_isolation.assert_not_called()
    assert out["escalate"] is True and out["outcome"]["status"] == "release_held"


def test_the_probation_is_prepared_before_the_gesture_and_a_failure_keeps_the_quarantine(monkeypatch):
    """Codex 3 (relecture 1): the probation written before the first network gesture; it can't be written,
    the release never runs."""
    from unittest.mock import MagicMock
    from glorfindel import release_precondition
    from glorfindel.agent import execute_action
    monkeypatch.setattr(release_precondition, "door_again", lambda *a: "")   # the door: its own tests
    sig = _recovery("w-p")
    _bound(sig)
    order = []
    connector = _no_ports()
    connector.release_isolation.side_effect = lambda rid: order.append(probation.load(VM_P)) or {"status": "released"}
    out = execute_action({"signal": sig, "action": "release_isolation"}, connector=connector, incidents=MagicMock())
    assert order and order[0]["status"] == "pending"         # prepared before the gesture
    assert out["outcome"]["status"] == "released" and probation.load(VM_P)["status"] == "active"

    def refuse(*a, **k):
        raise OSError("read-only file system")
    monkeypatch.setattr(probation, "prepare", refuse)
    sig2 = _recovery("w-p2")
    _bound(sig2)
    connector2 = MagicMock()
    out = execute_action({"signal": sig2, "action": "release_isolation"}, connector=connector2, incidents=MagicMock())
    connector2.release_isolation.assert_not_called()
    assert out["outcome"]["status"] == "release_held" and "probation" in out["escalation_reason"]


def test_the_models_message_is_the_same_to_the_byte_with_or_without_the_verdict_and_the_probation():
    from glorfindel.agent import _build_user_message
    from glorfindel.response.state import _save_isolation_state
    sig = _recovery("w-2")
    _save_isolation_state("vm-p", {"resource_id": VM_P, "isolated_at": ISO_AT,
                                   "disks_at_isolation": {"ids": ["/d/1"]}})   # the VM isolated: its own state
    before = _build_user_message(sig, []).encode()
    _bound(sig)                                               # the same state, and the verdict noted
    probation.start(VM_P, verdict={"kind": "probation"}, incident={})
    lift_holds.set_hold(VM_P, by="t")
    assert _build_user_message(sig, []).encode() == before


def test_an_executed_release_on_a_probation_verdict_writes_the_probation_state(monkeypatch):
    from glorfindel import release_precondition
    from glorfindel.release_precondition import after_release, before_release
    monkeypatch.setattr(release_precondition, "door_again", lambda *a: "")   # the door: its own tests
    sig = _recovery("w-3")
    _bound(sig)

    class Inc:
        def forget_facts(self, rid):
            return 0
    before_release(sig, VM_P, connector=_no_ports())
    assert probation.load(VM_P)["status"] == "pending"
    after_release(sig, "release_isolation", {"status": "released"}, VM_P, Inc(), say=print)
    st = probation.load(VM_P)
    assert st["verdict"]["kind"] == "probation" and st["original_disks"] == ["/d/1"] and st["status"] == "active"
    assert st["incident"]["job"] == "j" and "PROBATION · until" in probation.said(st)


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


class _Vaults(_Conn):
    """A connector whose answer depends on the vault read."""

    def __init__(self, by_vault):
        super().__init__()
        self.by_vault, self.read = by_vault, []

    def observed_restore(self, rid, since, vault="", vault_rg=""):
        self.read.append(vault)
        return self.by_vault.get(vault, {"job": None})


JOB = {"job": {"name": "j1", "status": "Completed", "start": "2026-12-01T11:00:00+00:00",
               "end": "2026-12-01T11:30:00+00:00"}, "point": {"time": "2026-11-30T10:00:00+00:00"}}


@pytest.mark.parametrize("answer", [{}, {"job": {"status": "Completed"}}, {"job": None, "dry_run": True}, None])
def test_an_ambiguous_answer_of_the_vault_lifts_into_probation(answer):
    """Codex 4 (relecture 1): an answer without its `job`, a job without a name, a dry run's: never « no
    restore »."""
    from glorfindel.human_lift import plan
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-a"
    _iso_state(vm)
    got = plan(_Conn(answer), vm)
    assert got["probation"] and got["restore"] in ("unreadable", "read") and got["disks"] == ["/d/1"]


def test_an_isolation_moment_that_cant_be_read_lifts_into_probation():
    """Opus 9 (relecture 1): an `isolated_at` there but unreadable is no proof that no restore ran."""
    from glorfindel.human_lift import plan
    from glorfindel.response.state import _save_isolation_state
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-b"
    _save_isolation_state("vm-b", {"resource_id": vm, "isolated_at": "yesterday"})
    got = plan(_Conn({"job": None}), vm)
    assert got["restore"] == "unreadable" and got["probation"]


def test_a_restore_sent_to_another_vault_is_read_there():
    """Codex 4 (relecture 1): `glorfindel restore --vault other` notes its vault; a human's lift reads it
    too, and never concludes « no restore » on the config's vault alone."""
    from glorfindel.human_lift import note_vault, plan
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-c"
    _iso_state(vm)
    note_vault(vm, "rsv-other", "rg-other")
    conn = _Vaults({"rsv-other": JOB})
    got = plan(conn, vm, now=datetime(2026, 12, 1, 12, tzinfo=timezone.utc).timestamp())
    assert rw.VAULT in conn.read and "rsv-other" in conn.read
    assert got["restore"] == "read" and got["probation"]


def test_a_human_lift_before_the_margin_reads_the_door_and_never_proves_an_exercise(monkeypatch):
    """Codex 8 (relecture 1): a human lifts before the log's margin — the door read for what it is worth,
    said, into probation, never without it."""
    from glorfindel import lift_facts
    from glorfindel.human_lift import plan
    from glorfindel.response.lift import Verdict
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-d"
    _iso_state(vm)
    seen = {}

    def judge(connector, iso, **kw):
        seen.update(kw)
        return Verdict("exercise", 4, "proven", disks=("/d/1",)), {}
    monkeypatch.setattr(lift_facts, "judge", judge)
    got = plan(_Conn(JOB), vm, now=datetime(2026, 12, 1, 11, 35, tzinfo=timezone.utc).timestamp())
    assert seen["margin"] == 0.0 and got["probation"] and got["warn"]
    assert any("margin" in s for s in got["said"])


@pytest.mark.parametrize("value", ["nan", "inf", "-5", "x"])
def test_a_margin_that_is_no_finite_number_is_never_taken(monkeypatch, value):
    from glorfindel import lift_facts
    from glorfindel.config_lift import LiftConfig
    monkeypatch.setenv("GLORFINDEL_LIFT_LOG_SETTLE_S", value)
    assert lift_facts.log_settle_s(LiftConfig()) == 900.0


def test_a_human_lift_keeps_the_quarantine_when_its_probation_cant_be_written(monkeypatch):
    """Codex 3 (relecture 1): `glorfindel release` — the probation not written, the release never runs."""
    from click.testing import CliRunner
    from glorfindel import cli
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-e"
    _iso_state(vm)
    calls = []

    class Conn(_Conn):
        def release_isolation(self, rid):
            calls.append(rid)
            return {"status": "released"}

        def verify_release(self, rid):
            return {"verified": False}
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: Conn(error="HTTP 500"))

    def refuse(*a, **k):
        raise OSError("read-only file system")
    monkeypatch.setattr(probation, "prepare", refuse)
    r = CliRunner().invoke(cli.cli, ["release", vm, "--yes"])
    assert r.exit_code != 0 and calls == [] and "stays in quarantine" in r.output


def test_reset_from_azure_lifts_through_the_rule(monkeypatch):
    """Opus 3, Codex 2 (relecture 1): `reset --from-azure` takes off an isolation — the rule read before the
    confirmation, the probation prepared before the sweep, confirmed after it."""
    from click.testing import CliRunner
    from glorfindel import cli
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-f"
    order = []

    class Conn(_Conn):
        def sweep_vm_rules(self, rid, dry_run=False):
            if not dry_run:
                order.append(("sweep", probation.load(rid)))
            return {"deleted": ["nic-f: retirer nsg-glorfindel-quarantine"], "failed": [], "kept_perimeter": [],
                    "note": "", "status": "dry_run" if dry_run else "swept",
                    "lifts": ["nic-f: retirer nsg-glorfindel-quarantine"]}
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: Conn(error="HTTP 500"))
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    r = CliRunner().invoke(cli.cli, ["reset", vm, "--from-azure", "--yes"])
    assert r.exit_code == 0, r.output
    assert order and order[0][1]["status"] == "pending"          # prepared before the sweep
    assert probation.load(vm)["status"] == "active" and "into probation" in " ".join(r.output.split())


def test_reset_from_azure_of_blocks_alone_writes_no_probation(monkeypatch):
    from click.testing import CliRunner
    from glorfindel import cli
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-g"

    class Conn(_Conn):
        def sweep_vm_rules(self, rid, dry_run=False):
            return {"deleted": ["rg/nsg/glorfindel-block-1-2-3-4-vm-g"], "failed": [], "kept_perimeter": [],
                    "note": "", "status": "swept", "lifts": []}
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: Conn())
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    r = CliRunner().invoke(cli.cli, ["reset", vm, "--from-azure", "--yes"])
    assert r.exit_code == 0, r.output and probation.load(vm) is None
    assert probation.load(vm) is None


def test_reset_says_the_rule_before_its_confirmation(monkeypatch):
    """Opus 8 (relecture 1): `glorfindel reset` — what the rule reads is said before « Proceed? »."""
    from click.testing import CliRunner
    from glorfindel import cli
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-h2"
    _iso_state(vm)
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: _Conn(error="HTTP 500"))
    r = CliRunner().invoke(cli.cli, ["reset", vm], input="n\n")
    said = " ".join(r.output.split())
    assert said.index("into probation") < said.index("Proceed")


PIP = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Network/publicIPAddresses/pip-web"


def _apart_world():
    """A VM whose NIC carries its own NSG, the subnet another, and a public IP on the NIC."""
    from glorfindel.actions import AzureConnector
    from .fake_azure import FakeAzure
    f = FakeAzure()
    nic_nsg = f.add_nsg("rg-app", "nsg-nic")
    sub_nsg = f.add_nsg("rg-net", "nsg-sub")
    sub = f.add_subnet("rg-net", "vnet", "app", sub_nsg)
    vm = f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.1.4"], "subnet": sub,
                                     "nsg": nic_nsg, "public_ips": [PIP]}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._backup, c._activity = f.network, f.compute, f.backup, f.activity_log
    c._rest, c._subscription_id = f.rest, "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, vm, nic_nsg


def test_the_nsg_the_lift_puts_back_is_part_of_the_door():
    """Codex 6 (relecture 1): a third party wrote the NIC's original NSG and keeps a role on it alone; the
    NIC in quarantine, that NSG is what the release puts back: its gesture counts, its scope is read."""
    from glorfindel.response.state import _load_isolation_state
    f, c, vm, nic_nsg = _apart_world()
    rw._isolated(f, c, vm)
    origins = [p.get("original_nsg_id") for p in _load_isolation_state(vm).get("placements") or []
               if p.get("kind") == "quarantine"]
    assert origins and origins[0] and origins[0].lower() == nic_nsg.lower()
    f.log(nic_nsg, "Microsoft.Network/networkSecurityGroups/write", caller=THIRD, at=rw._t(-10))
    seen = c.observed_actors(vm, rw._t(-60).isoformat(), until=rw._t(1).isoformat())
    assert any(THIRD in a["ids"] for a in seen["actors"])
    assert nic_nsg.lower() in [s.lower() for s in seen["scopes"]]


def test_a_quarantine_whose_original_nsg_is_not_recorded_holds():
    from glorfindel.response.state import _save_isolation_state
    f, c, vm = rw._world()
    _save_isolation_state("web", {"resource_id": vm, "isolated_at": rw._t(0).isoformat(),
                                  "placements": [{"kind": "quarantine", "nic_id": "/x/nic-web"}]})
    seen = c.observed_actors(vm, rw._t(-60).isoformat(), until=rw._t(1).isoformat())
    assert seen["verdict"] == "unreadable" and any("not known" in w for w in seen["unreadable"])


def test_a_public_ip_is_a_scope_of_the_rights():
    """Codex 6 (relecture 1): a gesture on the public IP is read; its scope is read for rights too."""
    f, c, vm, _ = _apart_world()
    seen = c.observed_actors(vm, rw._t(-60).isoformat(), until=rw._t(1).isoformat())
    assert PIP in seen["scopes"]


@pytest.mark.parametrize("entry", [{}, {"at": "x"}, {"resource_id": ""}, ["x"]])
def test_a_hold_of_another_shape_is_a_hold(entry):
    """Codex 10 (relecture 1)."""
    lift_holds.HOLDS_FILE.parent.mkdir(parents=True, exist_ok=True)
    lift_holds.HOLDS_FILE.write_text(json.dumps({"/x/vm": entry}))
    assert lift_holds.held("/x/vm")["why"] == lift_holds.UNREADABLE


def test_a_detection_unreadable_or_not_noted_is_a_detection(monkeypatch):
    """Codex 10 (relecture 1): an entry whose moment can't be read, a note that could not be written."""
    vm = "/s/x/vm-n"
    lift_signals.SIGNALS_FILE.parent.mkdir(parents=True, exist_ok=True)
    lift_signals.SIGNALS_FILE.write_text(json.dumps({vm: [{"rule": "r", "at": "never"}]}))
    assert lift_signals.after(vm, 0.0)
    lift_signals.SIGNALS_FILE.write_text("{}")
    assert lift_signals.after(vm, 0.0) == []

    def refuse(data):
        raise OSError("disk full")
    monkeypatch.setattr(lift_signals, "_write", refuse)
    lift_signals.note({"event": "detection", "resource_id": vm, "timestamp": "2026-12-01T12:00:00+00:00"})
    assert lift_signals.after(vm, 0.0) and "not noted" in lift_signals.after(vm, 0.0)[0]["rule"]


def test_the_wait_of_the_door_survives_another_card(monkeypatch):
    """Codex 11 (relecture 1): the door open (a card), then a hold (another card), the rights taken back and
    the hold cleared — the watch still waits lift.settle_s before it lifts."""
    f, c, vm = rw._world()
    f.log(vm + "/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-10))
    owner = f.assign("/subscriptions/s", THIRD, "Owner")
    signals, _ = _restored(f, c, vm)
    assert signals == []                                        # door open: lift_5
    lift_holds.set_hold(vm, by="console")
    assert rw._pass(c, 61)[0] == []                             # lift_3
    f.assignments = [a for a in f.assignments if a["id"] != owner]
    lift_holds.clear_hold(vm)
    signals, report = rw._pass(c, 62)
    assert signals == [] and report[0]["outcome"] == "wait"     # the door's wait, not forgotten
    assert len(rw._pass(c, 73)[0]) == 1


def test_the_door_card_is_written_again_when_the_door_changes():
    """Opus 7 (relecture 1): a new third party on the VM — the card says it."""
    f, c, vm = rw._world()
    f.log(vm + "/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-10))
    f.assign("/subscriptions/s", THIRD, "Owner")
    _restored(f, c, vm)
    other = "0f0f0f0f-0000-4000-8000-000000000002"
    f.log(vm + "/extensions/y", "Microsoft.Compute/virtualMachines/extensions/write", caller=other, at=rw._t(-5))
    f.assign("/subscriptions/s", other, "Owner")
    rw._pass(c, 61)
    [card] = [e for e in rw._mine() if e["escalation_type"] == "lift_door_open"]
    assert other in card["reason"]


def test_a_lift_without_restore_of_a_vm_reisolated_in_probation_resumes_the_probation():
    """LEV4 (§6.5): the signal judged wrong, a human lifts without a restore — the probation resumes, never a
    VM out of quarantine without it; its original incident kept."""
    from glorfindel.human_lift import plan
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-r"
    probation.start(vm, verdict={"kind": "probation"}, incident={"isolated_at": "2026-11-28T08:00:00+00:00",
                                                                 "started": "2026-11-28T07:40:00+00:00"})
    probation.suspend(vm, "reisolated")
    _iso_state(vm)
    lift = plan(_Conn({"job": None}), vm)
    assert lift["restore"] == "none" and lift["probation"] and "reisolated during its probation" in lift["said"][0]
    probation.prepare(vm, verdict={"kind": "probation"}, incident=lift["incident"])
    assert probation.load(vm)["incident"]["started"] == "2026-11-28T07:40:00+00:00"   # the original incident


def test_a_lift_without_restore_after_a_held_lift_is_never_said_reisolated():
    """LEV4 r3: a probation suspended because its lift was held (its rule kept, no reisolation) — the lift
    without restore resumes it, said as it happened, never « reisolated during its probation »."""
    from glorfindel.human_lift import plan
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-h"
    probation.start(vm, verdict={"kind": "probation"}, incident={"isolated_at": "2026-11-28T08:00:00+00:00"})
    probation._write(vm, {**probation.load(vm), "status": "suspended",
                          "suspended_why": "the lift was held: the VM stays in quarantine"})
    _iso_state(vm)
    lift = plan(_Conn({"job": None}), vm)
    assert lift["restore"] == "none" and lift["probation"]
    assert "reisolated" not in lift["said"][0] and "lift was held" in lift["said"][0], lift["said"]


def test_the_restore_after_a_reinfection_goes_back_before_the_original_incident():
    """LEV4 (§6.5): `--before` (restore_plan.incident_start) reads the probation's original incident, not
    only the reisolation."""
    from datetime import datetime
    from glorfindel.restore_plan import incident_start
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-r2"
    _iso_state(vm)                                                   # the reisolation: 2026-12-01T10:00
    before, _ = incident_start(vm)
    probation.start(vm, verdict={"kind": "probation"}, incident={"isolated_at": "2026-11-28T08:00:00+00:00",
                                                                 "started": "2026-11-28T07:40:00+00:00"})
    probation.suspend(vm, "reisolated")
    at, why = incident_start(vm)
    assert at == datetime.fromisoformat("2026-11-28T07:40:00+00:00").timestamp() and at < before
    assert "original incident" in why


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


# ── Tour 3 (Opus r2, Codex XR-2) ─────────────────────────────────────────────────────────────────

def test_a_lift_held_at_its_gesture_is_a_release_hold_card_never_approvable():
    """Opus r2: a lift held at its gesture goes to escalate_to_human — a `release_hold` card that keeps its
    reason, its action `review_recovery` (nothing in one click; never `verification_failed`, which Revert
    and reset answer to)."""
    from glorfindel.agent import _route_after_execute, escalate_to_human
    sig = _recovery("w-h")
    state = {"signal": sig, "action": "release_isolation", "escalate": True, "dry_run": False,
             "escalation_reason": "Lift held at the gesture: a lift hold was set since the verdict",
             "outcome": {"status": "release_held", "executed": False, "action_pending": "release_isolation"},
             "suggested_steps": []}
    assert _route_after_execute(state) == "escalate_to_human"
    escalate_to_human(state)
    [card] = [e for e in escalations.pending() if e.get("signal_id") == "w-h"]
    assert card["escalation_type"] == "release_hold" and card["action"] == "review_recovery"
    assert "a lift hold was set since the verdict" in card["reason"]
    from eregion_core import action_queue as aq
    assert aq.VERB_OF_ACTION.get(card["action"]) is None


def test_a_lift_held_at_its_gesture_is_judged_anew_by_the_watch():
    """Tour 3: held at the gesture, the job's emission is forgotten — the watch judges it again at its pass."""
    f, c, vm = rw._world()
    signals, _ = _restored(f, c, vm)
    lift_holds.set_hold(vm, by="console")
    from glorfindel.release_precondition import LiftHeld, gesture
    with pytest.raises(LiftHeld):
        gesture(signals[0], vm, c)
    assert recovery_watch.noted_verdict(signals[0]["signal_id"]) is None
    rw._pass(c, 61)
    assert any(e["escalation_type"] == "lift_human" for e in rw._mine())     # judged anew: the hold's card
    lift_holds.clear_hold(vm)
    assert len(rw._pass(c, 62)[0]) == 1


def test_the_verdict_is_read_once_at_the_gesture(monkeypatch):
    """Codex B1: the verdict read once, the same value carried to the probation's preparation and its
    confirmation — a registry gone between two reads never skips the probation."""
    from unittest.mock import MagicMock
    from glorfindel import release_precondition
    from glorfindel.agent import execute_action
    monkeypatch.setattr(release_precondition, "door_again", lambda *a: "")
    sig = _recovery("w-1x")
    verdict = _bound(sig)
    reads = []

    def once(sid):
        reads.append(sid)
        return verdict if len(reads) == 1 else None
    monkeypatch.setattr(recovery_watch, "noted_verdict", once)
    connector = _no_ports()
    connector.dry_run = False
    connector.release_isolation.return_value = {"status": "released"}
    execute_action({"signal": sig, "action": "release_isolation"}, connector=connector, incidents=MagicMock())
    assert len(reads) == 1 and probation.load(VM_P)["status"] == "active"


def test_an_isolation_finished_while_the_gesture_waits_for_the_lock_is_never_lifted(monkeypatch):
    """Codex B2: the guards read and the release engaged under the VM's lock — a new isolation written by the
    lock's holder, while the gesture waited, is read: held, nothing released."""
    import threading
    from unittest.mock import MagicMock
    from glorfindel import release_precondition
    from glorfindel.response.locks import _vm_lock
    from glorfindel.response.state import _save_isolation_state
    monkeypatch.setattr(release_precondition, "door_again", lambda *a: "")
    sig = _recovery("w-lk")
    _bound(sig)
    connector = MagicMock()
    connector.dry_run = False
    out = {}

    def act():
        try:
            out["result"] = release_precondition.gesture(sig, VM_P, connector)
        except release_precondition.LiftHeld as exc:
            out["held"] = str(exc)
    with _vm_lock("vm-p"):
        th = threading.Thread(target=act)
        th.start()
        time.sleep(0.3)                                       # the gesture waits for the lock
        _save_isolation_state("vm-p", {"resource_id": VM_P, "isolated_at": "2026-12-01T12:00:00+00:00"})
    th.join(10)
    connector.release_isolation.assert_not_called()
    assert "isolation changed" in out.get("held", "")


def test_the_door_read_again_at_the_gesture_holds_a_right_given_back(monkeypatch):
    """Codex B3 (Jonathan, 10/11): a third party whose gesture was read takes a role back after the verdict —
    the door read again at the gesture is open: held, a card, nothing released."""
    from glorfindel.release_precondition import LiftHeld, gesture
    f, c, vm = rw._world()
    f.log(vm + "/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-10))
    signals, _ = _restored(f, c, vm)                          # its rights absent: lifted into probation
    assert recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == PROBATION
    f.assign("/subscriptions/s", THIRD, "Owner")
    with pytest.raises(LiftHeld, match="door read again"):
        gesture(signals[0], vm, c)
    assert _load_isolation_state(vm)                          # still isolated
    assert probation.load(vm) is None


def test_a_zone_turned_production_after_an_exercise_verdict_holds_at_the_gesture(monkeypatch):
    """Codex B3 (LV3): an exercise noted, the VM's zone read « production » at the gesture: held."""
    from eregion_core import exercise
    from glorfindel.release_precondition import LiftHeld, gesture
    f, c, vm = rw._world()
    _exercise(monkeypatch, f, vm, datetime.now(timezone.utc) - timedelta(minutes=5),
              datetime.now(timezone.utc) + timedelta(minutes=10))
    rw._run(f, c, vm, "attack", ORODRUIN)
    signals, _ = _restored(f, c, vm)
    assert recovery_watch.noted_verdict(signals[0]["signal_id"])["kind"] == EXERCISE
    monkeypatch.setattr(exercise, "zone_of", lambda rid: "production")
    with pytest.raises(LiftHeld):
        gesture(signals[0], vm, c)


def test_the_sweep_types_what_lifts_never_by_a_label():
    """Codex B4: the sweep says which of what it takes off lifts a quarantine — a block's rule never, an
    isolation's always — by where it comes from, not by its text."""
    f, c, vm = rw._world()
    c.block_suspicious_ip("203.0.113.9", vm)
    preview = c.sweep_vm_rules(vm, dry_run=True)
    assert preview["deleted"] and preview["lifts"] == []
    rw._isolated(f, c, vm)
    preview = c.sweep_vm_rules(vm, dry_run=True)
    assert preview["lifts"] and set(preview["lifts"]) < set(preview["deleted"])


def test_reset_from_azure_lifts_by_the_typed_plan_and_stops_when_it_changed(monkeypatch):
    """Codex B4: a quarantine's label that reads like a block's still lifts (into probation); and the sweep
    shown is the sweep run — changed under the lock, nothing done."""
    from click.testing import CliRunner
    from glorfindel import cli
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-t"
    label = "nic-t: retirer glorfindel-block-1-2-3-4-x"
    shown = {"n": 0}
    swept = []

    class Conn(_Conn):
        def sweep_vm_rules(self, rid, dry_run=False):
            if not dry_run:
                swept.append(rid)
            shown["n"] += dry_run
            return {"deleted": [label], "lifts": [label], "failed": [], "kept_perimeter": [], "note": "",
                    "status": "dry_run" if dry_run else "swept"}
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: Conn(error="HTTP 500"))
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    r = CliRunner().invoke(cli.cli, ["reset", vm, "--from-azure", "--yes"])
    assert r.exit_code == 0 and swept and probation.load(vm)["status"] == "active"

    class Moving(Conn):
        def sweep_vm_rules(self, rid, dry_run=False):
            out = super().sweep_vm_rules(rid, dry_run)
            if dry_run and shown["n"] > 1:
                out = {**out, "deleted": [label, "rg/nsg/glorfindel-isolate-new"], "lifts": [label, "rg/nsg/x"]}
            return out
    vm2 = vm + "2"
    shown["n"], swept[:] = 0, []
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: Moving(error="HTTP 500"))
    r = CliRunner().invoke(cli.cli, ["reset", vm2, "--from-azure", "--yes"])
    assert r.exit_code != 0 and swept == [] and "changed" in " ".join(r.output.split())


def test_the_vaults_registry_is_checked_and_serialised():
    """Codex B5: two notes written at once both kept; a root of another shape unreadable (into probation);
    a note never evicted."""
    import threading
    from glorfindel import human_lift
    vm = "/s/x/vm-v"
    threads = [threading.Thread(target=human_lift.note_vault, args=(vm, f"rsv-{i}", "rg")) for i in range(12)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    vaults, why = human_lift._vaults(vm, 0.0)
    assert why == "" and {v for v, _ in vaults} >= {f"rsv-{i}" for i in range(12)}
    human_lift.VAULTS_FILE.write_text("[]")
    assert human_lift._vaults(vm, 0.0)[1] and human_lift.note_vault(vm, "rsv-x", "rg") is False


def test_a_restore_job_the_vault_cant_date_is_no_proof_of_none():
    """Codex B5: Azure's candidate job without a start — the adapter says it ambiguous, the lift probation."""
    from glorfindel.human_lift import plan
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    f.jobs[-1]["start"] = None
    obs = c.observed_restore(vm, _load_isolation_state(vm)["isolated_at"], vault=rw.VAULT)
    assert obs["job"] is None and obs.get("ambiguous")
    assert plan(c, vm)["probation"]


def test_the_door_and_the_release_share_one_plan_of_the_origins():
    """Codex B6: the state says « no NSG », the quarantine's tag names one — the release puts that one back,
    and the door reads it."""
    from glorfindel.providers.azure.door_rules import door_origins
    from glorfindel.response.state import _save_isolation_state
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-o"
    tagged = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/networkSecurityGroups/nsg-tag"
    _save_isolation_state("vm-o", {"resource_id": vm, "isolated_at": ISO_AT, "placements": [
        {"kind": "quarantine", "nic_id": "/x/nic-o", "original_nsg_id": None}]})
    out = {"nsgs": {}}
    door_origins(vm, out, planned=lambda p: tagged if p.get("original_nsg_id") is None else p["original_nsg_id"])
    assert tagged in out["nsgs"]

    from glorfindel.actions import AzureConnector
    c = AzureConnector(dry_run=False)
    c._tag_over_none = lambda q, nic: tagged
    assert c._planned_origin({"nic_id": "/x/nic-o", "original_nsg_id": None}) == tagged


def test_the_wait_of_the_door_starts_over_after_a_hold_that_hid_it():
    """Codex C5: the door read closed (its wait started), then a hold hides the door for passes — the
    rights given back and taken again meanwhile; the hold cleared, the wait starts over."""
    f, c, vm = rw._world()
    f.log(vm + "/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-10))
    owner = f.assign("/subscriptions/s", THIRD, "Owner")
    assert _restored(f, c, vm)[0] == []                       # open: lift_5
    f.assignments = [a for a in f.assignments if a["id"] != owner]
    assert rw._pass(c, 61)[1][0]["outcome"] == "wait"         # closed at +61: the wait starts
    lift_holds.set_hold(vm, by="console")
    rw._pass(c, 62)                                           # the hold hides the door
    lift_holds.clear_hold(vm)
    signals, report = rw._pass(c, 72)                         # 11 min after +61, 0 after the door read again
    assert signals == [] and report[0]["outcome"] == "wait"
    assert len(rw._pass(c, 83)[0]) == 1


def test_a_detection_whose_row_time_cant_be_read_holds():
    """Codex C4: a detection on the VM whose row's moment can't be read is noted, and read as after."""
    vm = "/s/x/vm-c4"
    lift_signals.note({"event": "detection", "resource_id": vm, "timestamp": "2026-12-01T12:00:00+00:00",
                       "raw_signal": {"first_result_row": {"TimeGenerated": "not a time"}}})
    assert lift_signals.after(vm, 1e12)


def test_a_human_lift_engaged_on_another_isolation_than_its_plan_lifts_nothing():
    """Codex B2: a plan read, the VM isolated again while the human confirmed — nothing lifted, run again."""
    from glorfindel.human_lift import PlanChanged, engage
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state("vm-p", {"resource_id": VM_P, "isolated_at": "2026-12-01T12:00:00+00:00"})
    acted = []
    with pytest.raises(PlanChanged):
        engage(VM_P, {"probation": True, "incident": {"isolated_at": ISO_AT}}, "cli", lambda: acted.append(1))
    assert acted == [] and probation.load(VM_P) is None


def test_the_door_reads_the_origin_the_release_would_put_back_by_its_tag():
    """Codex B6: the state says the NIC had no NSG, the quarantine's tag names one — the door reads it."""
    from glorfindel.response.state import _load_isolation_state, _save_isolation_state
    f, c, vm, nic_nsg = _apart_world()
    rw._isolated(f, c, vm)
    other = f.add_nsg("rg-app", "nsg-other")
    st = _load_isolation_state(vm)
    st["placements"] = [{**pl, "original_nsg_id": None} if pl.get("kind") == "quarantine" else pl
                        for pl in st.get("placements") or []]
    _save_isolation_state("web", st)
    c._tag_over_none = lambda q, nic: other
    seen = c.observed_actors(vm, rw._t(-60).isoformat(), until=rw._t(1).isoformat())
    assert other.lower() in [s.lower() for s in seen["scopes"]]


# ── Tour 4 (Codex XR-3, Opus r3) ─────────────────────────────────────────────────────────────────

def test_a_hold_written_while_the_door_is_read_again_is_seen_before_the_network(monkeypatch):
    """Codex T3-1, Opus r3: the local guards read once more after the cloud's reads — a hold written while
    the door was read again holds the lift, nothing released."""
    from unittest.mock import MagicMock
    from glorfindel import release_precondition
    sig = _recovery("w-t1")
    _bound(sig)

    def door_read_while_a_hold_is_set(connector, rid, verdict):
        lift_holds.set_hold(VM_P, by="console")               # written meanwhile (the same thread: the RLock)
        return ""
    monkeypatch.setattr(release_precondition, "door_again", door_read_while_a_hold_is_set)
    connector = MagicMock()
    connector.dry_run = False
    with pytest.raises(release_precondition.LiftHeld, match="lift hold"):
        release_precondition.gesture(sig, VM_P, connector)
    connector.release_isolation.assert_not_called()


def test_a_hold_waits_for_the_lock_a_gesture_holds(monkeypatch):
    """Codex T3-1: a hold's write takes the VM's lock first — never between a gesture's last reading of the
    guards and its network write."""
    import threading
    from glorfindel.response.locks import _vm_lock
    done = []
    with _vm_lock("vm-p"):
        th = threading.Thread(target=lambda: done.append(lift_holds.set_hold(VM_P, by="console")))
        th.start()
        time.sleep(0.3)
        assert done == [] and lift_holds.held(VM_P) is None   # waiting for the gesture's lock
    th.join(10)
    assert done and lift_holds.held(VM_P)["by"] == "console"


def test_a_door_seen_open_again_at_the_gesture_starts_its_wait_over(monkeypatch):
    """Codex T3-6: the door open, then closed and waited, then emitted; at the gesture the rights are back —
    held, and once they go again the wait starts over from a new reading closed, never the old one."""
    from glorfindel.release_precondition import LiftHeld, gesture
    f, c, vm = rw._world()
    f.log(vm + "/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-10))
    owner = f.assign("/subscriptions/s", THIRD, "Owner")
    assert _restored(f, c, vm)[0] == []                       # open
    f.assignments = [a for a in f.assignments if a["id"] != owner]
    rw._pass(c, 61)                                           # closed at +61: the wait
    signals, _ = rw._pass(c, 72)                              # waited: emitted
    assert len(signals) == 1
    owner = f.assign("/subscriptions/s", THIRD, "Owner")
    with pytest.raises(LiftHeld):
        gesture(signals[0], vm, c)                            # open again at the gesture
    f.assignments = [a for a in f.assignments if a["id"] != owner]
    signals, report = rw._pass(c, 73)
    assert signals == [] and report[0]["outcome"] == "wait"   # a new wait, never the old closed_at
    assert len(rw._pass(c, 84)[0]) == 1


def test_a_new_gesture_during_the_wait_starts_it_over():
    """Codex T3-6, §4.6: during the wait, a new gesture of the third party — its rights absent — starts it over."""
    f, c, vm = rw._world()
    f.log(vm + "/extensions/x", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-10))
    owner = f.assign("/subscriptions/s", THIRD, "Owner")
    assert _restored(f, c, vm)[0] == []
    f.assignments = [a for a in f.assignments if a["id"] != owner]
    rw._pass(c, 61)                                           # closed at +61
    f.log(vm + "/extensions/y", "Microsoft.Compute/virtualMachines/extensions/write", caller=THIRD, at=rw._t(-5))
    signals, report = rw._pass(c, 72)                         # 11 min after +61: the new gesture restarts it
    assert signals == [] and report[0]["outcome"] == "wait"
    assert len(rw._pass(c, 83)[0]) == 1


def test_another_restore_job_since_the_verdict_holds_at_the_gesture():
    """Codex T3-4: a job B started on the same isolation after the verdict on job A — held, judged anew."""
    from glorfindel.release_precondition import LiftHeld, gesture
    f, c, vm = rw._world()
    signals, _ = _restored(f, c, vm)
    f.restore(vm, "p-clean", rw._t(45), rw._t(55))
    with pytest.raises(LiftHeld, match="another restore job"):
        gesture(signals[0], vm, c)


def test_a_neutralization_no_longer_proven_holds_at_the_gesture():
    """Codex T3-4: a Run Command of another after the neutralization, seen at the gesture (its rights absent,
    the door closed) — REC1b no longer holds: held."""
    from glorfindel.release_precondition import LiftHeld, gesture
    f, c, vm = rw._world()
    signals, _ = _restored(f, c, vm)
    f.log(vm, "Microsoft.Compute/virtualMachines/runCommand/action", caller=THIRD, at=rw._t(10))
    with pytest.raises(LiftHeld, match="neutralization"):
        gesture(signals[0], vm, c)


def test_an_undated_job_beside_a_dated_one_is_ambiguous():
    """Codex T3-4: the dated job never effaces an undated candidate — which is last can't be told."""
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    f.restore(vm, "p-clean", rw._t(45), rw._t(55))
    f.jobs[-1]["start"] = None
    obs = c.observed_restore(vm, _load_isolation_state(vm)["isolated_at"], vault=rw.VAULT)
    assert obs["job"] is None and obs.get("ambiguous")
    signals, report = rw._pass(c)
    assert signals == [] and report and report[0]["outcome"] == "card"


def test_a_human_plan_whose_restore_changed_lifts_nothing():
    """Codex T3-3 (one host): the plan said « no restore »; at the gesture a job is read — a new confirmation."""
    from glorfindel.human_lift import PlanChanged, engage
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-p"
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state("vm-p", {"resource_id": vm, "isolated_at": ISO_AT})
    lift = {"restore": "none", "probation": False, "incident": {"isolated_at": ISO_AT}, "submitted": ""}
    acted = []
    fresh = {"restore": "read", "probation": True, "incident": {"isolated_at": ISO_AT, "job": "j9"}, "submitted": ""}
    with pytest.raises(PlanChanged, match="restore changed"):
        engage(vm, lift, "cli", lambda: acted.append(1), again=lambda: fresh)
    with pytest.raises(PlanChanged, match="submitted"):
        engage(vm, lift, "cli", lambda: acted.append(1), again=lambda: {**lift, "submitted": "a restore starting"})
    assert acted == []
    assert engage(vm, lift, "cli", lambda: "lifted", again=lambda: dict(lift)) == "lifted"


def test_a_human_plan_whose_verdict_now_asks_a_probation_lifts_nothing():
    """Opus r4: the same restore, the same job, but the rule now asks a probation (a third party seen meanwhile,
    a zone become production): engage never lifts on the old plan, without the probation — a new confirmation."""
    from glorfindel import probation
    from glorfindel.human_lift import PlanChanged, engage
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-q"
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state("vm-q", {"resource_id": vm, "isolated_at": ISO_AT})
    incident = {"isolated_at": ISO_AT, "job": "j1"}
    lift = {"restore": "read", "probation": False, "verdict": {"kind": "exercise"}, "incident": incident,
            "submitted": ""}
    fresh = {**lift, "probation": True, "verdict": {"kind": "probation"}}
    acted = []
    with pytest.raises(PlanChanged, match="verdict changed"):
        engage(vm, lift, "cli", lambda: acted.append(1), again=lambda: fresh)
    assert acted == [] and probation.load(vm) is None
    assert engage(vm, lift, "cli", lambda: "lifted", again=lambda: dict(lift)) == "lifted"


def test_a_human_plan_whose_door_changed_under_the_same_verdict_lifts_nothing():
    """LEV5 r2 (minor 3): a verdict hold for another reason, unchanged, its door read anew otherwise — the door
    confirmed is no longer the one read: a new confirmation."""
    from glorfindel.human_lift import PlanChanged, engage
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-d"
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state("vm-d", {"resource_id": vm, "isolated_at": ISO_AT})
    lift = {"restore": "read", "probation": False, "verdict": {"kind": "hold"}, "door": "closed",
            "incident": {"isolated_at": ISO_AT, "job": "j1"}, "submitted": ""}
    acted = []
    for door in ("open", ""):
        with pytest.raises(PlanChanged, match="door changed"):
            engage(vm, lift, "cli", lambda: acted.append(1), again=lambda: {**lift, "door": door})
    assert acted == []
    assert engage(vm, lift, "cli", lambda: "lifted", again=lambda: dict(lift)) == "lifted"


def test_a_timeout_of_the_release_itself_is_never_taken_for_the_locks(monkeypatch):
    """Opus r3: the `except TimeoutError` of the gesture covers the lock's acquisition alone."""
    from glorfindel import release_precondition
    monkeypatch.setattr(release_precondition, "door_again", lambda *a: "")
    sig = _recovery("w-to")
    _bound(sig)
    connector = _no_ports()
    connector.release_isolation.side_effect = TimeoutError("an Azure write timed out")
    with pytest.raises(TimeoutError):
        release_precondition.gesture(sig, VM_P, connector)
