"""ISO27 (#1737, the rest of R-C08): in the exposed zone too, what the unblock keeps on purpose has a card of its
own; the lift by its 24 h no longer says it « failed » nor tries it again every minute.

The world of I4A and I4B on the in-memory Azure (tests/unit/fake_azure.py), as ISO26's
(tests/unit/test_internet_lift_kept.py), on a block of the exposed zone (SEC2c, glorfindel/exposed_blocks.py): web
blocks one host of the DMZ; someone turns the block's inbound rule into an allow; web's NIC takes another address,
and a new VM, api, the one web had — the turned rule now opens api to the host. Taken off, api would lose that
flow: the guard of I4B keeps it (`turned._held_by_turned`), and that does not change. Then the block's 24 h pass.

On main, each pass (about every minute) said the lift « failed » on a card of high severity, read the
subscription's NSGs again and tried a deletion again; its card advised `glorfindel unblock`, which gives the same
partial lift. The oracles: the cards and notices written, the reads and writes of the in-memory Azure, the
block's entry, api's flows — never a marker of the code. Every identifier is made up (repository public). No
Azure, no model.
"""
from __future__ import annotations

import copy
import logging
import pickle
from collections import Counter
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from glorfindel import escalations, exposed_blocks, internet_lift, vm_notices
from glorfindel.providers.azure.turned import KeptLine

from . import test_exposed_zone as _zone
from .fake_azure import key, nic_id, open_flows, vm_id
from .test_exposed_zone import HOST, _entry, _nic, _read, _saved
from .test_internet_lift_kept import _isolated_and_turned, _turned

azure, cfg_file = _zone.azure, _zone.cfg_file
WEB = vm_id("rg-app", "web")
PROBES = (("in", HOST, 22), ("in", HOST, 443), ("out", HOST, 443))
KEPT = "exposed_block_rule_kept"           # the notice's kind, as the console and the thread read it


def _deadline(rid: str = WEB) -> datetime:
    from glorfindel.actions import _load_block_entries
    mark = next(e for e in _load_block_entries(rid) if e["ip"] == HOST)["exposed"]
    return datetime.fromisoformat(mark["expires_at"])


@pytest.fixture
def kept_world(cfg_file, azure):
    f, c, nsg = azure
    _saved()
    c.block_suspicious_ip(HOST, WEB)
    inbound, api = _turned(f, nsg)
    return f, c, nsg, inbound, api, _deadline() + timedelta(seconds=1)


def _pass(f, c, at: datetime) -> tuple[list[dict], Counter]:
    """One pass of the exposed zone's expiry at `at`: its report, and each call made to the in-memory Azure."""
    calls: Counter = Counter()
    f.chaos = lambda op, phase, write: calls.update([op]) if phase == "before" else None
    return exposed_blocks.expiry_pass(c, at), calls


def _cards(kind: str) -> list[dict]:
    return [e for e in escalations.pending() if e["escalation_type"] == kind]


def _notices(kind: str = KEPT) -> list[dict]:
    return [n for n in vm_notices._read() if n.get("kind") == kind]


# ── The fact: a rule kept on purpose is no failure ──────────────────────────────────────────

def test_a_rule_kept_on_purpose_is_said_kept_on_a_card_of_its_own_never_failed(kept_world):
    """M436 (I4B): the lift `kept`, never `failed` — no card of a failed lift (high), one notice of its own that
    names the rule, its NSG, why (the VM it reaches), the gesture and the rhythm, never « put it back as a deny »."""
    f, c, nsg, inbound, api, t0 = kept_world
    [r], _ = _pass(f, c, t0)
    assert (r["ip"], r["outcome"]) == (HOST, "kept") and "24 h deadline" in r["why"], r
    assert _cards(exposed_blocks.FAILED_TYPE) == [] and _cards(exposed_blocks.LIFTED_TYPE) == []
    [card] = _notices()
    assert card["resource_id"] == WEB and card["level"] == "unknown"
    for said in (inbound, "rg-app/nsg-web", "api-nic", "take it off by hand", "recreate the flow",
                 f"glorfindel unblock {HOST} rg-app/web --yes", "every 60 minutes at most", "Exposed zone"):
        assert said in card["text"], said
    assert internet_lift.GESTURE in card["text"]
    assert "remettre en refus" not in card["text"] and "as a deny" not in card["text"]
    assert [k["rule"] for k in card["detail"]["kept"]] == [inbound]
    assert _notices(internet_lift.KEPT_KIND) == []                 # the exposed zone's own kind, never BLK1's


