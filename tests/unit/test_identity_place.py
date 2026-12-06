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
import sys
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
    "EREGION_WATCH_KEY", "EREGION_QUEUE_KEYS", "EREGION_OPERATOR_KEY",
}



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
    # The token point probed at the entry, whatever starts it (glorfindel/token_point.py, guard).
    assert s["command"] == "python -m glorfindel.token_point guard python -m glorfindel.identity_executor /app/runs"
    # Never brought back by Docker alone (a daemon's restart before the host's rule is laid again): M9144.
    assert s["restart"] == "no"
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
    # TOT1 (#685) placed the restore executor there too, on it alone (FS1d places the console and the bot).
    assert {n for n, other in SERVICES.items() if "notoken" in (other.get("networks") or [])} == {"identity",
                                                                                                 "restore"}
    assert SERVICES["restore"]["networks"] == ["notoken"] and "network_mode" not in SERVICES["restore"]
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
                 "EREGION_TENANT_ID", "EREGION_DIR_TENANT_NEVER_TARGET",
                 "EREGION_IDENTITY_KEY"):    # IR1d: identity's public key, its receipts read by the watch
        assert watch[name].startswith(f"${{{name}:-"), name
    for other in ("war-room", "bot", "restore", "annatar", "gothmog"):
        env = _env(other)
        # IR1cd: the console's switch of its deposit; IR1ce: identity's public key, to read its receipts —
        # and nothing else of identity's (below)
        held = {"EREGION_IDENTITY_QUEUE", "EREGION_IDENTITY_KEY"} if other == "war-room" else set()
        assert not [k for k in env if k.startswith(("EREGION_DIR_", "EREGION_IDENTITY_")) and k not in held], other
    assert "EREGION_DIR_READER_CLIENT_ID" not in _env("identity")


def test_the_console_holds_the_identity_queues_switch_and_the_bot_never():
    """IR1cd (#1505, §9.14): the console deposits a click on an identity proposal only behind
    EREGION_IDENTITY_QUEUE — its own line, quoted as identity's; never in x-env, which the bot gets too: the bot
    asks no identity verb."""
    raw = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert _env("war-room")["EREGION_IDENTITY_QUEUE"] == "${EREGION_IDENTITY_QUEUE:-}"
    assert _env("identity")["EREGION_IDENTITY_QUEUE"] == "${EREGION_IDENTITY_QUEUE:-}"
    assert raw.count('      EREGION_IDENTITY_QUEUE: "${EREGION_IDENTITY_QUEUE:-}"\n') == 2
    assert "EREGION_IDENTITY_QUEUE" not in COMPOSE["x-env"]
    for other in ("watch", "bot", "restore", "annatar", "gothmog"):
        assert "EREGION_IDENTITY_QUEUE" not in _env(other), other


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
# A pin's form, no key of anyone's: 32 zero bytes (IR1ch, the operator's public key).
OPERATOR = "ed25519:" + "A" * 43 + "="
READY = {"EREGION_IDENTITY_QUEUE": "1", "EREGION_IDENTITY_TENANT_ID": T_TEST, "EREGION_TENANT_ID": T_REAL,
         "EREGION_IDENTITY_SUBSCRIPTION_ID": SUB, "EREGION_IDENTITY_RG": "rg-audit-example",
         "EREGION_IDENTITY_EXECUTOR_CLIENT_ID": APP, "EREGION_DIR_READER_CLIENT_ID": READER,
         "EREGION_OPERATOR_KEY": OPERATOR}


def _check(tmp_path, env: dict) -> tuple[int | str, str]:
    path = tmp_path / "host.env"
    lines = "".join(f"{k}={v}\n" for k, v in env.items())
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n" + lines, encoding="utf-8")
    try:
        return host_env.check(str(path)), ""
    except SystemExit as e:
        return "refused", str(e)


def test_check_takes_identity_switched_on_with_its_variables(tmp_path):
    assert _check(tmp_path, READY) == (0, "")
    assert _check(tmp_path, {}) == (0, "")                       # off: nothing to say


@pytest.mark.parametrize("change, said", [
    ({"EREGION_IDENTITY_QUEUE": "fake-yes"}, "EREGION_IDENTITY_QUEUE is not “1”"),
    # As Compose gives it: blanks inside quotes are the value's (M9147).
    ({"EREGION_IDENTITY_QUEUE": '" 1 "'}, "EREGION_IDENTITY_QUEUE is not “1”"),
    ({"EREGION_IDENTITY_TENANT_ID": f'" {T_TEST}"'}, "EREGION_IDENTITY_TENANT_ID is no object id"),
    ({"EREGION_IDENTITY_TENANT_ID": ""}, "EREGION_IDENTITY_QUEUE=1 with EREGION_IDENTITY_TENANT_ID empty"),
    ({"EREGION_TENANT_ID": ""}, "EREGION_IDENTITY_QUEUE=1 with EREGION_TENANT_ID empty"),
    ({"EREGION_IDENTITY_RG": ""}, "EREGION_IDENTITY_QUEUE=1 with EREGION_IDENTITY_RG empty"),
    ({"EREGION_IDENTITY_EXECUTOR_CLIENT_ID": ""}, "with EREGION_IDENTITY_EXECUTOR_CLIENT_ID empty"),
    ({"EREGION_TENANT_ID": T_TEST.upper()}, "name the same tenant"),
    ({"EREGION_IDENTITY_SUBSCRIPTION_ID": "fake-not-a-guid"}, "EREGION_IDENTITY_SUBSCRIPTION_ID is no object id"),
    ({"EREGION_DIR_READER_CLIENT_ID": "fake-not-a-guid"}, "EREGION_DIR_READER_CLIENT_ID is no object id"),
    # IR1ch: the operator's key, as identity reads it (M9188), and its absence with the switch (M9189).
    ({"EREGION_OPERATOR_KEY": "fake-not-a-key"}, "EREGION_OPERATOR_KEY is no operator key"),
    ({"EREGION_OPERATOR_KEY": "ed25519:fake"}, "EREGION_OPERATOR_KEY is no operator key"),
    ({"EREGION_OPERATOR_KEY": ""}, "EREGION_IDENTITY_QUEUE=1 with EREGION_OPERATOR_KEY empty"),
], ids=["switch", "switch-blanks", "tenant-blanks", "test-tenant", "real-tenant", "group", "client", "same-tenant",
        "subscription", "reader", "operator-key", "operator-key-form", "operator-key-empty"])
