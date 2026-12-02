"""IR1ci (#1495; docs/design/reponse-identite.md, §9.3 and §9.6) — the place of the identity executor and of
the watch's directory reader on Imladris: the compose file, the host's environment, the two `make` targets.

The oracle is written here, never read from docker-compose.yml nor the Makefile:
- the identity executor (`identity`, container `eregion-identity`) runs under its own profile, hardened as
  the restore executor, on a network of its own (`notoken`, a fixed bridge and subnet a host rule cuts from
  the VM's token point: the second lock), never the default one, never the host's;
- it holds no other identifier (the third lock): no variable AZURE_* nor ARM_*, none of x-env, its
  certificate mounted by it alone, no az session, no key of another service; its environment is a closed list;
- the reader's certificate is mounted by the watch alone, read-only; the watch gets the reader's variables;
- `make imladris-identity-certs` draws the two keys on Imladris through the pinned SSH and brings back their
  public parts only; `make imladris-identity-start` starts identity under its profile, refused without its
  key or an image that holds the executor;
- `host_env.py --check` holds identity's switch and its variables together.

The make targets really run, against a fake `ssh` that runs its command in a throwaway home standing for
Imladris's (standard input passed through), a fake `docker` that records its calls, and the real openssl.
No VM, no network, no Azure, no Graph, no model.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
SERVICES = COMPOSE["services"]
HOST = ROOT / "infra" / "glorfindel-host"
_spec = importlib.util.spec_from_file_location("host_env_ir1ci", HOST / "host_env.py")
host_env = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(host_env)

IP = "192.0.2.10"           # TEST-NET-1: no machine answers there
SUBNET = "172.30.251.0/24"  # the network without the token point (Orodruin's sandbox: 172.30.250.0/24)
IDENTITY_KEYS = "${HOME}/.eregion/identity"
READER_KEYS = "${HOME}/.eregion/dir-reader"
# identity's environment, closed: what it reads, nothing else.
IDENTITY_ENV = {
    "EREGION_IDENTITY_QUEUE", "EREGION_IDENTITY_TENANT_ID", "EREGION_TENANT_ID", "EREGION_IDENTITY_SUBSCRIPTION_ID",
    "EREGION_IDENTITY_RG", "EREGION_IDENTITY_EXECUTOR_CLIENT_ID", "EREGION_IDENTITY_EXECUTOR_CERTIFICATE",
    "EREGION_OPERATOR_OBJECT_ID", "EREGION_PROTECTED_IDENTITIES", "EREGION_DIR_TENANT_NEVER_TARGET",
    "EREGION_WATCH_KEY", "EREGION_QUEUE_KEYS",
}

needs_tools = pytest.mark.skipif(not all(shutil.which(t) for t in ("make", "openssl")),
                                 reason="make and openssl needed")


def _env(name: str) -> dict[str, str]:
    return {k: str(v) for k, v in (SERVICES[name].get("environment") or {}).items()}


def _default(spec: str) -> str:
    """The default of `${VAR:-default}`."""
    m = re.fullmatch(r"\$\{\w+:-([^}]*)\}", spec)
    assert m, spec
    return m.group(1)


# ── The compose file: its profile, its hardening, its network (the second lock) ────────────────────


def test_identity_runs_under_its_own_profile_hardened_as_restore():
    """M9092: never started with Glorfindel's services — only under its profile; hardened as the restore
    executor (V-34): read-only root, no capability, no privilege gained, /tmp alone in memory."""
    s = SERVICES["identity"]
    assert s["profiles"] == ["identity"]
    assert s["image"] == "eregion-glorfindel"
    assert s["container_name"] == "${EREGION_INSTANCE:-eregion}-identity"
    assert s["command"] == "python -m glorfindel.identity_executor /app/runs"
    assert s["restart"] == "unless-stopped"
    for key in ("read_only", "tmpfs", "cap_drop", "security_opt"):
        assert s[key] == SERVICES["restore"][key], key
    assert s["read_only"] is True and s["cap_drop"] == ["ALL"]
    assert s["security_opt"] == ["no-new-privileges:true"]
    assert "watch" in s["depends_on"]          # Glorfindel always there
    assert not [n for n, other in SERVICES.items() if n != "identity" and other.get("profiles") == ["identity"]]


def test_identity_joins_the_network_without_the_token_point_alone():
    """M9093, M9094: identity is on `notoken` and nothing else — not the default network, never the host's;
    `notoken` is a bridge of its own, its interface and subnet fixed for the host's rule, and its way out
    stays open (Graph, ARM, Log Analytics): never `internal`."""
    s = SERVICES["identity"]
    assert s["networks"] == ["notoken"]
    assert "network_mode" not in s
    net = COMPOSE["networks"]["notoken"]
    assert net["name"] == "eregion-notoken" and net["driver"] == "bridge"
    assert net["driver_opts"] == {"com.docker.network.bridge.name": "eregion-notoken"}
    assert len("eregion-notoken") <= 15        # a Linux interface's name
    assert net["ipam"]["config"] == [{"subnet": SUBNET}]
    assert not net.get("internal")
    # No other service of the compose is on it yet (FS1d places the console, the bot and restore there).
    assert {n for n, other in SERVICES.items() if "notoken" in (other.get("networks") or [])} == {"identity"}
    # And no service joins the host's network.
    assert not [n for n, other in SERVICES.items() if other.get("network_mode")]


def test_the_networks_subnet_is_not_orodruins_sandbox():
    """The same mechanism as Orodruin's sandbox, written once — another subnet, so neither rule hides the other."""
    tf = (ROOT / "infra" / "orodruin" / "main.tf").read_text(encoding="utf-8")
    sandbox = re.search(r"docker network create --subnet (\S+) eregion-stratus-sandbox", tf).group(1)
    assert sandbox != SUBNET


