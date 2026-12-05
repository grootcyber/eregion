"""ISO9 (#1678, R-B06): a block held whose address became protected since — said on a card, never lifted alone.

The register of the isolation path (docs/design/registre-isolation.md, R-B06): the guard at the write
(`policy.blockable_ip`) judges an address once, when its block is written. An address put in `never_block`
after, or become the client's (a public IP the discovery read since), stayed blocked without a word. Now, at
each pass of the reassertion (glorfindel/reassert_protected.py):

- protected now: one card `protected_block` on the block's VM — its address, why, the lift by hand — with no
  button; the block held, never lifted by Glorfindel;
- once while the fact lasts: a second pass says nothing; a fact that changes replaces its card; an address no
  longer protected has its mark taken off (protected again, said again);
- glorfindel-config.yaml unreadable: nothing judged, no card, nothing lifted.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from eregion_core import action_queue
from glorfindel import config, escalations, readiness, reassert_protected
from glorfindel import client_network as cn
from glorfindel.actions import _load_block_entries, _save_block_state
from glorfindel.config import AutonomyConfig
from glorfindel.reassert import reassert_active
from glorfindel.response import policy

_RID = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm"
_IP = "203.0.113.9"
_IP2 = "198.51.100.20"
_ACT = AutonomyConfig(default="non_disruptive")


@pytest.fixture(autouse=True)
def _vm_is_ready():
    readiness.record_assessment(readiness._verdict("vm", []), _RID)


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    path = tmp_path / "glorfindel-config.yaml"
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    path.write_text("{}\n")
    return path


def _blocked(ip: str = _IP) -> None:
    _save_block_state("vm", ip, _RID, placements=[{"nsg_rg": "rg", "nsg_name": "nsg", "rule": "r"}],
                      threat_port=22)


def _connector():
    c = MagicMock()
    c.verify_isolation.return_value = {"verified": True}
    c.verify_block_ip.return_value = {"verified": True}
    return c


def _cards(status: str = "pending") -> list[dict]:
    return [e for e in escalations.all_escalations() if e.get("escalation_type") == reassert_protected.CARD_TYPE
            and e.get("status") == status]


def _pass(c=None) -> list[dict]:
    return [r for r in reassert_active(c or _connector(), _ACT) if r.get("outcome") == "protected"]


def _client_owns(ip: str) -> None:
    """The discovery read `ip` as a public IP of the client's NAT gateway."""
    cn.save({"public_ips": [{"id": "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/"
                                   "publicIPAddresses/pip-nat", "address": ip, "kind": "nat_gateway",
                             "attached_to": "nat-egress"}]}, datetime.now(timezone.utc))


def _no_lift(c) -> None:
    c.unblock_ip.assert_not_called()
    c.remove_block.assert_not_called()
    assert [e["ip"] for e in _load_block_entries(_RID)] == [_IP]


def test_never_block_added_after_the_block_is_said_once_and_nothing_lifted(cfg_file):
    """M293, M294: `never_block` written after the block — one card on two passes, its text says the range and the
    lift by hand; the block stays; the card has no button."""
    _blocked()
    c = _connector()
    assert _pass(c) == [] and _cards() == []                          # an Internet address: nothing to say
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    [said] = _pass(c)
    assert said["ip"] == _IP and said["vm"] == "vm"
    [card] = _cards()
    assert card["resource_id"] == _RID and card["action"] == "none" and card["severity"] == "high"
    assert card["action_params"] == {"ip": _IP}
    assert f"{_IP}/32" in card["reason"] and "never_block" in card["reason"]
    assert f"glorfindel unblock {_IP} rg/vm --yes" in card["reason"]
    assert "never lifts a block alone" in card["reason"]
    assert action_queue.proposed_verbs(card) == frozenset()          # no button: a human lifts it by hand
    assert _load_block_entries(_RID)[0][reassert_protected.MARK] == f"{policy.NEVER_BLOCK} {_IP}/32"
    assert _pass(c) == [] and len(_cards()) == 1                     # the same fact: said once
    _no_lift(c)


def test_an_address_become_the_clients_is_said(cfg_file):
    """A public IP the discovery read since: the client's network, said with what it is."""
    _blocked()
    _client_owns(_IP)
    [said] = _pass()
    assert policy.CLIENT in _load_block_entries(_RID)[0][reassert_protected.MARK]
    [card] = _cards()
    assert f"{_IP}/32" in card["reason"] and policy.CLIENT in card["reason"]


