"""INV18 (#2123, #2118): the release reads our quarantine NSG of the region, whatever its state says.

Case 3 of N1220b: a NIC taken out of our quarantine by a redeploy (or by hand), its NSG back, while a pair of its
isolation stays on our quarantine NSG — written there while that NSG had lost our tag and was read as the NSG the
NIC carried (I3R), and no state names it any more: lost, or written over by a re-isolation that never saw the NIC
in quarantine. The release swept only the NSGs that govern the NIC and said `released`, the pair left (the night's
base of 20/12, `test_invariant_regressions.py`, INV18). Now, for each NIC whose quarantine no state names, the
release also reads our quarantine NSG of its region — in our group (the configured one, else the VM's), by its
name, and only when its tag says it is ours (Q6) — and looks there for that NIC's rules, as on the quarantine NSG
it leaves (I3R): a pair its hash proves, taken off; an older name nothing proves, left and said with the command
(`release_partial`). Where to look comes from the NIC's region and our tag, never from a block entry (RSM3);
never an NSG not ours. Cost: one read of an NSG per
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
    """Our quarantine NSGs made in the configured group (`quarantine_rg`): read there by name, not in the VM's —
    since QSB1 every group's are found in the subscription's listing too, so the read by name is what tells the
    configured group (its Q6 note is said there alone)."""
    f, c, own, q, _ = _world(monkeypatch, q_rg="rg-sec")
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []
    assert reads == [("rg-sec", "nsg-glorfindel-quarantine-westeurope")], reads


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


def test_an_nsg_of_our_name_with_our_tag_in_another_group_is_searched_too(monkeypatch):
    """Tagged like ours, outside the group our quarantine NSGs are made in: INV18 never read it; since QSB1 (the
    maintainer's decision of 21/12, « search the whole subscription ») it is searched as the configured group's —
    only for the rules web-nic's hash proves its own (the review r1 of QSB1, 2: any other name there is said, never
    written), in a release without state (a decoy chooses nothing: no original is followed from it,
    `_bare_nic_original` keeps SEC-H)."""
    f, c, own, q, base = _world(monkeypatch, q_rg="rg-sec")
    other = f.add_nsg("rg-app1", "nsg-glorfindel-quarantine-westeurope", tags=_TAG)
    f._put_rule(f.nsgs[key(other)], _record(base, "Deny", "Inbound", "*", "10.0.0.4"))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, other) == [] and _iso_on(f, q) == []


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
    20/12). Since QSB1 the subscription's listing finds the pair on the configured group's quarantine NSG and takes
    it off; the line stays, the verdict `release_partial` (the configured group never read by name). The config
    readable again, the retry says `released`. Red under M3266 (the line taken out: `released`)."""
    from glorfindel.config import ConfigError
    f, c, own, q, base = _world(monkeypatch, q_rg="rg-sec")

    def unreadable():
        raise ConfigError("glorfindel-config.yaml: isolation.quarantine_rg: not a string")
    c._quarantine_settings = unreadable
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    said = [s for s in out["failed"] if "configuration unreadable" in s]
    assert len(said) == 1 and "quarantine group unknown" in said[0] and "release not verified" in said[0], out
    assert _iso_on(f, q) == []                      # found in the subscription's listing (QSB1)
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


# QSB1 (#2138, the maintainer's decision of 21/12, « search the whole subscription »): the group read by name is the
# one configured at the release. `quarantine_rg` changed during the isolation, the NIC taken out of the older
# quarantine by hand (its NSG back), the state lost: the pair stayed on our quarantine NSG of the older group behind a
# `released`. Now, for a NIC whose quarantine nothing names, the subscription's NSGs are listed too, once per release,
# and each NSG of that name with our tag, in any group, searched as the configured group's.

_QNAME = "nsg-glorfindel-quarantine-westeurope"


def _moved(monkeypatch, new_group: str = "absent"):
    """`_world` in rg-old, then `quarantine_rg` moved to rg-new: none of our quarantine NSG there (`absent`), or ours
    without the pair (`ours`: another VM isolated there since)."""
    f, c, own, q, base = _world(monkeypatch, q_rg="rg-old")
    if new_group == "ours":
        f.add_nsg("rg-new", _QNAME, tags=_TAG)
    c._quarantine_settings = lambda: (True, "rg-new")
    return f, c, own, q, base


