"""ISO3 (#1532, R-E02): the start of an incident, written once in the isolation state, never moved
forward.

`isolated_at` is rewritten at each `isolate_vm`; read as the start of the incident, it moved that
start to the last isolation, and a recovery point taken after the detection passed the restore's
guard. Each path that moved it, on the in-memory Azure (fake_azure.FakeAzure) and the real code of
the isolation, the restore's moment and REC1's watch: a card approved later (still pending while its
action runs, resolved after), a re-isolation, a partial isolation then a complete one. In each, a
point taken after the detection is refused by `recovery_watch` and never proposed by
`proposed_moment`. A state written before ISO3 keeps the rule of the isolation, and says so; a
released VM starts its next incident afresh. The machine at the end draws isolations, partial ones,
cards, approvals, writers that rebuild the state, releases: the start it reads is never after what
the test's own journal says began the incident (its isolation calls, the cards it wrote).
"""
from __future__ import annotations

import json
import time
from types import SimpleNamespace
from datetime import datetime, timezone

import pytest
from hypothesis import HealthCheck, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule, run_state_machine_as_test

from glorfindel import escalations, restore_plan
from glorfindel.actions import AzureConnector, _load_isolation_state, _save_isolation_state
from glorfindel.response import incident

from . import test_recovery_watch as rw
from .fake_azure import FakeAzure, key

MIN = 60.0


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(rw, "_NOW", time.time())     # REC1's helpers date points and jobs on it
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setenv("GLORFINDEL_BACKUP_VAULT", rw.VAULT)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", f"{rw.CONSOLE}, another-restorer")
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", rw.H0)
    monkeypatch.setenv("GLORFINDEL_LIFT_LOG_SETTLE_S", "300")
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


def _two_nics():
    """REC1's world, its VM on two NICs, each behind its own NSG: one can fail alone."""
    f = FakeAzure()
    sub = f.add_subnet("rg-net", "vnet", "app", None)
    nics = [{"rg": "rg-app", "name": f"web-nic{i}", "ips": [f"10.0.1.{4 + i}"], "subnet": sub,
             "nsg": f.add_nsg("rg-app", f"nsg-nic{i}")} for i in (0, 1)]
    vm = f.add_vm("rg-app", "web", nics)
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._backup, c._activity = f.network, f.compute, f.backup, f.activity_log
    c._rest, c._subscription_id = f.rest, "s"
    c.recent_changes = lambda *a, **k: []
    return f, c, vm


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).isoformat()


def _card(vm: str, minutes_ago: float, action: str = "isolate_vm", signal: str = "det-1") -> str:
    """A pending card of the VM, its first detection `minutes_ago` before the test's now."""
    cid = escalations.record(signal_id=signal, resource_id=vm, action=action, escalation_type="mode_hold",
                             reason="ransomware")
    _antedate(cid, rw._NOW - minutes_ago * MIN)
    return cid


def _antedate(cid: str, at: float) -> None:
    lines = []
    for line in escalations._STORE.read_text().splitlines():
        e = json.loads(line)
        if e.get("id") == cid:
            e["first_seen"] = e["timestamp"] = _iso(at)
        lines.append(json.dumps(e))
    escalations._STORE.write_text("\n".join(lines) + "\n")


def _first_isolated_ago(vm: str, minutes: float) -> None:
    """The VM's first isolation `minutes` ago: what a state kept since then holds (the test can't
    wait), written through the state's own writer — never a re-isolation."""
    st = _load_isolation_state(vm)
    _save_isolation_state(vm, {**st, "isolated_at": _iso(rw._NOW - minutes * MIN),
                               incident.KEY: _iso(rw._NOW - minutes * MIN)})


