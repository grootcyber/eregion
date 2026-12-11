"""SEC-L (#1985): the exercise channel bounded — the exercise mark held to the injectors' own
perimeter, the bench's. M5323–M5328."""
INSCRIPTION = "eregion_core/inscription.py"
_ACC = "tests/unit/test_exercise_accumulations.py"
WATCH_CHANNEL = "eregion_core/watch_channel.py"
_BOUNDS = "tests/unit/test_channel_bounds.py"

MUTANTS = [
    ("M5323", "the exercise mark reaches a VM tagged by mistake in its own subscription and group, "
     "outside the bench's perimeter (SEC-L)", INSCRIPTION,
     "        scope = self.scope\n        verdict = scope.check(resource_id)\n",
     "        verdict = Scope(sandbox=self.bench, subscription_id=subscription_from_id(resource_id),\n"
     "                        allowed_resource_groups=[rg_from_id(resource_id)]).check(resource_id)\n"),
    ("M5324", "one read of a run's detections downloads without a cumulative budget (SEC-L, V-20)",
     WATCH_CHANNEL, "    budget = Budget(MAX_DETECTIONS_BYTES)\n", "    budget = None\n"),
]
TESTS = {
    "M5323": f"{_ACC}::test_a_vm_outside_the_bench_is_never_marked_whatever_its_tags",
    "M5324": f"{_BOUNDS}::test_a_read_past_its_budget_raises_and_stops_downloading",
}
