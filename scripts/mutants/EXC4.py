"""EXC4 (#1634): no VM counted excluded that is not — the Overview counts a VM only when an entry of exceptions[]
takes something from it (a rule applied to every VM, or the posture checks, said apart); an entry that takes
nothing is said an entry without effect. M9873–M9875: every VM an entry names counted excluded again, as before
EXC4; the card of a VM named by an entry without effect greyed as excluded; the posture checks alone counted
« from some » rules applied to every VM. M9886 (the review r1): two VMs of one name on two backends, the backend
of the last one discovered kept — a VM the watch excludes said « entry without effect ». Measured by
tests/unit/test_exclusion_visible.py."""
_EXC = "glorfindel/exclusions.py"
_JS = "eregion_console/static/glorfindel.js"
_CS = "eregion_console/config_state.py"
_T = "tests/unit/test_exclusion_visible.py"

MUTANTS = [
    ("M9873", "every VM an entry of exceptions[] names counted excluded, a name no rule bears or a rule written for "
     "the VM among them: the entry without effect never said (EXC4)", _EXC,
     "    view[\"effect\"] = bool(view[\"all\"] or view[\"rules\"] or view[\"posture\"])\n",
     "    view[\"effect\"] = True\n"),
    ("M9874", "the card of a VM named by an entry without effect greyed as excluded (EXC4)", _JS,
     "${_exclusionTakes(vm_name) ? ' excluded' : ''}\"",
     "${_exclusionOf(vm_name) ? ' excluded' : ''}\""),
    ("M9875", "the posture checks alone counted « from some » rules applied to every VM (EXC4, the review of EXC2)",
     _EXC,
     "\"partial\": sum(1 for v in taken if not v[\"all\"] and v[\"rules\"]),",
     "\"partial\": sum(1 for v in taken if not v[\"all\"]),"),
    ("M9886", "two VMs of one name on two backends: the backend of the last one discovered kept, the other's rule "
     "said not taken — a VM the watch excludes said « entry without effect » (EXC4, r1)", _CS,
     "    return seen.pop() if len(seen) == 1 else \"\"\n",
     "    return ([a.get(\"monitoring_backend\") or \"\" for a in discovered if a.get(\"name\") == name] "
     "or [\"\"])[-1]\n"),
]

TESTS = {m[0]: _T for m in MUTANTS}
