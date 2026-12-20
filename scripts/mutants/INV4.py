"""INV4 (#1594): I7 in the teardown, met by ISO4b's review (seed 47415138), an oracle's: a NIC the release itself
gave back bare — the « none » recorded when Glorfindel took it bare, read on the quarantine NSG it carried —, its
original recorded nowhere since and our quarantine group changed, was left by the operator to a tag written on
every quarantine NSG of ours, in a group the release never reads (SEC-H): refused and said by a way out the
operator, its one round gone, never took. The operator now puts its NSG back by hand, as before the releases
(INV7). What the release owes in that world stays measured: the « none » of the NSG a NIC carries is followed
wherever the configuration points now (glorfindel/providers/azure/release_origin.py since INV18). M9667.
Measured by the sequence frozen in tests/unit/test_invariant_regressions.py (INV4).
"""
REL = "glorfindel/providers/azure/release_origin.py"   # out of release.py (INV18)
_R = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M9667", "SEC-H's refusal stretched to the « none » a NIC's state records for the quarantine NSG it carries: "
              "outside the configured group, never followed — a NIC Glorfindel took bare kept in quarantine for "
              "ever once the quarantine group changed (INV4)", REL,
     '            original = p["original_nsg_id"]\n'
     '            return original if original is not None else self._tag_over_none(p, p["nic_id"])\n',
     '            original = p["original_nsg_id"]\n'
     '            if original is None and p["nsg_rg"].lower() != (self._quarantine_settings()[1] or p["nsg_rg"]).lower():\n'
     '                raise OriginalUnknown("« none » sur une quarantaine hors du groupe configuré : jamais suivi")\n'
     '            return original if original is not None else self._tag_over_none(p, p["nic_id"])\n'),
]

TESTS = {
    "M9667": f"{_R}::test_inv4_the_release_follows_the_none_on_the_quarantine_a_nic_carries_outside_the_configured_group "
             f"{_R}::test_inv4_a_nic_the_release_gives_back_bare_whose_original_is_lost_gets_its_nsg_from_the_operator",
}
