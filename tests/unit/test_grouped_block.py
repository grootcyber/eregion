"""BLK2b1 (#1822): the grouped block — one deny pair per NIC on an NSG, every address the VM blocks in it.

docs/design/blocage-groupe.md, §14: behind its switch (`grouped_names.GROUPED`), off — read from no
configuration; only these tests turn it on. Off, a block writes today's pair per address. On:
- the list written comes from the state (§2), never from the rule read on Azure — a third party's address is
  not taken in (said), one being added (its intention, `placing_on`) or whose lift did not end stays;
- every member passes the form's guard (one host, never the NIC's own address), the protection judges only
  the address added (ISO9);
- the intention before the PUT, the read-back of the exact content after it — after a raise too (E2, E4);
- 200 to 999 by 1, refused past 999 (§6); the shadow judged for the address added (§5); the address's pair
  per address taken off once the grouped pair holds it, unless an allow lies between (I4D);
- a lift writes the list again without the address, the last one out deletes the pair, never an empty list;
- the unblock's sweep reads a grouped rule's content, never its name only; the reset takes the NIC's pairs;
  a promotion takes the address out of the list; BLK1 counts each address of a grouped pair as its own.

On the in-memory Azure (fake_azure.py). The oracle: the fake's rules and the state on disk, never a mark of
the code. Documentation addresses (RFC 5737). No Azure, no model.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from azure.core.exceptions import HttpResponseError

from glorfindel import config, internet_seen
from glorfindel.providers.azure import grouped_names
from glorfindel.providers.azure.grouped_lift import _TURNED

from .fake_azure import Crash, FakeAzure, _rule_record, key, nic_id, throttled, vm_id

A = "198.51.100.7"
B = "198.51.100.8"
C = "198.51.100.9"
X = "203.0.113.50"                                 # a third party's, written on Azure by hand
WEB = vm_id("rg-app", "web")
WEB_NIC = nic_id("rg-app", "web-nic")
NIC_IP = "10.0.0.4"


@pytest.fixture(autouse=True)
def home(isolated_glorfindel_home, tmp_path, monkeypatch):
    path = tmp_path / "glorfindel-config.yaml"
    path.write_text("")
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    internet_seen.SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    internet_seen.SEEN_FILE.write_text(json.dumps({"since": "2020-01-01T00:00:00+00:00", "seen": {}}))


@pytest.fixture
def grouped(monkeypatch):
    """The switch on, for this test only."""
    monkeypatch.setattr(grouped_names, "GROUPED", True)


class _Chaos:
    """Raise `exc` at the `nth` call of `op` in `phase` (1-based), once."""

    def __init__(self):
        self.armed: list = []
        self.seen: dict = {}

    def arm(self, op: str, phase: str, nth: int, exc):
        self.armed.append((op, phase, nth, exc))

    def __call__(self, op, phase, write):
        k = (op, phase)
        self.seen[k] = self.seen.get(k, 0) + 1
        for item in list(self.armed):
            if (item[0], item[1]) == k and item[2] == self.seen[k]:
                self.armed.remove(item)
                raise item[3]


def _world():
    """web behind its NIC's NSG (nsg-web), on a subnet with its own NSG (nsg-subnet); batch on that subnet."""
    from glorfindel.actions import AzureConnector
    chaos = _Chaos()
    f = FakeAzure(chaos=chaos)
    nsg = f.add_nsg("rg-app", "nsg-web")
    s_nsg = f.add_nsg("rg-net", "nsg-subnet")
    subnet = f.add_subnet("rg-net", "vnet", "app", s_nsg)
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": [NIC_IP], "subnet": subnet,
                                 "nsg": nsg}])
    f.add_vm("rg-app", "batch", [{"rg": "rg-app", "name": "batch-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                   "nsg": f.add_nsg("rg-app", "nsg-batch")}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, nsg, s_nsg, chaos


def _rule(priority: int, access: str, src: str, dst: str, direction: str = "Inbound", port: str = "*"):
    return SimpleNamespace(priority=priority, direction=direction, access=access, protocol="*",
                           source_address_prefix=src, destination_address_prefix=dst, source_port_range="*",
                           destination_port_range=port)


def _put(f, rg, nsg, name, rule):
    f.network.security_rules.begin_create_or_update(rg, nsg, name, rule).result()


def _names():
    return grouped_names.grouped_bases("web", WEB_NIC)


def _rules(f, nsg) -> dict:
    return f.nsgs[key(nsg)]["rules"]


def _sides(r: dict, side: str) -> set:
    single = r.get(f"{side}_address_prefix")
    return {*([single] if single else []), *(r.get(f"{side}_address_prefixes") or [])}


def _pair(f, nsg) -> tuple[dict | None, dict | None]:
    first = _names()[0]
    rules = _rules(f, nsg)
    return rules.get(first), rules.get(f"{first}-out")


def _entries():
    from glorfindel.response.state import _load_block_entries
    return {e["ip"]: e for e in _load_block_entries(WEB)}


def _block_by_hand(f, nsg, ip, priority=200):
    """A pair per address written by an earlier version (the switch off)."""
    grouped_names.GROUPED = False
    try:
        return _c_of(f).block_suspicious_ip(ip, WEB)
    finally:
        grouped_names.GROUPED = True


def _c_of(f):
    from glorfindel.actions import AzureConnector
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    c.recent_changes = lambda *a, **k: []
    return c


# ── The switch: off, read from no configuration ─────────────────────────────────────────────────────────

def test_the_switch_is_off_and_a_block_writes_its_pair_per_address():
    f, c, nsg, _, _ = _world()
    assert grouped_names.GROUPED is False and grouped_names.block_step() == 10
    assert list(grouped_names.block_numbers())[:2] == [200, 210]
    out = c.block_suspicious_ip(A, WEB)
    assert out["status"] == "blocked" and "grouped" not in out
    names = [n for n in _rules(f, nsg) if n.startswith("glorfindel-")]
    assert names and not any(grouped_names.is_grouped_name(n) for n in names), names
    assert not any(p.get("grouped") for p in _entries()[A]["placements"])


def test_the_configuration_refuses_a_block_grouped_key(tmp_path):
    """No configuration turns it on (§14): the file refuses the key as it refuses any it doesn't read."""
    from glorfindel.config import ConfigError, load_glorfindel_config
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text("block_grouped: true\n")
    with pytest.raises(ConfigError, match="block_grouped"):
        load_glorfindel_config(cfg)


def test_the_names_hold_under_80_and_are_read_as_no_address():
    from glorfindel.providers.azure.block_names import vm_block_prefix
    for fam in (4, 6):
        for vm in ("web", "w" * 64, "9front"):
            first, second = grouped_names.grouped_bases(vm, WEB_NIC, fam)
            for n in (first, second, f"{first}-out", f"{second}-out"):
                assert len(n) <= 80 and grouped_names.is_grouped_name(n) and vm_block_prefix(n) is None, n
                assert grouped_names.grouped_mark(n) == grouped_names._nic_mark(WEB_NIC)
            assert first != second


# ── The list: from the state ────────────────────────────────────────────────────────────────────────────

def test_two_addresses_one_pair_written_from_the_state(grouped):
    f, c, nsg, _, _ = _world()
    assert c.block_suspicious_ip(A, WEB)["status"] == "blocked"
    out = c.block_suspicious_ip(B, WEB)
    assert out["status"] == "blocked" and out["grouped"] is True, out
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {A, B} and _sides(inb, "destination") == {NIC_IP}
    assert _sides(outb, "destination") == {A, B} and _sides(outb, "source") == {NIC_IP}
    assert inb["access"] == outb["access"] == "Deny" and 200 <= inb["priority"] <= 999
    assert [n for n in _rules(f, nsg) if n.startswith("glorfindel-")] == [_names()[0], f"{_names()[0]}-out"]
    e = _entries()
    assert all(p.get("grouped") for ip in (A, B) for p in e[ip]["placements"])
    assert not any("placing_at" in e[ip] or "placing_on" in e[ip] for ip in (A, B))
    assert e[B]["rule"] == _names()[0] and e[B]["partial"] is False


def test_a_third_partys_address_on_azure_is_kept_said_never_adopted(grouped):
    """BLK2-Q3, option 1: read in the pair with no entry, it passes the guards — kept in both rules, said, no
    entry made for it."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    inb, _ = _pair(f, nsg)
    inb["source_address_prefixes"] = [A, X]
    out = c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B, X} and _sides(_pair(f, nsg)[1], "destination") == {A, B, X}
    assert out["foreign"] == [X] and X in out["note"] and X not in _entries()


def test_a_foreign_address_the_guards_refuse_is_not_written_again(grouped):
    """BLK2-Q3: one the protection holds (a private range, SEC2) is not written again, said."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    _pair(f, nsg)[0]["source_address_prefixes"] = [A, "10.7.7.7"]
    out = c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}
    assert any("10.7.7.7" in d for d in out["members_dropped"]) and "foreign" not in out


def test_an_address_the_state_places_comes_back_in_the_list(grouped):
    """§2: the list from the state — one Azure lost comes back; what Azure holds alone is kept, not adopted."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    inb, outb = _pair(f, nsg)                                             # someone wrote over both
    inb["source_address_prefix"], inb["source_address_prefixes"] = None, ["198.51.100.250"]
    outb["destination_address_prefix"], outb["destination_address_prefixes"] = None, ["198.51.100.250"]
    out = c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B, "198.51.100.250"}
    assert _sides(_pair(f, nsg)[1], "destination") == {A, B, "198.51.100.250"}
    assert "198.51.100.250" not in _entries() and out["foreign"] == ["198.51.100.250"]


@pytest.mark.parametrize("marks", [{"unblock_failed": ["x"], "unblocking_at": "2026-12-07T10:00:00+00:00"},
                                   {"unblocking_at": "2026-12-07T10:00:00+00:00"}, {"unblock_failed": ["x"]}],
                         ids=["both", "unblocking-alone", "failed-alone"])
def test_an_address_whose_lift_did_not_end_stays_in_the_list(grouped, marks):
    from glorfindel.response.state import _update_block_entry
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    _update_block_entry(WEB, A, **marks)
    out = c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}
    assert "foreign" not in out, out                  # a member by its entry, never read as a third party's
    c.block_suspicious_ip(C, WEB)
    c.unblock_ip(C, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}


def test_each_member_passes_the_forms_guard_the_protection_judges_only_the_address_added(grouped):
    """§9: one host, never the NIC's own address — left out, said. ISO9: an address protected since (a
    private range here) whose deny Azure still holds stays in the list, never lifted alone (BLK2-Q6)."""
    from glorfindel.response.state import _save_block_state
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    placed = [dict(p) for p in _entries()[A]["placements"]]
    for ip in ("10.1.2.3", NIC_IP, "10.0.0.0/24"):
        _save_block_state("web", ip, WEB, nsg="rg-app/nsg-web", nsg_scope="nic", rule=_names()[0], scoped=True,
                          placements=placed)
    inb, outb = _pair(f, nsg)
    first = _names()[0]
    c._put_grouped("rg-app", "nsg-web", first, "Inbound", inb["priority"], [A, "10.1.2.3"], [NIC_IP])
    c._put_grouped("rg-app", "nsg-web", f"{first}-out", "Outbound", outb["priority"], [NIC_IP], [A, "10.1.2.3"])
    out = c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B, "10.1.2.3"}
    assert _sides(_pair(f, nsg)[1], "destination") == {A, B, "10.1.2.3"}
    assert any(NIC_IP in d for d in out["members_dropped"]) and any("10.0.0.0/24" in d
                                                                     for d in out["members_dropped"])


def test_the_protection_judges_the_address_added_whoever_calls(grouped):
    f, c, nsg, _, _ = _world()
    with pytest.raises(ValueError, match="10.9.9.9"):
        c._block_ip_grouped("10.9.9.9", WEB, "rg-app", "web")
    assert not [n for n in _rules(f, nsg) if n.startswith("glorfindel-")] and _entries() == {}


def test_the_nic_side_is_its_address_even_on_its_own_nsg(grouped):
    """L24: the joker only for a NIC without an address, on an NSG it doesn't share."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "destination") == {NIC_IP} and _sides(outb, "source") == {NIC_IP}


# ── The write: intention, read-back ─────────────────────────────────────────────────────────────────────

def test_the_intention_is_written_before_the_first_put(grouped):
    """E2: cut after the PUT, before the state — the address is in the list on Azure; its entry says so."""
    f, c, nsg, _, chaos = _world()
    c.block_suspicious_ip(A, WEB)
    chaos.arm("rule.write", "after", chaos.seen.get(("rule.write", "after"), 0) + 1, Crash("cut"))
    with pytest.raises(Crash):
        c.block_suspicious_ip(B, WEB)
    assert B in _sides(_pair(f, nsg)[0], "source")
    e = _entries()[B]
    assert e["placing_on"] == [{"nsg_rg": "rg-app", "nsg_name": "nsg-web", "rule": _names()[0]}]
    assert e["partial"] is True and e["placements"] == [] and e["rule"] == ""


def test_an_address_being_placed_stays_in_the_next_list(grouped):
    f, c, nsg, _, chaos = _world()
    c.block_suspicious_ip(A, WEB)
    chaos.arm("rule.write", "after", chaos.seen.get(("rule.write", "after"), 0) + 1, Crash("cut"))
    with pytest.raises(Crash):
        c.block_suspicious_ip(B, WEB)
    out = c.block_suspicious_ip(C, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B, C}
    assert _sides(_pair(f, nsg)[1], "destination") == {A, B, C}
    assert "foreign" not in out, out                  # a member by its intention, never read as a third party's


def test_a_put_refused_before_it_lands_is_never_confirmed_by_the_rules_name(grouped):
    """E4: the 429 raised before the write — the rule there (A's), not with B: not placed."""
    f, c, nsg, _, chaos = _world()
    c.block_suspicious_ip(A, WEB)
    chaos.arm("rule.write", "before", chaos.seen.get(("rule.write", "before"), 0) + 1, throttled("rule.write"))
    with pytest.raises(HttpResponseError):
        c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {A}
    assert _entries()[B]["placements"] == []


def test_a_put_that_landed_then_raised_is_confirmed_by_its_content(grouped):
    """E4: read back after a raise too — the 429 after the write, the content B's: placed."""
    f, c, nsg, _, chaos = _world()
    c.block_suspicious_ip(A, WEB)
    chaos.arm("rule.write", "after", chaos.seen.get(("rule.write", "after"), 0) + 1, throttled("rule.write"))
    out = c.block_suspicious_ip(B, WEB)
    assert out["status"] == "blocked", out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B} and _entries()[B]["placements"]