def test_the_compose_states_the_hosts_rule_for_that_subnet():
    """The rule the host lays (docs/operations.md, « L'exécuteur d'identité sur Imladris ») names that subnet
    and the token point, in the compose and in the operations guide."""
    rule = f"iptables -I DOCKER-USER -s {SUBNET} -d 169.254.169.254/32 -j DROP"
    assert rule in (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert rule in (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")


# ── The third lock: no other identifier ───────────────────────────────────────────────────────────


def test_identity_holds_no_azure_nor_arm_variable_and_a_closed_environment():
    """M9095, M9096: no AZURE_* nor ARM_* — DefaultAzureCredential would find nothing, and no subscription of
    the real tenant reaches it; none of x-env; its environment is the closed list, each filled from its own
    name."""
    env = _env("identity")
    assert set(env) == IDENTITY_ENV
    assert not [k for k in env if k.startswith(("AZURE_", "ARM_"))]
    assert not [v for v in env.values() if re.search(r"\$\{(AZURE|ARM)_", v)]
    for name, spec in env.items():
        assert spec.startswith(f"${{{name}:-"), name


def test_identity_mounts_its_own_and_nothing_of_another_service():
    """M9097: its key directory, its receipts, the console's identity requests read-only — and nothing else:
    no az session, no ~/.glorfindel, no key of another service, no runs/ of another writer read-write."""
    vols = SERVICES["identity"]["volumes"]
    assert vols == ["${EREGION_RUNS:-./runs}/console/identity:/app/runs/console/identity:ro",
                    "${EREGION_RUNS:-./runs}/identity:/app/runs/identity",
                    f"{IDENTITY_KEYS}:/root/.eregion/identity"]
    assert not [v for v in vols if ".azure" in v or "/.glorfindel" in v or "docker.sock" in v]


def test_each_certificate_is_mounted_by_its_own_container_alone():
    """M9098, M9099: the identity's key directory by identity alone; the reader's by the watch alone,
    read-only — neither the console, nor the bot, nor restore, nor the injectors."""
    def mounting(src):
        return {n: v for n, s in SERVICES.items() for v in s.get("volumes") or [] if v.split(":", 1)[0] == src}
    assert mounting(IDENTITY_KEYS) == {"identity": f"{IDENTITY_KEYS}:/root/.eregion/identity"}
    assert mounting(READER_KEYS) == {"watch": f"{READER_KEYS}:/root/.eregion/dir-reader:ro"}
    # No service mounts ~/.eregion whole.
    assert not [v for s in SERVICES.values() for v in s.get("volumes") or []
                if v.split(":", 1)[0].rstrip("/") == "${HOME}/.eregion"]


def test_each_certificates_default_path_is_under_its_mount():
    """The path the executor and the reader read (their variable's default) is inside what is mounted."""
    assert _default(_env("identity")["EREGION_IDENTITY_EXECUTOR_CERTIFICATE"]).startswith("/root/.eregion/identity/")
    assert _default(_env("watch")["EREGION_DIR_READER_CERTIFICATE"]).startswith("/root/.eregion/dir-reader/")


def test_the_watch_gets_the_readers_variables_and_the_test_tenants_list():
    """M9100: the reader's application, its certificate's path, its two tenants compared; the test tenant's
    never_target list (IR1ca) — the watch's, never the console's nor the bot's."""
    watch = _env("watch")
    for name in ("EREGION_DIR_READER_CLIENT_ID", "EREGION_DIR_READER_CERTIFICATE", "EREGION_IDENTITY_TENANT_ID",
                 "EREGION_TENANT_ID", "EREGION_DIR_TENANT_NEVER_TARGET"):
        assert watch[name].startswith(f"${{{name}:-"), name
    for other in ("war-room", "bot", "restore", "annatar", "gothmog"):
        env = _env(other)
        assert not [k for k in env if k.startswith(("EREGION_DIR_", "EREGION_IDENTITY_"))], other
    assert "EREGION_DIR_READER_CLIENT_ID" not in _env("identity")


def test_a_workstation_makes_the_readers_directory_before_docker_would():
    """Left to docker, ~/.eregion/dir-reader would be root's: made by the operator first, 0700."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("glorfindel-start", "glorfindel-restart", "glorfindel-dev"):
        body = makefile.split(f"\n{target}:", 1)[1].split("\n\n", 1)[0]
        assert re.search(r"mkdir -p -m 700 .*\$\(HOME\)/\.eregion/dir-reader", body), target
    team = makefile.split("\nteam-start:", 1)[1].split("\n\n", 1)[0]
    assert '"$(TEAM_DIR)/.eregion/dir-reader"' in team


# ── host_env.py --check: the switch and its variables together ───────────────────────────────────

T_TEST, T_REAL = "00000000-0000-0000-0000-00000000aa01", "00000000-0000-0000-0000-00000000bb01"
SUB, APP, READER = ("00000000-0000-0000-0000-00000000cc01", "00000000-0000-0000-0000-00000000dd01",
                    "00000000-0000-0000-0000-00000000ee01")
READY = {"EREGION_IDENTITY_QUEUE": "1", "EREGION_IDENTITY_TENANT_ID": T_TEST, "EREGION_TENANT_ID": T_REAL,
         "EREGION_IDENTITY_SUBSCRIPTION_ID": SUB, "EREGION_IDENTITY_RG": "rg-audit-example",
         "EREGION_IDENTITY_EXECUTOR_CLIENT_ID": APP, "EREGION_DIR_READER_CLIENT_ID": READER}


def _check(tmp_path, env: dict) -> tuple[int | str, str]:
    path = tmp_path / "host.env"
    lines = "".join(f"{k}={v}\n" for k, v in env.items())
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nANTHROPIC_API_KEY=fake-key\n" + lines, encoding="utf-8")
    try:
        return host_env.check(str(path)), ""
    except SystemExit as e:
        return "refused", str(e)


def test_check_takes_identity_switched_on_with_its_variables(tmp_path):
    assert _check(tmp_path, READY) == (0, "")
    assert _check(tmp_path, {}) == (0, "")                       # off: nothing to say


@pytest.mark.parametrize("change, said", [
    ({"EREGION_IDENTITY_QUEUE": "yes"}, "EREGION_IDENTITY_QUEUE='yes'"),
    ({"EREGION_IDENTITY_TENANT_ID": ""}, "EREGION_IDENTITY_QUEUE=1 with EREGION_IDENTITY_TENANT_ID empty"),
    ({"EREGION_TENANT_ID": ""}, "EREGION_IDENTITY_QUEUE=1 with EREGION_TENANT_ID empty"),
    ({"EREGION_IDENTITY_RG": ""}, "EREGION_IDENTITY_QUEUE=1 with EREGION_IDENTITY_RG empty"),
    ({"EREGION_IDENTITY_EXECUTOR_CLIENT_ID": ""}, "with EREGION_IDENTITY_EXECUTOR_CLIENT_ID empty"),
    ({"EREGION_TENANT_ID": T_TEST.upper()}, "name the same tenant"),
    ({"EREGION_IDENTITY_SUBSCRIPTION_ID": "fake-not-a-guid"}, "EREGION_IDENTITY_SUBSCRIPTION_ID is no object id"),
    ({"EREGION_DIR_READER_CLIENT_ID": "fake-not-a-guid"}, "EREGION_DIR_READER_CLIENT_ID is no object id"),
], ids=["switch", "test-tenant", "real-tenant", "group", "client", "same-tenant", "subscription", "reader"])
def test_check_refuses_identity_that_would_not_read_its_environment(tmp_path, change, said):
    """M9101, M9102: before the push, the variable named — never its value."""
    code, message = _check(tmp_path, READY | change)
    assert code == "refused" and said in message, message
    assert "fake-not-a-guid" not in message


def test_check_says_a_readers_id_that_is_no_guid_even_switched_off(tmp_path):
    code, message = _check(tmp_path, {"EREGION_DIR_READER_CLIENT_ID": "fake-not-a-guid"})
    assert code == "refused" and "EREGION_DIR_READER_CLIENT_ID is no object id" in message


def test_the_example_names_identitys_variables_empty():
    """host.env.example carries each variable of identity and of the reader, empty, with where it is read."""
    values = host_env.read_env(HOST / "host.env.example")
    text = (HOST / "host.env.example").read_text(encoding="utf-8")
    for name in ("EREGION_IDENTITY_QUEUE", "EREGION_IDENTITY_TENANT_ID", "EREGION_TENANT_ID",
                 "EREGION_IDENTITY_SUBSCRIPTION_ID", "EREGION_IDENTITY_RG", "EREGION_DIR_READER_CLIENT_ID",
                 "EREGION_IDENTITY_EXECUTOR_CLIENT_ID", "EREGION_DIR_TENANT_NEVER_TARGET"):
        assert values.get(name) == "", name
    for output in ("dir_tenant_identity_client_id", "dir_tenant_watch_reader_client_id", "dir_tenant_never_target",
                   "dir_tenant_workspace_rg_id"):
        assert output in text, output


# ── The make targets, at dry: a fake ssh, a fake docker, the real openssl ─────────────────────────


def _world(tmp_path):
    """A workstation (a throwaway HOME, a fake ssh and docker on the PATH) and Imladris's home."""
    bin_dir, home, h0 = tmp_path / "bin", tmp_path / "home", tmp_path / "h0"
    for d in (bin_dir, home, h0, h0 / "eregion"):
        d.mkdir(parents=True, exist_ok=True)
    (h0 / ".eregion-host-ready").write_text("")
    log = tmp_path / "calls.log"
    log.write_text("")
    # ssh: its arguments logged, then the remote command (after user@host) run by sh in Imladris's home,
    # standard input passed through. FAKE_SSH_LEAK: the whole key file comes back (a host gone wrong) — both
    # keys (`1`), or the reader's alone, the identity's certificate as it should be (`reader`).
    (bin_dir / "ssh").write_text(
        '#!/bin/sh\necho "ssh $*" >> "$FAKE_LOG"\n'
        'while [ $# -gt 0 ]; do case "$1" in *@*) shift; break;; esac; shift; done\n'
        'if [ -n "$FAKE_SSH_LEAK" ]; then echo "-----EREGION identity-----";'
        ' if [ "$FAKE_SSH_LEAK" = reader ]; then openssl x509 -in "$FAKE_H0/.eregion/identity/identity.pem";'
        ' else cat "$FAKE_H0/.eregion/identity/identity.pem"; fi;'
        ' echo "-----EREGION reader-----"; cat "$FAKE_H0/.eregion/dir-reader/reader.pem"; exit 0; fi\n'
        'cd "$FAKE_H0" && HOME="$FAKE_H0" exec sh -c "$*"\n')
    # docker: logged; `docker run --network none` (the image's check) answers FAKE_DOCKER_RUN (0: the executor
    # is there); `docker run --network eregion-notoken` (the probe of the token point) answers FAKE_IMDS (0: it
    # does not answer, 3: it answers, anything else: the probe could not run).
    (bin_dir / "docker").write_text(
        '#!/bin/sh\necho "docker $*" >> "$FAKE_LOG"\n'
        'case "$1 $2 $3 $4" in "run --rm --network none") exit "${FAKE_DOCKER_RUN:-0}";;'
        ' "run --rm --network eregion-notoken") exit "${FAKE_IMDS:-0}";; esac\nexit 0\n')
    for f in ("ssh", "docker"):
        (bin_dir / f).chmod(0o755)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("HOST_", "IDENTITY_", "READER_", "ROTATE", "FAKE_", "AZURE_", "ARM_"))
           and k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "SSH_AUTH_SOCK")}
    env.update({"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(home),
                "FAKE_LOG": str(log), "FAKE_H0": str(h0)})

    class World:
        def __init__(self):
            self.home, self.h0, self.log = home, h0, log

        def run(self, target, *args, skip_known=True, **extra):
            e = {**env, **extra}
            argv = ["make", "-s", "--no-print-directory", "-C", str(ROOT)]
            argv += ["-o", "imladris-known"] if skip_known else []
            res = subprocess.run([*argv, target, f"HOST_IP={IP}", *args], env=e, capture_output=True, text=True,
                                 timeout=120)
            return res.returncode, res.stdout + res.stderr

        def calls(self) -> list[str]:
            return self.log.read_text().splitlines()

    return World()


