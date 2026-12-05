"""ISO17 (#1713): two findings of the isolation's registry (docs/design/registre-isolation.md), each red on main.

- R-A13: two VMs behind one subnet's NSG, isolated by rules at the same moment — both read the NSG, both took
  its first free priority, and Azure refused the second deny (`SecurityRuleConflict`: two rules of one direction
  can't share a priority): an isolation failed. Now the NSG's rules are read, the priority chosen and the pair
  written under that NSG's lock (`_nsg_lock`, a thread lock and a flock, taken after the VM's): the second waits,
  then reads what the first wrote. The block by rules takes the same lock.
- R-A14: the actions aimed at a VM read the last segment of their id as the VM's name — a scale set's instance, a
  NIC's, a disk's or an extension's id ending in `web` isolated the VM `web`. Now an id that is not a standalone
  VM's is refused before any read, any write and any lock; a valid one passes, whatever its case, with or without
  its trailing slash.

On the in-memory Azure (tests/unit/fake_azure.py), which refuses two rules at one priority as Azure does (a
HYPOTHESIS on the fake, its bench measurement still to make: the registry's R-A13). No cloud call, no model call.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import pytest
from azure.core.exceptions import HttpResponseError

from glorfindel import actions, readiness
from glorfindel.actions import AzureConnector

from .fake_azure import LATERAL, SUB, FakeAzure, key, open_flows, vm_id
from .test_invariants import _rule

WEB, API = vm_id("rg-app1", "web"), vm_id("rg-app1", "api")


def _connector(f: FakeAzure) -> AzureConnector:
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    c.drain_connections = lambda rid: {"status": "unsupported"}
    for name, rid in (("web", WEB), ("api", API)):
        readiness.record_assessment(readiness._verdict(name, []), rid)
    return c


def _world(monkeypatch) -> FakeAzure:
    """web (10.0.0.4) and api (10.0.0.5) behind one subnet's NSG, no NSG of their own: the isolation by rules
    (the quarantine NSG off) writes both pairs on that one NSG."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", f.add_nsg("rg-net", "nsg-subnet"))
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet}])
    f.add_vm("rg-app1", "api", [{"rg": "rg-app1", "name": "api-nic", "ips": ["10.0.0.5"], "subnet": subnet}])
    return f


def _view(f: FakeAzure) -> dict:
    return {"nsgs": f.nsgs, "nics": f.nics, "subnets": f.subnets, "vms": f.vms}


def _both_at_their_first_write(f: FakeAzure, timeout: float = 1.5) -> None:
    """Each of the two threads waits, at its first rule written, for the other to reach its own — `timeout` at
    most. Without a lock both have read the NSG by then, and both chose its first free priority; with the NSG's
    lock the other is still waiting for it, before any read: the first writes after `timeout`."""
    arrived: set[str] = set()
    cond = threading.Condition()

    def chaos(op, phase, write):
        me = threading.current_thread().name
        if op != "rule.write" or phase != "before" or me not in ("A", "B"):
            return
        with cond:
            if me in arrived:
                return
            arrived.add(me)
            cond.notify_all()
            cond.wait_for(lambda: len(arrived) >= 2, timeout=timeout)
    f.chaos = chaos


def _at_once(*calls) -> list:
    """The calls run in threads A and B together: what each returned, or raised."""
    out: list = [None] * len(calls)

    def run(i, fn):
        try:
            out[i] = fn()
        except BaseException as exc:     # noqa: BLE001 — the test reads it
            out[i] = exc
    threads = [threading.Thread(target=run, args=(i, fn), name="AB"[i]) for i, fn in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in threads), "a thread never ended"
    return out


def _ours(f: FakeAzure, nsg: str = "rg-net/nsg-subnet") -> dict:
    rules = f.nsgs[key(f"{SUB}/resourceGroups/{nsg.split('/')[0]}/providers/Microsoft.Network/"
                       f"networkSecurityGroups/{nsg.split('/')[1]}")]["rules"]
    return {n: (r["direction"], r["priority"]) for n, r in rules.items() if n.startswith("glorfindel-")}


