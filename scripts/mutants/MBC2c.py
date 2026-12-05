"""MBC2c (#1657; the cross-review XR-MBC2): the model budget holds the day counted full, the day unreadable and the
bound of zero. Each mutant takes a piece back: the day counted full no longer holds an ordinary once the reserve
falls (M9951), nor a call beyond its share (M9952); a count without its day (M9953) or of a day to come (M9954) read
as a day of before, from zero; the leeway of 1e-9 $ again, through a bucket of zero or full (M9955), or a leeway
above half what is asked (M9956); the card of a call refused beyond its share without its figures (M9957); the
provider's body in the alert (M9958) and on the card (M9959); the card of the provider's limit with the budget's
steps (M9960); an enquiry's turn refused without its figures and its card's words (M9961), or read back without them
by `decide` (M9962); a refusal of the day counted full whose figures say the limit read now, above the counted, for
its bound (M9969, the review r1). M9951–M9962 and M9969, measured by tests/unit/test_model_budget_full_day.py and
tests/unit/test_enquiry_production.py."""
MB = "glorfindel/model_budget.py"
AG = "glorfindel/agent.py"
DQ = "glorfindel/decision_queue.py"
PR = "glorfindel/enquiry/production.py"
_F = "tests/unit/test_model_budget_full_day.py::"
_E = "tests/unit/test_enquiry_production.py::"

MUTANTS = [
    ("M9951", "the day counted full no longer holds an ordinary once the reserve read falls (MBC2c, P2)", MB,
     '        if not self._state.get("filled"):', "        if True:"),
    ("M9952", "a call beyond its share made though the day is counted full (MBC2c, P2)", MB,
     "                    hit = self._full(decision.keys, 1)", "                    hit = None"),
    ("M9953", "a count without its day read as a day of before: today's from zero, in silence (MBC2c, P1)", MB,
     "            if _iso_day(day) and day < today:", "            if day is None or _iso_day(day) and day < today:"),
    ("M9954", "a count of a day to come read as a day of before: today's from zero, in silence (MBC2c, P1)", MB,
     "            if _iso_day(day) and day < today:", "            if _iso_day(day):"),
    ("M9955", "the leeway of 1e-9 $ again: a price of 1e-10 $ passes a bucket of zero, or full (MBC2c, P4)", MB,
     "    if limit <= 0:\n        return False\n    need = held + asked\n"
     "    return need <= limit + min(_ROUNDING * max(1.0, limit, need), asked / 2)",
     "    need = held + asked\n    return need <= limit + 1e-9"),
    ("M9956", "the leeway above half what is asked: a tiny price passes a bucket full (MBC2c, P4)", MB,
     "    return need <= limit + min(_ROUNDING * max(1.0, limit, need), asked / 2)",
     "    return need <= limit + _ROUNDING * max(1.0, limit, need)"),
    ("M9957", "the card of a call refused beyond its share without what it asked (MBC2c, P7)", MB,
     '    if ordinary and getattr(exc, "said", ""):', "    if False:"),
    ("M9958", "the provider's body in the alert of its limit again (MBC2c, P8)", MB,
     'return [("provider", f"{provider_said(exc)} reached, a cool-down of {int(cool)} s")]',
     'return [("provider", f"the model provider\'s limit reached ({str(exc)[:200]})")]'),
    ("M9959", "the provider's body on the card of an ordinary held by the code again (MBC2c, P8)", MB,
     '    card_lead = _lead(provider_said(exc) if limited else (getattr(exc, "card", "") or said))',
     "    card_lead = lead"),
    ("M9960", "the card of the provider's limit with the budget's steps: midnight, the variables (MBC2c, P5/P10)", DQ,
     "else _PROVIDER_STEPS\n                             if kind == \"provider_limit\" else _MISSED_STEPS",
     "else _BUDGET_STEPS\n                             if kind == \"provider_limit\" else _MISSED_STEPS"),
    ("M9961", "an enquiry's turn refused keeps its first line alone: no figures, the provider's words (MBC2c, P7)", PR,
     "                appels.refus = model_budget.kept(exc)", "                appels.refus = {}"),
    ("M9962", "decide reads an enquiry's refusal back without its figures nor its card's words (MBC2c, P7)", AG,
     'model_budget.Refused.of(refused, (state.get("enquete") or {}).get("refus"))', "model_budget.Refused(refused)"),
    ("M9969", "a refusal of the day counted full says the limit read now for its bound, above the counted (MBC2c r1)", MB,
     "        limit = spent if full else self._limit(key)", "        limit = self._limit(key)"),
]
TESTS = {
    "M9951": f"{_F}test_the_day_counted_full_refuses_an_ordinary_whatever_the_reserve_read_later",
    "M9952": f"{_F}test_a_call_beyond_its_share_is_refused_once_the_day_is_counted_full",
    "M9953": f"{_F}test_a_count_of_a_day_absent_unreadable_or_to_come_is_a_count_lost",
    "M9954": f"{_F}test_a_count_of_a_day_absent_unreadable_or_to_come_is_a_count_lost",
    "M9955": f"{_F}test_a_bound_of_zero_refuses_any_call_however_small",
    "M9956": f"{_F}test_a_bound_of_zero_refuses_any_call_however_small",
    "M9957": f"{_F}test_the_card_of_a_call_refused_beyond_its_share_says_what_it_asked",
    "M9958": f"{_F}test_the_alert_of_the_provider_s_limit_never_copies_its_body",
    "M9959": f"{_F}test_the_card_of_an_ordinary_held_by_the_provider_never_copies_its_body",
    "M9960": f"{_F}test_the_card_of_the_provider_s_limit_says_a_cool_down_and_the_provider_s_limits",
    "M9961": f"{_E}test_a_turn_refused_keeps_its_figures_and_its_card_s_words_for_decide",
    "M9962": f"{_E}test_a_turn_refused_keeps_its_figures_and_its_card_s_words_for_decide",
    "M9969": f"{_F}test_a_call_beyond_its_share_is_refused_once_the_day_is_counted_full",
}
