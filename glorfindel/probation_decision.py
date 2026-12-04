"""The reisolation at the first signal in the guest (LEV4, #690; docs/design/levee-probation.md §6.3): a detection
on a VM in probation is decided by the code, never by the model — like AL1's and C2's, at the head of `decide`.

The decision: `isolate_vm`, `decided_by: probation`, `confidence: 0.0`, then the same mode and readiness as
`decide` (`agent._resolve_mode`) and decide's gates in the table's order (POL1, glorfindel/guards.py, PROBATION)
— the executable guard, the signal guardrail, the corroboration of the signal (SEC-A3b: a line the VM writes, no proof from another source for
its target, held), the rule's ceiling (RDW1: `ransomware-disk-write` brought back to the snapshot, its card
proposing the isolation), the attribution, the mode, a VM marked `assets.probation_card` (a card even in
non_disruptive), the breaker of the fleet (DJA1). A gate that holds makes a card, never a silent pass. No
investigation, no draw, no memory (store_cycle leaves out `decided_by: probation`).

What counts as a signal: a detection in the guest dated after the end of the restore job, or the restored OS
disk's creation when it is earlier (the VM booted under the quarantine: a persistence at boot counts). A late
detection of the original incident, dated before, never reisolates: a card with no action. A detection of the
control plane on the VM: always a card `probation_signal`, the isolation approvable in one click (Q13). A
detection of a probation rule after the probation ended: a card with no action, never the model.

Nothing of the probation goes to the model's message: its state lives apart (glorfindel/probation.py).
"""
from __future__ import annotations

from datetime import datetime, timezone

CARD_TYPE = "probation_signal"
REISOLATED_TYPE = "probation_reisolated"
ENDED_TYPE = "probation_ended"
# held_by → its card: the probation's own, except the attribution (never approvable in one click on an anchor VM).
HELD = ("probation_mode", "probation_card", "probation_control_plane", "probation_late", "probation_after_end")


def _epoch(text) -> float | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def _is_probation_rule(signal: dict) -> bool:
    """A detection of a rule that runs only on the VMs in probation (`assets: [probation]`), or of a rule's
    `probation_query` (§6.2): the RulePoller says so in the signal's context."""
    ctx = signal.get("context") if isinstance(signal.get("context"), dict) else {}
    return bool(ctx.get("probation_rule"))


def routed(signal: dict) -> dict | None:
    """The probation this detection is decided under (§6.3), else None. A control-plane detection only when it
    is attributed to the VM (its card filed on the VM itself); an unreadable state is a probation (SEC3). A
    detection of a probation rule after the probation's end: ``{"status": "ended"}`` — decided by the code all
    the same."""
    from glorfindel import probation
    if not isinstance(signal, dict) or signal.get("event") != "detection":
        return None
    rid = str(signal.get("resource_id") or "")
    if "/" not in rid:
        return None
    from glorfindel.agent import _is_control_plane
    ctx = signal.get("context") if isinstance(signal.get("context"), dict) else {}
    if _is_control_plane(signal) and ctx.get("attribution") != "asset":
        return None
    state = probation.in_probation(rid)
    if state is None and _is_probation_rule(signal):
        return {"resource_id": rid, "status": "ended"}
    return state


def moment(signal: dict) -> float | None:
    """The event's own moment (its row's TimeGenerated, else the signal's), as lift_signals reads it."""
    raw = signal.get("raw_signal") if isinstance(signal.get("raw_signal"), dict) else {}
    row = raw.get("first_result_row") if isinstance(raw.get("first_result_row"), dict) else {}
    return _epoch(row.get("TimeGenerated") or signal.get("timestamp"))


def threshold(state: dict) -> float | None:
    """From when a detection counts: the end of the restore job, or the restored OS disk's creation when
    earlier; None when neither can be read (then every detection counts)."""
    inc = (state or {}).get("incident") if isinstance((state or {}).get("incident"), dict) else {}
    found = [x for x in (_epoch(inc.get("job_end")), _epoch(inc.get("os_disk_created"))) if x is not None]
    return min(found) if found else None


