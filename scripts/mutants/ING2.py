"""ING2 (#2195): a rule that declares `late_s` selects on arrival; an aggregated row and an event expire apart, the
`Ing*` columns never reach what is judged, and their file outlives the pollers' memory. M10077–M10086.
Its review: what the guard cannot read is refused, never raised; the hours are written last, and a file held or full
costs them alone; a window that does not fit is said, a burst of a rule of measures only. M10087–M10092, M10133."""
ARRIVAL = "glorfindel/arrival.py"
_T = "tests/unit/test_arrival_selection.py"
_KEPT = "    return window_s - late_s if identity.startswith(\"row:\") else window_s\n"
_SELECTED = "    selected = selection_s(query)\n"

MUTANTS = [
    ("M10077", "an aggregated row known for the whole delay: a second burst on the same VM hidden two hours (ING2)",
     ARRIVAL, _KEPT, "    return window_s\n"),
    ("M10078", "an event forgotten after the selection window: read again with its last record, judged twice (ING2)",
     ARRIVAL, _KEPT, "    return window_s - late_s\n"),
    ("M10079", "`late_s` admitted on a query that never reads the arrival: the same burst again and again (ING2)",
     ARRIVAL, _SELECTED,
     "    selected = selection_s(query) or (None if \"ingestion_time()\" in query else 0.0)\n"),
    ("M10080", "`late_s` admitted on a query that names the arrival and filters nothing on it (ING2)", ARRIVAL,
     _SELECTED, "    selected = selection_s(query) or (0.0 if \"= ingestion_time()\" in query else None)\n"),
    ("M10081", "an `Ing*` column left in the row: before the model, and a new identity at each pass (ING2)", ARRIVAL,
     "            row = {k: v for k, v in row.items() if k not in mine}\n",
     "            row = {k: v for k, v in row.items() if k not in mine or k == \"IngLastAt\"}\n"),
    ("M10082", "signal_timing.jsonl pruned like what was sent: gone when the file of the isolation reads it (ING2)",
     "glorfindel/signal_timing.py", "if _age_s(one, now) <= KEEP_DAYS * 86400]", "if _age_s(one, now) <= 900]"),
    ("M10083", "an announced attack's detection keeps the three columns, straight to the model (ING2)",
     "glorfindel/agent.py",
     "arrival.strip(settled(detected_row) or own_channel.strip([detected_row])[0])",
     "settled(detected_row) or own_channel.strip([detected_row])[0]"),
    ("M10084", "a query that selects longer than its window less `late_s`: a row forgotten while still selected (ING2)",
     ARRIVAL, "    if selected > lookback_s - value:\n", "    if selected > lookback_s:\n"),
    ("M10085", "the variant of the VMs in probation not checked: it shares the rule's memory of what was sent (ING2)",
     ARRIVAL, "    if not why and probation_query:\n", "    if not why and not query:\n"),
    ("M10086", "a column read and rewritten in one step taken for the arrival it held (ING2)", ARRIVAL,
     "None if names & set(p[2:]) else _column(p[2:], rows)", "_column(p[2:], rows)"),
    ("M10087", "a query too deep or a number too long raises out of the guard: no rule loaded at all (ING2)", ARRIVAL,
     "    except (ValueError, RecursionError):", "    except _Unread:"),
    ("M10088", "the hours not written, and a rule whose query ran is told blind (ING2)",
     "glorfindel/detection_reliability.py", "|corroboration_wait|signal_timing): ", "|corroboration_wait): "),
    ("M10089", "the file of the hours held elsewhere holds the rule's thread for good: no pass any more (ING2)",
     "glorfindel/signal_timing.py", ", timeout=WAIT_S):", "):"),
    ("M10090", "the hours written before what was sent is saved: a file held makes a crash send it all again (ING2)",
     "glorfindel/detection_rules.py",
     "            _save_status(self._status)\n        self._note_timing(rule, noted)\n",
     "        self._note_timing(rule, noted)\n        with self._lock:\n            _save_status(self._status)\n"),
    ("M10091", "a `late_s` too small for the query not said: a second burst makes no card, and the rule passes for "
     "right (ING2)", ARRIVAL, "            if selected < longest - r.late_s and _aggregated(query):\n",
     "            if selected < 0:\n"),
    ("M10092", "an arrival window equal to the interval not said: a line between two passes never judged (ING2)",
     ARRIVAL, "            if selected <= r.interval_s:\n", "            if selected < r.interval_s:\n"),
    ("M10133", "a second burst said of a rule of events, which has none: a note that is false (ING2)", ARRIVAL,
     "            if selected < longest - r.late_s and _aggregated(query):\n",
     "            if selected < longest - r.late_s:\n"),
]
TESTS = {
    "M10077": f"{_T}::test_a_second_burst_after_the_selection_window_is_a_second_card",
    "M10078": f"{_T}::test_an_event_read_again_when_its_last_record_arrives_is_the_same_event",
    "M10079": f"{_T}::test_the_variant_of_a_vm_in_probation_must_select_on_arrival_too",
    "M10080": f"{_T}::test_late_s_is_read_and_checked_in_both_layers",
    "M10081": f"{_T}::test_the_message_the_model_reads_is_the_same_to_the_byte "
              f"{_T}::test_the_row_is_routed_and_known_without_its_hours",
    "M10082": f"{_T}::test_the_hours_are_kept_thirty_days_whatever_the_poller_forgets",
    "M10083": f"{_T}::test_an_announced_attacks_detection_carries_none_of_them",
    "M10084": f"{_T}::test_a_late_s_out_of_bounds_is_ignored_and_said",
    "M10085": f"{_T}::test_the_variant_of_a_vm_in_probation_must_select_on_arrival_too",
    "M10086": f"{_T}::test_what_is_not_known_is_refused",
    "M10087": f"{_T}::test_a_query_the_guard_cannot_read_never_takes_the_other_rules_away",
    "M10088": "tests/unit/test_detection_reliability.py::test_a_failed_query_is_blind_a_failed_reading_step_is_not",
    "M10089": f"{_T}::test_a_file_held_elsewhere_holds_neither_the_signals_nor_what_was_sent_nor_the_next_pass",
    "M10090": f"{_T}::test_a_file_held_elsewhere_holds_neither_the_signals_nor_what_was_sent_nor_the_next_pass",
    "M10091": f"{_T}::test_a_window_that_does_not_fit_is_said_with_the_other_notes",
    "M10092": f"{_T}::test_a_window_that_does_not_fit_is_said_with_the_other_notes",
    "M10133": f"{_T}::test_a_second_burst_is_said_of_a_rule_of_measures_only "
              f"{_T}::test_a_window_that_does_not_fit_is_said_with_the_other_notes",
}
