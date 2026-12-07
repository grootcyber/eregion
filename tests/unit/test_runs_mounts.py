"""SEC18 (N-05, #455): who mounts which directory of runs/ — the compose file, the Makefile's docker
runs (the workstation and Orodruin), H0's deployment — and what the readers make of a file out of
its writer's place.

The oracle is written here: each directory of runs/ has its writers (OWNERS), the services that may
mount it read-write; every other mount of it is read-only; no service mounts runs/ whole (the one
migration of the former layout aside, run once at a deployment); an injector mounts neither the
watch's directory nor the console's, not even read-only. Then the readers: the watch, the console
never read an injector's signal put in another writer's directory, and say it. No container
starts, nothing reaches Azure.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pytest
import yaml

from eregion_core import runs_layout

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
DEPLOY = (ROOT / "infra" / "glorfindel-host" / "deploy.sh").read_text(encoding="utf-8")

# The writers of each directory: compose services, and the Makefile's docker runs by their variable.
OWNERS = {
    "glorfindel": {"watch", "GLORFINDEL_VOLS"},
    # FS1c: the bot no longer — its gestures go to runs/bot, its own.
    "console": {"war-room", "GLORFINDEL_VOLS"},
    "annatar": {"annatar", "ANNATAR_VOLS", "ORO_RUN", "ORO_RUN_REQUEST"},
    "gothmog": {"gothmog", "ORO_RUN_GOTHMOG", "ORO_RUN_REQUEST"},
    # One run at a time on the injectors' host (R-10): its lock and its journal are every
    # injector's there — the one directory of several writers, all of them red.
    "orodruin": {"annatar", "gothmog", "ANNATAR_VOLS", "ORO_RUN", "ORO_RUN_GOTHMOG", "ORO_RUN_CONTRACT",
                 "ORO_RUN_REQUEST"},
    # The local channel of verdicts: the watch writes it, the red reads it, read-only.
    "verdicts": {"watch", "GLORFINDEL_VOLS"},
    # FS1b: the bot's requests of the action queue — a writer of its own.
    "bot": {"bot"},
    # FS1g: the restore executor's receipts and its status — a writer of its own.
    "restore": {"restore"},
    # IR1ci: the identity executor's receipts and its status — a writer of its own.
    "identity": {"identity"},
}
RED = {"annatar", "gothmog", "ANNATAR_VOLS", "ORO_RUN", "ORO_RUN_GOTHMOG", "ORO_RUN_CONTRACT", "ORO_RUN_REQUEST"}
# The Makefile's docker runs that mount runs/, by variable. ORO_MIGRATE mounts it whole, once.
MAKE_RUNS = ("ANNATAR_VOLS", "GLORFINDEL_VOLS", "ORO_RUN", "ORO_RUN_GOTHMOG", "ORO_RUN_CONTRACT",
             "ORO_RUN_REQUEST")
_MOUNT = re.compile(r"(?P<src>\S*runs\}?(?:/(?P<sw>[a-z]+)(?P<ssub>/[a-z]+)?)?):(?P<dst>/app/runs(?:/(?P<dw>[a-z]+)(?P<dsub>/[a-z]+)?)?)(?P<ro>:ro)?$")


def _variable(name: str) -> str:
    """A Makefile variable's text (its continuation lines joined), ``$(call ORO_MOUNT,x)``
    expanded as make would."""
    m = re.search(rf"^{name}\s*:?=(.*?)(?<!\\)$", MAKEFILE, re.M | re.S)
    assert m, name
    text = m.group(1).replace("\\\n", " ")
    return re.sub(r"\$\(call ORO_MOUNT,(\w+)\)", r"-v $$HOME/runs/\1:/app/runs/\1", text)


def _mounts() -> dict[str, list[tuple[str, str, bool]]]:
    """Every mount of runs/ by who mounts it: (source's writer or "" for runs/ whole, target's,
    read-only)."""
    out: dict[str, list] = {}
    for name, s in COMPOSE.items():
        out[name] = [_parse(v) for v in s.get("volumes") or [] if "/app/runs" in v]
    for name in MAKE_RUNS:
        text = _variable(name)
        out[name] = [_parse(v) for v in re.findall(r"-v (\S+)", text) if "/app/runs" in v]
    return out


def _parse(volume: str) -> tuple[str, str, bool]:
    m = _MOUNT.search(volume)
    assert m, volume
    assert (m["ssub"] or "") == (m["dsub"] or ""), volume
    return m["sw"] or "", m["dw"] or "", bool(m["ro"])


def _subdirs() -> dict[str, list[tuple[str, str, bool]]]:
    """FS1b: the mounts of a subdirectory of a writer's — (writer, its subdirectory, read-only)."""
    out: dict[str, list] = {}
    for name, s in COMPOSE.items():
        for v in s.get("volumes") or []:
            m = _MOUNT.search(v) if "/app/runs" in v else None
            if m and m["ssub"]:
                out.setdefault(name, []).append((m["sw"], m["ssub"], bool(m["ro"])))
    return out