def card_only(asset_name: str) -> bool:
    """`assets.probation_card`: a VM whose reisolation is a card, even in non_disruptive (§6.3). The config
    unreadable: a card (a guard only holds)."""
    from glorfindel.config import load_glorfindel_config
    from glorfindel.config_lift import lift_human
    try:
        patterns = load_glorfindel_config().autonomy.probation_card
    except Exception:                                        # noqa: BLE001 — unreadable: the prudent way
        return True
    return lift_human(patterns, asset_name)


def _steps(rid: str) -> list[str]:
    from glorfindel.vm_command import group_and_name
    return [f"If the signal is real: keep the VM in quarantine; the next restore takes a point before the "
            f"incident's start, and its lift is a human's (`glorfindel release {group_and_name(rid)} --yes`).",
            "To check without reisolating: a Run Command under a principal that restores, or SSH from a narrow "
            "source the network group admits (a bastion, a VPN) — port 22 from the Internet is closed.",
            "The original disks stay as evidence: never delete them."]


def _card(d: dict, mode_hold: bool, head: str, asset: str) -> None:
    """The guard `probation_card` (POL1, glorfindel/guards.py), after the mode: held by the mode, the probation's
    card; else a VM marked `assets.probation_card` (§6.3) — its reisolation a card, even in non_disruptive.
    The mode missing (held before it, `guards.MISSING`): the marking reads no mode, its card stays the probation's
    (one click, as in human_only) — `decision` always passes the other keys, sound: the mode alone can be missing."""
    from glorfindel.guards import MISSING
    if mode_hold:
        d["held_by"] = "probation_mode"
        d["escalation_reason"] = f"Reinfection during the probation? {head} {d['escalation_reason']}"
    elif (not d["escalate"] or d.get("held_by") == MISSING) and d["action"] == "isolate_vm" and card_only(asset):
        missing = f" {d['escalation_reason']}" if d["escalate"] else ""      # POL1 (r1): the datum missing said
        d.update(escalate=True, held_by="probation_card",
                 escalation_reason=f"Reinfection during the probation? {head} The VM is marked "
                                   f"`assets.probation_card`: isolate_vm proposed, one click.{missing}")


