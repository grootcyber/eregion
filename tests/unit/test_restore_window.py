"""TOT1d (#1819): the moment of a restore asked from a button, bounded by the restore executor itself —
never after the proposal it reads itself (the card, the VM's state), never more than its window before it.

The world is test_restore_executor's: keys from fixed seeds, a throwaway HOME, runs/ in tmp, a connector
that records the restore and refuses anything else, no network, no model. The oracles are the receipts
the executor signs and the calls the connector saw (A0). Mutants M2578–M2582 (scripts/mutants/TOT1d.py)
are measured here.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

import eregion_core.action_queue as aq
import eregion_core.restore_queue as rq
from glorfindel import restore_executor, restore_plan, restore_window

from . import test_restore_executor as _executor
from .test_restore_executor import VM, _ask, _card, _draw, _otp, _receipt

world, second_factor = _executor.world, _executor.second_factor     # its fixtures, the same world

DAY = timedelta(days=1)


def _at(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) - delta).replace(microsecond=0).isoformat()


@pytest.fixture
def isolated(monkeypatch):
    """The VM's isolation state, as the executor reads it: isolated two days ago — the start of the
    incident, earlier than the card (recorded now)."""
    at = _at(2 * DAY)
    monkeypatch.setattr(restore_plan, "_isolation_state", lambda rid: {"isolated_at": at})
    return datetime.fromisoformat(at)


def _outcome(w, doc) -> tuple[str, str]:
    w["ex"].poll()
    r = _receipt(w, doc)
    return r["state"], str(r.get("code") or "")


def test_a_moment_after_the_proposal_is_refused_said_and_azure_never_asked(world, second_factor, isolated):
    """M2578, M2580: an hour ago, after the VM's isolation two days ago — a point taken during the attack.
    The request says it; the executor reads the start itself, and refuses before Azure; the reason names
    the bound, in the receipt."""
    doc = _ask(world, _card(), before=_at(timedelta(hours=1)))
    assert _outcome(world, doc) == ("refused", "guard")
    assert world["conn"].calls == []
    reason = _receipt(world, doc)["reason"]
    assert "is after" in reason and isolated.astimezone(timezone.utc).isoformat() in reason
    assert "Nothing is restored" in reason


def test_a_moment_older_than_the_window_is_refused(world, second_factor, isolated):
    """M2579: ten days ago is more than the window's seven before the start (two days ago)."""
    doc = _ask(world, _card(), before=_at(10 * DAY))
    assert _outcome(world, doc) == ("refused", "guard")
    assert world["conn"].calls == []
    reason = _receipt(world, doc)["reason"]
    assert f"more than {restore_window.WINDOW_DEFAULT_DAYS} days before" in reason
    assert restore_window.WINDOW_ENV in reason


@pytest.mark.parametrize("back", [2 * DAY, 3 * DAY, 8 * DAY + timedelta(hours=23)])
def test_a_moment_within_the_window_is_accepted_an_earlier_one_too(world, second_factor, isolated, back):
    """M2581: the proposal itself, an earlier point, and one at the window's edge — each restored, before it."""
    before = isolated - (back - 2 * DAY)
    doc = _ask(world, _card(), before=before.isoformat())
    assert _outcome(world, doc) == ("done", "")
    assert [c[0] for c in world["conn"].calls] == [VM]
    assert world["conn"].calls[0][1]["before_attack_time"] == before.astimezone(timezone.utc).isoformat()


def test_the_proposal_is_the_executors_never_the_requests(world, second_factor, isolated):
    """M2580: whatever the request carries — a moment just before now, a card it signed — the bound is the
    one the executor reads: the start of the incident. The same request, its moment moved before it, restores."""
    card = _card()
    late = _ask(world, card, before=_at(timedelta(minutes=30)))
    assert _outcome(world, late) == ("refused", "guard")
    ok = _ask(world, card, before=(isolated - timedelta(minutes=1)).isoformat())
    assert _outcome(world, ok) == ("done", "")
    assert len(world["conn"].calls) == 1


def test_the_window_is_the_executors_own_configuration(tmp_path, world, second_factor, isolated):
    """M2582: EREGION_RESTORE_WINDOW_DAYS=1 in the executor's environment — three days and a half before
    now (a day and a half before the start) is refused; a day and a half before now is accepted."""
    world["ex"].environ = {**world["ex"].environ, restore_window.WINDOW_ENV: "1"}
    card = _card()
    old = _ask(world, card, before=_at(3 * DAY + timedelta(hours=12)))
    assert _outcome(world, old) == ("refused", "guard")
    assert "more than 1 days before" in _receipt(world, old)["reason"]
    ok = _ask(world, card, before=_at(2 * DAY + timedelta(hours=12)))
    assert _outcome(world, ok) == ("done", "")


