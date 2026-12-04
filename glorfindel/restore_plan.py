"""A restore asks for its moment (SEC4c, #275): the recovery point restored is the newest one
from before the attack began, and the operator says when that was.

`proposed_moment` fills the field the console, the bot and the TUI show: for an exercise card,
the moment the runs/ channel gives for this VM and this run (its attack_started,
`signal_origin.attack_moment`), never after the card's first detection; else — a real incident,
or no such line — the earliest of the moments the defender itself recorded: the card's first
detection, the start of the incident its isolation state records (ISO3: `incident_record`, never
moved forward by a re-isolation). The attack began before, the operator can go back. A line of
runs/ never gives the moment of a real incident (SEC8): whoever writes runs/ would otherwise
choose the point restored.
`points_before` lists, read only, the recovery points from before that moment. The command
then runs with `--before` (`restore_args`). Nothing here writes.
"""
from __future__ import annotations

from datetime import datetime, timezone


# A moment ahead of now is no attack's start: refused, beyond this margin (clocks drift).
FUTURE_MARGIN_S = 300


# RTZ1 (#923): a time written without its time zone is refused on the whole restore path, never
# taken for UTC (nor for the host's local time): the moment chooses the point restored, and a zone
# guessed wrong picks one after the attack began, or hours too early. What the refusal asks for.
NO_ZONE = ("time without a time zone. Provide an ISO 8601 timestamp with a time zone "
           "(e.g. 2026-11-19T14:05:00Z)")


class NoTimeZone(ValueError):
    """A moment written without its time zone (RTZ1): refused, never guessed."""


def zone_missing(text) -> bool:
    """Whether `text` reads as an ISO 8601 time, but carries no time zone (RTZ1)."""
    try:
        return datetime.fromisoformat(str(text).strip().replace("Z", "+00:00")).tzinfo is None
    except (TypeError, ValueError):
        return False


def parse_moment(text, now: float | None = None) -> str:
    """`text` as an ISO 8601 moment in UTC. Raises ValueError when it is not one — a year at the
    edge of the calendar too (`astimezone` overflows) — or when it is ahead of now by more than
    FUTURE_MARGIN_S: a restore « before » the future is a restore of the newest point, which the
    moment is there to avoid. A time without its zone raises NoTimeZone (RTZ1): never taken for
    UTC; with one (`Z`, `+00:00`, `+01:00`), it is converted to UTC."""
    import time
    if not isinstance(text, str) or not text.strip():
        raise ValueError("no timestamp provided")
    try:
        dt = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise NoTimeZone(f"{text[:60]!r}: {NO_ZONE}")
        dt = dt.astimezone(timezone.utc)
        epoch = dt.timestamp()
    except NoTimeZone:
        raise
    except (ValueError, OverflowError, OSError):
        raise ValueError(f"{text[:60]!r}: not an ISO 8601 timestamp "
                         "(e.g. 2026-05-24T13:44:00+00:00)") from None
    now = time.time() if now is None else now
    if epoch > now + FUTURE_MARGIN_S:
        raise ValueError(f"{dt.isoformat()} is in the future. Provide a past time before the attack began.")
    return dt.isoformat()


def _unzoned_card_why(esc: dict | None, text: str) -> str:
    """What a card whose time carries no zone is said to carry (RTZ1): by its short id, its text."""
    short = str((esc or {}).get("id") or "")[:8]
    return f"card {short + ' ' if short else ''}has {text[:60]!r}: {NO_ZONE}"


def card_moment(esc: dict | None) -> tuple[str, str]:
    """(the card's first detection as an ISO 8601 moment in UTC, "") — the moment a restore's
    --before starts from, the attack began before it (SEC4c) — or ("", why not). A card whose
    time carries no zone says what it carries (RTZ1): no moment, never one guessed."""
    text = str((esc or {}).get("first_seen") or (esc or {}).get("timestamp") or "")
    try:
        return parse_moment(text), ""
    except NoTimeZone:
        return "", _unzoned_card_why(esc, text)
    except ValueError as exc:
        return "", f"cannot read the card's timestamp ({exc})"


