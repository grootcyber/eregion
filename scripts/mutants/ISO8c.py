"""ISO8c (#1767): the rejudges ISO8b promised, kept — a rejudge on a record that does not read is kept for the
next pass, never « nothing to judge again » (M554); the watch's case 1 whose record does not read at the
decision takes Q17's path, said and judged again (M555); a mark « acted on » that does not read is a record
that does not read, never « never acted on » (M556); a deallocation event that names another requester unties
its operation (M557). Measured by tests/unit/test_recovery_rejudge.py."""
PRE = "glorfindel/release_precondition.py"
WATCH = "glorfindel/recovery_watch.py"
_T = "tests/unit/test_recovery_rejudge.py"

MUTANTS = [
    ("M554", "the rejudge reads the record permissively again: one that does not read is « nothing to judge "
     "again », the request dropped, the job never judged again (ISO8c, P2)", WATCH,
     "            data = _load(strict=True)          # ISO8c (P2): never {} for a record that does not read\n",
     "            data = _load()\n"),
    ("M555", "the watch's verdict that can't be read at the decision swallowed: the card says the generic text, "
     "the job never judged again (ISO8c, P1)", PRE,
     '        return "", unreadable(exc)\n', '        return "", ""\n'),
    ("M556", "a mark « acted on » that is not an object of texts reads as « never acted on »: the lift goes on a "
     "record that does not read (ISO8c, B1)", WATCH,
     "            raise ValueError(f\"a mark 'acted on' that does not read ({type(acted).__name__})\")\n",
     "            continue\n"),
    ("M557", "the raw requester of another's deallocation event ignored: an operation that names another "
     "requester (a UPN) ties the command to the restore (ISO8c, B2)", WATCH,
     '        named = {str(e.get("caller") or "").strip() for e in events if not set(e.get("callers") or []) '
     '& who}\n',
     "        named = set()\n"),
]

TESTS = {
    "M554": f"{_T}::test_a_rejudge_on_an_unreadable_record_is_kept_until_the_record_reads "
            f"{_T}::test_a_rejudge_on_an_unreadable_record_waits_for_it_pass_after_pass",
    "M555": f"{_T}::test_case_1_on_an_unreadable_record_is_said_and_judged_again",
    "M556": f"{_T}::test_a_malformed_acted_on_mark_holds_the_lift "
            f"{_T}::test_a_malformed_mark_is_never_overwritten_by_the_gesture",
    "M557": f"{_T}::test_a_deallocation_naming_another_requester_ties_nothing",
}
