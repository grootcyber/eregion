"""IR1cf (#1603; docs/design/reponse-identite.md §3.3, §9.2, §9.5, §9.14): the identity executor — the
service ``identity``, the only one to write in Entra ID, and only in the test tenant. The watch never writes
there (SEC7): it proposes, signed, on its card; the console asks (``runs/console/identity/``, read-only here);
the operator approves a heavy verb from his workstation (``<id>.operator.json``, IR1ch).

**What it does, and nothing else** (§9.10, Q9.1): it disables a service principal of an application enrolled
in the test tenant (``entra_disable_principal``: ``accountEnabled`` false), and enables it again (its way back,
``entra_enable_principal``) — only what it disabled itself. Every other verb of the list is refused
(``not_executed``).

**It refuses to start** (``startup_refusal``): the switch (``EREGION_IDENTITY_QUEUE=1``), the two tenants named
apart, the test tenant's never_target list, the keys it pins (the watch's, the console's, the operator's), a
regional setting present (CERT2), the token point (IMDS) not silent from its network (glorfindel/token_point.py),
the card store not there (it reads every card again). Then its contract (``identity_contract.start``): passive,
it exits. One executor per HOME (a ``flock``).

**Each request, the cheapest first, no write in Graph before its register**:
- a heavy verb waits for the operator's approval beside it — while its card waits and its life lasts (the card
  read again at each look); the way back is one click, no approval;
- its receipt ``received`` (never judged twice; ``recover`` says ``failed`` one cut by a stop) — written again
  once the request is verified, its card and its verb said (IR1cn: ``interrupted`` keeps them);
- ``identity_queue.verify`` (its nonce taken), then the card read again and ``proposal_refusal`` (the register's
  verbs as ``consumed``: a card no longer pending refuses, the nonce taken), then ``identity_operator.verify`` on
  the same bytes, with the proposal ``proposal_refusal`` returned (IR1cm: the 8 characters typed);
- the verb executed and the card's proposing the forward verb (``not_executed``), the proposal's age
  (``proposal_too_old``), never_target, the contract read again (``beyond_contract``), the enrolment
  (``not_enrolled``, ``zone``), the evidence read again (``evidence_mismatch``), then the rate (option C:
  ``card_rate``, ``tenant_rate`` — after every critical refusal, never hiding one), the principal read in Graph —
  the name unique (``name_not_unique``) and the one typed (``operator_gesture_missing``), its state
  (``nothing_to_do``; the way back: ``nothing_to_undo`` unless the register says identity disabled it);
- the card read again (``card_not_pending``), the register written (``identity_register``), durably, under its
  lock, then Graph — and read again: ``done`` (``held`` said) or ``failed``.

A heavy verb waits for its approval only when its request may still be acted on (the console's, signed under its
pinned key, its nonce not seen, its life not too long); any other request is judged at once. A refusal of
``CRITICAL`` makes a card decided by the code; the register unreadable, one too; a rate refusal, a card that says
when the next verb may run — at most one per service and code an hour. A verb whose outcome is not known (the
write failed, not held, cut by a stop) makes an ``identity_uncertain`` card, high, no action. Receipts and status
(``runs/identity/``) are signed by its own key (eregion_core/identity_receipts.py).
"""
from __future__ import annotations

import collections
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from eregion_core import action_queue as aq
from eregion_core import channel_reader
from eregion_core import identity_operator as iop
from eregion_core import identity_queue as iq
from eregion_core import identity_receipts as ir
from eregion_core import watch_key
from glorfindel import identity_register as reg

POLL_S = 2.0
PER_POLL = 8                   # requests looked at per service and per poll (``waiting(after=…)`` goes on)
RECEIPT_KEEP_S = 2 * 3600
# IR1cq (#1827; Jonathan's option A of 07/12, Q6): a receipt ``done`` kept as long as the register keeps its verb
# (``KEEP_DAYS``) — the console asks the way back while identity would accept it; every other, RECEIPT_KEEP_S.
DONE_KEEP_S = reg.KEEP_DAYS * 24 * 3600
CARD_EVERY_S = 3600
STATUS_EVERY_S = 10
REASON_CHARS = 1200
LOCK_NAME = "executor.lock"
FORWARD = "entra_disable_principal"
BACK = iq.UNDO[FORWARD]
EXECUTED = frozenset({FORWARD, BACK})
# The refusals that make a card decided by the code: the queue's, the request too long (the console never
# writes one), and the operator's approval's — IR1cm's `target_mismatch` comes in with `iop.CRITICAL`.
CRITICAL = iq.CRITICAL | {"too_long"} | iop.CRITICAL
UNAVAILABLE = frozenset({"register_unavailable", "seen_store_unavailable"})
RATE = frozenset({"card_rate", "tenant_rate"})
HELD_TYPE = "identity_held"    # the card of a rate refusal: when the next verb may run
UNCERTAIN_TYPE = "identity_uncertain"   # a verb whose outcome is not known: Graph may have acted
# IR1cn: what a receipt says of a request no longer read — its card, its verb, its target (``_receipt``'s ``req``).
_Said = collections.namedtuple("_Said", "card_id verb target")


