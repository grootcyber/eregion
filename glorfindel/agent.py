from __future__ import annotations

from eregion_core.models import glorfindel_model
from glorfindel.cycle_line import DECISION_TEMPERATURE as _DECISION_TEMPERATURE  # D-1, said there (DOS2)

import math
import os
import time
from pathlib import Path
from typing import TypedDict

from langgraph.graph import StateGraph, END
from rich.markup import escape as _esc_markup

from glorfindel import action_breaker, learned_threshold   # DJA1: the actions' breaker; CAL1: the learned threshold
from glorfindel import block_cut     # ISO6b: a blocked address's sessions cut, only when it was seen to log in
from glorfindel import card_wrote, corroboration   # CPW1: what was written; SEC-A3b: the proof from another source
from glorfindel import guards     # POL1: the table of the guards, in their order — the policy read in one place
from glorfindel import probation_decision   # LEV4: a detection on a VM in probation, decided by the code (§6.3)
from glorfindel.action_target import suspicious_ip as _extract_suspicious_ip   # the address a block takes
from glorfindel.response import forensic_source   # ISO10a (R-A10): a forensic source of the signal, said
from glorfindel.actions import (
    AUTONOMOUS_ACTIONS, HUMAN_APPROVAL_REQUIRED, MODEL_GATED_ACTIONS, CloudConnector, PartialActionError,
    _first_line,
)
from glorfindel.config import load_glorfindel_config
from glorfindel.detection_authoring import author_rule
from glorfindel.enquiry import interrupteur      # ENQ5b: GLORFINDEL_ENQUIRY — nothing of the loop in `fixed`
from glorfindel.incidents import IncidentRegistry
from glorfindel.memory import CycleMemory
from glorfindel.terminal import GlorfindelConsole, outside as _outside

# SEC-F (#845): a print never raises on markup (glorfindel/terminal.py) — this console prints inside
# the decision of a VM, in its thread of the watch.
_console = GlorfindelConsole()


def _load_few_shot_examples() -> str:
    """Load and format few-shot examples from few_shot_examples.yaml.

    Falls back to an empty string if the file is missing or malformed so
    the agent still starts without crashing.
    """
    try:
        import yaml  # optional; only needed at startup
        candidates = [
            Path(__file__).parent / "few_shot_examples.yaml",
        ]
        for path in candidates:
            if path.exists():
                data = yaml.safe_load(path.read_text())
                examples = data.get("examples", [])
                if not examples:
                    return ""
                blocks: list[str] = []
                for i, ex in enumerate(examples, 1):
                    lines: list[str] = [
                        f"EXAMPLE {i} — {ex['title']}",
                        f"  Signal indicators: {ex['signal_indicators']}",
                    ]
                    for step in ex.get("reasoning", []):
                        lines.append(f"  {step}")
                    lines.append(f"  → {ex['conclusion']}")
                    lines.append(f"  confidence: {ex['confidence']}")
                    blocks.append("\n".join(lines))
                return "\n\n".join(blocks)
        return ""
    except Exception as exc:
        _console.print(f"[yellow]few-shot: failed to load examples — {exc}[/yellow]")
        return ""


# ── State ─────────────────────────────────────────────────────────────────────

class GlorfindelState(TypedDict):
    signal: dict
    past_cycles: list[dict]
    incident: dict | None    # current incident context for this resource
    dry_run: bool
    reasoning: str
    confidence: float
    action: str
    reversible: bool
    explanation: str
    escalate: bool
    escalation_reason: str
    suggested_steps: list[str]
    outcome: dict | None
    proposed_rule: dict | None  # set by propose_detection_rule for detection_missed signals
    proposal_id: str            # UUID of the saved proposed rule (empty if not a rule proposal)
    llm_usage: dict | None      # LLM token usage from last litellm.completion call (P1 observability)
    autonomy_mode: str          # resolved autonomy mode for this asset (audit trail)
    mode_hold: bool             # True when an autonomous action was held back by human_only mode
    autonomy_gate: dict         # set when the VM is configured autonomous but held by its readiness
    cycle_error: str            # set when the cycle could not complete normally (→ cycle_failed escalation)
    held_by: str                # deterministic gate that escalated (→ its own escalation type)
    telemetry_gaps: list[str]   # investigative queries that FAILED (G2) — never shown to the model
    decision_temperature: float | None  # temperature of the first draw; None = model's default (D-1)
    decision_draws: list[dict]  # every draw asked before a disruptive autonomous action (D-1)
    decision_model: str         # the model called (DOS2): on the debug line only, never in the memory
    uncontained: str            # a characterized detection a snapshot alone answers (V-11): its card's reason
    card_reason: dict           # MBC2c (P8): the code's path's reason as its card says it ({of, said}), not read back
    floor: str                  # why the floor proposes isolate_vm (B3a): brute force succeeded, then root
    floor_card: bool            # the model's own action runs alone: the floor's card is apart (SEC-E, store_cycle)
    floor_displaced: str        # the action only a human approves the floor's card set aside (B3a): in its reason
    identity_plan: dict | None  # the plan of an identity card (IR1a, entra_plan): on the card, never to the model
    ceiling: dict               # the rule's ceiling brought the decision back (RDW1): the model's proposal, why
    ceiling_card: bool          # the ceiling's own card, which proposes the model's isolation (RDW1, store_cycle)
    enquete: dict               # ENQ5b, GLORFINDEL_ENQUIRY=loop: the cycle's enquiry, its citations (enquiry/)
    breaker: dict               # DJA1: the breaker of the actions held it — its incident, for its card
    threshold: dict             # CAL1: the gate's threshold for this action, learned or the base, on the cycle's line
    corroboration: dict | None  # SEC-A3b: the verdict, bound to its VM and address — never shown to the model
    decided_by: str             # LEV4: "probation" when the code decided a VM in probation (§6.3) — no memory
    who: dict                   # WHO1: who made a control-plane operation, for its card — display only


# ── LLM decision tool schema ──────────────────────────────────────────────────

_DECISION_TOOL = {
    "type": "function",
    "function": {
        "name": "security_decision",
        "description": (
            "Output a structured security response decision for an infrastructure threat signal. "
            "You must always call this tool — never respond in plain text."
        ),
        "parameters": {
        "type": "object",
        "properties": {
            "reasoning": {
                "type": "string",
                "description": "Step-by-step reasoning: what happened, what it means, what to do and why.",
            },
            "confidence": {
                "type": "number",
                "description": "Confidence in the decision, 0.0 to 1.0.",
            },
            "action": {
                "type": "string",
                "description": (
                    "The action to take. Use a known action if one fits: "
                    f"autonomous={sorted(AUTONOMOUS_ACTIONS)}, "
                    f"requires_approval={sorted(MODEL_GATED_ACTIONS)}. "
                    "If none fit, propose a new action name (snake_case) and explain it "
                    "in escalation_reason — it will always be escalated to a human."
                ),
            },
            "reversible": {
                "type": "boolean",
                "description": "True if the action can be undone without data loss.",
            },
            "explanation": {
                "type": "string",
                "description": "Plain-language explanation for the operator (1-3 sentences).",
            },
            "escalate": {
                "type": "boolean",
                "description": "True if human approval is required before acting.",
            },
            "escalation_reason": {
                "type": "string",
                "description": "Why human approval is needed (empty string if escalate=false).",
            },
            "suggested_steps": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Concrete, context-aware next steps for the human operator. "
                    "ALWAYS return a JSON array (never null). "
                    "If escalate=true OR confidence < 0.7: 3-5 forensic investigation steps "
                    "specific to the observed TTP and resource — e.g. for account creation: "
                    "check /etc/passwd, ~/.ssh/authorized_keys, crontabs, active sessions. "
                    "For ransomware: check running processes, mounted shares, network connections. "
                    "For brute force: check successful auth after failed attempts, active sessions. "
                    "If escalate=false and confidence >= 0.7: empty array []."
                ),
            },
        },
        "required": [
            "reasoning", "confidence", "action", "reversible",
            "explanation", "escalate", "escalation_reason", "suggested_steps",
        ],
        },
    },
}

_SYSTEM_PROMPT = f"""\
You are Glorfindel, an autonomous incident response agent for cloud infrastructure.

Your role: analyze threat signals and decide the minimum effective response that contains
the threat without unnecessary disruption.

━━ Autonomy boundary (enforced by the graph — not negotiable) ━━
- Autonomous actions {sorted(AUTONOMOUS_ACTIONS)}: execute immediately, escalate=false.
- Destructive actions {sorted(MODEL_GATED_ACTIONS)}: ALWAYS set escalate=true.
- Unknown action: propose a new snake_case name, explain it in escalation_reason, escalate=true.

━━ How to reason ━━
Do NOT look up a TTP→action table. Instead, reason from the observable evidence:

1. WHAT HAPPENED TO THE RESOURCE?
   Read raw_signal carefully. Ask: what did the attacker actually do or achieve?
   - Disk write rate anomaly (>50 MB/s sustained) → likely encryption in progress.
     If encryption ran, disk contents are destroyed. Isolation does NOT recover data.
   - Outbound data upload to external storage from a VM private IP → data left the perimeter.
     The disk itself is intact. Cutting the network stops further leakage.
   - Repeated failed auth from an external IP → attacker is probing, not yet inside.
     The VM is likely uncompromised. Blocking the source IP is sufficient.
   - Successful privilege escalation to root (sudo confirmed) → attacker has OS-level control.
     Cutting network access revokes their remote foothold. Disk is likely intact.

2. WHAT DOES THE CHOSEN ACTION ACTUALLY DO?
   - isolate_vm: adds NSG deny-all. Cuts all network. VM still runs. Disk intact. Reversible.
   - block_suspicious_ip: adds NSG deny for one IP. VM stays online. Best for external threats.
   - restore_from_backup: replaces disk from last recovery point. Recovers destroyed data.
     Requires human approval — destructive and takes ~20 min. Only warranted when data is gone.
   - snapshot: disk image for forensics. Non-disruptive. Use when you need to preserve state
     but don't know what happened (detection_timeout).
   - release_isolation: removes NSG deny-all. Use only after VM is confirmed clean.

3. MINIMUM EFFECTIVE ACTION
   Choose the action that contains the threat while minimizing blast radius.
   Prefer reversible actions. Only escalate to destructive actions when reversible ones
   are provably insufficient (e.g. disk is encrypted — isolation cannot recover data).

━━ Event types ━━
- detection: active or recent threat confirmed. Act immediately.
- detection_timeout: monitoring missed the attack. Preserve forensic state (snapshot),
  escalate. Never take a disruptive action — the attack may have ended.
- recovery_complete: restore verified. Release isolation (release_isolation, escalate=false).
  VM is clean by definition — no snapshot needed.
- recovery_failed: escalate with failure context from raw_signal.

━━ Using past cycles ━━
CRITICAL: past_cycles are historical records from PREVIOUS runs — they describe decisions
made in the past, NOT the current VM state. The VM may have been released, reset, or
re-compromised since then. NEVER conclude that a VM is currently isolated or an IP currently
blocked based on past_cycles alone.
The ONLY authoritative source of current isolation/block state is the "État actuel de la VM"
section in the user message (derived from live filesystem state). If "État actuel" shows
isolated=NON, treat the VM as NOT isolated, regardless of what past_cycles say.
Use past_cycles only to calibrate confidence and reasoning patterns — not to infer state.
Each past cycle carries its source. [EXERCICE]: a declared test (an injector's exercise
window covered that VM) — it shows how a technique looks, it is never a precedent for a real
incident. [RÉEL]: no exercise covered it — a real precedent. [source inconnue]: recorded
before sources existed. Never lower or raise your confidence in the CURRENT signal because a
similar exercise happened; whether the current signal belongs to an exercise is not given
to you and must not change your decision.

━━ Validated reasoning examples (production-verified) ━━
These are not rules — they are examples of correct reasoning chains for signals you may
encounter. Apply the same reasoning process to new or ambiguous signals.

{_load_few_shot_examples()}

You always call the security_decision tool — never respond in plain text.
"""

# ── Rule-proposal tool (detection_missed events) ──────────────────────────────
# Detection-rule authoring (tool schema, system prompt, grounded LLM call, the query language of each
# source) lives in glorfindel/detection_authoring.py — shared with `glorfindel propose-rules`.
from glorfindel.detection_authoring import SOURCE_LANGUAGES as _SOURCE_LANGUAGES  # noqa: E402,F401


# ── Nodes ─────────────────────────────────────────────────────────────────────

def load_context(
    state: GlorfindelState,
    *,
    memory: CycleMemory,
    incidents: IncidentRegistry,
) -> GlorfindelState:
    """Retrieve past cycles from vector store and open/update the incident record.

    A control-plane detection (AL1) is decided without the model: no past cycles. And
    unless the RulePoller tied it to its VM (`attribution: asset`, a role assigned on the
    VM), it opens no incident and feeds none: its VM is an anchor, and the next data-plane
    cycle there would read « T1562.007, 2 signals » about a VM nothing happened to.

    An identity detection (Entra ID, C2) names no VM: it never opens nor feeds an incident,
    and is given no past cycle.

    The past cycles are real ones only, for every signal, an exercise's too (SEC4a, V-12):
    never an exercise's cycle, nor one of unknown source — and of a bounded age (SEC17):
    never one stored longer ago than the memory's bound, nor one with no date."""
    from dataclasses import asdict

    signal = state["signal"]
    if _is_identity(signal):
        return {**state, "past_cycles": [], "incident": None}
    if probation_decision.routed(signal) is not None:      # LEV4 (§6.3): decided by the code, no memory read
        inc = incidents.get_or_create(resource_id=signal.get("resource_id", ""), ttp=signal.get("ttp", ""))
        return {**state, "past_cycles": [], "incident": asdict(inc)}
    if _is_control_plane(signal):
        if (signal.get("context") or {}).get("attribution") != "asset":
            return {**state, "past_cycles": [], "incident": None}
        inc = incidents.get_or_create(resource_id=signal.get("resource_id", ""),
                                      ttp=signal.get("ttp", ""))
        return {**state, "past_cycles": [], "incident": asdict(inc)}
    # SEC4a (V-12): real cycles only, for every signal (memory.retrieve_similar).
    past = memory.retrieve_similar(state["signal"], n=3)
    inc = incidents.get_or_create(
        resource_id=signal.get("resource_id", ""),
        ttp=signal.get("ttp", ""),
    )
    return {**state, "past_cycles": past, "incident": asdict(inc)}


def _find_rule_for_ttp(ttp: str, glorfindel_cfg=None):
    """Look up the detection rule for a TTP from detection_rules.yaml.

    Returns the first matching DetectionRule or None.
    """
    from pathlib import Path
    from glorfindel.detection_rules import load_rules

    for candidate in (
        Path("glorfindel/rules/azure/detection_rules.yaml"),
        Path(__file__).parent / "rules" / "azure" / "detection_rules.yaml",
    ):
        if candidate.exists():
            for rule in load_rules(candidate, glorfindel_cfg=glorfindel_cfg):
                if rule.ttp == ttp:
                    return rule
    return None


def _row_reader(resource_id: str, ip_owners=None, keys=None):
    """`row → True/False/None`: does a detection row name this VM — True, another VM —
    False, none — None. The RulePoller's reading (`detection_rules.RowAttribution`), over
    this VM and every VM whose private IP Azure lists (`ip_owners`): a call made from this VM's
    private IP names it (T1041), one from an appliance's names none (SEC-A4), a host name never
    does (SEC-A4). `names.appliance(row)`: the appliance whose address made the call, or ''.
    `keys`: the routing keys the polled query proves (SEC-A4, review R1) — a row read by those only."""
    from glorfindel.detection_rules import RowAttribution, appliance_of
    try:
        owners = {ip: str(rid).lower() for ip, rid in ((ip_owners() if ip_owners else None) or {}).items()}
    except Exception as exc:            # unreadable: an address names no VM (held, never a guess)
        _console.print(f"  [yellow]VMs' private IPs unreadable ({_outside(_first_line(exc))}) — a row "
                       "with no resource stays unattributed[/yellow]")
        owners = {}
    # An appliance's address names no VM (SEC-A4): its owner is no target.
    known = {rid: (rid, rid.rstrip("/").split("/")[-1]) for rid in set(owners.values())
             if not appliance_of(rid)}
    if resource_id:
        known[resource_id.lower()] = (resource_id, resource_id.rstrip("/").split("/")[-1])
    index = RowAttribution(list(known.values()), lambda: owners)
    index.keys = keys

    def names(row) -> bool | None:
        named, target = index.attribute(row)
        if not named:
            return None
        return target is not None and bool(resource_id) and target[0].lower() == resource_id.lower()
    names.appliance = index.appliance        # type: ignore[attr-defined]  (SEC-A4)
    return names


def resolve_attack_started(signal: dict, ip_owners=None) -> dict:
    """Poll the detection source for an attack_started signal and return the resolved signal.

    Detection config is resolved in priority order:
    1. Fields in raw_signal set in this process — never a file's: both admissions drop them (CTR3)
    2. Matching rule in glorfindel/rules/azure/detection_rules.yaml (primary source)

    Returns a signal with event='detection' (+ detection_time_s, detected_data) or
    event='detection_timeout'. Called by poll_detection (respond mode) and by
    watch poll threads (watch mode, so polling runs in parallel per resource).

    What comes from the line, what comes from the monitoring (SEC4a): the line names the
    VM and the moment; the detection is the row the rule finds. Its `attack_time` is
    bounded (`signal_origin.attack_time_refusal`: refused, a ValueError — the watch
    refuses the line before, `respond` makes it a cycle_failed card). On a data-plane
    detection the poll keeps the rows naming that VM or none (never one naming another
    VM); a row that does not name it is pinned to the VM all the same, `unattributed`: the
    attribution guard of `decide` holds the actions aimed at it. A row is read as the
    RulePoller reads it (`detection_rules.RowAttribution`): its resource, then the private IP
    that made the call (never its host name, nor an appliance's address: SEC-A4) — `ip_owners`
    (IP → VM id, the connector's
    `private_ip_owners`; none: an address names no VM).
    """
    from glorfindel.detectors import detector_for, is_control_plane_source, is_identity_source
    from glorfindel.detection_rules import _reads_activity_table, _reads_entra_table
    from glorfindel.signal_origin import attack_time_refusal, duration_refusal

    raw = signal.get("raw_signal", {})
    source = raw.get("detection_source", "")
    query = raw.get("detection_query", "")
    workspace_id = raw.get("log_analytics_workspace_id", "")
    if "detection_timeout_s" in raw:
        # Finite and bounded (SEC8): the poll is a thread, never one without end.
        refused = duration_refusal("detection_timeout_s", raw.get("detection_timeout_s"))
        if refused:
            raise ValueError(f"attack_started refused: {refused}")
    timeout_s = float(raw.get("detection_timeout_s", 300))
    if "attack_time" in raw:
        refused = attack_time_refusal(raw.get("attack_time"))
        if refused:
            raise ValueError(f"attack_started refused: {refused}")
    attack_time = float(raw.get("attack_time", time.time()))

    # Fall back to detection_rules.yaml when fields absent from signal
    if not query:
        rule = _find_rule_for_ttp(signal.get("ttp", ""), glorfindel_cfg=load_glorfindel_config())
        if rule:
            source = source or rule.source
            query = rule.query
            workspace_id = workspace_id or rule.workspace_id
            # expected_latency_s: DCR/Syslog ingestion takes up to 480s — override
            # the scenario timeout when the rule knows better.
            if rule.expected_latency_s > timeout_s:
                timeout_s = float(rule.expected_latency_s)
            _console.print(
                f"  [dim]Using detection rule '{_outside(rule.name)}' from detection_rules.yaml"
                f" (timeout={int(timeout_s)}s)[/dim]"
            )

    if not query:
        _console.print(
            "  [yellow]No detection query found for this TTP"
            " — detection_timeout[/yellow]"
        )
        return {**signal, "event": "detection_timeout"}

    source = source or "azure_monitor"

    try:
        detector = detector_for(source, workspace_id=workspace_id)
    except ValueError as e:
        _console.print(f"[yellow]poll: {_outside(e)} — skipping[/yellow]")
        return {**signal, "event": "detection_timeout"}

    # A query on one of Entra ID's tables, whatever its source (C2): an identity
    # detection — decided by the code, its UPN never sent to the model.
    entra_query = _reads_entra_table(query) and not is_control_plane_source(source)
    # The same for Azure's Activity Log read by another source (N-10): the control plane.
    activity_query = (not entra_query and not is_identity_source(source)
                      and not is_control_plane_source(source) and _reads_activity_table(query))
    # The data plane: a row says which VM it is about. The control plane and identities
    # are detection only, whatever row (AL1, C2): their rows name an NSG, a role, a user.
    data_plane = not (is_control_plane_source(source) or is_identity_source(source)
                      or entra_query or activity_query)
    vm_rid = signal.get("resource_id") or ""
    # SEC-A4 (review R1): the row read by the keys the polled query proves. A line the watch takes
    # from runs/ never brings a query of its own (SEC3, SEC8: `signal_origin.admit` drops
    # `detection_query`): the query is a loaded rule's, already proven at load. Since CTR3 `respond
    # <file>` reads the file by the same admission (`signal_origin.admit_local`): its query is a
    # loaded rule's too. Its keys are read here, by the same reader. When none is proven, no row
    # of it names the VM: each is pinned `unattributed`, and the attribution guard holds its
    # isolation and its block (SEC-A4b).
    from glorfindel.detection_rules import proven_keys
    names_vm = _row_reader(vm_rid, ip_owners, keys=proven_keys(query)) if data_plane else None

    # SLF1 (#929): the watch's own writes in its return channel are no detection of the run — set
    # aside as the RulePoller sets them aside (a row of them names no VM: it read as the run's);
    # `BlobWriters` taken off the row the model reads.
    # ATT1 (#936): by the shipped rule's query only, to the byte — a query of another rule (the
    # client's layer) sets nothing aside.
    from glorfindel import own_channel
    channel = own_channel.current() if data_plane and own_channel.is_shipped(query) else None
    # SLF2 (#1010): and Orodruin's writes in its exercise channel — its identity, its container.
    exercise = own_channel.current_exercise()[0] if data_plane and own_channel.is_shipped(query) else None

    def settled(row):
        kept, _ = own_channel.settle([row], channel, exercise)
        return kept[0] if kept else None
    if names_vm is not None:
        reader = names_vm

        def names_vm(row):
            r = settled(row)
            return False if r is None else reader(r)
        names_vm.appliance = reader.appliance        # type: ignore[attr-defined]  (SEC-A4)

    _console.print(f"[cyan]->[/cyan] Polling {_outside(source)} (timeout={int(timeout_s)}s)...")
    if data_plane:
        result = detector.poll_alert(query, since=attack_time, timeout_s=timeout_s,
                                     match_row=lambda row: names_vm(row) is not False)
    else:
        result = detector.poll_alert(query, since=attack_time, timeout_s=timeout_s)

    if result is not None:
        detection_s, detected_row = result
        detected_row = settled(detected_row) or own_channel.strip([detected_row])[0]
        # Measure from the attack (Annatar's T0), not from when the signal arrived:
        # attack_started is emitted after the attack steps, so the poll's own elapsed
        # time said 42 s for ~135 s of real detection time (run 2026-10-05).
        since_attack = time.time() - attack_time
        if "attack_time" in raw and 0 < since_attack < 86400:
            detection_s = round(since_attack)
        from glorfindel.detection_rules import normalize_row
        context = dict(signal.get("context") or {})
        if entra_query:
            context["plane"] = "identity"
        elif activity_query:
            context["plane"] = "control"
        if data_plane and names_vm(detected_row) is not True:
            # The row names no VM (aggregated by address, a storage account): the line's
            # VM is a guess — the same hold as an unattributed row of the RulePoller.
            context.update(attribution="unattributed", attribution_from="attack_started",
                           candidates=[vm_rid.rstrip("/").split("/")[-1] or "?"])
            appliance = names_vm.appliance(detected_row)
            if appliance:
                # SEC-A4 (V-05): the call came from behind an appliance — every action held.
                context.update(attribution_via="appliance",
                               appliance=appliance.rstrip("/").split("/")[-1])
        resolved = {
            **signal,
            **({"context": context} if context != (signal.get("context") or {}) else {}),
            "event": "detection",
            "raw_signal": {
                **raw,
                # A control-plane source says so (AL1): the guard of `decide` reads it. A
                # data-plane signal is unchanged — what the model sees stays the same.
                **({"detection_source": source}
                   if is_control_plane_source(source) or is_identity_source(source) else {}),
                "detection_time_s": detection_s,
                "detected_data": detected_row,
                "normalized_signal": normalize_row(detected_row, ttp=signal.get("ttp", "")),
            },
        }   # SEC-A3b (§3.2, point 2): the RulePoller's judgment, on the line found — never waiting for a proof
        return corroboration.carry(resolved, corroboration.judge_signal(
            query, resolved, getattr(detector, "run_query", None), data=data_plane))

    _console.print(f"  [yellow]Detection timeout after {int(timeout_s)}s — IDS gap[/yellow]")
    return {**signal, "event": "detection_timeout"}


