"""IR1ch (#1503, docs/design/reponse-identite.md, §9.13): the operator's key, and his approval of a heavy
verb of identity — its format and its verification.

**The gesture** (§3.2, decision Q4 of 05/11; its form fixed by IR1ch). A heavy verb of identity
(``entra_disable_principal`` first, §9.2) is asked in the console, which deposits a request signed by its
own key in ``runs/console/identity/`` (IR1cd). The request alone runs nothing: the operator, on his
workstation — at its keyboard, or from his phone through the workstation's terminal (MOB1) —, runs
``make identity-act REQUEST=<id>`` (``scripts/identity_act.py``). The command reads the request on Imladris by
the pinned SSH, shows it, has him type the target's name, then the first 8 characters of the principal's
object id **as the Discord card shows them** (IR1cm), signs **the request's digest, the name typed and those 8
characters** with his key, and deposits the approval beside the request (``<id>.operator.json``). ``identity``
(IR1cf) verifies it with the key it pins, compares the 8 characters with the object id of **the proposal the
watch signed** (never the console's request), then the name typed with the name it reads in Graph.

**The key** is an Ed25519 pair drawn on the workstation, encrypted by the operator's passphrase
(eregion_core/operator_key.py, Q9.9). Its public half is pinned at ``identity`` only:
``EREGION_OPERATOR_KEY=ed25519:…`` (``KEY_ENV``, ``pinned``) — never read from ``runs/``.

**An approval** is exactly ``FIELDS``: its nonce (``id``, 128 bits), the request it approves (``request``:
its id and the sha256 of its bytes, as read), the name typed (``typed``), the 8 characters of the object id
typed from the Discord card (``target_prefix``, lower case: IR1cm, required — no approval without them), its time (``issued_at``,
``expires_at``, at most ``MAX_LIFETIME_S`` apart), the key's fingerprint and the signature — the domain
``DOMAIN``, a newline, then the canonical JSON of every other field (``watch_key.message``): never one of
the queue's, the restore's, nor the watch's.

**The verification** (``verify``), from the cheapest to the dearest, no network, no call to the cloud: the
form → a signature → the key pinned → the signature holds → the request named, by its id and by the digest
of the very bytes the executor read → the 8 characters typed, against the watch's proposal → the time → the
nonce, claimed in the executor's register before
anything runs. Each refusal is one code of ``REFUSALS``, its reason said.

D1: the shared core — the workstation's command and ``identity`` read this module, neither importing the other.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

from eregion_core import watch_key

VERSION = 1
DOMAIN = "eregion.identity-operator/1"
KIND = "operator_approval"
KEY_ENV = "EREGION_OPERATOR_KEY"
SUFFIX = ".operator.json"           # beside the request: runs/console/identity/<id>.operator.json
FIELDS = ("v", "kind", "id", "request", "typed", "target_prefix", "issued_at", "expires_at", "key", "sig")
REQUEST_FIELDS = ("id", "digest")
TYPED_MAX = 256                     # an Entra display name holds at most 256 characters
# IR1cm (#1611): the first 8 characters of the principal's object id, read on the Discord card the watch sends
# (never the console's), typed by the operator: a console that changed the target is seen by a second channel.
PREFIX_LEN = 8
# IR1cl (#1511, point 4): every approval ``sign`` can write fits, its widest name included — 256 characters
# out of the basic plane, each ``\uXXXX\uXXXX`` (12 bytes) in ASCII JSON, 3.5 KiB in all; ``sign`` checks
# it, and Imladris's deposit (scripts/identity_remote.py, APPROVAL_MAX) takes the same bound.
MAX_BYTES = 4 * 1024
# Two hosts — the workstation signs, Imladris verifies —, both on NTP: a minute of skew tolerated, and five
# minutes of life, enough for the copy and for identity's next look; then the gesture is made again.
MAX_LIFETIME_S = 300
SKEW_S = 60

PIN_GESTURE = (f"pin the operator's public key at identity: {KEY_ENV}=ed25519:… in Imladris's host.env — "
               "`make operator-key` on the workstation prints it")

# Two clocks: the workstation's signs the time, Imladris's judges it. WSL's drifts after a sleep.
CLOCK = ("the workstation's clock is off (compare `date -u` on both hosts; in WSL after a sleep: "
         "`sudo hwclock -s`, or `wsl --shutdown` from Windows)")

_ID = re.compile(r"[0-9a-f]{32}")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_PREFIX = re.compile(r"[0-9a-f]{8}")
_PREFIX_TYPED = re.compile(r"[0-9a-fA-F]{8}")
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


REFUSALS = {
    "malformed": "not an approval of the operator: unreadable, too large, a field more or less, or a value of "
                 "the wrong kind",
    "unsigned": "unsigned: someone wrote an approval without the operator's key",
    "no_key_pinned": f"no operator key pinned: {PIN_GESTURE}",
    "unknown_key": "signed by another key than the operator's pinned one: a key drawn again (pin the new one), "
                   "or another hand",
    "bad_signature": "its signature does not hold: a field changed after it was signed, or a signature made "
                     "for another use",
    "other_request": "it approves another request, or this request's bytes changed after the operator read "
                     "them: nothing the operator saw is run",
    "not_yet_valid": f"issued more than {SKEW_S} s ahead of the executor's clock: {CLOCK}",
    "too_long": f"valid for more than {MAX_LIFETIME_S} s",
    "expired": f"expired: the gesture is made again (make identity-act), or the executor was stopped or slow — or "
               f"{CLOCK}",
    "replayed": "its nonce was already seen: an approval replayed",
    "target_mismatch": "the 8 characters the operator typed from the Discord card are not those of the principal "
                       "the watch proposed: the console showed or asked another target — nothing is run",
    "seen_store_unavailable": "the executor's register of nonces cannot be read or written: no approval is "
                              "taken until it can",
}
# The refusals that say someone writes an approval who should not: a card decided by the code (IR1cf).
# `too_long` (review r2): judged after the signature, it is signed by the operator's key, and the command never
# writes one — a signer changed, or a use outside the command. `target_mismatch` (IR1cm): the operator signed
# another principal than the watch proposed — the console lied to him, or he misread. The clock's refusals
# (`expired`, `not_yet_valid`) stay ordinary: a workstation's clock drifts.
CRITICAL = frozenset({"unsigned", "unknown_key", "bad_signature", "other_request", "replayed", "too_long",
                      "target_mismatch"})


class Refused(Exception):
    """An approval ``identity`` does not take: ``code`` (one of ``REFUSALS``), its reason said."""

    def __init__(self, code: str, detail: str = ""):
        if code not in REFUSALS:
            raise ValueError(f"not a refusal of the operator's approval: {code!r}")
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
class Approval:
    """An approval verified: the request it names, the name typed, when, by which key."""
    id: str
    request_id: str
    request_digest: str
    typed: str
    target_prefix: str
    issued_at: datetime
    expires_at: datetime
    key: str


# ── The pin, at identity ──────────────────────────────────────────────────────────────

def pinned(environ: Mapping[str, str] | None = None) -> tuple[bytes | None, str]:
    """The operator's key ``identity`` trusts: its environment's (``EREGION_OPERATOR_KEY``), nothing else —
    (key, "") or (None, why)."""
    text = ((os.environ if environ is None else environ).get(KEY_ENV) or "").strip()
    if not text:
        return None, REFUSALS["no_key_pinned"]
    key, _ = watch_key.parse_pin(text)
    if key is None:
        return None, f"{KEY_ENV} is not a key (ed25519:<base64 of 32 bytes>): {PIN_GESTURE}"
    return key, ""


# ── The approval ──────────────────────────────────────────────────────────────────────

def digest(data: bytes) -> str:
    """The name of a request by its bytes, exactly as read: ``sha256:<64 hex>``."""
    return "sha256:" + hashlib.sha256(bytes(data)).hexdigest()


def path_for(request_dir: Path, request_id: str) -> Path:
    """Where the approval of a request lies: beside it, ``<id>.operator.json``."""
    if not _ID.fullmatch(str(request_id)):
        raise ValueError(f"not a request id (32 hex): {str(request_id)[:40]!r}")
    return Path(request_dir) / f"{request_id}{SUFFIX}"


def _iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def typed_refusal(typed) -> str:
    """Why a name typed is none, or "": a string of 1 to ``TYPED_MAX`` printable characters, no blank at
    either end (the name ``identity`` compares at the character with the one it reads in Graph)."""
    if not isinstance(typed, str) or not typed:
        return "no name typed"
    if len(typed) > TYPED_MAX:
        return f"a name typed of more than {TYPED_MAX} characters"
    if not typed.isprintable() or typed != typed.strip():
        return "a name typed with a character that is not printable, or a blank at one end"
    return ""


def prefix_refusal(text) -> str:
    """Why 8 characters typed are none, or "": exactly ``PREFIX_LEN`` hexadecimal characters, either case (the
    card may show them in capitals; they are compared in lower case)."""
    if not isinstance(text, str) or not _PREFIX_TYPED.fullmatch(text):
        return f"not the first {PREFIX_LEN} characters of an object id (exactly {PREFIX_LEN} of 0-9, a-f)"
    return ""


def prefix_of(object_id) -> str:
    """The first ``PREFIX_LEN`` characters of an object id, lower case — "" when it is not one."""
    if not isinstance(object_id, str) or not _GUID.fullmatch(object_id):
        return ""
    return object_id[:PREFIX_LEN].lower()


def sign(signer: watch_key.Signer, *, request_id: str, request_bytes: bytes, typed: str, target_prefix: str,
         now: datetime | None = None, lifetime_s: float = MAX_LIFETIME_S, nonce: str | None = None) -> dict:
    """The operator's approval of the request ``request_id`` whose bytes are ``request_bytes`` — those he
    was shown —, the name he typed and the 8 characters of the object id he read on the Discord card
    (``target_prefix``, stored in lower case), signed under ``DOMAIN``. Raises ValueError on a request id, a
    name or 8 characters that are none."""
    if not _ID.fullmatch(str(request_id)):
        raise ValueError(f"not a request id (32 hex): {str(request_id)[:40]!r}")
    why = typed_refusal(typed) or prefix_refusal(target_prefix)
    if why:
        raise ValueError(why)
    now = now or datetime.now(timezone.utc)
    body = {
        "v": VERSION, "kind": KIND, "id": nonce or secrets.token_hex(16),
        "request": {"id": request_id, "digest": digest(request_bytes)},
        "typed": typed, "target_prefix": target_prefix.lower(),
        "issued_at": _iso(now), "expires_at": _iso(now + timedelta(seconds=lifetime_s)),
        "key": signer.fingerprint,
    }
    body["sig"] = signer.sign(DOMAIN, body)
    if len(dumps(body)) > MAX_BYTES:
        raise ValueError(f"an approval of more than {MAX_BYTES} bytes: identity would refuse it")
    return body


def dumps(approval: dict) -> str:
    return json.dumps(approval, separators=(",", ":"), ensure_ascii=True)


def _unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"a field twice: {str(k)[:40]!r}")
        out[k] = v
    return out


def _no_constant(name: str):
    raise ValueError(f"not JSON: {name}")


# IR1cl (#1511, point 5): a number is read only when the value shown is the value signed — the bytes signed
# are the lexeme, the command shows what Python read. An integer beyond 2**53 (a reader in doubles rounds
# it), a fraction a double rounds (``9007199254740993.0``) or flushes (``1e-4000``) is refused, never shown
# rounded: I-JSON's numbers (RFC 7493), the ones every reader reads alike.
SAFE_INTEGER = 2 ** 53 - 1


def _finite(text: str) -> float:
    """A JSON number with a fraction or an exponent, read only when the double holds it exactly as written
    (``Decimal`` of the lexeme == ``Decimal`` of the value shown) — never ``1e400`` (infinite), ``1e-4000``
    (zero) nor ``9007199254740993.0`` (rounded)."""
    value = float(text)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"a number out of range: {text[:40]}")
    if Decimal(text) != Decimal(repr(value)):
        raise ValueError(f"a number a double does not hold as written: {text[:40]}")
    return value


def _integer(text: str) -> int:
    """A JSON integer, within ±(2**53 - 1): the one every reader reads alike."""
    value = int(text)
    if abs(value) > SAFE_INTEGER:
        raise ValueError(f"an integer beyond 2**53: {text[:40]}")
    return value


def loads_strict(data: bytes):
    """JSON from bytes, strictly: UTF-8, no field twice, no NaN nor Infinity, no number but one shown as
    written (``_finite``, ``_integer``: never ``1e400``, ``1e-4000``, ``9007199254740993.0`` nor 2**53) —
    ValueError (a UnicodeDecodeError, a RecursionError said as one) otherwise. The approval's reader, and the
    command's reading of the request it shows."""
    try:
        return json.loads(bytes(data).decode("utf-8"), object_pairs_hook=_unique, parse_constant=_no_constant,
                          parse_int=_integer,
                          parse_float=_finite)
    except RecursionError:
        raise ValueError("nested too deep") from None


