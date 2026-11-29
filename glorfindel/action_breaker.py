"""DJA1 (#1307): the breaker of the actions — beyond 5 isolations or blocks gone alone in 15 minutes, on the
whole fleet, the disruptive autonomy is suspended (the maintainer's decisions of 23/11 and 29/11;
docs/glorfindel.md, « Le disjoncteur des actions » ; docs/raisonnement.md §2.3).

A burst of autonomous actions never goes alone: a rule too wide, a series of false positives, a loop. Past
the threshold, every new isolation or block becomes a card, and a human says whether it is real.

**The count.** Only what goes alone: an `isolate_vm` or a `block_suspicious_ip` every gate of `decide` let
go (`COUNTED`). An action a human approved, the snapshot, the release never count. On the whole fleet, in
a sliding window of `WINDOW_S` (15 min), `THRESHOLD` (5) at most: the sixth is held. The count is taken
when the decision is admitted, under the lock — two VMs deciding at once never both take the fifth place;
an action admitted that then fails at Azure still counts (the safe side).

**Tripped.** The action that would be the sixth, and every one after it, becomes a card of its own
(`HELD_TYPE`, « held: action breaker »), approvable in one click; an alert, critical, once a
trip (`ALERT_TYPE`, a card of the watch). The snapshot still goes alone, under the VM's mode: it is not
counted, never held here. The critical objects (PRI1) are held as the others: no exception (29/11).

**The card « is it real? ».** Its incident (`motif`) is the rule that detected and the source: the address
the detection names (none, for most rules), and the envelope, real or exercise — computed by the code from
the detection, never by the model. Approving one card of an incident (`approved`, from the approval's one
funnel, `approval.verify_approved`: the console's click, the signed queue's replay in the watch) runs its
action, gives the autonomy back to that incident alone — the same rules, the same source: its actions go
alone and no longer count — and the watch runs the other actions held for it (`replay_pass`, the approval's
guards, each verified). An action of another incident trips the breaker again: a new alert. Refusing (an
Ack, a verdict) leaves the cards to the human. The breaker re-arms once a whole window has passed with
nothing held (`WINDOW_S` after the last hold): the incidents given back are forgotten then.

**On disk, under a lock.** `~/.glorfindel/action_breaker.json`, written whole (never half a file), under
an flock (`response/locks._file_lock`): the watch counts and replays, the console approves — two
processes. It survives the watch's restart. **Unreadable never releases**: a file corrupt, of another
shape, a disk full, a lock that does not come — the action is held, said; a file absent while a trip is
witnessed (its mark `action_breaker.tripped`, or a card held still open) is a trip, started again now.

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
HELD_TYPE = "action_breaker"
ALERT_TYPE = "action_breaker_tripped"
HELD_WORDS = "held: action breaker"
VERSION = 1
LOCK_WAIT_S = 10.0
_KEEP_S = 2 * WINDOW_S        # what the file keeps of the actions: the window, and as much again to say it
_clock = time.time            # the breaker's clock (a test moves it)


class Unreadable(Exception):
    """The breaker's state cannot be read (or written): held, never released."""


def _home():
    from glorfindel import actions
    return actions._ISOLATION_STATE_DIR.parent


def state_path():
    return _home() / "action_breaker.json"


def mark_path():
    """The trip's second witness: written when it trips, removed when it re-arms."""
    return _home() / "action_breaker.tripped"


