"""IR1cd (#1505; docs/design/reponse-identite.md §3.2, §9.5 step 4, §9.14): the watch signs, on an identity card of
the test tenant, a proposal for each verb of its plan the identity executor may do — from the plan it wrote
itself, with the verb's weight, the target and the evidence — and nothing on any other card, nor in any other
process. The bot asks no identity verb. Then the chain the console and ``identity`` will follow: the click
deposited, verified, bound to the card.

The plan is IR1ca's own (`entra_plan.build`) on a fake Graph of the test tenant (tests/unit/fake_graph.py). The
keys come from fixed seeds, or are drawn in tmp: never a real key. A throwaway HOME, the store in tmp, no Azure,
no Graph, no model. Every id is a placeholder. Mutants M9154–M9165 (scripts/mutants/IR1cd.py).
"""
from __future__ import annotations

import ast
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import eregion_core.action_queue as aq
import eregion_core.identity_queue as iq
import eregion_core.watch_key as watch_key
from eregion_core import never_target
from glorfindel import escalations
from glorfindel.providers.azure import entra_plan
from glorfindel.response.policy import IDENTITY_ACTIONS, identity_weight
from tests.unit.fake_graph import FakeGraph

ROOT = Path(__file__).resolve().parents[2]
WATCH = watch_key.Signer(bytes(range(32)))
APP = "00000000-0000-0000-0000-0000000000c1"
APP_ID = "00000000-0000-0000-0000-0000000000c9"
SP = "00000000-0000-0000-0000-0000000000c2"
AUTHOR = "00000000-0000-0000-0000-0000000000b1"
OPERATOR = "00000000-0000-0000-0000-0000000000b9"
KEY = "00000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc)
ON = {iq.FLAG_ENV: "1"}


@pytest.fixture(autouse=True)
def _env_of_the_watch(monkeypatch):
    for name in ("AZURE_CLIENT_ID", "GLORFINDEL_OWN_CALLERS", "EREGION_PROTECTED_IDENTITIES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EREGION_OPERATOR_OBJECT_ID", OPERATOR)
    monkeypatch.setenv(never_target.TENANT_ENVS["dir_tenant"], AUTHOR)


@pytest.fixture
def watch():
    """The watch's process: its key signs the proposals of the cards it writes."""
    escalations.sign_proposals(lambda: WATCH)
    return WATCH


def _row():
    return {"TimeGenerated": "2026-12-02T10:00:00Z", "EntraKind": "credential", "Result": "success",
            "CorrelationId": "c-1", "EntraOperation": "Update application – Certificates and secrets management ",
            "ActorName": "operator-b@example.org", "ActorId": AUTHOR, "ActorAppId": "", "ActorIp": "203.0.113.7",
            "TargetName": "app-target", "TargetId": APP, "TargetType": "Application", "EventId": f"c-1|{APP}",
            "CredentialAdded": f'["[KeyIdentifier={KEY},KeyType=Password,KeyUsage=Verify,DisplayName=b]"]'}


def _graph():
    g = FakeGraph()
    g.apps[APP] = {"id": APP, "appId": APP_ID, "displayName": "app-target",
                   "passwordCredentials": [{"keyId": KEY}], "keyCredentials": []}
    g.sps[SP] = {"id": SP, "appId": APP_ID, "displayName": "app-target", "accountEnabled": True,
                 "passwordCredentials": [], "keyCredentials": []}
    return g


def _plan(tenant="dir_tenant", reader="graph"):
    protected = entra_plan.never_target_protected(tenant=tenant)
    return entra_plan.build(_row(), _graph() if reader == "graph" else None, protected=protected, now=NOW,
                            tenant=tenant)


def _record(plan) -> dict:
    cid = escalations.record(signal_id="watch-entra-credential-added-dir-tenant-1", resource_id=f"entra:application:{APP}",
                             action="", escalation_type="identity_change", reason="identity", identity_plan=plan)
    return next(e for e in escalations.all_escalations() if e["id"] == cid)


# ── The watch signs ──────────────────────────────────────────────────────────────────

