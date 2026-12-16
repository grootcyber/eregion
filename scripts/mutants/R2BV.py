"""R2BV (#608): the Stratus control-plane injector pinned to the official v2.38.1 release. The
committed PIN carries the binary digest the adapter checks before every phase. R2BW (#608) then
changed the provenance from a downloaded release binary to one BUILT from the vendored submodule
(the pinned commit + our patch), so the recorded digest is now the built one — this mutant stays
valid, re-anchored to that value (and again by SPN1, #2005: v2.39.0, no patch, go1.27.5). M5671 measured by tests/unit/test_annatar_stratus.py
(test_repo_pin_records_the_stratus_binary: the committed digest is the one the adapter verifies)."""
PIN = "annatar/stratus/PIN"

MUTANTS = [
    ("M5671", "the committed Stratus binary digest left at a wrong value (R2BV)", PIN,
     "#   ad5b7052dd38eeca8dee031e1cb6a1632864e78327fd2e4304f0c16522f6cd81  stratus",
     "#   0000000000000000000000000000000000000000000000000000000000000000  stratus"),
]

TESTS = {
    "M5671": "tests/unit/test_annatar_stratus.py::test_repo_pin_records_the_stratus_binary",
}
