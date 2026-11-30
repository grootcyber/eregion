"""ATT1 (#936): the attribution guard primes over any hold before it — a card on a detection attributed
to no VM is never approvable in one click.

Seen on Imladris on 19/11: a detection that names no VM, below the confidence threshold, became a
`low_confidence` card carrying `isolate_vm` — a type the approval takes —, and the console offered
« Approve & execute ». One click would have isolated the VM the card is only filed on (the first VM
watched, by name), which the detection does not name. `_apply_attribution_guard` left at once when a
gate before it (the confidence) had held the decision.

Now, on such a detection, an action aimed at the VM (`isolate_vm`, `block_suspicious_ip`,
`release_isolation`) is always the attribution's card (`unattributed_signal`), whatever held it
first — the confidence, never_block, the release precondition —, the reason before kept. The mode's
hold stays the mode's: a `mode_hold` card there approves nothing aimed at the VM. And everywhere one approves — the server (`approval_refusal`, the
signed queue), the console's buttons, the bot, the TUI —, a card that says it is unattributed and
holds an action aimed at the VM has no one-click approval; the suggested commands never name the VM
it is filed on. Last, the exclusion of the watch's return channel (SLF1) is the shipped rule's only.

SEC-Ed (#954; Jonathan, 19/11): the snapshot too. Before, on such a detection, the answer surest of
itself got the most permissive card: a snapshot at a high confidence held by the mode stayed approvable
in one click (`mode_hold`), and ran alone in `non_disruptive` on the VM the card is filed on, while the
same snapshot under the threshold was the attribution's card. Now it is the attribution's card, whatever
the confidence and the mode — never run alone, never approvable in one click (the server, the signed
queue, the bot, the console) —, and the card says the human chooses the VM to snapshot. An attributed
detection keeps its snapshot, approvable, and autonomous in `non_disruptive`.

No Azure call, no model call (the model is patched), a throwaway store (tests/unit/conftest.py).
Mutants M6451–M6465 (scripts/mutants/ATT1.py) and M6546–M6555 (scripts/mutants/SEC-Ed.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from eregion_core import action_queue
from eregion_core.action_queue import proposed_verbs
from glorfindel import agent, escalations
from glorfindel.approval import approval_refusal
from glorfindel.config import AutonomyConfig
from . import corroborated

ROOT = Path(__file__).resolve().parents[2]
JS = ROOT / "eregion_console/static/glorfindel.js"
RID = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-b3a"
CANDIDATES = ["vm-b3a", "vm-b3b"]
LOOSE = {"state": "unattributed", "candidates": CANDIDATES}
IP = "185.220.101.5"


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_LLM_BASE_URL",
                "GLORFINDEL_CONFIDENCE_THRESHOLD", "GLORFINDEL_LLM_TIMEOUT_S", "GLORFINDEL_READ_ONLY",
                "GLORFINDEL_DECISION_DRAWS", "GLORFINDEL_WARROOM_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    from eregion_core import llm_call
    monkeypatch.setattr(llm_call, "_AUTO_TOOL_CHOICE", set())
    monkeypatch.setattr(llm_call, "_NO_TEMPERATURE", set())
    monkeypatch.setattr(escalations, "notify_action", lambda **kw: None)
    from glorfindel.actions import AzureConnector

    def no_azure(*_a, **_k):
        raise AssertionError("no Azure in tests (ATT1)")
    monkeypatch.setattr(AzureConnector, "_ensure_clients", no_azure)


def _decision(action: str, confidence: float = 0.9) -> MagicMock:
    """The model, patched: a security_decision call that answers `action`."""
    call = MagicMock()
    call.function.arguments = json.dumps({
        "reasoning": f"r — {action}", "confidence": confidence, "action": action, "reversible": True,
        "explanation": "e", "escalate": False, "escalation_reason": "", "suggested_steps": []})
    resp = MagicMock()
    resp.choices[0].message.tool_calls = [call]
    resp.usage = None
    return resp


def _signal(*, attributed: bool = False, **row) -> dict:
    """A RulePoller detection of `ssh-brute-force` on vm-b3a — attributed to it, or anchored there
    without naming it (`unattributed`, its candidates), as the RulePoller sends it."""
    context = {"rule_name": "ssh-brute-force", "run_id": "watch-ssh-brute-force-20261119T100000Z"}
    context.update({"attribution": "asset"} if attributed
                   else {"attribution": "unattributed", "candidates": list(CANDIDATES)})
    return {
        "signal_id": f"rule-ssh-brute-force-b3a-{'own' if attributed else 'loose'}", "event": "detection",
        "ttp": "T1110.001",
        "severity": "high", "resource_id": RID, "resource_type": "vm",
        "timestamp": "2026-11-19T10:00:00+00:00", "context": context,
        "raw_signal": {"first_result_row": {"SourceIP": IP, "FailedAttempts": 47, **row}},
    }


def _decide(signal: dict, resp, mode: str = "non_disruptive") -> dict:
    state = {"signal": signal, "past_cycles": [], "incident": None, "dry_run": True,
             "telemetry_gaps": [], "corroboration": corroborated.verdict(signal)}  # SEC-A3b: the line's proof stands (tests/unit/corroborated.py)
    with patch("litellm.completion", return_value=resp):
        return agent.decide(state, model="anthropic/claude-test", autonomy=AutonomyConfig(default=mode))


def _card_of(out: dict) -> dict:
    """The card the cycle writes (escalate_to_human, the store), as every surface reads it."""
    agent.escalate_to_human({**out, "dry_run": False})
    [card] = [c for c in escalations.pending() if c["signal_id"] == out["signal"]["signal_id"]]
    return card


def _no_one_click(card: dict) -> None:
    """Nowhere approvable in one click: the server refuses it, the watch signs no proposal, the
    bot and the TUI give no button nor key aimed at its VM."""
    assert approval_refusal(card, "vm-b3a"), card
    assert "non attribuée" in approval_refusal(card, "vm-b3a").lower()
    assert proposed_verbs(card) == frozenset() and "proposal" not in card
    from glorfindel import tui
    assert tui._anchored(card) and not tui._can_restore(card) and not tui._can_undo(card)
    assert tui._commands("r", card, "2026-11-19T09:00:00+00:00") == []


@pytest.fixture
def watch():
    """The watch's process: its key signs the proposals of the cards it writes."""
    from eregion_core import watch_key
    signer = watch_key.Signer(bytes(range(32)))
    escalations.sign_proposals(lambda: signer)
    return signer


