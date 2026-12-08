"""BLK2b4 (#1822): the migration into the grouped pair, the promotion's proof, the admission, the fake's limits.

docs/design/blocage-groupe.md §7, §8, §10, §11, §14: behind its switch (`grouped_names.GROUPED`), off — only these
tests turn it on.
- the migration (BLK2-Q1 « Watch partout », `human_only` included: the form only): written before it removes,
  under the VM's lock, resumable; an old pair an allow separates from the grouped pair stays (I4D, both names);
- the promotion takes the address out of the grouped pair only once the perimeter is proven to cover it;
- the admission counts the NSG as it will be, by direction, BLK1's room first; BLK1 counts a coexistence once;
- the fake Azure refuses past the limits of Azure's page (HYPOTHESES, to measure on the bench: M1–M5).

On the in-memory Azure (fake_azure.py). The oracle: the fake's rules, the flows they let through (`open_flows`)
and the state on disk — never a mark of the code. Documentation addresses (RFC 5737). No Azure, no model.
"""
from __future__ import annotations

import pytest
from azure.core.exceptions import HttpResponseError

from glorfindel import escalations
from glorfindel.config import AutonomyConfig
from glorfindel.providers.azure import grouped_names

from .fake_azure import INTERNET, Crash, FakeAzure, _rule_record, open_flows
from . import test_grouped_block as _g
from .test_grouped_block import (
    A,
    B,
    NIC_IP,
    WEB,
    WEB_NIC,
    _block_by_hand,
    _entries,
    _names,
    _pair,
    _put,
    _rule,
    _rules,
    _sides,
    _world,
)

home, grouped = _g.home, _g.grouped                # the fixtures: `home` autouse, the switch on

PROBES = (("in", A, 22), ("out", A, 443), ("in", B, 22), ("out", B, 443), ("in", INTERNET, 22))


def _ours(f, nsg) -> list[str]:
    return sorted(n for n in _rules(f, nsg) if n.startswith("glorfindel-"))


def _per_address(f, nsg) -> list[str]:
    return [n for n in _ours(f, nsg) if not grouped_names.is_grouped_name(n)]


def _flows(f):
    return open_flows(f.snapshot(), WEB, PROBES)


def _open(f, direction: str, addr: str, port: int) -> bool:
    return ("web-nic", NIC_IP, direction, addr, port) in _flows(f)


def _two_by_hand(f, nsg):
    _block_by_hand(f, nsg, A)
    _block_by_hand(f, nsg, B)
    assert len(_per_address(f, nsg)) == 4 and not any(grouped_names.is_grouped_name(n) for n in _ours(f, nsg))


def _migrated_cards() -> list[dict]:
    return [e for e in escalations.pending() if e.get("escalation_type") == "grouped_migrated"]


# ── Off: nothing ────────────────────────────────────────────────────────────────────────────────────────

def test_off_the_migration_reads_nothing_writes_nothing():
    from glorfindel.response.grouped_migration import migrate_pass
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    before = dict(_rules(f, nsg))
    assert c.migrate_grouped(WEB)["status"] == "off"
    assert migrate_pass(c, AutonomyConfig()) == []
    assert _rules(f, nsg) == before and not _migrated_cards()


# ── The migration (§7) ──────────────────────────────────────────────────────────────────────────────────

def test_two_pairs_per_address_move_into_one_grouped_pair_the_flows_unchanged(grouped):
    f, c, nsg, _, _ = _world()
    _two_by_hand(f, nsg)
    flows = _flows(f)
    out = c.migrate_grouped(WEB)
    assert out["status"] == "migrated" and len(out["migrated"]) == 2, out
    assert _per_address(f, nsg) == [] and _ours(f, nsg) == [_names()[0], f"{_names()[0]}-out"]
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {A, B} and _sides(outb, "destination") == {A, B}
    assert _flows(f) == flows, "the form only: the same flows refused"
    e = _entries()
    for ip in (A, B):
        assert [p.get("grouped") for p in e[ip]["placements"]] == [True], e[ip]
        assert e[ip]["rule"] == _names()[0] and e[ip]["nsg"].lower() == "rg-app/nsg-web"
        assert not {"migrating_from", "placing_on", "placing_at"} & set(e[ip])
    (card,) = _migrated_cards()
    assert "human_only included" in card["reason"] and "the form only" in card["reason"]
    assert c.migrate_grouped(WEB)["status"] == "nothing" and len(_migrated_cards()) == 1


