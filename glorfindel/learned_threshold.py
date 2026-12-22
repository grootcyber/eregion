"""CAL1 (#1323): the confidence threshold learned per action, from the verdicts and the bench — never from the
confidence itself (the maintainer's decisions of 23/11 and 29/11; `docs/design/enquete-raisonnee.md` §15, §3.4;
docs/raisonnement.md, « La porte de confiance apprise » ; docs/observation.md, « Le seuil appris »).

**The confidence of a decision is the median of its draws** (`median`): the first draw and the confirming ones
of D-1 that propose the decision's action, a failed call left out (it gave none) — the first draw's alone when no
other does. Before CAL1 the card, the cycle line and the report carried the
first draw's. The gate still judges each draw as it comes — the first before the draws are paid, each confirming
one in `_confirming_draws` — and the agreement asks every draw above the threshold: the median of an agreed
decision is above it by construction.

**The table** (`table`), one per action of `TARGETS`, by band of confidence (`BANDS`), drawn from the cards
alone — no call to the cloud, none to the model:
- a card counts when it carries a decision of the model on one of these actions, at a confidence its verdict
  judged (`calibration.judged_confidence`, B4a) — never a card whose action the code proposed (`CODE_PROPOSED`),
  nor a snapshot the rule's ceiling brought back from the model's isolation (`ceiling.lowered`: its confidence is
  the isolation's); a card that cannot be read (a field of another type) is skipped and counted (`unread`), said,
  and never takes the table down;
- **a card one of whose draws the fallback model answered** (RFS1, its `refusal`; `decision_refusal.learns`) never
  says « right » here, and its « wrong » is an error that fills no band: the verdicts of one model never lower the
  threshold of the other, a wrong of either tightens it;
- **its truth is read by `apprentissage.verite`** (ENQ6a), never from the confidence: after a gesture (isolate,
  block, snapshot), a false alarm is an error, and so is an action too strong — the attack was real, the gesture
  was not the right one —, and a « wrong » whose cause is unsaid (one of the two: the side to err on); after a
  release, a real attack still there is the error;
- **the bench weighs more** (`BENCH_WEIGHT` 1.0 against a human verdict's `VERDICT_WEIGHT` 0.8, the weights of
  `knowledge.poids`, §3.3 — copied, so that the gate never imports the base): an exercise's card counts
  only when its verdict proposed (VP1) was confirmed (`apprentissage.banc_confirme`) — the declared attack, its
  decision right. **An exercise not confirmed teaches nothing**, nor one judged by hand.

**The threshold per action** (`learned`): the lowest confidence where the error stays under the action's target
(isolate 5 %, block 5 %, snapshot 20 %, release 2 %), on bands filled enough:
- **the minimal count of a band** (`min_count`) is ⌈3 / target⌉ weighted cards — 60, 60, 15, 150: the rule of
  three, the fewest decisions without an error for which the error's upper bound at 95 % is the target. Under it,
  a band says nothing that lowers;
- **a band fails** when its weighted errors reach the target over at least that count of **human verdicts** —
  the bench's weight left out of that count: an exercise is a real attack, it only ever says « right », and it
  would dilute the errors seen on real traffic. Three weighted errors (four human « wrong ») in a band raise the
  threshold above it, whatever the bench says there: tightening needs less proof than relaxing. The bench still
  fills the bands and weighs more where it knows something — for a lowering;
- **raising applies alone, and is said** (the watch's console, the cycle line, the report): the threshold goes
  above the highest band that fails — above all of them (`ABOVE_ALL`) when the last one does: that action never
  goes alone;
- **lowering is proposed on a card** (`CARD_TYPE`), which a human accepts (`accept`); in force while the base is
  the one it lowered and the table still holds it, never under the floor;
- **the floor** (`FLOOR`, 0.6): one band under the default 0.7, never more. Below it, the model doubts as much as
  it believes — the harness of 24/11 measured 0.45 to 0.62 where a memory said benign and the gate held it —:
  no verdict makes it act alone there;
- **a grave detection never reads a lowered threshold** — a technique of `GRAVE_TTPS` or a compromise (COR1),
  `decision_queue.gravity` above LOW — **nor any release** (`ALWAYS_GRAVE`: its `recovery_complete` carries no
  technique; the release after a restore waits as a grave one in `decision_queue` too, whatever its technique): the
  raise applies to them, never the accepted lowering — and no lowering of the release is ever proposed;
- **an acceptance is read only on its card as `accept` writes it**: resolved, its key the one of its action, its
  base and its lowering (`key`); the console accepts on the base written on the card, the watch applies it only
  under that same base;
- **an unreadable table keeps the base** (0.7 by default), **or the action's last raise kept** (CAL1b,
  `threshold_hold`), and says so; a malformed base holds every action, as before (G2); **an accepted lowering
  lapses after 90 days**, proposed again on a card while the table holds it (CAL1b).

**Where.** `agent.decide` asks `for_decision` for the first draw's action (one line: the gate's comparison
does not change, the threshold is a float that says itself); the watch's housekeeping writes the proposals (`passe`,
under the cards' lock: two processes never write two); the console and `glorfindel report` read `state`. The
model is shown nothing of it: the threshold is code, never a word of the prompt.
"""
from __future__ import annotations

