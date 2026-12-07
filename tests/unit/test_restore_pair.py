"""TOT1e (#1820): the workstation's restore pair — its own, never the console's (Jonathan, 07/12).

scripts/restore_pair.py reads it (pair_problem, before any call to the cloud), hands it to the restore
(pair_env: the certificate, every client secret out), draws it on the workstation (draw) and checks it
(check: one sign-in, faked here). infra/glorfindel-host/workstation_restore.tf declares its principal:
the three restore roles and Reader, at the narrowest scope (its plan is held by
infra/glorfindel-host/tests/workstation_restore.tftest.hcl; here, the same contract read in the files).
Its names never reach Imladris: nothing under infra/glorfindel-host/, no compose file, no image names
them, and host_env.py never copies them. No call to Azure, no real identifier: the ids are examples.
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import restore_pair as rp  # noqa: E402

HOST = REPO / "infra" / "glorfindel-host"
CLIENT = "00000000-0000-0000-0000-0000000000a1"
TENANT = "00000000-0000-0000-0000-000000000000"
CONSOLE = "00000000-0000-0000-0000-0000000000c1"
PEM = ("-----BEGIN PRIVATE KEY-----\nx\n-----END PRIVATE KEY-----\n"
       "-----BEGIN CERTIFICATE-----\ny\n-----END CERTIFICATE-----\n")


@pytest.fixture
def pem(tmp_path):
    path = tmp_path / "pair" / "restore.pem"
    path.parent.mkdir()
    path.write_text(PEM)
    path.chmod(0o600)
    return path


def _env(pem, **extra):
    return {rp.CLIENT_ID: CLIENT, rp.CERT_PATH: str(pem), rp.TENANT: TENANT, **extra}


# ── pair_problem: read before any call to the cloud ──────────────────────────

def test_a_complete_pair_says_nothing(pem):
    assert rp.pair_problem(_env(pem)) == ""


@pytest.mark.parametrize("name", [rp.CLIENT_ID, rp.CERT_PATH, rp.TENANT])
def test_each_name_is_required_and_named(pem, name):
    problem = rp.pair_problem(_env(pem, **{name: "  "}))
    assert problem == f"{name} empty"


def test_the_console_s_pair_never_stands_for_it(pem):
    """The console's pair set, the workstation's absent: refused — never a fallback."""
    env = {"EREGION_CONSOLE_AZURE_CLIENT_ID": CONSOLE, "EREGION_CONSOLE_AZURE_CLIENT_SECRET": "s",
           "AZURE_CLIENT_ID": CONSOLE, "AZURE_CLIENT_SECRET": "s", rp.TENANT: TENANT}
    problem = rp.pair_problem(env)
    assert rp.CLIENT_ID in problem and rp.CERT_PATH in problem


def test_the_client_id_is_a_guid(pem):
    assert "GUID" in rp.pair_problem(_env(pem, **{rp.CLIENT_ID: "not-an-id"}))


def test_a_relative_path_is_refused(pem):
    assert "absolute" in rp.pair_problem(_env(pem, **{rp.CERT_PATH: "restore.pem"}))


def test_no_file_is_refused(tmp_path):
    assert "no file" in rp.pair_problem(_env(tmp_path / "absent.pem"))


def test_a_link_is_refused(pem, tmp_path):
    link = tmp_path / "link.pem"
    link.symlink_to(pem)
    assert "regular file" in rp.pair_problem(_env(link))


def test_a_hard_link_is_refused(pem, tmp_path):
    """A second name of the key (in the repository, a shared directory) escapes resolve(): one name only."""
    other = tmp_path / "second-name.pem"
    os.link(pem, other)
    assert "hard link" in rp.pair_problem(_env(pem))
    assert "hard link" in rp.pair_problem(_env(other))
    other.unlink()
    assert rp.pair_problem(_env(pem)) == ""


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644])
def test_a_file_others_can_read_is_refused(pem, mode):
    pem.chmod(mode)
    assert "chmod 600" in rp.pair_problem(_env(pem))


def test_a_file_inside_the_repository_is_refused(pem, tmp_path):
    assert "inside the repository" in rp.pair_problem(_env(pem), repo=pem.parent)


def test_a_file_without_both_parts_is_refused(pem):
    pem.write_text("-----BEGIN CERTIFICATE-----\ny\n-----END CERTIFICATE-----\n")
    assert "private key and its certificate" in rp.pair_problem(_env(pem))


def test_a_file_too_big_is_refused(pem):
    pem.write_text(PEM + "x" * rp.MAX_BYTES)
    assert "too big" in rp.pair_problem(_env(pem))


def test_the_refusal_names_the_gesture_and_never_a_value(pem):
    text = rp.refusal(rp.pair_problem(_env(pem, **{rp.CERT_PATH: ""})))
    assert "make bench-restore-key" in text and ".envrc" in text and "never in host.env" in text
    assert "workstation_restore.tf" in text and "docs/operations.md, TOT1e" in text
    assert rp.CLIENT_ID in text and rp.CERT_PATH in text and CLIENT not in text


# ── pair_env: the restore's environment ──────────────────────────────────────

def test_the_restore_takes_the_workstation_s_pair_and_drops_every_secret(pem):
    env = _env(pem, AZURE_CLIENT_ID="the-watch-s-id", AZURE_CLIENT_SECRET="the-watch-s-secret",
               AZURE_CLIENT_CERTIFICATE_PASSWORD="pw", EREGION_CONSOLE_AZURE_CLIENT_ID=CONSOLE,
               EREGION_CONSOLE_AZURE_CLIENT_SECRET="console-secret", PATH="/usr/bin")
    out = rp.pair_env(env)
    assert out["AZURE_CLIENT_ID"] == CLIENT and out["AZURE_CLIENT_CERTIFICATE_PATH"] == str(pem)
    assert "AZURE_CLIENT_SECRET" not in out and "AZURE_CLIENT_CERTIFICATE_PASSWORD" not in out
    assert out["GLORFINDEL_READ_ONLY"] == "0" and out["PATH"] == "/usr/bin"
    assert "AZURE_CLIENT_SECRET" in env  # the operator's environment untouched


def test_an_empty_secret_is_dropped_not_emptied(pem):
    """azure-identity counts a variable set, even empty: the secret is taken out, never blanked."""
    out = rp.pair_env(_env(pem, AZURE_CLIENT_SECRET=""))
    assert "AZURE_CLIENT_SECRET" not in out


# ── draw: on the workstation, never overwritten ──────────────────────────────

def _drawn(tmp_path):
    lines: list[str] = []
    where = tmp_path / "secrets" / "workstation-restore"
    code = rp.draw(where, say=lines.append)
    return code, where, "\n".join(lines)


def test_draw_writes_the_key_alone_for_the_operator(tmp_path):
    code, where, out = _drawn(tmp_path)
    assert code == 0
    key, cert = where / rp.KEY_FILE, where / rp.CERT_FILE
    assert oct(key.stat().st_mode & 0o777) == "0o600" and oct(where.stat().st_mode & 0o777) == "0o700"
    text = key.read_text()
    assert "PRIVATE KEY-----" in text and "-----BEGIN CERTIFICATE-----" in text
    assert "PRIVATE KEY" not in cert.read_text() and "-----BEGIN CERTIFICATE-----" in cert.read_text()
    assert "BEGIN" not in out and "workstation_restore.auto.tfvars" in out and "make bench-restore-check" in out
    assert rp.pair_problem(_env(key)) == ""


def test_draw_never_overwrites_a_key(tmp_path):
    code, where, _ = _drawn(tmp_path)
    before = (where / rp.KEY_FILE).read_bytes()
    lines: list[str] = []
    assert rp.draw(where, say=lines.append) == 1
    assert (where / rp.KEY_FILE).read_bytes() == before and "already exists" in lines[0]


@pytest.mark.parametrize("mode", [0o755, 0o750, 0o711, 0o500])
def test_draw_never_changes_the_rights_of_a_directory_it_did_not_create(tmp_path, mode):
    """--dir ~ (or any directory chosen): its rights are read, never changed — not 0700, refused, nothing drawn."""
    where = tmp_path / "chosen"
    where.mkdir()
    where.chmod(mode)
    lines: list[str] = []
    try:
        assert rp.draw(where, say=lines.append) == 1
        assert oct(where.stat().st_mode & 0o777) == oct(mode)
        assert list(where.iterdir()) == [] and "not 0700" in lines[0] and "chmod 700" in lines[0]
    finally:
        where.chmod(0o700)


def test_draw_uses_an_existing_directory_already_0700(tmp_path):
    where = tmp_path / "chosen"
    where.mkdir()
    where.chmod(0o700)
    lines: list[str] = []
    assert rp.draw(where, say=lines.append) == 0
    assert (where / rp.KEY_FILE).exists() and oct(where.stat().st_mode & 0o777) == "0o700"


def test_draw_creates_its_directory_0700_whatever_the_umask(tmp_path):
    """The directory drawn here: 0700 even when the umask takes the owner's write off mkdir's mode."""
    where = tmp_path / "drawn"
    old = os.umask(0o277)
    try:
        code = rp.draw(where, say=lambda _: None)
    finally:
        os.umask(old)
    assert code == 0 and oct(where.stat().st_mode & 0o777) == "0o700"


def test_draw_refuses_a_link_or_a_file_for_a_directory(tmp_path):
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    link = tmp_path / "link"
    link.symlink_to(real)
    afile = tmp_path / "afile"
    afile.write_text("")
    for where in (link, afile):
        lines: list[str] = []
        assert rp.draw(where, say=lines.append) == 1 and "not a directory" in lines[0]
    assert list(real.iterdir()) == []


def test_draw_never_writes_in_the_repository(tmp_path):
    lines: list[str] = []
    target = REPO / ".tot1e-never"
    assert rp.draw(target, say=lines.append) == 1
    assert not target.exists() and "repository" in lines[0]


# ── check: the pair read whole, one sign-in faked ────────────────────────────

def _check(env, sign_in=lambda env: None, now=None):
    lines: list[str] = []
    code = rp.check(env, say=lines.append, sign_in=sign_in, now=now)
    return code, "\n".join(lines)


def test_check_says_a_thumbprint_and_never_an_id_or_a_key(tmp_path):
    _, where, _ = _drawn(tmp_path)
    key = where / rp.KEY_FILE
    seen = []
    code, out = _check(_env(key), sign_in=seen.append)
    assert code == 0 and len(seen) == 1 and "signs in" in out
    assert re.search(r"Certificate [0-9A-F]{40}", out)
    assert CLIENT not in out and "BEGIN" not in out and str(key) not in out


def test_check_refuses_a_key_that_is_not_the_certificate_s(tmp_path):
    _, a, _ = _drawn(tmp_path / "a")
    _, b, _ = _drawn(tmp_path / "b")
    key_a = (a / rp.KEY_FILE).read_text()
    mixed = key_a.split("-----BEGIN CERTIFICATE-----")[0] + (b / rp.CERT_FILE).read_text()
    (a / rp.KEY_FILE).write_text(mixed)
    called = []
    code, out = _check(_env(a / rp.KEY_FILE), sign_in=called.append)
    assert code == 1 and "not the certificate's" in out and called == []


def test_check_refuses_an_expired_certificate(tmp_path):
    _, where, _ = _drawn(tmp_path)
    later = datetime.now(timezone.utc) + timedelta(days=rp.DAYS + 1)
    called = []
    code, out = _check(_env(where / rp.KEY_FILE), sign_in=called.append, now=later)
    assert code == 1 and "not valid now" in out and called == []


def test_a_failed_sign_in_says_its_type_alone(tmp_path):
    _, where, _ = _drawn(tmp_path)

    def refused(env):
        raise PermissionError(f"AADSTS700027 client {CLIENT} tenant {TENANT}")

    code, out = _check(_env(where / rp.KEY_FILE), sign_in=refused)
    assert code == 1 and "PermissionError" in out and CLIENT not in out and TENANT not in out


def test_check_without_the_pair_never_signs_in(pem):
    called = []
    code, out = _check({rp.TENANT: TENANT}, sign_in=called.append)
    assert code == 1 and called == [] and "make bench-restore-key" in out


def test_the_sign_in_goes_through_the_adapter_s_certificate_credential(pem, monkeypatch):
    """The sign-in takes the Azure adapter's certificate credential (its authority pinned, CERT2) on the
    pair alone — never a client secret left in the environment; one token, then closed."""
    seen = {}

    class Fake:
        def get_token(self, scope):
            seen["scope"] = scope

        def close(self):
            seen["closed"] = True

    def credential(environ):
        seen["env"] = dict(environ)
        return Fake()

    monkeypatch.setattr("glorfindel.providers.azure.connector.explicit_credential", credential)
    rp._sign_in(_env(pem, AZURE_CLIENT_SECRET="the-watch-s-secret"))
    assert seen["env"]["AZURE_CLIENT_ID"] == CLIENT and seen["env"]["AZURE_CLIENT_CERTIFICATE_PATH"] == str(pem)
    assert "AZURE_CLIENT_SECRET" not in seen["env"] and seen["scope"] == rp.SCOPE and seen["closed"]


@pytest.mark.parametrize("cmd", ["draw", "check"])
def test_a_code_session_never_handles_the_pair(tmp_path, cmd):
    lines: list[str] = []
    called = []
    code = rp.main([cmd, "--dir", str(tmp_path / "w")] if cmd == "draw" else [cmd],
                   {"EREGION_AGENT_SESSION": "1"}, cwd=tmp_path, here=tmp_path, say=lines.append,
                   sign_in=called.append)
    assert code == 1 and "Refused" in lines[0] and called == [] and not (tmp_path / "w").exists()


# ── the pair never reaches Imladris ──────────────────────────────────────────

_IMLADRIS = [*sorted(p for p in HOST.rglob("*") if p.is_file() and ".terraform" not in p.parts),
             REPO / "docker-compose.yml", REPO / "annatar" / "Dockerfile", REPO / "glorfindel" / "Dockerfile"]


def test_nothing_bound_for_imladris_names_the_pair():
    """The workstation's pair is the operator's: no file under infra/glorfindel-host/ (host_env.py, the
    cloud-init, the Terraform, its examples), no compose file, no image names its variables."""
    named = []
    for path in _IMLADRIS:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        named += [f"{path.relative_to(REPO)}: {n}" for n in rp.NAMES if n in text]
    assert (HOST / "host_env.py") in _IMLADRIS and (HOST / "workstation_restore.tf") in _IMLADRIS
    assert named == []


def _host_env():
    spec = importlib.util.spec_from_file_location("host_env_tot1e", HOST / "host_env.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_host_env_never_copies_the_pair(pem):
    """The operator's environment holding the pair: host.env carries neither name, nor the path."""
    operator = {"AZURE_SUBSCRIPTION_ID": "sub", "ANTHROPIC_API_KEY": "fake-key", **_env(pem),
                "GLORFINDEL_RESTORE_PRINCIPALS": CLIENT}
    env = _host_env().host_env(operator)
    assert not [k for k in env if k in rp.NAMES] and str(pem) not in env.values()
    assert env.get("GLORFINDEL_RESTORE_PRINCIPALS") == CLIENT   # the object id alone, REC1's


