"""IR1cd (#1505; docs/design/reponse-identite.md §3.2, §3.3, §9.5, §9.14): the identity executor's own queue —
the proposal the watch signs on an identity card, the console's request, its verification and the executor's
register of nonces. Modelled on the restore's queue (``restore_queue``): the watch never reads it, it holds
no verb of identity and never will (§3.3); ``identity`` (IR1cf, glorfindel/identity_executor.py) alone reads it.

**A proposal** (§3.2, point 2) is what the watch signs on an ``identity_change`` card for each verb of its plan
the executor may do (``proposal_fields``): with its own key (SEC19), under the action queue's domain
(``eregion.action-queue/1``), ``kind: "proposal"`` and ``plane: "identity"`` — signed, with exactly
``PROPOSAL_FIELDS``: never read as a proposal of a VM's action (whose fields are others), nor the reverse. It
says what the plan says, taken from the watch's own plan (never from a card read in the store): the verb, its
weight (``heavy``: the operator's key, IR1ch; ``light``: one click), its target (the principal's object id, its
application's object id and client id, its name), the tenant (``dir_tenant``: the test tenant, the only one an
executor acts in for the 1.0, §9.11), and the evidence (``CorrelationId``, ``EventId``). A card holds them in
``identity_proposals``.

**A request** (§9.5, step 5) is one JSON file the console writes in ``runs/console/identity/<id>.json``:
exactly ``REQUEST_FIELDS``, at most ``MAX_BYTES``, signed by the console's key — its key of the action queue
(decision Q1 of FS1) — under its own domain, ``DOMAIN_REQUEST``: an identity request never reads as an
action's, a restore's, an operator's approval, nor the reverse. It names the card and the digest of the
proposal it answers, the verb (the proposal's, or its way back: ``UNDO``), the tenant and the target as the
proposal says them. It lives ``MAX_LIFETIME_S`` (15 minutes, not the action queue's 120 s): long enough for the
operator to open a terminal and make his gesture (``make identity-act``, IR1ch), whose approval lands beside
it, ``<id>.operator.json`` — never one of the requests ``waiting`` names.

**The verification** (``verify``), from the cheapest to the dearest, no network, no call to the cloud: the
switch (``EREGION_IDENTITY_QUEUE``, off by default, Q9.5) → read bounded, the form → a signature → the key
pinned for this directory → the signature holds → the service → the time → the rate → the nonce, claimed in
the executor's own register (``request:<id>``, beside the operator's ``operator:<nonce>``), written durably
before anything runs → the verb, out of a closed list and allowed to this service: **the bot is allowed
none** (decision Q5 of 05/11: it shows, it never acts — a request in its directory is refused,
``verb_not_allowed``, critical) → the identifiers in ASCII. Then ``proposal_refusal`` binds the request to its
card (§2.8, step 10). The executor's guards (the tenant, the enrolment, never_target, the operator's gesture,
the evidence read again, the state) are IR1cf's: their codes are here (``REFUSALS``), one closed list.

D1: the shared core — the console, the watch and the executor read this module, none importing another.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

from eregion_core import action_queue as aq
from eregion_core import watch_key

_log = logging.getLogger(__name__)
VERSION = 1
DOMAIN_REQUEST = "eregion.identity-request/1"
KIND = "identity_request"
PLANE = "identity"
SUBDIR = "identity"                 # runs/console/identity/: the console's requests, the operator's approvals
CARD_FIELD = "identity_proposals"   # where a card holds the watch's proposals
CARD_TYPE = "identity_change"

# The closed list of identity verbs (§3.3, decision Q2 of 05/11) — glorfindel.response.policy.IDENTITY_ACTIONS,
# the same (tests/unit/test_identity_queue_watch.py). Never one of the action queue's.
VERBS = ("entra_remove_credential", "entra_restore_credential", "entra_disable_principal",
         "entra_enable_principal", "entra_revoke_sessions", "entra_disable_user", "entra_enable_user")
# A verb's way back, asked on the proposal of the verb it undoes (§9.2: the principal enabled again, one click).
UNDO = {"entra_disable_principal": "entra_enable_principal", "entra_disable_user": "entra_enable_user",
        "entra_remove_credential": "entra_restore_credential"}
# What each service may ask (§3.2, decision Q5 of 05/11): the console, every verb; the bot, none.
SERVICES = aq.SERVICES
SERVICE_VERBS = {"console": frozenset(VERBS), "bot": frozenset()}
WEIGHTS = ("heavy", "light")
# The tenants an executor acts in: the test tenant alone for the 1.0 (§9.2, §9.11). A card of the watch's own
# tenant ("") gets no proposal: no executor takes it.
EXECUTOR_TENANTS = ("dir_tenant",)

REQUEST_FIELDS = ("v", "kind", "id", "service", "by", "verb", "tenant", "target", "card", "issued_at",
                  "expires_at", "key", "sig")
PROPOSAL_FIELDS = ("v", "kind", "plane", "card", "item", "verb", "weight", "tenant", "target", "evidence",
                   "issued_at", "seq", "key", "sig")
TARGET_FIELDS = ("type", "id", "application", "app_id", "name")
EVIDENCE_FIELDS = ("correlation_id", "event_id")
MAX_BYTES = aq.MAX_BYTES
# IR1cd (§9.14): 15 minutes — the operator's gesture takes a terminal, the request shown, a name typed; his
# approval lives 5 minutes of its own (identity_operator.MAX_LIFETIME_S), within this one.
MAX_LIFETIME_S = 900
SKEW_S = aq.SKEW_S                  # the console and identity: one host
RATE_PER_MIN = 6                    # an identity verb is a rare gesture: six a minute, at most
NAME_MAX = 200
# IR1cf: the oldest proposal identity acts on, from its signed `issued_at` — a card never folds, the watch never
# signs it again (§9.14): its evidence ages, the executor bounds it.
PROPOSAL_MAX_AGE_S = 24 * 3600
# IR1cf: the days identity reads the evidence again over (the workspace's ``timespan``, P3D, ending now) — for the
# verb and for its way back alike (glorfindel/providers/azure/identity_evidence.py reads it from here). IR1cq r1
# (#1827): the console offers the way back only while the proposal's line is that young, less
# ``EVIDENCE_MARGIN_S`` (a request's life, 15 min, then identity's read; the clocks) — past it, identity would
# refuse it ``evidence_mismatch``, a critical card: a human's gesture then. The proposal's ``issued_at`` alone (the
# line's time not read on the card): the line may precede the signature by the rule's window, ``EVIDENCE_LEAD_S``.
EVIDENCE_DAYS = 3
EVIDENCE_MARGIN_S = 3600
EVIDENCE_LEAD_S = 3600
FLAG_ENV = "EREGION_IDENTITY_QUEUE"

_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_TENANT = re.compile(r"[a-z0-9_-]{1,64}")

# The tests point it at their own tmp dir (tests/unit/conftest.py): never the operator's.
EXECUTOR_DIR: Path | None = None


def enabled(environ=None) -> bool:
    """The console deposits an identity request, and ``identity`` takes one, only behind
    ``EREGION_IDENTITY_QUEUE=1`` — false by default, whatever ``EREGION_ACTION_QUEUE`` says (Q9.5)."""
    return (os.environ if environ is None else environ).get(FLAG_ENV, "") == "1"


_SHARED = ("malformed", "unsigned", "no_key_pinned", "unknown_key", "bad_signature", "wrong_service",
           "not_yet_valid", "too_long", "expired", "replayed", "seen_store_unavailable", "unknown_verb",
           "verb_not_allowed", "rate_limited", "proposal_missing", "proposal_mismatch", "proposal_consumed",
           "card_not_pending", "not_ascii")
REFUSALS = {code: aq.REFUSALS[code] for code in _SHARED}
REFUSALS.update({
    "queue_off": f"{FLAG_ENV} is not 1: the identity queue is off (Q9.5) — nothing is deposited, nothing is taken",
    "too_long": f"valid for more than {MAX_LIFETIME_S} s",
    "unknown_verb": "a verb out of the closed list of identity verbs",
    "verb_not_allowed": "a verb this service may not ask — the bot shows an identity card, it never asks a verb",
    "rate_limited": f"more than {RATE_PER_MIN} identity requests of this service in a minute",
    # IR1cd, review 1: the way back is asked only once the verb it undoes ran on this proposal.
    "nothing_to_undo": "the way back of a verb this proposal never ran: nothing to undo",
    # §3.3: the executor's guards (IR1cf) — their codes, one closed list.
    "not_enrolled": "the target is not enrolled (its two halves, Entra and ARM, read now)",
    "zone": "the target's zone does not allow this verb",
    "never_target": "the target is an identity never targeted (never_target): never an operator, the defense",
    "operator_gesture_missing": ("a heavy verb without the operator's approval, or the name typed is not the "
                                 "name read in Graph: make identity-act on the workstation"),
    "evidence_mismatch": "the evidence read again in the workspace does not say what the proposal says",
    "nothing_to_do": "the target is already in the state the verb leaves it in: nothing done",
    "beyond_contract": "the executor holds a right beyond its contract: passive",
    # IR1cf (#1603): the executor's own, beside §3.3's (docs/design/reponse-identite.md §9.14).
    "not_executed": "a verb identity does not execute in the 1.0 (§9.10, Q9.1): only entra_disable_principal "
                    "and its way back",
    "proposal_too_old": (f"the watch signed this proposal more than {PROPOSAL_MAX_AGE_S // 3600} h ago: its "
                         "evidence is too old to act on — a human's step now"),
    "name_not_unique": ("the name read in Graph is held by more than one principal of the tenant: the name "
                        "the operator typed could name another — nothing done"),
    "unreadable": "Graph or the workspace could not be read now (a right, an error, a delay): nothing done",
    "card_rate": "one verb per card (§9.4, option C of 04/12): this card's verb ran already — its way back alone remains",
    "tenant_rate": ("one identity verb per hour for the whole test tenant (§9.4, option C of 04/12): ask again "
                    "at the end of the hour — a way back after a disabling waits for it too"),
    "register_unavailable": ("identity's register of executions (~/.eregion/identity/executions.json) cannot "
                             "be read or written: nothing runs until it can"),
})
# The refusals that say someone writes in the identity queue who should not, or aims at what is never a
# target: a card decided by the code, never by a model (IR1cf writes it).
CRITICAL = frozenset({"unsigned", "unknown_key", "bad_signature", "wrong_service", "replayed",
                      "verb_not_allowed", "never_target", "evidence_mismatch"})
PIN_GESTURE = aq.PIN_GESTURE.replace("at the watch", "at identity (and the watch)")


class Refused(Exception):
    """An identity request the executor does not take: ``code`` (one of ``REFUSALS``), its reason said."""

    def __init__(self, code: str, detail: str = ""):
        if code not in REFUSALS:
            raise ValueError(f"not a refusal of the identity queue: {code!r}")
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {self.reason}")

    @property
    def reason(self) -> str:
        return self.detail or REFUSALS[self.code]

    @property
    def critical(self) -> bool:
        return self.code in CRITICAL


@dataclass(frozen=True)
class Request:
    """An identity request verified up to its identifiers."""
    id: str
    service: str
    by: dict
    verb: str
    tenant: str
    target: str
    card_id: str
    proposal: str
    issued_at: datetime
    expires_at: datetime
    key: str


def executor_dir() -> Path:
    """``identity``'s own directory (IR1ci: ``~/.eregion/identity``, mounted by it alone): its register of
    nonces, beside its certificate — never under ~/.glorfindel nor runs/."""
    return EXECUTOR_DIR if EXECUTOR_DIR is not None else Path.home() / ".eregion" / "identity"


def request_dir(service: str, root=None) -> Path:
    """``runs/<service>/identity/``: the service's own directory of runs/ (SEC18)."""
    return aq.request_dir(service, root).parent / SUBDIR


