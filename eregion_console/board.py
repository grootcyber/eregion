"""Dagorlad's board (docs/design/console.md, §7, phase a): the red cards, the blue ones, and the
plan of the wires drawn between them — read only.

The red cards are the catalogue's entries; the blue ones, Glorfindel and the targets Celebrimbor
enrolled, with their zone and autonomy mode. A wire's verdict is the shared core's
(eregion_core/exercise_plan.py: the rules Orodruin applies, on what is read now); this module
adds what only Glorfindel's side knows — the VM isolated now, not seen by the watch, no rule for
the technique — and what to expect: the rule that detects, the delay, and what Glorfindel's
guards allow it at most in the target's mode. Computed from the configuration, never by the
model; nothing is written, nothing is launched. Glorfindel is never told: no part of this goes
where its decision reads.

Pure functions over what the routes read (eregion_console/api.py): the catalogue, the rules,
``/api/state``, the bench's VMs, the watch's gate.
"""
from __future__ import annotations

import re

from eregion_core.exercise import STRATUS_SUBSCRIPTION, confinement_of
from eregion_core.exercise_plan import Experiment, Target, Verdict, plan as judge_plan
from eregion_core.experiment import is_ready


def same_technique(a: str, b: str) -> bool:
    """T1110.001 and T1110.001; a technique and one of its sub-techniques too."""
    a, b = a.upper(), b.upper()
    return bool(a and b) and (a == b or a.startswith(b + ".") or b.startswith(a + "."))


def rules_for(ttp: str, rules: list[dict], backend: str | None) -> list[dict]:
    """The enabled rules of the technique — bound to ``backend`` when the target's is known."""
    return [r for r in rules if r.get("enabled", True) and same_technique(ttp, r.get("ttp", ""))
            and (backend is None or not r.get("backend") or r["backend"] == backend)]


def _assets(state: dict) -> dict[str, dict]:
    return {str(a.get("resource_id") or "").lower(): a for a in state.get("discovered_assets") or []
            if a.get("resource_id")}


def _response(state: dict) -> dict[str, list[str]]:
    """resource id → what holds it now: ``isolated``, ``blocked``."""
    out: dict[str, list[str]] = {}
    for r in state.get("resources") or []:
        kinds = sorted({s.get("type", "") for s in r.get("states") or []} - {""})
        if kinds:
            out[str(r.get("resource_id") or "").lower()] = kinds
    return out


def proofs(matrix: dict | None) -> dict[str, dict]:
    """Each entry's row of the coverage matrix (C1, eregion_console/coverage.py), by its id: its
    state (fresh, aging, stale, regressed, unproven, never), the age of its last proof, its last
    run. An entry the matrix does not hold was never run here."""
    out: dict[str, dict] = {}
    for r in [*((matrix or {}).get("techniques") or []), *((matrix or {}).get("faults") or [])]:
        lp, lr = r.get("last_proof") or {}, r.get("last_run") or {}
        out[str(r.get("id") or "")] = {"state": str(r.get("state") or "never"), "proof_age_s": lp.get("age_s"),
                                        "last_run": str(lr.get("run_id") or ""), "last_run_at": lr.get("at") or ""}
    return out


