"""ISO12c (#1694, R-B18): what a merged entry's perimeter pair is said to be follows the flows (docs/design/
registre-isolation.md §4, docs/design/reaffirmation.md §3, docs/azure.md). On the invariant machine's fake Azure
(hermetic, no call to Azure), each oracle read from the world (`_reached`), never from the code's markers.

ISO12 judged the pair by its precedence; a cross review found what it said off the flows:
- an allow a customer's deny drops first said to bypass it (the perimeter alone too);
- an allow toward no address of the subnet said to bypass it;
- the bypass card kept its first text while the state of the two sides changed under the same allows;
- the `-out` deny's priority unread, the inbound one's taken for it: the pair said held;
- the names of a third party's rule written raw in the card;
- and (its review, r1) the perimeter's side unknown — a 429 on the subnet's ranges, the `-out` priority unread —
  closed the card that waited, « holds again ».
The rule: never more open, never more silent, never more disruptive — what is said changes, nothing is written,
the VM's own verdict stays its own.
"""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from .fake_azure import ATTACKER, FakeAzure, _rule_record, key, subnet_id, throttled
from .test_invariant_regressions import _NSG, DB, WEB1, Script, _net
from .test_invariants import _rule
# Its fixture, by its own name (`machine`: the machine's world, built for one test, torn down after it).
from .test_perimeter_precedence import machine as _machine_fixture  # noqa: F401
from .test_perimeter_precedence import (
    _ALLOW, _SUBNET_NSG, _VERDICT_KEYS, _bypass_cards, _merged, _reached, _world,
)
from .test_reassert_gone import _cards, _pass


@pytest.fixture
def machine(_machine_fixture):  # noqa: F811 — the imported fixture, by its name
    return _machine_fixture

_HUB_SUBNET = key(subnet_id("rg-net", "vnet-hub", "app"))
_SSH = dict(access="Allow", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
            destination_port_range="22")


def _put(m, name: str, prio: int, protocol: str = "*", **tpl) -> None:
    """A customer's rule on the subnet's NSG, live and in the design the machine keeps."""
    rec = _rule_record(_rule(name, prio, tpl))
    rec["protocol"] = protocol
    FakeAzure._put_rule(m.fake.nsgs[_SUBNET_NSG], rec)
    m._both(_SUBNET_NSG)[1][name.lower()] = dict(rec)


def _deny_all_in(m, prio: int = 100, protocol: str = "*", port: str = "*") -> None:
    _put(m, f"deny-in-{prio}", prio, protocol=protocol, access="Deny", direction="Inbound",
         source_address_prefix="*", destination_address_prefix="*", destination_port_range=port)


def _perimeter_alone(m) -> None:
    m.block_perimeter(data=Script(DB, DB, None, False))


# ── 1. an earlier deny of the customer ────────────────────────────────────────────────────────────────────────

def test_an_allow_an_earlier_deny_drops_never_bypasses_the_merged_pair(machine):
    """Codex B1: the customer denies every inbound flow at 100, allows 22 at 101, the pair after both. The attacker
    reaches no VM of the subnet. Before ISO12c: `perimeter_bypassed`, the allow at 101 named, and a card. Now: the
    allow is never reached by the attacker — the check is the one of a pair that holds, the pass silent."""
    m = machine(_world())
    _merged(m)
    _deny_all_in(m)
    _put(m, "allow-ssh-101", 101, **_SSH)
    assert not _reached(m, WEB1) and not _reached(m, DB), "the world: the earlier deny drops the attacker"
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert set(check) == _VERDICT_KEYS and check["verified"] is True, check
    report, writes = _pass(m)
    assert not report and not writes and not _bypass_cards(DB)


def test_an_allow_an_earlier_deny_drops_never_bypasses_the_perimeter_alone(machine):
    """The same on the perimeter block alone (its reading is the merged one's): `False`, bypassed, before; held now."""
    m = machine(_world())
    _perimeter_alone(m)
    _deny_all_in(m)
    _put(m, "allow-ssh-101", 101, **_SSH)
    assert not _reached(m, WEB1), "the world: the earlier deny drops the attacker"
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True and "shadowed_by" not in check, check


