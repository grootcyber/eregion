#!/usr/bin/env python3
"""restore_pair — the workstation's restore pair (TOT1e, #1820): `make bench-restore-key` draws it, `make bench-restore-check` reads it.

`make bench-restore` restores under this pair alone, never the console's (Jonathan, 07/12: « une paire à
lui »): the console's restore roles come off when the restore leaves from a button (TOT1), and the
workstation's restore stays. Its principal is declared in infra/glorfindel-host/workstation_restore.tf —
the three restore roles and Reader, at the narrowest scope — and applied by Jonathan.

The pair is a certificate, never a client secret (it would live in Terraform's state):

  draw    a key and its self-signed certificate, drawn here, on the operator's workstation: one PEM
          holding both (restore.pem, 0600, its directory created 0700, or an existing one already 0700 —
          never chmod-ed here; the file azure-identity reads through
          AZURE_CLIENT_CERTIFICATE_PATH), and the public part alone (cert.pem) to paste into
          workstation_restore.auto.tfvars. Never on Imladris, never in an image, never in the
          repository; an existing restore.pem is never overwritten.
  check   the two variables, the file (regular, one name — no hard link —, the operator's, nobody else's
          to read, outside the repository), its key matching its certificate, its validity; then one sign-in to the tenant
          under the pair (a token asked, never printed). It prints a thumbprint and a date, never the
          client id, the key or the token.

Both refuse in a code session (EREGION_AGENT_SESSION, a lot's worktree): a session never handles the pair.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import stat
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE.parent), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bench_shared as bs  # noqa: E402

CLIENT_ID = "EREGION_WORKSTATION_RESTORE_CLIENT_ID"
CERT_PATH = "EREGION_WORKSTATION_RESTORE_CERTIFICATE_PATH"
NAMES = (CLIENT_ID, CERT_PATH)
TENANT = "AZURE_TENANT_ID"
# What the pair takes the place of in the restore's environment: a client secret set wins over the
# certificate in azure-identity's EnvironmentCredential, and a certificate password belongs to no PEM of ours.
DROPPED = ("AZURE_CLIENT_SECRET", "AZURE_CLIENT_CERTIFICATE_PASSWORD")
CN = "eregion-workstation-restore"
KEY_FILE, CERT_FILE = "restore.pem", "cert.pem"
DAYS = 365
MAX_BYTES = 64 * 1024
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
SCOPE = "https://management.azure.com/.default"
NEVER = "never handles the workstation's restore pair. The operator draws it on the workstation"
GESTURE = (f"draw it on this workstation with make bench-restore-key, have its principal applied "
           f"(infra/glorfindel-host/workstation_restore.tf), then write {CLIENT_ID} and {CERT_PATH} in this "
           f"workstation's .envrc, never in host.env; make bench-restore-check reads it (docs/operations.md, "
           f"TOT1e)")


def default_dir() -> Path:
    return Path.home() / "eregion-secrets" / "workstation-restore"


def pair_problem(env: dict, repo: Path = bs.REPO) -> str:
    """What keeps the workstation's pair from being used, or '' — the variables named, never their
    values. Read before any call to the cloud; the console's pair is never looked at."""
    missing = [n for n in (*NAMES, TENANT) if not (env.get(n) or "").strip()]
    if missing:
        return f"{', '.join(missing)} empty"
    if not GUID.fullmatch(env[CLIENT_ID].strip()):
        return f"{CLIENT_ID} is not a client id (a GUID)"
    path = Path(env[CERT_PATH].strip())
    if not path.is_absolute():
        return f"{CERT_PATH} is not an absolute path"
    try:
        info = path.lstat()
    except OSError:
        return f"no file at {CERT_PATH}"
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return f"{CERT_PATH} is not a regular file (a link, or else)"
    if info.st_nlink != 1:
        return f"{CERT_PATH} has another name (a hard link): the key has one name, outside the repository"
    if info.st_uid != os.getuid():
        return f"{CERT_PATH} is not the operator's file"
    if info.st_mode & 0o077:
        return f"{CERT_PATH} is readable by others than the operator (chmod 600)"
    if info.st_size > MAX_BYTES:
        return f"{CERT_PATH} is too big for a key and its certificate"
    try:
        path.resolve().relative_to(Path(repo).resolve())
        return f"{CERT_PATH} is inside the repository: the key never lives there"
    except ValueError:
        pass
    try:
        text = path.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError):
        return f"{CERT_PATH} cannot be read"
    if "PRIVATE KEY-----" not in text or "-----BEGIN CERTIFICATE-----" not in text:
        return f"{CERT_PATH} does not hold a private key and its certificate (the PEM make bench-restore-key writes)"
    return ""


