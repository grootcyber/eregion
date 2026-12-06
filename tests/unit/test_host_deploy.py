"""M-3 (#183): the hosted Glorfindel deploys a named reference, never a branch.

`make imladris-start` ran `git pull --ff-only` on main and rebuilt: H0 ran whatever
had just been merged. It now sends infra/glorfindel-host/deploy.sh over ssh, which checks out
a tag or a commit — named, never « the latest tag » (SEC14, V-22) —, detached, and labels the image with it;
`make imladris-status` reads the label back.

SEC-C (audit of 06/11, V-29): the workstation verifies first — REF's commit on origin/main, the
signature and the provenance of its published image (published_image.py proven) — and hands the
VM REF and that commit; the VM refuses a REF that resolves to another. Origin is pointed at the
repository's current name before every fetch (EREGION_REPO_URL: here, the local `origin`).

Everything really runs — git, the script, the Makefile recipe — against local repositories
(an `origin` and the VM's clone in a tmp dir) and fake `ssh` / `docker` / `python3` (the
workstation's published_image.py only) first on the PATH: no network, no VM, no Docker.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "infra" / "glorfindel-host" / "deploy.sh"

pytestmark = pytest.mark.skipif(shutil.which("git") is None or shutil.which("bash") is None,
                                reason="git and bash needed")


def _env(tmp_path, **extra):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "REF"}
    env.update({"HOME": str(home), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
    env.update(extra)
    return env


def _git(cwd, env, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


class Repo:
    """An `origin` with three commits on main — c1 tagged v0.2.0 and v0.9.0, c2 tagged
    v0.10.0 (after v0.9.0 in version order, before it in text order), c3 untagged — and
    the VM's clone of main, as cloud-init makes it."""

    def __init__(self, tmp_path):
        self.env = _env(tmp_path)
        self.origin, self.work, self.vm = tmp_path / "origin.git", tmp_path / "work", tmp_path / "vm"
        _git(tmp_path, self.env, "init", "-q", "--bare", "-b", "main", str(self.origin))
        _git(tmp_path, self.env, "init", "-q", "-b", "main", str(self.work))
        rules = self.work / "glorfindel" / "rules" / "azure"
        rules.mkdir(parents=True)
        self.commits = []
        for i in (1, 2, 3):
            (self.work / "app.py").write_text(f"VERSION = {i}\n")
            (rules / "detection_rules.yaml").write_text(f"rules: {i}\n")
            _git(self.work, self.env, "add", "-A")
            _git(self.work, self.env, "commit", "-q", "-m", f"c{i}")
            self.commits.append(_git(self.work, self.env, "rev-parse", "HEAD"))
        c1, c2, _ = self.commits
        for tag, commit in (("v0.2.0", c1), ("v0.9.0", c1), ("v0.10.0", c2)):
            _git(self.work, self.env, "tag", tag, commit)
        _git(self.work, self.env, "remote", "add", "origin", str(self.origin))
        _git(self.work, self.env, "push", "-q", "origin", "main", "--tags")
        _git(tmp_path, self.env, "clone", "-q", "--branch", "main", str(self.origin), str(self.vm))
        self.env["EREGION_REPO_URL"] = str(self.origin)     # SEC-C: the repository's current name, here

    def commit_of(self, ref):
        return _git(self.work, self.env, "rev-parse", f"{ref}^{{commit}}")

    def head(self):
        return _git(self.vm, self.env, "rev-parse", "HEAD")

    def detached(self):
        return subprocess.run(["git", "symbolic-ref", "-q", "HEAD"], cwd=self.vm, env=self.env,
                              capture_output=True).returncode != 0

    def deploy(self, *args, env=None):
        return subprocess.run(["bash", str(DEPLOY), *args], cwd=self.vm, env=env or self.env,
                              capture_output=True, text=True, timeout=60)


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


def _said(res):
    """What deploy.sh (or make) answered, for an assertion's message (HDT1, #1654): its exit code, its
    stderr — which of its refusals spoke — and the end of its stdout. A refusal expected but another one
    met (the lock, the fetch) is then named in the failure, never only the reference tried."""
    return f"exit {res.returncode}; stderr: {res.stderr!r}; stdout: {res.stdout[-400:]!r}"


