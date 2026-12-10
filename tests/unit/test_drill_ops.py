"""The drill of the week from the operator's machine (DRL1a, infra/orodruin/drill_ops.py,
docs/design/drill-banc.md §2.1, §3.1, §5.1): `make orodruin-drill-check`, `-arm`, `-disarm`, the
three steps the kill gains, and the contract with the scheduled start of DRL1c (a Logic App).

Orodruin is a fake SSH (a callable that records each command and answers it), Azure a fake `az rest`
(the Logic App), the channel a fake blob container (the permit, the pulse): nothing connects, nothing
reaches Azure, no model. The oracles are written here, from the design.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import eregion_core.orodruin as orodruin
from eregion_core import drill as dr
from eregion_core import drill_arming as da
from eregion_core import exercise_channel as xc

ROOT = Path(__file__).resolve().parents[2]
ORO_DIR = ROOT / "infra" / "orodruin"
sys.path.insert(0, str(ORO_DIR))
import kill_bounds  # noqa: E402 — the kill's bounded `az` errors (KIL2), beside kill.py

# What `az rest` writes on a 404 (azure-cli's own form, as tests/unit/test_bench_users.py fakes it).
NOT_FOUND_STDERR = ('ERROR: Not Found({"error":{"code":"ResourceNotFound","message":"The Resource '
                    "'Microsoft.Logic/workflows/la-orodruin-drill' under resource group 'rg-orodruin' was not "
                    'found."}})\n')
SUB = "00000000-0000-0000-0000-000000000000"
LOGIC = f"/subscriptions/{SUB}/resourceGroups/rg-orodruin/providers/Microsoft.Logic/workflows/la-orodruin-drill"
CHANNEL = "https://storodruin.blob.core.windows.net/exercises"
CRED = SimpleNamespace(get_token=lambda scope: SimpleNamespace(token="tok"))
NOW = datetime(2026, 11, 16, 10, 0, tzinfo=timezone.utc)
SHA = dr.fingerprint((dr.shipped_dir() / "banc-hebdo.yaml").read_bytes())
FP = {"drill": "banc-hebdo", "sha256": SHA, "day": "tue", "days": ["tue"], "at": "19:00",
      "on_calendar": "Tue *-*-* 19:00:00 UTC", "max_injections": 6, "max_run_s": 1800}
# The fingerprint of an image before DRL2a: its one day, no ``days`` (DRL2b reads both).
FP_DRL1 = {k: v for k, v in FP.items() if k != "days"}
needs_make = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


def _load(name: str):
    sys.path.insert(0, str(ORO_DIR))
    spec = importlib.util.spec_from_file_location(name, ORO_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def ops():
    return _load("drill_ops")


@pytest.fixture(scope="module")
def kill_script():
    return _load("kill")


def _workflow(day="Tuesday", hour=18, minute=40, **rec):
    days = [day] if isinstance(day, str) else list(day)
    return {"id": LOGIC, "properties": {"state": "Disabled", "definition": {"triggers": {"weekly": {
        "type": "Recurrence", "recurrence": {"frequency": "Week", "interval": 1, "timeZone": "UTC",
                                             "schedule": {"weekDays": days, "hours": [hour], "minutes": [minute]},
                                             **rec}}}}}}


class Logic:
    """`az rest` on the Logic App: GET reads it (or 404, or another failure), POST enable/disable;
    `fail_post` makes the POSTs alone fail (a 403 on enable, DRL2e)."""

    def __init__(self, workflow=None, fail="", fail_post=""):
        self.workflow, self.fail, self.fail_post = workflow, fail, fail_post
        self.calls: list[tuple[str, str]] = []
        self.order: list[str] | None = None

    def __call__(self, args):
        method, url = args[args.index("--method") + 1], args[args.index("--url") + 1]
        path = url.split("?")[0]
        self.calls.append((method, path.rsplit("/", 1)[-1]))
        if self.order is not None:
            self.order.append(f"az {method} {path.rsplit('/', 1)[-1]}")
        if self.fail:
            raise RuntimeError(f"az rest --method {method} … exit 1: {self.fail}")
        if method == "post" and self.fail_post:
            raise RuntimeError(f"az rest --method post … exit 1: {self.fail_post}")
        if method == "get":
            if self.workflow is None:
                # As `az rest` writes a 404 (KIL2 r1): read by its bounded fields, never by its text.
                raise kill_bounds.AzError(["rest", "--method", "get"], 3, NOT_FOUND_STDERR)
            return json.dumps(self.workflow)
        if path.endswith("/enable"):
            self.workflow["properties"]["state"] = "Enabled"
        elif path.endswith("/disable"):
            self.workflow["properties"]["state"] = "Disabled"
        return ""

    @property
    def state(self):
        return self.workflow["properties"]["state"] if self.workflow else None


class Channel:
    """The exercises container: the permit and the pulse, read, written, removed; `fail_put` every
    write refused (403), `fail_blob` that blob's alone (DRL2e)."""

    def __init__(self, blobs=None, fail_put=False, fail_blob=""):
        self.blobs = dict(blobs or {})
        self.fail_put, self.fail_blob = fail_put, fail_blob
        self.order: list[str] | None = None

    def _name(self, url):
        return url.split(CHANNEL + "/", 1)[1]

    def get(self, url, headers=None, params=None, timeout=None):
        name = self._name(url)
        if name not in self.blobs:
            return SimpleNamespace(ok=False, status_code=404, content=b"", headers={})
        return SimpleNamespace(ok=True, status_code=200, content=json.dumps(self.blobs[name]).encode(),
                               headers={"ETag": '"e1"'})

    def put(self, url, headers=None, data=None, timeout=None):
        if self.order is not None:
            self.order.append(f"put {self._name(url)}")
        if self.fail_put or self._name(url) == self.fail_blob:
            return SimpleNamespace(ok=False, status_code=403)
        self.blobs[self._name(url)] = json.loads(data)
        return SimpleNamespace(ok=True, status_code=201)

    def delete(self, url, headers=None, timeout=None):
        if self.order is not None:
            self.order.append(f"delete {self._name(url)}")
        name = self._name(url)
        if name not in self.blobs:
            return SimpleNamespace(ok=False, status_code=404)
        del self.blobs[name]
        return SimpleNamespace(ok=True, status_code=202)


class Oro:
    """Orodruin by SSH: each command recorded; the image answers the fingerprint and the dry check;
    `fail` makes the commands holding one of its words fail. `timer`: the drill's timer as systemd
    holds it ("active" once enabled, "inactive" once disabled; DRL2e)."""

    def __init__(self, fp=FP, armed=None, fail=(), order=None, timer="inactive"):
        self.fp, self.armed, self.fail = fp, armed, tuple(fail)
        self.commands: list[str] = []
        self.files: dict[str, str] = {}
        self.order = order
        self.timer = timer

    def __call__(self, command, stdin=None):
        self.commands.append(command)
        if self.order is not None:
            self.order.append(f"ssh {command.split()[0]}")
        if any(w in command for w in self.fail):
            return 1, "", "permission denied"
        if "enable --now eregion-drill.timer" in command:
            self.timer = "active"
        if "disable --now eregion-drill.timer" in command:
            self.timer = "inactive"
        if "scheduled_drill fingerprint" in command:
            return 0, json.dumps(self.fp) + "\n", ""
        if "scheduled_drill check" in command:
            return 0, "✓ the drill banc-hebdo in this image\n", ""
        if command.startswith("test -f drill/armed.json"):
            return (0, json.dumps(self.armed), "") if self.armed else (1, "", "")
        if command.startswith("head -c 200 .eregion-image"):
            return 0, "abc123 sha256:00\n", ""
        if stdin is not None:
            self.files[command] = stdin
        return 0, "", ""

    @property
    def writes(self):
        return [c for c in self.commands if not (c.startswith("test -f") or c.startswith("head -c")
                                                  or "scheduled_drill" in c)]


def _arm(ops, oro, logic, channel, targets=("vm-celebrimbor-gondolin",), said=None, **kw):
    said = [] if said is None else said
    code = ops.arm("banc-hebdo", list(targets), oro=oro, oro_run="docker run …", user="orodruin",
                   logic_id=LOGIC, channel=CHANNEL, run=logic, credential=CRED, put=channel.put,
                   now=lambda: NOW, say=said.append, **kw)
    return code, said


def _disarm(ops, oro, logic, channel, said=None, **kw):
    said = [] if said is None else said
    code = ops.disarm(oro=oro, logic_id=kw.pop("logic_id", LOGIC), channel=CHANNEL, run=logic, credential=CRED,
                      get=channel.get, put=channel.put, delete=channel.delete, now=lambda: NOW,
                      say=said.append, **kw)
    return code, said


def _armed_pulse():
    return da.pulse(state="armed", drill="banc-hebdo", sha256=SHA, next_at="2026-11-17T19:00:00+00:00",
                    image="abc123 sha256:00", at=NOW.isoformat())


# ── The kill: seven steps, in their order (§3.1) ─────────────────────────────────────

ORDER = ["revoke", "disable_start", "remove_permit", "cancel", "stop", "close", "disarm"]


def _step(order, name, error=None):
    def step():
        order.append(name)
        if error:
            raise error
    return step


def _kill(order, failing=""):
    steps = {n: _step(order, n, RuntimeError("403") if n == failing else None) for n in ORDER}
    return orodruin.kill(steps["revoke"], steps["cancel"], steps["stop"], steps["close"],
                         disable_start=steps["disable_start"], remove_permit=steps["remove_permit"],
                         disarm=steps["disarm"])


def test_the_kill_revokes_then_disables_the_start_removes_the_permit_then_stops_and_says_disarmed():
    order = []
    assert _kill(order) == []
    assert order == ORDER


@pytest.mark.parametrize("failing", ORDER)
def test_a_failed_step_of_the_kill_is_reported_and_never_stops_the_next(failing):
    order = []
    failures = _kill(order, failing)
    assert order == ORDER
    assert len(failures) == 1 and failures[0].startswith(f"{failing}:")


def _kill_steps(ops, logic, channel, said=None, logic_id=LOGIC, channel_url=CHANNEL, lines=None):
    lines = [] if lines is None else lines
    return ops.kill_steps(logic_id, channel=channel_url, run=logic, credential=CRED, get=channel.get,
                          put=channel.put, delete=channel.delete, say=lines.append, now=lambda: NOW,
                          said=said), lines


def test_the_kills_drill_steps_disable_the_start_remove_the_permit_and_write_disarmed_killed(ops):
    logic = Logic(_workflow())
    logic.workflow["properties"]["state"] = "Enabled"
    channel = Channel({xc.PERMIT_BLOB: {"drill": "banc-hebdo", "sha256": SHA, "armed_at": NOW.isoformat()},
                       xc.DRILL_BLOB: _armed_pulse()})
    said = {}
    steps, lines = _kill_steps(ops, logic, channel, said)
    for name in ("disable_start", "remove_permit", "disarm"):
        steps[name]()
    assert logic.state == "Disabled" and ("post", "disable") in logic.calls
    assert xc.PERMIT_BLOB not in channel.blobs
    pulse = da.read_pulse(channel.blobs[xc.DRILL_BLOB])
    assert (pulse["state"], pulse["reason"]) == ("disarmed", "killed")
    # What the armed pulse said is kept: the drill, its fingerprint.
    assert (pulse["drill"], pulse["sha256"]) == ("banc-hebdo", SHA)
    assert ops.summary(said) == "drill: scheduled start disabled, permit removed; refused until re-armed"


@pytest.mark.parametrize("logic_id, workflow", [("", None), (LOGIC, None)])
def test_no_scheduled_start_is_said_never_a_disabling(ops, logic_id, workflow):
    """DRL1c not applied (no output), or its Logic App gone (404): « no scheduled start », no POST."""
    logic, channel, said = Logic(workflow), Channel(), {}
    steps, lines = _kill_steps(ops, logic, channel, said, logic_id=logic_id)
    steps["disable_start"]()
    steps["remove_permit"]()
    assert not [c for c in logic.calls if c[0] == "post"]
    assert any("no scheduled start" in line for line in lines)
    summary = ops.summary(said)
    assert "disabled" not in summary and "permit removed" not in summary
    assert summary == "drill: no scheduled start, no permit in the channel; refused until re-armed"


