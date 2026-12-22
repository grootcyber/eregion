"""WHO6 (#2158): a card of the control plane names a principal that restores (GLORFINDEL_RESTORE_PRINCIPALS, by its
object id, the neutralization's reading), as it names an injector or an operator. M7091: the list never read — the
caller a bare id again, as on the bench of 21/12; M7092: the injector read before the restore — an id both lists name
an exercise, and the T0's guard's injector; M7093: the restore read before Glorfindel — the console's pair, in both
GLORFINDEL_SERVICE_PRINCIPALS and the restore's list, no longer Glorfindel's identity.
Measured by tests/unit/test_who_injector.py (its section WHO6)."""
CW = "glorfindel/caller_who.py"
_W = "tests/unit/test_who_injector.py::"

MUTANTS = [
    ("M7091", "the restore's list never read: a principal that restores a bare id (WHO6)", CW,
     "    return bool(key) and key in restore_principals()\n",
     "    return False\n"),
    ("M7092", "the injector read before the restore: an id both lists name makes an exercise (WHO6)", CW,
     "    if _restores(oid):\n        return KNOWN_RESTORE, None\n"
     "    made = _injector(oid, app)\n    if made:\n        return KNOWN_INJECTOR, made\n",
     "    made = _injector(oid, app)\n    if made:\n        return KNOWN_INJECTOR, made\n"
     "    if _restores(oid):\n        return KNOWN_RESTORE, None\n"),
    ("M7093", "the restore read before Glorfindel: the console's pair no longer Glorfindel's identity (WHO6)", CW,
     "    if glorfindel_mark or seen & (configured_ids() | service_principals()):\n",
     "    if _restores(oid):\n        return KNOWN_RESTORE, None\n"
     "    if glorfindel_mark or seen & (configured_ids() | service_principals()):\n"),
]

TESTS = {
    "M7091": _W + "test_a_principal_that_restores_is_named_by_its_object_id",
    "M7092": _W + "test_a_principal_that_restores_and_is_listed_an_injector_is_never_an_exercise",
    "M7093": _W + "test_glorfindel_then_the_operator_then_the_restore",
}
