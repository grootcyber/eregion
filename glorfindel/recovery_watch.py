"""The watch sees the recovery of a VM it isolated, on Azure, and says it (REC1, #668).

Imladris never restores (SEC17): a restore runs from the operator's workstation, whose
`glorfindel restore --wait` writes its `recovery_complete` where it runs. The watch on Imladris
never reads that host's files (SEC3), so it never lifted an isolation on its own; and a
release made elsewhere was put back by its reassertion. Now, every
GLORFINDEL_RECOVERY_INTERVAL_S (60 s; 0: off), for each isolation of its state, the watch
reads on Azure (`observed_restore`, the adapter; never a file another host wrote, never the
model), and holds it to be at least as strict as the workstation, which proves the
neutralization by its own gesture and restores in place:

  - a restore job of this VM (its container), started after its isolation, finished, Completed;
  - a restore IN PLACE, by the control plane: the job's type « Replace disks », and the VM's OS
    disk created during the job — a restore elsewhere (« Restore disks », a new VM) leaves the
    isolated VM as it was;
  - the recovery point it restored before the start of the incident — recorded at the first
    isolation, never moved forward (ISO3), or a card's earlier detection (`restore_plan.incident_start`);
  - the VM running;
  - the neutralization, by the control plane alone (REC1b): in the activity log, the last
    succeeded Run Command on the VM before the job started was made by a principal that restores
    (GLORFINDEL_RESTORE_PRINCIPALS, their ids), after the isolation, followed by that principal's
    deallocation of the VM as `glorfindel restore` runs it (ISO8, R-E10), and none by anyone since,
    that principal included — a command the platform refused (`Conflict`, `OperationNotAllowed`: on a
    deallocated VM, it never reached the guest) is none. The guest's word after the restore is information:
    absent, it holds nothing (the instance view never carries Run Command v1, measured 09/11);
    present and contrary, it holds the release.

Then the LIFT RULE (LEV3, #690; glorfindel/response/lift.py, docs/design/levee-probation.md §3): no
verdict before the end of the job plus `lift.log_settle_s` (900 s, REC1's GRACE_S inside it); a
detection on the VM after the restore, a lift hold, a VM marked `lift_human`, the door not proven
closed — each a card, the quarantine kept; a proven exercise in bench or twin, or a real incident's
restore with the door closed — the watch builds its own `recovery_complete` (the same fields as the
workstation's), vouched for in this process, NOTES THE VERDICT BESIDE IT (here, under the job, with the
signal's id: never in the signal, which the model reads whole) and hands it to the graph. The release
precondition (glorfindel/release_precondition.py) reads the verdict back: absent or a hold, no
release. The neutralization not proven (case 1) is emitted as before, the precondition holding it.
LEV5c (#1826): past a hold of cases 1 to 3 the door is read all the same (cases 2 and 3 at each pass, case 1 at
the pass that emits it) and noted (the console and the bot show it, a human's lift confirms it); the hold's
verdict does not change.
The door's card (case 5) is read again at each pass: read closed, the watch waits `lift.settle_s`
(600 s, §4.6) then lifts, into probation. A job that failed, not in place, of no named container, a
point not before the incident or unreadable: one card that says why (`release_hold`, nothing to
approve), no release. A VM that does not run once the job is done: one card, and the watch keeps
reading — started, the release follows.

Once per job (RECOVERIES_FILE, written before the signal leaves): two passes never emit twice
nor write two cards; and once per signal (ISO8, R-E03): marked consumed at its lift (``consume``), a
replay of it lifts nothing. A job started here (`glorfindel restore` on this host, its claim held)
is left to it. A release running (`releasing_at`) is left alone. `glorfindel restore --wait` no
longer lifts (Q5): the lift is the watch's.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from glorfindel.response.lift import HOLD, WAIT, Verdict
from glorfindel.vm_command import group_and_name

log = logging.getLogger(__name__)

RECOVERIES_FILE = Path.home() / ".glorfindel" / "recoveries.json"
_LOCK_WAIT_S = 30
# A job still running: nothing to say yet (the statuses Azure Backup gives a job).
RUNNING = frozenset({"inprogress", "cancelling", "notstarted"})
# The kinds of card that end a job: nothing more is read of it.
_TERMINAL = frozenset({"failed", "point_after", "point_unknown", "not_in_place", "not_this_vm"})
# The job type of a restore in place (the property bag's « Job Type » — unmeasured: any other
# value, or none, is not in place).
IN_PLACE_TYPES = frozenset({"replace disks"})
# The OS disk of a restore in place is created during its job: at most this long after its end.
DISK_AFTER_END_S = 600
# ISO8 (R-E10): `glorfindel restore` deallocates the VM once its harmless command has finished (the bench,
# 09/11: 3 s after); the deallocation ties the command to the restore when one of its events comes at or
# after the command's success, within this window — never before it: a command that succeeds after the
# deallocation began is not the one the restore waited on.
DEALLOCATE_AFTER_S = 300
# ISO8b (Q19): a deallocation's statuses as the bench measured them (09/11, 12/11: `Started`, `Accepted` for a
# long operation, `Succeeded`, with their capital — docs/azure.md; `Failed`, an operation that began then
# failed). Any other spelling among its events: it ties nothing, the lift waits for a human until the bench
# measures it again (Jonathan's gesture).
MEASURED_DEALLOCATION = frozenset({"Started", "Accepted", "Succeeded", "Failed"})
# ISO8b (P1, Q17): a read of the record that failed — its lock busy past _LOCK_WAIT_S, a `.lock` that can't be
# opened, a file that does not read — is never « no verdict »: said so, the lift held.
RECORD_UNREADABLE = "the recoveries' record cannot be read"
# ISO8b (P1, Q17): the emissions to forget (``rejudge``) that could not be — the record's lock busy, its file
# unreadable —, kept in this process, tried again at the start of each pass (``recovery_pass``): the watch
# judges the job anew once the record reads, never a job left emitted with nothing to lift it. {id: door}.
_REJUDGE_LATER: dict[str, bool] = {}
_REJUDGE_GUARD = threading.Lock()


def _env_s(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def grace_s() -> float:
    """A job ended less than this ago waits (GLORFINDEL_RECOVERY_GRACE_S, 300 s)."""
    return _env_s("GLORFINDEL_RECOVERY_GRACE_S", 300.0)


def start_wait_s() -> float:
    """A VM that does not run this long after its job ended gets its card (600 s)."""
    return _env_s("GLORFINDEL_RECOVERY_START_WAIT_S", 600.0)


def restore_principals() -> frozenset[str]:
    """The principals that restore, whose Run Command neutralizes (GLORFINDEL_RESTORE_PRINCIPALS:
    their OBJECT ids, comma-separated; on Imladris, the workstation's console principal, in host.env).
    An appId matches nothing (SEC-H): a user's delegated token carries the appId of the application
    it signed in through. None given: no neutralization is ever proven."""
    raw = os.environ.get("GLORFINDEL_RESTORE_PRINCIPALS", "")
    return frozenset(p.strip().lower() for p in raw.split(",") if p.strip())


def _epoch(text) -> float | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def _key(resource_id: str, job: str) -> str:
    return f"{resource_id.rstrip('/').lower()}|{job}"


def _locked():
    """ISO8 (r1, 4): one read-modify-write of RECOVERIES_FILE at a time, across processes — the watch notes
    its jobs (``_note``, ``rejudge``), the gesture marks a signal acted on (``consume``), and the gesture runs
    where the graph runs: a thread lock plus an flock beside the file (response/locks._file_lock, L27).
    Waits at most _LOCK_WAIT_S, then TimeoutError (an OSError): the write not made, said — a mark never
    lost under another's write, a lock that can't be taken never lifting anything."""
    from glorfindel.response.locks import _file_lock
    return _file_lock(RECOVERIES_FILE.with_name(RECOVERIES_FILE.name + ".lock"), timeout=_LOCK_WAIT_S)


def _load(strict: bool = False) -> dict:
    """The record. `strict` (ISO8b, P1): the reads a lift rests on (``noted_verdict``, ``consumed``, and ISO8c:
    ``rejudge``, ``consume``) — only a record absent reads empty; one that can't be read raises (OSError,
    ValueError), never « nothing noted », its marks « acted on » included (``_marks_read``)."""
    try:
        data = json.loads(RECOVERIES_FILE.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        if strict:
            raise
        return {}
    if not isinstance(data, dict) and strict:
        raise ValueError(f"{RECOVERIES_FILE.name} holds no record")
    if strict:
        _marks_read(data)
    return data if isinstance(data, dict) else {}


def _marks_read(data: dict) -> None:
    """ISO8c (B1, Q17): each record's marks « acted on » (`consumed`, ``consume``) read — a field absent is the
    form before ISO8, admitted; one present that is not an object of texts makes the record unreadable
    (ValueError), never « never acted on »: the lift held, the rejudge kept until the record reads."""
    for rec in data.values():
        if not isinstance(rec, dict) or "consumed" not in rec:
            continue
        acted = rec["consumed"]
        if not isinstance(acted, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in acted.items()):
            raise ValueError(f"a mark 'acted on' that does not read ({type(acted).__name__})")


def unreadable(exc) -> str:
    """ISO8b (P1): what the card and the log say of a read of the record that failed."""
    return f"{RECORD_UNREADABLE} ({str(exc)[:120]}): lift held"


def _note(resource_id: str, job: str, now: float, isolated: set[str], **fields) -> None:
    """Write what was done of this job, at once (a temp file renamed over it). The records of a VM
    no longer isolated are dropped: isolated again, its old jobs are before the new isolation, never
    read. Raises OSError."""
    from glorfindel.response.state import _atomic_write_text
    with _locked():
        data = {k: v for k, v in _load().items() if isinstance(v, dict) and k.split("|", 1)[0] in isolated}
        rec = dict(data.get(_key(resource_id, job)) or {})
        rec.update(fields, at_epoch=now)
        data[_key(resource_id, job)] = rec
        _atomic_write_text(RECOVERIES_FILE, json.dumps(data, sort_keys=True))


def seen(resource_id: str, job: str) -> dict:
    """What was done of this job of this VM: {"emitted"?, "said"?}."""
    with _locked():
        rec = _load().get(_key(resource_id, job))
    return rec if isinstance(rec, dict) else {}


def _card_id(vm: str, resource_id: str) -> str:
    from glorfindel.actions import _rid_hash
    return f"recovery-{vm}-{_rid_hash(resource_id)}".lower()


def _mine(resource_id: str) -> list[dict]:
    """The pending cards this module wrote on this VM."""
    from glorfindel import escalations
    prefix = _card_id(resource_id.rstrip("/").rsplit("/", 1)[-1], resource_id)
    return [e for e in escalations.pending() if str(e.get("signal_id") or "").lower().startswith(prefix)]


def _card(resource_id: str, vm: str, job: str, kind: str, reason: str, steps: list[str],
          escalation_type: str = "release_hold") -> None:
    """One card for this job: the one before on this VM replaced (closed in the same write). The door's
    card (LEV3, `lift_door_open`) holds nothing approvable: `review_door`."""
    from glorfindel import escalations, restore_plan
    esc = restore_plan.card_of(resource_id) or {}
    replaced = {e["id"]: "Replaced: the watch read the recovery on Azure again." for e in _mine(resource_id)}
    escalations.record(
        signal_id=f"{_card_id(vm, resource_id)}-{job}-{kind}"[:200], resource_id=resource_id,
        action="review_door" if escalation_type == "lift_door_open" else "review_recovery",
        escalation_type=escalation_type, reason=reason,
        suggested_steps=steps, replaces=replaced,
        source=str(esc.get("source") or ""), exercise_run=str(esc.get("exercise_run") or ""))


def rejudge(signal_id: str, door_reopened: bool = False) -> bool:
    """Tour 3: a lift held at its gesture — the job's emission forgotten, so the watch judges it anew at its
    next pass (a hold cleared, the door closed again: the rule applies). `door_reopened` (tour 4, Codex T3-6):
    the gesture read the door open again — seen open, its wait starts over from a new reading closed. Never
    raises. ISO8b (P1): the record unwritable — its lock busy, its file unreadable —, kept to try again at
    the next pass (``_REJUDGE_LATER``), said; False then. ISO8c (P2): the record read strictly — one that does not
    read (a JSON broken, not an object, a mark « acted on » that does not read) is kept too, never « nothing to
    rejudge »; absent, there is nothing to judge again: True."""
    from glorfindel.response.state import _atomic_write_text
    if not signal_id:
        return True
    try:
        with _locked():
            data = _load(strict=True)          # ISO8c (P2): never {} for a record that does not read
            changed = False
            for rec in data.values():
                if isinstance(rec, dict) and rec.get("signal_id") == signal_id:
                    for k in ("emitted", "signal_id", "verdict"):
                        rec.pop(k, None)
                    if door_reopened:
                        rec.update(door_open=True, door_closed_at=None)
                    changed = True
            if changed:
                _atomic_write_text(RECOVERIES_FILE, json.dumps(data, sort_keys=True))
    except (OSError, ValueError) as exc:
        with _REJUDGE_GUARD:
            _REJUDGE_LATER[signal_id] = door_reopened or _REJUDGE_LATER.get(signal_id, False)
        log.warning("recovery of %s not set to be judged again yet (%s): tried again at the next pass",
                    signal_id, exc)
        return False
    with _REJUDGE_GUARD:
        _REJUDGE_LATER.pop(signal_id, None)
    return True


def _rejudge_later() -> None:
    """ISO8b (P1): the ``rejudge`` that could not be written, tried again (the start of each pass)."""
    with _REJUDGE_GUARD:
        later = dict(_REJUDGE_LATER)
    for signal_id, door in later.items():
        rejudge(signal_id, door_reopened=door)


def noted_verdict(signal_id: str) -> dict | None:
    """The verdict the watch noted beside the recovery_complete it emitted (LEV3, §3.3): {"kind", "case",
    "reason", …} — None when none is noted (another's signal, no record). ISO8b (P1): a record that can't be
    read — its lock busy, its `.lock` or its file unreadable — raises (OSError, ValueError), never None."""
    if not signal_id:
        return None
    with _locked():
        data = _load(strict=True)
    for rec in data.values():
        if isinstance(rec, dict) and rec.get("signal_id") == signal_id and isinstance(rec.get("verdict"), dict):
            return rec["verdict"]
    return None


def consumed(signal_id: str) -> str:
    """ISO8 (R-E03): when this recovery_complete was acted on — its lift ran (``consume``) —, "" when never.
    A replay of it (the queue, a file of recovery_signals/ carrying its id) is held by ``recheck``. ISO8b (P1):
    a record that can't be read raises (OSError, ValueError), never "never acted on"."""
    if not signal_id:
        return ""
    with _locked():
        data = _load(strict=True)              # ISO8c (B1): a mark that does not read raises
    for rec in data.values():
        acted = rec.get("consumed") if isinstance(rec, dict) else None
        if isinstance(acted, dict) and signal_id in acted:
            return str(acted[signal_id] or "?")
    return ""


def consume(signal_id: str, now: float | None = None) -> str:
    """ISO8 (R-E03): the recovery_complete marked acted on, at its lift, under the VM's lock — beside the job
    whose verdict it carries, by its id (a new emission of the job, after ``rejudge``, has its own). "" when
    marked now; else why not: none noted for it, already acted on, the record unwritable — the lift held.
    ISO8c (P4, B1): its last read is strict — a record that does not read (its file broken, not an object, a mark
    « acted on » that does not read) says Q17's reason (``unreadable``), never « no recovery noted »: the gesture
    then has the watch judge the job again. ISO8c r1 (1): its lock busy past its wait, or a `.lock` that can't
    be opened, is a record that can't be read too (Q17, as ``noted_verdict`` says it): the same reason. Only the
    write that fails says the mark cannot be written (the gesture rejudges all the same). Never raises."""
    import time
    from glorfindel.response.state import _atomic_write_text
    at = datetime.fromtimestamp(time.time() if now is None else now, tz=timezone.utc).isoformat()
    try:
        with _locked():
            data = _load(strict=True)
            mine = [r for r in data.values() if isinstance(r, dict) and signal_id and r.get("signal_id") == signal_id]
            if not mine:
                return "no recovery noted for this recovery_complete: nothing to mark acted on"
            for rec in data.values():
                acted = rec.get("consumed") if isinstance(rec, dict) else None
                if isinstance(acted, dict) and signal_id in acted:
                    return f"this recovery_complete was already acted on ({str(acted[signal_id])[:40]}): a replay lifts nothing"
            acted = mine[0].get("consumed")
            mine[0]["consumed"] = {**(acted if isinstance(acted, dict) else {}), signal_id: at}
            try:
                _atomic_write_text(RECOVERIES_FILE, json.dumps(data, sort_keys=True))
            except (OSError, ValueError) as exc:
                return (f"the recovery_complete cannot be marked acted on ({str(exc)[:120]}): unmarked, it could "
                        "lift twice")
    except (OSError, ValueError) as exc:     # the lock, the `.lock`, the record: Q17's reason (r1 1)
        return unreadable(exc)
    return ""


def neutralized_by_the_control_plane(obs: dict, job_start: float, trusted: frozenset[str]):
    """(True | False | None, why) — the neutralization as the activity log says it: the last
    SUCCEEDED Run Command on the VM before the job started made by a principal that restores (the
    neutralization), and no Run Command event by anyone else after it — whatever its status: one
    that failed, or stayed Accepted or Started (cut by the deallocation), left its settings in the
    VM model, which a restored disk may replay. One the platform refused (`refused`: `Conflict`,
    `OperationNotAllowed`, the adapter reads it) never reached the guest nor the model: it is none
    (REC1b). False when another's is the last, or came after; None when it can't be told (the log
    unreadable, no principal configured).

    ISO8 (R-E10): tied to the restore's own operation, as the log can tie it — `glorfindel restore`
    runs the harmless command, then deallocates the VM, then the vault restores (restore.py; the bench
    of 09/11: the deallocation 3 s after). The command counts only when the SAME principal's
    deallocation of the VM (`deallocations`, the same read of the log) follows it within
    DEALLOCATE_AFTER_S, before the job: a diagnostic of that identity, hours before a restore run
    elsewhere, is none. And any Run Command after it — of that identity too — is a call not attested:
    judged again, never a neutralization. The command's body is not in the log, nor any id shared with
    the vault's job: the tie is the sequence, not an operation id (registre-isolation.md, R-E10)."""
    if obs.get("run_commands_error"):
        return None, str(obs["run_commands_error"])
    if not trusted:
        return None, "GLORFINDEL_RESTORE_PRINCIPALS empty: who ran the last Run Command is compared with nothing"
    runs = [r for r in obs.get("run_commands") or [] if _epoch(r.get("at")) is not None]
    runs = [r for r in runs if r.get("refused") is not True]   # refused: never reached the guest (REC1b)
    done = [r for r in runs if str(r.get("status") or "Succeeded") == "Succeeded"]
    before = [r for r in done if _epoch(r["at"]) < job_start]

    def ours(r) -> bool:
        return bool(set(r.get("callers") or []) & trusted)
    if not before:
        return False, "no successful Run Command on the VM between the isolation and the restore: nothing was neutralized"
    if not ours(before[-1]):
        who = _outside(", ".join(before[-1].get("callers") or []) or "?")
        hint = (" (GLORFINDEL_RESTORE_PRINCIPALS names the appId of its application: put its object id there)"
                if set(before[-1].get("apps") or []) & trusted else "")
        return False, (f"the last Run Command before the restore comes from {who[:80]}, not from a principal "
                       f"that restores{hint}")
    neutralized_at = _epoch(before[-1]["at"])
    other = next((r for r in runs if _epoch(r["at"]) > neutralized_at and not ours(r)), None)
    if other is not None:
        return False, (f"a Run Command by {_outside(', '.join(other.get('callers') or ['?']))[:80]} "
                       f"({_outside(other.get('status') or '?')}) after the neutralization")
    again = next((r for r in runs if _epoch(r["at"]) > neutralized_at), None)
    if again is not None:            # ISO8 (R-E10): a later call of the identity that restores, not attested
        return False, (f"a Run Command by {_outside(', '.join(again.get('callers') or ['?']))[:80]} "
                       f"({_outside(again.get('status') or '?')}) after the neutralization, by a principal that "
                       "restores: not attested, judged again")
    who = set(before[-1].get("callers") or []) & trusted
    deallocations = [d for d in obs.get("deallocations") or [] if isinstance(d, dict)]
    tied, whys = _deallocation_tied(deallocations, who, neutralized_at, job_start)
    if not tied:
        return False, (f"the last Run Command before the restore ({_outside(before[-1].get('at') or '?')[:25]}) is "
                       "not followed by the same principal's deallocation of the VM, as a restore runs it: "
                       "not the restore's neutralization (a diagnostic, another command)"
                       + (f" — {'; '.join(whys)[:400]}" if whys else ""))
    return True, ""


def _fold_status(status) -> str:
    return " ".join(str(status or "").split()).lower()


def _outside(value) -> str:
    """ISO8c (P9): a field of the activity log (a caller, an operation id, a status, a date) as a stored reason
    carries it — on one line, its control characters shown, never obeyed (``terminal.one_line``): the card,
    the log and the console read it as text."""
    from glorfindel.terminal import one_line
    return one_line(value)


def _deallocation_tied(deallocations: list[dict], who: set[str], neutralized_at: float,
                       job_start: float) -> tuple[bool, list[str]]:
    """ISO8b (Q19; B1a, B1b, B2 of the review after ISO8): a deallocation ties the command to the restore by
    its whole OPERATION, its events grouped by `operationId` — none (no id): it ties nothing. Of the
    principal that neutralized (one of its events), and of it ALONE (r1, 2: ARM writes one requester per
    operation — one whose events name another caller, a non-empty one, is not the restore's: the lift waits
    for a human, said); no `Failed` among its events, the status read whatever its case or spaces (r1, 3);
    every status spelt as the bench measured it (MEASURED_DEALLOCATION), else the lift waits for a human
    until it is measured (that operation ties nothing; another of the principal still may); a `Succeeded`
    (an `Accepted` or a `Started` alone is a deallocation not proven done); its FIRST event at or after the
    command's success (a deallocation begun before the command is not the one the restore ran after it),
    each of its events before the job, and an event of the principal ITSELF within DEALLOCATE_AFTER_S of the
    command's success (r1, 2: never an event without a caller). Never a tie on weaker proof than before.
    ISO8c (B2): an event without a readable date is kept by the adapter (`at` "") and ties nothing; each event
    carries its raw requester (`caller`, folded) — used only to untie: an event whose ids (SEC-H) are not the
    principal's but which names a requester is another caller, the operation ties nothing; the principal's
    own event never counts as another by its requester; the proof of the tie stays the ids (SEC-H).
    LEV3c (Q19, the activity log of two restores read on 08/12): the `Succeeded` of a deallocation carries an
    operationId of its own, its `correlationId` the operationId of its `Started` and `Accepted` — grouped by
    operationId, the Succeeded stood alone, its Started out of every condition. An operation with a Succeeded
    is now read with the events of its correlationId (`_whole_operation`): each held to the conditions on all
    its events (the principal's alone, no Failed, a status as measured, at or after the command's success,
    before the job); its Succeeded and the identity's event of the window still read on its own events. A
    condition more, never one less. Its Started and Accepted, so read, are not read alone besides (r1, 2:
    ``_read_whole``) — no false "no Succeeded" on the card.
    (tied, why not, for each operation of the principal) — their outside fields shown, never obeyed (P9)."""
    ops: dict[str, list[dict]] = {}
    for d in deallocations:
        ops.setdefault(str(d.get("op_id") or ""), []).append(d)
    whys: list[str] = []
    whole = _read_whole(ops, who)
    for op, events in ops.items():
        if not any(set(e.get("callers") or []) & who for e in events):
            continue
        alone = events          # LEV3c: its own events — its Succeeded, and the identity's event of the window
        if "Succeeded" in [str(e.get("status") or "") for e in alone]:
            events = [*alone, *_whole_operation(alone, deallocations)]
        elif op in whole:
            continue            # LEV3c, r1 (2): read whole under its Succeeded, its reason said there
        statuses = [str(e.get("status") or "") for e in events]
        times = [_epoch(e.get("at")) for e in events]
        own = [_epoch(e.get("at")) for e in alone if set(e.get("callers") or []) & who]
        named = {str(e.get("caller") or "").strip() for e in events if not set(e.get("callers") or []) & who}
        others = sorted(({str(c) for e in events for c in e.get("callers") or [] if str(c).strip()} | named)
                        - who - {""})
        op = _outside(op)
        odd = sorted({s for s in statuses if s not in MEASURED_DEALLOCATION})
        if not op:
            whys.append("a deallocation of the VM without an operationId: tied to no operation")
        elif "failed" in {_fold_status(s) for s in statuses}:
            whys.append(f"the deallocation {op[:40]} did not succeed (a Failed among its events)")
        elif odd:
            whys.append(f"the deallocation {op[:40]} reads {_outside(', '.join(odd))[:60]!r}, not as the bench "
                        "measured it "
                        "(Started, Accepted, Succeeded): the lift waits for a human until it is measured")
        elif others:
            whys.append(f"the deallocation {op[:40]} names another caller than the identity that restores "
                        f"({_outside(', '.join(others))[:80]}): ARM writes one requester per operation, the lift "
                        "waits for "
                        "a human")
        elif "Succeeded" not in statuses:
            whys.append(f"the deallocation {op[:40]} has no Succeeded ({_outside(', '.join(statuses))[:60]}): not "
                        "proven done")
        elif None in times or min(times) < neutralized_at or max(times) >= job_start:
            whys.append(f"the deallocation {op[:40]} begins before the command's success or ends after the job's "
                        "start")
        elif not any(neutralized_at <= t <= neutralized_at + DEALLOCATE_AFTER_S for t in own):
            whys.append(f"the deallocation {op[:40]} has no event of the identity that restores within "
                        f"{DEALLOCATE_AFTER_S} s after the command's success")
        else:
            return True, []
    return False, whys


def _read_whole(ops: dict[str, list[dict]], who: set[str]) -> set[str]:
    """LEV3c, relecture 1 (2): the operationIds read whole under the Succeeded of another operation of the
    principal — the `corr` of that Succeeded (its Started and Accepted, under A). Read alone besides, such an
    operation would say it has no Succeeded, when its Succeeded is under B: a false reason on the card. Only a
    reason is dropped, never a tie made: an operation without a Succeeded of its own ties nothing."""
    return {str(e.get("corr") or "") for events in ops.values()
            if any(set(e.get("callers") or []) & who for e in events)
            for e in events if str(e.get("status") or "") == "Succeeded"} - {""}


def _whole_operation(events: list[dict], deallocations: list[dict]) -> list[dict]:
    """LEV3c: the deallocation's other events of the same operation — those whose `corr` or `op_id` is one of
    the `corr` of `events` (its Started and Accepted, under the operationId its Succeeded names as its
    correlationId); none without a correlationId."""
    corrs = {str(e.get("corr") or "") for e in events} - {""}
    mine = {id(e) for e in events}
    return [d for d in deallocations if id(d) not in mine
            and (str(d.get("corr") or "") in corrs or str(d.get("op_id") or "") in corrs)]


def _signal(resource_id: str, provider: str, obs: dict, neutralized, now: float) -> dict:
    """The recovery_complete the watch emits: the same fields as `glorfindel restore --wait`
    (cli._build_recovery_signal), `recovery_point_time` written as the workstation writes it —
    vouched for in this process (SEC3)."""
    from glorfindel.actions import _rid_hash
    from glorfindel.signal_origin import vouch
    ts = datetime.fromtimestamp(now, tz=timezone.utc)
    run_id = f"{ts:%Y%m%dT%H%M%SZ}-{_rid_hash(resource_id)}"
    job = obs["job"]
    start, end = _epoch(job.get("start")), _epoch(job.get("end"))
    vectors = [str(v) for v in obs.get("replay_vectors") or []]
    if vectors:
        neutralized = False            # as on the workstation: another script a disk may replay
    point = str((obs.get("point") or {}).get("time") or "")
    try:
        point = str(datetime.fromisoformat(point))    # as restore_from_backup gives it: str(datetime)
    except ValueError:
        pass
    return vouch({
        "signal_id": f"{run_id}_recovery_complete",
        "timestamp": ts.isoformat(),
        "provider": provider,
        "resource_id": resource_id,
        "resource_type": "vm",
        "ttp": "",
        "severity": "low",
        "event": "recovery_complete",
        "raw_signal": {
            "recovery_point_time": point,
            "restore_time_s": int(end - start) if start is not None and end is not None else 0,
            "run_command_neutralized": neutralized,
            **({"replay_vectors": vectors} if vectors else {}),
        },
        "context": {"run_id": run_id},
    })


def _provider(connector) -> str:
    try:
        from glorfindel.providers.interface import capabilities_of
        return capabilities_of(connector).provider or "azure"
    except Exception:
        return "azure"


def recovery_pass(connector, emit, now: float | None = None) -> list[dict]:
    """One pass: each isolation of the state read on Azure; one record per job it said
    something of: {"vm", "job", "outcome": "emitted" | "card" | "wait" | "unreadable", "detail"}.
    `emit` takes the recovery_complete (the watch: its VM's queue). Raises nothing but an OSError
    of a record that could not be written (said by the watch; the next pass tries again)."""
    import time
    from glorfindel.actions import active_isolations
    from glorfindel.config import resolve_backup_vault

    now = time.time() if now is None else now
    report: list[dict] = []
    _rejudge_later()                           # ISO8b (P1): a local write, before any read of Azure
    isolations = active_isolations()
    if not isolations:
        return report                          # a local read: no Azure call when nothing is isolated
    vault, vault_rg, _ = resolve_backup_vault(None)
    if not vault:
        return report
    isolated = {str(i.get("resource_id") or "").rstrip("/").lower() for i in isolations}
    from glorfindel import lift_signals
    lift_signals.forget_others(isolated)       # LEV3: a VM no longer isolated, its detections forgotten
    for iso in isolations:
        try:
            _one(connector, emit, iso, vault, vault_rg, now, report, isolated)
        except NotImplementedError:
            return report                      # the provider can't say: nothing proven
        except OSError:
            raise
        except Exception as exc:               # unreadable here: no proof, no release
            report.append({"vm": iso.get("vm_name", "?"), "job": "", "outcome": "unreadable",
                           "detail": f"recovery unreadable on Azure: {exc}"})
    return report


def _one(connector, emit, iso: dict, vault: str, vault_rg: str, now: float, report: list[dict],
         isolated: set[str]) -> None:
    from glorfindel import restore_plan
    from glorfindel.jobs import restore_in_progress

    rid, vm = str(iso.get("resource_id") or ""), str(iso.get("vm_name") or "")
    isolated_at = _epoch(iso.get("isolated_at"))
    if not rid or isolated_at is None or iso.get("releasing_at"):
        return                                  # a release running: left to it
    if restore_in_progress(rid):
        return                                  # restored from here: its own process releases
    since = datetime.fromtimestamp(isolated_at, tz=timezone.utc).isoformat()
    obs = connector.observed_restore(rid, since, vault=vault, vault_rg=vault_rg)
    if isinstance(obs, dict) and obs.get("ambiguous"):      # tour 4: a job the vault can't date — said, no lift
        if seen(rid, "ambiguous").get("said") != "ambiguous":
            _card(rid, vm, "ambiguous", "ambiguous", f"Restore of {vm} read on Azure: {obs['ambiguous']} — which "
                  "job is the last can't be told: no release.", [
                      "Read the vault's jobs of the VM.", f"If the VM is healthy: glorfindel release {group_and_name(rid)} --yes"])
            _note(rid, "ambiguous", now, isolated, said="ambiguous")
        report.append({"vm": vm, "job": "", "outcome": "card", "detail": obs["ambiguous"]})
        return
    job = obs.get("job") if isinstance(obs, dict) else None
    if not job or not job.get("name"):
        return
    status = str(job.get("status") or "")
    if status.lower() in RUNNING or not job.get("end"):
        return
    name = job["name"]
    done = seen(rid, name)
    if done.get("emitted") or done.get("said") in _TERMINAL:
        return

    def card(kind: str, reason: str, steps: list[str], escalation_type: str = "release_hold") -> None:
        if done.get("said") == kind:
            return
        _card(rid, vm, name, kind, reason, steps, escalation_type)
        _note(rid, name, now, isolated, said=kind)   # after the card: refused, the next pass says it
        report.append({"vm": vm, "job": name, "outcome": "card", "detail": reason})

    head = f"Restore of {vm} read on Azure (job {name}"
    if status.lower() != "completed":
        return card("failed", f"{head}, {status}): it did not succeed. The isolation stays in place, "
                              "no release.",
                    ["Read the job in the vault (portal, `az backup job show`).",
                     f"Run the restore again from the workstation: glorfindel restore {group_and_name(rid)} --before <ISO8601>",
                     "Or keep the isolation and acknowledge this card."])
    point = obs.get("point") or {}
    if not point.get("time"):
        return card("point_unknown",
                    f"{head}, finished): the restored point cannot be read on Azure ({point.get('why') or '?'}). "
                    "Glorfindel cannot say it precedes the incident: no release.",
                    ["Check in the vault the point the job restored.",
                     f"If it precedes the incident and the VM is healthy: glorfindel release {group_and_name(rid)} --yes",
                     "Else, restore an earlier point from the workstation."])
    if not job.get("container_named") and point.get("by") != "id":
        return card("not_this_vm",
                    f"{head}): the job does not name its container, and its point is not designated by its "
                    "identifier — nothing says it is this VM that was restored: no release.",
                    ["Read the job in the vault: which VM did it restore?",
                     f"If it is indeed this one, healthy: glorfindel release {group_and_name(rid)} --yes"])
    start = _epoch(job.get("start"))
    end = _epoch(job.get("end")) or now
    kind = " ".join(str(obs.get("job_type") or "").split()).lower()
    created = _epoch(obs.get("os_disk_created"))
    in_place = kind in IN_PLACE_TYPES and created is not None and start is not None \
        and start < created <= end + DISK_AFTER_END_S
    if not in_place:
        why = (f"its type is “{obs.get('job_type') or 'not said'}”, not “Replace disks”" if kind not in IN_PLACE_TYPES
               else f"the VM's OS disk was not created during the job ({obs.get('os_disk_created') or obs.get('os_disk_why') or '?'})")
        return card("not_in_place",
                    f"{head}, finished): this is not an in-place restore of this VM — {why}. The isolated "
                    "VM was not restored (disks restored, another VM): do not release.",
                    [f"Restore the VM in place from the workstation: glorfindel restore {group_and_name(rid)} --before <ISO8601>",
                     "Or keep the isolation and acknowledge this card."])
    at = _epoch(point["time"])
    first, why = restore_plan.incident_start(rid)
    if first is None or at is None or at >= first:
        # No moment known (a card or a state whose time has no zone, RTZ1): none written in the command.
        when = (datetime.fromtimestamp(first, tz=timezone.utc).isoformat() if first is not None else "<ISO8601>")
        return card("point_after",
                    f"{head}, finished): its restore point ({point['time']}) is not earlier than the "
                    f"start of the incident ({when}: {why}). The restored disk may carry the attack: "
                    "no release.",
                    [f"Restore an earlier point from the workstation: glorfindel restore {group_and_name(rid)} --before {when}",
                     "The watch will read the recovery on Azure again and release the isolation if it is proven."])
    power = str(obs.get("power") or "unknown")
    if power != "running":
        if now - end < start_wait_s():
            report.append({"vm": vm, "job": name, "outcome": "wait", "detail": f"VM {power}"})
            return
        return card("stopped",
                    f"{head}, finished, point {point['time']} earlier than the incident): the VM is not running "
                    f"({power}) {int((now - end) // 60)} min after. No release while it is stopped.",
                    [f"Start the VM: az vm start --ids {rid}",
                     "The watch will then release the isolation (in the modes that allow it), or say so."])
    cp, cp_why = neutralized_by_the_control_plane(obs, start if start is not None else end, restore_principals())
    # The guest's word is information (REC1b): absent, the control plane decides alone; present and
    # contrary to it, the release is held.
    word = obs.get("run_command") or {}
    neutralized = cp
    if cp is True and word.get("neutralized") is False:
        neutralized, cp_why = False, f"the control plane proves the neutralization, the guest says otherwise: {word.get('why') or '?'}"
    from glorfindel import lift_facts
    if neutralized is not True:
        # Case 1 (REC1b): emitted as before, the release precondition holds it and its card says why —
        # never a verdict before the margin either (LEV3, LV1).
        if now - end < lift_facts.log_settle_s(lift_facts.config()[0]):
            report.append({"vm": vm, "job": name, "outcome": "wait", "detail": "delay after the end of the job"})
            return
        verdict = Verdict(HOLD, 1, f"neutralization not proven: {cp_why or '?'}", "release_hold",
                          disks=tuple(((iso.get("disks_at_isolation") or {}).get("ids")) or ()))
        _held_door(connector, iso, rid, name, now, isolated, start, end, point["time"], verdict.reason)
        return _emit(connector, emit, rid, vm, iso, obs, neutralized, cp_why, now, report, isolated, verdict)
    verdict, _read = lift_facts.judge(connector, iso, now=now, job_start=start, job_end=end, point_time=point["time"])
    if isinstance(_read.get("door"), dict):        # LEV5: the door as a human is shown it, and Verify answered
        _note_door(rid, name, now, isolated, _read["door"])
    if verdict.kind == WAIT:
        report.append({"vm": vm, "job": name, "outcome": "wait", "detail": verdict.reason})
        return
    if verdict.kind == HOLD:
        kind = f"lift_{verdict.case}"
        if verdict.case < 5 and done.get("door_closed_at"):
            # Tour 3 (Codex C5): a hold read before the door hides it — its wait never counts a time the
            # door was not read: it starts over from the next reading of the door closed.
            _note(rid, name, now, isolated, door_closed_at=None)
        if verdict.case == 5:
            # Relecture 1 (Codex 11): the door seen open is remembered whatever card comes after it (a hold,
            # lift_human): its wait (§4.6) never vanishes behind another card; open again, it starts over.
            if not done.get("door_open") or done.get("door_closed_at"):
                _note(rid, name, now, isolated, door_open=True, door_closed_at=None)
            # Opus 7: the card written again when what it says changes (a new third party, a new gesture).
            import hashlib
            kind += "-" + hashlib.sha256(verdict.reason.encode()).hexdigest()[:8]
        return card(kind, f"{head}, finished): {verdict.reason}", list(verdict.steps), verdict.card)
    if done.get("door_open"):
        # §4.6: the door read closed after it was seen open — wait lift.settle_s (ARM's propagation), then lift.
        # Tour 4 (Codex T3-6): a new gesture of a third party during the wait starts it over, its rights
        # read absent or not.
        last = max((str(g.get("at") or "") for t in ((_read.get("door") or {}).get("third") or [])
                    for g in t.get("gestures") or []), default="")
        closed = done.get("door_closed_at")
        if not closed or last > str(done.get("door_last_gesture") or ""):
            _note(rid, name, now, isolated, door_closed_at=now, door_last_gesture=last)
            closed = now
        if now - closed < lift_facts.settle_s(lift_facts.config()[0]):
            report.append({"vm": vm, "job": name, "outcome": "wait", "detail": "the door read closed: lift.settle_s"})
            return
    _emit(connector, emit, rid, vm, iso, obs, neutralized, cp_why, now, report, isolated, verdict)


def _held_door(connector, iso: dict, rid: str, job: str, now: float, isolated: set[str], start, end: float,
               point_time: str, why: str) -> None:
    """LEV5c (#1826, Q5 of 07/12): the neutralization not proven (case 1) holds the lift — its verdict the watch's
    own, as before —, and the door is read past it all the same, noted as at any pass (``_note_door``): what the
    console and the bot show of it, and confirm a human's lift with. The rule unreadable here: nothing noted, the
    hold emitted as before (said in the log)."""
    from glorfindel import lift_facts
    try:
        _v, read = lift_facts.judge(connector, iso, now=now, job_start=start, job_end=end, point_time=point_time,
                                    recovery_why=why)
    except Exception as exc:                   # noqa: BLE001 — the hold stands; its door stays as last read
        log.warning("the door of %s not read past its hold (%s)", rid, type(exc).__name__)
        return
    if isinstance(read.get("door"), dict):
        _note_door(rid, job, now, isolated, read["door"])


def _note_door(rid: str, job: str, now: float, isolated: set[str], door: dict) -> None:
    """LEV5: the door read at this pass, noted beside its job (``door_read``: what the console and the bot say
    of it, and confirm a lift with — glorfindel/lift_door.py), and on the VM's cards ``lift_door_open`` when a
    « Verify » waited for it or its verdict changed. Raises OSError (the record), as ``_note``."""
    from glorfindel import escalations, lift_door
    read = lift_door.reading(door, now)
    _note(rid, job, now, isolated, door_read=read)
    try:
        escalations.note_door_read(rid, read)
    except Exception as exc:                   # the reading stays noted beside the job: said in the log
        log.warning("door reading not noted on the cards of %s (%s)", rid, exc)


def _emit(connector, emit, rid: str, vm: str, iso: dict, obs: dict, neutralized, why: str, now: float,
          report: list[dict], isolated: set[str], verdict) -> None:
    """Under the VM's lock, from a fresh read: still isolated — the same isolation, no release
    running — noted with its verdict (LEV3: beside the signal, never in it), then the signal handed
    on. Noted first: a crash in between loses one release (the TTL card says it), never makes two."""
    from glorfindel import escalations
    from glorfindel.actions import _load_isolation_state, _vm_lock

    name = obs["job"]["name"]
    signal = _signal(rid, _provider(connector), obs, neutralized, now)
    incident = {"isolated_at": iso.get("isolated_at", ""), "job": name, "job_end": (obs.get("job") or {}).get("end", ""),
                "job_start": (obs.get("job") or {}).get("start", ""),
                "os_disk_created": str(obs.get("os_disk_created") or ""),    # LEV4 (§6.3): from when a signal counts
                "point": str((obs.get("point") or {}).get("time") or "")}
    try:
        with _vm_lock(vm, timeout=_LOCK_WAIT_S):
            state = _load_isolation_state(rid)
            if not state or state.get("isolated_at") != iso.get("isolated_at") or state.get("releasing_at"):
                return                          # released, isolated again, or a release running
            _note(rid, name, now, isolated, emitted=datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
                  signal_id=signal["signal_id"], verdict={**verdict.as_dict(), "incident": incident,
                                                          "resource_id": rid,    # tied to the VM, its isolation, its job
                                                          "noted_at": datetime.fromtimestamp(now, tz=timezone.utc).isoformat()})
    except TimeoutError:                        # a write is running on this VM: next pass, said (ISO8b, P1)
        report.append({"vm": vm, "job": name, "outcome": "unreadable",
                       "detail": "the VM's lock or the recoveries' record is held by another write: the "
                                 "recovery_complete is emitted at a next pass"})
        return
    for e in _mine(rid):
        try:
            escalations.resolve(e["id"], "The recovery is proven on Azure: recovery_complete emitted.")
        except Exception as exc:               # the card stays: said in the log, never blocks
            log.warning("recovery card %s not closed (%s)", e.get("id"), exc)
    emit(signal)
    report.append({"vm": vm, "job": name, "outcome": "emitted",
                   "detail": f"recovery_complete {signal['signal_id']} — verdict {verdict.kind} (case {verdict.case})"
                             + (f" — neutralization: {neutralized} ({why})" if neutralized is not True and why else "")})
