"""KIL1 (#1510): orodruin-kill cuts every chaos experiment it read, whatever one of them raises, then fails
naming what it could not cut. A chaos experiment acts with its own identity, which outlives the revocation:
an error on one — an `az` in error on its cancel or on its executions, a next page of its executions
outside Azure Resource Manager (SEC8), no id in the listing — never leaves the next ones running. An
experiment whose executions are not read whole is cancelled all the same (a circuit breaker cuts too much
rather than too little; a cancel of an experiment that has ended should start nothing — read, not measured
on the bench). A cause is redacted before it is cut (M124). Mutants M9398–M9404
(scripts/mutants/KIL1.py) are measured here; the fake `az` is test_orodruin_kill.py's."""
import importlib.util
import json

import pytest

from .test_orodruin_kill import CONTRACT, KILL, VM, FakeAz, _experiment, _kill

OUTSIDE = "https://other-host.example/next"


@pytest.fixture(scope="module")
def kill_script():
    spec = importlib.util.spec_from_file_location("orodruin_kill_cancel", KILL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Faulty(FakeAz):
    """The bench's fake `az`, one experiment's call answered by ``fault(args, path)``: a body, an exception
    raised, or None for the plain fake. ``listing``, when given, is the bench's experiments as listed."""

    def __init__(self, fault, listing=None, **kw):
        super().__init__(**kw)
        self.fault, self.listing = fault, listing

    def __call__(self, args):
        url = args[args.index("--url") + 1] if "--url" in args else ""
        path = url.split("?")[0]
        if self.listing is not None and args[:3] == ["rest", "--method", "get"] \
                and path.endswith("/experiments"):
            self.calls.append(args)
            return json.dumps({"value": self.listing})
        out = self.fault(args, path)
        if out is None:
            return super().__call__(args)
        self.calls.append(args)
        if isinstance(out, Exception):
            raise out
        return out


def _cancels(az) -> list[str]:
    return [c[c.index("--url") + 1].split("/experiments/")[1].split("/")[0] for c in az.calls
            if c[:3] == ["rest", "--method", "post"]]


def _failed(failures) -> list[str]:
    return [f for f in failures if f.startswith("cancel")]


def _az_error(verb):
    # The last line of az's stderr may name the subscription: never printed (redact, M124).
    return RuntimeError(f"az rest --method {verb} … exit 1: (Conflict) on /subscriptions/{CONTRACT}/x")


def _cancel_of_a_fails(args, path):
    if args[:3] == ["rest", "--method", "post"] and path.endswith("/exp-a/cancel"):
        return _az_error("post")
    return None


def _executions_of_a(body):
    def fault(args, path):
        if args[:3] == ["rest", "--method", "get"] and path.endswith("/exp-a/executions"):
            return body
        return None
    return fault


# ── An `az` in error on one experiment (M9398, M9399) ────────────────────────────────

def test_an_az_error_on_one_cancel_never_leaves_the_next_running(kill_script):
    az = Faulty(_cancel_of_a_fails, experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    assert _cancels(az) == ["exp-a", "exp-b"] and az.experiments["exp-b"] == ["Cancelled"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and "exit 1" in failed[0]
    assert "exp-b" not in failed[0]


def test_an_az_error_on_ones_executions_cuts_it_all_the_same_and_the_next(kill_script):
    """Its executions not read at all: cancelled all the same (KIL1, point 3), the next one too."""
    az = Faulty(_executions_of_a(_az_error("get")), experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    failures, inflight, _ = _kill(kill_script, az)
    assert _cancels(az) == ["exp-a", "exp-b"] and az.experiments["exp-b"] == ["Cancelled"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and "not read whole" in failed[0]
    assert "exit 1" in failed[0] and "exp-b" not in failed[0]
    assert "chaos exp-a: executions not read whole — check it in the portal" in inflight


# ── A next page of executions outside Azure Resource Manager (M9400) ────────────────

def test_a_next_page_of_executions_outside_arm_is_refused_its_experiment_cut_and_the_next(kill_script):
    """SEC8: never followed — the executions not read whole, the experiment cancelled all the same, the
    next one too, and the step fails naming it."""
    page = json.dumps({"value": [{"properties": {"status": "Succeeded"}}], "nextLink": OUTSIDE})
    az = Faulty(_executions_of_a(page), experiments={"exp-a": ["Succeeded"], "exp-b": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    assert not [c for c in az.calls if "--url" in c and "other-host" in c[c.index("--url") + 1]]
    assert _cancels(az) == ["exp-a", "exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0]
    assert "outside Azure Resource Manager" in failed[0]


# ── An experiment without an id (M9401) ─────────────────────────────────────────────

@pytest.mark.parametrize("odd, named", [({"name": "exp-noid"}, "exp-noid"),
                                        ({"name": "exp-noid", "id": None}, "exp-noid"),
                                        ({}, "#1 of the listing"), ("not-an-object", "#1 of the listing")])
def test_an_experiment_without_an_id_fails_the_step_and_the_next_is_cut(kill_script, odd, named):
    az = Faulty(lambda args, path: None, listing=[odd, _experiment("exp-b")],
                experiments={"exp-b": ["Running"]})
    failures, inflight, _ = _kill(kill_script, az)
    assert _cancels(az) == ["exp-b"] and az.experiments["exp-b"] == ["Cancelled"]
    failed = _failed(failures)
    assert len(failed) == 1 and named in failed[0] and "no id" in failed[0]
    assert any(line.startswith(f"chaos {named}: no id") for line in inflight)


def test_an_experiment_id_not_under_arm_fails_the_step(kill_script):
    """SEC8 kept it uncalled; KIL1: not cut, so the step fails naming it, and the next is cut."""
    odd = {**_experiment("exp-odd"), "id": "@other-host.example/x"}
    az = Faulty(lambda args, path: None, listing=[odd, _experiment("exp-b")],
                experiments={"exp-b": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    assert _cancels(az) == ["exp-b"]
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-odd" in failed[0]


# ── Point 3: executions not read whole, none read running — cancelled all the same (M9402) ──

@pytest.mark.parametrize("end", [[], 0, OUTSIDE])
def test_executions_not_read_whole_none_running_are_cancelled_all_the_same(kill_script, end):
    page = json.dumps({"value": [{"properties": {"status": "Succeeded"}}], "nextLink": end})
    az = Faulty(_executions_of_a(page), experiments={"exp-a": ["Succeeded"]})
    failures, inflight, _ = _kill(kill_script, az)
    assert _cancels(az) == ["exp-a"]
    assert any(line.startswith("chaos exp-a: cancelled") for line in inflight)
    assert len(_failed(failures)) == 1   # still not read whole: never « nothing left running »


def test_an_experiment_read_whole_and_ended_is_not_cancelled(kill_script):
    az = FakeAz(experiments={"exp-old": ["Succeeded", "Cancelled"]})
    failures, _, said = _kill(kill_script, az)
    assert _cancels(az) == [] and _failed(failures) == []
    assert "no chaos experiment running on the bench" in said


# ── The kill ends in failure, its message naming what it did not cut (M9403) ─────────

def _main(kill_script, monkeypatch, capsys, az):
    """main() as the operator runs it, the windows and the drill aside: its code says the cancel alone."""
    real = kill_script.steps

    def steps(*a, **kw):
        revoke, cancel, stop, _close = real(*a, **kw)
        return revoke, cancel, stop, lambda: None
    monkeypatch.setattr(kill_script, "az", az)
    monkeypatch.setattr(kill_script, "steps", steps)
    monkeypatch.setattr(kill_script.drill_ops, "kill_steps", lambda *a, **kw: {})
    monkeypatch.setattr(kill_script.drill_ops, "summary", lambda said: "")
    code = kill_script.main(["oid-1", VM, "--subscription", CONTRACT])
    return code, capsys.readouterr()


def test_main_exits_0_when_every_experiment_is_cut(kill_script, monkeypatch, capsys):
    code, out = _main(kill_script, monkeypatch, capsys, FakeAz(experiments={"exp-b": ["Running"]}))
    assert code == 0 and "experiments cancelled" in out.out


def test_main_exits_1_naming_what_it_did_not_cut_never_the_subscription(kill_script, monkeypatch, capsys):
    az = Faulty(_cancel_of_a_fails, experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    code, out = _main(kill_script, monkeypatch, capsys, az)
    assert code == 1 and "kill INCOMPLETE" in out.err
    assert "!! cancel:" in out.err and "exp-a" in out.err and "experiments cancelled" not in out.out
    assert az.experiments["exp-b"] == ["Cancelled"]
    assert CONTRACT not in out.out + out.err


def test_the_cancel_step_alone_raises_after_its_loop(kill_script):
    """The step itself, outside kill(): it raises once every experiment is seen, never before."""
    az = Faulty(_cancel_of_a_fails, experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    _revoke, cancel, _stop, _close = kill_script.steps("oid-1", VM, subscription=CONTRACT, run=az,
                                                       say=lambda line: None, inflight=[])
    with pytest.raises(RuntimeError, match="exp-a"):
        cancel()
    assert az.experiments["exp-b"] == ["Cancelled"]


# ── A long cause: the subscription redacted before the cut, never a prefix of it printed (M9404) ──

def _long_refusal(args, path):
    """A refused cancel as az prints it: its scope names the subscription, which straddles the 300th
    character of the cause (« RuntimeError: » and the message), where the cause is cut."""
    if not (args[:3] == ["rest", "--method", "post"] and path.endswith("/exp-a/cancel")):
        return None
    head = "az rest --method post … exit 1: (AuthorizationFailed) the client has no authorization over scope "
    scope = f"/subscriptions/{CONTRACT}/resourceGroups/rg-celebrimbor/providers/Microsoft.Chaos"
    pad = 292 - len("RuntimeError: ") - len(head) - len("/subscriptions/")
    return RuntimeError(head.replace("over scope ", "x" * pad + " over scope ") + scope)


def test_a_long_cause_never_prints_a_prefix_of_the_subscription(kill_script, monkeypatch, capsys):
    """M124: the cause is redacted, then cut at 300 characters — never cut first, a prefix of the
    subscription left where the whole one was looked for."""
    az = Faulty(_long_refusal, experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    failures, _, _ = _kill(kill_script, az)
    failed = _failed(failures)
    assert len(failed) == 1 and "exp-a" in failed[0] and CONTRACT[:5] not in failed[0]
    az = Faulty(_long_refusal, experiments={"exp-a": ["Running"], "exp-b": ["Running"]})
    code, out = _main(kill_script, monkeypatch, capsys, az)
    assert code == 1 and "!! cancel:" in out.err and "exp-a" in out.err
    assert CONTRACT[:5] not in out.out + out.err
