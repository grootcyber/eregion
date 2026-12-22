"""VRS1 (#2143): `verify_release` and `reset --from-azure` without state look for our quarantine NSG of a NIC's region
where the release looks (INV18, QSB1, the maintainer's decisions of 20/12 and 21/12).

The case: a NIC taken out of our quarantine by a redeploy or by hand, its NSG back, its state lost, while a pair of its
isolation stays on our quarantine NSG of its region — in the configured group (INV18), or in another group of the
subscription after `isolation.quarantine_rg` changed (QSB1). The release finds it there and takes it off; but the
CLI's `glorfindel release` and the queue ask `verify_release` first (`gestures.release_needed`): it read only the NSGs
the NIC carries, said `verified: True`, the state was cleared, « nothing to release » said, and the release never
called — the pair stayed. `reset --from-azure` without state had the same blind spot: `swept`, the pair left.

Now, without state (no placement, no older version's record), both read our quarantine of each NIC's region as the
release does (`_regional_quarantines`, `_subscription_quarantines`): a pair the NIC's hash proves is « still
isolated » for the verification and taken off by the reset; on a quarantine NSG the listing found outside the
configured group, a name without the hash is said with its command, never written. A read refused (403, 429) is
never `verified: True`. An NSG of that name without our tag is never read (Q6). With a state that names our quarantine,
nothing changes; with a state by rules, the configured group's is read too, never the listing (VRS2, #2174).

On the in-memory Azure (fake_azure.py): no Azure call. Oracles from the fake's world (the rules on each NSG) and from
what the verification, the reset and the gesture return.
"""
from __future__ import annotations

import pytest

from glorfindel.actions import _load_isolation_state

from .fake_azure import FakeAzure, key, nic_id
from .test_release_regional_quarantine import (_FORMS, _QNAME, _TAG, NIC, WEB, _connector, _count_listings,
                                               _deletes_on, _iso_on, _isolated_by, _moved, _other_host, _record,
                                               _world)


def _refuse(monkeypatch, f, what: str) -> None:
    """Azure refuses a read: `get` of our quarantine NSG by name, or the subscription's listing (`list_all`)."""
    nsgs = f.network.network_security_groups
    if what == "get":
        real = nsgs.get
        monkeypatch.setattr(nsgs, "get", lambda rg, name: (_ for _ in ()).throw(
            RuntimeError("(AuthorizationFailed) the client does not have authorization"))
            if name.lower() == _QNAME else real(rg, name))
    else:
        monkeypatch.setattr(nsgs, "list_all", lambda: (_ for _ in ()).throw(
            RuntimeError("(TooManyRequests) 429")))


_WRITES = ("rule.delete", "rule.write", "nsg.write", "nsg.tags", "nic.write")    # the fake's journal (SUI4)


def _still_on(out: dict, rg: str, rule: str) -> list[str]:
    return [s for s in out.get("still_isolated", []) if rule in s and f"{rg}/{_QNAME}" in s]


# ── verify_release without state ─────────────────────────────────────────────────────────────────────────────────

def test_the_pair_on_the_regions_quarantine_is_no_release_verified(monkeypatch):
    """INV18's case, read by the verification: web-nic's pair under its hash on our quarantine NSG of westeurope in
    the configured group, nothing names it — `verified: False`, the NSG and the rule said. Before: `verified: True`."""
    f, c, own, q, base = _world(monkeypatch)
    out = c.verify_release(WEB)
    assert out["verified"] is False, out
    assert _still_on(out, "rg-app1", base) and _still_on(out, "rg-app1", f"{base}-out"), out
    assert _iso_on(f, q) == sorted([base, f"{base}-out"]) and not _deletes_on(f, q)     # read only


@pytest.mark.parametrize("new_group", ["absent", "ours"])
def test_the_pair_on_the_older_groups_quarantine_is_no_release_verified(monkeypatch, new_group):
    """QSB1's case: the pair on our quarantine NSG of rg-old, `quarantine_rg` moved to rg-new — found in the
    subscription's listing, `verified: False`, rg-old said. Before: `verified: True`."""
    f, c, own, q, base = _moved(monkeypatch, new_group)
    out = c.verify_release(WEB)
    assert out["verified"] is False, out
    assert _still_on(out, "rg-old", base) and _still_on(out, "rg-old", f"{base}-out"), out


