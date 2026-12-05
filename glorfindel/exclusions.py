"""CFG2 (#1128): what `exceptions[]` takes from a VM, said — never a VM gone silent.

An exclusion takes a VM out of the rules applied to every discovered VM (`auto_apply`), and out of
those rules only: a rule written for the VM (`assets: [<resource_id>]`) still watches it
(`RulePoller._targets`, glorfindel/detection_rules.py). Before CFG2 the console said nothing of it
on the card, and its audit counted such a rule « exclue ». Here, from the file and the rules alone
(nothing written, nothing read from Azure), for each VM a pattern or its name takes:

- ``all``: an entry says ``exclude_all`` — every rule applied to every VM, posture included;
- ``rules``: the rules applied to every VM it no longer watches (in the rules' order);
- ``auto_total``: how many such rules there are, enabled, on the VM's backend when it is known;
- ``still_watching``: the enabled rules written for this VM, which still watch it;
- ``posture``: the posture check set aside too (`posture` counts as a rule, glorfindel/posture.py);
- ``unknown``: names in ``exclude_rules`` that no rule bears (a typo excludes nothing);
- ``not_taken``: names in ``exclude_rules`` that a rule bears but the exclusion cannot take from this VM — a
  rule written for a VM, disabled, or applied to every VM of another backend;
- ``effect``: whether the entries take anything from it — a rule applied to every VM, or the posture checks.
  False (EXC4, #1634): an entry without effect, said apart on the card and in the Overview's count — never a
  VM counted excluded that is not;
- ``entries``: each entry that takes it — its pattern, its reason (``""``: none given), whether it
  is a pattern rather than the VM's name;
- ``said``: the band of its card, one line, the text the console writes through ``_attr``.

The view is read from the configuration the watch applies (behind ``EREGION_CONFIG_QUEUE=1``,
``applied.json``; else the file): since CFG5 the RulePoller reloads its exclusions when that configuration
changes, at the watch's next pass (every minute), never only at its next start (the PostureChecker keeps the
configuration of the watch's start: the posture checks take it at the next start) — an exclusion added is a
relaxation, held until confirmed behind the flag. EXC2 (#1626): the console's tip and every text that says an
exclusion say what it takes (the rules applied to every VM) and what it leaves (a rule written for the VM).
"""
from __future__ import annotations

_PATTERN_CHARS = "*?["


def is_pattern(text: str) -> bool:
    """A pattern of fnmatch (`vm-dev-*`), not a VM's name: it may take a VM created tomorrow."""
    return any(c in text for c in _PATTERN_CHARS)


def _own(rule, vm_name: str, resource_id: str) -> bool:
    """A rule written for this VM, that watches it: by its resource id — a rule without one watches
    nothing (`RulePoller._targets`), whatever its asset's name says; the VM's id unknown, by the end
    of the rule's id."""
    rid = (getattr(rule, "resource_id", "") or "").rstrip("/").lower()
    if rid and resource_id:
        return rid == resource_id.rstrip("/").lower()
    return bool(rid) and rid.split("/")[-1] == vm_name.lower()


def exclusion_of(cfg, vm_name: str, resource_id: str, rules, backend: str = "") -> dict | None:
    """What `exceptions[]` takes from this VM (module docstring), or None: no entry takes it. ``backend``:
    the monitoring backend that discovered it — a rule applied to every VM watches those of its own
    backend only (`RulePoller._targets`, `for_backend`); unknown (""), every such rule is counted."""
    entries = [e for e in getattr(cfg, "exceptions", None) or [] if e.matches(vm_name)]
    if not entries:
        return None
    on = [r for r in rules if getattr(r, "enabled", True)]
    auto = [r for r in on if getattr(r, "auto_apply", False)
            and (not backend or getattr(r, "monitoring_backend_name", "") == backend)]
    excluded = [r.name for r in auto if any(e.excludes_rule(r.name) for e in entries)]
    known = {r.name for r in rules} | {"posture"}
    view = {
        "all": any(e.exclude_all for e in entries),
        "rules": excluded,
        "auto_total": len(auto),
        "still_watching": [r.name for r in on if not getattr(r, "auto_apply", False)
                           and _own(r, vm_name, resource_id)],
        "posture": any(e.excludes_rule("posture") for e in entries),
        "unknown": sorted({n for e in entries for n in e.exclude_rules if n not in known}),
        "not_taken": sorted({n for e in entries for n in e.exclude_rules
                             if n in known and n != "posture" and n not in excluded}),
        "entries": [{"pattern": e.asset_pattern, "reason": e.reason, "by_pattern": is_pattern(e.asset_pattern)}
                    for e in entries],
    }
    # EXC4 (#1634): excluded is what it takes, never what it names — a name of no rule, a rule written for the VM.
    view["effect"] = bool(view["all"] or view["rules"] or view["posture"])
    view["said"] = said(view)
    return view


