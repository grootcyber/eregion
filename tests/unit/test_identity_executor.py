"""IR1cf (#1603; docs/design/reponse-identite.md §3.3, §9.2, §9.4, §9.14): the identity executor — a request
of the console on a card the watch signed, the operator's approval beside it, its guards one by one, its
register written before Graph, its way back bounded to what it disabled, the rate (option C: one verb per card,
one an hour for the test tenant), its receipts signed, its start refused.

On a fake Graph (``FakeGraph``), a fake card store and ports: no Azure, no Graph, no network, no model, a
throwaway HOME. The keys come from fixed seeds; every id is a placeholder. Mutants M9752–M9763
(scripts/mutants/IR1cf.py) and M9867–M9876 (scripts/mutants/IR1cn.py) are measured here.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import eregion_core.action_queue as aq
import eregion_core.identity_operator as iop
import eregion_core.identity_queue as iq
import eregion_core.identity_receipts as ir
import eregion_core.watch_key as watch_key
from eregion_core import identity_tenant as it
from eregion_core.inscription import IdentityScope
from eregion_core.never_target import NeverTarget
from glorfindel import escalations
from glorfindel import identity_executor as ie
from glorfindel import identity_register as reg
from glorfindel.providers.azure import entra_write
from glorfindel.providers.azure import identity_evidence as ev
from glorfindel.providers.azure.graph import Unreadable

CONSOLE = watch_key.Signer(bytes(range(40, 72)))
WATCH = watch_key.Signer(bytes(range(32)))
OPERATOR = watch_key.Signer(bytes(range(160, 192)))
IDENTITY = watch_key.Signer(bytes(range(200, 232)))     # the executor's own key
STRANGER = watch_key.Signer(bytes(range(120, 152)))
BOT = watch_key.Signer(bytes(range(80, 112)))           # the bot's key: pinned, it asks no verb
NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
ON = {iq.FLAG_ENV: "1"}
TENANT = "00000000-0000-0000-0000-0000000000f0"
REAL_TENANT = "00000000-0000-0000-0000-0000000000f1"
TEST_SUB = "00000000-0000-0000-0000-0000000000f2"
RG = "rg-audit-annuaire"
OPERATOR_OID = "00000000-0000-0000-0000-0000000000ee"
APP = "00000000-0000-0000-0000-0000000000c1"
OTHER_APP = "00000000-0000-0000-0000-0000000000c4"
APP_ID = "00000000-0000-0000-0000-0000000000c9"
SP = "a1b2c3d4-0000-0000-0000-0000000000c2"            # the principal the watch proposes
OTHER_SP = "e5f6a7b8-0000-0000-0000-0000000000c3"      # another principal, on the same card
NAME = "app-target"
CARD = "card-1"
NEVER = NeverTarget(ids=frozenset({OPERATOR_OID}), operators=frozenset({OPERATOR_OID}))
SCOPE = IdentityScope(bench=it.TEST_TENANT_BENCH, tenant_id=TENANT, subscription_id=TEST_SUB, resource_group=RG,
                      never=NEVER, real_tenant_id=REAL_TENANT)
READER = {"tid": TENANT, "oid": "00000000-0000-0000-0000-0000000000a0", "appid": "00000000-0000-0000-0000-0000000000a1"}
GROUP_TAGS = {"eregion-target": "dir-tenant", "eregion-zone": "bench", "eregion-identities": APP}
ARMED = SimpleNamespace(armed=True, allows=lambda verb: True, reasons=lambda: "")


def _identity(sp=SP, app=APP):
    return {"application": {"id": app, "appId": APP_ID, "signInAudience": "AzureADMyOrg",
                            "tags": ["eregion-target=dir-tenant", "eregion-zone=bench"]},
            "service_principal": {"id": sp, "appId": APP_ID, "servicePrincipalType": "Application",
                                  "appOwnerOrganizationId": TENANT},
            "owned": [], "assigned_to": [], "member_of": [], "app_roles_held": [], "directory_roles": []}


def _proposal(sp=SP, card=CARD, at=NOW - timedelta(hours=1), verb="entra_disable_principal") -> dict:
    plan = {"tenant": "dir_tenant", "correlation_id": "c-1", "event_id": f"c-1|{sp}",
            "items": [{"n": 1, "verb": verb, "by": "executor", "weight": "heavy",
                       "target": {"type": "servicePrincipal", "id": sp, "name": NAME,
                                  "application": OTHER_APP if sp == OTHER_SP else APP,
                                  "app_id": APP_ID}}]}
    return iq.sign_proposal(iq.proposal_fields(card, plan, plan["items"][0]), WATCH, at)


PROPOSAL = _proposal()


def _card(*proposals, card=CARD, **kw) -> dict:
    out = {"id": card, "status": "pending", "escalation_type": iq.CARD_TYPE,
           iq.CARD_FIELD: list(proposals) or [PROPOSAL]}
    out.update(kw)
    return out


class FakeGraph:
    """The executor's Graph: principals by object id, every call written down."""

    def __init__(self, enabled=True):
        self.sps = {SP: {"id": SP, "appId": APP_ID, "displayName": NAME, "accountEnabled": enabled}}
        self.calls: list[tuple] = []
        self.fail: BaseException | None = None

    def principal(self, oid):
        self.calls.append(("principal", oid))
        return dict(self.sps[oid]) if oid in self.sps else None

    def named(self, name):
        self.calls.append(("named", name))
        return [{"id": s["id"]} for s in self.sps.values() if s["displayName"] == name]

    def set_enabled(self, oid, enabled):
        self.calls.append(("set_enabled", oid, enabled))
        if self.fail is not None:
            raise self.fail
        self.sps[oid]["accountEnabled"] = enabled

    @property
    def writes(self):
        return [c[1:] for c in self.calls if c[0] == "set_enabled"]


class World:
    """One executor on tmp: the queue under ``root``, its register and nonces in files, the cards in a list."""

    def __init__(self, tmp_path, graph=None, cards=None, **kw):
        self.tmp, self.root = tmp_path, tmp_path / "runs"
        self.graph = graph or FakeGraph()
        self.cards = cards if cards is not None else [_card()]
        self.alarms: list[dict] = []
        self.said: list[str] = []
        self.evidence = kw.pop("evidence", lambda p: True)
        self.enrolment = kw.pop("enrolment", lambda app: (
            _identity(sp=OTHER_SP if app == OTHER_APP else SP, app=app), {**GROUP_TAGS, "eregion-identities": app},
            READER))
        self.contract = kw.pop("contract", lambda: ARMED)
        self.kw = kw
        self.read: list[str] = []                       # the applications whose enrolment was read
        self.executor = self.new()

    def new(self):
        """A new executor on the same files — a restart."""
        return ie.IdentityExecutor(
            IDENTITY, graph=self.graph, enrolment=lambda app: self.read.append(app) or self.enrolment(app),
            evidence=lambda p: self.evidence(p), contract=lambda: self.contract(), scope=self.kw.get("scope", SCOPE),
            watch_public=WATCH.public, operator_pin=OPERATOR.public, root=self.root,
            pins={"console": CONSOLE.public, "bot": BOT.public}, seen=aq.SeenFile(self.tmp / "seen.json"), rate=aq.Rate(600),
            register=reg.Register(self.tmp / "executions.json"), cards=lambda: self.cards,
            alarm=lambda **c: self.alarms.append(c), say=self.said.append, environ=ON, clock=lambda: NOW)

    def ask(self, proposal=PROPOSAL, verb="entra_disable_principal", at=NOW, signer=CONSOLE, target=None,
            card=CARD, approve=True, typed=NAME, prefix=None, operator=OPERATOR, said="console", queue="console",
            lifetime_s=iq.MAX_LIFETIME_S, then=None) -> str:
        """The console's request, and the operator's approval beside it (the forward verb). ``said``: the service
        the request names; ``queue``, the one it lies in; ``then``, a change to the document once signed."""
        doc = iq.new_request(signer, service=said, verb=verb, tenant="dir_tenant",
                             target=target or proposal["target"]["id"], card=(card, aq.digest(proposal)), now=at,
                             by={"via": "console-token", "session": "s"}, lifetime_s=lifetime_s)
        if then is not None:
            then(doc)
        data = json.dumps(doc, separators=(",", ":")).encode()
        directory = iq.request_dir(queue, self.root)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{doc['id']}.json").write_bytes(data)
        if approve and verb == proposal["verb"]:
            approval = iop.sign(operator, request_id=doc["id"], request_bytes=data, typed=typed,
                                target_prefix=prefix or proposal["target"]["id"][:8], now=at)
            iop.path_for(directory, doc["id"]).write_text(iop.dumps(approval))
        return doc["id"]

    def run(self, rid, at=NOW + timedelta(seconds=10), queue="console") -> dict | None:
        return self.executor.look(queue, rid, at)

    def receipt(self, rid) -> dict | None:
        doc, why = ir.said("console", rid, public=IDENTITY.public, root=self.root)
        assert not why
        return doc

    def register(self) -> reg.Register:
        return reg.Register(self.tmp / "executions.json")


