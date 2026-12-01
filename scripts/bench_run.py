#!/usr/bin/env python3
"""bench_run — a bench run in one command: `make bench-run TARGET=<vm> SCENARIO=<id> [DRY_RUN=1]` (MOB1, #686).

The operator types it on his workstation — at its keyboard, or from his phone through the private
network and the workstation's SSH server (docs/demarrer/mobile.md). Only the path between the phone
and the workstation is new: Orodruin still listens to the workstation's SSH alone (DRL1), and nothing
is installed on Imladris. In order, each step stopping the next one:

  0  the guard     never in a code session (EREGION_AGENT_SESSION, a lot's worktree): a session never
                   launches an attack (bench_shared.session_refusal, the rule of bench_reader.py); and a
                   terminal on stdin, or nothing is sent and nothing is run (the sub-make has already read
                   the local Terraform state, Imladris's and Orodruin's addresses: the threat model's frontier 9):
                   a name « typed » through a pipe is no name typed
  1  the preflight `make bench-preflight` (scripts/bench_preflight.py, BNC1): one ✗ and nothing is
                   asked, nothing is sent
  2  the request   one wire, SCENARIO (a catalogue id) on TARGET, the VM's id read from Azure under the
                   operator's `az login` (one VM of that name, never two) — a request as Dagorlad
                   writes one (eregion_core/exercise_request.new), read back by its one reader
  3  the name      the request shown, then the target's name typed here, destructive or not, and
                   compared to the name Azure gives; then « [y/N] ». Another name, or nothing: nothing
                   is sent
  4  the point     BNC3b (#770), after the confirmation: the newest recovery point of the target, the one
                   the restore will take, kept when clean — taken after the VM's last restore and outside
                   every quarantine, over every run (scripts/bench_snapshot.py, scripts/bench_history.py);
                   otherwise a new one, by the route of the console's 📸 button (a short port forward to
                   Imladris, the console's token by the environment, its receipt under FS1, the vault's job
                   followed to `Completed`, 60 min at most) — any refusal stops the run before Orodruin —,
                   then the preflight replayed, just before the attack: a ✗, and nothing is sent
  5  the launch    the request and the name typed carried to Orodruin by its pinned SSH (the
                   preflight ran `orodruin-known`), then run there by `eregion_core.exercise_runner`,
                   which judges it again (contract, watch, enrollment, zone, the name typed against
                   the name it reads, its cap) — what `make orodruin-exercise` does; the name typed is
                   removed from Orodruin at the end, whatever the end
  6  the report    `make bench-report RUN=<run_id>` for each run Orodruin's output names (« Run: … »),
                   once the run's cycle is written on Imladris — read again, 10 min at most, then
                   composed anyway, saying what is not yet written (BNC3a: on 12/11 the report
                   composed 7 s after the detection saw neither the isolation nor its cycle)

DRY_RUN=1: 0 to 3, the point read (4), then what would follow — no point taken, nothing sent, nothing run.
Nothing is written, on Azure nor on Imladris, before the confirmation (3).
A terminal holds the gesture against a mistake, not against a process of the same user that drives
one (a long-lived tmux session, `tmux send-keys`: docs/demarrer/mobile.md, the threat model's frontier 9).
TARGET, SCENARIO and DRY_RUN reach the script through the environment, never expanded by make, and
are checked here; the ssh command of Orodruin and its container's too (BENCH_ORO_SSH,
BENCH_ORO_RUN_REQUEST), never printed; the console's token too (BENCH_CONSOLE_TOKEN, BNC3b), never in an
argv. Errors are said in a sentence; exit 0 only when the request
ran whole and its report was composed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE.parent), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bench_shared as bs  # noqa: E402
from eregion_core import exercise_request as xr  # noqa: E402

# What the injectors print once a run is written (annatar/runner/report.py): its id.
RUN_LINE = re.compile(r"^\s*Run:\s+([A-Za-z0-9][A-Za-z0-9_.-]{0,95})\s*$")
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
YES = ("o", "oui", "y", "yes")
# The console's token, from the Makefile (BNC3b): read once, then out of every child's environment.
TOKEN_ENV = "BENCH_CONSOLE_TOKEN"


class Steps:
    """The outside steps, each a parameter: the tests run the command on fakes."""

    def __init__(self, env: dict):
        self.env = {k: v for k, v in env.items() if k != TOKEN_ENV}

    def preflight(self, target: str) -> int:
        import bench_preflight
        return bench_preflight.main(["--target", target], self.env)

    def locate(self, target: str) -> list[dict]:
        return bs.locate_vm(target)

    def catalog(self) -> dict:
        from eregion_core.exercise_plan import load_catalog
        return load_catalog()

    def launch(self, folder: Path, rid: str, say) -> tuple[int, list[str]]:
        """The request carried to Orodruin and run there; (its exit code, the run ids it printed)."""
        base = bs.ssh_argv("BENCH_ORO_SSH", self.env)
        prefix = (self.env.get("BENCH_ORO_RUN_REQUEST") or "").strip()
        if not base or not prefix:
            raise RuntimeError("BENCH_ORO_SSH or BENCH_ORO_RUN_REQUEST is empty: run via make bench-run")
        if not bs.host_key_pinned(base):
            raise RuntimeError((
                "The Orodruin host key has not been verified by fingerprint "
                "(ORO_SSH_FINGERPRINT, make orodruin-known): nothing sent"
            ))
        made = bs.run([*base[:-1], base[-1], "mkdir -p requests && chmod 700 requests"], timeout=60)
        if not made.ok:
            raise RuntimeError(f"Orodruin did not respond over SSH ({made.first_error()}): nothing sent")
        sent = bs.run(["scp", "-q", *base[1:-1], str(folder / f"{rid}.json"), str(folder / f"{rid}.typed.json"),
                       f"{base[-1]}:requests/"], timeout=120)
        if not sent.ok:
            raise RuntimeError(f"Could not copy the request to Orodruin ({sent.first_error()}): nothing launched")
        command = (f"trap 'rm -f requests/{rid}.typed.json' EXIT HUP INT TERM; "
                   f"{prefix} python -m eregion_core.exercise_runner /app/requests/{rid}.json")
        runs: list[str] = []
        proc = subprocess.Popen([*base[:-1], "-o", "ServerAliveInterval=60", base[-1], command],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=bs.REPO)
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            say(line)
            got = RUN_LINE.match(ANSI.sub("", line))
            if got and got.group(1) not in runs:
                runs.append(got.group(1))
        return proc.wait(), runs

    def point(self, target: str) -> dict:
        """BNC3b: the newest point of the target, judged (bench_snapshot.judge)."""
        import bench_snapshot
        return bench_snapshot.judge(target, self.env, str(bs.REPO / "glorfindel-config.yaml"))

    def snapshot(self, target: str, plan: dict, say, token: str) -> float:
        """BNC3b: a new point by the 📸 route, its job followed to Completed (bench_snapshot.take)."""
        import bench_snapshot
        return bench_snapshot.take(target, self.env, plan, say, token=token)

    def rejudge(self, target: str, point: float) -> tuple[bool, str]:
        """BNC3b review: the point taken, judged again (bench_snapshot.rejudge)."""
        import bench_snapshot
        return bench_snapshot.rejudge(target, self.env, str(bs.REPO / "glorfindel-config.yaml"), point)

    def report(self, run_id: str, target: str) -> int:
        """The run's report, once its cycle is written on Imladris (bounded: bench_report.CYCLE_WAIT_S)."""
        import bench_report
        return bench_report.main(["--run", run_id, "--target", target, "--wait", "cycle"], self.env)


