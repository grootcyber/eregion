"""LEV4 (#690; docs/design/levee-probation.md §7): the probation's ports rule on the in-memory Azure that
evaluates like Azure (fake_azure.open_flows).

Placed only where the VM is exposed, after every narrow allow of the customer and before the first wide one:
the internet loses the administration ports, an office keeps them, nothing else moves. A wide allow before a
narrow one: held (case 7), nothing written. The rule placed under the quarantine lands on the NSG the release
puts back, so the VM never leaves the quarantine exposed. A read-back that fails: taken off again. The rule is
recognised everywhere — AL1's targets, the orphan sweep, the reset — and its end takes it off.
"""
from __future__ import annotations

import pytest
from azure.mgmt.network.models import SecurityRule

from glorfindel import probation
from glorfindel.providers.azure.connector import AzureConnector

from .fake_azure import ATTACKER, INTERNET, FakeAzure, key, open_flows

OFFICE = ATTACKER                     # a public address the customer opened SSH to on purpose (a /32)
PROBES = (("in", INTERNET, 22), ("in", INTERNET, 3389), ("in", INTERNET, 443), ("in", OFFICE, 22),
          ("in", "10.0.9.9", 22))


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")


def _allow(name, priority, source, port):
    return SecurityRule(name=name, priority=priority, direction="Inbound", access="Allow", protocol="Tcp",
                        source_address_prefix=source, source_port_range="*", destination_address_prefix="*",
                        destination_port_range=str(port))


def _world(rules=None, subnet_rules=(), subnet=None, own=True, second=False):
    """A VM behind its own NSG (`rules`: by default an office's SSH at 200, then SSH, RDP and HTTPS from
    anywhere), its subnet's NSG open to everything inbound the NIC's lets through — or `subnet`, its rules.
    `own` False: the NIC has no NSG of its own, its subnet's alone carries it. `second` (PRB3): a second card,
    web-nic2 (10.0.1.5), behind its own NSG nsg-web2 with the same rules — two placements of the rule."""
    f = FakeAzure()
    if rules is None:
        rules = [_allow("office-ssh", 200, f"{OFFICE}/32", 22), _allow("ssh-any", 300, "Internet", 22),
                 _allow("rdp-any", 310, "*", 3389), _allow("https-any", 320, "Internet", 443)]
    nic_nsg = f.add_nsg("rg-app", "nsg-web", rules)
    sub_nsg = f.add_nsg("rg-net", "nsg-subnet", [_allow("all-in", 100, "*", "*"), *subnet_rules]
                        if subnet is None else subnet)
    sub = f.add_subnet("rg-net", "vnet", "app", sub_nsg)
    nics = [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.1.4"], "subnet": sub, "nsg": nic_nsg if own else None}]
    if second:
        nics.append({"rg": "rg-app", "name": "web-nic2", "ips": ["10.0.1.5"], "subnet": sub,
                     "nsg": f.add_nsg("rg-app", "nsg-web2", rules)})
    vm = f.add_vm("rg-app", "web", nics)
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, vm


def _flows(f, vm) -> set:
    return {(x[3], x[4]) for x in open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets,
                                               "vms": f.vms}, vm, PROBES)}


def _ours(f) -> dict:
    return {n: dict(r) for g in f.nsgs.values() for n, r in g["rules"].items() if n.startswith("glorfindel-probation")}


def _prepared(vm):
    probation.prepare(vm, verdict={"kind": "probation"}, incident={"job": "j"})


def test_the_rule_closes_the_internet_on_the_admin_ports_and_nothing_else():
    f, c, vm = _world()
    before = _flows(f, vm)
    assert {(INTERNET, 22), (INTERNET, 3389), (INTERNET, 443), (OFFICE, 22)} <= before
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    after = _flows(f, vm)
    assert after == before - {(INTERNET, 22), (INTERNET, 3389)}          # the office keeps SSH, HTTPS stays
    (name, rule), = _ours(f).items()
    assert rule["access"].lower() == "deny" and 200 < rule["priority"] < 300 and rule["source_address_prefix"] == "Internet"
    st = probation.load(vm)
    assert st["ports_rule"]["status"] == "placed" and probation.placements(st)[0]["names"] == [name]
    assert "admin ports closed" in probation.said(st)


def test_a_public_prefix_wider_than_q10s_bound_is_the_internets_and_gets_closed():
    from glorfindel.providers.azure.probation_ports import source_kind
    assert source_kind(_allow("a", 100, "203.0.0.0/16", 22))[0] == "wide"
    assert source_kind(_allow("b", 100, "203.0.113.0/24", 22))[0] == "narrow"
    assert source_kind(_allow("c", 100, "2001:db8::/48", 22))[0] == "wide"
    assert source_kind(_allow("d", 100, "2001:db8::/64", 22))[0] == "narrow"
    f, c, vm = _world(rules=[_allow("ssh-from-a-slash-16", 300, "203.0.0.0/16", 22)])
    assert (INTERNET, 22) in _flows(f, vm)
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    assert (INTERNET, 22) not in _flows(f, vm) and len(_ours(f)) == 1


def test_glorfindel_never_writes_an_allow_and_a_vm_not_exposed_gets_no_rule():
    f, c, vm = _world(rules=[_allow("https-any", 300, "Internet", 443), _allow("office-ssh", 200, f"{OFFICE}/32", 22)])
    _prepared(vm)
    before = _flows(f, vm)
    assert probation.place_ports(c, vm) == ""
    assert _ours(f) == {} and _flows(f, vm) == before
    assert probation.load(vm)["ports_rule"]["status"] == "not_needed"
    assert not any(e["op"] == "rule.write" for e in f.journal)


def test_a_vnet_allow_is_never_read_as_the_internets():
    f, c, vm = _world(rules=[_allow("vnet-ssh", 300, "10.0.0.0/8", 22)])
    _prepared(vm)
    assert probation.place_ports(c, vm) == "" and _ours(f) == {}


def test_a_wide_allow_before_a_narrow_one_holds_and_writes_nothing():
    """§7.2 case 7: no priority closes the internet without cutting the office — held, nothing written."""
    f, c, vm = _world(rules=[_allow("ssh-any", 200, "Internet", 22), _allow("office-ssh", 300, f"{OFFICE}/32", 22)])
    _prepared(vm)
    plan = c.plan_probation_rule(vm)
    assert plan["needed"] and not plan["placed"] and "before a narrow one" in plan["why"]
    why = probation.place_ports(c, vm)
    assert "not placed" in why and _ours(f) == {}
    assert not any(e["op"] == "rule.write" for e in f.journal)


def test_a_narrow_allow_on_the_subnet_is_never_cut_by_a_rule_on_the_nic():
    """LEV4 r1 (Q10, two NSGs): the subnet admits the office (100) then everyone (200); the NIC lets everyone
    through (300). A deny on the NIC under 300 would cut the office the subnet admitted on purpose: the NIC is
    set aside, the rule lands on the subnet, after the office and before its wide allow."""
    f, c, vm = _world(rules=[_allow("ssh-any", 300, "Internet", 22), _allow("rdp-any", 310, "*", 3389)],
                      subnet=[_allow("office-ssh", 100, f"{OFFICE}/32", 22), _allow("all-in", 200, "*", "*")])
    before = _flows(f, vm)
    assert {(INTERNET, 22), (INTERNET, 3389), (OFFICE, 22)} <= before
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    assert _flows(f, vm) == before - {(INTERNET, 22), (INTERNET, 3389)}          # the office keeps SSH
    (p,) = probation.placements(probation.load(vm))
    assert (p["nsg_rg"], p["nsg_name"]) == ("rg-net", "nsg-subnet") and 100 < p["priority"] < 200


