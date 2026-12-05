"""ISO16 (#1712, R-C04): the release looks for a NIC's isolation rules on an NSG it left.

A VM isolated by rules on its NIC's NSG (A); someone puts another NSG (B) on the NIC in its place — A
not taken off and left bare (D80), replaced. The case the register states, the pair its placement names
left on A, does not happen: the release undoes each placement by its names on the NSG the placement
names, wherever the NIC is now (the first test, green before ISO16, holds it). What did: the release's
sweep — its net for what the state doesn't know (a crash between Azure's write and the state file, the
isolation's other pair it could not take off, I4B) — looked only at the NSGs that govern the NIC now.
A rule of the NIC's isolation left on A under a name no placement holds was out of its sight:
`released`, the state forgotten, and A put back on the NIC (a redeploy, the third party's rollback)
cut the VM off in silence. Now the NSGs the state's placements name, that no longer govern the NIC
nor its subnet, are read by their id (`glorfindel/providers/azure/away.py`, `_left_quarantine_rules`): the
rules proven the NIC's taken off with the sweep's guards, a turned one kept and said, an unreadable
listing `release_partial` naming the NSG and kept for the retry (`nsgs_left`), a 404 nothing there.

On the in-memory Azure (fake_azure.py): no Azure call. Oracles from the fake's world (the rules an NSG
holds, the flows its evaluation lets through) and what the release returns, never a mark of the code.
"""
from __future__ import annotations

from glorfindel.actions import AzureConnector

from .fake_azure import FakeAzure, _rule_record, key, nic_id, open_flows, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")
NIC = nic_id("rg-app1", "web-nic")
BATCH = vm_id("rg-new", "batch")
BATCH_NIC = nic_id("rg-new", "batch-nic")


def _world(monkeypatch, shared: bool = False):
    """web on its NIC's NSG nsg-web (A); nsg-new (B), the customer's other NSG; batch at 10.0.0.5, on A
    too with `shared` (A then governs another VM), else on its own nsg-batch. Isolation by rules."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    a = f.add_nsg("rg-app1", "nsg-web")
    b = f.add_nsg("rg-app1", "nsg-new")
    batch_nsg = a if shared else f.add_nsg("rg-new", "nsg-batch")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": a}])
    f.add_vm("rg-new", "batch", [{"rg": "rg-new", "name": "batch-nic", "ips": ["10.0.0.5"], "subnet": subnet,
                                  "nsg": batch_nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, a, b


def _names(n: int) -> str:
    """The NIC's isolation name: 0 its first, 1 its second (I4B)."""
    return AzureConnector()._placement_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[n]


def _put(f, nsg: str, name: str, priority: int, access: str, direction: str, src: str, dst: str) -> None:
    f._put_rule(f.nsgs[key(nsg)], _rule_record(_rule(name, priority, dict(
        access=access, direction=direction, source_address_prefix=src, destination_address_prefix=dst,
        destination_port_range="*"))))


def _unnamed_pair(f, nsg: str) -> str:
    """web-nic's deny pair under its second name on `nsg`, aimed at its address: an isolation the state
    doesn't name (written before a crash cut the state's write, or the other pair the isolation could
    not take off) — the release's sweep is the net for it."""
    name = _names(1)
    _put(f, nsg, name, 120, "Deny", "Inbound", "*", "10.0.0.4")
    _put(f, nsg, f"{name}-out", 120, "Deny", "Outbound", "10.0.0.4", "*")
    return name


def _isolated_then_replaced(monkeypatch, shared: bool = False, unnamed: bool = True):
    """web isolated on A (its placement there), a pair of its own on A that no placement names, then the
    third party puts B on web-nic in A's place (the dicts: not an API write). Returns the world, the
    connector, A, B, the flows web had before anything, and the unnamed pair's name."""
    f, c, a, b = _world(monkeypatch, shared)
    before = open_flows(f.snapshot(), WEB)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    name = _unnamed_pair(f, a) if unnamed else None
    f.nics[key(NIC)]["nsg"] = b
    return f, c, a, b, before, name


