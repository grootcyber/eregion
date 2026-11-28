"""ENQ5c (#1296): the enquiry's reads of the vault on a fresh connector (the run of ENQ5b, Imladris, 28/11).
Each mutant takes a piece back: the ARM read using a credential never made (M8326), the vault's client made
with one (M8327), the reader's failure said by the generic reason instead of the connector's (M8328).
M8326–M8328, measured by tests/unit/test_dossier_reads.py and tests/unit/test_enquiry_production.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
DOOR = "glorfindel/providers/azure/door.py"
RECOVERY = "glorfindel/providers/azure/recovery.py"
LECTEUR = "glorfindel/enquiry/lecteur.py"

_D = "tests/unit/test_dossier_reads.py::"
_P = "tests/unit/test_enquiry_production.py::"

MUTANTS = [
    ("M8326", "an ARM read on a fresh connector: its credential never made, every read of the vault failed (ENQ5c)", DOOR,
     "        if ensure is not None and getattr(self, \"_credential\", None) is None:   # the enquiry reads first\n            ensure()\n",
     "        if ensure is not None and getattr(self, \"_credential\", None) is None:   # the enquiry reads first\n            pass\n"),
    ("M8327", "the vault's client made with a credential never made: its jobs never read (ENQ5c)", RECOVERY,
     "        if getattr(self, \"_credential\", None) is None:   # ENQ5c: made before its first use (the enquiry reads first)\n            self._ensure_clients()\n",
     "        if getattr(self, \"_credential\", None) is None:   # ENQ5c: made before its first use (the enquiry reads first)\n            pass\n"),
    ("M8328", "the reader's failure said by the generic reason, the connector's lost (ENQ5c)", LECTEUR,
     "            return lu                  # ENQ5c: its own why (a 403, a credential not made), never the generic one\n",
     "            return None\n"),
]

TESTS = {
    "M8326": f"{_D}test_a_fresh_connector_makes_its_credential_before_an_arm_read",
    "M8327": f"{_D}test_a_fresh_connector_makes_its_credential_before_the_vaults_client",
    "M8328": f"{_P}test_a_vault_read_that_fails_says_its_own_why_never_the_generic_one",
}
