"""POL1 (#1415): Glorfindel's policy of authorization, read in one place — the table of its guards.

One ordered table, `TABLE`: each guard with what it reads (the cycle's keys, passed in that order), what it
holds (its `held_by`, the card it makes) and its place in the order. Who reads it, each by its path:

- `MODEL`: `agent.decide`, on the model's decision (the watch, `glorfindel respond`);
- `DRAW`: `agent._confirming_draws`, on each draw that confirms the first (D-1);
- `PROBATION`: `probation_decision.decision`, the code's reisolation of a VM in probation (LEV4);
- `BUDGET`: `model_budget.code_decision`, the code's decision when the call is refused (PRT2);
- `APPROVAL`: `approval.approval_refusal`, the approval in one click — the console's check before it deposits,
  and the signed queue's replay of an approved decision (FS1b; FS1e: the console's direct call is gone);
- `GESTURE`: `queue_watch.QueueWatch._guards`, the guards of a human's gesture the watch replays (step 11).

No order is copied by hand elsewhere: a path runs its guards in the table's order (`order`), and a guard
moved or taken out of the table moves or leaves every path that reads it (tests/unit/test_guards.py).

A guard of a decision (`run`) changes the decision `d` in place, only ever towards a hold — never a hold
lifted —, and may return a value the cycle keeps (`out`: the ceiling, the mode's hold, the draws, the
breaker). A guard of a gesture (`refusal`) returns why it refuses, or None. A datum a guard reads that is
missing (`missing`: a key absent from the cycle, a signal that is not a mapping, an empty mode, gaps that
are not a list) never lets anything pass: the decision is held (`MISSING`: its card `cycle_failed`, never
one click — but a VM in probation marked `assets.probation_card`, its own card: `probation_decision._card`),
the gesture refused — and that guard is not called. A decision that is not a mapping has
nothing to hold: `run` raises (TypeError) before any guard, and the cycle ends as any cycle that raises —
a `cycle_failed` card, never an action.

The floors after (B3a, V-11, the ceiling's card, `agent.decide`'s tail) propose, never hold: not here.
Before the table, the routes of `decide` that never reach the model (an identity, a probation, the
control plane) and the mode itself (`agent._resolve_mode`: the configuration, `--mode`, the readiness —
« la porte » —, an unreadable configuration read as human_only) give the cycle what the table reads.
Nothing here is in the model's message: `_build_user_message` reads none of it.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass

MODEL, DRAW, PROBATION, BUDGET = "model", "draw", "probation", "budget"
APPROVAL, GESTURE = "approval", "gesture"
PATHS = (MODEL, DRAW, PROBATION, BUDGET, APPROVAL, GESTURE)
MISSING = "missing_input"           # the held_by of a decision a missing datum held


@dataclass(frozen=True)
class Guard:
    name: str
    code: str                       # "module:attribute", read at each call (a test's patch holds)
    reads: tuple[str, ...]          # the cycle's keys, passed in this order
    holds: str                      # what it holds, said
    paths: frozenset[str]
    held_by: str = ""               # the hold it writes (its card: agent._HELD_BY_TYPE), "" when none
    out: str = ""                   # the cycle's key its return value goes to

    def __call__(self, *args):
        module, attribute = self.code.split(":")
        return getattr(importlib.import_module(module), attribute)(*args)


def _p(*paths: str) -> frozenset[str]:
    return frozenset(paths)


A, D = "glorfindel.agent", "glorfindel.approval"
TABLE: tuple[Guard, ...] = (
    # ── a decision (MODEL, DRAW, PROBATION, BUDGET) ──────────────────────────────────────────────
    Guard("executable", f"{A}:_apply_executable_guard", ("decision",),
          "an autonomous action Glorfindel cannot run", _p(MODEL, DRAW, PROBATION), "not_implemented"),
    Guard("confidence", f"{A}:_apply_confidence_gate", ("decision", "raw_conf", "threshold"),
          "an autonomous action under the learned threshold, or of no confidence (CAL1)", _p(MODEL, DRAW), "confidence"),
    Guard("signal_guardrail", f"{A}:_apply_signal_guardrail", ("decision", "signal"),
          "a disruptive action on a signal with no threat indicator", _p(MODEL, PROBATION), "signal_guardrail"),
    Guard("corroboration", "glorfindel.corroboration:guard", ("decision", "signal", "corroboration"),
          "a disruptive action on a line the VM writes, without its proof (SEC-A3b)", _p(MODEL, PROBATION), "corroboration"),
    Guard("release_precondition", f"{A}:_apply_release_precondition", ("decision", "signal"),
          "a release that answers no restore of Glorfindel's own, or its replay not ruled out (LEV3)", _p(MODEL, BUDGET), "release_precondition"),
    Guard("release_by_hand", "glorfindel.model_budget:_release_by_hand", ("decision", "release", "lead"),
          "the release on the code's path: always a human's (PRT2)", _p(BUDGET)),
    Guard("ordinary", "glorfindel.model_budget:_ordinary_hold", ("decision", "ordinary", "lead"),
          "an ordinary detection on the code's path: no action, a card (PRT2)", _p(BUDGET), "model_budget"),
    Guard("corroboration_snapshot", "glorfindel.model_budget:_cap_snapshot", ("decision", "signal", "corroboration", "lead"),
          "the code's snapshot on a line without its proof, past one a VM and an hour (SEC-A3b, Q2)", _p(BUDGET), "corroboration"),
    Guard("rule_ceiling", f"{A}:_apply_rule_ceiling", ("decision", "signal", "telemetry_gaps", "enquete", "by"),
          "brings an action the rule does not allow back to the snapshot, never lifts a hold (RDW1)", _p(MODEL, PROBATION), out="ceiling"),
    Guard("address_proof", "glorfindel.corroboration:address_guard", ("decision", "signal", "corroboration"),
          "an action that names an address its flows do not prove, after the ceiling (ISO9, R-B05)", _p(MODEL, PROBATION),
          held_by="corroboration"),
    Guard("telemetry", f"{A}:_apply_telemetry_guard", ("decision", "telemetry_gaps"),
          "a disruptive action decided while a query of the enquiry failed (G2, ENQ5d)", _p(MODEL), "telemetry"),
    Guard("enquiry_gaps", "glorfindel.enquiry.interrupteur:dire_trous", ("decision", "enquete"),
          "nothing: says the enquiry's gaps on the card, each with its state (ENQ5b)", _p(MODEL)),
    Guard("never_block", f"{A}:_apply_never_block_guard", ("decision", "signal"),
          "a block of a protected address (SEC2)", _p(MODEL), "never_block"),
    Guard("attribution", f"{A}:_apply_attribution_guard", ("decision", "signal"),
          "an action aimed at a VM the detection does not name (ATT1, SEC-Ed)", _p(MODEL, PROBATION, BUDGET), "attribution"),
    Guard("mode", f"{A}:_apply_autonomy_mode", ("decision", "mode", "gate"),
          "every autonomous action of a VM in human_only, its readiness's or an unreadable config's included", _p(MODEL, PROBATION, BUDGET), out="mode_hold"),
    Guard("probation_card", "glorfindel.probation_decision:_card", ("decision", "mode_hold", "head", "asset"),
          "the reisolation of a VM marked assets.probation_card (LEV4)", _p(PROBATION), "probation_card"),
    Guard("agreement", f"{A}:_draw_and_agree", ("decision", "litellm", "call", "threshold", "responses"),
          "a disruptive action or a release about to run alone that every draw does not choose (D-1)", _p(MODEL), "agreement", out="draws"),
    Guard("breaker", "glorfindel.action_breaker:judge", ("decision", "signal"),
          "an isolation or a block past the fleet's ceiling of actions run alone (DJA1)", _p(MODEL, PROBATION), "breaker", out="breaker"),
    # ── the approval in one click (APPROVAL): a card, the VM, the date the caller trusts ──────────
    Guard("approval_unattributed", f"{D}:_unattributed_card", ("card",),
          "a card anchored on a VM the detection does not name", _p(APPROVAL)),
    Guard("approval_aim", f"{D}:_unattributed_aim", ("card",),
          "an action aimed at a VM a card says is unattributed, whatever its type (ATT1)", _p(APPROVAL)),
    Guard("approval_uncorroborated", f"{D}:_uncorroborated", ("card",),
          "a card a live source said no to (SEC-A3b, constat 7)", _p(APPROVAL)),
    Guard("approval_type", f"{D}:_not_approvable", ("card",),
          "a type of card one may not approve", _p(APPROVAL)),
    Guard("approval_date", f"{D}:_undated", ("card", "dated"),
          "a card with no readable date", _p(APPROVAL)),
    Guard("approval_closed", f"{D}:_closed", (),
          "every card, when GLORFINDEL_APPROVAL_MAX_AGE_H ≤ 0", _p(APPROVAL)),
    Guard("approval_age", f"{D}:_too_old", ("card", "dated", "now"),
          "a card older than GLORFINDEL_APPROVAL_MAX_AGE_H", _p(APPROVAL)),
    Guard("approval_restore", f"{D}:_restored_after", ("card", "vm", "dated"),
          "a card a restore of its VM came after, or whose restore cannot be read", _p(APPROVAL)),
    Guard("approval_door", f"{D}:_door_not_closed", ("card",),
          "a release whose VM's door reads open or unreadable, never lifted in one click (LEV5, Codex 9)", _p(APPROVAL)),
    # ── a human's gesture the watch replays (GESTURE, step 11) ───────────────────────────────────
    Guard("gesture_perimeter", "glorfindel.queue_watch:_perimeter", ("rid", "vm"),
          "a VM out of the watch's perimeter", _p(GESTURE)),
    Guard("gesture_approval", "glorfindel.queue_watch:_one_click", ("req", "card", "proposal", "vm", "now"),
          "a card's gesture the approval in one click refuses (APPROVAL, dated by the proposal)", _p(GESTURE)),
    Guard("gesture_bot", "glorfindel.queue_watch:_bot_human", ("req", "environ"),
          "a bot's request naming a user the watch's own copy does not allow", _p(GESTURE)),
    Guard("gesture_address", "glorfindel.queue_watch:_address", ("req", "proposal", "ctx"),
          "a block of no address, of a range or of a protected one", _p(GESTURE)),
    Guard("gesture_scope", "glorfindel.queue_watch:_scope", ("req",),
          "a block of a reach other than vm or subnet", _p(GESTURE)),
    Guard("gesture_vault", "glorfindel.queue_watch:_vault", ("req", "ctx"),
          "a snapshot with no backup vault", _p(GESTURE)),
    Guard("gesture_promotion", "glorfindel.queue_watch:_promotion", ("req", "ctx"),
          "a promotion of a block not on the VM, or already on the subnet", _p(GESTURE)),
)

# What the cycle holds when a guard that writes it did not run (another path, a datum missing).
_EMPTY = {"ceiling": dict, "mode_hold": bool, "draws": list, "breaker": dict}
# A datum present but unusable: missing all the same. Any other key: missing only when absent.
_SOUND = {
    "decision": lambda v: isinstance(v, dict),
    "signal": lambda v: isinstance(v, dict),
    "mode": lambda v: isinstance(v, str) and bool(v),
    "telemetry_gaps": lambda v: isinstance(v, (list, tuple)),
}
_ABSENT = object()


def order(path: str) -> tuple[Guard, ...]:
    """The guards of `path`, in the table's order."""
    if path not in PATHS:
        raise ValueError(f"no path {path!r} in the table of the guards")
    return tuple(g for g in TABLE if path in g.paths)