def test_a_grouped_put_refused_leaves_the_old_pair_and_the_reprise_ends_it(grouped):
    """M2570: written before it removes — the grouped PUT refused, the old pair per address still refuses A; the
    next pass ends the move."""
    f, c, nsg, _, chaos = _world()
    _block_by_hand(f, nsg, A)
    flows = _flows(f)
    per = _per_address(f, nsg)
    chaos.arm("rule.write", "before", chaos.seen.get(("rule.write", "before"), 0) + 1,
              HttpResponseError(message="(InternalServerError) refused"))
    out = c.migrate_grouped(WEB)
    assert out["status"] == "partial" and out["failed"], out
    assert _per_address(f, nsg) == per and _flows(f) == flows
    assert _entries()[A].get("migrating_from"), "its mark: a reprise to come"
    assert c.migrate_grouped(WEB)["status"] == "migrated"
    assert _per_address(f, nsg) == [] and _flows(f) == flows
    assert not {"migrating_from", "placing_on"} & set(_entries()[A])


def test_a_crash_at_the_old_pairs_delete_keeps_both_placements_then_the_reprise(grouped):
    """M2588: the grouped placement persisted beside the old one before the old pair is taken off — a crash at
    its delete leaves an entry that names every pair Azure holds."""
    f, c, nsg, _, chaos = _world()
    _block_by_hand(f, nsg, A)
    old = _entries()[A]["placements"][0]["rule"]
    chaos.arm("rule.delete", "before", chaos.seen.get(("rule.delete", "before"), 0) + 1, Crash("cut"))
    with pytest.raises(Crash):
        c.migrate_grouped(WEB)
    rules = {p["rule"] for p in _entries()[A]["placements"]}
    assert old in rules and _names()[0] in rules, _entries()[A]
    assert old.lower() in _rules(f, nsg) and _pair(f, nsg)[0] is not None
    assert c.migrate_grouped(WEB)["status"] == "migrated"
    assert [p["rule"] for p in _entries()[A]["placements"]] == [_names()[0]] and _per_address(f, nsg) == []


def test_an_old_pair_an_allow_separates_from_the_grouped_pair_stays_said(grouped):
    """M2571 (I4D): the deny per address at 200, an allow at 201, the grouped pair at 202 — taken off, A passed
    through that allow. The old pair stays, Azure and the entry alike, said."""
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    per = _per_address(f, nsg)
    _put(f, "rg-app", "nsg-web", "allow-ssh", _rule(201, "Allow", "198.51.100.0/24", NIC_IP, port="22"))
    flows = _flows(f)
    out = c.migrate_grouped(WEB)
    assert _pair(f, nsg)[0]["priority"] == 202
    assert _per_address(f, nsg) == per and _flows(f) == flows
    assert any("before_allow" in k for k in out["kept"]), out
    assert {p["rule"] for p in _entries()[A]["placements"]} == {per[0], _names()[0]}


