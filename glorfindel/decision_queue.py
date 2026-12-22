"""The watch's decision queue, bounded (SEC-A2, #631; audit of 06/11, V-03 and V-13).

Every detection the RulePoller dispatches waits in its VM's queue for a decision, and a decision
of the data plane is a call to the model (one in `human_only`, up to `decision_draws` when a
disruptive action would run alone). A row aggregated by its text columns is one detection per
value: a local account on a watched VM that writes lines with twenty new addresses each pass made
twenty detections per pass — 720 decisions an hour on one VM, ~2 160 calls, and a real ransomware
detection waited behind them for hours. Four bounds, before any call to the model:

- **the queue of a VM is bounded** (`QUEUE_MAX`): beyond, the least grave and newest detection
  waiting — or the one that comes, if it is no graver — leaves the queue; it gets a card without a
  decision of the model, said on the watch's console and counted on that card, never in silence.
  A detection of a grave technique (`GRAVE_TTPS`) never leaves it for another (SEC-E): it enters a
  queue full of critical ones, the newest of them leaves;
- **the gravest first** (`gravity`): a critical detection, then one of a grave technique
  (`GRAVE_TTPS`), then the others — each class first come, first served; a grave detection never
  waits behind a lower one (only behind the cycle in flight: its investigation, its draws, its
  action and its check, each bounded). Critical is the RulePoller's word only (a compromise,
  COR1, its rule's): a line of the runs/ channel never says it (SEC-E, V-08) — its class is its
  technique's;
- **one decision of the model per VM, rule, gravity and source in a window** (`DEDUP_WINDOW_S`),
  opened only by a decision that contained or put a card before a human: the other detections of
  that rule on that VM in the window are deduplicated — a card that names them, and no call. A
  critical one (COR1) too, whatever its address (SEC-E): the address is for the card;
- **a ceiling of distinct addresses** of the critical class per VM in a window
  (`CRITICAL_ADDRESSES`): beyond, a new address is a card, no call (SEC-E);
- **a ceiling of calls to the model per minute**, for the whole watch (`MODEL_CALLS_PER_MIN`),
  each class counted apart, draws included: the low class at most `LOW_CALLS_PER_MIN`, the grave
  ones — the critical ones with them (SEC-E) — the rest whatever the low class did. Beyond it a
  low detection is a card, never an action; a grave or a critical one waits in its queue until
  the room comes back.

The ceiling holds its bound (PRT1, #1060): a decision reserves, at its admission, every call it may
make (`reserve`: `decision_draws`, the first draw and the confirming ones of D-1, whatever its mode —
the mode, the readiness and the gates are read in `decide`, after the admission), counted while it
is in flight, and gives back, when it ends, what it did not make (`spent`, `calls_made`: one call in
human_only, or when a gate held the action before the draws) — the calls it made counted from its
end. The VMs' threads admitted together never pass the bound: at any moment the calls counted in the
last minute are at most `MODEL_CALLS_PER_MIN`, the low class's at most `LOW_CALLS_PER_MIN`, and the
grave ones keep the rest. A reserve is at most its class's room (a decision always fits in an empty
minute): with `GLORFINDEL_DECISION_DRAWS` above the grave ones' room (4), the draws beyond it are
counted after the decision, as before PRT1 — and so in `loop` (`GLORFINDEL_ENQUIRY`, ENQ5b), where a decision makes
its draws and its enquiry's N + 1 turns, 8 calls at the defaults, for a reserve cut to 6 (low) or 4 (grave): the
bound is then passed (about 16 calls a minute at 10, 24 at 12; ENQ7), the graves keep their room and the breaker
in dollars (PRT2) bounds the spend. What calls the model is counted (`calls_model`,
`MODEL_EVENTS`): a detection; an attack the monitoring missed (`detection_timeout`, a line of the
runs/ channel: its decision preserves the VM), counted and queued in its technique's class,
as any line of the channel — never grave by its event alone (SEC-E, V-08) — and never a card: beyond, it waits,
bounded by the channel's (`CHANNEL_QUEUED_PER_VM`) and its queue's (`QUEUE_MAX`); the release after a
verified restore (`recovery_complete`), counted and queued as a grave one whatever its technique —
never a card, it waits for its room, and never leaves its queue for another (`protected`); and a
rule proposal (`detection_missed`, an exercise:
counted as a low one; beyond, a card that says it was not made — nothing asks for it again). A call
that failed stays counted (the safe side); a decision of the code (an identity, the
control plane) takes no reserve, or gives it all back. `glorfindel respond`, run by hand, never passes
through the gate.

The bound of the critical class (SEC-E, #846), from these constants: one VM's critical detections
of one rule call the model at most `CRITICAL_ADDRESSES` times in a window — once, when the first
decision opens it —, each decision at most `decision_draws` calls, all inside the ceiling's room of
the grave class; and never one sends a detection of a grave technique out of a full queue.

What B3a's floor needs is never lost: a detection that confirms a fact on its VM (a brute force
that succeeded, a sudo to root) writes it on the VM's incident even when it is held, without
prolonging the incident (SEC-E); and once both are confirmed on the VM, its detection is never
held by the ceiling (one per pass of its rule and VM) — the dedup still holds it once a decision
opened the window (SEC-E, #644): the floor proposes, and its card is there. It is the only way past
the ceiling (PRT1), on a detection only: its calls are in the total — the low class gives way to
them —, never in the room of the grave ones; a line of the runs/ channel, once per VM and source in a
window.

Before this gate, the breaker in dollars (PRT2, #1160, glorfindel/model_budget.py, the watch's): what the
calls cost a day, judged before any reserve (`decide_or_card`, `budget`) — an ordinary beyond its budget is a
card, an exercise beyond its own a card that says the pause, a grave the code's path (its decision without
the model; `admit(code=True)`: the same pass, the dedup and the addresses hold it, never the ceiling, it makes
no call). The bounds above hold behind it unchanged.

The gate sorts (PRT3, #1308). Before the breaker, the exceptions a human accepted (glorfindel/gate_exceptions.py):
a detection of their VM, rule and motif set aside — no call, no card, counted and journaled, never silent; never a
grave one. And in the room of the grave ones, the decisions that wait are served in an order (`order_of`,
`DecisionGate._ahead`): **the gravity first, always** — a compromise (critical), then a grave technique, then the
rest —; at equal gravity **the VM's level** (`essential`, then `standard` and `quiet` together: the operator's
declaration, PRI1, never the model's estimate); then **the new before the already handled** (an incident open on
the VM for the same technique); then **the arrival**. After ORDER_AGE_S of waiting, only the gravity and the
arrival rank it: none starves. The order never admits beyond the room: it only makes a lower one wait a moment. It
ranks the real only: an exercise (`exercise_of`, PRT3b) never enters the waiting ones nor holds one back — it keeps
its lane and its part of the minute.

The real's part of each minute (PRT3b, #1316): an exercise (`exercise_of`, the envelope the breaker reads: an
injector's window *and* a zone `bench` or `twin`) never takes the graves' room — each of its calls counts in the
low class's, whatever its gravity (`_recent`) —, and takes at most `per_min − real_per_min` calls a minute
(`GLORFINDEL_MODEL_REAL_CALLS_PER_MIN`, 4 by default: the graves' room, a grave decision's largest reserve; from 4
to `per_min − 1`, read at the watch's start; anything else, the default). The real takes the whole minute: a real
grave always finds its room beside the exercises, whatever they took; a real ordinary shares the low class's
with them, and a part above 4 keeps it some of it. An exercise held by its part is a card if low and waits if
grave, as beyond the ceiling. The hold is said once an episode (`on_exercise_held`: an episode ends after
`EXERCISE_EPISODE_S` without a hold), never in silence, its card written by the call that held it once the gate's
lock is let go. An exercise reserves every call it may make (`DecisionGate.share`: its draws and its enquiry's
turns, never cut): one larger than its part never calls the model — a card, and the watch's start, say the
ceiling to set (`unreachable`). The ceiling itself may only go up (`GLORFINDEL_MODEL_CALLS_PER_MIN`, 10 at the
least, `calls_per_min`): the calls above 10 go to the low class's room, where the exercises count — the graves'
room stays 4, the real's.

A detection with no decision of the model is a card `undecided_detection` (`record_undecided`):
no action, no investigation, nothing in the memory; the card of a VM and a rule names the latest of
them, and how many there are, for each reason. Only what calls the model is held by these bounds:
a card of the control plane or of an identity is decided by the code (AL1, C2), never by the model.
"""
from __future__ import annotations