def moment_warning(resource_id: str, before: str) -> str:
    """What to say of a moment after the start of the incident on the VM (not refused: said), or ""."""
    loose = unzoned_isolation(resource_id)
    if loose:         # RTZ1: neither after nor before, its zone unknown — said, never guessed
        return (f"The VM's isolation state has {loose[:60]!r}, a time without a time zone. "
                "Cannot tell whether the proposed time precedes isolation.")
    started, why = incident_record(resource_id)
    try:
        after = started is not None and datetime.fromisoformat(before).timestamp() > started
    except (ValueError, OverflowError, OSError):
        return ""
    if not after:
        return ""
    head = (f"This time is after the incident began: {why}" if _recorded_start(resource_id)
            else f"This time is after the VM was isolated ({isolation_time(resource_id)[1]})")
    return head + ". The attack began earlier, and any recovery point between them may already contain the attack."


def _isolation_state(resource_id: str) -> dict:
    try:
        from glorfindel.actions import _load_isolation_state
        return _load_isolation_state(resource_id) or {}
    except Exception:
        return {}


def _isolated_text(resource_id: str) -> str:
    """The VM's isolation time as its state writes it, or ""."""
    return str(_isolation_state(resource_id).get("isolated_at") or "")


def _recorded_start(resource_id: str) -> str:
    """The incident's start as the VM's state records it (ISO3, `response/incident.py`), or ""."""
    from glorfindel.response import incident
    return str(_isolation_state(resource_id).get(incident.KEY) or "")


def unzoned_isolation(resource_id: str) -> str:
    """The VM's isolation time, or the incident's start its state records, when written without a
    time zone (RTZ1), or ""."""
    for text in (_recorded_start(resource_id), _isolated_text(resource_id)):
        if zone_missing(text):
            return text
    return ""


def incident_record(resource_id: str) -> tuple[float | None, str]:
    """(epoch, why) of the start of the incident as the VM's isolation state records it (ISO3,
    R-E02): written at its first isolation — the earliest of that isolation and the first detection
    of its card —, kept at each re-isolation, partial included. A state written before ISO3 records
    none: its isolation, and the why says so — a re-isolation moved it forward. (None, why) when
    the recorded start can't be read; (None, "") with no state."""
    from glorfindel.response import incident
    text = _recorded_start(resource_id)
    if text:
        at = incident.epoch(text)
        if at is None:
            return None, (f"the VM's isolation state has {text[:60]!r} for the start of the incident: "
                          + (NO_ZONE if zone_missing(text) else "not an ISO 8601 timestamp"))
        src = str(_isolation_state(resource_id).get(incident.FROM) or "")
        if src.startswith("card"):
            return at, f"first detection of {src}, recorded at the first isolation ({text})"
        return at, f"first isolation of the incident ({text})"
    isolated_at, isolated = isolation_time(resource_id)
    if isolated_at is None:
        return None, ""
    return isolated_at, (f"VM isolation ({isolated}); its state was written before ISO3 and does not "
                         "record when the incident began: a re-isolation may have moved this time forward")


def isolation_time(resource_id: str) -> tuple[float | None, str]:
    """(epoch, ISO text) of the VM's isolation in the state, or (None, ""). A time without its
    zone is none (RTZ1): never read as UTC, nor as the host's local time (`unzoned_isolation`)."""
    text = _isolated_text(resource_id)
    if zone_missing(text):
        return None, ""
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp(), text
    except (TypeError, ValueError, OverflowError):
        return None, ""


def exercise_moment(resource_id: str, runs_dir=None, run_id: str = "",
                    not_after: float | None = None) -> tuple[str, str]:
    """(ISO moment, why) from the attack_started of this VM and of run `run_id` the runs/
    channel admits — bounded by the VM's isolation when it is isolated, and by `not_after` (the
    card's first detection) — or ("", ""). No run: ("", "") — the channel is read for an
    exercise card only (SEC8)."""
    from glorfindel.signal_origin import SIGNALS_DIR, attack_moment
    if not run_id:
        return "", ""
    runs_dir = SIGNALS_DIR if runs_dir is None else runs_dir   # SEC18: Annatar's own directory
    isolated_at, _ = isolation_time(resource_id)
    found = attack_moment(resource_id, runs_dir=runs_dir, isolated_at=isolated_at,
                          run_id=run_id, not_after=not_after)
    if not found:
        return "", ""
    at, source = found
    return (datetime.fromtimestamp(at, tz=timezone.utc).isoformat(),
            f"start of the exercise on this VM: attack_started from runs/annatar/{source}, "
            "before the card's first detection")