def test_without_a_reference_nothing_moves_never_the_latest_tag(repo, tmp_path):
    """SEC14 (V-22): the path that builds on H0 builds only what the operator names — a tag pushed
    by anyone who can write to the repository is never picked up as « the latest »."""
    c3 = repo.commits[2]
    _git(repo.work, repo.env, "tag", "v9.0.0", c3)
    _git(repo.work, repo.env, "push", "-q", "origin", "v9.0.0")
    bin_dir, log, fake = _fake_bin(tmp_path)
    env = {**repo.env, **fake, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    for args in (("--checkout-only",), ()):
        res = repo.deploy(*args, env=env)
        assert res.returncode != 0 and "REF required" in res.stderr, (args, _said(res))
        assert repo.head() == c3 and not repo.detached()
    assert log.read_text() == ""                               # nothing built, nothing started


def test_a_tag_pushed_after_the_clone_is_fetched(repo):
    c3 = repo.commits[2]
    _git(repo.work, repo.env, "tag", "v0.11.0", c3)
    _git(repo.work, repo.env, "push", "-q", "origin", "v0.11.0")
    res = repo.deploy("--checkout-only", "v0.11.0")
    assert res.returncode == 0, _said(res)
    assert repo.head() == c3 and res.stdout.split()[-2:] == ["v0.11.0", c3], _said(res)


@pytest.mark.parametrize("which", ["tag", "full"])
def test_a_named_tag_or_commit_is_deployed(repo, which):
    c1, _, c3 = repo.commits
    ref, want = {"tag": ("v0.2.0", c1), "full": (c3, c3)}[which]
    res = repo.deploy("--checkout-only", ref)
    assert res.returncode == 0, _said(res)
    assert repo.head() == want and repo.detached()
    assert res.stdout.split()[-2:] == [ref, want], _said(res)


@pytest.mark.parametrize("ref, said", [
    ("main", "branch"),                    # a branch moves
    ("origin/main", "invalid"),
    ("HEAD", "branch"),                    # origin/HEAD: the branch it points to
    ("HEAD~1", "invalid"),
    ("v9.9.9", "not a known tag or commit"),
    ("deadbee", "commit prefix"),       # hexadecimal, but no such commit — a prefix, refused as one
    ("v0.10.0;touch pwned", "invalid"),
    ("--detach", "invalid"),
])
def test_anything_but_a_tag_or_a_commit_is_refused_and_nothing_moves(repo, ref, said):
    before = repo.head()
    res = repo.deploy("--checkout-only", ref)
    assert res.returncode != 0 and said in res.stderr, _said(res)
    assert repo.head() == before and not repo.detached()
    assert not (repo.vm / "pwned").exists()


@pytest.mark.parametrize("length", [7, 12, 39])
def test_a_commit_prefix_is_refused_even_of_a_commit_off_every_branch(repo, length):
    """SEC-G (audit of 13/11, V-38): a prefix names whichever commit of the VM's repository starts with
    it — one off every branch, a commit fetched from another origin. The full commit (40) or a tag."""
    c1 = repo.commits[0]
    _git(repo.work, repo.env, "checkout", "-q", "--detach", c1)
    (repo.work / "app.py").write_text("VERSION = 'off every branch'\n")
    _git(repo.work, repo.env, "commit", "-qam", "off")
    off = _git(repo.work, repo.env, "rev-parse", "HEAD")
    _git(repo.work, repo.env, "push", "-q", "origin", f"{off}:refs/heads/tmp")
    _git(repo.vm, repo.env, "fetch", "-q", "origin")
    _git(repo.work, repo.env, "push", "-q", "origin", ":refs/heads/tmp")
    before = repo.head()
    for ref in (off[:length], repo.commits[2][:length]):
        res = repo.deploy("--checkout-only", ref)
        assert res.returncode != 0 and "commit prefix" in res.stderr and "40 characters" in res.stderr, \
            f"{ref}: {_said(res)}"
        assert repo.head() == before and not repo.detached(), f"{ref}: {_said(res)}"


def test_a_branch_named_like_a_commit_is_still_a_branch(repo):
    """`deadbee` as a branch on origin: hexadecimal, so it could pass for a short commit id;
    the commit it points to does not start with it — refused, named a branch."""
    c1 = repo.commits[0]
    _git(repo.work, repo.env, "push", "-q", "origin", f"{c1}:refs/heads/deadbee")
    res = repo.deploy("--checkout-only", "deadbee")
    assert res.returncode != 0 and "branch" in res.stderr, _said(res)


def test_a_tracked_file_changed_on_the_vm_stops_the_deployment(repo):
    before = repo.head()
    (repo.vm / "app.py").write_text("VERSION = 'patched on the VM'\n")
    res = repo.deploy("--checkout-only", "v0.2.0")
    assert res.returncode != 0 and "app.py" in res.stderr, _said(res)
    assert repo.head() == before


@pytest.mark.parametrize("ref", ["v0.11.0", "v0.2.0"])
def test_rules_approved_on_the_vm_before_p1_stop_it_with_what_to_do(repo, tmp_path, ref):
    """P1: the containers no longer write glorfindel/rules (mounted read-only; approved
    rules live in ~/.glorfindel/client_rules.yaml). A rules file modified on the VM holds
    rules approved before P1: whether the reference leaves the file as it is (v0.11.0, c3)
    or changes it (v0.2.0, c1), it would ride into the image or make git refuse — the script
    stops first, names the file, says where the migration is and what never to do."""
    c3 = repo.commits[2]
    _git(repo.work, repo.env, "tag", "v0.11.0", c3)
    _git(repo.work, repo.env, "push", "-q", "origin", "v0.11.0")
    rules = repo.vm / "glorfindel" / "rules" / "azure" / "detection_rules.yaml"
    rules.write_text("rules: 3\napproved: 1\n")
    before = repo.head()
    bin_dir, log, fake = _fake_bin(tmp_path)
    env = {**repo.env, **fake, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    res = repo.deploy(ref, repo.commit_of(ref), env=env)
    assert res.returncode != 0, _said(res)
    assert "glorfindel/rules/azure/detection_rules.yaml" in res.stderr, _said(res)
    assert "before P1" in res.stderr and "nothing deployed" in res.stderr, _said(res)
    assert "Migrer les règles approuvées vers la couche du client" in res.stderr, _said(res)
    assert "Never run git checkout -- glorfindel/rules" in res.stderr, _said(res)
    assert "gardé" not in res.stderr and "error:" not in res.stderr, _said(res)   # not git's words
    assert repo.head() == before and not repo.detached() and log.read_text() == ""
    assert rules.read_text() == "rules: 3\napproved: 1\n"               # nothing lost
    readme = (ROOT / "infra" / "glorfindel-host" / "README.md").read_text(encoding="utf-8")
    assert "### Migrer les règles approuvées vers la couche du client" in readme


def _fake_bin(tmp_path, ref="", rev=""):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "docker.log"
    log.write_text("")
    docker = bin_dir / "docker"
    docker.write_text('#!/bin/bash\necho "$*" >> "$FAKE_DOCKER_LOG"\n'
                      'case "$1" in inspect) case "$3" in *version*) echo "$FAKE_REF";; '
                      '*revision*) echo "$FAKE_REV";; esac;;\n'
                      '  image) case "$2" in inspect) if [ -n "${FAKE_MISSING:-}" ] && [ "$3" = "$FAKE_MISSING" ]; then exit 1; fi;\n'
                      '      if [ "$3" = "-f" ]; then printf "%s" "${FAKE_IMAGE_REV:-}"; fi;;\n'
                      '    ls) printf "%b" "${FAKE_IMAGES:-}";; esac;; esac\n')
    docker.chmod(0o755)
    return bin_dir, log, {"FAKE_DOCKER_LOG": str(log), "FAKE_REF": ref, "FAKE_REV": rev}


def test_the_image_carries_the_reference_it_was_built_from(repo, tmp_path):
    c2 = repo.commits[1]
    bin_dir, log, fake = _fake_bin(tmp_path)
    env = {**repo.env, **fake, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    res = repo.deploy("v0.10.0", c2, env=env)
    assert res.returncode == 0, _said(res)
    calls = log.read_text().splitlines()
    build = next(c for c in calls if c.startswith("build "))
    assert "--label org.opencontainers.image.version=v0.10.0" in build
    assert f"--label org.opencontainers.image.revision={c2}" in build
    # The console's header says what it runs (#206): the same reference, passed to the build.
    assert "--build-arg EREGION_REF=v0.10.0" in build
    assert f"--build-arg EREGION_REVISION={c2}" in build
    # Tagged by its reference too (H1): going back to it later is a retag, not a build.
    assert "-f glorfindel/Dockerfile -t eregion-glorfindel:v0.10.0 -t eregion-glorfindel ." in build
    assert any(c.startswith("compose --profile bot up -d watch war-room bot") for c in calls)
    assert calls.index(build) < next(i for i, c in enumerate(calls) if c.startswith("compose"))
    assert f"deployed: v0.10.0 ({c2[:12]})" in res.stdout, _said(res)


def _migration_steps():
    """The README's procedure, « Migrer les règles approuvées vers la couche du client »:
    its bash blocks, line by line, as written."""
    import re
    import textwrap
    readme = (ROOT / "infra" / "glorfindel-host" / "README.md").read_text(encoding="utf-8")
    section = readme.split("### Migrer les règles approuvées vers la couche du client\n")[1]
    section = re.split(r"\n#{2,3} ", section)[0]
    blocks = re.findall(r"```bash\n(.*?)```", section, re.S)
    return [line for b in blocks for line in textwrap.dedent(b).splitlines() if line.strip()]


def test_the_migration_procedure_of_the_readme_runs_as_written(repo, tmp_path, monkeypatch):
    """P1, H0: a VM on a reference from before P1, a rule approved into the tracked base,
    the deployment refused. The README's steps, run as written — the VM's shell lines in
    bash, `glorfindel …` as `docker exec eregion-watch` would run it, with ~/.glorfindel
    mounted at /root/.glorfindel — leave a clean checkout that deploys, the approved rule
    in the client's layer and loaded as the client's, the base the reference's."""
    import yaml
    from click.testing import CliRunner

    import glorfindel.detection_rules as dr
    from glorfindel.cli import cli
    from glorfindel.detection_rules import load_config

    base_v1 = ("rules:\n  - name: ssh-brute-force\n    ttp: T1110.001\n    assets: [auto]\n"
               "    query: |\n      Syslog | where SyslogMessage has \"Failed password\"\n")
    rel = "glorfindel/rules/azure/detection_rules.yaml"
    for tag, text in (("v0.12.0", base_v1), ("v0.13.0", base_v1.replace("Failed password", "Invalid user"))):
        (repo.work / rel).write_text(text)
        _git(repo.work, repo.env, "commit", "-qam", tag)
        _git(repo.work, repo.env, "tag", tag)
    _git(repo.work, repo.env, "push", "-q", "origin", "main", "--tags")
    before_p1 = repo.deploy("--checkout-only", "v0.12.0")              # H0 before P1
    assert before_p1.returncode == 0, _said(before_p1)
    with open(repo.vm / rel, "a") as f:                                 # what the old approve did
        f.write("\n  - name: log-clearing\n    description: >\n      Auto-proposed by Glorfindel.\n"
                "    enabled: true\n    source: azure_monitor\n    workspace_id: \"ws-example\"\n"
                "    ttp: T1070.002\n    resource_id: \"/subscriptions/s/rg/vm-example\"\n"
                "    interval_s: 30\n    query: |\n      Syslog | where SyslogMessage has \"rm -f\"\n")
    refused = repo.deploy("--checkout-only", "v0.13.0")
    assert refused.returncode != 0 and "Migrer les règles approuvées" in refused.stderr, _said(refused)

    home = Path(repo.env["HOME"])
    monkeypatch.setattr(dr, "_CLIENT_RULES_FILE", home / ".glorfindel" / "client_rules.yaml")
    # H0's glorfindel-config.yaml: the backend that watches the approved rule's workspace.
    import glorfindel.config as config
    monkeypatch.setattr(config, "load_glorfindel_config", lambda *a, **k: config.GlorfindelConfig(
        monitoring_backends=[config.MonitoringBackendConfig(
            name="law-main", type="azure_monitor", workspace_id="ws-example")]))
    monkeypatch.chdir(repo.vm)                    # the container's cwd holds glorfindel/rules
    steps, outputs, shell = _migration_steps(), [], []

    def flush():
        if shell:
            res = subprocess.run(["bash", "-euc", "\n".join(shell)], cwd=repo.vm, env=repo.env,
                                 capture_output=True, text=True, timeout=60)
            assert res.returncode == 0, _said(res)
            shell.clear()

    for line in steps:
        if line.startswith("docker exec eregion-watch glorfindel "):
            flush()
            args = line.split("glorfindel ", 1)[1].replace("/root/", f"{home}/").split()
            res = CliRunner().invoke(cli, args, catch_exceptions=False)
            assert res.exit_code == 0, res.output
            outputs.append(res.output)
        elif line.startswith("docker compose"):
            flush()                                   # restarting the watch: nothing to run here
        else:
            shell.append(line)
            if line.startswith("git stash push"):
                flush()
                deployed = repo.deploy("--checkout-only", "v0.13.0")   # step 2, from the poste
                assert deployed.returncode == 0, _said(deployed)
    flush()

    assert any("log-clearing: added" in o for o in outputs)              # dry run, then for good
    assert any("bound" in o and "law-main" in o for o in outputs), outputs   # inert before, bound now
    assert _git(repo.vm, repo.env, "status", "--porcelain", "--untracked-files=no") == ""
    assert _git(repo.vm, repo.env, "stash", "list") == ""                 # step 4: dropped
    layer = yaml.safe_load((home / ".glorfindel" / "client_rules.yaml").read_text())
    assert [r["name"] for r in layer["rules"]] == ["log-clearing"] and "disable" not in layer
    assert layer["rules"][0]["assets"] == ["auto"] and layer["rules"][0]["monitoring_backends"] == ["law-main"]
    rules = {r.name: r for r in load_config(repo.vm / rel, glorfindel_cfg=config.load_glorfindel_config()).rules}
    assert rules["log-clearing"].layer == "client"
    assert rules["log-clearing"].auto_apply and rules["log-clearing"].monitoring_backend_name == "law-main"
    assert "Invalid user" in rules["ssh-brute-force"].query                # the reference's base
    assert (home / ".glorfindel" / "migration-p1" / "approved.yaml").exists()


def test_a_refused_reference_builds_nothing(repo, tmp_path):
    bin_dir, log, fake = _fake_bin(tmp_path)
    env = {**repo.env, **fake, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    res = repo.deploy("main", repo.commits[2], env=env)
    assert res.returncode != 0 and "branch" in res.stderr, _said(res)
    assert log.read_text() == ""


@pytest.mark.parametrize("case", ["same", "moved", "unlabelled", "branch"])
def test_show_says_what_runs(repo, tmp_path, case):
    c1, c2, c3 = repo.commits
    checked_out = repo.deploy("--checkout-only", "v0.10.0")
    assert checked_out.returncode == 0, _said(checked_out)
    ref, rev = ("", "<no value>") if case == "unlabelled" else ("v0.10.0", c2)
    if case == "moved":
        _git(repo.vm, repo.env, "checkout", "-q", "--detach", c1)
    if case == "branch":
        _git(repo.vm, repo.env, "checkout", "-q", "main")
        rev = c3
    bin_dir, _, fake = _fake_bin(tmp_path, ref=ref or "<no value>", rev=rev)
    env = {**repo.env, **fake, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    shown = repo.deploy("--show", env=env)
    assert shown.returncode == 0, _said(shown)
    out = shown.stdout.strip()
    expected = {
        "same": f"✓ deployed reference: v0.10.0 ({c2[:12]})",
        "moved": "⚠ deployed reference: v0.10.0",
        "unlabelled": "⚠ deployed reference: unknown",
        "branch": "⚠ deployed reference: v0.10.0",
    }[case]
    assert out.startswith(expected), out
    if case == "moved":
        assert "different commit" in out
    if case == "branch":
        assert "branch" in out


# ── the Makefile recipe, through a fake ssh that runs the remote command in the fake VM ──

# The workstation's published_image.py, faked (SEC-C): `proven` answers REF's commit in the
# operator's checkout (repo.work: a tag, or a hexadecimal commit id, as commit_of reads them) —
# FAKE_PROVEN another commit, FAKE_UNPROVEN a refusal; every call logged. Anything else is the
# real python. The real one is measured in tests/unit/test_published_image.py.
FAKE_PIM = r'''#!/bin/bash
if [ "$1" = scripts/published_image.py ]; then
  echo "$*" >> "$FAKE_PIM_LOG"
  case "$2" in
    install-cosign) exit 0 ;;
    proven)
      [ -z "${FAKE_UNPROVEN:-}" ] || { echo "✗ signature absente" >&2; exit 1; }
      ref=$5
      if [ -n "${FAKE_PROVEN:-}" ]; then c=$FAKE_PROVEN
      elif [[ "$ref" =~ ^[0-9a-f]{7,40}$ ]]; then c=$(git -C "$FAKE_POSTE" rev-parse -q --verify "$ref^{commit}") || exit 1
      else c=$(git -C "$FAKE_POSTE" rev-parse -q --verify "refs/tags/$ref^{commit}") || { echo "✗ not a known tag or commit" >&2; exit 1; }
      fi
      printf 'ref=%s\ncommit=%s\ndigest=sha256:%064d\n' "$ref" "$c" 0; exit 0 ;;
  esac
  exit 2
fi
exec "$REAL_PYTHON" "$@"
'''


def _make_start(repo, tmp_path, *args, environ=None):
    vm_home = repo.vm.parent / "vmhome"
    vm_home.mkdir(exist_ok=True)
    (vm_home / ".eregion-host-ready").touch()
    if not (vm_home / "eregion").exists():
        (vm_home / "eregion").symlink_to(repo.vm)
    bin_dir, log, fake = _fake_bin(tmp_path)
    ssh = bin_dir / "ssh"
    ssh.write_text('#!/bin/bash\necho "$*" >> "$FAKE_SSH_LOG"\ncd "$FAKE_VM_HOME" && exec bash -c "${@: -1}"\n')
    ssh.chmod(0o755)
    (bin_dir / "python3").write_text(FAKE_PIM)
    (bin_dir / "python3").chmod(0o755)
    ssh_log, pim_log = tmp_path / "ssh.log", tmp_path / "pim.log"
    ssh_log.write_text("")
    pim_log.write_text("")
    env = {**repo.env, **fake, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
           "FAKE_VM_HOME": str(vm_home), "FAKE_SSH_LOG": str(ssh_log), "FAKE_PIM_LOG": str(pim_log),
           "FAKE_POSTE": str(repo.work), "REAL_PYTHON": sys.executable, **(environ or {})}
    res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), "-o", "imladris-known",
                          "imladris-start", "HOST_IP=203.0.113.9", *args], env=env, capture_output=True, text=True,
                         timeout=120)
    _make_start.pim = pim_log.read_text()
    return res, log.read_text().splitlines(), ssh_log.read_text()


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_make_glorfindel_host_start_deploys_the_reference_it_is_given(repo, tmp_path):
    c1 = repo.commits[0]
    res, docker_calls, ssh_calls = _make_start(repo, tmp_path, "REF=v0.2.0")
    assert res.returncode == 0, _said(res)
    assert repo.head() == c1 and repo.detached()
    assert "git pull" not in ssh_calls
    assert any(f"revision={c1}" in c for c in docker_calls)


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_make_glorfindel_host_start_refuses_a_branch_or_a_shell_word(repo, tmp_path):
    before = repo.head()
    pwned = tmp_path / "pwned"
    for ref in ("main", "'v1;id'", f"$$(touch {pwned})", f"$(shell touch {pwned})", "v1$(id)"):
        res, docker_calls, _ = _make_start(repo, tmp_path, f"REF={ref}")
        assert res.returncode != 0 and docker_calls == [], f"{ref}: {_said(res)}"
    assert repo.head() == before
    assert not pwned.exists()           # the refused word was never run, by make nor the shell


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
@pytest.mark.parametrize("ref", ["--checkout-only", "--show", "-x", "--checkout-only=v0.2.0"])
def test_make_glorfindel_host_start_refuses_a_reference_that_reads_as_an_option(repo, tmp_path, ref):
    """`REF=--checkout-only` checked out without building, and make then printed its
    messages as if the deployment had happened; `REF=--show` only showed (review of M-3)."""
    before = repo.head()
    res, docker_calls, ssh_calls = _make_start(repo, tmp_path, f"REF={ref}")
    assert res.returncode != 0 and "REF invalide" in res.stderr, _said(res)
    assert ssh_calls == "" and docker_calls == []
    assert repo.head() == before and not repo.detached()
    assert "Arrête le Glorfindel local" not in res.stdout, _said(res)


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_make_glorfindel_host_start_never_deploys_a_ref_from_the_environment(repo, tmp_path):
    """REF is a generic name: one exported for something else must not be deployed in
    silence. Given on the command line, it wins over the environment's."""
    c1, c2 = repo.commits[:2]
    res, docker_calls, ssh_calls = _make_start(repo, tmp_path, environ={"REF": "v0.2.0"})
    assert res.returncode != 0 and "environnement" in res.stderr and "v0.2.0" in res.stderr, _said(res)
    assert ssh_calls == "" and docker_calls == [] and not repo.detached()
    # `make imladris-start REF=` (or no REF): refused, whatever the environment says —
    # never « the latest tag » (SEC14, V-22).
    for args in (("REF=",), ()):
        res, docker_calls, ssh_calls = _make_start(repo, tmp_path, *args,
                                                   environ={"REF": "v0.2.0"} if args else None)
        assert res.returncode != 0 and "REF exigée" in res.stderr, _said(res)
        assert ssh_calls == "" and docker_calls == [] and not repo.detached()
    res, docker_calls, _ = _make_start(repo, tmp_path, "REF=v0.2.0", environ={"REF": "main"})
    assert res.returncode == 0, _said(res)
    assert repo.head() == c1


def test_the_recipe_no_longer_pulls_a_branch():
    recipe = (ROOT / "Makefile").read_text(encoding="utf-8").split("\nimladris-start: imladris-known\n")[1].split("\n\n")[0]
    assert "git pull" not in recipe and "infra/glorfindel-host/deploy.sh" in recipe
    status = (ROOT / "infra" / "glorfindel-host" / "status.sh").read_text(encoding="utf-8")
    assert "--show" in status and "git log --oneline" not in status


# ── H1 (#244): the CD builds a candidate aside, then activates it; going back is a retag ──

def _with_docker(repo, tmp_path, **fake_env):
    bin_dir, log, fake = _fake_bin(tmp_path)
    return {**repo.env, **fake, **fake_env, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}, log


def test_build_only_tags_the_reference_and_never_the_running_image(repo, tmp_path):
    c1 = repo.commits[0]
    checked_out = repo.deploy("--checkout-only", "v0.2.0")
    assert checked_out.returncode == 0, _said(checked_out)
    env, log = _with_docker(repo, tmp_path)
    res = repo.deploy("--build-only", "v0.2.0", env=env)
    assert res.returncode == 0, _said(res)
    (build,) = log.read_text().splitlines()
    assert build.startswith("build ") and f"revision={c1}" in build
    assert build.endswith("-t eregion-glorfindel:v0.2.0 .") and "-t eregion-glorfindel " not in build
    assert "nothing activated" in res.stdout, _said(res)


def test_build_only_refuses_a_directory_at_another_commit(repo, tmp_path):
    env, log = _with_docker(repo, tmp_path)
    res = repo.deploy("--build-only", "v0.2.0", env=env)       # the clone sits on main (c3)
    assert res.returncode != 0 and "not at the commit" in res.stderr, _said(res)
    assert log.read_text() == ""


def test_activate_checks_out_retags_and_starts_without_building(repo, tmp_path):
    c1 = repo.commits[0]
    env, log = _with_docker(repo, tmp_path)
    res = repo.deploy("--activate", "v0.2.0", env=env)
    assert res.returncode == 0, _said(res)
    calls = log.read_text().splitlines()
    assert not any(c.startswith("build") for c in calls)
    assert calls[:5] == ["image inspect eregion-glorfindel:v0.2.0",       # there, and built from which commit
                         'image inspect -f {{index .Config.Labels "org.opencontainers.image.revision"}} '
                         "eregion-glorfindel:v0.2.0",
                         "tag eregion-glorfindel:v0.2.0 eregion-glorfindel",
                         # IR1cj: whether identity ran, before anything moves (by its compose label).
                         "ps -q --filter label=com.docker.compose.service=identity --filter status=running",
                         # TOT1: whether the restore executor ran, the same way.
                         "ps -q --filter label=com.docker.compose.service=restore --filter status=running"]
    assert calls[5].startswith("compose --profile bot up -d watch war-room bot")
    assert repo.head() == c1 and repo.detached()


def test_activate_checks_out_its_image_s_own_commit_when_the_tag_was_rewritten(repo, tmp_path):
    """The image of v0.2.0 was built from c2 (the tag pointed there then): checking out c1
    would run c2's image beside c1's compose and rules. c2 is checked out, and said; a commit
    the VM does not have is refused, nothing moves."""
    c1, c2 = repo.commits[:2]
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGE_REV="f" * 40)
    res = repo.deploy("--activate", "v0.2.0", env=env)
    assert res.returncode != 0 and "missing on the VM" in res.stderr, _said(res)
    assert not repo.detached() and not any(c.startswith(("tag", "compose")) for c in log.read_text().splitlines())
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGE_REV=c2)
    res = repo.deploy("--activate", "v0.2.0", env=env)
    assert res.returncode == 0, _said(res)
    assert "tag rewritten" in res.stderr and repo.head() == c2 and repo.detached(), _said(res)
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGE_REV=c1)                  # the same commit: silent
    res = repo.deploy("--activate", "v0.2.0", env=env)
    assert res.returncode == 0 and "rewritten" not in res.stderr and repo.head() == c1, _said(res)


