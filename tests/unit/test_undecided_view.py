"""UND2 (#2044; Jonathan 16/12, on a mockup, « Un doublon jugé seul »): beside a card « Detection not decided by the
model », the card of the decision whose window held its latest duplicate — `dedup_card`, found by the console's server
in the store by the decision's signal (undecided_view.py).

Never the card itself, never another duplicate's card; several, the one with the decision's action, else the latest
of the file; none, None (the page says « its card: not found », never a link). A `dedup_card` the store carried is
never read. The store is read only when a card carries `dedup_of`. Display only.
"""
from __future__ import annotations

import pytest

from eregion_console import undecided_view as uv

DEDUP = {"signal_id": "sig-dec-1", "at": "2026-12-16T13:01:00+00:00", "action": "block_suspicious_ip",
         "executed": True, "address": "198.51.100.23"}


def _und(id_="und-1", dedup_of=DEDUP, **kw) -> dict:
    return {"id": id_, "escalation_type": "undecided_detection", "signal_id": "sig-und-1", "dedup_of": dedup_of, **kw}


def _dec(id_, signal="sig-dec-1", action="block_suspicious_ip", **kw) -> dict:
    return {"id": id_, "escalation_type": "mode_hold", "signal_id": signal, "action": action, "status": "pending", **kw}


def _found(card, store):
    return uv.decided(card, uv.index(store))


def test_the_card_of_the_decision_found_by_its_signal():
    store = [_dec("other", signal="sig-other"), _dec("dec-1", verdict="right", status="resolved"), _und()]
    assert _found(store[-1], store) == {"id": "dec-1", "verdict": "right", "status": "resolved"}
    assert _found(_und(), [_dec("dec-1", verdict="", status="")]) == {"id": "dec-1", "verdict": None, "status": None}


def test_never_itself_never_a_duplicates_card():
    """A duplicate's card carries the signal of the detection it held, never the decision's: one forged with it is
    never taken for the decision; nor the card itself."""
    me = _und("und-1", signal_id="sig-dec-1")
    other = _und("und-2", signal_id="sig-dec-1")
    assert _found(me, [me, other]) is None
    assert _found(me, [me, other, _dec("dec-1")])["id"] == "dec-1"
    assert _found(_und("dec-1"), [_dec("dec-1")]) is None


def test_several_the_one_with_its_action_else_the_latest():
    store = [_dec("a"), _dec("b", action="snapshot"), _dec("c", action="")]
    assert _found(_und(), store)["id"] == "a"
    assert _found(_und(), store + [_dec("d")])["id"] == "d"
    assert _found(_und(dedup_of={**DEDUP, "action": ""}), store)["id"] == "c"
    assert _found(_und(dedup_of={**DEDUP, "action": "isolate_vm"}), store)["id"] == "c"


def test_nothing_said_without_a_decision_or_its_card():
    store = [_dec("dec-1")]
    for card in (_und(dedup_of=None), _und(dedup_of={**DEDUP, "signal_id": ""}), _und(dedup_of=["sig-dec-1"]),
                 _und(dedup_of={**DEDUP, "signal_id": "sig-gone"}), {**_dec("x"), "dedup_of": DEDUP}, "not a card"):
        assert _found(card, store) is None, card
    # Cards without an id or a signal are never found.
    assert _found(_und(), [{**_dec("dec-1"), "id": ""}, {**_dec("dec-2"), "signal_id": None}, "junk"]) is None


def test_with_decided_reads_the_store_only_when_a_card_carries_dedup_of(monkeypatch):
    """/api/state asks every few seconds: no card with `dedup_of`, no read of the store. A `dedup_card` the store
    carried is the console's field, never read: every card gets it, None where nothing is said."""
    from glorfindel import escalations

    def refused():
        raise AssertionError("read")
    monkeypatch.setattr(escalations, "all_escalations", refused)
    forged = {"id": "a", "dedup_card": {"id": "evil", "verdict": "right"}}
    assert uv.with_decided([forged, _und(dedup_of=None), "x"]) == [
        {"id": "a", "dedup_card": None}, {**_und(dedup_of=None), "dedup_card": None}, "x"]
    monkeypatch.setattr(escalations, "all_escalations", lambda: [_dec("dec-1")])
    [c, d] = uv.with_decided([{**_und(), "dedup_card": {"id": "evil"}}, forged])
    assert c["dedup_card"] == {"id": "dec-1", "verdict": None, "status": "pending"} and d["dedup_card"] is None


