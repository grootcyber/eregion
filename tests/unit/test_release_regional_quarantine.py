"""INV18 (#2123, #2118): the release reads our quarantine NSG of the region, whatever its state says.

Case 3 of N1220b: a NIC taken out of our quarantine by a redeploy (or by hand), its NSG back, while a pair of its
isolation stays on our quarantine NSG — written there while that NSG had lost our tag and was read as the NSG the
NIC carried (I3R), and no state names it any more: lost, or written over by a re-isolation that never saw the NIC
in quarantine. The release swept only the NSGs that govern the NIC and said `released`, the pair left (the night's
base of 20/12, `test_invariant_regressions.py`, INV18). Now, for each NIC whose quarantine no state names, the
release also reads our quarantine NSG of its region — in our group (the configured one, else the VM's), by its
name, and only when its tag says it is ours (Q6) — and looks there for that NIC's rules, as on the quarantine NSG
it leaves (I3R): a pair its hash proves, taken off; an older name nothing proves, left and said with the command
(`release_partial`). Never an NSG a block entry names (RSM3), never one not ours. Cost: one read of an NSG per
region, for a release that does not know a NIC's quarantine.

On the in-memory Azure (fake_azure.py): no Azure call. Oracles from the fake's world (the rules on each NSG, the
NSG each NIC carries) and from what the release returns, never from a mark of the code.
"""
from __future__ import annotations

import pytest

from glorfindel.actions import AzureConnector, _clear_isolation_state, _load_isolation_state

from .fake_azure import FakeAzure, key, nic_id, vm_id
from .test_invariants import _rule

WEB = vm_id("rg-app1", "web")
NIC = nic_id("rg-app1", "web-nic")
_TAG = {"managed-by": "glorfindel"}


def _record(name, access, direction, src, dst, priority: int = 100) -> dict:
    from .fake_azure import _rule_record
    return _rule_record(_rule(name, priority, dict(access=access, direction=direction, source_address_prefix=src,
                                               destination_address_prefix=dst, destination_port_range="*")))


def _connector(f: FakeAzure, q_rg: str = "") -> AzureConnector:
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c._quarantine_settings = lambda: (True, q_rg)
    return c


def _world(monkeypatch, q_rg: str = "rg-app1", tags=_TAG):
    """`web` on its own NSG, nsg-web, back from a redeploy, its state lost; our quarantine NSG of westeurope in
    `q_rg` (`tags`: ours, or not) holding web-nic's pair under its hash — written while that NSG was the one the
    NIC carried, untagged (I3R). Returns the world, the connector, nsg-web, the quarantine NSG, the pair's base."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    q = f.add_nsg(q_rg, "nsg-glorfindel-quarantine-westeurope", tags=tags)
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f, q_rg if q_rg != "rg-app1" else "")
    base = c._placement_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[0]
    f._put_rule(f.nsgs[key(q)], _record(base, "Deny", "Inbound", "*", "10.0.0.4"))
    f._put_rule(f.nsgs[key(q)], _record(f"{base}-out", "Deny", "Outbound", "10.0.0.4", "*"))
    _clear_isolation_state(WEB)
    return f, c, own, q, base


def _iso_on(f, nsg: str) -> list[str]:
    return sorted(n for n in f.nsgs[key(nsg)]["rules"] if n.startswith("glorfindel-iso"))


def _deletes_on(f, nsg: str) -> list:
    return [e for e in f.journal if e.get("op") == "rule.delete" and e.get("nsg") == key(nsg)]


def test_a_pair_its_hash_proves_is_taken_off_by_the_stateless_release(monkeypatch):
    """The case of the night's base: nothing names web-nic's quarantine — `released` was said, the pair left."""
    f, c, own, q, _ = _world(monkeypatch)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    assert _load_isolation_state(WEB) is None


def test_the_configured_quarantine_group_is_the_one_read(monkeypatch):
    """Our quarantine NSGs made in the configured group (`quarantine_rg`): read there, not in the VM's."""
    f, c, own, q, _ = _world(monkeypatch, q_rg="rg-sec")
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []


