"""IR1ch (#1503): the operator's key, and his approval of a heavy verb of identity
(docs/design/reponse-identite.md §9.13).

The approval, as identity verifies it (eregion_core/identity_operator.py): M9124 takes a signature that does
not hold, M9125 drops the pinned key's fingerprint check (another key's approval is then refused by its
signature, under the wrong code: the card's reason lies), M9126 an approval of another request, M9127 a
request whose bytes changed after the gesture, M9128 an approval expired, M9129 an approval replayed, M9130 one
issued ahead of the clock, M9131 one valid too long, M9132 signs under the action queue's domain (one signature
then valid for two uses — the form and the pin still tell them apart today), M9180 reads a number out of range
as infinite.

The key (eregion_core/operator_key.py): M9133 draws or uses it on Imladris, M9134 draws one when signing finds
none (a key nobody pinned), M9148 writes it in clear, M9149 opens a key written in clear (Q9.9: a code session
that read the file would sign), M9178 follows a link to its directory, M9179 opens a key of a weaker
derivation, M9181 says « wrong passphrase » when bcrypt is absent.

The workstation's command (scripts/identity_act.py): M9135 signs a name « typed » through a pipe, M9150 a
request beyond its bound, M9174 reads the passphrase in clear when the terminal cannot hide it, M9175 shows a
name out of ASCII as it looks, M9176 takes an ssh without `-F none`, M9177 takes /dev/null for the pinned
known_hosts. On Imladris (scripts/identity_remote.py): M9151 opens a directory on the way through a link,
M9152 leaves the aside file after a failed deposit, M9153 opens the aside file as any file (through a link).

The key pinned at identity, after IR1ci (infra/glorfindel-host/host_env.py --check): M9188 pushes a key
identity would not read, M9189 identity switched on without the key.

Measured by tests/unit/test_identity_operator.py, tests/unit/test_operator_key.py,
tests/unit/test_identity_act.py (a fake ssh) and tests/unit/test_identity_place.py (--check)."""
_T = "tests/unit/test_identity_operator.py"
_A = "tests/unit/test_identity_act.py"
_K = "tests/unit/test_operator_key.py"
OP = "eregion_core/identity_operator.py"
KEY = "eregion_core/operator_key.py"
ACT = "scripts/identity_act.py"
REM = "scripts/identity_remote.py"
HOST_ENV = "infra/glorfindel-host/host_env.py"
_P = "tests/unit/test_identity_place.py"

