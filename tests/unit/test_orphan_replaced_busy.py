"""ISO32 (#1746): a rule whose card is to be replaced (U1O, I5Q), that the pass skips — a write in progress on
the VM it would free (`busy`) — is left as it stood at the start of the pass: its card stays open while no other
card of the pass takes its place, what it said the rule cut is kept, the rule is said at the next pass.

1. batch cut, its card said in human_only. The address passes to api; batch's NIC does not prove it left it
   (U1O, `kept`). A pass in non_disruptive would free api alone: busy. batch's card stays pending — never
   closed « Replaced » with no card in its place —, orphan_alerts.json still holds it and what it said the rule
   cut. The pass after it replaces it: one card for api that still names batch, once.
2. I5Q: the in and out denies of the deleted VM said on one card; someone turns the perimeter's inbound rule
   into an allow. The kept deny is said again first, its card taking the old one's place; the outbound deny
   the pass would take off is skipped (busy). It is never left on the closed card: said at the next pass, on
   the VM's pending card.

Read from what the sweep leaves: the store's cards, orphan_alerts.json, the rules of the in-memory Azure
(fake_azure.py) — never a marker of the code (A0). No Azure call.
"""
from __future__ import annotations

import contextlib
import json
from types import SimpleNamespace

import pytest

from glorfindel import actions, orphan_alerts, orphans

from .fake_azure import key, nic_id
from .test_orphan_sweep import _cut_new_vm, _glorfindel_rules, _held_world, _new_vm_at, _orphan_cards, _watch_pass

KEPT = "It also cut batch (NIC batch-nic): not read since."


@pytest.fixture(autouse=True)
def _fresh_once(monkeypatch):
    """What the log said once, forgotten between tests (the watch's process keeps it)."""
    monkeypatch.setattr(orphans, "_UNREAD_SAID", set())
    monkeypatch.setattr(orphan_alerts, "_ODD_SAID", set())


def _alerts() -> dict:
    return json.loads(orphans._alerts_path().read_text())


def _cards(alerts: dict) -> dict:
    return {k: v for k, v in alerts.items() if k != "_said"}


def _busy_pass(monkeypatch, c, mode="non_disruptive"):
    """The sweep alone in `mode`, a write in progress on every VM it would lock: the lock times out."""
    @contextlib.contextmanager
    def held(vm, timeout=None):
        raise TimeoutError(f"lock of {vm}")
        yield
    with monkeypatch.context() as m:
        m.setattr(actions, "_vm_lock", held)
        return orphans.sweep_orphan_rules(c, SimpleNamespace(resolve=lambda name: mode))


def _passed_unproven(monkeypatch):
    """batch cut by web's rules, its card said in human_only — the store kept. Then batch's NIC moves to
    another address and api gets .4; batch's NIC does not prove it left the address (U1O, `kept`)."""
    f, c, batch = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    (first,) = _orphan_cards()
    said = _alerts()
    assert set(_cards(said).values()) == {first["id"]} and said["_said"]
    f.nics[key(nic_id("rg-new", "batch-nic"))]["ips"] = ["10.0.0.9"]
    subnet = f.nics[key(nic_id("rg-new", "batch-nic"))]["subnet"]
    api = _new_vm_at(f, subnet, "10.0.0.4", rg="rg-app1", name="api")
    monkeypatch.setattr(c, "nic_left_addresses", lambda nic, ips, vm="": False, raising=False)
    return f, c, api, first, said


# ── 1. U1O: the card to be replaced, the pass busy ──────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["non_disruptive", "full_auto"])
def test_a_card_to_be_replaced_stays_open_while_the_pass_skips_its_rule(monkeypatch, mode):
    """The pass that would free api alone skips the rule (busy): batch's card stays pending, never closed
    « Replaced »; orphan_alerts.json is as it was — the card, what it said the rule cut. Nothing written to
    Azure, no other card."""
    f, c, api, first, said = _passed_unproven(monkeypatch)
    before = _glorfindel_rules(f)
    _busy_pass(monkeypatch, c, mode)
    assert [(e["id"], e["status"]) for e in _orphan_cards()] == [(first["id"], "pending")], _orphan_cards()
    assert "resolution" not in _orphan_cards()[0]
    assert _alerts() == said
    assert _glorfindel_rules(f) == before


def test_the_pass_after_the_busy_one_still_names_the_vm_it_cut_once(monkeypatch):
    """The pass after the busy one, in human_only, replaces batch's card: one card for api that still names
    batch — « not read since » —; the passes after add nothing. Nothing written to Azure."""
    f, c, api, first, said = _passed_unproven(monkeypatch)
    before = _glorfindel_rules(f)
    _busy_pass(monkeypatch, c)
    _watch_pass(c, "human_only")
    old, card = sorted(_orphan_cards(), key=lambda e: e["id"] != first["id"])
    assert old["id"] == first["id"] and old["status"] == "resolved" and old["resolution"].startswith("Replaced")
    assert key(card["resource_id"]) == key(api) and card["status"] == "pending", card
    assert KEPT in card["reason"], card["reason"]
    for _ in range(2):
        _watch_pass(c, "human_only")
    assert [(e["id"], e["status"], e["occurrences"]) for e in _orphan_cards()] == [
        (first["id"], "resolved", old["occurrences"]), (card["id"], "pending", card["occurrences"])]
    assert set(_cards(_alerts()).values()) == {card["id"]}
    assert _glorfindel_rules(f) == before


def test_without_a_busy_pass_the_card_is_replaced_at_once(monkeypatch):
    """The same world without the busy pass: replaced at once, batch named — what the busy pass only puts
    off."""
    f, c, api, first, said = _passed_unproven(monkeypatch)
    _watch_pass(c, "human_only")
    card = next(e for e in _orphan_cards() if e["status"] == "pending")
    assert key(card["resource_id"]) == key(api) and KEPT in card["reason"], card["reason"]


# ── 2. I5Q: the shared card replaced by the kept deny, the other rule busy ──────────────────────

def test_a_rule_skipped_busy_beside_a_kept_deny_is_never_left_on_the_closed_card(monkeypatch):
    """I5Q: the in and out denies said on one card in human_only; the perimeter's inbound rule turned into
    an allow. A pass in non_disruptive: the kept deny is said again, its card taking the old one's place; the
    outbound deny it would take off is skipped (busy). It is not left on the closed card: the pass after it
    says it, on the VM's pending card. Nothing written to Azure."""
    f, c, g, perimeter, batch = _held_world(monkeypatch)
    _watch_pass(c, "human_only")
    (old,) = _orphan_cards()
    g["rules"][perimeter]["access"] = "Allow"
    before = _glorfindel_rules(f)
    _busy_pass(monkeypatch, c)
    assert _glorfindel_rules(f) == before
    pending = {e["id"] for e in _orphan_cards() if e["status"] == "pending"}
    assert len(pending) == 1 and old["id"] not in pending, _orphan_cards()
    assert old["id"] not in _cards(_alerts()).values(), _alerts()        # never held on the closed card
    _watch_pass(c, "human_only")
    assert set(_cards(_alerts()).values()) == pending, (_alerts(), _orphan_cards())
    assert _glorfindel_rules(f) == before
