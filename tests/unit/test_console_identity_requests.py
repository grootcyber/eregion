"""IR1ce (#1652; docs/design/reponse-identite.md §9.14): the console's side of the identity queue — the button of
an identity card deposits a request bound to the card (``identity_queue.deposit``), the console shows the command
of the workstation for a heavy verb (``make identity-act REQUEST=<id>``) and signs nothing, the way back deposits
``entra_enable_principal``, a card resolved leaves no request, the server's reasons said as they are, every field
of the outside escaped on the page.

A throwaway HOME, the stores in tmp (tests/unit/conftest.py); keys from fixed seeds or drawn in tmp, never a real
one; no Azure, no Graph, no network, no model. Every id is a placeholder. Mutants M9907–M9914, M9947–M9950,
M9983–M9984, M9999, M9970, M9865–M9866 (scripts/mutants/IR1ce.py). identity's receipts ``received`` and
``interrupted`` come from identity itself (tests/unit/test_identity_executor.py's World): naming the card and the
verb once the request verified (IR1cn), none before, or as an identity of before IR1cn left them. IR1cp (#1825): a
read-only deployment greys the button and the server refuses the request — M2525–M2528 (scripts/mutants/IR1cp.py).
"""
from __future__ import annotations

import json
import itertools
import time
from datetime import datetime, timedelta, timezone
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
# The console's refusal of a way back with no receipt of identity read for its verb done on the card (r3, finding 2).
_NO_RECEIPT = ("no receipt of identity read saying entra_disable_principal done on this card: the way back is not asked "
               "from here")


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
    monkeypatch.delenv("GLORFINDEL_READ_ONLY", raising=False)     # IR1cp: a deployment that executes
    monkeypatch.setattr(idr, "_SEEN", {})
    return root


_SIGNALS = itertools.count(1)


def _card(name="app-target", event_at=None) -> tuple[str, dict]:
    """An identity card of the store, the watch's proposal joined to it — ``event_at``: its plan's line's time."""
    from glorfindel import escalations
    cid = escalations.record(signal_id=f"s-{next(_SIGNALS)}", resource_id=VM, action="", escalation_type="identity_change",
                             reason="a credential added")
    proposal = _proposal(cid, name)
    plan = {} if event_at is None else {"identity_plan": {"event_at": event_at}}
    assert escalations.refresh(cid, "a credential added", **{iq.CARD_FIELD: [proposal]}, **plan)
    return cid, proposal


def _receipt(root, rid: str, card_id: str, verb: str, state: str, code="", reason="", signer=EXECUTOR, result=None):
    """identity's receipt; ``done`` says Graph held the verb, as identity writes it (``_run``), unless ``result``."""
    result = ({"held": True, "before": True, "after": False} if state == "done" else {}) if result is None else result
    body = {"request": rid, "service": "console", "card": card_id, "verb": verb, "target": SP, "state": state,
            "code": code, "from": "", "reason": reason, "result": result, "at": "2026-12-05T10:00:00+00:00"}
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
    assert iq.REFUSALS["card_rate"] in out["error"] and "is taken on this card (done)" in out["error"]


def _two_proposals() -> tuple[str, dict, dict]:
    """An identity card carrying two proposals of the watch, two principals."""
    from glorfindel import escalations
    cid = escalations.record(signal_id=f"s-{next(_SIGNALS)}", resource_id=VM, action="",
                             escalation_type="identity_change", reason="two credentials added")
    plan = _plan()
    second = {**plan["items"][0], "n": 2, "target": {**plan["items"][0]["target"],
                                                       "id": "00000000-0000-0000-0000-0000000000c3"}}
    plan["items"].append(second)
    p1, p2 = (iq.sign_proposal(iq.proposal_fields(cid, plan, item), WATCH, datetime.now(timezone.utc))
              for item in plan["items"])
    assert escalations.refresh(cid, "two credentials added", **{iq.CARD_FIELD: [p1, p2]})
    return cid, p1, p2


def test_the_rate_of_the_card_counts_every_proposal_as_identity_does(runs):
    """r1, finding 5 (Jonathan, 04/12: one verb per card): a verb done on one proposal of the card refuses the
    verb of another proposal of the same card, as identity's register would; the way back stays open."""
    cid, p1, p2 = _two_proposals()
    rid = _ask(cid, p1)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done")
    out = _ask(cid, p2)
    assert iq.REFUSALS["card_rate"] in out["error"]
    assert "entra_disable_principal is taken on this card (done)" in out["error"]
    assert [q["id"] for q in iq.requests_of("console", runs)] == [rid]      # nothing deposited for p2
    assert _ask(cid, p1, "entra_enable_principal")["verb"] == "entra_enable_principal"