def test_an_older_installed_deploy_sh_still_makes_the_points_the_release_masks(repo, tmp_path):
    """TOT1c, review r1 (M1859): Imladris's CD runs the deploy.sh it installed (~/.eregion-cd/deploy.sh), not
    the release's — here, this one without its TOT1c lines. Its start runs the migration from the release's tree
    (since SEC18), and the release's migration makes runs/console/restore and runs/bot/restore, the points its
    compose masks with an empty tmpfs: there, real directories, before compose starts anything."""
    installed = DEPLOY.read_text(encoding="utf-8")
    block = installed[installed.index("    # TOT1c: the console's and the bot's restore requests"):]
    block = block[:block.index("    mkdir -p runs/console/restore runs/bot/restore\n")
                  + len("    mkdir -p runs/console/restore runs/bot/restore\n")]
    older = tmp_path / "eregion-cd" / "deploy.sh"
    older.parent.mkdir()
    older.write_text(installed.replace(block, ""), encoding="utf-8")
    assert "runs/console/restore" not in older.read_text(encoding="utf-8")
    core = repo.work / "eregion_core"
    core.mkdir()
    for name in ("__init__.py", "store_guard.py", "terminal.py", "runs_layout.py"):
        shutil.copy(ROOT / "eregion_core" / name, core / name)
    _git(repo.work, repo.env, "add", "-A")
    _git(repo.work, repo.env, "commit", "-q", "-m", "the release")
    _git(repo.work, repo.env, "tag", "v0.12.0")
    _git(repo.work, repo.env, "push", "-q", "origin", "main", "--tags")
    env, log = _with_docker(repo, tmp_path)
    docker = Path(env["PATH"].split(os.pathsep, 1)[0]) / "docker"
    docker.write_text(docker.read_text().replace(
        '#!/bin/bash\n', '#!/bin/bash\nif [ "$1" = compose ]; then for d in runs/console/restore runs/bot/restore; '
        'do [ -d "$d" ] && [ ! -L "$d" ] && [ -O "$d" ] && echo "point $d" >> "$FAKE_DOCKER_LOG"; done; fi\n', 1))
    res = subprocess.run(["bash", str(older), "--activate", "v0.12.0"], cwd=repo.vm, env=env,
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, _said(res)
    calls = log.read_text().splitlines()
    up = next(i for i, c in enumerate(calls) if c.startswith("compose --profile bot up"))
    assert calls[up - 2:up] == ["point runs/console/restore", "point runs/bot/restore"], calls


def test_activate_takes_a_prefix_only_when_its_image_names_the_whole_commit(repo, tmp_path):
    """An image deployed by hand under a prefix before SEC-G, labelled by it: the way back (--activate)
    takes it when the image's own revision has 40 characters, starts with the prefix, and the VM has
    that commit — nothing resolved by the prefix. Any other case is refused, as by hand."""
    c2 = repo.commits[1]
    prefix = c2[:9]
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGE_REV=c2)
    res = repo.deploy("--activate", prefix, env=env)
    assert res.returncode == 0, _said(res)
    assert repo.head() == c2 and repo.detached() and f"tag eregion-glorfindel:{prefix} eregion-glorfindel" in log.read_text()
    for rev in (repo.commits[0], "", c2[:39], prefix + "f" * 31):
        env, log = _with_docker(repo, tmp_path, FAKE_IMAGE_REV=rev)
        res = repo.deploy("--activate", prefix, env=env)
        assert res.returncode != 0 and "commit prefix" in res.stderr, f"{rev}: {_said(res)}"
        assert not any(c.startswith(("tag", "compose")) for c in log.read_text().splitlines())
    res = repo.deploy("--checkout-only", prefix)                                # by hand, never
    assert res.returncode != 0 and "commit prefix" in res.stderr, _said(res)