def _rules(n: int) -> str:
    return f"{n} rule{'s' if n != 1 else ''}"


def said(view: dict) -> str:
    """The band of an excluded VM's card: what is taken from it, why, and what still watches it."""
    total, gone = view["auto_total"], view["rules"]
    if not view.get("effect", True):
        head = ("ENTRY WITHOUT EFFECT: exceptions[] names this VM but takes nothing from it — "
                "every rule applied to every VM still watches it")
    elif view["all"]:
        head = f"EXCLUDED from all {_rules(total)} applied to every VM"
    elif gone:
        head = f"EXCLUDED from {', '.join(gone)} ({len(gone)} of the {_rules(total)} applied to every VM)"
    else:                  # effect without a rule: the posture checks alone (EXC4, #1634)
        head = "EXCLUDED from the posture checks only: every rule applied to every VM still watches it"
    parts = [head + (", and from the posture checks" if view["posture"] and (view["all"] or gone) else "")]
    reasons = [e["reason"] for e in view["entries"] if e["reason"]]
    parts.append(" · ".join(f"“{r}”" for r in reasons) if reasons else "no reason given (written by hand)")
    patterns = [e["pattern"] for e in view["entries"] if e["by_pattern"]]
    if patterns:
        parts.append("by the pattern " + ", ".join(patterns))
    own = view["still_watching"]
    if own:
        parts.append(f"{_rules(len(own))} written for it still watch{'es' if len(own) == 1 else ''} it: "
                     + ", ".join(own))
    elif view["all"] or (total and len(gone) == total):
        parts.append("no rule written for it: no rule applied to every VM watches it; "
                     "a control-plane rule may still card its group or NSG")
    if view.get("not_taken"):
        parts.append("names what an exclusion cannot take from it (a rule written for a VM, disabled, or of "
                     "another backend): " + ", ".join(view["not_taken"]))
    if view["unknown"]:
        parts.append("names no rule: " + ", ".join(view["unknown"]))
    if not view.get("effect", True) and not view.get("not_taken") and not view["unknown"]:
        parts.append("its entry names no rule")
    return " — ".join(parts)


def exclusions(cfg, rules, assets) -> dict:
    """Each VM of ``assets`` ((name, resource_id[, backend]) tuples) that `exceptions[]` names, by name — and the
    counts the Overview shows: ``vms`` (every VM an entry really takes something from), ``all`` (from every rule),
    ``partial`` (from some rules applied to every VM), ``posture`` (from the posture checks only),
    ``without_effect`` (named by an entry that takes nothing from it: EXC4, #1634, listed by name in
    ``without_effect``), and the entries that take no VM known today (a pattern, a VM not discovered yet)."""
    vms: dict[str, dict] = {}
    for name, rid, *backend in assets:
        if name and name not in vms:
            view = exclusion_of(cfg, name, rid or "", rules, (backend or [""])[0] or "")
            if view is not None:
                vms[name] = view
    names = [a[0] for a in assets if a[0]]
    idle = [e.asset_pattern for e in getattr(cfg, "exceptions", None) or []
            if not any(e.matches(n) for n in names)]
    taken = [v for v in vms.values() if v["effect"]]
    without = sorted(n for n, v in vms.items() if not v["effect"])
    return {"vms": vms, "count": {"vms": len(taken), "all": sum(1 for v in taken if v["all"]),
                                  "partial": sum(1 for v in taken if not v["all"] and v["rules"]),
                                  "posture": sum(1 for v in taken if not v["all"] and not v["rules"]),
                                  "without_effect": len(without)},
            "without_effect": without, "idle_entries": idle}
