"""TOT1d (#1819): the moment of a restore asked from a button, bounded by the restore executor itself —
decision « B, bounded » of 07/12. The console's window lets the operator change the moment, and the one-time
code (TOT1) does not cover it: the executor never takes it as the request carries it.

**The newest it accepts**: the proposal — the moment `restore_plan.proposed_moment` fills the field with,
computed here from the card the executor reads itself and the VM's own state (the start of the incident,
ISO3; the earliest of its pending cards), never from the request. runs/ is not read (``read_runs=False``):
the bound is the defender's own records (SEC8), which an exercise's moment (the console's proposal, when
runs/ dates the attack) only precedes — whatever the console or the bot proposes is at or before it.

**The oldest it accepts**: that proposal, less a window fixed in the executor's own configuration —
``EREGION_RESTORE_WINDOW_DAYS`` (whole days, 1 to WINDOW_MAX_DAYS), WINDOW_DEFAULT_DAYS when empty. The
default is the bench's daily retention of recovery points (``backup_retention_days: 7``,
infra/terraform/config.yaml): a point older than that does not exist when the incident is fresh, and an
intrusion that began before its detection keeps its week. A fleet whose vault keeps longer raises it.
Relative to the proposal, never to now: the proposal itself is always inside the bounds, however long
the card waited. A value that is not one is refused when the executor starts (``startup_refusal``).

Between the two, any moment is accepted. Outside them, or when the proposal can't be told (no card time,
a time without its zone, a start unknown): refused, the reason said in the receipt and on the card —
never the request's moment taken instead. Nothing here calls the cloud nor writes.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

WINDOW_ENV = "EREGION_RESTORE_WINDOW_DAYS"
WINDOW_DEFAULT_DAYS = 7          # the bench's daily retention (infra/terraform/config.yaml)
WINDOW_MAX_DAYS = 3650


def window_days(environ=None) -> int:
    """The window of the executor's configuration, in days. Raises ValueError when it is not a whole
    number of days from 1 to WINDOW_MAX_DAYS — said, never its value guessed."""
    environ = os.environ if environ is None else environ
    raw = str(environ.get(WINDOW_ENV) or "").strip()
    if not raw:
        return WINDOW_DEFAULT_DAYS
    if not (raw.isascii() and raw.isdigit()) or not 1 <= int(raw) <= WINDOW_MAX_DAYS:
        raise ValueError(f"{WINDOW_ENV}={raw[:20]!r} is not a whole number of days from 1 to {WINDOW_MAX_DAYS} "
                         f"(empty: {WINDOW_DEFAULT_DAYS})")
    return int(raw)


def window_refusal(environ=None) -> str:
    """Why the window of the configuration is not one — "" when it is (the executor's start)."""
    try:
        window_days(environ)
    except ValueError as exc:
        return f"the moment's window: {exc}"
    return ""


def bounds(card: dict, days: int) -> tuple[datetime | None, datetime | None, str]:
    """(oldest, newest, "") the executor accepts for a restore answering `card` — or (None, None, why)
    when the proposal can't be told. The proposal is computed from the card and the VM's own state."""
    from glorfindel import restore_plan
    resource_id = str((card or {}).get("resource_id") or "")
    if not resource_id:
        return None, None, "the card names no VM: the newest moment allowed can't be told"
    try:
        plan = restore_plan.proposed_moment(resource_id, card, read_runs=False)
    except Exception as exc:                  # noqa: BLE001 — unreadable: refused, never the request's moment
        return None, None, f"the newest moment allowed can't be told ({type(exc).__name__})"
    if not plan.get("before"):
        return None, None, f"the newest moment allowed can't be told ({str(plan.get('why') or '')[:300]})"
    newest = datetime.fromisoformat(plan["before"]).astimezone(timezone.utc)
    return newest - timedelta(days=days), newest, ""


def refusal(before: str, card: dict, environ=None) -> str:
    """Why the executor refuses this moment for this card — "" when it is within its bounds. `before` is
    the request's moment, already read (``restore_plan.parse_moment``)."""
    try:
        days = window_days(environ)
    except ValueError as exc:
        return f"the moment's window: {exc}"
    oldest, newest, why = bounds(card, days)
    if why:
        return f"the moment to restore before: {why}. Nothing is restored"
    at = datetime.fromisoformat(before).astimezone(timezone.utc)
    if at > newest:
        return (f"the moment to restore before, {at.isoformat()}, is after {newest.isoformat()}, the start of the "
                "incident the executor reads on the card and the VM's state: a point taken during the attack. "
                "Nothing is restored")
    if at < oldest:
        return (f"the moment to restore before, {at.isoformat()}, is more than {days} days before "
                f"{newest.isoformat()}, the start of the incident ({WINDOW_ENV}, the executor's window): the "
                f"oldest allowed is {oldest.isoformat()}. Nothing is restored")
    return ""


def said(card: dict, environ=None) -> str:
    """What the console says of the bounds, beside the field it leaves editable — never a guard: the
    executor judges, with its own configuration."""
    try:
        days = window_days(environ)
    except ValueError as exc:
        return f"The restore executor's window can't be read here ({exc})."
    oldest, newest, why = bounds(card, days)
    if why:
        return f"The restore executor will refuse any moment: {why}."
    return (f"The restore executor accepts a moment from {oldest.isoformat()} to {newest.isoformat()}: never "
            f"after the start of the incident, never more than {days} days before it ({WINDOW_ENV}). "
            "It judges, not this page.")
