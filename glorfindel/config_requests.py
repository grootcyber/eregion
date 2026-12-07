"""CFG5 (#1319): the watch applies a request of the configuration the queue verified
(eregion_core/action_queue.py, ``verify_config_request``; glorfindel/queue_watch.py picks it up, last in its
wait list, after what contains and what lifts) — docs/design/configuration-console.md §4.

In order, nothing written before the last step:

1. **The base**: the file must still have the digest the console read — else ``config_changed``: the console
   reads it again and shows the diff again. Read again under the file's lock by the write itself.
2. **The operation** applied to the text (glorfindel/config_edit.py: its exact fields, an exact name, the
   strict reading of the file and of the result) — refused: ``config_refused``, or the gesture's reason.
3. **Its class**, computed here from the two texts (glorfindel/config_class.py), never read in the request.
   **L2: until CFG6, a change that relaxes something other than a mode is refused** (``confirmation_missing``):
   its confirmation, its delay and its announcement are CFG6's. The mode bolder passes: the console showed the
   readiness first (L6), and the watch's gate holds the VM in human_only until it is ready.
4. **The write**, by the same code as the CLI (``edit_config``: the lock, the round trip, the atomic or in-place
   write), its line in the history with the request's author and id.
5. **The applied configuration** (glorfindel/config_applied.py, ``reconcile``): the objects this request
   touches confirmed by it — the RulePoller reloads its exclusions and ``expected_sudo`` without a restart.
6. **To human_only en masse over time** (Jonathan, 24/11): five VMs or more turned human_only by the console
   within ten minutes, over several requests, said loud (``loud``) — the banner and Discord are CFG6's.
7. **The readiness (L6), noted by the watch** (FS1f, #1600): the reserves the operator was shown and accepted
   travel in the request (``acknowledged``, on a ``set_mode`` to non_disruptive only), checked here and taken off
   before the operation is read; the mode written, the watch notes them (``readiness.acknowledge``), has its
   next pass check the VM again — its own verdict, never the console's — and closes its card. Back to
   human_only, the reserves are shown again at the next activation (``revoke``). The console no longer writes
   ``readiness.json``.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from eregion_core import action_queue as aq

MODE_OPS = aq.MODE_OPS
# FS1f: the readiness acknowledged, carried by a set_mode to non_disruptive — its exact fields, bounded.
ACK = "acknowledged"
ACK_FIELDS = frozenset({"resource_id", "codes"})
ACK_CODES = 32
_ACK_CODE = re.compile(r"[a-z][a-z0-9_]{0,63}")
# The author of a line: the service the queue verified (its key, its directory), never what the request says
# of itself; of the request, only the human it names (its session, its user, its name).
VIA = {"console": "console-token", "bot": "discord"}
WINDOW = timedelta(minutes=10)
_CODES = {"config_changed": "config_changed", "config_refused": "config_refused", "mismatch": "config_refused",
          "layout": "config_refused", "bad_op": "unknown_op"}


def _refused(exc) -> aq.Refused:
    """An EditRefused as the queue's refusal: its code, or ``guard`` with its words (not found, a pattern…)."""
    code = _CODES.get(getattr(exc, "code", ""), "guard")
    return aq.Refused(code, str(exc)[:600])


def _base_text(cfg_path: Path, base: str) -> str:
    from glorfindel.config import _read_text
    from glorfindel.config_edit import digest
    try:
        text = _read_text(cfg_path) if cfg_path.exists() else ""
    except OSError as exc:
        raise aq.Refused("config_refused", f"glorfindel-config.yaml could not be read ({exc.strerror or exc})") from None
    if digest(text) != base:
        raise aq.Refused("config_changed")
    return text


def _bad_ack(why: str) -> aq.Refused:
    return aq.Refused("config_refused", f"{ACK}: {why}")


