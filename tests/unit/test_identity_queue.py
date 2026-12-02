"""IR1cd (#1505; docs/design/reponse-identite.md §3.2, §3.3, §9.5, §9.14): the identity executor's queue — the
console's request, its format, its verification and each refusal, the executor's register of nonces, the
switch (off by default), the bot refused; the watch's proposal on an identity card, and its check.

The keys come from fixed seeds, or are drawn in tmp (tests/unit/conftest.py): never a real key. A throwaway
HOME, no Azure, no Graph, no network, no model. Every id is a placeholder. Mutants M9154–M9165
(scripts/mutants/IR1cd.py) are measured here and in test_identity_queue_watch.py.
"""
from __future__ import annotations

import json
import stat
from datetime import datetime, timedelta, timezone

import pytest

import eregion_core.action_queue as aq
import eregion_core.identity_queue as iq
import eregion_core.watch_key as watch_key

CONSOLE = watch_key.Signer(bytes(range(40, 72)))     # the console's key, a fixed seed
BOT = watch_key.Signer(bytes(range(80, 112)))        # the bot's
WATCH = watch_key.Signer(bytes(range(32)))           # the watch's (SEC19)
STRANGER = watch_key.Signer(bytes(range(120, 152)))
PINS = {"console": CONSOLE.public, "bot": BOT.public}
NOW = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc)
ON = {iq.FLAG_ENV: "1"}
SP = "00000000-0000-0000-0000-0000000000c2"          # the target's service principal
APP = "00000000-0000-0000-0000-0000000000c1"
APP_ID = "00000000-0000-0000-0000-0000000000c9"
CARD = "card-1"


def _plan(**item) -> dict:
    """A plan of the test tenant as IR1ca writes it: the principal's disabling, the executor's, heavy; then the
    credential's removal, a human's."""
    disable = {"n": 1, "verb": "entra_disable_principal", "by": "executor", "weight": "heavy",
               "target": {"type": "servicePrincipal", "id": SP, "name": "app-target", "application": APP,
                          "app_id": APP_ID}}
    disable.update(item)
    remove = {"n": 2, "verb": "entra_remove_credential", "by": "human", "weight": "heavy",
              "target": {"type": "application", "id": APP, "name": "app-target"}}
    return {"tenant": "dir_tenant", "correlation_id": "c-1", "event_id": f"c-1|{APP}", "items": [disable, remove]}


def _proposal(plan=None, card=CARD, signer=WATCH) -> dict:
    plan = plan or _plan()
    return iq.sign_proposal(iq.proposal_fields(card, plan, plan["items"][0]), signer, NOW)


# The watch's counter moves at each signature: one proposal, signed once, for the card and its requests.
PROPOSAL = _proposal()


def _card(*proposals, **kw) -> dict:
    card = {"id": CARD, "status": "pending", "escalation_type": "identity_change",
            iq.CARD_FIELD: list(proposals) or [PROPOSAL]}
    card.update(kw)
    return card


def _request(signer=CONSOLE, service="console", verb="entra_disable_principal", now=NOW, proposal=None,
             target=SP, tenant="dir_tenant", **kw) -> dict:
    digest = aq.digest(proposal if proposal is not None else PROPOSAL)
    return iq.new_request(signer, service=service, verb=verb, tenant=tenant, target=target, card=(CARD, digest),
                          now=now, by={"via": "console-token", "session": "0a1b2c3d"}, **kw)


def _resign(doc: dict, signer=CONSOLE, domain=iq.DOMAIN_REQUEST) -> dict:
    out = {k: v for k, v in doc.items() if k != "sig"}
    out["key"] = signer.fingerprint
    out["sig"] = signer.sign(domain, out)
    return out


def _name_of(data) -> str:
    """The name its file would bear: its own id — or "" for what is no request."""
    try:
        doc = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return ""
    return str(doc.get("id")) if isinstance(doc, dict) else ""


def _verify(doc, service="console", now=NOW, pins=PINS, seen=None, rate=None, environ=ON, name=None):
    data = doc if isinstance(doc, (bytes, str)) else json.dumps(doc).encode()
    return iq.verify(data, name=_name_of(data) if name is None else name, service=service, pins=pins, now=now,
                     seen=seen if seen is not None else aq.MemorySeen(),
                     rate=rate if rate is not None else iq.rate(), environ=environ)