@pytest.mark.parametrize("protocol, port", [("Tcp", "*"), ("*", "22")])
def test_a_narrower_earlier_deny_keeps_the_allow_said(machine, protocol, port):
    """The witness: a deny before the allow that leaves some of the attacker's flows (UDP; the TCP of another port
    is not the threat's, but the reading is the strict one of `_dropped_first`): the allow stays said — a bypass
    said of a pair the attacker still passes, never a pair said held where a flow reaches the subnet."""
    m = machine(_world())
    _merged(m)
    _deny_all_in(m, protocol=protocol, port=port)
    _put(m, "allow-ssh-101", 101, **_SSH)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    if _reached(m, WEB1):
        assert [f["rule"] for f in check.get("perimeter_bypassed") or []] == ["allow-ssh-101"], check
    else:       # every flow of the threat dropped, the reading strict: said all the same (noise, never silence)
        assert check.get("perimeter_bypassed") or check.get("perimeter_precedence_unknown"), check


# ── 2. an allow toward no address of the subnet ───────────────────────────────────────────────────────────────

def _subnet_space(m, *prefixes: str) -> None:
    m.fake.subnets[_HUB_SUBNET]["prefixes"] = list(prefixes)


def test_an_allow_toward_no_address_of_the_subnet_never_bypasses_the_merged_pair(machine):
    """Codex B2: the allow at 101 aims at 192.0.2.0/24 only, out of the subnet's 10.0.0.0/24. No VM of the subnet
    is reached; it was said bypassed (the protected side read as « any »). Now: the subnet's range read, the allow
    out of it, the pair holds — said as such, nothing on a card."""
    m = machine(_world())
    _subnet_space(m, "10.0.0.0/24")
    _merged(m)
    _put(m, "allow-ssh-101", 101, **{**_SSH, "destination_address_prefix": "192.0.2.0/24"})
    assert not _reached(m, WEB1) and not _reached(m, DB)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert set(check) == _VERDICT_KEYS and check["verified"] is True, check
    report, writes = _pass(m)
    assert not report and not writes and not _bypass_cards(DB)


def test_an_allow_toward_no_address_of_the_subnet_never_bypasses_the_perimeter_alone(machine):
    m = machine(_world())
    _subnet_space(m, "10.0.0.0/24")
    _perimeter_alone(m)
    _put(m, "allow-ssh-101", 101, **{**_SSH, "destination_address_prefixes": ["192.0.2.0/24", "198.51.100.7"],
                                     "destination_address_prefix": None})
    assert not _reached(m, WEB1)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True and "shadowed_by" not in check, check


@pytest.mark.parametrize("dest", ["10.0.0.0/25", "10.0.0.4", "10.0.0.0/16", "VirtualNetwork"])
def test_an_allow_toward_an_address_of_the_subnet_still_bypasses(machine, dest):
    """The witness: the allow's range meets the subnet's (a VM's address, a range that holds it, a tag) — bypassed
    as before, the world agreeing."""
    m = machine(_world())
    _subnet_space(m, "10.0.0.0/24")
    _merged(m)
    _put(m, "allow-ssh-101", 101, **{**_SSH, "destination_address_prefix": dest})
    assert _reached(m, WEB1)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert [f["rule"] for f in check.get("perimeter_bypassed") or []] == ["allow-ssh-101"], check


def test_an_allow_whose_place_in_the_subnet_cannot_be_read_is_said_unknown_never_held(machine):
    """The subnet's range not read (none on the subnet as read): an allow toward a range that holds no address the
    check knows is not proven outside — `perimeter_precedence_unknown`, the allow named, never held."""
    m = machine(_world())
    _merged(m)
    _put(m, "allow-ssh-101", 101, **{**_SSH, "destination_address_prefix": "192.0.2.0/24"})
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True and "perimeter_bypassed" not in check, check
    assert check.get("perimeter_precedence_unknown") == ["allow-ssh-101"], check


# ── 3. the card follows the state of both sides ───────────────────────────────────────────────────────────────

def _vm_denies(m) -> list[str]:
    """The VM's own inbound denies on the subnet's NSG (one NSG for all: `_net(subnet_nsg=[])`)."""
    return sorted(n for n, r in m.fake.nsgs[_SUBNET_NSG]["rules"].items()
                  if "-db--01-" in n and r["direction"] == "Inbound")


def _vm_first(m, first: bool) -> None:
    """The VM's own inbound denies moved before the customer's allow at 105 (100, 102), or back after it."""
    for n, prio in zip(_vm_denies(m), (100, 102) if first else (200, 210)):
        m.fake.nsgs[_SUBNET_NSG]["rules"][n]["priority"] = prio


def _one_nsg(machine, vm_first: bool):
    m = machine(_net(subnet_nsg=[]))
    _merged(m)
    _vm_first(m, vm_first)
    _put(m, "allow-ssh-105", 105, **_SSH)
    assert _reached(m, WEB1) and _reached(m, DB) is not vm_first, "the world"
    return m


