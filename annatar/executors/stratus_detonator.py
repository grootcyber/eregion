"""The Stratus detonator (R2c pièce 4, the sidecar): it runs the RAW Stratus phase subprocesses in
the sandbox — the network where the IMDS is DROPped (pièce 3) and the azurerm provider authenticates
by the federated exchange (the mounted assertion). The engine, on the bridge under Orodruin's
identity, keeps everything else — the contract (arm), the watch gate and its mid-cycle re-check, the
exercise window, the Graph probes and the journal — and asks the detonator to run each phase through
a shared directory (request/response files). Orodruin's managed identity never reaches this
container, so a compromised Stratus library cannot obtain its token from the IMDS.

Two halves share the protocol:
  - ``serve`` + ``main`` run in the detonator container
    (``python -m annatar.executors.stratus_detonator <ipc_dir> <technique_id>``);
  - ``ipc_detonate`` is the engine's delegate (``StratusExecutor(detonate=...)``).
The phases are sequential, so at most one request is outstanding; an ``id`` on each pairs the
response to its request, and ``__stop__`` ends the loop (the Makefile also removes the container).

IPC1 (#1981): the directory is the run's own box (``~/.eregion-ipc/run.*``, 700, outside ``~/runs``),
mounted in this run's engine and detonator only — the engine, which re-reads the watch gate (V1)
before each step, is the only other writer. The detonator still holds each request to the sequence
the engine plays (``PhaseSequence``): each phase once at most, in the cycle's order, and refuses the
rest with a response that says why, never a silence. Each phase run or refused leaves a line in its
journal (the container's standard output and ``detonator.log`` in the box, which the Makefile
prints, controls shown, before it removes the box): the time, the request's id, the phase, the
return code or the reason. Nothing Stratus printed is copied there.

SRX1 (#2148): what Stratus printed is masked (``mask_output``: a credential's value, a shareable-link
URL) BEFORE the response is written to the box — a password a detonation logged does not leave the
sandbox. The bridge masks it again before it shows it (defence in depth).
"""
from __future__ import annotations

import itertools
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from annatar.engines.stratus_output import mask_output
from eregion_core.terminal import literal

REQ = "request.json"
RESP = "response.json"
JOURNAL = "detonator.log"
POLL_S = 0.2
STOP = "__stop__"
# The return code of a refused request: never 0, distinct from a phase's own failure (1).
REFUSED_RC = 3
# The phases of the cycle, in the order the engine plays them (Engine._run_stratus_cycle).
WARMUP, DETONATE, REVERT, CLEANUP = "warmup", "detonate", "revert", "cleanup"


class PhaseSequence:
    """IPC1: the sequence the engine plays (``Engine._run_stratus_cycle``), held by the detonator.

    warmup first; detonate only after a warmup that passed; revert only after a detonate that
    passed; cleanup at any point (every failure jumps to it, even before a warmup); nothing after
    cleanup; each phase once at most — a phase already requested is refused, whatever its result.
    ``refusal(phase)`` is the reason a request is refused ("" when it is accepted);
    ``record(phase, rc)`` notes a phase that ran."""

    def __init__(self) -> None:
        self.played: dict[str, int] = {}   # phase -> its return code, in the order played

    def refusal(self, phase) -> str:
        if phase not in (WARMUP, DETONATE, REVERT, CLEANUP):
            return "not a phase of the cycle"
        if phase in self.played:
            return "already played in this run"
        if CLEANUP in self.played:
            return "the run is over (cleanup played)"
        if phase == WARMUP and self.played:
            return "warmup comes first"
        if phase == DETONATE and self.played.get(WARMUP) != 0:
            return "detonate only after a warmup that passed"
        if phase == REVERT and self.played.get(DETONATE) != 0:
            return "revert only after a detonate that passed"
        return ""

    def record(self, phase: str, rc: int) -> None:
        self.played[phase] = rc


