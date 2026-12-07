"""PRB3 (#1806): the reassertion of a probation's ports rule, the VM out of its quarantine. Its put-back never
takes off a rule it placed (a later placement's write raising, or reading back wrong): each stays placed and
named by the state, the alert names the placement missing, once; the lift's rollback, the VM still in its
quarantine, keeps taking off what it wrote (§7.5). A rule `held` (a put-back refused, the rule left) is read
again like a placed one: gone, said. Only a lift known as one (its state `pending`) takes off what it wrote:
a state unreadable or gone is read as a put-back. M2006–M2009, M2048, M2049, measured by
tests/unit/test_probation_ports.py."""
RULE = "glorfindel/providers/azure/probation_rule.py"
REASSERT = "glorfindel/reassert_probation.py"
_P = "tests/unit/test_probation_ports.py"

MUTANTS = [
    ("M2006", "the reassertion's put-back rolled back like a lift: the rule placed on the first card taken off "
              "again when the second fails, its administration ports open from the Internet (PRB3)", RULE,
     "        lifted = self._probation_lifted(resource_id)\n", "        lifted = False\n"),
    ("M2007", "the lift's rollback skipped as well: a held lift, the VM in its quarantine, leaves the rule "
              "written on the first card (PRB3, §7.5)", RULE,
     '        return (probation.load(resource_id) or {}).get("status") != "pending"\n',
     '        return True\n'),
    ("M2008", "a rule held by a put-back refused never read again: gone, nothing said until the probation's "
              "end (PRB3)", REASSERT,
     '_READ = ("placed", "held")\n', '_READ = ("placed",)\n'),
    ("M2009", "the put-back refused said, its mark not set: the held rule read again says the same "
              "disappearance a second time (PRB3)", REASSERT,
     "        _said(rid, state, now)                               # PRB3: its rule held, read again — said once\n",
     ""),
    ("M2048", "a placement whose write fails not named: the alert never says which placement is missing "
              "(PRB3)", RULE,
     "f\"{p['nsg_rg']}/{p['nsg_name']}: the rule cannot be \"\n", "f\"the rule cannot be \"\n"),
    ("M2049", "a put-back whose state is unreadable or gone at its rollback read as a lift: the rule placed on "
              "the first card taken off again, its administration ports open from the Internet (PRB3 r1)", RULE,
     '        return (probation.load(resource_id) or {}).get("status") != "pending"\n',
     '        return (probation.load(resource_id) or {}).get("status") == "active"\n'),
]
TESTS = {m[0]: _P for m in MUTANTS}