def test_an_older_name_nothing_proves_is_left_and_said_with_the_command(monkeypatch):
    """An older version's name (before the NIC's hash: shared by the NICs whose hash met), aimed at web-nic's
    address, that no state records: never taken on its name, said with the command — `release_partial`."""
    f, c, own, q, base = _world(monkeypatch)
    for name in (base, f"{base}-out"):
        f.nsgs[key(q)]["rules"].pop(name)
    older = c._older_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[0]
    f._put_rule(f.nsgs[key(q)], _record(older, "Deny", "Inbound", "*", "10.0.0.4"))
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert _iso_on(f, q) == [older]
    said = [s for s in out["failed"] if older in s]
    assert said and all(f"az network nsg rule delete -g rg-app1 --nsg-name nsg-glorfindel-quarantine-westeurope "
                        f"-n {older}" in s for s in said), out


@pytest.mark.parametrize("tags", [{}, {"managed-by": "someone-else"}])
def test_a_quarantine_nsg_not_ours_is_never_touched(monkeypatch, tags):
    """The NSG of our name without our tag (Q6): not ours — never swept, its rules as they are. What it may hold
    stays unknown (N1220a's limit: an untagged NSG is never read as ours). RET1 (#2132): said — the release passed
    it by in silence; now one line, in the words of `quarantine_unowned` (QUN1), at each release it concerns, as a
    note (`older_left`), the verdict `released` kept (the review r1, 1: in `failed`, every release of every VM of the
    region turned `release_partial`, its probation never confirmed, its state kept). The NSG still untouched. Our tag
    back (the operator), a release takes the pair off. Red under M3382 (passed by in silence) and M3037 (a failure:
    `release_partial`)."""
    from glorfindel.providers.azure.quarantine import QUARANTINE_UNOWNED, QUARANTINE_UNOWNED_NOTE
    f, c, own, q, base = _world(monkeypatch, tags=tags)
    out = c.release_isolation(WEB)
    assert out["status"] == "released" and "failed" not in out, out
    said = [s for s in out.get("older_left", []) if "nsg-glorfindel-quarantine-westeurope" in s]
    assert len(said) == 1 and QUARANTINE_UNOWNED in said[0] and "never read" in said[0], out
    assert "not looked for" in said[0] and "release not verified" not in said[0], out
    assert QUARANTINE_UNOWNED in QUARANTINE_UNOWNED_NOTE      # the same words as the check's (N1220a, QUN1)
    assert _iso_on(f, q) == sorted([base, f"{base}-out"])
    assert _deletes_on(f, q) == [] and not [e for e in f.journal if e.get("nsg") == key(q)]
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    assert _load_isolation_state(WEB) is None
    out = c.release_isolation(WEB)                           # said again at the next release, never once only
    assert out["status"] == "released" and len(out.get("older_left", [])) == 1, out
    f.nsgs[key(q)]["tags"] = dict(_TAG)
    out = c.release_isolation(WEB)
    assert out["status"] == "released" and "older_left" not in out, out
    assert _iso_on(f, q) == []