def _iso_on(f, nsg: str) -> list[str]:
    return sorted(n for n in f.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-iso"))


def _web_on(f, nsg: str) -> frozenset:
    """web's flows once `nsg` is put back on its NIC (a redeploy, the third party's rollback)."""
    f.nics[key(NIC)]["nsg"] = nsg
    return open_flows(f.snapshot(), WEB)


# ── the case as the register states it: the placement's pair (green before ISO16) ───────────────────────

def test_the_pair_its_placement_names_goes_from_the_nsg_the_nic_left(monkeypatch):
    """The placement names A and its rules: the release undoes it there, wherever the NIC is now —
    `released`, A empty, A put back opens web as before. R-C04 as stated did not happen; kept."""
    f, c, a, b, before, _ = _isolated_then_replaced(monkeypatch, unnamed=False)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == []
    assert _web_on(f, a) == before


# ── what the sweep missed: a pair of the NIC's on A that no placement names ─────────────────────────────

def test_a_nics_pair_no_placement_names_goes_from_the_nsg_it_left(monkeypatch):
    """Before ISO16: `released`, the pair left on A; A put back cut web off in silence. Taken off now."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == [], _iso_on(f, a)
    assert _web_on(f, a) == before


def test_a_turned_rule_on_the_nsg_the_nic_left_is_kept_and_said(monkeypatch):
    """The unnamed pair's inbound rule turned into an allow toward batch's address, on A — which governs
    batch: taken off, batch loses what it opens (I4B). Kept, said with A named, `release_partial`."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch, shared=True)
    _put(f, a, name, 120, "Allow", "Inbound", "*", "10.0.0.5")
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert name in f.nsgs[key(a)]["rules"]
    said = [s for s in out["failed"] if name in s]
    assert len(said) == 1 and "nsg-web" in said[0] and "gardée" in said[0], out


def test_an_unreadable_left_nsg_is_release_partial_and_looked_at_again(monkeypatch):
    """A's rules can't be listed (a 403, a 429): nothing found is not nothing there (A0) —
    `release_partial` naming A, never `released`. The placement's own undo went through (its names, by
    delete): the partial state keeps A (`nsgs_left`) for the retry, which takes the pair off."""
    from glorfindel.actions import _load_isolation_state
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch)
    real = f.network.security_rules.list

    def refused(rg, nsg):
        if nsg.lower() == "nsg-web":
            raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
        return real(rg, nsg)
    monkeypatch.setattr(f.network.security_rules, "list", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert any("nsg-web" in s and "web-nic" in s for s in out["failed"]), out
    assert _iso_on(f, a) == sorted([name, f"{name}-out"])
    assert _load_isolation_state(WEB)["placements"] == []
    monkeypatch.setattr(f.network.security_rules, "list", real)
    # Between the two: the verification reads A from the partial state too, never « verified » (I3V).
    v = c.verify_release(WEB)
    assert v["verified"] is False and any(name in s and "nsg-web" in s for s in v["still_isolated"]), v
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == [] and _load_isolation_state(WEB) is None
    assert _web_on(f, a) == before


def test_a_left_nsg_deleted_since_is_nothing_there(monkeypatch):
    """A deleted after the NIC left it (a 404): nothing there — `released`."""
    f, c, a, b, before, _ = _isolated_then_replaced(monkeypatch, unnamed=False)
    assert f.delete_nsg(a)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out


def test_no_rule_of_another_moves_on_the_nsg_the_nic_left(monkeypatch):
    """A governs batch now too: batch's own isolation pair there, a customer rule, a deny of the
    customer's aimed at web's address under its own name — none touched; web's unnamed pair alone goes."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch, shared=True)
    assert c.isolate_vm(BATCH)["status"] == "isolated"
    _put(f, a, "customer-deny-web", 300, "Deny", "Inbound", "*", "10.0.0.4")
    _put(f, a, "customer-allow-https", 310, "Allow", "Inbound", "*", "*")
    others = {n: dict(r) for n, r in f.nsgs[key(a)]["rules"].items() if n not in (name, f"{name}-out")}
    others = {n: r for n, r in others.items() if "-web-web-nic-" not in n}
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert {n: r for n, r in f.nsgs[key(a)]["rules"].items()} == others
    assert any("batch" in n for n in others) and "customer-deny-web" in others


def test_no_read_of_more_when_the_nic_left_no_nsg(monkeypatch):
    """The cost: a NIC still on the NSG its placement names — the release lists only the NSGs that
    govern it, each once."""
    f, c, a, b = _world(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    real, listed = f.network.security_rules.list, []

    def counted(rg, nsg):
        listed.append(nsg.lower())
        return real(rg, nsg)
    monkeypatch.setattr(f.network.security_rules, "list", counted)
    assert c.release_isolation(WEB)["status"] == "released"
    assert listed == ["nsg-web"], listed


def test_the_verification_and_the_reset_see_the_pair_on_the_nsg_the_nic_left(monkeypatch):
    """verify_release and `reset --from-azure` read the NSG a placement names that the NIC left (I3V):
    the unnamed pair is « still isolated » for one, taken off by the other."""
    f, c, a, b, before, name = _isolated_then_replaced(monkeypatch)
    v = c.verify_release(WEB)
    assert v["verified"] is False and any(name in s for s in v["still_isolated"]), v
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept", out
    assert _iso_on(f, a) == [] and _web_on(f, a) == before


def test_a_nic_held_in_the_quarantine_keeps_its_rules_on_the_nsg_it_comes_back_to(monkeypatch):
    """Isolated by rules on A, then again by our quarantine NSG (its placement on A kept); the quarantine
    undo refused: web-nic stays in it — it has not left A, which comes back with it. Its rules there are
    not read nor taken off (they may be all that cuts it off once back), A kept for the retry
    (`nsgs_left`); the retry, web-nic back on A, takes the pair off with the sweep of the NSGs it carries."""
    from glorfindel.actions import _load_isolation_state
    f, c, a, b = _world(monkeypatch)
    before = open_flows(f.snapshot(), WEB)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    name = _unnamed_pair(f, a)
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG")
    assert c.isolate_vm(WEB)["status"] == "isolated" and "quarantine" in f.nics[key(NIC)]["nsg"]
    real = c._unquarantine

    def refused(*args, **kwargs):
        raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
    monkeypatch.setattr(c, "_unquarantine", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert name in _iso_on(f, a) and f"{name}-out" in _iso_on(f, a)
    assert _load_isolation_state(WEB)["nsgs_left"] == {NIC: [["rg-app1", "nsg-web"]]}
    monkeypatch.setattr(c, "_unquarantine", real)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, a) == [] and open_flows(f.snapshot(), WEB) == before