def _count_listings(monkeypatch, f) -> list:
    calls: list = []
    real = f.network.network_security_groups.list_all
    monkeypatch.setattr(f.network.network_security_groups, "list_all", lambda: calls.append(1) or real())
    return calls


@pytest.mark.parametrize("new_group", ["absent", "ours"])
def test_the_group_moved_the_pair_on_the_older_quarantine_goes_with_the_release(monkeypatch, new_group):
    """The case of the limit SUI2 wrote: the pair on our quarantine NSG of rg-old, rg-new configured now, the state
    lost — taken off, `released` true, the NIC on its NSG. Red under M3787 (the listing never searched: `released`,
    the pair left on rg-old)."""
    f, c, own, q, _ = _moved(monkeypatch, new_group)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    assert _load_isolation_state(WEB) is None


def test_the_group_moved_an_older_name_nothing_proves_is_left_and_said_with_the_command(monkeypatch):
    """The same, the rule under an older version's name that no state records: never taken on its name, said with
    the command naming rg-old — `release_partial`. rg-old kept for the retry in `nsgs_left`, never in
    `quarantines_left`: a state naming the NIC's quarantine would read the subscription's listing no more (the
    review r1 of QSB1, 1) — the retry, still without placements, lists again and says it again."""
    f, c, own, q, base = _moved(monkeypatch)
    for name in (base, f"{base}-out"):
        f.nsgs[key(q)]["rules"].pop(name)
    older = c._older_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[0]
    f._put_rule(f.nsgs[key(q)], _record(older, "Deny", "Inbound", "*", "10.0.0.4"))
    for _ in range(2):                                     # the release, then its retry
        out = c.release_isolation(WEB)
        assert out["status"] == "release_partial", out
        assert _iso_on(f, q) == [older]
        said = [s for s in out["failed"] if older in s]
        assert said and all(f"az network nsg rule delete -g rg-old --nsg-name {_QNAME} -n {older}" in s
                            for s in said), out
        state = _load_isolation_state(WEB)
        assert "quarantines_left" not in state, state
        assert [[x.lower() for x in e] for e in state["nsgs_left"][NIC]] == [["rg-old", _QNAME]], state


