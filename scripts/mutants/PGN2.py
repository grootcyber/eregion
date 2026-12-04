"""PGN2 (#1572): a list read in part is never a fact. Each listing admits its pages through
eregion_core/next_link.py's ``PagesRead`` — each page once (a cycle raises), at most a ceiling
(past it raises) — and reads its end (``next_link``) before its values (a page that is no object
raises ``NotALink``, not an AttributeError).

M9557 the ceiling and M9558 the cycle, in ``PagesRead.admit`` itself; then one mutant per reader
that drops its admission, each measured on a fake ARM bounded in its GETs: M9559 Orodruin's contract
(``_arm_pages``), M9560 Glorfindel's rights (``check_permissions``), M9561 a restore's rights
(``_read_permissions``), M9562 the bench's VMs (``TagEnrollment.vms``: a budget spent with a page
left, read as the whole bench). The experiments that spare the chaos rights: M9563 reads the first
page alone (an experiment on the second, rights spared), M9564 takes an end that is no address for
« no experiment ». The order: M9565 (Orodruin) and M9566 (the bench's VMs) read the values before
the end, a page that is no object an AttributeError again."""
NL = "eregion_core/next_link.py"
ORO = "eregion_core/orodruin.py"
INS = "eregion_core/inscription.py"
READERS = "glorfindel/providers/azure/readers.py"
RR = "glorfindel/providers/azure/restore_rights.py"

MUTANTS = [
    ("M9557", "a listing read without ceiling: a list that never ends read on and on (PGN2)", NL,
     "        if len(self.read) >= self.max_pages:\n",
     "        if False:\n"),
    ("M9558", "a page already read admitted again: a listing that comes back on itself read on (PGN2)", NL,
     "        if key in self.read:\n",
     "        if False:\n"),
    ("M9559", "Orodruin's contract lists its pages without admitting them: no ceiling, no cycle (PGN2)", ORO,
     "        read.admit(url, params)         # PGN2: a cycle, or past the ceiling, not read whole\n",
     ""),
    ("M9560", "Glorfindel's rights listed without admitting their pages: no ceiling, no cycle (PGN2)", READERS,
     "                    read.admit(url, params)    # a cycle, or past the ceiling: not read whole\n",
     ""),
    ("M9561", "a restore's rights listed without admitting their pages: no ceiling, no cycle (PGN2)", RR,
     "        read.admit(url, params)\n",
     ""),
    ("M9562", "the bench's VMs cut by their budget, a page left, taken for the whole bench (PGN2)", INS,
     "                read.admit(url, params)\n",
     ""),
    ("M9563", "the bench's experiments read on their first page alone: one on the next page, the chaos "
     "rights spared (PGN2)", ORO,
     "    return bool(body.get(\"value\")) or bool(nxt and _arm_pages(get, nxt, None, headers, read))\n",
     "    return bool(body.get(\"value\"))\n"),
    ("M9564", "the bench's experiments whose end is no address ([], false, 0) read as « no experiment » "
     "(PGN2)", ORO,
     "    nxt = next_link(body)               # PGN2: a malformed end raises, never « no experiment »\n",
     "    nxt = body.get(\"nextLink\") or None\n"),
    ("M9565", "Orodruin's contract reads a page's values before its end: a page that is no object an "
     "AttributeError, not a list not read whole (PGN2)", ORO,
     "        url, params = next_link(body), None\n        out += body.get(\"value\") or []\n",
     "        out += body.get(\"value\") or []\n        url, params = next_link(body), None\n"),
    ("M9566", "the bench's VMs read a page's values before its end: a page that is no object an "
     "AttributeError, not a list not read whole (PGN2)", INS,
     "                url, params = next_link(body), None\n                yield from body.get(\"value\") or []\n",
     "                yield from body.get(\"value\") or []\n                url, params = next_link(body), None\n"),
]

TESTS = {
    "M9557": "tests/unit/test_next_link.py -k ceiling",
    "M9558": "tests/unit/test_next_link.py -k cycle",
    "M9559": "tests/unit/test_orodruin.py -k contract_s_listing",
    "M9560": "tests/unit/test_glorfindel.py -k check_permissions_whose",
    "M9561": "tests/unit/test_restore_console.py -k restore_rights",
    "M9562": "tests/unit/test_exercise_plan.py -k bench_vms",
    "M9563": "tests/unit/test_orodruin.py -k experiments",
    "M9564": "tests/unit/test_orodruin.py -k experiments",
    "M9565": "tests/unit/test_orodruin.py -k not_an_object",
    "M9566": "tests/unit/test_exercise_plan.py -k not_an_object",
}