def _refused_and_not_proposed(f, c, vm, point_minutes: float) -> None:
    """A point taken `point_minutes` (negative: before now), after the detection: refused by the
    watch, never the point a restore's proposed moment takes."""
    f.add_point(vm, "p-between", rw._t(point_minutes))
    f.add_point(vm, "p-old", rw._t(-24 * 60))
    later = escalations.record(signal_id="later", resource_id=vm, action="snapshot",
                               escalation_type="release_hold", reason="the VM is isolated")
    card = next(e for e in escalations.pending() if e["id"] == later)
    plan = restore_plan.proposed_moment(vm, card)
    assert plan["before"] and incident.epoch(plan["before"]) <= rw._t(point_minutes).timestamp(), plan
    vault = SimpleNamespace(list_recovery_points=lambda rid, **k: [       # the vault's listing, from the fake
        {"name": p["name"], "time": p["time"].isoformat(), "vault_tier": True} for p in f.points[key(rid)]])
    points = restore_plan.points_before(vm, plan["before"], connector=vault)
    assert [p["name"] for p in points] == ["p-old"]
    # Asked for now by the operator: the point after the detection said taken during the incident, and
    # the moment after it said too.
    marks = {p["name"]: p["during_incident"] for p in restore_plan.points_before(vm, _iso(rw._NOW), connector=vault)}
    assert marks == {"p-between": True, "p-old": False}
    assert "after the incident began" in restore_plan.moment_warning(vm, rw._t(point_minutes).isoformat())
    escalations.resolve(later)
    rw._from_the_workstation(f, c, vm, point="p-between", start=20, end=40)
    signals, _ = rw._pass(c, 80)
    assert signals == [] and "is not earlier than" in rw._mine()[0]["reason"]
    assert _load_isolation_state(vm) is not None


# ── the three paths ──────────────────────────────────────────────────────────────────────────────

def test_a_card_approved_later_keeps_its_detection_as_the_start():
    """The card waits 30 min; approved, the VM is isolated, then the card is resolved (the console,
    the queue, the bot): the start is the card's detection, not the isolation."""
    f, c, vm = rw._world()
    cid = _card(vm, 30)
    rw._isolated(f, c, vm)                       # the approval's action, the card still pending
    escalations.resolve(cid, "approved")
    assert restore_plan.card_of(vm) is None
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == _iso(rw._NOW - 30 * MIN) and st[incident.FROM] == f"card {cid[:8]}"
    start, why = restore_plan.incident_start(vm)
    assert start == pytest.approx(rw._NOW - 30 * MIN, abs=1e-3) and f"first detection of card {cid[:8]}" in why
    _refused_and_not_proposed(f, c, vm, -20)


def test_a_re_isolation_never_moves_the_start_forward():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 30)
    rw._isolated(f, c, vm)                       # the re-isolation: isolated_at now, the start kept
    st = _load_isolation_state(vm)
    assert incident.epoch(st["isolated_at"]) > rw._NOW - MIN
    assert st[incident.KEY] == _iso(rw._NOW - 30 * MIN)
    assert restore_plan.incident_start(vm)[0] == pytest.approx(rw._NOW - 30 * MIN, abs=1e-3)
    _refused_and_not_proposed(f, c, vm, -20)


def test_a_partial_isolation_then_a_complete_one_keeps_the_first_start():
    f, c, vm = _two_nics()
    writes = []

    def chaos(op, phase, write):
        if op in ("nic.write", "rule.write") and phase == "before":
            writes.append(op)
            if len(writes) > 1:                  # the second NIC, its quarantine and its rules: refused
                raise _forbidden(op)
    f.chaos = chaos
    with pytest.raises(Exception):
        c.isolate_vm(vm)
    st = _load_isolation_state(vm)
    assert st["partial"] and st[incident.KEY]
    _first_isolated_ago(vm, 30)
    f.chaos = lambda op, phase, write: None
    c.isolate_vm(vm)
    st = _load_isolation_state(vm)
    assert not st.get("partial") and st[incident.KEY] == _iso(rw._NOW - 30 * MIN)
    _refused_and_not_proposed(f, c, vm, -20)


def _forbidden(op: str):
    from .fake_azure import HttpResponseError, _error
    return _error(HttpResponseError, 403, f"(AuthorizationFailed) {op}")


# ── a state before ISO3, the end of the incident, the writers ───────────────────────────────────

def test_a_state_before_iso3_keeps_the_rule_of_the_isolation_and_says_it():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    from glorfindel import actions
    path = next(actions._ISOLATION_STATE_DIR.glob("*.json"))
    old = {k: v for k, v in json.loads(path.read_text()).items() if k not in (incident.KEY, incident.FROM)}
    old["isolated_at"] = _iso(rw._NOW - 10 * MIN)
    path.write_text(json.dumps(old))
    start, why = restore_plan.incident_start(vm)
    assert start == pytest.approx(rw._NOW - 10 * MIN, abs=1e-3)
    assert "VM isolation (" in why and "written before ISO3" in why and "moved this time forward" in why
    cid = _card(vm, 0, "snapshot", "later")
    plan = restore_plan.proposed_moment(vm, next(e for e in escalations.pending() if e["id"] == cid))
    assert plan["before"] == old["isolated_at"] and "VM isolation (" in plan["why"]
    assert "after the VM was isolated" in restore_plan.moment_warning(vm, _iso(rw._NOW - 5 * MIN))
    escalations.resolve(cid)
    rw._isolated(f, c, vm)                       # a re-isolation invents no start: still the old rule
    st = _load_isolation_state(vm)
    assert incident.KEY not in st and "written before ISO3" in restore_plan.incident_start(vm)[1]