def refusal(problem: str) -> str:
    """The refusal of a command that needs the pair: what is wrong, and the gesture that sets it."""
    return f"No workstation restore pair ({problem}): {GESTURE}"


def pair_env(env: dict) -> dict:
    """The environment of the restore: the workstation's pair as AZURE_CLIENT_ID and
    AZURE_CLIENT_CERTIFICATE_PATH, every client secret taken out (azure-identity would prefer it), writes
    allowed for this one command (GLORFINDEL_READ_ONLY=0) — nothing else changed. Read after
    pair_problem said nothing: never the console's pair, never a fallback."""
    out = dict(env)
    for name in DROPPED:
        out.pop(name, None)
    out["AZURE_CLIENT_ID"] = env[CLIENT_ID].strip()
    out["AZURE_CLIENT_CERTIFICATE_PATH"] = env[CERT_PATH].strip()
    out["GLORFINDEL_READ_ONLY"] = "0"
    return out


def _load(path: Path):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    data = path.read_bytes()
    key = serialization.load_pem_private_key(data, password=None)
    cert = x509.load_pem_x509_certificate(data)
    return key, cert


def _public(obj) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return obj.public_key().public_bytes(serialization.Encoding.DER,
                                         serialization.PublicFormat.SubjectPublicKeyInfo)


def thumbprint(cert) -> str:
    """The certificate's SHA-1 thumbprint, as Entra shows it under the application's certificates."""
    from cryptography.hazmat.primitives import serialization
    return hashlib.sha1(cert.public_bytes(serialization.Encoding.DER), usedforsecurity=False).hexdigest().upper()


