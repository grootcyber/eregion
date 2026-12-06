"""AL1 for the restore executor (TOT1, #685; Jonathan, 06/12): a write of the executor in the Activity Log is set
aside only when three things hold — never on its identity alone:

  - its caller is the executor's identity: ``GLORFINDEL_RESTORE_EXECUTOR`` (its application's client id, which
    the compose takes from ``EREGION_RESTORE_AZURE_CLIENT_ID``, and its object id if the operator adds it; commas);
  - its operation is one the restore declares (capabilities.py, ``RESTORE_EXECUTOR_RIGHTS``): the
    neutralization's Run Command, the VM deallocated, the vault's restore of its protected item;
  - its target is the VM of a restore the executor approved — the VM's name and the operator's one-time code
    checked (glorfindel/restore_code.py) — and recorded: a receipt of the executor, signed by its key pinned
    here (``EREGION_RESTORE_KEY``: never a receipt believed on its word), that carries ``approved_at``; the
    write within its window: from ``BEFORE_S`` before the approval to ``AFTER_S`` after its last receipt
    (``RUNNING_S`` after the approval while it is still ``accepted``). The vault's restore names its VM
    by its protected item (``VM;iaasvmcontainerv2;<group>;<vm>``), in the VM's subscription.

Any other write under the executor's identity is kept and marked ``GlorfindelIdentity`` (critical: its
credential may be in other hands), with the reason in ``MARK``: another operation (a role assignment, the
VM's own write, `listKeys`), another VM, out of the window, no receipt, a receipt not believed, the key not
pinned here, the receipts unreadable. In doubt, the card opens.

Open, to measure at the bench (docs/operations.md, « L'exécuteur de restore »): whether Azure Backup's own
writes of the VM and its disks during the job are logged under the vault's identity (H4) or under the
caller that triggered it; until then a write of the VM or a disk under the executor's identity is critical.

D1: the receipts are read through the shared core (``eregion_core.restore_queue``); nothing of the executor's
code is imported here.
"""
from __future__ import annotations

import os
import re

from eregion_core import restore_queue as rq
from eregion_core import watch_key
from glorfindel.providers.azure.capabilities import RESTORE_EXECUTOR_RIGHTS
from glorfindel.providers.azure.own_run_command import epoch, started

EXECUTOR_ENV = "GLORFINDEL_RESTORE_EXECUTOR"
MARK = "GlorfindelRestoreExecutor"   # why a write of the executor is not set aside: a critical card
# The Activity Log's clock and Imladris's: a write logged at most this long before the approval was signed.
BEFORE_S = 120
# After the last receipt (done, failed): the trigger is the executor's last write, signed just after it.
AFTER_S = 300
# A receipt still « accepted »: the restore runs (a backlog, the neutralization, the deallocation) — at most
# this long after its approval.
RUNNING_S = 3600
MAX_RECEIPTS = 500                   # past it, none is read: every write of the executor a card (in doubt)
_NAME = re.compile(rf"({'|'.join(rq.SERVICES)})-([0-9a-f]{{32}})\.json")
_VM = re.compile(r"^/subscriptions/([^/]+)/resourcegroups/([^/]+)/providers/microsoft\.compute/virtualmachines/([^/]+)$")
_ITEM = re.compile(r"^/subscriptions/([^/]+)/resourcegroups/[^/]+/providers/microsoft\.recoveryservices/vaults/[^/]+"
                   r"/backupfabrics/azure/protectioncontainers/[^/]+/protecteditems/vm;iaasvmcontainerv2;([^;/]+);([^;/]+)"
                   r"(?:/recoverypoints/[^/]+)?$")
_DECLARED = frozenset(r.lower() for r in RESTORE_EXECUTOR_RIGHTS)


def executor_ids(environ=None) -> frozenset[str]:
    """The executor's identity, lowercase (``GLORFINDEL_RESTORE_EXECUTOR``, commas) — empty when unset."""
    raw = str((os.environ if environ is None else environ).get(EXECUTOR_ENV) or "")
    return frozenset(v.strip().lower() for v in raw.split(",") if v.strip())


