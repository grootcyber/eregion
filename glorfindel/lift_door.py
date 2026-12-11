"""The lift's door as a human is shown it, and the confirmation it asks (LEV5, #1655; docs/design/levee-probation.md
§4.4, §4.6, Codex 9 of LEV3's first review).

The door (§4) is read by the rule of the lift (glorfindel/lift_facts.py, ``judge``): the watch at each pass of
the recoveries, a human's lift at its gesture (glorfindel/human_lift.py). The watch notes its last reading beside
the job it judged (``recoveries.json``, ``door_read``: its verdict, its first reasons, when) — what the console and
the bot say of the door, and what they confirm a lift with:

- **open** (a third party keeps its rights) or **unreadable**: a lift is never one click. The human sees the
  state the server read, and the lift carries it back (``door``); a state not said, or no longer the one read,
  refuses — nothing lifted, the reason said. ``glorfindel release --yes`` does the same on its own reading of the
  door, at the gesture (``--door``);
- **closed**, or **not read** (no restore judged): the lift as before, into probation when the rule says so.

« Verify » on a card ``lift_door_open`` asks the watch to read the door now (§4.6: it reads at each pass; Verify
only reads earlier): a request on the card (glorfindel/escalations.py, ``request_door_check``), the watch's pass
of the recoveries run at once, its reading noted on the VM's cards. Nothing here lifts, holds or writes the cloud.
"""
from __future__ import annotations

from datetime import datetime, timezone

OPEN, CLOSED, UNREADABLE, NOT_READ = "open", "closed", "unreadable", "not_read"
STATES = (OPEN, CLOSED, UNREADABLE, NOT_READ)
NOT_ONE_CLICK = (OPEN, UNREADABLE)                  # Codex 9: never a lift in one click then
CARD_TYPE = "lift_door_open"
# The words of Verify (§4.4, the plan of IR1a): the third party's rights held, not held, or unreadable.
WORDS = {OPEN: "held", CLOSED: "not held", UNREADABLE: "unreadable", NOT_READ: "not read"}
# LEV5b: what « not read » means, true in each of its cases — no restore, one running or unreadable, a restore the
# watch does not judge (not in place, a point not before the incident, a VM stopped), the log's margin not past
# (lift.log_settle_s, r1), the lift's configuration unread. LEV5c (Q5 of 07/12): a hold (cases 1 to 3) no longer
# keeps the door unread — the watch and a lift read it past the hold.
NOT_READ_SAID = ("the door is not read: the watch reads it when it judges a restore of the VM that has ended, its "
                 "log's margin past and the lift's configuration read; until then a lift reads it only after a "
                 "restore read and ended")


def _parse(text) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def reading(door: dict | None, now: float) -> dict:
    """The door as noted for a human: its verdict (anything else read as unreadable), its first reasons, when."""
    door = door if isinstance(door, dict) else {}
    verdict = str(door.get("verdict") or UNREADABLE)
    if verdict not in (OPEN, CLOSED, UNREADABLE):
        verdict = UNREADABLE
    return {"verdict": verdict, "why": [str(w)[:300] for w in door.get("why") or []][:4],
            "read_at": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(timespec="seconds")}


def read_once() -> dict:
    """LEV5 r1: the recoveries and the pending cards read once — a poll of the console's state reads every
    isolated VM's door from them (``state(rid, read)``), never the two files again per VM. Raises when unread:
    the caller then reads per VM (each door unreadable on its own error)."""
    from glorfindel import escalations, recovery_watch
    return {"recoveries": recovery_watch._load(), "pending": escalations.pending(strict=True)}   # SEC-M r2


def last(resource_id: str, isolated_at: str = "", recoveries: dict | None = None) -> dict | None:
    """The watch's last reading of this VM's door — for its isolation now (a reading older than ``isolated_at``
    is another quarantine's); None when there is none. ``recoveries``: as ``read_once`` read them."""
    from glorfindel import recovery_watch
    key = str(resource_id or "").rstrip("/").lower() + "|"
    since = _parse(isolated_at)
    found = []
    for k, rec in (recovery_watch._load() if recoveries is None else recoveries).items():
        read = rec.get("door_read") if isinstance(rec, dict) and str(k).startswith(key) else None
        at = _parse((read or {}).get("read_at"))
        if isinstance(read, dict) and at is not None and (since is None or at >= since):
            found.append((at, read))
    return max(found, key=lambda x: x[0])[1] if found else None


