"""LEV5b (#1662; docs/design/levee-probation.md, Codex 9): a configuration that can't be read at the gesture of a
human's lift is a door ``unreadable`` — never the server's older reading (``not_read``, ``closed``) lifted in one
click — by every path: the CLI (``release``, ``reset``, ``revert``, ``reset --from-azure``) and the queue
(``_do_release_isolation``, ``_do_reset``). The text of a door ``not_read`` says what is true in each of its
cases; a refusal whose door was read again at the gesture, and differs from the one confirmed — or, nothing
confirmed, from the server's, the console sending no door on ``closed`` or ``not_read`` (r1) — says the way out,
and only one that exists (the CLI; the configuration repaired; Verify on a card ``lift_door_open``).

The real plan of the lift (``human_lift.plan``: ``_plan`` then ``_judged``), a restore read and ended; every
identifier is made up; a throwaway HOME (the conftest); no Azure, no network, no model. Mutants M9977–M9982,
M9985–M9986 (scripts/mutants/LEV5b.py).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from click.testing import CliRunner

import eregion_core.action_queue as aq
from glorfindel import cli, escalations, gestures, human_lift, lift_door, lift_facts, lift_holds

from .test_lift_door import VM, _door_card, _isolated, _read
from .test_recovery_watch import VAULT

ENDED = {"job": {"name": "j-1", "status": "Completed", "start": "2026-12-01T11:00:00+00:00",
                 "end": "2026-12-01T11:30:00+00:00"}, "point": {"time": "2026-11-30T10:00:00+00:00"}}
RUNNING = {"job": {"name": "j-1", "status": "InProgress", "start": "2026-12-01T11:00:00+00:00"},
           "point": {"time": "2026-11-30T10:00:00+00:00"}}
NONE = {"job": None}
SECRET = "a tenant's own words, never copied"
AGAIN = "confirm the door read now with glorfindel's CLI (--door unreadable)"


class _Conn:
    """The cloud as the lift reads it: one restore of the VM (``restore``), its release and its sweep counted."""

    def __init__(self, restore: dict | None = None, **_):
        self.restore = ENDED if restore is None else restore
        self.released: list[str] = []

    def observed_restore(self, rid, since, vault="", vault_rg=""):
        return self.restore

    def release_isolation(self, rid):
        self.released.append(rid)
        return {"status": "released"}

    def sweep_vm_rules(self, rid, dry_run=False):
        return {"deleted": ["eregion-iso-deny"], "kept_perimeter": [], "failed": [], "lifts": ["eregion-iso-deny"],
                "note": ""}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", VAULT)
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)
    monkeypatch.setattr(lift_facts, "ports_plan", lambda c, rid: {"needed": False, "placed": True, "why": ""})


def _config_unreadable(monkeypatch) -> None:
    from glorfindel import config

    def bad():
        raise ValueError(SECRET)
    monkeypatch.setattr(config, "load_glorfindel_config", bad)


def _server(door: str) -> None:
    _isolated()
    if door == "closed":
        _read("closed", why=())
    assert lift_door.state(VM)["door"] == door


# ── 1. A configuration unread at the gesture: a door unreadable ─────────────────────────────────────────

@pytest.mark.parametrize("server", ["not_read", "closed"])
def test_a_configuration_unread_at_the_gesture_is_a_door_unreadable_never_the_servers(monkeypatch, server):
    _config_unreadable(monkeypatch)
    _server(server)
    p = human_lift.plan(_Conn(), VM)
    assert (p["restore"], p["door"], p["probation"]) == ("read", "unreadable", True), p
    assert p["door_why"] == [human_lift.CONFIG_UNREAD] and SECRET not in " ".join(p["door_why"])
    assert (p["verdict"] or {}).get("case") == 3                 # the rule holds every lift: before the door
    why = human_lift.door_refused(p, None, VM)
    assert why.startswith("the door reads unreadable now") and "could not be read" in why and SECRET not in why
    assert human_lift.door_refused(p, server, VM) and human_lift.door_refused(p, "unreadable", VM) == ""


@pytest.mark.parametrize("hold", ["a hold", "lift_human"])
def test_a_configuration_read_whole_and_a_readable_hold_read_the_door_past_it(monkeypatch, hold):
    """LEV5c (Q5 of 07/12): a VM held by a readable hold (case 3) — the door read past it, the hold kept; here the
    cloud answers no actors, so the door reads unreadable and one click is refused (before LEV5c: the server's
    ``not_read``, one click). Mutant M2530 (scripts/mutants/LEV5c.py)."""
    _server("not_read")
    if hold == "a hold":
        lift_holds.set_hold(VM, by="test", why="kept")
    else:
        real = lift_facts.config
        monkeypatch.setattr(lift_facts, "config", lambda: (real()[0], ["vm-*"], ""))
    p = human_lift.plan(_Conn(), VM)
    assert p["restore"] == "read" and p["door"] == "unreadable" and (p["verdict"] or {}).get("case") == 3, p
    assert human_lift.door_refused(p, None, VM).startswith("the door reads unreadable now")
    assert human_lift.door_refused(p, "unreadable", VM) == ""


def test_the_rule_judges_with_the_configuration_the_plan_read_once(monkeypatch):
    """One read: the configuration read at the plan is the rule's — never a second read that could differ."""
    calls = []
    real = lift_facts.config
    monkeypatch.setattr(lift_facts, "config", lambda: calls.append(1) or real())
    _server("not_read")
    human_lift.plan(_Conn(), VM)
    assert calls == [1]


