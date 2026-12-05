"""ISO28 (#1738, R-A08 kept: the same address in another VNet, after ISO7a). Each mutant takes a piece back:
the isolation state forgets the fact, as on main — the tile, the put-back and the reader have nothing to say
(M441); a field of another form read as « no other VM », the « not known » unsaid (M442); the approval's
answer and its card without it, the error alone (M443); the reassertion's put-back card without it (M444); the
console's tile without it (M445). M441–M445, measured by tests/unit/test_same_address_kept.py."""
_T = "tests/unit/test_same_address_kept.py::"

MUTANTS = [
    ("M441", "the isolation state forgets the same address in another VNet, as on main (ISO28, R-A08)",
     "glorfindel/providers/azure/isolation.py",
     "            **kept_same_address(guard),             # R-A08 kept (ISO28): read back by the approval, the "
     "reassertion\n",
     ""),
    ("M442", "a field of another form in the state read as « no other VM », never « not known » (ISO28)",
     "glorfindel/response/same_address.py",
     "        else:\n            unread.append(UNREADABLE)\n",
     "        else:\n            pass\n"),
    ("M443", "the approval's answer and its card without the same address, the error alone (ISO28)",
     "glorfindel/approval.py",
     "    if same:\n",
     "    if False:\n"),
    ("M444", "the reassertion's put-back card without the same address, read in the state (ISO28)",
     "glorfindel/reassert.py",
     "        left += f\" {s}.\" if (s := same_address_said(vm, state)) else \"\"\n",
     ""),
    ("M445", "the console's isolation tile without the same address (ISO28)", "eregion_console/api.py",
     "                \"same_address_note\": same_address_said(vm_name, _iso),   # ISO28: another VNet's VM cut too\n",
     ""),
]
TESTS = {
    "M441": (f"{_T}test_the_state_keeps_the_same_address_both_vms_and_the_vnet "
             f"{_T}test_the_state_keeps_not_known_when_the_listing_is_refused "
             f"{_T}test_the_put_back_says_it_again_once {_T}test_the_console_tile_carries_it"),
    "M442": f"{_T}test_a_field_of_another_form_reads_not_known_never_nobody",
    "M443": (f"{_T}test_an_approved_isolation_says_it_in_its_answer_and_its_record "
             f"{_T}test_an_approved_isolation_whose_check_fails_says_it_on_its_card"),
    "M444": f"{_T}test_the_put_back_says_it_again_once",
    "M445": (f"{_T}test_the_console_tile_carries_it "
             f"{_T}test_a_field_of_another_form_reads_not_known_never_nobody"),
}
