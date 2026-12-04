"""KIL3 (#1585): the kill of Orodruin after KIL2's reviews — each step within a budget, a ^C that stops
everything and says what it left, every failure said by bounded fields, a full pipe that holds no `az`.

« ^C stops everything » (the maintainer, 04/12): a ^C stops the running `az` and its process group, then the
kill; it says, bounded, the steps not done and how to relaunch it. A step past its budget (STEP_BUDGET_S)
fails by its own error — not an `az`'s 120 s — and the kill goes on to the next one. What a failure says is
its bounded cause (kill_bounds.cause): a blob of the channel by its label, an HTTP status, a type; never a
text an answer or a writer of the channel gave. A role assignment id is validated by its scope's structure
and its final GUID. An `az` error is read by its form: without an « ERROR: » line nothing; `az rest`'s body
decoded whole or no code; a typed command's prefix code first.

Every value here is a fake. The `az` binary, when one runs, is a script in tmp_path put first on PATH — never
the real CLI. Mutants M9609–M9618 (scripts/mutants/KIL3.py) are measured here."""
import importlib.util
import json
import os
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from eregion_core import exercise_channel, orodruin

from .test_orodruin_kill import (CHANNEL, CONTRACT, CRED, ELSEWHERE, KILL, NOW, VM, FakeAz, FakeChannel, _kill,
                                 _window)
from .test_orodruin_kill_cancel import API, LISTING, Faulty, _cancels, _experiment, _failed, _urls

sys.path.insert(0, str(KILL.parent))
import kill_bounds  # noqa: E402 — beside kill.py, which imports it the same way

OBJECT_ID = "1b2c3d4e-5f60-4718-8a9b-0c1d2e3f4a5b"
SECRET = "sig=FAKEsecretVALUE0123456789abcdef"
GUID = "0a1b2c3d-0000-4000-8000-000000000001"
RA = "/providers/Microsoft.Authorization/roleAssignments/"