def test_the_lift_on_recovery_complete_beside_a_quarantine_nsg_not_ours_ends_its_probation(monkeypatch):
    """The review r1, 1 (RET1): the loop restore → autonomous lift, in the world of Q6 — web isolated by rules on its
    own NSG (the region's quarantine NSG not ours, refused), restored; the watch's verdict `probation` noted. The lift
    on `recovery_complete` says `released` and the Q6 note (`older_left`): its probation turns `active` and ends at its
    clock, as before RET1 — in `failed`, the lift said `release_partial`, its probation stayed `pending`, never ended
    (`probation.due` reads `active` only), its state kept. Red under M3037."""
    import time
    from datetime import datetime, timedelta, timezone
    from unittest.mock import MagicMock
    from glorfindel import escalations, probation, recovery_watch, release_precondition
    from glorfindel.agent import execute_action
    from glorfindel.providers.azure.quarantine import QUARANTINE_UNOWNED
    from glorfindel.signal_origin import vouch
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)
    monkeypatch.setattr(release_precondition, "door_again", lambda *a: "")   # the door: its own tests
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    q = f.add_nsg("rg-app1", "nsg-glorfindel-quarantine-westeurope", tags={"owner": "someone"})
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert key(f.nics[key(NIC)]["nsg"]) == key(own) and _iso_on(f, own)       # by rules: Q6 refused the quarantine
    iso_at = _load_isolation_state(WEB)["isolated_at"]
    start = datetime.fromisoformat(iso_at) + timedelta(minutes=5)
    sig = vouch({"signal_id": "w-q6", "event": "recovery_complete", "resource_id": WEB,
                 "raw_signal": {"run_command_neutralized": True}})
    verdict = {"kind": "probation", "case": 8, "reason": "r", "resource_id": WEB, "disks": [],
               "incident": {"isolated_at": iso_at, "job": "j", "job_start": start.isoformat(),
                            "job_end": (start + timedelta(minutes=30)).isoformat()}}
    recovery_watch._note(WEB, "j", time.time(), {WEB.lower()}, signal_id="w-q6", verdict=verdict)
    out = execute_action({"signal": sig, "action": "release_isolation"}, connector=c, incidents=MagicMock())
    outcome = out["outcome"]
    assert outcome["status"] == "released" and "failed" not in outcome, outcome
    [note] = outcome["older_left"]
    assert QUARANTINE_UNOWNED in note and "nsg-glorfindel-quarantine-westeurope" in note, outcome
    assert _iso_on(f, own) == [] and _iso_on(f, q) == [] and _load_isolation_state(WEB) is None
    st = probation.load(WEB)
    assert st["status"] == "active", st
    later = datetime.now(timezone.utc) + timedelta(days=30)
    assert [s["resource_id"] for s in probation.due(later)] == [WEB]
    assert probation.end(c, WEB, now=later)["status"] == "ended"
    assert probation.load(WEB) is None


def test_an_nsg_of_our_name_in_another_group_is_never_read(monkeypatch):
    """Tagged like ours, but outside the group our quarantine NSGs are made in (anyone can name and tag an NSG
    in a group of theirs, SEC-H): never read, never touched."""
    f, c, own, q, base = _world(monkeypatch, q_rg="rg-sec")
    decoy = f.add_nsg("rg-app1", "nsg-glorfindel-quarantine-westeurope", tags=_TAG)
    f._put_rule(f.nsgs[key(decoy)], _record(base, "Deny", "Inbound", "*", "10.0.0.4"))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, decoy) == [base] and _deletes_on(f, decoy) == []
    assert _iso_on(f, q) == []