def _parse(data) -> dict:
    if not isinstance(data, (bytes, bytearray)):
        raise Refused("malformed", "not the bytes of a file")
    if len(data) > MAX_BYTES:
        raise Refused("malformed", f"more than {MAX_BYTES} bytes")
    try:
        doc = loads_strict(data)
    except ValueError as e:
        raise Refused("malformed", f"not JSON ({str(e)[:80]})") from None
    if not isinstance(doc, dict):
        raise Refused("malformed", "not a JSON object")
    return doc


def _time(value, name: str) -> datetime:
    try:
        when = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        when = None
    if when is None or when.tzinfo is None:
        raise Refused("malformed", f"{name} is not an ISO time with its zone")
    return when


def _form(doc: dict) -> tuple[datetime, datetime]:
    """Exactly its fields, each of its kind (``key`` and ``sig``: the signature's step)."""
    extra = sorted(str(f)[:40] for f in set(doc) - set(FIELDS))
    if extra:
        raise Refused("malformed", f"a field it never holds: {', '.join(extra)}")
    missing = [f for f in FIELDS if f not in doc and f not in ("key", "sig")]
    if missing:
        raise Refused("malformed", f"lacks {', '.join(missing)}")
    if isinstance(doc["v"], bool) or doc["v"] != VERSION:
        raise Refused("malformed", f"not version {VERSION}")
    if doc["kind"] != KIND:
        raise Refused("malformed", f"not an approval of the operator (kind {KIND})")
    if not isinstance(doc["id"], str) or not _ID.fullmatch(doc["id"]):
        raise Refused("malformed", "its id is not 128 bits in hex")
    req = doc["request"]
    if (not isinstance(req, dict) or set(req) != set(REQUEST_FIELDS) or not isinstance(req["id"], str)
            or not _ID.fullmatch(req["id"]) or not isinstance(req["digest"], str)
            or not _DIGEST.fullmatch(req["digest"])):
        raise Refused("malformed", "request is not exactly its id (32 hex) and its digest (sha256:<64 hex>)")
    why = typed_refusal(doc["typed"])
    if why:
        raise Refused("malformed", why)
    if not isinstance(doc["target_prefix"], str) or not _PREFIX.fullmatch(doc["target_prefix"]):
        raise Refused("malformed", f"target_prefix is not {PREFIX_LEN} characters of 0-9, a-f in lower case")
    issued = _time(doc["issued_at"], "issued_at")
    expires = _time(doc["expires_at"], "expires_at")
    if expires <= issued:
        raise Refused("malformed", "expires_at is not after issued_at")
    if "key" in doc and not isinstance(doc["key"], str):
        raise Refused("malformed", "key is not a string")
    if doc.get("sig") is not None and "key" not in doc:
        raise Refused("malformed", "signed without naming its key")
    return issued, expires


