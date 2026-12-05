"""ISO29 (#1740, R-C09): an orphan rule said, whose card the escalation store no longer holds at all.

orphan_alerts.json holds a rule said while it stands: its card stays pending, or, acknowledged, closed. The
operator empties the store (or deletes it): the rule still cuts the VM, and no card says so any more — in
`human_only`, a VM cut off that stays mute. The sweep says it again, once: a new card of the same type and
level, the same words and why it comes back. A card a human resolved stays resolved; one still pending is
never doubled; a store that does not read whole is never « emptied ». Read from what the sweep leaves: the
store's cards, orphan_alerts.json, the log — never a marker of the code (A0). On the in-memory Azure
(fake_azure.py): no Azure call.
"""
from __future__ import annotations

import json
import logging

import pytest

from glorfindel import escalations, orphans

from .test_orphan_sweep import _cut_new_vm, _glorfindel_rules, _orphan_cards, _watch_pass

AGAIN = " Said again: the escalation store no longer holds its card (ISO29)."


def _alerts() -> dict:
    return json.loads(orphans._alerts_path().read_text())


def _said_cards() -> set[str]:
    return {v for k, v in _alerts().items() if k != "_said"}


def _empty_store(how: str) -> None:
    if how == "deleted":
        escalations._STORE.unlink()
    else:
        escalations._STORE.write_text("")


@pytest.mark.parametrize("how", ["deleted", "emptied"])
def test_a_rule_whose_card_left_the_store_is_said_again_once(monkeypatch, how):
    """R-C09: in human_only, web's denies said for batch on one card. The store emptied, the rules still
    there, batch still cut: the next pass says them again — a new card, the same type, level and words,
    and why it comes back. Said once: the passes after it add nothing, even once the card is acknowledged.
    Nothing is written to Azure."""
    f, c, new = _cut_new_vm(monkeypatch)
    before = _glorfindel_rules(f)
    _watch_pass(c, "human_only")
    (first,) = _orphan_cards()
    _empty_store(how)
    _watch_pass(c, "human_only")
    (card,) = _orphan_cards()
    assert card["id"] != first["id"] and card["status"] == "pending"
    assert (card["escalation_type"], card["severity"], card["action"], card["resource_id"]) == (
        first["escalation_type"], first["severity"], first["action"], first["resource_id"])
    assert card["reason"] == first["reason"] + AGAIN
    assert card["suggested_steps"] == first["suggested_steps"]
    assert _said_cards() == {card["id"]}
    assert _glorfindel_rules(f) == before                   # human_only: nothing written
    _watch_pass(c, "human_only")
    assert [(e["id"], e["occurrences"]) for e in _orphan_cards()] == [(card["id"], card["occurrences"])]
    escalations.resolve(card["id"])
    _watch_pass(c, "human_only")
    assert [(e["id"], e["status"]) for e in _orphan_cards()] == [(card["id"], "resolved")]
    assert _said_cards() == {card["id"]} and _glorfindel_rules(f) == before


def test_a_card_a_human_resolved_is_never_said_again(monkeypatch):
    f, c, new = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    (card,) = _orphan_cards()
    escalations.resolve(card["id"], note="seen")
    for _ in range(2):
        _watch_pass(c, "human_only")
    assert [(e["id"], e["status"]) for e in _orphan_cards()] == [(card["id"], "resolved")]
    assert _said_cards() == {card["id"]}


def test_a_card_still_pending_is_never_doubled(monkeypatch):
    f, c, new = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    (card,) = _orphan_cards()
    for _ in range(2):
        _watch_pass(c, "human_only")
    assert [(e["id"], e["status"], e["occurrences"]) for e in _orphan_cards()] == [
        (card["id"], "pending", card["occurrences"])]


@pytest.mark.parametrize("how", ["a line that is not a card", "a read that fails"])
def test_a_store_that_does_not_read_whole_is_never_emptied(monkeypatch, caplog, how):
    """The card's line mangled, or the store's read refused: absence there proves nothing — no card said
    again (else a storm of cards), the log says it once. Emptied for real afterwards, the rule is said.
    A read refused fails the watch's pass before the sweep (as before ISO29): the sweep is run alone."""
    monkeypatch.setattr(orphans, "_UNREAD_SAID", set(), raising=False)
    f, c, new = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    (first,) = _orphan_cards()
    if how == "a line that is not a card":
        escalations._STORE.write_text(escalations._STORE.read_text().replace('"id"', '"id', 1))
    stored = escalations._STORE.read_text()

    def refused():
        raise PermissionError("escalations.jsonl")
    with monkeypatch.context() as m, caplog.at_level(logging.WARNING, logger="glorfindel.orphans"):
        if how == "a read that fails":
            m.setattr(escalations, "_read_lines", refused)
        for _ in range(3):
            if how == "a read that fails":
                orphans.sweep_orphan_rules(c, None)
            else:
                _watch_pass(c, "human_only")
    said = [r for r in caplog.records if "does not read whole" in r.getMessage()]
    assert len(said) == 1
    assert escalations._STORE.read_text() == stored         # no card said again, none written
    assert _said_cards() == {first["id"]}
    escalations._STORE.write_text("")
    _watch_pass(c, "human_only")
    (card,) = _orphan_cards()
    assert card["reason"] == first["reason"] + AGAIN


@pytest.mark.parametrize("value", [None, 5, ""])
def test_a_card_id_that_does_not_read_counts_as_held(monkeypatch, value):
    """The key orphan_alerts.json keeps for a rule does not read (no id): the card counts as held — never
    doubled on a doubt."""
    f, c, new = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    alerts = _alerts()
    path = orphans._alerts_path()
    path.write_text(json.dumps({k: (v if k == "_said" else value) for k, v in alerts.items()}))
    escalations._STORE.write_text("")
    _watch_pass(c, "human_only")
    assert not _orphan_cards()


def test_a_rule_gone_with_its_card_says_nothing_more(monkeypatch):
    """The store emptied and the rule taken off by hand: nothing is said, the rule leaves orphan_alerts.json
    as before."""
    f, c, new = _cut_new_vm(monkeypatch)
    _watch_pass(c, "human_only")
    escalations._STORE.write_text("")
    for g in f.nsgs.values():
        for n in [n for n in g["rules"] if "-web-" in n]:
            g["rules"].pop(n)
    _watch_pass(c, "human_only")
    assert not _orphan_cards()
    assert not _said_cards()
