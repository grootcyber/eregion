"""FS1i (#1770): a request of Glorfindel's local state — the console and the bot ask, the watch writes.

docs/design/file-actions-signee.md §16. Since FS1i the console and the bot mount ``~/.glorfindel`` read-only:
what they wrote there — a card acknowledged, judged, skipped, its proposed verdict confirmed or refused, a
hypothesis judged, a lesson or a lower threshold accepted, an exception answered, a check of an identity or a door
asked, a proposed rule approved or rejected — is now a request of the action queue, of its own kind
(``state_request``) and its own domain (``eregion.state-request/1``): signed by the service's key, deposited in
its directory (``runs/<service>/queue/``), verified by the watch as every request (§2.8: the form, the key pinned,
the signature, the service, the time, the rate, the nonce — ``action_queue.verify_signed``), then run by the watch
alone (glorfindel/state_requests.py), which replays the store's own guards (a card gone, judged already…) and
writes. Its receipt is the queue's; its ``result`` what the route answered before.

``op`` comes from a closed list (``OPS``), ``args`` its exact fields, each of its kind and bounded — never a free
object. The bot asks the gestures of its buttons only (``SERVICE_OPS``).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from eregion_core import action_queue as aq
from eregion_core import watch_key

KIND = aq.KIND_STATE
DOMAIN = "eregion.state-request/1"
FIELDS = ("v", "kind", "id", "service", "by", "op", "args", "issued_at", "expires_at", "key", "sig")
NOTE_MAX = 300          # a note, as the routes cut it before FS1i
# FS1i r1: the local state's own budget, apart from the actions' and the configuration's (``aq.RATE_PER_MIN``): a
# batch of verdicts never makes a containment or a lift that follows refused ``rate_limited``. Bounded all the same:
# a key taken may flood the watch's store no faster than this.
RATE_PER_MIN = 60
TEXT_MAX = 200          # an id, a verdict, a cause, a hypothesis
# Each operation and its exact arguments, each of its kind: what the routes passed to the store before FS1i.
# ``ack`` on a judgement: the card acknowledged with it, in the same write (the bot's one click, 16/10). Never on the
# Skip: ``escalations.skip`` resolves the card itself (FS1i r2 — a second resolve would only say a failure on a card
# already acknowledged).
OPS: dict[str, dict[str, type]] = {
    "ack": {"card": str},
    "verdict": {"card": str, "verdict": str, "note": str, "cause": str, "ack": bool},
    "confirm_proposed": {"card": str, "note": str, "ack": bool},
    "refuse_proposed": {"card": str, "note": str},
    "skip": {"card": str, "note": str},
    "exception": {"card": str, "answer": str, "note": str},
    "hypothesis": {"card": str, "hypothese": str, "verdict": str, "note": str},
    "lesson": {"card": str, "jours": int, "note": str},
    "threshold": {"card": str, "note": str},
    "identity_check": {"card": str},
    "door_check": {"card": str},
    "approve_rule": {"proposal": str},
    "reject_rule": {"proposal": str},
}
# The console asks them all; the bot what its buttons do (the card's ack, its verdicts, the proposal, the Skip, a
# hypothesis) — never a rule, a lesson, a threshold or an exception, which it never offered.
SERVICE_OPS: dict[str, frozenset[str]] = {
    "console": frozenset(OPS),
    "bot": frozenset({"ack", "verdict", "confirm_proposed", "refuse_proposed", "skip", "hypothesis"}),
}


@dataclass(frozen=True)
class StateRequest:
    """A request of the local state verified up to its operation. ``verb``, ``resource_id``, ``ip``, ``scope``
    and ``card_id`` as the receipts of the queue read them."""
    id: str
    service: str
    by: dict
    op: str
    args: dict
    issued_at: datetime
    expires_at: datetime
    key: str
    verb: str = KIND
    resource_id: str = ""
    ip: str = ""
    scope: str = ""
    proposal: str | None = None

    @property
    def card_id(self) -> str | None:
        card = self.args.get("card")
        return card if isinstance(card, str) and card else None


def new(signer: watch_key.Signer, *, service: str, op: str, args: Mapping, by: Mapping[str, str] | None = None,
        now: datetime | None = None, lifetime_s: float = aq.MAX_LIFETIME_S, nonce: str | None = None) -> dict:
    """A request of the local state, signed by ``signer`` (the service's key) under DOMAIN."""
    import secrets
    now = now or datetime.now(timezone.utc)
    body = {
        "v": aq.VERSION, "kind": KIND, "id": nonce or secrets.token_hex(16), "service": service,
        "by": {f: str((by or {}).get(f, "")) for f in aq.BY_FIELDS}, "op": op, "args": dict(args),
        "issued_at": aq._iso(now), "expires_at": aq._iso(now + timedelta(seconds=lifetime_s)),
        "key": signer.fingerprint,
    }
    body["sig"] = signer.sign(DOMAIN, body)
    return body


def _form(doc: dict) -> tuple[datetime, datetime]:
    """Step 2: exactly its fields, each of its kind."""
    unknown = sorted(set(doc) - set(FIELDS))
    if unknown:
        raise aq.Refused("malformed", "a field it never holds: " + ", ".join(str(f)[:40] for f in unknown))
    missing = [f for f in FIELDS if f not in doc and f not in aq.SIGNATURE_FIELDS]
    if missing:
        raise aq.Refused("malformed", f"lacks {', '.join(missing)}")
    if isinstance(doc["v"], bool) or doc["v"] != aq.VERSION or doc["kind"] != KIND:
        raise aq.Refused("malformed", f"not a request of the local state, version {aq.VERSION}")
    if not isinstance(doc["id"], str) or not aq._ID.fullmatch(doc["id"]):
        raise aq.Refused("malformed", "its id is not 128 bits in hex")
    for name in ("service", "op"):
        aq._str(doc, name)
    if not isinstance(doc["args"], dict):
        raise aq.Refused("malformed", "args is not an object")
    by = doc["by"]
    if not isinstance(by, dict) or set(by) != set(aq.BY_FIELDS) or not all(isinstance(v, str) for v in by.values()):
        raise aq.Refused("malformed", f"by is not exactly {', '.join(aq.BY_FIELDS)}, as strings")
    issued, expires = aq._time(doc["issued_at"], "issued_at"), aq._time(doc["expires_at"], "expires_at")
    if expires <= issued:
        raise aq.Refused("malformed", "expires_at is not after issued_at")
    if "key" in doc and not isinstance(doc["key"], str):
        raise aq.Refused("malformed", "key is not a string")
    if doc.get("sig") is not None and "key" not in doc:
        raise aq.Refused("malformed", "signed without naming its key")
    return issued, expires


def args_refusal(op: str, args: dict) -> str:
    """Why these are not exactly the operation's arguments — "" when they are: each field of its kind (a bool
    is no number), a text bounded, an id never empty."""
    spec = OPS[op]
    if set(args) != set(spec):
        return f"args of {op} are exactly {', '.join(spec)}"
    for name, kind in spec.items():
        value = args[name]
        if kind is int and (isinstance(value, bool) or not isinstance(value, int)):
            return f"{name} is not a whole number"
        if kind is not int and not isinstance(value, kind):
            return f"{name} is not a {kind.__name__}"
        if kind is str and len(value) > (NOTE_MAX if name == "note" else TEXT_MAX):
            return f"{name} is longer than it may be"
        # FS1i r3 (XR): an id, a verdict, a cause… is said back in the watch's refusals, on its terminal and in
        # Discord — never a control character (an escape sequence from a console taken). Refused, never quoted.
        if kind is str and name != "note" and not value.isprintable():
            return f"{name} holds a character that is not printable"
    for name in ("card", "proposal"):
        if name in spec and not args[name].strip():
            return f"{name} is empty"
    return ""


def verify(data, *, service: str, pins: Mapping[str, bytes], now: datetime, seen: aq.Seen,
           rate: aq.Rate) -> StateRequest:
    """§2.8, steps 2 to 9, for a request of the local state: its form, then the steps every request of the queue
    holds (``aq.verify_signed``, under DOMAIN), then the operation — of the closed list, allowed to this service,
    with exactly its arguments."""
    if service not in aq.SERVICES:
        raise ValueError(f"not a service of the queue: {service!r}")
    doc = aq._parse(data)
    issued, expires = _form(doc)
    said = aq.verify_signed(doc, DOMAIN, service=service, pins=pins, now=now, seen=seen, rate=rate,
                            issued=issued, expires=expires)
    op = doc["op"]                                                  # 9. the operation
    if op not in OPS:
        raise aq.Refused("unknown_op", f"{op[:40]!r} is not an operation of the local state ({', '.join(OPS)})")
    if op not in SERVICE_OPS.get(service, frozenset()):
        raise aq.Refused("op_not_allowed", f"the {service} may not ask {op}")
    why = args_refusal(op, doc["args"])
    if why:
        raise aq.Refused("malformed", why)
    return StateRequest(id=doc["id"], service=service, by=dict(doc["by"]), op=op, args=dict(doc["args"]),
                        issued_at=issued, expires_at=expires, key=said)


def rate() -> aq.Rate:
    """The watch's counter of the local state's requests: its own, never the actions' (``QueueWatch.state_rate``)."""
    return aq.Rate(RATE_PER_MIN, "requests of the local state")


def deposit(service: str, op: str, args: Mapping, *, by: Mapping[str, str], root=None) -> dict:
    """A service's gesture on the local state as a request of the queue, deposited and never awaited (as
    ``aq.deposit_request``): ``{"request": id}``, or ``{"error": …}`` — the queue off (``aq.QUEUE_OFF``), the key
    unavailable, the file not written. Its fate is read by ``aq.follow``."""
    if not aq.enabled():
        return {"error": aq.QUEUE_OFF, "queue_off": True}
    if op not in OPS or (why := args_refusal(op, dict(args))):
        return {"error": f"not a request of the local state: {op[:40]!r}" if op not in OPS else why}
    try:
        signer = aq.load_service_key(service)
    except watch_key.KeyUnavailable as e:
        return {"error": f"the {service}'s key of the action queue is unavailable: {e}"}
    aq.sweep_requests(service, root)
    request = new(signer, service=service, op=op, args=args, by=by)
    try:
        aq.deposit(request, root)
    except OSError as e:
        return {"error": f"the request could not be written in runs/{service}/queue/: {e}"}
    return {"request": request["id"]}
