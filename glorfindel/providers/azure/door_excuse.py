"""Who is not a third party, FOR THAT GESTURE (LEV3, #690; docs/design/levee-probation.md §4.2).

No caller is excused for everything: each one only for its own operations, on its own targets, in its
own window — the rule of AL1 and SID1 (activity.py, its header), taken as it is. A gesture of
``observed_actors`` (door.py) gets ``excused``: the name of what excuses it, or "" (a third party's):

  glorfindel  its identity (AZURE_CLIENT_ID, GLORFINDEL_OWN_CALLERS), an operation its capabilities
              declare (CAPABILITIES), on a target its state names as its own (``owned_target``: the
              quarantine NSG, a rule of an isolation or a block, a NIC it put in quarantine); its Run
              Command only as the session drain of an isolation of its state (``drains_at``, SID1), or as
              the cut of the sessions of an address it blocked on that VM (ISO6b: the block's entry's
              ``drains_at``, ``block_drains``) — a block lifted since forgets its cuts.
              Anything else under its identity is a third party's — said critical (its credential may
              be in other hands);
  restore     GLORFINDEL_RESTORE_PRINCIPALS (object ids): the neutralization — a Run Command after the
              isolation and before the job, its whole operation (its Succeeded; its Started and Accepted,
              under the operationId its Succeeded names as its correlationId, between the isolation and
              that Succeeded — LEV3c; never a Failed), by that principal alone — and
              the writes of the VM and its disks during the job;
  backup      Azure Backup, by the public id of its application (as AL2 reads it): the writes of the
              VM and its disks during the job only (hypothesis H4);
  injector    GLORFINDEL_INJECTOR_PRINCIPALS (Orodruin's identity): inside an exercise window that
              names the VM (§5) — outside one, a third party, its identity stolen acting as another's;
  expected    ``lift.expected_callers``, operation by operation (Q6): NEVER a Run Command (v1 or v2),
              ``beginGetAccess``, nor an extension that gives an access (VMAccess, the AAD logins) or
              runs code (the Run Command handlers), nor one whose type the event does not say.

A Run Command v1 writes no extension (measured, H7, 12/11): an extension is never excused as a part of
a Run Command.
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import NamedTuple

from glorfindel.providers.azure.activity import configured_identities, own_operations, owned_target, recorded_targets
from glorfindel.providers.azure.own_run_command import DRAIN_AFTER_S, DRAIN_BEFORE_S
from glorfindel.response.lift import injector_principals

# Azure Backup's public application id (the same in every tenant of the public cloud, AL2).
AZURE_BACKUP_APP = "262044b1-e2ce-469f-a196-69ab7ada62d3"
RUN_COMMAND = "microsoft.compute/virtualmachines/runcommand/action"
# What an expected caller is never excused for (Q6): code in the guest, an access given or opened, a
# disk exported.
NEVER_EXPECTED = frozenset({
    RUN_COMMAND,
    "microsoft.compute/virtualmachines/runcommands/write",
    "microsoft.compute/virtualmachines/runcommands/delete",
    "microsoft.compute/disks/begingetaccess/action",
})
EXTENSION_WRITE = "microsoft.compute/virtualmachines/extensions/write"
# The extensions an expected caller is never excused for, by their type (case folded, a prefix).
NEVER_EXTENSIONS = ("vmaccess", "aadsshlogin", "aadlogin", "runcommand", "customscript")
# What the restore writes during its job (H4: Azure Backup, or the principal that restores).
RESTORE_WRITES = frozenset({"microsoft.compute/virtualmachines/write", "microsoft.compute/disks/write"})


def _ids(name: str) -> frozenset[str]:
    return frozenset(p.strip().lower() for p in (os.environ.get(name) or "").split(",") if p.strip())


def _epoch(text) -> float | None:
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def never_expected(gesture: dict) -> bool:
    """A gesture no expected caller is ever excused for (Q6)."""
    op = str(gesture.get("operation") or "").lower()
    if op in NEVER_EXPECTED:
        return True
    if op == EXTENSION_WRITE:
        kind = str(gesture.get("extension_type") or "").lower()
        return not kind or kind.startswith(NEVER_EXTENSIONS)
    return False


def _drained(at: float | None, drains) -> bool:
    return at is not None and any(d is not None and d - DRAIN_BEFORE_S <= at <= d + DRAIN_AFTER_S
                                  for d in (_epoch(x) for x in drains or []))


def block_drains(resource_id: str) -> list[str]:
    """The cuts of a blocked address's sessions on that VM (ISO6b): each block entry's ``drains_at``, as SID1
    reads them (own_run_command.read_book). Unreadable: none — its Run Command then a third party's (the prudent
    way)."""
    if not resource_id:
        return []
    try:
        from glorfindel.response.state import _load_block_entries
        entries = _load_block_entries(resource_id)
    except Exception:
        return []
    return [str(t) for e in entries if isinstance(e, dict) and isinstance(e.get("drains_at"), list)
            for t in e["drains_at"] if isinstance(t, str)]


def excuse_gestures(read: dict, *, iso: dict, job_start: float | None, job_end: float | None,
                    windows=(), expected: dict | None = None, own=None, recorded=None, blocks=None) -> dict:
    """``read`` (``observed_actors``'s) with each gesture's ``excused`` set (module docstring), and each
    actor's ``role`` said. ``windows``: [(start, end)] epochs of the exercise windows that name the VM
    (proven or not: the injector's gesture outside every one is a third party's). ``expected``:
    {operation (case folded): {ids}}. ``blocks``: the cuts of the VM's blocks (``block_drains``). Pure but for
    the state it reads (``recorded_targets``, ``block_drains``) when ``recorded``, ``blocks`` are not given."""
    own = {i.lower() for i in (configured_identities() if own is None else own)}
    restore, injector = _ids("GLORFINDEL_RESTORE_PRINCIPALS"), injector_principals()
    recorded = recorded_targets() if recorded is None else recorded
    ops = own_operations()
    isolated = _epoch(iso.get("isolated_at"))
    drains = [*(iso.get("drains_at") or []),
              *(block_drains(str(iso.get("resource_id") or "")) if blocks is None else blocks)]
    expected = {str(k).lower(): {str(i).lower() for i in v} for k, v in (expected or {}).items()}
    neutralization = _neutralization(read, restore, isolated, job_start)
    for a in read.get("actors") or []:
        ids = {str(i).lower() for i in a.get("ids") or []}
        roles = set()
        for g in a.get("gestures") or []:
            g["excused"] = _excuse(g, ids, own=own, restore=restore, injector=injector, ops=ops,
                                   recorded=recorded, isolated=isolated, drains=drains, job=(job_start, job_end),
                                   windows=windows, expected=expected, neutralization=neutralization)
            roles.add(g["excused"])
        if ids & own:
            a["role"] = "glorfindel"
        elif ids & injector:
            a["role"] = "injector"
        elif ids & restore:
            a["role"] = "restore"
        elif AZURE_BACKUP_APP in ids:
            a["role"] = "backup"
        elif "expected" in roles:
            a["role"] = "expected"
    return read


class Neutralization(NamedTuple):
    """The neutralization (LEV3c): its operation as the bench measured it (Q19, 08/12) — what is excused of it,
    and for whom."""
    whole: str                  # A: the operationId of its Started and Accepted (its Succeeded's correlationId)
    end: str                    # B: the operationId of its Succeeded (A too, without a correlationId)
    since: float                # the isolation: a Started or an Accepted of A before it is not of the neutralization
    until: float                # the instant of its Succeeded: a Started or an Accepted of A after it is not either
    who: frozenset[str]         # the ids of the principal that made its Succeeded


NO_NEUTRALIZATION: Neutralization | None = None


def _fold(value) -> str:
    """An operationId, a correlationId, a status, read as the restore watch reads them (recovery._fold): case
    and spaces folded — the two readings of one operation never differ by a case (LEV3c, r1, 4)."""
    return " ".join(str(value or "").split()).lower()


def _neutralization(read: dict, restore: frozenset, isolated: float | None,
                    job_start: float | None) -> Neutralization | None:
    """The neutralization (REC1b, §4.2): the LAST succeeded Run Command on the VM after the isolation and
    before the job, when a principal that restores made it (``Neutralization``); NO_NEUTRALIZATION when there
    is none, or another made the last one.

    Its operation (LEV3c, Q19: the activity log of two restores of the bench, read on 08/12, 18 operations
    out of 18): an asynchronous operation's `Succeeded` carries an `operationId` of its own (B), its
    `correlationId` the `operationId` (A) of its `Started` and `Accepted` — without a `correlation_id`, A is B.
    Never another operation that shares the correlationId (a client may set it,
    `x-ms-correlation-request-id`): only A and B are read. An earlier command of the same principal is a
    gesture like any other (LEV3, relecture 1). Both ids folded (``_fold``)."""
    if isolated is None or job_start is None:
        return NO_NEUTRALIZATION
    runs = []
    for a in read.get("actors") or []:
        ids = {str(i).lower() for i in a.get("ids") or []}
        for g in a.get("gestures") or []:
            at = _epoch(g.get("at"))
            if str(g.get("operation") or "").lower() == RUN_COMMAND and at is not None and isolated <= at < job_start \
                    and _fold(g.get("status")) == "succeeded":
                runs.append((at, bool(ids & restore), _fold(g.get("correlation_id")), _fold(g.get("operation_id")),
                             frozenset(ids)))
    if not runs:
        return NO_NEUTRALIZATION
    at, ours, corr, op_id, who = max(runs, key=lambda r: r[:4])
    if not (ours and op_id):
        return NO_NEUTRALIZATION
    return Neutralization(whole=corr or op_id, end=op_id, since=isolated, until=at, who=who)


def _of_the_neutralization(g: dict, ids: set, n: Neutralization | None) -> bool:
    """A Run Command of the neutralization, by the principal that made it (LEV3c; one requester per operation
    is measured, 08/12, the code does not lean on it): under B, its Succeeded alone; under A, its Started and
    its Accepted alone, between the isolation and its Succeeded (r1, 3: a Failed under A, or a gesture out of
    that window, is a gesture like any other — were the operationId a client's to choose, an earlier
    command's Started and Failed ranged under A stay a third party's)."""
    if n is None or not ids & n.who:
        return False
    op, status, at = _fold(g.get("operation_id")), _fold(g.get("status")), _epoch(g.get("at"))
    if op == n.end and status == "succeeded" and at == n.until:
        return True                                    # B: its Succeeded
    if op != n.whole or status not in ("started", "accepted"):
        return False
    return at is not None and n.since <= at <= n.until    # A: its Started, its Accepted, in their window


def _excuse(g: dict, ids: set, *, own, restore, injector, ops, recorded, isolated, drains, job, windows,
            expected, neutralization=NO_NEUTRALIZATION) -> str:
    op = str(g.get("operation") or "").lower()
    at = _epoch(g.get("at"))
    start, end = job
    in_job = at is not None and start is not None and end is not None and start <= at <= end
    if ids & own:
        if op == RUN_COMMAND:
            return "glorfindel" if _drained(at, drains) else ""
        if op in ops and owned_target({"_ResourceId": str(g.get("resource") or "")}, recorded):
            return "glorfindel"
        return ""
    if ids & restore:
        if op == RUN_COMMAND and _of_the_neutralization(g, ids, neutralization):
            return "restore"                   # the neutralization (REC1b): its operation alone, LEV3c
        if op in RESTORE_WRITES and in_job:
            return "restore"
    if AZURE_BACKUP_APP in ids and op in RESTORE_WRITES and in_job:
        return "backup"
    if ids & injector and at is not None and any(s <= at <= e for s, e in windows):
        return "injector"
    if ids & expected.get(op, set()) and not never_expected(g):
        return "expected"
    return ""