def missing(guard: Guard, cycle: dict) -> list[str]:
    """The data `guard` reads that `cycle` does not hold, or holds unusable."""
    return [k for k in guard.reads
            if (v := cycle.get(k, _ABSENT)) is _ABSENT or not _SOUND.get(k, lambda _: True)(v)]


def _held_for(d: dict, guard: Guard, absent: list[str]) -> None:
    said = (f"{', '.join(absent)} missing for the guard '{guard.name}': the decision is held for a human "
            "(a missing datum never lets an action go alone).")
    if not d.get("escalate"):
        d["held_by"] = MISSING
    d["escalate"] = True
    d["escalation_reason"] = f"{d.get('escalation_reason') or ''} — {said}".lstrip(" —")


def run(path: str, cycle: dict) -> dict:
    """The guards of a decision's `path` on `cycle` (its `decision`, and what they read), in the table's
    order: each changes the decision in place; its `out` kept in the cycle. Returns the cycle."""
    guards = order(path)
    for key, empty in _EMPTY.items():           # what a guard of another path (or one not run) leaves
        cycle.setdefault(key, empty())
    d = cycle["decision"]
    if not isinstance(d, dict):                 # nothing to hold: raised, never a guard run on it
        raise TypeError(f"the decision of the path {path!r} is not a mapping: {type(d).__name__}")
    for g in guards:
        if absent := missing(g, cycle):
            _held_for(d, g, absent)
            continue
        value = g(*(cycle[k] for k in g.reads))
        if g.out:
            cycle[g.out] = value
    return cycle


def refusal(path: str, context: dict) -> str | None:
    """The first refusal of a gesture's `path` on `context`, in the table's order, or None."""
    for g in order(path):
        if absent := missing(g, context):
            return f"{', '.join(absent)} missing for the guard '{g.name}': refused."
        if why := g(*(context[k] for k in g.reads)):
            return why
    return None
