"""GRD1 (#1364; Jonathan 30/11, on Imladris, then on mockups, one question at a time): the section GUARDRAILS — the
breakers of the actions, the model's budget of the day (the watch's own count and bounds: `limits`, written by the
watch, read only by the console), RELAXED BY YOU (the exceptions accepted, the exclusions) — its own list in the
sky, beside To judge and the feed, in the table's column, and a phone's fourth tab; the bands of the breaker and of
the gate gone from the top of the sky. M8713–M8727; the review of Driver, M8741–M8744. Measured by tests/unit/test_model_budget.py,
tests/unit/test_console_guardrails.py, tests/unit/test_console_sky_lists.py, tests/unit/test_console_phone.py and
tests/unit/test_console_judge_batch.py."""
BUDGET = "glorfindel/model_budget.py"
STATE = "eregion_console/config_state.py"
GR = "eregion_console/static/guardrails.js"
GJS = "eregion_console/static/glorfindel.js"
SKY = "eregion_console/static/infra_sky.js"
_G = "tests/unit/test_console_guardrails.py::"
_P = "tests/unit/test_console_phone.py::"

MUTANTS = [
    ("M8713", "the watch writes its count without its bounds: the console's gauge has none to show (GRD1)", BUDGET,
     '            actions._atomic_write_text(self.path, json.dumps({**self._state, "limits": limits}, sort_keys=True))\n',
     '            actions._atomic_write_text(self.path, json.dumps(self._state, sort_keys=True))\n'),
    ("M8714", "a guardrail without what it does: the user has no idea (GRD1)", GR,
     "${more || ''}<div class=\"gr-x\">${_attr(what)}</div>`;", "${more || ''}`;"),   # GRD3: the body of both forms, re-anchored
    ("M8715", "the section's head always says all armed (GRD1)", GR,
     ".filter(Boolean).join(' · ') || 'all armed';", "&& 'all armed';"),
    ("M8716", "a breaker at 4 of 5 still green: the next one is the last to go alone (GRD1)", GR,
     "cls = k >= _GR_WARM ? 'warm' : 'ok';", "cls = 'ok';"),
    ("M8717", "a breaker tripped said without what it holds (GRD1)", GR,
     "re-arms at ${_attr(_grHm(b.rearm_at))}`, more, said) };", "re-arms at ${_attr(_grHm(b.rearm_at))}`, '', said) };"),
    ("M8718", "the budget's count not read said armed (GRD1)", GR,
     "_grLine('unk', title, 'UNKNOWN', `its count not read", "_grLine('ok', title, 'ARMED', `its count not read"),
    ("M8719", "a bound the watch did not write guessed by the page: the gauge lies (GRD1)", GR,
     "limit = x.limit == null ? null : Number(x.limit);", "limit = x.limit == null ? 5 : Number(x.limit);"),
    ("M8720", "the exceptions accepted out of the section: what was relaxed unsaid (GRD1)", GR,
     "const ex = _grExceptions(st.gate), xl", "const ex = { n: 0, html: '' }, xl"),
    ("M8721", "the head that does not count what was relaxed (GRD1)", GR,
     "word: words + (relaxed ? ` · ${Number(relaxed)} relaxed` : '') +", "word: words +"),
    ("M8722", "the console's own bound when the watch wrote none (GRD1)", STATE,
     '"limit": _usd(limits.get(key)),', '"limit": _usd(limits.get(key, 5.0)),'),
    ("M8723", "a count of another day read as today's: a spent budget said armed (GRD1)", STATE,
     '    if raw.get("day") != today:\n', '    if False:\n'),
    ("M8724", "a phone without the tab Guardrails (GRD1)", GJS,
     "const _MOBILE_TABS = ['judge', 'infra', 'feed', 'guard'];", "const _MOBILE_TABS = ['judge', 'infra', 'feed'];"),
    ("M8725", "a phone's tab Guardrails without its red badge when a guardrail trips (GRD1)", GJS,
     "tripped.hidden = !_guardBad;", "tripped.hidden = true;"),
    ("M8726", "GUARDRAILS at the top right on a wide window, over To judge (GRD1)", SKY,
     "      out.guard = { right: EDGE, bottom: 14, width: gd.w, maxH: gd.maxH };\n",
     "      out.guard = { right: EDGE, top: EDGE, width: gd.w, maxH: gd.maxH };\n"),
    ("M8727", "the section never drawn with the state (GRD1)", GJS,
     "    renderGuardrails();                           // GRD1: what bounds Glorfindel, what was relaxed\n", ""),
    ("M8741", "the ordinaries' bucket spent read as armed: the commonest trip of the real unsaid (GRD1)", STATE,
     '(("real", "all"), ("real/noncritical", "noncritical"), ("real/rest", "ordinaries"))',
     '(("real", "all"), ("real/noncritical", "noncritical"))'),
    ("M8742", "a count lost, counted full, read as armed (GRD1)", STATE,
     "at = min([tripped[k] for k, _ in hit] + ([filled] if filled else []), default=None)",
     "at = min([tripped[k] for k, _ in hit], default=None)"),
    ("M8743", "a breaker tripped without its way to the cards it held (GRD1)", GR,
     "<button type=\"button\" class=\"action\" ${_on('click', 'showHeld', name)}>", "<button type=\"button\" class=\"action\">"),
    ("M8744", "a relaxation not read, the head still all armed (GRD1)", GR,
     " + (unread ? ' · relaxed unknown' : '')", ""),
]
TESTS = {
    "M8713": "tests/unit/test_model_budget.py::test_the_count_is_written_with_the_bounds_the_watch_reads",
    "M8714": f"{_G}test_all_armed_in_green_each_saying_what_it_does",
    "M8715": f"{_G}test_tripped_in_red_since_when_until_when_what_is_held",
    "M8716": f"{_G}test_near_its_limit_in_orange",
    "M8717": f"{_G}test_tripped_in_red_since_when_until_when_what_is_held",
    "M8718": f"{_G}test_a_budget_not_read_is_unknown_never_armed",
    "M8719": f"{_G}test_a_bound_the_watch_did_not_write_is_unknown_never_this_pages_own",
    "M8720": f"{_G}test_relaxed_by_you_the_exceptions_and_the_exclusions_in_yellow",
    "M8721": f"{_G}test_relaxed_by_you_the_exceptions_and_the_exclusions_in_yellow",
    "M8722": f"{_G}test_the_console_reads_the_watchs_count_and_bounds_read_only",
    "M8723": f"{_G}test_the_console_reads_the_watchs_count_and_bounds_read_only",
    "M8724": f"{_P}test_the_default_tab_then_the_operators_pick",
    "M8725": f"{_P}test_the_default_tab_then_the_operators_pick",
    "M8726": "tests/unit/test_console_sky_lists.py::test_a_wide_window_the_feed_at_the_top_left_to_judge_at_the_top_right_the_legend_at_the_bottom_left",
    "M8727": "tests/unit/test_console_judge_batch.py::test_the_vms_window_is_written_only_while_it_is_the_one_open",
    "M8741": f"{_G}test_the_console_reads_each_trip_of_an_envelope",
    "M8742": f"{_G}test_the_console_reads_each_trip_of_an_envelope",
    "M8743": f"{_G}test_a_breaker_tripped_leads_to_the_cards_it_held",
    "M8744": f"{_G}test_a_relaxation_not_read_said_in_the_head_and_the_badge",
}
