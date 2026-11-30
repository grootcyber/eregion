"""CAL1b (#1382; the maintainer's decisions of 30/11): the two holes of the learned threshold (CAL1,
`glorfindel/learned_threshold.py`) closed — docs/raisonnement.md §2.7, `docs/design/enquete-raisonnee.md` §15.

**The last raise, kept.** Each computation that raises an action's threshold over its base writes it (`follow`):
its value, its action, its base and its hour, one file per action under `~/.glorfindel/threshold_raises/`, next
to the cards' store (`escalations._STORE`) — written whole through a temporary file, never half. A computation
on a readable store that no longer raises removes it — only a raise written under the same base: a process run
with another base never takes the watch's away. The table decides again, and the file follows it. **The store
unreadable, or absent** (an absent store is no table that stopped raising: never a raise removed, `absent`), the
threshold is `max(base, the last raise)` (the base 0.7 by default), said `HELD` (« unreadable · held at the last
raise »); the raise unreadable too, or malformed (a value that is not a number in (0, 1.01], another action, no
hour with its zone — its hour in the future still dates it: the side to err on), the base, said `unreadable` —
never lower, a malformed raise never read as 0. **A limit, said**: the lines of the store that cannot be read
are skipped (`escalations.all_escalations`), so a store whose every line is corrupt reads as empty — the table
decides on what is left. Only the defender's processes write it (the watch's pass, `decide`), never in
dry-run; the console and the report read it.

**A lowering accepted lapses after 90 days** (`KEEP`): dated by its acceptance (`acceptee.at`, which `accept`
has always written, CAL1 included), else — an acceptance written by hand, the only one without its date — by the
card's own earliest hour (the card is older than its acceptance, the safe side), else lapsed at once — never for
ever (`dated`). A date further than a day in the future dates nothing (`SKEW`). Lapsed, the lowering acts no more: the threshold is the table's, and the watch's pass proposes
the lowering again on a card while the table still holds it — never a second card next to one still open.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path

KEEP = timedelta(days=90)          # a lowering accepted acts this long, then is proposed again
SKEW = timedelta(days=1)           # a date further in the future than this dates nothing
DIR = "threshold_raises"
HELD = "unreadable · held at the last raise"
_EPS = 1e-9


def path(action: str) -> Path:
    from glorfindel import escalations
    return escalations._STORE.with_name(DIR) / f"{action}.json"


def _when(value, now: datetime | None = None) -> datetime | None:
    """An hour with its zone, or None; with `now` (a lowering's date), never further in the future than `SKEW`."""
    try:
        at = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    if at.tzinfo is None:
        return None
    return at if now is None or at <= now + SKEW else None


def _same_base(action: str, base: float) -> bool:
    try:
        written = json.loads(path(action).read_text(encoding="utf-8")).get("base")
    except Exception:                 # absent or unreadable: nothing of this base to remove
        return False
    return isinstance(written, (int, float)) and not isinstance(written, bool) and abs(written - base) < _EPS


def follow(action: str, raised: float | None, base: float, now: datetime) -> str:
    """The last raise of `action` kept (`raised` over `base`), or removed (none) — only one written under `base`,
    never while the card store is absent. Never raises: what failed, said."""
    from glorfindel import escalations
    from glorfindel.response.state_files import _atomic_write_text
    try:
        if raised is not None and raised > base + _EPS:
            _atomic_write_text(path(action), json.dumps(
                {"action": action, "value": float(raised), "base": float(base), "at": now.isoformat()}))
        elif escalations._STORE.exists() and _same_base(action, base):
            path(action).unlink(missing_ok=True)
    except Exception as exc:          # the decision never lost to its memory
        return f"the last raise could not be written ({type(exc).__name__}: {str(exc)[:120]})"
    return ""


def last_raise(action: str, now: datetime) -> tuple[dict | None, str]:
    """(the last raise kept for `action`, ""), (None, "") when none is kept, (None, why) when it cannot be read."""
    from glorfindel.learned_threshold import ABOVE_ALL
    p = path(action)
    try:
        if not p.exists():
            return None, ""
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"the last raise is unreadable ({type(exc).__name__})"
    value = raw.get("value") if isinstance(raw, dict) else None
    if (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)
            or not 0 < value <= ABOVE_ALL + _EPS
            or raw.get("action") != action
            or _when(raw.get("at")) is None):
        return None, "the last raise is malformed: never read as 0"
    return {"value": float(value), "at": str(raw["at"])}, ""


def held(action: str, base: float, now: datetime) -> tuple[float, str, dict]:
    """The store unreadable: (the threshold, its source, what is said) — `max(base, the last raise)`, `HELD`; the
    raise unreadable, malformed or none, the base, `unreadable`."""
    from glorfindel.learned_threshold import UNREADABLE
    kept, why = last_raise(action, now)
    if kept is not None and kept["value"] > base + _EPS:
        return kept["value"], HELD, {"held_at": kept["value"], "raised_at": kept["at"]}
    return base, UNREADABLE, ({"raise_unreadable": why} if why else {})


def absent(action: str, base: float, now: datetime) -> None:
    """FileNotFoundError when the card store is absent and a raise of `action` over `base` is kept: the caller reads
    it as an unreadable store, the raise held — never let go to an empty table."""
    from glorfindel import escalations
    if not escalations._STORE.exists() and held(action, base, now)[1] == HELD:
        raise FileNotFoundError("the card store is absent")


def reproposed(p: dict, gone: dict) -> str:
    """The card proposing again a lowering that lapsed: `p` marks it, the reason's sentence returned."""
    p["reproposed"] = gone
    return (f" The same lowering, accepted {str(gone['accepted_at'] or 'at an unknown date')[:10]}, lapsed after 90 "
            "days: this card proposes it again.")


def held_said(action: str, value: float, source: str, why: str, kept: dict) -> str:
    """What the gate's card says of a threshold `held` gave: the last raise held, or the base."""
    from glorfindel.learned_threshold import pct
    if source != HELD:
        return f" (the learned threshold's table is unreadable — {why}: the base {value:.0%} applies)"
    return (f" (the learned threshold's table is unreadable — {why}: {action} held at its last raise, "
            f"{pct(value)}, computed {str(kept.get('raised_at', ''))[:16]})")


def dated(card: dict, t: dict, now: datetime) -> tuple[datetime | None, str]:
    """When a lowering was accepted: (its acceptance's hour, "acceptance"), else (the card's earliest, "card"), else
    (None, "none": lapsed at once)."""
    acc = t.get("acceptee") if isinstance(t.get("acceptee"), dict) else {}
    at = _when(acc.get("at"), now)
    if at is not None:
        return at, "acceptance"
    dates = [d for d in (_when(card.get(k), now) for k in ("timestamp", "resolved_at")) if d is not None]
    return (min(dates), "card") if dates else (None, "none")


def lapsed(card: dict, t: dict, now: datetime) -> dict | None:
    """What says a lowering accepted and lapsed (its value, when, how it was dated), or None while it is in force."""
    at, how = dated(card, t, now)
    if at is not None and now - at < KEEP:
        return None
    return {"to": t.get("vers"), "accepted_at": at.isoformat() if at else None, "dated_by": how,
            "until": (at + KEEP).isoformat() if at else None}