def test_a_verb_failed_once_taken_holds_the_card_as_identity_counts_it(runs):
    """M9983 (r2, finding A): identity's register keeps a verb claimed whatever came of it — its write in Graph
    failed (``write_failed``, its receipt naming the card and the verb: ``_run`` writes it with the request read):
    the console counts it taken too — no button for the verb on any proposal of the card, a click refused
    (``card_rate``), nothing deposited; the way back of a verb never done stays refused, its reason true with a
    receipt shown (« saying … done », IR1ce r4). ``interrupted``, as ``recover`` writes it:
    test_a_verb_cut_by_a_stop_of_identity_holds_the_card_from_its_real_receipt."""
    code = "write_failed"
    cid, p1, p2 = _two_proposals()
    rid = _ask(cid, p1)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "failed", code=code, reason="Graph may have acted")
    qv = _view(cid)
    assert [p["taken"] for p in qv["proposals"]] == ["entra_disable_principal"] * 2
    assert not qv["waits"] and not any(p["done"] for p in qv["proposals"])
    html = js_engine.run(_HELPERS + f"emit(_identityQueue({json.dumps({'id': cid, 'identity_queue': qv})}));")
    assert "askIdentity" not in html and "entra_disable_principal taken on this card" in html
    for proposal in (p1, p2):
        out = _ask(cid, proposal)
        assert iq.REFUSALS["card_rate"] in out["error"]
        assert f"entra_disable_principal is taken on this card (failed, {code})" in out["error"]
    assert _NO_RECEIPT in _ask(cid, p1, "entra_enable_principal")["error"]
    assert [q["id"] for q in iq.requests_of("console", runs)] == [rid]


# ── identity's receipts as it writes them: its card once the request verified, none before ─

def _executor_world(tmp_path, monkeypatch):
    """identity itself (tests/unit/test_identity_executor.py's World: its key, its register, its receipts), the
    console reading the same runs/ under identity's key pinned, the queue on, the card served from the World."""
    from tests.unit import test_identity_executor as tie
    import eregion_console.identity_requests as idr
    from glorfindel import escalations
    w = tie.World(tmp_path)
    monkeypatch.setenv(iq.FLAG_ENV, "1")
    monkeypatch.setenv(ir.KEY_ENV, watch_key.public_text(tie.IDENTITY.public))
    monkeypatch.setattr(idr, "_SEEN", {})
    monkeypatch.setattr(escalations, "card_of", lambda ref: next(c for c in w.cards if c["id"] == ref))
    return tie, w


def _page(card_id, qv) -> str:
    return js_engine.run(_HELPERS + f"emit(_identityQueue({json.dumps({'id': card_id, 'identity_queue': qv})}));")


def _cut_once_claimed(tie, w) -> str:
    """identity claims the verb, a stop cuts it before Graph answers: its receipt stays ``received``."""
    w.graph.fail = tie._Crash()
    rid = w.ask()
    with pytest.raises(tie._Crash):
        w.run(rid)
    assert w.register().entry(f"{aq.digest(tie.PROPOSAL)}|entra_disable_principal")["state"] == "claimed"
    w.graph.fail = None
    return rid


def _held_by(card, root, rid, now, tie):
    """The card holds the verb from ``interrupted``: counted taken, no button, never « never taken » even past
    the request's life, the click refused (``card_rate``), nothing deposited."""
    import eregion_console.identity_requests as idr
    for at in (now, now + iq.MAX_LIFETIME_S + iq.SKEW_S + 60):
        qv = idr.view(card, root=root, now=at)
        (q,) = qv["requests"]
        assert (q["id"], q["state"], q["code"], q["verb"], q["live"]) == (
            rid, "failed", "interrupted", "entra_disable_principal", False)
        assert [p["taken"] for p in qv["proposals"]] == ["entra_disable_principal"] and not qv["waits"]
        html = _page(card["id"], qv)
        assert "askIdentity" not in html and "never taken" not in html
        out = idr.ask(card["id"], aq.digest(tie.PROPOSAL), root=root, by={"via": "test"}, now=at)
        assert iq.REFUSALS["card_rate"] in out["error"]
        assert "entra_disable_principal is taken on this card (failed, interrupted)" in out["error"]
    assert [q["id"] for q in iq.requests_of("console", root)] == [rid]