# ── the principal, read in the Terraform ─────────────────────────────────────

def _tf(name):
    return (HOST / name).read_text(encoding="utf-8")


def test_the_principal_holds_the_restore_roles_and_reader_alone():
    """Restore and Reader on the bench group (and the vault's if distinct); Restore Neutralize and Restore
    Staging through restore_principals_all — never a fourth role, never a Response or an owner."""
    tf = _tf("workstation_restore.tf")
    roles = sorted(re.findall(r'role_definition_name\s*=\s*"([^"]+)"', tf))
    assert roles == ["Eregion Glorfindel Restore", "Reader"]
    assert len(re.findall(r'^resource "azurerm_role_assignment"', tf, re.M)) == 2
    assert len(re.findall(r"for_each\s*=\s*local\.workstation_restore_groups\n", tf)) == 2
    executor = _tf("restore_executor.tf")
    assert "restore_principals_all = merge(var.restore_principals, local.workstation_restore_principal," in executor


def test_the_principal_carries_a_certificate_never_a_secret():
    tf = _tf("workstation_restore.tf")
    assert "azuread_application_password" not in tf and "client_secret" not in tf
    assert 'resource "azuread_application_certificate" "workstation_restore"' in tf
    assert "precondition" in tf and "var.workstation_restore_certificate" in tf
    variables = _tf("variables.tf")
    block = variables.split('variable "workstation_restore_enabled"', 1)[1].split("\n}\n", 1)[0]
    assert "default     = false" in block
    cert = variables.split('variable "workstation_restore_certificate"', 1)[1].split("\n}\n", 1)[0]
    assert '!strcontains(upper(var.workstation_restore_certificate), "PRIVATE KEY")' in cert


def test_the_pair_s_tfvars_is_never_committed():
    ignored = (REPO / ".gitignore").read_text(encoding="utf-8")
    assert "*.tfvars" in ignored.splitlines() and "!*.tfvars.example" in ignored.splitlines()
    assert (HOST / "workstation_restore.auto.tfvars.example").exists()


def test_no_new_provider():
    """The principal lives where azuread is already locked: no provider added, no lock changed (CI4)."""
    providers = re.findall(r'provider "([^"]+)"', (HOST / ".terraform.lock.hcl").read_text(encoding="utf-8"))
    assert sorted(p.rsplit("/", 1)[-1] for p in providers) == ["azuread", "azurerm"]
    assert "required_providers" not in _tf("workstation_restore.tf")


def test_the_make_targets_draw_and_check_from_the_workstation():
    make = (REPO / "Makefile").read_text(encoding="utf-8")
    assert "bench-restore-key:\n\t@$(PYTHON) scripts/restore_pair.py draw\n" in make
    assert "bench-restore-check:\n\t@$(PYTHON) scripts/restore_pair.py check\n" in make
    assert os.access(REPO / "scripts" / "restore_pair.py", os.R_OK)