# ── The numbers: 200 to 999 by 1 ────────────────────────────────────────────────────────────────────────

def test_the_numbers_go_by_one(grouped):
    f, c, nsg, _, _ = _world()
    _put(f, "rg-app", "nsg-web", "client-deny", _rule(200, "Deny", "192.0.2.1", "*"))
    c.block_suspicious_ip(A, WEB)
    inb, outb = _pair(f, nsg)
    assert inb["priority"] == 201 and outb["priority"] == 201
    assert list(grouped_names.block_numbers()) == list(range(200, 1000))


def test_past_999_refused_and_said_nothing_written(grouped):
    f, c, nsg, _, _ = _world()
    for p in range(200, 1000):
        rec = _rule_record(_rule(p, "Allow", "192.0.2.1", "*"))
        rec["name"] = f"client-{p}"
        _rules(f, nsg)[rec["name"]] = rec
    with pytest.raises(Exception, match="priority_range_full") as exc:
        c.block_suspicious_ip(A, WEB)
    assert "nsg-web" in str(exc.value)
    assert not [n for n in _rules(f, nsg) if n.startswith("glorfindel-")]


# ── The shadow, and the address's pair per address (I4D) ───────────────────────────────────────────────

def test_the_shadow_is_judged_for_the_address_added(grouped):
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(B, WEB)
    _put(f, "rg-app", "nsg-web", "allow-b-ssh", _rule(150, "Allow", B, NIC_IP, port="22"))
    out = c.block_suspicious_ip(A, WEB, threat_port=22)
    assert "bypass" not in out and "shadowed_by" not in out, out


