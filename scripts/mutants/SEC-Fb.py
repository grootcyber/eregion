"""SEC-Fb (#855): what the core prints of the outside reaches the terminal as text — the helper
(eregion_core/terminal.py) shows the controls (ESC, C1) and, for a sink that reads markup, escapes it;
each site of eregion_core/ that prints an outside value goes through it. M307–M311, M319–M320.

Each caught by tests/unit/test_core_terminal.py, on what reaches the terminal (A0): the helper's two
halves, then three sites of three different paths — print (the exercise channel), a ``say`` (the request
run on Orodruin), stderr (the guard of the stores) — and the fourth, logging (the planner's spend); last,
the helper's fallback, which keeps a value that cannot say itself from raising where a line is printed.
"""
TERMINAL = "eregion_core/terminal.py"
_TESTS = "tests/unit/test_core_terminal.py"

MUTANTS = [
    ("M307", "the helper no longer escapes markup: `[/x]` raises in a Rich sink, `[bold]` is obeyed (SEC-Fb)",
     TERMINAL,
     "    return escape(literal(value))\n",
     "    return literal(value)\n"),
    ("M308", "the helper lets ESC pass: an exception recolours or clears the operator's terminal (SEC-Fb)",
     TERMINAL,
     '_CONTROL = re.compile(r"[\\x00-\\x08\\x0b-\\x1f\\x7f-\\x9f]")\n',
     '_CONTROL = re.compile(r"[\\x00-\\x08\\x0b-\\x1a\\x1c-\\x1f\\x7f-\\x9f]")\n'),
    ("M309", "a run report not published printed raw: the error's controls reach the terminal (SEC-Fb)",
     "eregion_core/exercise_channel.py",
     '        print(literal(f"[exercise-channel] run report {run_id} not published: {e}"))\n',
     '        print(f"[exercise-channel] run report {run_id} not published: {e}")\n'),
    ("M310", "a request's status not published said raw by Orodruin's runner (SEC-Fb)",
     "eregion_core/exercise_runner.py",
     '            self.say(literal(f"[request] status not published: {e}"))\n',
     '            self.say(f"[request] status not published: {e}")\n'),
    ("M311", "the guard of the stores writes its refusal raw on stderr (SEC-Fb)",
     "eregion_core/store_guard.py",
     '            sys.stderr.write(literal(said) + "\\n")\n',
     '            sys.stderr.write(said + "\\n")\n'),
    ("M319", "the planner's spend not journaled logged raw: the error's controls reach the terminal (SEC-Fb)",
     "eregion_core/model_spend.py",
     '        log.warning("model spend: the planner\'s call not journaled (%s)", literal(e))\n',
     '        log.warning("model spend: the planner\'s call not journaled (%s)", e)\n'),
    ("M320", "the helper's fallback removed: an error that cannot say itself raises where its line is "
             "printed, and breaks the planner's call through its journal (SEC-Fb)",
     TERMINAL,
     "    try:\n        return str(value)\n    except Exception:\n",
     "    try:\n        return str(value)\n    except ArithmeticError:\n"),
]
TESTS = {mid: _TESTS for mid in ("M307", "M308", "M309", "M310", "M311", "M319", "M320")}
