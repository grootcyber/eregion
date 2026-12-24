"""D1 — the usage profiles (docs/profils/): docker compose profiles, Make targets, a page each.

Glorfindel is always present (docs/design/console.md, §2): a profile adds Annatar, Gothmog,
both, or one Glorfindel per team. Read from docker-compose.yml and the Makefile, and the
team targets run against a fake `docker` that records what it receives — no container
starts, nothing reaches Azure. The oracles are written here.
"""
from __future__ import annotations

import json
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
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")

needs_make = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")

# compose profiles selected → services that start. Glorfindel (watch + console) in each.
PROFILES = {
    (): {"watch", "war-room"},
    ("annatar",): {"watch", "war-room", "annatar"},
    ("gothmog",): {"watch", "war-room", "gothmog"},
    ("annatar", "gothmog"): {"watch", "war-room", "annatar", "gothmog"},
    ("bot",): {"watch", "war-room", "bot"},
}
INJECTORS = ("annatar", "gothmog")
# Make target → (its prerequisites, its page).
TARGETS = {
    "profile-discover": (["glorfindel-start"], "docs/profils/decouvrir.md"),
    "profile-detection": (["glorfindel-start", "build-annatar"], "docs/profils/detection.md"),
    "profile-resilience": (["glorfindel-start", "build-annatar"], "docs/profils/resilience.md"),
    "profile-proven": (["glorfindel-start", "build-annatar"], "docs/profils/eprouvee.md"),
}
PAGES = ("decouvrir.md", "detection.md", "resilience.md", "eprouvee.md", "equipes.md")


def _started(selected: tuple[str, ...]) -> set[str]:
    return {name for name, s in SERVICES.items()
            if not s.get("profiles") or set(s["profiles"]) & set(selected)}


def _interpolate(text: str, env: dict) -> str:
    """docker compose's ${VAR:-default} (VAR when set and not empty, else the default)."""
    return re.sub(r"\$\{(\w+):-([^}]*)\}", lambda m: env.get(m.group(1)) or m.group(2), text)


def test_glorfindel_starts_in_every_profile():
    for selected, expected in PROFILES.items():
        assert _started(selected) == expected, selected
    assert not SERVICES["watch"].get("profiles") and not SERVICES["war-room"].get("profiles")


def test_an_injector_never_runs_without_glorfindel():
    """V1 in compose: running an injector starts the watch, the injector reads its heartbeat
    without being able to write it, and writes its own directory of runs/, which the watch
    mounts read-only (SEC18). SEC3 (N-05): of ~/.glorfindel, only ~/.glorfindel/injectors, where
    the watch writes that heartbeat — never the escalations, the isolation state, the client's
    rules."""
    for name in INJECTORS:
        own = f"${{EREGION_RUNS:-./runs}}/{name}:/app/runs/{name}"
        assert own in SERVICES[name]["volumes"] and own + ":ro" in SERVICES["watch"]["volumes"], name
        s = SERVICES[name]
        assert "watch" in s["depends_on"], name
        assert "${HOME}/.glorfindel/injectors:/root/.glorfindel:ro" in s["volumes"], name
        assert [v for v in s["volumes"] if v.startswith("${HOME}/.glorfindel")] == [
            "${HOME}/.glorfindel/injectors:/root/.glorfindel:ro"], name
        assert s["image"] == "eregion-annatar" and s["entrypoint"] == [name], name
        assert s["restart"] == "no" and s["profiles"] == [name], name


def test_a_workstation_watch_publishes_on_the_channels_under_its_own_principal():
    """WC1 (#523): the watch of a workstation (make glorfindel-start) or a team (make team-start)
    gets both of Orodruin's channels and its own principal — the one infra/orodruin lists in
    watch_principal_ids —, never Annatar's: what it writes on the return channel is the watch's."""
    env = {k: str(v) for k, v in SERVICES["watch"]["environment"].items()}
    assert env["AZURE_CLIENT_ID"] == "${GLORFINDEL_AZURE_CLIENT_ID:-}"
    assert env["AZURE_CLIENT_SECRET"] == "${GLORFINDEL_AZURE_CLIENT_SECRET:-}"
    assert env["EREGION_WATCH_CHANNEL"] == "${EREGION_WATCH_CHANNEL:-}"
    assert env["EREGION_EXERCISE_CHANNEL"] == "${EREGION_EXERCISE_CHANNEL:-}"
    assert not [v for v in env.values() if "ANNATAR_" in v]