def test_a_released_vm_starts_its_next_incident_afresh():
    f, c, vm = rw._world()
    cid = _card(vm, 30)
    rw._isolated(f, c, vm)
    escalations.resolve(cid)
    assert restore_plan.incident_start(vm)[0] == pytest.approx(rw._NOW - 30 * MIN, abs=1e-3)
    assert c.release_isolation(vm)["status"] == "released"
    assert _load_isolation_state(vm) is None
    at = rw._isolated(f, c, vm)                  # a new incident, no card
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == st["isolated_at"] and st[incident.FROM] == incident.FROM_ISOLATION
    start, why = restore_plan.incident_start(vm)
    assert start == pytest.approx(at, abs=1e-3) and "first isolation of the incident" in why


def test_a_writer_that_rebuilds_the_state_never_drops_nor_moves_the_start():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 30)
    st = _load_isolation_state(vm)
    _save_isolation_state(vm, {k: v for k, v in st.items() if k not in (incident.KEY, incident.FROM)})
    assert _load_isolation_state(vm)[incident.KEY] == _iso(rw._NOW - 30 * MIN)
    _save_isolation_state(vm, {**st, incident.KEY: _iso(rw._NOW)})       # later: never forward
    assert _load_isolation_state(vm)[incident.KEY] == _iso(rw._NOW - 30 * MIN)


def test_an_older_card_found_at_a_re_isolation_moves_the_start_back():
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    _first_isolated_ago(vm, 10)
    cid = _card(vm, 45)                          # an older detection, pending at the re-isolation
    rw._isolated(f, c, vm)
    escalations.resolve(cid)
    st = _load_isolation_state(vm)
    assert st[incident.KEY] == _iso(rw._NOW - 45 * MIN) and st[incident.FROM] == f"card {cid[:8]}"


def test_a_recorded_start_without_its_zone_dates_nothing():
    """RTZ1: a start written without its time zone (by hand) is never read as UTC — written again, it is
    the unknown marker that says why (ISO3, tour 2), never the isolation's time in its place."""
    f, c, vm = rw._world()
    rw._isolated(f, c, vm)
    st = _load_isolation_state(vm)
    st[incident.KEY] = "2026-10-29T05:00:00"
    _save_isolation_state(vm, st)
    kept = _load_isolation_state(vm)
    assert kept[incident.KEY] == incident.UNKNOWN and "'2026-10-29T05:00:00'" in kept[incident.FROM]
    assert "no time zone" in kept[incident.FROM]
    start, why = restore_plan.incident_start(vm)
    assert start is None and "no time zone" in why
    assert restore_plan.proposed_moment(vm, None)["before"] == ""


def test_aws_partial_release_keeps_the_start(tmp_path, monkeypatch):
    """The AWS release that fails on one ENI rebuilds the state: the start stays (`merged`)."""
    from glorfindel import actions, config
    from glorfindel.providers.aws.connector import AwsConnector

    from .fake_aws import ACCOUNT, REGION, FakeAws, arn, sg_rule
    monkeypatch.setattr(actions, "_ISOLATION_STATE_DIR", tmp_path / "isolation")
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text("isolation:\n  quarantine_nsg: true\n")
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [cfg])
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    f = FakeAws()
    f.add_vpc("vpc-a", "10.0.0.0/16")
    f.add_subnet("vpc-a", "subnet-app", "10.0.0.0/24", "acl-default-vpc-a")
    f.add_sg("vpc-a", "sg-web", "web", ingress=[sg_rule("tcp", 443, "0.0.0.0/0")], egress=[sg_rule(cidr="0.0.0.0/0")])
    f.add_instance("i-db", [{"id": "eni-db0", "subnet": "subnet-app", "ips": ["10.0.0.6"], "groups": ["sg-web"]},
                            {"id": "eni-db1", "subnet": "subnet-app", "ips": ["10.0.0.7"], "groups": ["sg-web"]}])
    c = AwsConnector(ec2=f, account=ACCOUNT, region=REGION, read_only=False)
    c.isolate_vm(arn("i-db"))
    start = actions._load_isolation_state(arn("i-db"))[incident.KEY]
    assert start
    f.enis["eni-db1"]["policy"] = True
    assert c.release_isolation(arn("i-db"))["status"] == "partial"
    assert actions._load_isolation_state(arn("i-db"))[incident.KEY] == start


