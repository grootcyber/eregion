"""What `/api/state` says of the configuration for each VM the page can draw: its autonomy mode, and
since CFG2 (#1128) what `exceptions[]` takes from it. Read from glorfindel-config.yaml and the
detection rules, nothing written.

Taken out of `eregion_console/api.py` (CFG2): the file holds its ceiling (WCH1,
tests/unit/test_file_sizes.py), and a part a test reaches alone stays one it can read whole.
"""
from __future__ import annotations



def vm_names(discovered: list[dict], resources: list[dict], escalations: list[dict]) -> set[str]:
    """Every VM the page can render: discovered, isolated or blocked, or the target of a card."""
    names: set[str] = set()
    for a in discovered:
        n = a.get("name") or a.get("resource_id", "").split("/")[-1]
        if n:
            names.add(n)
    for r in resources:
        if r.get("vm_name"):
            names.add(r["vm_name"])
    for e in escalations:
        rid = e.get("resource_id", "")
        if rid:
            names.add(rid.split("/")[-1])
    return names


def _ids_by_name(discovered: list[dict], resources: list[dict]) -> dict[str, set]:
    ids: dict[str, set] = {}
    for a in discovered:
        if a.get("resource_id"):
            ids.setdefault(a.get("name") or a["resource_id"].split("/")[-1], set()).add(a["resource_id"])
    for r in resources:
        if r.get("vm_name") and r.get("resource_id"):
            ids.setdefault(r["vm_name"], set()).add(r["resource_id"])
    return ids


def autonomy(discovered: list[dict], resources: list[dict], escalations: list[dict]):
    """(modes, holds, default, config) — the mode resolved for EVERY VM the UI can render
    (discovered assets, isolated/blocked resources, and escalation targets). Resolving only
    discovered assets left escalation-only cards (e.g. a mode_hold target) falling back to the
    global default, so a per-asset override never showed in the card. A config that can't be
    read: what was resolved so far, the default human_only, and no config."""
    modes: dict[str, str] = {}
    holds: dict[str, dict] = {}   # configured autonomous, held by readiness (L6)
    default, acfg = "human_only", None
    try:
        from glorfindel.config import load_glorfindel_config
        acfg = load_glorfindel_config()
        default = acfg.autonomy.default
        from glorfindel.readiness import effective_mode
        # The gate reads readiness by resource id: so must the display (fifth review,
        # C4 — by name, homonyms showed "human_only" while one acted alone).
        rids = _ids_by_name(discovered, resources)
        for n in vm_names(discovered, resources, escalations):
            conf = acfg.autonomy.resolve(n)
            ids = sorted(rids.get(n, set()), key=str.lower)
            ids = list({i.lower(): i for i in ids}.values())
            if len(ids) > 1:
                # Homonyms: show the MOST permissive effective mode, and say it is ambiguous.
                found = [effective_mode(i, conf)[0] for i in ids]
                modes[n] = "non_disruptive" if "non_disruptive" in found else "human_only"
                holds[n] = {"reason": "ambiguous", "codes": [], "configured": conf,
                            "message": f"{len(ids)} VMs portent ce nom — modes : " + ", ".join(found)}
                continue
            modes[n], hold = effective_mode(ids[0] if ids else n, conf)
            if hold:
                holds[n] = hold
    except Exception:
        pass
    return modes, holds, default, acfg


def _backend_of(name: str, discovered: list[dict]) -> str:
    """The monitoring backend of the VMs discovered under ``name``. Two VMs of the same name on two backends
    (MSUB1: several workspaces), ``""``: the watch excludes by name on every backend, so every rule applied to
    every VM is counted — in doubt, said excluded (EXC4, r1), never one backend kept and the other's rule said
    « without effect »."""
    seen = {a.get("monitoring_backend") or "" for a in discovered if a.get("name") == name}
    return seen.pop() if len(seen) == 1 else ""