# ── The guard primes over every hold before it ───────────────────────────────────────────────────

def test_the_guard_holds_the_approval_s_own_set():
    """One list (the decision never imports the signed queue, FS1a): the actions the guard holds
    are the ones no approval runs on an unattributed card — the VM's isolation, a block on its NSG,
    the release of its isolation, and its snapshot (SEC-Ed): every autonomous action."""
    assert agent._ATTRIBUTION_HELD == action_queue.VM_AIMED_ACTIONS
    assert {"isolate_vm", "block_suspicious_ip", "release_isolation", "snapshot"} <= action_queue.VM_AIMED_ACTIONS
    assert set(agent.AUTONOMOUS_ACTIONS) <= agent._ATTRIBUTION_HELD
    page = re.search(r"const _VM_AIMED = new Set\(\[([^\]]*)\]\);", JS.read_text())
    assert page and set(re.findall(r"'([a-z_]+)'", page.group(1))) == action_queue.VM_AIMED_ACTIONS


def test_the_attribution_s_card_is_no_approvable_type():
    """The attribution's card is never one of the types a human approves in one click — on the
    server (the queue's list, the console's) nor on the page (`_HELD_TYPES`) — whatever else
    refuses it before (its type, `unattributed_aim`): one refusal never stands for the others."""
    assert "unattributed_signal" not in action_queue.APPROVABLE_TYPES
    page = re.search(r"const _HELD_TYPES = new Set\(\[([^\]]*)\]\);", JS.read_text())
    assert page and "unattributed_signal" not in page.group(1)


@pytest.mark.parametrize("action,before,row", [
    ("isolate_vm", "Low confidence (50%)", {}),                                  # the confidence
    ("block_suspicious_ip", "Blocage de 10.0.0.5 retenu : adresse protégée", {"SourceIP": "10.0.0.5"}),
    ("release_isolation", "Levée d'isolation proposée", {}),                     # the release precondition
], ids=["confidence", "never_block", "release_precondition"])
def test_an_unattributed_detection_held_before_is_the_attribution_s_card(watch, action, before, row):
    """Fini quand: whatever held it first, an action aimed at the VM on a detection that names no
    VM is the attribution's card (`unattributed_signal`) — never `low_confidence`,
    `protected_address`, `release_hold` (each approvable or proposable before) —, the reason before
    kept after its own; the server refuses it, no proposal is signed, no button nor key."""
    confidence = 0.5 if action == "isolate_vm" else 0.95
    out = _decide(_signal(**row), _decision(action, confidence))
    assert out["escalate"] is True and out["action"] == action
    assert out["held_by"] == "attribution" and out["mode_hold"] is False
    reason = out["escalation_reason"]
    assert reason.startswith("Détection non attribuable à une VM") and "vm-b3a, vm-b3b" in reason
    assert f" — {before}" in reason                                     # the hold before, kept
    card = _card_of(out)
    assert card["escalation_type"] == "unattributed_signal" and card["attribution"] == LOOSE
    _no_one_click(card)


def test_an_attack_started_line_unattributed_keeps_the_reason_before_too():
    """The line named the VM, the row the rule found does not (SEC4a): the same precedence."""
    sig = _signal()
    sig["context"]["attribution_from"] = "attack_started"
    out = _decide(sig, _decision("isolate_vm", 0.4))
    assert out["held_by"] == "attribution"
    assert out["escalation_reason"].startswith("La ligne de détection trouvée ne nomme pas la VM")
    assert " — Low confidence (40%)" in out["escalation_reason"]


def test_a_snapshot_on_an_unattributed_detection_is_held_by_the_guard(watch):
    """SEC-Ed (#954): the snapshot is aimed at the VM too — below the threshold, the attribution's
    card, never the confidence's (`low_confidence`); the confidence's reason kept after its own."""
    out = _decide(_signal(), _decision("snapshot", 0.5))
    assert out["held_by"] == "attribution" and out["mode_hold"] is False
    assert " — Low confidence (50%)" in out["escalation_reason"]
    card = _card_of(out)
    assert card["escalation_type"] == "unattributed_signal"
    _no_one_click(card)


