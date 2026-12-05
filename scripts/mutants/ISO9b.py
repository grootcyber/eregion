"""ISO9b (#1701, what ISO9 left to say true). Each mutant takes a piece back: the card of a protected block of the
exposed zone saying « never lifted alone » again, its deadline unsaid (M329); the expiry of the zone lifting the block
and leaving its card « held » pending (M330); a card folded keeping the reason of a verdict it no longer carries, the
address held for its flows unsaid (M331); a list of the client's network of another shape read as a list, its readers
raising a TypeError — the guard at the write saying glorfindel-config.yaml unreadable, the reassertion judging nothing
(M332); the review r1: a list of the right shape whose values its readers can't read (a `kind` a list, a `kept` time a
number) read as a list, the same TypeError further on (M333); the card of a protected block closed by a change of
holder said « at its exposed-zone deadline » when a VM's name holds the word (M334). M329–M334, measured by
tests/unit/test_reassert_protected.py, tests/unit/test_corroboration_address.py and
tests/unit/test_client_network.py."""
PROTECTED = "glorfindel/reassert_protected.py"
_R = "tests/unit/test_reassert_protected.py::"

MUTANTS = [
    ("M329", "the card of a protected block of the exposed zone says « never lifted alone », its deadline unsaid "
             "(ISO9b)", PROTECTED,
     "    if not isinstance(mark, dict):\n        return f\"Glorfindel never lifts a block alone:",
     "    if True:\n        return f\"Glorfindel never lifts a block alone:"),
    ("M330", "the expiry of the exposed zone lifts the block, its card « held » left pending (ISO9b)",
     "glorfindel/exposed_blocks.py",
     "    protected = _protected_closed(entry, why, bool(_at_deadline(entry, now)))\n",
     "    protected = {}\n"),
    ("M331", "a card folded keeps the reason of a verdict it no longer carries: the address held for its flows "
             "unsaid (ISO9b, R-B05)", "glorfindel/escalations.py",
     "                material = material or _verdict_changed(e.get(\"corroboration\"), corroboration)\n",
     "                material = material or False\n"),
    ("M332", "a list of the client's network of another shape read as a list: its readers raise, the guard at the "
             "write says the config unreadable, the reassertion judges nothing (ISO9b)", "glorfindel/client_network.py",
     "        if wrong := _wrong_shape(data):\n",
     "        if wrong := \"\":\n"),
    ("M333", "a list of the client's network of the right shape whose values its readers can't read, read as a list: "
             "they raise further on, the guard at the write says the config unreadable, the reassertion judges "
             "nothing (ISO9b, review r1)", "glorfindel/client_network.py",
     "    if wrong := _unread_by_readers(snap):\n",
     "    if wrong := \"\":\n"),
    ("M334", "the card of a protected block closed by a change of holder says « at its exposed-zone deadline » "
             "when a VM's name holds the word: the cause searched in the text (ISO9b, review r1)",
     "glorfindel/exposed_blocks.py",
     "    protected = _protected_closed(entry, why, bool(_at_deadline(entry, now)))\n",
     "    protected = _protected_closed(entry, why, \"deadline\" in why)\n"),
]
TESTS = {
    "M329": f"{_R}test_the_card_of_a_block_of_the_exposed_zone_says_its_deadline",
    "M330": f"{_R}test_the_lift_at_the_deadline_closes_the_card_with_its_reason",
    "M331": "tests/unit/test_corroboration_address.py::test_a_card_folded_says_the_address_held_for_its_flows",
    "M332": (f"tests/unit/test_client_network.py::test_a_list_of_a_wrong_shape_is_an_unreadable_one "
             f"{_R}test_a_network_list_of_a_wrong_shape_keeps_never_block_judged"),
    "M333": (f"tests/unit/test_client_network.py::test_a_list_of_a_wrong_shape_is_an_unreadable_one "
             f"{_R}test_a_network_list_of_a_wrong_shape_keeps_never_block_judged"),
    "M334": f"{_R}test_a_holder_named_deadline_closes_the_card_as_a_change_of_holder",
}
