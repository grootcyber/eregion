#!/usr/bin/env python3
"""identity_act — the operator's gesture for a heavy verb of identity (IR1ch, #1503;
docs/design/reponse-identite.md, §9.13).

    make operator-key                           # once, on the workstation: draw the key, print its pin
    make identity-act REQUEST=<id> [DRY_RUN=1]  # each heavy verb: read, show, type, sign, deposit

The operator types it on his workstation — at its keyboard, or from his phone through the private network
and the workstation's SSH server (MOB1, docs/demarrer/mobile.md): the key never leaves the workstation.
In order, each step stopping the next one:

  0  the guard     never in a code session (EREGION_AGENT_SESSION, a lot's worktree: bench_shared.session_refusal),
                   never on Imladris (the key lives on the workstation), and a terminal on stdin — a name
                   « typed » through a pipe is no name typed. This guard is the command's, against a mistake:
                   what keeps a session from signing is the key's passphrase (eregion_core/operator_key.py, Q9.9)
  1  the key       the operator's key is there (`make operator-key`) — never drawn here
  2  the request   read on Imladris by the pinned SSH (the Makefile checked its host key: imladris-known),
                   ``eregion/runs/console/identity/<id>.json``, never through a link, bounded; its bytes kept
  3  shown         every field of it, whole (folded), each character a terminal would not print written as its code
  4  the name      the target's name typed here, then « [y/N] »: nothing typed, or no « y », and nothing is signed
  5  signed        the key opened by its passphrase, typed in the terminal (getpass: never an argument, never the
                   environment, never written); the request's digest (sha256 of the very bytes shown) and the name
                   typed signed under the operator's domain (eregion_core/identity_operator.py)
  6  deposited     beside the request, ``<id>.operator.json`` (written aside, never over a file, then renamed; 0600)

DRY_RUN=1: 0 to 5, then what 6 would do — nothing deposited. ``identity`` (IR1cf) verifies the approval with
the key it pins (EREGION_OPERATOR_KEY), then compares the name typed with the name it reads in Graph:
another name, and nothing runs. REQUEST and DRY_RUN reach the script through the environment, never expanded
by make, and are checked here; Imladris's ssh command too (IDENTITY_H0_SSH), never printed.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE.parent), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bench_shared as bs  # noqa: E402
from eregion_core import identity_operator as op  # noqa: E402
from eregion_core import operator_key  # noqa: E402
from eregion_core import watch_key  # noqa: E402

YES = ("o", "oui", "y", "yes")
REMOTE_DIR = "eregion/runs/console/identity"
READ_MAX = 16 * 1024
FOLD = 96                           # a value longer than this is shown whole, on several lines
NEVER = "never holds nor uses the operator's key. The operator runs it"
_ID = re.compile(r"[0-9a-f]{32}")


def shown(text) -> str:
    """``text`` as a terminal may print it: every character that is not printable written as its code."""
    return "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in str(text))


def lines_of(doc, prefix: str = "") -> list[str]:
    """Every field of the request, flattened (``card.id: …``), its signature aside, each name and value shown
    whole — a long value folded on lines of its own, never cut."""
    out: list[str] = []
    if isinstance(doc, dict):
        for k in sorted(doc, key=str):
            if not prefix and k == "sig":
                continue
            out += lines_of(doc[k], f"{prefix}{shown(k)}.")
        return out
    value = shown(json.dumps(doc, ensure_ascii=False) if not isinstance(doc, str) else doc)
    head, rest = value[:FOLD], value[FOLD:]
    return [f"  {prefix[:-1]}: {head}"] + [f"      {rest[i:i + FOLD]}" for i in range(0, len(rest), FOLD)]


class Steps:
    """The outside steps, each a parameter: the tests run the command on fakes."""

    def __init__(self, env: dict):
        self.env = env

    def _base(self) -> list[str]:
        base = bs.ssh_argv("IDENTITY_H0_SSH", self.env)
        if not base:
            raise RuntimeError("IDENTITY_H0_SSH is empty: run it via make identity-act")
        if not bs.host_key_pinned(base):
            raise RuntimeError("Imladris's host key is not verified by its fingerprint (HOST_SSH_FINGERPRINT, "
                               "make imladris-known)")
        return base

    def read(self, rid: str) -> bytes:
        """The request's bytes on Imladris: 3 when absent, 4 a link, never followed; bounded."""
        f = f"{REMOTE_DIR}/{rid}.json"
        argv = bs.remote(self._base(), f"test -e {f} || exit 3; test ! -L {f} || exit 4; head -c {READ_MAX + 1} {f}")
        # The bytes as they are, never decoded nor their ends of line turned: their digest is what is signed.
        try:
            got = subprocess.run(argv, capture_output=True, timeout=60, cwd=bs.REPO)
        except FileNotFoundError:
            raise RuntimeError(f"{argv[0]}: command not found") from None
        except subprocess.TimeoutExpired:
            raise RuntimeError("Imladris did not answer over SSH in 60 s") from None
        if got.returncode == 3:
            raise RuntimeError(f"no request {rid} on Imladris (withdrawn, or already taken)")
        if got.returncode == 4:
            raise RuntimeError(f"the request {rid} is a link on Imladris: never followed")
        if got.returncode != 0:
            said = bs.Result(got.returncode, "", got.stderr.decode("utf-8", "replace")).first_error()
            raise RuntimeError(f"Imladris did not answer over SSH ({said})")
        data = bytes(got.stdout)
        if len(data) > READ_MAX:
            raise RuntimeError(f"the request {rid} is larger than {READ_MAX} bytes: not one")
        return data

    def deposit(self, rid: str, text: str, nonce: str) -> None:
        """The approval beside the request: written aside (``set -C``: never over a file already there, never
        through a link), then renamed onto its name (``mv -T``: never into a directory of that name)."""
        d = REMOTE_DIR
        command = (f"umask 077; set -C; test -d {d} && test ! -L {d} || exit 3; "
                   f"cat > {d}/.{rid}.operator.{nonce} && mv -fT {d}/.{rid}.operator.{nonce} {d}/{rid}{op.SUFFIX}")
        res = bs.run(bs.remote(self._base(), command), stdin=text, timeout=60)
        if res.rc == 3:
            raise RuntimeError(f"{d} is not a directory on Imladris, or a link (identity's place: IR1ci)")
        if not res.ok:
            raise RuntimeError(f"the approval could not be written on Imladris ({res.first_error()})")


