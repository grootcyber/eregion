"""CTR3 (#1360): the signal contract — Annatar writes its major (`signal_format`), the watch reads a line
without it as 1 and refuses, says and counts another major; `glorfindel respond` reads a file's fields
by the channel's admission and keeps the defender's own entries apart; schemas/signal.schema.json held
equal to the admission (glorfindel/signal_origin.py, glorfindel/signals.py, annatar/signals/emitter.py).

M8703: an unknown major admitted; M8704: a line without the field refused; M8705: `respond` that raises
on an unknown field; M8706: `respond` that refuses the recovery_complete of the restore directory;
M8707: `respond` that vouches for it elsewhere; M8708: the published schema that diverges; M8709: the
number said as a field ignored on every line; M8710: Annatar that stops writing it; M8711: the
defender's entries read without their format; M8712: `true` read as the major 1."""
ORIGIN = "glorfindel/signal_origin.py"
_T = "tests/unit/test_contracts.py::"
_O = "tests/unit/test_signal_origin.py::"

MUTANTS = [
    ("M8703", "a major this watch does not read admitted: a line `signal_format: 2` decided on as a 1 (CTR3)",
     ORIGIN,
     "    if int(value) not in FORMAT_MAJORS:\n",
     "    if False:\n"),
    ("M8704", "a line without `signal_format` refused: every line of an Annatar from before CTR3 lost (CTR3)",
     ORIGIN,
     "    value = data.get(SIGNAL_FORMAT_FIELD, FORMAT_ABSENT) if isinstance(data, dict) else None\n",
     "    value = data.get(SIGNAL_FORMAT_FIELD) if isinstance(data, dict) else None\n"),
    ("M8705", "`glorfindel respond` builds Signal(**line) again: a field it does not know raises (CTR3)",
     "glorfindel/signals.py",
     '        signals.append(Signal(**{k: adm.signal.get(k, "") for k in Signal.__dataclass_fields__}))\n',
     "        signals.append(Signal(**data))\n"),
    ("M8706", "`glorfindel respond` refuses the recovery_complete `glorfindel restore` wrote: the release "
              "after a restore never reaches the decision (CTR3)",
     ORIGIN,
     'LOCAL_EVENTS = ("detection", "detection_timeout", "recovery_complete")\n',
     'LOCAL_EVENTS = ("detection", "detection_timeout")\n'),
    ("M8707", "`glorfindel respond` vouches for a recovery_complete read anywhere: one written in runs/ "
              "lifts an isolation without a human (CTR3)",
     "glorfindel/cli.py",
     "    trusted = signal_origin.in_recovery_dir(signals_file)\n",
     "    trusted = True\n"),
    ("M8708", "the published signal schema bounds a duration otherwise than the admission (CTR3)",
     "schemas/signal.schema.json",
     '                "maximum": 86400\n',
     '                "maximum": 864000\n'),
    ("M8709", "`signal_format` counted among the fields an injector does not write: every new line said "
              "« fields ignored » (CTR3)",
     ORIGIN,
     "    dropped = [k for k in data if k not in _TOP and k not in fields and k != SIGNAL_FORMAT_FIELD]\n",
     "    dropped = [k for k in data if k not in _TOP and k not in fields]\n"),
    ("M8710", "Annatar no longer writes `signal_format` in its lines (CTR3)",
     "annatar/signals/emitter.py",
     "        line = {SIGNAL_FORMAT_FIELD: SIGNAL_FORMAT[0], **asdict(signal)}\n",
     "        line = asdict(signal)\n"),
    ("M8711", "the defender's own entries read by `respond` without their format: a `detection` of major 2 "
              "decided on (CTR3)",
     ORIGIN,
     "    why = format_refusal(data)\n    if why:\n        return Admission(None, refused=why)\n"
     '    clean = {k: data.get(k, "") for k in _TOP}\n',
     '    why = ""\n    if why:\n        return Admission(None, refused=why)\n'
     '    clean = {k: data.get(k, "") for k in _TOP}\n'),
    ("M8712", "`signal_format: true` read as the major 1 — a JSON boolean is no number (CTR3)",
     ORIGIN,
     "    if isinstance(value, bool) or not isinstance(value, (int, float)) or (\n",
     "    if not isinstance(value, (int, float)) or (\n"),
]

TESTS = {
    "M8703": f"{_O}test_a_major_this_watch_does_not_read_is_refused "
             f"{_O}test_a_line_of_another_major_is_refused_and_counted_by_the_channel",
    "M8704": f"{_O}test_a_line_without_the_format_is_admitted_as_before "
             f"{_T}test_the_signal_samples_are_admitted_by_the_watch",
    "M8705": f"{_O}test_respond_ignores_an_unknown_field_and_says_it",
    "M8706": f"{_O}test_respond_vouches_only_for_the_defenders_directory",
    "M8707": f"{_O}test_respond_vouches_only_for_the_defenders_directory",
    "M8708": f"{_T}test_the_published_signal_schema_is_the_admissions",
    "M8709": f"{_O}test_a_line_without_the_format_is_admitted_as_before "
             f"{_T}test_the_signal_samples_are_admitted_by_the_watch",
    "M8710": "tests/unit/test_signals.py::test_every_line_carries_the_contracts_major "
             f"{_T}test_the_newest_signal_sample_is_what_annatar_writes_today",
    "M8711": f"{_O}test_respond_keeps_the_defenders_entries_apart",
    "M8712": f"{_O}test_a_major_this_watch_does_not_read_is_refused "
             f"{_T}test_the_signal_samples_at_the_bounds_are_admitted_or_refused_as_recorded",
}
