"""IR1d (#1651): a write of identity's with no receipt of its own, a critical card decided by the code
(docs/design/reponse-identite.md §9.17).

The core (glorfindel/detection_rules.py): M9901 no longer reads the mark in ``_grave`` — the card of a write
without its receipt opens high, not critical.

The judgment (glorfindel/providers/azure/entra_receipts.py): M9902 believes a receipt without its signature
read (``identity_receipts.said`` skipped) — a receipt of another key, or tampered with, accounts for a write;
M9903 matches a receipt of another verb; M9904 a receipt of another principal; M9905 a receipt out of the
write's window; M9906 takes identity's writes for another application's — identity's writes never matched.

Relecture r1: M9941 lets one receipt account for two writes (its binding not read); M9942 matches a receipt
not ``done`` (received, refused, failed); M9943 reads every receipt past ``MAX_RECEIPTS``; M9944 sets aside a
write that names no application id (its actor said by its principal alone) — never a card; M9945 sets aside
another application's write that a receipt of identity's accounts for (a client id configured wrong, every
write of identity's silent); M9946 the bench's rule drops the row of an application whose ``appId`` is empty
(infra/glorfindel-host/client_rules.bench.yaml).

Measured by tests/unit/test_entra_receipts.py."""
_T = "tests/unit/test_entra_receipts.py"
CORE = "glorfindel/detection_rules.py"
ER = "glorfindel/providers/azure/entra_receipts.py"
BENCH = "infra/glorfindel-host/client_rules.bench.yaml"

MUTANTS = [
    ("M9901", "a write of identity's without its receipt not grave: its card high, not critical (IR1d)", CORE,
     "            or bool(row.get(UNRECEIPTED))\n",
     ""),
    ("M9902", "a receipt of identity's believed without its signature read (IR1d)", ER,
     "        doc, why = ir.said(service, request, public=public, root=root)\n",
     "        doc, why = json.loads(ir.receipt_path(service, request, root).read_text()), \"\"\n"),
    ("M9903", "a receipt of another verb accounts for identity's write (IR1d)", ER,
     '    return (str(d.get("target") or "").strip().lower() == target and bool(target) and d.get("verb") == verb\n',
     '    return (str(d.get("target") or "").strip().lower() == target and bool(target)\n'),
    ("M9904", "a receipt of another principal accounts for identity's write (IR1d)", ER,
     '    return (str(d.get("target") or "").strip().lower() == target and bool(target) and d.get("verb") == verb\n',
     '    return (bool(target) and d.get("verb") == verb\n'),
    ("M9905", "a receipt out of the write's window accounts for it (IR1d)", ER,
     "            and signed - timedelta(seconds=BEFORE_S) <= at <= signed + timedelta(seconds=AFTER_S))\n",
     "            and True)\n"),
    ("M9906", "identity's writes taken for another application's: never matched to their receipt (IR1d)", ER,
     "        elif actor != app:\n",
     "        elif actor != app or True:\n"),
    ("M9941", "one receipt accounts for two writes: its binding not read (IR1d r1)", ER,
     "        if _covers(d, target, verb, at) and owner in (None, rid):\n",
     "        if _covers(d, target, verb, at):\n"),
    ("M9942", "a receipt not done (received, refused, failed) accounts for a write (IR1d r1)", ER,
     '            and d.get("state") == "done"\n',
     ""),
    ("M9943", "every receipt read past MAX_RECEIPTS (IR1d r1)", ER,
     "    if len(names) > MAX_RECEIPTS:\n",
     "    if False:\n"),
    ("M9944", "a write naming no application id set aside, never a card (IR1d r1)", ER,
     "        elif not actor:\n",
     "        elif False:\n"),
    ("M9945", "another application's write a receipt of identity's accounts for set aside (IR1d r1)", ER,
     "            why = _echo(row, docs)\n",
     '            why = ""\n'),
    ("M9946", "the bench's rule drops an application's row whose appId is empty (IR1d r1)", BENCH,
     "      | where isnotempty(ActorAppId) or isnotempty(ActorId)\n",
     "      | where isnotempty(ActorAppId)\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {CORE: _T, ER: _T, BENCH: _T}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS}
