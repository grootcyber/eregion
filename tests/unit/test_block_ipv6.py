"""ISO19 (#1717, R-B14): the block of an IPv6 address under a rule name Azure takes.

An IPv6 address of the Internet is one host Glorfindel blocks (`blockable_ip`), but its block was named
`glorfindel-block-<the address, its dots and slashes dashed>`: an IPv6 address kept its `:` in the name, a
name Microsoft's documentation refuses (letters, digits, `_`, `.`, `-`; 80 characters at most) — the block
failed, said (`action_failed`), the address left open. The name of an IPv6 block is now a token of 26
characters (base32hex, the address whole, no `:` nor `-`): `glorfindel-block-<token>` on a subnet's NSG,
`glorfindel-block-<token>-<the NIC's mark>` on a NIC (no VM name in it: the mark keeps it the NIC's), its
second name (I4A) the token shifted past 2^128, the same mark. An IPv4 address, or one written as IPv6
(`::ffff:a.b.c.d`, SEC2b), keeps its name to the byte.

Every reader of our names reads that form, and only it: the verification, the unblock and its sweep, the
reset, the promotion to a perimeter, a bare NIC's rules away from it, a gone VM's, the orphans; BLK1's cap
and expiry count an IPv6 block as an IPv4 one.

On the in-memory Azure (fake_azure.py), which refuses a rule name as the documentation does — a HYPOTHESIS,
never measured on the bench. The oracle: the fake's state and what the connector says, never a mark of the
code. Documentation addresses only (RFC 3849, RFC 5737). No Azure, no model.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from azure.core.exceptions import HttpResponseError

from glorfindel import config, internet_blocks, internet_seen
from glorfindel.response.policy import blockable_ip, single_host_ip

from .fake_azure import RULE_NAME, FakeAzure, key, nic_id, vm_id

V6 = "2001:db8::7"                                 # documentation addresses (RFC 3849)
V6_NEXT = "2001:db8::8"                            # its neighbour: never one name for two addresses
V4 = "198.51.100.7"                                # documentation (RFC 5737)
MAPPED = f"::ffff:{V4}"                            # that IPv4 written as IPv6 (SEC2b)
WEB = vm_id("rg-app", "web")
WEB_NIC = nic_id("rg-app", "web-nic")
LONG_AGO = datetime(2020, 1, 1, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def home(isolated_glorfindel_home, tmp_path, monkeypatch):
    """A config of nothing (the private ranges shipped), a store of detections since long ago."""
    path = tmp_path / "glorfindel-config.yaml"
    path.write_text("")
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    internet_seen.SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    internet_seen.SEEN_FILE.write_text(json.dumps({"since": LONG_AGO.isoformat(), "seen": {}}))


def _world():
    """web behind its NIC's NSG (nsg-web), on a subnet with its own NSG (nsg-subnet); batch at 10.0.0.5 on
    the same subnet, behind nsg-batch. The connector on that Azure."""
    from glorfindel.actions import AzureConnector
    f = FakeAzure()
    nsg = f.add_nsg("rg-app", "nsg-web")
    s_nsg = f.add_nsg("rg-net", "nsg-subnet")
    subnet = f.add_subnet("rg-net", "vnet", "app", s_nsg)
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": nsg}])
    f.add_vm("rg-app", "batch", [{"rg": "rg-app", "name": "batch-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                   "nsg": f.add_nsg("rg-app", "nsg-batch")}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, nsg, s_nsg


def _rule(priority: int, access: str, src: str, dst: str, direction: str = "Inbound") -> SimpleNamespace:
    """A rule as the SDK hands it to a write."""
    return SimpleNamespace(priority=priority, direction=direction, access=access, protocol="*",
                           source_address_prefix=src, destination_address_prefix=dst, source_port_range="*",
                           destination_port_range="*")


def _ours(f, nsg) -> dict[str, dict]:
    return {n: r for n, r in f.nsgs[key(nsg)]["rules"].items() if n.startswith("glorfindel-")}


def _denies_of(f, nsg, ip) -> set[str]:
    """The deny rules on `nsg` aimed at `ip`, from either side — what Azure holds, read in the fake."""
    def sides(r):
        return {r.get("source_address_prefix"), r.get("destination_address_prefix"),
                *(r.get("source_address_prefixes") or []), *(r.get("destination_address_prefixes") or [])}
    return {n for n, r in f.nsgs[key(nsg)]["rules"].items()
            if r["access"].lower() == "deny" and ip in sides(r)}


def _drop_entries():
    """The block's local state lost (a reinstall, a disk wiped): only Azure tells."""
    from glorfindel.actions import _clear_block_state, _load_block_entries
    for e in _load_block_entries(WEB):
        _clear_block_state(WEB, e["ip"])
    assert _load_block_entries(WEB) == []