def test_a_regional_quarantine_that_cannot_be_read_is_said_never_released(monkeypatch):
    """A read that fails (403, 429) is not « nothing there »: said, `release_partial`; read again, the retry takes
    the pair off and says `released`."""
    f, c, own, q, _ = _world(monkeypatch)
    real = f.network.network_security_groups.get

    def refused(rg, name):
        if name.lower() == "nsg-glorfindel-quarantine-westeurope":
            raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
        return real(rg, name)
    monkeypatch.setattr(f.network.network_security_groups, "get", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert [s for s in out["failed"] if "nsg-glorfindel-quarantine-westeurope" in s and "unreadable" in s
            and "release not verified" in s], out
    assert len(_iso_on(f, q)) == 2
    monkeypatch.setattr(f.network.network_security_groups, "get", real)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []


def test_a_release_with_its_state_reads_no_more(monkeypatch):
    """A release whose state names web-nic's quarantine (the common case): unchanged — its NIC put back, the
    pair gone, and our quarantine NSG never read a second time for it."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    q = f.nics[key(NIC)]["nsg"]
    assert "quarantine" in q
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a) or ours(*a))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    assert reads == []
    assert _load_isolation_state(WEB) is None


def test_a_nic_still_in_our_quarantine_keeps_its_rules_there(monkeypatch):
    """Its undo failed: the NIC still carries our quarantine NSG — its rules there may be all that cuts it off.
    Never read for it, never taken off; the release says what failed. Red under M3738 (read for it: the search
    then passes it by, as it passes by any NSG the NIC carries — its cost only)."""
    f, c, own, q, base = _world(monkeypatch)
    f.nics[key(NIC)]["nsg"] = q                       # back in our quarantine, its state lost
    monkeypatch.setattr(c, "_unquarantine", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("429")))
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert _iso_on(f, q) == sorted([base, f"{base}-out"])
    assert reads == [], f"our quarantine read by region for a NIC that carries it: {reads}"


def test_an_unreadable_config_is_said_never_released(monkeypatch):
    """The config unreadable (ConfigError): the configured quarantine group unknown. The VM's group is still read,
    but the release says it is not verified — never `released` on a read that fails (the maintainer's decision of
    20/12): the pair on the configured group's quarantine NSG stays, said. The config readable again, the retry
    takes it off. Red under M3266 (the line taken out: `released`, the pair left on rg-sec)."""
    from glorfindel.config import ConfigError
    f, c, own, q, base = _world(monkeypatch, q_rg="rg-sec")

    def unreadable():
        raise ConfigError("glorfindel-config.yaml: isolation.quarantine_rg: not a string")
    c._quarantine_settings = unreadable
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    said = [s for s in out["failed"] if "configuration unreadable" in s]
    assert len(said) == 1 and "quarantine group unknown" in said[0] and "release not verified" in said[0], out
    assert _iso_on(f, q) == sorted([base, f"{base}-out"])
    c._quarantine_settings = lambda: (True, "rg-sec")
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []


def test_two_nics_of_one_region_read_our_quarantine_once(monkeypatch):
    """One read per region, shared by the VM's NICs: two NICs of westeurope, neither's quarantine known — our
    quarantine NSG of westeurope read once, and the pairs of both taken off. Red under M3267 (read again for each
    NIC)."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    own2 = f.add_nsg("rg-app1", "nsg-web2")
    q = f.add_nsg("rg-app1", "nsg-glorfindel-quarantine-westeurope", tags=_TAG)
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
    _clear_isolation_state(WEB)
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []
    assert reads == [("rg-app1", "nsg-glorfindel-quarantine-westeurope")], reads


# SUI1 (#2125, after the review of INV18): the listing cache of the NSGs' rules keyed in lowercase, as Azure names —
# an NSG named in two casings (a state, an entry, Azure's answer) was read twice: one read more, nothing wrong.

def test_an_nsg_named_in_two_casings_is_listed_once():
    """`_list_rules`: the same NSG under two casings, one read. Red under M3648 (the key as written)."""
    from unittest.mock import MagicMock
    c = AzureConnector()
    c._network = MagicMock()
    c._network.security_rules.list.return_value = [_rule("r", 100, {})]
    cache: dict = {}
    first = c._list_rules(cache, "RG-App1", "NSG-Web")
    assert c._list_rules(cache, "rg-app1", "nsg-web") is first
    assert c._network.security_rules.list.call_count == 1


def test_the_rules_a_check_read_are_found_under_another_casing():
    """`_rules_read` (`rules_seen`, L1G) looks in that cache under its key: an entry naming its NSG in another casing
    than the listing still sees the rule it read — never « nothing read » because of a case. Red under M3699 (the
    entry's casing looked up)."""
    from unittest.mock import MagicMock
    c = AzureConnector()
    c._network = MagicMock()
    c._network.security_rules.list.return_value = [_rule("glorfindel-block-x", 100, dict(
        access="Deny", direction="Inbound", source_address_prefix="192.0.2.7", destination_address_prefix="*",
        destination_port_range="*"))]
    cache: dict = {}
    c._list_rules(cache, "rg-net", "nsg-subnet")
    entry = {"placements": [{"nsg_rg": "RG-Net", "nsg_name": "NSG-Subnet", "rule": "glorfindel-block-x"}]}
    seen = AzureConnector._rules_read(cache, entry)["rules_seen"]
    assert seen["rg-net/nsg-subnet/glorfindel-block-x"] is not None, seen
    assert seen["rg-net/nsg-subnet/glorfindel-block-x-out"] is None, seen