import hashlib
import math
import statistics
from datetime import datetime, timedelta, timezone

TARGETS = {"isolate_vm": 0.05, "block_suspicious_ip": 0.05, "snapshot": 0.20, "release_isolation": 0.02}
ACTIONS = tuple(TARGETS)
FLOOR = 0.6
BENCH_WEIGHT, VERDICT_WEIGHT = 1.0, 0.8   # §3.3's weights (knowledge.POIDS): the base itself never imported here
ABOVE_ALL = 1.01                   # above every confidence: the action never goes alone
_EPS = 1e-9
# (label, bottom, top): closed at the bottom, open at the top, the last closed at 1. Under the floor, one band:
# counted, said, never a threshold.
BANDS: tuple[tuple[str, float, float], ...] = (
    ("(0, 0.6)", 0.0, 0.6),
    ("[0.6, 0.7)", 0.6, 0.7),
    ("[0.7, 0.8)", 0.7, 0.8),
    ("[0.8, 0.9)", 0.8, 0.9),
    ("[0.9, 1]", 0.9, 1.0),
)
CARD_TYPE = "threshold_proposal"
FIELD = "threshold"
# The cards whose action the code proposed, never the model's: its confidence judged another action.
CODE_PROPOSED = frozenset({"floor_proposal", "lateral_source", CARD_TYPE})
# The actions that never read a lowered threshold, whatever their detection: the release (its signal names no technique).
ALWAYS_GRAVE = frozenset({"release_isolation"})
REPROPOSE_AFTER = timedelta(days=30)   # a lowering left (not accepted) is not proposed again before
DEFAULT, RAISED, LOWERED, MALFORMED, UNREADABLE = "default", "raised", "lowered", "malformed", "unreadable"
NOTE_MAX = 300


def min_count(action: str) -> int:
    """The weighted count a band needs before it may lower the threshold: the rule of three, ⌈3 / target⌉."""
    return math.ceil(3.0 / TARGETS[action] - _EPS)


def median(draws: list[dict], action: str | None = None) -> float:
    """The confidence of a decision: the median of its draws' that propose `action` (any, when None) — a failed
    call gave none, left out. The first draw's alone when no other answered (one draw, or none asked)."""
    values = [float(x["confidence"]) for x in draws if isinstance(x, dict) and not x.get("error")
              and (action is None or x.get("action") == action)
              and isinstance(x.get("confidence"), (int, float)) and not isinstance(x.get("confidence"), bool)]
    if not values:
        return float(draws[0].get("confidence") or 0.0) if draws else 0.0
    return statistics.median(values)


# ── the table ─────────────────────────────────────────────────────────────────────────────────────

