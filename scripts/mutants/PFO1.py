"""PFO1 (#2157): the bench's preflight asks Orodruin's rights only on an enrolled target. Orodruin gets
`runCommand/action` and `read` VM by VM, on the VMs that carry `eregion-target` alone (infra/orodruin,
`vm_injector`); a target without the tag — read in the `az vm list` that finds it — is said, named, and
needs none; an enrolled one without them, a ✗ that says `make orodruin-lock YES=1`; its tags unread,
the rights read as before. M7179–M7181, measured by tests/unit/test_bench_preflight.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as strings."""
PRE = "scripts/bench_preflight.py"
_P = "tests/unit/test_bench_preflight.py"

MUTANTS = [
    ("M7179", "the target's enrollment ignored: Orodruin's rights asked on every target again, a "
     "VM without the tag (bree, an ephemeral one) a false ✗, an enrolled one without its gesture (PFO1)", PRE,
     '    ctx.enrolled = enrolled(hits[0].get("tags"))\n',
     '    ctx.enrolled = None\n'),
    ("M7180", "the enrollment read backwards: the enrolled target said « not enrolled », its rights "
     "never read — a false ✓ (PFO1)", PRE,
     '    return any(str(k).lower() == TARGET_TAG for k in tags)\n',
     '    return not any(str(k).lower() == TARGET_TAG for k in tags)\n'),
    ("M7181", "the line of a target not enrolled without the target's name: when several VMs pass, the "
     "preflight no longer says which one needs no right (PFO1)", PRE,
     '            f"Permissions · Orodruin: {ctx.target} not enrolled (no {TARGET_TAG} tag), no injector "\n',
     '            f"Permissions · Orodruin: not enrolled (no {TARGET_TAG} tag), no injector "\n'),
]

TESTS = {
    "M7179": f"{_P}::test_an_enrolled_target_without_orodruin_s_right_is_a_failure_that_says_the_gesture",
    "M7180": f"{_P}::test_a_target_not_enrolled_needs_no_orodruin_right_and_is_named",
    "M7181": f"{_P}::test_a_target_not_enrolled_needs_no_orodruin_right_and_is_named",
}