def test_the_pair_per_address_goes_once_the_grouped_pair_holds_it(grouped):
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    per = [n for n in _rules(f, nsg) if n.startswith("glorfindel-")]
    assert len(per) == 2
    out = c.block_suspicious_ip(A, WEB)
    assert out["status"] == "blocked"
    assert not any(n in _rules(f, nsg) for n in per)
    assert all(p.get("grouped") for p in _entries()[A]["placements"]), _entries()[A]
    assert _entries()[A]["rule"] == _names()[0]


def test_the_pair_per_address_stays_when_an_allow_lies_between(grouped):
    """I4D: the deny per address at 200, an allow at 201, the grouped pair at 202 — taken off, the attacker
    went through that allow."""
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    per = sorted(n for n in _rules(f, nsg) if n.startswith("glorfindel-"))
    # an allow that doesn't take A in: the grouped pair stays on nsg-web (no shadow, ISO4b), yet any allow
    # between counts (A0)
    _put(f, "rg-app", "nsg-web", "allow-ssh", _rule(201, "Allow", "192.0.2.0/24", NIC_IP, port="22"))
    out = c.block_suspicious_ip(A, WEB)
    assert _pair(f, nsg)[0]["priority"] == 202 and out["nsg"] == "rg-app/nsg-web", out
    assert all(n in _rules(f, nsg) for n in per)
    assert any(x["kind"] == "before_allow" for x in out["left_rules"]), out