# ── /api/to-judge and /api/state ──────────────────────────────────────────────────────────────────────

pytest.importorskip("fastapi")


@pytest.fixture
def _cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runs").mkdir()


VM = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/web"


def test_to_judge_and_the_state_carry_dedup_card(_cwd):
    """The API without `dedup_card` — the page says « its card: not found » of a card the store holds, out of its
    page (judged, resolved)."""
    from glorfindel import escalations

    from .console_client import console

    dec = escalations.record("sig-dec-1", VM, "block_suspicious_ip", "mode_hold", "Brute force: the mode holds",
                             severity="high", rule_name="ssh-brute-force")
    escalations.set_verdict(dec, "right")
    und = escalations.record("sig-und-1", VM, "", "undecided_detection", "Duplicate of a detection decided before",
                             severity="high", rule_name="ssh-brute-force", dedup_of=DEDUP, rows_omitted=0,
                             rows_since="2026-12-16T12:00:00+00:00",
                             rows=[{"source": "203.0.113.77", "attempts": 37, "vm": "web", "login": "none_seen",
                                    "logins": [], "kind": "dedup"}])
    cards = console().get("/api/to-judge").json()["cards"]
    [got] = [c for c in cards if c["id"] == und]
    assert got["dedup_card"] == {"id": dec, "verdict": "right", "status": got["dedup_card"]["status"]}
    state = console().get("/api/state").json()
    by = {e["id"]: e["dedup_card"] for e in state["escalations"]}
    assert by[und]["id"] == dec and by[und]["verdict"] == "right"


def test_the_store_is_read_once_for_both_views_in_the_state_and_to_judge(_cwd, monkeypatch):
    """M2988 (JUG12, UND2's relecture): /api/state asks every few seconds — the store read once, passed to JUG8's
    `who_seen` and to this `dedup_card`, never once more for the second; and not at all when no card asks."""
    from glorfindel import escalations

    from eregion_console import who_view

    from .console_client import console

    escalations.record("sig-dec-1", VM, "block_suspicious_ip", "mode_hold", "Brute force: the mode holds",
                       severity="high", rule_name="ssh-brute-force")
    escalations.record("sig-und-1", VM, "", "undecided_detection", "Duplicate of a detection decided before",
                       severity="high", rule_name="ssh-brute-force", dedup_of=DEDUP, rows_omitted=0,
                       rows=[{"source": "203.0.113.77", "attempts": 37, "vm": "web", "login": "none_seen",
                              "logins": [], "kind": "dedup"}])
    escalations.record("rule-nsg-changed-0001", VM, "", "control_plane_change", "Security rule written",
                       severity="high", rule_name="nsg-changed",
                       who={"name": "operator@example.org", "read_in": "caller", "oid": "o-1", "app": "",
                            "ip": "203.0.113.24", "at": "2026-12-16T13:00:00+00:00", "status": "Succeeded",
                            "marks": [], "known": "operator"})
    given: list[tuple[str, int]] = []
    reads = []
    for name, mod in (("who", who_view), ("und", uv)):
        monkeypatch.setattr(mod, "index", lambda store, _i=mod.index, _n=name: given.append((_n, id(store))) or _i(store))
    real = escalations.all_escalations
    monkeypatch.setattr(escalations, "all_escalations", lambda *a, **k: reads.append(1) or real(*a, **k))
    for path in ("/api/state", "/api/to-judge"):
        given.clear()
        console().get(path).raise_for_status()
        assert [n for n, _ in given] == ["who", "und"], path
        assert given[0][1] == given[1][1], path               # the same list: read once, for both
    assert uv.store_once([_dec("d-1"), {"id": "x", "who": "not a dict"}]) == []
    before = len(reads)
    uv.store_once([_dec("d-1")])
    assert len(reads) == before                                # no card asks: the store not read