def exclusions(cfg, discovered: list[dict] | None, resources: list[dict], escalations: list[dict],
               rules_path) -> dict:
    """CFG2 (#1128): each VM `exceptions[]` takes, and the Overview's counts
    (glorfindel/exclusions.py); ``discovered`` None: read from the discovery's registry. A config,
    rules or registry that can't be read: said, never an empty view that would read as « nothing
    excluded »."""
    try:
        if discovered is None:
            from glorfindel.discovery import AssetRegistry
            discovered = AssetRegistry().to_dicts()
        from glorfindel.config import load_glorfindel_config
        from glorfindel.detection_rules import load_config
        from glorfindel.exclusions import exclusions as of
        cfg = cfg if cfg is not None else load_glorfindel_config()
        if not rules_path:
            # No rules read: never a band saying « no rule written for it » on what is not known.
            return {"vms": {}, "count": None, "without_effect": [], "idle_entries": [], "error": "rules file not found"}
        rules = load_config(rules_path, glorfindel_cfg=cfg).rules
        ids = _ids_by_name(discovered, resources)
        assets = [(n, sorted(ids.get(n, {""}))[0], _backend_of(n, discovered))
                  for n in sorted(vm_names(discovered, resources, escalations))]
        return {**of(cfg, rules, assets), "error": ""}
    except Exception as exc:
        return {"vms": {}, "count": None, "without_effect": [], "idle_entries": [], "error": f"{type(exc).__name__}: {str(exc)[:200]}"}


# ── CRT1 (#1215): the priority shown, read as the watch reads it ─────────────────────────────────────────────
# docs/design/classification.md §7: a VM's priority (`level_of`) sets what Glorfindel spends on it and its rank in
# the queues of the calls to the model, never what it detects nor what it does alone. Shown, never written here
# (the file by hand, then the signed queue: CFG5); the reserve from the budget's one reckoning, never copied.

SHOWN_VMS = 10      # the VMs a pattern designates, named on its line (the form of the view « Relaxed »)


def levels(acfg, discovered: list[dict], resources: list[dict], escalations: list[dict]) -> dict[str, str]:
    """Each VM the page can render whose priority is not the default — its level by `level_of`, the watch's own
    reading. A config that cannot be read: none (every VM standard, as the budget then counts it)."""
    if acfg is None:
        return {}
    try:
        from glorfindel.config import STANDARD
        return {n: lvl for n in sorted(vm_names(discovered, resources, escalations))
                if (lvl := acfg.autonomy.level_of(n)) != STANDARD}
    except Exception:
        return {}


def _discovered() -> tuple[list[str] | None, str]:
    """(the names the discovery knows, why not) — None and why when its registry cannot be read."""
    try:
        from glorfindel.discovery import AssetRegistry
        return sorted({n for a in AssetRegistry().to_dicts()
                       if (n := a.get("name") or str(a.get("resource_id") or "").split("/")[-1])}), ""
    except Exception as exc:
        return None, f"discovery not read ({type(exc).__name__})"


def _designates(autonomy, rule, names: list[str] | None, why: str) -> dict:
    """What an entry designates today, by the discovery: the VMs it covers whose level is the entry's (an exact
    entry of another level takes its VM out of a pattern) — what it designates, never what decides the level."""
    from glorfindel.exclusions import is_pattern
    if names is None:
        return {"vms": None, "said": f"not known: {why}"}
    hit = [n for n in names if rule.matches(n) and autonomy.level_of(n) == rule.priority]
    if not is_pattern(rule.match):
        return {"vms": hit, "said": "found by the discovery" if hit else "not found by the discovery today"}
    shown = ", ".join(hit[:SHOWN_VMS]) + (" …" if len(hit) > SHOWN_VMS else "")
    return {"vms": hit, "said": f"{len(hit)} VM{'s' if len(hit) != 1 else ''} today" + (f": {shown}" if hit else "")}


