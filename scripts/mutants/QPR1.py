"""QPR1 (#2153; measured on the bench on 21/12/2026, the maintainer's decision of the same day): our quarantine NSG
laid out in Azure's range of priorities (100-4096) — the withheld denies at 100-119, the forensic allow at 120, deny
everything in at 130, out at 100 (DNS 110, IMDS 111); what opens it judged by direction; a quarantine laid out
before read intact and rewritten in place. M7265–M7270, measured by tests/unit/test_quarantine_layout.py and
test_forensic_withheld.py, on the in-memory Azure that spares no rule its range any more."""
LAYOUT = "glorfindel/providers/azure/quarantine_layout.py"
_LAYOUT_T = "tests/unit/test_quarantine_layout.py"

MUTANTS = [
    ("M7265", "the forensic allow back at 90, under Azure's floor: a quarantine with forensic sources refused whole, "
              "the isolation by quarantine fails (QPR1)", LAYOUT,
     "QUARANTINE_FORENSIC_PRIORITY = 120",
     "QUARANTINE_FORENSIC_PRIORITY = 90"),
    ("M7266", "the deny-all in back at 100: the forensic allow at 120 behind it, dead without saying so — the "
              "forensic sources cut while the configuration lets them in (QPR1)", LAYOUT,
     "QUARANTINE_IN_PRIORITY = 130",
     "QUARANTINE_IN_PRIORITY = 100"),
    ("M7267", "a withheld deny placed after the forensic allow read as cutting the address: the allow lets it in "
              "first, the block counted held on the quarantine (QPR1)", "glorfindel/providers/azure/forensic_withhold.py",
     "int(f[\"priority\"]) < QUARANTINE_FORENSIC_PRIORITY",
     "int(f[\"priority\"]) < QUARANTINE_FORENSIC_PRIORITY + 11"),
    ("M7268", "what opens the quarantine judged without its direction, at the last outbound deny (111): an inbound "
              "allow added by hand at 112-130, before the deny-all in, lets its source in, unseen and never taken "
              "off (QPR1)", LAYOUT,
     "last = LAST_DENY.get(_enum_text(getattr(rule, \"direction\", \"\")), max(LAST_DENY.values()))",
     "last = LAST_DENY[\"outbound\"]"),
    ("M7269", "a quarantine laid out before QPR1 (deny-all in at 100, no forensic rule) read « altered »: a false "
              "alert of tampering on every quarantine already in place, the verification failed (QPR1)",
     "glorfindel/providers/azure/quarantine.py",
     "return old if have is not None and _rule_signature(have) == _rule_signature(old) else None",
     "return None"),
    ("M7270", "the deny-all out moved off the layout decided (100, before DNS 110 and IMDS 111) (QPR1)", LAYOUT,
     "QUARANTINE_OUT_PRIORITY = 100",
     "QUARANTINE_OUT_PRIORITY = 112"),
]
TESTS = {"M7265": f"{_LAYOUT_T} -k new_quarantine_with_forensic_sources",
         "M7266": f"{_LAYOUT_T} -k new_quarantine_with_forensic_sources",
         "M7267": "tests/unit/test_forensic_withheld.py -k weakened_by_hand",
         "M7268": f"{_LAYOUT_T} -k inbound_allow_before_the_deny_all",
         "M7269": f"{_LAYOUT_T} -k laid_out_before_reads_intact",
         "M7270": f"{_LAYOUT_T} -k written_quarantine_follows"}