def test_an_injector_gets_its_own_principal_and_none_of_glorfindels_secrets():
    for name in INJECTORS:
        env = {k: str(v) for k, v in SERVICES[name]["environment"].items()}
        assert env["AZURE_CLIENT_ID"] == "${ANNATAR_AZURE_CLIENT_ID:-}", name
        assert env["AZURE_CLIENT_SECRET"] == "${ANNATAR_AZURE_CLIENT_SECRET:-}", name
        for secret in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "EREGION_CONSOLE_TOKEN",
                       "GLORFINDEL_WARROOM_TOKEN", "OPENAI_API_KEY", "MISTRAL_API_KEY", "GEMINI_API_KEY"):
            assert secret not in env, (name, secret)
        # The contract of Orodruin: empty, the verdict is passive (fail closed).
        for var in ("EREGION_MAX_INJECTIONS", "EREGION_MAX_RUN_S", "EREGION_CHANNEL_SCOPE"):
            assert env[var] == "${%s:-}" % var, (name, var)
    assert "ANTHROPIC_API_KEY" not in SERVICES["gothmog"]["environment"]


def test_without_a_team_the_names_are_those_h0_reads():
    """infra/glorfindel-host/status.sh and deploy.sh read eregion-watch and eregion-war-room;
    the console listens on 127.0.0.1:7007; runs/ and the config are the repository's."""
    want = {"watch": "eregion-watch", "war-room": "eregion-war-room", "bot": "eregion-bot"}
    for name, container in want.items():
        s = SERVICES[name]
        assert _interpolate(s["container_name"], {}) == container
        vols = [_interpolate(v, {}) for v in s["volumes"]]
        own = {"watch": "glorfindel", "war-room": "console", "bot": "bot"}[name]   # SEC18, FS1c
        assert f"./runs/{own}:/app/runs/{own}" in vols, name
        assert any(v.startswith("./glorfindel-config.yaml:/app/glorfindel-config.yaml") for v in vols), name
    assert [_interpolate(p, {}) for p in SERVICES["war-room"]["ports"]] == ["127.0.0.1:7007:7007"]
    team = {"EREGION_INSTANCE": "eregion-blue", "EREGION_CONSOLE_PORT": "7101"}
    assert _interpolate(SERVICES["watch"]["container_name"], team) == "eregion-blue-watch"
    assert [_interpolate(p, team) for p in SERVICES["war-room"]["ports"]] == ["127.0.0.1:7101:7007"]


def _recipe(target: str) -> tuple[list[str], list[str]]:
    lines = MAKEFILE.splitlines()
    head = next(i for i, ln in enumerate(lines) if re.match(rf"^{re.escape(target)}:", ln))
    prereqs = lines[head].split(":", 1)[1].split()
    recipe = []
    for line in lines[head + 1:]:
        if not line.startswith("\t"):
            break
        recipe.append(line)
    return prereqs, recipe


def test_every_profile_target_starts_glorfindel_and_names_its_page():
    phony = MAKEFILE.split(".PHONY:", 1)[1].split("\n\n", 1)[0]
    for target, (prereqs, page) in TARGETS.items():
        got, recipe = _recipe(target)
        assert got == prereqs, target
        assert page in "\n".join(recipe), target
        assert (ROOT / page).is_file(), page
        assert target in phony, target
        assert f"make {target}" in "\n".join(_recipe("help")[1]), target


# Make target → the compose profiles it is for.
TARGET_PROFILES = {"profile-discover": (), "profile-detection": ("annatar",),
                   "profile-resilience": ("gothmog",), "profile-proven": ("annatar", "gothmog")}


