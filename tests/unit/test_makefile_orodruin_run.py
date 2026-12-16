"""ORU1 (#608): `make orodruin-run SCENARIO=<name> [DRY_RUN=1]` — play one scenario on an armed
Orodruin, guarded. Read from the Makefile, like tests/unit/test_makefile_campaign.py: no make, no
ssh, no Azure. Plus the session guard (scripts/orodruin_run.py) refusing a code session.
"""
import importlib.util
import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")

_spec = importlib.util.spec_from_file_location(
    "orodruin_run", ROOT / "scripts" / "orodruin_run.py")
orodruin_run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(orodruin_run)


def _recipe(target: str) -> list[str]:
    lines = MAKEFILE.splitlines()
    start = next(i for i, ln in enumerate(lines)
                 if ln == f"{target}:" or ln.startswith(f"{target}: "))
    recipe = []
    for line in lines[start + 1:]:
        if not line.startswith("\t"):
            break
        recipe.append(line)
    return recipe


def test_orodruin_run_exists_and_is_phony():
    assert re.search(r"^orodruin-run:( orodruin-known)?$", MAKEFILE, re.M), "orodruin-run missing"
    phony = MAKEFILE.split(".PHONY:", 1)[1].split("\n\n", 1)[0]
    assert "orodruin-run" in phony, "orodruin-run not in .PHONY"


def test_orodruin_run_plays_one_scenario_in_the_orodruin_image():
    run = "\n".join(_recipe("orodruin-run"))
    # the scenario is run by annatar in the pinned Orodruin image, over ssh
    assert "$(ORO_RUN) annatar run $(SCENARIO)" in run
    assert "--yes$(ORO_WITHOUT)" in run
    # DRY_RUN=1 adds --dry-run (no cloud call), nothing otherwise
    assert "$(if $(filter 1,$(DRY_RUN)), --dry-run)" in run
    # a live Glorfindel is needed unless WITHOUT_GLORFINDEL (V1) — carried by ORO_WITHOUT
    assert "$(ORO_WITHOUT)" in run


def test_orodruin_run_guards_before_any_ssh():
    recipe = _recipe("orodruin-run")
    ssh_i = next(i for i, ln in enumerate(recipe) if ln.lstrip("\t").startswith("ssh "))
    guard_i = next(i for i, ln in enumerate(recipe) if "scripts/orodruin_run.py --guard-only" in ln)
    scen_i = next(i for i, ln in enumerate(recipe) if "SCENARIO invalide" in ln)
    # the name is validated, then the session guard runs, both before the ssh
    assert scen_i < ssh_i and guard_i < ssh_i, "a check or the guard runs after the ssh"
    assert any("SCENARIO=<nom de scénario> requis" in ln for ln in recipe[:ssh_i])
    assert any('DRY_RUN invalide' in ln for ln in recipe[:ssh_i])


def test_orodruin_run_has_its_help_line():
    help_ = "\n".join(_recipe("help"))
    assert "make orodruin-run" in help_


def test_guard_refuses_a_code_session(monkeypatch):
    monkeypatch.setenv("EREGION_AGENT_SESSION", "1")
    assert orodruin_run.main(["--guard-only"]) == 1