def test_activate_without_its_image_moves_nothing(repo, tmp_path):
    before = repo.head()
    env, log = _with_docker(repo, tmp_path, FAKE_MISSING="eregion-glorfindel:v0.2.0")
    res = repo.deploy("--activate", "v0.2.0", env=env)
    assert res.returncode != 0 and "is missing on the VM" in res.stderr, _said(res)
    assert repo.head() == before and not repo.detached()
    assert not any(c.startswith(("tag", "compose")) for c in log.read_text().splitlines())


def test_activate_never_prunes(repo, tmp_path):
    """The image to go back to must outlive the switch: the CD prunes once the health is green."""
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGES=_IMAGES)
    res = repo.deploy("--activate", "v0.2.0", env=env)
    assert res.returncode == 0, _said(res)
    assert not any(c.startswith(("image rm", "image ls")) for c in log.read_text().splitlines())


_IMAGES = "".join(f"2026-10-{d:02d} 10:00:00 +0000 UTC\\t{t}\\n" for d, t in
                  ((28, "latest"), (27, "v0.5.0"), (26, "v0.4.0"), (25, "v0.3.1"), (24, "v0.3.0"), (20, "v0.2.0"),
                   (19, "v0.1.0")))


def test_prune_keeps_the_three_newest_and_every_one_named(repo, tmp_path):
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGES=_IMAGES)
    res = repo.deploy("--prune", "v0.2.0", env=env)
    assert res.returncode == 0, _said(res)
    removed = [c.split()[-1] for c in log.read_text().splitlines() if c.startswith("image rm")]
    assert removed == ["eregion-glorfindel:v0.3.0", "eregion-glorfindel:v0.1.0"]