# ── The mode's hold stays the mode's ─────────────────────────────────────────────────────────────

def test_human_only_never_holds_an_unattributed_isolation_for_approval(watch):
    """human_only, the model isolates at 95 %: the guard holds it before the mode — the attribution's
    card, never `mode_hold` (approvable)."""
    out = _decide(_signal(), _decision("isolate_vm", 0.95), mode="human_only")
    assert out["held_by"] == "attribution" and out["mode_hold"] is False
    card = _card_of(out)
    assert card["escalation_type"] == "unattributed_signal"
    _no_one_click(card)


def test_a_mode_hold_on_an_unattributed_detection_approves_nothing(watch):
    """SEC-Ed (#954): human_only, the model's snapshot at 95 %: the guard holds it before the mode —
    the attribution's card, never `mode_hold`. A `mode_hold` card that would hold an action aimed at
    the VM there, the snapshot included (one written before ATT1 or SEC-Ed, another writer of the
    store), approves nothing in one click."""
    out = _decide(_signal(), _decision("snapshot", 0.95), mode="human_only")
    assert out["mode_hold"] is False and out["held_by"] == "attribution"
    snap = _card_of(out)
    assert snap["escalation_type"] == "unattributed_signal" and snap["attribution"] == LOOSE
    _no_one_click(snap)
    for action in ("isolate_vm", "block_suspicious_ip", "release_isolation", "snapshot"):
        cid = escalations.record(signal_id=f"s-{action}", resource_id=RID, action=action,
                                 escalation_type="mode_hold", reason="held", attribution=LOOSE,
                                 action_params={"ip": IP} if action == "block_suspicious_ip" else None)
        _no_one_click(next(c for c in escalations.pending() if c["id"] == cid))


@pytest.mark.parametrize("etype", ["low_confidence", "uncharacterized_signal", "release_hold", "telemetry_gap",
                                   "unstable_decision", "floor_proposal", "mode_hold"])
def test_no_approvable_type_runs_an_unattributed_isolation(watch, etype):
    """Whatever its type: a card that says it is unattributed and holds an action aimed at its VM is
    refused by the server, signed no proposal (the cards written before ATT1 included)."""
    cid = escalations.record(signal_id=f"s-{etype}", resource_id=RID, action="isolate_vm",
                             escalation_type=etype, reason="held", attribution=LOOSE)
    _no_one_click(next(c for c in escalations.pending() if c["id"] == cid))


# ── SEC-Ed: the snapshot of an unattributed detection, never approvable, never run alone ────────

@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
@pytest.mark.parametrize("confidence", [0.95, 0.5], ids=["sure", "under-the-threshold"])
def test_an_unattributed_snapshot_is_the_attribution_s_card_whatever_the_confidence_and_the_mode(
        watch, mode, confidence):
    """Fini quand: whatever the confidence and the mode, the model's snapshot on a detection that
    names no VM is the attribution's card — never the mode's (`mode_hold`), never the confidence's,
    never run alone —; the card says why, and that the human chooses the VM to snapshot; nowhere
    approvable in one click."""
    out = _decide(_signal(), _decision("snapshot", confidence), mode=mode)
    assert out["escalate"] is True and out["action"] == "snapshot"
    assert out["held_by"] == "attribution" and out["mode_hold"] is False
    reason = out["escalation_reason"]
    assert reason.startswith("Détection non attribuable à une VM") and "vm-b3a, vm-b3b" in reason
    assert "jamais approuvable en un clic" in reason and "Choisir la VM à capturer" in reason
    assert "`glorfindel snapshot <groupe>/<nom> --yes` sur celle-là" in reason and "rg/vm-b3a" not in reason
    assert (" — Low confidence (50%)" in reason) is (confidence < 0.7)     # the hold before, kept
    card = _card_of(out)
    assert card["escalation_type"] == "unattributed_signal" and card["attribution"] == LOOSE
    _no_one_click(card)


@pytest.mark.parametrize("action", sorted(agent.AUTONOMOUS_ACTIONS))
def test_the_mode_never_holds_an_action_on_an_unattributed_detection(action):
    """Every autonomous action is held by the guard before the mode on a detection that names no
    VM (SEC-Ed): no `mode_hold` there, so no card of the mode that one click would approve."""
    out = _decide(_signal(), _decision(action, 0.95), mode="human_only")
    assert out["held_by"] == "attribution" and out["mode_hold"] is False


@pytest.fixture
def graph(monkeypatch):
    """The production agent on a recording connector (tests/unit/test_dependency_failures.py): a
    snapshot has a vault to go to, its job kept out of ~/.glorfindel."""
    from glorfindel import jobs

    from .test_dependency_failures import FakeMemory, Recorder, _agent
    monkeypatch.setattr(agent, "CycleMemory", FakeMemory)
    monkeypatch.setattr(agent, "_backup_vault_target", lambda: ("rsv-b3a", "rg"))
    monkeypatch.setattr(jobs, "record_snapshot_job", lambda *a, **kw: None)

    def run(signal, resp, mode):
        conn = Recorder()
        with patch("litellm.completion", return_value=resp), \
                patch("glorfindel.detectors.detector_for", side_effect=RuntimeError("no LAW")):
            final = _agent(conn, autonomy=AutonomyConfig(default=mode)).respond(corroborated.proven(signal))
        return final, conn
    return run