def test_no_service_mounts_runs_whole():
    """M3222, M3223: never runs/ entire — each its directories, by name."""
    for who, mounts in _mounts().items():
        assert mounts, who
        for src, dst, _ in mounts:
            assert src and src == dst and src in runs_layout.WRITERS, (who, src, dst)


def test_the_bot_mounts_the_watchs_receipts_only_read_only():
    """FS1b: of the watch's directory, the bot mounts runs/glorfindel/queue — its receipts and its
    status — read-only, and (SEC2b) its `network/`, the client's network the CLI it runs reads before a
    block, read-only too; nothing else; the watch mounts the bot's requests read-only; no other
    service mounts a subdirectory — but the restore executor (FS1g), the console's and the bot's
    restore requests, read-only, and nothing else of their directories; and the identity executor
    (IR1ci), the console's identity requests, read-only, and nothing else of the console's."""
    assert _subdirs() == {"bot": [("glorfindel", "/queue", True), ("glorfindel", "/network", True),
                                  ("glorfindel", "/config", True)],   # CFG5: the configuration's state, read-only
                          "restore": [("console", "/restore", True), ("bot", "/restore", True)],
                          "identity": [("console", "/identity", True)]}
    assert ("bot", True) in {(w, ro) for w, _, ro in _mounts()["watch"]}
    assert "${EREGION_RUNS:-./runs}/bot:/app/runs/bot" in COMPOSE["bot"]["volumes"]


def test_the_consoles_and_the_bots_own_files_lie_in_their_directory_of_runs():
    """FS1i (#1770): what the console and the bot wrote of their own under ~/.glorfindel — the restores the console
    follows; the bot's beat, what it posted, its threads — lies in their directory of runs/ (``state/``, a
    subdirectory of theirs, never a stray), which they mount read-write and the others read-only: the watch
    reads the bot's beat and what it posted there. Read in a fresh interpreter: the module's own paths, never the
    conftest's redirections."""
    import subprocess
    import sys
    assert runs_layout.belongs("console", "state", True) and runs_layout.belongs("bot", "state", True)
    made = [line for line in (ROOT / "Makefile").read_text().splitlines() if line.lstrip().startswith("mkdir -p runs/")]
    assert len(made) == 1 and {"runs/console/state", "runs/bot/state"} <= set(made[0].rstrip("; \\").split()), \
        "made by the operator, before docker would make them as root"
    code = ("import glorfindel.bot as b, glorfindel.bot_beat as h, glorfindel.vm_notices as v, eregion_console.api as a;"
            "print('\\n'.join(map(str, [h._STORE, h.STATE_DIR, v._BOT_CARDS_POSTED, v._BOT_NOTICES_POSTED,"
            " a._RESTORE_TRACKING, a._RESTORE_FAILURES] + [getattr(b, n) for n in dir(b) if n.endswith('_STORE')])))")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True,
                         timeout=120).stdout.split()
    assert len(out) == 6 + 7, out
    bot_files = [Path(p) for i, p in enumerate(out) if i not in (4, 5)]
    assert all(p.parent == Path("runs/bot/state") or p == Path("runs/bot/state") for p in bot_files), out
    assert [Path(p).parent for p in out[4:6]] == [Path("runs/console/state")] * 2, out
    assert {Path(p).name for p in out[6:]} == {Path(p).name for p in ("bot_posted.json", "bot_threads.json",
            "bot_messages.json", "bot_synced.json", "bot_weekly.json", "bot_notices_posted.json",
            "bot_drill_posted.json")}