def test_a_deployment_by_hand_keeps_the_image_it_replaces(repo, tmp_path):
    """By hand there is no health watch: the image running before stays, however old."""
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGES=_IMAGES)
    env["FAKE_REF"] = "v0.1.0"                                   # what the watch was built from
    res = repo.deploy("v0.2.0", repo.commits[0], env=env)
    assert res.returncode == 0, _said(res)
    removed = [c.split()[-1] for c in log.read_text().splitlines() if c.startswith("image rm")]
    assert removed == ["eregion-glorfindel:v0.3.0"]


def test_the_rollback_does_not_need_the_network(repo, tmp_path):
    """3: the image and the commit are on the VM; a fetch that fails is said, not fatal — for
    --activate only: deploying by hand still needs it."""
    repo.origin.rename(repo.origin.with_name("gone.git"))
    env, log = _with_docker(repo, tmp_path)
    res = repo.deploy("--activate", "v0.2.0", env=env)
    assert res.returncode == 0, _said(res)
    assert "git fetch failed" in res.stderr and repo.head() == repo.commits[0], _said(res)
    res = repo.deploy("v0.10.0", repo.commits[1], env=env)
    assert res.returncode != 0 and "git fetch failed: nothing deployed" in res.stderr, _said(res)


def test_a_deployment_by_hand_waits_for_the_cd(repo, tmp_path):
    """The CD holds ~/.eregion-deploy.lock for its whole pass; by hand meanwhile: refused.
    The CD itself calls this script with EREGION_DEPLOY_LOCKED=1."""
    import fcntl
    home = Path(repo.env["HOME"])
    before = repo.head()
    with open(home / ".eregion-deploy.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        env, log = _with_docker(repo, tmp_path)
        res = repo.deploy("v0.2.0", repo.commits[0], env=env)
        assert res.returncode != 0 and "a deployment is in progress" in res.stderr, _said(res)
        assert "(Imladris CD, H1)" in res.stderr and "H0" not in res.stderr, _said(res)   # IML1c
        assert repo.head() == before and log.read_text() == ""
        res = repo.deploy("--activate", "v0.2.0", env={**env, "EREGION_DEPLOY_LOCKED": "1"})
        assert res.returncode == 0, _said(res)


# git as deploy.sh finds it on the PATH, but its fetch leaves a child running as git's automatic maintenance
# does (gc --auto, maintenance --auto: detached, its standard descriptors on /dev/null, every other one
# inherited), until FAKE_STOP exists; its pid in FAKE_LINGER. During the fetch, whether the deployment lock
# is held — by this script or anyone — is noted in FAKE_LOCK_SEEN (flock on a descriptor of its own).
FAKE_GIT = r'''#!/bin/bash
if [ "$1" = fetch ]; then
  if flock -n "$HOME/.eregion-deploy.lock" true 9>&-; then echo free; else echo held; fi >> "$FAKE_LOCK_SEEN"
  "$REAL_GIT" "$@" || exit
  ( while [ ! -e "$FAKE_STOP" ]; do sleep 0.05; done ) </dev/null >/dev/null 2>&1 &
  echo $! >> "$FAKE_LINGER"
  exit 0
fi
exec "$REAL_GIT" "$@"
'''


@pytest.mark.skipif(shutil.which("flock") is None, reason="flock (util-linux) needed")
def test_what_the_fetch_leaves_running_never_holds_the_lock(repo, tmp_path):
    """HDT1 (#1654): git fetch leaves its automatic maintenance running detached; it inherited the lock's
    descriptor and held the lock after deploy.sh had exited — the next deployment refused, « a deployment
    is in progress », with none running (the prefix test, red once in CI, its second reference). The fetch
    gets no copy of the descriptor; the script itself still holds the lock throughout, the fetch included."""
    bin_dir = tmp_path / "gitbin"
    bin_dir.mkdir()
    (bin_dir / "git").write_text(FAKE_GIT)
    (bin_dir / "git").chmod(0o755)
    stop, linger, seen = tmp_path / "stop", tmp_path / "linger", tmp_path / "lock-seen"
    env = {**repo.env, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "REAL_GIT": shutil.which("git"),
           "FAKE_STOP": str(stop), "FAKE_LINGER": str(linger), "FAKE_LOCK_SEEN": str(seen)}
    c1, c2, _ = repo.commits
    try:
        first = repo.deploy("--checkout-only", "v0.2.0", env=env)
        assert first.returncode == 0 and repo.head() == c1, _said(first)
        (pid,) = map(int, linger.read_text().split())
        os.kill(pid, 0)                                   # what the fetch left still runs
        second = repo.deploy("--checkout-only", "v0.10.0", env=env)
        assert second.returncode == 0, _said(second)
        assert repo.head() == c2 and repo.detached()
        assert seen.read_text().split() == ["held", "held"]   # the lock never let go during a fetch
    finally:
        stop.touch()
        for pid in map(int, linger.read_text().split() if linger.exists() else ()):
            for _ in range(200):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.05)


