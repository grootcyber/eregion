"""N1224a (#2197): one of our quarantine NSGs is never the original of a NIC.

The Mutants run of 24/12, on unmutated code (I3: `release said released, …/web is not back to its design`): a NIC in
our quarantine NSG of its group; the configuration names another group (`isolation.quarantine_rg`); that quarantine
NSG loses its tag `managed-by: glorfindel` for a moment, and the VM is isolated again then (the reassertion). Without
its tag, our NSG read as the one the NIC carried: written as its original, in the state and in the tag on the new
quarantine NSG, over what the first isolation had recorded. The tag back, the release put the NIC back on our older
quarantine NSG, twice, and said `released`, its state cleared: the VM still cut off, nothing recorded any more.

Two guards. The isolation: an NSG of our quarantine's name without our tag, that the local state records as this very
NIC's quarantine, is ours — what was recorded stands (one no state records is the customer's, Q6). Every reader of the
state's original — the release and its sweep, the lift's door, the reset, the unblock, the probation's rule: one of
our quarantine NSGs, written there by an earlier version, is no original — our tags say it, else it is unknown and the
NIC is kept, never `released`.

On the in-memory Azure (fake_azure.py): no Azure call. Oracles from the fake's world (the NSG each NIC carries, the
rules on each NSG) and from what each gesture returns.
"""
from __future__ import annotations

import pytest

from glorfindel.actions import AzureConnector, _load_isolation_state, _save_isolation_state
from glorfindel.providers.azure.quarantine import OriginalUnknown

from .fake_azure import ATTACKER, FakeAzure, key, nic_id, vm_id

WEB = vm_id("rg-app1", "web")
NIC = nic_id("rg-app1", "web-nic")
Q_NAME = "nsg-glorfindel-quarantine-westeurope"


def _world(monkeypatch, own: bool = True):
    """`web` on its own NSG, nsg-web (`own`), or with none; the quarantine made in the VM's group."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    web_nsg = f.add_nsg("rg-app1", "nsg-web") if own else None
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": web_nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c._quarantine_settings = lambda: (True, "")
    return f, c, web_nsg


def _on(f) -> str:
    return key(f.nics[key(NIC)]["nsg"] or "")


def _placement() -> dict:
    [p] = _load_isolation_state(WEB)["placements"]
    return p


def _moved(monkeypatch, own: bool = True):
    """Isolated in our quarantine of rg-app1, then the group configured is rg-sec."""
    f, c, web_nsg = _world(monkeypatch, own)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    older = f.nics[key(NIC)]["nsg"]
    assert older.lower().endswith(f"/rg-app1/providers/microsoft.network/networksecuritygroups/{Q_NAME}")
    c._quarantine_settings = lambda: (True, "rg-sec")
    return f, c, web_nsg, older


def _written_by_an_earlier_version(monkeypatch, own: bool = True):
    """What an earlier version left: the NIC in our quarantine of rg-sec, our older one (rg-app1) written as its
    original in the state and in the tag; the older NSG's own tag of the NIC as the first isolation wrote it."""
    f, c, web_nsg, older = _moved(monkeypatch, own)
    tags = f.nsgs[key(older)]["tags"]
    del tags["managed-by"]
    assert c.isolate_vm(WEB)["status"] == "isolated"
    tags["managed-by"] = "glorfindel"
    now = f.nics[key(NIC)]["nsg"]
    assert "/rg-sec/" in now.lower()
    state = _load_isolation_state(WEB)
    state["placements"][0]["original_nsg_id"] = older
    _save_isolation_state(WEB, state)
    f.nsgs[key(now)]["tags"][c._orig_tag(NIC)] = older
    return f, c, web_nsg, older, now


# ── the isolation: our quarantine, its tag gone, is not the NSG the NIC carried ────────────────────────

@pytest.mark.parametrize("tag_back", [True, False])
@pytest.mark.parametrize("own", [True, False])
def test_isolated_again_while_our_quarantine_lost_its_tag_the_first_original_stands(monkeypatch, own, tag_back):
    """The night's case: the original recorded first (nsg-web, or none) stays the state's and our tag's; the
    release puts it back — whether the older quarantine NSG got its tag back or not."""
    f, c, web_nsg, older = _moved(monkeypatch, own)
    tags = f.nsgs[key(older)]["tags"]
    del tags["managed-by"]
    assert c.isolate_vm(WEB)["status"] == "isolated"
    now = f.nics[key(NIC)]["nsg"]
    assert "/rg-sec/" in now.lower()
    p = _placement()
    assert "original_nsg_id" in p and key(p["original_nsg_id"] or "") == key(web_nsg or ""), p
    assert key(f.nsgs[key(now)]["tags"][c._orig_tag(NIC)]) == key(web_nsg or "none")
    if tag_back:
        tags["managed-by"] = "glorfindel"
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _on(f) == key(web_nsg or "")
    assert _load_isolation_state(WEB) is None


