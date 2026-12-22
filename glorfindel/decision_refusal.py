"""RFS1 (#2183): what is said, and held tighter, of a decision the model refused.

The provider's classifiers refuse a turn (`content_filter`); `glorfindel/decision_call.py` never reads a refused or
cut answer as a decision, and asks the fallback model once. This module says it, everywhere a human reads the
decision, and keeps the two models apart where the code learns from them:

- `undecided`: the escalation's reason when a draw ended without a decision after a refusal or a cut;
- `card_field`: the card's `refusal` — who refused, the category when it is known, who decided, how many draws, and
  its line (`said`: « decided by … after a refusal of … »). For the console, the bot and the CLI, escaped there like
  every field (#254); never in the memory, nor in what the model reads. The words are the code's: the model's names
  and the category (a plain word), never what the provider or the model wrote;
- `draw_threshold` and `learns`: **a threshold learned on one model is never looser on the other**. The table of
  `glorfindel/learned_threshold.py` is made of every decision's verdicts. A decision of the fallback model never reads
  a lowering a human accepted (a raise applies to it); its verdict « right » teaches the table nothing, its « wrong »
  counts as an error — tightening needs less proof than relaxing;
- `day_counts`, `status_line`: the draws refused over 24 hours, those the fallback decided, those left without a
  decision, for `make imladris-status` (printed by `python -m glorfindel.decision_call`).

The entries read here are a state's `decision_asks` (`Asked.said`), the first draw's first.
"""
from __future__ import annotations

from glorfindel import decision_call as dc

KEY = "refusal"
NAME_MAX = 80
_HUMAN = "human review required"


def _name(model) -> str:
    return str(model or "").strip()[:NAME_MAX] or "the model"


def _of(category: str) -> str:
    return f" (category {category})" if category else ""


# ── A draw without a decision ─────────────────────────────────────────────────────────────────────

def _fallback_did(became: str, first: str, last: str, category: str) -> str:
    """Why the fallback gave no decision either."""
    return {
        dc.REFUSED: f"{last}, asked once in its place, refused too",
        dc.CUT: f"the answer of {last}, asked once in its place, was cut before its end",
        dc.NO_TOOL: f"{last}, asked once in its place, answered without the decision tool",
        dc.FAILED: f"the call to {last} in its place failed",
        dc.BUDGET: "its fallback model was not asked: the guard on the model's cost refused the call",
        dc.NO_FALLBACK: f"no fallback model is set for {first}",
        dc.CATEGORY: f"a refusal of category {category} is not asked to another model",
    }.get(became, "no other model decided")


def undecided(response) -> str:
    """The escalation's reason when `response` (an `Asked`) was refused or cut; "" for any other answer."""
    if not isinstance(response, dc.Asked):
        return ""
    if response.fallback and response.fallback != dc.DECIDED:
        first, last = _name(response.models[0] if response.models else ""), _name((response.models or [""])[-1])
        return (f"No decision: {first} refused to answer{_of(response.category)}, and "
                f"{_fallback_did(response.fallback, first, last, response.category)} — {_HUMAN}.")
    if dc.cut(response.answers[-1]):
        return (f"No decision: the answer of {_name(response.model)} was cut before its end, nothing of it is read "
                f"as a decision — {_HUMAN}.")
    return ""


# ── The card ──────────────────────────────────────────────────────────────────────────────────────

def _entries(asks) -> list[dict]:
    return [e for e in asks if isinstance(e, dict)] if isinstance(asks, list) else []


def _refusal(entry: dict) -> dict:
    r = entry.get(KEY)
    return r if isinstance(r, dict) else {}


def _models(entry: dict) -> list:
    return entry.get("models") if isinstance(entry.get("models"), list) else []


