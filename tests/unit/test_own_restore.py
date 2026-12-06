"""TOT1, AL1 (#685; Jonathan, 06/12): a write of the restore executor in the Activity Log is set aside only when
its caller is the executor, its operation one the restore declares, and its target the VM of a restore the
executor approved (the VM's name and the one-time code) and recorded — a receipt signed by its key pinned here —,
in its window. Any other write under its identity is kept, critical (``GlorfindelIdentity``), its reason said.

Rows shaped like AzureActivity's, receipts signed by a fixed test key (never a real one), no Azure, no model.
Mutants M1840–M1843 (scripts/mutants/TOT1.py) are measured here.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from eregion_core import restore_queue as rq
from eregion_core import watch_key
from glorfindel.providers.azure import activity, own_restore

SUB = "00000000-0000-0000-0000-000000000000"
VM = f"/subscriptions/{SUB}/resourceGroups/rg-example-a/providers/Microsoft.Compute/virtualMachines/vm-example-01"
VM2 = VM.replace("vm-example-01", "vm-example-02")
ITEM = (f"/subscriptions/{SUB}/resourceGroups/rg-example-vault/providers/Microsoft.RecoveryServices/vaults/"
        "rsv-example/backupFabrics/Azure/protectionContainers/IaasVMContainer;iaasvmcontainerv2;rg-example-a;"
        "vm-example-01/protectedItems/VM;iaasvmcontainerv2;rg-example-a;vm-example-01/recoveryPoints/123456")
# Placeholders, never real ids.
EXECUTOR_APP = "e1111111-b111-c111-d111-e11111111111"
OTHER_APP = "e2222222-b222-c222-d222-e22222222222"
GLORFINDEL = "e3333333-b333-c333-d333-e33333333333"
SIGNER = watch_key.Signer(bytes(range(32)))
OTHER_SIGNER = watch_key.Signer(bytes(range(1, 33)))
DEALLOCATE = "MICROSOFT.COMPUTE/VIRTUALMACHINES/DEALLOCATE/ACTION"
RUN_COMMAND = "MICROSOFT.COMPUTE/VIRTUALMACHINES/RUNCOMMAND/ACTION"
RESTORE = ("MICROSOFT.RECOVERYSERVICES/VAULTS/BACKUPFABRICS/PROTECTIONCONTAINERS/PROTECTEDITEMS/RECOVERYPOINTS/"
           "RESTORE/ACTION")
T0 = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)


def _env(**kw) -> dict:
    return {own_restore.EXECUTOR_ENV: f",{EXECUTOR_APP}", rq.KEY_ENV: watch_key.public_text(SIGNER.public), **kw}


def _iso(at: datetime) -> str:
    return at.isoformat(timespec="milliseconds")


def _receipt(root, *, state="done", resource_id=VM, approved_at=T0, at=T0 + timedelta(minutes=4), signer=SIGNER,
             request="0123456789abcdef0123456789abcdef", service="console") -> None:
    body = {"request": request, "service": service, "resource_id": resource_id, "card": "esc-1", "before": "",
            "state": state, "code": "", "reason": "", "result": None, "at": _iso(at),
            **({"approved_at": _iso(approved_at)} if approved_at else {})}
    path = rq.receipt_path(service, request, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rq.sign_executor("receipt", body, signer)))


def _row(op=DEALLOCATE, rid=VM, at=T0 + timedelta(minutes=2), caller=EXECUTOR_APP) -> dict:
    return {"Caller": caller, "OperationNameValue": op, "_ResourceId": rid,
            "TimeGenerated": at.isoformat().replace("+00:00", "Z")}


def _mark(root, row, environ=None):
    return own_restore.mark(row, activity.caller_ids(row), activity.operation(row), activity.target_resource(row),
                            root=root, environ=_env() if environ is None else environ)


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "runs"
    _receipt(r)
    return r


@pytest.mark.parametrize("op, rid", [(DEALLOCATE, VM), (RUN_COMMAND, VM), (RESTORE, ITEM),
                                     (RESTORE, ITEM.rsplit("/recoveryPoints/", 1)[0])])
def test_the_executors_declared_write_on_the_approved_vm_in_its_window_is_set_aside(root, op, rid):
    """All three hold — its identity, a declared operation, the approved VM (or its protected item)."""
    assert _mark(root, _row(op, rid)) is None


@pytest.mark.parametrize("row, said", [
    (_row("MICROSOFT.AUTHORIZATION/ROLEASSIGNMENTS/WRITE", f"/subscriptions/{SUB}"), "never makes"),
    (_row("MICROSOFT.COMPUTE/VIRTUALMACHINES/WRITE"), "never makes"),
    (_row("MICROSOFT.STORAGE/STORAGEACCOUNTS/LISTKEYS/ACTION"), "never makes"),
    (_row(DEALLOCATE, VM2), "no restore of vm-example-02"),
    (_row(RESTORE, ITEM.replace(";vm-example-01", ";vm-example-02")), "no restore of vm-example-02"),
    (_row(DEALLOCATE, VM + "/extensions/x"), "no VM nor its protected item"),
    (_row(DEALLOCATE, at=T0 - timedelta(seconds=own_restore.BEFORE_S + 1)), "out of this write's window"),
    (_row(DEALLOCATE, at=T0 + timedelta(minutes=4, seconds=own_restore.AFTER_S + 1)), "out of this write's window"),
    ({**_row(), "TimeGenerated": "not a time"}, "time is unreadable"),
])
def test_any_other_write_of_the_executor_is_kept_critical_with_its_reason(root, row, said):
    """M1840, M1841, M1842: another operation, another VM, out of its window — kept, marked critical, the
    reason said."""
    got = _mark(root, row)
    assert got["GlorfindelIdentity"] is True and said in got[own_restore.MARK]


def test_a_receipt_never_approved_or_not_believed_sets_nothing_aside(tmp_path):
    """M1843: refused (no ``approved_at``: its name or its code never checked), signed by another key, the key
    not pinned here or not a key, a receipt of a disk — the write stays a critical card."""
    root = tmp_path / "runs"
    _receipt(root, state="refused", approved_at=None)
    assert "no restore of vm-example-01" in _mark(root, _row())[own_restore.MARK]
    _receipt(root, signer=OTHER_SIGNER)
    assert "no restore of vm-example-01" in _mark(root, _row())[own_restore.MARK]
    _receipt(root)
    assert _mark(root, _row()) is None
    assert "not pinned here" in _mark(root, _row(), {own_restore.EXECUTOR_ENV: EXECUTOR_APP})[own_restore.MARK]
    bad = _env(**{rq.KEY_ENV: "ed25519:not-a-key"})
    assert "not a key" in _mark(root, _row(), bad)[own_restore.MARK]
    _receipt(root, resource_id=VM + "/../disks/d1")
    assert "no restore of vm-example-01" in _mark(root, _row())[own_restore.MARK]


def test_a_restore_still_running_holds_its_window_one_hour_after_its_approval(tmp_path):
    root = tmp_path / "runs"
    _receipt(root, state="accepted", at=T0)
    assert _mark(root, _row(at=T0 + timedelta(seconds=own_restore.RUNNING_S - 1))) is None
    assert _mark(root, _row(at=T0 + timedelta(seconds=own_restore.RUNNING_S + 1)))["GlorfindelIdentity"] is True


def test_too_many_receipts_or_none_readable_sets_nothing_aside(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    for i in range(3):
        _receipt(root, request=f"{i:032x}")
    monkeypatch.setattr(own_restore, "MAX_RECEIPTS", 2)
    assert "more than 2" in _mark(root, _row())[own_restore.MARK]
    # TOT1 r1: the receipts' directory absent (never mounted?) is said, not taken for "none approved".
    assert "receipts are not here" in _mark(tmp_path / "nothing", _row())[own_restore.MARK]


def test_another_caller_or_no_executor_configured_is_not_judged_here(root):
    assert _mark(root, _row(caller=OTHER_APP)) == {}
    assert _mark(root, _row(), {own_restore.EXECUTOR_ENV: ""}) == {}
    assert own_restore.executor_ids({own_restore.EXECUTOR_ENV: f" {EXECUTOR_APP.upper()}, ,"}) == {EXECUTOR_APP}


def test_prepare_rows_drops_the_approved_write_and_keeps_the_rest_critical(root, monkeypatch):
    """Through the adapter (activity.prepare_rows): the approved write gone; another kept, ``GlorfindelIdentity``;
    another caller's row as before, not marked."""
    monkeypatch.setenv(own_restore.EXECUTOR_ENV, EXECUTOR_APP)
    monkeypatch.setenv(rq.KEY_ENV, watch_key.public_text(SIGNER.public))
    monkeypatch.setattr(rq, "receipts_dir", lambda r=None, _d=rq.receipts_dir: _d(root))
    rows = [_row(), _row(DEALLOCATE, VM2), _row(caller=OTHER_APP)]
    kept = activity.prepare_rows(rows, {GLORFINDEL}, book=lambda: None, removed=set(), service=())
    assert [(r["_ResourceId"], r["GlorfindelIdentity"]) for r in kept] == [(VM2, True), (VM, False)]
    assert own_restore.MARK in kept[0] and own_restore.MARK not in kept[1]


def test_the_declared_operations_are_the_restores_never_glorfindels():
    from glorfindel.providers.azure.capabilities import RESTORE_EXECUTOR_RIGHTS
    assert not {r.lower() for r in RESTORE_EXECUTOR_RIGHTS} <= activity.own_operations()
    assert {o.lower() for o in (DEALLOCATE, RUN_COMMAND, RESTORE)} == {r.lower() for r in RESTORE_EXECUTOR_RIGHTS}