def _ask(ask, prompt: str) -> str:
    try:
        return ask(prompt)
    except EOFError:
        return ""


def confirm(rid: str, data: bytes, ask, say) -> str | None:
    """The request shown, the target's name typed, then « [y/N] »: the name typed, or None."""
    try:
        doc = op.loads_strict(data)
    except ValueError:
        say(f"✗ The request {rid} is not strict JSON (UTF-8, no field twice, no NaN): nothing signed.")
        return None
    if not isinstance(doc, dict) or doc.get("id") != rid:
        say(f"✗ What Imladris holds under {rid} is not that request: nothing signed.")
        return None
    say(f"Request {rid} ({op.digest(data)}), as the console wrote it, every field whole:")
    for line in lines_of(doc):
        say(line)
    say("identity compares the name you type with the name it reads in Graph: another name, and nothing runs.")
    typed = _ask(ask, "Type the target's name to approve this verb: ").strip()
    why = op.typed_refusal(typed)
    if why:
        say(f"✗ {why}: nothing signed.")
        return None
    answer = _ask(ask, f"Sign the approval of {rid} for “{shown(typed)}”? [y/N] ").strip().lower()
    if answer not in YES:
        say("Nothing signed.")
        return None
    return typed


def key(env: dict, *, cwd=None, here=None, say=print, ask_secret=getpass.getpass, tty: bool | None = None,
        directory: Path | None = None, home: Path | None = None, homes: Path | None = None) -> int:
    """``make operator-key``: the key drawn once on the workstation, encrypted by a passphrase typed twice; its
    pin printed. A key already there: its passphrase typed once, its pin printed — never drawn again."""
    refusal = bs.session_refusal(env, cwd, here, never=NEVER)
    if refusal:
        say(f"✗ make operator-key refused: {refusal}. No key drawn.")
        return 1
    why = operator_key.imladris_refusal(home, homes)
    if why:
        say(f"✗ make operator-key refused: {why}. No key drawn.")
        return 1
    if not (tty if tty is not None else sys.stdin.isatty()):
        say("✗ No terminal: the passphrase is typed at the keyboard, never through a pipe. No key drawn.")
        return 1
    d = Path(directory) if directory is not None else operator_key.key_dir()
    existed = operator_key.exists(d)
    try:
        if existed:
            signer = operator_key.load(_ask(ask_secret, "Passphrase of the operator's key: "), d, home=home,
                                       homes=homes)
        else:
            first = _ask(ask_secret, f"Passphrase for the operator's key (at least {operator_key.PASSPHRASE_MIN} "
                                     "characters, asked at each signature): ")
            why = operator_key.passphrase_refusal(first)
            if why:
                say(f"✗ {why}: no key drawn.")
                return 1
            if _ask(ask_secret, "The same passphrase again: ") != first:
                say("✗ The two passphrases differ: no key drawn.")
                return 1
            signer = operator_key.draw(first, d, home=home, homes=homes)
    except watch_key.KeyUnavailable as e:
        say(f"✗ The operator's key: {e}")
        return 1
    say(f"{'✓ The operator key already exists' if existed else '✓ Operator key created'}: {d / operator_key.KEY_FILE} "
        "(encrypted by its passphrase, 0600, never leaves this workstation).")
    say(f"  {op.KEY_ENV}={watch_key.public_text(signer.public)}")
    say(f"  Fingerprint: {signer.fingerprint}")
    say("  Pin it at identity: this line in Imladris's host.env, then make imladris-push (docs/operations.md).")
    return 0


