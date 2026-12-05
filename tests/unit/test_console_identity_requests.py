"""IR1ce (#1652; docs/design/reponse-identite.md §9.14): the console's side of the identity queue — the button of
an identity card deposits a request bound to the card (``identity_queue.deposit``), the console shows the command
of the workstation for a heavy verb (``make identity-act REQUEST=<id>``) and signs nothing, the way back deposits
``entra_enable_principal``, a card resolved leaves no request, the server's reasons said as they are, every field
of the outside escaped on the page.

A throwaway HOME, the stores in tmp (tests/unit/conftest.py); keys from fixed seeds or drawn in tmp, never a real
one; no Azure, no Graph, no network, no model. Every id is a placeholder. Mutants M9907–M9914
(scripts/mutants/IR1ce.py).
"""
from __future__ import annotations

import json
import itertools
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

import eregion_core.action_queue as aq
import eregion_core.identity_queue as iq
import eregion_core.identity_receipts as ir
import eregion_core.watch_key as watch_key
from tests.unit import js_engine
from tests.unit.console_client import console

pytest.importorskip("fastapi")

WATCH = watch_key.Signer(bytes(range(32)))           # the watch's key, a fixed seed (SEC19)
EXECUTOR = watch_key.Signer(bytes(range(160, 192)))  # identity's
SP = "00000000-0000-0000-0000-0000000000c2"
APP = "00000000-0000-0000-0000-0000000000c1"
VM = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm1"
HOSTILE = '<img src=x onerror="fetch(`/api/action/revert/vm1`)">'
JS = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")


def _plan(name="app-target") -> dict:
    disable = {"n": 1, "verb": "entra_disable_principal", "by": "executor", "weight": "heavy",
               "target": {"type": "servicePrincipal", "id": SP, "name": name, "application": APP,
                          "app_id": "00000000-0000-0000-0000-0000000000c9"}}
    return {"tenant": "dir_tenant", "correlation_id": "c-1", "event_id": f"c-1|{APP}", "items": [disable]}


def _proposal(card_id: str, name="app-target") -> dict:
    plan = _plan(name)
    return iq.sign_proposal(iq.proposal_fields(card_id, plan, plan["items"][0]), WATCH, datetime.now(timezone.utc))


@pytest.fixture
def runs(tmp_path, monkeypatch):
    """The console's runs/ in tmp, the queue on, identity's public key pinned (EREGION_IDENTITY_KEY)."""
    import eregion_console.api as api
    import eregion_console.identity_requests as idr
    root = tmp_path / "runs"
    monkeypatch.setattr(api, "_RUNS", root)
    monkeypatch.setenv(iq.FLAG_ENV, "1")
    monkeypatch.setenv(ir.KEY_ENV, watch_key.public_text(EXECUTOR.public))
    monkeypatch.setattr(idr, "_SEEN", {})
    return root


_SIGNALS = itertools.count(1)


def _card(name="app-target") -> tuple[str, dict]:
    """An identity card of the store, the watch's proposal joined to it."""
    from glorfindel import escalations
    cid = escalations.record(signal_id=f"s-{next(_SIGNALS)}", resource_id=VM, action="", escalation_type="identity_change",
                             reason="a credential added")
    proposal = _proposal(cid, name)
    assert escalations.refresh(cid, "a credential added", **{iq.CARD_FIELD: [proposal]})
    return cid, proposal


def _receipt(root, rid: str, card_id: str, verb: str, state: str, code="", reason="", signer=EXECUTOR):
    body = {"request": rid, "service": "console", "card": card_id, "verb": verb, "target": SP, "state": state,
            "code": code, "from": "", "reason": reason, "result": {}, "at": "2026-12-05T10:00:00+00:00"}
    path = ir.receipt_path("console", rid, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ir.sign("receipt", body, signer)), encoding="utf-8")


def _ask(cid, proposal, verb=""):
    return console().post(f"/api/identity/request/{cid}", json={"proposal": aq.digest(proposal), "verb": verb}).json()


def _view(cid):
    from glorfindel import escalations
    import eregion_console.identity_requests as idr
    import eregion_console.api as api
    (card,) = [c for c in idr.state(escalations.pending(), api._RUNS) if c["id"] == cid]
    return card["identity_queue"]


# ── The button deposits ───────────────────────────────────────────────────────────────

