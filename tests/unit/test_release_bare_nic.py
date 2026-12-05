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

from glorfindel import actions
from glorfindel.actions import AzureConnector

from .fake_azure import FakeAzure, key, nic_id, vm_id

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
