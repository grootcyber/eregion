"""DJA1 (#1307): the breaker of the actions — beyond 5 isolations or blocks gone alone in 15 minutes, on the
whole fleet, the disruptive autonomy is suspended (the maintainer's decisions of 23/11 and 29/11, and two of
the evening of 29/11: two counts, the re-arm at 15 min; docs/glorfindel.md, « Le disjoncteur des actions » ;
docs/raisonnement.md §2.3).

A burst of autonomous actions never goes alone: a rule too wide, a series of false positives, a loop. Past
the threshold, every new isolation or block becomes a card, and a human says whether it is real.

**Two counts** (`ENVELOPES`, the model of PRT2's two envelopes): the real, and the exercises (Annatar's
campaigns, the drills, Gothmog) — by the source of the event (`_cycle_source`, B2). Five exercises in 15
min trip the exercises alone, and only the exercises' actions are held then; the real keeps its own count:
an exercise never suspends the real's autonomy, the real never uses the exercises' margin. A source
`unknown` (nothing read) counts to the real: the safe side. **The sentinel of production counts to the
real** (DJA1b, #1386; the maintainer's decision of 30/11): an exercise is believed only where the model's
budget believes one (PRT2, `model_budget.envelope_of`: a zone `bench` or `twin`) — on a VM of the zone
`production`, a zone unread or unreadable, its action counts to the real (`_believed`).

**The count.** Only what goes alone: an `isolate_vm` or a `block_suspicious_ip` every gate of `decide` let
go (`COUNTED`). An action a human approved, the snapshot, the release never count. On the whole fleet, in
a sliding window of `WINDOW_S` (15 min), `THRESHOLD` (5) at most: the sixth is held. The count is taken
when the decision is admitted, under the lock — two VMs deciding at once never both take the fifth place;
an action admitted that then fails at Azure takes its place all the same (the safe side; its card says it).

**Tripped.** The action that would be the sixth, and every one after it, becomes a card of its own
(`HELD_TYPE`, « held: action breaker »), approvable in one click; an alert, critical, once a trip
(`ALERT_TYPE`, a card of the watch). The snapshot still goes alone, under the VM's mode: it is not counted,
never held here. The critical objects (PRI1) are held as the others: no exception (29/11).

**The re-arm** (29/11, evening: « 15 min après, plus une alerte »): 15 minutes after it tripped, whatever
happens. If the burst goes on, at most 5 more go alone in the next window, then it trips again, with a new
critical alert each time: the fleet is never suspended for good by a source no one controls. The incidents
given back are forgotten at the re-arm.

**The card « is it real? ».** Its incident (`motif`) is the rule that detected and the source: the address
the detection names (none, for most rules), and the envelope, real or exercise — computed by the code from
the detection, never by the model. Approving one card of an incident (`approved`, from the approval's one
funnel, `approval.verify_approved`: the console's click, the signed queue's replay in the watch) runs its
action, gives the autonomy back to that incident alone — the same rule, the same source: its actions go
alone and no longer count — and the watch runs the other actions held for it (`replay_pass`: the approval's
guards, each tried once — written on disk first —, verified, its card `autonomous_action` when the check
holds). An action of another incident trips the breaker again: a new alert. Refusing (an Ack, a verdict)
leaves the cards to the human. **A card is bound to its trip** (DJA1b): approved once the breaker tripped
again (another trip opened since: re-armed then tripped, or tripped again by another incident), it gives
nothing back to the incident of the new trip, and says so (`approved`'s word, in the approval's answer);
its other held actions do not go: they are judged again under the current trip (they go only if a card
of that trip gives their incident back).

**On disk, under a lock.** `~/.glorfindel/action_breaker.json`, written whole (never half a file), under
an flock (`response/locks._file_lock`): the watch counts and replays, the console approves — two
processes. It survives the watch's restart. **Unreadable never releases**: a file corrupt, of another
shape, a field out of its type or its range, a disk full, a lock that does not come — the action is held,
said; a file absent while a trip is witnessed (its mark `action_breaker.tripped`, or a card held still
open) is a trip, started again now. The state read unreadable is written over, the incidents given back
and the cards already tried forgotten: the alert and the card say it (`UNREADABLE_WORDS`), and nothing
resumes without a new approval (DJA1b).

**Where.** The watch installs it (`install`, glorfindel/watch/dispatch.py); `decide` asks it (`judge`), after
the agreement of the draws — the last gate on the model's own choice — and before the floors, which only
propose. Without it (the harness, `glorfindel respond` by hand), nothing is counted: the same bound as
the model's budget (model_budget.py).
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

log = logging.getLogger(__name__)

THRESHOLD = 5                 # the maintainer's decision of 29/11: beyond 5 …
WINDOW_S = 900.0              # … in 15 minutes, on the whole fleet
COUNTED = frozenset({"isolate_vm", "block_suspicious_ip"})
REAL, EXERCISE = "real", "exercise"
ENVELOPES = (REAL, EXERCISE)
HELD_TYPE = "action_breaker"
ALERT_TYPE = "action_breaker_tripped"
HELD_WORDS = "held: action breaker"
UNREADABLE_WORDS = "the breaker's state was unreadable: a new approval is needed"     # DJA1b: said, never silent
VERSION = 2
LOCK_WAIT_S = 10.0
_KEEP_S = 2 * WINDOW_S        # what the file keeps of the actions: the window, and as much again to say it
_TRIED_KEEP_S = 86400.0       # a card tried is remembered a day (an approval refuses a card older than 2 h)
_MIN_TS, _MAX_TS = 946684800.0, 4102444800.0     # 2000-01-01 … 2100-01-01: a moment out of it is unreadable
_clock = time.time            # the breaker's clock (a test moves it)


class Unreadable(Exception):
    """The breaker's state cannot be read (or written): held, never released."""