@pytest.mark.parametrize("mode", ["non_disruptive", "human_only"])
def test_an_unattributed_snapshot_never_runs_on_the_anchor(graph, mode):
    """Through the graph: the model's snapshot at 95 % on a detection that names no VM is never
    taken — not of the VM the card is filed on, whatever the mode —; one card, the attribution's."""
    final, conn = graph(_signal(), _decision("snapshot", 0.95), mode)
    assert "snapshot" not in conn.calls and conn.writes() == []
    assert final["escalate"] is True and not (final.get("outcome") or {}).get("executed")
    assert [c["escalation_type"] for c in escalations.pending()] == ["unattributed_signal"]


def test_an_attributed_snapshot_runs_alone_and_stays_approvable(graph, watch):
    """The witness (Fini quand: an attributed detection does not change): its snapshot runs alone in
    `non_disruptive`; held by the mode in `human_only`, approvable in one click and proposed."""
    final, conn = graph(_signal(attributed=True), _decision("snapshot", 0.95), "non_disruptive")
    assert "snapshot" in conn.calls and final["escalate"] is False
    assert final["outcome"]["executed"] is True
    held = _signal(attributed=True)
    held["signal_id"] += "-human-only"             # its own card, beside the one the run left (V-11)
    out = _decide(held, _decision("snapshot", 0.95), mode="human_only")
    assert out["mode_hold"] is True and out["held_by"] == ""
    card = _card_of(out)
    assert card["escalation_type"] == "mode_hold" and "attribution" not in card
    assert approval_refusal(card, "vm-b3a") is None and proposed_verbs(card) == {"snapshot"}


def _old_snapshot_card() -> dict:
    """A `mode_hold` snapshot's card on a detection that names no VM, written before SEC-Ed: the watch
    signed its proposal then (the snapshot was approvable there) — the store edited as another writer
    would, the proposal kept (it signs no attribution)."""
    cid = escalations.record(signal_id="s-old-snapshot", resource_id=RID, action="snapshot",
                             escalation_type="mode_hold", reason="Mode human_only — held")
    store = escalations._STORE
    lines = [json.loads(x) for x in store.read_text().splitlines()]
    for x in lines:
        if x["id"] == cid:
            assert x.get("proposal"), "signed while it was approvable"
            x["attribution"] = dict(LOOSE)
    store.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    return next(c for c in escalations.pending() if c["id"] == cid)


def test_an_old_mode_hold_snapshot_card_is_refused_by_the_server_the_queue_and_the_bot(
        tmp_path, monkeypatch):
    """Fini quand: a card written before SEC-Ed that holds an unattributed snapshot in `mode_hold` —
    the server refuses it (`approval_refusal`), the watch signs it no proposal now, the signed queue
    refuses the console's request bound to its old proposal (the guard replayed), the bot has no
    button and may not ask a snapshot; the connector never called."""
    from . import test_action_queue_watch as qw
    world = qw.make_world(tmp_path, monkeypatch)

    def no_snapshot(*_a, **_k):
        raise AssertionError("no snapshot of the anchor")
    monkeypatch.setattr(world["conn"], "snapshot", no_snapshot)
    card = _old_snapshot_card()
    why = approval_refusal(card, "vm-b3a")
    assert why and "non attribuée" in why.lower() and "'snapshot'" in why
    assert proposed_verbs(card) == frozenset()
    # The signed queue: the console's request on the old proposal, refused by the guard.
    doc = qw._ask(world, "snapshot", card=card, resource_id=RID)
    world["q"].poll()
    receipt = qw._receipt(world, doc)
    assert (receipt["state"], receipt["code"]) == ("refused", "guard"), receipt
    assert "non attribuée" in receipt["reason"].lower()
    assert [c["id"] for c in escalations.pending()] == [card["id"]]       # still waiting
    # The bot: a snapshot is no verb it may ask — its request on that card refused —, and its card
    # has no button.
    bot = qw._ask(world, "snapshot", service="bot", card=card, resource_id=RID)
    world["q"].poll()
    assert qw._receipt(world, bot)["code"] == "verb_not_allowed"
    assert card["id"] in {c["id"] for c in escalations.pending()}         # still waiting
    pytest.importorskip("discord")
    from glorfindel.bot import _make_action_button
    assert _make_action_button(card) is None


