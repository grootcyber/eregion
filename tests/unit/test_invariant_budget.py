"""NGT2 (#1941): an invariant machine's time budget (tests/unit/invariant_budget.py).

Without GLORFINDEL_INVARIANT_BUDGET_S, one run as before; with it, batches of a seed each, the budget read
between two of them: the machine stops under it, green, and says what it played of what it was asked; a
counterexample stays red, with the seed that replays it. Read on what the runs received and what was said —
a fake clock and run, then a real toy machine under Hypothesis.
"""
from __future__ import annotations

import re
import time

import pytest
from hypothesis import Phase, settings
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, run_state_machine_as_test

from . import invariant_budget as ib

_SEED = "_hypothesis_internal_use_seed"


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class _Machine:
    """Stands for a machine's class: what the runs read of it is its seed attribute."""


def _runs(clock: _Clock, seconds: float | list[float], fail_at: int | None = None):
    """A fake `run_state_machine_as_test`: each call takes `seconds` on the clock (or the call's own, from a
    list), records the batch's seed and size, and the call `fail_at` fails."""
    calls: list[tuple[int | None, int]] = []

    def run(machine, settings):
        calls.append((getattr(machine, _SEED, None), settings.max_examples))
        clock.now += seconds[len(calls) - 1] if isinstance(seconds, list) else seconds
        if fail_at is not None and len(calls) - 1 == fail_at:
            raise AssertionError("I7: a counterexample")
    return run, calls


def _machine(seed: int | None = 123):
    cls = type("_Machine", (_Machine,), {})
    if seed is not None:
        setattr(cls, _SEED, seed)
    return cls


def _budgeted(machine, run, env, clock, said, asked=50):
    return ib.budgeted(machine, settings(max_examples=asked, database=None), run, name="Azure machine",
                       path="tests/unit/test_invariants.py", env=env, clock=clock, out=lambda t, **_: said.append(t))


def test_without_a_budget_the_machine_runs_once_as_before():
    clock, said, machine = _Clock(), [], _machine()
    run, calls = _runs(clock, 3)
    assert _budgeted(machine, run, {}, clock, said) is None
    assert calls == [(123, 50)] and said == []
    assert getattr(machine, _SEED) == 123


def test_a_short_budget_stops_the_machine_green_and_says_what_it_played():
    clock, said, machine = _Clock(), [], _machine()
    run, calls = _runs(clock, 3)
    count = _budgeted(machine, run, {ib.BUDGET_VAR: "10", ib.BATCH_VAR: "10"}, clock, said)
    # 0 s, 3 s, 6 s: a batch starts while it can end under 10 s; at 9 s, the next would end at 12.
    assert [size for _, size in calls] == [10, 10, 10]
    assert (count.played, count.asked, count.reached) == (30, 50, True)
    assert said == ["NGT2 Azure machine: 30/50 sequences, budget reached (9 s of 10 s), seed 123"]
    assert getattr(machine, _SEED) == 123           # the run's seed given back to the machine


def test_the_longest_batch_seen_decides_never_the_last():
    """NGT2b (#1945): a slow batch, then quick ones — the next starts only if the longest seen still fits. The last
    one's time would let a batch start at 7 s that, as slow as the first, would end at 11 s, past the budget."""
    clock, said, machine = _Clock(), [], _machine()
    run, calls = _runs(clock, [4, 1, 1, 1, 1])
    count = _budgeted(machine, run, {ib.BUDGET_VAR: "8", ib.BATCH_VAR: "10"}, clock, said)
    # 0 s: the first starts; 4 s: 4 + 4 = 8 fits; 5 s: 5 + 4 = 9 does not (the last, 1 s, would say 6).
    assert [size for _, size in calls] == [10, 10]
    assert (count.played, count.reached) == (20, True)
    assert said == ["NGT2 Azure machine: 20/50 sequences, budget reached (5 s of 8 s), seed 123"]