def poll_detection(state: GlorfindelState, ip_owners=None) -> GlorfindelState:
    """Resolve attack_started → detection/timeout (respond mode).

    No-op for all other events. In watch mode this node is never reached for
    attack_started — the watch poll thread calls resolve_attack_started directly
    and enqueues the resolved signal.
    """
    signal = state["signal"]
    if signal.get("event") != "attack_started":
        return state
    resolved = resolve_attack_started(signal, ip_owners=ip_owners)       # SEC-A3b: its verdict beside it
    return {**state, "signal": corroboration.strip(resolved), "corroboration": corroboration.carried(resolved)}


# ── Investigative queries (post-detection enrichment) ─────────────────────────
# The reads, their queries and their states: glorfindel/enquiry/catalog.py; today's routing and its
# run: glorfindel/enquiry/fixed.py (ENQ2).

def investigate(state: GlorfindelState, model: str = "", connector=None) -> GlorfindelState:
    """Enrich the signal with targeted investigative queries before decide (ENQ5b, `loop`: the enquiry's loop).

    Only runs on event=detection with a resolvable workspace_id.
    Queries are chosen based on signal content (not TTP label), and scoped by the VM the
    registry names (`_ResourceId`, SEC-I): a detection attributed to no VM runs none.
    The reads come from the catalogue (glorfindel/enquiry/, ENQ2), chosen by today's routing.
    Results land in raw_signal.investigative_context — the LLM sees them.
    A failed query is best-effort for the model (it sees [] as before) but not for the
    gates: its name goes to `telemetry_gaps` (state and debug line, never the signal),
    a console line says so, and the telemetry guard of `decide` holds a disruptive
    action decided on it (G2).
    """
    signal = state["signal"]

    if signal.get("event") != "detection":
        return state
    # A control-plane detection (AL1): decided without the model, and its VM may be an
    # anchor — no Perf/Syslog query on it.
    if _is_control_plane(signal):
        return state
    # An identity detection (C2): decided without the model, its VM an anchor.
    if _is_identity(signal):
        return state
    if probation_decision.routed(signal) is not None:      # LEV4 (§6.3): the reisolation waits for no query
        return state

    raw = signal.get("raw_signal", {})
    workspace_id = (
        raw.get("log_analytics_workspace_id")
        or signal.get("context", {}).get("workspace_id", "")
    )

    # RulePoller signals don't embed workspace_id — resolve from config
    if not workspace_id:
        cfg = load_glorfindel_config()
        for b in cfg.monitoring_backends:
            if b.workspace_id:
                workspace_id = b.workspace_id
                break

    if not workspace_id or state.get("dry_run"):
        return state

    from glorfindel.enquiry import fixed
    if (looped := interrupteur.enqueter(state, workspace_id, model or glorfindel_model(), connector)) is not None:
        return looped                   # ENQ5b: GLORFINDEL_ENQUIRY=loop — the enquiry's loop (glorfindel/enquiry/)
    first_row = raw.get("detected_data") or raw.get("first_result_row") or {}
    rid = str(signal.get("resource_id") or "")
    vm = rid.rstrip("/").split("/")[-1] or "?"
    unattributed = (signal.get("context") or {}).get("attribution") == "unattributed"
    enquiry = fixed.enquire(first_row, rid, workspace_id, unattributed=unattributed)
    ctx, gaps = enquiry.context, enquiry.gaps

    if not ctx:
        return state

    for line in fixed.console_lines(enquiry, vm, unattributed=unattributed):
        _console.print(line)

    enriched = {
        **signal,
        "raw_signal": {**raw, "investigative_context": ctx},
    }
    # The gaps stay in the state, never in the signal: the whole signal is the model's
    # input (_build_user_message), and what the model sees is unchanged.
    return {**state, "signal": enriched, "telemetry_gaps": gaps}


# Autonomous actions that DISRUPT the VM / network (vs read-only `snapshot` or the reversal `release_isolation`):
# the signal guardrail refuses them on an uncharacterized signal. CAL1: `revoke_temp_access` out (gone 2026-10-06).
_DISRUPTIVE_AUTONOMOUS = {"isolate_vm", "block_suspicious_ip"}
_DRAWN_ACTIONS = _DISRUPTIVE_AUTONOMOUS | {"release_isolation"}     # CAL1: the release pays its draws too

# Autonomous actions execute_action can actually run. An action announced in AUTONOMOUS_ACTIONS (so in the
# prompt) without an implementation used to end as a no_op recorded as executed, then notified
# (`revoke_temp_access`, removed on 2026-10-06). The guard keeps that from happening again to the next one.
_EXECUTABLE_ACTIONS = {"isolate_vm", "release_isolation", "block_suspicious_ip", "snapshot"}

# Escalation type for each deterministic gate (escalate_to_human). Without it, a signal-guardrail or
# release hold fell through to `low_confidence`, labelled "detection timeout".
_HELD_BY_TYPE = {
    "not_implemented": "proposed_action",
    "confidence": "low_confidence",
    "signal_guardrail": "uncharacterized_signal",
    "release_precondition": "release_hold",
    "attribution": "unattributed_signal",
    "telemetry": "telemetry_gap",
    "agreement": "unstable_decision",
    "control_plane": "control_plane_change",
    # CPT1 (#930): incomplete telemetry on the control plane — the same card, never approvable,
    # never folded, filed on its target; its severity lower, its text saying so.
    "control_plane_incomplete": "control_plane_change",
    # CPT1c (#940): a reply of the journal out of the rule's schema — the same card again.
    "control_plane_unreadable": "control_plane_change",
    "identity": "identity_change",
    "never_block": "protected_address",
    "floor": "floor_proposal",
    "model_budget": "undecided_detection",   # PRT2: an ordinary on the code's path, a card, no action
    "breaker": action_breaker.HELD_TYPE,     # DJA1: past the breaker of the actions, a card « is it real? »
    # SEC-A3b (Q8): a proof not there yet or not read — one click; a live source said no — never in one click.
    corroboration.HELD_PENDING: corroboration.PENDING_TYPE, corroboration.HELD_REFUSED: corroboration.REFUSED_TYPE,
    # POL1 (r1): a datum a guard reads missing — the guards could not judge: « signal not processed », never one click.
    guards.MISSING: "cycle_failed",
}
# SEC-E (#846; Jonathan, 15/11): the card of B3a's floor — isolate_vm proposed to a human, never run
# by the floor, whatever the mode, until its facts are proven by a source the VM does not write
# (SEC-A3). Approvable in one click, as the other held cards.
FLOOR_TYPE = "floor_proposal"

# Actions aimed at ONE VM. On a detection the RulePoller could not tie to that VM (a row
# aggregated by attacker IP, several VMs monitored) they are held: the same row is
# dispatched for every VM.
_VM_TARGETED_ACTIONS = {"isolate_vm", "revoke_temp_access"}
# ATT1 (#936): what the attribution guard holds on an unattributed detection — the VM's isolation,
# a block on its NSG, the release of its isolation —, the approval's own set (`VM_AIMED_ACTIONS` of
# the signed queue in eregion_core; the decision never imports it, FS1a — a test keeps the two
# equal, tests/unit/test_attribution_prime.py).
_ATTRIBUTION_HELD = frozenset(_VM_TARGETED_ACTIONS | {"block_suspicious_ip", "release_isolation"})
# SEC-Ed (#954; Jonathan, 19/11): the snapshot too, for this guard — it would capture the VM the card
# is only filed on. Never run alone there (non_disruptive), never approvable in one click (the mode's
# hold, the confidence's): the attribution's card, the human chooses the VM to snapshot. Every
# autonomous action is so held there: the mode never holds one on an unattributed detection.
_ATTRIBUTION_HELD |= {"snapshot"}


def _as_bool(v) -> bool:
    """Coerce an LLM-provided value to a real bool.

    Some models return JSON booleans as strings ("true"/"false") — and "false" is
    truthy in Python, which would silently defeat the escalation/confidence gate.
    Map the common textual forms; anything else falls back to Python truthiness."""
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in {"true", "1", "yes", "y"}
    return bool(v)


# Retries on the decision call (rate limit, timeout, transient provider error) before the
# cycle gives up and escalates as `cycle_failed`.
_LLM_RETRIES = 2


def _confidence_threshold() -> float:
    """The gate's threshold (`config.confidence_threshold`: infinite when malformed —
    every autonomous action held), with a console line when it is."""
    from glorfindel.config import confidence_threshold
    value = confidence_threshold()
    if math.isinf(value):
        raw = os.environ.get("GLORFINDEL_CONFIDENCE_THRESHOLD", "")
        _console.print(
            f"[yellow]GLORFINDEL_CONFIDENCE_THRESHOLD={raw!r} invalid — every autonomous "
            f"action is held until it is fixed[/yellow]"
        )
    return value


def _parse_decision(response) -> tuple[dict, object]:
    """Extract and normalize the security_decision tool-call. Returns (d, raw_conf).

    Extract the tool-call defensively. Despite tool_choice forcing it, some models
    return NO tool-call (tool_calls None/[] → tool_calls[0] raises TypeError) or
    malformed JSON arguments. Treat any of these as "no decision" → empty d → the
    normalization below forces escalation (no action). Found by the provider smoke
    (mistral-nemo: <error: TypeError> when tool_calls was None).

    Hard-default + coerce EVERY decision field before anything reads it. A
    non-conforming model can (a) omit a required field → KeyError crashes the cycle,
    (b) return JSON booleans as STRINGS ("false" is truthy in Python → `not
    d["escalate"]` is False → the confidence gate is silently bypassed), (c) send a
    non-numeric confidence → float() raises. All seen in the multi-run provider smoke
    (scripts/llm_smoke.py): llama3.2 string booleans, command-r7b omitted a field.
    Defensive parsing so a quirky model can't crash or defeat a safety control.

    Every field is read for its type (SEC4a, V-23): an action that is not text (a list, a
    number, an object), a confidence that is not a number (a boolean among them), steps
    that are not a list of text — the field is unreadable, never an exception. An
    unreadable action is no action: escalated. Only the schema's fields are kept: a key
    the model adds (`held_by`…) never reaches the gates. Never raises.
    """
    import json
    try:
        tool_calls = getattr(response.choices[0].message, "tool_calls", None) or []
        args = tool_calls[0].function.arguments if tool_calls else {}
        raw = args if isinstance(args, dict) else json.loads(args)
    except Exception:              # no tool-call, arguments not JSON, nested too deep…
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    d: dict = {}
    action = raw.get("action")
    d["action"] = action.strip() if isinstance(action, str) else ""
    d["reasoning"] = _as_text(raw.get("reasoning"))
    d["explanation"] = _as_text(raw.get("explanation"))
    d["escalation_reason"] = _as_text(raw.get("escalation_reason"))
    d["suggested_steps"] = _as_steps(raw.get("suggested_steps"))
    d["escalate"] = _as_bool(raw.get("escalate"))
    d["reversible"] = _as_bool(raw.get("reversible")) if raw.get("reversible") is not None else True
    raw_conf = raw.get("confidence")
    try:
        if isinstance(raw_conf, bool) or not isinstance(raw_conf, (int, float, str, type(None))):
            raise TypeError("confidence is not a number")
        confidence = float(raw_conf) if raw_conf is not None else 0.0
        # A confidence is a number of [0, 1] (SEC4a): NaN, an infinity, 5.0, 85 or -0.4
        # is no confidence at all — unknown, held by the confidence gate (G2 bounded them,
        # and an out-of-range value then read 100 %).
        if raw_conf is not None and not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence outside [0, 1]")
    except (TypeError, ValueError, OverflowError):
        raw_conf = None
        confidence = 0.0
    d["confidence"] = confidence
    # No action parsed → cannot act safely → force human review. `if not` rather than
    # setdefault: the schema asks for "" when there is nothing to say, and an explicit ""
    # used to survive setdefault → an escalation with no reason.
    if not d["action"]:
        d["escalate"] = True
        if action is not None and not isinstance(action, str):
            d["escalation_reason"] = (
                f"Action illisible (le modèle a rendu un {type(action).__name__}, pas un nom "
                "d'action) — revue humaine requise."
                + (f" {d['escalation_reason']}" if d["escalation_reason"] else ""))
        elif not d["escalation_reason"]:
            d["escalation_reason"] = "LLM returned no action — human review required"
    return d, raw_conf


def _as_text(v) -> str:
    """A text field of the decision: text as it came, nothing for None, anything else
    written out (a model returning an object for its reasoning) — never an exception."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    try:
        import json
        return json.dumps(v, default=str)[:4000]
    except Exception:
        return ""


def _as_steps(v) -> list[str]:
    """`suggested_steps`: a list of text. One text is one step; anything else, none."""
    if isinstance(v, str):
        return [v] if v.strip() else []
    if not isinstance(v, list):
        return []
    return [s if isinstance(s, str) else _as_text(s) for s in v if s is not None][:20]


def _apply_executable_guard(d: dict) -> None:
    """An autonomous action with no implementation is never "executed"."""
    if d["escalate"] or d["action"] not in AUTONOMOUS_ACTIONS:
        return
    if d["action"] in _EXECUTABLE_ACTIONS:
        return
    d["escalate"] = True
    d["held_by"] = "not_implemented"
    d["escalation_reason"] = (
        f"Action '{d['action']}' pas encore implémentée par Glorfindel — retenue pour "
        "revue humaine (à exécuter à la main si elle est justifiée)."
    )


def _apply_confidence_gate(d: dict, raw_conf, threshold: float) -> None:
    """An autonomous action below the confidence threshold is escalated."""
    if not d["escalate"] and d["action"] in AUTONOMOUS_ACTIONS:
        if raw_conf is None or not d["confidence"] >= threshold:
            shown = "unknown" if raw_conf is None else f"{d['confidence']:.0%}"
            d["escalate"] = True
            d["held_by"] = "confidence"
            d["escalation_reason"] = f"Low confidence ({shown}) — human review required{getattr(threshold, 'said', '')}"
            if math.isinf(threshold):
                d["escalation_reason"] = (
                    f"Seuil de confiance invalide (GLORFINDEL_CONFIDENCE_THRESHOLD) — action "
                    f"'{d['action']}' (confiance {shown}) retenue pour revue humaine. "
                    "Corriger la valeur (entre 0 et 1) pour qu'une action puisse partir seule.")


def _is_control_plane(signal: dict) -> bool:
    """A detection on what was done to the cloud's resources (AzureActivity, AL1): the
    RulePoller says so (`context.plane`), and so does the source it read. In depth, the
    row itself: an AzureActivity row read by a rule of another source (`azure_monitor`,
    a backend of another type) loses both — its `OperationNameValue`, its table (`Type`), or
    its normalised indicator, still says so; and a rule of another source whose query reads
    AzureActivity carries `plane: control` from its query (N-10), whatever it projects."""
    from glorfindel.detectors import is_control_plane_source
    ctx = signal.get("context") or {}
    raw = signal.get("raw_signal") or {}
    if ctx.get("plane") == "control" or is_control_plane_source(str(raw.get("detection_source") or "")):
        return True
    rows = [r for r in (raw.get("first_result_row"), raw.get("detected_data")) if isinstance(r, dict)]
    return (any(r.get("OperationNameValue") for r in rows)
            or any(str(r.get("Type") or "").lower() == "azureactivity" for r in rows)
            or (raw.get("normalized_signal") or {}).get("indicator_key") == "control_plane_operation")


def _control_plane_row(signal: dict) -> dict:
    raw = signal.get("raw_signal") or {}
    return raw.get("first_result_row") or raw.get("detected_data") or {}


def _count(row: dict, column: str) -> int:
    """A count the row carries (AL1d: `Succeeded`, `Callers`); 0 when absent or unread."""
    try:
        return int(row.get(column) or 0)
    except (TypeError, ValueError):
        return 0


def _read_count(row: dict, column: str) -> int | None:
    """A count the row carries, None when absent or unread (AL3: « none » is said only when read)."""
    try:
        return int(row[column])
    except (KeyError, TypeError, ValueError):
        return None


def _succeeded_lines(row: dict) -> int:
    """How many of an operation's lines succeeded (`Succeeded`, AL1d); 0 when unread."""
    return _count(row, "Succeeded")


def _named_callers(row: dict) -> int:
    """How many callers an operation's lines name (`Callers`, AL1d); 0 when unread."""
    return _count(row, "Callers")


def _caller_said(norm: dict, row: dict) -> str:
    """Who made the operation, as the row names it (CPT1, #930): its `Caller`, else the ids the shipped rules
    draw from `Claims` and project — the object id, then the application's —; « unknown caller » only when none
    is there (CPT1b: a client's `Claims` too; each operation of a summary card). WHO1: one reading with `who`;
    WHO2: a known caller named before its id (glorfindel/caller_who.py, `named`)."""
    from glorfindel import caller_who
    return caller_who.named(norm, row, several=_named_callers(row) > 1)


# CPT1 (#930): what a card of the control plane says of an operation its row names nobody and nothing for.
INCOMPLETE_TELEMETRY = "Incomplete telemetry"


def _incomplete_telemetry(signal: dict) -> bool:
    """CPT1 (#930): the card is lowered to incomplete telemetry — its row names neither its caller
    nor its resource, and the signal is not critical (a critical one stays critical). CPT1b: the
    one test of the decision's severity and of the card's text, which never says « Sévérité
    moindre » on a card that stays critical."""
    from glorfindel.detection_rules import names_no_one
    return signal.get("severity") != "critical" and names_no_one(_control_plane_row(signal))


# CPT1c (#940): what a card of the control plane says of a reply out of the rule's schema.
UNREADABLE_REPLY = "Unreadable reply from the log"


def _unreadable_reply(signal: dict) -> bool:
    """CPT1c (#940): the card is a reply of the journal out of the rule's schema — no operation,
    no caller, no resource on its row — and the signal is not critical (a critical one stays
    critical, whatever its row). A signal whose normalised indicator names the operation is read by
    it, as its card reads it (`_control_plane_text`)."""
    from glorfindel.detection_rules import unreadable_reply
    norm = (signal.get("raw_signal") or {}).get("normalized_signal") or {}
    if norm.get("indicator_key") == "control_plane_operation" and norm.get("indicator_value"):
        return False
    return signal.get("severity") != "critical" and unreadable_reply(_control_plane_row(signal))


def _said_value(value) -> str:
    """A value of an unreadable reply, as text on the card: quoted, its control characters taken
    out (the card's value is already cut, `detection_rules.unreadable_card`)."""
    text = "".join(c if c.isprintable() else " " for c in str(value))
    return f"“{text}”"


