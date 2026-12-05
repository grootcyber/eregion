"""ISO26 (#1735, R-C08): what the unblock keeps on purpose has a card of its own; the lift by expiry no longer
says it « failed » nor tries it again every minute.

The world of I4A and I4B on the in-memory Azure (tests/unit/fake_azure.py): web blocks an address of the
Internet; someone turns the block's inbound rule into an allow; web's NIC takes another address, and a new
VM, api, the one web had — the turned rule now opens api to the address. Taken off, api would lose that flow:
the guard of I4B keeps it (`turned._held_by_turned`), and that does not change. Then the block expires (BLK1).

On main, each pass (about every minute) said the lift « failed », read the subscription's NSGs again, tried a
deletion again and wrote a line of the trace; the card advised `glorfindel unblock`, which gives the same
partial lift, and quoted the guard's « la remettre en refus ». The oracles: the cards written, the trace, the
reads and writes of the in-memory Azure, the block's entry, api's flows — never a marker of the code. Every
identifier is made up (repository public). No Azure, no model.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from glorfindel import internet_blocks, internet_lift, vm_notices

from . import test_internet_blocks as _base
from .fake_azure import key, nic_id, nsg_id, open_flows, vm_id
from .test_action_queue_watch import _ask, _receipt, make_world
from .test_internet_blocks import A, B, WEB, WEEK, _blocked_at, _entry, _set_blocked_at, _trace

azure, cfg_file, store = _base.azure, _base.cfg_file, _base.store
PROBES = (("in", A, 22), ("in", A, 443), ("out", A, 443))


def _turned(f, nsg, rg="rg-app", nic="web-nic") -> tuple[str, str]:
    """The block's inbound rule turned into an allow, web's NIC moved to another address, api given the one
    web had, behind the same NSG: (the turned rule's name, api's id)."""
    rules = f.nsgs[key(nsg)]["rules"]
    inbound = next(n for n in rules if n.startswith("glorfindel-block-") and not n.endswith("-out"))
    rules[inbound]["access"] = "Allow"
    subnet = f.nics[key(nic_id(rg, nic))]["subnet"]
    f.nics[key(nic_id(rg, nic))]["ips"] = ["10.0.0.5"]
    api = f.add_vm(rg, "api", [{"rg": rg, "name": "api-nic", "ips": ["10.0.0.4"], "subnet": subnet, "nsg": nsg}])
    return inbound, api


@pytest.fixture
def kept_world(azure):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    inbound, api = _turned(f, nsg)
    return f, c, nsg, inbound, api, _blocked_at(A) + WEEK + timedelta(seconds=1)


def _pass(f, c, at: datetime) -> tuple[list[dict], Counter]:
    """One pass of the expiry at `at`: its report, and each call made to the in-memory Azure."""
    calls: Counter = Counter()
    f.chaos = lambda op, phase, write: calls.update([op]) if phase == "before" else None
    return internet_blocks.expiry_pass(c, at), calls


def _cards(kind: str) -> list[dict]:
    return [n for n in vm_notices._read() if n.get("kind") == kind]


# ── The fact: a rule kept on purpose is no failure ──────────────────────────────────────────

def test_a_rule_kept_on_purpose_is_said_on_a_card_of_its_own_never_failed(kept_world):
    """M431: the lift `kept`, never `failed` — its card names the rule, its NSG, why (the VM it reaches) and
    the gesture, never « put it back as a deny »; the trace says `kept`."""
    f, c, nsg, inbound, api, t0 = kept_world
    [r], _ = _pass(f, c, t0)
    assert (r["ip"], r["kind"], r["outcome"]) == (A, "expiry", "kept")
    assert _cards(internet_lift.FAILED_KIND) == []
    [card] = _cards(internet_lift.KEPT_KIND)
    assert card["resource_id"] == WEB and card["level"] == "unknown"
    for said in (inbound, "rg-app/nsg-web", "api-nic", "take it off by hand", "recreate the flow",
                 f"glorfindel unblock {A} rg-app/web --yes", "every 60 minutes at most"):
        assert said in card["text"], said
    assert "remettre en refus" not in card["text"] and "as a deny" not in card["text"]
    assert internet_lift.GESTURE in card["text"]
    assert card["detail"]["kept"] == [{"nsg": "rg-app/nsg-web", "rule": inbound, "why": card["detail"]["kept"][0]["why"]}]
    assert [(t["ip"], t["outcome"]) for t in _trace()] == [(A, "kept")]


def test_the_lift_kept_rests_and_its_card_is_said_once(kept_world):
    """M432, M433: three hours of passes, one a minute — tried after 5, 10, 20, 40 then 60 minutes (the
    subscription's NSGs read, a deletion tried, only then); one card, one line of the trace. On main: 180
    tries, 180 lines of trace."""
    f, c, nsg, inbound, api, t0 = kept_world
    tries, deletes = [], 0
    for m in range(180):
        _, calls = _pass(f, c, t0 + timedelta(minutes=m))
        if calls["nsg.list"]:
            tries.append(m)
        deletes += calls["rule.delete"]
    assert tries == [0, 5, 15, 35, 75, 135]
    assert deletes <= 2 * len(tries)
    assert len(_cards(internet_lift.KEPT_KIND)) == 1 and _cards(internet_lift.FAILED_KIND) == []
    assert [t["outcome"] for t in _trace()] == ["kept"]


# ── The guards of the rule that comes first ─────────────────────────────────────────────────

def test_nothing_more_is_taken_off_and_the_block_stays_recorded(kept_world):
    """The guard unchanged: after three hours of passes the turned rule stays an allow, api keeps what it
    opens, the block's entry stays while its rule stays — as after the first pass."""
    f, c, nsg, inbound, api, t0 = kept_world
    _pass(f, c, t0)
    rules, flows = dict(f.nsgs[key(nsg)]["rules"]), open_flows(f.snapshot(), api, PROBES)
    assert set(rules) == {inbound} and rules[inbound]["access"] == "Allow"
    assert {(x[2], x[4]) for x in flows} >= {("in", 22), ("in", 443)}     # what the turned rule opens to api
    for m in range(1, 180):
        _pass(f, c, t0 + timedelta(minutes=m))
    assert f.nsgs[key(nsg)]["rules"] == rules
    assert open_flows(f.snapshot(), api, PROBES) == flows
    assert _entry(A)["unblock_failed"]


def test_a_real_failure_stays_failed_and_is_tried_at_each_pass(kept_world):
    """A 403 on the deletion of the outbound rule, beside the rule kept on purpose: `failed`, its card, tried
    again at the next pass — a failure never rests."""
    f, c, nsg, inbound, api, t0 = kept_world
    f.write_denied = True
    [r], _ = _pass(f, c, t0)
    assert r["outcome"] == "failed" and _cards(internet_lift.KEPT_KIND) == []
    assert len(_cards(internet_lift.FAILED_KIND)) == 1
    _, calls = _pass(f, c, t0 + timedelta(minutes=1))
    assert calls["nsg.list"] == 1 and calls["rule.delete"]


def test_the_list_of_nsgs_unreadable_stays_failed(kept_world):
    """The subscription's NSGs that can't be listed keep the rule too — a failure, never `kept`."""
    f, c, nsg, inbound, api, t0 = kept_world

    def refused(op, phase, write):
        if op == "nsg.list" and phase == "before":
            raise RuntimeError("the listing refused")
    f.chaos = refused
    [r] = internet_blocks.expiry_pass(c, t0)
    assert r["outcome"] == "failed" and "illisibles" in r["detail"]
    assert _cards(internet_lift.KEPT_KIND) == [] and len(_cards(internet_lift.FAILED_KIND)) == 1


def test_its_rule_taken_off_by_hand_the_block_is_lifted_within_the_bound(kept_world):
    """M432: the wait at its longest, the turned rule taken off by hand — the next try lifts the block, within
    the hour: its entry gone, said."""
    f, c, nsg, inbound, api, t0 = kept_world
    for m in range(80):                                   # tries at 0, 5, 15, 35, 75: the next one waits 60
        _pass(f, c, t0 + timedelta(minutes=m))
    del f.nsgs[key(nsg)]["rules"][inbound]
    lifted = None
    for m in range(80, 200):
        rows, _ = _pass(f, c, t0 + timedelta(minutes=m))
        if any(r["outcome"] == "lifted" for r in rows):
            lifted = m
            break
    assert lifted is not None and lifted - 80 <= internet_lift.KEPT_WAIT_MAX_S // 60
    assert _entry(A) == {} and len(_cards(internet_lift.LIFTED_KIND)) == 1


def test_another_block_due_while_one_rests_is_lifted_at_once(kept_world):
    """Another block of the VM, due two minutes later, is lifted at that pass, alone: the one that rests is
    not tried again (on main, it was, said `failed` at each pass; B was lifted there too)."""
    f, c, nsg, inbound, api, t0 = kept_world
    c.block_suspicious_ip(B, WEB)
    _set_blocked_at(B, _blocked_at(A) + timedelta(minutes=2))
    _pass(f, c, t0)
    _pass(f, c, t0 + timedelta(minutes=1))
    rows, _ = _pass(f, c, t0 + timedelta(minutes=2))
    assert [(r["ip"], r["outcome"]) for r in rows] == [(B, "lifted")] and _entry(B) == {}


def test_the_cap_passes_over_a_block_that_rests(kept_world, monkeypatch):
    """M434: an NSG past its cap whose oldest block keeps a rule on purpose — at the next pass the cap lifts
    the next one, never stuck behind it. On main: the oldest tried every minute, the NSG past its cap."""
    f, c, nsg, inbound, api, t0 = kept_world
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 1)
    c.block_suspicious_ip(B, WEB)
    now = datetime.now(timezone.utc)
    _set_blocked_at(A, now - timedelta(days=2))
    _set_blocked_at(B, now - timedelta(days=1))
    [r], _ = _pass(f, c, now)
    assert (r["ip"], r["kind"], r["outcome"]) == (A, "cap", "kept")
    [r], _ = _pass(f, c, now + timedelta(minutes=1))
    assert (r["ip"], r["kind"], r["outcome"]) == (B, "cap", "lifted") and _entry(B) == {} and _entry(A)


