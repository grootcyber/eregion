"""RSM3b (#1329): the subnet a perimeter block protects, noted when it is laid, and the pair judged against it
(docs/design/reaffirmation.md §2.3, E7; docs/azure.md). On the invariant machine's fake Azure (hermetic, no
call to Azure).

RSM3's criterion — « the pair's NSG still governs a NIC of the VM » — read a pair held while one of the VM's
NICs stayed behind its NSG on another subnet: one NSG on two subnets (app and data), Db--01 with a NIC on each,
the NSG taken off app alone. The check said `True`, the pass said nothing, and web of rg-app1, on app, was
reached (the review of RSM3, 25/11). The pair is now gone once its NSG is no longer on the subnet its entry
notes (`perimeter_subnet`); an entry of an earlier version, without it, keeps RSM3's criterion.
"""
from __future__ import annotations

import pytest

from .fake_azure import ATTACKER, key, subnet_id
from .test_invariant_regressions import _NSG, DB, WEB1, Script, _net
from .test_invariants import _CURRENT, IsolationMachine, invariant_env
from .test_reassert_gone import _cards, _pass


@pytest.fixture
def machine(monkeypatch):
    """The machine's world, built for one test (as `test_reassert_gone.py`'s), torn down after it."""
    invariant_env(monkeypatch)
    made = []

    def make(net, mode="human_only"):
        m = IsolationMachine()
        made.append(m)
        m.build(net)
        _CURRENT.mode = mode
        return m
    yield make
    for m in made:
        m.teardown()


_APP = key(subnet_id("rg-net", "vnet-hub", "app"))
_DATA = key(subnet_id("rg-net", "vnet-hub", "data"))
_SUBNET_NSG = _NSG.format(rg="rg-net", name="nsg-subnet")


def _shared(**nics) -> dict:
    """nsg-subnet on app and on data; Db--01's NICs on app (the primary) and on data, each behind its own NSG
    (its own block holds there, the check reads the VM held)."""
    own = {"db_nic_0": {"own": "dedicated"}, "db_nic_1": {"own": "dedicated"}, **nics}
    return {**_net(subnet_nsg=[], data_subnet=[], **own), "data_shared": True}


def _reached(m, vm: str) -> bool:
    """The attacker reaches the VM on 22, as the fake Azure evaluates its NSGs now (the test's reading)."""
    return bool(m._attacker_flows(vm, 22))


def _off_card(vm: str) -> list[dict]:
    return _cards(vm, escalation_type="perimeter_off")


@pytest.mark.parametrize("merged", [True, False], ids=["merged", "alone"])
@pytest.mark.parametrize("mode", ["human_only", "non_disruptive"])
def test_a_shared_nsg_taken_off_the_perimeters_subnet_alone_is_said(machine, mode, merged):
    """The reviewer's probe, rebuilt: Db--01 blocked on its subnet (app) and for itself, the entry merged; then
    nsg-subnet taken off app only. Before: the check `True`, the pass `[]`, web of rg-app1 reached, nothing said.
    Now: the pair is off its subnet (`perimeter_off`, its cause « removed »), said on a card, nothing written."""
    m = machine(_shared(), mode)
    assert key(m.fake.subnets[_DATA]["nsg"]) == key(_SUBNET_NSG)
    m.block_perimeter(data=Script(DB, DB, None, False))
    if merged:
        m.block(data=Script(DB, DB, None, 22))
    assert not _reached(m, WEB1)
    m.customer_changes_subnet_nsg(data=Script(_APP, "off"))
    assert _reached(m, WEB1), "the world: web of rg-app1 reached once the NSG is off app"
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check.get("perimeter_off") == "rg-net/nsg-subnet" and check.get("perimeter_cause") == "removed", check
    report, writes = _pass(m)
    assert report and not writes, (report, writes)
    (card,) = _off_card(DB)
    reason = card["reason"]
    assert "was taken off the subnet app" in reason and "no longer holds it for the VMs of app" in reason, reason
    assert "ou la VM a changé de sous-réseau" not in reason and "left the subnet" not in reason, reason
    _, writes = _pass(m)
    assert len(_off_card(DB)) == 1 and not writes, "said once, nothing written"


