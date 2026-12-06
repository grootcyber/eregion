"""TOT1c (#1792): the restore from a button, hardened. The restore requests read by their writer and the
executor only — the watch and the console mask restore/ with an empty tmpfs, made before compose (docker-compose.yml,
Makefile, infra/glorfindel-host/deploy.sh) — M1871–M1873 and M1878, measured by tests/unit/test_runs_mounts.py.
A code already used refused and never counted, the locks whole beside it (glorfindel/restore_code.py) — M1874,
M1875, measured by tests/unit/test_restore_code.py. The « received » receipt written once the signature holds,
naming the VM (glorfindel/restore_executor.py) — M1876, M1877, measured by tests/unit/test_restore_executor.py;
a stop between the nonce's claim and « received » said interrupted, never replayed — M1907, same tests; a nonce
this process claimed itself stays replayed, its card raised — M1908, same tests. The points
compose masks made by the migration of runs/, from the release's tree, so that an older installed deploy.sh (the
CD of Imladris) still starts the release (eregion_core/runs_layout.py) — M1859, measured by
tests/unit/test_runs_layout.py and tests/unit/test_host_deploy.py."""
COMPOSE = "docker-compose.yml"
MAKEFILE = "Makefile"
DEPLOY = "infra/glorfindel-host/deploy.sh"
RC = "glorfindel/restore_code.py"
EX = "glorfindel/restore_executor.py"
LAYOUT = "eregion_core/runs_layout.py"
_MOUNTS = "tests/unit/test_runs_mounts.py"
_RC = "tests/unit/test_restore_code.py"
_EX = "tests/unit/test_restore_executor.py"
_LAYOUT = "tests/unit/test_runs_layout.py tests/unit/test_host_deploy.py"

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
     "        req = data = None\n        try:\n            try:\n                data = aq.read_request(path)\n",
     "        req = data = None\n        self._receipt(service, request_id, \"received\", now=now)\n"
     "        try:\n            try:\n                data = aq.read_request(path)\n"),
    ("M1877", "« received » names no VM nor card: a stop after it says a restore of nothing (TOT1c)", EX,
     "            self._receipt(service, request_id, \"received\", request=req, now=now)\n",
     "            self._receipt(service, request_id, \"received\", now=now)\n"),
    ("M1878", "the watch by hand sees the console's restore requests: no mask on the workstation (TOT1c)",
     MAKEFILE,
     "$(GLORFINDEL_VOLS) --tmpfs /app/runs/console/restore:mode=0500 $(GLORFINDEL_STATE)",
     "$(GLORFINDEL_VOLS) $(GLORFINDEL_STATE)"),
    ("M1859", "the migration never makes the points compose masks: an older installed deploy.sh starts no "
              "watch (TOT1c)", LAYOUT,
     "    for w, sub in MASKED:   # TOT1c: the points masked at another service, made before compose (never on "
     "Orodruin)\n        if w in writers and not os.path.lexists(dir_of(w, root) / sub):\n"
     "            (dir_of(w, root) / sub).mkdir()\n", ""),
    ("M1907", "a stop between the nonce's claim and « received » said replayed, a critical card (TOT1c)", EX,
     "            cut = self._cut_before_received(service, request_id, data, now) if r.code == \"replayed\" "
     "else None\n",
     "            cut = None\n"),
    ("M1908", "a copy under another name judged first, the request said interrupted: no card « someone replays » "
              "(TOT1c)", EX,
     "        if doc.get(\"id\") != request_id or request_id in self._claimed:\n",
     "        if doc.get(\"id\") != request_id:\n"),
]
TESTS = {"M1871": _MOUNTS, "M1872": _MOUNTS, "M1873": _MOUNTS, "M1878": _MOUNTS,
         "M1874": _RC, "M1875": _RC, "M1876": _EX, "M1877": _EX,
         "M1859": _LAYOUT, "M1907": _EX, "M1908": _EX}