def test_check_refuses_identity_that_would_not_read_its_environment(tmp_path, change, said):
    """M9101, M9102: before the push, the variable named — never its value."""
    code, message = _check(tmp_path, READY | change)
    assert code == "refused" and said in message, message
    assert "fake-" not in message                              # never the value


def test_check_takes_a_quoted_value_as_compose_does(tmp_path):
    assert _check(tmp_path, READY | {"EREGION_IDENTITY_QUEUE": '"1"', "EREGION_TENANT_ID": f"'{T_REAL}'"}) == (0, "")


def test_check_says_a_readers_id_that_is_no_guid_even_switched_off(tmp_path):
    code, message = _check(tmp_path, {"EREGION_DIR_READER_CLIENT_ID": "fake-not-a-guid"})
    assert code == "refused" and "EREGION_DIR_READER_CLIENT_ID is no object id" in message


def test_check_says_an_operator_key_identity_would_not_read_even_switched_off(tmp_path):
    """IR1ch: pinned now, the switch turned on later — the key is judged when it is written, never its value."""
    code, message = _check(tmp_path, {"EREGION_OPERATOR_KEY": "fake-not-a-key"})
    assert code == "refused" and "EREGION_OPERATOR_KEY is no operator key" in message
    assert "fake-" not in message
    assert _check(tmp_path, {"EREGION_OPERATOR_KEY": OPERATOR}) == (0, "")


def test_check_says_an_identity_key_the_console_would_not_read(tmp_path, capsys):
    """IR1ce: identity's public key, under which its receipts are read (the watch, IR1d; the console) — judged
    switch on or off, never its value said, the message naming what the key serves, not the executor; empty with
    the switch on: said, never refused (the watch's cards critical, the console's saying they read no receipt)."""
    for env in ({"EREGION_IDENTITY_KEY": "fake-not-a-key"}, READY | {"EREGION_IDENTITY_KEY": "ed25519:fake"}):
        code, message = _check(tmp_path, env)
        assert code == "refused" and "EREGION_IDENTITY_KEY is no key the watch or the console reads" in message, message
        assert "identity's receipts would be believed by no reader" in message
        assert "the identity executor would not read" not in message
        assert "fake" not in message.split("EREGION_IDENTITY_KEY", 1)[1].split(";")[0]
    code, message = _check(tmp_path, {"EREGION_IDENTITY_KEY": "   # later"})
    assert code == "refused" and "EREGION_IDENTITY_KEY holds only a comment" in message
    import eregion_core.watch_key as watch_key
    good = watch_key.public_text(watch_key.Signer(bytes(range(160, 192))).public)
    capsys.readouterr()
    assert _check(tmp_path, READY | {"EREGION_IDENTITY_KEY": good}) == (0, "")
    assert "EREGION_IDENTITY_KEY" not in capsys.readouterr().err
    assert _check(tmp_path, READY) == (0, "")
    err = capsys.readouterr().err
    assert "EREGION_IDENTITY_QUEUE=1 with EREGION_IDENTITY_KEY empty" in err and "read no receipt" in err
    # IR1d: the watch reads them too — and the way to pin the key is a target the Makefile holds.
    assert "a critical card at the watch" in err and "make imladris-identity-key" in err
    assert "\nimladris-identity-key:" in (ROOT / "Makefile").read_text(encoding="utf-8")
    assert _check(tmp_path, {}) == (0, "") and "EREGION_IDENTITY_KEY" not in capsys.readouterr().err


def test_the_example_names_identitys_variables_empty():
    """host.env.example carries each variable of identity and of the reader, empty, with where it is read."""
    values = host_env.read_env(HOST / "host.env.example")
    text = (HOST / "host.env.example").read_text(encoding="utf-8")
    for name in ("EREGION_IDENTITY_QUEUE", "EREGION_IDENTITY_TENANT_ID", "EREGION_TENANT_ID",
                 "EREGION_IDENTITY_SUBSCRIPTION_ID", "EREGION_IDENTITY_RG", "EREGION_DIR_READER_CLIENT_ID",
                 "EREGION_IDENTITY_EXECUTOR_CLIENT_ID", "EREGION_DIR_TENANT_NEVER_TARGET", "EREGION_OPERATOR_KEY"):
        assert values.get(name) == "", name
    assert "make operator-key" in text                         # IR1ch: where its line comes from
    for output in ("dir_tenant_identity_client_id", "dir_tenant_watch_reader_client_id", "dir_tenant_never_target",
                   "dir_tenant_workspace_rg_id"):
        assert output in text, output


