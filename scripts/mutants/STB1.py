"""STB1 (#1962): `make imladris-status` says the model's budget as the watch holds it (eregion_console/budget_status.py)
— each reading broken once: the bound, the reserve, the breaker, the provider's words, a count that does not read, a
spent that does not read."""
BS = "eregion_console/budget_status.py"
_T = "tests/unit/test_status_budget.py::"

MUTANTS = [
    ("M6089", "a count of a day to come read as « no call counted yet today », the count lost said fine (STB1)", BS,
     "    if day and _iso_day(day) and day < today:\n", "    if day and _iso_day(day):\n"),
    ("M6090", "a budget at its bound said near it, not spent: ✗ only past the bound (STB1)", BS,
     "    if x.get(\"tripped\") or (limit is not None and spent >= limit):\n",
     "    if x.get(\"tripped\") or (limit is not None and spent > limit):\n"),
    ("M6091", "an envelope's breaker tripped left unsaid: the status says it closed (STB1)", BS,
     "               for s in (_tripped(n, budget.get(n) or {}), _shares(n, budget.get(n) or {})) if s]\n",
     "               for s in (_shares(n, budget.get(n) or {}),) if s]\n"),
    ("M6092", "the provider's limit said in the card's own words: the provider's text on the operator's terminal "
     "(STB1)", BS,
     "    said = (f\"HTTP {m.group(1)}, {m.group(2)}\" if m.group(1) else m.group(2)) if m else \"its kind unreadable\"\n",
     "    said = _clean(last.get(\"reason\") or \"\", 400)\n"),
    ("M6093", "the graves' reserve said whole whatever is spent: a reserve touched, or spent, unsaid (STB1)", BS,
     "    left = min(reserve, max(0.0, limit - spent))\n", "    left = reserve\n"),
    ("M6094", "a count that does not read says the breaker closed (STB1)", BS,
     "    if not breaker and not ok:\n", "    if False:\n"),
    ("M6188", "a spent unreadable read as none: « no spend yet today » beside a count the ledger reads as lost (STB1)",
     BS, "        if all(s == 0 for s in spents):\n", "        if not any(spents):\n"),
    ("M6189", "a spent unreadable says the breaker closed: the ledger reads that count as lost (STB1)", BS,
     "    elif not breaker and None in spents:\n", "    elif False:\n"),
]
TESTS = {
    "M6089": _T + "test_a_count_of_a_day_before_is_no_call_counted_yet_today",
    "M6090": _T + "test_the_bound_reached_is_red_near_it_orange",
    "M6091": _T + "test_the_breaker_open_since_when_and_its_scope",
    "M6092": _T + "test_the_provider_s_limit_its_status_and_kind_never_its_words",
    "M6093": _T + "test_the_reserve_touched_then_spent",
    "M6094": _T + "test_unreadable_or_of_another_form_is_said_the_rest_goes_on",
    "M6188": _T + "test_a_spent_unreadable_is_neither_no_spend_nor_the_breaker_closed",
    "M6189": _T + "test_a_spent_unreadable_is_neither_no_spend_nor_the_breaker_closed",
}