def test_an_old_pair_under_its_second_name_is_judged_by_i4d_too(grouped):
    """M5565 (M2516's defect): the old pair under the NIC's second name, an allow between it and the grouped
    pair — kept as the first name's would be."""
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    first, second = c._placement_rule_bases(c._block_rule_prefix(A), "web", "web-nic", WEB_NIC)
    rules = _rules(f, nsg)
    for a, b in ((first, second), (f"{first}-out", f"{second}-out")):
        rec = rules.pop(a.lower())
        rec["name"] = b
        rules[b.lower()] = rec
    from glorfindel.response.state import _update_block_entry
    e = _entries()[A]
    _update_block_entry(WEB, A, rule=second, placements=[{**p, "rule": second} for p in e["placements"]])
    _put(f, "rg-app", "nsg-web", "allow-ssh", _rule(201, "Allow", "198.51.100.0/24", NIC_IP, port="22"))
    flows = _flows(f)
    out = c.migrate_grouped(WEB)
    assert second.lower() in _rules(f, nsg) and f"{second}-out".lower() in _rules(f, nsg), out
    assert _flows(f) == flows and any("before_allow" in k for k in out["kept"]), out


def test_an_old_pair_on_the_subnets_nsg_moves_into_the_grouped_pair_there(grouped):
    """The move where the old pair is (ISO4b's `alt_nsg`): the subnet's NSG, the NIC's addresses on its side."""
    f, c, nsg, s_nsg, _ = _world()
    _put(f, "rg-app", "nsg-web", "allow-a", _rule(150, "Allow", A, NIC_IP))
    _block_by_hand(f, nsg, A)
    assert _per_address(f, s_nsg) and not _per_address(f, nsg), "the old pair on the subnet's NSG (ISO4b)"
    flows = _flows(f)
    assert c.migrate_grouped(WEB)["status"] == "migrated"
    assert _per_address(f, s_nsg) == [] and _flows(f) == flows
    inb, _ = _pair(f, s_nsg)
    assert _sides(inb, "source") == {A} and _sides(inb, "destination") == {NIC_IP}


def test_an_old_pair_gone_from_azure_is_never_written_by_the_migration(grouped):
    """M2591 (BLK2-Q1: the form only): the old pair no longer on Azure — the migration writes no block, it says
    it, the reassertion's to judge (by the VM's mode)."""
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    for n in _per_address(f, nsg):
        _rules(f, nsg).pop(n)
    out = c.migrate_grouped(WEB)
    assert _ours(f, nsg) == [] and out["status"] == "kept", out
    assert "nothing written" in out["kept"][0]


def test_a_half_alone_or_a_turned_pair_is_left_as_it_is(grouped):
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    inb = _per_address(f, nsg)[0]
    _rules(f, nsg)[inb]["access"] = "Allow"
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and "I4B" in out["kept"][0] and not _pair(f, nsg)[0], out


def test_the_watchs_pass_moves_a_human_only_vm_too(grouped):
    """M5570 (BLK2-Q1 « Watch partout »): every mode, `human_only` included — the form only; never on a
    configuration it can't read."""
    from glorfindel.response.grouped_migration import migrate_pass
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    assert migrate_pass(c, None) == [] and _per_address(f, nsg)
    autonomy = AutonomyConfig()
    assert autonomy.resolve("web") == "human_only"
    rows = migrate_pass(c, autonomy)
    assert [(r["vm"], r["outcome"]) for r in rows] == [("web", "migrated")], rows
    assert _per_address(f, nsg) == [] and _sides(_pair(f, nsg)[0], "source") == {A}


def test_the_migration_holds_the_vms_lock(grouped, monkeypatch):
    """M2572: the lists of the VM rewritten under its lock (`_one_writer`, connector.py)."""
    from glorfindel.actions import AzureConnector
    from glorfindel.response.locks import holds_vm_lock
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    held: list[bool] = []
    real = AzureConnector._migrate_on

    def spy(self, *a, **k):
        held.append(holds_vm_lock())
        return real(self, *a, **k)
    monkeypatch.setattr(AzureConnector, "_migrate_on", spy)
    c.migrate_grouped(WEB)
    assert held == [True]


# ── The promotion's proof of coverage (§8) ──────────────────────────────────────────────────────────────