def split(req: aq.ConfigRequest) -> tuple[dict, dict | None]:
    """(the operation as glorfindel/config_edit.py reads it, the readiness acknowledged it carries or None) —
    FS1f: ``acknowledged`` on a set_mode to non_disruptive only, exactly ``resource_id`` (this VM's, or "") and
    ``codes`` (its reserves, at most ACK_CODES) — else Refused, nothing written."""
    args = dict(req.args)
    if ACK not in args:
        return {"op": req.op, "args": args}, None
    ack = args.pop(ACK)
    if req.op != "set_mode" or args.get("mode") != "non_disruptive":
        raise _bad_ack("only with set_mode to non_disruptive")
    if not isinstance(ack, dict) or set(ack) != ACK_FIELDS:
        raise _bad_ack("not exactly resource_id, codes")
    codes, rid, vm = ack["codes"], ack["resource_id"], args.get("vm")
    if (not isinstance(codes, list) or len(codes) > ACK_CODES
            or not all(isinstance(c, str) and _ACK_CODE.fullmatch(c) for c in codes)):
        raise _bad_ack(f"codes: at most {ACK_CODES} reserve codes")
    if not isinstance(rid, str) or len(rid) > 512 or not isinstance(vm, str):
        raise _bad_ack("resource_id: a string")
    if rid and (not rid.lower().startswith("/subscriptions/")
                or rid.rstrip("/").rsplit("/", 1)[-1].lower() != vm.lower()):
        raise _bad_ack("resource_id: not this VM's")
    return {"op": req.op, "args": args}, {"resource_id": rid.rstrip("/"), "codes": sorted(set(codes))}


def judge(req: aq.ConfigRequest, cfg_path: Path) -> dict:
    """Steps 1 to 3: the class of what the request asks, from the file it read — or Refused."""
    from glorfindel.config_class import classify
    from glorfindel.config_edit import EditRefused, apply_change
    op, _ = split(req)
    text = _base_text(cfg_path, req.base)
    try:
        new = apply_change(text, op)
        said = classify(text, new)
    except EditRefused as exc:
        raise _refused(exc) from None
    except ValueError as exc:
        raise aq.Refused("config_refused", str(exc)[:600]) from None
    if said["class"] == "relax" and req.op not in MODE_OPS:            # L2, until CFG6
        raise aq.Refused("confirmation_missing", f"{aq.REFUSALS['confirmation_missing']} — "
                                                 + "; ".join(said["reasons"])[:400])
    return said


def config_path() -> Path:
    from glorfindel import config
    # FS1f: read at every start of a watch whose queue is on — never an IndexError on an empty list of paths
    return next((p for p in config._DEFAULT_PATHS if p.exists()),
                (config._DEFAULT_PATHS or [Path("glorfindel-config.yaml")])[0])


def writable(cfg_path: Path) -> bool:
    """Can the watch write the file — mounted read-write (the flag's mounts, docker-compose.yml)?"""
    import os
    target = cfg_path if cfg_path.exists() else cfg_path.parent
    return os.access(target, os.W_OK)


def run(req: aq.ConfigRequest, *, cfg_path: Path | None = None, now: datetime | None = None, say=print) -> tuple:
    """(state, result, verification, reason) for the queue's receipt — ``done`` once written and applied.
    Raises Refused for what the queue refuses (its receipt ``refused``, its code)."""
    from glorfindel import config_applied
    from glorfindel.config import edit_config
    from glorfindel.config_edit import EditRefused
    cfg_path = cfg_path or config_path()
    if not writable(cfg_path):
        raise aq.Refused("guard", "the watch cannot write glorfindel-config.yaml (mounted read-only?): "
                                  "EREGION_CONFIG_WATCH_MOUNT=rw, its default since FS1f (docs/operations.md)")
    # An edit from outside since the watch's last pass is said on its own line first, never folded into this one.
    config_applied.reconcile(now, cfg_path, say=say)
    judge(req, cfg_path)
    op, ack = split(req)
    try:
        out = edit_config(cfg_path, op, base=req.base, by=author(req), request=req.id)
    except EditRefused as exc:
        raise _refused(exc) from None
    loud = out.get("loud_said") or window_loud(req, now)
    import yaml
    from glorfindel.config import _read_text
    try:
        fraw = yaml.safe_load(_read_text(cfg_path)) or {}
    except Exception:
        fraw = {}
    state = config_applied.reconcile(now, cfg_path, say=say, op=op, file_after=out["after"],
                                     queue_write=(out["before"], out["after"]))
    held = [h for h in state.get("held", []) if h["unit"] in config_applied.units_of_op(op, fraw)]
    applied = bool(state.get("op_applied")) if state.get("hold") else not held
    result = {"applied": applied, "op": req.op, "before": out["before"], "after": out["after"],
              "class": out["class"], "reasons": out["reasons"][:20], "loud": loud,
              "held": [h["object"] for h in state.get("held", [])][:20]}
    reason = "" if applied else (("written, and held: " + "; ".join(h["object"] for h in held)) if held
                                 else "written; the file changed meanwhile: merged as any change")
    noted = readiness_after(req, ack, cfg_path)
    if noted:
        reason = f"{reason}; {noted}" if reason else noted
    return "done", result, None, reason