@pytest.mark.parametrize("logic_id, fail", [(LOGIC, "AuthorizationFailed"), ("unreadable", "")])
def test_a_scheduled_start_that_does_not_read_is_a_failure_never_an_absence(ops, logic_id, fail):
    """The Logic App unreadable (403, az login lapsed), or Terraform's state unreadable (the sentinel):
    the kill's step fails, and the kill says it."""
    logic = Logic(_workflow(), fail=fail)
    steps, lines = _kill_steps(ops, logic, Channel(), {}, logic_id=logic_id)
    failures = orodruin.kill(lambda: None, lambda: None, lambda: None, lambda: None,
                             disable_start=steps["disable_start"])
    assert len(failures) == 1 and failures[0].startswith("disable_start:")
    assert not any("no scheduled start" in line for line in lines)


def test_without_a_channel_the_permit_and_the_pulse_are_failures(ops):
    steps, _ = _kill_steps(ops, Logic(None), Channel(), {}, channel_url="")
    with pytest.raises(RuntimeError, match="permit"):
        steps["remove_permit"]()
    with pytest.raises(RuntimeError, match="pulse"):
        steps["disarm"]()


def _drill_kill(kill_script, monkeypatch, capsys, workflow, permit):
    """kill.py's main, its four steps faked away: the drill's three run for real on fakes."""
    logic = Logic(workflow)
    monkeypatch.setattr(kill_script, "az", logic)
    gone = {"permit": permit}

    def delete_drill(name, **kw):
        was, gone["permit"] = gone["permit"], False
        return was
    monkeypatch.setattr(kill_script.drill_ops.xc, "delete_drill", delete_drill)
    monkeypatch.setattr(kill_script.drill_ops, "write_pulse", lambda doc, **kw: None)
    monkeypatch.setattr(kill_script.drill_ops, "disarmed_pulse", lambda reason, **kw: {})

    def fake_kill(*steps, **drill):
        for name in ("disable_start", "remove_permit", "disarm"):
            drill[name]()
        return []
    monkeypatch.setattr(kill_script, "kill", fake_kill)
    code = kill_script.main(["oid-1", "/subscriptions/x/vm", "--subscription", SUB, "--channel", CHANNEL,
                             "--drill-autostart", LOGIC])
    return code, capsys.readouterr().out.strip().splitlines()


def test_the_kill_says_what_its_drill_steps_did_last_never_a_disabling_that_did_not_happen(
        kill_script, monkeypatch, capsys):
    code, out = _drill_kill(kill_script, monkeypatch, capsys, None, False)
    assert code == 0
    assert out[-1] == "drill: no scheduled start, no permit in the channel; refused until re-armed"
    assert "drill: no scheduled start (DRL1c not applied, or gone)" in out
    enabled = _workflow()
    enabled["properties"]["state"] = "Enabled"
    code, out = _drill_kill(kill_script, monkeypatch, capsys, enabled, True)
    assert code == 0 and out[-1] == "drill: scheduled start disabled, permit removed; refused until re-armed"
    # Each step's own line first, the summary after them.
    assert out.index("drill: scheduled start disabled") < out.index("drill: permit removed") < len(out) - 1


# ── The scheduled start of DRL1c: its contract ─────────────────────────────────────

def test_the_scheduled_start_is_read_as_one_weekly_recurrence_in_utc(ops):
    assert ops.autostart_at(_workflow()) == (("tue",), "18:40")
    # DRL2b: its days, one to seven, in the week's order whatever the order ARM gives them.
    assert ops.autostart_at(_workflow(day=["Friday", "Tuesday"])) == (("tue", "fri"), "18:40")
    assert ops.autostart_at(_workflow(day=list(ops._WEEKDAYS))) == (dr.DAYS, "18:40")
    for bad in (_workflow(frequency="Day"), _workflow(interval=2), _workflow(timeZone="Romance Standard Time"),
                _workflow(day=[]), _workflow(day=["Tuesday", "Tuesday"]), _workflow(day=["Tuesday", "Funday"]),
                _workflow(day="tue")):
        with pytest.raises(ValueError):
            ops.autostart_at(bad)
    two = _workflow()
    two["properties"]["definition"]["triggers"]["other"] = {"type": "Request"}
    with pytest.raises(ValueError):
        ops.autostart_at(two)


@pytest.mark.parametrize("day, at, want", [
    ("tue", "19:00", (("tue",), "18:40")),
    ("mon", "00:10", (("sun",), "23:50")),
    # DRL2b: every armed day carried back, never the first alone.
    (("tue", "fri"), "19:00", (("tue", "fri"), "18:40")),
    (("mon", "tue"), "00:10", (("mon", "sun"), "23:50")),
    (("mon", "thu"), "00:05", (("wed", "sun"), "23:45")),
    (dr.DAYS, "00:00", (dr.DAYS, "23:40")),
])
def test_the_scheduled_start_is_the_drills_hour_less_20_min_across_midnight(ops, day, at, want):
    assert ops.expected_at(dr.Schedule(day, at, 6, 1800)) == want


@pytest.mark.parametrize("outputs, want", [
    ("{}", ""),                                                        # DRL1c not applied
    (json.dumps({"public_ip": {"value": "10.0.0.5"}}), ""),
    (json.dumps({"drill_autostart_id": {"value": None}}), ""),
    (json.dumps({"drill_autostart_id": {"value": LOGIC}}), LOGIC),
    (json.dumps({"drill_autostart_id": {"value": "/subscriptions/x/other"}}), "unreadable"),
    (json.dumps({"drill_autostart_id": "nope"}), "unreadable"),
    ("", "unreadable"),                                                # the state did not read
    ("Error: Backend initialization required", "unreadable"),
    ("[]", "unreadable"),
])
def test_terraforms_output_is_read_in_three_cases_never_an_unreadable_state_for_an_absence(ops, outputs, want):
    assert ops.autostart_id(outputs) == want


# ── check: nothing written ─────────────────────────────────────────────────────────

def test_the_dry_check_writes_nothing_on_orodruin_nor_on_azure(ops):
    oro, logic, said = Oro(), Logic(_workflow()), []
    code = ops.check("banc-hebdo", [], oro=oro, oro_run="docker run …", logic_id=LOGIC, run=logic,
                     say=said.append)
    assert code == 0, said
    assert oro.writes == [] and all(m == "get" for m, _ in logic.calls)
    assert any("scheduled start" in s and "✓" in s for s in said)


@pytest.mark.parametrize("workflow, said_", [(None, "apply first"), (_workflow(hour=19, minute=0), "apply first")])
def test_the_dry_check_says_a_scheduled_start_absent_or_at_another_hour(ops, workflow, said_):
    oro, said = Oro(), []
    code = ops.check("banc-hebdo", [], oro=oro, oro_run="", logic_id=LOGIC, run=Logic(workflow), say=said.append)
    assert code == 1 and any(said_ in s for s in said) and oro.writes == []


# ── check: the scheduled start's state, against the arming (DRL1e) ───────────────────

ARMED = {"drill": "banc-hebdo", "sha256": SHA, "targets": ["vm-celebrimbor-gondolin"],
         "armed_at": "2026-11-16T10:00:00+00:00", "image": "abc123 sha256:00"}


def _check(ops, oro, logic, **kw):
    said = []
    code = ops.check("banc-hebdo", [], oro=oro, oro_run="docker run …", logic_id=LOGIC, run=logic, say=said.append,
                     **kw)
    return code, said


def _with_state(state):
    wf = _workflow()
    if state is None:
        del wf["properties"]["state"]
    else:
        wf["properties"]["state"] = state
    return wf


def test_the_check_says_armed_but_scheduled_start_disabled_re_arm(ops):
    """An apply that redeployed the Logic App put it back Disabled: armed.json says armed, and the
    check says it — never « ✓ scheduled start » alone, the missed occurrence seen only at Imladris's
    not_run (DRL1e, M6481, M6482). Nothing written."""
    oro, logic = Oro(armed=ARMED), Logic(_with_state("Disabled"))
    code, said = _check(ops, oro, logic)
    assert code == 1, said
    assert any(s.startswith("✗ armed but scheduled start disabled: re-arm") for s in said), said
    assert oro.writes == [] and all(m == "get" for m, _ in logic.calls)
    # One read of the Logic App: its hour and its state, the same GET.
    assert logic.calls == [("get", "la-orodruin-drill")]


def test_the_check_says_the_scheduled_start_enabled_for_the_armed_drill(ops):
    oro, logic = Oro(armed=ARMED), Logic(_with_state("Enabled"))
    code, said = _check(ops, oro, logic)
    assert code == 0, said
    assert "✓ scheduled start enabled: it wakes Orodruin for the armed drill" in said
    assert not any("re-arm" in s for s in said)


@pytest.mark.parametrize("workflow, fail, why", [
    (_workflow(), "AuthorizationFailed", "AuthorizationFailed"),     # the GET refused: az login, a 403
    (_with_state(None), "", "no properties.state"),                    # read, its state absent
    (_with_state("Suspended"), "", "'Suspended'"),                     # a state that does not wake it
])
def test_an_unreadable_state_against_the_arming_is_said_never_taken_for_enabled(ops, workflow, fail, why):
    """The Logic App unreadable, or its state absent or another than Enabled/Disabled: the check says
    the state does not read, exits 1, and still says the arming and the dry check (DRL1e)."""
    oro, logic = Oro(armed=ARMED), Logic(workflow, fail=fail)
    code, said = _check(ops, oro, logic)
    assert code == 1, said
    line = next(s for s in said if s.startswith("✗ armed but the scheduled start's state does not read"))
    assert why in line and "never taken for enabled" in line
    assert any(s.startswith("✓ arming: banc-hebdo") for s in said)
    assert any("scheduled_drill check" in c for c in oro.commands) and oro.writes == []


def test_the_check_without_an_arming_says_the_state_and_fails_only_on_the_rest(ops):
    """Nothing armed: Disabled is the state the disarming leaves, said; Enabled wakes Orodruin for
    nothing, a warning — neither fails the check."""
    for state, line in (("Disabled", "· scheduled start disabled (nothing armed)"),
                        ("Enabled", "! scheduled start enabled with nothing armed")):
        code, said = _check(ops, Oro(), Logic(_with_state(state)))
        assert code == 0 and any(s.startswith(line) for s in said), said


# ── The shutdown of 23:00 UTC: the arming refuses a drill it would cut (DRL1e) ───────────

@pytest.mark.parametrize("day, at, max_run_s, want", [
    ("tue", "19:00", 1800, ""),          # the shipped drill: ends 19:30, its service by 20:02
    ("tue", "22:30", 1800, "refuse"),    # its budget ends at 23:00 itself
    ("tue", "22:50", 1800, "refuse"),    # ends 23:20
    ("tue", "23:10", 60, "refuse"),      # woken 22:50, shut down at 23:00 before its hour
    ("sun", "22:50", 600, "refuse"),     # across the week's end: Sunday's shutdown
    ("tue", "22:00", 1800, "warn"),      # its budget ends 22:30, its service's bound 23:02
    ("tue", "21:58", 1800, "warn"),      # RuntimeMaxSec, then TimeoutStopSec: 23:00 itself
    ("tue", "21:57", 1800, ""),          # they end 22:59
    ("mon", "00:10", 3600, ""),          # woken Sunday 23:50, after Sunday's shutdown
    ("tue", "23:20", 600, "refuse"),     # woken at 23:00, the shutdown's own minute
    ("tue", "23:30", 3600, ""),          # woken 23:10, after the shutdown; ends 00:30
])
def test_the_shutdown_guard_refuses_a_certain_cut_and_warns_at_the_limit(ops, day, at, max_run_s, want):
    verdict, why = ops.shutdown_guard(dr.Schedule(day, at, 6, max_run_s))
    assert verdict == want, (day, at, max_run_s, why)
    assert (why == "") == (want == "")
    if want:
        assert "23:00 UTC" in why