def test_isolated_again_the_state_silent_on_the_original_our_tag_there_says_it(monkeypatch):
    """The state knows the NIC is in that quarantine but not its original: our tag on it, proven ours by the state,
    is read — and followed."""
    f, c, web_nsg, older = _moved(monkeypatch)
    state = _load_isolation_state(WEB)
    del state["placements"][0]["original_nsg_id"]
    _save_isolation_state(WEB, state)
    del f.nsgs[key(older)]["tags"]["managed-by"]
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert key(_placement()["original_nsg_id"]) == key(web_nsg)
    assert c.release_isolation(WEB)["status"] == "released"
    assert _on(f) == key(web_nsg)


def test_isolated_again_an_original_nothing_says_is_unknown_and_why_is_kept(monkeypatch):
    """Neither the state nor our tag says the original: unknown, never our quarantine NSG — the NIC isolated all the
    same, why it is unknown carried over (SEC-H), the release partial."""
    f, c, _, older = _moved(monkeypatch)
    state = _load_isolation_state(WEB)
    del state["placements"][0]["original_nsg_id"]
    state["placements"][0]["original_conflict"] = "another group names it"
    _save_isolation_state(WEB, state)
    f.nsgs[key(older)]["tags"].clear()
    assert c.isolate_vm(WEB)["status"] == "isolated"
    now = _on(f)
    assert "/rg-sec/" in now
    p = _placement()
    assert "original_nsg_id" not in p and p["original_conflict"] == "another group names it", p
    assert c._orig_tag(NIC) not in f.nsgs[now]["tags"]
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial" and "another group names it" in " ".join(out["failed"]), out
    assert _on(f) == now


def test_the_customer_s_nsg_of_our_name_is_their_original(monkeypatch):
    """Q6: an NSG that only has our name, no state recording the NIC in quarantine on it, is the customer's: the
    NIC's original, put back by the release."""
    f, c, _ = _world(monkeypatch)
    theirs = f.add_nsg("rg-theirs", Q_NAME)
    f.nics[key(NIC)]["nsg"] = theirs
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert _on(f) != key(theirs)
    assert key(_placement()["original_nsg_id"]) == key(theirs)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _on(f) == key(theirs)


def test_a_state_of_another_quarantine_does_not_make_the_customer_s_nsg_ours(monkeypatch):
    """The state records the NIC in our quarantine of rg-app1; the customer put it on an NSG of theirs with our name,
    in another group: theirs, the original of the new isolation (Q6)."""
    f, c, _, _ = _moved(monkeypatch)
    theirs = f.add_nsg("rg-theirs", Q_NAME)
    f.nics[key(NIC)]["nsg"] = theirs
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert key(_placement()["original_nsg_id"]) == key(theirs)


# ── a state an earlier version wrote: our quarantine NSG named as the original ─────────────────────────

@pytest.mark.parametrize("own", [True, False])
def test_the_release_never_puts_a_nic_back_on_our_older_quarantine(monkeypatch, own):
    f, c, web_nsg, _, _ = _written_by_an_earlier_version(monkeypatch, own)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _on(f) == key(web_nsg or "")


def test_the_sweep_takes_a_nic_moved_back_by_hand_out_of_our_older_quarantine(monkeypatch):
    """The state's placement is on rg-sec's NSG, the NIC was put back on rg-app1's by hand: the release's sweep finds
    it there, and the state's original is that very NSG — put « back » on itself, `released` was said."""
    f, c, web_nsg, older, _ = _written_by_an_earlier_version(monkeypatch)
    f.nics[key(NIC)]["nsg"] = older
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _on(f) == key(web_nsg)


