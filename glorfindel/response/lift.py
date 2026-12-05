"""The lift after a restore: ONE rule, for every path (LEV3, #690; docs/design/levee-probation.md §3).

Neutral (MC0): no SDK, no cloud call. The facts come from the adapter (the recovery read on the
cloud, REC1; who acted on the VM and whether they keep their rights, LEV2; the proof of an exercise,
§5) and from the watch's own files (the lift holds, the detections after the restore). The rule reads
them IN ORDER and stops at the first case that applies (§3.1):

  1  a condition of REC1 or REC1b is missing                         hold (unchanged)
  2  a detection on the VM dated after the end of the restore        hold, lifted by a human only
  3  the VM marked « human lift after restore », or a lift hold      hold
  4  a proven exercise, in zone bench or twin, not « as real »       exercise: lift, no probation
  5  the door not proven closed: a third party acted, and its
     rights are read as held, or can't be read whole                 hold (re-read at each pass)
  6  a reinfection during a probation precedes this restore (LEV4)   hold
  7  the ports rule must be placed and is not (LEV4)                 hold
  8  otherwise                                                       probation: lift, then probation

and gives NO verdict before the end of the job plus ``lift.log_settle_s`` (900 s by default, Q14; the
activity log is late: its first read of a gesture came 62 to 143 s after it, measured 12/11, H12).

The rule gives the verdict; the MODE decides who carries it out (§3.2): the watch alone in
``non_disruptive``, a human in ``human_only``. Nothing here reaches the model: the verdict is noted
BESIDE the signal (glorfindel/recovery_watch.py), never in it (§3.3).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

EXERCISE, PROBATION, HOLD, WAIT = "exercise", "probation", "hold", "wait"
VERDICTS = (EXERCISE, PROBATION, HOLD)
# The zones, from the most prudent (§5.1): an unreadable zone is `production`.
ZONES_PRUDENT_FIRST = ("production", "twin", "bench")
EXERCISE_ZONES = frozenset({"bench", "twin"})
# The cards of a hold, by case (§3.1, §11).
CARDS = {1: "release_hold", 2: "lift_signal_after_restore", 3: "lift_human", 5: "lift_door_open",
         6: "lift_reinfection", 7: "lift_ports_open"}
# The cases a human alone makes fall (§3.4): the watch never lifts them on its own.
HUMAN_ONLY_CASES = frozenset({2, 3, 6})
DEFAULT_LOG_SETTLE_S = 900.0
DEFAULT_SETTLE_S = 600.0
DEFAULT_LOOKBACK_DAYS = 7.0
MAX_LOOKBACK_DAYS = 90.0          # the retention of the activity log


def _env_s(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, "") or default)
    except ValueError:
        return default
    return value if value >= 0 else default


def log_settle_s() -> float:
    """``lift.log_settle_s`` (GLORFINDEL_LIFT_LOG_SETTLE_S): no verdict before the end of the job plus
    this (900 s, Q14). REC1's GLORFINDEL_RECOVERY_GRACE_S is taken inside it."""
    return _env_s("GLORFINDEL_LIFT_LOG_SETTLE_S", DEFAULT_LOG_SETTLE_S)


def settle_s() -> float:
    """``lift.settle_s`` (GLORFINDEL_LIFT_SETTLE_S): the rights read absent, the watch waits this much
    before it lifts (600 s, §4.6: an assignment removed may take ten minutes to apply)."""
    return _env_s("GLORFINDEL_LIFT_SETTLE_S", DEFAULT_SETTLE_S)


def lookback_days() -> float:
    """``lift.lookback_days`` (GLORFINDEL_LIFT_LOOKBACK_DAYS): the read starts this long before the
    point restored (7 days, Q4; at most 90, the log's retention)."""
    return min(_env_s("GLORFINDEL_LIFT_LOOKBACK_DAYS", DEFAULT_LOOKBACK_DAYS) or DEFAULT_LOOKBACK_DAYS,
               MAX_LOOKBACK_DAYS)


def injector_principals() -> frozenset[str]:
    """GLORFINDEL_INJECTOR_PRINCIPALS: Orodruin's identity (the `principal_id` output of infra/orodruin, in
    host.env on Imladris), comma-separated, case folded. None: no exercise is ever proven (§5.1)."""
    raw = os.environ.get("GLORFINDEL_INJECTOR_PRINCIPALS") or ""
    return frozenset(p.strip().lower() for p in raw.split(",") if p.strip())


