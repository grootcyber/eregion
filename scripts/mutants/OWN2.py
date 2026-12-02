"""OWN2 (#1482): a block of Glorfindel placed, then lifted before a pass of the control plane read its state, was
« NSG changed outside Glorfindel » when its rows landed — four critical cards on Imladris (02/12). The states this
process writes are noted, with their time (`state.written_states`), and the exclusion reads them beside the disk
(`activity.recorded`). M9052 notes no block; M9053 no isolation; M9054 has the exclusion read the disk alone, as
before; M9055 keeps a note from the pass that reads it, not from its write — the exclusion widened past
RECORDED_TTL_S. Measured by tests/unit/test_own_writes_lifted.py."""
_T = "tests/unit/test_own_writes_lifted.py"

MUTANTS = [
    ("M9052", "a block's entries are not noted when written: placed and lifted between two passes — by the watch, "
              "the queue, or lifted by hand —, its four rows escalate, critical (OWN2)",
     "glorfindel/response/state.py",
     '    _note_written("blocks", entries)\n',
     "    pass\n"),
    ("M9053", "an isolation's state is not noted when written: placed and released between two passes, its rows "
              "escalate (OWN2)",
     "glorfindel/response/state.py",
     '    _note_written("isolation", state)\n',
     "    pass\n"),
    ("M9054", "the exclusion reads the states on disk alone, at each pass after its query: what was written and "
              "taken off before is never Glorfindel's (OWN2, the cause)",
     "glorfindel/providers/azure/activity.py",
     "        noted = written_targets()\n",
     "        noted = {}\n"),
    ("M9055", "a note is kept RECORDED_TTL_S from the pass that reads it, not from its write: the exclusion widened "
              "past its time (OWN2)",
     "glorfindel/providers/azure/activity.py",
     "                self._recorded[key] = max(self._recorded.get(key, at), at)\n",
     "                self._recorded[key] = now\n"),
]
TESTS = {
    "M9052": f"{_T} -k block",
    "M9053": f"{_T} -k isolation",
    "M9054": f"{_T} -k between_two_passes",
    "M9055": f"{_T} -k past_its_time",
}
