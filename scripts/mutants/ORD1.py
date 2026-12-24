"""ORD1 (#2193): the four reads that list events show first the row nearest the signal; the two Syslog queries of the
loop are ordered before their limit and their cut is said; a record of before PIC1 still names its volumes.
M10070–M10076, measured by tests/unit/test_reads_nearest_signal.py."""
CATALOG = "glorfindel/enquiry/catalog.py"
LECTEUR = "glorfindel/enquiry/lecteur.py"
_T = "tests/unit/test_reads_nearest_signal.py"

MUTANTS = [
    ("M10070", "the rows served in the read's own order: past ten, the event nearest the signal hidden by older ones (ORD1)",
     CATALOG,
     "            rows = par_proximite(read.id, rows, at)\n",
     "            rows = list(rows)\n"),
    ("M10071", "a row without an hour shown before the one nearest the signal (ORD1)", CATALOG,
     "            return (True, rien, rien, at, texte)\n",
     "            return (False, rien, rien, at, texte)\n"),
    ("M10072", "a job read as an instant, its start: the one running at the signal behind one long finished (ORD1)", CATALOG,
     "        if fin and t <= at:\n",
     "        if False:\n"),
    ("M10073", "no order before the limit in the loop's text: the lines Log Analytics likes, not the nearest (ORD1)", CATALOG,
     "            \"| order by Ecart asc, TimeGenerated asc, SyslogMessage asc\\n\"\n",
     "            \"\"\n"),
    ("M10074", "the row past the limit dropped and nothing said: a cut read as the whole answer (ORD1)", LECTEUR,
     "            return catalog.Lu(rows[:n], coupee=True)\n",
     "            return rows[:n]\n"),
    ("M10075", "the cut known by the reader, lost by the loop: neither its message nor decide's says it (ORD1)",
     "glorfindel/enquiry/loop.py",
     "                                       coupee=coupee)\n",
     "                                       coupee=False)\n"),
    ("M10076", "a record without its volumes' names says no volume is tied to no disk of the host (ORD1)",
     "glorfindel/dossier_guest.py",
     ".get(\"volumes\") or [g.get(\"volume\") for g in serie]",
     ".get(\"volumes\") or []"),
]

TESTS = {
    "M10070": f"{_T}::test_past_ten_rows_the_nearest_the_signal_is_the_first_the_loop_and_decide_read",
    "M10071": f"{_T}::test_a_row_without_an_hour_comes_last_and_breaks_nothing",
    "M10072": f"{_T}::test_a_job_is_ordered_by_the_distance_from_the_signal_to_its_interval",
    "M10073": f"{_T}::test_past_its_limit_the_query_returns_the_rows_nearest_the_signal",
    "M10074": f"{_T}::test_the_cut_is_said_only_when_there_were_more_rows",
    "M10075": f"{_T}::test_the_loop_decide_and_the_card_s_state_say_the_cut_and_nothing_else_changes",
    "M10076": f"{_T}::test_a_record_without_its_volumes_names_the_ones_of_its_minutes",
}