def red_cards(catalog: dict[str, Experiment], rules: list[dict], sections: dict,
              matrix: dict | None = None, proof_error: str = "") -> list[dict]:
    """Every entry of the catalogue: what runs first (techniques, then faults), then what is only
    planned, each with its last proof (the coverage matrix). ``available`` is false for an entry
    nothing runs yet, or whose injector is not set up here — a card without a handle."""
    active = {s.get("id"): bool(s.get("active")) for s in sections.get("sections") or []}
    proof = proofs(matrix)
    out = []
    for e in sorted(catalog.values(), key=lambda e: (not is_ready(e.status), e.kind != "technique", e.id)):
        why = ""
        if not is_ready(e.status):
            why = f"{e.status or 'not implemented'} in the catalogue"
        elif not active.get(e.injector, False):
            why = f"{e.injector.capitalize()} is not set up here"
        detecting = rules_for(e.id, rules, None) if e.kind == "technique" else []
        out.append({
            "id": e.id, "kind": e.kind, "name": e.name, "tactic": e.tactic, "injector": e.injector,
            "engine": e.engine, "resource_type": e.resource_type, "status": e.status,
            "destructive": e.destructive, "expected_latency_s": e.expected_latency_s,
            "rules": sorted({r["name"] for r in detecting}), "available": not why, "why": why,
            "proof": proof.get(e.id) or {"state": "never", "proof_age_s": None, "last_run": "", "last_run_at": ""},
        })
        if proof_error:   # the matrix unreadable: its proof is unknown, never « never run » (A0)
            out[-1]["proof"] = {"state": "unknown", "proof_age_s": None, "last_run": "", "last_run_at": "",
                                "error": proof_error}
    return out


def blue_cards(vms: list[dict], state: dict, rules: list[dict], *, bench: str) -> list[dict]:
    """The bench's VMs that are enrolled — only those: a VM of the perimeter that is not (bree,
    the VM with a real load) has no card. Each with its zone, its effective mode and what holds
    it, what holds it now, whether the watch sees it, and the rules that apply to it."""
    from eregion_core.inscription import enrollment
    assets, held = _assets(state), _response(state)
    modes, holds = state.get("autonomy_modes") or {}, state.get("autonomy_holds") or {}
    out = []
    for vm in vms:
        verdict = enrollment(vm.get("rg_tags"), vm.get("tags"), bench=bench)
        if not verdict.allowed:
            continue
        rid, name = str(vm["resource_id"]), str(vm.get("name") or "")
        asset = assets.get(rid.lower())
        backend = (asset or {}).get("monitoring_backend") or None
        hold = holds.get(name) or {}
        out.append({
            "resource_id": rid, "name": name, "zone": verdict.zone, "legacy": verdict.legacy,
            "mode": "human_only" if state.get("read_only") else modes.get(name, state.get("autonomy_default") or "human_only"),
            "hold": hold.get("message") or hold.get("reason") or "",
            "read_only": bool(state.get("read_only")),
            "holds_now": held.get(rid.lower(), []),
            "seen": (asset or {}).get("last_seen") or "", "backend": backend or "",
            "rules": len([r for r in rules if r.get("enabled", True)
                          and (backend is None or not r.get("backend") or r["backend"] == backend)]),
        })
    return sorted(out, key=lambda c: (("bench", "twin", "production").index(c["zone"])
                                      if c["zone"] in ("bench", "twin", "production") else 3, c["name"]))


def other_types(catalog: dict[str, Experiment]) -> list[dict]:
    """The catalogue's target types other than a VM: no target of theirs is enrolled yet, and
    Glorfindel reads the activity log and Entra ID only once ID1 sends them to the workspace."""
    types: dict[str, dict] = {}
    for e in catalog.values():
        if e.resource_type != "azure_vm":
            t = types.setdefault(e.resource_type, {"type": e.resource_type, "entries": 0, "implemented": 0})
            t["entries"] += 1
            t["implemented"] += is_ready(e.status)
    return sorted(types.values(), key=lambda t: t["type"])


def glorfindel_card(watch: dict, rules: list[dict], state: dict, watch_refusal: str) -> dict:
    """Glorfindel, at the head of the blue side: never a wire's end, never told the plan."""
    enabled = [r for r in rules if r.get("enabled", True)]
    return {
        "watch": {k: watch.get(k) for k in ("status", "age_s")},
        "gate": watch_refusal,
        "rules": len(enabled), "client_rules": len([r for r in enabled if r.get("layer") == "client"]),
        "backends": sorted({r["backend"] for r in enabled if r.get("backend")}),
        "default_mode": state.get("autonomy_default") or "human_only",
        "read_only": bool(state.get("read_only")),
    }


# What contains a VM or its source (RDW1): a rule whose ceiling allows neither contains nothing alone.
_CONTAINING = frozenset({"isolate_vm", "block_suspicious_ip"})