def test_guard_passes_an_operator_shell(monkeypatch, tmp_path, capsys):
    # not a code session, not a lot's worktree: the guard lets it through (0), says nothing.
    # (``here`` and the cwd are forced to a clean path so this passes from a worktree too.)
    monkeypatch.delenv("EREGION_AGENT_SESSION", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(orodruin_run.bs, "REPO", tmp_path)
    assert orodruin_run.main(["--guard-only"]) == 0
    assert capsys.readouterr().err == ""


# --- V31 (#889) : le détonateur ne reçoit qu'un fichier filtré d'orodruin.env ----------------

def _make_var(name: str) -> str:
    """The raw value of ``name = …`` in the Makefile (one line)."""
    m = re.search(rf"^{re.escape(name)}\s*=\s*(.*)$", MAKEFILE, re.M)
    assert m, f"{name} missing from the Makefile"
    return m.group(1)


def _expand(value: str) -> str:
    """Expand the ``$(ORO_DETONATOR_*)``, ``$(ORO_IPC_*)`` and ``$(ORO_DIRS)`` references
    recursively, then ``$$`` → ``$`` (the shell)."""
    for _ in range(10):
        new = re.sub(r"\$\((ORO_DETONATOR_[A-Z_]+|ORO_IPC_[A-Z_]+|ORO_DIRS)\)",
                     lambda m: _make_var(m.group(1)), value)
        if new == value:
            break
        value = new
    assert not re.search(r"(?<!\$)\$\(", value), f"unexpanded make reference left: {value}"
    return value.replace("$$", "$")


# Every name an orodruin.env carries (infra/orodruin/orodruin.env.example), plus the dedicated
# tenant's (TEN2) and a few an operator might add: the filter keeps only what the detonator reads.
_EXAMPLE = (ROOT / "infra" / "orodruin" / "orodruin.env.example").read_text(encoding="utf-8")
_ENV_NAMES = sorted({ln.split("=", 1)[0] for ln in _EXAMPLE.splitlines()
                     if "=" in ln and not ln.lstrip().startswith("#")}
                    | {"EREGION_STRATUS_DIR_TENANT", "EREGION_STRATUS_DIR_CLIENT_ID",
                       "EREGION_STRATUS_DIR_CLIENT_SECRET", "ARM_TENANT_ID", "AZURE_CLIENT_ID",
                       "OPENAI_API_KEY", "EREGION_DISCORD_WEBHOOK", "EREGION_STRATUS_BINARY"})
_SECRETS = {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "EREGION_WATCH_KEY", "EREGION_EXERCISE_CHANNEL",
            "EREGION_WATCH_CHANNEL", "EREGION_DISCORD_WEBHOOK", "AZURE_SUBSCRIPTION_ID"}


def _shell_env(tmp_path) -> dict[str, str]:
    return {"HOME": str(tmp_path), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}


def _run_envfile(tmp_path, var: str) -> dict[str, str]:
    assert "ANTHROPIC_API_KEY" in _ENV_NAMES  # the example still carries the model key
    (tmp_path / "orodruin.env").write_text(
        "".join(f"{n}=value-of-{n}\n" for n in _ENV_NAMES) + "# ANTHROPIC_API_KEY=commented\n",
        encoding="utf-8")
    script = _expand(_make_var(var)).rstrip()
    assert script.endswith("&&")
    subprocess.run(["sh", "-c", script[:-2]], cwd=tmp_path, env=_shell_env(tmp_path), check=True)
    out = tmp_path / ".eregion-detonator" / "detonator.env"
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert stat.S_IMODE(out.parent.stat().st_mode) == 0o700
    return dict(ln.split("=", 1) for ln in out.read_text(encoding="utf-8").splitlines())


def test_detonator_envfile_never_carries_the_model_key(tmp_path):
    # control plane: the tenant, the dedicated subscription and Stratus's client id, the layout
    kept = _run_envfile(tmp_path, "ORO_DETONATOR_ENVFILE")
    assert not _SECRETS & set(kept), f"a secret reaches the detonator: {_SECRETS & set(kept)}"
    assert set(kept) <= set(_expand(_make_var("ORO_DETONATOR_NAMES")).split("|"))
    assert {"EREGION_STRATUS_SUBSCRIPTION", "EREGION_STRATUS_CLIENT_ID",
            "EREGION_TENANT_ID", "EREGION_STRATUS_BINARY"} <= set(kept)
    assert kept["EREGION_STRATUS_SUBSCRIPTION"] == "value-of-EREGION_STRATUS_SUBSCRIPTION"


def test_detonator_dir_envfile_never_carries_the_model_key(tmp_path):
    kept = _run_envfile(tmp_path, "ORO_DETONATOR_ENVFILE_DIR")
    assert not _SECRETS & set(kept), f"a secret reaches the detonator: {_SECRETS & set(kept)}"
    assert set(kept) <= set(_expand(_make_var("ORO_DETONATOR_DIR_NAMES")).split("|"))
    assert {"EREGION_STRATUS_DIR_TENANT", "EREGION_STRATUS_DIR_CLIENT_ID"} <= set(kept)
    # a directory run gets neither the bench subscription nor Stratus's control-plane one
    assert "EREGION_STRATUS_SUBSCRIPTION" not in kept


def test_detonator_envfile_stops_on_a_missing_orodruin_env(tmp_path):
    script = _expand(_make_var("ORO_DETONATOR_ENVFILE")).rstrip()[:-2] + " && echo started"
    proc = subprocess.run(["sh", "-c", script], cwd=tmp_path, env=_shell_env(tmp_path),
                          capture_output=True, text=True)
    assert proc.returncode != 0 and "started" not in proc.stdout


def test_detonators_never_get_the_whole_orodruin_env():
    for var in ("ORO_RUN_DETONATOR", "ORO_RUN_DETONATOR_DIR"):
        value = _make_var(var)
        assert "--env-file orodruin.env" not in value, f"{var} hands all of orodruin.env"
        assert "--env-file $(ORO_DETONATOR_ENV)" in value
    # IPC1: written after the guard of ~/runs, never before it (a guard that stops writes nothing)
    assert _make_var("ORO_RUN_DETONATOR").startswith("$(ORO_DIRS) $(ORO_DETONATOR_ENVFILE) docker run ")
    assert _make_var("ORO_RUN_DETONATOR_DIR").startswith("$(ORO_DIRS) $(ORO_DETONATOR_ENVFILE_DIR) docker run ")
    # the derived file lives outside ~/runs, which the other containers mount read-write
    assert "/runs" not in _expand(_make_var("ORO_DETONATOR_ENV"))


# The filtered file is removed as soon as docker has read it (V31 review): the detonator starts with
# -d, so `docker run` has read --env-file when it returns. On success as on failure — on the
# directory path it may hold the dedicated tenant's client secret.

@pytest.mark.parametrize("var", ["ORO_DETONATOR_ENVFILE", "ORO_DETONATOR_ENVFILE_DIR"])
@pytest.mark.parametrize("detonator_rc", [0, 1])
def test_the_filtered_file_is_removed_once_docker_has_read_it(tmp_path, var, detonator_rc):
    (tmp_path / "orodruin.env").write_text(
        "EREGION_STRATUS_DIR_CLIENT_SECRET=value-of-the-secret\nEREGION_TENANT_ID=t\n", encoding="utf-8")
    out = tmp_path / ".eregion-detonator" / "detonator.env"
    # `docker run --env-file … -d` stands here as a command that reads the file, then returns its rc
    docker = f'cat "{out}" > "{tmp_path}/read" && exit {detonator_rc}'
    script = (f"{_expand(_make_var(var))} sh -c '{docker}'; "
              f"{_expand(_make_var('ORO_DETONATOR_ENV_DROP'))} echo engine")
    proc = subprocess.run(["sh", "-c", script], cwd=tmp_path, env=_shell_env(tmp_path),
                          capture_output=True, text=True)
    assert "EREGION_TENANT_ID=t" in (tmp_path / "read").read_text(encoding="utf-8")   # docker read it
    assert not out.exists(), "the filtered file outlives the detonator's start"
    if detonator_rc:
        assert proc.returncode == detonator_rc and "engine" not in proc.stdout   # the run stops
    else:
        assert proc.returncode == 0 and "engine" in proc.stdout


@pytest.mark.parametrize("target, detonator", [("orodruin-stratus", "ORO_RUN_DETONATOR"),
                                               ("orodruin-stratus-dir", "ORO_RUN_DETONATOR_DIR")])
def test_both_stratus_recipes_drop_the_file_right_after_the_detonator(target, detonator):
    recipe = "\n".join(_recipe(target))
    assert (f"$({detonator}) python -m annatar.executors.stratus_detonator $(ORO_IPC_MOUNT) "
            "$(SCENARIO); $(ORO_DETONATOR_ENV_DROP) {") in recipe


# IPC1 (#1981, inherited from V31): the guard of ~/runs (ORO_DIRS) stops a run with exit 1 before
# ORO_DETONATOR_ENV_DROP: the filtered file is written after it, so a guard that stops leaves none.

def _before_docker(var: str) -> str:
    """What runs on the host before the detonator's ``docker run``, expanded for the shell."""
    head, sep, _ = _make_var(var).partition(" docker run ")
    assert sep, f"{var} launches no docker run"
    return _expand(head)


@pytest.mark.parametrize("var", ["ORO_RUN_DETONATOR", "ORO_RUN_DETONATOR_DIR"])
def test_a_dirs_guard_that_stops_leaves_no_filtered_file(tmp_path, var):
    (tmp_path / "orodruin.env").write_text(
        "EREGION_STRATUS_DIR_CLIENT_SECRET=value-of-the-secret\nEREGION_TENANT_ID=t\n", encoding="utf-8")
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "annatar").symlink_to(tmp_path / "elsewhere")   # SEC18: the guard stops
    proc = subprocess.run(["sh", "-c", f"{_before_docker(var)} echo started"], cwd=tmp_path,
                          env=_shell_env(tmp_path), capture_output=True, text=True)
    assert proc.returncode == 1 and "started" not in proc.stdout
    assert "SEC18" in proc.stderr
    assert not (tmp_path / ".eregion-detonator" / "detonator.env").exists(), "the guard left the file"


