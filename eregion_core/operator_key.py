"""IR1ch (#1503, docs/design/reponse-identite.md, §9.13; Q9.9 decided by Jonathan, 02/12): the operator's
key — the Ed25519 pair whose signature approves a heavy verb of identity (eregion_core/identity_operator.py).

**Drawn on the workstation**, by ``make operator-key`` (``draw``), never on Imladris (``imladris_refusal``: a
host whose homes hold the mark Imladris's deployment leaves), never drawn again (``load`` never draws one: a
key drawn when signing would sign for no pin). Its public half is pinned at ``identity`` only
(``EREGION_OPERATOR_KEY``).

**Encrypted by a passphrase** (Q9.9). The code sessions run as the operator's user on the workstation: a file
0600 is theirs to read, and the guard of the command (``EREGION_AGENT_SESSION``, a lot's worktree, a terminal)
is the command's, not the key's — a session that read the file would sign without the command. Encrypted, the
file alone signs nothing. The passphrase is typed by the operator in his terminal at each signature, and twice
when the key is drawn (``getpass`` on the tty, by the command): never an argument, never a variable of the
environment, never written, never said.

**Its format**: OpenSSH's private key format, encrypted (aes256-ctr, its key derived by bcrypt, ``KDF_ROUNDS``
rounds) — what ``ssh-keygen`` writes; ``cryptography`` reads and writes it, no dependency added. Its file:
``~/.eregion/operator/operator_ed25519`` (0600, its directory 0700, never through a link, never another's —
the rules of the watch's key). A key not encrypted, readable by others, or of another kind: refused, never used.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

from eregion_core import watch_key

KEY_FILE = "operator_ed25519"
KDF_ROUNDS = 64                     # bcrypt's rounds: about a third of a second, at each signature
PASSPHRASE_MIN = 12
FILE_MAX = 4096
# A file Imladris's deployment prepared in its user's home (Makefile, imladris-push): this host is Imladris.
IMLADRIS_MARK = ".eregion-host-ready"
HOMES = Path("/home")
_HOLDER = watch_key._Holder("the operator's user", "draw another (make operator-key), then pin the new public "
                                                   "key at identity (EREGION_OPERATOR_KEY in Imladris's host.env)")

# The tests point it at their own tmp dir: never the operator's.
KEY_DIR: Path | None = None


def key_dir() -> Path:
    return KEY_DIR if KEY_DIR is not None else Path.home() / ".eregion" / "operator"


def imladris_refusal(home: Path | None = None, homes: Path | None = None) -> str:
    """Why the operator's key may not be drawn nor used here, or "": never on Imladris (§9.3) — a host whose
    current home, or a home under ``/home`` (``sudo`` runs as root: its home is ``/root``), holds the mark
    Imladris's deployment leaves."""
    home = Path(home) if home is not None else Path.home()
    marks = [home / IMLADRIS_MARK] if (home / IMLADRIS_MARK).exists() else []
    marks += sorted(Path(homes if homes is not None else HOMES).glob(f"*/{IMLADRIS_MARK}"))
    if marks:
        return (f"this host is Imladris ({marks[0]}): the operator's key lives on the workstation, never where "
                "identity runs — root here would hold it")
    return ""


def passphrase_refusal(passphrase) -> str:
    """Why a passphrase is none to draw a key with, or ""."""
    if not isinstance(passphrase, str) or len(passphrase) < PASSPHRASE_MIN:
        return f"a passphrase of at least {PASSPHRASE_MIN} characters"
    return ""


def exists(directory: Path | None = None) -> bool:
    return (Path(directory) if directory is not None else key_dir()).joinpath(KEY_FILE).exists()


def _place(directory: Path | None, home, homes) -> Path:
    why = imladris_refusal(home, homes)
    if why:
        raise watch_key.KeyUnavailable(why)
    directory = Path(directory) if directory is not None else key_dir()
    why = watch_key._misplaced(directory)
    if why:
        raise watch_key.KeyUnavailable(why)
    return directory