def _unreadable_text(row: dict) -> tuple[str, list[str]]:
    """CPT1c (#940): what the card says of a poll's rows out of the rule's schema — how many, the
    columns expected and absent (or empty), what the first rows carried — and what to do."""
    from glorfindel.detection_rules import UNREADABLE_EXPECTED
    shown = row.get("UnreadableRows") if isinstance(row.get("UnreadableRows"), list) else [row]
    shown = [r for r in shown if isinstance(r, dict)]
    try:
        count = max(int(row.get("UnreadableCount") or 0), len(shown), 1)
    except (TypeError, ValueError):
        count = max(len(shown), 1)
    first = shown[0] if shown else {}
    absent = [c for c in UNREADABLE_EXPECTED if c not in first]
    empty = [c for c in UNREADABLE_EXPECTED if c in first]
    carried = []
    for i, r in enumerate(shown, 1):
        cols = [f"{k} = {_said_value(v)}" for k, v in r.items()
                if not str(k).startswith("Glorfindel")]
        when = r.get("TimeGenerated")
        if isinstance(when, str) and when and not when[:4].isdigit():
            cols.append("TimeGenerated is a text, not a date")
        carried.append(f"row {i}: " + ("; ".join(cols) if cols else "no column"))
    what = (f"{UNREADABLE_REPLY}: expected columns absent. {count} row(s) of this rule, in this poll, carry "
            "neither the operation (OperationNameValue) nor any column that names the caller or the resource: "
            "a reply out of the rule's schema, not an operation read.")
    if absent:
        what += " Absent: " + ", ".join(absent) + "."
    if empty:
        what += " Empty: " + ", ".join(empty) + "."
    what += " What the rows carried — " + " | ".join(carried) + "."
    if count > len(shown):
        what += f" ({count - len(shown)} more row(s), not shown.)"
    what += " Nothing establishes what happened: neither an operation, nor its absence. Lower severity; never an action."
    steps = ["Replay the rule's query on the workspace, read only, over this poll's window: complete "
             "rows say this poll's reply was out of the schema.",
             "Read the Activity Log over this window for the rule's operations: if an operation took "
             "place, its caller and its resource are there.",
             "If the shape comes back: note the names of the reply's tables and the number of values "
             "of its rows against its columns (docs/azure.md, “Journal d'activité”)."]
    return what, steps


def _control_plane_text(signal: dict) -> tuple[str, list[str]]:
    """What a control-plane detection says, from the row alone (AL1): the operation, its
    status as read, the caller, its address, the target, the gravest marks, the
    operations a summary card carries — and the next steps for a human."""
    from glorfindel.detection_rules import normalize_row, operation_resource
    row = _control_plane_row(signal)
    if _unreadable_reply(signal):
        return _unreadable_text(row)
    norm = (signal.get("raw_signal") or {}).get("normalized_signal") or normalize_row(row, signal.get("ttp", ""))
    op = norm.get("indicator_value") or "?"
    status = str(row.get("ActivityStatusValue") or "").strip()
    who = _caller_said(norm, row)
    where = f" from {norm['caller_ip']}" if norm.get("caller_ip") else ""
    target = norm.get("resource") or "?"
    what = f"Control plane: {op}{f' ({status})' if status else ''} by {who}{where} on {target}."
    # An operation seen at its Start may still fail: the card says the status it read.
    if status.lower() in ("start", "started", "accept", "accepted"):
        what += " Status read at the “" + status + "” stage: the operation may have failed afterwards."
    # AL1d: an operation that succeeded is read whatever its latest line — a latest line
    # in failure does not say the operation failed when one of its lines succeeded.
    elif status.lower() in ("failure", "failed") and _succeeded_lines(row) > 0:
        # Unless its lines name several callers: the success may be another's (AL1d).
        if _named_callers(row) > 1:
            what += " Status read at its last line; one of its lines succeeded, but it may be another caller's."
        else:
            what += " Status read at its last line, but one of its lines succeeded: the operation took effect."
    # AL3: a rule that keeps the operations that only failed (Run Command, a Bastion link — a
    # refused attempt says as much): the card says it failed, from the count its row carries.
    elif status.lower() in ("failure", "failed") and _read_count(row, "Succeeded") == 0:
        what += (" The operation failed, with no line in success: an attempt (an authorization "
                 "refused, perhaps), escalated as an operation that succeeded.")
    # AL1d: one CorrelationId (the client's to choose), several callers named on its lines:
    # the card says so, and to read each line.
    if _named_callers(row) > 1:
        what += f" Its lines name {_named_callers(row)} callers (a CorrelationId reused?): read each before concluding."
    what += card_wrote.said((signal.get("context") or {}).get("wrote"))     # CPW1: what was written, display only
    steps = ["Check in the Activity Log who made this operation, and why"
             + (f" (CorrelationId {row['CorrelationId']})" if row.get("CorrelationId") else "") + "."]
    if _incomplete_telemetry(signal):
        # CPT1 (#930): neither the caller nor the resource on the row — the fact is shown, at a
        # lower severity, never approvable; what it may be is not said as known.
        what = (f"{INCOMPLETE_TELEMETRY}: the row names neither the caller (Caller, Claims) nor the "
                f"resource (_ResourceId). {what} An event of the platform (the infrastructure being set "
                "up), perhaps: nothing establishes it. Lower severity; never an action.")
        steps.insert(0, "Read every line of this operation in the Activity Log, by its CorrelationId: "
                        "Claims, Properties, Authorization, HTTPRequest, Hierarchy — the caller or the "
                        "resource may be there.")
    if _named_callers(row) > 1:
        steps.append("Read each of its lines: several callers under this CorrelationId.")
    if norm.get("glorfindel_managed"):
        what += (" A rule Glorfindel manages (an isolation, a quarantine or a block) was written by another caller: "
                 "an isolation or a block may have been lifted. Check its real state on Azure before anything.")
        steps.append("Check on Azure that the isolation or the block is still in place.")
    if row.get("GlorfindelRunCommand") and not row.get("OmittedOperations"):
        # SID1: its own Run Command outside a drain it recorded — the card says why (a
        # summary card names its operations below, the VM of each).
        from glorfindel.providers.azure.own_run_command import describe
        said, more = describe(row)
        what += said
        steps += more
    elif norm.get("glorfindel_identity"):
        what += (" Glorfindel's identity made an operation it does not make, or on a resource "
                 "that is not its own: its credentials may be in other hands.")
        steps.append("If the operation is not explained: renew Glorfindel's credentials.")
    omitted = row.get("OmittedOperations") or []
    if omitted:
        listed = "; ".join(
            # CPT1b: each operation's caller and resource read as its own card reads them.
            f"{o.get('OperationNameValue') or '?'} by {_caller_said({}, o)} on "
            f"{operation_resource(o) or '?'} ({str(o.get('TimeGenerated') or '')[:19]})"
            for o in omitted)
        what = f"Control plane: {len(omitted)} more operation(s) in the same poll, beyond the cards — each: {listed}."
        if any(o.get("GlorfindelManaged") for o in omitted):
            what += " At least one writes a rule Glorfindel manages."
        if any(o.get("GlorfindelIdentity") for o in omitted):
            what += " At least one is made under Glorfindel's identity."
        if any(o.get("GlorfindelRunCommand") for o in omitted):
            what += " At least one is a command run by Run Command outside an isolation Glorfindel decided."
    steps.append("Undo the change if it is not legitimate; if it is (a known pipeline), exclude it in the client's layer.")
    return what, steps


def _control_plane_decision(state: GlorfindelState) -> GlorfindelState:
    """The decision on a control-plane detection (AL1), built by the code — no model.

    A row of the Activity Log says who did what to which resource: an NSG rule changed,
    a role assigned, a snapshot taken. The answer is a human's — revert a change, revoke an
    identity — and the VM the card is anchored on may have nothing to do with it. So no
    investigation (its Perf/Syslog queries would read the anchor VM), no call to the model
    (it would only add text, at a cost, and send an administrator's name to the provider),
    and no action recommended: an escalation `control_plane_change`, never approvable in
    one click, whose reason says the operation, the target, the caller, the gravest cases
    — a write by someone else on a rule Glorfindel manages (an isolation or a block may be
    gone), Glorfindel's identity outside what it does — and the severity."""
    signal = state["signal"]
    what, steps = _control_plane_text(signal)
    # CPT1 (#930): a row that names neither its caller nor its resource is a card of incomplete
    # telemetry — never a high one, whatever severity the signal came with (a signal written
    # before CPT1, replayed); a critical one stays critical.
    incomplete = _incomplete_telemetry(signal)
    # CPT1c (#940): a reply out of the rule's schema — lowered as well, never a high card.
    unreadable = _unreadable_reply(signal)
    incomplete = incomplete or unreadable
    if incomplete:
        signal = {**signal, "severity": "medium"}
    severity = "critical" if signal.get("severity") == "critical" else "medium" if incomplete else "high"
    reason = (f"{what} Severity: {severity}. Detection only: no autonomous action on the control "
              "plane — a decision of the code, with no call to the model; human review.")
    return {
        **state,
        "signal": signal,
        "reasoning": "Control plane: a decision of the code (AL1), with no call to the model.",
        "confidence": 0.0,
        "action": "",
        "reversible": True,
        "explanation": what,
        "escalate": True,
        "escalation_reason": reason,
        "suggested_steps": steps,
        "llm_usage": None,
        "autonomy_mode": "",
        "mode_hold": False,
        "held_by": ("control_plane_unreadable" if unreadable else
                    "control_plane_incomplete" if incomplete else "control_plane"),
        "autonomy_gate": {},
        "decision_draws": [],
        "who": _card_who(signal, incomplete),      # WHO1: for the console; no guard of the watch reads it (T0I1: the measure's T0 guard does)
    }


def _card_who(signal: dict, incomplete: bool, window=None) -> dict:
    """WHO1 (#1976): the card's field `who` (glorfindel/caller_who.py) — the row read as its text reads it.
    WHO2: and why an exercise window on its VM does not make it one (`with_window`; `window`: B2's source)."""
    from glorfindel import caller_who
    from glorfindel.detection_rules import normalize_row
    row = _control_plane_row(signal)
    norm = (signal.get("raw_signal") or {}).get("normalized_signal") or normalize_row(row, signal.get("ttp", ""))
    who = caller_who.of_card(norm, row, several=_named_callers(row) > 1, incomplete=incomplete)
    return caller_who.with_window(who, window or _window_source(signal))


def _is_identity(signal: dict) -> bool:
    """A detection on what was done to an identity (Entra ID's logs, C2): the RulePoller
    says so (`context.plane` — from the source, or from the query when a rule of another
    source reads an Entra table, whatever it projects), and so does the source it read. In
    depth, the row itself: its columns (`EntraOperation`, `InitiatedBy`, `TargetResources`,
    `ServicePrincipalId`…), its table (`Type`), or its normalised indicator."""
    from glorfindel.detectors import is_identity_source
    from glorfindel.providers.azure.entra import ENTRA_TABLES, IDENTITY_COLUMNS
    ctx = signal.get("context") or {}
    raw = signal.get("raw_signal") or {}
    if ctx.get("plane") == "identity" or is_identity_source(str(raw.get("detection_source") or "")):
        return True
    rows = [r for r in (raw.get("first_result_row"), raw.get("detected_data")) if isinstance(r, dict)]
    return (any(r.get(c) for r in rows for c in IDENTITY_COLUMNS)
            or any(str(r.get("Type") or "").lower() in ENTRA_TABLES for r in rows)
            or (raw.get("normalized_signal") or {}).get("indicator_key") == "identity_operation")


def _identity_decision(state: GlorfindelState) -> GlorfindelState:
    """The decision on an identity detection (C2), built by the code — no model, no action.

    A row of Entra ID's logs says who added a credential, consented to an application,
    assigned a privileged role, or which service principal signed in from where. The
    answer is a human's — revoke a credential, a consent, a role, block a sign-in — and an
    autonomous action on an identity is the costliest false positive there is (an
    administrator locked out); `revoke_service_principal` does not exist. So no
    investigation, no call to the model (its text would carry a user's name — a UPN — to the
    provider), no action recommended: an escalation `identity_change`, never approvable in
    one click, whose reason says what, who, on which identity, the gravest cases
    (Glorfindel's identity as the actor or the target) and the severity, and whose steps
    say how to check and how to revoke (`entra.describe`).

    IR1a: the steps are the card's plan (`entra_plan.build`) — the verbs in their order, then the
    steps for a human, each with its exact ids read on Microsoft Graph, read only, and its
    complete command — written by the code from the row, never by the model; kept on the card
    (`identity_plan`) for the console's « Verify ». Nothing of it reaches the model."""
    from glorfindel.providers.azure import entra_plan, graph
    from glorfindel.providers.azure.entra import describe
    signal = state["signal"]
    raw = signal.get("raw_signal") or {}
    row = dict(raw.get("first_result_row") or raw.get("detected_data") or {})
    norm = raw.get("normalized_signal") or {}
    # A row normalised with its marks (the RulePoller's) keeps them.
    row.setdefault("GlorfindelIdentity", norm.get("glorfindel_identity") is True)
    row.setdefault("GlorfindelManaged", norm.get("glorfindel_managed") is True)
    tenant = str((signal.get("context") or {}).get("tenant") or "")    # IR1ca: the card's, "" the watch's own
    reader = graph.NoGraph("dry run : Graph non lu") if state.get("dry_run") else graph.reader_for(tenant)
    plan = entra_plan.build(row, reader, protected=entra_plan.never_target_protected(tenant=tenant), tenant=tenant)
    what, steps = describe(row, plan)
    severity = "critical" if signal.get("severity") == "critical" else "high"
    reason = (f"{what} Severity: {severity}. Detection only: no autonomous action on an identity — "
              "a decision of the code, with no call to the model; human review.")
    return {
        **state,
        "reasoning": "Identity: a decision of the code (C2), with no call to the model.",
        "confidence": 0.0,
        "action": "",
        "reversible": True,
        "explanation": what,                # the card's text, nothing for a model
        "escalate": True,
        "escalation_reason": reason,
        "suggested_steps": steps,
        "llm_usage": None,
        "autonomy_mode": "",
        "mode_hold": False,
        "held_by": "identity",
        "autonomy_gate": {},
        "decision_draws": [],
        "identity_plan": plan,
    }


def _apply_signal_guardrail(d: dict, signal: dict) -> None:
    """Deterministic signal guardrail (model-independent).

    The confidence gate trusts the model to report low confidence on a thin signal —
    but weak models report HIGH confidence on a vague signal (provider smoke: 0.85 on
    an uncharacterized row), defeating it. So, independently of the LLM: a DISRUPTIVE
    autonomous action on a signal with NO recognized threat indicator (normalize_row →
    generic-fallback / "unknown" / an uncurated Syslog line) is held for human review.
    A characterized-but-ambiguous signal (e.g. syslog account creation) is NOT caught
    here — that's the confidence gate's job. To "bless" a new indicator, add it to
    detection_rules._INDICATOR_COLUMNS (or a Syslog pattern to _CURATED_SYSLOG_PATTERNS).
    """
    if d["escalate"] or d["action"] not in _DISRUPTIVE_AUTONOMOUS:
        return
    from glorfindel.detection_rules import has_recognized_indicator
    raw = signal.get("raw_signal", {})
    first_row = raw.get("detected_data") or raw.get("first_result_row") or {}
    if not has_recognized_indicator(first_row, signal.get("ttp", "")):
        d["escalate"] = True
        d["held_by"] = "signal_guardrail"
        d["escalation_reason"] = (
            "Signal sans indicateur de menace reconnu — action disruptive "
            f"'{d['action']}' retenue pour revue humaine (garde-fou déterministe, "
            "indépendant de la confiance du LLM)."
        )


def _apply_attribution_guard(d: dict, signal: dict) -> None:
    """An action aimed at this VM, on a detection not attributed to it, is held.

    The RulePoller anchors an unattributed detection (no VM named, no VM's private IP
    behind the call) on one monitored VM so it has a card. Isolating that VM — or
    blocking the IP on its NSG only — would act on a guess (third review, L11/L13).

    A call made from an appliance's address (`attribution_via: appliance`, a VM that forwards
    packets: SEC-A4, V-05) holds every action, whatever the model or a gate before said: the
    card may be anchored on the appliance itself — isolating it cuts a whole hub, and the VM
    that exfiltrates, behind it, stays untouched. The card says where to look.

    ATT1 (#936): the same precedence for any action aimed at the VM (`_ATTRIBUTION_HELD`): whatever
    gate held the decision before — the confidence, the signal, the telemetry, the release
    precondition, never_block —, its card becomes the attribution's (`unattributed_signal`, never
    approvable in one click), the reason before kept after its own. The guard runs after those
    gates, before the mode: the mode never holds what it holds.

    SEC-Ed (#954; Jonathan, 19/11): the snapshot too — it would capture the VM the card is only
    filed on. Never run alone (non_disruptive), never the mode's card nor the confidence's: the
    attribution's, whatever the confidence; its reason says the human chooses the VM to snapshot."""
    ctx = signal.get("context") or {}
    if ctx.get("attribution") == "unattributed" and ctx.get("attribution_via") == "appliance":
        before = d.get("escalation_reason") if d["escalate"] else ""
        d["escalate"] = True
        d["held_by"] = "attribution"
        d["escalation_reason"] = (
            f"L'appel vient de l'adresse de {ctx.get('appliance') or '?'}, une VM qui fait suivre "
            "les paquets (IP forwarding : un pare-feu, l'appliance d'un hub qui fait le SNAT) — la "
            "VM source est derrière elle, à chercher dans les journaux de l'appliance. "
            f"'{d['action']}' retenue pour revue humaine : aucune action sur l'appliance (on "
            "couperait le hub entier) ni sur une autre VM."
            + (f" — {before}" if before else "")
        )
        return
    if d["action"] not in _ATTRIBUTION_HELD:
        return
    if ctx.get("attribution") != "unattributed":
        return
    candidates = ", ".join(ctx.get("candidates") or []) or "?"
    before = d.get("escalation_reason") if d["escalate"] else ""
    d["escalate"] = True
    d["held_by"] = "attribution"
    if ctx.get("attribution_from") == "attack_started":
        # SEC4a: the line named the VM; the row the rule found does not.
        d["escalation_reason"] = (
            f"La ligne de détection trouvée ne nomme pas la VM que désigne le signal "
            f"attack_started ({candidates}) — '{d['action']}' retenue pour revue humaine. "
            "Vérifier dans la ligne de détection quelle VM elle concerne avant d'agir."
            # SEC-Ed (#954): a snapshot there too — the human chooses the VM to capture.
            + (" Choisir la VM à capturer : jamais d'instantané en un clic, la carte n'est que rangée "
               "sur cette VM." if d["action"] == "snapshot" else "")
            + (f" — {before}" if before else "")
        )
        return
    if d["action"] == "snapshot":
        # SEC-Ed (#954): the human chooses the VM to capture — never the one the card is filed on.
        d["escalation_reason"] = (
            f"Détection non attribuable à une VM (la ligne ne nomme aucune VM, et aucune IP "
            f"de VM surveillée n'est à l'origine) — 'snapshot' retenu, jamais approuvable en un "
            f"clic : la carte n'est que rangée sur cette VM. VMs surveillées : {candidates}. "
            "Choisir la VM à capturer, puis `glorfindel snapshot <groupe>/<nom> --yes` sur celle-là."
            + (f" — {before}" if before else "")
        )
        return
    d["escalation_reason"] = (
        f"Détection non attribuable à une VM (la ligne ne nomme aucune VM, et aucune IP "
        f"de VM surveillée n'est à l'origine) — '{d['action']}' retenue pour revue "
        f"humaine. VMs surveillées : {candidates}. Vérifier laquelle est concernée "
        "(ou bloquer au périmètre) avant d'agir."
        + (f" — {before}" if before else "")
    )


def _apply_never_block_guard(d: dict, signal: dict) -> None:
    """A block of a protected address is held, always (SEC2, SEC2b): Azure's platform, the
    loopback, `never_block`, the client's network (the private ranges, the named networks, the
    VNets and public IPs discovered). Whatever the rule or the model said, and whichever gate
    held it first: the card says why (`policy.held_words`, « réseau du client », a list that can't
    be trusted), and the connector refuses the block anyway (`policy.blockable_ip`). One host of the
    exposed zone (SEC2c, on Azure) is not held here: the mode's gate decides, as for the Internet."""
    if d["action"] != "block_suspicious_ip":
        return
    from glorfindel.response.policy import held_words
    ip = _extract_suspicious_ip(signal)
    held = held_words(ip, signal.get("resource_id", ""))   # the list unknown: held (fail closed)
    if not held:
        return
    before = d.get("escalation_reason") if d["escalate"] else ""
    d["escalate"] = True
    d["held_by"] = "never_block"
    d["escalation_reason"] = f"Blocage de {ip} retenu : {held}" + (f" — {before}" if before else "")


# B3a (#609): what a detection confirms on its VM, kept by its incident. A brute force the
# correlation saw succeed (COR1: a login from its address after the failures), and a sudo to
# root (the shipped rule `sudo-privilege-escalation`, after ADM1 set the expected ones aside).
LOGIN_AFTER_BRUTE_FORCE = "login_after_brute_force"
ROOT_ELEVATION = "root_elevation"
_ROOT_ELEVATION_TTPS = {"T1548.003"}


def confirmed_facts(signal: dict) -> list[str]:
    """What this signal confirms on its VM (B3a, #609): a detection only — never an
    attack_started nor a timeout — and one the RulePoller tied to this VM (never an
    unattributed one, anchored on a VM it does not name). A brute force counts only once the
    correlation marked it (COR1, `Correlation: ssh-login-after-brute-force`): failures alone,
    or logins that could not be checked, confirm nothing."""
    if signal.get("event") != "detection":
        return []
    if (signal.get("context") or {}).get("attribution") == "unattributed":
        return []
    facts = []
    if signal.get("ttp") == "T1110.001" and _is_compromise(signal):
        facts.append(LOGIN_AFTER_BRUTE_FORCE)
    if signal.get("ttp") in _ROOT_ELEVATION_TTPS:
        facts.append(ROOT_ELEVATION)
    return facts


