"""PIC1 (#2191): the guest's series minute by minute shows first the volume that peaked highest, its peak always among
the rows shown and kept; the harness plays production's message. M10056–M10062, measured by
tests/unit/test_series_by_peak.py."""
CATALOG = "glorfindel/enquiry/catalog.py"
_T = "tests/unit/test_series_by_peak.py"

MUTANTS = [
    ("M10056", "the series served in the query's order: past ten rows, the volume that writes hidden by its name (PIC1)",
     CATALOG,
     "rows=par_pic(rows) if read.id in PAR_PIC else rows, ingere=seen)",
     "rows=rows, ingere=seen)"),
    ("M10057", "a row that measures nothing (a null, the horizon) shown before the measures (PIC1)", CATALOG,
     "        return (_pic(row) is None, -pics.get(volume, 0.0), volume, minute is None,\n",
     "        return (_pic(row) is not None, -pics.get(volume, 0.0), volume, minute is None,\n"),
    ("M10058", "the first ten rows whatever they hold: the peak of a volume longer than ten minutes cut (PIC1)", CATALOG,
     "    return rows[:n] if haut < n else rows[haut - n + 1:haut + 1]\n",
     "    return rows[:n]\n"),
    ("M10059", "the memory per object keeps the first five rows, not the peak's (PIC1)",
     "glorfindel/enquiry/reference.py",
     "    rows = catalog.coupe(reading.id, reading.rows, LIGNES_MAX) if reading.etat == catalog.LIGNES else []\n",
     "    rows = reading.rows[:LIGNES_MAX] if reading.etat == catalog.LIGNES else []\n"),
    ("M10060", "the state keeps the first ten rows, not the peak's: decide reads another cut than the loop (PIC1)",
     "glorfindel/enquiry/production.py",
     "for r in catalog.coupe(lu.id, lu.rows, LIGNES_GARDEES)]",
     "for r in lu.rows[:LIGNES_GARDEES]]"),
    ("M10061", "a citation resolved on the first ten rows: number 10 names another row than the one shown (PIC1)",
     "glorfindel/enquiry/loop.py",
     "            shown = catalog.coupe(rid, lu.rows, message.LIGNES_MONTREES)\n",
     "            shown = lu.rows[:message.LIGNES_MONTREES]\n"),
    ("M10062", "the harness judges the model on a message without the enquiry, which the watch never sends (PIC1)",
     "scripts/harness_enquete.py",
     "    if passe is not None:\n        state[\"past_cycles\"] = [dict(p) for p in passe]\n    out = decide(state)\n",
     "    state.pop(\"enquete\", None)\n    if passe is not None:\n"
     "        state[\"past_cycles\"] = [dict(p) for p in passe]\n    out = decide(state)\n"),
]
TESTS = {
    "M10056": f"{_T}::test_the_peak_is_in_the_loop_s_message_in_decide_s_and_in_the_reference",
    "M10057": f"{_T}::test_a_row_that_measures_nothing_never_comes_before_a_measure",
    "M10058": f"{_T}::test_a_volume_longer_than_the_cut_keeps_the_minute_of_its_peak",
    "M10059": f"{_T}::test_the_peak_is_in_the_loop_s_message_in_decide_s_and_in_the_reference",
    "M10060": f"{_T}::test_the_peak_is_in_the_loop_s_message_in_decide_s_and_in_the_reference",
    "M10061": f"{_T}::test_the_loop_s_message_numbers_the_rows_shown_and_says_the_rest",
    "M10062": f"{_T}::test_the_harness_sends_decide_what_the_watch_sends_on_the_same_input",
}