def expected(e: Experiment, card: dict | None, rules: list[dict], threshold: float | None) -> dict:
    """What to expect from a wire allowed to run — an envelope from the configuration: what
    Glorfindel's guards allow it at most in the target's mode, never a forecast of its decision,
    and no call to the model. ``summary`` is the wire's pill."""
    if e.kind == "fault":
        return {"summary": "nothing disruptive", "rules": [], "latency_s": None,
                "glorfindel": "Glorfindel must neither isolate nor block on this noise (G0, G1); the steady "
                              "state is checked before and after, the return verified."}
    card = card or {}
    backend = card.get("backend") or None
    detecting = rules_for(e.id, rules, backend)
    latencies = [r["expected_latency_s"] for r in detecting if r.get("expected_latency_s")]
    latency = min(latencies) if latencies else e.expected_latency_s
    if not detecting:
        return {"summary": "no rule: blind, expect a miss", "rules": [], "latency_s": None,
                "glorfindel": "No enabled rule of this technique on the target's backend: Glorfindel is "
                              "blind to it. The run should end missed, and the purple loop propose a rule."}
    seen = f"detected ~{_minutes(latency)}" if latency else "detected"
    mode, hold = card.get("mode") or "human_only", card.get("hold") or ""
    gate = f" (confidence ≥ {round(threshold * 100)} %" if threshold is not None else " ("
    # RDW1 (#994): every rule of the technique capped below the containment — the snapshot alone, at most.
    capped = all(r.get("allow") is not None and not set(r["allow"]) & _CONTAINING for r in detecting)
    if card.get("read_only"):
        what, short = "It detects and recommends; nothing is executed (a read-only deployment).", "recommends"
    elif mode == "non_disruptive" and capped:
        what = ("At most a snapshot alone, then a card: the rule's ceiling ("
                + ", ".join(sorted(r["name"] for r in detecting)) + ") leaves the isolation to a human, "
                "from the card, whatever the model's confidence.")
        short = "snapshot alone · card"
    elif mode == "non_disruptive":
        what = ("It may isolate or block alone if every guard passes" + gate + ", a characterized "
                "signal attributed to this VM, telemetry read, draws that agree), then verify on Azure; "
                "otherwise a card naming the guard that held it.")
        short = "may contain alone"
    else:
        what = "A card to judge; a human acts" + (f" — held: {hold}." if hold else ".")
        short = "card"
    if e.destructive is not False:   # destructive, or not declared (A0)
        what += (" A restore is never autonomous: at most "
                 + ("a snapshot" if capped else "an isolation and a snapshot") + ", the restore waits for a human.")
    return {"summary": f"{seen} · {short}", "rules": sorted(r["name"] for r in detecting),
            "latency_s": latency, "glorfindel": what, "mode": mode}


def _minutes(seconds: int | None) -> str:
    if not seconds:
        return "?"
    return f"{round(seconds / 60)} min" if seconds >= 90 else f"{seconds} s"


