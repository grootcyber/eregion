"""ENG1o (#1954): the lots' workshop in English — `scripts/{notify_discord,agents_discord,roadmap_discord,
release,manuel,pip_audit_issues,review_verdict}.py`; S14 from 376 to 87. Each mutant takes back what a text
read by code keeps, in French or in both languages: the pip-audit issue's title, its key to the open issues,
changed (M6063); an acceptance said in French before ENG1o read as none (M6064); a review verdict published in
French no longer read by `check` (M6065); the English quotes dotted by the strict filter (M6066); the heading
of ROADMAP.md's releases read in English (M6067); the version's ROADMAP line written in English, which
#roadmap no longer reads (M6068); #roadmap's message titled in French doubled (M6069); a release's marker
« (REL1) : » of before ENG1o no longer read (M6070); its ping's French title left on #agents (M6071); the gate
said in English in the version's pull request, whose body stays French (M6072). M6063–M6072.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
PIP = "scripts/pip_audit_issues.py"
REVIEW = "scripts/review_verdict.py"
NOTIFY = "scripts/notify_discord.py"
ROADMAP = "scripts/roadmap_discord.py"
RELEASE = "scripts/release.py"

MUTANTS = [
    ("M6063", "the pip-audit issue's title in other words: every open issue unmatched, opened again (ENG1o)", PIP,
     '    return f"pip-audit · {adv.package} · {adv.primary}"\n',
     '    return f"pip-audit: {adv.package} · {adv.primary}"\n'),
    ("M6064", "an acceptance said in French before ENG1o read as none: its issue reopened as withdrawn (ENG1o)", PIP,
     "    return ACCEPTED_SAID in text or ACCEPTED_SAID_BEFORE in text\n",
     "    return ACCEPTED_SAID in text\n"),
    ("M6065", "check reads a verdict under its English heading only: one published in French before ENG1o no "
     "longer lets the merge through (ENG1o)", REVIEW,
     '        for raw in MARKER.findall(str(c.get("body") or "")):\n',
     '        for raw in MARKER.findall(str(c.get("body") or "")) if "review —" in str(c.get("body")) else []:\n'),
    ("M6066", "the strict filter dots the English quotes: an English message comes out « ·…· » (ENG1o)", NOTIFY,
     """    return re.sub(r"[^\\w .,:;!?'’«»“”/=+-]|_", "·", "" if text is None else str(text))\n""",
     """    return re.sub(r"[^\\w .,:;!?'’«»/=+-]|_", "·", "" if text is None else str(text))\n"""),
    ("M6067", "#roadmap looks for the releases' heading in English: ROADMAP.md's French table never found "
     "(ENG1o)", ROADMAP,
     'RELEASES_HEADING = "### Les prochaines releases"\n',
     'RELEASES_HEADING = "### The next releases"\n'),
    ("M6068", "make release writes the version's ROADMAP line in English: the state #roadmap reads is gone "
     "(ENG1o)", RELEASE,
     '            lines[i] = "|" + "|".join(cells[:3] + [" brouillon "]) + "|"\n',
     '            lines[i] = "|" + "|".join(cells[:3] + [" to publish "]) + "|"\n'),
    ("M6069", "#roadmap's message titled in French before ENG1o not found: a second message posted beside it "
     "(ENG1o)", ROADMAP,
     "title.startswith((TITLE, TITLE_BEFORE))", "title.startswith(TITLE)"),
    ("M6070", "the release marker read in English only: a draft made before ENG1o, « (REL1) : », leaves its ping "
     "and line on #agents (ENG1o)", NOTIFY,
     r'''re.search(r"<!-- #agents \(REL1\) ?: ping=''', r'''re.search(r"<!-- #agents \(REL1\): ping='''),
    ("M6071", "a draft's ping and line read in English only: those written in French before ENG1o stay on "
     "#agents (ENG1o)", NOTIFY,
     "    return release_waiting(tag), RELEASE_WAITING_BEFORE.format(tag=tag)\n",
     "    return release_waiting(tag), release_waiting(tag)\n"),
    ("M6072", "the gate said in English in the version's pull request, whose title and body stay French "
     "(ENG1o)", RELEASE,
     '            f"{GATE_SAID}\\n\\n"\n', '            f"{GATE_TOLD}\\n\\n"\n'),
]
_RV = "tests/unit/test_release.py::"
_DRAFT_BEFORE = _RV + "test_a_draft_announced_in_french_before_eng1o_still_goes_when_published"
TESTS = {
    "M6063": "tests/unit/test_pip_audit_issues.py::test_a_known_advisory_opens_one_issue_then_none",
    "M6064": "tests/unit/test_pip_audit_issues.py::test_an_acceptance_said_in_french_before_eng1o_is_still_read",
    "M6065": "tests/unit/test_review_verdict.py::test_a_verdict_published_in_french_before_eng1o_is_still_read",
    "M6066": "tests/unit/test_notify_discord.py::test_the_strict_filter_keeps_english_quotes_as_it_keeps_french_ones",
    "M6067": "tests/unit/test_roadmap_discord.py::"
             "test_the_releases_block_shows_the_last_published_then_the_roadmaps_lines",
    "M6068": _RV + "test_release_sets_its_versions_line_to_draft_in_the_roadmap",
    "M6069": "tests/unit/test_roadmap_discord.py::"
             "test_the_message_titled_in_french_before_eng1o_is_rewritten_not_doubled",
    "M6070": _DRAFT_BEFORE,
    "M6071": _DRAFT_BEFORE,
    "M6072": _RV + "test_the_version_s_pull_request_says_the_gate_runs_on_it_and_must_be_green",
}
