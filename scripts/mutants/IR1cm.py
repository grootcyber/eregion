"""IR1cm (#1611): the 8 characters of the principal's object id, read on the Discord card
(docs/design/reponse-identite.md §9.13, « Ce qu'IR1cm ferme »).

The approval (eregion_core/identity_operator.py): M9743 takes 8 characters of another principal than the watch
proposed — the console's lie unseen; M9744 takes any 8 characters when the proposal names no object id (fail
open); M9745 reads a ``target_prefix`` that is not 8 hexadecimal characters in lower case as one; M9746 signs
8 characters that are none (7, 9, out of hexadecimal) — the gesture lost at identity, or signed in capitals.

The workstation's command (scripts/identity_act.py): M9747 shows the lines before the question unmasked — the
object id whole in the request's JSON, and the 8 characters the console wrote in another of its free strings
(review r1) —, copied from what the console wrote, not read on Discord; M9784 shows the object id whole in the
frame itself; M9785 masks the 8 characters only as the object id writes them, never in capitals; M9786 masks
them only in one piece, never cut by a dash, a blank or an invisible character. M9804 (review r2) puts the backslash back in
the last alternative of ``_BETWEEN``: two readings of each escape, a request full of ``\\`` and ``\"`` masked in
exponential time — the command frozen; M9805 drops the escape of a character that is no letter nor digit: a run
of the 8 characters cut by ``\"`` or ``\\`` left shown.

The bot (glorfindel/bot_identity.py): M9748 shows the 8 characters of a proposal the watch did not sign (a
console's key, a proposal changed in the store) on the Discord card — the second channel written by the first;
M9787 shows those of a proposal the watch signed for another card (review r1).

Measured by tests/unit/test_identity_operator.py, tests/unit/test_identity_act.py and
tests/unit/test_bot_identity.py."""
_T = "tests/unit/test_identity_operator.py"
_A = "tests/unit/test_identity_act.py"
_B = "tests/unit/test_bot_identity.py"
OP = "eregion_core/identity_operator.py"
ACT = "scripts/identity_act.py"
BOT = "glorfindel/bot_identity.py"
_BETWEEN = '_BETWEEN = r"(?:\\\\u[0-9A-Fa-f]{4}|\\\\[^0-9A-Za-z]|\\\\[nrtbf]|[^0-9A-Za-z\\\\])*"\n'

MUTANTS = [
    ("M9743", "8 characters of another principal than the watch proposed taken (IR1cm)", OP,
     '    if not proposed or doc["target_prefix"] != proposed:\n',
     "    if not proposed:\n"),
    ("M9744", "any 8 characters taken when the proposal names no object id: fail open (IR1cm)", OP,
     '    if not proposed or doc["target_prefix"] != proposed:\n',
     '    if proposed and doc["target_prefix"] != proposed:\n'),
    ("M9745", "a target_prefix that is not 8 hexadecimal characters in lower case read as one (IR1cm)", OP,
     '    if not isinstance(doc["target_prefix"], str) or not _PREFIX.fullmatch(doc["target_prefix"]):\n',
     '    if not isinstance(doc["target_prefix"], str):\n'),
    ("M9746", "8 characters that are none signed (7, 9, out of hexadecimal) (IR1cm)", OP,
     "    if not isinstance(text, str) or not _PREFIX_TYPED.fullmatch(text):\n",
     "    if not isinstance(text, str):\n"),
    ("M9747", "the request's lines shown unmasked: the 8 characters copied from the console (IR1cm, r1)",
     ACT,
     "        say(hidden(line, eight))\n",
     "        say(line)\n"),
    ("M9748", "the 8 characters of a proposal the watch did not sign shown on the Discord card (IR1cm)", BOT,
     '        if aq.watch_refusal(p, "proposal", watch_public) or p.get("card") != esc.get("id") or not prefix:\n',
     '        if p.get("card") != esc.get("id") or not prefix:\n'),
    ("M9784", "the object id shown whole in the frame: the 8 characters copied from the console (IR1cm r1)", ACT,
     'f"  │ principal  {masked(target)}   (its object id',
     'f"  │ principal  {target}   (its object id'),
    ("M9785", "the 8 characters the console wrote in capitals left shown (IR1cm r1)", ACT,
     "    run = re.compile(_BETWEEN.join(re.escape(c) for c in prefix), re.IGNORECASE)\n",
     "    run = re.compile(_BETWEEN.join(re.escape(c) for c in prefix))\n"),
    ("M9786", "the 8 characters cut by a dash, a blank or an invisible character left shown (IR1cm r1)", ACT,
     "    run = re.compile(_BETWEEN.join(re.escape(c) for c in prefix), re.IGNORECASE)\n",
     "    run = re.compile(re.escape(prefix), re.IGNORECASE)\n"),
    ("M9787", "the 8 characters of a proposal signed for another card shown on this one (IR1cm r1)", BOT,
     '        if aq.watch_refusal(p, "proposal", watch_public) or p.get("card") != esc.get("id") or not prefix:\n',
     '        if aq.watch_refusal(p, "proposal", watch_public) or not prefix:\n'),
    ("M9804", "a backslash read alone between two of the 8 characters: exponential masking (IR1cm r2)", ACT,
     _BETWEEN,
     _BETWEEN.replace(r"[^0-9A-Za-z\\])*", r"[^0-9A-Za-z])*")),
    ("M9805", "the 8 characters cut by an escaped quote or backslash left shown (IR1cm r2)", ACT,
     _BETWEEN,
     _BETWEEN.replace(r"|\\[^0-9A-Za-z]|", "|")),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {OP: _T, ACT: _A, BOT: _B}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS}
