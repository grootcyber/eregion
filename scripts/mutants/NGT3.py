"""NGT3 (#2107): the night's pass waits for its subagents — claude -p stops its background tasks 10 min after
the last turn unless CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0; the wait stays bounded by TimeoutStartSec
(scripts/night/eregion-night.service; docs/sessions.md, « La nuit »). M1750–M1753.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
SERVICE = "scripts/night/eregion-night.service"
TN = "tests/unit/test_night_unit.py::"
WAIT = "Environment=CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0\n"
TEST = TN + "test_the_rendered_service_waits_for_its_subagents_and_stays_bounded_in_time"

MUTANTS = [
    ("M1750", "the wait's line removed: claude -p stops the pass's subagents 10 min after its last turn, the "
     "night's lots opened and never worked (NGT3)", SERVICE, WAIT, ""),
    ("M1751", "the ceiling back at ten minutes: the same cut, said by a value (NGT3)", SERVICE,
     WAIT, "Environment=CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=600000\n"),
    ("M1752", "the wait's line in [Unit], where systemd ignores an Environment: the pass cut as without it "
     "(NGT3)", SERVICE,
     (WAIT, "After=network-online.target\n\n[Service]\n"),
     ("", "After=network-online.target\n" + WAIT + "\n[Service]\n")),
    ("M1753", "the pass's time bound removed: a wait without a ceiling and a pass without an end (NGT3)", SERVICE,
     "TimeoutStartSec=5h\n", ""),
]
TESTS = {
    "M1750": TEST,
    "M1751": TEST,
    "M1752": TEST,
    "M1753": TEST,
}