def _home():
    from glorfindel import actions
    return actions._ISOLATION_STATE_DIR.parent


def state_path():
    return _home() / "action_breaker.json"


def mark_path():
    """The trip's second witness: written when it trips, removed when both counts are re-armed."""
    return _home() / "action_breaker.tripped"


def _lock():
    from glorfindel.response.locks import _file_lock
    return _file_lock(_home() / "locks" / "action_breaker.lock", timeout=LOCK_WAIT_S)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _hm(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M:%S")


# ── the incident, its count ───────────────────────────────────────────────────────────────────────

def motif(signal: dict) -> dict:
    """The incident of a detection, as the code reads it: its rule (its TTP when no rule names it), the
    address it names (none for most), its envelope (real or exercise) — never the model's words."""
    from glorfindel import agent
    ctx = signal.get("context") or {}
    rule = str(ctx.get("rule_name") or "") or f"ttp:{signal.get('ttp') or '?'}"
    origin = str(agent._extract_suspicious_ip(signal) or "")
    try:
        source = agent._cycle_source(signal)[0] or REAL
    except Exception:          # never a cycle broken by its label: the real
        source = REAL
    return {"rule": rule[:200], "origin": origin[:64], "source": source, "envelope": _believed(signal, source),
            "key": f"{rule[:200]}|{origin[:64]}|{source}"}


def _believed(signal: dict, source: str) -> str:
    """DJA1b (#1386; the maintainer's decision of 30/11): the count an incident draws on, by the model's
    budget's own rule (PRT2, `model_budget.envelope_of`), never another — an exercise only when the zone the
    watch reads for the VM is the bench's or the twin's; on the sentinel of production, a zone unread or
    unreadable, the real. Any other source: as `envelope_of` reads it."""
    if source != EXERCISE:
        return envelope_of({"source": source})
    try:
        from glorfindel import model_budget
        return model_budget.envelope_of(signal, read_source=lambda _data: (source, ""))[0]
    except Exception:          # the rule itself unreadable: the real (the safe side)
        return REAL


def envelope_of(m: dict) -> str:
    """The count an incident draws on: the exercises' only for a source read as an exercise — `unknown`
    (nothing read), anything else, the real (the safe side). Its `envelope`, as `motif` read the zone, only
    ever moves it to the real (DJA1b: the sentinel of production), never to the exercises."""
    if m.get("envelope") == REAL:          # DJA1b: an exercise the zone does not believe
        return REAL
    return EXERCISE if m.get("source") == EXERCISE else REAL


def said_motif(m: dict) -> str:
    ex = m.get("source") == EXERCISE
    return (f"rule '{m.get('rule') or '?'}'" + (f", source {m['origin']}" if m.get("origin") else "")
            + ((", exercise" if envelope_of(m) == EXERCISE else
                ", an exercise counted to the real (zone production, or unread)") if ex else ""))


def _said_env(env: str) -> str:
    return "the exercises" if env == EXERCISE else "the real"


# ── the file ──────────────────────────────────────────────────────────────────────────────────────

def _fresh_env() -> dict:
    return {"actions": [], "trip": None, "allowed": {}, "trips": 0}


def _fresh() -> dict:
    return {"version": VERSION, "envelopes": {e: _fresh_env() for e in ENVELOPES}, "tried": {}}


def _witnessed() -> str:
    """Why an absent file is a trip all the same, or "": its mark, or a card it held still open."""
    if mark_path().exists():
        return f"its mark {mark_path().name} is there"
    try:
        from glorfindel import escalations
        # SEC-M r2: a store refused raises (strict) — witnessed, never a breaker started afresh on « no card ».
        if any(e.get("escalation_type") == HELD_TYPE for e in escalations.pending(strict=True)):
            return "a card it held is still open"
    except Exception as exc:
        return f"the card store is unreadable ({type(exc).__name__})"
    return ""


def _ts(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool) and v == v
            and _MIN_TS <= v <= _MAX_TS)