@pytest.mark.parametrize("value", ["0", "-1", "3651", "7d", "1.5", "seven", "٧"])
def test_a_window_that_is_not_one_is_refused_at_start(value):
    env = {rq.FLAG_ENV: "1", "AZURE_CLIENT_ID": "x", "AZURE_TENANT_ID": "y",
           restore_executor.CERTIFICATE_ENV: "/certs/restore.pem", restore_window.WINDOW_ENV: value}
    why = restore_executor.startup_refusal(env, reach=lambda: False)
    assert restore_window.WINDOW_ENV in why and "whole number of days" in why
    assert restore_window.window_days({restore_window.WINDOW_ENV: ""}) == restore_window.WINDOW_DEFAULT_DAYS
    assert restore_window.window_days({restore_window.WINDOW_ENV: " 30 "}) == 30


def test_a_proposal_that_cant_be_told_refuses_never_the_requests_moment(world, second_factor, monkeypatch):
    """The isolation's time without its zone (RTZ1): no proposal — refused, said; the request's moment
    is never taken in its place."""
    monkeypatch.setattr(restore_plan, "_isolation_state", lambda rid: {"isolated_at": "2026-12-01T08:00:00"})
    doc = _ask(world, _card(), before=_at(3 * DAY))
    assert _outcome(world, doc) == ("refused", "guard")
    assert world["conn"].calls == []
    assert "can't be told" in _receipt(world, doc)["reason"]


def test_a_proposal_that_raises_refuses(world, second_factor, monkeypatch):
    def boom(*a, **k):
        raise OSError("unreadable")
    monkeypatch.setattr(restore_plan, "proposed_moment", boom)
    doc = _ask(world, _card(), before=_at(timedelta(hours=1)))
    assert _outcome(world, doc) == ("refused", "guard")
    assert world["conn"].calls == []


def test_a_moment_refused_never_burns_the_operators_code(world, isolated):
    """The bounds come before the second factor: the code typed with a moment refused stays good — the
    same code, the moment corrected, restores once."""
    _draw()
    card = _card()
    code = _otp()
    bad = _ask(world, card, vm="vm-example-01", code=code, before=_at(timedelta(hours=1)))
    assert _outcome(world, bad) == ("refused", "guard")
    good = _ask(world, card, vm="vm-example-01", code=code, before=(isolated - DAY).isoformat())
    assert _outcome(world, good) == ("done", "")
    assert [c[0] for c in world["conn"].calls] == [VM]


def test_the_console_says_the_bounds_and_the_refusal_lands_on_the_card(world, isolated, monkeypatch):
    """The console states the window beside the field it leaves editable; it deposits a moment out of
    the bounds as typed — the executor refuses, and the card says why."""
    from eregion_console import api, restore_requests
    monkeypatch.setenv(rq.FLAG_ENV, "1")
    monkeypatch.setattr(api, "_RUNS", world["root"])
    monkeypatch.setattr(api, "_bg_restore", lambda *a: pytest.fail("the CLI's restore, with the queue on"))
    monkeypatch.setattr(restore_plan, "points_before", lambda *a, **k: [])
    world["ex"].pins = {"console": aq.load_service_key("console").public}
    _draw()
    card = _card()
    view = asyncio.run(api.restore_plan_view("vm-example-01", card["id"], ""))
    newest = isolated.astimezone(timezone.utc)
    assert view["before"] == newest.isoformat()
    assert newest.isoformat() in view["bounds"] and (newest - 7 * DAY).isoformat() in view["bounds"]
    assert "It judges, not this page" in view["bounds"]
    out = asyncio.run(api.action_restore("vm-example-01", {"escalation": card["id"], "before": _at(timedelta(hours=1)),
                                                           "vm": "vm-example-01", "code": _otp()}))
    assert out["status"] == "requested"
    world["ex"].poll()
    assert restore_requests.settle(root=world["root"], noted=api._note_restore_failure, done=api._restore_done) == 1
    assert "is after" in api._restore_failures()[card["id"]]["error"]
    assert world["conn"].calls == []
    monkeypatch.delenv(rq.FLAG_ENV)
    assert "bounds" not in asyncio.run(api.restore_plan_view("vm-example-01", card["id"], ""))