def test_the_card_is_in_english_what_declares_the_range_left_out(cfg_file):
    """Review r1: the card's sentence in English — the source of the range, written in French by the layers (« IP
    publique de la passerelle NAT nat-egress », « réseau nommé « … » »), stays out of it."""
    _blocked()
    _client_owns(_IP)
    _pass()
    [card] = _cards()
    source = policy.protection(_IP).source
    assert source and source not in card["reason"]
    assert not any(word in card["reason"] for word in ("passerelle", "réseau nommé", "plage privée", "livrée"))
    assert card["reason"].startswith(f"The block of {_IP} on vm is held, but {_IP} is now a protected address "
                                     f"({_IP}/32, {policy.CLIENT})")


def test_a_fact_that_changes_replaces_its_card(cfg_file):
    """Another range: its card again, which replaces the one before — one pending, never two."""
    _blocked()
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    _pass()
    [first] = _cards()
    cfg_file.write_text("never_block: [203.0.113.0/24]\n")
    assert len(_pass()) == 1
    [card] = _cards()
    assert card["id"] != first["id"] and "203.0.113.0/24" in card["reason"]
    [closed] = _cards("resolved")
    assert closed["id"] == first["id"] and "protection of its address changed" in closed["resolution"]


def test_no_longer_protected_takes_the_mark_off_and_protected_again_is_said_again(cfg_file):
    _blocked()
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    _pass()
    cfg_file.write_text("{}\n")
    assert _pass() == []
    assert not _load_block_entries(_RID)[0].get(reassert_protected.MARK)
    [card] = _cards()                                 # its card left to the human: a block still held
    escalations.resolve(card["id"], "seen")
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    assert len(_pass()) == 1 and len(_cards()) == 1


def test_an_unreadable_config_judges_nothing_and_lifts_nothing(cfg_file, caplog):
    """glorfindel-config.yaml unreadable: no card, the marks as they are, nothing lifted — said in the log."""
    _blocked()
    cfg_file.write_text("never_block: [ :\n")
    c = _connector()
    assert _pass(c) == [] and _cards() == []
    assert "glorfindel-config.yaml unreadable" in caplog.text
    _no_lift(c)


def test_a_card_not_written_leaves_no_mark(cfg_file, monkeypatch):
    """A card that can't be written (a full disk): no mark, the pass going on — said at the next pass."""
    _blocked()
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    full = [True]
    record = escalations.record

    def once_full(**kw):
        if full.pop() if full else False:
            raise OSError("No space left on device")
        return record(**kw)
    monkeypatch.setattr(escalations, "record", once_full)
    assert _pass() == []                                              # the pass goes on, nothing said
    assert not _load_block_entries(_RID)[0].get(reassert_protected.MARK)
    assert len(_pass()) == 1 and len(_cards()) == 1                   # said at the next pass


def _two_blocks_protected(cfg_file) -> None:
    _blocked()
    _blocked(_IP2)
    cfg_file.write_text(f"never_block: [{_IP}/32, {_IP2}/32]\n")


def _settled(monkeypatch) -> list[bool]:
    from glorfindel import reassert_skipped
    settled: list[bool] = []
    settle = reassert_skipped.settle
    monkeypatch.setattr(reassert_skipped, "settle", lambda *a, **kw: (settled.append(True), settle(*a, **kw))[1])
    return settled


def test_a_judgement_that_fails_fails_alone_the_pass_goes_on(cfg_file, monkeypatch, caplog):
    """M312 (review r1): the judgement of the first block raises an error nobody foresaw — said in the log; the
    second block reasserted and judged all the same (its card said), the pass gone to its end."""
    _two_blocks_protected(cfg_file)
    settled = _settled(monkeypatch)
    protection, first = policy.protection, [True]

    def broken(*a, **kw):
        if first and first.pop():
            raise ValueError("an error nobody foresaw")
        return protection(*a, **kw)
    monkeypatch.setattr(policy, "protection", broken)
    c = _connector()
    said = _pass(c)                                                  # the pass ends: nothing raised
    assert len(said) == 1 and len(_cards()) == 1                     # the other block judged, its card said
    assert sorted(call.args[0] for call in c.verify_block_ip.call_args_list) == sorted([_IP, _IP2])
    assert settled == [True]
    assert "reassert: protected judge failed" in caplog.text and "an error nobody foresaw" in caplog.text
    assert sorted(e["ip"] for e in _load_block_entries(_RID)) == sorted([_IP, _IP2])     # nothing lifted


