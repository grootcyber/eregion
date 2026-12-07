"""PST1 (#1798): read-only, the action queue's posture says what still passes — verdicts, acknowledgements, Skip
(``state_ok``) — and checks the console's key all the same; no action passes; the console's start says it without a
cross. M1972–M1975, measured by tests/unit/test_queue_posture_read_only.py."""
AQ = "eregion_core/action_queue.py"
API = "eregion_console/api.py"
_P = "tests/unit/test_queue_posture_read_only.py"
_PINS = '    pins = doc.get("pins") if isinstance(doc.get("pins"), dict) else {}\n'

MUTANTS = [
    ("M1972", "read-only read before the key again: a console whose key is not pinned is never told so in read-only, "
     "its first verdict refused unsaid (PST1, the defect back)", AQ,
     _PINS,
     '    if read_only:\n        return {"ok": False, "why": READ_ONLY_PASSES, **held, "state_ok": True}\n' + _PINS),
    ("M1973", "the local state's gestures said to pass without the key: read-only and no key pinned, state_ok true "
     "(PST1)", AQ,
     '    held = {"state_ok": False, "read_only": read_only, "status": said}',
     '    held = {"state_ok": read_only, "read_only": read_only, "status": said}'),
    ("M1974", "an action said to pass in read-only, the key pinned: the page's write buttons open (PST1)", AQ,
     '        return {"ok": False, "why": READ_ONLY_PASSES, **held, "state_ok": True}\n',
     '        return {"ok": True, "why": READ_ONLY_PASSES, **held, "state_ok": True}\n'),
    ("M1975", "the console's start says ✗ in read-only with its key pinned: what still passes never said (PST1, the "
     "defect back)", API,
     '    if held.get("read_only") and held.get("state_ok"):',
     "    if False:"),
]
TESTS = {
    "M1972": f"{_P}::test_read_only_without_the_key_pinned_says_the_key_never_read_only_alone",
    "M1973": f"{_P}::test_read_only_without_the_key_pinned_says_the_key_never_read_only_alone",
    "M1974": f"{_P}::test_read_only_with_the_key_pinned_says_what_still_passes_and_takes_no_action",
    "M1975": f"{_P}::test_the_start_says_read_only_without_a_cross_when_the_key_is_pinned",
}
