"""ISO23c (#1853, the review of ISO23b): the lift of a deleted VM says what a VM created again under its id
inherits — its suspended probation, if it has one (LEV4 §6.5), never « starts without one » then; the proof of
a deletion is read in the watch's subscription only (another subscription's id is refused, never « gone »);
`reset --from-azure` reads its plan again under the lock. M5542 (the receipt deaf to the suspension), M5543
(the lift's plan deaf to it), M5544 (the plan of a deleted VM resuming its suspended probation), M5545 (`vm_gone`
outside the subscription guard), M5546 (`reset --from-azure` without `again`). The review r1: M5560 (the reset's
verdict no longer the release's: `left` counted on a `released`), M5561 (a rule left's gesture cut off the
console's line), M5562 (a held lift's reason cut at its own « — » on the page). The review r2: M5585 (the
queue's reset with rules left said « clean » again). The review r3: M5586 (the bench's history
blind to `released_left`: the quarantine left open, « no lift found »)."""
HL = "glorfindel/human_lift.py"
_T = "tests/unit/test_gone_vm_recreated.py"
_C = "tests/unit/test_lift_receipt_console.py"
_B = "tests/unit/test_bench_snapshot.py"

MUTANTS = [
    ("M5542", "a VM created again under a deleted VM's id said to start without probation even when the deleted "
              "VM's probation is suspended — it takes that probation up at its next lift (ISO23c)", HL,
     "    if not (_suspended(resource_id) if suspended is None else suspended):\n",
     "    if True:\n"),
    ("M5543", "the lift of a deleted VM deaf to its suspended probation: its receipt says « starts without one » "
              "and gives no way out (`glorfindel probation end`) (ISO23c)", HL,
     "    why = _suspended(resource_id)\n",
     "    why = \"\"\n"),
    ("M5544", "the lift of a deleted VM resuming its suspended probation: a probation opened on a VM proven "
              "deleted, nothing to watch (ISO23c)", HL,
     "    return {\"restore\": \"gone\", \"probation\": False,",
     "    return {\"restore\": \"gone\", \"probation\": bool(why),"),
    ("M5545", "`vm_gone` outside the subscription guard: a VM of another subscription, its homonym missing in "
              "the watch's, read « deleted » — the plan and the receipt said « VM deleted: no probation » (the "
              "lift itself was refused), and the reassertion could open a `vm_gone` card for it (ISO23c)",
     "glorfindel/providers/azure/connector.py",
     "AzureConnector.vm_gone = _same_subscription(AzureConnector.vm_gone)",
     "AzureConnector.vm_gone = AzureConnector.vm_gone"),
    ("M5546", "`reset --from-azure` on its first plan: a VM created again between the plan and the gesture "
              "lifted on the plan of a deleted one, without probation (ISO23c)", "glorfindel/cli.py",
     "again=(lambda: plan(connector, resource_id)) if lifts else None)",
     "again=None)"),
    ("M5560", "the reset of a deleted VM released with rules left (Azure's refusal) counts them as leftovers: "
              "« Reset incomplete », the queue's card never settled, while its state is cleared and a reset run "
              "again says « Nothing to reset » — the reset's verdict no longer the release's (Q31 A, ISO23c r1)",
     "glorfindel/gestures.py",
     "        leftovers += r.get(\"failed\", []) + (rules if r.get(\"status\") != \"released\" else [])\n",
     "        leftovers += r.get(\"failed\", []) + rules\n"),
    ("M5561", "a rule left said on the console cut at its end: the command that takes it off lost (ISO23c r1)",
     "eregion_console/lift_view.py",
     "    at = line.rfind(_GESTURE)\n",
     "    at = -1\n"),
    ("M5562", "the page cuts any failed lift's reason at its first « — » when lines follow: a held lift's "
              "reason loses its end, the gesture (ISO23c r1)", "eregion_console/static/glorfindel.js",
     "/^(?:released in part|reset incomplete)[^—]*(?= — )/",
     "/^[^—]*(?= — )/"),
    ("M5585", "the queue's reset of a deleted VM released with rules left says « clean » again: the receipt, the "
              "bot's Revert and the feed say clean while rules stay on the NSG (ISO23c r2, finding 1)",
     "glorfindel/queue_watch.py",
     "            return \"done\", {\"status\": \"released_left\", **",
     "            return \"done\", {\"status\": \"clean\", **"),
    ("M5586", "the bench's history blind to a reset noted `released_left`: the quarantine of a deleted VM stays "
              "open, a point taken after the lift refused « no lift found », the bench stuck on the name "
              "(ISO23c r3, finding 1)", "scripts/bench_history.py",
     '          "released_left")      # a reset done, its deleted VM\'s rules said (ISO23c r3, Q31 A)\n',
     "          )\n"),
]
TESTS = {"M5542": f"{_T} -k suspended", "M5543": f"{_T} -k suspended",
         "M5544": f"{_T} -k never_resumes", "M5545": f"{_T} -k another_subscription",
         "M5546": f"{_T} -k reset_from_azure", "M5560": f"{_T} -k released_with_rules_left",
         "M5561": f"{_C} -k gesture_whole", "M5562": f"{_C} -k held", "M5585": f"{_T} -k released_with_rules_left",
         "M5586": f"{_B} -k deleted_vm_with_rules_left"}
