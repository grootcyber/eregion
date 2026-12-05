"""ISO23 (#1728): the card of a VM gone gives a gesture that works — `glorfindel release … --yes` and the
queue's release reach `release_isolation` for a VM proven gone (its own GET, 404), never on a 403 or a 429;
the queue's check says the VM no longer exists. M417–M421, measured by tests/unit/test_gone_vm_release.py."""
GESTURES = "glorfindel/gestures.py"
APPROVAL = "glorfindel/approval.py"
_T = "tests/unit/test_gone_vm_release.py"

_GONE = "        if _is_gone(connector, resource_id):      # its own GET, 404: proven gone, nothing else\n"

MUTANTS = [
    ("M417", "the check of a VM gone raises as before: the card's `glorfindel release … --yes` fails on a "
             "(ResourceNotFound), the queue answers failed, the card stays, its gesture failing (ISO23)", GESTURES,
     _GONE + "            return True\n",
     "        if False:\n            return True\n"),
    ("M418", "any failed check read as a VM gone: a 403 or a 429 on the VM's GET lifts a VM that may well be "
             "there, on a guess (ISO23, A0)", GESTURES,
     _GONE,
     "        if True:\n"),
    ("M419", "a VM's GET that could not conclude (a 429, a 403: None) read as gone: the release goes on, the "
             "VM perhaps still there (ISO23, A0)", GESTURES,
     _GONE,
     "        if connector.vm_gone(resource_id) is not False:\n"),
    ("M420", "a VM gone read as nothing to release: its state cleared, « No active isolation », its rules left "
             "on the NSGs it left — the card closed on a lie (ISO23)", GESTURES,
     _GONE + "            return True\n",
     _GONE + "            from glorfindel.actions import _clear_isolation_state\n"
     "            _clear_isolation_state(resource_id)\n"
     "            return False\n"),
    ("M421", "the queue's check of a release on a VM gone raw: its receipt and its card say « vérification "
             "impossible : (ResourceNotFound) … », never that the VM no longer exists (ISO23)", APPROVAL,
     "            verification = checked(connector, resource_id, lambda: connector.verify_release(resource_id))\n",
     "            verification = connector.verify_release(resource_id)\n"),
]
TESTS = {"M417": _T, "M418": _T, "M419": _T, "M420": _T, "M421": _T}