_DENY_IN = dict(access="Deny", direction="Inbound", source_address_prefix="*", destination_address_prefix="*",
                destination_port_range="*")


# ── the fake refuses two rules at one priority, as Azure does ─────────────────────────────────────────────────────

def test_the_fake_refuses_two_rules_of_one_direction_at_one_priority():
    """The ground the R-A13 tests stand on: a second rule at a priority another of its direction holds is refused
    (`SecurityRuleConflict`), nothing written; the other direction may share it."""
    f = FakeAzure()
    f.add_nsg("rg-net", "nsg-subnet", [_rule("a", 100, _DENY_IN)])
    rules = f.network.security_rules
    with pytest.raises(HttpResponseError, match="SecurityRuleConflict"):
        rules.begin_create_or_update("rg-net", "nsg-subnet", "b", _rule("b", 100, _DENY_IN))
    assert [e["rule"] for e in f.journal] == []
    rules.begin_create_or_update("rg-net", "nsg-subnet", "c", _rule("c", 100, {**_DENY_IN, "direction": "Outbound"}))
    assert [e["rule"] for e in f.journal] == ["c"]


# ── R-A13: two isolations on one NSG at once ──────────────────────────────────────────────────────────────────────

def test_two_isolations_on_one_shared_nsg_at_once_both_hold(monkeypatch):
    """web and api isolated together, both behind nsg-subnet: on main both read it, both took priority 100, and
    Azure refused the second (an isolation failed). Under the NSG's lock the second reads what the first wrote:
    both isolated, four rules at distinct priorities by direction, the neighbour cut from both."""
    f = _world(monkeypatch)
    a, b = _connector(f), _connector(f)
    _both_at_their_first_write(f)
    out = _at_once(lambda: a.isolate_vm(WEB), lambda: b.isolate_vm(API))
    assert all(isinstance(o, dict) and o.get("status") == "isolated" for o in out), out
    ours = _ours(f)
    assert len(ours) == 4, ours
    for direction in ("Inbound", "Outbound"):
        prios = [p for d, p in ours.values() if d == direction]
        assert len(set(prios)) == 2, ours
    for vm in (WEB, API):
        ways = {fl[2:5] for fl in open_flows(_view(f), vm)}
        assert ("in", LATERAL, 22) not in ways and ("out", LATERAL, 22) not in ways


def test_two_blocks_on_one_shared_nsg_at_once_both_hold(monkeypatch):
    """The block by rules chooses its priority the same way: two blocks of one address on web and api at once,
    both behind nsg-subnet — on main the second refused by Azure; under the NSG's lock both blocked."""
    f = _world(monkeypatch)
    a, b = _connector(f), _connector(f)
    _both_at_their_first_write(f)
    out = _at_once(lambda: a.block_suspicious_ip("203.0.113.7", WEB),
                   lambda: b.block_suspicious_ip("203.0.113.7", API))
    assert all(isinstance(o, dict) and o.get("status") == "blocked" for o in out), out
    ours = _ours(f)
    assert len(ours) == 4, ours
    for direction in ("Inbound", "Outbound"):
        assert len({p for d, p in ours.values() if d == direction}) == 2, ours


def test_an_nsg_busy_past_the_wait_refuses_before_writing_and_names_it(monkeypatch):
    """Another writer holds nsg-subnet's lock past the wait (GLORFINDEL_VM_LOCK_WAIT_S): the isolation fails,
    naming the NSG, and nothing is written — no half pair, no priority taken blind."""
    f = _world(monkeypatch)
    c = _connector(f)
    monkeypatch.setenv("GLORFINDEL_VM_LOCK_WAIT_S", "0.3")
    taken, done = threading.Event(), threading.Event()

    def hold():
        with actions._nsg_lock("rg-net/nsg-subnet"):
            taken.set()
            done.wait(10)
    holder = threading.Thread(target=hold)
    holder.start()
    try:
        assert taken.wait(5)
        with pytest.raises(Exception) as caught:
            c.isolate_vm(WEB)
    finally:
        done.set()
        holder.join(5)
    assert "NSG rg-net/nsg-subnet busy" in str(caught.value)
    assert not [e for e in f.journal if e["op"].startswith("rule.")]