def test_every_profile_target_creates_what_its_services_mount_from_home():
    """A directory of $HOME that docker bind-mounts without it existing is created by docker,
    as root: the operator's CLI can no longer write it. Each profile's target creates them
    first, as the operator (its recipe, or glorfindel-start's)."""
    assert set(TARGET_PROFILES) == set(TARGETS)
    for target, selected in TARGET_PROFILES.items():
        mounted = {v.split(":", 1)[0].replace("${HOME}", "$(HOME)")
                   for name in _started(selected) for v in SERVICES[name]["volumes"]
                   if v.startswith("${HOME}/")}
        assert mounted, target
        made = " ".join(ln for ln in _recipe(target)[1] + _recipe("glorfindel-start")[1]
                        if "mkdir -p" in ln).split()
        assert mounted <= set(made), (target, mounted - set(made))


def test_each_profile_has_its_page():
    index = (ROOT / "docs" / "profils" / "README.md").read_text(encoding="utf-8")
    for page in PAGES:
        assert (ROOT / "docs" / "profils" / page).is_file(), page
        assert f"]({page})" in index, page
    assert "docs/profils/" in (ROOT / "README.md").read_text(encoding="utf-8")
    equipes = (ROOT / "docs" / "profils" / "equipes.md").read_text(encoding="utf-8")
    assert "make team-start" in equipes and "make team-init" in equipes


def test_every_variable_of_the_team_example_reaches_its_instance_and_holds_no_secret():
    """team.env.example: each key reaches a container (or names the console's port), and a
    secret-looking one ships empty."""
    passed = set()
    for s in SERVICES.values():
        for v in (s.get("environment") or {}).values():
            passed |= set(re.findall(r"\$\{(\w+)", str(v)))
    lines = [ln for ln in (ROOT / "team.env.example").read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")]
    keys = dict(ln.split("=", 1) for ln in lines)
    assert set(keys) - passed == {"EREGION_CONSOLE_PORT"}
    for k, v in keys.items():
        if re.search(r"KEY|TOKEN|SECRET|WEBHOOK", k):
            assert v == "", k
    assert re.fullmatch(r"\d+", keys["EREGION_CONSOLE_PORT"]) and keys["EREGION_CONSOLE_PORT"] != "7007"


# ── The team targets, against a fake docker ───────────────────────────────────────────

@pytest.fixture
def fake_docker(tmp_path):
    """A `docker` first on PATH that records its arguments and environment, then succeeds."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "docker-calls.jsonl"
    script = bindir / "docker"
    script.write_text("#!/usr/bin/env python3\nimport json, os, sys\n"
                      f"open({str(log)!r}, 'a').write(json.dumps("
                      "{'argv': sys.argv[1:], 'env': dict(os.environ)}) + '\\n')\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)

    def calls():
        return [json.loads(ln) for ln in log.read_text().splitlines()] if log.exists() else []
    return bindir, calls


def _make(*args, bindir=None, extra_env=None):
    env = dict(os.environ, **(extra_env or {}))
    if bindir:
        env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    return subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), *args],
                          capture_output=True, text=True, env=env, timeout=60)


def _team(tmp_path, body: str) -> Path:
    d = tmp_path / "teams" / "blue"
    d.mkdir(parents=True)
    (d / "team.env").write_text(body)
    (d / "glorfindel-config.yaml").write_text("assets: {}\n")
    return d


@needs_make
@pytest.mark.parametrize("name", ["", "Blue", "../x", "-p", "a b", "x;y"])
def test_a_team_name_is_refused_unless_lowercase_digits_and_dashes(name):
    res = _make("team-check", f"TEAM={name}")
    assert res.returncode != 0, name
    assert "TEAM=<nom> requis" in res.stdout + res.stderr


@needs_make
def test_a_team_name_that_fits_is_accepted():
    assert _make("team-check", "TEAM=blue-2").returncode == 0


@needs_make
def test_a_team_instance_receives_its_team_env_and_nothing_of_the_shell(tmp_path, fake_docker):
    """docker compose prefers the environment to --env-file: an operator's .envrc (its own
    subscription, its keys) must never reach a team's Glorfindel."""
    bindir, calls = fake_docker
    d = _team(tmp_path, "AZURE_SUBSCRIPTION_ID=team-sub\nEREGION_CONSOLE_PORT=7101\n")
    res = _make("team-logs", "TEAM=blue", f"TEAM_DIR={d}", bindir=bindir,
                extra_env={"AZURE_SUBSCRIPTION_ID": "shell-sub", "ANTHROPIC_API_KEY": "shell-key",
                           "EREGION_INSTANCE": "shell-instance"})
    assert res.returncode == 0, res.stdout + res.stderr
    [call] = calls()
    assert call["argv"] == ["compose", "-p", "eregion-blue", "--env-file", f"{d}/team.env", "logs", "-f"]
    env = call["env"]
    assert "AZURE_SUBSCRIPTION_ID" not in env and "ANTHROPIC_API_KEY" not in env
    assert env["HOME"] == str(d)
    assert env["EREGION_INSTANCE"] == "eregion-blue"
    assert env["EREGION_RUNS"] == f"{d}/runs"
    assert env["EREGION_CONFIG"] == f"{d}/glorfindel-config.yaml"


