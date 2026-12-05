"""IR1cn (#1666): the receipts ``interrupted`` and ``received`` of the identity executor say their card and
their verb (docs/design/reponse-identite.md §9.14).

The executor (glorfindel/identity_executor.py): M9867 no longer writes the receipt ``received`` again once the
request is verified — a request cut while its guards are read says no card; M9868 drops the card the register
says of a request cut between its claim and Graph — its ``interrupted`` attributed to no card; M9871 drops its
verb; M9872 no longer reads the receipt ``received`` when the register holds nothing of the request — a request
cut before its claim says no card.

The register (glorfindel/identity_register.py): M9876 finds a request's entry without reading its request — a
request that took no verb says the card of another.

Measured by tests/unit/test_identity_executor.py."""
_T = "tests/unit/test_identity_executor.py"
EX = "glorfindel/identity_executor.py"
REG = "glorfindel/identity_register.py"

_FROM_REGISTER = ('            return _Said(str(entry.get("card") or ""), str(entry.get("verb") or ""), '
                  'str(entry.get("target") or ""))\n')

MUTANTS = [
    ("M9867", "the receipt received not written again once the request is verified: no card said (IR1cn)", EX,
     '            self._receipt(service, request_id, "received", req=req, now=now)\n',
     "            pass\n"),
    ("M9868", "an interrupted receipt without the card its register entry says (IR1cn)", EX,
     _FROM_REGISTER,
     '            return _Said("", str(entry.get("verb") or ""), str(entry.get("target") or ""))\n'),
    ("M9871", "an interrupted receipt without the verb its register entry says (IR1cn)", EX,
     _FROM_REGISTER,
     '            return _Said(str(entry.get("card") or ""), "", str(entry.get("target") or ""))\n'),
    ("M9872", "an interrupted receipt that never reads its receipt received for its card (IR1cn)", EX,
     '        if doc.get("card"):\n',
     "        if False:\n"),
    ("M9876", "a request's register entry found without its request read: another request's card said (IR1cn)",
     REG,
     '            found = [e for e in self._read().values() if e.get("request") == request]\n',
     "            found = [e for e in self._read().values()]\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {EX: _T, REG: _T}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS}
