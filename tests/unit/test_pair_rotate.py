"""ROT1 (#737): a pair's secret turned in one command, `make pair-rotate PAIR=…`, and its end noted
on Imladris, `make pair-expiry-note PAIR=…`, whose CD reminds in #deploy at J-14, J-7, J-1 and on
the day.

On fakes only, in tmp_path — no Azure, no Graph, no Imladris, no Discord:
  - a fake `az` first on PATH: each pair's two objects (`app`, `sp`), their secrets (key id, end,
    value), answering PAIR1's dates query, the key ids, `credential reset --append` (a new value
    drawn) and `credential delete`; every call logged, in one journal with the others;
  - a fake `docker`: the compose services that run, `up --force-recreate` recording which secret
    each pair's variable carried in its environment (never its argv);
  - a fake `ssh` that runs the remote command in a fake home of Imladris, where the real CD agent
    (infra/glorfindel-host/cd/eregion_cd.py) is installed, as `make imladris-cd-install`
    puts it;
  - the token endpoint and Azure Resource Manager answered in-process: a token only for a secret
    the fake az holds;
  - a fake .envrc in tmp_path; the fake Discord (tests/unit/fake_discord.py) for #deploy.
Held here: the secret never on the screen, in a log, in an argv; the old one removed only after the
new one is verified; a failure leaves all in place; refused in a code session and without a
terminal; the reminders at J-14, J-7, J-1 and on the day, once per tier, even after a restart.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from .fake_discord import FakeDiscord

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import pair_rotate as pr  # noqa: E402

AGENT = ROOT / "infra" / "glorfindel-host" / "cd" / "eregion_cd.py"
TENANT = "dddddddd-4444-4444-8444-00000000000d"
IDS = {"watch": "aaaaaaaa-1111-4111-8111-000000000001", "console": "aaaaaaaa-1111-4111-8111-000000000002",
       "bot": "aaaaaaaa-1111-4111-8111-000000000003"}
OLD = "old~SECRET.value-never-shown_1"
NOW = datetime(2026, 11, 12, 9, 0, tzinfo=timezone.utc)
HOOK = "HOOK-TOKEN-never-shown"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash needed")

_FAKE_AZ = r'''#!PYTHON
"""A fake az: the pairs' objects in az.json, every call in events.jsonl, beside its bin/."""
import json, os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent     # its state beside it: whatever environment az is given
args = sys.argv[1:]
with open(HERE / "events.jsonl", "a") as f:
    f.write(json.dumps({"who": "az", "argv": args}) + "\n")
p = HERE / "az.json"
st = json.load(open(p))
def save():
    json.dump(st, open(p, "w"))
def arg(name):
    return args[args.index(name) + 1] if name in args else ""
if args[:1] != ["ad"] or len(args) < 3 or args[1] not in ("app", "sp"):
    sys.stderr.write("fake az: unknown command\n"); sys.exit(99)
obj, app = args[1], arg("--id")
held = st["apps"].get(app, {}).get(obj)
if held is None or obj in st.get("unreadable", []):
    sys.stderr.write("ERROR: Resource '%s' does not exist or one of its queried reference-property objects are not present.\n" % app)
    sys.exit(1)
if args[2] == "show":
    q = arg("--query")
    if q == "{secrets: passwordCredentials[].endDateTime, certificates: keyCredentials[].endDateTime}":
        print(json.dumps({"secrets": [s["end"] for s in held["secrets"]], "certificates": held.get("certificates", [])}))
    elif q == "passwordCredentials[].keyId":
        print(json.dumps([s["keyId"] for s in held["secrets"]]))
    else:
        sys.stderr.write("fake az: unknown query\n"); sys.exit(99)
    sys.exit(0)
if args[2:4] == ["credential", "reset"]:
    if "--append" not in args or st.get("fail_reset"):
        sys.stderr.write("ERROR: refused by the fake\n"); sys.exit(1)
    st["drawn"] = st.get("drawn", 0) + 1
    value = "NEW~secret.%d-never-shown" % st["drawn"]
    held["secrets"].append({"keyId": "eeeeeeee-5555-4555-8555-%012d" % st["drawn"], "end": arg("--end-date"),
                            "value": value, "name": arg("--display-name")})
    save()
    if st.get("fail_after_add"):     # added, then a failure: its answer on stdout, nothing on stderr
        print(json.dumps({"appId": app, "password": value, "tenant": st["tenant"]}))
        sys.exit(1)
    sys.stderr.write("WARNING: The output includes credentials that you must protect.\n")
    print(json.dumps({"appId": app, "password": value, "tenant": st["tenant"]}))
    sys.exit(0)
if args[2:4] == ["credential", "delete"]:
    key = arg("--key-id")
    if key in st.get("fail_delete", []):
        sys.stderr.write("ERROR: refused by the fake\n"); sys.exit(1)
    held["secrets"] = [s for s in held["secrets"] if s["keyId"] != key]
    save()
    sys.exit(0)
sys.stderr.write("fake az: unknown command\n"); sys.exit(99)
'''

_FAKE_DOCKER = r'''#!PYTHON
"""A fake docker compose: the running services in $FAKE_DOCKER_STATE; every call in $FAKE_EVENTS,
with the secret each pair's variable carries in its environment."""
import json, os, sys
args = sys.argv[1:]
p = os.environ["FAKE_DOCKER_STATE"]
st = json.load(open(p))
names = ("GLORFINDEL_AZURE_CLIENT_SECRET", "EREGION_CONSOLE_AZURE_CLIENT_SECRET", "GLORFINDEL_BOT_AZURE_CLIENT_SECRET",
         "AZURE_CLIENT_SECRET")
with open(os.environ["FAKE_EVENTS"], "a") as f:
    f.write(json.dumps({"who": "docker", "argv": args, "env": {n: os.environ.get(n, "") for n in names}}) + "\n")
if st.get("down"):
    sys.exit(1)
if "ps" in args:
    print("\n".join(st["running"]))
    sys.exit(0)
if "up" in args:
    svc = args[-1]
    var = {"watch": "GLORFINDEL_AZURE_CLIENT_SECRET", "war-room": "EREGION_CONSOLE_AZURE_CLIENT_SECRET",
           "bot": "GLORFINDEL_BOT_AZURE_CLIENT_SECRET"}[svc]
    if os.environ.get(var, "") in st.get("refuse", []):
        st["running"] = [s for s in st["running"] if s != svc]
        json.dump(st, open(p, "w"))
        sys.exit(1)
    if svc not in st["running"]:
        st["running"].append(svc)
        json.dump(st, open(p, "w"))
    sys.exit(0)
sys.exit(99)
'''

_FAKE_SSH = r'''#!PYTHON
"""A fake ssh to Imladris: the remote command run by bash in $FAKE_IMLADRIS, its stdin given."""
import json, os, subprocess, sys
args = sys.argv[1:]
data = sys.stdin.read()
with open(os.environ["FAKE_EVENTS"], "a") as f:
    f.write(json.dumps({"who": "ssh", "argv": args, "stdin": data}) + "\n")
