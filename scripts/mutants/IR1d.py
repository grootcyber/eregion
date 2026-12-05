"""IR1d (#1651): a write of identity's with no receipt of its own, a critical card decided by the code
(docs/design/reponse-identite.md §9.17).

The core (glorfindel/detection_rules.py): M9901 no longer reads the mark in ``_grave`` — the card of a write
without its receipt opens high, not critical.

The judgment (glorfindel/providers/azure/entra_receipts.py): M9902 believes a receipt without its signature
read (``identity_receipts.said`` skipped) — a receipt of another key, or tampered with, accounts for a write;
M9903 matches a receipt of another verb; M9904 a receipt of another principal; M9905 a receipt out of the
write's window; M9906 sets every write aside as another application's — identity's writes never a card.

Measured by tests/unit/test_entra_receipts.py."""
_T = "tests/unit/test_entra_receipts.py"
CORE = "glorfindel/detection_rules.py"
ER = "glorfindel/providers/azure/entra_receipts.py"

MUTANTS = [
    ("M9901", "a write of identity's without its receipt not grave: its card high, not critical (IR1d)", CORE,
     "            or bool(row.get(UNRECEIPTED))\n",
     ""),
    ("M9902", "a receipt of identity's believed without its signature read (IR1d)", ER,
     "        doc, why = ir.said(service, request, public=public, root=root)\n",
     "        doc, why = json.loads(ir.receipt_path(service, request, root).read_text()), \"\"\n"),
    ("M9903", "a receipt of another verb accounts for identity's write (IR1d)", ER,
     '        if (str(d.get("target") or "").strip().lower() == target and target and d.get("verb") == verb\n',
     '        if (str(d.get("target") or "").strip().lower() == target and target\n'),
    ("M9904", "a receipt of another principal accounts for identity's write (IR1d)", ER,
     '        if (str(d.get("target") or "").strip().lower() == target and target and d.get("verb") == verb\n',
     '        if (target and d.get("verb") == verb\n'),
    ("M9905", "a receipt out of the write's window accounts for it (IR1d)", ER,
     "                and signed - timedelta(seconds=BEFORE_S) <= at <= signed + timedelta(seconds=AFTER_S)\n",
     "                and True\n"),
    ("M9906", "identity's writes set aside as another application's: never a card (IR1d)", ER,
     '        elif str(row.get("ActorAppId") or "").strip().lower() != app:\n',
     '        elif str(row.get("ActorAppId") or "").strip().lower() != app or True:\n'),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {CORE: _T, ER: _T}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS}