def test_a_narrow_allow_on_the_nic_behind_a_wide_one_on_the_subnet_holds_the_lift():
    """LEV4 r1 (Q10, two NSGs, case 7): the NIC lets everyone through (100) then names the office (150); the
    subnet lets everyone through (200). A deny anywhere before those wide allows cuts the office: no place,
    held, nothing written."""
    f, c, vm = _world(rules=[_allow("ssh-any", 100, "Internet", 22), _allow("office-ssh", 150, f"{OFFICE}/32", 22)],
                      subnet=[_allow("all-in", 200, "*", "*")])
    assert (OFFICE, 22) in _flows(f, vm)
    _prepared(vm)
    plan = c.plan_probation_rule(vm)
    assert plan["needed"] and not plan["placed"], plan
    assert "not placed" in probation.place_ports(c, vm) and _ours(f) == {}
    assert not any(e["op"] == "rule.write" for e in f.journal)


def test_a_human_who_confirms_lifts_with_the_ports_open_and_the_state_says_who():
    f, c, vm = _world(rules=[_allow("ssh-any", 200, "Internet", 22), _allow("office-ssh", 300, f"{OFFICE}/32", 22)])
    _prepared(vm)
    assert probation.place_ports(c, vm, accept_open="console:alice") == ""
    rule = probation.load(vm)["ports_rule"]
    assert rule["status"] == "open_accepted" and rule["accepted_by"] == "console:alice" and _ours(f) == {}
    assert "left open, accepted by console:alice" in probation.ports_said(probation.load(vm))


def test_the_rule_placed_under_the_quarantine_lands_where_the_release_puts_the_nic_back():
    """§7.1: the NIC carries the quarantine NSG; the rule goes on its original — the release then puts the NIC
    back behind it, the internet already closed on the administration ports."""
    f, c, vm = _world()
    before = _flows(f, vm)
    c.isolate_vm(vm)
    assert (INTERNET, 22) not in _flows(f, vm)
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    (p,) = probation.placements(probation.load(vm))
    assert (p["nsg_rg"], p["nsg_name"]) == ("rg-app", "nsg-web")
    assert c.release_isolation(vm)["status"] == "released"
    assert _flows(f, vm) == before - {(INTERNET, 22), (INTERNET, 3389)}
    assert _ours(f)                                            # the release leaves the probation's rule


def test_the_state_names_the_rule_before_it_is_written():
    """§7.5: the placements written first — a write of the rule never lands without its state."""
    f, c, vm = _world()
    _prepared(vm)
    seen = []
    put = c._put_probation_rule

    def spy(p):
        seen.append(probation.placements(probation.load(vm)))
        put(p)
    c._put_probation_rule = spy
    assert probation.place_ports(c, vm) == ""
    assert seen and seen[0][0]["names"] == list(_ours(f))


def test_a_state_that_cant_be_written_writes_no_rule(monkeypatch):
    f, c, vm = _world()
    _prepared(vm)

    def refuse(*a, **k):
        raise OSError("read-only file system")
    monkeypatch.setattr(probation, "note_placements", refuse)
    assert "cannot be placed" in probation.place_ports(c, vm)
    assert _ours(f) == {} and not any(e["op"] == "rule.write" for e in f.journal)


@pytest.mark.parametrize("fault", ["read_back", "write"])
def test_a_rule_that_does_not_read_back_is_taken_off_again(monkeypatch, fault):
    """§7.5: read back wrong (a rule moved, refused): taken off, held, the quarantine stays."""
    from glorfindel.providers.azure import probation_rule
    f, c, vm = _world()
    _prepared(vm)
    if fault == "read_back":
        monkeypatch.setattr(probation_rule, "holds", lambda *a: "the rule read back is not the one written")
    else:
        c._put_probation_rule = lambda p: (_ for _ in ()).throw(RuntimeError("409 Conflict"))
    why = probation.place_ports(c, vm)
    assert why and _ours(f) == {}
    assert probation.load(vm)["ports_rule"]["status"] == "held"


def _deletes(f) -> int:
    return len([e for e in f.journal if e["op"] == "rule.delete"])


def _named(state) -> list:
    return [n for p in probation.placements(state) for n in p["names"]]


@pytest.mark.parametrize("landed", ["read_present", "read_fails", "never"])
def test_a_write_that_answered_an_error_is_left_named_when_it_may_stand(landed):
    """PRB1 (#1802): the rule's write lands, its answer a 429. The rollback took off only the writes that
    answered: this one stayed on the NSG, its placement moved to « cancelled », then the state abandoned and
    forgotten — a rule nothing named, on a live VM, never taken off (I7, the 0.8.0 gate's seed 954205983).
    Now read not absent — present, or a read that fails too (`read_fails`) —, it is left on the NSG, never
    taken off, and said left: the state keeps it named, the held lift leaves the probation suspended, whose
    end takes it off. A write that never landed (`never`), read absent, is said cancelled as before."""
    f, c, vm = _world()
    _prepared(vm)
    put, read = c._put_probation_rule, c._rule_state
    reads = []

    def answered_429(p):
        if landed != "never":
            put(p)
        raise RuntimeError("(TooManyRequests) rule.write: retry later")

    def first_read_fails(*a):
        reads.append(a)
        return "unknown" if len(reads) == 1 else read(*a)
    c._put_probation_rule = answered_429
    if landed == "read_fails":
        c._rule_state = first_read_fails
    deletes = _deletes(f)
    assert "cannot be written" in probation.place_ports(c, vm)
    assert _deletes(f) == deletes                                   # never taken off
    state = probation.load(vm)
    if landed == "never":
        assert _ours(f) == {} and probation.placements(state) == []
        (gone,) = state["cancelled"]
        assert gone["names"][0].startswith("glorfindel-probation-web-web-nic-")
        return
    (name,) = _ours(f)
    assert _named(state) == [name] and not state.get("cancelled") and name in state["ports_rule"]["why"]
    probation.abandon(vm)
    assert probation.load(vm)["status"] == "suspended"
    c._rule_state = read
    assert probation.end(c, vm, by="t")["status"] == "ended" and _ours(f) == {}


def test_a_suspended_probations_rule_stays_named_when_the_next_lifts_write_fails():
    """PRB1, §6.5: a suspended probation's rule still placed; the next lift's write raises before it lands.
    Read present — the former rule, of the same name —, it stays on the NSG and named, the VM still in its
    quarantine: the probation suspended again, its end takes it off."""
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.confirm(vm)
    probation.suspend(vm, "detection in the guest")
    probation.prepare(vm, verdict={"kind": "probation"}, incident={})
    (name,) = _ours(f)

    def refused(p):
        raise RuntimeError("(TooManyRequests) rule.write: retry later")
    c._put_probation_rule = refused
    deletes = _deletes(f)
    assert "cannot be written" in probation.place_ports(c, vm)
    assert list(_ours(f)) == [name] and _deletes(f) == deletes and _named(probation.load(vm)) == [name]
    probation.abandon(vm)
    assert probation.load(vm)["status"] == "suspended"
    del c._put_probation_rule
    assert probation.end(c, vm, by="t")["status"] == "ended" and _ours(f) == {}


def test_its_writes_are_glorfindels_own_for_al1():
    """§7.3: AL1 reads the rule as Glorfindel's — from the state on disk, and from the note of this process
    after the state is gone (OWN2)."""
    from glorfindel.providers.azure.activity import recorded_targets, written_targets
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    (name,) = _ours(f)
    target = f"s/rg-app/nsg-web/{name}".lower()
    assert target in recorded_targets() and target in written_targets()
    assert probation.end(c, vm, by="t")["status"] == "ended"
    assert target not in recorded_targets() and target in written_targets()


