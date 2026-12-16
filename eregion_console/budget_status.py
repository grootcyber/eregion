"""STB1 (#1962): `make imladris-status` says the model's budget as the watch holds it on the VM — each envelope's
spent today against its bound, the graves' reserve (what is left of it) and the essential VMs that draw on it, the
breaker open (since when, why) and the provider's limit reached (its status and its kind, never its words).

Run on the VM, in the watch's container, by infra/glorfindel-host/status.sh (ssh, read only):

    docker exec eregion-watch python -m eregion_console.budget_status

The console's reading, never a second one: the day's count and the bounds the watch wrote
(`config_state.model_budget`, GRD1), the reserve by the ledger's one reckoning (`model_budget.reserve_of`, with the
real's bound the watch wrote), the essential entries by the watch's own reading of its config
(`model_budget._default_autonomy`, `config_state.priorities`, CRT1), the provider's limit by the card the watch
records (`model_budget_tripped`, a signal `model-provider-limit-…`). Nothing is written. What cannot be read is said
on its line (« unreadable », « not known », « not read »), and the rest of the status goes on: `main` never raises
and always returns 0.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

WARM = 0.6                  # a budget near its bound: the console's (guardrails.js, _GR_WARM_SHARE)
SHOWN = 3                   # the names said on a line, the others counted
NAME = 64                   # a name, at most
PROVIDER = "model-provider-limit-"      # the signal of the provider's limit's card (model_budget.Ledger._emit)
# The provider's limit as `model_budget.provider_said` writes it: its status and its kind — nothing else of the card.
_PROVIDER_SAID = re.compile(r"the model provider's limit \((?:HTTP (\d{3}), )?"
                            r"(spend limit|usage limit|credit spent|quota|rate limit|limit)\)")
_ANOTHER_DAY = re.compile(r"its count is of another day \((.*)\)")
_LABEL = {"real": "real", "exercise": "exercises"}
_SCOPE = {"all": "no detection reaches the model: a grave goes the code's path, an ordinary becomes a card",
          "noncritical": "only a grave on an essential VM still reaches the model",
          "ordinaries": "an ordinary detection becomes a card; the graves keep their reserve"}


def _clean(text, at_most: int = NAME) -> str:
    """A name from the watch's files on one terminal line: printable characters only, cut."""
    return "".join(c for c in str(text) if c.isprintable())[:at_most]


def _usd(v: float) -> str:
    return f"${v:.2f}"


def _hm(iso) -> str:
    """An ISO time the watch wrote, as « 14:02 UTC »; one that does not read, said so."""
    try:
        t = datetime.fromisoformat(str(iso))
    except ValueError:
        return "an unreadable time"
    return (t.astimezone(timezone.utc) if t.tzinfo else t).strftime("%H:%M UTC")


def _iso_day(day: str) -> bool:
    try:
        return datetime.strptime(day, "%Y-%m-%d").date().isoformat() == day
    except ValueError:
        return False


def _unknown(budget: dict, today: str) -> str:
    """The count not read as today's: a day of before is no call counted yet today (the watch rolls at midnight UTC,
    at its next call; the file proves no absence of spend: the day's journal is not read); absent, said as the console
    says it; anything else, unreadable."""
    why = _clean(budget.get("why") or "not read", 200)
    day = m.group(1) if (m := _ANOTHER_DAY.fullmatch(why)) else ""
    if day and _iso_day(day) and day < today:
        return (f"  · model budget: no call counted by the watch yet today (its count is of {day}; the day's journal "
                "not read)")
    if why.startswith("no count written"):
        return f"  ⚠ model budget: {why}"
    return f"  ✗ model budget: unreadable — {why}"


def _envelope(name: str, x: dict, campaign_limit) -> str:
    """One envelope: its spent today against its bound; ✗ tripped or at its bound, ⚠ near it or a share spent, · its
    bound unknown."""
    spent, limit, calls = x.get("spent"), x.get("limit"), x.get("calls")
    if spent is None:
        return f"  ✗ model budget {_LABEL[name]}: its spent unreadable"
    of = (f"{_usd(spent)} of {_usd(limit)} today" + (f" ({round(spent / limit * 100)} %)" if limit > 0 else "")
          if limit is not None else f"{_usd(spent)} today, its bound unknown (the watch did not write it)")
    said = [of] + ([f"{calls} call{'' if calls == 1 else 's'}"] if calls else [])
    if name == "exercise" and campaign_limit is not None:
        said.append(f"a campaign at most {_usd(campaign_limit)}")
    if x.get("tripped") or (limit is not None and spent >= limit):
        mark = "✗"
    elif x.get("apart") or x.get("apart_graves") or (limit is not None and spent >= WARM * limit):
        mark = "⚠"
    elif limit is None:
        mark = "·"
    else:
        mark = "✓"
    return f"  {mark} model budget {_LABEL[name]}: " + ", ".join(said)