def test_a_writers_directory_is_mounted_read_write_by_its_writers_only():
    """M3221: the watch mounts the injectors' read-only; each service writes its own."""
    for who, mounts in _mounts().items():
        for writer, _, ro in mounts:
            if not ro:
                assert who in OWNERS[writer], f"{who} mounts runs/{writer} read-write"


def test_the_red_never_mounts_the_watchs_directory_nor_the_consoles():
    """M3220, M3224: neither read-write nor read-only — the watch's reasoning and the operator's
    gestures are not the red's to read; its detection comes through the return channel, or the
    local channel of verdicts, read-only: the one directory of the blue it sees (M3320)."""
    for who in RED:
        writers = {w for w, _, _ in _mounts()[who]}
        assert not writers & {"glorfindel", "console"}, (who, writers)
        assert all(ro for w, _, ro in _mounts()[who] if w == "verdicts"), who


def test_each_service_mounts_what_it_writes_and_reads():
    want = {"watch": {("glorfindel", False), ("annatar", True), ("gothmog", True), ("console", True),
                      ("verdicts", False), ("bot", True),
                      ("identity", True),    # IR1d: identity's receipts, read-only (entra_receipts.py)
                      ("restore", True)},    # TOT1, AL1: the restore executor's receipts, read-only (own_restore.py)
            "war-room": {("console", False), ("glorfindel", True), ("annatar", True), ("gothmog", True),
                         ("bot", True), ("restore", True), ("identity", True)},   # IR1ce: its receipts
            "bot": {("annatar", True), ("bot", False), ("glorfindel", True), ("restore", True)},
            # FS1g: the restore executor — its own receipts, the services' restore requests read-only.
            "restore": {("console", True), ("bot", True), ("restore", False)},
            # IR1ci: the identity executor — its own receipts, the console's identity requests read-only.
            "identity": {("console", True), ("identity", False)},
            "annatar": {("annatar", False), ("orodruin", False), ("verdicts", True)},
            "gothmog": {("gothmog", False), ("orodruin", False), ("verdicts", True)},
            "ANNATAR_VOLS": {("annatar", False), ("orodruin", False), ("verdicts", True)},
            "ORO_RUN": {("annatar", False), ("orodruin", False)},
            "ORO_RUN_GOTHMOG": {("gothmog", False), ("orodruin", False)},
            "ORO_RUN_CONTRACT": {("orodruin", False)},
            "ORO_RUN_REQUEST": {("annatar", False), ("gothmog", False), ("orodruin", False)}}
    got = {who: {(w, ro) for w, _, ro in mounts} for who, mounts in _mounts().items()}
    for who, mounts in want.items():
        assert got[who] == mounts, who


def test_the_watch_reads_the_restore_executors_receipts_read_only():
    """TOT1 (#685), AL1: the watch believes the executor's writes in the Activity Log only on the VM a receipt of
    its says approved — those receipts are runs/restore, mounted at the very path own_restore reads, read-only;
    without it, each of the executor's writes would be a critical card once deployed."""
    from eregion_core import restore_queue as rq
    assert "${EREGION_RUNS:-./runs}/restore:/app/runs/restore:ro" in COMPOSE["watch"]["volumes"]
    # Read from the image's working directory, /app (glorfindel/Dockerfile): runs/restore, the mount's target.
    assert rq.receipts_dir() == Path("runs/restore")
    assert "WORKDIR /app\n" in (ROOT / "glorfindel" / "Dockerfile").read_text(encoding="utf-8")


def _sees_restore_requests(service: dict, writer: str) -> tuple[bool, bool] | None:
    """TOT1c: whether a compose service sees runs/<writer>/restore — (seen, read-only) — or None: a mount of
    the writer's directory whole, or of its restore/, unless an empty tmpfs masks that very target."""
    masked = {str(t).split(":", 1)[0] for t in service.get("tmpfs") or []}
    for v in service.get("volumes") or []:
        m = _MOUNT.search(v) if "/app/runs" in v else None
        if m and m["sw"] == writer and (m["ssub"] or "/restore") == "/restore":
            if f"/app/runs/{writer}/restore" in masked:
                return None
            return True, bool(m["ro"])
    return None


