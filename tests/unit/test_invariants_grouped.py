"""The invariants with the grouped pair's switch on (BLK2b2, docs/design/blocage-groupe.md §11).

The machine of test_invariants.py, unchanged — its rules, its faults, its moving world, its properties
(I1–I12, L1–L4, U1) and their oracles, read on the fake Azure's journal, never on the markers the code
under test leaves (A0) —, with `grouped_names.GROUPED` on for the whole sequence, its teardown's recovery
(I7) included: every block is the card's grouped pair, on the fake Azure as it is (its limits are
BLK2b4's). What an operation keeps is said « kept: » there, « gardée » by the pair per address: the
oracles accept either, the rule named before it (`_KEPT`, test_invariants.py).

Its own file, its own factory: test_invariants.py holds Azure's machine alone (CI10b, CI12:
tests/unit/test_workflows.py), and Hypothesis keys its database by the factory's source — the two
machines never replay each other's counterexamples. This one runs with the rest of the suite (ci.yml,
the release gate's `invariants-rest`), at their budget; the night's step (invariants.yml) runs
test_invariants.py alone. The same environment variables as test_invariants.py
(GLORFINDEL_INVARIANT_EXAMPLES, _STEPS, _DB, _STATS, _NO_SHRINK).
"""
from __future__ import annotations

from hypothesis.stateful import run_state_machine_as_test

from glorfindel.providers.azure import grouped_names

from .test_invariants import IsolationMachine, invariant_env, invariant_settings, invariant_stats


class GroupedIsolationMachine(IsolationMachine):
    """IsolationMachine, the grouped pair's switch on from its first step to the end of its teardown."""

    def __init__(self):
        super().__init__()
        self._switch_before = grouped_names.GROUPED
        grouped_names.GROUPED = True

    def teardown(self):
        try:
            super().teardown()
        finally:
            grouped_names.GROUPED = self._switch_before


def test_isolation_invariants_grouped(monkeypatch):
    invariant_env(monkeypatch)
    # The switch as it is now, put back whatever the run leaves (each machine sets it on, its teardown off).
    monkeypatch.setattr(grouped_names, "GROUPED", grouped_names.GROUPED)
    run_state_machine_as_test(GroupedIsolationMachine, settings=invariant_settings())
    invariant_stats()
