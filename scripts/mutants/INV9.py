"""INV9 (#1777): a bare NIC's block under an earlier version's name (SEC-H), on an NSG that no longer governs it,
looked for by the unblock's search on every NSG (`_unplaced_blocks`) — left and said with the command by hand,
never taken off, never `not_found`; said once where the NIC's own view says it too. M1844–M1846, measured by
tests/unit/test_unblock_unplaced_older.py and the night's sequence frozen in tests/unit/test_invariant_regressions.py.
I3 (#1776) was an oracle's: no mutant."""
UNB = "glorfindel/providers/azure/unblock.py"
_T = "tests/unit/test_unblock_unplaced_older.py"

MUTANTS = [
    ("M1844", "the unblock's search on every NSG no longer looks for a bare NIC's older names: the pair it left on the "
              "NSG the NIC carried stays, unsaid, `not_found` (I7, INV9)", "glorfindel/providers/azure/unblock_away.py",
     "                if name.lower() in older:\n",
     "                if False:\n"),
    ("M1845", "a bare NIC's older name found by the search on every NSG taken off on its name alone instead of said: "
              "a rule not proven the VM's removed (SEC-H, INV9)", "glorfindel/providers/azure/unblock_away.py",
     "                if name.lower() in older:\n",
     "                if name.lower() in older and not self._delete_rule(n_rg, n_name, name):\n"
     "                    deleted.append(name)\n"
     "                    continue\n"
     "                if name.lower() in older:\n"),
    ("M1846", "an older name the NIC's own view said no longer marked seen: the search on every NSG says it a second "
              "time (INV9)", UNB,
     "                        seen.add((t[\"nsg_rg\"].lower(), t[\"nsg_name\"].lower(), name.lower()))     # said once\n",
     "                        pass\n"),
]
TESTS = {m[0]: _T for m in MUTANTS}