def _iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _masked(text, limit: int = 600) -> str:
    try:
        from glorfindel.masking import ids_masked
        return ids_masked(str(text))[:limit]
    except Exception:
        return "(unreadable)"


def _guid(value) -> str:
    return str(value or "").strip().lower()


# ── The start ──────────────────────────────────────────────────────────────────────

def startup_refusal(environ=None, probe=None, store=None) -> str:
    """Why ``identity`` refuses to start — "" when it may. No call to Azure: the token point probed (a TCP
    connection, never a request); ``store``, the directory of the cards (``escalations._STORE.parent``)."""
    from eregion_core import identity_tenant, never_target
    from glorfindel import token_point
    from glorfindel.providers.azure.authority import regional_refusal
    env = os.environ if environ is None else environ
    if not iq.enabled(env):
        return iq.REFUSALS["queue_off"]
    tenant, why = identity_tenant.read(env)
    if tenant is None:
        return "the test tenant is not named apart: " + "; ".join(why)
    why = never_target.of_tenant(iq.EXECUTOR_TENANTS[0], env).refusal()
    if why:
        return f"the test tenant's never_target list: {why}"
    if watch_key.parse_pin(env.get(watch_key.KEY_ENV, ""))[0] is None:
        return f"no watch key pinned ({watch_key.KEY_ENV}): its proposals cannot be believed"
    if "console" not in aq.parse_pins(env.get(aq.KEYS_ENV, ""))[0]:
        return f"no console key pinned ({aq.KEYS_ENV}): {iq.PIN_GESTURE}"
    key, why = iop.pinned(env)
    if key is None:
        return why
    why = regional_refusal(env)
    if why:
        return why
    verdict, seen = (probe or token_point.probe)()
    if verdict != token_point.SILENT:
        return (f"the token point ({token_point.POINT[0]}) is {verdict} from here ({seen}): the VM's identity, the "
                "watch's, could be within reach — nothing starts (the host's DOCKER-USER rule, IR1cj)")
    if store is None:
        from glorfindel import escalations
        store = escalations._STORE.parent
    if not Path(store).is_dir():
        return (f"the card store ({store}) is not there: identity reads a card again at each look and never "
                "acts on one it cannot read — nothing starts")
    return ""


class SecondExecutor(RuntimeError):
    """Another identity executor holds this HOME already."""


def hold(directory=None) -> int:
    """One executor per HOME: an exclusive ``flock``, never waited for. The descriptor, or SecondExecutor."""
    import fcntl
    directory = Path(directory) if directory is not None else iq.executor_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory / LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise SecondExecutor(f"another identity executor holds {directory / LOCK_NAME}: stop it first") from None
    return fd


def _pending_cards() -> list[dict]:
    from glorfindel import escalations
    return escalations.pending()


def _record(**card) -> None:
    from glorfindel import escalations
    escalations.record(**card)


class _Wait(Exception):
    """A heavy verb whose approval is not there yet, its card waiting and its life not ended: looked at again."""