def _reserve(real: dict, count: int | None) -> str:
    """The graves' reserve: the last dollars of the real's day, which the ordinaries never take — what is left of it is
    what the real's bound leaves above what is spent, at most the reserve (`reserve_of`, the ledger's reckoning).
    ``count`` None: the essential entries not read — the reserve is at least its floor, never « no essential entry »;
    what is left is still known when the real's bound leaves less than the floor above its spend (touched, spent)."""
    from glorfindel.model_budget import reserve_of
    limit, spent = real.get("limit"), real.get("spent")
    if limit is None or spent is None:
        return "  · graves' reserve: not known (the real's bound or its spent not read)"
    reserve, floor, part = reserve_of(count or 0, limit)
    if reserve <= 0:
        return "  ✗ graves' reserve: none (the real's bound is $0.00)"
    left = min(reserve, max(0.0, limit - spent))
    if count is None and left >= floor - 1e-9:      # the floor whole: the rest hangs on the count not read
        return f"  ⚠ graves' reserve: not known — at least its floor {_usd(floor)}, the essential entries not read"
    if count is None:                               # below the floor: what is left is the bound less the spend
        of, total = "the essential entries not read", f"at least {_usd(floor)}"
    else:
        of = (f"floor {_usd(floor)} + {_usd(part)} for {count} essential entr{'y' if count == 1 else 'ies'}, "
              "their graves alone" if count else f"its floor {_usd(floor)}, no essential entry")
        total = _usd(reserve)
        if left >= reserve - 1e-9:
            return f"  ✓ graves' reserve: {_usd(left)} left of {total} ({of})"
    if left > 0:
        return (f"  ⚠ graves' reserve: {_usd(left)} left of {total} ({of}) — touched: the real's spend is "
                "past what the ordinaries may take")
    return (f"  ✗ graves' reserve: {_usd(0.0)} left of {total} ({of}) — spent: a grave goes the code's path "
            "until 00:00 UTC")


def _essentials(prio: dict | None) -> str:
    """The essential entries (`priorities`): each with what it designates today — the VMs whose graves keep their part."""
    if prio is None:
        return "  ⚠ essential VMs: the config not read — none counted, as the watch counts them then"
    if prio.get("error"):
        return f"  ⚠ essential VMs: not read ({_clean(prio['error'], 120)})"
    entries = prio.get("levels", {}).get("essential") or []
    if not entries:
        return "  · essential VMs: none — the reserve is its floor alone"
    named = [f"{_clean(e.get('match'))} ({_clean((e.get('designates') or {}).get('said') or '?', 160)})"
             for e in entries[:SHOWN]]
    more = f"; and {len(entries) - SHOWN} more" if len(entries) > SHOWN else ""
    return "  · essential VMs: " + "; ".join(named) + more


def _shares(name: str, x: dict) -> str | None:
    """The VMs (the real) or the campaigns (the exercises) that spent their own share — the others go on."""
    n = x.get("apart") or 0
    if not n:
        return None
    names = [_clean(v) for v in (x.get("apart_names") or [])[:SHOWN]]
    who = ", ".join(names) + (f" and {n - len(names)} more" if n > len(names) else "") if names else str(n)
    what = ("its ordinary detections become cards" if name == "real" else "it is paused") if n == 1 else \
        ("their ordinary detections become cards" if name == "real" else "they are paused")
    kind = ("VM" if name == "real" else "campaign") + ("" if n == 1 else "s")
    return f"  ⚠ model breaker on a share, {kind} {who}: {what} until 00:00 UTC; the others go on"


def _grave_shares(x: dict) -> str | None:
    """SEC-O (#1998): the VMs not essential that spent their graves' share (`real/grave/vm/<vm>`) — their grave
    detections go the code's path (the snapshot under the VM's mode, a card), no call; their ordinaries, the other VMs
    and the essential VMs go on. Apart from `_shares`: an ordinary's words would be wrong for a grave."""
    n = x.get("apart_graves") or 0
    if not n:
        return None
    names = [_clean(v) for v in (x.get("apart_graves_names") or [])[:SHOWN]]
    who = ", ".join(names) + (f" and {n - len(names)} more" if n > len(names) else "") if names else str(n)
    what = "its grave detections go the code's path" if n == 1 else "their grave detections go the code's path"
    return (f"  ⚠ model breaker on a graves' share, VM{'' if n == 1 else 's'} {who}: {what} (the snapshot, a card) "
            "until 00:00 UTC; the others go on")


