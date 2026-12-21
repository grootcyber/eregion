"""FS1b (#563, docs/design/file-actions-signee.md §2.5–§2.13): the watch picks the signed action
queue up — on by default since FSD1 (#1597), like the console and the bot that deposit in it
(eregion_core/action_queue.py, ``enabled``): ``EREGION_ACTION_QUEUE=0`` alone, no queue is read.

**Its own thread** (``start``): every second, ``runs/console/queue/`` and ``runs/bot/queue/`` are
read (each a writer's directory, read-only to the watch, SEC18), a bounded number of files per poll.
Never the watch's loop, never its heartbeat: a request in flight runs in a worker of its own (at most
``IN_FLIGHT``), under the VM's lock (``_vm_lock``), never cut midway. SEC-B: judging never waits for
a worker — an accepted request waits in a bounded wait list (``BACKLOG``), a containment before a
lift; full, ``busy``; its life ended before its turn, ``no_slot``.

**Each request, from the cheapest to the dearest, no call to the cloud before the execution**:
- its name is its nonce (``<id>.json``), else it is passed over and said once;
- a receipt ``received`` first — the watch never judges a request twice: a stop between its claim
  and its end leaves that receipt, and the next start says it ``failed`` (interrupted), never runs
  it again (``recover``);
- §2.8, steps 1 to 9 — read bounded, the form, the signature by the key pinned for this directory,
  the service, the time, the rate (before the register: a service's claims are bounded), the nonce
  claimed in a register written durably, the verb (``action_queue.verify_request``);
- step 10, the attachment: a card's proposal this watch signed and that is not consumed
  (``action_queue.proposal_refusal``), or what the watch holds for a verb without a card;
- step 11, the guards of the gesture, replayed — the console's own (glorfindel/approval.py): the
  approval in one click, its age read from the proposal's signed ``issued_at``, an address and a
  reach, the VM in the watch's perimeter, the block of this IP on this VM, the bot's human;
- step 12, the posture: a read-only watch refuses;
- the receipt ``accepted``, the request in the wait list; its turn come, its proposal consumed, written
  durably, before the execution — one proposal, one execution;
- ``done`` or ``failed`` — or ``refused`` at the first step that refuses, its code and its reason.

SEC-B: once attached, the request runs on the target and the address of the proposal the watch
signed (``_signed_target``), never its own spelling of them.

**What it writes**: its receipts and its status, in its own directory (``runs/glorfindel/queue/``),
signed by its key under ``eregion.action-queue/1`` (``kind`` signed: a receipt never reads as a
proposal). A refusal of ``action_queue.CRITICAL`` makes a critical card — decided by the code, never
by a model, no action, at most one per service and per hour; a register that cannot be kept, a
card too (not critical). Each refusal is counted in the status.

**What runs**: the watch's own functions — the connector's writes, the CLI's lifts
(glorfindel/gestures.py), the check after (``approval.verify_approved``) and a ``verification_failed``
card when it is not ``True``, the card settled. The guards of the model (the confidence gate, the
mode) are not replayed: a human's approval is what they wait for.
"""
from __future__ import annotations

import collections
import dataclasses
import itertools
import json
import os
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from eregion_core import action_queue as aq
from eregion_core import state_queue as sq
from eregion_core import channel_reader

POLL_S = 1.0
PER_POLL = 16                 # requests judged per service and per poll
SCAN_MAX = 512                # entries of a queue's directory looked at per poll
IN_FLIGHT = 4                 # requests executing at once (each under its VM's lock)
# SEC-B (audit du 06/11, V-09): the requests accepted that wait for an execution, at most — past it, a
# request is refused at once (``busy``), never left to expire in silence.
BACKLOG = 32
# What contains runs before what lifts: an isolation, a block, its promotion and a snapshot before a
# release, a reset or an unblock (SEC-B: the wait list is in this order, then the order of arrival).
CONTAIN = frozenset({"isolate_vm", "block_ip", "promote_block", "snapshot", "hold_lift"})   # LEV3: a hold first
RECEIPT_KEEP_S = 2 * 3600     # a receipt kept while its request may still be there (an hour)
CRITICAL_EVERY_S = 3600       # at most one critical card per service and per hour
STATUS_EVERY_S = 10
RESULT_BYTES = 16 * 1024
# The verbs that need a card, and the verbs a card may be named for without (§2.2).
CARD_ONLY = frozenset({"isolate_vm", "block_ip"})
# A verb's action, as the connector, the cards and the feed name it.
ACTION_OF_VERB = {"isolate_vm": "isolate_vm", "block_ip": "block_suspicious_ip", "snapshot": "snapshot",
                  "release_isolation": "release_isolation", "reset": "reset", "unblock_ip": "unblock_ip",
                  "promote_block": "block_suspicious_ip", "hold_lift": "hold_lift", "clear_lift_hold": "clear_lift_hold"}


def _iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _plain(value, limit: int = RESULT_BYTES):
    """What the connector returned, as JSON (a date said as text), bounded: a receipt is read by
    the console within its limit, and signed whole."""
    try:
        text = json.dumps(value, default=str, sort_keys=True)
    except (TypeError, ValueError, RecursionError):
        return {"unreadable": True}
    if len(text) > limit:
        status = value.get("status") if isinstance(value, dict) else None
        return {"truncated": True, "status": str(status)[:80] if status is not None else None}
    return json.loads(text)


# LEV5 r1 (Codex 9): how a request of the queue confirms a lift whose door reads open or unreadable.
DOOR_HOW = ("the request must carry that very state, the door read (the console's 'Lift into probation'); "
            "a request without it, or with another, never lifts")


