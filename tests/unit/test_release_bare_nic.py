"""ISO13 (#1706, R-C16): the original NSG put back on a bare NIC only while it is still bare.

A NIC taken off our quarantine NSG and left with none (U2, seventh review): the release, the release's
sweep without a state, and `reset --from-azure` put its original NSG back. That write was made with no
condition (`_set_nic_nsg(..., expect=None)`, or no `expect` at all): an NSG another hand put on the NIC
between the read « bare » and the write — the customer's, by its IaC — was written over, and the read
back confirmed Glorfindel's value. Now the put-back writes only if the NIC is still bare when it is read
right before the write (`expect=BARE_NIC`). An NSG not ours that came on it in between is kept, as when
the release finds it on the NIC at its first read (`_forget_original`, nothing to put back); our
quarantine NSG back on it, or a NIC that can't be read, writes nothing and is said in `failed`.

What stays (R-C16, « Reste »): a write between that last read and Azure's PUT — the SDK offers no
If-Match on a NIC's PUT, and this test's fake does not invent one.

On the in-memory Azure (fake_azure.py): no Azure call. Oracles from the fake's world (the NSG the NIC
carries, its journal of writes) and from what the release returns, never from a mark of the code.
"""
from __future__ import annotations

import pytest

from glorfindel import actions
from glorfindel.actions import AzureConnector

from .fake_azure import FakeAzure, key, nic_id, throttled, vm_id

WEB = vm_id("rg-app1", "web")
NIC = nic_id("rg-app1", "web-nic")