def _code(world, rid, **kw) -> str:
    got = world.run(rid, **kw)
    assert got is not None and got["state"] == "refused", got
    return got["code"]


# ── The verb ────────────────────────────────────────────────────────────────────────

def test_an_approved_request_on_a_waiting_card_disables_the_principal_and_signs_its_receipt(tmp_path):
    w = World(tmp_path)
    rid = w.ask()
    got = w.run(rid)
    assert got["state"] == "done" and got["result"] == {"held": True, "before": True, "after": False}
    assert w.graph.writes == [(SP, False)]
    said = w.receipt(rid)
    assert said == got and said["key"] == IDENTITY.fingerprint and not ir.refusal(said, "receipt", IDENTITY.public)
    entry = w.register().entry(f"{aq.digest(PROPOSAL)}|entra_disable_principal")
    assert entry["state"] == "done" and entry["held"] is True and entry["before"] is True
    assert w.alarms == []


def test_its_receipt_is_signed_by_its_own_key_under_its_own_domain(tmp_path):
    w = World(tmp_path)
    rid = w.ask()
    got = w.run(rid)
    assert ir.refusal(got, "receipt", STRANGER.public)
    assert not watch_key.holds(IDENTITY.public, iq.DOMAIN_REQUEST, got)
    assert ir.refusal(dict(got, state="refused"), "receipt", IDENTITY.public) == "its signature does not hold"


def test_a_heavy_verb_waits_for_the_operator_while_its_card_waits(tmp_path):
    w = World(tmp_path)
    rid = w.ask(approve=False)
    assert w.run(rid) is None and w.receipt(rid) is None
    w.cards[0]["status"] = "acknowledged"                 # the card closed between two looks
    assert _code(w, rid) == "card_not_pending"
    assert w.graph.calls == []


def test_a_heavy_verb_whose_life_ended_is_judged_and_refused(tmp_path):
    w = World(tmp_path)
    rid = w.ask(approve=False)
    assert _code(w, rid, at=NOW + timedelta(seconds=iq.MAX_LIFETIME_S + 1)) == "expired"


def test_a_card_closed_then_reopened_between_two_looks_is_read_again(tmp_path):
    """The card is read at each look: a request answered once on a card no longer pending is never taken back
    — its nonce taken, a new gesture asked."""
    w = World(tmp_path)
    rid = w.ask()
    w.cards[0]["status"] = "resolved"
    assert _code(w, rid) == "card_not_pending"
    w.cards[0]["status"] = "pending"
    assert w.executor.poll(NOW + timedelta(seconds=20)) == []
    assert w.receipt(rid)["code"] == "card_not_pending" and w.graph.writes == []


def test_a_poll_judges_each_request_once_and_never_twice(tmp_path):
    w = World(tmp_path)
    rid = w.ask()
    (got,) = w.executor.poll(NOW + timedelta(seconds=10))
    assert got["state"] == "done" and got["request"] == rid
    assert w.executor.poll(NOW + timedelta(seconds=20)) == []
    assert w.new().poll(NOW + timedelta(seconds=30)) == []       # a restart reads its receipt
    assert w.graph.writes == [(SP, False)]


# ── The critical refusals: a card, never Graph ──────────────────────────────────────

def _stranger_request(w):
    return w.ask(signer=STRANGER)


def _stranger_approval(w):
    return w.ask(operator=STRANGER)


def _evidence_gone(w):
    w.evidence = lambda p: False
    return w.ask()


def _never(w):
    w.kw["scope"] = IdentityScope(bench=it.TEST_TENANT_BENCH, tenant_id=TENANT, subscription_id=TEST_SUB,
                                  resource_group=RG, real_tenant_id=REAL_TENANT,
                                  never=NeverTarget(ids=frozenset({OPERATOR_OID, SP}),
                                                    operators=frozenset({OPERATOR_OID})))
    w.executor = w.new()
    return w.ask()


def _never_by_graph(w):
    """The target itself not named, but its application owns the operator: never_target, read in Graph."""
    identity = _identity()
    identity["owned"] = [OPERATOR_OID]
    w.enrolment = lambda app: (identity, GROUP_TAGS, READER)
    return w.ask()


def _other_prefix(w):
    return w.ask(prefix=OTHER_SP[:8])


@pytest.mark.parametrize("make,code,origin", [
    (_stranger_request, "unknown_key", "queue"),
    (_stranger_approval, "unknown_key", "operator"),
    (_other_prefix, "target_mismatch", "operator"),
    (_evidence_gone, "evidence_mismatch", "queue"),
    (_never, "never_target", "queue"),
])
def test_each_critical_refusal_opens_a_card_decided_by_the_code_and_never_calls_graph(tmp_path, make, code,
                                                                                         origin):
    w = World(tmp_path)
    rid = make(w)
    got = w.run(rid)
    assert (got["state"], got["code"], got["from"]) == ("refused", code, origin)
    assert w.graph.calls == []
    (card,) = w.alarms
    assert (card["escalation_type"], card["severity"], card["action"]) == ("queue_tampered", "critical", "none")
    assert card["signal_id"] == f"identity-queue-console-{code}" and "Nothing was done" in card["reason"]


def test_never_target_named_is_refused_before_any_read(tmp_path):
    w = World(tmp_path)
    assert _code(w, _never(w)) == "never_target"
    assert w.read == [] and w.graph.calls == []


def test_never_target_read_in_graph_opens_a_card_and_never_writes(tmp_path):
    w = World(tmp_path)
    rid = _never_by_graph(w)
    assert _code(w, rid) == "never_target"
    assert w.graph.writes == [] and w.alarms[0]["escalation_type"] == "queue_tampered"


def test_the_critical_list_takes_the_queues_and_the_operators_target_mismatch_with_them():
    assert iq.CRITICAL <= ie.CRITICAL and iop.CRITICAL <= ie.CRITICAL
    assert "target_mismatch" in ie.CRITICAL and "too_long" in ie.CRITICAL
    assert not ie.CRITICAL & (ie.RATE | ie.UNAVAILABLE)


def test_another_proposal_of_the_same_card_is_refused_target_mismatch(tmp_path):
    """Review of IR1cm (#1616, finding 5): the 8 characters are compared with the proposal `proposal_refusal`
    returns — the watch's, signed, the request's own —, never another proposal of the card."""
    other = _proposal(sp=OTHER_SP)
    w = World(tmp_path, cards=[_card(PROPOSAL, other)])
    w.graph.sps[OTHER_SP] = {"id": OTHER_SP, "appId": APP_ID, "displayName": "app-other", "accountEnabled": True}
    rid = w.ask(proposal=PROPOSAL, prefix=OTHER_SP[:8])
    got = w.run(rid)
    assert (got["code"], got["from"]) == ("target_mismatch", "operator")
    assert w.graph.calls == [] and w.alarms[0]["escalation_type"] == "queue_tampered"
    rid = w.ask(proposal=other, prefix=SP[:8])
    assert _code(w, rid) == "target_mismatch"


def test_a_card_at_most_once_an_hour_per_service_and_code(tmp_path):
    w = World(tmp_path)
    for _ in range(3):
        assert _code(w, w.ask(signer=STRANGER)) == "unknown_key"
    assert len(w.alarms) == 1


# ── IR1cf r1, finding 1: a request that may never be acted on never waits ─────────────

def _seen_already(w):
    rid = w.ask(approve=False)
    assert aq.SeenFile(w.tmp / "seen.json").claim(f"request:{rid}", NOW + timedelta(hours=1), NOW)
    return rid, "console"


