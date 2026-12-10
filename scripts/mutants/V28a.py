"""V28a (#1946, part of #638): the watch reads Microsoft Graph only with a token within its reads
(glorfindel/providers/azure/graph.py, `WatchReader`, `watch_refusal`). M6012 widens the list (a read beyond the
watch's taken), M6013 takes a user's token (scopes), M6014 ignores a directory role (`wids`), M6015 reads Graph
with a token refused, M6016 refuses without saying it in the watch's log, M6017 judges the first token only (a
right added at the renewal never seen, a right taken away never giving the reads back), M6018 gives the watch a
reader that judges nothing, M6019 takes roles or wids that are no lists. Measured by
tests/unit/test_watch_graph_rights.py (a fake credential, a fake HTTP session that holds every request)."""
_T = "tests/unit/test_watch_graph_rights.py"
G = "glorfindel/providers/azure/graph.py"

MUTANTS = [
    ("M6012", "the watch's list widened: a read beyond its own (Directory.Read.All) taken (V28a)", G,
     'WATCH_ALSO = frozenset({"AuditLog.Read.All"})\n',
     'WATCH_ALSO = frozenset({"AuditLog.Read.All", "Directory.Read.All"})\n'),
    ("M6013", "a user's token (scopes) taken for the watch's application (V28a)", G,
     '    if "scp" in claims:\n        return "a user\'s token (scopes), not an application\'s"\n',
     ""),
    ("M6014", "a directory role in the watch's token ignored (V28a)", G,
     "    if directory:\n",
     "    if False:\n"),
    ("M6015", "Graph read with the watch's token refused (V28a)", G,
     "        if why:\n            raise Unreadable(f\"the watch's Graph token refused: {why}\", \"right\", refused=why)\n",
     ""),
    ("M6016", "the refusal of the watch's token not said in its log (V28a)", G,
     '        _log.warning("watch: Microsoft Graph not read with its token, refused (V28a): %s',
     '        _log.debug("watch: Microsoft Graph not read with its token, refused (V28a): %s'),
    ("M6017", "the watch's token judged once, at the first: a renewal never judged again (V28a)", G,
     "        if judged is None or token != judged[0]:\n",
     "        if judged is None:\n"),
    ("M6018", "the watch's reader of its own tenant judges no token (V28a)", G,
     "    return WatchReader()\n",
     "    return GraphReader()\n"),
    ("M6019", "roles or wids that are no lists taken in the watch's token (V28a)", G,
     "    if not isinstance(roles, list) or not isinstance(wids, list):\n        return \"its token's roles are not lists\"\n",
     ""),
]

TESTS = {
    "M6012": f"{_T}::test_a_right_beyond_its_reads_is_refused_and_named {_T}::test_the_list_is_the_four_reads_and_auditlog_alone",
    "M6013": f"{_T}::test_a_token_of_another_form_is_refused {_T}::test_the_logs_freshness_says_the_refusal_not_no_token",
    "M6014": f"{_T}::test_a_token_of_another_form_is_refused",
    "M6015": f"{_T}::test_a_right_beyond_its_reads_is_refused_and_named {_T}::test_a_refused_token_reads_no_page_of_a_list "
             f"{_T}::test_verify_says_unreadable_with_the_right_never_held",
    "M6016": f"{_T}::test_a_right_beyond_its_reads_is_refused_and_named {_T}::test_one_token_is_said_once_however_many_reads",
    "M6017": f"{_T}::test_a_new_token_within_its_reads_gives_the_reads_back {_T}::test_a_right_added_at_the_renewal_is_seen",
    "M6018": f"{_T}::test_the_watchs_reader_of_its_own_tenant_judges_its_token",
    "M6019": f"{_T}::test_a_token_of_another_form_is_refused",
}