def prudent_zone(*zones) -> str:
    """The most prudent of the zones read (§5.1): `production`, then `twin`, then `bench`. A zone that
    is none of the three, or none read at all, is `production`."""
    seen = {str(z or "").strip() for z in zones}
    if not seen or seen - set(ZONES_PRUDENT_FIRST):
        return "production"
    return next(z for z in ZONES_PRUDENT_FIRST if z in seen)


@dataclass(frozen=True)
class Verdict:
    """What the rule says of one lift (§3.3): the kind (``exercise``, ``probation``, ``hold``, or
    ``wait`` before the margin), the case that decided it, the card of a hold, why, the steps for the
    human, and the original disks, named in every case (§8)."""
    kind: str
    case: int
    reason: str
    card: str = ""
    steps: tuple = ()
    disks: tuple = ()
    door: dict = field(default_factory=dict)

    @property
    def lifts(self) -> bool:
        return self.kind in (EXERCISE, PROBATION)

    @property
    def human_only(self) -> bool:
        """A hold only a human makes fall (cases 2, 3, 6): the watch never lifts it on its own."""
        return self.kind == HOLD and self.case in HUMAN_ONLY_CASES

    def as_dict(self) -> dict:
        return {"kind": self.kind, "case": self.case, "reason": self.reason, "card": self.card,
                "steps": list(self.steps), "disks": list(self.disks), "door": dict(self.door)}


@dataclass(frozen=True)
class LiftFacts:
    """The facts of one lift, each with its author (§3.3). ``job_end``: the end of the restore job,
    epoch (None: no end read — no verdict). ``recovery_why``: a condition of REC1/REC1b missing (case
    1). ``signals_after``: the detections on the VM dated after the job's end (case 2, each
    {"rule", "at"}). ``hold``: a lift hold (case 3). ``exercise``: ``exercise_proof``'s word (case 4).
    ``as_real``: the window asks the path of a real incident (§5.3). ``door``: ``door_verdict``'s word
    (case 5). ``reinfected`` and ``ports`` (cases 6, 7) are LEV4's: absent, they do not apply."""
    now: float
    job_end: float | None
    settle_s: float = DEFAULT_LOG_SETTLE_S
    recovery_why: str = ""
    signals_after: tuple = ()
    hold: dict | None = None
    exercise: dict | None = None
    as_real: bool = False
    door: dict | None = None
    reinfected: bool = False
    ports: dict | None = None
    disks: tuple = ()


def _disks_said(disks) -> tuple[str, ...]:
    return tuple(f"Original disk, evidence — do not delete: {d} (lock it: az lock create --lock-type "
                 f"CanNotDelete --name eregion-evidence --resource {d})" for d in disks)


def lift_verdict(facts: LiftFacts, *, lift_human: bool) -> Verdict:
    """The verdict of §3.1 on ``facts``: the first case that applies, in order. ``lift_human``: the VM
    is marked « human lift after restore » (``autonomy.lift_human``)."""
    disks = tuple(str(d) for d in facts.disks)
    said = _disks_said(disks)
    if facts.job_end is None or facts.now < facts.job_end + facts.settle_s:
        return Verdict(WAIT, 0, "no verdict before the end of the job plus the log's margin "
                                f"(lift.log_settle_s, {facts.settle_s:g} s)", disks=disks)
    if facts.recovery_why:
        return Verdict(HOLD, 1, facts.recovery_why, CARDS[1], said, disks)
    if facts.signals_after:
        first = sorted(facts.signals_after, key=lambda s: str(s.get("at") or ""))[0]
        return Verdict(HOLD, 2, (
            f"a detection on the VM after the end of the restore ({first.get('rule') or '?'}, "
            f"{first.get('at') or '?'}): the restored disk may have replayed something at boot. Only a "
            "human lifts it, after reading the detection."), CARDS[2],
            ("Read the detection on its card.", "Lift into probation once read, keep the quarantine, or "
             "restore an earlier point.", *said), disks)
    if lift_human or facts.hold:
        if facts.hold:
            why = f"a lift hold is set on this VM ({facts.hold.get('by') or '?'}, {facts.hold.get('at') or '?'})"
        else:
            why = "this VM is marked 'human lift after restore' (autonomy.lift_human)"
        return Verdict(HOLD, 3, f"Human lift asked for this VM: {why}.", CARDS[3],
                       ("Lift into probation from the console or `glorfindel release` once the VM is judged.",
                        *said), disks)
    ex = facts.exercise or {}
    if ex.get("proven") and not facts.as_real and ex.get("zone") in EXERCISE_ZONES:
        return Verdict(EXERCISE, 4, f"proven exercise ({ex.get('why') or ex.get('run') or '?'}), zone "
                                    f"{ex.get('zone')}: lifted without probation", "", said, disks)
    door = facts.door or {"verdict": "unreadable", "why": ["the door was not read"]}
    if door.get("verdict") != "closed":
        return Verdict(HOLD, 5, _door_reason(door), CARDS[5], (*door.get("plan", ()), *said), disks, dict(door))
    if facts.reinfected:
        return Verdict(HOLD, 6, "Second recovery after a reinfection during the probation: human lift.",
                       CARDS[6], said, disks)
    ports = facts.ports
    if ports and ports.get("needed") and not ports.get("placed"):
        return Verdict(HOLD, 7, f"Admin ports exposed from the Internet, the rule not placed: "
                                f"{ports.get('why') or '?'}", CARDS[7], said, disks)
    return Verdict(PROBATION, 8, "a real incident's restore, the door closed: lifted into probation"
                                 + (f" ({ex['why']})" if ex.get("why") and not ex.get("proven") else ""),
                   "", said, disks, dict(door))