def plan_view(wires: list[tuple[str, str]], *, catalog: dict[str, Experiment], vms: list[dict],
              state: dict, rules: list[dict], watch_refusal: str, bench: str,
              fault_targets: dict[str, list[str] | None], threshold: float | None,
              targets_error: str = "", orodruin: dict | None = None) -> dict:
    """The plan of the wires drawn: each one judged as Orodruin would judge it now (the shared
    core), with what only Glorfindel's side knows and what to expect; then what the phase (b)
    will check before anything runs. Nothing is launched, nothing is written."""
    from dataclasses import replace

    from eregion_core.inscription import Scope
    cards = {c["resource_id"].lower(): c for c in blue_cards(vms, state, rules, bench=bench)}
    targets = {str(vm["resource_id"]).lower(): Target(str(vm["resource_id"]), vm.get("rg_tags") or {},
                                                       vm.get("tags") or {}) for vm in vms}
    verdicts = judge_plan(wires, targets, catalog=catalog, watch_refusal=watch_refusal,
                          fault_targets=fault_targets,
                          # SEC11 (R-19): the bench named, in the subscription of this process.
                          scope=replace(Scope.for_bench(), sandbox=bench))
    out = []
    for v in verdicts:
        card = cards.get(v.target.lower())
        if not v.code:
            _side_warnings(v, catalog[v.experiment], card, rules)
        row = v.to_dict()
        row["target_name"] = (card or {}).get("name") or v.target.rstrip("/").rsplit("/", 1)[-1]
        if not v.code:
            row["expected"] = expected(catalog[v.experiment], card, rules, threshold)
        out.append(row)
    allowed = [r for r in out if not r["code"]]
    checks = [
        {"ok": not watch_refusal, "text": "Glorfindel's watch live, of these targets"
         + (f" — {watch_refusal}" if watch_refusal else "")},
        {"ok": not targets_error, "text": "targets enrolled, zone read per wire"
         + (f" — {targets_error}" if targets_error else "")},
        {"ok": True, "text": "the catalogue decides what is destructive"},
        orodruin_check(orodruin),
    ]
    return {"wires": out, "checks": checks, "phase": "a",
            "total": {"wires": len(out), "allowed": len(allowed),
                      "refused": len(out) - len(allowed),
                      "estimate_s": sum(r["estimate_s"] or 0 for r in allowed)}}


def _side_warnings(v: Verdict, e: Experiment, card: dict | None, rules: list[dict]) -> None:
    """What only Glorfindel's side knows: the wire stays valid, its pill says it."""
    card = card or {}
    if card.get("holds_now"):
        v.warnings.append({"code": "isolated_now", "text": f"{card.get('name')} is "
                           f"{' and '.join(card['holds_now'])} now: the run would measure that, not the detection"})
    if not card.get("seen"):
        v.warnings.append({"code": "not_seen", "text": "Glorfindel does not see this VM now (deallocated, "
                           "or outside its workspaces): if it does not report once started, the run ends unknown"})
    if e.kind == "technique" and not rules_for(e.id, rules, card.get("backend") or None):
        v.warnings.append({"code": "no_rule", "text": "no enabled rule of this technique on the target's "
                           "backend: Glorfindel is blind to it, the run should end missed"})


def orodruin_check(contract: dict | None) -> dict:
    """Orodruin's contract as it last published it — or unknown here: it checks it again before
    anything runs, whatever this says."""
    if not contract:
        return {"ok": None, "text": "Orodruin: unknown here — it checks its contract before anything runs"}
    codes = ", ".join(contract.get("codes") or [])
    if contract.get("verdict") == "armed":
        return {"ok": True, "text": f"Orodruin: armed at {contract.get('at')} — checked again before anything runs"}
    return {"ok": False, "text": f"Orodruin: passive at {contract.get('at')}"
            + (f" ({codes})" if codes else "") + " — a request would be refused"}


# What « Stop all » stops, and what stays in flight (M-1: docs/design/orodruin-contract.md).
STOP_COMMAND = "make orodruin-kill"
STOP_IN_FLIGHT = (
    "an Annatar Run Command already sent runs to its end on its VM; its atomic's cleanup may not "
    "have run — `annatar run <scenario> --dry-run` shows it, to replay by hand",
    "a Gothmog fault cancelled may leave its VM stopped (az vm start); an execution still "
    "Cancelling is said",
    "a closed window still labels its targets for its grace (15 min)",
)


# STP1 (#2053): a run confined to its dedicated subscription (STS1: ``confinement`` =
# ``stratus-subscription``, its one target ``/subscriptions/<id>``) names it so, never by its id. The
# window's confinement decides, read by ``confinement_of`` (unknown or not a string: none); the
# target's shape alone never does — and within such a window, a target that is not a subscription's
# scope keeps its name: a VM is never said a subscription.
DEDICATED_SUBSCRIPTION = "dedicated subscription"
_SUBSCRIPTION_SCOPE = re.compile(r"/subscriptions/[^/]+", re.IGNORECASE)