import itertools
import logging
import threading
import time
from collections import deque
from typing import Callable

log = logging.getLogger(__name__)

# The detections that may wait in one queue (a VM's, or a plane's): ~ten rules × five cards and a
# summary each pass is far below; a queue that fills is a burst, and it is said.
QUEUE_MAX = 50
# SEC-A2b: the detections a queue remembers as taken, with their number of arrival — the one a
# detection put back keeps. One worker takes from a queue, so one is in hand; a few, to spare.
TAKEN_KEPT = 8
# One decision of the model per VM, rule and gravity in this window; the others, a card that names
# them. Five minutes: the window of the shipped rules' queries is ten, a pass every thirty seconds.
DEDUP_WINDOW_S = 300.0
# Calls to the model per minute, for the whole watch; the low class takes at most LOW_CALLS_PER_MIN
# of them — the rest is the room of the grave ones.
MODEL_CALLS_PER_MIN = 10
LOW_CALLS_PER_MIN = 6
# PRT3b (#1316): the calls of each minute the exercises never take — at least the graves' room (the exercise
# counts in the low class's): 4 by default, up to the ceiling (10, CALLS_ENV) − 1.
REAL_CALLS_ENV = "GLORFINDEL_MODEL_REAL_CALLS_PER_MIN"
# PRT3b: the ceiling of calls a minute may be raised, never lowered — in `loop`, an exercise's decision needs its
# draws and its enquiry's turns (3 + 5 = 8), above the exercises' part at 10 (6).
CALLS_ENV = "GLORFINDEL_MODEL_CALLS_PER_MIN"
# What the start line, the card and the operator read when an exercise cannot reach the model.
UNREACHABLE = "exercises cannot reach the model in this enquiry mode"
# PRT3b: an episode of exercises held ends after this long without a hold — one card an episode, never one a
# minute during a campaign.
EXERCISE_EPISODE_S = 60.0
# The techniques whose detection is grave whatever its row: the data is being destroyed or is
# leaving — every minute counts. By technique, never by the rule's text: a copy in the client's
# layer keeps the gravity of the technique it detects.
GRAVE_TTPS = frozenset({"T1486", "T1485", "T1490", "T1041", "T1567"})
# SEC-E (#846): the distinct addresses of the critical class (COR1) that may call the model for one
# VM in a window (`DEDUP_WINDOW_S`) — two compromises from two addresses are both decided, a flood of
# forged addresses is not; beyond, a card that names them.
CRITICAL_ADDRESSES = 3
# The lines a card of `undecided_detection` names, the latest first (as AUD1's fold, FOLD_MAX);
# beyond, their number.
CARD_ROWS = 20

# PRT1 (#1060): the events whose decision calls the model — a detection (the RulePoller's, an attack's
# resolved), an attack the monitoring missed and the release after a restore (`decide`), a rule
# proposal (`propose_detection_rule`).
MODEL_EVENTS = frozenset({"detection", "detection_timeout", "recovery_complete", "detection_missed"})
# A grave detection held only by the reserves of the decisions in flight: looked at again this soon.
IN_FLIGHT_RECHECK_S = 5.0
# PRT3 (#1308): the order of the decisions that wait for the room of the grave ones (`DecisionGate._ahead`).
# One that ranks behind a waiting one due within ORDER_GRACE_S waits ORDER_RECHECK_S; a waiting one not back
# ORDER_STALE_S after its moment is gone (decided, carded, out of its queue); after ORDER_AGE_S of waiting, its
# level and its « already handled » no longer hold it back — never a grave one starved by the others.
ORDER_GRACE_S = IN_FLIGHT_RECHECK_S + 1.0     # a decision in flight ends within a recheck
ORDER_RECHECK_S = 0.5
ORDER_STALE_S = 5.0
ORDER_AGE_S = 120.0

CRITICAL, GRAVE, LOW = 0, 1, 2
_CLASS_WORD = {CRITICAL: "critical", GRAVE: "high", LOW: "low"}
# B3a's pair: both confirmed on a VM, its floor proposes isolate_vm whatever the model chose.
_FLOOR_PAIR = frozenset({"login_after_brute_force", "root_elevation"})


def grave_technique(data: dict) -> bool:
    """A detection of a technique of `GRAVE_TTPS` (its sub-technique included), whatever its row."""
    ttp = str(data.get("ttp") or "").upper()
    return ttp in GRAVE_TTPS or ttp.split(".", 1)[0] in GRAVE_TTPS


def gravity(data: dict) -> int:
    """The class a detection waits in: CRITICAL (the RulePoller's severity says so — a compromise,
    COR1, its rule's own word), GRAVE (a technique of `GRAVE_TTPS`), LOW (the others). The severity
    of another detection — a line of the runs/ channel, resolved (SEC-E, V-08) — is never read: its
    class is its technique's."""
    if from_rulepoller(data) and str(data.get("severity") or "").lower() == "critical":
        return CRITICAL
    if second_of(data):
        return LOW          # SEC-A3c: the second signal of the corroboration's wait, a compromise excepted
    if grave_technique(data):
        return GRAVE
    return LOW


def second_of(data: dict) -> str:
    """SEC-A3c (#1399): the entry of the corroboration's wait a second signal answers — its VM, its rule and its
    address (glorfindel/corroboration_wait.py) —, or "". Read from its verdict beside it, never from the signal."""
    try:
        from glorfindel.corroboration_wait import second
        s = second(data)
    except Exception:
        return ""
    return str(s["key"]) if s else ""


def _context(data: dict) -> dict:
    ctx = data.get("context")
    return ctx if isinstance(ctx, dict) else {}


def _row(data: dict) -> dict:
    raw = data.get("raw_signal") if isinstance(data.get("raw_signal"), dict) else {}
    row = raw.get("first_result_row") or raw.get("detected_data") or {}
    return row if isinstance(row, dict) else {}


def calls_model(data: dict) -> bool:
    """An event of `MODEL_EVENTS`, of the data plane: its decision is the model's. A card of the
    control plane or of an identity is decided by the code (AL1, C2)."""
    return data.get("event") in MODEL_EVENTS and _context(data).get("plane") not in ("control", "identity")


def call_class(data: dict) -> int:
    """The class a decision's calls count in, and its queue's (PRT1): the release after a verified
    restore as a grave one — never refused, it waits for its room —, a rule proposal (an exercise)
    as a low one, whatever its technique; any other, its gravity — an attack the monitoring missed
    (`detection_timeout`, from a line of the runs/ channel) too: in its technique's class, as any line of the channel —
    never grave by its event alone (SEC-E, V-08); beyond the ceiling, it waits all the same (`admit`)."""
    event = data.get("event")
    if event == "recovery_complete":
        return GRAVE
    if event == "detection_missed":
        return LOW
    return gravity(data)


def protected(item: tuple) -> bool:
    """What never leaves a full queue for another (SEC-E, PRT1): a detection of a grave technique,
    the release after a restore — never a rule proposal, a low one whatever its technique."""
    data = item[0]
    if data.get("event") == "detection_missed":
        return False
    return grave_technique(data) or data.get("event") == "recovery_complete"


def calls_made(data: dict, state, reserved: int) -> int:
    """The calls a decision made, read on its state (PRT1). What cannot be read keeps its reserve, the
    safe side: a cycle that failed (a call that failed stays counted; a graph that raised lost what it
    drew), a state that is none. A rule proposal: one when its author was asked (`proposed_rule`),
    none when it was skipped or blocked before. A decision: none when the model was never reached
    (`decision_model` unset: `decide` read an identity or the control plane in depth), else its draws
    (`decision_draws`: the first and the confirming ones of D-1), or the first alone, and the calls asked again
    when the answer had no tool, or to the fallback model after a refusal (NTC1, RFS1, `decision_asks`: beyond the
    reserve, counted once the decision ended)."""
    if not isinstance(state, dict) or state.get("cycle_error"):
        return reserved
    if data.get("event") == "detection_missed":
        return 1 if state.get("proposed_rule") is not None else 0
    turns = _enquiry_calls(state)            # ENQ5b: the turns its enquiry made, whatever became of decide
    if not state.get("decision_model"):
        return turns
    from glorfindel.decision_call import asked_again      # NTC1: an answer without the tool, asked again
    return max(1, len(state.get("decision_draws") or [])) + asked_again(state.get("decision_asks")) + turns