@needs_make
@pytest.mark.parametrize("body, said", [
    ("EREGION_CONSOLE_PORT=7101\n", "AZURE_SUBSCRIPTION_ID vide"),
    ("AZURE_SUBSCRIPTION_ID=\nEREGION_CONSOLE_PORT=7101\n", "AZURE_SUBSCRIPTION_ID vide"),
    ("AZURE_SUBSCRIPTION_ID=team-sub\n", "EREGION_CONSOLE_PORT absent"),
])
def test_team_start_refuses_a_blind_or_portless_instance(tmp_path, fake_docker, body, said):
    bindir, calls = fake_docker
    d = _team(tmp_path, body)
    res = _make("team-start", "TEAM=blue", f"TEAM_DIR={d}", "-o", "build-glorfindel", bindir=bindir)
    assert res.returncode != 0 and said in res.stdout + res.stderr
    assert calls() == []


@needs_make
@pytest.mark.parametrize("bot, argv", [
    ("", ["up", "-d", "watch", "war-room"]),
    ("1", ["--profile", "bot", "up", "-d", "watch", "war-room", "bot"]),
])
def test_team_start_starts_its_glorfindel(tmp_path, fake_docker, bot, argv):
    bindir, calls = fake_docker
    d = _team(tmp_path, "AZURE_SUBSCRIPTION_ID=team-sub\nEREGION_CONSOLE_PORT=7101\n")
    res = _make("team-start", "TEAM=blue", f"TEAM_DIR={d}", f"BOT={bot}", "-o", "build-glorfindel",
                bindir=bindir)
    assert res.returncode == 0, res.stdout + res.stderr
    [call] = calls()
    assert call["argv"][:5] == ["compose", "-p", "eregion-blue", "--env-file", f"{d}/team.env"]
    assert call["argv"][5:] == argv
    assert "http://localhost:7101" in res.stdout
    for sub in ("runs", ".glorfindel", ".cache/chroma", ".eregion/analysis", ".eregion/console/requests"):
        assert (d / sub).is_dir(), sub


