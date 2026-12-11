"""SEC-L (#1985): the exercise channel bounded — the exercise mark held to the injectors' own
perimeter, the bench's. M5323–M5328."""
INSCRIPTION = "eregion_core/inscription.py"
_ACC = "tests/unit/test_exercise_accumulations.py"

MUTANTS = [
    ("M5323", "the exercise mark reaches a VM tagged by mistake in its own subscription and group, "
     "outside the bench's perimeter (SEC-L)", INSCRIPTION,
     "        scope = self.scope\n        verdict = scope.check(resource_id)\n",
     "        verdict = Scope(sandbox=self.bench, subscription_id=subscription_from_id(resource_id),\n"
     "                        allowed_resource_groups=[rg_from_id(resource_id)]).check(resource_id)\n"),
]
TESTS = {
    "M5323": f"{_ACC}::test_a_vm_outside_the_bench_is_never_marked_whatever_its_tags",
}
