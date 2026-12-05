"""SEC-A2b (#644, points 3 to 6): the decision queue's paths held each by a test of its own
(glorfindel/decision_queue.py, glorfindel/watch/dispatch.py) — M296–M301, measured by
tests/unit/test_decision_queue_paths.py. M296, M297: the dedup's window opened by an isolation or a
block that ran, by the VM already contained (point 3). M298: a detection out of a full queue keeps
its facts, in the watch (point 4). M299, M300: a detection put back keeps its number of arrival —
neither behind those that came after it, nor the last put back served first (point 5). M301:
`card_only` read on the RulePoller's lines alone (point 6)."""
QUEUE = "glorfindel/decision_queue.py"
DISPATCH = "glorfindel/watch/dispatch.py"
_T = "tests/unit/test_decision_queue_paths.py"

MUTANTS = [
    ("M296", "an isolation or a block that ran opens no window: each next detection of the rule calls the "
     "model again (SEC-A2b, #644 point 3)", QUEUE,
     '    if (state.get("outcome") or {}).get("executed") and state.get("action") in ("isolate_vm", '
     '"block_suspicious_ip"):\n',
     "    if False:\n"),
    ("M297", "a VM already contained opens no window (SEC-A2b, #644 point 3)", QUEUE,
     '        return bool(_contained_now(state.get("signal") or {})[0])\n',
     "        return False\n"),
    ("M298", "a detection out of a full queue, in the watch: its facts never on its VM's incident — "
     "B3a's pair never complete (SEC-A2b, #644 point 4)", DISPATCH,
     '            _dq.keep_facts(_data, getattr(self.agent, "incidents", None))     # B3a: never lost\n',
     "            pass\n"),
    ("M299", "a detection put back comes in as new: behind those that came after it (SEC-A2b, #644 "
     "point 5)", QUEUE,
     "        return kept[1] if kept is not None and kept[2] is item else next(self._seq)\n",
     "        return next(self._seq)\n"),
    ("M300", "the detections put back served last in, first out — the order before SEC-A2b (#644 "
     "point 5)", QUEUE,
     "        return kept[1] if kept is not None and kept[2] is item else next(self._seq)\n",
     "        return -next(self._seq) - 1\n"),
    ("M301", "`card_only` read on any line: a line of another source saying it is never decided "
     "(SEC-A2b, #644 point 6)", QUEUE,
     '        if from_rulepoller(data) and _context(data).get("card_only"):\n',
     '        if _context(data).get("card_only"):\n'),
]

TESTS = {
    "M296": f"{_T}::test_an_isolation_or_a_block_that_ran_opens_the_window",
    "M297": f"{_T}::test_a_vm_already_isolated_opens_the_window "
            f"{_T}::test_a_source_already_blocked_opens_the_window",
    "M298": f"{_T}::test_in_the_watch_a_detection_out_of_a_full_queue_keeps_its_facts_and_its_card_is_written",
    "M299": f"{_T}::test_one_put_back_at_once_keeps_its_place_before_those_that_came_after "
            f"{_T}::test_put_back_never_puts_a_detection_before_one_that_came_before_it",
    "M300": f"{_T}::test_two_graves_put_back_are_served_in_their_order_of_arrival "
            f"{_T}::test_put_back_never_puts_a_detection_before_one_that_came_before_it",
    "M301": f"{_T}::test_a_line_of_another_source_saying_card_only_goes_the_usual_way",
}
