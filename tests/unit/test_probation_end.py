"""LEV4 (#690; docs/design/levee-probation.md §6.4, §7.5): the probation's end — the watch's pass and
`glorfindel probation status | end | extend`.

At ``ends_at`` the ports rule is taken off each placement, read gone, then the state cleared and a card
`probation_ended` filed and closed (the original disks recalled). A removal that fails keeps the state
``ending``: the next pass tries again (LV5). Never in dry run; a suspended or reisolated probation never ends
by its clock. Every identifier is made up. No Azure, no model.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from click.testing import CliRunner

from glorfindel import escalations, probation, probation_end

VM = "/subscriptions/s/resourceGroups/rg-p/providers/Microsoft.Compute/virtualMachines/vm-p"
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
WHERE = [{"nic_id": "/subscriptions/s/resourceGroups/rg-p/providers/Microsoft.Network/networkInterfaces/nic-p",
          "nsg_rg": "rg-p", "nsg_name": "nsg-p", "names": ["glorfindel-probation-ports-nic-p"], "priority": 205,
          "ips": ["10.0.0.4"], "ports": [22, 3389, 5985, 5986]}]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)


class Conn:
    def __init__(self, failed=(), dry_run=False):
        self.failed, self.dry_run, self.calls = list(failed), dry_run, []

    def remove_probation_rule(self, rid, where):
        self.calls.append((rid, list(where)))
        if self.dry_run:
            return {"removed": [], "failed": [], "dry_run": True}
        if self.failed:
            return {"removed": [], "failed": self.failed}
        return {"removed": [f"{w['nsg_rg']}/{w['nsg_name']}/{n}" for w in where for n in w["names"]], "failed": []}


def _start(hours=24.0, placed=True):
    state = probation.start(VM, verdict={"kind": "probation"}, incident={"job_end": T0.isoformat()},
                            disks=["/d/os-original"], now=T0)
    if placed:
        probation._write(VM, {**probation.load(VM), "ports_rule": {"status": "placed", "placements": WHERE}})
    probation._write(VM, {**probation.load(VM), "ends_at": (T0 + timedelta(hours=hours)).isoformat()})
    return state


def _cards():
    return [e for e in escalations.all_escalations() if e.get("escalation_type") == probation_end.ENDED_TYPE]


# ── The watch's pass ───────────────────────────────────────────────────────────────────────────

def test_a_due_probation_is_ended_its_rule_taken_off_and_a_closed_card_filed():
    _start()
    conn = Conn()
    report = probation_end.end_pass(conn, now=T0 + timedelta(hours=25))
    assert report == [{"vm": "vm-p", "outcome": "ended", "detail": "rg-p/nsg-p/glorfindel-probation-ports-nic-p"}]
    assert conn.calls and conn.calls[0][1][0]["names"] == ["glorfindel-probation-ports-nic-p"]
    assert probation.load(VM) is None
    [card] = _cards()
    assert card["status"] == "resolved" and "/d/os-original" in card["reason"] and card["action"] == ""


def test_a_probation_not_due_yet_is_left():
    _start()
    conn = Conn()
    assert probation_end.end_pass(conn, now=T0 + timedelta(hours=23)) == [] and conn.calls == []
    assert probation.load(VM)["status"] == "active" and _cards() == []


def test_a_failed_removal_keeps_the_state_ending_and_the_next_pass_tries_again():
    _start()
    report = probation_end.end_pass(Conn(failed=["nsg-p: HTTP 500"]), now=T0 + timedelta(hours=25))
    assert report[0]["outcome"] == "partial" and "HTTP 500" in report[0]["detail"]
    assert probation.load(VM)["status"] == "ending" and _cards() == []
    # ending is due whatever its clock: tried again, then ended
    assert probation_end.end_pass(Conn(), now=T0 + timedelta(hours=26))[0]["outcome"] == "ended"
    assert probation.load(VM) is None and len(_cards()) == 1


def test_never_in_dry_run():
    _start()
    conn = Conn(dry_run=True)
    assert probation_end.end_pass(conn, now=T0 + timedelta(hours=25)) == [] and conn.calls == []
    assert probation.load(VM)["status"] == "active"


def test_a_suspended_probation_never_ends_by_its_clock():
    _start()
    probation.suspend(VM, "reisolated", now=T0 + timedelta(hours=2))
    assert probation.due(T0 + timedelta(hours=48)) == []
    assert probation_end.end_pass(Conn(), now=T0 + timedelta(hours=48)) == []


def test_a_vm_isolated_again_by_another_path_is_read_suspended_and_never_ended_by_its_clock(monkeypatch):
    _start()
    import glorfindel.response.state as st
    monkeypatch.setattr(st, "_load_isolation_state",
                        lambda rid: {"isolated_at": (T0 + timedelta(hours=1)).isoformat()})
    assert probation.due(T0 + timedelta(hours=48)) == []


def test_no_rule_placed_still_ends_without_a_removal():
    _start(placed=False)
    conn = Conn()
    report = probation_end.end_pass(conn, now=T0 + timedelta(hours=25))
    assert report[0]["outcome"] == "ended" and conn.calls == [] and probation.load(VM) is None


def test_an_unreadable_probation_is_never_cleared():
    probation.PROBATION_DIR.mkdir(parents=True, exist_ok=True)
    probation._file(VM).write_text("{not json")
    out = probation_end.end_one(Conn(), VM, by="cli")
    assert out["status"] == "unreadable" and probation._file(VM).exists()


def test_the_end_waits_for_the_vms_lock(monkeypatch):
    _start()
    import glorfindel.response.locks as locks
    from contextlib import contextmanager

    @contextmanager
    def busy(name, timeout=None):
        raise TimeoutError("held")
        yield
    monkeypatch.setattr(locks, "_vm_lock", busy)
    report = probation_end.end_pass(Conn(), now=T0 + timedelta(hours=25))
    assert report[0]["outcome"] == "failed" and probation.load(VM)["status"] == "active"


def test_a_card_that_cant_be_filed_never_undoes_the_end(monkeypatch):
    _start()
    monkeypatch.setattr(escalations, "record", lambda **k: (_ for _ in ()).throw(OSError("disk full")))
    assert probation_end.end_pass(Conn(), now=T0 + timedelta(hours=25))[0]["outcome"] == "ended"
    assert probation.load(VM) is None


# ── The watch's task ───────────────────────────────────────────────────────────────────────────

class _Hk:
    def __init__(self, dry_run=False, read_only=False):
        import threading
        from rich.console import Console
        from glorfindel.watch.probation_tasks import ProbationTasks

        class H(ProbationTasks):
            pass
        self.h = H()
        self.h.dry_run, self.h.console, self.h._output_lock = dry_run, Console(record=True), threading.Lock()
        self.h.ttl_connector = type("C", (), {"read_only": read_only, "dry_run": dry_run})()
        self.h._init_probation()


def test_the_watch_task_starts_nothing_when_nothing_is_due(monkeypatch):
    hk = _Hk().h
    started = []
    monkeypatch.setattr(hk._probation_thread, "start", lambda fn: started.append(fn))
    hk._probation_ends()
    assert started == []
    _start(hours=-1)
    hk._probation_ends()
    assert started == [hk._probation_run]


@pytest.mark.parametrize("dry_run,read_only", [(True, False), (False, True)])
def test_the_watch_task_never_runs_in_dry_run_nor_read_only(monkeypatch, dry_run, read_only):
    _start(hours=-1)
    hk = _Hk(dry_run=dry_run, read_only=read_only).h
    started = []
    monkeypatch.setattr(hk._probation_thread, "start", lambda fn: started.append(fn))
    hk._probation_ends()
    assert started == []


def test_the_watch_task_says_a_failure_once_until_it_changes(monkeypatch):
    hk = _Hk().h
    monkeypatch.setattr(probation_end, "end_pass",
                        lambda c: [{"vm": "vm-p", "outcome": "partial", "detail": "nsg-p: HTTP 500"}])
    hk._probation_run()
    hk._probation_run()
    assert hk.console.export_text().count("probation vm-p → partial") == 1


# ── The CLI ────────────────────────────────────────────────────────────────────────────────────

def _cli(monkeypatch, conn=None):
    from glorfindel import cli
    traced = []
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: traced.append(a))
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: conn or Conn())
    return cli, traced


def test_cli_status_says_each_probation(monkeypatch):
    _start()
    cli, _ = _cli(monkeypatch)
    r = CliRunner().invoke(cli.cli, ["probation", "status"])
    assert r.exit_code == 0 and "PROBATION · until" in r.output and "nsg-p@205" in r.output
    r = CliRunner().invoke(cli.cli, ["probation", "status", VM, "--json"])
    assert json.loads(r.output)["probations"][0]["resource_id"] == VM


def test_cli_end_asks_the_vms_name_then_ends_and_traces(monkeypatch):
    _start()
    conn = Conn()
    cli, traced = _cli(monkeypatch, conn)
    r = CliRunner().invoke(cli.cli, ["probation", "end", VM], input="vm-x\n")
    assert "Aborted" in r.output and conn.calls == [] and probation.load(VM)
    r = CliRunner().invoke(cli.cli, ["probation", "end", VM], input="vm-p\n")
    assert r.exit_code == 0, r.output
    assert probation.load(VM) is None and traced[0][0] == "end_probation" and traced[0][2]["status"] == "ended"
    assert _cards() and "ended by cli" in _cards()[0]["reason"]


def test_cli_end_of_a_suspended_probation_takes_its_rule_off(monkeypatch):
    _start()
    probation.suspend(VM, "reisolated", now=T0 + timedelta(hours=1))
    conn = Conn()
    cli, _ = _cli(monkeypatch, conn)
    r = CliRunner().invoke(cli.cli, ["probation", "end", VM, "--yes"])
    assert r.exit_code == 0, r.output
    assert conn.calls and probation.load(VM) is None


def test_cli_end_that_fails_says_so_and_keeps_the_state(monkeypatch):
    _start()
    cli, traced = _cli(monkeypatch, Conn(failed=["nsg-p: HTTP 403"]))
    r = CliRunner().invoke(cli.cli, ["probation", "end", VM, "--yes"])
    assert r.exit_code != 0 and "HTTP 403" in r.output
    assert probation.load(VM)["status"] == "ending" and traced[0][2]["status"] == "partial"


def test_cli_extend_moves_the_end_and_traces(monkeypatch):
    _start()
    cli, traced = _cli(monkeypatch)
    before = probation.load(VM)["ends_at"]
    r = CliRunner().invoke(cli.cli, ["probation", "extend", VM, "--hours", "12"])
    assert r.exit_code == 0, r.output
    assert probation.load(VM)["ends_at"] > before and traced[0][0] == "extend_probation"
    r = CliRunner().invoke(cli.cli, ["probation", "extend", VM, "--hours", "0"])
    assert r.exit_code != 0 and "between 0" in r.output
