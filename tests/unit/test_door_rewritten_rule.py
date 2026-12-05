"""ISO14 (#1707, R-E11): on a shared NSG, a rule of the door is judged on what it covered BEFORE a gesture as well
as after (docs/design/levee-probation.md §4.1). A rule rewritten away from the VM — a deny re-aimed elsewhere
opens it — counts by its old content; a rule deleted counts by its last content known before the deletion,
never by a list the isolation noted after it.

The old content, in this order, with no read more: the rule's earlier operations in the activity log already
read (the window), then the list the isolation noted (`nsg_rules_at_isolation`) when its listing began before
the gesture and inside the window. Unknown — nothing sure reached — counts (the prudent way). Read on the fake
Azure (tests/unit/fake_azure.py); oracles from the output: the actors of the door's facts, the lift's decision
that reads them (a signal into probation, or the card ``lift_door_open``), the card's text.
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from glorfindel import door_facts
from glorfindel.providers.azure.door_rules import LISTED_AT
from glorfindel.response.lift import door_verdict

from . import test_recovery_watch as rw
from .test_recovery_watch import _env  # noqa: F401 — the watch's world: its env, its clock, its cards quiet
from .fake_azure import nsg_id
from .test_door_facts import ADMIN, NOW, SINCE, THIRD, _at, _noted, _world, one_clock  # noqa: F401 — a fixture

WRITE = "Microsoft.Network/networkSecurityGroups/securityRules/write"
DELETE = "Microsoft.Network/networkSecurityGroups/securityRules/delete"
OPS = "66666666-6666-6666-6666-666666666666"            # a pipeline of the customer's, its rights on the NSG
UNTIL = _at(24 * 60).isoformat()
WAS = "covered the VM before it was rewritten"
UNKNOWN = "what it covered before this write is not known: it counts"
DELETED = "covered the VM before it was deleted"


def _body(dst: str) -> dict:
    return {"properties": {"direction": "Inbound", "access": "Deny", "sourceAddressPrefix": "*",
                           "destinationAddressPrefix": dst}}


def _rule(name: str) -> str:
    return nsg_id("rg-net", "nsg-subnet") + "/securityRules/" + name


def _landed(f) -> None:
    """The fake's log gives an event once its moment has passed: the read a day after the isolation."""
    f.clock = lambda: _at(23 * 60)


def _of(seen: dict, who: str) -> dict[str, set[str]]:
    """{rule name: the whys of its gestures} — the rules of the shared NSG `who` is said to have touched."""
    out: dict[str, set[str]] = {}
    for a in seen["actors"]:
        if who in a["ids"]:
            for g in a["gestures"]:
                out.setdefault(g["resource"].rsplit("/", 1)[-1], set()).add(g.get("why", ""))
    return out


# ── a write: its old content as well as its new ──────────────────────────────────────────────────

@pytest.mark.usefixtures("one_clock")
def test_a_deny_noted_at_the_isolation_then_rewritten_away_from_the_vm_counts():
    """The isolation noted `deny-web` aimed at the VM; a third party re-aims it at another address after: the
    deny no longer holds in front of the VM — a door. `to-api`, noted aimed elsewhere and rewritten elsewhere,
    is not one."""
    f, c, vm, n = _world()
    noted, _ = _noted(f, c, vm, [("to-api", 3000, "10.0.1.5"), ("deny-web", 3001, "10.0.1.4")])
    f.log(_rule("deny-web"), WRITE, caller=THIRD, at=_at(10), body=_body("10.0.9.9"))
    f.log(_rule("to-api"), WRITE, caller=THIRD, at=_at(11), body=_body("10.0.1.6"))
    _landed(f)
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"deny-web": {WAS}}


def test_an_earlier_write_in_the_window_is_the_content_before():
    """No list noted (the quarantine's path, or an isolation before LEV2): the rule's earlier write in the log
    read is what it held — the rewrite of a deny away from the VM counts, the one of a rule aimed elsewhere
    does not."""
    f, c, vm, n = _world()
    f.log(_rule("deny-web"), WRITE, caller=ADMIN, at=_at(-50), body=_body("10.0.1.4"))
    f.log(_rule("deny-web"), WRITE, caller=THIRD, at=_at(-40), body=_body("10.0.9.9"))
    f.log(_rule("to-api"), WRITE, caller=ADMIN, at=_at(-50), body=_body("10.0.1.5"))
    f.log(_rule("to-api"), WRITE, caller=THIRD, at=_at(-39), body=_body("10.0.1.6"))
    seen = c.observed_actors(vm, SINCE)
    assert _of(seen, THIRD) == {"deny-web": {WAS}}


