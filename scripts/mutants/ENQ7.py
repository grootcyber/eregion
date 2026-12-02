"""ENQ7 (#1528): the enquiry and the memory switched on in service for the 1.0 — what the gate and the breaker do in
`loop` (glorfindel/decision_queue.py). No guard is added: the constat of the sheet (a real ordinary of `loop` never
reaching the model at the defaults) is false, and these mutants take back each guard the tests freeze. A real
ordinary's reserve no longer cut to its class's room: at the defaults, a card and never a decision (M9244); a real
grave's reserve cut to the ceiling, not to the graves' room: it waits behind a real ordinary (M9245); a decision's
share without its enquiry's turns: an exercise of `loop` let through at the defaults, the breaker judging 3 calls
(M9246); the ceiling's raise split with the graves' room: at 12, an exercise of `loop` still out (M9247); the
exercises' part read from the graves' room, not from the real's part: the lever (20 and 12) never lets an exercise
through (M9248); the breaker judging the gate's reserve, cut to the room, not the decision's whole share: a VM's
budget passed (M9249).
M9244–M9249, measured by tests/unit/test_enquiry_service.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
DQ = "glorfindel/decision_queue.py"

_T = "tests/unit/test_enquiry_service.py::"

MUTANTS = [
    ("M9244", "a real ordinary of `loop` reserves its 8 calls, never cut to the low class's room (6): at the "
     "defaults, a card and never a decision (ENQ7)", DQ,
     "            return max(1, min((decision_draws() or 1) + turns, room))\n",
     "            return max(1, (decision_draws() or 1) + turns)\n"),
    ("M9245", "a real grave's reserve cut to the ceiling, not to the graves' room: in `loop`, it waits behind a "
     "real ordinary in flight (ENQ7)", DQ,
     "        room = self.low_per_min if cls == LOW else self.per_min - self.low_per_min\n",
     "        room = self.low_per_min if cls == LOW else self.per_min\n"),
    ("M9246", "a decision's share without its enquiry's turns: an exercise of `loop` let through at the defaults, "
     "the breaker judging 3 calls (ENQ7)", DQ,
     "        return max(1, decision_draws() or 1) + enquiry_turns(data)      # ENQ5b: and its enquiry's turns\n",
     "        return max(1, decision_draws() or 1)\n"),
    ("M9247", "the ceiling's raise split with the graves' room: at 12, an exercise of `loop` still out (ENQ7)", DQ,
     "        self.low_per_min = (LOW_CALLS_PER_MIN + max(0, self.per_min - MODEL_CALLS_PER_MIN)\n",
     "        self.low_per_min = (LOW_CALLS_PER_MIN + max(0, self.per_min - MODEL_CALLS_PER_MIN) // 2\n"),
    ("M9248", "the exercises' part read from the graves' room, not the real's part: the lever (20 and 12) never "
     "lets an exercise of `loop` through (ENQ7)", DQ,
     "        part = self.per_min - self.real_per_min\n        share = self.share(data)\n",
     "        part = self.per_min - self.low_per_min\n        share = self.share(data)\n"),
    ("M9249", "the breaker judges the gate's reserve, cut to the room, not the decision's whole share: in `loop`, "
     "a VM's budget passed (ENQ7)", DQ,
     "        verdict = budget.judge(data, DecisionGate.share(data)) if budget is not None and calls_model(data) "
     "else None\n",
     "        verdict = budget.judge(data, gate.reserve(data, call_class(data))) if budget is not None and "
     "calls_model(data) else None\n"),
]

TESTS = {
    "M9244": f"{_T}test_in_loop_at_the_defaults_a_real_ordinary_reaches_the_model_its_reserve_cut_to_the_low_room",
    "M9245": f"{_T}test_in_loop_a_real_grave_keeps_the_graves_room_beside_the_real_ordinaries",
    "M9246": f"{_T}test_in_loop_at_the_defaults_an_exercise_never_reaches_the_model_and_says_the_ceiling_to_set",
    "M9247": f"{_T}test_the_ceiling_of_the_service_lets_an_exercise_through_and_the_graves_keep_their_room",
    "M9248": f"{_T}test_the_lever_keeps_a_real_ordinary_beside_an_exercise",
    "M9249": f"{_T}test_the_breaker_judges_a_decision_of_loop_on_its_whole_share_never_the_gate_s_reserve",
}