def _arm_at(ops, at, max_run_s, autostart):
    fp = {**FP, "at": at, "max_run_s": max_run_s, "on_calendar": f"Tue *-*-* {at}:00 UTC"}
    oro, logic, channel = Oro(fp=fp), Logic(_workflow(hour=autostart[0], minute=autostart[1])), Channel()
    code, said = _arm(ops, oro, logic, channel)
    return code, said, oro, logic, channel


def test_the_arming_of_a_drill_that_overruns_23_utc_is_refused_and_writes_nothing(ops):
    """The drill tue 22:50, 30 min: its scheduled start right (22:30), but its budget ends 23:20,
    after Orodruin's shutdown — refused, nothing on Orodruin, nothing in the channel, nothing enabled
    (DRL1e, M6483, M6484)."""
    code, said, oro, logic, channel = _arm_at(ops, "22:50", 1800, (22, 30))
    assert code == 1 and said[-1].endswith("nothing armed"), said
    assert "shutdown of 23:00 UTC" in said[-1] and "would be cut" in said[-1]
    assert oro.writes == [] and channel.blobs == {}
    assert not [c for c in logic.calls if c[0] == "post"]


def test_the_arming_at_the_limit_of_23_utc_warns_and_goes_on(ops):
    """The drill tue 22:00, 30 min: its budget ends 22:30, its service's ceiling after 23:00 — a
    warning said before the steps, and the arming goes on (DRL1e)."""
    code, said, oro, logic, channel = _arm_at(ops, "22:00", 1800, (21, 40))
    assert code == 0, said
    warn = [i for i, s in enumerate(said) if s.startswith("! ")]
    assert len(warn) == 1 and "23:00 UTC" in said[warn[0]] and "may be cut" in said[warn[0]]
    assert warn[0] < min(i for i, s in enumerate(said) if s.startswith("✓ "))
    assert logic.state == "Enabled"


def test_the_check_says_the_shutdown_guard(ops):
    """The check says the same guard, and a refusal fails it."""
    fp = {**FP, "at": "22:50", "max_run_s": 1800}
    said = []
    code = ops.check("banc-hebdo", [], oro=Oro(fp=fp), oro_run="", logic_id=LOGIC,
                     run=Logic(_workflow(hour=22, minute=30)), say=said.append)
    assert code == 1 and any(s.startswith("✗ the drill (tue 22:50 UTC") for s in said), said
    code, said = _check(ops, Oro(), Logic(_workflow()))
    assert code == 0 and "✓ Orodruin's shutdown of 23:00 UTC: the drill ends before it" in said


def test_the_service_s_bound_the_guard_counts_is_the_unit_s_own(ops):
    """The guard counts the service's real bound, read in the unit: RuntimeMaxSec, then
    TimeoutStopSec — systemd's bound on the whole stop, docker's own grace within it (DRL1e)."""
    import re
    service = ops.units(dr.Schedule("tue", "19:00", 6, 1800), "orodruin")[ops.SERVICE]
    runtime = int(re.search(r"^RuntimeMaxSec=(\d+)$", service, re.M).group(1))
    stop = int(re.search(r"^TimeoutStopSec=(\d+)$", service, re.M).group(1))
    grace = int(re.search(r"^ExecStop=.*docker stop --time (\d+) ", service, re.M).group(1))
    assert ops.SERVICE_BOUND_S == runtime + stop == 3720
    assert grace == ops.STOP_S < stop
    # The guard's warning falls at that bound, to the minute: the hour whose bound is 23:00 warns,
    # the minute before it does not.
    last = (23 * 60 * 60 - ops.SERVICE_BOUND_S) // 60
    at = f"{last // 60:02d}:{last % 60:02d}"
    before = f"{(last - 1) // 60:02d}:{(last - 1) % 60:02d}"
    assert ops.shutdown_guard(dr.Schedule("tue", at, 6, 600))[0] == "warn"
    assert ops.shutdown_guard(dr.Schedule("tue", before, 6, 600))[0] == ""


def test_an_armed_drill_whose_enabled_start_is_at_another_hour_never_says_it_enabled(ops):
    """Armed, the Logic App Enabled but at another hour: « apply first » said, never « ✓ scheduled
    start enabled » beside it; the check fails (DRL1e)."""
    wf = _workflow(hour=19, minute=0)
    wf["properties"]["state"] = "Enabled"
    code, said = _check(ops, Oro(armed=ARMED), Logic(wf))
    assert code == 1, said
    assert any(s.startswith("✗ scheduled start:") and "apply first" in s for s in said), said
    assert not any(s.startswith("✓ scheduled start") for s in said), said


# ── arm: refused before anything is written, else each step said ───────────────────

@pytest.mark.parametrize("workflow", [None, _workflow(hour=19, minute=0), _workflow(day="Wednesday"),
                                      _workflow(frequency="Day")])
def test_the_arming_refuses_apply_first_and_writes_nothing(ops, workflow):
    """The Logic App absent, at the drill's own hour, on another day, or not weekly: « apply first »,
    nothing on Orodruin, nothing in the channel, nothing enabled."""
    oro, logic, channel = Oro(), Logic(workflow), Channel()
    code, said = _arm(ops, oro, logic, channel)
    assert code == 1 and any("apply first" in s for s in said) and said[-1].endswith("nothing armed")
    assert oro.writes == [] and channel.blobs == {}
    assert not [c for c in logic.calls if c[0] == "post"]


def test_an_unreadable_scheduled_start_refuses_the_arming(ops):
    oro, channel = Oro(), Channel()
    code, said = _arm(ops, oro, Logic(_workflow(), fail="AuthorizationFailed"), channel)
    assert code == 1 and oro.writes == [] and channel.blobs == {}


def test_the_arming_writes_the_arming_the_units_the_timer_then_the_permit_the_start_and_the_pulse(ops):
    order: list[str] = []
    oro, logic, channel = Oro(order=order), Logic(_workflow()), Channel()
    logic.order = channel.order = order
    code, said = _arm(ops, oro, logic, channel)
    assert code == 0, said
    armed = json.loads(next(v for k, v in oro.files.items() if "armed.json" in k))
    assert da.read_armed(armed)["targets"] == ["vm-celebrimbor-gondolin"] and armed["sha256"] == SHA
    assert any("umask 077" in c for c in oro.commands)
    unit = next(v for k, v in oro.files.items() if "eregion-drill.timer" in k)
    assert "OnCalendar=Tue *-*-* 19:00:00 UTC" in unit and "Persistent=false" in unit
    assert channel.blobs[xc.PERMIT_BLOB] == da.permit_of(armed)
    assert logic.state == "Enabled"
    assert da.read_pulse(channel.blobs[xc.DRILL_BLOB])["state"] == "armed"
    # On Orodruin first, then the operator's writes: the permit, the scheduled start, the pulse.
    writes = [o for o in order if not o.startswith("az get")]
    assert writes.index("put orodruin/drill-permit.json") > max(i for i, o in enumerate(writes) if o.startswith("ssh"))
    assert writes[-3:] == ["put orodruin/drill-permit.json", "az post enable", "put orodruin/drill.json"]


@pytest.mark.parametrize("fails, done", [("systemctl enable", 3), ("permit", 4)])
def test_an_arming_that_fails_midway_says_it_is_partial_and_goes_no_further(ops, fails, done):
    oro = Oro(fail=(fails,) if fails != "permit" else ())
    logic, channel = Logic(_workflow()), Channel(fail_put=fails == "permit")
    code, said = _arm(ops, oro, logic, channel)
    assert code == 1
    assert any("the arming is partial" in s for s in said)
    # The steps done, then the timer stopped (DRL2e).
    assert sum(1 for s in said if s.startswith("✓")) == done + 1 and said[-2].startswith("✓ the timer stopped")
    # Never the scheduled start enabled after a step that failed, nor the timer left running.
    assert logic.state == "Disabled" and oro.timer == "inactive"


# ── DRL2e (#1916): an arming that fails once its file is written stops the timer ──────

def _drl1_armed():
    """DRL1 armed, as the repro of DRL2e: its arming, its timer running, its permit and its pulse in
    the channel, its scheduled start enabled — the Logic App re-applied to tue and fri (DRL2c)."""
    oro = Oro(armed=ARMED, timer="active")
    logic = Logic(_workflow(day=["Tuesday", "Friday"]))
    logic.workflow["properties"]["state"] = "Enabled"
    return oro, logic, _armed_channel()


@pytest.mark.parametrize("fails", ["units", "timer", "permit", "start", "pulse"])
def test_a_re_arming_that_fails_after_its_file_stops_the_timer_and_says_it(ops, fails):
    """Re-arming DRL1 at DAYS=tue,fri AT=19:00, a step failing once armed.json is written: the timer
    stopped whatever it was — the previous arming's included —, said after the failure, then the
    command of the disarming; the steps' order kept, nothing done after the failure."""
    oro, logic, channel = _drl1_armed()
    if fails in ("units", "timer"):
        oro.fail = ("sudo -n tee",) if fails == "units" else ("systemctl enable",)
    elif fails == "permit":
        channel.fail_blob = xc.PERMIT_BLOB
    elif fails == "start":
        logic.fail_post = "AuthorizationFailed"
    else:
        channel.fail_blob = xc.DRILL_BLOB
    old_permit = dict(channel.blobs[xc.PERMIT_BLOB])
    code, said = _arm(ops, oro, logic, channel, rhythm=TUE_FRI)
    assert code == 1
    failed = next(i for i, line in enumerate(said) if line.startswith("✗"))
    assert said[failed + 1] == "✓ the timer stopped (eregion-drill.timer): nothing starts on a partial arming"
    assert said[failed + 2] == "  the arming is partial: make orodruin-drill-disarm, then arm again"
    assert len(said) == failed + 3
    # The fake world: the timer stopped, the new arming on the disk.
    assert oro.timer == "inactive"
    armed = _armed_written(oro)
    assert (armed["days"], armed["at"]) == (["tue", "fri"], "19:00")
    if fails in ("units", "timer", "permit"):
        # The permit left the previous arming's: an image reading this state refuses (permit_mismatch,
        # eregion_core/scheduled_drill.py) — and its timer does not start it anyway.
        assert channel.blobs[xc.PERMIT_BLOB] == old_permit != da.permit_of(da.read_armed(armed))
        assert da.permit_differs(da.read_permit(old_permit), da.read_armed(armed))
        # Nothing done after the failure: the scheduled start as it was, the pulse DRL1's.
        assert not any(c[0] == "post" for c in logic.calls)
        assert channel.blobs[xc.DRILL_BLOB] == _armed_pulse()
    else:
        # The permit the new arming's, the scheduled start maybe enabled: the timer stopped is what
        # keeps the image from playing the state left — it never starts.
        assert channel.blobs[xc.PERMIT_BLOB] == da.permit_of(da.read_armed(armed))


def test_a_timer_that_does_not_stop_is_said_never_hiding_the_first_failure(ops):
    oro, logic, channel = _drl1_armed()
    oro.fail, channel.fail_blob = ("disable --now",), xc.PERMIT_BLOB
    code, said = _arm(ops, oro, logic, channel, rhythm=TUE_FRI)
    assert code == 1
    failures = [line for line in said if line.startswith("✗")]
    assert failures[0].startswith("✗ the permit written (orodruin/drill-permit.json): ")
    assert failures[1] == ("✗ the timer not stopped: the timer: permission denied — make orodruin-drill-disarm "
                           "now")
    assert said[-1] == "  the arming is partial: make orodruin-drill-disarm, then arm again"


def test_an_arming_whose_file_is_not_written_leaves_the_previous_arming_whole(ops):
    """The arming's file not written (written by a rename, never half): the previous arming stands,
    its file, its timer, its permit — the timer never stopped by an arming that changed nothing."""
    oro, logic, channel = _drl1_armed()
    oro.fail = ("umask 077",)
    code, said = _arm(ops, oro, logic, channel, rhythm=TUE_FRI)
    assert code == 1 and said[-2].startswith("✗ the arming written")
    assert oro.timer == "active" and not any("disable --now" in c for c in oro.commands)


