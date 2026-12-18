"""SRD1 (#2090): a run of the Stratus engine reads its detection on the return channel.

The watch signs, for a run of the engine, a control-plane detection it reads as that run's exercise,
filed under the window's one target, ``/subscriptions/<id>`` (CHN1, #2077,
eregion_core/watch_channel.py). After its teardown and a first report, the run waits for it as an
atomic run does (``Engine._wait_and_emit_feedback``: its technique, its subscription without case,
from T0; a miss only under the watch's heartbeat), then writes its report again with what the
channel said. Here: whether the run waits (``no_wait``), and what its report says of its detection
(``detection_note`` before the wait, ``record`` after it).

The wait runs in the main thread, the exercise window still open (``Engine._run_stratus`` closes it
after the cycle): a Ctrl-C ends it, the first report (``unknown``) stays, the window is closed. A
wire of a request opens its window for its time left plus WIRE_MARGIN_S (DRL1): a wait that outlives
the window and its grace finds the run no longer in the watch's heartbeat — ``unknown``, never a
miss (``watch_channel.miss_unprovable``); a detection seen while the window lived still counts.
"""
from __future__ import annotations

from annatar.console import console, outside
from eregion_core import watch_gate

# Why a run of the engine does not wait for its detection — said in its report (``detection_note``).
DIRECTORY = ("not measured: a directory run (the dedicated tenant) — the return channel signs "
             "nothing for it")
DRY_RUN = "not measured: a dry run, nothing detonated"
NOT_STARTED = ("not measured: no detonation, or attack_started not emitted (no detection block, "
               "no positive timeout) — nothing to wait for")
DIRTY = "not measured: the teardown did not pass ({}) — the bench said dirty at once, never waited on"
# The run waits: the report written before the wait says so, and stays as it is if the wait is
# interrupted; the report written after it says where its detection was read.
PENDING = ("awaited on the return channel after this report (CHN1) — this report stays unknown if "
           "the wait is interrupted")
READ = ("awaited on the return channel (CHN1): detected only on a detection the watch signed for "
        "this run, of its technique, on its subscription, from T0; missed only under the watch's "
        "heartbeat; unknown otherwise")
# The wait or the report after it failed: the run's cycle stands, its detection is not measured.
FAILED = "not measured: the wait for the detection failed ({}) — the run's cycle is kept as it was"

_DIRTY_STATES = ("FAIL", "ERROR", "INTERRUPTED")


def no_wait(*, directory: bool, dry_run: bool, without_glorfindel: bool, timeout_s: float,
            checks: dict) -> str:
    """Why this run of the engine does not wait for its detection — "" when it does. It waits only
    on the dedicated subscription's path (never the directory's), out of a dry run, with
    Glorfindel, after a real detonation whose ``attack_started`` was emitted with a positive
    timeout (``timeout_s``: 0 until then), and after a clean teardown: cleanup PASS, the return
    neither FAIL, nor ERROR, nor INTERRUPTED, a revert not interrupted."""
    if directory:
        return DIRECTORY
    if dry_run:
        return DRY_RUN
    if without_glorfindel:
        return watch_gate.NOT_MEASURED
    if checks.get("detonate") != "PASS" or not timeout_s > 0:
        return NOT_STARTED
    dirty = [] if checks.get("cleanup") == "PASS" else [f"cleanup {checks.get('cleanup') or 'not run'}"]
    dirty += [f"{name} {checks[name]}" for name in ("revert", "initial_state_after")
              if checks.get(name) in _DIRTY_STATES]
    return DIRTY.format(", ".join(dirty)) if dirty else ""


def detection_note(why: str) -> str:
    """What the report written before the wait says of its detection."""
    return why or PENDING


def record(metrics: dict, engine) -> None:
    """The detection after the wait, in the run's report, as an atomic run writes it: the result,
    its latency from T0, the refusals of the return channel (SEC21), what the heartbeat covers and
    the run could not read back (SEC21b), and where it was read."""
    metrics["detection"] = engine._detection_result
    metrics["detection_latency_s"] = engine._detection_latency_s
    metrics["detection_note"] = READ
    if engine._detection_refused:   # SEC21: never counted, said in the report
        metrics["detection_refused"] = list(engine._detection_refused)
        metrics["detection_refused_total"] = engine._detection_refused_total
    engine._missing_metrics(metrics)


def wait_and_record(engine, run_id: str, emitter, scenario, checks: dict, metrics: dict, *,
                    timeout_s: float, attack_time: float, detonated: bool) -> None:
    """Wait for the run's detection, then write and carry its report again with it. A failure of
    the wait or of that report never raises a run whose cycle was clean: its detection stays
    ``unknown``, its report says the wait failed, by the exception's type alone (never its text,
    which may carry a URL or a token); a Ctrl-C passes (``Engine._run_stratus`` closes the window,
    the first report stays)."""
    try:
        engine._wait_and_emit_feedback(run_id, emitter, scenario, timeout_s, attack_time)
        record(metrics, engine)
        engine._stratus_save(run_id, scenario, checks, metrics, detonated=detonated, first=False)
    except Exception as e:   # never a raised run for a clean cycle
        console.print(f"[yellow]Detection not measured — the wait failed:[/yellow] "
                      f"{outside(type(e).__name__)}: {outside(e)}")
        engine._detection_result, engine._detection_latency_s = "unknown", None
        metrics.update(detection="unknown", detection_latency_s=None,
                       detection_note=FAILED.format(type(e).__name__))
        try:
            engine._stratus_save(run_id, scenario, checks, metrics, detonated=detonated,
                                 first=False)
        except Exception as again:   # the first report stays, said
            console.print(f"[yellow]Report not updated:[/yellow] {outside(again)}")
