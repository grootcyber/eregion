"""IR1cj (#1502; docs/design/reponse-identite.md, §9.3, the lock 2) — the network `notoken` (172.30.251.0/24, the
identity executor's) cut from the VM's token point on Imladris, and what a deployment does with identity:

- infra/glorfindel-host/cd/notoken.sh lays a DOCKER-USER rule that DROPs 169.254.169.254 from that network, FIRST in
  the chain (a rule put before it never lets the point answer), writes the chain to its proof, and `check` reads
  that proof: root's, fresh, the rule first;
- eregion-notoken.service lays it at the host's start, after Docker; its timer every minute; cd/install.sh installs
  the root-owned copy, enables both, lays it at once and reads its proof;
- identity_host.sh `start` refuses while the rule is not seen laid (tests/unit/test_identity_place.py), and
  `watch-check` holds the watch's checks alone;
- deploy.sh runs those checks before it brings the watch up, makes ~/.eregion/dir-reader as the operator, refuses
  runs/identity as a link, and starts identity again — by its own gesture — when it ran before.

Nothing touches iptables for real: a fake `iptables` on the PATH keeps the chain in a file. No Imladris, no Docker,
no Azure, no model.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from .test_host_deploy import Repo, _fake_bin, _git
from .test_identity_place import CID, HOST, _world, needs_host_tools

CD = HOST / "cd"
NOTOKEN = CD / "notoken.sh"
LINE = "-A DOCKER-USER -s 172.30.251.0/24 -d 169.254.169.254/32 -j DROP"
RETURN = "-A DOCKER-USER -j RETURN"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None or shutil.which("awk") is None,
                                reason="bash and awk needed")

# iptables: each call logged; DOCKER-USER kept in a file, one `-A` line per rule (absent: no chain, Docker down).
# Every call must wait for the xtables lock (-w 5, first): one that does not is refused, as a held lock would.
_FAKE_IPTABLES = r"""#!/bin/bash
printf 'iptables %s\n' "$*" >> "$FAKE_LOG"
[ "$1 $2" = "-w 5" ] || { echo "iptables: Another app is currently holding the xtables lock." >&2; exit 4; }
shift 2
st="$FAKE_CHAIN"
[ -f "$st" ] || { echo "iptables: No chain/target/match by that name." >&2; exit 1; }
op=$1; shift; [ "$1" = DOCKER-USER ] || exit 2; shift
case "$op" in
  -S) echo "-N DOCKER-USER"; cat "$st";;
  -C) grep -qxF -- "-A DOCKER-USER $*" "$st";;
  -D) line="-A DOCKER-USER $*"; grep -qxF -- "$line" "$st" || exit 1
      awk -v l="$line" '!done && $0 == l { done = 1; next } { print }' "$st" > "$st.t" && mv "$st.t" "$st";;
  -I) [ "$1" = 1 ] || exit 2; shift; { printf '%s\n' "-A DOCKER-USER $*"; cat "$st"; } > "$st.t" && mv "$st.t" "$st";;
  *) exit 2;;
esac
"""

_FAKE_ID = """#!/bin/sh
[ "$1" = -u ] && { echo "${FAKE_UID:-0}"; exit 0; }
exec /usr/bin/id "$@"
"""


class Host:
    """Imladris's root, as notoken.sh sees it: a fake iptables and id first on the PATH, its proof in a tmp dir,
    owned by this test's user (EREGION_NOTOKEN_OWNER) — both overrides read under EREGION_NOTOKEN_TEST=1."""

    def __init__(self, tmp_path: Path, chain: list[str] | None):
        self.bin, self.chain, self.log = tmp_path / "bin", tmp_path / "chain", tmp_path / "calls.log"
        self.proof = tmp_path / "run" / "eregion-notoken-rules"
        self.proof.parent.mkdir()
        self.bin.mkdir()
        for name, text in (("iptables", _FAKE_IPTABLES), ("id", _FAKE_ID)):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        if chain is not None:
            self.chain.write_text("".join(f"{r}\n" for r in chain))
        self.log.write_text("")
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("EREGION_", "FAKE_"))},
                    "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "FAKE_LOG": str(self.log),
                    "FAKE_CHAIN": str(self.chain), "EREGION_NOTOKEN_PROOF": str(self.proof),
                    "EREGION_NOTOKEN_OWNER": str(os.getuid()), "EREGION_NOTOKEN_TEST": "1"}

    def run(self, *args, **extra):
        res = subprocess.run(["bash", str(NOTOKEN), *args], env={**self.env, **extra}, capture_output=True,
                             text=True, timeout=30)
        return res.returncode, res.stdout + res.stderr

    def rules(self) -> list[str]:
        return self.chain.read_text().splitlines()

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines()


# ── notoken.sh apply: the rule first in DOCKER-USER, its proof written ─────────────────────────────


def test_apply_lays_the_rule_first_and_writes_its_proof(tmp_path):
    h = Host(tmp_path, [RETURN])
    code, out = h.run("apply")
    assert code == 0 and "cut from the token point" in out, out
    assert h.rules() == [LINE, RETURN]
    assert h.proof.read_text().splitlines() == ["-N DOCKER-USER", LINE, RETURN]
    assert stat.S_IMODE(h.proof.stat().st_mode) == 0o644
    assert not (h.proof.parent / "eregion-notoken-rules.tmp").exists()
    assert h.run("check") == (0, "")


@pytest.mark.parametrize("chain", [
    ["-A DOCKER-USER -s 172.30.251.0/24 -j ACCEPT", LINE, RETURN],          # another hand's ACCEPT before it
    ["-A DOCKER-USER -j ACCEPT", LINE, RETURN, LINE],                         # and the rule twice, below
    ["-A DOCKER-USER -s 10.0.0.0/8 -j ACCEPT", RETURN],
])
def test_apply_moves_the_rule_above_whatever_stands_before_it(tmp_path, chain):
    """M9721: the rule first, whatever another hand put before it — an ACCEPT for that network let the token
    point answer while a DROP stood below it. It stands once, every other rule kept in its order."""
    h = Host(tmp_path, chain)
    code, out = h.run("apply")
    assert code == 0, out
    others = [r for r in chain if r != LINE]
    assert h.rules() == [LINE, *others]
    assert h.run("check")[0] == 0


def test_apply_on_a_rule_already_first_changes_nothing_but_its_proof(tmp_path):
    h = Host(tmp_path, [LINE, "-A DOCKER-USER -j ACCEPT", LINE, RETURN])
    code, out = h.run("apply")
    assert code == 0, out
    assert h.rules() == [LINE, "-A DOCKER-USER -j ACCEPT", LINE, RETURN]
    assert [c for c in h.calls() if not c.startswith("iptables -w 5 -S")] == []
    assert h.proof.exists()


def test_every_iptables_call_waits_for_the_xtables_lock(tmp_path):
    """M9782 (review r1): Docker holds the xtables lock while it lays its own rules (a compose up) — every call
    waits for it up to 5 s (-w 5), or the pass is lost and the proof ages a minute."""
    h = Host(tmp_path, ["-A DOCKER-USER -j ACCEPT", LINE, RETURN])
    code, out = h.run("apply")
    assert code == 0, out
    calls = h.calls()
    assert {c.split()[3] for c in calls} == {"-S", "-C", "-D", "-I"}
    assert all(c.startswith("iptables -w 5 ") for c in calls), calls


def test_apply_without_the_chain_writes_no_proof(tmp_path):
    """Docker not started: no DOCKER-USER chain — nothing laid, no proof written; the one there ages out."""
    h = Host(tmp_path, None)
    code, out = h.run("apply")
    assert code != 0 and "DOCKER-USER not read" in out, out
    assert not h.proof.exists()


