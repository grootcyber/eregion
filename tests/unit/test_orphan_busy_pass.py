"""ISO31 (#1745): the orphan sweep after ISO29 — a pass that skips a rule keeps it to be said again, a card
the watch takes off itself never says « Said again », a card id of another shape never takes the pass down.

1. A rule said, its card gone from the escalation store (ISO29): the pass that would say it again skips it,
   a write in progress on the VM it cuts (`busy`, non_disruptive or full_auto). The pass after it still says it
   again — « Said again » — and still names the VM that left it unproven: once.
2. The watch takes the rule off itself on that pass: its card, written and closed at once, says « Glorfindel
   removed it », never « Said again ».
3. orphan_alerts.json holds a card id that is a list or an object (a hand edit, another version): held as
   said, as ISO29 reads an id that does not read — no new card, never the pass down for the other rules, the
   log says it once.

Read from what the sweep leaves: the store's cards, orphan_alerts.json, the log — never a marker of the code
(A0). On the in-memory Azure (fake_azure.py): no Azure call.
"""
from __future__ import annotations

import contextlib
import json
import logging
from types import SimpleNamespace

import pytest

from glorfindel import actions, escalations, orphan_alerts, orphans

from .fake_azure import key, nic_id, open_flows, vm_id
from .test_orphan_sweep import (WEB, _cut_new_vm, _delete, _designed, _glorfindel_rules, _new_vm_at,
                                _orphan_cards, _watch_pass, _world, _world_view)

AGAIN = " Said again: the escalation store no longer holds its card (ISO29)."
APP = vm_id("rg-app2", "app")


@pytest.fixture(autouse=True)
def _fresh_once(monkeypatch):
    """What the log said once, forgotten between tests (the watch's process keeps it)."""
    monkeypatch.setattr(orphans, "_UNREAD_SAID", set())
    monkeypatch.setattr(orphan_alerts, "_ODD_SAID", set())


def _alerts() -> dict:
    return json.loads(orphans._alerts_path().read_text())


def _busy_pass(monkeypatch, c, mode="non_disruptive"):
    """The sweep alone in `mode`, a write in progress on every VM it would lock (`_LOCK_WAIT_S`): the lock
    times out, the rule is skipped for the next pass."""
    @contextlib.contextmanager
    def held(vm, timeout=None):
        raise TimeoutError(f"lock of {vm}")
        yield
    with monkeypatch.context() as m:
        m.setattr(actions, "_vm_lock", held)
        return orphans.sweep_orphan_rules(c, SimpleNamespace(resolve=lambda name: mode))


# ── 1. the busy pass keeps the rule to be said again ─────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["non_disruptive", "full_auto"])
def test_a_rule_skipped_busy_is_still_said_again_at_the_next_pass(monkeypatch, mode):
    """batch cut, said in human_only; the store emptied. The next pass, in `mode`, would take the rule off:
    a write in progress on batch, skipped. The pass after it, in human_only, says it again — « Said again »
    —, once. Nothing written to Azure."""
    f, c, batch = _cut_new_vm(monkeypatch)
    before = _glorfindel_rules(f)
    _watch_pass(c, "human_only")
    (first,) = _orphan_cards()
    escalations._STORE.write_text("")
    _busy_pass(monkeypatch, c, mode)
    assert not _orphan_cards() and _glorfindel_rules(f) == before            # skipped: nothing said, nothing written
    _watch_pass(c, "human_only")
    (card,) = _orphan_cards()
    assert card["reason"] == first["reason"] + AGAIN, card["reason"]
    for _ in range(2):
        _watch_pass(c, "human_only")
    assert [(e["id"], e["occurrences"]) for e in _orphan_cards()] == [(card["id"], card["occurrences"])]
    assert {v for k, v in _alerts().items() if k != "_said"} == {card["id"]}
    assert _glorfindel_rules(f) == before


def _passed_unproven(monkeypatch):
    """batch cut by web's rule, its card said in human_only; the store emptied. Then batch's NIC moves to
    another address and api gets .4 — but batch's NIC does not read (throttled): nothing proves batch left
    the address, it stays named (U1O, `kept`). The rule is removable: api cut, the listing whole."""
    f, c, batch = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    (first,) = _orphan_cards()
    escalations._STORE.write_text("")
    f.nics[key(nic_id("rg-new", "batch-nic"))]["ips"] = ["10.0.0.9"]
    subnet = f.nics[key(nic_id("rg-new", "batch-nic"))]["subnet"]
    api = _new_vm_at(f, subnet, "10.0.0.4", rg="rg-app1", name="api")
    monkeypatch.setattr(c, "nic_left_addresses", lambda nic, ips, vm="": False, raising=False)
    return f, c, api


def test_a_rule_skipped_busy_still_names_the_vm_it_cut_unproven_gone(monkeypatch):
    """The card gone from the store, the address passed to api, batch unproven gone. The pass that would
    free api alone skips it (busy). The pass after it, in human_only, says the rule again for api, still
    naming batch — « not read since » —, and « Said again »; the passes after add nothing."""
    f, c, api = _passed_unproven(monkeypatch)
    before = _glorfindel_rules(f)
    _busy_pass(monkeypatch, c)
    assert not _orphan_cards() and _glorfindel_rules(f) == before
    _watch_pass(c, "human_only")
    (card,) = _orphan_cards()
    assert key(card["resource_id"]) == key(api), card
    assert "It also cut batch (NIC batch-nic): not read since." in card["reason"], card["reason"]
    assert card["reason"].endswith(AGAIN), card["reason"]
    for _ in range(2):
        _watch_pass(c, "human_only")
    assert [(e["id"], e["occurrences"]) for e in _orphan_cards()] == [(card["id"], card["occurrences"])]
    assert _glorfindel_rules(f) == before