@pytest.mark.parametrize("value", ["all", "ALL", "vm-a,all", ""])
def test_targets_all_is_refused_before_anything(ops, value, tmp_path):
    env = {"EREGION_DRILL": "banc-hebdo", "EREGION_DRILL_TARGETS": value, "DRILL_ORO_SSH": "ssh orodruin@10.0.0.5"}
    code = ops.main(["arm"], env=env, cwd=str(tmp_path), here=str(tmp_path))
    assert code == 1


def test_the_arming_is_refused_in_a_lots_session(ops, tmp_path):
    env = {"EREGION_AGENT_SESSION": "1", "EREGION_DRILL": "banc-hebdo", "EREGION_DRILL_TARGETS": "vm-a"}
    assert ops.main(["arm"], env=env, cwd=str(tmp_path), here=str(tmp_path)) == 1


# ── DRL2b (#1910): the rhythm in the arming, DAYS= AT= (docs/design/drill-rythme.md) ──

TUE_FRI = (("tue", "fri"), "19:00")
ARMED_TUE_FRI = {**ARMED, "days": ["tue", "fri"], "at": "19:00"}


def _armed_written(oro):
    return json.loads(next(v for k, v in oro.files.items() if "armed.json" in k))


def _timer_written(oro):
    return next(v for k, v in oro.files.items() if "eregion-drill.timer" in k)


def test_without_days_the_arming_is_drl1_s_as_it_was(ops):
    """Q-R4: no DAYS, no AT — the drill file's rhythm, and every document as DRL1 wrote it: no rhythm
    in the arming, the permit nor the pulse; the same OnCalendar, the same units' descriptions."""
    oro, logic, channel = Oro(), Logic(_workflow()), Channel()
    code, said = _arm(ops, oro, logic, channel)
    assert code == 0, said
    armed = _armed_written(oro)
    assert sorted(armed) == ["armed_at", "drill", "image", "sha256", "targets"]
    assert sorted(channel.blobs[xc.PERMIT_BLOB]) == ["armed_at", "drill", "sha256"]
    assert "rhythm" not in channel.blobs[xc.DRILL_BLOB]
    assert "OnCalendar=Tue *-*-* 19:00:00 UTC\n" in _timer_written(oro)
    assert "Description=Eregion: the drill of the week (DRL1), armed by the operator\n" in _timer_written(oro)
    service = next(v for k, v in oro.files.items() if "eregion-drill.service" in k)
    assert "Description=Eregion: one occurrence of the drill of the week (DRL1)\n" in service
    assert ops.expected_at(ops._schedule(FP)) == ops.expected_at(ops._schedule(FP_DRL1)) == (("tue",), "18:40")
    assert said[-1].startswith("armed: banc-hebdo on vm-celebrimbor-gondolin, tue 19:00 UTC — next "
                               "2026-11-17T19:00")


# What a DAYS-less arming writes at NOW, byte for byte: the sha256 (16 hex) of each document, the drill
# file's fingerprint masked (an edit of banc-hebdo.yaml changes no format). The same five from the
# arming of origin/main before DRL2b (9628a396e^) and from DRL2e's (DRL2e r1).
_DRL1_BYTES = {"armed.json": "46b566b6e19df56d", "eregion-drill.service": "0c5b9e98b88d3718",
               "eregion-drill.timer": "f413a795be45f1c6", xc.PERMIT_BLOB: "f31da85ba352017b",
               xc.DRILL_BLOB: "f55067b79e85bf9a"}


def test_without_days_the_arming_writes_drl1_s_bytes(ops):
    """Q-R4, to the byte: armed.json, the two units, the permit and the pulse as DRL1 wrote them."""
    oro, logic, channel = Oro(), Logic(_workflow()), Channel()
    written, put = {}, channel.put

    def recording(url, headers=None, data=None, timeout=None):
        written[url.split(CHANNEL + "/", 1)[1]] = data
        return put(url, headers=headers, data=data, timeout=timeout)

    channel.put = recording
    code, said = _arm(ops, oro, logic, channel)
    assert code == 0, said
    for command, text in oro.files.items():
        names = [name for name in _DRL1_BYTES if name in command]
        assert names, f"a command writes a file this test does not hold: {command!r}"   # never StopIteration
        written[names[0]] = text
    assert {name: hashlib.sha256((v if isinstance(v, bytes) else v.encode()).replace(SHA.encode(), b"SHA"))
            .hexdigest()[:16] for name, v in written.items()} == _DRL1_BYTES


def test_an_arming_at_tue_fri_writes_its_rhythm_in_the_arming_the_permit_the_timer_and_the_pulse(ops):
    oro, logic, channel = Oro(), Logic(_workflow(day=["Tuesday", "Friday"])), Channel()
    code, said = _arm(ops, oro, logic, channel, rhythm=TUE_FRI)
    assert code == 0, said
    armed = _armed_written(oro)
    assert (armed["days"], armed["at"]) == (["tue", "fri"], "19:00")
    permit = channel.blobs[xc.PERMIT_BLOB]
    assert (permit["days"], permit["at"]) == (["tue", "fri"], "19:00") and "targets" not in permit
    assert "OnCalendar=Tue,Fri *-*-* 19:00:00 UTC\n" in _timer_written(oro)
    pulse = da.read_pulse(channel.blobs[xc.DRILL_BLOB])
    assert pulse["rhythm"] == {"days": ["tue", "fri"], "at": "19:00"}
    assert pulse["next"] == "2026-11-17T19:00:00+00:00"
    assert logic.state == "Enabled"
    assert said[-1].startswith("armed: banc-hebdo on vm-celebrimbor-gondolin, tue,fri 19:00 UTC — next ")
    # Its cost and its permit's margin said: two occurrences of 4 h 20 up, a longest gap of 4 days.
    assert "· cost: Orodruin up ~4 h 20 per occurrence (woken 18:40, shut down at 23:00 UTC), ~8 h 40 a week " \
           "at 2 occurrences" in said
    assert any(s.startswith("· the permit outlives the rhythm: its longest gap (4 days)") for s in said)


def test_an_arming_across_midnight_carries_each_armed_day_back(ops):
    """mon,thu 00:10: Orodruin woken sun and wed 23:50 — never only the first day's eve."""
    oro, logic = Oro(), Logic(_workflow(day=["Wednesday", "Sunday"], hour=23, minute=50))
    code, said = _arm(ops, oro, logic, Channel(), rhythm=(("mon", "thu"), "00:10"))
    assert code == 0, said
    assert "OnCalendar=Mon,Thu *-*-* 00:10:00 UTC\n" in _timer_written(oro)


@pytest.mark.parametrize("workflow, want", [
    (_workflow(), "tue 18:40 UTC, not tue,fri 18:40"),
    (_workflow(day=["Tuesday", "Friday"], hour=19, minute=0), "tue,fri 19:00 UTC, not tue,fri 18:40"),
    (_workflow(day=["Tuesday", "Friday", "Sunday"]), "tue,fri,sun 18:40 UTC, not tue,fri 18:40"),
])
def test_an_arming_whose_start_misses_an_armed_day_says_the_value_to_apply_and_writes_nothing(ops, workflow,
                                                                                               want):
    oro, logic, channel = Oro(), Logic(workflow), Channel()
    code, said = _arm(ops, oro, logic, channel, rhythm=TUE_FRI)
    assert code == 1 and said[-1].endswith("nothing armed")
    assert want in said[-1] and 'apply first, drill_autostart_at = "tue,fri 18:40"' in said[-1]
    assert oro.writes == [] and channel.blobs == {} and logic.state == "Disabled"


def test_an_image_before_drl2a_refuses_a_rhythm_and_arms_without_one_as_before(ops):
    oro, logic, channel = Oro(fp=FP_DRL1), Logic(_workflow(day=["Tuesday", "Friday"])), Channel()
    code, said = _arm(ops, oro, logic, channel, rhythm=TUE_FRI)
    assert code == 1 and "reads no rhythm" in said[-1] and "make orodruin-push" in said[-1]
    assert oro.writes == [] and channel.blobs == {} and not [c for c in logic.calls if c[0] == "post"]
    code, said = _check(ops, Oro(fp=FP_DRL1), Logic(_workflow()), rhythm=TUE_FRI)
    assert code == 1 and any("reads no rhythm" in s for s in said)
    oro, channel = Oro(fp=FP_DRL1), Channel()
    code, said = _arm(ops, oro, Logic(_workflow()), channel)
    assert code == 0, said
    assert sorted(_armed_written(oro)) == ["armed_at", "drill", "image", "sha256", "targets"]


def _image_check(oro):
    return next(c for c in oro.commands if "scheduled_drill check" in c)


def test_the_check_hands_the_arming_s_rhythm_to_the_image_and_says_it(ops):
    oro = Oro(armed=ARMED_TUE_FRI)
    logic = Logic(_workflow(day=["Tuesday", "Friday"]))
    logic.workflow["properties"]["state"] = "Enabled"
    code, said = _check(ops, oro, logic)
    assert code == 0, said
    assert "· rhythm: tue,fri 19:00 UTC (the arming's)" in said
    assert _image_check(oro).endswith(" check banc-hebdo --targets vm-celebrimbor-gondolin --days tue,fri --at 19:00")
    assert oro.writes == []


def test_the_check_judges_the_rhythm_given_before_the_arming_s(ops):
    oro = Oro(armed=ARMED_TUE_FRI)
    code, said = _check(ops, oro, Logic(_workflow(day="Wednesday", hour=6, minute=40)),
                        rhythm=(("wed",), "07:00"))
    assert "· rhythm: wed 07:00 UTC (given: DAYS=, AT=)" in said
    assert _image_check(oro).endswith(" --days wed --at 07:00")
    assert any(s.startswith("✓ scheduled start:") for s in said)


def test_the_check_of_another_drill_than_the_armed_one_takes_none_of_its_rhythm(ops):
    """armed.json holds drill X at tue,fri; the check of banc-hebdo hands no rhythm to the image and
    says the drill file's — never X's rhythm said as "the arming's"."""
    oro = Oro(armed={**ARMED_TUE_FRI, "drill": "another-drill"})
    code, said = _check(ops, oro, Logic(_workflow()))
    assert "· rhythm: tue 19:00 UTC (the drill file's)" in said
    assert not any("(the arming's)" in s for s in said)
    assert "--days" not in _image_check(oro) and "--at" not in _image_check(oro)
    assert code == 1 and oro.writes == []


def test_the_check_without_a_rhythm_hands_none_to_the_image(ops):
    oro = Oro()
    code, said = _check(ops, oro, Logic(_workflow()))
    assert code == 0, said
    assert "· rhythm: tue 19:00 UTC (the drill file's)" in said
    assert "--days" not in _image_check(oro) and "--at" not in _image_check(oro)


@pytest.mark.parametrize("days, at", [("tue", ""), ("", "19:00"), (" ", "19:00")])
def test_days_without_at_or_at_without_days_is_refused_before_anything(ops, monkeypatch, capsys, tmp_path, days,
                                                                       at):
    called = []
    monkeypatch.setattr(ops, "arm", lambda *a, **kw: called.append("arm") or 0)
    monkeypatch.setattr(ops, "check", lambda *a, **kw: called.append("check") or 0)
    for cmd in ("check", "arm"):
        env = {"EREGION_DRILL": "banc-hebdo", "EREGION_DRILL_TARGETS": "vm-a", "DRILL_ORO_SSH": "ssh orodruin@10.0.0.5",
               "EREGION_DRILL_DAYS": days, "EREGION_DRILL_AT": at}
        assert ops.main([cmd], env=env, cwd=str(tmp_path), here=str(tmp_path)) == 1
        err = capsys.readouterr().err
        assert "both, or neither" in err and err.rstrip().endswith("nothing done")
    assert called == []


def _refusal(days: str, at: str) -> str:
    """The image's own reason for a rhythm out of its cap — what the arming must say, word for word."""
    try:
        dr.read_rhythm(da.parse_days(days), at)
    except (da.ArmingRefused, dr.DrillRefused) as e:
        return str(e)
    raise AssertionError(f"{days} {at} is within the cap")