def test_the_lift_kept_rests_and_its_card_is_said_once(kept_world, caplog):
    """M437, M438: three hours of passes, one a minute — tried after 5, 10, 20, 40 then 60 minutes (the
    subscription's NSGs read, a deletion tried, only then); one notice, one line of log. On main: 180 tries,
    180 cards folded."""
    f, c, nsg, inbound, api, t0 = kept_world
    caplog.set_level(logging.WARNING, logger="glorfindel.exposed_blocks")
    tries, deletes = [], 0
    for m in range(180):
        _, calls = _pass(f, c, t0 + timedelta(minutes=m))
        if calls["nsg.list"]:
            tries.append(m)
        deletes += calls["rule.delete"]
    assert tries == [0, 5, 15, 35, 75, 135]
    assert deletes <= 2 * len(tries)
    assert len(_notices()) == 1 and _cards(exposed_blocks.FAILED_TYPE) == []
    assert len([x for x in caplog.records if "a detection meanwhile" in x.getMessage()]) == 1


def test_nothing_more_is_taken_off_and_the_block_stays_with_its_deadline(kept_world):
    """The guard unchanged: after three hours of passes the turned rule stays an allow, api keeps what it opens,
    the block's entry and its mark (its deadline) stay while its rule stays."""
    f, c, nsg, inbound, api, t0 = kept_world
    mark = _entry(HOST)["exposed"]
    _pass(f, c, t0)
    rules, flows = dict(f.nsgs[key(nsg)]["rules"]), open_flows(f.snapshot(), api, PROBES)
    assert set(rules) == {inbound} and rules[inbound]["access"] == "Allow"
    assert {(x[2], x[4]) for x in flows} >= {("in", 22), ("in", 443)}
    for m in range(1, 180):
        _pass(f, c, t0 + timedelta(minutes=m))
    assert f.nsgs[key(nsg)]["rules"] == rules and open_flows(f.snapshot(), api, PROBES) == flows
    assert _entry(HOST)["exposed"] == mark and _entry(HOST)["unblock_failed"]


def test_its_rule_taken_off_by_hand_the_block_is_lifted_within_the_bound(kept_world):
    """M437: the wait at its longest, the turned rule taken off by hand — the next try lifts the block within the
    hour: its entry gone, said on the card of a lift."""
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
    assert _entry(HOST) == {} and len(_cards(exposed_blocks.LIFTED_TYPE)) == 1


# ── A real failure stays one ────────────────────────────────────────────────────────────────

def test_a_real_failure_stays_failed_high_and_is_tried_at_each_pass(kept_world):
    """M439: a 403 on the deletion of the outbound rule, beside the rule kept on purpose: `failed`, its card
    (high), tried again at the next pass — a failure never rests."""
    f, c, nsg, inbound, api, t0 = kept_world
    f.write_denied = True
    [r], _ = _pass(f, c, t0)
    assert r["outcome"] == "failed" and _notices() == []
    [card] = _cards(exposed_blocks.FAILED_TYPE)
    assert card["severity"] == "high" and "tries again at each pass" in card["reason"]
    _, calls = _pass(f, c, t0 + timedelta(minutes=1))
    assert calls["nsg.list"] == 1 and calls["rule.delete"]
    assert _cards(exposed_blocks.FAILED_TYPE)[0]["occurrences"] == 2


def test_the_list_of_nsgs_unreadable_stays_failed(kept_world):
    """The subscription's NSGs that can't be listed keep the rule too — a failure, never `kept`, never rested."""
    f, c, nsg, inbound, api, t0 = kept_world

    def refused(op, phase, write):
        if op == "nsg.list" and phase == "before":
            raise RuntimeError("the listing refused")
    f.chaos = refused
    [r] = exposed_blocks.expiry_pass(c, t0)
    assert r["outcome"] == "failed" and _notices() == [] and len(_cards(exposed_blocks.FAILED_TYPE)) == 1
    [r] = exposed_blocks.expiry_pass(c, t0 + timedelta(minutes=1))
    assert r["outcome"] == "failed"


def test_the_watch_read_only_stays_failed(kept_world):
    """A watch that may not write: `failed`, said and tried again, as before."""
    f, c, nsg, inbound, api, t0 = kept_world
    c.read_only = True
    [r] = exposed_blocks.expiry_pass(c, t0)
    assert r["outcome"] == "failed" and _notices() == [] and len(_cards(exposed_blocks.FAILED_TYPE)) == 1