@pytest.mark.parametrize("writer", ["console", "bot"])
def test_a_restore_request_is_read_by_its_writer_and_the_executor_only(writer):
    """TOT1c (M1871, M1872): a restore request carries the operator's one-time code until the executor uses it —
    of the compose services, only its writer sees it (read-write) and the restore executor (read-only); the
    watch, and the console for the bot's, mount the writer's directory whole and mask its restore/ with an empty
    tmpfs. ``${EREGION_RUNS:-./runs}`` included: the YAML read as it is, every service."""
    seen = {name: _sees_restore_requests(s, writer) for name, s in COMPOSE.items()}
    writers = {"console": "war-room", "bot": "bot"}
    assert {n: s for n, s in seen.items() if s} == {writers[writer]: (True, False), "restore": (True, True)}
    # The watch reads the rest of the writer's directory (its queue, its gestures), the mask aside.
    assert (writer, True) in {(w, ro) for w, _, ro in _mounts()["watch"]}
    # The watch by hand (the workstation's): the console's restore requests masked the same way.
    assert "--tmpfs /app/runs/console/restore:mode=0500" in _variable("DOCKER_GLORFINDEL_WATCH")


def test_the_masked_restore_directories_are_made_before_compose():
    """TOT1c (M1873): an empty tmpfs on a read-only mount needs its point there — docker cannot make it, and the
    watch would not start. The workstation (RUNS_DIRS, before each compose up of the watch or the console), a
    team and Imladris make runs/console/restore and runs/bot/restore first, as the operator, never through a
    link."""
    runs = _variable("RUNS_DIRS")
    assert "runs/console/restore runs/bot/restore" in runs.split("mkdir -p runs/glorfindel/queue", 1)[1]
    for target in ("glorfindel-start", "glorfindel-restart", "glorfindel-dev", "glorfindel-ui"):
        body = MAKEFILE.split(f"\n{target}:", 1)[1].split("\n\n", 1)[0]
        assert body.index("$(RUNS_DIRS)") < body.index("docker compose up"), target
    team = MAKEFILE.split("\nteam-start:", 1)[1].split("\n\n", 1)[0]
    made = team.index('mkdir -p "$(TEAM_DIR)/runs/console/restore" "$(TEAM_DIR)/runs/bot/restore"')
    assert team.index('test ! -L "$$d"', team.index("TOT1c")) < made < team.index("up -d watch war-room")
    start = DEPLOY.split("\nstart() {", 1)[1].split("\n}", 1)[0]
    made = start.index("mkdir -p runs/console/restore runs/bot/restore")
    assert start.index('[ ! -L "$d" ] || die "$d is a link: nothing started (TOT1c)"') < made
    assert made < start.index("docker compose --profile bot up")
    # Review r1: Imladris's CD runs the deploy.sh it installed, not the release's — the points come from the
    # release's tree too: the migration (runs_layout.MASKED, tests/unit/test_runs_layout.py) makes every point
    # compose masks under runs/, and deploy.sh's start runs it from that tree before compose — since SEC18.
    masked = {str(t).split(":", 1)[0] for s in COMPOSE.values() for t in s.get("tmpfs") or []
              if str(t).startswith("/app/runs/")}
    assert masked == {f"/app/runs/{w}/{sub}" for w, sub in runs_layout.MASKED}
    migrate = start.index("python3 -m eregion_core.runs_layout migrate runs")
    assert start.index("if [ -f eregion_core/runs_layout.py ]") < migrate < start.index("docker compose --profile bot up")


def test_the_only_whole_mount_is_the_migration_at_a_deployment():
    """The migration of the former layout mounts ~/runs whole, once: at the deployment of the
    injectors' image (orodruin-push, orodruin-push-dev), nowhere else."""
    assert "-v $$HOME/runs:/app/runs " in _variable("ORO_MIGRATE")
    assert "python -m eregion_core.runs_layout migrate /app/runs" in _variable("ORO_MIGRATE")
    users = [ln for ln in MAKEFILE.splitlines() if "$(ORO_MIGRATE)" in ln]
    assert len(users) == 2
    targets = [t for t in ("orodruin-push:", "orodruin-push-dev:")]
    for target in targets:
        body = MAKEFILE.split(f"\n{target}", 1)[1].split("\n\n", 1)[0]
        assert "$(ORO_MIGRATE)" in body, target
    assert not re.search(r"-v \$\(PWD\)/runs:/app/runs|\$\{EREGION_RUNS:-\./runs\}:/app/runs", MAKEFILE)


