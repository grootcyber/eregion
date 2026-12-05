"""EXC3 (#1633): the posture checks take an exclusion changed without a restart — the PostureChecker the watch's start
builds follows the applied configuration (``config_applied.on_change``), as the RulePoller does (through
``Rules.reload`` since EXC3b), and replaces its configuration under its lock. M9869: ``Rules.reload`` no longer tells
the PostureChecker (the posture keeps the configuration of the watch's start, as before EXC3). M9870: the listener
called, the configuration never replaced. Measured by tests/unit/test_config_queue.py."""
_RULES = "glorfindel/watch/rules.py"
_POSTURE = "glorfindel/posture.py"

MUTANTS = [
    ("M9869", "Rules.reload no longer tells the PostureChecker the applied configuration changed: an exclusion "
     "changed waits for the watch's next start (EXC3; told by Rules.reload since EXC3b)", _RULES,
     "                self._posture.reload(cfg)",
     "                pass"),
    ("M9870", "the PostureChecker told the applied configuration changed keeps the one of the watch's start (EXC3)",
     _POSTURE,
     "        with self._lock:\n            self._cfg = cfg\n",
     "        with self._lock:\n            pass\n"),
]

TESTS = {"M9869": "tests/unit/test_config_queue.py", "M9870": "tests/unit/test_config_queue.py"}
