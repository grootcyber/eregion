"""ISO28 (#1738): the fact « the same address in another VNet » kept — R-A08, after ISO7a.

ISO7a (tests/unit/test_fallback_said.py) reads it once, after the fallback's deny bounded to web's addresses is
written on an NSG another VNet shares, and says it on the isolation's outcome, the notification, the
`verification_failed` card of the autonomous path and the journal. It kept it nowhere: what read afterwards
forgot it. Each path here, red on main:
- the isolation state (`isolation/<vm>.json`) keeps it, by its existing write: the VMs named, the other's VNet;
  « not known » when the listing is refused. A state without it (before ISO28) reads as before; a field of
  another form reads « not known », never « no other VM »; the lift takes it with the state;
- the approval (`approval.verify_approved`, the one check of the console's click, the signed queue's replay,
  the breaker's and the CLI's) says it in its answer and on the card that follows — the `verification_failed`
  card, the breaker's `autonomous_action` card — in ISO7a's words;
- the reassertion's put-back says it again on its card, read in the state, once per put-back;
- the console's isolation tile carries it (`/api/state`, the chip « ⚠ same address »), escaped.
Nothing here writes more to Azure than main: the placement unchanged (Q13), no rule more, none taken off.

On the in-memory Azure (tests/unit/fake_azure.py): no cloud call, no model call (A0: the cards, the state
written, the answer, the page — never a marker of the code).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from glorfindel import actions, escalations
from tests.unit import js_engine

from .fake_azure import FakeAzure, _rule_record, key, nic_id, vm_id
from .test_fallback_said import WEB, _rules, _twin_world, _vnet_allow, _watch_pass

TWIN = vm_id("rg-app2", "twin")
STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"


def _state() -> dict:
    return actions._load_isolation_state(WEB) or {}


def _rewrite_state(**fields) -> None:
    """The state as an earlier version, or another hand, left it: written as the state's writer writes."""
    s = {k: v for k, v in _state().items() if k not in ("same_address", "same_address_unread")}
    actions._save_isolation_state(WEB, {**s, **fields})