# ── The make targets, at dry: a fake ssh, a stateful fake docker, the real openssl ──────────────────

_FAKE_SSH = r"""#!/bin/sh
{ for a in "$@"; do printf '%s ' "$a"; done; printf '\n'; } | sed 's/^/ssh /' >> "$FAKE_LOG"
while [ $# -gt 0 ]; do case "$1" in *@*) shift; break;; esac; shift; done
if [ -n "$FAKE_SSH_LEAK" ]; then
  echo "-----EREGION identity-----"
  if [ "$FAKE_SSH_LEAK" = reader ]; then openssl x509 -in "$FAKE_H0/.eregion/identity/identity.pem";
  else cat "$FAKE_H0/.eregion/identity/identity.pem"; fi
  echo "-----EREGION reader-----"; cat "$FAKE_H0/.eregion/dir-reader/reader.pem"; exit 0
fi
[ -z "$FAKE_SSH_HEAD" ] || printf '%s\n' "$FAKE_SSH_HEAD"
cd "$FAKE_H0" && HOME="$FAKE_H0" sh -c "$*"
rc=$?
[ -z "$FAKE_SSH_TAIL" ] || printf '%s\n' "$FAKE_SSH_TAIL"
[ -z "$FAKE_SSH_TAIL_NL" ] || printf '\n'
exit $rc
"""

CID = "0123456789ab"
# docker: each call logged; identity's container state kept in a file (absent, created, running, exited),
# and the watch's in another; `inspect` reads fake/inspect.json, its state the one kept (IR1ck). As Compose
# does, `up --no-start` keeps a container that exists (unchanged: neither recreated nor reset to created), and
# `stop` leaves it exited, as Docker does; `logs` prints its lines — FAKE_LOGS, or the guard's refusal when it
# dies, or else the executor's start line once FAKE_SAYS_AFTER looks have passed (IDS1: each `logs` without
# --tail a look, counted in fake/looks; FAKE_DIES_AFTER: exited once that many looks have passed;
# FAKE_SAYS_AS_IT_DIES: the first `inspect -f` after its start says running, then the container writes its start
# line and exits — the order of the looks, IDS1 r1).
_FAKE_DOCKER = r"""#!/bin/sh
printf 'docker %s\n' "$*" >> "$FAKE_LOG"
st="$FAKE_DIR/state"
[ -f "$st" ] || echo "${FAKE_INITIAL:-absent}" > "$st"
case "$1" in
  run) case "$4" in none) exit "${FAKE_DOCKER_RUN:-0}";; eregion-notoken) exit "${FAKE_IMDS:-0}";; esac; exit 0;;
  network) echo "${FAKE_SUBNET:-172.30.251.0/24}"; exit 0;;
  inspect) [ "$(cat "$st")" != absent ] || exit 1
           if [ -n "$FAKE_DIES_AFTER" ] && [ "$(cat "$FAKE_DIR/looks" 2>/dev/null || echo 0)" -gt "$FAKE_DIES_AFTER" ]; then
             echo exited > "$st"
           fi
           if [ "$2" = -f ]; then cat "$st"; else sed "s/__STATE__/$(cat "$st")/" "$FAKE_DIR/inspect.json"; fi
           if [ -n "$FAKE_SAYS_AS_IT_DIES" ] && [ "$2" = -f ] && [ -e "$FAKE_DIR/started" ] && [ "$(cat "$st")" = running ]; then
             echo said > "$FAKE_DIR/said"; echo exited > "$st"
           fi; exit 0;;
  start) [ "$2" = "$FAKE_CID" ] || exit 1
         rm -f "$FAKE_DIR/looks" "$FAKE_DIR/said"; : > "$FAKE_DIR/started"
         if [ -n "$FAKE_DIES" ]; then echo exited > "$st"; else echo running > "$st"; fi; exit 0;;
  logs) if [ "$2" != --tail ]; then echo $(( $(cat "$FAKE_DIR/looks" 2>/dev/null || echo 0) + 1 )) > "$FAKE_DIR/looks"; fi
        if [ -n "$FAKE_LOGS" ]; then printf '%s\n' "$FAKE_LOGS"
        elif [ -n "$FAKE_SAYS_AS_IT_DIES" ]; then
          [ ! -e "$FAKE_DIR/said" ] || echo "identity: runs/console/identity → runs/identity (key fake0123); one verb per card, one an hour for the test tenant"
        elif [ -n "$FAKE_DIES$FAKE_DIES_AFTER" ]; then echo "fake identity: its entry guard refused"
        elif [ "$(cat "$FAKE_DIR/looks" 2>/dev/null || echo 0)" -gt "${FAKE_SAYS_AFTER:-0}" ]; then
          echo "token point 169.254.169.254: silent — no answer within 3 s (the DROP rule's silence)"
          echo "identity: runs/console/identity → runs/identity (key fake0123); one verb per card, one an hour for the test tenant"
        fi; exit 0;;
  exec) exit "${FAKE_EXEC:-0}";;
  compose) ;;
  *) exit 0;;
esac
for a; do case "$a" in stop|ps|config|up|rm|exec) verb=$a; break;; esac; done
case "$verb" in
  stop) [ -z "$FAKE_STOP_FAIL" ] || exit 1
        [ -n "$FAKE_STOP_NOOP" ] || { [ "$(cat "$st")" != running ] || echo exited > "$st"; }; exit 0;;
  ps) case "$*" in
        *"--status running"*) [ -z "$FAKE_PS_FAIL" ] || exit 125; [ "$(cat "$st")" != running ] || echo "$FAKE_CID";;
        *) [ "$(cat "$st")" = absent ] || echo "$FAKE_CID";;
      esac; exit 0;;
  config) cat "$FAKE_DIR/config.json"; exit 0;;
  up) case "$*" in *" watch") echo up > "$FAKE_DIR/watch"; exit 0;; esac
      [ -z "$FAKE_UP_FAIL" ] || exit 1; [ "$(cat "$st")" != absent ] || echo created > "$st"; exit 0;;
  rm) [ -z "$FAKE_RM_FAIL" ] || exit 1; echo absent > "$st"; exit 0;;
  exec) exit "${FAKE_WATCH_ENV:-0}";;
esac
exit 0
"""