def test_the_latest_earlier_operation_says_what_the_rule_held():
    """Aimed at the VM, then re-aimed elsewhere by the customer, then rewritten elsewhere by a third party:
    before the third party's write, the rule held the customer's content — no door. The customer's re-aim
    is one (it took a deny off the VM)."""
    f, c, vm, n = _world()
    f.log(_rule("deny-web"), WRITE, caller=ADMIN, at=_at(-50), body=_body("10.0.1.4"))
    f.log(_rule("deny-web"), WRITE, caller=ADMIN, at=_at(-45), body=_body("10.0.1.5"))
    f.log(_rule("deny-web"), WRITE, caller=THIRD, at=_at(-40), body=_body("10.0.9.9"))
    seen = c.observed_actors(vm, SINCE)
    assert _of(seen, THIRD) == {} and _of(seen, ADMIN) == {"deny-web": {"", WAS}}


@pytest.mark.usefixtures("one_clock")
def test_an_operation_older_than_the_list_never_takes_its_content_off():
    """ISO14 c1 (r1, finding 1): the latest content known before the gesture wins. The customer aimed
    `deny-web` elsewhere, then rewrote its NSG whole (its rules inline, an event on the NSG, not the rule:
    Terraform's `security_rule` blocks); the isolation noted `deny-web` aimed at the VM; a third party re-aims
    it away. The list, read after the older write, says what the rule held: the third party's write a door."""
    f, c, vm, n = _world()
    f.log(_rule("deny-web"), WRITE, caller=ADMIN, at=_at(-3000), body=_body("10.0.1.5"))
    f.log(nsg_id("rg-net", "nsg-subnet"), "Microsoft.Network/networkSecurityGroups/write", caller=ADMIN,
          at=_at(-2000))
    noted, _ = _noted(f, c, vm, [("deny-web", 3001, "10.0.1.4")])
    f.log(_rule("deny-web"), WRITE, caller=THIRD, at=_at(10), body=_body("10.0.9.9"))
    _landed(f)
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"deny-web": {WAS}}


@pytest.mark.usefixtures("one_clock")
def test_an_operation_in_the_lists_margin_takes_the_prudent_of_the_two():
    """ISO14 c1: a write landed within SKEW of the moment the list was read — which came first is not sure.
    The list says `deny-web` covered the VM, the write says it did not: the prudent of the two, it covered —
    the third party's re-aim afterwards counts."""
    f, c, vm, n = _world()
    noted, _ = _noted(f, c, vm, [("deny-web", 3001, "10.0.1.4")])
    f.log(_rule("deny-web"), WRITE, caller=ADMIN, at=_at(1), body=_body("10.0.1.5"))
    f.log(_rule("deny-web"), WRITE, caller=THIRD, at=_at(30), body=_body("10.0.9.9"))
    _landed(f)
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"deny-web": {WAS}}


@pytest.mark.usefixtures("one_clock")
def test_an_operation_at_the_margin_s_very_edge_still_takes_the_prudent_of_the_two():
    """ISO14 r2: a write landed exactly SKEW (120 s) after the list was read is still in the margin — the list,
    which says `deny-web` covered the VM, holds; the third party's re-aim afterwards counts."""
    f, c, vm, n = _world()
    noted, _ = _noted(f, c, vm, [("deny-web", 3001, "10.0.1.4")])
    f.log(_rule("deny-web"), WRITE, caller=ADMIN, at=_at(2), body=_body("10.0.1.5"))
    f.log(_rule("deny-web"), WRITE, caller=THIRD, at=_at(30), body=_body("10.0.9.9"))
    _landed(f)
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"deny-web": {WAS}}


@pytest.mark.usefixtures("one_clock")
def test_a_rule_of_another_form_in_a_sure_list_is_unknown_and_counts():
    """ISO14 c1 (r1, finding 2): absent from a sure list, the rule was not there; present but not a rule
    (a state of another form), what it held is unknown — the rewrite counts, never « it did not exist »."""
    f, c, vm, n = _world()
    f.log(_rule("to-api"), WRITE, caller=THIRD, at=_at(10), body=_body("10.0.1.6"))
    _landed(f)
    shared = n["shared"].lower()
    for odd in ("garbage", None, ["x"], 3):
        noted = {shared: {LISTED_AT: _at(-60).isoformat(), "to-api": odd}}
        seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
        assert _of(seen, THIRD) == {"to-api": {UNKNOWN}}, odd
    absent = {shared: {LISTED_AT: _at(-60).isoformat()}}
    assert _of(c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=absent), THIRD) == {}