def test_two_quarantines_of_ours_left_unproven_are_both_kept_for_the_retry(monkeypatch):
    """INV18's case the review r1 of QSB1 found (`keep.setdefault` passed the second by in silence): the NIC still in
    our quarantine of rg-old, its state lost, rg-new configured — an older name nothing proves on both quarantine
    NSGs: both said, and both kept — rg-old, the NSG the NIC left, in `quarantines_left`, rg-new in `nsgs_left`.
    `quarantine_rg` moved again before the retry (rg-third): the retry, its state naming rg-old, lists nothing and
    reads rg-third by name — rg-new is found by `nsgs_left` alone, and said again. Red under M4023 (the second not
    kept: the retry says rg-old alone, rg-new unsaid behind it)."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f, "rg-old")
    assert c.isolate_vm(WEB)["status"] == "isolated"
    q = f.nics[key(NIC)]["nsg"]
    assert "rg-old" in q.lower()
    new = f.add_nsg("rg-new", _QNAME, tags=_TAG)
    older = c._older_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[0]
    for nsg in (q, new):
        f._put_rule(f.nsgs[key(nsg)], _record(older, "Deny", "Inbound", "*", "10.0.0.4", 300))
    _clear_isolation_state(WEB)
    c._quarantine_settings = lambda: (True, "rg-new")
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    state = _load_isolation_state(WEB)
    assert [x.lower() for x in state["quarantines_left"][NIC]] == ["rg-old", _QNAME], state
    assert [[x.lower() for x in e] for e in state["nsgs_left"][NIC]] == [["rg-new", _QNAME]], state
    c._quarantine_settings = lambda: (True, "rg-third")
    calls = _count_listings(monkeypatch, f)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    for g in ("rg-old", "rg-new"):
        assert [s for s in out["failed"] if f"-g {g} --nsg-name {_QNAME} -n {older}" in s], (g, out)
    assert _iso_on(f, q) == [older] and _iso_on(f, new) == [older]
    assert calls == [], calls


def test_an_nsg_of_our_name_without_our_tag_in_another_group_is_neither_read_nor_written(monkeypatch):
    """Q6 in the listing: an NSG of our name in rg-other, without our tag, holding what web-nic's hash names — never
    read beyond its name and tags (no read by name, no listing of its rules), never written, and not said either
    (RET1's note is the configured group's: said for every homonym of the subscription, a note at every release
    that concerns no NSG of ours). Red under M3788 (read whatever its tag: its pair taken off)."""
    f, c, own, q, base = _moved(monkeypatch)
    f.nsgs[key(q)]["tags"] = {}                          # not ours either: nothing of ours anywhere
    stranger = f.add_nsg("rg-other", _QNAME, tags={"owner": "someone"})
    f._put_rule(f.nsgs[key(stranger)], _record(base, "Deny", "Inbound", "*", "10.0.0.4"))
    gets: list = []
    real_get = f.network.network_security_groups.get
    monkeypatch.setattr(f.network.network_security_groups, "get", lambda rg, n: gets.append(rg.lower()) or
                        real_get(rg, n))
    lists: list = []
    real_list = f.network.security_rules.list
    monkeypatch.setattr(f.network.security_rules, "list", lambda rg, n: lists.append(rg.lower()) or real_list(rg, n))
    out = c.release_isolation(WEB)
    assert out["status"] == "released" and "older_left" not in out, out
    assert _iso_on(f, stranger) == [base] and _iso_on(f, q) == sorted([base, f"{base}-out"])
    assert not [e for e in f.journal if e.get("nsg") in (key(stranger), key(q))]
    assert "rg-other" not in gets and "rg-other" not in lists, (gets, lists)


def test_the_listing_is_read_once_for_several_nics_and_regions(monkeypatch):
    """Two NICs, of westeurope and northeurope, neither's quarantine known, the group moved: one listing of the
    subscription's NSGs for the release, both pairs taken off from rg-old. The cost: one read by name per region
    (the configured group) and one listing per release. Red under M4022 (listed again for each region)."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    nics, qs = [], []
    for i, region in enumerate(("westeurope", "northeurope")):
        own = f.add_nsg("rg-app1", f"nsg-web{i}", location=region)
        qs.append(f.add_nsg("rg-old", f"nsg-glorfindel-quarantine-{region}", location=region, tags=_TAG))
        nics.append({"rg": "rg-app1", "name": f"web-nic{i}", "ips": [f"10.0.0.{4 + i}"], "subnet": subnet,
                     "nsg": own, "location": region})
    f.add_vm("rg-app1", "web", nics)
    c = _connector(f, "rg-new")
    for i, q in enumerate(qs):
        base = c._placement_rule_bases("glorfindel-iso", "web", f"web-nic{i}", nic_id("rg-app1", f"web-nic{i}"))[0]
        f._put_rule(f.nsgs[key(q)], _record(base, "Deny", "Inbound", "*", f"10.0.0.{4 + i}"))
        f._put_rule(f.nsgs[key(q)], _record(f"{base}-out", "Deny", "Outbound", f"10.0.0.{4 + i}", "*"))
    _clear_isolation_state(WEB)
    calls = _count_listings(monkeypatch, f)
    reads: list = []
    ours = c._our_quarantine
    monkeypatch.setattr(c, "_our_quarantine", lambda *a: reads.append(a[:2]) or ours(*a))
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert [_iso_on(f, q) for q in qs] == [[], []]
    assert len(calls) == 1, calls
    assert sorted(reads) == [("rg-new", "nsg-glorfindel-quarantine-northeurope"), ("rg-new", _QNAME)], reads


# The forms of a release by its state (the review r1 of QSB1, 1): by our quarantine, or by rules — the config's
# `isolation.quarantine_nsg: false`, `GLORFINDEL_QUARANTINE_NSG=0`, or the fallback by rules when an NSG of our
# quarantine's name is not ours (Q6). The listings of the base (53c35f945): none by quarantine; one by rules, the
# turned guard's (`_held_by_turned`) when the placement is undone.
_FORMS = {"quarantine": 0, "config": 1, "env": 1, "fallback": 1}


