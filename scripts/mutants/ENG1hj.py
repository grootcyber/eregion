"""ENG1h and ENG1j (#1417): compatibility with installed status output and the CD's fallback."""

PREFLIGHT = "scripts/bench_preflight.py"
CD = "infra/glorfindel-host/cd/eregion_cd.py"
_PREFLIGHT_TEST = "tests/unit/test_bench_preflight.py::"
_CD_TEST = "tests/unit/test_host_cd.py::"

MUTANTS = [
    ("M8932", "French deployed reference is no longer recognised (ENG1h)", PREFLIGHT,
     '    labels = ("deployed reference:", "référence déployée :")\n',
     '    labels = ("deployed reference:",)\n'),
    ("M8933", "French running status is no longer recognised (ENG1h)", PREFLIGHT,
     r"(?:running:|tourne :) (\S+)", r"running: (\S+)"),
    ("M8934", "French latest release is no longer recognised (ENG1h)", PREFLIGHT,
     r"(?:latest release:|dernière release :) (\S+)", r"latest release: (\S+)"),
    ("M8935", "the CD fallback still strips English typographic quotes (ENG1h)", CD,
     "’«»“”()/=+-]", "’«»()/=+-]"),
    ("M8936", "the CD fallback accepts mention punctuation (ENG1h)", CD,
     "’«»“”()/=+-]", "’«»“”()/=@+-]"),
]

TESTS = {
    "M8932": _PREFLIGHT_TEST + "test_an_unreadable_deployed_reference_is_reported_once",
    "M8933": _PREFLIGHT_TEST + "test_cd_running_reference_is_read_in_both_languages",
    "M8934": _PREFLIGHT_TEST + "test_cd_latest_release_is_read_in_both_languages",
    "M8935": _CD_TEST + "test_discord_fallback_keeps_typographic_quotes",
    "M8936": _CD_TEST + "test_discord_fallback_still_replaces_disallowed_characters",
}