def _world(monkeypatch):
    """`web` on its own NSG, nsg-web; the customer's other NSG, nsg-new, in the same region."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    web_nsg = f.add_nsg("rg-app1", "nsg-web")
    new_nsg = f.add_nsg("rg-app1", "nsg-new")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": web_nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, web_nsg, new_nsg


def _lose_state():
    for p in (actions._ISOLATION_STATE_DIR.glob("*.json") if actions._ISOLATION_STATE_DIR.exists() else []):
        p.unlink()


def _left_bare(f, c) -> tuple[dict, str]:
    """Isolated by our quarantine NSG, then someone takes it off and leaves the NIC bare."""
    assert c.isolate_vm(WEB)["status"] == "isolated"
    nic = f.nics[key(NIC)]
    quarantine = nic["nsg"]
    assert actions._is_quarantine_nsg(quarantine)
    nic["nsg"] = None
    return nic, quarantine


def _meanwhile(monkeypatch, f, c, nic: dict, put: str | None):
    """When the code goes to put an NSG on the NIC it read bare, another hand writes first: `put` lands on
    the NIC between the read « bare » and the put-back's own read. Returns the writes Glorfindel made to
    the NIC from then on (the fake's journal: the API's writes only)."""
    setting = c._set_nic_nsg
    seen = {"from": None}

    def other_hand_first(nic_id_, *a, **k):
        if seen["from"] is None and key(nic_id_) == key(NIC) and nic["nsg"] is None:
            nic["nsg"] = put                         # the customer's IaC, another host: not the API's journal
            seen["from"] = len(f.journal)
        return setting(nic_id_, *a, **k)
    monkeypatch.setattr(c, "_set_nic_nsg", other_hand_first)

    def writes() -> list[dict]:
        assert seen["from"] is not None, "nothing was written between the read « bare » and the put-back"
        return [e for e in list(f.journal)[seen["from"]:] if e.get("op") == "nic.write" and e["nic"] == key(NIC)]
    return writes


# ── the release, its state there (release.py, the placement's branch) ──────────────────────────────────

def test_an_nsg_put_by_the_customer_meanwhile_is_kept_not_written_over(monkeypatch):
    f, c, _, new_nsg = _world(monkeypatch)
    nic, _ = _left_bare(f, c)
    writes = _meanwhile(monkeypatch, f, c, nic, new_nsg)
    out = c.release_isolation(WEB)
    assert key(nic["nsg"] or "") == key(new_nsg), "the customer's NSG was written over"
    assert writes() == []
    # As when the release finds it on the NIC at its first read: nothing of ours to put back.
    assert out["status"] == "released", out
    assert actions._load_isolation_state(WEB) is None


def test_our_quarantine_back_meanwhile_writes_nothing_and_is_said(monkeypatch):
    """Another host isolated it again between the two reads: never taken for « bare », never released on
    a guess — nothing written, the placement kept for the retry, the reason in `failed`."""
    f, c, _, _ = _world(monkeypatch)
    nic, quarantine = _left_bare(f, c)
    writes = _meanwhile(monkeypatch, f, c, nic, quarantine)
    out = c.release_isolation(WEB)
    assert key(nic["nsg"] or "") == key(quarantine)
    assert writes() == []
    assert out["status"] == "release_partial", out
    said = " ".join(out["failed"])
    assert "web-nic" in said and "changed since it was read" in said and "nothing written" in said
    assert actions._load_isolation_state(WEB)["placements"]


def test_still_bare_the_original_goes_back(monkeypatch):
    """No other hand: the put-back is the same as before ISO13."""
    f, c, web_nsg, _ = _world(monkeypatch)
    nic, _ = _left_bare(f, c)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert key(nic["nsg"] or "") == key(web_nsg)


# ── the release without its state (release.py, _sweep_isolation) ────────────────────────────────────────

def test_without_state_the_sweep_keeps_the_customer_s_nsg_too(monkeypatch):
    f, c, web_nsg, new_nsg = _world(monkeypatch)
    nic, _ = _left_bare(f, c)
    _lose_state()                                    # our tag on the quarantine NSG still says nsg-web
    writes = _meanwhile(monkeypatch, f, c, nic, new_nsg)
    out = c.release_isolation(WEB)
    assert key(nic["nsg"] or "") == key(new_nsg), "the customer's NSG was written over"
    assert writes() == []
    assert out["status"] == "released", out


def test_without_state_our_quarantine_back_is_said(monkeypatch):
    f, c, _, _ = _world(monkeypatch)
    nic, quarantine = _left_bare(f, c)
    _lose_state()
    writes = _meanwhile(monkeypatch, f, c, nic, quarantine)
    out = c.release_isolation(WEB)
    assert writes() == [] and key(nic["nsg"] or "") == key(quarantine)
    assert out["status"] == "release_partial", out
    assert any("changed since it was read" in x for x in out["failed"]), out


# ── reset --from-azure (reset_bare.py) ──────────────────────────────────────────────────────────────────

def test_the_reset_keeps_the_customer_s_nsg_and_says_it(monkeypatch):
    f, c, _, new_nsg = _world(monkeypatch)
    nic, _ = _left_bare(f, c)
    writes = _meanwhile(monkeypatch, f, c, nic, new_nsg)
    out = c.sweep_vm_rules(WEB)
    assert key(nic["nsg"] or "") == key(new_nsg), "the customer's NSG was written over"
    assert writes() == []
    said = " ".join(out["deleted"])
    assert "web-nic" in said and "another NSG put on it since, kept" in said, out


def test_the_reset_says_a_nic_that_changed_and_writes_nothing(monkeypatch):
    f, c, _, _ = _world(monkeypatch)
    nic, quarantine = _left_bare(f, c)
    writes = _meanwhile(monkeypatch, f, c, nic, quarantine)
    out = c.sweep_vm_rules(WEB)
    assert writes() == [] and key(nic["nsg"] or "") == key(quarantine)
    assert out["status"] == "swept_partial", out
    assert any("changed since it was read" in x for x in out["failed"]), out


# ── a pair of its own on the quarantine it left bare (release.py, _sweep_isolation; N1220b) ──────────────

def _its_pair_on(f, nsg: str) -> str:
    """web-nic's isolation pair on `nsg`, under its first name, aimed at its address: what an isolation
    writes on the NSG the NIC carries — our quarantine NSG when it sat in it (the machine's run: the NIC in
    quarantine from an earlier isolation, then isolated again)."""
    from .fake_azure import _rule_record
    from .test_invariants import _rule

    name = AzureConnector()._placement_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[0]
    for rule, direction, src, dst in ((name, "Inbound", "*", "10.0.0.4"), (f"{name}-out", "Outbound", "10.0.0.4", "*")):
        f._put_rule(f.nsgs[key(nsg)], _rule_record(_rule(rule, 120, dict(
            access="Deny", direction=direction, source_address_prefix=src, destination_address_prefix=dst,
            destination_port_range="*"))))
    return name


@pytest.mark.parametrize("case", ["lost", "kept", "429", "changed"])
def test_left_bare_its_pair_on_the_quarantine_goes_with_the_release(monkeypatch, case):
    """N1220b (#2105, the Mutants run of main, 20/12, seed 977682741): web in our quarantine with a pair of
    its own there, then someone takes the quarantine off and leaves the NIC bare. Its state lost, the
    release reads the original on our tag, puts nsg-web back — and said `released` with the pair still on
    the quarantine NSG: the NIC no longer bare, `_away_rules` passed it by; the quarantine it left was
    never added to what the sweep reads again (I3R's `left`). Red on `origin/main` d01d88439 (« lost »).
    Its state kept, the placement names the quarantine (`_quarantines_left`): green before, the control.
    Red under M3729 (« lost », « 429 »).

    The partial paths (review r1), the state lost: « 429 », the pair's removal refused — `release_partial`,
    the quarantine kept for the retry (`quarantines_left`), `verify_release` never « verified »; the retry
    takes the pair off. « changed », the put-back written then another NSG on the NIC before it is read
    again (« NSG d'origine non remis »), the pair's removal refused too (read bare, the NIC's pair is looked
    for everywhere, D80: alone, the race takes it off) — the quarantine was noted only after a put-back
    read back: the retry, the NIC no longer bare, looked for the pair nowhere and said `released` with it
    left. Red without the fix (release.py, the bare branch's `except`: `keep`), and under M3737."""
    f, c, web_nsg, new_nsg = _world(monkeypatch)
    nic, quarantine = _left_bare(f, c)
    name = _its_pair_on(f, quarantine)
    if case != "kept":
        _lose_state()

    def on_the_quarantine() -> list[str]:
        return sorted(r for r in f.nsgs[key(quarantine)]["rules"] if r.startswith(name))
    if case in ("429", "changed"):
        f.chaos = lambda op, phase, write: (_ for _ in ()).throw(throttled(op)) if op == "rule.delete" else None
    if case == "changed":
        putting = c._put_back_bare

        def then_another_nsg(nic_id_, original):
            put = putting(nic_id_, original)
            nic["nsg"] = new_nsg                     # another hand, right after our write: not read back as ours
            return put
        monkeypatch.setattr(c, "_put_back_bare", then_another_nsg)
    out = c.release_isolation(WEB)
    if case in ("429", "changed"):
        assert out["status"] == "release_partial", out
        kept = (actions._load_isolation_state(WEB) or {}).get("quarantines_left") or {}
        noted = [key("/".join(("/subscriptions/s/resourceGroups", g, "providers/Microsoft.Network",
                                "networkSecurityGroups", n))) for g, n in kept.values()]
        assert not on_the_quarantine() or noted == [key(quarantine)], (
            f"partial, its pair left on the quarantine NSG and the NSG not kept for the retry: {kept}")
        if case == "429":
            assert on_the_quarantine() and noted == [key(quarantine)], kept
            assert c.verify_release(WEB)["verified"] is False
        f.chaos = lambda op, phase, write: None
        monkeypatch.setattr(c, "_put_back_bare", AzureConnector._put_back_bare.__get__(c))
        out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert key(nic["nsg"] or "") == key(new_nsg if case == "changed" else web_nsg)
    left = on_the_quarantine()
    assert left == [], f"released, its pair left on the quarantine NSG it no longer carries: {left}"
    assert any(r.startswith("glorfindel-quarantine-deny") for r in f.nsgs[key(quarantine)]["rules"]), \
        "our quarantine NSG keeps its denies for the next VM"


def test_left_bare_the_quarantine_read_for_its_original_is_not_read_again(monkeypatch):
    """INV18 (#2118): the release reads our quarantine NSG of the region where no state names a NIC's
    quarantine — one read per region. The NIC found bare, its original read on our tag there (the read of
    `_bare_nic_original`), that quarantine goes into `left` (N1220b): the release knows it and the search by
    region never reads it again. Its pair taken off, `released`. Red under M3729: the quarantine dropped
    from `left`, the search by region reads it a second time (it then finds the pair: the release alone
    stays right, its cost doubled)."""
    f, c, web_nsg, _ = _world(monkeypatch)
    nic, quarantine = _left_bare(f, c)
    name = _its_pair_on(f, quarantine)
    _lose_state()
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert key(nic["nsg"] or "") == key(web_nsg)
    assert not [r for r in f.nsgs[key(quarantine)]["rules"] if r.startswith(name)]
    assert reads == [], f"the quarantine already read for its original, read again by region: {reads}"


# ── the configuration unreadable, a NIC found bare (quarantine_origin.py, _bare_nic_original; SUI1) ──────

@pytest.mark.parametrize("case", ["both-bare", "bare-and-back"])
def test_left_bare_an_unreadable_config_is_said_once_never_released(monkeypatch, case):
    """SUI1 (#2125, after the review of INV18): the configuration unreadable, `_bare_nic_original` read the VM's
    group for our tag and fell back on it in silence — the configured group, where our quarantine NSGs may be
    made, never read, and the release said `released`. Now it says so as the search by region does (INV18): the
    line « configuration unreadable … release not verified », once — « both-bare », web's two NICs found bare;
    « bare-and-back », web-nic bare and web-nic2 back on its own NSG (the search by region reads for it, the same
    line): `release_partial`, never `released` on a read that did not happen. The config readable again, the retry
    is `released`. Red under M3646 (nothing said, « both-bare »), M3647 (said for each bare NIC) and M3697 (said
    again by the search by region)."""
    from glorfindel.config import ConfigError
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    web_nsg, web2_nsg = f.add_nsg("rg-app1", "nsg-web"), f.add_nsg("rg-app1", "nsg-web2")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": web_nsg},
                                {"rg": "rg-app1", "name": "web-nic2", "ips": ["10.0.0.5"], "subnet": subnet,
                                 "nsg": web2_nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    assert c.isolate_vm(WEB)["status"] == "isolated"
    nic, nic2 = f.nics[key(NIC)], f.nics[key(nic_id("rg-app1", "web-nic2"))]
    assert actions._is_quarantine_nsg(nic["nsg"]) and actions._is_quarantine_nsg(nic2["nsg"])
    nic["nsg"], nic2["nsg"] = None, (None if case == "both-bare" else web2_nsg)   # left bare, or back on its own
    _lose_state()

    def unreadable():
        raise ConfigError("glorfindel-config.yaml: isolation.quarantine_rg: not a string")
    monkeypatch.setattr(c, "_quarantine_settings", unreadable)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    said = [s for s in out["failed"] if "configuration unreadable" in s]
    assert len(said) == 1 and "quarantine group unknown" in said[0] and "release not verified" in said[0], out
    assert key(nic["nsg"] or "") == key(web_nsg)      # read on our tag in the VM's group: put back
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (True, ""))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert key(nic["nsg"] or "") == key(web_nsg) and key(nic2["nsg"] or "") == key(web2_nsg)


# ── RET1 (#2132): every other reader of `_bare_nic_original` says the configuration unreadable, as the release ──
#
# Since SUI1 the release says it; the verification of a release, the reset, the unblock and the isolation fell back
# on the VM's group in silence. Each says it now, in the release's words, once for the gesture however many bare
# NICs: never a « done » on a read that did not happen — the isolation alone keeps its verdict, a note only. Nothing
# written to Azure changes: the oracles below read the fake's world and journal as well as the verdict.

_UNREAD = "configuration unreadable, quarantine group unknown (only the VM's read), release not verified"


def _unreadable_config():
    from glorfindel.config import ConfigError
    raise ConfigError("glorfindel-config.yaml: isolation.quarantine_rg: not a string")


def _two_bare(monkeypatch, subnet_nsg: bool = False):
    """`web`, two NICs with no NSG of their own (bare by design); their subnet with an NSG (`subnet_nsg`) or none."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    s_nsg = f.add_nsg("rg-net", "nsg-subnet") if subnet_nsg else None
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", s_nsg)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": None},
                                {"rg": "rg-app1", "name": "web-nic2", "ips": ["10.0.0.5"], "subnet": subnet,
                                 "nsg": None}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (True, ""))
    return f, c, s_nsg


def _said_once(lines) -> None:
    said = [s for s in lines or [] if _UNREAD in s]
    assert len(said) == 1, lines


def test_the_verification_of_a_release_says_an_unreadable_config_never_verified(monkeypatch):
    """`verify_release` read our tag for each bare NIC in the VM's group alone, the config unreadable, and said
    `verified` (RET1): the configured group, where a quarantine of ours may name its original, never read. Now the
    line is in what it could not read, once for both NICs — `verified` False; the config readable, verified. Red
    under M3162 (the verification passes nothing: verified on a read that did not happen)."""
    f, c, _ = _two_bare(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert c.release_isolation(WEB)["status"] == "released"
    assert c.verify_release(WEB)["verified"] is True
    monkeypatch.setattr(c, "_quarantine_settings", _unreadable_config)
    out = c.verify_release(WEB)
    assert out["verified"] is False, out
    _said_once(out["unreadable"])
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (True, ""))
    assert c.verify_release(WEB)["verified"] is True


def test_the_reset_of_bare_nics_says_an_unreadable_config_partial(monkeypatch):
    """`reset --from-azure` (`sweep_vm_rules`): web's two NICs left bare after our quarantine NSG was taken off, the
    state lost, the config unreadable — the originals read on our tag in the VM's group and put back, as before, but
    `swept` was said on that read alone (RET1). Now `swept_partial`, the line once in `failed`; what it writes is
    the same (each NIC back on its NSG). Red under M3163 (the reset passes nothing: `swept`)."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    web_nsg, web2_nsg = f.add_nsg("rg-app1", "nsg-web"), f.add_nsg("rg-app1", "nsg-web2")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": web_nsg},
                                {"rg": "rg-app1", "name": "web-nic2", "ips": ["10.0.0.5"], "subnet": subnet,
                                 "nsg": web2_nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (True, ""))
    assert c.isolate_vm(WEB)["status"] == "isolated"
    nic, nic2 = f.nics[key(NIC)], f.nics[key(nic_id("rg-app1", "web-nic2"))]
    nic["nsg"], nic2["nsg"] = None, None                  # our quarantine taken off both, left bare
    _lose_state()
    monkeypatch.setattr(c, "_quarantine_settings", _unreadable_config)
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    _said_once(out["failed"])
    assert key(nic["nsg"] or "") == key(web_nsg) and key(nic2["nsg"] or "") == key(web2_nsg)
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (True, ""))
    assert c.sweep_vm_rules(WEB)["status"] == "swept"


def test_the_unblock_of_bare_nics_says_an_unreadable_config_partial(monkeypatch):
    """The unblock looks for a bare NIC's NSG away from it on our tag (`_original_away`), in the VM's group alone,
    the config unreadable — and said `unblocked` (RET1). Now `unblock_partial`, the line once in `failed` for the
    two NICs; the block's rules taken off all the same. Red under M3164 (`_original_away` passes nothing) and
    M3380 (the unblock does not hand it its `failed`)."""
    from .fake_azure import ATTACKER
    f, c, s_nsg = _two_bare(monkeypatch, subnet_nsg=True)
    assert c.block_suspicious_ip(ATTACKER, WEB)["status"] == "blocked"
    assert [n for n in f.nsgs[key(s_nsg)]["rules"] if n.startswith("glorfindel-block")]
    monkeypatch.setattr(c, "_quarantine_settings", _unreadable_config)
    out = c.unblock_ip(ATTACKER, WEB)
    assert out["status"] == "unblock_partial", out
    _said_once(out["failed"])
    assert not [n for n in f.nsgs[key(s_nsg)]["rules"] if n.startswith("glorfindel-block")]
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (True, ""))
    assert c.unblock_ip(ATTACKER, WEB)["status"] in ("unblocked", "not_found")


def test_the_isolation_notes_an_unreadable_config_its_verdict_unchanged(monkeypatch):
    """The isolation of a bare NIC reads our tag for what it carried before (U2) — the config unreadable by then (read
    at the start, unreadable when the tag is read), in the VM's group alone. Its verdict never changes for it: both
    NICs in our quarantine, `isolated`; the line once, a note (`quarantine_group_note`). Red under M3381 (the
    isolation passes nothing: no note)."""
    f, c, _ = _two_bare(monkeypatch)
    group = c._quarantine_group

    def unreadable_then(vm_rg):
        c._quarantine_settings = _unreadable_config
        try:
            return group(vm_rg)
        finally:
            c._quarantine_settings = lambda: (True, "")
    monkeypatch.setattr(c, "_quarantine_group", unreadable_then)
    out = c.isolate_vm(WEB)
    assert out["status"] == "isolated", out
    assert _UNREAD in out.get("quarantine_group_note", ""), out
    assert all(actions._is_quarantine_nsg(n["nsg"] or "") for n in f.nics.values())
    monkeypatch.setattr(c, "_quarantine_group", group)
    assert "quarantine_group_note" not in c.isolate_vm(WEB)


# ── RET1, the review r1 (2): nothing of ours seen, only the config unreadable — the gesture refused ─────────────
#
# A VM never isolated, no state, its NICs bare (its subnet's NSG only), the config unreadable. The verification says
# « not verified » for the config alone: `release_needed` said True and the gesture went on — a probation prepared
# (its ports rule placed on Azure when administration ports are exposed), a `release_partial` that wrote an isolation
# state for a VM never isolated, the state the model reads as « État actuel de la VM ». Now refused, a line for a
# human; nothing cleared nor written: no probation, no state, no write on the fake.

def _never_isolated(monkeypatch):
    """The world of the review's probe (p2): `web`'s two NICs bare, its subnet's NSG, never isolated; then the
    config unreadable. Returns the world, the connector and the fake's writes from then on."""
    from glorfindel.response.state import _load_isolation_state
    f, c, _ = _two_bare(monkeypatch, subnet_nsg=True)
    assert _load_isolation_state(WEB) is None
    monkeypatch.setattr(c, "_quarantine_settings", _unreadable_config)
    writes: list = []
    f.chaos = lambda op, phase, write: writes.append(op) if write and phase == "before" else None
    return f, c, writes


def _nothing_written(writes) -> None:
    from glorfindel import probation
    from glorfindel.response.state import _load_isolation_state
    assert writes == [], writes
    assert probation.load(WEB) is None and _load_isolation_state(WEB) is None


def test_the_cli_refuses_a_release_only_the_unreadable_config_keeps_from_verified(monkeypatch):
    """`glorfindel release web --yes`: exit 1, the line « configuration unreadable: fix it, then release again » (the
    CLI's boundary says it in one line) — nothing written. The config readable again, « nothing to release », as
    before RET1. Red under M3038."""
    from click.testing import CliRunner
    from glorfindel import cli
    f, c, writes = _never_isolated(monkeypatch)
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: c)
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    res = CliRunner().invoke(cli.cli, ["release", WEB, "--yes"])
    assert res.exit_code == 1, (res.output, res.exception)
    assert "configuration unreadable: fix it, then release again" in res.output, res.output
    _nothing_written(writes)
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (True, ""))
    res = CliRunner().invoke(cli.cli, ["release", WEB, "--yes"])
    assert res.exit_code == 0 and "No active isolation found" in res.output, (res.output, res.exception)
    _nothing_written(writes)


