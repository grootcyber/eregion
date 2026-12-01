"""ENG1hb and ENG1jb (#1417): English CD notices and bench output, with decimal points."""

CD = "infra/glorfindel-host/cd/eregion_cd.py"
SHARED = "scripts/bench_shared.py"
PREFLIGHT = "scripts/bench_preflight.py"
READER = "scripts/bench_reader.py"
REPORT = "scripts/bench_report.py"
_CD_TEST = "tests/unit/test_host_cd.py::"
_REPORT_TEST = "tests/unit/test_bench_report.py::"

MUTANTS = [
    ("M8961", "bench durations use a decimal comma again (ENG1jb)", SHARED,
     'else f"{r:.1f}"', 'else f"{r:.1f}".replace(".", ",")'),
    ("M8962", "bench timestamps use a decimal comma again (ENG1jb)", SHARED,
     'f"{out}.{d}" if tenth', 'f"{out},{d}" if tenth'),
    ("M8963", "the CD renders dry-run readiness in French again (ENG1hb)", CD,
     'f"✅ Dry run: {tag} is ready"', 'f"✅ À blanc : {tag} est prête"'),
    ("M8964", "the CD renders reminder status in French again (ENG1hb)", CD,
     'reminders · {pair}: ends on', 'rappels · {pair} : fin le'),
    ("M8965", "preflight renders the deployed reference in French again (ENG1jb)", PREFLIGHT,
     'f"Imladris: deployed {ref.group(2)}{sha}"', 'f"Imladris : {ref.group(2)}{sha} déployée"'),
    ("M8966", "the bench read verification uses French again (ENG1jb)", READER,
     'print("Read: passed")', 'print("lecture : passée")'),
    ("M8967", "report detection uses French again (ENG1jb)", REPORT,
     'fig("detection", "Detection"', 'fig("detection", "Détection"'),
    ("M8968", "the CD renders the agent update reminder in French again (ENG1hb)", CD,
     'f"🔧 CD agent update required ({tag})"', 'f"🔧 Agent de CD à mettre à jour ({tag})"'),
]

TESTS = {
    "M8961": _REPORT_TEST + "test_the_0911_chronology_is_composed_again",
    "M8962": _REPORT_TEST + "test_the_isolation_state_gives_the_tenth_when_h0_still_holds_it",
    "M8963": _CD_TEST + "test_check_verifies_builds_and_preflights_but_never_switches",
    "M8964": "tests/unit/test_console_rotate.py::test_the_token_s_reminders_leave_at_j14_j7_j1_and_on_the_day_once_each",
    "M8965": "tests/unit/test_bench_preflight.py::test_the_deployed_reference_keeps_its_mark",
    "M8966": "tests/unit/test_bench_reader.py::test_verify_one_read_one_write_refused",
    "M8967": _REPORT_TEST + "test_the_0911_chronology_is_composed_again",
    "M8968": _CD_TEST + "test_a_release_with_another_agent_says_to_reinstall_it",
}
