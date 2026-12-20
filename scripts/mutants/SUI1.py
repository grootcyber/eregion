"""SUI1 (#2125): the small follow-ups of the reviews of 20/12 (INV18, QUN1, TSU1), each held by a test.

M3646, M3647, M3697: the release of a NIC found bare, the configuration unreadable — `_bare_nic_original` read the VM's
group for our tag and fell back on it in silence (`released` on a read that did not happen); it now says the line of
the search by region (INV18), once, whether two bare NICs or a bare one and the search by region say it.
M3648, M3699: the listing cache of the NSGs' rules keyed in lowercase (one read more for an NSG in two casings), and
`rules_seen` looking there under that key.
M3649, M3696: two fixes of QUN1's review with no mutant — the watch prints the sentence of `quarantine_unowned`
beneath its row (`_SAID_BENEATH`), the breaker's executed card joins its note to ISO28's.
M3698: a homonym's pair under a name both VMs share (before the NIC hash), told apart by its address alone
(`_nic_owns`).

M3646–M3649, M3696–M3699, the lot's whole range."""
ORIGIN = "glorfindel/providers/azure/quarantine_origin.py"
RELEASE = "glorfindel/providers/azure/release.py"
NETWORK = "glorfindel/providers/azure/network.py"
BLOCK_PAIR = "glorfindel/providers/azure/block_pair.py"
NSG = "glorfindel/providers/azure/nsg.py"
PASSES = "glorfindel/watch/passes.py"
BREAKER = "glorfindel/action_breaker.py"
_B = "tests/unit/test_release_bare_nic.py::test_left_bare_an_unreadable_config_is_said_once_never_released"
_Q = "tests/unit/test_release_regional_quarantine.py"
_U = "tests/unit/test_quarantine_unowned_said.py"
_A = ("tests/unit/test_release_away.py::"
      "test_the_unblock_leaves_a_homonyms_pair_under_a_shared_name_aimed_at_its_address")

MUTANTS = [
    ("M3646", "a NIC found bare, the configuration unreadable: the VM's group read in silence, `released` said on a "
     "read that did not happen (SUI1)", ORIGIN,
     "        if unread and failed is not None and unread not in failed:\n",
     "        if False and unread and failed is not None and unread not in failed:\n"),
    ("M3647", "the configuration unreadable said once for each bare NIC (SUI1)", ORIGIN,
     "        if unread and failed is not None and unread not in failed:\n",
     "        if unread and failed is not None:\n"),
    ("M3648", "the listing cache keyed as written: an NSG named in two casings listed twice (SUI1)", NETWORK,
     "        key = (nsg_rg.lower(), nsg_name.lower())\n",
     "        key = (nsg_rg, nsg_name)\n"),
    ("M3649", "the watch prints the row of quarantine_unowned without its sentence beneath (QUN1, SUI1)", PASSES,
     "_SAID_BENEATH = (\"quarantine_unowned\",)\n",
     "_SAID_BENEATH = ()\n"),
    ("M3696", "the breaker's executed card leaves out the note of quarantine_unowned, ISO28's alone joined (QUN1, "
     "SUI1)", BREAKER,
     "                                       verification.get(\"quarantine_unowned_note\")) if n)\n",
     "                                       ) if n)\n"),
    ("M3697", "the configuration unreadable said again by the search by region after a bare NIC said it (SUI1)",
     RELEASE,
     "        failed += [s for s in r_failed if s not in failed]       # the config unreadable: said once (SUI1)\n",
     "        failed += r_failed\n"),
    ("M3698", "an older name shared by homonyms taken without its address: another VM's pair taken off (SUI1)", NSG,
     "    return _enum_text(getattr(rule, \"access\", \"\")) == \"deny\" and name in names and _deny_applies(rule, ips)\n",
     "    return _enum_text(getattr(rule, \"access\", \"\")) == \"deny\" and name in names\n"),
    ("M3699", "rules_seen looks in the listing cache under the entry's casing: a rule read, said unread (SUI1)",
     BLOCK_PAIR,
     "            rules = cache.get((rg.lower(), nsg.lower())) if rg and nsg and rule else None   # _list_rules's key\n",
     "            rules = cache.get((rg, nsg)) if rg and nsg and rule else None\n"),
]

TESTS = {
    "M3646": f"{_B}[both-bare]",
    "M3647": f"{_B}[both-bare]",
    "M3648": f"{_Q}::test_an_nsg_named_in_two_casings_is_listed_once",
    "M3649": f"{_U}::test_the_watch_prints_the_sentence_beneath_its_line",
    "M3696": f"{_U}::test_the_breakers_executed_card_says_it_beside_the_same_address",
    "M3697": f"{_B}[bare-and-back]",
    "M3698": f"{_A}[bare-nic] {_A}[own-nsg]",
    "M3699": f"{_Q}::test_the_rules_a_check_read_are_found_under_another_casing",
}
