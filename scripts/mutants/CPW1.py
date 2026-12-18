"""CPW1 (#2024): what a card of the control plane says was written — a role assigned, a NSG's rules. The privileged
roles whole (M6132), the body never in the dedup (M6133), a 404 never a name (M6134), the principal never named
from the row's mark (M6135), a source `*` marked open (M6136), no body on lines of several callers (M6137), the
principal's type never guessed (M6138), a privileged role a mark, never the severity (M6139). Each seen by
tests/unit/test_card_wrote.py.
"""
CARD = "glorfindel/card_wrote.py"
RULES = "glorfindel/detection_rules.py"
_T = "tests/unit/test_card_wrote.py::"

MUTANTS = [
    ("M6132", "Owner out of the privileged roles: an Owner given to an unknown principal shown without its mark "
              "(CPW1)", CARD,
     '    "8e3af657-a8ff-443c-a75c-2fe8c4bcb635": "Owner",\n    "b24988ac',
     '    "b24988ac'),
    ("M6133", "the body in the dedup: the same assignment read again with its Accept line ingested late is a "
              "second card (CPW1)", RULES,
     'for k in ("CorrelationId", "OperationNameValue", "_ResourceId"))',
     'for k in ("CorrelationId", "OperationNameValue", "_ResourceId", "WriteRequest", "WriteResponse"))'),
    ("M6134", "a 404 read as a name: a role definition gone said to exist, its name the error's (CPW1)", CARD,
     'ROLE_GONE if status == 404 else f"The role\'s name not read ({why}).")',
     'f"The role\'s name not read ({why}).") if status != 404 else ("RoleDefinitionDoesNotExist", "")'),
    ("M6135", "Glorfindel's mark passed for the principal (the row's, its caller's): every principal named "
              "Glorfindel, an unknown one never said (CPW1)", CARD,
     "known = caller_who.known((key,), False, oid=key)",
     "known = caller_who.known((key,), True, oid=key)"),
    ("M6136", "`*` out of the open sources: a rule open to any source, as Azure writes it, never marked (CPW1)",
     CARD,
     'OPEN_SOURCES = frozenset({"*", "0.0.0.0/0",', 'OPEN_SOURCES = frozenset({"0.0.0.0/0",'),
    ("M6137", "a body read on lines of several callers: another caller's write shown as this one's (CPW1)", CARD,
     '    if _int(row.get("Callers")) > 1:\n        return None, "", [SEVERAL], ""\n', ""),
    ("M6138", "the principal's type guessed: an assignment written without it said to a service principal "
              "(CPW1)", CARD,
     'w["principal_type"] = _clean(props.get("principaltype"), 40)',
     'w["principal_type"] = _clean(props.get("principaltype"), 40) or "ServicePrincipal"'),
    ("M6139", "a privileged role made the severity: an Owner's card critical, the mark an escalation (CPW1)",
     RULES,
     '            "severity": "critical" if grave else "high",',
     '            "severity": "critical" if grave or (wrote or {}).get("privileged") else "high",'),
]
TESTS = {
    "M6132": _T + "test_the_privileged_roles_live_in_one_place",
    "M6133": _T + "test_the_body_is_never_in_the_dedup",
    "M6134": _T + "test_a_role_definition_gone_is_said_never_a_name",
    "M6135": _T + "test_an_unknown_principal_is_said_unknown_even_under_glorfindel_s_mark",
    "M6136": _T + "test_a_rule_open_to_any_source_is_marked",
    "M6137": _T + "test_lines_of_several_callers_carry_no_body",
    "M6138": _T + "test_a_type_not_written_is_said_never_guessed",
    "M6139": _T + "test_a_privileged_role_is_a_mark_never_the_severity",
}