def _door_gate(req, lift: dict) -> dict:
    """LEV5 r1 (Codex 9, by no path): a lift asked through the queue (release, reset) — after its plan, the door
    read at the gesture, else as the server reads it (``human_lift.door_refused``, the CLI's own function); open
    or unreadable and the signed request not carrying that very state: refused (``guard``), the reason in the
    receipt, nothing lifted. The lift otherwise, unchanged."""
    from glorfindel.human_lift import door_refused
    why = door_refused(lift, getattr(req, "door", "") or None, req.resource_id, how=DOOR_HOW)
    if why:
        raise aq.Refused("guard", why)
    return lift


def _one_slash_off(req: aq.Request) -> aq.Request:
    """ISO23d (B2): `…/web/` is web's id — the lift reads the VM, its plan and its probation under the id its state
    keeps, never « virtualMachines/ » (a 404: a VM there read deleted, or its ports read unreadable)."""
    rid = req.resource_id or ""
    return dataclasses.replace(req, resource_id=rid[:-1]) if rid.startswith("/") and rid.endswith("/") else req


def _vm(resource_id: str) -> str:
    return (resource_id or "").rstrip("/").rsplit("/", 1)[-1]


def _priority(verb: str) -> int:
    """0 for what contains, 1 for what lifts: a lift never passes before a containment. CFG5: 2 for a request
    of the configuration — last, after everything else: a burst of changes never delays an isolation."""
    if verb == aq.KIND_CONFIG:
        return 2
    return 0 if verb in CONTAIN else 1


def _signed_target(req: aq.Request, proposal) -> aq.Request:
    """SEC-B (audit du 06/11, V-08): the request as it runs — the target and the address of the
    proposal the watch signed, never the request's own spelling of them. The guards, the VM's lock,
    the connector and the receipt all read these."""
    if not isinstance(proposal, dict):
        return req
    return dataclasses.replace(req, resource_id=proposal["resource_id"], ip=proposal["ip"] or req.ip)


# ── The guards of a gesture, step 11 (POL1: their order is the table's, glorfindel/guards.py, GESTURE) ──
# Each says why it refuses, or None; `ctx` gathers what the execution reads (the address, the vault).

def _perimeter(rid: str, vm: str) -> str | None:
    from glorfindel import approval
    if not approval.in_perimeter(rid):
        return f"{vm[:64]!r} is not a VM in the watch scope"
    return None


def _one_click(req: aq.Request, card, proposal, vm: str, now: datetime) -> str | None:
    from glorfindel import approval
    if card is not None and req.verb != "reset":
        return approval.approval_refusal(card, vm, dated=proposal["issued_at"], now=now)
    return None


def _bot_human(req: aq.Request, environ) -> str | None:
    from glorfindel import approval
    if req.service == "bot":
        return approval.discord_refusal(req.by, environ)
    return None


def _address(req: aq.Request, proposal, ctx: dict) -> str | None:
    from glorfindel import approval
    if req.verb == "block_ip":
        ip = proposal["ip"] or req.ip
        if not ip:
            return "the card has no address: specify ip"
        ip, why = approval.address_refusal(ip)
        if why:
            return why
        ctx.update(ip=ip, scope=req.scope, port=proposal["port"])
    return None


def _scope(req: aq.Request) -> str | None:
    from glorfindel import approval
    if req.verb == "block_ip":
        return approval.scope_refusal(req.scope)
    return None


def _vault(req: aq.Request, ctx: dict) -> str | None:
    if req.verb == "snapshot":
        from glorfindel.config import NO_VAULT_MSG, resolve_backup_vault
        vault, vault_rg, _ = resolve_backup_vault()
        if not vault:
            return NO_VAULT_MSG
        ctx.update(vault=vault, vault_rg=vault_rg)
    return None


def _promotion(req: aq.Request, ctx: dict) -> str | None:
    if req.verb == "promote_block":
        if req.scope not in ("", "vm"):
            return f"promotion requires a VM block (scope vm), got {req.scope[:20]!r}"
        if ctx["scoped"] is False:
            return f"{ctx['ip']} is already blocked across the subnet"
    return None


class _Guard(Exception):
    """A guard of the gesture refuses (§2.9) — said as ``guard``, with its reason."""


