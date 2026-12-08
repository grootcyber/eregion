"""BLK2b4c (#1881, réf. #1822): the sweep finds a grouped pair when the state is lost, and Codex's probes sorted, the
switch still off (docs/design/blocage-groupe.md §8, §14): a probation holds its own port rule alone, never a gone
card's block that cuts its VM (U1, on main too); a rewrite that takes an address out of a grouped pair keeps the
pair's form — its protocol and ports, narrowed by a third party (Codex); the unblock of a card without an NSG of its
own looks for its grouped pair on every NSG, as for its names per address (I7).

M5686–M5690, the lot's whole range. The read-back of the form (`_grouped_reads_back`) is held by its test
(tests/unit/test_grouped_lift.py::test_the_read_back_holds_the_form_it_wrote), without a mutant: one more needs a
range."""
SWEEP = "glorfindel/providers/azure/sweep.py"
LIFT = "glorfindel/providers/azure/grouped_lift.py"
AWAY = "glorfindel/providers/azure/unblock_away.py"
_P = "tests/unit/test_probation_ports.py"
_R = "tests/unit/test_invariant_regressions.py"
_L = "tests/unit/test_grouped_lift.py"

MUTANTS = [
    ("M5686", "the orphan sweep counts a probation as holding any rule that cuts its VM: a gone card's block on its "
     "address kept, the VM cut off for nothing (U1, BLK2b4c)", SWEEP,
     "        held_by = {False: self._held_vms(probation=False), True: self._held_vms(probation=True)}   # U1: its "
     "rule\n",
     "        held_by = {False: self._held_vms(probation=True), True: self._held_vms(probation=True)}\n"),
    ("M5687", "the orphan's removal reads a probation again as holding any rule: the orphan listed removable, never "
     "removed (U1, BLK2b4c)", SWEEP,
     "    def _held_vms(probation: bool = False) -> list[str]:\n",
     "    def _held_vms(probation: bool = True) -> list[str]:\n"),
    ("M5688", "a lift or a promotion rewrites the grouped pair whole: a pair a third party narrowed to a port closes "
     "the other addresses' other ports (Codex, BLK2b4c)", LIFT,
     '                                  *((its, side) if direction == "Inbound" else (side, its)), _form(r))\n',
     '                                  *((its, side) if direction == "Inbound" else (side, its)), None)\n'),
    ("M5689", "the unblock's sweep rewrites the grouped pair whole (the entry lost): the same (Codex, BLK2b4c)", LIFT,
     '                                      *((rest, side) if direction == "Inbound" else (side, rest)), _form(r))\n',
     '                                      *((rest, side) if direction == "Inbound" else (side, rest)), None)\n'),
    ("M5690", "the unblock of a card without an NSG of its own looks for its names per address alone on every NSG: "
     "its grouped pair left on an NSG taken off its subnet, `not_found` said (I7, BLK2b4c)", AWAY,
     "            for t0 in (t for t in nics if (n_rg.lower(), n_name.lower()) != (str(t.get(\"nsg_rg\") or \"\")"
     ".lower(),\n",
     "            for t0 in (t for t in () if (n_rg.lower(), n_name.lower()) != (str(t.get(\"nsg_rg\") or \"\")"
     ".lower(),\n"),
]

TESTS = {
    "M5686": (f"{_P}::test_a_probation_holds_its_own_rule_never_a_gone_cards_block_that_cuts_it "
              f"{_R}::test_b4c_u1_a_probation_never_holds_a_gone_cards_block_on_its_address"),
    "M5687": (f"{_P}::test_a_probation_holds_its_own_rule_never_a_gone_cards_block_that_cuts_it "
              f"{_R}::test_b4c_u1_a_probation_never_holds_a_gone_cards_block_on_its_address"),
    "M5688": f"{_L}::test_a_rewrite_that_takes_a_out_keeps_the_pairs_form",
    "M5689": f"{_L}::test_a_rewrite_that_takes_a_out_keeps_the_pairs_form",
    "M5690": (f"{_L}::test_a_bare_cards_pair_left_on_an_nsg_taken_off_its_subnet_is_found "
              f"{_R}::test_b4c_i7_a_bare_cards_grouped_pair_is_found_on_an_nsg_taken_off_its_subnet"),
}