def test_a_promotion_keeps_the_address_when_an_allow_lies_before_the_perimeter(grouped):
    """M2576: the grouped pair on the NIC's NSG, the perimeter on the subnet's behind a customer's allow of A —
    the address taken out of the grouped pair, A passed. It stays, said."""
    f, c, nsg, s_nsg, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _put(f, "rg-net", "nsg-subnet", "allow-partner", _rule(199, "Allow", A, "*"))
    out = c.block_suspicious_ip(A, WEB, scope="subnet", replace=True)
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}, out
    assert not _open(f, "out", A, 443)
    assert any("an allow lies between" in g for g in out.get("kept_rules") or out.get("guarded") or []), out


def test_a_promotion_with_its_proof_takes_the_address_out(grouped):
    f, c, nsg, s_nsg, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    out = c.block_suspicious_ip(A, WEB, scope="subnet", replace=True)
    assert _sides(_pair(f, nsg)[0], "source") == {B}, out
    assert not _open(f, "out", A, 443)


def test_a_promotion_says_a_member_the_rejudgement_abandoned(grouped, monkeypatch):
    """BLK2b2's limit (a): a member abandoned at the promotion's rewrite is in its result."""
    from glorfindel.response import policy
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    inb, outb = _pair(f, nsg)                 # B gone from Azure, now protected: abandoned at the rewrite
    inb["source_address_prefixes"], outb["destination_address_prefixes"] = [A, "198.51.100.200"], [A]
    real = policy.blockable_ip

    def guard(ip, *a, **k):
        if ip == B:
            raise ValueError("protected now")
        return real(ip, *a, **k)
    monkeypatch.setattr(policy, "blockable_ip", guard)
    monkeypatch.setattr("glorfindel.providers.azure.grouped_guards.blockable_ip", guard)
    out = c.block_suspicious_ip(A, WEB, scope="subnet", replace=True)
    said = " ".join(out.get("kept_rules") or out.get("guarded") or [])
    assert B in said and "BLK2-Q6" in said, out


# ── The admission (§10) and BLK1's count ────────────────────────────────────────────────────────────────

def _seed(f, nsg, n, start=1000, **rule):
    for i in range(n):
        rec = _rule_record(_rule(start + i, "Allow", "192.0.2.1", "*", **rule))
        rec["name"] = f"client-{i}"
        _rules(f, nsg)[rec["name"].lower()] = rec


def test_an_nsg_past_its_rules_refuses_the_grouped_pair_nothing_written(grouped):
    f, c, nsg, _, _ = _world()
    _seed(f, nsg, 1999)
    with pytest.raises(Exception, match="nsg_full") as exc:
        c.block_suspicious_ip(A, WEB)
    assert "2001 rules" in str(exc.value) and _ours(f, nsg) == []
    _rules(f, nsg).pop("client-0")
    assert c.block_suspicious_ip(A, WEB)["status"] == "blocked"


def test_a_side_past_its_addresses_refuses_by_direction(grouped):
    f, c, nsg, _, _ = _world()
    for i in range(3):                       # 5,999 sources: the inbound rule's A and the NIC's side go past
        rec = _rule_record(_rule(300 + i, "Allow", "192.0.2.1", "*"))
        rec["name"], rec["source_address_prefix"] = f"wide-{i}", None
        rec["source_address_prefixes"] = [f"10.{i}.{j // 250}.{j % 250}" for j in range(2000 - (i == 2))]
        _rules(f, nsg)[rec["name"]] = rec
    with pytest.raises(Exception, match="nsg_full: .* sources"):
        c.block_suspicious_ip(A, WEB)
    assert _ours(f, nsg) == []


