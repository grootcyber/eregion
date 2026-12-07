"""TOT1 (#685, Jonathan's decisions of 10/11 and 06/12): the operator's one-time code, which a restore from a
button carries — checked by the restore executor alone (glorfindel/restore_executor.py), never by the console
nor the bot: they pass the VM's name and the code the operator typed in the signed request
(eregion_core/restore_queue.py), and never see nor hold the secret. A console or a bot taken no longer
suffices to restore.

**The code**: TOTP (RFC 6238 over RFC 4226), standard library only (``hmac``, ``hashlib``, ``struct``) — six
digits, 30 seconds, HMAC-SHA1 (what every authenticator app reads; the RFC's SHA-256 and SHA-512 are computed
here too, for its test vectors). Tied to no run and no schedule.

**The secret** (``~/.eregion/restore-executor/otp.json``, the executor's own directory, mounted by it alone):
drawn on the workstation by ``make restore-code`` / ``make imladris-restore-code`` (scripts/restore_code.py),
shown there once, placed here; read at each request — a secret drawn again holds at once, the old one is
gone. Refused unless a regular file of the executor's user, read by it alone (0600), never through a link.
Absent or unreadable: every restore from a button is refused, and said (``second_factor``).

**What the executor checks, in this order** (``check``):
- the secret readable (``second_factor``): without it, every request is refused, whatever it carries;
- the VM's name typed, the card's VM at the byte (``name_mismatch``: nothing counted, the code not read);
- the code's form, six digits (``code_wrong``, not counted: it says nothing of the secret);
- the register readable (``code_store_unavailable``);
- the locks: ``VM_FAILS`` wrong codes for this VM, or ``GLOBAL_FAILS`` for all, within ``FAIL_WINDOW_S`` —
  locked until the oldest of them ages out (said, with its time); ``HARD_FAILS`` within ``HARD_WINDOW_S`` —
  locked until a new secret is drawn (``code_locked``, a critical card);
- the code, against the steps ``now - 1`` and ``now`` of the executor's own clock (a code typed up to 30 s
  before its step ended), both compared in constant time (``hmac.compare_digest``), none skipped;
- single use: a step at or below the last one taken is refused (``code_used``) — a code replayed, or an
  older one after a newer was taken. A wrong code is counted (``fails``), written before the refusal; a used
  one is not (TOT1c): it was right once, and whoever replays it would only lock the operator out.
- taken: the step written as the last one, durably (fsync, then the rename, then the directory), before the
  restore is accepted. A register that does not write: refused (``code_store_unavailable``).

The register (``otp-state.json``, beside the secret) survives a restart; it is the secret's own — a secret
drawn again starts a fresh one. Never a code, the secret nor the code expected in a refusal, a log, a receipt.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import stat
import struct
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from eregion_core import restore_queue as rq

DIGITS = 6
PERIOD_S = 30
ALGORITHM = "SHA1"
SECRET_BYTES = 20                   # 160 bits, RFC 4226's recommendation
MIN_SECRET_BYTES = 16               # 128 bits at least (RFC 4226, §4 R6)
STEPS_BACK = 1                      # the step before the current one, never after (the executor's clock)
SECRET_NAME = "otp.json"
STATE_NAME = "otp-state.json"
SECRET_MAX_BYTES = 4096
STATE_MAX_BYTES = 256 * 1024
VM_FAILS = 3                        # wrong codes for one VM within FAIL_WINDOW_S: that VM locked
GLOBAL_FAILS = 5                    # wrong codes for all within FAIL_WINDOW_S: every restore locked
FAIL_WINDOW_S = 15 * 60
HARD_FAILS = 20                     # within HARD_WINDOW_S: locked until a new secret is drawn
HARD_WINDOW_S = 24 * 3600
FAILS_KEPT = 64
DRAW = ("from the workstation: `make imladris-restore-code` (Imladris), or `make restore-code` on the host "
        "that runs the executor (docs/operations.md, TOT1)")
_CODE = re.compile(r"[0-9]{%d}" % DIGITS)
_ID = re.compile(r"[0-9a-f]{16}")
_DIGESTS = {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256, "SHA512": hashlib.sha512}


# ── RFC 4226 / RFC 6238 ─────────────────────────────────────────────────────────────

def hotp(key: bytes, counter: int, digits: int = DIGITS, algorithm: str = ALGORITHM) -> str:
    """RFC 4226: the HMAC of the counter (8 bytes, big-endian), truncated dynamically."""
    mac = hmac.new(key, struct.pack(">Q", counter), _DIGESTS[algorithm]).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** digits).zfill(digits)


def step_of(at: float, period: int = PERIOD_S) -> int:
    return int(at // period)


def totp(key: bytes, at: float, digits: int = DIGITS, algorithm: str = ALGORITHM, period: int = PERIOD_S) -> str:
    """RFC 6238: HOTP over the number of periods since the epoch (T0 = 0)."""
    return hotp(key, step_of(at, period), digits, algorithm)


def b32(key: bytes) -> str:
    return base64.b32encode(key).decode("ascii").rstrip("=")


def unb32(text: str) -> bytes:
    text = str(text).strip().upper()
    return base64.b32decode(text + "=" * (-len(text) % 8))


def otpauth_uri(key: bytes, *, issuer: str, account: str) -> str:
    """What an authenticator app reads (the "Key Uri Format"), the secret in it: shown once, never kept."""
    from urllib.parse import quote
    label = quote(f"{issuer}:{account}", safe=":")
    return (f"otpauth://totp/{label}?secret={b32(key)}&issuer={quote(issuer, safe='')}"
            f"&algorithm={ALGORITHM}&digits={DIGITS}&period={PERIOD_S}")


def new_secret(now: datetime | None = None) -> tuple[bytes, dict]:
    """A secret drawn (the workstation's ``secrets``), and the document the executor reads."""
    import secrets
    key = secrets.token_bytes(SECRET_BYTES)
    doc = {"v": 1, "id": secrets.token_hex(8), "secret": b32(key), "algorithm": ALGORITHM, "digits": DIGITS,
           "period": PERIOD_S,
           "drawn_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")}
    return key, doc


