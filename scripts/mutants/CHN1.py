"""CHN1 (#2077): the return channel signs for its run a detection the watch read as the Stratus engine's exercise, and
the console's views attach its card to that run — never by the tags, never by a window alone. Each mutant takes one
place back: an `asset` detection handed a run goes to the engine's path, its VM's run losing it (M2347); the run handed
to the channel trusted, its window unread (M2348); a window on the subscription without the engine's confinement
believed (M2349); a window begun after the detection believed (M2350); a VM's window kept as the engine's, the injector
unread (M2351); another caller kept, WHO2's check unread (M2352); the console's Runs and follow attach without the
dedicated subscription enrolled as the watch reads it (M2353); a run on a VM takes a card marked elsewhere (M2354).
M2347 to M2354, measured by tests/unit/test_engine_channel.py."""
CHANNEL = "eregion_core/watch_channel.py"
ENGINE = "glorfindel/engine_exercise.py"
BOARD = "eregion_console/board.py"
IND = "eregion_console/indicators.py"
_T = "tests/unit/test_engine_channel.py::"

MUTANTS = [
    ("M2347", "an asset detection handed a run goes to the engine's path (CHN1)", CHANNEL,
     "        engine = str(engine_run or \"\") if attribution == \"unattributed\" else \"\"\n",
     "        engine = str(engine_run or \"\")\n"),
    ("M2348", "the run handed to the channel trusted, its window unread (CHN1)", CHANNEL,
     "        return [(run, {**body, \"resource_id\": target})] if target else []\n",
     "        return [(run, {**body, \"resource_id\": target or body[\"resource_id\"]})]\n"),
    ("M2349", "a window on the subscription without the engine's confinement believed (CHN1)", CHANNEL,
     "        if (w.get(\"run_id\") == run and confinement_of(w) == STRATUS_SUBSCRIPTION and len(targets) == 1\n",
     "        if (w.get(\"run_id\") == run and len(targets) == 1\n"),
    ("M2350", "a window begun after the detection believed (CHN1)", CHANNEL,
     "                and at is not None and start is not None and start <= at):\n",
     "                ):\n"),
    ("M2351", "a VM's window kept as the engine's, the injector unread (CHN1)", ENGINE,
     "        if window[0] != exercise.EXERCISE or getattr(window, \"injector\", \"\") != ENGINE:\n",
     "        if window[0] != exercise.EXERCISE:\n"),
    ("M2352", "another caller kept, WHO2's check unread (CHN1)", ENGINE,
     "        return str(made[1]) if made[0] == exercise.EXERCISE else \"\"\n",
     "        return str(window[1])\n"),
    ("M2353", "the console attaches without the dedicated subscription enrolled as the watch reads it (CHN1)", BOARD,
     "                and stop_target(w, targets[0]) == DEDICATED_SUBSCRIPTION and dedicated(targets[0])\n",
     "                and stop_target(w, targets[0]) == DEDICATED_SUBSCRIPTION\n"),
    ("M2354", "a run on a VM takes a card the watch marked elsewhere (CHN1)", IND,
     "    if _SUBSCRIPTION_SCOPE.fullmatch(vm):", "    if True:"),
]

TESTS = {
    "M2347": _T + "test_a_vm_detection_as_before",
    "M2348": _T + "test_a_run_forged_for_a_window_not_the_engines_signs_nothing",
    "M2349": _T + "test_a_run_forged_for_a_window_not_the_engines_signs_nothing",
    "M2350": _T + "test_a_run_forged_for_a_window_not_the_engines_signs_nothing",
    "M2351": _T + "test_a_data_plane_detection_anchored_on_a_vm_stays_dropped",
    "M2352": _T + "test_the_same_detection_the_watch_reads_real_is_never_signed",
    "M2353": _T + "test_board_never_attaches_another_card",
    "M2354": _T + "test_the_indicators_read_a_vms_run_as_before",
}