def _code(doc, **kw) -> str:
    with pytest.raises(iq.Refused) as e:
        _verify(doc, **kw)
    return e.value.code


# ── The request ─────────────────────────────────────────────────────────────────────

def test_a_request_signed_by_the_console_is_taken():
    req = _verify(_request())
    assert (req.service, req.verb, req.tenant, req.target, req.card_id) == \
        ("console", "entra_disable_principal", "dir_tenant", SP, CARD)
    assert req.proposal == aq.digest(PROPOSAL) and req.key == CONSOLE.fingerprint
    assert req.expires_at - req.issued_at == timedelta(seconds=iq.MAX_LIFETIME_S)


def test_a_request_carries_exactly_its_fields_and_lives_fifteen_minutes():
    doc = _request()
    assert tuple(doc) == iq.REQUEST_FIELDS
    assert iq.MAX_LIFETIME_S == 900 and len(json.dumps(doc).encode()) < iq.MAX_BYTES


def test_its_domain_is_its_own():
    """Never an action's request, a restore's, the operator's approval, nor the watch's."""
    assert iq.DOMAIN_REQUEST == "eregion.identity-request/1"
    assert iq.DOMAIN_REQUEST not in (aq.DOMAIN_REQUEST, aq.DOMAIN_QUEUE, "eregion.restore-request/1",
                                     "eregion.identity-operator/1")
    doc = _request()
    assert not watch_key.holds(CONSOLE.public, aq.DOMAIN_REQUEST, doc)
    assert _code(_resign(doc, domain=aq.DOMAIN_REQUEST)) == "bad_signature"


@pytest.mark.parametrize("change, reason", [
    (lambda d: d.update(extra=1), "a field it never holds"),
    (lambda d: d.pop("verb"), "lacks verb"),
    (lambda d: d.update(v=2), "not version"),
    (lambda d: d.update(kind="restore_request"), "not an identity request"),
    (lambda d: d.update(id="xyz"), "128 bits"),
    (lambda d: d.update(target=7), "target is not a string"),
    (lambda d: d.update(card=None), "goes through its card"),
    (lambda d: d.update(card={"id": "", "proposal": "sha256:" + "0" * 64}), "goes through its card"),
    (lambda d: d.update(card={"id": CARD, "proposal": "md5:00"}), "sha256"),
    (lambda d: d.update(by={"via": "x"}), "by is not exactly"),
    (lambda d: d.update(issued_at="yesterday"), "ISO time"),
    (lambda d: d.update(expires_at=d["issued_at"]), "not after"),
])
def test_a_request_out_of_its_form_is_malformed(change, reason):
    doc = _request()
    change(doc)
    with pytest.raises(iq.Refused) as e:
        _verify(_resign(doc))
    assert e.value.code == "malformed" and reason in e.value.reason


def test_a_request_that_is_not_json_or_too_large_is_malformed():
    assert _code(b"\xff") == "malformed"
    assert _code(b"[]") == "malformed"
    assert _code(b"{" + b" " * iq.MAX_BYTES + b"}") == "malformed"


def test_a_tenant_or_a_target_that_is_no_identifier_is_refused():
    assert _code(_request(target="not-a-guid")) == "malformed"
    assert _code(_request(tenant="Dir Tenant")) == "malformed"
    assert _code(_request(target="0000000é-0000-0000-0000-0000000000c2")) == "not_ascii"


def test_the_signature_steps_refuse_each_hand_that_is_not_the_console():
    assert _code({k: v for k, v in _request().items() if k != "sig"}) == "unsigned"
    assert _code(_request(), pins={"bot": BOT.public}) == "no_key_pinned"
    assert _code(_request(signer=STRANGER)) == "unknown_key"
    assert _code(_request(signer=BOT)) == "wrong_service"
    doc = _request()
    doc["target"] = "00000000-0000-0000-0000-0000000000c3"
    assert _code(doc) == "bad_signature"
    assert _code(_resign(dict(_request(), service="bot"))) == "wrong_service"
    for code in ("unsigned", "unknown_key", "bad_signature", "wrong_service"):
        assert iq.Refused(code).critical