def test_the_button_deposits_a_request_bound_to_the_card_and_shows_the_command(runs):
    """M9907, M9908: the click writes the console's signed request in runs/console/identity/, bound to the card
    and to the watch's proposal (its digest); the answer and the card give the workstation's command."""
    cid, proposal = _card()
    out = _ask(cid, proposal)
    rid = out["request"]
    assert out["status"] == "requested" and out["verb"] == "entra_disable_principal"
    assert out["command"] == f"make identity-act REQUEST={rid}"
    doc = iq.own_request("console", rid, runs)
    assert doc["card"] == {"id": cid, "proposal": aq.digest(proposal)} and doc["verb"] == "entra_disable_principal"
    assert doc["target"] == SP and doc["service"] == "console"
    assert not (iq.request_dir("console", runs) / f"{rid}.operator.json").exists()   # the console signs no approval
    qv = _view(cid)
    assert qv["on"] and qv["receipts"]
    (p,) = qv["proposals"]
    assert (p["verb"], p["undo"], p["target_id"], p["done"]) == ("entra_disable_principal", "entra_enable_principal",
                                                                SP, False)
    (q,) = qv["requests"]
    assert (q["id"], q["state"], q["live"], q["command"]) == (rid, "asked", True, f"make identity-act REQUEST={rid}")


def test_a_second_click_waits_for_the_first_and_writes_nothing(runs):
    """M9909: a request of the card and verb that waits already: refused, the first named."""
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    again = _ask(cid, proposal)
    assert "waits already" in again["error"] and again["request"] == rid
    assert iq.waiting("console", runs) == [rid]


def test_identitys_refusal_is_said_on_the_card_as_it_is_and_the_button_comes_back(runs):
    """The rate of the tenant is identity's: its receipt's code and reason reach the card, the server's words."""
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "refused", code="tenant_rate",
             reason="one verb an hour for the test tenant: next at 11:02")
    (q,) = _view(cid)["requests"]
    assert (q["state"], q["code"], q["live"]) == ("refused", "tenant_rate", False)
    assert q["reason"] == "one verb an hour for the test tenant: next at 11:02" and "command" not in q
    assert "request" in _ask(cid, proposal)            # asked again: deposited, identity judges it


def test_a_verb_done_is_refused_by_the_console_with_its_reason(runs):
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done")
    out = _ask(cid, proposal)
    assert iq.REFUSALS["card_rate"] in out["error"] and "is done on this card" in out["error"]


# ── The way back ──────────────────────────────────────────────────────────────────────

def test_the_way_back_deposits_enable_principal_once_the_verb_is_done(runs):
    """M9910: the way back of a disabling: entra_enable_principal, on the same proposal; no gesture to type."""
    cid, proposal = _card()
    before = _ask(cid, proposal, "entra_enable_principal")
    assert iq.REFUSALS["nothing_to_undo"] in before["error"]
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done")
    p = _view(cid)["proposals"][0]
    assert p["done"] and not p["undone"]
    back = _ask(cid, proposal, "entra_enable_principal")
    assert back["verb"] == "entra_enable_principal" and "command" not in back
    doc = iq.own_request("console", back["request"], runs)
    assert doc["verb"] == "entra_enable_principal" and doc["card"]["proposal"] == aq.digest(proposal)


def test_no_verb_the_card_does_not_propose(runs):
    cid, proposal = _card()
    assert "proposes no" in _ask(cid, proposal, "entra_revoke_sessions")["error"]
    assert "no such proposal" in console().post(f"/api/identity/request/{cid}",
                                                json={"proposal": "0" * 64}).json()["error"]
    assert not iq.request_dir("console", runs).exists()


def test_the_switch_off_deposits_nothing(runs, monkeypatch):
    cid, proposal = _card()
    monkeypatch.delenv(iq.FLAG_ENV)
    assert iq.FLAG_ENV in _ask(cid, proposal)["error"]
    assert not iq.request_dir("console", runs).exists()


# ── A card resolved leaves no request ─────────────────────────────────────────────────

def test_a_card_acknowledged_leaves_no_request_behind_it(runs):
    """M9911: the acknowledgement withdraws the card's requests, and the operator's approval beside one."""
    cid, proposal = _card()
    other, other_p = _card()
    rid, keep = _ask(cid, proposal)["request"], _ask(other, other_p)["request"]
    (iq.request_dir("console", runs) / f"{rid}.operator.json").write_text("{}")
    assert console().post(f"/api/action/ack/{cid}", json={}).json() == {"ok": True}
    assert iq.waiting("console", runs) == [keep]
    assert not (iq.request_dir("console", runs) / f"{rid}.operator.json").exists()
    assert "waits" in _ask(cid, proposal)["error"]        # resolved: nothing more deposited


