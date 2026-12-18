"""WSUB1 (#2052): the Stratus engine's exercise window, read by the watch — a row of the control plane in the
dedicated subscription, made by the engine while its window is open, is an exercise; anything else is real.

The engine (STS1, docs/design/stratus-cible.md § 2) acts in a subscription of its own, never on a VM of the
bench: its window names no VM but `/subscriptions/<id>` (`confinement: stratus-subscription`). A VM window
(Orodruin's) is read by `eregion_core.exercise.source_of`, unchanged; this module reads only the rows the
RulePoller files on no VM it knows (`attribution: unattributed`, AL3) — the only ones of that subscription.

What the watch holds from its own configuration, never from the window:

    EREGION_STRATUS_SUBSCRIPTION      the dedicated subscription (its id, a GUID) — the name orodruin.env
                                      gives it (eregion_core/orodruin.py STRATUS_SUB_ENV)
    AZURE_SUBSCRIPTION_ID             the watch's own subscription, the bench's: never the dedicated one
    EREGION_PROTECTED_SUBSCRIPTIONS   the others never the dedicated one (Imladris's, Orodruin's VM's, any the
                                      watch defends), commas or spaces — the name orodruin.env gives it

Read strictly (`config`): the dedicated subscription unset — nothing is marked (STRATUS_UNSET); not a GUID,
or a forbidden list that holds what is no subscription id (AZURE_SUBSCRIPTION_ID unset or malformed among
them) — nothing is marked (STRATUS_UNREADABLE, PROTECTED_UNREADABLE); one of the forbidden — nothing is marked
and the watch says it in its log, once (STRATUS_FORBIDDEN, N8). The unknown is real (A0). WSUB1b (#2056): the
watch reads it once at its start too (`say_at_start`), so that a refused configuration is in its log from
the start, not at the first signal; each signal still reads it (`source`), never frozen.

A row is an exercise (`source`) only if every one of these holds:
  1. the row's subscription — read from its `_ResourceId` (or `ResourceId`) and its `SubscriptionId` when a
     rule projects it, each in lower case, all agreeing; a summary card's, every operation's — is the
     configured dedicated subscription;
  2. a window believed (`window_refusal`, the reader's `refusal`) is open at the row's time (`live`, its
     `TimeGenerated`, else the signal's), its confinement `stratus-subscription` (`confinement_of`), its one
     target exactly `/subscriptions/<that id>`, its kind a technique;
  3. N4: the subscription enrolled and its zone allowed by the reader's own code (`covering_runs`:
     `zone_allows`, the chain) — through `Enrollment`, which enrolls the configured subscription alone, zone
     `bench`, never `production` (H-1);
  4. the engine made the operation (the caller, glorfindel/caller_who.py `refusal` with ENGINE): the
     `Source` this module returns says which injector its window is (`Source.injector`).
Else real, and when a window of the engine was there, why (`Source.why`, a key of caller_who.WINDOW_WHY):
the card says it (`caller_who.with_window`, the mark NOT_STRATUS).
"""
from __future__ import annotations

import contextlib
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from eregion_core import exercise
from eregion_core.never_target import guid, ids
from eregion_core.orodruin import PROTECTED_SUBS_ENV, STRATUS_SUB_ENV
# The injector the window is: a VM window is Orodruin's (B2), the subscription's the engine's.
from glorfindel.injector_identity import ENGINE, ORODRUIN

logger = logging.getLogger(__name__)

BENCH_SUB_ENV = "AZURE_SUBSCRIPTION_ID"

# Why the configuration marks nothing (the card's `who.window.why`, caller_who.WINDOW_WHY).
STRATUS_UNSET = "stratus_subscription_unset"
STRATUS_UNREADABLE = "stratus_subscription_unreadable"
PROTECTED_UNREADABLE = "protected_subscriptions_unreadable"
STRATUS_FORBIDDEN = "stratus_subscription_forbidden"
UNREAD_AT_START = "configuration_unread"     # the start's read failed (`say_at_start`); a signal's: `unknown`
# Why a window covering the row's subscription marks it no exercise.
NOT_DEDICATED = "not_the_dedicated_subscription"
NOT_CONFINED = "window_not_stratus"
WINDOW_REFUSED = "window_refused_by_reader"

_SUB_IN_ID = re.compile(r"^/subscriptions/([^/]+)(?:/|$)", re.IGNORECASE)