def test_each_writers_directory_is_made_before_a_container_mounts_it():
    """Left to docker, a missing directory is made by root: the service (not root) could not
    write it. The workstation, a team, Orodruin, H0 make them first, as the operator."""
    assert "runs-migrate" in MAKEFILE.split("\nglorfindel-start:", 1)[1].split("\n", 1)[0]
    for w in runs_layout.WRITERS:
        assert f"runs/{w}" in _variable("RUNS_DIRS")
    assert "$(RUNS_DIRS) &&" in _variable("DOCKER_ANNATAR") and "$(RUNS_DIRS) &&" in _variable("DOCKER_GLORFINDEL")
    oro = _variable("ORO_DIRS")
    assert all(f"$$HOME/runs/{w}" in oro for w in ("annatar", "gothmog", "orodruin"))
    # No watch on Orodruin: no local channel of verdicts there — the storage channel carries them.
    assert "verdicts" not in oro and _variable("ORO_MIGRATE").rstrip().endswith("--orodruin")
    for name in ("ORO_RUN", "ORO_RUN_GOTHMOG", "ORO_RUN_CONTRACT", "ORO_RUN_REQUEST"):
        assert "verdicts" not in _variable(name), name
    for name in ("ORO_RUN", "ORO_RUN_GOTHMOG", "ORO_RUN_CONTRACT", "ORO_RUN_REQUEST"):
        assert _variable(name).strip().startswith("$(ORO_DIRS) docker run"), name
    team = MAKEFILE.split("\nteam-start:", 1)[1].split("\n\n", 1)[0]
    assert 'runs_layout migrate "$(TEAM_DIR)/runs"' in team
    # M3343: a team's services stopped first when its former layout holds something
    stop = team.index('runs_layout pending "$(TEAM_DIR)/runs"')
    assert stop < team.index("stop watch war-room bot") < team.index('runs_layout migrate "$(TEAM_DIR)/runs"')


def test_h0_moves_the_former_layout_before_it_starts_the_services():
    """M3239: on H0, deploy.sh's start migrates runs/ on the host, then starts compose — and a
    reference from before SEC18 (no runs_layout) is started as it was."""
    start = DEPLOY.split("\nstart() {", 1)[1].split("\n}", 1)[0]
    migrate = start.index("python3 -m eregion_core.runs_layout migrate runs")
    assert migrate < start.index("docker compose --profile bot up")
    assert "if [ -f eregion_core/runs_layout.py ]" in start and "|| die" in start


def test_the_orodruin_module_mounts_nothing_of_runs():
    """The module of Orodruin makes ~/runs at the VM's first boot; its directories are made by
    the Makefile's docker runs and the migration — its custom_data unchanged (changing it would
    replace the VM)."""
    tf = (ROOT / "infra" / "orodruin" / "main.tf").read_text(encoding="utf-8")
    assert "/app/runs" not in tf
    assert "mkdir -p /home/${var.admin_username}/runs /home/${var.admin_username}/.annatar" in tf


# ── What the readers make of a file out of its place ─────────────────────────────────────

def test_the_watch_never_reads_a_signal_out_of_annatars_directory_and_says_it(tmp_path, monkeypatch):
    """M3225, M3226: an attack_started put in the console's directory and one flat in runs/ (the
    former layout) never reach the watch's decision; each is said once; Annatar's own does."""
    from tests.unit.test_signal_origin import _line, _run_watch

    t0 = time.time() - 60
    stray = json.dumps(_line("attack_started", signal_id="stray", raw_signal={"attack_time": t0})) + "\n"

    def prepare(signals: Path) -> None:
        (signals.parent / "console").mkdir()
        (signals.parent / "console" / "c_signals.jsonl").write_text(stray)
        (signals.parent / "flat_signals.jsonl").write_text(stray)

    responded, polled, out = _run_watch(tmp_path, monkeypatch, [_line("attack_started", raw_signal={"attack_time": t0})],
                                        expect=1, prepare=prepare)
    assert len(polled) == 1 and [d["event"] for d in responded] == ["detection"], out
    squash = "".join(out.split())             # the terminal's width aside
    assert squash.count("console/c_signals.jsonl:notafileofconsole") == 1, out
    assert squash.count("flat_signals.jsonl:theformerlayout") == 1 and "makeruns-migrate" in squash