def test_a_verb_cut_by_a_stop_of_identity_holds_the_card_from_its_real_receipt(tmp_path, monkeypatch):
    """M9983 (IR1ce r3, finding 1), IR1cn: identity claims the verb, a stop cuts it before Graph answers — its
    receipt ``received`` says the card and the verb of the request (written again once verified), then
    ``recover`` writes ``failed``/``interrupted`` at its next start with them (its register's entry of this
    judgement). The console binds each to its card: ``received`` shown and holding the card, then
    ``interrupted`` counted taken."""
    import eregion_console.identity_requests as idr
    tie, w = _executor_world(tmp_path, monkeypatch)
    rid = _cut_once_claimed(tie, w)
    (card,) = w.cards
    now = time.time()                          # the request's ``at``: its file's writing (requests_of)
    assert (w.receipt(rid)["state"], w.receipt(rid)["card"], w.receipt(rid)["verb"]) == (
        "received", card["id"], "entra_disable_principal")
    qv = idr.view(card, root=w.root, now=now)
    (q,) = qv["requests"]
    assert (q["id"], q["state"], q["verb"], q["live"]) == (rid, "received", "entra_disable_principal", True)
    assert qv["waits"] and "askIdentity" not in _page(card["id"], qv) and "received" in _page(card["id"], qv)
    assert w.new().recover(tie.NOW + timedelta(minutes=1)) == 1
    said = w.receipt(rid)
    assert (said["state"], said["code"], said["card"], said["verb"]) == (
        "failed", "interrupted", card["id"], "entra_disable_principal")
    _held_by(card, w.root, rid, now, tie)


@pytest.mark.parametrize("how", ["cut_while_verified", "older_identity"])
def test_a_receipt_naming_no_card_is_bound_to_its_request_by_its_id(tmp_path, monkeypatch, how):
    """M9999, M9866 (IR1ce r3, finding 1; IR1cn): a receipt naming no card and no verb — ``received`` and
    ``interrupted`` of a request cut while identity verified it (``cut_while_verified``: nothing claimed, the
    console the stricter where it cannot tell), or ``interrupted`` an identity of before IR1cn wrote at its
    restart, its verb claimed (``older_identity``, its receipts there two hours after a deployment): bound to the
    console's request by its id, the verb counted the request's — ``received`` holds the card, ``interrupted``
    counts it taken."""
    import eregion_console.identity_requests as idr
    tie, w = _executor_world(tmp_path, monkeypatch)
    (card,) = w.cards
    now = time.time()                          # the request's ``at``: its file's writing (requests_of)
    if how == "cut_while_verified":
        rid = w.ask()
        w.executor.rate = tie._CutInVerify()
        with pytest.raises(tie._Crash):
            w.run(rid)
        assert (w.receipt(rid)["state"], w.receipt(rid)["card"], w.receipt(rid)["verb"]) == ("received", "", "")
        qv = idr.view(card, root=w.root, now=now)
        (q,) = qv["requests"]
        assert (q["id"], q["state"], q["verb"], q["live"]) == (rid, "received", "entra_disable_principal", True)
        assert qv["waits"] and "askIdentity" not in _page(card["id"], qv)
        assert w.new().recover(tie.NOW + timedelta(minutes=1)) == 1
    else:
        rid = _cut_once_claimed(tie, w)
        w.executor._receipt("console", rid, "failed", code="interrupted", now=tie.NOW + timedelta(minutes=1),
                            reason="cut by a stop of identity while judged: never run again")
    said = w.receipt(rid)
    assert (said["state"], said["code"], said["card"], said["verb"]) == ("failed", "interrupted", "", "")
    _held_by(card, w.root, rid, now, tie)


