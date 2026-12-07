"""FS1g (#1127, docs/design/file-actions-signee.md, decision Q2 of 04/11): the restore's own queue —
its requests, their verification, and the restore executor's receipts. The watch never reads it: the
restore is in none of its verbs, and never will be (SEC7). A fourth service, the restore executor
(glorfindel/restore_executor.py), alone holding Restore and Restore Neutralize, reads it.

**A request** is one JSON file the console or the bot writes in its own directory of ``runs/``
(``runs/console/restore/``, ``runs/bot/restore/``): exactly ``REQUEST_FIELDS``, each of its kind, at
most ``action_queue.MAX_BYTES``. Signed by the service's key — the same key as its requests of the
action queue (decision Q1) — under another domain, ``DOMAIN_REQUEST``: a restore's signature never
reads as a request of the watch's queue, nor the reverse. It names the card the restore answers
(``card``, a restore card: its id) and the moment to restore before (``before``, SEC4c) — never a
recovery point, never a verb. TOT1 (#685): it carries the VM's name and the one-time code the operator
typed (``vm``, ``code``) — checked by the executor alone (glorfindel/restore_code.py), never by the service
that signs; neither is ever said back in a receipt.

**The verification** (``verify``), from the cheapest to the dearest, no network, no call to the
cloud — the steps of the action queue (§2.8), under this domain: read bounded, the form, a
signature, the key pinned for this directory (``EREGION_QUEUE_KEYS``, the executor's own copy), the
signature holds, the service, the time (``SKEW_S``, ``MAX_LIFETIME_S``), the rate, the nonce claimed
in the executor's own register (written durably, before anything runs), the identifiers in ASCII.

**The receipts** (``runs/restore/<service>-<id>.json``) and the status (``runs/restore/status.json``)
are the executor's, signed by its own key under ``DOMAIN_EXECUTOR`` — never the watch's domain, so
an executor's receipt never reads as the watch's. The console and the bot read them from the mount
(one host); with the executor's key pinned (``KEY_ENV``), only signed by it.

D1: the shared core — the console, the bot and the executor read this module, none importing another.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

from eregion_core import action_queue as aq
from eregion_core import runs_layout, watch_key

VERSION = 1
DOMAIN_REQUEST = "eregion.restore-request/1"
DOMAIN_EXECUTOR = "eregion.restore-queue/1"
KIND = "restore_request"
EXECUTOR_KINDS = ("receipt", "status")
SERVICES = aq.SERVICES
WRITER = "restore"                  # runs/restore/: the executor's receipts and its status
SUBDIR = "restore"                  # runs/<service>/restore/: a service's requests

REQUEST_FIELDS = ("v", "kind", "id", "service", "by", "resource_id", "card", "before", "vm", "code",
                  "issued_at", "expires_at", "key", "sig")
TYPED_MAX = 80                      # the VM's name typed (Azure: 64 at most), the code (six digits)
MAX_LIFETIME_S = aq.MAX_LIFETIME_S
SKEW_S = aq.SKEW_S
RATE_PER_MIN = 6                    # a restore is a rare gesture: six a minute per service, at most
RECEIPT_BYTES = aq.RECEIPT_BYTES
RECEIPT_STATES = aq.RECEIPT_STATES
FINAL_STATES = aq.FINAL_STATES
STATUS_NAME = aq.STATUS_NAME
KEY_ENV = "EREGION_RESTORE_KEY"     # the executor's public key, pinned by a reader on another host
# The restore's own flag (Jonathan, 24/11): the action queue may switch on by default (FS1c) without
# touching today's Restore button — this one is turned on once TOT1's secret and the principal are there.
FLAG_ENV = "EREGION_RESTORE_QUEUE"


def enabled(environ=None) -> bool:
    """The console and the bot deposit their Restore for the executor, and the executor starts, only
    behind ``EREGION_RESTORE_QUEUE=1`` — false by default, whatever ``EREGION_ACTION_QUEUE`` says."""
    return (os.environ if environ is None else environ).get(FLAG_ENV, "") == "1"


# FS1i: the way a restore remains, said with each refusal of the restore by the CLI.
_CLI_WAY = ("A restore from a button goes through the restore executor only once it is turned on, with the VM's name "
            "and the operator's one-time code (TOT1, #685) — off here. The way left: `glorfindel restore <vm> --yes` "
            "(or `make bench-restore`) from the operator's workstation, out of any container — the CLI with "
            "`--before <ISO 8601 with time zone>` where no card of the VM on that workstation gives the moment, "
            "`make bench-restore` with the run's T0 (runs/bench/, `RUN=`), else `BEFORE=` (FS1k) —, under the pair "
            "that "
            "holds the Restore role (EREGION_CONSOLE_AZURE_CLIENT_*) — never the watch's, which lacks it; the watch "
            "then reads the restore on Azure and lifts the isolation (REC1) (docs/operations.md).")


def cli_refusal(service: str, state_dir: Path | None = None, environ: Mapping[str, str] | None = None) -> str:
    """FS1i (#1770): the restore by the CLI — the flag off — writes Glorfindel's local state (the job, the card):
    refused where that state is read-only (``~/.glorfindel``: the console and the bot mount it so since FS1i),
    with the way that remains — the operator's workstation under the restore's pair, never the watch's
    container (its pair lacks the Restore role, ``glorfindel/cli.py``) — the executor only with the flag and the
    operator's one-time code (TOT1); "" where it is writable (the operator's own CLI).

    FS1j (#1793): absent, it is refused too in a container of the console or the bot — closed by default, where
    compose names the hand (``EREGION_RUNS_WRITER``: ``console``, ``bot``): a mount of ``~/.glorfindel`` missing
    never lets the CLI restore on Azure, then write its job where the watch never reads. Absent on the operator's
    workstation (the variable unset), it passes as before: the CLI makes it."""
    state = state_dir or Path.home() / ".glorfindel"
    if not state.is_dir():
        hand = (os.environ if environ is None else environ).get(runs_layout.WRITER_ENV, "")
        if hand not in runs_layout.HANDS:
            return ""
        return (f"Refused: the {service} has no ~/.glorfindel (its read-only mount is missing, FS1j) — only the "
                "watch writes Glorfindel's local state, and the restore by the CLI writes it: nothing is restored "
                "from here. " + _CLI_WAY)
    if os.access(state, os.W_OK):
        return ""
    return (f"Refused: the {service} mounts ~/.glorfindel read-only (FS1i) — only the watch writes Glorfindel's "
            "local state, and the restore by the CLI writes it. " + _CLI_WAY)


# The tests point it at their own tmp dir (tests/unit/conftest.py): never the operator's.
EXECUTOR_DIR: Path | None = None

# The refusals of the restore's queue: the action queue's words where the case is the same, and
# its own (the card of a restore, the second factor, a restore already running).
_SHARED = ("malformed", "unsigned", "no_key_pinned", "unknown_key", "bad_signature", "wrong_service",
           "not_yet_valid", "too_long", "expired", "replayed", "seen_store_unavailable", "rate_limited",
           "card_not_pending", "guard", "not_ascii", "busy", "no_slot")
REFUSALS = {code: aq.REFUSALS[code] for code in _SHARED}
REFUSALS.update({
    "card_mismatch": "the request does not name the card's VM, at the byte: the restore runs on the card's",
    # §4.2 of docs/design/banc-autonome.md: a restore from a button asks for the VM's name and the operator's
    # one-time code (TOT1, #685), checked by the executor alone (glorfindel/restore_code.py) — never a secret
    # nor a code said in a refusal.
    "second_factor": ("a restore from a button asks for the operator's one-time code (TOT1, #685), and the "
                      "executor holds no secret to check it: nothing is restored — draw it from the workstation "
                      "(`make imladris-restore-code`, or `make restore-code` on the executor's host); the "
                      "restore from the workstation stays (`make bench-restore`)"),
    "name_mismatch": ("the VM's name typed is not the card's VM, at the byte: nothing is restored, nothing "
                      "is counted — type the card's VM name"),
    "code_wrong": ("the one-time code does not hold (a wrong code, or one past its 30 seconds): nothing is "
                   "restored — type the code the app shows now"),
    "code_used": ("this one-time code was taken already, or a newer one was (single use): nothing is "
                  "restored, nothing is counted — wait for the next code"),
    "code_locked": "too many wrong one-time codes: nothing is restored",
    "code_store_unavailable": ("the executor's register of one-time codes does not read or write: nothing is "
                               "restored until it does (~/.eregion/restore-executor/)"),
    "restore_busy": "another restore of this VM is running or about to (one at a time, SEC4c)",
    # Jonathan, 24/11: a restore the vault runs already, started from another host (`make
    # bench-restore` from the workstation) that this host's claim cannot see — read before anything.
    "vault_job_running": "the vault runs a restore of this VM already, or its jobs do not read: nothing is touched",
    "interrupted": ("the restore executor stopped while it judged or ran this request: nothing is run "
                    "again — check the VM on Azure (its disks, the vault's jobs), then ask again"),
})
# The refusals that say someone writes in a service's restore queue who should not: a card decided
# by the code, never by a model.
CRITICAL = frozenset({"unsigned", "unknown_key", "bad_signature", "wrong_service", "replayed"})
# TOT1: someone may be guessing the operator's code through a service — a card decided by the code too.
CODE_CRITICAL = frozenset({"code_locked"})
PIN_GESTURE = aq.PIN_GESTURE.replace("at the watch", "at the restore executor (and the watch)")


class Refused(Exception):
    """A restore request the executor does not take: ``code`` (one of ``REFUSALS``), its reason."""

    def __init__(self, code: str, detail: str = ""):
        if code not in REFUSALS:
            raise ValueError(f"not a refusal of the restore queue: {code!r}")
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
    """A restore request verified up to its identifiers. ``code``: never in its repr (a log, an error)."""
    id: str
    service: str
    by: dict
    resource_id: str
    card_id: str
    before: str
    issued_at: datetime
    expires_at: datetime
    key: str
    typed_vm: str = ""
    code: str = field(default="", repr=False)


def executor_dir() -> Path:
    """The executor's own directory: its key, its register of nonces, its lock — mounted by it alone,
    never under ~/.glorfindel nor runs/."""
    return EXECUTOR_DIR if EXECUTOR_DIR is not None else Path.home() / ".eregion" / "restore-executor"


def request_dir(service: str, root=None) -> Path:
    """``runs/<service>/restore/``: the service's own directory of runs/ (SEC18)."""
    return aq.request_dir(service, root).parent / SUBDIR


def receipts_dir(root=None) -> Path:
    """``runs/restore/``: the executor's own directory — its receipts and its status."""
    from eregion_core import runs_layout
    return runs_layout.dir_of(WRITER, root)


def receipt_path(service: str, request_id: str, root=None) -> Path:
    if service not in SERVICES or not aq._ID.fullmatch(str(request_id)):
        raise ValueError(f"not a restore request: {service!r} {str(request_id)[:40]!r}")
    return receipts_dir(root) / f"{service}-{request_id}.json"


# ── The request ─────────────────────────────────────────────────────────────────────

def new_request(signer: watch_key.Signer, *, service: str, resource_id: str, card: str, before: str,
                by: Mapping[str, str] | None = None, now: datetime | None = None,
                lifetime_s: float = MAX_LIFETIME_S, nonce: str | None = None, vm: str = "", code: str = "") -> dict:
    """A restore request, signed by ``signer`` (the service's key) under DOMAIN_REQUEST: ``vm`` and ``code``,
    what the operator typed (TOT1), carried as typed — the executor alone judges them."""
    import secrets
    now = now or datetime.now(timezone.utc)
    body = {
        "v": VERSION, "kind": KIND, "id": nonce or secrets.token_hex(16), "service": service,
        "by": {f: str((by or {}).get(f, "")) for f in aq.BY_FIELDS},
        "resource_id": resource_id, "card": card, "before": before, "vm": str(vm), "code": str(code),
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
        raise Refused("malformed", "not a restore request (kind)")
    if not isinstance(doc["id"], str) or not aq._ID.fullmatch(doc["id"]):
        raise Refused("malformed", "its id is not 128 bits in hex")
    for name in ("service", "resource_id", "card", "before", "vm", "code"):
        if not isinstance(doc[name], str):
            raise Refused("malformed", f"{name} is not a string")
    if len(doc["vm"]) > TYPED_MAX or len(doc["code"]) > TYPED_MAX:
        raise Refused("malformed", f"the VM's name or the code typed is longer than {TYPED_MAX} characters")
    if not doc["card"]:
        raise Refused("malformed", "a restore from a button goes through its card: card is empty")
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


def verify(data, *, service: str, pins: Mapping[str, bytes], now: datetime, seen, rate) -> Request:
    """A restore request read from ``runs/<service>/restore/``, verified — or ``Refused``. ``pins``:
    the services' keys the executor pins (``action_queue.pinned_keys``, its own environment), never a
    key read in the queue. No network, no call to the cloud; ``seen`` (the executor's register) is
    written before anything is run."""
    if service not in SERVICES:
        raise ValueError(f"not a service of the restore queue: {service!r}")
    try:
        doc = aq._parse(data)
    except aq.Refused as r:
        raise Refused("malformed", r.reason) from None
    issued, expires = _form(doc)
    if doc.get("sig") is None:
        raise Refused("unsigned", "unsigned: someone writes in this service's restore queue without its key")
    pin = pins.get(service)
    if pin is None:
        raise Refused("no_key_pinned", f"no key pinned for the {service}: {PIN_GESTURE}")
    want, said = watch_key.fingerprint(pin), doc["key"]
    if said != want:
        for other, key in pins.items():
            if other != service and watch_key.fingerprint(key) == said and watch_key.holds(key, DOMAIN_REQUEST, doc):
                raise Refused("wrong_service", f"signed by the {other}'s key, in the {service}'s restore queue")
        raise Refused("unknown_key", f"signed by another key ({watch_key._short(said)}) than the one pinned "
                                     f"for the {service} ({watch_key._short(want)}): a key drawn again, or "
                                     "another hand")
    if not watch_key.holds(pin, DOMAIN_REQUEST, doc):
        raise Refused("bad_signature")
    if doc["service"] != service:
        raise Refused("wrong_service", f"a request of {str(doc['service'])[:20]!r} in the {service}'s restore queue")
    if issued - now > timedelta(seconds=SKEW_S):
        raise Refused("not_yet_valid", f"issued {(issued - now).total_seconds():.0f} s ahead of the executor's "
                                       f"clock (at most {SKEW_S} s)")
    if expires - issued > timedelta(seconds=MAX_LIFETIME_S):
        raise Refused("too_long", f"valid for {(expires - issued).total_seconds():.0f} s (at most "
                                  f"{MAX_LIFETIME_S} s)")
    if now >= expires:
        raise Refused("expired", f"expired {(now - expires).total_seconds():.0f} s ago: the executor was "
                                 "stopped or slow — never restored late")
    if not rate.take(service, now):
        raise Refused("rate_limited", f"more than {rate.per_min} restore requests of this service in a minute")
    try:
        fresh = seen.claim(doc["id"], expires + timedelta(seconds=SKEW_S), now)
    except (OSError, ValueError) as e:
        raise Refused("seen_store_unavailable", f"{REFUSALS['seen_store_unavailable']} ({str(e)[:120]})") from None
    if not fresh:
        raise Refused("replayed")
    for name in ("resource_id", "card", "before"):
        if not doc[name].isascii():
            raise Refused("not_ascii", f"{name} carries a character out of ASCII: never an identifier of Azure")
    return Request(id=doc["id"], service=service, by=dict(doc["by"]), resource_id=doc["resource_id"],
                   card_id=doc["card"], before=doc["before"], issued_at=issued, expires_at=expires, key=said,
                   typed_vm=doc["vm"], code=doc["code"])


def seen_file() -> aq.SeenFile:
    """The executor's register of nonces — its own, beside its key, never the watch's."""
    return aq.SeenFile(executor_dir() / "seen.json")


def rate() -> aq.Rate:
    return aq.Rate(RATE_PER_MIN)


# ── What the executor signs ────────────────────────────────────────────────────────────

def sign_executor(kind: str, body: dict, signer: watch_key.Signer) -> dict:
    """A receipt or a status of the executor, under DOMAIN_EXECUTOR, its ``kind`` signed."""
    if kind not in EXECUTOR_KINDS:
        raise ValueError(f"not a kind the restore executor signs: {kind!r}")
    out = {k: v for k, v in body.items() if k not in aq.SIGNATURE_FIELDS}
    out["v"], out["kind"], out["key"] = VERSION, kind, signer.fingerprint
    out["sig"] = signer.sign(DOMAIN_EXECUTOR, out)
    return out


def executor_refusal(body, kind: str, public: bytes) -> str:
    """Why ``body`` is not a ``kind`` the executor whose public key this is signed — "" when it is."""
    if not isinstance(body, dict):
        return "not a JSON object"
    if body.get("kind") != kind:
        return f"not a {kind} ({str(body.get('kind'))[:20]!r})"
    if body.get("key") != watch_key.fingerprint(public):
        return "not signed by the restore executor's key"
    if not watch_key.holds(public, DOMAIN_EXECUTOR, body):
        return "its signature does not hold"
    return ""


def pinned_key() -> bytes | None:
    """The executor's public key a reader pins (``EREGION_RESTORE_KEY``) — None when none, or not one."""
    text = os.environ.get(KEY_ENV, "").strip()
    if not text:
        return None
    key, _ = watch_key.parse_pin(text)
    return key


# ── A service's side: deposit, follow, withdraw ────────────────────────────────────────

def deposit(service: str, resource_id: str, *, card: str, before: str, by: Mapping[str, str], root=None,
            vm: str = "", code: str = "") -> dict:
    """A service's restore as a request, signed by its key (drawn at its first use), written in
    ``runs/<service>/restore/`` (beside, then renamed; 0600) and never awaited: ``{"request": id}``,
    or ``{"error": …}`` when the service could not ask. Its fate is read by ``follow``."""
    from eregion_core import channel_reader
    try:
        signer = aq.load_service_key(service)
    except watch_key.KeyUnavailable as e:
        return {"error": f"the {service}'s key of the action queue is unavailable: {e}"}
    request = new_request(signer, service=service, resource_id=resource_id, card=card, before=before, by=by,
                          vm=vm, code=code)
    directory = request_dir(service, root)
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        channel_reader.write_file(directory / f"{request['id']}.json", json.dumps(request, separators=(",", ":")),
                                  mode=0o600)
    except OSError as e:
        return {"error": f"the restore request could not be written in runs/{service}/{SUBDIR}/: {e}"}
    return {"request": request["id"]}


def withdraw(service: str, request_id: str, root=None) -> bool:
    """The service removes its own request once its receipt is read — True for the one call that did."""
    if not aq._ID.fullmatch(str(request_id)):
        return False
    try:
        (request_dir(service, root) / f"{request_id}.json").unlink()
    except FileNotFoundError:
        return False
    return True


def waiting(service: str, root=None, limit: int = 64) -> list[str]:
    """The ids of the service's restore requests still in its directory (at most ``limit``)."""
    out = []
    try:
        with os.scandir(request_dir(service, root)) as it:
            for e in it:
                stem = e.name[:-5] if e.name.endswith(".json") else ""
                if aq._ID.fullmatch(stem):
                    out.append(stem)
                    if len(out) >= limit:
                        break
    except OSError:
        return []
    return out


def receipt_said(service: str, request_id: str, *, root=None, public: bytes | None = None) -> tuple[dict | None, str]:
    """(the executor's receipt of a request, "") — or (None, why there is none to believe): "" while
    there is none; else unreadable, another request's, or (``public``: the executor's key pinned)
    signed by another key."""
    from eregion_core import channel_reader
    try:
        doc = json.loads(channel_reader.read_file(receipt_path(service, request_id, root), RECEIPT_BYTES))
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError, RecursionError) as e:
        return None, f"a receipt of the restore executor is there but unreadable ({type(e).__name__})"
    if (not isinstance(doc, dict) or doc.get("kind") != "receipt" or doc.get("request") != request_id
            or doc.get("service") != service or doc.get("state") not in RECEIPT_STATES):
        return None, "a receipt of the restore executor is there but is not this request's"
    if public is not None:
        why = executor_refusal(doc, "receipt", public)
        if why:
            return None, f"a receipt is there, but {why} ({KEY_ENV} pinned here): another hand, or a key drawn again"
    return doc, ""


def own_request(service: str, request_id: str, root=None) -> dict | None:
    """A service's own request as it wrote it — None when gone, or not one (its card and its VM,
    for what the service says of a request the executor never answered)."""
    from eregion_core import channel_reader
    if not aq._ID.fullmatch(str(request_id)):
        return None
    try:
        doc = json.loads(channel_reader.read_file(request_dir(service, root) / f"{request_id}.json", aq.MAX_BYTES))
    except (OSError, ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) else None


def _issued(service: str, request_id: str, root=None) -> datetime | None:
    doc = own_request(service, request_id, root) or {}
    try:
        when = datetime.fromisoformat(doc["issued_at"])
    except (ValueError, KeyError, TypeError):
        return None
    return when if when.tzinfo is not None else None


TAKE_S = MAX_LIFETIME_S + SKEW_S
NOT_TAKEN = (f"the restore executor did not take the request in {MAX_LIFETIME_S} s — is it running "
             f"(docker compose --profile restore), with {FLAG_ENV}=1 and this service's key pinned "
             f"({aq.KEYS_ENV})?")


def follow(service: str, request_id: str, *, root=None, public: bytes | None = None,
           now: datetime | None = None) -> dict:
    """Where a restore request stands, read once — never waiting: the receipt's state, or
    ``waiting`` (within its life), ``not_taken``, ``untrusted``, ``unknown``. ``final``: nothing more
    will come of it."""
    if not aq._ID.fullmatch(str(request_id)):
        return {"request": "", "state": "unknown", "final": True, "error": "not a restore request"}
    doc, why = receipt_said(service, request_id, root=root, public=public)
    if doc is not None:
        return {"request": request_id, "state": doc["state"], "final": doc["state"] in FINAL_STATES,
                "receipt": doc}
    if why:
        return {"request": request_id, "state": "untrusted", "final": True, "error": why}
    issued = _issued(service, request_id, root)
    if issued is None:
        return {"request": request_id, "state": "unknown", "final": True,
                "error": "no restore request of this id here, and no receipt"}
    if ((now or datetime.now(timezone.utc)) - issued).total_seconds() > TAKE_S:
        return {"request": request_id, "state": "not_taken", "final": True, "error": NOT_TAKEN}
    return {"request": request_id, "state": "waiting", "final": False}


# ── The executor's public key, for a reader to pin (TOT1, AL1) ─────────────────────────

def public_line(directory=None) -> str:
    """TOT1 (AL1): the line a reader pins — ``EREGION_RESTORE_KEY=ed25519:<base64>``, the PUBLIC half of the
    executor's key, read where it drew it (``~/.eregion/restore-executor/restore_ed25519``) — never drawn here,
    never the private half. The watch pins it to believe the receipts that set the executor's writes aside.
    Raises ``watch_key.KeyUnavailable``."""
    directory = Path(directory) if directory is not None else executor_dir()
    if not (directory / watch_key.RESTORE_KEY_FILE).is_file():
        raise watch_key.KeyUnavailable(f"no key of the restore executor in {directory}: it draws it at its first "
                                       "start (make restore-executor-start)")
    public = watch_key.read_public(directory, name=watch_key.RESTORE_KEY_FILE)
    return f"{KEY_ENV}={watch_key.public_text(public)}"


def main(argv: list[str] | None = None) -> int:
    """``python -m eregion_core.restore_queue public [DIR]`` (``make imladris-restore-key``, run in the
    executor's own container): the line to pin at the watch, on stdout alone; its fingerprint on stderr."""
    import sys
    from eregion_core.terminal import literal
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] != "public" or len(args) > 2:
        print("usage: python -m eregion_core.restore_queue public [DIR]", file=sys.stderr)
        return 2
    try:
        line = public_line(args[1] if len(args) > 1 else None)
    except watch_key.KeyUnavailable as exc:
        print(literal(f"✗ {exc}"), file=sys.stderr)
        return 1
    print(literal(line))
    print(literal(f"# fingerprint: {watch_key.fingerprint(watch_key.parse_pin(line.split('=', 1)[1])[0])}"),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