def _isolated_by(monkeypatch, form: str):
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    if form == "fallback":
        f.add_nsg("rg-app1", _QNAME, tags={"owner": "someone"})
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f)
    if form == "config":
        c._quarantine_settings = lambda: (False, "")
    elif form == "env":
        del c._quarantine_settings                       # the real one, reading the environment
        monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert ("quarantine" in f.nics[key(NIC)]["nsg"]) == (form == "quarantine"), form
    if form == "quarantine":
        c._quarantine_settings = lambda: (True, "rg-new")   # the group moved since: read by name, as INV18
    return f, c, own


@pytest.mark.parametrize("form", sorted(_FORMS))
def test_a_release_by_its_state_lists_nothing_more(monkeypatch, form):
    """A release whose state names how the VM was isolated — by our quarantine, or by rules: never the subscription's
    listing more than on the base, whatever its form (the review r1 of QSB1, 1: a state by rules names no quarantine,
    and was listed). Red under M4024 (listed for every NIC, the state's quarantine one too)."""
    f, c, own = _isolated_by(monkeypatch, form)
    calls = _count_listings(monkeypatch, f)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    assert not [n for n in f.nsgs[key(own)]["rules"] if n.startswith("glorfindel-iso")]
    assert len(calls) == _FORMS[form], (form, calls)


@pytest.mark.parametrize("form", sorted(_FORMS))
def test_a_release_by_its_state_says_released_when_the_listing_is_refused(monkeypatch, form):
    """The same, the subscription's listing refused (403, 429): `released` as on the base — a release by its state
    never searches the other groups, a listing it does not make proves nothing of it. Red under M4398 (the listing
    read whatever the state: a state by rules, refused, said `release_partial`)."""
    f, c, own = _isolated_by(monkeypatch, form)

    def refused():
        raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
    monkeypatch.setattr(f.network.network_security_groups, "list_all", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)
    assert not [s for s in out.get("failed", []) if "subscription's NSGs unreadable" in s], out