def test_a_receipt_its_request_gone_is_said_on_its_own_card_alone(tmp_path, monkeypatch):
    """M9865 (IR1ce r3, finding 1), IR1cn: the console's request swept (an hour on) before identity's restart —
    ``interrupted`` names its card (IR1cn): said on that card alone, counted taken there, never on another card.
    A receipt naming no card (an identity of before IR1cn), its request gone, is bound to nothing: said on no
    card."""
    import eregion_console.identity_requests as idr
    tie, w = _executor_world(tmp_path, monkeypatch)
    rid = _cut_once_claimed(tie, w)
    iq.withdraw("console", rid, w.root)
    assert w.new().recover(tie.NOW + timedelta(minutes=1)) == 1
    (card,) = w.cards
    other = {**card, "id": "card-2"}
    assert w.receipt(rid)["card"] == card["id"]
    qv = idr.view(card, root=w.root)
    (q,) = qv["requests"]
    assert (q["id"], q["state"], q["code"], q["verb"]) == (rid, "failed", "interrupted", "entra_disable_principal")
    assert [p["taken"] for p in qv["proposals"]] == ["entra_disable_principal"]
    qv = idr.view(other, root=w.root)
    assert qv["requests"] == [] and [p["taken"] for p in qv["proposals"]] == [""]
    w.executor._receipt("console", rid, "failed", code="interrupted", now=tie.NOW + timedelta(minutes=2))
    assert w.receipt(rid)["card"] == ""
    for c in (card, other):
        qv = idr.view(c, root=w.root)
        assert qv["requests"] == [] and [p["taken"] for p in qv["proposals"]] == [""]


@pytest.mark.parametrize("state,code", [("refused", "tenant_rate"), ("refused", "queue_off"),
                                        ("refused", "register_unavailable"), ("failed", "")])
def test_a_refusal_before_the_claim_takes_nothing(runs, state, code):
    """r2, finding A: a refusal of identity (its rate, its switch, its register unreadable: nothing written in
    its register) and a failure while judged (no code: nothing done) take no verb — the button comes back and
    the click deposits again, identity judges it."""
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", state, code=code)
    qv = _view(cid)
    assert qv["proposals"][0]["taken"] == "" and not qv["waits"]
    html = js_engine.run(_HELPERS + f"emit(_identityQueue({json.dumps({'id': cid, 'identity_queue': qv})}));")
    assert "Ask entra_disable_principal" in html
    again = _ask(cid, proposal)
    assert again.get("verb") == "entra_disable_principal" and again["request"] != rid


def test_a_request_waiting_on_one_proposal_holds_the_whole_card(runs):
    """M9984 (r2, finding A): a request of the card that waits, whatever its proposal, holds every button of the
    card — a click on another proposal refused, the waiting request named, nothing deposited; its receipt come
    (refused before the claim), the card is free again."""
    cid, p1, p2 = _two_proposals()
    rid = _ask(cid, p1)["request"]
    out = _ask(cid, p2)
    assert "waits already" in out["error"] and out["request"] == rid
    assert [q["id"] for q in iq.requests_of("console", runs)] == [rid]
    qv = _view(cid)
    assert qv["waits"]
    html = js_engine.run(_HELPERS + f"emit(_identityQueue({json.dumps({'id': cid, 'identity_queue': qv})}));")
    assert "askIdentity" not in html
    _receipt(runs, rid, cid, "entra_disable_principal", "refused", code="tenant_rate")
    assert not _view(cid)["waits"]
    assert _ask(cid, p2).get("verb") == "entra_disable_principal"


# ── The way back ──────────────────────────────────────────────────────────────────────

def test_the_way_back_deposits_enable_principal_once_the_verb_is_done(runs):
    """M9910: the way back of a disabling: entra_enable_principal, on the same proposal; no gesture to type."""
    cid, proposal = _card()
    before = _ask(cid, proposal, "entra_enable_principal")
    assert _NO_RECEIPT in before["error"]
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done")
    p = _view(cid)["proposals"][0]
    assert p["done"] and not p["undone"]
    back = _ask(cid, proposal, "entra_enable_principal")
    assert back["verb"] == "entra_enable_principal" and "command" not in back
    doc = iq.own_request("console", back["request"], runs)
    assert doc["verb"] == "entra_enable_principal" and doc["card"]["proposal"] == aq.digest(proposal)


