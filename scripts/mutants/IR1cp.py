"""IR1cp (#1825; Jonathan's option A of 07/12, Q4): in a read-only deployment, the identity card's button greyed
with its reason, and the request refused by the server (docs/design/reponse-identite.md §9.14).

The server (eregion_console/identity_requests.py): M2525 deposits the request of a read-only deployment; M2526
says nothing of read-only on the card's view, the page never greys. The page (glorfindel.js): M2527 leaves the
verb and its way back active under read-only; M2528 says read-only on hover only, never above the buttons.

Measured by tests/unit/test_console_identity_requests.py (its read-only tests)."""
_T = "tests/unit/test_console_identity_requests.py -k read_only"
IDR = "eregion_console/identity_requests.py"
JS = "eregion_console/static/glorfindel.js"

MUTANTS = [
    ("M2525", "a read-only deployment deposits the identity request: the click leads to a write in Entra ID under "
              "« nothing is executed » (IR1cp)", IDR,
     "    if why := read_only():\n",
     '    if why := "":\n'),
    ("M2526", "the identity card's view says nothing of a read-only deployment: the page never greys its buttons "
              "(IR1cp)", IDR,
     '            "waits": any(q["live"] for q in requests), "read_only": read_only()}\n',
     '            "waits": any(q["live"] for q in requests), "read_only": ""}\n'),
    ("M2527", "the identity verb and its way back left active on a read-only deployment (IR1cp)", JS,
     "  const button = (digest, verb, label) => ro\n",
     "  const button = (digest, verb, label) => false\n"),
    ("M2528", "read-only said on the identity button's hover only, never above the buttons (IR1cp)", JS,
     "  const head = ro ? ",
     "  const head = false ? "),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
TESTS = {"M2525": _T, "M2526": _T, "M2527": _T, "M2528": _T}
