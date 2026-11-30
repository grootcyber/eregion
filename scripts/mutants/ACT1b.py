"""ACT1b (#1381, review of Driver on ACT1): no receipt in its span is no refusal — the watch may still apply it: the
request stays under way, its pill says « NO RECEIPT YET », its lock held, its receipt read on every 15 s until it comes;
and the request is let go whatever throws. Each mutant takes a piece back: the wait past its span said as any error
(M8816), not read on (M8817), the lock let go meanwhile (M8818), the pill that never says no receipt came (M8819), no
`finally` (M8820). M8816–M8820, measured by tests/unit/test_console_mode_ask.py."""
GJS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_mode_ask.py::"

MUTANTS = [
    ("M8816", "past its span, the receipt's wait said as any error: no receipt yet taken for a refusal (ACT1b)", GJS,
     "return { ...d, pending: false, timeout: true, error: `request", "return { ...d, pending: false, error: `request"),
    ("M8817", "the receipt not read on past its span: the request said refused, its lock gone (ACT1b)", GJS,
     "    while (d.timeout) d = await _settled(", "    if (false) d = await _settled("),
    ("M8818", "the lock let go while no receipt came: a second request possible (ACT1b)", GJS,
     "_modeAsk.set(vm, { what, at: asked, pending: true, stale: true, why: '' });", "_modeAsk.set(vm, { what, at: asked, pending: false, stale: true, why: '' });"),
    ("M8819", "the pill still « TURNING ON » when no receipt came (ACT1b)", GJS,
     "  const [word, tip] = a.stale\n", "  const [word, tip] = false\n"),
    ("M8820", "no finally: a paint that throws leaves the request under way until the page reloads (ACT1b)", GJS,
     "    await refreshState();                          // the mode as the server says it now, before the pill goes\n  } finally {\n",
     "    await refreshState();                          // the mode as the server says it now, before the pill goes\n  } catch (e) { throw e; } {\n"),
]
TESTS = {
    "M8816": f"{_T}test_past_its_span_the_receipt_s_wait_says_no_receipt_never_a_refusal",
    "M8817": f"{_T}test_no_receipt_yet_keeps_the_request_under_way_until_its_receipt_comes",
    "M8818": f"{_T}test_no_receipt_yet_keeps_the_request_under_way_until_its_receipt_comes",
    "M8819": f"{_T}test_no_receipt_yet_keeps_the_request_under_way_until_its_receipt_comes",
    "M8820": f"{_T}test_the_request_is_let_go_whatever_throws",
}