def test_apply_as_anyone_but_root_lays_nothing(tmp_path):
    h = Host(tmp_path, [RETURN])
    code, out = h.run("apply", FAKE_UID="1000")
    assert code != 0 and "run as root" in out, out
    assert h.calls() == [] and h.rules() == [RETURN] and not h.proof.exists()


def test_a_rule_that_does_not_stay_first_is_said_and_no_proof_written(tmp_path):
    """An iptables that takes the insert but keeps another rule first (a reload racing it): refused, said."""
    h = Host(tmp_path, ["-A DOCKER-USER -j ACCEPT", RETURN])
    sneaky = h.bin / "iptables"
    sneaky.write_text(_FAKE_IPTABLES.replace('{ printf \'%s\\n\' "-A DOCKER-USER $*"; cat "$st"; }',
                                             '{ head -n1 "$st"; printf \'%s\\n\' "-A DOCKER-USER $*"; '
                                             'tail -n +2 "$st"; }'))
    code, out = h.run("apply")
    assert code != 0 and "not first in DOCKER-USER" in out, out
    assert not h.proof.exists()


def test_neither_apply_nor_check_takes_another_word(tmp_path):
    h = Host(tmp_path, [RETURN])
    for args in ((), ("remove",), ("apply;id",)):
        code, out = h.run(*args)
        assert code != 0 and "apply or check" in out, out
    assert h.calls() == []


# ── notoken.sh check: root's proof, fresh, the rule first ──────────────────────────────────────────


def _laid(h: Host) -> None:
    assert h.run("apply")[0] == 0


def test_check_without_a_proof_says_the_rule_is_not_laid(tmp_path):
    h = Host(tmp_path, [RETURN])
    code, out = h.run("check")
    assert code != 0 and "no proof of the rule" in out and "make imladris-cd-install" in out, out


def test_check_refuses_a_proof_that_is_a_link(tmp_path):
    h = Host(tmp_path, [RETURN])
    real = tmp_path / "elsewhere"
    real.write_text(f"-N DOCKER-USER\n{LINE}\n")
    h.proof.symlink_to(real)
    code, out = h.run("check")
    assert code != 0 and "no proof of the rule" in out, out


def test_check_refuses_a_proof_that_is_not_roots(tmp_path):
    h = Host(tmp_path, [RETURN])
    _laid(h)
    code, out = h.run("check", EREGION_NOTOKEN_OWNER=str(os.getuid() + 1))
    assert code != 0 and "is not root's" in out, out


def test_check_reads_the_tests_overrides_only_under_their_flag(tmp_path):
    """M9783 (review r1): EREGION_NOTOKEN_PROOF and _OWNER, the tests' overrides, inherited from a shell without
    EREGION_NOTOKEN_TEST=1, never move `check` to a file the VM's user wrote: root's proof in /run is read."""
    h = Host(tmp_path, [RETURN])
    _laid(h)
    assert h.run("check")[0] == 0                                    # under the flag: the test's proof, taken
    code, out = h.run("check", EREGION_NOTOKEN_TEST="")
    assert code != 0, out
    assert str(h.proof) not in out and "/run/eregion-notoken-rules" in out, out


@pytest.mark.parametrize("age, ok", [(170, True), (200, False), (3600, False)])
def test_check_refuses_a_proof_its_timer_no_longer_writes(tmp_path, age, ok):
    """M9722: the timer writes it every 60 s — older than 180 s, the rule is no longer seen (Docker restarted and
    the chain flushed, the timer stopped): refused, whatever it says."""
    h = Host(tmp_path, [RETURN])
    _laid(h)
    then = time.time() - age
    os.utime(h.proof, (then, then))
    code, out = h.run("check")
    assert (code == 0) is ok, out
    if not ok:
        assert "s old (more than 180)" in out and "eregion-notoken.timer" in out


@pytest.mark.parametrize("first", [
    "-A DOCKER-USER -j ACCEPT",
    "-A DOCKER-USER -s 172.30.250.0/24 -d 169.254.169.254/32 -j DROP",        # Orodruin's sandbox, not this one
    "-A DOCKER-USER -s 172.30.251.0/24 -d 169.254.169.254/32 -j RETURN",
    "-A DOCKER-USER -s 172.30.251.0/24 -d 169.254.169.254/32 -j DROP -m comment --comment x",
])
def test_check_refuses_a_proof_whose_first_rule_is_another(tmp_path, first):
    h = Host(tmp_path, [RETURN])
    h.proof.write_text(f"-N DOCKER-USER\n{first}\n{LINE}\n{RETURN}\n")
    code, out = h.run("check")
    assert code != 0 and "is not the cut of 172.30.251.0/24" in out, out


def test_the_rule_names_the_compose_networks_subnet():
    """The subnet the script cuts is the one docker-compose.yml gives `notoken` — and identity_host.sh checks."""
    import yaml
    compose = yaml.safe_load((HOST.parents[1] / "docker-compose.yml").read_text(encoding="utf-8"))
    (subnet,) = [c["subnet"] for c in compose["networks"]["notoken"]["ipam"]["config"]]
    text = NOTOKEN.read_text(encoding="utf-8")
    assert f"SUBNET={subnet}\n" in text and "TOKEN_POINT=169.254.169.254/32\n" in text
    assert f"SUBNET={subnet}\n" in (HOST / "identity_host.sh").read_text(encoding="utf-8")


# ── The units, and their installation ──────────────────────────────────────────────────────────────


def _unit(name: str) -> dict[str, list[str]]:
    """A systemd unit as KEY → values (comments dropped)."""
    out: dict[str, list[str]] = {}
    for line in (CD / name).read_text(encoding="utf-8").splitlines():
        if line.startswith(("#", "[")) or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out.setdefault(k, []).append(v)
    return out


def test_the_service_lays_the_rule_as_root_from_the_root_owned_copy_after_docker():
    s = _unit("eregion-notoken.service")
    assert s["ExecStart"] == ["/usr/local/libexec/eregion-notoken.sh apply"]
    assert s["Type"] == ["oneshot"]
    assert "User" not in s and "Group" not in s                     # root: iptables
    # M9781 (review r1): Requisite=, never Requires= (nor Wants=, BindsTo=): the timer's pass every minute
    # never starts a Docker the operator stopped — the watch would come back with it.
    assert s["After"] == ["docker.service"] and s["Requisite"] == ["docker.service"]
    assert not {"Requires", "Wants", "BindsTo", "Upholds"} & set(s)
    assert s["WantedBy"] == ["multi-user.target"]                    # at the host's start


def test_the_service_runs_root_with_the_firewalls_capabilities_alone():
    """SEC-Ja (#1986, V-29): root for iptables, and nothing more — the firewall's capabilities, the system read-only
    but /run (its proof, iptables' lock), no home, no namespace of its own on the network (the rule is the host's)."""
    s = _unit("eregion-notoken.service")
    assert s["CapabilityBoundingSet"] == ["CAP_NET_ADMIN CAP_NET_RAW"]
    assert s["ProtectSystem"] == ["strict"] and s["ReadWritePaths"] == ["/run"] and s["ProtectHome"] == ["yes"]
    for key in ("NoNewPrivileges", "PrivateTmp", "PrivateDevices", "ProtectKernelTunables", "ProtectKernelModules",
                "ProtectKernelLogs", "ProtectControlGroups", "ProtectClock", "ProtectHostname", "RestrictNamespaces",
                "RestrictRealtime", "RestrictSUIDSGID", "LockPersonality", "MemoryDenyWriteExecute"):
        assert s.get(key) == ["yes"], key
    assert s["SystemCallArchitectures"] == ["native"]
    assert set(s["RestrictAddressFamilies"][0].split()) == {"AF_UNIX", "AF_NETLINK", "AF_INET", "AF_INET6"}
    assert "PrivateNetwork" not in s and "ReadOnlyPaths" not in s
    proof = NOTOKEN.read_text(encoding="utf-8").split("\nPROOF=", 1)[1].split("\n", 1)[0]
    assert proof.startswith("/run/")                                   # what it writes is under ReadWritePaths