@pytest.mark.parametrize("make,code", [
    (lambda w: (w.ask(approve=False, then=lambda d: d.update(sig=None)), "console"), "unsigned"),
    (lambda w: (w.ask(approve=False, signer=STRANGER), "console"), "unknown_key"),
    (lambda w: (w.ask(approve=False, then=lambda d: d["by"].update(session="other")), "console"), "bad_signature"),
    (lambda w: (w.ask(approve=False, said="bot"), "console"), "wrong_service"),
    (lambda w: (w.ask(approve=False, signer=BOT), "console"), "wrong_service"),
    (lambda w: (w.ask(approve=False, signer=BOT, said="bot", queue="bot"), "bot"), "verb_not_allowed"),
    (lambda w: (w.ask(approve=False, lifetime_s=iq.MAX_LIFETIME_S + 60), "console"), "too_long"),
    (_seen_already, "replayed"),
], ids=["unsigned", "unknown_key", "bad_signature", "wrong_service", "wrong_service_key", "verb_not_allowed",
        "too_long", "replayed"])
def test_a_heavy_verb_that_may_never_run_is_judged_at_once_on_a_waiting_card(tmp_path, make, code):
    """A heavy verb, no approval beside it, its card pending: it waits only if it could be acted on once
    approved — any other request is judged at the first look, its critical refusal a card, never Graph."""
    w = World(tmp_path)
    rid, queue = make(w)
    got = w.run(rid, queue=queue)
    assert got is not None and (got["state"], got["code"]) == ("refused", code), got
    assert w.graph.calls == []
    (card,) = w.alarms
    assert (card["escalation_type"], card["severity"], card["action"]) == ("queue_tampered", "critical", "none")


def test_a_request_that_may_still_be_acted_on_waits_and_its_nonce_stays_free(tmp_path):
    w = World(tmp_path)
    rid = w.ask(approve=False)
    assert w.run(rid) is None and w.run(rid, at=NOW + timedelta(minutes=5)) is None
    assert not aq.SeenFile(w.tmp / "seen.json").holds(f"request:{rid}", NOW)
    assert w.alarms == [] and w.graph.calls == []


# ── IR1cf r1, findings 2, 3, 4, 7 ───────────────────────────────────────────────────

def test_a_card_closed_while_its_guards_are_read_is_never_acted_on(tmp_path):
    w = World(tmp_path)

    def closes(proposal):
        w.cards[0]["status"] = "resolved"                # closed while the workspace is read
        return True
    w.evidence = closes
    got = w.run(w.ask())
    assert (got["state"], got["code"]) == ("refused", "card_not_pending")
    assert "closed while its guards were read" in got["reason"]
    assert w.graph.writes == [] and w.register().consumed() == frozenset()


@pytest.mark.parametrize("gone,code", [("never", "never_target"), ("evidence", "evidence_mismatch")])
def test_within_the_hour_a_critical_refusal_is_never_hidden_by_the_rate(tmp_path, gone, code):
    other = _proposal(sp=OTHER_SP, card="card-2")
    w = World(tmp_path, cards=[_card(), _card(other, card="card-2")])
    w.graph.sps[OTHER_SP] = {"id": OTHER_SP, "appId": APP_ID, "displayName": "app-other", "accountEnabled": True}
    assert w.run(w.ask())["state"] == "done"
    if gone == "never":
        w.kw["scope"] = IdentityScope(bench=it.TEST_TENANT_BENCH, tenant_id=TENANT, subscription_id=TEST_SUB,
                                      resource_group=RG, real_tenant_id=REAL_TENANT,
                                      never=NeverTarget(ids=frozenset({OPERATOR_OID, OTHER_SP}),
                                                        operators=frozenset({OPERATOR_OID})))
        w.executor = w.new()
    else:
        w.evidence = lambda p: p["target"]["id"] != OTHER_SP
    soon = NOW + timedelta(minutes=10)
    got = w.run(w.ask(proposal=other, card="card-2", at=soon, typed="app-other"), at=soon)
    assert got["code"] == code
    assert [a["escalation_type"] for a in w.alarms] == ["queue_tampered"]
    assert w.graph.writes == [(SP, False)]


def test_a_card_that_proposes_the_enabling_is_never_taken_for_a_forward_verb(tmp_path):
    enabling = _proposal(verb="entra_enable_principal")
    w = World(tmp_path, cards=[_card(enabling)])
    got = w.run(w.ask(proposal=enabling, verb="entra_enable_principal"))
    assert (got["state"], got["code"]) == ("refused", "not_executed")
    assert w.graph.calls == [] and w.register().consumed() == frozenset()


def test_a_register_unreadable_at_the_way_back_refuses_register_unavailable(tmp_path):
    w = World(tmp_path)
    assert w.run(w.ask())["state"] == "done"

    def unreadable(*args):
        raise reg.Unavailable("the register went unreadable")
    w.executor.register.undone_by_me = unreadable
    later = NOW + timedelta(hours=1, minutes=1)
    got = w.run(w.ask(verb="entra_enable_principal", at=later), at=later + timedelta(seconds=5))
    assert (got["state"], got["code"]) == ("refused", "register_unavailable")
    assert w.alarms[-1]["escalation_type"] == "queue_unavailable"
    assert w.graph.writes == [(SP, False)]


# ── IR1cf r1, finding 5: a verb whose outcome is not known makes a card ─────────────

def _uncertain(w) -> dict:
    (card,) = [a for a in w.alarms if a["escalation_type"] == ie.UNCERTAIN_TYPE]
    assert (card["severity"], card["action"]) == ("high", "none")
    assert "Graph may have acted" in card["reason"] and SP in card["reason"]
    return card


def test_a_failed_write_makes_an_uncertain_card(tmp_path):
    w = World(tmp_path)
    w.graph.fail = entra_write.WriteFailed("Graph answered 500 to the write, not 204", 500)
    assert w.run(w.ask())["code"] == "write_failed"
    assert "write_failed" in _uncertain(w)["reason"]


def test_a_write_graph_does_not_hold_makes_an_uncertain_card(tmp_path):
    w = World(tmp_path)
    w.graph.set_enabled = lambda oid, on: w.graph.calls.append(("set_enabled", oid, on))   # said, not held
    got = w.run(w.ask())
    assert got["state"] == "done" and got["result"]["held"] is False
    assert "does not say it held" in _uncertain(w)["reason"]


def test_a_held_write_makes_no_uncertain_card(tmp_path):
    w = World(tmp_path)
    assert w.run(w.ask())["result"]["held"] is True
    assert w.alarms == []


def test_a_verb_cut_by_a_stop_makes_an_uncertain_card_at_the_start(tmp_path):
    w = World(tmp_path)
    w.graph.fail = _Crash()
    with pytest.raises(_Crash):
        w.run(w.ask())
    assert w.alarms == []
    w.executor = w.new()
    assert w.executor.recover(NOW + timedelta(minutes=1)) == 1
    card = _uncertain(w)
    assert "interrupted" in card["reason"] and CARD in card["reason"]
    assert card["escalation_type"] in escalations._NOT_DECISIONS


# ── The register before the call ────────────────────────────────────────────────────

class _Crash(BaseException):
    """The process killed between the register and Graph's answer."""


def test_a_crash_between_the_register_and_the_call_never_replays_the_verb(tmp_path):
    w = World(tmp_path)
    w.graph.fail = _Crash()
    rid = w.ask()
    with pytest.raises(_Crash):
        w.run(rid)
    entry = w.register().entry(f"{aq.digest(PROPOSAL)}|entra_disable_principal")
    assert entry["state"] == "claimed"
    w.graph.fail = None
    again = w.new()                                     # the restart
    assert again.recover(NOW + timedelta(minutes=1)) == 1
    assert w.receipt(rid)["state"] == "failed" and w.receipt(rid)["code"] == "interrupted"
    assert w.register().entry(f"{aq.digest(PROPOSAL)}|entra_disable_principal")["state"] == "interrupted"
    assert again.poll(NOW + timedelta(minutes=1)) == []
    w.executor = again
    rid2 = w.ask(at=NOW + timedelta(minutes=2))
    assert _code(w, rid2, at=NOW + timedelta(minutes=2, seconds=5)) == "proposal_consumed"
    assert w.graph.writes == [(SP, False)]               # the one attempt, never a second


def test_the_register_is_written_before_graph_is_called(tmp_path):
    w = World(tmp_path)
    seen = []
    key = f"{aq.digest(PROPOSAL)}|entra_disable_principal"
    w.graph.set_enabled = lambda oid, on: seen.append(w.register().entry(key))
    w.run(w.ask())
    assert seen and seen[0]["state"] == "claimed"