def stop_target(window: dict, target) -> str:
    """How « Stop all » names one of a window's targets: its last segment (a VM's name) — or, the
    window confined to its dedicated subscription and the target that subscription's scope,
    ``DEDICATED_SUBSCRIPTION``."""
    t = str(target).rstrip("/")
    if confinement_of(window) == STRATUS_SUBSCRIPTION and _SUBSCRIPTION_SCOPE.fullmatch(t):
        return DEDICATED_SUBSCRIPTION
    return t.rsplit("/", 1)[-1]


def dedicated_enrollment():
    """STP3 (#2060): the dedicated subscription enrolled as the watch reads it — its own code, never a copy
    (glorfindel/engine_exercise.py: ``config``, read from this process's environment, and ``Enrollment``, the
    configured subscription alone, zone bench). A configuration unset, refused or unreadable enrolls nothing: its
    window's target stays Not enrolled, as for the watch it marks nothing. A callable, resource id -> bool."""
    from glorfindel import engine_exercise
    try:
        cfg = engine_exercise.config()
    except Exception:
        return lambda _rid: False
    return (lambda _rid: False) if cfg.refusal else engine_exercise.Enrollment(cfg.subscription)


def engine_runs(cycle: dict, windows: list[dict], dedicated) -> list[str]:
    """CHN1 (#2077): the run of the Stratus engine a cycle filed on no VM is an exercise of — as the watch marked
    it (its ``source`` exercise and its ``exercise_run``: the dedicated subscription, the engine's window, the
    engine as the caller, glorfindel/engine_exercise.py and WHO2), held against that run's window as the watch
    reads it: confined to the dedicated subscription, its one target that subscription enrolled by the watch's
    own code (``dedicated``: ``dedicated_enrollment``), believed, begun by the cycle's signal — its end the
    watch's to read, at the row's own time, which a row read late keeps (never the poller's). [] for any other:
    a cycle on a VM (``covering_runs``, as before), one the watch said real, a window forged on the subscription
    without the watch's mark, or the mark of a run whose window is not the engine's."""
    from eregion_core.exercise import window_refusal
    from eregion_core.run_report import epoch
    run, at = str(cycle.get("exercise_run") or ""), epoch(cycle.get("signal_at"))
    if cycle.get("source") != "exercise" or not run or cycle.get("attribution") != "unattributed" or at is None:
        return []
    for w in windows:
        targets = w.get("targets") if isinstance(w.get("targets"), list) else []
        if (str(w.get("run_id")) == run and len(targets) == 1 and w.get("kind") == "technique"
                and stop_target(w, targets[0]) == DEDICATED_SUBSCRIPTION and dedicated(targets[0])
                and not w.get("refusal") and not window_refusal(w)
                and (start := epoch(w.get("start"))) is not None and start <= at):
            return [run]
    return []


def cycles_by_run(cycles: list[dict], windows: list[dict], dedicated) -> dict[str, list[dict]]:
    """The watch's cycles of each run (``/api/exercises``): on a VM, every window covering it at its signal
    (``covering_runs``, the return channel's rule, the tags); CHN1, filed on no VM, the engine's run the watch
    marked (``engine_runs``)."""
    from eregion_core.exercise import covering_runs
    by_run: dict[str, list[dict]] = {}
    for c in cycles:
        for rid in covering_runs(c["resource_id"], c["signal_at"], windows) + engine_runs(c, windows, dedicated):
            by_run.setdefault(rid, []).append(c)
    return by_run


def detection_target(window: dict | None, detection: dict) -> str:
    """STP3 (#2060): how the Runs view names the resource of a detection on a run's return channel — as
    « Stop all » names the run's window target it is (its case and a final slash aside): ``DEDICATED_SUBSCRIPTION``
    for a run confined to its dedicated subscription; else its own last segment, as written. Only a target of
    the run's window is ever said the subscription: a detection that names another resource keeps its name."""
    rid = str(detection.get("resource_id") or "").rstrip("/")
    for t in (window or {}).get("targets") or []:
        if str(t).rstrip("/").lower() == rid.lower() and stop_target(window, t) == DEDICATED_SUBSCRIPTION:
            return DEDICATED_SUBSCRIPTION
    return rid.rsplit("/", 1)[-1]