def isolable(autonomy, names: list[str] | None) -> list[dict]:
    """Q4: each essential VM whose mode (`resolve`: its entry, the patterns, the default) lets Glorfindel isolate
    it on its own — the combination said, never corrected: the mode stays the one decision. The discovered VMs,
    and the names an entry writes exactly (a VM the discovery does not know yet)."""
    from glorfindel.config import ESSENTIAL
    from glorfindel.exclusions import is_pattern
    named = [*(names or []), *(r.match for r in autonomy.assets if not is_pattern(r.match))]
    out = []
    for n in sorted({n.lower(): n for n in named}.values(), key=str.lower):
        if autonomy.level_of(n) == ESSENTIAL and (mode := autonomy.resolve(n)) != "human_only":
            out.append({"vm": n, "mode": mode,
                        "said": f"{n} may be isolated on its own ({mode}): its service stops while it is isolated"})
    return out


def priorities(autonomy, names: list[str] | None = None, why: str = "", *, discover: bool = True) -> dict:
    """The section « Priorities » of the page Config (§7.2): the entries that carry a priority, by level, and what
    each designates today; the graves' reserve the essential entries keep (`model_budget.reserve_of`, the
    ledger's own reckoning); the essential VMs that may be isolated on their own. ``names`` None and
    ``discover``: read from the discovery's registry. Read only: nothing written."""
    try:
        from glorfindel.config import ESSENTIAL, QUIET, STANDARD
        from glorfindel.model_budget import reserve_of
        if names is None and discover:
            names, why = _discovered()
        by_level = {lvl: [{"match": r.match, "reason": r.reason, "designates": _designates(autonomy, r, names, why)}
                          for r in autonomy.assets if r.priority == lvl]
                    for lvl in (ESSENTIAL, QUIET, STANDARD)}
        count = autonomy.critical_count()
        reserve, floor, part = reserve_of(count)
        return {"levels": by_level, "essential_count": count,
                "reserve": {"usd": reserve, "floor_usd": floor, "essential_usd": part},
                "isolable": isolable(autonomy, names), "discovery": why if names is None else "", "error": ""}
    except Exception as exc:
        return {"levels": {}, "essential_count": None, "reserve": None, "isolable": [], "discovery": "",
                "error": f"{type(exc).__name__}: {str(exc)[:200]}"}


def gate() -> dict:
    """PRT3 (#1308): the gate's exceptions as the watch wrote them (glorfindel/gate_exceptions.py) — each VM's live
    ones and what they set aside, the proposals waiting, the last ends; read, never written here. Its texts come
    from log lines (an account, a command): the page writes them through `_attr`."""
    from glorfindel import gate_exceptions
    try:
        return gate_exceptions.view()
    except Exception as exc:        # never a page without its state: said, not hidden
        return {"error": f"gate exceptions not read ({type(exc).__name__})", "vms": {}, "total": 0,
                "proposals": 0, "ended": []}


def _usd(v) -> float | None:
    """A sum of the budget's file: a finite number, never a bool, never below 0; else None."""
    import math
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 else None


_APART_NAME, _APART_SHOWN = 64, 3          # MBC1: a VM's or a campaign's name in GUARDRAILS, how many named


