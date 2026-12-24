"""BLK2b1 (#1822), its first review and Codex's: the grouped pair's lift, its sweep, its reset, its read-back.

docs/design/blocage-groupe.md, §14, §16 (BLK2-Q2, BLK2-Q3), glorfindel/providers/azure/grouped_lift.py:
- a lift writes the list again from the state AND keeps what Azure holds that no entry names, when the guards
  leave it (`foreign`, BLK2-Q3) — the lift of A never takes B off (Codex, X1); both rules read first, an
  unreadable one writes nothing;
- the unblock's step 2 and a promotion read a grouped name by its content, never delete it by its name (X2);
- the sweep judges the pair whole: an address read as a host (`A/32` is A), a half missing holds it (X3);
- the reset keeps a pair that aims past the VM's own addresses, or that another VM's entry places (X4);
- the read-back of both rules before a placement is noted (M2515), the number kept per direction (I5R, M2517);
- BLK1 reads each address of a grouped pair as its own: by expiry and by the cap (M2511, M2512);
- an address of the exposed zone in the card's VNet stays in the list when another is added (SEC2, §9).

On the in-memory Azure (fake_azure.py); the oracle is the fake's rules and the state on disk. Documentation
addresses (RFC 5737). No Azure, no model.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from azure.core.exceptions import HttpResponseError

from glorfindel import config, internet_blocks, internet_seen
from glorfindel.providers.azure import grouped_names

from . import test_grouped_block as _g
from .fake_azure import key, throttled
from .test_grouped_block import A, B, NIC_IP, WEB, WEB_NIC, _entries, _names, _pair, _put, _rule, _rules, _sides, _world

home, grouped = _g.home, _g.grouped                # the fixtures: `home` autouse, the switch on

E = "203.0.113.20"                                 # a host of the exposed zone, in the card's VNet
INNER = "203.0.113.100"                            # the client's VNet, outside the exposed zone
WEEK = timedelta(seconds=internet_seen.EXPIRY_S)


def _two(f, nsg, inbound: list[str], outbound: list[str]) -> None:
    """The pair's attackers' side set by hand on the fake."""
    inb, outb = _pair(f, nsg)
    inb["source_address_prefix"], inb["source_address_prefixes"] = None, inbound
    outb["destination_address_prefix"], outb["destination_address_prefixes"] = None, outbound


# ── The lift keeps what Azure holds that no entry names (X1) ────────────────────────────────────────────

def test_the_lift_of_a_never_takes_b_off(grouped):
    """Codex X1: B in the pair, its entry lost — A lifted, B kept in both rules, said as foreign."""
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _clear_block_state(WEB, B)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    assert _sides(_pair(f, nsg)[0], "source") == {B} and _sides(_pair(f, nsg)[1], "destination") == {B}
    assert out["foreign"] == [B]


def test_a_lift_reads_both_rules_first_an_unreadable_one_writes_nothing(grouped, monkeypatch):
    from glorfindel.providers.azure.unblock import _KeptGuard
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    placement = _entries()[A]["placements"][0]
    real = f.network.security_rules.get

    def get(rg, nsg_name, name):
        if name.lower().endswith("-out"):
            raise HttpResponseError(message="(InternalServerError) try later")
        return real(rg, nsg_name, name)
    monkeypatch.setattr(f.network.security_rules, "get", get)
    failed: list = []
    done: list = []
    assert c._lift_grouped(placement, A, WEB, _KeptGuard(), [WEB_NIC], failed, done) is False
    assert done == [] and any("unreadable, nothing is rewritten" in x for x in failed), failed
    assert _sides(_pair(f, nsg)[0], "source") == {A, B} and _sides(_pair(f, nsg)[1], "destination") == {A, B}


# ── A grouped name by its content, never deleted by its name (X2) ──────────────────────────────────────

def test_the_unblocks_recorded_rule_lifts_a_grouped_pair_by_its_content(grouped):
    """Codex X2: an entry whose placements are lost names the pair in `rule` (step 2) — A out, B stays."""
    from glorfindel.response.state import _update_block_entry
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _update_block_entry(WEB, A, placements=[])
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    assert _sides(_pair(f, nsg)[0], "source") == {B} and _sides(_pair(f, nsg)[1], "destination") == {B}


def test_a_promotion_lifts_a_grouped_rule_named_without_placements_by_its_content(grouped):
    """Codex X2: the promotion's `prev.rule` without placements — A out of the list, B stays."""
    from glorfindel.response.state import _update_block_entry
    f, c, nsg, s_nsg, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _update_block_entry(WEB, A, placements=[])
    out = c.block_suspicious_ip(A, WEB, scope="subnet", replace=True)
    assert out["status"] in ("blocked", "blocked_partial"), out
    assert _sides(_pair(f, nsg)[0], "source") == {B} and _sides(_pair(f, nsg)[1], "destination") == {B}
    assert any(A in _sides(r, "source") for r in _rules(f, s_nsg).values())