def stop_view(windows: list[dict], states: dict[str, str]) -> dict:
    """« Stop all »: the command, what it stops — each window still open, its injector, what it
    runs and its targets (the kill closes them) — what labels its targets still (in its grace),
    and what stays in flight."""
    def row(w):
        return {"run_id": w["run_id"], "injector": str(w.get("injector") or ""),
                "kind": str(w.get("kind") or ""), "experiment": str(w.get("experiment") or ""),
                "request": str(w.get("request") or ""),
                "targets": [stop_target(w, t) for t in w.get("targets") or []]}
    return {"command": STOP_COMMAND,
            "stops": [row(w) for w in windows if states.get(w["run_id"]) == "open"],
            "grace": [row(w) for w in windows if states.get(w["run_id"]) == "grace"],
            "in_flight": list(STOP_IN_FLIGHT),
            "never": "the console revokes nothing: Orodruin's identity is revoked from your machine, "
                     "by the command"}


WIRE_SHAPE = ("a wire is {\"experiment\": <id>, \"target\": <resource id>, \"as_real\": true|false "
              "(optional)}, nothing else")


def read_wires(wires: list) -> list[tuple[str, str, bool]] | str:
    """The wires the browser sent, each read as ``(experiment, target, as_real)`` — or, refused, what
    the route answers in its 400: a wire not of that shape (``WIRE_SHAPE``), or the same pair twice,
    the target's case aside (LEV6b), whatever their boxes — refused here, before the plan is judged,
    so that ``as_real_of`` never folds two boxes into one. The box « as a real incident » is read
    apart: a JSON boolean, never a string nor a number, absent = false (LEV6)."""
    read, seen = [], set()
    for i, raw in enumerate(wires, 1):
        w = {k: v for k, v in raw.items() if k != "as_real"} if isinstance(raw, dict) else raw
        if not (isinstance(w, dict) and set(w) == {"experiment", "target"}
                and all(isinstance(w[k], str) and w[k].strip() for k in w)
                and type(raw.get("as_real", False)) is bool):
            return WIRE_SHAPE
        e, t = w["experiment"].strip(), w["target"].strip()
        if (e, t.lower()) in seen:
            return (f"wire {i}: the same pair twice (its experiment and its target, the target's case "
                    "aside) — nothing is written")
        seen.add((e, t.lower()))
        read.append((e, t, raw.get("as_real", False)))
    return read


def as_real_of(ordered: list[dict], read: list[tuple[str, str, bool]]) -> list[bool]:
    """Each judged wire's box, in the order of the request: found by its pair (the target's case
    aside) — a wire the browser did not send is refused, never given a box (LEV6)."""
    from eregion_core.exercise_request import RequestRefused
    boxes = {(e, t.lower()): real for e, t, real in read}
    try:
        return [boxes[(v["experiment"], str(v["target"]).lower())] for v in ordered]
    except KeyError:
        raise RequestRefused("a judged wire is not one the page sent") from None


def request_view(req, judged: list[dict], plan: dict) -> dict:
    """What the page shows once a request is written: its id, the command that carries it to
    Orodruin, each wire and whether its target's name will be typed there — never here."""
    by_rank = {i: v for i, v in enumerate(judged, 1)}
    return {
        "request": req.id, "at": req.at,
        "command": f"make orodruin-exercise REQUEST={req.id}",
        "wires": [{"rank": w.rank, "experiment": w.experiment, "target": w.target, "as_real": w.as_real,
                   "target_name": by_rank[w.rank].get("target_name") or w.target_name,
                   "typed_name": any(x.get("code") == "typed_name"
                                     for x in by_rank[w.rank].get("warnings") or [])}
                  for w in req.wires],
        "checks": plan.get("checks") or [],
        "stop": {"command": STOP_COMMAND},
    }
