"""SKY14 (#1815; Jonathan 07/12, on a 34″ screen, then on a mockup, the answer recommended): on a wide screen, To judge
down to GUARDRAILS — GUARDRAILS' own height read first, To judge the rest of the column, never under 45 % of the sky.
Each mutant takes a piece back: To judge held at 45 % again, the room under it empty (M2055); no floor, GUARDRAILS
opened taking To judge's room (M2056); the gap between them forgotten, GUARDRAILS squeezed under To judge (M2057); the
smaller of the two kept, To judge at 45 % again (M2058); a GUARDRAILS row opened at a click, the lists placed again only
at the next refresh (M2059, the relecture). M2055–M2059, measured by tests/unit/test_console_sky_lists.py."""
SK_JS = "eregion_console/static/infra_sky.js"
GF_JS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_sky_lists.py::test_a_wide_window_to_judge_goes_down_to_guardrails_never_under_its_45_percent"
_FIX = "maxH: Math.max(Math.floor(box.h * 0.45), Math.floor(box.h - EDGE - gNat - 14 - 2 * EDGE)) };"

_TOGGLE = "list.addEventListener('toggle', () => { if (_skyFull()) { _skyLists(); _skyPlaceAll(); } }, true); }"

MUTANTS = [
    ("M2055", "To judge held at 45 % of the sky on a wide screen, the room under it empty (SKY14)", SK_JS,
     _FIX, "maxH: Math.floor(box.h * 0.45) };"),
    ("M2056", "no floor under To judge: GUARDRAILS opened takes its room (SKY14)", SK_JS,
     _FIX, "maxH: Math.floor(box.h - EDGE - gNat - 14 - 2 * EDGE) };"),
    ("M2057", "the gap between To judge and GUARDRAILS forgotten: GUARDRAILS squeezed under To judge (SKY14)", SK_JS,
     _FIX, "maxH: Math.max(Math.floor(box.h * 0.45), Math.floor(box.h - EDGE - gNat - 14)) };"),
    ("M2058", "the smaller of the two kept: To judge at 45 % again (SKY14)", SK_JS,
     _FIX, "maxH: Math.min(Math.floor(box.h * 0.45), Math.floor(box.h - EDGE - gNat - 14 - 2 * EDGE)) };"),
    ("M2059", "a GUARDRAILS row opened at a click: the lists placed again only at the next refresh (SKY14)", GF_JS,
     _TOGGLE, "list.addEventListener('toggle', () => {}, true); }"),
]
_T2 = "tests/unit/test_console_sky_lists.py::test_a_guardrails_row_opened_at_a_click_places_the_lists_again_at_once"
TESTS = {"M2055": _T, "M2056": _T, "M2057": _T, "M2058": _T, "M2059": _T2}