def outcome(card: dict) -> tuple[str, float] | None:
    """What a card teaches the table: ("right" | "wrong", its weight), or None (the module's docstring)."""
    from glorfindel import calibration, escalations, verdict_cause
    from glorfindel.enquiry import apprentissage
    if not isinstance(card, dict) or card.get("action") not in TARGETS:
        return None
    if card.get("escalation_type") in CODE_PROPOSED or not escalations.is_decision(card):
        return None
    if isinstance(card.get("ceiling"), dict) and card["ceiling"].get("lowered"):
        return None                            # the rule's ceiling brought it back: the confidence is the isolation's
    if calibration.judged_confidence(card) is None:
        return None
    if card.get("source") == "exercise":       # only the bench confirmed (VP1): the declared attack, its decision
        return ("right", BENCH_WEIGHT) if apprentissage.banc_confirme(card) else None
    truth, verdict = apprentissage.verite(card), card.get("verdict")
    weight = VERDICT_WEIGHT
    if not verdict_cause.gesture(card.get("action")):     # a release: the attack still there is the error
        return {apprentissage.BENIN: ("right", weight), apprentissage.ATTAQUE: ("wrong", weight)}.get(truth)
    if truth == apprentissage.ATTAQUE and verdict == "right":
        return "right", weight
    if verdict == "wrong":                     # a false alarm, too strong, or unsaid: an error of the action
        return "wrong", weight
    return None


def band_of(confidence: float) -> str:
    for label, bottom, top in BANDS[:-1]:
        if bottom <= confidence < top:
            return label
    return BANDS[-1][0]


def _row(label: str, bottom: float, top: float) -> dict:
    return {"band": label, "bottom": bottom, "top": top, "weight": 0.0, "human_weight": 0.0, "errors": 0.0,
            "cards": 0, "bench": 0}


def table(cards) -> dict[str, list[dict]]:
    """Per action, its bands: the weighted count, the human verdicts' part, the weighted errors, the cards, those of
    the bench."""
    return table_read(cards)[0]


def table_read(cards) -> tuple[dict[str, list[dict]], int]:
    """`table`, and the count of the cards that could not be read — each skipped, never the table taken down."""
    from glorfindel import calibration, decision_refusal
    out = {a: [_row(*b) for b in BANDS] for a in ACTIONS}
    unread = 0
    for card in cards or ():
        try:
            taught = outcome(card)
            if taught is None:
                continue
            said, weight = taught
            label = band_of(calibration.judged_confidence(card))
            teaches, fills = decision_refusal.learns(card, said)      # RFS1: a verdict on the fallback model
        except Exception:                      # a field of another type: skipped, counted, said
            unread += 1
            continue
        if not teaches:
            continue
        row = next(r for r in out[card["action"]] if r["band"] == label)
        bench = card.get("source") == "exercise"
        row["weight"] += weight if fills else 0.0
        row["human_weight"] += weight if fills and not bench else 0.0
        row["errors"] += weight if said == "wrong" else 0.0
        row["cards"] += 1
        row["bench"] += bench
    for action, rows in out.items():
        for r in rows:
            r.update(_judged(r, action))
    return out, unread


def _judged(r: dict, action: str) -> dict:
    """A band filled (its count at least `min_count`), its error rate, and whether it holds or fails its target."""
    target, need = TARGETS[action], min_count(action)
    filled = r["weight"] >= need - _EPS
    rate = min(1.0, r["errors"] / r["weight"]) if r["weight"] > 0 else None
    fails = r["errors"] >= target * max(r["human_weight"], need) - _EPS and r["errors"] > 0   # the bench never dilutes
    return {"filled": filled, "error_rate": rate, "fails": fails,
            "holds": filled and not fails and rate is not None and rate < target}


def learned(rows: list[dict], base: float) -> tuple[float, float | None]:
    """(raised, lower): the threshold the bands raise to (the base when none fails above it; `ABOVE_ALL` when the
    last band fails), and the lowest bottom under the base, at the floor or above, from which every band up to the
    base holds — None when no lowering is held, or when a band raises."""
    failing = [r for r in rows if r["fails"]]
    raised = base
    if failing:
        top = max(r["top"] for r in failing)
        raised = ABOVE_ALL if top >= BANDS[-1][2] else max(base, top)
    if raised > base:
        return raised, None
    lower = None
    for bottom in sorted({r["bottom"] for r in rows if FLOOR - _EPS <= r["bottom"] < base - _EPS}):
        under = [r for r in rows if bottom - _EPS <= r["bottom"] < base - _EPS]
        if under and all(r["holds"] for r in under):
            lower = bottom
            break
    return raised, lower


