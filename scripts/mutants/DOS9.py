"""DOS9 (#1485): F1e (`guest_context`) said unreadable at step 1 of a dossier, its reason the first line of the
SDK's refusal alone (« (BadArgumentError) The request had some invalid properties ») with « [guest, forgeable] »
written after it. The refusal now names its fault (the service's inner error), a query that fails while its
window is open waits for the next mark like a read that found nothing yet, unreadable comes from a failure over
a closed window, and the notice shows the author beside the code, apart from the why (glorfindel/dossier_guest.py,
glorfindel/dossier_notice.py). M9776–M9779, measured by tests/unit/test_dossier_kql.py and
tests/unit/test_dossier_notice.py. The correction c1 (M9798–M9801): only a failure that may pass (a 429, a 5xx, a
timeout) waits, a 400 is unreadable at once; the settling cuts its lead, never the fault; the inner error's codes
on one line (glorfindel/dossier_pass.py too)."""
GUEST = "glorfindel/dossier_guest.py"
NOTICE = "glorfindel/dossier_notice.py"
PASS = "glorfindel/dossier_pass.py"
_T = "tests/unit/test_dossier_kql.py"
_N = "tests/unit/test_dossier_notice.py"

MUTANTS = [
    ("M9776", "the reason of a refusal its first line alone: « The request had some invalid properties », the "
     "service's inner error that names the fault dropped (DOS9, #1485)", GUEST,
     "    inner = _cut(_inner(exc), INNER_CUT)\n",
     '    inner = ""\n'),
    ("M9777", "a query that fails while its window is open said unreadable at once, where a read that found "
     "nothing yet waits for the next mark (DOS9, #1485)", GUEST,
     "        if _utc(now) < done_at(read_id, t) and passing(exc):   # open, a passing failure: the next mark (DOS9)\n",
     "        if False:\n"),
    ("M9778", "every failure made a wait: a query that fails over a closed window waits for a mark that changes "
     "nothing, never unreadable from its failure (DOS9, #1485)", GUEST,
     "        if _utc(now) < done_at(read_id, t) and passing(exc):   # open, a passing failure: the next mark (DOS9)\n",
     "        if True:\n"),
    ("M9779", "the author written after the why again: « [guest, forgeable] » read as part of the refusal "
     "(DOS9, #1485)", NOTICE,
     '    if f.get("dit"):\n        line += f" — {f[\'dit\']}"\n    if why:\n        line += f" — why: {why}"\n'
     '    if str(f.get("mesure")',
     '    if f.get("dit"):\n        line = line.replace(" [guest, forgeable]", "") + f" — {f[\'dit\']}"\n'
     '    if why:\n        line += f" — why: {why}"\n'
     '    if "forgeable" in author:\n        line += " [guest, forgeable]"\n    if str(f.get("mesure")'),
    ("M9798", "every failure over an open window made a wait: a 400 « BadArgumentError », which fails the same at "
     "every mark, said waiting 35 minutes and sent four times (DOS9 c1, #1485)", GUEST,
     "        if _utc(now) < done_at(read_id, t) and passing(exc):   # open, a passing failure: the next mark (DOS9)\n",
     "        if _utc(now) < done_at(read_id, t):\n"),
    ("M9799", "the settling's lead written before the fault, the whole cut at its end: the service's message and its "
     "« (line, pos) » cut away (DOS9 c1, #1485)", PASS,
     "    return dossier._cut(LAST_FAILED, 300 - len(FAULT_SEP) - len(fault)) + FAULT_SEP + fault\n",
     "    return dossier._cut(LAST_FAILED + FAULT_SEP + fault, 300)\n"),
    ("M9800", "a read whose passing failure held it, its window open, drawn as one that found nothing yet: its "
     "failure and its why dropped from the fact (DOS9 c1, #1485)", GUEST,
     "    return reading.etat == catalog.EN_ATTENTE and reading.why.startswith(FAILED_LEAD)\n",
     "    return False\n"),
    ("M9801", "the codes of the inner error kept as the service wrote them: a line break, an escape in a why that "
     "holds on one line (DOS9 c1, #1485)", GUEST,
     '            codes.append(_line(inner["code"]))\n',
     '            codes.append(str(inner["code"]))\n'),
]

TESTS = {
    "M9776": f"{_T}::test_a_refusal_of_the_api_names_its_fault_never_only_its_family_through_the_sdk",
    "M9777": f"{_T}::test_a_query_that_fails_while_its_window_is_open_waits_and_is_read_again_at_the_next_mark",
    "M9778": f"{_T}::test_a_query_that_fails_once_its_window_closed_is_unreadable_with_its_reason "
             f"{_T}::test_a_query_that_fails_is_unreadable_never_empty",
    "M9779": f"{_N}::test_the_notice_says_the_glance_line_then_the_unreadable_first_then_what_its_step_read",
    "M9798": f"{_T}::test_a_refusal_of_the_api_while_its_window_is_open_is_unreadable_at_once_its_fault_named",
    "M9799": f"{_T}::test_a_long_fault_still_waiting_at_the_settling_keeps_its_message_its_line_and_its_position",
    "M9800": f"{_T}::test_a_query_that_fails_while_its_window_is_open_waits_and_is_read_again_at_the_next_mark",
    "M9801": f"{_T}::test_the_codes_and_the_place_of_an_inner_error_are_on_one_line_with_no_control_character",
}
