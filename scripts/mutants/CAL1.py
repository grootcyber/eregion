"""CAL1 (#1323; Jonathan, 23/11 and 29/11): the confidence threshold learned per action, from the verdicts and
the bench — never from the confidence itself; raising applies alone, lowering waits for a human on a card.
Each mutant takes a piece back: the decision's confidence the first draw's, not its draws' median (M8503); the
bench weighed as a human verdict (M8504); a band filled on any count, past the rule of three (M8505); the
release held to 5 % in place of 2 % (M8506); a lowering applied alone, no human's accept (M8507); a raise that
waits for a card (M8508); the floor ignored, a lowering under 0.6 (M8509); a grave technique reading a lowered
threshold (M8510); an unreadable table that loses the decision (M8511); the release on one draw (M8512);
`revoke_temp_access` back among the disruptive actions (M8513); an exercise judged by hand counted as the
bench (M8514). After the review: a release (M8561) or a compromise (M8562) reading a lowered threshold; the
bench diluting the human errors (M8563); one unreadable card taking the table down (M8564); the median counting the
draws of another action (M8565); an acceptance read on a pending card (M8566) or another lowering's (M8567); a
snapshot the ceiling brought back teaching the snapshot (M8568). M8503–M8514, M8561–M8568, measured by
tests/unit/test_learned_threshold.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
LT = "glorfindel/learned_threshold.py"
AGENT = "glorfindel/agent.py"
_T = "tests/unit/test_learned_threshold.py::"

MUTANTS = [
    ("M8503", "the decision's confidence is the first draw's, not its draws' median (CAL1)", LT,
     "    return statistics.median(values)\n",
     "    return values[0]\n"),
    ("M8504", "the bench weighs as a human verdict: it no longer weighs more (CAL1)", LT,
     '        return ("right", BENCH_WEIGHT) if apprentissage.banc_confirme(card) else None\n',
     '        return ("right", VERDICT_WEIGHT) if apprentissage.banc_confirme(card) else None\n'),
    ("M8505", "a band is filled on any count: a few verdicts lower the threshold (CAL1)", LT,
     '    filled = r["weight"] >= need - _EPS\n',
     '    filled = r["weight"] > 0\n'),
    ("M8506", "the release is held to 5 % of errors, not 2 % (CAL1)", LT,
     'TARGETS = {"isolate_vm": 0.05, "block_suspicious_ip": 0.05, "snapshot": 0.20, "release_isolation": 0.02}\n',
     'TARGETS = {"isolate_vm": 0.05, "block_suspicious_ip": 0.05, "snapshot": 0.20, "release_isolation": 0.05}\n'),
    ("M8507", "a lowering the table holds applies alone, no human's accept (CAL1)", LT,
     "    if to is not None and lower is not None and lower <= to + _EPS and not grave:\n"
     "        return to, LOWERED, said\n",
     "    if lower is not None and not grave:\n"
     "        return lower, LOWERED, said\n"),
    ("M8508", "a raise waits like a lowering: the threshold stays at the base (CAL1)", LT,
     "    if raised > base:\n        return raised, RAISED, said\n",
     ""),
    ("M8509", "the floor ignored: a lowering under 0.6, down to any band that holds (CAL1)", LT,
     '    for bottom in sorted({r["bottom"] for r in rows if FLOOR - _EPS <= r["bottom"] < base - _EPS}):\n',
     '    for bottom in sorted({r["bottom"] for r in rows if r["bottom"] < base - _EPS}):\n'),
    ("M8510", "a grave technique reads the lowered threshold a human accepted (CAL1)", LT,
     "    if to is not None and lower is not None and lower <= to + _EPS and not grave:\n",
     "    if to is not None and lower is not None and lower <= to + _EPS:\n"),
    ("M8511", "an unreadable table loses the decision: its error out of decide (CAL1)", LT,
     "    except Exception as exc:                  # never a decision lost to its table: the base, said\n",
     "    except KeyError as exc:                   # never a decision lost to its table: the base, said\n"),
    ("M8512", "the release goes alone on one draw (CAL1)", AGENT,
     '_DRAWN_ACTIONS = _DISRUPTIVE_AUTONOMOUS | {"release_isolation"}     # CAL1: the release pays its draws too\n',
     "_DRAWN_ACTIONS = _DISRUPTIVE_AUTONOMOUS\n"),
    ("M8513", "revoke_temp_access, removed on 06/10, still a disruptive action (CAL1)", AGENT,
     '_DISRUPTIVE_AUTONOMOUS = {"isolate_vm", "block_suspicious_ip"}\n',
     '_DISRUPTIVE_AUTONOMOUS = {"isolate_vm", "block_suspicious_ip", "revoke_temp_access"}\n'),
    ("M8514", "an exercise judged by hand teaches the table as the bench (CAL1)", LT,
     '        return ("right", BENCH_WEIGHT) if apprentissage.banc_confirme(card) else None\n',
     '        return ("right", BENCH_WEIGHT) if card.get("verdict") == "right" else None\n'),
    # Round 2 (the review of 6bd6626a): M8561–M8568.
    ("M8561", "a release reads a lowered threshold: its recovery_complete names no technique (CAL1, review)", LT,
     'ALWAYS_GRAVE = frozenset({"release_isolation"})\n',
     "ALWAYS_GRAVE = frozenset()\n"),
    ("M8562", "a compromise (COR1) reads a lowered threshold: only a grave technique keeps the base (CAL1, review)", LT,
     "    grave = decision_queue.gravity(signal) != decision_queue.LOW or action in ALWAYS_GRAVE\n",
     "    grave = decision_queue.grave_technique(signal) or action in ALWAYS_GRAVE\n"),
    ("M8563", "the bench's rights dilute the human errors: a hundred exercises hide four false alarms (CAL1, review)",
     LT,
     '    fails = r["errors"] >= target * max(r["human_weight"], need) - _EPS and r["errors"] > 0   # the bench never dilutes\n',
     '    fails = r["errors"] >= target * max(r["weight"], need) - _EPS and r["errors"] > 0\n'),
    ("M8564", "one card that cannot be read takes the whole table down, and every raise with it (CAL1, review)", LT,
     "        except Exception:                      # a field of another type: skipped, counted, said\n",
     "        except KeyError:\n"),
    ("M8565", "the median counts the draws that proposed another action (CAL1, review)", LT,
     '              and (action is None or x.get("action") == action)\n',
     ""),
    ("M8566", "an acceptance written by hand on a card still pending is read (CAL1, review)", LT,
     '        if c.get("status") != "resolved":      # an acceptance written on a card still pending: not `accept`\'s\n'
     "            continue\n",
     ""),
    ("M8567", "an acceptance read on a card of another lowering, its key never checked (CAL1, review)", LT,
     '        if c.get("signal_id") != key(action, float(frm), float(to)):      # another lowering\'s card\n'
     "            continue\n",
     ""),
    ("M8568", "a snapshot the rule's ceiling brought back teaches the snapshot at the isolation's confidence (CAL1, "
     "review)", LT,
     '    if isinstance(card.get("ceiling"), dict) and card["ceiling"].get("lowered"):\n'
     "        return None                            # the rule's ceiling brought it back: the confidence is the isolation's\n",
     ""),
]
TESTS = {
    "M8503": f"{_T}test_the_confidence_of_a_decision_is_the_median_of_its_draws",
    "M8504": f"{_T}test_the_table_reads_the_verdicts_and_the_bench_the_bench_weighing_more",
    "M8505": f"{_T}test_a_band_lowers_only_on_its_minimal_count",
    "M8506": f"{_T}test_each_action_holds_its_own_target",
    "M8507": f"{_T}test_lowering_is_proposed_on_a_card_and_applies_only_once_accepted",
    "M8508": f"{_T}test_raising_applies_alone_and_is_said",
    "M8509": f"{_T}test_the_threshold_never_goes_under_the_floor",
    "M8510": f"{_T}test_a_grave_technique_never_reads_a_lowered_threshold",
    "M8511": f"{_T}test_an_unreadable_table_keeps_the_base_and_says_it",
    "M8512": f"{_T}test_the_release_pays_its_draws",
    "M8513": f"{_T}test_revoke_temp_access_is_no_longer_a_disruptive_action",
    "M8514": f"{_T}test_an_exercise_not_confirmed_teaches_nothing_nor_a_card_the_code_proposed",
    "M8561": f"{_T}test_a_release_and_a_compromise_never_read_a_lowered_threshold",
    "M8562": f"{_T}test_a_release_and_a_compromise_never_read_a_lowered_threshold",
    "M8563": f"{_T}test_the_bench_never_dilutes_the_errors_seen_on_real_traffic",
    "M8564": f"{_T}test_a_card_that_cannot_be_read_is_skipped_never_the_table",
    "M8565": f"{_T}test_the_median_is_the_one_of_the_draws_of_its_action",
    "M8566": f"{_T}test_an_acceptance_is_read_only_on_its_card_resolved_and_keyed",
    "M8567": f"{_T}test_an_acceptance_is_read_only_on_its_card_resolved_and_keyed",
    "M8568": f"{_T}test_a_snapshot_the_ceiling_brought_back_never_teaches_the_snapshot",
}
