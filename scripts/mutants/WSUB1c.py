"""WSUB1c (#2061): saying the start's error never stops the watch — glorfindel/engine_exercise.py (`say_at_start`).
M2244–M2247: the protection removed (a `_say` that fails stops the watch); the plain line left out (the error
unsaid when `_say` fails); the plain line said with the error's text (a value in the log); a Ctrl+C caught by
the protection (the start no longer stopped by it).
Measured by tests/unit/test_engine_exercise.py."""
ENG = "glorfindel/engine_exercise.py"
_T = "tests/unit/test_engine_exercise.py"
_GUARD = "        except Exception:                          # WSUB1c: the saying failed, said plain\n"

MUTANTS = [
    ("M2244", "saying the start's error not protected: a `_say` that fails stops the watch (WSUB1c)", ENG,
     _GUARD,
     "        except ValueError:\n"),
    ("M2245", "the start's error unsaid when `_say` fails: the protection silences it (WSUB1c)", ENG,
     "            with contextlib.suppress(Exception):   # the log itself failed: nothing left to say it with\n",
     "            if False:\n"),
    ("M2246", "the plain line says the error's text: a value it holds in the log (WSUB1c)", ENG,
     "                               type(exc).__name__)\n",
     "                               exc)\n"),
    ("M2247", "a Ctrl+C while saying the start's error caught: the start no longer stopped by it (WSUB1c)", ENG,
     _GUARD,
     "        except BaseException:\n"),
]

TESTS = {m[0]: _T for m in MUTANTS}