def _pubkey_of_cert(pem: Path) -> str:
    return subprocess.run(["openssl", "x509", "-in", str(pem), "-noout", "-pubkey"], capture_output=True,
                          text=True, check=True).stdout


def _pubkey_of_key(pem: Path) -> str:
    return subprocess.run(["openssl", "pkey", "-in", str(pem), "-pubout"], capture_output=True, text=True,
                          check=True).stdout


@needs_tools
def test_the_two_keys_stay_on_imladris_and_their_public_parts_come_back(tmp_path):
    """Each key drawn in its own directory on Imladris, 0700, its file 0600; only certificates come
    back to the workstation, each the public part of the key left there — through the pinned SSH, on its
    standard input."""
    w = _world(tmp_path)
    code, out = w.run("imladris-identity-certs")
    assert code == 0, out
    for name, d, f, local in (("identity", "identity", "identity.pem", "identity.crt"),
                              ("reader", "dir-reader", "reader.pem", "dir-reader.crt")):
        remote = w.h0 / ".eregion" / d / f
        assert stat.S_IMODE(remote.parent.stat().st_mode) == 0o700, d
        assert stat.S_IMODE(remote.stat().st_mode) == 0o600, d
        assert [p.name for p in remote.parent.iterdir()] == [f], d        # no draft left
        assert "PRIVATE KEY" in remote.read_text()
        crt = w.home / "eregion-secrets" / local
        text = crt.read_text()
        assert text.count("BEGIN CERTIFICATE") == 1 and "PRIVATE KEY" not in text, name
        assert _pubkey_of_cert(crt) == _pubkey_of_key(remote), name
        assert f"{name}: its public part in {crt}" in out
    [ssh] = [c for c in w.calls() if c.startswith("ssh ")]
    assert "-o StrictHostKeyChecking=yes" in ssh and "HostKeyAlgorithms=ssh-ed25519" in ssh
    assert ssh.endswith(f"glorfindel@{IP} bash -s -- certs keep")
    assert "PRIVATE KEY" not in out


