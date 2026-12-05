"""LEV6 (#1668): « as a real incident » — the box of a wire, carried from Dagorlad's request by Orodruin and
its injector to the exercise window, where the lift reads it (LEV3, docs/design/levee-probation.md §5.3).
The request holds it as a strict boolean; Orodruin hands it to the injector of a ticked wire only; the
injector writes it in its window beside the request's id; the window, frozen at its first read (SEC14),
keeps it; the injector in its window stays excused with it, and the box never takes a cycle out of the
exercises. M9716–M9720, M9857, M9891, measured by tests/unit/test_exercise_as_real.py."""
RUNNER = "eregion_core/exercise_runner.py"
EXERCISE = "eregion_core/exercise.py"
REQUEST = "eregion_core/exercise_request.py"
CHANNEL = "eregion_core/exercise_channel.py"
FACTS = "glorfindel/lift_facts.py"
_T = "tests/unit/test_exercise_as_real.py"

MUTANTS = [
    ("M9716", "the box dropped by Orodruin: a ticked wire's injector launched without --as-real, its window "
     "lifted by case 4 (LEV6, §5.3)", RUNNER,
     '    real = ["--as-real"] if wire.as_real else []\n', "    real = []\n"),
    ("M9717", "the box never written in the window: the injector told --as-real, the watch reading a "
     "plain exercise (LEV6, §5.3)", EXERCISE, "        if as_real is True:\n", "        if False:\n"),
    ("M9718", "the box read as anything: a string « false » or a number taken in a request, never "
     "refused (LEV6)", REQUEST, "        if type(as_real) is not bool:\n", "        if False:\n"),
    ("M9719", "a pulled window given or stripped of its box after its first read, believed anyway (LEV6, "
     "SEC14)", CHANNEL, '_KEPT_AS_PULLED = {CREATED, "end", "closed_by"}\n',
     '_KEPT_AS_PULLED = {CREATED, "end", "closed_by", "as_real"}\n'),
    ("M9720", "a local window given or stripped of its box after it was seen, believed anyway (LEV6, "
     "SEC14)", EXERCISE, '_CLOSURE = {"end", "closed_by", CHANNEL_CREATED}\n',
     '_CLOSURE = {"end", "closed_by", CHANNEL_CREATED, "as_real"}\n'),
    ("M9857", "the box makes the injector a third party: Orodruin keeping its rights in its own window "
     "holds the lift with a door card (LEV6, §4.2)", FACTS,
     "    span = _spans([window]) if window and zone in EXERCISE_ZONES and injector_principals() else []\n",
     "    span = _spans([window]) if window and zone in EXERCISE_ZONES and injector_principals() "
     'and not window.get("as_real") else []\n'),
    ("M9891", "the box takes the cycles out of the exercises: a window as a real incident labels them real, "
     "into the model's memory (LEV6, SEC4a)", EXERCISE,
     "        if _covers(w, resource_id, at, enrolled, chain):\n",
     '        if w.get("as_real") is not True and _covers(w, resource_id, at, enrolled, chain):\n'),
]

TESTS = {mid: _T for mid in ("M9716", "M9717", "M9718", "M9719", "M9720", "M9857", "M9891")}