def _tripped(name: str, x: dict) -> str | None:
    """An envelope's breaker open: since when, its scope — and a count lost, counted full."""
    if not x.get("tripped"):
        return None
    words = _SCOPE.get(x.get("scope") or "all", _SCOPE["all"]) if name == "real" else \
        "the exercises pause; the real keeps its own budget"
    lost = " — its count was lost: counted full but for the graves' reserve" if x.get("filled") else ""
    return f"  ✗ model breaker open, {_LABEL[name]}, since {_hm(x['tripped'])}: {words}, until 00:00 UTC{lost}"


def _provider(cards: list[dict] | None, today: str) -> list[str]:
    """The provider's limit reached today (its card): when, its status and its kind — never the card's other words."""
    if cards is None:
        return ["  ⚠ model provider's limit: the cards not read"]
    hits = [c for c in cards if isinstance(c, dict) and c.get("escalation_type") == "model_budget_tripped"
            and str(c.get("signal_id") or "").startswith(PROVIDER) and str(c.get("first_seen") or "")[:10] == today]
    if not hits:
        return []
    last = max(hits, key=lambda c: str(c.get("first_seen")))
    m = _PROVIDER_SAID.search(str(last.get("reason") or ""))
    said = (f"HTTP {m.group(1)}, {m.group(2)}" if m.group(1) else m.group(2)) if m else "its kind unreadable"
    times = f"; {len(hits)} times today" if len(hits) > 1 else ""
    card = "; its card open" if last.get("status") == "pending" else ""
    return [f"  ⚠ model provider's limit reached at {_hm(last.get('first_seen'))} ({said}): the watch slowed down "
            f"until a call is served{times}{card}"]


def lines(budget: dict, prio: dict | None, count: int | None, cards: list[dict] | None, today: str) -> list[str]:
    """The section, from what was read: the budget (`config_state.model_budget`), the essential entries
    (`config_state.priorities`, None: the config not read) and their count (None: not read), the cards (None: not
    read)."""
    out = [f"== Model budget, {today} (UTC)"]
    ok = isinstance(budget, dict) and budget.get("state") == "ok"
    spents = []                                 # each envelope's spent today; None: unreadable, never « no spend »
    if not ok:
        out.append(_unknown(budget if isinstance(budget, dict) else {}, today))
    else:
        out += [_envelope(n, budget.get(n) or {}, budget.get("campaign_limit")) for n in ("real", "exercise")]
        spents = [(budget.get(n) or {}).get("spent") for n in ("real", "exercise")]
        if all(s == 0 for s in spents):
            out.append("  · no spend yet today")
        out.append(_reserve(budget.get("real") or {}, count))
    out.append(_essentials(prio))
    breaker = [s for n in ("real", "exercise") if ok
               for s in (_tripped(n, budget.get(n) or {}), _shares(n, budget.get(n) or {})) if s]
    graves = _grave_shares(budget.get("real") or {}) if ok else None       # SEC-O: the real alone has graves' shares
    breaker += [graves] if graves else []
    breaker += _provider(cards, today)
    if not breaker and not ok:
        breaker = ["  · model breaker: not known (its count not read)"]
    elif not breaker and None in spents:
        breaker = ["  · model breaker: not known (a sum of its count unreadable)"]
    elif not breaker:
        breaker = ["  ✓ model breaker: closed"]
    return out + breaker


def _read(today: str) -> tuple[dict, dict | None, int | None, list[dict] | None]:
    """What the section reads, each part on its own: one that cannot be read never hides the others."""
    from eregion_console import config_state
    from glorfindel import model_budget as mb
    try:
        budget = config_state.model_budget(today)
    except Exception as exc:
        budget = {"state": "unknown", "why": f"its count unreadable ({type(exc).__name__})"}
    autonomy = mb._default_autonomy()           # the watch's reading: unreadable, None — no essential entry counted
    try:
        prio = config_state.priorities(autonomy) if autonomy is not None else None
    except Exception as exc:
        prio = {"error": type(exc).__name__}
    # Their count as the console reads it (`priorities`, PR1's closed list): the priority read nowhere else here.
    # The config not read (None): none, as the watch counts them then; `priorities` in error: not read (None).
    n = (prio or {}).get("essential_count")
    count = None if (prio or {}).get("error") else n if isinstance(n, int) and not isinstance(n, bool) else 0
    try:
        from glorfindel import escalations
        cards = escalations.all_escalations()
    except Exception:
        cards = None
    return budget, prio, count, cards


def main(today: str | None = None) -> int:
    today = today or datetime.now(timezone.utc).date().isoformat()
    try:
        print("\n".join(lines(*_read(today), today)))
    except Exception as exc:                    # the rest of the status goes on
        print(f"== Model budget, {today} (UTC)\n  ✗ model budget: unreadable ({type(exc).__name__})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