def test_the_time_of_a_request():
    assert _code(_request(now=NOW + timedelta(seconds=iq.SKEW_S + 5))) == "not_yet_valid"
    assert _code(_request(lifetime_s=iq.MAX_LIFETIME_S + 1)) == "too_long"
    assert _code(_request(), now=NOW + timedelta(seconds=iq.MAX_LIFETIME_S)) == "expired"
    # the operator has time for his gesture: fourteen minutes later, still taken
    assert _verify(_request(), now=NOW + timedelta(minutes=14)).verb == "entra_disable_principal"


def test_a_request_is_taken_once():
    seen = aq.MemorySeen()
    doc = _request()
    _verify(doc, seen=seen)
    with pytest.raises(iq.Refused) as e:
        _verify(doc, seen=seen)
    assert e.value.code == "replayed" and e.value.critical


def test_its_nonce_is_claimed_in_the_executors_register_under_its_own_name(tmp_path):
    """``request:<id>`` beside the operator's ``operator:<nonce>`` (IR1ch): one register, never mixed."""
    doc = _request()
    _verify(doc, seen=iq.seen_file())
    path = iq.executor_dir() / "seen.json"
    assert path.parent == tmp_path / "identity-executor"
    assert list(json.loads(path.read_text())) == [f"request:{doc['id']}"]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert _code(doc, seen=iq.seen_file()) == "replayed"


def test_a_request_filed_under_another_name_than_its_id_is_refused_its_nonce_left_free():
    """Review 1, Codex: its approval and its receipt go by its file's name — one id for every piece."""
    doc = _request()
    seen, rate = aq.MemorySeen(), iq.rate()
    with pytest.raises(iq.Refused) as e:
        _verify(doc, name="ab" * 16, seen=seen, rate=rate)
    assert e.value.code == "malformed" and "its name is not its nonce" in e.value.reason
    assert _verify(doc, seen=seen, rate=rate).id == doc["id"]      # nothing claimed nor counted before


def test_a_register_that_cannot_be_kept_refuses():
    class Broken:
        def claim(self, nonce, until, now):
            raise OSError("disk full")
    assert _code(_request(), seen=Broken()) == "seen_store_unavailable"


def test_the_rate_of_the_console_is_bounded():
    rate = iq.rate()
    for _ in range(iq.RATE_PER_MIN):
        _verify(_request(), rate=rate)
    assert _code(_request(), rate=rate) == "rate_limited"


def test_a_verb_out_of_the_closed_list_is_refused():
    assert _code(_request(verb="isolate_vm")) == "unknown_verb"
    assert _code(_request(verb="entra_delete_application")) == "unknown_verb"
    assert set(iq.VERBS).isdisjoint(aq.VERBS)


# ── The switch (Q9.5) ────────────────────────────────────────────────────────────────

def test_the_switch_is_off_by_default_and_only_one_turns_it_on():
    assert not iq.enabled({})
    assert not iq.enabled({iq.FLAG_ENV: "true"}) and not iq.enabled({iq.FLAG_ENV: " 1"})
    assert not iq.enabled({aq.FLAG_ENV: "1", "EREGION_RESTORE_QUEUE": "1"})     # the other queues turn on nothing
    assert iq.enabled(ON) and iq.FLAG_ENV == "EREGION_IDENTITY_QUEUE"


def test_the_switch_off_takes_no_request_however_well_signed():
    with pytest.raises(iq.Refused) as e:
        _verify(_request(), environ={})
    assert e.value.code == "queue_off" and iq.FLAG_ENV in e.value.reason
    assert _code(_request(), environ={aq.FLAG_ENV: "1"}) == "queue_off"


def test_the_switch_off_deposits_nothing(tmp_path):
    out = iq.deposit("console", card_id=CARD, proposal=_proposal(), by={"via": "console-token"}, root=tmp_path,
                     environ={})
    assert iq.FLAG_ENV in out["error"] and not iq.request_dir("console", tmp_path).exists()


# ── The bot: it shows, it never asks (decision Q5 of 05/11) ─────────────────────────────

def test_the_bot_may_ask_no_identity_verb():
    assert iq.SERVICE_VERBS["bot"] == frozenset() and iq.SERVICE_VERBS["console"] == frozenset(iq.VERBS)
    for verb in iq.VERBS:
        with pytest.raises(iq.Refused) as e:
            _verify(_request(signer=BOT, service="bot", verb=verb), service="bot")
        assert e.value.code == "verb_not_allowed" and e.value.critical


