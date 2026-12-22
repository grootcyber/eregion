"""MDL1 (#2172): elrond in Opus 5.6 — its agents, palantir, the review verdict's key, the night's pass. Each
mutant takes back what the switch holds: `check` reads an Opus 5.5 key published after the transition window
(M10005); `check` reads a key without a model, or another model's (M10006); palantir still expects Opus 5.5,
every Opus 5.6 turn taken for a fallback (M10007). M10005–M10007.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
REVIEW = "scripts/review_verdict.py"
PALANTIR = ".claude/skills/elrond/palantir.py"

MUTANTS = [
    ("M10005", "check reads an Opus 5.5 key whatever its date: a 5.5 verdict published after the switch lets the "
     "merge through (MDL1)", REVIEW,
     "        if at < end:\n            return None\n",
     "        if at is not None:\n            return None\n"),
    ("M10006", "check reads a key without a model, or another model's, as an Opus 5.6 one (MDL1)", REVIEW,
     '    if not model:\n        return "verdict keyed without a model: review again in 5.6"\n'
     '    return f"verdict keyed {str(model)[:40]!r}, not Opus 5.6: review again in 5.6"\n',
     "    return None\n"),
    ("M10007", "palantir still expects Opus 5.5: every Opus 5.6 turn of elrond's agents taken for a fallback, and "
     "a turn Opus 5.6 hands to 5.5 for none (MDL1)", PALANTIR,
     'EXPECTED = os.environ.get("ELROND_MODEL", "claude-opus-5-6")\n',
     'EXPECTED = os.environ.get("ELROND_MODEL", "claude-opus-5-5")\n'),
]
_RV = "tests/unit/test_review_verdict.py::"
TESTS = {
    "M10005": _RV + "test_an_opus_5_5_verdict_published_after_the_switch_is_refused_review_again_in_5_6",
    "M10006": _RV + "test_a_verdict_keyed_with_another_model_or_none_is_refused",
    "M10007": "tests/unit/test_palantir.py::test_palantir_expects_opus_5_6_the_model_the_elrond_agents_are_pinned_to",
}
