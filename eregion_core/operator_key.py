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
when the key is drawn (the command reads it without echo, or refuses): never an argument, never a variable of
the environment, never written, never said. What it does not bound: a session that changes what the operator
runs (the checkout, the venv, his shell's files) can catch the passphrase as he types it — the hardware key
would (§9.13).

**Its format**: OpenSSH's private key format, encrypted (aes256-ctr, its key derived by bcrypt, ``KDF_ROUNDS``
rounds) — what ``ssh-keygen`` writes. ``cryptography`` reads and writes it with the ``bcrypt`` package,
declared in the workstation's extra (``dev``, pyproject.toml); without it, said (``make install``). Its file:
``~/.eregion/operator/operator_ed25519`` (0600). The directories this module manages (``.eregion``,
``operator``) are opened one by one without following a link, the key's directory of this user and 0700, the
key opened from it, never a link, never blocking on a special file. A key not encrypted, of a derivation weaker
than ``KDF_ROUNDS`` rounds of bcrypt, readable by others, or of another kind: refused, never used.
"""
from __future__ import annotations

import base64
import os
import stat
import struct
from pathlib import Path

from eregion_core import watch_key

KEY_FILE = "operator_ed25519"
KDF_ROUNDS = 64                     # bcrypt's rounds: about a third of a second, at each signature; the floor at load
CIPHER = "aes256-ctr"
KDF = "bcrypt"
PASSPHRASE_MIN = 12
FILE_MAX = 4096
# A file Imladris's deployment prepared in its user's home (Makefile, imladris-push): this host is Imladris.
IMLADRIS_MARK = ".eregion-host-ready"
HOMES = Path("/home")
NO_BCRYPT = ("the bcrypt package is absent: the operator's key (an encrypted OpenSSH key) is neither drawn nor "
             "opened without it — `make install` (requirements/dev.txt)")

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


def _secret(passphrase: str) -> bytes:
    try:
        return passphrase.encode("utf-8")
    except UnicodeEncodeError:
        raise watch_key.KeyUnavailable("the passphrase holds bytes the terminal did not give as text (not UTF-8): "
                                       "nothing done — check the terminal's encoding, then type it again") from None


def exists(directory: Path | None = None) -> bool:
    return os.path.lexists((Path(directory) if directory is not None else key_dir()) / KEY_FILE)


# ── The directory, opened without a link ──────────────────────────────────────────────

def _managed(directory: Path) -> tuple[Path, tuple[str, ...]]:
    """(the base opened as it is, the components opened one by one without a link): under the home, every
    component below it (``.eregion``, ``operator``); elsewhere (a test's tmp), the key's directory alone."""
    directory = Path(os.path.abspath(directory))
    home = Path(os.path.abspath(Path.home()))
    if home in directory.parents:
        return home, directory.relative_to(home).parts
    return directory.parent, (directory.name,)


def _open_dir(directory: Path, *, make: bool) -> int:
    """A descriptor of the key's directory, reached without following a link from the base; made 0700 when
    ``make`` and absent; this user's and 0700, or refused. Raises KeyUnavailable (FileNotFoundError when absent
    and not ``make``)."""
    base, parts = _managed(directory)
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for i, part in enumerate(parts):
            if make:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            try:
                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                raise
            except OSError:
                raise watch_key.KeyUnavailable(f"{base.joinpath(*parts[:i + 1])} is a link or not a directory: the "
                                               "operator's key is never reached through one") from None
            os.close(fd)
            fd = nfd
            st = os.fstat(fd)
            if st.st_uid != os.getuid():
                raise watch_key.KeyUnavailable(f"{base.joinpath(*parts[:i + 1])} belongs to uid {st.st_uid}, not to "
                                               "the operator's user")
        st = os.fstat(fd)
        if stat.S_IMODE(st.st_mode) & 0o077:
            if not make:
                raise watch_key.KeyUnavailable(f"{directory} is open to others (mode {stat.S_IMODE(st.st_mode):o}): "
                                               "the operator's key is never used there — `chmod 700` it")
            os.fchmod(fd, 0o700)
        return fd
    except BaseException:
        os.close(fd)
        raise


# ── The format ────────────────────────────────────────────────────────────────────────

def _string(blob: bytes, at: int) -> tuple[bytes, int]:
    (n,) = struct.unpack(">I", blob[at:at + 4])
    return blob[at + 4:at + 4 + n], at + 4 + n


def envelope(data: bytes) -> tuple[str, str, int]:
    """The cipher, the derivation and its rounds an OpenSSH private key file declares — read from the file
    itself, never trusted to the writer. ("none", "none", 0) for a key in clear. ValueError for no such file."""
    lines = data.strip().splitlines()
    if not lines or lines[0] != b"-----BEGIN OPENSSH PRIVATE KEY-----" or lines[-1] != b"-----END OPENSSH PRIVATE KEY-----":
        raise ValueError("not an OpenSSH private key")
    blob = base64.b64decode(b"".join(lines[1:-1]), validate=True)
    magic = b"openssh-key-v1\x00"
    if not blob.startswith(magic):
        raise ValueError("not an OpenSSH private key")
    try:
        cipher, at = _string(blob, len(magic))
        kdf, at = _string(blob, at)
        options, at = _string(blob, at)
        rounds = 0
        if kdf == b"bcrypt":
            _salt, o = _string(options, 0)
            (rounds,) = struct.unpack(">I", options[o:o + 4])
        return cipher.decode("ascii"), kdf.decode("ascii"), rounds
    except (struct.error, UnicodeDecodeError):
        raise ValueError("an OpenSSH private key cut short") from None


# ── Draw, load ────────────────────────────────────────────────────────────────────────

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
    secret = _secret(passphrase)
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    key = Ed25519PrivateKey.generate()
    try:
        sealed = PrivateFormat.OpenSSH.encryption_builder().kdf_rounds(KDF_ROUNDS).build(secret)
        data = key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, sealed)
    except UnsupportedAlgorithm:
        raise watch_key.KeyUnavailable(NO_BCRYPT) from None
    try:
        dfd = _open_dir(directory, make=True)
    except OSError as e:
        raise watch_key.KeyUnavailable(f"{directory}: {e}") from None
    try:
        if _lexists(KEY_FILE, dfd):
            raise watch_key.KeyUnavailable(f"an operator key is already in {directory}: never drawn again — "
                                           "`make operator-key` prints its pin, with its passphrase")
        tmp = f".{KEY_FILE}.{os.getpid()}.{os.urandom(6).hex()}"
        # Created by its full name (the test suite's guard reads a write by its path, never a dir_fd's), then
        # proved to be the very file the directory's descriptor holds under that name: a directory swapped
        # since it was opened refuses, nothing written (the file removed where it landed).
        fd = os.open(directory / tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            here = os.stat(tmp, dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError:
            here = None
        made = os.fstat(fd)
        if here is None or (here.st_dev, here.st_ino) != (made.st_dev, made.st_ino):
            os.close(fd)
            os.unlink(directory / tmp)
            raise watch_key.KeyUnavailable(f"{directory} changed while the key was drawn: nothing written")
        try:
            try:
                if os.write(fd, data) != len(data):
                    raise OSError(f"short write of {tmp}")
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                os.link(tmp, KEY_FILE, src_dir_fd=dfd, dst_dir_fd=dfd, follow_symlinks=False)
            except FileExistsError:
                raise watch_key.KeyUnavailable(f"an operator key is already in {directory}: never drawn again") from None
        finally:
            try:
                os.unlink(tmp, dir_fd=dfd)
            except FileNotFoundError:
                pass
        os.fsync(dfd)
        return watch_key.Signer(key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))
    except OSError as e:
        raise watch_key.KeyUnavailable(f"{directory}: {e}") from None
    finally:
        os.close(dfd)


def _lexists(name: str, dfd: int) -> bool:
    try:
        os.stat(name, dir_fd=dfd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _read(dfd: int, path: Path) -> bytes:
    """The key's bytes, opened from its directory's descriptor: never a link, never blocking (a FIFO), a
    regular file of this user, 0600, at most FILE_MAX."""
    try:
        fd = os.open(KEY_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    except FileNotFoundError:
        raise
    except OSError as e:
        raise watch_key.KeyUnavailable(f"{path} is not opened ({e.strerror}): a link is never followed") from None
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
    encrypted, of a weaker derivation, readable by others, or opened by another passphrase. Raises
    watch_key.KeyUnavailable (never saying the passphrase)."""
    directory = _place(directory, home, homes)
    path = directory / KEY_FILE
    absent = watch_key.KeyUnavailable(f"no operator key in {directory}: draw it once with `make operator-key`, "
                                      "then pin its public half at identity (EREGION_OPERATOR_KEY)")
    if not exists(directory):
        raise absent
    if not isinstance(passphrase, str) or not passphrase:
        raise watch_key.KeyUnavailable("no passphrase typed: nothing signed")
    secret = _secret(passphrase)
    try:
        dfd = _open_dir(directory, make=False)
    except FileNotFoundError:
        raise absent from None
    except OSError as e:
        raise watch_key.KeyUnavailable(f"{directory}: {e}") from None
    try:
        data = _read(dfd, path)
    except FileNotFoundError:
        raise absent from None
    except OSError as e:
        raise watch_key.KeyUnavailable(f"{path}: {e}") from None
    finally:
        os.close(dfd)
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (Encoding, NoEncryption, PrivateFormat,
                                                              load_ssh_private_key)
    try:
        cipher, kdf, rounds = envelope(data)
    except ValueError as e:
        raise watch_key.KeyUnavailable(f"{path}: {e}: never used") from None
    if kdf == "none":
        raise watch_key.KeyUnavailable(f"{path} is not encrypted: never used — a key a session could read signs "
                                       "nothing (draw another with `make operator-key`, then pin it)")
    if cipher != CIPHER or kdf != KDF or rounds < KDF_ROUNDS:
        raise watch_key.KeyUnavailable(f"{path} is encrypted by {cipher}, {kdf} at {rounds} rounds — weaker than "
                                       f"{CIPHER}, {KDF} at {KDF_ROUNDS}: never used (draw another, then pin it)")
    try:
        key = load_ssh_private_key(data, secret)
    except UnsupportedAlgorithm:
        raise watch_key.KeyUnavailable(NO_BCRYPT) from None
    except TypeError:
        raise watch_key.KeyUnavailable(f"{path} is not encrypted: never used") from None
    except ValueError as e:
        raise watch_key.KeyUnavailable("the passphrase does not open the operator's key, or the file is not one "
                                       f"({type(e).__name__}): nothing signed") from None
    if not isinstance(key, Ed25519PrivateKey):
        raise watch_key.KeyUnavailable(f"{path} is not an Ed25519 key: never used")
    return watch_key.Signer(key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()))