def test_a_name_without_hash_on_another_groups_quarantine_is_said_with_its_command(monkeypatch):
    """On a quarantine NSG the listing found outside the configured group, a name without web-nic's hash (another
    host's VM of that name may hold that address): never « still isolated » as ours — said with the command that
    takes it off, and never `verified: True` either, as the release says it."""
    f, c, own, other, legacy = _other_host(monkeypatch)
    out = c.verify_release(WEB)
    assert out["verified"] is False and not out.get("still_isolated"), out
    for name in (legacy, f"{legacy}-out"):
        assert [s for s in out["unreadable"] if f"az network nsg rule delete -g rg-other --nsg-name {_QNAME} "
                f"-n {name}" in s], (name, out)


@pytest.mark.parametrize("what", ["get", "list"])
def test_a_read_refused_is_never_verified(monkeypatch, what):
    """Nothing of ours on the region's quarantine NSG, but its read refused (a 403 on the configured group's, a 429
    on the subscription's listing): never `verified: True` — said in the release's words, `release not verified`."""
    f, c, own, q, base = _world(monkeypatch)
    for name in (base, f"{base}-out"):
        f.nsgs[key(q)]["rules"].pop(name)
    assert c.verify_release(WEB)["verified"] is True
    _refuse(monkeypatch, f, what)
    out = c.verify_release(WEB)
    assert out["verified"] is not True, out
    said = [s for s in out["unreadable"] if _QNAME in s and "release not verified" in s]
    assert len(said) == 1 and ("unreadable" in said[0]), out


def test_its_rules_unreadable_are_never_verified(monkeypatch):
    """SUI4: our quarantine NSG of the region found by name, ours, but no rule handed with it — neither by its `get`
    nor by the subscription's listing — and its rules' own read refused (a 403): never `verified: True` — said once,
    « rules unreadable, release not verified », the NSG named. Red under M3082 (the line dropped: nothing said,
    `verified: True` on a read that did not happen)."""
    f, c, own, q, base = _world(monkeypatch)
    nsgs, rules = f.network.network_security_groups, f.network.security_rules
    get, listing, read = nsgs.get, nsgs.list_all, rules.list

    def bare(n):                             # an NSG view without its rules, as Azure may hand one
        if (getattr(n, "name", "") or "").lower() == _QNAME:
            n.security_rules = None
        return n
    monkeypatch.setattr(nsgs, "get", lambda rg, name: bare(get(rg, name)))
    monkeypatch.setattr(nsgs, "list_all", lambda: [bare(n) for n in listing()])
    monkeypatch.setattr(rules, "list", lambda rg, name: (_ for _ in ()).throw(
        RuntimeError("(AuthorizationFailed) the client does not have authorization"))
        if name.lower() == _QNAME else read(rg, name))
    out = c.verify_release(WEB)
    assert out["verified"] is False and not out.get("still_isolated"), out
    said = [s for s in out["unreadable"] if "rules unreadable, release not verified" in s]
    assert said == [f"web-nic: rg-app1/{_QNAME}, our quarantine NSG of its region, which no state names: rules "
                    "unreadable, release not verified"], out
    assert _iso_on(f, q) == sorted([base, f"{base}-out"]) and not _deletes_on(f, q)     # read only


def test_a_config_unreadable_is_never_verified_and_the_gesture_refuses(monkeypatch):
    """SUI4: the config unreadable (the configured quarantine group unknown), a verification without state, nothing of
    ours anywhere — no pair on our quarantine NSG of the region, none on the NIC's own: `verified: False`, the line
    `CONFIG_UNREAD` said once, and `gestures.release_needed` raises `ReleaseRefused`, nothing cleared nor written. The
    safe side, written down: a group never read is no release verified (RET1, docs/azure.md, VRS1)."""
    from glorfindel.gestures import ReleaseRefused, release_needed
    from glorfindel.providers.azure.quarantine_origin import CONFIG_UNREAD
    f, c, own, q, base = _world(monkeypatch)
    for name in (base, f"{base}-out"):
        f.nsgs[key(q)]["rules"].pop(name)
    assert c.verify_release(WEB)["verified"] is True                    # readable: nothing of ours, verified

    def unreadable():
        raise ValueError("glorfindel-config.yaml: mapping values are not allowed here")
    monkeypatch.setattr(c, "_quarantine_settings", unreadable)
    out = c.verify_release(WEB)
    assert out["verified"] is False and not out.get("still_isolated"), out
    said = [s for s in out["unreadable"] if CONFIG_UNREAD in s]
    assert len(said) == 1 and said[0].startswith("rg-app1: "), out
    writes = len([e for e in f.journal if e.get("op") in _WRITES])
    with pytest.raises(ReleaseRefused, match="configuration unreadable"):
        release_needed(c, WEB)
    assert len([e for e in f.journal if e.get("op") in _WRITES]) \
        == writes