def test_our_older_quarantine_without_its_tag_is_not_put_back_either(monkeypatch):
    """It still carries this NIC's original: it was ours. Its word is not followed (anyone could write it, SEC-H): the
    release partial, the NIC kept; the operator's tag on the quarantine the NIC is in settles it."""
    f, c, web_nsg, older, now = _written_by_an_earlier_version(monkeypatch)
    del f.nsgs[key(older)]["tags"]["managed-by"]
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert _on(f) == key(now)
    assert _load_isolation_state(WEB)["placements"]
    f.nsgs[key(now)]["tags"][c._orig_tag(NIC)] = web_nsg
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _on(f) == key(web_nsg)


def test_no_tag_says_the_original_the_release_is_partial(monkeypatch):
    f, c, _, older, now = _written_by_an_earlier_version(monkeypatch)
    f.nsgs[key(older)]["tags"].pop(c._orig_tag(NIC))
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert c._orig_tag(NIC) in " ".join(out["failed"])             # the way out: the tag to write
    assert _on(f) == key(now)


def test_the_older_quarantine_unreadable_is_unknown_never_released(monkeypatch):
    f, c, _, older, now = _written_by_an_earlier_version(monkeypatch)
    read = c._quarantine_tags

    def refused(q):
        if key(q["nsg_id"]) == key(older):
            raise RuntimeError("(429) Too many requests")
        return read(q)
    monkeypatch.setattr(c, "_quarantine_tags", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial" and "429" in " ".join(out["failed"]), out
    assert _on(f) == key(now)


def test_the_older_quarantine_deleted_since_is_said_the_nic_kept(monkeypatch):
    """The NSG the state names is gone (a 404): nothing to put back, said with the way out, the NIC kept."""
    f, c, web_nsg, older, now = _written_by_an_earlier_version(monkeypatch)
    del f.nsgs[key(older)]
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial" and "n'existe plus" in " ".join(out["failed"]), out
    assert _on(f) == key(now)
    f.nics[key(NIC)]["nsg"] = web_nsg                              # the way out: the NSG put by hand
    assert c.release_isolation(WEB)["status"] == "released"
    assert _on(f) == key(web_nsg)


def test_the_door_s_plan_is_the_release_s(monkeypatch):
    """One plan (LEV3): the lift's door and the probation's rule read the NSG the release will put back."""
    f, c, web_nsg, older, _ = _written_by_an_earlier_version(monkeypatch)
    assert key(c._planned_origin(_placement())) == key(web_nsg)
    f.nsgs[key(older)]["tags"].pop(c._orig_tag(NIC))
    with pytest.raises(OriginalUnknown):
        c._planned_origin(_placement())


@pytest.mark.parametrize("bare", [False, True])
def test_the_reset_never_puts_a_nic_back_on_our_older_quarantine(monkeypatch, bare):
    f, c, web_nsg, _, _ = _written_by_an_earlier_version(monkeypatch)
    if bare:
        f.nics[key(NIC)]["nsg"] = None
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert _on(f) == key(web_nsg)


def test_the_reset_of_a_bare_nic_whose_original_nothing_says_is_partial(monkeypatch):
    f, c, _, older, _ = _written_by_an_earlier_version(monkeypatch)
    f.nics[key(NIC)]["nsg"] = None
    f.nsgs[key(older)]["tags"].pop(c._orig_tag(NIC))
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    assert _on(f) == ""
    assert _load_isolation_state(WEB)["placements"]


def test_the_unblock_looks_on_the_nic_s_own_nsg_not_on_our_older_quarantine(monkeypatch):
    """Blocked on nsg-web before the isolation, the pair out of sight behind the quarantine: looked for on the NSG
    the state named, our older quarantine, it was `not_found`, the address still blocked at the release."""
    f, c, web_nsg = _world(monkeypatch)
    assert c.block_suspicious_ip(ATTACKER, WEB, scope="vm")["status"] == "blocked"
    pair = dict(f.nsgs[key(web_nsg)]["rules"])
    assert [n for n in pair if n.startswith("glorfindel-block")]
    from glorfindel.response.state import _BLOCK_STATE_DIR
    f2, c2, web2, _, _ = _written_by_an_earlier_version(monkeypatch)
    f2.nsgs[key(web2)]["rules"].update(pair)
    for entry in _BLOCK_STATE_DIR.glob("*.json"):
        entry.unlink()                                             # its entry lost: only the views look
    out = c2.unblock_ip(ATTACKER, WEB)
    assert out["status"] == "unblocked", out
    assert not [n for n in f2.nsgs[key(web2)]["rules"] if n.startswith("glorfindel-block")]