def test_a_partial_lift_whose_failure_is_no_rule_kept_stays_failed(kept_world, monkeypatch):
    """A line of `failed` that names no rule kept on purpose, beside one that does: `failed`."""
    f, c, nsg, inbound, api, t0 = kept_world
    real = c.unblock_ip

    def partial(ip, rid):
        out = real(ip, rid)
        return {**out, "failed": [*out.get("failed", []), "rg-app/nsg-web/other: 429 Too Many Requests"]}
    monkeypatch.setattr(c, "unblock_ip", partial)
    [r] = exposed_blocks.expiry_pass(c, t0)
    assert r["outcome"] == "failed" and "429" in r["detail"] and _notices() == []


# ── The card of a failed lift before, closed ────────────────────────────────────────────────

def test_the_card_of_a_failed_lift_is_closed_once_the_lift_is_kept(kept_world):
    """M440: a 403 first (its card, high), then Azure lets the watch write again, the turned rule still there —
    the lift `kept`: the high card closed, said why; the notice of the rule kept in its place. On main: the
    card stayed open, high, folded each minute."""
    f, c, nsg, inbound, api, t0 = kept_world
    f.write_denied = True
    _pass(f, c, t0)
    assert len(_cards(exposed_blocks.FAILED_TYPE)) == 1
    f.write_denied = False
    [r], _ = _pass(f, c, t0 + timedelta(minutes=1))
    assert r["outcome"] == "kept"
    assert _cards(exposed_blocks.FAILED_TYPE) == [] and len(_notices()) == 1
    [closed] = [e for e in escalations.all_escalations() if e["escalation_type"] == exposed_blocks.FAILED_TYPE]
    assert "kept on purpose" in closed["resolution"]


# ── The other cases the guard keeps: I5Q, a VM deleted, the address passed to another VM ────