# ── the threshold of one decision ────────────────────────────────────────────────────────────────

class Threshold(float):
    """The gate's threshold for one decision: the float the gate compares as before, with what it says when it is
    not the base (`said`, added to the gate's card) and its state (`etat`, on the cycle's line)."""
    etat: dict
    said: str

    def __new__(cls, value: float, etat: dict, said: str = "") -> "Threshold":
        obj = super().__new__(cls, value)
        obj.etat, obj.said = etat, said
        return obj


def pct(x: float) -> str:
    return "no confidence (every one held)" if x > 1.0 else f"{x:.0%}"


def accepted(cards, action: str, base: float, now: datetime | None = None) -> tuple[float | None, dict | None]:
    """(the lowering a human accepted for `action` from `base`, at the floor or above, less than 90 days ago — the
    latest; None), and when none is in force, what says the last one that lapsed (CAL1b, `threshold_hold.lapsed`)."""
    from glorfindel import threshold_hold
    now = now or datetime.now(timezone.utc)
    out, gone = None, None
    for c in cards or ():
        t = c.get(FIELD) if isinstance(c, dict) and c.get("escalation_type") == CARD_TYPE else None
        if not isinstance(t, dict) or not isinstance(t.get("acceptee"), dict) or t.get("action") != action:
            continue
        to, frm = t.get("vers"), t.get("base")
        if not (isinstance(to, (int, float)) and not isinstance(to, bool) and isinstance(frm, (int, float))
                and abs(frm - base) < _EPS and FLOOR - _EPS <= to < base):
            continue
        if c.get("status") != "resolved":      # an acceptance written on a card still pending: not `accept`'s
            continue
        if c.get("signal_id") != key(action, float(frm), float(to)):      # another lowering's card
            continue
        if (lapse := threshold_hold.lapsed(c, t, now)) is not None:      # past 90 days: it acts no more
            gone = lapse
            continue
        out = float(to)
    return out, (None if out is not None else gone)


def applied(action: str, rows: list[dict], cards, base: float, grave: bool,
            now: datetime | None = None) -> tuple[float, str, dict]:
    """(the threshold the gate applies, its source, what the table says) for `action` (the module's docstring)."""
    raised, lower = learned(rows, base)
    grave = grave or action in ALWAYS_GRAVE
    if action in ALWAYS_GRAVE:
        lower = None                           # never lowered: nothing to propose
    said = {"raised": raised if raised > base else None, "lowering": lower}
    if raised > base:
        return raised, RAISED, said
    to, said["expired"] = accepted(cards, action, base, now)
    said["accepted"] = to
    if to is not None and lower is not None and lower <= to + _EPS and not grave:
        return to, LOWERED, said
    return base, DEFAULT, said


