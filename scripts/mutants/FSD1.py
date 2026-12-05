"""FSD1 (#1597): the signed action queue, the default — EREGION_ACTION_QUEUE empty or unset reads « 1 », « 0 »
alone keeps the direct call, for one release; the one reading every service takes (eregion_core/action_queue.py),
host_env.py --check and the CD's preflight holding the queue on to its keys, a first Imladris's host.env written
with « 0 », said. M9842–M9845, then M9862–M9864 and M9884–M9885 after the reviews, measured by
tests/unit/test_action_queue.py, test_action_queue_async.py, test_action_queue_watch.py and test_glorfindel_host.py."""
AQ = "eregion_core/action_queue.py"
HOST = "infra/glorfindel-host/host_env.py"
_QUEUE = "tests/unit/test_action_queue.py"
_ASYNC = "tests/unit/test_action_queue_async.py"
_WATCH = "tests/unit/test_action_queue_watch.py"
_HOST = "tests/unit/test_glorfindel_host.py"

MUTANTS = [
    ("M9842", "the default stays the direct call: no setting, the console writes itself, the queue unread (FSD1)", AQ,
     'FLAG_DEFAULT = "1"\n', 'FLAG_DEFAULT = "0"\n'),
    ("M9843", "the keys held to the flag « 1 » alone: the queue on by default pushed to Imladris without a key, "
              "every gesture of its console refused (FSD1)", AQ,
     "    if not enabled(env):\n        return []\n",
     "    if env.get(FLAG_ENV, \"\") != FLAG_ON:\n        return []\n"),
    ("M9844", "the CD's preflight says what lacks and lets the switch go on: the console refuses every gesture "
              "(FSD1)", AQ,
     "        return PREFLIGHT_REFUSED\n", "        return 0\n"),
    ("M9845", "a first Imladris's host.env written without « 0 »: its console refuses every gesture until its "
              "keys (FSD1)", HOST,
     "    env[QUEUE_FLAG] = QUEUE_OFF\n", ""),
]
TESTS = {"M9842": f"{_QUEUE} {_ASYNC} {_WATCH}", "M9843": f"{_QUEUE} {_ASYNC}", "M9844": _QUEUE,
         "M9845": _HOST}

# After the Opus 5.5 review r1 (PR #1636): the preflight reads a .env's line as compose does, its comment cut, and
# the shell's values as they are; --check reads the flag as compose hands it over. M9862–M9864.
MUTANTS += [
    ("M9862", "the preflight keeps a comment after a value without quotes: a host.env with « # posée le … » refused, "
              "its console's key said missing (FSD1, r1)", AQ,
     '    return v.split(" #", 1)[0].rstrip()\n', "    return v.rstrip()\n"),
    ("M9863", "--check reads the flag with its blanks taken off: « \" 0 \" » read off, pushed without keys while "
              "compose runs the queue on (FSD1, r1)", HOST,
     "    queue[QUEUE_FLAG] = flag if odd_character(flag) else compose_value(env_value(flag))\n",
     "    queue[QUEUE_FLAG] = flag if odd_character(flag) else model_value(env_value(flag))\n"),
    ("M9864", "make glorfindel-start's preflight reads the shell as a .env: « 0 » with a blank said off, "
              "compose runs it on (FSD1, r1)", AQ,
     "    read = (lambda v: v) if exported else _unquoted\n", "    read = _unquoted\n"),
]
TESTS |= {"M9862": _QUEUE, "M9863": _ASYNC, "M9864": _QUEUE}

# After the Opus 5.5 review r2 (PR #1636): Python's blanks are wider than compose's — a value holding a character
# neither printable ASCII nor a tab read as it is, never « 0 », by the preflight and by --check. M9884–M9885.
MUTANTS += [
    ("M9884", "the preflight takes Python's blanks off: « 0 » behind a U+202F read off, compose runs the queue on "
              "without its keys (FSD1, r2)", AQ,
     "    if odd_character(value):\n        return value\n", ""),
    ("M9885", "--check takes Python's blanks off the flag: « 0 » behind a U+202F read off, pushed without keys "
              "while compose runs the queue on (FSD1, r2)", HOST,
     "    queue[QUEUE_FLAG] = flag if odd_character(flag) else compose_value(env_value(flag))\n",
     "    queue[QUEUE_FLAG] = compose_value(env_value(flag))\n"),
]
TESTS |= {"M9884": _QUEUE, "M9885": _ASYNC}