@pytest.mark.parametrize("days, at", [("tue,fri", "24:00"), ("tue,fri", "7:00"), ("tue,funday", "19:00"),
                                      ("tue,tue", "19:00"), ("tuesday", "19:00"), (",", "19:00")])
def test_a_rhythm_out_of_the_image_s_cap_is_refused_with_its_reason_before_anything(ops, monkeypatch, capsys,
                                                                                     tmp_path, days, at):
    called = []
    monkeypatch.setattr(ops, "arm", lambda *a, **kw: called.append("arm") or 0)
    env = {"EREGION_DRILL": "banc-hebdo", "EREGION_DRILL_TARGETS": "vm-a", "DRILL_ORO_SSH": "ssh orodruin@10.0.0.5",
           "EREGION_DRILL_DAYS": days, "EREGION_DRILL_AT": at}
    assert ops.main(["arm"], env=env, cwd=str(tmp_path), here=str(tmp_path)) == 1
    assert capsys.readouterr().err == f"✗ {_refusal(days, at)} — nothing done\n"
    assert called == []


def test_the_command_hands_the_rhythm_and_the_retention_to_the_arming_and_the_check(ops, monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(ops, "arm", lambda *a, **kw: seen.update(arm=kw) or 0)
    monkeypatch.setattr(ops, "check", lambda *a, **kw: seen.update(check=kw) or 0)
    monkeypatch.setattr(ops, "disarm", lambda **kw: seen.update(disarm=kw) or 0)
    env = {"EREGION_DRILL": "banc-hebdo", "EREGION_DRILL_TARGETS": "vm-a", "DRILL_ORO_SSH": "ssh orodruin@10.0.0.5",
           "EREGION_DRILL_DAYS": "Fri, tue", "EREGION_DRILL_AT": "19:00", "DRILL_RETENTION": "9",
           "DRILL_RETENTION_GIVEN": "12"}
    for cmd in ("arm", "check", "disarm"):
        assert ops.main([cmd], env=env, cwd=str(tmp_path), here=str(tmp_path)) == 0
    for cmd in ("arm", "check"):
        assert (seen[cmd]["rhythm"], seen[cmd]["retention"], seen[cmd]["retention_given"]) == (TUE_FRI, "9", "12")
    assert "rhythm" not in seen["disarm"]
    env.pop("EREGION_DRILL_DAYS"), env.pop("EREGION_DRILL_AT")
    ops.main(["arm"], env=env, cwd=str(tmp_path), here=str(tmp_path))
    assert seen["arm"]["rhythm"] is None


# ── DRL2b: the permit against the channel's retention (drill-rythme.md §7.1) ──────────

@pytest.mark.parametrize("outputs, want", [
    ("{}", ""),
    ('{"channel_retention_days": {"value": 9}}', "9"),
    ('{"channel_retention_days": {"value": 30.0}}', "30"),
    ('{"channel_retention_days": {"value": 0}}', "unreadable"),
    ('{"channel_retention_days": {"value": true}}', "unreadable"),
    ('{"channel_retention_days": {"value": "9"}}', "unreadable"),
    ('{"channel_retention_days": {"value": null}}', "unreadable"),
    ('{"channel_retention_days": 9}', "unreadable"),
    ("[]", "unreadable"),
    ("Error: state unreadable", "unreadable"),
])
def test_the_channel_s_retention_is_read_in_three_cases_never_an_unreadable_state_for_an_absence(ops, outputs,
                                                                                                 want):
    assert ops.retention_days(outputs) == want


@pytest.mark.parametrize("days, retention, verdict, said_", [
    (("tue",), "", "", "plus one day is within the channel's retention (8 days; no channel_retention_days"),
    (("tue",), "9", "", "its longest gap (7 days) plus one day is within the channel's retention (9 days)"),
    (("tue",), "8", "", "(8 days)"),
    (("tue",), "7", "refuse", "the permit would expire: the rhythm's longest gap (7 days) plus one day passes"),
    (("tue", "fri"), "5", "", "its longest gap (4 days)"),
    (("tue", "fri"), "4", "refuse", "the rhythm's longest gap (4 days) plus one day passes the channel's "
                                    "retention (4 days)"),
    (dr.DAYS, "2", "", "its longest gap (1 days)"),
    (dr.DAYS, "1", "refuse", "(1 days)"),
    (("tue",), "unreadable", "refuse", "RETENTION=<days> to give it"),
    (("tue",), "x", "refuse", "channel_retention_days='x' is not a number of days"),
    (("tue",), "0", "refuse", "channel_retention_days='0' is not a number of days"),
    (("tue",), "-9", "refuse", "is not a number of days"),
    (("tue",), "²", "refuse", "channel_retention_days='²' is not a number of days"),
])
def test_the_retention_guard_refuses_a_rhythm_whose_permit_would_expire(ops, days, retention, verdict, said_):
    got, said = ops.retention_guard(dr.Schedule(days, "19:00", 6, 1800), retention)
    assert got == verdict and said_ in said, said


@pytest.mark.parametrize("retention, given, verdict, said_", [
    # The output read: it is judged, RETENTION= said not taken (DRL2e).
    ("7", "999999999999999999", "refuse", "retention (7 days; RETENTION=999999999999999999 not taken: "
                                          "Terraform's state read, its output is judged"),
    ("9", "1", "", "retention (9 days; RETENTION=1 not taken"),
    ("9", "9", "", "retention (9 days)"),
    ("", "99", "", "retention (8 days; no channel_retention_days in Terraform's outputs (a module applied "
                   "before DRL2b): its floor; RETENTION=99 not taken"),
    # The state unreadable: RETENTION= taken, and said.
    ("unreadable", "9", "", "retention (9 days; given by RETENTION=, Terraform's state unreadable)"),
    ("unreadable", "7", "refuse", "retention (7 days; given by RETENTION="),
    ("unreadable", "", "refuse", "RETENTION=<days> to give it"),
    ("unreadable", "0", "refuse", "RETENTION='0' is not a number of days"),
    ("unreadable", "x", "refuse", "RETENTION='x' is not a number of days"),
])
def test_the_retention_is_terraform_s_output_first_retention_given_only_when_the_state_does_not_read(
        ops, retention, given, verdict, said_):
    got, said = ops.retention_guard(dr.Schedule(("tue",), "19:00", 6, 1800), retention, given)
    assert got == verdict and said_ in said, said


@pytest.mark.parametrize("digit", ["²", "١٢", "９", "1²"])
def test_a_retention_in_digits_out_of_ascii_is_refused_as_zero_never_an_exception(ops, digit):
    sched = dr.Schedule(("tue",), "19:00", 6, 1800)
    zero = ops.retention_guard(sched, "unreadable", "0")
    got = ops.retention_guard(sched, "unreadable", digit)
    assert got == (zero[0], zero[1].replace("'0'", repr(digit)))


def test_an_arming_given_a_retention_out_of_ascii_is_refused_and_writes_nothing(ops):
    oro, logic, channel = Oro(), Logic(_workflow()), Channel()
    code, said = _arm(ops, oro, logic, channel, retention="unreadable", retention_given="²")
    assert code == 1 and said[-1] == "✗ RETENTION='²' is not a number of days — nothing armed"
    assert oro.writes == [] and channel.blobs == {}


def test_an_arming_with_the_output_at_7_days_and_retention_far_above_is_refused(ops):
    """The repro of DRL2e: the output 7 days, RETENTION=999999999999999999, a weekly rhythm — before,
    RETENTION= replaced the output and armed a permit the channel would delete."""
    oro, logic, channel = Oro(), Logic(_workflow()), Channel()
    code, said = _arm(ops, oro, logic, channel, retention="7", retention_given="999999999999999999")
    assert code == 1 and said[-1].startswith("✗ the permit would expire")
    assert "RETENTION=999999999999999999 not taken" in said[-1]
    assert oro.writes == [] and channel.blobs == {} and logic.state == "Disabled"


def test_an_arming_whose_permit_would_expire_is_refused_and_writes_nothing(ops):
    oro, logic, channel = Oro(), Logic(_workflow()), Channel()
    code, said = _arm(ops, oro, logic, channel, retention="7")
    assert code == 1 and said[-1].startswith("✗ the permit would expire") and said[-1].endswith("nothing armed")
    assert oro.writes == [] and channel.blobs == {} and logic.state == "Disabled"


def test_the_check_with_the_retention_unreadable_fails_and_says_it(ops):
    oro = Oro()
    code, said = _check(ops, oro, Logic(_workflow()), retention="unreadable")
    assert code == 1 and any(s.startswith("✗ the channel's retention unreadable") for s in said)
    assert oro.writes == []


@pytest.mark.parametrize("days, at, want", [
    (("tue",), "19:00", "~4 h 20 per occurrence (woken 18:40, shut down at 23:00 UTC), ~4 h 20 a week at 1 occurrence"),
    (("tue",), "09:00", "~14 h 20 per occurrence (woken 08:40, shut down at 23:00 UTC), ~14 h 20 a week"),
    (("tue", "fri"), "19:00", "~4 h 20 per occurrence (woken 18:40, shut down at 23:00 UTC), ~8 h 40 a week at 2 "
                              "occurrences"),
    (("mon",), "00:10", "~23 h 10 per occurrence (woken 23:50, shut down at 23:00 UTC)"),
])
def test_the_cost_of_a_rhythm_is_said_from_the_wake_to_the_shutdown(ops, days, at, want):
    assert want in ops.cost_line(dr.Schedule(days, at, 6, 1800))


# ── disarm: each step said, exit 1 if one fails ─────────────────────────────────────

def _armed_channel():
    return Channel({xc.PERMIT_BLOB: {"drill": "banc-hebdo", "sha256": SHA, "armed_at": NOW.isoformat()},
                    xc.DRILL_BLOB: _armed_pulse()})


def test_the_disarming_does_and_says_each_of_its_steps(ops):
    oro, logic, channel = Oro(), Logic(_workflow()), _armed_channel()
    logic.workflow["properties"]["state"] = "Enabled"
    code, said = _disarm(ops, oro, logic, channel)
    assert code == 0 and said[-1] == "disarmed"
    assert any("systemctl disable --now eregion-drill.timer" in c for c in oro.commands)
    assert any(c.startswith("rm -f drill/armed.json") for c in oro.commands)
    assert xc.PERMIT_BLOB not in channel.blobs and logic.state == "Disabled"
    pulse = da.read_pulse(channel.blobs[xc.DRILL_BLOB])
    assert (pulse["state"], pulse["reason"]) == ("disarmed", "operator")
    for what in ("the timer disabled", "the arming removed", "the permit: permit removed",
                 "the scheduled start: scheduled start disabled", "the pulse"):
        assert any(s.startswith(f"✓ {what}") for s in said), (what, said)


@pytest.mark.parametrize("fails", ["systemctl", "rm -f drill/armed.json", "logic", "pulse"])
def test_a_step_of_the_disarming_that_fails_exits_1_and_the_others_are_still_done(ops, fails):
    oro = Oro(fail=(fails,) if fails not in ("logic", "pulse") else ())
    logic = Logic(_workflow(), fail="AuthorizationFailed" if fails == "logic" else "")
    channel = _armed_channel()
    channel.fail_put = fails == "pulse"
    code, said = _disarm(ops, oro, logic, channel)
    assert code == 1 and "INCOMPLETE" in said[-1]
    assert sum(1 for s in said if s.startswith("✗")) == 2   # the step, and the summary
    assert xc.PERMIT_BLOB not in channel.blobs      # the permit removed whatever failed


def test_the_disarming_without_a_scheduled_start_says_so_and_succeeds(ops):
    code, said = _disarm(ops, Oro(), Logic(None), _armed_channel())
    assert code == 0 and any("no scheduled start" in s for s in said)


def test_the_disarming_with_terraforms_state_unreadable_fails_never_no_scheduled_start(ops):
    code, said = _disarm(ops, Oro(), Logic(_workflow()), _armed_channel(), logic_id="unreadable")
    assert code == 1 and not any("no scheduled start" in s for s in said)


def test_the_disarming_without_orodruin_still_removes_the_permit_and_the_start_and_says_what_it_missed(ops):
    logic, channel = Logic(_workflow()), _armed_channel()
    logic.workflow["properties"]["state"] = "Enabled"
    code, said = _disarm(ops, None, logic, channel, unreached="no address: Orodruin stopped")
    assert code == 1
    assert xc.PERMIT_BLOB not in channel.blobs and logic.state == "Disabled"
    missed = [s for s in said if s.startswith("✗ the timer") or s.startswith("✗ the arming")]
    assert len(missed) == 2 and all("Orodruin not reached (no address: Orodruin stopped)" in s for s in missed)


def test_the_disarming_by_its_command_goes_on_without_an_address(ops, monkeypatch, tmp_path):
    seen = {}

    def disarm(**kw):
        seen.update(kw)
        return 1
    monkeypatch.setattr(ops, "disarm", disarm)
    env = {"DRILL_ORO_SSH": "ssh -o X=y orodruin@", "DRILL_AUTOSTART": LOGIC, "DRILL_CHANNEL": CHANNEL}
    assert ops.main(["disarm"], env=env, cwd=str(tmp_path), here=str(tmp_path)) == 1
    assert seen["oro"] is None and "no address" in seen["unreached"]
    env = {"DRILL_ORO_SSH": "ssh orodruin@10.0.0.5", "DRILL_ORO_UNREACHED": "its host key not verified"}
    ops.main(["disarm"], env=env, cwd=str(tmp_path), here=str(tmp_path))
    assert seen["oro"] is None and seen["unreached"] == "its host key not verified"
    # The arming and the check never go on without Orodruin.
    for cmd in ("check", "arm"):
        env = {"DRILL_ORO_SSH": "ssh orodruin@", "EREGION_DRILL": "banc-hebdo", "EREGION_DRILL_TARGETS": "vm-a"}
        assert ops.main([cmd], env=env, cwd=str(tmp_path), here=str(tmp_path)) == 1


@pytest.mark.parametrize("env_drill", [
    {"EREGION_DRILL_TARGETS": "all"},
    {"EREGION_DRILL_TARGETS": "vm-a,all"},
    {"EREGION_DRILL": "Not a name!"},
    {"EREGION_DRILL": "../x", "EREGION_DRILL_TARGETS": "ALL", "EREGION_DRILL_DAYS": "funday",
     "EREGION_DRILL_AT": "25:00"},
])
def test_the_disarming_by_its_command_reads_neither_drill_nor_targets_and_disarms_whole(ops, monkeypatch,
                                                                                         tmp_path, env_drill):
    """DRL2e: TARGETS=all, a DRILL= that is no name — nothing the disarming does not use stops it.
    The oracle, the fake world: the permit removed, the scheduled start disabled, the timer stopped."""
    oro, logic, channel = _drl1_armed()
    said: list[str] = []
    real = ops.disarm

    def disarm(**kw):
        assert kw["oro"] is not None
        return real(oro=oro, logic_id=kw["logic_id"], channel=kw["channel"], unreached=kw["unreached"], run=logic,
                    credential=CRED, get=channel.get, put=channel.put, delete=channel.delete, now=lambda: NOW,
                    say=said.append)
    monkeypatch.setattr(ops, "disarm", disarm)
    env = {"DRILL_ORO_SSH": "ssh orodruin@10.0.0.5", "DRILL_AUTOSTART": LOGIC, "DRILL_CHANNEL": CHANNEL,
           **env_drill}
    assert ops.main(["disarm"], env=env, cwd=str(tmp_path), here=str(tmp_path)) == 0, said
    assert said[-1] == "disarmed"
    assert xc.PERMIT_BLOB not in channel.blobs and logic.state == "Disabled" and oro.timer == "inactive"
    assert any(c.startswith("rm -f drill/armed.json") for c in oro.commands)


# ── The Makefile: the scheduled start read from Terraform, the disarming without Orodruin ──

def _fake_bin(tmp_path, terraform: str):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    tf = bindir / "terraform"
    tf.write_text("#!/bin/sh\n" + terraform)
    tf.chmod(0o755)
    return bindir


@needs_make
@pytest.mark.parametrize("terraform, want", [
    ('case "$*" in *-json*) echo "{}";; *) exit 1;; esac\n', '--drill-autostart ""'),
    ('case "$*" in *-json*) echo \'{"drill_autostart_id": {"value": "' + LOGIC + '"}}\';; *) exit 1;; esac\n',
     f'--drill-autostart "{LOGIC}"'),
    ("echo 'Error: state unreadable' >&2; exit 1\n", '--drill-autostart "unreadable"'),
])
def test_the_kill_reads_the_scheduled_start_in_three_cases_never_an_unreadable_state_for_none(
        tmp_path, terraform, want):
    bindir = _fake_bin(tmp_path, terraform)
    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path)}
    res = subprocess.run(["make", "-n", "-s", "--no-print-directory", "-C", str(ROOT), "orodruin-kill",
                          f"PYTHON={sys.executable}"], capture_output=True, text=True, env=env, timeout=60)
    assert res.returncode == 0, res.stderr
    assert want in res.stdout