class IdentityExecutor:
    """``poll`` judges what waits (the tests call it); ``run_forever`` runs it every POLL_S.

    Its ports, each a fake in the tests: ``graph`` (``entra_write.GraphWriter``: ``principal``, ``named``,
    ``set_enabled``), ``enrolment`` (an application's object id → ``GraphEnrollment.read``'s triple),
    ``evidence`` (a proposal → does the workspace hold its line), ``contract`` (→ a fresh
    ``identity_contract.Verdict``), ``cards`` (→ the cards that wait), ``alarm`` (a card's fields → recorded)."""

    def __init__(self, signer, *, graph, enrolment, evidence, contract, scope, watch_public: bytes,
                 operator_pin: bytes | None, root=None, pins: dict | None = None, pin_errors=(), seen=None,
                 rate=None, register=None, cards=None, alarm=None, say=print, environ=None, clock=None):
        self.signer, self.graph, self.enrolment, self.evidence = signer, graph, enrolment, evidence
        self.contract, self.scope, self.root = contract, scope, root
        self.watch_public, self.operator_pin = watch_public, operator_pin
        if pins is None:
            pins, pin_errors = aq.pinned_keys()
        self.pins, self.pin_errors = dict(pins), list(pin_errors)
        self.seen = seen if seen is not None else iq.seen_file()
        self.rate = rate if rate is not None else iq.rate()
        self.register = register if register is not None else reg.Register()
        self.cards = cards or _pending_cards
        self.alarm = alarm or _record
        self.say = say
        self.environ = os.environ if environ is None else environ
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.since = self.clock()
        self.refused: collections.Counter = collections.Counter()
        self._card_at: dict[str, float] = {}
        self._judged: dict[tuple[str, str], float] = {}
        self._done_read: dict[str, tuple[tuple, bool]] = {}    # IR1cq: a receipt's name → (its version, done)
        self._after: dict[str, str] = {}
        self._last_status = 0.0

    # ── The receipts ─────────────────────────────────────────────────────────────────

    def _receipt(self, service: str, request_id: str, state: str, *, req=None, code: str = "", origin: str = "",
                 reason: str = "", result=None, now=None) -> dict:
        body = {"request": request_id, "service": service, "card": req.card_id if req else "",
                "verb": req.verb if req else "", "target": req.target if req else "", "state": state,
                "code": code, "from": origin, "reason": str(reason)[:REASON_CHARS], "result": result,
                "at": _iso(now or self.clock())}
        doc = ir.sign("receipt", body, self.signer)
        path = ir.receipt_path(service, request_id, self.root)
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        channel_reader.write_file(path, json.dumps(doc, sort_keys=True), mode=0o644)
        return doc

    def recover(self, now: datetime | None = None) -> int:
        """At the start: a verb still claimed in the register said ``interrupted`` (never run again), a receipt
        still ``received`` said ``failed``. How many receipts."""
        now = now or self.clock()
        try:
            cut = self.register.interrupted()
        except reg.Unavailable as exc:
            self.say(f"identity: its register unreadable at the start — {exc}")
            cut = []
        for key in cut:
            self.say(f"identity: a verb cut by a stop ({key[:20]}…) — never run again; check the principal by hand")
            try:
                entry = self.register.entry(key) or {}
            except reg.Unavailable:
                entry = {}
            self._uncertain(key, entry.get("verb", key.rpartition("|")[2]), entry.get("target", "?"),
                            entry.get("card", "?"), "cut by a stop of identity once the verb was taken (interrupted)")
        n = 0
        try:
            entries = list(os.scandir(ir.receipts_dir(self.root)))
        except OSError:
            return 0
        for e in entries:
            service, _, rest = e.name.partition("-")
            if service not in iq.SERVICES or not e.name.endswith(".json"):
                continue
            doc, _ = ir.said(service, rest[:-5], public=self.signer.public, root=self.root)
            if doc is None or doc["state"] != "received":
                continue
            self._receipt(service, rest[:-5], "failed", req=self._cut(service, rest[:-5], doc), code="interrupted",
                          now=now, reason="cut by a stop of identity while judged: never run again — if the "
                                          "register says the verb claimed, Graph may have acted: check the principal "
                                          "by hand")
            n += 1
        return n

    def _cut(self, service: str, request_id: str, doc: dict) -> _Said | None:
        """IR1cn: the card, the verb and the target a receipt ``interrupted`` says — read where they stay once
        the request is gone: the register's entry of the verb this judgement took (written from the request
        verified; the same request, the same service, claimed at the time of this ``received``: never the entry of
        another judgement of the same id), else its receipt ``received`` (signed by identity once the request was
        verified). Neither: None, the receipt says no card — a request cut before it was verified, or a receipt of
        an older identity."""
        try:
            entry = self.register.of_request(request_id, service, str(doc.get("at") or ""))
        except reg.Unavailable:
            entry = None
        if entry:
            return _Said(str(entry.get("card") or ""), str(entry.get("verb") or ""), str(entry.get("target") or ""))
        if doc.get("card"):
            return _Said(str(doc["card"]), str(doc.get("verb") or ""), str(doc.get("target") or ""))
        return None

    # ── One poll ─────────────────────────────────────────────────────────────────────

    def _waiting(self, service: str) -> list[str]:
        """The next requests of the service (``waiting(after=…)``), those not judged yet — from the start again
        once the end is reached."""
        ids = iq.waiting(service, self.root, limit=PER_POLL, after=self._after.get(service, ""))
        self._after[service] = ids[-1] if ids else ""
        out = []
        for rid in ids:
            if (service, rid) in self._judged:
                continue
            if ir.receipt_path(service, rid, self.root).exists():
                self._judged[(service, rid)] = time.time()
                continue
            out.append(rid)
        return out

    def poll(self, now: datetime | None = None) -> list[dict]:
        """Judge what waits in each service's identity queue. Never raises."""
        out = []
        for service in iq.SERVICES:
            for rid in self._waiting(service):
                try:
                    got = self.look(service, rid, now or self.clock())
                    if got is not None:
                        out.append(got)
                except Exception as exc:
                    self.say(f"identity: {service}/{rid[:8]} — error {type(exc).__name__}: {_masked(exc)}")
        try:
            self.status(now or self.clock())
        except Exception as exc:
            self.say(f"identity: status not written ({exc})")
        return out

    def look(self, service: str, request_id: str, now: datetime) -> dict | None:
        """One look at a request: None while a heavy verb waits for the operator's gesture, else its receipt."""
        try:
            self._still_waits(service, request_id, now)
        except _Wait:
            return None
        return self.judge(service, request_id, now)

    def _still_waits(self, service: str, request_id: str, now: datetime) -> None:
        """Raises _Wait when the request may still be acted on once the operator approves it: the console's,
        signed by the key pinned for it (its nonce not taken, nor already taken), for the forward verb, within
        its longest life and not ahead of the clock, no approval beside it, its card read pending now. Whatever
        else — a request the console did not sign, the bot's, one too long, a nonce already seen — is judged at
        once: a critical refusal makes its card, never a request left to fade unjudged (IR1cf r1, finding 1)."""
        if service != "console":
            return
        directory = iq.request_dir(service, self.root)
        if iop.path_for(directory, request_id).exists():
            return
        try:
            doc = aq._parse(aq.read_request(directory / f"{request_id}.json"))
            issued, expires = iq._form(doc)
            iq._signed_by(doc, service, self.pins)
            if doc["id"] != request_id or self.seen.holds(f"request:{request_id}", now):
                return
        except Exception:
            return
        if doc["verb"] != FORWARD or expires - issued > timedelta(seconds=iq.MAX_LIFETIME_S) or \
                issued - now > timedelta(seconds=iq.SKEW_S) or now >= expires:
            return
        card_id = doc["card"]["id"]
        if any(c.get("id") == card_id and c.get("status") == "pending" for c in self.cards()):
            raise _Wait()

    def judge(self, service: str, request_id: str, now: datetime) -> dict:
        self._judged[(service, request_id)] = time.time()
        self._receipt(service, request_id, "received", now=now)
        req = None
        try:
            path = iq.request_dir(service, self.root) / f"{request_id}.json"
            try:
                data = aq.read_request(path)
            except FileNotFoundError:
                raise iq.Refused("malformed", "gone before it was read") from None
            except aq.Refused as r:
                raise iq.Refused("malformed", r.reason) from None
            req = iq.verify(data, name=request_id, service=service, pins=self.pins, now=now, seen=self.seen,
                            rate=self.rate, environ=self.environ)
            # IR1cn: the request verified, its receipt ``received`` says its card and its verb — never before:
            # a text of the outside enters a receipt only once verified. ``recover`` carries them into ``interrupted``.
            self._receipt(service, request_id, "received", req=req, now=now)
            if req.verb not in EXECUTED or req.tenant not in iq.EXECUTOR_TENANTS:
                raise iq.Refused("not_executed")
            proposal = self._proposal(req)
            if proposal["verb"] != FORWARD:
                raise iq.Refused("not_executed", f"the card proposes {proposal['verb'][:40]}, not {FORWARD}: identity "
                                                 "disables first, and enables only what it disabled (§9.10)")
            approval = self._approval(req, data, proposal, now) if req.verb == proposal["verb"] else None
            enabled = self._guards(req, proposal, approval, now)
        except (iq.Refused, iop.Refused) as r:
            return self._refuse(service, request_id, req, r, now)
        except Exception as exc:     # a bug, a store that does not read: said failed, never left « received »
            reason = f"{type(exc).__name__}: {_masked(exc)} — nothing done"
            self.say(f"identity: {service} {request_id[:8]} failed while judged — {reason}")
            return self._receipt(service, request_id, "failed", req=req, reason=reason, now=now)
        return self._run(service, req, enabled, now)

    def _proposal(self, req: iq.Request) -> dict:
        """The card read again now, and the proposal it carries for this request (``proposal_refusal``)."""
        card = next((c for c in self.cards() if isinstance(c, dict) and c.get("id") == req.card_id), None)
        try:
            consumed = self.register.consumed()
        except reg.Unavailable as exc:
            raise iq.Refused("register_unavailable", f"{iq.REFUSALS['register_unavailable']} ({exc})") from None
        return iq.proposal_refusal(card, req, watch_public=self.watch_public, consumed=consumed)

    def _approval(self, req: iq.Request, data: bytes, proposal: dict, now: datetime) -> iop.Approval:
        """The operator's approval beside the request, verified on the same bytes (IR1cm: the proposal's 8
        characters) — none there: ``operator_gesture_missing``."""
        path = iop.path_for(iq.request_dir(req.service, self.root), req.id)
        try:
            approval = channel_reader.read_file(path, iop.MAX_BYTES)
        except FileNotFoundError:
            raise iq.Refused("operator_gesture_missing", "no operator's approval beside the request (make "
                                                         "identity-act on the workstation), within its life") from None
        except OSError as exc:
            raise iop.Refused("malformed", f"not read: {type(exc).__name__}") from None
        return iop.verify(approval, request_id=req.id, request_bytes=data, proposal=proposal, pin=self.operator_pin,
                          now=now, seen=self.seen)

    def _guards(self, req: iq.Request, proposal: dict, approval, now: datetime) -> bool:
        """§3.3's guards, then the principal read in Graph — its ``accountEnabled`` before the verb."""
        forward = req.verb == proposal["verb"]
        issued = datetime.fromisoformat(proposal["issued_at"])
        if forward and now - issued > timedelta(seconds=iq.PROPOSAL_MAX_AGE_S):
            raise iq.Refused("proposal_too_old", f"{iq.REFUSALS['proposal_too_old']} (signed {_iso(issued)})")
        if issued - now > timedelta(seconds=iq.SKEW_S):
            raise iq.Refused("proposal_mismatch", "the proposal is signed ahead of the executor's clock")
        target = proposal["target"]
        for oid in (target.get("id"), target.get("application"), target.get("app_id")):
            if oid and self.scope.never.covers(oid):
                raise iq.Refused("never_target")
        verdict = self.contract()
        if not verdict.allows(req.verb):
            raise iq.Refused("beyond_contract", f"{iq.REFUSALS['beyond_contract']} ({verdict.reasons()[:300]})")
        self._enrolled(target)
        self._evidence(proposal)
        # The rate after every guard that can refuse critically (IR1cf r1, finding 3): a card held never hides
        # never_target nor the evidence gone — reads alone, on a request signed (and the forward verb approved).
        try:
            held = self.register.rate_refusal(req.card_id, req.verb, now)
        except reg.Unavailable as exc:
            raise iq.Refused("register_unavailable", f"{iq.REFUSALS['register_unavailable']} ({exc})") from None
        if held:
            raise iq.Refused(held.code, held.detail)
        enabled = self._principal(req, target, approval, forward)
        self._still_pending(req)
        return enabled

    def _still_pending(self, req: iq.Request) -> None:
        """The card read again just before the claim (IR1cf r1, finding 2): closed while the guards were read
        (the workspace, Graph: tens of seconds), nothing runs."""
        if not any(isinstance(c, dict) and c.get("id") == req.card_id and c.get("status") == "pending"
                   for c in self.cards()):
            raise iq.Refused("card_not_pending", "the card closed while its guards were read: nothing done")

    def _enrolled(self, target: dict) -> None:
        from eregion_core import inscription
        if not target.get("application"):
            raise iq.Refused("not_enrolled", "the proposal names no application: its enrolment cannot be read")
        try:
            identity, rg_tags, claims = self.enrolment(target["application"])
        except Exception as exc:
            raise iq.Refused("unreadable", f"the enrolment not read ({type(exc).__name__})") from None
        sp = identity.get("service_principal") if isinstance(identity, dict) else None
        if not isinstance(sp, dict) or _guid(sp.get("id")) != _guid(target["id"]):
            raise iq.Refused("proposal_mismatch", "the application's principal is not the proposal's")
        why = self.scope.never.why(identity, tenant=self.scope.tenant_id, token=claims)
        if why:
            raise iq.Refused("never_target", f"{iq.REFUSALS['never_target']}: {why}")
        got = inscription.check_identity(identity, rg_tags, scope=self.scope, token=claims, kind="technique",
                                         destructive=False)
        if not got.allowed:
            raise iq.Refused("zone" if got.zone else "not_enrolled", got.reason[:300])

    def _evidence(self, proposal: dict) -> None:
        try:
            holds = self.evidence(proposal)
        except Exception as exc:
            raise iq.Refused("unreadable", f"the workspace not read ({type(exc).__name__})") from None
        if holds is not True:
            raise iq.Refused("evidence_mismatch")

    def _principal(self, req: iq.Request, target: dict, approval, forward: bool) -> bool:
        from glorfindel.providers.azure.graph import Unreadable
        try:
            sp = self.graph.principal(req.target)
            named = self.graph.named(sp.get("displayName")) if forward and isinstance(sp, dict) else []
        except Unreadable as exc:
            raise iq.Refused("unreadable", f"{iq.REFUSALS['unreadable']} ({str(exc)[:200]})") from None
        if not isinstance(sp, dict):
            raise iq.Refused("not_enrolled", "Graph says no principal of this id")
        if _guid(sp.get("id")) != _guid(req.target) or (target.get("app_id") and
                                                         _guid(sp.get("appId")) != _guid(target["app_id"])):
            raise iq.Refused("proposal_mismatch", "Graph's principal is not the proposal's")
        enabled = sp.get("accountEnabled")
        if not isinstance(enabled, bool):
            raise iq.Refused("unreadable", "Graph does not say whether the principal is enabled")
        if forward:
            if len(named) != 1 or _guid(named[0].get("id")) != _guid(req.target):
                raise iq.Refused("name_not_unique", f"{iq.REFUSALS['name_not_unique']} ({len(named)} found)")
            if approval is None or approval.typed != sp.get("displayName"):
                raise iq.Refused("operator_gesture_missing", "the name typed is not the name read in Graph")
            if not enabled:
                raise iq.Refused("nothing_to_do", "the principal is disabled already: nothing done")
            return enabled
        try:
            why = self.register.undone_by_me(req.proposal, FORWARD)
        except reg.Unavailable as exc:
            raise iq.Refused("register_unavailable", f"{iq.REFUSALS['register_unavailable']} ({exc})") from None
        if why:
            raise iq.Refused("nothing_to_undo", why)
        if enabled:
            raise iq.Refused("nothing_to_do", "the principal is enabled already: nothing done")
        return enabled

    # ── The verb ─────────────────────────────────────────────────────────────────────

    def _run(self, service: str, req: iq.Request, before: bool, now: datetime) -> dict:
        """The register first — durably, under its lock —, then Graph, then Graph read again."""
        key = iq.consumed_key(req)
        try:
            self.register.claim(key, card=req.card_id, verb=req.verb, target=req.target, request=req.id,
                                service=service, before=before, now=now)
        except reg.Taken as t:
            return self._refuse(service, req.id, req, iq.Refused(t.code, t.detail), now)
        except reg.Unavailable as exc:
            return self._refuse(service, req.id, req, iq.Refused(
                "register_unavailable", f"{iq.REFUSALS['register_unavailable']} ({exc})"), now)
        want = req.verb == BACK
        try:
            self.graph.set_enabled(req.target, want)
        except Exception as exc:
            self._settle(key, "failed")
            reason = (f"{type(exc).__name__}: {_masked(exc)} — Graph may have acted: the verb stays taken, check "
                      "the principal by hand")
            self.say(f"identity: {req.verb} on {req.target[:8]} failed — {reason}")
            self._uncertain(key, req.verb, req.target, req.card_id, "the write in Graph failed (write_failed)")
            return self._receipt(service, req.id, "failed", req=req, code="write_failed", reason=reason)
        after = None
        try:
            sp = self.graph.principal(req.target)
            after = sp.get("accountEnabled") if isinstance(sp, dict) else None
        except Exception:
            pass
        held = after is want
        self._settle(key, "done", held=held)
        self.say(f"identity: {req.verb} on {req.target[:8]} → done ({'held' if held else 'NOT held'})")
        if not held:
            self._uncertain(key, req.verb, req.target, req.card_id,
                            f"Graph read again does not say it held (accountEnabled read: {after!r})")
        return self._receipt(service, req.id, "done", req=req, result={"held": held, "before": before,
                                                                         "after": after})

    def _settle(self, key: str, state: str, held: bool | None = None) -> None:
        try:
            self.register.settle(key, state, held=held)
        except reg.Unavailable as exc:   # left claimed: said interrupted at the next start, never run again
            self.say(f"identity: its register not written after the verb — {exc}")

    # ── The refusals, the cards ─────────────────────────────────────────────────────

    def _refuse(self, service: str, request_id: str, req, refused, now: datetime) -> dict:
        origin = "operator" if isinstance(refused, iop.Refused) else "queue"
        code = refused.code
        self.refused[code] += 1
        self.say(f"identity: {service} {request_id[:8]} refused — {code}: {refused.reason[:300]}")
        if code in CRITICAL or code in UNAVAILABLE or code in RATE:
            self._card(service, code, refused.reason, req)
        return self._receipt(service, request_id, "refused", req=req, code=code, origin=origin,
                             reason=refused.reason, now=now)

    def _card(self, service: str, code: str, reason: str, req) -> None:
        """A card decided by the code: no model, no action — at most one per service and code an hour."""
        key, at = f"{service}:{code}", time.time()
        if at - self._card_at.get(key, -CARD_EVERY_S) < CARD_EVERY_S:
            return
        self._card_at[key] = at
        what = f"{req.verb} on {req.target}, card {req.card_id}" if req else "a request"
        if code in CRITICAL:
            etype, severity = "queue_tampered", "critical"
            text = (f"Identity queue for {service}: {what} refused ({code} — {reason[:300]}). Someone writes in this "
                    f"queue, or approves, or aims at what is never a target. Check who writes runs/{service}/"
                    "identity/, the pinned keys (EREGION_QUEUE_KEYS, EREGION_WATCH_KEY, EREGION_OPERATOR_KEY) and "
                    "the evidence. Nothing was done in Entra ID.")
        elif code in UNAVAILABLE:
            etype, severity = "queue_unavailable", "high"
            text = (f"Identity: its register cannot be read or written ({reason[:300]}). Nothing runs until it "
                    "can (~/.eregion/identity/).")
        else:
            etype, severity = HELD_TYPE, "medium"
            text = (f"Identity: {what} held — {reason[:300]}. One verb per card, one verb an hour for the whole "
                    "test tenant (option C): a way back after a disabling waits for the end of the hour. Ask "
                    "again then; nothing was done.")
        try:
            self.alarm(signal_id=f"identity-queue-{service}-{code}", resource_id=f"~/runs/{service}/identity",
                       action="none", escalation_type=etype, reason=text, severity=severity, source="real")
        except Exception as exc:
            self.say(f"identity: card not written ({exc})")

    def _uncertain(self, key: str, verb: str, target: str, card: str, why: str) -> None:
        """A verb whose outcome is not known (IR1cf r1, finding 5): Graph may have acted. A card decided by the
        code, high, no action — one per verb taken (its key), never held back: one verb an hour at most."""
        text = (f"Identity: {verb} on {target}, card {card} — {why}. Graph may have acted: check the principal's "
                "accountEnabled by hand in the test tenant. The verb stays taken, never tried again; nothing more "
                "is done.")
        try:
            self.alarm(signal_id=f"identity-uncertain-{key.partition('|')[0][-16:]}-{verb[:40]}",
                       resource_id="~/runs/identity", action="none", escalation_type=UNCERTAIN_TYPE,
                       reason=text[:REASON_CHARS], severity="high", source="real")
        except Exception as exc:
            self.say(f"identity: card not written ({exc})")

    # ── The status, the loop ─────────────────────────────────────────────────────────

    def status(self, now: datetime, force: bool = False) -> dict | None:
        """``runs/identity/status.json``, signed: its pins, since when, the refusals, the rate."""
        at = time.time()
        if not force and at - self._last_status < STATUS_EVERY_S:
            return None
        self._last_status = at
        try:
            last = self.register.last()
        except reg.Unavailable:
            last = None
        body = {"pins": {s: (watch_key.fingerprint(self.pins[s]) if s in self.pins else "") for s in iq.SERVICES},
                "watch": watch_key.fingerprint(self.watch_public),
                "operator": watch_key.fingerprint(self.operator_pin) if self.operator_pin else "",
                "pin_errors": [str(e)[:200] for e in self.pin_errors][:10], "since": _iso(self.since),
                "at": _iso(now), "refused": dict(sorted(self.refused.items())),
                "rate": {"per_card": reg.PER_CARD, "per_hour": reg.PER_HOUR,
                         "last": _iso(last) if last else "", "next": _iso(last + reg.HOUR) if last else ""},
                "verbs": sorted(EXECUTED)}
        doc = ir.sign("status", body, self.signer)
        path = ir.receipts_dir(self.root) / ir.STATUS_NAME
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        channel_reader.write_file(path, json.dumps(doc, sort_keys=True), mode=0o644)
        self._sweep(at)
        return doc

    def _sweep(self, at: float) -> None:
        """Receipts whose request is gone removed RECEIPT_KEEP_S after their last writing — a receipt ``done``,
        DONE_KEEP_S (IR1cq): its way back stays asked while the register keeps the verb. The judged forgotten
        with them."""
        try:
            entries = list(os.scandir(ir.receipts_dir(self.root)))
        except OSError:
            return
        done: dict[str, tuple[tuple, bool]] = {}
        for e in entries:
            service, _, rest = e.name.partition("-")
            if service not in iq.SERVICES or not e.name.endswith(".json"):
                continue
            try:
                st = e.stat(follow_symlinks=False)
                if at - st.st_mtime < RECEIPT_KEEP_S:
                    continue
                if (iq.request_dir(service, self.root) / rest).exists():
                    continue
                if at - st.st_mtime < DONE_KEEP_S and self._done(e.name, st, done):
                    continue
                os.unlink(e.path)
            except OSError:
                continue
        self._done_read = done
        cutoff = at - RECEIPT_KEEP_S
        self._judged = {k: v for k, v in self._judged.items() if v > cutoff}

    def _done(self, name: str, st: os.stat_result, done: dict) -> bool:
        """IR1cq: whether the receipt says ``done``, read by ``identity_receipts.said`` under identity's own key —
        once per version of its file (its inode, mtime, ctime and size; ``done``, this sweep's). Unreadable, of
        another key: not done, swept."""
        version = (st.st_ino, st.st_mtime_ns, st.st_ctime_ns, st.st_size)
        held = self._done_read.get(name)
        if held is None or held[0] != version:
            service, _, rest = name.partition("-")
            doc, _why = ir.said(service, rest[:-5], public=self.signer.public, root=self.root)
            held = (version, doc is not None and doc["state"] == "done")
        done[name] = held
        return held[1]

    def run_forever(self) -> None:
        self.recover()
        self.status(self.clock(), force=True)
        while True:
            try:
                self.poll()
            except Exception as exc:
                self.say(f"identity: pass in error — {type(exc).__name__}: {_masked(exc)}")
            time.sleep(POLL_S)