def test_past_the_receipts_keep_the_way_back_is_a_humans_gesture_said_true(runs):
    """M9970 (r3, finding 2): the verb done, then identity's receipt removed two hours on (``RECEIPT_KEEP_S``, its
    request gone) while its register keeps the verb 30 days — the console reads no receipt of it: the way back
    refused with a reason that is true (no receipt read, never « never ran »), naming the human's gesture; nothing
    deposited. The way forward the card shows again only leads to identity's refusal (``card_rate``,
    ``proposal_consumed``: tests/unit/test_identity_executor.py)."""
    import shutil
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done")
    assert _view(cid)["proposals"][0]["done"]
    ir.receipt_path("console", rid, runs).unlink()
    shutil.rmtree(iq.request_dir("console", runs))
    p = _view(cid)["proposals"][0]
    assert (p["done"], p["taken"], p["undone"]) == (False, "", False)
    back = _ask(cid, proposal, "entra_enable_principal")["error"]
    assert back.startswith(_NO_RECEIPT) and "never ran" not in back
    assert "a human checks it and enables it again by hand in the test tenant" in back
    # IR1co, IR1cq: when a receipt goes, as ``_sweep`` does it — ``done``, 30 days after its writing, as identity's
    # register forgets the verb (``KEEP_DAYS``); any other two hours after its last writing, once its request is gone.
    from glorfindel import identity_register as reg
    assert (f"(its receipt done goes {reg.KEEP_DAYS} days after its writing, as its register forgets the verb; any "
            "other, two hours after, once its request is gone)") in back
    assert not iq.request_dir("console", runs).exists()


def test_a_done_receipt_behind_many_newer_ones_still_offers_the_way_back(runs, monkeypatch):
    """M2537 (IR1cq, #1827): identity keeps a receipt ``done`` 30 days, its request swept — behind it, the newer
    receipts of other requests (up to 1,440 at identity's rates: tests/unit/test_identity_executor.py). The console
    reads as many as the watch (``identity_receipts.READ_MAX``), the newest first: the way back stays offered, and
    asked, it is deposited — its evidence still read by identity (the proposal young here; past it, the test
    below)."""
    import os
    import shutil
    import eregion_console.identity_requests as idr
    assert idr.RECEIPTS_SEEN == ir.READ_MAX
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done")
    shutil.rmtree(iq.request_dir("console", runs))
    then = time.time() - 20 * 24 * 3600
    os.utime(ir.receipt_path("console", rid, runs), (then, then))
    for n in range(300):
        other = f"{n:032x}"
        _receipt(runs, other, "card-elsewhere", "entra_disable_principal", "refused", code="tenant_rate")
    p = _view(cid)["proposals"][0]
    assert p["done"] and not p["undone"]
    back = _ask(cid, proposal, "entra_enable_principal")
    assert back["verb"] == "entra_enable_principal" and "error" not in back


def _epoch(text: str) -> float:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


