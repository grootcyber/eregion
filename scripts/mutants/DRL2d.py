"""DRL2d (#1915): the rests of DRL2 — the image's registry and window, DAYS without an empty day, the
watch that says a disagreement at once and keeps the mark of ``allowed``, the channel unread mentioned
at the rhythm armed's silence (docs/design/drill-rythme.md §5, §7, §11). M6158–M6160, M6384–M6385,
M7696–M7700.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
SD = "eregion_core/scheduled_drill.py"
ARMING = "eregion_core/drill_arming.py"
DW = "glorfindel/drill_watch.py"
TS = "tests/unit/test_scheduled_drill.py::"
T = "tests/unit/test_drill_watch.py::"

MUTANTS = [
    ("M6158", "a registry line whose slot is null or empty read as a line without one: the slot reopens "
     "(DRL2d)", SD,
     '                if "occurrence" in rec:\n',
     '                if rec.get("occurrence"):\n'),
    ("M6159", "the slot's window not checked again under the lock: the permit's rewrite took the clock past "
     "the 30 min, the occurrence plays (DRL2d)", SD,
     "        if not 0 <= (now - self.planned).total_seconds() <= WINDOW_S:\n",
     "        if False:\n"),
    ("M6160", "the hour registered read from a second reading of the clock: it may say an hour past the "
     "slot's window (DRL2d)", SD,
     '            "played": now.isoformat()}), sync=True)\n',
     '            "played": self.now().isoformat()}), sync=True)\n'),
    ("M6384", "an empty day between the commas dropped: DAYS=tue, arms Tuesday alone without a word "
     "(DRL2d)", ARMING,
     '    names = [n.strip().lower() for n in str(value or "").split(",")]\n',
     '    names = [n.strip().lower() for n in str(value or "").split(",") if n.strip()]\n'),
    ("M6385", "the command to copy back to TARGETS=<vm>: zsh reads it as a redirection (DRL2d)", DW,
     "    args = f\"DRILL={name} TARGETS=VM_NAME DAYS={','.join(days)} AT={at}\"\n",
     "    args = f\"DRILL={name} TARGETS=<vm> DAYS={','.join(days)} AT={at}\"\n"),
    ("M7696", "the history not bounded toward the future: a slot to come stays in the store (DRL2d)", DW,
     "    history = {k: h for k, h in sorted(history.items()) if floor <= (_when(k) or floor - timedelta(1)) <= at}\n",
     "    history = {k: h for k, h in sorted(history.items()) if floor <= (_when(k) or floor - timedelta(1))}\n"),
    ("M7697", "a disagreement of step 4 silent on the common slot: the slot's result alone, the re-arming "
     "said on Friday only (DRL2d)", DW,
     "    if last is None:\n        return out(\"rearm_expected\", code, f\"{why}: re-arm expected\")\n",
     "    if last is not None:\n        return _result(src, v, last, now, out)\n"
     "    if last is None:\n        return out(\"rearm_expected\", code, f\"{why}: re-arm expected\")\n"),
    ("M7698", "the mark of a slot played erased by its last state: an already_played after the proof "
     "empties allowed (DRL2d)", DW,
     '        marked = h.get("marked") is True or _marked(h.get("state"), h.get("code"))\n',
     "        marked = False\n"),
    ("M7699", "the channel unread mentioned after a fixed delay, whatever the rhythm armed: every day "
     "unread six days unsaid (DRL2d)", DW,
     "    after = silent_after_s(schedule) if schedule is not None else SILENT_AFTER_S\n",
     "    after = SILENT_AFTER_S\n"),
    ("M7700", "the arming's own pulse of another rhythm said as an occurrence's: the arming that does "
     "not agree hidden (DRL2d)", DW,
     '    if pulse.get("last") is None:\n        return "arming_rhythm"',
     '    if False:\n        return "arming_rhythm"'),
]
TESTS = {
    "M6158": TS + "test_a_registry_line_whose_slot_holds_no_time_plays_nothing",
    "M6159": TS + "test_the_slots_window_is_checked_again_once_the_lock_is_held",
    "M6160": TS + "test_an_occurrence_never_registers_out_of_its_slots_window_whatever_the_clock",
    "M6384": TS + "test_an_empty_day_between_the_commas_is_refused_said",
    "M6385": T + "test_the_commands_to_copy_paste_in_zsh_as_they_are",
    "M7696": T + "test_the_states_kept_are_never_to_come",
    "M7697": T + "test_a_disagreement_is_said_on_the_common_slot_its_played_result_kept",
    "M7698": T + "test_already_played_after_the_proof_never_erases_allowed",
    "M7699": T + "test_the_channel_unread_mentions_after_the_silence_of_the_rhythm_armed",
    "M7700": T + "test_the_permit_and_the_pulse_of_two_rhythms_rearm_expected_said",
}