def test_the_bot_deposits_no_identity_request(tmp_path):
    out = iq.deposit("bot", card_id=CARD, proposal=_proposal(), by={"via": "discord"}, root=tmp_path, environ=ON)
    assert "bot may ask no identity verb" in out["error"]
    assert not iq.request_dir("bot", tmp_path).exists()


# ── The console's side ───────────────────────────────────────────────────────────────

def test_the_console_deposits_a_request_the_executor_takes(tmp_path):
    proposal = _proposal()
    out = iq.deposit("console", card_id=CARD, proposal=proposal, by={"via": "console-token", "session": "s"},
                     root=tmp_path, environ=ON)
    rid = out["request"]
    path = iq.request_dir("console", tmp_path) / f"{rid}.json"
    assert path == tmp_path / "console" / "identity" / f"{rid}.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    pins = {"console": aq.load_service_key("console").public}
    req = _verify(path.read_bytes(), pins=pins, now=datetime.now(timezone.utc))
    assert (req.verb, req.target, req.tenant, req.proposal) == \
        ("entra_disable_principal", SP, "dir_tenant", aq.digest(proposal))
    assert iq.own_request("console", rid, tmp_path)["id"] == rid


def test_the_console_asks_the_way_back_on_the_same_proposal_and_nothing_else(tmp_path):
    back = iq.deposit("console", card_id=CARD, proposal=_proposal(), by={}, verb="entra_enable_principal",
                      root=tmp_path, environ=ON)
    assert "request" in back
    other = iq.deposit("console", card_id=CARD, proposal=_proposal(), by={}, verb="entra_revoke_sessions",
                       root=tmp_path, environ=ON)
    assert "carries no" in other["error"]


def test_waiting_names_the_requests_alone_never_an_operators_approval(tmp_path):
    rid = iq.deposit("console", card_id=CARD, proposal=_proposal(), by={}, root=tmp_path, environ=ON)["request"]
    directory = iq.request_dir("console", tmp_path)
    (directory / f"{rid}.operator.json").write_text("{}")
    (directory / ".tmp-write").write_text("")
    assert iq.waiting("console", tmp_path) == [rid]
    assert iq.withdraw("console", rid, tmp_path) and not iq.withdraw("console", rid, tmp_path)
    assert iq.waiting("console", tmp_path) == [] and iq.own_request("console", rid, tmp_path) is None


def _filed(directory, n: int) -> str:
    rid = f"{n:032x}"
    (directory / f"{rid}.json").write_text("{}")
    return rid


def test_waiting_names_regular_files_alone_never_a_link_nor_a_directory(tmp_path):
    """Review 1, Codex: a directory or a link under a request's name is never one."""
    directory = iq.request_dir("console", tmp_path)
    directory.mkdir(parents=True)
    good = _filed(directory, 1)
    (directory / f"{2:032x}.json").mkdir()
    (directory / f"{3:032x}.json").symlink_to(directory / f"{good}.json")
    assert iq.waiting("console", tmp_path) == [good]


def test_waiting_passes_over_a_request_past_its_longest_life(tmp_path):
    import os
    import time
    directory = iq.request_dir("console", tmp_path)
    directory.mkdir(parents=True)
    old, young = _filed(directory, 1), _filed(directory, 2)
    now = time.time()
    os.utime(directory / f"{old}.json", (now - iq.MAX_LIFETIME_S - iq.SKEW_S - 60,) * 2)
    assert iq.waiting("console", tmp_path, now=now) == [young]


def test_requests_that_stay_never_hide_the_next_ones(tmp_path):
    """Review 1, Codex: a full batch of requests waiting for the gesture — the reader goes on after the last id it
    got, in their order, and comes round again."""
    directory = iq.request_dir("console", tmp_path)
    directory.mkdir(parents=True)
    ids = sorted(_filed(directory, n) for n in range(1, 71))
    first = iq.waiting("console", tmp_path, limit=64)
    assert first == ids[:64]
    rest = iq.waiting("console", tmp_path, limit=64, after=first[-1])
    assert rest == ids[64:]
    assert iq.waiting("console", tmp_path, limit=64, after=rest[-1]) == []
    assert iq.waiting("console", tmp_path, limit=64) == first


# ── The watch's proposal on an identity card ───────────────────────────────────────────