def _cli(monkeypatch, conn):
    ran = []
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda dry_run=False: conn)
    monkeypatch.setattr(gestures, "release_needed", lambda c, rid, **_: True)
    monkeypatch.setattr(gestures, "reset_targets", lambda rid: ([{"resource_id": rid}], []))
    monkeypatch.setattr(human_lift, "engage", lambda rid, lift, by, fn, *a, **k: ran.append(lift.get("door"))
                        or {"status": "x", "failed": [], "deleted": [], "note": ""})
    monkeypatch.setattr(gestures, "reset_apply", lambda c, rid, i, b, say=None, lift=None, **_:
                        ran.append((lift or {}).get("door")) or [])
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    return ran


VERBS_CLI = [["release"], ["reset"], ["revert"], ["reset", "--from-azure"]]


@pytest.mark.parametrize("argv", VERBS_CLI)
@pytest.mark.parametrize("server", ["not_read", "closed"])
def test_the_cli_refuses_one_click_on_a_configuration_unread_and_lifts_with_door_unreadable(monkeypatch, argv,
                                                                                            server):
    _config_unreadable(monkeypatch)
    _server(server)
    ran = _cli(monkeypatch, _Conn())
    args = [argv[0], VM, *argv[1:]]
    r = CliRunner().invoke(cli.cli, [*args, "--yes"])
    said = " ".join(r.output.split())
    assert r.exit_code != 0 and ran == [], (argv, r.output)
    assert "the door reads unreadable now" in said and "--door unreadable" in said and SECRET not in said.split(
        "Error:")[-1], said
    r = CliRunner().invoke(cli.cli, [*args, "--yes", "--door", "unreadable"])
    assert ran == ["unreadable"], (argv, r.output)


def _queue(monkeypatch, conn):
    from glorfindel.queue_watch import QueueWatch
    monkeypatch.setattr(gestures, "release_needed", lambda c, rid, **_: True)
    monkeypatch.setattr(gestures, "reset_targets", lambda rid: ([{"resource_id": rid}], []))
    monkeypatch.setattr(gestures, "reset_apply", lambda c, rid, *a, **k: conn.released.append("reset") or [])
    monkeypatch.setattr(gestures, "released", lambda *a, **k: None)
    monkeypatch.setattr(human_lift, "prepare", lambda *a, **k: None)
    monkeypatch.setattr(human_lift, "after", lambda *a, **k: "")
    fake = SimpleNamespace(connector=conn, _settle=lambda *a, **k: None, _check=lambda *a, **k: None)
    return {"release_isolation": QueueWatch._do_release_isolation, "reset": QueueWatch._do_reset}, fake