@needs_make
def test_the_disarming_target_runs_without_orodruin_and_says_why(tmp_path):
    bindir = _fake_bin(tmp_path, 'case "$*" in *-json*) echo "{}";; *) exit 1;; esac\n')
    log = tmp_path / "python.log"
    fake_py = bindir / "python"
    fake_py.write_text(f"#!/bin/sh\nprintf '%s|%s\\n' \"$*\" \"$DRILL_ORO_UNREACHED\" >> {log}\n")
    fake_py.chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path)}
    res = subprocess.run(["make", "-s", "--no-print-directory", "-C", str(ROOT), "orodruin-drill-disarm",
                          f"PYTHON={fake_py}"], capture_output=True, text=True, env=env, timeout=60)
    assert res.returncode == 0, res.stderr
    lines = log.read_text().splitlines()
    assert lines[-1].startswith("infra/orodruin/drill_ops.py disarm|no address")


def _make_drill(tmp_path, target, *args, environ=None, makefile=None):
    """``make <target>`` with a fake terraform (its outputs: none) and a fake python that logs what it
    is handed; orodruin-known assumed done (-o: no host key read). ``makefile``: a copy read in its
    place (-f), from the repository's root all the same."""
    bindir = _fake_bin(tmp_path, 'case "$*" in *-json*) echo "{}";; *) exit 1;; esac\n')
    log = tmp_path / "python.log"
    fake_py = bindir / "python"
    handed = ("EREGION_DRILL_DAYS", "EREGION_DRILL_AT", "DRILL_RETENTION", "DRILL_RETENTION_GIVEN",
              "EREGION_DRILL", "EREGION_DRILL_TARGETS")
    fake_py.write_text("#!/bin/sh\nprintf '%s" + "|%s" * len(handed) + "\\n' \"$*\" "
                       + " ".join(f'"${v}"' for v in handed) + f" >> {log}\n")
    fake_py.chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path),
           **(environ or {})}
    # The test's own make (make test) hands none of its MAKEFLAGS, MAKELEVEL: a make typed in a shell.
    for var in ("DAYS", "AT", "RETENTION", "DRILL", "TARGETS", "MAKEFLAGS", "GNUMAKEFLAGS", "MAKELEVEL", "MFLAGS",
                *handed):
        if var not in (environ or {}):
            env.pop(var, None)
    res = subprocess.run(["make", "-s", "--no-print-directory", "-o", "orodruin-known", "-C", str(ROOT),
                          *(["-f", str(makefile)] if makefile else []), target, f"PYTHON={fake_py}", *args],
                         capture_output=True, text=True, env=env, timeout=60)
    lines = log.read_text().splitlines() if log.exists() else []
    return res, [ln for ln in lines if ln.startswith(f"infra/orodruin/drill_ops.py {target.split('-')[-1]}|")]


# MKI1's two head blocks, one after the other: the refusal of a MAKEFLAGS or GNUMAKEFLAGS given on the
# command line (r1), then the refusal of make -i; each its ifneq, its $(error), its endif (whatever origin
# or part of MAKEFLAGS it reads).
_MKI1_HEAD = re.compile(
    r"(?m)^ifneq \(,\$\(findstring command line,[^\n]*\n\$\(error MAKEFLAGS or GNUMAKEFLAGS given on the command "
    r"line [^\n]*\nendif\n"
    r"ifneq \(,\$\(findstring i,[^\n]*\n\$\(error make -i [^\n]*\nendif\n")


# MKI2's head block, first in the Makefile: the refusal of --eval (or -E), typed or exported, before MKI1's.
_MKI2_HEAD = re.compile(
    r"(?m)^ifneq \(,\$\(filter-out undefined,\$\(origin -\*-eval-flags-\*-\)\)[^\n]*\n"
    r"\$\(error make --eval [^\n]*\nendif\n")


def _without_mki2(tmp_path) -> Path:
    """A copy of the Makefile without its refusal of --eval (MKI2), which comes before anything: the drill's
    guard of origin, which refuses --eval too (DRL2f r1), measured alone, the defence in depth should the head
    change one day. Its form changed: this fails loudly, never a copy with the block left."""
    text, n = _MKI2_HEAD.subn("", _makefile(), count=1)
    assert n == 1, "MKI2's head block not found in the Makefile"
    assert "$(error make --eval" not in text, "MKI2's head block left"
    copy = tmp_path / "Makefile.without-mki2"
    copy.write_text(text, encoding="utf-8")
    return copy


def _without_mki1(tmp_path) -> Path:
    """A copy of the Makefile without its two head blocks (MKI1), which refuse -i, and a MAKEFLAGS given on
    the command line, before anything runs: DRL2g's one shell — the guard and the call — measured alone under
    -i, the defence in depth should the head change one day (M5396, M5397 caught there). Read from the
    repository's root all the same. Their form changed: this fails loudly, never a copy with a head left."""
    text, n = _MKI1_HEAD.subn("", _makefile(), count=1)
    assert n == 1, "MKI1's two head blocks not found, one after the other, in the Makefile"
    assert "$(error MAKEFLAGS or GNUMAKEFLAGS" not in text and "$(error make -i" not in text, "a head block left"
    copy = tmp_path / "Makefile.without-mki1"
    copy.write_text(text, encoding="utf-8")
    return copy


@needs_make
@pytest.mark.parametrize("target", ["orodruin-drill-check", "orodruin-drill-arm"])
def test_days_at_and_retention_reach_the_check_and_the_arming_from_the_command_line(tmp_path, target):
    res, ran = _make_drill(tmp_path, target, "DRILL=banc-hebdo", "TARGETS=vm-a", "DAYS=tue,fri", "AT=19:00",
                           "RETENTION=9")
    assert res.returncode == 0, res.stderr
    # RETENTION= handed apart from Terraform's output, never in its place (DRL2e).
    assert [r.split("|", 1)[1] for r in ran] == ["tue,fri|19:00||9|banc-hebdo|vm-a"]
    # Without them: none handed, the retention read from Terraform's outputs (none: "", the floor).
    bare = tmp_path / "bare"
    bare.mkdir()
    res, ran = _make_drill(bare, target, "DRILL=banc-hebdo", "TARGETS=vm-a")
    assert res.returncode == 0, res.stderr
    assert [r.split("|", 1)[1] for r in ran] == ["||||banc-hebdo|vm-a"]


@needs_make
@pytest.mark.parametrize("target", ["orodruin-drill-check", "orodruin-drill-arm"])
@pytest.mark.parametrize("var, value", [("DAYS", "tue,fri"), ("AT", "19:00"), ("RETENTION", "99")])
def test_days_at_and_retention_from_the_environment_do_nothing(tmp_path, target, var, value):
    res, ran = _make_drill(tmp_path, target, "DRILL=banc-hebdo", "TARGETS=vm-a", environ={var: value})
    assert res.returncode != 0 and ran == []
    assert "comes from the environment: nothing done" in res.stderr
    assert "TARGETS=VM_NAME" in res.stderr and "<vm>" not in res.stderr