def _same_vm(card: dict, resource_id: str) -> bool:
    return str(card.get("resource_id") or "").rstrip("/").lower() == str(resource_id or "").rstrip("/").lower()


def state(resource_id: str, once: dict | None = None) -> dict:
    """The door as the server confirms a lift with it: {"door": open | closed | unreadable | not_read, "why",
    "read_at", "card" (the id of a pending card ``lift_door_open``, or "")}. A pending card ``lift_door_open``
    with no reading noted since its isolation: unreadable (never « closed »); anything unread: unreadable.
    ``once``: the files as ``read_once`` read them for every VM of a poll."""
    try:
        from glorfindel import escalations
        from glorfindel.response.state import _load_isolation_state
        iso = _load_isolation_state(resource_id) or {}
        read = last(resource_id, str(iso.get("isolated_at") or ""), (once or {}).get("recoveries"))
        # SEC-M r2: a store refused raises (strict) — never read « no card », which would lift in one click.
        cards = [e for e in (escalations.pending(strict=True) if once is None else once["pending"])
                 if e.get("escalation_type") == CARD_TYPE and _same_vm(e, resource_id)]
    except Exception as exc:                                 # noqa: BLE001 — unread: never one click
        return {"door": UNREADABLE, "why": [f"the door's state can't be read ({str(exc)[:160]})"], "read_at": "",
                "card": ""}
    card = str(cards[0].get("id") or "") if cards else ""
    if read:
        return {"door": read["verdict"], "why": list(read.get("why") or []), "read_at": str(read.get("read_at") or ""),
                "card": card}
    if card:
        return {"door": UNREADABLE, "why": ["a card says the door is not proven closed, and no reading of it is "
                                            "noted since"], "read_at": "", "card": card}
    return {"door": NOT_READ, "why": [], "read_at": "", "card": ""}


def unconfirmed(door: str, confirmed: str | None) -> bool:
    """A lift whose door reads open or unreadable, the human not having said that very state (Codex 9)."""
    return door in NOT_ONE_CLICK and confirmed != door


def said(s: dict) -> str:
    """The door's state in a line, as the confirmation says it."""
    door = str(s.get("door") or UNREADABLE)
    why = "; ".join(str(w) for w in s.get("why") or [])[:300]
    when = f", read {s['read_at']}" if s.get("read_at") else ""
    if door == NOT_READ:
        return NOT_READ_SAID
    return f"the door reads {door} — rights {WORDS.get(door, door)}{when}" + (f": {why}" if why else "")


def refusal(resource_id: str, confirmed: str | None) -> str:
    """Why a lift of this VM is refused before anything is done, or "" (Codex 9): its door reads open or
    unreadable, and the lift does not carry that state."""
    s = state(resource_id)
    if not unconfirmed(s["door"], confirmed):
        return ""
    return (f"Nothing lifted: {said(s)}. A lift is never one click then — read the door's state, then confirm "
            "the lift with it ('Lift into probation').")


def command(resource_id: str, verb: str, target: str, lifts: bool = True) -> str:
    """LEV5 r1: the command ``glorfindel list`` offers for a lift — ``<verb> <target> --yes`` while the server's
    door lets a lift through in one click (or nothing is lifted); a door that reads open or unreadable: said,
    and the command without --yes (it asks, the door said), after ``glorfindel door``."""
    s = state(resource_id) if lifts else {"door": NOT_READ}
    if s["door"] not in NOT_ONE_CLICK:
        return f"glorfindel {verb} {target} --yes"
    return (f"the door reads {s['door']} (never one click): glorfindel door {target}, then glorfindel {verb} "
            f"{target} without --yes")