class QueueWatch:
    """The watch's side of the queue. ``poll`` judges what is waiting (the tests call it; ``start``
    runs it every POLL_S in a thread of its own). ``inline``: a request accepted runs in the poll
    itself (the tests), else in a worker of its own."""

    def __init__(self, signer, connector, *, root=None, pins: dict | None = None, pin_errors=(),
                 seen=None, consumed=None, rate=None, read_only: bool | None = None, say=print,
                 environ=None, inline: bool = False, clock=None, state_rate=None):
        self.signer = signer
        self.connector = connector
        self.root = root
        if pins is None:
            pins, pin_errors = aq.pinned_keys()
        self.pins = dict(pins)
        self.pin_errors = list(pin_errors)
        self.seen = seen if seen is not None else aq.SeenFile()
        self.consumed = consumed if consumed is not None else aq.ConsumedFile()
        self.rate = rate if rate is not None else aq.Rate()
        # FS1i r1: the local state's requests counted apart — a batch of verdicts never takes the actions' budget.
        self.state_rate = state_rate if state_rate is not None else sq.rate()
        if read_only is None:
            read_only = bool(getattr(connector, "read_only", False))
        self.read_only = read_only
        self.say = say
        self.environ = os.environ if environ is None else environ
        self.inline = inline
        self.since = datetime.now(timezone.utc)
        self.refused: collections.Counter = collections.Counter()
        self._critical_at: dict[str, float] = {}
        self._judged: dict[tuple[str, str], float] = {}
        self._said: set[tuple[str, str, int]] = set()
        self._lock = threading.Lock()
        # SEC-B (audit du 06/11, V-09): the wait list — explicit, bounded (BACKLOG), in priority
        # (``_priority``, then arrival); IN_FLIGHT workers take from it. Judging never waits for one.
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._backlog: queue.PriorityQueue = queue.PriorityQueue()
        self._arrival = itertools.count()
        self._running = 0
        self._workers: list[threading.Thread] = []
        self._last_status = 0.0
        self._hold = None               # the lock of one watch per HOME (``start``)

    # ── The receipts ─────────────────────────────────────────────────────────────────

    def _receipt(self, service: str, request_id: str, state: str, *, request: aq.Request | None = None,
                 code: str = "", reason: str = "", result=None, verification=None, now=None) -> dict:
        body = {
            "request": request_id, "service": service,
            "verb": request.verb if request else "", "resource_id": request.resource_id if request else "",
            "ip": request.ip if request else "", "scope": request.scope if request else "",
            "card": request.card_id if request else None,
            "state": state, "code": code, "reason": str(reason)[:1000],
            "result": _plain(result) if result is not None else None,
            "verification": _plain(verification) if verification is not None else None,
            "at": _iso(now or datetime.now(timezone.utc)),
        }
        if isinstance(request, aq.ConfigRequest):        # CFG5: what it asked of the configuration
            body["config"] = {"op": request.op, "args": _plain(request.args, 2048), "base": request.base}
        if isinstance(request, sq.StateRequest):         # FS1i: what it asked of the local state
            body["state_op"] = {"op": request.op, "args": _plain(request.args, 2048)}
        doc = aq.sign_watch("receipt", body, self.signer)
        path = aq.receipt_path(service, request_id, self.root)
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        channel_reader.write_file(path, json.dumps(doc, sort_keys=True), mode=0o644)
        return doc

    def recover(self, now: datetime | None = None) -> int:
        """At the start: a receipt still ``received`` or ``accepted`` was cut by a stop of the watch —
        between its claim and its end. Said ``failed``, never run again: the VM's state is to be
        checked, and the request asked again. How many."""
        now = now or datetime.now(timezone.utc)
        n = 0
        try:
            entries = list(os.scandir(aq.receipts_dir(self.root)))
        except OSError:
            return 0
        for e in entries:
            name = e.name
            if not name.endswith(".json") or "-" not in name:
                continue
            service, _, rest = name.partition("-")
            request_id = rest[:-5]
            if service not in aq.SERVICES:
                continue
            doc = aq.read_receipt(service, request_id, root=self.root)
            if doc is None or doc["state"] not in ("received", "accepted"):
                continue
            req = _Said(doc)
            self._receipt(service, request_id, "failed", request=req, code="interrupted",
                          reason=("the watch stopped while it judged or ran this request: nothing is run "
                                  "again — check the VM's state, then ask again"), now=now)
            n += 1
        return n

    # ── One poll ─────────────────────────────────────────────────────────────────────

    def _waiting(self, service: str) -> list[Path]:
        """The requests of this service not judged yet, oldest first — at most PER_POLL, among
        SCAN_MAX entries; a name that is not a nonce passed over and said once."""
        directory = aq.request_dir(service, self.root)
        found = []
        try:
            with os.scandir(directory) as it:
                for i, e in enumerate(it):
                    if i >= SCAN_MAX:
                        break
                    if e.name.startswith(".") or not e.name.endswith(".json"):
                        continue
                    stem = e.name[:-5]
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if not aq._ID.fullmatch(stem):
                        key = (service, e.name, st.st_mtime_ns)
                        if key not in self._said:
                            self._said.add(key)
                            with self._lock:
                                self.refused["malformed"] += 1
                            self.say(f"Action queue: {service}/queue/{e.name[:60]!r} is not a request "
                                     "(its name differs from its nonce): never read")
                        continue
                    if (service, stem) in self._judged:
                        continue
                    if aq.receipt_path(service, stem, self.root).exists():
                        self._judged[(service, stem)] = time.time()
                        continue
                    found.append((st.st_mtime_ns, e.name, Path(e.path)))
        except OSError:
            return []
        return [p for _, _, p in sorted(found)[:PER_POLL]]

    def poll(self, now: datetime | None = None) -> list[dict]:
        """Judge what waits in each service's queue; the receipts written now (accepted ones run:
        inline, or in a worker). Never raises."""
        out = []
        for service in aq.SERVICES:
            for path in self._waiting(service):
                try:
                    out.append(self.judge(service, path, now or datetime.now(timezone.utc)))
                except Exception as exc:   # a request never stops the queue
                    self.say(f"Action queue: {service}/{path.name} — error {type(exc).__name__}: {exc}")
        try:
            self.status(now or datetime.now(timezone.utc))
        except Exception as exc:
            self.say(f"Action queue: status write failed ({exc})")
        return out

    def judge(self, service: str, path: Path, now: datetime) -> dict:
        request_id = path.name[:-5]
        self._judged[(service, request_id)] = time.time()
        self._receipt(service, request_id, "received", now=now)
        req = None
        try:
            try:
                data = aq.read_request(path)
            except FileNotFoundError:
                raise aq.Refused("malformed", "gone before it was read") from None
            if aq.kind_of(data) == aq.KIND_CONFIG:              # CFG5: a request of the configuration
                return self._judge_config(service, request_id, data, now)
            if aq.kind_of(data) == aq.KIND_STATE:               # FS1i: a request of the local state
                return self._judge_state(service, request_id, data, now)
            req = aq.verify_request(data, service=service, pins=self.pins, now=now, seen=self.seen, rate=self.rate)
            if req.id != request_id:
                raise aq.Refused("malformed", "its name is not its nonce")
            card, proposal = self._attach(req)
            req = _signed_target(req, proposal)                  # SEC-B: what runs is what was signed
            ctx = self._guards(req, card, proposal, now)
            if self.read_only:                                   # 12. the posture
                raise aq.Refused("read_only")
            if not self.inline and self._backlog.qsize() >= BACKLOG:
                raise aq.Refused("busy", f"{IN_FLIGHT} executions running and {BACKLOG} waiting: nothing is "
                                         "run — ask again in a moment")
        except aq.Refused as r:
            return self._refuse(service, request_id, req, r, now)
        except _Guard as g:
            return self._refuse(service, request_id, req, aq.Refused("guard", str(g)), now)
        accepted = self._receipt(service, request_id, "accepted", request=req, now=now)
        self.say(f"action queue: the {service} asks {req.verb} on {_vm(req.resource_id)} — accepted")
        item = (service, req, card, proposal, ctx)
        if self.inline:
            return self._take(item, now)
        self._backlog.put_nowait((_priority(req.verb), next(self._arrival), item))
        self._serve()
        return accepted

    # ── The wait list, its workers (SEC-B) ───────────────────────────────────────────

    def _serve(self) -> None:
        """The workers, started at the first request accepted — IN_FLIGHT of them, each taking the
        first of the wait list in turn."""
        with self._lock:
            self._workers = [t for t in self._workers if t.is_alive()]
            while len(self._workers) < IN_FLIGHT:
                t = threading.Thread(target=self._work, daemon=True, name=f"queue-run-{len(self._workers)}")
                self._workers.append(t)
                t.start()

    def stop(self) -> None:
        """The workers stopped once the wait list ahead of them is done (the tests)."""
        with self._lock:
            workers = list(self._workers)
        for _ in workers:
            self._backlog.put((3, next(self._arrival), None))

    def _work(self) -> None:
        while True:
            _, _, item = self._backlog.get()
            if item is None:
                self._backlog.task_done()
                return
            with self._lock:
                self._running += 1
            try:
                self._take(item)
            except Exception as exc:            # a worker never dies on one request
                self.say(f"Action queue: execution failed — {type(exc).__name__}: {exc}")
            finally:
                with self._lock:
                    self._running -= 1
                self._backlog.task_done()

    def busy(self) -> dict:
        """What the watch's executions hold now: running, and waiting."""
        with self._lock:
            return {"running": self._running, "waiting": self._backlog.qsize()}

    def _take(self, item, now: datetime | None = None) -> dict:
        """A request accepted, its turn come (``now``: the worker's clock; inline, the poll's): refused
        when its life ended while it waited (said, never run late: ``no_slot``); else its proposal
        consumed — one proposal, one execution — then run."""
        service, req, card, proposal, ctx = item
        now = now or self.clock()
        if isinstance(req, aq.ConfigRequest):
            return self._run_config(service, req, now)
        try:
            if now >= req.expires_at:
                raise aq.Refused("no_slot", f"{aq.REFUSALS['no_slot']} (waited past its end of life, "
                                            f"{(now - req.expires_at).total_seconds():.0f} s ago)")
            if proposal is not None:
                try:
                    fresh = self.consumed.consume(req.proposal, req.card_id, now)
                except (OSError, ValueError) as e:
                    raise aq.Refused("seen_store_unavailable", f"{aq.REFUSALS['seen_store_unavailable']} "
                                                               f"({str(e)[:120]})") from None
                if not fresh:
                    raise aq.Refused("proposal_consumed")
        except aq.Refused as r:
            return self._refuse(service, req.id, req, r, now)
        return self._run(service, req, card, ctx)

    def _refuse(self, service: str, request_id: str, req, refused: aq.Refused, now: datetime) -> dict:
        with self._lock:              # the relève and the workers both refuse: never a count lost
            self.refused[refused.code] += 1
        self.say(f"Action queue: {service} {request_id[:8]} refused — {refused.code}: {refused.reason}")
        if refused.critical or refused.code == "seen_store_unavailable":
            self._card(service, refused, now)
        return self._receipt(service, request_id, "refused", request=req, code=refused.code,
                             reason=refused.reason, now=now)

    def _card(self, service: str, refused: aq.Refused, now: datetime) -> None:
        """A card decided by the code (§2.11): no model, no action — at most one per service and per
        hour."""
        critical = refused.critical
        key = f"{service}:{'critical' if critical else 'register'}"
        at = time.time()
        with self._lock:
            if at - self._critical_at.get(key, -CRITICAL_EVERY_S) < CRITICAL_EVERY_S:
                return
            self._critical_at[key] = at
        try:
            from glorfindel import escalations
            if critical:
                reason = (f"Action queue for {service}: request refused ({refused.code} — "
                          f"{refused.reason[:300]}). Someone else is writing to this service's queue or replaying "
                          f"a request: inspect the host (who writes to runs/{service}/queue/), the pinned key "
                          "(EREGION_QUEUE_KEYS) and the service key. No action is taken.")
                etype, severity = "queue_tampered", "critical"
            else:
                reason = (f"Action queue: the watch ledger cannot be read or written "
                          f"({refused.reason[:300]}) — requests are suspended until the ledger is available "
                          "(~/.eregion/watch-queue/).")
                etype, severity = "queue_unavailable", "high"
            escalations.record(signal_id=f"queue-{service}-{refused.code}", resource_id=f"~/runs/{service}/queue",
                               action="none", escalation_type=etype, reason=reason, severity=severity,
                               source="real")
        except Exception as exc:
            self.say(f"Action queue: card write failed ({exc})")

    # ── CFG5: a request of the configuration (glorfindel/config_requests.py) ─────────

    def _judge_config(self, service: str, request_id: str, data: bytes, now: datetime) -> dict:
        """§2.8 for a request of the configuration (aq.verify_config_request), then what the watch refuses before
        the wait list: an operation the watch does not take here (the mode always, FS1f; the rest behind
        EREGION_CONFIG_QUEUE), a watch read-only, a wait list full. Accepted: last in the wait list (``_priority``)."""
        req = None
        try:
            req = aq.verify_config_request(data, service=service, pins=self.pins, now=now, seen=self.seen,
                                           rate=self.rate)
            if request_id != req.id:
                raise aq.Refused("malformed", "its name is not its nonce")
            if not aq.config_op_enabled(req.op, self.environ):      # FS1f: the mode always, the rest behind CFG5
                raise aq.Refused("guard", f"the watch does not take {req.op} from the queue "
                                          f"({aq.CONFIG_FLAG_ENV} is not 1)")
            if self.read_only:
                raise aq.Refused("read_only")
            if self._backlog.qsize() >= BACKLOG and not self.inline:
                raise aq.Refused("busy", f"{BACKLOG} requests waiting: nothing is run — ask again in a moment")
        except aq.Refused as r:
            return self._refuse(service, request_id, req, r, now)
        receipt = self._receipt(service, request_id, "accepted", request=req, now=now)
        self.say(f"action queue: the {service} asks {req.op} of the configuration — accepted")
        item = (service, req, None, None, {})
        if self.inline:
            return self._take(item, now)
        self._backlog.put_nowait((_priority(aq.KIND_CONFIG), next(self._arrival), item))
        self._serve()
        return receipt

    def _run_config(self, service: str, req: aq.ConfigRequest, now: datetime) -> dict:
        """Its turn come: refused when its life ended while it waited (``no_slot``), else applied by the watch
        alone — the base, the operation, its class, the write, the history, the applied configuration. Never
        raises."""
        from glorfindel import config_requests
        try:
            if req.expires_at <= now:
                raise aq.Refused("no_slot", f"{aq.REFUSALS['no_slot']} (waited past its end of life)")
            state, result, verification, reason = config_requests.run(req, now=now, say=self.say)
        except aq.Refused as r:
            return self._refuse(service, req.id, req, r, now)
        except Exception as exc:
            state, result, verification, reason = "failed", None, None, f"{type(exc).__name__}: {str(exc)[:300]}"
        self.say(f"action queue: the {service}'s {req.op} → {state}" + (f" ({reason[:200]})" if reason else ""))
        try:
            return self._receipt(service, req.id, state, request=req, result=result, verification=verification,
                                 reason=reason)
        except Exception as exc:
            self.say(f"action queue: receipt {req.id[:8]} not written ({exc})")
            return {}

    # ── FS1i: a request of the local state (glorfindel/state_requests.py) ─────────────

    def _judge_state(self, service: str, request_id: str, data: bytes, now: datetime) -> dict:
        """§2.8 for a request of the local state (eregion_core/state_queue.py), then run at once, in the poll: a
        write of the watch's own store, never on Azure — taken read-only too (the observation's verdicts are its
        point), never through the wait list of the actions. What the store refuses is said (``guard``), its words."""
        from glorfindel import state_requests
        req = None
        try:
            req = sq.verify(data, service=service, pins=self.pins, now=now, seen=self.seen, rate=self.state_rate)
            if request_id != req.id:
                raise aq.Refused("malformed", "its name is not its nonce")
            self._receipt(service, request_id, "accepted", request=req, now=now)
            state, result, reason = state_requests.run(req)
            if state == "refused":
                raise aq.Refused("guard", reason)
        except aq.Refused as r:
            return self._refuse(service, request_id, req, r, now)
        self.say(f"action queue: the {service}'s {req.op} of the local state → {state}"
                 + (f" ({reason[:200]})" if reason else ""))
        return self._receipt(service, request_id, state, request=req, result=result, reason=reason)

    # ── Step 10, the attachment ──────────────────────────────────────────────────────

    def _attach(self, req: aq.Request) -> tuple[dict | None, dict | None]:
        """(the card, its proposal) a request is bound to, or (None, None) for a verb that acts on
        what the watch holds. Raises Refused."""
        if req.card_id is None:
            if req.verb in CARD_ONLY or req.service == "bot":
                raise aq.Refused("proposal_missing", f"{req.verb} goes through its card, and its proposal")
            return None, None
        from glorfindel import escalations
        card = next((e for e in escalations.all_escalations() if e.get("id") == req.card_id), None)
        try:
            consumed = self.consumed.digests()
        except (OSError, ValueError) as e:
            raise aq.Refused("seen_store_unavailable", f"{aq.REFUSALS['seen_store_unavailable']} ({str(e)[:120]})") from None
        aq.proposal_refusal(card, req, watch_public=self.signer.public, consumed=consumed)
        return card, card["proposal"]

    # ── Step 11, the guards of the gesture (glorfindel/approval.py) ──────────────────

    def _guards(self, req: aq.Request, card, proposal, now: datetime) -> dict:
        from glorfindel import approval, guards
        rid, vm = req.resource_id, _vm(req.resource_id)
        ctx: dict = {}
        # Step 10 for a verb without a card: what the watch holds for this VM, or this address.
        if req.verb == "release_isolation" and card is None:
            if not approval.held_isolation(rid):
                raise aq.Refused("nothing_to_undo", f"no isolation the watch holds on {vm[:64]}")
        elif req.verb == "reset" and card is None:
            if not (approval.held_isolation(rid) or approval.held_blocks(rid)):
                raise aq.Refused("nothing_to_undo", f"nothing the watch holds on {vm[:64]}")
        elif req.verb == "hold_lift" and not approval.held_isolation(rid):
            raise aq.Refused("nothing_to_undo", f"no isolation the watch holds on {vm[:64]}: nothing to keep")
        elif req.verb == "clear_lift_hold":
            from glorfindel import lift_holds
            if not lift_holds.held(rid):
                raise aq.Refused("nothing_to_undo", f"no lift hold on {vm[:64]}")
        elif req.verb in ("unblock_ip", "promote_block"):
            block = approval.held_block(rid, req.ip)
            if block is None:
                raise aq.Refused("nothing_to_undo", f"no block of {req.ip[:45]!r} the watch holds on {vm[:64]}")
            ctx.update(ip=block["ip"], block_rid=block.get("resource_id") or rid, scoped=block.get("scoped", True))
        # Step 11, the guards of the gesture, in the table's order (POL1, glorfindel/guards.py, GESTURE).
        why = guards.refusal(guards.GESTURE, {"rid": rid, "vm": vm, "req": req, "card": card, "proposal": proposal,
                                              "now": now, "environ": self.environ, "ctx": ctx})
        if why:
            raise _Guard(why)
        return ctx

    # ── The execution ────────────────────────────────────────────────────────────────

    def _run(self, service: str, req: aq.Request, card, ctx: dict) -> dict:
        """Under the VM's lock, with the watch's own functions; the receipt ``done`` or ``failed``.
        Never raises."""
        from glorfindel.response.locks import _vm_lock, writer_wait_s
        try:
            with _vm_lock(_vm(req.resource_id), timeout=writer_wait_s()):   # bounded (SEC-H)
                state, result, verification, reason = getattr(self, f"_do_{req.verb}")(req, card, ctx)
        except aq.Refused as r:              # LEV5 r1: a gate read at the gesture (the door) — refused, said
            return self._refuse(service, req.id, req, r, self.clock())
        except Exception as exc:
            state, result, verification = "failed", None, None
            reason = f"{type(exc).__name__}: {str(exc)[:300]}"
        self.say(f"Action queue: {service} {req.verb} on {_vm(req.resource_id)} → {state}"
                 + (f" ({reason[:200]})" if reason else ""))
        try:
            return self._receipt(service, req.id, state, request=req, result=result,
                                 verification=verification, reason=reason)
        except Exception as exc:
            self.say(f"Action queue: receipt {req.id[:8]} write failed ({exc})")
            return {}

    def _settle(self, card) -> None:
        """The card settled once its action is done — SEC-B (audit du 06/11, V-12): a store that cannot
        be rewritten (a full disk) never makes the receipt of an action done say ``failed``: said,
        and the card stays open for the operator to close."""
        if card is None:
            return
        try:
            from glorfindel import escalations
            escalations.resolve(card["id"], note="executed by the action queue (FS1b)")
        except Exception as exc:
            self.say(f"Action queue: card {str(card.get('id'))[:8]} could not be resolved ({type(exc).__name__}: "
                     f"{str(exc)[:200]}) — the action completed and the card remains open")

    def _check(self, req, card, action: str, result, ip: str = "") -> dict:
        """``approval.verify_approved``; a card ``verification_failed`` it leaves bears the request's
        own signal (FS1c: ``queue-<service>-<id>``, as its receipt — never the console's
        ``approve-<card>``)."""
        from glorfindel import approval
        return approval.verify_approved(self.connector, card or {"id": ""}, action, req.resource_id, result, ip,
                                        signal_id=f"queue-{req.service}-{req.id}")

    def _do_isolate_vm(self, req, card, ctx):
        from glorfindel.response.forensic_source import isolate, withheld_of_card
        result = isolate(self.connector, req.resource_id, withheld_of_card(card))     # ISO10b: as the card said
        from glorfindel.probation_decision import isolated
        isolated({"signal": {"resource_id": req.resource_id}}, result)     # LEV4 (§6.5): its probation suspended
        self._settle(card)
        return "done", result, self._check(req, card, "isolate_vm", result), ""

    def _do_block_ip(self, req, card, ctx):
        result = self.connector.block_suspicious_ip(ctx["ip"], req.resource_id, ctx["scope"], False, ctx["port"])
        from glorfindel import block_cut     # ISO6b: the cut its card announced, on the proof this watch holds
        result = block_cut.after_block(self.connector, req.resource_id, ctx["ip"], result,
                                       block_cut.held(card, req.resource_id, ctx["ip"]))
        self._settle(card)
        return "done", result, self._check(req, card, "block_suspicious_ip", result, ctx["ip"]), ""

    def _do_snapshot(self, req, card, ctx):
        from glorfindel.jobs import start_snapshot, vault_job
        job = start_snapshot(req.resource_id, self.connector, ctx["vault"], vault_rg=ctx["vault_rg"])
        self._settle(card)
        # SNP1: the receipt names the vault's job beside Glorfindel's own record, as the direct route does.
        return "done", {"status": "started", "job_id": job.get("job_id"),
                        "vault_job": vault_job(job.get("snap_id"))}, None, ""

    def _do_release_isolation(self, req, card, ctx):
        from glorfindel.gestures import ReleaseRefused, release_needed
        req = _one_slash_off(req)            # ISO23d (B2)
        from glorfindel.human_lift import after, plan
        try:
            needed = release_needed(self.connector, req.resource_id, said=(said := []))
        except ReleaseRefused as exc:        # RET1: the config unreadable, nothing of ours seen — refused, said
            raise aq.Refused("guard", str(exc)) from None
        if not needed:
            self._settle(card)       # ISO30 (R-C06): another NIC's older names left, never judged, said on the receipt
            from glorfindel.lift_resume import finish      # REP1: a lift cut midway, its probation pending, finished
            if done := finish(req.resource_id, f"queue:{req.service}"):
                return "done", {k: v for k, v in done.items() if k != "lines"} | ({"older_left": said} if said else {}), \
                    None, "no isolation rule on Azure: state cleared; " + done["resumed"]
            return "done", {"status": "nothing_to_release", **({"older_left": said} if said else {})}, None, \
                "no isolation rule on Azure: state cleared"
        lift = _door_gate(req, plan(self.connector, req.resource_id))   # LEV3: the restore read here, the one rule
        from glorfindel.human_lift import NotPrepared, prepare
        try:
            prepare(req.resource_id, lift, f"queue:{req.service}", self.connector)   # before the gesture (relecture 1)
        except NotPrepared as exc:
            return "failed", {"status": "held", "lift": lift["said"][:4]}, None, str(exc)[:600]
        result = self.connector.release_isolation(req.resource_id)
        if isinstance(result, dict):
            result = {**result, "lift": lift["said"][:4],
                      "probation": after(req.resource_id, lift, result, by=f"queue:{req.service}")}
        if result.get("status") == "release_partial":
            return "failed", result, None, "released in part: rules still in place — " + "; ".join(
                str(x) for x in result.get("failed", []) + result.get("left", []))[:600]     # ISO23b: `left` said too
        self._settle(card)
        if result.get("status") == "released":
            from glorfindel.gestures import released
            released(req.resource_id)        # SEC-E (#846): B3a's facts forgotten
        return "done", result, self._check(req, card, "release_isolation", {"status": "released"}), ""

    def _do_reset(self, req, card, ctx):
        from glorfindel.gestures import reset_apply, reset_targets
        req = _one_slash_off(req)            # ISO23d (B2): a reset lifts too
        isolations, blocks = reset_targets(req.resource_id)
        if not isolations and not blocks:
            self._settle(card)
            return "done", {"status": "clean", "note": "nothing to reset"}, None, ""
        lift = None
        if isolations:                       # a reset lifts too (LEV3): the same plan, the same door's gate (LEV5)
            from glorfindel.human_lift import plan
            lift = _door_gate(req, plan(self.connector, req.resource_id))
        leftovers = reset_apply(self.connector, req.resource_id, isolations, blocks, lift=lift, left=(left := []),
                                taken_off=(taken := []))
        # ISO23b: the lift's plan on the receipt, as the release's (« VM deleted: no probation »); ISO23d (B4): the
        # rules a deleted VM's release took off, as a release's receipt says them (`taken_off`)
        said = {**({"lift": lift["said"][:4]} if lift else {}), **({"taken_off": taken} if taken else {})}
        if leftovers:
            return "failed", {"status": "partial", "failed": leftovers, **said}, \
                None, "reset incomplete — " + "; ".join(
                str(x) for x in leftovers)[:600]
        self._settle(card)
        if left:                 # ISO23c, Q31 A: a deleted VM's rules its release left, said — done, never « clean »
            return "done", {"status": "released_left", **said, "left": left}, None, ""
        return "done", {"status": "clean", **said}, None, ""

    def _do_hold_lift(self, req, card, ctx):
        """LEV3 (Q12): the console's « Keep in quarantine », written by the watch — a guard only."""
        from glorfindel import lift_holds
        rec = lift_holds.set_hold(req.resource_id, by=f"queue:{req.service}:{str((req.by or {}).get('user') or '?')[:40]}")
        return "done", {"status": "held", "at": rec["at"]}, None, ""

    def _do_clear_lift_hold(self, req, card, ctx):
        """LEV3 (Q15): a human's « Release hold », from the console alone (the bot has no such verb): traced by
        its receipt and the console's journal; the watch's next pass applies the rule."""
        from glorfindel import lift_holds
        rec = lift_holds.clear_hold(req.resource_id)
        return "done", {"status": "cleared" if rec else "no_hold", "held_since": (rec or {}).get("at", "")}, None, ""

    def _do_unblock_ip(self, req, card, ctx):
        result = self.connector.unblock_ip(ctx["ip"], ctx["block_rid"])
        if result.get("status") == "unblock_partial":
            # ISO26: a rule kept on purpose (I4B, I5Q) is said — which, why, the gesture —, never a bare
            # « failed »; the block stays, so does the card: the receipt stays `failed` (FS1, SEC4c).
            from glorfindel.internet_lift import GESTURE, kept_on_purpose, kept_text
            if kept := kept_on_purpose(result):
                return "failed", result, None, (f"unblocked in part, rules kept on purpose: {kept_text(kept)}. "
                                                f"{GESTURE}, then unblock again")
            return "failed", result, None, "unblocked in part: rules still in place"
        return "done", result, None, ("no block rule found (already removed?)"
                                      if result.get("status") == "not_found" else "")

    def _do_promote_block(self, req, card, ctx):
        result = self.connector.block_suspicious_ip(ctx["ip"], ctx["block_rid"], "subnet", True)
        return "done", result, None, ""

    # ── The status, the thread ───────────────────────────────────────────────────────

    def status(self, now: datetime, force: bool = False) -> dict | None:
        """``runs/glorfindel/queue/status.json``, signed: the posture, the keys pinned per service,
        since when the queue is picked up, the refusals counted. At most every STATUS_EVERY_S; the
        receipts older than RECEIPT_KEEP_S whose request is gone removed."""
        at = time.time()
        if not force and at - self._last_status < STATUS_EVERY_S:
            return None
        self._last_status = at
        from eregion_core import watch_key
        with self._lock:
            refused = dict(sorted(self.refused.items()))
        body = {"posture": "read_only" if self.read_only else "write",
                "pins": {s: (watch_key.fingerprint(self.pins[s]) if s in self.pins else "") for s in aq.SERVICES},
                "pin_errors": [str(e)[:200] for e in self.pin_errors][:10],
                "since": _iso(self.since), "at": _iso(now), "refused": refused,
                "executions": {**self.busy(), "slots": IN_FLIGHT, "backlog": BACKLOG}}
        doc = aq.sign_watch("status", body, self.signer)
        path = aq.receipts_dir(self.root) / aq.STATUS_NAME
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        channel_reader.write_file(path, json.dumps(doc, sort_keys=True), mode=0o644)
        self._sweep(at)
        return doc

    def _sweep(self, at: float) -> None:
        try:
            entries = list(os.scandir(aq.receipts_dir(self.root)))
        except OSError:
            return
        for e in entries:
            if e.name == aq.STATUS_NAME or not e.name.endswith(".json") or "-" not in e.name:
                continue
            service, _, rest = e.name.partition("-")
            try:
                if at - e.stat(follow_symlinks=False).st_mtime < RECEIPT_KEEP_S:
                    continue
                if service in aq.SERVICES and (aq.request_dir(service, self.root) / rest).exists():
                    continue
                os.unlink(e.path)
            except OSError:
                continue
        cutoff = at - RECEIPT_KEEP_S
        self._judged = {k: v for k, v in self._judged.items() if v > cutoff}

    def one_pass(self) -> None:
        """One pass of the thread: ``poll``, whatever it raises said — the thread never dies in
        silence."""
        try:
            self.poll()
        except Exception as exc:
            try:
                self.say(f"Action queue: poll failed — {type(exc).__name__}: {exc}")
            except Exception:
                pass

    def start(self) -> threading.Thread:
        """The queue picked up every POLL_S, in a thread of its own — never the watch's loop."""
        self.recover()
        self.status(datetime.now(timezone.utc), force=True)

        def _loop():
            while True:
                self.one_pass()
                time.sleep(POLL_S)
        t = threading.Thread(target=_loop, daemon=True, name="action-queue")
        t.start()
        return t