# ── The lift ────────────────────────────────────────────────────────────────────────────────────────────

def test_a_lift_writes_the_list_again_without_the_address(grouped):
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    prio = _pair(f, nsg)[0]["priority"]
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {B} and _sides(inb, "destination") == {NIC_IP}
    assert _sides(outb, "destination") == {B} and _sides(outb, "source") == {NIC_IP}
    assert inb["priority"] == prio and A not in _entries() and B in _entries()


def test_the_last_address_out_deletes_the_pair_never_an_empty_list(grouped):
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    c.unblock_ip(A, WEB)
    out = c.unblock_ip(B, WEB)
    assert out["status"] == "unblocked"
    assert _pair(f, nsg) == (None, None) and _entries() == {}


def test_a_lift_on_a_turned_pair_waits(grouped):
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _pair(f, nsg)[0]["access"] = "Allow"
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblock_partial", out
    assert _pair(f, nsg)[0]["access"] == "Allow" and _sides(_pair(f, nsg)[0], "source") == {A, B}
    assert _sides(_pair(f, nsg)[1], "destination") == {A, B}                 # the pair whole, its deny too
    # BLK2-Q2, through the guard's notes (ISO26): kept on purpose, never a failure
    assert [(k["nsg"], k["rule"], k["why"]) for k in out["kept"]] == [
        ("rg-app/nsg-web", _names()[0], _TURNED)], out