def _binds(h0: Path, specs: list[str], runs: str | None) -> list[dict]:
    """Volumes as `docker compose config --format json` gives them: ${HOME} the remote home,
    ${EREGION_RUNS:-./runs} ``runs``, any other ${VAR:-default} its default, relative to the project (~/eregion)."""
    project = h0 / "eregion"
    vols = []
    for v in specs:
        v = v.replace("${HOME}", str(h0)).replace("${EREGION_RUNS:-./runs}", runs or "./runs")
        src, target, *mode = re.sub(r"\$\{\w+:-([^}]*)\}", r"\1", v).split(":")
        src = os.path.normpath(project / src) if not os.path.isabs(src) else src
        vols.append({"type": "bind", "source": src, "target": target, **({"read_only": True} if mode == ["ro"] else {})})
    return vols


def _resolved_config(h0: Path, runs: str | None = None) -> dict:
    """identity's configuration and the watch's, as `docker compose config --format json` gives them, built
    from this compose file."""
    s = SERVICES["identity"]
    return {"services": {
        "identity": {"volumes": _binds(h0, s["volumes"], runs), "networks": {n: None for n in s["networks"]},
                     "restart": s["restart"], "environment": {k: "" for k in s["environment"]}},
        "watch": {"volumes": _binds(h0, SERVICES["watch"]["volumes"], runs)}}}


def _inspected(config: dict) -> list[dict]:
    """identity's container as `docker inspect` shows it, made from its resolved configuration: its state
    read from the fake's file (__STATE__)."""
    mounts = [{"Type": "bind", "Source": v["source"], "Destination": v["target"], "RW": not v.get("read_only")}
              for v in config["services"]["identity"]["volumes"]]
    return [{"Id": CID + "f" * 52, "State": {"Status": "__STATE__"}, "Mounts": mounts,
             "HostConfig": {"NetworkMode": "eregion-notoken", "RestartPolicy": {"Name": "no"}},
             "NetworkSettings": {"Networks": {"eregion-notoken": {}}}}]


def _world(tmp_path, runs: str | None = None):
    """A workstation (a throwaway HOME, the host key pinned in its dedicated known_hosts, a fake ssh and
    docker on the PATH) and Imladris's home."""
    import json
    bin_dir, home, h0, fake = tmp_path / "bin", tmp_path / "home", tmp_path / "h0", tmp_path / "fake"
    for d in (bin_dir, home / ".eregion", h0 / "eregion", fake):
        d.mkdir(parents=True, exist_ok=True)
    (h0 / ".eregion-host-ready").write_text("")
    config = _resolved_config(h0, runs)
    (fake / "config.json").write_text(json.dumps(config))
    (fake / "inspect.json").write_text(json.dumps(_inspected(config)))
    log = tmp_path / "calls.log"
    log.write_text("")
    key = tmp_path / "hostkey"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    pub = key.with_suffix(".pub").read_text().split()
    (home / ".eregion" / "h0_known_hosts").write_text(f"{IP} {pub[0]} {pub[1]}\n")
    for name, text in (("ssh", _FAKE_SSH), ("docker", _FAKE_DOCKER)):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("HOST_", "IDENTITY_", "READER_", "ROTATE", "FAKE_", "AZURE_", "ARM_", "EREGION_"))
           and k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "SSH_AUTH_SOCK")}
    env.update({"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(home),
                "FAKE_LOG": str(log), "FAKE_H0": str(h0), "FAKE_DIR": str(fake), "FAKE_CID": CID})
    # The looks after identity's start (IDS1): instant here, each counted in fake/sleeps; past 500, a wait that
    # never ends — it fails, so a loop without its bound never hangs a test.
    (bin_dir / "sleep").write_text('#!/bin/sh\necho "$*" >> "$FAKE_DIR/sleeps"\n'
                                   '[ "$(wc -l < "$FAKE_DIR/sleeps")" -le 500 ] || exit 99\n')
    (bin_dir / "sleep").chmod(0o755)
    # IR1cj (#1502): the host rule's check (cd/notoken.sh, root's copy on Imladris), a fake that says laid, or
    # not (FAKE_NOTOKEN), each call logged.
    notoken = fake / "notoken"
    notoken.write_text('#!/bin/sh\nprintf \'notoken %s\\n\' "$*" >> "$FAKE_LOG"\nexit "${FAKE_NOTOKEN:-0}"\n')
    notoken.chmod(0o755)
    env["EREGION_NOTOKEN_SH"] = str(notoken)
    env["EREGION_NOTOKEN_TEST"] = "1"            # the flag under which identity_host.sh reads that override

    class World:
        def __init__(self):
            self.home, self.h0, self.log, self.fake = home, h0, log, fake

        def run(self, target, *args, skip_known=True, **extra):
            e = {**env, **extra}
            argv = ["make", "-s", "--no-print-directory", "-C", str(ROOT), f"PYTHON={sys.executable}"]
            argv += ["-o", "imladris-known"] if skip_known else []
            res = subprocess.run([*argv, target, f"HOST_IP={IP}", *args], env=e, capture_output=True, text=True,
                                 timeout=180)
            return res.returncode, res.stdout + res.stderr

        def calls(self) -> list[str]:
            return self.log.read_text().splitlines()

        def docker(self) -> list[str]:
            return [c for c in self.calls() if c.startswith("docker")]

        def state(self) -> str:
            p = self.fake / "state"
            return p.read_text().strip() if p.exists() else "absent"

        def secrets(self) -> list[str]:
            d = self.home / "eregion-secrets"
            return sorted(p.name for p in d.iterdir()) if d.exists() else []

        def certs(self) -> None:
            code, out = self.run("imladris-identity-certs")
            assert code == 0, out
            for p in (self.home / "eregion-secrets").iterdir():
                p.unlink()

    return World()


