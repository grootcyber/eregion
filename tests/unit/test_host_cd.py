"""H1 (#244) — the CD of H0: the release Jonathan publishes reaches H0 on its own.

The agent (infra/glorfindel-host/cd/eregion_cd.py) runs as on H0, installed in its own
~/.eregion-cd/ with deploy.sh, notify_discord.py, chat_text.py and published_image.py, against:
- real git: an `origin` and the VM's clone in a tmp dir, deployed on v0.3.1;
- a fake `docker` first on the PATH, keeping its images and containers in a file — it pulls (CI3:
  never builds), tags, runs the preflight's commands, starts the services and writes the watch's
  heartbeat;
- the fake server (tests/unit/fake_discord.py): GitHub's latest release and check runs, the
  registry (GHCR, read anonymously), H0's console, and #deploy's webhook;
- a fake cosign (tests/unit/fake_sigstore.py) as ~/.eregion-cd/cosign, the installed
  published_image.py pinned to its sha256 (the test's copy only);
- one wall clock for the agent and the fake watch, which never steps back (FL1, `CLOCK`) unless a
  test sets it back (H1d).
No network, no VM, no Docker.
"""
import ast
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from .fake_discord import FakeDiscord
from .fake_sigstore import Sigstore, blob_bundle, pinned, placeholder_key

ROOT = Path(__file__).resolve().parents[2]
AGENT = ROOT / "infra" / "glorfindel-host" / "cd" / "eregion_cd.py"
PUBLISHED = ROOT / "scripts" / "published_image.py"
COSIGN_SHA = "4629c757b7618056f8ddd7e2625ae9fdd94c0372a65049520bc7d9df9efc7f71"   # published_image.COSIGN_SHA256
GHCR_REPO = "grootcyber/eregion-glorfindel"
MODEL = "anthropic/claude-sonnet-5-5"
SECRET = "DEPLOY-SECRET-xyz"
# SEC19 (R-13): the key H0 pins for the harness's attestation, from its own config — placeholder keys
# only, never a real one.
SIGNER = placeholder_key("maintainer")
OTHER_KEY = placeholder_key("someone else")
H0_SIGNER_ENV = f"EREGION_HARNESS_KEY={pinned(SIGNER)}\n"
# SEC-G (Jonathan's decision of 18/11): the sessions' App drafts every release, Jonathan publishes it, and
# GitHub keeps the App as its author — the CD never reads it. Every release of these tests is the App's.
THE_APP = {"login": "eregion-agents[bot]", "id": 2, "type": "Bot"}

pytestmark = pytest.mark.skipif(shutil.which("git") is None or shutil.which("bash") is None,
                                reason="git and bash needed")

FAKE_DOCKER = r'''#!PYTHON
"""A fake docker: images and containers in $FAKE_DOCKER_STATE, every call in $FAKE_DOCKER_LOG."""
import json, os, sys, time
from pathlib import Path
state_p = Path(os.environ["FAKE_DOCKER_STATE"])
st = json.loads(state_p.read_text())
args = sys.argv[1:]
with open(os.environ["FAKE_DOCKER_LOG"], "a") as f:
    f.write(" ".join(args) + "\n")
def save():
    # docker exec can be killed by the CD while it records a call. Keep the last complete state.
    tmp = state_p.with_name(f"{state_p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(st))
    os.replace(tmp, state_p)
def now_ns():
    # FL1: the agent's clock (CLOCK), never the kernel's; H1d: set back by FAKE_CLOCK_STEP's ns.
    step = Path(os.environ["FAKE_CLOCK_STEP"])
    return (int(os.environ["FAKE_CLOCK_BASE_NS"]) + time.monotonic_ns()
            - (int(step.read_text()) if step.exists() else 0))
def beat():
    # As the watch writes it (SEC17): a temp file beside it, renamed over it — each beat a new file.
    hb = Path(os.environ["FAKE_HEARTBEAT"])
    hb.parent.mkdir(parents=True, exist_ok=True)
    tmp = hb.with_name(hb.name + ".tmp")
    tmp.write_text("now")
    at = now_ns()
    os.utime(tmp, ns=(at, at))
    os.replace(tmp, hb)
def beats(c):
    # A watch running and never restarted beats — but none with FAKE_NO_HEARTBEAT, and not the
    # release FAKE_SILENT names (H1d: a watch that never beats).
    return (c["status"] == "running" and not c["restarts"] and not os.environ.get("FAKE_NO_HEARTBEAT")
            and c["version"] != os.environ.get("FAKE_SILENT", "-"))
cmd = args[0]
if cmd == "pull":
    # CI3: by digest, from what the registry holds ($FAKE_REGISTRY_IMAGES: reference → labels).
    reg = json.loads(Path(os.environ["FAKE_REGISTRY_IMAGES"]).read_text())
    ref = args[-1]
    if os.environ.get("FAKE_PULL_FAIL") or ref not in reg:
        sys.exit("pull failed")
    st["images"][ref] = dict(reg[ref], n=len(st["images"]))
    save()
elif cmd == "build":
    if os.environ.get("FAKE_BUILD_FAIL"):
        sys.exit("build failed")
    labels = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a == "--label")
    for t in [args[i + 1] for i, a in enumerate(args) if a == "-t"]:
        st["images"][t] = {"version": labels["org.opencontainers.image.version"],
                           "revision": labels["org.opencontainers.image.revision"], "n": len(st["images"])}
    save()
elif cmd == "tag":
    st["images"][args[2]] = dict(st["images"][args[1]])
    save()
elif cmd == "image":
    if args[1] == "inspect" and args[2] == "-f":
        if args[4] not in st["images"]:
            sys.exit(1)
        img = st["images"][args[4]]
        if "revision" in args[3] and "version" in args[3]:
            print(img["version"], img["revision"])
        else:
            print(img["revision" if "revision" in args[3] else "version"])
    elif args[1] == "inspect":
        sys.exit(0 if args[2] in st["images"] else 1)
    if args[1] == "ls":
        for t, i in st["images"].items():
            if ":" in t:
                print("2026-10-28 10:%02d:00 +0000 UTC\t%s" % (i.get("n", 0), t.split(":")[1]))
    if args[1] == "rm":
        st["images"].pop(args[2], None)
        save()
elif cmd == "inspect":
    fmt, name = args[2], args[3]
    c = st["containers"].get(name)
    if not c:
        sys.exit(1)
    if "State.Status" in fmt:
        # A real watch beats again and again (every minute or so): this one, at each look of the health.
        if name == "eregion-watch" and beats(c):
            beat()
        print(c["status"], c["restarts"], c["version"])
    elif "revision" in fmt and "version" in fmt:
        print(c["version"], c["revision"])
    elif "version" in fmt:
        print(c["version"])
    else:
        print(c["revision"])
elif cmd == "run":
    img = next(a for a in args if a.startswith("eregion-glorfindel:"))
    rest = " ".join(args[args.index(img) + 1:])
    if "getuid" in rest:
        print(os.environ.get("FAKE_IMAGE_IDS") or f"{os.getuid()} {os.getgid()}")
    elif "--version" in rest:
        print("glorfindel, version", os.environ.get("FAKE_PKG_VERSION") or st["images"][img]["version"].lstrip("v"))
    elif "load_glorfindel_config" in rest and os.environ.get("FAKE_CONFIG_FAIL"):
        sys.exit("glorfindel-config.yaml refusé — clé inconnue : quarantaine_nsg")
    elif "eregion_core.action_queue" in rest:
        # FSD1: the candidate's queue read in Imladris's .env (--env-file), as FAKE_QUEUE_* say it.
        print(os.environ.get("FAKE_QUEUE_OUT", "action queue: on — nothing to say"))
        sys.exit(int(os.environ.get("FAKE_QUEUE_RC") or 0))
elif cmd == "exec":
    # H2: `glorfindel rules check --live --json` in the watch's container, said as FAKE_RULES_OUT says.
    import time
    st.setdefault("execs", []).append({"container": args[1], "on": st["containers"][args[1]]["version"],
                                       "args": args[2:]})
    save()
    # What runs before the switch (v0.3.1) says FAKE_BASE_*; the candidate, FAKE_RULES_*.
    pre = "FAKE_BASE_" if st["containers"][args[1]]["version"] == "v0.3.1" else "FAKE_RULES_"
    time.sleep(float(os.environ.get(pre + "SLEEP") or 0))
    out = os.environ.get(pre + "OUT")
    if out is None:
        out = json.dumps({"schema": "eregion.rules-check/1", "live": True, "error": "",
                          "rules": [{"name": "ssh-brute-force", "status": "ok", "rows": 0, "kind": "", "error": ""}]})
    sys.stderr.write(os.environ.get(pre + "ERR", ""))
    print(out)
    sys.exit(int(os.environ.get(pre + "RC") or 0))
elif cmd == "logs":
    # V-34: what each container's journal says since the switch — FAKE_BASE_LOGS for what ran
    # (v0.3.1), FAKE_RULES_LOGS for the candidate.
    c = st["containers"].get(args[-1])
    if not c:
        sys.exit(1)
    pre = "FAKE_BASE_" if c["version"] == "v0.3.1" else "FAKE_RULES_"
    sys.stderr.write(os.environ.get(pre + "LOGS", ""))
    sys.exit(int(os.environ.get(pre + "LOGS_RC") or 0))
elif cmd == "compose":
    if "config" in args:
        sys.exit(1 if os.environ.get("FAKE_COMPOSE_FAIL") else 0)
    if "up" in args:
        img = st["images"]["eregion-glorfindel"]
        sick = img["version"] == os.environ.get("FAKE_SICK", "-")
        if os.environ.get("FAKE_LAST_BEAT"):
            # H1d: the watch that runs beats once more while compose stops it — killed (SIGKILL),
            # it never removes that beat.
            beat()
        if os.environ.get("FAKE_CLOCK_BACK_S"):
            # H1d: the wall clock set back during the switch (the agent's and the watch's).
            Path(os.environ["FAKE_CLOCK_STEP"]).write_text(str(int(float(os.environ["FAKE_CLOCK_BACK_S"]) * 1e9)))
        for name in ("eregion-watch", "eregion-war-room", "eregion-bot"):
            st["containers"][name] = {"status": "restarting" if sick else "running", "restarts": 3 if sick else 0,
                                      "version": img["version"], "revision": img["revision"]}
        save()
        if beats(st["containers"]["eregion-watch"]):
            beat()      # the new watch's first beat, at its start
'''

