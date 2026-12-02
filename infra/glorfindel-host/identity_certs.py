"""IR1ci (#1495; docs/operations.md, « L'exécuteur d'identité sur Imladris », gesture 2): the public parts of
the two keys drawn on Imladris, read from what `identity_host.sh certs` answered, then written on the
workstation — the workstation side of `make imladris-identity-certs`.

    <the answer of Imladris> | python infra/glorfindel-host/identity_certs.py

The answer never touches the disk before it is judged: read whole from the standard input, in memory, it
must be exactly two sections, `identity` then `reader`, each one PEM certificate and nothing else — no line
before, between or after, no other block. Each certificate is read by openssl and written again as openssl
prints it (`openssl x509`): what is written is a certificate, and only that. Both are judged before either
is written; their two destinations must differ, none a symbolic link nor a directory. Then each is written
through a draft beside it, mode 0600, its directory made 0700.

The destinations come from the environment, as data, never through a shell: EREGION_IDENTITY_CERT_OUT and
EREGION_READER_CERT_OUT (the Makefile's IDENTITY_CERT_OUT and READER_CERT_OUT, passed by `$(value …)`),
empty: ~/eregion-secrets/identity.crt and ~/eregion-secrets/dir-reader.crt.

What it can refuse, it refuses; what keeps a key from travelling is Imladris's side, which prints
certificates alone (`openssl x509`). Nothing is ever printed of what came back. Standard library and openssl.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

NAMES = ("identity", "reader")
DEFAULTS = {"identity": "eregion-secrets/identity.crt", "reader": "eregion-secrets/dir-reader.crt"}
ENV = {"identity": "EREGION_IDENTITY_CERT_OUT", "reader": "EREGION_READER_CERT_OUT"}
_CERT = r"-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+-----END CERTIFICATE-----\n"
ANSWER = re.compile(rf"-----EREGION identity-----\n({_CERT})-----EREGION reader-----\n({_CERT})")


class Refused(Exception):
    pass


def sections(raw: bytes) -> dict[str, str]:
    """The two certificates' texts, or Refused: the whole answer, two sections exactly, nothing beside."""
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        raise Refused("Imladris's answer is not plain text") from None
    m = ANSWER.fullmatch(text)
    if not m:
        raise Refused("Imladris's answer is not exactly two certificates, identity then reader, and nothing else")
    return dict(zip(NAMES, m.groups()))


def canonical(name: str, pem: str) -> tuple[str, str]:
    """(the certificate as openssl prints it, its end date), or Refused."""
    res = subprocess.run(["openssl", "x509", "-outform", "PEM"], input=pem, capture_output=True, text=True)
    out = res.stdout
    if res.returncode or out.count("-----BEGIN CERTIFICATE-----") != 1 or "PRIVATE KEY" in out:
        raise Refused(f"{name}: what came back is not a certificate openssl reads")
    end = subprocess.run(["openssl", "x509", "-noout", "-enddate"], input=out, capture_output=True,
                         text=True).stdout.strip().removeprefix("notAfter=")
    return out, end


def destinations(env, home: Path) -> dict[str, Path]:
    """The two destinations, or Refused: distinct, neither a link nor a directory."""
    out = {}
    for name in NAMES:
        raw = env.get(ENV[name], "")
        out[name] = Path(os.path.expanduser(raw)) if raw else home / DEFAULTS[name]
    for name, dest in out.items():
        if dest.is_symlink():
            raise Refused(f"{name}: its destination is a symbolic link")
        if dest.is_dir():
            raise Refused(f"{name}: its destination is a directory")
    if os.path.abspath(out["identity"]) == os.path.abspath(out["reader"]) or (
            out["identity"].exists() and out["reader"].exists() and out["identity"].samefile(out["reader"])):
        raise Refused("the two destinations are the same file: one public part would overwrite the other")
    return out


def write(dest: Path, text: str) -> None:
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, draft = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.")
    try:
        with os.fdopen(fd, "w", encoding="ascii") as f:
            f.write(text)
        os.chmod(draft, 0o600)
        os.replace(draft, dest)
    except BaseException:
        Path(draft).unlink(missing_ok=True)
        raise


def main(raw: bytes, env=None, home: Path | None = None) -> int:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    try:
        found = sections(raw)
        certs = {name: canonical(name, pem) for name, pem in found.items()}
        dests = destinations(env, home)
    except Refused as e:
        print(f"✗ {e}: nothing is written.", file=sys.stderr)
        return 1
    for name in NAMES:
        write(dests[name], certs[name][0])
    for name in NAMES:
        print(f"  ✓ {name}: its public part in {dests[name]} (until {certs[name][1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.stdin.buffer.read()))
