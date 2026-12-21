"""SRX1 (#2148): what a Stratus phase printed is masked — in the detonator before its response
leaves the sandbox, on the bridge before it is shown and before a failed phase's error. M7327–M7329,
measured by tests/unit/test_annatar_stratus_output.py."""
DET = "annatar/executors/stratus_detonator.py"
HOST = "annatar/executors/stratus_host.py"
_T = "tests/unit/test_annatar_stratus_output.py"

MUTANTS = [
    ("M7327", "the detonator answers with Stratus' output unmasked: a password it logged leaves the "
     "sandbox, written in the run's box (SRX1)", DET,
     '"stdout": mask_output(out), "stderr": mask_output(err),', '"stdout": out, "stderr": err,'),
    ("M7328", "the bridge shows what Stratus answered unmasked: a password on the operator's "
     "terminal (SRX1)", HOST,
     "        answered = mask_output(out)\n", "        answered = out\n"),
    ("M7329", "a failed phase's error carries Stratus' output unmasked: a password on screen and in "
     "a campaign's manifest (SRX1)", HOST,
     "            detail = mask_output(detail)\n", ""),
]
TESTS = {
    "M7327": f"{_T}::test_the_detonator_answers_with_the_output_masked",
    "M7328": f"{_T}::test_the_bridge_shows_the_last_lines_masked_and_whole",
    "M7329": f"{_T}::test_a_failed_phase_says_no_value_in_its_error",
}