def test_a_new_set_of_rules_kept_is_said_again(kept_world):
    """The card said once per set of rules kept and their reasons: api gone and another VM, db, given the
    address, the reason changes — said again, once."""
    f, c, nsg, inbound, api, t0 = kept_world
    _pass(f, c, t0)
    subnet = f.nics[key(nic_id("rg-app", "api-nic"))]["subnet"]
    f.nics[key(nic_id("rg-app", "api-nic"))]["ips"] = ["10.0.0.6"]
    f.add_vm("rg-app", "db", [{"rg": "rg-app", "name": "db-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                               "nsg": nsg}])
    for m in range(1, 16):
        _pass(f, c, t0 + timedelta(minutes=m))
    cards = _cards(internet_lift.KEPT_KIND)
    assert len(cards) == 2 and "db-nic" in cards[-1]["text"]


def _entry_of(ip: str, vm: str) -> dict:
    from glorfindel.actions import _load_block_entries
    return next((e for e in _load_block_entries(vm) if e["ip"] == ip), {})


def _isolated_and_turned(f, c, vm, g) -> str:
    """`vm` isolated by rules (no quarantine), its isolation's inbound deny on `g` turned into an allow by
    someone: that rule's name."""
    assert c.isolate_vm(vm)["status"] == "isolated"
    iso = next(n for n, r in g["rules"].items() if n.startswith("glorfindel-iso-")
               and r["direction"].lower() == "inbound")
    g["rules"][iso] = {**g["rules"][iso], "access": "Allow"}
    return iso


def test_our_deny_kept_behind_a_turned_rule_says_a_gesture_that_holds(azure, monkeypatch):
    """I5Q on a live VM: web's NIC moved to another address, api given the one web had behind the same NSG,
    isolated, its isolation's inbound deny turned into an allow. The block's deny on that address is what
    keeps the attacker out of api now: kept. The lift says `kept`, on its card, and the gesture never says
    the deny's removal would cut api's flows — it would open them; never « put it back as a deny »."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    g = f.nsgs[key(nsg)]
    block = next(n for n in g["rules"] if n.startswith("glorfindel-block-") and not n.endswith("-out"))
    subnet = f.nics[key(nic_id("rg-app", "web-nic"))]["subnet"]
    f.nics[key(nic_id("rg-app", "web-nic"))]["ips"] = ["10.0.0.5"]
    api = f.add_vm("rg-app", "api", [{"rg": "rg-app", "name": "api-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                      "nsg": nsg}])
    iso = _isolated_and_turned(f, c, api, g)
    before = open_flows(f.snapshot(), api, (("in", A, 22), ("in", A, 443)))
    [r], _ = _pass(f, c, _blocked_at(A) + WEEK + timedelta(seconds=1))
    assert (r["ip"], r["outcome"]) == (A, "kept"), r
    assert block in g["rules"] and open_flows(f.snapshot(), api, (("in", A, 22), ("in", A, 443))) == before
    [card] = _cards(internet_lift.KEPT_KIND)
    assert block in card["text"] and iso in card["text"], card["text"]
    assert "would cut" not in card["text"] and "remettre en refus" not in card["text"]
    assert "would change another VM's flows (see why)" in card["text"] and internet_lift.GESTURE in card["text"]


def test_a_gone_vms_block_kept_behind_a_turned_rule_is_said_kept_and_rests(monkeypatch, cfg_file):
    """The VM gone (I5Q's natural case, through the unblock's `_gone_vm_blocks`): web blocked on its
    subnet's NSG, then deleted; batch given 10.0.0.4 there, isolated, its isolation's inbound deny turned
    into an allow. The guard keeps web's deny, said by the placements' line and by gone.py's own: both
    read as kept — the lift `kept`, one card, then it rests. On the head before this test: `failed`, the
    old card, tried at each pass."""
    from .test_orphan_sweep import _delete, _new_vm_at
    from .test_orphan_sweep import _world as _sweep_world
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    f, c, subnet = _sweep_world(monkeypatch)
    web = vm_id("rg-app1", "web")
    assert c.block_suspicious_ip(A, web)["status"] == "blocked"
    g = f.nsgs[key(f.subnets[key(subnet)]["nsg"])]
    block = next(n for n in g["rules"] if n.startswith("glorfindel-block-") and not n.endswith("-out"))
    _delete(f, web)
    batch = _new_vm_at(f, subnet, "10.0.0.4")
    iso = _isolated_and_turned(f, c, batch, g)
    t0 = datetime.fromisoformat(_entry_of(A, web)["blocked_at"]) + WEEK + timedelta(seconds=1)
    tries = []
    for m in range(16):
        rows, calls = _pass(f, c, t0 + timedelta(minutes=m))
        if calls["nsg.list"]:
            tries.append(m)
        if m == 0:
            [r] = rows
            assert (r["ip"], r["outcome"]) == (A, "kept"), r
    assert tries == [0, 5, 15]
    assert block in g["rules"] and _entry_of(A, web)
    assert _cards(internet_lift.FAILED_KIND) == []
    [card] = _cards(internet_lift.KEPT_KIND)
    assert block in card["text"] and iso in card["text"] and "remettre en refus" not in card["text"]
    assert [k["rule"] for k in card["detail"]["kept"]] == [block]


# ── The queue: the request says the rule kept, why and the gesture ──────────────────────────

@pytest.fixture
def queue_world(tmp_path, monkeypatch):
    w = make_world(tmp_path, monkeypatch)
    w["conn"].block_suspicious_ip(A, vm_id("rg-app1", "web"))
    w["inbound"], _ = _turned(w["fake"], nsg_id("rg-app1", "nsg-web-nic"), rg="rg-app1")
    return w


def test_the_queue_says_the_rule_kept_on_purpose_and_the_gesture(queue_world):
    """M435: the receipt `failed` (the block stays, its card too: FS1, SEC4c), its reason no bare « rules
    still in place » — the rule, its NSG, why, the gesture; never « put it back as a deny »."""
    w = queue_world
    doc = _ask(w, "unblock_ip", ip=A)
    w["q"].poll()
    got = _receipt(w, doc)
    assert got["state"] == "failed"
    for said in (w["inbound"], "nsg-web-nic", "kept on purpose", "api-nic", "take it off by hand",
                 "recreate the flow", "unblock again"):
        assert said in got["reason"], said
    assert "rules still in place" not in got["reason"] and "remettre en refus" not in got["reason"]
    assert internet_lift.GESTURE in got["reason"]           # the card's sentence, word for word


def test_a_real_failure_in_the_queue_stays_said_as_before(queue_world):
    w = queue_world
    w["fake"].write_denied = True
    doc = _ask(w, "unblock_ip", ip=A)
    w["q"].poll()
    got = _receipt(w, doc)
    assert (got["state"], got["reason"]) == ("failed", "unblocked in part: rules still in place")