# ── The proposal the watch signs on an identity card ───────────────────────────────────

def _id_or_empty(value) -> str | None:
    text = str(value or "")
    return text if text == "" or _GUID.fullmatch(text) else None


def proposal_fields(card_id: str, plan, item) -> dict | None:
    """What the watch proposes for one item of its own plan (§3.2, point 2): the verb, its weight, its target and
    the evidence, as the plan says them — None when the executor may not do it: a human's step, a verb out of
    the list, a weight not said, a tenant no executor acts in, a target whose object id is not read."""
    if not isinstance(plan, Mapping) or not isinstance(item, Mapping):
        return None
    if plan.get("tenant") not in EXECUTOR_TENANTS:
        return None
    if item.get("by") != "executor" or item.get("verb") not in VERBS or item.get("weight") not in WEIGHTS:
        return None
    t = item.get("target") if isinstance(item.get("target"), Mapping) else {}
    ids = {f: _id_or_empty(t.get(f)) for f in ("id", "application", "app_id")}
    if not ids["id"] or None in ids.values():
        return None
    kind = str(t.get("type") or "")
    evidence = {"correlation_id": str(plan.get("correlation_id") or "")[:120],
                "event_id": str(plan.get("event_id") or "")[:240]}
    if not kind.isascii() or len(kind) > 40 or not all(v.isascii() for v in evidence.values()):
        return None
    n = item.get("n")
    return {"card": str(card_id), "item": n if isinstance(n, int) and not isinstance(n, bool) else 0,
            "verb": item["verb"], "weight": item["weight"], "tenant": plan["tenant"],
            "target": {"type": kind, **ids, "name": str(t.get("name") or "")[:NAME_MAX]},
            "evidence": evidence}


