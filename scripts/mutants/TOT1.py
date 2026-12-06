"""TOT1 (#685): a restore from a button needs the VM's name typed and the operator's one-time code, checked by the
restore executor alone (glorfindel/restore_code.py: the window of steps, the name at the byte, single use, the
locks per VM, for all and for a day, no secret, a secret others may read, the step written before the restore;
glorfindel/restore_executor.py: the card's VM, never the name typed, as what the name is checked against) —
M4686–M4695, measured by tests/unit/test_restore_code.py and tests/unit/test_restore_executor.py. AL1 for the
executor (glorfindel/providers/azure/own_restore.py): its writes in the Activity Log set aside only for a
declared operation, on the approved VM, in its window, under a receipt signed by its pinned key — M1840–M1843,
measured by tests/unit/test_own_restore.py. The host (infra/glorfindel-host/deploy.sh, TOT1 r1): the executor
started only with its flag on and the host's rule seen laid, stopped at a deployment when its flag is off —
M1850–M1852, measured by tests/unit/test_host_notoken.py."""
RC = "glorfindel/restore_code.py"
EX = "glorfindel/restore_executor.py"
OWN = "glorfindel/providers/azure/own_restore.py"
_RC = "tests/unit/test_restore_code.py"
_EX = "tests/unit/test_restore_executor.py"
_OWN = "tests/unit/test_own_restore.py"
DEPLOY = "infra/glorfindel-host/deploy.sh"
_HOST = "tests/unit/test_host_notoken.py"

MUTANTS = [
    ("M4686", "a code of the next step taken: the window runs ahead of the executor's clock (TOT1)", RC,
     "    for step in range(now - STEPS_BACK, now + 1):\n",
     "    for step in range(now - STEPS_BACK, now + 2):\n"),
    ("M4687", "the VM's name compared without its case nor its spaces: another spelling than the card's taken "
              "(TOT1)", RC,
     "    if typed_vm != vm:\n        return rq.Refused(\"name_mismatch\")\n",
     "    if typed_vm.strip().lower() != vm.lower():\n        return rq.Refused(\"name_mismatch\")\n"),
    ("M4688", "a code replayed within its step taken a second time: single use lost (TOT1)", RC,
     "        if step <= state[\"last_step\"]:\n", "        if step < state[\"last_step\"]:\n"),
    ("M4689", "one wrong code more before a VM's restore locks (TOT1)", RC,
     "    if len(mine) >= VM_FAILS:\n", "    if len(mine) > VM_FAILS:\n"),
    ("M4690", "one wrong code more before every restore from a button locks: codes sprayed across VMs (TOT1)", RC,
     "    if len(recent) >= GLOBAL_FAILS:\n", "    if len(recent) > GLOBAL_FAILS:\n"),
    ("M4691", "the day's lock never set at its count: wrong codes spread over a day never lock until a new secret "
              "(TOT1)", RC,
     "    if len(state[\"fails\"]) >= HARD_FAILS:\n", "    if len(state[\"fails\"]) > HARD_FAILS:\n"),
    ("M4692", "no secret drawn reads as no second factor to ask: every restore from a button taken (TOT1)", RC,
     "    except Unavailable as e:\n        return rq.Refused(\"second_factor\", f\"{rq.REFUSALS['second_factor']} "
     "({e})\")\n",
     "    except Unavailable:\n        return None\n"),
    ("M4693", "a secret its group may read used: another user of the host could make the codes (TOT1)", RC,
     "        if st.st_mode & 0o077:\n            raise Unavailable(f\"{what} is readable by others",
     "        if st.st_mode & 0o007:\n            raise Unavailable(f\"{what} is readable by others"),
    ("M4694", "the step taken not written before the restore: a code that could be played twice after a restart "
              "(TOT1)", RC,
     "        state[\"last_step\"] = step\n        write_state(state, where)\n",
     "        state[\"last_step\"] = step\n        try:\n            write_state(state, where)\n"
     "        except Unavailable:\n            pass\n"),
    ("M4695", "the name typed checked against itself, never the card's VM: any name restores (TOT1)", EX,
     "    return restore_code.check(req.typed_vm, req.code, _vm(req.resource_id), now.timestamp())\n",
     "    return restore_code.check(req.typed_vm, req.code, req.typed_vm, now.timestamp())\n"),
    ("M1840", "the VM's own write read as an operation of the restore: set aside on the approved VM (TOT1, AL1)",
     OWN,
     "_DECLARED = frozenset(r.lower() for r in RESTORE_EXECUTOR_RIGHTS)\n",
     "_DECLARED = frozenset(r.lower() for r in RESTORE_EXECUTOR_RIGHTS) | {\"microsoft.compute/virtualmachines/write\"}\n"),
    ("M1841", "the executor's write on another VM set aside under any approved restore (TOT1, AL1)", OWN,
     "    mine = [(lo, hi) for v, lo, hi in restores if v == vm]\n",
     "    mine = [(lo, hi) for v, lo, hi in restores]\n"),
    ("M1842", "the executor's write on the approved VM set aside at any time, out of its window (TOT1, AL1)", OWN,
     "    if not any(lo <= at <= hi for lo, hi in mine):\n", "    if False:\n"),
    ("M1843", "a receipt believed without its signature: one written by another hand sets the executor's writes "
              "aside (TOT1, AL1)", OWN,
     "            doc, _ = rq.receipt_said(service, request, root=root, public=public)\n",
     "            doc, _ = rq.receipt_said(service, request, root=root, public=None)\n"),
    ("M1850", "the restore executor started with its flag off: make imladris-restore-start never turns it off, a "
              "deployment starts it again, and it loops on its own refusal (TOT1 r1)", DEPLOY,
     "  restore_flag || { restore_stop;", "  true || { restore_stop;"),
    ("M1851", "the restore executor started without the host's rule seen laid: the token point within its reach "
              "(TOT1 r1, IR1cj)", DEPLOY,
     '  "$NOTOKEN" check || {', '  true || {'),
    ("M1852", "a deployment with the flag off leaves the restore executor as it was: one looping on its refusal, "
              "not \"running\", never stopped (TOT1 r1)", DEPLOY,
     "  if ! restore_flag; then\n", "  if false; then\n"),
]
TESTS = {**{f"M{n}": _RC for n in range(4686, 4695)}, "M4695": _EX,
         **{f"M{n}": _OWN for n in range(1840, 1844)}, **{f"M{n}": _HOST for n in range(1850, 1853)}}