@pytest.fixture(scope="module")
def kill_script():
    spec = importlib.util.spec_from_file_location("orodruin_kill_steps", KILL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fake_az(tmp_path, monkeypatch, body: str):
    """A fake `az` first on PATH: a shell script, never the real CLI."""
    script = tmp_path / "az"
    script.write_text("#!/bin/sh\n" + body + "\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}")


def _main(kill_script, monkeypatch, capsys, az=None, drill=None, argv=()):
    """main() as the operator runs it, the drill aside unless given, without a channel."""
    if az is not None:
        monkeypatch.setattr(kill_script, "az", az)
    monkeypatch.setattr(kill_script.drill_ops, "kill_steps", drill or (lambda *a, **kw: {}))
    monkeypatch.setattr(kill_script.drill_ops, "summary", lambda said: "")
    code = kill_script.main(["oid-1", VM, "--subscription", CONTRACT, *argv])
    return code, capsys.readouterr()


class Clock:
    """kill_bounds.clock, moved by the test: a step's budget passed without waiting."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


# ── 4. A role assignment id: its scope's structure, its final GUID (M9612) ───────────────

@pytest.mark.parametrize("rid", [
    f"{RA}{GUID}",                                                                  # the root
    f"/providers/Microsoft.Management/managementGroups/mg-bench{RA}{GUID}",
    f"/subscriptions/{CONTRACT}{RA}{GUID}",
    f"/subscriptions/{CONTRACT}/resourceGroups/rg-celebrimbor{RA}{GUID.upper()}",
    f"/subscriptions/{CONTRACT}/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines"
    f"/vm-celebrimbor-gondolin{RA}{GUID}",
    f"/subscriptions/{CONTRACT}/resourceGroups/rg-x/providers/Microsoft.Network/virtualNetworks/vnet"
    f"/subnets/default{RA}{GUID}",
])
def test_an_assignment_id_of_the_arm_shape_is_accepted(rid):
    assert kill_bounds.ASSIGNMENT_ID.fullmatch(rid)


COUNTER = "/nimportequoi/providers/Microsoft.Authorization/roleAssignments/texte"


@pytest.mark.parametrize("rid", [
    COUNTER,                                                                        # the review's
    f"/nimportequoi{RA}{GUID}",                                                     # a GUID, no scope
    f"/subscriptions/{CONTRACT}{RA}texte",                                          # a scope, no GUID
    f"/subscriptions/{CONTRACT}{RA}{GUID}/x",
    f"/subscriptions/{CONTRACT}/x/y{RA}{GUID}",
    f"/subscriptions/{CONTRACT}/resourceGroups/rg/providers/Microsoft.Compute{RA}{GUID}",
    f"--ids{RA}{GUID}",
    f"{RA}{GUID[:-1]}",
])
def test_an_assignment_id_of_another_shape_is_refused(rid):
    assert not kill_bounds.ASSIGNMENT_ID.fullmatch(rid)


def test_the_counter_example_is_never_deleted_by_the_revocation(kill_script):
    az = FakeAz()
    good = list(az.assignments[CONTRACT])
    az.assignments[CONTRACT] = [COUNTER, *good]
    failures, _, _ = _kill(kill_script, az)
    deletes = [c[c.index("--ids") + 1:] for c in az.calls if c[:3] == ["role", "assignment", "delete"]]
    assert deletes == [good]
    assert any(f.startswith("revoke:") and "rank 1 of the contract's subscription's listing" in f
               for f in failures)
    assert "nimportequoi" not in "\n".join(failures)


def test_the_counter_example_is_never_deleted_by_the_stratus_revocation(kill_script):
    calls = []
    good = f"/subscriptions/sub-stratus-0003{RA}{GUID}"

    def az(args):
        calls.append(args)
        return json.dumps([good, COUNTER]) if args[:3] == ["role", "assignment", "list"] else ""
    with pytest.raises(kill_bounds.Failed, match=r"rank 2 of the listing"):
        kill_script.stratus_revoke_step("oid-s", "sub-stratus-0003", run=az, say=lambda line: None)()
    assert [c[c.index("--ids") + 1:] for c in calls if c[:3] == ["role", "assignment", "delete"]] == [[good]]


# ── 7. The ranks refused, per subscription; the line short (M9615) ───────────────────────

def test_the_ranks_refused_are_said_per_subscription(kill_script):
    az = FakeAz()
    vm = VM.replace(CONTRACT, ELSEWHERE)
    az.assignments[CONTRACT] = ["--debug", *az.assignments[CONTRACT]]
    az.assignments[ELSEWHERE] = [f"/x/{OBJECT_ID}"]
    failures, _, _ = _kill(kill_script, az, vm_id=vm)
    [revoke] = [f for f in failures if f.startswith("revoke:")]
    assert ("2 role assignment(s) listed by an id that is not one (rank 1 of the contract's subscription's "
            "listing; rank 1 of the VM's subscription's listing)") in revoke
    assert OBJECT_ID not in revoke and "--debug" not in revoke


def test_the_ranks_refused_are_labelled_by_the_subscription_listed(kill_script):
    """KIL3 r1, constat 3: without the contract's subscription, the only one listed is the VM's — its ranks
    said of the VM's subscription's listing, never of the contract's."""
    az = FakeAz()
    vm = VM.replace(CONTRACT, ELSEWHERE)
    az.assignments[ELSEWHERE] = ["--debug"]
    failures, _, _ = _kill(kill_script, az, subscription="", vm_id=vm)
    [revoke] = [f for f in failures if f.startswith("revoke:")]
    assert "(rank 1 of the VM's subscription's listing)" in revoke and "contract" not in revoke


@pytest.mark.parametrize("subscription, vm_sub, on", [
    (CONTRACT, CONTRACT, "the contract's subscription"),
    ("", ELSEWHERE, "the VM's subscription"),
    (CONTRACT, ELSEWHERE, "the contract's subscription and the VM's subscription"),
])
def test_nothing_left_is_said_on_the_subscriptions_listed(kill_script, subscription, vm_sub, on):
    """KIL3 r2, limit 5: « nothing left » names the subscriptions really listed — the VM's alone when the
    contract gives none, never « the contract's »."""
    az = FakeAz()
    az.assignments = {CONTRACT: [], ELSEWHERE: []}
    failures, _, said = _kill(kill_script, az, subscription=subscription, vm_id=VM.replace(CONTRACT, vm_sub))
    assert not [f for f in failures if f.startswith("revoke")]
    assert f"no role assignment left for this identity on {on}" in said


def test_many_ranks_refused_keep_the_line_short():
    said = kill_bounds.refused_ids([("a listing", list(range(1, 1001)))])
    assert said.startswith("1000 role assignment(s) listed by an id that is not one (rank 1, 2, 3, 4, 5, 6, 7, "
                           "8, 9, 10 and 990 more of a listing)")
    assert len(said) < 200
    assert kill_bounds.refused_ids([2, 3]) == ("2 role assignment(s) listed by an id that is not one (rank 2, 3 "
                                               "of the listing): not deleted, nothing proven")


# ── 5, 6. An `az` error read by its form (M9613, M9614) ───────────────────────────────────

@pytest.mark.parametrize("stderr, fields", [
    # No « ERROR: » line: nothing is read, whatever a text writes.
    ("(AuthorizationFailed) said by a warning\nCode: ResourceNotFound", (None, None, None)),
    ("WARNING: Not Found({\"error\":{\"code\":\"ResourceNotFound\"}})", (None, None, None)),
    # `az rest`: a JSON prefix then text is no body — its reason kept, no code.
    ('ERROR: Forbidden({"error":{"code":"ResourceNotFound"}} and a text after)', (None, "Forbidden", None)),
    ('ERROR: Forbidden({"error":{"code":"AuthorizationFailed"}}', (None, "Forbidden", None)),  # no closing )
    # A 404 without a body: its reason alone.
    ("ERROR: Not Found()", (None, "Not Found", None)),
    ("ERROR: Not Found()\n", (None, "Not Found", None)),
    # A typed command's message with « words (Code) »: never `az rest`, its code not its prefix's.
    ("ERROR: The Resource (ResourceNotFound) was not found", ("ResourceNotFound", None, None)),
    # A typed command: its prefix's code first, not a later one of its message.
    ("ERROR: (AuthorizationFailed) on rg(ResourceNotFound)", ("AuthorizationFailed", None, "AuthorizationFailed")),
    # The whole body decoded: an outer code read.
    ('ERROR: Not Found({"error":{"code":"ResourceNotFound","message":"x (Conflict)"}})',
     ("ResourceNotFound", "Not Found", None)),
])
def test_az_fields_read_the_errors_form(stderr, fields):
    assert kill_bounds.az_fields(stderr) == fields


def test_a_deeply_nested_404_body_is_its_reason_and_no_code():
    """RecursionError on a nesting too deep: no code, the HTTP reason first — still « not found »."""
    stderr = "ERROR: Not Found(" + "[" * 100000 + "]" * 100000 + ")"
    assert kill_bounds.az_fields(stderr) == (None, "Not Found", None)
    e = kill_bounds.AzError(["rest", "--method", "get"], 1, stderr)
    assert kill_bounds.not_found(e) and str(e) == "az rest --method get … exit 1: HTTP Not Found, no Azure " \
                                                  "error code recognised"


def test_a_typed_message_that_writes_a_code_is_never_absent():
    e = kill_bounds.AzError(["rest", "--method", "get"], 1, "ERROR: The Resource (ResourceNotFound) is fine")
    assert not kill_bounds.not_found(e)


def test_a_404_without_a_body_through_the_kills_az_is_no_scheduled_start(kill_script, tmp_path, monkeypatch):
    _fake_az(tmp_path, monkeypatch, "echo 'ERROR: Not Found()' >&2\nexit 1")
    logic = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-orodruin/providers"
             "/Microsoft.Logic/workflows/la-orodruin-drill")
    assert kill_script.drill_ops.read_autostart(logic, kill_bounds.az) is None


