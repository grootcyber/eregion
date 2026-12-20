"""MTN3 (#2096): MTN2 refused every exit 4 or 5 of pytest as no measure — a mutant that breaks the
collection of the module its test node is in (a SyntaxError, an error raised on import) makes pytest
exit 4 (« found no collectors »), and the 0.8.10's release gate stopped on four such catches (M3423,
M3805, M6587, M7511). A collection error pytest says is a catch again; an exit 4 or 5 without one
stays no measure. M1356 ignores the collection error (no measure again); M1357 inverts the rule (an
exit 4 or 5 without a collection error counted caught); M1358 counts a node pytest says not found
caught when another module of the target broke (pytest says it only when it reaches the node: under
`-x`, a module that broke before it stops pytest first, and that exit 4 is a catch, MTN4); M1359
gives the night back its own copy of the rule (exit 5 refused, exit 4 counted caught). Measured by
tests/unit/test_mutant_timeout.py and tests/unit/test_mutation_night.py."""
_MT = "tests/unit/test_mutant_timeout.py::"
_MN = "tests/unit/test_mutation_night.py::"
_MC = "scripts/mutation_check.py"
MUTANTS = [
    ("M1356", "an exit 4 or 5 on a collection error the mutant caused refused as no measure: the gate stops (MTN3)",
     _MC,
     "    if why is None or collect_error(said):\n",
     "    if why is None:\n"),
    ("M1357", "the rule inverted: an exit 4 or 5 without a collection error counted a catch (MTN3)",
     _MC,
     "    if why is None or collect_error(said):\n",
     "    if why is None or not collect_error(said):\n"),
    ("M1358", "a node pytest says not found beside a module that broke counted a catch: the target's fault "
              "hidden (MTN3; under -x, a module that broke before the node stops pytest first: a catch, MTN4)",
     _MC,
     "    return None if found is None or NOT_FOUND.search(said) else found.group(1)\n",
     "    return None if found is None else found.group(1)\n"),
    ("M1359", "the night keeps its own copy of the rule: exit 5 refused, exit 4 counted a catch (MTN3)",
     "scripts/mutation_night.py",
     '    return mc.judged(target, mc._pytest(copy, examples, target, "-x", seed=seed))\n',
     '    proc = mc._pytest(copy, examples, target, "-x", seed=seed)\n'
     "    if proc.returncode == 5:\n"
     '        raise RuntimeError(f"{target}: collects no test")\n'
     "    return proc.returncode != 0\n"),
]
TESTS = {
    "M1356": f"{_MT}test_an_exit_4_or_5_on_a_collection_error_is_a_catch",
    "M1357": f"{_MT}test_an_exit_4_or_5_without_a_collection_error_is_still_no_measure "
             f"{_MT}test_a_run_that_found_no_target_is_refused_never_a_catch",
    "M1358": f"{_MT}test_a_node_not_found_beside_a_broken_module_is_still_no_measure",
    "M1359": f"{_MN}test_the_night_refuses_an_exit_4_or_5_without_a_collection_error",
}