def _lock():
    from glorfindel.response.locks import _file_lock
    return _file_lock(_home() / "locks" / "action_breaker.lock", timeout=LOCK_WAIT_S)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _hm(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M:%S")


# ── the incident ──────────────────────────────────────────────────────────────────────────────────

def motif(signal: dict) -> dict:
    """The incident of a detection, as the code reads it: its rule (its TTP when no rule names it), the
    address it names (none for most), its envelope (real or exercise) — never the model's words."""
    from glorfindel import agent
    ctx = signal.get("context") or {}
    rule = str(ctx.get("rule_name") or "") or f"ttp:{signal.get('ttp') or '?'}"
    origin = str(agent._extract_suspicious_ip(signal) or "")
    try:
        source = agent._cycle_source(signal)[0] or "real"
    except Exception:          # never a cycle broken by its label: the real
        source = "real"
    return {"rule": rule[:200], "origin": origin[:64], "source": source, "key": f"{rule[:200]}|{origin[:64]}|{source}"}


def said_motif(m: dict) -> str:
    return (f"rule '{m.get('rule') or '?'}'" + (f", source {m['origin']}" if m.get("origin") else "")
            + (", exercise" if m.get("source") == "exercise" else ""))


# ── the file ──────────────────────────────────────────────────────────────────────────────────────

def _fresh() -> dict:
    return {"version": VERSION, "actions": [], "trip": None, "allowed": {}, "trips": 0}


def _witnessed() -> str:
    """Why an absent file is a trip all the same, or "": its mark, or a card it held still open."""
    if mark_path().exists():
        return f"its mark {mark_path().name} is there"
    try:
        from glorfindel import escalations
        if any(e.get("escalation_type") == HELD_TYPE for e in escalations.pending()):
            return "a card it held is still open"
    except Exception as exc:
        return f"the card store is unreadable ({type(exc).__name__})"
    return ""


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def _check(raw) -> dict:
    """The file's shape, strictly: anything else is unreadable (held)."""
    ok = (isinstance(raw, dict) and raw.get("version") == VERSION and isinstance(raw.get("actions"), list)
          and isinstance(raw.get("allowed"), dict) and (raw.get("trip") is None or isinstance(raw.get("trip"), dict))
          and _number(raw.get("trips", 0)))
    if ok:
        ok = all(isinstance(a, dict) and _number(a.get("at")) for a in raw["actions"])
    trip = raw.get("trip") if ok else None
    if ok and trip is not None:
        ok = _number(trip.get("at")) and _number(trip.get("last_held"))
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
        if state.get("trip"):
            if not mark_path().exists():
                _atomic_write_text(mark_path(), json.dumps({"trip": state["trip"].get("id", "")}))
        elif mark_path().exists():
            mark_path().unlink()
    except OSError as exc:
        raise Unreadable(f"its file cannot be written ({type(exc).__name__}: {str(exc)[:120]})") from None


def _settle(state: dict, now: float) -> str:
    """The window slid: old actions dropped; a trip past a whole window with nothing held re-armed — the
    incidents given back forgotten. Returns what re-armed, or ""."""
    state["actions"] = [a for a in state["actions"] if now - a["at"] < _KEEP_S]
    trip = state.get("trip")
    if trip and now - trip["last_held"] >= WINDOW_S:
        state["trip"], state["allowed"] = None, {}
        return (f"action breaker re-armed at {_hm(now)} UTC: nothing held since "
                f"{_hm(trip['last_held'])} UTC (15 min) — the incidents given back are forgotten")
    return ""


def counted(state: dict, now: float) -> int:
    """The actions gone alone in the window, an incident given back's excepted."""
    return sum(1 for a in state["actions"] if not a.get("exempt") and now - a["at"] < WINDOW_S)


# ── the verdict ───────────────────────────────────────────────────────────────────────────────────

@dataclass
class Verdict:
    """`admit`'s word: `ok` (gone alone; `exempt`: its incident given back), or held, with its `why`."""
    ok: bool
    exempt: bool = False
    count: int = 0
    why: str = ""
    trip: dict = field(default_factory=dict)


def _held_reason(action: str, confidence: float, v: Verdict, m: dict) -> str:
    lead = (f"Action '{action}' (confidence {confidence:.0%}) {HELD_WORDS} — "
            + (v.why if v.why else
               f"{v.count} isolations or blocks went alone in 15 min on the whole fleet (threshold "
               f"{THRESHOLD}): the disruptive autonomy is suspended everywhere, critical objects included."))
    return (f"{lead} Is it real? Approving this card runs the action, and those held for the same incident "
            f"({said_motif(m)}), and gives that incident alone its autonomy back; ignoring or acknowledging it "
            "leaves the cards to the human. The snapshot still goes alone, under the VM's mode. The breaker "
            "re-arms after 15 min with nothing held.")


_ALERT_STEPS = (
    "Read the cards 'held: action breaker': a rule too wide, false positives in series or a loop make a "
    "burst; a real attack too.",
    "It is real: approve one card of the incident — its held actions run, and it acts alone again (the same "
    "rule, the same source); another incident trips the breaker again.",
    "It is not real: acknowledge the cards, judge the rule (`glorfindel rules check`); the breaker re-arms by "
    "itself after 15 min with nothing held.",
)


def _alert_reason(trip: dict) -> str:
    return (f"Action breaker tripped at {_hm(trip['at'])} UTC: {trip.get('why') or ''} The disruptive "
            "autonomy is suspended on the whole fleet, critical objects included: every new isolation or block "
            "becomes a card 'held: action breaker'. The snapshot still goes alone, under the VM's mode. "
            "Approving a held card (it is real) gives its incident alone its autonomy back (the same rule, the "
            "same source); the breaker re-arms after 15 min with nothing held.")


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
        held. Never raises: an unreadable state holds it."""
        now = self._clock()
        vm = str(resource_id or "").rstrip("/").rsplit("/", 1)[-1][:80]
        lines: list[str] = []
        try:
            with _lock():
                v, alert = self._judged(now, m, vm, action, lines)
        except Unreadable as exc:            # the write refused (a disk full): held
            v, alert = self._unwritten(str(exc), now, m, vm, action, lines)
        except OSError as exc:               # its lock's file cannot be opened (a disk full): held
            v, alert = self._unwritten(f"its lock does not open ({type(exc).__name__})", now, m, vm, action, lines)
        except TimeoutError as exc:          # the lock never came: held
            v, alert = self._unwritten(f"its lock does not come ({exc})", now, m, vm, action, lines)
        for line in lines:
            self._say(line)
        if alert:
            self._alert(alert)
        return v

    def _judged(self, now: float, m: dict, vm: str, action: str, lines: list) -> tuple:
        """Under the lock: (verdict, the alert to say or None). Raises Unreadable when it cannot write."""
        try:
            state = load()
        except Unreadable as exc:
            return self._unreadable(str(exc), now, m, vm, action, lines)
        rearmed = _settle(state, now)
        if rearmed:
            lines.append(rearmed)
        trip = state.get("trip")
        entry = {"at": now, "vm": vm, "action": action, "motif": m["key"]}
        if trip and m["key"] in state["allowed"]:
            state["actions"].append({**entry, "exempt": True})
            _save(state)
            return Verdict(ok=True, exempt=True, count=counted(state, now)), None
        if not trip and counted(state, now) < THRESHOLD:
            state["actions"].append(entry)
            _save(state)
            return Verdict(ok=True, count=counted(state, now)), None
        return self._hold(state, now, m, vm, action, lines)

    def _hold(self, state: dict, now: float, m: dict, vm: str, action: str, lines: list) -> tuple:
        """Under the lock: the action held; the breaker trips if it had not, or again after an incident was
        given back (another incident) — an alert, once a trip."""
        n = counted(state, now)
        trip = state.get("trip")
        alert = None
        if trip is None or trip.get("acknowledged"):
            state["trips"] = int(state.get("trips", 0)) + 1
            why = (f"{n} isolations or blocks went alone in 15 min on the whole fleet (threshold {THRESHOLD}); "
                   f"the next, '{action}' on {vm} ({said_motif(m)}), is held." if trip is None else
                   f"an incident was given back to the autonomy, and another ({said_motif(m)}) would act alone: "
                   f"'{action}' on {vm} is held.")
            trip = {"id": f"{int(now)}-{state['trips']}", "at": now, "last_held": now, "motif": m["key"],
                    "held": 0, "acknowledged": False, "why": why}
            state["trip"] = trip
            alert = dict(trip)
            lines.append(f"action breaker TRIPPED at {_hm(now)} UTC: {why}")
        trip["last_held"] = now
        trip["held"] = int(trip.get("held", 0)) + 1
        _save(state)                         # Unreadable (a disk full): the caller holds all the same
        lines.append(f"action breaker: '{action}' on {vm} held ({said_motif(m)}) — a card")
        return Verdict(ok=False, count=n, trip=dict(trip)), alert

    def _unreadable(self, why: str, now: float, m: dict, vm: str, action: str, lines: list) -> tuple:
        """Under the lock: the state unreadable — held, and the trip started again now, written over it (it
        re-arms after a window with nothing held; never released by what could not be read). Raises
        Unreadable when it cannot be written either."""
        state = _fresh()
        state["trips"] = 1
        said_why = f"the breaker's state is unreadable ({why}): it is held tripped."
        trip = {"id": f"{int(now)}-u", "at": now, "last_held": now, "motif": m["key"], "held": 1,
                "acknowledged": False, "why": said_why}
        state["trip"] = trip
        _save(state)
        lines.append(f"action breaker: state unreadable ({why}) — held tripped, '{action}' on {vm} held")
        return Verdict(ok=False, why=said_why, trip=dict(trip)), dict(trip)

    def _unwritten(self, why: str, now: float, m: dict, vm: str, action: str, lines: list) -> tuple:
        """The state cannot be written (or its lock never comes): held, said; the alert once for this
        process — nothing on disk keeps it said."""
        said_why = f"the breaker's state cannot be written ({why}): nothing goes alone until it can be."
        trip = {"id": f"{int(now)}-w", "at": now, "last_held": now, "motif": m["key"], "why": said_why}
        lines.append(f"action breaker: {said_why} '{action}' on {vm} held")
        first = not self._unwritten_said
        self._unwritten_said = True
        return Verdict(ok=False, why=said_why, trip=dict(trip)), (dict(trip) if first else None)

    def _alert(self, trip: dict) -> None:
        """Outside the lock: a card of the watch, critical, once a trip (none in dry-run)."""
        reason = _alert_reason(trip)
        if self.dry_run:
            return
        try:
            from glorfindel import escalations
            escalations.record(signal_id=f"action-breaker-{trip.get('id', '')}", resource_id="", action="",
                               escalation_type=ALERT_TYPE, reason=reason, severity="critical",
                               suggested_steps=list(_ALERT_STEPS))
        except Exception as exc:
            self._say(f"action breaker: alert not written ({type(exc).__name__}: {str(exc)[:200]})")

    def said(self) -> str:
        return said(view(self._clock()))


_INSTALLED: Breaker | None = None


def install(breaker: Breaker | None) -> Breaker | None:
    """The breaker `decide` asks, for this process; the previous one returned."""
    global _INSTALLED
    previous, _INSTALLED = _INSTALLED, breaker
    return previous


def judge(d: dict, signal: dict) -> dict:
    """`decide`'s gate (DJA1), after the agreement of the draws: an isolation or a block every gate let go
    alone is admitted or held — `held_by` « breaker », its card's reason. Never a hold of another gate
    lifted: a decision escalated already, or another action, is not asked. Returns what the card keeps of
    it (its incident), or {} when it goes (or no breaker is installed)."""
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
            "trip": str(v.trip.get("id") or "")}


# ── the card approved: the incident given back ────────────────────────────────────────────────────

def held_of(esc: dict) -> dict:
    """What a card the breaker held keeps of it (`judge`), or {}: its incident (`motif`), its rule, its
    source."""
    held = esc.get("breaker") if isinstance(esc, dict) else None
    return held if isinstance(held, dict) and isinstance(held.get("motif"), str) else {}


def approved(esc: dict, clock=None) -> str:
    """A card the breaker held, approved by a human (`approval.verify_approved`, every path of an approval):
    its incident given back — its actions go alone and no longer count, until the breaker re-arms; the trip
    acknowledged (another incident trips it again). Returns what is said, "" for another card. Never
    raises: unreadable, the incident is not given back (said; the other cards stay to the human)."""
    if not isinstance(esc, dict) or esc.get("escalation_type") != HELD_TYPE:
        return ""
    held = held_of(esc)
    key = str(held.get("motif") or "")
    if not key:
        return "a breaker's card without an incident: nothing is given back to the autonomy"
    now = (clock or _clock)()
    try:
        with _lock():
            state = load()
            _settle(state, now)
            if not state.get("trip"):
                _save(state)
                return "action breaker already re-armed: nothing to give back"
            if key not in state["allowed"]:      # a replay of its own cards never acknowledges a trip after
                state["allowed"][key] = {"at": now, "card": str(esc.get("id") or "")[:64]}
                state["trip"]["acknowledged"] = True
                _save(state)
    except (Unreadable, TimeoutError, OSError) as exc:
        line = f"action breaker: incident not given back to the autonomy — {exc}"
        log.warning("%s", line)
        return line
    line = f"action breaker: incident given back to the autonomy ({said_motif(held)}), until the re-arm"
    log.warning("%s", line)
    return line


# ── the actions held for an incident given back: run by the watch ─────────────────────────────────

_TRIED: dict[str, str] = {}           # the cards this process tried once (never every pass again)


def given_back() -> bool:
    """A trip with an incident given back: the watch's cheap look before its pass (a local read)."""
    if not state_path().exists():
        return False
    try:
        state = load()
    except Unreadable:
        return False
    return bool(state.get("trip") and state["allowed"])


def replay_pass(connector, say=None, clock=None) -> list[dict]:
    """The watch's pass (every few seconds): each card the breaker held, still open, whose incident a human
    gave back, run as the approval would run it — its guards (`approval.approval_refusal`: the card's age,
    a restore since, its type; the perimeter; the address), under the VM's lock, the card settled, the
    action verified (`approval.verify_approved`: a card when it does not hold). Counted as its incident's,
    given back (never in the count). A card refused, or whose action fails, stays to the human, said once.
    Returns what became of each card tried."""
    say = say or (lambda line: log.warning("%s", line))
    try:
        state = load()
    except Unreadable:
        return []
    _settle(state, (clock or _clock)())
    if not state.get("trip") or not state["allowed"]:
        return []
    from glorfindel import escalations
    cards = [e for e in escalations.pending() if e.get("escalation_type") == HELD_TYPE
             and str(held_of(e).get("motif") or "") in state["allowed"] and str(e.get("id") or "") not in _TRIED]
    return [_replay_one(connector, card, say) for card in cards]


def _replay_one(connector, card: dict, say) -> dict:
    from glorfindel import approval, escalations
    from glorfindel.response.locks import _vm_lock, writer_wait_s
    cid, rid, action = str(card.get("id") or ""), str(card.get("resource_id") or ""), str(card.get("action") or "")
    vm = rid.rstrip("/").rsplit("/", 1)[-1]
    _TRIED[cid] = action
    why = approval.approval_refusal(card, vm) or ("" if approval.in_perimeter(rid) else
                                                  f"{vm} is not a VM of the watch's perimeter")
    ip, params = "", card.get("action_params") if isinstance(card.get("action_params"), dict) else {}
    if not why and action not in COUNTED:
        why = f"the action '{action[:40]}' is not one the breaker holds"
    if not why and action == "block_suspicious_ip":
        ip, why = approval.address_refusal(str(params.get("ip") or ""))
    breaker = _INSTALLED or Breaker(say=say)
    if not why:
        v = breaker.admit(rid, action, {**held_of(card), "key": held_of(card)["motif"]})
        why = "" if v.ok else "held again (the breaker re-armed, or its state is unreadable)"
    if why:
        say(f"action breaker: card {cid[:8]} ({action} on {vm}) left to the human — {why}")
        return {"card": cid, "outcome": "refused", "why": why}
    try:
        with _vm_lock(vm, timeout=writer_wait_s()):
            result = (connector.isolate_vm(rid) if action == "isolate_vm" else
                      connector.block_suspicious_ip(ip, rid, "vm", False, params.get("port")))
    except Exception as exc:
        why = f"{type(exc).__name__}: {str(exc)[:200]}"
        say(f"action breaker: card {cid[:8]} ({action} on {vm}) failed, left to the human — {why}")
        return {"card": cid, "outcome": "failed", "why": why}
    escalations.resolve(cid, note="gone alone: its incident given back to the autonomy by a human (DJA1)")
    verification = approval.verify_approved(connector, card, action, rid, result, ip, signal_id=f"breaker-{cid}")
    say(f"action breaker: '{action}' on {vm} done, its incident given back to the autonomy "
        f"({said_motif(held_of(card))}) — verified: {verification.get('verified')}")
    return {"card": cid, "outcome": "done", "verified": verification.get("verified")}


# ── what is said: the console, the CLI, the journal ───────────────────────────────────────────────

def view(now: float | None = None) -> dict:
    """The breaker as it stands, read only (the console, `glorfindel status`): `state` armed, tripped or
    unreadable (said as tripped). Never raises."""
    now = _clock() if now is None else now
    base = {"threshold": THRESHOLD, "window_s": int(WINDOW_S)}
    try:
        state = load()
    except Unreadable as exc:
        return {**base, "state": "unreadable", "why": str(exc), "count": None, "allowed": []}
    _settle(state, now)
    trip = state.get("trip")
    allowed = [dict(zip(("rule", "origin", "source"), k.split("|", 2))) for k in sorted(state["allowed"])]
    out = {**base, "state": "tripped" if trip else "armed", "count": counted(state, now), "allowed": allowed}
    if trip:
        out.update(since=_iso(trip["at"]), rearm_at=_iso(trip["last_held"] + WINDOW_S),
                   held=int(trip.get("held", 0)), why=str(trip.get("why") or ""))
    return out


def said(v: dict) -> str:
    """One line, in French, for the journal and `glorfindel status`."""
    if v["state"] == "unreadable":
        return (f"action breaker: state unreadable ({v.get('why')}) — held tripped: every autonomous isolation "
                "or block becomes a card")
    if v["state"] == "armed":
        return (f"action breaker: armed — {v['count']} isolation(s) or block(s) gone alone in 15 min (beyond "
                f"{THRESHOLD}, on the whole fleet, the disruptive autonomy is suspended)")
    given = "; ".join(said_motif(a) for a in v.get("allowed") or [])
    return (f"action breaker: TRIPPED since {v['since'][11:19]} UTC — the disruptive autonomy is suspended "
            f"on the whole fleet, critical objects included ({v.get('held', 0)} action(s) held); "
            + (f"given back: {given}; " if given else "")
            + f"re-arms at {v['rearm_at'][11:19]} UTC if nothing is held until then")


def steps(v: dict) -> list[str]:
    """What to do about it, for `glorfindel status`: nothing when armed."""
    if v["state"] == "armed":
        return []
    out = list(_ALERT_STEPS)
    if v["state"] == "unreadable":
        out.append(f"The state is in {state_path()} (and its mark {mark_path().name}): unreadable, it is held "
                   "tripped; written again at the next action held, it re-arms after 15 min with nothing held.")
    return out