@pytest.mark.parametrize("var", ["ORO_RUN_DETONATOR", "ORO_RUN_DETONATOR_DIR"])
def test_a_dirs_guard_that_passes_writes_the_filtered_file(tmp_path, var):
    (tmp_path / "orodruin.env").write_text("EREGION_TENANT_ID=t\n", encoding="utf-8")
    proc = subprocess.run(["sh", "-c", f"{_before_docker(var)} echo started"], cwd=tmp_path,
                          env=_shell_env(tmp_path), capture_output=True, text=True)
    assert proc.returncode == 0 and "started" in proc.stdout
    assert (tmp_path / ".eregion-detonator" / "detonator.env").read_text(encoding="utf-8") == "EREGION_TENANT_ID=t\n"


# --- IPC1 (#1981) : la boîte du run, hors de ~/runs, montée dans ce run seul ----------------------

_IPC_BOX = _expand(_make_var("ORO_IPC_BOX")).rstrip()


def _in_box(tmp_path, command: str) -> subprocess.CompletedProcess:
    """ORO_IPC_BOX, then ``command`` with the box in ``$ipc``, as the remote shell runs them."""
    assert _IPC_BOX.endswith("&&")
    return subprocess.run(["sh", "-c", f"{_IPC_BOX} {command}"], cwd=tmp_path,
                          env=_shell_env(tmp_path), capture_output=True, text=True)