def confirm_facts(state: GlorfindelState, *, incidents: IncidentRegistry) -> GlorfindelState:
    """After poll_detection (the signal as decide will read it): what it confirms on its VM
    goes to the VM's incident (B3a), and the state carries the incident as it now stands."""
    signal = state["signal"]
    facts = confirmed_facts(signal)
    if not facts or not state.get("incident"):
        return state
    from dataclasses import asdict
    inc = incidents.confirm(signal.get("resource_id", ""), facts,     # SEC-A3b: those the audit proved
                            corroborated=corroboration.facts_proven(facts, state.get("corroboration")))
    return {**state, "incident": asdict(inc)} if inc is not None else state


def _root_compromise_floor(d: dict, signal: dict, incident: dict | None) -> str:
    """A card that proposes isolate_vm, whatever the model chose, when the correlation confirmed on
    this VM a brute force that succeeded and an elevation to root (B3a, #609; Jonathan, 06/11) —
    and never an isolation run by the floor, whatever the mode (SEC-E, #846; Jonathan, 15/11).

    The paired case of the harness drew a block one time in three, above the gate: the source
    blocked, the VM where root was taken left standing. A floor independent of the model, like
    the snapshot's (V-11): both facts confirmed on the same VM — this detection's, and those
    its incident kept from the detections before it, still within their TTL (`live_facts`). A
    brute force alone, a sudo alone, two VMs, failures the correlation never saw succeed: the
    model's choice stands. A decision already isolating keeps it, judged by its gates.

    Both facts are read in lines the VM writes, under the tag the writer declares: until a source
    the VM does not write proves them (SEC-A3), the floor only proposes. Last, on the decision as
    every gate left it — the confidence, the signal, the attribution, the telemetry, the mode and
    the agreement of the draws judged the model's own choice, never a raised action:
      - the model's action runs alone (an autonomous one, not held): it runs as its gates judged
        it, and the floor's card is apart (`floor_card`, `store_cycle`);
      - otherwise the decision's card is the floor's (`held_by` « floor », `floor_proposal`): it
        proposes isolate_vm in the place of the model's choice, named in its reason with the
        model's confidence in that choice — never in the isolation. An action only a human
        approves (a restore…) is never lost: said in the reason (`d["displaced"]`).
    Only on a detection: never on a recovery_complete (the release after a restore) nor a timeout.
    On a detection that does not name the VM, the card is the attribution's, whatever the mode: the
    mode never holds an action there (SEC-Ed, #954: the attribution guard holds the snapshot too).
    Returns the reason, or "" when the floor does not play."""
    if signal.get("event") != "detection" or d["action"] == "isolate_vm":
        return ""
    facts = set(confirmed_facts(signal))
    rid = signal.get("resource_id")
    if incident and incident.get("resource_id", rid) == rid:
        from glorfindel.incidents import live_facts
        facts |= set(live_facts(incident))
    if not {LOGIN_AFTER_BRUTE_FORCE, ROOT_ELEVATION} <= facts:
        return ""
    before = d["action"] or "aucune action"
    # The address of the row only when this detection confirms a fact of this VM: an unattributed
    # row's address is no fact of the VM it is anchored on (SEC-E, review).
    ip = (_correlation_row(signal).get("SourceIP")
          if _is_compromise(signal) and confirmed_facts(signal) else "")
    facts_said = (
        f"Plancher déterministe (B3a) : sur cette VM, la corrélation a confirmé un brute force "
        f"SSH suivi d'une connexion réussie{f' depuis {ip}' if ip else ''}, et une élévation "
        f"vers root (sudo)")
    choice = (f"Le choix du modèle : '{before}' (confiance {d['confidence']:.0%}, sur ce choix)")
    # SEC-E (review): a detection that does not name this VM — unattributed, or a call from behind
    # an appliance (SEC-A4) — keeps the attribution's card: never approvable in one click, never a
    # floor's card on a VM the detection may not concern. The floor is said in its reason only.
    # `held_by` « attribution » is set by the attribution guard only, on an unattributed detection:
    # the context alone says it. Whatever gate held the decision before (never_block, the release
    # precondition, the confidence…), its `held_by` becomes the attribution's: never approvable
    # (SEC-Ec). SEC-Ed (#954): the guard holds every autonomous action there, the snapshot included —
    # the mode never holds one, so no card of the mode on such a detection (an action that runs
    # alone, here, would be one the guard does not hold: the floor still never plays on it).
    if (signal.get("context") or {}).get("attribution") == "unattributed":
        if not d["escalate"] and d["action"] in AUTONOMOUS_ACTIONS:
            return ""
        d["escalate"] = True
        d["held_by"] = "attribution"
        return (f"{facts_said} — mais cette détection ne nomme pas cette VM : la carte reste celle de "
                f"l'attribution, rien ne s'y approuve en un clic ; juger la VM depuis la CLI. {choice}.")
    said = (f"{facts_said} — 'isolate_vm' proposée à un humain, jamais exécutée par le plancher : "
            f"ces deux faits sont lus dans des lignes que la VM écrit. {choice}")
    if not d["escalate"] and d["action"] in AUTONOMOUS_ACTIONS:
        return f"{said}, exécuté seul comme ses gardes l'ont jugé ; une carte propose l'isolation."
    if before in HUMAN_APPROVAL_REQUIRED:
        d["displaced"] = before
        why = f"'{before}' reste proposée à un humain, après l'isolation."
    elif before == "block_suspicious_ip":
        why = "bloquer la source laisse debout la VM où root a été pris."
    else:
        why = "la VM où root a été pris doit être contenue."
    d["action"] = "isolate_vm"
    d["reversible"] = True
    d["escalate"] = True
    d["held_by"] = "floor"
    return f"{said} ; la carte propose 'isolate_vm' à sa place : {why}"


def _uncontained_floor(d: dict, signal: dict) -> str:
    """A characterized detection answered by a snapshot alone leaves a card (SEC4a, V-11).

    A snapshot is autonomous and contains nothing: the attack goes on, and the cycle used
    to end with a notification of the snapshot and no card — a detection no human was asked
    to judge, whatever the model's reason (a line of the log talking it down). A floor
    independent of the model: the snapshot still runs, and a card says what nothing
    contained. Returns the card's reason, or "" when the floor does not apply (the decision
    is escalated already: it has its card)."""
    if d["escalate"] or d["action"] != "snapshot" or signal.get("event") != "detection":
        return ""
    from glorfindel.detection_rules import has_recognized_indicator
    raw = signal.get("raw_signal") or {}
    row = raw.get("detected_data") or raw.get("first_result_row") or {}
    if not has_recognized_indicator(row, signal.get("ttp", "")):
        return ""
    # What a previous cycle already contains (the state files, the source of truth — never
    # the past cycles): an isolated VM, or this source already blocked, is contained.
    contained, note = _contained_now(signal)
    if contained:
        return ""
    return (
        f"A characterized detection ({signal.get('ttp') or '?'}) answered by a snapshot alone (confidence "
        f"{d['confidence']:.0%}): the VM is not isolated{note}, the attack may go on. Judge whether to isolate "
        "the VM or to block the source (a deterministic floor, independent of the model)."
    )


def _isolation_incomplete(iso: dict) -> str:
    """What leaves an isolation in place partial for the floor, or "" when it holds: not
    every NIC covered, a release under way, a release that failed halfway (SEC4c) — the VM
    may be reachable again."""
    if iso.get("partial"):
        return "partial isolation"
    if iso.get("release_failed"):
        return "release of the isolation failed: some of its rules are removed already"
    if iso.get("releasing_at"):
        return f"release of the isolation under way since {str(iso['releasing_at'])[:25]}"
    return ""


def _contained_now(signal: dict) -> tuple[bool, str]:
    """(contained, note) from the state files: the VM isolated, or the detection's source
    already blocked on it → contained. Otherwise the note says what is blocked, or that the
    state could not be read (then the card is written: never a guess toward silence)."""
    from glorfindel.actions import _load_block_entries, _load_isolation_state
    rid = signal.get("resource_id") or ""
    try:
        iso = _load_isolation_state(rid)
        incomplete = _isolation_incomplete(iso) if iso is not None else ""
        if iso is not None and not incomplete:
            return True, ""
        if iso is not None:
            return False, f" entirely ({incomplete})"
        blocked = [str(e.get("ip") or "") for e in _load_block_entries(rid)]
    except Exception as exc:
        return False, f" (isolation state unreadable: {_first_line(exc)[:120]})"
    ip = _extract_suspicious_ip(signal)
    if ip and ip in blocked:
        return True, ""
    others = [b for b in blocked if b]
    return False, (f" (IPs already blocked on this VM, not this detection's: "
                   f"{', '.join(others[:5])})" if others else ", no source is blocked")


def _apply_telemetry_guard(d: dict, gaps: list[str]) -> None:
    """A disruptive action decided while an investigative query failed is held (G2).

    The model read the failed queries as empty — no backup agent, no reboot, no login
    that succeeded — and those absences are what argue for isolating or blocking. The
    detection itself was read; the evidence around it was not. Independent of the
    model's confidence, like the signal guardrail. A snapshot stays autonomous: the guard
    judges the action as the rule's ceiling left it (ENQ5d), the ceiling's card says the gaps.

    Already held by an earlier gate (low confidence…): that gate keeps the card, and its
    reason gains the failed queries — the operator approving it must know the evidence
    around the detection was not read (G2 review)."""
    if d["action"] not in _DISRUPTIVE_AUTONOMOUS or not gaps:
        return
    if d["escalate"]:
        d["escalation_reason"] = (
            f"{d.get('escalation_reason') or ''} — Télémétrie incomplète : {len(gaps)} "
            f"requête(s) d'enquête en échec ({', '.join(gaps)}), lues comme vides par le "
            "modèle. Les relancer dans Log Analytics avant d'approuver."
        ).lstrip(" —")
        return
    d["escalate"] = True
    d["held_by"] = "telemetry"
    d["escalation_reason"] = (
        f"Télémétrie incomplète : {len(gaps)} requête(s) d'enquête en échec "
        f"({', '.join(gaps)}). Le modèle les a lues comme vides : '{d['action']}' "
        "retenue pour revue humaine (garde déterministe, indépendante de sa confiance). "
        "Relancer les requêtes dans Log Analytics avant d'agir."
    )


from glorfindel.release_precondition import _apply_release_precondition  # noqa: E402,F401  LEV3


def _apply_rule_ceiling(d: dict, signal: dict, gaps=(), enquete: dict | None = None, by: str = "") -> dict:
    """RDW1 (#994; Jonathan, 20/11): the rule's ceiling — what its detection may lead to, at most
    (`glorfindel/rule_ceiling.py`), whatever the model proposed and however sure it was.

    An autonomous action of the model the rule does not allow (`ransomware-disk-write`: snapshot only,
    the write rate alone, which a backup reaches too) is brought back to the snapshot; the decision
    stays to the mode, the isolation to a human, from the card. After the gates that judge the
    model's own choice (the confidence, the signal, the release), before the telemetry (ENQ5d, #1301),
    never_block, the attribution and the mode: it never releases a hold — a decision held stays held, its
    type and reason kept, its card proposing the snapshot —, and the gates after it judge the snapshot (the
    telemetry lets it go alone; the attribution holds it on a detection that names no VM, the mode in
    human_only), never the action brought back: its card says the cycle's `gaps` (`said_with_gaps`). A fact of the detection the rule names (`lifted_by`) lifts it: none in
    RDW1, the corroboration comes in a lot of its own. Only on a detection; an action only a human
    approves (a restore) or an unknown one is untouched: it is a human's already.

    Returns what the card says of it — the rule, the model's proposal and its confidence, what the rule
    allows, why, the text of the card —, or {} when the ceiling does not play. Never in the signal
    (`_build_user_message` dumps it): read from the rules on disk, by the rule's name. Unreadable:
    the lowest ceiling, the snapshot, and said (fail closed). `by`: who proposed the action when it is not
    the model (LEV4: the probation's code) — the card names it, with no confidence."""
    from glorfindel import rule_ceiling
    action = d["action"]
    if (signal.get("event") != "detection" or action not in AUTONOMOUS_ACTIONS
            or action == rule_ceiling.LOWERED_TO):
        return {}
    unread = ""
    try:
        name, ceiling = rule_ceiling.current().for_signal(signal)
    except Exception as exc:              # the rules unreadable: the lowest ceiling (fail closed)
        name = str((signal.get("context") or {}).get("rule_name") or "")
        ceiling, unread = rule_ceiling.LOWEST, _first_line(exc)[:200]
    if ceiling is None or action in ceiling.allow:
        return {}
    if set(ceiling.lifted_by) & set(confirmed_facts(signal)):
        return {}
    from glorfindel.vm_command import group_and_name
    lowered = rule_ceiling.LOWERED_TO
    why = (f"les règles sont illisibles ({unread}) : le plafond le plus bas tient" if unread
           else ceiling.why or "sa détection seule ne justifie pas cette action")
    if (signal.get("context") or {}).get("attribution") == "unattributed":
        # Never a command on the VM the card is only filed on (ATT1).
        gesture = "depuis la CLI, une fois la VM identifiée"
    elif action == "isolate_vm":
        # The ceiling's card proposes it (`ceiling_proposal`), approvable in one click; the CLI's
        # command too — the VM by « <groupe>/<nom> », never its full id (MSK3b).
        gesture = ("proposé sur la carte du plafond, approuvable en un clic "
                   f"(ou `glorfindel isolate {group_and_name(signal.get('resource_id', ''))} --yes`)")
    else:
        gesture = "depuis la carte"
    text = (f"Plafond de la règle « {name or '?'} » : {why}. Le modèle proposait '{action}' "
            f"(confiance {d['confidence']:.0%}) ; ramené à '{lowered}' — '{action}' reste un choix "
            f"humain, {gesture}, jamais un geste autonome sur cette seule preuve.")
    if by:      # LEV4: the probation's code proposed it, not the model — never in the memory: English (ENG1)
        how = ("from the CLI, once the VM is identified" if (signal.get("context") or {}).get("attribution")
               == "unattributed" else "proposed on the ceiling's card, approvable in one click (or `glorfindel "
               f"isolate {group_and_name(signal.get('resource_id', ''))} --yes`)" if action == "isolate_vm"
               else "from the card")
        text = (f"Ceiling of the rule '{name or '?'}': {why}. {by} proposed '{action}', with no model; brought "
                f"back to '{lowered}' — '{action}' stays a human's choice, {how}, never an autonomous gesture "
                "on this proof alone.")
    record = {"rule": name, "proposed": action, "confidence": d["confidence"], "lowered": lowered,
              "allow": list(ceiling.allow), "why": why, "reason": text}
    d["action"] = lowered
    d["reversible"] = True
    return rule_ceiling.said_with_gaps(record, gaps, enquete)


def _apply_autonomy_mode(d: dict, mode: str, gate: dict | None = None) -> bool:
    """Autonomy mode policy layer (above the gates — never a bypass).

    human_only holds back EVERY autonomous action (even high-confidence ones) and
    escalates it as mode_hold instead. The destructive gate and the confidence gate
    remain active regardless. Returns True when the action was held by the mode.
    `gate`: the VM is configured autonomous but held by its readiness (`readiness.
    effective_mode`) — the reason says so, and how to lift it.
    """
    if mode == "human_only" and not d["escalate"] and d["action"] in AUTONOMOUS_ACTIONS:
        d["escalate"] = True
        if gate and gate.get("reason") == "config_unreadable":
            # The configured mode is unknown — the file holding it can't be read; only a
            # session --mode is known, and it is not applied (G2 review).
            session = gate.get("configured")
            d["escalation_reason"] = (
                f"{gate.get('message') or 'glorfindel-config.yaml illisible'} : mode "
                "configuré de la VM inconnu"
                + (f", `--mode {session}` de la session ignoré" if session else "")
                + f" — VM en human_only. Action '{d['action']}' recommandée (confiance "
                f"{d['confidence']:.0%}), approbation humaine requise. Corriger "
                "glorfindel-config.yaml : tant qu'il est illisible, aucune VM n'agit seule, "
                "`--mode` compris."
            )
        elif gate:
            lift = ("Corriger les points bloquants (`glorfindel activate`) pour qu'elle "
                    "agisse seule." if gate.get("reason") == "not_ready" else
                    "Confirmer la VM (console, page Glorfindel : « Review & turn on ») pour "
                    "qu'elle agisse seule la prochaine fois.")
            d["escalation_reason"] = (
                f"Réponse autonome configurée ({gate.get('configured', '?')}) mais VM "
                f"retenue en human_only — {gate.get('message', '')}. Action "
                f"'{d['action']}' recommandée (confiance {d['confidence']:.0%}), "
                f"approbation humaine requise. {lift}"
            )
        else:
            d["escalation_reason"] = (
                f"Mode human_only — action '{d['action']}' recommandée "
                f"(confiance {d['confidence']:.0%}) mais retenue : approbation humaine requise."
            )
        return True
    return False


def _decision_draws() -> int:
    """The number of draws that must agree (`config.decision_draws`: 0 when malformed —
    every disruptive autonomous action held), with a console line when it is."""
    from glorfindel.config import decision_draws
    value = decision_draws()
    if not value:
        raw = os.environ.get("GLORFINDEL_DECISION_DRAWS", "")
        _console.print(
            f"[yellow]GLORFINDEL_DECISION_DRAWS={raw!r} invalid — every disruptive autonomous "
            f"action and every release are held until it is fixed[/yellow]"
        )
    return value


def _draw_summary(d: dict) -> dict:
    return {"action": d["action"], "confidence": d["confidence"], "escalate": d["escalate"]}


def _draw_label(x: dict) -> str:
    if x.get("error"):
        return f"appel en échec ({x['error'][:80]})"
    label = f"{x.get('action') or 'aucune action'} {x.get('confidence', 0.0):.0%}"
    return f"{label}, escaladée" if x.get("escalate") else label


def _confirming_draws(litellm, call: dict, n: int, threshold: float) -> tuple[list[dict], list]:
    """`n` more draws of the same decision (same messages, same tool), at the model's default
    sampling: the variance the first draw's temperature removes is the one they probe. Each
    is parsed and passed through the executable guard and the confidence gate, like the
    first — the model's own choice, never raised by B3a's floor (SEC-E, V-03: the floor plays
    after the agreement, and only proposes). A call that fails is a draw that did not agree.
    Returns (draws, responses)."""
    import contextvars          # PRT2: each draw in its decision's context — its share of the model's budget
    from concurrent.futures import ThreadPoolExecutor
    from eregion_core.llm_call import completion_with_tool

    def one(_):
        try:
            resp = completion_with_tool(litellm, "security_decision", **call)
        except Exception as exc:
            return {"action": "", "confidence": 0.0, "escalate": True,
                    "error": _first_line(exc)}, None
        x, raw_conf = _parse_decision(resp)
        guards.run(guards.DRAW, {"decision": x, "raw_conf": raw_conf, "threshold": threshold})   # POL1
        return _draw_summary(x), resp

    if n <= 0:
        return [], []
    with ThreadPoolExecutor(max_workers=n) as pool:
        results = list(pool.map(lambda c: c.run(one, 0), [contextvars.copy_context() for _ in range(n)]))
    return [r[0] for r in results], [r[1] for r in results if r[1] is not None]


def _draw_and_agree(d: dict, litellm, call: dict, threshold, responses: list) -> list[dict]:
    """The guard `agreement` (POL1, glorfindel/guards.py): only a disruptive action about to run alone pays for
    the other draws — never a human_only VM (Imladris), never an action a gate already held. Returns the
    draws; the confirming draws' responses added to `responses` (the cycle's usage)."""
    draws: list[dict] = []
    if not d["escalate"] and d["action"] in _DRAWN_ACTIONS:
        required = _decision_draws()
        draws = [_draw_summary(d)]
        if required:
            # SEC-E (V-03): the draws judge the model's own choice, never an action raised.
            more, more_responses = _confirming_draws(litellm, call, required - 1, threshold)
            draws += more
            responses += more_responses
        d["confidence"] = learned_threshold.median(draws, d["action"])   # CAL1: the median of the draws of its action
        _apply_agreement_guard(d, draws, required)
    return draws


def _apply_agreement_guard(d: dict, draws: list[dict], required: int) -> None:
    """A disruptive autonomous action runs only when every draw agrees (D-1).

    `draws`: the first draw, then the confirming ones. A draw agrees when it would have
    taken the same action alone — same action, not escalated (above the confidence
    threshold). Fewer draws than required, a failed call, or `required` 0 (malformed
    GLORFINDEL_DECISION_DRAWS): held. Independent of the first draw's confidence: the same
    brute force drew a block at 0.80 on 21/10 and an isolation at 0.78 on 23/10, both
    above the gate."""
    if d["escalate"] or d["action"] not in _DRAWN_ACTIONS:
        return
    agree = [x for x in draws if not x.get("escalate") and x.get("action") == d["action"]]
    if required and len(draws) >= required and len(agree) == len(draws):
        return
    d["escalate"] = True
    d["held_by"] = "agreement"
    if not required:
        d["escalation_reason"] = (
            f"Nombre de tirages invalide (GLORFINDEL_DECISION_DRAWS) — action disruptive "
            f"'{d['action']}' (confiance {d['confidence']:.0%}) retenue pour revue humaine. "
            "Corriger la valeur (un entier de 2 à 10) pour qu'une action puisse partir seule.")
        return
    others = "; ".join(_draw_label(x) for x in draws if x not in agree) or "aucun"
    d["escalation_reason"] = (
        f"Décision instable : {len(agree)} tirage(s) sur {len(draws)} proposent "
        f"'{d['action']}' (les autres : {others}) — action retenue pour revue "
        "humaine (garde déterministe, indépendante de la confiance du LLM). Juger le signal "
        "avant d'agir."
    )


