"""GRD3 (#1432; Jonathan 01/12, on a mockup): GUARDRAILS compact at rest — a green line, or a relaxation read with
nothing to answer, one row (its name, its count in short, its state), a click opening what it counts and does; a line
not green never a row, never hidden behind a click; a row the operator opened kept open across a rewrite. Each mutant
takes a piece back: a line not green made a row (M8989), every line open as before (M8990), a row opened closed at the
next refresh (M8991), the row without its count in short (M8992), nor what it does (M8993). M8989–M8993, measured by
tests/unit/test_console_guardrails.py."""
GR = "eregion_console/static/guardrails.js"
GJS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_guardrails.py::"

MUTANTS = [
    ("M8989", "a guardrail tripped, near its limit or unknown made a row: hidden behind a click (GRD3)", GR,
     "  if (short == null || !(cls === 'ok' || cls === 'rel')) return", "  if (short == null) return"),
    ("M8990", "every guardrail written open as before: the budgets under a scroll on a smaller screen (GRD3)", GR,
     "  if (short == null || !(cls === 'ok' || cls === 'rel')) return", "  if (true) return"),
    ("M8991", "a row the operator opened closed at the next refresh (GRD3)", GJS,
     "  for (const d of list.querySelectorAll('details.gr-row')) if (opened.has(d.dataset.k)) d.open = true;\n", ""),
    ("M8992", "a row at rest without its count in short: its name and its state alone (GRD3)", GR,
     "<span class=\"gr-k\">${short}</span>", "<span class=\"gr-k\"></span>"),
    ("M8993", "a row whose click opens nothing of what it does (GRD3)", GR,
     "${s}</summary>${body}</details>`;", "${s}</summary></details>`;"),
]
TESTS = {
    "M8989": f"{_T}test_a_line_not_green_is_never_hidden_behind_a_click",
    "M8990": f"{_T}test_at_rest_each_guardrail_is_one_row_its_detail_a_click_away",
    "M8991": f"{_T}test_a_row_the_operator_opened_stays_open_across_a_rewrite",
    "M8992": f"{_T}test_at_rest_each_guardrail_is_one_row_its_detail_a_click_away",
    "M8993": f"{_T}test_at_rest_each_guardrail_is_one_row_its_detail_a_click_away",
}