def test_two_blocks_protected_without_an_error_both_said(cfg_file, monkeypatch, caplog):
    """The witness of M312: the same two blocks, no error — both reasserted, both said, nothing in the log."""
    _two_blocks_protected(cfg_file)
    settled = _settled(monkeypatch)
    c = _connector()
    assert len(_pass(c)) == 2 and len(_cards()) == 2
    assert sorted(call.args[0] for call in c.verify_block_ip.call_args_list) == sorted([_IP, _IP2])
    assert settled == [True]
    assert "protected judge failed" not in caplog.text


@pytest.mark.parametrize("layer,entry,refused", [
    (policy.PLATFORM, "168.63.129.16/32", True),
    (policy.NEVER_BLOCK, "203.0.113.9/32", True),
    (policy.EXPECTED, "10.0.0.0/8", True),
    (policy.CLIENT, "10.0.0.0/8", True),
    (policy.EXPOSED, "198.51.100.0/28", False),
    ("", "", False),
])
def test_the_reassertion_judges_by_the_rule_of_the_guard_at_the_write(layer, entry, refused):
    """M295: one rule, `policy.refuses_block`, read by the write and by the reassertion."""
    held = policy.Protection(entry=entry, layer=layer, source="s")
    assert policy.refuses_block(held) is refused
    assert bool(reassert_protected.fact(held)) is refused


# ── ISO9b (#1701, point 1): a block of the exposed zone is lifted at its deadline — its card says it, and is closed
# then ──────────────────────────────────────────────────────────────────────────────────────────────────────────

_ZONE = "203.0.113.0/26"
_OTHER_VM = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-other"


def _exposed_block(deadline: datetime, holder: str = "") -> None:
    """A block of the exposed zone (SEC2c): its mark as `exposed_zone.mark` writes it."""
    from glorfindel.actions import _update_block_entry
    from glorfindel.exposed_zone import EXPIRY_S
    _blocked()
    _update_block_entry(_RID, _IP, exposed={"zone": _ZONE, "source": "zone exposée",
                                            "at": (deadline - timedelta(seconds=EXPIRY_S)).isoformat(),
                                            "expires_at": deadline.isoformat(), "holder": holder})


def _lifting():
    c = _connector()
    c.unblock_ip.return_value = {"status": "unblocked"}
    return c


def test_the_card_of_a_block_of_the_exposed_zone_says_its_deadline(cfg_file):
    """M329 (ISO9b, point 1): an address of a block of the exposed zone, protected since — its card says the
    deadline the expiry (SEC2c) lifts it at, read from the entry; never « never lifts a block alone »."""
    deadline = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(hours=3)
    _exposed_block(deadline)
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    [said] = _pass()
    [card] = _cards()
    when = deadline.isoformat()[:16].replace("T", " ")
    assert f"exposed zone {_ZONE}" in card["reason"] and f"lifted alone at {when} UTC" in card["reason"]
    assert "never lifts a block alone" not in card["reason"]
    assert f"glorfindel unblock {_IP} rg/vm --yes" in card["reason"]
    assert said["detail"] == card["reason"]


def test_an_unreadable_deadline_is_said_as_the_next_pass(cfg_file):
    """A deadline that can't be read is lifted at the next pass (`exposed_blocks.due`): the card says so, never the
    value it could not read, nor a zone that is no range."""
    from glorfindel.actions import _update_block_entry
    _exposed_block(datetime.now(timezone.utc))
    entry = _load_block_entries(_RID)[0]
    _update_block_entry(_RID, _IP, exposed=dict(entry["exposed"], expires_at="<b>soon</b>", zone="<i>z</i>"))
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    _pass()
    [card] = _cards()
    assert "deadline unreadable" in card["reason"] and "at the next pass" in card["reason"]
    assert "<b>" not in card["reason"] and "<i>" not in card["reason"]