# ── The facts: an IPv6 address is blockable, and Azure (as documented) refuses a `:` in a name ──────────

def test_a_documentation_ipv6_address_is_one_host_glorfindel_blocks():
    """The premise of R-B14: without it, the name would never be written."""
    assert single_host_ip("2001:DB8:0::7") == V6
    assert blockable_ip("2001:DB8:0::7") == V6
    assert blockable_ip(MAPPED) == V4                  # SEC2b: judged, and returned, as its IPv4


@pytest.mark.parametrize("name", ["glorfindel-block-2001:db8::7", "-glorfindel", "_glorfindel", "glorfindel-",
                                  "glorfindel.", "glorfindel block", "glorfindel/block", "a" * 81, ""])
def test_the_fake_refuses_a_name_azure_documents_as_invalid(name):
    f = FakeAzure()
    nsg = f.add_nsg("rg", "nsg")
    with pytest.raises(HttpResponseError, match="InvalidResourceName"):
        f.network.security_rules.begin_create_or_update("rg", "nsg", name, _rule(100, "Deny", "*", "*")).result()
    assert f.nsgs[key(nsg)]["rules"] == {}
    for good in ("a" * 80, "glorfindel_", "glorfindel.block-1_a", "7"):
        f.network.security_rules.begin_create_or_update("rg", "nsg", good, _rule(100 + len(good), "Deny", "*", "*"))
    assert len(f.nsgs[key(nsg)]["rules"]) == 4


# ── A block on the VM: placed, verified, lifted — its state there or lost ──────────────────────────────

def test_an_ipv6_block_on_the_vm_is_placed_verified_and_lifted():
    """Refused by Azure before ISO19 (`InvalidResourceName`): the address left open."""
    f, c, nsg, _ = _world()
    out = c.block_suspicious_ip(V6, WEB)
    assert out["status"] == "blocked", out
    held = _denies_of(f, nsg, V6)
    assert len(held) == 2 and all(RULE_NAME.fullmatch(n) for n in held), held
    assert c.verify_block_ip(V6, WEB)["verified"] is True
    out = c.unblock_ip(V6, WEB)
    assert out["status"] == "unblocked", out
    assert _ours(f, nsg) == {}


def test_two_neighbour_addresses_never_share_a_name():
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    assert c.block_suspicious_ip(V6_NEXT, WEB)["status"] == "blocked"
    first, second = _denies_of(f, nsg, V6), _denies_of(f, nsg, V6_NEXT)
    assert len(first) == len(second) == 2 and not first & second
    assert c.unblock_ip(V6, WEB)["status"] == "unblocked"
    assert _denies_of(f, nsg, V6) == set() and _denies_of(f, nsg, V6_NEXT) == second
    assert c.verify_block_ip(V6_NEXT, WEB)["verified"] is True


def test_an_ipv6_block_whose_state_is_lost_is_still_verified_and_lifted():
    """Without its entry, the verification and the unblock find the rules by their names."""
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    _drop_entries()
    assert c.verify_block_ip(V6, WEB)["verified"] is True
    out = c.unblock_ip(V6, WEB)
    assert out["status"] == "unblocked", out
    assert _ours(f, nsg) == {}


def test_an_ipv6_written_otherwise_finds_the_same_block():
    """The address in capitals, or written whole: one address, one name."""
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    _drop_entries()
    assert c.verify_block_ip("2001:0DB8:0000:0000:0000:0000:0000:0007", WEB)["verified"] is True
    assert c.unblock_ip("2001:DB8::7", WEB)["status"] == "unblocked"
    assert _ours(f, nsg) == {}


# ── A perimeter block, and the promotion to it ───────────────────────────────────────────────────────

def test_an_ipv6_perimeter_block_is_placed_verified_and_lifted():
    f, c, _, s_nsg = _world()
    out = c.block_suspicious_ip(V6, WEB, scope="subnet")
    assert out["status"] == "blocked", out
    held = _denies_of(f, s_nsg, V6)
    assert len(held) == 2 and all(RULE_NAME.fullmatch(n) for n in held), held
    assert c.verify_block_ip(V6, WEB)["verified"] is True
    assert c.unblock_ip(V6, WEB)["status"] == "unblocked"
    assert _ours(f, s_nsg) == {}


def test_an_ipv6_block_promoted_to_the_perimeter_leaves_the_vms_pair():
    f, c, nsg, s_nsg = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    out = c.block_suspicious_ip(V6, WEB, scope="subnet", replace=True)
    assert out["status"] == "blocked", out
    assert _denies_of(f, nsg, V6) == set()                 # the VM's pair taken off
    assert len(_denies_of(f, s_nsg, V6)) == 2
    assert c.verify_block_ip(V6, WEB)["verified"] is True