def for_decision(action, signal: dict, base: float, now: datetime | None = None, keep: bool = True,
                 other: bool = False) -> Threshold:
    """The threshold the gate applies to `action` on this decision: the base (`agent._confidence_threshold`), raised
    alone by the table, or lowered as a human accepted — never for a grave technique, nor past 90 days. The table
    unreadable or absent: the base, or the last raise kept (CAL1b), said. A raise computed is kept, none removed —
    never in dry-run (`keep` False: nothing written). `other` (RFS1): the decision is the fallback model's, after a
    refusal — a lowering, accepted on the verdicts of both, never applies to it. Never raises."""
    from glorfindel import decision_queue, escalations, threshold_hold as hold
    now = now or datetime.now(timezone.utc)
    action = str(action or "")
    signal = signal if isinstance(signal, dict) else {}
    grave = decision_queue.gravity(signal) != decision_queue.LOW or action in ALWAYS_GRAVE
    etat = {"action": action, "base": base if math.isfinite(base) else None, "source": DEFAULT, "grave": grave}
    if not math.isfinite(base):
        return Threshold(base, {**etat, "applied": None, "source": MALFORMED})
    if action not in TARGETS:
        return Threshold(base, {**etat, "applied": base})
    try:
        hold.absent(action, base, now)                           # CAL1b: an absent store never lets a raise go
        cards = escalations.all_escalations()
        t, unread = table_read(cards)
        value, source, said = applied(action, t[action], cards, base, grave or other, now)
    except Exception as exc:                  # never a decision lost to its table: the base, said
        why = f"{type(exc).__name__}: {str(exc)[:120]}"
        value, source, kept = hold.held(action, base, now)       # CAL1b: max(base, the last raise kept)
        etat.update(applied=value, source=source, why=why, **kept)
        return Threshold(value, etat, hold.held_said(action, value, source, why, kept))
    etat.update(applied=value, source=source, unread=unread, **said)
    if keep and (unwritten := hold.follow(action, said["raised"], base, now)):     # CAL1b: never in dry-run
        etat["raise_unwritten"] = unwritten
    if source == RAISED:
        return Threshold(value, etat, f" (threshold for {action} raised alone by the calibration to {pct(value)}: "
                                      f"a band of its confidence was judged wrong past its target, "
                                      f"{TARGETS[action]:.0%})")
    if source == LOWERED:
        return Threshold(value, etat, f" (threshold for {action} lowered to {value:.0%}, as a human accepted on the "
                                      "calibration's card)")
    if isinstance(gone := said.get("expired"), dict):
        return Threshold(value, etat, f" (the lowering to {pct(float(gone['to']))} accepted for {action} lapsed after "
                                      "90 days: the table's threshold applies, the lowering proposed again on a card "
                                      "while the table holds it)")
    return Threshold(value, etat)


# ── the state, for the console and the report ────────────────────────────────────────────────────

def state(cards=None, now: datetime | None = None) -> dict:
    """Each action's threshold as the gate applies it (a technique not grave, and a grave one), its target, its
    minimal count, its bands — read only. The table unreadable: the base for each, or its last raise kept (CAL1b),
    and why."""
    from glorfindel import escalations, threshold_hold as hold
    from glorfindel.config import confidence_threshold
    now = now or datetime.now(timezone.utc)
    base = confidence_threshold()
    out = {"base": base if math.isfinite(base) else None, "floor": FLOOR, "above_all": ABOVE_ALL, "actions": {},
           "error": ""}
    if not math.isfinite(base):
        out["error"] = "GLORFINDEL_CONFIDENCE_THRESHOLD invalid: every autonomous action is held"
        return out
    try:
        for a in ACTIONS if cards is None else ():           # CAL1b: an absent store, a raise kept: held
            hold.absent(a, base, now)
        cards = escalations.all_escalations() if cards is None else cards
        t, out["unread"] = table_read(cards)
        if out["unread"]:
            out["error"] = (f"{out['unread']} card(s) could not be read (a field of another type): skipped, the table "
                            "computed without them")
        for a in ACTIONS:
            value, source, said = applied(a, t[a], cards, base, grave=False, now=now)
            grave, _, _ = applied(a, t[a], cards, base, grave=True, now=now)
            out["actions"][a] = {"target": TARGETS[a], "min_count": min_count(a), "applied": value,
                                 "applied_grave": grave, "source": source, **said,
                                 "bands": [{k: r[k] for k in ("band", "weight", "human_weight", "errors", "cards",
                                                              "bench",
                                                              "filled", "error_rate", "holds", "fails")}
                                           for r in t[a]]}
    except Exception as exc:
        out["error"] = (f"the learned threshold's table is unreadable ({type(exc).__name__}): the base applies, or an "
                        "action's last raise where one is kept")
        out["actions"] = {a: {"target": TARGETS[a], "min_count": min_count(a), "applied": v, "applied_grave": v,
                              "source": src, "bands": [], **kept}
                          for a in ACTIONS for v, src, kept in [hold.held(a, base, now)]}
    return out