def _door_reason(door: dict) -> str:
    why = "; ".join(str(w) for w in door.get("why") or [])[:600]
    if door.get("verdict") == "open":
        return f"The door is proven open: a third party acted on the VM and keeps its rights — {why or '?'}."
    return f"The door is not proven closed: {why or 'what acted on the VM, or its rights, cannot be read whole'}."


# ── The door (§4): who is a third party, and whether it keeps its rights ─────────────────────

def third_parties(actors) -> list[dict]:
    """The actors with at least one gesture no excuse covers (§4.2): a third party for that gesture.
    An excuse is the adapter's word on a gesture (``excused``: ``glorfindel``, ``restore``, ``backup``,
    ``injector``, ``expected``); none, or an empty one, and the actor is a third party."""
    return [a for a in actors or [] if any(not g.get("excused") for g in a.get("gestures") or [])]


def door_verdict(read: dict | None) -> dict:
    """``closed``, ``open`` or ``unreadable`` (§4.4) on what the adapter read: the actors (each with its
    gestures, their excuses, and its rights). Open: a third party's rights are HELD. Unreadable: the
    actors could not be read whole, or a third party's rights can't be read whole (a group, an
    eligibility, a deleted principal: Q2, Q11). Closed: no third party, or each one's rights read
    ABSENT. {"verdict", "why": [...], "third": [{"ids", "rights", "gestures"}], "plan": [steps]}."""
    if not isinstance(read, dict):
        return {"verdict": "unreadable", "why": ["the door was not read"], "third": [], "plan": []}
    third = third_parties(read.get("actors"))
    why = [str(w) for w in read.get("unreadable") or []]
    out = {"third": [{"ids": list(a.get("ids") or [])[:4], "role": str(a.get("role") or ""),
                      "rights": str((a.get("rights") or {}).get("verdict") or "unreadable"),
                      "held": list((a.get("rights") or {}).get("held") or [])[:6],
                      "gestures": [g for g in a.get("gestures") or [] if not g.get("excused")][-12:]}
                     for a in third],
           "notes": [str(n) for n in read.get("rights_notes") or []]}
    if read.get("verdict") == "unreadable" or why:
        return {**out, "verdict": "unreadable", "why": why or ["the activity log could not be read whole"],
                "plan": _plan(out["third"])}
    held = [t for t in out["third"] if t["rights"] == "held"]
    unread = [t for t in out["third"] if t["rights"] not in ("held", "absent")]
    for t in out["third"]:
        if t["role"] == "glorfindel":
            why.append(f"Glorfindel's own identity acted outside its operations ({_ops(t)}): its credential "
                       "may be in other hands")
    if held:
        why += [f"{_who(t)} acted ({_ops(t)}) and keeps {', '.join(str(h.get('role')) for h in t['held']) or 'a right'}"
                for t in held]
        return {**out, "verdict": "open", "why": why, "plan": _plan(out["third"])}
    if unread:
        why += [f"{_who(t)} acted ({_ops(t)}); its rights can't be read whole" for t in unread]
        return {**out, "verdict": "unreadable", "why": why, "plan": _plan(out["third"])}
    return {**out, "verdict": "closed", "why": why, "plan": []}


