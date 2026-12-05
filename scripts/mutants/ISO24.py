"""ISO24 (#392, R-C05): `reset --from-azure` looks away from a NIC it takes out of our quarantine itself — a
NIC whose original is « none » counts as bare for the search away from it (D80), the preview says it too; the
NIC's pairs on the quarantine NSG it leaves (I3R) are taken off once it is out of it, never a mate's that stays
there; a turned rule kept and said, never `swept`. M422–M425, measured by
tests/unit/test_reset_left_quarantine.py."""
AWY = "glorfindel/providers/azure/away.py"
SWP = "glorfindel/providers/azure/sweep.py"
_L = "tests/unit/test_reset_left_quarantine.py"

MUTANTS = [
    ("M422", "a NIC the reset lifts to « none » no longer looked for away from it: the rule kept on the NSG it "
             "carried stays unsaid, `swept` said (R-C05, #392, ISO24)", SWP,
     "                                      lifted=[t0 for t0 in lifted if originals[t0[\"nic_id\"]] is None],\n",
     "                                      lifted=[],\n"),
    ("M423", "the quarantine NSG a NIC leaves no longer read: its pair written there while the NSG had lost "
             "our tag stays, `swept` said (I3R, R-C05, ISO24)", AWY,
     "            views.append({**t0, \"nsg_rg\": q[\"nsg_rg\"], \"nsg_name\": q[\"nsg_name\"],",
     "            [].append({**t0, \"nsg_rg\": q[\"nsg_rg\"], \"nsg_name\": q[\"nsg_name\"],"),
    ("M424", "the mates' sweep run on the quarantine NSG a NIC leaves: the pairs of a NIC of the VM that stays "
             "in it taken off, all that may cut it off (INV2, R-C05, ISO24)", SWP,
     "                del to_delete[start:]\n                continue\n",
     "                del to_delete[start:]\n"),
    ("M425", "a NIC's pairs on the quarantine NSG taken off whether or not its way out succeeded: a NIC "
             "still in it loses its rules there (R-C05, ISO24)", SWP,
     "        to_delete += [x for t0 in lifted for x in leaving.get(t0[\"nic_id\"], ())]\n",
     "        to_delete += [x for t0 in quarantined for x in leaving.get(t0[\"nic_id\"], ())]\n"),
]
TESTS = {m[0]: _L for m in MUTANTS}