@needs_tools
def test_a_second_run_keeps_the_keys_and_rotate_draws_new_ones(tmp_path):
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    remote = w.h0 / ".eregion" / "identity" / "identity.pem"
    first = remote.read_bytes()
    remote.chmod(0o644)                    # loosened by hand: a kept key is put back to 0600
    code, out = w.run("imladris-identity-certs")
    assert code == 0 and remote.read_bytes() == first and "its key is kept" in out, out
    assert stat.S_IMODE(remote.stat().st_mode) == 0o600
    code, out = w.run("imladris-identity-certs", "ROTATE=1")
    assert code == 0 and remote.read_bytes() != first and "a new key drawn" in out, out
    assert w.calls()[-1].endswith("bash -s -- certs rotate")
    code, out = w.run("imladris-identity-certs", "ROTATE=yes")
    assert code != 0 and "ROTATE=1, or nothing" in out
    assert len([c for c in w.calls() if c.startswith("ssh ")]) == 3       # the refused one sent nothing


@needs_tools
def test_a_private_key_coming_back_writes_nothing(tmp_path):
    """M9103: a host that returned the key itself — nothing is written on the workstation, and it is said."""
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    for f in (w.home / "eregion-secrets").iterdir():
        f.unlink()
    code, out = w.run("imladris-identity-certs", FAKE_SSH_LEAK="1")
    assert code != 0 and "a private key came back" in out, out
    assert list((w.home / "eregion-secrets").iterdir()) == []
    assert "BEGIN" not in out


