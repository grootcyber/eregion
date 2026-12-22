"""VRS2 (#2174): `reset --from-azure` and `verify_release`, with a state by rules, read our quarantine NSG of the
configured group as the release reads it (INV18) — the maintainer's decision of 22/12, « read as the release ».

The case, the limit N1222a wrote (#2169): app isolated in our quarantine NSG of its region, its two NICs there, its
state lost; someone puts each NIC back on its NSG; then a re-isolation by rules (`isolation.quarantine_nsg: false`,
`GLORFINDEL_QUARANTINE_NSG=0`, or our quarantine refused by a policy on the NIC) writes a state that names no
quarantine. Both pairs of the first isolation stay on our quarantine NSG. The release, by that state, reads our
quarantine of the configured group (`_regional_quarantines`, INV18) and takes them off; but VRS1 read nothing more
once a state was there: `reset --from-azure` said `swept` and left them, and the verification never saw them — a
`verified: True` with the pairs there, `glorfindel release` and the queue never calling the release.

Now, with a state that names no quarantine for a NIC, both read our quarantine NSG of the configured group by name,
once per region, through the release's own read: a pair the NIC's hash proves is taken off by the reset and counted
still there by the verification; an older name nothing proves is left and said with its command; a read refused is
never `swept` nor `verified: True`; an NSG of that name without our tag is never read (Q6). The subscription is never
listed for it (QSB1: the release without state alone does), and a state that names our quarantine reads nothing more.

On the in-memory Azure (fake_azure.py): no Azure call. Oracles from the fake's world (the rules on each NSG) and from
what the reset, the verification and the gesture return.
"""
from __future__ import annotations

import pytest

from glorfindel.actions import _clear_isolation_state, _load_isolation_state

from .fake_azure import FakeAzure, key, nic_id
from .test_release_regional_quarantine import _count_listings
from .test_reset_left_quarantine import _app_in_quarantine, _connector, _ours, _put

_FORMS = ("config", "env", "policy")


def _by_rules(monkeypatch, form: str):
    """app's two NICs in our quarantine (rg-app1), each one's pair there; the state lost, each NIC put back on its NSG
    by someone, then app isolated again by rules — `form`: the quarantine off in the config, off by the environment,
    or refused by a policy on each NIC. The state names no quarantine; both pairs stay on our quarantine NSG. Returns
    the world, the connector, app, its NICs, the quarantine NSG, each NIC's pair there, each NIC's own NSG."""
    f, c, app, one, two, q, pairs, own = _app_in_quarantine(monkeypatch)
    _clear_isolation_state(app)
    for nid in (one, two):
        f.nics[key(nid)]["nsg"] = own[nid]
        if form == "policy":
            f.nics[key(nid)]["policy"] = True
    if form == "config":
        c._quarantine_settings = lambda: (False, "")
    elif form == "env":
        monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    assert c.isolate_vm(app)["status"] == "isolated"
    state = _load_isolation_state(app)
    assert not [p for p in state["placements"] if p.get("kind") == "quarantine"], state
    assert not c._quarantines_left(state), state
    assert all(key(f.nics[key(n)]["nsg"]) == key(own[n]) for n in (one, two))
    assert _ours(f, q) == sorted(pairs[one] + pairs[two])
    return f, c, app, one, two, q, pairs, own