def _said(value, limit: int = 80) -> str:
    """A value from the request, said on one journal line: JSON-quoted (a newline cannot forge a
    second line), its controls shown (``literal``), cut to ``limit`` characters."""
    try:
        text = json.dumps(value, ensure_ascii=True)
    except (TypeError, ValueError):
        text = repr(value)
    text = literal(text)
    return text if len(text) <= limit else text[:limit] + "..."


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _journal_to(d: Path):
    """The detonator's journal: one line on its standard output and in ``detonator.log`` in the
    box. A journal that cannot be written, on either side, never stops a phase."""
    def write(line: str) -> None:
        try:
            print(line, flush=True)
        except OSError:          # a broken stdout (BrokenPipeError) must not lose the phase's answer
            pass
        try:
            with open(d / JOURNAL, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
    return write


def _atomic_write(path: Path, obj: dict) -> None:
    """Write JSON so a reader never sees a half-written file (write a temp, then rename)."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    tmp.replace(path)


def serve(ipc_dir: str | Path, run_one, *, poll: float = POLL_S, sleep=time.sleep,
          max_idle_s: float | None = None, now=time.monotonic, journal=None,
          clock=_utc_now) -> None:
    """The detonator loop: read a phase request, run it through ``run_one(phase) -> (out, err, rc)``,
    write the response, until a ``__stop__`` request (or ``max_idle_s`` with no request — a guard so
    a forgotten detonator does not wait forever). ``run_one`` is ``StratusExecutor.run_subprocess``;
    the tests inject a fake. IPC1: a request off the run's sequence (``PhaseSequence``) is refused
    with ``REFUSED_RC`` and its reason, never run; every phase run or refused is journaled
    (``journal``, by default the box's ``detonator.log`` and stdout)."""
    d = Path(ipc_dir)
    d.mkdir(parents=True, exist_ok=True)
    say = journal or _journal_to(d)
    sequence = PhaseSequence()
    last = now()
    while True:
        req_path = d / REQ
        if not req_path.exists():
            if max_idle_s is not None and now() - last > max_idle_s:
                return
            sleep(poll)
            continue
        last = now()
        try:
            req = json.loads(req_path.read_text(encoding="utf-8"))
        except Exception:
            sleep(poll)               # a half-written request: wait for the atomic rename
            continue
        malformed = not isinstance(req, dict)
        if malformed:
            req = {}                  # not a request: refused below, never a crash of the loop
        phase = req.get("phase")
        if phase == STOP:
            req_path.unlink()
            say(f"{clock()} detonator request={_said(req.get('id'))} stop")
            return
        head = f"{clock()} detonator request={_said(req.get('id'))} phase={_said(phase)}"
        why = "not a request (a JSON object)" if malformed else sequence.refusal(phase)
        if why:
            resp = {"id": req.get("id"), "stdout": "", "rc": REFUSED_RC,
                    "stderr": f"detonator refused phase {_said(phase)}: {why}"}
            say(f"{head} refused: {why}")
        else:
            try:
                out, err, rc = run_one(phase)
                # SRX1: masked here, before the box — the secret never leaves the sandbox.
                resp = {"id": req.get("id"), "stdout": mask_output(out), "stderr": mask_output(err),
                        "rc": rc}
                say(f"{head} rc={_said(rc)}")
            except Exception as e:    # a crash in the detonator is a failed phase, never a hang
                resp = {"id": req.get("id"), "stdout": "",
                        "stderr": f"detonator: {type(e).__name__}: {e}"[:500], "rc": 1}
                resp["stderr"] = mask_output(resp["stderr"])   # SRX1: an exception may quote it
                say(f"{head} rc=1 crashed: {type(e).__name__}")
            sequence.record(phase, resp["rc"])
        # Clear the request BEFORE answering: the engine writes the next phase's request as soon
        # as it sees this response, so unlinking the request after the write could delete that next
        # request (a cross-process race that would hang the run). A crash between the two, or an
        # unlink of a request the engine has not yet replaced, still fails closed (a timeout).
        req_path.unlink()
        _atomic_write(d / RESP, resp)


def ipc_detonate(ipc_dir: str | Path, *, timeout: float, poll: float = POLL_S,
                 sleep=time.sleep, now=time.monotonic):
    """The engine's delegate: send one phase to the detonator and wait for its result. Returns a
    ``detonate(name) -> (stdout, stderr, rc)`` the ``StratusExecutor`` calls in place of the local
    subprocess. The assertion and the staged binary live in the detonator; this only passes the
    phase name across, never a credential."""
    d = Path(ipc_dir)
    seq = itertools.count(1)

    def detonate(name: str):
        d.mkdir(parents=True, exist_ok=True)
        rid = next(seq)
        (d / RESP).unlink(missing_ok=True)       # no stale answer from a prior phase
        _atomic_write(d / REQ, {"id": rid, "phase": name})
        deadline = now() + timeout
        while now() < deadline:
            resp_path = d / RESP
            if resp_path.exists():
                try:
                    resp = json.loads(resp_path.read_text(encoding="utf-8"))
                except Exception:
                    sleep(poll)
                    continue
                if resp.get("id") == rid:
                    resp_path.unlink(missing_ok=True)
                    return resp.get("stdout", ""), resp.get("stderr", ""), resp.get("rc", 1)
            sleep(poll)
        raise RuntimeError(f"the Stratus detonator did not answer phase {name!r} within {timeout}s")

    def stop():
        _atomic_write(d / REQ, {"phase": STOP})

    detonate.stop = stop
    return detonate


def main() -> int:  # pragma: no cover - the container entrypoint; the tests drive serve() directly
    if len(sys.argv) != 3:
        print("usage: python -m annatar.executors.stratus_detonator <ipc_dir> <scenario>",
              file=sys.stderr)
        return 2
    ipc_dir, scenario_name = sys.argv[1], sys.argv[2]
    from annatar.engines.stratus import resolve
    from annatar.executors.stratus_host import StratusExecutor, staged_layout
    from annatar.runner.parser import ScenarioParser, find_scenario_by_name

    path = find_scenario_by_name(scenario_name)
    if not path:
        print(f"detonator: scenario {scenario_name!r} not found", file=sys.stderr)
        return 2
    resolved = resolve(ScenarioParser().load(path).engine_ref, binary_path=staged_layout().binary)
    executor = StratusExecutor(resolved, session=None,
                               target=os.environ.get("EREGION_STRATUS_TARGET", ""), dry_run=False)
    # A generous idle guard: longer than a phase, so the detonator exits if the engine vanished.
    serve(ipc_dir, executor.run_subprocess, max_idle_s=float(
        os.environ.get("EREGION_STRATUS_DETONATOR_IDLE_S", "1800")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