_VM_HELD = "Db--01 itself stays blocked by its own rules"
_VM_BYPASSED = f"The block of {ATTACKER} on Db--01 is bypassed"


def test_the_card_says_the_vm_reached_once_its_own_deny_passes_after_the_allow(machine):
    """Codex B3: the card said « Db--01 itself stays blocked » (its own denies first); the VM's denies moved after
    the allow, the VM reached — the allows the same, its id the same, the card kept its text. Now: one card, its
    text the state now (the VM said reached, never « stays blocked »), nothing written; said once."""
    m = _one_nsg(machine, vm_first=True)
    _, writes = _pass(m)
    (card,) = _bypass_cards(DB)
    assert _VM_HELD in card["reason"] and _VM_BYPASSED not in card["reason"] and not writes, card["reason"]
    _vm_first(m, False)
    assert _reached(m, DB), "the world: the VM reopened"
    report, writes = _pass(m)
    (now,) = _bypass_cards(DB)
    assert now["id"] == card["id"] and not writes, (now, writes)
    assert _VM_BYPASSED in now["reason"] and _VM_HELD not in now["reason"], now["reason"]
    assert "on nsg-subnet is bypassed" in now["reason"], now["reason"]
    assert [r["outcome"] for r in report] == ["bypassed"], report
    report, writes = _pass(m)
    assert not report and not writes and len(_bypass_cards(DB)) == 1, "said once while it lasts"


def test_the_card_says_the_vm_held_again_once_its_own_deny_passes_first(machine):
    """The other way: the card said both bypassed; the VM's denies moved before the allow, the VM held — the card
    said its block bypassed still. Now: « stays blocked », its own block no longer said bypassed, one card."""
    m = _one_nsg(machine, vm_first=False)
    _pass(m)
    (card,) = _bypass_cards(DB)
    assert _VM_BYPASSED in card["reason"] and _VM_HELD not in card["reason"], card["reason"]
    _vm_first(m, True)
    assert not _reached(m, DB) and _reached(m, WEB1), "the world: the VM held, the subnet reached"
    _, writes = _pass(m)
    (now,) = _bypass_cards(DB)
    assert now["id"] == card["id"] and not writes, (now, writes)
    assert _VM_HELD in now["reason"] and _VM_BYPASSED not in now["reason"], now["reason"]


def test_a_card_acknowledged_is_said_again_once_the_vm_it_said_held_is_reached(machine):
    """Acknowledged while it said the VM held: the VM reached since, a new card says it — never silenced by an
    acknowledgement of something else (never more silent)."""
    from glorfindel import escalations
    m = _one_nsg(machine, vm_first=True)
    _pass(m)
    (card,) = _bypass_cards(DB)
    escalations.resolve(card["id"])                     # the operator's word, no note
    report, _ = _pass(m)
    assert not report and not _bypass_cards(DB), "acknowledged, the state the same: silent"
    _vm_first(m, False)
    report, writes = _pass(m)
    (now,) = _bypass_cards(DB)
    assert _VM_BYPASSED in now["reason"] and not writes, now["reason"]
    assert [r["outcome"] for r in report] == ["bypassed"], report


# ── 4. one direction's priority unread ────────────────────────────────────────────────────────────────────────

def _out_priority_unread(m, monkeypatch) -> None:
    """The listing gives the pair's `-out` deny without its priority (a projection of the SDK): read nowhere else."""
    rules = m.connector._network.security_rules
    real = rules.list

    def listing(rg, name):
        return [SimpleNamespace(**{**vars(r), "priority": None})
                if r.name.lower() == f"glorfindel-block-{ATTACKER.replace('.', '-')}-out" else r
                for r in real(rg, name)]
    monkeypatch.setattr(rules, "list", listing)


def _out_after_an_allow(m) -> None:
    """The pair's `-out` moved to 4000, a customer's allow out to anywhere at 3000: the subnet reaches the attacker."""
    m.fake.nsgs[_SUBNET_NSG]["rules"][f"glorfindel-block-{ATTACKER.replace('.', '-')}-out"]["priority"] = 4000
    _put(m, "allow-out-3000", 3000, access="Allow", direction="Outbound", source_address_prefix="*",
         destination_address_prefix="*", destination_port_range="*")


