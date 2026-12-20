"""QUN1 (#2120): `quarantine_unowned` said on every path that reads an isolation's check.

N1220a (#2104) made `verify_isolation` name a NIC held by our pairs on an NSG of our quarantine's name
without our tag `managed-by: glorfindel` (`quarantine_unowned`): its denies of Azure's DNS and IMDS are that
NSG's, never judged. One reader said it — the reassertion's re-read after a put-back (`_reread_said`). The
others kept quiet: the graph after `isolate_vm` (its notification), a human's approval of an isolation, and the
reassertion's pass before a put-back (`verified` True: nothing to put back, nothing said).

Each now says it, in the same words (`glorfindel/isolation_note.py`), as a note only: `verified`, `escalate`,
the cards, what is put back stay those of the same check without the key. The pass says it once per isolation
while the list does not change (kept in the isolation's state), never a card. No cloud call, no model call.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from rich.console import Console

from glorfindel import escalations, readiness
from glorfindel.actions import _load_isolation_state, _save_isolation_state
from glorfindel.config import AutonomyConfig
from glorfindel.isolation_note import quarantine_unowned_said

_RID = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm"
_ACT = AutonomyConfig(default="non_disruptive")
_NIC = "vm-nic-0 (nsg-glorfindel-quarantine-westeurope)"
_WORDS = ("on an NSG named as Glorfindel's quarantine but without its tag managed-by: glorfindel, its denies of "
          "Azure's DNS and IMDS not judged")
_HELD = {"verified": True, "method": "nsg_check", "nics_covered": 1, "platform_open": ["vm-nic-0"]}
_UNOWNED = {**_HELD, "quarantine_unowned": [_NIC]}


@pytest.fixture(autouse=True)
def _vm_is_ready():
    """The VM was checked ready (L6 gate): its configured mode is its effective mode."""
    readiness.record_assessment(readiness._verdict("vm", []), _RID)


def _connector(verification: dict) -> MagicMock:
    c = MagicMock()
    c.verify_isolation.return_value = dict(verification)
    return c


# ── the sentence, one place ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("verification,said", [
    (_UNOWNED, f"{_NIC}: {_WORDS}"),
    ({**_UNOWNED, "quarantine_unowned": ["a (q)", "b (q)"]}, f"a (q), b (q): {_WORDS}"),
    (_HELD, ""),
    ({**_UNOWNED, "verified": False}, ""),        # does not hold: its own words say why
    ({**_UNOWNED, "verified": None}, ""),
    ({**_UNOWNED, "quarantine_unowned": "a (q)"}, ""),
    (None, ""),
])
def test_the_sentence_is_one(verification, said):
    assert quarantine_unowned_said(verification) == said


def test_the_re_read_after_a_put_back_says_the_same_words():
    from glorfindel.reassert import _reread_said
    assert _reread_said(_UNOWNED) == f"read again, {_NIC}: {_WORDS}"


# ── 1. the graph after isolate_vm ─────────────────────────────────────────────────────────────────

def _verified(verification: dict) -> dict:
    from glorfindel.agent import verify_action
    state = {"action": "isolate_vm", "signal": {"resource_id": _RID},
             "outcome": {"status": "isolated", "executed": True}, "escalation_reason": ""}
    return verify_action(state, connector=_connector(verification))


def test_the_graph_says_it_in_the_notification_and_keeps_its_verdict():
    """`isolate_vm`'s check held by the pairs on our untagged quarantine NSG: the notification's note names
    the NIC and its NSG; `verified`, `escalate` and the reason are those of the same check without the key."""
    from glorfindel.agent import _platform_note
    plain, unowned = _verified(_HELD), _verified(_UNOWNED)
    for key in ("escalate", "escalation_reason"):
        assert unowned[key] == plain[key], key
    assert unowned["outcome"]["verified"] is True and plain["outcome"]["verified"] is True
    assert unowned["escalate"] is False
    note = _platform_note(unowned["outcome"])
    assert f"{_NIC}: {_WORDS}" in note, note
    assert "DNS et IMDS d'Azure encore joignables" in note           # the platform note kept beside it
    assert _WORDS not in _platform_note(plain["outcome"])


# ── 2. the approval of an isolation by a human ────────────────────────────────────────────────────

def test_the_approval_says_it_in_its_answer_and_keeps_its_verdict():
    """A human approves an isolation, its check held by the pairs on our untagged quarantine NSG: the answer
    and the action noted carry the note; `verified` the same, no `verification_failed` card, as without it."""
    from glorfindel.approval import verify_approved
    said = {}
    for name, verification in (("plain", _HELD), ("unowned", _UNOWNED)):
        noted = []
        out = verify_approved(_connector(verification), {"id": "c1"}, "isolate_vm", _RID, {"status": "isolated"},
                              record=lambda a, r, o: noted.append(o))
        said[name] = (out, noted[0], escalations.pending())
    (plain, plain_noted, plain_cards), (unowned, unowned_noted, unowned_cards) = said["plain"], said["unowned"]
    assert unowned["verified"] is plain["verified"] is True
    assert unowned_cards == plain_cards == []
    assert unowned["quarantine_unowned_note"] == f"{_NIC}: {_WORDS}", unowned
    assert unowned_noted["quarantine_unowned_note"] == f"{_NIC}: {_WORDS}"
    assert "quarantine_unowned_note" not in plain and "quarantine_unowned_note" not in plain_noted


def test_the_cli_says_the_approval_s_note(monkeypatch):
    """The gesture by the CLI (`glorfindel isolate`, through `verify_approved`): passed, and the note beneath."""
    from glorfindel import cli
    console = Console(width=400, record=True)
    monkeypatch.setattr(cli, "console", console)
    cli._contained_said({"result": {"status": "isolated"},
                         "verification": {**_UNOWNED, "quarantine_unowned_note": f"{_NIC}: {_WORDS}"}},
                        "VM isolated", False)
    text = console.export_text()
    assert "verification passed" in text and f"{_NIC}: {_WORDS}" in text, text


# ── 3. the reassertion's pass, before a put-back ──────────────────────────────────────────────────

def _isolated(**extra):
    _save_isolation_state("vm", {"resource_id": _RID, "isolated_at": "2026-10-06T08:00:00+00:00",
                                 "placements": [], **extra})


def _pass(verification: dict) -> tuple[list[dict], MagicMock]:
    from glorfindel.reassert import reassert_active
    c = _connector(verification)
    return reassert_active(c, _ACT), c


def test_the_pass_says_it_once_and_keeps_its_verdict():
    """Held by the pairs on our untagged quarantine NSG, before any put-back: the pass says it in its report
    and keeps it in the state; nothing put back, no card, `verified_at` noted — as the same check without it."""
    _isolated()
    plain, c = _pass(_HELD)
    assert plain == [] and escalations.pending() == []
    c.isolate_vm.assert_not_called()
    report, c = _pass(_UNOWNED)
    assert [(r["kind"], r["vm"], r["outcome"]) for r in report] == [("isolation", "vm", "quarantine_unowned")]
    assert report[0]["detail"] == f"The isolation of vm holds by its rules; {_NIC}: {_WORDS}.", report
    assert escalations.pending() == []
    c.isolate_vm.assert_not_called()
    state = _load_isolation_state("vm")
    assert state["quarantine_unowned"] == [_NIC] and state["verified_at"], state
    assert "drift_alerted_at" not in state


def test_the_pass_does_not_say_it_again_while_it_does_not_change():
    """One pass a minute: said once per isolation while the list stays; a list that changes is said again;
    gone, its mark goes, and back it is said again. A new isolation writes its state anew: said again."""
    _isolated()
    assert len(_pass(_UNOWNED)[0]) == 1
    assert _pass(_UNOWNED)[0] == []
    assert _pass(_UNOWNED)[0] == []
    two = {**_UNOWNED, "quarantine_unowned": [_NIC, "vm-nic-1 (nsg-glorfindel-quarantine-westeurope)"]}
    assert [r["outcome"] for r in _pass(two)[0]] == ["quarantine_unowned"]
    assert _pass(two)[0] == []
    assert _pass(_HELD)[0] == [] and "quarantine_unowned" not in _load_isolation_state("vm")
    assert len(_pass(_UNOWNED)[0]) == 1
    _isolated()                                         # isolated anew: its state written whole
    assert len(_pass(_UNOWNED)[0]) == 1
    assert escalations.pending() == []


@pytest.mark.parametrize("said_before,said", [
    (["vm-nic-1 (q)", _NIC], False),        # the same NICs, listed in another order: no change, not said again
    (_NIC, True),                           # a value that is no list, written by another hand: not said yet
    ({"nic": _NIC}, True),
    (None, True),
])
def test_the_pass_compares_the_kept_list_in_any_order_and_only_a_list(said_before, said):
    """QUN1, review 1: the list kept read in any order (Azure lists a VM's NICs in its order, a reordered listing
    is the same NICs); a kept value that is no list or tuple is none — said, then kept as a list."""
    _isolated(quarantine_unowned=said_before)
    report, _ = _pass({**_UNOWNED, "quarantine_unowned": [_NIC, "vm-nic-1 (q)"]})
    assert [r["outcome"] for r in report] == (["quarantine_unowned"] if said else [])
    assert sorted(_load_isolation_state("vm")["quarantine_unowned"]) == sorted([_NIC, "vm-nic-1 (q)"])


@pytest.mark.parametrize("value", [_NIC, {"nic": _NIC}, 3])
def test_a_check_whose_key_is_no_list_says_nothing_and_keeps_nothing(value):
    """QUN1, review 1: the check's key not a list (never split into its characters): nothing said — as
    `quarantine_unowned_said` —, the mark of an earlier list taken off, the isolation held as without it."""
    _isolated(quarantine_unowned=[_NIC])
    report, c = _pass({**_UNOWNED, "quarantine_unowned": value})
    assert report == [] and escalations.pending() == []
    c.isolate_vm.assert_not_called()
    assert "quarantine_unowned" not in _load_isolation_state("vm")


def test_the_watch_prints_the_sentence_beneath_its_line(monkeypatch):
    """QUN1, review 1: the watch's pass prints the row's line and, beneath it, the sentence — the NIC and its NSG
    named, escaped (what Azure named is never read as markup). Said once: the next pass prints nothing of it."""
    from glorfindel.watch.passes import _watch_reassert_pass
    console = Console(width=400, record=True)
    nic = "vm-nic-0 (nsg-[bold]glorfindel-quarantine[/bold])"
    _isolated()
    c = _connector({**_UNOWNED, "quarantine_unowned": [nic]})
    report = _watch_reassert_pass(console, c, mode_override="non_disruptive")
    assert [r["outcome"] for r in report if r["vm"] == "vm"] == ["quarantine_unowned"]
    text = console.export_text(clear=False)
    assert "reassert isolation vm → quarantine_unowned" in text, text
    assert f"  The isolation of vm holds by its rules; {nic}: {_WORDS}." in text, text
    _watch_reassert_pass(console, c, mode_override="non_disruptive")
    assert console.export_text().count(_WORDS) == 1
    assert escalations.pending() == []


def test_the_breakers_executed_card_says_it_beside_the_same_address():
    """QUN1, review 1: the breaker's replay (`verify_approved`) carries the note; its `autonomous_action` card says
    it in its reason and its note, joined to ISO28's — card text only, the card and `verified` as without it."""
    from glorfindel import action_breaker
    cards = {}
    for name, verification in (("plain", _HELD), ("unowned", _UNOWNED),
                               ("both", {**_UNOWNED, "same_address_note": "twin shares web's address"})):
        escalations._STORE.unlink(missing_ok=True)
        said = []
        out = action_breaker._settled(_connector(verification), {"id": "held1", "signal_id": "sig1"}, "isolate_vm",
                                      _RID, "", {"status": "isolated"}, said.append)
        assert out["verified"] is True and out["outcome"] == "done"
        [cards[name]] = [e for e in escalations.pending() if e.get("escalation_type") == escalations.EXECUTED_TYPE]
    assert "note" not in cards["plain"]["executed"] and _WORDS not in cards["plain"]["reason"]
    assert cards["unowned"]["executed"]["note"] == f"{_NIC}: {_WORDS}"
    assert f" {_NIC}: {_WORDS}. To judge" in cards["unowned"]["reason"], cards["unowned"]["reason"]
    assert cards["both"]["executed"]["note"] == f"twin shares web's address ; {_NIC}: {_WORDS}"
    same = ("escalation_type", "action", "resource_id", "status", "signal_id")
    assert {k: cards["both"].get(k) for k in same} == {k: cards["plain"].get(k) for k in same}
    assert cards["both"]["executed"]["verification"]["verified"] is True