def test_the_orphan_sweep_keeps_a_live_probations_rule_and_takes_off_one_nobody_holds():
    """§7.3: its NIC alive, never an orphan; its NIC recreated (a `terraform apply`: a new id, the same
    address), kept while a probation holds the VM — removable once none does."""
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    (name,) = _ours(f)
    assert not [o for o in c.find_orphan_rules() if o["rule"] == name]
    old = f.vms[key(vm)]["nics"][0]
    del f.nics[key(old)]
    nsg = f.nsgs[key(f"{old.split('/networkInterfaces/')[0]}/networkSecurityGroups/nsg-web")]["id"]
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic2", "ips": ["10.0.1.4"],
                                 "subnet": next(iter(f.subnets.values()))["id"], "nsg": nsg}])
    (orphan,) = [o for o in c.find_orphan_rules() if o["rule"] == name]
    assert not orphan["removable"] and orphan["cut"]
    probation._clear(vm)                                      # the state gone: the rule is nobody's
    (orphan,) = [o for o in c.find_orphan_rules() if o["rule"] == name]
    assert orphan["removable"]


@pytest.mark.parametrize("grouped", [False, True], ids=["per-address", "grouped"])
def test_a_probation_holds_its_own_rule_never_a_gone_cards_block_that_cuts_it(monkeypatch, grouped):
    """U1 (BLK2b4c): a VM's block, the VM deleted with its card, the address given to a new VM put in
    probation — the block cuts the new VM, which Glorfindel holds for its port rule alone: an orphan, removable;
    the probation's own rule stays. Before the fix the probation held both (LEV4's `_held_vms`)."""
    from glorfindel.providers.azure import grouped_names
    monkeypatch.setattr(grouped_names, "GROUPED", grouped)
    f, c, vm = _world()
    assert c.block_suspicious_ip(ATTACKER, vm)["status"] == "blocked"
    blocks = {n for g in f.nsgs.values() for n in g["rules"] if n.startswith("glorfindel-block-")}
    assert blocks
    old = f.vms.pop(key(vm))["nics"][0]
    nsg = f.nics.pop(key(old))["nsg"]
    api = f.add_vm("rg-app", "api", [{"rg": "rg-app", "name": "api-nic", "ips": ["10.0.1.4"],
                                      "subnet": next(iter(f.subnets.values()))["id"], "nsg": nsg}])
    _prepared(api)
    assert probation.place_ports(c, api) == ""
    (name,) = _ours(f)
    orphans = {o["rule"]: o for o in c.find_orphan_rules()}
    assert name not in orphans
    assert blocks <= set(orphans) and all(orphans[b]["removable"] for b in blocks), orphans
    for b in blocks:
        assert c.remove_orphan_rule(orphans[b])["removed"]
    assert set(_ours(f)) == {name}


def test_an_unreadable_probation_makes_no_rule_of_ours_an_orphan():
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.PROBATION_DIR.joinpath("broken.json").write_text("{not json")
    assert c.find_orphan_rules() == []


def test_the_reset_keeps_a_live_probations_rule_and_takes_off_a_stale_one():
    """A reset (`--from-azure`) sweeps the VM's rules: a live probation's stays (its end takes it off); this
    NIC's rule that no probation holds goes; an unreadable state: none goes."""
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    (name,) = _ours(f)
    c.sweep_vm_rules(vm)
    assert name in _ours(f)
    probation._file(vm).write_text("{not json")
    c.sweep_vm_rules(vm)
    assert name in _ours(f)
    probation._clear(vm)
    c.sweep_vm_rules(vm)
    assert _ours(f) == {}


def test_the_end_takes_the_rule_off_and_reads_it_gone():
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.confirm(vm)
    before = _flows(f, vm)
    out = probation.end(c, vm, by="t")
    assert out["status"] == "ended" and len(out["removed"]) == 1 and _ours(f) == {}
    assert probation.load(vm) is None
    assert _flows(f, vm) == before | {(INTERNET, 22), (INTERNET, 3389)}


def test_an_end_whose_removal_fails_keeps_the_state_ending():
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    c._delete_rule = lambda *a: "rg-app/nsg-web: 403 Forbidden"
    out = probation.end(c, vm, by="t")
    assert out["status"] == "partial" and probation.load(vm)["status"] == "ending" and _ours(f)
    assert probation.due() and probation.due()[0]["resource_id"] == vm


def test_a_held_lift_abandons_its_pending_probation():
    f, c, vm = _world(rules=[_allow("ssh-any", 200, "Internet", 22), _allow("office-ssh", 300, f"{OFFICE}/32", 22)])
    _prepared(vm)
    assert probation.place_ports(c, vm)
    probation.abandon(vm)
    assert probation.load(vm) is None


def test_a_suspended_probation_keeps_its_rules_placements_at_the_next_lift():
    """§6.5: reisolated during the probation, the rule left; the next lift's preparation keeps its placements
    and its reisolations, and places the same rule again (one rule, never two)."""
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.confirm(vm)
    probation.suspend(vm, "detection in the guest")
    st = probation.prepare(vm, verdict={"kind": "probation"}, incident={})
    assert st["reisolations"] == 1 and probation.placements(st)
    assert probation.place_ports(c, vm) == ""
    assert len(_ours(f)) == 1


def test_the_dry_run_writes_nothing():
    f, c, vm = _world()
    c.dry_run = True
    _prepared(vm)
    assert probation.place_ports(c, vm) == "" and _ours(f) == {}


def test_the_rule_is_read_as_glorfindels_own_by_the_turned_names():
    from glorfindel.providers.azure.turned import _TURNED_NAMES
    assert any("glorfindel-probation-x".startswith(p) for p in _TURNED_NAMES)



# ── The reassertion (§7.3, L5) ─────────────────────────────────────────────────────────────────

def _placed(mode="non_disruptive", **world):
    """An active probation whose rule is placed, the VM ready (its mode not held by its readiness)."""
    from glorfindel import readiness
    from glorfindel.config import AutonomyConfig
    f, c, vm = _world(**world)
    readiness.record_assessment(readiness._verdict("web", []), vm)
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.confirm(vm)
    return f, c, vm, AutonomyConfig(default=mode)


def _pass(c, autonomy):
    from glorfindel.reassert_probation import reassert_probations
    report = []
    reassert_probations(c, autonomy, report)
    return report


def _cards(vm):
    from glorfindel import escalations
    return [e for e in escalations.all_escalations() if e["signal_id"].startswith("reassert-probation-")
            and e.get("resource_id") == vm]


def _gone(f):
    for g in f.nsgs.values():
        for n in [n for n in g["rules"] if n.startswith("glorfindel-probation")]:
            del g["rules"][n]


def test_a_rule_in_place_is_read_like_a_block_and_said_verified():
    f, c, vm, autonomy = _placed()
    assert _pass(c, autonomy) == []
    assert probation.load(vm)["ports_rule"]["verified_at"] and not _cards(vm)