def test_the_watch_signs_the_disabling_of_the_principal_on_a_card_of_the_test_tenant(watch):
    plan = _plan()
    card = _record(plan)
    [p] = card[iq.CARD_FIELD]
    executor = [i for i in plan["items"] if i["by"] == "executor"]
    assert [i["verb"] for i in executor] == ["entra_disable_principal"]
    assert (p["plane"], p["card"], p["verb"], p["weight"], p["tenant"], p["item"]) == \
        ("identity", card["id"], "entra_disable_principal", "heavy", "dir_tenant", executor[0]["n"])
    assert p["target"] == {"type": "servicePrincipal", "id": SP, "application": APP, "app_id": APP_ID,
                           "name": "app-target"}
    assert p["evidence"] == {"correlation_id": "c-1", "event_id": f"c-1|{APP}"}
    assert p["weight"] == identity_weight("entra_disable_principal") == executor[0]["weight"]
    assert aq.watch_refusal(p, "proposal", WATCH.public) == ""
    # never a proposal of a VM's action: the action queue's check refuses it
    assert "proposal" not in card and not aq.proposable(card)


def test_the_credentials_removal_a_humans_step_is_never_proposed(watch):
    card = _record(_plan())
    assert [p["verb"] for p in card[iq.CARD_FIELD]] == ["entra_disable_principal"]


def test_no_proposal_on_a_card_of_the_watchs_own_tenant(watch):
    """No executor acts in the real tenant for the 1.0 (§9.11): its card keeps its plan, no proposal."""
    card = _record(_plan(tenant=""))
    assert iq.CARD_FIELD not in card and card["identity_plan"]["items"]


def test_no_proposal_while_the_principal_is_not_read(watch):
    """Graph not read (before IR1cg): the disabling is a human's step (IR1ca, UNJUDGED) — nothing to propose."""
    card = _record(_plan(reader=None))
    assert iq.CARD_FIELD not in card


def test_no_proposal_in_any_other_process_than_the_watch():
    """The console, the bot and the CLI write cards too: none signs a proposal (no signer)."""
    card = _record(_plan())
    assert iq.CARD_FIELD not in card


def test_a_signer_that_fails_never_costs_the_card():
    def broken():
        raise watch_key.KeyUnavailable("the key cannot be read")
    escalations.sign_proposals(broken)
    card = _record(_plan())
    assert card["identity_plan"] and iq.CARD_FIELD not in card


def test_the_identity_verbs_are_one_closed_list():
    assert set(iq.VERBS) == IDENTITY_ACTIONS
    assert set(iq.UNDO) | set(iq.UNDO.values()) <= IDENTITY_ACTIONS
    assert all(identity_weight(back) == "light" for back in iq.UNDO.values())


# ── The bot shows, it never asks ───────────────────────────────────────────────────────

def test_the_bot_never_deposits_an_identity_request():
    """No module of the bot calls the identity queue's deposit, nor writes in an identity directory."""
    for path in sorted((ROOT / "glorfindel").glob("bot*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + [getattr(node, "module", "") or ""]
                assert not any("identity_queue" in n for n in names), path.name


# ── The chain: the click, the request, the card ─────────────────────────────────────────

def test_a_click_on_the_proposal_is_a_request_identity_binds_to_the_card(watch, tmp_path):
    card = _record(_plan())
    [p] = card[iq.CARD_FIELD]
    rid = iq.deposit("console", card_id=card["id"], proposal=p, by={"via": "console-token"}, root=tmp_path,
                     environ=ON)["request"]
    data = (iq.request_dir("console", tmp_path) / f"{rid}.json").read_bytes()
    assert iq.waiting("console", tmp_path) == [rid]
    req = iq.verify(data, name=rid, service="console", pins={"console": aq.load_service_key("console").public},
                    now=datetime.now(timezone.utc), seen=iq.seen_file(), rate=iq.rate(), environ=ON)
    assert iq.proposal_refusal(card, req, watch_public=WATCH.public) == p
    stored = json.loads(json.dumps(card))       # the card as the store gives it back
    assert iq.proposal_refusal(stored, req, watch_public=WATCH.public)["target"]["id"] == SP