def main(argv: list[str] | None = None, env: dict | None = None, *, cwd=None, here=None, ask=input, say=print,
         ask_secret=getpass.getpass, steps: Steps | None = None, tty: bool | None = None,
         directory: Path | None = None, home: Path | None = None, homes: Path | None = None) -> int:
    env = dict(os.environ) if env is None else env
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("command", nargs="?", choices=("act", "key"), default="act")
    p.add_argument("--request", default=env.get("IDENTITY_REQUEST") or "")
    p.add_argument("--dry-run", action="store_true", default=(env.get("IDENTITY_DRY_RUN") or "") == "1")
    p.add_argument("--guard-only", action="store_true",
                   help="the guard alone: make runs it before anything else is expanded")
    args = p.parse_args(argv)
    if args.command == "key":
        return key(env, cwd=cwd, here=here, say=say, ask_secret=ask_secret, tty=tty, directory=directory,
                   home=home, homes=homes)

    refusal = bs.session_refusal(env, cwd, here, never=NEVER)
    if refusal:
        say(f"✗ make identity-act refused: {refusal}. Nothing signed.")
        return 1
    why = operator_key.imladris_refusal(home, homes)
    if why:
        say(f"✗ make identity-act refused: {why}. Nothing signed.")
        return 1
    if args.guard_only:
        return 0
    if not (sys.stdin.isatty() if tty is None else tty):
        say("✗ No terminal: the target's name is typed at the keyboard, never through a pipe. Nothing signed.")
        return 1
    rid = args.request.strip()
    if not _ID.fullmatch(rid):
        say("✗ REQUEST=<id> required: the request's id the console shows (32 hex), make identity-act REQUEST=<id>")
        return 2
    if (env.get("IDENTITY_DRY_RUN") or "") not in ("", "1"):
        say("✗ Set DRY_RUN=1 or leave it empty")
        return 2
    if not operator_key.exists(directory):
        say("✗ No operator key on this workstation: draw it once with `make operator-key`, then pin it. Nothing read.")
        return 1
    steps = steps or Steps(env)
    say(f"→ 1/3 The request {rid}, read on Imladris")
    try:
        data = steps.read(rid)
    except RuntimeError as e:
        say(f"✗ {bs.scrub(str(e))}: nothing signed.")
        return 1
    say("→ 2/3 Shown, and the target's name typed")
    typed = confirm(rid, data, ask, say)
    if typed is None:
        return 1
    try:
        signer = operator_key.load(_ask(ask_secret, "Passphrase of the operator's key: "), directory, home=home,
                                   homes=homes)
    except watch_key.KeyUnavailable as e:
        say(f"✗ The operator's key: {e}")
        return 1
    now = datetime.now(timezone.utc)
    approval = op.sign(signer, request_id=rid, request_bytes=data, typed=typed, now=now)
    clock = f"signed at {now.isoformat(timespec='seconds')} by this workstation's clock"
    if args.dry_run:
        say(f"DRY_RUN: nothing deposited. Without it: {rid}{op.SUFFIX} (approval {approval['id']}, {clock}, valid "
            f"{op.MAX_LIFETIME_S} s) → Imladris:{REMOTE_DIR}/")
        return 0
    say("→ 3/3 The approval, beside the request")
    try:
        steps.deposit(rid, op.dumps(approval), approval["id"])
    except RuntimeError as e:
        say(f"✗ {bs.scrub(str(e))}: nothing deposited.")
        return 1
    say(f"✓ Approval deposited ({rid}{op.SUFFIX}, {clock}, valid {op.MAX_LIFETIME_S} s): identity verifies it, "
        "then the console tells the outcome on the card.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