# ── 3. drill_ops's own `az`: bounded like the kill's (AzFailed, an AzError) ─────────────────

def test_the_drills_own_az_never_copies_its_stderr(tmp_path, monkeypatch, kill_script):
    (tmp_path / "e.txt").write_text(f"ERROR: (AuthorizationFailed) The client '{OBJECT_ID}' {SECRET}\n")
    _fake_az(tmp_path, monkeypatch, 'cat "$(dirname "$0")/e.txt" >&2\nexit 2')
    with pytest.raises(kill_script.drill_ops.AzFailed) as raised:
        kill_script.drill_ops.az(["rest", "--method", "get", "--url", "https://x"])
    assert str(raised.value) == "az rest --method get … exit 2: (AuthorizationFailed)"
    assert isinstance(raised.value, kill_bounds.AzError)


# ── 3. What kill() returns: a bounded cause, never an exception's text (M9616) ────────────

def test_main_never_prints_an_errors_text(kill_script, monkeypatch, capsys):
    def az(args):
        if args[:3] == ["role", "assignment", "list"]:
            raise ValueError(f"boom on {OBJECT_ID} {SECRET}")
        return FakeAz()(args)
    code, out = _main(kill_script, monkeypatch, capsys, az=az)
    assert code == 1
    assert "!! revoke: ValueError (its text not printed)" in out.err
    assert SECRET not in out.err + out.out and OBJECT_ID not in out.err + out.out