home = os.environ["FAKE_IMLADRIS"]
env = {"PATH": os.environ["PATH"], "HOME": home}
res = subprocess.run(["bash", "-c", args[-1]], cwd=home, input=data, text=True, env=env, capture_output=True)
sys.stdout.write(res.stdout); sys.stderr.write(res.stderr)
sys.exit(res.returncode)
'''


@pytest.fixture(autouse=True)
def only_fakes_on_the_path(tmp_path, monkeypatch):
    """Whatever runs a tool by its name finds the fake first — never a real az, docker or ssh."""
    (tmp_path / "bin").mkdir()
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}")


class World:
    """The fakes of one test: the pairs on Azure, the workstation's .envrc, docker, Imladris."""

    def __init__(self, tmp_path: Path, held: dict | None = None, running=("watch", "war-room"),
                 envrc: str | None = None, cd: bool = True, mode: int = 0o600):
        self.tmp = tmp_path
        self.bin = tmp_path / "bin"
        self.bin.mkdir(exist_ok=True)
        self.events = tmp_path / "events.jsonl"
        self.events.write_text("")
        self.az_state = tmp_path / "az.json"
        apps = {app: {"app": {"secrets": [], "certificates": []}, "sp": {"secrets": [], "certificates": []}}
                for app in IDS.values()}
        apps[IDS["console"]]["sp"]["secrets"].append(
            {"keyId": "cccccccc-3333-4333-8333-000000000001", "end": "2026-12-08T10:00:00Z", "value": OLD})
        apps[IDS["watch"]]["app"]["secrets"].append(
            {"keyId": "cccccccc-3333-4333-8333-000000000002", "end": "2027-10-01T10:00:00Z", "value": "watch-OLD-never"})
        for app, objs in (held or {}).items():
            apps[app] = objs
        self.az_state.write_text(json.dumps({"apps": apps, "tenant": TENANT}))
        self.docker_state = tmp_path / "docker.json"
        self.docker_state.write_text(json.dumps({"running": list(running)}))
        self.imladris = tmp_path / "imladris"
        self.imladris.mkdir()
        if cd:
            cd_home = self.imladris / ".eregion-cd"
            cd_home.mkdir(mode=0o700)
            for src in (AGENT, ROOT / "scripts" / "notify_discord.py", ROOT / "glorfindel" / "chat_text.py",
                        ROOT / "scripts" / "published_image.py"):
                shutil.copy(src, cd_home / src.name)
        for name, body in (("az", _FAKE_AZ), ("docker", _FAKE_DOCKER), ("ssh", _FAKE_SSH)):
            f = self.bin / name
            f.write_text(body.replace("PYTHON", sys.executable))
            f.chmod(0o755)
        self.repo = tmp_path / "repo"
        (self.repo / "infra" / "glorfindel-host").mkdir(parents=True)
        self.envrc = self.repo / ".envrc"
        self.envrc.write_text(envrc if envrc is not None else (
            "# the workstation's pairs\n"
            f"export GLORFINDEL_AZURE_CLIENT_ID={IDS['watch']}\n"
            "export GLORFINDEL_AZURE_CLIENT_SECRET='watch-OLD-never'\n"
            f"export EREGION_CONSOLE_AZURE_CLIENT_ID={IDS['console']}\n"
            f"export EREGION_CONSOLE_AZURE_CLIENT_SECRET='{OLD}'   # posé le 09/11\n"
            f"export AZURE_TENANT_ID={TENANT}\n"
            "export AZURE_CLIENT_ID=$GLORFINDEL_AZURE_CLIENT_ID\n"
            "export AZURE_CLIENT_SECRET=$GLORFINDEL_AZURE_CLIENT_SECRET\n"))
        self.envrc.chmod(mode)
        self.said: list[str] = []
        self.tokens: dict[str, str] = {}
        self.unusable: set[str] = set()      # values the token endpoint refuses (a secret that never connects)

    # the token endpoint and ARM, in-process: a token only for a secret the fake az holds
    def http(self, method, url, data=None, headers=None, timeout=30):
        with open(self.events, "a") as f:
            f.write(json.dumps({"who": "http", "method": method, "url": url,
                                "client_id": (data or {}).get("client_id")}) + "\n")
        st = json.loads(self.az_state.read_text())
        if method == "POST":
            held = st["apps"].get(data["client_id"], {})
            values = {s["value"] for o in held.values() for s in o["secrets"]}
            if data["client_secret"] in values and data["client_secret"] not in self.unusable \
                    and f"/{st['tenant']}/" in url:
                token = f"tok-{len(self.tokens)}"
                self.tokens[token] = data["client_id"]
                return 200, {"access_token": token}
            return 401, {"error": "invalid_client", "error_description": "AADSTS7000215 " + data["client_secret"]}
        token = (headers or {}).get("Authorization", "").removeprefix("Bearer ")
        return (200, {"value": []}) if token in self.tokens else (401, {})

    def env(self, **extra) -> dict:
        base = {k: v for k, v in os.environ.items()
                if "AZURE" not in k and k not in ("EREGION_AGENT_SESSION", "EREGION_HOST_SSH")}
        loaded = {"GLORFINDEL_AZURE_CLIENT_ID": IDS["watch"], "GLORFINDEL_AZURE_CLIENT_SECRET": "watch-OLD-never",
                  "EREGION_CONSOLE_AZURE_CLIENT_ID": IDS["console"], "EREGION_CONSOLE_AZURE_CLIENT_SECRET": OLD,
                  "AZURE_TENANT_ID": TENANT, "AZURE_CLIENT_ID": IDS["watch"], "AZURE_CLIENT_SECRET": "watch-OLD-never"}
        return {**base, **loaded, "PATH": f"{self.bin}{os.pathsep}{base.get('PATH', '')}",
                "FAKE_EVENTS": str(self.events), "FAKE_AZ_STATE": str(self.az_state),
                "FAKE_DOCKER_STATE": str(self.docker_state), "FAKE_IMLADRIS": str(self.imladris), **extra}

    def ctx(self, answer="o", tty=True, ssh="ssh -o StrictHostKeyChecking=yes glorfindel@192.0.2.10", **kw):
        return pr.Ctx(env=kw.pop("env", None) or self.env(), root=self.repo, az=str(self.bin / "az"), ssh=ssh, http=self.http,
                      ask=lambda _prompt: answer, say=self.said.append, now=NOW, sleep=lambda _s: None,
                      verify_s=20, step_s=10, tty=tty, cwd=self.tmp, here=self.tmp, **kw)

    def rotate(self, pair="console", days=90, **kw) -> int:
        return pr.rotate(pair, days, self.ctx(**kw))

    def calls(self, who=None) -> list[dict]:
        out = [json.loads(line) for line in self.events.read_text().splitlines() if line]
        return [c for c in out if who is None or c["who"] == who]

    def secrets(self, pair="console", obj="sp") -> list[dict]:
        return json.loads(self.az_state.read_text())["apps"][IDS[pair]][obj]["secrets"]

    def new_values(self) -> list[str]:
        st = json.loads(self.az_state.read_text())
        return [f"NEW~secret.{n}-never-shown" for n in range(1, st.get("drawn", 0) + 1)]

    def noted(self, pair="console") -> dict | None:
        p = self.imladris / ".eregion-cd" / "expiry" / f"{pair}.json"
        return json.loads(p.read_text()) if p.exists() else None


def _never_shown(w: World, *values: str) -> None:
    """Not on the screen, in no argv (az, docker, ssh), in nothing sent to Imladris, in no file
    of Imladris, in no URL."""
    said = "\n".join(w.said)
    for value in values:
        assert value not in said
        for c in w.calls():
            assert value not in json.dumps(c.get("argv", [])) and value not in c.get("stdin", "")
            assert value not in c.get("url", "")
        for f in w.imladris.rglob("*"):
            if f.is_file() and f.suffix in (".json", ".tmp", ""):
                assert value not in f.read_text(errors="replace")


# ── the rotation ─────────────────────────────────────────────────────────────────────

def test_a_rotation_adds_verifies_writes_restarts_removes_the_old_one_and_notes_the_end(tmp_path):
    w = World(tmp_path)
    before = w.envrc.read_text()
    assert w.rotate() == 0, w.said
    (new,) = w.new_values()
    # On Azure: the old one gone, the new one alone, on the object that held it (the console's SP).
    assert [s["value"] for s in w.secrets()] == [new]
    assert w.secrets("console", "app") == []
    assert w.secrets()[0]["end"] == "2027-02-10T09:00:00Z"            # 90 days, said explicitly
    # .envrc: the line rewritten, its comment kept, nothing else changed; its mode kept; no copy left.
    after = w.envrc.read_text()
    assert f"export EREGION_CONSOLE_AZURE_CLIENT_SECRET={pr.shlex.quote(new)}   # posé le 09/11\n" in after
    assert [ln for ln in after.splitlines() if "CONSOLE_AZURE_CLIENT_SECRET" not in ln] == \
        [ln for ln in before.splitlines() if "CONSOLE_AZURE_CLIENT_SECRET" not in ln]
    assert stat.S_IMODE(w.envrc.stat().st_mode) == 0o600
    assert not (w.repo / pr.BACKUP).exists() and not (w.repo / pr.TMP).exists()
    # The console recreated on the new value, by its environment; the watch untouched.
    ups = [c for c in w.calls("docker") if "up" in c["argv"]]
    assert [c["argv"][-1] for c in ups] == ["war-room"]
    assert ups[0]["env"]["EREGION_CONSOLE_AZURE_CLIENT_SECRET"] == new
    # Imladris: a date and the pair's name, 0600, and what its CD says of the reminders.
    assert w.noted() == {"pair": "console", "end": "2027-02-10T09:00:00Z", "noted_at": "2026-11-12T09:00:00Z",
                         "by": "pair-rotate"}
    assert stat.S_IMODE((w.imladris / ".eregion-cd" / "expiry" / "console.json").stat().st_mode) == 0o600
    assert any("reminders · console: ends on 2027-02-10" in s for s in w.said)
    _never_shown(w, OLD, new)


def test_the_old_secret_is_removed_only_after_the_new_one_is_verified_and_the_service_restarted(tmp_path):
    w = World(tmp_path)
    assert w.rotate() == 0, w.said
    calls = w.calls()
    at = {k: next(i for i, c in enumerate(calls) if f(c)) for k, f in {
        "reset": lambda c: c["who"] == "az" and c["argv"][2:4] == ["credential", "reset"],
        "token": lambda c: c["who"] == "http" and c["method"] == "POST",
        "arm": lambda c: c["who"] == "http" and c["method"] == "GET",
        "up": lambda c: c["who"] == "docker" and "up" in c["argv"],
        "delete": lambda c: c["who"] == "az" and c["argv"][2:4] == ["credential", "delete"],
        "note": lambda c: c["who"] == "ssh"}.items()}
    assert at["reset"] < at["token"] < at["arm"] < at["up"] < at["delete"] < at["note"]
    reset = next(c["argv"] for c in calls if c["who"] == "az" and "reset" in c["argv"])
    assert "--append" in reset and "--end-date" in reset                # never a reset that cuts at once
    deleted = [c["argv"][c["argv"].index("--key-id") + 1] for c in calls if "delete" in c.get("argv", [])]
    assert deleted == ["cccccccc-3333-4333-8333-000000000001"]           # the old one, by its key id, only it


def test_a_new_secret_that_does_not_connect_is_removed_and_nothing_else_moves(tmp_path):
    w = World(tmp_path)
    w.unusable.add("NEW~secret.1-never-shown")
    before = w.envrc.read_bytes()
    assert w.rotate() == 1
    assert [s["value"] for s in w.secrets()] == [OLD]                    # the old one stays, the new one gone
    assert w.envrc.read_bytes() == before
    assert not [c for c in w.calls("docker") if "up" in c["argv"]]
    assert not [c for c in w.calls("az") if "delete" in c["argv"] and "cccccccc-3333-4333-8333-000000000001" in c["argv"]]
    assert w.noted() is None
    assert "does not connect" in w.said[-1] and "the old one stays" in w.said[-1]
    tries = [c for c in w.calls("http") if c["method"] == "POST"]
    assert len(tries) == 3                                               # tried again while Entra propagates
    _never_shown(w, OLD, "NEW~secret.1-never-shown")


def test_a_service_that_does_not_restart_on_the_new_secret_puts_everything_back(tmp_path):
    w = World(tmp_path)
    st = json.loads(w.docker_state.read_text())
    st["refuse"] = ["NEW~secret.1-never-shown"]
    w.docker_state.write_text(json.dumps(st))
    before = w.envrc.read_bytes()
    assert w.rotate() == 1
    assert w.envrc.read_bytes() == before
    assert stat.S_IMODE(w.envrc.stat().st_mode) == 0o600
    assert [s["value"] for s in w.secrets()] == [OLD]
    ups = [c for c in w.calls("docker") if "up" in c["argv"]]
    assert [c["env"]["EREGION_CONSOLE_AZURE_CLIENT_SECRET"] for c in ups] == ["NEW~secret.1-never-shown", OLD]
    assert "war-room" in json.loads(w.docker_state.read_text())["running"]
    assert not (w.repo / pr.BACKUP).exists()
    assert w.noted() is None
    assert ".envrc put back as it was" in w.said[-1] and "restarted on the old secret" in w.said[-1]
    _never_shown(w, OLD, "NEW~secret.1-never-shown")


def test_a_failed_reset_changes_nothing(tmp_path):
    w = World(tmp_path)
    st = json.loads(w.az_state.read_text())
    st["fail_reset"] = True
    w.az_state.write_text(json.dumps(st))
    before = w.envrc.read_bytes()
    assert w.rotate() == 1
    assert w.envrc.read_bytes() == before and [s["value"] for s in w.secrets()] == [OLD]
    assert "az gave back no new secret" in w.said[-1]


@pytest.mark.parametrize("how", ["variable", "worktree"])
def test_refused_in_a_code_session_before_anything(tmp_path, how):
    w = World(tmp_path)
    ctx = w.ctx(env=w.env(EREGION_AGENT_SESSION="1")) if how == "variable" else w.ctx()
    if how == "worktree":
        ctx.cwd = tmp_path / ".claude" / "worktrees" / "lot"
        ctx.cwd.mkdir(parents=True)
    assert pr.rotate("console", 90, ctx) == 1
    assert pr.note("console", ctx) == 1
    assert w.calls() == []                                    # nothing read, nothing written
    assert len(w.said) == 2 and all("refused" in s and "Nothing is read" in s for s in w.said)
    # make runs the guard alone first, on both targets
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("pair-rotate", "pair-expiry-note"):
        recipe = makefile.split(f"\n{target}:\n", 1)[1].split("\n\n", 1)[0].splitlines()
        assert recipe[0].strip() == "@$(PAIR_GUARD) $@"
        go = makefile.split(f"\n{target}-go:\n", 1)[1].split("\n\n", 1)[0].splitlines()
        assert go[0].strip() == f"@$(PAIR_GUARD) {target}"


def test_the_guard_alone_refuses_a_code_session(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EREGION_AGENT_SESSION", "1")
    assert pr.main(["guard", "pair-rotate"]) == 1
    assert "refused" in capsys.readouterr().err


def test_refused_without_a_terminal(tmp_path):
    w = World(tmp_path)
    assert w.rotate(tty=False) == 1
    assert w.calls() == [] and "no terminal" in w.said[0]


def test_a_no_does_nothing(tmp_path):
    w = World(tmp_path)
    before = w.envrc.read_bytes()
    assert w.rotate(answer="") == 1
    assert w.envrc.read_bytes() == before
    assert not [c for c in w.calls("az") if "reset" in c["argv"]]
    plan = "\n".join(w.said)
    assert "on its service principal" in plan and "…0002 (masked)" in plan and IDS["console"] not in plan
    assert "ends on 2027-02-10" in plan and "war-room" in plan and "restore started from the workstation" in plan
    _never_shown(w, OLD)


@pytest.mark.parametrize("days, said", [("", "for 90 days: ends on 2027-02-10"), ("30", "for 30 days: ends on 2026-12-12"),
                                        ("400", "DAYS=400: from 1 to 365"), ("x", "DAYS=x")])
def test_the_duration_is_explicit_90_days_unless_days_says_otherwise(tmp_path, days, said):
    w = World(tmp_path)
    assert pr.main(["rotate", "console", "--days", days], ctx=w.ctx(answer="")) == 1   # « N »: nothing done
    assert any(said in s for s in w.said), w.said
    assert not [c for c in w.calls("az") if "reset" in c["argv"]]


@pytest.mark.parametrize("mode", [0o600, 0o640])
def test_the_rewritten_envrc_keeps_its_mode(tmp_path, mode):
    w = World(tmp_path, mode=mode)
    assert w.rotate() == 0, w.said
    assert stat.S_IMODE(w.envrc.stat().st_mode) == mode


def test_the_watch_s_copies_take_the_new_value_a_reference_is_left_as_it_is(tmp_path):
    envrc = (f"export GLORFINDEL_AZURE_CLIENT_ID={IDS['watch']}\n"
             "export GLORFINDEL_AZURE_CLIENT_SECRET=\"watch-OLD-never\"\n"
             f"export AZURE_TENANT_ID={TENANT}\n"
             f"export AZURE_CLIENT_ID={IDS['watch']}\n"
             "export AZURE_CLIENT_SECRET=watch-OLD-never\n"
             "export ANNATAR_AZURE_CLIENT_SECRET=$GLORFINDEL_AZURE_CLIENT_SECRET\n")
    w = World(tmp_path, envrc=envrc)
    assert w.rotate("watch") == 0, w.said
    (new,) = w.new_values()
    lines = w.envrc.read_text().splitlines()
    assert lines[1] == f"export GLORFINDEL_AZURE_CLIENT_SECRET={pr.shlex.quote(new)}"
    assert lines[4] == f"export AZURE_CLIENT_SECRET={pr.shlex.quote(new)}"
    assert lines[5] == "export ANNATAR_AZURE_CLIENT_SECRET=$GLORFINDEL_AZURE_CLIENT_SECRET"
    (up,) = [c for c in w.calls("docker") if "up" in c["argv"]]
    assert up["argv"][-1] == "watch"
    assert up["env"]["GLORFINDEL_AZURE_CLIENT_SECRET"] == new and up["env"]["AZURE_CLIENT_SECRET"] == new
    assert [s["value"] for s in w.secrets("watch", "app")] == [new]
    assert any("a watch started from the venv" in s for s in w.said)
    _never_shown(w, "watch-OLD-never", new)


def test_a_service_that_does_not_run_is_not_started(tmp_path):
    w = World(tmp_path, running=("watch",))
    assert w.rotate() == 0, w.said
    assert not [c for c in w.calls("docker") if "up" in c["argv"]]
    assert [s["value"] for s in w.secrets()] == w.new_values()


@pytest.mark.parametrize("case, said", [
    ("both", "on its application and on its service principal"),
    ("none", "no secret"),
    ("unreadable", "is not read"),
])
def test_what_cannot_be_turned_safely_is_refused_before_anything(tmp_path, case, said):
    held = None
    if case == "both":
        held = {IDS["console"]: {
            "app": {"secrets": [{"keyId": "k-app", "end": "2027-01-01T00:00:00Z", "value": "other-never"}],
                    "certificates": []},
            "sp": {"secrets": [{"keyId": "k-sp", "end": "2026-12-08T10:00:00Z", "value": OLD}], "certificates": []}}}
    elif case == "none":
        held = {IDS["console"]: {"app": {"secrets": [], "certificates": []}, "sp": {"secrets": [], "certificates": []}}}
    w = World(tmp_path, held=held)
    if case == "unreadable":
        st = json.loads(w.az_state.read_text())
        st["unreadable"] = ["app"]
        w.az_state.write_text(json.dumps(st))
    before = w.envrc.read_bytes()
    assert w.rotate() == 1
    assert said in w.said[-1]
    assert not [c for c in w.calls("az") if "reset" in c["argv"] or "delete" in c["argv"]]
    assert w.envrc.read_bytes() == before


@pytest.mark.parametrize("envrc, said", [
    (f"export EREGION_CONSOLE_AZURE_CLIENT_ID={IDS['console']}\n# export EREGION_CONSOLE_AZURE_CLIENT_SECRET=x\n",
     "no line"),
    (f"export EREGION_CONSOLE_AZURE_CLIENT_ID={IDS['console']}\nexport EREGION_CONSOLE_AZURE_CLIENT_SECRET=$(pass x)\n",
     "no value written"),
    (f"export EREGION_CONSOLE_AZURE_CLIENT_ID={IDS['console']}\nEREGION_CONSOLE_AZURE_CLIENT_SECRET=a\n"
     "EREGION_CONSOLE_AZURE_CLIENT_SECRET=b\n", "2 lines"),
])
def test_an_envrc_it_cannot_write_safely_is_refused(tmp_path, envrc, said):
    w = World(tmp_path, envrc=envrc)
    assert w.rotate() == 1
    assert said in w.said[-1]
    assert not [c for c in w.calls("az") if "reset" in c["argv"]]


def test_a_copy_left_by_an_interrupted_rotation_refuses(tmp_path):
    w = World(tmp_path)
    (w.repo / pr.BACKUP).write_text("x")
    assert w.rotate() == 1
    assert "interrupted" in w.said[-1] and w.calls() == []


def test_host_env_holding_the_secret_refuses(tmp_path):
    w = World(tmp_path)
    (w.repo / "infra" / "glorfindel-host" / "host.env").write_text(f"SOMETHING={OLD}\n")
    assert w.rotate() == 1
    assert "host.env" in w.said[-1]
    _never_shown(w, OLD)


def test_an_old_secret_that_will_not_go_is_said_and_the_end_still_noted(tmp_path):
    w = World(tmp_path)
    st = json.loads(w.az_state.read_text())
    st["fail_delete"] = ["cccccccc-3333-4333-8333-000000000001"]
    w.az_state.write_text(json.dumps(st))
    assert w.rotate() == 1
    assert any("not removed" in s for s in w.said)
    assert w.noted()["end"] == "2026-12-08T10:00:00Z"                    # the nearest still decides (PAIR1)


def test_imladris_out_of_reach_the_rotation_holds_and_says_what_to_type(tmp_path):
    w = World(tmp_path)
    assert w.rotate(ssh="") == 1
    assert [s["value"] for s in w.secrets()] == w.new_values()
    assert any("make pair-expiry-note PAIR=console" in s for s in w.said)


@pytest.mark.parametrize("missing", ["EREGION_CONSOLE_AZURE_CLIENT_ID", "EREGION_CONSOLE_AZURE_CLIENT_SECRET",
                                     "both"])
def test_an_environment_that_is_not_the_envrc_refuses_before_anything(tmp_path, missing):
    """Without `source .envrc`, compose would recreate the console without its id, then the old secret
    would go (review 1 of ROT1, measured: rc 0, the console without AZURE_CLIENT_ID)."""
    w = World(tmp_path)
    env = w.env()
    for name in (("EREGION_CONSOLE_AZURE_CLIENT_ID", "EREGION_CONSOLE_AZURE_CLIENT_SECRET") if missing == "both"
                 else (missing,)):
        env.pop(name)
    before = w.envrc.read_bytes()
    assert pr.rotate("console", 90, w.ctx(env=env)) == 1
    assert "source .envrc, then run again" in w.said[-1]
    assert w.calls() == [] and w.envrc.read_bytes() == before


def test_a_secret_loaded_that_is_not_the_one_of_envrc_refuses(tmp_path):
    w = World(tmp_path)
    assert pr.rotate("console", 90, w.ctx(env=w.env(EREGION_CONSOLE_AZURE_CLIENT_SECRET="another"))) == 1
    assert "source .envrc" in w.said[-1] and w.calls() == []


def test_envrc_that_does_not_write_removes_the_new_secret_and_says_nothing_moved(tmp_path, monkeypatch):
    w = World(tmp_path)
    before = w.envrc.read_bytes()

    def full(*_a, **_k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pr, "write_atomic", full)
    assert w.rotate() == 1
    assert w.envrc.read_bytes() == before
    assert [s["value"] for s in w.secrets()] == [OLD]                    # the new one removed, the old one stays
    assert not (w.repo / pr.BACKUP).exists() and not (w.repo / pr.TMP).exists()
    assert "stopped (OSError) during the writing of .envrc" in w.said[-1]
    assert ".envrc and the services did not move" in w.said[-1] and "the new secret removed" in w.said[-1]
    assert w.noted() is None
    _never_shown(w, OLD, "NEW~secret.1-never-shown")


def test_a_ctrl_c_during_the_verification_removes_the_new_secret(tmp_path):
    w = World(tmp_path)
    w.unusable.add("NEW~secret.1-never-shown")      # not yet propagated: tried again, and Ctrl-C meanwhile

    def ctrl_c(_s):
        raise KeyboardInterrupt
    ctx = w.ctx()
    ctx.sleep = ctrl_c
    before = w.envrc.read_bytes()
    assert pr.rotate("console", 90, ctx) == 1
    assert w.envrc.read_bytes() == before and [s["value"] for s in w.secrets()] == [OLD]
    assert "interrupted (Ctrl-C) during the check of the new secret" in w.said[-1]


@pytest.mark.parametrize("why", ["refused", "unreadable"])
def test_ctrl_c_during_put_back_recreate(tmp_path, monkeypatch, why):
    """A put-back interrupted during its restart (review 2 of ROT1): done again, the service running on
    the old secret — never « n'ont pas bougé » with the service stopped. `why`: the put-back comes
    from a restart refused on the new secret, or from an .envrc that does not read back as written."""
    w = World(tmp_path)
    if why == "refused":
        st = json.loads(w.docker_state.read_text())
        st["refuse"] = ["NEW~secret.1-never-shown"]
        w.docker_state.write_text(json.dumps(st))
    else:
        real_literal = pr.literal
        monkeypatch.setattr(pr, "literal", lambda line: "garbled" if "NEW~secret" in line else real_literal(line))
    real, seen = pr.recreate, []

    def ctrl_c_in_the_put_back(service, env, ctx):
        seen.append(env["EREGION_CONSOLE_AZURE_CLIENT_SECRET"])
        if env["EREGION_CONSOLE_AZURE_CLIENT_SECRET"] == OLD and seen.count(OLD) == 1:
            real(service, env, ctx)      # stopped half-way: down, then the Ctrl-C
            st = json.loads(w.docker_state.read_text())
            st["running"] = [s for s in st["running"] if s != service]
            w.docker_state.write_text(json.dumps(st))
            raise KeyboardInterrupt
        return real(service, env, ctx)
    monkeypatch.setattr(pr, "recreate", ctrl_c_in_the_put_back)
    before = w.envrc.read_bytes()
    assert w.rotate() == 1
    assert "war-room" in json.loads(w.docker_state.read_text())["running"]    # running again, on the old one
    assert seen[-1] == OLD and seen.count(OLD) == 2
    assert w.envrc.read_bytes() == before and [s["value"] for s in w.secrets()] == [OLD]
    assert not (w.repo / pr.BACKUP).exists()
    assert "did not move" not in w.said[-1]
    assert ".envrc put back as it was, war-room restarted on the old secret" in w.said[-1]


def test_a_ctrl_c_while_envrc_is_written_leaves_no_temporary_file(tmp_path, monkeypatch):
    """The temporary file holds every live secret of .envrc: removed on a Ctrl-C too."""
    w = World(tmp_path)
    real_fsync, calls = pr.os.fsync, []

    def ctrl_c_on_the_second(fd):     # the first fsync is the copy's, the second the new .envrc's
        calls.append(fd)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return real_fsync(fd)
    monkeypatch.setattr(pr.os, "fsync", ctrl_c_on_the_second)
    before = w.envrc.read_bytes()
    assert w.rotate() == 1
    assert not (w.repo / pr.TMP).exists() and not (w.repo / pr.BACKUP).exists()
    assert w.envrc.read_bytes() == before and [s["value"] for s in w.secrets()] == [OLD]
    assert "the backup copy removed" in w.said[-1]


def test_a_partial_copy_of_envrc_is_removed_and_said(tmp_path, monkeypatch):
    w = World(tmp_path)

    def full(fd):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pr.os, "fsync", full)
    assert w.rotate() == 1
    assert not (w.repo / pr.BACKUP).exists()
    assert "stopped (OSError) during the writing of .envrc" in w.said[-1]


def _short(monkeypatch, names=None, marker: str = "", then: str = "zero") -> list[int]:
    """ATW2 (#1624): `os.write` that takes half of what it is given, then nothing (`then`: a 0 returned, or
    ENOSPC raised) — only on the files named (`names`, by the basename of the fd's path; all: None) whose
    bytes hold `marker`. Every other write goes through: a fake az or docker's pipes are never cut."""
    real, cut = os.write, []

    def write(fd, data):
        try:
            name = os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            name = ""
        if (names is None or name in names) and marker in bytes(data).decode("utf-8", "replace"):
            cut.append(fd)
            if len(cut) == 1:
                return real(fd, bytes(data)[: max(1, len(data) // 2)])
            if then == "enospc":
                raise OSError(28, "No space left on device")
            return 0
        return real(fd, data)
    monkeypatch.setattr(pr.os, "write", write)
    return cut


needs_proc = pytest.mark.skipif(not Path("/proc/self/fd").is_dir(), reason="/proc needed to name an fd's file")


def test_atw2_write_all_takes_a_short_write_again_and_raises_when_none_is_taken(tmp_path, monkeypatch):
    real, f = os.write, tmp_path / "f"
    monkeypatch.setattr(pr.os, "write", lambda fd, data: real(fd, bytes(data)[:3]))     # three bytes at a time
    fd = os.open(f, os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        pr.bs.write_all(fd, b"export A=1\n")
    finally:
        os.close(fd)
    assert f.read_bytes() == b"export A=1\n"
    monkeypatch.setattr(pr.os, "write", real)
    _short(monkeypatch)
    fd = os.open(f, os.O_WRONLY | os.O_TRUNC)
    try:
        with pytest.raises(OSError) as e:
            pr.bs.write_all(fd, b"export A=1\n")
    finally:
        os.close(fd)
    assert e.value.errno == 28 and "5 of 11 bytes" in str(e.value)


@needs_proc
@pytest.mark.parametrize("then", ["zero", "enospc"])
def test_atw2_a_short_write_never_renames_a_cut_envrc(tmp_path, monkeypatch, then):
    """write_atomic: a short write raises, the temporary removed, .envrc as it was — bytes and mode."""
    envrc = tmp_path / ".envrc"
    envrc.write_text("export A=1\nexport B=2\n")
    envrc.chmod(0o640)
    cut = _short(monkeypatch, {pr.TMP}, then=then)
    with pytest.raises(OSError):
        pr.write_atomic(envrc, "export A=9\nexport B=9\n", 0o640)
    assert cut and envrc.read_text() == "export A=1\nexport B=2\n" and stat.S_IMODE(envrc.stat().st_mode) == 0o640
    assert not (tmp_path / pr.TMP).exists()


@needs_proc
@pytest.mark.parametrize("then", ["zero", "enospc"])
def test_atw2_a_short_copy_of_envrc_raises_and_is_removed(tmp_path, monkeypatch, then):
    envrc = tmp_path / ".envrc"
    envrc.write_text("export A=1\nexport B=2\n")
    cut = _short(monkeypatch, {pr.BACKUP}, then=then)
    with pytest.raises(OSError):
        pr.keep_copy(envrc, envrc.read_text())
    assert cut and not (tmp_path / pr.BACKUP).exists() and envrc.read_text() == "export A=1\nexport B=2\n"


@needs_proc
@pytest.mark.parametrize("where", [pr.BACKUP, pr.TMP])
def test_atw2_a_short_write_during_the_rotation_leaves_everything_as_it_was(tmp_path, monkeypatch, where):
    """The copy, or the new .envrc, cut by a full disk: never a cut .envrc installed (before ATW2 the new one
    was renamed over it, half written); the new secret removed, nothing left beside .envrc."""
    w = World(tmp_path, mode=0o640)
    before = w.envrc.read_bytes()
    cut = _short(monkeypatch, {where})
    assert w.rotate() == 1
    assert cut and w.envrc.read_bytes() == before and stat.S_IMODE(w.envrc.stat().st_mode) == 0o640
    assert [s["value"] for s in w.secrets()] == [OLD]
    assert not (w.repo / pr.BACKUP).exists() and not (w.repo / pr.TMP).exists()
    assert "stopped (OSError) during the writing of .envrc" in w.said[-1]
    assert ".envrc and the services did not move" in w.said[-1] and "the new secret removed" in w.said[-1]
    _never_shown(w, OLD, "NEW~secret.1-never-shown")


@needs_proc
def test_atw2_a_short_put_back_keeps_the_copy_and_never_a_cut_envrc(tmp_path, monkeypatch):
    """put_back passes through write_atomic: its short write is said (cp -p from the copy), .envrc stays
    whole — the new one, every line — and the copy of the old one is kept."""
    w = World(tmp_path)
    st = json.loads(w.docker_state.read_text())
    st["refuse"] = ["NEW~secret.1-never-shown"]
    w.docker_state.write_text(json.dumps(st))
    before = w.envrc.read_text()
    cut = _short(monkeypatch, {pr.TMP}, marker=OLD)     # only the putting back holds the old secret
    assert w.rotate() == 1
    assert cut and not (w.repo / pr.TMP).exists()
    now = w.envrc.read_text().splitlines()
    assert len(now) == len(before.splitlines()) and pr.literal(now[4]) == "NEW~secret.1-never-shown"
    copy = w.repo / pr.BACKUP
    assert copy.read_text() == before and stat.S_IMODE(copy.stat().st_mode) == 0o600
    assert f"cp -p {pr.BACKUP} .envrc" in w.said[-1] and "is not put back" in w.said[-1]


def test_graph_late_to_show_the_new_key_is_read_once_more(tmp_path, monkeypatch):
    """Right after the reset, Graph may not show the new key yet: read once more before saying none."""
    w = World(tmp_path)
    w.unusable.add("NEW~secret.1-never-shown")
    real, reads = pr.key_ids, []

    def late(app_id, obj, ctx):
        reads.append(obj)
        keys = real(app_id, obj, ctx)
        return [k for k in keys if not k.startswith("eeeeeeee")] if len(reads) == 3 else keys   # 3rd: after reset
    monkeypatch.setattr(pr, "key_ids", late)
    assert w.rotate() == 1
    assert [s["value"] for s in w.secrets()] == [OLD]                    # found on the second read, removed
    assert "the new secret removed" in w.said[-1]


def test_a_ctrl_c_during_the_restart_puts_envrc_and_the_service_back(tmp_path, monkeypatch):
    w = World(tmp_path)
    real, seen = pr.recreate, []

    def once(service, env, ctx):
        seen.append(env["EREGION_CONSOLE_AZURE_CLIENT_SECRET"])
        if len(seen) == 1:
            raise KeyboardInterrupt
        return real(service, env, ctx)
    monkeypatch.setattr(pr, "recreate", once)
    before = w.envrc.read_bytes()
    assert w.rotate() == 1
    assert w.envrc.read_bytes() == before
    assert stat.S_IMODE(w.envrc.stat().st_mode) == 0o600
    assert seen == ["NEW~secret.1-never-shown", OLD]                       # put back on the old one
    assert [s["value"] for s in w.secrets()] == [OLD]
    assert not (w.repo / pr.BACKUP).exists()
    assert ".envrc put back as it was" in w.said[-1] and "interrupted (Ctrl-C) during the restart" in w.said[-1]


def test_a_put_back_that_fails_keeps_the_copy_and_says_how_to_restore_it(tmp_path, monkeypatch):
    w = World(tmp_path)
    st = json.loads(w.docker_state.read_text())
    st["refuse"] = ["NEW~secret.1-never-shown"]
    w.docker_state.write_text(json.dumps(st))
    before = w.envrc.read_text()
    real, calls = pr.write_atomic, []

    def first_only(*a, **k):
        calls.append(1)
        if len(calls) > 1:
            raise OSError(28, "No space left on device")
        return real(*a, **k)
    monkeypatch.setattr(pr, "write_atomic", first_only)
    assert w.rotate() == 1
    copy = w.repo / pr.BACKUP
    assert copy.read_text() == before and stat.S_IMODE(copy.stat().st_mode) == 0o600
    assert f"cp -p {pr.BACKUP} .envrc" in w.said[-1] and "is not put back" in w.said[-1]
    assert OLD in [s["value"] for s in w.secrets()]                       # the old one never touched
    assert "NEW~secret.1-never-shown" not in "\n".join(w.said)


def test_a_reset_that_fails_after_adding_shows_nothing_of_its_answer_and_removes_the_key(tmp_path):
    w = World(tmp_path)
    st = json.loads(w.az_state.read_text())
    st["fail_after_add"] = True
    w.az_state.write_text(json.dumps(st))
    assert w.rotate() == 1
    assert [s["value"] for s in w.secrets()] == [OLD]
    assert "az gave back no new secret" in w.said[-1] and "the new secret removed" in w.said[-1]
    _never_shown(w, OLD, "NEW~secret.1-never-shown")


def test_an_expired_leftover_on_the_other_object_does_not_refuse_and_a_certificate_is_no_second_secret(tmp_path):
    held = {IDS["console"]: {
        "app": {"secrets": [{"keyId": "k-app", "end": "2026-01-01T00:00:00Z", "value": "expired-never"}],
                "certificates": ["2027-06-01T00:00:00Z"]},
        "sp": {"secrets": [{"keyId": "cccccccc-3333-4333-8333-000000000001", "end": "2026-12-08T10:00:00Z",
                            "value": OLD}], "certificates": []}}}
    w = World(tmp_path, held=held)
    assert w.rotate() == 0, w.said
    assert [s["value"] for s in w.secrets()] == w.new_values()            # turned on the SP, which holds it
    assert [s["keyId"] for s in w.secrets("console", "app")] == ["k-app"]   # the expired leftover untouched
    assert any("1 valid secret(s)" in s for s in w.said)


def test_the_copy_and_the_temporary_file_of_envrc_are_ignored_by_git():
    """The repository is public: a copy left by an interruption holds every secret of .envrc."""
    for name in (pr.BACKUP, pr.TMP):
        res = subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT, capture_output=True)
        assert res.returncode == 0, name


def test_the_go_targets_read_imladris_s_address_in_the_shell_and_never_expand_pair_or_days(tmp_path):
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("pair-rotate-go", "pair-expiry-note-go"):
        recipe = makefile.split(f"\n{target}:\n", 1)[1].split("\n\n", 1)[0]
        assert "$(HOST_IP)" not in recipe and "$(HOST_SSH)" not in recipe and "$(PAIR)" not in recipe
        assert "$$EREGION_PAIR" in recipe
    ssh = makefile.split("\nPAIR_SSH ", 1)[1].split("\npair-rotate-go pair-expiry-note-go:", 1)[0]
    assert "ip=$$($(TF_IP) imladris $(HOST_TF))" in ssh and "$(HOST_IP)" not in ssh and "2>&1" not in ssh
    assert "pair-rotate-go pair-expiry-note-go: export EREGION_PAIR = $(value PAIR)" in makefile
    assert "pair-rotate-go: export EREGION_PAIR_DAYS = $(value DAYS)" in makefile
    assert "\nunexport PAIR\n" in makefile
    # A real make, refused by the guard: had make expanded PAIR or DAYS before it, the file would exist.
    env = {**os.environ, "EREGION_AGENT_SESSION": "1"}
    for target in ("pair-rotate", "pair-rotate-go", "pair-expiry-note", "pair-expiry-note-go"):
        pwned = tmp_path / f"pwned-{target}"
        res = subprocess.run(["make", "--no-print-directory", "-C", str(ROOT), target,
                              f"PAIR=$(shell touch {pwned}.pair)", f"DAYS=$(shell touch {pwned}.days)"],
                             capture_output=True, text=True, timeout=60, env=env)
        assert res.returncode != 0 and "refused" in res.stderr, (target, res.stderr)
        assert not list(tmp_path.glob(f"pwned-{target}*")), target


# ── the note of the end in place ─────────────────────────────────────────────────────

def test_the_note_reads_both_objects_and_writes_a_date_only_on_imladris(tmp_path):
    w = World(tmp_path)
    assert pr.note("console", w.ctx(tty=False)) == 0, w.said
    assert w.noted() == {"pair": "console", "end": "2026-12-08T10:00:00Z", "noted_at": "2026-11-12T09:00:00Z",
                         "by": "pair-expiry-note"}
    shows = [c["argv"][1] for c in w.calls("az")]
    assert shows == ["app", "sp"]                                         # PAIR1: both objects, nothing written
    assert "on its service principal" in w.said[0]
    assert any("D-14 on 2026-11-24" in s for s in w.said)
    (ssh,) = w.calls("ssh")
    assert json.loads(ssh["stdin"]) == w.noted()
    _never_shown(w, OLD)


def test_the_note_refuses_an_object_it_cannot_read(tmp_path):
    w = World(tmp_path)
    st = json.loads(w.az_state.read_text())
    st["unreadable"] = ["sp"]
    w.az_state.write_text(json.dumps(st))
    assert pr.note("console", w.ctx()) == 1
    assert "unreadable on its service principal" in w.said[-1] and w.noted() is None


def test_the_note_without_the_cd_on_imladris_says_so(tmp_path):
    w = World(tmp_path, cd=False)
    assert pr.note("console", w.ctx()) == 1
    assert "its CD is not installed" in w.said[-1]


def test_the_note_with_an_agent_from_before_rot1_says_to_update_it(tmp_path):
    w = World(tmp_path)
    old_agent = w.imladris / ".eregion-cd" / "eregion_cd.py"
    old_agent.write_text("import sys\nprint('usage')\nsys.exit(2)\n")
    assert pr.note("console", w.ctx()) == 1
    assert "make imladris-cd-install" in w.said[-1] and w.noted() is not None


@pytest.mark.parametrize("line", [
    "  rappels · console : fin le 2026-12-08 (dans 26 j) ; J-14 le 2026-11-24",     # a CD from before ENG1h
    "  reminders · console: ends on 2026-12-08 (in 26 d); D-14 on 2026-11-24",     # a CD from after it
])
def test_eng1i_the_cd_s_reminders_are_read_in_either_language(tmp_path, line):
    """ENG1i (#1340): the CD of Imladris (ENG1h) says a pair's reminders in French until it is reinstalled
    after its translation, in English since: the note reads the line in both, the other pairs' never — the
    console's token (`console-token`) neither, whose name begins with the pair's."""
    w = World(tmp_path)
    agent = w.imladris / ".eregion-cd" / "eregion_cd.py"
    others = [line.replace("console", "watch"), line.replace("console", "console-token"),
              "  rappels · console-token : fin le 2027-02-18 (dans 90 j)",
              "  reminders · console-token: ends on 2027-02-18 (in 90 d)"]
    agent.write_text("".join(f"print({s!r})\n" for s in [line, *others]))
    assert pr.note("console", w.ctx()) == 0, w.said
    assert line in w.said and not any("watch" in s or "console-token" in s for s in w.said[1:]), w.said


# ── the reminders, on Imladris ───────────────────────────────────────────────────────

@pytest.fixture
def fake():
    f = FakeDiscord()
    yield f
    f.close()


def _agent(tmp_path, monkeypatch, fake):
    """The CD agent, loaded as on Imladris: its home in tmp_path, #deploy's webhook on the fake Discord."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location(f"eregion_cd_rot1_{len(list(tmp_path.iterdir()))}", AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cd = tmp_path / ".eregion-cd"
    cd.mkdir(exist_ok=True)
    (cd / "discord.env").write_text(f"EREGION_DISCORD_WEBHOOK_DEPLOY={fake.base}/api/webhooks/9/{HOOK}\n"
                                    "EREGION_DISCORD_MENTION=42\n")
    # Its home, and a repository that does not exist: no git of the agent ever reaches the real checkout.
    mod.CD_HOME, mod.HOME, mod.REPO = cd, tmp_path, tmp_path / "no-repository"
    return mod


def _note(tmp_path, pair="console", end="2026-12-08T10:00:00Z"):
    d = tmp_path / ".eregion-cd" / "expiry"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{pair}.json").write_text(json.dumps({"pair": pair, "end": end}))


def _posts(fake):
    return fake.webhook_posts(HOOK)


def test_the_reminders_leave_at_j14_j7_j1_and_on_the_day_once_per_tier_even_after_a_restart(tmp_path, monkeypatch,
                                                                                             fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    end = datetime(2026, 12, 8, 10, tzinfo=timezone.utc)
    sent_at = []
    for days_before in range(20, -3, -1):
        for hour in (0, 12):                       # several passes a day (every 5 minutes, in truth)
            if days_before == 10 and hour == 12:   # a reboot: the agent loaded again, its state from disk
                agent = _agent(tmp_path, monkeypatch, fake)
            n = len(_posts(fake))
            agent.reminders(now=(end - timedelta(days=days_before)).replace(hour=hour))
            if len(_posts(fake)) > n:
                sent_at.append(days_before)
    assert sent_at == [14, 7, 1, 0]
    titles = [p["embeds"][0]["title"] for p in _posts(fake)]
    assert titles[0] == "🔑 The secret for pair “console” expires in 14 days, on 2026-12-08"
    assert titles[2:] == ["🔑 The secret for pair “console” expires tomorrow, on 2026-12-08",
                          "🔑 The secret for pair “console” expires today, on 2026-12-08"]
    for p in _posts(fake):
        assert p["content"] == "<@42>" and p["allowed_mentions"] == {"parse": [], "users": ["42"]}
        assert "`make pair-rotate PAIR=console`" in p["embeds"][0]["description"]


def test_a_date_noted_late_sends_the_tier_it_is_in_never_the_ones_it_passed(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    agent.reminders(now=datetime(2026, 12, 3, 8, tzinfo=timezone.utc))        # J-5
    agent.reminders(now=datetime(2026, 12, 4, 8, tzinfo=timezone.utc))
    assert [p["embeds"][0]["title"] for p in _posts(fake)] == \
        ["🔑 The secret for pair “console” expires in 5 days, on 2026-12-08"]
    agent.reminders(now=datetime(2026, 12, 7, 8, tzinfo=timezone.utc))        # J-1
    assert len(_posts(fake)) == 2


def test_a_new_end_after_a_rotation_starts_its_tiers_over(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))       # J-14 sent
    _note(tmp_path, end="2027-02-10T09:00:00Z")                                # turned: a new end
    agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc))       # its confirmation alone (ROT3)
    assert len(_posts(fake)) == 2 and _posts(fake)[-1]["embeds"][0]["title"].startswith("✅")
    agent.reminders(now=datetime(2027, 1, 27, 8, tzinfo=timezone.utc))        # J-14 of the new end
    assert len(_posts(fake)) == 3 and "expires in 14 days, on 2027-02-10" in _posts(fake)[-1]["embeds"][0]["title"]


# ── ROT3: the renewal confirmed under the reminder it answers ────────────────────────

RENEWED = "✅ The secret for pair “console” was renewed: expires on 2027-02-23 (in 90 days)"
RESTART = "Reminders restart for this date: 14, 7 and 1 day before, and on the day."


def _titles(fake):
    return [p["embeds"][0]["title"] for p in _posts(fake)]


def _j14_then_turned(tmp_path, monkeypatch, fake):
    """The J-14 reminder of 2026-12-08 sent on 24/11, then the pair turned: its new end, 2027-02-23."""
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))
    assert _titles(fake) == ["🔑 The secret for pair “console” expires in 14 days, on 2026-12-08"]
    _note(tmp_path, end="2027-02-23T10:00:00Z")
    return agent


def test_a_later_end_after_a_reminder_is_confirmed_once_in_green_and_status_says_renewed(tmp_path, monkeypatch,
                                                                                        fake):
    agent = _j14_then_turned(tmp_path, monkeypatch, fake)
    assert agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc)) == []
    post = _posts(fake)[-1]
    assert post["embeds"] == [{"title": RENEWED, "color": agent.nd.GREEN, "description": RESTART}]
    assert "content" not in post and post["flags"] == agent.nd.SILENT      # good news: no mention
    assert post["allowed_mentions"] == {"parse": []}
    # Once: the next passes, a reboot (the agent loaded again, its state from disk), never again.
    agent.reminders(now=datetime(2026, 11, 25, 8, 5, tzinfo=timezone.utc))
    agent = _agent(tmp_path, monkeypatch, fake)
    agent.reminders(now=datetime(2026, 11, 26, 8, tzinfo=timezone.utc))
    assert _titles(fake) == [_titles(fake)[0], RENEWED]
    state = json.loads((tmp_path / ".eregion-cd" / "reminders.json").read_text())
    assert state["console"] == {"end": "2027-02-23T10:00:00Z", "sent": [],
                                "renewal": {"end": "2027-02-23T10:00:00Z", "from": "2026-12-08T10:00:00Z",
                                            "posted": "2026-11-25"}}
    (status,) = agent.reminders(now=datetime(2026, 11, 26, 8, tzinfo=timezone.utc), send=False)
    assert status.endswith("already sent: none; renewed on 2026-11-25")
    # The reminders of the new end then leave as any: J-14 on 09/02, and no confirmation again.
    agent.reminders(now=datetime(2027, 2, 9, 8, tzinfo=timezone.utc))
    assert _titles(fake)[1:] == [RENEWED, "🔑 The secret for pair “console” expires in 14 days, on 2027-02-23"]


def test_no_confirmation_when_no_reminder_had_left(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path, end="2027-01-30T10:00:00Z")                      # the first date ever noted: nothing
    _note(tmp_path, pair="bot")                                      # the bot's J-14, after it: the state saved
    assert agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc)) == []
    assert json.loads((tmp_path / ".eregion-cd" / "reminders.json").read_text())["console"] == {
        "end": "2027-01-30T10:00:00Z", "sent": []}
    _note(tmp_path, end="2027-04-30T10:00:00Z")                      # turned before any reminder: no noise
    assert agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc)) == []
    assert _titles(fake) == ["🔑 The secret for pair “bot” expires in 14 days, on 2026-12-08"]
    status = agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc), send=False)
    assert not any("renew" in s for s in status)


def test_no_confirmation_for_a_nearer_end_nor_the_same(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))       # J-14 of 2026-12-08
    _note(tmp_path, end="2026-12-05T10:00:00Z")                                # nearer: its own reminder only
    agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc))
    assert _titles(fake)[1:] == ["🔑 The secret for pair “console” expires in 10 days, on 2026-12-05"]
    _note(tmp_path, end="2026-12-05T10:00:00Z")                                # the same, noted again
    agent.reminders(now=datetime(2026, 11, 25, 9, tzinfo=timezone.utc))
    assert len(_posts(fake)) == 2 and not any(t.startswith("✅") for t in _titles(fake))


def test_a_confirmation_discord_refuses_is_tried_again_at_the_next_pass(tmp_path, monkeypatch, fake):
    agent = _j14_then_turned(tmp_path, monkeypatch, fake)
    fake.fail["/api/webhooks/"] = 500
    said = agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc))
    assert said == ["  reminders · console: Discord rejected the renewal confirmation — "
                    "retrying on the next pass"]
    assert len(fake.messages) == 1                                     # the J-14 alone
    fake.fail.clear()
    agent.reminders(now=datetime(2026, 11, 25, 8, 5, tzinfo=timezone.utc))
    agent.reminders(now=datetime(2026, 11, 25, 8, 10, tzinfo=timezone.utc))
    assert len(fake.messages) == 2
    assert [m["embeds"][0]["title"] for m in fake.messages.values()][-1] == RENEWED


def test_without_the_webhook_the_confirmation_is_said_and_waits_for_it(tmp_path, monkeypatch, fake):
    agent = _j14_then_turned(tmp_path, monkeypatch, fake)
    conf = tmp_path / ".eregion-cd" / "discord.env"
    hook = conf.read_text()
    conf.write_text("")
    assert agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc)) == [
        "  reminders · console: renewal unconfirmed — no #deploy webhook "
        "(~/.eregion-cd/discord.env: make imladris-cd-install)"]
    status = agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc), send=False)
    assert any(s.endswith("renewal confirmation due in #deploy on the next pass") for s in status)
    conf.write_text(hook)
    agent.reminders(now=datetime(2026, 11, 25, 9, tzinfo=timezone.utc))
    agent.reminders(now=datetime(2026, 11, 25, 9, 5, tzinfo=timezone.utc))
    assert _titles(fake)[1:] == [RENEWED]


def test_a_confirmation_still_waiting_follows_a_second_rotation(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    # Turned to 2027-01-20 after the J-14 of 2026-12-08: its confirmation refused, the state saved by another
    # pair's post in the same pass — no tier sent for the new end, the confirmation still waiting. Turned
    # again before the next pass: it confirms the latest end, against the date the reminder was for.
    (tmp_path / ".eregion-cd" / "reminders.json").write_text(json.dumps({"console": {
        "end": "2027-01-20T10:00:00Z", "sent": [],
        "renewal": {"end": "2027-01-20T10:00:00Z", "from": "2026-12-08T10:00:00Z", "posted": ""}}}))
    _note(tmp_path, end="2027-02-23T10:00:00Z")
    agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc))
    assert _titles(fake) == [RENEWED]
    state = json.loads((tmp_path / ".eregion-cd" / "reminders.json").read_text())
    assert state["console"]["renewal"]["from"] == "2026-12-08T10:00:00Z"


def test_a_disk_that_refuses_the_confirmation_s_state_is_said_and_the_tier_still_leaves(tmp_path, monkeypatch,
                                                                                        fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))       # J-14 of 2026-12-08
    _note(tmp_path, end="2026-12-09T10:00:00Z")                                # later, and its J-14 due too
    save, refused = agent.save_reminders, []

    def full_once(doc):
        if not refused:
            refused.append(1)
            raise OSError(28, "No space left on device")
        save(doc)
    monkeypatch.setattr(agent, "save_reminders", full_once)
    said = agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc))
    assert said == ["  reminders · console: confirmation sent, state not written (disk issue?) — it may be sent again "
                    "on the next pass"]
    assert _titles(fake)[1:] == [
        "✅ The secret for pair “console” was renewed: expires on 2026-12-09 (in 14 days)",
        "🔑 The secret for pair “console” expires in 14 days, on 2026-12-09"]   # the tier, in this pass
    assert agent.reminders(now=datetime(2026, 11, 25, 8, 5, tzinfo=timezone.utc)) == []
    assert len(_posts(fake)) == 3                       # the tier's save wrote the confirmation too


def test_a_confirmation_still_waiting_when_the_new_end_has_passed_is_dropped_never_said(tmp_path, monkeypatch,
                                                                                         fake):
    agent = _j14_then_turned(tmp_path, monkeypatch, fake)
    _note(tmp_path, end="2026-12-20T10:00:00Z")
    conf = tmp_path / ".eregion-cd" / "discord.env"
    hook = conf.read_text()
    conf.write_text("")                                                   # no webhook until after the new end
    agent.reminders(now=datetime(2026, 11, 25, 8, tzinfo=timezone.utc))
    said = agent.reminders(now=datetime(2026, 12, 21, 8, tzinfo=timezone.utc))
    assert said[0] == "  reminders · console: renewed expiry passed without confirmation — giving up"
    state = json.loads((tmp_path / ".eregion-cd" / "reminders.json").read_text())
    assert state["console"]["renewal"]["dropped"] == "2026-12-21"
    conf.write_text(hook)
    assert agent.reminders(now=datetime(2026, 12, 21, 9, tzinfo=timezone.utc)) == []
    assert agent.reminders(now=datetime(2026, 12, 21, 9, 5, tzinfo=timezone.utc)) == []    # said once
    assert _titles(fake)[1:] == ["🔑 The secret for pair “console” expired on 2026-12-20"]
    (status,) = agent.reminders(now=datetime(2026, 12, 21, 9, tzinfo=timezone.utc), send=False)
    assert status.endswith("renewed expiry passed without confirmation")


def test_a_confirmation_day_that_does_not_read_is_never_shown_as_it_is(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    (tmp_path / ".eregion-cd" / "reminders.json").write_text(json.dumps({"console": {
        "end": "2026-12-08T10:00:00Z", "sent": [],
        "renewal": {"end": "2026-12-08T10:00:00Z", "from": "2026-11-30T10:00:00Z", "posted": ["<@1>"]}}}))
    (status,) = agent.reminders(now=datetime(2026, 11, 20, 8, tzinfo=timezone.utc), send=False)
    assert status.endswith("already sent: none; renewed (unreadable date)")


def test_a_reminder_discord_refuses_is_tried_again_at_the_next_pass(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    fake.fail["/api/webhooks/"] = 500
    agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))
    assert _posts(fake) and fake.messages == {}                              # tried, refused
    assert not (tmp_path / ".eregion-cd" / "reminders.json").exists()       # not marked sent
    fake.fail.clear()
    agent.reminders(now=datetime(2026, 11, 24, 8, 5, tzinfo=timezone.utc))
    agent.reminders(now=datetime(2026, 11, 24, 8, 10, tzinfo=timezone.utc))
    assert len(fake.messages) == 1


def test_the_timer_s_pass_sends_the_reminders_before_the_release(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    monkeypatch.setattr(agent, "API", f"{fake.base}/gh")
    monkeypatch.setattr(agent, "SLUG", "o/r")
    _note(tmp_path, end=(datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    assert agent.main(["run"]) == 0                     # no release published: the pass has nothing else to do
    (post,) = _posts(fake)
    assert "expires in 3 days" in post["embeds"][0]["title"]


def test_an_unreadable_note_is_said_never_guessed(tmp_path, monkeypatch, fake, capsys):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path, end="bientôt")
    assert agent.reminders(now=NOW) == ["  reminders · console: unreadable end date (~/.eregion-cd/expiry/console.json)"]
    assert _posts(fake) == []
    assert agent.main(["reminders"]) == 0
    assert "unreadable" in capsys.readouterr().out


def test_without_the_webhook_a_tier_is_never_counted_sent_and_status_says_so(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    (tmp_path / ".eregion-cd" / "discord.env").write_text("")
    said = agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))
    assert said == ["  reminders · console: D-14 due, not sent — no #deploy webhook "
                    "(~/.eregion-cd/discord.env: make imladris-cd-install)"]
    assert not (tmp_path / ".eregion-cd" / "reminders.json").exists()
    status = agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc), send=False)
    assert any("no #deploy webhook" in s and "reminders will not be sent" in s for s in status)
    (tmp_path / ".eregion-cd" / "discord.env").write_text(f"EREGION_DISCORD_WEBHOOK_DEPLOY={fake.base}/api/webhooks/9/{HOOK}\n")
    agent.reminders(now=datetime(2026, 11, 24, 9, tzinfo=timezone.utc))
    assert len(fake.messages) == 1                                       # it leaves once the webhook is there


def test_the_journal_gets_a_line_only_when_something_happens(tmp_path, monkeypatch, fake, capsys):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    assert agent.reminders(now=datetime(2026, 11, 1, 8, tzinfo=timezone.utc)) == []      # not due: nothing
    agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))                  # J-14: the post
    printed = capsys.readouterr().out
    assert "expires in 14 days" in printed
    assert agent.reminders(now=datetime(2026, 11, 24, 8, 5, tzinfo=timezone.utc)) == []  # sent: nothing
    assert capsys.readouterr().out == ""
    assert any("already sent: D-14" in s for s in agent.reminders(send=False))


@pytest.mark.parametrize("end", ["0001-01-01T00:00:00Z", "9999-12-31T23:59:59Z", "2026-13-01T00:00:00Z"])
def test_a_hostile_date_is_unreadable_and_never_stops_the_other_pairs(tmp_path, monkeypatch, fake, end):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path, pair="watch", end=end)
    _note(tmp_path, pair="console")
    said = agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc))
    assert said == ["  reminders · watch: unreadable end date (~/.eregion-cd/expiry/watch.json)"]
    assert len(fake.messages) == 1                                       # the console's reminder left
    assert agent.main(["reminders"]) == 0


def test_a_state_that_does_not_read_starts_over_and_never_raises(tmp_path, monkeypatch, fake):
    agent = _agent(tmp_path, monkeypatch, fake)
    _note(tmp_path)
    (tmp_path / ".eregion-cd" / "reminders.json").write_text(json.dumps(
        {"console": {"end": "2026-12-08T10:00:00Z", "sent": [["x"], "14"]}}))
    assert agent.reminders(now=datetime(2026, 11, 24, 8, tzinfo=timezone.utc)) == []
    assert len(fake.messages) == 1
    assert agent.said_reminders() and agent.main(["reminders"]) == 0


# ── the documents ────────────────────────────────────────────────────────────────────

def test_the_targets_are_phony_helped_and_the_rotation_s_doc_is_written_around_them():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    phony = makefile.split(".PHONY:", 1)[1].split("\n\n", 1)[0]
    helped = makefile.split("\nhelp:\n", 1)[1]
    for target in ("pair-rotate", "pair-expiry-note"):
        assert target in phony and f"make {target} PAIR=" in helped
    ops = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    rotation = ops.split("**Faire tourner un secret**", 1)[1].split("\n**Retirer l'ancien principal partagé**", 1)[0]
    for said in ("make pair-rotate PAIR=console", "make pair-expiry-note PAIR=console", "--append", "#deploy",
                 "J-14", "n'est pas vue", "make imladris-cd-install"):
        assert said in rotation, said
    readme = (ROOT / "infra" / "glorfindel-host" / "README.md").read_text(encoding="utf-8")
    assert "ROT1 change l'agent" in readme
    # The reader of the bench is checked on both objects now (relevé par la relecture de PAIR1).
    assert "az ad app credential list --id <client_id> -o table" not in ops


def test_the_cd_never_holds_a_secret_of_a_pair_only_its_date():
    src = AGENT.read_text(encoding="utf-8")
    reminders = src.split("# ── the reminders of the pairs' secrets", 1)[1].split("# ── the pass", 1)[0]
    assert "CLIENT_SECRET" not in reminders and "CLIENT_ID" not in reminders
    assert subprocess.run([sys.executable, str(ROOT / "scripts" / "identity_map.py"), "check"],
                          capture_output=True, text=True, cwd=ROOT).returncode == 0
