"""TOT1d (#1819): the moment of a restore from a button, bounded by the restore executor itself — never after
the proposal it reads from the card and the VM's state, never more than its window (EREGION_RESTORE_WINDOW_DAYS,
the executor's own configuration) before it (glorfindel/restore_window.py) — M2578–M2582, measured by
tests/unit/test_restore_window.py."""
WIN = "glorfindel/restore_window.py"
_WIN = "tests/unit/test_restore_window.py"

MUTANTS = [
    ("M2578", "a moment after the start of the incident accepted: a point taken during the attack restored "
              "(TOT1d)", WIN,
     "    if at > newest:\n", "    if False:\n"),
    ("M2579", "a moment older than the window accepted: any old point restored (TOT1d)", WIN,
     "    if at < oldest:\n", "    if False:\n"),
    ("M2580", "the proposal taken from the request: whatever moment it carries is its own bound (TOT1d)", WIN,
     "    oldest, newest, why = bounds(card, days)\n    if why:\n        return f\"the moment to restore before:",
     "    oldest, newest, why = bounds(card, days)\n"
     "    newest = datetime.fromisoformat(before).astimezone(timezone.utc)\n"
     "    oldest = newest - timedelta(days=days)\n"
     "    if why:\n        return f\"the moment to restore before:"),
    ("M2581", "the upper bound's comparison inverted: the moments before the incident refused, those after "
              "it accepted (TOT1d)", WIN,
     "    if at > newest:\n", "    if at < newest:\n"),
    ("M2582", "the window of the executor's configuration ignored: always the default (TOT1d)", WIN,
     "    raw = str(environ.get(WINDOW_ENV) or \"\").strip()\n", "    raw = \"\"\n"),
]
TESTS = {m[0]: _WIN for m in MUTANTS}