def test_a_budget_wide_enough_plays_everything_and_says_it_was_not_reached(tmp_path):
    clock, said, machine = _Clock(), [], _machine()
    run, calls = _runs(clock, 1)
    summary = tmp_path / "summary.md"
    env = {ib.BUDGET_VAR: "600", ib.BATCH_VAR: "20", ib.SLICE_VAR: "2", "GITHUB_STEP_SUMMARY": str(summary)}
    count = _budgeted(machine, run, env, clock, said)
    assert [size for _, size in calls] == [20, 20, 10]
    assert (count.played, count.reached) == (50, False)
    line = "NGT2 Azure machine, slice 2: 50/50 sequences, budget not reached (3 s of 600 s), seed 123"
    assert said == [line] and line in summary.read_text()


def test_the_batches_are_the_seed_s_own_never_the_clock_s():
    """Two runs of one seed play the same batches, the first under the seed itself; another seed, others."""
    def seeds(seed, seconds):
        clock = _Clock()
        run, calls = _runs(clock, seconds)
        _budgeted(_machine(seed), run, {ib.BUDGET_VAR: "100", ib.BATCH_VAR: "10"}, clock, [])
        return [s for s, _ in calls]
    fast, slow = seeds(123, 1), seeds(123, 30)
    assert fast[0] == 123 and len(set(fast)) == 5
    assert slow == fast[:len(slow)] and len(slow) < len(fast)
    assert set(seeds(124, 1)).isdisjoint(fast)
    assert all(0 <= s < ib.BOUND for s in fast)


def test_a_counterexample_stays_red_with_the_seed_that_replays_it(tmp_path):
    clock, said, machine = _Clock(), [], _machine()
    run, calls = _runs(clock, 1, fail_at=2)
    summary = tmp_path / "summary.md"
    env = {ib.BUDGET_VAR: "600", ib.BATCH_VAR: "10", "GITHUB_STEP_SUMMARY": str(summary)}
    with pytest.raises(AssertionError, match="I7") as raised:
        _budgeted(machine, run, env, clock, said)
    seed = calls[2][0]
    assert seed == ib.batch_seed(123, 2) != 123
    text = (f"NGT2 Azure machine: a red in batch 2 (sequences 21-30) after 20/50 sequences, seed 123 (the run's, "
            f"said by SEED1; this batch replays by its own seed and size) — its batch "
            f"seed {seed}, 10 sequences: replay EREGION_HYPOTHESIS_SEED={seed} GLORFINDEL_INVARIANT_EXAMPLES=10 "
            f"python -m pytest tests/unit/test_invariants.py -q -s")
    assert said == [text] and text in raised.value.__notes__ and text in summary.read_text()
    assert getattr(machine, _SEED) == 123


def test_a_machine_without_a_seed_of_its_own_gets_one_drawn_and_keeps_none():
    clock, said, machine = _Clock(), [], _machine(None)
    run, calls = _runs(clock, 1)
    count = _budgeted(machine, run, {ib.BUDGET_VAR: "600"}, clock, said, asked=5)
    assert calls == [(count.seed, 5)] and f"seed {count.seed}" in said[0]
    assert _SEED not in machine.__dict__


@pytest.mark.parametrize("value", ["0", "-5", "soon", "nan", "inf"])
def test_a_budget_that_reads_as_none_is_an_error_never_no_budget(value):
    with pytest.raises(ValueError, match=ib.BUDGET_VAR):
        ib.budget({ib.BUDGET_VAR: value})


@pytest.mark.parametrize("value", ["0", "-5", "1.5", "lots"])
def test_a_batch_that_reads_as_none_is_an_error(value):
    with pytest.raises(ValueError, match=ib.BATCH_VAR):
        ib.batch_size({ib.BATCH_VAR: value})


def test_the_batches_cover_what_is_asked():
    assert ib.batches(5000, 500) == [500] * 10
    assert ib.batches(1234, 500) == [500, 500, 234]
    assert ib.batches(60, 500) == [60]