def sign_proposal(fields: Mapping, signer: watch_key.Signer, at: datetime) -> dict:
    """The proposal the watch joins to an identity card, signed by its key with its counter, under the action
    queue's domain, ``plane: "identity"`` signed with the rest."""
    return aq.sign_watch("proposal", {
        "plane": PLANE, **{f: fields[f] for f in ("card", "item", "verb", "weight", "tenant", "target", "evidence")},
        "issued_at": aq._iso(at), "seq": signer.next_seq(at),
    }, signer)


def consumed_key(request: Request) -> str:
    """What the executor's register of executions holds for a request: its proposal and its verb — a verb and
    its way back are two executions of one proposal, each once."""
    return f"{request.proposal}|{request.verb}"


def proposal_refusal(card, request: Request, *, watch_public: bytes, consumed=frozenset()) -> dict:
    """§2.8, step 10, for an identity request: the card still waits, is an identity card, carries the proposal
    this watch signed that the request names, for this verb (or its way back), this tenant and this target —
    never executed (``consumed``: ``consumed_key``). The proposal, or ``Refused``."""
    if not isinstance(card, dict) or card.get("id") != request.card_id:
        raise Refused("card_not_pending", "no card of this id waits")
    if card.get("status") != "pending":
        raise Refused("card_not_pending")
    proposals = card.get(CARD_FIELD) if card.get("escalation_type") == CARD_TYPE else None
    if not isinstance(proposals, list) or not proposals:
        raise Refused("proposal_missing", "no identity proposal of the watch on this card")
    proposal = next((p for p in proposals if isinstance(p, dict) and aq.digest(p) == request.proposal), None)
    if proposal is None:
        raise Refused("proposal_mismatch", "the request names another proposal than the card's")
    if set(proposal) != set(PROPOSAL_FIELDS) or proposal.get("v") != VERSION or proposal.get("plane") != PLANE:
        raise Refused("proposal_mismatch", "the card's proposal is not one the watch writes for an identity")
    why = aq.watch_refusal(proposal, "proposal", watch_public)
    if why:
        raise Refused("proposal_mismatch", f"the card's proposal: {why}")
    if proposal["card"] != card["id"]:
        raise Refused("proposal_mismatch", "the proposal was signed for another card")
    if request.verb not in (proposal["verb"], UNDO.get(proposal["verb"])):
        raise Refused("proposal_mismatch", f"the card proposes no {request.verb}")
    target = proposal["target"] if isinstance(proposal["target"], dict) else {}
    if request.target != target.get("id") or request.tenant != proposal["tenant"]:
        raise Refused("proposal_mismatch", "the request aims at another target or tenant than the proposal")
    if consumed_key(request) in consumed:
        raise Refused("proposal_consumed")
    # The way back (light: one click, no operator's key) only once its verb ran on this very proposal — never
    # the enabling of a principal disabled by hand or by another card, never a way back that burns the real one.
    if request.verb != proposal["verb"] and f"{request.proposal}|{proposal['verb']}" not in consumed:
        raise Refused("nothing_to_undo")
    return proposal