@needs_make
@pytest.mark.parametrize("var, value", [("DAYS", "tue,fri"), ("AT", "19:00"), ("RETENTION", "99")])
def test_days_at_or_retention_in_the_environment_never_stop_the_disarming(tmp_path, var, value):
    """The disarming reads none of them: an AT exported in the shell never keeps the drill armed (r1)."""
    res, ran = _make_drill(tmp_path, "orodruin-drill-disarm", "DRILL=banc-hebdo", "TARGETS=vm-a",
                           environ={var: value})
    assert res.returncode == 0, res.stderr
    # The guard's own words, in English since DRL2e: this assertion bites on them.
    assert len(ran) == 1 and "nothing done" not in res.stderr and "environment" not in res.stderr


@needs_make
@pytest.mark.parametrize("args, environ", [
    (("TARGETS=all",), {}),
    (("DRILL=Not a name!",), {}),
    ((), {"DRILL": "banc-hebdo"}),
    ((), {"TARGETS": "vm-a"}),
    ((), {"DRILL": "banc-hebdo", "TARGETS": "all", "DAYS": "tue,fri", "AT": "19:00", "RETENTION": "99"}),
    ((), {"MAKEFLAGS": "-- DRILL=banc-hebdo TARGETS=all DAYS=tue,fri AT=19:00 RETENTION=99"}),
])
def test_the_disarming_target_reads_neither_drill_nor_targets_and_nothing_stops_it(tmp_path, args, environ):
    """DRL2e: the disarming reads none of DRILL, TARGETS, DAYS, AT, RETENTION — none of them, given or
    exported, keeps the drill armed; and none is handed to it."""
    res, ran = _make_drill(tmp_path, "orodruin-drill-disarm", *args, environ=environ)
    assert res.returncode == 0, res.stderr
    assert "nothing done" not in res.stderr and "environment" not in res.stderr
    # The fake python's log: EREGION_DRILL, _TARGETS, _DAYS, _AT, the retention — every one empty.
    assert ran == ["infra/orodruin/drill_ops.py disarm||||||"]


# ── DRL2e: MAKEFLAGS exported, the check's and the arming's variables refused ─────────

@needs_make
@pytest.mark.parametrize("target", ["orodruin-drill-check", "orodruin-drill-arm"])
@pytest.mark.parametrize("var, makeflags", [
    ("MAKEFLAGS", "-- DAYS=tue,fri AT=19:00 RETENTION=99"), ("MAKEFLAGS", "DRILL=banc-hebdo"),
    ("MAKEFLAGS", "-- TARGETS=vm-b"), ("MAKEFLAGS", "s -- AT=19:00"), ("MAKEFLAGS", "RETENTION:=99"),
    ("GNUMAKEFLAGS", "DAYS=tue,fri AT=19:00"),
    # DRL2f: the names the Makefile hands drill_ops.py, which a command-line assignment overrides
    # (EREGION_DRILL_*, DRILL_RETENTION* — the one path that set a value before the retention's output —
    # and the ORO_DRILL_* they are read from).
    ("MAKEFLAGS", "EREGION_DRILL_DAYS=tue,fri EREGION_DRILL_AT=19:00"),
    ("MAKEFLAGS", "DRILL_RETENTION=999 DRILL_RETENTION_GIVEN="), ("MAKEFLAGS", "-- EREGION_DRILL_TARGETS=all"),
    ("MAKEFLAGS", "ORO_DRILL_RETENTION=999"), ("GNUMAKEFLAGS", "EREGION_DRILL_DAYS=tue,fri EREGION_DRILL_AT=19:00"),
    ("GNUMAKEFLAGS", "s -- DRILL_RETENTION:=999"),
    # DRL2f r1: the guard itself, its MAKELEVEL, the command and Terraform's output — every assignment.
    ("MAKEFLAGS", "ORO_DRILL_ORIGIN=: DRILL_RETENTION=999"), ("GNUMAKEFLAGS", "ORO_DRILL_ORIGIN=: DRILL_RETENTION=999"),
    ("MAKEFLAGS", "-- ORO_DRILL_ORIGIN=true EREGION_DRILL_DAYS=tue,fri"),
    ("GNUMAKEFLAGS", "-- ORO_DRILL_ORIGIN=true EREGION_DRILL_DAYS=tue,fri"),
    ("MAKEFLAGS", "MAKELEVEL=1 DRILL_RETENTION=999"), ("GNUMAKEFLAGS", "-- MAKELEVEL=1 EREGION_DRILL_DAYS=tue,fri"),
    ("MAKEFLAGS", "-- ORO_TF=true"), ("GNUMAKEFLAGS", "SHELL=/bin/sh"), ("MAKEFLAGS", "DRILL_VMS=vm-a"),
    # DRL2f r2: a name ending in an escaped blank — make reads NAME\ =value as NAME's assignment, its
    # words NAME\ and =value; the second one starts with its =.
    ("MAKEFLAGS", "DRILL_RETENTION\\ =999"), ("GNUMAKEFLAGS", "-- EREGION_DRILL_TARGETS\\ =vm-b"),
    ("MAKEFLAGS", "-- DAYS\\ =mon"), ("MAKEFLAGS", "DRILL_RETENTION\\\t=999"),
    ("GNUMAKEFLAGS", "s -- EREGION_DRILL_DAYS\\ :=mon"),
    # DRL2f r3: a newline — the guard read line by line and missed what follows it (make splits on the
    # blank after it, never on the newline); it now reads it as a blank. Nothing before it but the
    # newline: a word there (a goal after --, a flag cluster holding the newline) stops make 4.4 before
    # the guard, make 4.3 ignores it (the CI's runner has 4.4, a workstation may have 4.3). A $(…) in
    # the name, cut by escaped blanks so the word holding the = starts with a dash.
    ("MAKEFLAGS", "\n\tEREGION_DRILL_TARGETS=vm-b"), ("GNUMAKEFLAGS", "\n DAYS=mon"),
    ("MAKEFLAGS", "-- DRILL_RETENTION$(firstword\\ \\ -)=999"),
])
def test_days_at_and_retention_in_an_exported_makeflags_do_nothing(tmp_path, target, var, makeflags):
    """A MAKEFLAGS, or a GNUMAKEFLAGS (GNU Make reads both), exported in a shell hands its assignments
    as typed ($(origin): command line), before the Makefile's own: the guard reads the environment make
    received, and refuses before anything an assignment there — the public names, the internal ones the
    Makefile hands drill_ops.py, the guard's own name and MAKELEVEL (DRL2f), DRILL_VMS a prudent refusal."""
    res, ran = _make_drill(tmp_path, target, "DRILL=banc-hebdo", "TARGETS=vm-a", environ={var: makeflags})
    assert res.returncode != 0 and ran == [], res.stderr
    assert "in an exported MAKEFLAGS or GNUMAKEFLAGS: nothing done" in res.stderr
    assert "TARGETS=VM_NAME" in res.stderr


@needs_make
@pytest.mark.parametrize("target", ["orodruin-drill-check", "orodruin-drill-arm"])
@pytest.mark.parametrize("args, environ", [
    ((), {"MAKEFLAGS": "e", "ORO_DRILL_RETENTION": "999"}), ((), {"GNUMAKEFLAGS": "-e", "ORO_TF": "true"}),
    (("-e",), {"DRILL_RETENTION": "999"}),
    ((), {"MAKEFLAGS": "--eval=ORO_DRILL_ORIGIN:=:"}), ((), {"GNUMAKEFLAGS": "-E override\\ DRILL_RETENTION:=999"}),
    (("--eval=ORO_DRILL_ORIGIN:=:",), {}),
])
def test_make_e_and_eval_put_nothing_before_the_makefiles_own(tmp_path, target, args, environ):
    """DRL2f r1: -e hands the environment before the Makefile's values, --eval adds Makefile text: either
    one, exported or typed, is refused before anything. Since MKI2 the Makefile's head refuses --eval
    before the guard is ever read (tests/unit/test_make_ignore.py): measured here on a copy without that
    block, the guard alone."""
    res, ran = _make_drill(tmp_path, target, *args, "DRILL=banc-hebdo", "TARGETS=vm-a", environ=environ,
                           makefile=_without_mki2(tmp_path))
    assert res.returncode != 0 and ran == [], res.stderr
    assert "make -e or --eval would put other values before the Makefile's own: nothing done" in res.stderr


@needs_make
@pytest.mark.parametrize("target", ["orodruin-drill-check", "orodruin-drill-arm"])
def test_the_guard_is_not_replaced_from_the_command_line(tmp_path, target):
    """DRL2f r1: the guard is an override — ORO_DRILL_ORIGIN= typed leaves it whole, a DAYS exported in
    the shell still refused; typed alongside DAYS and AT on the command line, the call goes on."""
    res, ran = _make_drill(tmp_path, target, "ORO_DRILL_ORIGIN=:", "DRILL=banc-hebdo", "TARGETS=vm-a",
                           environ={"DAYS": "tue,fri", "AT": "19:00"})
    assert res.returncode != 0 and ran == [], res.stderr
    assert "comes from the environment: nothing done" in res.stderr
    here = tmp_path / "typed"
    here.mkdir()
    res, ran = _make_drill(here, target, "ORO_DRILL_ORIGIN=:", "DRILL=banc-hebdo", "TARGETS=vm-a", "DAYS=tue,fri",
                           "AT=19:00")
    assert res.returncode == 0 and ran == [f"infra/orodruin/drill_ops.py {target.split('-')[-1]}|tue,fri|19:00"
                                           "|||banc-hebdo|vm-a"], res.stderr


@needs_make
@pytest.mark.parametrize("target", ["orodruin-drill-check", "orodruin-drill-arm"])
def test_a_makeflags_of_flags_alone_a_sub_make_and_a_dry_make_go_on(tmp_path, target):
    """The guard never stands in a legitimate call's way: flags alone in MAKEFLAGS (-s, -j2), a make
    called by another make (its MAKEFLAGS its parent's), make -n (nothing run), make -C."""
    for i, environ in enumerate(({"MAKEFLAGS": "s"}, {"MAKEFLAGS": "-j2 --no-print-directory"},
                                 {"MAKEFLAGS": "-- DAYS=tue,fri AT=19:00", "MAKELEVEL": "1"})):
        here = tmp_path / str(i)
        here.mkdir()
        res, ran = _make_drill(here, target, "DRILL=banc-hebdo", "TARGETS=vm-a", environ=environ)
        assert res.returncode == 0 and len(ran) == 1, (environ, res.stderr)
    dry = tmp_path / "dry"
    dry.mkdir()
    res, ran = _make_drill(dry, target, "-n", "DRILL=banc-hebdo", "TARGETS=vm-a", "DAYS=tue,fri", "AT=19:00")
    assert res.returncode == 0 and ran == [], res.stderr
    assert "drill_ops.py " in res.stdout


# ── DRL2g: make -i ignores a recipe line's error — the guard and the call, one shell ─────────
#
# Under -i (typed, or an i in an exported MAKEFLAGS or GNUMAKEFLAGS), make ignores the error of a recipe
# line and runs the next one: the guard's exit 1 on a line of its own, drill_ops.py ran with the values it
# refused. The oracle is the fake python's log and the guard's words; never the exit code (-i exits 0).
# The assignment in MAKEFLAGS after its "--": a form make 4.3 and make 4.4.1 both read (4.4 makes a goal of
# a word that is no assignment, and refuses an invalid option from the environment).
# Since MKI1, the Makefile refuses -i at its head, before anything (tests/unit/test_make_ignore.py): the
# tests under -i below run on a copy without that head (_without_mki1), DRL2g's one shell measured alone.
_IGNORE = {
    "typed": (("-i",), {}),
    "MAKEFLAGS": ((), {"MAKEFLAGS": "i"}),
    "GNUMAKEFLAGS": ((), {"GNUMAKEFLAGS": "i"}),
}
_ORIGIN_SAID = "comes from the environment: nothing done"
_FLAGS_SAID = "in an exported MAKEFLAGS or GNUMAKEFLAGS: nothing done"