def confirm(request: xr.Request, catalog: dict, ask, say) -> dict | None:
    """The request shown, its target's name typed — always, destructive or not —, then « [y/N] ».
    The names typed (``read_typed``'s shape), or None: nothing is sent."""
    (wire,) = request.wires
    e = catalog.get(wire.experiment)
    what = f"{e.kind} {e.id} {e.name}" if e else wire.experiment
    flag = "  ← DESTRUCTIVE" if e is not None and e.destructive else ""
    say(f"Request {xr.shown(request.id)} — one wire: {xr.shown(what)} → {xr.shown(wire.target_name)} (group {xr.shown(wire.target.split('/')[4])}){flag}")
    try:
        got = ask("Type the target VM name to proceed: ").strip()
    except EOFError:
        got = ""
    if not got:
        say("✗ No name entered: nothing sent.")
        return None
    if got != wire.target_name:
        say(f"✗ “{xr.shown(got)}” does not match the target: nothing sent.")
        return None
    try:
        answer = ask("Launch this wire from Orodruin? [y/N] ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in YES:
        say("Nothing sent.")
        return None
    return {"request": request.id, "typed": {str(wire.rank): got}}


def _write(path: Path, doc: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f)


def main(argv: list[str] | None = None, env: dict | None = None, *, cwd=None, here=None,
         ask=input, say=print, steps: Steps | None = None, tty: bool | None = None) -> int:
    env = dict(os.environ) if env is None else env
    # BNC3b review: the console's token out of the environment of every child (az, ssh, scp, the
    # preflight) as soon as it is read — the 📸 route alone takes it, as an argument.
    token = (env.pop(TOKEN_ENV, None) or "").strip()
    os.environ.pop(TOKEN_ENV, None)
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("--target", default=env.get("BENCH_TARGET") or "")
    p.add_argument("--scenario", default=env.get("BENCH_SCENARIO") or "")
    p.add_argument("--dry-run", action="store_true", default=(env.get("BENCH_DRY_RUN") or "") == "1")
    p.add_argument("--guard-only", action="store_true",
                   help="the guard alone: make runs it before anything else is expanded")
    args = p.parse_args(argv)

    refusal = bs.session_refusal(env, cwd, here)
    if refusal:
        say(f"✗ make bench-run refused: {refusal}. Nothing sent or launched.")
        return 1
    if args.guard_only:
        return 0
    if not (sys.stdin.isatty() if tty is None else tty):
        say("✗ No terminal: type the target name at the keyboard. Nothing sent or launched.")
        return 1
    target, scenario = args.target.strip().lower(), args.scenario.strip()
    if not bs.VM_NAME.fullmatch(target):
        say("✗ TARGET=<vm> required: enter a bench VM name (make bench-run TARGET=<vm> SCENARIO=<id>)")
        return 2
    if (env.get("BENCH_DRY_RUN") or "") not in ("", "1"):
        say("✗ Set DRY_RUN=1 or leave it empty")
        return 2
    steps = steps or Steps(env)
    catalog = steps.catalog()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", scenario) or scenario not in catalog:
        say("✗ SCENARIO=<id> required: choose a technique or fault from technique_catalog.yaml, such as T1486")
        return 2

    say(f"→ 1/5 Preflight for {target}")
    if steps.preflight(target) != 0:
        say("✗ Preflight failed (see ✗ above): nothing requested or launched.")
        return 1
    try:
        hits = steps.locate(target)
    except RuntimeError as e:
        say(f"✗ Target could not be read on Azure ({bs.scrub(str(e))}): nothing requested.")
        return 1
    if len(hits) != 1:
        say(f"✗ Found {len(hits)} VM(s) named {target}, expected one: nothing requested.")
        return 1
    try:
        request = xr.new([(scenario, hits[0]["id"])])
    except xr.RequestRefused as e:
        say(f"✗ Could not build the request ({e}): nothing sent.")
        return 1

    say("→ 2/5 Request and typed target name")
    typed = confirm(request, catalog, ask, say)
    if typed is None:
        return 1
    with tempfile.TemporaryDirectory(prefix="bench-run-") as tmp:
        folder = Path(tmp)
        _write(folder / f"{request.id}.json", request.to_dict())
        _write(folder / f"{request.id}.typed.json", typed)
        xr.load_typed(folder / f"{request.id}.typed.json", xr.load(folder / f"{request.id}.json"))
        say("→ 3/5 Clean restore point (the latest, which restore will use)")
        try:
            plan = steps.point(target)
        except (RuntimeError, OSError) as e:
            plan = {"clean": False, "said": f"unreadable ({bs.scrub(str(e))[:200]})"}
        if plan.get("clean"):
            say(f"✓ Restore point kept — {bs.scrub(plan.get('said') or '')}")
        elif args.dry_run:
            say((
                f"✗ Restore point: {bs.scrub(plan.get('said') or 'not clean')} — without DRY_RUN, take a new point via the 📸 button's route, then "
                f"repeat preflight."
            ))
        else:
            say(f"✗ Restore point: {bs.scrub(plan.get('said') or 'not clean')} — taking a new one via the 📸 button's route")
            if not plan.get("vault"):
                say((
                    "✗ Target or its vault unreadable: no restore point requested and nothing sent to "
                    "Orodruin."
                ))
                return 1
            try:
                taken = steps.snapshot(target, plan, say, token)
                clean, why = steps.rejudge(target, taken)
            except (RuntimeError, OSError) as e:
                say(f"✗ Restore point: {bs.scrub(str(e))} — stopping the run. Nothing sent to Orodruin.")
                return 1
            if not clean:
                say((
                    f"✗ New restore point failed recheck ({bs.scrub(why)}): quarantine still open or a check could not be "
                    f"read. Stopping the run. Nothing sent to Orodruin."
                ))
                return 1
            say(f"✓ Restore point taken, job Completed and point rechecked — {bs.scrub(why)}")
            say(f"→ Repeating preflight just before the attack ({target})")
            replayed = steps.preflight(target)
            if replayed != 0:
                say((
                    "✗ Repeated preflight failed (see ✗ above): nothing sent to Orodruin. The new clean "
                    "restore point is retained."
                ))
                return 1
        if args.dry_run:
            say((
                f"DRY_RUN: nothing sent. Otherwise the request and typed name are copied to Orodruin "
                f"(requests/), then python -m eregion_core.exercise_runner /app/requests/{request.id}.json runs, "
                f"followed by make bench-report RUN=<run_id>."
            ))
            return 0
        say(f"→ 4/5 Launch via Orodruin ({request.id})")
        try:
            code, runs = steps.launch(folder, request.id, say)
        except (RuntimeError, OSError) as e:
            say(f"✗ {bs.scrub(str(e))}")
            return 1
    if not runs:
        say((
            f"✗ No run ID in Orodruin output (exit code {code}): no report. See the request timeline in Dagorlad "
            f"and run make bench-report RUN=<run_id> manually."
        ))
        return 1
    say("→ 5/5 Report after Imladris writes the run cycle (polls for up to 10 min)")
    worst = code
    for run_id in runs:
        rc = steps.report(run_id, target)
        worst = worst or rc
    say(f"Next, restore with make bench-restore TARGET={target} RUN={runs[-1]} (run T0, --keep-isolated).")
    return 0 if worst == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