def lines(s: dict) -> list[str]:
    """What `glorfindel report` and the watch say of the state, one line per action (plain text)."""
    if not isinstance(s, dict):
        return []
    if s.get("base") is None:
        return [f"Learned threshold: {s.get('error') or 'base unreadable'}"]
    out = [f"Learned threshold (CAL1): base {s['base']:.0%}, floor {s['floor']:.0%} — raising applies alone, "
           "lowering waits for a human on a card; a grave detection and a release never read a lowered one"]
    if s.get("error"):
        out.append(s["error"])
    for a, x in (s.get("actions") or {}).items():
        filled = sum(1 for b in x.get("bands") or () if b.get("filled"))
        extra = (f" · lowering to {x['lowering']:.0%} on a card" if x.get("lowering") is not None
                 and x.get("source") != LOWERED else "")
        if isinstance(x.get("expired"), dict):              # CAL1b
            extra += f" · the lowering accepted to {pct(float(x['expired']['to']))} lapsed after 90 days"
        out.append(f"  {a}: {pct(x['applied'])} ({x['source']}; grave {pct(x['applied_grave'])}) · target "
                   f"{x['target']:.0%} · {filled} band(s) filled (each at {x['min_count']} weighted verdicts){extra}")
    return out


# ── the proposal's card, the watch's pass, the acceptance ────────────────────────────────────────

def key(action: str, base: float, to: float) -> str:
    return "threshold-" + hashlib.sha256(f"{action}\n{base:.4f}\n{to:.4f}".encode()).hexdigest()[:16]


def _field(c: dict) -> dict:
    t = c.get(FIELD) if isinstance(c, dict) else None
    return t if isinstance(t, dict) else {}


def _deja(cards, sid: str, now: datetime) -> bool:
    """A card of this lowering is pending, accepted less than 90 days ago (CAL1b), or left less than
    `REPROPOSE_AFTER` ago."""
    from glorfindel import threshold_hold
    for c in cards or ():
        if not isinstance(c, dict) or c.get("signal_id") != sid or c.get("escalation_type") != CARD_TYPE:
            continue
        if c.get("status") == "pending":
            return True
        if isinstance(_field(c).get("acceptee"), dict):
            if threshold_hold.lapsed(c, _field(c), now) is None:
                return True
            continue                           # lapsed after 90 days: proposed again while the table holds it
        left = threshold_hold._when(c.get("resolved_at"), now)
        if left is None or now - left < REPROPOSE_AFTER:
            return True
    return False


RETIREE = "lowering withdrawn: the calibration no longer holds it — nothing is lowered, the card can no longer be accepted"


def _proposal(action: str, base: float, to: float, rows: list[dict]) -> dict:
    return {"action": action, "base": base, "vers": to, "target": TARGETS[action], "min_count": min_count(action),
            "floor": FLOOR, "bands": [{k: r[k] for k in ("band", "weight", "errors", "cards", "bench")}
                                      for r in rows if to - _EPS <= r["bottom"] < base - _EPS]}


def passe(now: datetime | None = None) -> dict:
    """The watch's pass (its housekeeping, every minute), under the cards' lock: each lowering the table holds,
    proposed on a card once; each pending card the table no longer holds, closed and said; each raise in force.
    Local files only. Returns {"cartes": [ids written], "fermees": [ids closed], "remontes": {action: value}}."""
    from glorfindel import escalations
    return escalations._locked(_passe)(now or datetime.now(timezone.utc))


