"""ISO6c (#1925): the text of a block says what isolating the VM would cut, by the VM's system (decision of 08/12):
under Linux its host TCP sessions, under Windows nothing either, unknown no promise; the system read in what the
watch already holds (the block's drain that said Windows, else the cycle's enquiry). M8648–M8653, measured by
tests/unit/test_block_cut.py."""
CUT = "glorfindel/block_cut.py"

MUTANTS = [
    ("M8648", "the Windows sentence replaced by Linux's: a Windows VM's card promises that isolating it cuts the "
              "sessions a block left open, while the isolation drains nothing there (ISO6c)", CUT,
     "    WINDOWS: \"Isolating the VM does not cut it either (Windows).\",",
     "    WINDOWS: \"Isolating the VM cuts its host TCP sessions (Linux).\","),
    ("M8649", "the enquiry's system ignored: every card and feed falls back to the unknown sentence, Linux and "
              "Windows never said (ISO6c)", CUT,
     "    return system if system in (LINUX, WINDOWS) else \"\"",
     "    return \"\""),
    ("M8650", "the drain's Windows answer ignored by said_done: the block's own Run Command said Windows, the feed "
              "says nothing of it (ISO6c)", CUT,
     "    if _drain_says_windows(cut):\n        return new_only(WINDOWS).rstrip(\".\")",
     "    if False:\n        return new_only(WINDOWS).rstrip(\".\")"),
    ("M8651", "the start of option 1's text changed: the block no longer says a session already open is not cut "
              "(ISO6c: the start kept to the byte)", CUT,
     "NEW_ONLY = \"Blocked: new connections only; a session already open is not cut.\"",
     "NEW_ONLY = \"Blocked: new connections only.\""),
    ("M8652", "the system ignored by a check brought down: its reason (the card's, and the memory's: outcome.error) "
              "says the unknown sentence for a Linux or Windows VM the enquiry read (ISO6c, relecture r1)", CUT,
     "    then = THEN[_system(cut, system)]",
     "    then = THEN[_system(cut, \"\")]"),
    ("M8653", "the unknown system's reason promises the cut: « isolate the VM to cut them » on a VM that may be a "
              "Windows one, where the isolation drains nothing (ISO6c, relecture r1)", CUT,
     "    \"\": \"isolating the VM cuts them under Linux only, not under Windows\",",
     "    \"\": \"isolate the VM to cut them\","),
]
_T = "tests/unit/test_block_cut.py"
TESTS = {"M8648": _T, "M8649": _T, "M8650": _T, "M8651": _T, "M8652": _T, "M8653": _T}
