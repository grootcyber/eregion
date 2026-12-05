"""LEV5 r1 (#1655, blocking 1; docs/design/levee-probation.md, Codex 9 « by no path »): a lift asked through the
signed queue (FS1, ``release_isolation`` and ``reset``) is held to the door as the CLI's ``--yes`` is — after its
plan, the door read at the gesture, else as the server reads it (``human_lift.door_refused``, the one function);
open or unreadable and the request not carrying that very state (its signed ``door``): refused, the reason in
the receipt, nothing lifted. The request's ``door``: optional, signed, said only by a lift.

The watch's world of tests/unit/test_action_queue_watch.py (an in-memory Azure, the queue in tmp); a throwaway
HOME (the conftest); no Azure, no network, no model. Mutants M9963–M9968, M9971–M9972 (scripts/mutants/LEV5.py).
"""
from __future__ import annotations

import json
import time

import pytest

import eregion_core.action_queue as aq
from glorfindel import escalations, human_lift, lift_door, recovery_watch

from .test_action_queue_watch import PINS, WEB, _ask, _card, _flows, _receipt, make_world


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = make_world(tmp_path, monkeypatch)
    w["conn"].isolate_vm(WEB)
    assert not _flows(w), "web isolated"
    return w


def _gesture_reads(monkeypatch, door: str) -> None:
    """The plan of the lift reads the door at the gesture (as ``lift_facts.judge`` does after a restore)."""
    real = human_lift.plan
    monkeypatch.setattr(human_lift, "plan", lambda c, rid: {**real(c, rid), "door": door,
                                                            "door_why": ["x acted and keeps Owner"]})


def _server_reads(door: str) -> None:
    """The watch's last reading of web's door, noted beside its job (after its isolation)."""
    now = time.time() + 1
    recovery_watch._note(WEB, "job-1", now, {WEB.lower()},
                         door_read=lift_door.reading({"verdict": door, "why": ["a tenant unread"]}, now))


def _run(w, verb, **kw) -> dict:
    doc = _ask(w, verb, **kw)
    w["q"].poll()
    return _receipt(w, doc)


VERBS = ["release_isolation", "reset"]


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("door, wrong", [("open", "closed"), ("unreadable", "open")])
def test_a_lift_of_the_queue_on_a_door_open_or_unreadable_carries_that_state(world, monkeypatch, verb, door, wrong):
    _gesture_reads(monkeypatch, door)
    r = _run(world, verb)
    assert (r["state"], r["code"]) == ("refused", "guard"), r
    assert f"the door reads {door} now" in r["reason"] and "Nothing lifted" in r["reason"]
    # LEV5b r1: the server reads not_read (the console sends no door then): the way out, never the console again
    assert "the server's door (not_read) is not the one read now" in r["reason"]
    assert f"confirm the door read now with glorfindel's CLI (--door {door})" in r["reason"]
    assert not _flows(world), "nothing lifted"
    r = _run(world, verb, door=wrong)
    assert r["state"] == "refused" and not _flows(world), "another state: refused"
    r = _run(world, verb, door=door)
    assert r["state"] == "done", r
    assert _flows(world), "the state said: lifted"


@pytest.mark.parametrize("verb", VERBS)
def test_a_lift_of_the_queue_on_a_door_closed_is_as_before(world, monkeypatch, verb):
    _gesture_reads(monkeypatch, "closed")
    assert _run(world, verb)["state"] == "done" and _flows(world)


@pytest.mark.parametrize("verb", VERBS)
def test_no_door_read_at_the_gesture_the_servers_counts(world, verb):
    """The plan read no door (no restore judged, a hold of cases 1 to 3): the watch's last reading counts."""
    assert lift_door.state(WEB)["door"] == "not_read"
    _server_reads("open")
    r = _run(world, verb)
    assert r["state"] == "refused" and "the door reads open as the watch last read it" in r["reason"], r
    assert not _flows(world)
    assert _run(world, verb, door="open")["state"] == "done" and _flows(world)


