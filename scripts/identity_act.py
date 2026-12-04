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
  2  the request   read on Imladris by the pinned SSH alone (-F none, no global known_hosts, no shared
                   connection: ``ssh_refusal``, its form exactly; IR1cl: the argv built again from what it
                   checked, its known_hosts a private copy holding the one key of HOST_SSH_FINGERPRINT —
                   ``pinned_copy``, the same for the read and the deposit), by scripts/identity_remote.py: the
                   directory identity reads, as Compose resolves it, each of its directories opened without a
                   link, the request a regular file, bounded; its bytes kept as they are; read as strict JSON
                   (a number only when shown as written: eregion_core/identity_operator.loads_strict)
  3  shown         what is approved in a fixed frame — the verb, the tenant, the principal's object id (IR1cl:
                   a request without them is none), its first 8 characters hidden (IR1cm: ``********-…``,
                   here and in the JSON) —, then the request as JSON, its keys sorted, indented,
                   every character out of ASCII written \\uXXXX: two different requests never show alike; a
                   warning when a decoded key or value holds one (a name that only looks like another is seen)
  4  the name      the target's name typed here, as typed (a blank at an end refuses it), then the first 8
                   characters of the principal's object id as the Discord card shows them (IR1cm, #1611: read
                   on the card the watch sends, never in this terminal — exactly 8 of 0-9, a-f, either case),
                   then « [y/N] »
  5  signed        the key opened by its passphrase, typed in the terminal without echo (``read_secret``: a
                   terminal that cannot hide it refuses, never a read in clear; never an argument, never the
                   environment, never written); the request's digest (sha256 of the very bytes shown), the
                   name typed and the 8 characters signed under the operator's domain
                   (eregion_core/identity_operator.py)
  6  deposited     beside the request, ``<id>.operator.json``, by scripts/identity_remote.py: written aside
                   (exclusive, 0600, whole), renamed in the same directory, opened without a link; an outcome
                   it cannot know (SSH cut, the directory not synced after the rename) said uncertain, with the
                   approval's id — never « nothing deposited »

DRY_RUN=1: 0 to 5, then what 6 would do — nothing deposited. ``identity`` (IR1cf) verifies the approval with
the key it pins (EREGION_OPERATOR_KEY), compares the 8 characters with the object id of the proposal the
watch signed (another principal: ``target_mismatch``, critical), then the name typed with the name it reads in
Graph: another name, and nothing runs. REQUEST and DRY_RUN reach the script through the environment, never expanded
by make, and are checked here; Imladris's ssh command too (IDENTITY_H0_SSH) and its host key's fingerprint
(IDENTITY_H0_FINGERPRINT, HOST_SSH_FINGERPRINT), never printed.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import os
import re
import shlex
import stat
import shutil
import struct
import subprocess
import sys
import tempfile
import warnings
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE.parent), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bench_shared as bs  # noqa: E402
from eregion_core import identity_operator as op  # noqa: E402
from eregion_core import identity_queue as iq  # noqa: E402
from eregion_core import operator_key  # noqa: E402
from eregion_core import watch_key  # noqa: E402

YES = ("o", "oui", "y", "yes")
REMOTE_DIR = "eregion/runs/console/identity"     # Compose's default: the remote reads the one it resolves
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
_FINGERPRINT = re.compile(r"SHA256:[A-Za-z0-9+/]{43}")
_IPV4 = re.compile(r"[0-9]{1,3}(\.[0-9]{1,3}){3}")
_USER = re.compile(r"[a-z_][a-z0-9_-]*")
_PATH = re.compile(r"[A-Za-z0-9_./~@+][A-Za-z0-9_./~@+-]*")      # infra/glorfindel-host/ssh_opts.sh's plain_path
# IR1cl (#1511, point 2): the options the pinned form may hold besides SSH_REQUIRED — nothing else, none twice.
SSH_PINNED = {"userknownhostsfile": None, "hostkeyalgorithms": "ssh-ed25519", "identitiesonly": "yes"}
KNOWN_MAX = 64 * 1024
# IR1cl r1: the private copy's path, as UserKnownHostsFile= reads it whole — absolute, no blank (a second file),
# no ``%`` nor ``$`` (ssh's tokens and variables), no ``~``: anything else is refused before ssh runs.
_COPY_PATH = re.compile(r"/[A-Za-z0-9_./+@-]*")
# The remote's codes that say nothing was deposited (scripts/identity_remote.py); any other is uncertain.
NOT_DEPOSITED = (2, 5, 6, 7, 8, 10, 11)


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