def test_an_older_name_without_hash_outside_the_configured_group_is_never_taken(monkeypatch):
    """The review r1 of QSB1, 2: another host's Glorfindel isolated a VM named `web` too, its NIC `web-nic` at the same
    address (another network), on its own quarantine NSG of westeurope in rg-other, tagged ours, under the name before
    the NIC's hash (`glorfindel-iso-web-web-nic`). Our `web`, its state lost: the listing finds rg-other — a name
    without web-nic's hash proves nothing there (D80 takes the hash alone). Never written, said with the command,
    `release_partial`; the retry says it again, the listing refused too. Red under M4397 (taken on its name and
    address: the other host's pair gone, `released`)."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    other = f.add_nsg("rg-other", _QNAME, tags=_TAG)
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f)
    legacy = c._legacy_rule_base("glorfindel-iso", "web", "web-nic", NIC)
    f._put_rule(f.nsgs[key(other)], _record(legacy, "Deny", "Inbound", "*", "10.0.0.4"))
    f._put_rule(f.nsgs[key(other)], _record(f"{legacy}-out", "Deny", "Outbound", "10.0.0.4", "*"))
    _clear_isolation_state(WEB)
    real = f.network.network_security_groups.list_all
    for refused in (False, False, True):                   # the release, its retry, a retry under a refused listing
        if refused:
            monkeypatch.setattr(f.network.network_security_groups, "list_all",
                                lambda: (_ for _ in ()).throw(RuntimeError("(AuthorizationFailed) no")))
        out = c.release_isolation(WEB)
        assert out["status"] == "release_partial", out
        assert _iso_on(f, other) == sorted([legacy, f"{legacy}-out"])
        assert not _deletes_on(f, other)
        if not refused:
            for name in (legacy, f"{legacy}-out"):
                assert [s for s in out["failed"] if f"az network nsg rule delete -g rg-other --nsg-name {_QNAME} "
                        f"-n {name}" in s], (name, out)
    monkeypatch.setattr(f.network.network_security_groups, "list_all", real)


def test_the_listing_is_the_turned_guards_too(monkeypatch):
    """The review r1 of QSB1, 3: the group moved, the pair on rg-old under web-nic's hash but aimed at an address no
    longer its own (the NIC's address changed since) — taking it off by its name asks the turned guard
    (`_held_by_turned`), which reads the listing `_subscription_quarantines` made: one listing for the release.
    Red under M4399 (the guard not set over it: listed a second time)."""
    f, c, own, q, base = _moved(monkeypatch)
    for name, rec in ((base, ("Inbound", "*", "10.0.0.9")), (f"{base}-out", ("Outbound", "10.0.0.9", "*"))):
        f._put_rule(f.nsgs[key(q)], _record(name, "Deny", *rec))
    calls = _count_listings(monkeypatch, f)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []
    assert len(calls) == 1, calls


@pytest.mark.parametrize("pair_in", ["rg-new", "rg-old"])
def test_a_listing_that_fails_is_said_never_released(monkeypatch, pair_in):
    """The listing refused (403, 429): the search outside the configured group never made — said, `release_partial`,
    even when the configured group held the pair (taken off: it proves nothing of the other groups); the retry, the
    listing readable, says `released`. Red under M3789 (the failure passed in silence: `released`)."""
    f, c, own, q, base = _world(monkeypatch, q_rg=pair_in)
    c._quarantine_settings = lambda: (True, "rg-new")
    real = f.network.network_security_groups.list_all

    def refused():
        raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
    monkeypatch.setattr(f.network.network_security_groups, "list_all", refused)
    out = c.release_isolation(WEB)
    assert out["status"] == "release_partial", out
    said = [s for s in out["failed"] if "subscription's NSGs unreadable" in s]
    assert len(said) == 1 and _QNAME in said[0] and "release not verified" in said[0], out
    assert len(_iso_on(f, q)) == (0 if pair_in == "rg-new" else 2)
    monkeypatch.setattr(f.network.network_security_groups, "list_all", real)
    out = c.release_isolation(WEB)
    assert out["status"] == "released", out
    assert _iso_on(f, q) == []


# The review r2 of QSB1, 1 and 2: an NSG the listing found keeps its provenance in the partial state (`nsgs_listed`,
# beside `nsgs_left`) — every later reader judges a rule there by the NIC's hash alone: the retry, even once the
# release has taken the NIC out of our quarantine itself (its quarantine named then, the listing read no more), and
# `reset --from-azure`. A name without the hash: said with its command, never written, by any reader.


def _other_host(monkeypatch, q_rg: str = ""):
    """rg-other's quarantine NSG of westeurope, tagged ours, holding the pair of another host's `web`/`web-nic` at
    10.0.0.4 under the name before the hash (`glorfindel-iso-web-web-nic`); our `web` on nsg-web, at 10.0.0.4 too.
    Returns the world, the connector (configured group `q_rg`), nsg-web, rg-other's NSG and the older name."""
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAzure()
    own = f.add_nsg("rg-app1", "nsg-web")
    other = f.add_nsg("rg-other", _QNAME, tags=_TAG)
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": own}])
    c = _connector(f, q_rg)
    legacy = c._legacy_rule_base("glorfindel-iso", "web", "web-nic", NIC)
    f._put_rule(f.nsgs[key(other)], _record(legacy, "Deny", "Inbound", "*", "10.0.0.4"))
    f._put_rule(f.nsgs[key(other)], _record(f"{legacy}-out", "Deny", "Outbound", "10.0.0.4", "*"))
    return f, c, own, other, legacy


def _said_with_command(out_failed: list, legacy: str) -> None:
    for name in (legacy, f"{legacy}-out"):
        assert [s for s in out_failed if f"az network nsg rule delete -g rg-other --nsg-name {_QNAME} -n {name}"
                in s], (name, out_failed)


def _marked(state: dict) -> list:
    return [[x.lower() for x in e] for e in (state.get("nsgs_listed") or {}).get(NIC, [])]


def test_the_retry_after_the_release_took_the_nic_out_of_quarantine_still_judges_the_listing_by_hash(monkeypatch):
    """The review r2, 2: `web` isolated in our quarantine of rg-old, the group moved to rg-new, its state lost. The
    release takes it out of quarantine — a 429 — and lists the subscription: rg-other's older name said, rg-other
    kept, marked. The retry takes the NIC out of quarantine: its quarantine named now, the listing read no more —
    rg-other still the listing's by its mark: nothing written there, the name said again, `release_partial`; and
    `verify_release` never « verified » between the two. Red under M4612 (`Listed` by this pass's knowledge, not by
    the mark: the retry takes the other host's pair on its name and address, `released`)."""
    f, c, own, other, legacy = _other_host(monkeypatch, "rg-old")
    assert c.isolate_vm(WEB)["status"] == "isolated"
    assert "rg-old" in f.nics[key(NIC)]["nsg"].lower()
    c._quarantine_settings = lambda: (True, "rg-new")
    _clear_isolation_state(WEB)
    real, n = c._unquarantine, []

    def flaky(*a, **k):
        n.append(1)
        if len(n) == 1:
            raise RuntimeError("(TooManyRequests) 429")
        return real(*a, **k)
    monkeypatch.setattr(c, "_unquarantine", flaky)
    for attempt in range(2):
        out = c.release_isolation(WEB)
        assert out["status"] == "release_partial", (attempt, out)
        _said_with_command(out["failed"], legacy)
        assert _iso_on(f, other) == sorted([legacy, f"{legacy}-out"]) and not _deletes_on(f, other)
        state = _load_isolation_state(WEB)
        assert _marked(state) == [["rg-other", _QNAME]], state
        assert c.verify_release(WEB)["verified"] is False
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)          # out of quarantine on the retry


