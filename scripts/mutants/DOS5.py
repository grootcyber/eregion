"""DOS5 (#1309): the dossier's facts of KQL — the guest's series by minute beside the host's, on the minute DH5
measured; the recurrence over ten days and its crossing with the vault's backups; the guest's context; the
logins (glorfindel/enquiry/guest.py, glorfindel/dossier_guest.py, glorfindel/dossier_pass.py). Each query on an
absolute window, its values checked literals (SEC4c), on this VM alone, on their own budget of Log Analytics,
apart from the detection's (the maintainer's decision of 29/11, « un budget à lui ») and from ARM's strict order;
a query that fails, is held or answers in another shape is said, never empty, never absent. M6990–M6994 (the five
of §11), M8406–M8409 and, from the review, M8423–M8427 and M8452–M8453, measured by tests/unit/test_dossier_kql.py."""
GUEST = "glorfindel/dossier_guest.py"
READS = "glorfindel/enquiry/guest.py"
PASS = "glorfindel/dossier_pass.py"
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
    ("M8409", "the dossier's queries taken on the detection's budget of Log Analytics: a minute the detection fills "
     "leaves the dossier unread, and the dossier counts against the detection (DOS5, the decision of 29/11)", PASS,
     "    runner = (kql, kql_why, la_budget or read_budget.DOSSIER_LA)\n",
     "    runner = (kql, kql_why, la_budget or read_budget.LOG_ANALYTICS)\n"),
    ("M8423", "a recurrence answered without its row `couverture` said « the counter is not collected »: an answer "
     "of another shape read as a fact (DOS5, review)", GUEST,
     '    if reading.etat == catalog.LIGNES and (not part["couverture"] or "Echantillons" not in cover):\n',
     "    if False:\n"),
    ("M8424", "the guest's context answered without its row `facilites` said empty (DOS5, review)", GUEST,
     '    if d.readings["guest_context"].etat == catalog.LIGNES and cover is None:\n',
     "    if False:\n"),
    ("M8425", "the reads of KQL held by the strict order of ARM: a minute without room on ARM leaves the guest's "
     "facts unread, though their own budget has room (DOS5, review)", PASS,
     "        if kql_ids:                              # DOS5: on their own budget, whatever ARM's\n",
     "        if kql_ids and not blocked:\n"),
    ("M8426", "the VM's system not read, an absence in Syslog said empty: a Windows VM reads « no `Accepted` line » "
     "(DOS5, review)", GUEST,
     "        if blind and state == catalog.VIDE:     # catalog.says: an absence on an unknown system is no absence\n",
     "        if False:\n"),
    ("M8427", "the facts of KQL left waiting for good once ARM's steps are not composed: no pass reads or settles "
     "them again (DOS5, review)", PASS,
     '        return {**doc, "lectures": lec, "faits": [_settle_kql(f, t, now) for f in _merged(doc, [summary])]}\n',
     '        return {**doc, "lectures": lec, "faits": _merged(doc, [summary])}\n'),
    ("M8452", "a read held by its budget left for the next mark: dossiers of one incident arriving together, "
     "the later ones stay « not composed » though the budget has room (DOS5, review, third round)", PASS,
     "    held = set(lec.get(\"kql_tenues\") or []) if room else set()\n",
     "    held = set()\n"),
    ("M8453", "F1's summary written before the reads of KQL: « 0 requête(s) KQL », their states absent (DOS5, "
     "review, third round)", PASS,
     "    if lec.get(\"etat\") == DONE:\n        new.append(_done(lec, now))\n",
     ""),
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
    "M8409": f"{_T}::test_the_dossier_s_queries_take_their_own_budget_never_the_detection_s",
    "M8423": f"{_T}::test_an_answer_of_another_shape_is_unreadable_never_a_false_fact",
    "M8424": f"{_T}::test_an_answer_of_another_shape_is_unreadable_never_a_false_fact",
    "M8425": f"{_T}::test_the_reads_of_kql_never_wait_behind_arm_and_never_say_not_composed_for_it",
    "M8426": f"{_T}::test_the_vm_s_system_not_read_keeps_syslog_s_rows_and_never_says_its_absence_empty",
    "M8427": f"{_T}::test_a_dossier_not_composed_on_arm_keeps_its_facts_of_kql_and_settles_what_waits",
    "M8452": f"{_T}::test_dossiers_arriving_together_each_reads_whole_as_its_budget_has_room "
             f"{_T}::test_the_dossier_s_budget_held_the_facts_say_not_composed_its_variable_and_are_read_again",
    "M8453": f"{_T}::test_f1_s_summary_says_the_queries_and_the_states_of_kql_of_its_pass",
}