def _usage(responses: list) -> dict | None:
    """Token usage summed over every draw of the decision (P1 observability)."""
    usages = [u for u in (getattr(r, "usage", None) for r in responses) if u is not None]
    if not usages:
        return None
    fields = {"input_tokens": "prompt_tokens", "output_tokens": "completion_tokens",
              "cache_read_input_tokens": "cache_read_input_tokens",
              "cache_creation_input_tokens": "cache_creation_input_tokens"}
    return {k: sum(getattr(u, a, 0) or 0 for u in usages) for k, a in fields.items()}


_CYCLE_FAILED_STEPS = [
    "Triage the signal by hand: the threat was detected but not analysed to the end.",
    "Check the LLM provider (GLORFINDEL_LLM_MODEL, API key, quota, network) if the error comes from the decision.",
    "Read runs/glorfindel/<run_id>_debug.jsonl and the watch's console for the whole error.",
]


def _decision_failed(state: GlorfindelState, exc: BaseException, mode: str = "") -> GlorfindelState:
    """State for a decision that could not be obtained (LLM call failed after retries).

    The cycle continues to escalate_to_human → store_cycle, so the detected threat
    reaches `pending` / the console / the debug file instead of one console line."""
    err = _first_line(exc)
    reason = (
        f"Décision impossible : l'appel LLM a échoué après {_LLM_RETRIES} nouvelles "
        f"tentatives ({err}). Le signal est détecté mais n'a pas été analysé — triage "
        "humain requis."
    )
    return {
        **state,
        "reasoning": "",
        "confidence": 0.0,
        "action": "",
        "reversible": True,
        "explanation": "",
        "escalate": True,
        "escalation_reason": reason,
        "suggested_steps": list(_CYCLE_FAILED_STEPS),
        "llm_usage": None,
        "autonomy_mode": mode,
        "mode_hold": False,
        "cycle_error": f"decide: {err}",
    }


def _resolve_mode(signal: dict, autonomy, autonomy_override: str | None, readiness_gate) -> tuple[str, dict]:
    """(mode, gate) of the signal's VM, for `decide` and the probation's decision (LEV4, §6.3): the config
    reloaded fresh per cycle (hot-pickup) unless one is injected (tests), `--mode` over it, the readiness."""
    config_error = ""
    if autonomy is None:
        try:
            autonomy = load_glorfindel_config().autonomy
        except Exception as exc:
            from glorfindel.config import AutonomyConfig
            autonomy = AutonomyConfig()
            config_error = _first_line(exc)
    # Session --mode pins the GLOBAL default; per-asset rules still win in resolve().
    # Not over an unreadable config (G2): its per-asset rules — a VM pinned human_only —
    # are lost with it, and --mode made every VM autonomous.
    if autonomy_override and not config_error:
        autonomy.default = autonomy_override
    resource_id = signal.get("resource_id", "")
    asset_name = resource_id.split("/")[-1] if resource_id else ""
    mode = autonomy.resolve(asset_name)
    gate: dict = {}
    if config_error:
        gate = {"configured": autonomy_override or "", "reason": "config_unreadable",
                "message": f"glorfindel-config.yaml illisible ({config_error[:200]})"}
    if readiness_gate is not None and mode != "human_only":
        try:
            mode, gate = readiness_gate(asset_name, resource_id, mode)
        except Exception as exc:              # the gate fails closed
            gate = {"configured": mode, "reason": "not_checked",
                    "message": f"préparation illisible ({_first_line(exc)})"}
            mode = "human_only"
    return mode, gate


def decide(
    state: GlorfindelState, *, model: str, autonomy=None, autonomy_override: str | None = None,
    readiness_gate=None,
) -> GlorfindelState:
    """Call LLM to reason about the signal and produce a structured decision.

    Supports any provider via LiteLLM: anthropic/claude-*, openai/gpt-*, ollama/*, azure/*, or any
    OpenAI-compatible endpoint via GLORFINDEL_LLM_BASE_URL.

    autonomy: AutonomyConfig resolved per asset. A policy layer ABOVE the confidence gate (never a
    bypass): in human_only mode, every autonomous action is held back and escalated instead of executed.

    Hot-pickup: when autonomy is None (production), the config is reloaded FRESH each cycle from
    glorfindel-config.yaml — so a console dropdown change (which persists to disk) takes effect on the
    next signal without restarting watch. Tests inject an explicit AutonomyConfig to bypass the disk read.
    autonomy_override (session `glorfindel watch --mode`) is re-applied on top of the fresh config so it
    stays pinned for the session.
    readiness_gate (production: `readiness.ReadinessGate`): the configured mode is an
    intention — a VM configured autonomous runs in human_only until its readiness
    allows it (ready, or every reserve acknowledged). Covers the global default, the
    patterns and `--mode`, including VMs created after the setting.

    A control-plane detection (AL1: the Activity Log) never reaches the model: its
    decision is built by the code (`_control_plane_decision`), an escalation with no
    action — before the mode, the readiness, the call. Nor an identity detection (C2:
    Entra ID's logs, `_identity_decision`).

    Gates (POL1): parsing defaults, then the guards of the table, in its order (`glorfindel/guards.py`, path
    MODEL: what each reads, what it holds) — the agreement of the draws among them (D-1: a disruptive action
    about to run alone is drawn again, at the model's default sampling, and held unless every draw agrees),
    the breaker after (DJA1) —, then the floors, which propose and never hold: B3a's (a brute force that
    succeeded and a sudo to root on this VM — a card that proposes isolate_vm, never run by the floor, whatever
    the mode: SEC-E, #846), V-11's, the ceiling's card. The first draw is asked at temperature 0, or at the
    model's default when it refuses one. A failed LLM call (after retries, each bounded by
    GLORFINDEL_LLM_TIMEOUT_S) escalates as `cycle_failed`. The gate that escalates is recorded (`held_by`) and
    gives the escalation its type. An unreadable glorfindel-config.yaml runs every VM in human_only, `--mode`
    included (G2).
    """
    if _is_identity(state["signal"]):
        return _identity_decision(state)
    if (under := probation_decision.routed(state["signal"])) is not None:     # LEV4 (§6.3): by the code
        return probation_decision.decision(state, autonomy=autonomy, autonomy_override=autonomy_override,
                                           readiness_gate=readiness_gate, under=under)
    if _is_control_plane(state["signal"]):
        return _control_plane_decision(state)

    import litellm

    signal = state["signal"]
    past = state["past_cycles"]         # ENQ5b: a cycle with an enquiry — its own message, prompt and tool (§6)
    user_content, system_prompt, decision_tool = interrupteur.decision(
        state, _build_user_message(signal, past, state.get("incident")), _SYSTEM_PROMPT, _DECISION_TOOL, _build_user_message)

    # Resolve the mode for this asset first: the debug line of a failed decision
    # (cycle_failed) carries it too.
    mode, gate = _resolve_mode(signal, autonomy, autonomy_override, readiness_gate)
    if refused := (state.get("enquete") or {}).get("refusee"):    # PRT2, ENQ5b: an enquiry's turn refused
        from glorfindel import model_budget
        return model_budget.code_decision(            # MBC2c (P7, P8): its figures and its card's words kept
            state, model_budget.Refused.of(refused, (state.get("enquete") or {}).get("refus")), mode, gate, model)

    kwargs: dict = {}
    base_url = os.environ.get("GLORFINDEL_LLM_BASE_URL")
    if base_url:
        kwargs["base_url"] = base_url

    from eregion_core.llm_call import completion_with_tool, temperature_refused
    from glorfindel.config import llm_timeout_s
    call = dict(
        model=model,
        max_tokens=4096,
        messages=[
            {
                "role": "system",
                "content": [{"type": "text", "text": system_prompt,
                              "cache_control": {"type": "ephemeral"}}],
            },
            {"role": "user", "content": user_content},
        ],
        tools=[decision_tool],
        num_retries=_LLM_RETRIES,
        # Bounded (G2): a provider that hangs ends as a cycle_failed card, not hours
        # of a held decision queue (LiteLLM's own default is 6000 s an attempt).
        timeout=llm_timeout_s(),
        **kwargs,
    )
    try:
        response = completion_with_tool(
            litellm, "security_decision", temperature=_DECISION_TEMPERATURE, **call)
    except Exception as exc:
        # Rate limit, timeout, auth, network: previously this escaped the graph and
        # ended as one console line in the watch worker — a detected threat dropped
        # with no escalation and no debug file.
        from glorfindel import model_budget     # PRT2: refused by the budget or the provider's limit
        if model_budget.refused(exc):
            return model_budget.code_decision(state, exc, mode, gate, model)
        return {**_decision_failed(state, exc, mode), "autonomy_gate": gate, "decision_model": model}
    temperature = None if temperature_refused(model) else _DECISION_TEMPERATURE

    d, raw_conf = _parse_decision(response)
    enquete = interrupteur.citations(response, state)     # ENQ5b (§6.3): what it cites, checked by the code
    threshold = learned_threshold.for_decision(d["action"], signal, _confidence_threshold(), keep=not state.get("dry_run"))   # CAL1, CAL1b
    incident = state.get("incident")
    # POL1 (#1415): the guards in the table's order (glorfindel/guards.py, MODEL) — what each reads, what it holds.
    cycle = guards.run(guards.MODEL, {
        "decision": d, "raw_conf": raw_conf, "threshold": threshold, "signal": signal, "enquete": enquete,
        "corroboration": state.get("corroboration"), "telemetry_gaps": state.get("telemetry_gaps") or [], "by": "",
        "mode": mode, "gate": gate, "litellm": litellm, "call": call, "responses": (responses := [response])})
    ceiling, mode_hold, draws, breaker = cycle["ceiling"], cycle["mode_hold"], cycle["draws"], cycle["breaker"]

    # B3a, last (SEC-E, #846): where a brute force succeeded and root was taken (the
    # correlation's facts, never the model's), a card proposes isolate_vm — the floor never
    # runs it; the model's own choice, as every gate above judged it, runs alone or not.
    floor = _root_compromise_floor(d, signal, incident)
    if floor and ceiling:
        # RDW1: the floor first, the model's own proposal named in it; the rule's ceiling after.
        floor = _floor_after_ceiling(floor, ceiling)
    floor, ceiling = interrupteur.plancher_grave(d, signal, enquete, floor, ceiling)   # ENQ5b: V-11 extended (§7.3)
    floor_card = bool(floor) and not d["escalate"]

    # Last, on the decision as it stands: a characterized detection a snapshot alone
    # answers gets its card (V-11) — store_cycle records it once the snapshot ran. The
    # floor's card says more (isolate_vm proposed): one card, not two.
    uncontained = _uncontained_floor(d, signal)
    if floor:
        uncontained = ""

    # B3a: the card says why the floor played (or the notification of the action run alone).
    if floor and d["escalate"]:
        d["escalation_reason"] = f"{floor} — {d.get('escalation_reason') or ''}".rstrip(" —")
    elif floor:
        d["explanation"] = f"{floor} {d['explanation']}".strip()

    # RDW1: the ceiling is said on the cycle's card, whichever it is — the card of the gate or of the
    # mode that held the snapshot, the floor's (above) —, and the ceiling's own card proposes the
    # model's isolation to a human, approvable in one click, whatever the mode (Jonathan, 20/11: the
    # floor's model). Never on a detection that names no VM (ATT1, SEC-Ed: the attribution's card),
    # never beside the floor's (it proposes the isolation already). Always written: the rule's ceiling
    # never brings a decision back in silence. It says what the snapshot run alone answered: no card
    # of the V-11 floor beside it.
    loose = (signal.get("context") or {}).get("attribution") == "unattributed"
    ceiling_card = bool(ceiling) and not floor and not loose
    if ceiling and d["escalate"] and not floor:
        d["escalation_reason"] = f"{ceiling['reason']} — {d.get('escalation_reason') or ''}".rstrip(" —")
    if ceiling_card:
        uncontained = ""

    return {
        **state,
        "reasoning": d["reasoning"],
        "confidence": d["confidence"],
        "action": d["action"],
        "reversible": d["reversible"],
        "explanation": d["explanation"],
        "escalate": d["escalate"],
        "escalation_reason": d.get("escalation_reason", ""),
        "suggested_steps": d.get("suggested_steps") or [],
        "llm_usage": _usage(responses),
        "autonomy_mode": mode,
        "mode_hold": mode_hold,
        "held_by": d.get("held_by", ""),
        "autonomy_gate": gate,
        "decision_temperature": temperature,
        "decision_draws": draws,
        "decision_model": model,
        "uncontained": uncontained,
        "floor": floor,
        "floor_card": floor_card,
        "floor_displaced": d.get("displaced", "") if floor else "",
        "ceiling": ceiling,
        "ceiling_card": ceiling_card, "breaker": breaker, "threshold": threshold.etat,
        **({"enquete": enquete} if enquete else {}),
    }


def _threat_port(signal: dict) -> int | None:
    """The port the attack targets, when the detection says so — read from the
    detection, never added to the signal (the LLM sees the signal as is).

    SSH (port 22): the RulePoller's rule name, the matched row, or the query of the
    rule covering this TTP (`sshd`, `Failed password`). None when unknown: every allow
    before a block's deny then counts as a bypass, as before."""
    ctx = signal.get("context") or {}
    raw = signal.get("raw_signal") or {}
    if "ssh" in str(ctx.get("rule_name", "")).lower():
        return 22
    rows = [raw.get("detected_data") or {}, raw.get("first_result_row") or {}]
    if any("ssh" in str(v).lower() for r in rows for v in r.values()):
        return 22
    try:
        rule = _find_rule_for_ttp(signal.get("ttp", ""), glorfindel_cfg=load_glorfindel_config())
    except Exception:
        rule = None
    query = (getattr(rule, "query", "") or "").lower()
    if "sshd" in query or "failed password" in query:
        return 22
    return None


def _backup_vault_target() -> tuple[str, str]:
    """(vault, vault_rg) from glorfindel-config.yaml — the source the CLI and the War
    Room already use. The connector's own default ("rsv-annatar") names the retired
    sandbox vault: an agent-side snapshot must never fall back on it silently."""
    try:
        rsv = load_glorfindel_config().backup_vault()
    except Exception:
        rsv = None
    vault = (rsv.vault_name if rsv and rsv.vault_name else "") \
        or os.environ.get("GLORFINDEL_BACKUP_VAULT", "")
    vault_rg = rsv.resource_group if rsv and rsv.resource_group else ""
    return vault, vault_rg


def execute_action(
    state: GlorfindelState,
    *,
    connector: CloudConnector,
    incidents: IncidentRegistry,
) -> GlorfindelState:
    """Execute the autonomous action via the cloud connector."""
    import time
    resource_id = state["signal"].get("resource_id", "unknown")
    action = state["action"]

    t_start = time.time()
    lift_verdict = None
    try:
        if action == "isolate_vm":
            # ISO10b (Q14 B): a source of the signal that is a declared forensic source, withdrawn from this isolation.
            outcome = forensic_source.isolate(connector, resource_id, forensic_source.withheld_of(state["signal"]))
            probation_decision.isolated(state, outcome)     # LEV4 (§6.5): its probation suspended, said
            # ISO10a (R-A10): a source of the signal let in as forensic, or withdrawn, said — the journal, the card.
            outcome = forensic_source.said(state["signal"], outcome, say=lambda w: _console.print(
                f"[yellow]{_outside(w)}[/yellow]"))
        elif action == "release_isolation":
            from glorfindel.release_precondition import LiftHeld, gesture
            try:   # LEV3: the verdict read once, its guards and the door read again under the VM's lock
                outcome, lift_verdict = gesture(state["signal"], resource_id, connector,
                                                dry_run=bool(state.get("dry_run")))
            except LiftHeld as held:
                return {**state, "escalate": True, "escalation_reason": str(held), "mode_hold": False,
                        "outcome": {"status": "release_held", "executed": False, "action_pending": action}}
        elif action == "block_suspicious_ip":
            ip = _extract_suspicious_ip(state["signal"])
            port = _threat_port(state["signal"])
            outcome = (connector.block_suspicious_ip(ip, resource_id, threat_port=port)
                       if port else connector.block_suspicious_ip(ip, resource_id))
            outcome = block_cut.after_block(connector, resource_id, ip, outcome, block_cut.proof(state["signal"], ip))
        elif action == "snapshot":
            # Always fire-and-forget. The watch worker is serialized per VM, so a blocking
            # snapshot holds every later signal for that VM until the backup ends: 4h25 in
            # a real run (runs/watch-t1136-...-20260608T143425Z, an initial full backup) —
            # a ransomware detection behind it would have waited while the disk encrypted.
            # Completion is tracked as a job (jobs.reconcile_jobs); verify_snapshot reports
            # an InProgress job as "no claim" (verified=None), never as success.
            vault, vault_rg = _backup_vault_target()
            if not vault and not state.get("dry_run"):
                raise RuntimeError(
                    "aucun coffre de sauvegarde configuré (action_backends dans "
                    "glorfindel-config.yaml, ou GLORFINDEL_BACKUP_VAULT)"
                )
            snap_id = connector.snapshot(resource_id, vault=vault, wait=False, vault_rg=vault_rg)
            outcome = {"snapshot_id": snap_id, "vault": vault}
            corroboration.note_snapshot(state)      # SEC-A3b, Q2: one without a proof, per VM and per hour
            if not state.get("dry_run") and getattr(connector, "dry_run", True) is False:
                from glorfindel.jobs import record_snapshot_job
                record_snapshot_job(resource_id, snap_id, vault, vault_rg, overwrite_running=False)
        else:
            # Unreachable through the graph (executable guard in decide); kept as a
            # guard so an action with no implementation can never pass as executed.
            raise NotImplementedError(f"action '{action}' non implémentée")
    except Exception as e:
        # The action could not run (or only partly). Never let it abort the cycle
        # silently — route to escalation so the operator sees it in `pending` / the War
        # Room, and store_cycle writes the debug file. This used to catch only
        # PermissionError + Azure HttpResponseError: the connector's own RuntimeErrors
        # ("Snapshot trigger failed", "no NSG", job not found…) and `requests` errors
        # escaped to the watch worker and ended as one console line.
        #   PermissionError / 403 / AuthorizationFailed → write_blocked (capability gap)
        #   anything else                               → action_failed
        status_code = getattr(e, "status_code", None)
        is_auth = (
            isinstance(e, PermissionError)
            or status_code == 403
            or "AuthorizationFailed" in str(e)
        )
        out_status = "write_blocked" if is_auth else "action_failed"
        # Azure HttpResponseError.__str__ repeats the message (summary line + a
        # "Message:" section) — take only the first line for the escalation reason so
        # the console's modal doesn't show the same text twice. Full text → outcome.error.
        err_summary = _first_line(e)
        outcome = {
            "status": out_status,
            "executed": False,
            "action_pending": action,
            "error": str(e),
            "action_s": round(time.time() - t_start),
        }
        if isinstance(e, PartialActionError):
            # Some NICs are covered and recorded in state; the escalation says so.
            outcome.update(partial=True, covered=e.covered, failed_nic=e.failed_nic)
        return {
            **state,
            "escalate": True,
            "escalation_reason": f"Action '{action}' {'bloquée' if is_auth else 'échouée'} — {err_summary}{action_breaker.spent(action)}",
            "mode_hold": False,
            "outcome": outcome,
        }
    action_s = round(time.time() - t_start)

    # SEC-E (#846) and LEV3 (#690): after a release on a recovery_complete, B3a's facts forgotten and, on a
    # noted verdict « probation », the probation written (glorfindel/release_precondition.py, `after_release`).
    from glorfindel.release_precondition import after_release
    after_release(state["signal"], action, outcome, resource_id, incidents, verdict=lift_verdict, say=lambda w: _console.print(
        f"[yellow]{_outside(w)}[/yellow]"))

    incident = state.get("incident")
    if incident:
        inv_ctx = state["signal"].get("raw_signal", {}).get("investigative_context")
        incidents.record_action(
            incident["incident_id"],
            action,
            outcome.get("status", "unknown"),
            investigative_context=inv_ctx or None,
        )

    return {**state, "outcome": {**outcome, "executed": True, "action_s": action_s}}


def _correlation_row(signal: dict) -> dict:
    raw = signal.get("raw_signal") or {}
    for r in (raw.get("first_result_row"), raw.get("detected_data")):
        if isinstance(r, dict):
            return r
    return {}


def _is_compromise(signal: dict) -> bool:
    """COR1 (#407): a brute force followed by a login from its address, marked by the
    RulePoller (`glorfindel.correlation`) — an account maybe compromised."""
    from glorfindel.correlation import COMPROMISED
    return _correlation_row(signal).get("Correlation") == COMPROMISED


# COR1: what an unchecked brute force opens with — French, as the compromise's (its French mark: what the model
# read before ENG1b, to the byte, ENG1e), for it reaches the model by `outcome.reason` (the memory's cycle).
UNCHECKED_MARK = "Connexion après brute force non vérifiée"


def _correlation_marks(etype: str) -> tuple[str, ...]:
    """ENG1e: the marks of a reason that says this correlation already, in either language (the cards
    filed before ENG1b: `escalations.COMPROMISE_MARKS`) — the mark itself, never the text up to « : »,
    which an English sentence writes without its space (the mark said twice)."""
    from glorfindel.escalations import COMPROMISE_MARKS
    return COMPROMISE_MARKS if etype == "account_compromised" else (UNCHECKED_MARK,)


def _correlation_said(signal: dict) -> tuple[str, str] | None:
    """COR1: (card type, text) when the RulePoller's correlation must reach a human — an
    account maybe compromised, or a brute force whose logins could not be checked."""
    from glorfindel.escalations import COMPROMISE_MARKS
    row = _correlation_row(signal)
    ip = row.get("SourceIP") or "?"
    if _is_compromise(signal):
        logins = [x for x in row.get("SuccessfulLogins") or [] if isinstance(x, dict)]
        accounts = ", ".join(sorted({str(x.get("account") or "?")[:64] for x in logins})) or "?"
        return "account_compromised", (
            f"{COMPROMISE_MARKS[1]} : brute force SSH puis connexion réussie depuis {ip} (compte : "
            f"{accounts}) — corrélation COR1, revue humaine toujours, quelle que soit l'action autonome.")
    check = row.get("LoginCheck")
    if isinstance(check, dict) and check.get("status") == "unchecked":
        return "compromise_unchecked", (
            f"{UNCHECKED_MARK} : les connexions réussies depuis {ip} n'ont pas "
            f"pu être lues ({str(check.get('why') or '?')[:160]}) — corrélation COR1, revue humaine.")
    return None