# ── The sweep: half by half, an address read as a host (X3) ────────────────────────────────────────────

def test_the_sweep_reads_a_slash_32_as_its_host(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _two(f, nsg, [f"{A}/32", B], [f"{A}/32", B])
    _clear_block_state(WEB, A)
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblocked", out
    assert _sides(_pair(f, nsg)[0], "source") == {B} and _sides(_pair(f, nsg)[1], "destination") == {B}


def test_the_sweep_on_a_half_pair_writes_nothing_and_never_says_unblocked(grouped):
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _clear_block_state(WEB, A)
    del _rules(f, nsg)[f"{_names()[0]}-out".lower()]
    out = c.unblock_ip(A, WEB)
    assert out["status"] == "unblock_partial", out
    assert any("the only half of its grouped pair" in x for x in out["failed"]), out
    assert _sides(_pair(f, nsg)[0], "source") == {A, B}


# ── The reset: never the mark alone (X4) ───────────────────────────────────────────────────────────────

def test_the_reset_keeps_a_pair_that_aims_past_the_vms_addresses(grouped):
    """Codex X4: the NIC's address moved — the pair aims at an address another NIC may hold now: kept."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    f.nics[key(WEB_NIC)]["ips"] = ["10.0.0.6"]
    c.sweep_vm_rules(WEB)
    inb, outb = _pair(f, nsg)
    assert inb is not None and outb is not None and _sides(inb, "destination") == {NIC_IP}


def test_the_reset_keeps_a_pair_another_vms_entry_places(grouped):
    from glorfindel.response.state import _save_block_state
    from .fake_azure import vm_id
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    placed = [dict(p) for p in _entries()[A]["placements"]]
    _save_block_state("batch", B, vm_id("rg-app", "batch"), nsg="rg-app/nsg-web", nsg_scope="nic",
                      rule=_names()[0], scoped=True, placements=placed)
    c.sweep_vm_rules(WEB)
    assert _pair(f, nsg)[0] is not None and _pair(f, nsg)[1] is not None


# ── The write: both read-backs before the placement, the number per direction ─────────────────────────

def test_the_placement_waits_for_both_rules_read_back(grouped):
    """§14 (M2515): the outbound PUT refused before it lands — B not placed; its inbound half there, its
    intention kept (a known limit: no automatic resumption in BLK2b1)."""
    f, c, nsg, _, chaos = _world()
    c.block_suspicious_ip(A, WEB)
    chaos.arm("rule.write", "before", chaos.seen.get(("rule.write", "before"), 0) + 2, throttled("rule.write"))
    with pytest.raises(HttpResponseError):
        c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[1], "destination") == {A}
    assert _entries()[B]["placements"] == [] and _entries()[B]["placing_on"]


def test_each_direction_keeps_its_own_earlier_number(grouped):
    """§6, I5R (M2517): the outbound at 200, the inbound moved to 205 and a client's deny at 200 — a rewrite
    puts the inbound at the first free number, the outbound keeps its 200: never moved down."""
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    _pair(f, nsg)[0]["priority"] = 205
    _put(f, "rg-app", "nsg-web", "client-deny", _rule(200, "Deny", "192.0.2.1", "*"))
    c.block_suspicious_ip(B, WEB)
    inb, outb = _pair(f, nsg)
    assert (inb["priority"], outb["priority"]) == (201, 200)
    assert _sides(inb, "source") == {A, B} and _sides(outb, "destination") == {A, B}


# ── BLK1: each address of a grouped pair its own ──────────────────────────────────────────────────────

def test_blk1_lifts_a_due_address_alone_beside_one_placed_by_hand(grouped):
    """§10 (M2511): A due, B placed by hand in the same pair — A lifted alone, B stays: no shared pair."""
    from glorfindel.response.state import _update_block_entry
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _update_block_entry(WEB, B, placed_by=internet_blocks.BY_HAND)
    at = datetime.fromisoformat(_entries()[A]["blocked_at"])
    [row] = [r for r in internet_blocks.expiry_pass(c, at + WEEK + timedelta(minutes=1)) if r["ip"] == A]
    assert row["outcome"] == "lifted", row
    assert A not in _entries() and B in _entries()
    assert _sides(_pair(f, nsg)[0], "source") == {B} and _sides(_pair(f, nsg)[1], "destination") == {B}


def _placed(ip: str, rules: list[str], at: str) -> dict:
    return {"resource_id": WEB, "vm_name": "web", "ip": ip, "blocked_at": at, "nsg": "rg-app/nsg-web",
            "rule": rules[0], "placements": [{"nsg_rg": "rg-app", "nsg_name": "nsg-web", "rule": r, "grouped": True}
                                             for r in rules]}


def test_blk1_counts_a_grouped_pair_by_address_for_the_cap(monkeypatch):
    """§10 (M2512): two addresses of one pair count two; one address on two grouped pairs counts once."""
    first, second = _names()
    now = datetime(2026, 12, 7, tzinfo=timezone.utc)
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 1)
    old, new = _placed(A, [first], "2026-12-01T00:00:00+00:00"), _placed(B, [first], "2026-12-02T00:00:00+00:00")
    out, stuck = internet_blocks.over_cap([old, new], [old, new], set(), None, now)
    assert [e["ip"] for e, *_ in out] == [A] and stuck == []
    twice = _placed(A, [first, second], "2026-12-01T00:00:00+00:00")
    assert internet_blocks.over_cap([twice], [twice], set(), None, now) == ([], [])


# ── SEC2: an address of the exposed zone stays in the list ────────────────────────────────────────────

@pytest.fixture
def exposed(tmp_path, monkeypatch):
    """203.0.113.0/26 declared exposed, in a VNet of the client (203.0.113.0/24): its hosts blockable (SEC2c),
    the rest of that VNet the client's (SEC2)."""
    from glorfindel import client_network as cn
    path = tmp_path / "glorfindel-config.yaml"
    path.write_text("network_zones:\n  exposed: [203.0.113.0/26]\n")
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    net = "/subscriptions/s/resourceGroups/rg-net/providers/Microsoft.Network"
    read = {"vnets": [{"id": f"{net}/virtualNetworks/vnet", "name": "vnet", "prefixes": ["10.0.0.0/16",
                                                                                       "203.0.113.0/24"],
                       "subnets": [{"name": "dmz", "prefixes": ["203.0.113.0/26"]}]}],
            "public_ips": [], "prefixes": [], "frontends": [], "unread": [],
            "nics": [{"id": f"{net}/networkInterfaces/dmz-nic", "vm": "", "forwarding": False,
                      "private_ips": [E]}]}
    cn.save(read, datetime.now(timezone.utc), config.load_glorfindel_config().networks)


def test_an_address_of_the_exposed_zone_stays_in_the_list(grouped, exposed):
    """§9: E blocked as a host of the exposed zone, in the card's VNet — it stays when B is added; an address
    of the client's VNet outside the zone, read on Azure with no entry, is not written again (SEC2)."""
    f, c, nsg, _, _ = _world()
    assert c.block_suspicious_ip(E, WEB)["status"] == "blocked"
    _pair(f, nsg)[0]["source_address_prefixes"] = [E, INNER]
    out = c.block_suspicious_ip(B, WEB)
    assert _sides(_pair(f, nsg)[0], "source") == {E, B} and _sides(_pair(f, nsg)[1], "destination") == {E, B}
    assert any(INNER in d for d in out["members_dropped"]), out
    assert grouped_names.GROUPED is True


# ── A rewrite takes an address out, never the pair's form (BLK2b4c, Codex) ───────────────────────────

def _to_b(f) -> set:
    from .test_grouped_form_only import _flows
    return {x for x in _flows(f) if x[3] == B}


@pytest.mark.parametrize("how", ["unblock", "promotion", "sweep"])
def test_a_rewrite_that_takes_a_out_keeps_the_pairs_form(grouped, how):
    """Codex (BLK2b4c): A and B in the pair, its outbound narrowed by a third party to port 22 — A taken out by
    an unblock, a promotion or the sweep (A's entry lost), the rewrite keeps the port: B's other ports stay open,
    as the pair per address left them (its lift never touched B's rule). Before: rewritten whole, B closed."""
    from glorfindel.response.state import _clear_block_state
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _pair(f, nsg)[1]["destination_port_range"] = "22"
    before = _to_b(f)
    assert any(x[2] == "out" for x in before), before          # B's 443 open outbound: the narrowing's point
    if how == "sweep":
        _clear_block_state(WEB, A)
    out = (c.block_suspicious_ip(A, WEB, scope="subnet", replace=True) if how == "promotion"
           else c.unblock_ip(A, WEB))
    assert out["status"] in ("unblocked", "blocked", "blocked_partial"), out
    inb, outb = _pair(f, nsg)
    assert _sides(inb, "source") == {B} and _sides(outb, "destination") == {B}
    assert (outb["protocol"], outb["destination_port_range"]) == ("*", "22")
    assert _to_b(f) == before


def test_a_bare_cards_pair_left_on_an_nsg_taken_off_its_subnet_is_found(grouped):
    """I7 (BLK2b4c): a card without an NSG of its own, its pair on its subnet's NSG; A's entry lost, then that
    NSG taken off the subnet (it still governs another) — the unblock looked for the names per address alone on
    every NSG (`_unplaced_blocks`, I4B) and said `not_found`, A still in the pair. Now its pair, by its content:
    A out, B kept."""
    from glorfindel.actions import AzureConnector
    from glorfindel.response.state import _clear_block_state
    from .fake_azure import FakeAzure, vm_id
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet")
    data = f.add_subnet("rg-net", "vnet", "data", s_nsg)
    f.add_vm("rg-app", "db", [{"rg": "rg-app", "name": "db-nic", "ips": ["10.0.1.4"], "subnet": data, "nsg": None}])
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": [NIC_IP], "nsg": None,
                                "subnet": f.add_subnet("rg-net", "vnet", "app", s_nsg)}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    c.recent_changes = lambda *a, **k: []
    db = vm_id("rg-app", "db")
    for ip in A, B:
        assert c.block_suspicious_ip(ip, db)["status"] == "blocked"
    _clear_block_state(db, A)
    f.subnets[key(data)]["nsg"] = None
    out = c.unblock_ip(A, db)
    assert out["status"] == "unblocked", out
    pair = [r for n, r in _rules(f, s_nsg).items() if n.startswith("glorfindel-block-vm-db-")]
    assert len(pair) == 2 and all(_sides(r, "source") | _sides(r, "destination") == {B, "10.0.1.4"} for r in pair)


