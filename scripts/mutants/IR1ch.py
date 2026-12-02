"""IR1ch (#1503): the operator's key, and his approval of a heavy verb of identity
(docs/design/reponse-identite.md §9.13).

The approval, as identity verifies it (eregion_core/identity_operator.py): M9124 takes a signature that does
not hold, M9125 another key than the pinned one, M9126 an approval of another request, M9127 a request whose
bytes changed after the gesture, M9128 an approval expired, M9129 an approval replayed, M9130 one issued ahead
of the clock, M9131 one valid too long, M9132 signs under the action queue's domain (a request of the console
reads as an approval).

The key (eregion_core/operator_key.py): M9133 draws or uses it on Imladris, M9134 draws one when signing
(a key nobody pinned), M9148 writes it in clear, M9149 opens a key written in clear (Q9.9: a code session
that read the file would sign).

The workstation's command (scripts/identity_act.py): M9135 signs a name « typed » through a pipe, M9150 a
request beyond its bound; the deposit, M9151 through a directory that is a link, M9152 into a directory of
the approval's name, M9153 through a link at its aside name (review r1, 4).

Measured by tests/unit/test_identity_operator.py, tests/unit/test_operator_key.py and
tests/unit/test_identity_act.py (a fake ssh)."""
_T = "tests/unit/test_identity_operator.py"
_A = "tests/unit/test_identity_act.py"
_K = "tests/unit/test_operator_key.py"
OP = "eregion_core/identity_operator.py"
KEY = "eregion_core/operator_key.py"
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
    ("M9133", "the operator's key drawn or used on Imladris, where root would hold it (IR1ch)", KEY,
     "    if marks:\n",
     "    if False:\n"),
    ("M9134", "a key drawn when signing: an approval signed by a key nobody pinned (IR1ch)", KEY,
     "    if not (directory / KEY_FILE).exists():\n",
     "    if False:\n"),
    ("M9135", "a name « typed » through a pipe signed (IR1ch)", ACT,
     "    if not (sys.stdin.isatty() if tty is None else tty):\n",
     "    if False:\n"),
    ("M9148", "the operator's key written in clear: a code session that reads it signs (IR1ch r1, Q9.9)", KEY,
     "        sealed = PrivateFormat.OpenSSH.encryption_builder().kdf_rounds(KDF_ROUNDS).build(passphrase.encode(\"utf-8\"))\n",
     "        sealed = NoEncryption()\n"),
    ("M9149", "a key written in clear opened all the same (IR1ch r1, Q9.9)", KEY,
     "        key = load_ssh_private_key(data, passphrase.encode(\"utf-8\"))\n",
     "        key = load_ssh_private_key(data, passphrase.encode(\"utf-8\") if b\"bcrypt\" in __import__(\"base64\")"
     ".b64decode(b\"\".join(data.splitlines()[1:-1])) else None)\n"),
    ("M9150", "a request beyond the bound shown and signed (IR1ch r1)", ACT,
     "        if len(data) > READ_MAX:\n",
     "        if False:\n"),
    ("M9151", "the approval deposited through a directory that is a link (IR1ch r1)", ACT,
     "test -d {d} && test ! -L {d} || exit 3; ",
     "test -d {d} || exit 3; "),
    ("M9152", "the approval moved into a directory of its own name (IR1ch r1)", ACT,
     "&& mv -fT {d}/",
     "&& mv -f {d}/"),
    ("M9153", "the approval written through a link at its aside name (IR1ch r1)", ACT,
     'command = (f"umask 077; set -C; test -d',
     'command = (f"umask 077; test -d'),
]
TESTS = {m[0]: {ACT: _A, KEY: _K}.get(m[2], _T) for m in MUTANTS}
