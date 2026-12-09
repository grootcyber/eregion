"""The invariants with the grouped pair's switch on (BLK2b2, docs/design/blocage-groupe.md §11).

The machine of test_invariants.py, unchanged — its rules, its faults, its moving world, its properties
(I1–I12, L1–L4, U1) and their oracles, read on the fake Azure's journal, never on the markers the code
under test leaves (A0) —, with `grouped_names.GROUPED` on for the whole sequence, its teardown's recovery
(I7) included: every block is the card's grouped pair, on the fake Azure as it is (its limits are
BLK2b4's). Rules of its own (BLK2b4, §7; BLK2b3 r1, §8): a block of the pair per address and a perimeter pair
per address, as main wrote them before the switch (the switch off for that block alone), that perimeter pair moved
past the customer's allows then migrated (F2), and the migration into the grouped pair under the drawn fault —
its oracle: the attacker's flows of every live VM never more open after it than before, fault or not (written
before it removes, the form only). What an operation keeps is said « kept: » there, « gardée » by the pair per address: the
oracles accept either, the rule named before it (`_KEPT`, test_invariants.py).

Its own file, its own factory: test_invariants.py holds Azure's machine alone (CI10b, CI12:
tests/unit/test_workflows.py), and Hypothesis keys its database by the factory's source — the two
machines never replay each other's counterexamples. This one runs with the rest of the suite (ci.yml,
the release gate's `invariants-rest`), four processes under xdist: there, its budget is capped at
XDIST_CAP sequences, whatever GLORFINDEL_INVARIANT_EXAMPLES asks — it costs what Azure's machine costs,
and CI12 measured that one, among four processes at a push's 500, past faulthandler's 480 s (workers
killed). Alone (no xdist worker), it takes the environment's whole budget. The whole budget in CI waits
for a workflow step running this file alone after the rest (like CI12), Jonathan's: the night's step
(invariants.yml) runs test_invariants.py alone. The same environment variables as test_invariants.py
(GLORFINDEL_INVARIANT_EXAMPLES, _STEPS, _DB, _STATS, _NO_SHRINK).
"""
from __future__ import annotations

import os

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import rule, run_state_machine_as_test

from glorfindel.providers.azure import grouped_names

from .test_invariants import ATTACKER, IsolationMachine, invariant_env, invariant_settings, invariant_stats


# Under xdist (PYTEST_XDIST_WORKER set), at most this many sequences: a PR's budget (CI12, BLK2b2 r3).
XDIST_CAP = 200


def grouped_settings() -> settings:
    """invariant_settings(), its budget capped at XDIST_CAP in an xdist worker; alone, the whole budget."""
    base = invariant_settings()
    if os.environ.get("PYTEST_XDIST_WORKER"):
        return settings(base, max_examples=min(base.max_examples, XDIST_CAP))
    return base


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

    @rule(data=st.data())
    def block_per_address(self, data):
        """A block of the pair per address, the switch off for it alone: what a migration moves (BLK2b4)."""
        vm, rid, fault = self._draw(data)
        grouped_names.GROUPED = False
        try:
            self._block(vm, rid, fault, data.draw(st.sampled_from([22, None]), label="threat_port"))
        finally:
            grouped_names.GROUPED = True

    @rule(data=st.data())
    def perimeter_per_address(self, data):
        """BLK2b3 r1: the subnet's block as main wrote it before the switch — the perimeter pair per address, the
        switch off for it alone —, what `migrate` moves into the NSG's list; tampered with (`tamper_with_our_rule`:
        its number past a customer allow, F2), the migration keeps it, its flows unchanged."""
        grouped_names.GROUPED = False
        try:
            self.block_perimeter(data)
        finally:
            grouped_names.GROUPED = True

    @rule(data=st.data())
    def an_old_perimeter_pair_past_an_allow(self, data):
        """A rare state made common (BLK2b3 r1 F2): the perimeter pair per address, its inbound rule moved by hand
        past the customer's allows (to 4000 and beyond, as `tamper_with_our_rule` moves it), then the migration —
        the list's number before those allows: moved, it would close what they let through; `migrate`'s oracle
        holds the flows unchanged. Drawn one by one, the three steps almost never met (M5665 unseen at 500)."""
        self.perimeter_per_address(data)
        bare = "glorfindel-block-" + ATTACKER.replace(".", "-")
        for g in self.fake.nsgs.values():
            r = g["rules"].get(bare)
            if r is not None and r["access"].lower() == "deny":
                taken = {x["priority"] for x in g["rules"].values() if x["direction"].lower() == "inbound"}
                r["priority"] = next(p for p in range(4000, 4096) if p not in taken)
        self._claims_after_a_change()
        self.migrate(data)

    @rule(data=st.data())
    def migrate(self, data):
        """BLK2b4 (§7, BLK2-Q1: the form only): the migration changes no flow — the attacker's flows of every
        live VM, read on the fake's NSGs (never on the code's marks, A0), neither more open nor more closed after
        it than before, under the drawn fault too (a migration cut short is partial: the old pair still there,
        never a flow closed in its place). By the connector's call, or by the watch's pass in `human_only`, the
        default mode (I5's named exception, r1)."""
        vm, rid, fault = self._draw(data)
        before = {v: self._attacker_flows(v, None) for v in self.live}
        if data.draw(st.booleans(), label="by the watch's pass"):
            from glorfindel.config import AutonomyConfig
            from glorfindel.response.grouped_migration import migrate_pass
            out, err = self._run(fault, lambda: {"status": migrate_pass(self.connector, AutonomyConfig())},
                                 "migrate_pass")
        else:
            out, err = self._run(fault, lambda: self.connector.migrate_grouped(rid), "migrate")
        for v in self.live:
            after = self._attacker_flows(v, None)
            opened, closed = after - before[v], before[v] - after
            assert not opened, f"BLK2b4: the migration of {vm} opened {sorted(opened)} on {v} ({out or err!r})"
            assert not closed, (f"BLK2b4: the migration of {vm} closed {sorted(closed)} on {v} — a block, not the "
                                f"form ({out or err!r})")


def test_isolation_invariants_grouped(monkeypatch):
    invariant_env(monkeypatch)
    # The switch as it is now, put back whatever the run leaves (each machine sets it on, its teardown off).
    monkeypatch.setattr(grouped_names, "GROUPED", grouped_names.GROUPED)
    run_state_machine_as_test(GroupedIsolationMachine, settings=grouped_settings())
    invariant_stats()


def test_its_budget_is_capped_under_xdist_and_whole_alone(monkeypatch):
    """CI12: under xdist, at most XDIST_CAP sequences; alone, GLORFINDEL_INVARIANT_EXAMPLES as asked."""
    for asked, under_xdist in (("500", 200), ("2000", 200), ("200", 200), ("60", 60)):
        monkeypatch.setenv("GLORFINDEL_INVARIANT_EXAMPLES", asked)
        monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")
        assert grouped_settings().max_examples == under_xdist
        monkeypatch.delenv("PYTEST_XDIST_WORKER")
        assert grouped_settings().max_examples == int(asked)
    # The rest of the run's settings are invariant_settings()'s, capped or not.
    monkeypatch.setenv("GLORFINDEL_INVARIANT_STEPS", "17")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    assert grouped_settings().stateful_step_count == 17 and grouped_settings().deadline is None