def test_the_watch_proposes_the_plans_verb_with_its_weight_target_tenant_and_evidence():
    p = _proposal()
    assert tuple(sorted(p)) == tuple(sorted(iq.PROPOSAL_FIELDS))
    assert (p["kind"], p["plane"], p["card"], p["item"], p["verb"], p["weight"], p["tenant"]) == \
        ("proposal", "identity", CARD, 1, "entra_disable_principal", "heavy", "dir_tenant")
    assert p["target"] == {"type": "servicePrincipal", "id": SP, "application": APP, "app_id": APP_ID,
                           "name": "app-target"}
    assert p["evidence"] == {"correlation_id": "c-1", "event_id": f"c-1|{APP}"}
    assert aq.watch_refusal(p, "proposal", WATCH.public) == ""
    assert not watch_key.holds(WATCH.public, watch_key.DOMAIN_BEAT, p)


def test_a_light_verb_is_proposed_light():
    assert _proposal(_plan(verb="entra_enable_principal", weight="light"))["weight"] == "light"


@pytest.mark.parametrize("plan", [
    dict(_plan(), tenant=""),                                    # the watch's own tenant: no executor takes it
    dict(_plan(), tenant="celebrimbor"),
    _plan(by="human"),                                           # a human's step
    _plan(verb="isolate_vm"),
    _plan(weight=""),                                            # a weight not said
    _plan(target={"type": "servicePrincipal", "id": "", "application": APP, "app_id": APP_ID}),
    _plan(target={"type": "servicePrincipal", "id": SP, "application": "not-read", "app_id": APP_ID}),
])
def test_no_proposal_for_what_the_executor_may_not_do(plan):
    assert iq.proposal_fields(CARD, plan, plan["items"][0]) is None


def test_a_human_step_of_the_plan_is_never_proposed():
    plan = _plan()
    assert iq.proposal_fields(CARD, plan, plan["items"][1]) is None


def _req(**kw) -> iq.Request:
    return _verify(_request(**kw))


def _refusal(card, request, **kw) -> str:
    with pytest.raises(iq.Refused) as e:
        iq.proposal_refusal(card, request, watch_public=WATCH.public, **kw)
    return e.value.code


def test_a_request_bound_to_its_cards_proposal_holds():
    req = _req()
    assert iq.proposal_refusal(_card(), req, watch_public=WATCH.public)["verb"] == "entra_disable_principal"
    assert iq.proposal_refusal(_card(), _req(verb="entra_enable_principal"), watch_public=WATCH.public,
                               consumed={iq.consumed_key(req)})


def test_the_way_back_waits_for_the_verb_it_undoes():
    """Review 1: the way back is light — one click, no operator's key. Before its verb ran on this proposal, it
    would enable a principal disabled by hand or by another card, or burn the real way back."""
    back = _req(verb="entra_enable_principal")
    with pytest.raises(iq.Refused) as e:
        iq.proposal_refusal(_card(), back, watch_public=WATCH.public)
    assert e.value.code == "nothing_to_undo"
    other = iq.consumed_key(_req(proposal=_proposal()))      # the verb ran, but on another proposal
    assert _refusal(_card(), back, consumed={other}) == "nothing_to_undo"


def test_a_card_that_no_longer_waits_or_is_another():
    assert _refusal(_card(status="resolved"), _req()) == "card_not_pending"
    assert _refusal(_card(id="card-2"), _req()) == "card_not_pending"
    assert _refusal(_card(escalation_type="mode_hold"), _req()) == "proposal_missing"
    assert _refusal(dict(_card(), **{iq.CARD_FIELD: []}), _req()) == "proposal_missing"


def test_a_request_naming_another_proposal_than_the_cards_is_refused():
    other = _proposal(_plan(verb="entra_enable_principal", weight="light"))
    assert _refusal(_card(other), _req()) == "proposal_mismatch"
    # the same verb and target, signed again (another counter): still another proposal than the one named
    again = _proposal()
    assert again != PROPOSAL and _refusal(_card(again), _req()) == "proposal_mismatch"


def test_a_proposal_not_the_watchs_is_refused():
    forged = _proposal(signer=STRANGER)
    assert _refusal(_card(forged), _req(proposal=forged)) == "proposal_mismatch"
    vm_like = aq.sign_watch("proposal", {k: v for k, v in _proposal().items() if k != "plane"}, WATCH)
    assert _refusal(_card(vm_like), _req(proposal=vm_like)) == "proposal_mismatch"