# ── SEC-C (audit of 06/11, V-29): origin at the repository's current name; the commit the
#    workstation verified, or nothing moves ──

def _old_origin(repo, tmp_path):
    """The VM cloned under the former name: its origin a copy of the repository as it was then —
    a tag pushed since is not there."""
    old = tmp_path / "former.git"
    _git(tmp_path, repo.env, "clone", "-q", "--bare", str(repo.origin), str(old))
    _git(repo.vm, repo.env, "remote", "set-url", "origin", str(old))
    c3 = repo.commits[2]
    _git(repo.work, repo.env, "tag", "v0.11.0", c3)
    _git(repo.work, repo.env, "push", "-q", "origin", "v0.11.0")
    return old, c3


@pytest.mark.parametrize("mode", ["--checkout-only", "deploy", "--activate"])
def test_origin_is_pointed_at_the_current_name_before_the_fetch_and_said(repo, tmp_path, mode):
    """deploy.sh fetched from whatever origin the VM was cloned with (the former name). It points
    origin at the current name first, says it once, then fetches: the tag pushed there is found.
    --activate (the CD's switch) too — its only change."""
    old, c3 = _old_origin(repo, tmp_path)
    env, log = _with_docker(repo, tmp_path, FAKE_IMAGE_REV=c3)
    args = {"--checkout-only": ("--checkout-only", "v0.11.0"), "deploy": ("v0.11.0", c3),
            "--activate": ("--activate", "v0.11.0")}[mode]
    res = repo.deploy(*args, env=env)
    assert res.returncode == 0, _said(res)
    assert _git(repo.vm, repo.env, "remote", "get-url", "origin") == str(repo.origin)
    assert f"Imladris repository origin: {old} → {repo.origin} (SEC-C)" in res.stderr, _said(res)
    assert repo.head() == c3
    again = repo.deploy("--checkout-only", "v0.11.0", env=env)            # said when it changes, once
    assert again.returncode == 0 and "repository origin" not in again.stderr, _said(again)


