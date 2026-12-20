"""N1220b (#2105): a block held by its group outlives the release. `_back_to_design` (tests/unit/test_invariants.py)
excuses the attacker's flows while a block of ours stands — its entry, or a block rule that applies to one of the
VM's NICs (`_block_rules_for`). That rule was read by its addresses alone: a `-out` deny whose source someone made
the application security group the NIC carries (ISO5) still closes the NIC's way out to the attacker, as the fake
evaluates it, and was seen as no block — its entry lost, a true « released » failed I3 (the scheduled Mutants run
of main, 20/12, run 50569957522, shard 8/14, seed 977682741, on the code not mutated). The oracle's only; the
product is unchanged. « A block stands » now reads a side's groups the NIC carries (`groups=True`); the unblock's
and the reset's checks keep the addresses alone, as before.

M3725 puts the defect back at the call site; M3726 never reads a group; M3727 reads any group, one no NIC carries
too (`asg-nobody`: the flow it closed opens, as designed, and the oracle must say no block); M3728 reads groups in
the unblock's and the reset's checks too.

The same seed's second find, once the oracle read a group (the product's): a NIC left bare off our quarantine, its
pair written there while it sat in it, its state lost — the release put its NSG back from our tag, said `released`,
and left the pair on the quarantine NSG: no longer bare, `_away_rules` passed it by, and the quarantine it left was
never in I3R's `left` (release.py, `_sweep_isolation`). M3729 drops it from `left` again. M3725–M3729, the lot's
whole range."""
_TI = "tests/unit/test_invariants.py"
_REG = "tests/unit/test_invariant_regressions.py::"
_SEQ = f"{_REG}test_n1220b_a_block_held_by_its_group_outlives_the_release"
_ORACLE = f"{_REG}test_n1220b_a_rule_held_by_a_group_is_read_only_where_the_nic_carries_it"
_Q_SEQ = f"{_REG}test_n1220b_left_bare_its_pair_on_the_quarantine_goes_with_the_release"
_BARE = "tests/unit/test_release_bare_nic.py::test_left_bare_its_pair_on_the_quarantine_goes_with_the_release"

MUTANTS = [
    ("M3725", "« a block stands » read on addresses alone again: a block held by the NIC's group, its entry lost, "
     "seen as none, a true « released » fails I3 (N1220b)", _TI,
     "        if actions._load_block_entries(vm) or self._block_rules_for(vm, groups=True):     # N1220b\n",
     "        if actions._load_block_entries(vm) or self._block_rules_for(vm):     # N1220b\n"),
    ("M3726", "a side's groups never read: the NIC's own group no longer holds it for the oracle (N1220b)", _TI,
     '            held = {_group_id(a) for ip in nic["ips"] for a in asgs_of(nic, ip)} if groups else set()\n',
     "            held = set()\n"),
    ("M3727", "any group read as the NIC's: a deny made a group no NIC carries is still taken for a standing block "
     "(N1220b)", _TI,
     '                    if (ATTACKER in sides and (any(v in ("*", *nic["ips"]) for v in sides) or named & held)\n',
     '                    if (ATTACKER in sides and (any(v in ("*", *nic["ips"]) for v in sides) or named)\n'),
    ("M3728", "groups read by every check of a block, the unblock's and the reset's too (N1220b)", _TI,
     "    def _block_rules_for(self, vm: str, own: bool = False, groups: bool = False) -> list[str]:\n",
     "    def _block_rules_for(self, vm: str, own: bool = False, groups: bool = True) -> list[str]:\n"),
    ("M3729", "a NIC found bare, its NSG put back from our quarantine's tag: the quarantine it left no longer read "
     "again, its pair there left behind a `released` (N1220b)", "glorfindel/providers/azure/release.py",
     '                        left[t0["nic_id"].rstrip("/").lower()] = (q_bare["nsg_rg"], q_bare["nsg_name"])\n',
     "                        pass\n"),
]

TESTS = {
    "M3725": f"{_SEQ}[run] {_SEQ}[shrunk] {_SEQ}[by_hand] {_ORACLE}",
    "M3726": f"{_SEQ}[run] {_SEQ}[shrunk] {_SEQ}[by_hand] {_ORACLE}",
    "M3727": _ORACLE,
    "M3728": _ORACLE,
    "M3729": f"{_BARE}[lost] {_Q_SEQ}[run] {_Q_SEQ}[shrunk]",
}
