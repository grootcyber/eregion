"""ISO23b (#1833, LEV3 changed, Q33 B of 07/12): the lift of a VM PROVEN deleted (ISO23's proof, its own read
answering not found) opens no probation, by every path of the one lift rule (`human_lift.plan`: the CLI's
release and reset, the queue's); the receipt, the card and the CLI say « VM deleted: no probation ». And the
reviews of ISO22b: `left` listed by a partial release (the CLI's), the reset's receipt carrying the lift's
words. M2565 (the proof not read), M2566 (read, the probation kept), M2567 (the card silent), M2568 (the CLI's
partial release silent on `left`), M2569 (the queue's reset receipt silent)."""
HL = "glorfindel/human_lift.py"
_T = "tests/unit/test_gone_vm_no_probation.py"

MUTANTS = [
    ("M2565", "the deletion not read before the plan: a VM proven deleted lifted into probation for 24 h, its "
              "ports rule not placed, and a VM created again under the same id inherits it (ISO23b)", HL,
     "    if _is_gone(connector, resource_id):\n        return _gone(resource_id)\n",
     "    if False:\n        return _gone(resource_id)\n"),
    ("M2566", "the deletion read, the probation kept: « VM deleted » said, a probation opened all the same "
              "(ISO23b)", HL,
     "    return {\"restore\": \"gone\", \"probation\": False,",
     "    return {\"restore\": \"gone\", \"probation\": True,"),
    ("M2567", "the card of a VM gone silent on what its lift will do: no « VM deleted: no probation » before the "
              "gesture (ISO23b)", "glorfindel/reassert_gone.py",
     "{GONE_SAID}: the lift reads the \"",
     "the lift reads the \""),
    ("M2568", "a partial release of the CLI silent on the rules a deleted VM's release left (`left`): only "
              "`failed` listed (ISO23b, the r2 of ISO22b)", "glorfindel/cli.py",
     " + result.get(\"older_left\", []) + result.get(\"left\", []):",
     " + result.get(\"older_left\", []):"),
    ("M2569", "the queue's reset receipt without the lift's words: a reset of a VM proven deleted from the "
              "console never says « VM deleted: no probation » (ISO23b)", "glorfindel/queue_watch.py",
     "return \"done\", {\"status\": \"clean\", **said}, None, \"\"",      # re-homed by ISO23d (`said`)
     "return \"done\", {\"status\": \"clean\", **{k: v for k, v in said.items() if k != \"lift\"}}, None, \"\""),
]
TESTS = {"M2565": _T, "M2566": _T, "M2567": f"{_T} -k card", "M2568": f"{_T} -k partial",
         "M2569": f"{_T} -k queue_reset"}