# ── The reset: the VM's pair taken off, a perimeter kept, a lift never counted ────────────────────────

def test_the_reset_takes_off_an_ipv6_block_on_the_vm_and_keeps_the_perimeters():
    """Read as a VM's block by its name: taken off, never counted as a lift (LEV3); the perimeter's pair,
    no VM in its name, kept and said."""
    f, c, nsg, s_nsg = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    assert c.block_suspicious_ip(V6_NEXT, WEB, scope="subnet")["status"] == "blocked"
    vm_pair, perimeter = _denies_of(f, nsg, V6), _denies_of(f, s_nsg, V6_NEXT)
    _drop_entries()
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert _denies_of(f, nsg, V6) == set()
    assert _denies_of(f, s_nsg, V6_NEXT) == perimeter
    assert sorted(k.rsplit("/", 1)[-1].lower() for k in out["kept_perimeter"]) == sorted(perimeter)
    assert not [d for d in out["lifts"] if d.rsplit("/", 1)[-1].lower() in vm_pair], out["lifts"]


def test_a_rule_under_an_ipv6_name_of_another_nic_is_never_taken():
    """The ownership guard holds: a deny named as batch's NIC would name its block, on web's NSG — not
    web's to take off."""
    f, c, nsg, _ = _world()
    other = c._placement_rule_bases(c._block_rule_prefix(V6), "batch", "batch-nic",
                                    nic_id("rg-app", "batch-nic"))[0]
    f.network.security_rules.begin_create_or_update("rg-app", "nsg-web", other, _rule(300, "Deny", V6, "10.0.0.5"))
    c.sweep_vm_rules(WEB)
    assert other.lower() in f.nsgs[key(nsg)]["rules"]


# ── The second name (I4A): the first pair turned into an allow toward another VM ─────────────────────

def _turned_first(f, c, nsg) -> str:
    """web's first IPv6 block name taken by an allow someone wrote toward 10.0.0.5 — batch's address."""
    first = c._placement_rule_bases(c._block_rule_prefix(V6), "web", "web-nic", WEB_NIC)[0]
    f.network.security_rules.begin_create_or_update("rg-app", "nsg-web", first, _rule(150, "Allow", "*", "10.0.0.5"))
    return first.lower()


def test_an_ipv6_block_under_its_second_name_is_verified_and_reset():
    """The allow someone made of the first name opens batch, behind the same NSG here: the reset leaves it
    (the guard, I4B) and takes the pair under the second name, as an IPv4's."""
    f, c, nsg, _ = _world()
    f.nics[key(nic_id("rg-app", "batch-nic"))]["nsg"] = nsg
    turned = _turned_first(f, c, nsg)
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    second = _denies_of(f, nsg, V6)
    assert len(second) == 2 and turned not in second and all(RULE_NAME.fullmatch(n) for n in second), second
    assert c.verify_block_ip(V6, WEB)["verified"] is True
    _drop_entries()
    assert c.verify_block_ip(V6, WEB)["verified"] is True
    out = c.sweep_vm_rules(WEB)
    assert _denies_of(f, nsg, V6) == set(), out
    assert turned in f.nsgs[key(nsg)]["rules"]                  # the allow someone wrote: theirs
    assert out["kept_perimeter"] == [], out


def test_two_neighbour_addresses_never_share_a_second_name():
    """Both first names turned: each block under its second — two pairs, never one."""
    f, c, nsg, _ = _world()
    _turned_first(f, c, nsg)
    first_next = c._placement_rule_bases(c._block_rule_prefix(V6_NEXT), "web", "web-nic", WEB_NIC)[0]
    f.network.security_rules.begin_create_or_update("rg-app", "nsg-web", first_next,
                                                    _rule(151, "Allow", "*", "10.0.0.5"))
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    assert c.block_suspicious_ip(V6_NEXT, WEB)["status"] == "blocked"
    assert len(_denies_of(f, nsg, V6)) == len(_denies_of(f, nsg, V6_NEXT)) == 2
    assert not _denies_of(f, nsg, V6) & _denies_of(f, nsg, V6_NEXT)


# ── Away from the NIC, a gone VM, the orphans ────────────────────────────────────────────────────────

def test_a_bare_nics_ipv6_block_on_the_nsg_it_carried_is_taken_off():
    """web's NIC left bare (its NSG taken off by someone), its state lost: the reset looks for its rules on
    every NSG — the IPv6 pair read as a block of web's NIC by its name, taken off (D80)."""
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    _drop_entries()
    f.nics[key(WEB_NIC)]["nsg"] = None
    out = c.sweep_vm_rules(WEB)
    assert _denies_of(f, nsg, V6) == set(), out


