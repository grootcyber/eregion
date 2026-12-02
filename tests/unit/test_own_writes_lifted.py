"""OWN2 (#1482): a block of Glorfindel placed, then lifted before a pass of the control plane read it, is its
own when its rows land — never « NSG changed outside Glorfindel », critical.

Seen on Imladris (v0.7.3, 02/12): a block run by the watch from the queue at 08:23:44Z, lifted by the queue at
08:25:59Z; between 08:30 and 08:36, four critical cards `nsg-change-outside-glorfindel`, one per operation (the
two writes, the two deletes), under Glorfindel's identity, on its own rules. The exclusion
(providers/azure/activity.py) knew what is Glorfindel's only from the states on disk, read at each pass of the
rule, after its query (`recorded`, from `run_query`): a state written and taken off between two passes, or
while a pass's query was under way, was never read there. The states this process writes are now noted, with
the time of their write (`state.written_states`), and read beside the disk.

On the in-memory Azure (tests/unit/fake_azure.py) and the real AzureActivityDetector, its parent's query
played: the rows are the fake's journal of the writes, as the Activity Log names them — the oracle is the
test's own journal, never the code's state (A0). The three paths: the watch's own block (the connector the
graph calls), the queue's (FS1b, the watch picks a signed request up), and a lift by hand (`glorfindel
unblock`, another process: another connector, nothing of its memory in the watch's). Each with a pass under
way while the block lives and is lifted, and with no pass at all in its life. Never wider: Glorfindel's
identity, an operation it makes and a target it wrote, the three still required; past RECORDED_TTL_S from its
write, a row escalates as before. No Azure, no model. Mutants M9052–M9055 (scripts/mutants/OWN2.py).
"""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from glorfindel.actions import AzureConnector
from glorfindel.detectors import AzureActivityDetector
from glorfindel.providers.azure import activity
from glorfindel.providers.azure.monitor import AzureMonitorDetector
from glorfindel.response import state

from .fake_azure import ATTACKER
from .test_action_queue_watch import WEB, _ask, _card, _receipt, make_world

# Placeholders, never real ids: Glorfindel's managed identity, and an outsider.
OWN = "a2222222-b222-c222-d222-e22222222222"
OUTSIDER = "someone@example.org"
_OPS = {"rule.write": "MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/SECURITYRULES/WRITE",
        "rule.delete": "MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/SECURITYRULES/DELETE"}


class _Token:
    """Glorfindel's credential: its token, a managed identity's."""

    def get_token(self, _scope):
        import base64
        import json

        def b64(d):
            return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
        return SimpleNamespace(token=f"{b64({'alg': 'none'})}.{b64({'oid': OWN, 'idtyp': 'app'})}.sig")


def _activity(journal, start=0, caller=OWN) -> list[dict]:
    """The Activity Log's rows of the rule writes and deletes in the fake's journal from `start`, one per
    operation, as the shipped rule projects them: under `caller`, on the rule's id."""
    rows = []
    for i, e in enumerate(journal[start:], start):
        if e.get("op") in _OPS:
            rows.append({"TimeGenerated": "2026-12-02T08:30:00Z", "OperationNameValue": _OPS[e["op"]],
                         "ActivityStatusValue": "Success", "Succeeded": 1, "Callers": 1,
                         "Caller": caller, "CallerIpAddress": "198.51.100.4", "CallerAppId": "",
                         "CallerObjectId": caller if caller == OWN else "",
                         "_ResourceId": f"{e['nsg']}/securityrules/{e['rule']}", "ResourceGroup": "rg",
                         "CorrelationId": f"c-{i}"})
    return rows


@pytest.fixture
def world(tmp_path, monkeypatch):
    """web behind its NIC's NSG and its subnet's (test_action_queue_watch.py's world), the workspace played:
    each pass's query returns `law["rows"]`, and runs `law["during"]` while it is under way (the block placed
    and lifted before the query comes back — its sample of the states taken after)."""
    monkeypatch.delenv("AZURE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GLORFINDEL_OWN_CALLERS", raising=False)
    w = make_world(tmp_path, monkeypatch)
    law = {"rows": [], "during": None}

    def query(self, q, timespan=None):
        during, law["during"] = law["during"], None
        if during:
            during()
        return list(law["rows"])
    monkeypatch.setattr(AzureMonitorDetector, "run_query", query)
    w["law"], w["det"] = law, AzureActivityDetector("ws-test", credential=_Token())
    return w


def _pass(w, during=None) -> list[dict]:
    w["law"]["during"] = during
    return w["det"].run_query("AzureActivity")