def _req(verb: str, door: str):
    return SimpleNamespace(resource_id=VM, service="console", verb=verb, by={}, door=door)


@pytest.mark.parametrize("verb", ["release_isolation", "reset"])
@pytest.mark.parametrize("door", ["", "closed", "not_read"])
def test_the_queue_refuses_a_configuration_unread_unless_the_request_carries_unreadable(monkeypatch, verb, door):
    _config_unreadable(monkeypatch)
    _server("closed")
    conn = _Conn()
    do, fake = _queue(monkeypatch, conn)
    with pytest.raises(aq.Refused) as e:
        do[verb](fake, _req(verb, door), None, {})
    assert e.value.code == "guard" and "the door reads unreadable now" in str(e.value)
    assert SECRET not in str(e.value) and conn.released == []
    do[verb](fake, _req(verb, "unreadable"), None, {})
    assert conn.released


# ── 2. The text of a door not read, true in each of its cases ───────────────────────────────────────────

@pytest.mark.parametrize("case", ["no restore", "a restore running", "a restore unreadable"])
def test_the_text_of_a_door_not_read_is_true_in_each_of_its_cases(monkeypatch, case):
    """In each case the lift reads no door at its gesture and follows the server's ``not_read``: the text says
    when the door is read (a restore ended and judged), never that this lift reads it; a hold no longer keeps
    the door unread (LEV5c)."""
    _server("not_read")
    restore = {"no restore": NONE, "a restore running": RUNNING, "a restore unreadable": {"dry_run": True}}.get(
        case, ENDED)
    p = human_lift.plan(_Conn(restore), VM)
    assert not p.get("door") and human_lift.door_of(p, VM) == ("not_read", [], False), (case, p)
    said = lift_door.said(lift_door.state(VM))
    assert said == lift_door.NOT_READ_SAID
    assert "reads it at its gesture" not in said
    assert "when it judges a restore of the VM that has ended, its log's margin past" in said
    assert "only after a restore read and ended" in said and "held" not in said


def test_the_console_and_the_bot_show_the_text_of_a_door_not_read():
    from eregion_console import lift_view
    from glorfindel import bot_lift
    from glorfindel.response.lift import CARDS
    _server("not_read")
    assert lift_view.lift_of(VM)["said"] == lift_door.NOT_READ_SAID
    card = {"escalation_type": next(iter(CARDS.values())), "resource_id": VM}
    name, value = bot_lift.field(card)
    assert name == "Lift" and "the door is not read: the watch reads it when it judges a restore" in value
    assert lift_door.NOT_READ_SAID.isascii()


# ── 3. A refusal whose door was read again at the gesture says the way out ─────────────────────────────

@pytest.mark.parametrize("confirmed", ["closed", "not_read"])
def test_a_door_read_again_that_the_confirmation_did_not_name_says_the_way_out(monkeypatch, confirmed):
    _config_unreadable(monkeypatch)
    _server(confirmed)
    p = human_lift.plan(_Conn(), VM)
    why = human_lift.door_refused(p, confirmed, VM)
    assert f"the state confirmed ({confirmed}) is not the one read now" in why and AGAIN in why
    assert "--door unreadable" in why and "Nothing lifted" in why
    # the queue's words give way to the way out there too (the console reopened would confirm the same again)
    assert AGAIN in human_lift.door_refused(p, confirmed, VM, how="via the queue")