# ── V-34 (SEC7) : chaque conteneur durci ──────────────────────────────────────────────────
# No capability, no privilege gained, the root filesystem read-only: a process that takes a
# container (a dependency, a crafted log line) cannot write the image's code nor gain rights.
# What each one writes is a volume (the oracle, written here: what the code writes) or /tmp.
WRITES = {   # SEC18: of runs/, each writer's own directory only (tests/unit/test_runs_mounts.py)
    # FS1f (#1600): glorfindel-config.yaml is the watch's alone, the console asks its mode through the queue.
    "watch": {"/app/runs/glorfindel", "/app/runs/verdicts", "/root/.glorfindel", "/root/.cache/chroma",
              "/root/.eregion/analysis", "/app/glorfindel-config.yaml"},
    # FS1i (#1770): ~/.glorfindel no more — the console and the bot ask the watch, which writes Glorfindel's state.
    # FS1j (#1793): ~/.cache/chroma no more — the embedding model the watch loads is the watch's alone.
    "war-room": {"/app/runs/console", "/root/.eregion/console"},
    "bot": {"/app/runs/bot", "/root/.eregion/bot"},   # FS1c
    "annatar": {"/app/runs/annatar", "/app/runs/orodruin"},   # SEC20: not ~/.annatar, its .bashrc the shell runs
    "gothmog": {"/app/runs/gothmog", "/app/runs/orodruin"},
    # FS1g: its receipts, the restore's job and claim, its key and register.
    "restore": {"/app/runs/restore", "/root/.glorfindel", "/root/.eregion/restore-executor"},
    # IR1ci: its receipts, its key, its register and the state kept for the return (tests/unit/test_identity_place.py).
    "identity": {"/app/runs/identity", "/root/.eregion/identity"},
}


def test_every_service_is_hardened():
    assert set(SERVICES) == set(WRITES)
    for name, s in SERVICES.items():
        assert s.get("read_only") is True, name
        assert s.get("cap_drop") == ["ALL"], name
        assert "no-new-privileges:true" in (s.get("security_opt") or []), name
        assert "/tmp" in (s.get("tmpfs") or []), name
        assert not s.get("privileged") and not s.get("cap_add"), name


def _modes(name: str, env: dict | None = None) -> dict:
    """target → read-only, as compose mounts it with ``env`` (CFG5: a mount's mode may be a variable)."""
    mounts = {}
    for v in SERVICES[name]["volumes"]:
        parts = _interpolate(v, env or {}).split(":")
        # x:/root/x[:ro|:rw] — interpolated first: a ${VAR:-default} holds its own colon.
        target, ro = (parts[-2], parts[-1] == "ro") if parts[-1] in ("ro", "rw") else (parts[-1], False)
        mounts[target] = ro
    return mounts


def test_what_each_service_writes_is_a_writable_volume():
    for name, targets in WRITES.items():
        mounts = _modes(name)
        for t in targets:
            assert mounts.get(t) is False, (name, t)


def test_glorfindels_local_state_is_written_by_the_watch_alone():
    """FS1i (#1770): the console and the bot mount ~/.glorfindel read-only — their gestures on the state go through
    the signed queue, the watch writes it; their own files are in their directory of runs/ (``state/``). Besides the
    watch, only the restore executor writes it (FS1g: the restore's job and its claim of the VM, under its principal)."""
    target = "/root/.glorfindel"
    writers = {n for n in SERVICES if _modes(n).get(target) is False}
    assert writers == {"watch", "restore"}
    assert _modes("war-room")[target] is True and _modes("bot")[target] is True
    for name in ("war-room", "bot"):
        assert "${HOME}/.glorfindel:/root/.glorfindel:ro" in SERVICES[name]["volumes"], name


CHROMA_CACHE = "/root/.cache/chroma"
# FS1j: what opens the memory of cycles (ChromaDB, its embedding model) — glorfindel/memory.py, memory_keys.py.
MEMORY_OPENERS = re.compile(r"\b(chromadb|CycleMemory|DistanceMemory|memory_keys|age_census|opened_or_refused|"
                            r"GlorfindelAgent|memory_import|index_import)\b")


def test_the_embedding_models_cache_is_mounted_by_the_watch_alone():
    """FS1j (#1793): the watch loads ChromaDB's embedding model from ~/.cache/chroma, and ChromaDB checks the archive it
    downloads, never the files it extracted: a service that writes there chooses what the watch embeds, so which
    precedents its decision reads. The watch alone mounts it — in writing, it fetches the model once; the console and
    the bot not at all, not even read-only (they never open the memory, the next test). On Imladris, the same compose."""
    mounters = {n for n in SERVICES if CHROMA_CACHE in _modes(n)}
    assert mounters == {"watch"}
    assert _modes("watch")[CHROMA_CACHE] is False
    for name, s in SERVICES.items():
        assert not any(".cache/chroma" in str(v) for v in s.get("volumes") or []) or name == "watch", name