def test_without_a_busy_pass_the_vm_unproven_gone_is_named_at_once(monkeypatch):
    """The same world without the busy pass: the rule said again at once for api, batch named — what the
    busy pass only puts off."""
    f, c, api = _passed_unproven(monkeypatch)
    _watch_pass(c, "human_only")
    (card,) = _orphan_cards()
    assert "It also cut batch (NIC batch-nic): not read since." in card["reason"], card["reason"]
    assert card["reason"].endswith(AGAIN), card["reason"]


# ── 2. a card the watch closes itself never says « Said again » ─────────────────────────────────

@pytest.mark.parametrize("mode", ["non_disruptive", "full_auto"])
def test_a_rule_the_watch_takes_off_is_never_said_again(monkeypatch, mode):
    """batch cut, said in human_only; the store emptied. The next pass, in `mode`, takes the rule off: its
    card, written and closed at once, says the watch removed it — never « Said again »."""
    f, c, batch = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    escalations._STORE.write_text("")
    _watch_pass(c, mode)
    assert open_flows(_world_view(f), batch) == _designed(f, batch)
    cards = _orphan_cards()
    assert cards and all(e["status"] == "resolved" for e in cards)
    for card in cards:
        assert card["reason"].endswith(" Glorfindel removed it."), card["reason"]
        assert "Said again" not in card["reason"], card["reason"]


# ── 3. a card id of another shape: held, the pass goes on ───────────────────────────────────────

def _two_cut(monkeypatch):
    """web and app isolated; web deleted with its state lost, batch gets .4: said in human_only."""
    f, c, subnet = _world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert c.isolate_vm(APP)["status"] == "isolated"
    _delete(f, WEB)
    batch = _new_vm_at(f, subnet, "10.0.0.4")
    _watch_pass(c, "human_only")
    first = _orphan_cards()
    assert first and all(key(e["resource_id"]) == key(batch) for e in first)
    return f, c, subnet, batch, first


@pytest.mark.parametrize("value", [["card-1"], {"id": "card-1"}])
def test_a_card_id_of_another_shape_never_takes_the_pass_down(monkeypatch, caplog, value):
    """orphan_alerts.json: batch's card id turned into a list (or an object), its card left in the store.
    app deleted next, api gets .5: the pass goes on — api is said; batch makes no new card, at that pass nor
    the next; the log says it once, the pass never fails."""
    f, c, subnet, batch, first = _two_cut(monkeypatch)
    path = orphans._alerts_path()
    path.write_text(json.dumps({k: (v if k == "_said" else value) for k, v in _alerts().items()}))
    _delete(f, APP)
    api = _new_vm_at(f, subnet, "10.0.0.5", rg="rg-app2", name="api")
    with caplog.at_level(logging.WARNING, logger="glorfindel.orphans"):
        for _ in range(3):
            _watch_pass(c, "human_only")
    msgs = [r.getMessage() for r in caplog.records if r.name.startswith("glorfindel.orphans")]
    assert not [m for m in msgs if "pass failed" in m], msgs
    assert len([m for m in msgs if "does not read as a card id" in m]) == 1, msgs
    assert [e for e in _orphan_cards() if key(e["resource_id"]) == key(api)], _orphan_cards()
    on_batch = [e for e in _orphan_cards() if key(e["resource_id"]) == key(batch)]
    assert [(e["id"], e["occurrences"]) for e in on_batch] == [(e["id"], e["occurrences"]) for e in first]
    assert value in _alerts().values()                     # held as it stands, never rewritten


@pytest.mark.parametrize("value", [["card-1"], {"id": "card-1"}])
def test_a_card_id_of_another_shape_is_held_once_the_store_is_emptied(monkeypatch, value):
    """The same id of another shape, the store emptied: held — never said again on a doubt (ISO29's
    reading), at any pass."""
    f, c, subnet, batch, first = _two_cut(monkeypatch)
    path = orphans._alerts_path()
    path.write_text(json.dumps({k: (v if k == "_said" else value) for k, v in _alerts().items()}))
    escalations._STORE.write_text("")
    for _ in range(2):
        _watch_pass(c, "human_only")
    assert not _orphan_cards()
    assert value in _alerts().values()


@pytest.mark.parametrize("status", ["pending", "resolved"])
def test_a_card_without_an_id_in_the_store_never_takes_the_pass_down(monkeypatch, caplog, status):
    """The escalation store holds a card with no id (a hand edit): never the card of a rule — batch, cut,
    is said, the pass never fails; the passes after add nothing. Resolved, it took the pass down; pending,
    the sweep closed it by mistake: it stays as it is."""
    f, c, batch = _cut_new_vm(monkeypatch)
    escalations._STORE.write_text(json.dumps({"status": status, "escalation_type": "orphan_rule",
                                              "resource_id": APP, "reason": "by hand"}) + "\n")
    with caplog.at_level(logging.WARNING, logger="glorfindel.orphans"):
        _watch_pass(c, "human_only")
        (card,) = [e for e in _orphan_cards() if e.get("id")]
        assert key(card["resource_id"]) == key(batch), card
        for _ in range(2):
            _watch_pass(c, "human_only")
    assert not [r.getMessage() for r in caplog.records if "pass failed" in r.getMessage()]
    assert [(e["id"], e["occurrences"]) for e in _orphan_cards() if e.get("id")] == [
        (card["id"], card["occurrences"])]
    by_hand = [e for e in escalations.all_escalations() if not e.get("id")]
    assert [e["status"] for e in by_hand] == [status], by_hand          # never closed by the sweep

