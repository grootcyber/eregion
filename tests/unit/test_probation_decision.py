"""LEV4 (#690; docs/design/levee-probation.md §6.3, §6.5): a detection on a VM in probation is decided by the code.

At the head of `decide`, after the identity's and before the control plane's: `isolate_vm`, `decided_by:
probation`, confidence 0.0, the same mode and readiness, the gates one by one (the signal, the attribution, the
mode, `assets.probation_card`). No model, no investigation, no memory. Only a detection dated after the end of
the restore (or the restored OS disk's creation when earlier) reisolates; a control-plane detection is always a
card (Q13). A reisolation suspends the probation, whatever path isolated the VM; the next lift is a human's.
The model's message after a reisolation is the same to the byte as for a VM isolated the ordinary way.
Every identifier is made up. No Azure, no model.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from glorfindel import escalations, lift_facts, probation, probation_decision
from glorfindel.config import AutonomyConfig

from . import corroborated

VM = "/subscriptions/s/resourceGroups/rg-p/providers/Microsoft.Compute/virtualMachines/vm-p"
JOB_END = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
AFTER = (JOB_END + timedelta(minutes=30)).isoformat()
BEFORE = (JOB_END - timedelta(minutes=30)).isoformat()


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)
    monkeypatch.setattr(probation_decision, "card_only", lambda asset: False)


def _start(incident=None):
    return probation.start(VM, verdict={"kind": "probation"},
                           incident={"job_end": JOB_END.isoformat()} if incident is None else incident,
                           disks=["/d/original"], now=JOB_END + timedelta(minutes=20))


def _signal(at=AFTER, row=None, rule="probation-test-rule", **ctx):
    """A rule with no ceiling by default (RDW1's `ransomware-disk-write` has one: its own test)."""
    row = {"MaxWrite": 90_000_000, "Computer": "vm-p", "TimeGenerated": at} if row is None else row
    return {"signal_id": "sig-1", "event": "detection", "resource_id": VM, "ttp": "T1486", "severity": "medium",
            "timestamp": at, "raw_signal": {"first_result_row": row},
            "context": {"rule_name": rule, "attribution": "asset", **ctx}}


def _decide(sig, mode="non_disruptive", proof=""):
    """`proof`: the corroboration's status (SEC-A3b) — by default the RulePoller's for a line with no address
    (`not_required`); "absent": no verdict at all."""
    from glorfindel.agent import decide
    state = {"signal": sig, "past_cycles": []}
    if proof != "absent":
        state["corroboration"] = corroborated.verdict(sig, status=proof)
    with patch("litellm.completion") as llm:
        out = decide(state, model="m", autonomy=AutonomyConfig(default=mode))
    llm.assert_not_called()
    return out


# ── The routing ───────────────────────────────────────────────────────────────────────────────

def test_a_detection_on_a_vm_in_probation_is_reisolated_by_the_code_never_the_model():
    _start()
    out = _decide(_signal())
    assert out["decided_by"] == "probation" and out["action"] == "isolate_vm" and not out["escalate"]
    assert out["confidence"] == 0.0 and out["llm_usage"] is None and out["decision_draws"] == []
    assert "Reinfection during the probation" in out["explanation"]


def test_no_probation_the_ordinary_decision_asks_the_model():
    from glorfindel.agent import decide
    assert probation_decision.routed(_signal()) is None
    with patch("litellm.completion", side_effect=RuntimeError("asked")) as llm:
        out = decide({"signal": _signal(), "past_cycles": []}, model="m", autonomy=AutonomyConfig())
    llm.assert_called()
    assert out.get("decided_by") != "probation"


def test_human_only_is_a_card_probation_signal_approvable_in_one_click():
    from eregion_core.action_queue import APPROVABLE_TYPES
    _start()
    out = _decide(_signal(), mode="human_only")
    assert out["escalate"] and out["mode_hold"] and out["action"] == "isolate_vm"
    assert probation_decision.card_type(out) == "probation_signal" and "probation_signal" in APPROVABLE_TYPES
    assert out["signal"]["severity"] == "high"


def test_a_vm_marked_probation_card_is_a_card_even_in_non_disruptive(monkeypatch):
    monkeypatch.setattr(probation_decision, "card_only", lambda asset: asset == "vm-p")
    _start()
    out = _decide(_signal())
    assert out["escalate"] and out["held_by"] == "probation_card" and out["action"] == "isolate_vm"


def test_the_config_reads_probation_card_from_assets(tmp_path, monkeypatch):
    from glorfindel.config_lift import lift_human
    from glorfindel.config import load_glorfindel_config
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text("assets:\n  default_mode: human_only\n  probation_card: [vm-p*]\n")
    monkeypatch.setenv("GLORFINDEL_CONFIG", str(cfg))
    patterns = load_glorfindel_config(str(cfg)).autonomy.probation_card
    assert patterns == ["vm-p*"] and lift_human(patterns, "VM-P1") and not lift_human(patterns, "vm-q")


def test_a_signal_without_a_recognized_indicator_is_held_by_the_guardrail():
    _start()
    out = _decide(_signal(row={"Computer": "vm-p", "Whatever": "x", "TimeGenerated": AFTER}))
    assert out["escalate"] and out["held_by"] == "signal_guardrail"
    assert probation_decision.card_type(out) is None          # the guardrail's own card


def test_an_unattributed_detection_never_isolates_the_anchor():
    _start()
    sig = _signal(attribution="unattributed")
    out = _decide(sig)
    assert out["escalate"] and out["held_by"] == "attribution"
    assert probation_decision.card_type(out) is None          # never the probation's one click


# ── decide's gates, in decide's order (LEV4 r1): the corroboration, the ceiling, the breaker ──────────────

@pytest.mark.parametrize("proof,held", [("absent", "uncorroborated"), ("uncorroborated", "uncorroborated"),
                                        ("pending", "corroboration"), ("unknown", "corroboration")])
def test_a_reisolation_without_its_proof_is_held_by_the_corroboration(proof, held):
    """SEC-A3b: a line the VM writes, no proof from another source for its target — a card, never alone; the
    corroboration's own (pending: one click; a source said no, or no verdict: never in one click)."""
    _start()
    out = _decide(_signal(), proof=proof)
    assert out["escalate"] and out["held_by"] == held and out["action"] == "isolate_vm"
    assert probation_decision.card_type(out) is None              # the corroboration's card, not the probation's
    assert out["decided_by"] == "probation"


def test_a_corroborated_or_not_required_proof_lets_the_reisolation_go():
    _start()
    for proof in ("corroborated", "not_required"):
        out = _decide(_signal(), proof=proof)
        assert out["action"] == "isolate_vm" and not out["escalate"], proof


def test_the_rules_ceiling_brings_the_reisolation_back_to_a_snapshot_and_its_card_proposes_it():
    """RDW1: `ransomware-disk-write` is capped to the snapshot — on a VM in probation too; its ceiling's card
    proposes the isolation in one click, and says the probation's code proposed it, never the model."""
    _start()
    out = _decide(_signal(rule="ransomware-disk-write"))
    assert out["action"] == "snapshot" and not out["escalate"] and out["decided_by"] == "probation"
    assert out["ceiling"]["proposed"] == "isolate_vm" and out["ceiling_card"]
    assert "The probation's code proposed 'isolate_vm', with no model" in out["ceiling"]["reason"]
    assert "modèle" not in out["ceiling"]["reason"] and "confiance" not in out["ceiling"]["reason"]
    held = _decide(_signal(rule="ransomware-disk-write"), mode="human_only")
    assert held["escalate"] and held["action"] == "snapshot" and held["ceiling_card"]
    assert held["escalation_reason"].startswith("Ceiling of the rule 'ransomware-disk-write'")


def test_the_breaker_of_the_fleet_holds_a_reisolation_past_five(monkeypatch):
    """DJA1: five isolations alone in 15 min on the fleet — the sixth, a reisolation of the probation's, held:
    the breaker's card, never a silent pass."""
    from glorfindel import action_breaker as ab
    monkeypatch.setattr(ab, "_clock", lambda: 1_800_000_000.0)
    b = ab.Breaker(say=lambda _line: None)
    ab.install(b)
    try:
        _start()
        first = _decide(_signal())
        assert first["action"] == "isolate_vm" and not first["escalate"] and first["breaker"] == {}
        m = ab.motif(_signal())
        for i in range(5):
            b.admit(f"/subscriptions/s/resourceGroups/rg-p/providers/Microsoft.Compute/virtualMachines/vm-{i}",
                    "isolate_vm", m)
        out = _decide(_signal())
    finally:
        ab.install(None)
    assert out["escalate"] and out["held_by"] == "breaker" and out["breaker"]
    assert out["escalation_reason"].startswith("Reinfection during the probation?")
    assert probation_decision.card_type(out) is None              # the breaker's card


def test_a_late_detection_of_the_original_incident_does_not_reisolate():
    _start()
    out = _decide(_signal(at=BEFORE))
    assert out["escalate"] and out["action"] == "" and out["held_by"] == "probation_late"


def test_the_restored_os_disk_earlier_than_the_job_end_counts_from_its_creation():
    created = (JOB_END - timedelta(hours=1)).isoformat()
    _start({"job_end": JOB_END.isoformat(), "os_disk_created": created})
    out = _decide(_signal(at=BEFORE))                           # booted under the quarantine: counts
    assert out["action"] == "isolate_vm" and not out["escalate"]


def test_an_unreadable_moment_or_threshold_counts():
    _start({})
    assert _decide(_signal(at=BEFORE))["action"] == "isolate_vm"
    probation._clear(VM)
    _start()
    assert _decide(_signal(at="not a date", row={"MaxWrite": 9, "Computer": "vm-p"}))["action"] == "isolate_vm"


def test_an_unreadable_probation_is_a_probation():
    probation.PROBATION_DIR.mkdir(parents=True, exist_ok=True)
    probation._file(VM).write_text("{not json")
    out = _decide(_signal())
    assert out["decided_by"] == "probation" and out["action"] == "isolate_vm"


def test_a_control_plane_detection_on_the_vm_is_always_a_card():
    _start()
    sig = _signal(plane="control")
    sig["raw_signal"]["detection_source"] = "azure_activity"
    with patch("glorfindel.agent._is_control_plane", return_value=True):
        out = _decide(sig, mode="non_disruptive")
    assert out["escalate"] and out["held_by"] == "probation_control_plane" and out["action"] == "isolate_vm"
    assert probation_decision.card_type(out) == "probation_signal"


def test_a_probation_rule_after_its_end_is_a_card_with_no_action_never_the_model():
    out = _decide(_signal(probation_rule=True))
    assert out["decided_by"] == "probation" and out["action"] == "" and out["held_by"] == "probation_after_end"


def test_a_suspended_probation_is_the_ordinary_decision_of_an_isolated_vm():
    _start()
    probation.suspend(VM, "x")
    assert probation_decision.routed(_signal()) is None


def test_an_isolation_after_the_probation_began_reads_as_suspended():
    from glorfindel.response.state import _save_isolation_state
    _start()
    _save_isolation_state(VM, {"resource_id": VM, "isolated_at": (JOB_END + timedelta(hours=1)).isoformat()})
    assert probation_decision.routed(_signal()) is None and lift_facts.reinfected(VM)


# ── The graph: no investigation, no memory, the reisolation suspends ──────────────────────────────

def _graph(tmp_path, monkeypatch, connector, memory, mode="non_disruptive"):
    from glorfindel.agent import _build_graph
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runs").mkdir(exist_ok=True)
    asked: list = []
    monkeypatch.setattr("glorfindel.enquiry.fixed.run_query", lambda ws, q: asked.append(q) or [])
    return _build_graph(memory, connector, "claude-test", autonomy=AutonomyConfig(default=mode)), asked


def _initial(signal):
    return {"signal": signal, "past_cycles": [], "incident": None, "dry_run": False, "reasoning": "",
            "confidence": 0.0, "action": "", "reversible": True, "explanation": "", "escalate": False,
            "escalation_reason": "", "suggested_steps": [], "outcome": None,
            "corroboration": corroborated.verdict(signal)}      # SEC-A3b: as `respond` sets it


def test_the_graph_reisolates_suspends_and_stores_no_cycle(tmp_path, monkeypatch):
    _start()
    connector = MagicMock()
    connector.dry_run = False
    connector.isolate_vm.return_value = {"status": "isolated"}
    connector.verify_isolation.return_value = {"verified": True}
    memory = MagicMock()
    memory.retrieve_similar.return_value = []
    graph, asked = _graph(tmp_path, monkeypatch, connector, memory)
    with patch("litellm.completion") as llm:
        final = graph.invoke(_initial(_signal()))
    llm.assert_not_called()
    assert asked == []                                           # no investigation
    connector.isolate_vm.assert_called_once_with(VM)
    memory.store.assert_not_called()
    memory.retrieve_similar.assert_not_called()
    st = probation.load(VM)
    assert st["status"] == "suspended" and st["reisolations"] == 1
    cards = [c for c in escalations.pending() if c.get("escalation_type") == "probation_reisolated"]
    assert cards and "/d/original" in cards[0]["reason"]
    assert final["decided_by"] == "probation" and lift_facts.reinfected(VM)


def test_the_graph_in_human_only_files_a_probation_signal_card(tmp_path, monkeypatch):
    _start()
    connector = MagicMock()
    connector.dry_run = False
    memory = MagicMock()
    memory.retrieve_similar.return_value = []
    graph, _ = _graph(tmp_path, monkeypatch, connector, memory, mode="human_only")
    with patch("litellm.completion") as llm:
        final = graph.invoke(_initial(_signal()))
    llm.assert_not_called()
    connector.isolate_vm.assert_not_called()
    memory.store.assert_not_called()
    assert final["outcome"]["escalation_type"] == "probation_signal"
    assert probation.load(VM)["status"] == "active"


def test_an_isolation_by_a_human_suspends_the_probation_without_a_reisolated_card():
    _start()
    probation_decision.isolated({"signal": {"resource_id": VM}}, {"status": "isolated"})
    assert probation.load(VM)["status"] == "suspended"
    assert not [c for c in escalations.pending() if c.get("escalation_type") == "probation_reisolated"]


def test_a_dry_run_isolation_suspends_nothing():
    _start()
    probation_decision.isolated({"signal": {"resource_id": VM}, "dry_run": True}, {"status": "dry_run"})
    assert probation.load(VM)["status"] == "active"


# ── The model's message ─────────────────────────────────────────────────────────────────────────

def test_the_models_message_after_a_reisolation_is_the_ordinary_isolated_vms_to_the_byte():
    from glorfindel.agent import _build_user_message
    from glorfindel.response.state import _save_isolation_state
    sig = _signal()
    _save_isolation_state(VM, {"resource_id": VM, "isolated_at": (JOB_END + timedelta(hours=1)).isoformat(),
                               "disks_at_isolation": {"ids": ["/d/1"]}})
    ordinary = _build_user_message(sig, []).encode()
    _start()
    assert _build_user_message(sig, []).encode() == ordinary   # in probation
    probation.suspend(VM, "reisolated")
    assert _build_user_message(sig, []).encode() == ordinary   # after a reisolation
