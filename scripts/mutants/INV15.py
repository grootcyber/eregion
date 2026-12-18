"""INV15 (#2083): a NIC whose pair of ours is whole, passed by an allow before it, said beside another NIC of the VM
said uncovered (our quarantine NSG read altered, a pair gone): the uncovered path returned before any precedence was
read — the drift card said, the bypass never (L1, found by the deep run, seed 557504092).

M2318, M2319, M2358, M2359 of the lot's range."""
VERIFY = "glorfindel/providers/azure/verify.py"
_R = "tests/unit/test_invariant_regressions.py"
_SEQ = f"{_R}::test_inv15_a_nic_bypassed_beside_one_uncovered_is_said"
_G = "tests/unit/test_glorfindel.py"
_HOLDS = f"{_G}::test_a_nic_one_deny_holds_beside_an_uncovered_one_is_never_said_bypassed"
_ONCE = f"{_G}::test_one_allow_before_a_half_and_a_whole_pair_is_named_once"

_LINE = "            halves += [f for f in self._held_precedence(covered, found, cache)[0] if f not in halves]\n"

MUTANTS = [
    ("M2318", "the NICs a pair of ours covers never read when another NIC is uncovered: their bypass unsaid (INV15)",
     VERIFY, _LINE, ""),
    ("M2319", "their bypass read only beside a half pair already said (INV15)", VERIFY, _LINE,
     "            halves += [f for f in self._held_precedence(covered, found, cache)[0] if f not in halves]"
     " if halves else []\n"),
    ("M2358", "every pair of a covered NIC read on its own, one that holds no longer ending the NIC's read: a false "
     "bypass (INV15)", VERIFY, _LINE,
     "            halves += [f for t in covered for r in found[t[\"nic_id\"]] for f in (self._shadowed_deny(\n"
     "                cache, r[0], r[1], r[2], inbound_src=None, inbound_dst=t[\"private_ips\"] or None,\n"
     "                outbound_src=t[\"private_ips\"] or None, outbound_dst=None, own_vnet=True) or [])"
     " if f not in halves]\n"),
    ("M2359", "an allow before a half pair and a whole one named twice (INV15)", VERIFY, _LINE,
     "            halves += self._held_precedence(covered, found, cache)[0]\n"),
]

TESTS = {
    "M2318": _SEQ,
    "M2319": _SEQ,
    "M2358": _HOLDS,
    "M2359": _ONCE,
}