def test_neither_the_console_nor_the_bot_opens_the_memory_nor_its_model(tmp_path):
    """FS1j: the measure behind the mount taken away. The console's and the bot's code never names what opens the
    memory (ChromaDB, the memory of cycles, the agent that holds it), and the CLI they run — the restore alone
    (tests/unit/test_action_boundary.py) — neither: its command never opens it. Imported with ChromaDB unimportable,
    they load: the memory is opened in the watch alone (its loop, ``respond``, ``report``, ``memory-stats``)."""
    import ast
    import inspect
    import sys
    from glorfindel import cli
    root = Path(__file__).resolve().parents[2]
    sources = sorted((root / "eregion_console").glob("*.py")) + sorted((root / "glorfindel").glob("bot*.py"))
    assert len(sources) > 10
    for path in sources:
        names = set()
        for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Name):
                names.add(n.id)
            elif isinstance(n, ast.Attribute):
                names.add(n.attr)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                names |= {a.name for a in n.names} | {getattr(n, "module", None) or ""}
        hit = sorted(x for x in names if MEMORY_OPENERS.search(x))
        assert not hit, (path.name, hit)
    assert not MEMORY_OPENERS.search(inspect.getsource(cli.restore.callback))
    code = ("import sys; sys.modules['chromadb'] = None\n"
            "import eregion_console.api, glorfindel.bot, glorfindel.bot_restore, glorfindel.restore_plan\n"
            "print('loaded', 'chromadb' in sys.modules and sys.modules['chromadb'] is not None)")
    env = {**os.environ, "PYTHONPATH": str(root), "HOME": str(tmp_path)}
    res = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=120)
    assert res.returncode == 0 and res.stdout.split() == ["loaded", "False"], res.stderr[-2000:]


def test_the_console_and_the_bot_name_their_hand():
    """FS1j: compose names the hand of each container (``EREGION_RUNS_WRITER``): a ~/.glorfindel absent there refuses
    the restore by the CLI (eregion_core/restore_queue.py, ``cli_refusal``) — closed by default."""
    assert SERVICES["war-room"]["environment"]["EREGION_RUNS_WRITER"] == "console"
    assert SERVICES["bot"]["environment"]["EREGION_RUNS_WRITER"] == "bot"
    assert "EREGION_RUNS_WRITER" not in (SERVICES["watch"].get("environment") or {})


# CFG5 (#1319): the configuration asked through the queue. FS1f (#1600): the file's mounts no longer follow the flag.
CONFIG_ON = {"EREGION_CONFIG_QUEUE": "1", "EREGION_ACTION_QUEUE": "1"}
CONFIG_OLD = {"EREGION_CONFIG_WATCH_MOUNT": "ro", "EREGION_CONFIG_CONSOLE_MOUNT": "rw"}


def test_the_config_file_is_written_by_the_watch_alone_whatever_the_flag():
    """FS1f: the watch alone writes glorfindel-config.yaml — the console asks the mode through the signed queue and
    mounts the file read-only, the bot too — flag or not (CFG5's flag holds what relaxes, never the mounts). The
    state of the configuration (runs/glorfindel/config/) is the watch's: the console and the bot read it only."""
    target = "/app/glorfindel-config.yaml"
    for env in ({}, CONFIG_ON, {"EREGION_ACTION_QUEUE": "0"}):
        assert {n: _modes(n, env)[target] for n in ("watch", "war-room", "bot")} == {
            "watch": False, "war-room": True, "bot": True}, env
        assert _modes("watch", env)["/app/runs/glorfindel"] is False
        assert _modes("war-room", env)["/app/runs/glorfindel"] is True
        assert _modes("bot", env)["/app/runs/glorfindel/config"] is True
    # the old defaults, set by hand: the watch's still reads as written — host_env.py --check refuses it (FS1f);
    # the console's no longer turns anything (SEC-Ja, V-01): its mount is read-only, fixed
    assert _modes("war-room", CONFIG_OLD)[target] is True and _modes("watch", CONFIG_OLD)[target] is True
    for name in ("watch", "war-room"):
        assert "EREGION_CONFIG_QUEUE" in str(SERVICES[name]["environment"]), name