def _who(t: dict) -> str:
    return ", ".join(t.get("ids") or []) or "an actor of unknown id"


def _ops(t: dict) -> str:
    """The operations of an actor's gestures, and why a rule's counts by what it held before (ISO14)."""
    ops = ", ".join(sorted({str(g.get("operation") or "?").rsplit("/", 2)[-2] + "/" +
                            str(g.get("operation") or "?").rsplit("/", 1)[-1]
                            for g in t.get("gestures") or []}))[:200] or "?"
    whys = sorted({str(g["why"]) for g in t.get("gestures") or [] if g.get("why")})
    return ops + (" — " + "; ".join(whys)[:200] if whys else "")


def _plan(third: list[dict]) -> list[str]:
    """The plan of IR1a's form (§4.5), written by the code from the read, never by the model: remove
    each assignment that gives the door (the human's own account: no identity of Eregion holds that
    right), cut the credential, then Verify."""
    steps: list[str] = []
    for t in third:
        for h in t.get("held") or []:
            if h.get("assignment"):
                steps.append(f"Remove the assignment “{h.get('role')}” on {h.get('scope')}: "
                             f"az role assignment delete --ids {h['assignment']}")
        if t.get("rights") != "absent":
            steps.append(f"Cut the credential of {_who(t)}: rotate or remove a service principal's secrets, "
                         "or revoke a user's sessions (Entra).")
    if steps:
        steps.append("Verify: the watch reads the rights again at each pass (`glorfindel door <vm>` reads them "
                     "now); read absent, it waits lift.settle_s (10 min) and lifts into probation.")
    return steps


# ── The proven exercise (§5) ─────────────────────────────────────────────────────────────────

def _within(at, span) -> bool:
    """The gesture's moment inside `span` (epochs: start, end) — no span: never."""
    from datetime import datetime
    if not span:
        return False
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return False
    return span[0] <= t <= span[1]

def exercise_proof(*, window: dict | None, read: dict | None, injectors_known: bool,
                   zone_at_isolation: str, zone_now: str, span: tuple | None = None) -> dict:
    """The three facts of §5.1, each with its author, and the zone: {"proven", "why", "zone", "run",
    "as_real"}. ``window``: the exercise window that names the VM, pulled from Orodruin's channel
    (None: none). ``read``: the door's read, its gestures excused by the adapter — an injector's
    gesture inside the window is excused ``injector``; outside one, it is a third party's. Proven only
    with a window, a known injector principal, at least one of its gestures on the VM inside the
    window, NO third party over the whole read, a read whole, and a zone ``bench`` or ``twin`` — the
    most prudent of the zone noted at the isolation and the zone read now. A label alone proves
    nothing: the real incident's rule then applies."""
    zone = prudent_zone(zone_at_isolation, zone_now)
    run = str((window or {}).get("run_id") or "")
    out = {"proven": False, "zone": zone, "run": run, "as_real": bool((window or {}).get("as_real") is True)}
    if not window:
        return {**out, "why": "no exercise window names this VM"}
    if not injectors_known:
        return {**out, "why": "exercise label without proof: GLORFINDEL_INJECTOR_PRINCIPALS empty"}
    if not isinstance(read, dict) or read.get("verdict") == "unreadable" or read.get("unreadable"):
        return {**out, "why": "exercise label without proof: the activity log could not be read whole"}
    actors = read.get("actors") or []
    own = [g for a in actors for g in a.get("gestures") or [] if g.get("excused") == "injector"
           and _within(g.get("at"), span)]      # relecture 1: inside THE window of the incident, no other
    if not own:
        return {**out, "why": f"exercise label without proof: no gesture of Orodruin's identity on the VM "
                              f"inside the window {run}"}
    if third_parties(actors):
        return {**out, "why": "a third party acted on the VM during the exercise: a real incident's rule"}
    if zone not in EXERCISE_ZONES:
        return {**out, "why": f"zone {zone}: an exercise never lifts without probation there"}
    return {**out, "proven": True, "why": f"exercise {run}: {len(own)} gesture(s) of Orodruin's identity on "
                                          "the VM inside its window, no third party"}