# ── The request ─────────────────────────────────────────────────────────────────────

def new_request(signer: watch_key.Signer, *, service: str, verb: str, tenant: str, target: str,
                card: tuple[str, str], by: Mapping[str, str] | None = None, now: datetime | None = None,
                lifetime_s: float = MAX_LIFETIME_S, nonce: str | None = None) -> dict:
    """An identity request, signed by ``signer`` (the service's key) under DOMAIN_REQUEST: ``card``, the card's
    id and the digest of the proposal it answers."""
    import secrets
    now = now or datetime.now(timezone.utc)
    body = {
        "v": VERSION, "kind": KIND, "id": nonce or secrets.token_hex(16), "service": service,
        "by": {f: str((by or {}).get(f, "")) for f in aq.BY_FIELDS}, "verb": verb, "tenant": tenant,
        "target": target, "card": {"id": card[0], "proposal": card[1]},
        "issued_at": aq._iso(now), "expires_at": aq._iso(now + timedelta(seconds=lifetime_s)),
        "key": signer.fingerprint,
    }
    body["sig"] = signer.sign(DOMAIN_REQUEST, body)
    return body


def _form(doc: dict) -> tuple[datetime, datetime]:
    """Exactly its fields, each of its kind (``key`` and ``sig``: the signature's step)."""
    extra = sorted(set(doc) - set(REQUEST_FIELDS))
    if extra:
        raise Refused("malformed", f"a field it never holds: {', '.join(str(f)[:40] for f in extra)}")
    missing = [f for f in REQUEST_FIELDS if f not in doc and f not in aq.SIGNATURE_FIELDS]
    if missing:
        raise Refused("malformed", f"lacks {', '.join(missing)}")
    if isinstance(doc["v"], bool) or doc["v"] != VERSION:
        raise Refused("malformed", f"not version {VERSION}")
    if doc["kind"] != KIND:
        raise Refused("malformed", "not an identity request (kind)")
    if not isinstance(doc["id"], str) or not aq._ID.fullmatch(doc["id"]):
        raise Refused("malformed", "its id is not 128 bits in hex")
    for name in ("service", "verb", "tenant", "target"):
        if not isinstance(doc[name], str):
            raise Refused("malformed", f"{name} is not a string")
    card = doc["card"]
    if not isinstance(card, dict) or set(card) != set(aq.CARD_FIELDS) or not isinstance(card["id"], str) \
            or not card["id"]:
        raise Refused("malformed", "an identity verb goes through its card: card is not its id and its proposal")
    if not isinstance(card["proposal"], str) or not aq._DIGEST.fullmatch(card["proposal"]):
        raise Refused("malformed", "card's proposal is not sha256:<64 hex>")
    by = doc["by"]
    if not isinstance(by, dict) or set(by) != set(aq.BY_FIELDS) or not all(isinstance(v, str) for v in by.values()):
        raise Refused("malformed", f"by is not exactly {', '.join(aq.BY_FIELDS)}, as strings")
    try:
        issued = aq._time(doc["issued_at"], "issued_at")
        expires = aq._time(doc["expires_at"], "expires_at")
    except aq.Refused as r:
        raise Refused("malformed", r.reason) from None
    if expires <= issued:
        raise Refused("malformed", "expires_at is not after issued_at")
    if "key" in doc and not isinstance(doc["key"], str):
        raise Refused("malformed", "key is not a string")
    if doc.get("sig") is not None and "key" not in doc:
        raise Refused("malformed", "signed without naming its key")
    return issued, expires


