"""SEC-A1c (#1695): the remainders of SEC-A1b's review — a window whose first write already carries
its end is bounded by its blob's creation, its close; the bound of a pulled window by that creation
(what lets the kill leave an old blob unread); the kill that says what it listed and what it left,
and never « never believed by the watch » of a blob named as a window it could not read.
M390–M393, M325–M326.

Each caught by tests/unit/test_exercise_remainders.py.
"""
EXERCISE = "eregion_core/exercise.py"
CHANNEL = "eregion_core/exercise_channel.py"
KILL = "infra/orodruin/kill.py"
_TESTS = "tests/unit/test_exercise_remainders.py"

MUTANTS = [
    ("M390", "a pulled window may start long after its blob was created: the kill leaves unread a window the watch believes open (SEC-A1c)",
     EXERCISE,
     "        refs.append(created)\n",
     "        pass\n"),
    ("M391", "the kill says « no window open in the channel » over blobs it never took for a window (SEC-A1c)",
     KILL,
     "        if not open_ and unknown:\n",
     "        if False:\n"),
    ("M392", "a blob past WINDOW_BYTES left uncounted: the kill says it read what it left (SEC-A1c)",
     CHANNEL,
     '            counts["large"] += 1\n',
     "            pass\n"),
    ("M325", "the kill says « never believed by the watch » of every blob it could not read: a rewrite of a window the watch pulled and still believes open said harmless (SEC-A1c)",
     KILL,
     '    unread = sum(int(tally.get(k, 0)) for k in ("large", "unreadable", "shape"))\n',
     '    unread, foreign = 0, foreign + sum(int(tally.get(k, 0)) for k in ("large", "unreadable", "shape"))\n'),
    ("M326", "the reserve on the blobs not read said only when no window is open: beside the windows it closes, the kill is mute on them (SEC-A1c)",
     KILL,
     "        elif unread:\n",
     "        elif False:\n"),
    ("M393", "a window first published closed, long after its start, is believed: its blob's creation bounds it no more (SEC-A1c)",
     EXERCISE,
     "        if start < created - timedelta(seconds=FUTURE_SKEW_S):\n",
     "        if False:\n"),
]
TESTS = {mid: _TESTS for mid, *_ in MUTANTS}
