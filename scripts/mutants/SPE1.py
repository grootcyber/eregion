"""SPE1 (#1457): a failed Stratus phase says what Stratus answered — stderr, else stdout."""
HOST = "annatar/executors/stratus_host.py"
_T = "tests/unit/test_annatar_stratus.py"

MUTANTS = [
    ("M9037", "a failed Stratus phase says its stderr only, stdout (Terraform's error) lost (SPE1)", HOST,
     "detail = err.strip() or out.strip()", "detail = err.strip()"),
    ("M9038", "a failed Stratus phase says stdout before a stderr that said something (SPE1)", HOST,
     "detail = err.strip() or out.strip()", "detail = out.strip() or err.strip()"),
    ("M9039", "a failed Stratus phase keeps the start of a long answer, not its end (SPE1)", HOST,
     "exited {rc}: {detail[-600:]}", "exited {rc}: {detail[:600]}"),
]
TESTS = {
    "M9037": f"{_T}::test_a_failed_phase_says_what_stratus_answered",
    "M9038": f"{_T}::test_a_failed_phase_says_what_stratus_answered",
    "M9039": f"{_T}::test_a_failed_phase_keeps_the_end_of_a_long_answer",
}