def card_field(state) -> dict | None:
    """The card's `refusal`: None when no draw of the decision was refused (the card as it was)."""
    entries = _entries((state or {}).get("decision_asks"))
    refused = [e for e in entries if _refusal(e)]
    if not refused:
        return None
    first = _name((_models(refused[0]) or [""])[0])
    taken = [e for e in refused if _refusal(e).get("fallback") == dc.DECIDED]
    other = _name(_models(taken[0])[-1]) if taken and _models(taken[0]) else ""
    category = str(next((_refusal(e).get("category") for e in refused if _refusal(e).get("category")), ""))
    if not _refusal(entries[0]):
        decided, said = _name((_models(entries[0]) or [""])[-1]), ""
    elif entries[0] in taken:
        decided = _name((_models(entries[0]) or [""])[-1])
        said = f"decided by {decided} after a refusal of {first}{_of(category)}"
    else:
        decided = ""
        why = _fallback_did(_refusal(entries[0]).get("fallback"), first, _name((_models(entries[0]) or [""])[-1]), category)
        said = f"no decision: refused by {first}{_of(category)}; {why}"
    confirming = [e for e in entries[1:] if _refusal(e)]
    if confirming:
        n = sum(1 for e in confirming if e in taken)
        said += ("; " if said else "") + (
            f"{len(confirming)} of {len(entries) - 1} confirming draw(s) refused by {first}{'' if said else _of(category)}"
            + (f", {n} answered by {other}" if n else "")
            + (f", {len(confirming) - n} without a decision" if len(confirming) > n else ""))
    return {"refused": first, "category": category, "decided": decided, "fallback": other,
            "draws": len(refused), "of": len(entries), "said": said}


def newly_undecided(card: dict, field) -> bool:
    """A card that folds says it now: the model refused, and nobody decided (escalations.record)."""
    before = card.get(KEY) if isinstance(card.get(KEY), dict) else {}
    return isinstance(field, dict) and not field.get("decided") and before.get("said") != field.get("said")


# ── The threshold: never looser on the other model ────────────────────────────────────────────────

def by_fallback(response) -> bool:
    """The answer read is the fallback's: a decision of another model than the one the deployment names."""
    return isinstance(response, dc.Asked) and response.fallback == dc.DECIDED


def draw_threshold(threshold, response):
    """The threshold a confirming draw is judged at: the decision's — its base when the draw is the fallback's and
    the decision's was lowered by a human's acceptance."""
    from glorfindel.learned_threshold import LOWERED
    etat = getattr(threshold, "etat", None) or {}
    if by_fallback(response) and etat.get("source") == LOWERED:
        return float(etat["base"])
    return threshold


def learns(card: dict, said: str) -> tuple[bool, bool]:
    """(whether a card's verdict teaches the threshold's table, whether it fills its band) — a card one of whose
    draws the fallback answered never says « right », and its « wrong » is an error that fills nothing."""
    field = card.get(KEY)
    if not isinstance(field, dict) or not field.get("fallback"):
        return True, True
    return said == "wrong", False


# ── The status ────────────────────────────────────────────────────────────────────────────────────

def day_counts(now=None, root=None) -> dict:
    """Over 24 hours: {refused, decided, undecided, cut, unread} — the draws a model refused, those the fallback
    decided, those left without a decision; the draws whose answer was cut; the files not read."""
    out = {"refused": 0, "decided": 0, "undecided": 0, "cut": 0, "unread": 0}
    for asks in dc.day_asks(now, root):
        if asks is None:
            out["unread"] += 1
            continue
        for entry in _entries(asks):
            became = _refusal(entry).get("fallback")
            if became:
                out["refused"] += 1
                out["decided" if became == dc.DECIDED else "undecided"] += 1
            else:
                reasons = entry.get("finish_reasons")
                out["cut"] += bool(isinstance(reasons, list) and reasons and reasons[-1] in dc.CUTS)
    return out


def status_line(c: dict) -> str:
    """⚠ when a draw stayed without a decision or a file was not read, · when the fallback decided them all."""
    mark = "⚠" if c["undecided"] or c["cut"] or c["unread"] else "·" if c["refused"] else "✓"
    line = f"  {mark} decisions refused by the model in 24 h: {c['refused']} draw(s)"
    if c["refused"]:
        line += f" — {c['decided']} decided by the fallback model, {c['undecided']} left without a decision"
    if c["cut"]:
        line += f"; {c['cut']} answer(s) cut before their end, no decision read"
    return line + (f" ({c['unread']} debug file(s) not read)" if c["unread"] else "")