# ── R-A13: the NSG's lock across processes (the watch, the console, the CLI) ──────────────────────────────────────

_WORKER = textwrap.dedent("""
    import sys, time
    from pathlib import Path
    from glorfindel import actions
    home, name, log, hold = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), float(sys.argv[4])
    actions._ISOLATION_STATE_DIR = home / "isolation"
    with actions._nsg_lock(name):
        with log.open("a") as fh:
            fh.write(f"in {time.monotonic():.6f}\\n")
        time.sleep(hold)
        with log.open("a") as fh:
            fh.write(f"out {time.monotonic():.6f}\\n")
""")


def test_the_nsg_lock_holds_one_process_at_a_time(tmp_path):
    """Four processes take one NSG's lock, its name in three cases: their sections never overlap — the flock
    half, the one that keeps the watch and the CLI apart (as `test_locks.py` for the VM's lock)."""
    log = tmp_path / "nsg.log"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    procs = [subprocess.Popen([sys.executable, "-c", _WORKER, str(tmp_path), name, str(log), "0.15"], env=env)
             for name in ("rg-net/nsg-subnet", "RG-NET/nsg-subnet", "rg-net/NSG-SUBNET", "rg-net/nsg-subnet")]
    for p in procs:
        assert p.wait(timeout=60) == 0
    assert log.read_text().split()[0::2] == ["in", "out"] * 4


def test_two_nsgs_locks_are_apart(tmp_path):
    """Another NSG's lock is another lock: held, it keeps nobody off nsg-subnet."""
    with actions._nsg_lock("rg-net/nsg-other"):
        with actions._nsg_lock("rg-net/nsg-subnet", timeout=0.5):
            pass


# ── R-A14: an id that is not a standalone VM's ─────────────────────────────────────────────────────────────────────

NOT_A_VM = {
    "a scale set's instance": f"{SUB}/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachineScaleSets/"
                              "pool/virtualMachines/web",
    "a NIC": f"{SUB}/resourceGroups/rg-app1/providers/Microsoft.Network/networkInterfaces/web",
    "a disk": f"{SUB}/resourceGroups/rg-app1/providers/Microsoft.Compute/disks/web",
    "an extension of the VM": f"{WEB}/extensions/web",
    "two trailing slashes": f"{WEB}//",
}

ACTIONS = {
    "isolate": lambda c, rid: c.isolate_vm(rid),
    "release": lambda c, rid: c.release_isolation(rid),
    "block": lambda c, rid: c.block_suspicious_ip("203.0.113.7", rid),
    "unblock": lambda c, rid: c.unblock_ip("203.0.113.7", rid),
    "drain": lambda c, rid: AzureConnector.drain_connections(c, rid),
    "sweep": lambda c, rid: c.sweep_vm_rules(rid),
}


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("what", NOT_A_VM)
def test_an_id_that_is_no_vms_is_refused_before_any_call(monkeypatch, action, what):
    """On main each of these ids named the VM `web` (its last segment) — isolated, blocked, its connections cut.
    Refused now before any call to Azure, any write, any lock: the namesake VM's flows as they were."""
    f = _world(monkeypatch)
    c = _connector(f)
    before = open_flows(_view(f), WEB)
    calls: list = []
    f.chaos = lambda op, phase, write: calls.append(op)
    locked: list = []
    real = actions._vm_lock
    monkeypatch.setattr(actions, "_vm_lock", lambda *a, **k: locked.append(a) or real(*a, **k))
    with pytest.raises(actions.NotAVmId, match="not a standalone VM's id"):
        ACTIONS[action](c, NOT_A_VM[what])
    assert calls == [] and locked == [] and list(f.journal) == []
    assert open_flows(_view(f), WEB) == before


