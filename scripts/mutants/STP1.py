"""STP1 (#2053): « Stop all » names a run confined to its dedicated subscription « dedicated subscription », never
its id — the window's confinement and the target's scope together. Each mutant takes one back: the target's shape
alone deciding, a run without a confinement said a subscription (M6254); the confinement alone, a VM said a subscription
(M6255); the label never given, the subscription's GUID listed again (M3124); the field read raw, an unknown
confinement taken for the subscription's (M3125). M6254, M6255, M3124, M3125, measured by
tests/unit/test_console_dagorlad_request.py."""
BOARD = "eregion_console/board.py"
_R = "tests/unit/test_console_dagorlad_request.py::"
_IF = "    if confinement_of(window) == STRATUS_SUBSCRIPTION and _SUBSCRIPTION_SCOPE.fullmatch(t):\n"

MUTANTS = [
    ("M6254", "the target's shape alone says the dedicated subscription (STP1)", BOARD,
     _IF, "    if _SUBSCRIPTION_SCOPE.fullmatch(t):\n"),
    ("M6255", "the confinement alone, a VM of the window said a subscription (STP1)", BOARD,
     _IF, "    if confinement_of(window) == STRATUS_SUBSCRIPTION:\n"),
    ("M3124", "the dedicated subscription never named, its id listed (STP1)", BOARD,
     _IF, "    if False:\n"),
    ("M3125", "the confinement read raw, an unknown one taken for the subscription's (STP1)", BOARD,
     _IF, "    if window.get(\"confinement\") and _SUBSCRIPTION_SCOPE.fullmatch(t):\n"),
]

TESTS = {
    "M6254": _R + "test_stop_all_names_the_subscription_by_the_confinement_and_the_scope_together",
    "M6255": _R + "test_stop_all_names_the_subscription_by_the_confinement_and_the_scope_together",
    "M3124": _R + "test_stop_all_names_a_run_confined_to_its_dedicated_subscription_never_its_id",
    "M3125": _R + "test_stop_all_names_the_subscription_by_the_confinement_and_the_scope_together",
}