def test_a_failed_write_is_said_and_never_tried_again(tmp_path):
    w = World(tmp_path)
    w.graph.fail = entra_write.WriteFailed("Graph answered 500 to the write, not 204", 500)
    rid = w.ask()
    got = w.run(rid)
    assert (got["state"], got["code"]) == ("failed", "write_failed") and "check the principal" in got["reason"]
    assert w.register().entry(f"{aq.digest(PROPOSAL)}|entra_disable_principal")["state"] == "failed"
    w.graph.fail = None
    assert _code(w, w.ask(at=NOW + timedelta(hours=2)), at=NOW + timedelta(hours=2, seconds=5)) == \
        "proposal_consumed"


def test_a_register_that_cannot_be_read_refuses_and_opens_a_card(tmp_path):
    w = World(tmp_path)
    (tmp_path / "executions.json").write_text("not json")
    assert _code(w, w.ask()) == "register_unavailable"
    assert w.graph.calls == [] and w.alarms[0]["escalation_type"] == "queue_unavailable"


# ── The way back ────────────────────────────────────────────────────────────────────

def test_the_way_back_enables_what_identity_disabled_after_the_hour(tmp_path):
    w = World(tmp_path)
    assert w.run(w.ask())["state"] == "done"
    later = NOW + timedelta(hours=1, minutes=1)
    rid = w.ask(verb="entra_enable_principal", at=later)
    got = w.run(rid, at=later + timedelta(seconds=5))
    assert got["state"] == "done" and got["result"] == {"held": True, "before": False, "after": True}
    assert w.graph.writes == [(SP, False), (SP, True)]


def test_the_way_back_needs_no_operators_approval_and_never_waits(tmp_path):
    w = World(tmp_path)
    rid = w.ask(verb="entra_enable_principal", approve=False)
    assert _code(w, rid) == "nothing_to_undo"            # never disabled by identity: judged at once
    assert w.graph.calls == []


def test_the_way_back_never_enables_what_was_disabled_before_identity(tmp_path):
    w = World(tmp_path, graph=FakeGraph(enabled=False))
    assert _code(w, w.ask()) == "nothing_to_do"
    assert w.register().consumed() == frozenset()        # nothing_to_do burns nothing
    later = NOW + timedelta(hours=2)
    assert _code(w, w.ask(verb="entra_enable_principal", at=later), at=later) == "nothing_to_undo"
    assert w.graph.writes == []


@pytest.mark.parametrize("state,before,held", [("failed", True, None), ("interrupted", True, None),
                                                ("done", False, True), ("done", True, False)])
def test_the_way_back_is_refused_unless_identity_disabled_it_and_graph_said_so(tmp_path, state, before, held):
    w = World(tmp_path, graph=FakeGraph(enabled=False))
    key = f"{aq.digest(PROPOSAL)}|entra_disable_principal"
    r = w.register()
    r.claim(key, card=CARD, verb="entra_disable_principal", target=SP, request="r" * 32, service="console",
            before=before, now=NOW - timedelta(hours=3))
    r.settle(key, state, held=held)
    assert _code(w, w.ask(verb="entra_enable_principal")) == "nothing_to_undo"
    assert w.graph.writes == []


def test_nothing_to_do_burns_neither_the_verb_nor_its_way_back(tmp_path):
    w = World(tmp_path, graph=FakeGraph(enabled=False))
    assert _code(w, w.ask()) == "nothing_to_do"
    w.graph.sps[SP]["accountEnabled"] = True             # enabled again by hand
    got = w.run(w.ask(at=NOW + timedelta(minutes=5)), at=NOW + timedelta(minutes=5, seconds=5))
    assert got["state"] == "done" and w.graph.writes == [(SP, False)]


# ── The guards ──────────────────────────────────────────────────────────────────────

def test_a_proposal_too_old_is_refused(tmp_path):
    old = _proposal(at=NOW - timedelta(seconds=iq.PROPOSAL_MAX_AGE_S + 60))
    w = World(tmp_path, cards=[_card(old)])
    assert _code(w, w.ask(proposal=old)) == "proposal_too_old"
    assert w.graph.calls == []
    fresh = _proposal(at=NOW - timedelta(seconds=iq.PROPOSAL_MAX_AGE_S - 60))
    w2 = World(tmp_path / "2", cards=[_card(fresh)])
    assert w2.run(w2.ask(proposal=fresh))["state"] == "done"


def test_a_proposal_signed_ahead_of_the_clock_is_refused(tmp_path):
    ahead = _proposal(at=NOW + timedelta(hours=1))
    w = World(tmp_path, cards=[_card(ahead)])
    assert _code(w, w.ask(proposal=ahead)) == "proposal_mismatch"


def test_a_name_that_is_not_unique_is_refused(tmp_path):
    w = World(tmp_path)
    w.graph.sps[OTHER_SP] = {"id": OTHER_SP, "appId": "00000000-0000-0000-0000-0000000000ca",
                             "displayName": NAME, "accountEnabled": True}
    assert _code(w, w.ask()) == "name_not_unique"
    assert w.graph.writes == []


def test_the_name_typed_is_the_one_graph_reads(tmp_path):
    w = World(tmp_path)
    assert _code(w, w.ask(typed="app-targe")) == "operator_gesture_missing"
    assert w.graph.writes == []


def test_a_principal_graph_names_otherwise_is_refused(tmp_path):
    w = World(tmp_path)
    w.graph.sps[SP]["appId"] = "00000000-0000-0000-0000-0000000000cb"
    assert _code(w, w.ask()) == "proposal_mismatch"
    del w.graph.sps[SP]
    assert _code(w, w.ask(at=NOW + timedelta(seconds=1))) == "not_enrolled"
    assert w.graph.writes == []


def test_a_principal_graph_does_not_read_is_refused(tmp_path):
    w = World(tmp_path)

    def gone(oid):
        raise Unreadable("Graph unreachable", "delay")
    w.graph.principal = gone
    assert _code(w, w.ask()) == "unreadable"
    assert w.graph.writes == [] and w.alarms == []


def test_beyond_its_contract_nothing_runs(tmp_path):
    w = World(tmp_path, contract=lambda: SimpleNamespace(armed=False, allows=lambda v: False,
                                                         reasons=lambda: "a right missing"))
    assert _code(w, w.ask()) == "beyond_contract"
    assert w.graph.calls == []


def test_an_application_not_enrolled_or_out_of_its_zone_is_refused(tmp_path):
    w = World(tmp_path, enrolment=lambda app: (_identity(), {**GROUP_TAGS, "eregion-identities": ""}, READER))
    assert _code(w, w.ask()) in ("not_enrolled", "zone")
    w.enrolment = lambda app: (_identity(sp=OTHER_SP), GROUP_TAGS, READER)
    assert _code(w, w.ask(at=NOW + timedelta(seconds=1))) == "proposal_mismatch"

    def boom(app):
        raise RuntimeError("Graph down")
    w.enrolment = boom
    assert _code(w, w.ask(at=NOW + timedelta(seconds=2))) == "unreadable"
    assert w.graph.calls == []


def test_the_evidence_unreadable_refuses_without_a_card(tmp_path):
    def unreadable(p):
        raise ev.EvidenceUnreadable("answered 503")
    w = World(tmp_path, evidence=unreadable)
    assert _code(w, w.ask()) == "unreadable"
    assert w.alarms == [] and w.graph.calls == []


def test_a_verb_it_does_not_execute_is_refused_at_once(tmp_path):
    other = _proposal(verb="entra_disable_user")
    w = World(tmp_path, cards=[_card(other)])
    rid = w.ask(proposal=other, verb="entra_disable_user", approve=False)
    assert _code(w, rid) == "not_executed"
    assert w.graph.calls == []


# ── The rate (option C) ─────────────────────────────────────────────────────────────

def test_one_verb_per_card(tmp_path):
    other = _proposal(sp=OTHER_SP)
    w = World(tmp_path, cards=[_card(PROPOSAL, other)])
    w.graph.sps[OTHER_SP] = {"id": OTHER_SP, "appId": APP_ID, "displayName": "app-other", "accountEnabled": True}
    assert w.run(w.ask())["state"] == "done"
    later = NOW + timedelta(hours=2)
    got = w.run(w.ask(proposal=other, at=later, typed="app-other"), at=later)
    assert got["code"] == "card_rate"
    assert w.graph.writes == [(SP, False)]
    assert w.alarms[0]["escalation_type"] == "identity_held" and w.alarms[0]["severity"] == "medium"


