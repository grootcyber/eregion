"""IR1cq (#1827; Jonathan's option A of 07/12, Q6): identity's receipts « done » kept 30 days, as long as its
register keeps the verb — the console offers the way back only while identity would take it: its evidence still
read again, the verb held (docs/design/reponse-identite.md §9.14).

The executor (glorfindel/identity_executor.py): M2535 sweeps a receipt ``done`` at two hours, as before; M2536
keeps every receipt 30 days, whatever its state — past the 2,000 the watch reads at identity's rates. The console
(eregion_console/identity_requests.py): M2537 reads the 256 newest receipts only, a receipt ``done`` behind them
no longer offering the way back. Review r1: M3831 offers the way back past the days identity reads the evidence
over (refused ``evidence_mismatch``, a critical card); M3832 offers it on a receipt ``done`` Graph never said held
(refused ``nothing_to_undo``); M3833 lets the adapter read the evidence over its own days, no longer the constant
the console bounds by (glorfindel/providers/azure/identity_evidence.py).

Measured by tests/unit/test_identity_executor.py (its sweep, the evidence's window) and
tests/unit/test_console_identity_requests.py."""
_T = "tests/unit/test_identity_executor.py -k receipt"
_C = "tests/unit/test_console_identity_requests.py -k behind_many_newer"
_E = "tests/unit/test_console_identity_requests.py -k reads_its_evidence"
_H = "tests/unit/test_console_identity_requests.py -k never_said_held"
_W = "tests/unit/test_identity_executor.py -k identitys_own_window"
IE = "glorfindel/identity_executor.py"
IDR = "eregion_console/identity_requests.py"
EV = "glorfindel/providers/azure/identity_evidence.py"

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
    ("M3831", "the way back offered past the days identity reads the evidence over: refused evidence_mismatch, a "
              "critical card (IR1cq r1)", IDR,
     "    if until is None or now >= until:\n",
     "    if until is None:\n"),
    ("M3832", "the way back offered on a receipt done Graph never said held: refused nothing_to_undo (IR1cq r1)",
     IDR,
     '    if done and not any(q.get("held") is True for q in done):\n',
     '    if done and not any(q.get("held") is not False for q in done):\n'),
    ("M3833", "the adapter reads the evidence over its own days, no longer the constant the console bounds the "
              "way back by (IR1cq r1)", EV,
     "EVIDENCE_DAYS = iq.EVIDENCE_DAYS\n",
     "EVIDENCE_DAYS = 4\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
TESTS = {"M2535": _T, "M2536": _T, "M2537": _C, "M3831": _E, "M3832": _H, "M3833": _W}