def test_the_timer_lays_it_again_every_minute_within_the_proofs_age():
    t = _unit("eregion-notoken.timer")
    assert t == {"OnBootSec": ["15s"], "OnUnitActiveSec": ["60s"], "AccuracySec": ["5s"],
                 "Description": t["Description"], "WantedBy": ["timers.target"]}
    # three passes of the timer fit in the proof's age: one missed pass is never a refusal
    assert 3 * 60 <= int(NOTOKEN.read_text().split("PROOF_MAX_AGE=")[1].split()[0])


def _install_lines() -> list[str]:
    return [ln.strip() for ln in (CD / "install.sh").read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def test_install_lays_the_cut_from_the_root_owned_copy_enabled_at_the_hosts_start():
    """M9723: installed root's (never run from ~/.eregion-cd, which the VM's user writes), the service enabled at
    the host's start, the timer on, the rule laid at once, its proof read — each step stopping the install."""
    lines = _install_lines()

    def at(prefix: str) -> int:
        (i,) = [n for n, ln in enumerate(lines) if ln.startswith(prefix)]
        return i

    steps = [
        at('install -D -o root -g root -m 0755 "$SRC/notoken.sh" "$NOTOKEN"'),
        at('install -o root -g root -m 0644 "$SRC/$unit" "$UNITS/$unit"'),
        at("systemctl enable eregion-notoken.service "),
        at("systemctl enable --now eregion-notoken.timer "),
        at("systemctl start eregion-notoken.service "),
        at('"$NOTOKEN" check '),
    ]
    assert steps == sorted(steps)
    for i in steps[2:]:
        assert "|| die " in lines[i], lines[i]
    assert "NOTOKEN=/usr/local/libexec/eregion-notoken.sh" in lines
    assert "for unit in eregion-notoken.service eregion-notoken.timer; do" in lines


def test_remove_keeps_the_cut_and_says_so():
    text = (CD / "install.sh").read_text(encoding="utf-8")
    remove = text.split('if [ "${1:-}" = "--remove" ]; then')[1].split("\nfi\n")[0]
    assert "eregion-notoken" not in remove.replace("the notoken cut stays (eregion-notoken.service and .timer", "")
    assert "the notoken cut stays" in remove


# ── identity_host.sh watch-check: the watch's checks alone, nothing recreated ─────────────────────


def _watch_check(w, tmp_path, **extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FAKE_", "EREGION_", "HOST_", "IDENTITY_"))}
    env.update({"PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}", "HOME": str(w.h0),
                "FAKE_LOG": str(w.log), "FAKE_H0": str(w.h0), "FAKE_DIR": str(w.fake), **extra})
    res = subprocess.run(["bash", str(HOST / "identity_host.sh"), "watch-check"], cwd=w.h0 / "eregion", env=env,
                         capture_output=True, text=True, timeout=60)
    return res.returncode, res.stdout + res.stderr


@needs_host_tools
def test_watch_check_reads_the_watchs_mounts_and_recreates_nothing(tmp_path):
    w = _world(tmp_path)
    w.certs()
    w.log.write_text("")
    code, out = _watch_check(w, tmp_path)
    assert code == 0, out
    assert w.docker() == ["docker compose config --format json watch"]


@needs_host_tools
def test_watch_check_refuses_a_watch_mount_showing_identitys_key(tmp_path):
    import json
    w = _world(tmp_path)
    w.certs()
    cfg = json.loads((w.fake / "config.json").read_text())
    cfg["services"]["watch"]["volumes"].append({"type": "bind", "source": str(w.h0 / ".eregion"), "target": "/e"})
    (w.fake / "config.json").write_text(json.dumps(cfg))
    code, out = _watch_check(w, tmp_path)
    assert code != 0 and "/e would show identity's key directory" in out, out
    assert not [c for c in w.docker() if " up " in c]


@needs_host_tools
def test_watch_check_refuses_a_key_with_another_name(tmp_path):
    w = _world(tmp_path)
    w.certs()
    ident = w.h0 / ".eregion" / "identity" / "identity.pem"
    reader = w.h0 / ".eregion" / "dir-reader" / "reader.pem"
    reader.unlink()
    os.link(ident, reader)
    code, out = _watch_check(w, tmp_path)
    assert code != 0 and "has another name (a hard link)" in out, out


# ── deploy.sh: the watch's checks first, identity started again by its own gesture ────────────────

_FAKE_IDENTITY_HOST = """#!/bin/bash
# A fake of identity_host.sh in the deployed checkout: each gesture logged, its answer the test's.
echo "identity_host $*" >> "$FAKE_DOCKER_LOG"
case "${1:-}" in
  start) [ -z "${FAKE_START_SAYS:-}" ] || echo "$FAKE_START_SAYS" >&2; exit "${FAKE_START_RC:-0}" ;;
  watch-check) exit "${FAKE_CHECK_RC:-0}" ;;
esac
exit 2
"""

# runs_layout as the deployment calls it: nothing pending, the migration done.
_FAKE_RUNS_LAYOUT = "import sys\nsys.exit(1 if sys.argv[1:2] == ['pending'] else 0)\n"

_DOCKER_PS = """#!/bin/bash
# docker ps answered here (FAKE_RAN: identity's running container; FAKE_RESTORE_RAN: the restore executor's, TOT1);
# every other call to the base fake.
if [ "$1" = ps ]; then
  echo "$*" >> "$FAKE_DOCKER_LOG"
  [ -z "${FAKE_PS_FAIL:-}" ] || exit 1
  case "$*" in
    *service=restore*) [ -z "${FAKE_RESTORE_RAN:-}" ] || echo "$FAKE_RESTORE_RAN" ;;
    *) [ -z "${FAKE_RAN:-}" ] || echo "$FAKE_RAN" ;;
  esac
  exit 0
fi
# TOT1b: compose failing to stop the restore executor (FAKE_RESTORE_STOP_FAIL).
if [ "$*" = "compose --profile restore stop restore" ] && [ -n "${FAKE_RESTORE_STOP_FAIL:-}" ]; then
  echo "$*" >> "$FAKE_DOCKER_LOG"
  exit 1
fi
exec "$(dirname "$0")/docker-base" "$@"
"""


class Deployed:
    """test_host_deploy's `origin` and VM clone, with a fourth commit tagged v0.12.0 that holds identity_host.sh
    (a fake: start and watch-check) and runs_layout (so the runs/ directories are read); a docker that answers
    `ps` for identity's container."""

    def __init__(self, tmp_path):
        self.repo = repo = Repo(tmp_path)
        host = repo.work / "infra" / "glorfindel-host"
        host.mkdir(parents=True)
        (host / "identity_host.sh").write_text(_FAKE_IDENTITY_HOST)
        (repo.work / "eregion_core").mkdir()
        (repo.work / "eregion_core" / "runs_layout.py").write_text(_FAKE_RUNS_LAYOUT)
        _git(repo.work, repo.env, "add", "-A")
        _git(repo.work, repo.env, "commit", "-q", "-m", "c4")
        self.c4 = _git(repo.work, repo.env, "rev-parse", "HEAD")
        _git(repo.work, repo.env, "tag", "v0.12.0", self.c4)
        _git(repo.work, repo.env, "push", "-q", "origin", "main", "--tags")
        bin_dir, self.log, fake = _fake_bin(tmp_path)
        (bin_dir / "docker").rename(bin_dir / "docker-base")
        (bin_dir / "docker").write_text(_DOCKER_PS)
        (bin_dir / "docker").chmod(0o755)
        # TOT1b: never the restore's flag of this shell — compose would prefer it to the host's .env, deploy.sh too.
        self.env = {**{k: v for k, v in repo.env.items() if k != "EREGION_RESTORE_QUEUE"}, **fake,
                    "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
        self.home = Path(repo.env["HOME"])

    def deploy(self, ref="v0.12.0", commit=None, **extra):
        return self.repo.deploy(ref, commit or self.c4, env={**self.env, **extra})

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines()

    def index(self, prefix: str) -> int:
        (i,) = [n for n, c in enumerate(self.calls()) if c.startswith(prefix)]
        return i


UP = "compose --profile bot up -d watch war-room bot"
PS = "ps -q --filter label=com.docker.compose.service=identity --filter status=running"


@pytest.fixture
def deployed(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git needed")
    return Deployed(tmp_path)


def test_the_watch_is_brought_up_only_after_its_checks(deployed):
    """M9725: deploy.sh — by hand or by the CD — runs identity_host.sh watch-check before anything stops or
    starts: the watch's mounts as Compose resolves them, the two key directories apart."""
    res = deployed.deploy()
    assert res.returncode == 0, res.stderr
    assert deployed.index("identity_host watch-check") < deployed.index(PS) < deployed.index(UP)
    assert not any(c.startswith("identity_host start") for c in deployed.calls())   # identity was not running


def test_a_watch_check_that_refuses_starts_nothing(deployed):
    res = deployed.deploy(FAKE_CHECK_RC="1", FAKE_RAN="abc123")
    assert res.returncode != 0 and "the watch's mounts are not the ones checked: nothing started" in res.stderr
    calls = deployed.calls()
    assert not any(c.startswith(("compose", "identity_host start", "stop")) for c in calls), calls


def test_identity_running_before_is_started_again_by_its_own_gesture_after_the_watch(deployed):
    """M9726: identity ran on the image just replaced — started again on the new one by identity_host.sh start
    (its mounts, its key, the host's rule, the probe), after the watch is up; never left on the old image."""
    res = deployed.deploy(FAKE_RAN="abc123")
    assert res.returncode == 0, res.stderr
    assert deployed.index(UP) < deployed.index("identity_host start")


def test_identity_refused_at_its_start_stays_stopped_and_the_deployment_goes_on(deployed):
    """Each line of the refused gesture marked « ⚠ (identity_host.sh start) » — the CD copies them to its journal
    — then the line that says it, « ⚠ identity… », which the CD sends to #deploy as well."""
    says = "✗ the probe said no: nothing started."
    res = deployed.deploy(FAKE_RAN="abc123", FAKE_START_RC="1", FAKE_START_SAYS=says)
    assert res.returncode == 0, res.stderr
    lines = res.stderr.splitlines()
    (said,) = [ln for ln in lines if ln.startswith("⚠ identity ")]
    assert "identity ran before the deployment and was not started again" in said
    assert lines.index(f"⚠ (identity_host.sh start) {says}") < lines.index(said)
    assert "deployed: v0.12.0" in res.stdout


_REAL_START = """#!/bin/bash
# IDS1: watch-check passes; start is the real identity_host.sh, run in the world of test_identity_place (its fake
# docker, ssh, sleep and host rule; Imladris's home).
case "${{1:-}}" in
  watch-check) exit 0 ;;
  start) exec env {env} bash {script} start ;;
esac
exit 2
"""


@needs_host_tools
@pytest.mark.parametrize("fake, said", [
    ({"FAKE_DIES_AFTER": "2"}, "identity started, then stopped"),
    ({"FAKE_LOGS": "token point 169.254.169.254: silent — no answer within 3 s"}, "did not say it started within"),
    ({}, None),
], ids=["exits-after-its-probes", "silent", "said-it-started"])
def test_deploy_says_the_refusal_of_the_real_start(deployed, tmp_path, fake, said):
    """IDS1 (#1661), point 5: the real identity_host.sh start behind deploy.sh's identity_again (unchanged) — an
    executor that exits after its probes, or never says it started, is a refusal: each of its lines marked
    « ⚠ (identity_host.sh start) », its last ones among them, then « ⚠ identity ran before… », which the CD
    sends to #deploy; one that said it started, its ✓ unmarked, no « ⚠ »."""
    import shlex
    w = _world(tmp_path / "place")
    w.certs()
    env = {"HOME": w.h0, "PATH": f"{tmp_path / 'place' / 'bin'}{os.pathsep}{os.environ['PATH']}",
           "FAKE_LOG": w.log, "FAKE_DIR": w.fake, "FAKE_H0": w.h0, "FAKE_CID": CID,
           "EREGION_NOTOKEN_SH": w.fake / "notoken", "EREGION_NOTOKEN_TEST": "1", **fake}
    repo = deployed.repo
    (repo.work / "infra" / "glorfindel-host" / "identity_host.sh").write_text(_REAL_START.format(
        env=" ".join(shlex.quote(f"{k}={v}") for k, v in env.items()), script=shlex.quote(str(HOST / "identity_host.sh"))))
    _git(repo.work, repo.env, "commit", "-q", "-am", "c5")
    c5 = _git(repo.work, repo.env, "rev-parse", "HEAD")
    _git(repo.work, repo.env, "tag", "v0.12.1", c5)
    _git(repo.work, repo.env, "push", "-q", "origin", "main", "--tags")
    res = deployed.deploy("v0.12.1", c5, FAKE_RAN="abc123")
    assert res.returncode == 0 and "deployed: v0.12.1" in res.stdout, res.stderr
    lines = res.stderr.splitlines()
    warned = [ln for ln in lines if ln.startswith("⚠ identity ")]
    if said is None:
        assert any(ln.startswith("  ✓ identity runs") for ln in lines), res.stderr
        assert warned == [] and not [ln for ln in lines if ln.startswith("⚠ (identity_host.sh start)")]
        assert w.state() == "running"
        return
    (warn,) = warned
    assert "identity ran before the deployment and was not started again" in warn
    marked = [ln for ln in lines if ln.startswith("⚠ (identity_host.sh start) ")]
    assert any(said in ln for ln in marked) and lines.index(marked[-1]) < lines.index(warn), res.stderr
    assert any("identity's last lines" in ln for ln in marked)
    assert not [ln for ln in lines if "✓ identity" in ln]
    assert w.state() == "absent"


def test_identity_started_again_says_its_gesture_unmarked(deployed):
    res = deployed.deploy(FAKE_RAN="abc123", FAKE_START_SAYS="  ✓ identity runs")
    assert res.returncode == 0, res.stderr
    assert "  ✓ identity runs" in res.stderr.splitlines()
    assert not [ln for ln in res.stderr.splitlines() if "identity" in ln and ln.startswith("⚠")]


def test_a_failed_listing_is_said_and_starts_no_identity(deployed):
    """Review r1: docker ps failed — identity is neither stopped nor started: its state is said unknown, with what
    reads it and the gesture that starts it, never « not started again » (it may still run, on the image before)."""
    res = deployed.deploy(FAKE_PS_FAIL="1", FAKE_RAN="abc123")
    assert res.returncode == 0, res.stderr
    (said,) = [ln for ln in res.stderr.splitlines() if "identity's state is not known" in ln]
    assert said.startswith("⚠ identity")                            # the CD sends it to #deploy
    assert "docker ps --filter label=com.docker.compose.service=identity" in said
    assert "make imladris-identity-start" in said and "not started again" not in said
    assert not any(c.startswith("identity_host start") for c in deployed.calls())


def test_a_release_without_identitys_gesture_stops_identity(deployed):
    """A release from before IR1ci (v0.2.0: no identity_host.sh) — its compose knows no identity: identity is
    stopped, said, rather than left running on an image that is no longer the one deployed."""
    c1 = deployed.repo.commits[0]
    res = deployed.deploy("v0.2.0", c1, FAKE_RAN="abc123")
    assert res.returncode == 0, res.stderr
    assert "stop abc123" in deployed.calls()
    assert "this release has no gesture to start it again: stopped" in res.stderr
    assert not any(c.startswith("identity_host") for c in deployed.calls())


def test_the_readers_directory_is_made_by_the_operator_0700(deployed):
    res = deployed.deploy()
    assert res.returncode == 0, res.stderr
    d = deployed.home / ".eregion" / "dir-reader"
    assert d.is_dir() and stat.S_IMODE(d.stat().st_mode) == 0o700 and d.stat().st_uid == os.getuid()


def test_runs_identity_as_a_link_starts_nothing(deployed, tmp_path):
    runs = deployed.repo.vm / "runs"
    runs.mkdir()
    (tmp_path / "elsewhere").mkdir()
    (runs / "identity").symlink_to(tmp_path / "elsewhere")
    res = deployed.deploy()
    assert res.returncode != 0 and "runs/identity is not a directory (a symlink?)" in res.stderr, res.stderr
    assert not any(c.startswith("compose") for c in deployed.calls())


# ── deploy.sh: the restore executor (TOT1, #685), on notoken, the host's rule seen first ─────────────────────

RESTORE_UP = "compose --profile restore up -d --no-deps restore"
RESTORE_STOP = "compose --profile restore stop restore"


def _with_restore(deployed, tmp_path, rc="0", flag="EREGION_RESTORE_QUEUE=1\n"):
    """A release v0.13.0 whose compose holds the restore executor; the host's rule's proof a fake that answers
    ``rc`` (EREGION_NOTOKEN_TEST=1 only); the host's .env (host.env, make imladris-push) holding ``flag``."""
    repo = deployed.repo
    (repo.vm / ".env").write_text(f"EREGION_ACTION_QUEUE=1\n{flag}")
    (repo.work / "docker-compose.yml").write_text("services:\n  restore:\n    image: eregion-glorfindel\n")
    _git(repo.work, repo.env, "add", "-A")
    _git(repo.work, repo.env, "commit", "-q", "-m", "c-restore")
    c = _git(repo.work, repo.env, "rev-parse", "HEAD")
    _git(repo.work, repo.env, "tag", "v0.13.0", c)
    _git(repo.work, repo.env, "push", "-q", "origin", "main", "--tags")
    fake = tmp_path / "notoken"
    fake.write_text(f'#!/bin/bash\necho "notoken $*" >> "$FAKE_DOCKER_LOG"\nexit {rc}\n')
    fake.chmod(0o755)
    return c, {"EREGION_NOTOKEN_TEST": "1", "EREGION_NOTOKEN_SH": str(fake)}


def test_the_restore_executor_running_before_is_started_again_on_notoken_after_the_rule_is_seen(deployed,
                                                                                                   tmp_path):
    """It ran on the image just replaced — started again on the new one, after the watch, the host's rule
    seen laid first (its proof), its key's directory made 0700 by the operator; not running, never started."""
    c, env = _with_restore(deployed, tmp_path)
    res = deployed.deploy("v0.13.0", c, **env)
    assert res.returncode == 0, res.stderr
    assert RESTORE_UP not in deployed.calls() and "notoken check" not in deployed.calls()
    res = deployed.deploy("v0.13.0", c, FAKE_RESTORE_RAN="def456", **env)
    assert res.returncode == 0, res.stderr
    calls = deployed.calls()
    assert len(calls) - 1 - calls[::-1].index(UP) < calls.index("notoken check") < calls.index(RESTORE_UP)
    d = deployed.home / ".eregion" / "restore-executor"
    assert d.is_dir() and stat.S_IMODE(d.stat().st_mode) == 0o700
    assert not [ln for ln in res.stderr.splitlines() if ln.startswith("⚠ restore")]


def test_the_restore_executor_without_the_hosts_rule_stays_stopped_and_the_deployment_goes_on(deployed, tmp_path):
    c, env = _with_restore(deployed, tmp_path, rc="1")
    res = deployed.deploy("v0.13.0", c, FAKE_RESTORE_RAN="def456", **env)
    assert res.returncode == 0 and "deployed: v0.13.0" in res.stdout, res.stderr
    assert RESTORE_UP not in deployed.calls() and "stop def456" in deployed.calls()
    assert "not seen laid" in res.stderr and "restore ran before the deployment and was not started again" in res.stderr


def test_imladris_restore_start_refuses_without_the_hosts_rule_and_starts_with_it(deployed, tmp_path):
    """make imladris-restore-start (deploy.sh --restore-start): the rule's proof first — refused, nothing
    started; seen, the profile started."""
    c, env = _with_restore(deployed, tmp_path, rc="1")
    assert deployed.deploy("v0.13.0", c, **env).returncode == 0
    res = deployed.repo.deploy("--restore-start", env={**deployed.env, **env})
    assert res.returncode != 0 and "the restore executor is not started" in res.stderr, res.stderr
    assert RESTORE_UP not in deployed.calls()
    (tmp_path / "notoken").write_text('#!/bin/bash\necho "notoken $*" >> "$FAKE_DOCKER_LOG"\nexit 0\n')
    res = deployed.repo.deploy("--restore-start", env={**deployed.env, **env})
    assert res.returncode == 0 and "the restore executor runs" in res.stdout, res.stderr
    assert RESTORE_UP in deployed.calls()


@pytest.mark.parametrize("flag", ["", "EREGION_RESTORE_QUEUE=\n", "EREGION_RESTORE_QUEUE=0\n",
                                  "EREGION_RESTORE_QUEUE=1\nEREGION_RESTORE_QUEUE=\n", "# EREGION_RESTORE_QUEUE=1\n"])
def test_its_flag_off_the_restore_executor_is_stopped_at_a_deployment_never_started(deployed, tmp_path, flag):
    """TOT1 r1: off by default — the host's .env without EREGION_RESTORE_QUEUE=1 (its last line): the executor,
    running or not (a container looping on its refusal is not "running"), stopped; never started, its rule not even
    read; said when it ran. M1850, M1852."""
    c, env = _with_restore(deployed, tmp_path, flag=flag)
    res = deployed.deploy("v0.13.0", c, FAKE_RESTORE_RAN="def456", **env)
    assert res.returncode == 0 and "deployed: v0.13.0" in res.stdout, res.stderr
    calls = deployed.calls()
    assert RESTORE_UP not in calls and "notoken check" not in calls and RESTORE_STOP in calls
    assert "EREGION_RESTORE_QUEUE is not 1" in res.stderr and "it is stopped, not started again" in res.stderr
    deployed.log.write_text("")
    res = deployed.deploy("v0.13.0", c, **env)
    assert res.returncode == 0, res.stderr
    assert RESTORE_STOP in deployed.calls() and RESTORE_UP not in deployed.calls()
    assert not [ln for ln in res.stderr.splitlines() if ln.startswith("⚠ restore")]


@pytest.mark.parametrize("flag", ['EREGION_RESTORE_QUEUE="1"\n', "EREGION_RESTORE_QUEUE=1 # TOT1\r\n",
                                  "EREGION_RESTORE_QUEUE=\nEREGION_RESTORE_QUEUE=1\n"])
def test_its_flag_read_as_compose_reads_it(deployed, tmp_path, flag):
    """Quoted, an inline comment, a CRLF line, its last line: on — started again as before."""
    c, env = _with_restore(deployed, tmp_path, flag=flag)
    res = deployed.deploy("v0.13.0", c, FAKE_RESTORE_RAN="def456", **env)
    assert res.returncode == 0, res.stderr
    assert RESTORE_UP in deployed.calls() and RESTORE_STOP not in deployed.calls()


def test_imladris_restore_start_with_its_flag_off_stops_it_and_says_so(deployed, tmp_path):
    """make imladris-restore-start reads the flag the push laid: off, the executor stopped — the gesture that
    turns it off — never started, its rule never read. M1850."""
    c, env = _with_restore(deployed, tmp_path, flag="EREGION_RESTORE_QUEUE=\n")
    assert deployed.deploy("v0.13.0", c, **env).returncode == 0
    deployed.log.write_text("")
    res = deployed.repo.deploy("--restore-start", env={**deployed.env, **env})
    assert res.returncode == 0 and "the restore executor is stopped: its flag is off" in res.stdout, res.stderr
    assert "EREGION_RESTORE_QUEUE is not 1" in res.stderr
    assert deployed.calls() == [RESTORE_STOP]


def test_the_hosts_rule_never_comes_from_an_inherited_variable(deployed, tmp_path):
    """EREGION_NOTOKEN_SH without the tests' own flag: never run — the root-owned copy is read (absent here)."""
    c, env = _with_restore(deployed, tmp_path)
    res = deployed.deploy("v0.13.0", c, FAKE_RESTORE_RAN="def456", EREGION_NOTOKEN_SH=env["EREGION_NOTOKEN_SH"])
    assert res.returncode == 0, res.stderr
    assert "notoken check" not in deployed.calls() and RESTORE_UP not in deployed.calls()
    assert "is not installed (/usr/local/libexec/eregion-notoken.sh)" in res.stderr


def test_compose_failing_to_stop_it_flag_off_stops_its_container_by_id(deployed, tmp_path):
    """TOT1b: its flag off and compose failing to stop the executor while it ran — `docker stop` sent to its
    container, as when its start is refused, and said; never left running, said stopped but not stopped."""
    c, env = _with_restore(deployed, tmp_path, flag="EREGION_RESTORE_QUEUE=\n")
    res = deployed.deploy("v0.13.0", c, FAKE_RESTORE_RAN="def456", FAKE_RESTORE_STOP_FAIL="1", **env)
    assert res.returncode == 0 and "deployed: v0.13.0" in res.stdout, res.stderr
    calls = deployed.calls()
    assert RESTORE_STOP in calls and "stop def456" in calls and RESTORE_UP not in calls
    assert calls.index(RESTORE_STOP) < calls.index("stop def456")
    assert "compose did not stop the restore executor" in res.stderr
    assert "docker stop was sent to its container" in res.stderr
    # Not running before: nothing to stop by its id — compose's failure said, nothing else.
    deployed.log.write_text("")
    res = deployed.deploy("v0.13.0", c, FAKE_RESTORE_STOP_FAIL="1", **env)
    assert res.returncode == 0, res.stderr
    assert not [x for x in deployed.calls() if x.startswith("stop ")]
    assert "compose did not stop the restore executor" in res.stderr and "docker stop was sent" not in res.stderr


# ── TOT1b: the flag read as compose reads it ───────────────────────────────────────────────────────────────────
# Measured on 06/12 with Docker Compose v5.5.1, `docker compose config --format json`, a service receiving
# `EREGION_RESTORE_QUEUE: ${EREGION_RESTORE_QUEUE:-}` as docker-compose.yml passes it, the variable unset in the
# shell, each .env below → the value compose hands the service (None: compose refuses the whole file):
#
#   KEY=1 → '1'               KEY="1" → '1'             KEY='1' → '1'               KEY=" 1" → ' 1'
#   KEY="1 " → '1 '           KEY=' 1' → ' 1'           KEY=1" → '1"'               KEY=1' → "1'"
#   KEY="1 → refused          KEY=1 # c → '1'           KEY=1#c → '1#c'             KEY=1\t# c → '1\t# c'
#   KEY=1\t #c → '1'          KEY=1 # → '1'             KEY="1" # c → '1'           KEY="1"#c → '1'
#   KEY='1' x → '1'           KEY="1"  x → '1'          ␠␠KEY=1 → '1'               \tKEY=1 → '1'
#   export KEY=1 → '1'        export␠␠KEY=1 → '1'       ␠␠export KEY=1 → '1'        export\tKEY=1 → '1'
#   KEY =1 → '1'              KEY\t=1 → '1'             KEY= 1 → '1'                KEY =  "1" → '1'
#   KEY=1␠␠ → '1'             KEY=1\t → '1'             KEY=1\r\n → '1'             KEY="1"\r\n → '1'
#   KEY=1 # c\r\n → '1'       KEY=1 \r\n → '1'          KEY=1\r1 → '1\r1'           KEY=1\rKEY= → '1\rKEY='
#   KEY=1 then KEY= → ''      KEY= then KEY=1 → '1'     KEY=1 then ␠␠KEY= → ''      KEY= then ␠␠KEY=1 → '1'
#   KEY=1 then export KEY=0 → '0'                       KEY=1 then KEY (no =) → '1' KEY=1 then export KEY → '1'
#   KEY=1 then ␠␠# KEY= → '1' # KEY=1 → ''              KEY=01 → '01'               KEY=0 → '0'
#   KEY=1\u00a0 → '1'         KEY=\u00a01 → '1'         \u00a0KEY=1 → '1'           KEY=\u30001 → '\u30001'
#   KEY=1\v → '1'             \vKEY=1 → '1'             KEY=1\f → '1'               BOM KEY=1 → '1'
#   X=1, KEY=${X} → '1'       X=1, KEY=$X → '1'         X=1, KEY='$X' → '$X'        KEY (no =) → ''
#   KEY: 1 → '1'              KEY:1 → '1'               KEY=1 (no newline) → '1'    KEY="1\n" → '1\n'
#   KEY=1\ → '1\'             KEY='1\' → refused        KEY= → ''                   KEY='' → ''
#   KEY="" → ''               KEY=   # note → '# note'
#   KEY=1 then \u3000KEY=0 → '0'   KEY=1 then \u00a0KEY=0 → '0'   KEY=1 then \u0085KEY=0 → '0'   \u3000KEY=1 → '1'
#   KEY=1 then KEY\u00a0=0 → '0'   KEY=1 then KEY\u00a0:0 → '0'   KEY=1 then \u3000KEY=1 → '1'   KEY=1\r\r\n → '1'
#   KEY=1 then FOO=KEY=0 → '1'     KEY=1 then FOO=x KEY=0 → '1'   KEY=1 then FOO=bar # KEY=0 → '1'
#   KEY=1 then FOO='KEY=0' → '1'   KEY=1 then \u00a0# KEY=0 → '1' KEY=1 then X_KEY=0 → '1'     KEY=1 then KEYx=0 → '1'
#   KEY=1 # café → '1'
#   KEY=1 then FOO="x" KEY=0 → '0'           KEY=1 then FOO='x' KEY=0 → '0'        KEY=1 then FOO="x"\tKEY=0 → '0'
#   KEY=1 then FOO="x"KEY=0 → '0'            KEY=1 then FOO="x" KEY=0 # c → '0'    KEY=1 then FOO="x" BAR="y" KEY=0 → '0'
#   KEY=1 then FOO="x" KEY:0 → '0'           KEY=1 then FOO="x" KEY= → ''          KEY=1 then FOO="x" export KEY=0 → '0'
#   FOO="x" KEY=1 → '1'                      FOO="x" KEY="1" → '1'                 KEY=1 then FOO="x"#c KEY=0 → '1'
#   KEY=1 then FOO="x" BAR=y KEY=0 → '1'     KEY=1 then FOO=x\tKEY=0 → '1'         KEY="1"#c KEY=0 → '1'
#   KEY=1 #c KEY=0 → '1'                     KEY='1' # KEY=0 → '1'
#   KEY=1 then ␠# KEY=0, \t# KEY=0, \v# KEY=0, \f# KEY=0, \r# KEY=0, #KEY=0, \u3000# KEY=0 → '1' (comment lines)
#   KEY=1 then FOO="a / KEY=0" (a value quoted over two lines) → '1'      FOO="a / KEY=1 / " → ''
#   the shell's variable first, even empty: 0 with KEY=1 → '0'; "" with KEY=1 → ''; 1 with KEY= → '1'.
#
# deploy.sh (restore_flag) keeps the last line that is no comment line (« # » after ASCII blanks) and names the flag
# anywhere — its name, not inside a longer name, then `=` or `:` (TOT1b r2): wider than compose, on the safe side, so
# that a name after another variable's closing quote (`FOO="x" KEY=0`, which compose reads as setting it) is never
# missed. It says on only where that line is `=1` in a form compose reads alike — never on where compose hands
# anything else; any other line that names it is off, and host_env.py --check refuses it before the push, even where
# compose does not read it as the flag (`FOO=x KEY=0`). Each row: (.env, compose's value, deploy.sh on, --check
# refuses). Not in the table: a line inside a value quoted over several lines (below, its own test).
K = "EREGION_RESTORE_QUEUE"
FLAG_READINGS = [
    (f"{K}=1\n", "1", True, False),
    (f'{K}="1"\n', "1", True, False),
    (f"{K}='1'\n", "1", True, False),
    (f'{K}=" 1"\n', " 1", False, True),
    (f'{K}="1 "\n', "1 ", False, True),
    (f"{K}=' 1'\n", " 1", False, True),
    (f'{K}=1"\n', '1"', False, True),
    (f"{K}=1'\n", "1'", False, True),
    (f'{K}="1\n', None, False, True),
    (f"{K}=1 # c\n", "1", True, False),
    (f"{K}=1#c\n", "1#c", False, True),
    (f"{K}=1\t# c\n", "1\t# c", False, True),
    (f"{K}=1\t #c\n", "1", True, False),
    (f"{K}=1 #\n", "1", True, False),
    (f'{K}="1" # c\n', "1", True, False),
    (f'{K}="1"#c\n', "1", True, False),
    (f"{K}='1' x\n", "1", False, True),
    (f'{K}="1"  x\n', "1", False, True),
    (f"  {K}=1\n", "1", True, False),
    (f"\t{K}=1\n", "1", True, False),
    (f"export {K}=1\n", "1", True, False),
    (f"export  {K}=1\n", "1", True, False),
    (f"  export {K}=1\n", "1", True, False),
    (f"export\t{K}=1\n", "1", True, False),
    (f"{K} =1\n", "1", True, False),
    (f"{K}\t=1\n", "1", True, False),
    (f"{K}= 1\n", "1", True, False),
    (f'{K} =  "1"\n', "1", True, False),
    (f"{K}=1  \n", "1", True, False),
    (f"{K}=1\t\n", "1", True, False),
    (f"{K}=1\r\n", "1", True, False),
    (f'{K}="1"\r\n', "1", True, False),
    (f"{K}=1 # c\r\n", "1", True, False),
    (f"{K}=1 \r\n", "1", True, False),
    (f"{K}=1\r1\n", "1\r1", False, True),
    (f"{K}=1\r{K}=\n", f"1\r{K}=", False, True),
    (f"{K}=1\n{K}=\n", "", False, False),
    (f"{K}=\n{K}=1\n", "1", True, False),
    (f"{K}=1\n  {K}=\n", "", False, False),
    (f"{K}=\n  {K}=1\n", "1", True, False),
    (f"{K}=1\nexport {K}=0\n", "0", False, True),
    (f"{K}=1\n{K}\n", "1", True, False),
    (f"{K}=1\nexport {K}\n", "1", True, False),
    (f"{K}=1\n  # {K}=\n", "1", True, False),
    (f"# {K}=1\n", "", False, False),
    (f"{K}=01\n", "01", False, True),
    (f"{K}=0\n", "0", False, True),
    (f"{K}=1\u00a0\n", "1", False, True),
    (f"{K}=\u00a01\n", "1", False, True),
    (f"\u00a0{K}=1\n", "1", False, True),
    (f"{K}=\u30001\n", "\u30001", False, True),
    (f"{K}=1\v\n", "1", False, True),
    (f"\v{K}=1\n", "1", False, True),
    (f"{K}=1\f\n", "1", False, True),
    (f"\ufeff{K}=1\n", "1", False, True),
    (f"X=1\n{K}=${{X}}\n", "1", False, True),
    (f"X=1\n{K}=$X\n", "1", False, True),
    (f"X=1\n{K}='$X'\n", "$X", False, True),
    (f"{K}\n", "", False, False),
    ("FOO=1\n", "", False, False),
    ("# x\n", "", False, False),
    (f"{K}: 1\n", "1", False, True),
    (f"{K}:1\n", "1", False, True),
    (f"{K}=1", "1", True, False),
    (f'{K}="1\\n"\n', "1\n", False, True),
    (f"{K}=1\\\n", "1\\", False, True),
    (f"{K}='1\\'\n", None, False, True),
    (f"{K}=\n", "", False, False),
    (f"{K}=''\n", "", False, False),
    (f'{K}=""\n', "", False, False),
    (f"{K}=   # note\n", "# note", False, True),
    # TOT1b r1: a later line whose name stands after a blank beyond ASCII, or before one — compose reads it, so
    # does deploy.sh (off) and --check refuses it; a name inside another line's value or comment, or in a longer
    # name, is not the flag for compose, nor for deploy.sh.
    (f"{K}=1\n\u3000{K}=0\n", "0", False, True),
    (f"{K}=1\n\u00a0{K}=0\n", "0", False, True),
    (f"{K}=1\n\u0085{K}=0\n", "0", False, True),
    (f"{K}=1\n{K}\u00a0=0\n", "0", False, True),
    (f"{K}=1\n{K}\u00a0:0\n", "0", False, True),
    (f"{K}=1\n\u3000{K}=1\n", "1", False, True),
    (f"\u3000{K}=1\n", "1", False, True),
    # TOT1b r2: a name inside another line's value or comment, or after a blank beyond ASCII before « # », is not the
    # flag for compose — read wider by deploy.sh (off) and refused by --check, the safe side.
    (f"{K}=1\nFOO={K}=0\n", "1", False, True),
    (f"{K}=1\nFOO=x {K}=0\n", "1", False, True),
    (f"{K}=1\nFOO=bar # {K}=0\n", "1", False, True),
    (f"{K}=1\nFOO='{K}=0'\n", "1", False, True),
    (f"{K}=1\n\u00a0# {K}=0\n", "1", False, True),
    (f"{K}=1\n\u3000# {K}=0\n", "1", False, True),
    (f'{K}=1\nFOO="x"#c {K}=0\n', "1", False, True),
    (f'{K}=1\nFOO="x" BAR=y {K}=0\n', "1", False, True),
    (f"{K}=1\nFOO=x\t{K}=0\n", "1", False, True),
    (f"{K}=1\nX_{K}=0\n", "1", True, False),
    (f"{K}=1\n{K}x=0\n", "1", True, False),
    (f"{K}=1 # café\n", "1", True, False),
    # TOT1b r2: compose reads a new assignment after another variable's closing quote — deploy.sh off, --check
    # refuses, whatever it sets; a comment line after ASCII blanks is skipped by all three.
    (f'{K}=1\nFOO="x" {K}=0\n', "0", False, True),
    (f"{K}=1\nFOO='x' {K}=0\n", "0", False, True),
    (f'{K}=1\nFOO="x"\t{K}=0\n', "0", False, True),
    (f'{K}=1\nFOO="x"{K}=0\n', "0", False, True),
    (f'{K}=1\nFOO="x" {K}=0 # c\n', "0", False, True),
    (f'{K}=1\nFOO="x" BAR="y" {K}=0\n', "0", False, True),
    (f'{K}=1\nFOO="x" {K}:0\n', "0", False, True),
    (f'{K}=1\nFOO="x" {K}=\n', "", False, True),
    (f'{K}=1\nFOO="x" export {K}=0\n', "0", False, True),
    (f'FOO="x" {K}=1\n', "1", False, True),
    (f'FOO="x" {K}="1"\n', "1", False, True),
    (f'{K}="1"#c {K}=0\n', "1", True, False),
    (f"{K}=1 #c {K}=0\n", "1", True, False),
    (f"{K}='1' # {K}=0\n", "1", True, False),
    (f"{K}=1\n # {K}=0\n", "1", True, False),
    (f"{K}=1\n\t# {K}=0\n", "1", True, False),
    (f"{K}=1\n\v# {K}=0\n", "1", True, False),
    (f"{K}=1\n\f# {K}=0\n", "1", True, False),
    (f"{K}=1\n\r# {K}=0\n", "1", True, False),
    (f"{K}=1\n#{K}=0\n", "1", True, False),
    (f"{K}=1\r\r\n", "1", False, True),
    ("", "", False, False),
]


def _restore_flag_script() -> str:
    """deploy.sh's RESTORE_ON and restore_flag, as written there, run alone: « on » or « off »."""
    text = (HOST / "deploy.sh").read_text(encoding="utf-8")
    on = next(line for line in text.splitlines() if line.startswith("RESTORE_ON="))
    start = text.index("restore_flag() {\n")
    body = text[start:text.index("\n}\n", start) + 3]
    return f"set -euo pipefail\n{on}\n{body}if restore_flag; then echo on; else echo off; fi\n"


def _deploy_reads(tmp_path, dotenv: str | None, shell: str | None = None) -> bool:
    """deploy.sh's reading of the flag, in a directory of its own holding ``dotenv`` (None: no .env), the shell's
    variable ``shell`` (None: unset)."""
    d = Path(tempfile.mkdtemp(dir=tmp_path))
    if dotenv is not None:
        (d / ".env").write_bytes(dotenv.encode("utf-8"))
    env = {k: v for k, v in os.environ.items() if k != K}
    if shell is not None:
        env[K] = shell
    res = subprocess.run(["bash", "-c", _restore_flag_script()], cwd=d, env=env, capture_output=True, text=True,
                         timeout=30)
    assert res.returncode == 0 and res.stdout.strip() in ("on", "off"), res.stderr
    return res.stdout.strip() == "on"


def _host_env_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location("host_env_tot1b", HOST / "host_env.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize(("dotenv", "compose", "on", "refused"), FLAG_READINGS, ids=[repr(r[0]) for r in FLAG_READINGS])
def test_the_flag_is_on_only_where_compose_hands_exactly_1(tmp_path, dotenv, compose, on, refused):
    """TOT1b: deploy.sh on only where the last uncommented line naming the flag is `=1` in a form compose reads
    alike, never where compose hands another value; any other line naming it refused by --check before the push —
    the measured table above. M1847, M1848."""
    assert _deploy_reads(tmp_path, dotenv) is on
    assert bool(_host_env_mod().restore_flag_problems(dotenv)) is refused
    assert not on or compose == "1"                                  # never on where compose hands another value
    assert on or refused or compose != "1"                           # off where compose hands « 1 »: refused


def test_the_flag_of_the_shell_comes_first_as_compose_takes_it(tmp_path):
    """Measured: compose prefers the shell's variable to .env, even empty — deploy.sh reads it so."""
    assert _deploy_reads(tmp_path, f"{K}=1\n", shell="0") is False
    assert _deploy_reads(tmp_path, f"{K}=1\n", shell="") is False
    assert _deploy_reads(tmp_path, f"{K}=\n", shell="1") is True
    assert _deploy_reads(tmp_path, None, shell="1") is True
    assert _deploy_reads(tmp_path, None) is False                    # no .env, nothing in the shell: off


def test_check_refuses_a_flag_line_deploy_reads_otherwise_and_names_its_lines_never_its_value(tmp_path):
    """host_env.py --check: the lines named, the gesture said, the value never; an alike file passes."""
    path = tmp_path / "host.env"
    base = "EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n"
    path.write_text(base + f"{K}=1\n{K}: 7zq\nexport {K}=1#zq\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        _host_env_mod().check(str(path))
    said = str(e.value)
    assert f"{K} on line 5, 6 is neither" in said and f"write {K}=1 (on) or {K}= (off)" in said
    assert "7zq" not in said and "1#zq" not in said
    assert "Allumer le restore depuis un bouton (TOT1)" in said
    path.write_text(base + f'export {K}="1" # TOT1\r\n', encoding="utf-8")
    assert _host_env_mod().check(str(path)) == 0


@pytest.mark.parametrize("line", [f"{K}=1\r\r\n", f"{K}=1\r1\n", f"{K}=1\r{K}=\n"],
                         ids=["two CR", "CR inside", "CR then KEY="])
def test_check_cuts_host_env_at_newlines_only_as_compose_does(tmp_path, line):
    """TOT1b r1: check() itself reads host.env cut at « \\n » only, as compose cuts it — a flag line holding a CR
    refused (deploy.sh keeps it off), never split into lines that pass; a CRLF host.env still passes. M1858."""
    path = tmp_path / "host.env"
    base = "EREGION_CONSOLE_TOKEN=fake-token\r\nEREGION_ACTION_QUEUE=0\r\nANTHROPIC_API_KEY=fake-key\r\n"
    path.write_bytes((base + line).encode("utf-8"))
    with pytest.raises(SystemExit) as e:
        _host_env_mod().check(str(path))
    assert f"{K} on line 4 is neither" in str(e.value)
    path.write_bytes((base + f"{K}=1\r\n").encode("utf-8"))
    assert _host_env_mod().check(str(path)) == 0


@pytest.mark.parametrize(("dotenv", "compose", "on"), [
    (f'{K}=1\nFOO="a\n{K}=0"\n', "1", False),
    (f"{K}=1\nFOO='a\n{K}=0'\n", "1", False),
    (f'FOO="a\n{K}=1\n"\n', "", True),
    (f"FOO='a\n{K}=1\n'\n", "", True),
], ids=["double, 0 inside", "single, 0 inside", "double, 1 inside", "single, 1 inside"])
def test_a_quote_left_open_at_the_start_of_a_value_is_refused_by_check(tmp_path, dotenv, compose, on):
    """TOT1b, a known limit older than the lot: a line inside a value quoted over several lines is part of that value
    for compose (measured, the table above), a line of its own for deploy.sh — `KEY=1` there said on where compose hands
    an empty value. check() refuses a quote left open at the start of the value of a `KEY="…` or `KEY='…` line (the four
    cases here). It does not see one opened by the form `KEY: "…`, or by a second assignment after a value already
    closed (`FOO="x" BAR="…`): there the executor, which requires « 1 », refuses to start — not a breach."""
    assert _deploy_reads(tmp_path, dotenv) is on
    assert not on or compose != "1"                                  # the limit, as measured
    path = tmp_path / "host.env"
    path.write_text("EREGION_CONSOLE_TOKEN=fake-token\nEREGION_ACTION_QUEUE=0\nANTHROPIC_API_KEY=fake-key\n" + dotenv,
                    encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        _host_env_mod().check(str(path))
    assert "FOO opens a quote it never closes" in str(e.value)