def _signed_by(doc: dict, service: str, pins: Mapping[str, bytes]) -> str:
    """The key that signed ``doc``, the one pinned for ``service`` — or ``Refused``."""
    if doc.get("sig") is None:
        raise Refused("unsigned", "unsigned: someone writes in this service's identity queue without its key")
    pin = pins.get(service)
    if pin is None:
        raise Refused("no_key_pinned", f"no key pinned for the {service}: {PIN_GESTURE}")
    want, said = watch_key.fingerprint(pin), doc["key"]
    if said != want:
        for other, key in pins.items():
            if other != service and watch_key.fingerprint(key) == said and watch_key.holds(key, DOMAIN_REQUEST, doc):
                raise Refused("wrong_service", f"signed by the {other}'s key, in the {service}'s identity queue")
        raise Refused("unknown_key", f"signed by another key ({watch_key._short(said)}) than the one pinned for "
                                     f"the {service} ({watch_key._short(want)}): a key drawn again, or another hand")
    if not watch_key.holds(pin, DOMAIN_REQUEST, doc):
        raise Refused("bad_signature")
    if doc["service"] != service:
        raise Refused("wrong_service", f"a request of {str(doc['service'])[:20]!r} in the {service}'s identity queue")
    return said


def verify(data, *, name: str, service: str, pins: Mapping[str, bytes], now: datetime, seen, rate,
           environ=None) -> Request:
    """An identity request read from ``runs/<service>/identity/<name>.json``, verified — or ``Refused``.
    ``name``: the id its file is named by — the one ``waiting`` gave, the one its approval (``<name>.operator.json``)
    and its receipt go by; a request whose signed ``id`` is not it is refused before the rate and the nonce (its
    nonce stays free). ``pins``: the services' keys ``identity`` pins (``action_queue.pinned_keys``, its own
    environment), never a key read in the queue. No network, no call to the cloud; ``seen`` (the executor's
    register) is written before anything runs: ``identity`` verifies a heavy verb's request once the operator's
    approval is beside it."""
    if service not in SERVICES:
        raise ValueError(f"not a service of the identity queue: {service!r}")
    if not enabled(environ):
        raise Refused("queue_off")
    try:
        doc = aq._parse(data)
    except aq.Refused as r:
        raise Refused("malformed", r.reason) from None
    issued, expires = _form(doc)
    if doc["id"] != name:
        raise Refused("malformed", "its name is not its nonce: the request is filed under another id than the "
                                   "one it signs")
    said = _signed_by(doc, service, pins)
    if issued - now > timedelta(seconds=SKEW_S):
        raise Refused("not_yet_valid", f"issued {(issued - now).total_seconds():.0f} s ahead of the executor's "
                                       f"clock (at most {SKEW_S} s)")
    if expires - issued > timedelta(seconds=MAX_LIFETIME_S):
        raise Refused("too_long", f"valid for {(expires - issued).total_seconds():.0f} s (at most {MAX_LIFETIME_S} s)")
    if now >= expires:
        raise Refused("expired", f"expired {(now - expires).total_seconds():.0f} s ago: never acted on late")
    if not rate.take(service, now):
        raise Refused("rate_limited")
    try:
        fresh = seen.claim(f"request:{doc['id']}", expires + timedelta(seconds=SKEW_S), now)
    except (OSError, ValueError) as e:
        raise Refused("seen_store_unavailable", f"{REFUSALS['seen_store_unavailable']} ({str(e)[:120]})") from None
    if not fresh:
        raise Refused("replayed")
    verb = doc["verb"]
    if verb not in VERBS:
        raise Refused("unknown_verb", f"{verb[:40]!r} is not an identity verb")
    if verb not in SERVICE_VERBS.get(service, frozenset()):
        raise Refused("verb_not_allowed", f"the {service} may not ask {verb}")
    card = doc["card"]
    for name, value in (("tenant", doc["tenant"]), ("target", doc["target"]), ("card", card["id"])):
        if not value.isascii():
            raise Refused("not_ascii", f"{name} carries a character out of ASCII: never an identifier")
    if not _TENANT.fullmatch(doc["tenant"]) or not _GUID.fullmatch(doc["target"]):
        raise Refused("malformed", "the tenant is not a tenant's name, or the target not an object id")
    return Request(id=doc["id"], service=service, by=dict(doc["by"]), verb=verb, tenant=doc["tenant"],
                   target=doc["target"], card_id=card["id"], proposal=card["proposal"], issued_at=issued,
                   expires_at=expires, key=said)


