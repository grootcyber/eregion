"""FSD1 (#1597): the signed action queue, the default — EREGION_ACTION_QUEUE empty or unset reads « 1 », « 0 »
alone turns it off (FS1e, #1599: no gesture of the console nor the bot then, the direct call gone); the one reading every service takes (eregion_core/action_queue.py),
host_env.py --check and the CD's preflight holding the queue on to its keys, a first Imladris's host.env written
with « 0 », said. M9842–M9845, then M9862–M9864 and M9884–M9885 after the reviews, M344, M429, M494, M495 and M497
after the cross-review, measured by tests/unit/test_action_queue.py, test_action_queue_async.py,
test_action_queue_watch.py, test_glorfindel_host.py, test_host_cd.py, test_config_queue.py and test_profiles.py."""
AQ = "eregion_core/action_queue.py"
HOST = "infra/glorfindel-host/host_env.py"
_QUEUE = "tests/unit/test_action_queue.py"
_ASYNC = "tests/unit/test_action_queue_async.py"
_WATCH = "tests/unit/test_action_queue_watch.py"
_HOST = "tests/unit/test_glorfindel_host.py"
CD = "infra/glorfindel-host/cd/eregion_cd.py"
JS = "eregion_console/static/glorfindel.js"
_CD = "tests/unit/test_host_cd.py"
_CONFIG = "tests/unit/test_config_queue.py"
_PROFILES = "tests/unit/test_profiles.py"
# --check's reading of the queue since the cross-review: one line, the preflight's reading (dotenv_value)
_CHECK = '    queue = {k: dotenv_value(Path(dst), k) for k in (QUEUE_FLAG, QUEUE_KEYS, "DISCORD_BOT_TOKEN")}\n'

MUTANTS = [
    ("M9842", "the default stays off: no setting, the queue unread, no gesture of the console nor the bot (FSD1)", AQ,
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
     _CHECK, _CHECK.replace("dotenv_value(Path(dst), k)", "dotenv_value(Path(dst), k).strip()")),
    ("M9864", "make glorfindel-start's preflight reads the shell as a .env: « 0 » with a blank said off, "
              "compose runs it on (FSD1, r1)", AQ,
     "    read = (lambda v: v) if exported else env_file_value\n", "    read = env_file_value\n"),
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
     _CHECK, _CHECK.replace("dotenv_value(Path(dst), k)", "env_value(dotenv_value(Path(dst), k))")),
]
TESTS |= {"M9884": _QUEUE, "M9885": _ASYNC}

# After the cross-review (Codex, PR #1636): the CD runs the candidate's preflight with Imladris's .env; --check reads
# the queue with the preflight's reading; Restore off the queue's grey; CFG5's default menu follows the queue; the
# Makefile decides CFG5's mounts on what compose reads. M344, M429, M494, M495, M497.
MUTANTS += [
    ("M344", "the CD never runs the candidate's preflight of the queue: a release switched on Imladris without its "
             "keys, every gesture of its console refused (FSD1, XR)", CD,
     "    queue_preflight(tag, img, envfile)\n", ""),
    ("M429", "--check reads the queue with read_env's reading, the preflight with compose's: a tab before « # », a "
             "pin with a note after a tab, pushed, then refused by the CD (FSD1, XR)", HOST,
     _CHECK, _CHECK.replace("dotenv_value(Path(dst), k)", 'model_value(env.get(k, ""))')),
    ("M494", "Restore greyed by a key of the action queue not pinned: a restore, which never goes through the queue, "
             "refused at the console (FSD1, XR)", JS,
     "  if (q && !q.ok && action !== 'confirmRestore') return",    # re-anchored by FS1e: the queue off, greyed too
     "  if (q && !q.ok) return"),
    ("M495", "CFG5 on, the default-mode menu active while the watch refuses every gesture of the console: a change "
             "deposited to be refused (FSD1, XR)", JS,
     "  const why = !_state?.read_only ? _writesBlocked() : '';\n",    # re-anchored by FS1f: whatever CFG5
     "  const why = '';\n"),
    # re-anchored by FS1f (#1600): Make no longer decides CFG5's mounts (compose's defaults do) — --check refusing a
    # mount set by hand to the old defaults instead
    ("M497", "--check lets a mount of the file set by hand to CFG5's old defaults pass: the console's left writable "
             "or the watch's read-only, every mode refused (FSD1, XR, FS1f)", HOST,
     "        if (env.get(name, \"\") or want) != want:\n", "        if False:\n"),
]
TESTS |= {"M344": _CD, "M429": _ASYNC, "M494": _ASYNC, "M495": _CONFIG, "M497": _HOST}
