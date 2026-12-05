"""ISO34 (#1751, R-D20: a put-back refused its quarantine rewrote the region's quarantine NSG, for a deleted VM that
sat in it). Each mutant takes a piece back: the refusal no longer read at the put-back, the quarantine's denies
rewritten before the attachment refused again (M484); another NIC's refusal read for this one (M485); a NIC with no
NSG left to hold its rules kept off the quarantine (M486); a refusal read once this isolation's quarantine took the
NIC (M487); an isolation a release or a cut holds — never put back — kept off the quarantine at an isolation again,
a policy lifted meanwhile (M488). M484–M488, measured by the sequences frozen in
tests/unit/test_invariant_regressions.py and by tests/unit/test_glorfindel.py."""
ISOLATION = "glorfindel/providers/azure/isolation.py"
QUARANTINE = "glorfindel/providers/azure/quarantine_refusal.py"     # refused_here, moved there by ISO36
_R = "tests/unit/test_invariant_regressions.py::"
_G = "tests/unit/test_glorfindel.py::"
_FROZEN = _R + "test_a_put_back_refused_its_quarantine_writes_nothing_in_the_quarantine_of_a_deleted_vm"
_UNIT = _G + "test_refused_here_reads_only_this_isolations_refusal_for_this_nic"
_PUT_BACK = _G + "test_a_put_back_after_a_refused_quarantine_keeps_its_rules_and_writes_no_quarantine"
_HELD = _R + "test_a_bare_nics_rule_kept_on_its_mates_nsg_is_said_by_the_reset"

MUTANTS = [
    ("M484", "the refusal no longer read at the put-back: the region's quarantine NSG rewritten for a VM it "
             "never holds (ISO34, R-D20)", ISOLATION,
     "            if t.get(\"quarantine\") or (quarantine_on and \"nic_has_nsg\" in t and not quarantine_error):\n",
     "            if t.get(\"quarantine\") or (quarantine_on and \"nic_has_nsg\" in t):\n"),
    ("M485", "another NIC's refusal read for this one (ISO34)", QUARANTINE,
     "    mine = [p for p in prior.get(\"placements\") or [] if (p.get(\"nic_id\") or \"\").rstrip(\"/\").lower() == nic]\n",
     "    mine = [p for p in prior.get(\"placements\") or []]\n"),
    ("M486", "a NIC with no NSG left to hold its rules kept off the quarantine by an old refusal (ISO34)",
     QUARANTINE,
     "    return \"\" if held or not t.get(\"nsg_name\") or any(p.get(\"kind\") == \"quarantine\" for p in mine) else next(\n",
     "    return \"\" if held or any(p.get(\"kind\") == \"quarantine\" for p in mine) else next(\n"),
    ("M487", "a refusal read once this isolation's quarantine took the NIC (ISO34)", QUARANTINE,
     "    return \"\" if held or not t.get(\"nsg_name\") or any(p.get(\"kind\") == \"quarantine\" for p in mine) else next(\n",
     "    return \"\" if held or not t.get(\"nsg_name\") else next(\n"),
    ("M488", "an isolation a release or a cut holds kept off the quarantine at an isolation again (ISO34)",
     QUARANTINE,
     "    held = any(prior.get(k) for k in (\"partial\", \"release_failed\", \"releasing_at\"))    # an operation's, not standing\n",
     "    held = False\n"),
]
TESTS = {
    "M484": _FROZEN + " " + _PUT_BACK,
    "M485": _UNIT,
    "M486": _UNIT,
    "M487": _UNIT,
    "M488": _UNIT + " " + _HELD,
}
