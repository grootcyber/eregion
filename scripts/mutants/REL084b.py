"""REL084b (#1939): the gesture reads the door again up to the real clock, or the verdict's moment, never
before. M5175: the gesture reads it up to the verdict's moment alone; a third party acting after the verdict,
before the gesture, falls outside that read and an exercise lifts with it seen (the cases the release gate's run
found, frozen)."""
PRE = "glorfindel/release_precondition.py"

MUTANTS = [
    ("M5175", "the gesture reads the door again up to the verdict's moment alone, not the real clock (REL084b)",
     PRE, "now = max(time.time(), lift_facts._epoch(verdict.get(\"noted_at\")) or 0.0)",
     "now = lift_facts._epoch(verdict.get(\"noted_at\")) or 0.0"),
]
TESTS = {
    "M5175": "tests/unit/test_invariants_lift.py::test_a_third_party_after_the_exercise_verdict_holds_the_gesture",
}