class Source(tuple):
    """The source of a cycle, as `agent._window_source` gives it — (`source`, run_id), equal to the plain tuple,
    (`real`, "") when real — and what the caller check must read: `injector`, whose operation makes it an
    exercise (ORODRUIN, ENGINE); `why`, when it is real though a window of the engine was there (a key of
    caller_who.WINDOW_WHY), and `run`, that window's run_id (the card's `who.window.run`)."""

    injector: str
    why: str
    run: str

    def __new__(cls, source: str, run: str = "", *, injector: str = ORODRUIN, why: str = ""):
        made = super().__new__(cls, (source, run if source == exercise.EXERCISE else ""))
        made.injector, made.why, made.run = injector, why, run
        return made


@dataclass(frozen=True)
class Config:
    """The dedicated subscription (lower case) and `refusal`: "" when it may mark, else why not."""
    subscription: str = ""
    refusal: str = STRATUS_UNSET


_said: set = set()


def _say(refusal: str, value: str) -> None:
    """The watch says a refused configuration once (N8: never silent)."""
    if (refusal, value) in _said:
        return
    _said.add((refusal, value))
    from eregion_core.terminal import literal
    logger.warning("[exercise] the Stratus engine's window marks nothing: %s (%s)", refusal, literal(value))


def config(env=None) -> Config:
    """The dedicated subscription from the watch's configuration, read strictly (the module's docstring)."""
    env = os.environ if env is None else env
    raw = str(env.get(STRATUS_SUB_ENV) or "").strip()
    if not raw:
        return Config(refusal=STRATUS_UNSET)
    sub = guid(raw)
    if not sub:
        _say(STRATUS_UNREADABLE, STRATUS_SUB_ENV)
        return Config(refusal=STRATUS_UNREADABLE)
    bench = guid(env.get(BENCH_SUB_ENV))
    others, bad = ids(env.get(PROTECTED_SUBS_ENV) or "")
    if not bench or bad:
        _say(PROTECTED_UNREADABLE, f"{BENCH_SUB_ENV}, {PROTECTED_SUBS_ENV}")
        return Config(subscription=sub, refusal=PROTECTED_UNREADABLE)
    if sub in others | {bench}:
        _say(STRATUS_FORBIDDEN, f"{STRATUS_SUB_ENV} is the bench's or a protected subscription")
        return Config(subscription=sub, refusal=STRATUS_FORBIDDEN)
    return Config(subscription=sub, refusal="")


def say_at_start() -> None:
    """WSUB1b (#2056): the configuration read once at the watch's start (glorfindel/watch/loop.py `start`, right
    after its logs are set up): a refused one is said then — the same line, through `_say`, once, never the
    value; unset, nothing. Each signal still reads it (`source`): what the process's environment holds, changed
    only by a restart. Never raises: an error is said by its kind, never its text, and the watch starts —
    nothing marked (a signal's read that fails is `unknown`, read real). WSUB1c (#2061): saying it cannot stop
    the start either — `_say` that fails, the same line said plain (its kind still, never a value), and if the
    log itself fails, the watch starts all the same; a Ctrl+C (no `Exception`) is never caught."""
    try:
        config()
    except Exception as exc:
        try:
            _say(UNREAD_AT_START, type(exc).__name__)
        except Exception:                          # WSUB1c: the saying failed, said plain
            with contextlib.suppress(Exception):   # the log itself failed: nothing left to say it with
                logger.warning("[exercise] the Stratus engine's window marks nothing: %s (%s)", UNREAD_AT_START,
                               type(exc).__name__)


def path(subscription: str) -> str:
    return f"/subscriptions/{subscription}"


class Enrollment:
    """N4, H-1: the reader's enrollment of a subscription — the configured dedicated one alone, never from a
    window. Passed to `exercise.covering_runs` as its `enrolled`: `zone_allows` reads its `perimeter` (outside:
    refused) and its `zone` (`bench`: a fault or a technique may run there, never as in `production`)."""

    def __init__(self, subscription: str):
        sub = guid(subscription)
        self._path = path(sub) if sub else ""

    def __call__(self, resource_id: str) -> bool:
        return bool(self._path) and str(resource_id or "").lower() == self._path

    def perimeter(self, resource_id: str) -> str:
        return "" if self(resource_id) else "not the dedicated Stratus subscription"

    def zone(self, resource_id: str) -> str:
        return "bench" if self(resource_id) else ""


def _subscription_of(row: dict) -> str:
    """The subscription a row names (lower case): its `_ResourceId`/`ResourceId` and `SubscriptionId`, all
    those present agreeing; "" when none, or when they disagree."""
    found = set()
    for col in ("_ResourceId", "ResourceId"):
        value = str(row.get(col) or "").strip()
        if value:
            m = _SUB_IN_ID.match(value)
            found.add(guid(m.group(1)) if m else "")
    if str(row.get("SubscriptionId") or "").strip():
        found.add(guid(row.get("SubscriptionId")))
    return found.pop() if len(found) == 1 else ""