def test_the_console_s_approve_route_refuses_an_old_unattributed_snapshot(watch, monkeypatch):
    """The console's route, called directly on that old card: refused before any connector."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from .console_client import console
    monkeypatch.setattr("glorfindel.actions.AzureConnector",
                        lambda **k: (_ for _ in ()).throw(AssertionError("no Azure")))
    card = _old_snapshot_card()
    error = console().post(f"/api/action/approve/{card['id']}", json={}).json()["error"]
    assert "non attribuée" in error.lower() and "snapshot" in error
    assert [c["id"] for c in escalations.pending()] == [card["id"]]


def test_the_page_offers_no_approval_nor_snapshot_on_an_unattributed_snapshot():
    """The console: a card that says it is unattributed and holds a snapshot — of any type, `mode_hold`
    included — has no « ▶ Approve & execute » (`_aimsLoose`: the snapshot is aimed at the VM) nor
    « 📸 Snapshot »; its note and its command say the human chooses the VM, a constant through
    `_attr`, never a command on the VM it is filed on."""
    js = JS.read_text()
    aimed = re.search(r"const _VM_AIMED = new Set\(\[([^\]]*)\]\);", js)
    assert aimed and "'snapshot'" in aimed.group(1)
    assert "&& !_unattributed(e)" in _fn(js, "function _isSnapshotPending(e) {")
    assert "const _LOOSE_SNAPSHOT_SAID = 'the detection names no VM: choose the VM to snapshot';" in js
    note = _fn(js, "function _targetNote(e, vmName) {")
    assert "const choose = _looseSnapshot(e) ? ` · ${_attr(_LOOSE_SNAPSHOT_SAID)}` : '';" in note
    cmd = _fn(js, "function cliCommand(esc) {").split("if (loose) {", 1)[1].split("\n  }\n", 1)[0]
    assert "const choose = _looseSnapshot(esc)" in cmd and "${choose}glorfindel ack ${id}" in cmd
    assert "_vmArg" not in cmd and "rid" not in cmd


def test_the_bot_s_command_says_the_human_chooses_the_vm_to_snapshot():
    """Discord's `📋 Command` on an unattributed snapshot: a comment line says the human chooses the VM,
    then the ack — never a command on the VM it is filed on; not on another action's card."""
    pytest.importorskip("discord")
    from glorfindel.bot import _cli_command
    for etype in ("mode_hold", "low_confidence", "unattributed_signal"):
        cmd = _cli_command(_card("snapshot", etype, loose=True))
        assert "# the detection names no VM: choose the VM to capture" in cmd
        assert [ln for ln in cmd.splitlines() if not ln.startswith("#")] == [f"glorfindel ack {_cmd_id(cmd)}"]
        assert "rg/vm-b3a" not in cmd
    assert "choose the VM to capture" not in _cli_command(_card("isolate_vm", "low_confidence", loose=True))


def _cmd_id(cmd: str) -> str:
    return cmd.rsplit("glorfindel ack ", 1)[1].strip()


# ── The witness: an attributed card keeps its behaviour ──────────────────────────────────────────

def test_an_attributed_detection_below_the_threshold_stays_low_confidence_and_approvable(watch):
    """Fini quand: a detection that names its VM, below the threshold — `low_confidence`, held by
    the confidence, approvable in one click and proposed, as before ATT1."""
    out = _decide(_signal(attributed=True), _decision("isolate_vm", 0.5))
    assert out["held_by"] == "confidence"
    card = _card_of(out)
    assert card["escalation_type"] == "low_confidence" and "attribution" not in card
    assert approval_refusal(card, "vm-b3a") is None
    assert proposed_verbs(card) == {"isolate_vm"} and card["proposal"]["action"] == "isolate_vm"
    from glorfindel import tui
    assert not tui._anchored(card)