# ── the machine ──────────────────────────────────────────────────────────────────────────────────

class IncidentStart(RuleBasedStateMachine):
    """Isolations, partial ones, cards and their approval, writers that rebuild the state, releases.
    The oracle is the test's journal: the moments it took around each isolation call, the first
    detections it wrote on its cards, the releases that succeeded — never a field the code writes.
    The start it reads is bounded both ways (ISO3, second round): never after the journal's start
    nor after a card still pending, never before the moment taken before the first isolation call
    nor before the earliest card pending at one of the incident's isolations or still pending."""

    @initialize()
    def setup(self):
        escalations._STORE.unlink(missing_ok=True)
        from glorfindel import actions
        for p in actions._ISOLATION_STATE_DIR.glob("*.json"):
            p.unlink()
        self.f, self.c, self.vm = _two_nics()
        self.fail_second, self.count = False, 0
        self.f.chaos = self._chaos
        self.cards: dict[str, float] = {}          # pending: id → first detection the test wrote
        self.begun: float | None = None             # the journal's start of the incident
        self.low: float | None = None               # the earliest the start may be
        self.n = 0

    def _chaos(self, op, phase, write):
        if self.fail_second and op in ("nic.write", "rule.write") and phase == "before":
            self.count += 1
            if self.count > 1:                       # the second NIC, its quarantine and its rules: refused
                raise _forbidden(op)

    @rule(minutes=st.integers(0, 120))
    def a_card(self, minutes):
        self.n += 1
        actions_ = [a for a in ("isolate_vm", "snapshot", "block_suspicious_ip") if a not in
                    {e["action"] for e in escalations.pending()}]
        if not actions_:
            return
        cid = _card(self.vm, minutes, actions_[0], f"det-{self.n}")
        self.cards[cid] = rw._NOW - minutes * MIN

    @precondition(lambda self: self.cards)
    @rule(data=st.data())
    def an_approval(self, data):
        cid = data.draw(st.sampled_from(sorted(self.cards)))
        escalations.resolve(cid, "approved")
        del self.cards[cid]

    @rule(partial=st.booleans())
    def an_isolation(self, partial):
        self.fail_second, self.count = partial, 0
        before_cards = min(self.cards.values(), default=float("inf"))
        called = time.time()
        try:
            self.c.isolate_vm(self.vm)
        except Exception:
            pass
        finally:
            self.fail_second = False
        after = time.time()
        if _load_isolation_state(self.vm) is not None:
            if self.begun is None:
                self.begun, self.low = min(after, before_cards), called
            self.low = min(self.low, before_cards)

    @precondition(lambda self: self.begun is not None)
    @rule()
    def a_writer_that_rebuilds(self):
        st_ = _load_isolation_state(self.vm)
        if st_ is not None:
            _save_isolation_state(self.vm, {k: v for k, v in st_.items() if k not in (incident.KEY, incident.FROM)})

    @rule()
    def a_release(self):
        if self.c.release_isolation(self.vm).get("status") == "released":
            self.begun = self.low = None

    @invariant()
    def the_start_is_never_after_the_journal_s(self):
        if self.begun is None:
            return
        start, why = restore_plan.incident_start(self.vm)
        pending = min(self.cards.values(), default=float("inf"))
        assert start is not None and start <= min(self.begun, pending) + 1e-3, (start, self.begun, why)
        assert start >= min(self.low, pending) - 1e-3, (start, self.low, why)


def test_the_start_of_the_incident_never_moves_forward():
    import os
    examples = int(os.environ.get("GLORFINDEL_INVARIANT_EXAMPLES", "60"))
    run_state_machine_as_test(IncidentStart, settings=settings(
        max_examples=examples, stateful_step_count=15, deadline=None,
        suppress_health_check=list(HealthCheck)))