def test_the_box_lives_outside_runs():
    root = _expand(_make_var("ORO_IPC_ROOT"))
    assert root == "$HOME/.eregion-ipc"
    assert "/runs" not in root and "/runs" not in _IPC_BOX
    assert _make_var("ORO_IPC_HOST") == "$$ipc"
    assert "stratus-ipc" not in _make_var("ORO_IPC_ROOT")
    assert "runs/orodruin/stratus-ipc" not in MAKEFILE


def test_the_box_is_a_new_private_directory_for_each_run(tmp_path):
    proc = _in_box(tmp_path, 'echo "$ipc" > where; stat -c %a "$ipc" > mode; ls -A "$ipc" > content; exit 0')
    assert proc.returncode == 0, proc.stderr
    box = Path((tmp_path / "where").read_text(encoding="utf-8").strip())
    assert box.parent == tmp_path / ".eregion-ipc" and box.name.startswith("run.")
    assert (tmp_path / "mode").read_text(encoding="utf-8").strip() == "700"
    assert (tmp_path / "content").read_text(encoding="utf-8") == ""          # empty when the run starts
    assert stat.S_IMODE((tmp_path / ".eregion-ipc").stat().st_mode) == 0o700
    assert not box.exists(), "the box outlives its run"
    again = _in_box(tmp_path, 'echo "$ipc" > where2')
    assert again.returncode == 0
    assert (tmp_path / "where2").read_text(encoding="utf-8").strip() != str(box)   # one box per run