def test_a_pair_past_200_waits_for_blk1_unless_it_can_make_room(grouped):
    """M5571 (E5): the admission never refuses before BLK1 made room — 200 addresses of the Internet in the pair,
    the 201st written (BLK1 lifts the oldest); all placed by hand, refused."""
    from glorfindel.response.state import _save_block_state, _update_block_entry
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    placed = [dict(p) for p in _entries()[A]["placements"]]
    others = [f"198.51.100.{i}" for i in range(10, 209)]
    for ip in others:
        _save_block_state("web", ip, WEB, nsg="rg-app/nsg-web", nsg_scope="nic", rule=_names()[0], scoped=True,
                          placements=placed)
    out = c.block_suspicious_ip(B, WEB)
    assert out["status"] == "blocked" and len(_sides(_pair(f, nsg)[0], "source")) == 201
    c.unblock_ip(B, WEB)
    for ip in [A, *others]:
        _update_block_entry(WEB, ip, placed_by="manual")
    with pytest.raises(Exception, match="pair_full"):
        c.block_suspicious_ip(B, WEB)


def test_blk1_counts_a_coexistence_once(grouped):
    """M2595 (E5): an address on its old pair and on the grouped pair of the same NSG (a migration cut between
    the two) is one block for BLK1's cap."""
    from glorfindel import internet_blocks
    f, c, nsg, _, chaos = _world()
    _block_by_hand(f, nsg, A)
    chaos.arm("rule.delete", "before", chaos.seen.get(("rule.delete", "before"), 0) + 1, Crash("cut"))
    with pytest.raises(Crash):
        c.migrate_grouped(WEB)
    e = _entries()[A]
    assert len(e["placements"]) == 2
    assert internet_blocks._pairs(e) == {("rg-app/nsg-web", f"@{WEB}|{A}".lower())}


# ── The fake's limits (§11): HYPOTHESES, an oracle of its own ───────────────────────────────────────────

def test_the_fake_refuses_past_each_limit_of_azures_page():
    """M2577: each limit reached through the SDK, the figures written here apart from the fake's constants —
    100 to 4096; 2,000 rules per NSG; 6,000 addresses on the sources, 6,000 on the destinations."""
    f = FakeAzure()
    f.add_nsg("rg", "nsg")
    rules = f.network.security_rules

    def put(name, prio, **kw):
        r = _rule(prio, "Allow", kw.pop("src", "192.0.2.1"), kw.pop("dst", "*"))
        for k, v in kw.items():
            setattr(r, k, v)
        return rules.begin_create_or_update("rg", "nsg", name, r).result()
    for bad in (99, 4097):
        with pytest.raises(HttpResponseError, match="SecurityRuleInvalidPriority"):
            put(f"p{bad}", bad)
    put("p100", 100)
    put("p4096", 4096)
    put("wide", 101, source_address_prefix=None,
        source_address_prefixes=[f"10.0.{j // 250}.{j % 250}" for j in range(5997)])   # 5,999 sources so far
    with pytest.raises(HttpResponseError, match="AddressPrefixesLimitReached"):
        put("wide2", 102, source_address_prefix=None, source_address_prefixes=["10.9.0.1", "10.9.0.2"])
    put("ok", 102, src="*", dst="10.9.0.1")
    for i in range(1996):                                                                 # 2,000 in all
        put(f"r{i}", 1000 + i, src="*", dst="*")
    assert len(f.nsgs[next(iter(f.nsgs))]["rules"]) == 2000
    with pytest.raises(HttpResponseError, match="SecurityRulesLimitReached"):
        put("one-more", 3500, src="*", dst="*")


# ── C3: a refusal held one way only; C4: the sweep's hold ───────────────────────────────────────────────

C = "198.51.100.9"


def _b_one_way_and_protected(f, nsg, monkeypatch):
    """B's outbound deny gone from Azure, B refused by the guard now: its inbound deny is a refusal in force."""
    outb = _pair(f, nsg)[1]
    outb["destination_address_prefixes"] = [a for a in outb["destination_address_prefixes"] if a != B]

    def guard(ip, *a, **k):
        if ip == B:
            raise ValueError(f"{ip} protected now")
    monkeypatch.setattr("glorfindel.providers.azure.grouped_guards.blockable_ip", guard)