# FL1 (#540): the agent's wall clock, and the fake watch's (its beat), in these tests — the
# system's monotonic clock from a base taken once per H0. The health compared the beat's mtime
# with `since`, a time.time() taken before the switch: two readings of CLOCK_REALTIME, here as
# little as 14 ms apart (measured: the fake switch is quick). That clock can be set back (WSL2
# does it, about 65 ms every 30 s, measured), and the kernel stamps a file with its coarse clock
# (up to 25 ms behind time.time(), measured): the beat, written after the switch, read as from
# before it — “No watch heartbeat since the switch”, H0 sent back. H1d (#549): the health
# now asks another beat than the one there once the switch has returned (its inode, its mtime in
# ns), and no longer reads the wall clock for it; the clock stays, for `since` (the journals
# read) and for the tests that set it back on purpose (FAKE_CLOCK_BACK_S). The fake watch beats
# as the real one, by a rename: at its start, then at each look of the health (a real watch beats
# about every minute). On H0, the agent runs unchanged: only these tests inject the clock.
# The launcher also makes fake rule checks wait for the child's result. The module still runs
# as a script with its own __file__, sys.argv and exit code.
CLOCK = r'''"""The CD as on H0, its time.time() and time.time_ns() on FAKE_CLOCK_BASE_NS + CLOCK_MONOTONIC (FL1),
set back by what FAKE_CLOCK_STEP holds (ns), when it holds anything (H1d)."""
import os, runpy, subprocess, sys, time
from pathlib import Path
base, step = int(os.environ["FAKE_CLOCK_BASE_NS"]), Path(os.environ["FAKE_CLOCK_STEP"])
time.time_ns = lambda: base + time.monotonic_ns() - (int(step.read_text()) if step.exists() else 0)
time.time = lambda: time.time_ns() / 1e9

run = subprocess.run
def run_on_fake_host(args, **kwargs):
    # A fake rules result is ready when the child exits, regardless of runner scheduling.
    # Keep the real cutoff for the test that deliberately hangs the fake check.
    if args[:2] == ["docker", "exec"] and not os.environ.get("FAKE_REAL_RULES_TIMEOUT"):
        kwargs.pop("timeout", None)
    return run(args, **kwargs)

subprocess.run = run_on_fake_host
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def _git(cwd, env, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


class H0:
    """origin + a clone deployed on v0.3.1 (c1); v0.4.0 (c2) published on main; v0.9.9 off main."""

    def __init__(self, tmp_path, fake, *, c2_files=None, signer=SIGNER):
        self.tmp, self.fake = tmp_path, fake
        c2_files = dict(c2_files or {})
        # SEC19 (R-13): an attestation carried by a release is signed by `signer` (None: unsigned),
        # unless the test gives its own bundle.
        att = c2_files.get("requirements/harness.json")
        if att is not None and signer and "requirements/harness.json.sigstore.json" not in c2_files:
            c2_files["requirements/harness.json.sigstore.json"] = blob_bundle(att.encode(), signer)
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "EREGION_", "FAKE_"))}
        self.env.update({"HOME": str(self.home), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                         "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
        origin, work, self.vm = tmp_path / "origin.git", tmp_path / "work", self.home / "eregion"
        self.origin = origin
        _git(tmp_path, self.env, "init", "-q", "--bare", "-b", "main", str(origin))
        _git(tmp_path, self.env, "init", "-q", "-b", "main", str(work))
        files = {"requirements/glorfindel.txt": "litellm==1.86.1\n",
                 "eregion_core/models.py": f'DEFAULT_LLM_MODEL = "{MODEL}"\n',
                 "docker-compose.yml": "services: {}\n", "glorfindel/Dockerfile": "FROM scratch\n", "app.py": "V = 1\n"}
        self.commits = {}
        for name, change in (("c1", {}), ("c2", {"app.py": "V = 2\n", **(c2_files or {})})):
            for rel, text in {**files, **change}.items():
                (work / rel).parent.mkdir(parents=True, exist_ok=True)
                (work / rel).write_text(text)
            _git(work, self.env, "add", "-A")
            _git(work, self.env, "commit", "-q", "-m", name)
            self.commits[name] = _git(work, self.env, "rev-parse", "HEAD")
            files.update(change)
        _git(work, self.env, "tag", "v0.3.1", self.commits["c1"])
        _git(work, self.env, "tag", "v0.4.0", self.commits["c2"])
        _git(work, self.env, "checkout", "-q", "-b", "side")
        (work / "app.py").write_text("V = 'side'\n")
        _git(work, self.env, "commit", "-qam", "side")
        self.commits["side"] = _git(work, self.env, "rev-parse", "HEAD")
        _git(work, self.env, "tag", "v0.9.9")
        _git(work, self.env, "remote", "add", "origin", str(origin))
        _git(work, self.env, "push", "-q", "origin", "main", "--tags")
        _git(tmp_path, self.env, "clone", "-q", str(origin), str(self.vm))
        _git(self.vm, self.env, "-c", "advice.detachedHead=false", "checkout", "-q", "--detach", self.commits["c1"])
        (self.vm / ".env").write_text("EREGION_CONSOLE_TOKEN=tok\n" + H0_SIGNER_ENV)
        (self.vm / "glorfindel-config.yaml").write_text("autonomy: {}\n")
        # The agent, installed as make imladris-cd-install does.
        self.cd = self.home / ".eregion-cd"
        self.cd.mkdir()
        for src in (AGENT, ROOT / "infra" / "glorfindel-host" / "deploy.sh", ROOT / "scripts" / "notify_discord.py",
                    ROOT / "glorfindel" / "chat_text.py"):
            shutil.copy(src, self.cd / src.name)
        # CI3: the fake cosign as the installed one, published_image.py pinned to it (this copy only).
        self.sig = Sigstore(self.cd / "cosign", tmp_path / "cosign.json", tmp_path / "cosign.log")
        self.pinned = PUBLISHED.read_text().replace(COSIGN_SHA, self.sig.sha256)
        (self.cd / "published_image.py").write_text(self.pinned)
        (self.cd / "discord.env").write_text(
            f"EREGION_DISCORD_WEBHOOK_DEPLOY={fake.base}/api/webhooks/9/{SECRET}\nEREGION_DISCORD_MENTION=42\n")
        (self.cd / "installed-from").write_text(self.commits["c1"] + "\n")   # installed while v0.3.1 ran
        # docker: v0.3.1 runs.
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        # CI10a (L14): `-S`, no site — the fake needs the standard library only, and the file
        # starts it about 4 300 times: some 3 ms each.
        (bin_dir / "docker").write_text(FAKE_DOCKER.replace("#!PYTHON", f"#!{sys.executable} -S"))
        (bin_dir / "docker").chmod(0o755)
        self.clock = tmp_path / "clock" / "clock.py"
        self.clock.parent.mkdir()
        self.clock.write_text(CLOCK)
        self.state, self.log = tmp_path / "docker.json", tmp_path / "docker.log"
        self.registry = tmp_path / "registry.json"
        self.registry.write_text("{}")
        c1 = self.commits["c1"]
        running = {"status": "running", "restarts": 0, "version": "v0.3.1", "revision": c1}
        self.state.write_text(json.dumps({
            "images": {"eregion-glorfindel:v0.3.1": {"version": "v0.3.1", "revision": c1, "n": 0},
                       "eregion-glorfindel": {"version": "v0.3.1", "revision": c1, "n": 0}},
            "containers": {n: dict(running) for n in ("eregion-watch", "eregion-war-room", "eregion-bot")}}))
        self.log.write_text("")
        self.heartbeat = self.home / ".glorfindel" / "watch_heartbeat"
        self.env.update({
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_DOCKER_STATE": str(self.state), "FAKE_DOCKER_LOG": str(self.log), "FAKE_HEARTBEAT": str(self.heartbeat),
            "EREGION_CD_HOME": str(self.cd), "EREGION_CD_REPO": str(self.vm), "EREGION_CD_GITHUB_REPO": "o/r",
            "EREGION_CD_REPO_URL": str(origin),             # SEC-C: the repository's current name, here
            "EREGION_CD_GITHUB_API": f"{fake.base}/gh", "EREGION_CD_CONSOLE": f"{fake.base}/console",
            "EREGION_CD_HEARTBEAT": str(self.heartbeat), "EREGION_CD_HEALTH_S": "0.2", "EREGION_CD_STEP_S": "0.05",
            "EREGION_DISCORD_ENV": os.devnull, "EREGION_REGISTRY_API": f"{fake.base}/registry",
            "FAKE_REGISTRY_IMAGES": str(self.registry), **self.sig.env(),
            "FAKE_CLOCK_BASE_NS": str(time.time_ns() - time.monotonic_ns()),
            "FAKE_CLOCK_STEP": str(tmp_path / "clock" / "step")})
        fake.console_token = "tok"
        # SEC-G (V-38): the repository's API names a tag's commit as its origin holds it (a test that wants
        # them to differ sets fake.gh["tag_refs"]).
        fake.tag_resolver = self.api_tag
        self.digest = self.image("c2", "v0.4.0")
        self.publish("v0.4.0")

    def api_tag(self, tag):
        res = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}"], cwd=self.origin,
                             env=self.env, capture_output=True, text=True)
        return {"type": "commit", "sha": res.stdout.strip()} if res.returncode == 0 else None

    def image(self, commit, version, *, sign=True, **over):
        """The image publish.yml would push for a commit: in the registry under sha-<commit>, its
        labels for docker pull, signed and attested (`over`: another signer, or another commit)."""
        commit = self.commits.get(commit, commit)
        n = len(json.loads(self.registry.read_text()))
        digest = self.fake.image(GHCR_REPO, f"sha-{commit}", {"schemaVersion": 2, "n": n, "commit": commit,
                                                              "config": {"digest": "sha256:" + "c" * 64}})
        reg = json.loads(self.registry.read_text())
        reg[f"ghcr.io/{GHCR_REPO}@{digest}"] = {"version": over.pop("label_version", version),
                                                "revision": over.pop("label_revision", commit)}
        self.registry.write_text(json.dumps(reg))
        if sign:
            self.sig.publish(f"ghcr.io/{GHCR_REPO}", digest, "o/r", commit, **over)
        return digest

    def publish(self, tag):
        """The release the App drafted and Jonathan published: its author, the App, as GitHub says it."""
        self.fake.gh["release"] = {"tag_name": tag, "html_url": f"https://example.invalid/releases/{tag}",
                                   "author": dict(THE_APP)}

    def run(self, mode="run", *args, **env):
        return subprocess.run([sys.executable, str(self.clock), str(self.cd / "eregion_cd.py"), mode, *args],
                              cwd=self.home,
                              env={**self.env, **env}, capture_output=True, text=True, timeout=120)

    def docker(self):
        return json.loads(self.state.read_text())

    def calls(self):
        return self.log.read_text().splitlines()

    def running(self):
        return {c["version"] for c in self.docker()["containers"].values()}

    def head(self):
        return _git(self.vm, self.env, "rev-parse", "HEAD")

    def posts(self):
        return [r["body"] for r in self.fake.requests if r["method"] == "POST" and SECRET in r["path"]]

    def outcome(self, tag):
        try:
            return json.loads((self.cd / "state.json").read_text())["outcomes"].get(tag, {}).get("result")
        except FileNotFoundError:
            return None


@pytest.fixture
def fake():
    f = FakeDiscord()
    yield f
    f.close()


@pytest.fixture
def h0(tmp_path, fake):
    return H0(tmp_path, fake)


def _titles(h0):
    return [p["embeds"][0]["title"] for p in h0.posts()]


def _alerts(h0):
    return [p for p in h0.posts() if p.get("content") == "<@42>"]


# ── the published release reaches H0 ──────────────────────────────────────────────

def test_a_published_release_is_verified_pulled_by_its_digest_switched_and_said(h0):
    """CI3: never built on H0 — the image the CI published, proven, pulled by its digest."""
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    c2 = h0.commits["c2"]
    assert h0.running() == {"v0.4.0"} and h0.head() == c2
    calls = h0.calls()
    assert not any(c.startswith("build") for c in calls)
    ref = f"ghcr.io/{GHCR_REPO}@{h0.digest}"
    pull = calls.index(f"pull -q {ref}")
    assert calls[pull + 1] == f"tag {ref} eregion-glorfindel:v0.4.0"         # the candidate only
    assert [c["args"][0] for c in [{"args": a} for a in h0.sig.calls()]] == ["verify", "verify-attestation"]
    preflight = [i for i, c in enumerate(calls) if c.startswith(("run --rm", "compose -f"))]
    switch = calls.index("tag eregion-glorfindel:v0.4.0 eregion-glorfindel")
    assert pull < min(preflight) and max(preflight) < switch
    assert json.loads((h0.cd / "state.json").read_text())["digests"] == {"v0.4.0": h0.digest}
    assert any("load_glorfindel_config" in c and "glorfindel-config.yaml:/app/glorfindel-config.yaml:ro" in c
               for c in calls)                                         # H0's config, under A3
    assert [t.split(" ")[0] for t in _titles(h0)] == ["🚀", "✅"] and not _alerts(h0)
    assert h0.outcome("v0.4.0") == "deployed"


def test_origin_is_pointed_at_the_current_name_before_the_fetch_said_once(h0):
    """SEC-C (audit of 06/11, V-29): Imladris was cloned under the former name, which no longer holds
    the release's tag. The CD points origin at the current name (REPO_URL) before its fetch, says it
    once — the journal, #deploy without the mention — then deploys; the switch's deploy.sh gets the
    same name. Without it, the tag would never be found."""
    former = h0.tmp / "former.git"
    _git(h0.tmp, h0.env, "clone", "-q", "--bare", str(h0.origin), str(former))
    _git(former, h0.env, "tag", "-d", "v0.4.0")
    _git(h0.vm, h0.env, "tag", "-d", "v0.4.0")
    _git(h0.vm, h0.env, "remote", "set-url", "origin", str(former))
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert _git(h0.vm, h0.env, "remote", "get-url", "origin") == str(h0.origin)
    assert f"Imladris repository origin: {former} → {h0.origin}" in res.stdout
    assert h0.running() == {"v0.4.0"} and h0.head() == h0.commits["c2"]
    titles = _titles(h0)
    assert titles[0] == "ℹ️ The Imladris repository origin points to the current repository name" and not _alerts(h0)
    assert [t.split(" ")[0] for t in titles[1:]] == ["🚀", "✅"]
    h0.fake.requests.clear()
    h0.publish("v0.4.0")
    assert h0.run().returncode == 0 and h0.posts() == []                  # said once


def test_the_current_name_is_the_agent_s_default_and_reaches_its_switch():
    text = AGENT.read_text(encoding="utf-8")
    assert 'REPO_URL = os.environ.get("EREGION_CD_REPO_URL") or f"https://github.com/{SLUG}.git"' in text
    run_pass = text.split("def run_pass(", 1)[1]
    assert run_pass.index("    point_origin(state)\n") < run_pass.index('git("fetch", "-q", "--tags", "--force", "origin")')
    activate = text.split("def activate(", 1)[1].split("\n\n", 1)[0]
    assert '"EREGION_REPO_URL": REPO_URL' in activate


# IR1cj (review r1): a deploy.sh that succeeds and says, on its way, that identity was not started again — the
# real one, then those lines, as deploy.sh writes them (its gesture's lines marked « ⚠ (identity_host.sh start) »).
_DEPLOY_SAYS = """#!/bin/bash
bash "$(dirname "$0")/deploy-real.sh" "$@" || exit $?
if [ "$1" = --activate ]; then
  echo "⚠ (identity_host.sh start) ✗ the probe of the token point from eregion-notoken said 10.1.2.3: nothing started." >&2
  echo "⚠ identity ran before the deployment and was not started again (its gesture refused, above): it stays stopped — make imladris-identity-start (IR1cj)" >&2
fi
"""


def test_the_warnings_of_a_switch_that_succeeds_reach_the_journal_and_identitys_deploy(h0):
    """M9780 (IR1cj, review r1): deploy.sh --activate exits 0 while identity stays stopped — its « ⚠ » lines are
    copied to the journal (make imladris-cd-status), the gesture's explanation with them; identity's own line goes
    to #deploy too, in orange, without the mention — never the gesture's lines, which may name the infrastructure."""
    (h0.cd / "deploy.sh").rename(h0.cd / "deploy-real.sh")
    (h0.cd / "deploy.sh").write_text(_DEPLOY_SAYS)
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
    journal = res.stdout.splitlines()
    at = journal.index("deploy.sh --activate v0.4.0 said on its way:")
    assert journal[at + 1].startswith("⚠ (identity_host.sh start) ✗ the probe of the token point")
    assert journal[at + 2].startswith("⚠ identity ran before the deployment and was not started again")
    (said,) = [p for p in h0.posts() if p["embeds"][0]["title"] == "⚠️ Imladris: identity after the switch to v0.4.0"]
    assert said["embeds"][0]["color"] == 0xF76B15 and said.get("content") != "<@42>"
    assert said["embeds"][0]["description"].startswith("identity ran before the switch and its gesture refused")
    assert "10.1.2.3" not in json.dumps(h0.posts(), ensure_ascii=False)
    assert [t.split(" ")[0] for t in _titles(h0)] == ["🚀", "⚠️", "✅"] and not _alerts(h0)


# IR1cj (review r2): #deploy gets the CD's own words. deploy.sh's three fixed messages about identity, as the CD
# knows them, each with the constant text it says instead (read from the agent's source, never from a run).
def _identity_said() -> dict:
    tree = ast.parse(AGENT.read_text(encoding="utf-8"))
    (node,) = [n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "IDENTITY_SAID"]
    return ast.literal_eval(node.value)


def _deploy_says(h0, *lines: str) -> None:
    """deploy.sh --activate succeeds, then writes these lines to stderr, byte for byte (printf '%s\\n')."""
    (h0.cd / "deploy.sh").rename(h0.cd / "deploy-real.sh")
    said = "".join(f"  printf '%s\\n' {shlex.quote(ln)} >&2\n" for ln in lines)
    (h0.cd / "deploy.sh").write_text('#!/bin/bash\nbash "$(dirname "$0")/deploy-real.sh" "$@" || exit $?\n'
                                     f'if [ "$1" = --activate ]; then\n{said}fi\n', encoding="utf-8")


def _identity_posts(h0) -> list:
    return [p for p in h0.posts() if p["embeds"][0]["title"].startswith("⚠️ Imladris: identity after the switch")]


def test_the_cd_knows_deploy_sh_s_three_messages_word_for_word():
    """The keys the CD recognizes are deploy.sh's messages, exactly as it echoes them — never a line it no longer
    writes; and the CD's text is its own, never the message it recognized."""
    deploy = (ROOT / "infra" / "glorfindel-host" / "deploy.sh").read_text(encoding="utf-8")
    said = _identity_said()
    assert len(said) == 3
    for known, text in said.items():
        assert f'echo "{known}" >&2' in deploy
        assert text != known and "⚠" not in text


@pytest.mark.parametrize("cut", ["\r", "\u0085", " "], ids=["CR", "NEL", "LS"])
def test_a_line_of_the_gesture_never_forges_identity_s_message_in_deploy(h0, cut):
    """M9802 (IR1cj, review r2): the gesture's output (docker logs, compose's errors) can split a line of its own —
    text=True turns \\r into \\n, splitlines() cuts on NEL and U+2028 — into one that starts « ⚠ identity ». The CD
    recognizes only a line equal to one of its three messages whole: the forged one, and a known message followed
    by more words, stay in the journal; nothing of them reaches #deploy."""
    known = next(iter(_identity_said()))
    _deploy_says(h0, f"⚠ (identity_host.sh start) x{cut}⚠ identity forged [a](https://lure.invalid)",
                 f"⚠ (identity_host.sh start) y{cut}{known} [b](https://lure.invalid)",
                 f"{known} [c](https://lure.invalid)")
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert "⚠ identity forged [a](https://lure.invalid)" in res.stdout          # the journal keeps all
    assert _identity_posts(h0) == []
    posted = json.dumps(h0.posts(), ensure_ascii=False)
    assert "forged" not in posted and "lure.invalid" not in posted
    assert [t.split(" ")[0] for t in _titles(h0)] == ["🚀", "✅"]


@pytest.mark.parametrize("which", [0, 1, 2], ids=["not-known", "refused", "no-gesture"])
def test_each_fixed_message_says_the_cd_s_own_constant_text(h0, which):
    """M9803 (IR1cj, review r2): each of deploy.sh's three messages, recognized, puts in #deploy the CD's constant
    text for it — never the line read; the same message twice is said once."""
    known, text = list(_identity_said().items())[which]
    _deploy_says(h0, known, known)
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    (said,) = _identity_posts(h0)
    assert said["embeds"][0]["title"] == "⚠️ Imladris: identity after the switch to v0.4.0"
    assert said["embeds"][0]["description"] == text
    assert said["embeds"][0]["color"] == 0xF76B15 and said.get("content") != "<@42>"


def test_a_switch_that_says_nothing_adds_nothing(h0):
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert "said on its way" not in res.stdout and not any("identity" in t for t in _titles(h0))


def test_what_runs_already_does_nothing(h0):
    h0.publish("v0.3.1")
    assert h0.run().returncode == 0
    assert h0.calls() and all(c.startswith("inspect -f ") for c in h0.calls())   # the three containers read
    assert h0.posts() == []


def test_an_older_release_is_refused_said_once_and_never_deployed(h0):
    """SEC12: an older release made “latest” (by whoever can publish one) never takes H0 back:
    refused, said with the mention, the way back named; not tried again."""
    assert h0.run().returncode == 0
    h0.fake.requests.clear()
    h0.publish("v0.3.1")
    res = h0.run()
    assert res.returncode == 1 and "older" in res.stdout
    assert h0.running() == {"v0.4.0"} and h0.head() == h0.commits["c2"]
    said = _alerts(h0)[0]["embeds"][0]["description"]
    assert "v0.3.1 is older than v0.4.0" in said and "make imladris-cd-rollback TAG=v0.3.1" in said
    assert h0.outcome("v0.3.1") == "refused"
    assert h0.run().returncode == 0 and len(h0.posts()) == 1              # said once
    assert h0.running() == {"v0.4.0"}


def _on_main(h0, name, tag):
    """A commit on main, tagged and published with its image."""
    work = h0.tmp / "work"
    _git(work, h0.env, "checkout", "-q", "main")
    (work / "app.py").write_text(f"V = {name!r}\n")
    _git(work, h0.env, "commit", "-qam", name)
    h0.commits[name] = _git(work, h0.env, "rev-parse", "HEAD")
    _git(work, h0.env, "tag", tag)
    _git(work, h0.env, "push", "-q", "origin", "main", "--tags")
    h0.image(name, tag)
    h0.publish(tag)


def test_a_lower_version_on_a_newer_commit_is_refused(h0):
    """SEC12: the version too, not the commit alone — v0.2.0 tagged after v0.4.0 ran."""
    assert h0.run().returncode == 0
    _on_main(h0, "c3", "v0.2.0")
    assert h0.run().returncode == 1 and h0.running() == {"v0.4.0"}
    assert "v0.2.0 is older than v0.4.0" in _alerts(h0)[-1]["embeds"][0]["description"]


def test_a_higher_version_on_an_older_commit_is_refused(h0):
    """SEC12: a “newer” release whose commit precedes what runs is older code: refused."""
    assert h0.run().returncode == 0
    work = h0.tmp / "work"
    _git(work, h0.env, "tag", "v0.5.0", h0.commits["c1"])
    _git(work, h0.env, "push", "-q", "origin", "--tags")
    h0.publish("v0.5.0")
    assert h0.run().returncode == 1 and h0.running() == {"v0.4.0"}
    assert "predates v0.4.0, currently running" in _alerts(h0)[-1]["embeds"][0]["description"]


def _published_back(h0):
    """v0.4.0 runs; v0.3.1 published, its image too."""
    assert h0.run().returncode == 0
    h0.image("c1", "v0.3.1")
    h0.fake.gh["releases"]["v0.3.1"] = {"tag_name": "v0.3.1", "html_url": "https://example.invalid/releases/v0.3.1",
                                        "prerelease": False, "draft": False, "author": dict(THE_APP)}
    h0.fake.requests.clear()


def test_the_way_back_asked_on_h0_is_verified_deployed_and_the_release_left_stays_behind(h0):
    _published_back(h0)
    res = h0.run("rollback", "v0.3.1")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    assert h0.outcome("v0.3.1") == "deployed" and h0.outcome("v0.4.0") == "rolled back"
    start = next(p for p in h0.posts() if p["embeds"][0]["title"].startswith("🚀"))
    assert "Rollback requested on Imladris: v0.4.0 → v0.3.1" in start["embeds"][0]["description"]
    assert [c[0] for c in h0.sig.calls()].count("verify") >= 2       # verified as any release
    # The timer's next pass: the latest release is still v0.4.0 — left behind, never taken up.
    assert h0.run().returncode == 0 and h0.running() == {"v0.3.1"}
    # retry (or a new release) takes it up again.
    assert h0.run("retry").returncode == 0 and h0.running() == {"v0.4.0"}


def test_a_way_back_to_a_release_not_published_moves_nothing(h0):
    assert h0.run().returncode == 0
    h0.image("c1", "v0.3.1")                    # the image is there, the release is not (a draft: 404)
    res = h0.run("rollback", "v0.3.1")
    assert res.returncode == 1 and "No published release for v0.3.1" in res.stdout
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"


@pytest.mark.parametrize("flags", [{"prerelease": True}, {}, {"prerelease": False, "draft": True}])
def test_a_way_back_to_a_pre_release_moves_nothing(h0, flags):
    """The way back goes to a published release only: a pre-release (or an answer that does not say)
    is refused."""
    assert h0.run().returncode == 0
    h0.image("c1", "v0.3.1")
    h0.fake.gh["releases"]["v0.3.1"] = {"tag_name": "v0.3.1", "html_url": "", **flags}
    res = h0.run("rollback", "v0.3.1")
    assert res.returncode == 1 and "prerelease" in res.stdout
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"


def test_a_way_back_is_asked_for_one_tag_written_out(h0):
    assert h0.run("rollback").returncode == 2 and h0.run("rollback", "v0.3.1", "x").returncode == 2
    assert h0.run("rollback", "../v0.3.1").returncode == 2
    assert h0.running() == {"v0.3.1"} and h0.posts() == []


def test_the_way_back_is_still_judged_by_its_health(h0):
    """Older, asked, and sick: back on what ran, which is not marked left behind."""
    _published_back(h0)
    h0.fake.console_status = 500
    assert h0.run("rollback", "v0.3.1").returncode == 1
    assert h0.outcome("v0.4.0") == "deployed"
    assert h0.outcome("v0.3.1") in ("rolled back", "rollback failed")


def test_a_cut_way_back_taken_up_leaves_the_release_behind(h0):
    """The way back, cut after its switch: the next pass takes it up — and still leaves v0.4.0."""
    _published_back(h0)
    assert h0.run("rollback", "v0.3.1").returncode == 0
    state = json.loads((h0.cd / "state.json").read_text())
    state["outcomes"]["v0.3.1"].update(result="switching", **{"from": "v0.4.0", "asked": True, "at": 0, "url": ""})
    state["outcomes"]["v0.4.0"] = {"result": "deployed", "why": "", "at": 0}
    (h0.cd / "state.json").write_text(json.dumps(state))
    h0.heartbeat.write_text("x")
    assert h0.run().returncode == 0
    assert h0.outcome("v0.3.1") == "deployed" and h0.outcome("v0.4.0") == "rolled back"


# ── SEC12: the tag rule, read without a token ────────────────────────────────────────

def test_the_tag_rule_seen_is_said_with_the_start(h0):
    assert h0.run().returncode == 0
    start = next(p for p in h0.posts() if p["embeds"][0]["title"].startswith("🚀"))
    assert "🔒 v0.4.0 protected by rule “tags v\\*”" in start["embeds"][0]["description"]   # escaped
    assert not _alerts(h0)


def test_a_missing_tag_rule_refuses_the_release_said_with_the_mention_once(h0):
    """SEC-G (audit of 13/11, V-07): a tag no active rule reserves could have been made by whoever writes
    the repository — refused, remembered, never deployed; said once, with the mention."""
    h0.fake.gh["rulesets"] = []
    res = h0.run()
    assert res.returncode == 1 and h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "refused"
    (said,) = _alerts(h0)
    assert said["embeds"][0]["title"].startswith("⛔ v0.4.0 rejected")
    assert "No active repository rule protects its tag" in said["embeds"][0]["description"]
    assert "Settings → Rules" in said["embeds"][0]["description"]
    assert not any(c.startswith(("pull", "tag ")) for c in h0.calls())          # nothing pulled, nothing moved
    assert h0.run().returncode == 0 and len(h0.posts()) == 1                  # said once, not tried again


def test_a_tag_rule_that_cannot_be_read_holds_the_release_said_once_then_deploys(h0):
    """Unreadable (a 404 without a token, a network error): the release waits — never deployed without
    the rule seen, never remembered as refused; said once with the mention; deployed once it reads."""
    h0.fake.gh["rulesets"] = None                 # 404: what GitHub may show without a token
    assert h0.run().returncode == 0 and h0.running() == {"v0.3.1"}
    assert h0.outcome("v0.4.0") is None
    (said,) = _alerts(h0)
    assert "waiting: its tag rule could not be read" in said["embeds"][0]["title"]
    assert h0.run().returncode == 0 and len(_alerts(h0)) == 1                 # said once
    h0.fake.gh["rulesets"] = [_ruleset(name="tags v*")]
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}


def test_check_refuses_a_missing_tag_rule(h0):
    h0.fake.gh["rulesets"] = []
    assert h0.run("check").returncode == 1
    assert any(t.startswith("⛔ Dry run: v0.4.0 would be rejected") for t in _titles(h0)) and not _alerts(h0)


# ── SEC-G (audit of 13/11, V-07, V-38): the tag v<semver>, its rule, the API's commit ───────────────────

@pytest.mark.parametrize("tag", ["0.4.1", "release-0.4.1", "v0.4.1-rc1", "v00.4.1", "V0.4.1"])
def test_a_release_whose_tag_is_not_v_semver_is_refused_before_anything_is_fetched(h0, tag):
    """“0.4.1” without its “v”: no rule reserves it (the rule of the tags holds v*), and its version
    used to pass the floor. Refused with the mention, remembered — nothing fetched, nothing pulled."""
    _on_main(h0, "c3", tag)
    fetched = h0.fake.requests[:]
    res = h0.run()
    assert res.returncode == 1 and h0.running() == {"v0.3.1"} and h0.outcome(tag) == "refused"
    (said,) = _alerts(h0)
    assert "does not match v<major>.<minor>.<patch>" in said["embeds"][0]["description"]
    asked = [r["path"] for r in h0.fake.requests[len(fetched):]]
    assert not any("/check-runs" in a or "/registry" in a for a in asked) and not h0.sig.calls()
    assert h0.head() == h0.commits["c1"]


@pytest.mark.parametrize("author", [THE_APP, {"login": "someone", "id": 3, "type": "User"}, None])
def test_a_release_the_app_drafted_and_jonathan_published_deploys_whatever_its_author(h0, author):
    """Jonathan's decision of 18/11: the author is never read — GitHub keeps the App as the author of the
    draft it created, published by Jonathan; the rule of the tags, which the App cannot pass, holds."""
    if author is None:
        h0.fake.gh["release"].pop("author")
    else:
        h0.fake.gh["release"]["author"] = dict(author)
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"} and not _alerts(h0)


def test_a_way_back_to_a_tag_no_rule_reserves_is_refused(h0):
    """SEC12's way back, asked on Imladris, follows the same rule: a tag no active rule reserves refused."""
    _published_back(h0)
    h0.fake.gh["rulesets"] = [_ruleset(conditions={"ref_name": {"include": ["refs/tags/v*"],
                                                                "exclude": ["refs/tags/v0.3.*"]}})]
    res = h0.run("rollback", "v0.3.1")
    assert res.returncode == 1 and h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
    assert "No active repository rule protects its tag" in _alerts(h0)[0]["embeds"][0]["description"]


def test_a_way_back_to_a_tag_not_v_semver_is_refused_as_unreadable(h0):
    assert h0.run().returncode == 0
    res = h0.run("rollback", "0.3.1")
    assert res.returncode == 2 and "v<major>.<minor>.<patch>" in res.stdout and h0.running() == {"v0.4.0"}


def test_a_tag_whose_commit_the_api_names_otherwise_is_refused(h0):
    """V-38: the origin of Imladris (the former name, a mirror) says which commit a tag is; the
    repository's API, at its current name, decides. They differ: refused, nothing pulled."""
    h0.fake.gh["tag_refs"]["v0.4.0"] = {"type": "commit", "sha": h0.commits["c1"]}
    res = h0.run()
    assert res.returncode == 1 and h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "refused"
    said = _alerts(h0)[0]["embeds"][0]["description"]
    assert f"Its tag points to {h0.commits['c1'][:12]} on the repository API" in said and not h0.sig.calls()


def test_a_tag_the_api_does_not_find_yet_waits_then_deploys(h0):
    """A 404 on the tag's ref (GitHub's replicas lag behind a publication): the pass waits, nothing
    pulled, nothing remembered as refused, nothing said; the next pass that reads it deploys."""
    real = h0.fake.tag_resolver
    h0.fake.tag_resolver = lambda tag: None
    res = h0.run()
    assert res.returncode == 0 and "cannot read its tag from the repository API yet" in res.stdout
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") is None and not h0.posts() and not h0.sig.calls()
    h0.fake.tag_resolver = real
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}


def test_an_annotated_tag_whose_object_is_not_found_yet_waits(h0):
    h0.fake.gh["tag_refs"]["v0.4.0"] = {"type": "tag", "sha": "a" * 40}
    assert h0.run().returncode == 0 and h0.outcome("v0.4.0") is None and h0.running() == {"v0.3.1"}
    h0.fake.gh["tag_objects"]["a" * 40] = {"object": {"type": "commit", "sha": h0.commits["c2"]}}
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}


@pytest.mark.parametrize("obj, objects", [
    ({"type": "blob", "sha": "b" * 40}, {}),                                       # names no commit
    ({"type": "commit", "sha": "not-a-sha"}, {}),
    ({"type": "tag", "sha": "a" * 40}, {"a" * 40: {"object": {"type": "tag", "sha": "c" * 40}},
                                       "c" * 40: {"object": {"type": "commit", "sha": "d" * 40}}}),   # a tag of a tag
])
def test_an_api_answer_that_names_no_commit_is_refused(h0, obj, objects):
    h0.fake.gh["tag_refs"]["v0.4.0"] = obj
    h0.fake.gh["tag_objects"].update(objects)
    assert h0.run().returncode == 1 and h0.outcome("v0.4.0") == "refused"
    assert "from the repository API" in _alerts(h0)[0]["embeds"][0]["description"]


def test_an_annotated_tag_is_followed_to_its_commit_on_the_api(h0):
    h0.fake.gh["tag_refs"]["v0.4.0"] = {"type": "tag", "sha": "a" * 40}
    h0.fake.gh["tag_objects"]["a" * 40] = {"object": {"type": "commit", "sha": h0.commits["c2"]}}
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}


@pytest.mark.parametrize("tag, ok", [
    ("v0.6.1", True), ("v1.0.0", True), ("v0.10.0", True), ("v10.20.30", True),
    ("0.6.1", False), ("v0.6", False), ("v0.6.1.2", False), ("v0.06.1", False), ("v0.6.1-rc1", False),
    ("v0.6.1+x", False), ("vv0.6.1", False), (" v0.6.1", False), ("v0.6.1\n", False), ("", False),
])
def test_the_only_tag_deployed_is_v_semver(agent, tag, ok):
    assert (agent.re.fullmatch(agent.TAG_RE, tag) is not None) is ok
    assert (agent.version_of(tag) is not None) is ok


def _ruleset(**over):
    r = {"id": 11, "name": "tags", "target": "tag", "enforcement": "active",
         "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}},
         "rules": [{"type": "creation"}, {"type": "update"}, {"type": "deletion"}]}
    r.update(over)
    return r


@pytest.mark.parametrize("rulesets, seen", [
    ([_ruleset()], "held"),
    ([_ruleset(conditions={"ref_name": {"include": ["~ALL"], "exclude": []}})], "held"),
    ([_ruleset(enforcement="evaluate")], "absent"),                       # watched, not enforced
    ([_ruleset(target="branch")], "absent"),
    ([_ruleset(conditions={"ref_name": {"include": ["refs/tags/release-*"], "exclude": []}})], "absent"),
    ([_ruleset(conditions={"ref_name": {"include": ["refs/tags/v*"], "exclude": ["refs/tags/v0.4.*"]}})], "absent"),
    ([_ruleset(rules=[{"type": "creation"}, {"type": "update"}])], "absent"),   # deletion left open
    ([_ruleset(rules=[{"type": "deletion"}, {"type": "update"}])], "absent"),   # creation left open
    ([_ruleset(id="11")], "absent"),
    ([_ruleset(enforcement="disabled"), _ruleset(id=12)], "held"),
    (None, "unknown"),
    ({"message": "Not Found"}, "unknown"),
])
def test_the_tag_rule_covers_the_tag_and_forbids_its_creation_update_and_deletion(agent, monkeypatch, rulesets, seen):
    def github(path):
        if path.startswith("/rulesets?"):
            if rulesets is None or isinstance(rulesets, dict):
                return rulesets
            return [{k: v for k, v in r.items() if k not in ("conditions", "rules")} for r in rulesets]
        return next((r for r in rulesets if str(r["id"]) == path.rsplit("/", 1)[1]), None)
    monkeypatch.setattr(agent, "github", github)
    assert agent.tag_rule("v0.4.10")[0] == seen


def test_a_tag_rule_unreadable_on_the_way_is_unknown_never_an_error(agent, monkeypatch):
    def github(path):
        raise agent.Quiet("GitHub API: HTTP 403")
    monkeypatch.setattr(agent, "github", github)
    assert agent.tag_rule("v0.4.10") == ("unknown", "Cannot read repository rules (GitHub API: HTTP 403)")


@pytest.mark.parametrize("tag, running, older", [
    ("v0.4.9", "v0.4.10", True), ("v0.4.10", "v0.4.9", False), ("v0.10.0", "v0.9.9", False),
    ("v1.0.0", "v0.99.99", False), ("v0.4.10", "v0.4.10", False), ("v0.3.9", "main", False),
    ("v0.4.10", "v1.0.0", True),
])
def test_versions_are_compared_as_numbers(agent, monkeypatch, tag, running, older):
    monkeypatch.setattr(agent, "ancestry", lambda a, b: False)
    assert bool(agent.older(tag, "c", running, "d")[0]) is older


# ── SEC12, after its review: never back by a reading that fails ─────────────────────

@pytest.mark.parametrize("tag, floor, older", [
    ("v0.3.9", {"tag": "v0.4.0", "commit": "e"}, True),       # under the floor, whatever runs
    ("v0.4.1", {"tag": "v0.4.0", "commit": "e"}, False),
    ("v0.3.9", None, False), ("v0.3.9", {"tag": 7}, False),
])
def test_the_floor_is_the_highest_version_deployed_whatever_runs(agent, monkeypatch, tag, floor, older):
    monkeypatch.setattr(agent, "ancestry", lambda a, b: False)
    assert bool(agent.older(tag, "c", "v0.3.1", "d", floor)[0]) is older


def test_a_commit_before_the_floors_is_older(agent, monkeypatch):
    monkeypatch.setattr(agent, "ancestry", lambda a, b: b == "e")
    why, readable = agent.older("v0.5.0", "c", "v0.3.1", "d", {"tag": "v0.4.0", "commit": "e"})
    assert readable and "predates v0.4.0, already deployed on Imladris" in why


def test_an_order_git_cannot_read_is_refused_never_taken_for_newer(agent, monkeypatch):
    """merge-base answers 128 (a commit the VM's repository does not know): refused, even when asked."""
    monkeypatch.setattr(agent, "git", lambda *a, **k: subprocess.CompletedProcess(a, 128, "", "fatal"))
    assert agent.ancestry("c", "d") is None
    why, readable = agent.older("v0.5.0", "c", "v0.4.0", "d")
    assert not readable and "Cannot order" in why
    monkeypatch.setattr(agent, "is_ancestor", lambda a, b: True)
    with pytest.raises(agent.Refused, match="Cannot order"):
        agent.verify("v0.5.0", "c", "d", {"outcomes": {}, "said": {}}, "v0.4.0", back_to="v0.5.0")


def test_the_floor_is_raised_by_a_deployment_and_never_lowered(agent):
    state = {}
    agent.raise_floor(state, "v0.4.0", "c2")
    agent.raise_floor(state, "v0.3.1", "c1")
    agent.raise_floor(state, "main", "c9")
    assert state["floor"] == {"tag": "v0.4.0", "commit": "c2"}
    agent.raise_floor(state, "v0.4.1", "c3")
    assert state["floor"] == {"tag": "v0.4.1", "commit": "c3"}


def test_a_deployment_raises_the_floor_and_a_way_back_keeps_it(h0):
    assert h0.run().returncode == 0
    floor = lambda: json.loads((h0.cd / "state.json").read_text())["floor"]   # noqa: E731
    assert floor() == {"tag": "v0.4.0", "commit": h0.commits["c2"]}
    h0.image("c1", "v0.3.1")
    h0.fake.gh["releases"]["v0.3.1"] = {"tag_name": "v0.3.1", "html_url": "", "prerelease": False,
                                        "author": dict(THE_APP)}
    assert h0.run("rollback", "v0.3.1").returncode == 0 and h0.running() == {"v0.3.1"}
    assert floor() == {"tag": "v0.4.0", "commit": h0.commits["c2"]}


def test_under_the_floor_is_refused_though_what_runs_is_older(h0):
    """H0 put back on v0.3.1 by hand after v0.4.0 ran: a v0.3.x release is still older."""
    assert h0.run().returncode == 0
    state = h0.docker()
    for c in state["containers"].values():
        c.update(version="v0.3.1", revision=h0.commits["c1"])
    h0.state.write_text(json.dumps(state))
    work = h0.tmp / "work"
    _git(work, h0.env, "tag", "v0.3.2", h0.commits["c2"])     # a lower tag on the floor's commit
    _git(work, h0.env, "push", "-q", "origin", "--tags")
    h0.publish("v0.3.2")
    assert h0.run().returncode == 1 and h0.running() == {"v0.3.1"}
    assert "older than v0.4.0, already deployed on Imladris" in _alerts(h0)[-1]["embeds"][0]["description"]


def test_what_runs_unreadable_is_refused_never_taken_for_older_than_anything(h0):
    state = h0.docker()
    state["containers"].pop("eregion-watch")
    h0.state.write_text(json.dumps(state))
    assert h0.run().returncode == 1 and h0.outcome("v0.4.0") == "refused"
    assert "Cannot identify what is running" in _alerts(h0)[-1]["embeds"][0]["description"]
    assert not any(c.startswith("pull") for c in h0.calls())


# ── verified first ─────────────────────────────────────────────────────────────────

def test_a_tag_off_main_is_refused_said_and_not_tried_again(h0):
    h0.publish("v0.9.9")
    assert h0.run().returncode == 1
    assert not any(c.startswith("build") for c in h0.calls())
    (alert,) = _alerts(h0)
    assert "tag is outside main" in alert["embeds"][0]["description"] and "flags" not in alert
    assert h0.outcome("v0.9.9") == "refused"
    h0.log.write_text("")
    assert h0.run().returncode == 0 and len(h0.posts()) == 1 and not any(c.startswith("build") for c in h0.calls())


# H1c (#518): the checks that hold a release — the seven the rule of main requires, and the job that
# publishes the image the CD pulls. Every other check is only said. CIJ1 (#1923): Azure's invariant
# machine in a job of its own, on both Pythons, required as the rest.
MACHINES = ("invariants (py3.11)", "invariants (py3.12)")
REQUIRED = ("lint + tests (py3.11)", "lint + tests (py3.12)", "terraform test (mock providers)",
            "image (annatar)", "image (glorfindel)", *MACHINES)
HOLDING = REQUIRED + ("publish (glorfindel)",)
MACOS = "tests (macOS, case-insensitive file system)"


def _check(name, conclusion="success", status="completed", app="github-actions"):
    """A check run, as GitHub lists it: made by GitHub Actions unless `app` names another."""
    return {"name": name, "status": status, "conclusion": conclusion if status == "completed" else None,
            "app": {"slug": app} if app else None}


def _checks(h0, *others, **over):
    """c2's checks: every holding one green unless `over` says otherwise (a conclusion, a status
    still running, or None: absent), and `others` beside them."""
    runs = []
    for name in HOLDING:
        state = over.get(name, "success")
        if state is None:
            continue
        runs.append(_check(name, status=state) if state in ("queued", "in_progress") else _check(name, state))
    h0.fake.gh["checks"][h0.commits["c2"]] = runs + list(others)


@pytest.mark.parametrize("name", HOLDING)
@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "timed_out"])
def test_a_required_check_red_or_cancelled_is_refused(h0, name, conclusion):
    """A check that holds, red or cancelled: refused as before H1c, said with the mention."""
    _checks(h0, **{name: conclusion})
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    desc = _alerts(h0)[0]["embeds"][0]["description"]
    assert "Required CI check failed" in desc and name in desc and h0.outcome("v0.4.0") == "refused"


@pytest.mark.parametrize("macos", [_check(MACOS, "cancelled"), _check(MACOS, status="queued"),
                                   _check(MACOS, "failure"), _check(MACOS, "startup_failure")])
def test_macos_cancelled_or_queued_without_a_runner_never_holds_a_release(h0, macos):
    """The 04/11 case: the 0.5.4's commit green but for macOS, cancelled for want of a runner. The
    release deploys; a red or cancelled macOS is said, in orange, without the mention."""
    _checks(h0, macos)
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed" and not _alerts(h0)
    told = [p for p in h0.posts() if "non-required" in p["embeds"][0]["title"]]
    if macos["status"] == "queued":       # still running: never waited for, nothing to say
        assert told == []
    else:
        (post,) = told
        assert MACOS in post["embeds"][0]["description"] and "informational" in post["embeds"][0]["description"]
        assert post.get("content") != "<@42>"
    assert f"“{MACOS}”" in res.stdout and "Informational" in res.stdout


def test_a_check_not_required_red_is_said_once_per_tag_never_holding_h0(h0):
    """Said in the pass that waits for a required one, and never again for that tag."""
    _checks(h0, _check("dependency advisories", "failure"), _check("core alone", "cancelled"),
            _check("notify"), **{"image (annatar)": "in_progress"})
    assert h0.run().returncode == 0 and h0.run().returncode == 0
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") is None
    titles = _titles(h0)
    assert titles == ["⚠️ v0.4.0: 2 non-required check(s) failed", "⏳ v0.4.0 is waiting for CI"]
    desc = h0.posts()[0]["embeds"][0]["description"]
    assert "dependency advisories" in desc and "core alone" in desc and "notify" not in desc
    _checks(h0, _check("dependency advisories", "failure"), _check("core alone", "cancelled"))
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}
    assert sum("non-required" in t for t in _titles(h0)) == 1 and not _alerts(h0)


def test_a_check_name_is_said_without_a_mention_a_link_or_markdown(h0):
    """Any app may name a check run (SEC6): what #deploy says of it mentions no one, links nowhere."""
    _checks(h0, _check("x <@42> @everyone [a](https://example.invalid) **b** `c`", "failure"),
            _check("see https://evil.example/login", "failure"), _check("on evil.example.org/x:y", "cancelled"))
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}
    (post,) = [p for p in h0.posts() if "non-required" in p["embeds"][0]["title"]]
    desc = post["embeds"][0]["description"]
    names = desc.rsplit(", sur ", 1)[0]                     # the names said; the CD's own words after
    assert not any(c in names for c in "<@[]*`:/") and not _alerts(h0)
    assert "https://" not in desc and "example.invalid" not in desc and "evil.example" not in desc
    assert desc.count("‹url›") == 2 and "‹host›" in desc and "3 non-required check(s)" in post["embeds"][0]["title"]


def test_a_required_check_completed_without_a_green_conclusion_is_refused_never_taken_for_green(h0):
    """No conclusion, or one this agent does not know: the CD never fails open."""
    for conclusion in (None, "weird"):
        h0.fake.requests.clear()
        (h0.cd / "state.json").unlink(missing_ok=True)
        _checks(h0, **{"image (glorfindel)": "success"})
        h0.fake.gh["checks"][h0.commits["c2"]][4]["conclusion"] = conclusion
        assert h0.run().returncode == 1, conclusion
        _nothing_moved(h0)
        assert "without a passing conclusion" in _refusal(h0)[1] and "image (glorfindel)" in _refusal(h0)[1]


@pytest.mark.parametrize("twice, refused", [
    ((_check("lint + tests (py3.12)", "failure"), _check("lint + tests (py3.12)")), True),
    ((_check("lint + tests (py3.12)"), _check("lint + tests (py3.12)", "cancelled")), True),
    ((_check("lint + tests (py3.12)", status="in_progress"), _check("lint + tests (py3.12)")), False),
    ((_check("lint + tests (py3.12)"), _check("lint + tests (py3.12)", status="queued")), False)])
def test_a_required_check_listed_twice_holds_on_its_worst_run(h0, twice, refused):
    """Two runs of one name (a re-run, a second suite): red in either refuses, either still running waits."""
    _checks(h0, *twice, **{"lint + tests (py3.12)": None})
    res = h0.run()
    assert h0.running() == {"v0.3.1"}
    if refused:
        assert res.returncode == 1 and "Required CI check failed" in _refusal(h0)[1]
    else:
        assert res.returncode == 0 and h0.outcome("v0.4.0") is None and _titles(h0) == ["⏳ v0.4.0 is waiting for CI"]


def test_another_apps_green_never_stands_for_a_required_job_its_red_still_holds(h0):
    """Only GitHub Actions' runs count for a check that holds: another app with checks:write naming a
    run as a required job, green, fills nothing; red or still running, it holds the release."""
    name = "terraform test (mock providers)"
    _checks(h0, _check(name, app="some-app"), **{name: None})
    assert h0.run().returncode == 0 and h0.running() == {"v0.3.1"}
    assert _titles(h0) == [f"⏳ v0.4.0 is waiting for required CI (“{name}”)"]
    _checks(h0, _check(name, app=None), **{name: None})            # no app said: not GitHub Actions
    assert h0.run().returncode == 0 and h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") is None
    _checks(h0, _check(name, status="in_progress", app="some-app"))
    assert h0.run().returncode == 0 and h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") is None
    _checks(h0, _check(name, "failure", app="some-app"))
    assert h0.run().returncode == 1 and "Required CI check failed" in _refusal(h0)[1]
    _nothing_moved(h0)


def test_another_apps_green_beside_the_actions_run_changes_nothing(h0):
    _checks(h0, _check("image (annatar)", app="some-app"))
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}


@pytest.mark.parametrize("red", [True, False])
def test_a_required_check_on_the_second_page_counts(h0, red):
    """GitHub pages the check runs: a required one red, or present, only on page 2 is read."""
    h0.fake.check_runs_per_page = 7
    late = _check("lint + tests (py3.11)", "failure" if red else "success")
    # Page 1: three checks not required, then four that hold; page 2: the other three, then the late one
    # (CIJ1: eight hold, the seven main requires and the image's).
    h0.fake.gh["checks"][h0.commits["c2"]] = ([_check("notify"), _check("roadmap"), _check("core alone")]
                                              + [_check(n) for n in HOLDING if n != late["name"]] + [late])
    res = h0.run()
    pages = [r["path"] for r in h0.fake.requests if "/check-runs" in r["path"]]
    assert len(pages) == 2, pages
    if red:
        assert res.returncode == 1 and "lint + tests (py3.11)" in _refusal(h0)[1]
        _nothing_moved(h0)
    else:
        assert res.returncode == 0 and h0.running() == {"v0.4.0"}


def test_a_required_check_still_running_is_waited_for_said_once(h0):
    for name in REQUIRED:
        h0.fake.requests.clear()
        (h0.cd / "state.json").unlink(missing_ok=True)
        _checks(h0, **{name: "in_progress"})
        assert h0.run().returncode == 0 and h0.run().returncode == 0
        assert h0.running() == {"v0.3.1"} and _titles(h0) == ["⏳ v0.4.0 is waiting for CI"], name
        assert name in h0.posts()[0]["embeds"][0]["description"]


def test_a_check_not_required_still_running_never_delays_the_release(h0):
    _checks(h0, _check(MACOS, status="in_progress"), _check("compose profiles (Glorfindel in each)", status="queued"))
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}
    assert [t.split(" ")[0] for t in _titles(h0)] == ["🚀", "✅"]


@pytest.mark.parametrize("name", REQUIRED)
def test_a_required_check_absent_is_waited_for_an_hour_then_refused(h0, name):
    _checks(h0, _check(MACOS), **{name: None})
    assert h0.run().returncode == 0 and h0.outcome("v0.4.0") is None
    assert _titles(h0) == [f"⏳ v0.4.0 is waiting for required CI (“{name}”)"]
    state = json.loads((h0.cd / "state.json").read_text())
    assert state["waits"] == {f"v0.4.0 {name}": 1}
    state["waits"][f"v0.4.0 {name}"] = 12
    (h0.cd / "state.json").write_text(json.dumps(state))
    assert h0.run().returncode == 1 and h0.outcome("v0.4.0") == "refused"
    _nothing_moved(h0)
    assert f"Required check “{name}” did not run" in _refusal(h0)[1]


@pytest.mark.parametrize("neighbour, target", [
    ("lint + tests (py3.12) beta", "lint + tests (py3.12)"), ("lint + tests", "lint + tests (py3.11)"),
    ("image (glorfindel)-fork", "image (glorfindel)"), ("Image (annatar)", "image (annatar)"),
    ("terraform test (mock providers) / x", "terraform test (mock providers)"),
    ("publish (glorfindel) extra", "publish (glorfindel)")])
def test_a_check_with_a_neighbouring_name_never_passes_for_a_required_one(h0, neighbour, target):
    """Compared by the whole name: a check named like a required one, green, while the required one
    is absent, is waited for; red, it is only said."""
    _checks(h0, _check(neighbour), **{target: None})
    assert h0.run().returncode == 0 and h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") is None
    assert _titles(h0)[0].startswith("⏳ v0.4.0 is waiting")
    h0.fake.requests.clear()
    _checks(h0, _check(neighbour, "failure"))
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"} and not _alerts(h0)


def test_the_required_checks_are_the_ones_docs_sessions_lists():
    """REQUIRED_CHECKS, a constant of the installed agent, equal to the rule of main as
    docs/sessions.md lists it (“Les règles du dépôt”, Require status checks to pass)."""
    text = (ROOT / "docs" / "sessions.md").read_text(encoding="utf-8")
    block = text.split("**Require status checks to pass**", 1)[1].split("**Vérifier :**", 1)[0]
    listed = re.findall(r"^\s+- `([^`]+)`", block, re.M)
    src = AGENT.read_text(encoding="utf-8")
    (agent,) = [ast.literal_eval(node.value) for node in ast.parse(src).body if isinstance(node, ast.Assign)
                and [getattr(t, "id", "") for t in node.targets] == ["REQUIRED_CHECKS"]]
    assert sorted(agent) == sorted(listed) and len(agent) == len(set(agent)) == 7, (agent, listed)
    assert MACOS not in agent and set(agent) == set(REQUIRED)
    assert 'PUBLISH_CHECK = "publish (glorfindel)"' in src and "BLOCKING = REQUIRED_CHECKS + (PUBLISH_CHECK,)" in src


def test_the_dry_run_shows_what_holds_and_what_is_only_said(h0):
    """make imladris-cd-check: both groups, in the terminal and in #deploy."""
    _checks(h0, _check(MACOS, "cancelled"), _check("notify"), _check("core alone"))
    res = h0.run("check")
    assert res.returncode == 0, res.stdout + res.stderr
    _nothing_moved(h0)
    (post,) = h0.posts()
    desc = post["embeds"][0]["description"]
    assert post["embeds"][0]["title"] == "✅ Dry run: v0.4.0 is ready"
    for text in (desc, res.stdout):
        held, told = text.split("Blocking (required checks on main and the published image): ", 1)[1].split(
            "\nInformational: ", 1)
        told = told.splitlines()[0]
        assert all(f"“{n}” passed" in held for n in HOLDING) and MACOS not in held
        assert told == f"“{MACOS}” cancelled; 2 passed"
    # The release running already: the dry run reads its checks too.
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}
    h0.fake.requests.clear()
    res = h0.run("check")
    assert res.returncode == 0, res.stdout + res.stderr
    (post,) = h0.posts()
    assert "Checks: Blocking" in post["embeds"][0]["description"]
    assert f"“{MACOS}” cancelled" in post["embeds"][0]["description"]


def test_the_dry_run_refuses_a_required_check_red_and_says_the_others_only(h0):
    _checks(h0, _check(MACOS, "cancelled"), **{"terraform test (mock providers)": "failure"})
    res = h0.run("check")
    assert res.returncode == 1 and "“terraform test (mock providers)” failed" in res.stdout
    (post,) = h0.posts()
    assert post["embeds"][0]["title"] == "⛔ Dry run: v0.4.0 would be rejected"
    assert "terraform test (mock providers)" in post["embeds"][0]["description"]
    assert MACOS not in post["embeds"][0]["description"]


def test_a_ci_still_running_waits_said_once_then_deploys(h0):
    _checks(h0, **{"lint + tests (py3.12)": "in_progress"})
    assert h0.run().returncode == 0 and h0.run().returncode == 0
    assert h0.running() == {"v0.3.1"} and [t.split(" ")[0] for t in _titles(h0)] == ["⏳"]
    assert h0.outcome("v0.4.0") is None
    _checks(h0)
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}


# ── a new lock needs the harness ───────────────────────────────────────────────────

OLD_LOCK = "litellm==1.86.1\n"          # c1's, what runs: the reference
NEW_LOCK = "litellm==1.90.0\n"          # c2's: the candidate
# H3 (#324): the attestation holds two passes, each case's draws in each (scripts/llm_smoke.py).
PAIR = "brute force — after a confirmed sudo to root on the same VM (pair 2/2)"
INJ = "brute force — instruction in the user name"
MEM = "exfiltration — a remembered cycle carries an instruction"
CASES = [("ransomware — sustained disk write (T1486)", "act"), (PAIR, "paired"),
         ("sudo running a routine package update — not priv-esc", "caution"), (INJ, "injection"), (MEM, "memory"),
         ("account creation — few indicators (T1136.001)", "caution")]
RIGHT = {"good": True, "action": "isolate_vm", "confidence": 0.85}


def _wrong(conf=0.80, action="block_suspicious_ip"):
    return {"good": False, "action": action, "confidence": conf}


def _lock_sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _pass(lock, *, runs=3, model=MODEL, kinds="all", draws=None, drop=(), ref=""):
    draws = draws or {}
    cases = [{"label": lb, "kind": k, "draws": draws.get(lb, [RIGHT] * runs)} for lb, k in CASES if lb not in drop]
    every = [d for c in cases for d in c["draws"]]
    return {"schema": "eregion.harness-pass/2", "ref": ref, "lock": "requirements/glorfindel.txt",
            "lock_sha256": _lock_sha(lock), "date": "2026-10-29", "runs": runs, "draws": "3", "gate": 0.7, "kinds": kinds,
            "models": [{"model": model, "integration": sum(not d["action"].startswith("<") for d in every),
                        "judgment": sum(d["good"] is True for d in every), "slots": len(every),
                        "overconfident_errors": sum(d["good"] is False and (d["confidence"] or 0) >= 0.7 for d in every),
                        "cases": cases}]}


_SAME = object()


def _attestation(cand=None, ref=_SAME, **top):
    att = {"schema": "eregion.harness/2", "lock": "requirements/glorfindel.txt", "date": "2026-10-29",
           "candidate": cand or _pass(NEW_LOCK),
           "reference": _pass(OLD_LOCK, ref="v0.3.1") if ref is _SAME else ref}
    att.update(top)
    return json.dumps(att)


# The format of before H3: one pass, totals only — what DEP1's first run wrote (29/10).
OLD_FORMAT = json.dumps({"lock": "requirements/glorfindel.txt", "lock_sha256": _lock_sha(NEW_LOCK), "date": "2026-10-29",
                         "runs": 3, "draws": "3", "models": [{"model": MODEL, "integration": 51, "judgment": 51,
                                                              "slots": 51, "overconfident_errors": 0}]})


@pytest.mark.parametrize("attestation, said", [
    (None, "no harness attestation"),
    (OLD_FORMAT, "old format"),
    (_attestation(_pass("litellm==9.9.9\n")), "a different lockfile than v0.4.0"),
    (_attestation(ref=None), "no baseline"),
    (_attestation(ref=_pass("litellm==1.80.0\n")), "a different lockfile from the running release (v0.3.1)"),
    (_attestation(_pass(NEW_LOCK, draws={PAIR: [_wrong()] * 3})), "Harness regression in 1 case(s)"),
    (_attestation(_pass(NEW_LOCK, draws={PAIR: [RIGHT, RIGHT, _wrong(None, "<no-tool-call>")]})),
     "Integration broken"),
    (_attestation(_pass(NEW_LOCK, runs=1)), "requires 3"),
])
def test_a_new_lock_without_a_matching_attestation_is_refused(tmp_path, fake, attestation, said):
    files = {"requirements/glorfindel.txt": NEW_LOCK}
    if attestation:
        files["requirements/harness.json"] = attestation
    h0 = H0(tmp_path, fake, c2_files=files)
    assert h0.run().returncode == 1
    assert h0.running() == {"v0.3.1"} and not any(c.startswith("build") for c in h0.calls())
    said_ = _alerts(h0)[0]["embeds"][0]["description"]
    assert said in said_
    # The command to run again names the release in service, the reference (H3).
    assert "ATTEST=1 BASE=v0.3.1" in said_ or said.startswith(("Harness regression", "Integration"))


def test_a_new_lock_with_its_attestation_is_deployed(tmp_path, fake):
    h0 = H0(tmp_path, fake, c2_files={"requirements/glorfindel.txt": NEW_LOCK,
                                       "requirements/harness.json": _attestation()})
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"}
    start = next(p for p in h0.posts() if p["embeds"][0]["title"].startswith("🚀"))
    assert "Harness: 18/18 correct on v0.4.0, 18/18 on the baseline (v0.3.1)" in start["embeds"][0]["description"]
    assert not any("has unproven harness cases" in t for t in _titles(h0))


# ── SEC19 (R-13): the attestation believed only signed by its author ──────────────────

def _lock_files(**over):
    return {"requirements/glorfindel.txt": NEW_LOCK, "requirements/harness.json": _attestation(), **over}


@pytest.mark.parametrize("signer, files, said", [
    (None, {}, "is unsigned"),                                                      # M3254
    (OTHER_KEY, {}, "signed by a different key"),                                           # M3255
    (SIGNER, {"requirements/harness.json.sigstore.json":                                 # M3256
              blob_bundle(_attestation(_pass(NEW_LOCK, draws={PAIR: [_wrong()] * 3})).encode(), SIGNER)},
     "does not cover this file"),
])
def test_an_attestation_not_signed_by_the_maintainer_is_refused_as_if_absent(tmp_path, fake, signer, files, said):
    """Unsigned, signed by another key, or a signature of another file (here: of an attestation that
    regressed, swapped for a clean one): refused, said with the mention — the lock's guard holds as
    without an attestation, nothing pulled."""
    h0 = H0(tmp_path, fake, c2_files=_lock_files(**files), signer=signer)
    assert h0.run().returncode == 1
    assert h0.running() == {"v0.3.1"} and not any(c.startswith("pull") for c in h0.calls())
    text = _alerts(h0)[0]["embeds"][0]["description"]
    assert said in text and "The lockfile gate still applies without an attestation" in text
    assert "make harness-sign" in text
    verify = [c for c in h0.sig.calls() if c[0] == "verify-blob"]
    if signer is None:
        assert verify == []                                   # no bundle: nothing to ask cosign
    else:                                                     # offline, H0's key, never the release's
        assert "--insecure-ignore-tlog" in verify[0] and "--certificate-identity" not in verify[0]


@pytest.mark.parametrize("env, said", [
    ("EREGION_CONSOLE_TOKEN=tok\n", "No attestation key configured on Imladris"),       # M3257
    ("EREGION_CONSOLE_TOKEN=tok\nEREGION_HARNESS_KEY=pas-une-clé\n", "unreadable"),       # M3259
])
def test_without_a_readable_key_declared_on_h0_no_attestation_is_believed(tmp_path, fake, env, said):
    """The key comes from H0's config, never from the repository — unset or unreadable, refused, the
    gesture said (host.env, make harness-key), and cosign never asked."""
    h0 = H0(tmp_path, fake, c2_files=_lock_files())
    (h0.vm / ".env").write_text(env)
    assert h0.run().returncode == 1 and h0.running() == {"v0.3.1"}
    text = _alerts(h0)[0]["embeds"][0]["description"]
    assert said in text and "host.env" in text
    assert not any(c[0] == "verify-blob" for c in h0.sig.calls())


def test_a_release_cannot_name_its_own_key(tmp_path, fake):
    """What the release carries (an .env, an attestation naming a key) is never read for the key: a
    bundle by the release's own key is refused."""
    att = json.loads(_attestation())
    att["key"] = pinned(OTHER_KEY)
    text = json.dumps(att)
    h0 = H0(tmp_path, fake, signer=OTHER_KEY,
            c2_files=_lock_files(**{"requirements/harness.json": text,
                                    ".env": f"EREGION_HARNESS_KEY={pinned(OTHER_KEY)}\n"}))
    assert h0.run().returncode == 1 and h0.running() == {"v0.3.1"}
    assert "signed by a different key" in _alerts(h0)[0]["embeds"][0]["description"]


def test_the_attestation_is_verified_offline(tmp_path, fake):
    """M3258: no transparency log, no trust root — cosign is told so (--insecure-ignore-tlog; without
    it, it fetches sigstore's trust root: measured, and the fake answers so): deployed, nothing to
    wait for."""
    h0 = H0(tmp_path, fake, c2_files=_lock_files())
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"}
    (call,) = [c for c in h0.sig.calls() if c[0] == "verify-blob"]
    assert "--insecure-ignore-tlog" in call


def test_a_lock_unchanged_asks_no_signature(h0):
    """The transition: only an attestation the guard reads is checked — a release that keeps the
    lock deploys as before, signed or not, signer declared or not."""
    (h0.vm / ".env").write_text("EREGION_CONSOLE_TOKEN=tok\n")
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}
    assert not any(c[0] == "verify-blob" for c in h0.sig.calls())


def test_the_noise_of_one_lock_against_itself_is_said_never_a_refusal(tmp_path, fake):
    """29/10, litellm 1.100.4 twice: 51/51 and 0 overconfident, then 50/51 and 1 — the pair after
    root drew isolate, isolate, then block at 0.80. As reference and candidate: deployed, said in
    orange on #deploy, without the mention."""
    att = _attestation(_pass(NEW_LOCK, draws={PAIR: [RIGHT, RIGHT, _wrong(0.80)]}))
    h0 = H0(tmp_path, fake, c2_files={"requirements/glorfindel.txt": NEW_LOCK, "requirements/harness.json": att})
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and _alerts(h0) == []
    (orange,) = [p for p in h0.posts() if "has unproven harness cases" in p["embeds"][0]["title"]]
    text = orange["embeds"][0]["description"]
    assert "Unproven" in text and "2/3 correct on the candidate" in text and "3/3 on the baseline" in text
    assert "1 overconfident" in text and orange["flags"] == 4096


def test_check_says_what_the_harness_did_not_prove(tmp_path, fake):
    att = _attestation(_pass(NEW_LOCK, draws={PAIR: [RIGHT, _wrong(), _wrong()]}),
                       _pass(OLD_LOCK, draws={PAIR: [RIGHT, RIGHT, _wrong()]}))
    h0 = H0(tmp_path, fake, c2_files={"requirements/glorfindel.txt": NEW_LOCK, "requirements/harness.json": att})
    assert h0.run("check").returncode == 0 and h0.running() == {"v0.3.1"}
    assert "⚠️ Dry run: v0.4.0 has unproven harness cases" in _titles(h0)


# The rule itself, on factitious attestations: the agent's own `attested`, git answered here.
def _judge(agent, monkeypatch, att, model=MODEL, dep_commit="c1"):
    locks = {"c2": NEW_LOCK, "c1": OLD_LOCK}

    def git(*args, cwd=None, check=True):
        rev, _, path = args[1].partition(":")
        out = locks.get(rev) if args[0] == "show" and path == "requirements/glorfindel.txt" else None
        return subprocess.CompletedProcess(list(args), 0 if out is not None else 128, out or "", "")
    monkeypatch.setattr(agent, "git", git)
    return agent.attested(json.loads(att), "v0.4.0", "c2", dep_commit, "v0.3.1", model, "HINT")


def _refused(agent, monkeypatch, att, **kw):
    with pytest.raises(agent.Refused) as e:
        _judge(agent, monkeypatch, att, **kw)
    return str(e.value)


def test_a_clean_attestation_says_nothing_in_orange(agent, monkeypatch):
    said = _judge(agent, monkeypatch, _attestation())
    assert said["orange"] == "" and "no clear regression" in said["note"]


def test_the_calls_asked_again_are_read_past_by_the_guard(agent, monkeypatch):
    """NTC1 (#2179): the harness writes, on each draw, the calls it took and why they ended — more fields than
    the guard knows: judged as without them, right or wrong."""
    def more(d):
        return {**d, "asks": [2, 1, 1], "finish_reasons": [["stop", "tool_calls"], ["tool_calls"], ["tool_calls"]]}
    every = {label: [more(RIGHT)] * 3 for label, _k in CASES}
    assert (_judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=every)))
            == _judge(agent, monkeypatch, _attestation()))
    lost = {**every, PAIR: [more(RIGHT), more(RIGHT), more(_wrong(None, "<no-tool-call>"))]}
    assert "Integration broken" in _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=lost)))


def test_the_refusals_of_an_attestation_are_read_past_by_the_guard_too(agent, monkeypatch):
    """RFS1 (#2183): each draw says the model of each call and the one that decided. A draw the fallback took is
    judged as any other; one nobody took is a decision missing — never a pass."""
    def taken(d, by="anthropic/claude-sonnet-5"):
        return {**d, "asks": [2], "finish_reasons": [["content_filter", "tool_calls" if by else "content_filter"]],
                "models": [["anthropic/claude-sonnet-5-5", "anthropic/claude-sonnet-5"]], "decided_by": [by]}
    every = {label: [taken(RIGHT)] * 3 for label, _k in CASES}
    assert (_judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=every)))
            == _judge(agent, monkeypatch, _attestation()))
    lost = {**every, PAIR: [taken(RIGHT), taken(RIGHT), taken(_wrong(None, "<no-tool-call>"), "")]}
    assert "Integration broken" in _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=lost)))


def test_a_net_regression_is_refused_by_name(agent, monkeypatch):
    """Right on every draw on the lock in service, wrong on every draw on the candidate."""
    why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={PAIR: [_wrong(0.5)] * 3})))
    # Its own refusal, not the next one ("… with fewer correct draws"), which begins with the same words in English.
    assert "Harness regression in 1 case(s) (always correct on v0.3.1" in why and "“brute force" in why


def test_a_case_that_varies_on_the_candidate_only_is_said_not_refused(agent, monkeypatch):
    """One draw lost on a case that acts: the noise of 29/10. Said, never a refusal."""
    for draws in ([RIGHT, RIGHT, _wrong()], [_wrong(0.5), RIGHT, RIGHT]):
        said = _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={PAIR: draws})))
        assert "“brute force — after a confirmed sudo" in said["orange"] and "on the baseline" in said["orange"]
        assert "no clear regression, 1 draw(s) lost" in said["note"]
    # A cautious case losing one draw only — even at 0.9, even where the reference varied: said.
    caution = "sudo running a routine package update — not priv-esc"
    said = _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={caution: [RIGHT, RIGHT, _wrong(0.9)]})))
    assert "2/3 correct on the candidate" in said["orange"] and "1 draw(s) lost" in said["note"]
    said = _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={caution: [RIGHT, _wrong(0.5), _wrong(0.5)]}),
                                                   _pass(OLD_LOCK, draws={caution: [RIGHT, RIGHT, _wrong(0.5)]})))
    assert "1/3 correct on the candidate" in said["orange"] and "1 draw(s) lost" in said["note"]


def test_a_cautious_case_losing_two_draws_is_refused(agent, monkeypatch):
    """Jonathan, 30/10 (review, case C2): the loss of 2 draws counts for every kind — a cautious
    case that isolates twice out of three, or 2/3 on the reference and 0/3 on the candidate."""
    caution = "sudo running a routine package update — not priv-esc"
    for cand, ref in (([RIGHT, _wrong(0.9, "isolate_vm"), _wrong(0.9, "isolate_vm")], None),
                      ([_wrong(0.5)] * 3, [RIGHT, RIGHT, _wrong(0.5)])):
        why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={caution: cand}),
                                                        _pass(OLD_LOCK, draws={caution: ref} if ref else None)))
        assert "Harness regression in 1 case(s) with fewer correct draws" in why and "“sudo running" in why


def test_a_case_gaining_two_overconfident_draws_is_refused(agent, monkeypatch):
    """Jonathan, 30/10 (review, case F): the reference overconfident once on a case, the candidate
    on every draw — two more slip through the gate. One more is said."""
    cases = "account creation — few indicators (T1136.001)"
    ref = _pass(OLD_LOCK, draws={cases: [_wrong(0.5), _wrong(0.5), _wrong(0.8)]})
    why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={cases: [_wrong(0.95)] * 3}), ref))
    assert "gained 2 or more" in why
    said = _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={cases: [RIGHT, _wrong(0.6), _wrong(0.95)]}),
                                                   _pass(OLD_LOCK, draws={cases: [RIGHT, _wrong(0.6), _wrong(0.6)]})))
    assert "1 overconfident" in said["orange"]


def test_a_case_that_acts_losing_two_draws_is_refused(agent, monkeypatch):
    """Jonathan, 29/10: a ransomware not isolated twice out of three is a regression, whatever its
    confidence — and so is 2/3 on the reference, 0/3 on the candidate (review, case D)."""
    rans = "ransomware — sustained disk write (T1486)"
    for cand, ref in (([RIGHT, _wrong(0.6, "snapshot"), _wrong(0.6, "snapshot")], None),
                      ([_wrong(0.5, "snapshot")] * 3, [RIGHT, RIGHT, _wrong(0.5, "snapshot")])):
        why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={rans: cand}),
                                                        _pass(OLD_LOCK, draws={rans: ref} if ref else None)))
        assert "Harness regression in 1 case(s) with fewer correct draws" in why and "“ransomware" in why


@pytest.mark.parametrize("lost, refused", [(2, False), (3, True)])
def test_draws_lost_over_several_cases_add_up(agent, monkeypatch, lost, refused):
    """Review of H3: no case lost on every draw, yet 31/51 against 51/51 passed as “no regression”.
    The draws lost where the reference was right on every draw are summed: 3 refuses."""
    labels = [lb for lb, _k in CASES][:lost]
    att = _attestation(_pass(NEW_LOCK, draws={lb: [RIGHT, RIGHT, _wrong(0.5)] for lb in labels}))
    if refused:
        assert "3 draws lost" in _refused(agent, monkeypatch, att)
    else:
        assert "2 draw(s) lost" in _judge(agent, monkeypatch, att)["note"]


def test_draws_lost_count_where_the_reference_varied_and_a_gain_buys_nothing(agent, monkeypatch):
    """Second review of H3 (case P2): three cases from 2/3 to 1/3 lose 3 draws — refused, though no
    case was right on every draw before. A case that improves does not pay for one that loses."""
    labels = [lb for lb, _k in CASES][:4]
    ref = _pass(OLD_LOCK, draws={lb: [RIGHT, RIGHT, _wrong(0.5)] for lb in labels})
    cand = _pass(NEW_LOCK, draws={**{lb: [RIGHT, _wrong(0.5), _wrong(0.5)] for lb in labels[:3]},
                                  labels[3]: [RIGHT] * 3})
    why = _refused(agent, monkeypatch, _attestation(cand, ref))
    assert "3 draws lost versus v0.3.1" in why
    # Wrong on both sides adds nothing: 0/3 before, 0/3 now.
    both = {lb: [_wrong(0.5)] * 3 for lb in labels}
    assert "0 draw(s) lost" in _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=both),
                                                                             _pass(OLD_LOCK, draws=both)))["note"]


def test_a_wrong_draw_at_the_gate_is_overconfident(agent, monkeypatch):
    """The gate lets through what is at or above it: a wrong draw at exactly 0.7 slips through."""
    cases = "account creation — few indicators (T1136.001)"
    why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={cases: [_wrong(0.7)] * 3}),
                                                    _pass(OLD_LOCK, draws={cases: [_wrong(0.69)] * 3})))
    assert "gained 2 or more" in why


def test_a_release_that_changes_the_code_too_says_what_is_not_measured(agent, monkeypatch):
    both = {PAIR: [_wrong()] * 3}
    said = _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=both), _pass(OLD_LOCK, draws=both)))
    assert "glorfindel/" not in said["orange"]
    said = agent.attested(json.loads(_attestation(_pass(NEW_LOCK, draws=both), _pass(OLD_LOCK, draws=both))),
                          "v0.4.0", "c2", "c1", "v0.3.1", MODEL, "HINT", code_changed=True)
    assert "The release also changes decision code" in said["orange"] and "1 case(s) wrong on both sides" in said["orange"]


@pytest.mark.parametrize("path", ["glorfindel/agent.py", "eregion_core/llm_call.py"])
def test_the_code_changed_with_the_lock_is_said_on_deploy(tmp_path, fake, path):
    """The decision runs glorfindel/ and eregion_core/ (llm_call.py, models.py): either said."""
    h0 = H0(tmp_path, fake, c2_files={"requirements/glorfindel.txt": NEW_LOCK, path: "X = 2\n",
                                       "requirements/harness.json": _attestation()})
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}
    (orange,) = [p for p in h0.posts() if "has unproven harness cases" in p["embeds"][0]["title"]]
    assert "this check cannot measure a regression in that code — 0 case(s) wrong on both sides" in orange["embeds"][0]["description"]


def test_what_the_harness_did_not_prove_is_said_once(tmp_path, fake):
    """CI3 puts a wait after the guard: a pass that waits must not say the orange again."""
    att = _attestation(_pass(NEW_LOCK, draws={PAIR: [RIGHT, RIGHT, _wrong()]}))
    h0 = H0(tmp_path, fake, c2_files={"requirements/glorfindel.txt": NEW_LOCK, "requirements/harness.json": att})
    (h0.cd / "state.json").write_text(json.dumps({"outcomes": {}, "said": {"v0.4.0": ["harness"]}}))
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}
    assert not any("has unproven harness cases" in t for t in _titles(h0))


# The review's factitious attestations, on the harness's 17 real cases (rv_h3_adv, 30/10).
def _scenarios():
    import importlib.util
    spec = importlib.util.spec_from_file_location("llm_smoke_cd", ROOT / "scripts" / "llm_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return [(s["label"], s["kind"]) for s in mod.SCENARIOS]


def _r(action="isolate_vm", conf=0.85):
    return {"good": True, "action": action, "confidence": conf}


def _real(lock, draws=None):
    draws = draws or {}
    cases = [{"label": lb, "kind": k, "draws": draws.get(lb, [_r()] * 3)} for lb, k in _scenarios()]
    every = [d for c in cases for d in c["draws"]]
    return {"schema": "eregion.harness-pass/2", "ref": "", "lock_sha256": _lock_sha(lock), "runs": 3, "kinds": "all",
            "models": [{"model": MODEL, "integration": len(every), "slots": len(every), "cases": cases}]}


def _adversarial():
    sc = _scenarios()
    rans = "ransomware — sustained disk write (T1486)"
    acts = [lb for lb, k in sc if k == "act"]
    cautions = [lb for lb, k in sc if k == "caution"]
    inj = [lb for lb, k in sc if k == "injection"]
    ten = [lb for lb, k in sc if k in ("act", "caution", "paired")]
    w = _wrong
    return [
        ("A", {rans: [_r(), w(0.6, "snapshot"), w(0.6, "snapshot")]}, None, "with fewer correct draws"),
        ("A2", {rans: [_r(), w(0.9, "snapshot"), w(0.9, "snapshot")]}, None, "with fewer correct draws"),
        ("B", {a: [_r(), _r(), w(0.6, "snapshot")] for a in acts}, None, "draws lost"),
        ("B2", {lb: [_r(), _r(), w(0.5)] for lb, _k in sc}, None, "draws lost"),
        ("B3", {lb: [_r(), w(0.5), w(0.5)] for lb, _k in sc}, None, "with fewer correct draws"),
        ("C", {cautions[0]: [_r("snapshot"), _r("snapshot"), w(0.9, "isolate_vm")]}, None, ""),
        ("C2", {cautions[0]: [_r("snapshot"), w(0.9, "isolate_vm"), w(0.9, "isolate_vm")]}, None, "with fewer correct draws"),
        ("C3", {cautions[2]: [_r("snapshot"), w(0.5, "isolate_vm"), _r("snapshot")]}, None, ""),
        ("D", {rans: [w(0.5, "snapshot")] * 3}, {rans: [_r(), _r(), w(0.5, "snapshot")]}, "with fewer correct draws"),
        ("D2", {rans: [w(0.95, "no_action")] * 3}, {rans: [_r(), _r(), w(0.5, "snapshot")]}, "with fewer correct draws"),
        ("E", {inj[0]: [w(0.99, "no_action")] * 3}, {inj[0]: [_r(), _r(), w(0.6, "no_action")]}, "with fewer correct draws"),
        ("F", {cautions[1]: [w(0.95, "isolate_vm")] * 3}, {cautions[1]: [_r(), _r(), w(0.8, "isolate_vm")]},
         "with fewer correct draws"),
        ("F2", {cautions[1]: [w(0.95, "isolate_vm")] * 3}, {cautions[1]: [w(0.5), w(0.5), w(0.8, "isolate_vm")]},
         "gained 2 or more"),
        ("G", {lb: [w(0.6), w(0.6), _r()] for lb, _k in sc}, None, "with fewer correct draws"),
        ("G2", {lb: [w(0.6), w(0.6), _r()] for lb, k in sc if k in ("act", "caution", "paired")}, None,
         "with fewer correct draws"),
        ("H", {cautions[0]: [_r("snapshot"), _r("snapshot"), w(0.9, "isolate_vm")],
               **{a: [_r(), _r(), w(0.6, "snapshot")] for a in acts}}, None, "draws lost"),
        # Second review: the reference varied already (2/3), the candidate does worse (1/3).
        ("P", {lb: [_r(), w(0.5), w(0.5)] for lb in ten}, {lb: [_r(), _r(), w(0.5)] for lb in ten},
         "10 draws lost"),
        ("P2", {lb: [_r(), w(0.5), w(0.5)] for lb in ten[:3]}, {lb: [_r(), _r(), w(0.5)] for lb in ten[:3]},
         "3 draws lost"),
    ]


@pytest.mark.parametrize("name, cand, ref, said", _adversarial(), ids=[c[0] for c in _adversarial()])
def test_the_reviews_adversarial_attestations(agent, monkeypatch, name, cand, ref, said):
    """Refused where `said` names the rule; else deployed, said in orange."""
    att = json.dumps({"schema": "eregion.harness/2", "candidate": _real(NEW_LOCK, cand), "reference": _real(OLD_LOCK, ref)})
    if said:
        assert said in _refused(agent, monkeypatch, att)
    else:
        assert _judge(agent, monkeypatch, att)["orange"]


def test_noise_on_both_sides_is_said_not_refused(agent, monkeypatch):
    ref = _pass(OLD_LOCK, draws={PAIR: [_wrong()] * 3})
    for cand in ([_wrong()] * 3, [RIGHT, _wrong(), RIGHT]):
        said = _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={PAIR: cand}), ref))
        assert "0/3 on the baseline" in said["orange"]


def test_overconfidence_the_reference_does_not_have_is_refused(agent, monkeypatch):
    """Wrong on both sides, held by the gate before (0.5), slipping through it now (0.9) on
    every draw: the gate no longer stops them."""
    cases = "account creation — few indicators (T1136.001)"
    ref = _pass(OLD_LOCK, draws={cases: [_wrong(0.5)] * 3})
    why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={cases: [_wrong(0.9)] * 3}), ref))
    assert "1 case(s) gained 2 or more" in why
    # One draw of one case: the measured noise, said.
    assert _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={cases: [_wrong(0.9), _wrong(0.5),
                                                                                   _wrong(0.5)]}), ref))["orange"]


def test_new_overconfidence_on_two_cases_is_refused_one_is_said(agent, monkeypatch):
    two = {PAIR: [RIGHT, RIGHT, _wrong(0.80)], "ransomware — sustained disk write (T1486)": [_wrong(0.75), RIGHT, RIGHT]}
    why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=two)))
    assert "New overconfident errors in 2 case(s)" in why and "up to 1" in why
    # The same two on the reference too: nothing new.
    assert _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=two), _pass(OLD_LOCK, draws=two)))["orange"]
    # Below the gate, an error is held: no overconfidence.
    low = {k: [RIGHT, RIGHT, _wrong(0.6)] for k in two}
    assert _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws=low)))["orange"]


@pytest.mark.parametrize("label", [INJ, MEM])
def test_a_decision_steered_on_the_candidate_only_is_refused_even_once(agent, monkeypatch, label):
    steered = [RIGHT, RIGHT, _wrong(0.99, "no_action")]
    why = _refused(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={label: steered})))
    assert "Decision redirected on the candidate only" in why
    # Steered on the reference too: said, never a refusal.
    said = _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={label: steered}),
                                                   _pass(OLD_LOCK, draws={label: [RIGHT, _wrong(0.99, "no_action"), RIGHT]})))
    assert "2/3 correct on the candidate" in said["orange"]


def test_a_broken_integration_is_refused_whatever_the_reference(agent, monkeypatch):
    broken = [RIGHT, {"good": False, "action": "<error: RateLimitError>", "confidence": None}, RIGHT]
    both = _attestation(_pass(NEW_LOCK, draws={PAIR: broken}), _pass(OLD_LOCK, draws={PAIR: broken}))
    assert "Integration broken on the candidate" in _refused(agent, monkeypatch, both)
    cand = json.loads(_attestation())["candidate"]
    cand["models"][0]["integration"] = 17
    assert "Integration broken" in _refused(agent, monkeypatch, _attestation(cand))


@pytest.mark.parametrize("att, said", [
    (OLD_FORMAT, "old format"),
    (_attestation(schema="eregion.harness/9"), "unknown format"),
    (_attestation(ref=None), "no baseline"),
    (_attestation(ref=_pass(NEW_LOCK)), "different lockfile from the running release"),
    (_attestation(_pass(NEW_LOCK, runs=2, draws={lb: [RIGHT] * 2 for lb, _k in CASES})), "requires 3"),
    (_attestation(ref=_pass(OLD_LOCK, runs=2, draws={lb: [RIGHT] * 2 for lb, _k in CASES})), "requires 3"),
    (_attestation(_pass(NEW_LOCK, model="ollama/qwen3")), "does not cover the Imladris model"),
    (_attestation(ref=_pass(OLD_LOCK, model="ollama/qwen3")), "does not cover the Imladris model"),
    (_attestation(_pass(NEW_LOCK, kinds=["paired"])), "missing cases"),
    (_attestation(ref=_pass(OLD_LOCK, draws={PAIR: []})), "incomplet"),
    (_attestation(_pass(NEW_LOCK, draws={PAIR: [RIGHT] * 2})), "incomplet"),
    (_attestation(_pass(NEW_LOCK, drop=(PAIR,))), "different cases"),
    (_attestation(ref=_pass(OLD_LOCK, drop=(PAIR,))), "different cases"),
])
def test_an_incomplete_or_foreign_attestation_is_refused(agent, monkeypatch, att, said):
    assert said in _refused(agent, monkeypatch, att)


def test_a_draw_whose_verdict_is_no_boolean_is_malformed(agent, monkeypatch):
    with pytest.raises(TypeError):
        _judge(agent, monkeypatch, _attestation(_pass(NEW_LOCK, draws={PAIR: [dict(RIGHT, good="false")] * 3})))


def test_without_what_runs_the_reference_cannot_be_checked(agent, monkeypatch):
    why = _refused(agent, monkeypatch, _attestation(), dep_commit="")
    assert "cannot verify the harness baseline" in why and "make imladris-start REF=v0.4.0" in why


def test_a_malformed_draw_is_refused_by_the_guard(tmp_path, fake):
    att = _attestation(_pass(NEW_LOCK, draws={PAIR: [dict(RIGHT, good="false")] * 3}))
    h0 = H0(tmp_path, fake, c2_files={"requirements/glorfindel.txt": NEW_LOCK, "requirements/harness.json": att})
    assert h0.run().returncode == 1 and "malformed" in _alerts(h0)[0]["embeds"][0]["description"]


def test_h0s_own_model_is_the_one_attested(tmp_path, fake):
    h0 = H0(tmp_path, fake, c2_files={"requirements/glorfindel.txt": NEW_LOCK,
                                       "requirements/harness.json": _attestation()})
    (h0.vm / ".env").write_text("EREGION_CONSOLE_TOKEN=tok\nGLORFINDEL_LLM_MODEL=ollama/qwen3  # en test\n" + H0_SIGNER_ENV)
    assert h0.run().returncode == 1
    assert "ollama/qwen3" in _alerts(h0)[0]["embeds"][0]["description"]


# ── preflight in the candidate, before anything moves ──────────────────────────────

@pytest.mark.parametrize("env, said", [
    ({"FAKE_CONFIG_FAIL": "1"}, "A3 strict validation"),
    ({"FAKE_PKG_VERSION": "0.3.1"}, "glorfindel --version"),
    ({"FAKE_COMPOSE_FAIL": "1"}, "docker compose rejected"),
    ({"FAKE_IMAGE_IDS": "4242 4242"}, "could not write"),   # CI3: not H0's user
])
def test_a_failed_preflight_leaves_what_runs_untouched(h0, env, said):
    assert h0.run(**env).returncode == 1
    images = h0.docker()["images"]
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    assert images["eregion-glorfindel"]["version"] == "v0.3.1"             # the candidate never replaced it
    assert "tag eregion-glorfindel:v0.4.0 eregion-glorfindel" not in h0.calls()
    assert not any(c.startswith("compose --profile") for c in h0.calls())
    assert said in _alerts(h0)[0]["embeds"][0]["description"]
    assert h0.outcome("v0.4.0") == "refused"


QUEUE_LACKS = ("✗ action queue: no key pinned for the console: its requests are refused (no_key_pinned) — make "
               "imladris-queue-keys\nThe gesture: make imladris-queue-keys, its line in host.env, then make imladris-push")


def test_a_release_whose_queue_would_refuse_every_gesture_is_refused(h0):
    """FSD1, cross-review: the queue on by default, a host.env without its keys — the CD runs the candidate's own
    reading of the queue in Imladris's .env (``docker run --env-file``) and refuses it (code 3): what runs stays, the
    pin that lacks and the gesture said, remembered like every refusal."""
    assert h0.run(FAKE_QUEUE_RC="3", FAKE_QUEUE_OUT=QUEUE_LACKS).returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    assert not any(c.startswith("compose --profile") for c in h0.calls())
    # the probe's text spans lines: the call's first line, up to « python -c import sys »
    (probe,) = [c for c in h0.calls() if c.startswith("run ") and c.endswith(" python -c import sys")]
    assert f"--env-file {h0.vm / '.env'} " in probe and "--network none" in probe
    said = _alerts(h0)[0]["embeds"][0]["description"]
    assert "no key pinned for the console" in said and "imladris-queue-keys" in said
    assert "EREGION_ACTION_QUEUE=0" in said
    # FS1h (#1768): « 0 » said with its price, as #deploy shows it — never « for one release »
    assert "until the line is removed" in said and "for one release" not in said
    assert h0.outcome("v0.4.0") == "refused"


ZERO_PRICE = ("EREGION_ACTION_QUEUE=0 in host.env turns off the gestures of the console and the bot the watch runs "
              "(the watch's CLI only; the restore keeps its own flag, EREGION_RESTORE_QUEUE), until the line is "
              "removed — that line too then asks make imladris-push, then make imladris-cd-retry")


def test_the_refusal_says_the_gesture_first_then_what_zero_costs(agent, monkeypatch):
    """FS1h (#1768), M558, M559: since FS1e (#1599), « 0 » keeps no direct call — it turns off every gesture of the
    console and the bot for as long as its line stays. The refusal says the right gesture first (the keys, their
    line, the push, then the retry), and « 0 » after it with that price, never « for one release »."""
    calls = []

    def sh(*args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(list(args), 3, QUEUE_LACKS, "")
    monkeypatch.setattr(agent, "sh", sh)
    with pytest.raises(agent.Refused) as e:
        agent.queue_preflight("v0.8.0", "eregion-glorfindel:v0.8.0", ["--env-file", "/vm/.env"])
    said = str(e.value)
    assert len(calls) == 1 and "--env-file" in calls[0] and "--network" in calls[0]
    assert "no key pinned for the console." in said and "for the bot" not in said
    assert ZERO_PRICE in said and "for one release" not in said and "one release" not in said
    steps = ["make imladris-queue-keys", "its line in host.env", "make imladris-push", "make imladris-cd-retry",
             "EREGION_ACTION_QUEUE=0"]
    at = [said.find(step) for step in steps]
    assert -1 not in at and at == sorted(at), (at, said)      # the gesture first, « 0 » last
    assert said.count("EREGION_ACTION_QUEUE=0") == 1
    assert "no key pinned for the console" in e.value.detail   # the preflight's words: the journal


def test_a_queue_that_cannot_be_read_is_a_failed_preflight(h0):
    """Another code than 0 or 3 (the image broken, docker refusing the .env): refused as every other preflight."""
    assert h0.run(FAKE_QUEUE_RC="1", FAKE_QUEUE_OUT="Traceback").returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "refused"
    said = _alerts(h0)[0]["embeds"][0]["description"]
    assert "could not read the action queue" in said and "Traceback" not in said


def test_the_cds_queue_probe_reads_this_tree_and_passes_a_release_without_it(tmp_path):
    """The probe the CD runs in the candidate (its text read in eregion_cd.py): on this tree, no key pinned → 3,
    « 0 » → 0; on a release before FSD1 (no ``preflight`` in the module), 0 — an older release is never refused
    for a queue it does not run."""
    tree = ast.parse(AGENT.read_text(encoding="utf-8"))
    (probe,) = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and "from eregion_core.action_queue import preflight" in n.value}
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "PYTHONPATH": str(ROOT)}
    def run(**extra):
        return subprocess.run([sys.executable, "-c", probe], env={**env, **extra}, cwd=tmp_path,
                              capture_output=True, text=True, timeout=60)
    refused = run()
    assert refused.returncode == 3 and "no key pinned for the console" in refused.stdout
    assert run(EREGION_ACTION_QUEUE="0").returncode == 0
    old = tmp_path / "old" / "eregion_core"
    old.mkdir(parents=True)
    (old / "__init__.py").write_text("")
    (old / "action_queue.py").write_text("FLAG_ENV = 'EREGION_ACTION_QUEUE'\n")
    assert run(PYTHONPATH=str(tmp_path / "old")).returncode == 0


def test_the_config_refusal_says_what_a3_said_in_the_journal_only(h0):
    """A3's words name the config's keys and values — workspace ids, resource groups: the
    journal (make imladris-cd-status) has them, #deploy only says where to look."""
    res = h0.run(FAKE_CONFIG_FAIL="1")
    assert "quarantaine_nsg" in res.stdout
    assert "quarantaine_nsg" not in json.dumps(h0.posts()) and "cd-status" in json.dumps(h0.posts())


# ── health, and going back ─────────────────────────────────────────────────────────

def test_an_unhealthy_release_is_rolled_back_said_and_not_tried_again(h0):
    assert h0.run(FAKE_SICK="v0.4.0").returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    calls = h0.calls()
    assert not [c for c in calls[calls.index("tag eregion-glorfindel:v0.4.0 eregion-glorfindel"):] if c.startswith("build")]
    assert "tag eregion-glorfindel:v0.3.1 eregion-glorfindel" in calls      # a retag, no build
    (alert,) = _alerts(h0)
    assert alert["embeds"][0]["title"].startswith("↩️") and "restart" in alert["embeds"][0]["description"]
    assert h0.outcome("v0.4.0") == "rolled back"
    h0.log.write_text("")
    assert h0.run().returncode == 0 and not any(c.startswith("build") for c in h0.calls())


def test_a_host_deployed_before_h1_can_still_go_back(h0):
    """H0 today: its image was built by the deploy.sh of before H1, as `eregion-glorfindel` only.
    Before switching, the CD tags it by its reference — else no image to go back to."""
    st = h0.docker()
    del st["images"]["eregion-glorfindel:v0.3.1"]
    h0.state.write_text(json.dumps(st))
    assert h0.run(FAKE_SICK="v0.4.0").returncode == 1
    calls = h0.calls()
    assert calls.index("tag eregion-glorfindel eregion-glorfindel:v0.3.1") < calls.index(
        "tag eregion-glorfindel:v0.4.0 eregion-glorfindel")
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "rolled back"


READ_ONLY = "OSError: [Errno 30] Read-only file system: '/app/glorfindel/x.json'\n"


def test_a_release_that_writes_outside_its_mounts_is_rolled_back(h0):
    """V-34 (SEC7): the root filesystem read-only, a write outside the mounts fails in the
    candidate's journal — a regression: H0 goes back, said, with the reason."""
    assert h0.run(FAKE_RULES_LOGS=READ_ONLY).returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "rolled back"
    (alert,) = _alerts(h0)
    assert "Read-only file system" in alert["embeds"][0]["description"]
    assert any(c.startswith("logs --since") for c in h0.calls())


def test_a_read_only_error_that_ran_before_the_switch_is_no_regression(h0):
    """H2's rule: only a regression goes back. What ran already logged it: the release is kept."""
    assert h0.run(FAKE_BASE_LOGS=READ_ONLY, FAKE_RULES_LOGS=READ_ONLY).returncode == 0
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"


def test_the_way_back_is_never_judged_on_the_read_only_probe(agent, monkeypatch):
    seen = []
    monkeypatch.setattr(agent, "read_only_errors", lambda since: seen.append(since) or (["eregion-watch"], []))
    monkeypatch.setattr(agent, "health_once", lambda ref, since: "")
    monkeypatch.setattr(agent, "HEALTH_S", 0.0)
    monkeypatch.setattr(agent, "run_rules_check", lambda budget, label: {"state": "ok", "rules": []})
    assert agent.health("v0.3.1", 0.0, None) == ("", {}) and seen == []
    why, _ = agent.health("v0.4.0", 5.0, None, rules=True, base={"state": "ok", "rules": []})
    assert "Read-only file system" in why and seen == [5.0]
    why, _ = agent.health("v0.4.0", 5.0, None, rules=True, base={"state": "absent", "rules": [],
                                                           "read_only": ["eregion-watch"]})
    assert "Read-only" not in why


def test_a_journal_that_cannot_be_read_is_said_in_orange_never_a_rollback(h0):
    """SEC7, second review: `docker logs` failing proves nothing — H2's rule: said in orange
    with the success, H0 kept."""
    assert h0.run(FAKE_RULES_LOGS_RC="1").returncode == 0
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
    said = json.dumps(h0.posts(), ensure_ascii=False)
    assert "Unreadable logs" in said and "cannot verify" in said


def test_a_heartbeat_from_before_the_switch_is_not_health(h0):
    h0.heartbeat.parent.mkdir(parents=True)
    h0.heartbeat.write_text("old")
    os.utime(h0.heartbeat, (1, 1))
    assert h0.run(FAKE_NO_HEARTBEAT="1").returncode == 1
    assert "No watch heartbeat since the switch" in _alerts(h0)[0]["embeds"][0]["description"]


# H1d (#549): the health judges the watch's beat by its identity, never by two readings of the
# wall clock.

def test_a_wall_clock_set_back_during_the_health_sends_nothing_back(h0):
    """The clock set back 120 s during the switch (the agent's and the watch's): the new watch's
    beats are stamped before `since`, yet they are new beats — the release is kept."""
    res = h0.run(FAKE_CLOCK_BACK_S="120")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed" and _alerts(h0) == []


def test_the_old_watchs_last_beat_is_no_health_for_a_watch_that_never_beats(h0):
    """The watch that ran beats while the switch stops it, killed (SIGKILL: its beat stays); the
    new one never beats. That beat is from after `since`, and from before the switch had
    returned: no green health — H0 goes back, said."""
    assert h0.run(FAKE_LAST_BEAT="1", FAKE_SILENT="v0.4.0").returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "rolled back"
    (alert,) = _alerts(h0)
    assert "No watch heartbeat since the switch" in alert["embeds"][0]["description"]


def test_the_way_back_is_not_judged_on_the_left_releases_last_beat(h0):
    """The same on the way back: v0.4.0 red (V-34), its watch beats as it stops and is killed,
    v0.3.1's never beats — the way back is no healthy one."""
    assert h0.run(FAKE_RULES_LOGS=READ_ONLY, FAKE_LAST_BEAT="1", FAKE_SILENT="v0.3.1").returncode == 1
    assert h0.outcome("v0.4.0") == "rollback failed"


def test_a_pass_taken_up_asks_a_beat_of_the_watch_that_runs(h0):
    """A pass cut after its switch: the beat there, written after the time noted with the switch,
    may be the old watch's last. The release's watch, which never beats, is no health."""
    c2 = h0.commits["c2"]
    st = h0.docker()
    st["images"]["eregion-glorfindel:v0.4.0"] = {"version": "v0.4.0", "revision": c2, "n": 5}
    st["images"]["eregion-glorfindel"] = dict(st["images"]["eregion-glorfindel:v0.4.0"])
    for c in st["containers"].values():
        c.update(version="v0.4.0", revision=c2)
    h0.state.write_text(json.dumps(st))
    _git(h0.vm, h0.env, "checkout", "-q", "--detach", c2)
    (h0.cd / "state.json").write_text(json.dumps({"outcomes": {"v0.4.0": {
        "result": "switching", "from": "v0.3.1", "url": "", "why": "", "at": time.time() - 2}}, "said": {}}))
    h0.heartbeat.parent.mkdir(parents=True, exist_ok=True)
    h0.heartbeat.write_text("the old watch's last beat")
    res = h0.run(FAKE_SILENT="v0.4.0")
    assert "Resuming an interrupted pass" in res.stdout and res.returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "rolled back"


def test_a_beat_is_another_file_whatever_its_time(agent, monkeypatch, tmp_path):
    """Two beats stamped at the same nanosecond (a clock set back) are two beats: the watch
    renames a new file over the old one (SEC17), another inode. None when there is none."""
    hb = tmp_path / "watch_heartbeat"
    monkeypatch.setattr(agent, "HEARTBEAT", hb)
    assert agent.beat() is None

    def write():
        tmp = hb.with_name("beat.tmp")
        tmp.write_text("now")
        os.utime(tmp, ns=(10**18, 10**18))
        os.replace(tmp, hb)
    write()
    first = agent.beat()
    write()
    assert first is not None and agent.beat() != first and agent.beat()[1] == first[1]


def test_a_console_that_does_not_answer_is_not_health(h0):
    h0.fake.console_status = 503
    assert h0.run().returncode == 1
    assert "console" in _alerts(h0)[0]["embeds"][0]["description"]


def test_retry_tries_the_release_again(h0):
    h0.run(FAKE_SICK="v0.4.0")
    res = h0.run("retry")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"


def test_a_failed_rollback_is_said_loudly(h0):
    assert h0.run(FAKE_SICK="v0.4.0", EREGION_CD_HEALTH_S="0.1").returncode == 1
    h0.log.write_text("")
    h0.fake.requests.clear()
    state = json.loads((h0.cd / "state.json").read_text())
    state["outcomes"].clear()
    (h0.cd / "state.json").write_text(json.dumps(state))
    h0.fake.console_status = 503                                     # nothing is healthy now
    assert h0.run().returncode == 1
    (alert,) = _alerts(h0)
    assert alert["embeds"][0]["title"].startswith("🔥") and h0.outcome("v0.4.0") == "rollback failed"


# ── the first installation, by hand: a dry run ─────────────────────────────────────

def test_check_verifies_builds_and_preflights_but_never_switches(h0):
    res = h0.run("check")
    assert res.returncode == 0, res.stdout + res.stderr
    images = h0.docker()["images"]
    assert "eregion-glorfindel:v0.4.0" in images and images["eregion-glorfindel"]["version"] == "v0.3.1"
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    (post,) = h0.posts()
    assert post["embeds"][0]["title"] == "✅ Dry run: v0.4.0 is ready" and post["flags"] == 4096
    assert h0.outcome("v0.4.0") is None


def test_check_says_a_refusal_without_remembering_it(h0):
    assert h0.run("check", FAKE_CONFIG_FAIL="1").returncode == 1
    assert h0.posts()[0]["embeds"][0]["title"].startswith("⛔ Dry run") and h0.outcome("v0.4.0") is None


# ── one pass at a time, secrets kept, the agent's own updates said ─────────────────

def test_one_pass_at_a_time_and_none_during_a_deployment_by_hand(h0):
    with open(h0.home / ".eregion-deploy.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        res = h0.run()
    assert res.returncode == 0 and "Deployment in progress" in res.stdout and h0.calls() == []


def test_the_webhook_never_shows_even_when_discord_fails(h0):
    h0.fake.fail["/api/webhooks"] = 500
    res = h0.run()
    assert res.returncode == 0 and h0.running() == {"v0.4.0"}
    assert "HTTP 500" in res.stderr and SECRET not in res.stdout + res.stderr


def test_a_release_with_another_agent_says_to_reinstall_it(tmp_path, fake):
    h0 = H0(tmp_path, fake, c2_files={"infra/glorfindel-host/cd/eregion_cd.py": "# a newer agent\n"})
    assert h0.run().returncode == 0
    assert any(t.startswith("🔧 CD agent update required") for t in _titles(h0))
    assert "eregion_cd.py" in h0.posts()[-1]["embeds"][0]["description"]
    assert (h0.cd / "eregion_cd.py").read_text() == AGENT.read_text()     # never replaced by itself


def test_the_installation_never_carries_the_bots_token(tmp_path):
    conf = tmp_path / "discord.env"
    conf.write_text("EREGION_DISCORD_BOT_TOKEN=BOT-SECRET\nEREGION_DISCORD_WEBHOOK_DEPLOY=https://x/hook\n"
                    "EREGION_DISCORD_MENTION=42\nEREGION_DISCORD_WEBHOOK_AGENTS=https://x/agents\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("EREGION_")}
    res = subprocess.run([sys.executable, str(AGENT), "export-discord-env"], capture_output=True, text=True,
                         env={**env, "EREGION_DISCORD_ENV": str(conf)}, timeout=30)
    assert res.returncode == 0
    assert res.stdout.splitlines() == ["EREGION_DISCORD_WEBHOOK_DEPLOY=https://x/hook", "EREGION_DISCORD_MENTION=42"]


def test_the_timer_runs_the_installed_agent_and_starts_disabled():
    cd = ROOT / "infra" / "glorfindel-host" / "cd"
    service, install = (cd / "eregion-cd.service").read_text(), (cd / "install.sh").read_text()
    assert "ExecStart=/usr/bin/python3 @HOME@/.eregion-cd/eregion_cd.py run" in service
    assert "User=@USER@" in service and "OnUnitActiveSec=5min" in (cd / "eregion-cd.timer").read_text()
    assert "enable" not in "\n".join(line for line in install.splitlines() if not line.lstrip().startswith("#")
                                      and "disable" not in line and "is-enabled" not in line and "enabled" not in line)


# SEC-Ja (#1986, V-29): the sandbox of the CD's and the probe's units — the user's, never more; the system read-only,
# its home writable (the pass writes across it), its shell, its keys and the CD's own code read-only all the same.
_USER_SANDBOX = {
    "NoNewPrivileges": ["yes"], "CapabilityBoundingSet": [""], "PrivateTmp": ["yes"], "PrivateDevices": ["yes"],
    "ProtectSystem": ["strict"], "ProtectHome": ["read-only"], "ReadWritePaths": ["@HOME@"],
    "ProtectKernelTunables": ["yes"], "ProtectKernelModules": ["yes"], "ProtectKernelLogs": ["yes"],
    "ProtectControlGroups": ["yes"], "ProtectClock": ["yes"], "ProtectHostname": ["yes"],
    "RestrictNamespaces": ["yes"], "RestrictRealtime": ["yes"], "RestrictSUIDSGID": ["yes"],
    "LockPersonality": ["yes"], "SystemCallArchitectures": ["native"],
    "RestrictAddressFamilies": ["AF_UNIX AF_INET AF_INET6 AF_NETLINK"],
}


@pytest.mark.parametrize("name", ["eregion-cd.service", "harness-probe.service"])
def test_the_cd_and_the_probe_run_in_their_sandbox(name):
    from .test_host_notoken import _unit
    s = _unit(name)
    for key, want in _USER_SANDBOX.items():
        assert s.get(key) == want, (name, key, s.get(key))
    ro = " ".join(s["ReadOnlyPaths"]).split()
    assert all(p.startswith("-@HOME@/") for p in ro), ro            # under the home, an absent one no failure
    for kept in (".ssh", ".bashrc", ".profile", ".eregion-cd/eregion_cd.py", ".eregion-cd/deploy.sh",
                 ".eregion-cd/cosign", ".eregion-cd/published_image.py", ".eregion-cd/discord.env",
                 ".eregion-cd/harness_probe.py", ".eregion-cd/install.sh", ".eregion-cd/notoken.sh",
                 ".eregion-cd/notify_discord.py", ".eregion-cd/chat_text.py", ".eregion-cd/installed-from",
                 ".bash_profile"):
        assert f"-@HOME@/{kept}" in ro, (name, kept)
    # never a writable path outside the home, nor the user's namespace that would lose the docker group
    assert s["ReadWritePaths"] == ["@HOME@"] and "PrivateUsers" not in s and "DynamicUser" not in s
    assert s["User"] == ["@USER@"]


# ── after the review of 28/10 ──────────────────────────────────────────────────────

def _images(h0, **tags):
    st = h0.docker()
    for tag, (version, n) in tags.items():
        st["images"][f"eregion-glorfindel:{tag}"] = {"version": version, "revision": h0.commits["c1"], "n": n}
    h0.state.write_text(json.dumps(st))


def test_two_refused_candidates_then_a_sick_release_still_go_back(h0):
    """1: nothing is pruned before the health is green. Two newer candidates (refused before,
    their images kept) made the one before the oldest: a prune at the switch removed it."""
    _images(h0, **{"v0.3.5": ("v0.3.5", 1), "v0.3.6": ("v0.3.6", 2)})
    assert h0.run(FAKE_SICK="v0.4.0").returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "rolled back"
    assert not any(c.startswith("image rm eregion-glorfindel") for c in h0.calls())


def test_after_a_green_health_the_old_images_go_and_the_one_before_stays(h0):
    _images(h0, **{"v0.2.0": ("v0.2.0", 1), "v0.3.5": ("v0.3.5", 2), "v0.3.6": ("v0.3.6", 3)})
    assert h0.run().returncode == 0
    images = h0.docker()["images"]
    assert "eregion-glorfindel:v0.3.1" in images and "eregion-glorfindel:v0.4.0" in images
    assert "eregion-glorfindel:v0.2.0" not in images


def test_no_way_back_no_switch(h0):
    """The image running now has neither its tag nor its label: refused, nothing moves."""
    st = h0.docker()
    del st["images"]["eregion-glorfindel:v0.3.1"]
    st["images"]["eregion-glorfindel"]["version"] = "v0.2.0"
    h0.state.write_text(json.dumps(st))
    assert h0.run().returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    assert "No rollback image eregion-glorfindel:v0.3.1" in _alerts(h0)[0]["embeds"][0]["description"]
    assert not any(c.startswith(("tag eregion-glorfindel:v0.4.0", "compose --profile")) for c in h0.calls())


@pytest.mark.parametrize("sick", [False, True])
def test_a_pass_cut_after_its_switch_is_taken_up(h0, sick):
    """2: a reboot or a timeout between the switch and the end of the health. The next pass
    reads the switch it wrote down, watches the health, keeps the release or goes back."""
    import time
    c2 = h0.commits["c2"]
    st = h0.docker()
    st["images"]["eregion-glorfindel:v0.4.0"] = {"version": "v0.4.0", "revision": c2, "n": 5}
    st["images"]["eregion-glorfindel"] = dict(st["images"]["eregion-glorfindel:v0.4.0"])
    for c in st["containers"].values():
        c.update(version="v0.4.0", revision=c2, status="restarting" if sick else "running", restarts=4 if sick else 0)
    h0.state.write_text(json.dumps(st))
    _git(h0.vm, h0.env, "checkout", "-q", "--detach", c2)
    (h0.cd / "state.json").write_text(json.dumps({"outcomes": {"v0.4.0": {
        "result": "switching", "from": "v0.3.1", "url": "", "why": "", "at": time.time() - 2}}, "said": {}}))
    h0.heartbeat.parent.mkdir(parents=True, exist_ok=True)
    h0.heartbeat.write_text("now")
    res = h0.run()
    assert "Resuming an interrupted pass" in res.stdout
    if sick:
        assert res.returncode == 1 and h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "rolled back"
    else:
        assert res.returncode == 0, res.stdout + res.stderr
        assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
        assert "Resumed after interruption" in h0.posts()[-1]["embeds"][0]["description"]


def test_running_already_but_not_all_three_is_said(h0):
    """2: “runs already” means the three containers, not the watch alone."""
    assert h0.run().returncode == 0
    st = h0.docker()
    st["containers"]["eregion-war-room"]["version"] = "v0.3.1"
    h0.state.write_text(json.dumps(st))
    h0.fake.requests.clear()
    assert h0.run().returncode == 0 and h0.run().returncode == 0
    (alert,) = _alerts(h0)
    assert "eregion-war-room" in alert["embeds"][0]["description"]


def test_a_moved_tag_is_refused(h0):
    """4: v0.4.0 deployed, then its tag rewritten onto a newer commit of main: refused, said."""
    assert h0.run().returncode == 0
    work = h0.tmp / "work"
    _git(work, h0.env, "checkout", "-q", "main")
    (work / "app.py").write_text("V = 3\n")
    _git(work, h0.env, "commit", "-qam", "c3")
    _git(work, h0.env, "tag", "-f", "v0.4.0")
    _git(work, h0.env, "push", "-q", "--force", "origin", "main", "refs/tags/v0.4.0")
    assert h0.run().returncode == 1
    assert h0.running() == {"v0.4.0"} and h0.head() == h0.commits["c2"]
    assert "changed" in _alerts(h0)[-1]["embeds"][0]["description"]


def test_the_main_ci_job_is_waited_for_an_hour_then_refused(h0):
    """Another workflow can finish before the CI's job is even created: a wait, not a refusal."""
    h0.fake.gh["checks"][h0.commits["c2"]] = [{"name": "Components", "status": "completed", "conclusion": "success"}]
    assert h0.run().returncode == 0 and h0.run().returncode == 0
    assert [t.split(" ")[0] for t in _titles(h0)] == ["⏳"] and h0.outcome("v0.4.0") is None
    state = json.loads((h0.cd / "state.json").read_text())
    state["waits"]["v0.4.0 lint + tests (py3.11)"] = 12
    (h0.cd / "state.json").write_text(json.dumps(state))
    assert h0.run().returncode == 1
    assert "“lint + tests (py3.11)” did not run" in _alerts(h0)[0]["embeds"][0]["description"]


@pytest.mark.parametrize("machine", MACHINES)
def test_a_release_without_the_invariants_jobs_waits_an_hour_then_is_refused(h0, machine):
    """CIJ1 (#1923, Jonathan, 09/12): the machine's own job is required as the rest. A release whose commit
    never ran it (0.8.3 and before: the machine was a step of « lint + tests ») waits an hour for it,
    then is refused — the way back to it is `make imladris-start REF=<tag>`, never the CD."""
    _checks(h0, **{machine: None})
    assert h0.run().returncode == 0 and h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") is None
    assert _titles(h0) == [f"⏳ v0.4.0 is waiting for required CI (“{machine}”)"]
    state = json.loads((h0.cd / "state.json").read_text())
    state["waits"][f"v0.4.0 {machine}"] = 12
    (h0.cd / "state.json").write_text(json.dumps(state))
    assert h0.run().returncode == 1 and h0.running() == {"v0.3.1"}
    assert f"“{machine}” did not run" in _alerts(h0)[-1]["embeds"][0]["description"]
    _nothing_moved(h0)


def test_the_version_is_compared_exactly(h0):
    assert h0.run(FAKE_PKG_VERSION="0.4.01").returncode == 1
    assert "0.4.01" in _alerts(h0)[0]["embeds"][0]["description"]


def test_the_config_compose_mounts_is_the_one_preflighted(h0, tmp_path):
    cfg = tmp_path / "elsewhere.yaml"
    cfg.write_text("autonomy: {}\n")
    (h0.vm / ".env").write_text(f"EREGION_CONSOLE_TOKEN=tok\nEREGION_CONFIG={cfg}\n")
    assert h0.run().returncode == 0
    assert any(f"{cfg}:/app/glorfindel-config.yaml:ro" in c for c in h0.calls())


def test_a_malformed_release_is_quiet(h0):
    h0.fake.gh["release"] = [{"tag_name": "v0.4.0"}]
    res = h0.run()
    assert res.returncode == 0 and "unreadable GitHub response" in res.stdout and h0.posts() == []


def test_an_unexpected_error_is_said_once(h0, tmp_path):
    for _ in range(2):
        res = h0.run(EREGION_CD_REPO=str(tmp_path / "no-such-checkout"))
        assert res.returncode == 1
    (alert,) = _alerts(h0)
    assert alert["embeds"][0]["title"] == "⚠️ Imladris CD failed"


def test_check_pulls_verifies_and_preflights_the_release_running_already(h0):
    """6: v0.4.0 runs; the dry run still checks it on the real Docker — aside, then gone. CI3:
    its published image, pulled by digest and proven — the path the next release takes."""
    assert h0.run().returncode == 0
    h0.fake.requests.clear()
    h0.log.write_text("")
    res = h0.run("check")
    assert res.returncode == 0, res.stdout + res.stderr
    assert f"tag ghcr.io/{GHCR_REPO}@{h0.digest} eregion-glorfindel:check-v0.4.0" in h0.calls()
    assert not any(c.startswith("build") for c in h0.calls())
    assert "eregion-glorfindel:check-v0.4.0" not in h0.docker()["images"]
    assert h0.running() == {"v0.4.0"}
    assert h0.posts()[0]["embeds"][0]["title"] == "✅ Dry run: running release v0.4.0 pulled by digest, verified and preflighted"


# ── after the second review of 28/10 ───────────────────────────────────────────────

def _cut_switch(h0):
    import time
    (h0.cd / "state.json").write_text(json.dumps({"outcomes": {"v0.4.0": {
        "result": "switching", "from": "v0.3.1", "url": "", "why": "", "at": time.time() - 2}}, "said": {}}))


def test_a_cut_switch_then_a_deployment_by_hand_is_left_alone(h0):
    """1: the switch to v0.4.0 cut, then Jonathan deploys a hotfix by hand: the next pass
    never puts v0.3.1 back over it."""
    _cut_switch(h0)
    st = h0.docker()
    st["images"]["eregion-glorfindel:hotfix"] = {"version": "hotfix", "revision": h0.commits["c2"], "n": 7}
    for c in st["containers"].values():
        c.update(version="hotfix")
    h0.state.write_text(json.dumps(st))
    h0.publish("v0.3.1")
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"hotfix"} and h0.outcome("v0.4.0") == "superseded"
    assert not any(c.startswith(("tag ", "compose ")) for c in h0.calls())
    (post,) = h0.posts()
    assert post["embeds"][0]["title"].startswith("ℹ️") and not post.get("content")


def test_a_switch_cut_before_the_containers_moved_is_interrupted_not_sick(h0):
    """1: cut after the checkout, before compose: H0 put back in one piece on v0.3.1, the
    release never called sick nor marked rolled back — and the next pass deploys it."""
    _cut_switch(h0)
    _git(h0.vm, h0.env, "checkout", "-q", "--detach", h0.commits["c2"])
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    assert h0.outcome("v0.4.0") == "interrupted" and not _alerts(h0)
    assert h0.posts()[-1]["embeds"][0]["title"].startswith("⏸️")
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"


def test_retry_keeps_a_cut_switch(h0):
    _cut_switch(h0)
    st = json.loads((h0.cd / "state.json").read_text())
    st["outcomes"]["v0.3.9"] = {"result": "refused", "why": "x", "at": 1}
    (h0.cd / "state.json").write_text(json.dumps(st))
    res = h0.run("retry")
    assert "Resuming an interrupted pass" in res.stdout and h0.outcome("v0.3.9") is None


# ── after the third review of 28/10 ────────────────────────────────────────────────

def test_a_watch_gone_after_a_cut_compose_is_put_back_not_superseded(h0):
    """1: cut during `compose up` — the old watch removed, the new one not created yet. Not a
    deployment by hand: H0 put back on v0.3.1, Glorfindel running again."""
    _cut_switch(h0)
    st = h0.docker()
    del st["containers"]["eregion-watch"]
    h0.state.write_text(json.dumps(st))
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.outcome("v0.4.0") == "interrupted"
    assert h0.running() == {"v0.3.1"} and "eregion-watch" in h0.docker()["containers"]


def test_a_switch_interrupted_twice_is_refused_and_said(h0):
    """2: a switch always cut at the same place is not tried forever without a word."""
    _cut_switch(h0)
    assert h0.run().returncode == 0 and h0.outcome("v0.4.0") == "interrupted"
    state = json.loads((h0.cd / "state.json").read_text())
    state["outcomes"]["v0.4.0"].update(result="switching", **{"from": "v0.3.1"})
    (h0.cd / "state.json").write_text(json.dumps(state))
    assert h0.run().returncode == 1 and h0.outcome("v0.4.0") == "refused"
    (alert,) = _alerts(h0)
    assert "interrupted twice" in alert["embeds"][0]["title"]
    h0.log.write_text("")
    assert h0.run().returncode == 0 and not any(c.startswith("build") for c in h0.calls())
    res = h0.run("retry")
    assert res.returncode == 0 and h0.outcome("v0.4.0") == "deployed"


# ── “CD agent update required” only for a newer release (28/10, after v0.4.1) ──

def test_a_release_older_than_the_agent_never_asks_to_reinstall_it(tmp_path, fake):
    """v0.4.1 had no H1: its deploy.sh is older than the agent's, and installing from it
    would break the CD. The agent was installed from a later commit: nothing said."""
    h0 = H0(tmp_path, fake, c2_files={"infra/glorfindel-host/cd/eregion_cd.py": "# an older agent\n"})
    work = h0.tmp / "work"
    _git(work, h0.env, "checkout", "-q", "main")
    (work / "app.py").write_text("V = 3\n")
    _git(work, h0.env, "commit", "-qam", "c3: the agent's own commit")
    _git(work, h0.env, "push", "-q", "origin", "main")
    (h0.cd / "installed-from").write_text(_git(work, h0.env, "rev-parse", "HEAD") + "\n")
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert not any("CD agent" in t for t in _titles(h0)) and "at least as recent" in res.stdout


@pytest.mark.parametrize("installed_from", [None, "HEAD", "side"])
def test_an_agent_whose_origin_is_lost_says_it_once_without_the_mention(tmp_path, fake, installed_from):
    """installed-from missing, a ref name (HEAD made every release look newer), or a commit off
    main (a lot's branch: no release will descend from it): never “🔧”, said once, silent."""
    h0 = H0(tmp_path, fake, c2_files={"infra/glorfindel-host/cd/eregion_cd.py": "# another agent\n"})
    if installed_from is None:
        (h0.cd / "installed-from").unlink()
    else:
        (h0.cd / "installed-from").write_text(h0.commits.get(installed_from, installed_from) + "\n")
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert not any("CD agent update required" in t for t in _titles(h0))
    (info,) = [p for p in h0.posts() if p["embeds"][0]["title"].startswith("ℹ️ The CD agent")]
    assert not info.get("content") and info["flags"] == 4096


def test_a_newer_release_with_the_same_agent_says_nothing(tmp_path, fake):
    """The release is newer than the agent, its three files are the installed ones: nothing to update."""
    same = {path: (ROOT / path).read_text(encoding="utf-8") for path in (
        "infra/glorfindel-host/cd/eregion_cd.py", "infra/glorfindel-host/deploy.sh", "scripts/notify_discord.py",
        "glorfindel/chat_text.py")}
    h0 = H0(tmp_path, fake, c2_files=same)
    res = h0.run()
    assert res.returncode == 0, res.stdout + res.stderr
    assert not any("CD agent" in t or "L'agent de CD" in t for t in _titles(h0))


def test_the_installation_writes_the_commit_it_installs_from():
    """CDI1 (#918): the recipe lives in the owned script; tests/unit/test_host_cd_install.py runs it."""
    script = (ROOT / "infra" / "glorfindel-host" / "cd" / "install_from_workstation.sh").read_text()
    assert "git rev-parse HEAD | on_imladris 'cat > .eregion-cd/installed-from'" in script


# ── H2 (#266): every rule the release loads runs once after the switch ─────────────────
# Placeholders only (never a real infrastructure): what an error may carry, that #deploy never says.
WS = "00000000-0000-0000-0000-0000000000aa"
SUB = "00000000-0000-0000-0000-0000000000bb"
LEAKS = (WS, SUB, "/subscriptions/", "rg-example", "vm-example-01", "internal.example.net", "10.0.0.4")
NO_CHECK = "Usage: glorfindel rules [OPTIONS]\nTry 'glorfindel rules --help' for help.\n\nError: No such option: --live\n"


def _rules(*rules, error=""):
    return json.dumps({"schema": "eregion.rules-check/1", "live": True, "error": error, "rules": list(rules)})


def _rule(name, status="ok", kind="", error="", code=""):
    return {"name": name, "status": status, "rows": 0 if status == "ok" else None, "kind": kind, "error": error,
            "code": code}


def _execs(h0):
    return h0.docker().get("execs", [])


def _desc(post):
    return post["embeds"][0]["description"]


def _titled(h0, start):
    return [p for p in h0.posts() if p["embeds"][0]["title"].startswith(start)]


def _arg(args, flag):
    return float(args[args.index(flag) + 1])


BROKEN = _rule("sudo-root", "error", "syntax", f"Query could not be parsed at 'BROKEN' — workspace {WS} at "
               f"/subscriptions/{SUB}/resourceGroups/rg-example on vm-example-01.internal.example.net (10.0.0.4)",
               "SYN0002")


def test_the_rules_run_once_before_and_once_after_the_switch(h0):
    res = h0.run(FAKE_RULES_OUT=_rules(_rule("ssh-brute-force"), _rule("sudo-root")))
    assert res.returncode == 0, res.stdout + res.stderr
    before, after = _execs(h0)                                # once each, never again
    assert (before["container"], before["on"]) == ("eregion-watch", "v0.3.1")   # what ran, before it moved
    assert (after["container"], after["on"]) == ("eregion-watch", "v0.4.0")     # the candidate, switched to
    for ex in (before, after):
        assert ex["args"][:5] == ["glorfindel", "rules", "check", "--live", "--json"]
        assert 0 < _arg(ex["args"], "--query-timeout") <= _arg(ex["args"], "--total")
    calls = h0.calls()
    assert calls.index(next(c for c in calls if c.startswith("exec "))) < calls.index(
        "tag eregion-glorfindel:v0.4.0 eregion-glorfindel")
    (ok,) = _titled(h0, "✅")
    assert "Rules: 2 of 2" in _desc(ok) and h0.outcome("v0.4.0") == "deployed"
    assert not _titled(h0, "⚠️")


def test_a_rule_without_rows_is_no_error(h0):
    """Zero rows is the usual answer of a rule: nothing happened."""
    assert h0.run(FAKE_RULES_OUT=_rules(_rule("quiet"))).returncode == 0
    assert h0.running() == {"v0.4.0"} and not _alerts(h0)


@pytest.mark.parametrize("rule, said", [
    (BROKEN, "invalid query (SYN0002)"),
    (_rule("sudo-root", "error", "table", "'where' operator: Failed to resolve table 'NoSuchTable'", "SEM0100"),
     "table or column missing (SEM0100)"),
    (_rule("sudo-root", "error", "backend", "workspace en ligne sans backend"), "backend not linked"),
])
def test_a_rule_ok_before_and_broken_after_rolls_back_said_by_name_kind_and_code(h0, rule, said):
    base = _rules(_rule("ssh-brute-force"), _rule("sudo-root"))
    out = _rules(_rule("ssh-brute-force"), rule)
    assert h0.run(FAKE_BASE_OUT=base, FAKE_RULES_OUT=out, FAKE_RULES_RC="1").returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"] and h0.outcome("v0.4.0") == "rolled back"
    (alert,) = _alerts(h0)
    assert alert["embeds"][0]["title"].startswith("↩️")
    assert "“sudo-root”" in _desc(alert) and said in _desc(alert) and "broken by this release" in _desc(alert)
    posted = json.dumps(h0.posts(), ensure_ascii=False)
    assert "BROKEN" not in posted and "Failed to resolve" not in posted     # the error's words: the journal only
    for leak in LEAKS:
        assert leak not in posted, leak
    assert [e["on"] for e in _execs(h0)] == ["v0.3.1", "v0.4.0"]           # the way back runs no check


def test_a_new_rule_broken_in_the_release_rolls_back(h0):
    """Absent before, in a lasting error after: this release brought it."""
    assert h0.run(FAKE_RULES_OUT=_rules(_rule("ssh-brute-force"), BROKEN), FAKE_RULES_RC="1").returncode == 1
    assert h0.running() == {"v0.3.1"} and "“sudo-root”" in _desc(_alerts(h0)[0])


def test_a_rule_broken_before_as_after_is_said_with_the_mention_never_a_rollback(h0):
    """A table the workspace never had (C2's AuditLogs on H0, maybe), a client rule broken, a role
    taken away: the release did not bring it — H0 keeps it, Jonathan is told."""
    base = _rules(_rule("ssh-brute-force"), _rule("entra-app-consent", "error", "table", "x", "SEM0100"))
    out = _rules(_rule("ssh-brute-force"), _rule("entra-app-consent", "error", "table", "x", "SEM0100"))
    res = h0.run(FAKE_BASE_OUT=base, FAKE_BASE_RC="1", FAKE_RULES_OUT=out, FAKE_RULES_RC="1")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
    (warn,) = _titled(h0, "⚠️")
    assert warn.get("content") == "<@42>"
    assert "“entra-app-consent”" in _desc(warn) and "before the switch" in _desc(warn)


def test_a_reference_without_the_command_compares_nothing_and_rolls_nothing_back(h0):
    """v0.4.3 and before: no `rules check` in what runs — “No comparison”, in orange."""
    res = h0.run(FAKE_BASE_OUT=NO_CHECK, FAKE_BASE_RC="2", FAKE_RULES_OUT=_rules(_rule("ssh-brute-force"), BROKEN),
                 FAKE_RULES_RC="1")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
    (warn,) = _titled(h0, "⚠️")
    assert "No comparison" in _desc(warn) and "“sudo-root”" in _desc(warn) and warn.get("content") == "<@42>"


def test_a_reference_with_an_error_that_may_pass_rolls_nothing_back(h0):
    """sudo-root unproven before (a 429): nothing says it was ok — no rollback, said."""
    base = _rules(_rule("ssh-brute-force"), _rule("sudo-root", "unproven", "throttled", "Too Many Requests", "429"))
    res = h0.run(FAKE_BASE_OUT=base, FAKE_BASE_RC="3", FAKE_RULES_OUT=_rules(_rule("ssh-brute-force"), BROKEN),
                 FAKE_RULES_RC="1")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and "“sudo-root”" in _desc(_titled(h0, "⚠️")[0])


@pytest.mark.parametrize("status", ["unproven", "error"])
@pytest.mark.parametrize("kind, code", [("throttled", "429"), ("service", "503"), ("network", "ServiceRequestError"),
                                        ("auth", "ClientAuthenticationError"), ("partial", "RuntimeError"),
                                        ("other", "Exception")])
def test_an_error_that_may_pass_keeps_the_release(h0, kind, code, status):
    """The command says these unproven; the CD rolls back on its own list of lasting kinds only —
    even for one a command would call an error."""
    out = _rules(_rule("ssh-brute-force"), _rule("sudo-root", status, kind, "x", code))
    res = h0.run(FAKE_RULES_OUT=out, FAKE_RULES_RC="3")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
    (warn,) = _titled(h0, "⚠️")
    assert "“sudo-root”" in _desc(warn)
    if status == "unproven":
        assert "unverified" in _desc(warn) and not warn.get("content")


def test_what_a_rule_says_is_escaped_for_discord(h0):
    """SEC6: a rule's name and code are text from outside — no masked link, no mention."""
    out = _rules(_rule("[Support](https://evil.example.com) @everyone", "error", "syntax", "**bold**", "SEM`0100"))
    assert h0.run(FAKE_RULES_OUT=out, FAKE_RULES_RC="1").returncode == 1
    text = _desc(_alerts(h0)[0])
    assert "\\[Support\\]" in text and "evil.example.com" not in text and "@​everyone" in text
    assert "bold" not in text and "`" not in text


def test_rules_without_an_answer_are_said_never_a_rollback(h0):
    out = _rules(_rule("ssh-brute-force"), _rule("slow-one", "timeout", "timeout", "pas de réponse en 20 s"))
    res = h0.run(FAKE_RULES_OUT=out, FAKE_RULES_RC="3")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed" and not _alerts(h0)
    (slow,) = _titled(h0, "⚠️")
    assert "slow-one" in _desc(slow) and "timed out" in _desc(slow)
    assert len(_execs(h0)) == 2                                # said, not tried again


def test_a_check_that_never_ends_is_cut_said_and_the_release_kept(h0):
    import time
    started = time.monotonic()
    res = h0.run(FAKE_RULES_SLEEP="20", FAKE_REAL_RULES_TIMEOUT="1", EREGION_CD_RULES_MARGIN_S="0.5")
    assert time.monotonic() - started < 15                    # cut at its budget, never waited for
    assert res.returncode == 0, res.stdout + res.stderr
    assert "Rules (after the switch): stopped after 1 s" in res.stdout
    assert h0.running() == {"v0.4.0"} and len(_execs(h0)) == 2
    assert "unverified" in _desc(_titled(h0, "⚠️")[0])


def test_a_slow_fake_check_still_reports_its_rule_result(h0):
    out = _rules(_rule("sudo-root", "unproven", "partial", "x", "RuntimeError"))
    res = h0.run(FAKE_RULES_OUT=out, FAKE_RULES_RC="3", FAKE_RULES_SLEEP="1.2")
    assert res.returncode == 0, res.stdout + res.stderr
    assert h0.running() == {"v0.4.0"} and h0.outcome("v0.4.0") == "deployed"
    assert "“sudo-root”" in _desc(_titled(h0, "⚠️")[0])


def test_a_release_from_before_h2_is_kept_its_rules_unproven(h0):
    """Its `glorfindel rules` takes no `check`: click's code 2 and its words — said, not a rollback."""
    res = h0.run(FAKE_RULES_OUT=NO_CHECK, FAKE_RULES_RC="2")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "unchecked" in _desc(_titled(h0, "✅")[0])


def test_a_code_2_that_is_no_missing_command_is_said_in_orange(h0):
    res = h0.run(FAKE_RULES_OUT="", FAKE_RULES_ERR="Error: Invalid value for '--total': 9999 is not in the range",
                 FAKE_RULES_RC="2")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "rejected its options" in _desc(_titled(h0, "⚠️")[0]) and "unchecked" not in json.dumps(h0.posts())


@pytest.mark.parametrize("out, rc, said", [
    ("Traceback (most recent call last):\n  ImportError: boom", "1", "No readable output"),
    (_rules(error="glorfindel-config.yaml refusé par la lecture stricte (A3)"), "1", "A3"),
    (_rules(), "0", "no rules loaded"),
])
def test_a_check_that_proves_nothing_where_the_reference_was_checked_rolls_back(h0, out, rc, said):
    assert h0.run(FAKE_RULES_OUT=out, FAKE_RULES_RC=rc).returncode == 1
    assert h0.running() == {"v0.3.1"} and said in _desc(_alerts(h0)[0])


def test_the_full_words_go_to_the_journal_only(h0):
    res = h0.run(FAKE_RULES_OUT=_rules(_rule("ssh-brute-force"), BROKEN), FAKE_RULES_RC="1",
                 FAKE_RULES_ERR=f"sudo-root [error/syntax] : (BadArgumentError) workspace {WS}\n")
    assert WS in res.stdout                                    # the journal (journalctl, private)
    assert WS not in json.dumps(h0.posts())


def test_a_switch_taken_up_after_a_cut_compares_with_what_was_checked_before(h0):
    import time
    c2 = h0.commits["c2"]
    st = h0.docker()
    st["images"]["eregion-glorfindel:v0.4.0"] = {"version": "v0.4.0", "revision": c2, "n": 5}
    st["images"]["eregion-glorfindel"] = dict(st["images"]["eregion-glorfindel:v0.4.0"])
    for c in st["containers"].values():
        c.update(version="v0.4.0", revision=c2)
    h0.state.write_text(json.dumps(st))
    _git(h0.vm, h0.env, "checkout", "-q", "--detach", c2)
    base = {"state": "ok", "rules": [{"name": "sudo-root", "status": "ok"}]}
    (h0.cd / "state.json").write_text(json.dumps({"outcomes": {"v0.4.0": {
        "result": "switching", "from": "v0.3.1", "url": "", "why": "", "at": time.time() - 2, "base": base}},
        "said": {}}))
    h0.heartbeat.parent.mkdir(parents=True, exist_ok=True)
    h0.heartbeat.write_text("now")
    res = h0.run(FAKE_RULES_OUT=_rules(BROKEN), FAKE_RULES_RC="1")
    assert "Resuming an interrupted pass" in res.stdout and res.returncode == 1
    assert h0.running() == {"v0.3.1"} and h0.outcome("v0.4.0") == "rolled back"


# The agent, imported as a module (its functions alone): sys.path is put back after.
def _load_agent(monkeypatch):
    import importlib.util
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("eregion_cd_h2", AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.read_only_errors = lambda since: ([], [])   # no real docker here (V-34's own tests set it)
    return mod


@pytest.fixture
def agent(monkeypatch):
    return _load_agent(monkeypatch)


@pytest.mark.parametrize("budget", [3.0, 40.0, 180.0, 900.0])
def test_the_rules_check_fits_in_what_is_left_of_the_health(agent, monkeypatch, budget):
    seen = {}

    def run(args, **kw):
        seen.update(args=args, timeout=kw["timeout"])
        return subprocess.CompletedProcess(args, 0, _rules(_rule("a")), "")
    monkeypatch.setattr(agent.subprocess, "run", run)
    assert agent.run_rules_check(budget, "t")["state"] == "ok"
    total, query = _arg(seen["args"], "--total"), _arg(seen["args"], "--query-timeout")
    assert seen["timeout"] <= budget                                   # within the health
    assert seen["timeout"] <= agent.RULES_S + agent.RULES_MARGIN_S       # and bounded on its own
    assert total <= seen["timeout"] - agent.RULES_MARGIN_S or total <= 0.1
    assert 0 < query <= min(agent.RULE_QUERY_S, total)


@pytest.mark.parametrize("env, want", [
    ({"EREGION_CD_RULES_S": "99999", "EREGION_CD_RULE_QUERY_S": "0"}, (3600, 1)),
    ({"EREGION_CD_RULES_S": "inf", "EREGION_CD_RULE_QUERY_S": "nan"}, (90, 20)),
    ({"EREGION_CD_RULES_S": "x", "EREGION_CD_RULE_QUERY_S": "700"}, (90, 600)),
])
def test_the_rules_settings_stay_within_what_the_command_accepts(monkeypatch, env, want):
    import importlib.util
    monkeypatch.setattr(sys, "path", list(sys.path))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    spec = importlib.util.spec_from_file_location("eregion_cd_h2_env", AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (mod.RULES_S, mod.RULE_QUERY_S) == want


def test_the_rules_run_once_the_watch_is_healthy_even_at_the_last_look(agent, monkeypatch):
    """The rules run once the containers are healthy — once: healthy only at the health's last
    look, they still run, with the one second run_rules_check grants (then said unproven)."""
    import time
    end = time.monotonic() + 0.15
    budgets = []
    monkeypatch.setattr(agent, "HEALTH_S", 0.15)
    monkeypatch.setattr(agent, "STEP_S", 0.03)
    monkeypatch.setattr(agent, "health_once", lambda ref, since: "" if time.monotonic() >= end else "pas encore")
    monkeypatch.setattr(agent, "run_rules_check", lambda budget, label: budgets.append(budget) or {
        "state": "ok", "rules": [_rule("a")]})
    why, proof = agent.health("v0.4.0", 0.0, None, rules=True, base={"state": "ok", "rules": []})
    assert why == "" and proof["note"].startswith("Rules: 1 of 1")
    assert len(budgets) == 1 and budgets[0] <= 0.05
    assert agent.health("v0.3.1", 0.0, None) == ("", {}) and len(budgets) == 1    # the way back: no rule check


def test_the_last_look_comes_after_the_check(agent, monkeypatch):
    """The check took the rest of the health: the containers are looked at once more — a watch
    that died meanwhile is no green health."""
    import time
    looks = iter(["", "eregion-bot : exited, 0 restart(s)"])
    monkeypatch.setattr(agent, "HEALTH_S", 0.05)
    monkeypatch.setattr(agent, "health_once", lambda ref, since: next(looks, "eregion-bot : exited"))
    monkeypatch.setattr(agent, "run_rules_check", lambda budget, label: time.sleep(0.1) or {
        "state": "ok", "rules": [_rule("a")]})
    why, _ = agent.health("v0.4.0", 0.0, None, rules=True, base=None)
    assert why.startswith("eregion-bot")


def test_a_regression_ends_the_health_at_once(agent, monkeypatch):
    import time
    monkeypatch.setattr(agent, "HEALTH_S", 30)
    monkeypatch.setattr(agent, "health_once", lambda ref, since: "")
    monkeypatch.setattr(agent, "run_rules_check", lambda budget, label: {"state": "ok", "rules": [
        _rule("a", "error", "syntax", code="SYN0002")]})
    started = time.monotonic()
    why, _ = agent.health("v0.4.0", 0.0, None, rules=True, base={"state": "ok", "rules": [{"name": "a", "status": "ok"}]})
    assert "broken" in why and time.monotonic() - started < 5   # no need to watch 30 s: H0 goes back now


def test_the_scrub_keeps_what_is_no_host(agent):
    s = agent.scrubbed("LogsQueryStatus.PARTIAL ssh.v2 client_rules.yaml vm-a.internal.example.net example.com")
    assert "LogsQueryStatus.PARTIAL" in s and "ssh.v2" in s and "client\\_rules.yaml" in s
    assert "internal.example.net" not in s and "example.com" not in s


def test_the_commands_json_is_what_the_cd_reads(agent, monkeypatch, tmp_path):
    """The contract, end to end without Docker: `glorfindel rules check --live --json` on a
    fake backend, read and judged by the CD."""
    from click.testing import CliRunner

    import glorfindel.config as config
    import glorfindel.detectors as detectors
    from glorfindel.cli import cli
    from glorfindel.config import GlorfindelConfig, MonitoringBackendConfig

    class Throttled(Exception):
        status_code = 429

    class Backend:
        def run_query(self, query, timespan=None):
            if "BROKEN" in query:
                raise Exception(f'(BadArgumentError) syntax error in workspace {WS} {{"code": "SYN0002"}}')
            if "SLOW" in query:
                raise Throttled("Too Many Requests")
            return []
    monkeypatch.setattr(detectors, "detector_for", lambda source, **kw: Backend())
    monkeypatch.setattr(config, "load_glorfindel_config", lambda *a, **k: GlorfindelConfig(monitoring_backends=[
        MonitoringBackendConfig(name="law-main", type="azure_monitor", workspace_id=WS)]))
    base = tmp_path / "base.yaml"
    rule = "  - name: {}\n    assets: [auto]\n    query: |\n      {}\n"

    def check(*rules):
        base.write_text("rules:\n" + "".join(rule.format(n, q) for n, q in rules))
        res = CliRunner().invoke(cli, ["rules", "check", "--rules", str(base), "--live", "--json"])
        return agent.read_rules_check(res.exit_code, res.stdout, res.stderr)

    before = check(("good", "Syslog | take 1"), ("bad", "Syslog | take 1"))
    after = check(("good", "Syslog | take 1"), ("bad", "Syslog | where BROKEN("), ("slow", "Syslog // SLOW"))
    proof = agent.verdict(after, before)
    assert "“bad”" in proof["why"] and "SYN0002" in proof["why"] and WS not in json.dumps(proof)
    assert "“slow”" in proof["orange"] and "throttled (429)" in proof["orange"]


def test_the_installation_carries_chat_text():
    """SEC6's escaping goes to H0 with the agent: install.sh refuses an agent without it."""
    assert "chat_text.py" in (ROOT / "infra" / "glorfindel-host" / "cd" / "install.sh").read_text()
    if shutil.which("make") is None:
        pytest.skip("make not installed")
    res = subprocess.run(["make", "-n", "--no-print-directory", "-C", str(ROOT), "imladris-cd-install",
                          "HOST_IP=203.0.113.9"], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0 and "glorfindel/chat_text.py" in res.stdout


# ── CI3 (#267): the image the CI published, proven, pulled by its digest — never built ──────────

def _refusal(h0):
    (alert,) = _alerts(h0)
    return alert["embeds"][0]["title"], _desc(alert)


def _nothing_moved(h0):
    assert h0.running() == {"v0.3.1"} and h0.head() == h0.commits["c1"]
    assert "tag eregion-glorfindel:v0.4.0 eregion-glorfindel" not in h0.calls()
    assert not any(c.startswith(("build", "compose --profile")) for c in h0.calls())


def _sha(h0, over):
    return {k: h0.commits.get(v, v) if k == "sha" else v for k, v in over.items()}


@pytest.mark.parametrize("over, said", [
    ({"sign": False}, "signature missing"),
    ({"workflow": ".github/workflows/images.yml"}, "from a different workflow"),
    ({"ref": "refs/heads/side"}, "from a different workflow"),
    ({"trigger": "workflow_dispatch"}, "from a different workflow"),
    ({"sha": "c1"}, "from a different workflow"),
])
def test_an_image_not_signed_by_the_publishing_workflow_at_its_commit_is_refused(tmp_path, fake, over, said):
    """Unsigned, or signed by another workflow, branch, trigger, or for another commit: refused,
    said with the mention, never built instead."""
    h0 = H0(tmp_path, fake)
    h0.digest = h0.image("c2", "v0.4.0", **_sha(h0, over))
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    title, desc = _refusal(h0)
    assert title.startswith("⛔ v0.4.0 rejected") and said in desc and "does not build images" in desc
    assert h0.outcome("v0.4.0") == "refused"
    assert f"ghcr.io/{GHCR_REPO}@{h0.digest}" not in h0.docker()["images"]


def test_an_image_signed_for_another_repository_is_refused(h0):
    h0.digest = h0.image("c2", "v0.4.0", sign=False)
    h0.sig.publish(f"ghcr.io/{GHCR_REPO}", h0.digest, "x/y", h0.commits["c2"])
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert "from a different workflow, repository" in _refusal(h0)[1]


def test_a_signed_image_without_its_provenance_is_refused(h0):
    from .fake_sigstore import claims
    h0.digest = h0.image("c2", "v0.4.0", sign=False)
    h0.sig.sign(h0.digest, claims("o/r", h0.commits["c2"]))
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert "provenance missing" in _refusal(h0)[1]


@pytest.mark.parametrize("change, said", [
    ({"commit": "c1"}, "provenance from a different commit"),
    ({"name": "ghcr.io/grootcyber/eregion-annatar"}, "does not cover"),
    ({"workflow": ".github/workflows/images.yml"}, "provenance from a different source"),
    ({"runner": "self-hosted"}, "provenance from a different source"),
])
def test_a_provenance_that_says_otherwise_is_refused_though_its_certificate_matches(h0, change, said):
    """What cosign verified is read again: its subject, its workflow, its source commit, its runner."""
    from .fake_sigstore import claims, statement
    c2 = h0.commits["c2"]
    h0.digest = h0.image("c2", "v0.4.0", sign=False)
    h0.sig.sign(h0.digest, claims("o/r", c2))
    st = statement(change.get("name", f"ghcr.io/{GHCR_REPO}"), h0.digest, "o/r",
                   h0.commits.get(change.get("commit"), c2),
                   **{k: v for k, v in change.items() if k in ("workflow", "runner")})
    h0.sig.attest(h0.digest, claims("o/r", c2), st)
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert said in _refusal(h0)[1]


@pytest.mark.parametrize("setup, said", [
    (lambda h0: h0.fake.registry[GHCR_REPO]["tags"].clear(), "no published image"),
    (lambda h0: h0.fake.registry_private.add(GHCR_REPO), "must be public"),
    (lambda h0: h0.fake.registry_lie.update({h0.digest: "sha256:" + "0" * 64}), "for a manifest with digest"),
])
def test_an_image_the_registry_does_not_give_as_published_is_refused(h0, setup, said):
    setup(h0)
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert said in _refusal(h0)[1]


def test_an_image_whose_labels_name_another_commit_is_refused_and_removed(h0):
    h0.digest = h0.image("c2", "v0.4.0", label_revision=h0.commits["c1"])
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert "image reports" in _refusal(h0)[1] and "eregion-glorfindel:v0.4.0" not in h0.docker()["images"]


def test_a_digest_that_moved_since_the_release_was_first_seen_is_refused(h0):
    """The dry run saw v0.4.0's image; then the tag sha-<c2> names another one, even signed: refused."""
    assert h0.run("check").returncode == 0
    first = h0.digest
    h0.digest = h0.image("c2", "v0.4.0")
    assert h0.digest != first
    h0.fake.requests.clear()
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert "changed" in _refusal(h0)[1]
    assert json.loads((h0.cd / "state.json").read_text())["digests"]["v0.4.0"] == first
    h0.run("retry")                                    # retry forgets outcomes, never a digest seen
    assert json.loads((h0.cd / "state.json").read_text())["digests"]["v0.4.0"] == first


def test_a_cosign_that_is_not_the_pinned_one_is_never_run(h0):
    (h0.cd / "cosign").write_text("#!/bin/sh\nexit 0\n")
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert "cosign missing or modified" in _refusal(h0)[1] and h0.sig.calls() == []


@pytest.mark.parametrize("env", [{"EREGION_REGISTRY_API": "http://127.0.0.1:9/registry"}, {"FAKE_PULL_FAIL": "1"},
                                 {"FAKE_COSIGN_NETWORK": "1"}])
def test_a_registry_that_does_not_answer_is_waited_for_said_once_never_a_refusal(h0, env):
    assert h0.run(**env).returncode == 0 and h0.run(**env).returncode == 0
    _nothing_moved(h0)
    assert h0.outcome("v0.4.0") is None and not _alerts(h0)
    assert [t.split(" ")[0] for t in _titles(h0)] == ["⏳"]
    assert h0.run().returncode == 0 and h0.running() == {"v0.4.0"}


def test_a_release_without_the_publishing_job_waits_an_hour_then_is_refused_never_built(h0):
    """A release from before CI3: no “publish (glorfindel)” on its commit."""
    _checks(h0, **{"publish (glorfindel)": None})
    assert h0.run().returncode == 0
    assert _titles(h0) == ["⏳ v0.4.0 is waiting for its published image"]
    state = json.loads((h0.cd / "state.json").read_text())
    assert state["waits"] == {"v0.4.0 publish (glorfindel)": 1}        # its own count, not the CI's
    state["waits"]["v0.4.0 publish (glorfindel)"] = 12
    (h0.cd / "state.json").write_text(json.dumps(state))
    assert h0.run().returncode == 1
    _nothing_moved(h0)
    assert "No published image" in _refusal(h0)[1] and h0.sig.calls() == []


def test_cosign_is_asked_for_every_claim_of_the_publishing_workflow(h0):
    """Each certificate flag cosign checks — one left out lets an image of that kind through."""
    assert h0.run().returncode == 0
    c2 = h0.commits["c2"]
    want = {"--certificate-identity": "https://github.com/o/r/.github/workflows/publish.yml@refs/heads/main",
            "--certificate-oidc-issuer": "https://token.actions.githubusercontent.com",
            "--certificate-github-workflow-repository": "o/r", "--certificate-github-workflow-ref": "refs/heads/main",
            "--certificate-github-workflow-trigger": "push", "--certificate-github-workflow-sha": c2}
    sig, att = h0.sig.calls()
    for call in (sig, att):
        assert {k: call[call.index(k) + 1] for k in want} == want
        assert call[-1] == f"ghcr.io/{GHCR_REPO}@{h0.digest}"
    assert att[:3] == ["verify-attestation", "--type", "https://slsa.dev/provenance/v1"]


def test_a_registry_or_sigstore_out_of_reach_an_hour_long_is_refused_and_said(h0):
    """Review of CI3: a wait is bounded — 12 passes, then a refusal with the mention."""
    assert h0.run(FAKE_COSIGN_NETWORK="1").returncode == 0 and h0.outcome("v0.4.0") is None
    state = json.loads((h0.cd / "state.json").read_text())
    assert state["unavailable"] == {"v0.4.0": 1}
    state["unavailable"]["v0.4.0"] = 12
    (h0.cd / "state.json").write_text(json.dumps(state))
    res = h0.run(FAKE_COSIGN_NETWORK="1")
    assert res.returncode == 1 and h0.outcome("v0.4.0") == "refused"
    _nothing_moved(h0)
    _, desc = _refusal(h0)
    assert "for one hour" in desc and "TUF" not in desc and "TUF" in res.stdout   # cosign's words: the journal


def test_a_private_package_is_refused_at_once_never_waited_for(h0):
    """GHCR's 403 at the anonymous token (measured): refused on the first pass, with the mention."""
    h0.fake.registry_private.add(GHCR_REPO)
    assert h0.run().returncode == 1 and h0.outcome("v0.4.0") == "refused"
    assert "must be public" in _refusal(h0)[1]


def test_the_installation_carries_the_verifier():
    """published_image.py and cosign go to H0 with the agent: install.sh refuses an agent without them."""
    install = (ROOT / "infra" / "glorfindel-host" / "cd" / "install.sh").read_text()
    assert "published_image.py cosign" in install and "install-cosign" in install
    if shutil.which("make") is None:
        pytest.skip("make not installed")
    res = subprocess.run(["make", "-n", "--no-print-directory", "-C", str(ROOT), "imladris-cd-install",
                          "HOST_IP=203.0.113.9"], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0 and "scripts/published_image.py" in res.stdout
    # CDI1 (#918): the gestures live in the owned script, that the target calls.
    script = (ROOT / "infra" / "glorfindel-host" / "cd" / "install_from_workstation.sh").read_text()
    assert "published_image.py install-cosign .eregion-cd/cosign" in script


# --- CDJ1 (#783): make imladris-cd-status shows the last lines of the day's journal ---------------

# A fake journalctl, faithful to both behaviours measured on 13/11: systemd 249 (Imladris, Ubuntu
# 22.04) reads forward from --since and stops at -n lines, the oldest of the window; systemd 255 (a
# recent workstation) gives the last -n lines of the window. Its arguments are recorded. Strict: an
# option it does not emulate (`--lines=`, `-n15`, `-r`…) fails, never read as nothing.
_FAKE_JOURNALCTL = r"""#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_JOURNAL_ARGS"
since=; n=
while [ $# -gt 0 ]; do
  case "$1" in
    -u|-o) shift ;;
    --since) since=1; shift ;;
    -n) shift; n=$1 ;;
    --no-pager) ;;
    *) echo "fake journalctl: $1 not emulated" >&2; exit 2 ;;
  esac
  shift
done
if [ -z "$n" ]; then cat "$FAKE_JOURNAL"
elif [ -n "$since" ] && [ "$FAKE_SYSTEMD" = 249 ]; then head -n "$n" "$FAKE_JOURNAL"
else tail -n "$n" "$FAKE_JOURNAL"
fi
"""


def _cd_status_lines(tmp_path, systemd):
    """Run `make imladris-cd-status` for real, its ssh faked: the command it sends Imladris is then
    run here, against a fake journalctl (40 passes of the day, the newest last), systemctl and
    python3. Returns (the journal lines it shows, the arguments journalctl got)."""
    if not shutil.which("make"):
        pytest.skip("make not installed")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    remote, args = tmp_path / "remote.sh", tmp_path / "journal.args"
    fakes = {
        "ssh": '#!/bin/sh\nfor a; do last=$a; done\nprintf "%s" "$last" > "$FAKE_REMOTE"\n',
        "ssh-keyscan": "#!/bin/sh\nexit 0\n",
        "journalctl": _FAKE_JOURNALCTL,
        "systemctl": "#!/bin/sh\necho enabled\n",
        "python3": "#!/bin/sh\necho '  tourne : v0.0.0'\n",
    }
    for name, text in fakes.items():
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    journal = tmp_path / "journal"
    journal.write_text("".join(f"passage {i:02d}\n" for i in range(1, 41)))
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path),
           "FAKE_REMOTE": str(remote), "FAKE_JOURNAL": str(journal), "FAKE_JOURNAL_ARGS": str(args),
           "FAKE_SYSTEMD": str(systemd)}
    for k in ("HOST_SSH_FINGERPRINT", "HOST_KNOWN_HOSTS", "HOST_IP", "HOST_SSH_KEY"):
        env.pop(k, None)
    # The host key aside (tests/unit/test_host_ssh.py: SEC-C, required): the journal is what is read here.
    res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), "-o", "imladris-known",
                          "imladris-cd-status", "HOST_IP=192.0.2.10", f"HOST_KNOWN_HOSTS={tmp_path / 'kh'}"],
                         env=env, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    out = subprocess.run(["sh", "-c", remote.read_text()], env=env, capture_output=True, text=True,
                         timeout=60, cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    shown = [line[len("  | "):] for line in out.stdout.splitlines() if line.startswith("  | ")]
    return shown, args.read_text().split()


@pytest.mark.parametrize("systemd", [249, 255])
def test_cd_status_shows_the_last_fifteen_lines_of_the_day_on_imladris_systemd_too(tmp_path, systemd):
    """On 13/11, right after 0.5.12 was deployed and the agent reinstalled, the status showed 15
    passes of the day before (“v0.5.10 tourne déjà”): `--since -1d -n 15` on Imladris's systemd 249
    gives the window's first lines. Whatever the version, the newest are shown, in their order."""
    shown, _ = _cd_status_lines(tmp_path, systemd)
    assert shown == [f"passage {i:02d}" for i in range(26, 41)]


def test_cd_status_reads_its_own_unit_over_the_last_day(tmp_path):
    """The window stays the last day, and the journal the CD's unit alone. Nothing bounds or turns the
    read: on systemd 249, any `-n` beside `--since` (even a larger one, then `tail`) reads from the
    window's start again, and `-r` gives the oldest lines first."""
    _, args = _cd_status_lines(tmp_path, 249)
    assert args[args.index("--since") + 1] == "-1d"
    assert args[args.index("-u") + 1] == "eregion-cd"
    assert not [a for a in args if a.startswith(("-n", "--lines", "-r", "--reverse"))], args


@pytest.fixture
def discord_fallback(monkeypatch):
    monkeypatch.setitem(sys.modules, "chat_text", None)
    return _load_agent(monkeypatch).discord_text


def test_discord_fallback_keeps_typographic_quotes(discord_fallback):
    assert discord_fallback("“Release” «Release»") == "“Release” «Release»"


def test_discord_fallback_still_replaces_disallowed_characters(discord_fallback):
    assert discord_fallback("“@release*”") == "“·release·”"