class _Said:
    """A request as its receipt says it (``recover``): its fields, no more."""

    def __init__(self, doc: dict):
        self.verb, self.resource_id = doc.get("verb", ""), doc.get("resource_id", "")
        self.ip, self.scope, self.card_id = doc.get("ip", ""), doc.get("scope", ""), doc.get("card")


WATCH_LOCK = "watch.lock"


class SecondWatch(RuntimeError):
    """SEC-B (audit du 06/11, V-10): another watch picks the queue of this HOME up already."""


def hold_the_queue(directory=None) -> int:
    """SEC-B (audit du 06/11, V-10): one watch per HOME picks the queue up — an exclusive ``flock`` on
    ``queue_dir()/watch.lock``, never waited for, held for the life of the process (the kernel lets
    it go with it, a crash included), its pid written in it. The descriptor held; SecondWatch, the
    other's pid said, when another process holds it."""
    import fcntl
    directory = Path(directory) if directory is not None else aq.queue_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory / WATCH_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        try:
            other = os.pread(fd, 16, 0).decode("ascii", "replace").strip()
        except OSError:
            other = ""
        os.close(fd)
        raise SecondWatch(
            f"another watch is already polling the action queue for this HOME ({directory / WATCH_LOCK}"
            + (f", pid {other[:12]}" if other.isdigit() else "") + "): two watches using the same ledgers duplicate actions. "
            "Stop the other watch with `make glorfindel-stop`, then restart") from None
    except BaseException:
        os.close(fd)
        raise
    try:
        os.ftruncate(fd, 0)
        os.pwrite(fd, str(os.getpid()).encode("ascii"), 0)
    except OSError:
        pass
    return fd