def seen_file() -> aq.SeenFile:
    """``identity``'s register of nonces — its own, beside its certificate, never the watch's; the operator's
    approvals claim theirs in it too (``operator:<nonce>``, IR1ch)."""
    return aq.SeenFile(executor_dir() / "seen.json")


def rate() -> aq.Rate:
    return aq.Rate(RATE_PER_MIN)


# ── The console's side: deposit, list, withdraw ────────────────────────────────────────

def deposit(service: str, *, card_id: str, proposal: Mapping, by: Mapping[str, str], verb: str = "",
            root=None, environ=None) -> dict:
    """A click on a card's identity proposal as a request, signed by the service's key, written in
    ``runs/<service>/identity/<id>.json`` (beside, then renamed; 0600) and never awaited: ``{"request": id}``, or
    ``{"error": …}`` — the switch off, a service that may ask no identity verb (the bot), a verb the proposal does
    not carry. ``verb``: "" for the proposal's, or its way back (``UNDO``)."""
    from eregion_core import channel_reader
    if not enabled(environ):
        return {"error": REFUSALS["queue_off"]}
    if service not in SERVICES or not SERVICE_VERBS.get(service):
        return {"error": f"the {service} may ask no identity verb: {REFUSALS['verb_not_allowed']}"}
    said = str(proposal.get("verb") or "")
    verb = verb or said
    target = proposal.get("target") if isinstance(proposal.get("target"), Mapping) else {}
    if verb not in (said, UNDO.get(said)) or verb not in SERVICE_VERBS[service]:
        return {"error": f"the proposal carries no {verb[:40]!r}"}
    try:
        signer = aq.load_service_key(service)
    except watch_key.KeyUnavailable as e:
        return {"error": f"the {service}'s key of the action queue is unavailable: {e}"}
    sweep_requests(service, root)
    request = new_request(signer, service=service, verb=verb, tenant=str(proposal.get("tenant") or ""),
                          target=str(target.get("id") or ""), card=(str(card_id), aq.digest(dict(proposal))), by=by)
    directory = request_dir(service, root)
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        channel_reader.write_file(directory / f"{request['id']}.json", json.dumps(request, separators=(",", ":")),
                                  mode=0o600)
    except OSError as e:
        return {"error": f"the identity request could not be written in runs/{service}/{SUBDIR}/: {e}"}
    return {"request": request["id"]}