@needs_make
@pytest.mark.parametrize("ignore", sorted(_IGNORE))
@pytest.mark.parametrize("target, case", [
    ("orodruin-drill-check", "days_exported"), ("orodruin-drill-arm", "days_exported"),
    ("orodruin-drill-check", "assignment_in_makeflags"), ("orodruin-drill-arm", "assignment_in_makeflags"),
    ("orodruin-drill-arm", "arming_without_targets"),       # the check needs no TARGETS
])
def test_under_make_i_a_refused_check_or_arming_never_reaches_drill_ops(tmp_path, target, ignore, case):
    """On the Makefile without MKI1's head: the guard's refusal stops the call in its own shell."""
    flags, environ = _IGNORE[ignore]
    args = ("DRILL=banc-hebdo", "TARGETS=vm-a")
    if case == "days_exported":
        environ, said = {**environ, "DAYS": "tue,fri"}, _ORIGIN_SAID
    elif case == "assignment_in_makeflags":
        var = "GNUMAKEFLAGS" if ignore == "GNUMAKEFLAGS" else "MAKEFLAGS"
        environ = {**environ, var: f"{environ.get(var, '')} -- EREGION_DRILL_TARGETS=vm-b".lstrip()}
        said = _FLAGS_SAID
    else:
        args, said = ("DRILL=banc-hebdo",), "TARGETS=VM_NAME[,VM_NAME…] required (never all): nothing armed"
    res, ran = _make_drill(tmp_path, target, *flags, *args, environ=environ, makefile=_without_mki1(tmp_path))
    assert ran == [], (ran, res.stderr)
    assert said in res.stderr, res.stderr


@needs_make
@pytest.mark.parametrize("target", ["orodruin-drill-check", "orodruin-drill-arm"])
@pytest.mark.parametrize("flags, environ, without_head", [
    (("-i",), {}, True), ((), {"MAKEFLAGS": "i"}, True), (("-j4",), {}, False), (("-k",), {}, False),
    (("-j4", "-k"), {}, False),
])
def test_a_legitimate_call_under_i_j4_or_k_reaches_drill_ops_once(tmp_path, target, flags, environ, without_head):
    """DRL2g: the guard and the call in one shell — a call the guard lets through goes on as before, -C and
    -s included (_make_drill gives both); under make -i too, on the Makefile without MKI1's head (the
    Makefile itself refuses -i before anything, tests/unit/test_make_ignore.py)."""
    res, ran = _make_drill(tmp_path, target, *flags, "DRILL=banc-hebdo", "TARGETS=vm-a", "DAYS=tue,fri", "AT=19:00",
                           environ=environ, makefile=_without_mki1(tmp_path) if without_head else None)
    assert res.returncode == 0, res.stderr
    assert ran == [f"infra/orodruin/drill_ops.py {target.split('-')[-1]}|tue,fri|19:00|||banc-hebdo|vm-a"], ran


@needs_make
@pytest.mark.parametrize("flags, environ", [(("-i",), {"DAYS": "tue,fri"}), ((), {"MAKEFLAGS": "i", "AT": "19:00"})])
def test_the_disarming_under_make_i_is_untouched(tmp_path, flags, environ):
    """DRL2g: the disarming has no guard and gets none — under -i, a DAYS or an AT exported, it disarms. On
    the Makefile without MKI1's head: the Makefile itself refuses make -i, the disarming too (MKI1)."""
    res, ran = _make_drill(tmp_path, "orodruin-drill-disarm", *flags, environ=environ,
                           makefile=_without_mki1(tmp_path))
    assert res.returncode == 0, res.stderr
    assert ran == ["infra/orodruin/drill_ops.py disarm||||||"] and "nothing done" not in res.stderr


# ── The service's docker run: the options of Annatar's runs on Orodruin (DRL1d) ──────────
#
# The drill plays Annatar's runs (a technique, never a fault in v1: eregion_core/drill.py, eligible),
# the control-plane library's among them, whose Terraform executes its providers under the run HOME.
# Its service runs as ORO_RUN does: ORO_HARDEN then ORO_EXEC_HOME, read in the Makefile, no more,
# no less; /tmp stays noexec; the run HOME is where the adapter builds it.

# The drill's own launch options, never execution options (with their argument for the second set).
_LAUNCH_FLAGS = {"--rm", "--init"}
_LAUNCH_ARGS = {"--pull", "--name", "--env-file", "-v"}


def _makefile() -> str:
    return (ROOT / "Makefile").read_text(encoding="utf-8")


def _make_var(name: str, text: str) -> str:
    """A Makefile definition's value, ``NAME = …`` or ``NAME := …`` (a target's ``export`` too)."""
    import re
    m = re.search(rf"(?m)^{re.escape(name)}\s*:?=(.*)$", text)
    assert m, f"{name} not defined in the Makefile"
    return m.group(1).strip()


def _expand(value: str, text: str) -> str:
    """A Makefile value's simple variables expanded as make does (``$(X)``, recursively)."""
    import re
    for _ in range(5):
        value = re.sub(r"\$\(([A-Z_]+)\)", lambda m: _make_var(m.group(1), text), value)
    assert "$(" not in value, value
    return value


# What a Makefile run def carries that is not an execution option, each with its argument: its
# configuration, its mounts, its pull policy (``$(call ORO_MOUNT,…)`` is a mount too).
_DEF_LAUNCH_ARGS = {"--env-file", "-v", "--pull"}


def _run_options(definition: str, text: str) -> list[str]:
    """The execution options of a Makefile ``docker run --rm … $(ORO_IMAGE)`` definition, expanded:
    every word up to the image, ``--env-file``, ``-v``, ``$(call ORO_MOUNT,…)`` and ``--pull``
    set apart — an option after ``--env-file`` is read too (DRL1e)."""
    import re
    assert definition.count("docker run --rm ") == 1 and " $(ORO_IMAGE)" in definition, definition
    seg = definition.split("docker run --rm ", 1)[1].split(" $(ORO_IMAGE)", 1)[0]
    seg = re.sub(r"\$\(call ORO_MOUNT,[a-z]+\)", " ", seg)
    words, out, i = _expand(seg, text).split(), [], 0
    while i < len(words):
        if words[i] in _DEF_LAUNCH_ARGS:
            i += 2
        else:
            out.append(words[i])
            i += 1
    return out


def _exec_start(ops) -> list[str]:
    import shlex
    service = ops.units(dr.Schedule("tue", "19:00", 6, 1800), "orodruin")[ops.SERVICE]
    starts = [ln for ln in service.splitlines() if ln.startswith("ExecStart=")]
    assert len(starts) == 1, starts
    argv = shlex.split(starts[0].split("=", 1)[1])
    assert argv[:2] == ["/usr/bin/docker", "run"], argv
    return argv


def _drill_options(argv: list[str], image: str) -> list[str]:
    """What the service's docker run carries beyond its launch options, up to the image."""
    rest, i = [], 2
    while argv[i] != image:
        if argv[i] in _LAUNCH_FLAGS:
            i += 1
        elif argv[i] in _LAUNCH_ARGS:
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    return rest


def _tmpfs(argv: list[str]) -> dict[str, list[str]]:
    """Each ``--tmpfs`` of a docker run: its path, its mount options."""
    out = {}
    for i, a in enumerate(argv):
        if a == "--tmpfs":
            path, _, opts = argv[i + 1].partition(":")
            out[path] = [o for o in opts.split(",") if o]
    return out


def test_the_drills_hardening_is_the_makefiles_oro_harden_and_its_exec_home_oro_exec_home(ops):
    """The two copies, word for word: HARDEN is ORO_HARDEN, EXEC_HOME is ORO_EXEC_HOME, and the
    service's options are the one then the other (M5992, M5993, M5995, M5999, M6000)."""
    text = _makefile()
    assert ops.HARDEN.split() == _make_var("ORO_HARDEN", text).split()
    assert ops.EXEC_HOME.split() == _make_var("ORO_EXEC_HOME", text).split()
    assert ops.RUN_OPTS.split() == ops.HARDEN.split() + ops.EXEC_HOME.split()


def test_the_drills_service_runs_with_the_options_of_annatars_runs_no_more_no_less(ops):
    """The service's docker run carries ORO_RUN's options, read in the Makefile and expanded:
    ORO_HARDEN then ORO_EXEC_HOME — one dropped, or one more, and the drill diverges from the run
    that passes by hand (M5991, M5996, M5997). Every Annatar run def of the Makefile carries the
    same: ORO_RUN is Annatar's run."""
    text = _makefile()
    want = _run_options(_make_var("ORO_RUN", text), text)
    assert want == _make_var("ORO_HARDEN", text).split() + _make_var("ORO_EXEC_HOME", text).split()
    for other in ("ORO_RUN_REQUEST", "bench-preflight: export BENCH_ORO_RUN", "bench-run-go: export BENCH_ORO_RUN"):
        assert _run_options(_make_var(other, text), text) == want, other
    argv = _exec_start(ops)
    assert _drill_options(argv, ops.IMAGE) == want
    # The same configuration and image as ORO_RUN.
    oro_run = _make_var("ORO_RUN", text)
    assert argv[argv.index("--env-file") + 1] == oro_run.split("--env-file ", 1)[1].split()[0]
    assert ops.IMAGE == _make_var("ORO_IMAGE", text) and oro_run.endswith("$(ORO_IMAGE)")


def test_the_drills_run_home_is_the_exec_tmpfs_where_the_adapter_builds_it_and_tmp_stays_noexec(ops):
    """One executable tmpfs, at the path where Annatar's adapter builds the run HOME (its EXEC_HOME),
    and no HOME given another way (M5993, M5994); /tmp a tmpfs without exec (M5992); the root
    read-only, no capability, no privilege gained (M5995, M6000)."""
    from annatar.executors import stratus_host
    argv = _exec_start(ops)
    mounts = _tmpfs(argv)
    assert {p for p, o in mounts.items() if "exec" in o} == {stratus_host.EXEC_HOME}, mounts
    assert mounts[stratus_host.EXEC_HOME] == ["exec"]
    assert "/tmp" in mounts and "exec" not in mounts["/tmp"], mounts
    opts = _drill_options(argv, ops.IMAGE)
    assert "--read-only" in opts and opts[opts.index("--cap-drop") + 1] == "ALL"
    assert opts[opts.index("--security-opt") + 1] == "no-new-privileges:true"
    assert not any(o.startswith(("--privileged", "--cap-add")) for o in opts)
    assert not any(a in ("-e", "--env") or a.startswith(("--env=", "HOME=")) for a in argv)


def test_the_drills_reads_that_play_no_run_get_nothing_more_than_the_hardening():
    """fingerprint and check (ORO_DRILL_RUN) play no Annatar run: ORO_HARDEN alone, never the exec
    tmpfs — as the contract's and Gothmog's runs (M5998)."""
    text = _makefile()
    assert _run_options(_make_var("ORO_DRILL_RUN", text), text) == _make_var("ORO_HARDEN", text).split()


@pytest.mark.parametrize("after", ["--cap-add SYS_ADMIN", "--privileged", "--tmpfs /tmp:exec", "-e HOME=/tmp"])
def test_an_option_after_the_env_file_or_the_mounts_is_read_never_missed(after):
    """The reading goes up to the image, not to ``--env-file``: an option posed after the
    configuration or among the mounts, in ORO_RUN or ORO_DRILL_RUN, is an execution option, and the
    parity sees it (DRL1e, M6487); the launch options alone are set apart."""
    text = _makefile()
    want = _make_var("ORO_HARDEN", text).split() + _make_var("ORO_EXEC_HOME", text).split()
    for where in ("--env-file orodruin.env ", "$(call ORO_MOUNT,annatar) ", "/app/requests:ro "):
        definition = ("$(ORO_DIRS) docker run --rm $(ORO_HARDEN) $(ORO_EXEC_HOME) --env-file orodruin.env "
                      "$(call ORO_MOUNT,annatar) -v $$HOME/requests:/app/requests:ro --pull never $(ORO_IMAGE)")
        assert definition.count(where) == 1
        definition = definition.replace(where, f"{where}{after} ", 1)
        assert _run_options(definition, text) == want + after.split(), definition
    plain = "docker run --rm $(ORO_HARDEN) --env-file orodruin.env $(call ORO_MOUNT,gothmog) --pull never $(ORO_IMAGE)"
    assert _run_options(plain, text) == _make_var("ORO_HARDEN", text).split()
