"""EXC3b (#1643): the posture misses no change told while the watch starts, and reads its vault in one reading.
``Rules.start`` listens to the applied configuration before it reads it, and keeps a change told during the reading;
the PostureChecker, built after, takes under the same lock the configuration ``Rules.reload`` last got — a change
told before it was there too. The vault's name and group come from one reading of the configuration.
M9888: the PostureChecker keeps the configuration of the start's reading, a change told before it was built lost.
M9889: the vault read twice, a reload between pairing the new vault's name with the old one's group.
M9890: the start's reading put over a change told during it.
Measured by tests/unit/test_config_queue.py and tests/unit/test_posture.py."""
_RULES = "glorfindel/watch/rules.py"
_POSTURE = "glorfindel/posture.py"

MUTANTS = [
    ("M9888", "the PostureChecker the watch's start builds keeps the configuration of the start's reading: a change "
     "told before it was built waits for the next one (EXC3b)", _RULES,
     "            _posture.reload(self.cfg if self.cfg is not None else _glorfindel_cfg)",
     "            pass"),
    ("M9889", "the posture reads the vault's name and its group in two readings: a reload between pairs the new "
     "vault's name with the old one's group (EXC3b)", _POSTURE,
     "        vault, vault_rg = self._vault()\n        rid = asset.resource_id",
     "        vault, vault_rg = self._vault()[0], self._vault()[1]\n        rid = asset.resource_id"),
    ("M9890", "the watch's start puts its reading of the configuration over a change told during it (EXC3b)", _RULES,
     "self.cfg = self.cfg if self.cfg is not None else _loaded",
     "self.cfg = _loaded"),
]

TESTS = {"M9888": "tests/unit/test_config_queue.py", "M9889": "tests/unit/test_posture.py",
         "M9890": "tests/unit/test_config_queue.py"}
