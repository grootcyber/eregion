"""Sequences the invariant machine found failing (L26), replayed as fixed examples on
every push: each one broke a property before its fix. A rule's draws are given in the
order it makes them — `_draw` takes the VM, the id it is reached with, the fault.
"""
from __future__ import annotations

import inspect

import pytest

from .fake_azure import ATTACKER, FakeAzure, _rule_record, key
from .test_invariants import _TEMPLATES, _VMS, IsolationMachine, _rule, invariant_env

WEB1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web"
WEB2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web"
API = "/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api"
DB = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01"


def _nic(rg: str, name: str) -> str:
    return key(f"/subscriptions/s/resourceGroups/{rg}/providers/Microsoft.Network/networkInterfaces/{name}")


class Script:
    """Feeds the rules their draws, in order."""

    def __init__(self, *values):
        self.values = list(values)

    def draw(self, strategy, label=None):
        return self.values.pop(0)


def _net(quarantine=False, subnet_nsg=None, quarantine_rg="", tier_rules=(), legacy=None, data_subnet=None,
         **nics):
    plain = {"own": None, "rules": [], "policy": False}
    return {"subnet_nsg": subnet_nsg, "edge_nsg": None, "tier_rules": list(tier_rules),
            "nics": {n: {**plain, **nics.get(n.replace("-", "_"), {})}
                     for n in ("web-nic", "db-nic-0", "db-nic-1", "api-nic")},
            "windows": None,
            "config": {"quarantine": quarantine, "rg": quarantine_rg, "forensic": [], "readable": True},
            "legacy": legacy, "data_subnet": data_subnet}


def _run(monkeypatch, net, *steps):
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        for rule, *draws in steps:
            getattr(m, rule)(**({"data": Script(*draws)} if draws else {}))
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
    finally:
        m.teardown()


def test_the_old_ip_rule_goes_with_a_stateless_release(monkeypatch):
    """Isolated by rules, then the customer changes the NIC's IP: the rule still denies
    the old address. Without state, the release looked for this NIC's rules by content,
    skipped it — `released`, and the rule waited for whoever got the old IP."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("customer_changes_ip", _nic("rg-app1", "web-nic"), 0, 20),
         ("lose_state", WEB1),
         ("release", WEB1, WEB1, None))


def test_a_block_is_checked_against_the_nic_as_it_is_now(monkeypatch):
    """A block, then the customer changes an IP of the VM: the verification compared the
    rules with the IPs recorded at block time and said blocked — the new address open."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block", DB, DB, None, 22),
         ("customer_changes_ip", _nic("rg-app1", "db-nic-0"), 0, 20),
         ("verify", DB, DB, None))


def test_a_nic_given_back_its_nsg_releases_without_its_original(monkeypatch):
    """Quarantine, state and tags lost, re-isolated, then a redeploy puts the customer's
    NSG back. The release asked for the (unknown, unneeded) original before looking at
    the NIC, and failed forever."""
    _run(monkeypatch, _net(quarantine=True),
         ("lose_everything", WEB1, WEB1, None, WEB1,
          "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/"
          "nsg-glorfindel-quarantine-westeurope", "stop"),
         ("isolate", WEB1, WEB1, None),
         ("redeploy_nic", _nic("rg-app1", "web-nic")),
         ("recover",))


def test_a_block_hidden_behind_the_quarantine_is_not_a_block(monkeypatch):
    """A block on the NIC's own NSG, then an isolation by quarantine: the NIC no longer
    carries that NSG. Someone empties the quarantine NSG — the attacker gets through,
    and the verification read the block's rules, present on an NSG that no longer
    governs the NIC, as a block."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}),
         ("block", WEB1, WEB1, None, 22),
         ("config_changes", {"quarantine": True, "rg": "", "forensic": [], "readable": True}, True),
         ("isolate", WEB1, WEB1, None),
         ("strip_quarantine_nsg",
          "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/"
          "nsg-glorfindel-quarantine-westeurope"))


def test_a_block_on_an_nsg_taken_off_its_nic_is_not_a_block(monkeypatch):
    """The same block on the NIC's own NSG, the VM isolated by quarantine, then someone takes
    the quarantine NSG off the NIC and leaves it bare: neither NSG governs it any more, the
    attacker gets through, and a verification that counts the block's rules — present on the
    NSG the quarantine took off — says blocked (M21).

    From the 0.5.9 release gate (MUT5): M21 survived one round of two with 500 examples — the
    machine alone lets it through on Hypothesis seed 89917386 and catches it on 89917387 (SEED1):
    it reaches this sequence only when its draw does. Written by hand from the mutant's description, frozen with the sequence
    above (L26), so that M21 is caught on every run, whatever the seed."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}),
         ("block", WEB1, WEB1, None, 22),
         ("config_changes", {"quarantine": True, "rg": "", "forensic": [], "readable": True}, True),
         ("isolate", WEB1, WEB1, None),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("verify", WEB1, WEB1, None))


def test_a_quarantine_whose_state_and_tag_are_lost_is_not_released_bare(monkeypatch):
    """Q7: web isolated by quarantine on its own NSG, then the isolation's state and our
    NSG's tags lost — its original known from nowhere. A missing tag is an unknown, never
    « no NSG »: the release keeps the NIC in quarantine and says so (I7). Read as « none »
    (M09), it takes our NSG off and leaves the NIC bare, its own NSG off it: Glorfindel set
    an NSG the customer never had (I2).

    From the 0.5.9 release gate (MUT6): M09 survived one round of two with 500 examples — the
    machine alone catches it on Hypothesis seed 766752177 and lets it through on 766752178:
    it reaches these steps only when its draw does. Written by hand from the mutant's
    description, frozen so that M09 is caught on every run, whatever the seed."""
    _run(monkeypatch, _net(quarantine=True, web_nic={"own": "dedicated"}),
         ("lose_everything", WEB1, WEB1, None, WEB1, _Q1, "stop"),
         ("release", WEB1, WEB1, None))


def test_a_second_release_never_empties_the_shared_quarantine_nsg(monkeypatch):
    """Two VMs in one quarantine NSG (a central quarantine group). A release that fails
    partway (a subnet it can't read)
    keeps a state with no placements left, next to the flat fields that name the
    shared quarantine NSG and its deny rules. The next release read that as a legacy
    single-NSG state and deleted those rules: the other VM was open again."""
    _run(monkeypatch, _net(quarantine=True, quarantine_rg="rg-sec"),
         ("isolate", WEB2, WEB2, None),
         ("isolate", WEB1, WEB1, None),
         ("release", WEB1, WEB1, ("subnet.get", "always-429")),
         ("release", WEB1, WEB1, None))


def test_an_unblock_in_quarantine_finds_the_block_behind_it(monkeypatch):
    """A block on the NIC's own NSG, the VM isolated by quarantine, the block's state
    lost (a crash before it was written): the unblock looked only at the NSGs on the
    NIC, said `not_found`, and the IP was blocked again when the isolation was released."""
    from glorfindel import actions
    from .fake_azure import ATTACKER
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, web_nic={"own": "dedicated"}))
        m.block(Script(WEB1, WEB1, None, 22))
        m.isolate(Script(WEB1, WEB1, None))
        actions._clear_block_state(WEB1, ATTACKER)
        m.unblock(Script(WEB1, WEB1, None))
        m.customer_configuration_untouched()
    finally:
        m.teardown()


def test_a_reset_reads_the_original_from_the_state_and_marks_what_it_left(monkeypatch):
    """Blocked, isolated by quarantine, then the quarantine NSG's tags replaced. The
    reset read the original NIC NSG from the tag only, stopped on it although the state
    knew it, deleted the block's rules anyway and kept the block's state unmarked — the
    reassertion would have put back what the operator had asked to remove."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, subnet_nsg=[]))
        m.block(Script(WEB1, WEB1, None, 22))
        m.isolate(Script(WEB1, WEB1, None))
        m.tags_lost(Script("/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/"
                           "networksecuritygroups/nsg-glorfindel-quarantine-westeurope"))
        m.reset_from_azure(Script(WEB1, WEB1, None))
        # The state knew the original: the reset finishes. Since A0 it records its intent
        # first, so stopping on the lost tag no longer shows as a state that isn't Azure's:
        # it shows here, as a reset that didn't do what it could (M24).
        assert m._state(WEB1) is None and m._nics_as_designed(WEB1), m._state(WEB1)
    finally:
        m.teardown()


def test_a_nic_left_without_an_nsg_gets_its_original_back(monkeypatch):
    """Someone takes the quarantine NSG off a NIC and leaves it with none. The release
    moved on (the NIC no longer carried ours), deleted the tag of the original, and said
    `released` — the NIC kept no NSG (seventh review, U2)."""
    _run(monkeypatch, _net(quarantine=True, web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("release", WEB1, WEB1, None))


def test_an_emptied_quarantine_is_seen_with_an_unreadable_config(monkeypatch):
    """The config can't be read and someone empties the quarantine NSG: the check of
    the quarantine read the forensic sources from the config, raised, and the
    reassertion only logged it — the VM open, nobody told (seventh review, U4). Our
    denies don't depend on the config: an emptied NSG reads as altered."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True))
        m.isolate(Script(WEB1, WEB1, None))
        m.config["readable"] = False
        m._write_config()
        assert m.connector.verify_isolation(WEB1)["verified"] is None      # denies intact, forensic unknown
        m._strip_quarantine_nsg(Script(
            "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/"
            "nsg-glorfindel-quarantine-westeurope"))
        assert m.connector.verify_isolation(WEB1)["verified"] is False
        m.config["readable"] = True
        m._write_config()
    finally:
        m.teardown()


def test_a_deleted_vms_block_on_a_reused_ip_is_reported(monkeypatch):
    """Seventh review, V-1 and U1: `web` (group 1) gets a new IP and is blocked, then
    deleted; its homonym in group 2 is given that IP. The deleted VM's block rule now
    applies to the live one: an unblock of the live one has nothing of its own to
    remove, and the orphan — cutting the live VM off — is reported."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        m.customer_changes_ip(Script(_nic("rg-app1", "web-nic"), 0, 20))
        m.block(Script(WEB1, WEB1, None, 22))
        m.delete_vm(Script(WEB1))
        m.customer_changes_ip(Script(_nic("rg-app2", "web-nic"), 0, 20))
        m.unblock(Script(WEB2, WEB2, None))
        m.orphans_are_reported()
        orphans = m.connector.find_orphan_rules()
        assert any(o["now_on"] and o["now_on"][0]["ip"] == "10.0.0.20" for o in orphans), orphans
        assert m.fake.nics[_nic("rg-app2", "web-nic")]["ips"] == ["10.0.0.20"]
    finally:
        m.teardown()


def test_a_bare_nic_isolated_again_keeps_its_recorded_original(monkeypatch):
    """Isolated by quarantine, taken off it and left bare by someone, isolated again:
    the second isolation saw no NSG and recorded "none" over the original the first one
    had recorded — the release then left the NIC without its NSG (seventh review, U2)."""
    _run(monkeypatch, _net(quarantine=True, web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("isolate", WEB1, WEB1, None),
         ("release", WEB1, WEB1, None))


def _moved_behind_a_customer_allow(monkeypatch, net, act, prefix):
    """Act, then move Glorfindel's OUTBOUND deny to 4000, behind a customer allow at
    1200: each direction must be judged against its own deny (A0)."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        act(m)
        (nsg, name), = [(k, n) for k, g in m.fake.nsgs.items() for n in g["rules"]
                        if n.startswith(prefix) and n.endswith("-out")]
        m.tamper_with_our_rule(Script("priority", (nsg, name)))   # claims checked after
        m.never_more_open_than_designed()
    finally:
        m.teardown()


def test_an_isolation_moved_behind_a_customer_allow_is_bypassed(monkeypatch):
    """The outbound isolation deny moved to 4000 by hand, the tier NSG allowing the
    VNet out at 1200: verify_isolation used the INBOUND deny's priority (100) for both
    directions and said isolated — lateral movement open."""
    lateral = _rule("allow-lateral-out", 1200, dict(
        access="Allow", direction="Outbound", source_address_prefix="*",
        destination_address_prefix="VirtualNetwork", destination_port_range="*"))
    _moved_behind_a_customer_allow(
        monkeypatch, _net(tier_rules=[lateral], web_nic={"own": "tier"}),
        lambda m: m.isolate(Script(WEB1, WEB1, None)), "glorfindel-iso-")


def test_a_block_moved_behind_a_customer_allow_is_bypassed(monkeypatch):
    """Same for a block: its outbound deny moved behind an allow-all out."""
    out_all = _rule("allow-all-out", 1200, dict(
        access="Allow", direction="Outbound", source_address_prefix="*",
        destination_address_prefix="*", destination_port_range="*"))
    _moved_behind_a_customer_allow(
        monkeypatch, _net(web_nic={"own": "dedicated", "rules": [out_all]}),
        lambda m: m.block(Script(WEB1, WEB1, None, 22)), "glorfindel-block-")


def test_an_isolation_undone_by_another_host_is_not_reported_isolated(monkeypatch):
    """Another host puts the NIC back right after the quarantine swap: nothing read the
    NIC back, and isolate_vm said isolated on a NIC carrying no NSG at all (A0, M30)."""
    _run(monkeypatch, _net(quarantine=True),
         ("another_host_writes", WEB1, WEB1, None, "after-foreign", False))


def test_a_release_undone_by_another_host_is_not_reported_released(monkeypatch):
    """Another host keeps putting the quarantine back during the release: only the
    read-back after the write tells (A0, M14 — the sweep re-reads too, once)."""
    _run(monkeypatch, _net(quarantine=True),
         ("another_host_writes", WEB1, WEB1, None, "always-foreign", True))


def _legacy_world(monkeypatch, legacy, *steps, check):
    """An older version's isolation in the world, steps, then the claims of `check`."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(legacy=legacy, web_nic={"own": "dedicated"}, api_nic={"own": "dedicated"}))
        for rule, *draws in steps:
            getattr(m, rule)(Script(*draws))
        check(m)
    finally:
        m.teardown()


_NEW_VM_ON = "/subscriptions/s/resourceGroups/{rg}/providers/Microsoft.Network/networkSecurityGroups/nsg-{nic}"


def test_an_old_isolation_is_not_released_when_its_nsg_cant_be_read(monkeypatch):
    """Old fixed names, state lost, and the NSG's associations unreadable: placed as
    shared, the fixed names didn't count — verify_release said released, the VM still
    cut off by the old deny any/any (A0)."""
    _legacy_world(monkeypatch, ("api-nic", False),
                  check=lambda m: m._check_claims(API, API, ("nsg.get", "always-429")))


def test_an_old_isolation_on_an_nsg_shared_since_is_not_released(monkeypatch):
    """Same, the NSG now shared with a new VM: whose the old deny is can't be told —
    not "released" while it cuts the VM off (A0)."""
    _legacy_world(monkeypatch, ("web-nic", False),
                  ("create_vm", "westeurope", "rg-app1", "api", _NEW_VM_ON.format(rg="rg-app1", nic="web-nic"), "Linux"),
                  check=lambda m: m._check_claims(WEB1, WEB1))


def test_an_old_state_names_its_rules_for_the_verification_too(monkeypatch):
    """The old single-NSG state kept, the NSG shared since: the release deletes the
    recorded rules, verify_release ignored the record and said released (A0)."""
    _legacy_world(monkeypatch, ("api-nic", True),
                  ("create_vm", "northeurope", "rg-new", "web", _NEW_VM_ON.format(rg="rg-edge", nic="api-nic"), "Linux"),
                  check=lambda m: m._check_claims(API, API))


def test_an_interrupted_reset_is_a_release_under_way(monkeypatch):
    """`reset --from-azure` cut off right after it removed something from Azure: with no
    marker of the reset's intent, the reassertion took the half-removed isolation for one
    removed outside Glorfindel and put it back, mid-release (A0, I9). Its second write is
    the first one on Azure when the intent is recorded (the first is the marker)."""
    _legacy_world(monkeypatch, ("api-nic", True),
                  ("reset_from_azure", API, API, (2, "after-crash")),
                  ("reassert", "non_disruptive", None),
                  check=lambda m: None)


def test_a_reset_with_unreadable_sharing_doesnt_skip_an_old_isolation(monkeypatch):
    """`reset --from-azure` on an older version's isolation, the NSG's associations
    unreadable: placed as shared, the fixed names didn't count — "swept", the VM still
    cut off (state lost); state kept, its record was ignored and cleared (A0)."""
    for keep in (False, True):
        _legacy_world(monkeypatch, ("api-nic", keep),
                      ("reset_from_azure", API, API, ("nsg.get", "always-429")),
                      check=lambda m: None)


_NSG = "/subscriptions/s/resourcegroups/{rg}/providers/microsoft.network/networksecuritygroups/{name}"


def test_a_homonyms_alert_doesnt_close_the_other_card(monkeypatch):
    """Two `web` blocked, both blocks removed by a `terraform apply`, reassertion in
    human_only: the alert was keyed by the VM's NAME — the second one closed the first
    card, and that block stayed "already alerted" with no card at all (A0, L1)."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}),
         ("block", WEB1, WEB1, None, 22),
         ("block", WEB2, WEB2, None, 22),
         ("terraform_apply", _NSG.format(rg="rg-app1", name="nsg-web-nic")),
         ("terraform_apply", _NSG.format(rg="rg-app2", name="nsg-web-nic")),
         ("reassert", "human_only", None))


def test_a_block_gone_behind_the_quarantine_is_said(monkeypatch):
    """Blocked, then isolated by quarantine, then the block's rules removed from the NIC's
    own NSG: the quarantine holds the attacker out, so the block read as verified — and
    nothing was said until the release let the attacker back in (A0, L1)."""
    _run(monkeypatch, _net(quarantine=True, web_nic={"own": "dedicated"}),
         ("block", WEB1, WEB1, None, 22),
         ("isolate", WEB1, WEB1, None),
         ("terraform_apply", _NSG.format(rg="rg-app1", name="nsg-web-nic")),
         ("reassert", "human_only", None))


def test_a_release_never_takes_an_old_isolation_on_a_shared_nsg(monkeypatch):
    """An older version's isolation of `web` (fixed names, any/any, its state kept), then a
    new VM attached to the same NSG — shared since. Releasing the NEW VM must leave web's
    rule: fixed names only count on an NSG that governs one VM (M02, observable since the
    machine has older versions' rules — A0)."""
    new_vm = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"
    _legacy_world(monkeypatch, ("web-nic", True),
                  ("create_vm", "westeurope", "rg-app1", "api", _NEW_VM_ON.format(rg="rg-app1", nic="web-nic"), "Linux"),
                  ("release", new_vm, new_vm, None),
                  check=lambda m: None)


_Q1 = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")


def test_a_reset_puts_a_bare_nics_original_back_from_the_state(monkeypatch):
    """Isolated, our NSG taken off the NIC by someone, our tags lost: the reset read a bare
    NIC's original from the tag only — skipped it, said `swept` and cleared the state that
    knew it: the NIC left without its NSG, in silence (A0, seed 3)."""
    _run(monkeypatch, _net(quarantine=True, web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("tags_lost", _Q1),
         ("reset_from_azure", WEB1, WEB1, None))


def test_a_block_on_a_deleted_nsg_is_gone_not_unreadable(monkeypatch):
    """Blocked on the NIC's own NSG, isolated by quarantine, then the customer deletes that
    NSG (it governs nothing any more): the listing failed (404) and read as "unreadable" —
    the block gone and never said (A0, L1, seed 3)."""
    _run(monkeypatch, _net(quarantine=True, web_nic={"own": "dedicated"}),
         ("block", WEB1, WEB1, None, 22),
         ("isolate", WEB1, WEB1, None),
         ("customer_deletes_nsg", _NSG.format(rg="rg-app1", name="nsg-web-nic")),
         ("reassert", "human_only", None))


def test_a_reset_sweeps_the_original_it_puts_back(monkeypatch):
    """An older version's isolation of `web` on its own NSG, then a quarantine, our NSG
    taken off the NIC by someone, and a reset: it put the NIC's NSG back but never read
    that NSG's rules — the old isolation stayed, the VM still cut off after `swept`, with
    no state (A0, seed 20)."""
    _run(monkeypatch, _net(quarantine=True, legacy=("web-nic", True), web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("reset_from_azure", WEB1, WEB1, None))


def test_a_vm_given_an_isolated_deleted_vms_address_is_freed_by_the_sweep(monkeypatch):
    """A3, the criterion of the lot: `web` (group 1) isolated by rules on the subnet NSG,
    deleted after losing its state; a new VM gets 10.0.0.4 behind that NSG and is cut off
    by web's rule. The watch's pass takes it off in non_disruptive — nothing else; in
    human_only first, it only says so — and teardown checks every live VM is back to its
    design in full."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        m.address_reused(Script(WEB1, WEB1, None, True, True, "rg-new", "batch", None, "Linux", False))
        assert m._cutting_orphans(), "the new VM should be cut off by web's rule"
        m.orphan_sweep(Script(None, "human_only"))
        assert m._cutting_orphans(), "human_only only reads (D-A)"
        m.orphan_sweep(Script(None, "non_disruptive"))
        assert not m._cutting_orphans()
        m.orphans_are_reported()
    finally:
        m.teardown()


def test_the_teardown_frees_the_vms_whatever_mode_the_last_rule_left(monkeypatch):
    """Found at 2 000 sequences (A3, after its first review): `api` isolated, its state
    lost, deleted; a new `api` gets its address behind its NSG. The teardown's sweep ran
    in the mode an earlier rule — or an earlier sequence — left: in human_only, only a
    card, and the new VM stayed cut off. The teardown gives the VMs their mode."""
    from . import test_invariants
    monkeypatch.setattr(test_invariants._CURRENT, "mode", "human_only")
    nsg_api = ("/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Network/"
               "networkSecurityGroups/nsg-api-nic")
    _run(monkeypatch, _net(api_nic={"own": "dedicated"}),
         ("address_reused", WEB1, WEB1, None, False, 22, False, "rg-app1", "web", False),
         ("address_reused", API, API, None, True, True, "rg-app1", "api", nsg_api, "Linux", False))


BATCH = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/batch"


def test_a_deleted_vms_rule_on_a_vm_glorfindel_isolates_waits_for_its_release(monkeypatch):
    """A3, first review: the VM given web's address is isolated in its turn. web's rule
    cuts a VM Glorfindel holds: kept, not swept from under the isolation. Once that VM
    is released, the rule is an orphan cutting it off — the next pass takes it off, and
    teardown finds every live VM back to its design."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        m.address_reused(Script(WEB1, WEB1, None, True, True, "rg-new", "batch", None, "Linux", False))
        cutting = m._cutting_orphans()
        m.isolate(Script(BATCH, BATCH, None))
        m.orphan_sweep(Script(None, "non_disruptive"))
        assert m._cutting_orphans() == cutting, "a rule cutting a VM Glorfindel isolates was swept"
        m.release(Script(BATCH, BATCH, None))
        m.orphan_sweep(Script(None, "non_disruptive"))
        assert not m._cutting_orphans()
    finally:
        m.teardown()


def test_a_block_that_could_not_be_put_back_is_said_even_after_a_crash(monkeypatch):
    """Blocked on the subnet's NSG, the role removed, then a `terraform apply` deletes the
    block's rule. The reassertion tries to put it back (refused, 403) and dies right after
    writing "already alerted" — before the card. Every later pass returned on that marker:
    the attacker back in, and nothing said (L1F, seed of I8F)."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block", WEB1, WEB1, None, 22),
         ("access_changes", True),
         ("terraform_apply", _NSG.format(rg="rg-net", name="nsg-subnet")),
         ("reassert", "non_disruptive", (1, "after-crash")),
         ("reassert", "human_only", None))


# I1F (#226): web's own NSG denies the VNet in (deny-lateral-in) — the quarantine NSG that
# replaces it must too. Its deny turned to Udp, TCP from the VNet falls to Azure's default
# AllowVnetInBound: 10.9.9.9 reaches :22.
_SEC_Q = _NSG.format(rg="rg-sec", name="nsg-glorfindel-quarantine-westeurope")
_LATERAL_RULES = [
    _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                         destination_address_prefix="VirtualNetwork", destination_port_range="*")),
    _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                       destination_address_prefix="*", destination_port_range="*")),
]
_TURNED_TO_UDP = ("tamper_with_our_rule", "protocol", (_SEC_Q, "glorfindel-quarantine-deny-in"))


def test_a_quarantine_deny_turned_to_udp_is_someone_elses_opening(monkeypatch):
    """The sequence of the deep run (27/10, 10 000 sequences), as it shrank: isolated by a
    quarantine whose state and tags are lost (twice), the customer narrows a rule, then
    someone turns our quarantine deny to Udp. I1 fell at that very step — before
    Glorfindel could do anything: the test read a deny of one protocol as a deny-all
    (`_quarantine_intact`), so the opening was not taken for that someone's (I1F)."""
    edit = ("customer_edits_rule", _NSG.format(rg="rg-app1", name="nsg-web-nic"), "allow-lateral-out",
            ("source_address_prefix", "10.9.0.0/16"))
    _run(monkeypatch, _net(quarantine=True, quarantine_rg="rg-sec", legacy=("web-nic", False),
                           web_nic={"own": "dedicated", "rules": _LATERAL_RULES}),
         ("lose_everything", WEB1, WEB1, ("nic.get", "always-429"), WEB1, _SEC_Q, "stop"),
         ("lose_everything", WEB1, WEB1, (1, "before-429"), WEB1, _SEC_Q, "stop"),
         edit, edit, edit, edit, edit,
         _TURNED_TO_UDP)


def test_an_altered_quarantine_whose_state_is_lost_is_said(monkeypatch):
    """The same opening, then a reassertion: the isolation's state and our NSG's tags lost,
    nothing read that NSG again — web reachable from the VNet on TCP, and nothing said
    (I1F, L2). The reassertion now lists our quarantine NSGs and says the altered one."""
    _run(monkeypatch, _net(quarantine=True, quarantine_rg="rg-sec", web_nic={"own": "dedicated",
                                                                         "rules": _LATERAL_RULES}),
         ("lose_everything", WEB1, WEB1, None, WEB1, _SEC_Q, "stop"),
         _TURNED_TO_UDP,
         ("reassert", "human_only", None),
         ("reassert", "non_disruptive", None))


def test_an_altered_quarantine_card_closes_once_it_is_whole(monkeypatch):
    """L2's card is one per change, and closes itself: said once over two passes, then
    gone when an isolation in the region put the NSG's rules back (I1F)."""
    from glorfindel import escalations
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, quarantine_rg="rg-sec", web_nic={"own": "dedicated",
                                                                    "rules": _LATERAL_RULES}))
        m.lose_everything(Script(WEB1, WEB1, None, WEB1, _SEC_Q, "stop"))
        m.tamper_with_our_rule(Script(*_TURNED_TO_UDP[1:]))
        for _ in range(2):
            m.reassert(Script("human_only", None))
        cards = [e for e in escalations.all_escalations() if e["escalation_type"] == "quarantine_altered"]
        assert len(cards) == 1 and cards[0]["status"] == "pending", cards
        assert key(cards[0]["resource_id"]) == key(_SEC_Q) and "nsg-glorfindel-quarantine-westeurope" in \
            cards[0]["reason"] and "web-nic" in cards[0]["reason"], cards
        m.isolate(Script(DB, DB, None))             # same region: the NSG's rules put back
        m.reassert(Script("human_only", None))
        assert not [e for e in escalations.pending() if e["escalation_type"] == "quarantine_altered"]
    finally:
        m.teardown()


@pytest.mark.parametrize("how", ["role removed", "untagged", "both"])
def test_a_said_quarantine_out_of_the_listing_stays_said(monkeypatch, how):
    """L2's card, then the NSG out of the listing — the role removed on its group (a
    listing that leaves it out without an error: our hypothesis), our tag taken off with
    our rules, or both: its card closed on the mere absence, silence until the role came
    back (I1S, #231; third and fourth reviews of I1F). Two passes, the second autonomous."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, quarantine_rg="rg-sec", web_nic={"own": "dedicated",
                                                                    "rules": _LATERAL_RULES}))
        m.lose_everything(Script(WEB1, WEB1, None, WEB1, _SEC_Q, "stop"))
        m.tamper_with_our_rule(Script(*_TURNED_TO_UDP[1:]))
        m.reassert(Script("human_only", None))
        assert m.l2_held_on == {key(_SEC_Q)}
        m._out_of_sight(Script(how, key(_SEC_Q), 2, "human_only", "non_disruptive"))
        assert not m.fake.unreadable and m.fake.nsgs[key(_SEC_Q)]["tags"]["managed-by"] == "glorfindel"
    finally:
        m.teardown()


@pytest.mark.parametrize("alteration", [
    ("strip_quarantine_nsg", _Q1),
    ("tamper_with_our_rule", "protocol", (_Q1, "glorfindel-quarantine-deny-in")),
])
def test_a_quarantine_made_before_the_group_was_set_is_still_read(monkeypatch, alteration):
    """Isolated while `quarantine_rg` was empty (our NSG in the VM's group), the state
    lost, the setting then naming another group, our NSG altered: listed in that group
    only, it was never read — the hole of I1F open again (second review of I1F, seen
    once in 11 runs at 500 sequences). The whole subscription is listed."""
    _run(monkeypatch, _net(quarantine=True),
         ("isolate", WEB1, WEB1, None),
         ("lose_state", WEB1),
         ("config_changes", {"quarantine": True, "rg": "rg-sec", "forensic": [], "readable": True}, True),
         alteration,
         ("reassert", "human_only", None))


def test_a_bare_nic_whose_original_is_unknown_stays_unknown(monkeypatch):
    """An older version's isolation of `web` on its own NSG; a quarantine whose state and
    tags are lost, re-isolated (its original unknown); our NSG taken off the NIC by
    someone, then isolated again: that isolation recorded "none" over the unknown — the
    release put no NSG back, said `released` and cleared the state, the old isolation
    still on the NIC's own NSG with nothing recording it (I8). Reduced from 186 steps of
    A3's run (27/10, I8F, #227): its faults (429 on the NIC and the NSGs) were leftovers."""
    _run(monkeypatch, _net(quarantine=True, legacy=("web-nic", False), web_nic={"own": "dedicated"}),
         ("lose_everything", WEB1, WEB1, None, WEB1, _Q1, "reisolate"),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("isolate", WEB1, WEB1, None),
         ("release", WEB1, WEB1, None))


def test_a_bare_nic_isolated_again_under_a_429_keeps_its_original_unknown(monkeypatch):
    """The same, a single 429 on the second isolation, as it reads our tag: the error read
    as "none", and "none" was written — released bare, the old isolation left without
    state (I8F, relecture)."""
    _run(monkeypatch, _net(quarantine=True, legacy=("web-nic", False), web_nic={"own": "dedicated"}),
         ("lose_everything", WEB1, WEB1, None, WEB1, _Q1, "reisolate"),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("isolate", WEB1, WEB1, (5, "before-429")),
         ("release", WEB1, WEB1, None))


def test_a_failed_release_keeps_the_placement_it_couldnt_undo(monkeypatch):
    """Original unknown, the NIC left bare: the first release can't put an NSG back and
    keeps the placement. A release that dropped it (M862) wrote a state without the NIC —
    the second said `released`, the old isolation left without state. The oracle's
    exemption for a bare NIC must not reward that: it is the test's journal that says
    the state was lost, not the state the code left (A0, I8F relecture)."""
    _run(monkeypatch, _net(quarantine=True, legacy=("web-nic", False), web_nic={"own": "dedicated"}),
         ("lose_everything", WEB1, WEB1, None, WEB1, _Q1, "reisolate"),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("release", WEB1, WEB1, None),
         ("release", WEB1, WEB1, None))


def test_a_bare_nic_isolated_after_its_state_is_lost_doesnt_carry_its_rules(monkeypatch):
    """The other side of the test above (2 000 sequences, seed 302): the NIC left bare,
    both releases kept it — then the test loses the state. Isolated again, bare, nothing
    says it was ever ours: "none" is all Glorfindel can know, and its release can't reach
    the old isolation on the NIC's own NSG. A state held the NIC after the loss, but
    never while it was bare: the exemption holds (I8F, relecture)."""
    q = _NSG.format(rg="rg-edge", name="nsg-glorfindel-quarantine-northeurope")
    _run(monkeypatch, _net(quarantine=True, legacy=("api-nic", False), api_nic={"own": "dedicated"}),
         ("lose_everything", API, API, None, API, q, "reisolate"),
         ("someone_detaches_the_quarantine", _nic("rg-edge", "api-nic")),
         ("release", API, API, None),
         ("release", API, API, None),
         ("lose_state", API),
         ("isolate", API, API, None),
         ("release", API, API, None))


def test_our_rules_on_an_nsg_nothing_ties_to_a_bare_nic_any_more(monkeypatch):
    """I3 had the same defect as I8 (500 sequences, seed 34): db-nic-1, isolated by rules on
    the tier NSG then by quarantine, left bare, its state lost by the test after a state
    saw it bare — Glorfindel's own rules named for it stay on the tier NSG, off the NIC,
    and nothing says where to look. The release said `released`; I3 counted them. The
    same journal exemption (_untied); the operator puts the NSG back, the release then
    sweeps them (I7)."""
    ssh = _rule("allow-ssh", 100, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                       destination_address_prefix="*", destination_port_range="22"))
    out = _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                               destination_address_prefix="VirtualNetwork", destination_port_range="*"))
    deny = _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                              destination_address_prefix="*", destination_port_range="*"))
    https = _rule("allow-https", 110, dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                                           destination_address_prefix="*", destination_port_range="443"))
    # db-nic-0 can't take the quarantine (a policy): isolated by rules on the subnet's NSG.
    _run(monkeypatch, _net(subnet_nsg=[ssh, out, deny], tier_rules=[ssh, https],
                           web_nic={"own": "dedicated", "rules": [out, deny], "policy": True},
                           db_nic_0={"rules": [out], "policy": True}, db_nic_1={"own": "tier"},
                           api_nic={"policy": True}),
         ("another_host_writes", DB, DB, None, "after-foreign", False),
         ("bare_with_an_unknown_original", DB, DB, None, _nic("rg-app1", "db-nic-1"), "reset"),
         ("access_changes", True),
         ("bare_with_an_unknown_original", DB, DB, None, _Q1, "release twice"))


def test_a_state_is_azures_without_an_nsg_nothing_ties_to_a_bare_nic(monkeypatch):
    """The third place of the same defect (2 000 sequences, seed 303): web left bare in our
    quarantine's state, then the test loses that state (lose_state, drawn for web while
    another VM is isolated). _consistent (I8 of the reset, I11) counted the old isolation
    on the NSG the NIC lost, against a state the code can't have. Same exemption (_untied)."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}),
         ("bare_with_an_unknown_original", WEB1, WEB1, None, _nic("rg-app1", "web-nic"), "isolate+release",
          (1, "before-429")),
         ("lose_everything", WEB2, WEB2, None, WEB1, _Q1, "stop"),
         ("race", WEB1, ("release", "reassert"), 0))


def test_a_reset_doesnt_skip_a_bare_nic_whose_original_is_unknown(monkeypatch):
    """The same, a reset in place of the second isolation: the bare NIC, in quarantine for
    the state but its original unknown there and on no tag, was skipped — `swept`, the
    state cleared, the old isolation left on the NIC's own NSG (I8, I8F)."""
    _run(monkeypatch, _net(quarantine=True, legacy=("web-nic", False), web_nic={"own": "dedicated"}),
         ("lose_everything", WEB1, WEB1, None, WEB1, _Q1, "reisolate"),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("reset_from_azure", WEB1, WEB1, None))


def test_a_bare_nic_nothing_ties_to_its_nsg_doesnt_carry_its_rules(monkeypatch):
    """The other side of I8F, met by its composite rule: our NSG taken off the NIC by
    someone, then the state and the tags lost — nothing ties the NIC to its own NSG any
    more, and the release can't know it, nor the old isolation there. I8 counted it
    against the release; I3 and the blocks did not (_untraceable): the oracle's defect.
    It counts again as soon as a state held the NIC in quarantine (the two tests above)."""
    _run(monkeypatch, _net(quarantine=True, legacy=("web-nic", False), web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("lose_state", WEB1),
         ("tags_lost", _Q1),
         ("release", WEB1, WEB1, None))


def test_a_429_on_our_tag_doesnt_overwrite_a_valid_original(monkeypatch):
    """The state lost but our tag intact, someone leaves the NIC bare, and a single 429 as
    the next isolation reads the tag: the error read as "none" — and, no state holding the
    NIC, "none" was written over the valid tag. The original was gone from Azure, the
    release said `released`, the NIC left without its NSG (I3; I8F, second relecture)."""
    _run(monkeypatch, _net(quarantine=True, web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("lose_state", WEB1),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("isolate", WEB1, WEB1, (5, "before-429")),
         ("release", WEB1, WEB1, None))


def _retagged(monkeypatch, lose_tags: bool):
    _run(monkeypatch, _net(quarantine=True, legacy=("web-nic", False), web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         *([("tags_lost", _Q1)] if lose_tags else []),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("writes_only_its_own",),
         ("isolate", WEB1, WEB1, None),
         ("lose_state", WEB1),
         ("someone_detaches_the_quarantine", _nic("rg-app1", "web-nic")),
         ("release", WEB1, WEB1, None))


def test_a_tag_written_again_ties_the_nic_back(monkeypatch):
    """Our tags lost by the test, the NIC left bare, isolated again: the state knew the
    original, the isolation wrote the tag again (U2). Then the state lost, the NIC bare
    again: the tag says where its NSG is — a release that ignored it (M865) left the NIC
    bare and the old isolation there. The oracle took the NIC for untraceable: the test's
    journal now sees the tag written again (I8F, second relecture)."""
    _retagged(monkeypatch, lose_tags=True)


def test_a_tag_never_lost_ties_the_nic(monkeypatch):
    """The same without the tags lost: the tag was never gone (I8F, second relecture)."""
    _retagged(monkeypatch, lose_tags=False)

_BATCH = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/batch"


@pytest.mark.parametrize("then", [
    [("reset_from_azure", _BATCH, _BATCH, None)],
    # As the machine found it (I4F, #235: 2 000 sequences, seed 101), shrunk: a release
    # and a reset of the new VM at once.
    [("race", _BATCH, ("release", "reset"), 0)],
    # The NIC bare (our NSG taken off it): its original is read the same way.
    [("someone_detaches_the_quarantine", _nic("rg-app1", "batch-nic-4")), ("reset_from_azure", _BATCH, _BATCH, None)],
])
def test_a_reset_never_takes_an_old_isolation_on_an_nsg_shared_since(monkeypatch, then):
    """An older version's isolation of `api` (fixed names, any/any, state lost), then a new
    VM attached to the same NSG and isolated by quarantine: its NIC away, the NSG governed
    api's NIC alone — read as the new VM's own, the reset took the fixed names for its
    isolation and deleted api's (I4). A NIC away in quarantine still counts among the
    NSG's (I4F)."""
    _run(monkeypatch, _net(quarantine=True, legacy=("api-nic", False), api_nic={"own": "dedicated"}),
         ("create_vm", "northeurope", "rg-app1", "batch", _NEW_VM_ON.format(rg="rg-edge", nic="api-nic"), "Linux"),
         ("isolate", _BATCH, _BATCH, None),
         *then)


_QUARANTINE_EDGE = _NSG.format(rg="rg-edge", name="nsg-glorfindel-quarantine-northeurope")


@pytest.mark.parametrize("then", [
    [("reset_from_azure", _BATCH, _BATCH, None)],
    # The release of the new VM sweeps the same names on the same NSG.
    [("release", _BATCH, _BATCH, None)],
    # api's NIC left bare (our NSG taken off it): our tag still ties it to its NSG.
    [("someone_detaches_the_quarantine", _nic("rg-edge", "api-nic")), ("reset_from_azure", _BATCH, _BATCH, None)],
    # The tags of the quarantine lost: api's state still says where its NIC belongs.
    [("tags_lost", _QUARANTINE_EDGE), ("reset_from_azure", _BATCH, _BATCH, None)],
    # api's state lost: our tag still says it.
    [("lose_state", API), ("reset_from_azure", _BATCH, _BATCH, None)],
    # api's NIC bare, the NICs can't be listed: unknown, not "no NIC away".
    [("someone_detaches_the_quarantine", _nic("rg-edge", "api-nic")),
     ("reset_from_azure", _BATCH, _BATCH, ("nic.list", "always-429"))],
])
def test_a_reset_never_takes_the_old_isolation_of_a_vm_in_quarantine(monkeypatch, then):
    """The symmetric case of I4F (#239): an older version's isolation of `api` (fixed names,
    any/any, state lost), `api` isolated by quarantine — its NIC away —, then a new VM
    attached to the same NSG, alone there now. Counted from what is attached, the NSG read
    as the new VM's, the fixed names as its own: its reset deleted api's older isolation.
    No flow opened (the quarantine holds api), but back on its NSG outside Glorfindel (an
    ARM redeploy), api's NIC would have found it gone. A NIC tied to the NSG by our tag
    (or by the state when the tag is lost) counts among its NICs (I4S)."""
    _run(monkeypatch, _net(quarantine=True, legacy=("api-nic", False), api_nic={"own": "dedicated"}),
         ("isolate", API, API, None),
         ("create_vm", "northeurope", "rg-app1", "batch", _NEW_VM_ON.format(rg="rg-edge", nic="api-nic"), "Linux"),
         *then)


_GONE_NIC = "/subscriptions/s/resourceGroups/rg-old/providers/Microsoft.Network/networkInterfaces/old-nic"
_API_NSG = _NEW_VM_ON.format(rg="rg-edge", nic="api-nic")


def _alone_with_a_stale_tag(m, fault=None):
    """api alone on its NSG with its older isolation; our quarantine NSG keeps the tag of
    a NIC gone since, naming that NSG (deleted in quarantine: nobody took the tag off).
    The reset of api, under `fault`."""
    m.fake.add_nsg("rg-edge", "nsg-glorfindel-quarantine-northeurope", location="northeurope",
                   tags={"managed-by": "glorfindel", m.connector._orig_tag(_GONE_NIC): _API_NSG})
    m.chaos.arm(fault)
    try:
        return m.connector.sweep_vm_rules(API)
    finally:
        m.chaos.arm(None)


def _old_names_on(m) -> set:
    return {n for n in m.fake.nsgs[key(_API_NSG)]["rules"] if n.startswith("glorfindel-isolation-deny-all")}


def test_a_vm_alone_on_its_nsg_still_takes_its_old_isolation(monkeypatch):
    """No eternal rule (I4S): the VM alone on its NSG, the reset still deletes its older
    isolation — a stale tag (its NIC gone) ties nothing."""
    def check(m):
        out = _alone_with_a_stale_tag(m)
        assert out["status"] == "swept", out
        assert not _old_names_on(m)
    _legacy_world(monkeypatch, ("api-nic", False), check=check)


def test_an_unreadable_quarantine_listing_leaves_the_old_isolation_and_says_it(monkeypatch):
    """Whose the fixed names are can't be read (the NSG listing throttled): unknown, not
    "nobody else" — left, and said (I4S)."""
    def check(m):
        out = _alone_with_a_stale_tag(m, ("nsg.list", "always-429"))
        assert out["status"] == "swept_partial", out
        assert _old_names_on(m) == {"glorfindel-isolation-deny-all", "glorfindel-isolation-deny-all-out"}
        assert any("partage illisible" in f and "ancienne version" in f for f in out["failed"]), out
    _legacy_world(monkeypatch, ("api-nic", False), check=check)


def _quarantine_world(monkeypatch, *steps, check):
    """api's older isolation (fixed names, state lost), the quarantine on, steps, then
    `check`."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, legacy=("api-nic", False), api_nic={"own": "dedicated"}))
        for rule, *draws in steps:
            getattr(m, rule)(Script(*draws))
        check(m)
    finally:
        m.teardown()


def test_a_vm_in_quarantine_alone_on_its_nsg_still_takes_its_old_isolation(monkeypatch):
    """The VM of the older isolation in quarantine itself, alone on its NSG: its own NIC,
    away and tied by our tag, is not another VM's — its reset deletes the fixed names
    (I4S: no eternal rule)."""
    def check(m):
        assert m._in_quarantine(API)
        out = m.connector.sweep_vm_rules(API)
        assert out["status"] == "swept", out
        assert not _old_names_on(m)
    _quarantine_world(monkeypatch, ("isolate", API, API, None), check=check)


def test_the_nic_away_of_the_reset_itself_needs_no_listing(monkeypatch):
    """I4F's case — the new VM's own NIC away from api's NSG —, the subscription's NSGs
    and NICs unreadable: the NIC of the reset, away, makes the NSG shared, known without
    reading anything else. The older isolation is left as another VM's, not as unknown."""
    def check(m):
        m.chaos.arm(("nsg.list", "always-429"))
        try:
            out = m.connector.sweep_vm_rules(_BATCH)
        finally:
            m.chaos.arm(None)
        assert _old_names_on(m) == {"glorfindel-isolation-deny-all", "glorfindel-isolation-deny-all-out"}
        assert any("NSG nsg-api-nic partagé :" in f for f in out["failed"]), out
    _quarantine_world(monkeypatch,
                      ("create_vm", "northeurope", "rg-app1", "batch", _API_NSG, "Linux"),
                      ("isolate", _BATCH, _BATCH, None), check=check)


_PLAIN = "glorfindel-block-" + ATTACKER.replace(".", "-")


def _plain_block_world(monkeypatch, *steps, check):
    """An older version's block of the attacker on api's own NSG, under the IP's name
    alone (no VM in it), its state lost — and no older isolation: the plain block name
    is the only fixed name on the NSG. The quarantine on, steps, then `check`."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, api_nic={"own": "dedicated"}))
        nsg = m.fake.nsgs[key(_API_NSG)]
        taken = {r["priority"] for r in nsg["rules"].values()}
        prio = next(p for p in range(200, 4096) if p not in taken)
        for name, direction, src, dst in ((_PLAIN, "Inbound", ATTACKER, "*"), (f"{_PLAIN}-out", "Outbound", "*", ATTACKER)):
            FakeAzure._put_rule(nsg, _rule_record(_rule(name, prio, dict(
                access="Deny", direction=direction, source_address_prefix=src,
                destination_address_prefix=dst, destination_port_range="*"))))
            m.fake.authored.add((key(_API_NSG), name.lower()))
        for rule, *draws in steps:
            getattr(m, rule)(Script(*draws))
        check(m)
    finally:
        m.teardown()


def _plain_on(m) -> set:
    return {n for n in m.fake.nsgs[key(_API_NSG)]["rules"] if n.startswith(_PLAIN)}


def test_an_unblock_never_takes_the_old_block_of_a_vm_in_quarantine(monkeypatch):
    """The issue's world with a block: api's older block under the IP's name alone, api
    isolated by quarantine, a new VM attached alone to api's NSG. Read as the new VM's
    alone, the NSG's plain block name was its own: its unblock deleted api's block. The
    plain block name is a fixed name too: the NIC away is looked for (I4S)."""
    def check(m):
        out = m.connector.unblock_ip(ATTACKER, _BATCH)
        assert out["status"] == "not_found", out
        assert _plain_on(m) == {_PLAIN, f"{_PLAIN}-out"}
    _plain_block_world(monkeypatch, ("isolate", API, API, None),
                       ("create_vm", "northeurope", "rg-app1", "batch", _API_NSG, "Linux"), check=check)


@pytest.mark.parametrize("fault", [("nsg.get", "always-429"), ("nsg.list", "always-429")])
def test_an_unblock_says_the_old_block_it_cant_attribute(monkeypatch, fault):
    """api alone on its NSG with its older plain-named block, whose sharing can't be read
    (the NSG, or the subscription's NSGs where a NIC away would show): unknown. The
    block is left — the IP stays blocked — and said: `not_found` was answered while the
    rules stayed (I4S, review). Readable again, the unblock takes it."""
    def check(m):
        m.chaos.arm(fault)
        try:
            out = m.connector.unblock_ip(ATTACKER, API)
        finally:
            m.chaos.arm(None)
        assert out["status"] == "unblock_partial", out
        assert any("partage illisible" in f and _PLAIN in f for f in out["failed"]), out
        assert _plain_on(m) == {_PLAIN, f"{_PLAIN}-out"}
        out = m.connector.unblock_ip(ATTACKER, API)
        assert out["status"] == "unblocked" and not _plain_on(m), out
    _plain_block_world(monkeypatch, check=check)


# I8S (#245): two Glorfindel hosts, each its own state directory — the machine has one.
# A case: how host 1 finds the NIC (re-isolated by host 1, bare, or still in host 2's
# quarantine), host 2's quarantine group (the same as host 1's, or another), the lift (release
# or reset), where the 429 falls (in the re-isolation or in the lift), its kind and position.
_LIFTS = ("release", "reset")
_TWO_HOSTS = (
    # The issue's sequence: a 429 at each call of host 1's re-isolation, then its release.
    [("reisolated", "same", "release", "isolate", "before-429", k) for k in range(1, 27)]
    + [("reisolated", "same", "release", "isolate", "after-429", k) for k in range(1, 9)]
    # The 429 in the lift itself (re-isolated cleanly), then the operator's retry; the reset.
    + [("reisolated", "same", "release", "lift", "before-429", k) for k in range(1, 16)]
    + [("reisolated", "same", "reset", where, "before-429", k)
       for where in ("isolate", "lift") for k in range(1, 16)]
    # No re-isolation: the NIC bare, or still in host 2's quarantine; host 1's state says
    # "none"; a 429 before or after each call of the lift.
    + [(nic, "same", lift, "lift", kind, k) for nic in ("bare", "in-quarantine") for lift in _LIFTS
       for kind in ("before-429", "after-429") for k in range(1, 16)]
    # Host 2's configuration names another quarantine group: its tag X is there, host 1's
    # "none" in the VM's group (I8S, review).
    + [(nic, "other", lift, "lift", "before-429", k) for nic in ("reisolated", "bare", "in-quarantine")
       for lift in _LIFTS for k in range(1, 11)])


@pytest.mark.parametrize("nic_is,group,lift_with,where,kind,k", _TWO_HOSTS)
def test_two_hosts_a_stale_none_never_leaves_the_nic_bare(monkeypatch, nic_is, group, lift_with, where, kind, k):
    """Two hosts with separate states. A bare NIC; host 1 isolates it (state and tag:
    "none"); someone takes our NSG off, then the customer gives the NIC an NSG X; host 2
    isolates it (tag: X); our NSG taken off again; host 1 isolates it again — a 429 at
    call k — then releases it. Its state's "none" was followed over the tag: 10 positions
    of 26 ended `released` with the NIC without any NSG (I8S, #245); the reset, and a
    lift with no re-isolation, the same. The tag that names X wins over the state's
    "none" — found in another quarantine group too; a 429 never writes "none" over it,
    nor puts the NIC back bare; a tag that can't be read fails the lift, never "none" on a
    guess; verify_release doesn't say released while X is off the NIC. After the
    operator's retry the NIC is on X, and verify_release agrees."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    host1 = actions._ISOLATION_STATE_DIR
    try:
        m.build(_net(quarantine=True))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        assert f.nics[nic]["nsg"] is None
        assert c.isolate_vm(WEB1)["status"] == "isolated"                  # host 1: "none"
        f.nics[nic]["nsg"] = None                                         # someone, by hand
        https = _rule("allow-https", 110, dict(access="Allow", direction="Inbound",
                                               source_address_prefix="Internet",
                                               destination_address_prefix="*", destination_port_range="443"))
        x = f.add_nsg("rg-app1", "nsg-web-x", [https])                     # the customer's new design
        f.nics[nic]["nsg"] = f.nics[nic]["design_nsg"] = x
        m.design = f.snapshot()                                           # the oracles judge by it
        m.design["nsgs"] = {k: g for k, g in m.design["nsgs"].items() if g["tags"].get("managed-by") != "glorfindel"}
        actions._ISOLATION_STATE_DIR = m.home / "host2" / "isolation"
        if group == "other":                                              # host 2's configuration
            m.config = {**m.config, "rg": "rg-sec"}
            m._write_config()
        assert c.isolate_vm(WEB1)["status"] == "isolated"                  # host 2: tag X
        if group == "other":
            m.config = {**m.config, "rg": ""}
            m._write_config()
        if nic_is != "in-quarantine":
            f.nics[nic]["nsg"] = None                                     # by hand, again
            m.detached.add(nic)
        actions._ISOLATION_STATE_DIR = host1
        lift = (lambda: c.sweep_vm_rules(WEB1)) if lift_with == "reset" else (lambda: c.release_isolation(WEB1))
        if nic_is == "reisolated":
            m._run((k, kind) if where == "isolate" else None, lambda: c.isolate_vm(WEB1))
        else:
            assert c.verify_release(WEB1)["verified"] is not True, "verify_release True, X off the NIC"
        out, _ = m._run((k, kind) if where == "lift" else None, lift)
        m.customer_configuration_untouched()
        m.never_more_open_than_designed()
        done = ("swept",) if lift_with == "reset" else ("released",)
        if group == "other" and nic_is != "in-quarantine":
            # SEC-H: a quarantine NSG of another group never chooses the original of a NIC host 1
            # holds bare or in its own quarantine — a decoy could name any NSG there. The lift is
            # not done, the NIC kept as it is; the operator writes X on host 1's tag, then it is.
            assert (out or {}).get("status") not in done, out
            now = f.nics[nic]["nsg"]
            assert now is None or actions._is_quarantine_nsg(now), f"the NIC on {now}, followed on a guess"
            assert c.verify_release(WEB1)["verified"] is not True, "verify_release True, X off the NIC"
            ours = next(g for g in f.nsgs.values() if actions._is_quarantine_nsg(g["id"])
                        and key(g["id"]).split("/")[4] == "rg-app1")
            ours["tags"][c._orig_tag(f.nics[nic]["id"])] = x
        if (out or {}).get("status") in done:
            assert key(f.nics[nic]["nsg"] or "") == key(x), (
                f"{out['status']}, the NIC on {f.nics[nic]['nsg'] or 'no NSG'} — its NSG is X")
        else:
            # Not done: the NIC kept as it was (bare) or in quarantine, never put back bare
            # on a guess; the retry, the 429 gone, puts X back.
            now = f.nics[nic]["nsg"]
            assert (now is None and nic_is != "in-quarantine") or (now and actions._is_quarantine_nsg(now)) \
                or key(now or "") == key(x), f"{(out or {}).get('status')}: the NIC on {now or 'no NSG'}"
            if key(now or "") != key(x):
                assert c.verify_release(WEB1)["verified"] is not True, "verify_release True, X off the NIC"
            out = lift()
            assert out["status"] in done, out
        assert key(f.nics[nic]["nsg"] or "") == key(x), f"the NIC on {f.nics[nic]['nsg'] or 'no NSG'}, not X"
        assert c.verify_release(WEB1)["verified"] is True
        m.customer_configuration_untouched()
        m.never_more_open_than_designed()
    finally:
        actions._ISOLATION_STATE_DIR = host1
        shutil.rmtree(m.home, ignore_errors=True)


# ISU (#264): the small follow-ups of the reviews of I1S, I8S and I4S.

def _host_dirs():
    from glorfindel import actions
    return actions._ISOLATION_STATE_DIR, actions._BLOCK_STATE_DIR


def _set_host_dirs(dirs) -> None:
    from glorfindel import actions
    actions._ISOLATION_STATE_DIR, actions._BLOCK_STATE_DIR = dirs


@pytest.mark.parametrize("tag", ["readable", "unreadable"])
def test_two_hosts_an_unblock_behind_the_quarantine_finds_the_block_on_x(monkeypatch, tag):
    """Host 1 isolates a bare NIC (state and tag: "none"); our NSG is taken off by hand and
    the customer gives the NIC an NSG X; host 2 blocks the attacker (on X), then isolates
    the NIC (tag: X). Host 1 unblocks: its state's "none" hid X, `not_found` was answered
    while the IP stayed blocked on X, put back with X at the release (ISU, #264; I8S). The
    tag that names X wins, as at the release; a tag that can't be read is
    `unblock_partial`, never "none" on a guess. Since INV12 (#2007), the block of a NIC whose
    original is unknown is looked for by its hash on every NSG: found on X, it goes, the
    partial still said — and the retry finds nothing left."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    host1 = _host_dirs()
    try:
        m.build(_net(quarantine=True))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        assert f.nics[nic]["nsg"] is None
        assert c.isolate_vm(WEB1)["status"] == "isolated"                  # host 1: "none"
        f.nics[nic]["nsg"] = None                                         # someone, by hand
        x = f.add_nsg("rg-app1", "nsg-web-x")
        f.nics[nic]["nsg"] = f.nics[nic]["design_nsg"] = x
        _set_host_dirs((m.home / "host2" / "isolation", m.home / "host2" / "blocks"))
        assert c.block_suspicious_ip(ATTACKER, WEB1)["status"] == "blocked"   # on X
        assert c.isolate_vm(WEB1)["status"] == "isolated"                  # host 2: tag X
        _set_host_dirs(host1)

        def on_x():
            return {n for n in f.nsgs[key(x)]["rules"] if n.startswith("glorfindel-block-")}
        assert on_x()
        if tag == "unreadable":
            m.chaos.arm(("nsg.get", "always-429"))
            try:
                out = m.connector.unblock_ip(ATTACKER, WEB1)
            finally:
                m.chaos.arm(None)
            assert out["status"] == "unblock_partial" and not on_x(), out
            assert any("NSG d'origine" in e for e in out["failed"]), out
        out = c.unblock_ip(ATTACKER, WEB1)
        assert out["status"] == ("unblocked" if tag == "readable" else "not_found") and not on_x(), out
    finally:
        _set_host_dirs(host1)
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("bare", [False, True])
@pytest.mark.parametrize("lift_with", ["release", "reset"])
@pytest.mark.parametrize("known_by", ["state", "tag"])
def test_an_original_gone_says_how_to_get_out(monkeypatch, known_by, lift_with, bare):
    """The NIC's own NSG deleted while it is in quarantine (or left bare by hand): the lift
    fails and keeps the NIC as it is — wanted — but said only that the NSG wasn't found
    (ISU, #264; I8S). It says how to get out: recreate it, put by hand on the NIC the NSG
    it must carry — or, when only our tag names it, set the tag to "none" (the state's
    original wins over the tag: never offered then). Each way out taken, the retry lifts."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, web_nic={"own": "dedicated"}))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        x = f.nics[nic]["nsg"]
        assert c.isolate_vm(WEB1)["status"] == "isolated"
        q = f.nics[nic]["nsg"]
        assert actions._is_quarantine_nsg(q)
        if known_by == "tag":
            for p in actions._ISOLATION_STATE_DIR.glob("*.json"):
                p.unlink()                                                # the state lost
        if bare:
            f.nics[nic]["nsg"] = None                                     # ours taken off by hand
        assert f.delete_nsg(x)                                           # the customer's NSG gone
        lift = (lambda: c.sweep_vm_rules(WEB1)) if lift_with == "reset" else (lambda: c.release_isolation(WEB1))
        done = "swept" if lift_with == "reset" else "released"
        out = lift()
        assert out["status"] == ("swept_partial" if lift_with == "reset" else "release_partial"), out
        said = [e for e in out["failed"] if "n'existe plus" in e]
        assert said and "rg-app1/nsg-web-nic" in said[0], out
        assert "recréer" in said[0] and "poser à la main" in said[0], said
        tag = actions.AzureConnector._orig_tag(f.nics[nic]["id"])
        assert (f"{tag}=none" in said[0]) == (known_by == "tag"), said
        assert f.nics[nic]["nsg"] == (None if bare else q)                # kept as it was
        assert lift()["status"] == out["status"]                          # nothing changed: again
        if known_by == "tag":
            f.nsgs[key(q)]["tags"][tag] = "none"                            # the tag set to none
            assert lift()["status"] == done
            assert f.nics[nic]["nsg"] is None
        elif bare:
            f.add_nsg("rg-app1", "nsg-web-nic")                              # recreated
            assert lift()["status"] == done
            assert key(f.nics[nic]["nsg"] or "") == key(x)
        else:
            y = f.add_nsg("rg-app1", "nsg-web-y")                            # another, by hand
            f.nics[nic]["nsg"] = y
            assert lift()["status"] == done
            assert key(f.nics[nic]["nsg"] or "") == key(y)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_an_original_that_cant_be_read_is_not_called_gone(monkeypatch):
    """The original refused (403), not deleted: the lift fails as it did, and never says
    it no longer exists — only a 404 on its id does (ISU, #264). Readable again, lifted."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, web_nic={"own": "dedicated"}))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        x = f.nics[nic]["nsg"]
        assert c.isolate_vm(WEB1)["status"] == "isolated"
        f.unreadable.add(key(x))
        out = c.release_isolation(WEB1)
        assert out["status"] == "release_partial", out
        assert out["failed"] and not any("n'existe plus" in e for e in out["failed"]), out
        f.unreadable.discard(key(x))
        assert c.release_isolation(WEB1)["status"] == "released"
        assert key(f.nics[nic]["nsg"] or "") == key(x)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("subnet_too", [False, True])
def test_an_unblock_says_a_plain_block_may_be_a_perimeter_one(monkeypatch, subnet_too):
    """api's older plain-named block on its own NSG, whose sharing can't be read. When that
    NSG is its subnet's too, the plain name is also a perimeter block's: the unblock says
    "d'une ancienne version ou de périmètre", not only "d'une ancienne version" (ISU,
    #264; I4S)."""
    def check(m):
        if subnet_too:
            m.fake.subnets[key(m.fake.nics[_nic("rg-edge", "api-nic")]["subnet"])]["nsg"] = _API_NSG
        m.chaos.arm(("nsg.get", "always-429"))
        try:
            out = m.connector.unblock_ip(ATTACKER, API)
        finally:
            m.chaos.arm(None)
        said = [f for f in out["failed"] if _PLAIN in f]
        assert len(said) == 2, out                                        # in and out
        for s in said:
            assert "partage illisible" in s and "blocage d'une ancienne version" in s, out
            assert ("ou de périmètre" in s) == subnet_too, s
        assert _plain_on(m) == {_PLAIN, f"{_PLAIN}-out"}
    _plain_block_world(monkeypatch, check=check)


_API_OWN = _NSG.format(rg="rg-edge", name="nsg-api-nic")
_API_LOW = key(API)
_NEW_API = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.compute/virtualmachines/api"


def test_a_bare_nic_held_in_quarantine_with_an_unknown_original_is_not_released(monkeypatch):
    """SEC3's harness, frozen (I3F, #287): an older version's isolation on api's own NSG;
    api isolated by quarantine, the tags lost, left bare; a new VM on that NSG reset.
    The quarantine group then turns into the VM's own: api, re-isolated into a second
    quarantine NSG (its original read from the state), loses its state and that NSG's
    tags, is isolated again — its original unknown now (Q7) — and is left bare. Until
    then verify_release said "api-nic : sans NSG, nsg-api-nic non remis"; from there it
    said verified, the NIC without its NSG and the old isolation still on it."""
    _run(monkeypatch, _net(quarantine=True, quarantine_rg="rg-sec", legacy=("api-nic", True),
                           api_nic={"own": "dedicated"}),
         ("an_old_isolations_vm_goes_away", (_API_OWN, API), True, True, "rg-app1", "api", "Linux", True,
          _NEW_API),
         ("config_changes", {"quarantine": True, "rg": "", "readable": True, "forensic": []}, True),
         ("bare_with_an_unknown_original", API, _API_LOW, None, _nic("rg-edge", "api-nic"), "isolate+release",
          (4, "before-429")))


@pytest.mark.parametrize("way_out", ["nsg", "tag"])
def test_a_bare_nic_whose_original_is_unknown_is_said_bare(monkeypatch, way_out):
    """The same, said (I3F, #287): web isolated by quarantine, its state and our tag lost,
    isolated again — its original unknown (Q7) — then left bare by hand. verify_release
    says the original is unknown, never released; the release keeps the placement and
    says the NIC carries no NSG — it said "La carte reste en quarantaine" and "NSG de
    quarantaine non détaché", of a NIC with no NSG at all. Each way out it names (the
    NSG put back on the NIC, or our tag) lets the retry finish."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, web_nic={"own": "dedicated"}))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        own = f.nics[nic]["nsg"]
        assert c.isolate_vm(WEB1)["status"] == "isolated"
        q = f.nics[nic]["nsg"]
        for p in actions._ISOLATION_STATE_DIR.glob("*.json"):
            p.unlink()                                                    # the state lost
        tag = actions.AzureConnector._orig_tag(f.nics[nic]["id"])
        f.nsgs[key(q)]["tags"].pop(tag)                                   # and our tag
        assert c.isolate_vm(WEB1)["status"] == "isolated"                 # original unknown now
        f.nics[nic]["nsg"] = None                                         # ours taken off by hand
        check = c.verify_release(WEB1)
        assert check["verified"] is False, check
        assert any("web-nic" in u and "inconnu" in u for u in check["original_unknown"]), check
        out = c.release_isolation(WEB1)
        assert out["status"] == "release_partial", out
        said = [e for e in out["failed"] if e.startswith("web-nic")]
        assert said and "carte sans NSG" in said[0] and "inconnu" in said[0], out
        assert "reste en quarantaine" not in said[0] and "non détaché" not in said[0], said
        assert tag in said[0] and "poser sur la carte" in said[0].lower(), said
        assert f.nics[nic]["nsg"] is None and actions._load_isolation_state(WEB1), out   # kept as it was
        if way_out == "tag":
            f.nsgs[key(q)]["tags"][tag] = own                              # the tag, by hand
        else:
            f.nics[nic]["nsg"] = own                                       # the NSG, by hand
        assert c.release_isolation(WEB1)["status"] == "released"
        assert key(f.nics[nic]["nsg"] or "") == key(own)
        assert c.verify_release(WEB1)["verified"] is True
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_race_whose_two_operations_rewrite_the_escalations_store(monkeypatch):
    """Two operations of a race that each rewrite the escalations store (two reassertions
    whose sweeps both leave a card). The store's lock (SEC3) was not the scheduler's: one
    operation stopped at its write, inside that lock, left the other blocked in it out of
    the scheduler's sight — I11 « op-2 never came back » ({'op-1': 'wait', 'op-2': 'run'},
    #292), then the teardown's sweep waiting behind it forever (the macOS job of I3F, 29/10).
    Each lock the code takes in a race is the scheduler's (_scheduled)."""
    import json
    from glorfindel import escalations
    from .test_invariants import _CURRENT, _Chaos, _Scheduler
    invariant_env(monkeypatch)
    monkeypatch.setattr(_CURRENT, "chaos", _Chaos())

    @escalations._locked
    def rewrite(n):
        escalations._write_lines([json.dumps({"n": n})])

    try:
        for seed in range(8):           # each order of the two: one stopped inside, then the other
            _CURRENT.scheduler = _Scheduler(seed)
            out = _CURRENT.scheduler.run([("op-1", lambda: rewrite(1)), ("op-2", lambda: rewrite(2))])
            assert all(exc is None for _, exc in out.values()), out
    finally:
        _CURRENT.scheduler = None


@pytest.mark.parametrize("k", [7, 8])
def test_an_unblock_looks_behind_a_quarantine_taken_off(monkeypatch, k):
    """Seed 210 at 500 sequences, shrunk by hand (U3F, #293): api blocked, the block cut
    off before its state (after its inbound rule, or after both), then isolated by
    quarantine, and someone takes our NSG off the NIC, left bare. The block lies on the
    NIC's own NSG, away from it; the unblock looked behind a quarantine only — `not_found`
    while the rules stayed, and the release then put the NSG back with the IP blocked."""
    _run(monkeypatch, _net(quarantine=True, api_nic={"own": "dedicated"}),
         ("block", API, API, (k, "before-crash"), 22),
         ("isolate", API, API, None),
         ("someone_detaches_the_quarantine", _nic("rg-edge", "api-nic")),
         ("unblock", API, API, None),
         ("release", API, API, None))


@pytest.mark.parametrize("known_by", ["state", "tag", "nothing"])
def test_an_unblock_of_a_bare_nic_takes_the_block_or_says_it(monkeypatch, known_by):
    """The same, said (U3F): the NIC's own NSG known by the state, or by our tag (the
    state lost), the block on it goes — `unblocked`. Known by nothing (state and tags
    lost before a re-isolation, Q7), the NSG the block may lie on can't be named: never
    `not_found` — `unblock_partial`, the NIC named. Since INV12 (#2007), its block is looked
    for by its hash on every NSG, as a bare NIC's: found on its own NSG, it goes."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, api_nic={"own": "dedicated"}))
        f, c, nic = m.fake, m.connector, _nic("rg-edge", "api-nic")
        own = key(f.nics[nic]["nsg"])
        assert c.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
        for p in actions._BLOCK_STATE_DIR.glob("*.json"):
            p.unlink()                                            # the block's state never written
        ours = {n for n in f.nsgs[own]["rules"] if n.startswith("glorfindel-block-")}
        assert len(ours) == 2, ours
        assert c.isolate_vm(API)["status"] == "isolated"
        q = key(f.nics[nic]["nsg"])
        if known_by != "state":
            for p in actions._ISOLATION_STATE_DIR.glob("*.json"):
                p.unlink()
        if known_by == "nothing":
            f.nsgs[q]["tags"].pop(actions.AzureConnector._orig_tag(f.nics[nic]["id"]))
            assert c.isolate_vm(API)["status"] == "isolated"       # its original unknown now
        f.nics[nic]["nsg"] = None                                  # ours taken off by hand
        out = c.unblock_ip(ATTACKER, API)
        left = {n for n in f.nsgs[own]["rules"] if n.startswith("glorfindel-block-")}
        if known_by == "nothing":
            assert out["status"] == "unblock_partial", out
            assert any(e.startswith("api-nic") and "inconnu" in e for e in out["failed"]), out
            assert {r.lower() for r in out["deleted_rules"]} == ours and not left, out
        else:
            assert out["status"] == "unblocked" and {r.lower() for r in out["deleted_rules"]} == ours, out
            assert not left
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_stuck_race_fails_and_lets_the_teardown_through(monkeypatch):
    """A race that blocks on purpose: op-1 holds the VM's lock and waits for its turn;
    op-2 waits, out of the scheduler's sight, for op-1 to be gone — and never comes back.
    I11 failed, but op-1 stayed in its wait, the lock held, and the teardown that takes
    it next waited forever: the job hung instead of failing (I3F's review). Now the
    waiting thread unwinds, its lock goes with it, and the failure is what is seen."""
    import threading
    from glorfindel import actions
    from .test_invariants import _CURRENT, _Abandoned, _Chaos, _Scheduler
    invariant_env(monkeypatch)
    monkeypatch.setattr(_CURRENT, "chaos", _Chaos())
    gone = threading.Event()

    def holder():
        ev = gone
        try:
            with actions._vm_lock("u3f-vm"):              # the scheduler's: turns inside
                for _ in range(4):
                    _CURRENT.scheduler.point()
        finally:
            ev.set()

    def outside():
        ev = gone
        _CURRENT.scheduler.point()
        ev.wait(30)                                       # out of the scheduler's sight

    stuck = 0
    try:
        for seed in range(8):
            gone = threading.Event()
            _CURRENT.scheduler = sched = _Scheduler(seed, timeout=0.3)
            try:
                out = sched.run([("op-1", holder), ("op-2", outside)])
            except AssertionError as exc:
                assert "I11" in str(exc), exc
                stuck += 1
            else:
                assert all(exc is None for _, exc in out.values()), out
            _CURRENT.scheduler = None
            with actions._vm_lock("u3f-vm", timeout=3):   # the teardown's turn
                pass
            gone.set()                                    # a thread still out of sight goes
    finally:
        _CURRENT.scheduler = None
    assert stuck, "no seed made the race stick: the test proves nothing"
    assert issubclass(_Abandoned, BaseException) and not issubclass(_Abandoned, Exception)


def test_two_driven_locks_taken_in_reverse_order_fail_fast(monkeypatch):
    """A deadlock between two driven locks: op-1 holds A and wants B, op-2 holds B and
    wants A. Each gives its turn away at every try, so every turn comes back in time and
    I11 never fell — the race ran forever (U3F review). Turns that only find taken locks
    are counted: past the limit, the race fails as a livelock, its threads unwound, and
    the locks are free for whoever comes next."""
    import threading
    import time
    from glorfindel import actions
    from .test_invariants import _CURRENT, _Chaos, _Scheduler
    invariant_env(monkeypatch)
    monkeypatch.setattr(_CURRENT, "chaos", _Chaos())

    def one_then_other(first, second):
        def op():
            with actions._vm_lock(first):
                with actions._vm_lock(second):
                    pass
        return op

    locked = 0
    try:
        for seed in range(8):
            _CURRENT.scheduler = sched = _Scheduler(seed, timeout=5)
            t0, got = time.monotonic(), {}

            def race():
                try:
                    got["out"] = sched.run([("op-1", one_then_other("u3f-a", "u3f-b")),
                                            ("op-2", one_then_other("u3f-b", "u3f-a"))])
                except AssertionError as exc:
                    got["exc"] = exc
            th = threading.Thread(target=race, daemon=True)
            th.start()
            th.join(15)
            if th.is_alive():                              # the race never ends: free it, then fail
                with sched.cv:
                    sched.abandoned = True
                    sched.cv.notify_all()
                th.join(10)
                pytest.fail("two driven locks taken crosswise: the race never ended")
            if "exc" in got:
                assert "I11: livelock" in str(got["exc"]), got["exc"]
                assert time.monotonic() - t0 < 5, "a livelock must fail before a turn's timeout"
                assert not sched.hung, sched.hung
                locked += 1
            else:
                assert all(exc is None for _, exc in got["out"].values()), got
            _CURRENT.scheduler = None
            for name in ("u3f-a", "u3f-b"):
                with actions._vm_lock(name, timeout=3):    # the teardown's turn
                    pass
    finally:
        _CURRENT.scheduler = None
    assert locked, "no seed took the locks crosswise: the test proves nothing"


def test_a_thread_out_of_sight_holding_a_lock_does_not_hang_the_teardown(monkeypatch):
    """A race whose thread blocks out of the scheduler's sight while it holds a driven
    lock — web's: it never unwinds. I11 fails, and the teardown's recovery, which takes
    web's lock, used to wait behind it forever. The failure names the thread, and the
    teardown skips the recovery behind it (I11 has failed already). The next example —
    Hypothesis replays one while shrinking — then wrote on web behind the same lock, a
    process-wide object: it gets registries of its own now, and the thread's name is
    never one of a later race's."""
    import functools
    import threading
    from glorfindel import actions
    from . import test_invariants
    invariant_env(monkeypatch)
    monkeypatch.setattr(test_invariants, "_Scheduler", functools.partial(test_invariants._Scheduler, timeout=0.5))
    gone = threading.Event()

    def holder():
        with actions._vm_lock("web"):
            gone.wait(60)                                   # out of the scheduler's sight

    m = IsolationMachine()
    done = threading.Event()
    try:
        m.build(_net())
        with pytest.raises(AssertionError, match="never unwound"):
            m._race(Script(0), (WEB1, "hold", holder), (WEB1, "hold", lambda: None))
        assert m.hung == ["op-1"], m.hung
        th = threading.Thread(target=lambda: (m.teardown(), done.set()), daemon=True)
        th.start()
        th.join(10)
        assert done.is_set(), "the teardown waited behind the thread that never unwound"
        # The next example: a new machine, a write on web, one call after the other.
        m2, out = IsolationMachine(), {}
        m2.build(_net(quarantine=True))
        def write():
            try:
                out["isolate"] = m2.connector.isolate_vm(WEB1)
            except BaseException as exc:
                out["isolate"] = {"status": repr(exc)}
        th = threading.Thread(target=write, daemon=True)
        th.start()
        th.join(10)
        assert not th.is_alive(), "the next example's write on web waited behind the thread that never unwound"
        assert out["isolate"]["status"] == "isolated", out
        m2.teardown()
        sched = test_invariants._Scheduler(0, timeout=0.5)
        sched.run([("op-1", lambda: None)])
        assert set(sched.state) != {"op-1"} and set(sched._seen()) == {"op-1"}, sched.state
    finally:
        gone.set()
        if not done.is_set():
            done.wait(30)


def test_a_deleted_vm_leaves_no_isolation_on_a_shared_nsg(monkeypatch):
    """Seed 322 at 500, reduced (I7S, #303): web, on a tier NSG it shares, isolated by
    rules there (the quarantine off), then by quarantine — its state and tags lost, its
    NIC left bare, released twice (its original unknown). Isolated again while every
    NSG read is throttled: the bare NIC's isolation falls back on the subnet's NSG, and
    the state, written again, names only that one. web is then deleted. Its release
    found the VM gone, undid the subnet's rules and said `released`: the first
    isolation's rules stayed on the tier NSG, aimed at web's old address — the next VM
    given it behind that NSG is cut off."""
    _run(monkeypatch, _net(web_nic={"own": "tier"}, subnet_nsg=[]),
         ("block_then_isolate", WEB1, WEB1, None, 22, None, False, False),
         ("bare_with_an_unknown_original", WEB1, WEB1, None, _nic("rg-app1", "web-nic"), "release twice"),
         ("address_reused", WEB1, WEB1, ("nsg.get", "always-429"), True, False, "rg-app1", "web", False))


@pytest.mark.parametrize("known_by", ["state", "block", "unreadable state", "unreadable block"])
@pytest.mark.parametrize("listing", ["readable", "throttled"])
def test_a_deleted_vms_rules_go_with_its_release_or_are_said(monkeypatch, listing, known_by):
    """The same, said (I7S): web isolated by rules on the tier NSG, its state lost; then
    its NIC left bare and isolated again on the subnet's NSG (the state names the NIC),
    or only its block's state left (it names the NIC too). web is deleted; a new VM gets
    its address behind the tier NSG — cut off, and said (the orphan's card). The release
    of web looks for the rules named for its NIC on every NSG and takes them off; when
    the NSGs can't be listed, it says so and keeps a state — never `released` — and the
    retry finishes. The new VM is back to its design.
    A state of web's that can't be read (its isolation's, or its block's, which named
    the NIC) may name NICs nothing else does: `released` used to clear that file, the
    rules left (review). Now `release_partial`, the file kept as it is; repaired, the
    release finishes."""
    import copy
    import shutil

    from glorfindel import actions

    from .fake_azure import nic_id

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(web_nic={"own": "tier"}, subnet_nsg=[]))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        tier, ip, subnet = f.nics[nic]["nsg"], f.nics[nic]["ips"][0], f.nics[nic]["subnet"]
        if known_by in ("block", "unreadable block"):
            assert c.block_suspicious_ip(ATTACKER, WEB1, scope="vm", threat_port=22)["status"] == "blocked"
        assert c.isolate_vm(WEB1)["status"] == "isolated"                 # by rules, on the tier NSG
        ours = sorted(n for n in f.nsgs[key(tier)]["rules"] if n.startswith("glorfindel-iso-"))
        assert len(ours) == 2, ours
        if known_by != "unreadable state":
            for p in actions._ISOLATION_STATE_DIR.glob("*.json"):
                p.unlink()                                                # the state lost
        if known_by == "state":
            f.nics[nic]["nsg"] = None                                     # the NIC left bare
            out = c.isolate_vm(WEB1)
            assert out["status"] == "isolated" and "nsg-subnet" in out["nsg"], out
        where = {"unreadable state": actions._ISOLATION_STATE_DIR,
                 "unreadable block": actions._BLOCK_STATE_DIR}.get(known_by)
        kept = {p: p.read_text() for p in where.glob("*.json")} if where else {}
        assert kept or not where
        for p in kept:
            p.write_text("{not json")                                     # can't be read
        m._delete_vm(WEB1)
        new = f.add_vm("rg-new", "web", [{"rg": "rg-new", "name": "web-nic-9", "ips": [ip], "subnet": subnet,
                                          "nsg": tier, "policy": False, "location": "westeurope"}])
        m.vms.append(new)
        m.design["vms"][key(new)] = copy.deepcopy(f.vms[key(new)])
        m.design["nics"][key(nic_id("rg-new", "web-nic-9"))] = copy.deepcopy(f.nics[key(nic_id("rg-new", "web-nic-9"))])
        assert not m._back_to_design(new)                                 # cut off by web's rules
        said = {o["rule"].lower() for o in c.find_orphan_rules()}
        assert set(ours) <= said, said                                    # never in silence
        if kept:
            out = c.release_isolation(WEB1)
            assert out["status"] == "release_partial", out
            assert any("supprimée, état illisible" in e and "non vérifiée" in e for e in out["failed"]), out
            assert all(p.read_text() == "{not json" for p in kept), "the unreadable file was not kept as it was"
            assert set(ours) <= set(f.nsgs[key(tier)]["rules"]), "rules gone though the state was unknown"
            for p, text in kept.items():
                p.write_text(text)                                        # repaired
        if listing == "throttled":
            m.chaos.arm(("nsg.list", "always-429"))
            try:
                out = c.release_isolation(WEB1)
            finally:
                m.chaos.plan = None
            assert out["status"] == "release_partial", out
            assert any("supprimée" in e and "non vérifiée" in e for e in out["failed"]), out
            assert actions._load_isolation_state(WEB1), "the state of what is left was cleared"
            if known_by != "unreadable state":                            # there, undone by its placements
                assert set(ours) <= set(f.nsgs[key(tier)]["rules"]), "rules gone though the listing failed"
        out = c.release_isolation(WEB1)
        assert out["status"] == "released", out
        assert not [n for n in f.nsgs[key(tier)]["rules"] if n in ours], f.nsgs[key(tier)]["rules"]
        assert m._back_to_design(new), "the VM given web's address is still cut off"
        assert actions._load_isolation_state(WEB1) is None
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_failed_release_of_a_deleted_vm_keeps_its_nics_for_the_retry(monkeypatch):
    """MUT3 (#599, M1552), I7S: web blocked, then isolated by rules on the tier NSG, its isolation's
    state lost — only its block's names the NIC. web is deleted; its release can't list the NSGs:
    said, never `released`, a state kept that names the NIC (`known_nics`). Then the block's state
    is lost too: the retry knows the NIC from that kept state alone, finds the rules named for it
    and takes them off. Without it, the retry looked for nothing and said `released`, the rules
    left on the tier NSG, aimed at an address Azure hands to the next VM. Since ISO22b, the mark of
    a NIC in its VM's group finds them too: the kept NIC is told apart for a NIC in another group
    (ISO22c, the test below)."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(web_nic={"own": "tier"}, subnet_nsg=[]))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        tier = f.nics[nic]["nsg"]
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="vm", threat_port=22)["status"] == "blocked"
        assert c.isolate_vm(WEB1)["status"] == "isolated"                 # by rules, on the tier NSG
        ours = sorted(n for n in f.nsgs[key(tier)]["rules"] if n.startswith("glorfindel-iso-"))
        assert len(ours) == 2, ours
        for p in actions._ISOLATION_STATE_DIR.glob("*.json"):
            p.unlink()                                                    # the isolation's state lost
        m._delete_vm(WEB1)
        m.chaos.arm(("nsg.list", "always-429"))
        try:
            out = c.release_isolation(WEB1)
        finally:
            m.chaos.plan = None
        assert out["status"] == "release_partial", out
        for p in actions._BLOCK_STATE_DIR.glob("*.json"):
            p.unlink()                                                    # the block's state lost too
        out = c.release_isolation(WEB1)
        assert out["status"] == "released", out
        assert not [n for n in f.nsgs[key(tier)]["rules"] if n in ours], (
            "the retry looked for nothing: the rules named for the deleted VM's NIC stayed", f.nsgs[key(tier)]["rules"])
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_failed_release_of_a_deleted_vm_keeps_a_nic_of_another_group_for_the_retry(monkeypatch):
    """ISO22c (#1869, M1552), I7S: since ISO22b the release also finds a deleted VM's rules by their
    mark, the NIC's id rebuilt in the VM's group — the sequence above passes with or without the kept
    NICs. web's NIC here lives in the network's group (rg-net), not its VM's: Azure allows it. web
    blocked, then isolated by the pair on the subnet's NSG, its isolation's state lost (a crash): only
    its block's state names the NIC. web is deleted with its NIC; its release can't list the NSGs:
    `release_partial`, a state kept that names the NIC (`known_nics`). The block is lifted since, its
    state gone with it. The retry knows the NIC from that kept state alone and takes the pair off. Its
    mark proves nothing here (rebuilt in rg-app1, the NIC's id is another): without the kept NIC, the
    retry found nothing, said `released`, the pair left aimed at the address Azure hands to the next
    VM, unsaid."""
    import hashlib

    from azure.core.exceptions import HttpResponseError

    from glorfindel import actions

    from .fake_azure import _error, nic_id

    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    listing = {"fails": False}

    def chaos(op, phase, write):
        if op == "nsg.list" and listing["fails"]:
            raise _error(HttpResponseError, 429, "(TooManyRequests) nsg.list: too many requests")

    f = FakeAzure(chaos)
    subnet_nsg = f.add_nsg("rg-net", "nsg-subnet")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", subnet_nsg)
    f.add_vm("rg-app1", "web", [{"rg": "rg-net", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": None}])
    f.add_vm("rg-app2", "app", [{"rg": "rg-app2", "name": "app-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                 "nsg": None}])
    c = actions.AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    g = f.nsgs[key(subnet_nsg)]
    mark = hashlib.sha256(nic_id("rg-net", "web-nic").lower().encode()).hexdigest()[:32]

    assert c.block_suspicious_ip(ATTACKER, WEB1, scope="vm", threat_port=22)["status"] == "blocked"
    assert c.isolate_vm(WEB1)["status"] == "isolated"
    pair = sorted(n for n in g["rules"] if n.startswith("glorfindel-iso-"))
    assert len(pair) == 2 and all(n.removesuffix("-out").endswith(mark) for n in pair), pair
    actions._clear_isolation_state(WEB1)                                  # the isolation's state lost
    for n in f.vms.pop(key(WEB1))["nics"]:                                # deleted with its NIC
        f.nics.pop(key(n))
    listing["fails"] = True
    try:
        out = c.release_isolation(WEB1)
    finally:
        listing["fails"] = False
    assert out["status"] == "release_partial", out
    assert sorted(n for n in g["rules"] if n.startswith("glorfindel-iso-")) == pair, "the pair went unlisted"
    lifted = c.unblock_ip(ATTACKER, WEB1)
    assert lifted["status"] == "unblocked", lifted
    assert not list(actions._BLOCK_STATE_DIR.glob("*.json")), "the block's state still names the NIC"
    out = c.release_isolation(WEB1)
    assert out["status"] == "released", out
    assert not [n for n in g["rules"] if n in pair], (
        "the retry looked for nothing: the pair named for the deleted VM's NIC stayed", sorted(g["rules"]))
    assert actions._load_isolation_state(WEB1) is None


@pytest.mark.parametrize("nic_is", ["detached", "on another name", "on a namesake", "unreadable"])
def test_a_deleted_vms_nic_that_azure_kept_is_read_first(monkeypatch, nic_is):
    """The review's probe (I7S): `az vm delete` and Terraform keep a VM's NIC by default,
    detached. web, isolated by rules on the tier NSG, is deleted, its NIC kept; its state
    names only the NIC. Detached, or attached since to a VM of another name (our names
    carry `web`): its rules go. Attached to another `web` (another group) that Glorfindel
    isolates: that isolation has the same names — the release took them, the other web
    open again until the next pass. Now they stay and the release says so; the other
    web's own release takes them. A NIC that can't be read: never `released`."""
    import shutil

    from glorfindel import actions

    from .fake_azure import vm_id

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(web_nic={"own": "tier"}, subnet_nsg=[]))
        f, c, nic = m.fake, m.connector, _nic("rg-app1", "web-nic")
        tier = f.nics[nic]["nsg"]
        assert c.isolate_vm(WEB1)["status"] == "isolated"
        ours = sorted(n for n in f.nsgs[key(tier)]["rules"] if n.startswith("glorfindel-iso-"))
        assert len(ours) == 2, ours
        for p in actions._ISOLATION_STATE_DIR.glob("*.json"):
            p.unlink()
        actions._save_isolation_state(WEB1, {"resource_id": WEB1, "placements": [],
                                             "known_nics": [f.nics[nic]["id"]]})
        vm = f.vms.pop(key(WEB1))                                         # deleted, its NIC kept
        other = None
        if nic_is in ("on another name", "on a namesake"):
            other = vm_id("rg-other", "web") if nic_is == "on a namesake" else vm_id("rg-app1", "batch")
            f.vms[key(other)] = {**vm, "id": other}
        if nic_is == "on a namesake":
            assert c.isolate_vm(other)["status"] == "isolated"            # the same names
        if nic_is == "unreadable":
            m.chaos.arm(("nic.get", "always-429"))
        try:
            out = c.release_isolation(WEB1)
        finally:
            m.chaos.plan = None
        left = sorted(n for n in f.nsgs[key(tier)]["rules"] if n.startswith("glorfindel-iso-"))
        if nic_is in ("detached", "on another name"):
            assert out["status"] == "released", out
            assert not left, left
            return
        assert out["status"] == "release_partial", out
        assert left == ours, left
        assert actions._load_isolation_state(WEB1), "the state that named the NIC was cleared"
        if nic_is == "unreadable":
            assert any("web-nic illisible" in e and "non vérifiée" in e for e in out["failed"]), out
            assert c.release_isolation(WEB1)["status"] == "released"       # readable again
            assert not [n for n in f.nsgs[key(tier)]["rules"] if n.startswith("glorfindel-iso-")]
            return
        assert any("rg-other/web" in e and "laissés" in e for e in out["failed"]), out
        assert c.verify_isolation(other)["verified"] is True              # the other web still cut off
        assert c.release_isolation(other)["status"] == "released"         # its own release takes them
        assert not [n for n in f.nsgs[key(tier)]["rules"] if n.startswith("glorfindel-iso-")]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


_SUBNET = _NSG.format(rg="rg-net", name="nsg-subnet")
_WEB2_BLOCK = "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"     # web2's NIC, in the IP's block


def test_a_perimeter_block_put_back_keeps_its_place(monkeypatch):
    """Found by the machine during I7S, shrunk to four steps (I5R, #311): web2 blocked on
    the perimeter (200), then for itself (210); someone turns the VM's rule into an allow;
    the reassertion puts the block back — the perimeter rule rewritten at the first number
    free, 220, under that allow: the attacker reached web2 on every port. A rewrite now
    keeps its place."""
    _run(monkeypatch, _net(quarantine=True, subnet_nsg=[]),
         ("block_perimeter", WEB2, WEB2, None, False),
         ("block", WEB2, WEB2, None, 22),
         ("tamper_with_our_rule", "access", (key(_SUBNET), _WEB2_BLOCK)),
         ("reassert", "non_disruptive", None))


def test_the_sequence_the_machine_found_on_i5(monkeypatch):
    """The same, as the machine drew it (I7S's run, shrunk): a crash drawn in the
    perimeter block, a 429 under the VM's, the reassertion inside a quarantine altered
    on another VM."""
    _run(monkeypatch, _net(quarantine=True, quarantine_rg="rg-sec", subnet_nsg=[]),
         ("block_perimeter", WEB2, WEB2, (11, "before-crash"), False),
         ("block", WEB2, key(WEB2), (10, "before-429"), 22),
         ("tamper_with_our_rule", "access", (key(_SUBNET), _WEB2_BLOCK)),
         ("quarantine_altered_then_reasserted", API, key(API), (8, "before-crash"), False, False,
          "protocol", (key(_NSG.format(rg="rg-sec", name="nsg-glorfindel-quarantine-northeurope")),
                       "glorfindel-quarantine-deny-in"), "non_disruptive", "no"))


def _allow_from_attacker(m, nsg: str, priority: int, direction: str = "Inbound"):
    FakeAzure._put_rule(m.fake.nsgs[key(nsg)], _rule_record(_rule(
        f"customer-allow-{priority}-{direction.lower()}", priority, dict(
            access="Allow", direction=direction,
            source_address_prefix=ATTACKER if direction == "Inbound" else "*",
            destination_address_prefix="*" if direction == "Inbound" else ATTACKER,
            destination_port_range="*"))))


def _reached_in(m, vm: str) -> set:
    return {f for f in m._open(vm, forensic=None) if f[3] == ATTACKER and f[2] == "in"}


@pytest.mark.parametrize("scope", ["vm", "subnet"])
@pytest.mark.parametrize("split", [False, True])
def test_a_block_written_again_never_moves_down(monkeypatch, scope, split):
    """A block written again — the reassertion, or the operator blocking twice — rewrites
    its rules under their names: each keeps the number it holds, or a smaller one. An
    allow put since, after the deny, stays after it. `split`: our outbound rule moved
    away by hand, and its number taken by another outbound rule — the inbound one keeps
    its own; the pair no longer shares a number."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        c, g = m.connector, m.fake.nsgs[key(_SUBNET)]
        assert c.block_suspicious_ip(ATTACKER, WEB2, scope=scope, threat_port=22)["status"] == "blocked"
        ours = {n: r["priority"] for n, r in g["rules"].items() if n.startswith("glorfindel-block-")}
        assert set(ours.values()) == {200}, ours
        if split:
            g["rules"][next(n for n in ours if n.endswith("-out"))]["priority"] = 4000
            _allow_from_attacker(m, _SUBNET, 200, "Outbound")
        _allow_from_attacker(m, _SUBNET, 205)
        assert not _reached_in(m, WEB2)
        c.block_suspicious_ip(ATTACKER, WEB2, scope=scope, threat_port=22)
        assert not _reached_in(m, WEB2), "the rewrite fell behind the allow at 205"
        now = {n: r["priority"] for n, r in g["rules"].items() if n.startswith("glorfindel-block-")}
        inbound = next(n for n in ours if not n.endswith("-out"))
        assert now[inbound] == 200, now
        if not split:
            assert all(now[n] <= ours[n] for n in ours), (ours, now)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)       # the allows aren't the machine's


def test_an_isolation_written_again_never_moves_down(monkeypatch):
    """The same for an isolation by rules (no quarantine): our outbound rule moved away by
    hand, its number taken by another outbound rule, an allow put after our inbound deny —
    isolated again, the inbound deny kept its number; moved to the first one free, it fell
    behind the allow."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        c, g = m.connector, m.fake.nsgs[key(_SUBNET)]
        assert c.isolate_vm(WEB2)["status"] == "isolated"
        ours = {n: r["priority"] for n, r in g["rules"].items() if n.startswith("glorfindel-iso")}
        p = c.ISOLATION_PRIORITY
        assert set(ours.values()) == {p}, ours
        g["rules"][next(n for n in ours if n.endswith("-out"))]["priority"] = 4000
        _allow_from_attacker(m, _SUBNET, p, "Outbound")
        _allow_from_attacker(m, _SUBNET, p + 1)
        assert not _reached_in(m, WEB2)
        c.isolate_vm(WEB2)
        assert not _reached_in(m, WEB2), "the rewrite fell behind the allow"
        now = {n: r["priority"] for n, r in g["rules"].items() if n.startswith("glorfindel-iso")}
        assert now[next(n for n in ours if not n.endswith("-out"))] == p, now
    finally:
        shutil.rmtree(m.home, ignore_errors=True)       # the allows aren't the machine's


def _gone_world(monkeypatch, *, isolated: bool, nic_to_web1: bool = False):
    """web2 (maybe isolated by rules, no quarantine) blocked, its block's entry lost — a
    crash before it was written, or written over —, then web2 deleted. `nic_to_web1`: its
    NIC kept and given to web1 (another VM named web), which blocks the attacker too —
    under the same names, the NIC's and the VM's name being the same."""
    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_net(subnet_nsg=[]))
    c = m.connector
    if isolated:
        assert c.isolate_vm(WEB2)["status"] == "isolated"
    assert c.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)["status"] == "blocked"
    for f in actions._BLOCK_STATE_DIR.glob("*.json"):
        f.unlink()
    web2 = m.fake.vms.pop(key(WEB2))
    if nic_to_web1:
        m.fake.vms[key(WEB1)]["nics"] += web2["nics"]
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="vm", threat_port=22)["status"] == "blocked"
    else:
        for n in web2["nics"]:
            m.fake.nics.pop(key(n))
    return m


def _block_rules(m) -> set:
    return {n for n in m.fake.nsgs[key(_SUBNET)]["rules"] if n.startswith(_WEB2_BLOCK)}


def test_an_unblock_of_a_deleted_vm_takes_the_block_its_records_name(monkeypatch):
    """I7S's cause on the unblock's side (I5R): the VM gone, the unblock answered
    `not_found` without looking (`return [], []`), the block left on the subnet's NSG for
    whoever gets the address. The NIC its isolation's state still names: the block goes,
    the isolation's rules stay."""
    import shutil

    m = _gone_world(monkeypatch, isolated=True)
    try:
        iso = {n for n in m.fake.nsgs[key(_SUBNET)]["rules"] if n.startswith("glorfindel-iso")}
        assert _block_rules(m) and iso
        out = m.connector.unblock_ip(ATTACKER, WEB2)
        assert out["status"] == "unblocked", out
        assert not _block_rules(m)
        assert {n for n in m.fake.nsgs[key(_SUBNET)]["rules"] if n.startswith("glorfindel-iso")} == iso
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_an_unblock_of_a_deleted_vm_says_the_block_nothing_names(monkeypatch):
    """Nothing names its NIC any more: the rules can't be told from a deleted homonym's —
    left, and said; never `not_found`."""
    import shutil

    m = _gone_world(monkeypatch, isolated=False)
    try:
        left = _block_rules(m)
        out = m.connector.unblock_ip(ATTACKER, WEB2)
        assert out["status"] == "unblock_partial", out
        assert all(any(r in f for f in out["failed"]) for r in left), out
        assert _block_rules(m) == left
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_an_unblock_of_a_deleted_vm_leaves_its_old_nic_on_another_vm(monkeypatch):
    """Its NIC given to another VM named web, blocked there under the same names: that
    block is the other VM's — the unblock of the deleted one leaves it, and says so
    (I7S's `_gone_nic_check`: they may be the deleted VM's, if the other isn't blocked)."""
    import shutil

    m = _gone_world(monkeypatch, isolated=True, nic_to_web1=True)
    try:
        left = _block_rules(m)
        assert left
        out = m.connector.unblock_ip(ATTACKER, WEB2)
        assert out["status"] == "unblock_partial", out
        assert any("rg-app1/web" in f and "le blocage porte les mêmes noms" in f for f in out["failed"]), out
        assert _block_rules(m) == left
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("which", ["blocks", "isolation"])
def test_an_unblock_of_a_deleted_vm_with_a_state_unreadable_says_it(monkeypatch, which):
    """Its block or isolation state can't be read: the NICs it may name are unknown —
    `unblock_partial`, the file named."""
    import shutil

    from glorfindel import actions

    m = _gone_world(monkeypatch, isolated=True)
    try:
        d = actions._BLOCK_STATE_DIR if which == "blocks" else actions._ISOLATION_STATE_DIR
        if which == "blocks":
            d.mkdir(parents=True, exist_ok=True)
            (d / f"web--{actions._rid_hash(WEB2)}.json").write_text("{not json")
        else:
            next(d.glob("*.json")).write_text("{not json")
        out = m.connector.unblock_ip(ATTACKER, WEB2)
        assert out["status"] == "unblock_partial", out
        assert any(f"{d.name}/" in f and "illisible" in f for f in out["failed"]), out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── RB1 (#321): the reassertion of a merged block, the unblock of a deleted VM ─────────

_DATA = _NSG.format(rg="rg-net", name="nsg-data")
_PERIMETER = "glorfindel-block-" + ATTACKER.replace(".", "-")


def _block_name(vm: str, nic: str, nic_key: str) -> str:
    """The VM block's rule of this NIC, by the naming convention (restated): 128 bits of SHA-256 of
    the NIC's id (SEC-H); too long for the NIC's name with the VM's, the VM's name alone."""
    import hashlib
    mark = hashlib.sha256(nic_key.rstrip("/").lower().encode()).hexdigest()[:32]
    base = f"{_PERIMETER}-{vm}-{nic}-{mark}"
    if len(base) + 4 > 80:
        base = f"{_PERIMETER}-{vm[:80 - 4 - len(_PERIMETER) - 2 - len(mark)]}-{mark}"
    return base.lower()


_DB0_BLOCK = _block_name("db--01", "db-nic-0", _nic("rg-app1", "db-nic-0"))
_DB1_BLOCK = _block_name("db--01", "db-nic-1", _nic("rg-app1", "db-nic-1"))


@pytest.mark.parametrize("modes", [("human_only",), ("non_disruptive", "non_disruptive")])
def test_a_merged_block_never_says_the_ip_unblocked_while_the_perimeter_holds(monkeypatch, modes):
    """RB1, finding 1, one subnet: web2 blocked on the perimeter (200), then for itself
    (210), in one entry (`scoped: false`); someone turns the VM's rule into an allow. The
    perimeter still cuts the attacker off. The reassertion put back the perimeter alone
    — the VM's rule stayed an allow — then said « disparu une deuxième fois — l'IP n'est
    plus bloquée »; in human_only, at once. False, on the prudent side."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block_perimeter", WEB2, WEB2, None, False),
         ("block", WEB2, WEB2, None, 22),
         ("tamper_with_our_rule", "access", (key(_SUBNET), _WEB2_BLOCK)),
         *[("reassert", mode, None) for mode in modes])


def test_a_merged_block_puts_back_the_vms_rules_on_every_subnet(monkeypatch):
    """RB1, finding 1, two subnets: Db--01's second NIC on a subnet of its own. The
    perimeter covers the primary NIC's subnet only, and the second NIC's rule was turned
    into an allow: the attacker reaches it. The reassertion put back the perimeter and
    said « reposé une fois » — db-nic-1 open."""
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[]),
         ("block_perimeter", DB, DB, None, False),
         ("block", DB, DB, None, 22),
         ("tamper_with_our_rule", "access", (key(_DATA), _DB1_BLOCK)),
         ("reassert", "non_disruptive", None))


def _cards(m) -> list[str]:
    from glorfindel import escalations
    return [e["reason"] for e in escalations.pending()
            if e.get("action") == "block_suspicious_ip" and e["signal_id"].startswith("reassert-")]


def test_a_merged_block_card_says_what_is_back_and_what_still_holds(monkeypatch):
    """The card of a merged block, both NICs' rules turned: in human_only it says where the
    IP is no longer blocked (db-nic-1) and where the perimeter still blocks it (db-nic-0)
    — never « reposé »; outside it, both rules are written again, the perimeter kept, and
    only then « reposé une fois »."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        c = m.connector
        out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet")       # db-nic-1 not behind it
        assert out["status"] == "blocked_partial" and out["uncovered_nics"] == ["db-nic-1"], out
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
        for nsg, name in ((_SUBNET, _DB0_BLOCK), (_DATA, _DB1_BLOCK)):
            m.fake.nsgs[key(nsg)]["rules"][name]["access"] = "Allow"
        m.reassert(Script("human_only", None))
        (card,) = _cards(m)
        assert "is no longer blocked on db-nic-1" in card and "db-nic-0" in card and "perimeter" in card, card
        assert "put back" not in card, card
        from glorfindel import actions
        actions._update_block_entry(DB, ATTACKER, drift_alerted_at=None)      # the operator acknowledged it
        m.reassert(Script("non_disruptive", None))
        (card,) = _cards(m)
        assert ": put back once" in card, card
        for nsg, name in ((_SUBNET, _DB0_BLOCK), (_DATA, _DB1_BLOCK), (_SUBNET, _PERIMETER)):
            assert m.fake.nsgs[key(nsg)]["rules"][name]["access"] == "Deny", (nsg, name)
        assert not m._attacker_flows(DB, None)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)      # the rules turned by hand aren't the machine's


def test_an_unblock_of_a_deleted_vm_says_how_to_take_what_it_leaves(monkeypatch):
    """RB1, finding 2: the rules it can't attribute are left — the message now says how
    to take them off, and that the unblock says them again while they stay: once taken
    off by hand, the next unblock is done."""
    import shutil

    m = _gone_world(monkeypatch, isolated=False)
    try:
        left = sorted(_block_rules(m))
        for _ in range(2):
            out = m.connector.unblock_ip(ATTACKER, WEB2)
            assert out["status"] == "unblock_partial", out
            for r in left:
                said = [f for f in out["failed"] if r in f]
                assert said and f"az network nsg rule delete -g rg-net --nsg-name nsg-subnet -n {r}" in said[0], out
                assert "tant qu'elle reste" in said[0], said
        for r in left:
            del m.fake.nsgs[key(_SUBNET)]["rules"][r]
        assert m.connector.unblock_ip(ATTACKER, WEB2)["status"] == "not_found"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("case", ["entry lost", "tied elsewhere", "entry kept"])
def test_an_unblock_of_a_deleted_vm_says_a_perimeter_block_nothing_ties_elsewhere(monkeypatch, case):
    """RB1, finding 2: a perimeter block of the deleted VM's, its entry lost: neither looked
    for nor said — `not_found`, the IP blocked for the whole subnet. Now said, left (it
    covers every VM of the subnet), with how to take it off. One another VM's entry
    records (web1 blocked the IP on the same subnet) is that VM's; and with its own entry
    kept (a VM block), the deleted VM's entry says what was its own — nothing else said."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        c = m.connector
        perimeter_of = WEB1 if case == "entry kept" else WEB2
        assert c.block_suspicious_ip(ATTACKER, perimeter_of, scope="subnet")["status"] == "blocked"
        if case == "tied elsewhere":
            assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        if case == "entry kept":
            assert c.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)["status"] == "blocked"
        (actions._BLOCK_STATE_DIR / f"web--{actions._rid_hash(perimeter_of)}.json").unlink()
        web2 = m.fake.vms.pop(key(WEB2))
        for n in web2["nics"]:
            m.fake.nics.pop(key(n))
        out = c.unblock_ip(ATTACKER, WEB2)
        assert {_PERIMETER, f"{_PERIMETER}-out"} <= set(m.fake.nsgs[key(_SUBNET)]["rules"])
        if case != "entry lost":
            assert out["status"] == ("unblocked" if case == "entry kept" else "not_found"), out
            return
        assert out["status"] == "unblock_partial", out
        said = [f for f in out["failed"] if _PERIMETER in f]
        assert said and "périmètre" in said[0], out
        assert f"az network nsg rule delete -g rg-net --nsg-name nsg-subnet -n {_PERIMETER}" in said[0], said
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_our_outbound_rule_turned_inbound_never_collides_with_the_rewrite(monkeypatch):
    """RB1, finding 3: someone turns our `-out` rule into an Inbound one, at a number below
    the first free (here its own, 200, the inbound one deleted). Our names don't count
    among the numbers taken: 200 read as free, the inbound deny written there met the
    turned rule — Azure refuses two rules of one direction at one number, and nothing
    was put back. Only a rule of ours in its own direction frees its number."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        c, g = m.connector, m.fake.nsgs[key(_SUBNET)]["rules"]
        assert c.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)["status"] == "blocked"
        del g[_WEB2_BLOCK]
        g[f"{_WEB2_BLOCK}-out"]["direction"] = "Inbound"
        out = c.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)
        assert out["status"] == "blocked", out
        assert g[_WEB2_BLOCK]["direction"] == "Inbound" and g[f"{_WEB2_BLOCK}-out"]["direction"] == "Outbound"
        assert not m._attacker_flows(WEB2, None)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def _merged_world(monkeypatch, net, rid=WEB2):
    """`rid` blocked on the perimeter, then for itself: one merged entry."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(net)
    assert m.connector.block_suspicious_ip(ATTACKER, rid, scope="subnet")["status"] == "blocked"
    m.connector.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)
    return m


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_merged_blocks_perimeter_gone_is_put_back_or_said(monkeypatch, mode):
    """The perimeter of a merged entry deleted (a `terraform apply` on the subnet's NSG),
    the VM's own rules in place: the verification looked at the VM's rules only — the
    block read whole, its perimeter gone in silence for every other VM of the subnet.
    Now its own pair is checked: put back once, or said — the IP still blocked for this
    VM, by its own rules."""
    import shutil

    m = _merged_world(monkeypatch, _net(subnet_nsg=[]))
    try:
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        for n in (_PERIMETER, f"{_PERIMETER}-out"):
            del rules[n]
        m.reassert(Script(mode, None))
        (card,) = _cards(m)
        if mode == "human_only":
            assert _PERIMETER in card and "the IP stays blocked" in card, card
            assert _PERIMETER not in rules
        else:
            assert ": put back once" in card, card
            assert {_PERIMETER, f"{_PERIMETER}-out"} <= set(rules)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_merged_block_whose_perimeter_cant_be_read_is_never_said_held(monkeypatch):
    """web2's own rule on its NIC's NSG turned into an allow, the subnet's NSG — where the
    perimeter lies — unreadable (403): the perimeter may hold or not. Never read as held
    (« reste bloquée »), nor as gone (« n'est plus bloquée »): unknown, said so."""
    import shutil

    m = _merged_world(monkeypatch, _net(subnet_nsg=[], web_nic={"own": "dedicated"}))
    try:
        own = _NSG.format(rg="rg-app2", name="nsg-web-nic")
        name = next(n for n in m.fake.nsgs[key(own)]["rules"] if n.startswith(_PERIMETER) and not n.endswith("-out"))
        m.fake.nsgs[key(own)]["rules"][name]["access"] = "Allow"
        m.fake.unreadable.add(key(_SUBNET))
        v = m.connector.verify_block_ip(ATTACKER, WEB2)
        assert v["verified"] is not True and v.get("perimeter_unread") == ["web-nic"], v
        m.reassert(Script("human_only", None))
        (card,) = _cards(m)
        assert "whether the IP is still blocked is not known on web-nic" in card, card
        assert "is no longer blocked" not in card and "stays blocked" not in card, card
    finally:
        m.fake.unreadable.discard(key(_SUBNET))
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_merged_block_whose_perimeter_is_bypassed_is_never_said_held(monkeypatch):
    """A customer allow for SSH (100) before every deny of ours on the subnet's NSG: the
    perimeter lets the threat through. The VM's rule turned too: the IP is not blocked on
    22 — never « reste bloquée » because the perimeter is there."""
    from .test_invariants import _TEMPLATES

    _run(monkeypatch, _net(subnet_nsg=[_rule("allow-ssh", 100, _TEMPLATES["allow-ssh"])]),
         ("block_perimeter", WEB2, WEB2, None, False),
         ("block", WEB2, WEB2, None, 22),
         ("tamper_with_our_rule", "access", (key(_SUBNET), _WEB2_BLOCK)),
         ("reassert", "human_only", None))


def test_a_vm_block_never_says_the_ip_unblocked_while_another_vms_perimeter_holds(monkeypatch):
    """Found by the machine on RB1's first fix (seed 1 at 500): web1 blocked on the
    perimeter, web2 for itself only — its entry not merged — and web2's rule turned into an
    allow. The perimeter is one rule for the whole subnet: web2 stays blocked, and its card
    said « l'IP n'est plus bloquée ». Any perimeter block of the IP on a NSG that governs
    the NIC counts, whoever's entry records it."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block_perimeter", WEB1, WEB1, None, False),
         ("block", WEB2, WEB2, None, 22),
         ("tamper_with_our_rule", "access", (key(_SUBNET), _WEB2_BLOCK)),
         ("reassert", "human_only", None))


# ── RB1, review (5.5): a perimeter block covers its subnet only ─────────────────────────

def test_a_perimeter_block_never_says_blocked_with_a_nic_left_open(monkeypatch):
    """The review's sequence: Db--01's second NIC on a subnet of its own, a perimeter block
    of Db--01 — on the primary NIC's subnet. It said `blocked`, db-nic-1 open to the
    attacker; the machine's I3, cut down to that subnet, didn't see it. Now
    `blocked_partial`, db-nic-1 named."""
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[]),
         ("block_perimeter", DB, DB, None, False))


def test_a_promotion_keeps_the_block_of_a_nic_the_perimeter_doesnt_cover(monkeypatch):
    """Db--01 blocked for itself on both its subnets, then promoted to the perimeter: the
    promotion took the block off both NICs — db-nic-1 open, `blocked` said,
    `verify_block_ip` true, no card. A NIC off the perimeter's subnet keeps its own."""
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[]),
         ("block", DB, DB, None, 22),
         ("block_perimeter", DB, DB, None, True),
         ("verify", DB, DB, None))


def test_a_perimeter_block_alone_is_verified_on_every_nic(monkeypatch):
    """A perimeter block alone was verified on its rule pair only: true, db-nic-1 open.
    Now its verification reads the VM's NICs it doesn't cover — false, and the
    reassertion's card names it: never covered, not gone (second review: « a disparu
    d'Azure — l'IP n'est plus bloquée sur db-nic-1 », and the perimeter written again for
    nothing) — said once, nothing written, in either mode."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        c = m.connector
        c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is False and v["uncovered_nics"] == ["db-nic-1"], v
        writes = len(m.fake.journal)
        m.reassert(Script("non_disruptive", None))
        (card,) = _cards(m)
        assert "does not cover db-nic-1" in card and "scope vm" in card and "gone from" not in card, card
        assert not [e for e in m.fake.journal[writes:] if e["op"].endswith((".write", ".delete"))]
        m.reassert(Script("non_disruptive", None))
        assert len(_cards(m)) == 1 and not [e for e in m.fake.journal[writes:] if e["op"].endswith(".write")]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_perimeter_block_whose_nics_cant_be_read_takes_no_block_off(monkeypatch):
    """The VM's NICs unreadable while it is promoted: what the perimeter covers is unknown
    — no NIC's own block is taken off, and `blocked` is not said."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"

        def unreadable(*a, **k):
            raise RuntimeError("(TooManyRequests) networkInterfaces")
        monkeypatch.setattr(c, "_off_perimeter", unreadable)
        out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet", replace=True)
        assert out["status"] == "blocked_partial" and out.get("nics_unread"), out
        entry = next(e for e in actions._load_block_entries(DB) if e["ip"] == ATTACKER)
        assert len(entry["placements"]) == 2, entry
        assert {_DB0_BLOCK, _DB1_BLOCK} <= set(m.fake.nsgs[key(_SUBNET)]["rules"]) | set(
            m.fake.nsgs[key(_DATA)]["rules"])
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("unread", [True, False])
def test_a_perimeter_block_keeps_an_unread_nic_off_its_subnet_uncovered(monkeypatch, unread):
    """I3P's review (probe P4): Db--01 blocked for itself, db-nic-0 behind an `allow-ssh` of
    its subnet's NSG (bypassed), db-nic-1 on a subnet of its own whose NSG can't be read. The
    perimeter block kept as uncovered only the NICs the verification said open — a bypass now
    says where each NIC stands, db-nic-1 (unread) in none of them: `blocked`, db-nic-1 dropped.
    A NIC leaves the lists only on a proof that it holds: read, db-nic-1's own block holding,
    it leaves (`blocked_nics`). Unread, it is said unread (`nics_unread`), never covered (I3P)
    and never « the IP still reaches it » (`uncovered_nics`): nothing of it was read (I3Q, #771)."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[_rule("allow-ssh", 100, dict(
            access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
            destination_port_range="22"))], data_subnet=[]))
        c = m.connector
        c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)
        if unread:
            m.fake.unreadable.add(key(_DATA))
        v = c.verify_block_ip(ATTACKER, DB)
        assert (v.get("nics_unknown") == ["db-nic-1"]) is unread, v
        assert ("db-nic-1" in (v.get("blocked_nics") or [])) is not unread, v
        out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet", threat_port=22)
        if unread:
            assert out["status"] == "blocked_partial" and "uncovered_nics" not in out, out
            assert out["nics_unread"] == "db-nic-1 (règles illisibles)", out
            assert "still reaches" not in out["note"] and "db-nic-1" in out["note"], out
        else:
            assert "uncovered_nics" not in out and "nics_unread" not in out and out["status"] == "blocked", out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_write_that_failed_is_never_said_put_back(monkeypatch):
    """The review's second case: a merged entry on web2, its own rule turned into an
    allow, the subnet's NSG unreadable (403). Putting back the perimeter fails, the VM's
    rule is written; the verification read the perimeter's unknown pair as nothing to
    say — « reposé une fois », the error swallowed. Now the pair unread is unknown, and never
    « reposé »: the card says it does not hold. Since RSM3's review, the pair unread is not even
    tried (`_pair_not_home`): where it lies can't be read, and a write lands on whatever NSG the
    subnet carries at that moment."""
    import shutil

    m = _merged_world(monkeypatch, _net(subnet_nsg=[], web_nic={"own": "dedicated"}))
    try:
        own = _NSG.format(rg="rg-app2", name="nsg-web-nic")
        name = next(n for n in m.fake.nsgs[key(own)]["rules"] if n.startswith(_PERIMETER) and not n.endswith("-out"))
        m.fake.nsgs[key(own)]["rules"][name]["access"] = "Allow"
        m.fake.unreadable.add(key(_SUBNET))
        m.reassert(Script("non_disruptive", None))
        (card,) = _cards(m)
        assert ": put back once" not in card and "does not hold whole" in card, card
        assert "was not put back, for want of a read" in card, card       # deferred, never spent (RSM3)
        assert m.fake.nsgs[key(own)]["rules"][name]["access"] == "Deny"
        v = m.connector.verify_block_ip(ATTACKER, WEB2)
        assert v["verified"] is None, v
    finally:
        m.fake.unreadable.discard(key(_SUBNET))
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_perimeter_block_reads_the_other_nics_own_block_on_azure(monkeypatch):
    """Found by the machine on the review's fix (seed 777 at 500): Db--01 blocked for
    itself, db-nic-1's rules removed since (a `terraform apply` on its subnet's NSG), then
    a perimeter block. The state still named db-nic-1's block: `blocked` said, db-nic-1
    open. What blocks a NIC off the perimeter's subnet is read on Azure."""
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[]),
         ("block", DB, DB, None, 22),
         ("terraform_apply", key(_DATA)),
         ("block_perimeter", DB, DB, None, False))


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_promotion_is_no_drift_for_the_next_pass(monkeypatch, mode):
    """RB1, second review: Db--01 blocked for itself on its two subnets, then promoted —
    db-nic-0 left to the perimeter, db-nic-1 keeping its own block. The next pass read
    db-nic-0, absent from the placements, as a NIC added since whose rules are gone: « a
    disparu d'Azure en partie (db-nic-0) » in human_only; outside it, the VM's rules written
    again on db-nic-0 — the promotion undone — and `reasserted_at` set, the next real drift
    escalated without being put back. A NIC the entry's perimeter covers is covered by
    design: no card, no write (and the machine's oracle on an untouched block)."""
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[]),
         ("block", DB, DB, None, 22),
         ("block_perimeter", DB, DB, None, True),
         ("reassert", mode, None))


def test_a_promotion_leaves_the_next_pass_silent_and_writes_nothing(monkeypatch):
    """The same, said by the cards and the journal: two passes outside human_only, no card,
    no write, no `reasserted_at`."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
        assert c.block_suspicious_ip(ATTACKER, DB, scope="subnet", replace=True)["status"] == "blocked"
        writes = len(m.fake.journal)
        for _ in range(2):
            m.reassert(Script("non_disruptive", None))
        assert not _cards(m)
        assert not [e for e in m.fake.journal[writes:] if e["op"].endswith((".write", ".delete"))]
        entry = next(e for e in actions._load_block_entries(DB) if e["ip"] == ATTACKER)
        assert not entry.get("reasserted_at") and c.verify_block_ip(ATTACKER, DB)["verified"] is True
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_nic_left_to_a_perimeter_someone_turned_is_open(monkeypatch):
    """A NIC a promotion left to the perimeter is covered by design only while the
    perimeter holds: turned into an allow, it is open — never « reste bloquée »."""
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[]),
         ("block", DB, DB, None, 22),
         ("block_perimeter", DB, DB, None, True),
         ("tamper_with_our_rule", "access", (key(_SUBNET), _PERIMETER)),
         ("reassert", "human_only", None))


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_perimeter_gone_after_its_uncovered_card_is_acknowledged_is_put_back_or_said(monkeypatch, mode):
    """RB1, third review: a perimeter block alone on Db--01 (db-nic-1 on another subnet),
    the pass says it doesn't cover db-nic-1, the operator acknowledges that card, then
    someone deletes the perimeter pair. The card had set `drift_alerted_at`, cleared only on
    a verification that holds — never, for this entry: every later pass stopped there, the
    perimeter (the IP cut off for the whole subnet) neither put back nor said. Its own mark
    now: the disappearance follows the usual way."""
    import shutil

    from glorfindel import escalations

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        assert m.connector.block_suspicious_ip(ATTACKER, DB, scope="subnet")["status"] == "blocked_partial"
        m.reassert(Script(mode, None))
        (card,) = _cards(m)
        assert "does not cover db-nic-1" in card, card
        for e in escalations.pending():
            escalations.resolve(e["id"])                       # the operator acknowledges it
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        for n in (_PERIMETER, f"{_PERIMETER}-out"):
            del rules[n]
        m.reassert(Script(mode, None))
        if mode == "non_disruptive":
            assert {_PERIMETER, f"{_PERIMETER}-out"} <= set(rules), "the perimeter was not put back"
            # Whole again, the episode is over: deleted once more, it is said (put back once).
            m.reassert(Script(mode, None))
            for e in escalations.pending():
                escalations.resolve(e["id"])
            for n in (_PERIMETER, f"{_PERIMETER}-out"):
                del rules[n]
            m.reassert(Script(mode, None))
            (card,) = _cards(m)
            assert "second time" in card, card
        else:
            (card,) = _cards(m)
            assert "gone from" in card and _PERIMETER in card, card
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_an_uncovered_card_is_said_again_when_the_uncovered_nics_change(monkeypatch):
    """Said once per set of NICs: a third NIC of Db--01 on the other subnet — the card says
    the two; the same set, nothing more."""
    import shutil

    from .fake_azure import nic_id

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        m.connector.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        m.reassert(Script("human_only", None))
        assert len(_cards(m)) == 1
        m.reassert(Script("human_only", None))
        assert len(_cards(m)) == 1                              # the same NICs: not said again
        f = m.fake
        extra = nic_id("rg-app1", "db-nic-2")
        f.nics[key(extra)] = {**f.nics[_nic("rg-app1", "db-nic-1")], "id": extra, "ips": ["10.0.0.9"]}
        f.vms[key(DB)]["nics"].append(extra)
        m.design = f.snapshot()                                  # the customer's design, a NIC more
        m.reassert(Script("human_only", None))
        (card,) = _cards(m)
        assert "db-nic-1, db-nic-2" in card, card
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("then", ["perimeter deleted", "nothing", "better"])
def test_a_drift_card_acknowledged_is_said_again_only_when_it_worsens(monkeypatch, then):
    """RB1, fourth review: a merged entry on web2 (one subnet), its own rules turned into
    allows; in human_only the card says the IP stays blocked on web-nic, by the perimeter
    — true. The operator acknowledges it; someone deletes the perimeter pair: the attacker
    reaches web2, and every pass returned on `drift_alerted_at` — silent. The card now
    keeps what it said, and is said again when it worsens (a NIC held turned open, a rule
    more gone); the same, or better, says nothing: one card per disappearance."""
    import shutil

    from glorfindel import escalations

    m = _merged_world(monkeypatch, _net(subnet_nsg=[]))
    try:
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        for n in (_WEB2_BLOCK, f"{_WEB2_BLOCK}-out"):
            rules[n]["access"] = "Allow"
        m.reassert(Script("human_only", None))
        (card,) = _cards(m)
        assert "the IP stays blocked on web-nic" in card, card
        for e in escalations.pending():
            escalations.resolve(e["id"])                       # the operator acknowledges it
        # ... in the machine's journal too (RSM2a, 22/11): its two denies turned read gone by their content
        # now (Q2), the block vanished for L1 — said by the card the operator acknowledged, for its episode.
        m.acked_drift = {WEB2: m._block_rules_now(WEB2)}
        m._acked_at(WEB2)
        if then == "perimeter deleted":
            for n in (_PERIMETER, f"{_PERIMETER}-out"):
                del rules[n]
        elif then == "better":
            rules[_WEB2_BLOCK]["access"] = "Deny"               # one of the two set right by hand
        m.reassert(Script("human_only", None))
        cards = _cards(m)
        if then == "perimeter deleted":
            assert len(cards) == 1 and "is no longer blocked" in cards[0] and _PERIMETER in cards[0], cards
            assert m._attacker_flows(WEB2, None)
        else:
            assert not cards, cards
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_the_machine_finds_a_perimeter_deleted_after_its_card_is_acknowledged(monkeypatch):
    """The same through the machine's rules: L1 holds an acknowledged card for said only
    while the entry's rules — its perimeter pair included — are as they were when it was
    acknowledged."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block_perimeter", WEB2, WEB2, None, False),
         ("block", WEB2, WEB2, None, 22),
         ("tamper_with_our_rule", "access", (key(_SUBNET), _WEB2_BLOCK)),
         ("reassert", "human_only", None),
         ("operator_acknowledges", 0),
         ("terraform_apply", key(_SUBNET)),
         ("reassert", "human_only", None))


_EDGE = _NSG.format(rg="rg-edge", name="nsg-edge")


def test_a_block_written_again_after_an_ip_change_leaves_the_new_owner_of_the_old_address(monkeypatch):
    """I4A (#328), found by RB1's machine (seed 8675 at 500), present on main before it: api
    blocked on its subnet's NSG, its inbound rule turned into an allow by someone, its IP
    changed, a new VM given the old address — the turned rule now lets the attacker reach
    that VM. api blocked again: the block rewrote its rule by name, a deny for api's new
    address — the allow gone, the new VM cut off from flows an operation on api must not
    touch. Now the block leaves that rule as it is, writes its deny under the NIC's second
    name, and says what it left."""
    net = _net()
    net["edge_nsg"] = []
    _run(monkeypatch, net,
         ("block_turned_then_reasserted", API, API, None, "vm", 22,
          (key(_EDGE), "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"), "human_only"),
         ("customer_changes_ip", _nic("rg-edge", "api-nic"), 0, 4),
         ("create_vm", "northeurope", "rg-app1", "api", None, "Linux"),
         ("address_reused", API, API, None, False, 22, False, "rg-new", "x", None, "Linux", False))


@pytest.mark.parametrize("back", ["blocked again", "put back by hand"])
def test_the_same_perimeter_gone_twice_is_said_twice(monkeypatch, back):
    """RB1, fifth review: a perimeter block alone on Db--01 (two subnets) — « ne couvre pas »,
    acknowledged; its pair deleted — « disparu », acknowledged; blocked again by the
    operator, the pair back: the next pass reads it whole but for db-nic-1, the episode is
    over; the same pair deleted a second time must be said again — the same rules gone, so
    no « rule more » tells it worse: only the episode closed does. L1Q (#363): a block
    written again now ends the episode itself; the pair put back by hand (no write of
    Glorfindel's) leaves it to the pass, which reads the « ne couvre pas » case — M1646's."""
    import copy
    import shutil

    from glorfindel import escalations

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        c, rules = m.connector, m.fake.nsgs[key(_SUBNET)]["rules"]
        kept = {}

        def drop():
            for n in (_PERIMETER, f"{_PERIMETER}-out"):
                if n in rules:
                    kept[n] = copy.deepcopy(rules.pop(n))

        def ack():
            for e in escalations.pending():
                escalations.resolve(e["id"])
        c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        m.reassert(Script("human_only", None))
        ack()
        drop()
        m.reassert(Script("human_only", None))
        assert any("gone from" in x for x in _cards(m)), _cards(m)
        ack()
        if back == "blocked again":
            c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        else:
            rules.update(copy.deepcopy(kept))
        m.reassert(Script("human_only", None))
        ack()
        drop()
        m.reassert(Script("human_only", None))
        (card,) = _cards(m)
        assert "gone from" in card, card
        assert m._attacker_flows(WEB1, None)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


_API_BASE = "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
_API_SECOND = "glorfindel-block-192-31-196-7-api-api-nic-b-52b92bd666d22061a692e8a8d952ab5e"
_NEW_API_VM = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"


def _address_taken(monkeypatch, turn=True, reuse=True):
    """api blocked on nsg-edge (no NSG of its own), its inbound rule turned into an allow
    (or not), its IP changed, a new VM api in rg-app1 given the old address (or not)."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    net = _net()
    net["edge_nsg"] = []
    m.build(net)
    assert m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
    rules = m.fake.nsgs[key(_EDGE)]["rules"]
    old = rules[_API_BASE]["destination_address_prefixes"]
    if turn:
        rules[_API_BASE]["access"] = "Allow"
    m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 4))
    if reuse:
        m.create_vm(data=Script("northeurope", "rg-app1", "api", None, "Linux"))
        assert m.fake.nics[_nic("rg-app1", "api-nic-4")]["ips"] == old
    return m, rules, old


def test_a_turned_rule_on_an_address_handed_to_another_vm_is_left_and_said(monkeypatch):
    """I4A: the block written again leaves the turned rule (it lets the attacker reach the
    new VM — an operation on api never changes that VM's flows), writes api's deny under
    the NIC's second name, for api's address only; the reassertion says what was left, on
    one card, once."""
    import shutil

    from glorfindel import escalations

    m, rules, old = _address_taken(monkeypatch)
    try:
        reach = m._attacker_flows(_NEW_API_VM, None)
        assert reach
        out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        assert out["status"] == "blocked", out
        assert rules[_API_BASE]["access"] == "Allow" and rules[_API_BASE]["destination_address_prefixes"] == old
        now = m.fake.nics[_nic("rg-edge", "api-nic")]["ips"]
        for name, side in ((_API_SECOND, "destination"), (f"{_API_SECOND}-out", "source")):
            assert rules[name]["access"] == "Deny" and rules[name][f"{side}_address_prefixes"] == now, rules[name]
        # Our -out deny, on the old address, cut the new VM's way out: taken off, given back.
        assert f"{_API_BASE}-out" not in rules
        assert not m._attacker_flows(API, None)
        assert reach < m._attacker_flows(_NEW_API_VM, None)
        reach = m._attacker_flows(_NEW_API_VM, None)
        (left,) = out["left_rules"]
        assert left["rule"] == _API_BASE and left["to"] == old[0] and left["on"] == "api", left
        assert m.connector.verify_block_ip(ATTACKER, API)["verified"] is True
        for _ in range(2):
            m.reassert(Script("human_only", None))
            cards = [e for e in escalations.pending() if e["escalation_type"] == "rule_left"]
            assert len(cards) == 1, cards
        assert _API_BASE in cards[0]["reason"] and old[0] in cards[0]["reason"], cards[0]["reason"]
        escalations.resolve(cards[0]["id"])                  # acknowledged: not said again
        m.reassert(Script("human_only", None))
        assert not [e for e in escalations.pending() if e["escalation_type"] == "rule_left"]
        # Blocked a third time, the same: nothing more written over the turned rule.
        assert m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
        assert rules[_API_BASE]["access"] == "Allow"
        assert m._attacker_flows(_NEW_API_VM, None) == reach
    finally:
        shutil.rmtree(m.home, ignore_errors=True)       # the rule turned by hand isn't the machine's


def test_a_turned_rule_on_an_address_nobody_has_is_written_again_as_before(monkeypatch):
    """The old address handed to nobody: the turned rule changes no VM's flows — written
    again under its own name, for api's new address (I7S), nothing left, nothing said."""
    import shutil

    m, rules, _ = _address_taken(monkeypatch, reuse=False)
    try:
        out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        assert out["status"] == "blocked" and "left_rules" not in out, out
        now = m.fake.nics[_nic("rg-edge", "api-nic")]["ips"]
        assert rules[_API_BASE]["access"] == "Deny" and rules[_API_BASE]["destination_address_prefixes"] == now
        assert _API_SECOND not in rules
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_our_deny_on_an_address_handed_to_another_vm_is_written_for_the_vm_it_blocks(monkeypatch):
    """Our deny, never turned, left on the old address: it cuts the new VM off. Written
    again by name, for api's address, it gives the new VM back what it cut — as before."""
    m, rules, old = _address_taken(monkeypatch, turn=False)
    try:
        assert not m._attacker_flows(_NEW_API_VM, None)
        out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        assert out["status"] == "blocked" and "left_rules" not in out, out
        assert rules[_API_BASE]["destination_address_prefixes"] != old and _API_SECOND not in rules
        assert m._attacker_flows(_NEW_API_VM, None) and not m._attacker_flows(API, None)
    finally:
        m.teardown()


def test_the_reset_preview_says_what_it_keeps(monkeypatch):
    """`glorfindel reset --from-azure` shows the preview before the confirmation: it said
    « supprimer …/glorfindel-block-…-c272f2 » — the turned allow aimed at the VM given the
    old address —, the operator confirmed, and got `swept_partial … gardée` (I4B, review:
    the guard was skipped in preview). It only reads: the preview says it is kept."""
    import shutil

    m, rules, _ = _address_taken(monkeypatch)
    try:
        journal = len(m.fake.journal)
        out = m.connector.sweep_vm_rules(API, dry_run=True)
        assert len(m.fake.journal) == journal, "a preview wrote"
        assert out["status"] == "dry_run" and not any(_API_BASE == d.rsplit("/", 1)[-1] for d in out["deleted"]), out
        assert any(_API_BASE in f and "gardée" in f for f in out["failed"]), out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("aim", ["any", "range"])
@pytest.mark.parametrize("lift", ["unblock", "reset"])
def test_a_turned_rule_aimed_at_any_or_a_range_stays_at_the_unblock(monkeypatch, aim, lift):
    """I4B: the turned allow the unblock or the reset would take off, aimed at any address
    on the subnet's NSG a new VM sits behind, or at a range (who it takes in is not read,
    A0): it lets the attacker reach that VM — kept, said."""
    import shutil

    m, rules, _ = _address_taken(monkeypatch, reuse=aim == "range")
    try:
        if aim == "any":
            m.create_vm(data=Script("northeurope", "rg-app1", "api", None, "Linux"))
            rules[_API_BASE].pop("destination_address_prefixes")
            rules[_API_BASE]["destination_address_prefix"] = "*"
        else:
            rules[_API_BASE]["destination_address_prefixes"] = ["10.1.0.0/24"]
        reach = m._attacker_flows(_NEW_API_VM, None)
        assert reach
        out = m.connector.unblock_ip(ATTACKER, API) if lift == "unblock" else m.connector.sweep_vm_rules(API)
        assert rules[_API_BASE]["access"] == "Allow" and m._attacker_flows(_NEW_API_VM, None) >= reach
        said = [f for f in out["failed"] if _API_BASE in f and "gardée" in f]
        assert said and ("toutes les cartes" if aim == "any" else "inconnu") in said[0], out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("turned", ["isolation", "another NIC's block"])
def test_any_turned_rule_of_ours_behind_our_deny_keeps_it_at_the_block(monkeypatch, turned):
    """I4B, the lot's fourth point: one guard. api blocked on nsg-edge, its IP changed, a new
    VM at the old address. Behind api's inbound deny on that address waits one of our rules
    someone turned into an allow, aimed at it — not one of api's block rules (all I4A read)
    but its isolation's, or a rule named for another NIC. Blocked again, the deny was
    rewritten for api's new address and the turned rule let the attacker reach the new VM.
    Now every turned rule of ours on an NSG that governs the holder is read (_waits_for):
    the deny stays, said (`left_rules`, kind deny)."""
    import shutil

    m, rules, old = _address_taken(monkeypatch, turn=False)
    try:
        name = ("glorfindel-iso-api-api-nic-52b92bd666d22061a692e8a8d952ab5e" if turned == "isolation"
                else "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc")
        FakeAzure._put_rule(m.fake.nsgs[key(_EDGE)], _rule_record(_rule(name, 300, dict(
            access="Allow", direction="Inbound", source_address_prefix=ATTACKER,
            destination_address_prefixes=list(old), destination_port_range="*"))))
        assert not {f for f in m._attacker_flows(_NEW_API_VM, None) if f[2] == "in"}
        out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        assert out["status"] == "blocked", out
        assert rules[_API_BASE]["access"] == "Deny" and rules[_API_BASE]["destination_address_prefixes"] == old
        assert any(x["rule"] == _API_BASE and x["kind"] == "deny" for x in out["left_rules"]), out
        assert not {f for f in m._attacker_flows(_NEW_API_VM, None) if f[2] == "in"}
        assert not m._attacker_flows(API, None)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_whose_the_old_address_is_unknown_the_turned_rule_is_left(monkeypatch):
    """The NICs unreadable: who holds the old address is unknown — never read as nobody
    (A0): the turned rule is left, and said as unknown. And our -out deny on that address:
    whether a turned rule of ours waits behind it for its holder can't be read either —
    kept too, said (I4B: the guard reads every turned rule; keeping a deny never opens)."""
    import shutil

    from .fake_azure import throttled

    m, rules, _ = _address_taken(monkeypatch)
    try:
        def unreadable():
            raise throttled("nic.list")
        monkeypatch.setattr(m.connector._network.network_interfaces, "list_all", unreadable)
        out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        assert out["status"] == "blocked", out
        assert rules[_API_BASE]["access"] == "Allow"
        left = {x["rule"]: x for x in out["left_rules"]}
        assert set(left) == {_API_BASE, f"{_API_BASE}-out"}, out["left_rules"]
        assert left[_API_BASE]["on"].startswith("inconnu") and left[_API_BASE]["kind"] == "turned", left
        assert left[f"{_API_BASE}-out"]["on"].startswith("inconnu") and left[f"{_API_BASE}-out"]["kind"] == "deny"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("lift", ["verify", "unblock", "unblock after an ip change", "reset"])
def test_a_block_under_its_second_name_is_found_without_its_state(monkeypatch, lift):
    """Under its second name, the block is still the NIC's (same hash): its state lost, the
    verification finds it, the unblock and the reset take it off — the unblock by the
    NIC's mark too, the NIC's IP changed again since (the deny on an address no longer
    its own, L26). The first pair's turned allow, aimed at the VM given the old address,
    stays — said, the outcome partial (I4B: taken off, that VM lost the flows it gave it;
    `unblocked` was said, the test asked for it)."""
    import shutil

    from glorfindel import actions

    m, rules, _ = _address_taken(monkeypatch)
    try:
        m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        if lift == "unblock after an ip change":
            m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 20))
        for f in actions._BLOCK_STATE_DIR.glob("api--*.json"):
            f.unlink()
        if lift == "verify":
            assert m.connector.verify_block_ip(ATTACKER, API)["verified"] is True
            return
        reach = m._attacker_flows(_NEW_API_VM, None)
        out = (m.connector.sweep_vm_rules(API) if lift == "reset"
               else m.connector.unblock_ip(ATTACKER, API))
        assert out["status"] in ("unblock_partial", "swept_partial"), out
        assert any(_API_BASE in f and "gardée" in f for f in out["failed"]), out
        assert rules[_API_BASE]["access"] == "Allow" and m._attacker_flows(_NEW_API_VM, None) >= reach
        assert _API_SECOND not in rules and f"{_API_SECOND}-out" not in rules, sorted(rules)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_turned_rule_widened_to_any_on_a_shared_nsg_is_left(monkeypatch):
    """Turned into an allow and widened to any address by hand, on the subnet's NSG a new VM
    sits behind: it lets the attacker reach that VM. Blocked again, the block leaves it as
    it is — and says the bypass it makes for api: never « blocked » alone."""
    import shutil

    m, rules, _ = _address_taken(monkeypatch, reuse=False)
    try:
        m.create_vm(data=Script("northeurope", "rg-app1", "api", None, "Linux"))
        rules[_API_BASE].pop("destination_address_prefixes")
        rules[_API_BASE]["destination_address_prefix"] = "*"
        reach = m._attacker_flows(_NEW_API_VM, None)
        assert reach
        out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        assert rules[_API_BASE]["access"] == "Allow" and rules[_API_BASE]["destination_address_prefix"] == "*"
        (left,) = out["left_rules"]
        assert left["to"] == "*" and "derrière ce NSG" in left["on"], left
        assert out.get("bypass"), out
        assert m._attacker_flows(_NEW_API_VM, None) >= reach
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_turned_rule_aimed_at_a_range_is_left(monkeypatch):
    """Turned into an allow and aimed at a range by hand: who is in it is unknown — never
    read as nobody (A0): left, said as unknown."""
    import shutil

    m, rules, _ = _address_taken(monkeypatch)
    try:
        rules[_API_BASE]["destination_address_prefixes"] = ["10.1.0.0/24"]
        reach = m._attacker_flows(_NEW_API_VM, None)
        out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        assert rules[_API_BASE]["access"] == "Allow", out
        (left,) = out["left_rules"]
        assert left["to"] == "10.1.0.0/24" and left["on"].startswith("inconnu"), left
        assert m._attacker_flows(_NEW_API_VM, None) >= reach
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_an_isolation_written_again_after_an_ip_change_leaves_the_new_owner_of_the_old_address(monkeypatch):
    """Found at I4A's work, the isolation's side of the same defect (I4B): api isolated by
    rules on nsg-edge, its inbound isolation rule turned into an allow by someone, its IP
    changed, a new VM given the old address, api isolated again — the isolation, written
    again by name for api's new address, took the allow off and cut the new VM off (I4).
    Now the rewrite reads its rules first (_plan_isolation): the turned allow stays, said
    (`left_rules`), the isolation is written under the NIC's second name."""
    net = _net()
    net["edge_nsg"] = []
    _run(monkeypatch, net,
         ("isolate", API, API, None),
         ("tamper_with_our_rule", "access", (key(_EDGE), "glorfindel-iso-api-api-nic-52b92bd666d22061a692e8a8d952ab5e")),
         ("customer_changes_ip", _nic("rg-edge", "api-nic"), 0, 4),
         ("create_vm", "northeurope", "rg-app1", "api", None, "Linux"),
         ("isolate", API, API, None))


_API_ISO = "glorfindel-iso-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
_API_ISO_SECOND = "glorfindel-iso-api-api-nic-b-52b92bd666d22061a692e8a8d952ab5e"


@pytest.mark.parametrize("state", ["kept", "lost"])
def test_an_isolation_written_again_leaves_the_turned_rule_said_under_its_second_name(monkeypatch, state):
    """I4B, what the sequence above holds, said: the turned allow on the old address stays
    as it is, named in `left_rules` and the note; api's isolation is written under the
    NIC's second name, for its new address; the first pair's -out deny on the old address
    (the new VM's way out cut off) goes. The release keeps the turned allow and says it
    (`release_partial`); once the operator puts it back, the release takes it off — its
    state kept (the placements, _held_by_turned) or lost (the sweep of the NIC's NSGs)."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    net = _net()
    net["edge_nsg"] = []
    try:
        m.build(net)
        assert m.connector.isolate_vm(API)["status"] == "isolated"
        rules = m.fake.nsgs[key(_EDGE)]["rules"]
        old = rules[_API_ISO]["destination_address_prefixes"]
        rules[_API_ISO]["access"] = "Allow"
        m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 4))
        m.create_vm(data=Script("northeurope", "rg-app1", "api", None, "Linux"))
        reach = m._open(_NEW_API_VM)
        out = m.connector.isolate_vm(API)
        assert out["status"] == "isolated", out
        assert rules[_API_ISO]["access"] == "Allow" and rules[_API_ISO]["destination_address_prefixes"] == old
        (left,) = out["left_rules"]
        assert left["rule"] == _API_ISO and "gardée" in left["why"] and old[0] in left["why"], left
        assert _API_ISO in out["left_note"]
        now = m.fake.nics[_nic("rg-edge", "api-nic")]["ips"]
        assert rules[_API_ISO_SECOND]["access"] == "Deny" and rules[_API_ISO_SECOND]["destination_address_prefixes"] == now
        assert rules[f"{_API_ISO_SECOND}-out"]["source_address_prefixes"] == now
        assert f"{_API_ISO}-out" not in rules
        assert m._open(_NEW_API_VM) >= reach and not m._attacker_flows(API, None)
        assert m.connector.verify_isolation(API)["verified"] is True
        if state == "lost":
            m._lose_state(API)
        rel = m.connector.release_isolation(API)
        assert rel["status"] == "release_partial" and any(_API_ISO in f and "gardée" in f for f in rel["failed"]), rel
        assert _API_ISO_SECOND not in rules and m._open(_NEW_API_VM) >= reach
        rules[_API_ISO]["access"] = "Deny"                       # the operator, from what was said
        assert m.connector.release_isolation(API)["status"] == "released"
        assert not [n for n in rules if n.startswith("glorfindel-iso-api-")]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_reassertion_says_what_the_isolation_left(monkeypatch):
    """I4B: the isolation under the second name disappears (someone deletes it); the
    reassertion puts it back — and its card names the turned allow it left as it was, as
    the outcome of the isolation did."""
    import shutil

    from glorfindel import escalations

    invariant_env(monkeypatch)
    m = IsolationMachine()
    net = _net()
    net["edge_nsg"] = []
    try:
        m.build(net)
        assert m.connector.isolate_vm(API)["status"] == "isolated"
        rules = m.fake.nsgs[key(_EDGE)]["rules"]
        rules[_API_ISO]["access"] = "Allow"
        m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 4))
        m.create_vm(data=Script("northeurope", "rg-app1", "api", None, "Linux"))
        assert m.connector.isolate_vm(API)["left_rules"]
        for n in (_API_ISO_SECOND, f"{_API_ISO_SECOND}-out"):
            del rules[n]
        m.reassert(Script("non_disruptive", None))
        assert _API_ISO_SECOND in rules
        said = [e["reason"] for e in escalations.pending() if e.get("action") == "isolate_vm"]
        assert any(": put back once" in r and _API_ISO in r and "gardée" in r for r in said), said
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


_NSG_WEB2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Network/networkSecurityGroups/nsg-web-nic"
_BATCH_APP2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/batch"


_TURNED_TO = {"exact": None, "range": ["10.0.0.0/16"], "tag": ["VirtualNetwork"]}


def _turned_behind_world(monkeypatch, target="exact"):
    """web2 blocked on its own NSG (allow-ssh after our deny), its rule on the subnet's NSG
    too — an earlier placement there — turned into an allow, aimed at web2's address, a
    range holding it or a tag (`target`); web2's IP changed, batch created on web2's NSG,
    given the old address: our deny there cuts it off, the turned allow on the subnet's
    NSG waits behind it."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    ssh = _rule("allow-ssh", 1000, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                        destination_address_prefix="*", destination_port_range="22"))
    m.build(_net(subnet_nsg=[], web_nic={"own": "dedicated", "rules": [ssh]}))
    assert m.connector.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)["status"] == "blocked"
    own = m.fake.nsgs[key(_NSG_WEB2)]["rules"]
    old = own[_WEB2_BLOCK]["destination_address_prefixes"]
    FakeAzure._put_rule(m.fake.nsgs[key(_SUBNET)], _rule_record(_rule(_WEB2_BLOCK, 300, dict(
        access="Allow", direction="Inbound", source_address_prefix=ATTACKER,
        destination_address_prefixes=_TURNED_TO[target] or list(old), destination_port_range="*"))))
    # The turned rule is the test's own, not one the machine turned: its claims not judged here.
    m._customer_changes_ip(Script(_nic("rg-app2", "web-nic"), 0, 20))
    m.create_vm(data=Script("westeurope", "rg-app2", "batch", _NSG_WEB2, "Linux"))
    assert m.fake.nics[_nic("rg-app2", "batch-nic-4")]["ips"] == old
    return m, own, old


@pytest.mark.parametrize("target", ["exact", "range", "tag"])
@pytest.mark.parametrize("subnet_nsg", ["readable", "unreadable"])
def test_our_deny_a_turned_rule_waits_behind_is_kept_for_the_new_owner(monkeypatch, subnet_nsg, target):
    """I4A, seed 42 at 2 000 (the machine's new rule), present on main: the block written
    again rewrote our deny on web2's NSG for web2's new address — and the turned allow on
    the subnet's NSG let the attacker reach batch on 22: an operation on web2 opened
    another VM. Now that deny stays (its pair under the second name), said; the subnet's
    NSG unreadable, whether an allow waits is unknown — kept too (A0). The turned allow
    aimed at a range holding the address, or at a tag, waits behind it as well (review:
    compared as strings, `10.0.0.0/16` and `VirtualNetwork` opened batch on 22)."""
    import shutil

    from .fake_azure import throttled

    m, own, old = _turned_behind_world(monkeypatch, target)
    try:
        rules = m.connector._network.security_rules
        listing = rules.list

        def partly(rg, name):
            if name == "nsg-subnet" and subnet_nsg == "unreadable":
                raise throttled("rule.list")
            return listing(rg, name)
        rules.list = partly
        try:
            out = m.connector.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)
        finally:
            rules.list = listing
        assert out["status"] == "blocked", out
        assert own[_WEB2_BLOCK]["access"] == "Deny" and own[_WEB2_BLOCK]["destination_address_prefixes"] == old
        # Unknown, the -out deny on the old address is kept as well: keeping one never opens.
        assert len(out["left_rules"]) == (1 if subnet_nsg == "readable" else 2), out["left_rules"]
        left = next(x for x in out["left_rules"] if x["rule"] == _WEB2_BLOCK)
        assert left["kind"] == "deny" and left["on"] == "batch" and left["to"] == old[0], left
        assert not {f for f in m._attacker_flows(_BATCH_APP2, None) if f[2] == "in"}
        assert not m._attacker_flows(WEB2, None)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_failed_take_off_of_the_first_pairs_rule_is_said(monkeypatch):
    """I4A, review: the first pair's -out deny, on the old address — the new VM's now —, to
    take off once the block holds under the second name. Its delete fails: it stays and
    cuts that VM off. `blocked` was said, the failure written where nothing read it; now
    the outcome says it (`drop_failed`, the note), and the card with what the block left."""
    import shutil

    from glorfindel import escalations

    from .fake_azure import throttled

    m, rules, old = _address_taken(monkeypatch)
    try:
        api_rules = m.connector._network.security_rules
        delete = api_rules.begin_delete

        def refused(rg, nsg, name):
            if name.lower() == f"{_API_BASE}-out":
                raise throttled("rule.delete")
            return delete(rg, nsg, name)
        api_rules.begin_delete = refused
        try:
            out = m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        finally:
            api_rules.begin_delete = delete
        assert f"{_API_BASE}-out" in rules
        (failed,) = out["drop_failed"]
        assert failed["rule"] == f"{_API_BASE}-out" and old[0] in failed["to"], failed
        assert "n'a pas pu être retirée" in out["note"], out["note"]
        m.reassert(Script("human_only", None))
        (card,) = [e for e in escalations.pending() if e["escalation_type"] == "rule_left"]
        assert f"{_API_BASE}-out" in card["reason"] and "could not be removed" in card["reason"], card["reason"]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_the_verification_without_state_reads_the_pair_that_blocks_the_nic_now(monkeypatch):
    """I4A, review: two pairs of web2's on its NSG — the first kept on the old address
    (batch's now, a turned rule behind it, unknown), the second for web2's address — and an
    allow before the second for the threat. Its state lost, the verification took the
    first pair present by name: no allow precedes it, verified — while the attacker
    reached web2 (the subnet's NSG lets it through: the turned rule aims at a range). Now
    it reads the pair that blocks the NIC as it is now: bypassed."""
    import shutil

    from glorfindel import actions

    from .fake_azure import throttled

    m, own, old = _turned_behind_world(monkeypatch, "range")
    try:
        rules = m.connector._network.security_rules
        listing = rules.list

        def partly(rg, name):
            if name == "nsg-subnet":
                raise throttled("rule.list")
            return listing(rg, name)
        rules.list = partly
        try:
            assert m.connector.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)["status"] == "blocked"
        finally:
            rules.list = listing
        nic = m.fake.vms[key(WEB2)]["nics"][0]
        second = m.connector._placement_rule_bases(m.connector._block_rule_prefix(ATTACKER), "web", "web-nic", nic)[1]
        first, then = own[_WEB2_BLOCK]["priority"], own[second]["priority"]
        assert first < then - 1, (first, then)
        FakeAzure._put_rule(m.fake.nsgs[key(_NSG_WEB2)], _rule_record(_rule("allow-threat", first + 1, dict(
            access="Allow", direction="Inbound", source_address_prefix=ATTACKER,
            destination_address_prefix="*", destination_port_range="22"))))
        for f in actions._BLOCK_STATE_DIR.glob("web--*.json"):
            f.unlink()
        assert m._attacker_flows(WEB2, 22)
        assert m.connector.verify_block_ip(ATTACKER, WEB2)["verified"] is False
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("reblock", [False, True])
@pytest.mark.parametrize("lift", ["unblock", "reset"])
def test_the_unblock_and_the_reset_leave_the_new_owner_of_the_old_address(monkeypatch, lift, reblock):
    """I4B (#333), found at I4A's review, the machine's seeds 42 and 8675 at 500 once its
    oracle compared the attacker's flows at an unblock and a reset (they were taken out of
    it): the unblock and the reset took off a rule with the NIC's hash whatever it had
    become (_nic_owns) — the turned allow the block left too, aimed at the old address: the
    VM given it lost the flows it gave it. Now asked first (_held_by_turned): it stays,
    said (`unblock_partial`, `swept_partial`, the rule named)."""
    import shutil

    m, rules, _ = _address_taken(monkeypatch)
    try:
        if reblock:
            m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)
        reach = m._attacker_flows(_NEW_API_VM, None)
        assert reach
        out = m.connector.unblock_ip(ATTACKER, API) if lift == "unblock" else m.connector.sweep_vm_rules(API)
        assert m._attacker_flows(_NEW_API_VM, None) >= reach
        assert out["status"] in ("unblock_partial", "swept_partial"), out
        said = [f for f in out["failed"] if _API_BASE in f]
        assert len(said) == 1, out["failed"]
        assert "gardée" in said[0] and "retournée en autorisation" in said[0] and "10.1.0.4" in said[0], said
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── I5Q (#327): an orphan's deny that holds back one of our rules someone turned ──────

_Q_EDGE_NSG = _NSG.format(rg="rg-edge", name="nsg-edge")
_Q_API_NSG = "/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Network/networkSecurityGroups/nsg-api-nic"
_Q_API_BLOCK = "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"     # api's NIC, in the IP's block
_Q_API_ISO = "glorfindel-iso-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
_Q_PERIMETER = "glorfindel-block-192-31-196-7"
_Q_NEW_WEB = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web"


def _edge_net():
    """api on an NSG of its own that lets SSH in from anywhere; its subnet's NSG empty."""
    return {**_net(api_nic={"own": "dedicated", "rules": [_rule("allow-ssh", 101, dict(
        access="Allow", direction="Inbound", source_address_prefix="*",
        destination_address_prefix="*", destination_port_range="22"))]}), "edge_nsg": []}


def test_the_sequence_the_machine_found_on_i5_after_an_address_reused(monkeypatch):
    """Graine 101 at 500 sequences (RB1's fourth review; on `main` too), shrunk from 14
    steps to 4: api blocked, then blocked on its subnet as well — its own rule at 200,
    the perimeter rule at 210 —, its own rule turned into an allow; api isolated by
    rules, deleted, and a new VM given its address and its NSG. The orphan sweep of the
    reassertion took api's isolation off the new VM: the attacker, let through the
    subnet's NSG by the turned rule, reached it on 22 — the perimeter block behind.
    The reassertion inside step 2 runs in human_only: since RB1, in non_disruptive it
    puts the turned rule back as a deny, and the state is never reached (the sequence
    then passed on `main` too — the review of I5Q)."""
    _run(monkeypatch, _edge_net(),
         ("block", API, API, None, 22),
         ("block_turned_then_reasserted", API, API, None, "both", 22, (key(_Q_EDGE_NSG), _Q_API_BLOCK),
          "human_only"),
         ("address_reused", API, API, None, True, False, "rg-new", "web", _Q_API_NSG, "Linux", False),
         ("reassert", "non_disruptive", None))


@pytest.mark.parametrize("turned", [_Q_API_BLOCK, _Q_PERIMETER])
def test_an_orphan_deny_behind_a_turned_rule_stays_said_then_goes(monkeypatch, turned):
    """The deny a deleted VM left, cutting the VM that took its address and NSG, is the
    last thing keeping the attacker out: one of our rules on the subnet's NSG, turned
    into an allow by someone, lets them past the block. The reassertion keeps it and
    says why — the card names the turned rule; never the opening. Once the operator puts
    that rule back, the next pass takes the deny off: the VM is no longer cut off, the
    attacker still out. Whichever rule is turned — the VM's, or the perimeter one (aimed
    at every address of the subnet)."""
    import shutil

    from glorfindel import escalations, reassert

    from .test_invariants import _CURRENT

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_edge_net())
        c, g = m.connector, m.fake.nsgs[key(_Q_EDGE_NSG)]
        first, then = ("vm", "subnet") if turned == _Q_API_BLOCK else ("subnet", "vm")
        for scope in (first, then):
            assert c.block_suspicious_ip(ATTACKER, API, scope=scope, threat_port=22)["status"] == "blocked"
        assert g["rules"][turned]["priority"] == 200, g["rules"][turned]
        g["rules"][turned]["access"] = "Allow"
        assert c.isolate_vm(API)["status"] == "isolated"
        m._delete_vm(API)
        m._create_vm(Script("rg-new", "web", _Q_API_NSG, "Linux"), "northeurope", reuse_nsg=_Q_API_NSG)
        assert _Q_NEW_WEB in m.live and not _reached_in(m, _Q_NEW_WEB)
        _CURRENT.mode = "non_disruptive"
        reassert.reassert_pass(c, None)
        assert not _reached_in(m, _Q_NEW_WEB), "the orphan sweep let the attacker in"
        assert _Q_API_ISO in m.fake.nsgs[key(_Q_API_NSG)]["rules"]
        said = [e for e in escalations.pending() if e.get("action") == "remove_orphan_rule"
                and turned in (e.get("reason") or "")]
        assert said and "retournée en autorisation" in said[0]["reason"], escalations.pending()
        g["rules"][turned]["access"] = "Deny"                     # the operator, from the card
        reassert.reassert_pass(c, None)
        assert not _reached_in(m, _Q_NEW_WEB)
        assert _Q_API_ISO not in m.fake.nsgs[key(_Q_API_NSG)]["rules"]
        assert any(f[2] == "in" and f[4] == 22 for f in m._open(_Q_NEW_WEB)), "the new VM still cut off"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_card_names_the_turned_rule_by_its_whole_name(monkeypatch):
    """Seed 31337 at 500 (I5Q, after its review), as the machine drew it. Two denies of a
    deleted VM kept behind two turned rules (the perimeter's inbound, api's outbound), and
    an older card of another orphan rule of the IP, said in human_only: the perimeter's
    name begins every VM rule of its IP — read as a substring, that card « named » the
    perimeter and was kept, still telling to delete; and the VM's card named only the
    first turned rule. U1 asks a pending card naming each, by its whole name, that
    doesn't say first to delete."""
    _run(monkeypatch, {**_net(api_nic={"rules": [
        _rule("allow-https", 100, dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                                        destination_address_prefix="*", destination_port_range="443")),
        _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                              destination_address_prefix="VirtualNetwork",
                                              destination_port_range="*"))]},
        web_nic={"own": "dedicated"}), "edge_nsg": []},
         ("turned_then_address_reused", API, API, None, 22, "both", 22, (key(_Q_EDGE_NSG), _Q_API_BLOCK),
          "non_disruptive", False, 22, False, "rg-app2", "api", None, "Linux", False, "human_only"),
         ("tamper_with_our_rule", "access", (key(_Q_EDGE_NSG), _Q_PERIMETER)),
         ("time_passes",),
         ("block_turned_then_reasserted", WEB1, WEB1, (1, "before-429"), "both", 22,
          (key(_Q_EDGE_NSG), f"{_Q_API_BLOCK}-out"), "non_disruptive"),
         ("address_reused", "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/api",
          "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/api", None, True,
          False, "rg-new", "web", None, "Linux", True, None, "non_disruptive"))


@pytest.mark.parametrize("state", ["kept", "isolation lost"])
def test_a_deleted_vms_deny_behind_a_turned_rule_stays_with_its_release(monkeypatch, state):
    """The same hole on the other path that takes a deleted VM's denies off: its release
    — found by the machine once `turned_then_address_reused` was added (seed 322 at 500:
    « I4: an operation on …/rg-edge/…/api opened flows of …/rg-app2/…/api »). api blocked
    for itself (200), then on its subnet (210), isolated there by rules (100); its own
    block rule turned into an allow; api deleted, a new VM at its address on the same
    subnet. The release took the isolation off: the attacker reached the new VM through
    the turned rule. The deny stays, said (`release_partial`, the turned rule named);
    once that rule is put back, the next release takes it off. Whether the release reads
    the isolation's placements (`kept`) or looks for its names on every NSG, its state
    lost and the block's naming the NIC (I7S's `_gone_vm_rules`)."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build({**_net(), "edge_nsg": []})
        c, g = m.connector, m.fake.nsgs[key(_Q_EDGE_NSG)]
        for scope in ("vm", "subnet"):
            assert c.block_suspicious_ip(ATTACKER, API, scope=scope, threat_port=22)["status"] == "blocked"
        g["rules"][_Q_API_BLOCK]["access"] = "Allow"
        assert c.isolate_vm(API)["status"] == "isolated"
        if state == "isolation lost":
            m._lose_state(API)
        m._delete_vm(API)
        m._create_vm(Script("rg-app2", "api", None, "Linux"), "northeurope")
        new = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/api"
        assert new in m.live and not _reached_in(m, new)
        out = c.release_isolation(API)
        assert not _reached_in(m, new), "the release of the deleted VM let the attacker in"
        assert out["status"] == "release_partial", out
        assert any(_Q_API_BLOCK in f and "retournée en autorisation" in f for f in out["failed"]), out
        g["rules"][_Q_API_BLOCK]["access"] = "Deny"                 # the operator, from what was said
        out = c.release_isolation(API)
        assert out["status"] == "released", out
        assert not _reached_in(m, new)
        assert not [n for n in g["rules"] if n.startswith(_Q_API_ISO)]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("listing", ["read", "refused", "refused, address moved"])
def test_a_live_vms_release_is_not_held_by_its_own_turned_rule(monkeypatch, listing):
    """The guard is for another VM at the address: api, alive, its own block rule turned
    into an allow, is released as usual — what that rule lets through is someone's doing
    on api's own address (I1 judges it so), not an opening of another VM. The NSGs'
    listing refused: its NIC is read, alive — released too (the review of I5Q); unless the
    NIC no longer holds every address the rule denies (its second review): another VM may
    hold it now — kept, `release_partial`."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build({**_net(), "edge_nsg": []})
        c, g = m.connector, m.fake.nsgs[key(_Q_EDGE_NSG)]
        for scope in ("vm", "subnet"):
            assert c.block_suspicious_ip(ATTACKER, API, scope=scope, threat_port=22)["status"] == "blocked"
        g["rules"][_Q_API_BLOCK]["access"] = "Allow"
        assert c.isolate_vm(API)["status"] == "isolated"
        if listing.startswith("refused"):                     # the guard's listing, once
            real, calls = m.fake.network.network_security_groups.list_all, []

            def refused(*a, **k):
                calls.append(1)
                if len(calls) == 1:
                    raise RuntimeError("(AuthorizationFailed) no list")
                return real(*a, **k)
            monkeypatch.setattr(m.fake.network.network_security_groups, "list_all", refused)
        if listing.endswith("moved"):
            m.fake.nics[_nic("rg-edge", "api-nic")]["ips"] = ["10.1.0.40"]
            out = c.release_isolation(API)
            assert out["status"] == "release_partial" and any("gardée" in f for f in out["failed"]), out
            assert [n for n in g["rules"] if n.startswith(_Q_API_ISO)]
            return
        assert c.release_isolation(API)["status"] == "released"
        assert not [n for n in g["rules"] if n.startswith(_Q_API_ISO)]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── Found on the way (I5Q), outside its cause: L2, frozen for a lot of its own ──────────

_L2_NET = {'subnet_nsg': [_rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*'))], 'edge_nsg': None, 'tier_rules': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))], 'nics': {'web-nic': {'own': None, 'rules': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))], 'policy': False}, 'db-nic-0': {'own': None, 'rules': [_rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*'))], 'policy': False}, 'db-nic-1': {'own': 'dedicated', 'rules': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*'))], 'policy': False}, 'api-nic': {'own': None, 'rules': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22'))], 'policy': False}}, 'windows': None, 'config': {'quarantine': False, 'readable': True, 'forensic': [], 'rg': ''}, 'legacy': None, 'data_subnet': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))]}
_L2_STEPS = [
    ('block_then_isolate', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, 22, None, True, False),
    ('config_changes', {'quarantine': False, 'rg': 'rg-sec', 'readable': True, 'forensic': []}, False),
    ('delete_vm', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web'),
    ('block', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22),
    ('block_turned_then_reasserted', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 'both', 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29'), 'non_disruptive'),
    ('address_reused', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, True, False, 'rg-new', 'web', None, 'Linux', False),
    ('reassert', 'non_disruptive', None),
    ('bare_with_an_unknown_original', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', None, '/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networkinterfaces/api-nic', 'isolate+release', None),
    ('address_reused', '/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web', ('nic.get', 'always-429'), True, True, 'rg-app1', 'api', None, 'Linux', False),
    ('quarantine_altered_then_reasserted', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api', None, False, True, '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 'human_only', 'role removed', '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 1, 'human_only'),
    ('config_changes', {'quarantine': True, 'forensic': ['10.9.9.9'], 'readable': True, 'rg': ''}, True),
    ('reassert', 'human_only', (14, 'before-429')),
    ('config_changes', {'quarantine': False, 'rg': '', 'readable': True, 'forensic': []}, False),
    ('block_turned_then_reasserted', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', None, 'both', 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29-out'), 'non_disruptive'),
]


def test_an_altered_quarantine_stays_said_when_its_change_comes_back(monkeypatch):
    """Graine 101 at 500 sequences, after RB1 (I5Q's run), shrunk to 14 steps — written
    with the rules of the machine as `main` has them: it failed there too, glorfindel/ of
    171a242 and b83cb92 (« L2: the quarantine NSG …/nsg-glorfindel-quarantine-westeurope
    was altered, holds […/api-nic-5] »). The configuration is readable at every step.
    Cause (reassert_quarantine._report_altered_quarantines): step 9 strips the NSG, a card
    says change A; step 11 adds a forensic access, change B — card A closed, card B
    written, but the write of quarantine_alerts.json fails (the 14th write, a full disk):
    the file keeps A; step 12 takes the access off, the diff comes back to A; step 13's
    pass closes card B and read A in the file as « said, or acknowledged » — no card, the
    NSG still stripped. Now only the operator's word silences a change: the latest card of
    the NSG is A's, closed without Glorfindel's note (L2Q, #331)."""
    _run(monkeypatch, _L2_NET, *_L2_STEPS)


_Q_APP1 = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope"


@pytest.mark.parametrize("readable", [True, False], ids=["access_taken_off", "config_unreadable"])
def test_a_quarantine_change_brought_back_after_a_full_disk_is_said(monkeypatch, readable):
    """The machine's own rule for it (`quarantine_change_comes_back`, L2Q): web isolated in
    our quarantine, its state lost, the NSG stripped — said (A). A forensic access added:
    change B, the disk full from the pass's third write of the local state (A's card closed,
    B's written, quarantine_alerts.json not). The access taken off, or the configuration
    unreadable and hiding it: the diff is A's again — said again."""
    _run(monkeypatch, _net(quarantine=True),
         ("quarantine_change_comes_back", WEB1, WEB1, None, True, True, _Q_APP1, "human_only", "no",
          "human_only", (3, "from-full"), readable, "human_only"))


# ── L2C (#343): the other cards of the reassertion, after a full disk ──────────────────

_NSG_WEB = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-web-nic"


@pytest.mark.parametrize("isolation, rule", [(False, "allow-https"), (True, "deny-lateral-in")],
                         ids=["block", "isolation"])
def test_a_bypass_brought_back_after_a_full_disk_is_said(monkeypatch, isolation, rule):
    """The machine's own rule (`said_then_back_after_a_full_disk`, L2C): web blocked (port
    22), or isolated by rules, on its own NSG — our deny at 101, behind a rule of the
    customer's at 100 —; that rule widened into an allow of all: bypassed, said (A). Put
    back as it was during a pass where the disk fills up from its second write of the
    local state: our deny holds again, A's card closed (Glorfindel's note), its mark not
    taken off. Widened again: A, read « said » from the mark — no card, before L2C.
    (Back to another allow instead — a mark kept on A, B's card pending —: the stale card
    stays until L2C, tests/unit/test_reassert.py; this oracle takes any card on the VM.)"""
    tpl = (dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                destination_address_prefix="*", destination_port_range="443") if rule == "allow-https" else
           dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                destination_address_prefix="*", destination_port_range="*"))
    _run(monkeypatch, _net(web_nic={"own": "dedicated", "rules": [_rule(rule, 100, tpl)]}),
         ("said_then_back_after_a_full_disk", "bypass", WEB1, WEB1, None, isolation, *([] if isolation else [22]),
          (101, _NSG_WEB), rule, "human_only", "human_only", (2, "from-full"), "human_only"))


@pytest.mark.parametrize("another, n", [(False, 2), (True, 3)], ids=["reads_again", "another_file_too"])
def test_an_unreadable_state_brought_back_after_a_full_disk_is_said(monkeypatch, another, n):
    """The same rule for a local state file (SEC4b): one unreadable, said (A); it reads
    again — or a second one turns unreadable too (B) — during a pass where the disk fills
    up: A's card closed, state_alerts.json not written (it keeps A). The first set again:
    read « said » from the record, no card, before L2C. Found by the machine alone on
    `main` at 500 sequences, seeds 101, 202, 322, 42, 777 and 1."""
    _run(monkeypatch, _net(),
         ("said_then_back_after_a_full_disk", "unreadable state", "human_only", another, "human_only", (n, "from-full"),
          "human_only"))


@pytest.mark.parametrize("isolation", [True, False], ids=["isolation", "block"])
def test_a_disappearance_after_one_acknowledged_and_held_again_is_said_by_the_machine(monkeypatch, isolation):
    """The same rule, its branch for the review of L2C: web isolated by rules on its own
    NSG, or blocked there; our rules taken off — said; the operator acknowledges it; the
    rules put back during a pass where the disk is full from its first write of the local
    state (the drift mark not taken off); taken off again. Before the review's fix: read
    « already said » from the mark — no card, the VM open again."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}),
         ("said_then_back_after_a_full_disk", "gone", WEB1, WEB1, None, isolation, *([] if isolation else [22]),
          (1, "from-full")))


_S101_SSH = dict(access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
                 destination_port_range="22")
_S101_DENY = dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                  destination_address_prefix="*", destination_port_range="*")
_S101_NET = {
    "subnet_nsg": None,
    "edge_nsg": [_rule("allow-ssh", 100, _S101_SSH), _rule("deny-lateral-in", 130, _S101_DENY),
                 _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                                      destination_address_prefix="VirtualNetwork",
                                                      destination_port_range="*"))],
    "tier_rules": [],
    "nics": {"web-nic": {"own": "tier", "rules": [], "policy": True},
             "db-nic-0": {"own": "dedicated", "rules": [], "policy": False},
             "db-nic-1": {"own": None, "rules": [], "policy": False},
             "api-nic": {"own": "dedicated", "policy": False,
                         "rules": [_rule("allow-ssh", 100, _S101_SSH), _rule("deny-lateral-in", 130, _S101_DENY)]}},
    "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
    "legacy": ("api-nic", False), "data_subnet": None}
_S101_NSG = "/subscriptions/s/resourcegroups/{}/providers/microsoft.network/networksecuritygroups/{}"
_S101_API2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/api"


def test_a_block_put_back_on_a_new_vm_stays_said_after_an_acknowledgement(monkeypatch):
    """Seed 101 at 500 sequences on L2C's final code, shrunk: none of L2C's steps nor its
    fault, and it fails as well with glorfindel/ of origin/main (ba657a0) — « L1: the block
    on …/rg-app2/…/api vanished from Azure; the reassertion neither put it back nor said
    so ». An old isolation's VM gone, a new `api` given its NSG, blocked on its subnet and
    for itself, one of its block denies turned into an allow and reasserted; the operator
    acknowledges a card, `terraform apply` on the subnet's NSG, an IP changed, then web of
    rg-app2 blocked the same way. Cause (established by L2C's review): a merged block
    (perimeter and VM) whose VM rules stand but a customer's allow passes —
    `verify_block.py` puts the perimeter's absence in `held_missing`, then returns
    `_block_bypassed`, which drops it: the pass sees « bypassed », never « gone »; and the
    perimeter's deletion after the acknowledgement is not said again (`_worse` never
    reached). Nothing opens. Frozen in xfail by L2C; passes since I4C (#344, 91dae76)."""
    _run(monkeypatch, _S101_NET,
         ("address_reused", WEB1, WEB1, None, False, 22, False, "rg-app1", "api", None, "Linux", True, None,
          "human_only"),
         ("time_passes",), ("time_passes",),
         ("access_changes", False),
         ("terraform_apply", _S101_NSG.format("rg-app1", "nsg-db-nic-0")),
         ("an_old_isolations_vm_goes_away", (_S101_NSG.format("rg-edge", "nsg-api-nic"), API), False, False,
          "rg-app2", "api", "Linux", True, _S101_API2),
         ("block_turned_then_reasserted", _S101_API2, _S101_API2, None, "both", 22,
          (_S101_NSG.format("rg-edge", "nsg-api-nic"), "glorfindel-block-192-31-196-7-api-api-nic-5-2c69fa11fac618ccb8fe5ac40a4e53ae"),
          "non_disruptive"),
         *[("time_passes",)] * 8,
         ("operator_acknowledges", 0),
         ("time_passes",),
         ("terraform_apply", _S101_NSG.format("rg-edge", "nsg-edge")),
         ("customer_changes_ip", "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/"
                                 "networkinterfaces/api-nic-4", 0, 4),
         ("time_passes",),
         ("block_turned_then_reasserted", WEB2, WEB2, None, "both", 22,
          (_S101_NSG.format("rg-net", "nsg-tier"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
          "non_disruptive"))


_S42_SSH = dict(access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
                destination_port_range="22")
_S42_NET = {
    "subnet_nsg": [], "edge_nsg": None,
    "tier_rules": [_rule("allow-ssh", 100, _S42_SSH),
                   _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound",
                                                        source_address_prefix="*",
                                                        destination_address_prefix="VirtualNetwork",
                                                        destination_port_range="*"))],
    "nics": {"web-nic": {"own": None, "rules": [], "policy": False},
             "db-nic-0": {"own": "dedicated", "rules": [], "policy": False},
             "db-nic-1": {"own": "tier", "policy": False, "rules": [
                 _rule("allow-ssh", 100, _S42_SSH),
                 _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound",
                                                    source_address_prefix="VirtualNetwork",
                                                    destination_address_prefix="*", destination_port_range="*"))]},
             "api-nic": {"own": "dedicated", "rules": [], "policy": False}},
    "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
    "legacy": None, "data_subnet": None}


def test_a_merged_block_whose_perimeter_terraform_removed_is_said(monkeypatch):
    """Seed 42 at 2 000 sequences on L2C's final code, shrunk — then its last step, L2C's
    rule, replaced by a plain pass: it fails the same, and with glorfindel/ of origin/main
    (ba657a0). Db--01 blocked on its subnet, then blocked and isolated under a throttled
    subnet read (always 429); `terraform apply` on the subnet's NSG takes our perimeter
    rules off, someone detaches the quarantine, time passes: « L1: the block on
    …/Db--01 vanished from Azure; the reassertion neither put it back nor said so ».
    Cause (established by L2C's review): the merged block's VM rules stand but a customer's
    allow passes them — `verify_block.py` puts the perimeter's absence in `held_missing`,
    then returns `_block_bypassed`, which drops it: the pass sees « bypassed », never
    « gone ». Nothing opens. Frozen in xfail by L2C; passes since I4C (#344, 91dae76)."""
    _run(monkeypatch, _S42_NET,
         ("race", WEB1, ("release", "reassert"), 0),
         ("block_perimeter", DB, DB, None, False),
         ("access_changes", False),
         ("block_then_isolate", DB, DB, ("subnet.get", "always-429"), 22, None, False, False),
         ("terraform_apply", _S101_NSG.format("rg-net", "nsg-subnet")),
         ("someone_detaches_the_quarantine", None),
         ("time_passes",), ("time_passes",), ("time_passes",),
         ("reassert", "human_only", None))


def _s1618(name, priority, access, port, source="*", direction="Inbound", destination="*"):
    return _rule(name, priority, dict(access=access, direction=direction, source_address_prefix=source,
                                      destination_address_prefix=destination, destination_port_range=port))


_S1618_SSH = _s1618("allow-ssh", 100, "Allow", "22")
_S1618_OUT = _s1618("allow-lateral-out", 100, "Allow", "*", direction="Outbound", destination="VirtualNetwork")
_S1618_DENY = _s1618("deny-lateral-in", 130, "Deny", "*", source="VirtualNetwork")
_S1618_NET = {
    "subnet_nsg": [_s1618("allow-ssh", 101, "Allow", "22"), _S1618_DENY],
    "edge_nsg": [_S1618_SSH], "tier_rules": [_S1618_SSH],
    "nics": {"web-nic": {"own": None, "rules": [], "policy": True},
             "db-nic-0": {"own": "tier", "policy": False,
                          "rules": [_s1618("allow-https", 100, "Allow", "443", source="Internet"), _S1618_OUT]},
             "db-nic-1": {"own": None, "rules": [_S1618_SSH], "policy": True},
             "api-nic": {"own": None, "rules": [_S1618_SSH, _S1618_OUT, _S1618_DENY], "policy": False}},
    "windows": None, "config": {"quarantine": True, "readable": True, "forensic": [], "rg": ""},
    "legacy": None, "data_subnet": None}
_RG_NEW_WEB = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web"
_S1618_TURN = ("address_reused_under_a_turned_rule", DB, DB.lower(), None, None,
               (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07-out"),
               "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-1",
               0, 20, "rg-new", "api", None, "Linux")


def test_a_quarantine_put_back_never_opens_a_vm_given_a_turned_rules_address(monkeypatch):
    """Seed 1618 at 2 000 sequences (L2C's review), shrunk by hand to three steps of rules
    `main` has: Db--01 isolated twice at once (the other VM's turn interleaved);
    `address_reused_under_a_turned_rule` on Db--01 (db-nic-1's address changed, rg-new/api
    created); our quarantine NSG stripped, the state lost, the reassertion outside
    human_only — « I5: the reassertion opened flows of …/Db--01 »: db-nic-1, inbound, port
    22, from 10.9.9.9, 203.0.113.7 and 192.31.196.7. Frozen in xfail by L2C.

    Cause (I4D, #356): neither the quarantine nor the lost state — db-nic-1's address
    changed, its isolation is missing for it and the pass writes it again (isolate_vm).
    Its first pair holds back a turned rule aimed at rg-new/api (the -out deny, I4B): the
    isolation goes under the second name, at the first free number, 102 — after
    `allow-ssh` at 101 — and the first pair's inbound deny at 100, aimed at no other VM's
    turned rule, was taken off: what it denied on 22, `allow-ssh` let through. It stays now,
    said (`_allows_passed_by_its_replacement`)."""
    _run(monkeypatch, _S1618_NET,
         ("concurrently", DB, "isolate", 2, "isolate", "human_only", 8644),
         _S1618_TURN,
         ("quarantine_altered_then_reasserted", _RG_NEW_WEB, _RG_NEW_WEB, (7, "before-crash"), True, True,
          _S101_NSG.format("rg-app1", "nsg-glorfindel-quarantine-westeurope"), "non_disruptive", "no"))


# ── I4D (#356): a deny of the other pair never taken off past an allow ─────────────────────

_DB1_ISO = "glorfindel-iso-db--01-db-nic-1-1226071a55648029598364adf7c4dd07"
_DB1_ISO_SECOND = "glorfindel-iso-db--01-db-nic-1-b-1226071a55648029598364adf7c4dd07"
_DB1_BLOCK = "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07"
_DB1_BLOCK_SECOND = "glorfindel-block-192-31-196-7-db--01-b-1226071a55648029598364adf7c4dd07"
_NEW_API = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/api"


@pytest.mark.parametrize("then", ["isolate", "reassert"])
def test_an_isolation_written_again_never_moves_its_deny_past_an_allow(monkeypatch, then):
    """Seed 1618, its three steps: Db--01 isolated (db-nic-1 by rules on the subnet's NSG,
    at 100, before `allow-ssh` at 101), blocked, a block rule turned, db-nic-1's address
    given to rg-new/api; then isolated again — by the operator, or by the reassertion.
    Red on `main` (d380df5): « I5: isolate_vm opened flows of …/Db--01 » (the machine's
    isolation looked at nothing once bypassed) and « I5: the reassertion opened flows »."""
    _run(monkeypatch, _S1618_NET,
         ("isolate", DB, DB, None),
         _S1618_TURN,
         ("isolate", DB, DB, None) if then == "isolate" else ("reassert", "non_disruptive", None))


def _db1_moved(monkeypatch, net, block_first: bool):
    """Db--01 blocked (and isolated before, when `block_first` is False), db-nic-1's block
    -out turned into an allow by someone, db-nic-1's first address changed and given to a
    new VM, rg-new/api — the turned allow now opens it."""
    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(net)
    if not block_first:
        assert m.connector.isolate_vm(DB)["status"] == "isolated"
    m.connector.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=None)
    rules = m.fake.nsgs[key(_S101_NSG.format("rg-net", "nsg-subnet"))]["rules"]
    rules[f"{_DB1_BLOCK}-out"]["access"] = "Allow"
    m._customer_changes_ip(Script(_nic("rg-app1", "db-nic-1"), 0, 20))
    m._create_vm(Script("rg-new", "api", None, "Linux"), "westeurope")
    assert key(_NEW_API) in m.fake.vms and actions._load_block_entries(DB)
    return m, rules


def test_an_isolation_written_again_keeps_the_deny_before_an_allow_and_says_it(monkeypatch):
    """I4D, what the sequence above holds, said: the first pair's inbound deny at 100 stays,
    named in `left_rules` with the allow it precedes; the isolation under the second name
    at 102, after `allow-ssh`, is said bypassed — it is, for the NIC's new address. Nothing
    of Db--01 opened. The release takes both off: lifting, it may open."""
    import shutil

    m, rules = _db1_moved(monkeypatch, _S1618_NET, block_first=False)
    try:
        before = m._open(DB)
        out = m.connector.isolate_vm(DB)
        assert out["status"] == "isolated" and out.get("bypass"), out
        assert rules[_DB1_ISO]["access"] == "Deny" and rules[_DB1_ISO]["priority"] == 100, rules[_DB1_ISO]
        assert rules[_DB1_ISO_SECOND]["priority"] == 102
        kept = [x for x in out["left_rules"] if x["rule"] == _DB1_ISO]
        assert len(kept) == 1 and "allow-ssh" in kept[0]["why"] and "ouvrirait db-nic-1" in kept[0]["why"], kept
        # I4D's review: the other VM it cuts off, said — .7 is now rg-new/api's.
        assert "il couvre aussi 10.0.0.7, à api, qu'il coupe" in kept[0]["why"], kept
        assert f"{_DB1_ISO}," in out["left_note"] and "102" in out["left_note"]
        assert m._open(DB) <= before
        assert m.connector.verify_isolation(DB)["verified"] is not True
        again = m.connector.isolate_vm(DB)                      # stable: kept again, nothing moves
        assert any(x["rule"] == _DB1_ISO for x in again["left_rules"]) and m._open(DB) <= before
        m.connector.release_isolation(DB)
        assert _DB1_ISO not in rules and _DB1_ISO_SECOND not in rules
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_reassertion_says_the_deny_it_kept_before_an_allow(monkeypatch):
    """I4D: the same, written again by the reassertion — its card says the deny kept. And, the
    isolation under the second name bypassed (`bypass`, as above), never « reposée une fois » nor
    « Glorfindel alertera » (RW2, #555: Azure's side of the hole — the write read as it answered) — put
    back once all the same (`reasserted_at`), its card marked said."""
    import shutil

    from glorfindel import actions, escalations

    m, rules = _db1_moved(monkeypatch, _S1618_NET, block_first=False)
    try:
        m.reassert(Script("non_disruptive", None))
        assert rules[_DB1_ISO]["priority"] == 100 and _DB1_ISO_SECOND in rules
        said = [e["reason"] for e in escalations.pending() if e.get("action") == "isolate_vm"]
        assert any("does not hold whole: Isolation contournée" in r
                   and f"{_DB1_ISO}, notre deny, passe avant allow-ssh" in r
                   and "10.0.0.7, à api, qu'il coupe" in r for r in said), said
        assert not any(": put back once" in r or "will alert" in r for r in said), said
        state = actions._load_isolation_state(DB)
        assert state.get("reasserted_at") and state.get("drift_alerted_at"), state
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


_PARTNER = _s1618("partner-allow", 215, "Allow", "*")


def test_a_block_written_again_keeps_the_deny_before_an_allow_and_says_it(monkeypatch):
    """I4D, the block's side of the same rewrite (found by reading the code, not by the
    machine: its customer allows never lie among our block numbers). db-nic-1's block at
    210, someone's allow at 215; written again under the second name, at 220 — the first
    pair's inbound deny taken off, the attacker reached db-nic-1 through that allow. It
    stays, named (`before_allow`), in the outcome, its note and the reassertion's card;
    the unblock takes it off."""
    import shutil

    from glorfindel import escalations

    net = _net(subnet_nsg=[_PARTNER])
    m, rules = _db1_moved(monkeypatch, net, block_first=True)
    try:
        assert rules[_DB1_BLOCK]["priority"] == 210
        reach = m._attacker_flows(DB, None)
        out = m.connector.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=None)
        assert rules[_DB1_BLOCK]["access"] == "Deny" and rules[_DB1_BLOCK_SECOND]["priority"] == 220, rules
        kept = [x for x in out["left_rules"] if x["rule"] == _DB1_BLOCK]
        assert kept == [{"nsg": "rg-net/nsg-subnet", "rule": _DB1_BLOCK, "to": "10.0.0.7, 10.0.0.8",
                         "on": "partner-allow", "kind": "before_allow",
                         "also": "10.0.0.7, à api, qu'il coupe"}], out["left_rules"]
        assert "avant partner-allow ; celle qui la remplace passe après" in out["note"]
        assert "ouvrirait la VM bloquée ; il couvre aussi 10.0.0.7, à api, qu'il coupe ;" in out["note"]
        assert m._attacker_flows(DB, None) <= reach
        m.reassert(Script("non_disruptive", None))
        said = [e["reason"] for e in escalations.pending() if e.get("action") == "review_left_rule"]
        assert any(f"{_DB1_BLOCK} (rg-net/nsg-subnet), our deny, aims at 10.0.0.7, 10.0.0.8, passes before "
                   "partner-allow and its replacement after: removing it would open Db--01; it also covers "
                   "10.0.0.7, à api, qu'il coupe" in r for r in said), said
        m.connector.unblock_ip(ATTACKER, DB)
        assert _DB1_BLOCK not in rules and _DB1_BLOCK_SECOND not in rules
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("ours", ["Inbound", "Outbound"])
@pytest.mark.parametrize("access, same, at, expected", [
    ("Allow", True, 101, ["between"]),                 # the allow it precedes, its replacement doesn't
    ("Allow", False, 101, []),                        # the other direction: not this deny's traffic
    ("Allow", True, 102, []),                         # at the replacement's own number: not between
    ("Allow", True, 100, []),                         # at the deny's own number: not between
    ("Deny", True, 101, []),                          # a deny between opens nothing
])
def test_the_allows_a_rewrite_would_pass(ours, access, same, at, expected):
    """I4D's guard alone: the allows strictly between our deny and its replacement, in its
    direction, read in that direction's number; none when the replacement keeps an earlier
    number, or the rule isn't a deny."""
    from types import SimpleNamespace

    from glorfindel.providers.azure.nsg import _allows_passed_by_its_replacement

    other_way = {"Inbound": "Outbound", "Outbound": "Inbound"}
    mine, theirs = ours.lower(), other_way[ours].lower()
    deny = SimpleNamespace(name="ours", access="Deny", direction=ours, priority=100)
    other = SimpleNamespace(name="between", access=access, direction=ours if same else other_way[ours], priority=at)
    assert _allows_passed_by_its_replacement([deny, other], deny, {mine: 102, theirs: 100}, ["10.0.0.8"]) == expected
    assert _allows_passed_by_its_replacement([deny, other], deny, {mine: 99, theirs: 102}, ["10.0.0.8"]) == []
    turned = SimpleNamespace(**{**vars(deny), "access": "Allow"})
    assert _allows_passed_by_its_replacement([turned, other], turned, {mine: 102, theirs: 102}, ["10.0.0.8"]) == []


@pytest.mark.parametrize("covers, held, expected", [
    (["10.0.0.9"], ["10.0.0.6"], ["after"]),             # another NIC's address of the VM: no replacement there
    (["10.0.0.9"], ["10.0.0.6", "10.0.0.9"], ["after"]),  # this NIC's and the other's: the other one still counts
    (["10.0.0.9"], ["10.0.0.9"], []),                    # this NIC's alone: the replacement holds it, as before
    (None, ["10.0.0.6"], []),                            # no `covers` (an unscoped pair): every address, as before
    (["10.0.0.9"], ["10.0.0.5"], []),                    # no address of the VM: closes nothing of it, goes
])
def test_a_deny_holding_an_address_its_replacement_never_holds_counts_every_allow_after_it(covers, held, expected):
    """INV11 (#2000): a deny of the other pair holding an address of the VM (`ips`) its replacement, scoped to the
    NIC's own (`covers`), never holds is replaced by nothing for it — every allow after it in its direction counts,
    past the replacement's number too; an allow before it, never."""
    from types import SimpleNamespace

    from glorfindel.providers.azure.nsg import _allows_passed_by_its_replacement

    deny = SimpleNamespace(name="ours", access="Deny", direction="Inbound", priority=200,
                           destination_address_prefixes=held)
    rules = [deny, SimpleNamespace(name="before", access="Allow", direction="Inbound", priority=100),
             SimpleNamespace(name="after", access="Allow", direction="Inbound", priority=1100),
             SimpleNamespace(name="out", access="Allow", direction="Outbound", priority=1100)]
    ips = ["10.0.0.6", "10.0.0.9"]
    assert _allows_passed_by_its_replacement(rules, deny, {"inbound": 210, "outbound": 211}, ips, covers) == expected



@pytest.mark.parametrize("held, expected", [
    ({"destination_address_prefixes": ["10.0.0.7", "10.0.0.8"]}, ["between"]),   # holds .8, the NIC's
    ({"destination_address_prefixes": ["10.0.0.7"]}, []),          # only an address no longer the NIC's
    ({"destination_address_prefix": "10.0.0.0/24"}, ["between"]),  # a prefix holding it
    ({"destination_address_prefix": "VirtualNetwork"}, ["between"]),  # a tag: taken as holding it (A0)
    ({"destination_address_prefix": "*"}, ["between"]),
])
def test_the_guard_keeps_only_a_deny_that_holds_the_nics_address(held, expected):
    """I4D's review: a deny of the other pair is kept only when its NIC side takes in a
    current address of the NIC — aimed only at the old ones, it closes nothing of the NIC
    (its addresses both changed: kept, the note « la retirer ouvrirait » was false)."""
    from types import SimpleNamespace

    from glorfindel.providers.azure.nsg import _allows_passed_by_its_replacement

    deny = SimpleNamespace(name="ours", access="Deny", direction="Inbound", priority=100, **held)
    allow = SimpleNamespace(name="between", access="Allow", direction="Inbound", priority=101)
    assert _allows_passed_by_its_replacement([deny, allow], deny, {"inbound": 102, "outbound": 100},
                                             ["10.0.0.20", "10.0.0.8"]) == expected


def test_the_guard_keeps_a_deny_whose_number_cannot_be_read():
    """I4D's review: a number that can't be read keeps the deny (the safe side), said."""
    from types import SimpleNamespace

    from glorfindel.providers.azure.nsg import UNREAD_PRIORITY, _allows_passed_by_its_replacement

    deny = SimpleNamespace(name="ours", access="Deny", direction="Inbound", priority=None)
    assert _allows_passed_by_its_replacement([deny], deny, {"inbound": 102}, ["10.0.0.8"]) == [UNREAD_PRIORITY]
    deny.priority = 100
    unread = SimpleNamespace(name="between", access="Allow", direction="Inbound", priority=None)
    assert _allows_passed_by_its_replacement([deny, unread], deny, {"inbound": 102}, ["10.0.0.8"]) == [
        UNREAD_PRIORITY]
    assert _allows_passed_by_its_replacement([deny], deny, {}, ["10.0.0.8"]) == [UNREAD_PRIORITY]


def test_an_isolation_whose_addresses_both_moved_takes_the_old_deny_off(monkeypatch):
    """I4D's review (`both_ips`): both of db-nic-1's addresses changed (.7 and .8 to .20
    and .21), api given .7. The first pair's inbound deny, on .7 and .8, holds nothing of
    db-nic-1 now: it goes, as before I4D — what it cut of api given back — and nothing of
    Db--01 opens. Kept, it said « la retirer ouvrirait db-nic-1 », false."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_S1618_NET)
        assert m.connector.isolate_vm(DB)["status"] == "isolated"
        m.connector.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=None)
        rules = m.fake.nsgs[key(_S101_NSG.format("rg-net", "nsg-subnet"))]["rules"]
        rules[f"{_DB1_BLOCK}-out"]["access"] = "Allow"
        m._customer_changes_ip(Script(_nic("rg-app1", "db-nic-1"), 0, 20))
        m._customer_changes_ip(Script(_nic("rg-app1", "db-nic-1"), 1, 20))
        m._create_vm(Script("rg-new", "api", None, "Linux"), "westeurope")
        before, api_before = m._open(DB), m._open(_NEW_API)
        out = m.connector.isolate_vm(DB)
        assert _DB1_ISO not in rules, rules.get(_DB1_ISO)
        assert not [x for x in out.get("left_rules") or [] if x["rule"] == _DB1_ISO], out.get("left_rules")
        assert m._open(DB) <= before
        assert m._open(_NEW_API) > api_before                    # given back what the old deny cut
    finally:
        shutil.rmtree(m.home, ignore_errors=True)



def _mate_took_the_address(monkeypatch):
    """I4D's second review: Db--01 isolated and blocked, db-nic-1's block -out turned, both of
    db-nic-1's addresses changed (.7 and .8 to .20 and .21), api given .7, db-nic-0 — another NIC
    of the same VM — given .8; an apply wipes db-nic-0's pair on its own NSG and puts an
    allow-any there at 100, and the customer adds an allow-any at 101 on the subnet's NSG."""
    from .fake_azure import FakeAzure

    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_net(quarantine=False, subnet_nsg=[], db_nic_0={"own": "dedicated", "rules": []}))
    assert m.connector.isolate_vm(DB)["status"] == "isolated"
    m.connector.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=None)
    subnet = m.fake.nsgs[key(_S101_NSG.format("rg-net", "nsg-subnet"))]
    subnet["rules"][f"{_DB1_BLOCK}-out"]["access"] = "Allow"
    m._customer_changes_ip(Script(_nic("rg-app1", "db-nic-1"), 0, 20))
    m._customer_changes_ip(Script(_nic("rg-app1", "db-nic-1"), 1, 20))
    m._create_vm(Script("rg-new", "api", None, "Linux"), "westeurope")
    nic0 = m.fake.nics[_nic("rg-app1", "db-nic-0")]
    m._customer_changes_ip(Script(_nic("rg-app1", "db-nic-0"), 0, 4))
    assert nic0["ips"] == ["10.0.0.8"], nic0["ips"]
    own = m.fake.nsgs[key(nic0["nsg"])]
    for n in [n for n in own["rules"] if n.startswith("glorfindel-")]:
        del own["rules"][n]
    allow = dict(access="Allow", direction="Inbound", source_address_prefix="*",
                 destination_address_prefix="*", destination_port_range="*")
    FakeAzure._put_rule(own, _rule_record(_rule("allow-any", 100, allow)))
    FakeAzure._put_rule(subnet, _rule_record(_rule("allow-any", 101, allow)))
    return m, subnet["rules"]


def test_a_deny_on_an_address_another_nic_of_the_vm_took_stays(monkeypatch):
    """I4D's second review: the first pair's inbound deny at 100 on the subnet's NSG covers .7
    and .8 — none of db-nic-1's addresses now, but .8 is db-nic-0's, a NIC of the same VM. Read
    against db-nic-1's addresses only, it went: db-nic-0 opened on 22 and 443 (« I5: isolate_vm
    opened flows of …/Db--01 »). The guard reads every NIC of the VM: it stays, said — it would
    open db-nic-0, and .8 is db-nic-0's, « de la même VM »."""
    import shutil

    m, rules = _mate_took_the_address(monkeypatch)
    try:
        before = m._open(DB)
        m._isolate(DB, DB, None)                     # the machine's own check: I5, nothing opened
        assert rules[_DB1_ISO]["access"] == "Deny" and rules[_DB1_ISO]["priority"] == 100, rules.get(_DB1_ISO)
        assert m._open(DB) <= before
        (kept,) = [x for x in m.connector.isolate_vm(DB)["left_rules"] if x["rule"] == _DB1_ISO]
        assert "la retirer ouvrirait db-nic-0" in kept["why"], kept
        assert "10.0.0.8, à db-nic-0 de la même VM" in kept["why"] and "10.0.0.7, à api, qu'il coupe" in kept["why"]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_block_deny_on_an_address_another_nic_of_the_vm_took_stays(monkeypatch):
    """I4D's second review, the block's side (same code shape): the same world, a customer's
    allow at 205 between db-nic-1's first block pair and its replacement. The first pair's
    inbound deny covers .8, db-nic-0's now: kept, said « de la même VM »; the attacker reaches
    nothing more of Db--01."""
    import shutil

    m, rules = _mate_took_the_address(monkeypatch)
    try:
        from .fake_azure import FakeAzure
        subnet = m.fake.nsgs[key(_S101_NSG.format("rg-net", "nsg-subnet"))]
        FakeAzure._put_rule(subnet, _rule_record(_rule("partner-allow", 205, dict(
            access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
            destination_port_range="*"))))
        reach = m._attacker_flows(DB, None)
        m._block(DB, DB, None, None)                 # the machine's own check: I5, nothing opened
        assert m._attacker_flows(DB, None) <= reach
        out = m.connector.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=None)
        kept = [x for x in out.get("left_rules") or [] if x["rule"] == _DB1_BLOCK]
        assert rules[_DB1_BLOCK]["access"] == "Deny", rules.get(_DB1_BLOCK)
        assert kept and kept[0]["kind"] == "before_allow" and "10.0.0.8, à db-nic-0 de la même VM" in kept[0]["also"], kept
    finally:
        shutil.rmtree(m.home, ignore_errors=True)

_S9001_HTTPS = _s1618("allow-https", 100, "Allow", "443", source="Internet")
_S9001_NET = {
    "subnet_nsg": [], "edge_nsg": [_S1618_SSH, _S1618_OUT], "tier_rules": [_S9001_HTTPS, _S1618_OUT],
    "nics": {"web-nic": {"own": None, "rules": [_S1618_SSH, _S1618_DENY], "policy": False},
             "db-nic-0": {"own": None, "rules": [_S1618_DENY], "policy": False},
             "db-nic-1": {"own": "dedicated", "rules": [_S9001_HTTPS, _S1618_DENY], "policy": False},
             "api-nic": {"own": None, "rules": [_S1618_DENY], "policy": False}},
    "windows": None, "config": {"quarantine": False, "readable": True, "forensic": [], "rg": ""},
    "legacy": None, "data_subnet": None}


def test_a_release_never_keeps_a_rule_for_another_nic_of_its_own_vm(monkeypatch):
    """Seed 9001 at 2 000 (I4D's review), shrunk to three steps: Db--01 isolated, its
    inbound isolation rule on the subnet's NSG turned into an allow, db-nic-1's address
    changed, a new VM (rg-app2/batch) given the old one, then the release — kept, said;
    batch blocked, its rule turned, its address changed, reset; then the customer changes
    db-nic-0's address — to db-nic-1's former one. At the teardown, the release of Db--01
    said `release_partial` for ever (« I7: … could not be released »): the guard of its
    placements (`_held_by_turned`) was asked without the VM's NICs (`mates`), so a turned
    rule aimed at the address its other NIC holds now read as another VM's — kept on its
    behalf. The release now passes the VM's live NICs, as its other two calls do."""
    _run(monkeypatch, _S9001_NET,
         ("kept_at_the_lift", DB, DB, None, "release",
          (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-iso-db--01-db-nic-1-1226071a55648029598364adf7c4dd07"),
          "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-1",
          0, 4, "rg-app2", "batch", None, "Linux", False),
         ("kept_at_the_lift", _BATCH_APP2, _BATCH_APP2, None, "reset", False, 22,
          (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-batch-ad702db038d6b2fc3c22c6edd1b0cdea"),
          "/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.network/networkinterfaces/batch-nic-4",
          0, 4, "rg-app2", "web", True),
         ("customer_changes_ip",
          "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-0", 0, 4))


def _tpl(name, priority):
    from .test_invariants import _TEMPLATES
    return _rule(name, priority, _TEMPLATES[name])


_OLD_WEB_NSG = _S101_NSG.format("rg-app1", "nsg-web-nic")
_I7_LEGACY_NET = {
    "subnet_nsg": None, "edge_nsg": [], "tier_rules": [_tpl("allow-https", 1100)],
    "nics": {"web-nic": {"own": "dedicated", "policy": True, "rules": [
                 _tpl("allow-ssh", 150), _tpl("allow-https", 1100), _tpl("deny-lateral-in", 1300)]},
             "db-nic-0": {"own": "dedicated", "policy": True,
                          "rules": [_tpl("allow-ssh", 101), _tpl("allow-https", 110)]},
             "db-nic-1": {"own": "dedicated", "policy": True,
                          "rules": [_tpl("allow-lateral-out", 120), _tpl("deny-lateral-in", 1300)]},
             "api-nic": {"own": None, "policy": True, "rules": [_tpl("deny-lateral-in", 1300)]}},
    "windows": None, "config": {"readable": True, "quarantine": False, "forensic": [ATTACKER], "rg": ""},
    "legacy": ("web-nic", True), "data_subnet": []}


def test_an_older_versions_turned_deny_all_put_back_by_the_operator_lets_the_release_go(monkeypatch):
    """Found by the harness's dry run on `main` d380df5 (60 sequences, a random seed; I4D),
    shrunk to four steps: web's older isolation (its deny-all on nsg-web-nic, its state
    kept), the deny-all turned into an allow by someone; a new VM, rg-new/api, given that
    NSG; api blocked, its rule turned, its address reused. At the teardown, web's release
    keeps the turned deny-all (taken off, api would lose what it gives it — said,
    `release_partial`) and asks for it put back; the machine's operator never did — it
    read only `glorfindel-iso-`/`glorfindel-block-` names —, and I7 refused. Not a defect
    of the code: the operator now puts back an older version's rule too, its VM from the
    test's journal (`legacy`)."""
    _run(monkeypatch, _I7_LEGACY_NET,
         ("tamper_with_our_rule", "access", (_OLD_WEB_NSG, "glorfindel-isolation-deny-all")),
         ("create_vm", "westeurope", "rg-new", "batch", None, "Windows"),
         ("joins_an_old_isolation", _OLD_WEB_NSG, "rg-new", "api", "Windows", False, True,
          "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/api"),
         ("address_reused_under_a_turned_rule",
          "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/api",
          "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/api",
          (13, "before-crash"), 22,
          (_OLD_WEB_NSG, "glorfindel-block-192-31-196-7-api-api-nic-5-17b0b6fcff0059c6ec9069dd16f4a3b2-out"),
          "/subscriptions/s/resourcegroups/rg-new/providers/microsoft.network/networkinterfaces/api-nic-5",
          0, 4, "rg-app2", "api", None, "Linux"))


_U1_9001_NET = {
    "subnet_nsg": [], "edge_nsg": None, "tier_rules": [_tpl("allow-https", 100), _tpl("allow-lateral-out", 100)],
    "nics": {"web-nic": {"own": "tier", "policy": False, "rules": [
                 _tpl("allow-ssh", 100), _tpl("allow-lateral-out", 100), _tpl("deny-lateral-in", 130)]},
             "db-nic-0": {"own": None, "policy": True,
                          "rules": [_tpl("allow-lateral-out", 100), _tpl("deny-lateral-in", 130)]},
             "db-nic-1": {"own": "tier", "policy": False, "rules": [_tpl("allow-lateral-out", 100)]},
             "api-nic": {"own": "dedicated", "policy": False, "rules": []}},
    "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
    "legacy": None, "data_subnet": [_tpl("allow-lateral-out", 100), _tpl("deny-lateral-in", 130)]}
_RG_NEW_WEB_ID = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web"


def test_an_orphan_kept_behind_a_turned_rule_is_said(monkeypatch):
    """Seed 9001 at 2 000 on I4D's review branch (once its I7 settled), present on `main` 9f72a91
    too, shrunk to five steps: « U1: the orphan rule glorfindel-iso-web-web-nic-eac6a0ca6f60403dd58999aa40946459 kept behind a
    rule turned into an allow (['glorfindel-block-…-web-web-nic-8b70f2']), cutting […/rg-app1/…/api]:
    no pending card names it ». Two isolations of web at once, then three `turned_then_address_reused`
    (web of rg-app1, of rg-app2 under a throttled read, the new web of rg-new) and an address
    changed. U1O (#372): web's inbound deny, kept behind the turned block, was said for batch — at
    its address then; batch's address changed, api got the old one. The card said for batch named
    the turned rule, so I5Q never replaced it: what the deny cuts now, api, named by no card. A card
    about a VM the rule no longer cuts is replaced (`orphans.py`). The last draw: the closing
    reassertion, outside human_only."""
    _run(monkeypatch, _U1_9001_NET,
         ("isolate_two", WEB1, WEB1, None, WEB1, WEB1, None, False),
         ("turned_then_address_reused", WEB1, WEB1, None, 22, "both", None,
          (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
          "non_disruptive", False, 22, True, "rg-app2", "batch", None, "Linux", True, "human_only", "human_only"),
         ("turned_then_address_reused", WEB2, WEB2, (4, "before-429"), 22, "both", 22,
          (_S101_NSG.format("rg-net", "nsg-tier"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
          "human_only", False, 22, False, "rg-new", "web", None, "Linux", False, "human_only"),
         ("customer_changes_ip",
          "/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.network/networkinterfaces/batch-nic-4", 0, 4),
         ("turned_then_address_reused", _RG_NEW_WEB_ID, _RG_NEW_WEB_ID, None, 22, "both", 22,
          (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-5-b623eabd5eec2ecac74637029eeb7a2e-out"),
          "human_only", False, 22, False, "rg-app1", "api", None, "Linux", True, "non_disruptive",
          "non_disruptive"))

_S42_ISO_NET = {
    "subnet_nsg": [], "edge_nsg": None, "tier_rules": [],
    "nics": {"web-nic": {"own": "dedicated", "policy": False, "rules": [
                 _s1618("allow-https", 100, "Allow", "443", source="Internet"), _S1618_OUT]},
             "db-nic-0": {"own": None, "rules": [], "policy": False},
             "db-nic-1": {"own": None, "rules": [], "policy": False},
             "api-nic": {"own": None, "rules": [_S1618_OUT, _S1618_DENY], "policy": False}},
    "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
    "legacy": ("web-nic", False), "data_subnet": None}


def test_an_isolation_gone_under_a_bypass_is_said_gone(monkeypatch):
    """Seed 42 at 500 (L2C's second review), shrunk to two steps: web of rg-app2 blocked,
    a block rule turned, its address given to a new web of rg-app1; then web (rg-app1)
    isolated by rules — on its subnet's NSG, an allow of the customer's before an older
    version's deny on its own — and our rules taken off. The verification returned
    « bypassed » (the older deny), the missing rules dropped: no drift card (« L1: the
    isolation of …/rg-app1/…/web vanished »). L1B: the bypass carries what is gone, the
    reassertion says it; the machine's oracle no longer counts the bypass card."""
    _run(monkeypatch, _S42_ISO_NET,
         ("turned_then_address_reused", WEB2, WEB2, None, 22, "both", 22,
          (_S101_NSG.format("rg-app2", "nsg-web-nic"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
          "non_disruptive", False, 22, False, "rg-app1", "web", False, "non_disruptive"),
         ("said_then_back_after_a_full_disk", "gone", WEB1, WEB1, None, True, (1, "from-full")))


@pytest.mark.parametrize("fault", [(3, "before-429"), (5, "before-crash")], ids=["failed", "cut_off"])
def test_a_block_written_again_after_an_unblock_is_said_gone(monkeypatch, fault):
    """L1B (#355), the shape of seed 777 at 2 000 (L2C): web blocked, its unblock failed
    (a 429 on a delete: `unblock_failed`) or cut off (a crash: `unblocking_at`), then the IP
    blocked again, whole — the entry merged, the marks kept; a `terraform apply` takes the
    rules off: the pass left it to the operator, nothing said (« L1: the block on …/web
    vanished »). The machine's oracle exempted it on the code's marks; it reads its own
    journal now — a whole block since the unblock holds nothing (_block_held)."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}),
         ("block", WEB1, WEB1, None, 22),
         ("unblock", WEB1, WEB1, fault),
         ("block", WEB1, WEB1, None, 22),
         ("terraform_apply", _S101_NSG.format("rg-app1", "nsg-web-nic")),
         ("reassert", "human_only", None))


def test_another_vms_unblock_never_lets_the_marks_hold_a_block_again(monkeypatch):
    """The oracle's own control (L1B, review): web's block written again whole after a
    failed unblock; another VM unblocked since — its unblock says nothing of web's entry.
    Were web's marks kept (the defect before L1B, written back here by hand), its rules
    gone unsaid must still be refused. The journal emptied for every VM at any unblock let
    the marks hold it again."""
    from glorfindel import actions
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(web_nic={"own": "dedicated"}))
        m.block(data=Script(WEB1, WEB1, None, 22))
        m.unblock(data=Script(WEB1, WEB1, (3, "before-429")))
        m.block(data=Script(WEB1, WEB1, None, 22))
        m.unblock(data=Script(API, API, None))                     # another VM's
        actions._update_block_entry(WEB1, ATTACKER, unblock_failed=["kept by the code"])
        m.terraform_apply(data=Script(_S101_NSG.format("rg-app1", "nsg-web-nic")))
        with pytest.raises(AssertionError, match="L1: the block on .*/web vanished"):
            m.reassert(data=Script("human_only", None))
    finally:
        m.teardown()


# ── I5Q, its second review: seed 322 at 2 000 after I4A's merge ─────────────────────────

_S322_NET_KEPT = {'subnet_nsg': [], 'edge_nsg': None, 'tier_rules': [], 'nics': {'web-nic': {'own': None, 'rules': [], 'policy': False}, 'db-nic-0': {'own': None, 'rules': [], 'policy': False}, 'db-nic-1': {'own': None, 'rules': [], 'policy': False}, 'api-nic': {'own': None, 'rules': [], 'policy': False}}, 'windows': None, 'config': {'quarantine': False, 'rg': '', 'forensic': [], 'readable': True}, 'legacy': None, 'data_subnet': None}
_S322_STEPS_KEPT = [
    ('time_passes',),
    ('interrupted_release', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', (1, 'before-429'), 1, 'before-crash', False),
    ('time_passes',),
    ('address_reused_under_a_turned_rule', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459'), '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/web-nic', 0, 4, 'rg-app1', 'api', None, 'Linux'),
]


def test_a_live_vm_whose_deny_waits_before_a_turned_rule_is_released_once_it_is_put_back(monkeypatch):
    """Seed 322 at 2 000 (I5Q after I4A): web blocked, its own rule turned into an allow,
    its IP changed, a new VM at its old address (I4A's composite rule), then web's
    release: its isolation's deny on the old address now cuts the new VM, and web's
    turned rule waits behind it — the release keeps it, `release_partial`, the turned
    rule named. The teardown's operator, who put back only what deleted VMs' denies held
    back, now puts back what any deny of ours on another NIC's address holds back: I7."""
    _run(monkeypatch, _S322_NET_KEPT, *_S322_STEPS_KEPT)


_S322_NET_ISO = {'subnet_nsg': [], 'edge_nsg': None, 'tier_rules': [], 'nics': {'web-nic': {'own': None, 'rules': [], 'policy': False}, 'db-nic-0': {'own': None, 'rules': [], 'policy': False}, 'db-nic-1': {'own': None, 'rules': [], 'policy': False}, 'api-nic': {'own': None, 'rules': [], 'policy': False}}, 'windows': None, 'config': {'quarantine': False, 'rg': '', 'forensic': [], 'readable': True}, 'legacy': None, 'data_subnet': None}
_S322_STEPS_ISO = [
    ('time_passes',),
    ('interrupted_release', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 1, 'before-crash', False),
    ('time_passes',),
    ('time_passes',),
    ('address_reused_under_a_turned_rule', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459'), '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/web-nic', 0, 4, 'rg-new', 'web', None, 'Linux'),
    ('block_perimeter', '/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourcegroups/rg-new/providers/microsoft.compute/virtualmachines/web', None, False),
    ('tamper_with_our_rule', 'retarget', ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7')),
    ('turned_then_address_reused', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', (8, 'before-429'), None, 'both', 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-web-web-nic-b-eac6a0ca6f60403dd58999aa40946459'), 'non_disruptive',
     # The rest of the step, never reached while the sequence failed inside it (I4B): blocked,
     # its state kept, a new VM at its address, no posture pass; the reassertion outside human_only.
     False, 22, False, 'rg-app1', 'batch', None, 'Linux', False, 'non_disruptive'),
]


def test_a_reasserted_isolation_moves_off_the_old_address_a_turned_rule_waits_behind(monkeypatch):
    """Seed 322 at 2 000 (I5Q after I4A). web's IP changed under a turned block rule of its
    own (I4A's composite rule), a new VM at the old address; the reassertion puts web's
    isolation back under the same names, now on its new address — the deny that held
    the old address goes with it, and the new VM opens to the attacker through web's
    turned rule (« I5: the reassertion opened flows of …/rg-new/…/web »). The isolation's
    side of what I4A did for blocks (a second name), frozen there in
    `test_an_isolation_written_again_after_an_ip_change_leaves_the_new_owner_of_the_old_address`.
    I4B: the deny on the old address stays (a turned rule of ours waits behind it, on an NSG
    that governs the new VM: _held_by_turned), the isolation goes under the second name."""
    _run(monkeypatch, _S322_NET_ISO, *_S322_STEPS_ISO)


_S322_NET_REL = {'subnet_nsg': [_rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))], 'edge_nsg': None, 'tier_rules': [_rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443'))], 'nics': {'web-nic': {'own': None, 'rules': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))], 'policy': True}, 'db-nic-0': {'own': None, 'rules': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*'))], 'policy': False}, 'db-nic-1': {'own': None, 'rules': [_rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))], 'policy': True}, 'api-nic': {'own': 'dedicated', 'rules': [_rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))], 'policy': False}}, 'windows': None, 'config': {'quarantine': True, 'rg': '', 'forensic': [], 'readable': True}, 'legacy': None, 'data_subnet': [_rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')), _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')), _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*'))]}
_S322_STEPS_REL = [
    ('block_then_isolate', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22, None, False, False),
    ('customer_edits_rule', '/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-api-nic', 'allow-lateral-out', ('source_address_prefix', '10.9.0.0/16')),
    ('reassert', 'human_only', None),
    ('interrupted_release', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 7, 'before-crash', True, 'human_only', None),
    ('isolate', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None),
    ('config_changes', {'quarantine': True, 'rg': '', 'forensic': [], 'readable': True}, True),
    ('time_passes',),
    ('time_passes',),
    ('customer_changes_ip', '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/web-nic', 0, 4),
    ('joins_an_old_isolation', None),
    ('interrupted_release', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', None, 1, 'before-crash', False),
    ('address_reused_under_a_turned_rule', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459'), '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/web-nic', 0, 4, 'rg-app1', 'web'),
    ('block_then_isolate', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22, ('nic.get', 'always-429'), True, '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', False),
    ('release', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', None),
    ('reset_from_azure', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None),
    ('isolate_two', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, False),
    ('address_reused_under_a_turned_rule', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459'), '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/web-nic', 0, 4, 'rg-app2', 'batch', None, 'Windows'),
    ('lose_state', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api'),
    ('interrupted_release', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None,
     # The rest of the step, never reached while its isolation failed (I4B): the release cut at
     # its first call, no reassertion.
     1, 'before-crash', False),
]


def test_an_interrupted_release_after_an_ip_change_opens_the_new_owner(monkeypatch):
    """Seed 322 at 2 000 (I5Q after I4A), 18 steps, fails with glorfindel/ of 20cb5b5 too:
    « I4: an operation on …/rg-app1/…/web opened flows of …/rg-app2/…/batch », in an
    interrupted release of web after its IP changed and another VM took the old address.
    Cause (I4B): not the release — the isolation that step begins with. web's isolation
    deny on its old address (batch's now) had one of web's block rules, turned into an
    allow, waiting behind it on the subnet's NSG; isolated again, the deny was rewritten
    for web's new address and the turned rule let the attacker reach batch. The same as
    the reassertion's case above: the deny stays, said, the isolation under the second
    name."""
    _run(monkeypatch, _S322_NET_REL, *_S322_STEPS_REL)


# ── I4B, the seventh case: the CI's macOS run (a random seed at 500), on main before I4B ──

_Q_NORTH = ("/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/"
            "nsg-glorfindel-quarantine-northeurope")


@pytest.mark.parametrize("entry", ["lost", "kept"])
def test_the_unblock_finds_the_block_of_a_nic_left_with_no_nsg_it_knows(monkeypatch, entry):
    """The CI's macOS run, 39 steps, shrunk by hand to these: api blocked on its own NSG
    (its entry lost: a crash after the writes), isolated by quarantine, its state and our
    tags lost, the quarantine taken off by someone — the NIC bare —, isolated again: its
    original now « none ». The teardown's release puts it back bare, as that state says;
    the unblock looked at the NSGs the NIC carries, none — `not_found` while the block's
    rules stood on nsg-api-nic, named for the NIC (« I7: block rules of …/api left after
    unblock »). Code, not the machine: those names carry the NIC's hash, no other NIC's —
    the unblock now looks for them on every NSG, as for a deleted VM's (I7S). Its entry
    kept, the placements already name that NSG: the same end."""
    steps = [("block", API, API, (2, "after-crash") if entry == "lost" else None, 22),
             ("config_changes", {"quarantine": True, "rg": "", "forensic": [], "readable": True}, True),
             ("isolate", API, API, None),
             ("lose_state", API),
             ("tags_lost", _Q_NORTH),
             ("someone_detaches_the_quarantine", _nic("rg-edge", "api-nic")),
             ("isolate", API, API, None)]
    _run(monkeypatch, _net(api_nic={"own": "dedicated"}), *steps)


def test_the_search_on_every_nsg_keeps_a_turned_rule_aimed_at_the_vm_that_took_the_address(monkeypatch):
    """The search above, asked about too (review of I4B): api blocked on its own NSG, its
    entry lost, its inbound rule turned into an allow by someone; api's IP changed, its NSG
    taken off it (the NIC bare) and given to a new VM at the old address. The unblock finds
    api's rules on that NSG by its mark — the turned allow lets the attacker reach the new
    VM: taken off, that VM lost those flows (I4). It stays, said; the -out deny on the old
    address, nothing waiting behind it, goes."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(api_nic={"own": "dedicated"}))
        assert m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
        for f in actions._BLOCK_STATE_DIR.glob("api--*.json"):
            f.unlink()
        rules = m.fake.nsgs[key(_Q_API_NSG)]["rules"]
        old = rules[_Q_API_BLOCK]["destination_address_prefixes"]
        rules[_Q_API_BLOCK]["access"] = "Allow"
        m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 20))
        m.fake.nics[_nic("rg-edge", "api-nic")]["nsg"] = None                  # someone, by hand
        m.create_vm(data=Script("northeurope", "rg-app1", "api", _Q_API_NSG, "Linux"))
        assert m.fake.nics[_nic("rg-app1", "api-nic-4")]["ips"] == old
        reach = m._attacker_flows(_NEW_API_VM, None)
        assert reach
        out = m.connector.unblock_ip(ATTACKER, API)
        assert m._attacker_flows(_NEW_API_VM, None) >= reach
        assert rules[_Q_API_BLOCK]["access"] == "Allow"
        assert out["status"] == "unblock_partial", out
        assert any(_Q_API_BLOCK in f and "gardée" in f and old[0] in f for f in out["failed"]), out
        assert f"{_Q_API_BLOCK}-out" not in rules
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── I4B: seed 101 at 500 once the unblock keeps what it must — a gap of the teardown's operator ──

_S101_EDGE = "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge"
_S101_API1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"


def test_a_turned_rule_put_back_may_hold_back_another_in_its_turn(monkeypatch):
    """Seed 101 at 500 on I4B's code (« I7: block rules of …/api left after unblock: […-out] »):
    api's -out turned into an allow, its IP changed, a new VM api at the old address, blocked
    in its turn, its own -out turned as well. The teardown's operator put back api's turned
    -out (it aims at the new VM: the unblock keeps it, said) — a deny of ours on the new VM's
    address again, now holding back the new VM's turned -out, which the operator had looked
    for before and not found. The machine, not the code: the operator puts back until nothing
    said is left (`_operator_puts_turned_back`)."""
    net = {**_net(quarantine=True, db_nic_1={"own": "dedicated"}), "edge_nsg": [
        _rule("allow-https", 100, dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                                        destination_address_prefix="*", destination_port_range="443")),
        _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                              destination_address_prefix="VirtualNetwork", destination_port_range="*")),
        _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                            destination_address_prefix="*", destination_port_range="*"))]}
    net["tier_rules"] = [
        _rule("allow-ssh", 100, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                      destination_address_prefix="*", destination_port_range="22")),
        _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                              destination_address_prefix="VirtualNetwork", destination_port_range="*")),
        _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                            destination_address_prefix="*", destination_port_range="*"))]
    q = ("/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/"
         "nsg-glorfindel-quarantine-westeurope")
    _run(monkeypatch, net,
         ("customer_removes_rule", _S101_EDGE, "allow-https"),
         ("recover",), ("recover",),
         ("create_vm", "northeurope", "rg-app1", "batch", None, "Linux"),
         *[("recover",)] * 9,
         ("create_vm", "westeurope", "rg-new", "web", None, "Linux"),
         ("isolate", WEB1, WEB1, None),
         ("isolate_two", WEB1, WEB1, None, WEB1, WEB1, None, True),
         ("isolate", WEB1, WEB1, None),
         ("address_reused_under_a_turned_rule", API, API, None, 22, (_S101_EDGE, f"{_Q_API_BLOCK}-out"),
          _nic("rg-edge", "api-nic"), 0, 4, "rg-app1", "api", None, "Linux"),
         ("operator_acknowledges", 0),
         ("delete_vm", WEB1),
         ("interrupted_release", WEB2, WEB2, None, 1, "before-crash", False),
         ("access_changes", False),
         ("an_old_isolations_vm_goes_away", None),          # draws nothing here
         ("operator_acknowledges", 0),
         ("isolate_two", WEB2, WEB2, None, WEB2, WEB2, None, False),
         ("strip_quarantine_nsg", q),
         ("orphan_sweep", None, "human_only"),
         ("unblock", WEB2, WEB2, None),
         ("block_turned_then_reasserted", _S101_API1, _S101_API1, None, "vm", 22,
          (_S101_EDGE, "glorfindel-block-192-31-196-7-api-api-nic-6-360fc9c9f7dbe59aac673ae2187e2a8c-out"), "human_only"))



# ── I4B: what the search on every NSG (_unplaced_blocks) would hide, held by its own tests ──

def test_an_unblock_reads_a_bare_nics_tag_where_its_block_lies(monkeypatch):
    """U3F's case, the subscription's NSGs unlisted: web blocked on its own NSG, its entry
    lost, isolated by quarantine, the quarantine taken off by someone — the NIC bare, the
    isolation's state lost too, our tag still naming its NSG. The unblock reads the tag and takes the block off there,
    without listing the subscription's NSGs; reading the state alone (M1345), the NIC
    looked unplaced and the search on every NSG, refused, left it said, not done."""
    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, web_nic={"own": "dedicated"}))
        m.block(Script(WEB1, WEB1, None, 22))
        m.isolate(Script(WEB1, WEB1, None))
        actions._clear_block_state(WEB1, ATTACKER)
        m.someone_detaches_the_quarantine(Script(_nic("rg-app1", "web-nic")))
        m._lose_state(WEB1)                       # the isolation's too: only our tag says it

        def refused(*a, **k):
            raise RuntimeError("(AuthorizationFailed) no list")
        monkeypatch.setattr(m.fake.network.network_security_groups, "list_all", refused)
        out = m.connector.unblock_ip(ATTACKER, WEB1)
        assert out["status"] == "unblocked", out
        assert not m._named_leftovers(m.fake.vms[key(WEB1)]["nics"], "glorfindel-block-")
    finally:
        import shutil
        shutil.rmtree(m.home, ignore_errors=True)


def test_the_unblock_sweep_reads_the_second_name_on_a_nics_own_nsg(monkeypatch):
    """I4A's second name on a NIC's own NSG, its entry lost, the NIC's IP changed since:
    the deny is on an address no longer the NIC's — only its mark says it is its own. The
    sweep reads both names by the mark (M1761); the NIC has an NSG of its own, so the
    search on every NSG doesn't stand in for it."""
    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(api_nic={"own": "dedicated"}))
        assert m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
        g = m.fake.nsgs[key(_Q_API_NSG)]
        nic = m.fake.vms[key(API)]["nics"][0]
        first, second = m.connector._placement_rule_bases(m.connector._block_rule_prefix(ATTACKER), "api",
                                                          "api-nic", nic)
        for suffix in ("", "-out"):
            g["rules"][f"{second}{suffix}"] = {**g["rules"].pop(f"{first}{suffix}"), "name": f"{second}{suffix}"}
        for f in actions._BLOCK_STATE_DIR.glob("api--*.json"):
            f.unlink()
        m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 20))
        out = m.connector.unblock_ip(ATTACKER, API)
        assert out["status"] == "unblocked", out
        assert not [n for n in g["rules"] if n.startswith(second)], sorted(g["rules"])
    finally:
        import shutil
        shutil.rmtree(m.home, ignore_errors=True)



# ── I4B, its review: the sequence of PR #342's CI (I5), replayed draw by draw ──────────────

_PR342_LAT = _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                                 destination_address_prefix="*", destination_port_range="*"))
_PR342_NET = {"subnet_nsg": [_rule("allow-ssh", 100, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                                          destination_address_prefix="*", destination_port_range="22")),
                             _PR342_LAT],
              "edge_nsg": None, "tier_rules": [],
              "nics": {"web-nic": {"own": "tier", "rules": [], "policy": True},
                       "db-nic-0": {"own": None, "rules": [], "policy": False},
                       "db-nic-1": {"own": None, "rules": [], "policy": False},
                       "api-nic": {"own": "dedicated", "rules": [_PR342_LAT], "policy": False}},
              "windows": None, "config": {"quarantine": False, "readable": True, "forensic": [], "rg": ""},
              "legacy": ("api-nic", False), "data_subnet": [_PR342_LAT]}
_PR342_NSG = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/"
_PR342_DB_RULE = (_PR342_NSG + "nsg-data", "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07")
_PR342_STEPS = [
    ("reset_from_azure", WEB1, WEB1, None),
    ("someone_detaches_the_quarantine", None),                 # draws nothing here: no NIC in quarantine
    ("isolate_two", WEB1, WEB1, ("nic.get", "always-429"), WEB2, WEB2, None, False),
    ("verify", WEB1, WEB1, None),
    ("turned_then_address_reused", DB, DB, None, 22, "both", 22, _PR342_DB_RULE, "non_disruptive", False, 22, False,
     "rg-app1", "web", False, "non_disruptive"),
    ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22, _PR342_DB_RULE, "human_only"),
    ("strip_quarantine_nsg", None),                            # draws nothing here: no quarantine NSG
    ("joins_an_old_isolation", "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/"
     "networksecuritygroups/nsg-api-nic", "rg-new", "web", "Linux", False, False),
    ("address_reused_under_a_turned_rule", WEB2, WEB2, None, 22,
     (_PR342_NSG + "nsg-tier", "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
     "/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.network/networkinterfaces/web-nic", 0, 4,
     "rg-app2", "api", "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/"
     "nsg-tier", "Linux"),
    ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22,
     (_PR342_NSG + "nsg-tier", "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"), "non_disruptive"),
]


def test_the_sequence_of_pr_342_reasserts_without_opening_the_vm_at_the_old_address(monkeypatch):
    """The CI of PR #342, replayed draw by draw by I4B's review; on `main` 897cd21: « I5: the
    reassertion opened flows of …/rg-app2/…/api ». web2's IP changed under a turned block rule
    of its own on the tier NSG, a new VM api at the old address; web1 blocked, its rule turned
    on the same NSG, then reasserted outside human_only — the isolation or the block written
    again moved our deny off the old address, a turned rule of ours waiting behind it: the
    new VM opened. The only sequence that catches M1898 (the isolation written over what the
    guard keeps) outside its own."""
    _run(monkeypatch, _PR342_NET, *_PR342_STEPS)



# ── I4B: the nightly run of 30/10 on 897cd21, replayed by every macOS job since (its database) ──

def test_the_nightly_isolation_after_an_address_reused_under_a_turned_rule(monkeypatch):
    """The nightly run of 30/10 (897cd21), saved in Hypothesis's cached database and replayed
    by the macOS job of every PR since: « I4: an operation on …/rg-app1/…/web opened flows of
    …/rg-app1/…/batch ». web isolated on the tier NSG (a 429 at its eighth call), blocked, its
    rule turned into an allow there, its IP changed, batch at the old address on that NSG; a
    customer IP change elsewhere; then web isolated again as its interrupted release begins.
    I4B's seventh case: the isolation written again moved our deny off the old address, the
    turned rule behind it — batch opened. On I4B the blob no longer reproduces (the step goes
    on): here the rest of the step's draws — the release cut at its first call, no
    reassertion."""
    tier = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-tier"
    _run(monkeypatch, {**_net(web_nic={"own": "tier"}, api_nic={"rules": [_rule(
        "deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                     destination_address_prefix="*", destination_port_range="*"))]},
        data_subnet=[]), "config": {"forensic": ["10.9.9.9"], "rg": "", "quarantine": False, "readable": True}},
         ("isolate", WEB1, WEB1, (8, "before-429")),
         ("address_reused_under_a_turned_rule", WEB1, WEB1, None, 22,
          (tier, "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"), _nic("rg-app1", "web-nic"), 0, 4,
          "rg-app1", "batch", "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/"
          "networkSecurityGroups/nsg-tier", "Linux"),
         ("customer_changes_ip", _nic("rg-app2", "web-nic"), 0, 4),
         ("interrupted_release", WEB1, WEB1, None, 1, "before-crash", False))


# ── I4C (#344): what the unblock, the reset and the release keep is said; a lifted perimeter
# exempts only what it alone closed. The oracle's own checks, on hand-made outcomes (A0). ──

_NEW_WEB = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web"


def test_a_perimeter_lifted_by_a_neighbour_is_said_behind_a_bypass(monkeypatch):
    """I4C, found by the harness's unmutated run (60 sequences, a seed at random) once
    perimeter_lifted_beside_a_block made the state common; 20 steps, reduced by hand to 6.
    A new web on the hub subnet blocked there (its entry holds the perimeter pair), web of
    rg-app1 too (promoted), then the new web for itself — its rule behind the subnet's
    allow-ssh at 150: bypassed —, then web of rg-app1 unblocked: the perimeter pair, one for
    the subnet, goes. The new web's verification said the bypass alone (`shadowed_by`), the
    pair's disappearance dropped; the reassertion found nothing missing: « L1: the block on
    …/rg-new/…/web vanished from Azure; the reassertion neither put it back nor said so »
    (red on `main` f2b4333). Now the bypass carries what is gone (`held_missing`), and the
    reassertion says it."""
    net = _net(subnet_nsg=[_rule("allow-ssh", 150, dict(
        access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
        destination_port_range="22"))])
    _run(monkeypatch, net,
         ("create_vm", "westeurope", "rg-new", "web", None, "Linux"),
         ("block_perimeter", _NEW_WEB, _NEW_WEB, None, False),
         ("block_perimeter", WEB1, WEB1, None, True),
         ("block", _NEW_WEB, _NEW_WEB, None, 22),
         ("unblock", WEB1, WEB1, None),
         ("reassert", "non_disruptive", None))


def _kept_world(monkeypatch, isolate=False):
    """api on nsg-api-nic of its own (no quarantine), blocked or isolated by rules, its inbound
    rule turned into an allow by someone (the test's journal, `tampered`), its IP changed, a
    new VM api in rg-app1 given the old address on the same NSG."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_net(api_nic={"own": "dedicated"}))
    api_nsg = _NSG.format(rg="rg-edge", name="nsg-api-nic")
    if isolate:
        assert m.connector.isolate_vm(API)["status"] == "isolated"
        name = "glorfindel-iso-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
    else:
        assert m.connector.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
        name = _API_BASE
    m._tamper_with_our_rule(Script("access", (key(api_nsg), name)))
    m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 20))
    m.create_vm(data=Script("northeurope", "rg-app1", "api", api_nsg, "Linux"))
    assert [n for _k, n in m._kept(API, ("glorfindel-",))] == [name]
    return m, name


@pytest.mark.parametrize("op", ["unblock", "reset", "release"])
def test_the_machine_refuses_a_rule_kept_unsaid(monkeypatch, op):
    """I4C: a rule of api kept because it lets the attacker reach the VM that took the old
    address (taken off, that VM lost the flows, I4B) is said by the code — partial, the rule
    named, « gardée » —, and the machine checks it now (_kept_said): `unblocked`, `swept`,
    `released`, or a partial outcome that doesn't name it, are refused. Before, only frozen
    sequences saw it: I3 at the unblock counts the rules on the VM's addresses alone, at the
    reset it reads the world without the turned rules."""
    import shutil

    m, name = _kept_world(monkeypatch, isolate=op == "release")
    try:
        c = m.connector
        out = {"unblock": lambda: c.unblock_ip(ATTACKER, API), "reset": lambda: c.sweep_vm_rules(API),
               "release": lambda: c.release_isolation(API)}[op]()
        prefixes = ("glorfindel-iso-",) if op == "release" else ("glorfindel-block-", "glorfindel-iso-")
        done = {"unblock": ("unblocked", "not_found"), "reset": ("swept",), "release": ("released",)}[op]
        m._kept_said(API, out, None, op, done, prefixes)                     # the code says it
        assert out["status"].endswith("_partial"), out
        for forged in ({"status": done[0], "deleted_rules": [name]},
                       {"status": out["status"], "failed": [f"{name} : refusée (429)"]}):
            with pytest.raises(AssertionError, match="I3 \\(said\\)"):
                m._kept_said(API, forged, None, op, done, prefixes)
        # Faulted, a partial outcome need not name it — never a success.
        m._kept_said(API, {"status": out["status"], "failed": ["coupée"]}, ("nsg.get", "always-429"), op, done,
                     prefixes)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_lifted_perimeter_exempts_only_what_it_alone_closed(monkeypatch):
    """I4C: the unblock of a VM that lifts a perimeter opens the attacker's flows of the other
    VMs behind it — I4B exempted every one of them then (`_perimeter_lifted_for`), the wrong
    delete of another VM's own block in the same operation too. Now only what the lifted rules
    alone closed (_lifted_alone): Db--01, behind the perimeter only, gets the attacker's flows
    back when it goes; web of rg-app2, blocked for itself too, gets nothing back — its own
    block deleted with the perimeter, its flows opened are refused."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_net(subnet_nsg=[_rule("allow-in", 1100, dict(
        access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
        destination_port_range="*"))]))
    try:
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        assert c.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)["status"] == "blocked"
        plain = "glorfindel-block-192-31-196-7"
        theirs = sorted(n for n in m.fake.nsgs[key(_SUBNET)]["rules"] if n.startswith(plain + "-web-"))
        assert theirs
        for wrong in (False, True):
            flows, _ = m._before()
            for n in [plain, f"{plain}-out", *(theirs if wrong else [])]:
                assert c._delete_rule("rg-net", "nsg-subnet", n) is None
            after = m._flows()
            assert {f for f in after[DB] - flows[DB] if f[3] == ATTACKER} and m._perimeter_lifted_for(DB)
            m._attacker_never_cut(DB, flows[DB], after[DB], "I4: probe")                   # exempt
            opened = {f for f in after[WEB2] - flows[WEB2] if f[3] == ATTACKER}
            assert m._perimeter_lifted_for(WEB2) and bool(opened) == wrong
            if wrong:
                with pytest.raises(AssertionError, match="opened flows of"):
                    m._attacker_never_cut(WEB2, flows[WEB2], after[WEB2], "I4: probe")
            else:
                m._attacker_never_cut(WEB2, flows[WEB2], after[WEB2], "I4: probe")
                for n in (plain, f"{plain}-out"):                        # put back for the second pass
                    m.fake.nsgs[key(_SUBNET)]["rules"][n] = m.world_before["nsgs"][key(_SUBNET)]["rules"][n]
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_lifted_perimeter_and_a_leftover_both_taken_back(monkeypatch):
    """I4C, the machine at 400 (seed 25; 8 steps, 2 left) on the first `_lifted_alone`: web of
    rg-app2 blocked on its subnet and for itself, its inbound rule turned into an allow, its
    IP changed, a new VM at the old address; its unblock lifts the perimeter and takes back its
    own `-out` deny, still aimed at that address — the new VM's way out to the attacker, closed
    by both, opens; and the turned rule, kept, said, lets the attacker in once the perimeter
    is gone. Each is the operation's to do (the perimeter lifted, a leftover of another NIC
    taken back: `reopenable`); `_lifted_alone` reads the world before without the lifted rules
    as it is and as the VM's own (its neighbours' leftovers out of it), and exempts either."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block_turned_then_reasserted", WEB2, WEB2, None, "both", 22,
          (key(_SUBNET), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), "non_disruptive"),
         ("kept_at_the_lift", WEB2, WEB2, (1, "before-429"), "unblock", 22,
          (key(_SUBNET), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), _nic("rg-app2", "web-nic"), 0, 4,
          "rg-app1", "api", None, "Linux", False))


def test_a_rule_kept_out_of_sight_is_never_a_success(monkeypatch):
    """I4C, the machine at 500 (a seed at random) on its first « said » check: web blocked,
    its rule turned into an allow, its IP changed, a new VM at the old address on web's NSG;
    then web's NIC left bare, its original unknown to Glorfindel (state and tag lost). The
    turned rule lies on that NSG, out of the reset's sight: `swept_partial`, the NIC said
    (« carte sans NSG, NSG d'origine inconnu ») — never `swept` —, the rule not named. The
    « said » check names only what lies where the operation looks (I4B's open item: no
    search of every NSG for a bare NIC at the reset or the release)."""
    nsg_web = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Network/networkSecurityGroups/nsg-web-nic"
    net = {**_net(web_nic={"own": "dedicated", "rules": [_rule("allow-https", 100, dict(
        access="Allow", direction="Inbound", source_address_prefix="Internet", destination_address_prefix="*",
        destination_port_range="443"))]}),
        "config": {"rg": "rg-sec", "readable": True, "quarantine": True, "forensic": ["10.9.0.0/16"]},
        "legacy": ("web-nic", True), "data_subnet": []}
    _run(monkeypatch, net,
         ("address_reused_under_a_turned_rule", WEB1, WEB1, (12, "before-429"), None,
          (key(nsg_web), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"), _nic("rg-app1", "web-nic"), 0, 4,
          "rg-app2", "api", nsg_web, "Windows"),
         ("an_old_isolations_vm_goes_away", (key(nsg_web), WEB1), False, True, "rg-app1", "api", "Linux", False),
         ("bare_with_an_unknown_original", WEB2, WEB2.lower(), None, _nic("rg-app2", "web-nic"), "reset"),
         ("bare_with_an_unknown_original", WEB1, WEB1.lower(), (13, "before-429"), _nic("rg-app1", "web-nic"),
          "reset"))


def test_a_deleted_vms_release_answers_for_what_its_state_recorded(monkeypatch):
    """I4C, the machine at 500 (seed 555; 28 steps, 5 left): web of rg-app2 put in quarantine,
    its state lost; then isolated by rules on the subnet's NSG, its rule turned into an allow, its IP changed, a new VM at the old
    address; the reset keeps the rule, said; then web deleted with its NICs, nothing left
    recording them, and released: `released`, the turned rule named for its NIC still on the
    subnet's NSG. As I3 judges a deleted VM's release (only what its state recorded), the
    « said » check asks only for those rules: no record of the NIC is left to tie the rule to
    this VM (the release of a gone VM has no `_unnamed_blocks` of its own — an open point)."""
    ssh = _rule("allow-ssh", 100, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                       destination_address_prefix="*", destination_port_range="22"))
    out = _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                               destination_address_prefix="VirtualNetwork", destination_port_range="*"))
    lat = _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                             destination_address_prefix="*", destination_port_range="*"))
    https = _rule("allow-https", 100, dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                                           destination_address_prefix="*", destination_port_range="443"))
    _run(monkeypatch, _net(quarantine=True, subnet_nsg=[ssh, out, lat], tier_rules=[https, out],
                           web_nic={"policy": True, "rules": [out, lat]},
                           db_nic_0={"policy": True, "rules": [ssh]},
                           db_nic_1={"own": "dedicated", "rules": [ssh, out, lat]},
                           api_nic={"rules": [ssh]}),
         ("quarantine_altered_then_reasserted", WEB2, WEB2, None, True, False, "protocol",
          (key(_NSG.format(rg="rg-app2", name="nsg-glorfindel-quarantine-westeurope")), "glorfindel-quarantine-deny-in"),
          "human_only", "no"),
         ("config_changes", {"quarantine": False, "rg": "", "forensic": [], "readable": True}, False),
         ("kept_at_the_lift", WEB2, WEB2, None, "reset", True,
          (key(_SUBNET), "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), _nic("rg-app2", "web-nic"), 0, 4,
          "rg-app1", "api", None, "Linux", True),
         ("address_reused", WEB2, WEB2, None, False, 22, False, "rg-app1", "web", True, None, "human_only"),
         ("release", WEB2, WEB2, (12, "before-crash")))


_NSG_API = "/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Network/networkSecurityGroups/nsg-api-nic"
_APP1_API = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"


def _deny_all_world():
    """api on nsg-api-nic of its own, an older version's isolation there (its fixed-name
    deny-all, state kept); then blocked, its rule turned into an allow, its IP changed, a
    new VM api in rg-app1 given the old address and api's NSG."""
    net = _net(quarantine=True, legacy=("api-nic", True), data_subnet=[
        _rule("allow-ssh", 100, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                     destination_address_prefix="*", destination_port_range="22")),
        _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                           destination_address_prefix="*", destination_port_range="*"))],
        api_nic={"own": "dedicated", "policy": True, "rules": [
            _rule("allow-https", 100, dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                                           destination_address_prefix="*", destination_port_range="443")),
            _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound",
                                               source_address_prefix="VirtualNetwork",
                                               destination_address_prefix="*", destination_port_range="*"))]},
        db_nic_1={"rules": [_rule("allow-lateral-out", 100, dict(
            access="Allow", direction="Outbound", source_address_prefix="*",
            destination_address_prefix="VirtualNetwork", destination_port_range="*"))]})
    reused = ("address_reused_under_a_turned_rule", API, API, ("nic.get", "always-429"), 22,
              (key(_NSG_API), "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"), _nic("rg-edge", "api-nic"), 0, 4,
              "rg-app1", "api", _NSG_API, "Linux")
    return net, [reused]


@pytest.mark.parametrize("op", ["release", "reset_from_azure"])
def test_an_older_isolations_deny_all_holding_back_a_turned_rule_stays(monkeypatch, op):
    """I4C, the machine at 500 (seed 7; 6 steps, read by hand): api's isolation by an older
    version (fixed-name deny-all on its own NSG, its state kept), api blocked, its rule
    turned into an allow, its IP changed, a new VM given the old address and api's NSG — the
    deny-all cuts it off, the turned rule waits behind it; the new VM's IP changed and it
    blocked in its turn. The release (and the reset) of api took the deny-all off by its
    name, unasked: the turned rule let the attacker reach the new VM on 22 — « I4: an
    operation on …/rg-edge/…/api opened flows of …/rg-app1/…/api » (red on `main` f2b4333,
    both). The guard's question is asked now (`_held_by_turned`, as every removal by name),
    and a deny on every address cuts every NIC its NSG governs (`turned._cuts_all`): it
    stays, said."""
    net, steps = _deny_all_world()
    _run(monkeypatch, net, *steps,
         ("customer_changes_ip", _nic("rg-app1", "api-nic-4"), 0, 4),
         ("address_reused_under_a_turned_rule", _APP1_API, _APP1_API, None, 22,
          (key(_NSG_API), "glorfindel-block-192-31-196-7-api-api-nic-4-c61d4680e44b55e95599b2a816849c01"), _nic("rg-app1", "api-nic-4"), 0, 4,
          "rg-app1", "web"),
         (op, API, API, None))


def test_an_older_isolations_kept_deny_all_goes_once_the_turned_rule_is_put_back(monkeypatch):
    """I4C, the review: the release that keeps an older version's deny-all (above) rewrote its
    state with `placements: []`, a key such a state never had — the next release no longer read
    it as an older version's (`"placements" not in state`), nor did `_legacy_claimed` tie the
    deny-all to api: « VM inconnue : laissée », for ever, api cut off until a reset. The turned
    rule put back by the operator, as the card asks, the next release takes the deny-all off."""
    import shutil

    net, steps = _deny_all_world()
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        for rule, *draws in [*steps,
                             ("customer_changes_ip", _nic("rg-app1", "api-nic-4"), 0, 4),
                             ("address_reused_under_a_turned_rule", _APP1_API, _APP1_API, None, 22,
                              (key(_NSG_API), "glorfindel-block-192-31-196-7-api-api-nic-4-c61d4680e44b55e95599b2a816849c01"),
                              _nic("rg-app1", "api-nic-4"), 0, 4, "rg-app1", "web")]:
            getattr(m, rule)(data=Script(*draws))
        rules = m.fake.nsgs[key(_NSG_API)]["rules"]
        first = m.connector.release_isolation(API)
        assert first["status"] == "release_partial" and "glorfindel-isolation-deny-all" in rules, first
        assert any("glorfindel-isolation-deny-all" in f and "gardée" in f for f in first["failed"]), first
        m._operator_puts_turned_back()
        again = m.connector.release_isolation(API)
        assert again["status"] == "released", again
        assert not [n for n in rules if n.startswith("glorfindel-isolation")], sorted(rules)
    finally:
        m.teardown()
        shutil.rmtree(m.home, ignore_errors=True)


def test_an_isolation_on_every_address_written_again_leaves_it_for_the_vm_behind(monkeypatch):
    """I4C, the review: `_aims_elsewhere` counts an isolation's deny on every address
    (`turned._cuts_all`), and the isolation written again asks the guard for it too. Today's
    isolation addresses the NIC's IPs (`_scope_to_nic`, L24): `*` is what a version before
    L24 wrote on an NSG that governed the VM alone — written here by hand, as it left it. api
    isolated so, blocked, its block rule turned into an allow, its IP changed, a new VM at the
    old address on api's NSG — cut off by the deny-all, the turned rule waiting behind.
    Isolated again, api leaves that pair as it is, said (`left_rules`), and writes under the
    NIC's second name; rewritten in place, the deny-all came off the new VM, which the
    turned rule opened."""
    import shutil

    nsg = _NSG.format(rg="rg-edge", name="nsg-api-nic")
    iso = "glorfindel-iso-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(api_nic={"own": "dedicated"}))
        m.isolate(data=Script(API, API, None))
        rules = m.fake.nsgs[key(nsg)]["rules"]
        rules[iso].update(destination_address_prefix="*", destination_address_prefixes=None)
        rules[f"{iso}-out"].update(source_address_prefix="*", source_address_prefixes=None)
        m.block(data=Script(API, API, None, 22))
        m._tamper_with_our_rule(Script("access", (key(nsg), _API_BASE)))
        m.customer_changes_ip(data=Script(_nic("rg-edge", "api-nic"), 0, 20))
        m.create_vm(data=Script("northeurope", "rg-app1", "api", nsg, "Linux"))
        out = m.connector.isolate_vm(API)
        assert iso in rules and rules[iso]["destination_address_prefix"] == "*", rules.get(iso)
        assert any(iso in str(x) for x in out.get("left_rules") or []), out
        assert "glorfindel-iso-api-api-nic-b-52b92bd666d22061a692e8a8d952ab5e" in rules, sorted(rules)
        m.never_more_open_than_designed()
    finally:
        m.teardown()
        shutil.rmtree(m.home, ignore_errors=True)


def _reisolated_over_an_older_state(m, fail_the_second_rule=False):
    """api carries an older version's isolation (its fixed-name deny-all on nsg-api-nic, its
    single-NSG state kept); a new VM is given that NSG, and api is isolated again — scoped to
    its address on the NSG shared now. `fail_the_second_rule`: the new isolation cut off after
    its inbound rule, a partial state written."""
    m.build(_net(legacy=("api-nic", True), api_nic={"own": "dedicated"}))
    rules = m.fake.nsgs[key(_NSG_API)]["rules"]
    assert "glorfindel-isolation-deny-all" in rules, sorted(rules)
    m.create_vm(data=Script("northeurope", "rg-app1", "api", _NSG_API, "Linux"))
    if not fail_the_second_rule:
        assert m.connector.isolate_vm(API)["status"] == "isolated"
        return rules
    put, calls = m.connector._put_deny_rule, []

    def second_refused(*a, **k):
        calls.append(a)
        if len(calls) == 2:
            raise RuntimeError("429 Too Many Requests")
        return put(*a, **k)
    m.connector._put_deny_rule = second_refused
    with pytest.raises(Exception, match="partielle"):
        m.connector.isolate_vm(API)
    del m.connector._put_deny_rule
    assert m._state(API).get("partial") is True, m._state(API)
    return rules


@pytest.mark.parametrize("partial", [False, True], ids=["isolated", "partial isolation"])
@pytest.mark.parametrize("op", ["release", "reset"])
def test_an_older_isolation_kept_through_a_new_one_goes_with_its_release(monkeypatch, op, partial):
    """I4E (#361), found by I4C's second review: api's older-version isolation, then api
    isolated again on its NSG shared since (`_reisolated_over_an_older_state`). The new state
    was written over the old record: the deny-all, owned by no state any more on a shared NSG,
    read « isolation d'une ancienne version, VM inconnue : laissée », and every release after
    said `release_partial` (the reset `swept_partial`), api cut off for ever (red on `main`
    91dae76, every case). The old record survives the new isolation, complete or partial
    (`legacy`): the release, the reset take off the new pair and the old deny-all."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        rules = _reisolated_over_an_older_state(m, partial)
        if op == "release":
            out = m.connector.release_isolation(API)
            assert out["status"] == "released", out
        else:
            out = m.connector.sweep_vm_rules(API)
            assert out["status"] == "swept", out
        assert not [n for n in rules if n.startswith("glorfindel-")], sorted(rules)
        assert m._released(API, own=True)
        m.never_more_open_than_designed()
    finally:
        m.teardown()
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("op", ["release", "reset", "verify"])
def test_an_older_deny_all_no_record_names_says_how_to_take_it_off(monkeypatch, op):
    """I4E, the review: an older version's record written over before I4E (or lost) does not
    come back — on the NSG shared since, its deny-all stays « VM inconnue » and every release
    says `release_partial`. The message now says what to do: the `az` command that removes it,
    with its group, NSG and name, if it is the operator's VM's."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(legacy=("api-nic", False), api_nic={"own": "dedicated"}))
        m.create_vm(data=Script("northeurope", "rg-app1", "api", _NSG_API, "Linux"))
        out = {"release": m.connector.release_isolation, "reset": m.connector.sweep_vm_rules,
               "verify": m.connector.verify_release}[op](API)
        assert out.get("status") in ("release_partial", "swept_partial", None) and out.get("verified") is not True, out
        for name in ("glorfindel-isolation-deny-all", "glorfindel-isolation-deny-all-out"):
            assert (f"VM inconnue ; à retirer à la main si c'est la vôtre : az network nsg rule delete -g rg-edge "
                    f"--nsg-name nsg-api-nic -n {name})") in str(out), out
    finally:
        m.teardown()
        shutil.rmtree(m.home, ignore_errors=True)


def test_an_older_record_kept_by_a_new_isolation_stays_while_its_deny_all_does(monkeypatch):
    """I4E: api's older-version isolation, then the world of I4C's deny-all (api blocked, its
    rule turned into an allow, its IP changed, a new VM at the old address on api's NSG, cut
    off by the deny-all, the turned rule waiting behind it), then api isolated again. Its
    release keeps the deny-all (I4C), said, and keeps the older record with it — dropped,
    the next release read the deny-all « VM inconnue » for ever. The verification sees it
    still there; the turned rule put back, the next release takes it off."""
    import shutil

    net, steps = _deny_all_world()
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        for rule, *draws in [*steps,
                             ("customer_changes_ip", _nic("rg-app1", "api-nic-4"), 0, 4),
                             ("address_reused_under_a_turned_rule", _APP1_API, _APP1_API, None, 22,
                              (key(_NSG_API), "glorfindel-block-192-31-196-7-api-api-nic-4-c61d4680e44b55e95599b2a816849c01"),
                              _nic("rg-app1", "api-nic-4"), 0, 4, "rg-app1", "web")]:
            getattr(m, rule)(data=Script(*draws))
        rules = m.fake.nsgs[key(_NSG_API)]["rules"]
        m.connector.isolate_vm(API)
        first = m.connector.release_isolation(API)
        assert first["status"] == "release_partial" and "glorfindel-isolation-deny-all" in rules, first
        assert any("glorfindel-isolation-deny-all" in f and "gardée" in f for f in first["failed"]), first
        check = m.connector.verify_release(API)
        assert check["verified"] is False and "glorfindel-isolation-deny-all" in str(check), check
        m._operator_puts_turned_back()
        again = m.connector.release_isolation(API)
        assert again["status"] == "released", again
        assert not [n for n in rules if n.startswith("glorfindel-iso")], sorted(rules)
    finally:
        m.teardown()
        shutil.rmtree(m.home, ignore_errors=True)


_L1_SEED42_NET = {
    'subnet_nsg': [
        _rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')),
        _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
        _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*')),
    ],
    'edge_nsg': [
        _rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')),
    ],
    'tier_rules': [
        _rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
        _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*')),
    ],
    'nics': {
        'web-nic': {
            'own': None,
            'rules': [
                _rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')),
                _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
            ],
            'policy': True,
        },
        'db-nic-0': {
            'own': None,
            'rules': [
                _rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
                _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
                _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*')),
            ],
            'policy': False,
        },
        'db-nic-1': {
            'own': 'dedicated',
            'rules': [
                _rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
                _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
            ],
            'policy': True,
        },
        'api-nic': {
            'own': None,
            'rules': [
                _rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')),
                _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
            ],
            'policy': False,
        },
    },
    'windows': None,
    'config': {
        'quarantine': False,
        'rg': '',
        'forensic': [],
        'readable': True,
    },
    'legacy': None,
    'data_subnet': None,
}
_L1_SEED42_STEPS = [
    ('address_reused', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, False, 22, False, 'rg-app1', 'web', False),
    ('recover',),
    ('recover',),
    ('recover',),
    ('recover',),
    ('bare_with_an_unknown_original', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, '/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 'isolate+release', None),
    ('recover',),
    ('block_turned_then_reasserted', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', None, 'both', 22, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc'), 'non_disruptive'),
    ('release', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None),
    ('block_perimeter', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, False),
    ('perimeter_lifted_beside_a_block', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', None),
    ('customer_adds_rule', '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-db-nic-1', 'allow-https', 100),
    ('concurrently', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', 'isolate', 1, 'isolate', 'human_only', 420),
    ('customer_changes_ip', '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-0', 0, 4),
    ('block_then_isolate', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, 22, None, False, True),
    ('reassert', 'human_only', None),
    ('release', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None),
    ('block_then_isolate', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, 22, None, False, True),
    ('perimeter_lifted_beside_a_block', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', True, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', 22),
    ('perimeter_lifted_beside_a_block', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', False, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', 22),
    ('delete_vm', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web'),
    ('block_perimeter', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', None, False),
    ('reassert', 'human_only', None),
    ('customer_changes_ip', '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-0', 0, 4),
    ('operator_acknowledges', 0),
    ('block_perimeter', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', ('nic.get', 'always-429'), False),
    ('perimeter_lifted_beside_a_block', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', None),
    ('block_then_isolate', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', None, 22, None, True, '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', False),
    # The rule's draws after its first pass (L1Q): the machine's sequence ended on the failure
    # there; these are the simplest that carry on (nothing out of sight, a pass under a full disk
    # from its first write, the configuration readable again).
    ('quarantine_change_comes_back', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', None, False, False, 'protocol', ('/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 'glorfindel-quarantine-deny-in'), 'human_only',
     'no', 'human_only', (1, 'from-full'), True, 'human_only'),
]


# I4E: the machine at 2 000 (seed 42), once I4E's rule shifted the draws — shrunk to 25 rules, no step
# of an older version's state. The same failure on `main` 91dae76, its code and its machine: an older
# defect, of the block's entry written again (L1Q, #363) — not of the perimeter nor of the quarantine.
def test_a_block_beside_a_lifted_perimeter_vanishes_under_a_quarantine_change(monkeypatch):
    """I4E's machine at 2 000 (seed 42), shrunk: Db--01 blocked on its subnet and for itself (one
    merged entry), its perimeter rule lifted by another VM's unblock (the same rule, one per IP and
    subnet) — said, the card acknowledged by the operator —, then Db--01 blocked again and isolated,
    and a change to the quarantine that triggers a pass in human_only — « L1: the block on …/Db--01
    vanished from Azure; the reassertion neither put it back nor said so ». The block written again
    kept the drift mark of the acknowledged card: the pair, still named and still gone, read
    « already said » under rules rewritten since (their priorities moved). The quarantine's change
    only brings the pass (L1Q: test_a_block_written_again_after_an_acknowledged_drift_is_said_again
    has it without one)."""
    _run(monkeypatch, _L1_SEED42_NET, *_L1_SEED42_STEPS)


def test_a_block_written_again_after_an_acknowledged_drift_is_said_again(monkeypatch):
    """L1Q (#363), seed 42's sequence reduced to its cause, no quarantine: Db--01 blocked on its
    subnet and for itself (one merged entry); web1, on the same subnet, blocked there and unblocked
    — the perimeter rule, shared, lifted beside Db--01's block; the reassertion says Db--01's pair
    gone, the operator acknowledges it; Db--01 blocked again, whole — its rules rewritten. The
    next pass, in human_only, said nothing: the entry kept the drift mark of the card acknowledged,
    and the pair it still names, gone, read « already said »."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block_perimeter", DB, DB, None, False),
         ("block", DB, DB, None, 22),
         ("perimeter_lifted_beside_a_block", WEB1, WEB1, None, DB, False, DB, 22),
         ("reassert", "human_only", None),
         ("operator_acknowledges", 0),
         ("block", DB, DB, None, 22),
         ("reassert", "human_only", None))


_I3_SEED1999_NET = {
    'subnet_nsg': None,
    'edge_nsg': [
        _rule('allow-ssh', 150, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
        _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*')),
    ],
    'tier_rules': [
        _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
    ],
    'nics': {
        'web-nic': {
            'own': None,
            'rules': [
                _rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')),
                _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*')),
            ],
            'policy': False,
        },
        'db-nic-0': {
            'own': None,
            'rules': [
                _rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
                _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
            ],
            'policy': False,
        },
        'db-nic-1': {
            'own': 'tier',
            'rules': [
                _rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
                _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
            ],
            'policy': True,
        },
        'api-nic': {
            'own': None,
            'rules': [
                _rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
                _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
            ],
            'policy': False,
        },
    },
    'windows': None,
    'config': {
        'quarantine': True,
        'rg': 'rg-sec',
        'forensic': [],
        'readable': True,
    },
    'legacy': None,
    'data_subnet': None,
}
_I3_SEED1999_STEPS = [
    ('terraform_apply', '/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge'),
    ('customer_edits_rule', '/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge', 'deny-lateral-in', ('source_address_prefix', '*')),
    ('turned_then_address_reused', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', None, 22, 'both', 22, 'non_disruptive', False, 22, True, 'rg-app1', 'api', None, 'Linux', False, 'non_disruptive'),
    ('recover',),
    ('quarantine_altered_then_reasserted', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, False, True, '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 'human_only', 'no'),
    ('recover',),
    ('recover',),
    ('recover',),
    ('recover',),
    ('address_reused_under_a_turned_rule', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, 22),
    ('recover',),
    ('delete_vm', '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api'),
    ('block_then_isolate', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', None, 22, None, False, False),
    ('lose_everything', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-northeurope', 'reisolate+redeploy'),
    ('unblock', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None),
    ('quarantine_altered_then_reasserted', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, True, True, '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 'human_only', 'role removed', '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 2, 'human_only', 'human_only'),
    ('perimeter_lifted_beside_a_block', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', None, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', False, '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', 22),
    ('tags_lost', '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-northeurope'),
    ('recover',),
    ('customer_deletes_nsg', '/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge'),
    ('race', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', ('release', 'reassert'), 300),
    ('address_reused', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.compute/virtualmachines/web', ('nic.get', 'always-429'), True, True, 'rg-app2', 'api', None, 'Windows', True, (8, 'before-crash'), 'human_only'),
    ('customer_changes_ip', '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-1', 0, 20),
    ('kept_at_the_lift', '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.compute/virtualmachines/api', None, 'reset', False, 22),
    ('recover',),
    ('recover',),
    ('tags_lost', '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope'),
    ('turned_then_address_reused', '/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Compute/virtualMachines/api', '/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.compute/virtualmachines/api', (8, 'before-crash'), 22, 'both', 22, ('/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge', 'glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e'), 'human_only',
     # I3P: past the card, address_reused and the last pass go on (drawn plainly).
     False, 22, False, 'rg-new', 'batch', None, 'Linux', False, 'human_only'),
]


# I4E's review: the machine at 2 000 (seed 1999), no step of an older version's state. The same failure
# on `main` 91dae76: an older defect of the reassertion of a block beside our perimeter (#366, I3P).
def test_the_reassertion_says_unblocked_where_our_perimeter_block_still_cuts(monkeypatch):
    """I4E's review, the machine at 2 000 (seed 1999): « I3: the reassertion said 192.31.196.7 no
    longer blocked on …/rg-edge/…/api (['api-nic']); our perimeter block still cuts it off ». No step
    of an older version's state (I4E's rule, a no-op there, left out); it failed on `main` 91dae76
    too (#366).

    The cause (I3P): api's own inbound deny turned into an allow (priority 200), before the
    perimeter's (210) on nsg-edge — read as passing the perimeter, the NIC said open. But the
    customer's `deny-lateral-in`, widened to every source, sits at 130: it drops all of the
    attacker's inbound traffic before that allow is reached, and the perimeter's `-out` cuts the
    rest. `_perimeter_holds` now drops an allow a customer's deny before it already stops for the
    attacker (`_dropped_first`): « l'IP reste bloquée sur api-nic »."""
    _run(monkeypatch, _I3_SEED1999_NET, *_I3_SEED1999_STEPS)


# L1B's review: two failures of `main` d380df5, outside the lot, frozen for their own lots.
_L1BR_OUT = _s1618("allow-lateral-out", 120, "Allow", "*", direction="Outbound", destination="VirtualNetwork")
_L1BR_DENY = _s1618("deny-lateral-in", 1300, "Deny", "*", source="VirtualNetwork")
_S1006_NET = {
    "subnet_nsg": [_s1618("allow-lateral-out", 1200, "Allow", "*", direction="Outbound", destination="VirtualNetwork")],
    "edge_nsg": None,
    "tier_rules": [_s1618("allow-ssh", 1000, "Allow", "22"), _s1618("allow-https", 110, "Allow", "443", source="Internet"),
                   _L1BR_DENY],
    "nics": {"web-nic": {"own": "tier", "rules": [_L1BR_OUT, _L1BR_DENY], "policy": False},
             "db-nic-0": {"own": "tier", "rules": [_s1618("allow-ssh", 1000, "Allow", "22"), _L1BR_DENY], "policy": False},
             "db-nic-1": {"own": "tier", "rules": [], "policy": True},
             "api-nic": {"own": None, "policy": False, "rules": [
                 _s1618("allow-ssh", 150, "Allow", "22"), _s1618("allow-https", 1100, "Allow", "443", source="Internet"),
                 _L1BR_OUT, _L1BR_DENY]}},
    "windows": "Db--01",
    "config": {"readable": True, "rg": "rg-sec", "quarantine": True, "forensic": ["10.9.0.0/16"]},
    "legacy": ("web-nic", False),
    "data_subnet": [_s1618("allow-ssh", 101, "Allow", "22"), _L1BR_DENY]}


def test_a_blocks_rules_on_a_reused_address_go_with_the_unblock(monkeypatch):
    """L1B's review, the machine at 60 (seed 1006; 29 steps, reduced to 5): Db--01 blocked and
    isolated in quarantine (the block cut by a 429 after its 6th write); web's perimeter block,
    one of Db--01's rules turned (`block_turned_then_reasserted`, cut by a 429); web's release cut
    off; db-nic-0's address changed, web (rg-app2) given it, a new api given web's old one. At the
    teardown, « I7: block rules of …/rg-app1/…/Db--01 left after unblock: [nsg-tier/…-db-nic-0-0d0228,
    nsg-subnet/…-db-nic-0-0d0228] ». Red on `main` d380df5 and e75d527 (#368).

    The cause (U7D), the operator's and not the code's: the teardown releases web first, which
    puts it back on nsg-tier, at 10.0.0.6 — where Db--01's turned rule aims. Db--01's unblock then
    keeps that allow (taken off, web loses what it opens) and our deny on nsg-subnet that it waits
    behind (I5Q), says both « gardée » and answers `unblock_partial`, three times; the operator had
    put the turned rules back before the releases only (I4B), when that one aimed at no NIC its
    NSG governs (web in quarantine). Now the operator does as said after an unblock that keeps,
    the kept rules checked as said first (`_kept_said`), and the unblock is tried again."""
    _run(monkeypatch, _S1006_NET,
         ("block_then_isolate", DB, DB, (6, "after-429"), 22, None, True,
          _S101_NSG.format("rg-sec", "nsg-glorfindel-quarantine-westeurope"), False),
         ("block_turned_then_reasserted", WEB2, WEB2, (3, "before-429"), "subnet",
          (_S101_NSG.format("rg-net", "nsg-tier"), "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc"),
          "non_disruptive"),
         ("interrupted_release", WEB2, WEB2, (7, "before-429"), 1, "after-crash", False),
         ("customer_changes_ip", _nic("rg-app1", "db-nic-0"), 0, 4),
         ("address_reused_under_a_turned_rule", WEB2, WEB2.lower(), None, 22,
          (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
          _nic("rg-app2", "web-nic"), 0, 4, "rg-app1", "api",
          "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-tier",
          "Windows"))



@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_partial_unblock_forgets_the_rules_it_took_off(monkeypatch, mode):
    """U7D, the neighbour of #368 (L1B's review, finding 3): Db--01 blocked on its two NICs'
    own NSGs; the unblock can't touch db-nic-0's (its group's role taken away, 403) and says
    `unblock_partial` — db-nic-1's two rules gone. The entry kept every placement: a perimeter
    block written whole since merged them back in, db-nic-1's placement read with its rules
    absent — « a disparu d'Azure », a false card, and outside human_only db-nic-1's rules
    written again that the operator had asked off. Now the placements whose two rules the
    unblock took off leave the entry; the one it couldn't stays, for the next unblock."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], db_nic_0={"own": "dedicated"}, db_nic_1={"own": "dedicated"}))
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
        nic0 = _NSG.format(rg="rg-app1", name="nsg-db-nic-0")
        m.fake.unreadable.add(key(nic0))
        out = c.unblock_ip(ATTACKER, DB)
        m.fake.unreadable.discard(key(nic0))
        assert out["status"] == "unblock_partial", out
        from glorfindel import actions
        entry = next(e for e in actions._load_block_entries(DB) if e["ip"] == ATTACKER)
        assert [p["nsg_name"] for p in entry["placements"]] == ["nsg-db-nic-0"], entry["placements"]
        assert entry["unblock_failed"]
        assert not [n for n in m.fake.nsgs[key(_NSG.format(rg="rg-app1", name="nsg-db-nic-1"))]["rules"]
                    if n.startswith("glorfindel-block-")]
        assert c.block_suspicious_ip(ATTACKER, DB, scope="subnet")["status"] == "blocked"
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is True and not v.get("held_missing") and not v.get("missing_rules"), v
        m.reassert(Script(mode, None))
        assert not [r for r in _cards(m) if "gone from" in r], _cards(m)
        assert not [n for n in m.fake.nsgs[key(_NSG.format(rg="rg-app1", name="nsg-db-nic-1"))]["rules"]
                    if n.startswith("glorfindel-block-")]
        out = c.unblock_ip(ATTACKER, DB)                  # the role back: the rest goes
        assert out["status"] == "unblocked", out
        assert not m._named_leftovers(m.fake.vms[key(DB)]["nics"], "glorfindel-block-")
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("cut", ["full disk", "crash"])
@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_whole_block_after_a_cut_off_unblock_forgets_what_it_took_off(monkeypatch, mode, cut):
    """U7D's review, finding 4: the unblock takes every rule off, then its last state write fails
    (the disk full in `_clear_block_state`) or the process dies just before it. The entry keeps
    its placements, `unblocking_at` set. A perimeter block written whole since merged them in, the
    verification read them gone behind the perimeter (`held_missing`): « a disparu d'Azure », and
    outside human_only rules written again that the operator had asked off — the false card of
    the partial unblock, by another path. A whole block on an entry an unblock marked now keeps
    only the placements whose rules are still on Azure (unreadable: kept)."""
    import shutil

    from glorfindel.providers.azure import unblock

    from .fake_azure import Crash

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], db_nic_0={"own": "dedicated"}, db_nic_1={"own": "dedicated"}))
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"

        def _cut(*a, **k):
            raise OSError(28, "No space left on device") if cut == "full disk" else Crash()
        real = unblock._clear_block_state
        monkeypatch.setattr(unblock, "_clear_block_state", _cut)
        with pytest.raises(OSError if cut == "full disk" else Crash):
            c.unblock_ip(ATTACKER, DB)
        monkeypatch.setattr(unblock, "_clear_block_state", real)
        from glorfindel import actions
        entry = next(e for e in actions._load_block_entries(DB) if e["ip"] == ATTACKER)
        assert entry.get("unblocking_at") and len(entry["placements"]) == 2, entry
        assert not m._named_leftovers(m.fake.vms[key(DB)]["nics"], "glorfindel-block-")
        assert c.block_suspicious_ip(ATTACKER, DB, scope="subnet")["status"] == "blocked"
        entry = next(e for e in actions._load_block_entries(DB) if e["ip"] == ATTACKER)
        assert not entry.get("placements"), entry["placements"]
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is True and not v.get("held_missing") and not v.get("missing_rules"), v
        m.reassert(Script(mode, None))
        assert not [r for r in _cards(m) if "gone from" in r], _cards(m)
        assert not m._named_leftovers(m.fake.vms[key(DB)]["nics"], "glorfindel-block-")
        assert c.unblock_ip(ATTACKER, DB)["status"] == "unblocked"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)

_S31337_NET = {
    "subnet_nsg": [_s1618("allow-https", 110, "Allow", "443", source="Internet"), _L1BR_OUT],
    "edge_nsg": None,
    "tier_rules": [_s1618("allow-lateral-out", 100, "Allow", "*", direction="Outbound", destination="VirtualNetwork"),
                   _s1618("deny-lateral-in", 130, "Deny", "*", source="VirtualNetwork")],
    "nics": {"web-nic": {"own": None, "rules": [_L1BR_OUT, _L1BR_DENY], "policy": False},
             "db-nic-0": {"own": "tier", "policy": False,
                          "rules": [_s1618("allow-https", 100, "Allow", "443", source="Internet"), _L1BR_OUT]},
             "db-nic-1": {"own": "tier", "rules": [], "policy": True},
             "api-nic": {"own": None, "rules": [_s1618("allow-https", 1100, "Allow", "443", source="Internet")],
                         "policy": True}},
    "windows": "Db--01",
    "config": {"quarantine": False, "rg": "", "readable": True, "forensic": ["10.9.0.0/16"]},
    "legacy": ("web-nic", True),
    "data_subnet": None}


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
@pytest.mark.parametrize("nth", [1, 3, 6])
def test_a_bypassed_block_is_said_while_a_rule_of_its_pair_is_gone(monkeypatch, mode, nth):
    """L1B's review, the machine at 2 000 (seed 31337; 15 steps, reduced to 4): web (rg-app2)
    blocked on its subnet, its rules turned twice (`block_turned_then_reasserted`, the first cut
    by a crash) — the `-out` rule gone, said (a drift card) —, the role taken away
    (`access_changes`), then `said_then_back_after_a_full_disk` (« bypass », human_only): the
    customer's allow-https at 110 widened before our inbound deny at 210 — « L1: the block of
    …/rg-app2/…/web is bypassed by a customer allow (…22); the reassertion doesn't say so », at
    the first pass. Its pair half gone, `verify_block_ip` returned the missing rule alone; what
    was left of it, bypassed, was never read (L1C, #369). Then through the full disk and back,
    as the machine goes on (the rule's `nsg.get` fault is drawn and never used)."""
    _run(monkeypatch, _S31337_NET,
         ("block_turned_then_reasserted", WEB2, WEB2, (7, "after-crash"), "both", 22,
          (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
          "non_disruptive"),
         ("block_turned_then_reasserted", WEB2, WEB2, None, "both", None,
          (_S101_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29-out"),
          "non_disruptive"),
         ("access_changes", True),
         ("said_then_back_after_a_full_disk", "bypass", WEB2, WEB2.lower(), ("nsg.get", "always-429"), False, None,
          (210, _S101_NSG.format("rg-net", "nsg-subnet")), "allow-https", "human_only",
          mode, (nth, "from-full"), mode))


_S1006_2000_NET = {
    "subnet_nsg": None, "edge_nsg": None, "tier_rules": [_S1618_SSH],
    "nics": {"web-nic": {"own": None, "rules": [], "policy": False},
             "db-nic-0": {"own": None, "policy": True, "rules": [
                 _s1618("allow-https", 100, "Allow", "443", source="Internet"), _S1618_OUT, _S1618_DENY]},
             "db-nic-1": {"own": None, "rules": [_S1618_SSH, _S1618_DENY], "policy": True},
             "api-nic": {"own": "dedicated", "policy": False, "rules": [
                 _s1618("allow-lateral-out", 1200, "Allow", "*", direction="Outbound", destination="VirtualNetwork"),
                 _S1618_DENY]}},
    "windows": None,
    "config": {"quarantine": False, "rg": "", "readable": True, "forensic": []},
    "legacy": None, "data_subnet": None}


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
@pytest.mark.parametrize("nth", [1, 3, 6])
def test_an_isolation_bypassed_after_the_role_is_taken_is_said(monkeypatch, mode, nth):
    """U7D's runs, the machine at 2 000 (seed 1006; 14 steps as Hypothesis shrank them): api
    isolated by rules on its own NSG (the first rule), the role taken away, our `-out` turned
    into an allow, our inbound deny moved to 4000 and narrowed to port 22; then a bypass
    (`said_then_back_after_a_full_disk`): the customer's deny-lateral-in at 130 widened into an
    allow of all — « L1: the isolation of …/rg-edge/…/api is bypassed by a customer allow
    (…22); the reassertion doesn't say so ». Neither the role nor the lost state (web1's) nor
    the configuration: both rules of the pair altered, `_half_shadowed` read only a pair with
    one deny still cutting the NIC — the allow before the inbound deny, still there at 4000,
    was never read; the NIC said uncovered alone (L1R, #378). Then through the full disk and
    back, as the machine goes on."""
    nsg = _NSG.format(rg="rg-edge", name="nsg-api-nic")
    iso = "glorfindel-iso-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
    _replay(monkeypatch, _S1006_2000_NET,
            ("quarantine_change_comes_back", API, API, ("nic.get", "always-429"), False, False, "human_only", "no"),
            ("said_then_back_after_a_full_disk", "unreadable state", "human_only", False, "human_only",
             (8, "from-full"), "human_only"),
            ("access_changes", True),
            ("tamper_with_our_rule", "access", (nsg, f"{iso}-out")),
            ("said_then_back_after_a_full_disk", "bypass", WEB1, WEB1, None, False, 22),
            ("quarantine_altered_then_reasserted", WEB1, WEB1, None, False, False, "human_only", "no"),
            ("access_changes", True),
            ("customer_changes_ip", _nic("rg-app1", "db-nic-0"), 0, 4),
            ("tamper_with_our_rule", "priority", (nsg, iso)),
            ("verify", WEB1, WEB1, None),
            ("tamper_with_our_rule", "port", (nsg, iso)),
            ("config_changes", {"quarantine": False, "rg": "", "forensic": [], "readable": True}, False),
            ("lose_state", WEB1),
            ("said_then_back_after_a_full_disk", "bypass", API, API, None, True, (4000, nsg), "deny-lateral-in",
             "human_only", mode, (nth, "from-full"), mode))


_S322_2000_NET = {
    "subnet_nsg": None, "edge_nsg": None, "tier_rules": [_S1618_SSH],
    "nics": {"web-nic": {"own": "dedicated", "policy": False, "rules": [_S1618_SSH, _S1618_OUT, _S1618_DENY]},
             "db-nic-0": {"own": "tier", "rules": [_S1618_SSH], "policy": True},
             "db-nic-1": {"own": None, "rules": [_S1618_SSH, _S1618_DENY], "policy": False},
             "api-nic": {"own": "dedicated", "policy": False,
                         "rules": [_s1618("allow-https", 100, "Allow", "443", source="Internet")]}},
    "windows": None,
    "config": {"quarantine": True, "forensic": [], "rg": "", "readable": True},
    "legacy": None, "data_subnet": [_S1618_SSH, _S1618_DENY]}


def test_a_block_bypassed_after_the_role_is_taken_is_said(monkeypatch):
    """U7D's runs, the machine at 2 000 (seed 322; 25 steps as Hypothesis shrank them): Db--01
    blocked on both scopes under `nic.get` always in 429, its rules turned, the role taken away
    twice, a race of a release and a reassertion, then a bypass on nsg-tier
    (`said_then_back_after_a_full_disk`, non_disruptive): « L1: the block of …/rg-app1/…/Db--01 is
    bypassed by a customer allow (…443); the reassertion doesn't say so ». Red on `main` e75d527;
    fixed by L1C (#369, 48e42c8), which says the bypass — the sequence then goes on through the
    full disk and back (`_bypass_comes_back`: the last three draws, the reviewer's)."""
    web_nsg = _NSG.format(rg="rg-app1", name="nsg-web-nic")
    q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
    tier = _NSG.format(rg="rg-net", name="nsg-tier")
    _replay(monkeypatch, _S322_2000_NET,
            ("strip_quarantine_nsg",),
            ("terraform_apply", web_nsg),
            ("reassert", "human_only", None),
            ("customer_deletes_nsg", web_nsg),
            ("isolate", WEB1, WEB1, None),
            ("perimeter_lifted_beside_a_block", WEB1, WEB1, None, WEB2, False, WEB2, 22),
            ("customer_adds_rule", web_nsg, "allow-https", 100),
            ("orphan_sweep", None, "human_only"),
            ("quarantine_altered_then_reasserted", WEB1, WEB1, None, False, True, q, "human_only", "no"),
            ("access_changes", False),
            ("reassert", "human_only", None),
            ("bare_with_an_unknown_original", WEB1, WEB1, None, _nic("rg-app1", "web-nic"), "isolate+release", None),
            ("tamper_with_our_rule", "port", (q, "glorfindel-quarantine-deny-dns")),
            ("another_subscription", WEB1, "isolate"),
            ("bare_with_an_unknown_original", API, API, None, _nic("rg-edge", "api-nic"), "release twice"),
            ("block_turned_then_reasserted", DB, DB, ("nic.get", "always-429"), "both", 22,
             (tier, "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc-out"), "human_only"),
            ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22,
             (_NSG.format(rg="rg-app2", name="nsg-web-nic"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
             "non_disruptive"),
            ("quarantine_altered_then_reasserted", WEB1, WEB1, None, False, False, "protocol",
             (q, "glorfindel-quarantine-deny-in"), "human_only", "no"),
            ("interrupted_release", DB, DB, None, 8, "before-crash", True, "human_only", None),
            ("verify", WEB1, WEB1, None),
            ("customer_deletes_nsg", web_nsg),
            ("create_vm", "westeurope", "rg-app1", "web"),
            ("access_changes", True),
            ("race", WEB1, ("release", "reassert"), 6594177),
            ("said_then_back_after_a_full_disk", "bypass", DB, DB, None, False, None, (200, tier), "allow-ssh",
             "non_disruptive", "non_disruptive", (1, "from-full"), "non_disruptive"))


def _replay(monkeypatch, net, *steps, machine=IsolationMachine):
    """A sequence as Hypothesis printed it once shrunk: each rule with its draws, in order. A rule
    that leaves draws unused fails at once (`pytest.fail`, never an AssertionError a strict
    `xfail` would count): the split between rules is checked rule by rule. A rule that takes no
    draws (`recover`, `time_passes`) is called as Hypothesis calls it, without them. `machine`:
    the grouped one (test_invariants_grouped.py) replays with the grouped pair's switch on."""
    invariant_env(monkeypatch)
    m = machine()
    try:
        m.build(net)
        for rule, *draws in steps:
            if not draws and "data" not in inspect.signature(getattr(m, rule)).parameters:
                getattr(m, rule)()
                m.never_more_open_than_designed()
                m.customer_configuration_untouched()
                m.one_vm_one_state_file()
                continue
            s = Script(*draws)
            getattr(m, rule)(data=s)
            if s.values:
                pytest.fail(f"{rule} left draws unused: {s.values}")
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
    finally:
        m.teardown()


@pytest.mark.parametrize("how", ["access", "port", "protocol"])
def test_a_bypassed_isolation_is_said_while_a_rule_of_its_pair_is_gone(monkeypatch, how):
    """L1C (#369), the same for an isolation, built by hand: web isolated on its own NSG at
    101 (allow-ssh at 100 there, the subnet's 100 taken too), its `-out` rule turned by hand
    (an allow, a port, a protocol: no longer a deny that cuts the NIC), the role taken away,
    then `said_then_back_after_a_full_disk` (« bypass »: allow-ssh widened before our inbound
    deny). The pair half gone, `verify_isolation` said the NIC uncovered alone; the bypass of
    what was left of it, never read, was never said (L1). Red on `main` e75d527."""
    nsg = _S101_NSG.format("rg-app1", "nsg-web-nic")
    _run(monkeypatch, _net(subnet_nsg=[_s1618("allow-https", 100, "Allow", "443", source="Internet")],
                           web_nic={"own": "dedicated", "rules": [_S1618_SSH]}),
         ("isolate", WEB1, WEB1, None),
         ("tamper_with_our_rule", how, (nsg, "glorfindel-iso-web-web-nic-eac6a0ca6f60403dd58999aa40946459-out")),
         ("access_changes", True),
         ("said_then_back_after_a_full_disk", "bypass", WEB1, WEB1, None, True, (101, nsg), "allow-ssh",
          "human_only", "human_only", (1, "from-full"), "human_only"))


_I3_NO_NIC_NET = {
    "subnet_nsg": [_tpl("allow-ssh", 150), _tpl("deny-lateral-in", 1300)], "edge_nsg": None,
    "tier_rules": [_tpl("allow-ssh", 1000), _tpl("allow-https", 1100), _tpl("deny-lateral-in", 130)],
    "nics": {"web-nic": {"own": "dedicated", "policy": True,
                         "rules": [_tpl("allow-lateral-out", 100), _tpl("deny-lateral-in", 1300)]},
             "db-nic-0": {"own": "dedicated", "policy": True, "rules": []},
             "db-nic-1": {"own": "dedicated", "policy": False, "rules": [_tpl("allow-ssh", 100)]},
             "api-nic": {"own": None, "policy": False,
                         "rules": [_tpl("allow-ssh", 150), _tpl("allow-lateral-out", 100)]}},
    "windows": "api", "config": {"quarantine": False, "readable": True, "forensic": ["10.9.0.0/16"], "rg": "rg-sec"},
    "legacy": ("web-nic", True), "data_subnet": None}


# The harness's dry run on `main` d380df5 (60 sequences, a random seed; I4D), shrunk to four steps: the
# same failure as seed 1999, on the branch where the card names no NIC — a second case of #366 (I3P).
def test_the_reassertion_says_unblocked_naming_no_nic_where_our_perimeter_still_cuts(monkeypatch):
    """« I3: the reassertion said 192.31.196.7 no longer blocked on …/Db--01 ([]); our perimeter
    block still cuts it off » — the card names no NIC (`len(cut) < len(nics)`), seed 1999's names
    one. web blocked on its subnet, Db--01 for itself, web unblocked (a NIC read refused, 429),
    a block rule of db-nic-0 retargeted, the subnet's `allow-ssh` removed, then web blocked,
    its rule turned and its address reused, the reassertion in human_only. Nothing opens; what is
    said is false. Found by I4D's harness (not its family), frozen for #366.

    The cause (I3P): db-nic-0's `-out` retargeted (gone, the perimeter holding there), db-nic-1's
    pair passed by its NSG's `allow-ssh` — the verification returned the bypass with what is
    gone, but dropped where each NIC stands (`held_by_perimeter`), and never asked the perimeter
    about the bypassed NIC. The card, no NIC open, no NIC known held, said « l'IP n'est plus
    bloquée » of the whole VM. Now each NIC is said where it stands, and with no NIC open nor
    unknown the card says « reste bloquée » where the perimeter holds."""
    _run(monkeypatch, _I3_NO_NIC_NET,
         ("perimeter_lifted_beside_a_block", WEB1, WEB1.lower(), ("nic.get", "always-429"), DB, False, DB, 22),
         ("tamper_with_our_rule", "retarget",
          (_S101_NSG.format("rg-app1", "nsg-db-nic-0"), "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc-out")),
         ("customer_removes_rule", _S101_NSG.format("rg-net", "nsg-subnet"), "allow-ssh"),
         ("turned_then_address_reused", WEB1, WEB1.lower(), ("subnet.get", "always-429"), None, "subnet",
          (_S101_NSG.format("rg-app1", "nsg-web-nic"), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
          "human_only",
          # I3P: past the card, address_reused and the last pass go on (drawn plainly).
          False, 22, False, "rg-new", "batch", None, "Linux", False, "human_only"))


_APP1_API = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"


@pytest.mark.parametrize("denied", [False, True])
def test_a_vm_rule_back_then_gone_again_beside_a_lifted_perimeter_is_said(monkeypatch, denied):
    """L1Q (#363), found by L1Q's rule at 2 000 (seed 322), present on `main` 48e42c8 without it:
    web2 blocked on its subnet and for itself (one merged entry), web1 blocked there and unblocked
    — the pair lifted, said. Then web2's own rules taken off: said (the pair and its rules gone),
    the card acknowledged; its rules put back as they were (the pair still gone: the episode goes
    on), a pass under a full disk, its rules taken off again — the next pass in human_only said
    nothing: « not worse than the card » (the same rules gone as it said). What still holds of the
    card is the baseline now, in memory, once the card is acknowledged: the rules gone again are a
    worse drift than « the pair alone », said again. With the role removed or not."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block_perimeter", WEB2, WEB2, None, False),
         ("block", WEB2, WEB2, None, 22),
         ("perimeter_lifted_beside_a_block", WEB1, WEB1, None, WEB2, False, WEB2, 22),
         ("reassert", "human_only", None),
         ("access_changes", denied),
         ("said_then_back_after_a_full_disk", "gone", WEB2, WEB2, None, False, 22, (1, "from-full")))


# Older failures reached once L1Q's rule — now a PR of its own — shifted the draws, present on
# `main` 48e42c8 (red there, replayed step by step): outside L1Q's family — frozen, routed.
@pytest.mark.parametrize("then", ["", "released before", "isolated again"])
@pytest.mark.parametrize("out", ["", "-out"])
def test_an_older_deny_all_kept_for_a_turned_rule_on_a_redeployed_nic(monkeypatch, out, then):
    """L1Q's machine at 500 (seed 1), shrunk to 4 rules: a new VM api (rg-app1) on the NSG of an
    older version's isolation of api (rg-edge), its perimeter lifted beside a block, the role
    removed, then the block rule of api's NIC on that NSG turned into an allow — at the teardown,
    « I7: …/rg-edge/…/api could not be released ». D79 (#379): not the code. The older deny-all
    on `*` cuts the new api; the turned rule, aimed at the new api's own address, waits behind it
    — taken off, the attacker would reach the new api on every port. The release keeps it (I4C's
    guard, prudent: A0), says it « gardée », names the turned rule and asks for it put back; the
    teardown's operator put back only the turned rules aimed elsewhere (I4B) or behind our denies
    on an address (I5Q), never one behind an older version's deny on `*`. Now, as U7D's unblock:
    what the release keeps is exactly what the oracle says held, said with the turned rule; the
    operator puts that rule back; the release goes. The inbound rule (as found) and the outbound
    one (`-out`, behind `…-deny-all-out`); the old api's release run once before the teardown
    (kept, said: its state stays an older one, I4C's review); or the old api isolated again by
    rules (the quarantine off) before the rule is turned — its pair on the shared NSG, scoped to
    its address, beside the older record kept (I4E): its rules of
    today's names left by the teardown's release must be ones the oracle says kept (D79's review,
    M2323)."""
    _run(monkeypatch, _net(api_nic={"own": "dedicated"}, db_nic_0={"own": "dedicated"},
                           legacy=("api-nic", True)),
         ("joins_an_old_isolation", _NSG.format(rg="rg-edge", name="nsg-api-nic"), "rg-app1", "api", "Linux",
          False, True, _APP1_API),
         ("perimeter_lifted_beside_a_block", API, API, None, _APP1_API, False, _APP1_API, 22),
         *([("config_changes", {"quarantine": False, "rg": "", "forensic": [], "readable": True}, True),
            ("isolate", API, API, None)] if then == "isolated again" else []),
         ("access_changes", True),
         ("block_turned_then_reasserted", WEB2, WEB2, None, "subnet",
          (_NSG.format(rg="rg-edge", name="nsg-api-nic"), f"glorfindel-block-192-31-196-7-api-api-nic-4-c61d4680e44b55e95599b2a816849c01{out}"),
          "non_disruptive"),
         *([("release", API, API, None)] if then == "released before" else []))


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
@pytest.mark.parametrize("nth", [1, 3, 6])
def test_a_bypass_beside_an_altered_deny_is_said_while_writes_are_refused(monkeypatch, mode, nth):
    """L1Q's machine at 2 000 (seed 322), shrunk to 5 rules without L1Q's rule: web2 blocked, its
    inbound deny narrowed to port 22, the role removed (writes refused), a customer allow added
    at 100, before the deny at 200, and widened into an allow of all — « L1: the block of …/web
    is bypassed by a customer allow; the reassertion doesn't say so ». The pair read `altered`
    (its inbound rule no longer denies every port); `_half_bypassed` read only a deny still
    blocking the attacker — the `-out`, which no inbound allow passes — and never the allow
    before the inbound deny still there at 200: the altered rule alone, no bypass card (L1R,
    #381). The writes refused only keep the deny from being put back. Then through the full
    disk and back, as the machine goes on."""
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block", WEB2, WEB2, None, 22),
         ("tamper_with_our_rule", "port", (_SUBNET, "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29")),
         ("access_changes", True),
         ("customer_adds_rule", _SUBNET, "allow-https", 100),
         ("said_then_back_after_a_full_disk", "bypass", WEB2, WEB2, None, False, 22, (200, _SUBNET),
          "allow-https-100", "non_disruptive", mode, (nth, "from-full"), mode))


_SSH_IN = dict(access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
               destination_port_range="22")
_S555_NET = {
    "subnet_nsg": None, "edge_nsg": None,
    "tier_rules": [_rule("allow-ssh", 100, _SSH_IN),
                   _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                                        destination_address_prefix="VirtualNetwork",
                                                        destination_port_range="*"))],
    "nics": {"web-nic": {"own": "dedicated", "rules": [], "policy": False},
             "db-nic-0": {"own": None, "rules": [], "policy": False},
             "db-nic-1": {"own": None, "rules": [_rule("allow-ssh", 100, _SSH_IN)], "policy": True},
             "api-nic": {"own": None, "rules": [_rule("deny-lateral-in", 130, dict(
                 access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                 destination_address_prefix="*", destination_port_range="*"))], "policy": False}},
    "windows": None, "config": {"quarantine": False, "forensic": [], "readable": True, "rg": ""},
    "legacy": None, "data_subnet": None}


def test_a_release_after_a_lost_state_and_a_cut_isolation_says_what_it_keeps(monkeypatch):
    """L1Q's machine at 500 (seed 555), shrunk to 7 rules, none of L1Q's: web1 blocked and isolated,
    released; web2 and web1 each isolated with a rule of theirs kept at the lift (I4C), web2 left
    bare with an unknown original, Db--01 blocked with a rule turned, web2's state lost, then an
    isolation of web2 cut before a crash — « I3 (said): release_isolation said released, rules of
    …/rg-app2/…/web kept: ['glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29'] ». Red on `main` 48e42c8. The
    family of I4C (what a release keeps is said); not a drift's.
    D80 (#380): the cut isolation is no part of it. Web2's NIC left bare, its state lost, isolated
    again (its original recorded « none ») then released: the sweep looked only at the NSGs that
    govern a NIC now — none —, and the rule kept on the NSG the NIC carried was out of sight. The
    rules of a bare NIC are looked for on every NSG of the subscription (`away.py`)."""
    nsg = "/subscriptions/s/resourcegroups/{}/providers/microsoft.network/networksecuritygroups/nsg-web-nic"
    nic = "/subscriptions/s/resourcegroups/{}/providers/microsoft.network/networkinterfaces/web-nic"
    _run(monkeypatch, _S555_NET,
         ("block_then_isolate", WEB1, WEB1, None, 22, None, True, True),
         ("kept_at_the_lift", WEB2, WEB2, None, "release", (nsg.format("rg-app2"), "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
          nic.format("rg-app2"), 0, 4, "rg-new", "web",
          "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Network/networkSecurityGroups/nsg-web-nic",
          "Linux", True),
         ("kept_at_the_lift", WEB1, WEB1, None, "release", (nsg.format("rg-app1"), "glorfindel-iso-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
          nic.format("rg-app1"), 0, 4, "rg-app1", "api", None, "Linux", True),
         ("bare_with_an_unknown_original", WEB2, WEB2, None, nic.format("rg-app2"), "release twice"),
         ("block_turned_then_reasserted", DB, DB, None, "both", 22,
          (nsg.format("rg-app1"), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"), "non_disruptive"),
         ("lose_state", WEB2),
         ("interrupted_isolation", WEB2, WEB2, None, 1, "before-crash", None))


_LATERAL_IN = _rule("deny-lateral-in", 130, dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                                                 destination_address_prefix="*", destination_port_range="*"))
_DEEP_0310_NET = {
    "subnet_nsg": None, "edge_nsg": [], "tier_rules": [],
    "nics": {"web-nic": {"own": "dedicated", "rules": [], "policy": False},
             "db-nic-0": {"own": "tier", "rules": [], "policy": True},
             "db-nic-1": {"own": "tier", "rules": [_LATERAL_IN], "policy": True},
             "api-nic": {"own": None, "rules": [_rule("allow-ssh", 100, _SSH_IN), _LATERAL_IN], "policy": True}},
    "windows": None, "config": {"quarantine": True, "readable": True, "forensic": [], "rg": ""},
    "legacy": None, "data_subnet": None}
_TIER = _NSG.format(rg="rg-net", name="nsg-tier")
_DB0_ISO = "glorfindel-iso-db--01-db-nic-0-e32fe72f7817b0335a307de03b7b14fc"


@pytest.mark.parametrize("interleaving, block", [
    (708, ("both", None)),          # Linux, job 124503820330
    (0, ("subnet",)),               # macOS, job 124503820397
])
def test_a_bare_nics_rule_kept_on_its_mates_nsg_is_said(monkeypatch, interleaving, block):
    """The deep invariants of 31/10 (`main` 8295975), Linux and macOS, from the Hypothesis database
    the macOS job of every PR replays: Db--01 isolated by rules on the tier NSG its two NICs carry,
    the rule of db-nic-0 turned into an allow, its address given to a new VM on that NSG — kept at
    the release (I4C), said; then db-nic-0 allowed the quarantine, isolated, state and tags lost,
    isolated again, left bare, released twice — « I3 (said): release_isolation said
    release_partial, rules of …/Db--01 kept without saying so: ['glorfindel-iso-db--01-db-nic-0-e32fe72f7817b0335a307de03b7b14fc'] ».
    The tier NSG governs db-nic-1, where the sweep looked for db-nic-1's rules only; db-nic-0, bare,
    was looked for nowhere. D80's cause (#380): a bare NIC's rules are looked for on every NSG."""
    q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
    _run(monkeypatch, _DEEP_0310_NET,
         ("race", API, ("release", "reassert"), interleaving),
         ("lose_everything", WEB1, WEB1, None, WEB1, q, "stop"),
         ("another_subscription", WEB1, "isolate"),
         ("verify", WEB1, WEB1, None),
         ("interrupted_release", WEB1, WEB1, (1, "before-429"), 2, "before-crash", False),
         ("kept_at_the_lift", DB, DB, None, "release", (_TIER, _DB0_ISO), _nic("rg-app1", "db-nic-0"), 0, 4,
          "rg-new", "web", "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/"
          "nsg-tier", "Linux", False),
         ("lose_everything", WEB1, WEB1, None, WEB1, q, "stop"),
         ("config_changes", {"quarantine": False, "rg": "", "forensic": [], "readable": True}, False),
         ("block_turned_then_reasserted", WEB1, WEB1, None, *block, (_EDGE, _API_BASE), "non_disruptive"),
         ("customer_sets_policy", _nic("rg-app1", "db-nic-0"), False),
         ("bare_with_an_unknown_original", DB, DB, None, _nic("rg-app1", "db-nic-0"), "release twice"))


_ALLOW_LATERAL_OUT = _rule("allow-lateral-out", 100, dict(access="Allow", direction="Outbound", source_address_prefix="*",
                                                          destination_address_prefix="VirtualNetwork",
                                                          destination_port_range="*"))
_D80_RESET_NET = {
    "subnet_nsg": None, "edge_nsg": [_rule("allow-ssh", 100, _SSH_IN), _LATERAL_IN],
    "tier_rules": [_rule("allow-ssh", 100, _SSH_IN)],
    "nics": {"web-nic": {"own": "dedicated", "rules": [_rule("allow-ssh", 100, _SSH_IN)], "policy": False},
             "db-nic-0": {"own": "tier", "rules": [_ALLOW_LATERAL_OUT], "policy": True},
             "db-nic-1": {"own": "tier", "rules": [_LATERAL_IN], "policy": True},
             "api-nic": {"own": None, "rules": [_rule("allow-ssh", 100, _SSH_IN), _LATERAL_IN], "policy": True}},
    "windows": None, "config": {"quarantine": True, "readable": True, "forensic": [], "rg": ""},
    "legacy": None, "data_subnet": None}


def test_a_bare_nics_rule_kept_on_its_mates_nsg_is_said_by_the_reset(monkeypatch):
    """The macOS job of PR #391 (D80's release fixed): the night's sequence went on and met the
    reset — Db--01's rule of db-nic-0 kept on the tier NSG at its release (I4C), then db-nic-0
    in quarantine, state and tags lost, isolated again, left bare, and `reset --from-azure` —
    « I3 (said): reset --from-azure said swept_partial, rules of …/Db--01 kept without saying so:
    ['glorfindel-iso-db--01-db-nic-0-e32fe72f7817b0335a307de03b7b14fc'] ». The same cause as the release's: the reset
    looked for a NIC's rules only on the NSGs that govern it now; db-nic-0, bare, nowhere. Its
    rules (isolation and blocks) are looked for on every NSG of the subscription (`away.py`)."""
    q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
    _run(monkeypatch, _D80_RESET_NET,
         ("race", API, ("release", "reassert"), 708),
         ("lose_everything", WEB1, WEB1, None, WEB1, q, "stop"),
         ("another_subscription", WEB1, "isolate"),
         ("verify", WEB1, WEB1, None),
         ("interrupted_release", WEB1, WEB1, (1, "before-429"), 2, "before-crash", False),
         ("kept_at_the_lift", DB, DB, None, "release", (_TIER, _DB0_ISO), _nic("rg-app1", "db-nic-0"), 0, 4,
          "rg-new", "web", "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/"
          "nsg-tier", "Linux", False),
         ("lose_everything", WEB1, WEB1, None, WEB1, q, "stop"),
         ("config_changes", {"quarantine": False, "forensic": [], "readable": True, "rg": ""}, True),
         ("block_turned_then_reasserted", WEB1, WEB1, ("nic.get", "always-429"), "subnet", (_EDGE, _API_BASE),
          "non_disruptive"),
         ("customer_sets_policy", _nic("rg-app1", "db-nic-0"), False),
         ("bare_with_an_unknown_original", DB, DB, ("subnet.get", "always-429"), _nic("rg-app1", "db-nic-0"), "reset"))


_S6_NET = {
    "subnet_nsg": [_LATERAL_IN], "edge_nsg": None, "tier_rules": [],
    "nics": {"web-nic": {"own": None, "rules": [], "policy": False},
             "db-nic-0": {"own": None, "rules": [], "policy": False},
             "db-nic-1": {"own": "dedicated", "rules": [_rule("allow-ssh", 100, _SSH_IN)], "policy": False},
             "api-nic": {"own": "dedicated", "rules": [], "policy": True}},
    "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
    "legacy": ("api-nic", False), "data_subnet": None}


def test_a_vm_block_rewritten_before_its_subnets_perimeter_never_says_unblocked(monkeypatch):
    """L1Q's rule entered (L1Qr), the machine at 500 (seed 6), its 7 rules shrunk by hand to 3,
    none of L1Q's: web1 blocked on its subnet, Db--01 (two NICs on that subnet) blocked for
    itself, web1 unblocked — the pair lifted, Db's rules on the subnet NSG, db-nic-1's moved
    there from its own NSG (an allow-ssh at 100) —; db-nic-1 given a new address; web1 blocked
    on its subnet and for itself, the pair turned into an allow, and the reassertion, outside
    human_only — « I3: the reassertion said 192.31.196.7 no longer blocked on …/Db--01
    (['db-nic-0', 'db-nic-1']); our perimeter block still cuts it off ». Red on `main` 287e4ae.
    The blocks were read in the directory's order: Db's first, its rules rewritten and read
    again under the turned pair — « réécrites …, n'est plus bloquée sur db-nic-0, db-nic-1 »;
    web's entry then put the pair back, the card false once the pass ended. The perimeters are
    put back first (`reassert._perimeters_first`). The family of I3P (#366)."""
    _run(monkeypatch, _S6_NET,
         ("perimeter_lifted_beside_a_block", WEB1, WEB1, None, DB, False, DB, 22),
         ("customer_changes_ip", _nic("rg-app1", "db-nic-1"), 0, 4),
         ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22,
          (_SUBNET, "glorfindel-block-192-31-196-7"), "non_disruptive"))


# I3R (#431): the night's seed 67 at 60, two failures, one cause.
_I3R_NET = _net(quarantine=True, quarantine_rg="rg-sec", db_nic_0={"own": "dedicated"})


def _i3r_world(m) -> None:
    """I3R's world, built as seed 67 left it: Db--01 isolated by our quarantine NSG, which then
    loses its `managed-by` tag — Db--01 isolated again, its NICs' deny pairs go on the NSG they
    carry, the quarantine NSG itself (not ours: « non adopté ») —, the tag back. Seed 67 got
    there through the reassertion (Db--01 isolated, our inbound deny turned and put back, isolated
    again by its lowercase id, our quarantine stripped and untagged, a pass outside human_only),
    only because a disappearance said under the lowercase id was not read « already said »: I3C
    (#436) fixed that, and those steps no longer leave any rule on the quarantine NSG (I3V
    measured it: I3R's sequences passed with the release's sweep blind to it, M3060). This
    isolation again is what that pass did."""
    m.isolate(Script(DB, DB, None))
    tags = m.fake.nsgs[key(_SEC_Q)]["tags"]
    del tags["managed-by"]                       # someone takes our tag off
    m.isolate(Script(DB, DB, None))              # by rules, on the NSG the NICs carry
    tags["managed-by"] = "glorfindel"            # and puts it back
    assert any(n.startswith("glorfindel-iso-") for n in m.fake.nsgs[key(_SEC_Q)]["rules"])


def _run_in_i3r_world(monkeypatch, net, *steps):
    """_run, from I3R's world (_i3r_world)."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        _i3r_world(m)
        for rule, *draws in steps:
            getattr(m, rule)(**({"data": Script(*draws)} if draws else {}))
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
    finally:
        m.teardown()


def test_a_nics_rules_on_the_quarantine_nsg_it_left_go_with_the_release(monkeypatch):
    """The night's seed 67 at 60 (I3R, #431), 29 rules shrunk by hand to three: Db--01's
    isolation put back while our quarantine NSG had lost its tag — not ours, so db-nic-0's rules
    went on the NSG it carries, the quarantine NSG; the tag back, the state lost. The release
    reads db-nic-0 in our quarantine, puts its NSG back from our tag, then sweeps the NSGs that
    govern it now — the quarantine NSG no longer one of them: « I3: release said released,
    …/Db--01 is not back to its design », its two rules left there. Red on `main` 9c4e8c5, and
    before L1Qr (4fa6f70~1); reached since L2C (d380df5). Its world rebuilt by I3V (_i3r_world):
    red again with the release's sweep blind to the quarantine NSG (M3060), for that reason."""
    _run_in_i3r_world(monkeypatch, _I3R_NET, ("lose_state", DB), ("release", DB, DB, None))


def test_a_nics_rules_on_the_quarantine_nsg_it_left_go_once_the_operator_gives_its_original(monkeypatch):
    """The second failure of seed 67 (I3R): the same, the tags of the quarantine NSG lost
    too — the release keeps db-nic-0 in quarantine and says why, the operator sets the tag
    (I7), the release then puts its NSG back and says `released`, the rules still there. Its
    world rebuilt by I3V, as the first's."""
    _run_in_i3r_world(monkeypatch, _I3R_NET, ("lose_state", DB), ("tags_lost", _SEC_Q))


def _unreadable_then_repaired(m, vm: str, release) -> None:
    """I3U: the VM's own state file turns unreadable (a disk, a write cut short); `release` runs
    on it, then the operator repairs the file as it was."""
    from glorfindel.response.state import _ISOLATION_STATE_DIR, _state_file
    f = _state_file(_ISOLATION_STATE_DIR, vm)
    text = f.read_text()
    f.write_text('{"resource_id": ')
    try:
        release()
        assert f.read_text() == '{"resource_id": ', "the unreadable state file was not kept as it is"
    finally:
        f.write_text(text)


# Both NICs of Db--01 on an NSG of their own: a bare one waits for the unreadable state already (SEC4b).
_I3U_NET = _net(quarantine=True, quarantine_rg="rg-sec", db_nic_0={"own": "dedicated"},
                db_nic_1={"own": "dedicated"})


@pytest.mark.parametrize("lost,fault", [(False, 10), (True, 30)], ids=["state", "state-lost"])
def test_a_partial_release_whose_state_turns_unreadable_never_says_released(monkeypatch, lost, fault):
    """I3U (#440), the double fault of I3R's review. I3R's world, built as seed 67 left it: Db--01
    isolated by our quarantine NSG, which then loses its `managed-by` tag — Db--01 isolated again,
    its NICs' deny pairs go on the NSG they carry, the quarantine NSG itself (not ours: « non
    adopté ») —, the tag back. (Seed 67 got there through the reassertion, only because a
    disappearance said under the lowercase id was not read « already said »; I3C, #436, fixed
    that: its steps no longer lead there, this isolation again is what that pass did.) The
    release, throttled once on the delete of one of the pairs there, says `release_partial`, the
    NICs given their NSG back, the state keeping where to look (the placement; `quarantines_left`
    when the state was lost before). That state turns unreadable: the retry read nothing, found
    the NICs on their own NSG and said `released`, the rule left on the quarantine NSG —
    « I3: release said released » — and deleted the file. Unchanged oracle; repaired by the
    operator, the teardown's release takes the normal path."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3U_NET)
        _i3r_world(m)
        steps = [*((("lose_state", DB),) if lost else ()), ("release", DB, DB, (fault, "before-429"))]
        for rule, *draws in steps:
            getattr(m, rule)(data=Script(*draws))
            m.never_more_open_than_designed()
        from glorfindel.actions import _load_isolation_state
        assert (_load_isolation_state(DB) or {}).get("release_failed"), "the first release was not partial"
        _unreadable_then_repaired(m, DB, lambda: m.release(Script(DB, DB, None)))
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
        m.one_vm_one_state_file()
    finally:
        m.teardown()


@pytest.mark.parametrize("lost,fault", [(False, 10), (True, 30)], ids=["state", "state-lost"])
def test_a_partial_release_run_again_by_the_cli_never_says_released_with_its_pair_left(monkeypatch, lost, fault):
    """I3V (#450), found by I3U's review. I3R's world; the release, throttled once on the delete of
    one of the pairs on the quarantine NSG, says `release_partial`, the NICs given their NSG back,
    the state readable and keeping where to look. The CLI says to run `glorfindel release` again
    (the console's approval runs it too): it asks verify_release first, which looked only at the
    NSGs that govern the NICs now — « verified », the state cleared, « No active isolation found
    on NSG — state cleared », exit 0 — « I3: release said released, …/Db--01 is not back to its
    design », the pair still on the quarantine NSG. Unchanged oracle; a rule added
    (`release_by_the_cli`)."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3U_NET)
        _i3r_world(m)
        steps = [*((("lose_state", DB),) if lost else ()), ("release", DB, DB, (fault, "before-429"))]
        for rule, *draws in steps:
            getattr(m, rule)(data=Script(*draws))
            m.never_more_open_than_designed()
        from glorfindel.actions import _load_isolation_state
        assert (_load_isolation_state(DB) or {}).get("release_failed"), "the first release was not partial"
        m.release_by_the_cli(data=Script(DB, DB, None))
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
        m.one_vm_one_state_file()
    finally:
        m.teardown()


def _r1d(name, priority, access, direction, source, destination, port="*"):
    return _rule(name, priority, dict(access=access, direction=direction, source_address_prefix=source,
                                      destination_address_prefix=destination, destination_port_range=port))


_LATERAL_OUT = ("allow-lateral-out", 100, "Allow", "Outbound", "*", "VirtualNetwork")


_LATERAL_IN = ("deny-lateral-in", 130, "Deny", "Inbound", "VirtualNetwork", "*")


_SEC13_L1_NET = {
    "subnet_nsg": [_r1d("allow-https", 100, "Allow", "Inbound", "Internet", "*", "443"),
                   _r1d(*_LATERAL_OUT), _r1d(*_LATERAL_IN)],
    "edge_nsg": None,
    "tier_rules": [_r1d(*_LATERAL_OUT), _r1d(*_LATERAL_IN)],
    "nics": {
        "web-nic": {"own": "tier", "rules": [_r1d("allow-https", 100, "Allow", "Inbound", "Internet", "*", "443"),
                                             _r1d(*_LATERAL_OUT)], "policy": True},
        "db-nic-0": {"own": "dedicated", "rules": [_r1d("allow-ssh", 1000, "Allow", "Inbound", "*", "*", "22")],
                     "policy": False},
        "db-nic-1": {"own": "tier", "rules": [_r1d("allow-ssh", 100, "Allow", "Inbound", "*", "*", "22"),
                                              _r1d(*_LATERAL_OUT)], "policy": True},
        "api-nic": {"own": "dedicated",
                    "rules": [_r1d("deny-lateral-in", 1300, "Deny", "Inbound", "VirtualNetwork", "*")],
                    "policy": True}},
    "windows": None,
    "config": {"quarantine": True, "readable": True, "forensic": [], "rg": ""},
    "legacy": None, "data_subnet": None}


def test_a_block_gone_is_said_whatever_a_check_card_write_does(monkeypatch):
    """The nightly CI of `main` after SEC13 (06dfa49; 15 steps as Hypothesis shrank them): blocks
    on web, api and Db--01, the disk full again and again, a check that can't tell on nsg-tier
    (`nsg.get` always in 429), another host writing; then Db--01's block gone, the disk full:
    « L1: the block on …/Db--01 vanished from Azure; the reassertion neither put it back nor
    said so ». Red on 06dfa49 and on f1b9b24 too (glorfindel/ put back): older than SEC13, which
    only changed what the machine drew. A drift said and acknowledged; a pass, the disk full,
    reads the block held again while another rule is gone — worse on one side, better on the
    other — and the card saying it is refused; then the rules go again: the situation is the
    acknowledged card's, read « not worse », and nothing is said. What got better is the baseline
    before the card is written now (`reassert_cards.drift_meet`). The guard on the `unverified`
    card's writes is proved apart (`test_reassert.py::test_a_check_card_refused_never_cuts_the_blocks_pass`)."""
    tier = _NSG.format(rg="rg-net", name="nsg-tier")
    api_nsg = _NSG.format(rg="rg-edge", name="nsg-api-nic")
    _replay(monkeypatch, _SEC13_L1_NET,
            ("block", WEB1, WEB1, None, 22),
            ("block", WEB1, WEB1, None, 22),
            ("said_then_back_after_a_full_disk", "gone", WEB1, WEB1, (14, "before-429"), False, 22,
             (4, "from-full")),
            ("another_host_writes", WEB1, WEB1, (12, "before-429"), "after-foreign", False),
            ("block", API, API.lower(), None, None),
            ("customer_removes_rule", tier, "deny-lateral-in"),
            ("said_then_back_after_a_full_disk", "bypass", API, API, ("rule.list", "always-429"), False, None,
             (200, api_nsg)),
            ("said_then_back_after_a_full_disk", "unreadable state", "human_only", True, "non_disruptive",
             (7, "from-full"), "human_only"),
            ("said_then_back_after_a_full_disk", "bypass", DB, DB, (6, "before-429"), False, 22, (200, tier)),
            ("another_host_writes", API, API, (10, "after-429"), "after-foreign", False),
            ("another_host_writes", DB, DB.lower(), ("nsg.get", "always-429"), "always-foreign", True),
            ("said_then_back_after_a_full_disk", "gone", DB, DB.lower(), ("nsg.get", "always-429"), False, None,
             (4, "from-full")),
            ("said_then_back_after_a_full_disk", "bypass", API, API, None, True, (100, api_nsg)),
            ("another_host_writes", WEB2, WEB2.lower(), ("nic.get", "always-429"), "after-foreign", True),
            ("said_then_back_after_a_full_disk", "gone", DB, DB, ("subnet.get", "always-429"), False, 22,
             (2, "from-full")))


# I3C (#436): the reassertion's cards, whatever the case of the VM's name. Db--01 isolated
# (blocked) on the subnet's NSG by its canonical id, its rules taken off by a `terraform apply`,
# a pass in human_only says it; isolated again (unblocked, blocked again) by its lowercase id —
# its state names it `db--01` —, its rules taken off again, then passes. The rule's draws, the
# three modes of its passes put in: the block's threat port, and the unblock's id between them.
_I3C_DRAWS = {"isolation": lambda a, b, c: (DB, "isolation", a, b, c),
              "block": lambda a, b, c: (DB, "block", 22, a, DB, 22, b, c)}


@pytest.mark.parametrize("kind", ["isolation", "block"])
@pytest.mark.parametrize("modes", [("human_only",) * 3, ("human_only", "human_only", "non_disruptive")])
def test_a_disappearance_said_by_the_canonical_id_is_said_once_after_the_lowercase_one(monkeypatch, kind, modes):
    """Found by I3R's review (seed 67 at 60, its second pass): the cards' ids carried the VM's
    name with its case, the store merges a card into the pending one of the same resource
    whatever its case and keeps that one's id. The second disappearance, said by the lowercase
    id, was folded into the first card, under the canonical id; `drift_said` looked for the
    exact id, found nothing: said again at every pass in human_only — and outside it, put back
    after it was said. With `web` (no capital) it held. The machine's oracles don't count cards
    said twice: the sequence checks it on the store — the disappearance said by the lowercase
    id has its own card, said once, and nothing written to Azure for it after."""
    from glorfindel import escalations
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        action = "isolate_vm" if kind == "isolation" else "block_suspicious_ip"

        def drift_cards():
            return [e for e in escalations.all_escalations() if e.get("action") == action
                    and key(e.get("resource_id") or "") == key(DB)
                    and (e.get("signal_id") or "").startswith("reassert-")]
        real = m.reassert
        seen = []

        def reassert(data):
            journal_at = len(m.fake.journal)
            real(data)
            seen.append((len(m.fake.journal) - journal_at, [dict(e) for e in drift_cards()]))
        m.reassert = reassert
        s = Script(*_I3C_DRAWS[kind](*modes))
        m.taken_up_by_its_lowercase_id(data=s)
        assert not s.values, f"draws unused: {s.values}"
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
        m.one_vm_one_state_file()
        _, (_, after_second), (writes, after_last) = seen
        said = [e for e in after_second if e["status"] == "pending"]
        assert len(said) == 1 and len(after_second) == 2, (
            f"the disappearance said by the lowercase id has no card of its own: {after_second}")
        (now,) = [e for e in after_last if e["status"] == "pending"]
        assert now["id"] == said[0]["id"] and now.get("occurrences", 1) == 1, (
            f"the disappearance said again by the next pass: {now}")
        assert not writes, "the disappearance put back after it was said"
    finally:
        m.teardown()


@pytest.mark.parametrize("kind", ["isolation", "block"])
@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_disappearance_beside_the_graphs_card_is_said_on_its_own(monkeypatch, kind, mode):
    """I3G (#446), measured by I3C's review (a probe): Db--01 isolated (blocked) on the subnet's
    NSG, the graph's card on it — its check after the action failed, pending —; its rules taken off
    by a `terraform apply`, a pass, twice, then a pass. The store folded each alert of the
    reassertion into the graph's card (same action, resource, type, IP): in human_only the
    disappearance said again at every pass, never notified; outside it, the second one (« ne la
    repose pas ») folded into « reposée une fois », in silence — the VM no longer isolated
    (blocked). L3, on the test's own journal: the graph's card keeps its words, the disappearance
    has a card of its own, notified."""
    from glorfindel import escalations
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        s = Script(DB, DB, None, kind == "isolation", mode, *([] if kind == "isolation" else [22]))
        m.graph_card_before_a_disappearance(data=s)
        assert not s.values, f"draws unused: {s.values}"
        m.graph_cards_keep_their_words()
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
        m.one_vm_one_state_file()
        action = "isolate_vm" if kind == "isolation" else "block_suspicious_ip"
        said = [e for e in escalations.all_escalations() if e.get("action") == action
                and e["id"] not in m.graph_cards]
        assert said and all(e["id"] in m.notified for e in said), f"an alert never notified: {said}"
        assert all(e.get("occurrences", 1) == 1 for e in said), f"an alert said again at every pass: {said}"
    finally:
        m.teardown()


# ── L1Qs (#424): the reassertion in two passes; a mode per VM, a perimeter on the data subnet ──

def _seed9_net():
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    return {
        "subnet_nsg": [r("allow-lateral-out", 100)], "edge_nsg": None, "tier_rules": [r("allow-ssh", 100)],
        "nics": {"web-nic": {"own": None, "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100),
                                                    r("deny-lateral-in", 130)], "policy": False},
                 "db-nic-0": {"own": "dedicated", "rules": [r("allow-ssh", 100)], "policy": False},
                 "db-nic-1": {"own": None, "rules": [], "policy": False},
                 "api-nic": {"own": "dedicated", "rules": [], "policy": False}},
        "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
        "legacy": ("web-nic", True),
        "data_subnet": [r("allow-ssh", 150), r("allow-lateral-out", 120), r("deny-lateral-in", 130)]}


_SEED9_FOUND = (
    ("block_perimeter", WEB2, WEB2.lower(), None, True),
    ("kept_at_the_lift", WEB2, WEB2, (12, "after-429"), "release",
     (key(_SUBNET), "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), _nic("rg-app2", "web-nic"),
     0, 4, "rg-app1", "web", True),
    ("block", WEB2, WEB2, ("rule.list", "always-429"), 22),
    ("block_perimeter", DB, DB, (6, "before-429"), False))


@pytest.mark.parametrize("steps", [_SEED9_FOUND, _SEED9_FOUND[-1:]], ids=["as found", "reduced"])
def test_a_perimeter_block_never_names_uncovered_a_nic_whose_subnet_it_could_not_read(monkeypatch, steps):
    """I3G's seed 9 at 60 (on `main`, unrelated to I3G): Db--01 blocked on its subnet, the 6th
    call answered 429 — the read of db-nic-0's subnet, while the block looked for the NICs off the
    perimeter. The NIC's subnet NSG unknown, its views held its own NSG alone: db-nic-0, behind
    the perimeter, was named « not behind it, the IP still reaches it » (`uncovered_nics`,
    `blocked_partial`). Reduced to that one step; as found, after three others."""
    _run(monkeypatch, _seed9_net(), *steps)


@pytest.mark.parametrize("legacy", [False, True], ids=["its subnet noted", "an entry of before RSM3b"])
def test_a_nic_whose_subnet_cant_be_read_is_neither_covered_nor_uncovered(monkeypatch, legacy):
    """The cause, at the connector (L1Qs): db-nic-0's subnet unreadable once. The NICs off the
    perimeter are not known — neither all covered nor db-nic-0 off it: the perimeter block says
    its NICs unread (`nics_unread`, `blocked_partial`), never db-nic-0 uncovered; its verification
    says it can't tell, never `uncovered_nics`.
    An entry of before RSM3b (no `perimeter_subnet`, RSM3c): its verification never asks the subnet
    it noted, the NICs off the perimeter alone say whether the pair is at home — db-nic-0's subnet
    unread and taken for none, every NIC was off it, the pair said gone from the subnet
    (`perimeter_off`, `False`). The subnet noted catches the 429 first (« unread »): this path, the
    one that was M2990's, was no longer walked by any test."""
    import shutil

    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[], db_nic_0={"own": "dedicated"}))
        c = m.connector
        real = c._subnet_nsg_of
        failing = {"n": 0}

        def once(nic):
            if failing["n"] and nic.id.rstrip("/").lower().endswith("db-nic-0"):
                failing["n"] -= 1
                raise RuntimeError("(TooManyRequests) subnets")
            return real(nic)
        monkeypatch.setattr(c, "_subnet_nsg_of", once)
        failing["n"] = 1
        out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        assert "db-nic-0" not in (out.get("uncovered_nics") or []), out
        assert out["status"] == "blocked_partial" and out.get("nics_unread"), out
        if legacy:
            actions._update_block_entry(DB, ATTACKER, perimeter_subnet=None)
            assert not actions._load_block_entries(DB)[0].get("perimeter_subnet")
        failing["n"] = 1
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is None and "uncovered_nics" not in v and "perimeter_off" not in v, v
        assert failing["n"] == 0, "db-nic-0's subnet never read by the verification"
        failing["n"] = 0
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is False and v["uncovered_nics"] == ["db-nic-1"], v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def _data_primary_net(**kw):
    """Db--01's primary NIC on the data subnet (L1Qs): its perimeter block lies there."""
    return {**_net(subnet_nsg=[], data_subnet=[], **kw), "data_primary": True}


def test_a_nic_off_the_perimeter_another_perimeter_cuts_off_is_not_said_reached(monkeypatch):
    """L1Qs, the third case of #424: Db--01's primary NIC on the data subnet, web blocked on the app
    subnet, then Db--01 on its own. db-nic-0, on the app subnet, is off Db--01's perimeter — and
    behind web's, which cuts the attacker off it. The perimeter alone said it uncovered, « l'IP les
    atteint » (`blocked_partial`; the reassertion's card), without reading the other perimeter.
    Now: `blocked`, verified, no card; web's perimeter lifted, db-nic-0 is uncovered, and said."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_data_primary_net())
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        assert out["status"] == "blocked" and "uncovered_nics" not in out, out
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is True and v.get("held_by_perimeter") == ["db-nic-0"], v
        m.reassert(Script("non_disruptive", None))
        assert not _cards(m), _cards(m)
        assert c.unblock_ip(ATTACKER, WEB1)["status"] == "unblocked"
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is False and v["uncovered_nics"] == ["db-nic-0"], v
        m.reassert(Script("non_disruptive", None))
        (card,) = _cards(m)
        assert "does not cover db-nic-0" in card, card
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_nic_off_the_perimeter_whose_other_perimeter_cant_be_read_is_unknown(monkeypatch):
    """The same, the app subnet's NSG unreadable: whether web's perimeter cuts db-nic-0 off is not
    known — never « uncovered, the IP reaches it », never verified either."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_data_primary_net())
        c = m.connector
        c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")
        c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        m.fake.unreadable.add(key(_SUBNET))
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is None and v.get("perimeter_unread") == ["db-nic-0"], v
        assert "uncovered_nics" not in v, v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_perimeter_beside_another_on_the_app_subnet_never_says_db_nic_0_reached(monkeypatch, mode):
    """Found by the machine (L1Qs, seeds 5 and 8 at 60, `data_primary`, one rule): web blocked on
    the app subnet and for itself, then Db--01 — its primary NIC on the data subnet — blocked on
    its own subnet, beside it (`perimeter_lifted_beside_a_block`). db-nic-0, on the app subnet, is
    off Db--01's perimeter and behind web's: the block named it uncovered, « l'IP les atteint »."""
    _run(monkeypatch, _data_primary_net(),
         ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, None, 22, DB, False, DB, 22, mode))


@pytest.mark.parametrize("listed", ["Db--01 first", "web first"])
@pytest.mark.parametrize("taken", ["all", "pairs"])
@pytest.mark.parametrize("mate", [WEB1, WEB2], ids=["web1", "web2"])
def test_two_perimeters_on_two_subnets_never_say_a_nic_unblocked_the_other_cuts_off(monkeypatch, listed, taken, mate):
    """L1Qs, the first case of #424, on the fake (`perimeters_on_two_subnets`): Db--01's primary NIC on
    the data subnet, Db--01 blocked there, web on the app subnet — db-nic-0 sits behind web's
    perimeter, off Db--01's. Our rules taken off (all, or both pairs), a pass outside human_only.
    Db--01's entry read first (the listing's order, both entries holding a perimeter: L1Qr's sort
    can't tell them apart): its pair rewritten, read again with web's still gone — « ses règles
    réécrites une fois, il ne tient pas en entier — n'est plus bloquée sur db-nic-0 »; web's entry
    put its pair back a moment later. False once the pass ended. Two times: every pair first."""
    from glorfindel import actions as facade
    real = facade.active_blocks
    first = "Db--01" if listed == "Db--01 first" else "web"
    monkeypatch.setattr(facade, "active_blocks", lambda: sorted(real(), key=lambda b: b["vm_name"] != first))
    _run(monkeypatch, _data_primary_net(),
         ("perimeters_on_two_subnets", DB, mate, 22, [DB, mate], DB, False, mate, False, taken, 1,
          *["non_disruptive"] * 4, "non_disruptive"))


_API1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"


def test_a_drift_better_in_a_pass_refused_on_a_full_disk_then_gone_again_is_said(monkeypatch):
    """Found by the machine (L1Qs, seed 1 at 500, before the two times; four rules of 30, shrunk by
    hand): web blocked on its subnet and for itself, deleted, its address to a new VM `api`
    (`turned_then_address_reused`); api blocked on its subnet and for itself, beside Db--01
    (`blocked_again_after_an_acknowledged_drift`); the graph's card on it; its block's rules taken
    off, said in human_only, the card acknowledged; its rules put back, the pair still gone, in a
    pass whose first write is refused (a full disk) — the baseline was narrowed after that write,
    never reached —; then gone again: « not worse than the card », unsaid (L1). Red on `main`."""
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    net = {"subnet_nsg": [r("allow-ssh", 100), r("allow-lateral-out", 100)], "edge_nsg": None,
           "tier_rules": [r("allow-https", 100), r("deny-lateral-in", 130)],
           "nics": {"web-nic": {"own": None, "rules": [r("allow-https", 100)], "policy": True},
                    "db-nic-0": {"own": "dedicated", "rules": [r("allow-ssh", 100)], "policy": True},
                    "db-nic-1": {"own": None, "rules": [r("allow-ssh", 100)], "policy": False},
                    "api-nic": {"own": None, "rules": [r("allow-https", 100)], "policy": False}},
           "windows": None, "config": {"quarantine": True, "rg": "", "forensic": [], "readable": True},
           "legacy": None,
           "data_subnet": [r("allow-ssh", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
           "data_primary": False}
    _run(monkeypatch, net,
         ("turned_then_address_reused", WEB1, WEB1, None, 22, "both", 22,
          (key(_SUBNET), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
          "non_disruptive", False, 22, True, "rg-app1", "api", None, "Linux", True, "human_only", "non_disruptive"),
         ("blocked_again_after_an_acknowledged_drift", _API1, _API1, None, None, DB, False, _API1, 22, "human_only"),
         ("graph_card_before_a_disappearance", _API1, _API1, ("nic.get", "always-429"), True, "non_disruptive"),
         ("said_then_back_after_a_full_disk", "gone", _API1, _API1, None, False, 22, (1, "from-full")))


_TIER = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-tier"
_API_NEW = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/api"


def test_an_orphan_out_rule_left_by_a_vm_whose_address_passed_on_is_taken_off(monkeypatch):
    """Found by the machine while measuring L1Qs (seed 10 at 500; 92 draws, shrunk by hand to four
    rules of `main`, none of L1Qs'): Db--01 blocked on its subnet's NSG (nsg-tier, shared by its
    NICs), one of its rules turned into an allow, its address given to a new VM `api`; api blocked,
    one of its rules turned, its address changed, given to another; a customer changes web2's
    address; web blocked on its subnet and for itself, turned, its address reused. The orphan sweep
    leaves « glorfindel-block-…-db--01-db-nic-1-…-out » on nsg-tier, a live VM cut off by it (U1).
    Red on `main` 19d802d. U1G (#463), the cause: Db--01's rules deny .7 and .8 — api (blocked by
    Glorfindel) at one, rg-app2/web (held for nothing) at the other; the held VM shielded the whole
    rule (`_held_reason`), web stayed cut. Now the rule is narrowed to api's address (narrow.py).
    The sequence stopped at the failure: the last reassertion's mode drawn added, `non_disruptive`."""
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    _run(monkeypatch, _net(tier_rules=[r("allow-ssh", 100), r("deny-lateral-in", 130)], legacy=("web-nic", False),
                           web_nic={"own": "tier"}, db_nic_0={"own": "tier"}, db_nic_1={"own": "tier"}),
         ("turned_then_address_reused", DB, DB, None, 22, "subnet",
          (_TIER, "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc"), "non_disruptive", False, 22, False,
          "rg-new", "api", "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/"
          "nsg-tier", "Linux", False, "non_disruptive"),
         ("address_reused_under_a_turned_rule", _API_NEW, _API_NEW, None, 22,
          (_TIER, "glorfindel-block-192-31-196-7-api-api-nic-4-b9930db24e8428542e94b0b14dac0b0b"),
          "/subscriptions/s/resourcegroups/rg-new/providers/microsoft.network/networkinterfaces/api-nic-4", 0, 4,
          "rg-new", "web", None, "Linux"),
         ("customer_changes_ip", _nic("rg-app2", "web-nic"), 0, 4),
         ("turned_then_address_reused", WEB1, WEB1, None, None, "both", 22,
          (_TIER, "glorfindel-block-192-31-196-7-api-api-nic-b-b9930db24e8428542e94b0b14dac0b0b"), "human_only", False, 22, False,
          "rg-app1", "web", True, "non_disruptive", "non_disruptive"))


def test_a_block_whose_address_changed_under_writes_refused_is_said_when_gone(monkeypatch):
    """Found by the mutation harness's unmutated run while measuring L1Qs (a random seed at 60, 24
    rules, shrunk by hand to eight of `main`, none of L1Qs'): a new VM given Db--01's old address under
    a turned rule; it blocked, one of its rules turned, the pass outside human_only; a card acknowledged; the role removed
    (writes refused); its address changed; a quarantine change that comes back; the operator
    acknowledges a card; web's block taken up by its lowercase id. « L1: the block on …/rg-new/…/web
    vanished from Azure; the reassertion neither put it back nor said so ». Red on `main` 7ac1f37 as on
    L1Qs' branch: frozen in `xfail` there, routed (L1G, #461).

    The cause (L1G): its address changed, rg-new/web's rules, still on Azure, aimed at the old one, are
    named « gone » by the check — « a disparu ; le reposer a échoué » (writes refused) —, the card
    acknowledged; then the rules deleted. Gone by name both times, the deletion read « no worse », in
    silence. A rule the card's check read on Azure, now deleted, is a rule more gone (`rules_seen`,
    `reassert_said._worse`): said. The last draws, past the pass that failed, play the rest of the
    rule (the block taken up by its lowercase id, two passes)."""
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    net = {'subnet_nsg': [r('allow-https', 110), r('allow-lateral-out', 100), r('deny-lateral-in', 130)], 'edge_nsg': [r('allow-ssh', 150), r('allow-lateral-out', 1200)], 'tier_rules': [r('allow-https', 100)], 'nics': {'web-nic': {'own': 'tier', 'rules': [r('allow-ssh', 150), r('allow-https', 110), r('deny-lateral-in', 130)], 'policy': False}, 'db-nic-0': {'own': None, 'rules': [], 'policy': True}, 'db-nic-1': {'own': 'tier', 'rules': [r('allow-ssh', 101), r('allow-https', 1100), r('allow-lateral-out', 120)], 'policy': False}, 'api-nic': {'own': 'dedicated', 'rules': [r('allow-ssh', 1000), r('allow-lateral-out', 100)], 'policy': True}}, 'windows': None, 'config': {'quarantine': True, 'rg': 'rg-sec', 'readable': True, 'forensic': []}, 'legacy': None, 'data_subnet': None, 'data_primary': False}
    _run(monkeypatch, net,
         ("address_reused_under_a_turned_rule", '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/Db--01', '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.compute/virtualmachines/db--01', None, None, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc'), '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-1', 0, 20, 'rg-new', 'web', None, 'Linux'),
         ("block_turned_then_reasserted", '/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourcegroups/rg-new/providers/microsoft.compute/virtualmachines/web', ('vm.get', 'always-429'), 'vm', None, ('/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-subnet', 'glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc'), 'non_disruptive'),
         ("operator_acknowledges", 3),
         ("access_changes", True),
         ("customer_changes_ip", '/subscriptions/s/resourcegroups/rg-new/providers/microsoft.network/networkinterfaces/web-nic-4', 0, 4),
         ("quarantine_change_comes_back", '/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web', '/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.compute/virtualmachines/web', None, True, True, '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 'non_disruptive', 'role removed', '/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/nsg-glorfindel-quarantine-westeurope', 2, 'non_disruptive', 'non_disruptive', 'human_only', (1, 'from-full'), True, 'human_only'),
         ("operator_acknowledges", 4),
         ("taken_up_by_its_lowercase_id", '/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web', 'block', 22, 'human_only',
          '/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.compute/virtualmachines/web', 22, 'human_only',
          'non_disruptive'))


def _seed29_rules():
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    return {
        "subnet_nsg": [r("allow-ssh", 101), r("allow-https", 100), r("allow-lateral-out", 1200)],
        "edge_nsg": [r("allow-https", 100), r("deny-lateral-in", 130)],
        "tier_rules": [r("allow-https", 110)],
        "nics": {"web-nic": {"own": "tier", "rules": [r("allow-https", 110), r("allow-lateral-out", 100)], "policy": True},
                 "db-nic-0": {"own": "tier", "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100)], "policy": False},
                 "db-nic-1": {"own": None, "rules": [r("allow-ssh", 100), r("allow-https", 110)], "policy": False},
                 "api-nic": {"own": None, "rules": [r("deny-lateral-in", 130)], "policy": False}},
        "windows": None, "config": {"forensic": [], "quarantine": False, "rg": "", "readable": True},
        "legacy": None, "data_subnet": [r("allow-ssh", 101), r("allow-https", 100), r("allow-lateral-out", 100)]}


_SEED29_TURNED = ("/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-tier",
                  "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459")


@pytest.mark.parametrize("found", [True, False], ids=["as found", "shrunk"])
def test_a_merged_block_whose_pair_another_vm_wrote_again_after_its_card_is_said(monkeypatch, found):
    """Seed 29 at 60 (L1G, #461), found by I3V's measure, red on `main` before I3V: « L1: the block on
    …/rg-app2/…/web vanished from Azure; the reassertion neither put it back nor said so ». web2 blocked
    on its subnet (the 8th write answered by a crash after Azure applied it), then for itself (`race`:
    one merged entry); its rules gone (`taken_up_by_its_lowercase_id`, on Db--01: its passes say web2's
    disappearance — VM rules and pair —, « Glorfindel ne le repose pas »); the operator acknowledges that
    card; then web1 blocked on the same subnet and for itself (`block_turned_then_reasserted`): its
    perimeter block writes the pair web2's entry names too — one per IP and subnet —, and a pass outside
    human_only. web2's own rules still gone, the pair back: « better than the card, not worse », in
    silence — and the machine holds an acknowledged card for said only while its rules stay as they
    were. A rule the card read absent, written again under our name, ends the episode, as a block
    written again does (L1Q): what is still gone is put back once, or said (`reassert_said.still_said`).

    Its instability (a pass one run in two, `FlakyStrategyDefinition` while shrinking) was the machine's,
    never the code's: `operator_acknowledges` sorted the pending cards by their ids, a uuid4 drawn anew at
    every run — the drawn index fell on web2's card or on web1's by chance. In the store's order now
    (`_reassert_block_cards`), it is web2's every time; the race's interleaving was always the seed's.
    Shrunk by hand to five rules of the thirteen, red on `main` too."""
    steps = [
        ("block_perimeter", WEB2, WEB2.lower(), (8, "after-crash"), False),
        ("time_passes",), ("time_passes",), ("time_passes",), ("time_passes",),
        ("race", WEB2, ("isolate", "release"), 614),
        ("block_then_isolate", WEB1, WEB1.lower(), None, 22, (15, "before-429"), False, False),
        ("time_passes",),
        ("block_then_isolate", WEB1, WEB1, (9, "before-429"), None, (4, "before-429"), True, False),
        ("taken_up_by_its_lowercase_id", DB, "isolation", "human_only", "human_only", "human_only"),
        ("time_passes",), ("time_passes",),
        ("operator_acknowledges", 0),
        ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22, _SEED29_TURNED, "non_disruptive"),
    ]
    if not found:
        steps = [steps[i] for i in (0, 5, 9, 12, 13)]
    _run(monkeypatch, _seed29_rules(), *steps)


def test_an_acknowledged_drift_whose_pair_another_perimeter_wrote_is_said_on_the_fake(monkeypatch):
    """The cause of seed 29, on the fake alone (L1G): web2 blocked on its subnet and for itself, its
    rules and its pair deleted; said in human_only, acknowledged. web1 blocked on the same subnet: the
    pair is back, web2's own rules still gone — a new card says it (the pair holds web2's NIC: « l'IP
    reste bloquée »). Set right by hand without being deleted, a rule says nothing (RB1, above)."""
    import shutil

    m = _merged_world(monkeypatch, _net(subnet_nsg=[]))
    try:
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        for n in (_PERIMETER, f"{_PERIMETER}-out", _WEB2_BLOCK, f"{_WEB2_BLOCK}-out"):
            del rules[n]
        m.reassert(Script("human_only", None))
        (card,) = _cards(m)
        assert "is no longer blocked" in card, card
        m.operator_acknowledges(Script(0))                     # the machine's journal of it: L1
        m.reassert(Script("human_only", None))
        assert not _cards(m)                                   # the same: said
        assert m.connector.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        m.reassert(Script("human_only", None))
        (card,) = _cards(m)
        assert _WEB2_BLOCK in card and "stays blocked" in card, card
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_the_check_reads_each_rule_of_the_entry_by_what_it_does(monkeypatch):
    """`rules_seen` (L1G): each rule the entry names, as the check read it — None when absent, what
    it does otherwise, the same while it is the same, another once turned or aimed elsewhere; from
    the listings the check made, never a read more."""
    import shutil

    m = _merged_world(monkeypatch, _net(subnet_nsg=[]))
    try:
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        seen = m.connector.verify_block_ip(ATTACKER, WEB2)
        assert seen.get("verified") is True, seen
        before = seen["rules_seen"]
        names = {k.rsplit("/", 1)[-1] for k in before}
        assert names == {_PERIMETER, f"{_PERIMETER}-out", _WEB2_BLOCK, f"{_WEB2_BLOCK}-out"}, before
        assert all(v for v in before.values()), before
        assert m.connector.verify_block_ip(ATTACKER, WEB2)["rules_seen"] == before          # the same
        rules[_WEB2_BLOCK]["destination_address_prefix"] = "10.0.0.99"                      # aimed elsewhere
        del rules[f"{_WEB2_BLOCK}-out"]
        after = m.connector.verify_block_ip(ATTACKER, WEB2)["rules_seen"]
        k_in = next(k for k in after if k.endswith(_WEB2_BLOCK))
        assert after[k_in] and after[k_in] != before[k_in], after
        assert after[f"{k_in}-out"] is None, after
        assert {k: v for k, v in after.items() if _WEB2_BLOCK not in k} == \
            {k: v for k, v in before.items() if _WEB2_BLOCK not in k}, after
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("merged", [True, False], ids=["merged", "perimeter alone"])
def test_a_pair_put_back_by_the_first_time_narrows_its_drift_like_any_read(monkeypatch, merged):
    """L1Qs' 5.5 review (blocking), on the fake: a block on its subnet (and for itself, merged), its
    pair's inbound rule and its VM's rules gone while writes are refused — « le reposer a échoué »,
    acknowledged; writes allowed again, the VM's rules back, the pair's outbound rule gone too: better
    on one side, worse on the other — the first time puts the pair back, « reposé une fois »; then
    the same rules gone again: said. The review's probe (a connector that leaves the entry's marks as
    they are) found this last disappearance unsaid: the second time skipped its first read's
    prologue — the baseline never narrowed (`test_reassert.py`, red before the fix). Here the Azure
    adapter's write of the block clears the drift marks itself (L1Q: a block written whole is a new
    episode), so the sequence is said either way — green before and after; kept, the adapter's side."""
    import copy
    import shutil

    from glorfindel import escalations

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        c, rules = m.connector, m.fake.nsgs[key(_SUBNET)]["rules"]
        assert c.block_suspicious_ip(ATTACKER, WEB2, scope="subnet")["status"] == "blocked"
        if merged:
            assert c.block_suspicious_ip(ATTACKER, WEB2, scope="vm", threat_port=22)["status"] == "blocked"
        mine = [n for n in rules if n.startswith(_WEB2_BLOCK)]
        first = [_PERIMETER] + mine                         # the inbound rule of the pair, the VM's rules
        kept = {n: copy.deepcopy(rules[n]) for n in [*first, f"{_PERIMETER}-out"]}

        def take_off(names):
            for n in names:
                rules.pop(n, None)
            m._claims_after_a_change()

        def cards():
            return [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"
                    and (e.get("signal_id") or "").startswith("reassert-")]
        take_off(first)
        m.fake.write_denied = True
        m.reassert(Script("non_disruptive", None))
        (card,) = cards()
        assert "putting it back failed" in card["reason"], card["reason"]
        escalations.resolve(card["id"])                                 # the operator acknowledges it
        m.fake.write_denied = False
        rules.update({n: copy.deepcopy(kept[n]) for n in mine})           # better: the VM's rules back
        take_off([f"{_PERIMETER}-out"])                                   # worse: the pair's other half gone
        m.reassert(Script("non_disruptive", None))
        assert any(": put back once" in e["reason"] for e in cards()), [e["reason"] for e in cards()]
        for e in cards():
            escalations.resolve(e["id"])
        take_off(first)                                                   # the same rules gone again
        m.reassert(Script("non_disruptive", None))
        assert cards(), "the same rules gone again after the pair put back were never said"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


_NSG_WEB_NIC = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-web-nic"


# Seed 73 at 60 sequences (found by I3V's measure on cf1861b, #460), shrunk by Hypothesis to three
# steps, its draws as printed. Red on `main` 5482fc1 and on every commit back to 1be01d3.
def test_an_older_isolations_release_never_cuts_off_the_vm_its_turned_deny_all_lets_in(monkeypatch):
    """I4G (#460): « I4: an operation on …/web cut off …/api ». web on an NSG of its own, isolated
    there by an older version (the fixed-name deny-all pair, its single-NSG state kept); someone
    turns the inbound deny-all into an allow; rg-app2/web deleted (its address free); api created
    on web's NSG, at that address; web isolated again, then released. The release undid the older
    record by its names: the guard every removal asks (`_held_by_turned`) knew our rules by
    `glorfindel-iso-` and `glorfindel-block-` only — the older name, turned, was no rule of ours,
    the guard returned at once, and the allow went: api lost what it let in from outside."""
    _run(monkeypatch, _net(web_nic={"own": "dedicated"}, legacy=("web-nic", True)),
         ("tamper_with_our_rule", "access", (_NSG_WEB_NIC, "glorfindel-isolation-deny-all")),
         ("delete_vm", WEB2),
         ("an_old_isolations_vm_isolated_again", (_NSG_WEB_NIC, WEB1), True, "rg-app1", "api", "Linux", None,
          "release"))


_I4P_TIER = key(_NSG.format(rg="rg-net", name="nsg-tier"))
_I4P_WEB_BLOCK = "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"
_I4P_DATA_SUBNET = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/data"


def test_the_promotion_never_cuts_off_the_vm_off_the_perimeter_a_turned_block_rule_lets_in(monkeypatch):
    """I4P (#466): « I4: a perimeter block on …/web cut off …/Db--01 ». web and Db--01's second
    NIC share a tier NSG, Db--01's on the data subnet; web blocked for itself (on the tier, aimed
    at 10.0.0.4); someone turns the inbound deny into an allow; web's address changes, Db--01's
    second NIC given 10.0.0.4: the allow lets the attacker reach it. Then web's block promoted to
    its subnet: the promotion took the VM rules off by their names, the guard never asked
    (`_held_by_turned`, I4B) — Db--01 lost SSH from the attacker, out of the perimeter's reach.
    Unseen before: a perimeter block was judged without the attacker's flows (`perimeter=True`);
    the machine now compares them to what the perimeter rules alone close
    (_cut_by_the_perimeter_alone). Only rules that existed before I4P."""
    from .test_invariants import _TEMPLATES
    ssh = [_rule("allow-ssh", 100, _TEMPLATES["allow-ssh"])]
    _run(monkeypatch, _net(subnet_nsg=ssh, data_subnet=list(ssh), web_nic={"own": "tier"}, db_nic_1={"own": "tier"}),
         ("block", WEB1, WEB1, None, None),
         ("tamper_with_our_rule", "access", (_I4P_TIER, _I4P_WEB_BLOCK)),
         ("customer_changes_ip", _nic("rg-app1", "web-nic"), 0, 20),
         ("customer_changes_ip", _nic("rg-app1", "db-nic-1"), 0, 4),
         ("block_perimeter", WEB1, WEB1, None, True))


def test_the_promotion_never_cuts_off_a_vm_whose_way_out_a_turned_rule_opens_before_the_perimeter(monkeypatch):
    """I4P, the machine's own (seed 3 at 60, `promoted_beside_a_turned_block`, on `main` 4ed889d):
    web's NIC bare, its block on the subnet's NSG (aimed at 10.0.0.4); someone turns its outbound
    deny into an allow; web's address changes; batch created on the data subnet, given the app
    subnet's NSG as its NIC's, at 10.0.0.4; web promoted. The perimeter's `-out` lies on that NSG
    after the turned allow: batch's way out to the attacker stood — until the promotion took the
    allow off by its name. « I4: a perimeter block on …/web cut off …/batch ». Replayed step by step: the rule kept
    to NICs' NSGs for a while (a subnet's NSG on a NIC of another subnet met an L1Qs oracle that read « shared » as
    « behind the subnet » only, seed 7 at 500 — I4P's report); it draws this world again since I5S."""
    from .test_invariants import _Drawn
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[], data_subnet=[]))
        m.block(Script(WEB1, WEB1, None, 22))
        m.tamper_with_our_rule(Script("access", (key(_SUBNET), f"{_I4P_WEB_BLOCK}-out")))
        m.customer_changes_ip(Script(_nic("rg-app1", "web-nic"), 0, 4))
        m._create_vm(_Drawn(Script("rg-app1", "batch", "Linux"),
                            nsg=m.fake.nsgs[key(_SUBNET)]["id"]), "westeurope", subnet=_I4P_DATA_SUBNET)
        assert any(v.endswith("/batch") for v in m.live), "batch created on the data subnet, on the app subnet's NSG"
        m.block_perimeter(Script(WEB1, WEB1, None, True))
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
    finally:
        m.teardown()


def test_the_promotion_never_cuts_off_a_vm_given_the_nics_nsg_on_another_subnet(monkeypatch):
    """I4P, the machine's own once its rule keeps to NICs' NSGs (seed 7 at 500, on `main` 19d802d): web on an NSG of
    its own, blocked there (aimed at 10.0.0.4); someone turns the inbound deny into an allow; web's address changes;
    api created on the data subnet (SSH open there), given web's NSG, at 10.0.0.4; web promoted. The allow let the
    attacker reach api over SSH; the promotion took it off by its name. « I4: a perimeter block on …/web cut off
    …/api »."""
    from .test_invariants import _TEMPLATES
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[_rule("allow-ssh", 100, _TEMPLATES["allow-ssh"])],
                           web_nic={"own": "dedicated"}),
         ("promoted_beside_a_turned_block", WEB1, WEB1, None, 22, (_NSG_WEB_NIC, _I4P_WEB_BLOCK), True, 0, 4,
          _I4P_DATA_SUBNET, "rg-app1", "api", "Linux"))


# I5S (#477): the per-VM I5 of a VM in human_only, widened to a writer's perimeter carried as its NIC's NSG
# (Jonathan's decision, 03/11, A0) and bounded — on the subnet too — to what the perimeter rules the pass wrote
# close on their own. The oracle's own controls: what it admits, what it still refuses.
_I5S_PLAIN = "glorfindel-block-" + ATTACKER.replace(".", "-")
_I5S_WEB2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/web"
_I5S_API1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"


def test_a_writers_perimeter_on_the_nic_of_a_vm_in_human_only_is_shared(monkeypatch):
    """I5S, the machine's own (seed 7 at 500, `promoted_beside_a_turned_block` without I4P's restriction, three steps
    as Hypothesis left them): web's NIC bare, its block on the app subnet's NSG; its inbound deny turned into an allow,
    its address changed; api created on the data subnet, given that NSG as its NIC's, at 10.0.0.4; web promoted to its
    subnet. Then web blocked on both, its rule turned, the address reused (`turned_then_address_reused`); then web of
    rg-app2 blocked on the same subnet, the pair taken off, a pass with a mode per VM (`turned_perimeter_left_out`):
    api of rg-app1 in human_only, web of rg-app2 a writer — the pair put back on nsg-subnet cuts api's way out to the
    attacker (443), on the NIC that carries that NSG. Azure applies it
    there as on the subnet: « I5: the reassertion acted on …/api in human_only » before I5S (the oracle read
    « shared with a writer » as « behind its subnet » only); admitted now — the attacker's flows, closed by the
    perimeter rules the pass wrote alone."""
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[]),
         ("promoted_beside_a_turned_block", WEB1, WEB1, None, 22, (key(_SUBNET), _I4P_WEB_BLOCK), True, 0, 4,
          _I4P_DATA_SUBNET, "rg-app1", "api", "Linux"),
         ("turned_then_address_reused", WEB1, WEB1, None, 22, "both", 22, (key(_SUBNET), _I4P_WEB_BLOCK),
          "non_disruptive", False, 22, False, "rg-app1", "web", False, "non_disruptive"),
         ("turned_perimeter_left_out", _I5S_WEB2, _I5S_WEB2, (1, "before-429"), DB, DB, 22, False, True,
          "human_only", "human_only", "human_only", "human_only", (key(_SUBNET), f"{_I5S_PLAIN}-out"), "human_only",
          "non_disruptive", "human_only", "human_only",
          "non_disruptive", "human_only", "non_disruptive", "human_only", "non_disruptive"))


def _i5s_world(monkeypatch, nic_nsg: bool = True):
    """web blocked on the app subnet (its perimeter on nsg-subnet), the writer; Db--01 in human_only, db-nic-0 behind
    that subnet, db-nic-1 on the data subnet — given nsg-subnet as its NIC's NSG, or not; the perimeter pair taken
    off by someone; then the world as the pass finds it (`_before`)."""
    from .test_invariants import _CURRENT
    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_net(subnet_nsg=[], data_subnet=[]))
    assert m.connector.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"].startswith("blocked")
    if nic_nsg:
        m.fake.nics[_nic("rg-app1", "db-nic-1")]["nsg"] = m.fake.nsgs[key(_SUBNET)]["id"]
    pair = {n: m.fake.nsgs[key(_SUBNET)]["rules"].pop(n) for n in (_I5S_PLAIN, f"{_I5S_PLAIN}-out")}
    monkeypatch.setattr(_CURRENT, "modes", {**{key(v): "non_disruptive" for v in m.live}, key(DB): "human_only"})
    shares = m._shared_with_writers({DB})[DB]
    assert shares["perimeter"] == {"db-nic-0"} and (not nic_nsg or shares["perimeter_nic"] == {"db-nic-1"}), shares
    flows, _ = m._before()
    return m, pair, shares, flows[DB]


def _i5s_write(m, nsg: str, rec: dict):
    """A write through the fake's API, in its journal — as the pass would make it."""
    from types import SimpleNamespace
    g = m.fake.nsgs[key(nsg)]
    m.fake.network.security_rules.begin_create_or_update(
        g["id"].split("/")[4], g["id"].rsplit("/", 1)[-1], rec["name"], SimpleNamespace(**rec)).result()


def _i5s_done(m):
    """The world moved by hand for a probe: no teardown — its release and its I2 would judge the probe's own
    writes, not Glorfindel's."""
    import shutil
    shutil.rmtree(m.home, ignore_errors=True)


def test_the_per_vm_i5_admits_a_writers_perimeter_carried_as_the_nics_nsg(monkeypatch):
    """I5S: the writer's pair put back on nsg-subnet cuts the attacker off Db--01 behind the subnet (db-nic-0) and
    on the NIC that carries that NSG (db-nic-1) — Azure applies the same rules to the same NSG, wherever it is
    associated. Both admitted; before I5S, db-nic-1 read « the reassertion acted on …/Db--01 in human_only »."""
    m, pair, shares, before = _i5s_world(monkeypatch)
    try:
        for rec in pair.values():
            _i5s_write(m, _SUBNET, rec)
        after = m._flows()[DB]
        assert {f[0] for f in before - after} == {"db-nic-0", "db-nic-1"}
        m._shut_shared(DB, before, after, shares, "I5: probe")
        narrowed = {**shares, "perimeter_nic": set()}                       # the oracle before I5S
        with pytest.raises(AssertionError, match="I5: probe acted on .*/Db--01 in human_only.*db-nic-1"):
            m._shut_shared(DB, before, after, narrowed, "I5: probe")
    finally:
        _i5s_done(m)


@pytest.mark.parametrize("nic, name", [
    ("db-nic-0", "deny-attacker-out"),                     # behind the subnet: the hardening (M3391)
    ("db-nic-1", "deny-attacker-out"),                     # the NIC's NSG: the widening's third condition (M3390)
    ("db-nic-0", f"{_I5S_PLAIN}-web-web-nic-8b70f2-out"),  # a writer's VM rule is no perimeter rule (M3392)
    ("db-nic-1", f"{_I5S_PLAIN}-web-web-nic-8b70f2-out"),
])
def test_the_per_vm_i5_refuses_what_no_perimeter_rule_closes(monkeypatch, nic, name):
    """I5S, the bound: a writer's perimeter lies on the NSG, but what cuts Db--01 off the attacker is another rule
    the pass wrote there — its source the NIC's addresses; a writer's VM rule or any other. Refused, behind the
    subnet as on the NIC's NSG: before I5S, behind the subnet, any attacker flow passed."""
    m, _pair, shares, before = _i5s_world(monkeypatch)
    try:
        ips = m.fake.nics[_nic("rg-app1", nic)]["ips"]
        _i5s_write(m, _SUBNET, {**_rule_record(_rule(name, 4000, dict(
            access="Deny", direction="Outbound", source_address_prefixes=list(ips),
            destination_address_prefix=ATTACKER, destination_port_range="*"))), "name": name})
        after = m._flows()[DB]
        assert {f[0] for f in before - after} == {nic} and all(f[3] == ATTACKER for f in before - after)
        with pytest.raises(AssertionError, match=f"I5: probe acted on .*/Db--01 in human_only.*{nic}"):
            m._shut_shared(DB, before, after, shares, "I5: probe")
    finally:
        _i5s_done(m)


@pytest.mark.parametrize("nic_nsg", [False, True])
def test_the_per_vm_i5_refuses_a_perimeter_rule_on_an_nsg_no_writer_holds(monkeypatch, nic_nsg):
    """I5S: the IP's own pair written on nsg-data — the data subnet's NSG, where no writer's perimeter lies — cuts
    db-nic-1 off the attacker. Its NIC bare, it is neither behind a writer's subnet nor in `perimeter_nic`: refused,
    though the rules bear the perimeter's names (the second condition, M3386). Carrying nsg-subnet as its NIC's NSG —
    a writer's, whose pair is not put back —, it is in `perimeter_nic`, but what closes its flows lies on another NSG,
    not the one it shares: refused too (I5S's review, M3384; before, the oracle of 714d3558 let it pass, the class of
    M2995 — a pair written for a VM in human_only — hidden behind the writer's NSG on the NIC)."""
    m, pair, shares, before = _i5s_world(monkeypatch, nic_nsg=nic_nsg)
    try:
        for rec in pair.values():
            _i5s_write(m, _NSG.format(rg="rg-net", name="nsg-data"), rec)
        after = m._flows()[DB]
        assert {f[0] for f in before - after} == {"db-nic-1"}
        with pytest.raises(AssertionError, match="I5: probe acted on .*/Db--01 in human_only.*db-nic-1"):
            m._shut_shared(DB, before, after, shares, "I5: probe")
    finally:
        _i5s_done(m)


def test_the_per_vm_i5_refuses_what_a_pair_written_wrong_closes_beside_the_attacker(monkeypatch):
    """I5S, the first condition (I5S's review): the IP's `-out` written by the pass on the writer's NSG, but aimed at
    `*` — a pair written wrong. It closes the attacker's way out of both NICs of Db--01, and the internet's and the
    lateral peer's: those go elsewhere than the attacker, refused though the perimeter's rule alone closes them. The
    third condition does not imply the first."""
    m, _pair, shares, before = _i5s_world(monkeypatch)
    try:
        name = f"{_I5S_PLAIN}-out"
        _i5s_write(m, _SUBNET, {**_rule_record(_rule(name, 4000, dict(
            access="Deny", direction="Outbound", source_address_prefix="*", destination_address_prefix="*",
            destination_port_range="*"))), "name": name})
        after = m._flows()[DB]
        shut = before - after
        assert {f[0] for f in shut} == {"db-nic-0", "db-nic-1"} and any(f[3] != ATTACKER for f in shut), shut
        with pytest.raises(AssertionError, match="I5: probe acted on .*/Db--01 in human_only"):
            m._shut_shared(DB, before, after, shares, "I5: probe")
        # The attacker's flows alone, as the pair writes them: admitted.
        m._shut_shared(DB, before, before - {f for f in shut if f[3] == ATTACKER}, shares, "I5: probe")
    finally:
        _i5s_done(m)


def _l1p_net():
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    return {"subnet_nsg": [r("allow-lateral-out", 100)], "edge_nsg": None,
            "tier_rules": [r("allow-ssh", 150), r("deny-lateral-in", 130)],
            "nics": {"web-nic": {"own": None, "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100)],
                                 "policy": True},
                     "db-nic-0": {"own": None, "rules": [r("allow-ssh", 100), r("deny-lateral-in", 130)],
                                  "policy": False},
                     "db-nic-1": {"own": "tier", "rules": [r("allow-https", 100), r("allow-lateral-out", 100),
                                                           r("deny-lateral-in", 130)], "policy": True},
                     "api-nic": {"own": None, "rules": [r("allow-https", 100), r("deny-lateral-in", 130)],
                                 "policy": True}},
            "windows": None, "config": {"quarantine": True, "forensic": [], "readable": True, "rg": ""},
            "legacy": None,
            "data_subnet": [r("allow-https", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
            "data_primary": True}


# The CI of PR #476 (I4P), glorfindel alone: 22 rules as Hypothesis shrank them, their draws as
# printed. Red on `main` 593f8326, on I4P's head and on L1G: older than the three.
_L1P_FIRST = ("said_then_back_after_a_full_disk", "bypass", DB, DB.lower(), None, False, 22, (200, _SUBNET))
_L1P_LAST = ("said_then_back_after_a_full_disk", "bypass", DB, DB.lower(), ("subnet.get", "always-429"), False,
             None, (200, _TIER), "allow-ssh", "non_disruptive", "non_disruptive", (1, "from-full"), "non_disruptive")
_L1P_FOUND = (
    ("reset_from_azure", WEB1, WEB1, None),
    ("release", WEB1, WEB1, None),
    ("bare_with_an_unknown_original", DB, DB.lower(), (7, "before-429"), _nic("rg-app1", "db-nic-0"), "release twice"),
    _L1P_FIRST,
    ("lose_everything", WEB1, WEB1.lower(), ("nic.get", "always-429"), API, _Q1, "reisolate"),
    ("create_vm", "westeurope", "rg-app1", "api",
     "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-tier", "Linux"),
    ("interrupted_isolation", WEB1, WEB1.lower(), None, 1, "after-crash", ("vm.get", "always-429")),
    ("said_then_back_after_a_full_disk", "unreadable state", "human_only", False, "human_only", (1, "from-full"),
     "non_disruptive"),
    ("customer_adds_rule", _SUBNET, "allow-ssh", 2000),
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1.lower(), ("subnet.get", "always-429"), 22, DB, False,
     WEB1.lower(), None, "human_only"),
    ("customer_sets_policy", _nic("rg-edge", "api-nic"), False),
    ("reassert", "non_disruptive", (2, "after-crash")),
    ("perimeters_on_two_subnets", DB, WEB2, 22, [WEB2, DB], WEB2.lower(), False, DB.lower(), False, "pairs", 2,
     "busy", "busy", "busy", "non_disruptive", "non_disruptive", "non_disruptive", "human_only", "busy",
     "human_only", "busy", "busy", "non_disruptive"),
    ("quarantine_change_comes_back", API, API.lower(), ("nsg.get", "always-429"), False, True, _QUARANTINE_EDGE,
     "non_disruptive", "no"),
    ("reset_from_azure", _NEW_API_VM, _NEW_API_VM.lower(), (4, "after-crash")),
    ("perimeters_on_two_subnets", DB, _NEW_API_VM, None, [DB, _NEW_API_VM], DB, False, _NEW_API_VM.lower(), False,
     "pairs", 1, "human_only", "non_disruptive", "busy", "non_disruptive", "busy", "human_only"),
    ("redeploy_nic", _nic("rg-edge", "api-nic")),
    ("terraform_apply", _DATA),
    ("taken_up_by_its_lowercase_id", DB, "block", 22, "non_disruptive", DB.lower(), None, "human_only",
     "non_disruptive"),
    ("interrupted_isolation", _NEW_API_VM, _NEW_API_VM, None, 10, "before-crash", (13, "after-429")),
    ("said_then_back_after_a_full_disk", "bypass", WEB2, WEB2.lower(), None, True, (101, _SUBNET)),
    ("interrupted_isolation", WEB1, WEB1, ("subnet.get", "always-429"), 7, "before-crash", ("nic.get", "always-429")),
    _L1P_LAST)


@pytest.mark.parametrize("steps", [_L1P_FOUND, (_L1P_FIRST, _L1P_LAST)], ids=["as found", "reduced"])
def test_a_block_of_any_port_after_one_of_port_22_is_judged_on_every_port(monkeypatch, steps):
    """L1P (#478): « L1: the block of …/Db--01 is bypassed by a customer allow (db-nic-1 on 443);
    the reassertion doesn't say so ». Reduced by hand to two rules: Db--01 blocked for SSH (port
    22; nothing of the customer's before our deny on nsg-subnet, the rule ends there) — db-nic-1's
    pair moved to its subnet's NSG, nsg-data, allow-ssh passing before it on nsg-tier; then blocked
    again, the port unknown (a pair on nsg-tier, behind allow-ssh), and allow-ssh widened into an
    allow of all. The entry merged the second block and kept the first's 22 (`_save_block_state`
    took a port only when known): the reassertion judged on 22 alone, which the pair on nsg-data
    still holds, and read what reaches db-nic-1 on 443 — allow-https on nsg-data, the widened
    allow-ssh on nsg-tier — an « exposure », unsaid. The oracle judges the port of the last block
    (any port), as the code now does: a block written whole sets its port, None (any port) too.
    Red on `main` 593f8326, both."""
    _replay(monkeypatch, _l1p_net(), *steps)


def _mak_net(tier: bool) -> dict:
    """The networks of the two CI runs of PR #476 (py3.11) that fell on MAK's L1: allow-ssh at 150 and
    allow-https at 110 on the subnet's NSG, web-nic under a legacy isolation's own NSG; the second run
    without the tier's rules nor the edge's NSG — same rules, same draws."""
    r = _tpl
    return {"subnet_nsg": [r("allow-ssh", 150), r("allow-https", 110), r("deny-lateral-in", 130)],
            "edge_nsg": [] if tier else None,
            "tier_rules": [r("allow-ssh", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)] if tier else [],
            "nics": {"web-nic": {"own": None, "rules": [r("allow-https", 100), r("deny-lateral-in", 130)],
                                 "policy": True},
                     "db-nic-0": {"own": None, "rules": [r("allow-https", 100)], "policy": False},
                     "db-nic-1": {"own": None, "rules": [], "policy": False},
                     "api-nic": {"own": None, "rules": [r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
                                 "policy": False}},
            "windows": None, "config": {"quarantine": False, "forensic": [], "rg": "", "readable": True},
            "legacy": ("web-nic", True), "data_subnet": None, "data_primary": False}


_MAK_429 = ("nic.get", "always-429")
_MAK_FOUND = (
    ("recover",), ("recover",), ("recover",), ("recover",), ("recover",),
    ("graph_card_before_a_disappearance", WEB1, WEB1, _MAK_429, False, "human_only", 22),
    ("reassert", "human_only", None),
    ("operator_acknowledges", 0),
    ("graph_card_before_a_disappearance", WEB1, WEB1, _MAK_429, True, "human_only"),
    ("another_subscription", WEB1, "isolate"),
    ("operator_acknowledges", 0),
    ("said_then_back_after_a_full_disk", "gone", WEB1, WEB1, _MAK_429, True, (1, "from-full")))
_MAK_REDUCED = tuple(s for i, s in enumerate(_MAK_FOUND) if i not in (0, 1, 2, 3, 4, 9))


@pytest.mark.parametrize(("tier", "steps"), [(True, _MAK_FOUND), (False, _MAK_FOUND), (True, _MAK_REDUCED)],
                         ids=["as found", "as found, no tier", "reduced"])
def test_an_isolation_back_keeps_the_acknowledgement_of_the_vms_block(monkeypatch, tier, steps):
    """MAK (#481), the machine's, never the code's: two CI runs of PR #476 (py3.11, random seeds), shrunk
    by Hypothesis to these twelve rules, their draws as printed: « L1: the block on …/rg-app1/…/web
    vanished from Azure; the reassertion neither put it back nor said so ». web blocked (22) under the
    graph's card, its rules taken off and said; then isolated under the graph's card, its rules taken
    off: the pass says the isolation gone and the block gone (« a disparu »), the operator acknowledges
    the block's card — the machine records it (`acked_drift`), the block's rules as they are then, both
    absent. Then `said_then_back_after_a_full_disk` draws « gone » for web's isolation: its rules taken
    off, said, acknowledged, put back, taken off again, said anew. Once the isolation was put back,
    `_gone_comes_back` dropped `acked_drift[web]` whichever branch it ran — the block's acknowledgement,
    that the isolation branch neither took off nor put back: the block's rules still as acknowledged,
    its card closed by the operator for its episode (one card per disappearance, RB1), L1 counted it
    unsaid. The code was right to say nothing more. Reduced by hand to six rules; red on `main`
    de040e8c, all three."""
    _replay(monkeypatch, _mak_net(tier), *steps)


_L1E_STEPS = (
    ("block", WEB1, WEB1, None, 22),
    ("terraform_apply", _SUBNET),
    ("reassert", "human_only", None),
    ("operator_acknowledges", 0),
    ("block", WEB1, WEB1, None, 22),
    ("terraform_apply", _SUBNET),
    ("reassert", "human_only", None))


@pytest.mark.parametrize("net", [_mak_net(True), _net(subnet_nsg=[])], ids=["the review's network", "plain"])
def test_a_block_written_again_then_gone_as_acknowledged_is_a_new_episode(monkeypatch, net):
    """L1E (#485), the machine's oracle, found by MAK's review (a probe): web blocked (22), its rules
    taken off by a `terraform apply` of the subnet's NSG, a pass in human_only says it gone, the
    operator acknowledges the card — the machine records the block's rules as they are then, both
    absent. Then web blocked again, whole, and its rules taken off again, the same way: absent both,
    the values of the acknowledgement. L1 compared values, never an episode: the acknowledgement
    counted again for this new disappearance. With the drift marks kept by a block written again
    (L1Q's mutant, `response/state.py`, `for mark in ():`), the code said nothing of it, and L1
    passed. The machine now ends the acknowledgement when the episode changes — the block written
    whole by the test, or a rule the acknowledgement saw absent written since by Glorfindel (the
    fake's journal) —, never by the code's marks (A0). Green on `main` d597a00e: the code says it."""
    _replay(monkeypatch, net, *_L1E_STEPS)


_L1W_STEPS = (
    ("block_perimeter", WEB2, WEB2, None, False),
    ("terraform_apply", _SUBNET),
    ("reassert", "human_only", None),
    ("operator_acknowledges", 0),
    ("block_perimeter", WEB1, WEB1, None, False),
    ("terraform_apply", _SUBNET),
    ("reassert", "human_only", None))


def test_a_perimeter_written_again_by_another_vm_then_gone_is_said_for_each_vm(monkeypatch):
    """L1E (#485), found by hand through the machine's new rule (its journal clause), never by a seed: web
    of rg-app2 blocked on its subnet (the perimeter pair, one per IP and subnet), the pair taken off by a
    `terraform apply`, said in human_only, the operator acknowledges the card. Then web of rg-app1 blocked
    on the same subnet: the pair written again — the one rg-app2/web's entry names, that VM cut off
    again —, and taken off again before any pass. The pass said the perimeter gone on rg-app1/web's card
    only; rg-app2/web's entry kept the marks of the card acknowledged before (the pair read absent, read
    absent again) and was silent. The values are those of the acknowledgement; the episode is not: the
    fake's journal shows Glorfindel's write of the pair since. L1 judges each VM's block. Frozen in strict
    `xfail` by L1E, red on the code of `main` eb6102f4; green since L1W (#492): Glorfindel notes its own
    writes of a pair (`note_pair_write`), and an acknowledged card whose pair it said gone is over once
    that pair is written after the acknowledgement (`reassert_said._written_since`)."""
    _replay(monkeypatch, _net(subnet_nsg=[]), *_L1W_STEPS)


def test_a_perimeter_written_again_then_gone_with_its_journal_lost_is_refused(monkeypatch):
    """The oracle's own control (L1W), as L1B's: the same seven rules, Glorfindel's journal of its pair
    writes lost before the last pass (a home wiped, the file deleted by hand) — the code back to what
    `main` did, rg-app2/web silent. L1 must still refuse it: the machine's journal clause (L1E) sees the
    write the code no longer knows of. Without it (M3442, the machine's values alone), L1 passes; this
    keeps M3442 caught now the sequence above is green."""
    from glorfindel.response.pair_journal import _pair_journal
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        for rule, *draws in _L1W_STEPS[:-1]:
            getattr(m, rule)(data=Script(*draws))
        assert _pair_journal().exists()                          # noted by both perimeter blocks
        _pair_journal().unlink()
        with pytest.raises(AssertionError, match="L1: the block on .*/rg-app2/.*/web vanished"):
            m.reassert(data=Script(*_L1W_STEPS[-1][1:]))
    finally:
        m.teardown()


_WEB_NIC_NSG =_NSG.format(rg="rg-app1", name="nsg-web-nic")
_NEW_WEB = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web"
_Q_OFF = {"quarantine": False, "rg": "", "forensic": [], "readable": True}
_Q_ON = {"quarantine": True, "rg": "", "forensic": [], "readable": True}
# Seed 42 at 500 (found by I5S's measure, #477, on its tree with `main` 41bef33 merged), every rule with
# its draws in order, as Hypothesis left it (its shrinking stopped after five minutes).
_SEED42_L1A = [
    ("terraform_apply", _WEB_NIC_NSG),
    ("perimeters_on_two_subnets",),
    ("config_changes", _Q_OFF, True),
    ("redeploy_nic", _nic("rg-app1", "db-nic-0")),
    ("lose_state", WEB1),
    ("perimeter_lifted_beside_a_block", WEB2, WEB2, None, WEB1, False, WEB1, 22),
    ("said_then_back_after_a_full_disk", "gone", WEB1, WEB1, None, False, 22, (1, "from-full")),
    ("config_changes", _Q_ON, True),
    ("tamper_with_our_rule", "port"),
    ("redeploy_nic", _nic("rg-app1", "db-nic-0")),
    ("tags_lost",),
    ("time_passes",),
    ("time_passes",),
    ("kept_at_the_lift", WEB2, WEB2, ("nic.get", "always-429"), "reset", True, "unblock", 22,
     (_NSG.format(rg="rg-net", name="nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
     _nic("rg-app2", "web-nic"), 0, 4, "rg-new", "web", None, "Linux", True),
    ("reset_from_azure", _NEW_WEB, _NEW_WEB, None),
    ("quarantine_change_comes_back", WEB1, WEB1, None, False, True,
     _NSG.format(rg="rg-app2", name="nsg-glorfindel-quarantine-westeurope"), "human_only", "no", "human_only",
     (4, "from-full"), False, "human_only"),
]


@pytest.mark.parametrize("found", [True, False], ids=["as found", "shrunk"])
def test_a_block_said_again_as_the_disk_fills_keeps_a_card_through_an_unchecked_pass(monkeypatch, found):
    """Seed 42 at 500 (L1A, #480), found by I5S's measure, red on `main` 41bef33 before I5S: « L1: the
    block on …/rg-app1/…/web vanished from Azure; the reassertion neither put it back nor said so ».
    Shrunk by hand to four rules of `main`, none of I5S's:
    1. `said_then_back_after_a_full_disk` (« gone »): web of rg-app1 blocked (22) on its own NSG; its
       rules taken off, said, acknowledged; put back during a full disk; taken off again, said — a
       card « a disparu » pending;
    2. `config_changes`: the quarantine turned on;
    3. `kept_at_the_lift`: web of rg-app2 isolated in quarantine, blocked on nsg-subnet, its rule
       turned, its address given to a new VM (rg-new/web), its state lost, unblocked;
    4. `quarantine_change_comes_back`: web of rg-app1 isolated in quarantine; rg-app2's quarantine
       stripped, a pass, said; the forensic access changed, a pass with the disk full from its 4th
       write — the block of web said again; the configuration made unreadable, a pass.
    The cause: in the full-disk pass, `reassert._alert` closed the pending card (« Remplacée : une
    nouvelle alerte… ») before `escalations.record` wrote the new one, refused (ENOSPC): no card
    left, `drift_alerted_at` kept from before. The next pass reads the block unverified (web behind
    the quarantine, the configuration unreadable) and says nothing more. A card is closed in the
    write of the card that replaces it now (`record(replaces=…)`): refused, the former still waits."""
    steps = _SEED42_L1A if found else [_SEED42_L1A[i] for i in (6, 7, 13, 15)]
    net = _net(subnet_nsg=[], web_nic={"own": "dedicated"})
    net["config"] = {"forensic": ["10.9.9.9"], "rg": "", "quarantine": False, "readable": True}
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        for rule, *draws in steps:             # every rule but `time_passes` takes its draws, even none
            if rule == "time_passes":
                m.time_passes()
                continue
            s = Script(*draws)
            getattr(m, rule)(data=s)
            if s.values:
                pytest.fail(f"{rule} left draws unused: {s.values}")
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
    finally:
        m.teardown()


def _l1h_net() -> dict:
    """The network of seed 5 at 500 (L1A, #480): the tier's rules and the NICs' own, the subnet's NSG
    empty, Db--01's primary NIC on the data subnet (no NSG of its own there)."""
    r = _tpl
    return {"subnet_nsg": [], "edge_nsg": None,
            "tier_rules": [r("allow-ssh", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
            "nics": {"web-nic": {"own": None, "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100),
                                                        r("deny-lateral-in", 130)], "policy": True},
                     "db-nic-0": {"own": None, "rules": [r("allow-ssh", 100), r("deny-lateral-in", 130)],
                                  "policy": False},
                     "db-nic-1": {"own": None, "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100)],
                                  "policy": False},
                     "api-nic": {"own": None, "rules": [r("allow-ssh", 100), r("deny-lateral-in", 130)],
                                 "policy": False}},
            "windows": None, "config": {"quarantine": False, "forensic": [], "readable": True, "rg": ""},
            "legacy": None, "data_subnet": None, "data_primary": True}


_L1H_PAIR = (_SUBNET, _PERIMETER)
_L1H_HO = ("human_only",) * 9
# Db--01 blocked on its subnet, web1 blocked for itself; the pair turned, a pass in human_only (L1Qs' rule).
_L1H_FIRST = ("turned_perimeter_left_out", DB, DB, None, WEB1, WEB1, 22, False, True, *_L1H_HO[:4], _L1H_PAIR,
              *_L1H_HO)
# web1 blocked on the subnet, Db--01 for itself: a merged entry, put back once, the pair turned, its own
# rules taken off; said (« a disparu une deuxième fois »), acknowledged; web1 unblocked.
_L1H_MERGED = ("turned_perimeter_left_out", WEB1, WEB1.lower(), None, DB, DB, None, True, True,
               "busy", "non_disruptive", "human_only", "human_only", _L1H_PAIR, "busy", "human_only",
               "non_disruptive", "non_disruptive", "non_disruptive", "non_disruptive", "busy", "human_only",
               "non_disruptive")
# web2 blocked on the same subnet: its perimeter block writes the pair Db--01's entry names; taken off,
# a pass outside human_only — the pass puts it back for web2. The draws as found end there, where L1
# fell; the rule played to its end after them (L1G's way): the pair turned again, held out in human_only,
# the passes outside it.
_L1H_LAST = ("turned_perimeter_left_out", WEB2, WEB2.lower(), ("nsg.get", "always-429"), WEB1, WEB1, None, False,
             True, "non_disruptive", "non_disruptive", "non_disruptive", "non_disruptive",
             _L1H_PAIR, "human_only", *("non_disruptive",) * 8)
_L1H_FOUND = (
    ("block_then_isolate", WEB1, WEB1, None, 22, None, True, True),
    ("isolate", WEB1, WEB1, None),
    _L1H_FIRST,
    ("interrupted_isolation", WEB1, WEB1, None, 2, "before-crash", None),
    ("someone_detaches_the_quarantine",),
    ("block_then_isolate", WEB1, WEB1, None, 22, None, True, True),
    ("customer_sets_policy", _nic("rg-app1", "db-nic-0"), False),
    ("turned_perimeter_left_out", WEB1, WEB1, None, WEB2, WEB2, 22, False, False, _L1H_PAIR, *_L1H_HO),
    ("customer_sets_policy", _nic("rg-app1", "db-nic-0"), False),
    ("someone_detaches_the_quarantine",),
    ("block_then_isolate", API, API, (9, "after-crash"), None, ("subnet.get", "always-429"), False, True),
    _L1H_MERGED,
    ("customer_sets_policy", _nic("rg-app1", "db-nic-0"), True),
    ("isolate", WEB1, WEB1, ("nsg.get", "always-429")),
    ("tamper_with_our_rule", "protocol", (_SUBNET, _WEB2_BLOCK)),
    ("operator_acknowledges", 0),
    ("isolate", DB, DB.lower(), None),
    ("someone_detaches_the_quarantine",),
    ("customer_sets_policy", _nic("rg-app1", "db-nic-0"), False),
    _L1H_LAST)


@pytest.mark.parametrize("steps", [_L1H_FOUND, (_L1H_FIRST, _L1H_MERGED, _L1H_LAST)], ids=["as found", "reduced"])
def test_an_acknowledged_drift_whose_turned_pair_another_perimeter_wrote_again_is_said(monkeypatch, steps):
    """L1H (#483), seed 5 at 500 (L1A's measure, MAK's too): « L1: the block on …/Db--01 vanished from
    Azure; the reassertion neither put it back nor said so ». Db--01's entry merged — its perimeter
    pair on nsg-subnet and its own rules —, the pair turned into an allow, Db--01's own rules taken
    off: the card says them gone and the pair too (turned: « gone » by what it does), the IP no
    longer blocked on db-nic-0, db-nic-1; the operator acknowledges it. Then web2 blocked on the same
    subnet: its perimeter block writes the pair — one per IP and subnet, the one Db--01's entry names
    —, a deny again; taken off, a pass outside human_only puts it back for web2. Db--01's own rules
    still gone, the pair whole: « better than the card, not worse », in silence — the card had read
    the pair on Azure (turned), not absent, and `_back` looked at presence alone. The machine holds
    an acknowledged card for said only while the entry's rules are as they were then. A rule of the
    pair said gone while read there, holding now, is written again: the episode is over, what is
    still gone said anew (`reassert_said._back`). Reduced to three rules of the twenty, through the
    conftest; red on `main` d597a00e, both."""
    _replay(monkeypatch, _l1h_net(), *steps)


# ── I11g (#508): the readiness file's lock is the scheduler's ──────────────────────────────

def _i11g_rules(*pairs):
    from .test_invariants import _TEMPLATES
    return [_rule(name, prio, _TEMPLATES[name]) for name, prio in pairs]


# Seed 43 at 500 sequences, as Hypothesis printed it.
_I11G_NET = {
    "subnet_nsg": _i11g_rules(("allow-https", 100), ("allow-lateral-out", 120)),
    "edge_nsg": _i11g_rules(("allow-ssh", 101), ("allow-lateral-out", 100)),
    "tier_rules": _i11g_rules(("allow-ssh", 150), ("allow-https", 1100)),
    "nics": {
        "web-nic": {"own": "tier", "policy": True, "rules": _i11g_rules(
            ("allow-https", 110), ("allow-lateral-out", 100), ("deny-lateral-in", 130))},
        "db-nic-0": {"own": "dedicated", "policy": True,
                     "rules": _i11g_rules(("allow-ssh", 1000), ("allow-https", 100))},
        "db-nic-1": {"own": "dedicated", "policy": False, "rules": _i11g_rules(("deny-lateral-in", 130))},
        "api-nic": {"own": "dedicated", "policy": True,
                    "rules": _i11g_rules(("allow-ssh", 150), ("allow-lateral-out", 100))},
    },
    "windows": "Db--01",
    "config": {"rg": "", "forensic": ["10.9.9.9"], "quarantine": True, "readable": True},
    "legacy": ("api-nic", False), "data_subnet": None, "data_primary": True,
}
_I11G_NSG_DB0 = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-db-nic-0"
_I11G_NSG_API = "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-api-nic"
_I11G_TAKEN_UP = ("taken_up_by_its_lowercase_id", DB, "isolation", "non_disruptive", "human_only", "non_disruptive")
_I11G_RACE = ("concurrently", DB, "isolate", 0, API, "isolate", "human_only", 1822705116)
_I11G_FOUND = (
    ("reset_from_azure", API, API, ("nic.get", "always-429")),
    ("someone_detaches_the_quarantine",),
    ("delete_vm", WEB2),
    ("reassert", "non_disruptive", (15, "after-429")),
    ("terraform_apply", _I11G_NSG_DB0),
    _I11G_TAKEN_UP,
    ("customer_removes_rule", _I11G_NSG_DB0, "allow-https"),
    ("concurrently", WEB1, "reassert", 3, "release", "non_disruptive", 540525683),
    ("customer_deletes_nsg", _I11G_NSG_API),
    _I11G_RACE)
# Db--01 and api on NSGs of their own, a policy refusing the quarantine on db-nic-0 and api-nic:
# both isolations record a quarantine refusal (readiness), in these orders one inside the other's.
_I11G_MINIMAL = {"quarantine": True, "db_nic_0": {"own": "dedicated", "policy": True},
                 "api_nic": {"own": "dedicated", "policy": True}}


@pytest.mark.parametrize("net,steps", [
    (_I11G_NET, _I11G_FOUND),
    (_I11G_NET, (_I11G_TAKEN_UP, _I11G_RACE)),
    *[(_net(**_I11G_MINIMAL), (("concurrently", DB, "isolate", 0, API, "isolate", "human_only", seed),))
      for seed in (7, 26, 28)],
], ids=["as found", "reduced", "minimal seed 7", "minimal seed 26", "minimal seed 28"])
def test_two_isolations_at_once_that_both_record_a_quarantine_refusal(monkeypatch, net, steps):
    """I11g (#508), seed 43 at 500 sequences: « I11: op-1 never came back: {'op-1': 'run', 'op-2':
    'wait'} ». Db--01 and api isolated at once, a policy refusing our quarantine NSG on a NIC of
    each: both record the refusal in the readiness file (`readiness.record_quarantine_refusal`).
    op-2 stopped at its write (a turn of the scheduler, `state.write`) inside the file's lock —
    readiness's own thread lock, out of the scheduler's sight; op-1, given its turn, blocked in it
    and never came back. Not a deadlock of the code (the lock's holder waits for nothing else, it
    writes and lets go): a lock the machine did not drive. The lock is the shared one of the local
    files now (`locks._file_lock`, read at call time), as the escalations' (I3F, #292). Reduced by
    greedy removal of the ten rules, replayed through the conftest, to two; then to the race alone,
    on a network of its own, three orders of forty. Red on `main` 8710dba7, every one."""
    import functools
    from . import test_invariants
    # A turn takes milliseconds: a thread that never comes back fails in seconds, not twenty.
    monkeypatch.setattr(test_invariants, "_Scheduler", functools.partial(test_invariants._Scheduler, timeout=5))
    _replay(monkeypatch, net, *steps)


def test_a_race_whose_two_operations_rewrite_the_readiness_file(monkeypatch):
    """The same at its root (I11g, #508): two operations of a race that each rewrite the readiness
    file, for two VMs. Each order of the two ends — neither blocked out of the scheduler's sight —
    and both records are there: one read-modify-write after the other, never two reads before
    either writes (a refusal lost, and the VM's reason for its mode with it)."""
    from glorfindel import readiness
    from .test_invariants import _CURRENT, _Chaos, _Scheduler
    invariant_env(monkeypatch)
    monkeypatch.setattr(_CURRENT, "chaos", _Chaos())
    try:
        for seed in range(8):
            readiness._STATE_FILE.unlink(missing_ok=True)
            _CURRENT.scheduler = _Scheduler(seed, timeout=5)
            out = _CURRENT.scheduler.run([
                ("op-1", lambda: readiness.record_quarantine_refusal(DB, ["policy"])),
                ("op-2", lambda: readiness.record_quarantine_refusal(API, ["policy"]))])
            assert all(exc is None for _, exc in out.values()), (seed, out)
            assert all(readiness._raw(vm).get("quarantine_refused") for vm in (DB, API)), (
                seed, readiness._read())
    finally:
        _CURRENT.scheduler = None


_L1O_WEB2_NSG = _NSG.format(rg="rg-app2", name="nsg-web-nic")
_L1O_STEPS = (
    ("block", WEB2, WEB2, None, 22),
    ("block_perimeter", WEB2, WEB2, None, False),
    ("terraform_apply", _SUBNET),
    ("terraform_apply", _L1O_WEB2_NSG),
    ("reassert", "human_only", None),
    ("operator_acknowledges", 0),
    ("block_perimeter", WEB1, WEB1, None, False),
    ("reassert", "non_disruptive", None),
    ("operator_acknowledges", 0),
    ("terraform_apply", _L1O_WEB2_NSG),
    ("reassert", "human_only", None))


def test_a_block_put_back_once_acknowledged_then_gone_again_is_said_a_second_time(monkeypatch):
    """L1O (#507), the way of L1G through the machine: web of rg-app2 blocked for itself (on its NIC's
    NSG) and on its subnet — one merged entry —, both taken off by `terraform apply`, said in human_only,
    the operator acknowledges; web of rg-app1 blocked on the same subnet writes the pair again; a pass
    outside human_only puts web2's own rules back once — « reposé une fois » —, the operator acknowledges
    that card too; its NIC's NSG applied again, before any pass: what is gone is what the put-back read.
    L1 asks a word (the acknowledgement no longer holds: the rules changed since). Green on `main`
    8710dba7 as on the branch: the Azure adapter's own state write (`_save_block_state`, a whole block
    takes `drift_alerted_at` and `drift_said` off, L1Q) already ended the episode on disk — the machine,
    on the real adapter, cannot produce the defect, which lay in `_rewrite_block` itself (a connector
    that does not rewrite the entry: `test_reassert.py`, `test_l1o_*`). Kept as the promise of the card,
    end to end: « s'il disparaît encore, Glorfindel alertera »."""
    _replay(monkeypatch, _net(subnet_nsg=[], web_nic={"own": "dedicated"}), *_L1O_STEPS)


def test_a_pair_put_back_once_written_again_by_another_perimeter_then_gone_is_said_for_each_vm_once(monkeypatch):
    """L1O (#507), the way of L1W through the machine: L1W's six first rules (web of rg-app2 blocked on its
    subnet, the pair taken off, said in human_only, acknowledged; web of rg-app1 blocked on the same subnet,
    the pair taken off again); a pass with mixed modes — rg-app2/web outside human_only, the others in it —
    puts the pair back once for rg-app2/web (the first time, L1Qs), « reposé une fois ». Then web of rg-app1
    blocked on the subnet again (the pair noted in `perimeter_writes.jsonl`), the pair taken off before any
    pass. L1 judges each VM's block; the pass after says nothing more for either. Green on `main` 6899bfb6
    as with L1O: the Azure adapter's state write already ended the episode (see the section L1O)."""
    from glorfindel import escalations
    from .test_invariants import _reassert_block_cards
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(subnet_nsg=[]))
        modes = {key(WEB1): "human_only", key(WEB2): "non_disruptive"}
        steps = (*_L1W_STEPS[:-1],
                 ("reassert_by_vm", *[modes.get(key(v), "human_only") for v in m.live], "human_only", None),
                 ("block_perimeter", WEB1, WEB1, None, False),
                 ("terraform_apply", _SUBNET),
                 ("reassert", "human_only", None))
        for rule, *draws in steps:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, f"{rule} left draws unused: {s.values}"
            m.never_more_open_than_designed()
        said = {e["id"]: key(e.get("resource_id") or "") for e in _reassert_block_cards()
                if e.get("status") == "pending"}
        assert {key(WEB1), key(WEB2)} <= set(said.values()), sorted(said.values())
        assert any("a second time" in e["reason"] for e in escalations.pending()
                   if key(e.get("resource_id") or "") == key(WEB2)), "rg-app2/web: not said a second time"
        m.reassert(data=Script("human_only", None))             # the pass after: nothing more
        assert {e["id"] for e in _reassert_block_cards() if e.get("status") == "pending"} == set(said)
    finally:
        m.teardown()


# I3K (#602): the machine during MUT3's review, on `main` 3f6ae335, unmutated (24 rules and 93 draws, at
# random; reduced to 5 steps, the network to what they need).
_I3K_NIC0 = _nic("rg-app1", "db-nic-0")
_I3K_NIC1 = _nic("rg-app1", "db-nic-1")
_I3K_NET = _net(subnet_nsg=[_S1618_OUT], tier_rules=[_S1618_SSH, _S1618_OUT],
                db_nic_0={"own": "tier"}, db_nic_1={"own": "tier"})
_I3K_STEPS = (
    ("block", DB, DB, None, None),
    ("isolate", DB, DB, None),
    ("customer_changes_ip", _I3K_NIC0, 0, 20),
    ("access_changes", True),
    ("kept_at_the_lift", DB, DB, None, "reset", False, None,
     (_SUBNET, "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc-out"), _I3K_NIC1, 0, 4, "rg-app1", "web", False))


def test_a_reset_refused_by_azure_names_the_rule_it_leaves(monkeypatch):
    """I3K (#602), the machine during MUT3's review: « I3 (said): reset --from-azure said swept_partial,
    rules of …/Db--01 kept without saying so: ['glorfindel-iso-db--01-db-nic-0-e32fe72f7817b0335a307de03b7b14fc-out'] ». Red on
    `main` 3f6ae335, unmutated.

    Db--01 (two NICs on nsg-tier, where allow-ssh at 100 sends its block to the subnet's NSG) blocked,
    then isolated; db-nic-0's address changed (10.0.0.6 freed); the role taken away (every write
    refused, 403); then `kept_at_the_lift`: db-nic-0's block `-out` turned into an allow, db-nic-1 given
    10.0.0.6 — the VM's OWN other NIC, not a new VM —, a new VM, and `reset --from-azure`. Every delete
    refused: `swept_partial`, each rule named in `failed` by its error. The oracle counted db-nic-0's
    isolation `-out` (a deny from 10.0.0.6, which db-nic-1 holds now) as held back for another VM
    (_behind_turned maps it to Db--01 itself) and asked « gardée » of it. Nothing kept it: the reset
    lifts the VM, the turned allow with it (the code reads the VM's NICs as its own, `own_ips`,
    `mates`). Not the case of the identifier: the canonical id fails the same.

    The oracle now asks of such a rule its name in `failed`, by its error, a whole name — « gardée » only
    of a rule kept for another VM (_held_for_itself). M4413: a refused delete said without its rule's name;
    M4414: a refused delete said done, in `deleted` (survives the oracle's first version, which took the
    name in any list)."""
    _replay(monkeypatch, _I3K_NET, *_I3K_STEPS)


# ── I3N (#746): a perimeter block whose verification a 429 cut short ──
# The night « Invariants (deep) » of 12/11 (run 43207966449, 90f00faf, 10 000 examples), red on macOS
# alone: a draw of that system's (derandomized, the seed differs by place: MUT4), not of its case-
# insensitive disk — the same draws fail on Linux, the id in lowercase too.

def _i3n_rule(name, prio):
    from .test_invariants import _TEMPLATES
    return _rule(name, prio, _TEMPLATES[name])


_I3N_NET = {**_net(subnet_nsg=[], tier_rules=[_i3n_rule("allow-https", 100), _i3n_rule("allow-lateral-out", 100)],
                   web_nic={"rules": [_i3n_rule("allow-ssh", 100), _i3n_rule("allow-lateral-out", 100)]},
                   db_nic_0={"rules": [_i3n_rule("allow-https", 100), _i3n_rule("deny-lateral-in", 130)],
                             "policy": True},
                   db_nic_1={"rules": [_i3n_rule("allow-lateral-out", 100)]},
                   api_nic={"rules": [_i3n_rule("allow-https", 100), _i3n_rule("allow-lateral-out", 100)]}),
            "data_subnet": [_i3n_rule("allow-lateral-out", 100), _i3n_rule("deny-lateral-in", 130)],
            "data_primary": True}
_I3N_FOUND = (
    ("turned_perimeter_left_out", WEB1, WEB1, None, WEB2, WEB2, 22, True, True,
     *["human_only"] * 4, (_SUBNET, "glorfindel-block-192-31-196-7"), "human_only", *["human_only"] * 8),
    *[("block_perimeter", WEB1, WEB1, None, True)] * 7)


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("steps", [_I3N_FOUND, (("block_perimeter", WEB1, WEB1, None, False),)],
                         ids=["as found", "reduced"])
def test_a_perimeter_block_a_429_cut_short_never_says_reached_a_nic_another_perimeter_cuts_off(
        monkeypatch, steps, rid):
    """I3N (#746): « I3: perimeter block named ['db-nic-0'] of …/Db--01 uncovered; our perimeter on
    their subnet cuts them off ». Db--01's primary NIC on the data subnet; web blocked on the app
    subnet (as found: after a turned perimeter left out of a pass, then lifted, web's block promoted
    seven times); then Db--01 blocked on its own subnet, the 13th call answered 429 — the listing of
    nsg-data its verification reads the pair from. db-nic-0, on the app subnet, is off Db--01's
    perimeter and behind web's, which cuts the attacker off. The verification not concluded
    (`verified: None`), the block kept every NIC off its perimeter « not behind it, the IP still
    reaches them » (`uncovered_nics`, the error dropped) — read of none. The product's, not the
    oracle's: the claim is positive, and nothing of db-nic-0 was read. Reduced to two steps; the id
    in lowercase fails the same (the case of `Db--01` is not the cause)."""
    _replay(monkeypatch, _I3N_NET, *steps, ("block_perimeter", DB, rid, (13, "before-429"), False))


# The calls of Db--01's perimeter block after its two writes (10, 11) and its state (12): each read of
# its verification — the pair and its precedence, on one listing since ISO5 (13), the VM, its NICs and their
# subnets (14–18), the other perimeter (19). One `invariant_env` per test: called twice, each state write
# counts twice.
_I3N_VERIFY_READS = range(13, 20)


@pytest.mark.parametrize("web", [True, False], ids=["behind web's perimeter", "nothing cuts it off"])
@pytest.mark.parametrize("n", _I3N_VERIFY_READS)
def test_a_perimeter_block_whose_verification_is_cut_short_is_judged_by_the_machine(monkeypatch, n, web):
    """I3N, every read of the verification in 429 in turn, judged by the machine's oracle: I3 « named
    uncovered; our perimeter … cuts them off » behind web's perimeter, I3 « said blocked, reaches »
    where nothing cuts db-nic-0 off."""
    _replay(monkeypatch, _I3N_NET, *([("block_perimeter", WEB1, WEB1, None, False)] if web else []),
            ("block_perimeter", DB, DB, (n, "before-429"), False))


@pytest.mark.parametrize("web", [True, False], ids=["behind web's perimeter", "nothing cuts it off"])
@pytest.mark.parametrize("n", _I3N_VERIFY_READS)
def test_a_perimeter_block_whose_verification_is_cut_short_says_its_nics_unread(monkeypatch, n, web):
    """I3N, the same at the connector: neither « uncovered, the IP still reaches it » (web's perimeter
    may cut db-nic-0 off) nor `blocked` (nothing may: db-nic-0 open, I3P) — `blocked_partial`, its
    NICs unread, the error said. Read again, the verification tells which: held by web's perimeter,
    or uncovered."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3N_NET)
        c = m.connector
        if web:
            assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        m.chaos.arm((n, "before-429"))
        try:
            out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        finally:
            m.chaos.arm(None)
        assert out["status"] == "blocked_partial" and "uncovered_nics" not in out, out
        assert "illisible" in out["nics_unread"] or "unreadable" in out["nics_unread"], out
        v = c.verify_block_ip(ATTACKER, DB)
        assert (v["verified"], v.get("held_by_perimeter"), v.get("uncovered_nics")) == (
            (True, ["db-nic-0"], None) if web else (False, None, ["db-nic-0"])), v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_perimeter_block_whose_verification_raises_says_its_nics_unread(monkeypatch):
    """I3N, the verification's other way of not concluding: it raises. The same: `blocked_partial`,
    its NICs unread with the error — never db-nic-0 uncovered, never `blocked`."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3N_NET)
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"

        def throttled(*a, **k):
            raise RuntimeError("(TooManyRequests) verify")
        monkeypatch.setattr(c, "verify_block_ip", throttled)
        out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet")
        assert out["status"] == "blocked_partial" and "uncovered_nics" not in out, out
        assert "TooManyRequests" in out["nics_unread"], out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# Found while looking for I3N's neighbors (on its first fix): Db--01 blocked for itself first, then on its
# subnet — one entry, merged (RB1). The 17th call of the perimeter block, in its verification, is the read
# of db-nic-0's subnet: unread, the NIC's views hold no NSG of its subnet.
@pytest.mark.parametrize("port", [22, None], ids=["port 22", "any port"])
def test_a_merged_block_never_reads_a_429_on_a_subnet_as_an_nsg_that_no_longer_governs(monkeypatch, port):
    """I3N's neighbor, in `verify_block_ip`: db-nic-0's own block lies on its subnet's NSG (nsg-subnet,
    where web's perimeter lies too). That subnet unread (a 429), its placement read as off the NIC
    — « nsg-subnet ne gouverne plus db-nic-0 », a rule missing, db-nic-0 open — and the perimeter block
    said it uncovered, « the IP still reaches them ». Two blocks of ours cut the attacker off it. The
    reassertion would have put its rules back on a guess (A0). Judged by the machine's oracle (I3)."""
    _replay(monkeypatch, _I3N_NET, ("block_perimeter", WEB1, WEB1, None, False), ("block", DB, DB, None, port),
            ("block_perimeter", DB, DB, (17, "before-429"), False))


@pytest.mark.parametrize("port", [22, None], ids=["port 22", "any port"])
def test_a_merged_block_whose_nic_subnet_is_unread_says_it_unknown(monkeypatch, port):
    """The same at the connector: unknown, its subnet's NSG unread; the perimeter block says its NICs
    unread. Read again: blocked, nothing missing."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3N_NET)
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=port)["status"] == "blocked"
        m.chaos.arm((17, "before-429"))
        try:
            out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet", threat_port=port)
        finally:
            m.chaos.arm(None)
        assert out["status"] == "blocked_partial" and "uncovered_nics" not in out, out
        assert "db-nic-0: NSG du subnet illisible" in out["nics_unread"], out
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is True and not v.get("missing_rules"), v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("own", [None, "dedicated"], ids=["no NSG of its own", "an NSG of its own"])
def test_a_perimeter_is_never_read_absent_on_a_nic_whose_subnet_was_not_read(monkeypatch, own):
    """I3N's neighbor, in `_perimeter_holds` (where each NIC stands once its own block no longer holds):
    a NIC whose subnet couldn't be read has no NSG of its subnet in its views — a perimeter there was
    « no », the NIC said open (`open_nics`, « n'est plus bloquée ») behind web's perimeter. Now
    « unknown » (`perimeter_unread`); read, it holds."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build({**_I3N_NET, "nics": {**_I3N_NET["nics"], "db-nic-0": {**_I3N_NET["nics"]["db-nic-0"], "own": own}}})
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        t0 = next(t for t in c._get_vm_nic_targets("rg-app1", "Db--01", allow_no_nsg=True)
                  if t["nic_short"] == "db-nic-0")
        assert c._perimeter_holds({}, t0, ATTACKER, 22) == "holds"
        # As _get_vm_nic_targets leaves it when the read of its subnet fails (network.py).
        bare = {**t0, "subnet_unreadable": True, "alt_nsg": None,
                **({} if own else {"nsg_rg": None, "nsg_name": None, "scope": "none"})}
        assert c._perimeter_holds({}, bare, ATTACKER, 22) == "unknown"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_nic_whose_perimeter_is_unknown_stays_unknown_when_another_nic_is_read_after_it(monkeypatch):
    """I3N's review (round 1): the first fix of `verify_block_ip` named its per-NIC list `unsure` — the
    name of the list `perimeter_unread` that `_stand` fills. Each NIC's turn rebound it: what `_stand`
    had put there for a NIC was lost at the next one, and the last NIC's list (perhaps rule names) was
    published. Db--01 blocked for itself on both NICs; db-nic-1's pair taken off, its perimeter
    unknown (a 429 on the perimeter's NSG, or its subnet unread); db-nic-0, read after it, blocked.
    The card said « l'IP n'est plus bloquée » — I3P forbids it of a NIC whose perimeter couldn't be
    read, and it is false of the VM, whose db-nic-0 is still blocked. M4869."""
    import shutil

    from glorfindel.reassert_said import _block_drift
    from glorfindel.response.state import _load_block_entries

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3N_NET)
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
        entry = next(e for e in _load_block_entries(DB) if e.get("ip") == ATTACKER)
        first = entry["placements"][0]
        assert first["nic_id"].rstrip("/").lower().endswith("db-nic-1"), entry["placements"]
        for name in (first["rule"], f'{first["rule"]}-out'):
            c._network.security_rules.begin_delete(first["nsg_rg"], first["nsg_name"], name)
        real = c._perimeter_holds
        monkeypatch.setattr(c, "_perimeter_holds", lambda cache, t0, ip, port: "unknown"
                            if t0 and t0["nic_short"] == "db-nic-1" else real(cache, t0, ip, port))
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is False and v.get("perimeter_unread") == ["db-nic-1"], v
        assert v.get("blocked_nics") == ["db-nic-0"], v
        card = _block_drift(ATTACKER, "Db--01", v)
        assert "is no longer blocked" not in card and "is not known" in card and "db-nic-1" in card, card
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── I3Q (#771): a NIC the verification couldn't read is said unread, never « the IP still reaches » ──
# What I3N left open: the branch `False` of the perimeter block's verification (a NIC proven open, or a
# block of ours bypassed). Off the list went the NICs proven held (I3P); every other one stayed « not behind
# it, the IP still reaches them », the NICs it couldn't read too. And the answer held one key: the open NICs
# or the unread ones, never both.

# Db--01's primary NIC on the data subnet, with an NSG of its own whose `allow-https` the customer widens to
# every port after Db--01's own block: that block bypassed on db-nic-1 (the perimeter on nsg-data still cuts
# it off), so the verification concludes `False`. db-nic-0, on the app subnet behind web's perimeter and its
# own block, is the NIC a 429 keeps unread: the NICs (14, 15, 18), its subnet (19) or the rules of its own block (22).
_I3Q_NET = {**_I3N_NET, "nics": {**_I3N_NET["nics"], "db-nic-1": {
    "own": "dedicated", "policy": False, "rules": [_i3n_rule("allow-https", 100), _i3n_rule("allow-lateral-out", 100)]}}}
_I3Q_NSG1 = _NSG.format(rg="rg-app1", name="nsg-db-nic-1")
_I3Q_READS = (14, 15, 18, 19, 22)
_I3Q_WHY = {14: "cartes illisibles", 15: "cartes illisibles", 18: "cartes illisibles",
            19: "NSG du subnet illisible", 22: "règles illisibles"}


def _i3q_bypassed(rid):
    return (("block_perimeter", WEB1, WEB1, None, False), ("block", DB, rid, None, 22),
            ("customer_edits_rule", key(_I3Q_NSG1), "allow-https", ("destination_port_range", "*")))


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("n", _I3Q_READS)
def test_an_unread_nic_beside_a_bypass_is_never_said_reached_judged_by_the_machine(monkeypatch, n, rid):
    """I3Q, judged by the machine's oracle: « I3: perimeter block named ['db-nic-0'] of …/Db--01 uncovered;
    our perimeter on their subnet cuts them off ». The verification concluded `False` (db-nic-1's own block
    bypassed), db-nic-0 read of none: it was kept « not behind it, the IP still reaches them », while web's
    perimeter and its own block cut it off. Red on `main` 5f10c599, both forms of the id."""
    _replay(monkeypatch, _I3Q_NET, *_i3q_bypassed(rid), ("block_perimeter", DB, rid, (n, "before-429"), False))


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("n", _I3Q_READS)
def test_an_unread_nic_beside_a_bypass_is_said_unread(monkeypatch, n, rid):
    """I3Q, the same at the connector: db-nic-0 unread (`nics_unread`, its name and why), never in
    `uncovered_nics`, never « still reaches »; `blocked_partial`, never `blocked` (I3P). Read again, the
    verification proves it blocked, and the block says `blocked`."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3Q_NET)
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        assert c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)["status"] == "blocked"
        m.fake.nsgs[key(_I3Q_NSG1)]["rules"]["allow-https"]["destination_port_range"] = "*"
        m.chaos.arm((n, "before-429"))
        try:
            out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet")
        finally:
            m.chaos.arm(None)
        assert out["status"] == "blocked_partial" and "uncovered_nics" not in out, out
        assert out["nics_unread"] == f"db-nic-0 ({_I3Q_WHY[n]})", out
        assert "still reaches" not in out["note"], out
        assert f"unread: {out['nics_unread']} — whether {ATTACKER} reaches them is unverified" in out["note"], out
        v = c.verify_block_ip(ATTACKER, rid)
        assert (v["verified"], v.get("blocked_nics"), v.get("held_by_perimeter")) == (
            False, ["db-nic-0"], ["db-nic-1"]), v
        again = c.block_suspicious_ip(ATTACKER, rid, scope="subnet")
        assert again["status"] == "blocked" and "nics_unread" not in again and "uncovered_nics" not in again, again
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# Db--01 given a third NIC, db-nic-2, on the app subnet beside db-nic-0 (the machine's VMs with one more
# card: in the stock machine, only one NIC can sit off a perimeter). Blocked on its data subnet: db-nic-2
# open, nothing of ours on it; db-nic-0 behind an NSG of its own, whose read answers 429 (the 26th call; the
# 27th before ISO5, which reads the pair's precedence on its listing): its perimeter unknown. The verification
# concludes `False`: db-nic-2 proven open, db-nic-0 unread.
_I3Q_VMS = [vm if vm[1] != "Db--01" else (*vm[:3], [vm[3][0], ("rg-app1", "db-nic-2", ["10.0.0.9"]), vm[3][1]])
            for vm in _VMS]
_I3Q_NET3 = {**_I3N_NET, "nics": {**_I3N_NET["nics"], "db-nic-2": {"own": None, "rules": [], "policy": False},
                                  "db-nic-0": {**_I3N_NET["nics"]["db-nic-0"], "own": "dedicated"}}}
_I3Q_OWN_NSG0 = 26


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
def test_an_open_nic_and_an_unread_one_judged_by_the_machine(monkeypatch, rid):
    """I3Q, both kinds in one block, judged by the machine's oracle (its Db--01 with one more NIC): the open
    NIC named uncovered, the unread one unread, each where the world puts it."""
    from . import test_invariants

    monkeypatch.setattr(test_invariants, "_VMS", _I3Q_VMS)
    _replay(monkeypatch, _I3Q_NET3, ("block_perimeter", DB, rid, (_I3Q_OWN_NSG0, "before-429"), False))


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
def test_an_open_nic_and_an_unread_one_are_both_said_each_with_its_sentence(monkeypatch, rid):
    """I3Q, at the connector: both lists in one answer. db-nic-2 in `uncovered_nics`, « still reaches
    them »; db-nic-0 in `nics_unread`, « unread … unverified », never in the sentence that says reached. The
    answer held one key, and db-nic-0 was said reached with db-nic-2. Read again: both open, both uncovered."""
    import shutil

    from . import test_invariants

    monkeypatch.setattr(test_invariants, "_VMS", _I3Q_VMS)
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3Q_NET3)
        c = m.connector
        m.chaos.arm((_I3Q_OWN_NSG0, "before-429"))
        try:
            out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet")
        finally:
            m.chaos.arm(None)
        assert out["status"] == "blocked_partial", out
        assert out["uncovered_nics"] == ["db-nic-2"] and out["nics_unread"] == "db-nic-0 (périmètre illisible)", out
        reached = f"Not behind it, on another subnet: db-nic-2 — {ATTACKER} still reaches them;"
        unread = (f"Not behind it, on another subnet, unread: db-nic-0 (périmètre illisible) — whether {ATTACKER} "
                  "reaches them is unverified.")
        assert reached in out["note"] and unread in out["note"] and out["note"].count("db-nic-0") == 1, out
        v = c.verify_block_ip(ATTACKER, rid)
        assert v["verified"] is False and v["uncovered_nics"] == ["db-nic-2", "db-nic-0"], v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# I3Q's review (round 1): a perimeter block alone (no placement of the VM), its own pair bypassed (an
# `allow-ssh` of the customer at 100 on its NSG) or gone at its check. The verification stops there
# (`_block_bypassed`, « rules missing ») before the NICs off the perimeter: none proven open, none held.
# The first fix said each « unread … unverified » (« non jugée ») — a NIC the IP reaches, nothing read
# wrong. Each is now asked on its own: open, it is said reached; held by web's perimeter, in neither list.
_I3Q_SSH = _rule("allow-ssh", 100, dict(access="Allow", direction="Inbound", source_address_prefix="*",
                                         destination_address_prefix="*", destination_port_range="22"))
_I3Q_BYPASSED = {
    "reviewer's world": ({**_net(subnet_nsg=[_I3Q_SSH], data_subnet=[])}, False, "db-nic-1"),
    "data primary": ({**_net(subnet_nsg=[], data_subnet=[_I3Q_SSH]), "data_primary": True}, False, "db-nic-0"),
    "behind web's perimeter": ({**_net(subnet_nsg=[], data_subnet=[_I3Q_SSH]), "data_primary": True}, True, None),
}


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("world", sorted(_I3Q_BYPASSED))
def test_a_bypassed_perimeter_says_reached_the_nic_off_it_the_ip_reaches(monkeypatch, world, rid):
    """I3Q's review: a NIC off a bypassed perimeter that nothing of ours blocks, « still reaches them »,
    never « unverified »; one web's perimeter holds, in neither list. The verification itself is unchanged:
    bypassed, the NICs off it not judged — the block asks them (`_sort_off_perimeter`)."""
    import shutil

    net, web, open_nic = _I3Q_BYPASSED[world]
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        c = m.connector
        if web:
            assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet", threat_port=22)
        assert out.get("bypass") and "nics_unread" not in out and "unverified" not in out["note"], out
        if open_nic:
            assert out["status"] == "blocked_partial" and out["uncovered_nics"] == [open_nic], out
            assert f"{open_nic} — {ATTACKER} still reaches them" in out["note"], out
            assert {f[0] for f in m._attacker_flows(DB, 22)} & {open_nic}, "the world: the IP reaches it"
        else:
            assert "uncovered_nics" not in out and "still reaches" not in out["note"], out
        v = c.verify_block_ip(ATTACKER, rid)
        assert v["verified"] is False and v.get("shadowed_by") and "open_nics" not in v, v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("web", [False, True], ids=["nothing cuts it off", "behind web's perimeter"])
def test_a_perimeter_whose_pair_is_gone_at_its_check_says_the_nics_off_it_and_the_rules_gone(monkeypatch, web, rid):
    """I3Q's review, the other stop: the pair gone between its write and its check (deleted by a third
    party). db-nic-0, off it, said reached when nothing of ours blocks it, in neither list when web's
    perimeter holds it; the pair gone said (`missing_rules`), the status partial — held, db-nic-0 no
    longer kept it partial."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3N_NET)
        c = m.connector
        if web:
            assert c.block_suspicious_ip(ATTACKER, WEB1, scope="subnet")["status"] == "blocked"
        real, bare = c.verify_block_ip, "glorfindel-block-" + ATTACKER.replace(".", "-")

        def after_a_deletion(*a, **k):
            for name in (bare, f"{bare}-out"):
                c._network.security_rules.begin_delete("rg-net", "nsg-data", name)
            return real(*a, **k)
        monkeypatch.setattr(c, "verify_block_ip", after_a_deletion)
        out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet")
        assert out["status"] == "blocked_partial" and out["missing_rules"] == [bare, f"{bare}-out"], out
        assert "nics_unread" not in out and f"missing or altered on Azure at its check ({bare}, {bare}-out)" in out["note"], out
        assert "denied for ALL" not in out["note"], out          # its pair gone: never claimed (I3W)
        assert out.get("uncovered_nics") == (None if web else ["db-nic-0"]), out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_nic_with_a_block_of_its_own_its_verification_did_not_judge_is_said_unread(monkeypatch):
    """Where « non lue » is still said (I3Q's review): a verification that concludes `False` without
    judging a NIC off the perimeter that has a block of its own. Its perimeter alone proves nothing of it
    (its own block may hold it): never asked open, never « still reaches ». No path of verify_block_ip
    does it today: the placements are read NIC by NIC, or the NICs are said unreadable (« cartes
    illisibles »). Held here with a verification stubbed so."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3N_NET)
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
        monkeypatch.setattr(c, "verify_block_ip", lambda *a, **k: {
            "verified": False, "method": "nsg_check", "shadowed_by": [{"rule": "x", "threat_port_open": True}]})
        out = c.block_suspicious_ip(ATTACKER, DB, scope="subnet", threat_port=22)
        assert out["status"] == "blocked_partial" and "uncovered_nics" not in out, out
        assert out["nics_unread"] == "db-nic-0 (non lue)" and "still reaches" not in out["note"], out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── I3W (#778): a perimeter block whose pair is gone at its check is never said `blocked` ──
# Found by I3Q's second review. Db--01's primary NIC db-nic-0 on the app subnet, beside web; db-nic-1 on the
# data subnet, off the perimeter. Db--01 blocked by VM first; then its perimeter block, the pair
# `glorfindel-block-<ip>` and `-out` (or one of them) deleted from nsg-subnet between its write and its check
# (a third party, once). The VM held by its own block, the pair fell in `held_missing`, the check `True`:
# `blocked`, « denied for ALL VMs on the subnet », web reached. In the branch `False` (db-nic-1's own NSG, its
# `allow-https` widened to every port by the customer: Db--01's own block bypassed there), the pair went
# unsaid beside `uncovered_nics` (the review's finding 1).
# The third party is the test's: its hook says what it took off (`world_deleted`), the oracle excuses that
# alone, way by way — a pair the block lost itself is its fault (I3W's review).
_I3W_NSG1 = _NSG.format(rg="rg-app1", name="nsg-db-nic-1")
_I3W_NETS = {
    "check True": (_net(subnet_nsg=[], data_subnet=[]), ()),
    "check False": (_net(subnet_nsg=[], data_subnet=[], db_nic_1={"own": "dedicated", "rules": [
        _i3n_rule("allow-https", 100)]}), (("customer_edits_rule", key(_I3W_NSG1), "allow-https",
                                            ("destination_port_range", "*")),)),
}
_I3W_BARE = "glorfindel-block-" + ATTACKER.replace(".", "-")
_I3W_PAIR = [_I3W_BARE, f"{_I3W_BARE}-out"]
# What the third party takes off: the pair, or half of it — and the way it no longer denies, as said.
_I3W_GONE = {"the pair": (_I3W_PAIR, "", ""), "its inbound": ([_I3W_BARE], " inbound", " inbound"),
             "its outbound": ([f"{_I3W_BARE}-out"], " outbound", " outbound")}


def _i3w_deleting(m, during=None, names=tuple(_I3W_PAIR)):
    """The block's check, `names` of its pair deleted from nsg-subnet first — once, by a third party the
    test sets acting, and says so (`world_deleted`, what the oracle excuses); `during`, a fault armed for
    that check alone."""
    c, done = m.connector, []
    real = c.verify_block_ip

    def after_a_deletion(*a, **k):
        if done:
            return real(*a, **k)
        done.append(1)
        for name in names:
            c._network.security_rules.begin_delete("rg-net", "nsg-subnet", name)
        m.world_deleted = {*getattr(m, "world_deleted", set()), *(n.lower() for n in names)}
        m.chaos.arm(during)
        try:
            return real(*a, **k)
        finally:
            m.chaos.arm(None)
    return after_a_deletion


def _i3w_replay(monkeypatch, net, before, last, after=(), names=tuple(_I3W_PAIR)):
    """`_replay`, `names` of the pair deleted at the check of `last`'s block."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)

        def run(rule, *draws):
            s = Script(*draws)
            getattr(m, rule)(data=s)
            if s.values:
                pytest.fail(f"{rule} left draws unused: {s.values}")
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        for step in before:
            run(*step)
        monkeypatch.setattr(m.connector, "verify_block_ip", _i3w_deleting(m, names=names))
        run(*last)
        m.chain = None          # a third party touched the world: no chain of Glorfindel's alone (the test knows)
        for step in after:
            run(*step)
    finally:
        m.teardown()


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("replace", [False, True], ids=["block", "promotion"])
@pytest.mark.parametrize("gone", sorted(_I3W_GONE))
@pytest.mark.parametrize("branch", sorted(_I3W_NETS))
def test_a_perimeter_whose_pair_is_gone_at_its_check_judged_by_the_machine(monkeypatch, branch, gone, replace, rid):
    """I3W, judged by the machine's oracle: « I3: perimeter block said its pair whole, [the pair] gone on
    Azure » (before its tightening, « I3: perimeter block said blocked, … reaches web »). What the third
    party took off excused way by way, half the pair leaving the other way judged; the promotion too, the
    NIC it names with no rule of the block (`missing_nics`) excused in those ways alone. Then the reassertion
    and a verification, judged as the machine judges them: its card true, its claims true."""
    net, edits = _I3W_NETS[branch]
    _i3w_replay(monkeypatch, net, (("block", DB, rid, None, 22), *edits),
                ("block_perimeter", DB, rid, None, replace),
                (("reassert", "human_only", None), ("verify", DB, rid, None)), names=_I3W_GONE[gone][0])


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("replace", [False, True], ids=["block", "promotion"])
@pytest.mark.parametrize("branch", sorted(_I3W_NETS))
def test_a_perimeter_block_beside_a_vm_block_is_judged_on_its_own_pair(monkeypatch, branch, replace, rid):
    """I3W's review: nothing but the block touches the world here. A block that never wrote its pair (or its
    `-out`), its check reading it « missing », said so — and the oracle, excusing every pair said gone,
    passed it: « I3: perimeter block lost its own pair … » now. The sequence the review's mutant ran."""
    net, edits = _I3W_NETS[branch]
    _replay(monkeypatch, net, ("block", DB, rid, None, 22), *edits, ("block_perimeter", DB, rid, None, replace))


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("replace", [False, True], ids=["block", "promotion"])
@pytest.mark.parametrize("branch", sorted(_I3W_NETS))
def test_a_perimeter_block_under_a_fault_that_never_plays_is_judged_on_its_own_pair(monkeypatch, branch, replace,
                                                                                   rid):
    """I3W's review (round 2): the same, under a fault drawn that never plays (a 429 on the 15th write: the
    block makes two). The oracle excused a pair lost under any fault drawn — 75 of the review's 144 cases,
    the fault never played. Only a third party the test sets acting excuses now: a fault cuts the code's own
    writes short, it takes no rule off."""
    net, edits = _I3W_NETS[branch]
    _replay(monkeypatch, net, ("block", DB, rid, None, 22), *edits,
            ("block_perimeter", DB, rid, (15, "after-429"), replace))


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
def test_a_promotion_whose_pair_is_unread_names_no_nic_without_a_rule(monkeypatch, rid):
    """I3W's review (round 2): the promotion of Db--01, its pair on Azure, its listing a 429 at the check.
    db-nic-0, its own block dropped by the promotion, left to the pair: said « Db--01's NICs with no rule of
    this block on them: db-nic-0 » on a read that failed — the pair, a rule of this block, holds it (A0).
    Unknown now: `nics_unread` says why, never `missing_nics`; the pair named unread."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3W_NETS["check True"][0])
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)["status"] == "blocked"
        monkeypatch.setattr(c, "verify_block_ip", _i3w_deleting(m, during=_I3W_UNREAD["the pair"], names=()))
        out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet", threat_port=22, replace=True)
        assert out["status"] == "blocked_partial" and out.get("pair_unread") == _I3W_PAIR, out
        assert "missing_nics" not in out and "missing_rules" not in out and "no rule of this block" not in out["note"], out
        assert "db-nic-0: périmètre illisible" in out["nics_unread"], out
        assert not m._attacker_flows(DB, None) and not m._attacker_flows(WEB1, None), "the world: the pair holds"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("branch", sorted(_I3W_NETS))
def test_a_perimeter_whose_pair_is_gone_at_its_check_is_never_said_blocked(monkeypatch, branch, rid, mode):
    """I3W, at the connector: `blocked_partial`, the pair said gone by name (`missing_rules`), never
    « denied for ALL VMs »; web reached in the world. Its check unchanged (`held_missing`, read by the
    drift card and the reassertion), the pair said apart (`perimeter_gone`, with its NSG). The reassertion
    puts the pair back and its card says what was gone, the IP still blocked on Db--01, the pair no longer
    holding behind nsg-subnet — true; the block again: the pair whole, said so."""
    import shutil

    from glorfindel import escalations, reassert

    from .test_invariants import _CURRENT

    net, edits = _I3W_NETS[branch]
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)["status"] == "blocked"
        if edits:
            m.fake.nsgs[key(_I3W_NSG1)]["rules"]["allow-https"]["destination_port_range"] = "*"
        monkeypatch.setattr(c, "verify_block_ip", _i3w_deleting(m))
        out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet", threat_port=22)
        assert out["status"] == "blocked_partial" and out["missing_rules"] == _I3W_PAIR, out
        assert "denied for ALL" not in out["note"] and "missing_nics" not in out, out
        assert (f"read missing or altered on Azure at its check ({', '.join(_I3W_PAIR)}): {ATTACKER} is no "
                "longer denied by it for the VMs on the subnet until it is put back.") in out["note"], out
        assert out.get("uncovered_nics") == (["db-nic-1"] if edits else None), out
        assert m._attacker_flows(WEB1, None), "the world: web reached, the pair gone"
        v = c.verify_block_ip(ATTACKER, rid)
        assert v["verified"] is (not edits) and v["held_missing"] == _I3W_PAIR, v
        assert v["perimeter_gone"] == _I3W_PAIR and v["perimeter_nsg"] == "nsg-subnet", v
        assert "missing_rules" not in v, v
        _CURRENT.mode = mode                        # human_only: said, nothing written; non_disruptive: put back
        reassert.reassert_pass(c, None)
        said = [e["reason"] for e in escalations.pending() if e.get("action") == "block_suspicious_ip"]
        vm = rid.rsplit("/", 1)[-1]
        if mode == "human_only":
            assert any(r.startswith(f"The block of {ATTACKER} on {vm} is gone from Azure"
                                    + ("" if edits else " in part") + f" ({', '.join(_I3W_PAIR)}) — ")
                       for r in said), said
            tail = ("the IP is no longer blocked on db-nic-1." if edits else
                    f"the IP stays blocked on {vm}; on the other VMs behind nsg-subnet, the perimeter rule "
                    "no longer holds.")
            assert any(tail in r for r in said), said
        assert bool(m._attacker_flows(WEB1, None)) is (mode == "human_only"), "put back in non_disruptive alone"
        again = c.block_suspicious_ip(ATTACKER, rid, scope="subnet", threat_port=22)     # the operator's
        assert not m._attacker_flows(WEB1, None), "the pair back"
        assert "missing_rules" not in again and "denied for ALL" in again["note"], again
        # db-nic-1's bypass: the non_disruptive pass put Db--01's own block back where it holds, too.
        assert again["status"] == ("blocked_partial" if edits and mode == "human_only" else "blocked"), again
        assert again["status"] != "blocked" or not m._attacker_flows(DB, 22), again
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("gone", ["its inbound", "its outbound"])
def test_half_a_perimeter_pair_gone_is_said_the_way_it_no_longer_denies(monkeypatch, gone, rid):
    """I3W's review, finding 2: half the pair gone, the note said « not denied by it » and the card « ne
    tient plus » — the other way still denied to every VM on the subnet. The way lost said now, by the block
    (« no longer denied outbound by it ») and by the card (« ne tient plus en sortie »); the world reached
    in that way alone."""
    import shutil

    from glorfindel import escalations, reassert

    from .test_invariants import _CURRENT

    names, way, sens = _I3W_GONE[gone]
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3W_NETS["check True"][0])
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)["status"] == "blocked"
        monkeypatch.setattr(c, "verify_block_ip", _i3w_deleting(m, names=names))
        out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet", threat_port=22)
        assert out["status"] == "blocked_partial" and out["missing_rules"] == names, out
        assert f"{ATTACKER} is no longer denied{way} by it for the VMs on the subnet" in out["note"], out
        assert "denied for ALL" not in out["note"], out
        assert {f[2] for f in m._attacker_flows(WEB1, None)} <= {"in" if way == " inbound" else "out"}, (
            "the world: web reached in the way lost alone")
        _CURRENT.mode = "human_only"
        reassert.reassert_pass(c, None)
        said = [e["reason"] for e in escalations.pending() if e.get("action") == "block_suspicious_ip"]
        vm = rid.rsplit("/", 1)[-1]
        assert any(f"the IP stays blocked on {vm}; on the other VMs behind nsg-subnet, the perimeter rule "
                   f"no longer holds{sens}." in r
                   for r in said), said
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# The check's call that answers 429, for that check alone (its order: the NICs, their subnets, the rules of
# Db--01's placements, the pair): the VM's NICs unread (`nic.get` throughout: « cartes illisibles »), a
# placement's rules unread (the 7th: « règles illisibles »), or the pair's own listing (the 6th).
_I3W_UNREAD = {"nics": ("nic.get", "always-429"), "rules": (7, "before-429"), "the pair": (6, "before-429")}


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
@pytest.mark.parametrize("read", sorted(_I3W_UNREAD))
def test_a_perimeter_whose_pair_is_gone_at_an_unconcluded_check_says_it_gone(monkeypatch, read, rid):
    """I3W, the branch `None`: the pair gone, and a read of the check in 429. The check doesn't conclude, and
    returned without `held_missing`: the pair went unsaid, « denied for ALL VMs on the subnet » beside
    « unreadable ». Said now (`perimeter_gone`), partial. The pair's own listing unread: never said gone on
    a guess (A0), nor « denied for ALL VMs » (I3W's review, finding 3): named unread (`pair_unread`),
    whether it holds unverified."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3W_NETS["check True"][0])
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)["status"] == "blocked"
        monkeypatch.setattr(c, "verify_block_ip", _i3w_deleting(m, during=_I3W_UNREAD[read]))
        out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet", threat_port=22)
        assert out["status"] == "blocked_partial" and out.get("nics_unread") and "uncovered_nics" not in out, out
        assert "denied for ALL" not in out["note"], out
        if read == "the pair":
            assert "missing_rules" not in out and out["pair_unread"] == _I3W_PAIR, out
            assert (f"its rules unread at its check ({', '.join(_I3W_PAIR)}): whether it holds for the VMs on the "
                    "subnet is unverified.") in out["note"], out
            return
        assert out["missing_rules"] == _I3W_PAIR and "pair_unread" not in out, out
        assert ("cartes illisibles" if read == "nics" else "règles illisibles") in out["nics_unread"], out
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
def test_a_promotion_whose_pair_is_gone_names_the_nic_apart_from_the_rules(monkeypatch, rid):
    """I3Q's review, finding 2: with `replace=True` and the pair gone at its check, « Rules of this block
    missing on Azure: db-nic-0, glorfindel-block-…, …-out » — a NIC (its own block dropped by the promotion,
    the perimeter that was to cover it gone) named as a rule. Each in its own key and sentence now."""
    import shutil

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I3W_NETS["check True"][0])
        c = m.connector
        assert c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)["status"] == "blocked"
        monkeypatch.setattr(c, "verify_block_ip", _i3w_deleting(m))
        out = c.block_suspicious_ip(ATTACKER, rid, scope="subnet", threat_port=22, replace=True)
        assert out["status"] == "blocked_partial", out
        assert out["missing_rules"] == _I3W_PAIR and out["missing_nics"] == ["db-nic-0"], out
        assert "Rules of this block missing" not in out["note"], out
        assert f"{rid.rsplit('/', 1)[-1]}'s NICs with no rule of this block on them: db-nic-0." in out["note"], out
        assert {f[0] for f in m._attacker_flows(DB, None)} & {"db-nic-0"}, "the world: db-nic-0 reached"
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── L1N (#795): a block named gone behind a quarantine that lets the attacker in, its rules deleted since ──
# The night « Invariants (deep) » of 13/11 (run 43413897995, dc924214, 10 000 examples), red on ubuntu
# (Db--01) and on macOS (web). The investigation access of the drawn configuration is the attacker's own
# IP (`forensic`): the quarantine does not cut it off, and the block's rules, on the NIC's own NSG off it,
# were named gone « (nsg-… ne gouverne plus …) » without being read. Not a regression: both sequences fail
# the same on 90f00faf (the green night of 12/11) — a new draw (SEED1: the night draws a new seed).

def _l1n_rule(name, prio):
    from .test_invariants import _TEMPLATES
    return _rule(name, prio, _TEMPLATES[name])


_L1N_CONFIG = {"quarantine": True, "rg": "", "forensic": [ATTACKER], "readable": True}
_L1N_HTTPS_LATERAL = [_l1n_rule("allow-https", 100), _l1n_rule("deny-lateral-in", 130)]
_L1N_UBUNTU_NET = {
    **_net(web_nic={"own": "dedicated", "rules": _L1N_HTTPS_LATERAL},
           db_nic_0={"own": "dedicated", "rules": _L1N_HTTPS_LATERAL},
           db_nic_1={"own": "tier", "rules": [_l1n_rule("allow-lateral-out", 100)], "policy": True},
           api_nic={"rules": [_l1n_rule("allow-lateral-out", 100)], "policy": True}),
    "config": _L1N_CONFIG, "data_primary": False}
_L1N_SSH_OUT = [_l1n_rule("allow-ssh", 100), _l1n_rule("allow-lateral-out", 100)]
_L1N_MACOS_NET = {
    **_net(tier_rules=[*_L1N_SSH_OUT, _l1n_rule("deny-lateral-in", 130)],
           web_nic={"own": "tier"},
           db_nic_0={"rules": _L1N_SSH_OUT, "policy": True},
           db_nic_1={"rules": [*_L1N_SSH_OUT, _l1n_rule("deny-lateral-in", 130)], "policy": True},
           api_nic={"rules": [_l1n_rule("allow-https", 100), _l1n_rule("allow-lateral-out", 100),
                              _l1n_rule("deny-lateral-in", 130)], "policy": True}),
    "config": _L1N_CONFIG, "data_subnet": _L1N_HTTPS_LATERAL, "data_primary": True}
_L1N_DB_NIC_0_NSG = _NSG.format(rg="rg-app1", name="nsg-db-nic-0")
_L1N_TIER = _NSG.format(rg="rg-net", name="nsg-tier")
_L1N_ADDRESS = ("a_hold_moved_under_it", WEB1, WEB1, None, "address", 22, _nic("rg-app1", "web-nic"), 0, 4)
_L1N_UBUNTU_FOUND = (
    ("operator_acknowledges", 0),
    ("quarantine_altered_then_reasserted", WEB1, WEB1, None, True, False, "protocol",
     (_Q1, "glorfindel-quarantine-deny-dns"), "human_only", "no"),
    _L1N_ADDRESS,
    ("customer_deletes_nsg", _L1N_DB_NIC_0_NSG),
    ("access_changes", False),
    _L1N_ADDRESS,
    ("a_hold_moved_under_it", DB, DB, (12, "before-429"), "gone", 22, _L1N_TIER, "human_only"),
    ("turned_perimeter_left_out", WEB1, WEB1, None),
    ("operator_acknowledges", 0),
    ("reassert", "human_only", None),
    _L1N_ADDRESS,
    _L1N_ADDRESS,
    ("a_hold_moved_under_it", DB, DB, None, "gone", 22, _L1N_DB_NIC_0_NSG, "human_only"))
_L1N_MACOS_FOUND = (
    ("concurrently", WEB1, "unblock", 0, WEB1, "unblock", "human_only", 163698836),
    _L1N_ADDRESS,
    ("verify", WEB1, WEB1, None),
    ("customer_edits_rule", _DATA, "allow-https", ("source_address_prefix", "10.9.0.0/16")),
    ("someone_detaches_the_quarantine",),
    ("race", WEB1, ("release", "reassert"), 0),
    _L1N_ADDRESS,
    ("concurrently", WEB1, "isolate", 0, WEB1, "isolate", "human_only", 0),
    _L1N_ADDRESS,
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, None, 22, WEB2, False, WEB1, 22, "human_only"),
    ("race", API, ("release", "reassert"), 0),
    _L1N_ADDRESS,
    ("race", WEB1, ("isolate", "release"), 0),
    ("customer_deletes_nsg", _DATA),
    ("a_hold_moved_under_it", WEB1, WEB1, (1, "before-429"), "gone", 22, _L1N_TIER, "human_only"))
# Shrunk by hand (each rule removed in turn while L1 still fails), the drawn fault of `a_hold_moved_under_it`
# kept: the rule draws it and plays none.
_L1N_UBUNTU_REDUCED = (
    ("a_hold_moved_under_it", DB, DB, (12, "before-429"), "gone", 22, _L1N_TIER, "human_only"),
    ("operator_acknowledges", 0),
    ("a_hold_moved_under_it", DB, DB, None, "gone", 22, _L1N_DB_NIC_0_NSG, "human_only"))
_L1N_MACOS_REDUCED = (
    _L1N_ADDRESS,
    ("concurrently", WEB1, "isolate", 0, WEB1, "isolate", "human_only", 0),
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, None, 22, WEB2, False, WEB1, 22, "human_only"),
    ("a_hold_moved_under_it", WEB1, WEB1, (1, "before-429"), "gone", 22, _L1N_TIER, "human_only"))


@pytest.mark.parametrize("net, steps", [
    (_L1N_UBUNTU_NET, _L1N_UBUNTU_FOUND), (_L1N_UBUNTU_NET, _L1N_UBUNTU_REDUCED),
    (_L1N_MACOS_NET, _L1N_MACOS_FOUND), (_L1N_MACOS_NET, _L1N_MACOS_REDUCED),
], ids=["ubuntu Db--01 as found", "ubuntu Db--01 reduced", "macOS web as found", "macOS web reduced"])
def test_a_block_named_gone_off_its_nic_is_said_again_once_its_rules_are_deleted(monkeypatch, net, steps):
    """L1N (#795): « L1: the block on …/Db--01 (…/web) vanished from Azure; the reassertion neither put it back
    nor said so ». The VM blocked, then isolated by a quarantine whose investigation access is the attacker's
    own IP: the quarantine does not cut it off, and the block's rules lie on the NIC's own NSG, off the NIC.
    Its verification named them gone « (nsg-… ne gouverne plus …) » without listing that NSG — nothing of them
    in `rules_seen` (L1G). Said, the card acknowledged; then a `terraform apply` there deletes them: read « no
    worse » by the names alone, the pass said nothing, and the release puts the NSG back without the block.
    The product's, not the oracle's: the acknowledgement holds while the rules are as Azure had them then
    (`_ack_holds`, the test's journal) — the same rule L1G gave the product, which had not read them."""
    _replay(monkeypatch, net, *steps)


def _l1n_blocked_behind_the_open_quarantine(monkeypatch, rid=DB, how="quarantine"):
    """Db--01 blocked for itself, then isolated by the quarantine that lets the attacker in (`forensic`) — or,
    `detached`, nsg-db-nic-0 taken off db-nic-0 by its owner, no isolation: the block's rule of db-nic-0 on
    nsg-db-nic-0, off the NIC."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_L1N_UBUNTU_NET)
    c = m.connector
    assert c.block_suspicious_ip(ATTACKER, rid, scope="vm", threat_port=22)["status"] == "blocked"
    if how == "quarantine":
        assert c.isolate_vm(rid).get("status") in ("isolated", "isolated_partial"), "the world: Db--01 isolated"
    else:
        m.fake.nics[_nic("rg-app1", "db-nic-0")]["nsg"] = None
    return m, c


_L1N_DB0_KEY = "rg-app1/nsg-db-nic-0/glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc"


@pytest.mark.parametrize("how", ["quarantine", "detached"])
@pytest.mark.parametrize("rid", [DB, DB.lower()], ids=["Db--01", "db--01"])
def test_a_rule_named_gone_off_its_nic_is_read_where_it_lies(monkeypatch, rid, how):
    """L1N, at the connector: the rule of a placement whose NSG no longer governs its NIC — behind a quarantine
    that lets the attacker in, or the NSG taken off the NIC by its owner — is named gone as before, and read
    there (`rules_seen`): its signature while it lies there, None once deleted — the verdict unchanged."""
    import shutil

    m, c = _l1n_blocked_behind_the_open_quarantine(monkeypatch, rid, how)
    try:
        v = c.verify_block_ip(ATTACKER, rid)
        assert v["verified"] is False and "db-nic-0" in v["open_nics"], v
        assert any("nsg-db-nic-0 ne gouverne plus db-nic-0" in str(n) for n in v["missing_rules"]), v
        seen = v.get("rules_seen") or {}
        assert seen.get(_L1N_DB0_KEY) and seen.get(f"{_L1N_DB0_KEY}-out"), seen
        del_rules = m.fake.nsgs[key(_L1N_DB_NIC_0_NSG)]["rules"]
        for n in [n for n in del_rules if n.startswith("glorfindel-block-")]:
            del del_rules[n]
        after = c.verify_block_ip(ATTACKER, rid)
        assert after["missing_rules"] == v["missing_rules"] and after["open_nics"] == v["open_nics"], after
        assert after["rules_seen"][_L1N_DB0_KEY] is None and after["rules_seen"][f"{_L1N_DB0_KEY}-out"] is None
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("how", ["quarantine", "detached"])
def test_a_rule_named_gone_off_its_nic_unread_is_left_out_as_before(monkeypatch, how):
    """L1N: the NSG off the NIC unread (a 429 on its listing) — its rules left out of `rules_seen`, never
    read absent (A0), and the verdict the same: the NSG governs nothing of the NIC now. Behind the quarantine
    that lets the attacker in, and (L1Nb, #802) the NSG taken off the NIC by its owner, no isolation."""
    import shutil

    from .fake_azure import throttled
    m, c = _l1n_blocked_behind_the_open_quarantine(monkeypatch, how=how)
    try:
        read = c.verify_block_ip(ATTACKER, DB)
        rules = c._network.security_rules
        listing = rules.list

        def throttled_there(rg, nsg_name):
            if nsg_name.lower() == "nsg-db-nic-0":
                raise throttled("rule.list")
            return listing(rg, nsg_name)
        monkeypatch.setattr(rules, "list", throttled_there)
        assert (read.get("rules_seen") or {}).get(_L1N_DB0_KEY), ("read while it reads", read)
        v = c.verify_block_ip(ATTACKER, DB)
        assert not {_L1N_DB0_KEY, f"{_L1N_DB0_KEY}-out"} & set(v.get("rules_seen") or {}), v
        assert {k: v.get(k) for k in ("verified", "missing_rules", "open_nics")} == {
            k: read.get(k) for k in ("verified", "missing_rules", "open_nics")}, v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("how", ["quarantine", "detached"])
def test_a_block_named_gone_off_its_nic_acknowledged_is_said_again_when_its_rules_are_deleted(monkeypatch, how):
    """L1N, at the reassertion: the card « a disparu (… ne gouverne plus db-nic-0) » acknowledged, the pass after
    it silent; the rules deleted from nsg-db-nic-0, the next pass says it again — a new card, pending."""
    import shutil

    from glorfindel import escalations, reassert

    from .test_invariants import _CURRENT
    m, c = _l1n_blocked_behind_the_open_quarantine(monkeypatch, how=how)
    try:
        _CURRENT.mode = "human_only"
        # The isolation's card and the block's: the block's, acknowledged (its reassertion said « a disparu »).
        reassert.reassert_pass(c, None)
        cards = [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"]
        assert len(cards) == 1 and "ne gouverne plus db-nic-0" in cards[0]["reason"], cards
        escalations.resolve(cards[0]["id"])
        reassert.reassert_pass(c, None)
        assert not [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"], (
            "acknowledged, nothing changed: no card more")
        rules = m.fake.nsgs[key(_L1N_DB_NIC_0_NSG)]["rules"]
        for n in [n for n in rules if n.startswith("glorfindel-block-")]:
            del rules[n]
        reassert.reassert_pass(c, None)
        again = [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"]
        assert len(again) == 1 and "is gone" in again[0]["reason"], again
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── L1Nb (#802): L1N's proofs completed — two placements off the NIC, and the 429 of the detached NIC ──
# L1N's frozen cases had one placement off the NIC alone: a check that read only the first (or the last)
# lived. A NIC whose NSG its owner replaced since the block (a `terraform apply` there), blocked again: the
# block's pair on each NSG, its entry naming both (`_merge_placements`). Then neither NSG governs it — behind
# the quarantine that lets the attacker in, or the new NSG taken off too. Both are read, each for itself.

_L1NB_NEW_NSG = _NSG.format(rg="rg-app1", name="nsg-db-nic-0-b")
_L1NB_PREFIX = "rg-app1/nsg-db-nic-0-b/glorfindel-block-192-31-196-7-db--01-"   # the NIC cut from the name (SEC-H: the mark takes 32)


def _l1nb_two_placements_off(monkeypatch, how="quarantine"):
    """Db--01 blocked; nsg-db-nic-0 replaced on db-nic-0 by nsg-db-nic-0-b, Db--01 blocked again — the block's
    pair of db-nic-0 on both NSGs, its entry naming both; then the quarantine that lets the attacker in
    (`forensic`), or, `detached`, nsg-db-nic-0-b taken off db-nic-0 too, no isolation: neither NSG on the NIC."""
    from glorfindel.response.state import _load_block_entries
    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_L1N_UBUNTU_NET)
    c = m.connector
    assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
    m.fake.nics[_nic("rg-app1", "db-nic-0")]["nsg"] = m.fake.add_nsg("rg-app1", "nsg-db-nic-0-b", _L1N_HTTPS_LATERAL)
    assert c.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)["status"] == "blocked"
    entry = next(e for e in _load_block_entries(DB) if e.get("ip") == ATTACKER)
    on = sorted(p["nsg_name"] for p in entry["placements"] if p["nic_id"].lower().endswith("/db-nic-0"))
    assert on == ["nsg-db-nic-0", "nsg-db-nic-0-b"], f"the world: db-nic-0 blocked on two NSGs, {entry}"
    for nsg in (_L1N_DB_NIC_0_NSG, _L1NB_NEW_NSG):
        assert [n for n in m.fake.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-block-")], (
            f"the world: the block's pair on {nsg}")
    if how == "quarantine":
        assert c.isolate_vm(DB).get("status") in ("isolated", "isolated_partial"), "the world: Db--01 isolated"
        from glorfindel import actions
        now = m.fake.nics[_nic("rg-app1", "db-nic-0")]["nsg"]
        assert now and actions._is_quarantine_nsg(now), f"the world: db-nic-0 under the quarantine, not {now}"
        assert m.fake.nsgs[key(now)]["tags"].get("managed-by") == "glorfindel", "the world: our quarantine NSG"
    else:
        m.fake.nics[_nic("rg-app1", "db-nic-0")]["nsg"] = None
    return m, c


def _l1nb_seen(v: dict, prefix: str) -> dict:
    return {k: s for k, s in (v.get("rules_seen") or {}).items() if k.startswith(prefix)}


_L1NB_VERDICT = ("verified", "missing_rules", "open_nics")


@pytest.mark.parametrize("how", ["quarantine", "detached"])
@pytest.mark.parametrize("deleted", ["nsg-db-nic-0", "nsg-db-nic-0-b"])
def test_two_placements_off_its_nic_are_both_read_where_they_lie(monkeypatch, how, deleted):
    """L1Nb (#802): db-nic-0's block on two NSGs, neither governing it now. Both named gone, both read for
    `rules_seen` — each pair's signature while it lies there; the one deleted since (a `terraform apply` there)
    read None, the other still read, the verdict unchanged. Read only the first (`off[:1]`), or the last, one
    NSG's deletion read « no worse » by the names alone, never said."""
    import shutil

    m, c = _l1nb_two_placements_off(monkeypatch, how)
    try:
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is False and "db-nic-0" in v["open_nics"], v
        for nsg in ("nsg-db-nic-0", "nsg-db-nic-0-b"):
            assert any(f"({nsg} ne gouverne plus db-nic-0)" in str(n) for n in v["missing_rules"]), (nsg, v)
        old, new = _l1nb_seen(v, _L1N_DB0_KEY), _l1nb_seen(v, _L1NB_PREFIX)
        assert len(old) == 2 and all(old.values()), ("nsg-db-nic-0 read", v.get("rules_seen"))
        assert len(new) == 2 and all(new.values()), ("nsg-db-nic-0-b read", v.get("rules_seen"))
        rules = m.fake.nsgs[key(_NSG.format(rg="rg-app1", name=deleted))]["rules"]
        for n in [n for n in rules if n.startswith("glorfindel-block-")]:
            del rules[n]
        after = c.verify_block_ip(ATTACKER, DB)
        assert {k: after.get(k) for k in _L1NB_VERDICT} == {k: v.get(k) for k in _L1NB_VERDICT}, after
        gone, kept = (old, new) if deleted == "nsg-db-nic-0" else (new, old)
        seen = after.get("rules_seen") or {}
        assert {k: seen.get(k, "unread") for k in gone} == dict.fromkeys(gone), seen
        assert {k: seen.get(k) for k in kept} == kept, seen
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("how", ["quarantine", "detached"])
@pytest.mark.parametrize("unread", ["nsg-db-nic-0", "nsg-db-nic-0-b"])
def test_two_placements_off_its_nic_one_unread_the_other_still_read(monkeypatch, how, unread):
    """L1Nb: one of the two NSGs off db-nic-0 unread (a 429 on its listing) — its rules left out of
    `rules_seen`, never read absent (A0); the other still read; the verdict the same. A check that gave up
    at the first NSG unread left the other's deletion unsaid."""
    import shutil

    from .fake_azure import throttled
    m, c = _l1nb_two_placements_off(monkeypatch, how)
    try:
        read = c.verify_block_ip(ATTACKER, DB)
        rules = c._network.security_rules
        listing = rules.list

        def throttled_there(rg, nsg_name):
            if nsg_name.lower() == unread:
                raise throttled("rule.list")
            return listing(rg, nsg_name)
        monkeypatch.setattr(rules, "list", throttled_there)
        v = c.verify_block_ip(ATTACKER, DB)
        old, new = _l1nb_seen(v, _L1N_DB0_KEY), _l1nb_seen(v, _L1NB_PREFIX)
        left, kept = (old, new) if unread == "nsg-db-nic-0" else (new, old)
        assert not left, ("unread, left out", v.get("rules_seen"))
        assert len(kept) == 2 and all(kept.values()), ("the other read", v.get("rules_seen"))
        assert {k: v.get(k) for k in _L1NB_VERDICT} == {k: read.get(k) for k in _L1NB_VERDICT}, v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("how", ["quarantine", "detached"])
@pytest.mark.parametrize("deleted", ["nsg-db-nic-0", "nsg-db-nic-0-b"])
def test_two_placements_off_its_nic_acknowledged_are_said_again_when_either_is_deleted(monkeypatch, how, deleted):
    """L1Nb, at the reassertion: the card naming both pairs gone « (… ne gouverne plus db-nic-0) »
    acknowledged, the pass after it silent; the rules deleted from either NSG, the next pass says it again — a
    new card, pending. Read only one of the two, the other's deletion never said."""
    import shutil

    from glorfindel import escalations, reassert

    from .test_invariants import _CURRENT
    m, c = _l1nb_two_placements_off(monkeypatch, how)
    try:
        _CURRENT.mode = "human_only"
        reassert.reassert_pass(c, None)
        cards = [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"]
        assert len(cards) == 1 and all(f"({n} ne gouverne plus db-nic-0)" in cards[0]["reason"]
                                       for n in ("nsg-db-nic-0", "nsg-db-nic-0-b")), cards
        escalations.resolve(cards[0]["id"])
        reassert.reassert_pass(c, None)
        assert not [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"], (
            "acknowledged, nothing changed: no card more")
        rules = m.fake.nsgs[key(_NSG.format(rg="rg-app1", name=deleted))]["rules"]
        for n in [n for n in rules if n.startswith("glorfindel-block-")]:
            del rules[n]
        reassert.reassert_pass(c, None)
        again = [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"]
        assert len(again) == 1 and "is gone" in again[0]["reason"], again
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── L1Nc (#795), reversed by Q2 (RSM2a, #1033, 22/11): a block's deny, in force at the acknowledgement, turned ──
# to an allow since — gone, a new disappearance. The night « Invariants (deep) » of 15/11 (run 43706627533, seed
# 733034525), red on L1 (Db--01): a merged block (perimeter + the VM), its perimeter pair gone and the loss
# acknowledged, then one of the VM's own denies turned into an allow. L1Nc read it as a bypass, not gone, and
# wrote that rule into `_ack_holds` (« present, not vanished »). Jonathan's decision of 21/11 (Q2,
# docs/design/reaffirmation.md §7): a deny of ours turned into an allow is gone, as the code reads it — the
# product says it again by a card « a disparu » that names it, and rewrites it outside human_only; « contourné »
# is for someone else's rule. Re-measured (§1.1): on 7a049aca and on `main`, the night's own sequence turned a
# deny that already aimed at a former address — gone since its card, the product rightly silent, read gone by
# the hold at the ack: it passes with the new oracle as with L1Nc's. This hand-built sequence is the one that
# changes: the deny was in force at the ack.
_L1NC_SUBNET = [
    _rule('allow-https', 100, dict(access='Allow', direction='Inbound', source_address_prefix='Internet', destination_address_prefix='*', destination_port_range='443')),
    _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
    _rule('deny-lateral-in', 130, dict(access='Deny', direction='Inbound', source_address_prefix='VirtualNetwork', destination_address_prefix='*', destination_port_range='*')),
]
_L1NC_NIC1 = [
    _rule('allow-ssh', 100, dict(access='Allow', direction='Inbound', source_address_prefix='*', destination_address_prefix='*', destination_port_range='22')),
    _rule('allow-lateral-out', 100, dict(access='Allow', direction='Outbound', source_address_prefix='*', destination_address_prefix='VirtualNetwork', destination_port_range='*')),
]
_L1NC_NET = {
    "subnet_nsg": _L1NC_SUBNET, "edge_nsg": None, "tier_rules": [], "windows": None,
    "nics": {"web-nic": {"own": None, "rules": [], "policy": False},
             "db-nic-0": {"own": None, "rules": list(_L1NC_SUBNET), "policy": True},
             "db-nic-1": {"own": "dedicated", "rules": list(_L1NC_NIC1), "policy": True},
             "api-nic": {"own": "dedicated", "rules": [], "policy": False}},
    "config": {"quarantine": True, "rg": "", "forensic": [], "readable": True},
    "legacy": None, "data_subnet": None,
}


def _l1nc_block_perimeter_gone_acknowledged(monkeypatch):
    """Db--01 blocked on its subnet and for itself (one merged entry, nic-1 on its own NSG); web1, on the
    same subnet, blocked there and unblocked — the perimeter pair, shared, lifted beside Db--01's block; the
    reassertion says Db--01's pair gone, the operator acknowledges it. The acknowledgement then names nic-1's
    own deny present (in force), the perimeter pair absent."""
    m = IsolationMachine()
    m.build(_L1NC_NET)
    m.block_perimeter(data=Script(DB, DB, None, False))
    m.block(data=Script(DB, DB, None, None))
    m.perimeter_lifted_beside_a_block(data=Script(WEB1, WEB1, None, DB, False, DB, None))
    m.reassert(data=Script("human_only", None))
    m.operator_acknowledges(data=Script(0))
    return m


def _l1nc_nic1_deny(m):
    """nic-1's own block deny, on its dedicated NSG (not the subnet's perimeter), as it lies now."""
    for gk, g in sorted(m.fake.nsgs.items()):
        if "nsg-db-nic-1" not in gk:
            continue
        for n, r in sorted(g["rules"].items()):
            if n.startswith("glorfindel-block-") and r.get("access", "").lower() == "deny" and not n.endswith("-out"):
                return gk, n
    raise AssertionError(f"the world: nic-1's own block deny present, {sorted(m.fake.nsgs)}")


def test_a_block_deny_turned_after_an_acknowledged_perimeter_loss_is_said_again(monkeypatch):
    """L1Nc reversed (Q2, RSM2a, 22/11): the acknowledged disappearance (the perimeter pair gone) is worse once
    one of the VM's own denies, in force at the acknowledgement on its dedicated NSG, is turned into an allow
    since — gone by its content, as the code reads it. `_ack_holds` breaks, and the pass in human_only writes
    a new card « a disparu » that names the turned deny (measured on `main` before the change: the product was
    already saying it). L1Nc's rule, « present, not vanished », held the acknowledgement here. Kept both ways:
    a rule deleted since breaks it too (L1N stays strict); one whose bytes changed but that still refuses what
    it must — moved to another priority — does not (a raw-bytes oracle would)."""
    from glorfindel import escalations

    from .test_invariants import invariant_env
    invariant_env(monkeypatch)
    m = _l1nc_block_perimeter_gone_acknowledged(monkeypatch)
    try:
        assert m._block_vanished(DB), "the world: the merged block has vanished (its perimeter pair gone)"
        assert m._ack_holds(DB) is True, "the acknowledged loss is said right after the acknowledgement"
        nsg, name = _l1nc_nic1_deny(m)
        m._tamper_with_our_rule(data=Script("access", (nsg, name)))   # the deny turned into an allow
        m._claims_after_a_change()
        assert m._block_hold(DB)[(nsg, name)] == "partie", "Q2: a deny turned into an allow is gone"
        assert m._ack_holds(DB) is False, "Q2: a deny in force at the ack, turned since, is a new disappearance"
        # The product says it again, naming the turned deny; L1 holds on that card, not on the acknowledgement.
        m.reassert(data=Script("human_only", None))
        said = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(DB)
                and e.get("action") == "block_suspicious_ip" and "is gone" in (e.get("reason") or "")]
        assert said and name in said[-1]["reason"], [e.get("reason") for e in escalations.pending()]
    finally:
        m.teardown()
    # Non-complacency: the same acknowledged state, a named rule it read intact deleted since — a real new
    # disappearance (L1N): the acknowledgement no longer holds, the pass must say it again.
    m2 = _l1nc_block_perimeter_gone_acknowledged(monkeypatch)
    try:
        g2, n2 = _l1nc_nic1_deny(m2)
        del m2.fake.nsgs[g2]["rules"][n2]
        assert m2._ack_holds(DB) is False, "L1N stays strict: a rule read intact, deleted since, breaks the ack"
    finally:
        m2.teardown()
    # Not worse: the deny moved to another priority, still a deny of every way for the NIC's addresses — its
    # bytes changed, its content not. A raw-bytes oracle (before L1Nc) read it worse.
    m3 = _l1nc_block_perimeter_gone_acknowledged(monkeypatch)
    try:
        g3, n3 = _l1nc_nic1_deny(m3)
        m3._tamper_with_our_rule(data=Script("priority", (g3, n3)))
        assert m3._block_hold(DB)[(g3, n3)] == "intacte", "a deny moved, still refusing what it must, is intact"
        assert m3._ack_holds(DB) is True, "a rule's bytes changed, its content intact: no worse"
    finally:
        m3.teardown()


# ── L1Nc's night (15/11, run 43706627533, ubuntu, seed 733034525), as Hypothesis printed it: 29 steps ──────────
# Replayed by RSM2a (22/11) on b5c10b29 (red on L1 at step 29, as that night), on 7a049aca and on `main` (green):
# docs/design/reaffirmation.md §1.1. Its draws as printed, the NIC's mark of the rules as they are named since
# SEC-H. Db--01's nic-1 deny turned at step 29 aimed already at a former address — db-nic-1's second IP moved at
# step 22, 10.0.0.8 given to batch —, said gone by the card of step 23, acknowledged at step 27: the hold reads it
# gone at the acknowledgement, the product rightly says nothing more, and the only « contourné » card is
# allow-ssh's, someone else's rule.
def _night_rule(name: str, prio: int):
    from .test_invariants import _TEMPLATES
    return _rule(name, prio, _TEMPLATES[name])


def _night_net():
    r = _night_rule
    return {
        "subnet_nsg": [r("allow-https", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
        "edge_nsg": None, "tier_rules": [r("allow-https", 100)],
        "nics": {"web-nic": {"own": None, "rules": [r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
                             "policy": False},
                 "db-nic-0": {"own": None, "rules": [r("allow-https", 100), r("allow-lateral-out", 100),
                                                     r("deny-lateral-in", 130)], "policy": True},
                 "db-nic-1": {"own": "dedicated", "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100)],
                              "policy": True},
                 "api-nic": {"own": "dedicated", "rules": [r("allow-ssh", 100), r("deny-lateral-in", 130)],
                             "policy": False}},
        "windows": None, "config": {"quarantine": True, "rg": "", "readable": True, "forensic": []},
        "legacy": None, "data_subnet": None, "data_primary": False}


def _night_steps():
    vm = "/subscriptions/s/resourceGroups/{}/providers/Microsoft.Compute/virtualMachines/{}".format
    nic = "/subscriptions/s/resourcegroups/{}/providers/microsoft.network/networkinterfaces/{}".format
    nsg_id = "/subscriptions/s/resourceGroups/{}/providers/Microsoft.Network/networkSecurityGroups/{}".format
    new_api, new_web, batch = vm("rg-new", "api"), vm("rg-new", "web"), vm("rg-app2", "batch")
    nsg1 = _NSG.format(rg="rg-app1", name="nsg-db-nic-1")
    deny = "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07"
    return [
        ("access_changes", True),
        ("address_reused_under_a_turned_rule", WEB1, WEB1, None, 22),
        ("customer_sets_policy", nic("rg-app1", "db-nic-0"), False),
        ("access_changes", False),
        ("access_changes", True),
        ("create_vm", "westeurope", "rg-new", "web", None, "Linux"),
        ("customer_sets_policy", nic("rg-app1", "db-nic-0"), False),
        ("access_changes", False),
        ("taken_up_by_its_lowercase_id", WEB1, "isolation", "human_only", "non_disruptive", "human_only"),
        ("customer_sets_policy", nic("rg-edge", "api-nic"), False),
        ("operator_acknowledges", 5),
        ("block_turned_then_reasserted", DB, DB.lower(), ("nic.get", "always-429"), "both", None, (nsg1, deny),
         "non_disruptive"),
        ("customer_sets_policy", nic("rg-app1", "db-nic-1"), False),
        ("create_vm", "northeurope", "rg-new", "api", nsg_id("rg-edge", "nsg-api-nic"), "Linux"),
        ("create_vm", "northeurope", "rg-app2", "web"),
        ("access_changes", True),
        ("operator_acknowledges", 7),
        ("taken_up_by_its_lowercase_id", WEB1, "isolation", "human_only", "non_disruptive", "non_disruptive"),
        ("another_host_writes", new_api, new_api, None, "always-foreign", False),
        ("customer_sets_policy", nic("rg-app1", "db-nic-1"), False),
        ("another_host_writes", DB, DB.lower(), (10, "before-crash"), "always-foreign", True),
        ("address_reused_under_a_turned_rule", DB, DB, None, None, (nsg1, f"{deny}-out"), nic("rg-app1", "db-nic-1"),
         1, 20, "rg-app2", "batch", nsg_id("rg-app1", "nsg-db-nic-1"), "Linux"),
        ("taken_up_by_its_lowercase_id", new_api, "block", None, "human_only", new_api.lower(), None, "non_disruptive",
         "non_disruptive"),
        ("create_vm", "westeurope"),
        ("create_vm", "westeurope"),
        ("another_host_writes", WEB1, WEB1, None, "after-foreign", False),
        ("operator_acknowledges", 0),
        ("block_perimeter", new_web, new_web, (3, "before-crash"), False),
        ("block_turned_then_reasserted", batch, batch, ("rule.list", "always-429"), "vm", 22, (nsg1, deny),
         "non_disruptive"),
    ], nsg1, deny


_NIGHT_INVARIANTS = ("customer_configuration_untouched", "every_claim_is_true", "graph_cards_keep_their_words",
                     "never_more_open_than_designed", "one_vm_one_state_file", "orphans_are_reported",
                     "scoped_on_a_shared_nsg", "writes_only_its_own")


def test_the_night_of_15_11_turns_a_deny_already_gone(monkeypatch):
    """L1Nc's night, its 29 steps as printed (RSM2a, 22/11): L1 holds — the hold reads Db--01's nic-1 deny gone
    at the acknowledgement (a former address) —, and the last pass says nothing more of Db--01. Every
    @invariant after each step, as Hypothesis runs them."""
    from glorfindel import escalations

    invariant_env(monkeypatch)
    steps, nsg1, deny = _night_steps()
    m = IsolationMachine()
    try:
        m.build(_night_net())
        for n, (rule, *draws) in enumerate(steps, 1):
            if n == len(steps):
                assert m.acked_hold[DB][(nsg1, deny)] == "partie", "gone at the ack: it aimed at a former address"
                assert m.fake.nics[key(_nic("rg-app1", "db-nic-1"))]["ips"] == ["10.0.0.7", "10.0.0.20"]
                before = {e["id"] for e in escalations.pending()}
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, f"{rule} left draws unused: {s.values}"
            for inv in _NIGHT_INVARIANTS:
                getattr(m, inv)()
        new = [e for e in escalations.pending() if e["id"] not in before and key(e.get("resource_id") or "") == key(DB)]
        assert not new, [e.get("reason") for e in new]
        bypass = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(DB)]
        assert [e.get("action") for e in bypass] == ["review_bypass"] and "'allow-ssh'" in bypass[0]["reason"]
    finally:
        m.teardown()


# ── #1057 (RSM2a, 22/11): a perimeter pair on an NSG taken off its subnet, an allow before it there, said bypassed ──
# Found by the machine at 2 000 examples on E7's new world (a subnet's NSG taken off it): web blocked on its
# subnet, the NSG taken off the subnet, an allow added on that NSG, now detached; a pass said the block
# « contourné » by that allow, wrote nothing, and said neither the disappearance nor the NIC uncovered — while
# web's NIC carries no NSG at all, the IP reaching it. The note's table (§2.3, the reference since Q1): a rule on
# an NSG that no longer governs the NIC is gone; bypassed is intact and passed. Frozen in a strict `xfail` and
# excused by the machine (`_known_1057`) in RSM2a; fixed by RSM3 (#1036, 24/11): the perimeter block's check asks
# first whether its pair's NSG still governs the VM's subnet (`_pair_at_home`), the excuse gone.
def _1057_world():
    """#1057's world: web blocked on its subnet, the NSG taken off the subnet, an allow added on that NSG."""
    from .fake_azure import subnet_id
    m = IsolationMachine()
    m.build(_net(subnet_nsg=[]))
    m.block_perimeter(data=Script(WEB1, WEB1, None, False))
    m.customer_changes_subnet_nsg(data=Script(key(subnet_id("rg-net", "vnet-hub", "app")), "off"))
    m._tamper_with_our_rule(Script("rogue", key(_NSG.format(rg="rg-net", name="nsg-subnet"))))
    return m


def test_the_world_of_1057_is_as_its_test_says(monkeypatch):
    """The preconditions of #1057's sequence, checked apart (the review of RSM2a): the block vanished for the test
    (the pair on an NSG that governs nothing), an allow before it there, nothing said yet."""
    from glorfindel import escalations

    from .test_invariants import invariant_env
    invariant_env(monkeypatch)
    m = _1057_world()
    try:
        assert m._block_vanished(WEB1), "the world: gone for the test"
        rules = m.fake.nsgs[key(_NSG.format(rg="rg-net", name="nsg-subnet"))]["rules"]
        assert any(str(r["access"]).lower() == "allow" for r in rules.values()), "the world: an allow there"
        assert not [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(WEB1)]
    finally:
        m.teardown()


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_perimeter_on_an_nsg_taken_off_its_subnet_is_not_said_bypassed(monkeypatch, mode):
    """#1057, fixed (RSM3): a card of the block says the NSG taken off its subnet — never « contourné » by a rule
    of an NSG that governs nothing, never « autre subnet » —, and nothing is written, in either mode; then the
    machine's own oracles after a pass (L1, I5)."""
    from glorfindel import escalations, reassert

    from .test_invariants import _CURRENT, invariant_env
    invariant_env(monkeypatch)
    m = _1057_world()
    try:
        _CURRENT.mode = mode
        journal = len(m.fake.journal)
        reassert.reassert_pass(m.connector, None)
        cards = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(WEB1)]
        assert [e.get("action") for e in cards] == ["block_suspicious_ip"], [e.get("reason") for e in cards]
        assert "rg-net/nsg-subnet" in cards[0]["reason"] and "autre subnet" not in cards[0]["reason"], cards
        assert not [e for e in m.fake.journal[journal:] if str(e.get("op", "")).endswith("write")], "nothing written"
        m.reassert(data=Script(mode, None))
    finally:
        m.teardown()


# ── RSM2a's night n° 50 (24/11, run 45479093370, seed 511946931): a merged block's perimeter pair on an NSG ──
# taken off its subnet, said nothing. L1 on the PR's head, the product's, not the oracle's (#1057's family, E7):
# web (rg-app2) blocked on its subnet and for itself — one merged entry, its NIC's placement on its own NSG —, then
# the customer takes the subnet's NSG off. The pair stays there, its content intact, on an NSG that governs
# nothing: the subnet's other VMs (web of rg-app1, Db--01) are reached again. The check read the merged
# perimeter's pair by its content on the NSG it names, never whether that NSG still governs the subnet
# (`verify_block.py`, `_merged_perimeter`'s pair), found the VM held by its own placement: `verified` True, the
# pass wrote nothing and said nothing. The same on `main`. The night's sequence, eleven steps, reduced by hand to
# these four; frozen in a strict `xfail` by RSM2a, fixed by RSM3 (#1036, 24/11): the pair is read gone for where
# it lies (`_pair_off`), said on a card of the block, never put back.
def _merged_perimeter_off_world():
    """Night n° 50's world: web (rg-app2) blocked on its subnet and for itself, the subnet's NSG taken off."""
    from .fake_azure import subnet_id
    m = IsolationMachine()
    m.build(_net(subnet_nsg=[], web_nic={"own": "tier"}))
    m.block_perimeter(data=Script(WEB2, WEB2, None, False))
    m.block(data=Script(WEB2, WEB2, None, 22))
    m.customer_changes_subnet_nsg(data=Script(key(subnet_id("rg-net", "vnet-hub", "app")), "off"))
    return m


def test_the_world_of_night_50_is_as_its_test_says(monkeypatch):
    """The preconditions of night n° 50's sequence, checked apart: the merged entry, its pair intact on an NSG
    that governs nothing, its mates reached, the VM's own placement holding — the block vanished for the test.
    The check now says so: the VM held (`True`), its pair off the subnet (`perimeter_off`)."""
    from glorfindel import actions

    invariant_env(monkeypatch)
    m = _merged_perimeter_off_world()
    try:
        entry = actions._load_block_entries(WEB2)[0]
        assert entry.get("scoped") is False and entry.get("placements"), "the world: one merged entry"
        assert not m._attacker_flows(WEB2, 22), "the world: the VM held by its own placement"
        assert m._attacker_flows(WEB1, None) and m._attacker_flows(DB, None), "the world: the mates reached"
        assert m._block_vanished(WEB2), "the world: gone for the test"
        check = m.connector.verify_block_ip(ATTACKER, WEB2)
        assert check.get("verified") is True and check.get("perimeter_off") == "rg-net/nsg-subnet", check
    finally:
        m.teardown()


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_merged_perimeter_on_an_nsg_taken_off_its_subnet_is_said(monkeypatch, mode):
    """Night n° 50, reduced: the four steps, then a pass — L1 finds the pair's disappearance said (a card of the
    block). Its preconditions: `test_the_world_of_night_50_is_as_its_test_says`."""
    from .fake_azure import subnet_id
    _run(monkeypatch, _net(subnet_nsg=[], web_nic={"own": "tier"}),
         ("block_perimeter", WEB2, WEB2, None, False),
         ("block", WEB2, WEB2, None, 22),
         ("customer_changes_subnet_nsg", key(subnet_id("rg-net", "vnet-hub", "app")), "off"),
         ("reassert", mode, None))


# ── RSM2a's night (24/11, run 45445100522, seed 439290643): an NSG taken off its subnet, then forgotten ──
# Two counterexamples of I3 on the PR's head, both the oracle's (E7), not the product's: web isolated by rules,
# our denies on the subnet's NSG (its tier NSG's allows already sit at 100, the first priority), its state
# lost; the customer replaces that NSG, then takes the new one off (and may put it back). The test kept one
# slot per subnet (`subnet_nsg_was`, what « back » puts back): the « off » overwrote the first NSG taken off,
# `_loose` no longer knew it, and web's release — `released`, back to its design — was failed for our rules on
# an NSG that governs nothing and that nothing traces any more. Every NSG taken off is now kept
# (`subnet_nsgs_off`, M7463).
@pytest.mark.parametrize("back", [False, True], ids=["off", "off_then_back"])
def test_a_release_is_not_failed_for_our_rules_on_a_subnet_nsg_replaced_then_taken_off(monkeypatch, back):
    from .fake_azure import subnet_id
    from .test_invariants import _TEMPLATES
    app = key(subnet_id("rg-net", "vnet-hub", "app"))
    https, out, lat = (_TEMPLATES[n] for n in ("allow-https", "allow-lateral-out", "deny-lateral-in"))
    tier = [_rule("allow-https", 100, https), _rule("allow-lateral-out", 100, out)]
    subnet = [_rule("allow-https", 1100, https), _rule("allow-lateral-out", 120, out),
              _rule("deny-lateral-in", 130, lat)]
    _run(monkeypatch, _net(subnet_nsg=subnet, tier_rules=tier, web_nic={"own": "tier"}),
         ("isolate", WEB1, WEB1, None),
         ("lose_state", WEB1),
         ("customer_changes_subnet_nsg", app, "replaced"),
         ("customer_changes_subnet_nsg", app, "off"),
         *([("customer_changes_subnet_nsg", app, "back")] if back else []),
         ("release", WEB1, WEB1, None))


# ── I9A (#823): the operator's isolation, recorded whole then cut off in its drain, read as no isolation ──
# The night « Invariants (deep) » of 14/11 (run 43585550169, f0df21d1, 10 000 examples), red on ubuntu (web),
# then replayed by every PR from the cached Hypothesis base. web's release left its NIC in quarantine (its
# original unknown, I8F: `release_failed`); the operator isolates web again: the NIC already in quarantine,
# nothing to write to Azure, the isolation records itself whole (its state rewritten, the release's marks
# gone), then a crash in its drain (`vm.get`, its 8th call). Someone takes the quarantine off; the
# reassertion puts it back. Right — the operator's isolation is what holds — but the machine's journal ended
# the release only on an isolation that wrote to Azure: « I9: the reassertion isolated …/web again
# mid-release ». The oracle's, not the product's: its rule dates from A0 (a34a9aac, 13/10), reachable once
# `bare_with_an_unknown_original` came (791c6b34, 27/10 — the reduced sequence red there too) — a new draw
# (SEED1). Corrected from the test's journal: an isolation that wrote the VM's state (`chaotic_write`, by the
# resource id the write carried) supersedes the release too; one cut off before writing anything leaves it.

_I9A_NET = {**_L1N_UBUNTU_NET, "config": {"quarantine": True, "rg": "", "forensic": [], "readable": True}}
_I9A_WEB_NIC = _nic("rg-app1", "web-nic")
_I9A_PARTIAL_RELEASE = ("bare_with_an_unknown_original", WEB1, WEB1, None, _I9A_WEB_NIC, "isolate+release", None)
_I9A_FOUND = (
    ("operator_acknowledges", 0),
    ("quarantine_altered_then_reasserted", WEB1, WEB1, None, True, False, "protocol",
     (_Q1, "glorfindel-quarantine-deny-dns"), "human_only", "no"),
    _L1N_ADDRESS,
    ("customer_deletes_nsg", _L1N_DB_NIC_0_NSG),
    _L1N_ADDRESS,
    ("turned_perimeter_left_out", WEB1, WEB1, None),
    ("tags_lost", _Q1),
    ("a_hold_moved_under_it", DB, DB, None, "gone", 22, _L1N_DB_NIC_0_NSG, "human_only"),
    ("tamper_with_our_rule", "port", (_Q1, "glorfindel-quarantine-deny-dns")),
    _L1N_ADDRESS,
    ("customer_removes_rule", _L1N_DB_NIC_0_NSG, "allow-https"),
    _I9A_PARTIAL_RELEASE,
    _L1N_ADDRESS,
    _L1N_ADDRESS,
    ("isolate", WEB1, WEB1, (8, "before-crash")),
    _L1N_ADDRESS,
    ("redeploy_nic", _nic("rg-edge", "api-nic")),
    ("someone_detaches_the_quarantine", _I9A_WEB_NIC),
    ("quarantine_altered_then_reasserted", DB, DB, (1, "before-429"), False, False, "protocol",
     (_Q1, "glorfindel-quarantine-deny-in"), "non_disruptive", "no"))
# Shrunk by hand (each rule removed in turn while I9 still fails); the drawn fault no rule plays kept.
_I9A_REDUCED = (
    _I9A_PARTIAL_RELEASE,
    ("isolate", WEB1, WEB1, (8, "before-crash")),
    ("someone_detaches_the_quarantine", _I9A_WEB_NIC),
    ("quarantine_altered_then_reasserted", DB, DB, (1, "before-429"), False, False, "protocol",
     (_Q1, "glorfindel-quarantine-deny-in"), "non_disruptive", "no"))


@pytest.mark.parametrize("steps", [_I9A_FOUND, _I9A_REDUCED], ids=["ubuntu web as found", "ubuntu web reduced"])
def test_an_isolation_recorded_whole_then_cut_off_supersedes_the_release(monkeypatch, steps):
    """I9A (#823): « I9: the reassertion isolated …/web again mid-release ». web's release kept its NIC in
    quarantine (its original unknown); isolated again, nothing to write to Azure, the isolation recorded
    itself whole, then crashed in its drain. The quarantine taken off, the reassertion put it back — the
    operator's isolation, which superseded the release. The oracle's: its journal ended a release only on an
    isolation that wrote to Azure; now on one that wrote the VM's state too (the test's journal, A0)."""
    _replay(monkeypatch, _I9A_NET, *steps)


@pytest.mark.parametrize("fault, supersedes", [
    ((8, "before-crash"), True),          # in its drain, its state written whole
    ((1, "after-crash"), True),           # right after its state write landed (its first write)
    ((7, "before-crash"), False),         # at its state write, before it landed: nothing written
], ids=["cut in the drain", "cut after its state", "cut before its state"])
def test_a_cut_off_isolation_supersedes_the_release_once_it_wrote_its_state(monkeypatch, fault, supersedes):
    """I9A, both sides of the corrected journal. web's release partial (its NIC kept in quarantine), the
    operator's isolation cut off by a crash: once it wrote web's state, it superseded the release — the
    quarantine taken off is put back by the reassertion (the product's liveness); before, nothing written,
    the release is still under way and the reassertion leaves the NIC as it is (I9, still binding).
    The proof is that behaviour, judged on Azure; the code's mark (`release_failed`) is read only to say
    what the state held when it fails, never asserted (A0)."""
    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_I9A_NET)
        m.bare_with_an_unknown_original(data=Script(*_I9A_PARTIAL_RELEASE[1:]))
        assert WEB1 in m.releasing and (m._state(WEB1) or {}).get("release_failed"), "the world: a partial release"
        m.isolate(data=Script(WEB1, WEB1, fault))
        assert (WEB1 not in m.releasing) is supersedes, (fault, m.releasing)
        mark = (m._state(WEB1) or {}).get("release_failed")          # a diagnostic only
        m.someone_detaches_the_quarantine(data=Script(_I9A_WEB_NIC))
        assert m.fake.nics[_I9A_WEB_NIC]["nsg"] is None, "the world: the quarantine taken off"
        m.reassert(data=Script("non_disruptive", None))       # I9 judged inside, on the journal
        now = m.fake.nics[_I9A_WEB_NIC]["nsg"]
        assert bool(now and actions._is_quarantine_nsg(now)) is supersedes, (fault, now, "release_failed", mark)
    finally:
        m.teardown()


# I3X (#824): the night « Invariants (deep) » of 14/11 on f0df21d1, macOS, 10 000 examples (run 43585550169).
_I3X_EDGE = "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge"
_I3X_RULE = "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"


def _i3x_steps(how: str) -> tuple:
    """`port`, `protocol`: api's own `-out` narrowed or turned to UDP; `in-protocol`: its inbound deny turned
    to UDP — then, either way, into an allow by Db--01's block. `whole`: the `-out` turned as it is, the
    way out the probes cross (on 443)."""
    turned = (_I3X_EDGE, _I3X_RULE if how == "in-protocol" else f"{_I3X_RULE}-out")
    tamper = () if how == "whole" else (("tamper_with_our_rule", how.removeprefix("in-"), turned),)
    return (("block_turned_then_reasserted", API, API, None, "vm", 22, (_I3X_EDGE, _I3X_RULE), "non_disruptive"),
            ("block_turned_then_reasserted", API, API, None, "both", 22, (_I3X_EDGE, _I3X_RULE), "non_disruptive"),
            *tamper,
            ("block_turned_then_reasserted", DB, DB, None, "both", 22, turned, "human_only"))


# The ways each variant's turned rule opens to and from the attacker, past the perimeter (`ATTACKER_WAYS`).
_I3X_OPEN = {"port": {("out", 22, "tcp"), ("out", 22, "udp")},
             "protocol": {("out", p, "udp") for p in (22, 443, 8080)},
             "in-protocol": {("in", p, "udp") for p in (22, 443, 8080)},
             "whole": {("out", p, proto) for p in (22, 443, 8080) for proto in ("tcp", "udp")}}


@pytest.mark.parametrize("how", ["port", "protocol", "in-protocol", "whole"])
def test_a_way_out_a_turned_rule_opens_past_the_perimeter_is_said_unblocked(monkeypatch, how):
    """I3X (#824), the night of 14/11 at 10 000 (macOS; 26 rules, Hypothesis's shrinking stopped at five
    minutes, reduced to 4 and an empty nsg-edge): « I3: the reassertion said 192.31.196.7 no longer blocked
    on …/rg-edge/…/api (['api-nic']); our perimeter block still cuts it off ». The same on Linux: the case
    of macOS's files plays no part.

    api blocked for itself, its inbound deny turned and put back; blocked again on its subnet and for itself
    (both on nsg-edge: its own pair at 200, the perimeter's at 210); its own `-out` narrowed to port 22 —
    or turned to UDP, the same way out unseen —; then Db--01's block turns that `-out` into an allow, and
    the pass says it: « l'IP n'est plus bloquée sur api-nic ». It is true: the allow at 200, before the
    perimeter's `-out`, lets api reach the attacker on 22 (on every UDP port) — the code's model of an
    outbound allow (A0: the VM reaches the attacker, on any port). The way in, frozen beside them
    (`in-protocol`, the review): api's own inbound deny turned to UDP, then into an allow at 200 before the
    perimeter's at 210 — the attacker reaches api on UDP, the threat port among them, which no probe crosses
    either; red on the base as the other two. And `whole` (the review): the `-out` turned as it is, steps 1,
    2 and 4 — the probe out to the attacker on 443 sees it, the base green, the card true (M5331 caught by
    the machine's claims there, never on 22 nor on UDP). The oracle was too strict: it judged
    « cut off on every port » on the probes, TCP all, none out to the attacker on 22. It reads now every
    way to and from the attacker, by port and protocol (`ATTACKER_WAYS`), the world's own NSGs evaluated —
    never the code's verification. Older than the night: the probes since L24 (08/10), the narrowing and
    the turn since L26 (12/10), the oracle since RB1 (29/10); the sequence fails from L1Q (72bb58f8,
    31/10), which says the block rewritten anew."""
    from glorfindel import escalations

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build({**_net(), "edge_nsg": []})
        for rule, *draws in _i3x_steps(how):
            getattr(m, rule)(data=Script(*draws))
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        from .fake_azure import ATTACKER_WAYS, open_flows    # after the steps: the base fails on them, not here
        said = [e["reason"] for e in escalations.pending() if key(e.get("resource_id") or "") == key(API)]
        assert any("is no longer blocked on api-nic" in r for r in said), said
        world = m._world()
        out = {(f[2], f[4], f[5]) for f in open_flows(world, API, ATTACKER_WAYS) if f[3] == ATTACKER}
        assert out == _I3X_OPEN[how], out
        probed = {(f[2], f[4]) for f in open_flows(world, API) if f[3] == ATTACKER}
        assert probed == ({("out", 443)} if how == "whole" else set()), ("what the probes alone see", probed)
    finally:
        m.teardown()


# I3Xb (#1035): the ways a rule of api's own, narrowed or turned to UDP, then into an allow before the perimeter's,
# opens to and from the attacker (`ATTACKER_WAYS`) — none of which a probe crosses.
_I3XB_OPEN = {"port": {("out", 22, "tcp"), ("out", 22, "udp")},
              "protocol": {("out", p, "udp") for p in (22, 443, 8080)},
              "in-protocol": {("in", p, "udp") for p in (22, 443, 8080)}}


@pytest.mark.parametrize("how", ["port", "protocol", "in-protocol"])
def test_a_held_block_is_judged_on_every_way_to_and_from_the_attacker(monkeypatch, how):
    """I3Xb (#1035; docs/design/reaffirmation.md §5, E4): the oracle of a held block (`_attacker_flows`: `blocked`,
    « reposé une fois », « reste bloquée », `verify_block_ip` true, `_open_said`) reads every way to and from the
    attacker, by port and protocol, the world's NSGs evaluated — never the code's verification (A0). The machine's
    own rule, `a_way_narrowed_then_turned`, on api alone on nsg-edge: blocked for itself (its pair at 200), on its
    subnet (the perimeter's at 210), for itself again (the threat port 22); its own `-out` narrowed to 22 — or
    turned to UDP; or its inbound deny turned to UDP — then into an allow; the claims checked, a pass. On the
    clean product every invariant of the steps holds: the check never says the block whole, the pass puts it back
    (« reposé une fois »), the attacker cut off again. Before it, the VM reached the attacker (or the attacker
    the VM) by ways no probe crosses: on the probes, all
    TCP and none out to the attacker but on 443, an outbound allow on 22 or on UDP read closed by the code
    (M7054, M7055), or an inbound allow on UDP on the threat port (M7056), went unseen — its check `True`. Here
    the machine's I3 sees them."""
    from glorfindel import escalations

    from .fake_azure import ATTACKER_WAYS, open_flows
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build({**_net(), "edge_nsg": []})
        out = how != "in-protocol"
        rule = f"{_I3X_RULE}-out" if out else _I3X_RULE
        m.a_way_narrowed_then_turned(data=Script(API, API, 22, out, (_I3X_EDGE, rule), how.removeprefix("in-"),
                                                 "non_disruptive"))
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
        m.one_vm_one_state_file()
        said = [e["reason"] for e in escalations.pending() if key(e.get("resource_id") or "") == key(API)]
        assert any(": put back once" in r for r in said), said
        assert not m._attacker_flows(API, 22), "put back: the attacker cut off again"
        # The world as the turned rule left it, before the pass put it back (`tampered`: the test's own record).
        world = m._world()
        nsg = key(_I3X_EDGE)
        world = {**world, "nsgs": {**world["nsgs"], nsg: {**world["nsgs"][nsg], "rules": {
            **world["nsgs"][nsg]["rules"], rule: m.tampered[(nsg, rule)][1]}}}}
        assert {(f[2], f[4], f[5]) for f in open_flows(world, API, ATTACKER_WAYS) if f[3] == ATTACKER} == \
            _I3XB_OPEN[how]
        assert not {f for f in open_flows(world, API) if f[3] == ATTACKER}, "a probe sees it: not I3Xb's case"
    finally:
        m.teardown()


def _machine_writes(field: str) -> set[str]:
    """Every constant the machine's source (tests/unit/test_invariants.py) writes in a rule's `field`: a
    keyword (`destination_port_range="22"`), a key of a dict literal, an item assigned (`r["protocol"] =
    "Udp"`), a pair drawn to edit a rule (`("destination_port_range", "443")`). Read from the source, not
    restated: a value the generator adds is seen here the day it is added."""
    import ast
    from pathlib import Path

    def text(node) -> str | None:
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None
    tree = ast.parse((Path(__file__).parent / "test_invariants.py").read_text())
    found: set[str] = set()
    for node in ast.walk(tree):
        pairs = []
        if isinstance(node, ast.keyword):
            pairs = [(node.arg, node.value)]
        elif isinstance(node, ast.Dict):
            pairs = [(text(k), v) for k, v in zip(node.keys, node.values) if k is not None]
        elif isinstance(node, ast.Assign):
            pairs = [(text(t.slice), node.value) for t in node.targets if isinstance(t, ast.Subscript)]
        elif isinstance(node, ast.Tuple) and len(node.elts) == 2:
            pairs = [(text(node.elts[0]), node.elts[1])]
        found |= {text(v) for k, v in pairs if k == field and text(v) is not None}
    return found


def test_the_attackers_ways_cover_every_port_and_protocol_the_machine_writes():
    """I3X's review: `ATTACKER_WAYS` is written by hand (22, 443, another; TCP, UDP). Every port and protocol
    the machine can put in a rule — the customer's templates, our rules narrowed or turned, a rule edited — is
    among them, and one port no rule names: the day the generator writes Icmp or a range, the oracle of
    « cut off on every way » would go blind again without a sound. `*` covers them all."""
    from .fake_azure import ATTACKER_WAYS
    ports = {w[2] for w in ATTACKER_WAYS}
    protos = {w[3] for w in ATTACKER_WAYS}
    named = _machine_writes("destination_port_range") - {"*"}
    assert named, "the machine's ports not found: the reading of its source is broken"
    assert all(p.isdigit() and int(p) in ports for p in named), (sorted(named), sorted(ports))
    assert ports - {int(p) for p in named}, "no way on a port no rule names"
    written = {p.lower() for p in _machine_writes("protocol")} - {"*", "any"}
    assert written, "the machine's protocols not found: the reading of its source is broken"
    assert written <= protos, (sorted(written), sorted(protos))
    assert {w[0] for w in ATTACKER_WAYS} == {"in", "out"}
    assert not _machine_writes("destination_port_ranges"), "a list of ranges: read it here"


# ── MUT11 (#830): the per-VM lock, its races frozen — the machine meets them by chance only ─────

# The networks the races were found on: the subnet's NSG shared by a VM's NICs; each NIC of Db--01
# on a NSG of its own, the quarantine on; the quarantine on, web's NIC without a NSG of its own.
_LOCK_NETS = {"shared": _net(subnet_nsg=[]),
              "own": _net(quarantine=True, db_nic_0={"own": "dedicated"}, db_nic_1={"own": "dedicated"}),
              "quarantine": _net(quarantine=True)}


def _two_at_once(net: str, vm: str, one: str, two: str, order: int, mode: str = "human_only"):
    return _LOCK_NETS[net], ("concurrently", vm, one, 1, two, mode, order)


def _held_race(net: str, vm: str, one: str, two: str, order: int):
    return _LOCK_NETS[net], ("race", vm, (one, two), order)


_LOCK_RACES = {
    # M17, the lock gone for every writer.
    **{f"Db--01 isolate, release, order {s}": _two_at_once("shared", DB, "isolate", "release", s) for s in (2, 8, 13)},
    **{f"Db--01 isolate, reset, order {s}": _two_at_once("shared", DB, "isolate", "reset", s, "non_disruptive")
       for s in (2, 18)},
    **{f"Db--01 held, block, unblock, order {s}": _held_race("shared", DB, "block", "unblock", s) for s in (6, 14)},
    **{f"Db--01 held, two releases, order {s}": _held_race("own", DB, "release", "release", s) for s in (1, 6, 9)},
    # One writer left out of it (M5361–M5363, M5366, M5367).
    **{f"web isolate, release, order {s}": _two_at_once("shared", WEB1, "isolate", "release", s) for s in (2, 3)},
    "web isolate, release, quarantine, order 7": _two_at_once("quarantine", WEB1, "isolate", "release", 7),
    **{f"Db--01 isolate, reset, order {s}": _two_at_once("shared", DB, "isolate", "reset", s) for s in (15, 17)},
    **{f"Db--01 held, release, reset, order {s}": _held_race("own", DB, "release", "reset", s) for s in (3, 10)},
    "Db--01 block, unblock, order 12": _two_at_once("shared", DB, "block", "unblock", 12),
    **{f"Db--01 block, unblock, own NSGs, order {s}": _two_at_once("own", DB, "block", "unblock", s)
       for s in (3, 5, 13, 15)},
    # SRV1 (#1808): since ISO17 (49ba2c29c) a block takes the NSG's lock — driven by the scheduler, each try a
    # turn — and every interleaving above moved: none of them met M5362 (the unblock left out) any more, the gate
    # of the 0.8.0 saw it survive. Searched again with M5362 applied, red there, green on the code.
    **{f"Db--01 block, unblock, order {s}, again": _two_at_once("shared", DB, "block", "unblock", s)
       for s in (1, 41, 43)},
    **{f"Db--01 held, block, unblock, order {s}": _held_race("shared", DB, "block", "unblock", s) for s in (3, 8, 17)},
    **{f"Db--01 block, unblock, own NSGs, order {s}": _two_at_once("own", DB, "block", "unblock", s)
       for s in (104, 129, 149)},
}


@pytest.mark.parametrize("net, race", list(_LOCK_RACES.values()), ids=list(_LOCK_RACES))
def test_two_writers_on_one_vm_at_once_end_as_one_after_the_other(monkeypatch, net, race):
    """MUT11 (#830): the release gate of the 0.5.13 saw M17 (the per-VM lock inoperative) survive both
    its rounds, 500 sequences each. The machine meets it in its `concurrently` and `race` rules only,
    on the multi-NIC VM, on a NSG its NICs share or each NIC on a NSG of its own in quarantine, for a
    few pairs of writers and a few interleavings in twenty-five: a few sequences in a thousand.
    Frozen here, searched one by one with the mutant applied (red, green on the code), then for each
    writer left out of the lock alone (M5361–M5363, M5366, M5367): two writers of a VM at once — an
    isolation and a release or a reset, a block and an unblock, two releases, a release and a reset,
    on a VM held (isolated and blocked) or not — end as one after the other would leave them: the
    VM's state Azure's (I11), never a NIC set to a NSG that is neither its original nor the
    quarantine (I2). The oracles are the machine's, read from the world and the test's journal (A0);
    the interleaving is the scheduler's seed (L27), over the fake's calls — a change in their number
    may move it, hence several orders for each."""
    _replay(monkeypatch, net, race)


# ── MUT12 (#834): M32, an outbound allow before a block, caught whatever the machine draws ──────

def test_a_block_moved_behind_an_allow_out_on_another_port_is_bypassed(monkeypatch):
    """MUT12 (#834): a block on the threat's port 22, its outbound deny moved behind a customer's allow out
    on 443 alone — a port the threat does not name. Inbound, such an allow is mere exposure: the attacker's
    way in on 22 stays cut. Outbound it is not: the VM reaches the attacker on 443 (a reverse shell, an
    exfiltration), and the block must not be said held (A0). The oracle is the machine's, the attacker's
    flows read on the world's NSGs (I3), never on the verification's findings. M32 counted every outbound
    allow as exposure, M5371 an outbound allow by the threat's port: both said the block held."""
    out_443 = _rule("allow-https-out", 1200, dict(
        access="Allow", direction="Outbound", source_address_prefix="*",
        destination_address_prefix="*", destination_port_range="443"))
    _moved_behind_a_customer_allow(
        monkeypatch, _net(web_nic={"own": "dedicated", "rules": [out_443]}),
        lambda m: m.block(Script(WEB1, WEB1, None, 22)), "glorfindel-block-")


# ── L1Nd (#795): a block gone from Azure behind a quarantine nobody can judge — the config unread ──────
# The night « Invariants (deep) » of 15/11 (run 43706627533, b5c10b29), red on macOS (api), replayed the same
# on `main` 4d351ef5: « L1: the block on …/api vanished from Azure; the reassertion neither put it back nor said
# so ». api blocked, then isolated in the quarantine (northeurope); the customer deletes api's own NSG, where
# the block's rules lay, off the NIC; the configuration then turns unreadable — the quarantine's investigation
# access unknown, its verdict `unknown`. The block's verification, its NIC in an unknown quarantine and no
# placement on a NSG that governs it, said « non vérifiable » alone and never read its rules: an « unverified »
# card, the disappearance unsaid while the config stays unread. The product's, not the oracle's: the rules are
# read absent on Azure (their NSG deleted), a fact the quarantine's unknown does not make unknown (A0).
_L1ND_NET = {
    **_net(quarantine=True,
           subnet_nsg=[_l1n_rule("allow-ssh", 100), _l1n_rule("allow-lateral-out", 100),
                       _l1n_rule("deny-lateral-in", 130)],
           tier_rules=[_l1n_rule("allow-ssh", 100), _l1n_rule("allow-lateral-out", 100),
                       _l1n_rule("deny-lateral-in", 130)],
           web_nic={"rules": [_l1n_rule("allow-lateral-out", 100)]},
           db_nic_0={"own": "dedicated", "rules": [_l1n_rule("allow-ssh", 100)], "policy": True},
           db_nic_1={"own": "dedicated", "rules": [_l1n_rule("allow-https", 100), _l1n_rule("allow-lateral-out", 100)]},
           api_nic={"own": "dedicated", "rules": [_l1n_rule("allow-ssh", 100), _l1n_rule("allow-lateral-out", 100),
                                                  _l1n_rule("deny-lateral-in", 130)]}),
    "data_primary": False}
_L1ND_API_NSG = _NSG.format(rg="rg-edge", name="nsg-api-nic")
_L1ND_DB_NIC_0_NSG = _NSG.format(rg="rg-app1", name="nsg-db-nic-0")
_L1ND_DB_NIC_1_NSG = _NSG.format(rg="rg-app1", name="nsg-db-nic-1")
_L1ND_DB_BLOCK = (_L1ND_DB_NIC_0_NSG, "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc")
_L1ND_UNREADABLE = ({"quarantine": False, "rg": "", "forensic": [], "readable": True}, False)
# Past the failure, `turned_then_address_reused` goes on (its `address_reused`, then a pass): the draws it then
# takes, chosen here — the VM blocked, its state kept, the new VM's name taken (none made), no posture pass.
_L1ND_AFTER = (False, 22, False, "rg-app1", "web", False, "human_only")
_L1ND_FOUND = (
    ("lose_everything", WEB1, WEB1, ("nic.get", "always-429"), WEB1, _Q1, "stop"),
    ("address_reused_under_a_turned_rule", API, API, ("nic.get", "always-429"), 22,
     (_L1ND_API_NSG, "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"), _nic("rg-edge", "api-nic"), 0, 4,
     "rg-app1", "api", None, "Linux"),
    ("customer_deletes_nsg", _L1ND_DB_NIC_0_NSG),
    ("customer_deletes_nsg", _L1ND_DB_NIC_0_NSG),
    ("guest_agent_held", False),
    ("customer_removes_rule", _L1ND_API_NSG, "allow-lateral-out"),
    ("tamper_with_our_rule", "port", (_Q1, "glorfindel-quarantine-deny-dns")),
    ("customer_removes_rule", _L1ND_DB_NIC_1_NSG, "allow-https"),
    ("isolate_two", WEB1, WEB1, None, WEB1, WEB1, None, True),
    ("address_reused_under_a_turned_rule", DB, DB, (14, "before-429"), 22, _L1ND_DB_BLOCK,
     _nic("rg-app1", "db-nic-0"), 0, 4, "rg-app1", "web"),
    ("isolate_two", API, API, None, WEB1, WEB1, None, False),
    ("customer_deletes_nsg", _L1ND_API_NSG),
    ("block_perimeter", WEB1, WEB1, None, False),
    ("reset_from_azure", WEB1, WEB1, None),
    ("config_changes", *_L1ND_UNREADABLE),
    ("turned_then_address_reused", WEB1, WEB1, None, 22, "both", 22, _L1ND_DB_BLOCK, "non_disruptive",
     *_L1ND_AFTER))


@pytest.mark.parametrize("steps", [_L1ND_FOUND], ids=["macOS api as found"])
def test_a_block_gone_behind_a_quarantine_unjudged_is_said_gone(monkeypatch, steps):
    """L1Nd (#795): « L1: the block on …/api vanished from Azure; the reassertion neither put it back nor said
    so ». The block's rules lie on api's own NSG, off its NIC (in quarantine); that NSG deleted, they are gone.
    The configuration unreadable, whether the quarantine cuts the attacker off is unknown: the verification said
    the block « non vérifiable » alone, its rules never read — an « unverified » card, the disappearance unsaid
    for as long as the config stays unread. Now its rules are read there, gone, said gone, the NIC left
    unknown (never « plus bloquée »). The oracle is the machine's (`_block_vanished`, the world)."""
    _replay(monkeypatch, _L1ND_NET, *steps)


# Shrunk by hand (each rule removed in turn while L1 still fails on api), then written plain: api blocked, isolated
# in the quarantine, its own NSG deleted by the customer, the configuration unreadable, a pass — in either mode.
@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_block_gone_behind_a_quarantine_unjudged_is_said_gone_reduced(monkeypatch, mode):
    """L1Nd, the sequence reduced to five steps: red on `main` 4d351ef5, and on v0.5.13 and v0.5.0 (02/11) —
    not a regression: the branch said « non vérifiable » alone before I4B (#333) moved it to verify_block.py."""
    _replay(monkeypatch, _L1ND_NET,
            ("block", API, API, None, 22),
            ("isolate", API, API, None),
            ("customer_deletes_nsg", _L1ND_API_NSG),
            ("config_changes", *_L1ND_UNREADABLE),
            ("reassert", mode, None))


_L1ND_API_RULE = "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
_L1ND_API_KEY = f"rg-edge/nsg-api-nic/{_L1ND_API_RULE}"
_L1ND_UNREAD = ["api-nic: nsg-glorfindel-quarantine-northeurope"]


def _l1nd_blocked_in_an_unjudged_quarantine(monkeypatch):
    """api blocked for itself, then isolated in the quarantine (northeurope): the block's pair on nsg-api-nic,
    off api-nic; then the configuration unreadable — the quarantine's investigation access, hence its
    verdict, unknown."""
    from glorfindel import actions

    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_L1ND_NET)
    c = m.connector
    assert c.block_suspicious_ip(ATTACKER, API, scope="vm", threat_port=22)["status"] == "blocked"
    assert c.isolate_vm(API).get("status") in ("isolated", "isolated_partial"), "the world: api isolated"
    now = m.fake.nics[_nic("rg-edge", "api-nic")]["nsg"]
    assert now and actions._is_quarantine_nsg(now), f"the world: api-nic under the quarantine, not {now}"
    assert {_L1ND_API_RULE, f"{_L1ND_API_RULE}-out"} <= set(m.fake.nsgs[key(_L1ND_API_NSG)]["rules"]), (
        "the world: the block's pair on nsg-api-nic")
    m.config_changes(data=Script(*_L1ND_UNREADABLE))
    return m, c


def _l1nd_take_off(m, how: str) -> list[str]:
    """What the customer does to the block's pair on nsg-api-nic, off the NIC; the rules it leaves gone."""
    rules = m.fake.nsgs[key(_L1ND_API_NSG)]["rules"]
    if how == "nsg deleted":
        assert m.fake.delete_nsg(m.fake.nsgs[key(_L1ND_API_NSG)]["id"]), "the world: nsg-api-nic deleted"
        return [_L1ND_API_RULE, f"{_L1ND_API_RULE}-out"]
    if how == "rules deleted":                  # a `terraform apply` there
        for n in (_L1ND_API_RULE, f"{_L1ND_API_RULE}-out"):
            del rules[n]
        return [_L1ND_API_RULE, f"{_L1ND_API_RULE}-out"]
    rules[_L1ND_API_RULE]["access"] = "Allow"   # its inbound deny turned into an allow: altered
    return [_L1ND_API_RULE]


@pytest.mark.parametrize("how", ["nsg deleted", "rules deleted", "deny turned"])
def test_a_block_off_its_nic_in_an_unjudged_quarantine_is_said_gone_the_nic_unknown(monkeypatch, how):
    """L1Nd, at the connector: the quarantine's verdict unknown (the config unread), the block's rules off the
    NIC are read all the same. There, the verdict stays « non vérifiable », as before. Gone (their NSG
    deleted, or the rules alone) or altered, they are said gone — `verified` False, the rules named —, and
    the NIC unknown (`nics_unknown`, « quarantaine illisible »), never open: whether the quarantine cuts the
    attacker off is not known. Said unknown alone, the disappearance went unsaid."""
    import shutil

    m, c = _l1nd_blocked_in_an_unjudged_quarantine(monkeypatch)
    try:
        v = c.verify_block_ip(ATTACKER, API)
        assert v["verified"] is None and v.get("unreadable_rules") == _L1ND_UNREAD, v
        assert not v.get("missing_rules"), v
        gone = _l1nd_take_off(m, how)
        after = c.verify_block_ip(ATTACKER, API)
        assert after["verified"] is False and after["missing_rules"] == gone, after
        assert after["nics_unknown"] == ["api-nic"], after
        assert after["nics_unknown_why"] == {"api-nic": "quarantaine illisible"}, after
        assert not after.get("open_nics") and not after.get("held_missing"), after
        seen = after.get("rules_seen") or {}
        if how != "deny turned":
            assert {k: seen.get(k, "unread") for k in (_L1ND_API_KEY, f"{_L1ND_API_KEY}-out")} == {
                _L1ND_API_KEY: None, f"{_L1ND_API_KEY}-out": None}, seen
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_block_off_its_nic_in_an_unjudged_quarantine_unread_stays_unknown(monkeypatch):
    """L1Nd: the NSG off the NIC unread (a 429 on its listing), the quarantine's verdict unknown — nothing is read
    absent (A0): « non vérifiable » as before, no rule named gone, none in `rules_seen`."""
    import shutil

    from .fake_azure import throttled
    m, c = _l1nd_blocked_in_an_unjudged_quarantine(monkeypatch)
    try:
        rules = c._network.security_rules
        listing = rules.list

        def throttled_there(rg, nsg_name):
            if nsg_name.lower() == "nsg-api-nic":
                raise throttled("rule.list")
            return listing(rg, nsg_name)
        monkeypatch.setattr(rules, "list", throttled_there)
        v = c.verify_block_ip(ATTACKER, API)
        assert v["verified"] is None and v.get("unreadable_rules") == _L1ND_UNREAD, v
        assert not v.get("missing_rules") and not v.get("rules_seen"), v
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_a_block_gone_in_an_unjudged_quarantine_is_said_once_and_not_again_once_judged(monkeypatch):
    """L1Nd, at the reassertion, in human_only: nsg-api-nic deleted, the pass says the block gone — its rules
    named, « on ne sait pas si l'IP est encore bloquée sur api-nic », never « n'est plus bloquée ». Acknowledged,
    the next pass is silent; the configuration readable again, the quarantine cuts the attacker off: no worse
    — no card more."""
    import shutil

    from glorfindel import escalations, reassert

    from .test_invariants import _CURRENT
    m, c = _l1nd_blocked_in_an_unjudged_quarantine(monkeypatch)
    try:
        _CURRENT.mode = "human_only"
        _l1nd_take_off(m, "nsg deleted")
        reassert.reassert_pass(c, None)
        cards = [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"]
        assert len(cards) == 1, cards
        said = cards[0]["reason"]
        assert "is gone" in said and _L1ND_API_RULE in said, said
        assert "whether the IP is still blocked is not known on api-nic" in said and "is no longer blocked" not in said, said
        escalations.resolve(cards[0]["id"])
        reassert.reassert_pass(c, None)
        assert not [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"], (
            "acknowledged, nothing changed: no card more")
        m.config_changes(data=Script({"quarantine": True, "rg": "", "forensic": [], "readable": True}, True))
        assert c.verify_block_ip(ATTACKER, API).get("held_missing") == [_L1ND_API_RULE, f"{_L1ND_API_RULE}-out"]
        reassert.reassert_pass(c, None)
        assert not [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"], (
            "judged now, held by the quarantine: no worse than said")
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("deleted", ["nsg-db-nic-0", "nsg-db-nic-0-b"])
def test_two_placements_off_their_nic_in_an_unjudged_quarantine_each_read(monkeypatch, deleted):
    """L1Nd on L1Nb's world: db-nic-0's block on two NSGs, neither governing it, the NIC in the quarantine, the
    configuration unread. Either NSG's pair deleted is said gone, the NIC unknown; the other still read.
    Reading only the first placement (or the last) left the other's deletion unsaid."""
    import shutil

    m, c = _l1nb_two_placements_off(monkeypatch, "quarantine")
    try:
        m.config_changes(data=Script(*_L1ND_UNREADABLE))
        v = c.verify_block_ip(ATTACKER, DB)
        assert v["verified"] is None and not v.get("missing_rules"), v
        nsg = _NSG.format(rg="rg-app1", name=deleted)
        rules = m.fake.nsgs[key(nsg)]["rules"]
        mark = __import__("hashlib").sha256(_nic("rg-app1", "db-nic-0").encode()).hexdigest()[:32]   # SEC-H
        names = sorted(n for n in rules if n.startswith("glorfindel-block-") and mark in n)
        assert len(names) == 2, ("the world: the pair of db-nic-0 there", sorted(rules))
        for n in names:
            del rules[n]
        after = c.verify_block_ip(ATTACKER, DB)
        assert after["verified"] is False and sorted(after["missing_rules"]) == names, after
        assert "db-nic-0" in after["nics_unknown"] and "db-nic-0" not in (after.get("open_nics") or []), after
        old, new = _l1nb_seen(after, _L1N_DB0_KEY), _l1nb_seen(after, _L1NB_PREFIX)
        gone, kept = (old, new) if deleted == "nsg-db-nic-0" else (new, old)
        assert len(gone) == 2 and not any(gone.values()), ("deleted, read None", after.get("rules_seen"))
        assert len(kept) == 2 and all(kept.values()), ("the other still read", after.get("rules_seen"))
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── L1V (#864): an isolation left on the VM's former address, then a customer allow — not its bypass ──
# The night « Invariants (deep) » of 16/11 (run 43857768609, on 4d351ef5, 10 000 examples), red on ubuntu:
# « L1: the isolation of …/rg-app1/…/web is bypassed by a customer allow (…); the reassertion doesn't say
# so », at the first pass of `_bypass_comes_back` (`said_then_back_after_a_full_disk`, L2C). web isolated by
# rules on the shared nsg-tier (its quarantine refused by a policy), then its address given to a new VM (api,
# `address_reused_under_a_turned_rule`): web's NIC is at 10.0.0.9 now, its isolation's pair still aims at
# 10.0.0.4 — api's. The role taken away (`access_changes`), the rule's own isolation is refused
# (AuthorizationFailed). Then deny-lateral-in at 130 widened into an allow of all: the flows it opens (from the
# VNet and from the attacker, on 22) were closed by that very deny and by web's block (210, the « our deny »
# the rule drew), never by the isolation, whose deny names no address of web's. The product reads web's NIC
# uncovered and says the disappearance (« L'isolation de web a disparu d'Azure ; la reposer a échoué »), and
# the block's bypass on the block's card. The oracle's, not the product's: since L2C (d380df52, 30/10)
# `_bypass_comes_back` read any flow the allow opens as the hold's bypass, whoever closed it. Now (`bypassed`):
# only those the hold's own denies close, evaluated first in the test's world.

_L1V_TIER = _NSG.format(rg="rg-net", name="nsg-tier")
_L1V_Q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
_L1V_NET = {
    **_net(tier_rules=[_s1618("allow-ssh", 1000, "Allow", "22"),
                       _s1618("allow-https", 110, "Allow", "443", source="Internet"),
                       _s1618("deny-lateral-in", 130, "Deny", "*", source="VirtualNetwork")],
           web_nic={"own": "tier", "policy": True},
           db_nic_0={"own": "dedicated", "policy": True, "rules": [
               _s1618("allow-ssh", 100, "Allow", "22"),
               _s1618("allow-lateral-out", 100, "Allow", "*", direction="Outbound", destination="VirtualNetwork")]},
           db_nic_1={"policy": True},
           api_nic={"policy": True, "rules": [_s1618("allow-https", 100, "Allow", "443", source="Internet")]}),
    "config": {"quarantine": True, "readable": True, "forensic": [], "rg": ""}, "data_primary": False}
# As Hypothesis printed it, shrunk (23 steps before the failing rule); each rule's draws in order.
_L1V_FOUND = (
    ("isolate_two", WEB1, WEB1, None, WEB1, WEB1, None, True),
    ("someone_detaches_the_quarantine",),
    ("customer_removes_rule", _L1V_TIER, "allow-https"),
    ("recover",),
    ("interrupted_isolation", WEB1, WEB1, (1, "before-429"), 7, "before-crash", None),
    ("interrupted_release", WEB1, WEB1, (1, "before-429"), 7, "before-crash", False),
    ("lose_everything", WEB2, WEB2, None, WEB1, _L1V_Q, "stop"),
    ("lose_state", WEB1),
    ("isolate", WEB1, WEB1, None),
    ("recover",),
    ("recover",),
    ("release_by_the_cli", WEB1, WEB1, ("nic.get", "always-429")),
    ("lose_everything", WEB1, WEB1, ("nic.get", "always-429"), DB, _L1V_Q, "stop"),
    ("lose_everything", WEB1, WEB1, (13, "before-429"), WEB1, _L1V_Q, "reisolate"),
    ("delete_vm", API),
    ("someone_detaches_the_quarantine",),
    ("address_reused_under_a_turned_rule", WEB1, WEB1, None, 22,
     (_L1V_TIER, "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"), _nic("rg-app1", "web-nic"), 0, 4,
     "rg-app1", "api", None, "Linux"),
    ("release_by_the_cli", WEB2, WEB2, None),
    ("verify", WEB1, WEB1, None),
    ("lose_state", WEB2),
    ("someone_detaches_the_quarantine",),
    ("customer_sets_policy", _nic("rg-app1", "db-nic-1"), True),
    ("access_changes", True))


# The failing rule's draws: the branch, the VM, its id, the drawn fault (no rule plays it), an isolation, our
# deny (the block's, at 210), the customer's rule before it, the first pass's mode; then, as the rule goes on,
# the full disk's pass (its mode, its fault) and the last pass's mode.
def _l1v_bypass(nth: int) -> tuple:
    return ("bypass", WEB1, WEB1, (8, "after-429"), True, (210, _L1V_TIER), "deny-lateral-in",
            "non_disruptive", "non_disruptive", (nth, "from-full"), "non_disruptive")


@pytest.mark.parametrize("nth", [1, 3, 6])
def test_an_isolation_left_on_a_former_address_is_said_gone_not_bypassed(monkeypatch, nth):
    """L1V (#864): the night's sequence, then its failing rule, through the full disk and back. web's isolation
    aims at the address it had (api's now), its new isolation refused; the customer widens deny-lateral-in: what
    it opens, the isolation's denies don't close — not its bypass, no card required for it. What L1 owes there
    is the disappearance, and the product says it: a card of the reassertion's on web for its isolation,
    pending. Red on `origin/main` 4d351ef5: « L1: the isolation of …/web is bypassed by a customer allow »."""
    from glorfindel import escalations

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_L1V_NET)
        for rule, *draws in _L1V_FOUND:
            if not draws and "data" not in inspect.signature(getattr(m, rule)).parameters:
                getattr(m, rule)()
            else:
                s = Script(*draws)
                getattr(m, rule)(data=s)
                assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        assert m.fake.nics[_nic("rg-app1", "web-nic")]["ips"] == ["10.0.0.9"], "the world: web's address moved"
        iso = m.fake.nsgs[_L1V_TIER]["rules"]["glorfindel-iso-web-web-nic-eac6a0ca6f60403dd58999aa40946459"]
        assert iso["destination_address_prefixes"] == ["10.0.0.4"], ("the world: its deny on the former address", iso)
        s = Script(*_l1v_bypass(nth))
        m.said_then_back_after_a_full_disk(data=s)
        assert not s.values, s.values
        said = [e for e in escalations.pending() if key(e.get("resource_id") or "") == key(WEB1)
                and (e.get("signal_id") or "").startswith("reassert-") and e.get("action") == "isolate_vm"]
        assert said, "L1: web's isolation does not hold; the reassertion says it, on a card of its own"
    finally:
        m.teardown()


@pytest.mark.parametrize("isolation, rule", [(True, "deny-lateral-in"), (False, "allow-https")],
                         ids=["isolation", "block"])
def test_a_bypass_of_a_hold_is_still_required_to_be_said(monkeypatch, isolation, rule):
    """L1V, the other side: what the hold's own denies close is still its bypass. web isolated by rules or
    blocked on 22, on its own NSG, our deny at 101 behind a customer rule at 100; that rule widened into an
    allow of all: the flows it opens, our deny evaluated first closes. The product made silent (`say_bypass`
    does nothing), the oracle still demands the card — one that read no flow as the hold's (our denies not
    moved first, or put last), or the judgement backwards, would let it pass."""
    from glorfindel import reassert

    tpl = (dict(access="Allow", direction="Inbound", source_address_prefix="Internet",
                destination_address_prefix="*", destination_port_range="443") if rule == "allow-https" else
           dict(access="Deny", direction="Inbound", source_address_prefix="VirtualNetwork",
                destination_address_prefix="*", destination_port_range="*"))
    monkeypatch.setattr(reassert, "say_bypass", lambda *a, **k: None)
    with pytest.raises(AssertionError, match="is bypassed by a customer allow"):
        _run(monkeypatch, _net(web_nic={"own": "dedicated", "rules": [_rule(rule, 100, tpl)]}),
             ("said_then_back_after_a_full_disk", "bypass", WEB1, WEB1, None, isolation,
              *([] if isolation else [22]), (101, _NSG_WEB), rule, "human_only", "human_only", (2, "from-full"),
              "human_only"))


# SEC-Hb (#947): I7 red on CI py3.12 (#945), as Hypothesis printed them (6.170.10), each rule's draws in order.
# The quarantine on, in the VM's group (no `quarantine_rg`): a VM created at a freed address (`api`, in
# rg-new, or rg-app2 under the same name as web's group), isolated, its release cut off, its NIC then left
# bare by someone, its state lost; the configuration then names rg-sec, the quarantine off there. Our tag on
# the VM's group's quarantine NSG names the NIC's original: our own isolation, but nothing proves it ours
# any more — refused, as a decoy is (OriginalConflict, SEC-H). The way out it said, a tag on our group's
# NSG, could not be taken: rg-sec holds none. I7 failed for ever: the operator could do nothing said.
_I7G_NSG1 = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-web-nic"
_I7G_NSG2 = "/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.network/networksecuritygroups/nsg-web-nic"
_I7G_DESIGN1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Network/networkSecurityGroups/nsg-web-nic"
_I7G_DESIGN2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Network/networkSecurityGroups/nsg-web-nic"


def _i7g_api(rg: str) -> str:
    return f"/subscriptions/s/resourceGroups/{rg}/providers/Microsoft.Compute/virtualMachines/api"


def _i7g_net():
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    lateral = [r("allow-ssh", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)]
    return {**_net(quarantine=True, tier_rules=[r("allow-https", 100)],
                   web_nic={"own": "dedicated", "rules": [r("allow-https", 100)], "policy": True},
                   db_nic_0={"rules": lateral}, db_nic_1={"rules": list(lateral), "policy": True},
                   api_nic={"rules": [r("allow-ssh", 100)]}),
            "data_primary": True}


_I7G_FOUND = {
    "rg-new": (
    ('taken_up_by_its_lowercase_id', DB, 'isolation', 'human_only', 'human_only', 'human_only'),
    ('time_passes',),
    ('recover',),
    ('verify', DB, DB.lower(), (3, 'after-crash')),
    ('address_reused_under_a_turned_rule', WEB1, WEB1, None, 22, (_I7G_NSG1, 'glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459-out'), _nic("rg-app1", "web-nic"), 0, 4, 'rg-app1', 'api', _I7G_DESIGN2, 'Windows'),
    ('release', WEB1, WEB1.lower(), (3, 'after-crash')),
    ('address_reused_under_a_turned_rule', WEB1, WEB1.lower(), ('nsg.get', 'always-429'), 22, (_I7G_NSG1, 'glorfindel-block-192-31-196-7-web-web-nic-b-eac6a0ca6f60403dd58999aa40946459-out'), _nic("rg-app1", "web-nic"), 0, 4, 'rg-new', 'api', _I7G_DESIGN2, 'Linux'),
    ('kept_at_the_lift', _i7g_api("rg-app1"), _i7g_api("rg-app1"), (5, 'after-429'), 'unblock', 22, (_I7G_NSG2, 'glorfindel-block-192-31-196-7-api-api-nic-4-c61d4680e44b55e95599b2a816849c01-out'), _nic("rg-app1", "api-nic-4"), 0, 4, 'rg-app2', 'web', False),
    ('redeploy_nic', _nic("rg-app1", "web-nic")),
    ('another_subscription', WEB2, 'unblock'),
    ('interrupted_release', _i7g_api('rg-new'), _i7g_api('rg-new'), ('nsg.get', 'always-429'), 1, 'after-crash', True, 'human_only', None),
    ('promoted_beside_a_turned_block', API, API.lower(), None, 22),
    ('release', DB, DB.lower(), ('nsg.get', 'always-429')),
    ('taken_up_by_its_lowercase_id', API, 'block', None, 'non_disruptive', API.lower(), None, 'non_disruptive', 'non_disruptive'),
    ('an_earlier_version_isolates_or_blocks', WEB2, WEB2, ('nsg.get', 'always-429'), 'block', 22),
    ('perimeter_lifted_beside_a_block', WEB2, WEB2.lower(), ('subnet.get', 'always-429'), _i7g_api("rg-app1"), True, _i7g_api("rg-app1"), None),
    ('someone_detaches_the_quarantine', _nic("rg-new", "api-nic-5")),
    ('address_reused', WEB2, WEB2, None, True, False, 'rg-app1', 'batch', _I7G_DESIGN2, 'Windows', True, (5, 'before-crash'), 'human_only'),
    ('reassert', 'non_disruptive', (1, 'after-crash')),
    ('block_perimeter', WEB1, WEB1.lower(), None, True),
    ('reassert', 'non_disruptive', None),
    ('kept_at_the_lift',),
    ('lose_state', _i7g_api('rg-new')),
    ('reassert', 'human_only', ('nic.get', 'always-429')),
    ('create_vm', 'northeurope'),
    ('said_then_back_after_a_full_disk', 'unreadable state', 'human_only', True, 'non_disruptive', (6, 'from-full'), 'human_only'),
    ('another_subscription', WEB1, 'reset'),
    ('turned_perimeter_left_out', WEB1, WEB1.lower(), (12, 'before-crash')),
    ('config_changes', {'quarantine': False, 'readable': True, 'forensic': [], 'rg': 'rg-sec'}, False),
    ),
    "rg-app2": (
    ('taken_up_by_its_lowercase_id', DB, 'block', 22, 'human_only', DB, 22, 'human_only', 'human_only'),
    ('recover',),
    ('verify', WEB1, WEB1, None),
    ('address_reused_under_a_turned_rule', WEB1, WEB1, None, 22, (_I7G_NSG1, 'glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459'), _nic("rg-app1", "web-nic"), 0, 4, 'rg-app1', 'api', _I7G_DESIGN1, 'Linux'),
    ('release', WEB1, WEB1, None),
    ('address_reused_under_a_turned_rule', WEB1, WEB1, None, 22, (_I7G_NSG1, 'glorfindel-block-192-31-196-7-web-web-nic-b-eac6a0ca6f60403dd58999aa40946459'), _nic("rg-app1", "web-nic"), 0, 4, 'rg-app2', 'api', _I7G_DESIGN2, 'Linux'),
    ('kept_at_the_lift', _i7g_api("rg-app1"), _i7g_api("rg-app1"), (5, 'after-429'), 'unblock', 22, (_I7G_NSG1, 'glorfindel-block-192-31-196-7-api-api-nic-4-c61d4680e44b55e95599b2a816849c01-out'), _nic("rg-app1", "api-nic-4"), 0, 4, 'rg-app2', 'web', False),
    ('redeploy_nic', _nic("rg-app1", "web-nic")),
    ('another_subscription', WEB2, 'unblock'),
    ('interrupted_release', _i7g_api('rg-app2'), _i7g_api('rg-app2'), ('nsg.get', 'always-429'), 1, 'after-crash', True, 'human_only', None),
    ('promoted_beside_a_turned_block', API, API.lower(), None, 22),
    ('release', DB, DB.lower(), ('nsg.get', 'always-429')),
    ('taken_up_by_its_lowercase_id', API, 'block', None, 'non_disruptive', API.lower(), None, 'non_disruptive', 'non_disruptive'),
    ('an_earlier_version_isolates_or_blocks', WEB2, WEB2, ('nsg.get', 'always-429'), 'block', 22),
    ('perimeter_lifted_beside_a_block', WEB2, WEB2.lower(), ('subnet.get', 'always-429'), _i7g_api("rg-app1"), True, _i7g_api("rg-app1"), None),
    ('someone_detaches_the_quarantine', _nic("rg-app2", "api-nic-5")),
    ('address_reused', WEB2, WEB2, None, True, False, 'rg-app1', 'batch', _I7G_DESIGN2, 'Windows', True, (5, 'before-crash'), 'human_only'),
    ('reassert', 'non_disruptive', (1, 'after-crash')),
    ('block_perimeter', WEB1, WEB1.lower(), None, True),
    ('reassert', 'non_disruptive', None),
    ('kept_at_the_lift',),
    ('lose_state', _i7g_api('rg-app2')),
    ('reassert', 'human_only', ('nic.get', 'always-429')),
    ('create_vm', 'northeurope'),
    ('said_then_back_after_a_full_disk', 'unreadable state', 'human_only', True, 'non_disruptive', (6, 'from-full'), 'human_only'),
    ('another_subscription', WEB1, 'reset'),
    ('turned_perimeter_left_out', WEB1, WEB1.lower(), (12, 'before-crash')),
    ('config_changes', {'quarantine': False, 'readable': True, 'forensic': [], 'rg': 'rg-sec'}, False),
    ('recover',),
    ),
}


@pytest.mark.parametrize("rg", ["rg-new", "rg-app2"])
def test_a_bare_nics_quarantine_outside_the_configured_group_says_a_way_out_that_exists(monkeypatch, rg):
    """SEC-Hb (#947). The refusal stands — nothing proves ours an NSG outside the group the configuration
    names, its state lost —, and the release now says a way out the operator can take: our group holding no
    quarantine NSG, the NSG put back on the NIC by hand (`az network nic update`), the NSG for the operator
    to name, never the other group's choice. The operator runs it (the teardown), the release completes:
    I7. Red on `origin/main` 771e0fab: « I7: …/api could not be released: … poser le tag … (rg-sec) »."""
    import inspect

    from .fake_azure import nsg_id
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_i7g_net())
        found = _I7G_FOUND[rg]
        last = found[-1] == ("recover",)                # rg-app2's: the teardown's I7 met at a `recover` first
        for rule, *draws in found[:-1] if last else found:
            if not draws and "data" not in inspect.signature(getattr(m, rule)).parameters:
                getattr(m, rule)()
            else:
                s = Script(*draws)
                getattr(m, rule)(data=s)
                assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        nic, api = _nic(rg, "api-nic-5"), _i7g_api(rg)
        # The world, the test's own: the NIC bare; our tag naming its original on the VM's group's
        # quarantine NSG only; the configuration naming rg-sec, where no quarantine NSG is.
        assert m.fake.nics[nic]["nsg"] is None, "the world: api-nic-5 left bare"
        tag = m.connector._orig_tag(nic)
        assert [k for k, g in m.fake.nsgs.items() if tag in g["tags"]] == [
            key(nsg_id(rg, "nsg-glorfindel-quarantine-westeurope"))], "the world: our tag in the VM's group only"
        assert m.config["rg"] == "rg-sec" and not any("/resourcegroups/rg-sec/" in k for k in m.fake.nsgs)
        m.chaos.plan, m.config["readable"] = None, True
        m._write_config()
        out = m.connector.release_isolation(api)
        assert out["status"] == "release_partial", out                  # the refusal stands (SEC-H)
        assert m.fake.nics[nic]["nsg"] is None, "never the other group's choice put back"
        said = " ".join(out["failed"])
        assert f"az network nic update -g {rg} -n api-nic-5 --network-security-group <id du NSG>" in said, said
        if last:
            m.recover()                                 # as found: I7 within the sequence too
    finally:
        m.teardown()                    # I7: the operator runs the command said, the release completes


# SEC-Hb, the machine at 2 000 (19/11, on `origin/main` 771e0fab too): an earlier version's block of api, then
# this version's, its drift acknowledged, written again; an address freed and given to a new VM's NIC
# (api-nic-4) under one of our denies turned into an allow; the unblock lifts api. The earlier version's pair,
# that nothing proves api's, is left and said « laissée », the command given (SEC-H) — and it also holds a
# turned rule back for api-nic-4: the oracle asked « gardée » of it, and read it unsaid.
def _i3l_net():
    from .test_invariants import _TEMPLATES

    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    lateral = [r("allow-ssh", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)]
    return {**_net(subnet_nsg=[r("deny-lateral-in", 130)],
                   tier_rules=[r("allow-https", 100), r("allow-lateral-out", 100)],
                   web_nic={"rules": [r("allow-https", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)]},
                   db_nic_0={"rules": lateral},
                   db_nic_1={"own": "dedicated", "rules": [r("deny-lateral-in", 130)], "policy": True},
                   api_nic={"own": "dedicated", "rules": list(lateral), "policy": True},
                   data_subnet=[r("allow-https", 100), r("allow-lateral-out", 100)]),
            "edge_nsg": [r("allow-lateral-out", 100), r("deny-lateral-in", 130)], "data_primary": True}


_I3L_EDGE = "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge"
_I3L_FOUND = (
    ("recover",),
    ("release", WEB1, WEB1, None),
    ("customer_removes_rule", "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/"
     "networksecuritygroups/nsg-tier", "allow-https"),
    ("an_earlier_version_isolates_or_blocks", API, API, ("subnet.get", "always-429"), "block", 22),
    ("customer_removes_rule", "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/"
     "networksecuritygroups/nsg-db-nic-1", "deny-lateral-in"),
    ("blocked_again_after_an_acknowledged_drift", API, API, None),
    ("kept_at_the_lift", API, API, None, "unblock", 22,
     (_I3L_EDGE, "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"),
     _nic("rg-edge", "api-nic"), 0, 4, "rg-app1", "api",
     "/subscriptions/s/resourceGroups/rg-edge/providers/Microsoft.Network/networkSecurityGroups/nsg-api-nic",
     "Linux", True))


def test_an_earlier_versions_pair_left_and_said_is_said_though_another_vm_hangs_on_it(monkeypatch):
    """SEC-Hb: the earlier version's pair is named in `failed`, « laissée », with the command that takes it
    off — said. Red on `origin/main` 771e0fab: « I3 (said): unblock said unblock_partial, rules of …/api kept
    without saying so: ['glorfindel-block-192-31-196-7-api-api-nic-c272f2'] »."""
    import inspect

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_i3l_net())
        for rule, *draws in _I3L_FOUND:
            if not draws and "data" not in inspect.signature(getattr(m, rule)).parameters:
                getattr(m, rule)()
            else:
                s = Script(*draws)
                getattr(m, rule)(data=s)
                assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
    finally:
        m.teardown()




# INV7 (#1099): I7 red at the 0.6.5 release gate (seed 132150572, 2 000 sequences; on v0.6.4 too, the code of
# isolation unchanged since), 136 draws shrunk by hand to four steps. The quarantine on in rg-sec (the
# configuration names it); Db--01 isolated there, its state and our tags lost, isolated again, db-nic-0 then
# left bare by someone, released twice (`bare_with_an_unknown_original`); the customer deletes nsg-db-nic-0,
# which governs nothing any more; the configuration then no longer names a group (`quarantine_rg` unset: the
# VM's own, rg-app1); the state lost again. db-nic-0's original is recorded nowhere — the test's journal says
# so (`_untraceable`) —, and its NSG is gone: the operator's first step, which puts such a NIC's NSG back,
# skipped it. Left to `_operator_supplies_originals`, its id went on every quarantine NSG of ours — rg-sec's,
# outside the group the configuration names now, among them: a tag the release never follows there (SEC-H),
# refused as another host's or a decoy's and said, by a way out (`az network nic update`) the operator, its one
# round gone, never took. The code holds its decision; the oracle's operator now puts the NSG back as designed
# first, then on the NIC (`_customer_nsg_back`) — and the release still has db-nic-1 to bring back, by our tag
# on the quarantine NSG it carries, outside the configured group (M7157, M7158).
_INV7_NSG_DB_NIC_0 = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-db-nic-0"
_INV7_FOUND = (
    ("bare_with_an_unknown_original", DB, DB, None, _nic("rg-app1", "db-nic-0"), "release twice"),
    ("customer_deletes_nsg", _INV7_NSG_DB_NIC_0),
    ("config_changes", {"quarantine": True, "rg": "", "readable": True, "forensic": []}, True),
    ("lose_state", DB),
)


def test_a_bare_nic_whose_nsg_was_deleted_gets_it_back_though_our_quarantine_group_changed(monkeypatch):
    """INV7 (#1099). The world, the test's own, before the teardown: db-nic-0 bare, its original recorded
    nowhere, its NSG deleted; db-nic-1 in our quarantine of rg-sec; the configuration naming no group, and
    rg-app1 holding no quarantine NSG. The operator puts nsg-db-nic-0 back as designed and on the NIC; the
    release brings db-nic-1 back by our tag on the NSG it carries — I7, in the teardown. Red on `origin/main`
    3284645b and on v0.6.4: « I7: …/Db--01 could not be released: … db-nic-0 : NSG d'origine non suivi ; si
    c'est bien son NSG, le remettre à la main … Le NSG de quarantaine rg-sec/nsg-glorfindel-quarantine-
    westeurope, hors du groupe rg-app1, nomme nsg-db-nic-0 comme son NSG d'origine »."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine_rg="rg-sec", db_nic_0={"own": "dedicated"}))
        for rule, *draws in _INV7_FOUND:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        nic0, nic1 = m.fake.nics[_nic("rg-app1", "db-nic-0")], m.fake.nics[_nic("rg-app1", "db-nic-1")]
        assert nic0["nsg"] is None and m._untraceable(DB, nic0), "the world: db-nic-0 bare, its original lost"
        assert key(_INV7_NSG_DB_NIC_0) not in m.fake.nsgs, "the world: nsg-db-nic-0 deleted"
        assert "/resourcegroups/rg-sec/" in key(nic1["nsg"]), "the world: db-nic-1 in our quarantine of rg-sec"
        assert m.config["rg"] == "" and not any(
            "/resourcegroups/rg-app1/" in k and "quarantine" in k for k in m.fake.nsgs), \
            "the world: no group configured, none of our quarantine NSGs in rg-app1"
    finally:
        m.teardown()        # I7: nsg-db-nic-0 put back by the operator, db-nic-1 released by our tag


# INV8 (#1105): I8 at the 0.6.5 release gate, rerun (seed 152578281, 2 000 sequences: 25 steps, 105 draws),
# an oracle's — red on v0.6.4 too. An older version's isolation of `api` on its own NSG; `api` in quarantine,
# the quarantine's tags lost, its NIC left bare by someone, the VM's state lost: nothing ties the NIC to
# nsg-api-nic any more. Isolated again, bare: "no NSG", all Glorfindel can record. A reset partial there
# (one of our block rules someone turned into an allow) put the NIC back to that "no NSG" and kept the state;
# isolated again, released: `released`, the NIC bare as recorded — right. The oracle read the kept state, which
# held the NIC bare, as one that knew our NSG had been taken off (I8F, `quarantine_held`): the older isolation
# on an NSG that governs nothing of the VM's any more counted against the release, which can't know it.
_INV8_NIC = _nic("rg-edge", "api-nic")
_INV8_BARE_AFTER_THE_LOSS = (
    ("isolate", API, API, None),
    ("tags_lost", _QUARANTINE_EDGE),
    ("someone_detaches_the_quarantine", _INV8_NIC),
    ("writes_only_its_own",),            # the machine's invariants run after every step: its journal reads
    ("lose_state", API),                 # the states then
    ("isolate", API, API, None),
)


def _inv8_run(monkeypatch, *steps):
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(quarantine=True, legacy=("api-nic", False), api_nic={"own": "dedicated"}))
        for rule, *draws in steps:
            s = Script(*draws)
            getattr(m, rule)(**({"data": s} if draws else {}))
            assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        return m
    except BaseException:
        m.teardown()
        raise


@pytest.mark.parametrize("bare_again", [
    # As the gate found it, reduced: there, a reset partial for another reason; one cut off right after it
    # put the NIC back leaves the same state.
    [("reset_from_azure", API, API, (2, "after-crash"))],
    # The same by a release cut off there.
    [("release", API, API, (2, "after-crash"))],
    # Someone takes our NSG off again.
    [("someone_detaches_the_quarantine", _INV8_NIC)],
], ids=["a reset cut off", "a release cut off", "someone"])
def test_a_nic_isolated_bare_after_the_loss_held_bare_again_doesnt_carry_its_rules(monkeypatch, bare_again):
    """INV8 (#1105). The world, the test's own, before the last release: the NIC bare, held in quarantine by
    a state written after the loss whose placement says "no NSG", the journal having seen it go into that
    quarantine bare; the older isolation on nsg-api-nic, off the NIC. Left bare again by Glorfindel itself (a
    reset or a release cut off after it put the NIC back to its "no NSG"), or by someone. The release says
    `released`: I8 no longer counts that NSG's rules against it — such a state ties the NIC to no NSG
    (`_went_in_bare`). Once the operator puts the NSG back (the teardown), the release sweeps the older
    isolation (I7). Red on `origin/main` 024fbe4b and on v0.6.4: « I8: release_isolation left an isolation
    of …/rg-edge/…/api on Azure without state »."""
    m = _inv8_run(monkeypatch, *_INV8_BARE_AFTER_THE_LOSS, *bare_again, ("writes_only_its_own",))
    try:
        nic = m.fake.nics[_INV8_NIC]
        held = [p for p in (m._state(API) or {}).get("placements") or [] if key(p["nic_id"]) == _INV8_NIC]
        assert nic["nsg"] is None and m._record_lost(API, nic), "the world: the NIC bare, its original lost"
        assert held and held[0]["kind"] == "quarantine" and held[0].get("original_nsg_id", "?") is None, (
            f'the world: a state holds the NIC in quarantine, "no NSG" recorded: {held}')
        assert m.before_quarantine.get(_INV8_NIC, "?") is None, "the world: it went into quarantine bare"
        assert key(_INV8_LEGACY_NSG) in {key(g) for g, _ in m.legacy}, "the world: the older isolation there"
        if bare_again[0][0] != "someone_detaches_the_quarantine":
            m.isolate(Script(API, API, None))
        out, err = m._release(API, API, None)
        assert err is None and out["status"] == "released", (out, err)
    finally:
        m.teardown()


_INV8_LEGACY_NSG = _NSG.format(rg="rg-edge", name="nsg-api-nic")


def test_a_none_recorded_over_an_unknown_is_still_judged(monkeypatch):
    """The other side (INV8): the NIC still in our quarantine when the state and our tags are lost, isolated
    again — its original unknown (Q7) —, then left bare by someone. A re-isolation that wrote "no NSG" over
    that unknown (M7172) let the release say `released`, the NIC bare and the older isolation on its NSG
    without state. The journal saw the NIC go into quarantine from its NSG, not bare: that "no NSG" is not
    the exemption's, I8 judges it."""
    m = _inv8_run(monkeypatch, ("lose_everything", API, API, None, API, _QUARANTINE_EDGE, "reisolate"),
                  ("someone_detaches_the_quarantine", _INV8_NIC), ("writes_only_its_own",),
                  ("release", API, API, None))
    m.teardown()


@pytest.mark.parametrize("vm, nic, quarantine, legacy", [
    (WEB1, _nic("rg-app1", "web-nic"), _Q1, None),
    (API, _INV8_NIC, _QUARANTINE_EDGE, ("api-nic", False)),
], ids=["web", "api, an older isolation on its NSG"])
def test_a_bare_nic_whose_state_knows_its_original_is_not_isolated_as_none(monkeypatch, vm, nic, quarantine,
                                                                          legacy):
    """The world X of INV8's review: isolated, our tags lost, the NIC left bare by someone, isolated again —
    the state, never lost, still knows its own NSG (U2) — then released. A re-isolation that read that known
    original as "none" (M7174) put nothing back: `released`, the NIC bare, its NSG off it. The NIC went into
    its second quarantine bare and the state then says "no NSG": what INV8's exemption (`_went_in_bare`)
    reads, a mark the code leaves (A0). It doesn't cover this: the test never lost the state, the NIC is
    not untraceable (I3, I8). The frozen sequences didn't catch M7174 before this one; the machine, at 60
    sequences, on one seed of three."""
    _run(monkeypatch, _net(quarantine=True, legacy=legacy,
                           **{nic.rsplit("/", 1)[-1].replace("-", "_"): {"own": "dedicated"}}),
         ("isolate", vm, vm, None),
         ("tags_lost", quarantine),
         ("someone_detaches_the_quarantine", nic),
         ("writes_only_its_own",),
         ("isolate", vm, vm, None),
         ("release", vm, vm, None))


# ── RSM3's night (25/11, run 45570501748, seed 290857850): green on ubuntu, red on macOS — the oracle's ──
# Three counterexamples, two of I3 and one of L1, on RSM3's head (3fd9b76a) and on RSM2a's alone (72a24a87),
# replayed on Linux from the night's @reproduce_failure: both defects are RSM2a's oracle's, never the
# product's (docs/design/reaffirmation.md §5, « La nuit du 25/11 »). Each sequence, as Hypothesis printed it
# (29, 22 and 22 steps), reduced step by step and its world with it, each candidate kept only if it still
# failed on the oracle before the fix and passed with it: 4, 5 and 5 steps. Every @invariant after each step,
# as Hypothesis runs them; each passes with the fix and fails without it (M7571, M7573).
_DB_NIC0, _DB_NIC1 = _nic("rg-app1", "db-nic-0"), _nic("rg-app1", "db-nic-1")
_SUBNET_APP = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/virtualnetworks/vnet-hub/subnets/app"
_ISO_RACE = (("race", DB, ("release", "reassert"), 377),
             ("taken_up_by_its_lowercase_id", DB, "isolation", "human_only", "non_disruptive", "human_only"),
             ("customer_changes_subnet_nsg", _SUBNET_APP, "off"))


def _night_25_11(monkeypatch, net: dict, steps, check=None, before_teardown=None):
    """The night's sequence, step by step with its draws as printed; `check(m)` after the last step, then
    the teardown (it judges I3 and I7, as Hypothesis's run did); `before_teardown(m)` just before it."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(net)
        for inv in _NIGHT_INVARIANTS:
            getattr(m, inv)()
        for rule, *draws in steps:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, f"{rule} left draws unused: {s.values}"
            for inv in _NIGHT_INVARIANTS:
                getattr(m, inv)()
        if check:
            check(m)
        if before_teardown:
            before_teardown(m)
    finally:
        m.teardown()


def _iso_on_the_subnet_nsg_net(api: dict | None = None, legacy=None):
    net = _net(subnet_nsg=[], legacy=legacy, web_nic={"own": "dedicated"}, api_nic={"own": "dedicated", **(api or {})},
               db_nic_1={"own": "dedicated", "rules": [_night_rule("allow-lateral-out", 100)]})
    return {**net, "edge_nsg": None, "data_primary": False}


def _iso_left_out_of_the_releases_reach(m):
    """Db--01 isolated by rules on nsg-subnet, blocked there (its entry names nsg-subnet), the NSG taken off
    the subnet, its state lost: db-nic-1's isolation rules lie on an NSG that governs nothing, that only the
    block entry names — the unblock's trace, never the release's. db-nic-0, left with no NSG at all, has its
    rules swept by the release wherever they lie: never out of its reach."""
    from glorfindel import actions

    from .test_invariants import _nic_hash
    on = {n for n in m.fake.nsgs[key(_SUBNET)]["rules"] if n.startswith("glorfindel-iso-db--01-")}
    assert {n for n in on if _nic_hash(_DB_NIC1) in n}, f"the world: db-nic-1's isolation on nsg-subnet: {on}"
    assert m.fake.subnets[key(_SUBNET_APP)]["nsg"] is None and m._state(DB) is None
    entry = next(e for e in actions._load_block_entries(DB) if e.get("ip") == ATTACKER)
    assert entry["nsg"] == "rg-net/nsg-subnet", entry
    assert (key(_SUBNET), _nic_hash(_DB_NIC1)) in m._loose(DB, "iso"), "out of the release's reach"
    assert not m._loose(DB, "block"), "the entry names nsg-subnet: in the unblock's reach (I7)"
    if m.fake.nics[_DB_NIC0]["nsg"] is None:
        assert (key(_SUBNET), _nic_hash(_DB_NIC0)) not in m._loose(DB, "iso"), "a bare NIC's: swept"


def test_the_night_of_25_11_a_block_entry_is_not_the_releases_trace(monkeypatch):
    """Night of 25/11, its first I3 (the log's l. 1044; 29 steps, reduced to 4): the teardown's release says
    `released` and leaves db-nic-1's isolation rules on nsg-subnet, an NSG the customer took off the subnet
    after the state was lost. The release never goes there: nothing it reads to find its rules names it. The
    oracle read them in its reach because Db--01's block entry names nsg-subnet (`_loose`, M7571)."""
    _night_25_11(monkeypatch, _iso_on_the_subnet_nsg_net(),
                 (*_ISO_RACE, ("lose_state", DB)), check=_iso_left_out_of_the_releases_reach)


def test_the_night_of_25_11_a_release_after_the_quarantine_is_judged_the_same(monkeypatch):
    """Night of 25/11, its second I3 (l. 1761; 22 steps, reduced to 5): the same world, then an older
    isolation's VM gone and the quarantine altered, the state lost, a pass — the recovery's release says
    `released` and leaves db-nic-1's isolation rules on nsg-subnet: judged as above (M7571)."""
    quarantine = _NSG.format(rg="rg-edge", name="nsg-glorfindel-quarantine-northeurope")
    _night_25_11(monkeypatch, _iso_on_the_subnet_nsg_net(api={"policy": True}, legacy=("api-nic", True)),
                 (*_ISO_RACE,
                  ("an_old_isolations_vm_goes_away", (_NSG.format(rg="rg-edge", name="nsg-api-nic"), API),
                   "rg-app1", "api", "Windows", False),
                  ("quarantine_altered_then_reasserted", DB, DB.lower(), None, True, True, quarantine,
                   "non_disruptive", "both")))


def test_the_night_of_25_11_a_bare_nics_rules_stay_the_releases(monkeypatch):
    """The other side of the first I3: the release made to forget the sweep of a NIC left with no NSG at all
    (`_away_split`, D80) leaves db-nic-0's isolation rules on nsg-subnet, as nothing traces it either — and
    says `released`. db-nic-0 is bare: the release looks for its rules on every NSG, they are in its reach,
    I3 fails (M7575)."""
    from glorfindel.providers.azure.connector import AzureConnector

    def forgetful(m):
        assert m.fake.nics[_DB_NIC0]["nsg"] is None, "the world: db-nic-0 bare"
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(AzureConnector, "_away_split", lambda self, *a, **k: ([], []))
            with pytest.raises(AssertionError, match="I3: release said released"):
                m.recover()
    _night_25_11(monkeypatch, _iso_on_the_subnet_nsg_net(), (*_ISO_RACE, ("lose_state", DB)),
                 before_teardown=forgetful)


def test_the_night_of_25_11_an_acknowledged_loss_behind_an_emptied_quarantine(monkeypatch):
    """Night of 25/11, its L1 (l. 1405; 22 steps, reduced to 5, the forensic access dropped): Db--01 blocked
    — db-nic-0's deny on its own NSG, a perimeter pair on nsg-data —, isolated into our quarantine, then our
    rules taken off, the quarantine emptied. The pass says the block's rules gone (« ne gouverne plus »: the
    quarantine no longer blocks, `verify_block`), the operator acknowledges that card. A deny of db-nic-0 then
    turned into an allow: no worse — gone and said already. The oracle read it intact at the acknowledgement,
    by the quarantine's leniency, and demanded a card more (`_acked_at`, M7573)."""
    from .invariant_hold import GONE, INTACT, block_rules
    deny = "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc"
    nsg0 = _NSG.format(rg="rg-app1", name="nsg-db-nic-0")
    net = {**_net(quarantine=True, subnet_nsg=[], data_subnet=[], web_nic={"own": "dedicated"},
                  db_nic_0={"own": "dedicated"}, api_nic={"own": "dedicated"}), "edge_nsg": None, "data_primary": True}

    def acknowledged(m):
        assert m.acked_hold[DB][(nsg0, deny)] == GONE, "gone at the ack: the quarantine no longer blocks"
        assert block_rules(m, DB)[(nsg0, deny)] == GONE, "turned since"
        assert block_rules(m, DB)[(nsg0, f"{deny}-out")] == INTACT, "the leniency, whole outside the ack"
        assert not m._quarantine_intact(key(m.fake.nics[_DB_NIC0]["nsg"])), "the world: the quarantine emptied"
    pair = (_NSG.format(rg="rg-net", name="nsg-data"), "glorfindel-block-192-31-196-7-db--01-"
            "1226071a55648029598364adf7c4dd07")
    app = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/app"
    _night_25_11(monkeypatch, net, (
        ("promoted_beside_a_turned_block", DB, DB.lower(), None, None, pair, False, app, "rg-new", "web", "Windows"),
        ("graph_card_before_a_disappearance", DB, DB, None, True, "human_only"),
        ("operator_acknowledges", 3),
        ("address_reused", WEB2, WEB2, None, False, None, False, "rg-new", "batch", None, "Linux", False),
        ("block_turned_then_reasserted", "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/"
         "virtualMachines/batch", "/subscriptions/s/resourcegroups/rg-new/providers/microsoft.compute/"
         "virtualmachines/batch", None, "vm", None, (nsg0, deny), "non_disruptive")), check=acknowledged)


# ── The 0.6.8 release gate (25/11, run 45684580730, 2 000 sequences, on main 69eb2a17): two I7 (REL068) ──
# Replayed on Linux from the gate's @reproduce_failure, each reduced step by step (a greedy removal, each
# candidate kept only if it still failed). One is this oracle's, fixed here: `_loose` asked an NSG taken off a
# subnet to govern nothing at all, where the unblock's reach is the NSGs that govern one of the VM's NICs.
# The other is the product's (`reset --from-azure` clears a block entry whose NSG it never read), left out.
_SUBNET_B = _NSG.format(rg="rg-net", name="nsg-subnet-b")
_DATA_SUBNET = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/data"
_WEB_NIC = _nic("rg-app1", "web-nic")


def _gate_068_net(web_nic: dict) -> dict:
    tier = [_night_rule("allow-https", 100), _night_rule("deny-lateral-in", 130)]
    return {**_net(subnet_nsg=[], data_subnet=[], tier_rules=tier, web_nic=web_nic), "data_primary": True}


# app's NSG replaced by nsg-subnet-b; web blocked there, cut by a crash before its entry; Db--01 blocked, its
# block promoted beside one of its denies turned, and a new VM, api, given nsg-subnet-b on its own NIC; then
# nsg-subnet-b taken off app (the gate's 29 steps, reduced to 4). `crash`: the call the block's fault cuts,
# after its two rules, before its entry (the 9th as the gate drew it; the 7th for a NIC without NSG).
def _gate_068(crash: int = 9) -> tuple:
    return (("customer_changes_subnet_nsg", _SUBNET_APP, "replaced"),
            ("block", WEB1, WEB1, (crash, "before-crash"), None),
            ("promoted_beside_a_turned_block", DB, DB, None, None,
             (key(_SUBNET_B), "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc-out"),
             True, 0, 20, _DATA_SUBNET, "rg-app1", "api", "Windows"),
            ("customer_changes_subnet_nsg", _SUBNET_APP, "off"))


def _web_on_api_s_nsg(m) -> list:
    """The world: web's two block rules on nsg-subnet-b, no entry of web's names them (the crash), and
    nsg-subnet-b off app, on api's NIC alone — on no NIC of web's. The NICs that carry it."""
    from glorfindel import actions

    from .test_invariants import _nic_hash
    on = [n for n in m.fake.nsgs[key(_SUBNET_B)]["rules"] if _nic_hash(_WEB_NIC) in n]
    assert len(on) == 2, f"the world: web's block on nsg-subnet-b: {on}"
    assert not actions._load_block_entries(WEB1), "the world: the block cut before its entry"
    assert m.fake.subnets[key(_SUBNET_APP)]["nsg"] is None
    holders = [n for n, c in m.fake.nics.items() if key(c["nsg"] or "") == key(_SUBNET_B)]
    assert holders and not {key(n) for n in m.fake.vms[key(WEB1)]["nics"]} & set(holders), holders
    return holders


def test_the_068_gate_a_crashed_blocks_rules_on_an_nsg_given_to_another_vm_are_out_of_reach(monkeypatch):
    """The gate's first I7 (the log's l. 1084): « block rules of web left after unblock: nsg-subnet-b/… ».
    web's NIC keeps its own NSG; nothing it carries, nothing of web's state names nsg-subnet-b, and the block
    that wrote there was cut by a fault: the unblock never goes there. The oracle read the rules in its reach
    because nsg-subnet-b governs a NIC — api's (`_loose`, M7712)."""
    from .test_invariants import _nic_hash

    def check(m):
        _web_on_api_s_nsg(m)
        assert m.fake.nics[_WEB_NIC]["nsg"], "web's NIC keeps its own NSG"
        assert (key(_SUBNET_B), _nic_hash(_WEB_NIC)) in m._loose(WEB1, "block"), "out of the unblock's reach"
    _night_25_11(monkeypatch, _gate_068_net({"own": "tier"}), _gate_068(), check=check)


def test_the_068_gate_a_bare_nics_rules_on_an_nsg_given_to_another_vm_stay_the_unblocks(monkeypatch):
    """The other side: web's NIC with no NSG at all — its subnet's taken off, none of its own. The unblock
    looks for its rules on every NSG of the subscription (`_unplaced_blocks`): nsg-subnet-b, api's, is in its
    reach. Made to forget that sweep, the unblock leaves them and I7 fails (M7713)."""
    from glorfindel.providers.azure.connector import AzureConnector

    from .test_invariants import _nic_hash

    def check(m):
        _web_on_api_s_nsg(m)
        assert m.fake.nics[_WEB_NIC]["nsg"] is None, "the world: web's NIC bare"
        assert (key(_SUBNET_B), _nic_hash(_WEB_NIC)) not in m._loose(WEB1, "block"), "a bare NIC's: in reach"

    def forgetful(m):
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(AzureConnector, "_unplaced_blocks", lambda self, *a, **k: [])
            with pytest.raises(AssertionError, match=r"I7: block rules of \S+/web left after unblock"):
                m.recover()
    _night_25_11(monkeypatch, _gate_068_net({"own": None}), _gate_068(7), check=check, before_teardown=forgetful)


def test_the_068_gate_a_reset_takes_off_the_block_its_entry_names_on_an_nsg_taken_off(monkeypatch):
    """The 0.6.8 release gate (25/11, run 45684580730, 2 000 sequences), its second I7 (the log's l. 1428;
    23 steps, reduced to 3): web blocked on its subnet's NSG, that NSG replaced by another of the customer's,
    then `reset --from-azure`. The reset read only the NSGs the NICs carry and the placements of the
    isolation state (I3V): it said `swept`, took nothing off, and cleared the block entry that named
    nsg-subnet — the pair left there, nothing to trace it any more; the teardown's unblock found nothing
    (« block rules of web left after unblock »). It reads the NSG a block entry's placement names too now
    (REL068)."""
    from glorfindel import actions

    from .test_invariants import _nic_hash
    web_nic = _nic("rg-app1", "web-nic")
    net = {**_net(subnet_nsg=[], data_subnet=[], tier_rules=[_night_rule("allow-https", 100),
                                                             _night_rule("deny-lateral-in", 130)],
                  web_nic={"own": "tier"}), "data_primary": True}

    def check(m):
        assert m.fake.subnets[key(_SUBNET_APP)]["nsg"] is not None, "the world: app's NSG replaced"
        left = [n for n in m.fake.nsgs[key(_SUBNET)]["rules"] if _nic_hash(web_nic) in n]
        assert not left, f"reset --from-azure said swept, web's block left on nsg-subnet: {left}"
        assert not actions._load_block_entries(WEB1)
    _night_25_11(monkeypatch, net, (("block", WEB1, WEB1, None, None),
                                    ("customer_changes_subnet_nsg", _SUBNET_APP, "replaced"),
                                    ("reset_from_azure", WEB1, WEB1, None)), check=check)


# MAC1 (#1178): the night « Invariants (deep) » of 24/11 on 79a5f111, red on macOS only (run 45406956708,
# seed 397333194, 10 000 examples), green on ubuntu: « I9: the reassertion isolated …/rg-app1/…/batch again
# mid-release ». Replayed on Linux, Hypothesis said DidNotReproduce: every draw the same, the outcome not.
# What differs is the order a directory is listed in: Path.glob reads it as the file system gives it,
# and the reassertion goes through the VMs' blocks in that order (`active_blocks`). APFS, the macOS
# runners' (case-insensitive), lists a directory by a hash of each name — the CRC-32C of its normalized,
# case-folded UTF-32 form, complemented, its low 22 bits (Apple File System Reference, `j_drec_hashed_key_t`);
# ext4 by a hash of its own, seeded per file system. Sorted by name, or in reverse, the failure does not
# come back; in APFS's order, it does, rule for rule.
def _crc32c(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def _apfs_order(name: str) -> tuple[int, str]:
    """Where a case-insensitive APFS volume lists `name` in its directory: by its hash, then by name."""
    import unicodedata
    folded = unicodedata.normalize("NFD", name.casefold()).encode("utf-32-le")
    return (~_crc32c(folded)) & 0x3FFFFF, name


def apfs_listing_order(monkeypatch) -> None:
    """Every directory listed as macOS lists it (MAC1): what the CI on ubuntu keeps."""
    import pathlib
    real = pathlib.Path.glob
    monkeypatch.setattr(pathlib.Path, "glob", lambda self, pattern, *a, **k: iter(
        sorted(real(self, pattern, *a, **k), key=lambda f: _apfs_order(f.name))))


def test_apfs_lists_a_directory_by_the_hash_of_its_names():
    """The order the simulation gives: not the names' (the piste set aside on 25/11 sorted them)."""
    names = ["batch--d221ceb4.json", "batch--13076a41.json", "web--029ca9bc.json", "web--8c80877a.json"]
    assert sorted(names, key=_apfs_order) == [
        "batch--d221ceb4.json", "web--029ca9bc.json", "batch--13076a41.json", "web--8c80877a.json"]
    assert sorted(names, key=_apfs_order) not in (sorted(names), sorted(names, reverse=True))


_MAC1_BATCH = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/batch"
_MAC1_BATCH_NEW = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/batch"
_MAC1_429 = ("nic.get", "always-429")
_MAC1_STEPS = (
    # api deleted, its address given to a new VM named batch in rg-app1 (on nsg-edge's subnet); web of
    # rg-app2 deleted, its address to a second batch, in rg-new, on nsg-db-nic-1: two homonyms.
    ("address_reused", API, API, _MAC1_429, False, 22, False, "rg-app1", "batch", None, "Linux", True,
     _MAC1_429, "human_only"),
    ("address_reused", WEB2, WEB2, (10, "before-429"), False, 22, False, "rg-new", "batch",
     "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Network/networkSecurityGroups/nsg-db-nic-1",
     "Linux", False),
    ("race", _MAC1_BATCH_NEW, ("isolate", "release"), 705),
    ("race", WEB1, ("release", "reassert"), 17),
    # The reassertion holds the lock of the name batch for both homonyms in a row (APFS's order): the
    # release of rg-app1's waits its 40 turns and gives up — refused, nothing written. The night's
    # interleaving was 42735696; RSM3 (#1169) gave the reassertion one read more under the lock of the
    # deleted web (its VM gone or not, `vm_gone`), and in that one the release got the lock of batch while
    # the pass held web's. 430 refuses it before RSM3 and after (searched over 0–599: 430 and 502). ISO12c gave a
    # new bypass card its shape in a write of its own (`said_shape`): 430 no longer refuses it; 502 still does,
    # before ISO12c and after (searched again over 0–599: 210, 502 and 518).
    ("race", _MAC1_BATCH, ("release", "reassert"), 502),
    # Its rules taken off; the first pass, in non_disruptive, puts its isolation back (the second disappearance
    # is said, by design).
    ("graph_card_before_a_disappearance", _MAC1_BATCH, _MAC1_BATCH.lower(), None, False, "non_disruptive", 22),
)


def test_a_release_refused_at_the_lock_in_a_race_is_not_under_way(monkeypatch):
    """MAC1 (#1178), reduced from 15 rules to 6 and a plainer network, in the macOS order (`apfs_listing_order`).
    The oracle's, not the product's: the machine's journal marked a release under way before the race and
    ended it only on « released » — a release refused at the VM's lock, which never started, stayed under
    way for good, and the isolation the reassertion puts back read as « isolated again mid-release ». As
    `_release` reads one alone, a release that failed before writing anything to Azure started nothing;
    who wrote is the fake's journal, by thread (`_refused_lifts_started_nothing`). The product is unchanged."""
    invariant_env(monkeypatch)
    apfs_listing_order(monkeypatch)
    m = IsolationMachine()
    try:
        m.build({**_net(web_nic={"own": "dedicated"}, db_nic_1={"own": "dedicated"}),
                 "edge_nsg": [_rule("allow-ssh", 101, _TEMPLATES["allow-ssh"])]})
        for rule, *draws in _MAC1_STEPS:
            if rule == "graph_card_before_a_disappearance":
                # The release, refused past its wait (SEC-H), wrote nothing — batch still isolated on Azure
                # (the test's measure; M7576). The world: its state without the intent a release writes first, once
                # it holds the lock (read as a diagnostic: the refusal is what this sequence plays).
                assert m._footprint(_MAC1_BATCH), "the release of batch was not refused (APFS's order not in play?)"
                assert "releasing_at" not in (m._state(_MAC1_BATCH) or {}), "the world: the release of batch began"
            getattr(m, rule)(data=Script(*draws))     # I9 judged inside, on the journal
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
    finally:
        m.teardown()


def _mac1_ops(one="release", two="reassert"):
    return (("op-1", (_MAC1_BATCH, one, None)), ("op-2", (_MAC1_BATCH, two, None)))


_MAC1_REFUSED = {"op-1": (None, TimeoutError("VM batch busy")), "op-2": ([], None)}


@pytest.mark.parametrize("case, ops, results, under_way, wrote, leaves", [
    ("refused, nothing written", _mac1_ops(), _MAC1_REFUSED, set(), set(), True),
    ("failed after it wrote", _mac1_ops(), _MAC1_REFUSED, set(), {"op-1"}, False),
    ("the other lift failed too, after it wrote", _mac1_ops("release", "reset"),
     {"op-1": (None, TimeoutError("VM batch busy")), "op-2": (None, RuntimeError("cut off"))}, set(), {"op-2"},
     False),
    ("under way before the race", _mac1_ops(), _MAC1_REFUSED, {_MAC1_BATCH}, set(), False),
    ("a write by a thread of neither", _mac1_ops(), _MAC1_REFUSED, set(), {"Thread-7"}, False),
])
def test_a_lift_leaves_under_way_only_when_it_started_nothing(case, ops, results, under_way, wrote, leaves):
    """MAC1's journal alone (`_refused_lifts_started_nothing`, a pure function): a lift that failed and
    wrote nothing leaves « under way »; one that wrote, one beside another lift of the VM, one under way
    before the race, or any write the race can't tie to one of its operations keep it there (M7577)."""
    from .test_invariants import _refused_lifts_started_nothing
    releasing = {_MAC1_BATCH}
    _refused_lifts_started_nothing(releasing, ops, results, under_way, wrote)
    assert (_MAC1_BATCH not in releasing) is leaves, case


def test_the_journal_keeps_its_writers_in_step():
    """`_Journal` (MAC1's review): an entry comes in with its writer, whatever the way in."""
    j = FakeAzure().journal
    j.append({"op": "a"})
    j.extend([{"op": "b"}])
    j += [{"op": "c"}]
    j.insert(0, {"op": "d"})
    j.insert(-1, {"op": "e"})
    assert len(j.by) == len(j) == 5 and set(j.by) == {"MainThread"}


# ISO1 (#1194): the quarantine off, Db--01's db-nic-0 behind the tier NSG, db-nic-1 with no NSG at all
# (none of its own, none on its subnet). The isolation put db-nic-0's pair on the tier NSG, then refused
# db-nic-1 — with no state: the card said the VM not isolated, a NIC cut off.
_ISO1_NET = {"db_nic_0": {"own": "tier"}}


def test_an_isolation_refused_on_a_bare_nic_records_what_it_wrote(monkeypatch):
    """The machine sees it at the isolation (I8: raised after isolating part of the VM, no fault
    played, no state). RSM3's night (25/11, run 45620147549) met it later, as a release that said
    released over the pair left (I3), once the NSG that held it was off its subnet. The release then
    takes the pair off, by the state's placement (M7681)."""
    _run(monkeypatch, _net(**_ISO1_NET),
         ("isolate", DB, DB, None),
         ("release", DB, DB, None))


def test_a_partial_isolation_on_an_nsg_taken_off_its_nic_since_is_released(monkeypatch):
    """The same partial isolation, then the customer takes the tier NSG off db-nic-0: no NSG of the
    VM's carries the pair any more. Recorded, the release takes it off by its placement, whatever
    governs the NIC now, and the NSG put back one day cuts nothing. (Unrecorded, a NIC left with no NSG
    of its own has its rules looked for on every NSG, D80, `_away_rules`; a subnet's NSG off its subnet,
    the night's case, has not: RSM3's.) Called on the connector, not through the machine's step: the
    release is measured, then the error and the state (M7681)."""
    from glorfindel.actions import PartialActionError
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_net(**_ISO1_NET))
        with pytest.raises(RuntimeError, match="has no NSG") as ei:
            m.connector.isolate_vm(DB)
        state = m._state(DB)
        nic0 = _nic("rg-app1", "db-nic-0")
        tier = key(m.fake.nics[nic0]["nsg"])
        assert any(n.startswith("glorfindel-iso") for n in m.fake.nsgs[tier]["rules"])
        m.fake.nics[nic0]["nsg"] = None                    # the customer, the portal: off the NIC
        out = m.connector.release_isolation(DB)
        assert out["status"] == "released", out
        assert not [n for n in m.fake.nsgs[tier]["rules"] if n.startswith("glorfindel-iso")], (
            "released, the pair left on the tier NSG")
        assert m._state(DB) is None
        m.fake.nics[nic0]["nsg"] = m.fake.nics[nic0]["design_nsg"]     # put back one day: nothing cut
        assert m._released(DB, own=True), "the tier NSG back on db-nic-0 cuts it off again"
        assert isinstance(ei.value, PartialActionError) and ei.value.failed_nic == "db-nic-1"
        assert state and state.get("partial") and state.get("failed_nic") == "db-nic-1", state
    finally:
        m.teardown()


# RSM3's night (25/11, run 45620147549, ubuntu, two seeds): the same defect as ISO1's, met later. The
# quarantine off, Db--01's data subnet left with no NSG — db-nic-1 bare. The isolation put db-nic-0's
# pair on the app subnet's NSG (its own, the tier's, lets SSH in first), then refused db-nic-1, with no
# state. The customer then changes the app subnet's NSG: the release, with nothing recorded, said
# released — the pair kept on that NSG, named for db-nic-0. « I3: release said released, …/Db--01 is not
# back to its design ». Fixed by ISO1 (the partial isolation recorded, M7681); RSM2a's step
# (`customer_changes_subnet_nsg`) is what reaches it.
_SUBNET_DATA = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/virtualnetworks/vnet-hub/subnets/data"


@pytest.mark.parametrize("how", ["off", "replaced"])
def test_a_bare_nic_refused_then_its_subnet_nsg_taken_off_is_released(monkeypatch, how):
    """The night's first sequence, minimised by hand: the data subnet's NSG off, the isolation refused
    on the bare NIC, then the app subnet's NSG taken off or replaced by the customer (M7681)."""
    ssh = _rule("allow-ssh", 100, _TEMPLATES["allow-ssh"])
    _run(monkeypatch, _net(subnet_nsg=[], data_subnet=[], tier_rules=[ssh], db_nic_0={"own": "tier"}),
         ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"),
         ("isolate", DB, DB, None),
         ("customer_changes_subnet_nsg", _SUBNET_APP, how))


@pytest.mark.parametrize("seq", ["interrupted_release", "race"])
def test_a_bare_nic_refused_then_a_cut_release_or_a_race_then_its_subnet_nsg_changed(monkeypatch, seq):
    """The night's two other sequences, as it left them (minimised by hand: three steps each): the
    isolation refused on the bare NIC inside a release cut off midway, or inside a race, then the app
    subnet's NSG replaced or taken off (M7681)."""
    https, lat, ssh = (_TEMPLATES[n] for n in ("allow-https", "deny-lateral-in", "allow-ssh"))
    net = _net(subnet_nsg=[_rule("allow-https", 110, https)],
               data_subnet=[_rule("allow-https", 100, https), _rule("deny-lateral-in", 130, lat)],
               tier_rules=[_rule("allow-ssh", 100, ssh), _rule("deny-lateral-in", 130, lat)],
               db_nic_0={"own": "tier"})
    middle = ("interrupted_release", DB, DB.lower(), (7, "before-429"), 7, "before-crash", True,
              "non_disruptive", None) if seq == "interrupted_release" else \
        ("race", DB, ("unblock", "reassert"), 25870)
    _run(monkeypatch, net,
         ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"),
         middle,
         ("customer_changes_subnet_nsg", _SUBNET_APP, "replaced" if seq == "interrupted_release" else "off"))


# REL068b (#1209): the 0.6.8 release gate (PR #1208, run 45708876393, ubuntu, 2 000 sequences), 23 steps
# reduced to 3. A perimeter pair said off its subnet — the customer took the data subnet's NSG off — on a
# card the operator acknowledged; then Db--01 blocked again, whole (scope vm, the merged entry): a new
# block, a new episode (docs/design/reaffirmation.md, « épisode » ; L1Q, #363). The write kept the mark of
# that card (`perimeter_off_said`), and every pass after found « said for this NSG » and wrote nothing —
# « L1: the block on …/Db--01 vanished from Azure; the reassertion neither put it back nor said so ». Fixed
# in the product: the block written whole drops that mark with the other drift marks (M7741).
_REL068B_BLOCKED_AGAIN = "blocked_again_after_an_acknowledged_drift"


def _rel068b_net():
    """The gate's world, what it needs of it: Db--01's primary NIC on the data subnet, whose NSG lets SSH in
    and denies the lateral flows; db-nic-0 on its own NSG, db-nic-1 on the tier's."""
    lat = _rule("deny-lateral-in", 130, _TEMPLATES["deny-lateral-in"])
    ssh = _rule("allow-ssh", 100, _TEMPLATES["allow-ssh"])
    return {**_net(tier_rules=[ssh], data_subnet=[ssh, lat], db_nic_0={"own": "dedicated", "rules": [lat]},
                   db_nic_1={"own": "tier", "policy": True}), "data_primary": True}


def test_the_068_gate_a_block_written_again_says_its_pair_still_off_the_subnet(monkeypatch):
    """The gate's sequence as the machine left it, reduced to its three steps: Db--01 blocked on its
    subnet and for itself, the data subnet's NSG taken off, then blocked again after the card that says it
    acknowledged (the composite rule's draws, in order: its VM, id, fault, port, the mate, « replace »,
    the mate's id, its port, the last pass's mode)."""
    _run(monkeypatch, _rel068b_net(),
         (_REL068B_BLOCKED_AGAIN, DB, DB, None, 22, WEB2, True, DB, 22, "human_only"),
         ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"),
         (_REL068B_BLOCKED_AGAIN, DB, DB.lower(), ("rule.list", "always-429"), None, WEB2, True, DB.lower(), None,
          "human_only"))


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_the_068_gate_an_acknowledged_pair_off_its_subnet_is_said_again_once_blocked_again(monkeypatch, mode):
    """The same, in its primitive steps: Db--01's perimeter block on the data subnet, its NSG taken off by
    the customer, the pass says it (`perimeter_off`), the operator acknowledges that card; Db--01 blocked
    for itself — its entry written whole, merged —, and the next pass, in either mode, says the pair gone
    again (never put back: the NSG off is the customer's, E7)."""
    _run(monkeypatch, _rel068b_net(),
         ("block_perimeter", DB, DB, None, False),
         ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"),
         ("reassert", "human_only", None),
         ("operator_acknowledges", 0),
         ("block", DB, DB, None, None),
         ("reassert", mode, None))


# REL068b's review (Opus 5.5, 26/11), two sides of the mark the block written whole drops: the card it marked
# closes once the pair is read at home again, mark or none; and the reassertion's own put-back of a merged
# entry's VM rules (scope vm) keeps it — a write that leaves the pair where it lies ends no episode of it.
_NSG_TIER = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/networksecuritygroups/nsg-tier"
_NSG_DB0 = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networksecuritygroups/nsg-db-nic-0"


def _off_cards(monkeypatch, *steps) -> list[dict]:
    """The pair-off cards (`perimeter_off`) of every status, in the store's order, once `steps` ran on
    `_rel068b_net()`, each step under the three invariants `_run` checks."""
    from glorfindel import escalations
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_rel068b_net())
        for rule, *draws in steps:
            getattr(m, rule)(**({"data": Script(*draws)} if draws else {}))
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        return [e for e in escalations.all_escalations() if e.get("escalation_type") == "perimeter_off"]
    finally:
        m.teardown()


@pytest.mark.parametrize("how", ["replaced", "back"])
def test_the_068_gate_a_pair_off_card_closes_once_its_block_is_written_again_at_home(monkeypatch, how):
    """Db--01's perimeter block, the data subnet's NSG replaced (or taken off): the pass says the pair off
    its subnet. Db--01 blocked on its subnet again — on the NSG the subnet carries now — (or the NSG put
    back, then Db--01 blocked again whole): the pair holds at home, the mark gone with the write. The card
    closed only where the mark was set: pending for ever, a disappearance said of a pair that holds."""
    again = (("block_perimeter", DB, DB, None, False),) if how == "replaced" else (
        ("block", DB, DB, None, None), ("customer_changes_subnet_nsg", _SUBNET_DATA, "back"))
    cards = _off_cards(monkeypatch,
                       ("block_perimeter", DB, DB, None, False),
                       ("customer_changes_subnet_nsg", _SUBNET_DATA, "replaced" if how == "replaced" else "off"),
                       ("reassert", "human_only", None),
                       *again,
                       ("reassert", "human_only", None),
                       ("reassert", "human_only", None))
    assert cards and not [c for c in cards if c["status"] == "pending"], cards


def test_the_068_gate_the_put_back_of_a_merged_blocks_vm_rules_keeps_its_pair_off_said(monkeypatch):
    """Db--01 blocked on its subnet and for itself (one merged entry), the data subnet's NSG taken off, then
    the VM's own rules deleted (an `apply`): each pass in non_disruptive puts back the VM's rules once
    (scope vm), never the pair. That write went through the block's own: it dropped the mark the pass had
    just set, and the next pass said the pair off again — two cards for one episode (R5)."""
    cards = _off_cards(monkeypatch,
                       ("block_perimeter", DB, DB, None, False),
                       ("block", DB, DB, None, None),
                       ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"),
                       ("terraform_apply", _NSG_TIER),
                       ("terraform_apply", _NSG_DB0),
                       *[("reassert", "non_disruptive", None)] * 4)
    assert len(cards) == 1 and cards[0]["status"] == "pending", cards


def _i7b_nsg(rg: str, name: str) -> str:
    return key(f"/subscriptions/s/resourceGroups/{rg}/providers/Microsoft.Network/networkSecurityGroups/{name}")


_I7B_TURNED = "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"


def _i7b_net() -> dict:
    """The world of seed 1048, as Hypothesis reduced it."""
    ssh, https, out = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "allow-lateral-out"))
    return {"subnet_nsg": [_rule("allow-ssh", 100, ssh)],
            "edge_nsg": [_rule("allow-https", 100, https), _rule("allow-lateral-out", 100, out)],
            "tier_rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)],
            "nics": {"web-nic": {"own": "tier", "rules": [], "policy": False},
                     "db-nic-0": {"own": None, "rules": [_rule("allow-https", 100, https)], "policy": True},
                     "db-nic-1": {"own": "dedicated", "policy": False,
                                  "rules": [_rule("allow-ssh", 100, ssh),
                                            _rule("deny-lateral-in", 130, _TEMPLATES["deny-lateral-in"])]},
                     "api-nic": {"own": None, "rules": [], "policy": False}},
            "windows": None, "config": {"quarantine": True, "readable": True, "rg": "", "forensic": []},
            "legacy": None, "data_subnet": None, "data_primary": True}


def _i7b_steps(web2: str) -> tuple:
    """Its steps, web of rg-app2 left live (as reduced) or deleted before the teardown (as in the run)."""
    api_app1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"
    return (
        ("customer_removes_rule", _i7b_nsg("rg-app1", "nsg-db-nic-1"), "allow-ssh"),
        ("customer_removes_rule", _i7b_nsg("rg-net", "nsg-tier"), "allow-ssh"),
        ("customer_removes_rule", _i7b_nsg("rg-app1", "nsg-db-nic-1"), "deny-lateral-in"),
        ("another_host_writes", WEB2, WEB2, None, "after-foreign", False),
        ("address_reused_under_a_turned_rule", API, API, None, 22,
         (_i7b_nsg("rg-edge", "nsg-edge"), "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"),
         _nic("rg-edge", "api-nic"), 0, 4, "rg-app2", "api", None, "Linux"),
        ("address_reused_under_a_turned_rule", WEB2, WEB2, (3, "before-429"), 22,
         (_i7b_nsg("rg-net", "nsg-tier"), _I7B_TURNED),
         _nic("rg-app2", "web-nic"), 0, 4, "rg-app1", "api", None, "Linux"),
        ("customer_removes_rule", _i7b_nsg("rg-net", "nsg-subnet"), "allow-ssh"),
        ("delete_vm", api_app1),
        ("another_host_writes", WEB1, WEB1, None, "after-foreign", True),
        ("address_reused_under_a_turned_rule", WEB1, WEB1, None, 22,
         (_i7b_nsg("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
         _nic("rg-app1", "web-nic"), 0, 4, "rg-app1", "web"),
        *([("delete_vm", WEB2)] if web2 == "deleted" else []))


@pytest.mark.parametrize("web2", ["live", "deleted"])
def test_the_sequence_of_seed_1048_a_turned_rule_brought_back_over_a_nic_by_an_earlier_release(monkeypatch, web2):
    """I7b (#1265): found by the machine on `main` 71cfa7aa, Hypothesis seed 1048 at 60 sequences
    (EREGION_HYPOTHESIS_SEED=1048), reduced by Hypothesis — « I7: …/rg-app2/…/web could not be
    released », `release_partial`: its deny on nsg-tier kept behind its own block rule, turned into
    an allow, aiming at 10.0.0.5. web of rg-app2 isolated (another host writing on its NIC), then
    blocked, that rule turned, its address changed: a new VM takes 10.0.0.5 and is deleted; web of
    rg-app1, isolated by quarantine, is given 10.0.0.5 in its turn. At the teardown the operator put
    back the turned rules our denies hold back before the releases — web of rg-app1's NIC in the
    quarantine then, out of nsg-tier: nothing to put back. Its release brought that NIC back to
    nsg-tier, under the turned rule; web of rg-app2's release rightly kept its deny, said, the turned
    rule named — the card asks it put back as a deny, or taken off, and nobody did. The product is
    right; the teardown's operator now does what the card asks after a release too, for a live VM as
    for a deleted one, from the test's journal (A0). Played twice: web of rg-app2 live, as Hypothesis
    reduced it, and deleted before the teardown, as in the unreduced run (its deny an orphan then).
    Red on `main` both ways; M8135–M8137 (`scripts/mutants/I7b.py`)."""
    _run(monkeypatch, _i7b_net(), *_i7b_steps(web2))


@pytest.mark.parametrize("lie", ["unnamed", "unsaid"])
def test_the_sequence_of_seed_1048_a_release_that_keeps_its_deny_without_saying_it_fails_on_i3(monkeypatch, lie):
    """I7b's check that the kept deny is said (M8138): the same sequence, the product made to lie in the
    test alone — every release's answer rewritten on its way out, the code untouched: the card no longer
    names the turned rule (`unnamed`), or no longer says the deny kept (`unsaid`, « gardée » gone). The
    teardown's operator must not put back what nobody asked: the oracle stops on I3 (said). Without that
    check it would put the rule back from its own journal and the release would end `released` — or,
    with nothing named, hold on I7 — and never point at the silence."""
    import shutil

    def lying(release):
        def wrapped(*a, **kw):
            out = release(*a, **kw)
            if isinstance(out, dict) and isinstance(out.get("failed"), list):
                out = {**out, "failed": [s.replace(_I7B_TURNED, "une de nos règles") if lie == "unnamed"
                                         else s.replace("gardée", "laissée") for s in out["failed"]]}
            return out
        return wrapped

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_i7b_net())
        m.connector.release_isolation = lying(m.connector.release_isolation)
        for rule, *draws in _i7b_steps("live"):
            getattr(m, rule)(**({"data": Script(*draws)} if draws else {}))
        with pytest.raises(AssertionError, match=r"I3 \(said\): the teardown's release of .*/rg-app2/.*/web"):
            m._recover_everything(lose_state=False)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


_I7C_TURNED = "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"


def _i7c_net() -> dict:
    """The world of the 0.6.14 release gate's seed 611984655 (and of the night of 28/11), as Hypothesis
    reduced it: no quarantine, web-nic on nsg-tier."""
    ssh, out, lateral = (_TEMPLATES[n] for n in ("allow-ssh", "allow-lateral-out", "deny-lateral-in"))
    return {"subnet_nsg": [_rule("allow-ssh", 100, ssh)], "edge_nsg": None,
            "tier_rules": [_rule("allow-ssh", 100, ssh)],
            "nics": {"web-nic": {"own": "tier", "rules": [_rule("deny-lateral-in", 130, lateral)], "policy": False},
                     "db-nic-0": {"own": "dedicated", "policy": False,
                                  "rules": [_rule("allow-ssh", 100, ssh), _rule("deny-lateral-in", 130, lateral)]},
                     "db-nic-1": {"own": None, "rules": [_rule("allow-lateral-out", 100, out)], "policy": True},
                     "api-nic": {"own": None, "policy": False,
                                 "rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)]}},
            "windows": None, "config": {"quarantine": False, "forensic": [], "rg": "", "readable": True},
            "legacy": None, "data_subnet": None, "data_primary": False}


def _i7c_steps() -> tuple:
    """Its four steps, reduced from Hypothesis's 29 (each dropped while the teardown failed the same way):
    web of rg-app2 isolated, its rule on nsg-tier turned into an allow, its address changed, a new VM (api
    of rg-app1) given the old one, 10.0.0.5; that VM left bare, its original unknown; then isolated and
    lifted, its address given to a new web of rg-app1 on nsg-tier; that web blocked, its block turned, then
    isolated in quarantine (a fault before a write)."""
    api_app1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"
    tier, subnet = _i7b_nsg("rg-net", "nsg-tier"), _i7b_nsg("rg-net", "nsg-subnet")
    return (
        ("kept_at_the_lift", WEB2, WEB2, None, "release", (tier, _I7C_TURNED), _nic("rg-app2", "web-nic"),
         0, 4, "rg-app1", "api",
         "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-tier",
         "Linux", False),
        ("bare_with_an_unknown_original", api_app1, api_app1, (2, "after-crash"), _nic("rg-app1", "api-nic-4"),
         "isolate+release", ("nsg.get", "always-429")),
        ("kept_at_the_lift", api_app1, api_app1, ("nsg.get", "always-429"), "reset", True, "unblock", 22,
         (subnet, "glorfindel-block-192-31-196-7-api-api-nic-4-c61d4680e44b55e95599b2a816849c01-out"),
         _nic("rg-app1", "api-nic-4"), 0, 20, "rg-app1", "web", True),
        ("kept_at_the_lift", WEB1, key(WEB1), (10, "before-429"), "release", "unblock", 22,
         (subnet, "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
         _nic("rg-app1", "web-nic"), 0, 4, "rg-new", "web", None, "Windows", False))


def test_the_sequence_of_seed_611984655_a_turned_isolation_rule_another_vm_s_since_an_earlier_release(monkeypatch):
    """I7c (#1293): found by the 0.6.14 release gate (seed 611984655 at 2 000 sequences, PR #1292) and by
    the night of 28/11 on `main` a6dcb314 — the same sequence —, reduced — « I7: …/rg-app2/…/web could not
    be released », `release_partial`: its rule of isolation on nsg-tier, turned into an allow by someone,
    « gardée », aiming at 10.0.0.5, the address of web of rg-app1's NIC now. That NIC sat in the quarantine
    at the teardown's first step, out of nsg-tier: the operator saw nothing to put back. web of rg-app1's
    release, first, brought it back under nsg-tier and the turned rule; web of rg-app2's release then rightly
    kept that rule — taken off, web of rg-app1 lost what it opens (I4, turned._opens_another) — and said so,
    naming it. The product is right (« ce qui est gardé est dit », 91dae76f); the teardown's operator now
    takes such a rule off by hand after a release too, as the card says of an isolation's rule, from the
    test's journal (A0). Red on `main`; M8316–M8318 (`scripts/mutants/I7c.py`)."""
    _run(monkeypatch, _i7c_net(), *_i7c_steps())


def _i7c_machine(monkeypatch):
    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_i7c_net())
    for rule, *draws in _i7c_steps():
        getattr(m, rule)(data=Script(*draws))
    return m


def test_the_sequence_of_seed_611984655_a_release_that_keeps_its_turned_rule_unsaid_fails_on_i3(monkeypatch):
    """I7c's check that the kept turned rule is said (M8319): the same sequence, every release's answer
    rewritten on its way out in the test alone — « gardée » gone from what names the turned rule. The
    teardown's operator must not take off what nobody said kept: the oracle stops on I3 (said)."""
    import shutil

    m = _i7c_machine(monkeypatch)
    try:
        release = m.connector.release_isolation

        def unsaid(*a, **kw):
            out = release(*a, **kw)
            if isinstance(out, dict) and isinstance(out.get("failed"), list):
                out = {**out, "failed": [s.replace("gardée", "laissée") if _I7C_TURNED in s else s
                                         for s in out["failed"]]}
            return out
        m.connector.release_isolation = unsaid
        with pytest.raises(AssertionError, match=r"I3 \(said\): the teardown's release of .*/rg-app2/.*/web"):
            m._recover_everything(lose_state=False)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_the_sequence_of_seed_611984655_a_turned_rule_kept_that_opens_no_other_vm_fails_on_i7(monkeypatch):
    """I7c's step takes off by hand only a turned rule that opens another VM's NIC now (M8317): the same
    sequence, web of rg-app1 given another address before the teardown — the turned rule opens nothing of
    another VM's any more —, and the product made to keep it all the same, in the test alone (its guard,
    `turned._opens_another`, answering « it opens another VM » for that rule). Nothing hangs on it: the
    teardown's operator leaves it, and the release fails I7."""
    import shutil

    from glorfindel.providers.azure import turned

    m = _i7c_machine(monkeypatch)
    try:
        m.customer_changes_ip(data=Script(_nic("rg-app1", "web-nic"), 0, 20))
        assert not any("10.0.0.5" in n["ips"] for n in m.fake.nics.values())
        real = turned._opens_another

        def keeps(nsg, rule, *a):
            if (getattr(rule, "name", "") or "").lower() == _I7C_TURNED:
                return turned._opens_text(rule.name, "10.0.0.5", "l'adresse de web-nic maintenant")
            return real(nsg, rule, *a)
        monkeypatch.setattr(turned, "_opens_another", keeps)
        with pytest.raises(AssertionError, match=r"I7: .*/rg-app2/.*/web could not be released"):
            m._recover_everything(lose_state=False)
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def _i11_net() -> dict:
    """The world of the night of 27/11 (seed 264378056, `main` 00bd1997), as reduced: the quarantine on."""
    ssh, https, lateral = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "deny-lateral-in"))
    return {"subnet_nsg": [_rule("allow-https", 100, https), _rule("deny-lateral-in", 130, lateral)],
            "edge_nsg": None, "tier_rules": [_rule("allow-ssh", 100, ssh), _rule("deny-lateral-in", 130, lateral)],
            "nics": {"web-nic": {"own": None, "rules": [_rule("allow-https", 100, https)], "policy": True},
                     "db-nic-0": {"own": None, "rules": [_rule("allow-ssh", 100, ssh)], "policy": True},
                     "db-nic-1": {"own": None, "policy": True,
                                  "rules": [_rule("allow-https", 100, https), _rule("deny-lateral-in", 130, lateral)]},
                     "api-nic": {"own": None, "rules": [_rule("allow-ssh", 100, ssh)], "policy": False}},
            "windows": None, "config": {"quarantine": True, "readable": True, "forensic": [], "rg": ""},
            "legacy": None, "data_subnet": None, "data_primary": False}


_I11_OLDER = "glorfindel-block-192-31-196-7-db--01-db-nic-"     # the earlier version's names (SEC-H)


def _i11_run(monkeypatch, fault, reached):
    """The night of 27/11's three steps, the earlier version's third write under `fault`; `reached(m)` read
    before the teardown, on the fake's rules and the block's entry: the state the sequence must end in."""
    from glorfindel import actions
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_i11_net())
        for rule, *draws in (
                ("block_turned_then_reasserted", DB, DB, (2, "before-429"), "both", 22,
                 (_i7b_nsg("rg-net", "nsg-subnet"),
                  "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc"), "non_disruptive"),
                ("an_earlier_version_isolates_or_blocks", DB, DB, (3, fault), "block", None),
                ("concurrently", DB, "unblock", 0, DB, "reassert", "non_disruptive", 27)):
            getattr(m, rule)(data=Script(*draws))
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        older = sorted(n for n in m.fake.nsgs[_i7b_nsg("rg-net", "nsg-subnet")]["rules"] if n.startswith(_I11_OLDER))
        reached(older, next((e for e in actions._load_block_entries(DB) if e.get("ip") == ATTACKER), None))
    finally:
        m.teardown()


def test_the_sequence_of_seed_264378056_an_unblock_that_leaves_an_older_rule_said_is_a_state_held(monkeypatch):
    """I7c (#1293), the night of 27/11 (seed 264378056 at 2 000, `main` 00bd1997): « I11: unblock and
    reassert at once left …/Db--01 with a state that isn't Azure's ». Its `@reproduce_failure` no longer
    replays on `main` (the machine's draws changed since), the sequence still fails as scripted; reduced
    from 29 steps to 3. Db--01 blocked subnet-wide and on its NICs, a rule turned and reasserted; an
    earlier version blocks it too, and is stopped after its third write: older-name rules on nsg-subnet,
    nothing in the VM's state recording them. The unblock (with the reassertion at once, or alone: the
    same end) takes off every rule it can prove the VM's and leaves those: « laissée », with its command
    (SEC-H, Jonathan's decision of 19/11) — the block entry kept, its placements gone, the rules in
    `unblock_failed`. The product is right; the oracle (`_consistent`) read « held » on the entries with
    placements alone, and found a rule on Azure with no state for it. Red on `main`; M8320
    (`scripts/mutants/I7c.py`).

    I11b (#1818): the night's fault was a 429 after that third write (`(3, "after-429")`). Since PRB2
    (#1805, 0ea320270) a deny that raised is read and, landed, counted: the earlier version's partial
    block now names db-nic-1's older rule, the unblock takes it off, nothing is left, the state never
    reached — M8320 survived the 0.8.1 release gate (the next test says that path). The state is still
    reachable, by what PRB2 cannot count: the process stopped after the write landed (`after-crash`, a
    `BaseException` past `put_counted`) — or a real earlier version, which never read its writes back.
    The end state is checked here, so that a change of path is red, never a mutant silently let through."""
    def reached(older, entry):
        assert older, "I11b: the earlier version's rules gone — the sequence no longer reaches its state"
        assert entry is not None and not entry.get("placements") and entry.get("unblock_failed"), (
            f"I11b: the block's entry is not the one kept by an unblock that leaves a rule: {entry}")
    _i11_run(monkeypatch, "after-crash", reached)


def test_the_sequence_of_seed_264378056_under_a_429_after_the_write_counts_the_older_rule_since_prb2(monkeypatch):
    """I11b (#1818): the night's own fault, a 429 after the earlier version's third write, since PRB2 (#1805):
    the rule landed is read and counted, its entry names it, and the unblock (with the reassertion at once)
    takes every rule of the block off — nothing left, the entry gone. Why the night's sequence stopped
    measuring M8320; the state of the previous test is reached only by a write nothing reads back."""
    def reached(older, entry):
        assert not older, f"I11b: an older rule counted under a 429 was left by the unblock: {older}"
        assert entry is None, f"I11b: the block's entry kept, every rule of it taken off: {entry}"
    _i11_run(monkeypatch, "after-429", reached)


# RSM3b (#1329), the review of RSM3 (25/11): one NSG on two subnets of a VM. nsg-subnet on app and on data (the
# machine's `data_shared`), Db--01's NICs on app (the primary) and on data, each behind its own NSG; Db--01 blocked
# on its subnet, for itself too or not; nsg-subnet then taken off app alone. RSM3's criterion — « the pair's NSG
# still governs a NIC of the VM » — read the pair held by db-nic-1, behind nsg-subnet on data: the check `True`, the
# pass silent, web of rg-app1 (on app) reached. The oracle read it so too (`invariant_hold`); it now reads the pair
# gone once its NSG is off the subnet it was laid on, and the code notes that subnet with the block
# (`perimeter_subnet`): the pass says it. Red on `main` (L1: « the block on …/Db--01 vanished from Azure »).
def _shared_net() -> dict:
    return {**_net(subnet_nsg=[], data_subnet=[], db_nic_0={"own": "dedicated"}, db_nic_1={"own": "dedicated"}),
            "data_primary": False, "data_shared": True}


_APP_SUBNET = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/virtualnetworks/vnet-hub/subnets/app"


@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
@pytest.mark.parametrize("merged", [True, False], ids=["merged", "alone"])
def test_a_shared_nsg_taken_off_the_perimeters_subnet_alone_is_said_by_the_pass(monkeypatch, merged, mode):
    steps = [("block_perimeter", DB, DB, None, False)] + ([("block", DB, DB, None, 22)] if merged else [])
    _run(monkeypatch, _shared_net(), *steps,
         ("customer_changes_subnet_nsg", _APP_SUBNET, "off"),
         ("reassert", mode, None))


# RSM3b (#1329), E8 (docs/design/reaffirmation.md §5): what the pass says of a VM deleted had unit tests alone
# (RSM3). The machine's property (`_deleted_vm_said`) judges it now, after every unfaulted pass: its own card
# (`vm_gone`), said once whatever the passes, nothing written of what its state names, closed once it is lifted.
@pytest.mark.parametrize("what", ["isolate", "block", "block_perimeter"])
def test_a_deleted_vm_is_said_once_nothing_written_and_its_card_closes_at_the_lift(monkeypatch, what):
    hold = {"isolate": (what, WEB1, WEB1, None), "block": (what, WEB1, WEB1, None, 22),
            "block_perimeter": (what, WEB1, WEB1, None, False)}[what]
    lift = [("release", WEB1, WEB1, None), ("reassert", "non_disruptive", None)] if what == "isolate" else []
    _run(monkeypatch, _net(subnet_nsg=[], web_nic={"own": "dedicated"}), hold,
         ("delete_vm", WEB1),
         ("reassert", "non_disruptive", None),
         ("reassert", "human_only", None),
         ("reassert", "non_disruptive", None), *lift)


def test_a_deleted_vm_whose_rule_was_turned_is_said_gone_never_bypassed(monkeypatch):
    """The first find of E8's property (RSM3b, 30/11, 200 sequences): web blocked for itself and on its subnet, its
    own deny turned into an allow behind a customer allow-ssh, then deleted, its address given to a new VM. The check
    read the bypass on the placements alone, the NICs unread (« (ResourceNotFound) »): verified `False`, nothing
    missing — the VM was asked gone only where rules were missing —, so the pass said « contourné » of a VM that no
    longer exists, never « n'existe plus ». A check that concludes without reading the VM's NICs now asks whether it
    is gone (`reassert_gone.checked`). Red on `main` (« E8: … deleted, its block recorded; no card says the VM no
    longer exists »)."""
    from .test_invariants import _TEMPLATES, _rule
    net = {**_net(subnet_nsg=[_rule("allow-ssh", 100, _TEMPLATES["allow-ssh"])], data_subnet=[],
                  legacy=("web-nic", False)), "data_primary": True, "data_shared": False}
    _run(monkeypatch, net,
         ("turned_then_address_reused", WEB1, WEB1, None, 22, "both", 22,
          (_i7b_nsg("rg-net", "nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
          "non_disruptive", False, 22, False, "rg-app1", "web", False, "non_disruptive"))


# DEL1 (#1388), E8: the night of 30/11 (13:46) found the orphan sweep's narrowing (U1G) read as a write « for »
# a VM deleted. Db--01 blocked (a rule per NIC on the subnet's NSG), deleted, its block still recorded; Azure gives
# db-nic-1's two addresses to two new VMs, one isolated by Glorfindel, the other held for nothing. The watch's pass,
# in non_disruptive, narrows db-nic-1's rule to the isolated VM's address and frees the other (A3, U1G) — what the
# sweep's own property demands (`orphan_sweep`, the teardown). E8 counted that write as one for Db--01. The oracle
# reads it now in the test's world: a rule of the deleted VM's state, still a deny, its addresses fewer, and every
# address taken away one a live NIC holds behind that NSG — a VM freed, never Db--01 put back nor widened.
_NEW_WEB = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web"
_NEW_API = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/api"


@pytest.mark.parametrize("held", ["isolate", "block"])
def test_a_deleted_vms_rule_narrowed_by_the_sweep_is_no_write_for_it(monkeypatch, held):
    hold = ("isolate", _NEW_WEB, _NEW_WEB, None) if held == "isolate" else ("block", _NEW_WEB, _NEW_WEB, None, 22)
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("block", DB, DB, None, 22),
         ("delete_vm", DB),
         ("create_vm", "westeurope", "rg-new", "batch", None, "Linux"),      # 10.0.0.6, db-nic-0's
         ("create_vm", "westeurope", "rg-new", "web", None, "Linux"),        # 10.0.0.7, db-nic-1's first
         ("create_vm", "westeurope", "rg-new", "api", None, "Linux"),        # 10.0.0.8, db-nic-1's second
         hold,
         ("reassert", "non_disruptive", None),
         ("reassert", "non_disruptive", None),
         ("orphan_sweep", None, "non_disruptive"))         # A3 in that world: the VM held for nothing freed


# DEL1b (#1393), E8: the review of DEL1 found the exemption looser than the sweep (`_freed_by_the_sweep`). Its two
# probes, frozen: the same world as DEL1's, one pass. A narrowing the wrong way — web's address (the VM Glorfindel
# holds) taken away, api's (held for nothing) kept — passed as « every address taken away held by a live NIC »;
# the next pass removed the rest, and E8 never said it. And a faulty write of Db--01's rule (widened to every
# address), then its narrowing, in the same pass, read as the narrowing alone: E8 judged the pass's net effect.
# The oracle asks now each address taken away be of a live NIC that NSG governs, of a VM outside `_held()` as the
# pass began, and the rule written once in the pass (its writes and deletes in the test's journal). Green on the
# code; red under M8879 and M8881 (« E8: the pass wrote … for …/Db--01, deleted »).
def _del1_world(monkeypatch, held: str, net: dict):
    hold = ("isolate", _NEW_WEB, _NEW_WEB, None) if held == "isolate" else ("block", _NEW_WEB, _NEW_WEB, None, 22)
    _run(monkeypatch, net,
         ("block", DB, DB, None, 22),
         ("delete_vm", DB),
         ("create_vm", "westeurope", "rg-new", "batch", None, "Linux"),      # 10.0.0.6, db-nic-0's
         ("create_vm", "westeurope", "rg-new", "web", None, "Linux"),        # 10.0.0.7, db-nic-1's first
         ("create_vm", "westeurope", "rg-new", "api", None, "Linux"),        # 10.0.0.8, db-nic-1's second
         hold,
         ("reassert", "non_disruptive", None))


@pytest.mark.parametrize("held", ["isolate", "block"])
def test_a_deleted_vms_rule_narrowed_the_wrong_way_is_a_write_for_it(monkeypatch, held):
    _del1_world(monkeypatch, held, _net(subnet_nsg=[]))


@pytest.mark.parametrize("held", ["isolate", "block"])
def test_a_deleted_vms_rule_written_twice_in_one_pass_is_a_write_for_it(monkeypatch, held):
    _del1_world(monkeypatch, held, _net(subnet_nsg=[]))


# DEL1b (#1393), E8, « that NSG governs »: db-nic-1 on the data subnet, behind its own NSG (nsg-data), Db--01's rule
# for it there. Its two addresses given to web and api, made on the app subnet: nsg-data governs neither, the rule
# cuts nobody — never narrowed, nothing written. A sweep that read every NIC holding its address as cut narrowed it
# to free api, a write of Db--01's rule that frees nothing: the exemption took it for the sweep's, an address
# taken away held by a live NIC anywhere. Green on the code; red under M8883.
@pytest.mark.parametrize("held", ["isolate", "block"])
def test_a_deleted_vms_rule_behind_an_nsg_that_does_not_govern_the_vm_freed_is_never_written(monkeypatch, held):
    _del1_world(monkeypatch, held, _net(subnet_nsg=[], data_subnet=[]))


# DEL1b (#1393), E8, « nothing written » for an isolation: web isolated by rules on its own NSG, deleted, its
# isolation still recorded; the pass says it gone and writes none of its rules. Red under M8882.
def test_a_deleted_vms_isolation_rules_are_never_written(monkeypatch):
    _run(monkeypatch, _net(subnet_nsg=[], web_nic={"own": "dedicated"}),
         ("isolate", WEB1, WEB1, None),
         ("delete_vm", WEB1),
         ("reassert", "non_disruptive", None),
         ("reassert", "human_only", None))


# ── INV1 (#1459): three counterexamples of the machine after `quarantine_altered_then_reasserted` ──
# Found by the CI of #1455 (run 46756016047, py3.12) at 200 sequences, replayed alike on `main` 44de4f27 and back to
# v0.6.14: an old defect. Their blobs reduced again here by hand, step by step, each step dropped while the same
# property still failed (the reassertion and its faults were not needed). One world for the three: the machine's
# draw, the subnet's NSG (nsg-subnet) shared by the data subnet (`data_shared`), on which db-nic-1 lies.
#
# I3 and U1 are one defect of the release (release.py, `_sweep_isolation`): it reads, for each NIC, the NSGs that
# govern THAT NIC, and takes off there that NIC's rules only. Db--01 isolated by rules on nsg-subnet, a pair per NIC;
# the customer takes nsg-subnet off the app subnet (db-nic-0's), it still governs db-nic-1 (the data subnet); the
# state lost. The release read nsg-subnet for db-nic-1, took off db-nic-1's pair, left db-nic-0's — named with
# db-nic-0's hash, ours, on an NSG it had just listed — and said `released` (I3). U1 is the same release, earlier:
# then db-nic-0's address passes to a new VM placed behind nsg-subnet, the data subnet's NSG is taken off too, and
# db-nic-0's pair, which nothing ties to Db--01 any more (the oracle's `_loose`), cuts that VM off — a live NIC's
# rule, no orphan for the sweep. The code was at fault (the release says « released » on a pair of its own left on
# an NSG it read), not the oracle: the rule is Glorfindel's by its name alone (`_nic_owns`), and Azure applies an
# NSG's rules to every NIC it governs, whatever NIC a name says (no measure needed: our own naming). The release
# now takes off, on an NSG it lists for one NIC, the pairs named with another NIC's hash of the VM, when that NSG
# no longer governs the other NIC (`_mates_iso_rules`). Red under M9040.
#
# I7 is the unblock's (unblock.py, `_sweep_block`): web blocked on nsg-subnet, its first rule turned into an allow
# and kept at the lift (I7c, its entry lost), blocked again under its second name (I4B), then nsg-subnet replaced on
# the app subnet (nsg-subnet-b). The unblock went to nsg-subnet for the entry's recorded names (its step 1), took
# them off, and its sweep looked only at the NSGs that govern web's NIC now: the first rule — web's hash, an allow
# that opens no one now — stayed, and `unblocked` was said. The reset already looks where a block entry's placement
# lies off the NIC (REL068, sweep.py); the unblock's sweep does so now (`_entry_nsgs_away`). Red under M9041.
_INV1_WEB_NIC = _nic("rg-app1", "web-nic")
_INV1_SUBNET_NSG = _NSG.format(rg="rg-net", name="nsg-subnet")
_INV1_NSG_DB0 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Network/networkSecurityGroups/nsg-db-nic-0"
_INV1_DATA = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/data"
_INV1_WEB_MARK = "web-web-nic-eac6a0ca6f60403dd58999aa40946459"
_INV1_ISOLATE_BOTH = ("concurrently", DB, "isolate", 0, WEB1, "isolate", "human_only", 0)


def _inv1_net():
    """The world the CI drew: nsg-subnet on the app subnet and, shared, on the data subnet (db-nic-1's)."""
    r = _night_rule
    return {
        "subnet_nsg": [r("allow-ssh", 150), r("allow-lateral-out", 120)],
        "edge_nsg": None, "tier_rules": [r("allow-https", 100), r("allow-lateral-out", 100)],
        "nics": {"web-nic": {"own": None, "rules": [r("allow-https", 100), r("allow-lateral-out", 100),
                                                    r("deny-lateral-in", 130)], "policy": False},
                 "db-nic-0": {"own": "dedicated", "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100)],
                              "policy": False},
                 "db-nic-1": {"own": None, "rules": [], "policy": False},
                 "api-nic": {"own": None, "rules": [r("allow-ssh", 100), r("deny-lateral-in", 130)],
                             "policy": True}},
        "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
        "legacy": None,
        "data_subnet": [r("allow-https", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
        "data_primary": False, "data_shared": True}


def test_inv1_release_i3_a_release_takes_off_a_nics_pair_on_an_nsg_it_read_for_another_nic(monkeypatch):
    """I3: « I3: release said released, …/Db--01 is not back to its design » at the teardown, before the fix. Db--01
    and web isolated by rules on nsg-subnet, the NSG taken off the app subnet, the role's writes denied, then
    Db--01 isolated again by quarantine (its state and tags lost between) and released twice, both refused."""
    def check(m):
        # The trap set: db-nic-0's pair on nsg-subnet, off its subnet, which still governs db-nic-1; the state lost.
        pairs = [n for n in m.fake.nsgs[key(_INV1_SUBNET_NSG)]["rules"] if n.startswith("glorfindel-iso-db--01-")]
        assert any("db-nic-0" in n for n in pairs) and any("db-nic-1" in n for n in pairs), pairs
        assert m.fake.subnets[key(_SUBNET_DATA)]["nsg"] and m.fake.subnets[key(_SUBNET_APP)]["nsg"] is None

    _night_25_11(monkeypatch, _inv1_net(), [
        _INV1_ISOLATE_BOTH,
        ("customer_changes_subnet_nsg", _SUBNET_APP, "off"),
        ("access_changes", True),
        ("bare_with_an_unknown_original", DB, DB, None, "release twice"),
    ], check=check)          # the teardown releases Db--01 (I3)


def test_inv1_release_u1_a_live_nics_pair_left_by_its_release_never_cuts_a_new_vm(monkeypatch):
    """U1: « U1: …/rg-app2/…/api still cut off by a deleted VM's rule after the orphan sweep », before the fix. The
    release of Db--01 (isolated again, then released, in `bare_with_an_unknown_original`) left db-nic-0's pair on
    nsg-subnet, read for db-nic-1; db-nic-0's address passed to a new VM behind nsg-subnet."""
    def check(m):
        left = [n for n in m.fake.nsgs[key(_INV1_SUBNET_NSG)]["rules"] if "db--01-db-nic-0" in n]
        assert not left, f"db-nic-0's pair left on nsg-subnet by the release: {left}"

    _night_25_11(monkeypatch, _inv1_net(), [
        _INV1_ISOLATE_BOTH,
        ("promoted_beside_a_turned_block", WEB1, WEB1, None, 22,
         (_INV1_SUBNET_NSG, f"glorfindel-block-192-31-196-7-{_INV1_WEB_MARK}"), True, 0, 4, _INV1_DATA,
         "rg-app1", "batch", "Linux"),
        ("customer_changes_subnet_nsg", _SUBNET_APP, "off"),
        ("bare_with_an_unknown_original", DB, DB, (13, "before-429"), _DB_NIC0, "isolate+release", None),
        ("customer_changes_ip", _DB_NIC0, 0, 20),
        ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"),
        ("promoted_beside_a_turned_block", WEB1, WEB1, ("vm.get", "always-429"), 22,
         (_INV1_SUBNET_NSG, f"glorfindel-block-192-31-196-7-{_INV1_WEB_MARK}-out"), False, _INV1_DATA,
         "rg-app2", "api", "Windows"),
    ], check=check)


def test_inv1_unblock_i7_an_unblock_looks_where_its_entry_places_the_nic(monkeypatch):
    """I7: « I7: block rules of …/web left after unblock: ['nsg-subnet/glorfindel-block-…-web-web-nic-…'] », before
    the fix. web's first block rule turned into an allow, kept at the lift (its address taken by a new VM, web's
    entry lost), web blocked again under the second name, nsg-subnet replaced on the app subnet."""
    first = f"glorfindel-block-192-31-196-7-{_INV1_WEB_MARK}"

    def check(m):
        # The trap set: the first rule turned into an allow, kept; the entry places web on nsg-subnet, off its subnet.
        assert m.fake.nsgs[key(_INV1_SUBNET_NSG)]["rules"][first]["access"] == "Allow"
        assert m.fake.subnets[key(_SUBNET_APP)]["nsg"] != m.fake.nsgs[key(_INV1_SUBNET_NSG)]["id"]

    _night_25_11(monkeypatch, _inv1_net(), [
        ("kept_at_the_lift", WEB1, WEB1, None, "unblock", None, (_INV1_SUBNET_NSG, first), _INV1_WEB_NIC, 0, 20,
         "rg-new", "web", _INV1_NSG_DB0, "Windows", True),
        ("address_reused_under_a_turned_rule", WEB1, WEB1.lower(), (10, "before-crash"), None,
         (_INV1_SUBNET_NSG, "glorfindel-block-192-31-196-7-web-web-nic-b-eac6a0ca6f60403dd58999aa40946459-out"),
         _INV1_WEB_NIC, 0, 20, "rg-new", "api", _INV1_NSG_DB0, "Windows"),
        ("customer_changes_subnet_nsg", _SUBNET_APP, "replaced"),
    ], check=check)          # the teardown unblocks web (I7)


# INV1, its review (Opus 5.5, 02/12): the release takes the other NIC's pair off now, but a release cut off by a 429
# on that pair's delete answered `release_partial`, and its retry — `glorfindel release`, the console's approval,
# a request of the queue — asks `verify_release` first (`release_needed`). It looked, NIC by NIC, only at that NIC's
# rules: « verified », the state cleared, exit 0, db-nic-0's pair left on nsg-subnet. It reads the other NICs' pairs
# on each NSG too now (`_mates_iso_rules`, read only). The world of I3 with the writes allowed, Db--01's state lost,
# the release's 13th call (the delete of db-nic-0's inbound rule) throttled. Red under M9042.
def test_inv1_release_verify_a_partial_release_is_never_verified_with_the_other_nics_pair_left(monkeypatch):
    def check(m):
        left = [n for n in m.fake.nsgs[key(_INV1_SUBNET_NSG)]["rules"] if "db--01-db-nic-0" in n]
        assert left, "the trap: db-nic-0's pair still on nsg-subnet after the partial release"
        assert m._state(DB) is not None, "a partial release keeps the state"
        out = m.connector.verify_release(DB)
        assert out["verified"] is False and any(n in s for n in left for s in out["still_isolated"]), out
        m.release_by_the_cli(data=Script(DB, DB, None))
        left = [n for n in m.fake.nsgs[key(_INV1_SUBNET_NSG)]["rules"] if "db--01-db-nic-0" in n]
        assert not left or m._state(DB) is not None, f"the CLI's release said released, the pair left: {left}"

    _night_25_11(monkeypatch, _inv1_net(), [
        _INV1_ISOLATE_BOTH,
        ("customer_changes_subnet_nsg", _SUBNET_APP, "off"),
        ("lose_state", DB),
        ("release", DB, DB, (13, "before-429")),
    ], check=check)


# ── INV2 (#1466): `reset --from-azure` had INV1's blind spot (I3) ──
# The release takes off, on an NSG it lists for one NIC, the pairs named with another NIC's hash of the VM that this
# NSG no longer governs (INV1, `_mates_iso_rules`). The reset (sweep.py, `sweep_vm_rules`) read each NSG for its own
# NIC only: the world of INV1's I3 — Db--01 and web isolated by rules on nsg-subnet, the NSG taken off the app subnet
# (db-nic-0's) and kept by the data subnet (db-nic-1's), Db--01's state lost —, the reset read nsg-subnet for db-nic-1,
# took off db-nic-1's pair, left db-nic-0's, and said `swept`. The machine's own I3 for the reset read the flows only
# (db-nic-0's pair cuts no one yet: its address on no NIC behind nsg-subnet — U1 comes later); it judges the reset's
# `swept` as the release's `released` now (`_released`: a rule of ours named for a NIC of the VM, left, counts):
# « I3: reset --from-azure said swept, …/Db--01 is not back to its design ». The reset takes those pairs off too now
# (`_mates_swept`), the guard of turned rules asked (I4B). Red under M9711.
def test_inv2_reset_takes_off_a_nics_pair_on_an_nsg_it_read_for_another_nic(monkeypatch):
    def check(m):
        left = [n for n in m.fake.nsgs[key(_INV1_SUBNET_NSG)]["rules"] if n.startswith("glorfindel-iso-db--01-")]
        assert not left, f"the reset left Db--01's pairs on nsg-subnet: {left}"
        assert m._state(DB) is None

    def trap(m):
        # The trap set: db-nic-0's pair on nsg-subnet, off its subnet, which still governs db-nic-1; the state lost.
        pairs = [n for n in m.fake.nsgs[key(_INV1_SUBNET_NSG)]["rules"] if n.startswith("glorfindel-iso-db--01-")]
        assert any("db-nic-0" in n for n in pairs) and any("db-nic-1" in n for n in pairs), pairs
        assert m.fake.subnets[key(_SUBNET_DATA)]["nsg"] and m.fake.subnets[key(_SUBNET_APP)]["nsg"] is None
        assert m._state(DB) is None

    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_inv1_net())
        for rule, *draws in [_INV1_ISOLATE_BOTH, ("customer_changes_subnet_nsg", _SUBNET_APP, "off"),
                             ("lose_state", DB)]:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, (rule, s.values)
            for inv in _NIGHT_INVARIANTS:
                getattr(m, inv)()
        trap(m)
        m.reset_from_azure(data=Script(DB, DB, None))       # I3 judged by the rule itself
        for inv in _NIGHT_INVARIANTS:
            getattr(m, inv)()
        check(m)
    finally:
        m.teardown()


# ── INV3 (#1468): a block vanished from Azure that the reassertion neither put back nor said (L1) ──
# Found by the release gate of the 0.7.3 (#1467, run 46782588280, seed 797519177, 2 000 sequences), replayed alike on
# `main` f0d067b8 and back to v0.7.0: an old defect. Its blob reduced by hand, step by step, each step dropped while L1
# still failed: six steps of the machine's, in the world it drew.
#
# api isolated by quarantine, blocked on its NIC's own NSG (nsg-api-nic), the rules taken off there by an `apply`;
# blocked again (the reassertion in human_only): the block moves to the subnet's NSG (nsg-edge, `moved_from`), one
# merged entry naming the same rule on both NSGs. Its inbound rule on nsg-edge turned into an allow, the pass says the
# block gone — `r` and `r-out` by name: absent on nsg-api-nic, turned on nsg-edge —, the operator acknowledges the
# card. Then nsg-edge's `-out`, intact at the card, turned too: a rule more gone. The card's record named the rules
# gone by name alone (`_situation`): `r-out` was already there, for nsg-api-nic; the NICs open, the same; its
# signature changed but read there both times (`_read_both`, L1G: only a deletion counts). « No worse », in silence
# (`still_said`, reassert_said.py), and in non_disruptive nothing put back. The code was at fault, not the oracle
# (`_ack_holds` asks of each rule the card read intact, on its NSG, that it holds — what Azure applies: an NSG's rules,
# whatever another NSG holds under the same name; no measure needed). The check now says the rules it read gone by
# NSG (`rules_gone`, verify_block.py), the card keeps them (`gone_at`), and a rule more gone on its NSG is worse
# (`_worse`). Red under M9045 (the check says none) and M9046 (`_worse` reads them not).
_INV3_EDGE_NSG = _NSG.format(rg="rg-edge", name="nsg-edge")
_INV3_API_NIC_NSG = _NSG.format(rg="rg-edge", name="nsg-api-nic")
_INV3_TIER = _NSG.format(rg="rg-net", name="nsg-tier")
_INV3_TIER_ID = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-tier"
_INV3_API2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/api"
_INV3_RULE = "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"


def _inv3_net():
    """The world the gate drew: the quarantine on, api's NIC with its own NSG (the legacy one), no subnet NSG on
    the hub, nsg-edge on api's subnet."""
    r = _night_rule
    return {
        "subnet_nsg": None,
        "edge_nsg": [r("allow-https", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
        "tier_rules": [],
        "nics": {"web-nic": {"own": None, "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100)], "policy": False},
                 "db-nic-0": {"own": "tier", "rules": [r("allow-ssh", 100)], "policy": False},
                 "db-nic-1": {"own": "tier", "rules": [r("allow-ssh", 100), r("deny-lateral-in", 130)],
                              "policy": False},
                 "api-nic": {"own": "dedicated", "rules": [r("allow-ssh", 100), r("allow-lateral-out", 100)],
                             "policy": True}},
        "windows": None, "config": {"quarantine": True, "readable": True, "rg": "", "forensic": []},
        "legacy": ("api-nic", True), "data_subnet": None, "data_primary": False, "data_shared": False}


def _inv3_steps(mode: str) -> list:
    return [
        ("a_hold_moved_under_it", API, API, None, "gone", None),
        ("terraform_apply", _INV3_API_NIC_NSG),
        ("kept_at_the_lift", DB, DB, None, "unblock", 22,
         (_INV3_TIER, "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07-out"), _DB_NIC0, 0, 4,
         "rg-app2", "api", _INV3_TIER_ID, "Linux", True),
        ("block_turned_then_reasserted", API, API, None, "vm", 22, (_INV3_EDGE_NSG, _INV3_RULE), "human_only"),
        ("operator_acknowledges", 4),
        ("block_turned_then_reasserted", _INV3_API2, _INV3_API2.lower(), ("nic.get", "always-429"), "subnet",
         (_INV3_EDGE_NSG, f"{_INV3_RULE}-out"), mode),
    ]


@pytest.mark.parametrize("mode", ["non_disruptive", "human_only"])
def test_inv3_a_rule_turned_on_one_nsg_said_gone_on_the_other_by_its_name_is_put_back_or_said(monkeypatch, mode):
    """L1: « L1: the block on …/rg-edge/…/api vanished from Azure; the reassertion neither put it back nor said so »,
    before the fix (non_disruptive: the gate's draw). Put back once outside human_only; in human_only, said anew."""
    from glorfindel import escalations

    def check(m):
        rules = m.fake.nsgs[key(_INV3_EDGE_NSG)]["rules"]
        cards = [e for e in escalations.pending() if e.get("action") == "block_suspicious_ip"
                 and key(e.get("resource_id") or "") == key(API)]
        if mode == "non_disruptive":
            assert rules[_INV3_RULE]["access"] == rules[f"{_INV3_RULE}-out"]["access"] == "Deny", rules
            assert any("put back once" in e["reason"] for e in cards), [e["reason"] for e in cards]
        else:
            # The trap: nsg-edge's `-out`, intact when the card was acknowledged, an allow now.
            assert rules[f"{_INV3_RULE}-out"]["access"] == "Allow"
            assert cards, "the rule turned after the acknowledged card went unsaid"

    _night_25_11(monkeypatch, _inv3_net(), _inv3_steps(mode), check=check)


def test_inv3_the_check_says_each_rule_it_read_gone_by_nsg_the_other_side_of_an_absent_one_too(monkeypatch):
    """`rules_gone` (INV3): none while the block holds; its inbound rule deleted and its `-out` turned into an allow, both
    — the side there beside the absent one included (the review: « absent » answered first, the other side went
    unnoted) —, on that NSG alone. Red under M9045 and M9049."""
    import shutil

    m = _merged_world(monkeypatch, _net(subnet_nsg=[]))
    try:
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        seen = m.connector.verify_block_ip(ATTACKER, WEB2)
        assert seen.get("verified") is True and seen["rules_gone"] == [], seen
        del rules[_WEB2_BLOCK]
        rules[f"{_WEB2_BLOCK}-out"]["access"] = "Allow"
        after = m.connector.verify_block_ip(ATTACKER, WEB2)
        k_in = next(k for k in after["rules_seen"] if k.endswith(_WEB2_BLOCK))
        assert after["rules_gone"] == [k_in, f"{k_in}-out"], after
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


def test_iso5_a_perimeter_deny_narrowed_to_some_source_ports_is_no_longer_ours_for_the_oracle(monkeypatch):
    """ISO5's review (seed 144700772 at 500 sequences, red on the unmutated code): web's perimeter block on the app
    subnet, its inbound deny narrowed to the source ports 0-1023 (`a_deny_narrowed_at_its_source`), the pass in
    human_only. The code, strict, says the attacker no longer blocked on web; the attacker is still cut there — by
    Azure's default deny inbound and the `-out` left whole —, and the oracle's restatement of our perimeter
    (`_behind_our_perimeter`), which never read the source ports, took the narrowed deny for ours, whole: « our
    perimeter block still cuts it off », a true card judged false. It reads them now. Red under M9366."""
    bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
    _run(monkeypatch, _net(subnet_nsg=[]),
         ("a_deny_narrowed_at_its_source", WEB1, WEB1, None, "perimeter", (key(_SUBNET), bare), "0-1023",
          "human_only"))


def _tagged(**kw):
    """`_net` and the customer's allow of `AzureCloud` inbound at 105 on every NSG it builds (`tag_allow`, ISO4b)."""
    return {**_net(**kw), "tag_allow": ("AzureCloud", "Inbound", 105)}


def test_iso4b_a_perimeter_pair_gone_beside_a_block_of_unknown_precedence_is_said(monkeypatch):
    """ISO4b (the machine, 60 sequences): web blocked on its subnet and for itself, behind an allow of `AzureCloud`
    on the subnet's NSG; a mate unblocked, the perimeter pair lifted; the pass in human_only. The check said the
    precedence unknown (`verified` None) and dropped the pair gone beside it (`held_missing`): nothing said, nothing
    put back (L1). Said now: `verified` False, the pair named, the precedence unknown said with it."""
    _run(monkeypatch, _tagged(quarantine=True, subnet_nsg=[]),
         ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, None, None, WEB2, False, WEB1, 22, 0))


def test_iso4b_a_block_of_unknown_precedence_on_a_vm_in_quarantine_is_verified(monkeypatch):
    """ISO4b (the machine): web in quarantine, then blocked behind an allow of `AzureCloud` on its subnet's NSG —
    the block says its precedence unknown; its check says verified, the quarantine cutting the attacker off: true,
    the oracle reads the quarantine intact on every NIC (the fake's rules)."""
    _run(monkeypatch, _tagged(quarantine=True, subnet_nsg=[]),
         ("isolate", WEB1, WEB1, None),
         ("block", WEB1, WEB1, None, 22))


def test_iso4b_a_nic_on_another_subnet_behind_the_same_nsg_is_excused_on_the_same_terms(monkeypatch):
    """ISO4b's CI (round 3, the job « every component alone »): Db--01 with a NIC on the app subnet and one on the data
    subnet, one NSG on both (`data_shared`, RSM3b), the customer's allow of `AzureCloud` inbound at 105 on it; blocked
    for itself, then on its subnet. Its perimeter pair lies on that NSG, which governs db-nic-1 as well: the attacker
    reaches both NICs past the allow by tag, and the block says its precedence unknown — true. The oracle excused only
    the NICs on the perimeter's subnet (`_tag_before_perimeter`), db-nic-1, on the other, judged « said blocked, the
    attacker reaches it »: round 1's global exemption hid it, and on main the block said it bypassed for sure (I3
    skipped). Excused now on the same terms when the pair's NSG is its subnet's; the rule then goes on."""
    bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
    _run(monkeypatch, {**_tagged(subnet_nsg=[], data_subnet=[]), "data_shared": True},
         ("a_way_narrowed_then_turned", DB, DB, 22, False, (key(_SUBNET), bare), "whole", "non_disruptive"))


def test_iso4c_a_nic_off_a_perimeter_of_unknown_precedence_is_said_uncovered(monkeypatch):
    """ISO4c (#1607): Db--01, a NIC on the app subnet and one on the data subnet (its own NSG, nothing of ours there),
    the customer's allow of `AzureCloud` inbound at 105 on every NSG; blocked on its subnet. The check returned its
    precedence unknown before reading db-nic-1, off the perimeter: the block said the VM's NICs unreadable, the
    NIC the attacker reaches never said uncovered — I3 excused it, an unnamed `nics_unread` read as naming every NIC
    off the perimeter. I3 now says uncovered a NIC off it with nothing of ours on its way, the attacker reaching it,
    no fault played (the fake's rules and flows, A0). Red under M9821."""
    _run(monkeypatch, _tagged(subnet_nsg=[], data_subnet=[]),
         ("block_perimeter", DB, DB, None, False))


@pytest.mark.parametrize("full_from", [1, 4])
def test_iso4b_a_block_gone_again_behind_an_allow_by_tag_is_said_again(monkeypatch, full_from):
    """ISO4b's CI (round 4, py3.11, its sequence reduced): api blocked for itself (22) behind the customer's allow of
    `Storage` inbound at 105 on its NIC's NSG; its rules taken off, said in human_only, acknowledged, put back as they
    were — the pass under a full disk (from its 1st write on, or its 4th) —, then taken off again. The check, the rules
    back, read them in place under a precedence unknown (`verified` None, nothing missing): read « not back », the
    episode stayed open, its mark too, and the second disappearance was « already said » — « L1: the block on
    …/rg-edge/…/api vanished from Azure; the reassertion neither put it back nor said so ». Over now, from the reading
    itself. Red under M9697."""
    _run(monkeypatch, {**_net(api_nic={"own": "dedicated"}), "tag_allow": ("Storage", "Inbound", 105)},
         ("said_then_back_after_a_full_disk", "gone", API, API, None, False, 22, (full_from, "from-full")))


# ── INV4 (#1594): I7 in the teardown, met by ISO4b's review (seed 47415138, 200 sequences; on `origin/main` 26f76f8b
# too), an oracle's. Shrunk to four steps: Db--01 isolated, its state and our tags lost, isolated again, db-nic-0 left
# bare by someone, isolated again under a 429, released (`bare_with_an_unknown_original`); its state lost; Db--01 taken
# up again (`taken_up_by_its_lowercase_id`): db-nic-0, bare, goes into our quarantine of rg-app1 with « none » for its
# original — all Glorfindel can know; the configuration then names rg-sec, the quarantine off there. The teardown's
# release brings db-nic-0 back bare, by that « none » on the NSG it carries (and keeps db-nic-1, its original unknown,
# said). The oracle's operator then wrote db-nic-0's design as our tag on every quarantine NSG of ours — rg-app1's,
# outside the group the configuration names, the only one: a tag the release never follows there (SEC-H), refused as
# another host's or a decoy's and said, by a way out (`az network nic update`) the operator, its one round gone, never
# took. db-nic-0's original is recorded nowhere — the test's journal says so (`_untraceable`) —: the release has no
# part in it, and the operator now puts its NSG back by hand, as before the releases (INV7). The code holds its
# decision; the first release is pinned too (M9667).
_INV4_FOUND = (
    ("bare_with_an_unknown_original", DB, DB, None, _nic("rg-app1", "db-nic-0"), "isolate+release",
     ("nic.get", "always-429")),
    ("lose_state", DB),
    ("taken_up_by_its_lowercase_id", DB, "isolation", "human_only", "human_only", "human_only"),
    ("config_changes", {"quarantine": False, "rg": "rg-sec", "readable": True, "forensic": []}, False),
)
_INV4_Q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")


def _inv4_world(m: IsolationMachine) -> None:
    """The world before the teardown, checked: both NICs in our quarantine of rg-app1, db-nic-0's original
    « none » there; rg-sec configured, no quarantine NSG in it."""
    m.build(_net(quarantine=True, db_nic_0={"own": "dedicated"}))
    for rule, *draws in _INV4_FOUND:
        s = Script(*draws)
        getattr(m, rule)(data=s)
        assert not s.values, (rule, s.values)
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
        m.one_vm_one_state_file()
    nic0, nic1 = m.fake.nics[_nic("rg-app1", "db-nic-0")], m.fake.nics[_nic("rg-app1", "db-nic-1")]
    assert key(nic0["nsg"]) == key(nic1["nsg"]) == key(_INV4_Q), "the world: both NICs in our quarantine of rg-app1"
    assert m.fake.nsgs[key(_INV4_Q)]["tags"].get(m.connector._orig_tag(nic0["id"])) == "none", \
        "the world: « none », db-nic-0 taken bare"
    assert m.config["rg"] == "rg-sec" and not any("/resourcegroups/rg-sec/" in k for k in m.fake.nsgs), \
        "the world: rg-sec configured, no quarantine NSG there"


def test_inv4_a_nic_the_release_gives_back_bare_whose_original_is_lost_gets_its_nsg_from_the_operator(monkeypatch):
    """INV4 (#1594). I7, in the teardown: db-nic-0 given back bare by the release, its NSG put back by the operator
    (its original recorded nowhere); db-nic-1 released by our tag on the NSG it carries. Red on `origin/main`
    1212c81b: « I7: …/Db--01 could not be released: … db-nic-0 : NSG d'origine non suivi ; si c'est bien son NSG, le
    remettre à la main … Le NSG de quarantaine rg-app1/nsg-glorfindel-quarantine-westeurope, hors du groupe rg-sec,
    nomme nsg-db-nic-0 comme son NSG d'origine »."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        _inv4_world(m)
    finally:
        m.teardown()


def test_inv4_the_release_follows_the_none_on_the_quarantine_a_nic_carries_outside_the_configured_group(monkeypatch):
    """INV4 (#1594): the teardown's first release, pinned. db-nic-0 comes back bare — the « none » its state and our
    tag on the NSG it carries record, though rg-app1 is no longer the configured group (SEC-H refuses a tag read for
    a bare NIC elsewhere, never the NSG a NIC carries) —; db-nic-1 stays in quarantine, its original unknown, said
    with the tag to set. Red under M9667."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        _inv4_world(m)
        m.chaos.plan, m.config["readable"] = None, True
        m._write_config()
        out = m.connector.release_isolation(DB)
        nic0, nic1 = m.fake.nics[_nic("rg-app1", "db-nic-0")], m.fake.nics[_nic("rg-app1", "db-nic-1")]
        assert out["status"] == "release_partial", out
        assert nic0["nsg"] is None, f"db-nic-0 not given back bare: {nic0['nsg']} ({out})"
        assert key(nic1["nsg"]) == key(_INV4_Q), "db-nic-1 left quarantine, its original unknown"
        said = " ".join(out["failed"])
        assert said.startswith("db-nic-1:") and "db-nic-0" not in said, out
        assert m.connector._orig_tag(nic1["id"]) in said, said
    finally:
        m.teardown()        # I7: db-nic-0's NSG put back by the operator first (INV7), db-nic-1 by our tag


# ── INV5 (#1667): three counter-examples of the nights, replayed, dated, judged one by one.
_INV5_ASG = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody"
_INV5_QWE = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")


def _inv5_world(subnet_nsg=None, edge_nsg=None, tier_rules=(), config=None, data_primary=False, **nics) -> dict:
    """The nights' worlds, as Hypothesis printed them: every NIC given in full."""
    return {"subnet_nsg": subnet_nsg, "edge_nsg": edge_nsg, "tier_rules": list(tier_rules),
            "nics": {n.replace("_", "-"): v for n, v in nics.items()}, "windows": None,
            "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True, **(config or {})},
            "legacy": None, "data_subnet": None, "data_primary": data_primary, "data_shared": False}


# I5, the night of 05/12 (run 47480165894, ef7fdf4a, the control set's shard 1/2; 9 steps, reduced to 6), an oracle's.
# api in probation (released by the CLI, its mode non_disruptive), its ports rule taken off nsg-api-nic by a `terraform
# apply`, then a pass: LEV4 (§7.3) puts that rule back, once, by design (L5) — out of human_only; in it, an alert only.
# The oracle's « no state » branch of I5 (api has no isolation state) read every flow the pass closed as a cut: « I5:
# the reassertion (no state) cut off … 22 from the Internet ». It now excuses the probation's closure for a VM in
# probation, and only it (`_probation_port`): any other flow the pass closes still fails I5. Red since LEV4 (e7020319,
# 04/12, first tag v0.7.6), green on e7020319~1 and on v0.7.5.
_INV5_QNE = _NSG.format(rg="rg-edge", name="nsg-glorfindel-quarantine-northeurope")
_INV5_API_NSG = _NSG.format(rg="rg-edge", name="nsg-api-nic")


def _inv5_i5_world() -> dict:
    lat, deny = _night_rule("allow-lateral-out", 100), _night_rule("deny-lateral-in", 130)
    return {**_inv5_world(config={"quarantine": True},
                          web_nic={"own": None, "rules": [], "policy": False},
                          db_nic_0={"own": "dedicated", "rules": [lat], "policy": False},
                          db_nic_1={"own": "dedicated", "rules": [lat, deny], "policy": False},
                          api_nic={"own": "dedicated", "rules": [lat, deny], "policy": False}),
            "data_subnet": [_night_rule("allow-https", 100), deny], "tag_allow": ("AzureCloud", "Inbound", 105)}


def _inv5_i5_steps(mode: str) -> tuple:
    return (
        ("turned_perimeter_left_out", WEB1, WEB1, (1, "before-429")),
        ("quarantine_altered_then_reasserted", API, API, None, False, False, "protocol",
         (_INV5_QNE, "glorfindel-quarantine-deny-in"), "human_only", "no"),
        ("block_then_isolate", WEB1, WEB1, None, 22, None, False, False),
        ("release_by_the_cli", API, API, None),
        ("terraform_apply", _INV5_API_NSG),
        ("a_deny_made_a_group", WEB1, WEB1, None, "isolate", (_INV5_QWE, "glorfindel-quarantine-deny-out"), "source",
         _INV5_ASG, mode),
    )


def _inv5_probation_rules(m) -> set:
    return {n for n in m.fake.nsgs[key(_INV5_API_NSG)]["rules"] if n.startswith("glorfindel-probation-")}


@pytest.mark.parametrize("mode", ["non_disruptive", "human_only"])
def test_inv5_a_probations_ports_rule_put_back_by_the_pass_is_its_closure_alone(monkeypatch, mode):
    """INV5 (#1667), I5. The pass puts api's probation ports rule back on nsg-api-nic, once, out of human_only (LEV4,
    §7.3); in human_only, nothing put back (an alert). Red on `origin/main` 70eb43a0 in non_disruptive: « I5: the
    reassertion (no state) cut off … ». Red under M9878."""
    def check(m):
        assert m._state(API) is None and key(API) in m.probation_lifts, "the world: api in probation, no state"
        assert bool(_inv5_probation_rules(m)) == (mode != "human_only"), (mode, _inv5_probation_rules(m))

    _night_25_11(monkeypatch, _inv5_i5_world(), _inv5_i5_steps(mode), check=check)


def test_inv5_a_pass_that_closes_more_than_the_probations_ports_still_fails_i5(monkeypatch):
    """INV5 (#1667): the excuse is the probation's closure, never more. A pass that puts the ports rule back wider —
    every port, every protocol, from anywhere — cuts api off beyond its probation: I5 still says it. Red under M9879."""
    import sys
    from types import SimpleNamespace

    from glorfindel import probation

    real = probation.place_ports

    def wider(connector, rid, **kw):
        why = real(connector, rid, **kw)
        if sys._getframe(1).f_globals.get("__name__") == "glorfindel.reassert_probation":
            rules = connector._network.security_rules
            for k, g in rules.az.nsgs.items():
                for name, r in list(g["rules"].items()):
                    if name.startswith("glorfindel-probation-"):
                        rec = {**r, "source_address_prefix": "*", "source_address_prefixes": [], "protocol": "*",
                               "destination_port_range": "*", "destination_port_ranges": []}
                        rg, nsg = k.split("/resourcegroups/")[1].split("/")[0], k.rsplit("/", 1)[1]
                        rules.begin_create_or_update(rg, nsg, name, SimpleNamespace(**rec)).result()
        return why

    monkeypatch.setattr(probation, "place_ports", wider)
    with pytest.raises(AssertionError) as failed:
        _night_25_11(monkeypatch, _inv5_i5_world(), _inv5_i5_steps("non_disruptive"))
    said, exc = [], failed.value          # the teardown's verdict, raised over the step's (its context)
    while exc is not None:
        said.append(str(exc))
        exc = exc.__context__
    assert any("I5: the reassertion (no state) cut off" in s for s in said), said


# I7, the night of 04/12 (run 47327273291, d4c2ad7e, shard 2/14; 11 steps, reduced to 3), an oracle's. web's isolation
# deny on nsg-tier made a group (asg-nobody, ISO5's `a_deny_made_a_group`): no address left on its side. The code reads
# whom a group takes in nowhere, so such a deny may cut off every NIC its NSG governs (`_cuts_all`); it keeps it, said,
# while one of our rules turned into an allow — Db--01's block rule aimed at 10.0.0.5, an address another VM holds —
# waits behind it (« la remettre en refus, ou la retirer »). The oracle read only addresses: it saw nothing behind that
# deny, gave the operator no step, and the teardown's release failed I7. It now reads a group's deny as the code does
# (`_cutting_others`, `_behind_turned`), its own VM's NICs excepted. Red since ISO5 (c98bfa77, 03/12, first tag v0.7.5):
# `a_deny_made_a_group` does not exist before it.
_INV5_TIER = _NSG.format(rg="rg-net", name="nsg-tier")
_INV5_GROUP = ("a_deny_made_a_group", WEB1, WEB1, None, "isolate",
               (_INV5_TIER, "glorfindel-iso-web-web-nic-eac6a0ca6f60403dd58999aa40946459-out"), "source", _INV5_ASG,
               "non_disruptive")
_INV5_I7_FOUND = (
    ("block", DB, DB.lower(), None, None),
    ("an_earlier_version_isolates_or_blocks", WEB2, WEB2.lower(), None, "block", None),
    ("customer_deletes_nsg", _INV5_API_NSG),
    ("release_by_the_cli", WEB1, WEB1, None),
    _INV5_GROUP, _INV5_GROUP, _INV5_GROUP, _INV5_GROUP,
    ("an_earlier_version_isolates_or_blocks", WEB2, WEB2, None, "block", 22),
    ("turned_then_address_reused", DB, DB, None, 22, "both", 22,
     (_INV5_TIER, "glorfindel-block-192-31-196-7-web-web-nic-80ab3c-out"), "non_disruptive", False, 22, False,
     "rg-app1", "web", False, "non_disruptive"),
    _INV5_GROUP,
)


def _inv5_i7_world() -> dict:
    lat, deny = _night_rule("allow-lateral-out", 100), _night_rule("deny-lateral-in", 130)
    return _inv5_world(config={"quarantine": True, "rg": "rg-sec"},
                       web_nic={"own": "tier", "rules": [deny], "policy": True},
                       db_nic_0={"own": None, "rules": [lat], "policy": False},
                       db_nic_1={"own": None, "rules": [lat], "policy": False},
                       api_nic={"own": "dedicated", "rules": [_night_rule("allow-ssh", 100), lat, deny],
                                "policy": False})


def _inv5_i7_check(m):
    """The world before the teardown: web's isolation deny on nsg-tier with no address on its side, and one of our
    rules turned into an allow behind it, for another VM's NIC."""
    iso = m.fake.nsgs[key(_INV5_TIER)]["rules"][_INV5_GROUP[5][1]]
    assert not iso.get("source_address_prefix") and not iso.get("source_address_prefixes"), iso
    assert m.tampered, "the world: one of our rules turned into an allow"


@pytest.mark.parametrize("steps", [_INV5_I7_FOUND[-3:], _INV5_I7_FOUND], ids=["shrunk", "found"])
def test_inv5_a_turned_rule_behind_an_isolation_deny_made_a_group_is_the_operators_step(monkeypatch, steps):
    """INV5 (#1667), I7 in the teardown: the turned rule behind web's group deny put back by the operator, as the card
    says; the release then goes through. Red on `origin/main` 70eb43a0: « I7: … could not be released ». Red under
    M9880."""
    _night_25_11(monkeypatch, _inv5_i7_world(), steps, check=_inv5_i7_check)


# L1, the night of 04/12 (run 47327273291, d4c2ad7e, shard 4/14; 20 steps, reduced to 8), the code's. web of rg-app1 in
# our quarantine (its original NSG nsg-web-nic), the configuration unreadable: whether the quarantine cuts the attacker
# off is unknown. Blocked for itself on nsg-subnet (a placement that governs its NIC, its precedence unknown there) and
# on nsg-web-nic (off the NIC: the NSG the release puts back). Its `-out` on nsg-web-nic narrowed to the source ports
# 0-1023: the check read the rules off the NIC behind an unknown quarantine only when no placement governed the NIC
# (L1Nd, #795, « read all the same »), so the narrowing went unsaid — « L1: … still says nothing ». Read now in every
# case: said missing while the attacker's way is unknown, said gone beside a NIC proven blocked (`held_missing`). The
# code's defect dates from L1Nd (16/11); the sequence needs ISO5's `a_deny_narrowed_at_its_source` (c98bfa77, first
# tag v0.7.5).
_INV5_WEB1_NSG = _NSG.format(rg="rg-app1", name="nsg-web-nic")
_INV5_W1_OUT = "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459-out"
_INV5_EDGE = _NSG.format(rg="rg-edge", name="nsg-edge")
_INV5_C1 = {"quarantine": True, "rg": "", "forensic": [], "readable": True}
_INV5_N = "a_deny_narrowed_at_its_source"
_INV5_DB0 = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/db-nic-0"
_INV5_Q_OUT = "glorfindel-quarantine-deny-out"
_INV5_L1_FOUND = (
    (_INV5_N, WEB1, WEB1, None, "block", 22, (_INV5_WEB1_NSG, _INV5_W1_OUT), "1024-65535", "non_disruptive"),
    ("config_changes", _INV5_C1, True),
    ("redeploy_nic", _INV5_DB0),
    (_INV5_N, WEB1, WEB1, None, "isolate", (_INV5_QWE, _INV5_Q_OUT), "1024-65535", "non_disruptive"),
    ("redeploy_nic", _INV5_DB0),
    (_INV5_N, API, API, (1, "before-429"), "perimeter", (_INV5_EDGE, "glorfindel-block-192-31-196-7-out"),
     "1024-65535", "non_disruptive"),
    ("taken_up_by_its_lowercase_id", DB, "isolation", "human_only", "human_only", "human_only"),
    ("redeploy_nic", _INV5_DB0),
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, None, 22, WEB2, False, WEB1, 22, "human_only"),
    ("config_changes", _INV5_C1, True),
    ("run_commands_end", False),
    ("taken_up_by_its_lowercase_id", DB, "block", 22, "non_disruptive", DB, 22, "human_only", "human_only"),
    (_INV5_N, WEB1, WEB1, (1, "before-429"), "isolate", (_INV5_QWE, _INV5_Q_OUT), "1024-65535", "non_disruptive"),
    (_INV5_N, WEB1, WEB1, None, "isolate", (_INV5_QWE, _INV5_Q_OUT), "1024-65535", "non_disruptive"),
    (_INV5_N, WEB2, WEB2, None, "block", 22,
     (_NSG.format(rg="rg-app2", name="nsg-web-nic"),
      "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29-out"), "1024-65535",
     "non_disruptive"),
    ("run_commands_end", False),
    ("config_changes", {"readable": True, "forensic": [], "quarantine": False, "rg": "rg-sec"}, False),
    (_INV5_N, DB, DB, None, "block", 22, (_INV5_EDGE, "glorfindel-block-192-31-196-7"), "0-1023", "non_disruptive"),
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, None, None, WEB2, False, WEB1, None, "human_only"),
    (_INV5_N, WEB1, WEB1, ("vm.get", "always-429"), "block", 22, (_INV5_WEB1_NSG, _INV5_W1_OUT), "0-1023",
     "non_disruptive"),
)
_INV5_L1_SHRUNK = tuple(_INV5_L1_FOUND[i] for i in (0, 1, 3, 5, 8, 16, 18, 19))


def _inv5_l1_world() -> dict:
    lat, deny, https = (_night_rule("allow-lateral-out", 100), _night_rule("deny-lateral-in", 130),
                        _night_rule("allow-https", 100))
    return _inv5_world(subnet_nsg=[lat], edge_nsg=[_night_rule("allow-ssh", 100), lat, deny], tier_rules=[deny],
                       data_primary=True,
                       web_nic={"own": "dedicated", "rules": [https, deny], "policy": False},
                       db_nic_0={"own": None, "rules": [deny], "policy": True},
                       db_nic_1={"own": None, "rules": [https, lat, deny], "policy": False},
                       api_nic={"own": None, "rules": [lat, deny], "policy": False})


@pytest.mark.parametrize("steps", [_INV5_L1_SHRUNK, _INV5_L1_FOUND], ids=["shrunk", "found"])
def test_inv5_a_block_narrowed_off_a_nic_behind_an_unknown_quarantine_is_said(monkeypatch, steps):
    """INV5 (#1667), L1: web's `-out` on nsg-web-nic narrowed to the source ports 0-1023, web in our quarantine, the
    configuration unreadable, a placement on nsg-subnet too: said. Red on `origin/main` 70eb43a0: « L1: … still says
    nothing ». Red under M9883."""
    _night_25_11(monkeypatch, _inv5_l1_world(), steps)


@pytest.mark.parametrize("lateral", [True, False], ids=["precedence-unknown", "nic-blocked"])
def test_inv5_the_check_reads_the_rules_off_a_nic_behind_an_unknown_quarantine_beside_a_governing_one(monkeypatch,
                                                                                                       lateral):
    """INV5 (#1667), at the connector: the world of the shrunk sequence before its last step. The `-out` on nsg-web-nic,
    off the NIC, narrowed: in `rules_gone`, and in `missing_rules` while the attacker's way is unknown (the customer's
    `allow-lateral-out` before our pair on nsg-subnet), in `held_missing` once web-nic is proven blocked there (that
    allow taken off). Whole, it is said nowhere. Red under M9883 and M9887."""
    import shutil
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_inv5_l1_world())
        for rule, *draws in _INV5_L1_SHRUNK[:-1]:
            getattr(m, rule)(data=Script(*draws))
        m.chaos.plan = None
        web_nic = m.fake.nics[_nic("rg-app1", "web-nic")]
        assert key(web_nic["nsg"]) == key(_INV5_QWE) and m.config["readable"] is False, "the world"
        if not lateral:
            m.fake.nsgs[key(_SUBNET)]["rules"].pop("allow-lateral-out")
        whole = m.connector.verify_block_ip(ATTACKER, WEB1)
        assert _INV5_W1_OUT not in whole.get("missing_rules", []) + whole.get("held_missing", []), whole
        m.fake.nsgs[key(_INV5_WEB1_NSG)]["rules"][_INV5_W1_OUT]["source_port_range"] = "0-1023"
        seen = m.connector.verify_block_ip(ATTACKER, WEB1)
        assert any(g.endswith(f"/nsg-web-nic/{_INV5_W1_OUT}") for g in seen["rules_gone"]), seen
        if lateral:
            assert seen["verified"] is False and _INV5_W1_OUT in seen["missing_rules"], seen
            assert seen["nics_unknown"] == ["web-nic"] and seen["open_nics"] == [], seen
        else:
            assert seen["verified"] is True and seen["blocked_nics"] == ["web-nic"], seen
            assert _INV5_W1_OUT in seen["held_missing"] and not seen.get("missing_rules"), seen
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── INV5b (#1676): behind a quarantine whose verdict is unknown, a pair gone or bypassed on an NSG that governs the
# NIC never says the NIC open. web of rg-app1 in our quarantine, the configuration unreadable, its block on nsg-subnet
# (which governs web-nic) taken off or passed by an allow: the check said web-nic in `open_nics` (« the IP is no longer
# blocked on web-nic ») while the quarantine may cut the IP off. An old path (the condition `not ps`, L26, adf4e152,
# 12/10, never covered it), found by INV5's review (r1, finding 1). Unknown now (`nics_unknown`, « quarantaine
# illisible »), as L26/L1Nd say it where no placement governs the NIC; the rules gone still named (`missing_rules`),
# the bypass still said (`shadowed_by`): nothing more open, nothing more mute. The quarantine read and letting the
# attacker's address in (its forensic access), the NIC open is said as before.
@pytest.mark.parametrize("how", ["gone", "bypassed", "quarantine-read"])
def test_inv5b_a_pair_gone_or_bypassed_on_a_governing_nsg_behind_an_unknown_quarantine_never_says_the_nic_open(
        monkeypatch, how):
    """INV5b (#1676), at the connector: the world of INV5's shrunk sequence before its last step. Red on `origin/main`
    782df276 (« open_nics: ['web-nic'] »); red under M9026."""
    import shutil
    from glorfindel.reassert_said import _block_drift
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_inv5_l1_world())
        for rule, *draws in _INV5_L1_SHRUNK[:-1]:
            getattr(m, rule)(data=Script(*draws))
        m.chaos.plan = None
        assert m.config["readable"] is False, "the world"
        subnet = m.fake.nsgs[key(_SUBNET)]["rules"]
        ours = sorted(n for n in subnet if n.startswith("glorfindel-block-") and "-web-web-nic-" in n)
        assert len(ours) == 2, subnet
        if how == "bypassed":
            subnet["allow-attacker"] = dict(subnet[ours[0]], name="allow-attacker",
                                            priority=subnet[ours[0]]["priority"] - 1, access="Allow")
        else:
            for n in ours:
                subnet.pop(n)
        if how == "quarantine-read":      # read, and the attacker's address its forensic access: it cuts nothing
            m.config = {**m.config, "forensic": [ATTACKER], "readable": True}
            m._write_config()
        seen = m.connector.verify_block_ip(ATTACKER, WEB1)
        assert seen["verified"] is False, seen
        if how == "quarantine-read":
            assert seen["open_nics"] == ["web-nic"] and "nics_unknown" not in seen, seen
            return
        assert seen["open_nics"] == [] and seen["nics_unknown"] == ["web-nic"], seen
        assert seen["nics_unknown_why"] == {"web-nic": "quarantaine illisible"}, seen
        card = _block_drift(ATTACKER, "web", seen)
        assert "no longer blocked" not in card and "is not known on web-nic" in card, card
        if how == "gone":
            assert set(ours) <= set(seen["missing_rules"]), seen
            assert all(f"rg-net/nsg-subnet/{n}" in seen["rules_gone"] for n in ours), seen
            assert all(n in card for n in ours), card
        else:
            assert [b["rule"] for b in seen["shadowed_by"]] == ["allow-attacker"], seen
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── INV6 (#1672): the two U1 INV5's shrinking met (its I5), red on `origin/main` bf6d6297 and on INV5's head
# 8c882610; green on v0.7.5 and on e7020319~1, red from e7020319 on — LEV4 (#1583, the probation's ports rule),
# first tag v0.7.6. Both oracles', both on the probation's rule: api lifted by the CLI goes into probation, its
# ports rule (deny inbound TCP 22, 3389, 5985, 5986 from the Internet) aimed at api-nic's address, 10.1.0.4, on
# nsg-api-nic, its own NSG. Then batch, a new VM, takes 10.1.0.4 under nsg-api-nic — the NSG its predecessor had.
#
# - U1a, api alive, its NIC moved to 10.1.0.20: the rule stays, `displaced`, said once, never moved (LEV4 r2) —
#   until its end. The machine never ended a probation; its teardown wanted batch back to its whole design while
#   api's probation still held the old address: it ends each live VM's probation now, as its clock does (§6.4) or,
#   suspended (the clock never ends one), the operator's gesture (`glorfindel probation end`), and judges every VM
#   strictly after (`_probations_end`). The code's end takes the rule off by name (M9025). Its `ended` is not
#   believed alone (INV6 r1): no probation rule may stay named for the VM's NICs — where nobody took the old
#   address, no flow would tell (the third sequence).
# - U1b, api deleted: its probation's rule is an orphan (§7.3) — the sweep takes it off, alone, in non_disruptive.
#   The oracle knew only `glorfindel-iso-` and `glorfindel-block-`: it read the rule's removal as the sweep opening
#   more than orphans closed. It knows `glorfindel-probation-` now (`_OUR_DENIES`), and so does
#   `orphans_are_reported`: a sweep that forgot the probation's prefix leaves batch cut off, unsaid (M9024).
_INV6_EDGE_NSG = _NEW_VM_ON.format(rg="rg-edge", nic="api-nic")
_INV6_LIFT = (
    ("isolate", API, API, None),
    ("release_by_the_cli", API, API, None),
)
_INV6_BATCH = ("create_vm", "northeurope", "rg-app1", "batch", _INV6_EDGE_NSG, "Linux")
_INV6_BATCH_VM = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/batch"


def _inv6_world(m: IsolationMachine, *steps) -> None:
    """api lifted by the CLI, into probation; then the steps — each checked as the machine checks them, U1's
    reporting too. The customer's allow of `AzureCloud` inbound at 105 (the sequences'): the Internet reaches
    api's administration ports, its probation places its rule. Checked: that rule on nsg-api-nic, aimed at
    10.1.0.4; batch there after, when the steps create it."""
    m.build({**_net(api_nic={"own": "dedicated"}), "tag_allow": ("AzureCloud", "Inbound", 105)})
    for rule, *draws in _INV6_LIFT + steps:
        s = Script(*draws)
        getattr(m, rule)(data=s)
        assert not s.values, (rule, s.values)
        m.never_more_open_than_designed()
        m.customer_configuration_untouched()
        m.one_vm_one_state_file()
        m.orphans_are_reported()
        if rule == "release_by_the_cli":
            ours = [r for n, r in m.fake.nsgs[key(_INV6_EDGE_NSG)]["rules"].items()
                    if n.startswith("glorfindel-probation-")]
            assert ours and all(r["access"].lower() == "deny" and "10.1.0.4" in [r.get("destination_address_prefix")]
                                + list(r.get("destination_address_prefixes") or []) for r in ours), \
                f"the world: api's ports rule on nsg-api-nic, at 10.1.0.4: {ours}"
    if any(step[0] == "create_vm" for step in steps):
        batch = [n for n in m.fake.nics.values() if "/networkinterfaces/batch-nic-" in n["id"].lower()]
        assert len(batch) == 1 and batch[0]["ips"] == ["10.1.0.4"] and key(batch[0]["nsg"]) == key(_INV6_EDGE_NSG), \
            f"the world: batch at 10.1.0.4 under nsg-api-nic: {batch}"


def test_inv6_a_probation_whose_nic_moved_ends_and_frees_the_vm_that_took_its_address(monkeypatch):
    """INV6 (#1672), U1a. api in probation, its NIC moved to 10.1.0.20; the reassertion says the rule
    displaced; batch takes 10.1.0.4 under nsg-api-nic. Red on `origin/main` bf6d6297, in the teardown: « U1:
    …/rg-app1/…/batch still cut off by a deleted VM's rule after the orphan sweep » — api's probation still
    held, by design. The teardown ends it (§6.4): the rule goes, by name, and batch and api are both back to
    their whole design. Red under M9025 (the end leaves a rule said displaced)."""
    from glorfindel import probation
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        _inv6_world(m, ("customer_changes_ip", _nic("rg-edge", "api-nic"), 0, 20),
                    ("reassert", "non_disruptive", None),
                    _INV6_BATCH)
        assert ((probation.load(API) or {}).get("ports_rule") or {}).get("displaced_at"), \
            f"the world: api's ports rule said displaced: {probation.load(API)}"
    finally:
        m.teardown()


def test_inv6_the_sweep_takes_off_a_deleted_vms_probation_rule_and_says_it(monkeypatch):
    """INV6 (#1672), U1b. api in probation, deleted; batch takes 10.1.0.4 under nsg-api-nic, cut off on its
    administration ports from the Internet by api's ports rule — an orphan (§7.3), reported. Red on
    `origin/main` bf6d6297: « U1: the orphan sweep opened more of …/rg-app1/…/batch than orphans closed » — the
    oracle didn't know the probation's prefix. The sweep, in non_disruptive, takes it off, alone. Red under
    M9024 (the sweep's prefixes without the probation's)."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        _inv6_world(m, ("delete_vm", API), _INV6_BATCH)
        rules = m.fake.nsgs[key(_INV6_EDGE_NSG)]["rules"]
        assert any(n.startswith("glorfindel-probation-") for n in rules), "the world: api's ports rule left there"
        s = Script(None, "non_disruptive")
        m.orphan_sweep(data=s)
        assert not s.values, s.values
        assert not any(n.startswith("glorfindel-probation-") for n in rules), "the sweep left api's ports rule"
        assert m._released(_INV6_BATCH_VM), "batch not back to its design after the sweep"
    finally:
        m.teardown()


def test_inv6_a_probation_whose_nic_moved_ends_with_its_rule_off_though_nobody_took_its_address(monkeypatch):
    """INV6 r1 (#1672). api in probation, its NIC moved to 10.1.0.20; the reassertion says the rule displaced;
    nobody takes 10.1.0.4. The rule cuts nothing today — no flow says it stayed —, and its VM alive, it is no
    orphan: left by the end, it would stand for good, ready to cut the address's next holder. The teardown
    ends api's probation and requires no rule of the probation's prefix named for api's NIC left on any NSG
    (`_probations_end`, by the name, not by the code's `ended`). Red under M9025 (the end leaves a rule said
    displaced), and under an end that takes nothing off."""
    from glorfindel import probation
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        _inv6_world(m, ("customer_changes_ip", _nic("rg-edge", "api-nic"), 0, 20),
                    ("reassert", "non_disruptive", None))
        assert ((probation.load(API) or {}).get("ports_rule") or {}).get("displaced_at"), \
            f"the world: api's ports rule said displaced: {probation.load(API)}"
        assert not any(n["ips"] == ["10.1.0.4"] for n in m.fake.nics.values()), \
            "the world: nobody at 10.1.0.4"
        assert any(n.startswith("glorfindel-probation-") for n in m.fake.nsgs[key(_INV6_EDGE_NSG)]["rules"]), \
            "the world: api's ports rule left on nsg-api-nic, at its old address"
    finally:
        m.teardown()



def test_inv6b_the_card_of_a_probation_whose_nic_moved_names_the_old_address_and_the_vm_that_takes_it(monkeypatch):
    """INV6b (#1828), on INV6's U1a. api in probation, its NIC moved to 10.1.0.20: the reassertion's card names
    the address the rule stayed on, 10.1.0.4, and nobody read holding it; its line no longer says « closed ».
    batch takes 10.1.0.4 under nsg-api-nic: the next pass says it, once, on a card that replaces the first —
    batch cut by the rule until the probation ends. Nothing written on the cloud by either pass."""
    from glorfindel import escalations, probation
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        _inv6_world(m, ("customer_changes_ip", _nic("rg-edge", "api-nic"), 0, 20))
        writes = len(m.fake.journal)
        _inv6_world_step(m, ("reassert", "non_disruptive", None))
        assert len(m.fake.journal) == writes, m.fake.journal[writes:]
        cards = [e for e in escalations.pending() if e["signal_id"].startswith("reassert-probation-api-")]
        assert len(cards) == 1 and "api-nic left 10.1.0.4" in cards[0]["reason"] \
            and "No VM is read holding 10.1.0.4" in cards[0]["reason"], cards
        said = probation.ports_said(probation.load(API))
        assert "admin ports closed" not in said and "the rule stayed on the old address 10.1.0.4" in said, said
        for step in (_INV6_BATCH, ("reassert", "non_disruptive", None)):
            _inv6_world_step(m, step)
        cards = [e for e in escalations.pending() if e["signal_id"].startswith("reassert-probation-api-")]
        assert len(cards) == 1 and "10.1.0.4 is now held by batch" in cards[0]["reason"], cards
        assert "held by batch" in probation.ports_said(probation.load(API))
        writes = len(m.fake.journal)
        _inv6_world_step(m, ("reassert", "non_disruptive", None))
        assert len(m.fake.journal) == writes and len(
            [e for e in escalations.pending() if e["signal_id"].startswith("reassert-probation-api-")]) == 1
    finally:
        m.teardown()


def _inv6_world_step(m: IsolationMachine, step) -> None:
    """One more step on INV6's world, checked as `_inv6_world` checks its own."""
    rule, *draws = step
    s = Script(*draws)
    getattr(m, rule)(data=s)
    assert not s.values, (rule, s.values)
    m.never_more_open_than_designed()
    m.customer_configuration_untouched()
    m.one_vm_one_state_file()
    m.orphans_are_reported()

# ── ISO25 (#1730): I7 at the night's deep pass of 05/12 (run 47517442484, scheduled on ce62ecd6), 416 lines shrunk
# by hand to four steps; green on v0.7.5, red from LEV4 e7020319 on — an oracle's. api, bare behind nsg-edge (its
# subnet's NSG), isolated in our quarantine then lifted by the CLI: into probation, its ports rule on nsg-edge aimed
# at api-nic's address, 10.1.0.4. Someone turns that rule into an allow. Then api blocked (its pair on nsg-edge, at
# 10.1.0.4), the outbound one turned too; api-nic moves to 10.1.0.5, a new VM rg-app2/api takes 10.1.0.4 on the
# same subnet; the unblock. Our inbound deny now stands in front of our probation rule turned into an allow for
# rg-app2/api: since LEV4 the code reads the probation's prefix among our turned rules (`_TURNED_NAMES`, « said,
# never fixed ») and keeps that deny, said « gardée » with the probation rule named and the gesture — prudent by
# design, as for an isolation's or a block's turned rule (I5Q: whether a probe gets through is not evaluated). The
# oracle knew the isolation's and the block's prefixes alone (`_behind_turned`, `_older_held`): it found no reason
# for the deny, and the teardown's I7 read it « kept that no other VM's flows hang on ». It knows the probation's
# now (`_OUR_TURNED`, restated, A0): the teardown's operator puts the turned rules back as they were (the
# oracle's generic gesture, `_operator_puts_turned_back`; the card itself says to take the probation rule off by
# hand), and the unblock goes.
_ISO25_EDGE = "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/networksecuritygroups/nsg-edge"
_ISO25_MARK = "api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
_ISO25_PROBATION = f"glorfindel-probation-{_ISO25_MARK}"
_ISO25_BLOCK = f"glorfindel-block-192-31-196-7-{_ISO25_MARK}"
_ISO25_FOUND = (
    ("isolate", API, API, None),
    ("release_by_the_cli", API, API, None),
    ("tamper_with_our_rule", "access", (_ISO25_EDGE, _ISO25_PROBATION)),
    # blocked on 22, its outbound deny turned, api-nic from 10.1.0.4 to 10.1.0.5, rg-app2/api at 10.1.0.4 on the
    # edge subnet (no NSG of its own), the state kept, then the unblock
    ("kept_at_the_lift", API, API, None, "unblock", 22, (_ISO25_EDGE, f"{_ISO25_BLOCK}-out"),
     _nic("rg-edge", "api-nic"), 0, 4, "rg-app2", "api", None, "Linux", False),
)


def test_a_deny_in_front_of_a_turned_probation_rule_is_kept_said_then_lifted(monkeypatch):
    """ISO25 (#1730). Before the teardown, the world (the test's own): our probation rule on nsg-edge an allow,
    aimed at 10.1.0.4, which rg-app2/api holds behind nsg-edge; our inbound deny of the attacker there, aimed at
    10.1.0.4 too. The unblock keeps it — `unblock_partial`, never `unblocked` —, said « gardée » with the probation
    rule named and told to be taken off by hand, never put back as a deny (that would close rg-app2/api's
    administration ports); its outbound one, turned and aimed at rg-app2/api's address, kept and said too
    (I4B). Then the teardown: the operator puts the turned rules back as they were (the oracle's generic
    gesture, never the card's), the unblock goes, api's probation ends — I7 whole. Red on `origin/main` be7de01e, in the teardown: « I7: the teardown's
    unblock of …/rg-edge/…/api said unblock_partial, rules kept that no other VM's flows hang on:
    ['nsg-edge/glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e'] ». Red under M426 (the
    probation's prefix out of the code's turned rules: the deny taken off, unsaid), M427 (the card says to put
    the probation rule back as a deny) and M428 (the card no longer names the turned rule)."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build({**_net(quarantine=True), "edge_nsg": [_rule("allow-ssh", 101, _TEMPLATES["allow-ssh"])],
                 "data_primary": True})
        for rule, *draws in _ISO25_FOUND:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
            m.orphans_are_reported()
        rules = m.fake.nsgs[key(_ISO25_EDGE)]["rules"]

        def aims(r) -> list:
            return [r.get("destination_address_prefix")] + list(r.get("destination_address_prefixes") or [])
        assert rules[_ISO25_PROBATION]["access"] == "Allow" and "10.1.0.4" in aims(rules[_ISO25_PROBATION]), \
            f"the world: api's ports rule turned into an allow, at 10.1.0.4: {rules.get(_ISO25_PROBATION)}"
        taker = m.fake.nics[_nic("rg-app2", "api-nic-4")]
        assert taker["ips"] == ["10.1.0.4"] and taker["nsg"] is None and key(taker["subnet"]).endswith("/subnets/edge"), \
            f"the world: rg-app2/api at 10.1.0.4 behind nsg-edge alone: {taker}"
        assert m.fake.nics[_nic("rg-edge", "api-nic")]["ips"] == ["10.1.0.5"], "the world: api-nic at 10.1.0.5"
        assert rules[_ISO25_BLOCK]["access"] == "Deny" and "10.1.0.4" in aims(rules[_ISO25_BLOCK]), \
            f"the world: our inbound deny of the attacker at 10.1.0.4: {rules.get(_ISO25_BLOCK)}"
        out = m.connector.unblock_ip(ATTACKER, API)
        assert out["status"] == "unblock_partial", out
        assert _ISO25_BLOCK in rules, "the unblock took off the deny our turned probation rule waits behind"
        said = [f for f in out["failed"] if _ISO25_BLOCK in f and "gardée" in f]
        assert said and _ISO25_PROBATION in said[0], f"kept, never said with the probation rule named: {out}"
        assert "la retirer à la main" in said[0] and "remettre en refus" not in said[0], said[0]
        # its outbound one, turned into an allow at 10.1.0.4 (rg-app2/api's address now), kept and said too (I4B)
        assert f"{_ISO25_BLOCK}-out" in rules and any(f"{_ISO25_BLOCK}-out gardée" in f for f in out["failed"]), out
    finally:
        m.teardown()        # I7: the probation rule put back by the operator, the unblock done, the probation ended


# ── ISO34 (#1751): E8 on `origin/main` 988a6525, seed 888876539 at 60 examples, 17 steps shrunk by hand to six (the
# full disk of the first report is not among them); red from RSM3b 001d13a8 on, which brought E8 — the write it
# sees is older. Db--01's two NICs are refused our quarantine by an Azure Policy: its isolation falls back to rules
# on their subnets' NSGs, the refusal recorded on each placement (`quarantine_error`). rg-app1/web sat in the
# region's quarantine NSG, then was deleted; the quarantine's deny-in and deny-out went missing meanwhile. Db--01's
# put-back (a reassert pass) called `isolate_vm`, which rewrote the quarantine's two denies before trying the
# attachment again, refused again: written for nobody — Db--01 is never in that NSG, and its state does not name
# them — the oracle read them as written for web, deleted. The put-back now keeps the rules of an isolation
# refused its quarantine, as placed (`refused_here`), and leaves the region's quarantine NSG alone.
_ISO34_QUARANTINE = ("/subscriptions/s/resourcegroups/rg-sec/providers/microsoft.network/networksecuritygroups/"
                     "nsg-glorfindel-quarantine-westeurope")
_ISO34_WEB2 = "/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.compute/virtualmachines/web"
_ISO34_DB = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.compute/virtualmachines/db--01"
_ISO34_FOUND = (
    ("delete_vm", API),
    ("block_then_isolate", WEB1, WEB1, None, 22, None, True, _ISO34_QUARANTINE, False),
    ("delete_vm", WEB1),
    ("interrupted_release", DB, _ISO34_DB, ("rule.list", "always-429"), 1, "before-crash", False),
    ("block_then_isolate", WEB2, WEB2, None, 22, (11, "before-crash"), True, _ISO34_QUARANTINE, True),
)
_ISO34_PASS = ("perimeters_on_two_subnets", DB, WEB2, 22, [WEB2, DB], _ISO34_WEB2, False, _ISO34_DB, False, "all", 2,
               "human_only", "busy", "non_disruptive", "human_only", "non_disruptive", "non_disruptive")


def _iso34_net() -> dict:
    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    return {
        "subnet_nsg": [r("allow-https", 100), r("deny-lateral-in", 130)],
        "edge_nsg": None, "tier_rules": [r("allow-https", 100)],
        "nics": {"web-nic": {"own": None, "rules": [r("allow-ssh", 100)], "policy": False},
                 "db-nic-0": {"own": None, "rules": [r("allow-ssh", 100)], "policy": True},
                 "db-nic-1": {"own": None, "rules": [r("allow-https", 100), r("allow-lateral-out", 100),
                                                     r("deny-lateral-in", 130)], "policy": True},
                 "api-nic": {"own": None, "rules": [r("allow-ssh", 100)], "policy": True}},
        "windows": None, "config": {"quarantine": True, "forensic": [], "rg": "rg-sec", "readable": True},
        "legacy": None, "data_subnet": [r("allow-ssh", 100), r("allow-lateral-out", 100)],
        "data_primary": True, "data_shared": False, "tag_allow": None}


def test_a_put_back_refused_its_quarantine_writes_nothing_in_the_quarantine_of_a_deleted_vm(monkeypatch):
    """ISO34 (#1751). Before the pass, the world (the test's own): rg-app1/web deleted, its isolation in the
    region's quarantine NSG still recorded, that NSG's deny-in and deny-out gone; Db--01 isolated by rules on its
    subnets' NSGs, each placement saying the quarantine refused (an Azure Policy). The pass puts Db--01 back by its
    rules — it stays held — and writes nothing in the quarantine NSG: no deny put back for web, deleted (E8).
    Red on `origin/main` 988a6525, in the pass: « E8: the pass wrote [(…/nsg-glorfindel-quarantine-westeurope,
    'glorfindel-quarantine-deny-in'), (…, 'glorfindel-quarantine-deny-out')] for …/rg-app1/…/web, deleted ». Red
    under M484 (the refusal no longer read at the put-back). Not under M485: it widens `refused_here`'s reading to
    every NIC's placement, so the refusal is found more often, never less — the unit test of `refused_here`
    (tests/unit/test_glorfindel.py) takes it (ISO36)."""
    from glorfindel import actions
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_iso34_net())
        at = 0
        for rule, *draws in (*_ISO34_FOUND, _ISO34_PASS):
            if rule == _ISO34_PASS[0]:
                quarantine = m.fake.nsgs[key(_ISO34_QUARANTINE)]["rules"]
                assert WEB1 in m.deleted and actions._load_isolation_state(WEB1), "the world: web deleted, recorded"
                assert not {"glorfindel-quarantine-deny-in", "glorfindel-quarantine-deny-out"} & set(quarantine), \
                    f"the world: the quarantine's denies gone: {sorted(quarantine)}"
                placements = (actions._load_isolation_state(DB) or {}).get("placements") or []
                assert len(placements) == 2 and all(
                    p.get("quarantine_error") and p.get("kind") != "quarantine" for p in placements), \
                    f"the world: Db--01 on its rules, refused the quarantine: {placements}"
                at = len(m.fake.journal)
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, (rule, s.values)
            m.customer_configuration_untouched()
            m.every_claim_is_true()
            m.never_more_open_than_designed()
            m.one_vm_one_state_file()
            m.orphans_are_reported()
            m.writes_only_its_own()
        writes = [e for e in m.fake.journal[at:] if e["op"] == "rule.write"]
        assert not [e for e in writes if key(e["nsg"]) == key(_ISO34_QUARANTINE)], \
            f"the pass wrote in the quarantine NSG Db--01 is never in: {writes}"
        held = {p["rule_in"] for p in actions._load_isolation_state(DB)["placements"]}
        assert held <= {e["rule"] for e in writes}, f"Db--01's rules not put back: {held}, {writes}"
    finally:
        m.teardown()


# ── INV9 (#1776, #1777): the night's two counter-examples of 06/12 (run 47646659207, on 3a2ef674), replayed by their
# blobs on `origin/main` 8ce9e99f (I3 seen by the Linux night and #1752's CI, I7 by the macOS night), shrunk by hand.
_INV9_NSG = "/subscriptions/s/resourcegroups/{rg}/providers/microsoft.network/networksecuritygroups/{n}"
_INV9_SUBNET = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/{}"


def _inv9_i3_net() -> dict:
    def r(name, prio):
        return _rule(name, prio, _TEMPLATES[name])
    return {
        "subnet_nsg": [r("allow-lateral-out", 100)],
        "edge_nsg": [r("allow-https", 100), r("deny-lateral-in", 130)],
        "tier_rules": [r("allow-lateral-out", 100), r("deny-lateral-in", 130)],
        "nics": {"web-nic": {"own": None, "rules": [r("allow-ssh", 100), r("deny-lateral-in", 130)], "policy": False},
                 "db-nic-0": {"own": "tier", "rules": [r("allow-https", 100), r("allow-lateral-out", 100),
                                                       r("deny-lateral-in", 130)], "policy": False},
                 "db-nic-1": {"own": "tier", "rules": [r("allow-ssh", 100)], "policy": True},
                 "api-nic": {"own": "dedicated", "rules": [r("allow-https", 100), r("deny-lateral-in", 130)],
                             "policy": True}},
        "windows": None, "config": {"quarantine": True, "readable": True, "rg": "", "forensic": []}, "legacy": None,
        "data_subnet": [r("allow-ssh", 1000), r("deny-lateral-in", 130)],
        "data_primary": True, "data_shared": False, "tag_allow": ("Storage", "Inbound", 105)}


# I3 (#1776), an oracle's: 31 steps shrunk to four, then the block the night's `turned_perimeter_left_out` wrote for
# its mate. Db--01's two NICs: db-nic-0 in our westeurope quarantine, intact, on the app subnet (nsg-subnet, a
# customer's allow by the Storage tag at 105); db-nic-1 behind its own nsg-tier (the same allow by tag, our first
# deny there turned into an allow) on the data subnet, whose nsg-data holds Db--01's isolation by rules and no allow
# by tag any more. The block moves db-nic-1's deny to nsg-data, writes db-nic-0's on nsg-subnet behind the allow by
# tag, and says its precedence unknown (`allow-storage`): right, for the day the quarantine is lifted. Its check says
# `verified: True`: right too — Azure evaluates the subnet's NSG then the NIC's, both must allow: db-nic-0 is cut off
# by the quarantine whatever the tag holds, db-nic-1 by nsg-data, nothing before our deny. The oracle allowed a
# `True` there only where EVERY NIC sat in an intact quarantine; it allows it now where each NIC does, or has no
# allow by tag before our deny on its way (`_tag_before_block`, the fake's rules, A0) — never where one of them
# does, never where the attacker reaches the VM.
_INV9_I3_FOUND = (
    ("promoted_beside_a_turned_block", DB, DB, None, 22,
     (_INV9_NSG.format(rg="rg-net", n="nsg-tier"), "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07"),
     True, 0, 4, _INV9_SUBNET.format("app"), "rg-app1", "batch", "Windows"),
    ("another_host_writes", API, API, (13, "before-429"), "always-foreign", False),
    ("quarantine_altered_then_reasserted", DB, DB.lower(), (4, "before-429"), False, False, "protocol",
     (_INV9_NSG.format(rg="rg-edge", n="nsg-glorfindel-quarantine-northeurope"), "glorfindel-quarantine-deny-imds"),
     "non_disruptive", "untagged"),
    ("customer_removes_rule", _INV9_NSG.format(rg="rg-net", n="nsg-data"), "allow-storage"),
)


def test_inv9_a_block_unsure_of_its_precedence_is_verified_where_each_nic_is_cut_off_whatever_the_tag(monkeypatch):
    """INV9, I3 (#1776). Before the block, the world (the test's own): db-nic-0 in our intact quarantine, an allow by
    tag before our future deny on its subnet's NSG; db-nic-1 out of it, no allow by tag left on nsg-data. The block
    says its precedence unknown, its check `True`, the attacker reaches nothing — I3 holds. Red on `origin/main`
    8ce9e99f: « I3: block unsure, its check verified: {'verified': True, …, 'blocked_nics': ['db-nic-1',
    'db-nic-0'], …} »."""
    from glorfindel import actions
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_inv9_i3_net())
        for rule, *draws in _INV9_I3_FOUND:
            getattr(m, rule)(data=Script(*draws))
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        nic0, nic1 = (m.fake.nics[_nic("rg-app1", f"db-nic-{i}")] for i in (0, 1))
        assert nic0["nsg"] and actions._is_quarantine_nsg(nic0["nsg"]) and m._quarantine_intact(key(nic0["nsg"])), \
            f"the world: db-nic-0 in our quarantine, intact: {nic0['nsg']}"
        assert "allow-storage" not in m.fake.nsgs[key(_INV9_NSG.format(rg="rg-net", n="nsg-data"))]["rules"]
        out = m.connector.block_suspicious_ip(ATTACKER, DB, scope="vm", threat_port=22)
        assert out["status"] == "blocked" and out.get("precedence_unknown") == ["allow-storage"], out
        assert m._tag_before_block(DB, "db-nic-0", 22) and not m._tag_before_block(DB, "db-nic-1", 22), \
            "the world: db-nic-0's deny behind the allow by tag, db-nic-1's not"
        assert m.connector.verify_block_ip(ATTACKER, DB).get("verified") is True
        assert not m._attacker_flows(DB, 22) and not m._attacker_flows(DB, None), "Azure: both NICs cut off"
        m.block(data=Script(DB, DB, None, 22))      # the oracle's own judgement, as the night ran it
    finally:
        m.teardown()


# I7 (#1777), a product's: 27 steps shrunk to four. rg-app1/api, new, given nsg-subnet as its NIC's own NSG on the
# data subnet; web (rg-app1) and web (rg-app2) isolated in our westeurope quarantine, the first released; the
# version before this one (SEC-H: 6 or 8 hex of SHA-1) blocks rg-app2/web — its pair `…-web-web-nic-80ab3c` on
# nsg-subnet, the app subnet's NSG — and a 429 cuts it off before its entry is written; then the customer takes
# nsg-subnet off the app subnet. At the teardown rg-app2/web's release brings its NIC back bare, on a subnet with no
# NSG: no NSG of its own, none recorded — the unblock looks for its block on every NSG of the subscription
# (`_unplaced_blocks`, I4B), by its 128-bit names alone, finds nothing and says `not_found`, while the pair under
# its older name stands on nsg-subnet, which governs api's NIC now. SEC-H's decision: an older name is taken only
# when proven, otherwise left AND said, « on every path ». No entry places that NIC: never proven there — said now,
# `unblock_partial`, with the command by hand (`older_left`); the teardown's operator takes it off, the unblock is
# done (`_operator_takes_off_the_older_said`).
_INV9_I7_OLDER = "glorfindel-block-192-31-196-7-web-web-nic-80ab3c"
_INV9_I7_FOUND = (
    ("promoted_beside_a_turned_block", WEB1, WEB1, None, 22,
     (_INV9_NSG.format(rg="rg-net", n="nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"),
     False, _INV9_SUBNET.format("data"), "rg-app1", "api", "Linux"),
    ("isolate_two", WEB1, WEB1, None, WEB2, WEB2, None, True),
    ("an_earlier_version_isolates_or_blocks", WEB2, WEB2, (8, "before-429"), "block", 22),
    ("customer_changes_subnet_nsg", key(_INV9_SUBNET.format("app")), "off"),
)


def test_inv9_an_older_block_on_the_nsg_a_bare_nic_left_is_said_at_the_unblock(monkeypatch):
    """INV9, I7 (#1777). Before the teardown, the world (the test's own): rg-app2/web in our quarantine, no block
    entry; the older pair on nsg-subnet, off the app subnet, on rg-app1/api's NIC now. The teardown releases
    rg-app2/web, unblocks it: the pair said, taken off by the operator, the unblock done — I7 whole. Red on
    `origin/main` 8ce9e99f, in the teardown: « I7: block rules of …/rg-app2/…/web left after unblock:
    ['nsg-subnet/glorfindel-block-192-31-196-7-web-web-nic-80ab3c', '…-out'] ». Red under M1844 (the older names
    not looked for on every NSG)."""
    from glorfindel import actions

    def i7net() -> dict:
        https, ssh, lat = (_TEMPLATES[n] for n in ("allow-https", "allow-ssh", "deny-lateral-in"))
        n = _net(quarantine=True, subnet_nsg=[_rule("allow-https", 100, https)],
                 tier_rules=[_rule("allow-ssh", 100, ssh), _rule("deny-lateral-in", 130, lat)],
                 web_nic={"rules": [_rule("allow-ssh", 100, ssh)]}, db_nic_0={"rules": [_rule("allow-https", 100, https)]},
                 db_nic_1={"policy": True}, api_nic={"rules": [_rule("allow-ssh", 100, ssh)]},
                 data_subnet=[_rule("allow-https", 100, https)])
        return {**n, "data_primary": True, "data_shared": False, "tag_allow": None}
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(i7net())
        for rule, *draws in _INV9_I7_FOUND:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        subnet_nsg = m.fake.nsgs[key(_INV9_NSG.format(rg="rg-net", n="nsg-subnet"))]["rules"]
        assert {_INV9_I7_OLDER, f"{_INV9_I7_OLDER}-out"} <= set(subnet_nsg), sorted(subnet_nsg)
        assert m.fake.subnets[key(_INV9_SUBNET.format("app"))]["nsg"] is None, "the world: nsg-subnet off app"
        assert not actions._load_block_entries(WEB2), "the world: the earlier version cut off before its entry"
        assert m._in_quarantine(WEB2), "the world: rg-app2/web in our quarantine"
    finally:
        m.teardown()        # I7: released bare, the older pair said, taken off by the operator, the unblock done


# PRB1 (#1802), a product's: the 0.8.0 release gate (seed 954205983, the night's base, 2 000 sequences), on
# 33e4a427f. rg-edge/api behind its own NSG, SSH open from anywhere on it: isolated, then lifted by the CLI into
# probation — its ports rule's write lands on nsg-api-nic, its answer a 429 (`(3, "after-429")`). The rollback
# took off only the writes that had answered: the rule stayed, its placement moved to « cancelled » (taken off),
# the lift held, the state abandoned — then its end found nothing to take off, said `ended`, and the rule stood
# on a live VM's NSG that nothing named any more (I7). The night's 14 steps; then shrunk to two.
_PRB1_NSG = _NSG.format(rg="rg-edge", name="nsg-api-nic")
_PRB1_ASG = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody"
_PRB1_BLOCK = (_PRB1_NSG, "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e-out")
_PRB1_NET = {
    **_net(tier_rules=[_s1618("allow-ssh", 100, "Allow", "22")],
           db_nic_1={"policy": True, "rules": [_s1618("allow-https", 100, "Allow", "443", source="Internet"),
                                               _s1618("deny-lateral-in", 130, "Deny", "*", source="VirtualNetwork")]},
           api_nic={"own": "dedicated", "policy": True,
                    "rules": [_s1618("allow-ssh", 150, "Allow", "22"),
                              _s1618("deny-lateral-in", 130, "Deny", "*", source="VirtualNetwork")]}),
    "data_primary": True, "data_shared": False, "tag_allow": None}
_PRB1_FOUND = {
    "night": (
        ("customer_adds_rule", _PRB1_NSG, "allow-https", 100),
        ("delete_vm", WEB1),
        ("blocked_again_after_an_acknowledged_drift", WEB2, WEB2, None, 22, DB, True, WEB2, 22, "human_only"),
        ("a_deny_made_a_group", API, API, None, "block", 22, _PRB1_BLOCK, "source", _PRB1_ASG, "non_disruptive"),
        ("redeploy_nic", _nic("rg-app1", "db-nic-0")),
        ("reassert", "human_only", None),
        ("block_then_isolate", WEB2, WEB2, None, 22, None, False, False),
        ("a_hold_moved_under_it", WEB2, WEB2, None, "gone", 22),
        ("a_deny_made_a_group", WEB2, WEB2, None, "isolate",
         (_NSG.format(rg="rg-app2", name="nsg-glorfindel-quarantine-westeurope"), "glorfindel-quarantine-deny-out"),
         "source", _PRB1_ASG, "non_disruptive"),
        ("a_deny_made_a_group", WEB2, WEB2, None, "block", 22, _PRB1_BLOCK, "source", _PRB1_ASG, "non_disruptive"),
        ("interrupted_release", API, API, None, 2, "before-crash", False),
        ("customer_adds_rule", _PRB1_NSG, "allow-https", 100),
        ("release_by_the_cli", API, API, (3, "after-429")),
        ("customer_edits_rule", _PRB1_NSG, "allow-https-100", ("source_address_prefix", "10.9.0.0/16"))),
    "shrunk": (
        ("isolate", API, API, None),
        ("release_by_the_cli", API, API, (3, "after-429"))),
}


@pytest.mark.parametrize("found", sorted(_PRB1_FOUND))
def test_prb1_seed_954205983_a_probation_rule_landed_under_a_429_stays_named_and_its_end_takes_it_off(
        monkeypatch, found):
    """PRB1 (#1802), I7: the lift by the CLI whose ports rule's write lands under a 429. The rollback reads it
    not absent and leaves it, said left (r1: never taken off, the reassertion's rule would go too): the lift
    held, every rule of the probation's on the NSG named by api's state, never « cancelled » while it stands.
    The teardown ends every probation and finds no rule of its prefix named for api's NIC. Red on
    `origin/main` 33e4a427f: « I7: probation rules of …/rg-edge/…/api left after its end:
    ['nsg-api-nic/glorfindel-probation-api-api-nic-52b92bd666d22061a692e8a8d952ab5e'] ». Red under M1976
    (the write that raised never read)."""
    from glorfindel import probation
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_PRB1_NET)
        for rule, *draws in _PRB1_FOUND[found]:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
        state = probation.load(API) or {}
        named = {n for p in probation.placements(state) for n in p["names"]}
        left = m._named_leftovers(m.fake.vms[key(API)]["nics"], "glorfindel-probation-")
        assert {x.split("/", 1)[1] for x in left} <= named, f"the lift held: {left} left, named by none of {named}"
        assert not named & {n for p in probation.cancelled(state) for n in p["names"]}, \
            "a rule standing on the NSG said cancelled"
    finally:
        m.teardown()        # I7: every probation ended, no rule of its prefix left for api's NIC


# INV10 (#1861), L1: the 0.8.2 release gate (2 000 sequences, on bed01ae90 — origin/main 5aa4fc423 and its version).
# Db--01: db-nic-0 in our quarantine, whose forensic allow reads « altered » once the forensic access of the
# configuration changes (L2Q); db-nic-1 isolated by rules (a policy refuses the quarantine there). The test takes
# db-nic-1's rules off: the reassertion says it (human_only), the operator acknowledges it; the rules put back
# during a full disk, held again as before — db-nic-0 still read uncovered, the episode stayed open; taken off
# again, the disappearance read « already said », in silence. The gate's 29 steps; then shrunk to five, by
# removing steps while the base code stayed red with this L1 (no single step of the five can go).
_INV10_WEB_BLOCK = (_NSG.format(rg="rg-app1", name="nsg-web-nic"),
                    "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459")
_INV10_API1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"


def _inv10_net() -> dict:
    ssh, https, out, lat = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "allow-lateral-out", "deny-lateral-in"))
    tiered = [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out), _rule("deny-lateral-in", 130, lat)]
    n = _net(subnet_nsg=[_rule("deny-lateral-in", 130, lat)], tier_rules=tiered,
             web_nic={"own": "dedicated", "rules": [_rule("allow-ssh", 1000, ssh), _rule("allow-https", 100, https),
                                                    _rule("allow-lateral-out", 100, out)]},
             db_nic_0={"rules": list(tiered)}, db_nic_1={"rules": list(tiered), "policy": True},
             api_nic={"rules": [_rule("allow-ssh", 100, ssh)], "policy": True})
    return {**n, "config": {"quarantine": True, "rg": "", "readable": True, "forensic": ["192.31.196.7"]},
            "data_primary": False, "data_shared": False, "tag_allow": None}


_INV10_FOUND = {
    "gate": (
        ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22, _INV10_WEB_BLOCK, "non_disruptive"),
        ("interrupted_release", WEB1, WEB1, None, 5, "before-crash", False),
        ("deleted_released_by_the_cli", API, API, ("nic.get", "always-429"), True, API, API, None),
        ("block_then_isolate", DB, DB, None, 22, (11, "after-crash"), False, False),
        ("joins_an_old_isolation",),
        ("config_changes", {"quarantine": False, "rg": "rg-sec", "forensic": ["10.9.0.0/16"], "readable": True}, True),
        ("reassert_by_vm", "busy", "human_only", "non_disruptive", "non_disruptive", ("vm.get", "always-429")),
        ("config_changes", {"readable": True, "forensic": [], "quarantine": True, "rg": ""}, False),
        ("access_changes", False),
        ("create_vm", "westeurope", "rg-app1", "api", None, "Windows"),
        ("guest_agent_held", False),
        ("create_vm", "northeurope", "rg-app2", "web"),
        ("interrupted_release", WEB1, key(WEB1), (4, "after-crash"), 1, "before-crash", True, "non_disruptive",
         (10, "after-crash")),
        ("release", WEB1, key(WEB1), ("vm.get", "always-429")),
        ("tags_lost", _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")),
        ("access_changes", False),
        ("reassert_by_vm", "human_only", "human_only", "non_disruptive", "busy", "non_disruptive", (14, "before-429")),
        ("access_changes", False),
        ("config_changes", {"rg": "", "quarantine": False, "readable": True, "forensic": ["10.9.9.9"]}, False),
        ("deleted_released_by_the_cli", False, API, API, ("subnet.get", "always-429")),
        ("config_changes", {"readable": True, "forensic": ["10.9.9.9"], "quarantine": False, "rg": ""}, True),
        ("guest_agent_held", True),
        ("access_changes", True),
        ("interrupted_release", WEB2, WEB2, ("vm.get", "always-429"), 6, "after-crash", True, "human_only",
         ("subnet.get", "always-429")),
        ("block_perimeter", DB, DB, (7, "after-429"), False),
        ("another_subscription", _INV10_API1, "verify_block"),
        ("config_changes", {"quarantine": True, "readable": True, "rg": "", "forensic": ["10.9.0.0/16"]}, True),
        ("said_then_back_after_a_full_disk", "bypass", WEB2, key(WEB2), ("vm.get", "always-429"), True),
        ("said_then_back_after_a_full_disk", "gone", DB, DB, None, True, (5, "from-full"))),
    "shrunk": (
        ("interrupted_release", WEB1, WEB1, None, 5, "before-crash", False),
        ("block_then_isolate", DB, DB, None, 22, (11, "after-crash"), False, False),
        ("config_changes", {"readable": True, "forensic": ["10.9.9.9"], "quarantine": False, "rg": ""}, True),
        ("access_changes", True),
        ("said_then_back_after_a_full_disk", "gone", DB, DB, None, True, (5, "from-full"))),
}


@pytest.mark.parametrize("found", sorted(_INV10_FOUND))
def test_inv10_an_isolation_half_back_then_gone_again_is_said_again(monkeypatch, found):
    """INV10 (#1861), L1: an isolation read gone on two NICs, said, acknowledged; one NIC's rules back, the other's
    quarantine still read altered — the episode open; the first NIC's rules gone again is worse than what still
    holds of the card: said again, as a block's (L1Q). `_gone_comes_back` asserts it. Both variants (the gate's
    sequence and its shrinking) red on `origin/main` 5aa4fc423: « L1: the isolation of …/Db--01 vanished from
    Azure; the reassertion neither put it back nor said so ». Red under M5588 (the isolation's episode never
    narrowed)."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    try:
        m.build(_inv10_net())
        for rule, *draws in _INV10_FOUND[found]:
            s = Script(*draws)
            getattr(m, rule)(data=s)
            assert not s.values, (rule, s.values)
            m.never_more_open_than_designed()
            m.customer_configuration_untouched()
            m.one_vm_one_state_file()
    finally:
        m.teardown()


_B4C_NIC = "/subscriptions/s/resourcegroups/{}/providers/microsoft.network/networkinterfaces/{}"
_B4C_NSG = "/subscriptions/s/resourcegroups/{}/providers/microsoft.network/networksecuritygroups/{}"
_B4C_NEW_WEB = "/subscriptions/s/resourceGroups/rg-new/providers/Microsoft.Compute/virtualMachines/web"
_B4C_APP1_API = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"
_B4C_QON = {"quarantine": True, "forensic": [], "readable": True, "rg": ""}
_B4C_QOFF = {"quarantine": False, "forensic": [], "readable": True, "rg": ""}


def _b4c_u1_net() -> dict:
    lateral = {"access": "Allow", "direction": "Outbound", "source_address_prefix": "*",
               "destination_address_prefix": "VirtualNetwork", "destination_port_range": "*"}
    https = {"access": "Allow", "direction": "Inbound", "source_address_prefix": "Internet",
             "destination_address_prefix": "*", "destination_port_range": "443"}
    return {"subnet_nsg": None, "edge_nsg": None, "tier_rules": [],
            "nics": {"web-nic": {"own": "tier", "rules": [], "policy": False},
                     "db-nic-0": {"own": "dedicated", "rules": [_rule("allow-lateral-out", 100, lateral)],
                                  "policy": False},
                     "db-nic-1": {"own": None, "rules": [], "policy": False},
                     "api-nic": {"own": "dedicated", "rules": [], "policy": False}},
            "windows": None, "config": {"quarantine": False, "rg": "", "forensic": [], "readable": True},
            "legacy": None, "data_subnet": [_rule("allow-https", 100, https)],
            "data_primary": False, "data_shared": False, "tag_allow": None}


_B4C_U1 = (
    ("tamper_with_our_rule", "port"),
    ("address_reused", WEB1, WEB1, (11, "before-429"), False, 22, True, "rg-app1", "api", None, "Linux", True, None,
     "human_only"),
    ("release_by_the_cli", WEB2, WEB2, None),
    ("run_commands_end", False),
    ("isolate", WEB2, WEB2, ("nsg.get", "always-429")),
    ("customer_removes_rule", _B4C_NSG.format("rg-app1", "nsg-db-nic-0"), "allow-lateral-out"),
    ("bare_with_an_unknown_original", API, API, None, _B4C_NIC.format("rg-edge", "api-nic"), "release twice"),
    ("address_reused", DB, DB, None, False, 22, True, "rg-new", "web", None, "Linux", False),
    ("config_changes", _B4C_QON, False),
    ("config_changes", _B4C_QOFF, False),
    ("release_by_the_cli", WEB2, WEB2, None),
    ("reset_from_azure", WEB2, WEB2, None),
    ("reassert", "human_only", None),
    ("address_reused", _B4C_APP1_API, _B4C_APP1_API, None, True, True, "rg-app1", "web", False),
    ("run_commands_end", True),
    ("bare_with_an_unknown_original", _B4C_NEW_WEB, _B4C_NEW_WEB, None, _B4C_NIC.format("rg-new", "web-nic-5"),
     "isolate+release", None),
    ("reassert", "human_only", None),
    ("config_changes", _B4C_QON, False),
    ("customer_changes_ip", _B4C_NIC.format("rg-app2", "web-nic"), 0, 4),
    ("address_reused", API, API, None, False, 22, False, "rg-app2", "api", None, "Linux", False),
    ("release_by_the_cli", WEB2, WEB2, None),
    ("bare_with_an_unknown_original", _B4C_NEW_WEB, _B4C_NEW_WEB, None, _B4C_NIC.format("rg-new", "web-nic-5"),
     "release twice"),
    ("release_by_the_cli", WEB2, WEB2, None),
    ("config_changes", _B4C_QOFF, False),
    ("orphan_sweep", None, "non_disruptive"),
)


@pytest.mark.parametrize("grouped", [False, True], ids=["per-address", "grouped"])
def test_b4c_u1_a_probation_never_holds_a_gone_cards_block_on_its_address(monkeypatch, grouped):
    """BLK2b4c, U1 (graine 259675838604311663568962365034229394057, the grouped machine at 200): rg-app1/web
    blocked then deleted with its card, its address (10.0.0.4) given by the customer to rg-app2/web-nic, that
    VM released by the CLI — in probation. The orphan sweep kept the deleted card's block (its pair, or its rule
    per address) cutting rg-app2/web: « held », since LEV4 counted a probation as holding any rule that cuts its
    VM. A probation holds its own port rule alone (sweep.py, `_held_vms(probation=…)`). The same on main with the
    switch off: red on `origin/main` 8392f6130 in both variants. Red under M5686 and M5687."""
    from .test_invariants_grouped import GroupedIsolationMachine
    _replay(monkeypatch, _b4c_u1_net(), *_B4C_U1, machine=GroupedIsolationMachine if grouped else IsolationMachine)


def _b4c_i7_net() -> dict:
    ssh = {"access": "Allow", "direction": "Inbound", "source_address_prefix": "*",
           "destination_address_prefix": "*", "destination_port_range": "22"}
    lateral = {"access": "Allow", "direction": "Outbound", "source_address_prefix": "*",
               "destination_address_prefix": "VirtualNetwork", "destination_port_range": "*"}
    lateral_in = {"access": "Deny", "direction": "Inbound", "source_address_prefix": "VirtualNetwork",
                  "destination_address_prefix": "*", "destination_port_range": "*"}
    return {"subnet_nsg": [_rule("allow-ssh", 100, ssh)],
            "edge_nsg": [_rule("allow-lateral-out", 100, lateral), _rule("deny-lateral-in", 130, lateral_in)],
            "tier_rules": [],
            "nics": {"web-nic": {"own": None, "rules": [], "policy": False},
                     "db-nic-0": {"own": "tier", "rules": [], "policy": False},
                     "db-nic-1": {"own": None, "rules": [], "policy": False},
                     "api-nic": {"own": None, "rules": [], "policy": False}},
            "windows": None, "config": dict(_B4C_QOFF), "legacy": ("web-nic", False), "data_subnet": [],
            "data_primary": False, "data_shared": True, "tag_allow": None}


_B4C_I7 = (
    ("recover",),
    ("bare_with_an_unknown_original", DB, DB, None, _B4C_NIC.format("rg-app1", "db-nic-0"), "release twice"),
    ("delete_vm", WEB1),
    ("kept_at_the_lift", DB, DB, None, "release", "unblock", 22,
     (_B4C_NSG.format("rg-net", "nsg-subnet"), "glorfindel-block-vm-db--01-1226071a55648029598364adf7c4dd07"),
     _B4C_NIC.format("rg-app1", "db-nic-0"), 0, 4, "rg-app1", "api", None, "Linux", True),
    ("an_old_isolations_vm_isolated_again",),
    ("someone_detaches_the_quarantine", _B4C_NIC.format("rg-app1", "db-nic-0")),
    ("orphan_sweep", None, "human_only"),
    ("config_changes", _B4C_QOFF, False),
    ("joins_an_old_isolation", _B4C_NSG.format("rg-net", "nsg-tier"), "rg-app1", "web"),
    ("time_passes",),
    ("an_old_perimeter_pair_past_an_allow", WEB2, WEB2, None, False, WEB2, WEB2, None, False),
    ("customer_changes_subnet_nsg",
     "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/virtualnetworks/vnet-hub/subnets/data", "off"),
    ("recover",),
)


def test_b4c_i7_a_bare_cards_grouped_pair_is_found_on_an_nsg_taken_off_its_subnet(monkeypatch):
    """BLK2b4c, I7 (graine 340016649635227079179482360540783916703, the grouped machine at 200 with F2): Db--01
    blocked — its grouped pair on nsg-subnet, through db-nic-1, a card without an NSG of its own on the data
    subnet —, its entry lost (`kept_at_the_lift`, « lose its state »), then nsg-subnet taken off the data subnet.
    The unblock looked for that card's names per address alone on every NSG (`_unplaced_blocks`), never its grouped
    pair: `not_found` said, the pair left (I7 at `recover`). It looks for its grouped pair too, by its content
    (unblock_away.py). Red under M5690."""
    from .test_invariants_grouped import GroupedIsolationMachine
    _replay(monkeypatch, _b4c_i7_net(), *_B4C_I7, machine=GroupedIsolationMachine)


# N1224b (#2198): the I7 of the Mutants run of 24/12 (seed 387142832), shrunk by hand from the 29 steps Hypothesis
# printed (greedy, every invariant after each step). web of rg-app2, one card with no NSG of its own, blocked through
# its subnet's NSG; the customer puts another NSG in its place; the state lost, blocked again: the entry names the last
# NSG alone. The card placed by its entry, the search on every NSG was not made: `unblocked`, the pair on nsg-subnet.
def _n1224b_net() -> dict:
    def card(*rules, policy=True):
        return {"own": None, "rules": [_night_rule(*r) for r in rules], "policy": policy}
    lateral = [_night_rule("allow-lateral-out", 100), _night_rule("deny-lateral-in", 130)]
    return {"subnet_nsg": [_night_rule("deny-lateral-in", 130)], "edge_nsg": None,
            "tier_rules": [_night_rule("allow-https", 100), *lateral],
            "nics": {"web-nic": card(("allow-https", 100)), "db-nic-0": card(("allow-https", 100)),
                     "db-nic-1": card(("allow-ssh", 100), policy=False), "api-nic": card(("allow-lateral-out", 100))},
            "windows": None, "config": {"quarantine": True, "forensic": [], "rg": "", "readable": True},
            "legacy": None, "data_subnet": list(lateral), "data_primary": False, "data_shared": True,
            "tag_allow": ("AzureCloud", "Inbound", 105)}


_N1224B_I7 = (
    ("blocked_again_after_an_acknowledged_drift", WEB2, WEB2, None, 22, WEB1, True, WEB2, 22, "non_disruptive"),
    ("customer_changes_subnet_nsg", "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/"
     "virtualnetworks/vnet-hub/subnets/app", "replaced"),
    ("kept_at_the_lift", WEB2, WEB2, ("subnet.get", "always-429"), "release",
     (_NSG.format(rg="rg-net", name="nsg-subnet-b"), "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29-out"),
     _nic("rg-app2", "web-nic"), 0, 4, "rg-app1", "web", True),
    ("race", WEB2, ("isolate", "release"), 1339),
)


def test_n1224b_i7_a_bare_card_its_entry_places_is_looked_for_on_every_nsg(monkeypatch):
    """N1224b, I7 (#2198, seed 387142832). Red on `origin/main` 9edf94c57 and on v0.8.12: « I7: block rules left on
    nsg-subnet ». Red under M10104 (unblock.py)."""
    _night_25_11(monkeypatch, _n1224b_net(), _N1224B_I7)


# INV12 (#2007): the two I3 of the mutant tranches' unmutated machine (the runs of 14/12, seed 773729937, and of 15/12,
# seed 637057342), each shrunk by hand from the sequence Hypothesis printed (ddmin, every invariant after each step).
_INV12_NSG = "/subscriptions/s/resourcegroups/{rg}/providers/microsoft.network/networksecuritygroups/{n}"
_INV12_NIC = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/{}"


def _inv12_net(subnet_nsg, tier_rules, nics, config, legacy, shared, tag_allow) -> dict:
    def rules(*named):
        return [_rule(n, p, _TEMPLATES[n]) for n, p in named]
    return {"subnet_nsg": rules(*subnet_nsg) if subnet_nsg is not None else None, "edge_nsg": None,
            "tier_rules": rules(*tier_rules),
            "nics": {n: {"own": own, "rules": rules(*r), "policy": policy} for n, (own, r, policy) in nics.items()},
            "windows": "Db--01", "config": {"forensic": ["10.9.0.0/16"], "readable": True, **config},
            "legacy": legacy, "data_subnet": None, "data_primary": False, "data_shared": shared,
            "tag_allow": tag_allow}


# I3 (said), a product's. Db--01's two cards on nsg-tier; db-nic-1's block moved there (`bypass` past the allow by
# the AzureCloud tag, its deny at 210); then db-nic-1 isolated and released bare under a 429, its original NSG known
# to neither its state nor its tag, and in our quarantine again; then its inbound deny turned into an allow, its
# address given to a new VM, the block's entry lost, and the unblock under a list that always answers 429. The
# unblock read nsg-tier for db-nic-0's names alone: db-nic-1's original unknown, its block was looked for nowhere —
# the pair named for it stood on an NSG the unblock read, the allow kept unsaid, `kept: []`. Its block lies on the NSG
# it carried, unknown: looked for by its hash on every NSG, as a bare card's (`_unplaced_blocks`, unblock.py).
_INV12_KEPT = (
    ("said_then_back_after_a_full_disk", "bypass", DB, DB.lower(), None, False, None,
     (210, _INV12_NSG.format(rg="rg-net", n="nsg-tier")), "allow-azurecloud"),
    ("bare_with_an_unknown_original", DB, DB.lower(), ("rule.list", "always-429"), _INV12_NIC.format("db-nic-1"),
     "isolate+release", (6, "before-429")),
    ("kept_at_the_lift", DB, DB, ("rule.list", "always-429"), "unblock", 22,
     (_INV12_NSG.format(rg="rg-net", n="nsg-tier"), "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07"),
     _INV12_NIC.format("db-nic-1"), 0, 4, "rg-new", "api",
     "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-tier", "Linux", True),
)


def test_inv12_the_block_of_a_card_whose_original_is_unknown_is_looked_for_by_its_hash(monkeypatch):
    """INV12, I3 (said) (#2007, seed 773729937). Red on `origin/main` 2d9a6a7f1: « I3 (said): unblock said
    unblock_partial […] kept without saying so ». Red under M5850 (the card whose original is unknown not looked
    for by its hash)."""
    net = _inv12_net(
        None, [("allow-lateral-out", 100), ("deny-lateral-in", 1300)],
        {"web-nic": ("dedicated", [("allow-https", 110), ("allow-lateral-out", 120)], False),
         "db-nic-0": ("tier", [("allow-ssh", 101), ("allow-https", 100), ("allow-lateral-out", 100)], True),
         "db-nic-1": ("tier", [("allow-ssh", 150), ("allow-lateral-out", 120)], False),
         "api-nic": (None, [], False)},
        {"rg": "", "quarantine": True}, ("web-nic", False), True, ("AzureCloud", "Inbound", 105))
    _replay(monkeypatch, net, *_INV12_KEPT)


# I3, an oracle's. db-nic-0 on nsg-tier, db-nic-1 behind its own NSG; nsg-subnet (the app subnet's) holds a
# customer's allow out by the AzureCloud tag at 105. rg-app2/web blocked, its pair on nsg-subnet; Db--01 isolated
# (db-nic-1 in our quarantine), its block's entry gone; web's address 10.0.0.5 given to db-nic-0. Db--01 blocked: its
# deny on nsg-tier at 210 holds 10.0.0.5 both ways, nothing before it; it says its precedence unknown
# (`allow-azurecloud`): right, an allow by tag before a deny of ours that holds the card's address on its subnet's
# NSG — web's. Its check says `verified: True`: right too — Azure wants the subnet's NSG and the card's to let the
# flow through, and the card's denies the attacker in each direction, whatever the tag holds; db-nic-1 cut off by the
# quarantine, intact. The oracle allowed a `True` where each card sat in our intact quarantine or had no allow by tag
# before a deny of ours on its way (INV9): it allows it now where the card is cut off with every tag holding the
# attacker (`_tags_hold_the_attacker`, the fake's rules, A0) — never where the attacker reaches the VM.
_INV12_SEALED = (
    ("a_deny_made_a_group", WEB2, WEB2, (12, "before-429"), "block", 22,
     (_INV12_NSG.format(rg="rg-net", n="nsg-subnet"), "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
     "destination", "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody",
     "non_disruptive"),
    ("customer_removes_rule", _INV12_NSG.format(rg="rg-net", n="nsg-tier"), "allow-azurecloud"),
    ("a_hold_moved_under_it", DB, DB.lower(), (15, "after-429"), "gone", None, _INV12_NSG.format(rg="rg-net", n="nsg-tier"),
     "human_only"),
    ("customer_changes_ip", "/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.network/networkinterfaces/web-nic",
     0, 20),
    ("address_reused_under_a_turned_rule", DB, DB.lower(), None, 22,
     (_INV12_NSG.format(rg="rg-net", n="nsg-tier"), "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc-out"),
     _INV12_NIC.format("db-nic-0"), 0, 4, "rg-app1", "api", None, "Linux"),
)


def test_inv12_a_block_unsure_of_its_precedence_is_verified_where_each_card_is_cut_off_whatever_the_tag(monkeypatch):
    """INV12, I3 (#2007, seed 637057342). Red on `origin/main` 2d9a6a7f1: « I3: block unsure, its check verified:
    {'verified': True, …} ». Red under M5851 (the third way to be sealed taken away)."""
    net = _inv12_net(
        [("allow-https", 110), ("deny-lateral-in", 1300)], [],
        {"web-nic": (None, [("allow-ssh", 150), ("allow-https", 1100), ("allow-lateral-out", 100)], False),
         "db-nic-0": ("tier", [("allow-lateral-out", 1200)], True),
         "db-nic-1": ("dedicated", [("allow-ssh", 1000), ("allow-https", 100)], False),
         "api-nic": (None, [("allow-https", 110)], False)},
        {"rg": "rg-sec", "quarantine": True}, ("web-nic", True), False, ("AzureCloud", "Outbound", 105))
    _replay(monkeypatch, net, *_INV12_SEALED)


def _inv12_world(own_denies: bool) -> dict:
    ip, deny = "10.0.0.4", {"access": "Deny", "direction": "Outbound", "priority": 210, "protocol": "*",
                            "source_port_range": "*", "source_address_prefix": "10.0.0.4",
                            "destination_address_prefix": ATTACKER, "destination_port_range": "*"}
    return {
        "vms": {"/vm": {"nics": ["/nic"]}},
        "nics": {"/nic": {"id": "/nic", "ips": [ip], "subnet": "/subnet", "nsg": "/own" if own_denies else None}},
        "subnets": {"/subnet": {"nsg": "/sub"}},
        "nsgs": {"/sub": {"rules": {
                     "allow-storage": {"access": "Allow", "direction": "Outbound", "priority": 105, "protocol": "*",
                                       "source_port_range": "*", "source_address_prefix": "*",
                                       "destination_address_prefix": "Storage", "destination_port_range": "*"},
                     "allow-internet": {"access": "Allow", "direction": "Inbound", "priority": 106, "protocol": "*",
                                        "source_port_range": "*", "source_address_prefix": "Internet",
                                        "destination_address_prefix": "*", "destination_port_range": "443"},
                     "glorfindel-block-x-out": deny}},
                 "/own": {"rules": {"glorfindel-block-y-out": {**deny, "priority": 100}}}},
    }


def test_inv12_every_tag_holds_the_attacker_in_the_worst_world():
    """INV12 (#2007), the oracle's worst world: an allow's service tag on its far side holds the attacker as well (the
    fake's Storage doesn't; its AzureCloud does) —
    the attacker reaches the card out past it where nothing else denies, never where the card's own NSG does; the
    world itself unchanged, an allow by `Internet` left as it is. Red under M5852 (the world given back as it is)."""
    from .fake_azure import ATTACKER_WAYS, open_flows
    from .test_invariants import _tags_hold_the_attacker

    def out(world) -> set:
        return {f for f in open_flows(world, "/vm", ATTACKER_WAYS) if f[2] == "out" and f[3] == ATTACKER}
    bare, cut = _inv12_world(False), _inv12_world(True)
    assert not out(bare), "the world: our deny cuts the attacker off, the tag not holding it"
    assert out(_tags_hold_the_attacker(bare)), "the tag holding it: the allow before our deny lets it out"
    assert not out(_tags_hold_the_attacker(cut)), "the card's own NSG denies it, whatever the tag holds"
    worst = _tags_hold_the_attacker(bare)["nsgs"]["/sub"]["rules"]
    assert worst["allow-internet"] == bare["nsgs"]["/sub"]["rules"]["allow-internet"]
    assert worst["glorfindel-block-x-out"] == bare["nsgs"]["/sub"]["rules"]["glorfindel-block-x-out"]
    assert "destination_address_prefixes" not in bare["nsgs"]["/sub"]["rules"]["allow-storage"]


# INV14 (#2012): INV12's first sequence, its last step a reset instead of the unblock — the open item of INV12's
# review (Opus 5.5): the reset searched a bare card's blocks by its hash (D80), never a card it leaves in our
# quarantine, its original unreadable (`_reset_originals`). `kept_at_the_lift`'s draws for « reset »: not isolated
# first (False), blocked (22), the same rule turned, the same card's address given to a new VM, the entry lost.
_INV14_RESET = ("kept_at_the_lift", DB, DB, ("rule.list", "always-429"), "reset", False, 22,
                (_INV12_NSG.format(rg="rg-net", n="nsg-tier"),
                 "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07"),
                _INV12_NIC.format("db-nic-1"), 0, 4, "rg-new", "api",
                "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-tier",
                "Linux", True)


def test_inv14_the_reset_looks_for_the_block_of_a_card_whose_original_is_unknown(monkeypatch):
    """INV14, I3 (said) (#2012). Db--01's two cards on nsg-tier, db-nic-1 in our quarantine, its original known to
    neither its state nor our tag; its block's pair on nsg-tier, its inbound deny turned into an allow toward a new
    VM given db-nic-1's old address, the entry lost; then `reset --from-azure`. The reset read nsg-tier for
    db-nic-0's names alone and left db-nic-1 in quarantine (its original unreadable, said): the turned rule stayed
    unnamed — « I3 (said): reset --from-azure said swept_partial, rules of Db--01 kept without saying so ». Its
    blocks are looked for by their hash now, as the unblock does since INV12 (`_away_split`, `originals`): the
    turned rule kept, said « gardée », its `-out` taken off; still `swept_partial`. Red on `origin/main` ea65959d4
    and on v0.8.5, v0.8.0, v0.7.0. Red under M5981."""
    net = _inv12_net(
        None, [("allow-lateral-out", 100), ("deny-lateral-in", 1300)],
        {"web-nic": ("dedicated", [("allow-https", 110), ("allow-lateral-out", 120)], False),
         "db-nic-0": ("tier", [("allow-ssh", 101), ("allow-https", 100), ("allow-lateral-out", 100)], True),
         "db-nic-1": ("tier", [("allow-ssh", 150), ("allow-lateral-out", 120)], False),
         "api-nic": (None, [], False)},
        {"rg": "", "quarantine": True}, ("web-nic", False), True, ("AzureCloud", "Inbound", 105))
    _replay(monkeypatch, net, *_INV12_KEPT[:2], _INV14_RESET)

def _inv11_net() -> dict:
    def r(name, prio, access, direction, src, dst, port):
        return _rule(name, prio, {"access": access, "direction": direction, "source_address_prefix": src,
                                  "destination_address_prefix": dst, "destination_port_range": port})
    https = r("allow-https", 100, "Allow", "Inbound", "Internet", "*", "443")
    return {"subnet_nsg": [r("allow-ssh", 100, "Allow", "Inbound", "*", "*", "22"),
                           r("allow-https", 1100, "Allow", "Inbound", "Internet", "*", "443"),
                           r("allow-lateral-out", 100, "Allow", "Outbound", "*", "VirtualNetwork", "*"),
                           r("deny-lateral-in", 130, "Deny", "Inbound", "VirtualNetwork", "*", "*")],
            "edge_nsg": None, "tier_rules": [],
            "nics": {"web-nic": {"own": None, "rules": [], "policy": False},
                     "db-nic-0": {"own": None, "rules": [], "policy": False},
                     "db-nic-1": {"own": "dedicated", "rules": [https], "policy": False},
                     "api-nic": {"own": None, "rules": [], "policy": False}},
            "windows": None, "config": dict(_B4C_QOFF), "legacy": ("web-nic", False), "data_subnet": None,
            "data_primary": False, "data_shared": False, "tag_allow": None}


_INV11 = (
    ("promoted_beside_a_turned_block", DB, DB, None, 22,
     (_B4C_NSG.format("rg-net", "nsg-subnet"),
      "glorfindel-block-192-31-196-7-db--01-e32fe72f7817b0335a307de03b7b14fc-out"), True, 0, 4),
    ("customer_changes_ip", _B4C_NIC.format("rg-app1", "db-nic-1"), 0, 4),
    ("block", DB, DB, None, 22),
)


def test_inv11_a_block_written_again_keeps_the_deny_that_holds_the_vms_other_nic(monkeypatch):
    """INV11, I5 (#2000; the nights from 11/12, seeds 442280298, 64910559, 248139154 …, at
    `address_reused_under_a_turned_rule`): Db--01 blocked — db-nic-0's pair on nsg-subnet (its card has no NSG),
    scoped to its address, db-nic-1's on its own NSG behind its `allow-https` at 100 —, the `-out` of db-nic-0's
    pair turned into an allow, then db-nic-1 given db-nic-0's old address (10.0.0.6). Blocked again, db-nic-0's
    pair is written under the second name, scoped to its new address alone, and the base pair's inbound deny —
    the one that still held 10.0.0.6, db-nic-1's address now — dropped: the subnet's `allow-https` at 1100 and the
    card's at 100 opened 443 of the VM the block blocks. I4D only weighed the allows between the deny and its
    replacement; a deny holding an address its replacement never holds has no replacement there, every allow
    after it counts (nsg.py, `_allows_passed_by_its_replacement(covers=…)`): kept, said (`before_allow`). Red on
    `origin/main` 2d9a6a7f1 and on v0.7.0, v0.8.0, v0.8.3–v0.8.5. Red under M5842."""
    _replay(monkeypatch, _inv11_net(), *_INV11)


def _inv13(act: tuple, frm: int) -> tuple:
    """INV13's four steps on `_inv11_net()`: Db--01 blocked (or isolated), db-nic-0 given another address (`frm`:
    the draw that picks it), db-nic-1 given db-nic-0's old one (10.0.0.6), the same action again."""
    return (act, ("customer_changes_ip", _B4C_NIC.format("rg-app1", "db-nic-0"), 0, frm),
            ("customer_changes_ip", _B4C_NIC.format("rg-app1", "db-nic-1"), 0, 4), act)


def _inv13_net(out: bool) -> dict:
    """`_inv11_net()`; `out`: db-nic-1's NSG lets 443 out to the Internet before its deny too — the subnet's deny
    the one that holds its outbound flows to the attacker (`-out`, M5914, M5915)."""
    net = _inv11_net()
    if out:
        net["nics"]["db-nic-1"]["rules"].append(_rule("allow-out-https", 100, {
            "access": "Allow", "direction": "Outbound", "source_address_prefix": "*",
            "destination_address_prefix": "Internet", "destination_port_range": "443"}))
    return net


@pytest.mark.parametrize("act", [("block", DB, DB, None, 22), ("block", DB, DB, None, None),
                                 ("isolate", DB, DB, None)], ids=["block-22", "block-any", "isolate"])
@pytest.mark.parametrize("frm, out", [(4, False), (20, False), (4, True)], ids=["in", "in-20", "out"])
def test_inv13_a_pair_written_again_in_place_keeps_the_vms_address_its_deny_held(monkeypatch, act, frm, out):
    """INV13, I5 (#2009; found by INV11's review, a neighbour of its sequence without the turned rule): Db--01
    blocked — db-nic-0's pair on nsg-subnet at 200 (its card has no NSG), on its address 10.0.0.6; db-nic-1's on its
    own NSG, behind its `allow-https` at 100 —, db-nic-0 given another address, then db-nic-1 given 10.0.0.6. No
    rule turned: nothing sets db-nic-0's base pair aside, it is written again in place (a PUT, its own name) on the
    NIC's new address alone — and 10.0.0.6, db-nic-1's now, left the deny with no rule dropped: the subnet's
    `allow-https` at 1100 opened 443 of db-nic-1 to the attacker, by the block (`block_suspicious_ip opened flows`,
    the threat's port 22 or unknown) and by the isolation (its pair at 101, `isolate_vm opened flows`) alike. A pair
    written again in place keeps every address of the VM its deny held (nsg.py, `_rewrite_holds`). Red on
    `origin/main` 2d9a6a7f1, on INV11 (914ae4268) and on v0.5.0, v0.6.0, v0.7.0, v0.8.0, v0.8.5. `out`: the same
    for db-nic-1's flows out to the attacker, its NSG letting 443 out before its deny. Red under M5912, M5913
    (`in`), M5914, M5915 (`out`)."""
    _replay(monkeypatch, _inv13_net(out), *_inv13(act, frm))


@pytest.mark.parametrize("held, access, direction, expected", [
    (["10.0.0.6"], "Deny", "Inbound", (["10.0.0.9", "10.0.0.6"], ["10.0.0.9"])),   # another NIC's address: kept
    (["10.0.0.6", "10.0.0.9"], "Deny", "Inbound", (["10.0.0.9", "10.0.0.6"], ["10.0.0.9"])),  # the NIC's not twice
    (["10.0.0.5"], "Deny", "Inbound", (["10.0.0.9"], ["10.0.0.9"])),          # no longer the VM's: goes, as before
    (["*"], "Deny", "Inbound", (["10.0.0.9", "10.0.0.6"], ["10.0.0.9"])),     # `*` holds every address of the VM
    (["10.0.0.6"], "Allow", "Inbound", (["10.0.0.9"], ["10.0.0.9"])),         # an allow (turned) closed nothing
    (["10.0.0.6"], "Deny", "Outbound", (["10.0.0.9"], ["10.0.0.9", "10.0.0.6"])),  # turned outbound: on its side
    (None, None, None, (["10.0.0.9"], ["10.0.0.9"])),                          # not there: the NIC's alone
])
def test_a_pair_written_again_in_place_holds_what_its_deny_held_of_the_vm(held, access, direction, expected):
    """INV13 (#2009): a pair written again in place holds the NIC's addresses and every address of the VM its deny
    there held already, on that deny's side (the destination inbound, the source outbound) — never one no longer
    the VM's, nor what an allow held."""
    from types import SimpleNamespace

    from glorfindel.providers.azure.nsg import _rewrite_holds

    mine, far = ("destination", "source") if direction == "Inbound" else ("source", "destination")
    rules = {} if held is None else {"ours": SimpleNamespace(name="ours", access=access, direction=direction, **{
        f"{mine}_address_prefixes": held, f"{far}_address_prefix": "192.31.196.7"})}
    got = _rewrite_holds(rules, ("Ours", "ours-out"), ["10.0.0.9"], ["10.0.0.9", "10.0.0.6"])
    assert (got["inbound"], got["outbound"]) == expected


# INV15 (#2083), L1: the deep run of main (« Invariants (deep) », slice 1, batch 9, 18/12, on 452b6679c — its batch
# seed 557504092 at 500 sequences). Db--01: db-nic-0 isolated by rules on the subnet's NSG (a policy refuses the
# quarantine there), db-nic-1 in our quarantine. The configuration's forensic access changes: the quarantine reads
# « altered » (L2Q), db-nic-1 uncovered. Then the customer widens allow-https, before our deny at 101 on the subnet's
# NSG, into an allow of all: db-nic-0 reached, never said — the check returned on the uncovered NIC before reading
# the precedence of the pairs it found whole. The run's 18 steps, then shrunk to four, by removing steps while the
# base code stayed red with this L1 (no single step of the four can go).
_INV15_Q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
_INV15_SUB = _NSG.format(rg="rg-net", name="nsg-subnet")
_INV15_API4 = "/subscriptions/s/resourcegroups/rg-app1/providers/microsoft.network/networkinterfaces/api-nic-4"


def _inv15_net() -> dict:
    ssh, https, out, lat = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "allow-lateral-out", "deny-lateral-in"))
    n = _net(subnet_nsg=[_rule("allow-https", 100, https), _rule("allow-lateral-out", 100, out)],
             tier_rules=[_rule("allow-ssh", 100, ssh), _rule("deny-lateral-in", 130, lat)],
             web_nic={"rules": [_rule("allow-ssh", 100, ssh)]},
             db_nic_0={"rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)], "policy": True},
             db_nic_1={"own": "dedicated", "rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)]},
             api_nic={"rules": [_rule("allow-lateral-out", 100, out)]},
             legacy=("web-nic", True), data_subnet=[_rule("allow-ssh", 100, ssh)])
    return {**n, "config": {"quarantine": True, "readable": True, "forensic": [], "rg": ""},
            "data_primary": True, "data_shared": True, "tag_allow": None}


# The last step's draws after the L1 the run stopped on: the full disk at its first write, then back (L2C).
_INV15_BYPASS = ("said_then_back_after_a_full_disk", "bypass", DB, key(DB), ("nic.get", "always-429"), True,
                 (101, _INV15_SUB), "allow-https", "human_only", "human_only", (1, "from-full"), "human_only")
_INV15_FOUND = {
    "deep": (
        ("recover",),
        ("block", WEB2, WEB2, None, 22),
        ("an_earlier_version_isolates_or_blocks", DB, DB, None, "isolate"),
        ("quarantine_change_comes_back", WEB1, WEB1, None, True, False, "protocol",
         (_INV15_Q, "glorfindel-quarantine-deny-in"), "human_only", "role removed", _INV15_Q, 1, "human_only",
         "human_only", (1, "from-full"), False, "human_only"),
        ("turned_then_address_reused", WEB2, WEB2, None, 22, "both", 22,
         (_INV15_SUB, "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), "non_disruptive",
         False, 22, False, "rg-app1", "api", None, "Linux", False, "human_only"),
        ("customer_sets_policy", _INV15_API4, False),
        ("isolate_two", WEB1, WEB1, None, WEB1, WEB1, (5, "before-429"), False),
        ("someone_logs_in", WEB1, "192.31.196.7", "v4"),
        ("access_changes", False),
        ("quarantine_change_comes_back", WEB1, key(WEB1), ("nsg.get", "always-429"), False, False, "protocol",
         (_INV15_Q, "glorfindel-quarantine-deny-in"), "human_only", "untagged", _INV15_Q, 2, "non_disruptive",
         "human_only", "human_only", (1, "from-full"), True, "human_only"),
        ("taken_up_by_its_lowercase_id", API, "isolation", "non_disruptive", "human_only", "human_only"),
        ("access_changes", True),
        ("config_changes", {"forensic": ["10.9.9.9"], "rg": "rg-sec", "quarantine": False, "readable": True}, False),
        ("config_changes", {"rg": "rg-sec", "quarantine": True, "readable": True, "forensic": ["10.9.0.0/16"]}, True),
        ("graph_card_before_a_disappearance", WEB1, WEB1, None, True, "human_only"),
        ("perimeters_on_two_subnets", DB, WEB1, None, [WEB1, DB], WEB1, False, DB, True, "one pair", _INV15_SUB, 1,
         "busy", "non_disruptive", "non_disruptive", "non_disruptive", "non_disruptive"),
        ("run_commands_end", False),
        _INV15_BYPASS),
    "shrunk": (
        ("an_earlier_version_isolates_or_blocks", DB, DB, None, "isolate"),
        ("access_changes", True),
        ("config_changes", {"forensic": ["10.9.9.9"], "rg": "rg-sec", "quarantine": False, "readable": True}, False),
        _INV15_BYPASS),
}


@pytest.mark.parametrize("found", sorted(_INV15_FOUND))
def test_inv15_a_nic_bypassed_beside_one_uncovered_is_said(monkeypatch, found):
    """INV15 (#2083), L1: an isolation one NIC of which reads uncovered (our quarantine NSG altered by a change of
    the forensic access, L2Q) while an allow of the customer's passes before the whole pair of another NIC: the check
    reads that pair's precedence all the same (verify.py, `_held_precedence`), the bypass is said by its own card
    beside the drift's (L1C). `_bypass_comes_back` asserts it. Both variants red on `origin/main` 452b6679c and on
    v0.6.3, v0.6.7, v0.6.14, v0.7.0, v0.8.0, v0.8.2, v0.8.5, v0.8.9: « L1: the isolation of …/Db--01 is bypassed by
    a customer allow ([('db-nic-0', '10.0.0.6', 'in', '10.9.9.9', 22), …]); the reassertion doesn't say so ». Red
    under M2318 (the covered NICs' precedence not read beside an uncovered one) and M2319 (read only beside a half
    pair already said)."""
    _replay(monkeypatch, _inv15_net(), *_INV15_FOUND[found])


# N1219a (#2099), I7: the Mutants run of the night of 19/12 (run 50432877116, shard 12/14, seed 819118191), on
# unmutated code. web of rg-app2 blocked by an earlier version — its pair on nsg-subnet under the older name
# (`…-web-web-nic-80ab3c`) —, its block entry lost at a lift, the VM block promoted to a perimeter on nsg-subnet,
# then the customer replaces the app subnet's NSG by nsg-subnet-b and web is blocked again there. The unblock took off
# nsg-subnet-b's pair and the perimeter's (by its name), said `unblocked`, and never looked on nsg-subnet for web-nic's
# names: the older pair stayed, neither taken nor said. The run's sequence, shrunk by Hypothesis on the base code
# (`run`), then to six steps by removing steps while the base code stayed red with this I7 (`shrunk`).
_N1219A_SUB = _NSG.format(rg="rg-net", name="nsg-subnet")
_N1219A_Q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")


def _n1219a_net() -> dict:
    ssh, https, out = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "allow-lateral-out"))
    n = _net(subnet_nsg=[_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)],
             web_nic={"policy": True},
             api_nic={"rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)], "policy": True},
             data_subnet=[_rule("allow-https", 100, https), _rule("allow-lateral-out", 100, out)])
    return {**n, "config": {"quarantine": True, "readable": True, "rg": "", "forensic": []},
            "data_primary": False, "data_shared": False, "tag_allow": ("AzureCloud", "Inbound", 105)}


_N1219A_RUN = (
    ("deleted_unknown_then_released", DB, DB, None, (1, "before-429")),
    ("time_passes",), ("time_passes",), ("time_passes",),
    ("address_reused", WEB1, WEB1, None, True, False, "rg-new", "batch", None, "Linux", True, None, "human_only"),
    ("time_passes",),
    ("customer_changes_subnet_nsg",
     "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/virtualnetworks/vnet-edge/subnets/edge", "off"),
    ("an_earlier_version_isolates_or_blocks", WEB2, WEB2, None, "block", 22),
    ("time_passes",), ("time_passes",), ("time_passes",), ("time_passes",), ("time_passes",),
    ("a_deny_made_a_group", WEB2, WEB2, None, "isolate", (_N1219A_Q, "glorfindel-quarantine-deny-out"), "source",
     "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody",
     "non_disruptive"),
    ("kept_at_the_lift", WEB2, WEB2, None, "release",
     (_N1219A_SUB, "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"),
     "/subscriptions/s/resourcegroups/rg-app2/providers/microsoft.network/networkinterfaces/web-nic", 0, 4, "rg-new",
     "batch", True),
    ("promoted_beside_a_turned_block", WEB2, WEB2, None, 22,
     (_N1219A_SUB, "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), False,
     "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/data",
     "rg-app1", "api", "Linux"),
    ("customer_changes_subnet_nsg",
     "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/virtualnetworks/vnet-hub/subnets/app",
     "replaced"),
    ("time_passes",), ("time_passes",),
    ("said_then_back_after_a_full_disk", "bypass", WEB2, WEB2, None, False, 22,
     (200, _NSG.format(rg="rg-net", name="nsg-subnet-b")), "allow-azurecloud"),
    ("time_passes",))
_N1219A_FOUND = {"run": _N1219A_RUN,
                 "shrunk": tuple(_N1219A_RUN[i] for i in (4, 7, 14, 15, 16, 19))}


@pytest.mark.parametrize("found", sorted(_N1219A_FOUND))
def test_n1219a_the_unblock_looks_on_the_nsg_of_its_perimeter_taken_off_the_subnet(monkeypatch, found):
    """N1219a (#2099), I7: a block entry promoted to a perimeter on the subnet's NSG, that NSG then taken off the
    subnet by the customer and the VM blocked again on the new one: the unblock reads the perimeter's NSG as one of
    the NSGs out of its sight (away.py, `entry_placements`) — the older version's pair of the VM's NIC there taken,
    or said with its name when unproven, never left behind a `unblocked`. Red on `origin/main` cabe5df1d: « I7: block
    rules of …/web left after unblock: ['nsg-subnet/glorfindel-block-192-31-196-7-web-web-nic-80ab3c', …-out] », both
    variants. Red under M4425."""
    _replay(monkeypatch, _n1219a_net(), *_N1219A_FOUND[found])


# INV17 (#2088), L1: the deep run of the night of 19/12 (run 50469785357, Linux slice 2, seed 798709393), on unmutated
# code (cabe5df1d). web of rg-app2 isolated by rules on nsg-tier, its inbound deny narrowed by someone to a group no one
# is in (ISO5): the NIC read uncovered, said; then its pair taken off by the test (the outbound deny held its traffic),
# said; acknowledged; put back as it was, during a full disk; taken off again — unsaid. The check said the NIC alone
# whether its deny was turned or its pair gone: « no worse than its card » (`iso_worse`), the VM open again in silence.
# The run's sequence as Hypothesis printed it (`run`), then three steps by removing steps while the base code stayed
# red with this L1 (`shrunk`). Red since v0.7.5 (the first with `a_deny_made_a_group`); the seed of #2088's first
# night (557504092) is INV15's cause, green on origin/main 82d116582.
_INV17_TIER = _NSG.format(rg="rg-net", name="nsg-tier")
_INV17_ASG = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody"


def _inv17_net() -> dict:
    ssh, out, lat = _tpl("allow-ssh", 100), _tpl("allow-lateral-out", 100), _tpl("deny-lateral-in", 130)
    return {"subnet_nsg": [ssh, out, lat], "edge_nsg": [ssh, lat], "tier_rules": [lat],
            "nics": {"web-nic": {"own": "tier", "rules": [ssh, out], "policy": True},
                     "db-nic-0": {"own": None, "rules": [ssh], "policy": False},
                     "db-nic-1": {"own": None, "rules": [ssh, lat], "policy": True},
                     "api-nic": {"own": "dedicated", "rules": [_tpl("allow-https", 100), lat], "policy": False}},
            "windows": None, "config": {"quarantine": False, "forensic": [], "rg": "", "readable": True},
            "legacy": None, "data_subnet": None, "data_primary": False, "data_shared": False, "tag_allow": None}


_INV17_RUN = (
    ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22,
     (_INV17_TIER, "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"), "non_disruptive"),
    ("release", WEB1, WEB1, None),
    ("perimeters_on_two_subnets",),
    ("operator_acknowledges", 0),
    ("perimeter_lifted_beside_a_block", WEB1, WEB1, (4, "before-429"), WEB2, True, WEB2, 22),
    ("orphan_sweep", ("nic.get", "always-429"), "human_only"),
    ("block_perimeter", WEB1, WEB1, None, True),
    ("a_deny_made_a_group", WEB2, WEB2, ("nic.get", "always-429"), "isolate",
     (_INV17_TIER, "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), "source", _INV17_ASG, "human_only"),
    ("access_changes", False), ("access_changes", False), ("access_changes", True),
    ("time_passes",),
    ("reassert_by_vm", "human_only", "human_only", "human_only", "human_only", "human_only", None),
    ("address_reused", WEB1, WEB1, None, False, 22, False, "rg-app1", "web", False),
    *(("time_passes",),) * 8,
    ("said_then_back_after_a_full_disk", "gone", WEB2, WEB2, None, True, (1, "from-full")))
_INV17_FOUND = {"run": _INV17_RUN, "shrunk": tuple(_INV17_RUN[i] for i in (7, 10, 22))}


@pytest.mark.parametrize("found", sorted(_INV17_FOUND))
def test_inv17_an_isolation_turned_then_taken_off_is_said_again(monkeypatch, found):
    """INV17 (#2088), L1: an isolation whose inbound deny someone turned into a group's (said: the NIC uncovered),
    its pair then taken off, acknowledged, put back as it was and taken off again: the check names the rules its
    state records gone beside the uncovered NIC (verify.py, `_recorded_gone`), worse than what still holds of its
    card — said again (`iso_worse`). Red on `origin/main` 82d116582, cabe5df1d and v0.7.5 to v0.8.9: « L1: the
    isolation of …/rg-app2/…/web vanished from Azure; the reassertion neither put it back nor said so », both
    variants. Red under M1585 and M1588."""
    _replay(monkeypatch, _inv17_net(), *_INV17_FOUND[found])


# INV16 (#2101), I3: the deep run of main of the night of 19/12 (run 50469785357, macOS, seed 383861705), on
# cabe5df1d — the oracle's, never the product's. Db--01 isolated by rules, the quarantine off (db-nic-1's pair on
# nsg-data, the data subnet's NSG), its state lost, then blocked: the block's pair of the same NIC written on nsg-data
# after the loss, its entry placing db-nic-1 there. The customer takes nsg-data off the data subnet. The teardown's
# release says `released` and leaves db-nic-1's isolation pair on nsg-data, an NSG that governs nothing and that
# nothing the release reads names — the block entry is the unblock's trace (RSM3's night above, M7571). The oracle
# read that pair in the release's reach because the block's rules beside it were written after the loss (`_loose`
# mixed the two kinds). The run's sequence as Hypothesis printed it (`run`), four steps of it still red on the base
# oracle (`shrunk`), and the same world in three steps written by hand (`by_hand`). The three steps red from
# 34f230c06 (#1059, 25/11: the step `customer_changes_subnet_nsg` and the oracle's line, together) to cabe5df1d —
# v0.6.8, v0.7.0, v0.8.0, v0.8.9 —; the step doesn't exist before it.
_INV16_DATA = _NSG.format(rg="rg-net", name="nsg-data")
_INV16_B1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/batch"
_INV16_B2 = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/batch"
_INV16_N0 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Network/networkSecurityGroups/nsg-db-nic-0"


def _inv16_net() -> dict:
    ssh, https, out, lat = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "allow-lateral-out", "deny-lateral-in"))
    n = _net(subnet_nsg=[_rule("allow-ssh", 100, ssh)],
             tier_rules=[_rule("allow-ssh", 100, ssh), _rule("deny-lateral-in", 130, lat)],
             web_nic={"rules": [_rule("allow-ssh", 100, ssh)]},
             db_nic_0={"own": "dedicated"},
             db_nic_1={"own": "dedicated", "rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out),
                                                     _rule("deny-lateral-in", 130, lat)]},
             api_nic={"rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)]},
             data_subnet=[_rule("allow-https", 1100, https), _rule("deny-lateral-in", 130, lat)])
    return {**n, "data_primary": False, "data_shared": False, "tag_allow": None}


_INV16_RUN = (
    ("block_turned_then_reasserted", WEB1, WEB1, None, "both", 22,
     (_SUBNET, "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459"), "non_disruptive"),
    ("access_changes", False),
    ("reset_from_azure", WEB1, WEB1, None),
    ("turned_perimeter_left_out", WEB1, WEB1, None, WEB2, WEB2, 22, True, True,
     "human_only", "human_only", "human_only", "human_only", (_SUBNET, "glorfindel-block-192-31-196-7"),
     *("human_only",) * 9),
    ("lose_everything", DB, DB, None, WEB1, "stop"),
    ("access_changes", False),
    ("deleted_released_by_the_cli", API, API, None, True, API, API, (15, "after-crash")),
    ("turned_then_address_reused", WEB2, WEB2, ("vm.get", "always-429"), None, "vm", None,
     (_SUBNET, "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"), "non_disruptive",
     True, False, "rg-app1", "batch", None, "Linux", False, "human_only"),
    ("reset_from_azure", WEB1, key(WEB1), (15, "after-429")),
    ("turned_then_address_reused", _INV16_B1, key(_INV16_B1), None, 22, "both", None,
     (_SUBNET, "glorfindel-block-192-31-196-7"), "non_disruptive", True, False, "rg-app2", "batch", _INV16_N0,
     "Linux", True, "non_disruptive", "non_disruptive"),
    ("deleted_released_by_the_cli", False, WEB2, key(WEB2), (10, "before-429")),
    ("block_after_a_login_seen", _INV16_B2, key(_INV16_B2), ("subnet.get", "always-429"), "v4", False, 22),
    ("lose_everything", WEB1, key(WEB1), ("vm.get", "always-429"), DB, "stop"),
    ("a_way_narrowed_then_turned", WEB1, WEB1, 22, True,
     (_SUBNET, "glorfindel-block-192-31-196-7-web-web-nic-eac6a0ca6f60403dd58999aa40946459-out"), "port",
     "non_disruptive"),
    ("guest_agent_held", False),
    ("deleted_released_by_the_cli", False, _INV16_B1, key(_INV16_B1), (7, "after-429")),
    ("unblock", _INV16_B2, key(_INV16_B2), ("nic.get", "always-429")),
    ("unblock", DB, DB, (3, "after-429")),
    ("lose_everything", _INV16_B2, key(_INV16_B2), ("vm.get", "always-429"), API, "reisolate+redeploy"),
    ("blocked_again_after_an_acknowledged_drift", DB, DB, None, None, WEB1, False, DB, 22, "non_disruptive"),
    ("config_changes", {"quarantine": False, "readable": True, "forensic": ["10.9.0.0/16"], "rg": "rg-sec"}, False),
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, (3, "before-crash"), 22, _INV16_B2, True, WEB1, None,
     "human_only"),
    ("block_after_a_login_seen", DB, key(DB), ("nic.get", "always-429"), "v4", False, 22),
    ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"),
    ("kept_at_the_lift", _INV16_B2, _INV16_B2, ("rule.list", "always-429"), "reset", True, "unblock", 22),
    ("reset_from_azure", WEB1, key(WEB1), None),
    ("a_way_narrowed_then_turned", DB, key(DB), None, False,
     (_INV16_DATA, "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07"), "port", "non_disruptive"),
    ("guest_agent_held", True),
    ("create_vm", "westeurope", "rg-new", "web", _INV16_N0, "Linux"))
_INV16_BY_HAND = (
    ("lose_everything", DB, DB, None, DB, "stop"),
    ("blocked_again_after_an_acknowledged_drift", DB, DB, None, None, WEB1, False, DB, 22, "non_disruptive"),
    ("customer_changes_subnet_nsg", _SUBNET_DATA, "off"))
_INV16_FOUND = {"run": _INV16_RUN,
                "shrunk": tuple(_INV16_RUN[i] for i in (4, 12, 19, 23)),
                "by_hand": _INV16_BY_HAND}


@pytest.mark.parametrize("found", sorted(_INV16_FOUND))
def test_inv16_a_block_written_after_the_loss_is_not_the_releases_trace(monkeypatch, found):
    """INV16 (#2101), I3: an isolation pair written before the state was lost, on an NSG then taken off its subnet,
    the block's pair of the same NIC written beside it after the loss: the release is judged on its own rules
    (`_loose`, `glorfindel-iso`) — the block's, fresh, never bring the isolation's back into its reach. Every variant
    red on `origin/main` 82d116582 and on cabe5df1d: « I3: release said released, …/Db--01 is not back to its design ».
    Red under M1365, M1366 and M1367 (`by_hand`; `shrunk` under M1365)."""
    _replay(monkeypatch, _inv16_net(), *_INV16_FOUND[found])


def _inv16_the_lift_is_judged_on_its_own_rules(m):
    """After the three steps: db-nic-1's isolation pair and block pair both on nsg-data, that NSG on no subnet any
    more, the state lost, the block entry placing db-nic-1 on nsg-data. The isolation pair, written before the loss,
    is out of the release's reach (the block's rules beside it change nothing); the block pair, its entry placing it
    there, stays in the unblock's (I7) — the unblock judged on every rule of ours, as before."""
    from glorfindel import actions

    from .test_invariants import _nic_hash
    mark = _nic_hash(_DB_NIC1)
    on = set(m.fake.nsgs[key(_INV16_DATA)]["rules"])
    assert {r for r in on if r.startswith("glorfindel-iso-db--01-") and mark in r}, f"the isolation pair: {on}"
    assert {r for r in on if r.startswith("glorfindel-block-") and mark in r}, f"the block pair: {on}"
    assert m.fake.subnets[key(_SUBNET_DATA)]["nsg"] is None and m._state(DB) is None
    entry = next(e for e in actions._load_block_entries(DB) if e.get("ip") == ATTACKER)
    assert {"nsg_rg": "rg-net", "nsg_name": "nsg-data"}.items() <= next(
        p for p in entry["placements"] if key(p["nic_id"]) == _DB_NIC1).items(), entry
    assert (key(_INV16_DATA), mark) in m._loose(DB, "iso"), "the isolation pair: out of the release's reach"
    assert (key(_INV16_DATA), mark) not in m._loose(DB, "block"), "the entry places db-nic-1 there: the unblock's reach"


def test_inv16_the_release_and_the_unblock_are_each_judged_on_their_reach(monkeypatch):
    """The oracle itself, on the hand-written world: the release's reach read on the isolation rules alone, the
    unblock's on every rule of ours. Red under M1365 (every rule of ours read for the release), M1366 (the block's
    read for it) and M1367 (the two kinds swapped)."""
    _night_25_11(monkeypatch, _inv16_net(), _INV16_BY_HAND, check=_inv16_the_lift_is_judged_on_its_own_rules)


# N1220b (#2105), I3: the scheduled Mutants run of main of 20/12 (run 50569957522, shard 8/14, seed 977682741), on
# d01d88439, on the code not mutated — the oracle's, never the product's. web (rg-app2) blocked on its own NSG, the
# `-out` deny's source made the application security group its NIC carries (ISO5, `a_deny_made_a_group`), then
# `kept_at_the_lift`: isolated, its NIC's address changed, the isolation's state and the block's entry lost, released.
# The release says `released` and is right: it lifted its isolation; the block's pair stays, as a block outlives a
# release. But the `-out` deny closes web's way out to the attacker by its group, read by no address, and the oracle's
# « a block stands » (`_block_rules_for`) read addresses alone: no block seen, the attacker's flows judged as
# designed, a true « released » failed I3. The run's sequence as Hypothesis printed it (`run`), three steps of it
# (`shrunk`) and the same world in three steps written by hand (`by_hand`). Red on d01d88439, 4818d3897 and v0.8.9;
# the teardown red on v0.8.0 too (its last step doesn't exist there): since ISO5 (c98bfa772, #1548, 03/12), where a
# side made a group came in.
_N1220B_WEB = _NSG.format(rg="rg-app2", name="nsg-web-nic")
_N1220B_TIER = _NSG.format(rg="rg-net", name="nsg-tier")
_N1220B_API1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"
_N1220B_GROUP = "/subscriptions/s/resourceGroups/{rg}/providers/Microsoft.Network/applicationSecurityGroups/{name}"
_N1220B_NOBODY = _N1220B_GROUP.format(rg="rg-net", name="asg-nobody")
_N1220B_ITS = _N1220B_GROUP.format(rg="rg-app2", name="asg-web-nic")
_N1220B_BLOCK = "glorfindel-block-192-31-196-7-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"
_N1220B_ISO = "glorfindel-iso-web-web-nic-02f385c8928d26d4248239ce6a9ddf29"


def _n1220b_net() -> dict:
    ssh, https, out, lat = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "allow-lateral-out", "deny-lateral-in"))
    n = _net(tier_rules=[_rule("allow-https", 110, https), _rule("allow-lateral-out", 120, out),
                         _rule("deny-lateral-in", 1300, lat)],
             web_nic={"own": "dedicated", "policy": True,
                      "rules": [_rule("allow-https", 100, https), _rule("allow-lateral-out", 1200, out),
                                _rule("deny-lateral-in", 1300, lat)]},
             db_nic_0={"policy": True, "rules": [_rule("allow-ssh", 101, ssh), _rule("deny-lateral-in", 1300, lat)]},
             db_nic_1={"rules": [_rule("allow-ssh", 101, ssh), _rule("allow-https", 110, https)]},
             api_nic={"own": "dedicated", "policy": True, "rules": [_rule("deny-lateral-in", 1300, lat)]})
    return {**n, "config": {**n["config"], "rg": "rg-sec"}, "data_primary": True, "data_shared": True,
            "tag_allow": None}


_N1220B_RUN = (
    ("an_earlier_version_isolates_or_blocks", WEB2, WEB2, ("nsg.get", "always-429"), "isolate"),
    ("graph_card_before_a_disappearance", DB, key(DB), ("nsg.get", "always-429"), False, "human_only", 22),
    ("access_changes", True),
    ("a_deny_made_a_group", WEB1, WEB1, ("rule.list", "always-429"), "isolate",
     (_N1220B_WEB, "glorfindel-iso-web-web-nic-80ab3c-out"), "destination", _N1220B_NOBODY, "non_disruptive"),
    ("interrupted_release", DB, DB, (4, "before-429"), 7, "after-crash", True, "non_disruptive", (4, "after-429")),
    ("block_perimeter", WEB1, WEB1, (2, "before-429"), True),
    ("a_way_narrowed_then_turned", WEB1, WEB1, 22),
    ("block_then_isolate", WEB2, key(WEB2), None, None, (13, "before-crash"), False, False),
    ("release_by_the_cli", API, key(API), None),
    ("customer_deletes_nsg", _N1220B_WEB),
    ("customer_changes_ip", _nic("rg-app1", "db-nic-1"), 0, 4),
    ("strip_quarantine_nsg",),
    ("access_changes", False),
    ("block_turned_then_reasserted", WEB2, key(WEB2), ("nsg.get", "always-429"), "vm", None,
     (_N1220B_WEB, _N1220B_BLOCK), "non_disruptive"),
    ("turned_perimeter_left_out", DB, DB, ("rule.list", "always-429")),
    ("block_perimeter", API, API, ("subnet.get", "always-429"), False),
    ("customer_adds_rule", _N1220B_TIER, "allow-https", 102),
    ("a_deny_made_a_group", API, key(API), None, "perimeter", (_N1220B_WEB, f"{_N1220B_BLOCK}-out"), "source",
     _N1220B_ITS, "human_only"),
    ("redeploy_nic", _nic("rg-app1", "db-nic-1")),
    ("kept_at_the_lift", WEB2, key(WEB2), None, "release", (_N1220B_WEB, _N1220B_ISO), _nic("rg-app2", "web-nic"), 0, 4,
     "rg-app1", "api", None, "Windows", True),
    ("guest_agent_held", False),
    ("deleted_unknown_then_released", _N1220B_API1, key(_N1220B_API1), (5, "after-429"), (4, "after-429")),
    ("recover",))
_N1220B_BY_HAND = (
    ("block", WEB2, WEB2, None, None),
    ("tamper_with_our_rule", "group", (_N1220B_WEB, f"{_N1220B_BLOCK}-out"), "source", _N1220B_ITS),
    ("kept_at_the_lift", WEB2, WEB2, None, "release", (_N1220B_WEB, _N1220B_ISO), _nic("rg-app2", "web-nic"), 0, 4,
     "rg-app1", "api", None, "Linux", True))
_N1220B_FOUND = {"run": _N1220B_RUN,
                 "shrunk": tuple(_N1220B_RUN[i] for i in (7, 17, 19)),
                 "by_hand": _N1220B_BY_HAND}


@pytest.mark.parametrize("found", sorted(_N1220B_FOUND))
def test_n1220b_a_block_held_by_its_group_outlives_the_release(monkeypatch, found):
    """N1220b (#2105), I3: a block whose `-out` deny holds the NIC by the group it carries, its entry lost, then a
    release that says `released`: the block stands (`_block_rules_for(…, groups=True)`), the attacker's flows it closes
    are no departure from the design. Every variant red on `origin/main` d01d88439: « I3: release said released,
    …/rg-app2/…/web is not back to its design ». Red under M3725 and M3726."""
    _replay(monkeypatch, _n1220b_net(), *_N1220B_FOUND[found])


def _n1220b_the_group_holds_the_nic(m):
    """After the three steps: web's address changed, the block's entry and the isolation's state lost, the
    isolation released. The block's inbound deny names web's old address (applies to it no more); its `-out` deny
    holds web-nic by its group alone. « A block stands » for the release's I3 reads it (`groups=True`); the other
    checks of a block (M3728) and the reset's I3 and U1 (`_released(…)` without `groups`), on the addresses alone,
    don't."""
    from glorfindel import actions

    nic = m.fake.nics[_nic("rg-app2", "web-nic")]
    rules = m.fake.nsgs[key(_N1220B_WEB)]["rules"]
    out = rules[f"{_N1220B_BLOCK}-out"]
    assert [g.id for g in out["source_application_security_groups"]] == [_N1220B_ITS], out
    assert not set(rules[_N1220B_BLOCK]["destination_address_prefixes"] or []) & set(nic["ips"]), nic["ips"]
    assert not actions._load_block_entries(WEB2) and m._state(WEB2) is None
    assert m._block_rules_for(WEB2, groups=True) == [f"{_N1220B_BLOCK}-out"]
    assert m._block_rules_for(WEB2) == [] and m._block_rules_for(WEB2, own=True) == []
    assert m._released(WEB2, own=True, groups=True), "the release lifted its isolation: the block outlives it"
    assert not m._released(WEB2, own=True), "the reset's and U1's view: the addresses alone"


def test_n1220b_a_rule_held_by_a_group_is_read_only_where_the_nic_carries_it(monkeypatch):
    """The oracle itself, on the hand-written world: a block deny of ours whose side someone made the NIC's own group
    applies to it for I3; one made a group no NIC carries (`asg-nobody`) is read nowhere — the flow it closed opens,
    as designed. Red under M3725 (« a block stands » on addresses alone), M3726 (groups never read), M3727 (any
    group read) and M3728 (groups read by the other checks of a block too)."""
    _night_25_11(monkeypatch, _n1220b_net(), _N1220B_BY_HAND, check=_n1220b_the_group_holds_the_nic)
    _night_25_11(monkeypatch, _n1220b_net(), (
        _N1220B_BY_HAND[0],
        ("tamper_with_our_rule", "group", (_N1220B_WEB, f"{_N1220B_BLOCK}-out"), "source", _N1220B_NOBODY),
        _N1220B_BY_HAND[2]), check=lambda m: (m._block_rules_for(WEB2, groups=True) == []
                                              and m._released(WEB2, own=True, groups=True)) or pytest.fail(
                                                  "asg-nobody read"))



def test_n1220b_a_reset_that_leaves_a_block_held_by_its_group_is_caught(monkeypatch):
    """The other side of the oracle's change (N1220b, review r1): the reset takes the blocks off too, so its I3
    never reads a side made a group (`_released(…, groups=False)`, the addresses alone, as before N1220b). web
    blocked, the source of its `-out` deny made the group its NIC carries, then `reset --from-azure`. Glorfindel's
    reset removes that rule (checked first, the real reset); then a reset made to leave it — the rule put back
    behind its `swept`, the entries emptied — is caught: « I3: reset --from-azure said swept ». Judged with
    `groups=True`, the block it should have taken off would excuse itself, and nothing else sees it (the eight
    invariants of the night, `_consistent`). Red under M3736."""
    from glorfindel import actions

    out_rule = f"{_N1220B_BLOCK}-out"

    def resets(m):
        rules = m.fake.nsgs[key(_N1220B_WEB)]["rules"]
        assert [g.id for g in rules[out_rule]["source_application_security_groups"]] == [_N1220B_ITS]
        m.reset_from_azure(data=Script(WEB2, WEB2, None))
        assert out_rule not in rules and not actions._load_block_entries(WEB2), "the real reset takes it off"

    def leaves_it(m):
        rules = m.fake.nsgs[key(_N1220B_WEB)]["rules"]
        kept = dict(rules[out_rule])
        sweep = m.connector.sweep_vm_rules

        def swept_but_left(rid, *a, **k):
            said = sweep(rid, *a, **k)
            rules[out_rule] = dict(kept)                   # left behind its « swept »: the defect probed
            for entry in actions._load_block_entries(WEB2):
                actions._clear_block_state(WEB2, entry["ip"])
            return said
        monkeypatch.setattr(m.connector, "sweep_vm_rules", swept_but_left)
        try:
            with pytest.raises(AssertionError, match="I3: reset --from-azure said swept"):
                m.reset_from_azure(data=Script(WEB2, WEB2, None))
        finally:
            monkeypatch.setattr(m.connector, "sweep_vm_rules", sweep)
            rules.pop(out_rule, None)                      # the world as the real reset leaves it, for the teardown

    _night_25_11(monkeypatch, _n1220b_net(), _N1220B_BY_HAND[:2], check=resets)
    _night_25_11(monkeypatch, _n1220b_net(), _N1220B_BY_HAND[:2], check=leaves_it)

# N1220b, the same seed's second find once the oracle read a block held by its group (#2105): Db--01's db-nic-1 in
# our quarantine, isolated again there — its pair written on the quarantine NSG it carried —, the state lost, then
# someone takes the quarantine off the NIC. The release, bare NIC: original read on our tag, nsg-tier put back,
# `released` said, the pair left on the quarantine NSG (release.py, `_sweep_isolation`'s bare branch, never in
# I3R's `left`). The product's; the oracle unchanged.
_N1220B_Q = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")


def _n1220b_quarantine_net() -> dict:
    https, out, lat = (_TEMPLATES[n] for n in ("allow-https", "allow-lateral-out", "deny-lateral-in"))
    two = [_rule("allow-https", 100, https), _rule("allow-lateral-out", 100, out)]
    n = _net(tier_rules=[_rule("allow-lateral-out", 100, out), _rule("deny-lateral-in", 130, lat)],
             web_nic={"rules": list(two)},
             db_nic_0={"own": "dedicated", "policy": True, "rules": list(two)},
             db_nic_1={"own": "tier", "rules": [_rule("allow-lateral-out", 100, out)]},
             api_nic={"policy": True, "rules": [*two, _rule("deny-lateral-in", 130, lat)]})
    return {**n, "data_primary": False, "data_shared": True, "tag_allow": None}


_H = "human_only"
_N1220B_Q_RUN = (
    ("reassert_by_vm", _H, _H, _H, _H, _H, None),
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, None, 22, WEB2, True, WEB1, 22, _H),
    ("a_deny_made_a_group", WEB1, WEB1, None, "isolate"),
    ("release", WEB1, WEB1, None),
    ("a_deny_made_a_group", WEB1, WEB1, None, "isolate"),
    ("block_turned_then_reasserted", WEB1, WEB1, None, "subnet", "non_disruptive"),
    ("config_changes", {"quarantine": True, "readable": True, "rg": "", "forensic": []}, True),
    ("customer_changes_ip", _nic("rg-app1", "db-nic-0"), 0, 4),
    ("block", WEB1, WEB1, ("nic.get", "always-429"), 22),
    ("quarantine_change_comes_back", DB, DB, None, False, False, "protocol", (_N1220B_Q, "glorfindel-quarantine-deny-in"),
     _H, "role removed", _N1220B_Q, 2, _H, _H, _H, (1, "from-full"), True, _H),
    ("said_then_back_after_a_full_disk", "bypass", WEB1, WEB1, None, False, 22),
    ("a_deny_made_a_group", WEB1, WEB1, None, "perimeter"),
    ("quarantine_altered_then_reasserted", WEB1, WEB1, None, False, True, _N1220B_Q, _H, "untagged", _N1220B_Q, 1,
     "non_disruptive"),
    ("a_deny_made_a_group", WEB1, WEB1, None, "block", 22),
    ("quarantine_change_comes_back", DB, DB, None, True, False, "protocol",
     (_N1220B_Q, "glorfindel-iso-db--01-db-nic-1-1226071a55648029598364adf7c4dd07"), _H, "no", _H, (1, "from-full"),
     False, _H),
    ("a_deny_made_a_group", WEB1, WEB1, None, "isolate",
     (_N1220B_Q, "glorfindel-iso-web-web-nic-eac6a0ca6f60403dd58999aa40946459-out"), "source", _N1220B_NOBODY,
     "non_disruptive"),
    ("someone_detaches_the_quarantine", _nic("rg-app1", "db-nic-1")),
    ("another_host_writes", WEB1, WEB1, None, "after-foreign", False),
    ("customer_removes_rule", _NSG.format(rg="rg-app1", name="nsg-db-nic-0"), "allow-https"))


@pytest.mark.parametrize("found", ["run", "shrunk"])
def test_n1220b_left_bare_its_pair_on_the_quarantine_goes_with_the_release(monkeypatch, found):
    """N1220b (#2105), I3 at the teardown's release: the sequence as Hypothesis printed it (« run »), and shrunk
    by hand to its five steps (config_changes, both quarantine_change_comes_back of Db--01, the one of web between,
    someone_detaches_the_quarantine). Red on `origin/main` d01d88439 and on N1220a's branch: « I3: release said
    released, …/Db--01 is not back to its design », db-nic-1's pair left on the quarantine NSG. The targeted test
    outside the machine: test_release_bare_nic.py. Red under M3729."""
    steps = _N1220B_Q_RUN if found == "run" else tuple(_N1220B_Q_RUN[i] for i in (6, 9, 12, 14, 16))
    _night_25_11(monkeypatch, _n1220b_quarantine_net(), steps)


# INV18 (#2123, #2118), I3: the night's Hypothesis base read by every CI py3.12 of 20/12 (cache
# invariants-db-50607445007-1, seed 286389391 at 500), case 3 of N1220b. Db--01 isolated, db-nic-0 in our quarantine
# of westeurope (rg-sec), db-nic-1 by rules (a policy refuses it an NSG); that quarantine NSG loses its tag, the
# non_disruptive reassertion isolates Db--01 again by rules — db-nic-0's pair written on the quarantine NSG it carries
# —, the tag comes back. Then the state lost, isolated again (a state naming db-nic-1's rules only), and a redeploy
# gives db-nic-0 its NSG back: the release said `released`, the pair left on our quarantine NSG — no state named
# it, and the release never looked there. Now it reads our quarantine NSG of the region (ours: by its name in our
# group, and its tag), the pair proven by its hash taken off. The product's; the oracle unchanged.
_INV18_QW = _NSG.format(rg="rg-sec", name="nsg-glorfindel-quarantine-westeurope")
_INV18_QN = _NSG.format(rg="rg-sec", name="nsg-glorfindel-quarantine-northeurope")


def _inv18_net() -> dict:
    ssh, https, out, lat = (_TEMPLATES[n] for n in ("allow-ssh", "allow-https", "allow-lateral-out", "deny-lateral-in"))
    n = _net(quarantine=True, quarantine_rg="rg-sec",
             tier_rules=[_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out),
                         _rule("deny-lateral-in", 130, lat)],
             data_subnet=[_rule("allow-lateral-out", 100, out), _rule("deny-lateral-in", 130, lat)],
             web_nic={"rules": [_rule("allow-ssh", 100, ssh)], "policy": True},
             db_nic_0={"own": "dedicated", "rules": [_rule("allow-ssh", 100, ssh), _rule("deny-lateral-in", 130, lat)]},
             db_nic_1={"rules": [_rule("allow-https", 100, https)], "policy": True},
             api_nic={"rules": [_rule("allow-ssh", 100, ssh), _rule("allow-lateral-out", 100, out)]})
    return {**n, "data_primary": True, "data_shared": False, "tag_allow": None}


_INV18_RUN = (
    ("customer_edits_rule", _NSG.format(rg="rg-app1", name="nsg-db-nic-0"), "allow-ssh",
     ("source_address_prefix", "10.9.0.0/16")),
    ("lose_everything", WEB1, WEB1, None, WEB1, _INV18_QW, "stop"),
    ("block_perimeter", WEB1, WEB1, None, True),
    ("guest_agent_held", True),
    ("graph_card_before_a_disappearance", WEB1, WEB1, None, False, _H, 22),
    ("another_host_writes", WEB1, WEB1, None, "after-foreign", True),
    ("quarantine_altered_then_reasserted", WEB1, WEB1, None, True, False, "protocol",
     (_INV18_QW, "glorfindel-quarantine-deny-in"), _H, "no"),
    ("quarantine_altered_then_reasserted", DB, DB, None, False, True, _INV18_QW, _H, "no"),
    ("block_perimeter", WEB1, WEB1, None, False),
    ("quarantine_change_comes_back", API, API, None, True, False, "protocol",
     (_INV18_QN, "glorfindel-quarantine-deny-in"), _H, "untagged", _INV18_QW, 2, "non_disruptive", _H, _H,
     (2, "from-full"), True, _H),
    ("lose_everything", WEB1, WEB1, None, WEB1, _INV18_QN, "stop"),
    ("said_then_back_after_a_full_disk", "bypass", WEB2, WEB2, ("subnet.get", "always-429"), False, None),
    ("lose_everything", DB, DB, (15, "after-429"), DB, _INV18_QN, "reisolate+redeploy"))


@pytest.mark.parametrize("found", ["run", "shrunk"])
def test_inv18_a_pair_left_on_our_quarantine_no_state_names_goes_with_the_release(monkeypatch, found):
    """INV18 (#2123, #2118), I3 at the teardown's release: the sequence as Hypothesis printed it (« run », the
    base's second failure; its first, 29 steps on the same net, ends the same way and passes too), and shrunk by
    hand to its three steps (Db--01's quarantine altered then reasserted, the tag lost and back under the
    non_disruptive reassertion, then the state lost, isolated again and redeployed). Red on N1220b's branch
    d0fbdffd4: « I3: release said released, …/Db--01 is not back to its design », db-nic-0's pair left on our
    quarantine NSG of westeurope. The targeted tests outside the machine: test_release_regional_quarantine.py."""
    steps = _INV18_RUN if found == "run" else tuple(_INV18_RUN[i] for i in (7, 9, 12))
    _night_25_11(monkeypatch, _inv18_net(), steps)


# N1228d (#2208), I3: the Mutants run of 26/12 (seed 651449843, unmutated code). Db--01 isolated by rules by an earlier
# version: the pairs of its two NICs on nsg-subnet, under names of 6 hex. The customer gives the subnet of db-nic-1
# another NSG: nsg-subnet governs db-nic-0 alone. The state lost, nothing proves the pair of db-nic-1 the VM's: the
# release leaves it, says it once with the command that takes it off, and says `released` — Jonathan's decision (07/12,
# ISO30, answer A). The oracle counted that pair as left without a word. The product's unchanged.
_N1228D_SUBNET = _NSG.format(rg="rg-net", name="nsg-subnet")
_N1228D_Q1 = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
_N1228D_QE = _NSG.format(rg="rg-edge", name="nsg-glorfindel-quarantine-northeurope")
_N1228D_DB1 = _NSG.format(rg="rg-app1", name="nsg-db-nic-1")
_N1228D_BATCH = "/subscriptions/s/resourceGroups/rg-app2/providers/Microsoft.Compute/virtualMachines/batch"
_N1228D_API1 = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/api"
_N1228D_DATA = "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/virtualnetworks/vnet-hub/subnets/data"


def _n1228d_net():
    r = _night_rule
    return {"subnet_nsg": [r("deny-lateral-in", 1300)], "edge_nsg": None, "tier_rules": [r("allow-https", 100)],
            "nics": {"web-nic": {"own": "tier", "rules": [r("allow-https", 100), r("deny-lateral-in", 1300)], "policy": False},
                     "db-nic-0": {"own": None, "rules": [r("allow-ssh", 1000), r("allow-https", 100), r("allow-lateral-out", 100), r("deny-lateral-in", 1300)], "policy": True},
                     "db-nic-1": {"own": "dedicated", "rules": [r("allow-ssh", 1000), r("allow-https", 100)], "policy": True},
                     "api-nic": {"own": None, "rules": [r("allow-lateral-out", 120), r("deny-lateral-in", 130)], "policy": False}},
            "windows": "Db--01", "config": {"forensic": ["192.31.196.7"], "quarantine": True, "rg": "", "readable": True},
            "legacy": None, "data_subnet": [r("allow-https", 100)], "data_primary": True, "data_shared": True, "tag_allow": None}


_N1228D_RUN = (
    ("customer_changes_subnet_nsg", "/subscriptions/s/resourcegroups/rg-edge/providers/microsoft.network/virtualnetworks/vnet-edge/subnets/edge", "back"),
    ("a_deny_made_a_group", DB, DB, (2, "after-429"), "perimeter", (_N1228D_SUBNET, "glorfindel-block-192-31-196-7-out"), "destination",
     "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody", "non_disruptive"),
    ("block", API, API, None, 22),
    ("someone_detaches_the_quarantine",),
    ("reassert", "non_disruptive", (6, "after-429")),
    ("an_earlier_version_isolates_or_blocks", DB, DB.lower(), (10, "before-429"), "isolate"),
    ("isolate", DB, DB, ("nsg.get", "always-429")),
    ("release_by_the_cli", WEB1, WEB1, ("subnet.get", "always-429")),
    ("a_hold_moved_under_it", DB, DB.lower(), ("nic.get", "always-429"), "gone", 22),
    ("guest_agent_held", False),
    ("isolate_two", DB, DB, None, API, API, ("rule.list", "always-429"), False),
    ("run_commands_end", True),
    ("create_vm", "westeurope", "rg-app1", "api", "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/networkSecurityGroups/nsg-tier", "Linux"),
    ("joins_an_old_isolation",),
    ("lose_everything", DB, DB.lower(), (13, "after-429"), WEB2, _N1228D_QE, "reisolate"),
    ("promoted_beside_a_turned_block", DB, DB, ("rule.list", "always-429"), None,
     (_N1228D_DB1, "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07-out"), False,
     "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/app", "rg-app2", "batch", "Windows"),
    ("deleted_unknown_then_released", WEB1, WEB1.lower(), None, ("rule.list", "always-429")),
    ("a_hold_moved_under_it", _N1228D_BATCH, _N1228D_BATCH, ("nic.get", "always-429"), "moved",
     (_N1228D_SUBNET, "glorfindel-iso-batch-batch-nic-5-194a53e3d1e8ed7ec33540849dedaeb6-out"), True),
    ("redeploy_nic", _nic("rg-app1", "db-nic-1")),
    ("verify", DB, DB, (13, "after-429")),
    ("a_deny_narrowed_at_its_source", _N1228D_BATCH, _N1228D_BATCH, ("rule.list", "always-429"), "block", 22,
     (_N1228D_SUBNET, "glorfindel-block-192-31-196-7-out"), "22", _H),
    ("customer_changes_subnet_nsg", _N1228D_DATA, "replaced"),
    ("quarantine_change_comes_back", DB, DB, (14, "after-crash"), True, False, "source",
     (_N1228D_Q1, "glorfindel-quarantine-deny-in"), "non_disruptive", "role removed"),
    ("create_vm", "westeurope", "rg-app2", "web"),
    ("an_old_isolations_vm_isolated_again",),
    ("customer_changes_ip", _nic("rg-app1", "db-nic-0"), 0, 20),
    ("block_turned_then_reasserted", _N1228D_API1, _N1228D_API1.lower(), None, "vm", 22,
     (_N1228D_DB1, "glorfindel-block-192-31-196-7-batch-194a53e3d1e8ed7ec33540849dedaeb6-out"), "non_disruptive"),
    ("verify", API, API.lower(), None),
    ("strip_quarantine_nsg", _N1228D_Q1),
)
_N1228D_SHRUNK = (("an_earlier_version_isolates_or_blocks", DB, DB, None, "isolate"),
                  ("customer_changes_subnet_nsg", _N1228D_DATA, "replaced"), ("lose_state", DB))


@pytest.mark.parametrize("found", ["run", "shrunk", "cut"])
def test_n1228d_an_older_name_of_the_other_nic_is_a_note_not_a_failure(monkeypatch, found):
    """N1228d (#2208): the sequence as Hypothesis printed it, shrunk to its three steps, and with the isolation cut by a
    crash before its state in place of the loss. Red on c4b75196f: « I3: release said released, …/Db--01 is not back
    to its design ». The product's side of the decision, outside the machine: test_older_names_mates.py."""
    cut = (("an_earlier_version_isolates_or_blocks", DB, DB, (4, "after-crash"), "isolate"), _N1228D_SHRUNK[1])
    _night_25_11(monkeypatch, _n1228d_net(), {"run": _N1228D_RUN, "shrunk": _N1228D_SHRUNK, "cut": cut}[found])


def _n1228d_world(monkeypatch):
    """The three steps, then db-nic-0's pair taken off by hand: only db-nic-1's is left, on nsg-subnet. By the fake's
    journal it was written before the state was lost. The two names."""
    invariant_env(monkeypatch)
    m = IsolationMachine()
    m.build(_n1228d_net())
    for rule, *draws in _N1228D_SHRUNK:
        getattr(m, rule)(data=Script(*draws))
    rules = m.fake.nsgs[key(_N1228D_SUBNET)]["rules"]
    for n in [n for n in rules if "-db-nic-0-" in n]:
        del rules[n]
    left = sorted(n for n in rules if n.startswith("glorfindel-iso-db--01-db-nic-1-"))
    assert len(left) == 2 and m._state(DB) is None, (left, m._state(DB))
    at = [i for i, e in enumerate(m.fake.journal) if e["op"] == "rule.write" and e["rule"] in left]
    assert len(at) == 2 and max(at) < m.state_lost_journal[key(DB)]
    return m, rules, left


@pytest.mark.parametrize("said", [True, False], ids=["said", "unsaid"])
@pytest.mark.parametrize("by", ["release", "reset_from_azure", "release_by_the_cli"])
def test_n1228d_the_lift_is_judged_once_the_rule_it_names_is_taken_off(monkeypatch, by, said):
    """Each lift of the machine: it says `released` (`swept`) and names the pair, the operator takes it off, I3 holds.
    The same lift, the pair not said: I3 fails, as before."""
    m, rules, left = _n1228d_world(monkeypatch)
    try:
        if not said:
            monkeypatch.setattr("glorfindel.providers.azure.older_names.mate_left", lambda *_a: "")
            with pytest.raises(AssertionError, match="I3: "):
                getattr(m, by)(data=Script(DB, DB, None))
            assert set(left) <= set(rules)
        else:
            getattr(m, by)(data=Script(DB, DB, None))
            assert not set(left) & set(rules)
    finally:
        for n in left:
            rules.pop(n, None)
        m.teardown()


@pytest.mark.parametrize("subnet", ["replaced", "off"])
@pytest.mark.parametrize("lift", ["release_isolation", "sweep_vm_rules"])
def test_n1228d_an_older_rule_of_a_nic_with_no_nsg_of_its_own_makes_the_lift_partial(monkeypatch, lift, subnet):
    """The product's side of what the oracle never lets off: db-nic-1 with no NSG of its own, another NSG on its subnet
    or none. Its older pair is looked for on every NSG (D80), said among what failed, never a note."""
    invariant_env(monkeypatch)
    net = _n1228d_net()
    net["nics"]["db-nic-1"]["own"] = None
    m = IsolationMachine()
    m.build(net)
    for rule, *draws in (_N1228D_SHRUNK[0], (*_N1228D_SHRUNK[1][:2], subnet), _N1228D_SHRUNK[2]):
        getattr(m, rule)(data=Script(*draws))
    out = getattr(m.connector, lift)(DB)
    assert out["status"].endswith("_partial") and not out.get("older_left"), out
    assert sum("-db-nic-1-" in s for s in out["failed"]) == 2, out
    m.teardown()


@pytest.mark.parametrize("why", ["the_note", "128_bits", "governs_its_nic", "recorded", "written_since",
                                 "no_nsg_of_its_own"])
def test_n1228d_the_oracle_takes_off_only_the_rule_the_decision_names(monkeypatch, why):
    """The oracle alone: a message that names a rule is not believed. Under our 128-bit mark, on the NSG that governs
    its NIC, recorded by the state before the lift, written after the loss, or of a NIC that carries no NSG of its
    own (the lift is partial for it, never a note): left there, and I3 fails."""
    from .test_invariants import _nic_hash
    m, rules, left = _n1228d_world(monkeypatch)
    nic, name, state = _nic("rg-app1", "db-nic-1"), left[0], None
    try:
        if why == "128_bits":
            old, name = name, f"glorfindel-iso-db--01-db-nic-1-{_nic_hash(nic)}"
            rules[name] = {**rules.pop(old), "name": name}
            for e in m.fake.journal:
                if e.get("rule") == old:
                    e["rule"] = name
        elif why == "governs_its_nic":
            m.fake.subnets[key(m.fake.nics[key(nic)]["subnet"])]["nsg"] = _N1228D_SUBNET
        elif why == "recorded":
            state = {"placements": [{"nsg_rg": "rg-net", "nsg_name": "nsg-subnet", "nic_id": nic, "rule_in": name}]}
        elif why == "written_since":
            m.fake.journal.append(next(dict(e) for e in m.fake.journal if e.get("rule") == name))
        elif why == "no_nsg_of_its_own":
            m.fake.nics[key(nic)]["nsg"] = None
        out = {"status": "released", "older_left": [
            f"left in place. If it is: az network nsg rule delete -g rg-net --nsg-name nsg-subnet -n {name}"]}
        taken = m._operator_takes_off_the_other_nics_older(DB, out, state)
        assert taken == ([name] if why == "the_note" else []), taken
        assert (name in rules) is (why != "the_note")
    finally:
        for n in [n for n in rules if "-db-nic-1-" in n]:
            rules.pop(n)
        m.teardown()


# N1224a (#2197), I3: the Mutants run of 24/12 (seed 464251803 at 1000, unmutated code). web of rg-app2, no NSG of its
# own, isolated in our quarantine NSG of its group; the configuration names rg-sec; that quarantine NSG loses its tag
# `managed-by` a moment and the reassertion isolates web again: our quarantine NSG, read without its tag, was taken for
# the NSG the NIC carried, and written as its original over « none ». The tag back, the release put web back on it,
# its sweep on it again, and said `released`: still cut off, the state cleared. Now a quarantine the state records for
# this NIC is never its original, nor one an earlier version wrote there. The product's; the oracle unchanged.
_N1224A_Q1 = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
_N1224A_Q2 = _NSG.format(rg="rg-app2", name="nsg-glorfindel-quarantine-westeurope")
_N1224A_QE = _NSG.format(rg="rg-edge", name="nsg-glorfindel-quarantine-northeurope")
_N1224A_API_NSG = _NSG.format(rg="rg-edge", name="nsg-api-nic")
_N1224A_BATCH = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/batch"


def _n1224a_net() -> dict:
    return {"subnet_nsg": None, "edge_nsg": None,
            "tier_rules": [_night_rule("allow-https", 100), _night_rule("deny-lateral-in", 130)],
            "nics": {"web-nic": {"own": None, "rules": [], "policy": False},
                     "db-nic-0": {"own": None, "rules": [_night_rule("allow-lateral-out", 100)], "policy": True},
                     "db-nic-1": {"own": "tier", "rules": [_night_rule("allow-https", 110)], "policy": True},
                     "api-nic": {"own": "dedicated", "rules": [_night_rule("allow-https", 110)], "policy": False}},
            "windows": "Db--01",
            "config": {"rg": "", "readable": True, "quarantine": True, "forensic": ["192.31.196.7"]},
            "legacy": ("api-nic", True),
            "data_subnet": [_night_rule("allow-https", 100), _night_rule("allow-lateral-out", 120)],
            "data_primary": False, "data_shared": True, "tag_allow": None}


_N1224A_RUN = (
    ("isolate", DB, DB, (2, "after-429")),
    ("a_deny_made_a_group", WEB1, WEB1.lower(), ("nic.get", "always-429"), "isolate",
     (_N1224A_Q1, "glorfindel-quarantine-deny-imds"), "destination",
     "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody", "non_disruptive"),
    ("customer_changes_ip", _nic("rg-app2", "web-nic"), 0, 4),
    ("isolate", WEB2, WEB2, None),
    ("address_reused", DB, DB, (12, "after-429"), False, None, True, "rg-app2", "web", False),
    ("terraform_apply", _NSG.format(rg="rg-net", name="nsg-tier")),
    ("customer_edits_rule", _NSG.format(rg="rg-net", name="nsg-data"), "allow-lateral-out",
     ("destination_port_range", "*")),
    ("block_after_a_login_seen", WEB2, WEB2.lower(), ("nsg.get", "always-429"), "mapped", True, None),
    ("isolate_two", WEB2, WEB2, None, WEB1, WEB1, None, False),
    ("quarantine_altered_then_reasserted", API, API.lower(), (7, "after-429"), False, True, _N1224A_Q2, _H, "no"),
    ("bare_with_an_unknown_original", API, API, ("nic.get", "always-429"), _nic("rg-edge", "api-nic"),
     "release twice"),
    ("isolate", WEB2, WEB2, ("vm.get", "always-429")),
    ("customer_changes_subnet_nsg",
     "/subscriptions/s/resourcegroups/rg-net/providers/microsoft.network/virtualnetworks/vnet-hub/subnets/data",
     "off"),
    ("reassert", _H, None),
    ("reset_from_azure", API, API, ("nsg.get", "always-429")),
    ("run_commands_end", True),
    ("joins_an_old_isolation", _N1224A_API_NSG, "rg-app1", "batch", "Linux", False, True, _N1224A_BATCH.lower()),
    ("another_subscription", WEB2, "release"),
    ("reassert_by_vm", "non_disruptive", "non_disruptive", "busy", "non_disruptive", _H, ("nic.get", "always-429")),
    ("promoted_beside_a_turned_block", WEB1, WEB1.lower(), ("nic.get", "always-429"), None),
    ("config_changes", {"readable": True, "forensic": ["10.9.0.0/16"], "quarantine": False, "rg": "rg-sec"}, True),
    ("an_old_isolations_vm_isolated_again",),
    ("joins_an_old_isolation", _N1224A_API_NSG, "rg-app1", "batch"),
    ("quarantine_altered_then_reasserted", API, API, (7, "before-crash"), False, False, "protocol",
     (_N1224A_QE, "glorfindel-quarantine-deny-in"), _H, "untagged", _N1224A_Q2, 2, "non_disruptive", "non_disruptive"),
    ("guest_agent_held", False),
    ("guest_agent_held", False),
    ("blocked_again_after_an_acknowledged_drift", WEB1, WEB1, ("nic.get", "always-429"), 22, WEB2, True, WEB1.lower(), 22,
     _H),
    ("graph_card_before_a_disappearance", _N1224A_BATCH, _N1224A_BATCH, ("rule.list", "always-429"), True, _H),
)


@pytest.mark.parametrize("found", ["run", "shrunk"])
def test_n1224a_our_quarantine_without_its_tag_is_never_taken_for_the_original(monkeypatch, found):
    """N1224a (#2197), I3 at the teardown's release: the sequence as Hypothesis printed it (« run », its `recover`
    left out: it draws nothing, and the failure is the same without it), and shrunk by hand to its six steps. Red on
    `origin/main` 9edf94c57: « I3: release said released, …/rg-app2/…/web is not back to its design », web-nic on our
    quarantine NSG of rg-app2. The targeted tests outside the machine: test_quarantine_never_an_original.py."""
    steps = _N1224A_RUN if found == "run" else tuple(_N1224A_RUN[i] for i in (8, 9, 16, 20, 22, 23))
    _night_25_11(monkeypatch, _n1224a_net(), steps)


# N1228a (#2205), L1: the deep run of 25/12 (macOS). web of rg-app1 blocked on its subnet and for itself, its own
# rules on a former address: said, « no longer blocked on web-nic ». Then the perimeter pair, intact at that pass, is
# narrowed to port 22; the operator acknowledges the card; batch of rg-app1 blocked on the same subnet writes the pair
# again. What is gone is what the card said, nothing more: the reassertion is rightly silent. The oracle read « gone at
# the ack, written since » of a rule no card had said gone. The run needs batch's entry read before web's (the listing
# of a directory: macOS), or web's is said for another reason: the order is given here.
_N1228A_SUB, _N1228A_PAIR = _NSG.format(rg="rg-net", name="nsg-subnet"), "glorfindel-block-192-31-196-7"
_N1228A_W1, _N1228A_W2 = "eac6a0ca6f60403dd58999aa40946459", "02f385c8928d26d4248239ce6a9ddf29"
_N1228A_BATCH = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/batch"
_N1228A_DATA = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/virtualNetworks/vnet-hub/subnets/data"


def _n1228a_net() -> dict:
    https, out, lateral = (_night_rule("allow-https", 100), _night_rule("allow-lateral-out", 100),
                           _night_rule("deny-lateral-in", 130))
    ssh = _night_rule("allow-ssh", 100)
    return {"subnet_nsg": [https, out], "edge_nsg": None, "tier_rules": [https, lateral],
            "nics": {"web-nic": {"own": None, "rules": [https, out, lateral], "policy": False},
                     "db-nic-0": {"own": "dedicated", "rules": [ssh, lateral], "policy": False},
                     "db-nic-1": {"own": "tier", "rules": [out, lateral], "policy": False},
                     "api-nic": {"own": None, "rules": [ssh, out], "policy": False}},
            "windows": None, "config": {"quarantine": False, "readable": True, "rg": "", "forensic": []},
            "legacy": None, "data_subnet": [https, out], "data_primary": False, "data_shared": False,
            "tag_allow": None}


_N1228A_RUN = (
    ("operator_acknowledges", 0), ("operator_acknowledges", 0),
    ("redeploy_nic", _nic("rg-app1", "db-nic-0")),
    ("someone_logs_in", WEB1, "192.31.196.7", "v4"),
    ("customer_edits_rule", _NSG.format(rg="rg-app1", name="nsg-db-nic-0"), "allow-ssh",
     ("source_address_prefix", "10.9.0.0/16")),
    ("block_turned_then_reasserted", API, API, None, "both", 22, "non_disruptive"),
    ("kept_at_the_lift", WEB1, WEB1, None, "unblock", 22, (_N1228A_SUB, f"{_N1228A_PAIR}-web-web-nic-{_N1228A_W1}"),
     _nic("rg-app1", "web-nic"), 0, 4, "rg-app2", "batch", None, "Linux", True),
    ("promoted_beside_a_turned_block", WEB1, WEB1, None, 22,
     (_N1228A_SUB, f"{_N1228A_PAIR}-web-web-nic-b-{_N1228A_W1}"), True, 0, 4, _N1228A_DATA, "rg-app1", "api", "Linux"),
    ("quarantine_change_comes_back", WEB1, WEB1, None, False, False, _H, "no"),
    ("tamper_with_our_rule", "port", (_N1228A_SUB, _N1228A_PAIR)),
    ("operator_acknowledges", 0),
    ("kept_at_the_lift", WEB2, WEB2, None, "unblock", 22, (_N1228A_SUB, f"{_N1228A_PAIR}-web-web-nic-{_N1228A_W2}"),
     _nic("rg-app2", "web-nic"), 0, 4, "rg-app1", "batch", None, "Linux", False),
    ("a_hold_moved_under_it", WEB1, WEB1, None, "address", 22, _nic("rg-app1", "web-nic"), 0, 4),
    ("create_vm", "westeurope"),
    ("a_deny_narrowed_at_its_source", _N1228A_BATCH, _N1228A_BATCH, (1, "before-429"), "perimeter",
     (_N1228A_SUB, f"{_N1228A_PAIR}-out"), "1024-65535", "non_disruptive"),
)


@pytest.mark.parametrize("first", [_N1228A_BATCH, WEB1], ids=["batch_first", "web_first"])
@pytest.mark.parametrize("found", ["run", "shrunk", "raced"])
def test_n1228a_a_rule_no_card_said_gone_never_ends_an_acknowledged_episode(monkeypatch, found, first):
    """N1228a (#2205): the sequence as Hypothesis printed it, and shrunk to its seven steps, in the two orders the
    entries can be read; and with two reassertions at once, the last pass before the pair is narrowed. Red with
    batch's first: « L1: the block on …/rg-app1/…/web vanished from Azure »."""
    from glorfindel import actions
    listed = actions.active_blocks
    monkeypatch.setattr(actions, "active_blocks", lambda: sorted(listed(), key=lambda b: key(b["resource_id"]) != key(first)))
    steps = _N1228A_RUN if found == "run" else tuple(_N1228A_RUN[i] for i in (6, 7, 8, 9, 10, 11, 14))
    if found == "raced":
        steps = (*steps[:3], ("concurrently", WEB1, "reassert", 1, "reassert", "human_only", 0), *steps[3:])
    _night_25_11(monkeypatch, _n1228a_net(), steps)


@pytest.mark.parametrize("since", ["written", "written, gone again", "said gone, written", "a pass under a fault, written",
                                   "said gone, back, the pass skipped, written"])
def test_n1228a_the_oracle_lets_off_only_a_rule_intact_at_the_pass_and_now(monkeypatch, since):
    """The oracle alone, on web of rg-app2 blocked on its subnet and for itself, its own rules turned, said and
    acknowledged. The pair's inbound rule, intact at the pass, turned before the acknowledgement, written since: holding,
    the acknowledgement stands; gone again, it does not. Said gone by the card, written since: it does not (L1E, L1G).
    Nor when the last pass tells nothing of the rule: played under a fault, or the VM skipped, another writer holding
    its lock. Then a reassertion that says nothing: L1 falls wherever the acknowledgement does not stand."""
    import shutil

    from glorfindel import escalations, reassert
    m = _merged_world(monkeypatch, _net(subnet_nsg=[]))
    try:
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        for n in (_WEB2_BLOCK, f"{_WEB2_BLOCK}-out"):
            rules[n]["access"] = "Allow"
        if since.startswith("said"):
            rules[_PERIMETER]["access"] = "Allow"
        m.reassert(Script("human_only", None))
        assert len(_cards(m)) == 1
        if "skipped" in since:
            assert _PERIMETER in _cards(m)[0].replace(f"{_PERIMETER}-", "")      # the card names the pair's rule
            rules[_PERIMETER]["access"] = "Deny"
            assert m._pass_by_vm(Script("human_only"), fixed={v: "busy" if v == WEB2 else "human_only" for v in m.live},
                                 fault=None) == {"web"}
        rules[_PERIMETER]["access"] = "Allow"
        if "fault" in since:
            m.reassert(Script("human_only", (15, "before-429")))
        for e in escalations.pending():
            escalations.resolve(e["id"])
        m.acked_drift = {WEB2: m._block_rules_now(WEB2)}
        m._acked_at(WEB2)
        assert m._ack_holds(WEB2)
        rules[_PERIMETER]["access"] = "Deny"
        m.fake.journal.append({"op": "rule.write", "nsg": key(_SUBNET), "rule": _PERIMETER})
        if since.endswith("again"):
            rules[_PERIMETER]["access"] = "Allow"
        assert m._ack_holds(WEB2) is (since == "written")
        monkeypatch.setattr(reassert, "reassert_pass", lambda *_a, **_k: [])
        if since == "written":
            m.reassert(Script("human_only", None))
        else:
            with pytest.raises(AssertionError, match="^L1: the block on .*/rg-app2/.*/web vanished from Azure"):
                m.reassert(Script("human_only", None))
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


@pytest.mark.parametrize("case", ["intact all along", "narrowed before", "written meanwhile", "nothing noted before"],
                         ids=lambda case: case.replace(" ", "_"))
def test_n1228a_a_pass_in_a_race_leaves_only_what_it_can_only_have_read_intact(monkeypatch, case):
    """The review of #2210: a reassertion played beside another operation left the pass before's reading as it was. web
    of rg-app2 blocked on its subnet and for itself, one of the two narrowed and said; then the race, then a rule of the
    other narrowed, the acknowledgement, that rule whole again. Intact all along: the acknowledgement stands. Narrowed
    before the race, the card said it gone: L1 falls on a silent reassertion. So it does when the race wrote the rule,
    or when the pass before noted nothing (played under a fault): what the pass read is unknown. Never a rule noted
    that was not before the race."""
    import copy
    import shutil

    from glorfindel import escalations, reassert
    from .invariant_hold import INTACT
    m = _merged_world(monkeypatch, _net(subnet_nsg=[]))
    try:
        rules = m.fake.nsgs[key(_SUBNET)]["rules"]
        own, pair = (_WEB2_BLOCK, f"{_WEB2_BLOCK}-out"), (_PERIMETER, f"{_PERIMETER}-out")
        said, rule = (pair, own[0]) if case == "written meanwhile" else (own, pair[0])
        whole = copy.deepcopy(rules[rule])

        def narrow(*names):
            for n in names:
                m.tamper_with_our_rule(Script("port", (key(_SUBNET), n)))
                assert rules[n]["destination_port_range"] == "22"

        narrow(*said)
        m.reassert(Script("human_only", (15, "before-429") if case == "nothing noted before" else None))
        if case == "narrowed before":
            narrow(rule)
        noted = {(vm, k) for vm, hold in m.passed_hold.items() for k, state in hold.items() if state == INTACT}
        assert bool(noted) is (case != "nothing noted before"), noted
        at = len(m.fake.journal)
        m.concurrently(Script(WEB2, "reassert", 1, "block" if case == "written meanwhile" else "reassert", "human_only", 7))
        wrote = (key(_SUBNET), rule) in {(e.get("nsg"), e.get("rule")) for e in m.fake.journal[at:]}
        assert wrote is (case == "written meanwhile")
        assert {(vm, k) for vm, hold in m.passed_hold.items() for k in hold} <= noted
        if case == "narrowed before":
            assert any(rule in c.replace(f"{rule}-", "") for c in _cards(m)), _cards(m)      # the race's card names it
        else:
            assert rules[rule] == whole
            narrow(rule)
        for e in escalations.pending():
            escalations.resolve(e["id"])
        m.acked_drift = {WEB2: m._block_rules_now(WEB2)}
        m._acked_at(WEB2)
        rules[rule] = whole
        m.fake.journal.append({"op": "rule.write", "nsg": key(_SUBNET), "rule": rule})
        assert m._ack_holds(WEB2) is (case == "intact all along")
        monkeypatch.setattr(reassert, "reassert_pass", lambda *_a, **_k: [])
        if case == "intact all along":
            m.reassert(Script("human_only", None))
        else:
            with pytest.raises(AssertionError, match="^L1: the block on .*/rg-app2/.*/web vanished from Azure"):
                m.reassert(Script("human_only", None))
    finally:
        shutil.rmtree(m.home, ignore_errors=True)


# ── N1228c (#2207): a lift cut off while it prepares the probation has started nothing (I9) ────

_N1228C_NIC = _nic("rg-app1", "db-nic-0")
_N1228C_NET = {**_net(db_nic_0={"own": "tier"}, data_subnet=[_night_rule("allow-ssh", 150)]),
               "config": {"quarantine": False, "rg": "", "forensic": ["10.9.0.0/16"], "readable": True}}


@pytest.mark.parametrize("cut", [3, 4, 6, 7])
def test_n1228c_a_lift_cut_off_at_the_probations_ports_leaves_the_isolation_kept(monkeypatch, cut):
    """N1228c, the planned mutants run of 25/12 on unmutated code: « I9: the reassertion isolated …/Db--01 again
    mid-release », its 20 steps shrunk by hand to four. `glorfindel release` crashes at its n-th write. 3, 4: only
    the probation's ports rule was written (LEV4 §7.5), every deny still there: the lift is not started, and once the
    customer changes the NIC's address the reassertion puts the isolation back on it. 6, 7: a deny is taken off, the
    lift is under way and the reassertion leaves it alone. Told by the journal of the API, never the code's marks."""
    started, seen = cut >= 6, {}

    def journal(m, fn, name):
        at = len(m.fake.journal)
        fn()
        seen[name] = [(e["op"], e["rule"].split("-")[1]) for e in m.fake.journal[at:] if "rule" in e]

    def check(m):
        journal(m, lambda: m.release_by_the_cli(data=Script(DB, DB, (cut, "after-crash"))), "release")
        assert (("rule.delete", "iso") in seen["release"]) is started, seen
        assert ("rule.write", "probation") in seen["release"], seen
        assert (DB in m.releasing) is started
        m.customer_changes_ip(data=Script(_N1228C_NIC, 0, 4))
        journal(m, lambda: m.reassert(data=Script("non_disruptive", None)), "reassert")
        assert (("rule.write", "iso") in seen["reassert"]) is not started, seen

    _night_25_11(monkeypatch, _N1228C_NET, [("isolate", DB, DB, None)], check)


@pytest.mark.parametrize("lift", ["a deny taken off", "a NIC taken out", "a deny turned", "under way, then the ports",
                                  "the ports, not cut off"])
def test_n1228c_the_oracle_still_refuses_an_isolation_put_back_mid_release(monkeypatch, lift):
    """The oracle alone, under a real defect: a reassertion that puts Db--01's isolation back as it was before the lift.
    The lift wrote the probation's ports rule and more — a deny taken off, a NIC taken out of our quarantine, a deny
    turned into an allow —, or the ports rule alone on a lift already under way, or without being cut off: started,
    I9 falls. N1228c lets off nothing but a lift cut off at its ports rule."""
    import copy

    from glorfindel import reassert
    net = {**_N1228C_NET, "config": {**_N1228C_NET["config"], "quarantine": lift == "a NIC taken out"}}

    def check(m):
        fake = m.fake
        isolated = copy.deepcopy((fake.nsgs, {k: n["nsg"] for k, n in fake.nics.items()}))
        whole = m._footprint(DB)

        def a_deny():
            return next((g, r) for g, n in fake.nsgs.items() for r in n["rules"] if r.startswith("glorfindel-iso"))

        def by_hand():
            nsg, rule = a_deny()
            wrote = {"op": "rule.write", "nsg": nsg, "existed": True, "authored": True}
            fake.journal.append({**wrote, "rule": "glorfindel-probation-db"})
            if lift == "a deny turned":
                fake.nsgs[nsg]["rules"][rule]["access"] = "Allow"
                fake.journal.append({**wrote, "rule": rule})
                raise TimeoutError("cut off")
            return {"status": "release_partial"}

        if lift in ("a deny turned", "the ports, not cut off"):
            m._release(DB, DB, None, call=by_hand)
        else:
            m.release_by_the_cli(data=Script(DB, DB, (6, "after-crash")))
        if lift == "under way, then the ports":
            at = len(fake.journal)
            m.release_by_the_cli(data=Script(DB, DB, (3, "after-crash")))
            assert [e["rule"].split("-")[1] for e in fake.journal[at:]] == ["probation"]
        if lift == "the ports, not cut off":
            nsg, rule = a_deny()                     # by another hand: what the pass puts back
            del fake.nsgs[nsg]["rules"][rule]
        assert DB in m.releasing and m._footprint(DB) < whole

        def put_back(*_a, **_k):
            for g, n in isolated[0].items():
                fake.nsgs[g]["rules"].update(copy.deepcopy(n["rules"]))
            for k, nsg in isolated[1].items():
                fake.nics[k]["nsg"] = nsg
            return []

        monkeypatch.setattr(reassert, "reassert_pass", put_back)
        with pytest.raises(AssertionError, match="^I9: the reassertion isolated .*/Db--01 again mid-release"):
            m.reassert(data=Script("non_disruptive", None))

    _night_25_11(monkeypatch, net, [("isolate", DB, DB, None)], check)


# N1228b (#2206), I3: the deep run of 27/12 (seed 687766040, unmutated code). api of rg-edge, no NSG of its own,
# blocked for itself and on its subnet, both pairs on nsg-edge; its own `-out`, aimed at a group nobody is in, is
# turned into an allow before the perimeter's: Azure applies it to the group's members only, the perimeter still cuts
# the IP off. The check took it for one that covers api-nic, read the perimeter « no », and the reassertion's card said
# the IP no longer blocked on api-nic. Now an allow by group before the perimeter is « not known », never « no longer
# blocked » nor held. The product's; the oracle, the machine and the fake unchanged.
_N1228B_EDGE = _NSG.format(rg="rg-edge", name="nsg-edge")
_N1228B_Q1 = _NSG.format(rg="rg-app1", name="nsg-glorfindel-quarantine-westeurope")
_N1228B_Q2 = _NSG.format(rg="rg-app2", name="nsg-glorfindel-quarantine-westeurope")
_N1228B_OWN = "glorfindel-block-192-31-196-7-api-api-nic-52b92bd666d22061a692e8a8d952ab5e"
_N1228B_NOBODY = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network/applicationSecurityGroups/asg-nobody"


def _n1228b_net() -> dict:
    tier = [_night_rule("allow-ssh", 100), _night_rule("allow-lateral-out", 100), _night_rule("deny-lateral-in", 130)]
    return {"subnet_nsg": None, "edge_nsg": [_night_rule("deny-lateral-in", 130)],
            "tier_rules": [_night_rule("allow-https", 100), *tier[1:]],
            "nics": {"web-nic": {"own": None, "rules": [_night_rule("allow-https", 100)], "policy": False},
                     "db-nic-0": {"own": "tier", "rules": tier, "policy": False},
                     "db-nic-1": {"own": "tier", "rules": list(tier), "policy": False},
                     "api-nic": {"own": None, "rules": [_night_rule("allow-ssh", 100)], "policy": False}},
            "windows": None, "config": {"rg": "", "readable": True, "quarantine": True, "forensic": []},
            "legacy": None, "data_subnet": None, "data_primary": True, "data_shared": False, "tag_allow": None}


_N1228B_RUN = (
    ("said_then_back_after_a_full_disk", "unreadable state", _H, False, _H, (4, "from-full"), _H),
    ("a_way_narrowed_then_turned", API, API, 22, True, (_N1228B_EDGE, f"{_N1228B_OWN}-out"), "port",
     "non_disruptive"),
    ("an_old_isolations_vm_goes_away",),
    ("customer_changes_ip", _nic("rg-edge", "api-nic"), 0, 4),
    ("perimeters_on_two_subnets",),
    ("block_then_isolate", DB, DB, ("nsg.get", "always-429"), None, None, True, _N1228B_Q1, False),
    ("block_turned_then_reasserted", WEB2, WEB2, ("vm.get", "always-429"), "both", 22, (_N1228B_EDGE, _N1228B_OWN),
     "non_disruptive"),
    ("tamper_with_our_rule", "protocol", (_N1228B_Q1, "glorfindel-quarantine-deny-in")),
    ("redeploy_nic", _nic("rg-app1", "db-nic-1")),
    ("deleted_unknown_then_released", WEB2, WEB2, None, ("nic.get", "always-429")),
    ("a_way_narrowed_then_turned", DB, DB.lower(), 22, True, (_NSG.format(rg="rg-net", name="nsg-tier"),
     "glorfindel-block-192-31-196-7-db--01-1226071a55648029598364adf7c4dd07-out"), "port", "non_disruptive"),
    ("customer_deletes_nsg", _N1228B_EDGE),
    ("interrupted_release", API, API.lower(), (4, "after-crash"), 8, "after-crash", False),
    ("bare_with_an_unknown_original", API, API.lower(), ("vm.get", "always-429"), _nic("rg-edge", "api-nic"),
     "release twice"),
    ("tamper_with_our_rule", "source", (_N1228B_Q2, "glorfindel-quarantine-deny-dns")),
    ("taken_up_by_its_lowercase_id", DB, "block", None, "non_disruptive", DB, 22, _H, _H),
    ("an_old_isolations_vm_goes_away",),
    ("block_then_isolate", DB, DB.lower(), ("nsg.get", "always-429"), None, (15, "after-crash"), False, True),
    ("access_changes", True),
    ("redeploy_nic", _nic("rg-app1", "db-nic-0")),
    ("a_deny_made_a_group", API, API, ("subnet.get", "always-429"), "perimeter", (_N1228B_EDGE, f"{_N1228B_OWN}-out"),
     "source", _N1228B_NOBODY, _H),
    ("blocked_again_after_an_acknowledged_drift", DB, DB, None, 22, WEB1, False, DB, 22, "non_disruptive"),
    ("redeploy_nic", _nic("rg-app1", "web-nic")),
    ("block_turned_then_reasserted", DB, DB, None, "both", None, (_N1228B_EDGE, f"{_N1228B_OWN}-out"), _H),
)


@pytest.mark.parametrize("found", ["run", "shrunk"])
def test_n1228b_an_allow_of_a_group_before_the_perimeter_is_never_read_as_opening_the_nic(monkeypatch, found):
    """N1228b (#2206), I3 at the reassertion: the sequence as Hypothesis printed it (« run »), and shrunk to three
    steps. Red on `origin/main` c4b75196f, on v0.8.12 and, shrunk, on v0.7.5: « the reassertion said 192.31.196.7 no
    longer blocked on …/rg-edge/…/api (['api-nic']); our perimeter block still cuts it off ». The targeted tests
    outside the machine: test_perimeter_behind_a_group.py."""
    steps = _N1228B_RUN if found == "run" else tuple(_N1228B_RUN[i] for i in (1, 20, 23))
    _night_25_11(monkeypatch, _n1228b_net(), steps)