def _land(w, start=0) -> list[dict]:
    """The rows of what Glorfindel wrote since `start` land; the next pass reads them."""
    w["law"]["rows"] = _activity(w["fake"].journal, start)
    assert len(w["law"]["rows"]) == 4, w["law"]["rows"]     # two writes, two deletes
    return _pass(w)


# ── the three paths ───────────────────────────────────────────────────────────────────

def _autonomous(w):
    """The watch's own block (its graph's execute: the connector), then its lift."""
    w["conn"].block_suspicious_ip(ATTACKER, WEB)
    assert w["conn"].unblock_ip(ATTACKER, WEB)["status"] == "unblocked"


def _queued(w):
    """The queue's (FS1b): a card's approval run by the watch, then the lift asked the same way."""
    card = _card("block_suspicious_ip", "low_confidence", ip=ATTACKER, port=22)
    block = _ask(w, "block_ip", card=card, ip=ATTACKER, scope="vm")
    w["q"].poll()
    assert _receipt(w, block)["state"] == "done"
    lift = _ask(w, "unblock_ip", ip=ATTACKER)
    w["q"].poll()
    assert _receipt(w, lift)["state"] == "done"


def _by_hand(w, monkeypatch):
    """The watch's block, lifted by hand: `glorfindel unblock`, another process — another connector, and
    nothing it notes reaches the watch's memory."""
    w["conn"].block_suspicious_ip(ATTACKER, WEB)
    hand = AzureConnector(dry_run=False, read_only=False)
    hand._network, hand._compute, hand._subscription_id = w["fake"].network, w["fake"].compute, "s"
    hand.recent_changes = lambda *a, **k: []
    with monkeypatch.context() as m:
        m.setattr(state, "_note_written", lambda kind, payload: None)
        assert hand.unblock_ip(ATTACKER, WEB)["status"] == "unblocked"


PATHS = {"autonomous": lambda w, mp: _autonomous(w), "queue": lambda w, mp: _queued(w), "by_hand": _by_hand}


@pytest.mark.parametrize("path", sorted(PATHS))
def test_a_block_placed_and_lifted_while_a_pass_is_under_way_is_its_own(world, monkeypatch, path):
    """The pass's query is under way while the block is placed and lifted; its sample of the states is taken
    after: on disk, nothing. Its four rows land later: all four Glorfindel's own, no card."""
    assert _pass(world, during=lambda: PATHS[path](world, monkeypatch)) == []
    assert not state.active_blocks(), "lifted"
    assert _land(world) == []


@pytest.mark.parametrize("path", sorted(PATHS))
def test_a_block_placed_and_lifted_between_two_passes_is_its_own(world, monkeypatch, path):
    assert _pass(world) == []
    PATHS[path](world, monkeypatch)
    assert _land(world) == []


def test_an_isolation_placed_and_released_between_two_passes_is_its_own(world):
    assert _pass(world) == []
    world["conn"].isolate_vm(WEB)
    world["conn"].release_isolation(WEB)
    assert not state.active_isolations(), "released"
    rows = _activity(world["fake"].journal)
    assert {r["OperationNameValue"] for r in rows} == set(_OPS.values())
    world["law"]["rows"] = rows
    assert _pass(world) == []


def test_other_states_written_before_the_pass_keep_the_note(world):
    """The relecture 5.5 (OWN2): the reassertion writes each isolated VM's state again at each of its passes
    (`verified_at`, reassert.py). Written between the lift and the pass, those states never take the block's
    note away: its four rows are still Glorfindel's."""
    from .fake_azure import vm_id
    assert _pass(world) == []
    _autonomous(world)
    other = vm_id("rg-app2", "api")
    for minute in range(3):
        state._save_isolation_state(other, {"resource_id": other, "placements": [], "verified_at": f"m{minute}"})
    assert _land(world) == []


def test_the_notes_outlive_the_exclusions_memory():
    assert state.WRITTEN_KEEP_S >= activity.RECORDED_TTL_S


# ── through the RulePoller, the identity read from the token alone ──────────────────────

def _poll(world):
    from .test_activity_logs import _poller, _shipped
    rule = _shipped("nsg-change-outside-glorfindel")
    p, sent = _poller(world["det"], rule, WEB)
    p.poll_once(rule)
    return sent