def _count(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _action_ok(a) -> bool:
    return (isinstance(a, dict) and _ts(a.get("at")) and all(isinstance(a.get(k), str) for k in ("vm", "action", "motif"))
            and isinstance(a.get("exempt", False), bool))


def _trip_ok(t) -> bool:
    return t is None or (isinstance(t, dict) and _ts(t.get("at")) and _ts(t.get("last_held"))
                         and _count(t.get("held")) and isinstance(t.get("acknowledged"), bool)
                         and all(isinstance(t.get(k), str) for k in ("id", "why", "motif")))


def _env_ok(e) -> bool:
    return (isinstance(e, dict) and isinstance(e.get("actions"), list) and all(_action_ok(a) for a in e["actions"])
            and _trip_ok(e.get("trip")) and _count(e.get("trips"))
            and isinstance(e.get("allowed"), dict)
            and all(isinstance(k, str) and isinstance(v, dict) and _ts(v.get("at")) for k, v in e["allowed"].items()))


def _check(raw) -> dict:
    """The file's shape, strictly — each field read later of its type, each moment in a plausible range:
    anything else is unreadable (held)."""
    ok = (isinstance(raw, dict) and raw.get("version") == VERSION and isinstance(raw.get("envelopes"), dict)
          and set(raw["envelopes"]) == set(ENVELOPES) and all(_env_ok(e) for e in raw["envelopes"].values())
          and isinstance(raw.get("tried"), dict)
          and all(isinstance(k, str) and _ts(v) for k, v in raw["tried"].items()))
    if not ok:
        raise Unreadable("its file is of another shape")
    return raw


def load() -> dict:
    """The state as written (no lock: the caller holds it, or only reads). Raises Unreadable."""
    path = state_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        why = _witnessed()
        if why:
            raise Unreadable(f"its file is gone though it tripped ({why})") from None
        return _fresh()
    except OSError as exc:
        raise Unreadable(f"its file is unreadable ({type(exc).__name__})") from None
    try:
        return _check(json.loads(text))
    except ValueError:
        raise Unreadable("its file is unreadable (JSON)") from None


def _save(state: dict) -> None:
    """Written whole, or Unreadable (a disk full): the caller holds the action then."""
    from glorfindel.response.state_files import _atomic_write_text
    try:
        _atomic_write_text(state_path(), json.dumps(state, sort_keys=True))
        if any(e.get("trip") for e in state["envelopes"].values()):
            if not mark_path().exists():
                _atomic_write_text(mark_path(), json.dumps({"tripped": True}))
        elif mark_path().exists():
            mark_path().unlink()
    except OSError as exc:
        raise Unreadable(f"its file cannot be written ({type(exc).__name__}: {str(exc)[:120]})") from None


def _settle(env: dict, now: float, name: str = REAL) -> str:
    """The window slid: old actions dropped; a trip 15 min old re-armed, whatever happened since — the
    incidents given back forgotten. Returns what re-armed, or ""."""
    env["actions"] = [a for a in env["actions"] if now - a["at"] < _KEEP_S]
    trip = env.get("trip")
    if trip and now - trip["at"] >= WINDOW_S:
        env["trip"], env["allowed"] = None, {}
        return (f"action breaker of {_said_env(name)} re-armed at {_hm(now)} UTC, 15 min after it tripped at "
                f"{_hm(trip['at'])} UTC — the incidents given back are forgotten; if the burst goes on, it trips "
                "again after 5 more")
    return ""


def counted(env: dict, now: float) -> int:
    """The actions gone alone in the window, an incident given back's excepted."""
    return sum(1 for a in env["actions"] if not a.get("exempt") and now - a["at"] < WINDOW_S)


# ── the verdict ───────────────────────────────────────────────────────────────────────────────────

@dataclass
class Verdict:
    """`admit`'s word: `ok` (gone alone; `exempt`: its incident given back), or held, with its `why`."""
    ok: bool
    exempt: bool = False
    count: int = 0
    why: str = ""
    envelope: str = REAL
    trip: dict = field(default_factory=dict)


def _suspended(env: str) -> str:
    return ("the disruptive autonomy of the exercises is suspended (campaigns, drills, faults); the real keeps "
            "its own count and acts as before" if env == EXERCISE else
            "the disruptive autonomy of the real is suspended on the whole fleet, critical objects included; the "
            "exercises keep their own count")


def _held_reason(action: str, confidence: float, v: Verdict, m: dict) -> str:
    lead = (f"Action '{action}' (confidence {confidence:.0%}) {HELD_WORDS} — "
            + (v.why if v.why else
               f"{v.count} isolations or blocks of {_said_env(v.envelope)} went alone in 15 min on the whole fleet "
               f"(threshold {THRESHOLD}): {_suspended(v.envelope)}."))
    return (f"{lead} Is it real? Approving this card runs the action, and those held for the same incident "
            f"({said_motif(m)}), and gives that incident alone its autonomy back; ignoring or acknowledging it "
            "leaves the cards to the human. The snapshot still goes alone, under the VM's mode. The breaker "
            "re-arms 15 min after it tripped; if the burst goes on, it trips again after 5 more, with a new alert.")


_SUSPENDED_BOTH = ("the disruptive autonomy of the real and of the exercises is suspended on the whole fleet, "
                   "critical objects included")

_ALERT_STEPS = (
    "Read the cards 'held: action breaker': a rule too wide, false positives in series or a loop make a "
    "burst; a real attack too.",
    "It is real: approve one card of the incident — its held actions run, and it acts alone again (the same "
    "rule, the same source); another incident trips the breaker again.",
    "It is not real: acknowledge the cards, judge the rule (`glorfindel rules check`); the breaker re-arms by "
    "itself 15 min after it tripped, and trips again if the burst goes on.",
)


def _alert_reason(trip: dict, env: str) -> str:
    both = str(trip.get("id") or "").endswith("-u")      # DJA1b: a state read unreadable trips both counts
    who = "the real and the exercises" if both else _said_env(env)
    stops = (_SUSPENDED_BOTH if both else _suspended(env))
    return (f"Action breaker of {who} tripped at {_hm(trip['at'])} UTC: {trip.get('why') or ''} "
            f"{stops[0].upper()}{stops[1:]}: every new isolation or block of "
            f"{who} becomes a card 'held: action breaker'. The snapshot still goes alone, under the "
            "VM's mode. Approving a held card (it is real) gives its incident alone its autonomy back (the same "
            "rule, the same source). The breaker re-arms 15 min after it tripped, whatever happens; if the burst "
            "goes on, at most 5 more go alone before it trips again, with a new alert.")


# ── the breaker of the watch ──────────────────────────────────────────────────────────────────────

class Breaker:
    """The watch's breaker of the actions (module docstring): one for the watch, asked by `decide`."""

    def __init__(self, *, clock=None, dry_run: bool = False, say=None) -> None:
        self._clock = clock or (lambda: _clock())
        self.dry_run = dry_run
        self._say = say or (lambda line: log.warning("%s", line))
        self._unwritten_said = False

    def admit(self, resource_id: str, action: str, m: dict) -> Verdict:
        """An isolation or a block about to go alone: admitted (counted, or its incident given back), or
        held. Never raises: an unreadable state, or anything unforeseen, holds it."""
        now = self._clock()
        vm = str(resource_id or "").rstrip("/").rsplit("/", 1)[-1][:80]
        env = envelope_of(m)
        lines: list[str] = []
        try:
            with _lock():
                v, alert = self._judged(now, m, vm, action, env, lines)
        except Unreadable as exc:            # the write refused (a disk full): held
            v, alert = self._unwritten(str(exc), now, m, vm, action, env, lines)
        except TimeoutError as exc:          # the lock never came: held (an OSError too — caught first)
            v, alert = self._unwritten(f"its lock does not come ({exc})", now, m, vm, action, env, lines)
        except OSError as exc:               # its lock's file cannot be opened (a disk full): held
            v, alert = self._unwritten(f"its lock does not open ({type(exc).__name__})", now, m, vm, action, env,
                                       lines)
        except Exception as exc:             # anything unforeseen: held, never released
            v, alert = self._unwritten(f"its state could not be judged ({type(exc).__name__})", now, m, vm, action,
                                       env, lines)
        for line in lines:
            self._say(line)
        if alert:
            self._alert(alert, REAL if str(alert.get("id") or "").endswith("-u") else env)
        return v

    def _judged(self, now: float, m: dict, vm: str, action: str, env_name: str, lines: list) -> tuple:
        """Under the lock: (verdict, the alert to say or None). Raises Unreadable when it cannot write."""
        try:
            state = load()
        except Unreadable as exc:
            return self._unreadable(str(exc), now, m, vm, action, env_name, lines)
        env = state["envelopes"][env_name]
        rearmed = _settle(env, now, env_name)
        if rearmed:
            lines.append(rearmed)
        trip = env.get("trip")
        entry = {"at": now, "vm": vm, "action": action, "motif": m["key"]}
        if trip and m["key"] in env["allowed"]:
            env["actions"].append({**entry, "exempt": True})
            _save(state)
            return Verdict(ok=True, exempt=True, count=counted(env, now), envelope=env_name), None
        if not trip and counted(env, now) < THRESHOLD:
            env["actions"].append(entry)
            _save(state)
            return Verdict(ok=True, count=counted(env, now), envelope=env_name), None
        return self._hold(state, env, env_name, now, m, vm, action, lines)

    def _hold(self, state: dict, env: dict, env_name: str, now: float, m: dict, vm: str, action: str,
              lines: list) -> tuple:
        """Under the lock: the action held; the count trips if it had not, or again after an incident was
        given back (another incident) — an alert, once a trip."""
        n = counted(env, now)
        trip = env.get("trip")
        alert = None
        if trip is None or trip.get("acknowledged"):
            env["trips"] = int(env.get("trips", 0)) + 1
            why = (f"{n} isolations or blocks of {_said_env(env_name)} went alone in 15 min on the whole fleet "
                   f"(threshold {THRESHOLD}); the next, '{action}' on {vm} ({said_motif(m)}), is held."
                   if trip is None else
                   f"an incident was given back to the autonomy, and another ({said_motif(m)}) would act alone: "
                   f"'{action}' on {vm} is held.")
            trip = {"id": f"{env_name}-{int(now)}-{env['trips']}", "at": now, "last_held": now, "motif": m["key"],
                    "held": 0, "acknowledged": False, "why": why}
            env["trip"] = trip
            alert = dict(trip)
            lines.append(f"action breaker of {_said_env(env_name)} TRIPPED at {_hm(now)} UTC: {why}")
        trip["last_held"] = now
        trip["held"] = int(trip.get("held", 0)) + 1
        _save(state)                         # Unreadable (a disk full): the caller holds all the same
        lines.append(f"action breaker: '{action}' on {vm} held ({said_motif(m)}) — a card")
        why = str(trip["why"]) if str(trip["id"]).endswith("-u") else ""    # DJA1b: tripped by an unreadable state
        return Verdict(ok=False, count=n, envelope=env_name, trip=dict(trip), why=why), alert

    def _unreadable(self, why: str, now: float, m: dict, vm: str, action: str, env_name: str,
                    lines: list) -> tuple:
        """Under the lock: the state unreadable — held, and both counts tripped again now, written over it
        (they re-arm 15 min after; never released by what could not be read). Raises Unreadable when it
        cannot be written either."""
        state = _fresh()
        said_why = (f"{UNREADABLE_WORDS} — {why}; both counts are held tripped, the incidents given back and the "
                    "cards already tried forgotten: nothing resumes without a human's approval of a card of this "
                    "trip.")
        for name in ENVELOPES:
            state["envelopes"][name]["trips"] = 1
            state["envelopes"][name]["trip"] = {"id": f"{name}-{int(now)}-u", "at": now, "last_held": now,
                                                "motif": m["key"], "held": int(name == env_name),
                                                "acknowledged": False, "why": said_why}
        _save(state)
        lines.append(f"action breaker: state unreadable ({why}) — held tripped, '{action}' on {vm} held")
        trip = dict(state["envelopes"][env_name]["trip"])
        alert = dict(state["envelopes"][REAL]["trip"])  # DJA1b: both counts tripped — the whole fleet's alert
        return Verdict(ok=False, why=said_why, envelope=env_name, trip=trip), alert

    def _unwritten(self, why: str, now: float, m: dict, vm: str, action: str, env_name: str,
                   lines: list) -> tuple:
        """The state cannot be written (or its lock never comes): held, said; the alert once for this
        process — nothing on disk keeps it said."""
        said_why = f"the breaker's state cannot be written ({why}): nothing goes alone until it can be."
        trip = {"id": f"{env_name}-{int(now)}-w", "at": now, "last_held": now, "motif": m["key"], "why": said_why}
        lines.append(f"action breaker: {said_why} '{action}' on {vm} held")
        first = not self._unwritten_said
        self._unwritten_said = True
        return Verdict(ok=False, why=said_why, envelope=env_name, trip=dict(trip)), (dict(trip) if first else None)

    def _alert(self, trip: dict, env: str) -> None:
        """Outside the lock: a card of the watch, critical, once a trip (none in dry-run)."""
        if self.dry_run:
            return
        try:
            from glorfindel import escalations
            escalations.record(signal_id=f"action-breaker-{trip.get('id', '')}", resource_id="", action="",
                               escalation_type=ALERT_TYPE, reason=_alert_reason(trip, env), severity="critical",
                               suggested_steps=list(_ALERT_STEPS), source=env)
        except Exception as exc:
            self._say(f"action breaker: alert not written ({type(exc).__name__}: {str(exc)[:200]})")

    def said(self) -> list[str]:
        return said_lines(view(self._clock()))


_INSTALLED: Breaker | None = None


def install(breaker: Breaker | None) -> Breaker | None:
    """The breaker `decide` asks, for this process; the previous one returned."""
    global _INSTALLED
    previous, _INSTALLED = _INSTALLED, breaker
    return previous


def judge(d: dict, signal: dict) -> dict:
    """`decide`'s gate (DJA1), after the agreement of the draws: an isolation or a block every gate let go
    alone is admitted or held — `held_by` « breaker », its card's reason. Never a hold of another gate
    lifted: a decision escalated already, or another action, is not asked. Admitted, the action takes its
    place in its count at once: if it then fails at Azure, the place stays spent (the safe side; the card of
    the failure says it, `spent`). Returns what the card keeps of it (its incident), or {} when it goes (or
    no breaker is installed)."""
    breaker = _INSTALLED
    if breaker is None or d["escalate"] or d["action"] not in COUNTED:
        return {}
    m = motif(signal)
    v = breaker.admit(signal.get("resource_id") or "", d["action"], m)
    if v.ok:
        return {}
    d["escalate"] = True
    d["held_by"] = "breaker"
    d["escalation_reason"] = _held_reason(d["action"], float(d.get("confidence") or 0.0), v, m)
    return {"motif": m["key"], "rule": m["rule"], "origin": m["origin"], "source": m["source"],
            "envelope": envelope_of(m), "trip": str(v.trip.get("id") or "")}


def spent(action: str) -> str:
    """What the card of an action that failed at Azure adds: its place in the breaker's count, spent all the
    same — "" for an action the breaker does not count, or where none is installed."""
    if _INSTALLED is None or action not in COUNTED:
        return ""
    return (" — it took its place in the action breaker's count all the same (5 alone in 15 min), unless its "
            "incident was given back")


# ── the card approved: the incident given back ────────────────────────────────────────────────────

def held_of(esc: dict) -> dict:
    """What a card the breaker held keeps of it (`judge`), or {}: its incident (`motif`), its rule, its
    source."""
    held = esc.get("breaker") if isinstance(esc, dict) else None
    return held if isinstance(held, dict) and isinstance(held.get("motif"), str) else {}


def approved(esc: dict, clock=None) -> str:
    """A card the breaker held, approved by a human (`approval.verify_approved`, every path of an approval):
    its incident given back — its actions go alone and no longer count, until its count re-arms; the trip
    acknowledged (another incident trips it again). Returns what is said, "" for another card (the floor's
    card of B3a may carry the field: it gives nothing back). Never raises: unreadable, the incident is not
    given back (said; the other cards stay to the human). DJA1b: a card held under another trip than the one
    open now gives nothing back (`_stale`), said — its incident already given back under this trip excepted
    (nothing to give)."""
    if not isinstance(esc, dict) or esc.get("escalation_type") != HELD_TYPE:
        return ""
    held = held_of(esc)
    key = str(held.get("motif") or "")
    if not key:
        return "a breaker's card without an incident: nothing is given back to the autonomy"
    now, name = (clock or _clock)(), envelope_of(held)
    try:
        with _lock():
            state = load()
            env = state["envelopes"][name]
            _settle(env, now, name)
            if not env.get("trip"):
                _save(state)
                return "action breaker already re-armed: nothing to give back"
            if key not in env["allowed"]:        # a replay of its own cards never acknowledges a trip after
                stale = _stale(held, env["trip"])
                if stale:                        # DJA1b: bound to its trip — nothing given to the new one
                    log.warning("%s", stale)
                    return stale
                env["allowed"][key] = {"at": now, "card": str(esc.get("id") or "")[:64]}
                env["trip"]["acknowledged"] = True
                _save(state)
    except Exception as exc:                     # unreadable, a lock that does not come, anything: nothing given
        line = f"action breaker: incident not given back to the autonomy — {type(exc).__name__}: {str(exc)[:200]}"
        log.warning("%s", line)
        return line
    line = f"action breaker: incident given back to the autonomy ({said_motif(held)}), until the re-arm"
    log.warning("%s", line)
    return line


def _stale(held: dict, trip: dict) -> str:
    """DJA1b (#1386): why a card gives nothing back to the trip open now — it was held under another, or it
    names none —, or "". Its other held actions are judged again under the current trip."""
    mine, now_id = str(held.get("trip") or ""), str(trip.get("id") or "")
    if mine and mine == now_id:
        return ""
    return (f"action breaker: incident not given back to the autonomy — this card was held under an earlier "
            f"trip ({mine[:40] or 'none named'}), and the breaker tripped again since ({now_id[:40]}): its own "
            "action ran as approved; its other held actions stay cards, judged under the current trip — approve "
            "a card of the current trip to give its incident back")


# ── the actions held for an incident given back: run by the watch ─────────────────────────────────

_TRIED: dict[str, str] = {}           # the cards this process tried (the file keeps them across a restart)


def given_back() -> bool:
    """A trip with an incident given back: the watch's cheap look before its pass (a local read)."""
    if not state_path().exists():
        return False
    try:
        state = load()
    except Unreadable:
        return False
    return any(e.get("trip") and e["allowed"] for e in state["envelopes"].values())


def replay_pass(connector, say=None, clock=None) -> list[dict]:
    """The watch's pass (every few seconds): each card the breaker held, still open, whose incident a human
    gave back, run as the approval would run it — its guards (`approval.approval_refusal`: the card's age,
    a restore since, its type; the perimeter; the address), under the VM's lock, the card settled, the
    action verified (`approval.verify_approved`: a card when it does not hold; JUG1's `autonomous_action`
    card when it holds). Counted as its incident's, given back (never in the count). Each card tried once —
    written on disk before it is run, never twice after a restart; a card refused, or whose action fails,
    stays to the human, said once. Returns what became of each card tried."""
    say = say or (lambda line: log.warning("%s", line))
    now = (clock or _clock)()
    try:
        state = load()
    except Unreadable:
        return []
    allowed = set()                       # (its count, its incident): a key given back in one count only
    for name, env in state["envelopes"].items():
        _settle(env, now, name)
        if env.get("trip"):
            allowed.update((name, k) for k in env["allowed"])
    if not allowed:
        return []
    tried = state["tried"]
    from glorfindel import escalations
    cards = [e for e in escalations.pending() if e.get("escalation_type") == HELD_TYPE
             and (envelope_of(held_of(e)), str(held_of(e).get("motif") or "")) in allowed
             and str(e.get("id") or "") not in tried and str(e.get("id") or "") not in _TRIED]
    return [_replay_one(connector, card, say, now) for card in cards]


def _mark_tried(cid: str, now: float) -> str:
    """The card written tried, on disk, before it runs: "" — or why not (then it does not run)."""
    try:
        with _lock():
            state = load()
            state["tried"] = {k: v for k, v in state["tried"].items() if now - v < _TRIED_KEEP_S}
            state["tried"][cid] = now
            _save(state)
    except Exception as exc:
        return f"its try could not be written ({type(exc).__name__})"
    return ""


def _replay_one(connector, card: dict, say, now: float) -> dict:
    from glorfindel import approval, corroboration
    from glorfindel.response.locks import _vm_lock, writer_wait_s
    cid, rid, action = str(card.get("id") or ""), str(card.get("resource_id") or ""), str(card.get("action") or "")
    vm = rid.rstrip("/").rsplit("/", 1)[-1]
    _TRIED[cid] = action
    why = _mark_tried(cid, now)
    why = why or approval.approval_refusal(card, vm) or ("" if approval.in_perimeter(rid) else
                                                         f"{vm} is not a VM of the watch's perimeter")
    ip, params = "", card.get("action_params") if isinstance(card.get("action_params"), dict) else {}
    if not why and action not in COUNTED:
        why = f"the action '{action[:40]}' is not one the breaker holds"
    if not why and action == "block_suspicious_ip":
        ip, why = approval.address_refusal(str(params.get("ip") or ""))
    corr = card.get("corroboration") if isinstance(card.get("corroboration"), dict) else {}
    # Constat 5: its proof stands, or a human — for an address, its flows, about that address (ISO9, R-B05).
    if not why and not corroboration.passes(action, corr, ip):
        why = (f"its proof does not stand (corroboration: {str(corr.get('status') or 'none')[:20]}"
               + (f", {str(corr.get('source') or 'none')[:40]}" if action in corroboration.ADDRESS_ACTIONS else "")
               + ")")
    if not why:
        v = (_INSTALLED or Breaker(say=say)).admit(rid, action, {**held_of(card), "key": held_of(card)["motif"]})
        why = "" if v.ok else "held again (the breaker re-armed, or its state is unreadable)"
    if why:
        say(f"action breaker: card {cid[:8]} ({action} on {vm}) left to the human — {why}")
        return {"card": cid, "outcome": "refused", "why": why}
    try:
        with _vm_lock(vm, timeout=writer_wait_s()):
            from glorfindel.response.forensic_source import isolate, withheld_of_card     # ISO10b: as the card said
            result = (isolate(connector, rid, withheld_of_card(card)) if action == "isolate_vm" else
                      connector.block_suspicious_ip(ip, rid, "vm", False, params.get("port")))
            if action == "block_suspicious_ip":       # ISO6b: the cut its card announced, on the proof held here
                from glorfindel import block_cut
                result = block_cut.after_block(connector, rid, ip, result, block_cut.held(card, rid, ip))
    except Exception as exc:
        why = f"{type(exc).__name__}: {str(exc)[:200]}"
        say(f"action breaker: card {cid[:8]} ({action} on {vm}) failed, left to the human — {why}")
        return {"card": cid, "outcome": "failed", "why": why}
    return _settled(connector, card, action, rid, ip, result, say)


def _settled(connector, card: dict, action: str, rid: str, ip: str, result, say) -> dict:
    """The action done: its card settled — a store that cannot be rewritten never stops the check (SEC-B, as
    `queue_watch._settle`: the action is done, the card stays open, said) —, then always verified, and its
    card `autonomous_action` when the check holds."""
    from glorfindel import approval, escalations
    cid, vm = str(card.get("id") or ""), rid.rstrip("/").rsplit("/", 1)[-1]
    try:
        escalations.resolve(cid, note="gone alone: its incident given back to the autonomy by a human (DJA1)")
    except Exception as exc:          # SEC-B: the action is done; the card stays open, said
        say(f"action breaker: card {cid[:8]} not settled ({type(exc).__name__}: {str(exc)[:120]}) — the action "
            "is done, the card stays open")
    verification = approval.verify_approved(connector, card, action, rid, result, ip, signal_id=f"breaker-{cid}")
    if verification.get("verified") is True:
        _executed_card(card, action, rid, ip, verification, say)
    say(f"action breaker: '{action}' on {vm} done, its incident given back to the autonomy "
        f"({said_motif(held_of(card))}) — verified: {verification.get('verified')}")
    return {"card": cid, "outcome": "done", "verified": verification.get("verified")}


def _executed_card(card: dict, action: str, rid: str, ip: str, verification: dict, say) -> None:
    """JUG1's card of an action taken alone, once its check held — the trace of the replay, to judge."""
    from glorfindel import escalations
    # ISO28 (R-A08), QUN1 (#2120): as the autonomous card says them — card text only, nothing judged on it.
    note = " ; ".join(str(n) for n in (verification.get("same_address_note"),
                                       verification.get("quarantine_unowned_note")) if n)
    try:
        escalations.record(
            signal_id=str(card.get("signal_id") or f"breaker-{card.get('id')}"), resource_id=rid, action=action,
            escalation_type=escalations.EXECUTED_TYPE,
            reason=(f"{escalations._ACTION_LABELS.get(action, action)}{f' ({ip})' if ip else ''} by Glorfindel "
                    "alone, its incident given back by a human from the action breaker's card, verified on Azure."
                    + (f" {note}." if note else "")
                    + " To judge: Right if the action was justified and proportionate, Wrong otherwise."),
            action_key=escalations.executed_key(str(card.get("signal_id") or ""), rid, action, ip),
            executed={"action": action, "mode": "action_breaker", "verification": verification,
                      "at": verification.get("verified_at") or "", **({"note": note} if note else {})},
            rule_name=str(card.get("rule_name") or ""), source=str(card.get("source") or ""),
            ttp=str(card.get("ttp") or ""), severity=str(card.get("severity") or ""))
    except Exception as exc:
        say(f"action breaker: its card of the action taken alone not written ({type(exc).__name__})")


# ── what is said: the console, the CLI, the journal ───────────────────────────────────────────────

def _env_view(env: dict, now: float) -> dict:
    trip = env.get("trip")
    allowed = [dict(zip(("rule", "origin", "source"), k.split("|", 2))) for k in sorted(env["allowed"])]
    out = {"state": "tripped" if trip else "armed", "count": counted(env, now), "allowed": allowed}
    if trip:
        out.update(since=_iso(trip["at"]), rearm_at=_iso(trip["at"] + WINDOW_S), held=int(trip["held"]),
                   why=str(trip["why"]))
    return out


def view(now: float | None = None) -> dict:
    """The breaker as it stands, read only (the console, `glorfindel status`): each count (`envelopes`, the
    real and the exercises) armed, tripped or unreadable (said as tripped); `state`, the real's. Never
    raises: anything unforeseen is said unreadable."""
    base = {"threshold": THRESHOLD, "window_s": int(WINDOW_S)}
    try:
        now = _clock() if now is None else now
        state = load()
        envs = {}
        for name, env in state["envelopes"].items():
            _settle(env, now, name)
            envs[name] = _env_view(env, now)
    except Exception as exc:
        why = str(exc) if isinstance(exc, Unreadable) else f"{type(exc).__name__}: {str(exc)[:200]}"
        bad = {"state": "unreadable", "why": why, "count": None, "allowed": []}
        return {**base, **bad, "envelopes": {name: dict(bad) for name in ENVELOPES}}
    return {**base, **envs[REAL], "envelopes": envs}


def _said_one(name: str, v: dict) -> str:
    who = f"action breaker of {_said_env(name)}"
    if v["state"] == "unreadable":
        return (f"{who}: state unreadable ({v.get('why')}) — held tripped: every autonomous isolation or block "
                "becomes a card")
    if v["state"] == "armed":
        return (f"{who}: armed — {v['count']} isolation(s) or block(s) gone alone in 15 min (beyond {THRESHOLD}, "
                "on the whole fleet, its disruptive autonomy is suspended)")
    given = "; ".join(said_motif(a) for a in v.get("allowed") or [])
    return (f"{who}: TRIPPED since {v['since'][11:19]} UTC — {_suspended(name)} ({v.get('held', 0)} action(s) "
            "held); " + (f"given back: {given}; " if given else "")
            + f"re-arms at {v['rearm_at'][11:19]} UTC, then trips again after 5 more if the burst goes on")


def said_lines(v: dict) -> list[str]:
    """One line a count — the real, then the exercises — for the journal and `glorfindel status`."""
    envs = v.get("envelopes") or {REAL: v}
    return [_said_one(name, envs[name]) for name in ENVELOPES if name in envs]


def said(v: dict) -> str:
    return " · ".join(said_lines(v))


def steps(v: dict) -> list[str]:
    """What to do about it, for `glorfindel status`: nothing when both counts are armed."""
    states = {e.get("state") for e in (v.get("envelopes") or {REAL: v}).values()}
    if states <= {"armed"}:
        return []
    out = list(_ALERT_STEPS)
    if "unreadable" in states:
        out.append(f"The state is in {state_path()} (and its mark {mark_path().name}): unreadable, it is held "
                   "tripped; written again at the next action held, it re-arms 15 min after.")
    return out