def test_the_out_priority_unread_never_reads_the_pair_held(machine, monkeypatch):
    """Codex B4: the `-out` deny's priority unread, the inbound one's taken for it — an allow out at 3000 read after
    a deny at 200, the pair said held, the subnet reaching the attacker. Now: `perimeter_precedence_unknown`, its
    NSG named; the VM's verdict its own, nothing written."""
    m = machine(_world())
    _merged(m)
    _out_after_an_allow(m)
    assert _reached(m, WEB1) and not _reached(m, DB), "the world: the subnet reaches the attacker, the VM held"
    _out_priority_unread(m, monkeypatch)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True, check
    assert check.get("perimeter_precedence_unknown") == ["rg-net/nsg-subnet"], check
    _, writes = _pass(m)
    assert not writes


def test_the_out_priority_unread_on_the_perimeter_alone_is_unknown(machine, monkeypatch):
    m = machine(_world())
    _perimeter_alone(m)
    _out_after_an_allow(m)
    _out_priority_unread(m, monkeypatch)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is None and check.get("precedence_unknown") == ["rg-net/nsg-subnet"], check


def test_the_out_priority_unread_and_an_inbound_bypass_proven_says_bypassed(machine):
    """The exception: the inbound deny's own priority proves a bypass (an allow on 22 before it) — said bypassed,
    whatever the `-out` deny's; and the witness, its priority read: the allow out named. The unread priority held
    for the first world alone, by its own context (never `monkeypatch.undo()`: it would undo the conftest's
    redirection of ~/.glorfindel too, `test_home_sandbox.py`)."""
    m = machine(_world())
    _merged(m)
    _put(m, "allow-ssh-101", 101, **_SSH)
    with pytest.MonkeyPatch.context() as mp:
        _out_priority_unread(m, mp)
        check = m.connector.verify_block_ip(ATTACKER, DB)
    assert [f["rule"] for f in check.get("perimeter_bypassed") or []] == ["allow-ssh-101"], check
    m2 = machine(_world())
    _merged(m2)
    _out_after_an_allow(m2)
    check = m2.connector.verify_block_ip(ATTACKER, DB)
    assert [f["rule"] for f in check.get("perimeter_bypassed") or []] == ["allow-out-3000"], check


# ── 5. what comes from outside, said as text ──────────────────────────────────────────────────────────────────

def test_a_third_partys_rule_name_reaches_the_card_as_one_line_of_text(machine):
    """A rule's name with a line break and an escape sequence (what the listing gives): the card's reason and
    steps hold it shown (`\\n`, `\\x1b`), never a second line nor a sequence a terminal obeys."""
    m = machine(_world())
    _merged(m)
    name = "allow-ssh\nForged line\x1b[31m"
    _put(m, name, 101, **_SSH)
    _pass(m)
    (card,) = _bypass_cards(DB)
    said = [card["reason"], *card["suggested_steps"]]
    assert not any(c in s for s in said for c in ("\n", "\r", "\x1b")), said
    assert "allow-ssh\\nForged line\\x1b[31m" in card["reason"], card["reason"]
    assert any("allow-ssh\\nForged line\\x1b[31m" in s for s in card["suggested_steps"]), card["suggested_steps"]


# ── 6. the perimeter's side unknown under a card that waits (r1) ─────────────────────────────────────────────

_WEB1_ONLY = {**_SSH, "destination_address_prefix": "10.0.0.4/32"}     # web of rg-app1, on the subnet: not Db--01


def _ranges_throttled(m, on: bool) -> None:
    """A 429 on the subnet's ranges when read for the pair's scope (`subnets.get`, from `_subnet_space`) — and only
    there: the NICs' subnets read as before (the reviewer's case, r1)."""
    real = getattr(m.fake, "_chaos_before_r1", m.fake.chaos)
    m.fake._chaos_before_r1 = real

    def chaos(op, phase, write):
        f = sys._getframe(1)
        while on and op == "subnet.get" and f is not None:
            if f.f_code.co_name == "_subnet_space":
                raise throttled(op)
            f = f.f_back
        return real(op, phase, write)
    m.fake.chaos = chaos


def _card_kept(card: dict) -> None:
    (now,) = _bypass_cards(DB)
    assert (now["id"], now["reason"], now["suggested_steps"]) == (card["id"], card["reason"],
                                                                 card["suggested_steps"]), (card, now)