def test_the_poller_drops_them_its_identity_read_from_its_token_alone(world, monkeypatch):
    """As on Imladris: the watch under the VM's managed identity, AZURE_CLIENT_ID and GLORFINDEL_OWN_CALLERS
    unset — Glorfindel is known by its token's claims (`own_identities`), never by the environment the dossier
    reads (`dossier_platform.own_ids`, F5a « not recognised »: another reader, not this one). The rule's pass
    (`poll_once`) reads the rows through `run_query`, where `recorded` is read: the block placed and lifted
    between two passes, its four rows land — no card."""
    assert activity.configured_identities() == set() and OWN in world["det"].own_identities()
    assert _poll(world) == []
    _autonomous(world)
    world["law"]["rows"] = _activity(world["fake"].journal)
    assert _poll(world) == []


def test_without_the_note_the_cards_are_imladris_s(world):
    """The cause, shown whole: the same block, its notes gone (what the exclusion knew before OWN2) — the four
    cards of 02/12: critical, under Glorfindel's identity (its token was read: the identity is not what failed),
    an operation it makes, on a target it no longer knew as its own."""
    assert _poll(world) == []
    _autonomous(world)
    state._WRITTEN.clear()
    world["law"]["rows"] = _activity(world["fake"].journal)
    sent = _poll(world)
    assert len(sent) == 4
    from glorfindel.agent import _control_plane_decision
    from .test_activity_logs import _initial
    for sig in sent:
        row = sig["raw_signal"]["first_result_row"]
        assert sig["severity"] == "critical" and row["GlorfindelIdentity"] is True
        assert row["GlorfindelManaged"] is True                    # a glorfindel-* rule, no state naming it
        assert "made an operation it does not make, or on a resource" in \
            _control_plane_decision(_initial(sig))["escalation_reason"]


# ── never wider ─────────────────────────────────────────────────────────────────────────

def test_its_identity_on_a_rule_it_never_placed_stays_critical(world):
    """The block noted, then its identity writing the customer's rule on the same NSG, and a rule under a
    block's name of another address on it: kept, marked, critical — its credential may be in other hands."""
    _autonomous(world)
    nsg = next(e["nsg"] for e in world["fake"].journal if e.get("op") == "rule.write")
    for rule in ("allow-ssh", "glorfindel-block-203-0-113-9-web"):
        world["law"]["rows"] = [{**_activity(world["fake"].journal)[0], "_ResourceId": f"{nsg}/securityrules/{rule}"}]
        kept = _pass(world)
        assert len(kept) == 1 and kept[0]["GlorfindelIdentity"] is True, rule


def test_another_caller_on_the_rule_just_lifted_is_the_gravest_case(world):
    _autonomous(world)
    world["law"]["rows"] = _activity(world["fake"].journal, caller=OUTSIDER)
    kept = _pass(world)
    assert len(kept) == 4 and all(r["GlorfindelManaged"] and not r["GlorfindelIdentity"] for r in kept)


def test_an_operation_it_never_makes_on_the_rule_just_lifted_is_kept(world):
    _autonomous(world)
    row = _activity(world["fake"].journal)[0]
    world["law"]["rows"] = [{**row, "OperationNameValue": "MICROSOFT.AUTHORIZATION/ROLEASSIGNMENTS/WRITE",
                             "_ResourceId": row["_ResourceId"] + "/providers/microsoft.authorization/roleassignments/x"}]
    assert len(_pass(world)) == 1


def test_past_its_time_from_the_write_a_row_escalates_as_before(world, monkeypatch):
    """Kept RECORDED_TTL_S from its write, never from the pass that first read the note: a pass that reads it
    past that time takes nothing from it."""
    _autonomous(world)
    world["law"]["rows"] = _activity(world["fake"].journal)
    later = time.time() + activity.RECORDED_TTL_S + 1
    monkeypatch.setattr(activity.time, "time", lambda: later)
    assert len(_pass(world)) == 4


def test_a_restart_forgets_as_before(world):
    """The notes are the process's memory: a watch started again (its notes gone) escalates the rows of a
    block lifted before it, as the exclusion's own memory did."""
    _autonomous(world)
    state._WRITTEN.clear()
    world["law"]["rows"] = _activity(world["fake"].journal)
    assert len(AzureActivityDetector("ws-test", credential=_Token()).run_query("AzureActivity")) == 4


def test_a_note_that_cannot_be_read_never_stops_a_pass(world, monkeypatch):
    """A note of another shape (an AWS state, a damaged one): left out, the pass goes on — its rows escalate."""
    state._note_written("blocks", [{"resource_id": WEB, "placements": ["not a placement"]}])
    state._note_written("isolation", ["not a state"])
    _autonomous(world)
    assert _land(world) == []