def compromise_card(state: GlorfindelState) -> GlorfindelState:
    """COR1: a compromise is always said to a human (the Orchestre, 02/11, « précautionneux »),
    and so is a brute force whose logins could not be checked. After an autonomous action that
    ran and held, its card — `account_compromised` (or `compromise_unchecked`), one per address,
    never approvable in one click; the action and its outcome stay as they are. A cycle that
    escalates anyway (verification failed or unsure) makes its card in `escalate_to_human`."""
    signal = state["signal"]
    out = state.get("outcome") or {}
    said = _correlation_said(signal)
    if said is None or out.get("verified") is False or out.get("unverified"):
        return state
    etype, text = said
    if not state.get("dry_run", False):
        from glorfindel import escalations
        source, exercise_run = _cycle_source(signal)
        action = state.get("action") or "none"
        ip = _correlation_row(signal).get("SourceIP")
        escalations.record(
            signal_id=signal.get("signal_id", ""), resource_id=signal.get("resource_id", ""),
            action="", escalation_type=etype,
            reason=f"{text} Autonomous action run: {action}."
                   + (f" {state['floor']}" if state.get("floor") else ""),
            run_id=(signal.get("context") or {}).get("run_id", ""),
            suggested_steps=["Change the account's password and revoke its SSH keys.",
                             "List its sessions and what it ran since the login (`last`, `journalctl`).",
                             "Block the address if it is not done, then judge the VM (isolate, restore)."],
            ttp=signal.get("ttp", ""), severity=signal.get("severity", ""),
            confidence=state.get("confidence", 0.0),
            # One address, one card: a second compromise on the VM is never folded into the first.
            action_params={"ip": str(ip)} if ip else None,
            rule_name=(signal.get("context") or {}).get("rule_name", ""),
            source=source, exercise_run=exercise_run, explanation=state.get("explanation", ""),
            attribution=_card_attribution(signal), audit_hint=_audit_hint(signal),     # SEC-A3e: B3a's login
        )
    return {**state, "outcome": {**out, "compromise_card": True}}


def _card_ceiling(state: GlorfindelState) -> dict | None:
    """RDW1 (#994): what a card keeps of the rule's ceiling — the rule, the model's proposal and its
    confidence, the action it was brought back to, what the rule allows and why; its text is the
    card's reason. None when the ceiling did not play."""
    ceiling = state.get("ceiling") or {}
    if not ceiling:
        return None
    return {k: ceiling[k] for k in ("rule", "proposed", "confidence", "lowered", "allow", "why") if k in ceiling}


def _card_target(signal: dict) -> dict | None:
    """What the RulePoller filed the card on (AL1c, glorfindel/card_target.py): the NSG and the
    VMs it covers, a disk's VM, a role's scope, the group, the control plane, the identity.
    None for a signal that carries none (an attack_started on the Activity Log names its VM)."""
    target = (signal.get("context") or {}).get("target")
    return dict(target) if isinstance(target, dict) and target.get("kind") else None


def _card_attribution(signal: dict) -> dict | None:
    """SLF1 (#929): a detection of the data plane attributed to no VM — the RulePoller anchored it
    on one VM it does not name (`attribution: unattributed`, its `candidates`): what its card says in
    place of a resource. None for a detection that names its VM, or a card filed on its target
    (AL1c). Read from the signal as it is, never written into it: what the model reads is unchanged."""
    ctx = signal.get("context") or {}
    if ctx.get("attribution") != "unattributed" or _card_target(signal) is not None:
        return None
    cands = ctx.get("candidates")
    return {"state": "unattributed",
            "candidates": sorted(str(c) for c in cands) if isinstance(cands, list) else [],
            **({"appliance": str(ctx.get("appliance") or "")}
               if ctx.get("attribution_via") == "appliance" and ctx.get("appliance") else {})}


def _loose_said(loose: dict) -> str:
    """ATT1: an unattributed card's candidates, or the appliance its call came through, in words."""
    if loose.get("appliance"):
        return f"the call comes from {loose['appliance']}, which forwards packets"
    cands = loose.get("candidates") or []
    if not cands:
        return "the detection names no VM"
    more = f" and {len(cands) - 8} other(s)" if len(cands) > 8 else ""
    return f"candidates: {', '.join(cands[:8])}{more}"


def escalate_to_human(state: GlorfindelState) -> GlorfindelState:
    """Mark the decision as escalated — human must approve before any action."""
    said = _correlation_said(state["signal"])
    reason = state.get("escalation_reason") or ""
    if said and not any(mark in reason for mark in _correlation_marks(said[0])):
        # COR1: whatever the card, it says the account may be compromised (or unchecked) — once (ENG1e).
        state = {**state, "escalation_reason": f"{said[1]} {state.get('escalation_reason') or ''}".strip()}
    shown, card = state.get("escalation_reason", ""), state.get("card_reason") or {}
    if reason and card.get("of") == reason:     # MBC2c (P8): the card's words — the outcome keeps the cycle's
        shown = shown.replace(reason, str(card.get("said") or reason))
    action = state["action"]
    # An action attempted but not completed carries its own escalation type:
    #   write_blocked  → credentials can't write (read-only SP / IAM 403) — capability gap
    #   action_failed  → other Azure failure during execution (transient / config)
    _out_status = (state.get("outcome") or {}).get("status")
    # An identity detection (C2) is always its own type, whatever reached here: never a
    # type the console approves in one click.
    if _is_identity(state["signal"]):
        escalation_type = "identity_change"
    elif _out_status in ("write_blocked", "action_failed"):
        escalation_type = _out_status
    # LEV3 (tour 3): a lift held at its gesture — its reason kept, nothing approvable in one click.
    elif _out_status == "release_held":
        escalation_type, action = "release_hold", "review_recovery"
    # Executed but the check failed (rule missing, an allow evaluated before the deny,
    # a NIC left open) or couldn't conclude (Q11): the type the Revert / reset buttons
    # answer to.
    elif (state.get("outcome") or {}).get("verified") is False or (state.get("outcome") or {}).get("unverified"):
        escalation_type = "verification_failed"
    # The cycle itself could not complete (LLM decision unavailable, internal error):
    # the signal is real but unanalyzed — its own type so it is never mistaken for a
    # judgment ("unknown action", "low confidence").
    elif state.get("cycle_error"):
        escalation_type = "cycle_failed"
    # SEC-E (#846): B3a's floor proposes isolate_vm in the place of the model's choice — its own
    # type whatever the mode, a human_only VM's included: the floor never runs it.
    elif state.get("held_by") == "floor":
        escalation_type = FLOOR_TYPE
    elif probation_decision.card_type(state):           # LEV4 (§6.3): high, pushed, one click
        escalation_type = probation_decision.CARD_TYPE
    # mode_hold takes precedence: the action would have run autonomously but was
    # held back by the asset's human_only mode — NOT by low confidence. The
    # operator must understand it's a policy hold, with a one-click approve path.
    elif state.get("mode_hold"):
        escalation_type = "mode_hold"
    # A deterministic gate held the action: its own type, not the generic fallback.
    elif state.get("held_by") in _HELD_BY_TYPE:
        escalation_type = _HELD_BY_TYPE[state["held_by"]]
    elif action in HUMAN_APPROVAL_REQUIRED:
        escalation_type = "destructive_action"
    elif action == "improve_detection":
        escalation_type = "proposed_rule"
    # A miss on a TTP an existing rule covers: not a rule gap, a prevented
    # detection (isolation / ingestion latency / backend down) — distinct type so
    # the operator investigates posture instead of reviewing a duplicate rule.
    elif action == "investigate_detection_gap":
        escalation_type = "detection_blocked"
    elif action not in AUTONOMOUS_ACTIONS:
        escalation_type = "proposed_action"
    else:
        escalation_type = "low_confidence"

    signal = state["signal"]
    steps = list(state.get("suggested_steps") or [])
    loose = _card_attribution(signal)
    if action == "snapshot" and loose is not None:
        # ATT1 (#936): never a command on the VM the card is only filed on — the detection does not
        # name it; the human judges which VM it is about, from the CLI.
        steps.append(
            f"Unattributed detection ({_loose_said(loose)}): judge from the CLI which VM it is "
            "about (`glorfindel pending`, the detection's row) before any snapshot, then "
            "`glorfindel snapshot <group>/<name> --yes` on that one."
        )
    elif action == "snapshot":
        from glorfindel.vm_command import group_and_name
        steps.append(           # the VM by « <groupe>/<nom> », never its full id (MSK3b)
            f"If you confirm the compromise after checking: "
            f"`glorfindel snapshot {group_and_name(signal.get('resource_id', ''))} --yes` "
            "to capture the forensic state."
        )

    # Carry action parameters so the console can approve & execute parameterised
    # actions in one click (not just resource_id-only actions like isolate_vm).
    # block_suspicious_ip needs the IP — extracted from the signal, same source as
    # execute_action uses, so the approved action matches what would have run.
    action_params: dict | None = None
    cut = None
    if action == "block_suspicious_ip":
        ip = _extract_suspicious_ip(signal)
        if ip:
            action_params = {"ip": ip}
            cut = block_cut.on_card(signal, ip, state.get("outcome"), block_cut.system_of(state))    # ISO6b: the cut announced, or not (Q1)
            steps += cut["steps"]
            port = _threat_port(signal)
            if port:
                action_params["port"] = port

    if not state.get("dry_run", False):
        from glorfindel import escalations
        source, exercise_run = _cycle_source(signal)
        esc_id = escalations.record(
            signal_id=signal.get("signal_id", ""),
            resource_id=signal.get("resource_id", ""),
            action=action,
            escalation_type=escalation_type,
            reason=shown,
            run_id=signal.get("context", {}).get("run_id", ""),
            suggested_steps=steps,
            ttp=signal.get("ttp", ""),
            severity=signal.get("severity", ""),
            proposal_id=state.get("proposal_id", ""),
            proposed_query=(state.get("proposed_rule") or {}).get("query", ""),
            confidence=state.get("confidence", 0.0),
            action_params=action_params,
            rule_name=(signal.get("context") or {}).get("rule_name", ""),
            source=source,
            exercise_run=exercise_run,
            explanation=state.get("explanation", ""),
            # IR1a: the plan, for the console's « Verify » — an identity card's only.
            identity_plan=state.get("identity_plan") if escalation_type == "identity_change" else None,
            # SLF1: a detection attributed to no VM says so on its card, never its anchor's name.
            attribution=_card_attribution(signal), breaker=state.get("breaker") or None,   # DJA1: its incident
            # RDW1: the rule's ceiling brought the decision back — the model's proposal kept, said.
            ceiling=_card_ceiling(state), enquete=interrupteur.carte(state),   # ENQ5b: the hypotheses
            corroboration=corroboration.card_field(state.get("corroboration")),     # SEC-A3b: for the console, the bot
            # ISO10c: the isolation proposed says, before the click, that the signal's source is a forensic source —
            # unless its card says it already (ISO10a: an isolation done, its check failed).
            forensic=forensic_source.card_field(signal) if action == "isolate_vm"
            and not (state.get("outcome") or {}).get("forensic_note") else None,
            audit_hint=_audit_hint(signal),     # SEC-A3e: what the audit's table found, a hint, never a proof
            who=state.get("who") if escalation_type == "control_plane_change" else None,     # WHO1: display only
            wrote=(signal.get("context") or {}).get("wrote") if escalation_type == "control_plane_change" else None,
            # AL1c: what a card of the control plane or of an identity is filed on — whatever its
            # type (a cycle that failed on one is filed there too).
            target=_card_target(signal),
        )
        corroboration.held(state, esc_id, escalation_type)      # SEC-A3c: a proof that may still come, waited for
        block_cut.note(esc_id, signal.get("resource_id", ""), (action_params or {}).get("ip", ""), cut)

    # An action that ran (verification failed, or it failed midway) keeps what its
    # outcome says — verified, shadowed_by, uncovered NICs, drain — in the debug file
    # and ChromaDB; it used to be replaced wholesale (third review, T14).
    prior = state.get("outcome") or {}
    kept = prior if escalation_type in ("verification_failed", "write_blocked", "action_failed") else {}
    return {
        **state,
        "outcome": {
            **kept,
            "status": "escalated",
            "escalation_type": escalation_type,
            "reason": state["escalation_reason"],
            "action_pending": action,
            "executed": bool(kept.get("executed", False)),
        },
    }


def verify_action(state: GlorfindelState, *, connector: CloudConnector) -> GlorfindelState:
    """Check that the executed action had the intended effect.

    verified=True  → action confirmed, proceed to store_cycle
    verified=False → action failed, escalate to human
    verified=None  → verification not implemented for this action, proceed without claim
    """
    action = state["action"]
    resource_id = state["signal"].get("resource_id", "")
    outcome = state.get("outcome") or {}

    if outcome.get("status") == "dry_run":
        return {**state, "outcome": {**outcome, "verified": None}, "escalate": False, "escalation_reason": ""}

    # A check that raises (an Azure read failing mid-verification) used to leave the
    # graph: the watch's safety net made it a cycle_failed with an empty action and
    # executed False — an isolation that did happen, mislabelled, with no Revert
    # (sixth review, S9). It is an action that could not be verified, like an
    # unreadable list: the action and its outcome are kept.
    try:
        if action == "isolate_vm":
            # The drain's result counts: rules in place but sessions still open is not a
            # contained VM (measured 2026-10-05).
            from glorfindel.actions import isolation_verdict
            verification = isolation_verdict(connector.verify_isolation(resource_id), outcome)
        elif action == "release_isolation":
            # verified=True only when NO NIC carries an isolation rule any more. The former
            # `not verify_isolation()` meant "at least one NIC uncovered": a release that
            # failed on one NIC (or one direction) passed as verified.
            verification = connector.verify_release(resource_id)
        elif action == "snapshot":
            verification = connector.verify_snapshot(outcome.get("snapshot_id", ""))
        elif action == "block_suspicious_ip":
            raw_s = state["signal"].get("raw_signal", {})
            detected_v = raw_s.get("detected_data", {})
            ip = (
                state["signal"].get("context", {}).get("suspicious_ip")
                or detected_v.get("SourceIP")
                or detected_v.get("DestIP_s")
                or detected_v.get("DestinationIp")
                or detected_v.get("DestinationIPAddress")
                or outcome.get("ip", "")
            )
            from glorfindel.response.policy import as_recorded
            verification = block_cut.verdict(as_recorded(connector.verify_block_ip(ip, resource_id)), outcome,
                                             block_cut.system_of(state))     # L1G; ISO6c: the reason by the system
        else:
            verification = {"verified": None, "method": "not_implemented"}
    except Exception as exc:
        first = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        verification = {"verified": None, "method": "raised",
                        "error": f"vérification en erreur : {first[:200]}"}

    verified = verification.get("verified")
    # An action that changes the network and can't be checked (a list unreadable, a
    # subnet NSG that couldn't be read) is not a success either: the cycle was stored
    # silently, the VM perhaps open (fourth review, Q11). A snapshot in progress stays
    # "no claim" — its job is followed elsewhere.
    unverified = verified is None and action in _CHECKED_ACTIONS
    escalate = verified is False or unverified
    if verified is False:
        escalation_reason = (f"Action '{action}' executed but verification failed: "
                             f"{verification.get('error', 'check failed')}")
    elif unverified:
        escalation_reason = (f"Action '{action}' executed but could not be verified: "
                             f"{verification.get('error', 'Azure unreadable')} — check it by hand")
    else:
        escalation_reason = state.get("escalation_reason", "")
    if escalate and action == "isolate_vm" and outcome.get("same_address_note"):   # ISO7a, R-A08: the card says it too
        escalation_reason = f"{escalation_reason}. {outcome['same_address_note']}"
    if escalate and outcome.get("forensic_note"):    # ISO10a (R-A10): the card of the check says it too
        escalation_reason += f" — {outcome['forensic_note']}"
    # BL1: when Azure was read back — the end of the time to contain (analysis/containment.py),
    # the debug line itself being written later (memory, notification). Only after a read-back
    # that concluded (true or false): none when no check exists for the action, or it raised.
    read_back = {}
    if verification.get("verified") is not None:
        from datetime import datetime, timezone
        read_back = {"verified_at": datetime.now(timezone.utc).isoformat()}
    return {
        **state,
        "outcome": {**outcome, **verification, **({"unverified": True} if unverified else {}),
                    **read_back},
        "escalate": escalate,
        "escalation_reason": escalation_reason,
    }


# Actions whose effect on the network is read back from Azure: unverifiable = escalated.
_CHECKED_ACTIONS = ("isolate_vm", "release_isolation", "block_suspicious_ip")


def _platform_note(outcome: dict) -> str:
    """What an isolation by rules left open, for its notification (sixth review, S7) — and a
    session drain still running on Azure (DRN1): the rules hold, the cut is followed."""
    notes = []
    nics = outcome.get("platform_open") or []
    if nics:
        from glorfindel.actions import PLATFORM_OPEN_NOTE
        notes.append(f"{PLATFORM_OPEN_NOTE} — {', '.join(map(str, nics))}")
    if outcome.get("forensic_note"):                 # ISO10a (R-A10): never said held for that source
        notes.append(str(outcome["forensic_note"]))
    drain = outcome.get("drain") if isinstance(outcome.get("drain"), dict) else {}
    if drain.get("status") == "pending" and outcome.get("drain_followed") is not False:
        # Only a drain the reassertion follows reaches a notification (not followed, the cycle is
        # unverified: a card, policy.isolation_verdict).
        notes.append(str(drain.get("note") or "the sessions' cut pending on Azure, followed"))
    # The fallback's deny cuts a NIC of another VNet with the same address, or that is not known (ISO7a, R-A08).
    notes += [str(outcome["same_address_note"])] if outcome.get("same_address_note") else []
    notes += [str(outcome["quarantine_note"])] if outcome.get("quarantine_note") else []   # ISO36: not tried again
    return " ; ".join(notes)


def _cycle_source(signal: dict) -> tuple[str, str]:
    """The source of a cycle, the one every reader reads (the memory, the card, the breaker, the budget):
    B2's (`_window_source`); on the control plane, WHO2 (#2021): an exercise only when the window's injector
    made the operation (`caller_who.source`, WSUB1), else `real` — its card says why. Unreadable → `unknown`."""
    window = _window_source(signal)
    try:
        if _is_control_plane(signal):
            from glorfindel import caller_who
            return tuple(caller_who.source(window, _card_who(signal, False, window)))
        return window
    except Exception:  # labelling must never break a cycle
        return "unknown", ""


def _window_source(signal: dict) -> tuple[str, str]:
    """B2: (`exercise`, run_id) when an injector's window covers the signal's VM at its time, else
    (`real`, "") — eregion_core/exercise.py, never who made it (`_cycle_source` reads that, WHO2).
    Never shown to the model yet. Unreadable → (`unknown`, "").

    An identity detection (C2) is `real`. A control-plane one the RulePoller says `unattributed` (AL1, AL3:
    on no VM it knows) is read by no VM window, only by the Stratus engine's on its dedicated subscription
    (WSUB1, glorfindel/engine_exercise.py); a `respond` signal has no attribution, and keeps its window."""
    if _is_identity(signal):
        return "real", ""
    if _is_control_plane(signal) and (signal.get("context") or {}).get("attribution") == "unattributed":
        from glorfindel import engine_exercise
        return engine_exercise.source(signal)        # never raises: unreadable → (`unknown`, "")
    try:
        from eregion_core.exercise import source_of
        return source_of(signal.get("resource_id", ""), signal.get("timestamp"),
                         run_id=(signal.get("context") or {}).get("run_id", ""))
    except Exception:  # labelling must never break a cycle
        return "unknown", ""