def test_a_release_approved_on_its_card_is_held_to_the_door_read_at_the_gesture(world, monkeypatch):
    """With a card: the approval's own guard (``approval_door``) reads the server's door — not read here — and
    lets it through; the gesture reads it open: refused, the card still waits."""
    card = escalations.record(signal_id="watch-rule-9", resource_id=WEB, action="release_isolation",
                              escalation_type="release_hold", reason="held")
    card = next(e for e in escalations.all_escalations() if e["id"] == card)
    _gesture_reads(monkeypatch, "open")
    r = _run(world, "release_isolation", card=card)
    assert (r["state"], r["code"]) == ("refused", "guard") and "the door reads open now" in r["reason"], r
    assert not _flows(world)
    assert card["id"] in {e["id"] for e in escalations.pending()}, "the card still waits"


def test_the_bots_revert_on_its_card_is_held_to_the_door(world, monkeypatch):
    """The bot's Revert (a card ``verification_failed``, the verb ``reset``): it never carries a door — on a door
    read open at the gesture it lifts nothing, the human goes through the console or the CLI."""
    card = _card("isolate_vm", "verification_failed")
    _gesture_reads(monkeypatch, "unreadable")
    r = _run(world, "reset", service="bot", card=card)
    assert r["state"] == "refused" and "the door reads unreadable now" in r["reason"], r
    assert not _flows(world)


# ── The request's door: optional, signed, said only by a lift ───────────────────────────────────

def _verify(doc) -> aq.Request:
    from datetime import datetime, timezone
    return aq.verify_request(json.dumps(doc).encode(), service="console", pins=PINS, now=datetime.now(timezone.utc),
                             seen=aq.MemorySeen(), rate=aq.Rate())


def test_the_door_is_signed_with_the_request_and_said_only_by_a_lift():
    from .test_action_queue_watch import CONSOLE
    doc = aq.new_request(CONSOLE, service="console", verb="release_isolation", resource_id=WEB,
                         by={"via": "console-token"}, door="open")
    assert _verify(doc).door == "open"
    assert _verify(aq.new_request(CONSOLE, service="console", verb="reset", resource_id=WEB,
                                  by={"via": "console-token"})).door == ""
    with pytest.raises(aq.Refused) as e:
        _verify({**doc, "door": "closed"})
    assert e.value.code == "bad_signature"
    for bad in (aq.new_request(CONSOLE, service="console", verb="isolate_vm", resource_id=WEB,
                               by={"via": "console-token"}, door="open"),
                aq.new_request(CONSOLE, service="console", verb="reset", resource_id=WEB,
                               by={"via": "console-token"}, door="ajar")):
        with pytest.raises(aq.Refused) as e:
            _verify(bad)
        assert e.value.code == "malformed"


def test_the_consoles_deposit_carries_the_door(tmp_path, monkeypatch):
    from eregion_console import action_requests
    seen = {}
    monkeypatch.setattr(aq, "deposit_request", lambda *a, **k: seen.update(k) or {"request": "x"})
    action_requests.deposit("reset", WEB, root=tmp_path, by={"via": "console-token"}, door="unreadable")
    assert seen["door"] == "unreadable"


# ── LEV5 r2: a rule that can't be read at the gesture is a door unreadable, never the server's older reading ──

ISO = "2026-12-01T10:00:00+00:00"


def _boom(*a, **k):
    raise RuntimeError("a tenant's own words, never copied")


def _judged_unread(c=None, base=None) -> dict:
    """The plan of a lift whose restore is read, ended well, and whose rule raises at the gesture."""
    base = base or {"incident": {"isolated_at": ISO}, "disks": []}
    return {**base, **human_lift._judged(c, {}, {"name": "j", "start": ISO}, 0.0,
                                         {**(base.get("incident") or {}), "point": ""}, base.get("disks") or [],
                                         now=10 ** 10)}