def proposed_prefix(proposal) -> str:
    """The 8 characters the Discord card shows: those of the object id of the watch's identity proposal
    (``identity_queue.proposal_fields``: ``plane`` identity, ``target.id``) — "" when it names none."""
    if not isinstance(proposal, Mapping) or proposal.get("plane") != "identity":
        return ""
    target = proposal.get("target")
    return prefix_of(target.get("id")) if isinstance(target, Mapping) else ""


def verify(data, *, request_id: str, request_bytes: bytes, proposal: Mapping, pin: bytes | None, now: datetime,
           seen) -> Approval:
    """``identity``'s check of the approval beside the request ``request_id`` — ``data`` the approval's
    bytes, ``request_bytes`` the request's, as the executor read them (one read, the one it verifies and
    acts on). ``proposal``: the watch's signed proposal the request answers — exactly what
    ``identity_queue.proposal_refusal`` returns, verified first; never one read from the request, nor another
    proposal of the same card: ``verify`` does not check its signature again, it trusts the caller (IR1cf
    passes that return and tests it). Its object id, never the request's, is the one the 8 characters typed
    are compared with (IR1cm). ``pin``: the key ``identity`` pins (``pinned``),
    never one read in ``runs/``. ``seen``: the executor's register of nonces (``action_queue.Seen``), claimed
    last, before anything runs. The approval verified — or ``Refused``."""
    doc = _parse(data)
    issued, expires = _form(doc)
    if doc.get("sig") is None:
        raise Refused("unsigned")
    if pin is None:
        raise Refused("no_key_pinned")
    want = watch_key.fingerprint(pin)
    if doc["key"] != want:
        raise Refused("unknown_key", f"signed by another key ({watch_key._short(doc['key'])}) than the operator's "
                                     f"pinned one ({watch_key._short(want)}): a key drawn again — pin the new one "
                                     "if it is the operator's — or another hand")
    if not watch_key.holds(pin, DOMAIN, doc):
        raise Refused("bad_signature")
    if doc["request"]["id"] != request_id:
        raise Refused("other_request", f"it approves the request {doc['request']['id']}, not {str(request_id)[:40]}")
    if doc["request"]["digest"] != digest(request_bytes):
        raise Refused("other_request", "the request's bytes are not those the operator read and signed: "
                                       "changed after his gesture — nothing he saw is run")
    # IR1cm (#1611): the 8 characters he read on Discord, against the watch's proposal — a proposal that names no
    # object id is no match either (fail closed).
    proposed = proposed_prefix(proposal)
    if not proposed or doc["target_prefix"] != proposed:
        raise Refused("target_mismatch", f"{REFUSALS['target_mismatch']} (typed {doc['target_prefix']}, "
                                         f"proposed {proposed or 'none'})")
    # IR1cl (#1511, point 6): the length signed before the clock — no skew explains ten minutes of life, so an
    # approval both too long and ahead of the clock stays critical.
    if expires - issued > timedelta(seconds=MAX_LIFETIME_S):
        raise Refused("too_long", f"valid for {(expires - issued).total_seconds():.0f} s (at most "
                                  f"{MAX_LIFETIME_S} s)")
    if issued - now > timedelta(seconds=SKEW_S):
        raise Refused("not_yet_valid", f"issued {(issued - now).total_seconds():.0f} s ahead of the executor's "
                                       f"clock (at most {SKEW_S} s): {CLOCK}")
    if now >= expires:
        raise Refused("expired", f"expired {(now - expires).total_seconds():.0f} s ago: make the gesture again "
                                 f"(make identity-act), or the executor was stopped or slow — or {CLOCK}")
    try:
        fresh = seen.claim(f"operator:{doc['id']}", expires + timedelta(seconds=SKEW_S), now)
    except (OSError, ValueError) as e:
        raise Refused("seen_store_unavailable",
                      f"{REFUSALS['seen_store_unavailable']} ({str(e)[:120]})") from None
    if not fresh:
        raise Refused("replayed")
    return Approval(id=doc["id"], request_id=request_id, request_digest=doc["request"]["digest"],
                    typed=doc["typed"], target_prefix=doc["target_prefix"], issued_at=issued, expires_at=expires, key=doc["key"])