def test_a_rule_gone_is_put_back_once_outside_human_only_then_only_said():
    f, c, vm, autonomy = _placed()
    before = _flows(f, vm)
    _gone(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["reapplied"]
    assert _ours(f) and _flows(f, vm) == before and probation.load(vm)["ports_reasserted"] == 1
    _gone(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert _ours(f) == {} and len(_cards(vm)) == 1                     # never a fight (L5)
    assert _pass(c, autonomy) == [] and len(_cards(vm)) == 1           # said once, never a card a pass


def test_a_rule_put_back_whose_write_answers_429_stays_placed_and_named():
    """PRB1, §6.5: a live probation, the VM out of its quarantine; its rule gone (a `terraform apply`), the
    reassertion puts it back once, the write lands and answers a 429. Read present, it stays on the NSG and
    named — the administration ports never open again from the Internet by our own rollback; said, as a
    put back that could not be read back."""
    f, c, vm, autonomy = _placed()
    before = _flows(f, vm)
    (name,) = _ours(f)
    _gone(f)
    put = c._put_probation_rule

    def landed_then_429(p):
        put(p)
        raise RuntimeError("(TooManyRequests) rule.write: retry later")
    c._put_probation_rule = landed_then_429
    deletes = _deletes(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    state = probation.load(vm)
    assert list(_ours(f)) == [name] and _deletes(f) == deletes and _flows(f, vm) == before
    assert state["status"] == "active" and _named(state) == [name] and not state.get("cancelled")
    del c._put_probation_rule
    assert probation.end(c, vm, by="t")["status"] == "ended" and _ours(f) == {}


def _on(f, nsg) -> list:
    """Our probation rules on one NSG of the VM's group (PRB3: which placement holds)."""
    from .fake_azure import nsg_id
    return [n for n in f.nsgs[key(nsg_id("rg-app", nsg))]["rules"] if n.startswith("glorfindel-probation")]


def _throttled_write(f, n, phase):
    """The n-th rule write from now answers a 429: `before` it lands, or `after` (landed, its answer lost)."""
    from .fake_azure import throttled
    seen = []

    def chaos(op, at, write):
        if op != "rule.write":
            return
        seen.extend([op] if at == "before" else [])
        if at == phase and len(seen) == n:
            raise throttled(op)
    f.chaos = chaos


def _admin_open(f, vm, nic) -> set:
    """The administration ports of one card the Internet reaches."""
    flows = open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}, vm, PROBES)
    return {x[4] for x in flows if x[0] == nic and x[3] == INTERNET and x[4] in (22, 3389)}


@pytest.mark.parametrize("fault", ["before-429", "after-429", "read_back"])
def test_a_put_back_on_two_cards_never_takes_off_the_rule_it_placed(monkeypatch, fault):
    """PRB3 (#1806): a live probation, the VM out of its quarantine, two cards each behind its own NSG; both
    rules gone (a `terraform apply`). The reassertion puts them back once: the first lands, the second's write
    answers a 429 (`before` it lands, or `after`), or the second reads back wrong. The placing's rollback took
    off the first again — its administration ports open from the Internet again, by our own hand. Now, in
    the reassertion, a rule placed stays placed and named; the alert names the placement that is missing,
    once; the state still names every placement, and the end takes them off."""
    from glorfindel.providers.azure import probation_rule
    f, c, vm, autonomy = _placed(second=True)
    assert _on(f, "nsg-web") and _on(f, "nsg-web2") and not _admin_open(f, vm, "web-nic")
    _gone(f)
    assert _admin_open(f, vm, "web-nic") == {22, 3389}
    holds = probation_rule.holds
    if fault == "read_back":
        monkeypatch.setattr(probation_rule, "holds", lambda rules, ips, name, *a: (
            "the rule read back is not the one written" if "web-nic2" in name else holds(rules, ips, name, *a)))
    else:
        _throttled_write(f, 2, fault.split("-")[0])
    deletes = _deletes(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert _deletes(f) == deletes and _on(f, "nsg-web") and not _admin_open(f, vm, "web-nic")
    state = probation.load(vm)
    assert state["status"] == "active" and state["ports_rule"]["status"] == "held"
    assert set(_on(f, "nsg-web") + _on(f, "nsg-web2")) <= set(_named(state)) and len(_named(state)) == 2
    (card,) = _cards(vm)
    assert "nsg-web2" in card["reason"] and "could not be placed again" in card["reason"]
    monkeypatch.setattr(probation_rule, "holds", holds)
    f.chaos = lambda *a: None
    assert _pass(c, autonomy) == [] and len(_cards(vm)) == 1              # said once, never a fight
    assert probation.end(c, vm, by="t")["status"] == "ended" and _ours(f) == {}


@pytest.mark.parametrize("read", [{"status": "unreadable"}, None])
def test_a_put_back_whose_state_cannot_be_read_at_its_rollback_takes_nothing_off(monkeypatch, read):
    """PRB3 r1: the put-back on two cards, the second's write refused — and the probation's state read
    unreadable (or gone) at the moment the rollback asks whether this is a lift. Read `== "active"`, that
    state was a lift's: the rule placed on the first card taken off, its administration ports open from the
    Internet. Only a lift known as one (`pending`) takes off what it wrote: nothing is deleted."""
    import sys
    f, c, vm, autonomy = _placed(second=True)
    _gone(f)
    load = probation.load
    monkeypatch.setattr(probation, "load", lambda rid: (
        read if sys._getframe(1).f_code.co_name == "_probation_lifted" else load(rid)))
    _throttled_write(f, 2, "before")
    deletes = _deletes(f)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert _deletes(f) == deletes and _on(f, "nsg-web") and not _admin_open(f, vm, "web-nic")
    state = load(vm)
    assert state["status"] == "active" and state["ports_rule"]["status"] == "held"
    assert set(_on(f, "nsg-web")) <= set(_named(state))


def test_a_lift_on_two_cards_still_takes_off_what_it_wrote_when_the_next_write_fails():
    """PRB3, §7.5: at the lift the VM is still in its quarantine — the rule written on the first card is
    taken off again when the second's write fails, the lift held, nothing left on the cloud."""
    f, c, vm = _world(second=True)
    _prepared(vm)
    _throttled_write(f, 2, "before")
    assert "cannot be written" in probation.place_ports(c, vm)
    assert _ours(f) == {} and probation.load(vm)["ports_rule"]["status"] == "held"


def test_a_rule_left_by_a_put_back_refused_is_read_again_and_its_loss_said():
    """PRB3 (#1806): the put back's write lands and answers a 429 — the rule left, read present, the state
    `held`. The reassertion read only a `placed` rule: that one gone again, nothing said until the probation's
    end. Now read as a placed one: there, verified; gone, said once (never put back twice: L5)."""
    f, c, vm, autonomy = _placed()
    (name,) = _ours(f)
    _gone(f)
    _throttled_write(f, 1, "after")
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert probation.load(vm)["ports_rule"]["status"] == "held" and list(_ours(f)) == [name]
    f.chaos = lambda *a: None
    assert _pass(c, autonomy) == [] and probation.load(vm)["ports_rule"].get("verified_at")
    _gone(f)
    writes = len([e for e in f.journal if e["op"] == "rule.write"])
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    (card,) = [e for e in _cards(vm) if e.get("status") == "pending"]
    assert "again, after it was put back once" in card["reason"]
    assert _pass(c, autonomy) == [] and len([e for e in _cards(vm) if e.get("status") == "pending"]) == 1
    assert len([e for e in f.journal if e["op"] == "rule.write"]) == writes and _ours(f) == {}


def test_in_human_only_a_rule_gone_is_said_once_never_put_back():
    f, c, vm, autonomy = _placed("human_only")
    _gone(f)
    writes = len([e for e in f.journal if e["op"] == "rule.write"])
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert _pass(c, autonomy) == []
    assert _ours(f) == {} and len(_cards(vm)) == 1 and "human_only" in _cards(vm)[0]["reason"]
    assert len([e for e in f.journal if e["op"] == "rule.write"]) == writes


def test_a_rule_read_back_says_the_alert_again_when_it_goes_again():
    f, c, vm, autonomy = _placed("human_only")
    _gone(f)
    _pass(c, autonomy)
    assert probation.load(vm)["ports_rule"]["alerted_at"]
    probation.place_ports(c, vm)                                        # a human put it back
    assert _pass(c, autonomy) == [] and "alerted_at" not in probation.load(vm)["ports_rule"]


def test_a_rule_that_cannot_be_read_is_said_and_nothing_is_written():
    f, c, vm, autonomy = _placed()
    c.probation_rule_state = lambda *a: "unknown"
    writes = len([e for e in f.journal if e["op"] == "rule.write"])
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["unreadable"]
    assert len([e for e in f.journal if e["op"] == "rule.write"]) == writes and not _cards(vm)


def test_a_dry_run_reads_nothing_and_a_suspended_probations_rule_gone_is_never_put_back():
    """A suspended probation is read since INV6b (its rule displaced said, tests/unit/test_probation_displaced.py),
    never written: its rule gone, its next lift places it (§6.5)."""
    f, c, vm, autonomy = _placed()
    _gone(f)
    c.dry_run = True
    assert _pass(c, autonomy) == [] and _ours(f) == {}
    c.dry_run = False
    probation.suspend(vm, "reisolated")
    assert _pass(c, autonomy) == [] and _ours(f) == {}


def _nsg(f, rg, name) -> dict:
    from .fake_azure import nsg_id
    return f.nsgs[key(nsg_id(rg, name))]


def _add(f, rg, nsg, rule):
    from .fake_azure import FakeAzure, _rule_record
    FakeAzure._put_rule(_nsg(f, rg, nsg), _rule_record(rule))


@pytest.mark.parametrize("rg, nsg, rule", [
    ("rg-app", "nsg-web", _allow("rdp-early", 150, "Internet", 3389)),            # a wide allow now before it
    ("rg-app", "nsg-web", _allow("vpn-ssh", 250, "198.51.100.0/24", 22)),         # a narrow one now after it
    ("rg-net", "nsg-subnet", _allow("vpn-sub", 90, "198.51.100.0/24", 22)),        # admitted on the subnet, its
])                                                                                # way through the NIC's 300
def test_a_rule_whose_precedence_moved_is_said_once_never_moved(rg, nsg, rule):
    """LEV4 r1: the precedence read again at each pass, with the narrow sources the chain admits now."""
    f, c, vm, autonomy = _placed()
    assert _pass(c, autonomy) == []
    ours, writes = _ours(f), len([e for e in f.journal if e["op"] == "rule.write"])
    _add(f, rg, nsg, rule)
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert len(_cards(vm)) == 1 and "no longer in its place" in _cards(vm)[0]["reason"]
    assert probation.load(vm)["ports_rule"]["displaced_at"]
    assert _pass(c, autonomy) == [] and len(_cards(vm)) == 1             # said once, never a card a pass
    assert _ours(f) == ours and len([e for e in f.journal if e["op"] == "rule.write"]) == writes


def test_a_rule_back_in_its_place_is_verified_and_its_alert_forgotten():
    f, c, vm, autonomy = _placed()
    _add(f, "rg-app", "nsg-web", _allow("rdp-early", 150, "Internet", 3389))
    _pass(c, autonomy)
    del _nsg(f, "rg-app", "nsg-web")["rules"]["rdp-early"]
    assert _pass(c, autonomy) == []
    rule = probation.load(vm)["ports_rule"]
    assert "displaced_at" not in rule and rule["verified_at"]


def test_a_narrow_source_closed_since_the_placing_never_holds_the_rule_back():
    """The narrow sources read now: an office closed since the placing is no longer one the rule must pass."""
    f, c, vm, autonomy = _placed()
    del _nsg(f, "rg-app", "nsg-web")["rules"]["office-ssh"]
    assert _pass(c, autonomy) == [] and not _cards(vm)


# ── The card itself moved (LEV4 r2) ─────────────────────────────────────────────────────────────────

def _nic(f, name="web-nic") -> dict:
    from .fake_azure import nic_id
    return f.nics[key(nic_id("rg-app", name))]


def _attach(f, vm, name, ips, nsg):
    """A card added to the VM during the probation, on its subnet, behind `nsg` (an id, or None)."""
    import copy

    from .fake_azure import nic_id
    rid = nic_id("rg-app", name)
    f.nics[key(rid)] = {**copy.deepcopy(_nic(f)), "id": rid, "ips": list(ips), "nsg": nsg, "design_nsg": nsg}
    f.vms[key(vm)]["nics"].append(rid)


def _said_once(f, c, vm, autonomy):
    """Displaced: an alert once, `displaced_at`, nothing written — never put back, never moved."""
    ours, writes = _ours(f), len([e for e in f.journal if e["op"] == "rule.write"])
    assert c.probation_rule_state(vm, probation.placements(probation.load(vm))) == "displaced"
    assert [r["outcome"] for r in _pass(c, autonomy)] == ["escalated"]
    assert len(_cards(vm)) == 1 and probation.load(vm)["ports_rule"]["displaced_at"]
    assert _pass(c, autonomy) == [] and len(_cards(vm)) == 1
    assert _ours(f) == ours and len([e for e in f.journal if e["op"] == "rule.write"]) == writes


def test_a_card_whose_address_changed_is_displaced_never_present():
    """The review's probe: the rule aims at 10.0.1.4, the card is now 10.0.1.9 — the internet reaches 22
    and 3389 again; the rule is still on its NSG, in its precedence, and protects nothing."""
    f, c, vm, autonomy = _placed()
    assert {(INTERNET, 22), (INTERNET, 3389)}.isdisjoint(_flows(f, vm))
    _nic(f)["ips"] = ["10.0.1.9"]
    assert {(INTERNET, 22), (INTERNET, 3389)} <= _flows(f, vm)
    _said_once(f, c, vm, autonomy)


def test_a_card_given_a_second_address_is_displaced():
    f, c, vm, autonomy = _placed()
    _nic(f)["ips"] = ["10.0.1.4", "10.0.1.10"]
    assert (INTERNET, 22) in _flows(f, vm)
    _said_once(f, c, vm, autonomy)


def test_a_card_added_open_to_the_internet_is_displaced():
    """A card added during the probation: no placement aims at it, and the internet reaches it on 22."""
    from .fake_azure import nsg_id
    f, c, vm, autonomy = _placed()
    _attach(f, vm, "web-nic2", ["10.0.1.20"], nsg_id("rg-app", "nsg-web"))
    assert (INTERNET, 22) in _flows(f, vm)
    _said_once(f, c, vm, autonomy)


def test_a_card_added_that_the_internet_never_reaches_leaves_the_rule_present():
    """A card without placement is displaced only when an administration port reaches it from the
    internet: one closed by its NSG needs no rule — never an alert."""
    f, c, vm, autonomy = _placed()
    closed = f.add_nsg("rg-app", "nsg-closed", [_allow("https-any", 300, "Internet", 443)])
    _attach(f, vm, "web-nic2", ["10.0.1.20"], closed)
    assert {(INTERNET, 22), (INTERNET, 3389)}.isdisjoint(_flows(f, vm))
    assert _pass(c, autonomy) == [] and not _cards(vm)
    assert probation.load(vm)["ports_rule"]["verified_at"]


def test_a_card_moved_to_another_subnet_is_displaced():
    """The rule on the subnet's NSG; the card moved to a subnet whose NSG lets the internet in: the NSG of
    the placement no longer carries the card."""
    f, c, vm, autonomy = _placed(own=False, subnet=[
        _allow("office-ssh", 200, f"{OFFICE}/32", 22), _allow("ssh-any", 300, "Internet", 22),
        _allow("rdp-any", 310, "*", 3389)])
    assert [p["nsg_name"] for p in probation.placements(probation.load(vm))] == ["nsg-subnet"]
    assert (INTERNET, 22) not in _flows(f, vm)
    other = f.add_subnet("rg-net", "vnet", "app2", f.add_nsg("rg-net", "nsg-app2", [_allow("all-in", 100, "*", "*")]))
    _nic(f)["subnet"] = other
    assert (INTERNET, 22) in _flows(f, vm)
    _said_once(f, c, vm, autonomy)


# ── The minors of the first review (LEV4 r1) ───────────────────────────────────────────────────────────

def test_a_held_lift_after_a_reisolation_goes_back_to_suspended_never_left_pending(monkeypatch):
    """A lift held after its probation was prepared: the VM stays in quarantine — a state left pending would
    read it as live (its signals the probation's). Back to suspended, its rule still named."""
    from glorfindel.providers.azure import probation_rule
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.confirm(vm)
    probation.suspend(vm, "detection in the guest")
    _prepared(vm)
    monkeypatch.setattr(probation_rule, "holds", lambda *a: "the rule read back is not the one written")
    assert probation.place_ports(c, vm)
    probation.abandon(vm)
    st = probation.load(vm)
    assert st["status"] == "suspended" and probation.in_probation(vm) is None and st["reisolations"] == 1


def test_a_rollback_keeps_its_placements_for_al1s_window_then_forgets_them(monkeypatch):
    """A rule written then taken off by the rollback (the CLI's process, gone since): its rows land minutes
    later under Glorfindel's identity — still read as its own until AL1's window has passed."""
    from datetime import datetime, timedelta, timezone

    from glorfindel.providers.azure import probation_rule
    from glorfindel.providers.azure.activity import recorded_targets
    from glorfindel.response.state import WRITTEN_KEEP_S
    f, c, vm = _world()
    _prepared(vm)
    monkeypatch.setattr(probation_rule, "holds", lambda *a: "the rule read back is not the one written")
    assert probation.place_ports(c, vm) and _ours(f) == {}
    (gone,) = probation.load(vm)["cancelled"]
    probation.abandon(vm)
    assert probation.load(vm)["status"] == "abandoned" and probation.in_probation(vm) is None
    assert f"s/rg-app/nsg-web/{gone['names'][0]}".lower() in recorded_targets()
    later = datetime.now(timezone.utc) + timedelta(seconds=WRITTEN_KEEP_S + 1)
    assert not probation.forget(vm) and probation.load(vm)
    assert probation.forget(vm, now=later) and probation.load(vm) is None


def test_an_end_in_dry_run_writes_nothing_its_state_neither():
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.confirm(vm)
    before = (dict(probation.load(vm)), _ours(f))
    c.dry_run = True
    out = probation.end(c, vm, by="t")
    assert out["status"] == "dry_run" and out["removed"]
    assert (probation.load(vm), _ours(f)) == before


def test_a_reset_says_a_suspended_probation_never_ends_by_its_clock(monkeypatch):
    from click.testing import CliRunner
    from rich.console import Console

    from glorfindel import cli
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.confirm(vm)
    probation.suspend(vm, "detection in the guest")
    assert c.block_suspicious_ip("198.51.100.7", vm, scope="vm")["status"] == "blocked"
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **_k: c)
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    monkeypatch.setattr(cli, "console", Console(width=400))
    res = CliRunner().invoke(cli.cli, ["reset", vm, "--yes"])
    assert "Reset complete" in res.output, res.output
    assert "suspended" in res.output and "glorfindel probation end rg-app/web" in res.output, res.output
    probation.confirm(vm)
    assert probation.left_said(vm) == ""


# ── The minors of the second review (LEV4 r2) ──────────────────────────────────────────────────────────

def test_a_held_lift_whose_rule_stays_is_never_said_reisolated():
    """A lift held after its rule was placed: suspended, the rule kept — said as a held lift, never as a
    reisolation; a reisolation still says so."""
    f, c, vm = _world()
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    probation.abandon(vm)
    st = probation.load(vm)
    assert st["status"] == "suspended" and not st.get("reisolations")
    for text in (probation.left_said(vm), probation.said(st)):
        assert "reisolated" not in text and "lift was held" in text, text
    probation.suspend(vm, "detection in the guest")
    assert "reisolated during it" in probation.left_said(vm)
    assert "reisolated during it" in probation.said(probation.load(vm))


def test_an_abandoned_probation_is_never_said_with_a_clock(monkeypatch):
    """`glorfindel probation status` on an abandoned state: what it is, never « PROBATION · until »."""
    from click.testing import CliRunner
    from rich.console import Console

    from glorfindel import cli
    from glorfindel.providers.azure import probation_rule
    f, c, vm = _world()
    _prepared(vm)
    monkeypatch.setattr(probation_rule, "holds", lambda *a: "the rule read back is not the one written")
    assert probation.place_ports(c, vm)
    probation.abandon(vm)
    assert probation.load(vm)["status"] == "abandoned"
    monkeypatch.setattr(cli, "console", Console(width=400))
    res = CliRunner().invoke(cli.cli, ["probation", "status", vm])
    assert res.exit_code == 0 and "abandoned" in res.output and "until" not in res.output, res.output


def test_a_wide_allow_on_a_port_the_chain_closes_never_holds_the_rule_back():
    """RDP open to all on the card but closed by its subnet, SSH open on both: the rule closes SSH, read back
    against the ports the chain leaves open — never held for an RDP the internet can't reach (LEV4 r2)."""
    f, c, vm = _world(rules=[_allow("rdp-any", 100, "*", 3389), _allow("ssh-any", 300, "Internet", 22)],
                      subnet=[_allow("ssh-all", 100, "*", 22)])
    assert (INTERNET, 22) in _flows(f, vm) and (INTERNET, 3389) not in _flows(f, vm)
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    assert not _flows(f, vm) & {(INTERNET, 22), (INTERNET, 3389)}
    probation.confirm(vm)
    assert c.probation_rule_state(vm, probation.placements(probation.load(vm))) == "present"


# ── A deny by service tag never closes the whole internet (LEV4 r3) ────────────────────────────────────

def _deny(name, priority, source, port):
    return SecurityRule(name=name, priority=priority, direction="Inbound", access="Deny", protocol="Tcp",
                        source_address_prefix=source, source_port_range="*", destination_address_prefix="*",
                        destination_port_range=str(port))


@pytest.mark.parametrize("source", ["AzureCloud", "Storage", "storage", "::/0", "198.51.100.0/24"])
def test_a_deny_from_a_tag_or_a_part_of_the_internet_before_a_wide_allow_still_needs_the_rule(source):
    """The review's probe A: a customer's deny from `Storage` (or `AzureCloud`, a narrow range, the other
    family's whole range) on SSH, then SSH open to the internet — the deny closes that part only, the
    internet still reaches 22: the rule is placed, never `not_needed`."""
    f, c, vm = _world(rules=[_deny("no-cloud-ssh", 150, source, 22), _allow("ssh-any", 300, "Internet", 22)])
    assert (INTERNET, 22) in _flows(f, vm)
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    assert probation.placements(probation.load(vm)) and _ours(f)
    assert (INTERNET, 22) not in _flows(f, vm)


@pytest.mark.parametrize("source", ["*", "Any", "Internet", "INTERNET", "0.0.0.0/0"])
def test_a_deny_from_the_whole_internet_before_the_allow_needs_no_rule(source):
    """The other side: a deny the whole internet falls in closes the port — nothing written."""
    f, c, vm = _world(rules=[_deny("no-ssh", 150, source, 22), _allow("ssh-any", 300, "Internet", 22)])
    assert (INTERNET, 22) not in _flows(f, vm)
    _prepared(vm)
    assert probation.place_ports(c, vm) == ""
    assert not probation.placements(probation.load(vm)) and _ours(f) == {}


def test_a_tag_deny_on_the_subnet_never_hides_a_wide_allow_added_before_the_rule():
    """The review's probe B: a deny from `Storage` on SSH in the subnet's NSG; the rule placed (RDP open), the
    probation confirmed; the customer adds SSH open to the internet before the rule on the card's NSG — the
    internet reaches 22 again: displaced, never present."""
    f, c, vm, autonomy = _placed(subnet_rules=[_deny("no-storage-ssh", 90, "Storage", 22)])
    assert {(INTERNET, 22), (INTERNET, 3389)}.isdisjoint(_flows(f, vm))
    _add(f, "rg-app", "nsg-web", _allow("ssh-early", 150, "Internet", 22))
    assert (INTERNET, 22) in _flows(f, vm)
    _said_once(f, c, vm, autonomy)


def test_our_rule_rewritten_from_a_tag_is_never_read_as_written():
    """The rule is a deny from `Internet`: its source rewritten to a tag closes that tag's ranges only."""
    f, c, vm, autonomy = _placed()
    (name, _), = _ours(f).items()
    rule = _nsg(f, "rg-app", "nsg-web")["rules"][name]
    assert c.probation_rule_state(vm, probation.placements(probation.load(vm))) == "present"
    rule["source_address_prefix"] = "AzureCloud"
    assert (INTERNET, 22) in _flows(f, vm)
    assert c.probation_rule_state(vm, probation.placements(probation.load(vm))) != "present"


# ── A deny closes a port to the whole internet only when each of its fields is certain (LEV4 r4) ───────

ASG = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Network/applicationSecurityGroups/asg-jump"


def _deny_by(name, priority, port, source="*", sources=None, src_asg=False, dst_asg=False, destination="*",
             protocol="Tcp", source_ports="*"):
    """A deny of the customer, each field drawn: a group on either side (the card is in none), a destination, a
    protocol, source ports."""
    from azure.mgmt.network.models import ApplicationSecurityGroup
    return SecurityRule(name=name, priority=priority, direction="Inbound", access="Deny", protocol=protocol,
                        source_address_prefix=None if (src_asg or sources) else source,
                        source_address_prefixes=sources,
                        source_application_security_groups=[ApplicationSecurityGroup(id=ASG)] if src_asg else None,
                        source_port_range=source_ports,
                        destination_address_prefix=None if dst_asg else destination,
                        destination_application_security_groups=[ApplicationSecurityGroup(id=ASG)] if dst_asg else None,
                        destination_port_range=str(port))


def _run(rules):
    f, c, vm = _world(rules=rules)
    before = _flows(f, vm)
    _prepared(vm)
    out = probation.place_ports(c, vm)
    return f, vm, before, out, _flows(f, vm)


@pytest.mark.parametrize("kw", [dict(src_asg=True), dict(dst_asg=True)], ids=["from-a-group", "to-a-group"])
def test_a_deny_that_names_an_application_group_never_closes_the_port_for_all(kw):
    """The review's probes (round 4): a deny of SSH from a group (a jump host's), or from everyone to a group (the
    subnet's « db » tier) — the card is in none: the internet still reaches 22 past it. The rule is placed,
    never `not_needed`."""
    f, vm, before, out, after = _run([_deny_by("no-jump-ssh", 150, 22, **kw), _allow("ssh-any", 300, "Internet", 22)])
    assert (INTERNET, 22) in before
    assert out == "" and probation.placements(probation.load(vm)) and _ours(f)
    assert (INTERNET, 22) not in after


def test_a_deny_to_an_application_group_never_hides_a_narrow_allow_from_the_floor():
    """The review's probe: a deny of SSH to a group the card is not in, then the office's SSH (a /32 at 200), RDP
    open to all — the rule goes after the office, never before: the office keeps SSH (Q10)."""
    f, vm, before, out, after = _run([_deny_by("no-db-ssh", 150, 22, dst_asg=True),
                                      _allow("office-ssh", 200, f"{OFFICE}/32", 22), _allow("rdp-any", 310, "*", 3389)])
    assert {(OFFICE, 22), (INTERNET, 3389)} <= before
    assert out == "" and (OFFICE, 22) in after and (INTERNET, 3389) not in after
    (p,) = probation.placements(probation.load(vm))
    assert 200 < p["priority"] < 310


def test_an_allow_to_an_application_group_never_hides_the_narrow_allow_after_it():
    """The same reading for an allow (LEV4 r4): the office's SSH to a group the card is not in (150), then to
    everyone (250), SSH open to all at 300 — the office passes by 250: the rule goes after it."""
    from azure.mgmt.network.models import ApplicationSecurityGroup
    to_group = SecurityRule(name="office-db", priority=150, direction="Inbound", access="Allow", protocol="Tcp",
                            source_address_prefix=f"{OFFICE}/32", source_port_range="*",
                            destination_application_security_groups=[ApplicationSecurityGroup(id=ASG)],
                            destination_port_range="22")
    f, vm, before, out, after = _run([to_group, _allow("office-ssh", 250, f"{OFFICE}/32", 22),
                                      _allow("ssh-any", 300, "Internet", 22)])
    assert {(OFFICE, 22), (INTERNET, 22)} <= before
    assert out == "" and (OFFICE, 22) in after and (INTERNET, 22) not in after


@pytest.mark.parametrize("kw", [dict(src_asg=True), dict(dst_asg=True)], ids=["from-a-group", "to-a-group"])
def test_a_group_deny_on_the_subnet_never_hides_a_wide_allow_added_before_the_rule(kw):
    """The review's probes: a group's deny of SSH on the subnet, then everything open; the rule placed, the
    customer opens SSH to the internet before it on the card's NSG — displaced, never present."""
    f, c, vm, autonomy = _placed(subnet=[_deny_by("no-jump-ssh", 90, 22, **kw), _allow("all-in", 100, "*", "*")])
    assert probation.placements(probation.load(vm))
    _add(f, "rg-app", "nsg-web", _allow("ssh-early", 150, "Internet", 22))
    assert (INTERNET, 22) in _flows(f, vm)
    _said_once(f, c, vm, autonomy)


@pytest.mark.parametrize("kw", [dict(destination="AzureCloud"),
                                dict(source_ports="1024-65535"), dict(source_ports="0-1023"),
                                dict(destination="10.0.2.0/24"), dict(destination="10.0.1.4 0"),
                                dict(protocol="Udp"), dict(protocol="Icmp")],
                         ids=["to-a-tag", "high-source-ports", "low-source-ports",
                              "to-another-range", "to-unreadable", "udp", "icmp"])
def test_a_deny_with_a_field_not_certain_never_closes_the_port_for_all(kw):
    """One field at a time (LEV4 r4): the destination a tag other than `VirtualNetwork` (its ranges are not
    read), another range, an unreadable one; the deny from some source ports only (the others get through); a
    protocol that is not TCP. The port is read open: the rule placed — never a port left open in silence."""
    f, vm, before, out, after = _run([_deny_by("no-ssh", 150, 22, **kw), _allow("ssh-any", 300, "Internet", 22)])
    assert out == "" and probation.placements(probation.load(vm)) and _ours(f)
    assert (INTERNET, 22) not in after


@pytest.mark.parametrize("kw", [dict(), dict(source="Internet", destination="10.0.1.4"),
                                dict(source="0.0.0.0/0", destination="10.0.1.0/24", protocol="*"),
                                dict(destination="10.0.1.4/32", source_ports="0-65535"), dict(destination="Any"),
                                dict(destination="VirtualNetwork"), dict(destination="virtualnetwork")],
                         ids=["star", "to-the-card", "to-its-subnet", "every-source-port", "to-any", "to-vnet",
                              "to-vnet-lower"])
def test_a_deny_with_every_field_certain_closes_the_port_and_needs_no_rule(kw):
    """The other side: every field certain — the whole internet, TCP (or any), every source port, the card's
    address (`VirtualNetwork` holds it: a card's private address is always in its VNet's space, LEV4 r5) — the
    port is closed there: nothing written."""
    f, vm, before, out, after = _run([_deny_by("no-ssh", 150, 22, **kw), _allow("ssh-any", 300, "Internet", 22)])
    assert (INTERNET, 22) not in before
    assert out == "" and not probation.placements(probation.load(vm)) and _ours(f) == {}


@pytest.mark.parametrize("sources", [["Storage", "AzureCloud"], ["198.51.100.0/24", "::/0"]])
def test_a_deny_from_a_list_with_no_whole_internet_in_it_never_closes_the_port(sources):
    f, vm, before, out, after = _run([_deny_by("d", 150, 22, sources=sources), _allow("ssh-any", 300, "Internet", 22)])
    assert (INTERNET, 22) in before and (INTERNET, 22) not in after and out == ""


@pytest.mark.parametrize("sources", [["*", "Storage"], ["Storage", "0.0.0.0/0"]])
def test_a_deny_from_a_list_that_holds_the_whole_internet_closes_the_port(sources):
    f, vm, before, out, after = _run([_deny_by("d", 150, 22, sources=sources), _allow("ssh-any", 300, "Internet", 22)])
    assert (INTERNET, 22) not in before and _ours(f) == {}


@pytest.mark.parametrize("source", [" internet ", "ANY", "0.0.0.0/0 ", "0::/0", "0.0.0.0/00", "0.0.0.0"])
def test_a_deny_from_an_odd_spelling_never_leaves_the_port_open(source):
    f, vm, before, out, after = _run([_deny_by("d", 150, 22, source=source), _allow("ssh-any", 300, "Internet", 22)])
    assert (INTERNET, 22) not in after and out == ""


@pytest.mark.parametrize("field, value", [("source_port_range", "1024-65535"), ("protocol", "Udp"),
                                          ("destination_address_prefixes", ["10.0.2.0/24"])])
def test_our_rule_rewritten_with_a_field_not_certain_is_never_read_as_written(field, value):
    """Read back by the same reading (LEV4 r4): its source ports narrowed, its protocol changed, its destination
    another range — it no longer closes the internet for all, never `present`."""
    f, c, vm, autonomy = _placed()
    (name, _), = _ours(f).items()
    _nsg(f, "rg-app", "nsg-web")["rules"][name][field] = value
    assert {(INTERNET, 22), (INTERNET, 3389)} & _flows(f, vm)
    assert c.probation_rule_state(vm, probation.placements(probation.load(vm))) != "present"


def test_our_rule_rewritten_to_an_application_group_is_never_read_as_written():
    from azure.mgmt.network.models import ApplicationSecurityGroup
    f, c, vm, autonomy = _placed()
    (name, _), = _ours(f).items()
    rule = _nsg(f, "rg-app", "nsg-web")["rules"][name]
    rule["destination_address_prefixes"] = None
    rule["destination_application_security_groups"] = [ApplicationSecurityGroup(id=ASG)]
    assert {(INTERNET, 22), (INTERNET, 3389)} & _flows(f, vm)
    assert c.probation_rule_state(vm, probation.placements(probation.load(vm))) != "present"


# ── `VirtualNetwork` holds the card's private address, for an allow as for a deny (LEV4 r5) ──────────────


def _office_to(destination=None, groups=None, priority=200):
    from azure.mgmt.network.models import ApplicationSecurityGroup
    return SecurityRule(name="office-ssh", priority=priority, direction="Inbound", access="Allow", protocol="Tcp",
                        source_address_prefix=f"{OFFICE}/32", source_port_range="*",
                        destination_address_prefix=None if groups else destination,
                        destination_application_security_groups=[ApplicationSecurityGroup(id=g) for g in groups or []]
                        or None, destination_port_range="22")


def test_an_office_allow_to_the_vnet_stops_the_floor_and_keeps_its_ssh():
    """The review's probe (round 5): the office's SSH to `VirtualNetwork` at 200, SSH open to all at 300, RDP at
    310 — the rule goes between the office and the wide allow: the internet loses 22 and 3389, the office keeps
    SSH (flows of the fake, A0)."""
    f, vm, before, out, after = _run([_office_to("VirtualNetwork"), _allow("ssh-any", 300, "Internet", 22),
                                      _allow("rdp-any", 310, "*", 3389)])
    assert {(OFFICE, 22), (INTERNET, 22), (INTERNET, 3389)} <= before
    assert out == ""
    (p,) = probation.placements(probation.load(vm))
    assert 200 < p["priority"] < 300
    assert (OFFICE, 22) in after and not {(INTERNET, 22), (INTERNET, 3389)} & after
    assert before - {(INTERNET, 22), (INTERNET, 3389)} <= after


def test_a_deny_to_the_vnet_closes_ssh_and_the_rule_closes_rdp():
    """The review's second probe: a deny of SSH from everyone to `VirtualNetwork` at 150, SSH from the internet
    at 180 (dead), the office at 200 (dead too), RDP open to all at 300 — SSH closed by the customer, the rule
    placed for RDP, never held."""
    f, vm, before, out, after = _run([_deny_by("no-ssh", 150, 22, destination="VirtualNetwork"),
                                      _allow("ssh-wide", 180, "Internet", 22), _office_to("*"),
                                      _allow("rdp-any", 300, "*", 3389)])
    assert (INTERNET, 22) not in before and (OFFICE, 22) not in before and (INTERNET, 3389) in before
    assert out == ""
    (p,) = probation.placements(probation.load(vm))
    assert p["ports"] == [3389] and p["priority"] < 300
    assert (INTERNET, 3389) not in after and before - {(INTERNET, 3389)} <= after


def test_an_office_allow_to_a_group_the_card_is_in_holds_and_says_why():
    """A limit kept (LEV4 r4): the office's SSH to an application group — the card is a member, but the
    group is not read — then SSH open to all. Held, nothing written; the reason says what happens: the allow
    at 200 can't be read for certain on the NIC, the wide one at 300 lets the office through too — never « a
    wide allow comes before a narrow one »: it comes after."""
    f, c, vm = _world(rules=[_office_to(groups=[ASG]), _allow("ssh-any", 300, "Internet", 22),
                             _allow("rdp-any", 310, "*", 3389)])
    for nic in f.nics.values():
        nic["asgs"] = [ASG]
    before = _flows(f, vm)
    assert {(OFFICE, 22), (INTERNET, 22)} <= before
    _prepared(vm)
    plan = c.plan_probation_rule(vm)
    assert plan["needed"] and not plan["placed"]
    (mine,) = [w for w in plan["why"].split("; ") if "nsg-web:" in w]
    assert "the allow at 200" in mine and "read for certain" in mine and "the wide allow at 300" in mine
    assert "before a narrow one" not in mine
    assert "not placed" in probation.place_ports(c, vm) and _ours(f) == {}
    assert _flows(f, vm) == before