def test_the_queue_refuses_it_too_and_says_why_on_its_receipt(tmp_path, monkeypatch):
    """The same gesture asked through the queue (FS1b, the code of the CLI). The queue asks a state first
    (`nothing_to_undo`): here a stale one, its rules gone, the NIC bare by design. The receipt `refused` (guard), its
    reason the same line; nothing written, the state as it was. Red under M3038."""
    from glorfindel import probation
    from glorfindel.response.state import _load_isolation_state, _save_isolation_state
    from .test_action_queue_watch import _ask, _receipt, make_world
    w = make_world(tmp_path, monkeypatch)
    f, c = w["fake"], w["conn"]
    f.nics[key(NIC)]["nsg"] = None                         # bare by design: its subnet's NSG only
    _save_isolation_state("web", {"resource_id": WEB, "isolated_at": "2026-12-01T10:00:00+00:00"})
    state = _load_isolation_state(WEB)
    monkeypatch.setattr(c, "_quarantine_settings", _unreadable_config)
    writes: list = []
    f.chaos = lambda op, phase, write: writes.append(op) if write and phase == "before" else None
    doc = _ask(w, "release_isolation")
    w["q"].poll()
    r = _receipt(w, doc)
    assert (r["state"], r["code"]) == ("refused", "guard"), r
    assert "configuration unreadable: fix it, then release again" in r["reason"], r
    assert writes == [] and probation.load(WEB) is None and _load_isolation_state(WEB) == state


def test_a_rule_of_ours_still_on_a_nic_is_released_though_the_config_is_unreadable(monkeypatch):
    """The refusal is for nothing seen: web isolated by rules, the config unreadable — its rules still on a NIC,
    the gesture goes on (`release_needed` True) as before; the release says what it could not read."""
    from glorfindel.gestures import release_needed
    f, c, s_nsg = _two_bare(monkeypatch, subnet_nsg=True)
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    monkeypatch.setattr(c, "_quarantine_settings", lambda: (False, ""))
    assert c.isolate_vm(WEB)["status"] == "isolated"
    monkeypatch.setattr(c, "_quarantine_settings", _unreadable_config)
    assert release_needed(c, WEB, said=[]) is True