def test_kill_without_said_keeps_its_old_form():
    def boom():
        raise RuntimeError("as written")
    assert orodruin.kill(boom, lambda: None, lambda: None, lambda: None) == ["revoke: RuntimeError: as written"]
    assert orodruin.kill(boom, lambda: None, lambda: None, lambda: None, said=lambda e: "bounded") == [
        "revoke: bounded"]


def test_kill_runs_its_steps_in_its_order_and_notes_each_start():
    ran, started = [], []
    steps = {name: (lambda n=name: ran.append(n)) for name in orodruin.KILL_ORDER}
    assert orodruin.kill(**steps, started=started) == []
    assert ran == started == list(orodruin.KILL_ORDER)


# ── 1. A blob of the channel: by its label, never its raw name (M9617) ───────────────────

LONG = "run-" + "A" * 40
FOREIGN = f"run-{OBJECT_ID}"


@pytest.mark.parametrize("name, label", [
    ("run-g.json", "run-g.json"),
    (f"{LONG}.json", "#3 of the listing"),
    (f"{FOREIGN}.json", "#3 of the listing"),
    ("r" * 70 + ".json", "#3 of the listing"),
])
def test_a_blobs_label_is_its_name_only_when_plain(name, label):
    assert exercise_channel.blob_label(name, 3) == label


def test_pull_whole_says_a_refused_blob_by_its_label(tmp_path):
    channel = FakeChannel([])
    channel.blobs = {"run-plain.json": b"not json", f"{LONG}.json": b"not json", f"{FOREIGN}.json": b"[]"}
    said = []
    assert exercise_channel.pull_whole(tmp_path / "w", channel=CHANNEL, credential=CRED, get=channel.get,
                                       say=said.append, now=NOW) == 0
    assert said == ["[exercise-channel] blob run-plain.json: not JSON — no window the watch pulls, left",
                    "[exercise-channel] blob #2 of the listing: not JSON — no window the watch pulls, left",
                    "[exercise-channel] blob #3 of the listing: not a JSON object — no window the watch pulls, "
                    "left"]


class Refusing(FakeChannel):
    """A channel that lists its windows and refuses their download, or their write."""

    def __init__(self, windows, get_status=200, put_status=201):
        super().__init__(windows)
        self.get_status, self.put_status = get_status, put_status

    def get(self, url, headers=None, params=None, timeout=None):
        if (params and params.get("comp") == "list") or self.get_status == 200:
            return super().get(url, headers, params, timeout)
        return SimpleNamespace(ok=self.get_status == 200, status_code=self.get_status, content=b"")

    def put(self, url, headers=None, data=None, timeout=None):
        if self.put_status != 201:
            return SimpleNamespace(ok=False, status_code=self.put_status)
        return super().put(url, headers, data, timeout)


def _close(kill_script, channel):
    return kill_script.steps("oid-1", VM, subscription=CONTRACT, channel=CHANNEL, run=FakeAz(), credential=CRED,
                             get=channel.get, put=channel.put, say=lambda line: None, inflight=[], now=NOW)[3]


def test_a_window_not_downloaded_fails_close_by_its_label(kill_script):
    with pytest.raises(kill_bounds.Failed) as raised:
        _close(kill_script, Refusing([_window(LONG)], get_status=403))()
    said = str(raised.value)
    assert said.startswith("HTTP 403 downloading the window #1 of the listing: not every window of the "
                           "channel seen — the operator writes the windows")
    assert "A" * 24 not in said