def test_the_last_address_out_of_a_turned_pair_waits_too(grouped):
    """Codex (X5): the last member's path deleted a turned pair — kept, said, as every lift."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    _pair(f, nsg)[1]["access"] = "Allow"
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblock_partial" and out["kept"], out
    assert _pair(f, nsg)[0] is not None and _pair(f, nsg)[1]["access"] == "Allow"


def test_the_unblock_holds_the_vms_lock_while_it_rewrites(grouped, monkeypatch):
    """BLK2a's review (3): `unblock_ip` writes the list under the VM's lock — `_one_writer` (connector.py)."""
    from glorfindel.actions import AzureConnector
    from glorfindel.response.locks import holds_vm_lock
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    held: list[bool] = []
    real = AzureConnector._lift_grouped

    def spy(self, *a, **k):
        held.append(holds_vm_lock())
        return real(self, *a, **k)
    monkeypatch.setattr(AzureConnector, "_lift_grouped", spy)
    c.unblock_ip(A, WEB)
    assert held == [True]


def test_the_sweep_reads_a_grouped_rules_content_never_its_name_only(grouped):
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(B, WEB)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "not_found" and out["deleted_rules"] == [], out
    assert _sides(_pair(f, nsg)[0], "source") == {B}


def test_the_sweep_takes_an_address_out_of_a_list_no_state_knows(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _clear_block_state(WEB, A)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    assert _sides(_pair(f, nsg)[0], "source") == {B} and _sides(_pair(f, nsg)[1], "destination") == {B}


def test_the_reset_takes_the_nics_grouped_pair(grouped):
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    c.sweep_vm_rules(WEB)
    assert _pair(f, nsg) == (None, None)


def test_a_promotion_takes_the_address_out_of_the_list(grouped):
    f, c, nsg, s_nsg, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    out = c.block_suspicious_ip(A, WEB, scope="subnet", replace=True)
    assert out["status"] in ("blocked", "blocked_partial"), out
    assert _sides(_pair(f, nsg)[0], "source") == {B}
    assert any(A in _sides(r, "source") for r in _rules(f, s_nsg).values())


# ── BLK1: each address of a grouped pair counts as its own ──────────────────────────────────────────────

def test_blk1_counts_each_address_of_a_grouped_pair_as_its_own(grouped):
    from glorfindel import internet_blocks
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    e = _entries()
    pa, pb = internet_blocks._pairs(e[A]), internet_blocks._pairs(e[B])
    assert pa and pb and not pa & pb, (pa, pb)
    assert all(A in k for _, k in pa) and all(B in k for _, k in pb)