@pytest.mark.parametrize("trigger", ["deadline", "holder"])
def test_the_lift_at_the_deadline_closes_the_card_with_its_reason(cfg_file, trigger):
    """M330 (ISO9b, point 1): the expiry of SEC2c unchanged — the block lifted at its deadline, or as soon as the
    address passes to another VM; the card of its protected address, pending, closed with the reason; the lift's
    own card says it."""
    from glorfindel import exposed_blocks
    now = datetime.now(timezone.utc)
    deadline = now + (timedelta(seconds=-1) if trigger == "deadline" else timedelta(hours=3))
    _exposed_block(deadline, holder="" if trigger == "deadline" else _RID.lower())
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    assert len(_pass()) == 1
    if trigger == "holder":
        cn.save({"vnets": [], "public_ips": [], "prefixes": [], "frontends": [], "unread": [],
                 "nics": [{"id": "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/"
                                 "networkInterfaces/nic-other", "vm": _OTHER_VM, "forwarding": False,
                           "private_ips": [_IP]}]}, now)
    c = _lifting()
    [r] = exposed_blocks.expiry_pass(c, now)
    assert r["outcome"] == "lifted"
    c.unblock_ip.assert_called_once_with(_IP, _RID)                  # SEC2c's expiry: unchanged
    assert _cards() == []
    [closed] = _cards("resolved")
    words = "Lifted at its exposed-zone deadline" if trigger == "deadline" else "address passed to another VM"
    assert words in closed["resolution"]
    [lifted] = [e for e in escalations.pending() if e["escalation_type"] == exposed_blocks.LIFTED_TYPE]
    assert "Its address said protected since" in lifted["reason"]


def test_a_holder_named_deadline_closes_the_card_as_a_change_of_holder(cfg_file):
    """M334 (ISO9b, the review r1, finding 3): the cause of the lift told by its value, never searched in the text
    — the address passed to a VM the discovery read as `vm-deadline-01`, its deadline 3 h away: the card closed
    as a change of holder, never « at its exposed-zone deadline »."""
    from glorfindel import exposed_blocks
    now = datetime.now(timezone.utc)
    _exposed_block(now + timedelta(hours=3), holder=_RID.lower())
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    assert len(_pass()) == 1
    cn.save({"vnets": [], "public_ips": [], "prefixes": [], "frontends": [], "unread": [],
             "nics": [{"id": "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/networkInterfaces/nic-d",
                       "vm": "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/"
                             "vm-deadline-01", "forwarding": False, "private_ips": [_IP]}]}, now)
    [r] = exposed_blocks.expiry_pass(_lifting(), now)
    assert r["outcome"] == "lifted" and "vm-deadline-01" in r["why"]
    [closed] = _cards("resolved")
    assert closed["resolution"].startswith("Lifted by the exposed zone's expiry: the address passed to another VM")
    assert "exposed-zone deadline" not in closed["resolution"]


def test_the_lift_never_reopens_a_card_acknowledged(cfg_file):
    """A card the human acknowledged stays as the human left it: the lift closes the pending ones alone."""
    from glorfindel import exposed_blocks
    now = datetime.now(timezone.utc)
    _exposed_block(now - timedelta(seconds=1))
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    _pass()
    [card] = _cards()
    escalations.resolve(card["id"], "seen by a human")
    [r] = exposed_blocks.expiry_pass(_lifting(), now)
    assert r["outcome"] == "lifted"
    [closed] = _cards("resolved")
    assert closed["resolution"] == "seen by a human" and _cards() == []


# ── ISO9b (#1701, point 3): a list of the client's network of a wrong shape ─────────────────────────────────────

@pytest.mark.parametrize("shape", [{"public_ips": 42}, {"vnets": [{"name": "v", "prefixes": 7}]},
                                   {"vnets": "10.0.0.0/8"},
                                   # M333 (the review r1, finding 2): the shape right, the values not.
                                   {"public_ips": [{"address": "198.51.100.9", "kind": ["nic"]}]},
                                   {"unread": [{"key": "vnets", "what": "VNets", "error": "429"}],
                                    "kept": {"vnets": 5}}])
def test_a_network_list_of_a_wrong_shape_keeps_never_block_judged(cfg_file, shape, caplog):
    """M332 (ISO9b, point 3): the list of the client's network, JSON but of a wrong shape — the literal
    `never_block` of glorfindel-config.yaml judged all the same, its card said; nothing says glorfindel-config.yaml
    unreadable."""
    _blocked()
    cfg_file.write_text(f"never_block: [{_IP}/32]\n")
    cn._STORE.parent.mkdir(parents=True, exist_ok=True)
    cn._STORE.write_text(json.dumps({"read_at": datetime.now(timezone.utc).isoformat(), **shape}))
    assert len(_pass()) == 1 and len(_cards()) == 1
    assert "glorfindel-config.yaml unreadable" not in caplog.text
