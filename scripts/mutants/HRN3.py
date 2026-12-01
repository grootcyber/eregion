"""HRN3 (#1450): the harness's attestation refreshed, the lock unchanged (scripts/harness_attest.py --refresh) —
one pass under the probe's ceiling, judged against the signed attestation of the release in service by the CD's
own rule (eregion_cd.attested), written only without a drift.
M9028–M9032: a changed lock refreshed; today's run judged against itself (a drift made the reference); an
attestation believed unsigned; the run without its ceiling; a case new to the harness judged against nothing.
Measured by tests/unit/test_harness_refresh.py."""
ATT = "scripts/harness_attest.py"
_T = "tests/unit/test_harness_refresh.py"

MUTANTS = [
    ("M9028", "a lock that changed since the release in service refreshed instead of sent back to the two-lock "
     "mode (HRN3)", ATT,
     "        if hashlib.sha256(reference_lock(tag)).digest() != hashlib.sha256(mine).digest():\n",
     "        if False:\n"),
    ("M9029", "today's run judged against itself: the drift of 23/11 written as the new reference (HRN3)", ATT,
     "            j = judged(cd, today, signed, model, tag, day)\n",
     "            j = judged(cd, today, today, model, tag, day)\n"),
    ("M9030", "the attestation of the release believed without its signature (HRN3)", ATT,
     "            cd.pim.verify_blob(att, sig, pinned, cosign)\n",
     "            pass\n"),
    ("M9031", "the refresh's paid pass run without its ceiling (HRN3)", ATT,
     '                           "--max-usd", f"{args.max_usd:g}",\n',
     ""),
    ("M9032", "a case new to the harness judged against an attestation that lacks it: every refresh refused "
     "once the harness grows (HRN3)", ATT,
     "    both = [lb for lb in t if s.get(lb) == t[lb]]\n",
     "    both = list(t)\n"),
]
TESTS = {
    "M9028": f"{_T}::test_a_changed_lock_sends_back_to_the_two_lock_mode",
    "M9029": f"{_T}::test_a_drift_writes_nothing_and_names_the_cases",
    "M9030": f"{_T}::test_without_a_signed_attestation_nothing_runs",
    "M9031": f"{_T}::test_an_unchanged_lock_without_drift_writes_the_attestation_dated_today",
    "M9032": f"{_T}::test_a_case_new_to_the_harness_is_said_never_judged",
}
