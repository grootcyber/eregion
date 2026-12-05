"""CTR6 (#1653): the public contracts published on the site, and said at each release.

`docs/contrats/` serves a byte-for-byte copy of each schema of `schemas/`, its `$id` its address
there. `make release` and `make release-draft` compare each contract's table to the one of the tag
before the version, read in Git: before the freeze (a 0.x) a change is said, never refused; from the
release 1.0.0 on, one without its line « Contract `<name>` X.Y » is refused, named. The table of the
contracts' numbers ends the version's pull request and the release's notes.

M9915: the compare made to the oldest tag below, not the last; M9916: to the version's own tag;
M9917: the gate armed before the freeze; M9918: the line not required at the freeze; M9919: the
line's number not compared to the table's highest; M9920: the table missing from the pull request;
M9921: missing from the notes; M9922: `make release-draft` without the gate; M9923: a published
schema that diverges from `schemas/`; M9924: a table that does not read skipped, not said."""
RC = "scripts/release_contracts.py"
REL = "scripts/release.py"
_T = "tests/unit/test_release_contracts.py::"

MUTANTS = [
    ("M9915", "the contracts compared to the oldest release tag below the version, not the last one: a "
              "change since the last release unseen, one undone since said (CTR6)",
     RC,
     '    return max(below)[1] if below else ""\n',
     '    return min(below)[1] if below else ""\n'),
    ("M9916", "the contracts compared to the version's own tag when it exists: nothing ever changed "
              "(CTR6)",
     RC,
     "    below = [(v, t) for t, v in found if v < new]\n",
     "    below = [(v, t) for t, v in found if v <= new]\n"),
    ("M9917", "the contracts' gate armed before the freeze: a 0.x release refused for a contract "
              "rewritten in place (CTR6, Q12.1)",
     RC,
     "    return v is not None and v[0] >= 1\n",
     "    return v is not None and v[0] >= 0\n"),
    ("M9918", "at the freeze, a contract changed without its CHANGELOG line passes (CTR6, Q11.1)",
     RC,
     "        elif not has_line:\n",
     "        elif False:\n"),
    ("M9919", "at the freeze, any line naming the contract passes, whatever its number: a contract "
              "bumped to 1.1 released under a line 1.0 (CTR6)",
     RC,
     "        has_line = bool(number) and number in seen.get(name, set())\n",
     "        has_line = name in seen\n"),
    ("M9920", "the table of the contracts' numbers missing from the version's pull request (CTR6)",
     REL,
     '            + (f"\\n\\n{contracts_table}" if contracts_table else ""))\n',
     '            + "")\n'),
    ("M9921", "the table of the contracts' numbers missing from the release's notes (CTR6)",
     REL,
     '    notes_text = f"{text}\\n\\n{contracts_table}" if contracts_table else text',
     "    notes_text = text"),
    ("M9922", "make release-draft drafts a release whose contract changed without its line at the "
              "freeze: the gate passed at the pull request only (CTR6)",
     REL,
     "    contracts_said, contracts_refused = release_contracts.gate(changes, text, version, previous)\n"
     "    refused += contracts_refused\n",
     "    contracts_said, contracts_refused = release_contracts.gate(changes, text, version, previous)\n"),
    ("M9923", "a schema published on the site that diverges from schemas/: a third party validates "
              "against what Eregion does not read (CTR6)",
     "docs/contrats/experiment.schema.v1.json",
     '  "title": "Eregion Experiment v1",\n',
     '  "title": "Eregion Experiment v1 (published)",\n'),
    ("M9924", "a contract's table that does not read skipped by the compare: at the freeze, a broken "
              "table released, never said (CTR6)",
     RC,
     "        if table is None:\n            out.append((name, UNREADABLE, \"\"))\n",
     "        if table is None:\n            continue\n"),
]

_PREVIOUS = f"{_T}test_the_previous_tag_is_the_greatest_release_below"
_FREEZE = f"{_T}test_at_the_freeze_a_change_without_its_line_is_refused_named"
_TABLE = f"{_T}test_the_table_of_numbers_is_in_the_pull_request_and_ends_the_notes"

TESTS = {
    "M9915": f"{_PREVIOUS} {_T}test_the_previous_tag_is_the_last_one_not_an_older",
    "M9916": _PREVIOUS,
    "M9917": f"{_T}test_the_freeze_is_the_release_1_0_0 {_T}test_before_the_freeze_a_change_is_said_never_refused "
             f"{_T}test_a_0_x_whose_contract_changed_without_its_line_passes_and_says_0_x",
    "M9918": f"{_FREEZE} {_T}test_at_the_freeze_the_same_change_without_its_line_is_refused_named",
    "M9919": _FREEZE,
    "M9920": _TABLE,
    "M9921": _TABLE,
    "M9922": f"{_T}test_at_the_freeze_the_notes_are_refused_without_the_line_too",
    "M9923": f"{_T}test_each_published_schema_is_schemas_byte_for_byte",
    "M9924": f"{_T}test_each_contract_s_state_since_the_tag_before",
}