def test_our_deny_kept_behind_a_turned_rule_is_said_kept(cfg_file, azure, monkeypatch):
    """I5Q on a live VM: web's NIC moved, api given its address behind the same NSG, isolated, its isolation's
    inbound deny turned into an allow. The block's deny is what keeps the host out of api now: kept, on its card,
    never « would cut », never « put it back as a deny »; api's flows as they were."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f, c, nsg = azure
    _saved()
    c.block_suspicious_ip(HOST, WEB)
    g = f.nsgs[key(nsg)]
    block = next(n for n in g["rules"] if n.startswith("glorfindel-block-") and not n.endswith("-out"))
    subnet = f.nics[key(nic_id("rg-app", "web-nic"))]["subnet"]
    f.nics[key(nic_id("rg-app", "web-nic"))]["ips"] = ["10.0.0.5"]
    api = f.add_vm("rg-app", "api", [{"rg": "rg-app", "name": "api-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                      "nsg": nsg}])
    iso = _isolated_and_turned(f, c, api, g)
    before = open_flows(f.snapshot(), api, PROBES[:2])
    [r], _ = _pass(f, c, _deadline() + timedelta(seconds=1))
    assert (r["ip"], r["outcome"]) == (HOST, "kept"), r
    assert block in g["rules"] and open_flows(f.snapshot(), api, PROBES[:2]) == before
    assert _cards(exposed_blocks.FAILED_TYPE) == []
    [card] = _notices()
    assert block in card["text"] and iso in card["text"], card["text"]
    assert "would cut" not in card["text"] and "remettre en refus" not in card["text"]
    assert internet_lift.GESTURE in card["text"]


def test_a_gone_vms_block_kept_behind_a_turned_rule_is_said_kept_and_rests(monkeypatch, cfg_file):
    """The VM gone (I5Q through the unblock's `_gone_vm_blocks`): web blocked on its subnet's NSG, then deleted;
    batch given its address, isolated, its isolation's inbound deny turned into an allow. The guard keeps web's
    deny: `kept`, one notice, then it rests."""
    from .test_orphan_sweep import _delete, _new_vm_at
    from .test_orphan_sweep import _world as _sweep_world
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    f, c, subnet = _sweep_world(monkeypatch)
    _saved()
    web = vm_id("rg-app1", "web")
    assert c.block_suspicious_ip(HOST, web)["status"] == "blocked"
    g = f.nsgs[key(f.subnets[key(subnet)]["nsg"])]
    block = next(n for n in g["rules"] if n.startswith("glorfindel-block-") and not n.endswith("-out"))
    _delete(f, web)
    batch = _new_vm_at(f, subnet, "10.0.0.4")
    iso = _isolated_and_turned(f, c, batch, g)
    t0 = _deadline(web) + timedelta(seconds=1)
    tries = []
    for m in range(16):
        rows, calls = _pass(f, c, t0 + timedelta(minutes=m))
        if calls["nsg.list"]:
            tries.append(m)
        if m == 0:
            [r] = rows
            assert (r["ip"], r["outcome"]) == (HOST, "kept"), r
    assert tries == [0, 5, 15]
    assert block in g["rules"] and _cards(exposed_blocks.FAILED_TYPE) == []
    [card] = _notices()
    assert block in card["text"] and iso in card["text"] and "remettre en refus" not in card["text"]


def test_the_address_passed_to_another_vm_is_judged_as_before_and_kept(kept_world):
    """SEC2c's second trigger: the discovery reads the host on another VM — due before its deadline, as before;
    the rule kept on purpose, `kept`, said why."""
    f, c, nsg, inbound, api, t0 = kept_world
    _saved(_read([_nic("nic-new", "vm-new", [HOST])]))
    [r] = exposed_blocks.expiry_pass(c)
    assert r["outcome"] == "kept" and "passed to another VM (vm-new" in r["why"]
    [card] = _notices()
    assert "passed to another VM (vm-new" in card["text"]


# ── A detection while it rests blocks again, as before ──────────────────────────────────────

def test_a_detection_while_it_rests_renews_the_block(kept_world):
    """The lift kept, resting; the attack goes on, the detection writes the block again (a new mark, 24 h new):
    no longer due, never tried on the old deadline; at its own deadline, tried at once — the old rest forgotten."""
    f, c, nsg, inbound, api, t0 = kept_world
    old = _entry(HOST)["exposed"]
    [r], _ = _pass(f, c, t0)
    assert r["outcome"] == "kept"
    with patch("glorfindel.exposed_zone.datetime") as clock:
        clock.now.return_value = t0 + timedelta(minutes=2)
        c.block_suspicious_ip(HOST, WEB)
    new = _entry(HOST)["exposed"]
    assert new != old and datetime.fromisoformat(new["expires_at"]) > t0 + timedelta(hours=23)
    rows, calls = _pass(f, c, t0 + timedelta(minutes=10))
    assert rows == [] and calls["nsg.list"] == 0
    [r], calls = _pass(f, c, datetime.fromisoformat(new["expires_at"]) + timedelta(seconds=1))
    assert r["outcome"] == "kept" and calls["nsg.list"] == 1


# ── RET1, the review r1 (3): the config unreadable, the lift held — never a false card ──────────────────

def _bare_blocked(monkeypatch):
    """web's NIC bare by design (its subnet's NSG only), a block of the zone on HOST: the world, the connector, the
    subnet's NSG, the rules placed."""
    from glorfindel.actions import AzureConnector
    from .fake_azure import FakeAzure
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet")
    subnet = f.add_subnet("rg-net", "vnet", "app", s_nsg)
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                "nsg": None}])
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    _saved()
    assert c.block_suspicious_ip(HOST, WEB)["status"] == "blocked"
    placed = sorted(n for n in f.nsgs[key(s_nsg)]["rules"] if n.startswith("glorfindel-block"))
    assert placed
    return f, c, s_nsg, placed


def test_the_config_unreadable_holds_the_lift_never_a_card_of_a_failed_lift(cfg_file, monkeypatch):
    """web's NIC bare by design (its subnet's NSG only), a block of the zone due, the config unreadable. The unblock
    read the bare NIC's tag in the VM's group alone and said `unblock_partial` though every rule was taken off: a
    card « lift failed », high, false (« The rules still placed keep blocking the address »), tried at each pass.
    Now the lift is held as the Internet's (`internet_lift._judged_again`, the same line): nothing deleted, no card,
    the entry kept — said once in the log. The config readable again, the next pass lifts it. Red under M3039."""
    f, c, s_nsg, placed = _bare_blocked(monkeypatch)
    t0 = _deadline() + timedelta(seconds=1)
    good = cfg_file.read_text()
    cfg_file.write_text("network_zones: [\n")                       # unreadable: not YAML
    for at in (t0, t0 + timedelta(minutes=1)):
        [r], calls = _pass(f, c, at)
        assert (r["ip"], r["outcome"]) == (HOST, "held") and "glorfindel-config.yaml unreadable" in r["detail"], r
        assert not [op for op in calls if op.endswith((".delete", ".write", ".put"))], calls
    assert _cards(exposed_blocks.FAILED_TYPE) == [] and _cards(exposed_blocks.LIFTED_TYPE) == []
    assert _entry(HOST) and sorted(n for n in f.nsgs[key(s_nsg)]["rules"] if n.startswith("glorfindel-block")) == placed
    cfg_file.write_text(good)
    [r], _ = _pass(f, c, t0 + timedelta(minutes=2))
    assert r["outcome"] == "lifted", r
    assert _cards(exposed_blocks.FAILED_TYPE) == [] and not _entry(HOST)
    assert not [n for n in f.nsgs[key(s_nsg)]["rules"] if n.startswith("glorfindel-block")]


