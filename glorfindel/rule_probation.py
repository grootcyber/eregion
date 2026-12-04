"""The heightened watch of a VM in probation, in the rules file — never in the prompt (LEV4, #690;
docs/design/levee-probation.md §6.2).

Two fields of a rule, read by the RulePoller:

- ``assets: [probation]`` — the rule runs only on the VMs in probation (a rule too noisy in normal times,
  right on a VM just restored after an incident). No VM in probation: no query at all.
- ``probation_query`` — a variant of the rule, the same form as ``query``, its threshold lower: it runs on
  the VMs in probation, the base query on the others. A rule without one runs as it is.

The cadence stays the rule's (``interval_s``, its minimum of 30 s, SEC2): the probation makes a rule more
sensitive, never more frequent. A detection of either carries ``context.probation_rule``: decided by the
code (glorfindel/probation_decision.py), even when its probation ended meanwhile (a card, no action).
A VM whose probation is suspended (reisolated) is in quarantine: the ordinary rules, the ordinary decision.
"""
from __future__ import annotations

import dataclasses

PROBATION_ASSET = "probation"
ONLY, EXCEPT = "only", "except"


def fields(item: dict, notes: list[str], refusal) -> tuple[bool, str]:
    """(runs only in probation, its probation variant's query) of a rule's entry. A variant the routing
    refuses (`refusal(query)`, SEC-A4) is dropped, said: the base query runs on every VM."""
    only = list(item.get("assets") or []) == [PROBATION_ASSET]
    query = item.get("probation_query")
    query = query.strip() if isinstance(query, str) else ""
    if query and only:
        notes.append(f"Rule “{item['name']}”: `probation_query` with `assets: [probation]` — the rule runs only "
                     "in probation already: its `query` runs, the variant is ignored")
        return only, ""
    if query and (why := refusal(query)):
        notes.append(f"Rule “{item['name']}”: its `probation_query` refused ({why}) — the base query runs on "
                     "every VM, in probation too")
        return only, ""
    return only, query


def invalid(entry: dict) -> str | None:
    """Why a rule of the client's layer can't declare its probation fields (None: it can, P1)."""
    assets = entry.get("assets")
    if isinstance(assets, list) and PROBATION_ASSET in assets and assets != [PROBATION_ASSET]:
        return "`assets: [probation]` stands alone (a rule runs on the VMs in probation, or on named assets)"
    query = entry.get("probation_query")
    if query is not None and not (isinstance(query, str) and query.strip()):
        return "`probation_query` must be a query (text)"
    return None


def variants(rule) -> list:
    """What one pass of the rule runs: the rule itself; or the rule on the VMs in probation only; or its
    base query on the others and its variant on those in probation."""
    if getattr(rule, "probation_only", False):
        return [dataclasses.replace(rule, probation_scope=ONLY)]
    if getattr(rule, "probation_query", ""):
        return [dataclasses.replace(rule, probation_scope=EXCEPT),
                dataclasses.replace(rule, query=rule.probation_query, probation_scope=ONLY)]
    return [rule]


def in_probation() -> tuple[frozenset, bool]:
    """(the VMs in probation — lowercase ids, pending, active, ending, unreadable —, whether a state could not
    be read). A suspended one is not: its VM is in quarantine."""
    from glorfindel import probation
    try:
        states, unread = probation.recorded()
    except Exception:                                        # noqa: BLE001 — unread: said, never « none »
        return frozenset(), True
    live = frozenset(str(s.get("resource_id") or "").rstrip("/").lower() for s in states
                     if s.get("status") in probation.LIVE and not probation.reisolated(str(s["resource_id"]), s))
    return live, unread


def scoped(targets: list[tuple[str, str]], scope: str) -> list[tuple[str, str]]:
    """The targets of one variant: those in probation (ONLY), the others (EXCEPT), all (""). A probation
    state unreadable: its VM unknown — ONLY takes every target (a probation rule too many, never one
    missed), EXCEPT keeps them all (the base rule never lost)."""
    if scope not in (ONLY, EXCEPT):
        return targets
    live, unread = in_probation()
    if scope == ONLY:
        return list(targets) if unread else [t for t in targets if t[0].rstrip("/").lower() in live]
    return [t for t in targets if t[0].rstrip("/").lower() not in live]