@pytest.mark.parametrize("rc", [0, 7])
def test_the_box_is_removed_and_its_journal_shown_whatever_the_run_returns(tmp_path, rc):
    proc = _in_box(tmp_path, f'echo "$ipc" > where; printf "a line \\033[31m\\n" > "$ipc/detonator.log"; '
                             f'echo request > "$ipc/request.json"; exit {rc}')
    assert proc.returncode == rc
    assert not Path((tmp_path / "where").read_text(encoding="utf-8").strip()).exists()
    assert "a line ^[[31m" in proc.stdout            # shown, its control characters made visible
    assert "\033" not in proc.stdout


@pytest.mark.parametrize("what", ["link", "file"])
def test_the_box_root_that_is_not_a_directory_stops_the_run(tmp_path, what):
    root = tmp_path / ".eregion-ipc"
    if what == "link":
        (tmp_path / "elsewhere").mkdir()
        root.symlink_to(tmp_path / "elsewhere")
    else:
        root.write_text("", encoding="utf-8")
    proc = _in_box(tmp_path, "echo started")
    assert proc.returncode == 1 and "started" not in proc.stdout and "SEC18" in proc.stderr
    if what == "link":
        assert list((tmp_path / "elsewhere").iterdir()) == []      # nothing made through the link


def test_a_step_that_failed_before_the_box_keeps_its_code_and_never_reads_as_sec18(tmp_path):
    # the orodruin-stratus recipe reads « fetch && $(ORO_IPC_BOX) … » : a failed fetch must keep its
    # code, never be taken for a SEC18 fault of the box's root (review of IPC1)
    proc = subprocess.run(["sh", "-c", f"(exit 5) && {_IPC_BOX} echo started"], cwd=tmp_path,
                          env=_shell_env(tmp_path), capture_output=True, text=True)
    assert proc.returncode == 5 and "started" not in proc.stdout
    assert "SEC18" not in proc.stderr
    assert not (tmp_path / ".eregion-ipc").exists()

def test_the_box_is_mounted_in_the_engine_and_the_detonator_alone():
    holders = sorted(m.group(1) for m in re.finditer(r"^([A-Z_]+)\s*=.*\$\(ORO_IPC_HOST\)", MAKEFILE, re.M))
    assert holders == ["ORO_RUN_DETONATOR", "ORO_RUN_DETONATOR_DIR", "ORO_RUN_ENGINE", "ORO_RUN_ENGINE_DIR"]
    for var in holders:
        assert "-v $(ORO_IPC_HOST):$(ORO_IPC_MOUNT) " in _make_var(var)
    recipes = [ln for ln in MAKEFILE.splitlines() if "$(ORO_IPC_HOST)" in ln and not ln.startswith("ORO_")]
    assert recipes == [], recipes


@pytest.mark.parametrize("target, detonator, engine", [
    ("orodruin-stratus", "ORO_RUN_DETONATOR", "ORO_RUN_ENGINE"),
    ("orodruin-stratus-dir", "ORO_RUN_DETONATOR_DIR", "ORO_RUN_ENGINE_DIR")])
def test_both_stratus_recipes_make_the_box_before_the_detonator(target, detonator, engine):
    recipe = "\n".join(_recipe(target))
    assert f"$(ORO_IPC_BOX) $({detonator}) python -m annatar.executors.stratus_detonator" in recipe
    assert recipe.index("$(ORO_IPC_BOX)") < recipe.index(f"$({engine}) ")
    assert recipe.count("$(ORO_IPC_BOX)") == 1


def test_only_the_stratus_recipes_make_a_box():
    users = [ln.strip()[:60] for ln in MAKEFILE.splitlines() if "$(ORO_IPC_BOX)" in ln]
    assert len(users) == 2, users
