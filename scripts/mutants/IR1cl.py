"""IR1cl (#1511): the operator's gesture bounded (docs/design/reponse-identite.md §9.13, « Ce qu'IR1cl
ferme »).

The approval (eregion_core/identity_operator.py): M9619 reads a fraction a double rounds or flushes
(``9007199254740993.0``, ``1e-4000``): the command shows one value, signs the bytes of another; M9620 reads an
integer beyond 2**53, which another reader rounds; M9621 signs an approval larger than identity reads (its
widest name: malformed, the gesture lost); M9622 checks the clock before the length signed: an approval both
valid ten minutes and two minutes ahead is refused as not yet valid, not critical.

The workstation's command (scripts/identity_act.py): M9623 warns of a look-alike on the bytes alone — a
``\\u0430`` written in ASCII goes unwarned; M9624 gives ssh the first Ed25519 key of the dedicated file, not
the pinned one; M9625 lets an option out of the pinned form through (ProxyCommand, KnownHostsCommand…);
M9626 frames a request whose verb is none of identity's; M9627 says « nothing deposited » when the deposit's
outcome is unknown (the directory not synced after the rename, ssh's own failure).

On Imladris (scripts/identity_remote.py): M9628 takes a directory Compose resolves outside the home, or the
home itself.

The review r1 (scripts/identity_act.py): M9675 frames a tenant identity refuses (a look-alike, a long one full
of blanks); M9676 gives ssh a private copy whose path a blank, a ``%`` or a ``$`` makes read otherwise.

Measured by tests/unit/test_identity_operator.py and tests/unit/test_identity_act.py (a fake ssh, a fake
docker)."""
_T = "tests/unit/test_identity_operator.py"
_A = "tests/unit/test_identity_act.py"
OP = "eregion_core/identity_operator.py"
ACT = "scripts/identity_act.py"
REM = "scripts/identity_remote.py"

MUTANTS = [
    ("M9619", "a number a double rounds or flushes read, shown otherwise than signed (IR1cl)", OP,
     "    if Decimal(text) != Decimal(repr(value)):\n",
     "    if False:\n"),
    ("M9620", "an integer beyond 2**53 read, rounded by another reader (IR1cl)", OP,
     "    if abs(value) > SAFE_INTEGER:\n",
     "    if False:\n"),
    ("M9621", "an approval larger than identity reads signed: the gesture lost as malformed (IR1cl)", OP,
     "    if len(dumps(body)) > MAX_BYTES:\n",
     "    if False:\n"),
    ("M9622", "the clock checked before the length signed: a forged lifetime refused as not critical (IR1cl)", OP,
     "    if expires - issued > timedelta(seconds=MAX_LIFETIME_S):\n"
     '        raise Refused("too_long", f"valid for {(expires - issued).total_seconds():.0f} s (at most "\n'
     '                                  f"{MAX_LIFETIME_S} s)")\n'
     "    if issued - now > timedelta(seconds=SKEW_S):\n"
     '        raise Refused("not_yet_valid", f"issued {(issued - now).total_seconds():.0f} s ahead of the executor\'s "\n'
     '                                       f"clock (at most {SKEW_S} s): {CLOCK}")\n',
     "    if issued - now > timedelta(seconds=SKEW_S):\n"
     '        raise Refused("not_yet_valid", f"issued {(issued - now).total_seconds():.0f} s ahead of the executor\'s "\n'
     '                                       f"clock (at most {SKEW_S} s): {CLOCK}")\n'
     "    if expires - issued > timedelta(seconds=MAX_LIFETIME_S):\n"
     '        raise Refused("too_long", f"valid for {(expires - issued).total_seconds():.0f} s (at most "\n'
     '                                  f"{MAX_LIFETIME_S} s)")\n'),
    ("M9623", "a look-alike warned on the request's bytes alone: one escaped in ASCII unwarned (IR1cl)", ACT,
     "    if out_of_ascii(doc):\n",
     "    if not data.isascii():\n"),
    ("M9624", "ssh given the dedicated file's first key, not the pinned one (IR1cl)", ACT,
     "        if blob is not None and fingerprint_of(blob) == want:\n",
     "        if blob is not None:\n"),
    ("M9625", "an ssh option out of the pinned form let through (IR1cl)", ACT,
     '            if want == "" or (want is not None and got.strip().lower() != want):\n',
     '            if want is not None and want != "" and got.strip().lower() != want:\n'),
    ("M9626", "a request whose verb is none of identity's framed and signed (IR1cl)", ACT,
     "    if verb not in iq.VERBS or not isinstance(tenant, str)",
     "    if False and verb not in iq.VERBS or not isinstance(tenant, str)"),
    ("M9627", "a deposit whose outcome is unknown said « nothing deposited » (IR1cl)", ACT,
     "NOT_DEPOSITED = (2, 5, 6, 7, 8, 10, 11)\n",
     "NOT_DEPOSITED = (1, 2, 5, 6, 7, 8, 9, 10, 11)\n"),
    ("M9628", "a directory Compose resolves outside the home, or the home itself, taken (IR1cl)", REM,
     '    if os.path.normpath(source) != source or rel == "." or rel.startswith(".."):\n',
     "    if False:\n"),
    ("M9675", "a tenant identity refuses framed as what is approved: a look-alike, blanks, a length (IR1cl r1)", ACT,
     "not isinstance(tenant, str) or not iq._TENANT.fullmatch(tenant) \\\n",
     "not isinstance(tenant, str) or not tenant \\\n"),
    ("M9676", "a temporary directory ssh reads otherwise (a blank, a %, a $) given whole to ssh (IR1cl r1)", ACT,
     "        if not _COPY_PATH.fullmatch(str(self._dir)):\n",
     "        if False:\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {ACT: _A, REM: _A}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS if m[2] in _BY_FILE}
TESTS |= {m[0]: _T for m in MUTANTS if m[2] not in _BY_FILE}
