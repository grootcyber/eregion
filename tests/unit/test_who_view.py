"""JUG8 (#1977; Jonathan 11/12, on a mockup, « La source en tête »): beside a card's caller, its address seen before on
this caller's cards, or new — `who_seen`, computed by the console from every card of the store (who_view.py).

« operator account » has a reverse: a token of the operator's, used from elsewhere, looks like the operator. What
would give it away is an address never seen: amber, « new address », when the address is on none of this caller's
cards of the 30 days — the last 24 hours aside, so that each card of a burst says it, not its first only. The caller
is the watch's key (object id, else application, else name); an exercise never makes an address seen; nor a card
whose lines name several callers; a time without a zone is never placed. Display only.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from eregion_console import who_view as wv

T = datetime(2026, 12, 11, 10, 58, 41, tzinfo=timezone.utc)
OID = "0c0ffee0-0000-4000-8000-000000000001"


def _card(id_: str, at: datetime | str | None, *, ip="203.0.113.24", oid=OID, name="operator@example.org",
          app="", marks=(), source="", first_seen: str = "") -> dict:
    when = at.isoformat() if isinstance(at, datetime) else (at or "")
    return {"id": id_, "escalation_type": "control_plane_change", "source": source, "first_seen": first_seen,
            "who": {"name": name, "read_in": "caller", "oid": oid, "app": app, "ip": ip, "at": when,
                    "status": "Succeeded", "marks": list(marks), "known": "operator"}}


def _seen(card: dict, store: list[dict]) -> dict | None:
    return wv.seen(card, wv.index(store))


def test_an_address_seen_before_the_last_day_in_the_30_days_is_seen():
    """The 30 days before the card, never after it, never over all time."""
    store = [_card("a", T - timedelta(days=3)), _card("b", T - timedelta(days=29)), _card("c", T - timedelta(days=31)),
             _card("d", T - timedelta(hours=2)), _card("now", T)]
    assert _seen(store[-1], store) == {"address_cards": 3, "new_address": False}


def test_an_address_seen_only_in_the_last_day_is_new_on_each_card_of_the_burst():
    """M6202: the last 24 hours counted as seen — a burst of a stolen token said new on its first card only, its
    others grey. A token used from elsewhere comes in a burst: each of its cards says « new address »."""
    store = [_card("a", T - timedelta(days=31)), _card("b", T - timedelta(hours=3)), _card("c", T - timedelta(hours=1)),
             _card("now", T)]
    assert _seen(store[-1], store) == {"address_cards": 2, "new_address": True}
    assert _seen(store[1], store) == {"address_cards": 0, "new_address": True}
    # A day and more before: seen. A card after this one never counts for it.
    store.append(_card("later", T + timedelta(days=2)))
    assert _seen(store[-1], store) == {"address_cards": 3, "new_address": False}
    assert _seen(store[-2], store)["address_cards"] == 2


def test_a_card_exactly_a_day_before_is_still_of_the_burst():
    """M2987 (JUG12, JUG8's relecture): « older than a day » — exactly 24 hours before, the address still new; a second
    more, seen."""
    for before, new in ((timedelta(hours=24), True), (timedelta(hours=24, seconds=1), False)):
        store = [_card("a", T - before), _card("now", T)]
        assert _seen(store[-1], store) == {"address_cards": 1, "new_address": new}, before


def test_another_caller_or_another_address_is_new_the_key_is_the_watchs():
    """M6203: the address seen for any caller — a stolen token from an address the team uses looks known.
    The key is the watch's: object id, else application, else name, in lower case."""
    store = [_card("a", T - timedelta(days=3), oid="", name="Ops@Example.org"),
             _card("b", T - timedelta(days=3), oid=OID.upper()),
             _card("c", T - timedelta(days=3), ip="198.51.100.7"),
             _card("d", T - timedelta(days=3), oid="", app="6F1C0000-0000-4000-8000-000000000002", name="pipeline")]
    assert _seen(_card("x", T), store) == {"address_cards": 1, "new_address": False}            # b, its id in caps
    assert _seen(_card("y", T, oid="", name="ops@example.org"), store) == {"address_cards": 1, "new_address": False}
    assert _seen(_card("z", T, oid="", app="6f1c0000-0000-4000-8000-000000000002", name="other"), store)["address_cards"] == 1
    assert _seen(_card("w", T, oid="another"), store) == {"address_cards": 0, "new_address": True}


def test_an_exercise_never_makes_an_address_seen():
    """M6204: an exercise window counted as seen — a window is the injectors' host's claim (H-1). An exercise card
    is said all the same: from the real cards."""
    store = [_card("a", T - timedelta(days=3), source="exercise")]
    assert _seen(_card("x", T), store) == {"address_cards": 0, "new_address": True}
    assert _seen(_card("e", T, source="exercise"), store) == {"address_cards": 0, "new_address": True}


def test_several_callers_never_make_an_address_seen_and_say_none():
    """The caller named is the last line's, perhaps not the one the address is of (AL1d): such a card says
    « several callers », never « seen before »."""
    store = [_card("a", T - timedelta(days=3), marks=["several_callers"])]
    assert _seen(_card("x", T), store) == {"address_cards": 0, "new_address": True}
    assert _seen(_card("y", T, marks=["several_callers"]), store) is None


def test_a_card_judged_a_real_threat_or_unsure_never_makes_its_address_seen():
    """M7957: a card judged right counted as seen — a stolen token judged a real threat, back a day later from the
    same address, said grey: the card reassuring on the attacker's address. Unsure the same; a false alarm (wrong),
    or a card not judged, makes it seen."""
    store = [{**_card("a", T - timedelta(days=3)), "verdict": "right"},
             {**_card("b", T - timedelta(days=5)), "verdict": "unsure"}]
    assert _seen(_card("x", T), store) == {"address_cards": 0, "new_address": True}
    store.append({**_card("c", T - timedelta(days=4)), "verdict": "wrong"})
    assert _seen(_card("x", T), store) == {"address_cards": 1, "new_address": False}
    # A card judged right is said all the same, from the others.
    assert _seen({**_card("y", T), "verdict": "right"}, store) == {"address_cards": 1, "new_address": False}


def test_judging_a_card_right_sets_that_card_apart_only_the_limit_as_written():
    """The limit the doc says (relecture 2): A, B, C unjudged, one caller, one address, two days apart. A judged
    right, C stays seen through B; A and B judged right, C is new again."""
    a, b = _card("a", T - timedelta(days=4)), _card("b", T - timedelta(days=2))
    c = _card("c", T)
    assert _seen(c, [a, b, c]) == {"address_cards": 2, "new_address": False}
    assert _seen(c, [{**a, "verdict": "right"}, b, c]) == {"address_cards": 1, "new_address": False}
    assert _seen(c, [{**a, "verdict": "right"}, {**b, "verdict": "right"}, c]) == {"address_cards": 0,
                                                                                  "new_address": True}


def test_a_card_that_cannot_be_placed_says_nothing_never_a_guess():
    """A time without a zone is never placed (VP1c): neither the card's nor its neighbours'. Without `who.at`, its
    first_seen; without an address, a key, or `who`, nothing."""
    store = [_card("a", "2026-12-08T10:00:00"), _card("b", "", first_seen=(T - timedelta(days=4)).isoformat())]
    assert _seen(_card("x", T), store) == {"address_cards": 1, "new_address": False}            # b, by first_seen
    assert _seen(_card("y", "2026-12-11T10:58:41"), store) is None
    assert _seen(_card("z", "Exceptions"), store) is None
    assert _seen(_card("i", T, ip=""), store) is None
    assert _seen(_card("k", T, oid="", name=""), store) is None
    assert _seen({"id": "n", "escalation_type": "control_plane_change"}, store) is None
    assert _seen({"id": "l", "who": ["not", "a", "dict"]}, store) is None


def test_with_seen_reads_the_store_only_when_a_card_carries_who(monkeypatch):
    """/api/state asks every few seconds: no card with `who`, no read of the store."""
    from glorfindel import escalations

    def refused():
        raise AssertionError("read")
    monkeypatch.setattr(escalations, "all_escalations", refused)
    assert wv.with_seen([{"id": "a"}, {"id": "b", "who": None}]) == [{"id": "a", "who_seen": None},
                                                                      {"id": "b", "who": None, "who_seen": None}]
    monkeypatch.setattr(escalations, "all_escalations", lambda: [_card("a", T - timedelta(days=2))])
    [c] = wv.with_seen([_card("now", T)])
    assert c["who_seen"] == {"address_cards": 1, "new_address": False}


# ── /api/to-judge and /api/state ──────────────────────────────────────────────────────────────────────

pytest.importorskip("fastapi")


@pytest.fixture
def _cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runs").mkdir()


VM = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/web"


def test_to_judge_and_the_state_carry_who_seen_from_every_card_of_the_store(_cwd):
    """M6205: the API without `who_seen` — the page never says an address new. Every card of the store counts,
    judged a false alarm or not judged (one judged right never does: below)."""
    from glorfindel import escalations

    from .console_client import console

    now = datetime.now(timezone.utc)
    who = _card("", now - timedelta(days=3))["who"]
    old = escalations.record("rule-nsg-changed-0001", VM, "", "control_plane_change", "Security rule written",
                             severity="high", rule_name="nsg-changed", who=who)
    escalations.set_verdict(old, "wrong")
    escalations.record("rule-nsg-changed-0002", VM, "", "control_plane_change", "Security rule written",
                       severity="high", rule_name="nsg-changed", who={**who, "at": now.isoformat()})
    escalations.record("rule-nsg-changed-0003", VM, "", "control_plane_change", "Security rule written",
                       severity="high", rule_name="nsg-changed", who={**who, "ip": "198.51.100.7", "at": now.isoformat()})
    cards = console().get("/api/to-judge").json()["cards"]
    by = {c["signal_id"]: c["who_seen"] for c in cards}
    assert by["rule-nsg-changed-0002"] == {"address_cards": 1, "new_address": False}
    assert by["rule-nsg-changed-0003"] == {"address_cards": 0, "new_address": True}
    state = console().get("/api/state").json()
    assert {e["signal_id"]: e["who_seen"] for e in state["escalations"]}["rule-nsg-changed-0003"] == {
        "address_cards": 0, "new_address": True}