def test_one_verb_an_hour_for_the_test_tenant_the_way_back_included(tmp_path):
    other = _proposal(sp=OTHER_SP, card="card-2")
    w = World(tmp_path, cards=[_card(), _card(other, card="card-2")])
    w.graph.sps[OTHER_SP] = {"id": OTHER_SP, "appId": APP_ID, "displayName": "app-other", "accountEnabled": True}
    assert w.run(w.ask())["state"] == "done"
    soon = NOW + timedelta(minutes=10)
    got = w.run(w.ask(proposal=other, card="card-2", at=soon, typed="app-other"), at=soon)
    assert got["code"] == "tenant_rate" and "in 51 min" in got["reason"]
    back = w.run(w.ask(verb="entra_enable_principal", at=soon + timedelta(seconds=1)), at=soon)
    assert back["code"] == "tenant_rate"
    (card,) = w.alarms                                  # one card an hour per code
    assert card["escalation_type"] == "identity_held"
    assert "one verb an hour" in card["reason"] and "waits for the end of the hour" in card["reason"]
    assert w.graph.writes == [(SP, False)]
    later = NOW + timedelta(hours=1, seconds=15)       # the hour from the verb (judged at NOW + 10 s)
    got = w.run(w.ask(proposal=other, card="card-2", at=later, typed="app-other"), at=later)
    assert got["state"] == "done", (got["code"], got["reason"])


def test_the_rate_is_judged_again_in_the_claim(tmp_path):
    r = reg.Register(tmp_path / "executions.json")
    r.claim("a|entra_disable_principal", card="c1", verb="entra_disable_principal", target=SP, request="r",
            service="console", before=True, now=NOW)
    with pytest.raises(reg.Taken) as t:
        r.claim("b|entra_disable_principal", card="c2", verb="entra_disable_principal", target=SP, request="r",
                service="console", before=True, now=NOW + timedelta(minutes=59))
    assert t.value.code == "tenant_rate"
    with pytest.raises(reg.Taken) as t:
        r.claim("a|entra_disable_principal", card="c1", verb="entra_disable_principal", target=SP, request="r",
                service="console", before=True, now=NOW + timedelta(hours=2))
    assert t.value.code == "proposal_consumed"
    with pytest.raises(reg.Taken) as t:
        r.claim("c|entra_disable_principal", card="c1", verb="entra_disable_principal", target=SP, request="r",
                service="console", before=True, now=NOW + timedelta(hours=2))
    assert t.value.code == "card_rate"
    r.claim("a|entra_enable_principal", card="c1", verb="entra_enable_principal", target=SP, request="r",
            service="console", before=False, now=NOW + timedelta(hours=2))
    assert r.rate_refusal("c3", "entra_disable_principal", NOW + timedelta(hours=2, minutes=1)).code == "tenant_rate"


# ── The register ────────────────────────────────────────────────────────────────────

def test_the_register_forgets_what_is_older_than_its_days(tmp_path):
    r = reg.Register(tmp_path / "executions.json")
    r.claim("old|v", card="c1", verb="entra_disable_principal", target=SP, request="r", service="console",
            before=True, now=NOW - timedelta(days=reg.KEEP_DAYS + 1))
    r.claim("new|v", card="c2", verb="entra_disable_principal", target=SP, request="r", service="console",
            before=True, now=NOW)
    assert r.consumed() == frozenset({"new|v"})


def test_the_register_says_its_end_and_its_cut(tmp_path):
    r = reg.Register(tmp_path / "executions.json")
    with pytest.raises(reg.Unavailable):
        r.settle("none", "done")
    with pytest.raises(ValueError):
        r.settle("none", "claimed")
    r.claim("k", card="c", verb="entra_disable_principal", target=SP, request="r", service="console",
            before=True, now=NOW)
    assert r.interrupted() == ["k"] and r.interrupted() == []
    assert r.entry("k")["state"] == "interrupted" and r.last() == NOW
    assert oct((tmp_path / "executions.json").stat().st_mode & 0o777) == "0o600"


@pytest.mark.parametrize("text", ["[]", '{"executions": []}', '{"executions": {"k": {"state": "x", "at": "y"}}}',
                                  '{"executions": {}, "more": 1}'])
def test_a_register_of_another_form_is_unavailable(tmp_path, text):
    (tmp_path / "executions.json").write_text(text)
    with pytest.raises(reg.Unavailable):
        reg.Register(tmp_path / "executions.json").consumed()


# ── The receipts, the status, the start ──────────────────────────────────────────────

def test_a_receipt_still_received_is_said_failed_at_the_start(tmp_path):
    w = World(tmp_path)
    rid = w.ask()
    w.executor._receipt("console", rid, "received")
    assert w.new().recover() == 1
    assert w.receipt(rid)["state"] == "failed"


# ── IR1cn: the receipts interrupted and received say their card and their verb ─────────

class _CutInVerify:
    """A rate whose take is cut by a stop: identity stopped while it verified the request."""

    def take(self, service, now):
        raise _Crash()


def _said(doc) -> tuple:
    return doc["state"], doc["code"], doc["card"], doc["verb"], doc["target"]


INTERRUPTED = ("failed", "interrupted", CARD, "entra_disable_principal", SP)


def test_a_verb_cut_between_its_register_and_graph_says_its_card_and_its_verb_once_interrupted(tmp_path):
    """IR1cn (M9868, M9871): the real executor cut between its claim and Graph's answer; at the restart, the
    receipt ``interrupted`` says the card, the verb and the target of the request — gone or not."""
    w = World(tmp_path)
    w.graph.fail = _Crash()
    rid = w.ask()
    with pytest.raises(_Crash):
        w.run(rid)
    (iq.request_dir("console", w.root) / f"{rid}.json").unlink()      # the request gone before the restart
    assert w.new().recover(NOW + timedelta(minutes=1)) == 1
    assert _said(w.receipt(rid)) == INTERRUPTED


def test_the_received_receipt_says_its_card_once_the_request_is_verified(tmp_path):
    """IR1cn (M9867): while the guards are read, the receipt ``received`` already says the card and the verb
    of the request verified — signed by identity's key."""
    w = World(tmp_path)
    rid = w.ask()
    seen = []
    w.evidence = lambda p: seen.append(w.receipt(rid)) or True
    assert w.run(rid)["state"] == "done"
    (during,) = seen
    assert _said(during) == ("received", "", CARD, "entra_disable_principal", SP)


def test_a_request_cut_after_its_verification_and_before_its_claim_keeps_its_card(tmp_path):
    """IR1cn (M9867, M9872): cut while its guards were read, before any register entry: the receipt
    ``received`` (signed once the request was verified) is what says its card, even once the request is gone."""
    w = World(tmp_path)
    rid = w.ask()
    w.evidence = lambda p: (_ for _ in ()).throw(_Crash())
    with pytest.raises(_Crash):
        w.run(rid)
    assert w.register().consumed() == frozenset()                     # no register entry
    (iq.request_dir("console", w.root) / f"{rid}.json").unlink()
    assert w.new().recover(NOW + timedelta(minutes=1)) == 1
    assert _said(w.receipt(rid)) == INTERRUPTED
    assert w.graph.writes == []


def _as_an_older_identity_left_it(w, rid, at):
    """The receipt ``received`` and the register entry an identity of before IR1cn wrote: no card in the receipt,
    no service in the entry — the same ``now`` in both, as its ``judge`` gave them."""
    w.executor._receipt("console", rid, "received", now=at)
    r = w.register()
    with r._locked():
        entries = r._read()
        for e in entries.values():
            e.pop("service", None)
        r._write(entries)


def test_a_receipt_of_an_older_identity_takes_its_card_from_the_register(tmp_path):
    """IR1cn (M9868, M9871): a receipt ``received`` written by an identity of before IR1cn (no card), its verb
    claimed in the register when it stopped (no service named): at the restart, the register says its card and
    its verb — the entry of this judgement, by its time."""
    w = World(tmp_path)
    w.graph.fail = _Crash()
    rid = w.ask()
    with pytest.raises(_Crash):
        w.run(rid)
    _as_an_older_identity_left_it(w, rid, NOW + timedelta(seconds=10))     # ``run``'s now
    assert w.receipt(rid)["card"] == ""
    assert w.new().recover(NOW + timedelta(minutes=1)) == 1
    assert _said(w.receipt(rid)) == INTERRUPTED


