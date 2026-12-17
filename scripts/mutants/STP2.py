"""STP2 (#2057): the Runs view names a run confined to its dedicated subscription « dedicated subscription », never
its id, as « Stop all » does (board.stop_target, STP1). Each mutant takes one place back: the API giving no name, the
subscription's GUID on every line again (M2218); the server's name never read (M2219); the hover always the raw id,
the GUID back on hover (M2220); the detail's hover the raw id (M2221); the NOT ENROLLED chip's title by the last
segment (M2222); the line's hover the raw ids (M2223). M2218 to M2223, measured by tests/unit/test_console_exercises.py."""
API = "eregion_console/api.py"
INJ = "eregion_console/static/injector.js"
_T = "tests/unit/test_console_exercises.py::"
_SAYS = _T + "test_runs_says_dedicated_subscription_on_its_line_its_chip_its_detail_and_their_hovers"

MUTANTS = [
    ("M2218", "the API gives no target_names, the subscription's id said again (STP2)", API,
     "            \"target_names\": {t: board.stop_target(w, t) for t in w[\"targets\"]},  # STP2 (#2057): as Stop all says it\n",
     ""),
    ("M2219", "the server's name never read, the target by its last segment (STP2)", INJ,
     "  return typeof n === 'string' && n ? n : lastSegment(t);\n", "  return lastSegment(t);\n"),
    ("M2220", "the hover always the raw id, the subscription's GUID back on hover (STP2)", INJ,
     "  return n === lastSegment(t) ? String(t) : n;\n", "  return String(t);\n"),
    ("M2221", "the detail's hover the raw id (STP2)", INJ,
     "<span title=\"${esc(targetTip(w, t))}\">", "<span title=\"${esc(t)}\">"),
    ("M2222", "the NOT ENROLLED chip's title by the last segment (STP2)", INJ,
     ".filter(k => !w.enrolled[k]).map(t => targetName(w, t))", ".filter(k => !w.enrolled[k]).map(vmName)"),
    ("M2223", "the line's hover the raw ids (STP2)", INJ,
     "${esc((w.targets || []).map(t => targetTip(w, t)).join('\\n'))}", "${esc((w.targets || []).join('\\n'))}"),
]

TESTS = {
    "M2218": _T + "test_runs_names_a_window_confined_to_its_dedicated_subscription_never_its_id",
    "M2219": _SAYS,
    "M2220": _SAYS,
    "M2221": _SAYS,
    "M2222": _SAYS,
    "M2223": _SAYS,
}
