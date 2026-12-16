"""Lot IPC1 (#1981) — le canal du détonateur resserré : une boîte par run, hors de ~/runs, montée
dans le moteur et le détonateur de ce run seuls et retirée à la sortie ; le détonateur ne joue que la
suite du run (chaque phase une fois au plus, dans l'ordre du moteur), refuse le reste avec une
réponse et journalise chaque phase jouée ou refusée ; hérité de V31, le fichier filtré du détonateur
s'écrit après la garde de ~/runs.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M2286–M2291.
"""
DETONATOR = "annatar/executors/stratus_detonator.py"
MAKEFILE = "Makefile"

_TS = "tests/unit/test_annatar_stratus.py"
_TMK = "tests/unit/test_makefile_orodruin_run.py"

MUTANTS = [
    ("M2286", "the run's box goes back under ~/runs, which every container on Orodruin mounts "
     "read-write — any of them can drop a request the detonator plays (IPC1)",
     MAKEFILE,
     "ORO_IPC_ROOT = $$HOME/.eregion-ipc",
     "ORO_IPC_ROOT = $$HOME/runs/orodruin/ipc"),
    ("M2287", "the detonator no longer holds a request to the run's sequence — any phase, in any "
     "order, runs (IPC1)",
     DETONATOR,
     '        why = "not a request (a JSON object)" if malformed else sequence.refusal(phase)',
     '        why = "not a request (a JSON object)" if malformed else ""'),
    ("M2288", "a phase already played is accepted again — a second detonate runs (IPC1)",
     DETONATOR,
     '        if phase in self.played:\n            return "already played in this run"\n',
     ""),
    ("M2289", "a refused request leaves no line in the detonator's journal (IPC1)",
     DETONATOR,
     '            say(f"{head} refused: {why}")',
     "            pass"),
    ("M2290", "the detonator's filtered file is written before the guard of ~/runs again — a guard "
     "that stops leaves it behind (IPC1, inherited from V31)",
     MAKEFILE,
     "ORO_RUN_DETONATOR = $(ORO_DIRS) $(ORO_DETONATOR_ENVFILE) docker run",
     "ORO_RUN_DETONATOR = $(ORO_DETONATOR_ENVFILE) $(ORO_DIRS) docker run"),
    ("M2291", "the run's box is no longer removed on exit — its requests and journal outlive the "
     "run (IPC1)",
     MAKEFILE,
     'cat -v $$ipc/detonator.log 2>/dev/null; rm',
     'cat -v $$ipc/detonator.log 2>/dev/null; true || rm'),
]

TESTS = {
    "M2286": f"{_TMK}::test_the_box_lives_outside_runs",
    "M2287": f"{_TS}::test_a_request_off_the_sequence_is_refused_answered_and_journaled",
    "M2288": f"{_TS}::test_a_request_off_the_sequence_is_refused_answered_and_journaled",
    "M2289": f"{_TS}::test_a_request_off_the_sequence_is_refused_answered_and_journaled",
    "M2290": f"{_TMK}::test_a_dirs_guard_that_stops_leaves_no_filtered_file",
    "M2291": f"{_TMK}::test_the_box_is_removed_and_its_journal_shown_whatever_the_run_returns",
}
