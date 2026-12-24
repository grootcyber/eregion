"""N1224b (#2198): the I7 of the Mutants run of 24/12 (seed 387142832, on 9edf94c57), a product's, there since I4B
(30/10): the unblock looked on every NSG of the subscription for the block of a bare NIC its entry does not place only.
The entry says what was written since it was itself written: the state lost between two blocks, the NIC's subnet given
another NSG meanwhile, the pair on the first NSG is in no entry, and `unblocked` was said while it stood there. Given
back as it was (M10103, by a test off the machine; M10104, by the frozen sequence), the tests go red; so do the search
widened to a NIC with its own NSG (M10105), and a pair held said twice (M10106).

M10103–M10106 of the lot's range M10103–M10112."""
UNB = "glorfindel/providers/azure/unblock.py"
AWAY = "glorfindel/providers/azure/unblock_away.py"
_O = "tests/unit/test_unblock_unplaced_older.py"
_G = "tests/unit/test_grouped_lift.py"
_R = "tests/unit/test_invariant_regressions.py"

_SEARCHED = ("                if original is None and not t0.get(\"own_nsg_id\"):\n"
             "                    unplaced.append({**t0, \"resource_id\": resource_id})\n")
_PLACED_LEFT_OUT = ("                if original is None and not t0.get(\"own_nsg_id\") and "
                    "t0[\"nic_id\"].rstrip(\"/\").lower() not in known:\n"
                    "                    unplaced.append({**t0, \"resource_id\": resource_id})\n")

MUTANTS = [
    ("M10103", "a bare NIC its block's entry places is no longer looked for on every NSG: its pair on the NSG its "
     "subnet had before stays, `unblocked` said (I7, N1224b)", UNB, _SEARCHED, _PLACED_LEFT_OUT),
    ("M10104", "the same, judged by the frozen sequence of the machine (I7, seed 387142832, N1224b)", UNB,
     _SEARCHED, _PLACED_LEFT_OUT),
    ("M10105", "a NIC with its own NSG looked for on every NSG too: the subscription's NSGs listed once more at each "
     "of its unblocks (N1224b)", UNB, _SEARCHED,
     "                if original is None:\n"
     "                    unplaced.append({**t0, \"resource_id\": resource_id})\n"),
    ("M10106", "a grouped pair held on an NSG the entry places the NIC on, read there and by the search on every "
     "NSG: said twice (N1224b)", AWAY,
     "                failed += [w for w in held if w not in failed and w not in said]\n",
     "                failed += [w for w in held if w not in failed]\n"),
]

TESTS = {
    "M10103": f"{_O}::test_the_pair_of_the_nsg_before_goes_with_the_unblock",
    "M10104": f"{_R}::test_n1224b_i7_a_bare_card_its_entry_places_is_looked_for_on_every_nsg",
    "M10105": f"{_O}::test_a_nic_with_its_own_nsg_asks_no_list",
    "M10106": f"{_G}::test_a_bare_cards_half_pair_held_is_said_once",
}