def test_what_a_rule_held_before_unknown_counts():
    """Nothing sure before the write — no earlier operation read, no list — and it counts, said so: never
    « aimed elsewhere » on its new content alone."""
    f, c, vm, n = _world()
    f.log(_rule("to-api"), WRITE, caller=THIRD, at=_at(-40), body=_body("10.0.1.6"))
    assert _of(c.observed_actors(vm, SINCE), THIRD) == {"to-api": {UNKNOWN}}


def test_an_earlier_operation_not_known_to_have_landed_does_not_settle_it():
    """An earlier write only started (no `Succeeded` read), or failed: what the rule held after it is not
    sure — the walk goes on, and with nothing sure behind it, the rewrite counts."""
    f, c, vm, n = _world()
    f.log(_rule("to-api"), WRITE, ("Started",), caller=ADMIN, at=_at(-50), body=_body("10.0.1.5"))
    f.log(_rule("to-api"), WRITE, caller=THIRD, at=_at(-40), body=_body("10.0.1.6"))
    f.log(_rule("to-db"), WRITE, ("Started", "Failed"), caller=ADMIN, at=_at(-50), body=_body("10.0.1.4"))
    f.log(_rule("to-db"), WRITE, caller=THIRD, at=_at(-40), body=_body("10.0.1.6"))
    assert _of(c.observed_actors(vm, SINCE), THIRD) == {"to-api": {UNKNOWN}, "to-db": {WAS}}


@pytest.mark.usefixtures("one_clock")
def test_a_list_noted_after_the_write_is_not_what_the_rule_held_before_it():
    """The isolation listed the NSG after the write: its list holds the new content, not the old — unknown."""
    f, c, vm, n = _world()
    f.log(_rule("to-api"), WRITE, caller=THIRD, at=_at(-40), body=_body("10.0.1.5"))
    noted, _ = _noted(f, c, vm, [("to-api", 3000, "10.0.1.5")])
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"to-api": {UNKNOWN}}


@pytest.mark.usefixtures("one_clock")
def test_a_rule_created_after_the_isolation_listed_its_nsg_is_judged_on_its_content():
    """Absent from the list, written after it: it held nothing before — aimed elsewhere, it is not a door
    (never one gesture more than the fact)."""
    f, c, vm, n = _world()
    noted, _ = _noted(f, c, vm, [("to-api", 3000, "10.0.1.5")])
    f.log(_rule("new-to-api"), WRITE, caller=THIRD, at=_at(10), body=_body("10.0.1.5"))
    f.log(_rule("new-to-web"), WRITE, caller=THIRD, at=_at(11), body=_body("10.0.1.4"))
    _landed(f)
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"new-to-web": {""}}


@pytest.mark.usefixtures("one_clock")
def test_a_list_older_than_the_window_or_without_its_moment_is_not_read_as_sure():
    """The list's moment before the window's start (the writes between unseen), or not noted (a state written
    before ISO14): what the rule held before is unknown — it counts."""
    f, c, vm, n = _world()
    f.log(_rule("to-api"), WRITE, caller=THIRD, at=_at(10), body=_body("10.0.1.6"))
    _landed(f)
    shared = n["shared"].lower()
    rule = {"name": "to-api", "direction": "Inbound", "destination_address_prefix": "10.0.1.5"}
    for noted in ({shared: {LISTED_AT: (NOW - timedelta(days=30)).isoformat(), "to-api": rule}},
                  {shared: {"to-api": rule}}):
        assert _of(c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted), THIRD) == {"to-api": {UNKNOWN}}
    sure = {shared: {LISTED_AT: _at(-60).isoformat(), "to-api": rule}}
    assert _of(c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=sure), THIRD) == {}


# ── a deletion: its last content known before it ─────────────────────────────────────────────────

@pytest.mark.usefixtures("one_clock")
def test_a_rule_rewritten_to_cover_the_vm_then_deleted_counts():
    """The list noted `to-api` aimed elsewhere; rewritten in the window to cover the VM, then deleted: the
    deletion took off what covered the VM — its last content in the window, never the older list."""
    f, c, vm, n = _world()
    noted, _ = _noted(f, c, vm, [("to-api", 3000, "10.0.1.5")])
    f.log(_rule("to-api"), WRITE, caller=ADMIN, at=_at(10), body=_body("10.0.1.4"))
    f.log(_rule("to-api"), DELETE, caller=THIRD, at=_at(20))
    _landed(f)
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"to-api": {DELETED}}