def _pubkey_of_cert(pem: Path) -> str:
    return subprocess.run(["openssl", "x509", "-in", str(pem), "-noout", "-pubkey"], capture_output=True,
                          text=True, check=True).stdout


def _pubkey_of_key(pem: Path) -> str:
    return subprocess.run(["openssl", "pkey", "-in", str(pem), "-pubout"], capture_output=True, text=True,
                          check=True).stdout


needs_host_tools = pytest.mark.skipif(
    not all(shutil.which(t) for t in ("make", "openssl", "ssh-keygen", "flock", "python3")),
    reason="make, openssl, ssh-keygen, flock and python3 needed")


@needs_host_tools
def test_the_two_keys_stay_on_imladris_and_their_public_parts_come_back(tmp_path):
    """Each key drawn in its own directory on Imladris, 0700, its file 0600; only certificates come back to
    the workstation, each the public part of the key left there — through ssh isolated as the tunnel's, its
    dedicated known_hosts alone."""
    w = _world(tmp_path)
    code, out = w.run("imladris-identity-certs")
    assert code == 0, out
    for name, d, f, local in (("identity", "identity", "identity.pem", "identity.crt"),
                              ("reader", "dir-reader", "reader.pem", "dir-reader.crt")):
        remote = w.h0 / ".eregion" / d / f
        assert stat.S_IMODE(remote.parent.stat().st_mode) == 0o700, d
        assert stat.S_IMODE(remote.stat().st_mode) == 0o600, d
        assert [p.name for p in remote.parent.iterdir()] == [f], d        # no draft left
        crt = w.home / "eregion-secrets" / local
        text = crt.read_text()
        assert text.count("BEGIN CERTIFICATE") == 1 and "PRIVATE KEY" not in text, name
        assert stat.S_IMODE(crt.stat().st_mode) == 0o600, name
        assert _pubkey_of_cert(crt) == _pubkey_of_key(remote), name
        assert f"{name}: its public part in {crt}" in out
    [ssh] = [c for c in w.calls() if c.startswith("ssh ")]
    for opt in ("-F none", "-o StrictHostKeyChecking=yes", f"UserKnownHostsFile={w.home}/.eregion/h0_known_hosts",
                "-o GlobalKnownHostsFile=/dev/null", "-o UpdateHostKeys=no", "HostKeyAlgorithms=ssh-ed25519"):
        assert opt in ssh, opt
    assert ssh.rstrip().endswith(f"glorfindel@{IP} bash -s -- certs keep")
    assert "PRIVATE KEY" not in out


@needs_host_tools
def test_a_second_run_keeps_the_keys_and_rotate_draws_new_ones(tmp_path):
    """M9140: a key kept is put back to 0600."""
    w = _world(tmp_path)
    assert w.run("imladris-identity-certs")[0] == 0
    remote = w.h0 / ".eregion" / "identity" / "identity.pem"
    first = remote.read_bytes()
    remote.chmod(0o644)                    # loosened by hand
    code, out = w.run("imladris-identity-certs")
    assert code == 0 and remote.read_bytes() == first and "their keys are kept" in out, out
    assert stat.S_IMODE(remote.stat().st_mode) == 0o600
    code, out = w.run("imladris-identity-certs", "ROTATE=1")
    assert code == 0 and remote.read_bytes() != first and "new keys drawn" in out, out
    assert w.calls()[-1].rstrip().endswith("bash -s -- certs rotate")
    code, out = w.run("imladris-identity-certs", "ROTATE=yes")
    assert code != 0 and "ROTATE=1, or nothing" in out
    assert len([c for c in w.calls() if c.startswith("ssh ")]) == 3       # the refused one sent nothing


@needs_host_tools
@pytest.mark.parametrize("value", ["$(shell touch {p})", "$$(touch {p})", "`touch {p}`", "1; touch {p}"],
                         ids=["make-shell", "dollar-paren", "backquote", "semicolon"])
def test_rotate_is_data_never_shell(tmp_path, value):
    """A ROTATE that holds what make or the shell would run: inert, refused, nothing sent."""
    w = _world(tmp_path)
    planted = tmp_path / "planted"
    code, out = w.run("imladris-identity-certs", f"ROTATE={value.format(p=planted)}")
    assert code != 0 and "ROTATE=1, or nothing" in out, out
    assert not planted.exists()
    assert not [c for c in w.calls() if c.startswith("ssh ")]