def test_a_window_not_closed_is_said_by_its_status(kill_script):
    with pytest.raises(kill_bounds.Failed) as raised:
        _close(kill_script, Refusing([_window(LONG)], put_status=500))()
    assert str(raised.value) == "windows still open: a window (HTTP 500 publishing the window)"


def test_the_channels_errors_are_said(kill_script):
    """Without a channel's answer in it: each error of pull_whole a bounded ``said``."""
    e = exercise_channel.Said(f"HTTP 500 publishing {LONG}.json", said="HTTP 500 publishing the window")
    assert kill_bounds.cause(e) == "HTTP 500 publishing the window"
    assert kill_bounds.cause(exercise_channel.Truncated("the channel lists more than 3 blobs: not all seen")) \
        == "the channel lists more than 3 blobs: not all seen"


# ── 2. A step's budget: past it, its own error, and the kill goes on (M9609, M9610) ──

def test_a_step_past_its_budget_fails_and_the_kill_goes_on(kill_script, monkeypatch, capsys):
    clock = Clock()
    monkeypatch.setattr(kill_bounds, "clock", clock)
    plain = FakeAz()

    def az(args):
        if args[:3] == ["role", "assignment", "list"]:
            clock.t += kill_bounds.STEP_BUDGET_S + 1        # the listing took the whole budget
        return plain(args)
    code, out = _main(kill_script, monkeypatch, capsys, az=az)
    assert code == 1
    assert ("!! revoke: past its budget of 600 s (STEP_BUDGET_S): stopped, not done whole"
            in out.err.splitlines())
    assert not [c for c in plain.calls if c[:3] == ["role", "assignment", "delete"]], "no call past it"
    assert any(c[:2] == ["vm", "deallocate"] for c in plain.calls), "the next steps run"
    assert "!! close:" in out.err


def test_a_step_that_swallows_its_overrun_still_fails_by_it(kill_script, monkeypatch):
    """cancel notes each experiment's failure and goes on: past its budget, no further cancel is sent, and the
    step fails by Overrun all the same."""
    clock = Clock()
    monkeypatch.setattr(kill_bounds, "clock", clock)
    plain = Faulty(experiments={"exp-a": ["Running"], "exp-b": ["Running"], "exp-c": ["Running"]})

    def az(args):
        if args[:3] == ["rest", "--method", "post"]:
            clock.t += kill_bounds.STEP_BUDGET_S / 2 + 1
        return plain(args)
    _, cancel, _, _ = kill_script.steps("oid-1", VM, subscription=CONTRACT, channel=CHANNEL, run=az,
                                        credential=CRED, say=lambda line: None, inflight=[], now=NOW)
    with pytest.raises(kill_bounds.Overrun) as raised:
        kill_bounds.budgeted(cancel)()
    assert _cancels(plain) == ["exp-a", "exp-b"]
    # KIL3 r1, constat 2 (M9678): what the step said of itself kept — which experiments are not cut.
    said = str(raised.value)
    assert said.startswith("past its budget of 600 s (STEP_BUDGET_S): stopped, not done whole: chaos "
                           "experiments not cut, or not proven cut: ")
    assert "exp-c" in said and len(said) <= 400


