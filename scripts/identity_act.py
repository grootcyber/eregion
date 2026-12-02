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
  2  the request   read on Imladris by the pinned SSH alone (-F none, the dedicated known_hosts, no global one,
                   no shared connection: ``ssh_refusal``), by scripts/identity_remote.py: every directory of
                   ``eregion/runs/console/identity`` opened without a link, the request a regular file, bounded;
                   its bytes kept as they are; read as strict JSON
  3  shown         the request as JSON, its keys sorted, indented, every character out of ASCII written \\uXXXX:
                   two different requests never show alike (a name that only looks like another is seen)
  4  the name      the target's name typed here, as typed (a blank at an end refuses it), then « [y/N] »
  5  signed        the key opened by its passphrase, typed in the terminal without echo (``read_secret``: a
                   terminal that cannot hide it refuses, never a read in clear; never an argument, never the
                   environment, never written); the request's digest (sha256 of the very bytes shown) and the
                   name typed signed under the operator's domain (eregion_core/identity_operator.py)
  6  deposited     beside the request, ``<id>.operator.json``, by scripts/identity_remote.py: written aside
                   (exclusive, 0600), renamed in the same directory, opened without a link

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
import shlex
import stat
import subprocess
import sys
import warnings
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
REMOTE = _HERE / "identity_remote.py"
READ_MAX = 16 * 1024
NEVER = "never holds nor uses the operator's key. The operator runs it"
# The options the command's ssh must hold, whatever else it holds (the first value of an option wins, as in
# ssh): the pinned file alone, no global one, no host key learnt, no shared connection (review r2) — the
# Makefile's IDENTITY_ACT_SSH, IR1ci's form.
SSH_REQUIRED = {"stricthostkeychecking": "yes", "globalknownhostsfile": "/dev/null", "updatehostkeys": "no",
                "controlmaster": "no", "controlpath": "none"}
NO_HIDDEN = ("the terminal could not hide the passphrase: it is never read in clear — run the command in a "
             "terminal (the workstation's, or the phone's SSH session)")
_ID = re.compile(r"[0-9a-f]{32}")


def shown(text) -> str:
    """``text`` as a terminal may print it: every character that is not printable written as its code."""
    return "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in str(text))


def lines_of(doc: dict) -> list[str]:
    """The request as the operator reads it: JSON, keys sorted, indented, ASCII only (``\\uXXXX`` for the rest),
    its signature aside — a nested field and a key holding a dot, a string and an array, an empty object, an
    escape and its text: each written apart (review r2)."""
    body = {k: v for k, v in doc.items() if k != "sig"}
    return ["  " + shown(line) for line in json.dumps(body, indent=2, sort_keys=True, ensure_ascii=True).splitlines()]