def test_a_refusal_on_the_servers_door_or_on_the_door_it_reads_keeps_its_words(monkeypatch):
    """No way out said where no door was read again: the server's door (the plan read none), or a door read now
    that is the server's own (the console confirms it, the caller's words say how)."""
    _server("closed")
    _read("open")                    # the server's door, its plan reading none: the confirmation reopened says it
    why = human_lift.door_refused({}, None, VM)
    assert why and "read now" not in why and "confirm it with --door open" in why
    why = human_lift.door_refused({}, "closed", VM, how="via the queue")
    assert why and "read now" not in why and "via the queue" in why
    _read("unreadable")              # read now as the server reads it: nothing confirmed, the caller's words
    lift = {"door": "unreadable", "door_why": [human_lift.CONFIG_UNREAD]}
    why = human_lift.door_refused(lift, None, VM, how="via the queue")
    assert why.startswith("the door reads unreadable now") and "via the queue" in why and AGAIN not in why


@pytest.mark.parametrize("server", ["closed", "not_read"])
@pytest.mark.parametrize("carried", ["", None])
def test_the_queue_says_the_way_out_when_the_console_sends_no_door(monkeypatch, server, carried):
    """r1: on the server's ``closed`` or ``not_read`` the console sends no door (``lift_card.js``, ``liftAsk``):
    the receipt says the way out — the CLI, then the configuration repaired — never the console again."""
    _config_unreadable(monkeypatch)
    _server(server)
    conn = _Conn()
    do, fake = _queue(monkeypatch, conn)
    req = _req("release_isolation", carried or "")
    if carried is None:
        del req.door                   # a request without the key
    with pytest.raises(aq.Refused) as e:
        do["release_isolation"](fake, req, None, {})
    said = str(e.value)
    assert e.value.code == "guard" and conn.released == [] and SECRET not in said
    assert f"the server's door ({server}) is not the one read now" in said and AGAIN in said, said
    assert human_lift.AGAIN_CONFIG in said and "Verify" not in said and "Nothing lifted" in said


@pytest.mark.parametrize("server", ["closed", "not_read"])
def test_the_cli_says_the_way_out_without_door(monkeypatch, server):
    _config_unreadable(monkeypatch)
    _server(server)
    ran = _cli(monkeypatch, _Conn())
    r = CliRunner().invoke(cli.cli, ["release", VM, "--yes"])
    said = " ".join(r.output.split())
    assert r.exit_code != 0 and ran == [] and AGAIN in said and "repair the lift's configuration" in said, said
    assert "Verify" not in said and SECRET not in said.split("Error:")[-1]


def test_verify_is_named_only_where_a_card_lift_door_open_waits(monkeypatch):
    """A door read again at the gesture by a rule read whole (no configuration to repair): Verify only on a
    card ``lift_door_open`` — without one, there is no Verify to press."""
    _server("closed")
    lift = {"door": "open", "door_why": ["x acted and keeps Owner"]}
    why = human_lift.door_refused(lift, None, VM)
    assert "the server's door (closed) is not the one read now" in why
    assert "confirm the door read now with glorfindel's CLI (--door open)" in why
    assert "Verify" not in why and "configuration" not in why
    _door_card()
    why = human_lift.door_refused(lift, "closed", VM)
    assert "the state confirmed (closed)" in why and human_lift.AGAIN_VERIFY in why and "configuration" not in why


def test_the_cli_and_the_queue_say_the_way_out(monkeypatch):
    _config_unreadable(monkeypatch)
    _server("closed")
    ran = _cli(monkeypatch, _Conn())
    r = CliRunner().invoke(cli.cli, ["release", VM, "--yes", "--door", "closed"])
    said = " ".join(r.output.split())
    assert r.exit_code != 0 and ran == [] and AGAIN in said and "--door unreadable" in said, said
    conn = _Conn()
    do, fake = _queue(monkeypatch, conn)
    with pytest.raises(aq.Refused) as e:
        do["release_isolation"](fake, _req("release_isolation", "closed"), None, {})
    assert AGAIN in str(e.value) and conn.released == []