# ── A real machine under Hypothesis ──────────────────────────────────────────────────────────────

class _Slow(RuleBasedStateMachine):
    """A toy machine whose steps take time: the budget must stop it."""

    @rule()
    def step(self):
        time.sleep(0.002)


class _Broken(RuleBasedStateMachine):
    """A toy machine that breaks after a few steps: its counterexample must stay red, its seed replay it."""

    def __init__(self):
        super().__init__()
        self.steps = 0

    @rule()
    def step(self):
        self.steps += 1

    @invariant()
    def few_steps(self):
        assert self.steps < 3, "T1: three steps"


def _toy(asked):
    return settings(max_examples=asked, stateful_step_count=10, deadline=None, database=None,
                    phases=[Phase.generate, Phase.shrink])


def test_a_real_machine_stops_under_its_budget_green(capsys):
    began = time.monotonic()
    count = ib.budgeted(_Slow, _toy(100_000), run_state_machine_as_test, name="toy machine", path="here",
                        env={ib.BUDGET_VAR: "1", ib.BATCH_VAR: "20"})
    spent = time.monotonic() - began
    assert count.reached and 0 < count.played < 100_000 and count.played % 20 == 0
    # Under the budget, give or take a batch's variance (a loaded runner): without it, 100 000 sequences.
    assert spent < 1 + 2
    assert f"{count.played}/100000 sequences, budget reached" in capsys.readouterr().out


def test_a_real_counterexample_is_red_and_its_batch_seed_replays_it(capsys):
    with pytest.raises(AssertionError, match="T1") as raised:
        ib.budgeted(_Broken, _toy(1000), run_state_machine_as_test, name="toy machine", path="here",
                    env={ib.BUDGET_VAR: "60", ib.BATCH_VAR: "50"})
    note = next(n for n in raised.value.__notes__ if n.startswith("NGT2 toy machine: a red"))
    seed, size = map(int, re.search(r"EREGION_HYPOTHESIS_SEED=(\d+) GLORFINDEL_INVARIANT_EXAMPLES=(\d+)",
                                    note).groups())
    # Alone, without a budget, under its batch's seed and size: the same counterexample.
    _Broken._hypothesis_internal_use_seed = seed
    try:
        with pytest.raises(AssertionError, match="T1"):
            run_state_machine_as_test(_Broken, settings=_toy(size))
    finally:
        del _Broken._hypothesis_internal_use_seed


# ── The harness never inherits the night's variables (NGT2b, #1945) ──────────────────────────────────

def test_the_harness_runs_its_machines_without_the_night_s_slice_budget_or_batch(monkeypatch, tmp_path):
    """scripts/mutation_check.py, run where a night's step set them: its runs get none of them — a slice past the
    first would draw over the round's seed, a budget would stop a mutated machine short of its EXAMPLES."""
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "scripts" / "mutation_check.py"
    spec = importlib.util.spec_from_file_location("mutation_check_ngt2b", path)
    mc = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "mutation_check_ngt2b", mc)
    spec.loader.exec_module(mc)
    for name, value in ((ib.SLICE_VAR, "2"), (ib.BUDGET_VAR, "60"), (ib.BATCH_VAR, "10"), (ib.SEED_VAR, "7")):
        monkeypatch.setenv(name, value)
    seen = []
    monkeypatch.setattr(mc, "_spawn", lambda cmd, *, cwd, env, timeout=None: seen.append(env))
    mc._pytest(tmp_path, 40, "tests/unit/test_invariants.py", seed=11)
    (env,) = seen
    assert {ib.SLICE_VAR, ib.BUDGET_VAR, ib.BATCH_VAR} & set(env) == set()
    assert (env[ib.SEED_VAR], env["GLORFINDEL_INVARIANT_EXAMPLES"]) == ("11", "40")