def card_run(esc: dict | None) -> str:
    """The exercise run a card is tied to (B2: a window of that run covered its VM) — "" for a
    real card, or one that says nothing."""
    esc = esc or {}
    return str(esc.get("exercise_run") or "") if esc.get("source") == "exercise" else ""


def _first_seen(esc: dict) -> float:
    """A card's first detection, as an epoch — +inf when it says none (sorted last); -inf when its
    time carries no zone (RTZ1): sorted first, it may be the earliest — the restore answers it, and
    asks for the moment rather than guess it, or take a later card's."""
    try:
        return datetime.fromisoformat(parse_moment(str(esc.get("first_seen") or esc.get("timestamp") or ""))).timestamp()
    except NoTimeZone:
        return float("-inf")
    except ValueError:
        return float("inf")


def card_of(resource_id: str) -> dict | None:
    """The card a restore of this VM answers, among its pending ones: the one first detected,
    whatever it holds — its first detection is the earliest moment the defender recorded for
    the VM, safer than the restore card's own (written later) — or None. For `glorfindel
    restore` without --before. Never the card of an action taken alone (JUG1 review): it is
    written after the action, and says nothing of when the attack began — a VM isolated alone,
    without another card, still has no moment (SEC4c: no card, no moment)."""
    from glorfindel import escalations
    want = str(resource_id or "").rstrip("/").lower()
    try:
        cards = [e for e in escalations.pending()
                 if str(e.get("resource_id") or "").rstrip("/").lower() == want]
        cards = [e for e in cards if e.get("escalation_type") != escalations.EXECUTED_TYPE]
    except Exception:            # an unreadable store: no card, the operator gives the moment
        return None
    return min(cards, key=_first_seen) if cards else None


def incident_start(resource_id: str) -> tuple[float | None, str]:
    """When the incident on this VM began, as the defender itself recorded it (REC1, #668) — the
    rule of `--before` without runs/: the earlier of the start its isolation state records (ISO3,
    `incident_record`: never moved forward by a re-isolation; a state before ISO3, its isolation)
    and the first detection of its first-detected pending card. (epoch, why), or (None, why) when
    neither says. An older card still pending moves it back: stricter, never past the incident."""
    loose = unzoned_isolation(resource_id)
    if loose:
        return None, f"the VM's isolation state has {loose[:60]!r}: {NO_ZONE}"
    started, recorded = incident_record(resource_id)
    if started is None and recorded:      # a recorded start that can't be read: never guessed
        return None, recorded
    esc = card_of(resource_id)
    first = _first_seen(esc) if esc else float("inf")
    if first == float("-inf"):
        return None, card_moment(esc)[1]
    if first != float("inf") and (started is None or first < started):
        return first, (f"first detection of the pending card "
                       f"({datetime.fromtimestamp(first, tz=timezone.utc).isoformat()})")
    if started is not None:
        return started, recorded
    return None, "no isolation or pending card to date the incident"