def enquiry_turns(data: dict) -> int:
    """The turns a decision's enquiry may make (ENQ5b, `GLORFINDEL_ENQUIRY=loop`: N + 1), else 0."""
    from glorfindel.enquiry import interrupteur
    return interrupteur.tours(data)


def _enquiry_calls(state: dict) -> int:
    enquete = state.get("enquete")
    calls = enquete.get("appels") if isinstance(enquete, dict) else 0
    return calls if isinstance(calls, int) and not isinstance(calls, bool) and calls > 0 else 0


def from_rulepoller(data: dict) -> bool:
    """A detection of the RulePoller: its synthetic run (`watch-<rule>-<ts>`) and its rule."""
    ctx = _context(data)
    return str(ctx.get("run_id") or "").startswith("watch-") and bool(ctx.get("rule_name"))


def facts_of(data: dict) -> list[str]:
    """What this detection confirms on its VM (B3a, `agent.confirmed_facts`)."""
    from glorfindel.agent import confirmed_facts
    try:
        return confirmed_facts(data)
    except Exception:
        return []


def _source(data: dict) -> str:
    from glorfindel.agent import _cycle_source
    return _cycle_source(data)[0]


def exercise_of(data: dict) -> bool:
    """PRT3b: an exercise in the breaker's reading (`model_budget.envelope_of`: its window and a zone `bench` or
    `twin`) — anything else, unread included, is the real."""
    from glorfindel.model_budget import EXERCISE, envelope_of
    try:
        return envelope_of(data)[0] == EXERCISE
    except Exception:
        return False


