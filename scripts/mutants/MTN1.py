"""MTN1 (#2087): scripts/mutant_anchors.py said nothing of a test a mutant names that the tree no longer
holds — a test renamed or removed, a test file renamed — and the unmutated run of its target failed at
the night's pass or the release gate only. M2625 puts the check out of check(), M2626 skips the
file's own check (a file the tree lost, named whole, passes), M2627 no longer reads a node's class.
Measured by tests/unit/test_mutant_anchors.py."""
_MA = "tests/unit/test_mutant_anchors.py::"
_SA = "scripts/mutant_anchors.py"
MUTANTS = [
    ("M2625", "the check of the tests a mutant names never called by check(): a stale name passes before the push (MTN1)",
     _SA,
     "    faults += named_faults(mc, root, tracked)\n",
     ""),
    ("M2626", "a test file the tree lost, or untracked, never said: a file named whole passes (MTN1)",
     _SA,
     "            if not ((path in tracked and (root / path).is_file()) or (root / path).is_dir()):\n"
     "                lost.add(path)\n"
     "                faults.append(f\"{mid}: its test file {path} is missing, or not tracked by git ({where})\")\n"
     "            elif \"::\" in word and not defines(root, word, cache):\n",
     "            if \"::\" in word and not defines(root, word, cache):\n"),
    ("M2627", "a node's class not read: a method named under a class its file lost passes (MTN1)",
     _SA,
     "    return bool(name) and found is not None and name in found[0] and all(c in found[1] for c in classes)\n",
     "    return bool(name) and found is not None and name in found[0]\n"),
]
TESTS = {
    "M2625": f"{_MA}test_mutant_anchors_reports_a_test_a_mutant_names_that_its_file_lost",
    "M2626": f"{_MA}test_a_test_file_a_mutant_names_that_the_tree_lost_is_a_fault",
    "M2627": f"{_MA}test_a_method_or_a_class_a_mutant_names_that_its_file_no_longer_defines_is_a_fault",
}