def vm_of(rid: str) -> tuple[str, str, str] | None:
    """(subscription, group, VM) a target names: the VM itself, or the vault's protected item of a VM (its
    recovery point included) — None for anything else (a disk, a NIC, an extension, another resource)."""
    rid = str(rid or "").strip().rstrip("/").lower()
    m = _VM.match(rid) or _ITEM.match(rid)
    return (m.group(1), m.group(2), m.group(3)) if m else None


def approved(root=None, environ=None) -> tuple[list[tuple[tuple[str, str, str], float, float]], str]:
    """([(the VM, from, to)] of the restores the executor approved and recorded, signed by its key pinned
    here), "" — or ([], why none can be believed). Never raises."""
    environ = os.environ if environ is None else environ
    text = str(environ.get(rq.KEY_ENV) or "").strip()
    public = watch_key.parse_pin(text)[0] if text else None
    if public is None:
        return [], (f"the restore executor's key is not pinned here ({rq.KEY_ENV} "
                    f"{'not a key' if text else 'unset'}): no receipt of it can be believed")
    try:
        with os.scandir(rq.receipts_dir(root)) as it:
            names = sorted(e.name for e in it if _NAME.fullmatch(e.name))
    except FileNotFoundError:        # TOT1 r1: never mounted in this container (docker-compose.yml, the watch)?
        return [], (f"the restore executor's receipts are not here ({rq.receipts_dir(root)} absent: not mounted "
                    "in this container?): none can be believed")
    except OSError as exc:
        return [], f"the restore executor's receipts could not be listed ({type(exc).__name__})"
    if len(names) > MAX_RECEIPTS:
        return [], f"{len(names)} receipts of the restore executor, more than {MAX_RECEIPTS}: none read"
    out = []
    for name in names:
        service, request = _NAME.fullmatch(name).groups()
        try:
            doc, _ = rq.receipt_said(service, request, root=root, public=public)
        except Exception:            # in doubt, the card opens: this receipt accounts for nothing
            continue
        rid = str((doc or {}).get("resource_id") or "").strip().rstrip("/").lower()
        vm, start = (vm_of(rid) if _VM.match(rid) else None), epoch((doc or {}).get("approved_at"))
        if vm is None or start is None:     # no receipt, not a VM's, or never approved (its name, its code)
            continue
        last = epoch(doc.get("at"))
        end = start + RUNNING_S if doc.get("state") == "accepted" or last is None else last + AFTER_S
        out.append((vm, start - BEFORE_S, min(end, start + RUNNING_S)))
    return out, ""


def refusal(row: dict, op: str, rid: str, restores, blind: str) -> str:
    """"" when the executor's write is its own — a declared operation, on the VM of an approved restore, in its
    window; else why not, in words."""
    if op not in _DECLARED:
        return f"an operation the restore executor never makes ({op[:120] or 'none said'})"
    if blind:
        return blind
    vm, at = vm_of(rid), started(row)
    if vm is None:
        return f"a target that is no VM nor its protected item ({rid[:160] or 'none said'})"
    if at is None:
        return "the write's time is unreadable"
    mine = [(lo, hi) for v, lo, hi in restores if v == vm]
    if not mine:
        return f"no restore of {vm[2]} approved by the executor (its name and the one-time code) is recorded"
    if not any(lo <= at <= hi for lo, hi in mine):
        return f"the approved restores of {vm[2]} are out of this write's window"
    return ""


def mark(row: dict, ids: set[str], op: str, rid: str, root=None, environ=None) -> dict | None:
    """For one row: {} — not the executor's (``ids``: the row's callers); None — set aside, its own; else the
    marks it is kept with (``GlorfindelIdentity``, critical, and the reason, ``MARK``)."""
    executor = executor_ids(environ)
    if not executor or not ids & executor:
        return {}
    if op not in _DECLARED:
        why = refusal(row, op, rid, [], "")
    else:
        restores, blind = approved(root, environ)
        why = refusal(row, op, rid, restores, blind)
    return None if not why else {"GlorfindelIdentity": True, MARK: why}