def test_the_subnet_ranges_unread_never_close_the_card_as_held(machine):
    """r1: the merged entry, Db--01 held by its own rules, an allow on 22 toward web's address alone (another VM of
    the subnet) at 101 — the card says the perimeter bypassed. A 429 on the subnet's ranges at the next pass: the
    pair said unknown (`perimeter_precedence_unknown`), web still reached. Before: the card closed, « No longer
    bypassed: Glorfindel's deny holds again » — a 429 said held. Now: the card waits, its text the same, nothing
    written; the ranges read again, it says the same, once."""
    m = machine(_world())
    _subnet_space(m, "10.0.0.0/16")
    _merged(m)
    _put(m, "allow-ssh-101", 101, **_WEB1_ONLY)
    assert _reached(m, WEB1) and not _reached(m, DB), "the world: the subnet reached, the VM held by its own rules"
    _pass(m)
    (card,) = _bypass_cards(DB)
    assert "on nsg-subnet is bypassed" in card["reason"] and _VM_HELD in card["reason"], card["reason"]
    _ranges_throttled(m, True)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is True and "perimeter_bypassed" not in check, check
    assert check.get("perimeter_precedence_unknown") == ["allow-ssh-101"], check
    assert _reached(m, WEB1), "the world: still reached"
    report, writes = _pass(m)
    assert not report and not writes, (report, writes)
    _card_kept(card)
    _ranges_throttled(m, False)
    report, writes = _pass(m)
    assert not report and not writes, (report, writes)
    _card_kept(card)


def test_the_out_priority_unread_never_closes_the_card_as_held(machine, monkeypatch):
    """The same through the other unknown ISO12c made: the `-out` deny's priority unread. The card said the
    perimeter bypassed (an allow out before it); its priority unread at the next pass, the card waits as it was."""
    m = machine(_world())
    _merged(m)
    _out_after_an_allow(m)
    assert _reached(m, WEB1) and not _reached(m, DB), "the world"
    _pass(m)
    (card,) = _bypass_cards(DB)
    assert "on nsg-subnet is bypassed" in card["reason"], card["reason"]
    rules = m.connector._network.security_rules
    real = rules.list
    _out_priority_unread(m, monkeypatch)
    assert m.connector.verify_block_ip(ATTACKER, DB).get("perimeter_precedence_unknown") == ["rg-net/nsg-subnet"]
    report, writes = _pass(m)
    assert not report and not writes, (report, writes)
    _card_kept(card)
    monkeypatch.setattr(rules, "list", real)
    report, writes = _pass(m)
    assert not report and not writes, (report, writes)
    _card_kept(card)


@pytest.mark.parametrize("unread", ["ranges", "out"])
def test_the_perimeter_alone_unknown_keeps_its_card(machine, monkeypatch, unread):
    """The witness, the perimeter block alone: its pair is its own verdict — unknown, `verified: None`, the card
    waits as before (no new path)."""
    m = machine(_world())
    _subnet_space(m, "10.0.0.0/16")
    _perimeter_alone(m)
    if unread == "ranges":
        _put(m, "allow-ssh-101", 101, **_WEB1_ONLY)
    else:
        _out_after_an_allow(m)
    _pass(m)
    (card,) = _bypass_cards(DB)
    if unread == "ranges":
        _ranges_throttled(m, True)
    else:
        _out_priority_unread(m, monkeypatch)
    assert m.connector.verify_block_ip(ATTACKER, DB)["verified"] is None
    _, writes = _pass(m)
    assert not writes
    _card_kept(card)


def _vm_out_after(m, prio: int) -> None:
    """The VM's own outbound denies on the subnet's NSG moved to `prio` and after."""
    outs = sorted(n for n, r in m.fake.nsgs[_SUBNET_NSG]["rules"].items()
                  if "-db--01-" in n and r["direction"] == "Outbound")
    for i, n in enumerate(outs):
        m.fake.nsgs[_SUBNET_NSG]["rules"][n]["priority"] = prio + i


def test_the_out_priority_unread_keeps_the_perimeter_on_a_card_that_says_both(machine, monkeypatch):
    """One subnet NSG, an allow out at 3000 before the VM's own `-out` and the pair's: the card says both bypassed.
    The pair's `-out` priority unread at the next pass, the VM's side the same: the card keeps saying both, never
    the perimeter dropped from it on an unknown."""
    m = machine(_net(subnet_nsg=[]))
    _merged(m)
    _vm_out_after(m, 4001)
    _out_after_an_allow(m)
    _pass(m)
    (card,) = _bypass_cards(DB)
    assert _VM_BYPASSED in card["reason"] and "on nsg-subnet is bypassed" in card["reason"], card["reason"]
    _out_priority_unread(m, monkeypatch)
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is False and check.get("perimeter_precedence_unknown"), check
    _, writes = _pass(m)
    assert not writes, writes
    _card_kept(card)


