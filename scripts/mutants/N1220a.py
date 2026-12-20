"""N1220a (#2104): an isolation put back by the reassertion on our quarantine NSG read without its tag
`managed-by: glorfindel` — read as the NIC's own NSG, the pair by rules written there and read held, the card said
« put back once » while the NIC reached Azure's IMDS, that NSG's deny of it turned (I3, the Mutants run of 20/12,
seed 390228638). The check now names such a NIC (`quarantine_unowned`), and the re-read says the put-back is not
whole.

M3675–M3677 of the lot's range (M3675–M3679)."""
VERIFY = "glorfindel/providers/azure/verify.py"
REASSERT = "glorfindel/reassert.py"
_R = "tests/unit/test_reassert_reread.py"
_CARD = f"{_R}::test_a_put_back_on_our_untagged_quarantine_is_never_whole"
_CHECK = f"{_R}::test_the_check_names_a_nic_held_on_our_untagged_quarantine"
_BOUNDARY = f"{_R}::test_the_re_read_costs_one_check_per_put_back_and_none_otherwise[1]"

MUTANTS = [
    ("M3675", "the check never names a NIC on our quarantine NSG read without its tag: the put-back held by its pair "
     "says « put back once », IMDS open (N1220a)", VERIFY,
     "                **({\"quarantine_unowned\": unowned} if unowned else {})}\n",
     "                }\n"),
    ("M3676", "the re-read reads `verified` alone: a NIC named on our untagged quarantine NSG still « put back once » "
     "(N1220a)", REASSERT,
     "        return f\"read again, {unowned}\"\n",      # its words since QUN1: glorfindel/isolation_note.py
     "        return \"\"\n"),
    ("M3677", "every NIC on an NSG of its own named, the customer's too: a whole put-back never said whole (N1220a)",
     VERIFY,
     "                   if t[\"nic_id\"] not in held and t.get(\"own_nsg_id\") and _is_quarantine_nsg(t[\"own_nsg_id\"])]\n",
     "                   if t[\"nic_id\"] not in held and t.get(\"own_nsg_id\")]\n"),
]

TESTS = {
    "M3675": _CHECK,
    "M3676": _CARD,
    "M3677": _BOUNDARY,
}