def decision(state: dict, *, autonomy=None, autonomy_override: str | None = None, readiness_gate=None,
             under: dict | None = None) -> dict:
    """The decision of the code on a detection of a VM in probation (§6.3), as `decide` returns one."""
    from glorfindel import guards, probation
    from glorfindel import agent as a
    signal = state["signal"]
    under = under if under is not None else (routed(signal) or {})
    rid = str(signal.get("resource_id") or "")
    asset = rid.rsplit("/", 1)[-1]
    ctx = signal.get("context") if isinstance(signal.get("context"), dict) else {}
    rule = str(ctx.get("rule_name") or signal.get("ttp") or "a detection")[:160]
    at, since = moment(signal), threshold(under)
    when = datetime.fromtimestamp(at, tz=timezone.utc).isoformat() if at is not None else "its moment unreadable"
    head = f"{rule} at {when} on a VM in probation ({probation.said(under) or 'PROBATION'})."
    mode, gate = a._resolve_mode(signal, autonomy, autonomy_override, readiness_gate)
    d = {"reasoning": "Probation: a decision of the code (LEV4), with no call to the model.", "confidence": 0.0,
         "action": "isolate_vm", "reversible": True, "explanation": head, "escalate": False,
         "escalation_reason": "", "suggested_steps": _steps(rid)}
    mode_hold, ceiling, ceiling_card, breaker = False, {}, False, {}
    if under.get("status") == "ended":
        d.update(action="", escalate=True, held_by="probation_after_end",
                 escalation_reason=f"Detection of a probation rule after its end: {head} No action; human review.")
    elif at is not None and since is not None and at < since:
        d.update(action="", escalate=True, held_by="probation_late",
                 escalation_reason=f"{head} Dated before the end of the restore: a late detection of the original "
                                   "incident, it does not reisolate. Human review.")
    elif a._is_control_plane(signal):
        d.update(escalate=True, held_by="probation_control_plane",
                 escalation_reason=f"{head} A change on the control plane during the probation: never a "
                                   "reisolation alone (Q13) — isolate_vm proposed, one click.")
    else:
        # decide's gates, in the table's order (POL1, glorfindel/guards.py, PROBATION): the executable, the
        # guardrail, the corroboration of the signal (SEC-A3b), the rule's ceiling (RDW1), the attribution, the
        # mode, the probation's card — then the breaker of the fleet (DJA1).
        cycle = guards.run(guards.PROBATION, {
            "decision": d, "signal": signal, "corroboration": state.get("corroboration"), "enquete": None,
            "telemetry_gaps": state.get("telemetry_gaps") or [], "by": "The probation's code", "mode": mode,
            "gate": gate, "head": head, "asset": asset})
        ceiling, mode_hold, breaker = cycle["ceiling"], cycle["mode_hold"], cycle["breaker"]
        if breaker:
            d["escalation_reason"] = f"Reinfection during the probation? {head} {d['escalation_reason']}"
        if not d["escalate"] and d["action"] == "isolate_vm":
            d["explanation"] = f"Reinfection during the probation: {head} Reisolated by the code."
        elif not d["escalate"]:
            d["explanation"] = f"Reinfection during the probation? {head} {d['action']} by the code: the rule's ceiling."
        if ceiling and d["escalate"]:
            d["escalation_reason"] = f"{ceiling['reason']} — {d.get('escalation_reason') or ''}".rstrip(" —")
        loose = ctx.get("attribution") == "unattributed"
        ceiling_card = bool(ceiling) and not loose
    high = "critical" if signal.get("severity") == "critical" else "high"
    return {
        **state,
        "signal": {**signal, "severity": high},
        "reasoning": d["reasoning"], "confidence": 0.0, "action": d["action"], "reversible": True,
        "explanation": d["explanation"], "escalate": d["escalate"],
        "escalation_reason": d.get("escalation_reason", ""), "suggested_steps": d["suggested_steps"],
        "llm_usage": None, "autonomy_mode": mode, "mode_hold": mode_hold, "held_by": d.get("held_by", ""),
        "autonomy_gate": gate, "decision_draws": [], "decided_by": "probation",
        "ceiling": ceiling, "ceiling_card": ceiling_card, "breaker": breaker,
    }


def card_type(state: dict) -> str | None:
    """The card of a probation's decision held (escalate_to_human): `probation_signal`, or None — the gate's
    own (the attribution's, the guardrail's: never the probation's one click on what they hold)."""
    if state.get("decided_by") != "probation":
        return None
    return CARD_TYPE if state.get("mode_hold") or state.get("held_by") in HELD else None


def isolated(state: dict, outcome) -> None:
    """After an isolation of a VM: its probation suspended (§6.5) — the rule stays, the quarantine covers it;
    the reisolation decided by the probation said on a card `probation_reisolated`. Never raises."""
    import logging
    from glorfindel import probation
    signal = state.get("signal") or {}
    rid = str(signal.get("resource_id") or "")
    if state.get("dry_run") or not isinstance(outcome, dict) or outcome.get("status") == "dry_run":
        return
    try:
        p = probation.load(rid)
        if not p or p.get("status") not in ("active", "ending", "pending"):
            return
        probation.suspend(rid, state.get("explanation") or "isolated during the probation")
        if state.get("decided_by") != "probation":
            return
        from glorfindel import escalations
        disks = ", ".join(p.get("original_disks") or []) or "none recorded"
        escalations.record(
            signal_id=signal.get("signal_id", ""), resource_id=rid, action="isolate_vm",
            escalation_type=REISOLATED_TYPE, ttp=signal.get("ttp", ""), severity="high",
            reason=(f"Reinfection during the probation: reisolated by the code. {state.get('explanation') or ''} "
                    f"The original disks of the incident: {disks}. The next lift is a human's (case 6)."),
            rule_name=(signal.get("context") or {}).get("rule_name", ""),
            suggested_steps=_steps(rid))
    except Exception as exc:                                 # noqa: BLE001 — the isolation stands, said
        logging.getLogger(__name__).warning("probation not suspended after the isolation of %s: %s", rid, exc)