def test_a_request_cut_before_its_verification_says_no_card_never_another_requests(tmp_path):
    """IR1cn (M9876): a request cut while identity verified it says no card — neither the outside's text nor
    the card of another request the register holds."""
    w = World(tmp_path)
    assert w.run(w.ask())["state"] == "done"                          # a verb of another request, in the register
    rid = w.ask(at=NOW + timedelta(minutes=1))
    w.executor.rate = _CutInVerify()
    with pytest.raises(_Crash):
        w.run(rid, at=NOW + timedelta(minutes=1, seconds=5))
    assert _said(w.receipt(rid)) == ("received", "", "", "", "")
    assert w.new().recover(NOW + timedelta(minutes=2)) == 1
    assert _said(w.receipt(rid)) == ("failed", "interrupted", "", "", "")


def _cut_while_verified(monkeypatch, service=None):
    """identity stopped while it verified a request — of ``service`` alone, or of any."""
    real = iq.verify

    def verify(data, **kw):
        if service is None or kw.get("service") == service:
            raise _Crash()
        return real(data, **kw)
    monkeypatch.setattr(iq, "verify", verify)
    return lambda: monkeypatch.setattr(iq, "verify", real)


@pytest.mark.parametrize("later", [timedelta(0), timedelta(minutes=2)])
def test_a_bot_request_of_the_same_id_cut_while_verified_never_says_the_consoles_card(tmp_path, monkeypatch,
                                                                                      later):
    """IR1cn r1, finding 1 (M9669): the console's request took its verb; a file of the same name lies in the
    bot's queue (the ids are read in the receipts), and identity stops while it verifies it — in the same poll
    (the same ``now``: the register's time alone cannot tell them apart) or later. At the restart, the bot's
    receipt ``interrupted`` says no card: never the console's, its verb or its target."""
    w = World(tmp_path)
    rid = w.ask()
    bot = iq.request_dir("bot", w.root)
    bot.mkdir(parents=True, exist_ok=True)
    (bot / f"{rid}.json").write_text(json.dumps({"forged": True}))
    restore = _cut_while_verified(monkeypatch, "bot")
    at = NOW + timedelta(seconds=10)
    if later:
        assert w.run(rid, at=at)["state"] == "done"
        with pytest.raises(_Crash):
            w.executor.look("bot", rid, at + later)
    else:
        with pytest.raises(_Crash):
            w.executor.poll(at)                                       # the console's first, then the bot's
        assert w.receipt(rid)["state"] == "done"
    restore()
    assert w.new().recover(at + later + timedelta(minutes=1)) == 1
    bots, why = ir.said("bot", rid, public=IDENTITY.public, root=w.root)
    assert not why and _said(bots) == ("failed", "interrupted", "", "", "")
    assert _said(w.receipt(rid))[:3] == ("done", "", CARD)            # the console's own, untouched


def test_the_same_request_come_again_once_swept_never_says_its_old_card(tmp_path, monkeypatch):
    """IR1cn r1, finding 1 (M9668): the console's request took its verb, its receipt swept; the same file comes
    again in the same queue and identity stops while it verifies it. At the restart, its receipt ``interrupted``
    says no card: the register's entry is of another judgement of the same id (another time)."""
    w = World(tmp_path)
    rid = w.ask()
    path = iq.request_dir("console", w.root) / f"{rid}.json"
    data = path.read_bytes()
    assert w.run(rid)["state"] == "done"
    ir.receipt_path("console", rid, w.root).unlink()                  # swept
    path.write_bytes(data)                                            # the same name, come again
    restore = _cut_while_verified(monkeypatch)
    with pytest.raises(_Crash):
        w.new().look("console", rid, NOW + timedelta(hours=3))
    restore()
    assert w.new().recover(NOW + timedelta(hours=3, minutes=1)) == 1
    assert _said(w.receipt(rid)) == ("failed", "interrupted", "", "", "")
    assert w.graph.writes == [(SP, False)]                            # no verb more


def test_the_register_names_a_requests_entry_by_its_judgement_alone(tmp_path):
    """IR1cn r1, finding 4: two entries name the same request (two judgements of the same id, two hours apart —
    the rate keeps two claims of one time apart): each judgement finds its own, by its time and its service;
    another service, another time, none. An entry of an identity of before IR1cn names no service: its time
    alone says it."""
    r = reg.Register(tmp_path / "executions.json")
    first, second = NOW, NOW + timedelta(hours=2)
    r.claim("a|entra_disable_principal", card="c1", verb="entra_disable_principal", target=SP, request="r",
            service="console", before=True, now=first)
    r.claim("b|entra_disable_principal", card="c2", verb="entra_disable_principal", target=SP, request="r",
            service="console", before=True, now=second)
    assert r.of_request("r", "console", ie._iso(first))["card"] == "c1"
    assert r.of_request("r", "console", ie._iso(second))["card"] == "c2"
    assert r.of_request("r", "bot", ie._iso(first)) is None
    assert r.of_request("r", "console", ie._iso(first + timedelta(milliseconds=1))) is None
    assert r.of_request("q", "console", ie._iso(first)) is None
    with r._locked():
        entries = r._read()
        entries["a|entra_disable_principal"].pop("service")
        r._write(entries)
    assert r.of_request("r", "console", ie._iso(first))["card"] == "c1"


@pytest.mark.parametrize("restart,why", [
    (timedelta(minutes=1), "the receipt of identity for this write says failed, not done"),
    (timedelta(minutes=10), "the receipts of identity for this principal are out of the write's window")])
def test_the_watch_still_opens_its_card_on_a_write_whose_receipt_is_interrupted(tmp_path, restart, why):
    """IR1cn, IR1d: the receipt ``interrupted`` now says its verb and its principal; the watch (entra_receipts)
    still makes a critical card of the write it may account for — a receipt that is not ``done`` never does.
    Its reason: "not done" when identity restarts within the write's window (the receipt ``interrupted`` signed
    at the restart, at most ``BEFORE_S`` after the write), else "out of the write's window" (IR1cn r1, finding
    2) — rather than no receipt at all, before IR1cn."""
    from glorfindel.detection_rules import _row_identity
    from glorfindel.providers.azure import entra_receipts as er
    w = World(tmp_path)
    w.graph.fail = _Crash()
    with pytest.raises(_Crash):
        w.run(w.ask())
    w.new().recover(NOW + restart)
    app = "00000000-0000-0000-0000-0000000000e1"
    row = {"TimeGenerated": (NOW + timedelta(seconds=10)).isoformat(), "ActorAppId": app, "TargetId": SP,
           "ModifiedProperties": json.dumps([{"displayName": "AccountEnabled", "oldValue": "[true]",
                                              "newValue": "[false]"}]),
           "CorrelationId": "c-1", "EventId": f"c-1|{SP}"}
    out, judged = er.judge([row], bound={}, row_identity=_row_identity, now=NOW + restart + timedelta(minutes=4),
                           environ={er.VARIABLE: app, ir.KEY_ENV: watch_key.public_text(IDENTITY.public)},
                           root=w.root)
    assert judged["cards"] == 1 and judged["matched"] == 0
    assert out[0][er.MARK] == why


def test_the_status_is_signed_and_says_the_rate(tmp_path):
    w = World(tmp_path)
    w.run(w.ask())
    doc = w.executor.status(NOW + timedelta(seconds=10), force=True)
    assert not ir.refusal(doc, "status", IDENTITY.public)
    assert doc["rate"]["per_card"] == 1 and doc["rate"]["per_hour"] == 1
    assert doc["rate"]["next"] == ie._iso(NOW + timedelta(hours=1, seconds=10))
    assert doc["pins"]["console"] == CONSOLE.fingerprint and doc["operator"] == OPERATOR.fingerprint
    assert json.loads((ir.receipts_dir(w.root) / ir.STATUS_NAME).read_text()) == doc


def test_old_receipts_whose_request_is_gone_are_swept(tmp_path):
    w = World(tmp_path)
    kept, gone = w.ask(), w.ask(at=NOW + timedelta(seconds=1))
    for rid in (kept, gone):
        w.executor._receipt("console", rid, "refused", code="expired")
        old = time.time() - ie.RECEIPT_KEEP_S - 60
        os.utime(ir.receipt_path("console", rid, w.root), (old, old))
    (iq.request_dir("console", w.root) / f"{gone}.json").unlink()
    w.executor._sweep(time.time())
    assert ir.receipt_path("console", kept, w.root).exists()
    assert not ir.receipt_path("console", gone, w.root).exists()