def _operations(signal: dict) -> list[dict]:
    """The row of the card, or each operation of a summary card (`OmittedOperations`)."""
    raw = signal.get("raw_signal") or {}
    row = raw.get("first_result_row") or raw.get("detected_data") or {}
    row = row if isinstance(row, dict) else {}
    ops = row.get("OmittedOperations")
    if isinstance(ops, list) and ops:
        return [o if isinstance(o, dict) else {} for o in ops]
    return [row]


def _stratus(window: dict, target: str) -> bool:
    """The engine's window on this subscription: its confinement, its one target, a technique."""
    return (exercise.confinement_of(window) == exercise.STRATUS_SUBSCRIPTION
            and window.get("targets") == [target] and window.get("kind") == "technique")


def _when(value) -> datetime | None:
    """A row's time (the SDK's `datetime`, or ISO 8601 text), aware; None when unreadable."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        at = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _believed_on(window: dict, target: str, when: datetime | None) -> bool:
    """A window believed, live at `when`, that names this subscription among its targets — whatever else."""
    return (isinstance(window, dict) and not window.get("refusal") and not exercise.window_refusal(window)
            and target in (window.get("targets") or []) and when is not None and exercise.live(window, when))


def _one(op: dict, at_default, cfg: Config, windows: list[dict]) -> Source:
    sub = _subscription_of(op)
    if not sub:
        return Source(exercise.REAL)
    target = path(sub)
    at = _when(op.get("TimeGenerated")) or _when(at_default)
    on = [w for w in windows if _believed_on(w, target, at)]
    if not on:
        return Source(exercise.REAL)        # no window names it: nothing to say, as before
    run = str(on[0].get("run_id") or "")
    if cfg.refusal:
        return Source(exercise.REAL, run, injector=ENGINE, why=cfg.refusal)
    if sub != cfg.subscription:
        return Source(exercise.REAL, run, injector=ENGINE, why=NOT_DEDICATED)
    stratus = [w for w in on if _stratus(w, target)]
    if not stratus:
        return Source(exercise.REAL, run, injector=ENGINE, why=NOT_CONFINED)
    covering = exercise.covering_runs(target, at, windows, enrolled=Enrollment(cfg.subscription))
    marked = [w for w in stratus if w.get("run_id") in covering]
    if not marked:
        return Source(exercise.REAL, str(stratus[0].get("run_id") or ""), injector=ENGINE, why=WINDOW_REFUSED)
    return Source(exercise.EXERCISE, str(marked[0]["run_id"]), injector=ENGINE)


def source(signal: dict, *, env=None, windows: list[dict] | None = None) -> Source:
    """The source the engine's window gives a row filed on no VM (conditions 1 to 3 of the module's docstring;
    the caller, 4, is caller_who's): (`exercise`, run) or (`real`, "") with its `why` and its window's `run`.
    A summary card is an exercise only when each of its operations is one. Never raises: unreadable,
    (`unknown`, "") — labelling must never break a cycle."""
    try:
        cfg = config(env)
        ws = exercise.load_windows() if windows is None else windows
        each = [_one(op, signal.get("timestamp"), cfg, ws) for op in _operations(signal)]
    except Exception:
        return Source(exercise.UNKNOWN)
    real = [s for s in each if s[0] != exercise.EXERCISE]
    if not real:
        return each[0]
    said = [s for s in real if s.why]
    return said[0] if said else Source(exercise.REAL)


def signed_run(signal: dict) -> str:
    """CHN1 (#2077): the run of the engine whose exercise this detection is, as its card says it — "" for any
    other. Read once by the watch where it dispatches the detection (glorfindel/watch/dispatch.py), passed to the
    return channel (eregion_core/watch_channel.py ``note``, ``engine_run``), which cannot read it itself (D1). Only
    a detection the RulePoller files on no VM (`unattributed`, AL3); its source this module's exercise (1 to 3:
    the dedicated subscription, the engine's window, the reader's enrollment) kept by the caller (4, WHO2:
    `caller_who.source`, the engine made the operation) — the reading of `agent._cycle_source`, written on its
    card. A source `real`, whatever its `why`, a VM's window, a row of the data plane anchored on a VM: "".
    Never raises: ""."""
    try:
        if (signal.get("context") or {}).get("attribution") != "unattributed":
            return ""
        from glorfindel import agent, caller_who
        window = agent._window_source(signal)       # a control-plane row filed on no VM: `source`, above
        if window[0] != exercise.EXERCISE or getattr(window, "injector", "") != ENGINE:
            return ""
        made = caller_who.source(window, agent._card_who(signal, False, window))
        return str(made[1]) if made[0] == exercise.EXERCISE else ""
    except Exception:
        return ""
