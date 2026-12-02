"""IR1ch (#1503): the operator's key, and his approval of a heavy verb of identity
(docs/design/reponse-identite.md §9.13).

The approval, as identity verifies it (eregion_core/identity_operator.py): M9124 takes a signature that does
not hold, M9125 another key than the pinned one, M9126 an approval of another request, M9127 a request whose
bytes changed after the gesture, M9128 an approval expired, M9129 an approval replayed, M9130 one issued ahead
of the clock, M9131 one valid too long, M9132 signs under the action queue's domain (a request of the console
reads as an approval).

The key (eregion_core/identity_operator.py): M9133 draws or uses it on Imladris, M9134 draws one when signing
(a key nobody pinned).

The workstation's command (scripts/identity_act.py): M9135 signs a name « typed » through a pipe.

Measured by tests/unit/test_identity_operator.py and tests/unit/test_identity_act.py (a fake ssh)."""
_T = "tests/unit/test_identity_operator.py"
_A = "tests/unit/test_identity_act.py"
OP = "eregion_core/identity_operator.py"
ACT = "scripts/identity_act.py"

MUTANTS = [
    ("M9124", "an approval whose signature does not hold taken (IR1ch)", OP,
     "    if not watch_key.holds(pin, DOMAIN, doc):\n",
     "    if False:\n"),
    ("M9125", "an approval signed by another key than the operator's pinned one taken by its fingerprint (IR1ch)", OP,
     '    if doc["key"] != want:\n',
     "    if False:\n"),
    ("M9126", "an approval of another request taken for this one (IR1ch)", OP,
     '    if doc["request"]["id"] != request_id:\n',
     "    if False:\n"),
    ("M9127", "a request whose bytes changed after the operator's gesture run on his approval (IR1ch)", OP,
     '    if doc["request"]["digest"] != digest(request_bytes):\n',
     "    if False:\n"),
    ("M9128", "an expired approval taken (IR1ch)", OP,
     "    if now >= expires:\n",
     "    if False:\n"),
    ("M9129", "an approval replayed taken twice (IR1ch)", OP,
     "    if not fresh:\n",
     "    if False:\n"),
    ("M9130", "an approval issued ahead of the executor's clock taken (IR1ch)", OP,
     "    if issued - now > timedelta(seconds=SKEW_S):\n",
     "    if False:\n"),
    ("M9131", "an approval valid longer than its bound taken (IR1ch)", OP,
     "    if expires - issued > timedelta(seconds=MAX_LIFETIME_S):\n",
     "    if False:\n"),
    ("M9132", "the approval signed under the action queue's domain: a console's request reads as one (IR1ch)", OP,
     'DOMAIN = "eregion.identity-operator/1"\n',
     'DOMAIN = "eregion.action-request/1"\n'),
    ("M9133", "the operator's key drawn or used on Imladris, where root would hold it (IR1ch)", OP,
     "    if (home / IMLADRIS_MARK).exists():\n",
     "    if False:\n"),
    ("M9134", "a key drawn when signing: an approval signed by a key nobody pinned (IR1ch)", OP,
     "    if not (directory / KEY_FILE).exists():\n",
     "    if False:\n"),
    ("M9135", "a name « typed » through a pipe signed (IR1ch)", ACT,
     "    if not (sys.stdin.isatty() if tty is None else tty):\n",
     "    if False:\n"),
]
TESTS = {m[0]: (_A if m[2] == ACT else _T) for m in MUTANTS}