def model_budget(today: str | None = None) -> dict:
    """GRD1 (#1364): the model's budget of the day as the watch writes it (~/.glorfindel/model_budget.json, PRT2's
    `Ledger._save`), read only, for the section Guardrails: each envelope's spent today, its bound as the watch read it
    (`limits`, GRD1 — absent: None, « limit unknown », never this process's own environment), when it tripped. A file
    absent, of another day, of another form or unreadable: « unknown », never « armed »."""
    from datetime import datetime, timezone

    def unknown(why: str) -> dict:
        return {"state": "unknown", "why": why, "real": None, "exercise": None, "campaign_limit": None}
    try:
        from glorfindel import model_budget as mb
        from eregion_core import channel_reader
        raw = channel_reader.read_json(mb._default_path())   # SEC-M: a link, a FIFO or > 1 MiB refused
    except FileNotFoundError:
        return unknown("no count written today — the watch has not called the model yet, or does not run")
    except Exception as exc:
        return unknown(f"its count unreadable ({type(exc).__name__})")
    today = today or datetime.now(timezone.utc).date().isoformat()
    if not (isinstance(raw, dict) and raw.get("version") == mb.VERSION and isinstance(raw.get("spent"), dict)
            and isinstance(raw.get("tripped"), dict)):
        return unknown("its count of another form")
    if raw.get("day") != today:
        return unknown(f"its count is of another day ({str(raw.get('day'))[:10]})")
    limits = raw.get("limits") if isinstance(raw.get("limits"), dict) else {}
    calls = raw.get("calls") if isinstance(raw.get("calls"), dict) else {}
    tripped = {k: str(v)[:32] for k, v in raw["tripped"].items() if isinstance(k, str) and isinstance(v, str)}
    # PRT3b: a count lost with no journal, counted full until midnight but for the graves' reserve (`_fill`).
    filled = str(raw["filled"])[:32] if isinstance(raw.get("filled"), str) else None

    def envelope(key: str, scopes: tuple, apart: str, graves: str | None = None) -> dict:
        """An envelope tripped as soon as one of its breakers is (`Ledger._trip`: `real/rest` first, at the bound less
        the graves' reserve), at the earliest of them, its scope the widest; the VMs' or the campaigns' own shares
        spent, counted apart — and, the real, the VMs whose graves' share is spent (SEC-O, `real/grave/vm/<vm>`):
        their grave detections go the code's path, counted and named apart from the ordinaries'."""
        hit = [(k, scope) for k, scope in scopes if k in tripped]
        at = min([tripped[k] for k, _ in hit] + ([filled] if filled else []), default=None)
        scope = hit[0][1] if hit else ("ordinaries" if filled and key == "real" else "all" if filled else None)
        n = calls.get(key)
        # MBC1 (#1394, on Imladris 30/11): which VMs, which campaigns — « 1 VM spent its own share » named none. Their
        # names as the watch's keys hold them, each at most _APART_NAME, the first _APART_SHOWN in order (the page
        # escapes them).
        names = sorted({k[len(apart):][:_APART_NAME] for k in tripped if k.startswith(apart) and k[len(apart):]})
        grave = sorted({k[len(graves):][:_APART_NAME] for k in tripped if graves and k.startswith(graves)
                        and k[len(graves):]})
        return {"spent": _usd(raw["spent"].get(key, 0.0)), "limit": _usd(limits.get(key)), "tripped": at, "scope": scope,
                "filled": bool(filled), "apart": sum(1 for k in tripped if k.startswith(apart)),
                "apart_names": names[:_APART_SHOWN],
                "apart_graves": sum(1 for k in tripped if graves and k.startswith(graves)),
                "apart_graves_names": grave[:_APART_SHOWN],
                "calls": n if isinstance(n, int) and not isinstance(n, bool) else None}
    return {"state": "ok", "why": "", "day": today,
            "real": envelope("real", (("real", "all"), ("real/noncritical", "noncritical"), ("real/rest", "ordinaries")), "real/vm/",
                             "real/grave/vm/"),
            "exercise": envelope("exercise", (("exercise", "all"),), "exercise/run/"),
            "campaign_limit": _usd(limits.get("campaign"))}


def breaker() -> dict:
    """DJA1 (#1307): the breaker of the actions as the watch's file says it (glorfindel/action_breaker.py,
    `view`), read only: armed and its count, tripped since when and until when, the incidents given back,
    or unreadable — the page says it as tripped. Never raises: a failure here is said as unreadable."""
    try:
        from glorfindel import action_breaker
        return action_breaker.view()
    except Exception as exc:
        bad = {"state": "unreadable", "why": f"{type(exc).__name__}: {str(exc)[:200]}", "count": None, "allowed": []}
        return {**bad, "threshold": 5, "window_s": 900, "envelopes": {"real": dict(bad), "exercise": dict(bad)}}