def ssh_form(base: list[str]) -> tuple[str, dict]:
    """(why this ssh command is not the pinned one alone, or "", what it names): ``-F none`` first,
    ``SSH_REQUIRED``, a dedicated known_hosts that is a regular, non-empty file (never /dev/null); IR1cl: then
    nothing but the pinned form — ``SSH_PINNED``, ``-i <key>``, each once —, a Unix user at an IPv4 address."""
    if base[:3] != ["ssh", "-F", "none"] or len(base) < 5 or "@" not in base[-1]:
        return "not `ssh -F none … <user>@<host>`: run it via make identity-act", {}
    options: dict[str, str] = {}
    for pair in _option_pairs(base[3:-1]):
        key, _, value = pair.replace(" ", "=", 1).partition("=")
        options.setdefault(key.strip().lower(), value.strip())
    for key, want in SSH_REQUIRED.items():
        if options.get(key, "").lower() != want:
            return f"its ssh does not hold {key}={want}: Imladris's host key would not be the pinned one alone", {}
    known = options.get("userknownhostsfile", "")
    try:
        st = os.stat(os.path.expanduser(known)) if known else None
    except OSError:
        st = None
    if st is None or not stat.S_ISREG(st.st_mode) or st.st_size == 0:
        return ("its known_hosts is not the dedicated file, verified by its fingerprint (HOST_SSH_FINGERPRINT, "
                "make imladris-known)"), {}
    words, seen, key_file = base[3:-1], [], ""
    i = 0
    while i < len(words):
        w = words[i]
        if w in ("-o", "-i") and i + 1 < len(words):
            name, value = w, words[i + 1]
            i += 2
        elif w.startswith("-o") and len(w) > 2:
            name, value = "-o", w[2:]
            i += 1
        else:
            return f"its ssh holds {shown(w)[:40]!r}: not the pinned form (make identity-act)", {}
        if name == "-i":
            if not _PATH.fullmatch(value):
                return "its ssh key is not a plain path: not the pinned form (make identity-act)", {}
            option, want = "-i", None
            key_file = value
        else:
            option, _, got = value.replace(" ", "=", 1).partition("=")
            option = option.strip().lower()
            want = SSH_REQUIRED.get(option, SSH_PINNED.get(option, ""))
            if want == "" or (want is not None and got.strip().lower() != want):
                return f"its ssh holds the option {shown(option)[:40]}: not the pinned form (make identity-act)", {}
        if option in seen:
            return f"its ssh holds {option} twice: not the pinned form (make identity-act)", {}
        seen.append(option)
    user, _, host = base[-1].partition("@")
    if not _USER.fullmatch(user) or not _IPV4.fullmatch(host):
        return "its target is not a Unix user at an IPv4 address: not the pinned form (make identity-act)", {}
    return "", {"user": user, "host": host, "known": os.path.expanduser(known), "key": key_file}


def ssh_refusal(base: list[str]) -> str:
    """Why this ssh command is not the pinned one alone, or "" (``ssh_form``)."""
    return ssh_form(base)[0]


def fingerprint_of(blob: bytes) -> str:
    """An OpenSSH host key's fingerprint, as ``ssh-keygen -l`` prints it: ``SHA256:`` and the unpadded base64."""
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def _ed25519_blob(text: str) -> bytes | None:
    try:
        blob = base64.b64decode(text, validate=True)
    except ValueError:
        return None
    head = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32)
    return blob if len(blob) == len(head) + 32 and blob.startswith(head) else None


