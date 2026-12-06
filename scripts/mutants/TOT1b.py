"""TOT1b (#685, the r2 review of TOT1): the restore's flag read on Imladris as compose reads it — deploy.sh's
restore_flag on only where the last uncommented line naming the flag is `=1` in a form compose reads alike (measured
form by form), host_env.py --check refusing any other line that names it; at a deployment with the flag off, an executor compose fails
to stop stopped by its container's id; --check reading host.env cut at « \\n » only — M1847–M1849,
M1858, measured by tests/unit/test_host_notoken.py."""
DEPLOY = "infra/glorfindel-host/deploy.sh"
HOST_ENV = "infra/glorfindel-host/host_env.py"
_HOST = "tests/unit/test_host_notoken.py"

MUTANTS = [
    ("M1847", "blanks inside the quotes taken: EREGION_RESTORE_QUEUE=\" 1\" said on while compose hands « 1 » with "
              "its blank, which the executor refuses — it loops (TOT1b)", DEPLOY,
     "(\\\"1\\\"|'1')[[:blank:]]*(#.*)?)\\$\"\n",
     "([\\\"'][[:blank:]]*1[[:blank:]]*[\\\"'])[[:blank:]]*(#.*)?)\\$\"\n"),
    ("M1848", "a flag line written `EREGION_RESTORE_QUEUE: 1` let through --check: compose hands « 1 » to the watch, "
              "the console and the bot, while deploy.sh keeps the executor stopped (TOT1b)", HOST_ENV,
     "\" + RESTORE_FLAG + r\"[^A-Za-z0-9_]*[=:]\")\n",
     "\" + RESTORE_FLAG + r\"[^A-Za-z0-9_]*=\")\n"),
    ("M1849", "compose failing to stop the restore executor at a deployment with its flag off: left running, never "
              "stopped by its container (TOT1b)", DEPLOY,
     "    docker stop $ran >/dev/null 2>&1 || true\n    echo \"⚠ restore ran before the deployment, but",
     "    true\n    echo \"⚠ restore ran before the deployment, but"),
    ("M1858", "host_env.py --check reading host.env with universal newlines: a CR taken for a line's end, which "
              "compose does not take — EREGION_RESTORE_QUEUE=1 then two CR let through while deploy.sh keeps the "
              "executor stopped and compose hands « 1 » (TOT1b r1)", HOST_ENV,
     "restore_flag_problems(Path(dst).read_bytes().decode(\"utf-8\"))",
     "restore_flag_problems(Path(dst).read_text(encoding=\"utf-8\"))"),
]
TESTS = {f"M{n}": _HOST for n in (*range(1847, 1850), 1858)}
