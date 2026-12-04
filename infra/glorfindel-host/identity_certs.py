"""IR1ci (#1495; docs/operations.md, « L'exécuteur d'identité sur Imladris », gesture 2): the public parts of
the two keys drawn on Imladris, read from what `identity_host.sh certs` answered, then written on the
workstation — the workstation side of `make imladris-identity-certs`.

    python infra/glorfindel-host/identity_certs.py draw <keep|rotate> -- <ssh argv…>
    <the answer of Imladris> | python infra/glorfindel-host/identity_certs.py

`draw` (IR1ck, what the Makefile runs): the destinations checked and made ready first — before anything
reaches Imladris, so a ROTATE=1 refused here changes no key there —; then the SSH run, the script on its
standard input (`bash -s -- certs <mode>`), its answer read from its standard output as bytes, exactly: never
through a shell variable, which would drop or add a line. A failing SSH writes nothing.

The answer never touches the disk before it is judged: read whole, in memory, it must be exactly two
sections, `identity` then `reader`, each one PEM certificate and nothing else — no line before, between or
after, no other block. Each certificate is read by openssl and written again as openssl prints it
(`openssl x509`): what is written is a certificate, and only that. Both are judged before either is written.

Their two destinations (IR1ck): absolute; their directory reached through no link and no `..` (its real path
is the path named); each a regular file or nothing; the two never one file (their real paths compared, and
samefile). Each directory made 0700 and probed writable before the SSH. Then both drafts written, mode 0600,
before either replaces its destination; the second replace failing, the first destination is put back as it
was (its old content, or no file) — never one new public part beside an old one, said written.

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
SCRIPT = Path(__file__).resolve().parent / "identity_host.sh"


class Refused(Exception):
    pass


class Incomplete(Refused):
    """A destination could not be put back as it was: said, with what to do."""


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
    """The two destinations, or Refused: absolute, their directory reached through no link, each a regular
    file or nothing, never one file."""
    out = {}
    for name in NAMES:
        raw = env.get(ENV[name], "")
        out[name] = Path(os.path.expanduser(raw)) if raw else home / DEFAULTS[name]
    for name, dest in out.items():
        if not dest.is_absolute():
            raise Refused(f"{name}: its destination is not an absolute path")
        if os.path.realpath(dest.parent) != str(dest.parent):
            raise Refused(f"{name}: its destination's directory is reached through a symbolic link or “..” — "
                          "name it by its real path")
        if dest.is_symlink():
            raise Refused(f"{name}: its destination is a symbolic link")
        if dest.is_dir():
            raise Refused(f"{name}: its destination is a directory")
        if dest.exists() and not dest.is_file():
            raise Refused(f"{name}: its destination is not a regular file")
    ident, reader = out["identity"], out["reader"]
    if os.path.realpath(ident) == os.path.realpath(reader) or (
            ident.exists() and reader.exists() and ident.samefile(reader)):
        raise Refused("the two destinations are the same file: one public part would overwrite the other")
    return out


def prepare(dests: dict[str, Path]) -> None:
    """Each destination's directory made (0700) and probed writable — before anything reaches Imladris."""
    for name, dest in dests.items():
        try:
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, probe = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.")
            os.close(fd)
            os.unlink(probe)
        except OSError:
            raise Refused(f"{name}: its destination's directory cannot be written") from None


def _draft(dest: Path, data: bytes) -> str:
    fd, draft = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(draft, 0o600)
    except BaseException:
        Path(draft).unlink(missing_ok=True)
        raise
    return draft


def publish(dests: dict[str, Path], texts: dict[str, str]) -> None:
    """Both drafts written, then both replaces; the second failing, the first destination put back as it
    was (its old content, or no file). Refused when nothing changed; Incomplete when it could not be put back."""
    first, second = (dests[n] for n in NAMES)
    drafts: list[str] = []
    try:
        old = _draft(first, first.read_bytes()) if first.exists() else None
        if old:
            drafts.append(old)
        for name in NAMES:
            drafts.append(_draft(dests[name], texts[name].encode("ascii")))
        new_first, new_second = drafts[-2:]
        os.replace(new_first, first)
        try:
            os.replace(new_second, second)
        except OSError:
            try:
                os.replace(old, first) if old else first.unlink()
            except OSError:
                raise Incomplete(f"the reader's public part could not be written, and identity's could not be "
                                 f"put back: {first} holds the new one — write both again "
                                 "(make imladris-identity-certs)") from None
            raise Refused("the reader's public part could not be written: identity's put back as it was") from None
    except OSError:
        raise Refused("a public part could not be written") from None
    finally:
        for d in drafts:
            Path(d).unlink(missing_ok=True)


def main(raw: bytes, env=None, home: Path | None = None) -> int:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    try:
        found = sections(raw)
        certs = {name: canonical(name, pem) for name, pem in found.items()}
        dests = destinations(env, home)
        prepare(dests)
        publish(dests, {name: certs[name][0] for name in NAMES})
    except Incomplete as e:
        print(f"✗ {e}.", file=sys.stderr)
        return 1
    except Refused as e:
        print(f"✗ {e}: nothing is written.", file=sys.stderr)
        return 1
    for name in NAMES:
        print(f"  ✓ {name}: its public part in {dests[name]} (until {certs[name][1]})")
    return 0


def draw(mode: str, ssh: list[str], env=None, home: Path | None = None) -> int:
    """The destinations checked and made ready, then the SSH to Imladris; its answer, as bytes, to main."""
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    if mode not in ("keep", "rotate") or not ssh:
        print("✗ identity_certs.py draw <keep|rotate> -- <ssh argv…>: nothing is sent.", file=sys.stderr)
        return 2
    try:
        prepare(destinations(env, home))
    except Refused as e:
        print(f"✗ {e}: nothing is sent to Imladris, nothing is written.", file=sys.stderr)
        return 1
    with open(SCRIPT, "rb") as script:
        res = subprocess.run([*ssh, f"bash -s -- certs {mode}"], stdin=script, stdout=subprocess.PIPE)
    if res.returncode:
        print("✗ The keys could not be drawn on Imladris (above): no public part is written.", file=sys.stderr)
        return 1
    return main(res.stdout, env, home)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["draw"]:
        sep = args.index("--") if "--" in args else len(args)
        sys.exit(draw(args[1] if sep == 2 else "", args[sep + 1:]))
    sys.exit(main(sys.stdin.buffer.read()))
