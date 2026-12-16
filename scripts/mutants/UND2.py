"""UND2 (#2044; Jonathan 16/12, on a mockup, « Un doublon jugé seul »: Q1 A, the source and the decision of before
under the head; Q2 B, several addresses summed up in one line, the detail unfolded). Each mutant takes a piece back:
the two lines gone from under the head, the duplicate judged only by opening it (M2378); several addresses drawn as
the first only, the logins of the others never said (M2379); unfolded, the addresses in the store's order, the one
logged in after the quiet ones (M2380); a decision's time on another clock (1970) said « … before », a number never
true (M2381); a watch restarted during the card's life, its entries said as the card's whole, a total never true
(M2395). M2378–M2381 and M2395, measured by tests/unit/test_console_judge_undecided.py."""
JC_JS = "eregion_console/static/judge_card.js"
JU_JS = "eregion_console/static/judge_undecided.js"
_U = "tests/unit/test_console_judge_undecided.py::"

MUTANTS = [
    ("M2378", "the source and the decision of before gone from under the head (UND2)", JC_JS,
     "  const und = typeof _undLines === 'function' ? _undLines(c) : '';\n",
     "  const und = '';\n"),
    ("M2379", "several addresses drawn as the first only (UND2)", JU_JS,
     "  const said = rows.length === 1\n",
     "  const said = rows.length >= 1\n"),
    ("M2380", "unfolded, the addresses in the store's order, the graver not first (UND2)", JU_JS,
     "  const ranked = rows.map((r, i) => [r, i]).sort((a, b) => _undRank(a[0]) - _undRank(b[0]) || a[1] - b[1])",
     "  const ranked = rows.map((r, i) => [r, i]).sort((a, b) => a[1] - b[1])"),
    ("M2381", "a decision's time not placed said « … before » (UND2)", JU_JS,
     "  if (!last || !_UND_ZONED.test(last) || Number.isNaN(u.getTime()) || u < t || u - t > _UND_PLACED_MS) {\n",
     "  if (!last || !_UND_ZONED.test(last) || Number.isNaN(u.getTime())) {\n"),
    ("M2395", "a watch restarted during the card: its entries said as a total (UND2)", JU_JS,
     "  const since = _undText(c.rows_since);\n",
     "  const since = '';\n"),
]

TESTS = {
    "M2378": _U + "test_source_and_decided_under_its_head_folded_and_unfolded",
    "M2379": _U + "test_several_addresses_one_line_that_sums_them_up",
    "M2380": _U + "test_unfolded_each_address_on_its_line_in_happened_the_graver_first",
    "M2381": _U + "test_a_time_not_placed_never_a_number",
    "M2395": _U + "test_a_watch_restarted_during_the_card_says_since_never_a_total",
}