def test_a_refusal_held_one_way_stays_that_way_only_its_entry_kept(grouped, monkeypatch):
    """C3 (ISO9, BLK2-Q6 direction by direction): B held inbound only, refused now — a block of C keeps B on the
    inbound rule, never writes it on the outbound one, keeps its entry, says it."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _b_one_way_and_protected(f, nsg, monkeypatch)
    out = c.block_suspicious_ip(C, WEB)
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {A, B, C} and _sides(outb, "destination") == {A, C}, out
    assert B in _entries() and f"{B} (inbound)" in str(out), out


def test_a_lift_keeps_a_refusal_held_one_way_and_drops_the_half_left_empty(grouped, monkeypatch):
    """C3 at the lift: A lifted, B held inbound only — the inbound rule keeps B, the outbound one, with nothing
    left of its own, is taken off (never written with B)."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _b_one_way_and_protected(f, nsg, monkeypatch)
    out = c.unblock_ip(A, WEB)
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {B} and outb is None, out
    assert _open(f, "out", B, 443) and _open(f, "out", A, 443)


def test_the_sweep_keeps_a_pair_whose_nic_is_another_vms_now(grouped):
    """C4: the unblock's sweep (A's entry lost), its NIC attached to another VM between the read of the VM and
    the write — the pair is that VM's now: nothing rewritten nor deleted, said."""
    from glorfindel.response.state import _clear_block_state
    from .fake_azure import key
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _clear_block_state(WEB, A)
    targets = c._get_vm_nic_targets("rg-app", "web", allow_no_nsg=True)
    c._get_vm_nic_targets = lambda *a, **k: targets
    f.vms.pop(key(WEB))
    next(v for k, v in f.vms.items() if k.endswith("/batch"))["nics"].append(WEB_NIC)
    before = dict(_rules(f, nsg))
    out = c.unblock_ip(A, WEB)
    assert out["status"] != "unblocked", out
    assert _rules(f, nsg) == before
    assert any("now attached to batch" in w for w in out.get("failed", [])), out


def test_the_watchs_reassertion_pass_migrates_first_and_says_it(grouped):
    """The watch's thread (passes.py): the migration's rows before the reassertion's, printed as its own."""
    from rich.console import Console

    from glorfindel.watch.passes import _watch_reassert_pass
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)
    console = Console(record=True, width=200)
    report = _watch_reassert_pass(console, c)
    assert report and report[0]["kind"] == "migrate" and report[0]["outcome"] == "migrated", report
    assert "reassert migrate web → migrated" in console.export_text()
    assert _per_address(f, nsg) == [] and _sides(_pair(f, nsg)[0], "source") == {A}


# ── The second round (r1): the form only, once ──────────────────────────────────────────────────────────

def _writes(chaos) -> dict:
    return {k: v for k, v in chaos.seen.items() if k[0] in ("rule.write", "rule.delete")}


def _drop_grouped(f, nsg):
    for n in (_names()[0], f"{_names()[0]}-out"):
        _rules(f, nsg).pop(n.lower(), None)


def test_a_member_azure_no_longer_holds_is_never_rewritten_by_the_migration(grouped):
    """M5613 (F1, the review's scenario): the grouped pair deleted on Azure, A still in the state, B per address,
    the VM `human_only` — the watch's pass moves B and only B: A is not written again, its flows stay open (the
    reassertion's to judge, by the VM's mode)."""
    from glorfindel.response.grouped_migration import migrate_pass
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    _drop_grouped(f, nsg)
    _block_by_hand(f, nsg, B)
    assert _open(f, "out", A, 443) and not _open(f, "out", B, 443)
    flows = _flows(f)
    autonomy = AutonomyConfig()
    assert autonomy.resolve("web") == "human_only"
    rows = migrate_pass(c, autonomy)
    assert [(r["vm"], r["outcome"]) for r in rows] == [("web", "migrated")], rows
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {B} and _sides(outb, "destination") == {B}
    assert _flows(f) == flows and _open(f, "out", A, 443)
    assert _per_address(f, nsg) == [] and A in _entries()