# ── IR1cq (#1827; Jonathan's option A of 07/12, Q6): a receipt « done » kept 30 days ─────────

def _aged(w, state: str, age_s: float, *, code: str = "", signer=None) -> str:
    """A receipt of ``state`` last written ``age_s`` ago, its request gone (never deposited): its id. ``signer``:
    signed by another key than identity's."""
    rid = os.urandom(16).hex()
    if signer is None:
        w.executor._receipt("console", rid, state, code=code)
    else:
        doc = ir.sign("receipt", {"request": rid, "service": "console", "state": state, "code": code}, signer)
        ir.receipts_dir(w.root).mkdir(parents=True, exist_ok=True)
        ir.receipt_path("console", rid, w.root).write_text(json.dumps(doc))
    then = time.time() - age_s
    os.utime(ir.receipt_path("console", rid, w.root), (then, then))
    return rid


def test_a_done_receipt_is_kept_as_long_as_the_register_keeps_its_verb_the_rest_two_hours(tmp_path):
    """M2535, M2536: past two hours, its request gone, a receipt ``done`` stays — 30 days, the register's own
    ``KEEP_DAYS`` (one constant), not one more; ``refused``, ``failed`` (``interrupted`` among them) and a
    ``received`` left go at two hours, as before IR1cq."""
    w = World(tmp_path)
    assert ie.DONE_KEEP_S == reg.KEEP_DAYS * 24 * 3600 == 30 * 24 * 3600
    three_hours = ie.RECEIPT_KEEP_S + 3600
    done = _aged(w, "done", three_hours)
    almost = _aged(w, "done", ie.DONE_KEEP_S - 3600)
    past = _aged(w, "done", ie.DONE_KEEP_S + 60)
    others = [_aged(w, "refused", three_hours, code="tenant_rate"), _aged(w, "failed", three_hours, code="interrupted"),
              _aged(w, "failed", three_hours, code="write_failed"), _aged(w, "received", three_hours)]
    young = _aged(w, "refused", ie.RECEIPT_KEEP_S - 60, code="tenant_rate")
    w.executor._sweep(time.time())
    left = {rid for rid in (done, almost, past, young, *others) if ir.receipt_path("console", rid, w.root).exists()}
    assert left == {done, almost, young}
    w.executor._sweep(time.time())             # read once per version of its file: the same answer
    assert {rid for rid in (done, almost) if ir.receipt_path("console", rid, w.root).exists()} == {done, almost}


def test_a_done_receipt_identity_did_not_sign_goes_at_two_hours(tmp_path):
    """A receipt saying ``done`` under another key, or unreadable, is not believed: swept at two hours."""
    w = World(tmp_path)
    forged = _aged(w, "done", ie.RECEIPT_KEEP_S + 60, signer=STRANGER)
    broken = os.urandom(16).hex()
    path = ir.receipt_path("console", broken, w.root)
    path.write_text('{"state": "done"')
    then = time.time() - ie.RECEIPT_KEEP_S - 60
    os.utime(path, (then, then))
    w.executor._sweep(time.time())
    assert not ir.receipt_path("console", forged, w.root).exists() and not path.exists()