MUTANTS = [
    ("M9124", "an approval whose signature does not hold taken (IR1ch)", OP,
     "    if not watch_key.holds(pin, DOMAIN, doc):\n",
     "    if False:\n"),
    ("M9125", "the pinned key's fingerprint unchecked: another key's approval refused under the wrong code (IR1ch)",
     OP,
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
    ("M9132", "the approval signed under the action queue's domain: one signature valid for two uses (IR1ch)", OP,
     'DOMAIN = "eregion.identity-operator/1"\n',
     'DOMAIN = "eregion.action-request/1"\n'),
    ("M9133", "the operator's key drawn or used on Imladris, where root would hold it (IR1ch)", KEY,
     "    if marks:\n",
     "    if False:\n"),
    ("M9134", "signing that finds no key draws one: an approval signed by a key nobody pinned (IR1ch r2)", KEY,
     "    if not exists(directory):\n        raise absent\n",
     "    if not exists(directory):\n        return draw(passphrase, directory, home=home, homes=homes)\n"),
    ("M9135", "a name « typed » through a pipe signed (IR1ch)", ACT,
     "    if not (sys.stdin.isatty() if tty is None else tty):\n",
     "    if False:\n"),
    ("M9148", "the operator's key written in clear: a code session that reads it signs (IR1ch r1, Q9.9)", KEY,
     "        sealed = PrivateFormat.OpenSSH.encryption_builder().kdf_rounds(KDF_ROUNDS).build(secret)\n",
     "        sealed = NoEncryption()\n"),
    ("M9149", "a key written in clear opened all the same (IR1ch r1, Q9.9)", KEY,
     '    if kdf == "none":\n'
     '        raise watch_key.KeyUnavailable(f"{path} is not encrypted: never used — a key a session could read signs "\n'
     '                                       "nothing (draw another with `make operator-key`, then pin it)")\n'
     "    if cipher != CIPHER or kdf != KDF or rounds < KDF_ROUNDS:\n"
     '        raise watch_key.KeyUnavailable(f"{path} is encrypted by {cipher}, {kdf} at {rounds} rounds — weaker than "\n'
     '                                       f"{CIPHER}, {KDF} at {KDF_ROUNDS}: never used (draw another, then pin it)")\n'
     "    try:\n"
     "        key = load_ssh_private_key(data, secret)\n"
     "    except UnsupportedAlgorithm:\n"
     "        raise watch_key.KeyUnavailable(NO_BCRYPT) from None\n"
     "    except TypeError:\n"
     '        raise watch_key.KeyUnavailable(f"{path} is not encrypted: never used") from None\n',
     "    try:\n"
     '        key = load_ssh_private_key(data, secret if kdf != "none" else None)\n'
     "    except UnsupportedAlgorithm:\n"
     "        raise watch_key.KeyUnavailable(NO_BCRYPT) from None\n"),
    ("M9150", "a request beyond the bound shown and signed (IR1ch r1)", ACT,
     "        if len(data) > READ_MAX:\n",
     "        if False:\n"),
    ("M9151", "a directory on Imladris's way to the request opened through a link (IR1ch r2)", REM,
     "            nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)\n",
     "            nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)\n"),
    ("M9152", "the aside file left on Imladris after a failed deposit (IR1ch r2)", REM,
     "            os.unlink(aside, dir_fd=fd)\n",
     "            pass\n"),
    ("M9153", "the aside file opened as any file: written through a link at its name (IR1ch r2)", REM,
     "os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd",
     "os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600, dir_fd=fd"),
    ("M9174", "the passphrase read in clear when the terminal cannot hide it (IR1ch r2)", ACT,
     '        warnings.simplefilter("error", getpass.GetPassWarning)\n',
     '        warnings.simplefilter("ignore", getpass.GetPassWarning)\n'),
    ("M9175", "the request shown with its characters out of ASCII as they look: a look-alike name unseen (IR1ch r2)",
     ACT,
     "json.dumps(body, indent=2, sort_keys=True, ensure_ascii=True)",
     "json.dumps(body, indent=2, sort_keys=True, ensure_ascii=False)"),
    ("M9176", "an ssh read with its configuration files (no -F none) (IR1ch r2)", ACT,
     '    if base[:3] != ["ssh", "-F", "none"] or len(base) < 5 or "@" not in base[-1]:\n',
     '    if len(base) < 5 or "@" not in base[-1]:\n'),
    ("M9177", "/dev/null taken for the pinned known_hosts (IR1ch r2)", ACT,
     "    if st is None or not stat.S_ISREG(st.st_mode) or st.st_size == 0:\n",
     "    if st is None:\n"),
    ("M9178", "the operator's key reached through a link to its directory (IR1ch r2)", KEY,
     "                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)\n",
     "                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)\n"),
    ("M9179", "a key of a weaker derivation opened (IR1ch r2)", KEY,
     "    if cipher != CIPHER or kdf != KDF or rounds < KDF_ROUNDS:\n",
     "    if cipher != CIPHER or kdf != KDF or rounds < 1:\n"),
    ("M9180", "a number out of range read as infinite in what is shown and signed (IR1ch r2)", OP,
     "                          parse_float=_finite)\n",
     "                          parse_float=float)\n"),
    ("M9181", "bcrypt absent said « the passphrase does not open » — or a trace (IR1ch r2)", KEY,
     "    except UnsupportedAlgorithm:\n        raise watch_key.KeyUnavailable(NO_BCRYPT) from None\n    except TypeError:\n",
     "    except TypeError:\n"),
    # ── After IR1ci (merged): host_env.py --check holds the operator's key pinned at identity ──
    ("M9188", "--check pushes an operator key identity would not read: every heavy verb refused on Imladris, "
     "unsaid before (IR1ch)", HOST_ENV,
     "    if operator and pinned({OPERATOR_KEY: operator})[0] is None:\n",
     "    if False:\n"),
    ("M9189", "--check pushes identity switched on without the operator's key pinned (IR1ch)", HOST_ENV,
     "        if not operator:\n",
     "        if False:\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {ACT: _A, REM: _A, KEY: _K, HOST_ENV: _P}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS if m[2] in _BY_FILE}
TESTS |= {m[0]: _T for m in MUTANTS if m[2] not in _BY_FILE}