@pytest.mark.parametrize("line", ["before", "unread", "after"])
def test_the_way_back_is_offered_while_identity_reads_its_evidence_and_said_past_it(runs, line):
    """M3831 (IR1cq r1, #1827, finding 1): identity reads the evidence again for the way back too, over
    ``EVIDENCE_DAYS`` days (identity_evidence.py's ``timespan``) — past them, refused ``evidence_mismatch``, a
    critical card. The console offers the way back until the line is that old, less ``EVIDENCE_MARGIN_S``: just
    under, the button and the deposit; just past, no button, the reason said in its place and the server's
    refusal, nothing deposited. The line's time is the card's (``identity_plan.event_at``) when it is read and not
    after the proposal's signature; else the signature, less the rule's window."""
    import eregion_console.identity_requests as idr
    from glorfindel import escalations
    issued = _epoch(_proposal("c-0")["issued_at"])
    event_at = {"before": datetime.fromtimestamp(issued - 1800, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "unread": "", "after": datetime.fromtimestamp(issued + 7200, timezone.utc).isoformat()}[line]
    cid, proposal = _card(event_at=event_at)
    start = {"before": _epoch(event_at) if line == "before" else 0.0,
             "unread": _epoch(proposal["issued_at"]) - iq.EVIDENCE_LEAD_S,
             "after": _epoch(proposal["issued_at"])}[line]
    until = start + iq.EVIDENCE_DAYS * 86400 - iq.EVIDENCE_MARGIN_S
    card = escalations.card_of(cid)
    assert idr.evidence_until(card, proposal) == pytest.approx(until, abs=1)
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done")
    late = idr.view(card, root=runs, now=until + 2)["proposals"][0]
    assert late["done"] and late["undo_why"] == idr.EVIDENCE_GONE
    assert "no longer read by identity" in late["undo_why"] and "a human's gesture" in late["undo_why"]
    refused = idr.ask(cid, aq.digest(proposal), "entra_enable_principal", root=runs, by={}, now=until + 2)
    assert refused["error"] == f"{idr.EVIDENCE_GONE} — the way back is not asked from here"
    assert iq.waiting("console", runs) == [rid]       # the verb's own request alone: no way back deposited
    html = _page(cid, idr.view(card, root=runs, now=until + 2))
    assert "askIdentity" not in html and "Ask entra_enable_principal" not in html
    assert "the evidence is no longer read by identity" in html
    early = idr.view(card, root=runs, now=until - 60)["proposals"][0]
    assert early["undo_why"] == ""
    assert 'data-on-click="askIdentity"' in _page(cid, idr.view(card, root=runs, now=until - 60))
    back = idr.ask(cid, aq.digest(proposal), "entra_enable_principal", root=runs, by={}, now=until - 60)
    assert back["verb"] == "entra_enable_principal" and "error" not in back


@pytest.mark.parametrize("result", [{}, {"held": False}, {"held": None}, {"held": "true"}])
def test_a_verb_done_graph_never_said_held_offers_no_way_back(runs, result):
    """M3832 (IR1cq r1, finding 2): identity's register enables only what Graph said disabled after its verb
    (``identity_register.undone_by_me``: ``held is True``) — else ``nothing_to_undo``. The console offers the way
    back on the same condition: a receipt ``done`` not held says why in place of the button, and the server
    refuses it; nothing deposited."""
    import eregion_console.identity_requests as idr
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    _receipt(runs, rid, cid, "entra_disable_principal", "done", result=result)
    qv = _view(cid)
    (p,) = qv["proposals"]
    assert p["done"] and p["undo_why"] == idr.NOT_HELD
    html = _page(cid, qv)
    assert "askIdentity" not in html and "Graph never said the principal disabled" in html
    refused = _ask(cid, proposal, "entra_enable_principal")["error"]
    assert refused.startswith("Graph never said the principal disabled after identity's verb: a human checks it")
    assert iq.waiting("console", runs) == [rid]       # the verb's own request alone: no way back deposited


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


# ── A read-only deployment (IR1cp, #1825: Jonathan's option A of 07/12) ──────────────

@pytest.mark.parametrize("value", ["1", "true", "on", "typo"])
def test_a_read_only_deployment_refuses_every_verb_before_any_deposit(runs, monkeypatch, value):
    """M2525, M2526: GLORFINDEL_READ_ONLY as the connector reads it (a typo keeps it read-only) — the click on
    the verb and on its way back refused by the server, its reason said, nothing deposited; the card says it."""
    import eregion_console.identity_requests as idr
    cid, proposal = _card()
    monkeypatch.setenv("GLORFINDEL_READ_ONLY", value)
    for verb in ("", "entra_enable_principal"):
        out = _ask(cid, proposal, verb)
        assert out["error"].startswith("read-only deployment: nothing is executed") and "request" not in out
    assert not iq.request_dir("console", runs).exists()
    qv = _view(cid)
    assert qv["read_only"] == idr.READ_ONLY == "read-only deployment: nothing is executed"
    assert qv["on"] and qv["requests"] == []


@pytest.mark.parametrize("value", ["", "0", "false", "off"])
def test_outside_read_only_the_click_deposits_as_before(runs, monkeypatch, value):
    """Outside read-only, unchanged: the card says nothing of it, the click deposits."""
    cid, proposal = _card()
    monkeypatch.setenv("GLORFINDEL_READ_ONLY", value)
    assert _view(cid)["read_only"] == ""
    assert "request" in _ask(cid, proposal)


# ── A card resolved leaves no request ─────────────────────────────────────────────────

def test_a_card_acknowledged_leaves_no_request_behind_it(runs):
    """The acknowledgement (FS1i: written by the watch — the queue's way and M9911 in test_state_queue.py) withdraws
    the card's requests at the page's next read, and the operator's approval beside one."""
    cid, proposal = _card()
    other, other_p = _card()
    rid, keep = _ask(cid, proposal)["request"], _ask(other, other_p)["request"]
    (iq.request_dir("console", runs) / f"{rid}.operator.json").write_text("{}")
    assert console().post(f"/api/action/ack/{cid}", json={}).json() == {"ok": True}
    assert console().get("/api/state").status_code == 200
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
    from glorfindel import escalations
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    assert idr.settle(None, runs) == 0 and iq.waiting("console", runs) == [rid]
    escalations.resolve(cid)
    assert idr.settle([], runs) == 1 and iq.waiting("console", runs) == []
    monkeypatch.setattr(iq, "withdraw_cards", lambda *a, **k: 1 / 0)
    assert idr.settle([], runs) == 0


def test_a_card_born_after_the_photo_keeps_its_request(runs):
    """M9950 (r1, finding 3): the page's photo of the pending cards, then a card born and a request deposited
    on it before ``settle`` runs — the request stays: the store, read again once the requests are listed, says
    its card waits. A card resolved since the photo still loses its request at the next read."""
    import eregion_console.identity_requests as idr
    from glorfindel import escalations
    photo = escalations.pending()
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    assert idr.settle(photo, runs) == 0 and iq.waiting("console", runs) == [rid]
    photo = escalations.pending()
    escalations.resolve(cid)
    assert idr.settle(photo, runs) == 0                         # in the photo: kept until the next read
    assert idr.settle(escalations.pending(), runs) == 1 and iq.waiting("console", runs) == []


def test_a_store_refused_withdraws_no_request_nor_its_approval(runs):
    """SEC-M r3, M6245: the cards' store refused (a pipe in its place, or past its ceiling) reads « no card » to an
    ordinary reader. ``settle`` reads it strict: it cannot say a card no longer waits, so it withdraws nothing — no
    request, no operator's approval beside one —, by the page's state as by the loop's ``settle(None)``."""
    import os
    import eregion_console.identity_requests as idr
    from glorfindel import escalations
    (a, pa), (b, pb) = _card(), _card()
    ra, rb = _ask(a, pa)["request"], _ask(b, pb)["request"]
    approval = iq.request_dir("console", runs) / f"{ra}.operator.json"
    approval.write_text("{}")
    os.replace(escalations._STORE, escalations._STORE.with_name("held.jsonl"))
    os.mkfifo(escalations._STORE)
    assert "named pipe" in console().get("/api/state").json()["escalations_unreadable"]
    assert idr.settle(None, runs) == 0
    assert sorted(iq.waiting("console", runs)) == sorted([ra, rb]) and approval.exists()


def test_withdraw_cards_goes_on_past_a_request_that_does_not_go(runs, monkeypatch, caplog):
    """r1, finding 4: ``withdraw_cards`` never raises — a request that does not go is logged and the next ones
    still go; a ``keep`` that cannot read the cards withdraws nothing more, logged."""
    (a, pa), (b, pb) = _card(), _card()
    ra, rb = _ask(a, pa)["request"], _ask(b, pb)["request"]
    assert sorted(iq.waiting("console", runs)) == sorted([ra, rb])
    real = iq.withdraw

    def withdraw(service, request_id, root=None):
        if request_id == ra:
            raise PermissionError("fake-denied")
        return real(service, request_id, root)
    monkeypatch.setattr(iq, "withdraw", withdraw)
    with caplog.at_level("WARNING", logger="eregion_core.identity_queue"):
        assert iq.withdraw_cards("console", lambda card_id: False, runs) == 1
    assert iq.waiting("console", runs) == [ra] and f"identity request {ra[:8]}" in caplog.text
    monkeypatch.setattr(iq, "withdraw", real)
    caplog.clear()
    with caplog.at_level("WARNING", logger="eregion_core.identity_queue"):
        assert iq.withdraw_cards("console", lambda card_id: 1 / 0, runs) == 0
    assert iq.waiting("console", runs) == [ra] and "nothing more withdrawn" in caplog.text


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


def test_a_receipt_of_another_card_is_never_said_on_this_one(runs):
    """M9947 (r1, finding 7; re-anchored by IR1cn): the receipts are read once for every card; each card says its
    own alone — a receipt naming another card, its request withdrawn or not, never reaches this one, nor makes
    its verb done; nor one naming another card for a request of this card (bound by the id alone, it would)."""
    (a, pa), (b, pb) = _card(), _card()
    rid = _ask(b, pb)["request"]
    _receipt(runs, rid, b, "entra_disable_principal", "done")
    iq.withdraw("console", rid, runs)                         # swept since: its receipt alone says it
    mine = _view(a)
    assert mine["requests"] == [] and not mine["proposals"][0]["done"]
    (q,) = _view(b)["requests"]
    assert (q["id"], q["state"]) == (rid, "done")
    mine_rid = _ask(a, pa)["request"]
    _receipt(runs, mine_rid, b, "entra_disable_principal", "done")
    (q,) = _view(a)["requests"]
    assert (q["id"], q["state"]) == (mine_rid, "asked") and not _view(a)["proposals"][0]["done"]


def test_a_receipt_written_again_is_checked_again(runs):
    """M9949 (r1, finding 7): a receipt's signature is checked once per version of its file — written again
    (``received`` then ``done``), read again; written again by another key, believed no more."""
    import os
    cid, proposal = _card()
    rid = _ask(cid, proposal)["request"]
    path = ir.receipt_path("console", rid, runs)

    def again(state, signer=EXECUTOR):
        before = path.stat().st_mtime_ns if path.exists() else 0
        _receipt(runs, rid, cid, "entra_disable_principal", state, signer=signer)
        os.utime(path, ns=(before + 10**9, before + 10**9))
    again("received")
    assert _view(cid)["requests"][0]["state"] == "received"
    assert _view(cid)["requests"][0]["state"] == "received"      # served from what was checked
    again("done")
    assert _view(cid)["requests"][0]["state"] == "done"
    again("done", signer=WATCH)
    assert _view(cid)["requests"][0]["state"] == "asked"


def test_the_settling_loop_runs_behind_the_switch_alone(runs, monkeypatch):
    """M9948 (r1, finding 7): at the console's start, the loop that withdraws the requests of resolved cards
    runs with the switch on, and only then."""
    import asyncio
    import eregion_console.identity_requests as idr
    calls = []
    monkeypatch.setattr(idr, "settle", lambda *a: calls.append(a) or 0)
    monkeypatch.setattr(idr, "SETTLE_EVERY_S", 0.01)

    async def start():
        await idr._settle_while_running()
        await asyncio.sleep(0.2)
    monkeypatch.delenv(iq.FLAG_ENV)
    asyncio.run(start())
    assert calls == []
    monkeypatch.setenv(iq.FLAG_ENV, "1")
    asyncio.run(start())
    assert calls and calls[0] == (None, runs)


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


@pytest.mark.parametrize("done", [False, True])
def test_read_only_the_page_greys_the_button_says_why_and_names_no_action(done):
    """M2527, M2528 (IR1cp): read-only, the verb and its way back greyed, the server's reason on hover and said
    above the buttons without a hover nor a click; the button names no action. Outside read-only, unchanged."""
    reason = "read-only deployment: nothing is executed"
    qv = {"on": True, "receipts": True, "requests": [], "read_only": reason,
          "proposals": [{"digest": "d", "verb": "entra_disable_principal", "undo": "entra_enable_principal",
                         "weight": "heavy", "target_id": SP, "target_name": "app", "done": done, "undone": False}]}
    label = "↩ Ask entra_enable_principal" if done else "Ask entra_disable_principal"
    html = _page("c-1", qv)
    assert f'<button class="action" disabled title="{reason}">{label}</button>' in html
    assert "askIdentity" not in html and "data-on-click" not in html
    assert "Identity queue — <span" in html and f"{reason}: no verb asked from here" in html
    qv["read_only"] = ""
    html = _page("c-1", qv)
    assert "disabled" not in html and reason not in html and 'data-on-click="askIdentity"' in html
    assert label in html and "the console deposits, identity executes" in html


def test_read_only_reason_is_escaped_on_the_page():
    """The reason is the server's; written by _attr all the same (#254)."""
    qv = {"on": True, "receipts": True, "requests": [], "read_only": HOSTILE,
          "proposals": [{"digest": "d", "verb": "entra_disable_principal", "undo": "entra_enable_principal",
                         "weight": "heavy", "target_id": SP, "target_name": "app", "done": False, "undone": False}]}
    html = _page("c-1", qv)
    assert "<img" not in html and 'onerror="' not in html and "disabled" in html


def test_the_page_sends_the_click_and_says_the_servers_reason():
    body = JS[JS.index("async function askIdentity("):]
    body = body[:body.index("\n}\n")]
    assert "_post(`/api/identity/request/${_seg(escId)}`, { proposal: digest, verb })" in body
    assert "toast('✗ ' + d.error" in body and "d.command" in body
    actions = JS[JS.index("const ACTIONS = {"):]
    assert "\n  askIdentity," in actions[:actions.index("};")]