def proposed_moment(resource_id: str, esc: dict | None = None, runs_dir=None,
                    read_runs: bool = True) -> dict:
    """What the restore field is filled with: {"before", "source", "why"}.

    source "exercise": an exercise card, and the runs/ channel says when its run's attack on
    this VM began — never after the card's first detection; "card": the earliest of what the
    defender recorded — the card's first detection, or the VM's isolation when it came first
    (the card is written after the isolation and the autonomous snapshot) —, the attack began
    before, go back if needed; "": nothing says when — the operator gives it. A real card never
    reads runs/ (SEC8), and the why says so. `read_runs=False`: runs/ is not read (the bot,
    short of time) — and the why says « non lu », never « no line »."""
    loose = unzoned_isolation(resource_id)
    if loose:            # RTZ1: the earliest safe moment can't be told — asked, never guessed
        return {"before": "", "source": "", "no_zone": loose[:60],
                "why": f"the VM's isolation state has {loose[:60]!r}: {NO_ZONE}"}
    # RTZ1, review: a pending card of this VM whose time carries no zone — the card clicked, or an
    # earlier one beside it (`card_of` sorts it first) — may date the attack before all the others:
    # no moment is proposed from a later card, nor from the isolation, on any face.
    earliest = card_of(resource_id)
    if earliest is not None and _first_seen(earliest) == float("-inf"):
        text = str(earliest.get("first_seen") or earliest.get("timestamp") or "")
        return {"before": "", "source": "", "no_zone": text[:60], "why": _unzoned_card_why(earliest, text)}
    first = str((esc or {}).get("first_seen") or (esc or {}).get("timestamp") or "")
    try:
        before = parse_moment(first)
    except NoTimeZone:   # RTZ1: what the card carries, said; no moment proposed
        return {"before": "", "source": "", "no_zone": first[:60],
                "why": _unzoned_card_why(esc, first)}
    except ValueError:
        before = ""
    run = card_run(esc)
    if read_runs and run and before:
        found, why = exercise_moment(resource_id, runs_dir=runs_dir, run_id=run,
                                     not_after=datetime.fromisoformat(before).timestamp())
        if found:
            return {"before": found, "source": "exercise", "why": why}
    note = ((f"; no attack_started entry from run {run} admitted before the first detection" if read_runs else
             f"; runs/ not read for run {run} (ran out of time)") if run else
            "; real incident: no entry in runs/ dates it") if esc else ""
    started, recorded = incident_record(resource_id)
    if started is None and recorded:     # a recorded start that can't be read: asked, never guessed
        return {"before": "", "source": "", "why": recorded}
    if before and started is not None and started < datetime.fromisoformat(before).timestamp():
        return {"before": datetime.fromtimestamp(started, tz=timezone.utc).isoformat(), "source": "card",
                "why": (f"earliest recorded time: {recorded}, before the card's first detection. "
                        "The attack began earlier. Choose an earlier time if needed" + note)}
    if before:
        return {"before": before, "source": "card",
                "why": ("earliest recorded time: the card's first detection. "
                        "The attack began earlier. Choose an earlier time if needed" + note)}
    isolated = isolation_time(resource_id)[1]
    return {"before": "", "source": "",
            "why": "unknown attack time: provide one"
                   + (f" (VM isolated since {isolated}, the attack began earlier)" if isolated else "")}


def points_before(resource_id: str, before: str, connector=None) -> list[dict]:
    """The VM's recovery points from before `before`, newest first, read only:
    [{"name", "time", "vault_tier"}] — the first one is what the restore takes (the vault
    tier preferred, as the connector does). Raises when the vault can't be read."""
    from glorfindel.config import NO_VAULT_MSG, resolve_backup_vault
    vault, vault_rg, _ = resolve_backup_vault(None)
    if not vault:
        raise RuntimeError(NO_VAULT_MSG)
    if connector is None:
        from glorfindel.actions import AzureConnector
        connector = AzureConnector(dry_run=False)
    limit = datetime.fromisoformat(parse_moment(before))
    points = [p for p in connector.list_recovery_points(resource_id, vault=vault, vault_rg=vault_rg)
              if datetime.fromisoformat(p["time"]) < limit]
    points.sort(key=lambda p: p["time"], reverse=True)
    # A point taken after the start of the incident (ISO3: as recorded, or the first detection of a
    # card still pending when earlier) was taken during it: said beside it. A card whose time has no
    # zone dates nothing (RTZ1): the recorded start still marks what follows it.
    started = incident_start(resource_id)[0]
    started = incident_record(resource_id)[0] if started is None else started
    for p in points:
        p["during_incident"] = (started is not None
                                and datetime.fromisoformat(p["time"]).timestamp() > started)
    vaulted = [p for p in points if p.get("vault_tier")]
    if vaulted:          # the one the restore takes, first
        points.remove(vaulted[0])
        points.insert(0, vaulted[0])
    return points


def restore_args(resource_id: str, before: str) -> list[str]:
    """The `glorfindel` arguments of a restore before that moment."""
    return ["restore", resource_id, "--yes", "--before", parse_moment(before)]


def failure_text(returncode: int, output: str) -> str:
    """What a refused or failed restore said, for a card: its last lines."""
    lines = [ln for ln in str(output or "").splitlines() if ln.strip()]
    tail = " ".join(ln.strip() for ln in lines[-4:]) or f"code {returncode}"
    return tail[-600:]