def build(signer, environ=None, root=None) -> IdentityExecutor:
    """The executor and its real ports: its certificate, its contract read (``Passive`` raised), Graph, the
    workspace, the enrolment read with its own identity — never DefaultAzureCredential."""
    import dataclasses

    from eregion_core import identity_tenant, never_target
    from eregion_core.inscription import GraphEnrollment, IdentityScope
    from glorfindel.providers.azure import identity_contract
    from glorfindel.providers.azure.entra_write import GraphWriter
    from glorfindel.providers.azure.identity_evidence import EvidenceReader
    env = os.environ if environ is None else environ
    credential = identity_contract.executor_credential(env)
    never = never_target.of_tenant(iq.EXECUTOR_TENANTS[0], env)
    identity_contract.start(env=env, credential=credential, never=never)
    tenant, _ = identity_tenant.read(env)
    scope = dataclasses.replace(IdentityScope.for_test_tenant(env), never=never)
    enrolment = GraphEnrollment(scope=scope, credential=credential)
    pins, wrong = aq.parse_pins(env.get(aq.KEYS_ENV, ""))
    return IdentityExecutor(
        signer, graph=GraphWriter(credential), enrolment=enrolment.read,
        evidence=EvidenceReader(credential, tenant).holds,
        contract=lambda: identity_contract.check(env=env, credential=credential, never=never), scope=scope,
        watch_public=watch_key.parse_pin(env.get(watch_key.KEY_ENV, ""))[0], operator_pin=iop.pinned(env)[0],
        root=root, pins=pins, pin_errors=wrong, say=lambda m: print(m, flush=True), environ=env)


