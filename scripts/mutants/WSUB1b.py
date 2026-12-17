"""WSUB1b (#2056): the Stratus engine's configuration read once at the watch's start, a refused one said then —
glorfindel/engine_exercise.py (`say_at_start`, `config`, `_say`), glorfindel/watch/loop.py (`Watch.start`).
M2238–M2243: the read at the start removed (a refused configuration said only at the first signal, the modop's
check proving nothing); the start's error not caught (the watch falls); the error said by its text (a value
said); an unset configuration said (the quiet default made noise); the line said again at each signal; the
configuration frozen at the start (a signal reads the start's, not the environment's).
Measured by tests/unit/test_engine_exercise.py."""
ENG = "glorfindel/engine_exercise.py"
LOOP = "glorfindel/watch/loop.py"
_T = "tests/unit/test_engine_exercise.py"

MUTANTS = [
    ("M2238", "the engine's configuration not read at the watch's start: refused, said at the first signal only "
     "(WSUB1b)", LOOP,
     "        _engine_exercise.say_at_start()                    # WSUB1b: the engine's config refused, said now\n",
     "        pass\n"),
    ("M2239", "the start's read of the engine's configuration not caught: an error stops the watch (WSUB1b)", ENG,
     "    except Exception as exc:\n"
     "        _say(UNREAD_AT_START, type(exc).__name__)\n",
     "    except ValueError as exc:\n"
     "        _say(UNREAD_AT_START, type(exc).__name__)\n"),
    ("M2240", "the start's error said by its text: a value it holds in the log (WSUB1b)", ENG,
     "        _say(UNREAD_AT_START, type(exc).__name__)\n",
     "        _say(UNREAD_AT_START, str(exc))\n"),
    ("M2241", "an unset EREGION_STRATUS_SUBSCRIPTION said as refused (WSUB1b)", ENG,
     "        return Config(refusal=STRATUS_UNSET)\n",
     "        _say(STRATUS_UNSET, STRATUS_SUB_ENV)\n"
     "        return Config(refusal=STRATUS_UNSET)\n"),
    ("M2242", "a refused configuration said again at each signal after the start (WSUB1b)", ENG,
     "    if (refusal, value) in _said:\n",
     "    if False:\n"),
    ("M2243", "the engine's configuration frozen at the start: a signal reads the start's, not the "
     "environment's (WSUB1b)", ENG,
     "    try:\n"
     "        config()\n",
     "    try:\n"
     "        _frozen = config()\n"
     "        globals()[\"config\"] = lambda env=None: _frozen\n"),
]

TESTS = {m[0]: _T for m in MUTANTS}