def store_cycle(state: GlorfindelState, *, memory: CycleMemory) -> GlorfindelState:
    """Persist the completed cycle to vector store and debug JSONL."""
    signal = state["signal"]
    outcome = state.get("outcome") or {}
    run_id = signal.get("context", {}).get("run_id", "")
    source, exercise_run = _cycle_source(signal)

    cycle = {
        "signal_id": signal.get("signal_id", ""),
        "run_id": run_id,
        "ttp": signal.get("ttp", ""),
        "severity": signal.get("severity", ""),
        "resource_type": signal.get("resource_type", ""),
        "event": signal.get("event", ""),
        "reasoning": state["reasoning"],
        "confidence": state["confidence"],
        # RDW1 (Jonathan, 20/11): the model's own proposal, as before the ceiling — what the model reads
        # again does not change; the action brought back stays in the outcome, the ceiling's note and
        # the debug line.
        "action": (state.get("ceiling") or {}).get("proposed") or state["action"],
        "escalate": state["escalate"],
        "escalation_reason": state.get("escalation_reason", ""),
        "outcome": str(outcome),
        "detection_s": signal.get("raw_signal", {}).get("detection_time_s", 0),
        "action_s": outcome.get("action_s", 0),
        "past_cycles_used": [c.get("summary", "") for c in state.get("past_cycles", [])],
        "resolved_autonomy_mode": state.get("autonomy_mode", ""),
        "autonomy_gate": state.get("autonomy_gate") or {},
        "source": source,
        "exercise_run": exercise_run,
        # SEC-I (V-11): the VM and the rule, which the retrieval weighs and bounds (never in the
        # cycle's text, so never in what the model reads) — no VM for a detection attributed to
        # none (its resource id is an anchor); corroborated: its verdict said so (SEC-A3b).
        "resource_id": "" if (signal.get("context") or {}).get("attribution") == "unattributed"
                       else signal.get("resource_id", ""),
        "rule_name": (signal.get("context") or {}).get("rule_name", ""),
        "corroborated": (state.get("corroboration") or {}).get("status") == "corroborated",
    }
    # ChromaDB write — non-fatal: debug JSONL must still be written on failure. Never a
    # control-plane cycle (AL1): decided by the code, not the model, on a VM that may be an
    # anchor — retrieved by similarity (TTP, severity…), it would be served as a precedent
    # to a data-plane decision. Its debug line is written. Nor an identity cycle (C2): its
    # text names a user (a UPN), and the memory feeds the model.
    try:
        if not (_is_control_plane(signal) or _is_identity(signal) or state.get("decided_by") == "probation"):
            memory.store(cycle)                 # LEV4 (§6.3): never a cycle the probation decided
    except Exception as exc:
        _console.print(f"[yellow]store_cycle: ChromaDB write failed: {_outside(exc)}[/yellow]")

    # Notify autonomous actions (not escalations, not dry-run)
    # Non-fatal: webhook/notification failure must not suppress the debug file
    try:
        if (
            not state.get("dry_run")
            and not state.get("escalate")
            and outcome.get("executed")
            and outcome.get("status") not in ("dry_run", "no_op")
            and outcome.get("verified") is not False
        ):
            from glorfindel.escalations import notify_action
            # JUG1: the card to judge first, then its announcement (as DRN2: the card, then what
            # is said of it) — both once per action, by its key.
            card = _record_executed(state, source, exercise_run)
            notify_action(
                action=state["action"],
                resource_id=signal.get("resource_id", ""),
                run_id=run_id,
                confidence=state["confidence"],
                explanation=state.get("explanation", ""),
                verified=outcome.get("verified"),
                ttp=signal.get("ttp", ""),
                severity=signal.get("severity", ""),
                # An isolation by rules leaves Azure's DNS / IMDS reachable: said where the
                # autonomous action is announced, not only buried in the outcome (S7).
                note=(_platform_note(outcome) if state["action"] == "isolate_vm"
                      else block_cut.said_done(state["action"], outcome, block_cut.system_of(state))),
                key=_executed_key(state),
                card=card,
                mode=state.get("autonomy_mode", ""),
            )
    except Exception as exc:
        _console.print(f"[yellow]store_cycle: notify_action failed: {_outside(exc)}[/yellow]")

    _record_uncontained(state, source, exercise_run)
    _record_floor_card(state, source, exercise_run)
    _record_ceiling_card(state, source, exercise_run)
    from glorfindel import lateral          # SEC2d: the card of a source in the client's network, apart
    lateral.record_card(state, source, exercise_run)
    interrupteur.retenir(state)             # ENQ5b: the enquiry's memory per object, written by the watch (§5.5)

    # DOS3: the dossier's step 0, after the action and its check, with no call (glorfindel/dossier.py);
    # then the debug JSONL — always written, even if ChromaDB or webhook failed — names its file.
    from glorfindel import dossier
    data_plane = not (_is_control_plane(signal) or _is_identity(signal))
    _write_debug_record(state, dossier.at_cycle_end(state, data_plane, source, exercise_run))
    return state


# JUG1 (#760): what a card of an autonomous action keeps of the detection's row — a few values,
# each cut: the evidence it was taken on, never the whole row.
_EVIDENCE_KEPT = 8
_EVIDENCE_MAX = 200
_EXECUTED_ACTIONS = ("isolate_vm", "block_suspicious_ip")


def _executed_ip(state: GlorfindelState) -> str:
    if state.get("action") != "block_suspicious_ip":
        return ""
    return str((state.get("outcome") or {}).get("ip") or _extract_suspicious_ip(state["signal"]) or "")


def _executed_key(state: GlorfindelState) -> str:
    """The key of this cycle's action (escalations.executed_key): its card and its announcement."""
    from glorfindel.escalations import executed_key
    signal = state["signal"]
    return executed_key(signal.get("signal_id", ""), signal.get("resource_id", ""),
                        state.get("action", ""), _executed_ip(state))


def _evidence(signal: dict) -> list[str]:
    """The values of the detection's row (the RulePoller's first row), « column: value », cut."""
    raw = signal.get("raw_signal") or {}
    row = raw.get("first_result_row") or raw.get("detected_data") or {}
    if not isinstance(row, dict):
        return []
    return [f"{str(k)[:60]}: {str(v)[:_EVIDENCE_MAX]}"
            for k, v in list(row.items())[:_EVIDENCE_KEPT] if v not in (None, "", [], {})]


def _verification_of(outcome: dict) -> dict:
    """What the check read back on Azure, for the card: how, when, what it covers."""
    keys = ("verified", "method", "verified_at", "nics_covered", "nsg", "nsg_scope", "scoped", "ip")
    out = {k: outcome[k] for k in keys if outcome.get(k) not in (None, "")}
    drain = outcome.get("drain") if isinstance(outcome.get("drain"), dict) else {}
    if drain.get("status"):
        out["drain"] = str(drain["status"])
    return out


def _record_executed(state: GlorfindelState, source: str, exercise_run: str) -> str:
    """JUG1 (#760): the card « exécutée » of a disruptive action Glorfindel took alone, once its
    check held — to judge in TO JUDGE (Right, Wrong, Unsure), counted among the disruptive
    actions (`escalations.observation_report`). It changes nothing of the action nor of the
    autonomy: nothing to approve on it (its type is not approvable), its undoing by the usual
    paths. One per action, by its key, after a restart of the watch too; a snapshot or a release
    makes none. Its id, or "" when there is none — never a stop: the announcement still goes."""
    outcome = state.get("outcome") or {}
    action = state.get("action", "")
    if (action not in _EXECUTED_ACTIONS or state.get("dry_run") or state.get("escalate")
            or not outcome.get("executed") or outcome.get("verified") is not True):
        return ""
    signal = state["signal"]
    rid = signal.get("resource_id", "")
    mode = state.get("autonomy_mode", "") or "?"
    ip = _executed_ip(state)
    port = _threat_port(signal) if ip else None
    verification = _verification_of(outcome)
    note = (_platform_note(outcome) if action == "isolate_vm"
            else block_cut.said_done(action, outcome, block_cut.system_of(state)))
    from glorfindel import escalations
    label = escalations._ACTION_LABELS.get(action, action)
    # MSK3b (#787): the VM by « <groupe>/<nom> », never its name alone — the step is copied to
    # another terminal, or on a subscription where another group holds a VM of that name.
    from glorfindel.vm_command import group_and_name
    vm = group_and_name(rid)
    undo = (f"`glorfindel release {vm} --yes`" if action == "isolate_vm"
            else f"`glorfindel unblock {ip or '<ip>'} {vm} --yes`")
    reason = (f"{label}{f' ({ip})' if ip else ''} by Glorfindel alone (mode {mode}), checked on Azure"
              + (f" ({verification['method']})" if verification.get("method") else "") + "."
              + (f" {note}." if note else "")
              + corroboration.said_after(state.get("corroboration"))       # SEC-A3b: the proof it ran on
              + " To judge: Right if the action was justified and proportionate, Wrong otherwise.")
    executed = {"action": action, "mode": mode, "verification": verification,
                "evidence": _evidence(signal), "at": outcome.get("verified_at") or ""}
    if ip:
        executed["ip"] = ip
    if note:
        executed["note"] = note
    try:
        return escalations.record(
            signal_id=signal.get("signal_id", ""), resource_id=rid, action=action,
            escalation_type=escalations.EXECUTED_TYPE, reason=reason,
            run_id=(signal.get("context") or {}).get("run_id", ""),
            suggested_steps=[f"If it is judged wrong, undo it by the usual path: {undo}."],
            ttp=signal.get("ttp", ""), severity=signal.get("severity", ""),
            confidence=state.get("confidence", 0.0),
            action_params=({"ip": ip, **({"port": port} if port else {})} if ip else None),
            rule_name=(signal.get("context") or {}).get("rule_name", ""),
            source=source, exercise_run=exercise_run, explanation=state.get("explanation", ""),
            target=_card_target(signal), action_key=_executed_key(state), executed=executed,
            attribution=_card_attribution(signal), corroboration=corroboration.card_field(state.get("corroboration")),
        )
    except Exception as exc:          # said, and the announcement and the debug line still go
        _console.print(f"[red]store_cycle: card of the autonomous action '{_esc_markup(action)}' "
                       f"not written — {_esc_markup(str(exc))}[/red]")
        return ""


def _audit_hint(signal: dict) -> dict | None:
    """SEC-A3e (#1699): what the audit channel's table found for this card, shown as a hint — never a
    proof (CR17), never read before an action nor to decide one: only where a card is filed, out of
    dry-run. The floor's card (store_cycle) and the compromise's (verify_action) read it after an action
    that ran alone, in the same cycle, with no effect on it. One query, bounded (`audit_source.card_hint`,
    which never raises)."""
    from glorfindel import audit_source
    return audit_source.card_hint(signal)


def _record_floor_card(state: GlorfindelState, source: str, exercise_run: str) -> None:
    """B3a (SEC-E, #846): the model's own action ran alone, as its gates judged it, on a VM where
    the floor's facts are confirmed — the floor's card apart, which proposes isolate_vm to a human
    (approvable in one click), whatever the action's outcome. A cycle the decision escalated has
    it already: its card is the floor's. Never in dry-run."""
    if not state.get("floor_card") or state.get("dry_run"):
        return
    signal = state["signal"]
    try:
        from glorfindel import escalations
        escalations.record(
            signal_id=signal.get("signal_id", ""),
            resource_id=signal.get("resource_id", ""),
            action="isolate_vm",
            escalation_type=FLOOR_TYPE,
            reason=str(state.get("floor") or ""),
            run_id=(signal.get("context") or {}).get("run_id", ""), enquete=interrupteur.carte(state),
            suggested_steps=interrupteur.etapes(state) or [         # ENQ5b: V-11 extended has its own steps
                "Judge the VM: a brute force that succeeded, then root, read in its Syslog lines — "
                "a local account of the VM may have written them.",
                "Approve the isolation if the VM is compromised; otherwise, find who writes these lines.",
            ],
            ttp=signal.get("ttp", ""),
            severity=signal.get("severity", ""),
            confidence=state.get("confidence", 0.0),
            rule_name=(signal.get("context") or {}).get("rule_name", ""),
            source=source,
            exercise_run=exercise_run,
            target=_card_target(signal),
            explanation=state.get("explanation", ""),
            attribution=_card_attribution(signal),
            ceiling=_card_ceiling(state), audit_hint=_audit_hint(signal),     # SEC-A3e: a hint, never a proof
        )
    except Exception as exc:          # said, and the debug line still written
        _console.print(f"[red]store_cycle: card of the floor (B3a) not written — {_outside(exc)}[/red]")


def _floor_after_ceiling(floor: str, ceiling: dict) -> str:
    """B3a's reason when the rule's ceiling brought the decision back (RDW1): the floor first, its
    « model's choice » the model's own proposal, never the snapshot the ceiling left; the ceiling after."""
    lowered, proposed = ceiling.get("lowered") or "snapshot", ceiling.get("proposed") or "?"
    floor = floor.replace(f"Le choix du modèle : '{lowered}' (",
                          f"Le choix du modèle : '{proposed}', ramené à '{lowered}' par le plafond de la règle (", 1)
    # No card of the ceiling beside the floor's (`decide`): the isolation is the floor's card's to approve.
    said = str(ceiling.get("reason") or "").replace("proposé sur la carte du plafond", "proposé sur la carte du plancher")
    return f"{floor} — {said}".rstrip(" —")


# RDW1 (#994; Jonathan, 20/11): the card of the rule's ceiling — the model's isolation proposed to a
# human, approvable in one click, never run by the ceiling, whatever the mode (B3a's floor's model).
CEILING_TYPE = "ceiling_proposal"


def _record_ceiling_card(state: GlorfindelState, source: str, exercise_run: str) -> None:
    """RDW1: the card of the rule's ceiling, apart from the decision's — written whatever the mode and
    the action's outcome: it proposes the model's isolation (`isolate_vm`, approvable in one click under
    the approval's usual guards), or, the model having proposed another action above the ceiling,
    nothing to approve (its reason says it). The snapshot ran as the mode allowed, or waits on the
    decision's card. Never on a detection that names no VM, nor beside the floor's card (`decide`).
    Never in dry-run."""
    ceiling = state.get("ceiling") or {}
    if not state.get("ceiling_card") or not ceiling or state.get("dry_run"):
        return
    signal = state["signal"]
    proposed = str(ceiling.get("proposed") or "")
    action = "isolate_vm" if proposed == "isolate_vm" else ""
    outcome = state.get("outcome") or {}
    snap = outcome.get("snapshot_id") if outcome.get("executed") else ""
    held = ""
    if state.get("escalate") and state.get("held_by"):
        # A gate held the decision before the ceiling (the confidence, the telemetry…): said here too.
        held = str(state.get("escalation_reason") or "").replace(f"{ceiling.get('reason')} — ", "", 1)
    reason = (str(ceiling.get("reason") or "") + (f" Snapshot taken: {snap}." if snap else "")
              + (f" — {held}" if held else ""))
    try:
        from glorfindel import escalations
        escalations.record(
            signal_id=signal.get("signal_id", ""),
            resource_id=signal.get("resource_id", ""),
            action=action,
            escalation_type=CEILING_TYPE,
            reason=reason,
            run_id=(signal.get("context") or {}).get("run_id", ""), enquete=interrupteur.carte(state),
            suggested_steps=[
                "Judge the VM: the rule proves only a write rate, which a backup reaches too (the "
                "processes that write, renamed files, new extensions).",
                ("Approve the isolation if the VM is encrypting; otherwise, acknowledge the card." if action else
                 f"`{proposed}` is left to do by hand if the VM justifies it; otherwise, acknowledge the card."),
            ],
            ttp=signal.get("ttp", ""),
            severity=signal.get("severity", ""),
            confidence=float(ceiling.get("confidence") or 0.0),
            rule_name=(signal.get("context") or {}).get("rule_name", ""),
            source=source,
            exercise_run=exercise_run,
            target=_card_target(signal),
            explanation=state.get("explanation", ""),
            attribution=_card_attribution(signal),
            ceiling=_card_ceiling(state),
        )
    except Exception as exc:          # said, and the debug line still written
        _console.print(f"[red]store_cycle: card of the rule's ceiling (RDW1) not written — {_outside(exc)}[/red]")


def _record_uncontained(state: GlorfindelState, source: str, exercise_run: str) -> None:
    """The card of a characterized detection a snapshot alone answered (V-11), once the
    snapshot ran: no action on it (it has run; nothing is approvable in one click), its
    id in the reason. A decision escalated on the way (the snapshot failed, its check
    failed) has its own card already."""
    outcome = state.get("outcome") or {}
    if (not state.get("uncontained") or state.get("dry_run") or state.get("escalate")
            or not outcome.get("executed")):
        return
    signal = state["signal"]
    snap = outcome.get("snapshot_id") or ""
    try:
        from glorfindel import escalations
        escalations.record(
            signal_id=signal.get("signal_id", ""),
            resource_id=signal.get("resource_id", ""),
            action="",
            escalation_type="uncontained_detection",
            reason=state["uncontained"] + (f" Snapshot taken: {snap}." if snap else ""),
            run_id=(signal.get("context") or {}).get("run_id", ""),
            suggested_steps=list(state.get("suggested_steps") or []),
            ttp=signal.get("ttp", ""),
            severity=signal.get("severity", ""),
            confidence=state.get("confidence", 0.0),
            rule_name=(signal.get("context") or {}).get("rule_name", ""),
            source=source,
            exercise_run=exercise_run,
            explanation=state.get("explanation", ""),
            attribution=_card_attribution(signal),
            ceiling=_card_ceiling(state),
        )
    except Exception as exc:          # said, and the debug line still written
        _console.print(f"[red]store_cycle: card of the uncontained detection not written — {_outside(exc)}[/red]")


def _write_debug_record(state: GlorfindelState, dossier_file: str = "") -> None:
    """Append the cycle to runs/glorfindel/<run_id>_debug.jsonl (no-op without a run_id); the name of
    its dossier's file (DOS3), never its content; WHO1's `who` (T0I1: the T0's guard, analysis/containment.py)."""
    import json
    from datetime import datetime, timezone

    signal = state["signal"]
    run_id = signal.get("context", {}).get("run_id", "")
    if not run_id:
        return
    debug_record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "signal": signal,
        "past_cycles": state.get("past_cycles", []),
        "reasoning": state.get("reasoning", ""),
        "confidence": state.get("confidence", 0.0),
        "action": state.get("action", ""),
        "escalate": state.get("escalate", False),
        "escalation_reason": state.get("escalation_reason", ""),
        "outcome": state.get("outcome") or {},
        "llm_usage": state.get("llm_usage"),
        "resolved_autonomy_mode": state.get("autonomy_mode", ""),
    }
    # OV1 (#399): real traffic or an exercise, as the memory and the card say it — the console
    # counts the real one on its overview, the exercises in Dagorlad. Never shown to the model.
    # A label that cannot be read never costs the line: it is a failed cycle's last trace.
    try:
        debug_record["source"], debug_record["exercise_run"] = _cycle_source(signal)
    except Exception:
        debug_record["source"], debug_record["exercise_run"] = "unknown", ""
    debug_record.update({k: state[k] for k in ("autonomy_gate", "cycle_error", "telemetry_gaps", "who") if state.get(k)})
    # D-1, DOS2: how the decision was drawn and with what — the model, its sampling, the settings, the
    # version, the rule's fingerprint (glorfindel/cycle_line.py). Never in the memory's cycle.
    from glorfindel.cycle_line import decision_fields
    debug_record.update(decision_fields(state), **({"dossier": dossier_file} if dossier_file else {}))
    # RDW1's `ceiling`: the model's proposal and what the rule's ceiling made of it — the trail of the guard.
    debug_record.update({k: state[k] for k in ("uncontained", "floor", "ceiling", "enquete", "corroboration") if state.get(k)})
    # SEC18: in the watch's own directory, runs/glorfindel/ — no injector writes there.
    from eregion_core import channel_reader, runs_layout
    out = runs_layout.dir_of(runs_layout.GLORFINDEL) / f"{run_id}_debug.jsonl"
    # SEC16: a regular file only, never through a link, never blocking. Refused, or any error of
    # the write, the cycle goes on (its line lost: it has acted, it is no failed cycle), said once
    # in the log.
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        channel_reader.append_line(out, json.dumps(debug_record, default=str))
    except OSError as exc:
        why = channel_reader.why_not_written(exc)
        if channel_reader.say_once(out, why):
            _console.print(f"[red]debug not written: {_esc_markup(out.name)} — {_esc_markup(why)} "
                           "(runs/ is written as it is read)[/red]")


def _detection_blocked(
    state: GlorfindelState, rule, actions_summary: str
) -> GlorfindelState:
    """State for a miss on a TTP an existing rule already covers.

    No LLM call, no proposal recorded: the deterministic finding is "a rule for
    this TTP exists, so authoring another one is noise". What the operator needs
    is the reason detection was PREVENTED — an isolation cutting the agent off,
    ingestion latency above the rule's expected_latency_s, or an unreachable
    backend. escalate_to_human turns this into a `detection_blocked` escalation.
    """
    signal = state["signal"]
    ttp = signal.get("ttp", "")
    reasons = [
        f"Le TTP {ttp} est déjà couvert par la règle '{rule.name}' "
        f"(expected_latency_s={rule.expected_latency_s or 'non défini'}) — "
        f"aucune règle manquante, la détection a été EMPÊCHÉE."
    ]
    if actions_summary:
        reasons.append(
            f"Actions déjà prises sur cette ressource : {actions_summary}. "
            f"Une isolation NSG coupe l'agent (AMA/Syslog) et le trafic sortant "
            f"— cause la plus probable du raté."
        )
    if not rule.enabled or not rule.workspace_id:
        reasons.append(
            "⚠ La règle est chargée mais NON pollable (aucun backend de monitoring "
            "résolu) — elle ne peut pas fire tant que glorfindel-config.yaml n'est "
            "pas corrigé."
        )

    resource_id = signal.get("resource_id", "")
    from glorfindel.vm_command import group_and_name   # the reset step's VM (MSK3b)
    return {
        **state,
        "reasoning": " ".join(reasons),
        # Déterministe (présence d'une règle), pas une confiance de modèle.
        "confidence": 1.0,
        "action": "investigate_detection_gap",
        "reversible": True,
        "explanation": (
            f"Rule `{rule.name}` exists for {ttp}: no rule proposed. "
            f"Check the posture, the ingestion latency and the backend's state."
        ),
        "escalate": True,
        "escalation_reason": " ".join(reasons),
        "suggested_steps": [
            f"glorfindel list  — check that no leftover isolation or block cuts {resource_id}",
            f"glorfindel reset {group_and_name(resource_id)} --yes  — if the isolation is a leftover",
            f"Replay the query of `{rule.name}` in Log Analytics over the attack's window "
            f"(an ingestion latency above expected_latency_s?)",
            "Check the backend's state (the console's DETECT node, the Glorfindel page / rule_status.json)",
        ],
        "proposed_rule": None,
        "proposal_id": "",
        "outcome": None,
    }