def test_a_nic_still_in_quarantine_keeps_the_listings_mark_on_what_its_state_left(monkeypatch):
    """SUI4 (QSB1's review r2, 2, one step further): rg-other marked the listing's by a first partial release (the
    NIC's way out of quarantine refused, a 429). A second partial: the way out refused again, and the listing too —
    rg-other comes only from the state's `nsgs_left`, its `Listed` envelope from the mark, kept for the NIC still in
    quarantine (`_left_nsgs`): the mark written again. The third takes the NIC out (its quarantine named, the
    listing read no more): rg-other still judged by the hash alone — the other host's older name said, never taken.
    Red under M3083 (the envelope dropped when kept: the mark lost by the second, the third free to take the pair)."""
    f, c, own, other, legacy = _other_host(monkeypatch, "rg-old")
    assert c.isolate_vm(WEB)["status"] == "isolated"
    c._quarantine_settings = lambda: (True, "rg-new")
    _clear_isolation_state(WEB)
    real, n = c._unquarantine, []

    def flaky(*a, **k):
        n.append(1)
        if len(n) <= 2:
            raise RuntimeError("(TooManyRequests) 429")
        return real(*a, **k)
    monkeypatch.setattr(c, "_unquarantine", flaky)
    nsgs = f.network.network_security_groups
    listing = nsgs.list_all
    for attempt in range(3):
        monkeypatch.setattr(nsgs, "list_all", (lambda: (_ for _ in ()).throw(RuntimeError("(TooManyRequests) 429")))
                            if attempt == 1 else listing)
        out = c.release_isolation(WEB)
        assert out["status"] == "release_partial", (attempt, out)
        assert _iso_on(f, other) == sorted([legacy, f"{legacy}-out"]) and not _deletes_on(f, other), (attempt, out)
        assert _marked(_load_isolation_state(WEB)) == [["rg-other", _QNAME]], (attempt, _load_isolation_state(WEB))
    _said_with_command(out["failed"], legacy)
    assert key(f.nics[key(NIC)]["nsg"]) == key(own)          # out of quarantine on the third


def test_the_reset_never_takes_a_name_without_hash_on_the_quarantine_the_listing_found(monkeypatch):
    """The review r2, 1: the release without state finds rg-other by the listing, says the older name, keeps
    rg-other (marked); `verify_release` not « verified »; `reset --from-azure` reads rg-other as the release kept it
    and, before, took the pair on its name and address — `swept`, the other host's pair gone. Now said with its
    command, never written, `swept_partial`, the state kept. Red under M4613 (the reset reads the view without its
    mark: the pair taken off)."""
    f, c, own, other, legacy = _other_host(monkeypatch)
    _clear_isolation_state(WEB)
    assert c.release_isolation(WEB)["status"] == "release_partial"
    assert _marked(_load_isolation_state(WEB)) == [["rg-other", _QNAME]]
    assert c.verify_release(WEB)["verified"] is False
    out = c.sweep_vm_rules(WEB)
    assert out["status"] == "swept_partial", out
    _said_with_command(out["failed"], legacy)
    assert _iso_on(f, other) == sorted([legacy, f"{legacy}-out"]) and not _deletes_on(f, other)
    assert _load_isolation_state(WEB) is not None
    assert c.verify_release(WEB)["verified"] is False