def _bare_db(lost: bool, first=()):
    """db, its NIC without an NSG of its own, A blocked through nsg-subnet (after `first`), then through
    nsg-subnet-b put in its place; `lost`: A's entry lost between the two."""
    from glorfindel.actions import AzureConnector
    from glorfindel.response.state import _clear_block_state
    from .fake_azure import FakeAzure, vm_id
    f = FakeAzure()
    s_nsg, b_nsg = f.add_nsg("rg-net", "nsg-subnet"), f.add_nsg("rg-net", "nsg-subnet-b")
    data = f.add_subnet("rg-net", "vnet", "data", s_nsg)
    f.add_vm("rg-app", "db", [{"rg": "rg-app", "name": "db-nic", "ips": ["10.0.1.4"], "subnet": data, "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    c.recent_changes = lambda *a, **k: []
    db = vm_id("rg-app", "db")
    for ip in *first, A:
        assert c.block_suspicious_ip(ip, db)["status"] == "blocked"
    f.subnets[key(data)]["nsg"] = b_nsg
    if lost:
        _clear_block_state(db, A)
    assert c.block_suspicious_ip(A, db)["status"] == "blocked"
    return f, c, db, s_nsg, b_nsg


def test_a_bare_cards_older_pair_goes_though_its_entry_places_the_card_elsewhere(grouped):
    """N1224b (#2198), the grouped pair's: the entry, written again since the state was lost, places the card on
    nsg-subnet-b alone — its pair on nsg-subnet, that NSG's no more governing it, goes with the unblock too."""
    f, c, db, s_nsg, b_nsg = _bare_db(lost=True)
    assert len(_rules(f, s_nsg)) == 2 and len(_rules(f, b_nsg)) == 2
    out = c.unblock_ip(A, db)
    assert out["status"] == "unblocked", out
    assert not _rules(f, s_nsg) and not _rules(f, b_nsg), out


def test_a_bare_cards_half_pair_held_is_said_once(grouped):
    """The entry places the card on both NSGs, a half of the pair (A and B) on the older one gone: held, read by the
    card's view there and by the search on every NSG — said once (N1224b)."""
    f, c, db, s_nsg, _b_nsg = _bare_db(lost=False, first=[B])
    [out_name] = [n for n in _rules(f, s_nsg) if n.endswith("-out")]
    del f.nsgs[key(s_nsg)]["rules"][out_name]
    out = c.unblock_ip(A, db)
    assert out["status"] == "unblock_partial", out
    assert sum("the only half" in x for x in out["failed"]) == 1, out


def test_the_read_back_holds_the_form_it_wrote(grouped, monkeypatch):
    """The rewrite read back at another form than the one it wrote: no placement, never said unblocked."""
    from glorfindel.providers.azure import grouped_block
    f, c, nsg, _, _ = _world()
    c.block_suspicious_ip(A, WEB)
    c.block_suspicious_ip(B, WEB)
    _pair(f, nsg)[1]["destination_port_range"] = "22"
    real = grouped_block._form
    monkeypatch.setattr(grouped_block, "_form", lambda r: real(r) and {**real(r), "protocol": "Tcp"})
    out = c.unblock_ip(A, WEB)
    assert out["status"] != "unblocked", out
