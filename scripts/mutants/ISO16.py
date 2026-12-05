"""ISO16 (#1712, R-C04): the release looks for a NIC's isolation rules on the NSGs the state's placements name
that the NIC left (another NSG put on it, or on its subnet, in their place) — its proven rules taken off with
the sweep's guards, a turned one kept and said, an unreadable listing `release_partial` kept for the retry
(`nsgs_left`), a NIC still in our quarantine not read there. M366–M370, measured by
tests/unit/test_release_left_nsg.py."""
AWY = "glorfindel/providers/azure/away.py"
REL = "glorfindel/providers/azure/release.py"
_L = "tests/unit/test_release_left_nsg.py"

MUTANTS = [
    ("M366", "the NSGs the placements name no longer passed to the sweep: a pair of the NIC's no placement "
             "names stays on the NSG it left, `released` said (R-C04, ISO16)", REL,
     "                                        keep=keep, away=self._nsgs_left(state), keep_away=keep_away)\n",
     "                                        keep=keep, away={}, keep_away=keep_away)\n"),
    ("M367", "an NSG the NIC left whose rules can't be listed read as nothing there: `released` while the "
             "pair may stay (A0, R-C04, ISO16)", AWY,
     "                failed.append(f\"{q[0]}/{q[1]} : règles illisibles, levée non vérifiée\" if not gone else\n",
     "                (failed if not gone else []).append(f\"{q[0]}/{q[1]} : règles illisibles, levée non vérifiée\""
     " if not gone else\n"),
    ("M368", "the guard of turned rules skipped on an NSG the NIC left: a rule turned toward another VM "
             "taken off, what it opens closed (I4B, R-C04, ISO16)", AWY,
     "                    self._network, guard, q[0], q[1], name, t0[\"nic_id\"], mates) or self._delete_rule("
     "q[0], q[1], name))\n",
     "                    self._network, guard, q[0], q[1], name, t0[\"nic_id\"], mates) and into is keep or "
     "self._delete_rule(q[0], q[1], name))\n"),
    ("M369", "the NSGs a partial release could not sweep no longer kept (`nsgs_left`): its placement undone, "
             "the retry never looks there again and says `released` (R-C04, ISO16)", REL,
     "                **({\"nsgs_left\": keep_away} if keep_away else {}),\n",
     "                **({}),\n"),
    ("M370", "a NIC still in our quarantine read as having left its NSGs: its rules there taken off while "
             "they may be all that cuts it off once back (R-C04, ISO16)", AWY,
     "                if t0.get(\"quarantine\"):\n                    keep_away.setdefault(",
     "                if False:\n                    keep_away.setdefault("),
]
TESTS = {m[0]: _L for m in MUTANTS}