# ── The server: the console's route ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("etype", ["low_confidence", "mode_hold"])
def test_the_console_s_approve_route_refuses_an_unattributed_isolation(monkeypatch, etype):
    """Called directly, the route refuses it before any connector (the page shows no button)."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from .console_client import console
    monkeypatch.setattr("glorfindel.actions.AzureConnector",
                        lambda **k: (_ for _ in ()).throw(AssertionError("no Azure")))
    cid = escalations.record(signal_id="s", resource_id=RID, action="isolate_vm", escalation_type=etype,
                             reason="held", attribution=LOOSE)
    error = console().post(f"/api/action/approve/{cid}", json={}).json()["error"]
    assert "non attribuée" in error.lower() and "isolate_vm" in error
    assert [c["id"] for c in escalations.pending()] == [cid]            # still waiting, untouched


def test_the_console_restores_no_unattributed_card():
    """A restore the model proposed on a detection that names no VM: the page has no « 🔄 Restore » on
    it, and the route refuses it (the VM is the one the card is filed on); an attributed one, as
    before."""
    pytest.importorskip("fastapi")
    from eregion_console import api
    loose = _card("restore_from_backup", "destructive_action", loose=True)
    refusal, _ = api._restore_refusal(loose["id"], "vm-b3a")
    assert refusal and "anchored" in refusal
    own = _card("restore_from_backup", "destructive_action", loose=False)
    assert api._restore_refusal(own["id"], "vm-b3a") == (None, RID)
    js = JS.read_text()
    assert "const restoreOffered = isRestore && !_unattributed(e);" in js
    assert js.count("_on('click', 'confirmRestore'") == 1
    assert ": restoreOffered\n    ? `<button class=\"action primary\" ${_on('click', 'confirmRestore'" in js


# ── The console's page: no button ────────────────────────────────────────────────────────────────

def _fn(js: str, head: str) -> str:
    return js.split(head, 1)[1].split("\n}\n", 1)[0]


def test_the_page_offers_no_one_click_approval_on_an_unattributed_card():
    """« Approve & execute » is drawn only where `_isHeld` says so, and `_isHeld` refuses a card that
    says it is unattributed and holds an action aimed at its VM; « 📸 Snapshot » is never offered on
    an unattributed card (it would snapshot the VM the card is filed on)."""
    js = JS.read_text()
    held = _fn(js, "function _isHeld(e) {")
    assert "&& !_aimsLoose(e)" in held
    assert "function _aimsLoose(e) { return !!_unattributed(e) && _VM_AIMED.has(e.action); }" in js
    assert "&& !_unattributed(e)" in _fn(js, "function _isSnapshotPending(e) {")
    # Every « Approve & execute » under `_isHeld`: the tile's under `isModeHold` (which is `_isHeld`), its VM's
    # window's (JUG6) under `_isHeld(e)` itself.
    approves = [m.start() for m in re.finditer("▶ Approve & execute", js)]
    assert len(approves) == 2
    tile, window = (js[:at].rstrip().rsplit("\n", 2) for at in approves)
    assert tile[-2].strip().startswith(": isModeHold") and js.count("isModeHold        = _isHeld(e);") == 1
    assert window[-1].strip().startswith(": _isHeld(e) ? `<button class=\"action primary\"")
    # Every « 📸 Snapshot » of a card under `isSnapshotPending`, which is `_isSnapshotPending` — in its VM's window,
    # `_isSnapshotPending(e)` itself (JUG6).
    assert js.count("isSnapshotPending = _isSnapshotPending(") == 2
    assert ": _isSnapshotPending(e) ? `<button class=\"action\" ${_on('click', 'snapshotAndClose', vmName)}>📸 Snapshot</button>`" in js
    assert "e.action === 'snapshot' && e.escalation_type === 'low_confidence')" not in js.replace(
        "&& !(e.action === 'snapshot' && e.escalation_type === 'low_confidence')", "")
    assert "const hasSnapshotEsc = myEscs.some(e => _isSnapshotPending(e) || _looseSnapshot(e));" in js


def test_the_page_s_command_never_names_the_vm_of_an_unattributed_card():
    """`cliCommand`: on a card that says it is unattributed, whatever its type, « not attributed »
    and its candidates, the judgement to the CLI, the ack — never a command on its VM."""
    cmd = _fn(JS.read_text(), "function cliCommand(esc) {")
    loose = cmd.split("if (loose) {", 1)[1].split("\n  }\n", 1)[0]
    assert cmd.index("if (loose) {") < cmd.index("if (_isAnchored(esc))") < cmd.index("if (_isHeld(esc))")
    assert "_vmArg" not in loose and "rid" not in loose
    assert "${said}" in loose and "judge which VM it is about from the CLI" in loose
    assert "glorfindel ack ${id}" in loose
    assert ".replace(/[\\u0000-\\u001f\\u007f]/g, ' ')" in loose     # one line: no command slipped in


def test_the_page_never_says_an_unattributed_card_s_action_done():
    """A card no longer `_isHeld` took its past label (« VM isolated from network ») — said of an
    isolation nothing ran. On a card that says it is unattributed: its verb, « held: not attributed »,
    wherever its title is drawn (the tile's card, its details, the command's window); never on a card
    whose action did run."""
    js = JS.read_text()
    loose = _fn(js, "function _looseTitle(e) {")
    assert "if (!_unattributed(e) || !ACTION_LABELS_VERB[e.action] || _RAN_TYPES.has(e.escalation_type)) return '';" in loose
    assert "return `${ACTION_LABELS_VERB[e.action]} — held: not attributed`;" in loose
    ran = re.search(r"const _RAN_TYPES = new Set\(\[([^\]]*)\]\);", js)
    assert ran and set(re.findall(r"'([a-z_]+)'", ran.group(1))) == {
        "autonomous_action", "verification_failed", "write_blocked", "action_failed"}
    title = _fn(js, "function escTitle(e) {")
    assert title.index("if (loose) return loose;") < title.index("ACTION_LABELS[e.action]")
    assert "const loose = _looseTitle(e);" in title
    assert ": isSnapshotPending ? 'Snapshot recommended' : (_looseTitle(esc) || actionLabel(esc.action));" in js
    # The tile's card and its details fall to escTitle for a card not held — the tile's through its
    # group's title (RTT1b), which is escTitle for every type but the two detection-only ones (no action).
    assert "\n    : _sharedTitle(group);\n" in js and "\n    : _sharedTitle(group);\n}" in js      # the tile's, its window's (JUG6)
    shared = _fn(js, "function _sharedTitle(group) {")
    assert "if (!_DETECTION_ONLY.has(e.escalation_type)) return escTitle(e);" in shared


def test_the_tile_s_snapshot_stays_hidden_while_an_unattributed_snapshot_waits():
    """The card of an unattributed snapshot has no « 📸 Snapshot »: the tile's own button stays hidden
    too while it waits — it would snapshot the VM the detection does not name."""
    js = JS.read_text()
    assert "function _looseSnapshot(e) { return e.action === 'snapshot' && !!_unattributed(e); }" in js
    assert js.count("      : hasSnapshotEsc\n        ? ''\n") == 2


def test_the_bot_says_an_unattributed_card_s_action_not_done():
    """Discord's title says what is recommended, not done — an unattributed card's included."""
    pytest.importorskip("discord")
    from glorfindel.bot import _embed_title
    for etype in ("low_confidence", "unattributed_signal"):
        title = _embed_title(_card("isolate_vm", etype, loose=True))
        assert "not executed" in title and "isolated" not in title, title


# ── The suggested commands ───────────────────────────────────────────────────────────────────────

def _cli_steps(card: dict) -> list[str]:
    from glorfindel import cli
    with patch.object(cli, "console") as out:
        cli._render_next_steps(card)
    return [str(c.args[0]) for c in out.print.call_args_list if c.args]


def _card(action: str, etype: str, *, loose: bool, **kw) -> dict:
    cid = escalations.record(signal_id=f"s-{action}-{etype}-{loose}", resource_id=RID, action=action,
                             escalation_type=etype, reason="held", attribution=LOOSE if loose else None,
                             **kw)
    return next(c for c in escalations.pending() if c["id"] == cid)


@pytest.mark.parametrize("action,etype", [
    ("snapshot", "low_confidence"), ("restore_from_backup", "destructive_action"),
    ("release_isolation", "unattributed_signal"), ("delete_resource", "destructive_action"),
])
def test_glorfindel_pending_never_names_the_vm_an_unattributed_card_is_filed_on(action, etype):
    """The fallback of `glorfindel pending` (a card without the model's steps): « not attributed »,
    its candidates, the judgement to the CLI — never `az vm show -n <vm>`, `glorfindel restore <vm>`,
    `glorfindel release <vm>`."""
    steps = " ".join(_cli_steps(_card(action, etype, loose=True)))
    assert "Not attributed — candidates: vm-b3a, vm-b3b" in steps and "act on that VM from the CLI" in steps
    assert "-n vm-b3a" not in steps and "rg/vm-b3a" not in steps and "<id: glorfindel list --ids>" not in steps
    for verb in ("restore", "release", "az vm show", "delete"):
        assert verb not in steps.replace("glorfindel ack", "")


def _with_steps(loose: bool) -> dict:
    return _card("isolate_vm", "low_confidence", loose=loose,
                 suggested_steps=["glorfindel isolate rg/vm-b3a --yes", "Vérifier les journaux"])


def test_the_model_s_steps_of_an_unattributed_card_are_said_aimed_at_the_anchor():
    """The model's steps, shown as written, may name the VM the card is filed on: on an unattributed
    card, a line of the code says so before them — `glorfindel pending`, the console's details,
    Discord; never on an attributed one. The model's message is untouched (no zone of the prompt)."""
    lines = _cli_steps(_with_steps(True))
    note = next(i for i, ln in enumerate(lines) if "these steps aim at the VM the card is filed on" in ln)
    assert "Not attributed — candidates: vm-b3a, vm-b3b; judge from the CLI" in lines[note]
    assert note < next(i for i, ln in enumerate(lines) if "glorfindel isolate" in ln)
    assert not any("these steps aim" in ln for ln in _cli_steps(_with_steps(False)))
    js = JS.read_text()
    steps = _fn(js, "function _looseSteps(e) {")
    assert "if (!loose || !(e.suggested_steps || []).length) return '';" in steps
    assert "${_attr(_unattributedTxt(loose))}; judge from the CLI — these steps aim at the VM the card is filed on" in steps
    assert "return _looseSteps(e) + (e.suggested_steps || [])" in js
    # Its VM's window (JUG6): a card's steps through _cardSteps, wherever it is drawn — the loose note first.
    assert "${e.identity_plan ? _identityPlan(e) : _cardSteps(e)}" in js


def test_discord_says_the_model_s_steps_of_an_unattributed_card_aim_at_the_anchor():
    pytest.importorskip("discord")
    from glorfindel.bot import _embed_body
    [steps] = [v for k, v, _ in _embed_body(_with_steps(True))[1] if k == "Next steps"]
    first = steps.splitlines()[0]
    assert first.startswith("⚓ unattributed — candidates: `vm-b3a`, `vm-b3b`")
    assert first.endswith("judge from the CLI, these steps concern the anchor VM")
    [own] = [v for k, v, _ in _embed_body(_with_steps(False))[1] if k == "Next steps"]
    assert "⚓" not in own and own.startswith("• ")


def test_glorfindel_pending_keeps_its_commands_on_an_attributed_card():
    """The witness: on a card whose VM is its own, the fallback as before."""
    steps = " ".join(_cli_steps(_card("snapshot", "low_confidence", loose=False)))
    assert "az vm show -g <rg> -n vm-b3a" in steps and "glorfindel restore" in steps
    assert "Not attributed" not in steps


def test_the_card_s_snapshot_step_never_names_the_vm_it_is_filed_on():
    """The step the cycle adds to a snapshot's card (`escalate_to_human`): on an unattributed
    detection, the judgement first, the VM to snapshot named by the human; else as before."""
    out = _decide(_signal(), _decision("snapshot", 0.5))
    steps = " ".join(_card_of(out)["suggested_steps"])
    assert "Unattributed detection (candidates: vm-b3a, vm-b3b)" in steps
    assert "glorfindel snapshot <group>/<name> --yes" in steps and "rg/vm-b3a" not in steps
    witness = _decide(_signal(attributed=True), _decision("snapshot", 0.5))
    assert "`glorfindel snapshot rg/vm-b3a --yes`" in " ".join(_card_of(witness)["suggested_steps"])


@pytest.mark.parametrize("action,etype", [
    ("restore_from_backup", "destructive_action"), ("snapshot", "low_confidence"),
    ("isolate_vm", "low_confidence"), ("release_isolation", "verification_failed"),
])
def test_the_bot_never_names_nor_aims_at_the_vm_of_an_unattributed_card(action, etype):
    """Discord: no button on such a card (a Restore, a Revert on the VM it is filed on), and its
    command says « non attribuée », its candidates, the judgement to the CLI, then the ack. The bot
    approves nothing in one click (its signed verb is the reset of a failed check only)."""
    pytest.importorskip("discord")
    from glorfindel.bot import _cli_command, _make_action_button
    card = _card(action, etype, loose=True)
    assert _make_action_button(card) is None
    cmd = _cli_command(card)
    commands = [ln for ln in cmd.splitlines() if not ln.startswith("#")]
    assert commands == [f"glorfindel ack {card['id']}"]
    assert "unattributed — candidates: vm-b3a, vm-b3b" in cmd and "judge from the CLI" in cmd
    assert "rg/vm-b3a" not in cmd and "restore" not in cmd and "revert" not in cmd
    assert action_queue.SERVICE_VERBS["bot"] == frozenset({"reset"})


def test_the_bot_s_command_keeps_a_name_on_one_line():
    """A candidate from the store with a newline would start a command of its own in the block to
    copy: said on one line."""
    pytest.importorskip("discord")
    from glorfindel.bot import _cli_command
    card = {"id": "e1", "action": "snapshot", "escalation_type": "low_confidence", "resource_id": RID,
            "attribution": {"state": "unattributed", "candidates": ["vm-a\nglorfindel isolate rg/vm-b3a --yes"]}}
    assert [ln for ln in _cli_command(card).splitlines() if not ln.startswith("#")] == ["glorfindel ack e1"]


def test_the_bot_keeps_its_buttons_and_commands_on_an_attributed_card():
    """The witness."""
    pytest.importorskip("discord")
    from glorfindel.bot import _cli_command, _make_action_button
    card = _card("restore_from_backup", "destructive_action", loose=False)
    assert _make_action_button(card) is not None and "glorfindel restore" in _cli_command(card)


# ── The exclusion of the watch's return channel: the shipped rule's only ─────────────────────────

def _override(query: str) -> str:
    """A rule of the client's layer under the shipped name that counts every write as one of the
    channel's objects — a `Known` wider than the shipped rule's."""
    known = re.search(r"\n( *)Known = countif\(.*\)\n", query)
    assert known, "the shipped query computes Known"
    return query.replace(known.group(0), f"\n{known.group(1)}Known = count()\n")


def test_an_override_of_the_rule_sets_nothing_aside():
    """Fini quand: `own_channel.settle` is the shipped rule's — by its name and its query to the
    byte —, never an override of the client's layer that computes a wider `Known`: the watch's
    identity writing anything in its container stays a card there, the column taken off all the
    same."""
    from . import test_own_channel as oc
    rows = [oc._write("loot.tar", size=4096)] + oc._channel_writes()
    shipped, _, _ = oc._poll(rows)                     # its loot makes the entry no channel's: a card
    assert len(shipped) == 1 and shipped[0]["raw_signal"]["first_result_row"]["PutBlobCount"] == 3
    wider = _override(oc._rule().query)
    sent, status, _ = oc._poll(rows, query=wider)
    [sig] = sent
    row = sig["raw_signal"]["first_result_row"]
    assert row["PutBlobCount"] == 3 and "BlobWriters" not in row
    assert not (status.get("own_channel") or {}).get("writes")
    # The watch's own writes alone: none under the shipped rule, a card under the override.
    assert oc._poll(oc._channel_writes())[0] == []
    assert len(oc._poll(oc._channel_writes(), query=wider)[0]) == 1


def test_the_shipped_rule_is_known_by_its_name_and_its_query():
    from glorfindel import own_channel

    from . import test_own_channel as oc
    query = oc._rule().query
    assert own_channel.is_shipped(query, "data-exfiltration-blob")
    assert not own_channel.is_shipped(query, "my-blob-rule")                 # another name
    assert not own_channel.is_shipped(_override(query), "data-exfiltration-blob")
    assert not own_channel.is_shipped(query + "\n", "data-exfiltration-blob")  # to the byte


def test_an_attack_started_with_another_query_sets_nothing_aside(monkeypatch):
    """`resolve_attack_started`: the watch's own writes set aside under the shipped query only."""
    from glorfindel import own_channel
    from glorfindel.agent import resolve_attack_started
    from glorfindel.providers.azure.monitor import AzureMonitorDetector

    from . import kql_subset
    from . import test_own_channel as oc
    rows = oc._channel_writes()

    def poll(self, query, since, timeout_s, interval_s=10.0, verbose=True, match_row=None):
        found = [r for r in kql_subset.run(query, rows, now=oc.NOW) if match_row is None or match_row(r)]
        return (5, found[0]) if found else None
    monkeypatch.setattr(AzureMonitorDetector, "poll_alert", poll)
    monkeypatch.setattr(own_channel, "_SOURCE", lambda: oc.CHANNEL)

    def resolve(query):
        signal = {"event": "attack_started", "ttp": "T1041", "resource_id": oc.GONDOLIN,
                  "raw_signal": {"detection_source": "azure_monitor", "detection_query": query,
                                 "log_analytics_workspace_id": "ws-test", "detection_timeout_s": 1}}
        return resolve_attack_started(signal, ip_owners=lambda: {oc.GONDOLIN_IP: oc.GONDOLIN})
    assert resolve(oc._rule().query)["event"] != "detection"
    wider = resolve(_override(oc._rule().query))
    assert wider["event"] == "detection"
    assert "BlobWriters" not in wider["raw_signal"]["detected_data"]