def main(argv: list[str] | None = None) -> int:
    """``python -m glorfindel.identity_executor [<runs>]``: the executor, or its refusal to start."""
    import sys
    from glorfindel.providers.azure.identity_contract import Passive
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path(args[0]) if args else None
    why = startup_refusal()
    if why:
        print(f"✗ identity: {why}", file=sys.stderr)
        return 1
    try:
        fd = hold()
    except SecondExecutor as exc:
        print(f"✗ identity: {exc}", file=sys.stderr)
        return 1
    try:
        signer = watch_key.load_or_create(iq.executor_dir(), name=watch_key.IDENTITY_KEY_FILE)
        executor = build(signer, root=root)
    except Passive as exc:
        print(f"✗ identity: passive — {exc}", file=sys.stderr)
        os.close(fd)
        return 1
    except Exception as exc:
        print(f"✗ identity: not started — {type(exc).__name__}: {_masked(exc)}", file=sys.stderr)
        os.close(fd)
        return 1
    print(f"identity: runs/console/identity → runs/identity (key {signer.fingerprint}); one verb per card, one "
          "an hour for the test tenant", flush=True)
    # IR1d r1: the public half alone, the line the watch pins (make imladris-identity-key prints the same).
    print(f"identity: to pin at the watch — {ir.KEY_ENV}={watch_key.public_text(signer.public)}", flush=True)
    executor.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
