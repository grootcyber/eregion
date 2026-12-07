"""ISO23c (#1853, the review of ISO23b): the lift of a deleted VM says what a VM created again under its id
inherits — its suspended probation, if it has one (LEV4 §6.5), never « starts without one » then; the proof of
a deletion is read in the watch's subscription only (another subscription's id is refused, never « gone »);
`reset --from-azure` reads its plan again under the lock. M5542 (the receipt deaf to the suspension), M5543
(the lift's plan deaf to it), M5544 (the plan of a deleted VM resuming its suspended probation), M5545 (`vm_gone`
outside the subscription guard), M5546 (`reset --from-azure` without `again`)."""
HL = "glorfindel/human_lift.py"
_T = "tests/unit/test_gone_vm_recreated.py"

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
              "the watch's, « proven deleted » — lifted without probation (ISO23c)",
     "glorfindel/providers/azure/connector.py",
     "AzureConnector.vm_gone = _same_subscription(AzureConnector.vm_gone)",
     "AzureConnector.vm_gone = AzureConnector.vm_gone"),
    ("M5546", "`reset --from-azure` on its first plan: a VM created again between the plan and the gesture "
              "lifted on the plan of a deleted one, without probation (ISO23c)", "glorfindel/cli.py",
     "again=(lambda: plan(connector, resource_id)) if lifts else None)",
     "again=None)"),
]
TESTS = {"M5542": f"{_T} -k suspended", "M5543": f"{_T} -k suspended",
         "M5544": f"{_T} -k never_resumes", "M5545": f"{_T} -k another_subscription",
         "M5546": f"{_T} -k reset_from_azure"}
