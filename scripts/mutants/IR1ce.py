"""IR1ce (#1652): the console's side of the identity queue (docs/design/reponse-identite.md §9.14).

The click (eregion_console/identity_requests.py): M9907 deposits a request bound to no card; M9908 shows no
command of the workstation for a heavy verb; M9909 deposits a second request while the first waits; M9910 asks
the proposal's verb when its way back is clicked; M9914 asks the way back before its verb was done.
The card resolved: M9911 leaves the requests of a card acknowledged in the console (api.py); M9912 leaves those
of a card resolved elsewhere at the page's read. The page (glorfindel.js): M9913 writes the principal's name raw.

Measured by tests/unit/test_console_identity_requests.py."""
_T = "tests/unit/test_console_identity_requests.py"
IDR = "eregion_console/identity_requests.py"
API = "eregion_console/api.py"
JS = "eregion_console/static/glorfindel.js"

MUTANTS = [
    ("M9907", "the identity request deposited bound to no card (IR1ce)", IDR,
     "    asked = iq.deposit(SERVICE, card_id=card_id, proposal=proposal, by=by, verb=verb, root=root)\n",
     '    asked = iq.deposit(SERVICE, card_id="", proposal=proposal, by=by, verb=verb, root=root)\n'),
    ("M9908", "no workstation command shown for a heavy identity verb (IR1ce)", IDR,
     '        out["command"] = command(asked["request"])\n',
     "        pass\n"),
    ("M9909", "a second identity request deposited while the first waits (IR1ce)", IDR,
     "    if waiting:\n",
     "    if False:\n"),
    ("M9910", "the way back clicked deposits the proposal's verb (IR1ce)", IDR,
     "    verb = verb or said\n",
     "    verb = said\n"),
    ("M9911", "a card acknowledged in the console leaves its identity requests (IR1ce)", API,
     "    await asyncio.to_thread(identity_requests.settle, None, _RUNS)   # IR1ce: its identity requests withdrawn\n",
     "    pass\n"),
    ("M9912", "a card resolved elsewhere leaves its identity requests at the page's read (IR1ce)", IDR,
     "    settle(cards, root)\n",
     "    pass\n"),
    ("M9913", "the principal's name written raw on the identity card (IR1ce)", JS,
     "    const who = `${p.target_name ? _attr(p.target_name) + ' ' : ''}",
     "    const who = `${p.target_name ? p.target_name + ' ' : ''}"),
    ("M9914", "the way back asked before its verb was done (IR1ce)", IDR,
     '    if verb != said and seen["receipts"] and not _done(seen["requests"], said):\n',
     "    if False:\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
TESTS = {m[0]: _T for m in MUTANTS}