def _off_own(f, own: dict) -> None:
    """The pairs of the isolation by rules taken off each NIC's NSG by hand: only those on our quarantine stay."""
    for nsg in own.values():
        for name in [n for n in f.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-iso")]:
            f.nsgs[key(nsg)]["rules"].pop(name)


def _refuse_get(monkeypatch, f, q: str) -> None:
    """Azure refuses the read of our quarantine NSG by name (a 403)."""
    nsgs = f.network.network_security_groups
    real, q_name = nsgs.get, q.rsplit("/", 1)[-1].lower()
    monkeypatch.setattr(nsgs, "get", lambda rg, name: (_ for _ in ()).throw(
        RuntimeError("(AuthorizationFailed) the client does not have authorization"))
        if name.lower() == q_name else real(rg, name))


@pytest.mark.parametrize("form", _FORMS)
def test_the_reset_by_rules_takes_off_the_pairs_left_on_our_quarantine(monkeypatch, form):
    """N1222a's limit: `swept` once both pairs are taken off our quarantine NSG — by each NIC's hash — and the rules of
    the isolation by rules off each NIC's NSG. Before: `swept`, both pairs left there, nothing naming them any more.
    Red under M10024 (the read skipped for a state by rules)."""
    f, c, app, one, two, q, pairs, own = _by_rules(monkeypatch, form)
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept", out
    assert _ours(f, q) == [], _ours(f, q)
    assert {f"rg-app1/{q.rsplit('/', 1)[-1]}/{n}" for n in pairs[one] + pairs[two]} <= set(out["deleted"]), out
    assert all(_ours(f, nsg) == [] for nsg in own.values())
    assert _load_isolation_state(app) is None


@pytest.mark.parametrize("form", _FORMS)
def test_the_verification_by_rules_sees_the_pairs_left_on_our_quarantine(monkeypatch, form):
    """The rules on each NIC's NSG gone, the pairs on our quarantine stay: never `verified: True` — each said still
    there, on our quarantine; the gesture calls the release, which takes them off, and the next check says nothing is
    left. Before: `verified: True`, the state cleared, the release never called."""
    from glorfindel.gestures import release_needed
    f, c, app, one, two, q, pairs, own = _by_rules(monkeypatch, form)
    _off_own(f, own)
    out = c.verify_release(app)
    assert out["verified"] is False, out
    for name in pairs[one] + pairs[two]:
        assert [s for s in out["still_isolated"] if name in s and q.rsplit("/", 1)[-1] in s], (name, out)
    assert _ours(f, q) == sorted(pairs[one] + pairs[two])                                  # read only
    assert release_needed(c, app) is True
    assert c.release_isolation(app)["status"] == "released"
    assert _ours(f, q) == []
    assert release_needed(c, app) is False


def test_an_older_name_on_our_quarantine_by_rules_is_left_and_said(monkeypatch):
    """An older version's name (no hash: shared by the NICs whose hash met) at the first NIC's address on our
    quarantine, that the state by rules does not record there: never taken on its name — said with its command,
    `swept_partial`, as the release says it; never `verified: True` either. Red under M10025 (taken off)."""
    f, c, app, one, two, q, pairs, own = _by_rules(monkeypatch, "config")
    older = c._older_rule_bases("glorfindel-iso", "app", "app-nic1", one)[0]
    _put(f, q, older, 200, "Deny", "Inbound", "*", "10.0.0.11")
    _off_own(f, own)
    q_name = q.rsplit("/", 1)[-1]
    command = f"az network nsg rule delete -g rg-app1 --nsg-name {q_name} -n {older}"
    seen = c.verify_release(app)
    assert seen["verified"] is False and [s for s in seen["unreadable"] if command in s], seen
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept_partial", out
    assert _ours(f, q) == [older], _ours(f, q)
    assert [s for s in out["failed"] if command in s], out


def test_a_read_refused_by_rules_is_never_swept_nor_verified(monkeypatch):
    """Nothing of ours left on our quarantine, but its read refused (a 403): never `verified: True`, never `swept` —
    said in the release's words. Red under M10026 (the failure dropped with a state)."""
    f, c, app, one, two, q, pairs, own = _by_rules(monkeypatch, "config")
    for name in pairs[one] + pairs[two]:
        f.nsgs[key(q)]["rules"].pop(name)
    _off_own(f, own)
    assert c.verify_release(app)["verified"] is True
    _refuse_get(monkeypatch, f, q)
    seen = c.verify_release(app)
    assert seen["verified"] is not True, seen
    assert [s for s in seen["unreadable"] if "quarantine" in s and "release not verified" in s], seen
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept_partial", out
    assert [s for s in out["failed"] if "quarantine" in s and "unreadable" in s], out
    assert _load_isolation_state(app) is not None                                          # the state kept


def test_our_quarantine_without_our_tag_is_never_read_by_rules(monkeypatch):
    """An NSG of our quarantine's name without our tag (Q6): never read beyond its tags — its rules never listed, never
    touched —, said beside the verdict as the release says it (RET1), the verdict unchanged."""
    from glorfindel.providers.azure.quarantine import QUARANTINE_UNOWNED
    f, c, app, one, two, q, pairs, own = _by_rules(monkeypatch, "config")
    f.nsgs[key(q)]["tags"] = {"owner": "someone"}
    _off_own(f, own)
    lists: list = []
    real = f.network.security_rules.list
    monkeypatch.setattr(f.network.security_rules, "list", lambda rg, n: lists.append(n.lower()) or real(rg, n))
    seen = c.verify_release(app)
    assert seen["verified"] is True, seen
    assert [n for n in seen["older_left"] if QUARANTINE_UNOWNED in n], seen
    out = c.sweep_vm_rules(app)
    assert out["status"] == "swept", out
    assert _ours(f, q) == sorted(pairs[one] + pairs[two])
    assert not [n for n in lists if "quarantine" in n], lists


def test_a_state_by_rules_never_searches_the_other_groups(monkeypatch):
    """Our quarantine NSG of the region in another group (rg-old, ours), holding the first NIC's pair: a state by rules
    reads the configured group alone — the subscription's listing is the release's without state (QSB1) — so the
    reset never touches rg-old and the verification never reads it, as the release by that state. Red under M6892
    (the listing searched with a state too)."""
    f, c, app, one, two, q, pairs, own = _by_rules(monkeypatch, "config")
    old = f.add_nsg("rg-old", q.rsplit("/", 1)[-1], tags={"managed-by": "glorfindel"})
    _put(f, old, pairs[one][0], 100, "Deny", "Inbound", "*", "10.0.0.11")
    searched: list = []
    real = c._subscription_quarantines
    monkeypatch.setattr(c, "_subscription_quarantines", lambda *a: searched.append(a[0]) or real(*a))
    c.verify_release(app)
    out = c.sweep_vm_rules(app)
    assert searched == [], searched
    assert _ours(f, old) == [pairs[one][0]] and _ours(f, q) == [], out


# ── a state that names our quarantine: the two cases where it reads more (review r1 of VRS2) ──────────────────────

@pytest.mark.parametrize("gesture", ["verify", "reset"])
def test_a_state_naming_an_older_groups_quarantine_reads_the_configured_one(monkeypatch, gesture):
    """(a) The group moved: the state names our quarantine of rg-app1, `isolation.quarantine_rg` set since to rg-new,
    the NICs put back on their NSGs by someone. The release by that state reads our quarantine of rg-new too (INV18),
    so the verification and the reset now read it as well — one read by name per region of the configured group, per
    gesture (both NICs share westeurope); never the subscription's listing (QSB1). Before VRS2: no read. The pairs on
    the quarantine the state names are taken off by the reset, still there for the verification, as before."""
    f, c, app, one, two, q, pairs, own = _app_in_quarantine(monkeypatch)
    for nid in (one, two):
        f.nics[key(nid)]["nsg"] = own[nid]
    assert c._quarantines_left(_load_isolation_state(app)), "the state names our quarantine of rg-app1"
    c._quarantine_settings = lambda: (True, "rg-new")
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    searched: list = []
    listed = c._subscription_quarantines
    monkeypatch.setattr(c, "_subscription_quarantines", lambda *a: searched.append(a[0]) or listed(*a))
    calls = _count_listings(monkeypatch, f)
    if gesture == "verify":
        assert c.verify_release(app)["verified"] is False                     # the pairs on rg-app1's, still there
        assert _ours(f, q) == sorted(pairs[one] + pairs[two])
    else:
        assert c.sweep_vm_rules(app)["status"] == "swept"
        assert _ours(f, q) == []
    assert reads == [("rg-new", q.rsplit("/", 1)[-1])], reads
    assert searched == [] and calls == [], (searched, calls)


def test_a_state_naming_our_quarantine_with_the_config_unreadable_is_never_verified(monkeypatch):
    """(b) The configuration unreadable: the state names our quarantine of rg-q (the configured group, not the VM's),
    the NIC put back on its NSG, nothing of ours left anywhere. The configured group unknown, the VM's alone is read:
    as the release says it (`release_partial`), the verification says « configuration unreadable, quarantine group
    unknown (only the VM's read), release not verified » — never `verified: True` —, and the reset the same line,
    `swept_partial`, the state kept. Before VRS2: `verified: True`, and `swept`."""
    from glorfindel.providers.azure.quarantine_origin import CONFIG_UNREAD
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    mine = f.add_nsg("rg-app1", "nsg-app1")
    app = f.add_vm("rg-app1", "app", [{"rg": "rg-app1", "name": "app-nic1", "ips": ["10.0.0.11"],
                                       "subnet": subnet, "nsg": mine}])
    c = _connector(f)
    c._quarantine_settings = lambda: (True, "rg-q")
    assert c.isolate_vm(app)["status"] == "isolated"
    one = nic_id("rg-app1", "app-nic1")
    q = f.nics[key(one)]["nsg"]
    assert "/resourcegroups/rg-q/" in q.lower() and "quarantine" in q, q
    f.nics[key(one)]["nsg"] = mine
    for nsg in (q, mine):
        for name in [n for n in f.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-iso")]:
            f.nsgs[key(nsg)]["rules"].pop(name)
    assert c._quarantines_left(_load_isolation_state(app)), "the state names our quarantine of rg-q"
    assert c.verify_release(app)["verified"] is True                           # the config read: nothing left

    def unreadable():
        raise RuntimeError("glorfindel-config.yaml: invalid YAML")
    c._quarantine_settings = unreadable
    seen = c.verify_release(app)
    assert seen["verified"] is not True, seen
    assert [s for s in seen["unreadable"] if CONFIG_UNREAD in s and "release not verified" in s], seen
    out = c.sweep_vm_rules(app)                                                # the reset says it the same way
    assert out["status"] == "swept_partial" and [s for s in out["failed"] if CONFIG_UNREAD in s], out
    assert _load_isolation_state(app) is not None                                          # the state kept