def _tile_note(client) -> str:
    [res] = [r for r in client.get("/api/state").json()["resources"] if r["resource_id"] == WEB]
    [iso] = [s for s in res["states"] if s["type"] == "isolated"]
    return iso["same_address_note"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from .console_client import console
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runs").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return console()


# ── the isolation state keeps it ─────────────────────────────────────────────────────────────────────────────────────

def test_the_state_keeps_the_same_address_both_vms_and_the_vnet(monkeypatch):
    """Isolated by the fallback behind nsg-subnet, which governs twin's subnet in vnet-twin: the state holds twin,
    its NIC, the address, the NSG and its VNet — on main, the outcome said it and the state forgot it."""
    f, c = _twin_world(monkeypatch)
    out = c.isolate_vm(WEB)
    [kept] = _state()["same_address"]
    assert kept == {"ip": "10.0.0.4", "nsg": "rg-net/nsg-subnet", "nic": "twin-nic", "vm": "twin", "for": "web-nic",
                    "vnet": "vnet-twin"}
    assert "same_address_unread" not in _state()
    assert "(vnet-twin)" in out["same_address_note"]                       # its VNet, on the outcome too


def test_the_state_keeps_not_known_when_the_listing_is_refused(monkeypatch):
    f, c = _twin_world(monkeypatch)

    def refused():
        raise RuntimeError("(AuthorizationFailed) networkInterfaces: the client does not have authorization")
    monkeypatch.setattr(f.network.network_interfaces, "list_all", refused)
    c.isolate_vm(WEB)
    [why] = _state()["same_address_unread"]
    assert "AuthorizationFailed" in why and "rg-net/nsg-subnet" in why
    assert "same_address" not in _state()


def test_no_other_vnet_keeps_nothing(monkeypatch):
    """The witness: nothing behind the NSG in another VNet — the state as on main, no field."""
    f, c = _twin_world(monkeypatch, twin=False)
    c.isolate_vm(WEB)
    s = _state()
    assert s["placements"] and "same_address" not in s and "same_address_unread" not in s


def test_a_state_without_the_fields_reads_as_before(monkeypatch, client):
    """A state an earlier version wrote: no field — the tile says nothing, as on main."""
    f, c = _twin_world(monkeypatch)
    c.isolate_vm(WEB)
    _rewrite_state()
    assert _tile_note(client) == ""


@pytest.mark.parametrize("fields", [
    {"same_address": "twin"},
    {"same_address": [{"vm": "twin"}]},
    {"same_address": [{"ip": 4, "nsg": "n", "nic": "c", "vm": "twin", "for": "f"}]},
    {"same_address": None},
    {"same_address": {}},
    {"same_address_unread": "refused"},
    {"same_address_unread": [None]},
    {"same_address": [], "same_address_unread": 3},
])
def test_a_field_of_another_form_reads_not_known_never_nobody(monkeypatch, client, fields):
    """Written by another hand or another version: never « no other VM » — « not known », the state named."""
    f, c = _twin_world(monkeypatch)
    c.isolate_vm(WEB)
    _rewrite_state(**fields)
    note = _tile_note(client)
    assert "is not known" in note and "isolation state" in note and "web" in note


def test_the_lift_takes_the_fact_with_the_state(monkeypatch, client):
    """The legitimate lift goes through: our rules off, the state gone, its fact with it — nothing left to say."""
    f, c = _twin_world(monkeypatch)
    c.isolate_vm(WEB)
    assert _state()["same_address"]
    assert c.release_isolation(WEB)["status"] == "released"
    assert actions._load_isolation_state(WEB) is None
    assert not [n for g in f.nsgs.values() for n in g["rules"] if n.startswith("glorfindel-")]
    assert not [r for r in client.get("/api/state").json()["resources"] if r["resource_id"] == WEB]


# ── the approval carries it ─────────────────────────────────────────────────────────────────────────────────────────

def test_an_approved_isolation_says_it_in_its_answer_and_its_record(monkeypatch):
    """The console's click, the queue's replay, the CLI: the one check after. Its answer (the console's toast, the
    queue's receipt) names twin in ISO7a's words; the feed's record too."""
    from glorfindel import approval
    f, c = _twin_world(monkeypatch)
    out = c.isolate_vm(WEB)
    recorded = []
    v = approval.verify_approved(c, {"id": "e1"}, "isolate_vm", WEB, out,
                                 record=lambda a, r, o: recorded.append(o))
    assert v["same_address_note"] == out["same_address_note"]
    assert "twin" in v["same_address_note"] and "web" in v["same_address_note"]
    assert recorded[0]["same_address_note"] == out["same_address_note"]


def test_an_approved_isolation_whose_check_fails_says_it_on_its_card(monkeypatch):
    """An allow of VirtualNetwork before the deny: the check fails, the card `verification_failed` of the approval
    names twin too — as the autonomous path's card does (ISO7a). On main, the error alone."""
    from glorfindel import approval
    f, c = _twin_world(monkeypatch)
    nsg = f.nsgs[key(f.subnets[key(f.nics[key(nic_id("rg-app1", "web-nic"))]["subnet"])]["nsg"])]
    for r in (_vnet_allow("Inbound"), _vnet_allow("Outbound")):
        FakeAzure._put_rule(nsg, _rule_record(r))
    out = c.isolate_vm(WEB)
    v = approval.verify_approved(c, {"id": "e1"}, "isolate_vm", WEB, out)
    assert v["verified"] is False
    [card] = [e for e in escalations.pending() if e.get("escalation_type") == "verification_failed"]
    assert out["same_address_note"] in card["reason"] and "twin" in card["reason"]


def test_a_block_approved_says_nothing_of_it(monkeypatch):
    """The witness: another action's answer carries no such note."""
    from glorfindel import approval
    f, c = _twin_world(monkeypatch)
    v = approval.verify_approved(c, {"id": "e1"}, "release_isolation", WEB,
                                 {"status": "released", "same_address_note": "stray"})
    assert "same_address_note" not in v


def test_the_breakers_replay_says_it_on_its_executed_card(monkeypatch):
    """A card the breaker held, given back by a human: the isolation replayed, verified — its card
    `autonomous_action` names twin in its reason and its note, as the autonomous card does."""
    from glorfindel import action_breaker
    f, c = _twin_world(monkeypatch)
    out = {k: v for k, v in c.isolate_vm(WEB).items() if k != "drain"}      # its sessions cut: the check holds
    said = []
    action_breaker._settled(c, {"id": "held1", "signal_id": "sig1"}, "isolate_vm", WEB, "", out, said.append)
    [card] = [e for e in escalations.pending() if e.get("escalation_type") == escalations.EXECUTED_TYPE]
    assert out["same_address_note"] in card["reason"]
    assert card["executed"]["note"] == out["same_address_note"]


# ── the reassertion says it again ───────────────────────────────────────────────────────────────────────────────────

def _take_ours_off(f: FakeAzure) -> None:
    for g in f.nsgs.values():
        for n in [n for n in g["rules"] if n.startswith("glorfindel-")]:
            del g["rules"][n]


def _put_back_cards() -> list[dict]:
    return [e for e in escalations.all_escalations()
            if e.get("action") == "isolate_vm" and "put back" in str(e.get("reason") or "")]


def test_the_put_back_says_it_again_once(monkeypatch):
    """Our pair taken off web's NSG (a hand, an apply): the reassertion puts it back once — the same deny cuts twin
    again — and its card says it, read in the state that put-back wrote. The next pass, the isolation in place:
    no new card, nothing said again. The placement as ISO7a's: one pair, on nsg-subnet."""
    f, c = _twin_world(monkeypatch)
    c.isolate_vm(WEB)
    _take_ours_off(f)
    _watch_pass(c)
    [card] = _put_back_cards()
    assert "twin" in card["reason"] and "10.0.0.4" in card["reason"] and "vnet-twin" in card["reason"]
    assert _state()["same_address"][0]["vm"] == "twin"
    before = _rules(f)
    _watch_pass(c)
    assert len(_put_back_cards()) == 1 and _rules(f) == before
    ours = {(k.rsplit("/", 1)[-1], n) for k, g in f.nsgs.items() for n in g["rules"] if n.startswith("glorfindel-")}
    assert len(ours) == 2 and {k for k, _ in ours} == {"nsg-subnet"}


def test_a_put_back_with_no_other_vnet_says_nothing_of_it(monkeypatch):
    """The witness: no other VNet behind the NSG — the put-back's card as on main."""
    f, c = _twin_world(monkeypatch, twin=False)
    c.isolate_vm(WEB)
    _take_ours_off(f)
    _watch_pass(c)
    [card] = _put_back_cards()
    assert "same address" not in card["reason"] and "another VNet" not in card["reason"]


# ── the console's tile ──────────────────────────────────────────────────────────────────────────────────────────────

def test_the_console_tile_carries_it(monkeypatch, client):
    f, c = _twin_world(monkeypatch)
    out = c.isolate_vm(WEB)
    assert _tile_note(client) == out["same_address_note"]


HOSTILE = '<img src=x onerror="alert(1)">"twin'


def _chip(note: str) -> str:
    js = (STATIC / "glorfindel.js").read_text(encoding="utf-8")
    start = js.index("  if (s.same_address_note) {")
    block = js[start:js.index("\n  }\n", start) + 4]
    return js_engine.run(js_engine.take(js, "_attr") + "function chip(s) { let out = '';\n" + block
                         + "return out; }\n" + f"emit(chip({json.dumps({'same_address_note': note})}));")


def test_the_chip_says_it_escaped():
    """The VM's name comes from Azure: the chip's title holds it escaped, never a tag of the page."""
    html = _chip(HOSTILE)
    assert "⚠ same address" in html
    assert "<img" not in html and "&lt;img" in html
    assert re.search(r'title="[^"]*&quot;twin"', html)
    assert _chip("") == ""