def start(connector, signer_of, *, say=print, root=None) -> QueueWatch | None:
    """The watch's queue (glorfindel/cli.py, ``watch``): started by default (FSD1; EREGION_ACTION_QUEUE=0
    keeps it off), and with the watch's key — without it, no proposal can be checked: nothing is picked up, said.
    SEC-B: one watch per HOME — a second one raises SecondWatch (``hold_the_queue``), which the
    watch command says, then refuses to run."""
    if not aq.enabled():
        return None
    signer = signer_of()
    if signer is None:
        say("Action queue: the watch key is unavailable — polling disabled")
        return None
    hold = hold_the_queue()
    pins, wrong = aq.pinned_keys()
    # FS1c: the start says each key that is missing or wrong — the same words as host_env.py --check;
    # FSD1: and the gesture, the queue now on without a word of the operator.
    lacking = aq.env_problems()[:1] if aq.flag_value() not in (aq.FLAG_ON, aq.FLAG_OFF) else []
    lacking += aq.pin_problems(pins, wrong)
    for line in lacking:
        say(f"Action queue: {line}")
    if lacking:
        say(f"Action queue: {aq.LOCAL_GESTURE}")
    q = QueueWatch(signer, connector, root=root, pins=pins, pin_errors=wrong, say=say)
    q._hold = hold
    q.start()
    say(f"Polling action queues: runs/console/queue, runs/bot/queue → runs/glorfindel/queue "
        f"({'read-only' if q.read_only else 'write'})")
    return q