def test_a_card_resolved_elsewhere_is_settled_with_the_pages_state(runs):
    """M9912: a card resolved by the watch, the bot or the CLI: its requests withdrawn at the page's next read."""
    from glorfindel import escalations
    cid, proposal = _card()
    _ask(cid, proposal)
    escalations.resolve(cid)
    r = console().get("/api/state")
    assert r.status_code == 200
    assert iq.waiting("console", runs) == []


def test_settle_keeps_the_pending_cards_requests_and_never_raises(runs, monkeypatch):
    import eregion_console.identity_requests as idr
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    assert idr.settle(None, runs) == 0 and iq.waiting("console", runs) == [rid]
    assert idr.settle([], runs) == 1 and iq.waiting("console", runs) == []
    monkeypatch.setattr(iq, "withdraw_cards", lambda *a, **k: 1 / 0)
    assert idr.settle([], runs) == 0


def test_requests_of_reads_the_requests_alone_bounded(runs):
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    directory = iq.request_dir("console", runs)
    (directory / f"{rid}.operator.json").write_text("{}")
    (directory / "not-a-request.json").write_text("{}")
    (directory / ("0" * 32 + ".json")).symlink_to(directory / f"{rid}.json")
    assert [q["id"] for q in iq.requests_of("console", runs)] == [rid]


# ── The receipts, read only and believed only signed ─────────────────────────────────

def test_a_receipt_not_signed_by_identity_is_never_believed(runs):
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done", signer=WATCH)
    (q,) = _view(cid)["requests"]
    assert q["state"] == "asked" and not _view(cid)["proposals"][0]["done"]


def test_without_identitys_key_the_card_says_it_reads_no_receipt(runs, monkeypatch):
    monkeypatch.delenv(ir.KEY_ENV)
    cid, proposal = _card()
    _ask(cid, proposal)
    assert _view(cid)["receipts"] is False


def test_a_request_past_its_life_without_receipt_is_said_never_taken(runs):
    import eregion_console.identity_requests as idr
    req = {"id": "a" * 32, "verb": "entra_disable_principal", "card": {"id": "c", "proposal": "d"},
           "at": time.time() - iq.MAX_LIFETIME_S - iq.SKEW_S - 5}
    out = idr._request_said(req, None, time.time())
    assert out["state"] == "not_taken" and not out["live"]


# ── The page ──────────────────────────────────────────────────────────────────────────

_HELPERS = js_engine.take(JS, "_attr", "_on", "_IDQ_COLORS", "_identityRequest", "_identityQueue")


def test_the_page_escapes_a_hostile_name_and_reason_and_shows_the_command(runs):
    """M9913: the principal's name chosen by an attacker, identity's reason: text, never markup; the command of
    the workstation shown; the button names its action, never an inline handler (#257)."""
    cid, proposal = _card(name=HOSTILE)
    rid = _ask(cid, proposal)["request"]
    qv = _view(cid)
    qv["requests"][0]["reason"] = HOSTILE
    html = js_engine.run(_HELPERS + f"emit(_identityQueue({json.dumps({'id': cid, 'identity_queue': qv})}));")
    assert "<img" not in html and "&lt;img" in html
    assert f"make identity-act REQUEST={rid}" in html
    assert "onclick=" not in html.lower() and 'onerror="' not in html


def test_the_page_offers_the_way_back_once_done_and_says_the_queue_off():
    qv = {"on": True, "receipts": True, "requests": [],
          "proposals": [{"digest": "d", "verb": "entra_disable_principal", "undo": "entra_enable_principal",
                         "weight": "heavy", "target_id": SP, "target_name": "app", "done": True, "undone": False}]}
    html = js_engine.run(_HELPERS + f"emit(_identityQueue({json.dumps({'id': 'c-1', 'identity_queue': qv})}));")
    assert 'data-on-click="askIdentity"' in html and "Ask entra_enable_principal" in html
    assert "Ask entra_disable_principal" not in html and SP[:8] in html
    qv["on"] = False
    html = js_engine.run(_HELPERS + f"emit(_identityQueue({json.dumps({'id': 'c-1', 'identity_queue': qv})}));")
    assert "Identity queue off" in html and "askIdentity" not in html


def test_the_page_sends_the_click_and_says_the_servers_reason():
    body = JS[JS.index("async function askIdentity("):]
    body = body[:body.index("\n}\n")]
    assert "_post(`/api/identity/request/${_seg(escId)}`, { proposal: digest, verb })" in body
    assert "toast('✗ ' + d.error" in body and "d.command" in body
    actions = JS[JS.index("const ACTIONS = {"):]
    assert "\n  askIdentity," in actions[:actions.index("};")]