def _passe(now: datetime) -> dict:
    from glorfindel import escalations, threshold_hold
    from glorfindel.config import confidence_threshold
    base = confidence_threshold()
    done: dict = {"cartes": [], "fermees": [], "remontes": {}}
    if not math.isfinite(base):
        return done
    cards = escalations.all_escalations()
    t = table(cards)
    for action in ACTIONS:
        raised, lower = learned(t[action], base)
        if raised > base:
            done["remontes"][action] = raised
        if unwritten := threshold_hold.follow(action, raised, base, now):      # CAL1b: the last raise kept
            done.setdefault("unwritten", {})[action] = unwritten
        sid = key(action, base, lower) if lower is not None else ""
        for c in cards:
            if (c.get("escalation_type") == CARD_TYPE and c.get("status") == "pending"
                    and _field(c).get("action") == action and c.get("signal_id") != sid):
                escalations.resolve(str(c.get("id")), RETIREE)
                done["fermees"].append(str(c.get("id")))
        if lower is None or action in ALWAYS_GRAVE or _deja(cards, sid, now):
            continue
        p = _proposal(action, base, lower, t[action])
        reason = (f"The calibration holds a lower threshold for {action}: {lower:.0%} in place of {base:.0%}. Every "
                  f"band from {lower:.0%} up to {base:.0%} has at least {min_count(action)} weighted verdicts (the "
                  f"bench weighs 1, a human verdict 0.8) and an error under {TARGETS[action]:.0%}. Accepting it lets "
                  f"{action} go alone from {lower:.0%}, never under the floor ({FLOOR:.0%}); a grave detection "
                  "(a grave technique, a compromise) keeps the base; it lapses after 90 days, if the base changes or the table no longer holds it. It applies "
                  "nothing alone.")
        if gone := accepted(cards, action, base, now)[1]:                    # CAL1b: proposed again
            reason += threshold_hold.reproposed(p, gone)
        done["cartes"].append(escalations.record(
            signal_id=sid, resource_id=f"~/.glorfindel/threshold/{action}", action="", escalation_type=CARD_TYPE,
            reason=reason, threshold=p,
            suggested_steps=[f"Accept it if the verdicts behind it are yours to trust: {action} then acts alone "
                             f"from {lower:.0%}.", "Acknowledge the card to leave it: nothing is lowered, and it is "
                             "not proposed again for 30 days."]))
    return done


def accept(escalation_id: str, note: str = "", now: datetime | None = None) -> dict:
    """The lowering a card proposes, accepted, dated `now` — held again to the table, the base and the floor.
    ValueError: not such a card, accepted or left already, a base changed since, a lowering the table no longer
    holds. The card."""
    from glorfindel import escalations
    return escalations._locked(_accept)(escalation_id, note, now or datetime.now(timezone.utc))


def _accept(escalation_id: str, note: str, at: datetime) -> dict:
    import json
    from glorfindel import escalations
    lines_, i, e = escalations._one_card(escalation_id)
    t = e.get(FIELD)
    if e.get("escalation_type") != CARD_TYPE or not isinstance(t, dict) or t.get("action") not in TARGETS:
        raise ValueError("the card proposes no threshold")
    if t.get("acceptee") or e.get("status") != "pending":
        raise ValueError("the lowering was accepted or left already")
    # The base written on the card, the watch's: the console's own environment may not carry it. The watch applies the
    # acceptance only under that same base (`accepted`).
    base, to = t.get("base"), t.get("vers")
    if isinstance(base, bool) or not isinstance(base, (int, float)) or not math.isfinite(base) or not 0 <= base <= 1:
        raise ValueError("the card's base threshold cannot be read: nothing is lowered")
    if not isinstance(to, (int, float)) or isinstance(to, bool) or not FLOOR - _EPS <= to < base:
        raise ValueError(f"the lowering is out of its bounds (the floor {FLOOR:.0%}, under the base)")
    cards = [c for ln in lines_ if (c := escalations._card_of(ln)) is not None]
    _, lower = learned(table(cards)[t["action"]], base)
    if lower is None or lower > to + _EPS or e.get("signal_id") != key(t["action"], float(base), float(to)):
        raise ValueError("the calibration no longer holds this lowering: nothing is lowered")
    now = at.isoformat()
    t["acceptee"] = {"at": now, "note": str(note or "")[:NOTE_MAX]}
    e[FIELD], e["status"], e["resolved_at"] = t, "resolved", now
    lines_[i] = json.dumps(e, default=str)
    escalations._write_lines(lines_)
    return e