def pinned_copy(known: str, host: str, want: str, into: Path) -> Path:
    """IR1cl (#1511, point 2): the known_hosts ssh is given — a private copy (``into``, 0700; the file 0600)
    holding one line, ``host``'s Ed25519 key whose fingerprint is ``want`` (HOST_SSH_FINGERPRINT), read in the
    dedicated file: a second key for Imladris there (a rotation, files merged) is never trusted. RuntimeError
    when the fingerprint is not one, or the file holds no key of it."""
    if not _FINGERPRINT.fullmatch(want or ""):
        raise RuntimeError("HOST_SSH_FINGERPRINT is required, a SHA256:… fingerprint: Imladris's host key is "
                           "pinned by it (make imladris-fingerprint)")
    try:
        fd = os.open(known, os.O_RDONLY | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError("not a regular file")
            data = os.read(fd, KNOWN_MAX + 1)
        finally:
            os.close(fd)
        if len(data) > KNOWN_MAX:
            raise OSError("too large")
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise RuntimeError("the dedicated known_hosts does not read (make imladris-known)") from None
    for line in text.splitlines():
        words = line.split()
        if len(words) < 3 or words[0].startswith(("#", "@")) or words[1] != "ssh-ed25519":
            continue
        blob = _ed25519_blob(words[2])
        if blob is not None and fingerprint_of(blob) == want:
            path = into / "known_hosts"
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as f:
                f.write(f"{host} ssh-ed25519 {base64.b64encode(blob).decode()}\n")
            return path
    raise RuntimeError("the dedicated known_hosts holds no Ed25519 key of HOST_SSH_FINGERPRINT: nothing sent "
                       "(make imladris-known)")


class Uncertain(RuntimeError):
    """The deposit's outcome is not known: the approval may lie beside the request."""


class Steps:
    """The outside steps, each a parameter: the tests run the command on fakes."""

    def __init__(self, env: dict):
        self.env = env
        self._argv: list[str] | None = None
        self._dir: Path | None = None

    def _base(self) -> list[str]:
        """The ssh argv built from what ``ssh_form`` checked — never the words it was given —, its known_hosts
        the private copy of the pinned key (``pinned_copy``): made once, the same for the read and the deposit
        (a dedicated file changed between the two changes nothing)."""
        if self._argv is not None:
            return self._argv
        base = shlex.split(self.env.get("IDENTITY_H0_SSH") or "")
        if not base:
            raise RuntimeError("IDENTITY_H0_SSH is empty: run it via make identity-act")
        why, form = ssh_form(base)
        if why:
            raise RuntimeError(why)
        self._dir = Path(tempfile.mkdtemp(prefix="identity-act-"))
        if not _COPY_PATH.fullmatch(str(self._dir)):
            self.close()
            raise RuntimeError("the temporary directory is not a plain absolute path (a blank, a %, a $, a ~): "
                               "ssh would read another known_hosts — set TMPDIR to a plain path; nothing sent")
        copy = pinned_copy(form["known"], form["host"], (self.env.get("IDENTITY_H0_FINGERPRINT") or "").strip(),
                           self._dir)
        key = ["-i", form["key"], "-o", "IdentitiesOnly=yes"] if form["key"] else []
        self._argv = ["ssh", "-F", "none", "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={copy}",
                      "-o", "HostKeyAlgorithms=ssh-ed25519", *key, "-o", "GlobalKnownHostsFile=/dev/null",
                      "-o", "UpdateHostKeys=no", "-o", "ControlMaster=no", "-o", "ControlPath=none",
                      f"{form['user']}@{form['host']}"]
        return self._argv

    def close(self) -> None:
        """The private copy removed."""
        if self._dir is not None:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir = None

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
        if got.returncode == 11:
            raise RuntimeError(f"Imladris: {self._said(got.stderr, 11)} (identity's place: IR1ci)")
        if got.returncode != 0:
            raise RuntimeError(f"Imladris did not answer over SSH ({self._said(got.stderr, got.returncode)})")
        data = bytes(got.stdout)
        if len(data) > READ_MAX:
            raise RuntimeError(f"the request {rid} is larger than {READ_MAX} bytes: not one")
        return data

    def deposit(self, rid: str, text: str, nonce: str) -> None:
        """The approval beside the request (scripts/identity_remote.py ``deposit``). RuntimeError: nothing
        deposited; ``Uncertain``: the outcome is not known (IR1cl, point 6)."""
        argv = self._remote("deposit", rid, nonce)
        try:
            got = subprocess.run(argv, input=text.encode("utf-8"), capture_output=True, timeout=60, cwd=bs.REPO)
        except FileNotFoundError:
            raise RuntimeError(f"{argv[0]}: command not found") from None
        except subprocess.TimeoutExpired:
            raise Uncertain("Imladris did not answer over SSH in 60 s") from None
        if got.returncode in (5, 11):
            raise RuntimeError(f"not deposited: {self._said(got.stderr, got.returncode)} (identity's place: IR1ci)")
        if got.returncode in NOT_DEPOSITED:
            raise RuntimeError(f"the approval could not be written on Imladris ({self._said(got.stderr, got.returncode)})")
        if got.returncode != 0:
            raise Uncertain(f"the deposit's outcome is unknown ({self._said(got.stderr, got.returncode)})")


def _ask(ask, prompt: str) -> str:
    try:
        return ask(prompt)
    except EOFError:
        return ""


def out_of_ascii(value) -> bool:
    """A key or a string of the decoded document holds a character out of ASCII — whatever its bytes were
    (``\\u0430`` written in ASCII is still a Cyrillic а): IR1cl, point 1."""
    if isinstance(value, dict):
        return any(out_of_ascii(k) or out_of_ascii(v) for k, v in value.items())
    if isinstance(value, list):
        return any(out_of_ascii(v) for v in value)
    return isinstance(value, str) and not value.isascii()


def masked(object_id: str) -> str:
    """An object id, its first ``op.PREFIX_LEN`` characters hidden (IR1cm): those the operator types are read on
    the Discord card the watch sends, never copied from what the console wrote."""
    return "*" * op.PREFIX_LEN + object_id[op.PREFIX_LEN:]


# IR1cm r1: what may stand between two of the 8 characters and still let them be read as one run — a blank, a
# dash, any punctuation, a JSON escape (``\\n``, ``\\t``) or a character written ``\\uXXXX`` (an invisible
# one): never a letter nor a digit, so a word between the halves stays a known limit (§9.13).
# IR1cm r2: its alternatives never overlap — a backslash is read only with the character after it, never alone —
# so each position is read one way: a line full of ``\\\\`` and ``\\"`` is masked in linear time (overlapping,
# they made the number of readings grow as Fibonacci, and a request of 600 bytes froze the command).
_BETWEEN = r"(?:\\u[0-9A-Fa-f]{4}|\\[^0-9A-Za-z]|\\[nrtbf]|[^0-9A-Za-z\\])*"


def hidden(line: str, prefix: str) -> str:
    """``line`` as the command shows it before the question: every run of the 8 characters ``prefix`` — either
    case, cut by blanks, dashes, punctuation or escapes — written ``*`` (IR1cm r1). The console writes the
    request it signs: ``by.name``, ``service``, ``card`` are its free strings, and the 8 characters there would
    be copied from it, never read on Discord."""
    if len(prefix) != op.PREFIX_LEN:
        return line
    run = re.compile(_BETWEEN.join(re.escape(c) for c in prefix), re.IGNORECASE)
    return run.sub(lambda m: "*" * len(m.group(0)), line)


def frame_of(doc: dict) -> list[str] | None:
    """What is approved, in a fixed frame (IR1cl, point 1): the verb, the tenant, the principal's immutable
    object id — the request's own fields (eregion_core/identity_queue.REQUEST_FIELDS) — or None when the request
    does not name them as identity reads them: the executor's own forms (``identity_queue._TENANT``, ``_GUID``),
    so a tenant it refuses — a look-alike, a long one full of blanks — is never framed, and a target it takes
    — an object id in capitals — always is. IR1cm: the object id's first 8 characters hidden (``masked``)."""
    verb, tenant, target = doc.get("verb"), doc.get("tenant"), doc.get("target")
    if verb not in iq.VERBS or not isinstance(tenant, str) or not iq._TENANT.fullmatch(tenant) \
            or not isinstance(target, str) or not iq._GUID.fullmatch(target):
        return None
    return ["  ┌ What you approve", f"  │ verb       {verb}", f"  │ tenant     {shown(tenant)}",
            f"  │ principal  {masked(target)}   (its object id: it never changes — its first 8 characters are "
            "on the Discord card)",
            "  └ The request in full:"]


def confirm(rid: str, data: bytes, ask, say) -> tuple[str, str] | None:
    """The request shown, the target's name typed, the 8 characters of its object id read on the Discord card
    (IR1cm), then « [y/N] »: (the name typed, the 8 characters in lower case), or None."""
    try:
        doc = op.loads_strict(data)
    except ValueError:
        say(f"✗ The request {rid} is not strict JSON (UTF-8, no field twice, no NaN, no number out of range): "
            "nothing signed.")
        return None
    if not isinstance(doc, dict) or doc.get("id") != rid:
        say(f"✗ What Imladris holds under {rid} is not that request: nothing signed.")
        return None
    frame = frame_of(doc)
    if frame is None:
        say(f"✗ The request {rid} does not name a verb of identity, a tenant and a principal's object id: "
            "nothing signed.")
        return None
    eight = doc["target"][:op.PREFIX_LEN]
    say(hidden(f"Request {rid} ({op.digest(data)}), as the console wrote it (JSON, keys sorted, out of ASCII as "
               "\\uXXXX):", eight))
    # IR1cm: never the 8 characters — the frame masks the target itself (frame_of); here (r1) every run of them,
    # the JSON's target and whatever the console wrote in another of its free strings (by.name, service, card).
    for line in frame + lines_of(doc):
        say(hidden(line, eight))
    if out_of_ascii(doc):
        say("⚠ The request holds characters out of ASCII, written \\uXXXX above: a name that looks like another "
            "may be another one.")
    say("identity compares the name you type with the name it reads in Graph: another name, and nothing runs.")
    # As typed (review r2): a blank at an end is refused, never trimmed into the name signed.
    typed = _ask(ask, "Type the target's name to approve this verb: ").rstrip("\r\n")
    why = op.typed_refusal(typed)
    if why:
        say(f"✗ {why}: nothing signed.")
        return None
    # IR1cm (#1611): a second channel — the card the watch sends to Discord, never the console's request.
    say("identity compares the 8 characters you type with the principal the watch proposed: read them on the "
        "Discord card, never here — another principal, and nothing runs.")
    prefix = _ask(ask, "Type the first 8 characters of the principal's object id, as the Discord card shows them: "
                  ).rstrip("\r\n")     # as typed, like the name: a blank refuses it
    why = op.prefix_refusal(prefix)
    if why:
        say(f"✗ {why}: nothing signed.")
        return None
    prefix = prefix.lower()
    answer = _ask(ask, f"Sign the approval of {rid} for “{shown(typed)}”, object id {prefix}-…? [y/N] "
                  ).strip().lower()
    if answer not in YES:
        say("Nothing signed.")
        return None
    return typed, prefix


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
    try:
        return _act(rid, args, steps, ask=ask, say=say, ask_secret=ask_secret, directory=directory, home=home,
                    homes=homes)
    finally:
        getattr(steps, "close", lambda: None)()   # the private known_hosts never outlives the gesture


def _act(rid: str, args, steps: Steps, *, ask, say, ask_secret, directory, home, homes) -> int:
    """Steps 2 to 6: read, shown and typed, signed, deposited."""
    say(f"→ 1/3 The request {rid}, read on Imladris")
    try:
        data = steps.read(rid)
    except RuntimeError as e:
        say(f"✗ {bs.scrub(str(e))}: nothing signed.")
        return 1
    say("→ 2/3 Shown, the target's name and the 8 characters of the Discord card typed")
    confirmed = confirm(rid, data, ask, say)
    if confirmed is None:
        return 1
    typed, prefix = confirmed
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
    try:
        approval = op.sign(signer, request_id=rid, request_bytes=data, typed=typed, target_prefix=prefix, now=now)
    except ValueError as e:
        say(f"✗ {e}: nothing signed.")
        return 1
    clock = f"signed at {now.isoformat(timespec='seconds')} by this workstation's clock"
    if args.dry_run:
        say(f"DRY_RUN: nothing deposited. Without it: {rid}{op.SUFFIX} (approval {approval['id']}, {clock}, valid "
            f"{op.MAX_LIFETIME_S} s) → on Imladris, beside the request, in identity's directory")
        return 0
    say("→ 3/3 The approval, beside the request")
    try:
        steps.deposit(rid, op.dumps(approval), approval["id"])
    except Uncertain as e:
        say(f"⚠ {bs.scrub(str(e))}: the approval {approval['id']} may lie beside the request — identity takes it "
            f"if it does, within {op.MAX_LIFETIME_S} s. To be sure, make the gesture again: a new approval "
            "replaces it.")
        return 1
    except RuntimeError as e:
        say(f"✗ {bs.scrub(str(e))}: nothing deposited.")
        return 1
    say(f"✓ Approval deposited ({rid}{op.SUFFIX}, {clock}, valid {op.MAX_LIFETIME_S} s): identity verifies it, "
        "then the console tells the outcome on the card.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