def propose_detection_rule(
    state: GlorfindelState, *, model: str, incidents: IncidentRegistry | None = None
) -> GlorfindelState:
    """Call LLM to propose an improved detection rule after a detection_missed signal.

    Uses a focused prompt distinct from the main security_decision flow.
    The proposal is stored in state['proposed_rule'] and persisted by store_cycle.
    Delegates the grounded LLM call to detection_authoring.author_rule.
    """
    signal = state["signal"]
    raw = signal.get("raw_signal", {})
    hints = raw.get("detection_hints", {})
    ctx = signal.get("context", {})

    # Skip if RulePoller already detected this TTP recently — detection_missed
    # is a false negative from Annatar's feedback watcher not finding the watch file
    # fast enough. No new rule needed.
    # detection_timeout_s is in context (Annatar puts metrics there), not raw_signal.
    # Annatar waits detection_timeout_s + 120s before emitting detection_missed, so
    # the RulePoller match could be up to (timeout + 180s) old when we get here.
    ttp = signal.get("ttp", "")
    from glorfindel.signal_origin import duration_refusal
    # Finite and bounded (SEC8): a duration out of bounds reads as the default.
    detection_timeout_s = (float(ctx["detection_timeout_s"]) if "detection_timeout_s" in ctx
                           and not duration_refusal("detection_timeout_s", ctx["detection_timeout_s"])
                           else 300.0)
    from glorfindel.detection_rules import rulepoller_recently_matched
    if rulepoller_recently_matched(ttp, detection_timeout_s + 180):
        _console.print(
            f"  [dim]propose_detection_rule: RulePoller matched '{_outside(ttp)}' recently "
            f"— detection_missed is a false negative, skipping proposal[/dim]"
        )
        # Nothing for a human to do: route straight to store_cycle (debug trail kept).
        # Returning the bare state used to flow into escalate_to_human and record an
        # empty `proposed_action` escalation — the noise this path exists to avoid.
        return {
            **state,
            "escalate": False,
            "escalation_reason": "",
            "outcome": {"status": "skipped", "reason": "rulepoller_recently_matched",
                        "executed": False},
        }

    failed_query = ctx.get("failed_query") or raw.get("failed_query", "(unknown)")
    source = raw.get("detection_source", "azure_monitor")
    # The workspace queried comes from Glorfindel's config (SEC8), never from the line: the
    # one it names if it is configured, the configured one if it names none, else none.
    from glorfindel.signal_origin import config_workspace
    workspace_id = config_workspace(ctx.get("workspace_id", ""))

    # Check if an action was already taken on this VM — timeout may be caused by
    # the action (e.g. isolate_vm cuts off AMA) rather than a bad detection rule.
    actions_summary = ""
    if incidents is not None:
        inc = incidents.get_active(signal.get("resource_id", ""))
        if inc and inc.actions_taken:
            actions_summary = ", ".join(
                f"{a['action']} (at {a.get('timestamp', '?')})" for a in inc.actions_taken
            )

    # Gate: a rule already covers this TTP → the miss is NOT a rule gap.
    # Authoring here duplicates a curated rule (first e2e campaign run: T1110 and
    # T1041 both re-authored while ssh-brute-force / data-exfiltration-blob existed,
    # the misses being caused by a leftover isolation cutting AMA + egress).
    # A miss on a covered TTP means detection was PREVENTED — posture, ingestion
    # latency or an unreachable backend — so escalate that instead of a duplicate.
    # Fail OPEN (author as before) if the config/rules can't be read: a broken
    # config must not silence the purple loop, only the gate.
    try:
        existing_rule = _find_rule_for_ttp(ttp, glorfindel_cfg=load_glorfindel_config())
    except Exception as e:
        _console.print(f"  [dim]rule-coverage gate unavailable: {_outside(e)}[/dim]")
        existing_rule = None
    if existing_rule is not None:
        return _detection_blocked(state, existing_rule, actions_summary)

    incident_context = ""
    if actions_summary:
        incident_context = f"""\
== IMPORTANT: actions already taken on this resource ==
{actions_summary}

If one of these actions (e.g. isolate_vm) could have cut off the monitoring agent (AMA/syslog),
the detection timeout may be caused by that action — not by a bad detection rule.
In that case, note this in your analysis and set confidence accordingly.
The existing rule may be correct and no change needed."""

    # Grounded authoring: introspect the real table schema (getschema) when we have a
    # live workspace. dry_run / no workspace → detector=None → engine authors without
    # the schema block (prior behaviour), no Azure call.
    detector = None
    if not state.get("dry_run") and workspace_id and source in ("azure_monitor", "sentinel"):
        try:
            from glorfindel.detectors import detector_for
            detector = detector_for(source, workspace_id=workspace_id)
        except Exception as e:  # never let detector wiring break authoring
            _console.print(f"  [dim]schema introspection unavailable: {_outside(e)}[/dim]")

    past_summaries = [c.get("summary", "") for c in state.get("past_cycles", []) if c.get("summary")]
    proposed_rule = author_rule(
        ttp=ttp,
        resource_id=signal.get("resource_id", ""),
        source=source,
        workspace_id=workspace_id,
        model=model,
        detector=detector,
        attack_summary=hints.get("attack_commands_summary", ""),
        expected_indicators=hints.get("expected_indicators") or [],
        failed_query=failed_query,
        detection_timeout_s=ctx.get("detection_timeout_s"),
        past_summaries=past_summaries,
        incident_context=incident_context,
    )
    d = proposed_rule  # field access below mirrors the proposal dict

    from glorfindel import proposed_rules as _pr
    # SEC-A4b: judged as soon as the model proposes it, by the reader of the load and of the
    # approval — a rule its approval would refuse (its rows name no VM but by their host name) is
    # recorded unapprovable, and its card carries no proposal to approve.
    unapprovable = _pr.approval_refusal(d.get("source") or source, d.get("query") or "")

    # Save the proposed rule immediately so proposal_id is available for the
    # escalation card (escalate_to_human runs before store_cycle).
    pid = ""
    if not state.get("dry_run"):
        run_id = signal.get("context", {}).get("run_id", "")
        # grounded_schema is audit metadata (kept in state/debug.jsonl), not a
        # record() field — strip it from the persisted-proposal kwargs.
        record_kwargs = {k: v for k, v in proposed_rule.items() if k != "grounded_schema"}
        pid = _pr.record(
            run_id=run_id,
            signal_id=signal.get("signal_id", ""),
            ttp=signal.get("ttp", ""),
            resource_id=signal.get("resource_id", ""),
            **record_kwargs,
        )

    if unapprovable:
        # Said on the card, never offered: no proposal id, so no Approve (console) nor
        # approve-rule (CLI); the recorded proposal keeps its reason, outside `pending`.
        return {
            **state,
            "reasoning": d["analysis"],
            "confidence": d["confidence"],
            "action": "improve_detection",
            "reversible": True,
            "explanation": d["explanation"],
            "escalate": True,
            "escalation_reason": f"Règle proposée non approuvable : {unapprovable}.\n\n{d['analysis']}",
            "suggested_steps": [
                f"The proposed query for {signal.get('ttp', '')} cannot be approved: its rows do not "
                "carry `_ResourceId` (nor, on a storage table, `CallerIpAddress`) as Azure wrote them",
                "Write the rule by hand in the client's layer, `_ResourceId` kept in its last `project` "
                "or `summarize … by`, or re-run the scenario for a new proposal",
            ],
            "proposed_rule": {**proposed_rule, "unapprovable": unapprovable, "recorded_id": pid},
            "proposal_id": "",
            "outcome": None,
        }

    return {
        **state,
        "reasoning": d["analysis"],
        "confidence": d["confidence"],
        "action": "improve_detection",
        "reversible": True,
        "explanation": d["explanation"],
        "escalate": True,
        "escalation_reason": d["analysis"],
        "suggested_steps": [
            f"Review the proposed query for {signal.get('ttp', '')}",
            "Test it in Log Analytics against recent data",
            f"glorfindel approve-rule {pid or '<id>'}  (or Approve on its card in the console, Glorfindel page)",
            "Re-run the scenario to validate detection",
        ],
        "proposed_rule": proposed_rule,
        "proposal_id": pid,
        "outcome": None,
    }


def _route_after_propose(state: GlorfindelState) -> str:
    # A proposal / detection_blocked escalates; a skipped false negative only stores.
    return "escalate_to_human" if state.get("escalate") else "store_cycle"


def _route_after_verify(state: GlorfindelState) -> str:
    outcome = state.get("outcome") or {}
    # False, or None on an action whose effect must be read back (Q11): escalate.
    # None elsewhere (a snapshot in progress, not implemented) proceeds to store.
    if outcome.get("verified") is False or outcome.get("unverified"):
        return "escalate_to_human"
    return "store_cycle"


def _route_after_load_context(state: GlorfindelState) -> str:
    if state["signal"].get("event") == "detection_missed":
        return "propose_detection_rule"
    return "poll_detection"


def _route_after_decide(state: GlorfindelState) -> str:
    action = state["action"]
    if state["escalate"]:
        return "escalate_to_human"
    # Never an action on an identity detection (C2), whatever the decision says: the
    # second lock, after `decide`'s.
    if _is_identity(state["signal"]):
        return "escalate_to_human"
    if action in HUMAN_APPROVAL_REQUIRED:
        return "escalate_to_human"
    if action not in AUTONOMOUS_ACTIONS:
        return "escalate_to_human"  # proposed unknown action — always escalate
    return "execute_action"


def _route_after_execute(state: GlorfindelState) -> str:
    # An action that could not run (read-only guard, IAM 403, other Azure failure)
    # must be escalated (visible), not verified.
    if (state.get("outcome") or {}).get("status") in ("write_blocked", "action_failed", "release_held"):
        return "escalate_to_human"           # LEV3: a lift held at its gesture is no executed one to verify
    return "verify_action"


# ── Graph builder ─────────────────────────────────────────────────────────────

def _build_graph(
    memory: CycleMemory,
    connector: CloudConnector,
    model: str,
    incidents: IncidentRegistry | None = None,
    autonomy=None,
    autonomy_override: str | None = None,
    readiness_gate=None,
):
    if incidents is None:
        incidents = IncidentRegistry(path=".glorfindel/incidents.jsonl")

    graph = StateGraph(GlorfindelState)

    graph.add_node("load_context", lambda s: load_context(s, memory=memory, incidents=incidents))
    graph.add_node("poll_detection", lambda s: poll_detection(
        s, ip_owners=getattr(connector, "private_ip_owners", None)))
    # B3a: once resolved, what the detection confirms on its VM goes to the VM's incident.
    graph.add_node("confirm_facts", lambda s: confirm_facts(s, incidents=incidents))
    graph.add_node("investigate", lambda s: investigate(s, model=model, connector=connector))
    graph.add_node("decide", lambda s: decide(
        s, model=model, autonomy=autonomy, autonomy_override=autonomy_override,
        readiness_gate=readiness_gate))
    graph.add_node("execute_action", lambda s: execute_action(s, connector=connector, incidents=incidents))
    # COR1: after the check, a compromise's card — never hidden behind an autonomous action.
    graph.add_node("verify_action", lambda s: compromise_card(verify_action(s, connector=connector)))
    graph.add_node("escalate_to_human", escalate_to_human)
    graph.add_node("store_cycle", lambda s: store_cycle(s, memory=memory))
    graph.add_node(
        "propose_detection_rule",
        lambda s: propose_detection_rule(s, model=model, incidents=incidents),
    )

    graph.set_entry_point("load_context")
    graph.add_conditional_edges("load_context", _route_after_load_context)
    graph.add_edge("poll_detection", "confirm_facts")
    graph.add_edge("confirm_facts", "investigate")
    graph.add_edge("investigate", "decide")
    graph.add_conditional_edges("decide", _route_after_decide)
    graph.add_conditional_edges("execute_action", _route_after_execute)
    graph.add_conditional_edges("verify_action", _route_after_verify)
    graph.add_conditional_edges("propose_detection_rule", _route_after_propose)
    graph.add_edge("escalate_to_human", "store_cycle")
    graph.add_edge("store_cycle", END)

    return graph.compile()


# ── Public API ────────────────────────────────────────────────────────────────

class GlorfindelAgent:
    def __init__(
        self,
        connector: CloudConnector | None = None,
        memory_path: str | None = None,
        incidents_path: str | None = None,
        model: str = "",
        dry_run: bool = False,
        autonomy=None,
        autonomy_default: str | None = None,
        readiness_gate=True,
    ):
        from glorfindel.actions import AzureConnector
        interrupteur.verifier()        # ENQ5b: GLORFINDEL_ENQUIRY (and its T, N) refused here when it is none of theirs
        self.dry_run = dry_run
        # SEC17 (V-12): a past cycle older than the config's bound (90 days) is no precedent.
        from glorfindel.config import memory_max_age_days
        self.memory = CycleMemory(path=memory_path, max_age_days=memory_max_age_days())
        self.connector = connector or AzureConnector(dry_run=dry_run)
        self.incidents = IncidentRegistry(path=incidents_path)
        self.model = model or glorfindel_model()

        # Autonomy policy. autonomy_default is the session override (watch --mode).
        # When an explicit AutonomyConfig is injected (tests), the graph uses it as-is.
        # Otherwise the graph reloads config FRESH each cycle (hot-pickup of console
        # dropdown changes) — self.autonomy here is only for the startup banner / display.
        self._autonomy_explicit = autonomy if autonomy is not None else None
        self._autonomy_override = autonomy_default
        # Set when glorfindel-config.yaml can't be read at startup: decide() then runs
        # every VM in human_only, --mode included — the banner says so (G2 review).
        self.config_error = ""
        if autonomy is None:
            try:
                from glorfindel.config import load_glorfindel_config
                autonomy = load_glorfindel_config().autonomy
            except Exception as exc:
                from glorfindel.config import AutonomyConfig
                autonomy = AutonomyConfig()
                self.config_error = _first_line(exc)
        if autonomy_default and not self.config_error:
            autonomy.default = autonomy_default
        self.autonomy = autonomy

        # Readiness gate (L6): on by default whenever actions are real. In dry-run
        # nothing executes, so there is nothing to hold back.
        if readiness_gate is True:
            from glorfindel.readiness import ReadinessGate
            readiness_gate = None if dry_run else ReadinessGate(self.connector)
        self._graph = _build_graph(
            self.memory, self.connector, self.model, self.incidents,
            autonomy=self._autonomy_explicit,          # None in prod → decide reloads fresh
            autonomy_override=self._autonomy_override,  # --mode stays pinned across reloads
            readiness_gate=readiness_gate or None,
        )

    def respond(self, signal: dict) -> GlorfindelState:
        """Process a single signal and return the final state."""
        initial: GlorfindelState = {   # SEC-A3b: the verdict beside the signal; a key coming in, taken off
            "signal": corroboration.strip(signal), "corroboration": corroboration.carried(signal),
            "past_cycles": [],
            "incident": None,
            "dry_run": self.dry_run,
            "reasoning": "",
            "confidence": 0.0,
            "action": "",
            "reversible": True,
            "explanation": "",
            "escalate": False,
            "escalation_reason": "",
            "outcome": None,
            "autonomy_mode": "",
            "mode_hold": False,
            "cycle_error": "",
            "telemetry_gaps": [],
        }
        try:
            return self._graph.invoke(initial)
        except Exception as exc:
            return record_cycle_failure(signal, exc, stage="graph", dry_run=self.dry_run)


def record_cycle_failure(
    signal: dict, exc: BaseException, *, stage: str, dry_run: bool = False
) -> GlorfindelState:
    """Last-resort boundary: a cycle that raised still leaves a visible trace.

    Before this, an exception anywhere in a cycle (an unreadable file, a connector
    error in verify, a detection backend down while polling an attack) reached the
    watch worker's catch-all and ended as a single console line: a detected threat
    dropped with no escalation, invisible in `pending` and the console. Records a
    `cycle_failed` escalation (unless dry-run) and the debug line, then returns a
    terminal state. Also used by the watch poll threads (stage="detection").
    """
    err = _first_line(exc)
    reason = (
        f"Cycle interrupted ({stage}): {err} — the signal was not handled to the end, human triage required."
    )
    state: GlorfindelState = {
        "signal": signal,
        "past_cycles": [],
        "incident": None,
        "dry_run": dry_run,
        "reasoning": "",
        "confidence": 0.0,
        "action": "",
        "reversible": True,
        "explanation": "",
        "escalate": True,
        "escalation_reason": reason,
        "suggested_steps": list(_CYCLE_FAILED_STEPS),
        "outcome": {
            "status": "escalated",
            "escalation_type": "cycle_failed",
            "reason": reason,
            "executed": False,
            "error": str(exc)[:2000],
        },
        "autonomy_mode": "",
        "mode_hold": False,
        "cycle_error": f"{stage}: {err}",
    }
    if not dry_run:
        try:
            from glorfindel import escalations
            source, exercise_run = _cycle_source(signal)
            escalations.record(
                signal_id=signal.get("signal_id", ""),
                resource_id=signal.get("resource_id", ""),
                action="",
                escalation_type="cycle_failed",
                reason=reason,
                run_id=signal.get("context", {}).get("run_id", ""),
                suggested_steps=list(_CYCLE_FAILED_STEPS),
                ttp=signal.get("ttp", ""),
                severity=signal.get("severity", ""),
                source=source,
                exercise_run=exercise_run,
                target=_card_target(signal),        # AL1c: filed where the signal is
                attribution=_card_attribution(signal),
            )
        except Exception as rec_exc:  # the trace must not raise in turn
            _console.print(f"[red]cycle_failed: escalation not recorded — {_outside(rec_exc)}[/red]")
    try:
        _write_debug_record(state)
    except Exception as dbg_exc:
        _console.print(f"[red]cycle_failed: debug not written — {_outside(dbg_exc)}[/red]")
    return state


_SOURCE_TAGS = {"exercise": "[EXERCICE]", "real": "[RÉEL]"}


def _build_user_message(
    signal: dict,
    past_cycles: list[dict],
    incident: dict | None = None,
) -> str:
    import json
    lines = ["## Signal reçu\n", "```json"]
    lines.append(json.dumps(signal, indent=2, default=str))
    lines.append("```")

    norm = signal.get("raw_signal", {}).get("normalized_signal", {})
    if norm and norm.get("indicator_key", "unknown") != "unknown":
        lines.append(
            f"\n**Indicateur principal** : `{norm['indicator_key']}` = "
            f"`{norm['indicator_value']}` (ressource : `{norm['resource']}`)"
        )

    inv_ctx = signal.get("raw_signal", {}).get("investigative_context")
    if inv_ctx:
        lines.append("\n## Contexte investigatif (requêtes post-détection)\n")
        lines.append(
            "Ces données ont été collectées automatiquement après la détection "
            "pour enrichir ton raisonnement. Utilise-les pour affiner ta décision.\n"
        )
        for key, rows in inv_ctx.items():
            label = key.replace("_", " ")
            if rows:
                lines.append(f"**{label}** ({len(rows)} résultat(s)) :")
                lines.append("```json")
                lines.append(json.dumps(rows, indent=2, default=str))
                lines.append("```")
            else:
                lines.append(f"**{label}** : aucun résultat (requête vide ou données absentes)")

    # Inject incident context when this is not the first signal for the resource
    if incident and (incident.get("signals_count", 0) > 1 or incident.get("actions_taken")):
        lines.append("\n## Incident en cours sur cette ressource\n")
        lines.append(f"- Signaux reçus : {incident['signals_count']}")
        ttps = incident.get("ttps", [])
        if ttps:
            lines.append(f"- TTPs observés : {', '.join(ttps)}")
        actions = incident.get("actions_taken", [])
        if actions:
            lines.append("- Actions déjà exécutées :")
            for a in actions:
                lines.append(f"  * {a['action']} → {a['outcome_status']} ({a['timestamp']})")
                inv = a.get("investigative_context", {})
                for key, rows in inv.items():
                    label = key.replace("_", " ")
                    if rows:
                        lines.append(f"    Contexte — {label} ({len(rows)} résultat(s)) :")
                        lines.append(f"    {json.dumps(rows[0], default=str)}")
                    else:
                        lines.append(f"    Contexte — {label} : aucun résultat")
        else:
            lines.append("- Aucune action encore exécutée sur cet incident.")
        lines.append(
            "\nTiens compte des actions déjà prises DANS CET INCIDENT. "
            "Pour l'état d'isolation actuel, voir la section 'État actuel de la VM' — "
            "ne jamais inférer depuis past_cycles."
        )

    # Inject current VM state from filesystem — authoritative, never inferred from past_cycles.
    resource_id = signal.get("resource_id", "")
    vm_name = resource_id.split("/")[-1] if resource_id else ""
    if vm_name:
        # Read through the state helpers, by resource id: files are keyed by name AND
        # resource id (two VMs may share a name) — reading `<name>.json` directly would
        # tell the model a VM isolated under the new key is NOT isolated.
        from glorfindel.actions import _load_block_entries, _load_isolation_state
        isolated = _load_isolation_state(resource_id) is not None
        blocked_ips: list[str] = []
        try:
            blocked_ips = [e["ip"] for e in _load_block_entries(resource_id)]
        except Exception:
            pass
        lines.append("\n## État actuel de la VM (source de vérité — ne jamais inférer depuis past_cycles)\n")
        lines.append(f"- Isolée (NSG deny-all actif) : **{'OUI' if isolated else 'NON'}**")
        lines.append(
            f"- IPs bloquées : {', '.join(blocked_ips) if blocked_ips else 'aucune'}"
        )
        try:
            from glorfindel.jobs import get_last_restore as _get_last_restore
            _rec = _get_last_restore(vm_name)
            if _rec:
                from datetime import datetime as _dt
                _rt = _dt.fromisoformat(_rec["last_restore_at"])
                _age_min = int((_dt.now(__import__("datetime").timezone.utc) - _rt).total_seconds() / 60)
                lines.append(
                    f"- Restauration Azure Backup déclenchée il y a **{_age_min} minutes**"
                    f" — I/O disque élevée possible au boot post-restore (ne pas confondre avec ransomware)"
                )
        except Exception:
            pass

    if past_cycles:
        lines.append("\n## Cycles passés similaires (historique — NE PAS inférer état courant depuis ces cycles)\n")
        for i, c in enumerate(past_cycles, 1):
            # B2: each past cycle says whether it was an exercise; the current signal never
            # does (an attack during an exercise window must not be relaxed).
            tag = _SOURCE_TAGS.get(c.get("source") or "", "[source inconnue]")
            lines.append(f"**Cycle {i}** {tag} : {c.get('summary', str(c))}")
    else:
        lines.append("\n*Aucun cycle passé disponible — première décision.*")

    lines.append("\nAnalyse ce signal et prends une décision de réponse.")
    return "\n".join(lines)
