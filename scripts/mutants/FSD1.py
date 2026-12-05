"""FSD1 (#1597): the signed action queue, the default — EREGION_ACTION_QUEUE empty or unset reads « 1 », « 0 »
alone keeps the direct call, for one release; the one reading every service takes (eregion_core/action_queue.py),
host_env.py --check and the CD's preflight holding the queue on to its keys, a first Imladris's host.env written
with « 0 », said. M9842–M9845, measured by tests/unit/test_action_queue.py, test_action_queue_async.py,
test_action_queue_watch.py and test_glorfindel_host.py."""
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