def draw(where: Path, *, now: datetime | None = None, say=print) -> int:
    """The key and its certificate, drawn here: restore.pem (both, 0600) and cert.pem (the public part)
    in `where` (0700). An existing restore.pem is never overwritten."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    where = Path(where)
    try:
        where.resolve().relative_to(bs.REPO.resolve())
        say("✗ The key never lives in the repository: choose a directory outside it. Nothing drawn.")
        return 1
    except ValueError:
        pass
    key_path, cert_path = where / KEY_FILE, where / CERT_FILE
    if key_path.exists() or key_path.is_symlink():
        say(f"✗ {key_path} already exists: nothing drawn, nothing overwritten. To draw a new pair, remove it "
            f"yourself, then paste the new cert.pem and have the plan applied again.")
        return 1
    if where.is_symlink() or (where.exists() and not where.is_dir()):
        say(f"✗ {where} is not a directory (a link, or else): nothing drawn.")
        return 1
    if where.exists():
        # A directory the operator chose: its rights are never changed here, only read.
        if stat.S_IMODE(where.stat().st_mode) != 0o700:
            say(f"✗ {where} already exists and is not 0700: nothing drawn, its rights left as they are. "
                f"Choose a new directory (drawn 0700), or chmod 700 it yourself.")
            return 1
    else:
        where.mkdir(mode=0o700, parents=True)
        os.chmod(where, 0o700)  # drawn here: the umask may have taken bits off mkdir's mode
    now = now or datetime.now(timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CN)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=DAYS))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    pem_key = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    pem_cert = cert.public_bytes(serialization.Encoding.PEM)
    fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem_key + pem_cert)
    if cert_path.is_symlink():
        cert_path.unlink()
    cert_path.write_bytes(pem_cert)
    say(f"✓ Drawn: {key_path} (the key and its certificate, 0600: it never leaves this workstation)")
    say(f"  Public part: {cert_path} — paste it whole as workstation_restore_certificate in "
        f"infra/glorfindel-host/workstation_restore.auto.tfvars")
    say(f"  Thumbprint {thumbprint(cert)}, valid until {cert.not_valid_after_utc:%Y-%m-%d}")
    say(f"  Then: make imladris-plan, read, make imladris-up; then in .envrc: {CLIENT_ID} (terraform output "
        f"workstation_restore_client_id) and {CERT_PATH}={key_path}; then make bench-restore-check")
    return 0


def _sign_in(env: dict) -> None:
    """One token asked under the pair — never printed, never kept. Through the Azure adapter's certificate
    credential (its authority pinned, the region refused: CERT2), never a client secret, never a chain."""
    from glorfindel.providers.azure.connector import explicit_credential
    cred = explicit_credential(pair_env(env))
    try:
        cred.get_token(SCOPE)
    finally:
        cred.close()


def check(env: dict, *, now: datetime | None = None, say=print, sign_in=_sign_in) -> int:
    """The pair read whole, then one sign-in under it: a thumbprint and a date said, never an id, a key
    or a token."""
    problem = pair_problem(env)
    if problem:
        say(f"✗ {refusal(problem)}.")
        return 1
    try:
        key, cert = _load(Path(env[CERT_PATH].strip()))
    except (ValueError, TypeError, OSError) as e:
        say(f"✗ {CERT_PATH} cannot be read as a key and its certificate ({type(e).__name__}).")
        return 1
    if _public(key) != _public(cert):
        say(f"✗ {CERT_PATH}: the key is not the certificate's. Draw a new pair (make bench-restore-key).")
        return 1
    now = now or datetime.now(timezone.utc)
    if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
        say(f"✗ {CERT_PATH}: the certificate is not valid now (until {cert.not_valid_after_utc:%Y-%m-%d}). "
            f"Draw a new pair (make bench-restore-key) and have the plan applied again.")
        return 1
    say(f"✓ {CLIENT_ID} and {CERT_PATH} set; the file is the operator's alone, outside the repository")
    say(f"✓ Certificate {thumbprint(cert)}, valid until {cert.not_valid_after_utc:%Y-%m-%d} — the thumbprint "
        f"Entra shows under eregion-workstation-restore's certificates")
    try:
        sign_in(env)
    except Exception as e:  # noqa: BLE001 — its message may carry ids: only its type
        say(f"✗ The pair does not sign in ({type(e).__name__}): is the plan applied, the certificate "
            f"the one pasted, the client id the output workstation_restore_client_id?")
        return 1
    say("✓ The pair signs in to the tenant (a token asked, not shown). Its rights are read by the restore "
        "itself (RST1), in make bench-restore's dry run")
    return 0


def main(argv: list[str] | None = None, env: dict | None = None, *, cwd=None, here=None, say=print,
         sign_in=_sign_in) -> int:
    env = dict(os.environ) if env is None else env
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draw", help="draw the key and its certificate on this workstation")
    d.add_argument("--dir", default="", help="where (default ~/eregion-secrets/workstation-restore)")
    sub.add_parser("check", help="read the pair, then sign in under it once")
    args = p.parse_args(argv)
    refused = bs.session_refusal(env, cwd, here, never=NEVER)
    if refused:
        say(f"✗ Refused: {refused}. Nothing read or drawn.")
        return 1
    if args.cmd == "draw":
        return draw(Path(args.dir).expanduser() if args.dir else default_dir(), say=say)
    return check(env, say=say, sign_in=sign_in)


if __name__ == "__main__":
    sys.exit(main())