def test_an_address_held_one_way_by_the_grouped_pair_stays_one_way(grouped):
    """M5614 (F4): a foreign address read on the grouped pair's inbound rule alone — the migration writes it back
    on that rule only, never on the outbound one (what Azure holds, half by half)."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    inb, _ = _pair(f, nsg)
    inb["source_address_prefix"], inb["source_address_prefixes"] = None, [A, C]
    _block_by_hand(f, nsg, B)
    probes = (*PROBES, ("in", C, 22), ("out", C, 443))
    flows = open_flows(f.snapshot(), WEB, probes)
    assert c.migrate_grouped(WEB)["status"] == "migrated"
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {A, B, C} and _sides(outb, "destination") == {A, B}
    assert open_flows(f.snapshot(), WEB, probes) == flows


def test_the_migration_never_moves_the_grouped_pair_up_past_an_allow(grouped):
    """M5615 (F1): the grouped pair at 202 behind a customer's allow of A at 201, 200 free — moved up to the
    first free number, it would close what that allow lets through. Its numbers stay as Azure holds them."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    for r in _pair(f, nsg):
        r["priority"] = 202
    _put(f, "rg-app", "nsg-web", "filler", _rule(200, "Deny", "192.0.2.77", NIC_IP))
    _put(f, "rg-app", "nsg-web", "allow-a", _rule(201, "Allow", NIC_IP, A, direction="Outbound", port="443"))
    _block_by_hand(f, nsg, B)
    _rules(f, nsg).pop("filler")
    flows = _flows(f)
    assert _open(f, "out", A, 443)
    assert c.migrate_grouped(WEB)["status"] == "migrated"
    assert [r["priority"] for r in _pair(f, nsg)] == [202, 202]
    assert _flows(f) == flows and _per_address(f, nsg) == []


def test_an_old_pair_behind_an_allow_is_never_moved_before_it(grouped):
    """M5616 (F1, I4D the other way): B's old pair at 205 behind a customer's allow of B at 203, the grouped pair
    at 200 — moved, B would be closed before that allow. Kept, nothing written, said."""
    f, c, nsg, _, chaos = _world()
    c.block_suspicious_ip(A, WEB)
    _block_by_hand(f, nsg, B)
    for n in _per_address(f, nsg):
        _rules(f, nsg)[n]["priority"] = 205
    _put(f, "rg-app", "nsg-web", "allow-b", _rule(203, "Allow", NIC_IP, B, direction="Outbound", port="443"))
    flows, writes = _flows(f), _writes(chaos)
    assert _open(f, "out", B, 443)
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and "an allow lies between" in out["kept"][0], out
    assert _flows(f) == flows and _writes(chaos) == writes and not _migrated_cards()


def test_a_kept_old_pair_is_neither_migrated_nor_selected_again(grouped):
    """M5617, M5618 (F2): an old pair an allow separates from the grouped pair (I4D) stays — not counted as
    migrated; the next pass neither writes on Azure nor returns a row, the next call finds nothing to do."""
    from glorfindel.response.grouped_migration import migrate_pass
    f, c, nsg, _, chaos = _world()
    _block_by_hand(f, nsg, A)
    _put(f, "rg-app", "nsg-web", "allow-ssh", _rule(201, "Allow", "198.51.100.0/24", NIC_IP, port="22"))
    autonomy = AutonomyConfig()
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and out["migrated"] == [] and _per_address(f, nsg), out
    (card,) = _migrated_cards()
    assert "before_allow" in card["reason"]
    writes, rules = _writes(chaos), {k: dict(v) for k, v in _rules(f, nsg).items()}
    assert migrate_pass(c, autonomy) == []
    assert _writes(chaos) == writes and _rules(f, nsg) == rules
    assert c.migrate_grouped(WEB)["status"] == "nothing" and len(_migrated_cards()) == 1