def readiness_after(req: aq.ConfigRequest, ack: dict | None, cfg_path: Path | None = None) -> str:
    """Step 7, the mode written: the readiness the watch notes (FS1f) — ``""``, or what it could not note, said
    on the receipt. Never more open: a failure leaves the VM held in human_only by the gate until checked.
    ACK1 r2 (B1): the queue's workers run two requests of one VM at once — the reserves noted only while the
    file still says the VM autonomous, read again under the readiness lock (``acknowledge_while_autonomous``):
    a disarm written meanwhile is never followed by this older acknowledgment."""
    from glorfindel import readiness
    vm = str(req.args.get("vm", ""))
    try:
        if req.op == "set_mode" and req.args.get("mode") == "human_only":
            readiness.revoke(vm)                      # a later activation shows the reserves again
            readiness.resolve_card(vm)
        elif ack is not None:
            ref = ack["resource_id"] or vm
            by = author(req)
            if not readiness.acknowledge_while_autonomous(ref, ack["codes"], f"{by['via']}:{by['session']}",
                                                          cfg_path or config_path()):
                return readiness.PUT_BACK
            readiness.check_again(ref)                # the watch's own verdict, never the console's
            readiness.resolve_card(ref)
    except Exception as exc:                          # never the path on the receipt: its reason alone (r1)
        why = getattr(exc, "strerror", None) or type(exc).__name__
        return (f"the readiness could not be noted ({str(why)[:80]}) — the VM stays in human_only until the watch "
                "checks it again")
    return ""


def author(req: aq.ConfigRequest) -> dict:
    """``by`` as the history writes it: ``via`` from the service verified, the rest from the request."""
    said = req.by if isinstance(req.by, dict) else {}
    return {"via": VIA[req.service], **{k: str(said.get(k, ""))[:80] for k in ("user", "name", "session")}}


def window_loud(req: aq.ConfigRequest, now: datetime | None = None) -> str | None:
    """Q11 over time (Jonathan, 24/11; CFG4b): the VMs the console turned human_only within WINDOW, over its
    requests — MASS_VMS or more, said loud. Counted from the history, by name."""
    from glorfindel import config_history
    from glorfindel.config_class import MASS_VMS
    if req.op != "set_mode" or req.args.get("mode") != "human_only":
        return None
    now = now or datetime.now(timezone.utc)
    names = set()
    try:
        lines = config_history.read(limit=400)
    except OSError as exc:                       # the change is written: its count said loud, never a failure (HST2)
        return (f"the history could not be read ({config_history.unreadable_why(exc)}): the VMs turned human_only within "
                f"{int(WINDOW.total_seconds() // 60)} minutes not counted")
    for item in lines:
        if (item.get("by") or {}).get("via") != VIA["console"] or not item.get("request") or item.get("op") != "set_mode":
            continue
        if (item.get("args") or {}).get("mode") != "human_only" or item.get("class") != "tighten":
            continue
        try:
            at = datetime.fromisoformat(str(item.get("at")))
        except ValueError:
            continue
        if at.tzinfo is not None and now - at <= WINDOW:
            names.add(str((item.get("args") or {}).get("vm", "")).lower())
    if len(names) >= MASS_VMS:
        return f"response disarmed on {len(names)} VMs within {int(WINDOW.total_seconds() // 60)} minutes"
    return None