@pytest.mark.usefixtures("one_clock")
def test_a_deletion_before_the_list_is_never_judged_on_it():
    """Deleted before the isolation (its content then covering the VM), written again aimed elsewhere, then
    listed: the list says what came after the deletion — what was deleted is unknown, and it counts."""
    f, c, vm, n = _world()
    f.log(_rule("to-api"), DELETE, caller=THIRD, at=_at(-30))
    f.log(_rule("to-api"), WRITE, caller=ADMIN, at=_at(-20), body=_body("10.0.1.5"))
    noted, _ = _noted(f, c, vm, [("to-api", 3000, "10.0.1.5")])
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    assert _of(seen, THIRD) == {"to-api": {"what it covered when deleted is not known: it counts"}}


# ── the cost, measured: a rule of the customer's rewritten every day, aimed elsewhere ────────────

def _daily(f, c, vm, body) -> dict:
    """A pipeline rewrites `to-api` every day, always aimed at another VM, `body` its request body as the log
    carries it (None: the log carries none); the isolation in between; a write an hour after it. OPS's
    gestures."""
    for day in range(6, 0, -1):
        f.log(_rule("to-api"), WRITE, caller=OPS, at=NOW - timedelta(days=day), body=body)
    noted, _ = _noted(f, c, vm, [("to-api", 3000, "10.0.1.5")])
    f.log(_rule("to-api"), WRITE, caller=OPS, at=_at(60), body=body)
    _landed(f)
    seen = c.observed_actors(vm, SINCE, until=UNTIL, rules_at_isolation=noted)
    return next((a for a in seen["actors"] if OPS in a["ids"]), {"gestures": []})


@pytest.mark.usefixtures("one_clock")
def test_a_rule_rewritten_every_day_away_from_the_vm_counts_once_when_the_log_carries_its_body():
    """With the request body in each event (an hypothesis, to measure on the bench: docs/banc-lev2.md, line
    11), only the pipeline's first write in the window — before the isolation, nothing sure behind it —
    counts; every later one has the one before it, and the isolation's list. One gesture (its Started and its
    Succeeded): its author, keeping its rights on the NSG, opens the door — the lift held, unless it is
    declared in `lift.expected_callers` (Jonathan's question, ISO14)."""
    f, c, vm, n = _world()
    ops = _daily(f, c, vm, _body("10.0.1.5"))
    assert [g["at"] for g in ops["gestures"]] == [(NOW - timedelta(days=6)).isoformat()] * 2
    assert {g["why"] for g in ops["gestures"]} == {UNKNOWN}


@pytest.mark.usefixtures("one_clock")
def test_a_rule_rewritten_every_day_without_a_body_in_the_log_counts_every_write():
    """ISO14 c1 (r1, finding 3): without the request body, what each write left is unknown — the one after
    it has nothing sure behind it, the isolation's list included (it says « not », an older unknown is not
    taken off): every write of the pipeline counts, after the isolation as well, unless its author is in
    `lift.expected_callers`."""
    f, c, vm, n = _world()
    ops = _daily(f, c, vm, None)
    assert len({g["at"] for g in ops["gestures"]}) == 7
    assert {g["why"] for g in ops["gestures"]} == {UNKNOWN}


# ── what the lift does with it, and what a human reads ───────────────────────────────────────────

def test_a_deny_re_aimed_by_a_third_party_keeping_its_rights_holds_the_lift():
    """The lift's rule on the facts: before ISO14 the rewrite was no gesture — the door closed, a lift into
    probation. Now its author, who keeps Owner, opens the door: no signal, the card `lift_door_open` says
    why, in English, the old content named."""
    f, c, vm = rw._world()
    shared = f.add_nsg("rg-net", "nsg-subnet")             # the subnet's NSG, another VM's as well
    f.add_subnet("rg-net", "vnet", "app", shared)
    rule = shared + "/securityRules/deny-ssh"
    f.log(rule, WRITE, caller="0f0f0f0f-0000-4000-8000-000000000002", at=rw._t(-180), body=_body("10.0.1.4"))
    f.log(rule, WRITE, caller=THIRD, at=rw._t(5), body=_body("10.0.9.9"))
    f.assign("/subscriptions/s", THIRD, "Owner")
    rw._isolated(f, c, vm)
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    f.clock = lambda: rw._t(50)                           # the log read after the restore
    signals, report = rw._pass(c)
    assert signals == [] and report and report[0]["outcome"] == "card", (signals, report)
    [card] = [e for e in rw._mine() if e["escalation_type"] == "lift_door_open"]
    assert THIRD in card["reason"] and WAS in card["reason"]


