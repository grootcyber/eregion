"""DOS5 (#1309): the dossier's facts of KQL — the guest's series by minute beside the host's, on the minute DH5
measured; the recurrence over ten days and its crossing with the vault's backups; the guest's context; the
logins (glorfindel/enquiry/guest.py, glorfindel/dossier_guest.py, glorfindel/dossier_pass.py). Each query on an
absolute window, its values checked literals (SEC4c), on this VM alone, on Log Analytics' budget shared with
the detection; a query that fails or is held is said, never empty, never absent. M6990–M6994 (the five of §11)
and M8406–M8409, measured by tests/unit/test_dossier_kql.py."""
GUEST = "glorfindel/dossier_guest.py"
READS = "glorfindel/enquiry/guest.py"
_T = "tests/unit/test_dossier_kql.py"

MUTANTS = [
    ("M6990", "the guest's series compared to its peak rather than to its minute: a burst of 20 s set against "
     "the host's minute mean (DOS5, §11)", GUEST,
     '        mean = _num(g.get("moyenne_mbs"))\n',
     '        mean = _num(g.get("max_mbs"))\n'),
    ("M6991", "the filter `startswith \"Accepted \"` relaxed: any line holding the word counted as a login "
     "(DOS5, §11)", READS,
     '| extend Accepte = Facility == "auth" and SyslogMessage startswith "Accepted ",\n',
     '| extend Accepte = Facility == "auth" and SyslogMessage has "Accepted",\n'),
    ("M6992", "the VM's id written in the query out of its literal (DOS5, §11, SEC4c)", GUEST,
     '    vm_lit = kql.literal(catalog.PARAMS["vm"].check(vm))\n',
     '    vm_lit = catalog.PARAMS["vm"].check(vm)\n'),
    ("M6993", "the recurrence read on every VM of the workspace: another VM's nights counted as this one's "
     "(DOS5, §11)", READS,
     "let ecritures = Perf\n| where TimeGenerated between (debut .. fin)\n| where _ResourceId =~ {vm}\n",
     "let ecritures = Perf\n| where TimeGenerated between (debut .. fin)\n"),
    ("M6994", "« forgeable » taken off Syslog: a line any local process writes read as a measure (DOS5, §11)",
     READS,
     "SYSLOG_AUTHOR = GUEST_FORGEABLE\n",
     "SYSLOG_AUTHOR = GUEST_PROVOCABLE\n"),
    ("M8406", "the host's minute not shifted: the host's 02:34 set beside the guest's 02:34, where the host says "
     "it at 02:35 (DOS5, DH5, DH13)", GUEST,
     "HOST_SHIFT = timedelta(minutes=1)\n",
     "HOST_SHIFT = timedelta(0)\n"),
    ("M8407", "the windows anchored on the moment of the read, not on the signal: read late, the queries look "
     "past the minutes that mattered (DOS5)", GUEST,
     "    start, end = catalog.window(GUEST_READS[read_id], _utc(t))\n",
     "    start, end = catalog.window(GUEST_READS[read_id], _utc(now))\n"),
    ("M8408", "a query that fails written as no row: « no `Accepted` line », « no recurrence » where nothing was "
     "read (DOS5)", GUEST,
     "        return catalog.Reading(read_id, catalog.ECHEC, why=FAILED.format(_cut(_first(exc), 200))), 1\n",
     "        return catalog.outcome(read, [], system=system, at=_utc(t), now=_utc(now)), 1\n"),
    ("M8409", "the dossier's queries past half the minute: the dossier takes what the detection keeps "
     "(DOS5, the decisions of 24/11)", GUEST,
     "    if used + 1 > max(1, cap // 2) or not budget.take(1, WHO):\n",
     "    if not budget.take(1, WHO):\n"),
]

TESTS = {
    "M6990": f"{_T}::test_the_host_beside_the_guest_compares_the_minute_mean_on_the_shifted_minute",
    "M6991": f"{_T}::test_the_accepted_filter_is_sshd_s_own_wording_at_the_start_of_its_line",
    "M6992": f"{_T}::test_each_query_reads_this_vm_alone_its_id_a_checked_literal",
    "M6993": f"{_T}::test_each_query_reads_this_vm_alone_its_id_a_checked_literal",
    "M6994": f"{_T}::test_syslog_s_facts_are_forgeable_perf_s_provocable",
    "M8406": f"{_T}::test_the_host_beside_the_guest_compares_the_minute_mean_on_the_shifted_minute",
    "M8407": f"{_T}::test_each_query_reads_an_absolute_window_anchored_on_the_signal",
    "M8408": f"{_T}::test_a_query_that_fails_is_unreadable_never_empty",
    "M8409": f"{_T}::test_the_budget_held_by_the_detection_the_facts_are_not_composed_said_and_read_again",
}