# ── 4. the VM unread, the perimeter bypassed for sure (ISO12b, #1830, Q16 A) ──────────────────────────────────────

_DB_NSG = key(_NSG.format(rg="rg-app1", name="nsg-db-nic-0"))
_SAID_UNVERIFIED = "The perimeter pair on nsg-subnet is bypassed: the other VMs of the subnet are reached."


def _vm_unknown(m) -> None:
    """An allow by service tag on 22 before Db--01's own block, on its NIC's NSG: its membership unread, the VM's
    side unknown (`verified: None`) — the world's, never a marker of the code."""
    rec = _rule_record(_rule("allow-storage-101", 101, dict(
        access="Allow", direction="Inbound", source_address_prefix="Storage", destination_address_prefix="*",
        destination_port_range="22")))
    FakeAzure._put_rule(m.fake.nsgs[_DB_NSG], rec)
    m._both(_DB_NSG)[1]["allow-storage-101"] = dict(rec)


def _unverified_cards(vm: str) -> list[dict]:
    return _cards(vm, escalation_type="unverified")


def test_the_perimeter_bypassed_under_an_unverified_vm_is_said_on_its_card(machine):
    """Q16 A (07/12): the VM's check concludes nothing (an allow by tag before its own block), the perimeter pair
    read bypassed for sure (the customer's allow on 22 before it, the subnet's other VM reached). Before ISO12b:
    the « unverified » card said the check inconclusive, nothing of the perimeter — a fact said nowhere. Now: one
    sentence more on that card, the NSG named; no card more, nothing written; said once while it lasts; the allow
    removed, the sentence goes, the same card."""
    m = machine(_world())
    _merged(m)
    _vm_unknown(m)
    _, writes = _pass(m)
    (card,) = _unverified_cards(DB)
    assert _SAID_UNVERIFIED not in card["reason"] and not writes, card["reason"]
    _put(m, _ALLOW, 101, **_SSH)
    assert _reached(m, WEB1), "the world: the subnet's other VM reached"
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is None and [f["rule"] for f in check.get("perimeter_bypassed") or []] == [_ALLOW]
    report, writes = _pass(m)
    (now,) = _unverified_cards(DB)
    assert now["id"] == card["id"] and not writes, (now, writes)
    assert now["reason"].endswith(_SAID_UNVERIFIED) and now["reason"].startswith(card["reason"]), now["reason"]
    assert not _bypass_cards(DB), "no card more (Q16 A)"
    report, writes = _pass(m)
    assert not report and not writes and _unverified_cards(DB) == [now], "said once while it lasts"
    m._customer_removes_rule(Script(_SUBNET_NSG, _ALLOW))
    _, writes = _pass(m)
    (back,) = _unverified_cards(DB)
    assert back["id"] == card["id"] and back["reason"] == card["reason"] and not writes, back["reason"]


def test_the_perimeter_bypassed_is_said_on_a_new_unverified_card(machine):
    """The card born with it: the VM unread and the perimeter bypassed at the first pass — the sentence from the
    start, in the pass's report too."""
    m = machine(_world())
    _merged(m)
    _vm_unknown(m)
    _put(m, _ALLOW, 101, **_SSH)
    report, writes = _pass(m)
    (card,) = _unverified_cards(DB)
    assert card["reason"].endswith(_SAID_UNVERIFIED) and not writes, card["reason"]
    assert [r["detail"] for r in report if r["outcome"] == "unverified"] == [card["reason"]], report


@pytest.mark.parametrize("tag", [None, "AzureCloud"], ids=["held", "maybe"])
def test_a_perimeter_held_or_maybe_bypassed_adds_nothing_to_the_unverified_card(machine, tag):
    """The witness: the perimeter held (no allow before it), or maybe bypassed (an allow by tag before it:
    `perimeter_precedence_unknown`) — the card says the check inconclusive and nothing of the perimeter: never a
    « may be » said as a certainty."""
    m = machine(_world())
    _merged(m)
    _vm_unknown(m)
    if tag:
        _put(m, "allow-tag-101", 101, **{**_SSH, "source_address_prefix": tag})
    check = m.connector.verify_block_ip(ATTACKER, DB)
    assert check["verified"] is None and "perimeter_bypassed" not in check, check
    _pass(m)
    (card,) = _unverified_cards(DB)
    assert "perimeter" not in card["reason"], card["reason"]
