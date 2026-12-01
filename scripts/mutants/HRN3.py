"""HRN3 (#1450): the harness's attestation refreshed, the lock unchanged (scripts/harness_attest.py --refresh) —
one pass under the probe's ceiling, judged against the signed attestation of the release in service by the CD's
own rule (eregion_cd.attested), written only without a drift.
M9028–M9032: a changed lock refreshed; today's run judged against itself (a drift made the reference); an
attestation believed unsigned; the run without its ceiling; a case new to the harness judged against nothing.
M9034–M9036 (its review): more runs than the signed pass; the CD's load not put back; another number of draws.
Measured by tests/unit/test_harness_refresh.py."""
ATT = "scripts/harness_attest.py"
_T = "tests/unit/test_harness_refresh.py"

MUTANTS = [
    ("M9028", "a lock that changed since the release in service refreshed instead of sent back to the two-lock "
     "mode (HRN3)", ATT,
     "        if hashlib.sha256(reference_lock(tag)).digest() != hashlib.sha256(mine).digest():\n",
     "        if False:\n"),
    ("M9029", "today's run judged against itself: the drift of 23/11 written as the new reference (HRN3)", ATT,
     "            j = judged(cd, today, signed, model, tag, day, code_changed)\n",
     "            j = judged(cd, today, today, model, tag, day, code_changed)\n"),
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
    # After the review of HRN3 (M9034–M9036, handed out by the Orchestre).
    ("M9034", "a refresh on more runs than the signed pass: 3 right of 5 against 3 of 3 loses no draw, and a "
     "drift is written as the reference (HRN3, review)", ATT,
     "        if args.runs != int(signed.get(\"runs\") or 0):\n",
     "        if False:\n"),
    ("M9035", "the CD's load that raises leaves EREGION_CD_REPO and sys.path changed (HRN3, review)", ATT,
     "    try:\n        spec.loader.exec_module(mod)\n    finally:          # put back, a load that raised too\n",
     "    if True:\n        spec.loader.exec_module(mod)\n    if True:\n"),
    ("M9036", "a refresh drawing another number of times per decision than the signed pass (HRN3, review)", ATT,
     "        if str(signed.get(\"draws\")) != draws:\n",
     "        if False:\n"),
]
TESTS = {
    "M9028": f"{_T}::test_a_changed_lock_sends_back_to_the_two_lock_mode",
    "M9029": f"{_T}::test_a_drift_writes_nothing_and_names_the_cases",
    "M9030": f"{_T}::test_without_a_signed_attestation_nothing_runs",
    "M9031": f"{_T}::test_an_unchanged_lock_without_drift_writes_the_attestation_dated_today",
    "M9032": f"{_T}::test_a_case_new_to_the_harness_is_said_never_judged",
    "M9034": f"{_T}::test_a_refresh_runs_as_many_runs_as_the_signed_pass",
    "M9035": f"{_T}::test_loading_the_cd_puts_the_environment_and_sys_path_back",
    "M9036": f"{_T}::test_a_refresh_draws_as_many_times_as_the_signed_pass",
}
