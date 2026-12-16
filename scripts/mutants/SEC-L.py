"""SEC-L (#1985): the exercise channel bounded — the exercise mark held to the injectors' own
perimeter, the bench's; a read of detections, the pulled files, the campaign reports each bounded.
M5323–M5328, M5338–M5340, M5376."""
INSCRIPTION = "eregion_core/inscription.py"
_ACC = "tests/unit/test_exercise_accumulations.py"
WATCH_CHANNEL = "eregion_core/watch_channel.py"
_BOUNDS = "tests/unit/test_channel_bounds.py"
PULLED_ROOM = "eregion_core/pulled_room.py"
MODEL_BUDGET = "glorfindel/model_budget.py"
HOSTED = "analysis/hosted_report.py"
EXERCISE_CHANNEL = "eregion_core/exercise_channel.py"
# The purge after a pull of the run reports, then of Orodruin's word: the same guard twice.
_GUARD = '    if listed < MAX_BLOBS and "listing" not in skipped:   # a listing seen whole (SEC-L)\n'
_CUT_GUARD = "    if listed < MAX_BLOBS and True:   # a listing seen whole (SEC-L)\n"
_PURGE_RUNS = "        purge_runs(directory, marks, rids, say=say)\n"
_PURGE_ORODRUIN = "        purge_orodruin(directory, names, say=say)\n"
_BUDGET = "tests/unit/test_model_budget.py"
_HOSTED = "tests/unit/test_hosted_report.py"

MUTANTS = [
    ("M5323", "the exercise mark reaches a VM tagged by mistake in its own subscription and group, "
     "outside the bench's perimeter (SEC-L)", INSCRIPTION,
     "        scope = self.scope\n        verdict = scope.check(resource_id)\n",
     "        verdict = Scope(sandbox=self.bench, subscription_id=subscription_from_id(resource_id),\n"
     "                        allowed_resource_groups=[rg_from_id(resource_id)]).check(resource_id)\n"),
    ("M5324", "one read of a run's detections downloads without a cumulative budget (SEC-L, V-20)",
     WATCH_CHANNEL, "    budget = Budget(MAX_DETECTIONS_BYTES)\n", "    budget = None\n"),
    ("M5325", "the campaigns, the run reports and Orodruin's word are pulled past the directory's "
     "ceiling (SEC-L, V-08)", PULLED_ROOM,
     "        if self.held[0] >= MAX_PULLED_FILES or self.held[1] >= MAX_PULLED_BYTES:\n",
     "        if False:\n"),
    ("M5326", "the purge removes a campaign pulled lately that the channel no longer lists (SEC-L, V-08)",
     PULLED_ROOM, "        if not _old(Path(entry.path) / PULLED, cutoff):\n",
     "        if not os.path.lexists(Path(entry.path) / PULLED):\n"),
    ("M5327", "a campaign report's call, outside any decision, is counted in the real's envelope, "
     "not the exercises' (SEC-L, V-06)", MODEL_BUDGET,
     "        if label is None:\n            return self._loose\n",
     "        if True:\n            return self._loose\n"),
    ("M5328", "the campaign reports attempted a day are not capped (SEC-L, V-06)", HOSTED,
     "            if _attempts_today(cdir.parent, day) >= MAX_REPORTS_PER_DAY:   # SEC-L: no call past it\n",
     "            if False:\n"),
    ("M5338", "a pull of the run reports seen whole never purges what the channel no longer lists "
     "(SEC-L, V-08)", EXERCISE_CHANNEL, _GUARD + _PURGE_RUNS, _GUARD + "        pass\n"),
    ("M5339", "a pull of Orodruin's word seen whole never purges the statuses the channel no longer "
     "lists (SEC-L, V-08)", EXERCISE_CHANNEL, _GUARD + _PURGE_ORODRUIN, _GUARD + "        pass\n"),
    ("M5340", "the pulls of the run reports and of Orodruin's word purge after a listing cut short "
     "by their budget (SEC-L, V-08)", EXERCISE_CHANNEL,
     (_GUARD + _PURGE_RUNS, _GUARD + _PURGE_ORODRUIN),
     (_CUT_GUARD + _PURGE_RUNS, _CUT_GUARD + _PURGE_ORODRUIN)),
    ("M5376", "a call whose count fails before its lock (its price unread) is given back uncounted, "
     "never at the unknown price (SEC-L)", MODEL_BUDGET,
     '                log.warning("model budget: price unread, counted unknown (%s)", e)\n'
     "                limited, cost = False, None\n",
     "                raise\n"),
]
TESTS = {
    "M5323": f"{_ACC}::test_a_vm_outside_the_bench_is_never_marked_whatever_its_tags",
    "M5324": f"{_BOUNDS}::test_a_read_past_its_budget_raises_and_stops_downloading",
    "M5325": f"{_BOUNDS}::test_no_new_campaign_is_pulled_past_the_ceiling_said_once",
    "M5326": " ".join([f"{_BOUNDS}::test_a_campaign_the_channel_no_longer_lists_is_purged_120_days_after_it_came",
                       f"{_BOUNDS}::test_120_days_keep_what_the_coverage_s_evolution_reads"]),
    "M5327": " ".join([f"{_BUDGET}::test_a_call_under_an_exercise_charge_is_counted_in_the_exercises_never_the_real",
                       f"{_BUDGET}::test_the_exercises_exhausted_a_call_under_their_charge_is_refused_never_made"]),
    "M5328": " ".join([f"{_HOSTED}::test_past_the_day_s_reports_no_model_is_called_said_once",
                       f"{_HOSTED}::test_the_day_s_count_holds_without_its_file"]),
    "M5338": f"{_BOUNDS}::test_a_pull_of_the_run_reports_seen_whole_purges_the_old_one_it_no_longer_lists",
    "M5339": f"{_BOUNDS}::test_a_pull_of_orodruin_s_word_seen_whole_purges_the_old_status_it_no_longer_lists",
    "M5340": " ".join([f"{_BOUNDS}::test_a_pull_of_the_run_reports_cut_short_purges_nothing",
                       f"{_BOUNDS}::test_a_pull_of_orodruin_s_word_cut_short_purges_nothing"]),
    "M5376": " ".join([f"{_BUDGET}::test_a_count_that_fails_before_its_lock_counts_the_unknown_price_and_ends_the_call"
                       "_in_flight",
                       f"{_BUDGET}::test_a_count_that_fails_at_every_call_still_ends_in_a_refusal_of_the_real"]),
}