@pytest.mark.parametrize("data_primary", [False, True], ids=["app primary", "data primary"])
def test_a_perimeter_over_a_vm_block_notes_its_subnet_too(machine, data_primary):
    """Blocked for itself first, then on its subnet: the entry merged over the VM's block notes the subnet too —
    the primary NIC's (app, or data when db-nic-1 is the primary)."""
    from glorfindel import actions
    m = machine({**_shared(), "data_primary": data_primary})
    m.block(data=Script(DB, DB, None, 22))
    m.block_perimeter(data=Script(DB, DB, None, False))
    (entry,) = actions._load_block_entries(DB)
    assert entry["scoped"] is False and entry["placements"], entry
    assert key(entry["perimeter_subnet"]) == (_DATA if data_primary else _APP), entry


def test_a_perimeter_laid_while_another_nics_subnet_is_unread_still_notes_its_own(machine, monkeypatch):
    """The subnet of db-nic-1 (data) unread at the write (a 429): the perimeter still notes the subnet it lies on,
    its primary NIC's (app) — read from the primary NIC's own read (`_get_subnet_nsg`)."""
    from glorfindel import actions
    m = machine({**_shared(), "data_shared": False})
    real = m.connector._subnet_nsg_of

    def subnet_of(nic):
        if "db-nic-1" in str(getattr(nic, "id", "")).lower():
            raise RuntimeError("(TooManyRequests) subnet.get")
        return real(nic)
    with monkeypatch.context() as mp:
        mp.setattr(m.connector, "_subnet_nsg_of", subnet_of)
        m.connector.block_suspicious_ip(ATTACKER, DB, scope="subnet")
    (entry,) = actions._load_block_entries(DB)
    assert key(entry["perimeter_subnet"]) == _APP, entry


def test_a_perimeter_laid_while_another_nic_is_unread_still_notes_the_primarys_subnet(machine, monkeypatch):
    """The review of RSM3b (P5): a 429 on db-nic-1 itself, not on its subnet, at the write. The subnet the perimeter
    protects comes from the primary NIC's own read (`_get_subnet_nsg`), never from the list of the VM's NICs: it is
    noted (app), the block `blocked_partial` for the NIC it couldn't read."""
    from glorfindel import actions
    m = machine({**_shared(), "data_shared": False})
    real = m.fake.network.network_interfaces.get

    def get(rg, name):
        if name == "db-nic-1":
            raise RuntimeError("(TooManyRequests) networkInterfaces.get")
        return real(rg, name)
    with monkeypatch.context() as mp:
        mp.setattr(m.fake.network.network_interfaces, "get", get)
        m.connector.block_suspicious_ip(ATTACKER, DB, scope="subnet")
    (entry,) = actions._load_block_entries(DB)
    assert key(entry["perimeter_subnet"]) == _APP, entry


_PAIR = ("glorfindel-block-192-31-196-7", "glorfindel-block-192-31-196-7-out")


def _pair_taken(m) -> None:
    rules = m.fake.nsgs[key(_SUBNET_NSG)]["rules"]
    for n in _PAIR:
        rules.pop(n, None)


def _pair_there(m) -> bool:
    return all(n in m.fake.nsgs[key(_SUBNET_NSG)]["rules"] for n in _PAIR)


def test_a_put_back_keeps_the_subnet_the_entry_notes(machine):
    """The review of RSM3b (P4): the shared world, db-nic-0 moved from app to data (the primary on data now), the
    pair taken off, a pass outside human_only puts it back on nsg-subnet. The entry kept `perimeter_subnet` on app:
    moved to the primary's subnet of the moment, nsg-subnet taken off app afterwards was read held by data's NICs —
    the check `True`, the pass silent, web of rg-app1 reached. It is the same perimeter: its subnet stays."""
    from glorfindel import actions
    m = machine(_shared(), "non_disruptive")
    m.block_perimeter(data=Script(DB, DB, None, False))
    _move(m, "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Network/networkInterfaces/db-nic-0", _DATA)
    _pair_taken(m)
    _, writes = _pass(m)
    assert _pair_there(m), writes
    assert key(actions._load_block_entries(DB)[0]["perimeter_subnet"]) == _APP
    m.customer_changes_subnet_nsg(data=Script(_APP, "off"))
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check.get("perimeter_off") == "rg-net/nsg-subnet" and check.get("perimeter_cause") == "removed", check