@needs_host_tools
def test_destinations_are_data_never_shell(tmp_path):
    """Destinations with blanks, quotes and a substitution: written under that very name, nothing run."""
    w = _world(tmp_path)
    planted = tmp_path / "planted"
    odd = tmp_path / "out dir" / f'id "x" $(touch {planted}).crt'
    code, out = w.run("imladris-identity-certs", f"IDENTITY_CERT_OUT={odd}",
                      f"READER_CERT_OUT={tmp_path / 'out dir' / 'reader `touch planted2`.crt'}")
    assert code == 0, out
    assert odd.is_file() and "BEGIN CERTIFICATE" in odd.read_text()
    assert (tmp_path / "out dir" / "reader `touch planted2`.crt").is_file()
    assert not planted.exists() and not (ROOT / "planted2").exists()


@needs_host_tools
def test_the_same_destination_twice_writes_nothing(tmp_path):
    """M9145: one public part would overwrite the other."""
    w = _world(tmp_path)
    same = tmp_path / "same.crt"
    code, out = w.run("imladris-identity-certs", f"IDENTITY_CERT_OUT={same}", f"READER_CERT_OUT={same}")
    assert code != 0 and "the same file" in out, out
    assert not same.exists()


@needs_host_tools
@pytest.mark.parametrize("leak, said", [
    ({"FAKE_SSH_LEAK": "1"}, "not exactly two certificates"),            # keys inside the sections
    ({"FAKE_SSH_LEAK": "reader"}, "not exactly two certificates"),       # the reader's alone
    ({"FAKE_SSH_TAIL": "-----BEGIN PRIVATE KEY-----"}, "not exactly two certificates"),   # after
    ({"FAKE_SSH_TAIL": "c2VjcmV0"}, "not exactly two certificates"),     # data after, no marker
    ({"FAKE_SSH_HEAD": "c2VjcmV0"}, "not exactly two certificates"),     # data before
], ids=["keys", "reader-key", "key-after", "data-after", "data-before"])
def test_anything_beside_the_two_certificates_writes_nothing(tmp_path, leak, said):
    """M9103: the answer is two certificates and nothing else — a key, a block or bytes beside them, before or
    after: nothing is written on the workstation, nothing of it printed."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-certs", **leak)
    assert code != 0 and said in out and "nothing is written" in out, out
    assert w.secrets() == []
    assert "BEGIN" not in out and "c2VjcmV0" not in out


@needs_host_tools
def test_ssh_s_answer_never_lands_on_the_disk_before_it_is_judged(tmp_path):
    """The recipe holds the answer in memory — read as bytes by identity_certs.py draw from ssh's standard
    output (IR1ck: never a shell variable, which drops or adds a line) —, never a file of the workstation."""
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    body = makefile.split("\nimladris-identity-certs: imladris-known\n", 1)[1].split("\n\n", 1)[0]
    assert "mktemp" not in body and "> " not in body.replace("2>&1", "").replace(">&2", "")
    assert "answer=" not in body and "identity_certs.py draw $$mode -- $(IDENTITY_SSH_ARGV)" in body
    assert body.index("$(IDENTITY_SSH_CHECK) &&") < body.index("identity_certs.py draw")


@needs_host_tools
@pytest.mark.parametrize("link", [".eregion", ".eregion/dir-reader"])
def test_a_link_on_the_way_to_a_key_draws_nothing(tmp_path, link):
    w = _world(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target = w.h0 / link
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(elsewhere)
    code, out = w.run("imladris-identity-certs")
    assert code != 0 and "symbolic link" in out, out
    assert list(elsewhere.iterdir()) == []
    assert w.secrets() == []


@needs_host_tools
def test_rotate_checks_both_places_before_changing_either(tmp_path):
    """M9138: two keys there; the reader's place no longer a regular file — ROTATE=1 changes nothing, the
    identity's key in service kept."""
    w = _world(tmp_path)
    w.certs()
    ident = w.h0 / ".eregion" / "identity" / "identity.pem"
    before = ident.read_bytes()
    reader = w.h0 / ".eregion" / "dir-reader" / "reader.pem"
    reader.unlink()
    reader.mkdir()
    code, out = w.run("imladris-identity-certs", "ROTATE=1")
    assert code != 0 and "not a regular file" in out, out
    assert ident.read_bytes() == before
    assert list(reader.iterdir()) == []
    assert w.secrets() == []


@needs_host_tools
def test_without_the_host_keys_fingerprint_nothing_reaches_imladris(tmp_path):
    """The pinned SSH, checked before any send (imladris-known, required): no fingerprint, no ssh."""
    w = _world(tmp_path)
    for target in ("imladris-identity-certs", "imladris-identity-start", "imladris-identity-watch"):
        code, out = w.run(target, skip_known=False, HOST_SSH_FINGERPRINT="")
        assert code != 0, (target, out)
    assert [c for c in w.calls() if c.startswith("ssh ")] == []


# ── make imladris-identity-start ──


@needs_host_tools
def test_start_refuses_without_its_key_and_leaves_identity_stopped(tmp_path):
    w = _world(tmp_path)
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running")
    assert code != 0 and "make imladris-identity-certs first" in out, out
    assert w.state() == "exited"
    assert not [c for c in w.docker() if c.startswith("docker run")]


@needs_host_tools
def test_start_refuses_a_key_that_is_a_link(tmp_path):
    w = _world(tmp_path)
    w.certs()
    pem = w.h0 / ".eregion" / "identity" / "identity.pem"
    real = w.h0 / "elsewhere.pem"
    pem.rename(real)
    pem.symlink_to(real)
    code, out = w.run("imladris-identity-start")
    assert code != 0 and "a regular file" in out, out
    assert w.state() != "running"