def _rule_raises(monkeypatch) -> None:
    from glorfindel import lift_facts
    monkeypatch.setattr(lift_facts, "judge", _boom)
    real = human_lift.plan
    monkeypatch.setattr(human_lift, "plan", lambda c, rid: _judged_unread(c, real(c, rid)))


def test_a_rule_that_raises_at_the_gesture_reads_the_door_unreadable(monkeypatch):
    """The r2's probe: the server's door not_read, then closed — the gesture's unreadable counts, refused."""
    from glorfindel import lift_facts
    from .test_lift_door import VM as VM_L, _isolated, _read
    monkeypatch.setattr(lift_facts, "judge", _boom)
    _isolated()
    out = _judged_unread()
    assert (out["restore"], out["door"], out["probation"]) == ("read", "unreadable", True)
    assert out["door_why"] == ["the lift's rule could not be read (RuntimeError)"]
    for server in ("not_read", "closed"):
        if server == "closed":
            _read("closed", why=())
        assert lift_door.state(VM_L)["door"] == server
        why = human_lift.door_refused(out, None, VM_L)
        assert "the door reads unreadable now (the lift's rule could not be read (RuntimeError))" in why, server
        assert "own words" not in why and "Nothing lifted" in why
        assert human_lift.door_refused(out, "unreadable", VM_L) == ""


@pytest.mark.parametrize("server", ["not_read", "closed"])
def test_release_yes_with_a_rule_raising_lifts_nothing_without_unreadable(monkeypatch, server):
    """The r2's second probe: `release --yes` (and reset) refused, the reason said; passes with --door unreadable."""
    from click.testing import CliRunner
    from glorfindel import cli, gestures, lift_facts
    from .test_lift_door import VM as VM_L, _Conn, _isolated, _read
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)
    monkeypatch.setattr(lift_facts, "judge", _boom)
    _isolated()
    if server == "closed":
        _read("closed", why=())
    assert lift_door.state(VM_L)["door"] == server
    ran = []
    monkeypatch.setattr("glorfindel.actions.AzureConnector", _Conn)
    monkeypatch.setattr(gestures, "release_needed", lambda c, rid, **_: True)
    monkeypatch.setattr(gestures, "reset_targets", lambda rid: ([{"resource_id": rid}], []), raising=False)
    monkeypatch.setattr(gestures, "reset_apply", lambda *a, **k: ran.append(a[1]) or [])
    monkeypatch.setattr(human_lift, "plan", lambda c, rid: {**_judged_unread(c), "submitted": False})
    monkeypatch.setattr(human_lift, "engage", lambda rid, lift, by, fn, **k: ran.append(rid) or {"status": "x"})
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    for verb in ("release", "reset"):
        r = CliRunner().invoke(cli.cli, [verb, VM_L, "--yes"])
        said = " ".join(r.output.split())
        assert r.exit_code != 0 and ran == [], (verb, r.output)
        assert "the door reads unreadable now" in said and "--door unreadable" in said, verb
        CliRunner().invoke(cli.cli, [verb, VM_L, "--yes", "--door", "unreadable"])
        assert ran == [VM_L], verb
        ran.clear()


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("server", ["not_read", "closed"])
def test_a_lift_of_the_queue_with_a_rule_raising_carries_unreadable(world, monkeypatch, verb, server):
    _rule_raises(monkeypatch)
    if server == "closed":
        _server_reads("closed")
    assert lift_door.state(WEB)["door"] == server
    r = _run(world, verb)
    assert (r["state"], r["code"]) == ("refused", "guard"), r
    assert "the door reads unreadable now" in r["reason"] and "own words" not in r["reason"]
    assert not _flows(world), "nothing lifted"
    r = _run(world, verb, door="unreadable")
    assert r["state"] == "done", r
    assert _flows(world), "the state said: lifted"