def test_a_write_that_cannot_read_the_subnet_never_erases_the_one_noted():
    """A perimeter written again on the same NSG, its subnet unknown at that write: the subnet noted stays (the
    review of RSM3b) — erased, the entry fell back on RSM3's criterion. On another NSG, another perimeter: noted
    anew, or none."""
    from glorfindel import actions
    rid = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm"
    write = dict(nsg="rg/nsg-a", nsg_scope="subnet", rule="glorfindel-block-1-2-3-4", scoped=False)
    actions._save_block_state("vm", "1.2.3.4", rid, subnet="/x/subnets/app", **write)
    actions._save_block_state("vm", "1.2.3.4", rid, subnet=None, **write)
    assert actions._load_block_entries(rid)[0]["perimeter_subnet"] == "/x/subnets/app"
    actions._save_block_state("vm", "1.2.3.4", rid, subnet="/x/subnets/data", **write)
    assert actions._load_block_entries(rid)[0]["perimeter_subnet"] == "/x/subnets/app"
    actions._save_block_state("vm", "1.2.3.4", rid, subnet="/x/subnets/data", **{**write, "nsg": "rg/nsg-b"})
    assert actions._load_block_entries(rid)[0]["perimeter_subnet"] == "/x/subnets/data"
    actions._save_block_state("vm", "1.2.3.4", rid, subnet=None, **{**write, "nsg": "rg/nsg-c"})
    assert "perimeter_subnet" not in actions._load_block_entries(rid)[0]


@pytest.mark.parametrize("merged", [False, True], ids=["alone", "merged"])
def test_a_subnet_noted_then_deleted_falls_back_on_the_nics(machine, merged):
    """The review of RSM3b (P1b): web blocked on app, its NIC moved to data — which carries nsg-subnet too —, then
    app deleted. Its 404 is a read, not an unknown: nothing left there to protect, the pair judged by RSM3's
    criterion (data's NIC, behind nsg-subnet). The pair taken off is put back there; read « unread », the check
    never concluded again, and the pair was never put back, web reached."""
    m = machine({**_net(subnet_nsg=[], data_subnet=[], web_nic={"own": "tier"} if merged else {}),
                 "data_shared": True}, "non_disruptive")
    m.block_perimeter(data=Script(WEB1, WEB1, None, False))
    if merged:
        m.block(data=Script(WEB1, WEB1, None, 22))
    _move(m, _WEB_NIC, _DATA)
    app = m.fake.subnets.pop(_APP)
    try:
        check = m.connector.verify_block_ip(ATTACKER, WEB1)
        assert check["verified"] is True and "perimeter_off" not in check, check
        _pair_taken(m)
        _, writes = _pass(m)
        assert _pair_there(m), writes
    finally:
        m.fake.subnets[_APP] = app


@pytest.mark.parametrize("merged", [False, True], ids=["alone", "merged"])
def test_a_subnet_noted_then_deleted_never_says_the_vm_moved(machine, merged):
    """The review of RSM3b, tour 3 (P6): P1b, then nsg-subnet taken off data. The subnet noted no longer exists: the
    pair off is said in RSM3's words, its three possible causes — never « moved », whose card said « It still covers
    the other VMs there » of a subnet that is no more, data's VMs reached. Nothing written."""
    m = machine({**_net(subnet_nsg=[], data_subnet=[], web_nic={"own": "tier"} if merged else {}),
                 "data_shared": True}, "non_disruptive")
    m.block_perimeter(data=Script(WEB1, WEB1, None, False))
    if merged:
        m.block(data=Script(WEB1, WEB1, None, 22))
    _move(m, _WEB_NIC, _DATA)
    app = m.fake.subnets.pop(_APP)
    try:
        m.customer_changes_subnet_nsg(data=Script(_DATA, "off"))
        check = m.connector.verify_block_ip(ATTACKER, WEB1)
        assert check.get("perimeter_off") == "rg-net/nsg-subnet" and "perimeter_cause" not in check, check
        _, writes = _pass(m)
        (card,) = _off_card(WEB1)
        assert "ou la VM a changé de sous-réseau" in card["reason"], card["reason"]
        assert "It still covers the other VMs there" not in card["reason"], card["reason"]
        assert not [w for w in writes if w.get("nsg") == key(_SUBNET_NSG)], writes
    finally:
        m.fake.subnets[_APP] = app


def test_the_entry_notes_the_subnet_it_protects_and_an_earlier_one_keeps_rsm3s_criterion(machine):
    """The perimeter's entry notes the primary NIC's subnet at the write (`perimeter_subnet`). An entry of an
    earlier version, without it, is judged as RSM3 judged it: in the shared world, the pair read « at home » by
    db-nic-1 — the limit RSM3 had, kept for what it can't know, rewritten for nothing in bulk."""
    from glorfindel import actions
    m = machine(_shared())
    m.block_perimeter(data=Script(DB, DB, None, False))
    m.block(data=Script(DB, DB, None, 22))
    (entry,) = actions._load_block_entries(DB)
    assert key(entry["perimeter_subnet"]) == _APP and entry["scoped"] is False, entry
    actions._update_block_entry(DB, ATTACKER, perimeter_subnet=None)
    m.customer_changes_subnet_nsg(data=Script(_APP, "off"))
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True and "perimeter_off" not in check, check
    assert not actions._load_block_entries(DB)[0].get("perimeter_subnet"), "never rewritten by a check"