@needs_tools
def test_the_two_public_parts_are_checked_before_either_is_written(tmp_path):
    """M9138: the identity's certificate sound, the reader's with its key — neither is written."""
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    for f in (w.home / "eregion-secrets").iterdir():
        f.unlink()
    code, out = w.run("imladris-identity-certs", FAKE_SSH_LEAK="reader")
    assert code != 0 and "reader: a private key came back" in out, out
    assert list((w.home / "eregion-secrets").iterdir()) == []


@needs_tools
def test_a_link_in_place_of_a_key_directory_draws_nothing(tmp_path):
    w = _world(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (w.h0 / ".eregion").mkdir()
    (w.h0 / ".eregion" / "dir-reader").symlink_to(elsewhere)
    code, out = w.run("imladris-identity-certs")
    assert code != 0 and "symbolic link" in out, out
    assert list(elsewhere.iterdir()) == []
    assert not (w.home / "eregion-secrets").exists()


@needs_tools
def test_without_the_host_keys_fingerprint_nothing_reaches_imladris(tmp_path):
    """The pinned SSH, checked before any send (imladris-known, required): no fingerprint, no ssh."""
    w = _world(tmp_path)
    for target in ("imladris-identity-certs", "imladris-identity-start"):
        code, out = w.run(target, skip_known=False, HOST_SSH_FINGERPRINT="")
        assert code != 0, (target, out)
    assert [c for c in w.calls() if c.startswith("ssh ")] == []


@needs_tools
def test_start_refuses_without_its_key_and_starts_nothing(tmp_path):
    w = _world(tmp_path)
    code, out = w.run("imladris-identity-start")
    assert code != 0 and "make imladris-identity-certs first" in out, out
    assert not [c for c in w.calls() if c.startswith("docker")]


@needs_tools
def test_start_refuses_an_image_without_the_executor(tmp_path):
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    code, out = w.run("imladris-identity-start", FAKE_DOCKER_RUN="1")
    assert code != 0 and "holds no identity executor" in out, out
    assert not [c for c in w.calls() if c.startswith("docker compose")]


@needs_tools
def test_start_makes_its_directories_then_starts_identity_alone_under_its_profile(tmp_path):
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    code, out = w.run("imladris-identity-start")
    assert code == 0, out
    assert (w.h0 / "eregion" / "runs" / "identity").is_dir()
    assert (w.h0 / "eregion" / "runs" / "console" / "identity").is_dir()
    docker = [c for c in w.calls() if c.startswith("docker")]
    assert docker[0].startswith("docker run --rm --network none --entrypoint python eregion-glorfindel")
    assert docker[1] == "docker compose --profile identity up --no-start --no-deps identity"
    assert docker[2].startswith("docker run --rm --network eregion-notoken --entrypoint python eregion-glorfindel")
    assert 's.connect(("169.254.169.254", 80))' in w.log.read_text()     # the probe's code, on its lines
    assert docker[3] == "docker compose --profile identity up -d --no-deps identity"
    assert len(docker) == 4


@needs_tools
@pytest.mark.parametrize("probe, said", [
    ("3", "the VM's token point (169.254.169.254) answers from the network eregion-notoken"),
    ("125", "the probe of the token point could not run"),
], ids=["answers", "probe-failed"])
def test_start_refuses_while_the_token_point_answers_from_its_network(tmp_path, probe, said):
    """M9139: the host's DOCKER-USER rule not laid (IR1cj, #1502), the token point answers from eregion-notoken
    — identity is never started, the container made for the probe removed; a probe that could not run, the
    same (fail closed)."""
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    code, out = w.run("imladris-identity-start", FAKE_IMDS=probe)
    assert code != 0 and said in out, out
    docker = [c for c in w.calls() if c.startswith("docker")]
    assert "docker compose --profile identity up -d --no-deps identity" not in docker
    assert docker[-1] == "docker compose --profile identity rm -f -s identity"


@needs_tools
def test_start_refuses_a_link_in_place_of_its_runs(tmp_path):
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (w.h0 / "eregion" / "runs").mkdir()
    (w.h0 / "eregion" / "runs" / "identity").symlink_to(elsewhere)
    code, out = w.run("imladris-identity-start")
    assert code != 0 and "runs/identity is not a directory" in out, out
    assert not [c for c in w.calls() if c.startswith("docker")]


def test_the_two_targets_are_named_in_help_and_phony():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    phony = makefile.split(".PHONY:", 1)[1].split("\n\n", 1)[0]
    help_text = makefile.split("\nhelp:", 1)[1].split("\n\n", 1)[0]
    for target in ("imladris-identity-certs", "imladris-identity-start"):
        assert target in phony and target in help_text, target