def read_secret(prompt: str, reader=getpass.getpass) -> str | None:
    """The passphrase, read without echo on the terminal — None when the terminal cannot hide it: ``getpass``
    would then warn and read it in clear (review r2), and the warning is a refusal, before any read."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return reader(prompt)
        except getpass.GetPassWarning:
            return None
        except EOFError:
            return ""


def _option_pairs(words: list[str]):
    for i, w in enumerate(words):
        if w == "-o" and i + 1 < len(words):
            yield words[i + 1]
        elif w.startswith("-o") and len(w) > 2:
            yield w[2:]


def ssh_refusal(base: list[str]) -> str:
    """Why this ssh command is not the pinned one alone, or "": ``-F none`` first, ``SSH_REQUIRED``, and a
    dedicated known_hosts that is a regular, non-empty file (never /dev/null)."""
    if base[:3] != ["ssh", "-F", "none"] or len(base) < 5 or "@" not in base[-1]:
        return "not `ssh -F none … <user>@<host>`: run it via make identity-act"
    options: dict[str, str] = {}
    for pair in _option_pairs(base[3:-1]):
        key, _, value = pair.replace(" ", "=", 1).partition("=")
        options.setdefault(key.strip().lower(), value.strip())
    for key, want in SSH_REQUIRED.items():
        if options.get(key, "").lower() != want:
            return f"its ssh does not hold {key}={want}: Imladris's host key would not be the pinned one alone"
    known = options.get("userknownhostsfile", "")
    try:
        st = os.stat(os.path.expanduser(known)) if known else None
    except OSError:
        st = None
    if st is None or not stat.S_ISREG(st.st_mode) or st.st_size == 0:
        return ("its known_hosts is not the dedicated file, verified by its fingerprint (HOST_SSH_FINGERPRINT, "
                "make imladris-known)")
    return ""


class Steps:
    """The outside steps, each a parameter: the tests run the command on fakes."""

    def __init__(self, env: dict):
        self.env = env

    def _base(self) -> list[str]:
        base = shlex.split(self.env.get("IDENTITY_H0_SSH") or "")
        if not base:
            raise RuntimeError("IDENTITY_H0_SSH is empty: run it via make identity-act")
        why = ssh_refusal(base)
        if why:
            raise RuntimeError(why)
        return base

    def _remote(self, *args: str) -> list[str]:
        """The ssh argv that runs scripts/identity_remote.py on Imladris, its source given whole."""
        command = shlex.join(["python3", "-I", "-c", REMOTE.read_text(encoding="utf-8"), *args])
        return bs.remote(self._base(), command)

    @staticmethod
    def _said(stderr: bytes, rc: int) -> str:
        return bs.Result(rc, "", stderr.decode("utf-8", "replace")).first_error()

    def read(self, rid: str) -> bytes:
        """The request's bytes on Imladris, as they are (never decoded nor their ends of line turned: their
        digest is what is signed)."""
        argv = self._remote("read", rid, str(READ_MAX))
        try:
            got = subprocess.run(argv, capture_output=True, timeout=60, cwd=bs.REPO, stdin=subprocess.DEVNULL)
        except FileNotFoundError:
            raise RuntimeError(f"{argv[0]}: command not found") from None
        except subprocess.TimeoutExpired:
            raise RuntimeError("Imladris did not answer over SSH in 60 s") from None
        if got.returncode == 3:
            raise RuntimeError(f"no request {rid} on Imladris (withdrawn, or already taken)")
        if got.returncode in (4, 5):
            raise RuntimeError(f"the request {rid} on Imladris: {self._said(got.stderr, got.returncode)} — never followed")
        if got.returncode != 0:
            raise RuntimeError(f"Imladris did not answer over SSH ({self._said(got.stderr, got.returncode)})")
        data = bytes(got.stdout)
        if len(data) > READ_MAX:
            raise RuntimeError(f"the request {rid} is larger than {READ_MAX} bytes: not one")
        return data

    def deposit(self, rid: str, text: str, nonce: str) -> None:
        """The approval beside the request (scripts/identity_remote.py ``deposit``)."""
        argv = self._remote("deposit", rid, nonce)
        try:
            got = subprocess.run(argv, input=text.encode("utf-8"), capture_output=True, timeout=60, cwd=bs.REPO)
        except FileNotFoundError:
            raise RuntimeError(f"{argv[0]}: command not found") from None
        except subprocess.TimeoutExpired:
            raise RuntimeError("Imladris did not answer over SSH in 60 s") from None
        if got.returncode == 5:
            raise RuntimeError(f"not deposited: {self._said(got.stderr, 5)} (identity's place: IR1ci)")
        if got.returncode != 0:
            raise RuntimeError(f"the approval could not be written on Imladris ({self._said(got.stderr, got.returncode)})")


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
        say(f"✗ The request {rid} is not strict JSON (UTF-8, no field twice, no NaN, no number out of range): "
            "nothing signed.")
        return None
    if not isinstance(doc, dict) or doc.get("id") != rid:
        say(f"✗ What Imladris holds under {rid} is not that request: nothing signed.")
        return None
    say(f"Request {rid} ({op.digest(data)}), as the console wrote it (JSON, keys sorted, out of ASCII as \\uXXXX):")
    for line in lines_of(doc):
        say(line)
    if not data.isascii():
        say("⚠ The request holds characters out of ASCII, written \\uXXXX above: a name that looks like another "
            "may be another one.")
    say("identity compares the name you type with the name it reads in Graph: another name, and nothing runs.")
    # As typed (review r2): a blank at an end is refused, never trimmed into the name signed.
    typed = _ask(ask, "Type the target's name to approve this verb: ").rstrip("\r\n")
    why = op.typed_refusal(typed)
    if why:
        say(f"✗ {why}: nothing signed.")
        return None
    answer = _ask(ask, f"Sign the approval of {rid} for “{shown(typed)}”? [y/N] ").strip().lower()
    if answer not in YES:
        say("Nothing signed.")
        return None
    return typed


def key(env: dict, *, cwd=None, here=None, say=print, ask_secret=read_secret, tty: bool | None = None,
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
            secret = ask_secret("Passphrase of the operator's key: ")
            if secret is None:
                say(f"✗ {NO_HIDDEN}. Nothing read.")
                return 1
            signer = operator_key.load(secret, d, home=home, homes=homes)
        else:
            first = ask_secret(f"Passphrase for the operator's key (at least {operator_key.PASSPHRASE_MIN} "
                               "characters, asked at each signature): ")
            if first is None:
                say(f"✗ {NO_HIDDEN}. No key drawn.")
                return 1
            why = operator_key.passphrase_refusal(first)
            if why:
                say(f"✗ {why}: no key drawn.")
                return 1
            again = ask_secret("The same passphrase again: ")
            if again is None:
                say(f"✗ {NO_HIDDEN}. No key drawn.")
                return 1
            if again != first:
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
         ask_secret=read_secret, steps: Steps | None = None, tty: bool | None = None,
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
    secret = ask_secret("Passphrase of the operator's key: ")
    if secret is None:
        say(f"✗ {NO_HIDDEN}. Nothing signed.")
        return 1
    try:
        signer = operator_key.load(secret, directory, home=home, homes=homes)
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