def _move(m, nic: str, to: str) -> None:
    """The customer moves the NIC to another subnet (Azure: its IP configuration's subnet changed)."""
    m.fake.nics[key(nic)]["subnet"] = m.fake.subnets[to]["id"]
    m.design["nics"][key(nic)]["subnet"] = m.fake.subnets[to]["id"]


_WEB_NIC = "/subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Network/networkInterfaces/web-nic"


@pytest.mark.parametrize("merged", [False, True], ids=["alone", "merged"])
def test_the_vm_that_left_its_subnet_is_a_case_of_its_own(machine, merged):
    """web's NIC moved from app to data (its own NSG, nsg-data), nsg-subnet still on app: the pair still holds
    for app's other VMs, it no longer covers web — said so (`perimeter_cause` « moved »), never « ôté » nor
    « remplacé », nothing written."""
    m = machine({**_net(subnet_nsg=[], data_subnet=[], web_nic={"own": "tier"} if merged else {}),
                 "data_shared": False}, "non_disruptive")
    m.block_perimeter(data=Script(WEB1, WEB1, None, False))
    if merged:
        m.block(data=Script(WEB1, WEB1, None, 22))
    _move(m, _WEB_NIC, _DATA)
    check = m.connector.verify_block_ip(ATTACKER, WEB1)
    assert check["perimeter_off"] == "rg-net/nsg-subnet" and check["perimeter_cause"] == "moved", check
    _, writes = _pass(m)
    (card,) = _off_card(WEB1)
    reason = card["reason"]
    assert "is gone from web" in reason and "the VM left the subnet app" in reason, reason
    assert "It still covers the other VMs there." in reason and "taken off" not in reason, reason
    assert not [w for w in writes if w.get("nsg") == key(_SUBNET_NSG)], writes


@pytest.mark.parametrize("merged", [False, True], ids=["alone", "merged"])
def test_the_subnet_it_protects_unread_is_never_read_off_nor_held(machine, monkeypatch, merged):
    """The VM's NICs all off the subnet its entry notes, that subnet's own read a 429: whether it still carries
    the pair's NSG is not known (A0) — never `perimeter_off`, nor `True`, no card of the pair, nothing written."""
    m = machine({**_net(subnet_nsg=[], data_subnet=[], web_nic={"own": "tier"} if merged else {}),
                 "data_shared": False})
    m.block_perimeter(data=Script(WEB1, WEB1, None, False))
    if merged:
        m.block(data=Script(WEB1, WEB1, None, 22))
    _move(m, _WEB_NIC, _DATA)
    real = m.fake.network.subnets.get

    def get(rg, vnet, name):
        if name == "app":
            raise RuntimeError("(TooManyRequests) subnet.get")
        return real(rg, vnet, name)
    with monkeypatch.context() as mp:
        mp.setattr(m.fake.network.subnets, "get", get)
        check = m.connector.verify_block_ip(ATTACKER, WEB1)
        assert check["verified"] is not True and "perimeter_off" not in check, check
        _, writes = _pass(m)
    assert not _off_card(WEB1) and not [w for w in writes if w.get("nsg") == key(_SUBNET_NSG)], writes


def test_the_words_say_the_cause():
    """The error of the check and the note of a fresh perimeter block whose check reads its pair off its subnet
    (`blocked_partial`): by its cause; an entry of an earlier version, RSM3's words."""
    from glorfindel.providers.azure.perimeter import off_error, off_note
    assert "is no longer on the subnet it protects" in off_note("rg/n", "rg/n", "vm", "removed")
    assert "was replaced on the subnet it protects" in off_note("rg/n", "rg/n", "vm", "replaced")
    assert "the VM left that subnet" in off_note("rg/n", "rg/n", "vm", "moved")
    assert "governs none of vm's NICs" in off_note("rg/n", "rg/n", "vm", None)
    assert "taken off the subnet app it protects" in off_error("n", "vm", "removed", "/x/subnets/app")
    assert "replaced by another NSG on the subnet app" in off_error("n", "vm", "replaced", "/x/subnets/app")
    assert "which vm left" in off_error("n", "vm", "moved", "/x/subnets/app")
    assert "(ôté de son sous-réseau, ou remplacé)" in off_error("n", "vm", None, None)