@pytest.mark.parametrize("reader", ["retry", "reset"])
def test_a_hashed_pair_on_the_quarantine_the_listing_found_is_taken_off_by_the_retry_and_the_reset(monkeypatch,
                                                                                                   reader):
    """The mark restricts, it does not hide: web-nic's pair under its hash on rg-other, its delete refused once (a
    429) at the release — rg-other kept, marked, beside the other host's older name. The retry, or the reset, takes
    web-nic's pair off (the hash proves it) and leaves the older name, said."""
    f, c, own, other, legacy = _other_host(monkeypatch)
    base = c._placement_rule_bases("glorfindel-iso", "web", "web-nic", NIC)[0]
    f._put_rule(f.nsgs[key(other)], _record(base, "Deny", "Inbound", "*", "10.0.0.4", 200))
    f._put_rule(f.nsgs[key(other)], _record(f"{base}-out", "Deny", "Outbound", "10.0.0.4", "*", 200))
    _clear_isolation_state(WEB)
    real = c._delete_rule
    monkeypatch.setattr(c, "_delete_rule", lambda rg, nsg, name: f"{rg}/{nsg}/{name}: (TooManyRequests) 429"
                        if name.lower() == base.lower() else real(rg, nsg, name))
    assert c.release_isolation(WEB)["status"] == "release_partial"
    assert _marked(_load_isolation_state(WEB)) == [["rg-other", _QNAME]]
    assert base in _iso_on(f, other)
    monkeypatch.setattr(c, "_delete_rule", real)
    out = c.release_isolation(WEB) if reader == "retry" else c.sweep_vm_rules(WEB)
    assert out["status"] in ("release_partial", "swept_partial"), out
    assert _iso_on(f, other) == sorted([legacy, f"{legacy}-out"])
    _said_with_command(out["failed"], legacy)


def _older_state(f, c, other) -> None:
    """A partial state as the base wrote it (before QSB1): rg-other in `nsgs_left`, no `nsgs_listed`, the NIC's
    quarantine named (`quarantines_left`: no listing on the retry)."""
    from glorfindel.response.state import _save_isolation_state
    _save_isolation_state(WEB, {"resource_id": WEB, "isolated_at": "2026-12-20T00:00:00+00:00",
                                "release_failed": ["x"], "quarantines_left": {NIC: ["rg-old", _QNAME]},
                                "nsgs_left": {NIC: [["rg-other", _QNAME]]}})


@pytest.mark.parametrize("reader", ["retry", "reset"])
def test_an_older_state_without_the_mark_reads_as_before(monkeypatch, reader):
    """A state written before the mark: rg-other in `nsgs_left` reads as the base read it — the older name at web's
    address taken on its name and address (the NSG proven by the state that kept it), by the retry and the reset.
    Red under M4614 (every NSG of `nsgs_left` read as the listing's: an older state's proven pair said, left)."""
    f, c, own, other, legacy = _other_host(monkeypatch)
    _older_state(f, c, other)
    out = c.release_isolation(WEB) if reader == "retry" else c.sweep_vm_rules(WEB)
    assert out["status"] in ("released", "swept"), out
    assert _iso_on(f, other) == []


def test_a_mark_of_another_shape_makes_the_state_unreadable(monkeypatch):
    """`nsgs_listed` of another shape than the release writes: dropped in silence, the NSG it marks read as proven —
    the state is unreadable instead, said (ISO18's rule); absent, the state reads as before."""
    from glorfindel.response.state_files import _release_keys_readable
    pair = {NIC: [["rg-other", _QNAME]]}
    assert _release_keys_readable({"nsgs_left": pair}) and _release_keys_readable({"nsgs_left": pair,
                                                                                  "nsgs_listed": pair})
    for bad in ("x", None, [["rg-other", _QNAME]], {NIC: [["rg-other"]]}, {NIC: [["rg-other", ""]]}, {"": pair[NIC]}):
        assert not _release_keys_readable({"nsgs_left": pair, "nsgs_listed": bad}), bad
    from glorfindel.providers.azure.away import listed_marks
    assert listed_marks({}) == {}
    assert listed_marks({NIC: [["rg-app1", "nsg-web"]]}) == {"nsgs_listed": {}}      # an earlier mark dropped
    assert _release_keys_readable({"nsgs_left": pair, "nsgs_listed": {}})
