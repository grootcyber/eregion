"""DOS11 (Jonathan 16/12, the card of ephemeral-b: « Platform: unreadable (1 of 10) » while the dossier had ruled out
the backup — no job of the vault at T; on a mockup, « Ce que le dossier a lu »: A, the fact then what lacks; A, a block
under the notes). Each mutant takes a piece back: an empty lead excluded, the unreadable one speaking again (M1471); a
fact further on speaking for a lead that is missing (M1472); the lead said whole, not its first sentence (M1473); what
the family lacks dropped after its lead (M1474) or never drawn (M1475); since the decision, a fact still missing said as
the dossier's answer (M1476); the vault's activity paired with its jobs (M1477); the block written raw (M1478); a fact
read on a wider reach said as the answer, « the IP logged in » (M1479, the relecture). M1471–M1479, measured by
tests/unit/test_dossier_console.py."""
VIEW = "eregion_console/dossier_view.py"
DC_JS = "eregion_console/static/dossier_card.js"
_D = "tests/unit/test_dossier_console.py::"

MUTANTS = [
    ("M1471", "an empty lead never speaks: one unreadable hides « no job of the vault » (DOS11)", VIEW,
     '    return first if first is not None and first["state"] in (LU, VIDE) else None\n',
     '    return first if first is not None and first["state"] in (LU,) else None\n'),
    ("M1472", "a fact further on speaks for a lead that is missing (DOS11)", VIEW,
     '    first = next((f for f in order if f["state"] != SANS_OBJET), None)\n',
     '    first = next((f for f in order if f["state"] in (LU, VIDE)), None)\n'),
    ("M1473", "the lead said whole, not its first sentence (DOS11)", VIEW,
     '        said = _text(_sentence(lead["said"]), LEAD_MAX) or WORDS[lead["state"]]\n',
     '        said = _text(lead["said"], LEAD_MAX) or WORDS[lead["state"]]\n'),
    ("M1474", "what the family lacks dropped after its lead (DOS11)", VIEW,
     '                "missing": _missing(facts, t, now)}\n',
     '                "missing": ""}\n'),
    ("M1475", "what the family lacks never drawn on the line (DOS11)", DC_JS,
     "  const missing = s.missing ? `<span style=\"color:${_dossierColor(s.state)}\"> · ${_attr(s.missing)}</span>` : '';\n",
     "  const missing = '';\n"),
    ("M1476", "since the decision, a fact still missing said as the dossier's answer (DOS11)", VIEW,
     '    if f["state"] in (LU, VIDE):\n        return f["state"], _text(_sentence(f["said"]), LEAD_MAX)',
     '    if f["state"] != SANS_OBJET:\n        return f["state"], _text(_sentence(f["said"]), LEAD_MAX)'),
    ("M1477", "the vault's activity paired with its jobs (DOS11)", VIEW,
     'SINCE = {"vault_jobs": "backup_job",',
     'SINCE = {"vault_activity": "backup_job", "vault_jobs": "backup_job",'),
    ("M1478", "since the decision written raw (DOS11)", DC_JS,
     "    return `<span style=\"color:${color}\">${_attr(r.said || _DOSSIER_UNKNOWN)}</span>`;\n",
     "    return `<span style=\"color:${color}\">${r.said || _DOSSIER_UNKNOWN}</span>`;\n"),
    ("M1479", "a fact read on a wider reach said as the answer: « the IP logged in » (DOS11, the relecture)", VIEW,
     '    if f["state"] == LU and gap in WIDER:\n',
     '    if False:\n'),
]
TESTS = {
    "M1471": _D + "test_a_lead_empty_speaks_its_fact_first_sentence_then_what_lacks_named",
    "M1472": _D + "test_a_lead_missing_says_its_family_state_no_fact_further_on_speaks_in_its_place",
    "M1473": _D + "test_a_lead_empty_speaks_its_fact_first_sentence_then_what_lacks_named",
    "M1474": _D + "test_what_the_family_lacks_counted_by_state_named_when_one_or_two",
    "M1475": _D + "test_the_line_drawn_a_lead_in_its_color_what_lacks_after_it_in_its_states",
    "M1476": _D + "test_since_the_decision_each_gap_faces_the_dossiers_fact_of_the_same_source",
    "M1477": _D + "test_since_the_decision_each_gap_faces_the_dossiers_fact_of_the_same_source",
    "M1478": _D + "test_since_the_decision_writes_everything_through_its_escape_and_never_breaks",
    "M1479": _D + "test_since_a_fact_that_reads_wider_answers_empty_and_says_its_reach_when_read",
}