def test_a_deny_noted_at_the_isolation_re_aimed_after_an_older_write_holds_the_lift():
    """ISO14 c1 (r1, finding 1), the lift's side: the customer's pipeline aimed `deny-web` elsewhere, then
    rewrote the NSG whole; the isolation (by rules, the quarantine off) noted `deny-web` aimed at the VM; a
    third party keeping Owner re-aims it away. Before c1 the older write said « aimed elsewhere » and the
    lift went into probation; now the list, newer, says it covered: the card `lift_door_open`, no signal."""
    f, c, vm = rw._world()
    nsg = nsg_id("rg-app", "nsg-web")
    rule = nsg + "/securityRules/deny-web"
    f.log(rule, WRITE, caller=OPS, at=rw._t(-3000), body=_body("10.0.1.5"))
    f.log(nsg, "Microsoft.Network/networkSecurityGroups/write", caller=OPS, at=rw._t(-2000))
    f._put_rule(f.nsgs[nsg.lower()], {
        "name": "deny-web", "priority": 3001, "direction": "Inbound", "access": "Deny", "protocol": "Tcp",
        "source_address_prefix": "*", "destination_address_prefix": "10.0.1.4", "source_address_prefixes": None,
        "destination_address_prefixes": None, "source_port_range": "*", "destination_port_range": "9",
        "destination_port_ranges": None, "source_application_security_groups": None,
        "destination_application_security_groups": None, "description": None})
    c._quarantine_settings = lambda: (False, "")
    rw._isolated(f, c, vm)
    del c._quarantine_settings
    f.log(rule, WRITE, caller=THIRD, at=rw._t(5), body=_body("10.0.9.9"))
    f.assign("/subscriptions/s", THIRD, "Owner")
    rw._points(f, vm)
    rw._from_the_workstation(f, c, vm)
    f.clock = lambda: rw._t(50)                           # the log read after the restore
    signals, report = rw._pass(c)
    assert signals == [] and report and report[0]["outcome"] == "card", (signals, report)
    [card] = [e for e in rw._mine() if e["escalation_type"] == "lift_door_open"]
    assert THIRD in card["reason"] and WAS in card["reason"]


def _read(why: str) -> dict:
    gesture = {"at": NOW.isoformat(), "operation": WRITE, "kind": "nsg_rule", "status": "Succeeded",
               "resource": _rule("deny-web"), "covers": True, "why": why}
    return {"verdict": "seen", "since": SINCE, "until": UNTIL, "unreadable": [], "reads": [], "notes": [],
            "scopes": [], "actors": [{"ids": [THIRD], "role": "", "gestures": [gesture]}]}


def test_the_card_and_the_door_say_why_a_gesture_counts():
    """The isolation card's facts carry each gesture's why (the console writes it through its escape); the
    door's verdict names it beside the operation."""
    import json
    read = _read(WAS)
    read["actors"][0]["rights"] = {"verdict": "held", "held": [{"role": "Owner", "scope": "/subscriptions/s"}]}
    assert any(WAS in w for w in door_verdict(read)["why"])
    vm = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/web"
    door_facts.FACTS_DIR.mkdir(parents=True, exist_ok=True)
    door_facts._file(vm).write_text(json.dumps({**read, "resource_id": vm, "read_at": NOW.isoformat()}))
    [g] = door_facts.card_view(vm)["actors"][0]["gestures"]
    assert g["why"] == WAS


def test_the_page_and_the_terminal_write_the_why_through_their_escape(monkeypatch):
    """The page writes the why in its title through `_attr` (tests/unit/test_door_console.py holds the
    rest); `glorfindel door` prints it as text, Rich's markup escaped."""
    from pathlib import Path

    from click.testing import CliRunner

    import glorfindel.actions as actions
    from glorfindel.cli import cli
    js = (Path(__file__).resolve().parents[2] / "eregion_console/static/glorfindel.js").read_text()
    body = js.split("function _doorNote(s) {", 1)[1].split("\n}\n", 1)[0]
    assert "g.why" in body and 'title="${_attr(lines.join(' in body
    odd = "[red]" + WAS + "[/red]"

    class _Reader:
        def observed_actors(self, *a, **k):
            return _read(odd)

        def observed_rights(self, *a, **k):
            return {"verdict": "absent", "held": [], "reads": []}
    monkeypatch.setattr(actions, "AzureConnector", lambda dry_run=False: _Reader())
    vm = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/web"
    out = CliRunner().invoke(cli, ["door", vm])
    assert out.exit_code == 0, out.output
    assert odd in out.output
