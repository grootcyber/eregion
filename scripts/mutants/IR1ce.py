"""IR1ce (#1652): the console's side of the identity queue (docs/design/reponse-identite.md §9.14).

The click (eregion_console/identity_requests.py): M9907 deposits a request bound to no card; M9908 shows no
command of the workstation for a heavy verb; M9909 deposits a second request while the first waits; M9910 asks
the proposal's verb when its way back is clicked; M9914 asks the way back before its verb was done.
The card resolved: M9911 leaves the requests of a card acknowledged in the console (api.py; re-anchored by FS1i:
settled at the read of the receipt of the watch's acknowledgement); M9912 leaves those
of a card resolved elsewhere at the page's read. The page (glorfindel.js): M9913 writes the principal's name raw.
After the review r1 (finding 7, finding 3): M9947 says on a card the receipts of every card (re-anchored by
IR1cn on the card's filter of the receipts bound by id: anchored on the swept receipts' filter, it repeated
M9865, review r4 of IR1ce); M9948 runs the settling loop with the switch off; M9949 never checks again a receipt written again; M9950 withdraws the
request of a card born after the page's photo of the pending cards.
After the review r2 (finding A: the console counts as identity counts): M9983 forgets a verb failed once taken
(``write_failed``, ``interrupted``); M9984 lets a request waiting on another proposal of the card not hold the click.
After the review r3 (finding 1: ``interrupted`` as ``recover`` writes it, no card, no verb; finding 2: the way back
past the receipts' keep): M9999 binds no receipt naming no card to its request; M9866 counts the receipt's empty
verb, not the request's; M9865 says a receipt naming no card, its request gone, on every card; M9970 says the old
reason of the way back (« never ran »), false past the receipts' keep.

Measured by tests/unit/test_console_identity_requests.py; M9911 since FS1i by tests/unit/test_state_queue.py (the
acknowledgement through the queue, read from its receipt)."""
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
     "    identity_requests.settle(None, _RUNS)   # IR1ce: its identity requests withdrawn\n",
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
    ("M9947", "an identity card says the receipts of every card, bound by the request's id (IR1ce r1, IR1cn)", IDR,
     '    by_id = {str(r.get("request") or ""): r for r in (read or []) if r.get("card") in (card_id, "")}\n',
     '    by_id = {str(r.get("request") or ""): r for r in (read or [])}\n'),
    ("M9948", "the settling loop runs with the identity queue off (IR1ce r1)", IDR,
     "    if not iq.enabled():\n        return\n",
     "    if False:\n        return\n"),
    ("M9949", "a receipt written again never checked again (IR1ce r1)", IDR,
     "        if held is None or held[0] != version:\n",
     "        if held is None:\n"),
    ("M9950", "the request of a card born after the page's photo withdrawn (IR1ce r1)", IDR,
     "        return card_id in now\n",
     "        return False\n"),
    ("M9983", "a verb failed once taken (write_failed, interrupted) not counted on the card (IR1ce r2)", IDR,
     'TAKEN_FAILED = frozenset({"write_failed", "interrupted"})\n',
     "TAKEN_FAILED = frozenset()\n"),
    ("M9984", "a request waiting on another proposal of the card does not hold the click (IR1ce r2)", IDR,
     '    waiting = [q for q in seen["requests"] if q["live"]]\n',
     '    waiting = [q for q in seen["requests"] if q["live"] and q["proposal"] in (digest, "") and q["verb"] == verb]\n'),
    ("M9999", "a receipt of identity naming no card (interrupted) bound to no request (IR1ce r3)", IDR,
     '    by_id = {str(r.get("request") or ""): r for r in (read or []) if r.get("card") in (card_id, "")}\n',
     '    by_id = {str(r.get("request") or ""): r for r in (read or []) if r.get("card") == card_id}\n'),
    ("M9866", "the verb counted the receipt's, empty when it names none, not the request's (IR1ce r3)", IDR,
     '    out = {"id": str(req.get("id") or ""), "verb": str(req.get("verb") or ""),\n',
     '    out = {"id": str(req.get("id") or ""), "verb": str((receipt or req).get("verb") or ""),\n'),
    ("M9865", "a receipt naming no card, its request gone, said on every card (IR1ce r3)", IDR,
     '                 if card_id and r.get("card") == card_id]\n',
     '                 if r.get("card") in (card_id, "")]\n'),
    ("M9970", "the way back refused with its old reason, false past the receipts' keep (IR1ce r3)", IDR,
     '        return {"error": f"no receipt of identity read saying {said} done on this card: the way back is not asked "\n',
     '        return {"error": f"{iq.REFUSALS[\'nothing_to_undo\']} ({said} is not done on this card)", "_": ""\n'),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
TESTS = {m[0]: _T for m in MUTANTS}
TESTS["M9911"] = "tests/unit/test_state_queue.py"
