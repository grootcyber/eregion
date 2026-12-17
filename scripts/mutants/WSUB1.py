"""WSUB1 (#2052): the Stratus engine's window on its dedicated subscription read by the watch, the caller checked
— glorfindel/engine_exercise.py, glorfindel/injector_identity.py (the engine's line), glorfindel/caller_who.py
(`refusal`), `_window_source` in glorfindel/agent.py. M3345–M3349, M3095–M3099: the dedicated subscription not
compared (the `and` of the conditions weakened: the caller alone); the injector's line not compared (Orodruin's
operation an exercise in the engine's window, and the engine's in Orodruin's); N8 removed (the bench's own
subscription marked); the variable unset read as any subscription (the safe side inverted); a window without
confinement read as `stratus-subscription`; the row's `SubscriptionId` compared without lower case; the engine's
identity unset read as no refusal; a card of the control plane on a VM read by the engine's reader (Orodruin's
window changes reading); the poller's hour read in place of the row's; a summary card read by its first
operation only.
Measured by tests/unit/test_engine_exercise.py."""
AGENT = "glorfindel/agent.py"
ENG = "glorfindel/engine_exercise.py"
WHO = "glorfindel/caller_who.py"
INJ = "glorfindel/injector_identity.py"
_T = "tests/unit/test_engine_exercise.py"

MUTANTS = [
    ("M3345", "the dedicated subscription not compared: the caller alone (the reader's enrollment left) (WSUB1)",
     ENG,
     "    if sub != cfg.subscription:\n",
     "    if False:\n"),
    ("M3346", "the injector's line not compared: Orodruin's operation an exercise in the engine's window (WSUB1)",
     WHO,
     "    if who.get(\"known\") == KNOWN_INJECTOR and made is not None and made[0] == injector:\n",
     "    if who.get(\"known\") == KNOWN_INJECTOR and made is not None:\n"),
    ("M3347", "N8 removed: the bench's own subscription, or a protected one, marked exercise (WSUB1)", ENG,
     "    if sub in others | {bench}:\n",
     "    if False:\n"),
    ("M3348", "EREGION_STRATUS_SUBSCRIPTION unset read as any subscription: the safe side inverted (WSUB1)", ENG,
     "    if cfg.refusal:\n"
     "        return Source(exercise.REAL, run, injector=ENGINE, why=cfg.refusal)\n"
     "    if sub != cfg.subscription:\n",
     "    if cfg.refusal and cfg.refusal != STRATUS_UNSET:\n"
     "        return Source(exercise.REAL, run, injector=ENGINE, why=cfg.refusal)\n"
     "    cfg = Config(subscription=cfg.subscription or sub, refusal=\"\")\n"
     "    if sub != cfg.subscription:\n"),
    ("M3349", "a window without confinement read as `stratus-subscription` (WSUB1)", ENG,
     "    return (exercise.confinement_of(window) == exercise.STRATUS_SUBSCRIPTION\n",
     "    return (exercise.confinement_of(window) in (exercise.STRATUS_SUBSCRIPTION, \"\")\n"),
    ("M3095", "the row's SubscriptionId compared without lower case: a row in capitals no exercise (WSUB1)", ENG,
     "        found.add(guid(row.get(\"SubscriptionId\")))\n",
     "        found.add(str(row.get(\"SubscriptionId\")).strip())\n"),
    ("M3096", "an injector's identity unset read as no refusal: the card does not say why (WSUB1)", INJ,
     "        refusals[name] = unreadable if refused else \"\" if got else unset\n",
     "        refusals[name] = unreadable if refused else \"\"\n"),
    ("M3097", "a card of the control plane on a VM read by the engine's reader: Orodruin's window lost (WSUB1)",
     AGENT,
     "    if _is_control_plane(signal) and (signal.get(\"context\") or {}).get(\"attribution\") == \"unattributed\":\n",
     "    if _is_control_plane(signal):\n"),
    ("M3098", "the poller's hour read in place of the row's: a late poll leaves the window (WSUB1)", ENG,
     "    at = _when(op.get(\"TimeGenerated\")) or _when(at_default)\n",
     "    at = _when(at_default)\n"),
    ("M3099", "a summary card read by its first operation only: another operation's subscription and hour "
     "unchecked (WSUB1)", ENG,
     "    real = [s for s in each if s[0] != exercise.EXERCISE]\n",
     "    real = [s for s in each[:1] if s[0] != exercise.EXERCISE]\n"),
]

TESTS = {m[0]: _T for m in MUTANTS}