def calls_per_min(environ=None) -> int:
    """PRT3b: the ceiling of calls a minute (`CALLS_ENV`): an integer at least `MODEL_CALLS_PER_MIN`; unset,
    malformed or below it, `MODEL_CALLS_PER_MIN` — the setting only ever raises it, never takes room from the
    real."""
    import os
    raw = str((os.environ if environ is None else environ).get(CALLS_ENV) or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return MODEL_CALLS_PER_MIN
    return value if value >= MODEL_CALLS_PER_MIN else MODEL_CALLS_PER_MIN


def real_calls_per_min(per_min: int, low_per_min: int, environ=None) -> int:
    """PRT3b: the calls of each minute the exercises never take (`REAL_CALLS_ENV`): an integer from the graves'
    room (`per_min − low_per_min`) to `per_min − 1`; unset, malformed or outside, the graves' room — the safe
    default, every real grave's room kept."""
    import os
    floor = max(0, per_min - low_per_min)
    raw = str((os.environ if environ is None else environ).get(REAL_CALLS_ENV) or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return floor
    return value if floor <= value <= per_min - 1 else floor


def opens_window(state) -> bool:
    """A decision the dedup's window may stand on: it contained (an isolation or a block that ran,
    or the VM already contained) or it put a card before a human — never a cycle that failed, nor
    a decision with no action and no card (a decoy line judged « nothing » never hides the next)."""
    if not isinstance(state, dict) or state.get("cycle_error"):
        return False
    if state.get("escalate") or (state.get("outcome") or {}).get("status") == "escalated":
        return True
    # SEC-E: the floor's card (B3a) beside an action that ran alone, or a compromise's (COR1).
    if state.get("floor") or (state.get("outcome") or {}).get("compromise_card"):
        return True
    if (state.get("outcome") or {}).get("executed") and state.get("action") in ("isolate_vm", "block_suspicious_ip"):
        return True
    try:
        from glorfindel.agent import _contained_now
        return bool(_contained_now(state.get("signal") or {})[0])
    except Exception:
        return False


def order_of(data: dict, incidents=None, autonomy=None) -> tuple[int, int]:
    """PRT3 (#1308): what ranks a decision among the waiting ones of its class, after its gravity — (its VM's
    level: 0 `essential`, 1 `standard` and `quiet` together, the operator's declaration, never the model's
    estimate; already handled: 1 when an incident is open on the VM for the same technique, its rule's — the
    incident keeps the techniques, not the rules). What cannot be read ranks first: (0, 0), never later."""
    vm = str(data.get("resource_id") or "").rstrip("/").rsplit("/", 1)[-1]
    try:
        if autonomy is None:
            from glorfindel.config import load_glorfindel_config
            autonomy = load_glorfindel_config().autonomy
        from glorfindel.config import ESSENTIAL
        level = 0 if autonomy.level_of(vm) == ESSENTIAL else 1
    except Exception:
        level = 0
    try:
        inc = incidents.get_active(str(data.get("resource_id") or "")) if incidents is not None else None
        ttp = str(data.get("ttp") or "")
        handled = 1 if inc is not None and ttp and ttp in (inc.ttps or []) else 0
    except Exception:
        handled = 0
    return level, handled


class DecisionQueue:
    """A VM's queue: the gravest first, first come first served in a class; bounded.

    `put` never blocks: beyond `maxsize`, the least grave and newest waiting detection — or the one
    that comes, when it is no graver — is handed to `on_drop(item, why)`, which says it. A detection
    of a grave technique (`protect`, SEC-E) never leaves for another: it enters a full queue in the
    place of the least grave and newest of the others, and is the one that leaves only when every
    detection waiting is one too. `put_back` puts a detection back in its place, held until a moment
    (a grave one, the ceiling reached): meanwhile, the others are taken. Its place is the one it came
    in (SEC-A2b): put back, it keeps its number of arrival — first come, first served in its class,
    never behind one that came after it."""

    def __init__(self, maxsize: int | None = None,
                 on_drop: Callable[[tuple, str], None] | None = None,
                 classify: Callable[[tuple], int] | None = None,
                 protect: Callable[[tuple], bool] | None = None) -> None:
        self._max = QUEUE_MAX if maxsize is None else maxsize
        self._on_drop = on_drop
        # PRT1: a release after a restore waits as a grave one, and never leaves for another (`protected`).
        self._classify = classify or (lambda item: call_class(item[0]))
        self._protect = protect or protected
        self._heap: list[tuple[int, int, tuple]] = []
        self._held: dict[int, float] = {}
        self._seq = itertools.count()
        # SEC-A2b: the last detections taken, by identity, with their number of arrival — what
        # `put_back` gives back to the one it puts back. A few: one worker takes from a queue.
        self._taken: dict[int, tuple[int, int, tuple]] = {}
        self._cond = threading.Condition()
        self.dropped = 0

    def _enter(self, entry: tuple[int, int, tuple]):
        """Under the lock: the entry in, or the entry that leaves (None when none leaves)."""
        cls = entry[0]
        dropped = None
        if len(self._heap) >= self._max:
            # SEC-E: never a detection of a grave technique for another — the others leave first.
            others = [e for e in self._heap if not self._protect(e[2])]
            worst = max(others) if others else None
            if worst is not None and (self._protect(entry[2]) or cls < worst[0]):
                self._heap.remove(worst)
                self._held.pop(worst[1], None)
                self._heap.append(entry)
                dropped = worst
            else:
                dropped = entry
            self.dropped += 1
        else:
            self._heap.append(entry)
        self._cond.notify()
        return dropped

    def _said(self, dropped) -> None:
        if dropped is not None and self._on_drop is not None:
            self._on_drop(dropped[2], (
                f"This VM's queue already holds {self._max} detections: this one, of severity "
                f"{_CLASS_WORD.get(dropped[0], dropped[0])}, was dropped without a model decision"))

    def put(self, item: tuple) -> bool:
        """False when the item did not enter (the queue full, and it is no graver)."""
        entry = (self._classify(item), next(self._seq), item)
        with self._cond:
            dropped = self._enter(entry)
            if dropped is entry:
                self._held.pop(entry[1], None)
        self._said(dropped)
        return dropped is not entry

    def _arrival(self, item: tuple) -> int:
        """Under the lock: the number `item` came in with, when it was taken from this queue; a new
        one otherwise (an item never taken here comes in now)."""
        kept = self._taken.pop(id(item), None)
        return kept[1] if kept is not None and kept[2] is item else next(self._seq)

    def put_back(self, item: tuple, hold_s: float) -> bool:
        """`item` back in the queue at its place of arrival — before the ones of its class that came
        after it — not taken before `hold_s`."""
        cls = self._classify(item)
        with self._cond:
            entry = (cls, self._arrival(item), item)
            self._held[entry[1]] = time.monotonic() + max(0.0, hold_s)
            dropped = self._enter(entry)
            if dropped is entry:
                self._held.pop(entry[1], None)
        self._said(dropped)
        return dropped is not entry

    def _ready(self, now: float):
        ready = [e for e in self._heap if self._held.get(e[1], 0.0) <= now]
        return min(ready) if ready else None

    def get(self, timeout: float | None = None) -> tuple:
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while True:
                now = time.monotonic()
                entry = self._ready(now)
                if entry is not None:
                    self._heap.remove(entry)
                    self._held.pop(entry[1], None)
                    self._taken[id(entry[2])] = entry
                    while len(self._taken) > TAKEN_KEPT:
                        self._taken.pop(next(iter(self._taken)))
                    return entry[2]
                waits = [t - now for t in self._held.values()]
                if deadline is not None:
                    if now >= deadline:
                        raise TimeoutError("decision queue empty")
                    waits.append(deadline - now)
                self._cond.wait(min(waits) if waits else None)

    def qsize(self) -> int:
        with self._cond:
            return len(self._heap)

    def task_done(self) -> None:
        """Kept for the worker written for `queue.Queue`."""


class DecisionGate:
    """What may call the model now: the dedup by VM, rule, gravity and source, and the ceiling of
    calls per minute — for every queue of the watch. `admit` reserves every call a decision may make
    (PRT1); `spent` gives back what it did not make, and opens the dedup's window when the decision
    contained or put a card before a human."""

    def __init__(self, *, window_s: float | None = None, per_min: int | None = None,
                 low_per_min: int | None = None, clock: Callable[[], float] = time.monotonic,
                 wall_clock: Callable[[], float] = time.time) -> None:
        self.window_s = DEDUP_WINDOW_S if window_s is None else window_s
        self.per_min = calls_per_min() if per_min is None else per_min
        # PRT3b: a ceiling raised gives its calls to the low class's room (where the exercises count): the graves'
        # room stays MODEL_CALLS_PER_MIN − LOW_CALLS_PER_MIN, the real's.
        self.low_per_min = (LOW_CALLS_PER_MIN + max(0, self.per_min - MODEL_CALLS_PER_MIN)
                            if low_per_min is None else low_per_min)
        self._clock = clock
        # UND1: the hour a card says (`dedup_of.at`) — never `clock`, a monotonic count that dates nothing.
        self._wall = wall_clock
        self._lock = threading.Lock()
        # key → (when, the decision that opened the window: `decided_of`, UND1 — the card's alone)
        self._decided: dict[tuple, tuple[float, dict]] = {}
        self._floored: dict[tuple, float] = {}
        # SEC-E: (VM, source) → {address: moment} of the critical detections admitted in a window.
        self._addresses: dict[tuple, dict[str, float]] = {}
        # (moment, low class?, floor?) of each call made in the last minute, counted from the end of
        # its decision; the floor's apart, never in the room of the others (PRT1).
        self._calls: deque[tuple[float, bool, bool]] = deque()
        # PRT1: ticket → (reserve, low class?, floor?) of each decision in flight — counted until it
        # ends, however long it takes.
        self._reserved: dict[int, tuple[int, bool, bool]] = {}
        self._tickets = itertools.count(1)
        # PRT3: the decisions of the grave room sent back to wait — ident → [rank, due, first, seq].
        self._waiting: dict[tuple, list] = {}
        self._wait_seq = itertools.count()
        # PRT3b: the exercises' part — their calls of the last minute, their reserves in flight (by ticket);
        # an exercise counts in the low class's room (`_reserved`, `_calls`: low), never the graves'.
        self.real_per_min = real_calls_per_min(self.per_min, self.low_per_min)
        self._ex_calls: deque[float] = deque()
        self._ex_reserved: dict[int, int] = {}
        self._ex_last_held = float("-inf")
        self.on_exercise_held: Callable[[str], None] | None = None

    def _key(self, data: dict) -> tuple:
        # SEC-A3c (#1399): a second signal of the corroboration's wait is keyed by its VM, rule and address too —
        # never folded into the decision of the first, which opened the window of its VM, rule and gravity.
        second = second_of(data)
        return self._key_of(data) + (second,) if second else self._key_of(data)

    @staticmethod
    def _key_of(data: dict) -> tuple:
        # SEC-E (V-02): by VM, rule, gravity and source — a compromise (COR1) too, whatever its
        # address: an address is for the card, never a new decision.
        return (str(data.get("resource_id") or "").lower(), str(_context(data).get("rule_name") or ""),
                gravity(data), _source(data))

    def _address_refused(self, data: dict, key: tuple, now: float) -> str:
        """SEC-E (V-02): why a critical detection's address may not call the model — "" when it may.
        At most `CRITICAL_ADDRESSES` distinct addresses per VM and source in a window."""
        addr = str(_row(data).get("SourceIP") or "")
        seen = self._addresses.setdefault((key[0], key[3]), {})
        for a in [a for a, t in seen.items() if now - t >= self.window_s]:
            del seen[a]
        if addr in seen or len(seen) < CRITICAL_ADDRESSES:
            return ""
        return (f"{len(seen)} distinct addresses already received a model decision for a compromise on this VM "
                f"in the past {int(self.window_s)} s (limit {CRITICAL_ADDRESSES}): this address is listed on the "
                "card without a model call")

    def _admitted(self, data: dict, key: tuple, now: float) -> None:
        if key[2] == CRITICAL:
            self._addresses.setdefault((key[0], key[3]), {})[str(_row(data).get("SourceIP") or "")] = now

    def _recent(self, now: float) -> tuple[int, int, int]:
        """(the calls of the last minute and the reserves in flight, the low class's, the floor's).
        The floor's are in the total — the low class gives way to them — and never in the room of
        the grave ones (PRT1)."""
        while self._calls and self._calls[0][0] <= now - 60.0:
            self._calls.popleft()
        held = [(1, low, floor) for _, low, floor in self._calls]
        held += list(self._reserved.values())
        n = sum(r for r, _, _ in held)
        return n, sum(r for r, low, fl in held if low and not fl), sum(r for r, _, fl in held if fl)

    def reserve(self, data: dict, cls: int) -> int:
        """The calls a decision may make (PRT1): a rule proposal, one; a decision of `decide`,
        `decision_draws` (malformed: one — every disruptive action held, no draw), whatever its mode:
        read in `decide`, after the admission. Never more than its class's room — a decision always
        fits in an empty minute —, never less than one."""
        if data.get("event") == "detection_missed":
            return 1
        from glorfindel.config import decision_draws
        room = self.low_per_min if cls == LOW else self.per_min - self.low_per_min
        if turns := enquiry_turns(data):     # ENQ5b: a decision with an enquiry reserves its turns too
            return max(1, min((decision_draws() or 1) + turns, room))
        return max(1, min(decision_draws() or 1, room))

    @staticmethod
    def share(data: dict) -> int:
        """The calls a decision may make, whatever its class's room (PRT2: its share of the budget in
        dollars, which passes once it is admitted): a rule proposal one, a decision `decision_draws`."""
        if data.get("event") == "detection_missed":
            return 1
        from glorfindel.config import decision_draws
        return max(1, decision_draws() or 1) + enquiry_turns(data)      # ENQ5b: and its enquiry's turns

    def room_in(self) -> float:
        """Seconds until a call of the last minute ages out (at least one tenth) — at most
        `IN_FLIGHT_RECHECK_S` while a decision is in flight: its end may give its reserve back."""
        with self._lock:
            return self._room_in(self._clock())

    def _room_in(self, now: float) -> float:
        soon = IN_FLIGHT_RECHECK_S if self._reserved else 60.0
        if not self._calls:
            return 0.1 if not self._reserved else soon
        return max(0.1, min(soon, 60.0 - (now - self._calls[0][0])))

    # ── PRT3: the order of the waiting ones ──────────────────────────────────────────────────────

    @staticmethod
    def _ident(data: dict) -> tuple:
        return (str(data.get("resource_id") or "").lower(), str(data.get("signal_id") or ""),
                str(data.get("event") or ""), str(data.get("timestamp") or ""),
                str(_context(data).get("rule_name") or ""))

    def _rank(self, ident: tuple, cls: int, order: tuple | None, now: float) -> tuple:
        """(gravity, level, already handled, arrival): the gravity first, always; the level and « already
        handled » no longer count after ORDER_AGE_S of waiting."""
        entry = self._waiting.get(ident)
        first, seq = (entry[2], entry[3]) if entry else (now, next(self._wait_seq))
        level, handled = (0, 0) if order is None or now - first >= ORDER_AGE_S else order
        return (cls, level, handled, seq), first

    def _waits(self, ident: tuple, rank: tuple, first: float, due: float) -> None:
        self._waiting[ident] = [rank, due, first, rank[3]]

    def _ahead(self, ident: tuple, rank: tuple, now: float) -> int:
        """The waiting ones ranked before this decision and due within ORDER_GRACE_S. One not back ORDER_STALE_S
        after its moment holds no other, but keeps its arrival and its age for ORDER_AGE_S more: back late, it
        is still the one that waited (review of PRT3); only then is it gone."""
        for k in [k for k, w in self._waiting.items() if now > w[1] + ORDER_STALE_S + ORDER_AGE_S]:
            del self._waiting[k]
        return sum(1 for k, w in self._waiting.items()
                   if k != ident and w[0] < rank and w[1] <= now + ORDER_GRACE_S and now <= w[1] + ORDER_STALE_S)

    # ── PRT3b: the real's part of each minute ────────────────────────────────────────────────────

    def said(self) -> str:
        """One line for the watch's start: the ceiling, and what of it the exercises never take."""
        return (f"model ceiling: {self.per_min} calls a minute, at most {self.low_per_min} for the low ones, where "
                f"the exercises count; {self.real_per_min} kept for the real (the exercises at most "
                f"{self.per_min - self.real_per_min}, {REAL_CALLS_ENV}; the ceiling, {CALLS_ENV})")

    def unreachable(self, data: dict | None = None) -> str:
        """Why an exercise's decision cannot reach the model in the current enquiry mode — its share (its draws
        and its enquiry's turns) above the exercises' part —, with the ceiling to set; "" when it can."""
        share = self.share(data or {"event": "detection", "context": {}})
        part = self.per_min - self.real_per_min
        if share <= part:
            return ""
        return (f"{UNREACHABLE}: an exercise decision needs {share} calls, their part is {part}; raise "
                f"{CALLS_ENV} to at least {self.real_per_min + share}")

    def _ex_recent(self, now: float) -> int:
        """Under the lock: the exercises' calls of the last minute and their reserves in flight."""
        while self._ex_calls and self._ex_calls[0] <= now - 60.0:
            self._ex_calls.popleft()
        return len(self._ex_calls) + sum(self._ex_reserved.values())

    def _exercise_part(self, data: dict, cls: int, confirmed: list[str], now: float,
                       said: list) -> tuple[int, tuple | None]:
        """Under the lock: (its reserve, held or None) — an exercise in the low class's room whatever its
        gravity, and within its part of the minute (`per_min − real_per_min`), B3a's floor included: the floor
        passes the low class's room, never the real's part. Its reserve is its share (`share`: every call it may
        make, never cut), so the part is never passed: one larger than the part never fits — a card, whatever
        its gravity. Held by its part: a card if low, waits if grave; by the low ones' room or the ceiling, as
        any detection (`ceiling`, or waits). Said once an episode (`_held`), by this call: its notice in `said`."""
        part = self.per_min - self.real_per_min
        share = self.share(data)
        n, low, _fl = self._recent(now)
        ex = self._ex_recent(now)
        floor = cls == LOW and data.get("event") == "detection" and _FLOOR_PAIR <= set(confirmed) | set(facts_of(data))
        waits = cls != LOW or data.get("event") == "detection_timeout"
        if share > part:
            kind, why = "exercise_share", self.unreachable(data)
        elif ex + share > part:
            kind, why = ("wait" if waits else "exercise_share"), (
                f"the exercises' part of the model ceiling reached ({ex} exercise call(s) in the last minute, "
                f"decisions in flight included; this one reserves {share}; at most {part} for the exercises, "
                f"{self.real_per_min} kept for the real)")
        elif not floor and (low + share > self.low_per_min or n + share > self.per_min):
            kind, why = ("wait" if waits else "ceiling"), (
                f"model ceiling reached for an exercise ({n} in the last minute, decisions in flight included, {low} "
                f"of them in the low ones' room, where every exercise counts; this one reserves {share}; at most "
                f"{self.low_per_min})")
        else:
            return share, None
        self._held(why, now, said)
        return share, (kind, why, 0)

    def _held(self, why: str, now: float, said: list) -> None:
        """Under the lock: an exercise held — its notice in this call's `said`, once an episode (an episode ends
        after `EXERCISE_EPISODE_S` without a hold). Never a field of the gate: the notice is the call's own."""
        if now - self._ex_last_held >= EXERCISE_EPISODE_S:
            said.append(why)
        self._ex_last_held = now

    def _say_held(self, said: list) -> None:
        """Outside the lock: this call's notice of an exercise held, said — its card may wait on a webhook, the
        gate never does."""
        for why in said:
            log.warning("decision gate: %s", why)
            try:
                if self.on_exercise_held is not None:
                    self.on_exercise_held(why)
            except Exception as exc:
                log.warning("decision gate: the exercise held not said on a card (%s)", exc)
        said.clear()

    def _floor(self, data: dict, confirmed: list[str], now: float) -> bool:
        """B3a's pair confirmed on the VM with this detection's facts: never held by the ceiling —
        once per pass of its rule and VM (its moment). The dedup still holds it (SEC-E, #644): once a
        decision opened the window, the floor's card is there. A detection only, as `decide`'s floor
        (PRT1): never a release, a rule proposal, an attack the monitoring missed. Not the
        RulePoller's (a line of the runs/ channel): once per VM and source in a window."""
        if data.get("event") != "detection":
            return False
        if not _FLOOR_PAIR <= set(confirmed) | set(facts_of(data)):
            return False
        vm = str(data.get("resource_id") or "").lower()
        key = ((vm, str(_context(data).get("rule_name") or ""), str(data.get("timestamp") or ""))
               if from_rulepoller(data) else (vm, "", _source(data)))
        at = self._floored.get(key)
        if at is not None and now - at < self.window_s:
            return False
        self._floored[key] = now
        for k in [k for k, t in self._floored.items() if now - t >= self.window_s]:
            del self._floored[k]
        return True

    def admit(self, data: dict, confirmed: list[str] | None = None, *, code: bool = False,
              order: tuple | None = None) -> tuple[str, str, int]:
        """`_admit`; then, the gate's lock let go, the exercise this call held said (PRT3b, `_say_held`). `order`:
        PRT3's rank among the real graves that wait (`order_of`); an exercise is never ranked, it keeps its part."""
        said: list = []
        try:
            return self._admit(data, confirmed, code=code, order=order, said=said)
        finally:
            self._say_held(said)

    def _admit(self, data: dict, confirmed: list[str] | None = None, *, code: bool = False,
               order: tuple | None = None, said: list | None = None) -> tuple[str, str, int]:
        """("", "", ticket) when the detection may call the model — its reserve counted (`reserve`,
        PRT1) until `spent(data, state, ticket)` —; else (kind, why, 0): `same_pass`, `dedup`,
        `addresses`, `ceiling` — a card —, or `wait` — a grave or a critical one, or a release after
        a restore, the ceiling reached: back in its queue until the room comes back. What does not
        call the model reserves nothing: ("", "", 0). `confirmed`: what the VM's incident holds, live.
        `code` (PRT2): the decision goes the code's path, the budget in dollars refused its calls — the
        same pass, the dedup and the addresses hold it as before; the ceiling never (it makes no call):
        ("", "", 0). `order` (PRT3, `order_of`): in the room of the grave ones, a decision ranked behind one that
        waits for it, due soon, waits too — ("order", why, 0); the floor of B3a and the code's path never."""
        if not calls_model(data):
            return "", "", 0
        # V-13: the older lines of a pass, named beside its newest — never the model's. SEC-A2b: only
        # the RulePoller's lines say so; a line of another source with `card_only` goes the usual way.
        if from_rulepoller(data) and _context(data).get("card_only"):
            return "same_pass", str(_context(data)["card_only"]), 0
        now = self._clock()
        key = self._key(data)
        cls = call_class(data)
        exercise = exercise_of(data)        # PRT3b: the real's part of the minute never taken
        with self._lock:
            if from_rulepoller(data):
                at, _of = self._decided.get(key) or (None, None)
                if at is not None and now - at < self.window_s:
                    return "dedup", (
                        f"Duplicate detection: rule {key[1]} already received a model decision on this VM "
                        f"{int(now - at)} s ago for a detection of the same severity "
                        f"(one per window of {int(self.window_s)} s)"), 0
                if cls == CRITICAL:
                    why = self._address_refused(data, key, now)
                    if why:
                        return "addresses", why, 0
            if code:
                self._admitted(data, key, now)
                return "", "", 0
            reserve = self.reserve(data, cls)
            if exercise:
                reserve, held = self._exercise_part(data, cls, confirmed or [], now, [] if said is None else said)
                if held:
                    return held
            floor = True
            if not self._floor(data, confirmed or [], now):
                floor = False
                n, low, fl = self._recent(now)
                if cls == LOW:
                    limit = self.low_per_min
                    full = low + reserve > limit or n + reserve > self.per_min
                else:
                    # SEC-E (V-02): a critical one counts as a grave one — the room reserved, finite.
                    limit = self.per_min
                    full = n + reserve > limit and (n - low - fl) + reserve > self.per_min - self.low_per_min
                ident = self._ident(data)
                # PRT3, PRT3b: the order ranks the real graves only — an exercise keeps its lane and its part,
                # never in `_waiting`, never ahead of the real nor held behind it by the order.
                ordered = cls != LOW and not exercise
                rank, first = self._rank(ident, cls, order, now) if ordered else ((), now)
                if full:
                    what = ("Rule proposal skipped (limit reached): rerun the scenario — "
                            if data.get("event") == "detection_missed" else "")
                    # PRT1: an attack the monitoring missed is never a card — it waits, in its class.
                    waits = cls != LOW or data.get("event") == "detection_timeout"
                    if ordered:
                        self._waits(ident, rank, first, now + self._room_in(now))     # PRT3: ranked
                    return ("wait" if waits else "ceiling"), (
                        f"{what}Model call limit reached ({n} in the past minute, "
                        f"including decisions in progress, of which {low} are low severity; this detection reserves "
                        f"{reserve}; limit {limit} for a detection of severity {_CLASS_WORD[cls]})"), 0
                if ordered and (ahead := self._ahead(ident, rank, now)):
                    self._waits(ident, rank, first, now + ORDER_RECHECK_S)
                    return "order", (
                        f"ranked behind {ahead} decision(s) waiting for the room of the grave ones before it "
                        "(the gravity, then the VM's level, then the already handled, then the arrival)"), 0
            self._waiting.pop(self._ident(data), None)       # PRT3: admitted, it waits no more
            self._admitted(data, key, now)
            ticket = next(self._tickets)
            self._reserved[ticket] = (reserve, cls == LOW or exercise, floor)
            if exercise:                    # PRT3b: in its part too
                self._ex_reserved[ticket] = reserve
            return "", "", ticket

    def spent(self, data: dict, state: dict | None, ticket: int = 0) -> None:
        """A decision ended (PRT1): its reserve given back, the calls it made (`calls_made`) counted
        from now — the safe side: never before they were made; and the dedup's window, opened by a
        decision that contained or put a card before a human. Its ticket first: a reserve is never
        left in flight, whatever its data became — taken and its calls counted under one lock: the
        decision is never counted nowhere (what reads files, the window and the key, before it)."""
        of = self._decided_of(data, state)     # UND1: for a card, out of the lock — never what opens the window
        model = calls_model(data)
        opens = model and from_rulepoller(data) and opens_window(state)
        key = self._key(data) if opens else None
        now = self._clock()
        with self._lock:
            held = self._reserved.pop(ticket, None) if ticket else None
            if held is None and not model:
                return
            exercise = self._ex_reserved.pop(ticket, None) if ticket else None     # PRT3b: in its part
            reserve, low, floor = held or (0, call_class(data) == LOW, False)
            used = calls_made(data, state, reserve)
            self._calls.extend([(now, low, floor)] * used)
            if exercise is not None:        # PRT3b: the calls it made, in the exercises' part
                self._ex_calls.extend([now] * used)
            if key is not None:
                self._decided[key] = (now, of)
                for k in [k for k, (t, _of) in self._decided.items() if now - t >= self.window_s]:
                    del self._decided[k]

    def _decided_of(self, data: dict, state) -> dict:
        """UND1: `decided_of` at the wall clock's hour, out of the lock — a field for display only, which never
        touches the window: whatever it raises, {} and the window opens all the same."""
        try:
            return decided_of(data, state, self._wall())
        except Exception:
            log.debug("UND1: the decision of a window not said", exc_info=True)
            return {}

    def followed(self, data: dict) -> dict | None:
        """UND1: the decision whose window holds this detection (`decided_of`), for its card — None when none
        does, or when it could not be said. Read only: never the dedup's key, nor its window. Read after
        `admit`, under a lock of its own: the window may have closed in between (None), or another decision of
        the same key opened it again (that one's)."""
        now = self._clock()
        with self._lock:
            at, of = self._decided.get(self._key(data)) or (None, None)
        return dict(of) if of and at is not None and now - at < self.window_s else None


def decided_of(data: dict, state, at: float) -> dict:
    """UND1 (#2040): the decision that opened a dedup's window, as its cards say it — its signal, when it
    ended (`at`: seconds since the epoch, a wall clock's — `time.time`, never `time.monotonic`), its action, whether it ran, the address its row named. The key stays (VM, rule, gravity,
    source): a second address in the window is deduplicated all the same (SEC-E, V-02), and its card says
    which address the decision was about."""
    from datetime import datetime, timezone
    from glorfindel.card_rows import source_of
    state = state if isinstance(state, dict) else {}
    out = state.get("outcome") if isinstance(state.get("outcome"), dict) else {}
    return {"signal_id": str(data.get("signal_id") or "")[:200],
            "at": datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds"),
            "action": str(state.get("action") or "")[:64], "executed": bool(out.get("executed")),
            "address": source_of(_row(data))}


# ── The card without a decision of the model ──────────────────────────────────────────────────

_SEEN_LOCK = threading.Lock()
# (vm, rule, source) → the latest detections without a decision, the count of each reason, and the card's
# entries, one per address (UND1, `rows`, `card_rows.Kept`).
_SEEN: dict[tuple, tuple] = {}
# UND1 (r3): one lock per key of `_SEEN`, made under `_SEEN_LOCK` and never dropped, as no entry of `_SEEN` is:
# one per (vm, rule, source), bounded as `_SEEN` is. Held by `record_undecided` from reading the entries to
# replacing them, the card's writing included: the worker of a VM's queue and the thread reading the signals (a
# full queue, `Dispatcher._left`) never write one key's card at once — two keys never wait for each other. Its
# order: this lock first, then `_SEEN_LOCK` or the store's (`escalations`), each taken and let go under it; never
# this lock under one of them.
_KEY_LOCKS: dict[tuple, threading.Lock] = {}


def _key_lock(key: tuple) -> threading.Lock:
    """UND1 (r3): the lock of one key of `_SEEN`, made the first time it is asked for."""
    with _SEEN_LOCK:
        lock = _KEY_LOCKS.get(key)
        if lock is None:
            lock = _KEY_LOCKS[key] = threading.Lock()
        return lock


_KIND_WORD = {"dedup": "duplicates", "same_pass": "same pass", "ceiling": "over the limit",
              "full": "queue full", "addresses": "addresses over the limit",
              # PRT2: the budget in dollars (glorfindel/model_budget.py).
              "budget": "over the budget for real detections", "exercise_budget": "exercise paused (budget)",
              "provider_limit": "provider limit",
              # PRT3b: an exercise held by its part of the minute, the real's kept.
              "exercise_share": "exercise beyond its part of the ceiling"}

_LABEL_COLUMNS = ("SourceIP", "CallerIpAddress", "IPAddress", "LoginAccount", "Account", "TargetAccount",
                  "UserName", "AuditCommand", "SyslogMessage")


def row_label(row: dict) -> str:
    """One line for a row on a card: its time and the columns that tell it apart, cut short. UND1: its
    attempts (`FailedAttempts=`) and its VM's name (`VM=`, `card_rows.vm_name`) after the addresses — never
    the `_ResourceId` cut at 120 characters, which ended before the name."""
    if not isinstance(row, dict):
        return ""
    from glorfindel.card_rows import attempts_of, vm_name
    parts = [str(row.get("TimeGenerated") or "")] if row.get("TimeGenerated") else []
    for col in _LABEL_COLUMNS:
        v = row.get(col)
        if isinstance(v, str) and v:
            parts.append(f"{col}={v[:120]}")
        if col == "IPAddress":
            if (n := attempts_of(row)) is not None:
                parts.append(f"FailedAttempts={n}")
            if vm := vm_name(row):
                parts.append(f"VM={vm}")
    if not parts:
        parts = [f"{k}={v[:60]}" for k, v in sorted(row.items())
                 if isinstance(v, str) and v][:4]
    return " ".join(parts)[:300]


def row_labels(row: dict) -> tuple[list[str], int]:
    """The rows a signal carries, one line each, and how many they are: its own, or — a summary
    (SEC2, V-13) — each row it names, at most `CARD_ROWS`, then how many it leaves out."""
    if not isinstance(row, dict):
        return [], 1
    omitted = row.get("OmittedRows")
    if not isinstance(omitted, list) or not omitted:
        return [row_label(row)], 1
    labels = [row_label(r) for r in omitted[:CARD_ROWS]]
    try:
        total = max(int(row.get("OmittedCount") or 0), len(omitted))
    except (TypeError, ValueError):
        total = len(omitted)
    if total > len(labels):
        labels.append(f"… and {total - len(labels)} more line(s)")
    return labels, total


_UNDECIDED_STEPS = (
    "Read the lines listed on the card: each is a detection the model did not see.",
    "A burst of lines forged by a local VM account is deduplicated this way: "
    "identify who wrote them and find the real detection among them.",
    "Act manually if any detection requires it: an undecided detection triggers no automatic action, "
    "and this card proposes none.",
)
# PRT1: a rule proposal beyond the ceiling is not made, and nothing asks for it again.
_MISSED_STEPS = (
    "No rule was proposed: the model call limit was reached, and nothing retries the proposal.",
    "Rerun the exercise scenario when the watch is quieter: its missed detection will request a rule proposal again.",
    "Or write the rule manually in the client layer for the technique listed on the card.",
)
# PRT2: a detection the budget in dollars, or the provider's limit, kept from the model.
_BUDGET_STEPS = (
    "Read the detection: the model did not see it because the daily budget was reached. "
    "No action was taken.",
    "Act manually if the detection requires it. The budget resets at midnight UTC. To raise it, set the "
    "GLORFINDEL_MODEL_* variables and restart the watch (docs/operations.md).",
    "A paused exercise resumes with the next day's budget. Real detections never wait for an exercise.",
)
_BUDGET_KINDS = ("budget", "exercise_budget")
# MBC2c (P5, P10): the provider's limit — a short cool-down, never the day's budget: nothing waits for tomorrow, no
# variable of Eregion raises it.
_PROVIDER_STEPS = (
    "Read the detection: the model did not see it because the model provider refused a call for its limit. "
    "No action was taken.",
    "The watch slows down for a short while: 30 s, doubled at each limit again, at most 5 min; it calls the "
    "model again once the cool-down ends, and a call served ends it.",
    "If it comes back, check the limits at the provider for the key's organisation or workspace: its rate, its "
    "spend cap, its credit. Nothing to raise in Eregion.",
    "Act manually if the detection requires it.",
)
# PRT3b: an exercise held by its part of the minute — said once an episode.
_SHARE_STEPS = (
    "Nothing to do for the real: its part of each minute stays free; the exercises go on when the minute "
    "empties.",
    "A low exercise detection held has its card undecided_detection (\"exercise beyond its part of the "
    "ceiling\"); a grave one waits in its queue.",
    "Widen the real's part if that is wanted: GLORFINDEL_MODEL_REAL_CALLS_PER_MIN (from 4 to the ceiling - 1, "
    "the ceiling 10 or GLORFINDEL_MODEL_CALLS_PER_MIN), then restart "
    "the watch (docs/operations.md, the model's budget in the watch).",
)


# PRT3b: an exercise that cannot reach the model in this enquiry mode — what to set, never to wait.
_UNREACHABLE_STEPS = (
    "Nothing to do for the real: its part of each minute stays whole.",
    f"Raise {CALLS_ENV} to the value the card gives (in host.env on Imladris), then restart the watch "
    "(docs/operations.md, the model's budget in the watch).",
)


def say_exercise_held(why: str, *, dry_run: bool = False, clock: Callable[[], float] = time.time) -> str:
    """PRT3b: the card that says an exercise is held by its part of the minute (`model_budget_tripped`, no
    VM) — once an episode, `DecisionGate.on_exercise_held`; or that no exercise can reach the model in this
    enquiry mode (`UNREACHABLE`: the ceiling to set, at the start and once an episode). Its id, or "" in
    dry-run."""
    if dry_run:
        return ""
    from glorfindel import escalations
    from glorfindel.model_budget import TYPE
    if why.startswith(UNREACHABLE):
        return escalations.record(
            signal_id=f"model-exercise-unreachable-{int(clock())}", resource_id="", action="", escalation_type=TYPE,
            reason=(f"The exercises' part of the model ceiling — {why}. No exercise decision calls the model until "
                    "the ceiling is raised; each becomes a card. The real keeps its part and goes through."),
            suggested_steps=list(_UNREACHABLE_STEPS))
    return escalations.record(
        signal_id=f"model-exercise-share-{int(clock())}", resource_id="", action="", escalation_type=TYPE,
        reason=(f"The exercises' part of the model ceiling — {why}. Until the minute empties, a grave exercise "
                "detection waits in its queue, a low one becomes a card; the real keeps its part and goes through. "
                "Said once an episode."),
        suggested_steps=list(_SHARE_STEPS))


def record_undecided(data: dict, kind: str, why: str, *, dry_run: bool = False,
                     dedup_of: dict | None = None) -> str:
    """A detection that does not call the model (dedup, ceiling, queue full): a card
    `undecided_detection`, no action — one per VM and rule, naming its latest detections
    (`CARD_ROWS`) and how many there are for each reason. Its id, or "" in dry-run.

    UND1 (#2040), for the console, display only — never the dedup's key, never what the model reads: the
    card's `rows`, one entry per address, its latest detection as `card_rows.view` says it (its source,
    attempts, VM, and the login the correlation saw, `login` written plain), at most `card_rows.ROWS_MAX`, the
    newest first, and `rows_omitted`, what the bound left out (`card_rows.Kept`); and `dedup_of`, the decision
    whose window held a duplicate (`DecisionGate.followed`), when there is one. `CARD_ROWS` bounds the text.
    The entries are one card's (`Kept.card`): a card written that is another — opened after one judged, or of
    another attribution — takes this detection's alone, and holds them from now on (r2). One key's card is
    written by one thread at once (`_key_lock`, r3): its entries are never lost nor mixed between two threads."""
    from glorfindel.agent import _cycle_source
    source, exercise_run = _cycle_source(data)
    key = (str(data.get("resource_id") or "").lower(), str(_context(data).get("rule_name") or ""), source)
    with _key_lock(key):
        return _undecided(data, kind, why, key, exercise_run, dry_run=dry_run, dedup_of=dedup_of)


def _undecided(data: dict, kind: str, why: str, key: tuple, exercise_run: str, *, dry_run: bool,
               dedup_of: dict | None) -> str:
    """`record_undecided`, its key's lock held: from reading its entries to replacing them."""
    ctx = _context(data)
    rule = str(ctx.get("rule_name") or "")
    raw = data.get("raw_signal") if isinstance(data.get("raw_signal"), dict) else {}
    row = raw.get("first_result_row") or raw.get("detected_data") or {}
    labels, n = row_labels(row)
    from glorfindel import card_rows
    entries, unread = card_rows.views(row, card_rows.carried(data), kind)
    from glorfindel.agent import _card_attribution, _card_target
    source = key[2]
    fresh = card_rows.Kept()            # UND1 (r2): this detection alone — a card it opens holds no other's
    fresh.add(entries, unread)
    with _SEEN_LOCK:
        seen = _SEEN.get(key)
        if seen is None:
            seen = _SEEN[key] = (deque(maxlen=CARD_ROWS + 1), {}, card_rows.Kept())
        latest, counts, kept = seen
        for label in reversed(labels or [""]):
            latest.appendleft(f"[{_KIND_WORD.get(kind, kind)}] {label}".strip())
        kept.add(entries, unread)
        counts[kind] = counts.get(kind, 0) + n
        named = list(latest)
        held, card = kept.said(), kept.card
        said = ", ".join(f"{n} {_KIND_WORD.get(k, k)}" for k, n in sorted(counts.items()))
    if dry_run:
        return ""
    reason = (
        f"Detection without a model decision — {why}. No action or investigation: human triage. "
        f"Rule {rule or '(no rule)'}, technique {data.get('ttp') or '?'}. Since the watch started: {said}. "
        "Most recent: " + " · ".join(named))
    from glorfindel import escalations
    shown, omitted, since = held
    card_id = escalations.record(
        signal_id=str(data.get("signal_id") or ""),
        resource_id=str(data.get("resource_id") or ""),
        action="",
        escalation_type="undecided_detection",
        reason=reason,
        run_id=str(ctx.get("run_id") or ""),
        suggested_steps=list(_BUDGET_STEPS if kind in _BUDGET_KINDS else _PROVIDER_STEPS
                             if kind == "provider_limit" else _MISSED_STEPS
                             if data.get("event") == "detection_missed" else _UNDECIDED_STEPS),
        ttp=str(data.get("ttp") or ""),
        severity=str(data.get("severity") or ""),
        rule_name=rule,
        source=source,
        exercise_run=exercise_run,
        target=_card_target(data),
        attribution=_card_attribution(data),        # SLF1: a detection attributed to no VM says so
        # UND1: for the console, display only
        rows=shown, rows_omitted=omitted, rows_since=since, dedup_of=dedup_of,
        rows_card=card, rows_fresh=fresh.said(),
    )
    with _SEEN_LOCK:
        # UND1 (r2): the entries go on with the card written. Their first card: theirs. Another than theirs (the
        # one before judged, a new one opened, another attribution's): it took this detection's alone
        # (`rows_fresh`), and holds it from now on — never the other card's entries.
        if card_id and _SEEN.get(key) is seen and not kept.card:
            kept.card = card_id
        elif card_id and _SEEN.get(key) is seen and card_id != kept.card:
            fresh.card = card_id
            _SEEN[key] = (latest, counts, fresh)
    return card_id



def keep_facts(data: dict, incidents) -> None:
    """A held detection's facts on its VM's incident (B3a): the floor of a later detection reads
    them as it would have read a decided one's. Never a signal of the incident (SEC-E, V-03): its
    TTL is not prolonged, its count not raised — an incident is opened for them only when the VM
    has none. Never raises."""
    facts = facts_of(data)
    if not facts or incidents is None:
        return
    try:
        incidents.confirm(str(data.get("resource_id") or ""), facts, ttp=str(data.get("ttp") or ""),
                          open_new=True)
    except Exception:
        pass


def _confirmed_on_vm(data: dict, incidents) -> list[str]:
    if incidents is None or not calls_model(data):
        return []
    try:
        inc = incidents.get_active(str(data.get("resource_id") or ""))
    except Exception:
        return []
    from glorfindel.incidents import live_facts
    return live_facts(inc) if inc is not None else []


def decide_or_card(data: dict, respond: Callable[[dict], dict], gate: DecisionGate, *,
                   dry_run: bool = False, incidents=None, budget=None) -> tuple[dict | None, str, float]:
    """One detection taken from its queue: (state, why, wait_s). The decision (`respond`, the
    graph); or — same pass, dedup, ceiling of the low class — its card without a decision of the
    model, and no call; or — a grave one, the ceiling reached — `wait_s` > 0: back in its queue
    until the room comes back. A held detection's facts go to its VM's incident (B3a).

    `budget` (PRT2, glorfindel/model_budget.py, the watch's): judged first, before the gate takes a
    reserve — an ordinary beyond its budget, an exercise beyond its own, a card; a grave one, the code's
    path (`respond` all the same, its calls refused: `decide` builds its decision without the model);
    the provider's limit, a grave one waits its cool-down. Admitted, its share is the decision's while
    `respond` runs (`bound`), and given back at its end.

    PRT3 (#1308, glorfindel/gate_exceptions.py): before all, an exception a human accepted — a detection of its
    VM, rule and motif set aside, counted, its facts kept; never a grave one. And the cards the decision writes
    carry its motif (`in_flight`), what three « False alarm » verdicts propose an exception by."""
    from glorfindel import corroboration_wait, gate_exceptions
    # SEC-A3c: a second signal of the corroboration's wait taken — or its wait closed, a human first: no decision.
    second, why = corroboration_wait.claim(data)
    if second is False:
        return None, why, 0.0
    state, why, wait_s = None, "", 0.0
    try:
        try:
            said = gate_exceptions.screen(data, dry_run=dry_run)
        except Exception:       # an exception that cannot be read sets nothing aside: the detection goes on
            said = ""
        if said:
            keep_facts(data, incidents)         # B3a: its facts never lost, whatever set it aside
            state, why, wait_s = None, said, 0.0
            return state, why, wait_s
        with gate_exceptions.in_flight(data):
            state, why, wait_s = _decide(data, respond, gate, dry_run=dry_run, incidents=incidents, budget=budget)
        return state, why, wait_s
    finally:
        if second and not wait_s:
            corroboration_wait.done(data, state, why)      # its entry closed, its cards say what became of it


def _decide(data: dict, respond: Callable[[dict], dict], gate: DecisionGate, *, dry_run: bool, incidents,
            budget) -> tuple[dict | None, str, float]:
    """`decide_or_card` past the exceptions (PRT3): the budget, the gate, the decision."""
    try:
        verdict = budget.judge(data, DecisionGate.share(data)) if budget is not None and calls_model(data) else None
    except Exception:       # never a detection lost to the breaker: its calls still checked one by one
        verdict = None
    if verdict is not None and verdict.kind in ("card", "wait"):
        keep_facts(data, incidents)         # B3a: its facts never lost, whatever held it
        if verdict.kind == "wait":
            return None, verdict.why, verdict.wait_s
        record_undecided(data, verdict.card, verdict.why, dry_run=dry_run)
        return None, verdict.why, 0.0
    code = verdict is not None and verdict.kind == "code"
    try:
        # PRT3: the rank among the grave ones that wait — the VM's level, the already handled.
        order = order_of(data, incidents) if calls_model(data) and call_class(data) != LOW else None
        kind, why, ticket = gate.admit(data, _confirmed_on_vm(data, incidents), code=code, order=order)
    except BaseException:
        if verdict is not None:
            budget.done(verdict)            # PRT2: a share never left in flight, whatever raised
        raise
    if kind:
        if verdict is not None:
            budget.done(verdict)            # PRT2: never admitted — its share given back
        keep_facts(data, incidents)
        if kind == "wait":
            return None, why, gate.room_in()
        if kind == "order":
            return None, why, ORDER_RECHECK_S      # PRT3: behind a graver, or a better ranked, one
        # UND1: a duplicate's card names the decision it follows — its address, maybe another one.
        record_undecided(data, kind, why, dry_run=dry_run, dedup_of=gate.followed(data) if kind == "dedup" else None)
        return None, why, 0.0
    if verdict is not None:
        respond = budget.bound(verdict, respond)    # PRT2: its share given back at its end, raised or not
    state = None
    try:
        state = respond(data)
    finally:
        gate.spent(data, state, ticket)     # PRT1: its reserve given back, whether it ended or raised
    return state, "", 0.0
