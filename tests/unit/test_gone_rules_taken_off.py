"""ISO22b (#1832, R-C07): the release of a deleted VM whose state is lost takes off the rules its mark proves.

web isolated on its subnet's NSG (shared with app), then deleted with its NIC, its state lost (a crash, a
home wiped). ISO22 named the pair left for web-nic, aimed at an address Azure hands to the next VM, and
took nothing off. Jonathan's decision of 07/12 (Q30 B): the release takes them off, by the path a known
NIC's take (I7S: the NIC read first, the guard of turned rules, then the delete); it stays `released`
(Q31 A); `left` keeps only what could not go — the NIC on a VM of the same name, a rule the guard holds,
Azure's refusal.

On the in-memory Azure (fake_azure.py): no Azure call. The oracles are the fake's rules and flows and
what the release says — never a code marker (A0); web's mark is computed here, from its NIC's id.
"""
from __future__ import annotations

import hashlib

from glorfindel.response.state import _load_isolation_state

from .fake_azure import _rule_record, key, nic_id, open_flows
from .test_invariants import _rule
from .test_lift_says_kept import APP, WEB, _gone_without_state, _ours, _shared

MARK = hashlib.sha256(nic_id("rg-app1", "web-nic").lower().encode()).hexdigest()[:32]


def _flows(f, vm):
    return open_flows({"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}, vm)


def _webs(g: dict) -> dict:
    """web's rules on the NSG, by its mark: the pair its isolation wrote for web-nic."""
    return {n: r for n, r in _ours(g).items() if n.removesuffix("-out").endswith(MARK)}


def _isolated_then_gone(monkeypatch):
    f, c, g = _shared(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    pair = _webs(g)
    assert len(pair) == 2, sorted(_ours(g))
    _gone_without_state(f, WEB)
    return f, c, g, pair


def test_the_next_vm_given_the_address_gets_its_flows_back(monkeypatch):
    """The harm R-C07 names: the pair aims at 10.0.0.4, which Azure hands to the next VM of the subnet.
    The release takes it off: that VM's flows are those of the subnet, app's unchanged."""
    f, c, g, pair = _isolated_then_gone(monkeypatch)
    subnet = next(iter(f.subnets.values()))["id"]
    nxt = f.add_vm("rg-app3", "next", [{"rg": "rg-app3", "name": "next-nic", "ips": ["10.0.0.4"],
                                        "subnet": subnet, "nsg": None}])
    cut, flows = _flows(f, nxt), _flows(f, APP)
    out = c.release_isolation(WEB)
    assert out["status"] == "released" and "left" not in out, out
    assert _webs(g) == {}, "a rule of web's stayed"
    ways = {w[2:] for w in flows}                 # (side, peer, port): app's, which nothing of web's cut
    assert {w[2:] for w in _flows(f, nxt)} == ways and _flows(f, nxt) > cut, "the next VM still cut"
    assert _flows(f, APP) == flows, "app's flows changed"
    assert sorted(out["taken_off"]) == sorted(f"rg-net/nsg-subnet/{n}" for n in pair), out


def test_a_nic_now_on_a_vm_of_the_same_name_keeps_its_rules_said(monkeypatch):
    """web-nic kept by Azure, given since to another VM named web (rg-b): its isolation carries the
    same names — the rules stay, each said under `left` with why, nothing taken off, `released`."""
    f, c, g, pair = _isolated_then_gone(monkeypatch)
    subnet = next(iter(f.subnets.values()))["id"]
    f.add_vm("rg-b", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                              "nsg": None}])
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _webs(g) == pair, "a rule of the other web's taken off"
    assert "taken_off" not in out, out
    said = out.get("left") or []
    assert sorted(x.split(" left:")[0] for x in said) == sorted(f"rg-net/nsg-subnet/{n}" for n in pair), said
    assert all("rg-b/web" in x and x.count("az network nsg rule delete") == 1 for x in said), said
    # ISO23b (the r2 of ISO22b): the gesture in full, its NSG and its rule named — never the bare command
    assert all(f"(az network nsg rule delete -g rg-net --nsg-name nsg-subnet -n {x.split(' left:')[0].rsplit('/', 1)[-1]})"
               in x for x in said), said


def test_a_rule_turned_into_an_allow_for_a_live_vm_is_kept_said(monkeypatch):
    """Someone turned web's inbound deny into an allow, and the address went to `next` since: taking it
    off would cut what it lets in to next — kept by the guard (I4B), said « kept » under `left`; the
    outbound deny, which holds nothing back, goes. `released`."""
    f, c, g, pair = _isolated_then_gone(monkeypatch)
    inbound = next(n for n in pair if not n.endswith("-out"))
    g["rules"][inbound]["access"] = "Allow"
    subnet = next(iter(f.subnets.values()))["id"]
    nxt = f.add_vm("rg-app3", "next", [{"rg": "rg-app3", "name": "next-nic", "ips": ["10.0.0.4"],
                                        "subnet": subnet, "nsg": None}])
    flows = _flows(f, nxt)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert set(_webs(g)) == {inbound}, sorted(_webs(g))
    assert out.get("taken_off") == [f"rg-net/nsg-subnet/{inbound}-out"], out
    said = out.get("left") or []
    assert len(said) == 1 and said[0].startswith(f"rg-net/nsg-subnet/{inbound} left:"), said
    assert "kept by the guard of turned rules: " in said[0], said
    assert _flows(f, nxt) >= flows, "what the turned rule lets in to next was cut"


def test_a_delete_azure_refuses_is_said_left_the_release_released(monkeypatch):
    """Azure refuses the deletes (a lock, the role removed): each rule stays, said under `left` with
    Azure's word and the gesture; the release stays `released` (Q31 A)."""
    f, c, g, pair = _isolated_then_gone(monkeypatch)
    f.write_denied = True
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _webs(g) == pair and "taken_off" not in out, out
    said = out.get("left") or []
    assert len(said) == 2 and all("Azure refused the delete" in x and "AuthorizationFailed" in x for x in said), said


def test_the_second_name_is_taken_off_too(monkeypatch):
    """The second base (I4A: `-b` before the mark, when the first names' priorities were taken): its
    rules prove web-nic just the same — taken off."""
    f, c, g, pair = _isolated_then_gone(monkeypatch)
    for n in list(pair):
        r = g["rules"].pop(n)
        b = n.replace(f"-{MARK}", f"-b-{MARK}")
        g["rules"][b] = {**r, "name": b}
    out = c.release_isolation(WEB)
    assert out["status"] == "released" and "left" not in out, out
    assert _webs(g) == {}, sorted(_ours(g))
    assert len(out["taken_off"]) == 2 and all("-b-" in x for x in out["taken_off"]), out


def test_a_mark_of_another_nic_is_never_taken_off(monkeypatch):
    """A rule named like web's, its mark another NIC's (web-nic in rg-b, which no VM holds now): no
    proof it is web's — never touched, never said."""
    f, c, g, pair = _isolated_then_gone(monkeypatch)
    other = hashlib.sha256(nic_id("rg-b", "web-nic").lower().encode()).hexdigest()[:32]
    name = f"glorfindel-iso-web-web-nic-{other}"
    g["rules"][name] = _rule_record(_rule(name, 300, dict(access="Deny", direction="Inbound", source_address_prefix="*",
                                                          destination_address_prefix="10.0.0.9",
                                                          destination_port_range="*")))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert name in g["rules"], "a rule another NIC's mark proves was taken off"
    assert all(name not in x for x in (out.get("taken_off") or []) + (out.get("left") or [])), out
    assert _webs(g) == {}, sorted(_ours(g))


def test_a_state_still_held_is_left_to_the_known_path(monkeypatch):
    """With web's state kept, its NIC is known (I7S): the known path takes the pair off, and this one
    adds nothing — no rule said twice."""
    f, c, g = _shared(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    for n in f.vms.pop(key(WEB))["nics"]:
        f.nics.pop(key(n))
    out = c.release_isolation(WEB)
    assert out["status"] == "released" and _ours(g) == {}, out
    assert "taken_off" not in out and "left" not in out, out
    assert _load_isolation_state(WEB) is None


def test_a_state_that_cannot_be_read_keeps_them_said(monkeypatch):
    """A state of web's that cannot be read may name the NIC (I7S): the release keeps it, never
    `released`, and takes nothing off on a guess — each rule said under `left`, to repair first."""
    from glorfindel.response.state import _ISOLATION_STATE_DIR

    f, c, g = _shared(monkeypatch)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    pair = _webs(g)
    for n in f.vms.pop(key(WEB))["nics"]:
        f.nics.pop(key(n))
    files = list(_ISOLATION_STATE_DIR.glob("*.json"))
    assert files
    for p in files:
        p.write_text("{not json")
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert _webs(g) == pair and "taken_off" not in out, out
    said = out.get("left") or []
    assert len(said) == 2 and all("cannot be read" in x for x in said), said
    assert all(p.read_text() == "{not json" for p in files)