def test_an_isolation_recorded_under_such_an_id_is_named_with_the_gesture_that_lifts_it(monkeypatch):
    """An older version isolated `web` given a scale set's instance id, and recorded it under that id: its release
    under that id is refused (nothing read on Azure, nothing written), and says what is recorded and the VM's own
    id — whose release reads every rule of the VM on Azure."""
    f = _world(monkeypatch)
    c = _connector(f)
    odd = NOT_A_VM["a scale set's instance"]
    actions._save_isolation_state(odd, {"resource_id": odd, "isolated_at": "2026-12-01T00:00:00+00:00",
                                        "nsg_rg": "rg-net", "nsg_name": "nsg-subnet", "rule_names": []})
    with pytest.raises(actions.NotAVmId) as caught:
        c.release_isolation(odd)
    said = str(caught.value)
    assert "an isolation of VM web is recorded under this id" in said
    assert f"{SUB}/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/web" in said
    assert list(f.journal) == [] and actions._load_isolation_state(odd)


def test_the_gesture_given_lifts_that_isolation_on_azure(monkeypatch):
    """The gesture the refusal gives works: `web` isolated, its record kept under a scale set's instance id
    instead of its own (an older version's) — the release by the VM's own id, with no state under it, reads the
    VM's rules on Azure and takes Glorfindel's off: the neighbour reaches web again."""
    f = _world(monkeypatch)
    c = _connector(f)
    assert c.isolate_vm(WEB)["status"] == "isolated"
    odd = NOT_A_VM["a scale set's instance"]
    actions._save_isolation_state(odd, {**actions._load_isolation_state(WEB), "resource_id": odd})
    actions._clear_isolation_state(WEB)
    with pytest.raises(actions.NotAVmId, match="an isolation of VM web is recorded under this id"):
        c.release_isolation(odd)
    assert ("in", LATERAL, 22) not in {fl[2:5] for fl in open_flows(_view(f), WEB)}
    assert c.release_isolation(WEB)["status"] == "released"
    assert ("in", LATERAL, 22) in {fl[2:5] for fl in open_flows(_view(f), WEB)}
    assert not _ours(f)


@pytest.mark.parametrize("given", [
    WEB + "/",
    WEB.replace("resourceGroups", "RESOURCEGROUPS").replace("Microsoft.Compute", "microsoft.compute"),
    WEB.lower() + "/",
])
def test_a_vms_id_passes_whatever_its_case_and_its_trailing_slash(monkeypatch, given):
    """A VM's id as Log Analytics gives it (lowercase), or with its trailing slash: isolated as the canonical id
    is, its state found under it, and released by it. On main the trailing slash named a VM ``."""
    f = _world(monkeypatch)
    c = _connector(f)
    assert c.isolate_vm(given)["status"] == "isolated"
    assert ("in", LATERAL, 22) not in {fl[2:5] for fl in open_flows(_view(f), WEB)}
    assert actions._load_isolation_state(WEB)
    assert c.release_isolation(WEB)["status"] == "released"
    assert ("in", LATERAL, 22) in {fl[2:5] for fl in open_flows(_view(f), WEB)}


def test_a_dry_run_is_left_as_it_was():
    """A dry run reads nothing and writes nothing: its answer, whatever the id, unchanged (the tests' and the
    console's previews)."""
    c = AzureConnector(dry_run=True)
    assert c.isolate_vm(NOT_A_VM["a NIC"])["status"] == "dry_run"


def test_the_refusal_is_one_line_and_a_value_error():
    """Said whole in an escalation, a card, a journal: one line; a ValueError, as the callers' `except` read it."""
    with pytest.raises(actions.NotAVmId) as caught:
        actions.standalone_vm_id(NOT_A_VM["a disk"])
    assert "\n" not in str(caught.value) and isinstance(caught.value, ValueError)