@needs_host_tools
def test_start_refuses_an_image_without_the_executor(tmp_path):
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_DOCKER_RUN="1")
    assert code != 0 and "holds no identity executor" in out, out
    assert not [c for c in w.docker() if " up " in c or c.endswith(" start identity")]


@needs_host_tools
def test_start_stops_probes_then_starts_that_very_container(tmp_path):
    """The order: identity stopped and seen stopped, the mounts as Compose resolves them, the image, its old
    container removed, a new one created unstarted then read by its id (IR1ck), the network's subnet, the
    probe, then that container started by its id: its start line read, and seen running (IDS1)."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running")
    assert code == 0 and "✓ identity runs" in out, out
    assert (w.h0 / "eregion" / "runs" / "identity").is_dir()
    assert (w.h0 / "eregion" / "runs" / "console" / "identity").is_dir()
    assert w.docker() == [
        "docker compose --profile identity stop identity",
        "docker compose --profile identity ps -q --status running identity",
        "docker compose --profile identity config --format json identity",
        w.docker()[3],
        "docker compose --profile identity rm -f -s identity",
        "docker compose --profile identity up --no-start --no-deps identity",
        "docker compose --profile identity ps -a -q identity",
        f"docker inspect {CID}",
        "docker network inspect -f {{range .IPAM.Config}}{{.Subnet}}{{end}} eregion-notoken",
        "docker run --rm --network eregion-notoken --entrypoint python eregion-glorfindel -m glorfindel.token_point probe",
        f"docker start {CID}",
        f"docker logs {CID}",
        f"docker inspect -f {{{{.State.Status}}}} {CID}",
    ]
    assert w.docker()[3].startswith("docker run --rm --network none --entrypoint python eregion-glorfindel")
    assert w.state() == "running"
    # IR1cj: the host rule's proof read after the subnet, before the probe.
    calls = w.calls()
    rule = calls.index("notoken check")
    assert calls[rule - 1].startswith("docker network inspect") and "token_point probe" in calls[rule + 1]


@needs_host_tools
@pytest.mark.parametrize("missing", [False, True], ids=["not-laid", "not-installed"])
def test_start_refuses_while_the_hosts_rule_is_not_seen_laid(tmp_path, missing):
    """M9724 (IR1cj, #1502): the host's DOCKER-USER rule not seen laid by its proof (notoken.sh check), or its
    script not installed: identity, running before, is never started again, its container removed, and the
    probe never runs."""
    w = _world(tmp_path)
    w.certs()
    extra = {"EREGION_NOTOKEN_SH": str(w.fake / "absent")} if missing else {"FAKE_NOTOKEN": "1"}
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running", **extra)
    said = "is not installed" if missing else "is not seen laid"
    assert code != 0 and said in out, out
    assert "make imladris-cd-install" in out or not missing, out
    assert not [c for c in w.docker() if "token_point probe" in c or c.startswith("docker start")]
    assert w.docker()[-1] == "docker compose --profile identity rm -f -s identity"
    assert w.state() == "absent"



@needs_host_tools
@pytest.mark.skipif(Path("/usr/local/libexec/eregion-notoken.sh").exists(),
                    reason="the host's rule is installed on this machine")
def test_start_never_runs_an_inherited_notoken_script_without_the_tests_flag(tmp_path):
    """IR1cj (review r1): EREGION_NOTOKEN_SH, a test's override, is read under EREGION_NOTOKEN_TEST=1 only — one
    inherited from a shell never stands for the root-owned copy: the fake that says « laid » is never run."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running", EREGION_NOTOKEN_TEST="")
    assert code != 0 and "is not installed (/usr/local/libexec/eregion-notoken.sh)" in out, out
    assert not [c for c in w.log.read_text().splitlines() if c.startswith("notoken ")]
    assert not [c for c in w.docker() if "token_point probe" in c or c.startswith("docker start")]