SCAN_MAX = 4096        # the entries of a directory looked at, at most: six a minute for fifteen minutes is 90


def waiting(service: str, root=None, limit: int = 64, *, after: str = "", now: float | None = None) -> list[str]:
    """The ids of the service's identity requests in its directory, in their order (sorted), the first
    ``limit`` after ``after`` — the reader passes the last id it got to go on, "" to start again: a batch of
    requests that stay (a heavy verb waiting for its gesture) never hides the next ones. The requests alone:
    a regular file named ``<id>.json`` (never a link, nor a directory), not past its longest life by its time of
    writing (``MAX_LIFETIME_S`` and the skew) — an operator's approval beside one (``<id>.operator.json``) is
    never one. At most ``SCAN_MAX`` entries looked at."""
    import stat as _stat
    import time as _time
    now = _time.time() if now is None else now
    ids = []
    try:
        with os.scandir(request_dir(service, root)) as it:
            for n, e in enumerate(it):
                if n >= SCAN_MAX:
                    break
                stem = e.name[:-5] if e.name.endswith(".json") else ""
                if not aq._ID.fullmatch(stem) or stem <= after:
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if _stat.S_ISREG(st.st_mode) and now - st.st_mtime <= MAX_LIFETIME_S + SKEW_S:
                    ids.append(stem)
    except OSError:
        return []
    return sorted(ids)[:limit]


REQUEST_KEEP_S = aq.REQUEST_KEEP_S     # an hour: far past a request's life (15 min) and its approval's (5 min)