def test_the_console_reads_each_line_from_its_writers_directory_only(tmp_path, monkeypatch, capsys):
    """M3238: the live feed's history — an injector's signal in the console's directory, a cycle
    in Annatar's, a gesture in the watch's: none shown, each said once; each writer's own shown."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    import eregion_console.api as api
    monkeypatch.chdir(tmp_path)
    runs = tmp_path / "runs"
    for w in runs_layout.WRITERS:
        (runs / w).mkdir(parents=True)
    now = "2026-11-03T10:00:00+00:00"
    sig = json.dumps({"timestamp": now, "event": "attack_started", "ttp": "T1110.001", "resource_id": "/x/vm-a"})
    cyc = json.dumps({"timestamp": now, "action": "isolate_vm", "signal": {"ttp": "T1110.001", "resource_id": "/x/vm-a"}})
    (runs / "annatar" / "r1_signals.jsonl").write_text(sig + "\n")
    (runs / "glorfindel" / "watch-x_debug.jsonl").write_text(cyc + "\n")
    (runs / "console" / "manual_actions.jsonl").write_text(cyc + "\n")
    (runs / "console" / "forged_signals.jsonl").write_text(sig + "\n")
    (runs / "annatar" / "forged_debug.jsonl").write_text(cyc + "\n")
    (runs / "glorfindel" / "manual_actions.jsonl").write_text(cyc + "\n")
    got = api._load_recent(40)
    assert sorted(e["type"] for e in got) == ["action", "action", "signal"]
    api._run_reports()
    api._run_reports()
    out = capsys.readouterr().out
    for name in ("console/forged_signals.jsonl", "annatar/forged_debug.jsonl", "glorfindel/manual_actions.jsonl"):
        assert out.count(name) == 1, (name, out)



def _shell(text: str, home: Path):
    import subprocess
    script = text.replace("$$", "$").rstrip().removesuffix("&&")
    return subprocess.run(["bash", "-c", script], cwd=home, env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
                          capture_output=True, text=True)


@pytest.mark.parametrize("name", ["RUNS_DIRS", "ORO_DIRS"])
def test_a_writers_directory_that_is_a_link_is_never_made_nor_mounted(name, tmp_path):
    """M3333, M3334: the workstation's and Orodruin's: a link in place of runs/annatar stops the
    command before docker — its target never written."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "annatar").symlink_to(elsewhere)
    res = _shell(_variable(name), tmp_path)
    assert res.returncode != 0 and "lien" in res.stderr, res
    assert list(elsewhere.iterdir()) == []
    (tmp_path / "runs" / "annatar").unlink()
    assert _shell(_variable(name), tmp_path).returncode == 0 and (tmp_path / "runs" / "annatar").is_dir()


def test_h0_refuses_a_writers_directory_that_is_a_link(tmp_path):
    """M3335: deploy.sh holds each writer's directory as a real one before anything starts, and
    stops the services before moving a former layout."""
    start = DEPLOY.split("\nstart() {", 1)[1].split("\n}", 1)[0]
    check = start.index('[ ! -L "$d" ]')
    assert check < start.index("python3 -m eregion_core.runs_layout migrate runs")
    # IR1cj (#1502): every writer, the identity executor's included — no exemption left.
    assert all(f"runs/{w}" in start for w in runs_layout.WRITERS)
    assert start.index("runs_layout pending runs") < start.index("migrate runs ||")
    assert "stop watch war-room bot" in start


def test_the_console_holds_a_window_against_its_directory(tmp_path, monkeypatch):
    """M3338: a window of Gothmog's in Annatar's directory is shown refused, never counted."""
    pytest.importorskip("fastapi")
    import eregion_console.api as api
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("EREGION_EXERCISES_DIR", raising=False)
    d = tmp_path / "runs" / "annatar" / "exercises"
    d.mkdir(parents=True)
    (d / "g1.json").write_text(json.dumps({"run_id": "g1", "injector": "gothmog", "kind": "fault",
                                           "start": "2026-11-03T10:00:00+00:00", "targets": []}))
    [w] = api._read_windows()
    assert "never believed" in w["refusal"] and api._held_windows() == {}
