"""SEC-A3d1 (#1392): the audit channel's script stops on each of its controls, saying what it read, without
AUD1's `set -e` before it. Each mutant takes one control's stop back: the message said, the script going on
— a wrong right or a watch not loaded read as a channel that holds. M8876–M8878, measured by
tests/unit/test_bench_audit_channel.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
SH = "infra/terraform/scripts/audit_channel.sh"

_T = "tests/unit/test_bench_audit_channel.py::"

MUTANTS = [
    ("M8876", "the file's rights said wrong, the script going on: audit.log writable by its group read as a channel that holds (SEC-A3d1)",
     SH,
     "not 'root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_FILE_MODE'\" >&2; exit 1; }\n",
     "not 'root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_FILE_MODE'\" >&2; }\n"),
    ("M8877", "the folder's rights said wrong, the script going on: a folder another account writes in passes (SEC-A3d1)",
     SH,
     "not 'root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_DIR_MODE'\" >&2; exit 1; }\n",
     "not 'root:$AUDIT_CHANNEL_GROUP $AUDIT_CHANNEL_DIR_MODE'\" >&2; }\n"),
    ("M8878", "an identity watch not loaded, said, the extension succeeding: a write to an identity file never reaches the table (SEC-A3d1)",
     SH,
     "identity watches loaded, $AUDIT_CHANNEL_WATCHED written\" >&2; exit 1; }\n",
     "identity watches loaded, $AUDIT_CHANNEL_WATCHED written\" >&2; }\n"),
]

TESTS = {
    "M8876": _T + "test_each_control_stops_the_script_with_its_message",
    "M8877": _T + "test_each_control_stops_the_script_with_its_message",
    "M8878": _T + "test_each_control_stops_the_script_with_its_message",
}