def test_a_hold_said_is_forgotten_once_the_lift_is_no_longer_held(cfg_file, monkeypatch, caplog):
    """REP1 (RET1's review, tour 2): the hold said once per block and reason (`_held_said`), forgotten once the lift
    is no longer held — the config readable again, the block lifted, nothing left in memory (it grew with each block
    ever held, for the watch's life). Red under M5274."""
    f, c, s_nsg, placed = _bare_blocked(monkeypatch)
    t0 = _deadline() + timedelta(seconds=1)
    good = cfg_file.read_text()
    cfg_file.write_text("network_zones: [\n")                       # unreadable: not YAML
    with caplog.at_level(logging.WARNING, logger="glorfindel.exposed_blocks"):
        for at in (t0, t0 + timedelta(minutes=1)):
            [r], _ = _pass(f, c, at)
            assert r["outcome"] == "held", r
    assert len([m for m in caplog.messages if "its lift held" in m]) == 1, caplog.messages
    assert len(exposed_blocks._held_said) == 1
    cfg_file.write_text(good)
    [r], _ = _pass(f, c, t0 + timedelta(minutes=2))
    assert r["outcome"] == "lifted", r
    assert exposed_blocks._held_said == {}


def test_a_hold_said_of_a_block_no_longer_marked_is_forgotten_at_the_next_pass(cfg_file, monkeypatch):
    """REP1, the review r1 (1): a hold said whose block is never seen again by `_lift` — written again between two
    passes (a new mark, not due), or lifted by a human — forgotten at the next pass all the same: only the holds of
    the blocks still marked are kept. Red under M5374."""
    f, c, s_nsg, placed = _bare_blocked(monkeypatch)
    t0 = _deadline() + timedelta(seconds=1)
    good = cfg_file.read_text()
    cfg_file.write_text("network_zones: [\n")                       # unreadable: not YAML
    [r], _ = _pass(f, c, t0)
    assert r["outcome"] == "held" and len(exposed_blocks._held_said) == 1, r
    marked = exposed_blocks.marked

    def renewed():                                                  # a detection wrote it again: a new mark, 24 h
        return [{**e, "exposed": {**e["exposed"], "at": (t0 + timedelta(minutes=1)).isoformat(),
                                  "expires_at": (t0 + timedelta(hours=24)).isoformat()}} for e in marked()]
    monkeypatch.setattr(exposed_blocks, "marked", renewed)
    assert _pass(f, c, t0 + timedelta(minutes=2))[0] == []          # not due: `_lift` never sees the old mark
    assert exposed_blocks._held_said == {}
    monkeypatch.setattr(exposed_blocks, "marked", marked)
    [r], _ = _pass(f, c, t0 + timedelta(minutes=3))
    assert r["outcome"] == "held" and len(exposed_blocks._held_said) == 1, r
    cfg_file.write_text(good)
    assert c.unblock_ip(HOST, WEB)["status"] == "unblocked"         # a human lifts it between two passes
    assert not _entry(HOST)
    assert _pass(f, c, t0 + timedelta(minutes=4))[0] == []
    assert exposed_blocks._held_said == {}


# ── KeptLine, copied as any string (the review r2 of ISO26) ─────────────────────────────────

def test_a_kept_line_survives_copy_deepcopy_and_pickle():
    line = KeptLine("glorfindel-block-x (nsg-web) gardée : …", "rg-app/nsg-web", "glorfindel-block-x", "why")
    for other in (copy.copy(line), copy.deepcopy(line), pickle.loads(pickle.dumps(line)),
                  copy.deepcopy({"failed": [line]})["failed"][0]):
        assert isinstance(other, KeptLine) and str(other) == str(line)
        assert (other.nsg, other.rule, other.reason) == ("rg-app/nsg-web", "glorfindel-block-x", "why")
