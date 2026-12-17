"""STP3 (#2060): a detection of a run's return channel is named as « Stop all » names the run's target it is
(board.detection_target) — « dedicated subscription » for a run confined to it, never its id —, and a target's last
segment is read past a final slash. Each mutant takes one place back: any target of the window said the subscription,
the window's confinement unread (M2224); any detection on a confined run said the subscription, the target unmatched
(M2225); the match by case (M2226); the API giving no name (M2227); the server's name never read by the page (M2228);
the final slash kept, a VM's name empty and its hover the name (M2229). The dedicated subscription is enrolled in
the Runs view as the watch reads it (board.dedicated_enrollment): the console's tags alone, the dedicated subscription
Not enrolled again (M2248); a refused configuration's subscription enrolled all the same (M2249); and only in a window
confined to it (the review): any window that names it enrolled, its confinement unread (M2304). M2224 to M2229, M2248,
M2249 and M2304, measured by tests/unit/test_console_exercises.py and tests/unit/test_console_signed_detections.py."""
BOARD = "eregion_console/board.py"
API = "eregion_console/api.py"
INJ = "eregion_console/static/injector.js"
_T = "tests/unit/test_console_exercises.py::"
_S = "tests/unit/test_console_signed_detections.py::"
_OTHER = _T + "test_any_other_detection_keeps_its_own_last_segment"

MUTANTS = [
    ("M2224", "any target of the window said the dedicated subscription, its confinement unread (STP3)", BOARD,
     "        if str(t).rstrip(\"/\").lower() == rid.lower() and stop_target(window, t) == DEDICATED_SUBSCRIPTION:\n",
     "        if str(t).rstrip(\"/\").lower() == rid.lower():\n"),
    ("M2225", "any detection of a confined run said the subscription, the target unmatched (STP3)", BOARD,
     "        if str(t).rstrip(\"/\").lower() == rid.lower() and stop_target(window, t) == DEDICATED_SUBSCRIPTION:\n",
     "        if stop_target(window, t) == DEDICATED_SUBSCRIPTION:\n"),
    ("M2226", "the detection matched to the target by case (STP3)", BOARD,
     "        if str(t).rstrip(\"/\").lower() == rid.lower() and stop_target(window, t) == DEDICATED_SUBSCRIPTION:\n",
     "        if str(t).rstrip(\"/\").lower() == rid and stop_target(window, t) == DEDICATED_SUBSCRIPTION:\n"),
    ("M2227", "the API gives no name, the subscription's id said again (STP3)", API,
     "board.detection_target(window, record) if isinstance(record, dict) else \"\"})", "\"\"})"),
    ("M2228", "the server's name never read by the page, the detection by its last segment (STP3)", INJ,
     "  return typeof n === 'string' && n ? n : lastSegment((x && x.detection || {}).resource_id);\n",
     "  return lastSegment((x && x.detection || {}).resource_id);\n"),
    ("M2229", "a target's final slash kept, a VM's name empty and its hover the name (STP3)", INJ,
     "const lastSegment = t => vmName(String(t ?? '').replace(/\\/+$/, ''));\n",
     "const lastSegment = t => vmName(String(t ?? ''));\n"),
    ("M2248", "the dedicated subscription unread, a run confined to it Not enrolled again (STP3)", API,
     "{t: (board.stop_target(w, t) == board.DEDICATED_SUBSCRIPTION and dedicated(t))\n", "{t: (False)\n"),
    ("M2249", "a refused configuration's subscription enrolled all the same (STP3)", BOARD,
     "    return (lambda _rid: False) if cfg.refusal else engine_exercise.Enrollment(cfg.subscription)\n",
     "    return engine_exercise.Enrollment(cfg.subscription)\n"),
    ("M2304", "any window that names the dedicated subscription enrolled, its confinement unread (STP3, the review)",
     API, "{t: (board.stop_target(w, t) == board.DEDICATED_SUBSCRIPTION and dedicated(t))\n", "{t: (dedicated(t))\n"),
]

TESTS = {
    "M2224": _OTHER,
    "M2225": _OTHER,
    "M2226": _T + "test_a_detection_on_the_confined_run_s_subscription_is_said_dedicated_subscription",
    "M2227": _S + "test_a_detection_on_the_confined_run_s_subscription_is_named_dedicated_subscription",
    "M2228": _S + "test_the_page_says_the_name_the_server_gave_never_the_subscription_s_id",
    "M2229": _T + "test_the_runs_hover_reads_a_target_s_last_segment_past_a_final_slash",
    "M2248": _T + "test_runs_holds_the_dedicated_subscription_enrolled_as_the_watch_does",
    "M2249": _T + "test_runs_says_not_enrolled_when_the_watch_s_configuration_marks_nothing",
    "M2304": _T + "test_runs_enrolls_the_dedicated_subscription_only_in_a_run_confined_to_it",
}
