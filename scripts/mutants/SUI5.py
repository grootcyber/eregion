"""SUI5 (#2164): the follow-ups of QUN1, G′ and Red Driver — GLORFINDEL_RESTORE_PRINCIPALS written by `--add` on an
Imladris in place (`make imladris-env-restore-principals`), its value the one make imladris-env writes, nothing more
checked.

M7896: `ADDABLE` without the variable — refused by `--add`, written by hand again.
M7897: the variable checked as the injector's identity (object ids only) — `--add` refusing what make imladris-env
writes: it would decide what the operator decides.
M7898: the make target writes the injector's line instead of the restore principals'.

QUN1's two fixes already had their mutant (M3649, M3696, SUI1; M3537–M3539, SUI3): none here.
M7896–M7898, the lot's whole range."""
HOST_ENV = "infra/glorfindel-host/host_env.py"
MAKEFILE = "Makefile"
_T = "tests/unit/test_glorfindel_host.py::"
_WRITES = f"{_T}test_add_writes_the_restore_principals_as_make_imladris_env_would"

MUTANTS = [
    ("M7896", "--add refuses GLORFINDEL_RESTORE_PRINCIPALS: on an Imladris in place, written by hand again (SUI5)",
     HOST_ENV,
     "ADDABLE = (INJECTOR, INJECTOR_OBJECT, *STRATUS, RESTORE)\n",
     "ADDABLE = (INJECTOR, INJECTOR_OBJECT, *STRATUS)\n"),
    ("M7897", "--add checks the restore principals as the injector's identity: it refuses what make imladris-env "
     "writes (SUI5)", HOST_ENV,
     "    elif name == RESTORE:                                               # SUI5: as make imladris-env writes it\n",
     "    elif False:\n"),
    ("M7898", "make imladris-env-restore-principals writes the injector's line, not the restore principals' (SUI5)",
     MAKEFILE,
     "\t@.venv/bin/python infra/glorfindel-host/host_env.py --add GLORFINDEL_RESTORE_PRINCIPALS $(HOST_ENV)\n",
     "\t@.venv/bin/python infra/glorfindel-host/host_env.py --add GLORFINDEL_INJECTOR_PRINCIPALS $(HOST_ENV)\n"),
]

TESTS = {
    "M7896": f"{_WRITES}[00000000-0000-0000-0000-0000000000d1]",
    "M7897": f"{_WRITES}[fake-not-an-id]",
    "M7898": f"{_T}test_the_makefile_adds_the_restore_principals_then_checks_the_file",
}