def test_the_makefile_sets_no_mount_of_the_configuration():
    """FS1f: Make no longer decides the file's mounts (CFG5 inverted them with the flag) — compose's defaults hold,
    the watch rw, the console ro: the only place they are said."""
    assert "EREGION_CONFIG_WATCH_MOUNT" not in MAKEFILE and "EREGION_CONFIG_CONSOLE_MOUNT" not in MAKEFILE
    assert "_compose_flag" not in MAKEFILE and "EREGION_DOTENV" not in MAKEFILE
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert compose.count("${EREGION_CONFIG_WATCH_MOUNT:-rw}") == 1
    # SEC-Ja (V-01): the console's mount names no variable — nothing in the environment turns it writable
    assert "${EREGION_CONFIG_CONSOLE_MOUNT" not in compose


def test_glorfindel_start_reads_the_queue_as_the_shell_exports_it():
    """FSD1, r1: `make glorfindel-start` asks the preflight with ``--exported`` — compose hands the shell's values
    over as they are, a « 0 » with a blank on: the gesture said, never « nothing to say » (M9864 for its reading)."""
    _, recipe = _recipe("glorfindel-start")
    [line] = [ln for ln in recipe if "eregion_core.action_queue preflight" in ln]
    assert "-m eregion_core.action_queue preflight --exported >/dev/null 2>&1 || echo " in line
    assert "make queue-keys" in line and "EREGION_ACTION_QUEUE=0" in line


@needs_make
@pytest.mark.parametrize("flags", [
    {"EREGION_CONFIG_QUEUE": "1", "EREGION_ACTION_QUEUE": "1"},
    {"EREGION_CONFIG_QUEUE": "1", "EREGION_ACTION_QUEUE": "0"},
    {"EREGION_CONFIG_QUEUE": "", "EREGION_ACTION_QUEUE": ""},
])
def test_make_hands_compose_no_mount_whatever_the_flags(tmp_path, flags):
    """FS1f: whatever the flags, make hands compose neither mount — its defaults hold (the watch rw, the console ro).
    The probe rule is a second makefile read after the Makefile (make --eval is refused, MKI2)."""
    env = {**flags, "EREGION_CONFIG_WATCH_MOUNT": "", "EREGION_CONFIG_CONSOLE_MOUNT": ""}
    probe = tmp_path / "probe.mk"
    probe.write_text("cfg5-mounts:\n\t@echo $(EREGION_CONFIG_WATCH_MOUNT)/$(EREGION_CONFIG_CONSOLE_MOUNT)\n")
    res = _make("-f", "Makefile", "-f", str(probe), "cfg5-mounts", extra_env=env)
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip().splitlines()[-1] == "/"


def test_the_injectors_image_never_opens_the_analysis_index():
    """Why Annatar's read-only container mounts neither ~/.eregion/analysis nor ~/.cache/chroma:
    the index needs chromadb, which the injectors' image does not hold (its report goes to
    runs/). Should chromadb enter it, the mounts must come with it."""
    lock = (ROOT / "requirements" / "annatar.txt").read_text(encoding="utf-8")
    assert not re.search(r"(?m)^chromadb==", lock)


# ── DG-b : la demande d'exercice, dans le répertoire propre de la console ─────────────────────
def _home_sources(service: str) -> list[str]:
    return [v.split(":", 1)[0] for v in SERVICES[service]["volumes"] if v.startswith("${HOME}")]


def test_only_the_console_mounts_its_own_directory():
    """A request for Orodruin carries the red side's plan: it lives in ~/.eregion/console/, which
    the console alone mounts. No other service — the watch and the bot above all — mounts
    ~/.eregion whole, nor the console's directory or what is under it (§7, « Glorfindel reste
    aveugle »)."""
    console_dir = "${HOME}/.eregion/console"
    assert console_dir in _home_sources("war-room")
    for name in SERVICES:
        for src in _home_sources(name):
            assert src.rstrip("/") != "${HOME}/.eregion", (name, src)
            assert src.rstrip("/") != "${HOME}", (name, src)
            if name != "war-room":
                assert not src.startswith(console_dir), (name, src)