# ── The executor's side: the secret, the register ───────────────────────────────────

class Unavailable(Exception):
    """The secret, or the register, does not read — its reason, never its content."""


@dataclass(frozen=True)
class Secret:
    id: str
    key: bytes


def directory(where=None) -> Path:
    return Path(where) if where is not None else rq.executor_dir()


def _read_private(path: Path, limit: int, what: str) -> bytes | None:
    """A regular file of this user, read by it alone, never through a link — None when absent."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    except OSError as e:
        raise Unavailable(f"{what} does not open ({type(e).__name__}: a link, or no right)") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise Unavailable(f"{what} is not a regular file")
        if st.st_uid != os.getuid():
            raise Unavailable(f"{what} is not the executor's user's (uid {st.st_uid})")
        if st.st_mode & 0o077:
            raise Unavailable(f"{what} is readable by others (mode {stat.S_IMODE(st.st_mode):o}, 600 expected)")
        data = os.read(fd, limit + 1)
    finally:
        os.close(fd)
    if len(data) > limit:
        raise Unavailable(f"{what} is larger than {limit} bytes")
    return data


def read_secret(where=None) -> Secret:
    """The secret the executor checks codes with. Unavailable — its reason, never its content."""
    data = _read_private(directory(where) / SECRET_NAME, SECRET_MAX_BYTES, SECRET_NAME)
    if data is None:
        raise Unavailable(f"{SECRET_NAME} absent: no secret was drawn for this executor")
    return secret_of(data)


def secret_of(data: bytes) -> Secret:
    """The secret a document holds, of the one form the executor checks codes with — Unavailable otherwise,
    its reason, never its content."""
    try:
        doc = json.loads(data)
        key = unb32(doc["secret"])
        ok = (doc.get("v") == 1 and isinstance(doc.get("id"), str) and _ID.fullmatch(doc["id"])
              and doc.get("algorithm") == ALGORITHM and doc.get("digits") == DIGITS
              and doc.get("period") == PERIOD_S and len(key) >= MIN_SECRET_BYTES)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        ok, key = False, b""
    if not ok:
        raise Unavailable(f"{SECRET_NAME} is not a secret of this form (TOTP, {ALGORITHM}, {DIGITS} digits, "
                          f"{PERIOD_S} s, at least {MIN_SECRET_BYTES * 8} bits): draw it again")
    return Secret(id=doc["id"], key=key)


def place(data: bytes, where=None) -> Secret:
    """The secret drawn on the workstation (scripts/restore_code.py draw, its document on this standard input),
    placed beside the executor: checked of its form first, then written at once (a new file 0600, fsync'd,
    renamed over the old one, the directory fsync'd) — the old secret no longer holds, its register neither (a
    register is its secret's). The directory made 0700 when absent; refused when it is a link, not this user's,
    or open to others. Unavailable — its reason, never the secret."""
    from eregion_core import channel_reader
    if not data.strip():
        raise Unavailable("nothing on the standard input (the draw refused, above?): nothing placed, the secret "
                          "before still holds")
    if len(data) > SECRET_MAX_BYTES:
        raise Unavailable(f"more than {SECRET_MAX_BYTES} bytes on the standard input: nothing placed")
    secret = secret_of(data)
    d = directory(where)
    try:
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = os.lstat(d)
    except OSError as e:
        raise Unavailable(f"{d} is not made ({type(e).__name__}): nothing placed") from None
    if not stat.S_ISDIR(st.st_mode):
        raise Unavailable(f"{d} is not a directory (a link?): nothing placed")
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise Unavailable(f"{d} is not this user's alone (uid {st.st_uid}, mode {stat.S_IMODE(st.st_mode):o}, "
                          "700 expected): nothing placed")
    try:
        channel_reader.write_file(d / SECRET_NAME, data.decode("utf-8"), mode=0o600, sync=True)
    except (OSError, UnicodeDecodeError) as e:
        raise Unavailable(f"{SECRET_NAME} does not write ({type(e).__name__}): nothing placed") from None
    return secret


def read_state(secret_id: str, where=None) -> dict:
    """The register of the secret ``secret_id``: the last step taken, the wrong codes, the hard lock. A fresh
    one when absent or another secret's (drawn again). Unavailable when it does not read."""
    fresh = {"v": 1, "secret": secret_id, "last_step": -1, "fails": [], "hard_locked": False}
    data = _read_private(directory(where) / STATE_NAME, STATE_MAX_BYTES, STATE_NAME)
    if data is None:
        return fresh
    try:
        doc = json.loads(data)
        if doc.get("secret") != secret_id:
            return fresh
        fails = [(float(at), str(vm)) for at, vm in doc["fails"]]
        return {"v": 1, "secret": secret_id, "last_step": int(doc["last_step"]), "fails": fails,
                "hard_locked": bool(doc.get("hard_locked"))}
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise Unavailable(f"{STATE_NAME} is not a register of codes (left as it is: read it, or draw the "
                          "secret again)") from None


def write_state(state: dict, where=None) -> None:
    """Written durably — the file fsync'd, renamed, its directory fsync'd — before anything runs."""
    from eregion_core import channel_reader
    state = {**state, "fails": [list(f) for f in state["fails"][-FAILS_KEPT:]]}
    try:
        channel_reader.write_file(directory(where) / STATE_NAME, json.dumps(state, sort_keys=True), mode=0o600,
                                  sync=True)
    except OSError as e:
        raise Unavailable(f"{STATE_NAME} does not write ({type(e).__name__})") from None


# ── The check ───────────────────────────────────────────────────────────────────────

def _hhmm(at: float) -> str:
    return datetime.fromtimestamp(at, timezone.utc).strftime("%H:%M:%S UTC")


def lock_refusal(state: dict, vm: str, at: float) -> rq.Refused | None:
    """The lock that holds now, said with its end — None when none."""
    if state["hard_locked"]:
        return rq.Refused("code_locked", f"{rq.REFUSALS['code_locked']}: {HARD_FAILS} wrong codes within "
                                         f"{HARD_WINDOW_S // 3600} h — locked until a new secret is drawn, {DRAW}")
    recent = sorted(t for t, _ in state["fails"] if at - t < FAIL_WINDOW_S)
    mine = sorted(t for t, v in state["fails"] if v == vm and at - t < FAIL_WINDOW_S)
    if len(recent) >= GLOBAL_FAILS:
        return rq.Refused("code_locked", f"{rq.REFUSALS['code_locked']}: {len(recent)} wrong codes within "
                                         f"{FAIL_WINDOW_S // 60} min — every restore from a button locked until "
                                         f"{_hhmm(recent[-GLOBAL_FAILS] + FAIL_WINDOW_S)}")
    if len(mine) >= VM_FAILS:
        return rq.Refused("code_locked", f"{rq.REFUSALS['code_locked']}: {len(mine)} wrong codes for {vm} within "
                                         f"{FAIL_WINDOW_S // 60} min — its restore locked until "
                                         f"{_hhmm(mine[-VM_FAILS] + FAIL_WINDOW_S)}")
    return None


def matched_step(key: bytes, code: str, at: float) -> int | None:
    """The step the code is for, among ``now - STEPS_BACK`` … ``now`` — every one compared in constant time,
    none skipped; None when none."""
    now = step_of(at)
    found = None
    for step in range(now - STEPS_BACK, now + 1):
        if hmac.compare_digest(hotp(key, step).encode(), code.encode()):
            found = step
    return found


def _failed(state: dict, vm: str, at: float, code: str, detail: str, where) -> rq.Refused:
    state["fails"] = [f for f in state["fails"] if at - f[0] < HARD_WINDOW_S] + [(at, vm)]
    if len(state["fails"]) >= HARD_FAILS:
        state["hard_locked"] = True
    write_state(state, where)
    locked = lock_refusal(state, vm, at)
    if locked is not None:
        return locked
    left = min(VM_FAILS - sum(1 for t, v in state["fails"] if v == vm and at - t < FAIL_WINDOW_S),
               GLOBAL_FAILS - sum(1 for t, _ in state["fails"] if at - t < FAIL_WINDOW_S))
    return rq.Refused(code, f"{detail} — {left} more before a lock of {FAIL_WINDOW_S // 60} min")


def check(typed_vm: str, code: str, vm: str, at: float, where=None) -> rq.Refused | None:
    """The VM's name and the code a request carries, against the card's VM and the secret: None when they
    hold (the step written as taken), else the refusal — its reason, never the secret nor the code."""
    try:
        secret = read_secret(where)
    except Unavailable as e:
        return rq.Refused("second_factor", f"{rq.REFUSALS['second_factor']} ({e})")
    if typed_vm != vm:
        return rq.Refused("name_mismatch")
    if not _CODE.fullmatch(code or ""):
        return rq.Refused("code_wrong", f"the one-time code is {DIGITS} digits: nothing is counted")
    try:
        state = read_state(secret.id, where)
        locked = lock_refusal(state, vm, at)
        if locked is not None:
            return locked
        step = matched_step(secret.key, code, at)
        if step is None:
            return _failed(state, vm, at, "code_wrong", rq.REFUSALS["code_wrong"], where)
        if step <= state["last_step"]:
            return rq.Refused("code_used")   # TOT1c: never counted — a replay would only lock the operator out
        state["last_step"] = step
        write_state(state, where)
    except Unavailable as e:
        return rq.Refused("code_store_unavailable", f"{rq.REFUSALS['code_store_unavailable']} ({e})")
    return None


def status(where=None, at: float | None = None) -> str:
    """What the executor's status says of the second factor — never the secret, never a code."""
    at = time.time() if at is None else at
    try:
        secret = read_secret(where)
    except Unavailable as e:
        return f"absent: every restore from a button is refused ({e})"
    try:
        state = read_state(secret.id, where)
    except Unavailable as e:
        return f"register unreadable: every restore from a button is refused ({e})"
    locked = lock_refusal(state, "", at)
    if locked:
        return f"locked: {locked.reason}"
    held = [r.reason for r in (lock_refusal(state, v, at) for v in sorted({v for _, v in state["fails"]})) if r]
    said = "set: the VM's name and the operator's one-time code (TOT1)"
    return f"{said} — {len(held)} VM locked: {'; '.join(held)[:600]}" if held else said


def main(argv: list[str] | None = None) -> int:
    """``python -m glorfindel.restore_code place [DIR]``: the secret's document read on the standard input
    (``make restore-code``, or ``make imladris-restore-code`` in a throwaway container of the image on Imladris,
    without a network), placed beside the executor. Says the secret's id, never the secret."""
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] != "place" or len(args) > 2:
        print("usage: python -m glorfindel.restore_code place [DIR]  (the document on the standard input)",
              file=sys.stderr)
        return 2
    try:
        secret = place(sys.stdin.buffer.read(SECRET_MAX_BYTES + 1), args[1] if len(args) > 1 else None)
    except Unavailable as e:
        print(f"✗ restore code: {e}", file=sys.stderr)
        return 1
    print(f"✓ restore code: secret {secret.id} placed beside the restore executor — the one before no longer "
          "holds, its locks neither; read at the next request, nothing to restart", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
