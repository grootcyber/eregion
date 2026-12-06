"""TOT1c (#1792): the restore from a button, hardened. The restore requests read by their writer and the
executor only — the watch and the console mask restore/ with an empty tmpfs, made before compose (docker-compose.yml,
Makefile, infra/glorfindel-host/deploy.sh) — M1871–M1873 and M1878, measured by tests/unit/test_runs_mounts.py.
A code already used refused and never counted, the locks whole beside it (glorfindel/restore_code.py) — M1874,
M1875, measured by tests/unit/test_restore_code.py. The « received » receipt written once the signature holds,
naming the VM (glorfindel/restore_executor.py) — M1876, M1877, measured by tests/unit/test_restore_executor.py."""
COMPOSE = "docker-compose.yml"
MAKEFILE = "Makefile"
DEPLOY = "infra/glorfindel-host/deploy.sh"
RC = "glorfindel/restore_code.py"
EX = "glorfindel/restore_executor.py"
_MOUNTS = "tests/unit/test_runs_mounts.py"
_RC = "tests/unit/test_restore_code.py"
_EX = "tests/unit/test_restore_executor.py"

MUTANTS = [
    ("M1871", "the console sees the bot's restore requests: a code typed in the bot read by another service "
              "(TOT1c)", COMPOSE,
     "un tmpfs vide masque son restore/.\n      - /app/runs/bot/restore:mode=0500\n",
     "un tmpfs vide masque son restore/.\n"),
    ("M1872", "the watch sees the console's restore requests: the code typed there read by another service "
              "(TOT1c)", COMPOSE,
     "      - /app/runs/console/restore:mode=0500\n", ""),
    ("M1873", "Imladris never makes the restore directories before compose: the mask's point missing on a "
              "read-only mount (TOT1c)", DEPLOY,
     "    mkdir -p runs/console/restore runs/bot/restore\n", ""),
    ("M1874", "a code already used counted as a wrong one: replays lock the operator out (TOT1c)", RC,
     "            return rq.Refused(\"code_used\")   # TOT1c",
     "            return _failed(state, vm, at, \"code_used\", rq.REFUSALS[\"code_used\"], where)   # TOT1c"),
    ("M1875", "a code already used clears the wrong ones counted: replays between wrong codes never lock "
              "(TOT1c)", RC,
     "            return rq.Refused(\"code_used\")   # TOT1c",
     "            state[\"fails\"] = []\n            write_state(state, where)\n"
     "            return rq.Refused(\"code_used\")   # TOT1c"),
    ("M1876", "« received » written before the request is read: a file nobody signed leaves a receipt (TOT1c)",
     EX,
     "        req = None\n        try:\n            try:\n                data = aq.read_request(path)\n",
     "        req = None\n        self._receipt(service, request_id, \"received\", now=now)\n"
     "        try:\n            try:\n                data = aq.read_request(path)\n"),
    ("M1877", "« received » names no VM nor card: a stop after it says a restore of nothing (TOT1c)", EX,
     "            self._receipt(service, request_id, \"received\", request=req, now=now)\n",
     "            self._receipt(service, request_id, \"received\", now=now)\n"),
    ("M1878", "the watch by hand sees the console's restore requests: no mask on the workstation (TOT1c)",
     MAKEFILE,
     "$(GLORFINDEL_VOLS) --tmpfs /app/runs/console/restore:mode=0500 $(GLORFINDEL_STATE)",
     "$(GLORFINDEL_VOLS) $(GLORFINDEL_STATE)"),
]
TESTS = {"M1871": _MOUNTS, "M1872": _MOUNTS, "M1873": _MOUNTS, "M1878": _MOUNTS,
         "M1874": _RC, "M1875": _RC, "M1876": _EX, "M1877": _EX}