def test_h0_creates_the_consoles_directory_before_compose_mounts_it():
    """By hand (imladris-start) and by the CD (deploy.sh, its start): created as the
    operator, never by docker as root — the console could not write its requests."""
    # SEC-C: the ssh line ends the recipe's verification on the workstation (published_image.py proven).
    [line] = [ln for ln in MAKEFILE.splitlines() if "deploy.sh" in ln and ln.lstrip("\t @").startswith("$(HOST_SSH) ")]
    assert line.index(".eregion/console/requests") < line.index("deploy.sh")
    deploy = (ROOT / "infra" / "glorfindel-host" / "deploy.sh").read_text(encoding="utf-8")
    start = deploy.split("start() {", 1)[1].split("\n}", 1)[0]   # the function, its own braces aside
    assert start.index(".eregion/console/requests") < start.index("docker compose")


# SEC-Ja (#1986, V-28): a ceiling on each container — its memory and its processes. The floors say the margin over
# what was measured outside any load (docs/operations.md, « Les plafonds des conteneurs »): a ceiling below them
# would kill the watch at its first investigation; the roof keeps each one under the host's memory (4 Go).
_FLOOR_MIB = {"watch": 2048}
_ROOF_MIB = 3072


def _mib(size: str) -> int:
    """compose's size (``512m``, ``2g``) in MiB."""
    m = re.fullmatch(r"(\d+)([mg])", str(size))
    assert m, size
    return int(m.group(1)) * (1024 if m.group(2) == "g" else 1)


def test_each_container_has_its_ceilings():
    """V-28: no service of compose without its memory and its process ceilings — a runaway one (a leak, a fork in a
    loop) no longer takes the host and the watch with it."""
    for name, s in SERVICES.items():
        assert "mem_limit" in s and "pids_limit" in s, name
        assert _FLOOR_MIB.get(name, 512) <= _mib(s["mem_limit"]) <= _ROOF_MIB, (name, s["mem_limit"])
        assert isinstance(s["pids_limit"], int) and 128 <= s["pids_limit"] <= 1024, (name, s["pids_limit"])
    assert SERVICES["watch"]["pids_limit"] >= 512


def test_what_a_service_does_not_write_is_read_only():
    """V-01: beside the watch, a service that mounts ~/.glorfindel writable (the restore executor: its job, its claim,
    the date, its critical cards at the root) still mounts the injectors' heartbeat read-only — the watch alone
    writes it; and the console's configuration is read-only whatever the environment."""
    for name in SERVICES:
        modes = _modes(name)
        if modes.get("/root/.glorfindel") is False and name != "watch":
            assert modes.get("/root/.glorfindel/injectors") is True, name
    assert _modes("restore")["/root/.glorfindel/injectors"] is True
    for env in ({}, CONFIG_OLD, {"EREGION_CONFIG_CONSOLE_MOUNT": "rw"}):
        assert _modes("war-room", env)["/app/glorfindel-config.yaml"] is True, env


def test_the_injectors_directory_is_made_before_the_restore_executor():
    """V-01, review r1 (M5382): the restore executor mounts ~/.glorfindel/injectors apart, read-only — left to docker,
    a missing directory would be made root's, and the watch could no longer write the injectors' heartbeat (V1
    refuses). The workstation's target and Imladris's restore_up make it as the operator, before compose."""
    target = MAKEFILE.split("\nrestore-executor-start:", 1)[1].split("\n\n", 1)[0]
    assert target.index("mkdir -p $(HOME)/.glorfindel $(HOME)/.glorfindel/injectors") < target.index("docker compose")
    deploy = (ROOT / "infra/glorfindel-host/deploy.sh").read_text(encoding="utf-8")
    up = deploy.split("\nrestore_up() {", 1)[1].split("\n}", 1)[0]
    assert up.index('mkdir -p "$HOME/.glorfindel/injectors"') < up.index("docker compose")