def draw(passphrase: str, directory: Path | None = None, *, home: Path | None = None,
         homes: Path | None = None) -> watch_key.Signer:
    """The operator's key, drawn and written encrypted by ``passphrase`` — never over a key already there.
    Refused on Imladris. Raises watch_key.KeyUnavailable (never saying the passphrase)."""
    directory = _place(directory, home, homes)
    why = passphrase_refusal(passphrase)
    if why:
        raise watch_key.KeyUnavailable(why)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    try:
        watch_key._held_dir(directory, _HOLDER)
        path = directory / KEY_FILE
        if os.path.lexists(path):
            raise watch_key.KeyUnavailable(f"an operator key is already in {directory}: never drawn again — "
                                           "`make operator-key` prints its pin, with its passphrase")
        key = Ed25519PrivateKey.generate()
        sealed = PrivateFormat.OpenSSH.encryption_builder().kdf_rounds(KDF_ROUNDS).build(passphrase.encode("utf-8"))
        data = key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, sealed)
        tmp = directory / f".{KEY_FILE}.{os.getpid()}.{os.urandom(6).hex()}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            try:
                if os.write(fd, data) != len(data):
                    raise OSError(f"short write of {tmp}")
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                os.link(tmp, path)
            except FileExistsError:
                raise watch_key.KeyUnavailable(f"an operator key is already in {directory}: never drawn again") from None
        finally:
            tmp.unlink(missing_ok=True)
        watch_key._fsync_dir(directory)
        return watch_key.Signer(key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))
    except OSError as e:
        raise watch_key.KeyUnavailable(f"{directory}: {e}") from None


def _read(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise watch_key.KeyUnavailable(f"{path} is not a regular file")
        if st.st_uid != os.getuid():
            raise watch_key.KeyUnavailable(f"{path} belongs to uid {st.st_uid}, not to the operator's user")
        if st.st_mode & 0o077:
            raise watch_key.KeyUnavailable(f"{path} is readable by others (mode {stat.S_IMODE(st.st_mode):o}): never "
                                           "used — draw another, then pin it")
        data = os.read(fd, FILE_MAX + 1)
    finally:
        os.close(fd)
    if len(data) > FILE_MAX:
        raise watch_key.KeyUnavailable(f"{path} is larger than {FILE_MAX} bytes: not an operator key")
    return data


def load(passphrase: str, directory: Path | None = None, *, home: Path | None = None,
         homes: Path | None = None) -> watch_key.Signer:
    """The operator's key, already drawn, opened by ``passphrase`` — never draws one. Refused on Imladris, not
    encrypted, readable by others, or opened by another passphrase. Raises watch_key.KeyUnavailable (never
    saying the passphrase)."""
    directory = _place(directory, home, homes)
    path = directory / KEY_FILE
    if not (directory / KEY_FILE).exists():
        raise watch_key.KeyUnavailable(f"no operator key in {directory}: draw it once with `make operator-key`, "
                                       "then pin its public half at identity (EREGION_OPERATOR_KEY)")
    if not isinstance(passphrase, str) or not passphrase:
        raise watch_key.KeyUnavailable("no passphrase typed: nothing signed")
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (Encoding, NoEncryption, PrivateFormat,
                                                              load_ssh_private_key)
    try:
        data = _read(path)
    except OSError as e:
        raise watch_key.KeyUnavailable(f"{path}: {e}") from None
    try:
        key = load_ssh_private_key(data, passphrase.encode("utf-8"))
    except TypeError:
        raise watch_key.KeyUnavailable(f"{path} is not encrypted: never used — a key a session could read signs "
                                       "nothing (draw another with `make operator-key`, then pin it)") from None
    except (ValueError, UnsupportedAlgorithm) as e:
        raise watch_key.KeyUnavailable("the passphrase does not open the operator's key, or the file is not one "
                                       f"({type(e).__name__}): nothing signed") from None
    if not isinstance(key, Ed25519PrivateKey):
        raise watch_key.KeyUnavailable(f"{path} is not an Ed25519 key: never used")
    return watch_key.Signer(key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))

