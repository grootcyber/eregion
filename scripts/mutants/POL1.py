"""POL1 (#1415): the table of Glorfindel's guards, read in one place (glorfindel/guards.py) — a datum
missing holds the decision or refuses the gesture, never lets it pass; each path runs the guards of the
table in its order; a guard taken out of the table, or moved, fails a test. M9639–M9654, measured by
tests/unit/test_guards.py. The guards the other lots already mutate in the table (M154, M205, M1201,
M4531, M5965–M5967, M6452, M6548, M6833, M6834, M7475, M7476, M8334, M9589, M9590) keep theirs.

Each guard taken out (M9644–M9654) is measured by a test of its behaviour as well as by the order written once
(`ORDER`): a copy of the order made with the table would not save it. M9691–M9693 (r1): the card of a decision
held for a datum missing (`cycle_failed`, never one click), the probation's card kept, a decision that is not a
mapping raised."""
GUARDS = "glorfindel/guards.py"
_T = "tests/unit/test_guards.py"
_ORD = f"{_T}::test_each_path_runs_the_guards_of_the_table_in_its_order"

MUTANTS = [
    ("M9639", 'a datum missing lets the guard run on what is there: no hold, the guard called (POL1)', GUARDS,
     '        if absent := missing(g, cycle):\n',
     '        if (absent := missing(g, cycle)) and False:\n'),
    ("M9640", 'a datum missing holds without escalating: the action goes alone, its reason said (POL1)', GUARDS,
     '    d["escalate"] = True\n',
     ''),
    ("M9641", "a gesture's datum missing passes over its guard: the next one judges, or nothing refuses (POL1)", GUARDS,
     '            return f"{\', \'.join(absent)} missing for the guard « {g.name} »: refused."\n',
     '            continue\n'),
    ("M9642", 'an empty or unreadable mode counts as a mode: the guard reads it, nothing held for it (POL1)', GUARDS,
     '    "mode": lambda v: isinstance(v, str) and bool(v),\n',
     '    "mode": lambda v: True,\n'),
    ("M9643", "every path runs every guard of the table: the draw, the probation, the code's path, the gesture read what is not theirs (POL1)", GUARDS,
     '    return tuple(g for g in TABLE if path in g.paths)\n',
     '    return TABLE\n'),
    ("M9644", 'the executable guard out of the table: an action Glorfindel cannot run goes alone (POL1)', GUARDS,
     '    Guard("executable", f"{A}:_apply_executable_guard", ("decision",),\n          "an autonomous action Glorfindel cannot run", _p(MODEL, DRAW, PROBATION), "not_implemented"),\n',
     ''),
    ("M9645", "the signal's guardrail out of the table: a signal with no indicator isolates alone (POL1)", GUARDS,
     '    Guard("signal_guardrail", f"{A}:_apply_signal_guardrail", ("decision", "signal"),\n          "a disruptive action on a signal with no threat indicator", _p(MODEL, PROBATION), "signal_guardrail"),\n',
     ''),
    ("M9646", "the release by hand out of the code's path: the code's release no longer waits for a human (POL1)", GUARDS,
     '    Guard("release_by_hand", "glorfindel.model_budget:_release_by_hand", ("decision", "release", "lead"),\n          "the release on the code\'s path: always a human\'s (PRT2)", _p(BUDGET)),\n',
     ''),
    ("M9647", "the ordinary detection's hold out of the code's path: no card for it (POL1)", GUARDS,
     '    Guard("ordinary", "glorfindel.model_budget:_ordinary_hold", ("decision", "ordinary", "lead"),\n          "an ordinary detection on the code\'s path: no action, a card (PRT2)", _p(BUDGET), "model_budget"),\n',
     ''),
    ("M9648", "the code's snapshot without its proof no longer capped (POL1)", GUARDS,
     '    Guard("corroboration_snapshot", "glorfindel.model_budget:_cap_snapshot", ("decision", "signal", "corroboration", "lead"),\n          "the code\'s snapshot on a line without its proof, past one a VM and an hour (SEC-A3b, Q2)", _p(BUDGET), "corroboration"),\n',
     ''),
    ("M9649", "the enquiry's gaps no longer said on the card (POL1)", GUARDS,
     '    Guard("enquiry_gaps", "glorfindel.enquiry.interrupteur:dire_trous", ("decision", "enquete"),\n          "nothing: says the enquiry\'s gaps on the card, each with its state (ENQ5b)", _p(MODEL)),\n',
     ''),
    ("M9650", "the draws before the mode: a VM in human_only pays the draws, their disagreement over the mode's hold (POL1)", GUARDS,
     ('    Guard("agreement", f"{A}:_draw_and_agree", ("decision", "litellm", "call", "threshold", "responses"),\n          "a disruptive action or a release about to run alone that every draw does not choose (D-1)", _p(MODEL), "agreement", out="draws"),\n',
      '    Guard("mode", f"{A}:_apply_autonomy_mode", ("decision", "mode", "gate"),\n'),
     ('',
      '    Guard("agreement", f"{A}:_draw_and_agree", ("decision", "litellm", "call", "threshold", "responses"),\n          "a disruptive action or a release about to run alone that every draw does not choose (D-1)", _p(MODEL), "agreement", out="draws"),\n    Guard("mode", f"{A}:_apply_autonomy_mode", ("decision", "mode", "gate"),\n')),
    ("M9651", "the approval closed judged after the card's age: a young card says its age, not the closed door (POL1)", GUARDS,
     ('    Guard("approval_closed", f"{D}:_closed", (),\n          "every card, when GLORFINDEL_APPROVAL_MAX_AGE_H ≤ 0", _p(APPROVAL)),\n',
      '          "a card older than GLORFINDEL_APPROVAL_MAX_AGE_H", _p(APPROVAL)),\n'),
     ('',
      '          "a card older than GLORFINDEL_APPROVAL_MAX_AGE_H", _p(APPROVAL)),\n    Guard("approval_closed", f"{D}:_closed", (),\n          "every card, when GLORFINDEL_APPROVAL_MAX_AGE_H ≤ 0", _p(APPROVAL)),\n')),
    ("M9652", 'a restore after the card no longer refuses the approval in one click (POL1)', GUARDS,
     '    Guard("approval_restore", f"{D}:_restored_after", ("card", "vm", "dated"),\n          "a card a restore of its VM came after, or whose restore cannot be read", _p(APPROVAL)),\n',
     ''),
    ("M9653", 'a snapshot with no vault no longer refused at the replay of the gesture (POL1)', GUARDS,
     '    Guard("gesture_vault", "glorfindel.queue_watch:_vault", ("req", "ctx"),\n          "a snapshot with no backup vault", _p(GESTURE)),\n',
     ''),
    ("M9654", 'a promotion of a block not on the VM no longer refused at the replay (POL1)', GUARDS,
     '    Guard("gesture_promotion", "glorfindel.queue_watch:_promotion", ("req", "ctx"),\n          "a promotion of a block not on the VM, or already on the subnet", _p(GESTURE)),\n',
     ''),
    ("M9691", "a decision held for a datum missing makes a card low_confidence: one click runs what no guard judged (POL1, r1)",
     "glorfindel/agent.py",
     '    guards.MISSING: "cycle_failed",\n',
     ''),
    ("M9692", "the mode missing in probation: a VM marked probation_card loses its card, its reisolation no longer one click (POL1, r1)",
     "glorfindel/probation_decision.py",
     '    elif (not d["escalate"] or d.get("held_by") == MISSING) and d["action"] == "isolate_vm" and card_only(asset):\n',
     '    elif not d["escalate"] and d["action"] == "isolate_vm" and card_only(asset):\n'),
    ("M9693", "a decision that is not a mapping no longer raised before the guards: an error of its own, not said (POL1, r1)", GUARDS,
     '    if not isinstance(d, dict):                 # nothing to hold: raised, never a guard run on it\n',
     '    if False:\n'),
]
TESTS = {
    "M9639": f"{_T}::test_a_datum_a_decision_s_guard_reads_missing_holds_the_decision",
    "M9640": f"{_T}::test_a_datum_a_decision_s_guard_reads_missing_holds_the_decision {_T}::test_a_hold_already_there_keeps_its_card_and_says_the_datum_missing",
    "M9641": f"{_T}::test_a_datum_a_gesture_s_guard_reads_missing_refuses",
    "M9642": f"{_T}::test_a_datum_there_but_unusable_is_missing_all_the_same",
    "M9643": f"{_ORD} {_T}::test_the_paths_of_a_decision_and_of_a_gesture_never_mix",
    # r1 (constat 2): each guard taken out, its behaviour too — not only the order written once.
    "M9644": f"{_ORD} {_T}::test_an_action_announced_without_its_code_never_goes_alone",
    "M9645": f"{_ORD} {_T}::test_a_signal_without_an_indicator_holds_the_isolation",
    "M9646": f"{_ORD} tests/unit/test_model_budget.py::test_a_release_on_the_code_s_path_says_its_precondition "
             "tests/unit/test_model_budget.py::test_a_grave_on_a_human_only_vm_proposes_the_snapshot_and_a_release_stays_a_human_s",
    "M9647": f"{_ORD} tests/unit/test_model_budget.py::test_an_ordinary_on_the_code_s_path_does_nothing_a_card",
    "M9648": f"{_ORD} tests/unit/test_corroboration.py::test_the_snapshot_s_ceiling_plays_on_the_code_s_path_too",
    "M9649": f"{_ORD} tests/unit/test_enquiry_production.py::test_the_enquirys_gaps_hold_a_disruptive_action_each_said_with_its_state",
    "M9650": f"{_ORD} tests/unit/test_decision_stability.py::test_human_only_pays_for_no_other_draw",
    "M9651": f"{_ORD} tests/unit/test_dependency_failures.py::test_an_approval_age_limit_of_zero_or_less_refuses_every_card",
    "M9652": f"{_ORD} tests/unit/test_action_queue_watch.py::test_a_restore_after_the_card_refuses_its_approval "
             "tests/unit/test_action_queue_watch.py::test_a_restore_record_that_cannot_be_read_refuses_the_approval",
    "M9653": f"{_ORD} {_T}::test_a_snapshot_replayed_with_no_vault_is_refused",
    "M9654": f"{_ORD} tests/unit/test_action_queue_watch.py::test_a_promotion_of_a_block_already_on_the_subnet_is_refused",
    "M9691": f"{_T}::test_a_decision_held_for_a_missing_datum_is_a_card_no_click_runs",
    "M9692": f"{_T}::test_the_mode_missing_in_probation_keeps_the_probation_s_card",
    "M9693": f"{_T}::test_a_decision_that_is_not_a_mapping_raises_before_any_guard",
}
