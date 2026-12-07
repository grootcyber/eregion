"""IR1cq (#1827; Jonathan's option A of 07/12, Q6): identity's receipts « done » kept 30 days, as long as its
register keeps the verb — the console asks the way back while identity would accept it (docs/design/
reponse-identite.md §9.14).

The executor (glorfindel/identity_executor.py): M2535 sweeps a receipt ``done`` at two hours, as before; M2536
keeps every receipt 30 days, whatever its state — past the 2,000 the watch reads at identity's rates. The console
(eregion_console/identity_requests.py): M2537 reads the 256 newest receipts only, a receipt ``done`` behind them
no longer offering the way back.

Measured by tests/unit/test_identity_executor.py (its sweep) and tests/unit/test_console_identity_requests.py."""
_T = "tests/unit/test_identity_executor.py -k receipt"
_C = "tests/unit/test_console_identity_requests.py -k behind_many_newer"
IE = "glorfindel/identity_executor.py"
IDR = "eregion_console/identity_requests.py"

MUTANTS = [
    ("M2535", "a receipt done swept two hours after its writing, its way back no longer asked from the console "
              "(IR1cq)", IE,
     "                if at - st.st_mtime < DONE_KEEP_S and self._done(e.name, st, done):\n",
     "                if at - st.st_mtime < RECEIPT_KEEP_S and self._done(e.name, st, done):\n"),
    ("M2536", "every receipt kept 30 days, whatever its state: past what the watch reads (IR1cq)", IE,
     '            held = (version, doc is not None and doc["state"] == "done")\n',
     '            held = (version, doc is not None)\n'),
    ("M2537", "the console reads the 256 newest receipts alone: a receipt done behind them offers no way back "
              "(IR1cq)", IDR,
     "RECEIPTS_SEEN = ir.READ_MAX\n",
     "RECEIPTS_SEEN = 256\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
TESTS = {"M2535": _T, "M2536": _T, "M2537": _C}
