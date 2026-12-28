"""N1228b (#2206): a perimeter block behind an allow by application security group is neither « holds » nor « no ».

The deep run of 27/12 on unmutated code (I3: `the reassertion said 192.31.196.7 no longer blocked on …/api
(['api-nic']); our perimeter block still cuts it off`): api blocked on its subnet and for itself, both pairs on the
subnet's NSG; someone makes the source of api's own `-out` a group its NIC doesn't carry, then turns that rule into an
allow. It passes before the perimeter's pair for the group's members only. The code doesn't read who is in a group: it
took the allow for one that covers the NIC, read the perimeter as not holding, and the card said the IP no longer
blocked on a NIC it cut off.

An allow by group before the pair proves nothing: where the IP stands is not known (« group »). The rest is as before:
the rules gone are said gone, put back outside human_only, a NIC added since too, and nothing is ever said held on it.

On the in-memory Azure (fake_azure.py, which resolves the groups as Azure does): no Azure call. Oracles from the flows
of the fake's world, the rules on its NSGs and what the check returns.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from glorfindel.actions import AzureConnector

from .fake_azure import ATTACKER, ATTACKER_WAYS, FakeAzure, key, nic_id, open_flows, vm_id
from .test_invariants import _rule

API = vm_id("rg-edge", "api")
NIC = nic_id("rg-edge", "api-nic")
PAIR = "glorfindel-block-192-31-196-7"
_ASGS = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/"
NOBODY, MEMBER = f"{_ASGS}asg-nobody", f"{_ASGS}asg-api"


def _world(monkeypatch):
    """`api`, one NIC in the group asg-api, no NSG of its own, behind the subnet's nsg-edge."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    edge = f.add_nsg("rg-edge", "nsg-edge")
    subnet = f.add_subnet("rg-net", "vnet-edge", "edge", edge)
    f.add_vm("rg-edge", "api", [{"rg": "rg-edge", "name": "api-nic", "ips": ["10.1.0.4"], "subnet": subnet,
                                 "nsg": None, "asgs": [MEMBER]}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c._quarantine_settings = lambda: (True, "")
    return f, c, edge, subnet


def _blocked_both_ways(monkeypatch):
    """Blocked on its subnet, then for itself: its own pair at 200, the perimeter's at 210, on nsg-edge."""
    f, c, edge, subnet = _world(monkeypatch)
    assert c.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
    assert c.block_suspicious_ip(ATTACKER, API, scope="subnet", threat_port=22, replace=False)["status"] == "blocked"
    rules = f.nsgs[key(edge)]["rules"]
    own = next(n for n in rules if n.startswith(f"{PAIR}-api-") and not n.endswith("-out"))
    assert rules[own]["priority"] < rules[PAIR]["priority"], "the VM's own pair is the first read"
    return f, c, edge, subnet, own


def _by_group(rule: dict, side: str, group: str) -> None:
    """Someone makes this rule an allow, `side` a group in place of its prefixes."""
    rule["access"] = "Allow"
    rule[f"{side}_address_prefix"], rule[f"{side}_address_prefixes"] = None, None
    rule[f"{side}_application_security_groups"] = [SimpleNamespace(id=group)]


def _reached(f) -> set:
    """The ways the attacker still has, to and from api, on any port and protocol."""
    world = copy.deepcopy({"vms": f.vms, "nics": f.nics, "nsgs": f.nsgs, "subnets": f.subnets})
    return {w for w in open_flows(world, API, ATTACKER_WAYS) if w[3] == ATTACKER}


def _stands(c) -> str:
    [t0] = c._get_vm_nic_targets("rg-edge", "api", allow_no_nsg=True)
    return c._perimeter_holds({}, t0, ATTACKER, 22)


@pytest.mark.parametrize("rule,side", [("-out", "source"), ("-out", "destination"), ("", "destination"),
                                       ("", "source")])
def test_the_ip_is_never_said_unblocked_behind_an_allow_of_a_group(monkeypatch, rule, side):
    """Whatever the side the group is on, the card's or the attacker's: the perimeter still cuts the IP off here
    (the fake's flows), the check says the rules gone and that it doesn't know the rest; the card too."""
    from glorfindel.reassert import _block_drift, _missing, _situation
    f, c, edge, _, own = _blocked_both_ways(monkeypatch)
    _by_group(f.nsgs[key(edge)]["rules"][own + rule], side, NOBODY)
    assert not _reached(f), "the world: nobody is in the group, the perimeter holds"
    assert _stands(c) == "group"
    v = c.verify_block_ip(ATTACKER, API)
    assert v["verified"] is False and own + rule in v["missing_rules"], v
    assert v["open_nics"] == [] and v["perimeter_unread"] == ["api-nic"] and not v.get("held_by_perimeter"), v
    assert _missing(v) and _situation(v)["unsure"] == ["api-nic"], "still put back, or said"
    card = _block_drift(ATTACKER, "api", v)
    assert "whether the IP is still blocked is not known on api-nic" in card, card
    assert "no longer blocked" not in card and "stays blocked" not in card, card


def test_the_ip_is_never_said_held_where_the_nic_is_in_the_group(monkeypatch):
    """The other side of the doubt: api-nic is in the group, the allow opens its way out for real. The code can't
    tell it from the case above: it says it doesn't know, never that the perimeter holds."""
    f, c, edge, _, own = _blocked_both_ways(monkeypatch)
    _by_group(f.nsgs[key(edge)]["rules"][f"{own}-out"], "source", MEMBER)
    assert _reached(f), "the world: the NIC is in the group, its way out is open"
    assert _stands(c) == "group"
    v = c.verify_block_ip(ATTACKER, API)
    assert v["verified"] is False and v["perimeter_unread"] == ["api-nic"] and not v.get("held_by_perimeter"), v


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_the_reassertion_says_it_or_puts_it_back(monkeypatch, mode):
    """The pass, whole: in human_only the card names the rule and what isn't known, nothing is written; else the pair
    is put back as before, under a second name (the turned rule, aimed at a group, is nobody's to rewrite)."""
    from glorfindel import escalations, reassert
    monkeypatch.setattr(reassert, "_mode", lambda *a, **k: mode)
    f, c, edge, _, own = _blocked_both_ways(monkeypatch)
    rules = f.nsgs[key(edge)]["rules"]
    _by_group(rules[f"{own}-out"], "source", NOBODY)
    before = copy.deepcopy(rules)
    reassert.reassert_pass(c, None)
    cards = [e["reason"] for e in escalations.pending() if key(e.get("resource_id") or "") == key(API)]
    assert not [x for x in cards if "no longer blocked on" in x], cards
    if mode == "human_only":
        [gone] = [x for x in cards if "is gone from Azure" in x]
        assert f"{own}-out" in gone and "whether the IP is still blocked is not known on api-nic" in gone, gone
        assert rules == before, "human_only writes nothing"
    else:
        again = [n for n in rules if n.startswith(f"{PAIR}-api-") and n not in (own, f"{own}-out")]
        assert len(again) == 2 and {rules[n]["access"] for n in again} == {"Deny"}, rules.keys()


def test_an_allow_that_names_the_nic_beside_the_groups_still_opens_it(monkeypatch):
    """A proof stays a proof: the same allow without its group, or one of the customer beside it, says « no »; one
    for another port than the threat's, by group or not, lets the perimeter hold."""
    f, c, edge, _, own = _blocked_both_ways(monkeypatch)
    rules = f.nsgs[key(edge)]["rules"]
    f._put_rule(f.nsgs[key(edge)], _record("allow-web", 110, port="443"))
    _by_group(rules["allow-web"], "destination", MEMBER)
    for n in (own, f"{own}-out"):
        rules.pop(n)
    assert _stands(c) == "holds", "443 is not the threat's port"
    f._put_rule(f.nsgs[key(edge)], _record("allow-ops", 120, port="22"))
    _by_group(rules["allow-ops"], "destination", NOBODY)
    assert _stands(c) == "group"
    f._put_rule(f.nsgs[key(edge)], _record("allow-ssh", 130, port="22"))
    assert _reached(f) and _stands(c) == "no"
    assert c.verify_block_ip(ATTACKER, API)["open_nics"] == ["api-nic"]


def test_what_isnt_read_stays_unknown_beside_a_group(monkeypatch):
    """« group » is a reading, « unknown » is none: the subnet's NSG of the NIC unread, or an allow by tag beside
    the group's, it stays « unknown », as before."""
    f, c, edge, _, own = _blocked_both_ways(monkeypatch)
    _by_group(f.nsgs[key(edge)]["rules"][f"{own}-out"], "source", NOBODY)
    [t0] = c._get_vm_nic_targets("rg-edge", "api", allow_no_nsg=True)
    assert c._perimeter_holds({}, {**t0, "subnet_unreadable": True}, ATTACKER, 22) == "unknown"
    # The NIC's own NSG and its subnet's: one behind a group, the other behind a tag, in either order.
    tagged = f.add_nsg("rg-edge", "nsg-tagged")
    for n in (PAIR, f"{PAIR}-out"):
        f.nsgs[key(tagged)]["rules"][n] = copy.deepcopy(f.nsgs[key(edge)]["rules"][n])
    f._put_rule(f.nsgs[key(tagged)], _record("allow-tag", 110, port="22", source="AzureCloud"))
    views = [{"nsg_rg": "rg-edge", "nsg_name": n} for n in ("nsg-edge", "nsg-tagged")]
    for first, second in (views, views[::-1]):
        assert c._perimeter_holds({}, {**t0, **first, "alt_nsg": second}, ATTACKER, 22) == "unknown", first


def test_behind_a_quarantine_it_cant_judge_the_nic_stays_undecided(monkeypatch):
    """INV5b, kept: api in our quarantine, whose verdict is unknown; its own `-out` an allow of a group on the
    subnet's NSG. The quarantine is what isn't known: said so, the rule gone still named."""
    f, c, edge, _, own = _blocked_both_ways(monkeypatch)
    assert c.isolate_vm(API)["status"] == "isolated"
    _by_group(f.nsgs[key(edge)]["rules"][f"{own}-out"], "source", NOBODY)
    monkeypatch.setattr(c, "_quarantine_blocks", lambda *a, **k: "unknown")
    v = c.verify_block_ip(ATTACKER, API)
    assert v["verified"] is False and f"{own}-out" in v["missing_rules"], v
    assert v["nics_unknown_why"] == {"api-nic": "quarantaine illisible"} and v["open_nics"] == [], v
    assert "perimeter_unread" not in v, v


def test_a_nic_added_since_behind_a_group_is_still_put_back(monkeypatch):
    """A NIC added since the block, its perimeter behind an allow of a group: no rule of the block is on it, said
    missing and put back as before — never left out as one whose perimeter couldn't be read."""
    from glorfindel import reassert
    monkeypatch.setattr(reassert, "_mode", lambda *a, **k: "non_disruptive")
    f, c, edge, subnet, own = _blocked_both_ways(monkeypatch)
    f.add_vm("rg-edge", "spare", [{"rg": "rg-edge", "name": "api-nic-2", "ips": ["10.1.0.9"], "subnet": subnet,
                                   "nsg": None}])
    f.vms.pop(key(vm_id("rg-edge", "spare")))
    f.vms[key(API)]["nics"].append(nic_id("rg-edge", "api-nic-2"))
    f._put_rule(f.nsgs[key(edge)], _record("allow-ops", 110, port="22"))
    _by_group(f.nsgs[key(edge)]["rules"]["allow-ops"], "destination", NOBODY)
    v = c.verify_block_ip(ATTACKER, API)
    assert v["verified"] is False and v["missing_nics"] == ["api-nic-2"], v
    assert "api-nic-2" in v["perimeter_unread"] and "api-nic-2" not in v["open_nics"], v
    reassert.reassert_pass(c, None)
    aimed = {r["destination_address_prefix"] or tuple(r["destination_address_prefixes"] or [])
             for n, r in f.nsgs[key(edge)]["rules"].items() if n.startswith(f"{PAIR}-api-") and not n.endswith("-out")}
    assert "10.1.0.9" in str(aimed), aimed


def _beside_a_mate(monkeypatch):
    """`api` on two subnets: its perimeter block on nsg-edge alone, its second NIC behind `mate`'s, on nsg-other."""
    f, c, edge, _ = _world(monkeypatch)
    other = f.add_nsg("rg-edge", "nsg-other")
    subnet = f.add_subnet("rg-net", "vnet-edge", "other", other)
    f.add_vm("rg-edge", "mate", [{"rg": "rg-edge", "name": "api-nic-2", "ips": ["10.2.0.9"], "subnet": subnet,
                                  "nsg": None}])
    mate = vm_id("rg-edge", "mate")
    assert c.block_suspicious_ip(ATTACKER, mate, scope="subnet", threat_port=22)["status"] == "blocked"
    f.vms[key(API)]["nics"].append(nic_id("rg-edge", "api-nic-2"))
    assert c.block_suspicious_ip(ATTACKER, API, scope="subnet", threat_port=22)["status"].startswith("blocked")
    return f, c, edge, other


def _allow_before(f, nsg, kind: str) -> None:
    """The customer's allow before the pair, on the threat's port: by group (all read but its members), or by tag."""
    f._put_rule(f.nsgs[key(nsg)], _record("allow-ops", 110, port="22", source="*" if kind == "group" else "AzureCloud"))
    if kind == "group":
        _by_group(f.nsgs[key(nsg)]["rules"]["allow-ops"], "destination", NOBODY)


def test_a_perimeter_alone_never_concludes_on_a_nic_behind_a_group(monkeypatch):
    """A perimeter block alone; the VM's second NIC, on another subnet, is behind another perimeter that an allow of a
    group precedes: neither « the IP reaches it » nor `True`."""
    f, c, edge, other = _beside_a_mate(monkeypatch)
    v = c.verify_block_ip(ATTACKER, API)
    assert v["verified"] is True and v["held_by_perimeter"] == ["api-nic-2"], v
    _allow_before(f, other, "group")
    v = c.verify_block_ip(ATTACKER, API)
    assert v["verified"] is None and v["perimeter_unread"] == ["api-nic-2"], v
    assert "open_nics" not in v and "uncovered_nics" not in v and not v.get("held_by_perimeter"), v


WHY = ("'allow-ops' (nsg-other) passes before the perimeter rule for the members of asg-nobody only (application security "
       "group, its members not read)")


def _cards(word: str) -> list[dict]:
    from glorfindel import escalations
    return [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(API) and word in e["reason"]]


@pytest.mark.parametrize("acknowledged", [True, False])
@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
@pytest.mark.parametrize("kind", ["group", "tag"])
def test_the_pair_gone_again_is_said_again(monkeypatch, kind, mode, acknowledged):
    """api's own pair taken off, put back, taken off again, while the check answers `None` for its other NIC alone:
    each disappearance said. Its episode stayed open once the pair was back, and the next one went unsaid — the first
    card acknowledged, no card waited while the IP was open on the whole subnet."""
    from glorfindel import escalations, reassert
    monkeypatch.setattr(reassert, "_mode", lambda *a, **k: mode)
    f, c, edge, other = _beside_a_mate(monkeypatch)
    _allow_before(f, other, kind)
    rules = f.nsgs[key(edge)]["rules"]
    pair = {n: copy.deepcopy(rules[n]) for n in (PAIR, f"{PAIR}-out")}
    if mode == "non_disruptive":           # its one put-back, spent
        rules.pop(PAIR), rules.pop(f"{PAIR}-out")
        reassert.reassert_pass(c, None)
        assert {PAIR, f"{PAIR}-out"} <= set(rules), "put back once"
        reassert.reassert_pass(c, None)
        for e in _cards("is gone from Azure"):
            escalations.resolve(e["id"])
    said = []
    for _ in range(3):
        rules.pop(PAIR), rules.pop(f"{PAIR}-out")
        reassert.reassert_pass(c, None)
        [card] = _cards("is gone from Azure")
        said.append(card["id"])
        reassert.reassert_pass(c, None)
        assert [e["id"] for e in _cards("is gone from Azure")] == said[-1:], "one card per disappearance"
        if acknowledged:
            escalations.resolve(card["id"])
        rules.update(copy.deepcopy(pair))
        reassert.reassert_pass(c, None)
        v = c.verify_block_ip(ATTACKER, API)
        assert v["verified"] is None and v["perimeter_unread"] == ["api-nic-2"], v
    assert len(set(said)) == 3, said


@pytest.mark.parametrize("own_nsg", [True, False], ids=["an NSG of its own", "the subnet's alone"])
def test_a_perimeter_behind_a_group_is_never_said_unreadable(monkeypatch, own_nsg):
    """The check names the allow, its NSG and the group; the « unverified » card says so, that the rules were read,
    and what to do, with what it is worth — « périmètre … illisible » sent the operator after a read right that isn't
    missing."""
    from glorfindel import reassert
    monkeypatch.setattr(reassert, "_mode", lambda *a, **k: "human_only")
    f, c, edge, other = _beside_a_mate(monkeypatch)
    if own_nsg:
        f.nics[key(nic_id("rg-edge", "api-nic-2"))]["nsg"] = f.add_nsg("rg-edge", "nsg-own")
    _allow_before(f, other, "group")
    v = c.verify_block_ip(ATTACKER, API)
    assert v["perimeter_group"] == {"api-nic-2": WHY}, v
    assert v["error"] == f"block not verifiable: on api-nic-2, {WHY}", v
    reassert.reassert_pass(c, None)
    [card] = _cards("The check of the block")
    assert WHY in card["reason"] and "illisible" not in card["reason"] and "unread" not in card["reason"], card
    command = f"`glorfindel block {ATTACKER} rg-edge/api --scope vm --yes`"
    assert "On api-nic-2 the rules were read" in card["reason"] and command in card["reason"], card
    assert "application security group" in card["suggested_steps"][0], card
    reassert.reassert_pass(c, None)
    assert _cards("The check of the block") == [card], "the same words at the next pass: nothing written again"
    assert "it holds on a NIC with an NSG of its own; on the subnet's NSG alone, that allow may pass" in card["reason"]
    # What the card says to do is worth what it says: the VM's own block holds on the NIC's own NSG, and on the
    # subnet's comes after the customer's allow — said bypassed by it, by name, never held.
    assert c.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
    v = c.verify_block_ip(ATTACKER, API)
    assert v["verified"] is own_nsg and [x["rule"] for x in v.get("shadowed_by", [])] == ["allow-ops"] * (not own_nsg), v
    reassert.reassert_pass(c, None)
    assert not _cards("The check of the block")


def test_a_perimeter_that_could_not_be_read_keeps_its_words(monkeypatch):
    """The other side: nsg-other's rules unread for real. « illisible » stays, no group is named, no advice added; and
    a third NIC behind a group beside it, each has its own reason."""
    from glorfindel.reassert_cards import _group_said_unverified
    f, c, edge, other = _beside_a_mate(monkeypatch)
    real = c._perimeter_holds
    monkeypatch.setattr(c, "_perimeter_holds", lambda cache, t0, ip, port: "unknown")
    v = c.verify_block_ip(ATTACKER, API)
    assert v["error"] == "blocage non vérifiable : périmètre de api-nic-2 illisible" and "perimeter_group" not in v, v
    assert _group_said_unverified(v, ATTACKER, API) == ""
    _third_nic(f)
    _allow_before(f, other, "group")
    monkeypatch.setattr(c, "_perimeter_holds", lambda cache, t0, ip, port:
                        "unknown" if t0["nic_short"] == "api-nic-3" else real(cache, t0, ip, port))
    v = c.verify_block_ip(ATTACKER, API)
    assert v["error"] == f"blocage non vérifiable : périmètre de api-nic-3 illisible; on api-nic-2, {WHY}", v


def test_the_same_rules_in_another_order_are_the_same_words(monkeypatch):
    """Azure lists the same rules in another order, a customer's renumbering swaps them: the same doubt, the same words
    — else the card is written again for it."""
    f, c, edge, other = _beside_a_mate(monkeypatch)
    _allow_before(f, other, "group")
    rules = f.nsgs[key(other)]["rules"]
    f._put_rule(f.nsgs[key(other)], _record("allow-dev", 120, port="22"))
    _by_group(rules["allow-dev"], "destination", MEMBER)
    first = c.verify_block_ip(ATTACKER, API)["error"]
    assert "'allow-dev', 'allow-ops' (nsg-other) passes" in first and "members of asg-api, asg-nobody only" in first, first
    f.nsgs[key(other)]["rules"] = dict(reversed(rules.items()))
    assert c.verify_block_ip(ATTACKER, API)["error"] == first
    rules["allow-ops"]["priority"], rules["allow-dev"]["priority"] = 120, 110
    assert c.verify_block_ip(ATTACKER, API)["error"] == first


def _third_nic(f) -> None:
    """A third NIC of api, on a subnet of its own: no perimeter there."""
    third = f.add_nsg("rg-edge", "nsg-third")
    subnet = f.add_subnet("rg-net", "vnet-edge", "third", third)
    f.add_vm("rg-edge", "spare", [{"rg": "rg-edge", "name": "api-nic-3", "ips": ["10.3.0.9"], "subnet": subnet,
                                   "nsg": None}])
    f.vms.pop(key(vm_id("rg-edge", "spare")))
    f.vms[key(API)]["nics"].append(nic_id("rg-edge", "api-nic-3"))


def test_the_uncovered_card_names_the_nic_behind_a_group_too(monkeypatch):
    """A NIC the IP reaches for sure, another behind a perimeter an allow of a group precedes: one card, both named,
    each for what is known of it; said again when the doubt comes or goes, not at every pass."""
    from glorfindel import reassert
    monkeypatch.setattr(reassert, "_mode", lambda *a, **k: "human_only")
    f, c, edge, other = _beside_a_mate(monkeypatch)
    _third_nic(f)
    reassert.reassert_pass(c, None)
    [alone] = _cards("does not cover")
    assert "api-nic-3" in alone["reason"] and "api-nic-2" not in alone["reason"], alone
    _allow_before(f, other, "group")
    reassert.reassert_pass(c, None)
    [both] = _cards("does not cover")
    assert "does not cover api-nic-3 of api" in both["reason"], both
    assert f"Whether the IP reaches api-nic-2 is not known: {WHY}." in both["reason"], both
    reassert.reassert_pass(c, None)
    assert [e["id"] for e in _cards("does not cover")] == [both["id"]] != [alone["id"]]


def test_a_drift_card_says_why_the_perimeter_is_not_known(monkeypatch):
    """The VM's own rules gone behind a perimeter an allow of a group precedes: the allow and the group by name; beside
    a NIC open for sure too, where the card said « the perimeter rule could not be read »."""
    from glorfindel.reassert import _block_drift
    f, c, edge, _, own = _blocked_both_ways(monkeypatch)
    _by_group(f.nsgs[key(edge)]["rules"][f"{own}-out"], "source", NOBODY)
    v = c.verify_block_ip(ATTACKER, API)
    why = (f"'{own}-out' (nsg-edge) passes before the perimeter rule for the members of asg-nobody only (application "
           "security group, its members not read)")
    card = _block_drift(ATTACKER, "api", v)
    assert f"whether the IP is still blocked is not known on api-nic ({why})" in card, card
    card = _block_drift(ATTACKER, "api", {**v, "open_nics": ["api-nic-9"]})
    assert f"on api-nic, its block no longer holds and whether the perimeter rule does is not known ({why})" in card, card
    assert "could not be read" not in card, card
    unread = {**v, "open_nics": ["api-nic-9"], "perimeter_unread": ["api-nic-8"], "perimeter_group": {}}
    assert "on api-nic-8, its block no longer holds and the perimeter rule could not be read" in _block_drift(
        ATTACKER, "api", unread)


@pytest.mark.parametrize("bypassed", [False, True], ids=["the pair whole", "the pair bypassed"])
def test_the_block_says_why_beside_its_nics_read(monkeypatch, bypassed):
    """The perimeter block's own answer: its NICs were read. « api's NICs unreadable (périmètre … illisible) » was
    false; the pair bypassed, « (périmètre illisible) » too."""
    f, c, edge, other = _beside_a_mate(monkeypatch)
    _allow_before(f, other, "group")
    if bypassed:                          # no slot before the customer's allow at 100: the pair is written after it
        f._put_rule(f.nsgs[key(edge)], _record("allow-first", 100, port="22"))
    out = c.block_suspicious_ip(ATTACKER, API, scope="subnet", threat_port=22)
    assert out["status"] == "blocked_partial" and out["nics_unread"] == f"api-nic-2 ({WHY})", out
    assert (f"Not behind it, on another subnet, not verified: api-nic-2 ({WHY}) — whether {ATTACKER} reaches them is "
            "unverified; block the VM too (scope vm), which holds on a NIC with an NSG of its own.") in out["note"], out
    assert "unreadable" not in out["note"] and "illisible" not in out["note"], out


def _record(name: str, priority: int, port: str, source: str = "*") -> dict:
    from .fake_azure import _rule_record
    return _rule_record(_rule(name, priority, dict(access="Allow", direction="Inbound", source_address_prefix=source,
                                                   destination_address_prefix="*", destination_port_range=port)))