def _gone(f):
    """web deleted with its NIC (its NSG stays, as Azure leaves it)."""
    f.nics.pop(key(WEB_NIC))
    f.vms.pop(key(WEB))


def test_a_gone_vms_ipv6_block_is_lifted_by_its_entry():
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    _gone(f)
    out = c.unblock_ip(V6, WEB)
    assert out["status"] == "unblocked", out
    assert _denies_of(f, nsg, V6) == set()


def test_a_gone_vms_ipv6_block_without_its_entry_is_said():
    """Neither its entry nor its NIC: the rule can't be told from another gone VM's — left, and said by the
    unblock, never `not_found`; the orphans' sweep lists it, by its NIC's mark."""
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    pair = _denies_of(f, nsg, V6)
    _drop_entries()
    _gone(f)
    out = c.unblock_ip(V6, WEB)
    assert out["status"] != "not_found", out
    said = " ".join(out.get("failed") or []) + " ".join(out.get("left") or [])
    assert all(n in said.lower() for n in pair), out
    assert _denies_of(f, nsg, V6) == pair
    orphans = {o["rule"].lower() for o in c.find_orphan_rules()}
    assert pair <= orphans, orphans


# ── An IPv4, or one written as IPv6: its name to the byte ────────────────────────────────────────────

def test_an_ipv4_block_keeps_its_name():
    f, c, nsg, s_nsg = _world()
    from glorfindel.providers.azure.nsg import _nic_mark
    assert c.block_suspicious_ip(V4, WEB)["status"] == "blocked"
    base = f"glorfindel-block-198-51-100-7-web-web-nic-{_nic_mark(WEB_NIC)}"
    assert _denies_of(f, nsg, V4) == {base, f"{base}-out"}
    assert c.block_suspicious_ip("203.0.113.9", WEB, scope="subnet")["status"] == "blocked"
    assert _denies_of(f, s_nsg, "203.0.113.9") == {"glorfindel-block-203-0-113-9", "glorfindel-block-203-0-113-9-out"}


def test_an_ipv4_written_as_ipv6_is_named_verified_and_lifted_as_its_ipv4():
    """SEC2b: `::ffff:a.b.c.d` blocked as its IPv4 — and verified as it, the verification given the address
    as the block was (it read a name with `:` in it, never written: unverified)."""
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(MAPPED, WEB)["status"] == "blocked"
    assert c.verify_block_ip(MAPPED, WEB)["verified"] is True
    assert {n.split("-web-")[0] for n in _denies_of(f, nsg, V4)} == {"glorfindel-block-198-51-100-7"}
    assert c.unblock_ip(MAPPED, WEB)["status"] == "unblocked"
    assert _ours(f, nsg) == {}


# ── BLK1: the 7 days and the cap count an IPv6 block as an IPv4 one ──────────────────────────────────

def _blocked_at(ip: str) -> datetime:
    from glorfindel.actions import _load_block_entries
    return datetime.fromisoformat(next(e for e in _load_block_entries(WEB) if e["ip"] == ip)["blocked_at"])


def test_an_ipv6_block_expires_7_days_after_its_last_detection():
    f, c, nsg, _ = _world()
    assert c.block_suspicious_ip(V6, WEB)["status"] == "blocked"
    week = timedelta(seconds=internet_seen.EXPIRY_S)
    assert internet_blocks.expiry_pass(c, _blocked_at(V6) + week - timedelta(minutes=1)) == []
    [r] = internet_blocks.expiry_pass(c, _blocked_at(V6) + week + timedelta(seconds=1))
    assert (r["ip"], r["outcome"], r["kind"]) == (V6, "lifted", "expiry"), r
    assert _ours(f, nsg) == {}


def test_the_cap_counts_an_ipv6_block_as_an_ipv4_one(monkeypatch):
    """Three blocks on an NSG capped at 2, the IPv6 one the oldest: lifted, the others kept."""
    from glorfindel.actions import _update_block_entry
    f, c, nsg, _ = _world()
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 2)
    for ip in (V6, V4, "203.0.113.9"):
        assert c.block_suspicious_ip(ip, WEB)["status"] == "blocked"
    now = datetime.now(timezone.utc)
    for days, ip in ((3, V6), (2, V4), (1, "203.0.113.9")):
        _update_block_entry(WEB, ip, blocked_at=(now - timedelta(days=days)).isoformat())
    [r] = internet_blocks.expiry_pass(c, now)
    assert (r["ip"], r["kind"], r["outcome"]) == (V6, "cap", "lifted"), r
    assert "cap of 2 blocks on NSG rg-app/nsg-web passed (3 placed)" in r["why"]
    assert _denies_of(f, nsg, V6) == set() and _denies_of(f, nsg, V4)