def test_a_proposal_signed_for_another_card_is_refused():
    elsewhere = _proposal(card="card-2")
    assert _refusal(_card(elsewhere), _req(proposal=elsewhere)) == "proposal_mismatch"


def test_a_verb_the_card_does_not_propose_is_refused():
    assert _refusal(_card(), _req(verb="entra_revoke_sessions")) == "proposal_mismatch"
    assert _refusal(_card(), _req(verb="entra_disable_user")) == "proposal_mismatch"


def test_another_target_or_tenant_than_the_proposals_is_refused():
    assert _refusal(_card(), _req(target="00000000-0000-0000-0000-0000000000c3")) == "proposal_mismatch"
    assert _refusal(_card(), _req(tenant="other_tenant")) == "proposal_mismatch"


def test_a_proposal_runs_each_verb_once():
    req = _req()
    assert _refusal(_card(), req, consumed={iq.consumed_key(req)}) == "proposal_consumed"
    back = _req(verb="entra_enable_principal")
    assert iq.proposal_refusal(_card(), back, watch_public=WATCH.public, consumed={iq.consumed_key(req)})
    # a second way back, another nonce, the first one recorded: refused
    again = _req(verb="entra_enable_principal")
    assert again.id != back.id
    assert _refusal(_card(), again, consumed={iq.consumed_key(req), iq.consumed_key(back)}) == "proposal_consumed"
    # the way back's key is its own: recorded alone, it never stands for the verb it undoes
    assert iq.consumed_key(back) != iq.consumed_key(req)
    assert iq.proposal_refusal(_card(), _req(), watch_public=WATCH.public, consumed={iq.consumed_key(back)})


# ── Two planes, one domain: neither proposal reads as the other's ──────────────────────

VM = "/subscriptions/00000000-0000-0000-0000-00000000aaaa/resourceGroups/rg-test/providers/Microsoft.Compute/virtualMachines/vm-test"


def test_an_identity_proposal_never_binds_a_request_of_the_action_queue():
    """Review 1, Codex: a real identity proposal, put where a VM's card holds its own, through the action queue's
    own check."""
    vm_card = {"id": CARD, "status": "pending", "action": "isolate_vm", "resource_id": VM,
               "escalation_type": "mode_hold", "proposal": PROPOSAL}
    doc = aq.new_request(CONSOLE, service="console", verb="isolate_vm", resource_id=VM, now=NOW,
                         card=(CARD, aq.digest(PROPOSAL)), by={"via": "console-token"})
    request = aq.verify_request(json.dumps(doc).encode(), service="console", pins=PINS, now=NOW,
                                seen=aq.MemorySeen(), rate=aq.Rate())
    with pytest.raises(aq.Refused) as e:
        aq.proposal_refusal(vm_card, request, watch_public=WATCH.public)
    assert e.value.code == "proposal_mismatch"


def test_a_proposal_of_the_action_queue_never_binds_an_identity_request():
    vm_card = {"id": CARD, "status": "pending", "action": "isolate_vm", "resource_id": VM,
               "escalation_type": "mode_hold"}
    vm_proposal = aq.sign_proposal(vm_card, WATCH, NOW)
    assert aq.watch_refusal(vm_proposal, "proposal", WATCH.public) == ""
    assert _refusal(_card(vm_proposal), _req(proposal=vm_proposal)) == "proposal_mismatch"


def test_an_identity_proposal_of_another_plane_is_refused_though_the_watch_signed_it():
    """`plane` checked on its own: every other field an identity proposal's, signed by the watch's key."""
    other_plane = aq.sign_watch("proposal", {k: v for k, v in dict(PROPOSAL, plane="vm").items()}, WATCH)
    assert aq.watch_refusal(other_plane, "proposal", WATCH.public) == ""
    assert set(other_plane) == set(iq.PROPOSAL_FIELDS)
    assert _refusal(_card(other_plane), _req(proposal=other_plane)) == "proposal_mismatch"


def test_the_executors_codes_are_one_closed_list():
    for code in ("not_enrolled", "zone", "never_target", "operator_gesture_missing", "evidence_mismatch",
                 "nothing_to_do", "beyond_contract", "queue_off"):
        assert iq.REFUSALS[code]
    assert iq.Refused("never_target").critical and iq.Refused("evidence_mismatch").critical
    assert not iq.Refused("operator_gesture_missing").critical
    with pytest.raises(ValueError):
        iq.Refused("restore_busy")