def test_the_regions_quarantine_without_our_tag_is_never_read(monkeypatch):
    """An NSG of our quarantine's name without our tag (Q6), in the configured group, holding web-nic's pair: never
    read beyond its tags — its rules never listed, `verified: True` — and said beside the verdict (`older_left`), as
    the release says it (RET1). In another group, not said either."""
    from glorfindel.providers.azure.quarantine import QUARANTINE_UNOWNED
    f, c, own, q, base = _world(monkeypatch, tags={"owner": "someone"})
    stranger = f.add_nsg("rg-other", _QNAME, tags={"owner": "someone"})
    f._put_rule(f.nsgs[key(stranger)], _record(base, "Deny", "Inbound", "*", "10.0.0.4"))
    lists: list = []
    real = f.network.security_rules.list
    monkeypatch.setattr(f.network.security_rules, "list", lambda rg, n: lists.append((rg.lower(), n.lower()))
                        or real(rg, n))
    out = c.verify_release(WEB)
    assert out["verified"] is True, out
    [note] = out["older_left"]
    assert QUARANTINE_UNOWNED in note and "rg-app1" in note and "rg-other" not in note, out
    assert not [x for x in lists if x[1] == _QNAME], lists


def test_a_verification_with_its_state_reads_no_more(monkeypatch):
    """A state that names its placements (the common case: web isolated by our quarantine): the verification reads
    neither our quarantine of the region by name nor the subscription's listing — its cost unchanged."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f, "rg-sec")
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert "placements" in _load_isolation_state(WEB)
    f.nics[key(NIC)]["nsg"] = own                         # out of our quarantine by hand, its state kept
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    calls = _count_listings(monkeypatch, f)
    c.verify_release(WEB)
    assert reads == [] and calls == [], (reads, calls)


@pytest.mark.parametrize("gesture", ["reset", "verify"])
@pytest.mark.parametrize("form", ["config", "env"])
def test_a_gesture_by_rules_reads_the_configured_quarantine_and_lists_no_more(monkeypatch, form, gesture):
    """A state by rules (`isolation.quarantine_nsg: false`, `GLORFINDEL_QUARANTINE_NSG=0`) names no quarantine: since
    VRS2 (#2174, the maintainer's decision of 22/12, « read as the release »), the verification and the reset read our
    quarantine of the region in the configured group by name — once, as the release by that state (INV18) —, but never
    search the subscription for it, nor list it more than the base does (the turned guard's one listing, by rules):
    the listing is the release's without state alone (QSB1, review r1, 1). Until VRS2 this test froze the contrary
    (VRS1: nothing read with a state); red under M10024 (the read skipped for a state by rules) and under M6892, turned
    (the subscription searched with a state too)."""
    f, c, own = _isolated_by(monkeypatch, form)
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    searched: list = []
    listed = c._subscription_quarantines
    monkeypatch.setattr(c, "_subscription_quarantines", lambda *a: searched.append(a[0]) or listed(*a))
    calls = _count_listings(monkeypatch, f)
    if gesture == "verify":
        assert c.verify_release(WEB)["verified"] is False         # still isolated, by its rules
    else:
        c.sweep_vm_rules(WEB, dry_run=True)
    assert reads == [("rg-app1", _QNAME)] and searched == [] and len(calls) <= _FORMS[form], (reads, searched, calls)


# ── the gesture: `glorfindel release` and the queue ask release_needed ────────────────────────────────────────────

@pytest.mark.parametrize("case", ["region", "moved"])
def test_the_gesture_calls_the_release_and_the_pair_goes(monkeypatch, case):
    """`gestures.release_needed`, which the CLI's `release` and the queue's call first: the pair left, a release is
    needed — the state never cleared on a « nothing to release »; the release then takes the pair off, and the next
    check says nothing is left. Before: False, the release never called, the pair stayed."""
    from glorfindel.gestures import release_needed
    f, c, own, q, base = _world(monkeypatch) if case == "region" else _moved(monkeypatch)
    assert release_needed(c, WEB) is True
    assert _iso_on(f, q) == sorted([base, f"{base}-out"])
    assert c.release_isolation(WEB)["status"] == "released"
    assert _iso_on(f, q) == []
    assert release_needed(c, WEB) is False


# ── reset --from-azure without state ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("case", ["region", "moved"])
def test_the_reset_takes_off_the_pair_its_hash_proves(monkeypatch, case):
    """`reset --from-azure` (sweep_vm_rules), its state lost: the pair on our quarantine of the region — the
    configured group's, or rg-old's found by the listing — taken off by the NIC's hash, `swept`. Before: `swept`, the
    pair left."""
    f, c, own, q, base = _world(monkeypatch) if case == "region" else _moved(monkeypatch)
    q_rg = "rg-app1" if case == "region" else "rg-old"
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert _iso_on(f, q) == []
    assert {f"{q_rg}/{_QNAME}/{n}" for n in (base, f"{base}-out")} <= set(out["deleted"]), out


def test_the_reset_says_a_name_without_hash_and_never_writes_it(monkeypatch):
    """On a quarantine NSG the listing found outside the configured group, a name without web-nic's hash: said with
    its command, never taken — `swept_partial`."""
    f, c, own, other, legacy = _other_host(monkeypatch)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    for name in (legacy, f"{legacy}-out"):
        assert [s for s in out["failed"] if f"az network nsg rule delete -g rg-other --nsg-name {_QNAME} -n {name}"
                in s], (name, out)
    assert _iso_on(f, other) == sorted([legacy, f"{legacy}-out"]) and not _deletes_on(f, other)


@pytest.mark.parametrize("what", ["get", "list"])
def test_the_reset_says_a_read_refused_partial(monkeypatch, what):
    """Its read refused (a 403 by name, a 429 on the listing): `swept_partial`, said — never `swept` on a search that
    did not happen."""
    f, c, own, q, base = _world(monkeypatch, q_rg="rg-new")
    for name in (base, f"{base}-out"):
        f.nsgs[key(q)]["rules"].pop(name)
    _refuse(monkeypatch, f, what)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert [s for s in out["failed"] if _QNAME in s and "unreadable" in s], out


def test_the_reset_never_reads_nor_writes_the_regions_quarantine_without_our_tag(monkeypatch):
    """SUI4: an NSG of our quarantine's name without our tag (Q6), in the configured group, holding web-nic's pair
    under its hash: `reset --from-azure` without state never lists its rules nor deletes one — the pair stays — as
    the verification never reads it (`test_the_regions_quarantine_without_our_tag_is_never_read`)."""
    f, c, own, q, base = _world(monkeypatch, tags={"owner": "someone"})
    lists: list = []
    real = f.network.security_rules.list
    monkeypatch.setattr(f.network.security_rules, "list", lambda rg, n: lists.append((rg.lower(), n.lower()))
                        or real(rg, n))
    out = c.sweep_vm_rules(WEB)
    assert not [x for x in lists if x[1] == _QNAME], lists
    assert _iso_on(f, q) == sorted([base, f"{base}-out"]) and not _deletes_on(f, q), out
    assert not [s for s in out.get("deleted", []) if _QNAME in s.lower()], out


def test_the_reset_with_its_state_reads_no_more(monkeypatch):
    """A state that names its placements: the reset reads neither the region's quarantine by name nor the listing for
    it — unchanged."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f, "rg-sec")
    assert c.isolate_vm(WEB)["status"] == "isolated"
    f.nics[key(NIC)]["nsg"] = own
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    calls = _count_listings(monkeypatch, f)
    c.sweep_vm_rules(WEB, dry_run=True)
    assert reads == [] and calls == [], (reads, calls)


def test_two_nics_read_their_region_once(monkeypatch):
    """Two NICs of westeurope, neither's quarantine known: the reset reads our quarantine NSG of the region once and
    takes both pairs off."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    own2 = f.add_nsg("rg-app1", "nsg-web2")
    q = f.add_nsg("rg-app1", _QNAME, tags=_TAG)
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own},
                                {"rg": "rg-app1", "name": "web-nic2", "ips": ["10.0.0.5"], "subnet": subnet,
                                 "nsg": own2}])
    c = _connector(f)
    for nic, ip, prio in (("web-nic", "10.0.0.4", 100), ("web-nic2", "10.0.0.5", 101)):
        base = c._placement_rule_bases("glorfindel-iso", "web", nic, nic_id("rg-app1", nic))[0]
        f._put_rule(f.nsgs[key(q)], _record(base, "Deny", "Inbound", "*", ip, prio))
        f._put_rule(f.nsgs[key(q)], _record(f"{base}-out", "Deny", "Outbound", ip, "*", prio))
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    assert c.verify_release(WEB)["verified"] is False
    assert reads == [("rg-app1", _QNAME)], reads
    reads.clear()
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert _iso_on(f, q) == []
    assert reads == [("rg-app1", _QNAME)], reads