def test_at_the_highest_rates_the_receipts_kept_stay_under_what_the_watch_reads(tmp_path):
    """M2536: identity's rates bound what its sweep keeps under the 2,000 receipts the watch reads (IR1d:
    past them, every write of identity's a card) — one verb an hour for the whole test tenant, the way back
    included (``PER_HOUR``): at most 721 receipts ``done`` in 30 days; six requests a minute (``RATE_PER_MIN``)
    of the one service that may ask a verb (the console: the bot asks none), each one receipt kept two hours:
    720. Then, past their keep, a month more of both: swept. Counted as the watch counts them, and read."""
    from glorfindel.providers.azure import entra_receipts as er
    assert [s for s in iq.SERVICES if iq.SERVICE_VERBS.get(s)] == ["console"]
    assert er.MAX_RECEIPTS == ir.READ_MAX == 2000
    bound = (reg.PER_HOUR * ie.DONE_KEEP_S // int(reg.HOUR.total_seconds()) + 1
             + iq.RATE_PER_MIN * ie.RECEIPT_KEEP_S // 60)
    assert bound == 1441 < er.MAX_RECEIPTS
    w = World(tmp_path)
    hour = int(reg.HOUR.total_seconds()) // reg.PER_HOUR
    for age in range(30, 2 * ie.DONE_KEEP_S, hour):
        _aged(w, "done", age)
    for age in range(5, 2 * ie.RECEIPT_KEEP_S, 60 // iq.RATE_PER_MIN):
        _aged(w, "refused", age, code="rate_limited")
    w.executor._sweep(time.time())
    names = [p.name for p in ir.receipts_dir(w.root).iterdir()]
    assert len(names) == 720 + 720 <= bound
    believed, refused = er.receipts(IDENTITY.public, w.root)
    assert len(believed) == len(names) and refused == []


def test_the_requests_of_a_service_are_swept_past_the_hour_regular_files_alone(tmp_path):
    directory = iq.request_dir("console", tmp_path)
    directory.mkdir(parents=True)
    old, new = "a" * 32, "b" * 32
    for name in (f"{old}.json", f"{old}.operator.json", f"{new}.json", "notes.json"):
        (directory / name).write_text("{}")
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text("{}")
    (directory / f"{'c' * 32}.json").symlink_to(elsewhere)
    past = time.time() - iq.REQUEST_KEEP_S - 60
    for name in (f"{old}.json", f"{old}.operator.json", "notes.json"):
        os.utime(directory / name, (past, past))
    os.utime(elsewhere, (past, past))
    assert iq.sweep_requests("console", tmp_path) == 2
    assert sorted(p.name for p in directory.iterdir()) == sorted([f"{new}.json", "notes.json", f"{'c' * 32}.json"])
    assert elsewhere.exists()


def test_the_console_sweeps_its_identity_requests_as_it_deposits(tmp_path):
    directory = iq.request_dir("console", tmp_path)
    directory.mkdir(parents=True)
    stale = directory / f"{'d' * 32}.json"
    stale.write_text("{}")
    past = time.time() - iq.REQUEST_KEEP_S - 60
    os.utime(stale, (past, past))
    assert "request" in iq.deposit("console", card_id=CARD, proposal=_proposal(), by={}, root=tmp_path, environ=ON)
    assert not stale.exists()


def _env(tmp_path) -> dict:
    return {iq.FLAG_ENV: "1", it.TEST_TENANT_ENV: TENANT, it.REAL_TENANT_ENV: REAL_TENANT,
            it.SUBSCRIPTION_ENV: TEST_SUB, it.GROUP_ENV: RG, "EREGION_OPERATOR_OBJECT_ID": OPERATOR_OID,
            "EREGION_DIR_TENANT_NEVER_TARGET": "00000000-0000-0000-0000-0000000000d1",
            watch_key.KEY_ENV: watch_key.public_text(WATCH.public),
            aq.KEYS_ENV: f"console={watch_key.public_text(CONSOLE.public)}",
            iop.KEY_ENV: watch_key.public_text(OPERATOR.public)}


def _silent():
    return "silent", "no answer"


def test_it_starts_only_when_everything_is_named_and_the_token_point_silent(tmp_path):
    env = _env(tmp_path)
    assert ie.startup_refusal(env, probe=_silent, store=tmp_path) == ""


@pytest.mark.parametrize("drop,said", [
    (iq.FLAG_ENV, "off"), (it.TEST_TENANT_ENV, "test tenant"), ("EREGION_DIR_TENANT_NEVER_TARGET", "never_target"),
    (watch_key.KEY_ENV, "watch key"), (aq.KEYS_ENV, "console key"), (iop.KEY_ENV, iop.KEY_ENV),
])
def test_a_name_missing_refuses_the_start(tmp_path, drop, said):
    env = _env(tmp_path)
    del env[drop]
    why = ie.startup_refusal(env, probe=_silent, store=tmp_path)
    assert why and said in why


def test_a_regional_setting_a_token_point_in_reach_or_no_card_store_refuse_the_start(tmp_path):
    env = _env(tmp_path)
    assert "MSAL_FORCE_REGION" in ie.startup_refusal({**env, "MSAL_FORCE_REGION": ""}, probe=_silent, store=tmp_path)
    assert "token point" in ie.startup_refusal(env, probe=lambda: ("reachable", "connected"), store=tmp_path)
    assert "token point" in ie.startup_refusal(env, probe=lambda: ("error", "refused"), store=tmp_path)
    assert "card store" in ie.startup_refusal(env, probe=_silent, store=tmp_path / "none")


def test_one_executor_per_home(tmp_path):
    fd = ie.hold(tmp_path)
    try:
        with pytest.raises(ie.SecondExecutor):
            ie.hold(tmp_path)
    finally:
        os.close(fd)
    os.close(ie.hold(tmp_path))


def test_main_refuses_to_start_and_says_why(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(iq.FLAG_ENV, raising=False)
    assert ie.main([str(tmp_path)]) == 1
    assert "identity:" in capsys.readouterr().err


def test_main_exits_when_its_contract_is_passive(tmp_path, monkeypatch, capsys):
    from glorfindel.providers.azure import identity_contract
    monkeypatch.setattr(ie, "startup_refusal", lambda: "")
    monkeypatch.setattr(ie, "hold", lambda: os.open(os.devnull, os.O_RDONLY))

    def passive(signer, root=None):
        raise identity_contract.Passive("a right missing")
    monkeypatch.setattr(ie, "build", passive)
    assert ie.main([str(tmp_path)]) == 1
    assert "passive" in capsys.readouterr().err


def test_the_rate_card_is_a_type_the_console_shows_and_never_a_decision():
    assert ie.HELD_TYPE in escalations._ESCALATION_LABELS
    assert ie.HELD_TYPE in escalations._NOT_DECISIONS


# ── Graph's write, the evidence read again ──────────────────────────────────────────

class _Response:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class _Session:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def _next(self, method, url, kw):
        self.calls.append((method, url, kw))
        return self.answers.pop(0)

    def get(self, url, **kw):
        return self._next("get", url, kw)

    def post(self, url, **kw):
        return self._next("post", url, kw)

    def patch(self, url, **kw):
        return self._next("patch", url, kw)


class _Credential:
    def get_token(self, scope):
        return SimpleNamespace(token="t")


def test_graph_writer_reads_the_principal_and_writes_its_account_enabled():
    s = _Session(_Response(200, {"id": SP, "accountEnabled": True}), _Response(204))
    g = entra_write.GraphWriter(_Credential(), session=s)
    assert g.principal(SP.upper())["accountEnabled"] is True
    g.set_enabled(SP, False)
    (_, url, kw), (method, wurl, wkw) = s.calls
    assert url.endswith(f"/servicePrincipals/{SP}") and kw["params"]["$select"] == entra_write.SELECT
    assert method == "patch" and wurl.endswith(f"/servicePrincipals/{SP}")
    assert wkw["json"] == {"accountEnabled": False} and wkw["allow_redirects"] is False


@pytest.mark.parametrize("status", [200, 302, 403, 500])
def test_graph_writer_says_failed_whatever_is_not_204(status):
    g = entra_write.GraphWriter(_Credential(), session=_Session(_Response(status)))
    with pytest.raises(entra_write.WriteFailed) as e:
        g.set_enabled(SP, True)
    assert e.value.status == status


def test_graph_writer_refuses_what_is_no_object_id_before_any_call():
    s = _Session()
    g = entra_write.GraphWriter(_Credential(), session=s)
    for bad in ("", "x", f"{SP}/owners", "../me"):
        with pytest.raises(Unreadable):
            g.set_enabled(bad, False)
        with pytest.raises(Unreadable):
            g.principal(bad)
    with pytest.raises(TypeError):
        g.set_enabled(SP, "false")
    assert s.calls == []


def test_graph_writer_searches_a_name_its_quotes_doubled():
    s = _Session(_Response(200, {"value": [{"id": SP}]}))
    g = entra_write.GraphWriter(_Credential(), session=s)
    assert g.named("o'brien") == [{"id": SP}]
    assert s.calls[0][2]["params"]["$filter"] == "displayName eq 'o''brien'"
    for bad in ("", "x" * 257, "a\nb"):
        with pytest.raises(Unreadable):
            g.named(bad)


def test_the_evidence_query_names_the_proposals_target_alone():
    target = {"id": SP, "application": APP}
    cid = "00000000-0000-0000-0000-00000000c0c0"
    q = ev.query_for({"correlation_id": cid, "event_id": f"{cid}|{APP}"}, target)
    assert "AuditLogs" in q and cid in q and APP in q
    assert ev.query_for({"correlation_id": cid, "event_id": f"{cid}|{OTHER_SP}"}, target) == ""
    q = ev.query_for({"correlation_id": "", "event_id": f"{SP}|203.0.113.7"}, target)
    assert "AADServicePrincipalSignInLogs" in q and "203.0.113.7" in q
    assert ev.query_for({"event_id": f"{OTHER_SP}|203.0.113.7"}, target) == ""
    assert ev.query_for({"correlation_id": cid, "event_id": cid}, target).count(SP) == 2
    for bad in ({"correlation_id": 'x" or 1==1', "event_id": 'x" or 1==1'}, {"event_id": f"{SP}|not-an-ip"},
                {"correlation_id": cid, "event_id": "other"}, None):
        assert ev.query_for(bad, target) == ""
    assert ev.query_for({"correlation_id": cid, "event_id": cid}, {"id": "x"}) == ""


def _tenant():
    return SimpleNamespace(group_scope=f"/subscriptions/{TEST_SUB}/resourceGroups/{RG}")


def test_the_evidence_reader_reads_the_one_workspace_then_its_line():
    wid = "00000000-0000-0000-0000-00000000aaaa"
    cid = "00000000-0000-0000-0000-00000000c0c0"
    proposal = {"evidence": {"correlation_id": cid, "event_id": f"{cid}|{SP}"}, "target": {"id": SP}}
    s = _Session(_Response(200, {"value": [{"properties": {"customerId": wid}}]}),
                 _Response(200, {"tables": [{"rows": [[cid]]}]}), _Response(200, {"tables": [{"rows": []}]}))
    r = ev.EvidenceReader(_Credential(), _tenant(), session=s)
    assert r.holds(proposal) is True and r.holds(proposal) is False
    assert s.calls[1][1].endswith(f"/v1/workspaces/{wid}/query") and s.calls[1][2]["json"]["timespan"] == "P3D"
    assert len(s.calls) == 3                            # the workspace read once
    assert ev.EvidenceReader(_Credential(), _tenant(), session=_Session()).holds({"evidence": {}}) is False


def test_the_evidence_is_read_over_identitys_own_window_the_one_the_console_bounds_by():
    """M3833 (IR1cq r1, #1827): one constant — the days identity reads the evidence over (its ``timespan``, for the
    verb and for its way back) are the ones the console bounds the way back by (eregion_core/identity_queue.py,
    eregion_console/identity_requests.py ``evidence_until``): 3 days, the timespan unchanged; the margin an hour."""
    cid = "00000000-0000-0000-0000-00000000c0c0"
    s = _Session(_Response(200, {"value": [{"properties": {"customerId": "00000000-0000-0000-0000-00000000aaaa"}}]}),
                 _Response(200, {"tables": [{"rows": []}]}))
    ev.EvidenceReader(_Credential(), _tenant(), session=s).holds(
        {"evidence": {"correlation_id": cid, "event_id": cid}, "target": {"id": SP}})
    assert s.calls[1][2]["json"]["timespan"] == f"P{iq.EVIDENCE_DAYS}D" == "P3D"
    assert ev.EVIDENCE_DAYS == iq.EVIDENCE_DAYS
    assert iq.EVIDENCE_MARGIN_S == iq.EVIDENCE_LEAD_S == 3600


@pytest.mark.parametrize("answer", [_Response(200, {"value": []}), _Response(403),
                                    _Response(200, {"value": [{}, {}]}),
                                    _Response(200, {"value": [{"properties": {"customerId": "x"}}]}),
                                    _Response(200, {"value": [{"properties": {}}], "nextLink": "n"})])
def test_a_workspace_not_read_whole_is_unreadable(answer):
    cid = "00000000-0000-0000-0000-00000000c0c0"
    r = ev.EvidenceReader(_Credential(), _tenant(), session=_Session(answer))
    with pytest.raises(ev.EvidenceUnreadable):
        r.holds({"evidence": {"correlation_id": cid, "event_id": cid}, "target": {"id": SP}})