@needs_host_tools
@pytest.mark.parametrize("probe, said", [
    ("3", "the VM's token point (169.254.169.254) answers from the network eregion-notoken"),
    ("4", "gave no verdict of silence"),
    ("125", "gave no verdict of silence"),
], ids=["answers", "probe-error", "probe-failed"])
def test_start_refuses_while_the_token_point_is_not_silent_from_its_network(tmp_path, probe, said):
    """M9139: the host's DOCKER-USER rule not laid (IR1cj, #1502): identity, running before, is stopped, never
    started again, the container made for the probe removed; a probe that errs, the same (fail closed)."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running", FAKE_IMDS=probe)
    assert code != 0 and said in out, out
    assert w.docker()[0] == "docker compose --profile identity stop identity"
    assert w.docker()[-1] == "docker compose --profile identity rm -f -s identity"
    assert not [c for c in w.docker() if c.endswith(" start identity") or c.startswith("docker start")]
    assert w.state() == "absent"


@needs_host_tools
def test_start_refuses_when_identity_does_not_stop(tmp_path):
    """M9143: a stop that fails, or that leaves it running: nothing more is done."""
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running", FAKE_STOP_NOOP="1")
    assert code != 0 and "still runs after its stop" in out, out
    assert len(w.docker()) == 2
    code, out = w.run("imladris-identity-start", FAKE_INITIAL="running", FAKE_STOP_FAIL="1")
    assert code != 0 and "could not be stopped" in out, out


@needs_host_tools
def test_start_refuses_a_subnet_the_hosts_rule_does_not_name(tmp_path):
    w = _world(tmp_path)
    w.certs()
    code, out = w.run("imladris-identity-start", FAKE_SUBNET="172.18.0.0/16")
    assert code != 0 and "is not 172.30.251.0/24" in out, out
    assert w.state() != "running"


@needs_host_tools
@pytest.mark.parametrize("link", ["eregion/runs/console", "eregion/runs/identity", "eregion/runs"])
def test_start_refuses_a_link_on_the_way_to_its_runs(tmp_path, link):
    """runs/console, runs/identity or runs itself a link: refused before anything is made or started."""
    w = _world(tmp_path)
    w.certs()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target = w.h0 / link
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(elsewhere)
    code, out = w.run("imladris-identity-start")
    assert code != 0 and "symbolic link" in out, out
    assert list(elsewhere.iterdir()) == []
    assert not [c for c in w.docker() if c.startswith("docker run")]


@needs_host_tools
def test_start_checks_the_runs_compose_resolves_not_the_default(tmp_path):
    """M9146: with EREGION_RUNS elsewhere, Compose mounts that root: its identity a link elsewhere is refused,
    though the default runs/ is sound (a link to the reader's keys: test_identity_host.py, IR1ck)."""
    w = _world(tmp_path, runs=str(tmp_path / "h0" / "other-runs"))
    w.certs()
    (w.h0 / "other-runs").mkdir()
    (tmp_path / "elsewhere").mkdir()
    (w.h0 / "other-runs" / "identity").symlink_to(tmp_path / "elsewhere")
    code, out = w.run("imladris-identity-start")
    assert code != 0 and "other-runs/identity is a symbolic link" in out, out
    assert w.state() != "running"


@needs_host_tools
def test_start_refuses_a_configuration_compose_resolves_otherwise(tmp_path):
    """Mounts that are not identity's three, a runs root under ~/.eregion, a restart Docker would do alone."""
    import json
    for change, said in (
            (lambda c: c["volumes"].append({"type": "bind", "source": "/", "target": "/h"}), "not its three"),
            (lambda c: c.__setitem__("restart", "unless-stopped"), "restart it by itself"),
            (lambda c: c["environment"].__setitem__("AZURE_TENANT_ID", "x"), "AZURE_"),
    ):
        w = _world(tmp_path / said.replace(" ", "-"))
        w.certs()
        cfg = json.loads((w.fake / "config.json").read_text())
        change(cfg["services"]["identity"])
        (w.fake / "config.json").write_text(json.dumps(cfg))
        code, out = w.run("imladris-identity-start")
        assert code != 0 and said in out, (said, out)
        assert w.state() != "running"
    w = _world(tmp_path / "under-eregion", runs=str(tmp_path / "under-eregion" / "h0" / ".eregion" / "runs"))
    w.certs()
    code, out = w.run("imladris-identity-start")
    assert code != 0 and "under ~/.eregion" in out, out


@needs_host_tools
def test_one_start_at_a_time(tmp_path):
    """The gesture is serialized: a lock held by another, nothing is done."""
    import fcntl
    w = _world(tmp_path)
    w.certs()
    with open(w.h0 / ".eregion" / ".identity.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        code, out = w.run("imladris-identity-start", FAKE_INITIAL="running")
    assert code != 0 and "another gesture of identity" in out, out
    assert w.docker() == [] and w.state() == "absent"


def test_the_two_targets_are_named_in_help_and_phony():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    phony = makefile.split(".PHONY:", 1)[1].split("\n\n", 1)[0]
    help_text = makefile.split("\nhelp:", 1)[1].split("\n\n", 1)[0]
    for target in ("imladris-identity-certs", "imladris-identity-start", "imladris-identity-watch",
                   "imladris-identity-key"):
        assert target in phony and target in help_text, target


# ── make imladris-identity-key (IR1d, r1) ──


@needs_host_tools
def test_identity_key_reads_the_public_half_in_identity_s_own_container(tmp_path):
    """The line EREGION_IDENTITY_KEY=… read in identity's container by the pinned SSH: its public half alone
    (eregion_core.identity_receipts public — tests/unit/test_entra_receipts.py holds that it never prints the
    private one); nothing else sent, nothing read on the host."""
    w = _world(tmp_path)
    code, out = w.run("imladris-identity-key")
    assert code == 0, out
    [ssh] = [c for c in w.calls() if c.startswith("ssh ")]
    for opt in ("-F none", "-o StrictHostKeyChecking=yes", "-o GlobalKnownHostsFile=/dev/null",
                "-o UpdateHostKeys=no"):
        assert opt in ssh, opt
    assert f"glorfindel@{IP} docker exec eregion-identity python -m eregion_core.identity_receipts public ||" in ssh
    assert w.docker() == ["docker exec eregion-identity python -m eregion_core.identity_receipts public"]
    assert "cat " not in ssh and "identity.pem" not in ssh and "identity_ed25519" not in ssh


@needs_host_tools
def test_identity_key_says_identity_is_not_running(tmp_path):
    w = _world(tmp_path)
    code, out = w.run("imladris-identity-key", FAKE_EXEC="1")
    assert code != 0 and "The key of identity not read" in out and "make imladris-identity-start" in out, out


@needs_host_tools
def test_identity_key_sends_nothing_without_the_host_key_s_fingerprint(tmp_path):
    w = _world(tmp_path)
    code, out = w.run("imladris-identity-key", skip_known=False, HOST_SSH_FINGERPRINT="")
    assert code != 0, out
    assert [c for c in w.calls() if c.startswith("ssh ")] == []