def test_a_failed_migration_never_skips_the_reassertion(grouped, monkeypatch):
    """M5619 (F3): the migration raises — the reassertion runs all the same, the failure said."""
    from rich.console import Console

    from glorfindel import reassert
    from glorfindel.response import grouped_migration
    from glorfindel.watch.passes import _watch_reassert_pass
    ran: list = []

    def broken(*a, **k):
        raise RuntimeError("cut")
    monkeypatch.setattr(grouped_migration, "migrate_pass", broken)
    monkeypatch.setattr(reassert, "reassert_pass", lambda *a, **k: ran.append(1) or [])
    _, c, _, _, _ = _world()
    console = Console(record=True, width=200)
    assert _watch_reassert_pass(console, c) == [] and ran == [1]
    assert "the migration into the grouped pair failed, the reassertion goes on" in console.export_text()


def test_an_address_the_guard_refuses_now_is_moved_and_said(grouped, monkeypatch):
    """M5620 (F5, ISO9): A refused by the guard now — held on Azure, the migration moves it anyway (the form
    only, the refusal in force stays) and its card says so."""
    f, c, nsg, _, _ = _world()
    _block_by_hand(f, nsg, A)

    def guard(ip, *a, **k):
        raise ValueError(f"{ip} protected now")
    monkeypatch.setattr("glorfindel.providers.azure.grouped_migrate.blockable_ip", guard)
    flows = _flows(f)
    assert c.migrate_grouped(WEB)["status"] == "migrated"
    assert _sides(_pair(f, nsg)[0], "source") == {A} and _flows(f) == flows
    (card,) = _migrated_cards()
    assert "Refused by the guard now" in card["reason"] and f"{A}: {A} protected now" in card["reason"], card


def test_the_reprise_never_takes_the_old_pair_off_behind_a_narrowed_grouped_pair(grouped):
    """M5621 (r2 N1): a migration cut after its grouped placement, before the old pair's delete; someone narrows
    the grouped pair to port 22; the watch's pass, `human_only` — the reprise takes the old pair off only behind a
    grouped pair that blocks the address whole: here it stays, the narrowed pair as it is, no flow opened."""
    from glorfindel.response.grouped_migration import migrate_pass
    f, c, nsg, _, chaos = _world()
    _block_by_hand(f, nsg, A)
    old = _per_address(f, nsg)
    chaos.arm("rule.delete", "before", chaos.seen.get(("rule.delete", "before"), 0) + 1, Crash("cut"))
    with pytest.raises(Crash):
        c.migrate_grouped(WEB)
    assert _per_address(f, nsg) == old and None not in _pair(f, nsg)
    for r in _pair(f, nsg):
        r["destination_port_range"] = "22"
    flows = _flows(f)
    autonomy = AutonomyConfig()
    assert autonomy.resolve("web") == "human_only"
    assert migrate_pass(c, autonomy) == [], "nothing moved, nothing failed"
    assert _per_address(f, nsg) == old and _flows(f) == flows and not _open(f, "out", A, 443)
    assert [r["destination_port_range"] for r in _pair(f, nsg)] == ["22", "22"], "the narrowed pair as it is"
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and "grouped pair's form changed by someone" in out["kept"][0], out


def test_a_grouped_pair_someone_narrowed_is_never_rewritten_at_every_port(grouped):
    """M5622 (r2 N2): A in the grouped pair, someone narrows it to port 22, B blocked per address — the migration
    writes nothing (the reassertion's to judge, by the VM's mode): A's port 443 stays open, B's pair stays."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    for r in _pair(f, nsg):
        r["destination_port_range"] = "22"
    _block_by_hand(f, nsg, B)
    flows = _flows(f)
    assert _open(f, "out", A, 443) and not _open(f, "out", B, 443)
    out = c.migrate_grouped(WEB)
    assert out["status"] == "kept" and "grouped pair's form changed by someone" in out["kept"][0], out
    assert _flows(f) == flows and len(_per_address(f, nsg)) == 2
    assert [r["destination_port_range"] for r in _pair(f, nsg)] == ["22", "22"] and not _migrated_cards()