def test_an_overrun_keeps_a_failed_cause_bounded_and_never_twice(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(kill_bounds, "clock", clock)

    def failed(text):
        def step():
            clock.t += kill_bounds.STEP_BUDGET_S + 1
            try:
                kill_bounds.left()
            except kill_bounds.Overrun as e:
                raise kill_bounds.Failed(text.format(e=e)) from None
        return kill_bounds.budgeted(step)
    base = "past its budget of 600 s (STEP_BUDGET_S): stopped, not done whole"
    with pytest.raises(kill_bounds.Overrun) as raised:
        failed("windows still open: run-a (" + "x" * 400 + ")")()
    assert str(raised.value) == f"{base}: windows still open: run-a ({'x' * 273}"
    with pytest.raises(kill_bounds.Overrun) as raised:
        failed("{e} — the operator writes the windows")()
    assert str(raised.value) == base


def test_an_az_waits_no_longer_than_its_step_has_left(tmp_path, monkeypatch):
    _fake_az(tmp_path, monkeypatch, "exec sleep 5")
    seen = {}

    def step():
        try:
            kill_bounds.az(["rest", "--method", "get", "--url", "https://x"])
        except kill_bounds.Overrun as e:
            seen["e"] = e
            raise
    start = time.monotonic()
    with pytest.raises(kill_bounds.Overrun, match=r"past its budget of 0\.5 s"):
        kill_bounds.budgeted(step, seconds=0.5)()
    assert time.monotonic() - start < 4 and "e" in seen
    assert kill_bounds.left() is None, "the budget ends with its step"


def test_budgeted_leaves_no_step_and_a_step_within_its_budget_as_it_is():
    assert kill_bounds.budgeted(None) is None
    ran = []
    kill_bounds.budgeted(lambda: ran.append(kill_bounds.left()))()
    assert ran and 0 < ran[0] <= kill_bounds.STEP_BUDGET_S


# ── « ^C stops everything » (M9611) ─────────────────────────────────────────────────────

def test_a_ctrl_c_stops_the_kill_and_says_what_is_not_done(kill_script, monkeypatch, capsys):
    plain = FakeAz()

    def az(args):
        if args[:2] == ["vm", "deallocate"]:
            raise KeyboardInterrupt
        return plain(args)
    ran = []
    drill = lambda *a, **kw: {"disable_start": lambda: ran.append("disable_start"),  # noqa: E731
                              "remove_permit": None, "disarm": lambda: ran.append("disarm")}
    code, out = _main(kill_script, monkeypatch, capsys, az=az, drill=drill)
    assert code == 130
    # No `az` of the kill's ran (the fake raised it): nothing said stopped (KIL3 r1, constat 5).
    assert ("!! kill INTERRUPTED (^C) during stop: not done: stop, close, disarm — relaunch it: make "
            "orodruin-kill (or this same kill.py command)") in out.err.splitlines()
    assert ran == ["disable_start"], "no step after the ^C"
    assert "kill INCOMPLETE" not in out.err and "identity revoked" not in out.out


def test_interrupted_says_every_step_present_when_none_started(kill_script):
    said = kill_script.interrupted([], {"revoke": 1, "cancel": 1, "revoke_stratus": None})
    assert said == ("!! kill INTERRUPTED (^C): not done: revoke, cancel — relaunch it: make orodruin-kill (or "
                    "this same kill.py command)")
    said = kill_script.interrupted(["revoke"], {"revoke": 1, "cancel": 1}, az_stopped=True)
    assert said.startswith("!! kill INTERRUPTED (^C) during revoke: the running az and its group stopped; not "
                           "done: revoke, cancel — ")


def test_a_ctrl_c_never_hides_a_step_that_failed_before_it(kill_script, monkeypatch, capsys):
    """KIL3 r1, constat 1 (M9677): revoke fails, a ^C cuts stop — the revoke's failure is said before the
    INTERRUPTED line, which names it not done either; exit 130, never « not done: stop, close » alone."""
    plain = FakeAz()

    def az(args):
        if args[:3] == ["role", "assignment", "delete"]:
            raise kill_bounds.AzError(args, 1, f"ERROR: (AuthorizationFailed) The client '{OBJECT_ID}' {SECRET}")
        if args[:2] == ["vm", "deallocate"]:
            raise KeyboardInterrupt
        return plain(args)
    code, out = _main(kill_script, monkeypatch, capsys, az=az)
    assert code == 130
    err = out.err.splitlines()
    said = "!! revoke: az role assignment delete … exit 1: (AuthorizationFailed)"
    cut = ("!! kill INTERRUPTED (^C) during stop: not done: stop, close; failed before the ^C, not done either: "
           "revoke — relaunch it: make orodruin-kill (or this same kill.py command)")
    assert said in err and cut in err and err.index(said) < err.index(cut)
    assert SECRET not in out.err + out.out and OBJECT_ID not in out.err + out.out


def test_a_ctrl_c_says_what_is_in_flight_first(kill_script, monkeypatch, capsys):
    """A ^C on the drill's last step: the VM deallocating is said in flight, close's failure (no channel)
    said, and both named in the INTERRUPTED line."""
    def disarm():
        raise KeyboardInterrupt
    drill = lambda *a, **kw: {"disable_start": None, "remove_permit": None, "disarm": disarm}  # noqa: E731
    code, out = _main(kill_script, monkeypatch, capsys, az=FakeAz(), drill=drill)
    assert code == 130
    assert "  - the VM is deallocating (not awaited)" in out.out.splitlines()
    assert any(line.startswith("!! close: no exercise channel given") for line in out.err.splitlines())
    assert ("!! kill INTERRUPTED (^C) during disarm: not done: disarm; failed before the ^C, not done either: "
            "close — ") in out.err


@pytest.mark.skipif(not hasattr(__import__("signal"), "pthread_kill"), reason="sends SIGINT to this thread")
def test_a_ctrl_c_during_an_az_marks_it_stopped(tmp_path, monkeypatch):
    """KIL3 r1, constat 5: a real ^C while the kill's `az` waits — the `az` stopped, and the interrupt says
    so (« the running az and its group stopped » only then)."""
    import signal
    if threading.current_thread() is not threading.main_thread():
        pytest.skip("a signal reaches the main thread only")
    _fake_az(tmp_path, monkeypatch, "exec sleep 5")
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    timer = threading.Timer(0.3, signal.pthread_kill, (threading.main_thread().ident, signal.SIGINT))
    start = time.monotonic()
    try:
        timer.start()
        with pytest.raises(KeyboardInterrupt) as raised:
            kill_bounds.az(["vm", "deallocate", "--ids", VM, "--no-wait"])
    finally:
        timer.cancel()
        signal.signal(signal.SIGINT, previous)
    assert time.monotonic() - start < 4
    assert getattr(raised.value, "az_stopped", False) is True


# ── 9. The timeout kills the `az`'s group: a child keeping its pipes dies too (KIL2 M9432) ─

def _alive(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(") ", 1)[1][0] not in "ZX"
    except (FileNotFoundError, ProcessLookupError, IndexError):
        return False


@pytest.mark.skipif(not os.path.isdir("/proc"), reason="reads /proc")
def test_an_az_stopped_takes_its_child_with_it(tmp_path, monkeypatch):
    pid_file = tmp_path / "child.pid"
    _fake_az(tmp_path, monkeypatch, f"sleep 30 &\necho $! > {pid_file}\nwait")
    monkeypatch.setattr(kill_bounds, "AZ_TIMEOUT_S", 0.5)
    with pytest.raises(kill_bounds.AzTimeout):
        kill_bounds.az(["rest", "--method", "get", "--url", "https://x"])
    child = int(pid_file.read_text())
    end = time.monotonic() + 3
    while _alive(child) and time.monotonic() < end:
        time.sleep(0.05)
    assert not _alive(child), "the child of the `az` survived its stop"


# ── 9. A next page: its path compared before any normalisation ───────────────────────────

@pytest.mark.parametrize("path", ["/providers/Microsoft.Chaos/%65xperiments", "/providers/Microsoft.Chaos/"
                                  "experiments/../experiments", "/providers/Microsoft.Chaos%2Fexperiments"])
def test_a_next_page_whose_path_normalises_to_its_collection_is_still_refused(kill_script, path):
    nxt = LISTING.split("?")[0].replace("/providers/Microsoft.Chaos/experiments", path) + f"{API}&$skiptoken=2"
    az = Faulty(routes={LISTING: {"value": [_experiment("exp-a")], "nextLink": nxt}},
                experiments={"exp-a": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    assert nxt not in _urls(az) and _cancels(az) == ["exp-a"]
    [failed] = _failed(failures)
    assert "outside its collection" in failed


# ── 8. A full pipe holds no `az`: the lines by a thread of their own ─────────────────────

def test_a_writer_that_blocks_holds_no_az(kill_script, monkeypatch):
    gate = threading.Event()

    def blocked(stream, line):
        gate.wait(10)                   # a stdout nobody reads: every write blocks
    lines = kill_bounds.Lines(write=blocked)
    plain = FakeAz()
    monkeypatch.setattr(kill_script, "az", plain)
    monkeypatch.setattr(kill_script.drill_ops, "kill_steps", lambda *a, **kw: {})
    monkeypatch.setattr(kill_bounds, "DRAIN_S", 0.2)
    start = time.monotonic()
    code = kill_script.main(["oid-1", VM, "--subscription", CONTRACT], lines)
    assert time.monotonic() - start < 3
    assert code == 1 and any(c[:2] == ["vm", "deallocate"] for c in plain.calls)
    assert lines.drained is False
    gate.set()


def test_lines_are_written_in_order_and_a_full_queue_drops():
    written = []
    lines = kill_bounds.Lines(write=lambda stream, line: written.append((stream, line)))
    for n in range(20):
        (lines.out if n % 3 else lines.err)(str(n))
    assert lines.close(1) is True and written == [("out" if n % 3 else "err", str(n)) for n in range(20)]
    gate = threading.Event()
    full = kill_bounds.Lines(write=lambda stream, line: gate.wait(5), max_queued=2)
    for n in range(5):
        full.out(str(n))
    assert full.dropped >= 2
    gate.set()
    full.close(1)


def test_a_full_stdout_never_holds_stderr_and_its_losses_are_said(kill_script, monkeypatch):
    """KIL3 r1, constat 4 (M9679): a stdout nobody reads — every write blocks, its queue full — never keeps
    stderr's lines from being written (« !! kill INCOMPLETE »); the lines it dropped are said, counted, on
    stderr."""
    gate, err = threading.Event(), []

    def write(stream, line):
        if stream == "out":
            gate.wait(10)
        else:
            err.append(line)
    monkeypatch.setattr(kill_bounds, "ORDER_WAIT_S", 0.1)
    monkeypatch.setattr(kill_bounds, "DRAIN_S", 1)
    lines = kill_bounds.Lines(write=write, max_queued=2)
    monkeypatch.setattr(kill_script, "az", FakeAz())
    monkeypatch.setattr(kill_script.drill_ops, "kill_steps", lambda *a, **kw: {})
    try:
        assert kill_script.main(["oid-1", VM, "--subscription", CONTRACT], lines) == 1
        assert lines.drained is False and lines.dropped > 0
        assert any(line.startswith("!! kill INCOMPLETE") for line in err)
        assert err[-1] == (f"!! {lines.dropped} line(s) of the kill dropped, never written (a stream nobody read, "
                           "its queue full)")
    finally:
        gate.set()


def test_a_writer_that_raises_holds_nothing():
    def broken(stream, line):
        raise BrokenPipeError
    lines = kill_bounds.Lines(write=broken)
    lines.out("x")
    assert lines.close(1) is True


# ── 9. The drill's lines: redacted, through the kill's writer (M9618) ────────────────────

def test_the_drills_lines_never_name_the_subscription(kill_script, monkeypatch, capsys):
    def drill(*a, say, **kw):
        return {"disable_start": lambda: say(f"drill: scheduled start of /subscriptions/{CONTRACT} disabled"),
                "remove_permit": None, "disarm": None}
    code, out = _main(kill_script, monkeypatch, capsys, az=FakeAz(), drill=drill)
    assert "drill: scheduled start of /subscriptions/<subscription> disabled" in out.out
    assert CONTRACT not in out.out + out.err


# ── 8. The help through a pipe: an exit before Lines is closed keeps its buffer (M9696) ──

def test_the_help_reaches_a_pipe_when_the_principal_or_the_vm_is_empty(tmp_path):
    """KIL3 r2, constat 1: `make orodruin-kill` with an unreadable Terraform state gives an empty principal
    or VM — the help, then exit 2, even with stdout a pipe (`| tee`, `> log`, ssh without a tty): os._exit,
    which drops what is buffered, only once Lines was closed and not drained."""
    import subprocess
    done = subprocess.run([sys.executable, str(KILL), "", ""], cwd=KILL.parents[2], capture_output=True,
                          text=True, timeout=60, env={**os.environ, "HOME": str(tmp_path)})
    assert done.returncode == 2
    assert "orodruin-kill (O1, M-1): stop what Orodruin does" in done.stdout