def test_the_current_name_is_the_default(repo):
    """Without EREGION_REPO_URL (the deployment by hand: the VM's shell), the current name."""
    text = DEPLOY.read_text(encoding="utf-8")
    assert 'REPO_URL="${EREGION_REPO_URL:-https://github.com/grootcyber/eregion.git}"' in text
    assert text.index("  point_origin\n") < text.index("git fetch -q --tags --force origin")


def test_a_deployment_by_hand_without_the_verified_commit_builds_nothing(repo, tmp_path):
    """REF alone is a name to resolve on the VM: refused, never built — the workstation's
    verification (make imladris-start) hands the commit."""
    env, log = _with_docker(repo, tmp_path)
    before = repo.head()
    for args in (("v0.2.0",), ("v0.2.0", "c1"), ("v0.2.0", repo.commits[0][:12])):
        res = repo.deploy(*args, env=env)
        assert res.returncode != 0 and "verified commit missing" in res.stderr, f"{args}: {_said(res)}"
    assert log.read_text() == "" and repo.head() == before and not repo.detached()


def test_a_reference_the_vm_resolves_to_another_commit_is_refused(repo, tmp_path):
    """The workstation verified c1 for v0.10.0; on the VM, v0.10.0 is c2 (a tag rewritten, another
    repository): nothing checked out, nothing built."""
    c1, c2, _ = repo.commits
    env, log = _with_docker(repo, tmp_path)
    before = repo.head()
    res = repo.deploy("v0.10.0", c1, env=env)
    assert res.returncode != 0, _said(res)
    assert f"“v0.10.0” points to {c2} on the VM, but the workstation verified {c1}" in res.stderr, _said(res)
    assert log.read_text() == "" and repo.head() == before and not repo.detached()
    res = repo.deploy("--checkout-only", "v0.10.0", c1)
    assert res.returncode != 0 and "the workstation verified" in res.stderr, _said(res)
    assert repo.head() == before


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_make_start_verifies_the_published_image_before_anything_reaches_imladris(repo, tmp_path):
    """make imladris-start: cosign installed, then REF proven on the workstation — its commit on
    origin/main, its published image's signature and provenance — before any ssh. Unproven:
    nothing sent, nothing built."""
    res, docker_calls, ssh_calls = _make_start(repo, tmp_path, "REF=v0.2.0", environ={"FAKE_UNPROVEN": "1"})
    assert res.returncode != 0 and "n'est pas vérifiée" in res.stderr, _said(res)
    assert "rien n'est envoyé à Imladris" in res.stderr, _said(res)
    assert ssh_calls == "" and docker_calls == [] and not repo.detached()
    calls = _make_start.pim.splitlines()
    assert calls[0] == "scripts/published_image.py install-cosign"
    assert calls[1] == "scripts/published_image.py proven glorfindel --ref v0.2.0 --fetch"


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
@pytest.mark.parametrize("length", [7, 12, 39])
def test_make_start_refuses_a_commit_prefix_before_anything(repo, tmp_path, length):
    """SEC-G (V-38): REF a commit prefix — refused on the workstation, before cosign, before any ssh."""
    res, docker_calls, ssh_calls = _make_start(repo, tmp_path, f"REF={repo.commits[2][:length]}")
    assert res.returncode != 0 and "un préfixe de commit" in res.stderr and "40 caractères" in res.stderr, \
        _said(res)
    assert ssh_calls == "" and docker_calls == [] and _make_start.pim == ""


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_make_start_hands_the_vm_the_verified_commit_never_a_name_alone(repo, tmp_path):
    c1, c2, _ = repo.commits
    res, docker_calls, ssh_calls = _make_start(repo, tmp_path, "REF=v0.2.0")
    assert res.returncode == 0, _said(res)
    assert f"bash -s -- v0.2.0 {c1}" in ssh_calls
    assert repo.head() == c1 and any(f"revision={c1}" in c for c in docker_calls)
    # The workstation proved another commit than the VM resolves: the VM refuses, nothing built.
    res, docker_calls, _ = _make_start(repo, tmp_path, "REF=v0.10.0", environ={"FAKE_PROVEN": c1})
    assert res.returncode != 0 and "the workstation verified" in res.stderr, _said(res)
    assert not any(c.startswith("build") for c in docker_calls) and repo.head() == c1