def sweep_requests(service: str, root=None, keep_s: float = REQUEST_KEEP_S, now: float | None = None) -> int:
    """IR1cf (#1603; §9.14, « IR1ce ou IR1cf »): the service's identity requests, and the approvals beside them,
    written more than ``keep_s`` ago, removed — ``waiting`` passes them over, but ``SCAN_MAX`` counts every entry
    of the directory before any filter: never swept, the old ones would hide the new. The service sweeps its own
    directory as it deposits (``identity`` mounts it read-only). Regular files alone, never through a link. Never
    raises; how many removed."""
    import stat as _stat
    import time as _time
    now = _time.time() if now is None else now
    n = 0
    try:
        with os.scandir(request_dir(service, root)) as it:
            for e in it:
                stem = e.name[:-len(".operator.json")] if e.name.endswith(".operator.json") else e.name[:-5]
                if not e.name.endswith(".json") or not aq._ID.fullmatch(stem):
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                    if _stat.S_ISREG(st.st_mode) and now - st.st_mtime > keep_s:
                        os.unlink(e.path)
                        n += 1
                except OSError:
                    continue
    except OSError:
        return n
    return n


def withdraw(service: str, request_id: str, root=None) -> bool:
    """The service removes its own request once answered — True for the one call that did."""
    if not aq._ID.fullmatch(str(request_id)):
        return False
    try:
        (request_dir(service, root) / f"{request_id}.json").unlink()
    except FileNotFoundError:
        return False
    return True


def own_request(service: str, request_id: str, root=None) -> dict | None:
    """A service's own request as it wrote it — None when gone, or not one."""
    from eregion_core import channel_reader
    if not aq._ID.fullmatch(str(request_id)):
        return None
    try:
        doc = json.loads(channel_reader.read_file(request_dir(service, root) / f"{request_id}.json", MAX_BYTES))
    except (OSError, ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) else None


def requests_of(service: str, root=None) -> list[dict]:
    """IR1ce (#1652): the service's own identity requests still in its directory, as it wrote them, each with
    ``at`` (the time of its writing) — regular files named ``<id>.json`` alone, never through a link, at most
    ``SCAN_MAX`` entries looked at; a file that is not one of its requests is passed over. Never raises."""
    import stat as _stat
    out = []
    try:
        with os.scandir(request_dir(service, root)) as it:
            for n, e in enumerate(it):
                if n >= SCAN_MAX:
                    break
                stem = e.name[:-5] if e.name.endswith(".json") else ""
                if not aq._ID.fullmatch(stem):
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                doc = own_request(service, stem, root) if _stat.S_ISREG(st.st_mode) else None
                if doc is not None and doc.get("id") == stem and isinstance(doc.get("card"), dict):
                    out.append({**doc, "at": st.st_mtime})
    except OSError:
        return out
    return sorted(out, key=lambda d: (d["at"], d["id"]))


def withdraw_cards(service: str, keep, root=None) -> int:
    """IR1ce (#1652; §9.14): a card resolved — closed, acknowledged, replaced, expired, gone — leaves no
    request in the queue: each request of the service whose card ``keep(card_id)`` no longer holds is
    withdrawn, with the operator's approval beside it (``<id>.operator.json``). ``identity`` refuses such a
    request anyway (``card_not_pending``, the card read again before anything runs); withdrawn, nothing of it
    can still leave, nor be shown to ``make identity-act``. How many withdrawn; never raises: a request that
    does not go (a right, a disk) is logged and the next ones still go; a ``keep`` that cannot say (the cards
    unreadable) withdraws nothing more, logged too."""
    n = 0
    for doc in requests_of(service, root):
        try:
            if keep(str(doc["card"].get("id") or "")):
                continue
        except Exception as e:
            _log.warning("identity requests of %s: the cards do not read (%s), nothing more withdrawn",
                         service, type(e).__name__)
            return n
        try:
            (request_dir(service, root) / f"{doc['id']}.operator.json").unlink(missing_ok=True)
            n += withdraw(service, doc["id"], root)
        except OSError as e:
            _log.warning("identity request %s of %s not withdrawn: %s", doc["id"][:8], service, type(e).__name__)
    return n
