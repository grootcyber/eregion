"""NGT2c (#1961): what the review of the night's workflow (#1953) saw survive, on invariants.yml as main runs
it — the slices' job name, the save of each slice, the dispatch's defaults, each budget against a whole batch
and a shrink under its step's bound (docs/design/preuves.md, « Deux tranches bornées »). M6073–M6078; M6079
comes with Jonathan's patch of the workflow (the re-run's attempt in the keys).

The workflow is mutated like any file: the harness copies the tree and puts it back as it was (CIJ1, CI12).
"""
NIGHT = ".github/workflows/invariants.yml"
_W = "tests/unit/test_workflows.py::"
_NAME = _W + "test_each_job_of_the_night_is_named_as_the_issues_job_reads_it"
_SAVE = _W + "test_each_slice_saves_its_own_database_and_macos_none"
_DISPATCH = _W + "test_a_dispatch_left_at_its_defaults_plays_what_the_night_plays"
_BUDGET = _W + "test_each_machine_s_budget_holds_a_whole_batch_and_a_shrink_under_its_step_s_bound"

_EXAMPLES = ('        description: "Random sequences per machine and job (empty: 5000 per Linux slice, 10000 on macOS)"\n'
             '        default: ""\n')
_SEED = ('        description: "Hypothesis seed to replay, as a run said it (empty: draw a new one)"\n'
         '        default: ""\n')

MUTANTS = [
    ("M6073", "the slices' job named without its comma: `invariants (ubuntu-latest slice 1)`, a name the issues "
     "job does not read, a slice's counterexample without its issue (NGT2c)", NIGHT,
     "format(', slice {0}', matrix.slice)", "format(' slice {0}', matrix.slice)"),
    ("M6074", "slice 2 no longer saves its database: its counterexamples are not merged, a push never replays "
     "them (NGT2c)", NIGHT,
     "        if: always() && matrix.os == 'ubuntu-latest'\n",
     "        if: always() && matrix.os == 'ubuntu-latest' && matrix.slice != '2'\n"),
    ("M6075", "the dispatch's `examples` defaults to 10 000: each Linux slice asked for ten thousand, past its "
     "budget, a dispatch is not the night (NGT2c)", NIGHT,
     _EXAMPLES, _EXAMPLES.replace('default: ""', 'default: "10000"')),
    ("M6076", "Azure's budget at 114 min: under its watchdog (115), but a whole batch and a shrink run past its "
     "125 min bound, the step cut with its count and seed (NGT2c)", NIGHT,
     '          GLORFINDEL_INVARIANT_BUDGET_S: "6600"\n', '          GLORFINDEL_INVARIANT_BUDGET_S: "6840"\n'),
    ("M6077", "AWS's budget at 38 min: under its watchdog (40), but a whole batch and a shrink run past its 45 min "
     "bound (NGT2c)", NIGHT,
     '          GLORFINDEL_INVARIANT_BUDGET_S: "2220"\n', '          GLORFINDEL_INVARIANT_BUDGET_S: "2280"\n'),
    ("M6078", "the dispatch's `seed` defaults to a fixed one: every dispatch replays one set of sequences "
     "(NGT2c, SEED1)", NIGHT,
     _SEED, _SEED.replace('default: ""', 'default: "123456789"')),
]
TESTS = {
    "M6073": _NAME,
    "M6074": _SAVE,
    "M6075": _DISPATCH,
    "M6076": _BUDGET,
    "M6077": _BUDGET,
    "M6078": _DISPATCH,
}
