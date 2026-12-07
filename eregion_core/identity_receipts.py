"""IR1cf (#1603; docs/design/reponse-identite.md §9.5, §9.14): what the identity executor (``identity``,
glorfindel/identity_executor.py) signs, and where — the shape a reader (the console, IR1ce; IR1d) follows.

        runs/identity/<service>-<id>.json     a request's receipt: received → refused | done | failed
        runs/identity/status.json             its status, every 10 s: its pins, its refusals, the rate

A receipt is kept two hours after its last writing once its request is gone; a receipt ``done``, 30 days — as long
as the executor's register keeps the verb, the way back asked from the console meanwhile (IR1cq, #1827).

Both signed by its own key (``~/.eregion/identity/identity_ed25519``, ``watch_key.IDENTITY_KEY_FILE``), under
its own domain, ``DOMAIN_EXECUTOR``: never read as the watch's, the restore executor's, a service's request
nor the operator's approval, nor the reverse. ``runs/identity/`` is identity's alone (``runs_layout.IDENTITY``,
IR1ci): the watch (IR1d) and the console (IR1ce) read it, never write it.

A receipt says the request (``request``, ``service``), its card and its verb, the target's object id, its
``state`` (one of ``STATES``), a refusal's ``code`` (``identity_queue.REFUSALS``, or the operator's approval's,
``from: "operator"``) and its reason, and — once done — what Graph said (``result``: ``held`` or not, the
state before and after). ``done`` means the verb ran and Graph was read again: ``held`` says whether the
principal is in the state the verb leaves it in.

The card, the verb and the target are said once the request is verified, empty before (IR1cn, #1666):
``received`` is written again once verified; a ``failed`` of code ``interrupted`` (a stop, seen at the restart)
takes them from the executor's register — the entry of its own judgement alone: the same request, the same
service, claimed at the time of its ``received`` —, else from its ``received``. Neither: empty — a reader ties
the receipt to its request by its id.

D1: the shared core — the executor writes it, the watch and the console read it, none importing another.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from eregion_core import action_queue as aq
from eregion_core import watch_key
from eregion_core.terminal import literal

VERSION = 1
DOMAIN_EXECUTOR = "eregion.identity-executor/1"
KINDS = ("receipt", "status")
STATES = ("received", "refused", "done", "failed")
FINAL = ("refused", "done", "failed")
STATUS_NAME = aq.STATUS_NAME
RECEIPT_BYTES = aq.RECEIPT_BYTES
KEY_ENV = "EREGION_IDENTITY_KEY"    # the executor's public key, pinned by whoever reads its receipts
# IR1cq (#1827): the receipts a reader reads, at most — the watch (IR1d) none past it (every write of identity's a
# card, in doubt), the console the newest. The executor's sweep keeps far fewer at its rates (a receipt ``done``
# 30 days, one verb an hour; the rest two hours): tests/unit/test_identity_executor.py bounds them under it.
READ_MAX = 2000


def receipts_dir(root=None) -> Path:
    """``runs/identity/``: the executor's own directory — its receipts and its status."""
    from eregion_core import runs_layout
    return runs_layout.dir_of(runs_layout.IDENTITY, root)


def receipt_path(service: str, request_id: str, root=None) -> Path:
    if service not in aq.SERVICES or not aq._ID.fullmatch(str(request_id)):
        raise ValueError(f"not an identity request: {str(service)[:20]!r} {str(request_id)[:40]!r}")
    return receipts_dir(root) / f"{service}-{request_id}.json"


def sign(kind: str, body: dict, signer: watch_key.Signer) -> dict:
    """A receipt or a status of the executor, under DOMAIN_EXECUTOR, its ``kind`` signed."""
    if kind not in KINDS:
        raise ValueError(f"not a kind the identity executor signs: {kind!r}")
    out = {k: v for k, v in body.items() if k not in aq.SIGNATURE_FIELDS}
    out["v"], out["kind"], out["key"] = VERSION, kind, signer.fingerprint
    out["sig"] = signer.sign(DOMAIN_EXECUTOR, out)
    return out


def refusal(body, kind: str, public: bytes) -> str:
    """Why ``body`` is not a ``kind`` the executor whose public key this is signed — "" when it is."""
    if not isinstance(body, dict):
        return "not a JSON object"
    if body.get("kind") != kind or body.get("v") != VERSION:
        return f"not a {kind} of the identity executor ({str(body.get('kind'))[:20]!r})"
    if body.get("key") != watch_key.fingerprint(public):
        return "not signed by the identity executor's key"
    if not watch_key.holds(public, DOMAIN_EXECUTOR, body):
        return "its signature does not hold"
    return ""


def said(service: str, request_id: str, *, public: bytes, root=None) -> tuple[dict | None, str]:
    """(the executor's receipt of a request, "") — or (None, why there is none to believe): "" while there is
    none at all; else what is there and is not one — unreadable, another request's, signed by another key."""
    from eregion_core import channel_reader
    try:
        doc = json.loads(channel_reader.read_file(receipt_path(service, request_id, root), RECEIPT_BYTES))
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError, RecursionError) as e:
        return None, f"a receipt is there but unreadable ({type(e).__name__})"
    why = refusal(doc, "receipt", public)
    if why:
        return None, why
    if doc.get("request") != request_id or doc.get("service") != service or doc.get("state") not in STATES:
        return None, "a receipt of another request"
    return doc, ""


def pinned_key(environ=None) -> bytes | None:
    """The executor's public key a reader pins (``EREGION_IDENTITY_KEY``) — None when none, or not one."""
    text = ((os.environ if environ is None else environ).get(KEY_ENV) or "").strip()
    if not text:
        return None
    key, _ = watch_key.parse_pin(text)
    return key


def public_line(directory=None) -> str:
    """IR1d r1: the line a reader pins — ``EREGION_IDENTITY_KEY=ed25519:<base64>``, the PUBLIC half of identity's
    key, read where identity drew it (``~/.eregion/identity/identity_ed25519``) — never drawn here, never the
    private half. Raises ``watch_key.KeyUnavailable``."""
    from eregion_core import identity_queue as iq
    directory = Path(directory) if directory is not None else iq.executor_dir()
    if not (directory / watch_key.IDENTITY_KEY_FILE).is_file():
        raise watch_key.KeyUnavailable(f"no key of identity in {directory}: identity draws it at its first start "
                                       "(make imladris-identity-start)")
    public = watch_key.read_public(directory, name=watch_key.IDENTITY_KEY_FILE)
    return f"{KEY_ENV}={watch_key.public_text(public)}"


def main(argv: list[str] | None = None) -> int:
    """``python -m eregion_core.identity_receipts public [DIR]`` (``make imladris-identity-key``, run in identity's
    own container): the line to pin at the watch, on stdout alone; its fingerprint on stderr."""
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] != "public" or len(args) > 2:
        print("usage: python -m eregion_core.identity_receipts public [DIR]", file=sys.stderr)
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
