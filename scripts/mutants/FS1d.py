"""FS1d (#1598): the console and the bot only read — their gestures are signed requests, the watch writes
(docs/design/file-actions-signee.md §13).

The callers (docker-compose.yml): M9989 puts the console's and the bot's ids back among Glorfindel's own
callers — a write under a reader's identity set aside as Glorfindel's, never a card (retires M1577).

The rights (glorfindel/providers/azure/readers.py): M9990 no longer counts the needed writes an identity
holds in ``held``; M9998 leaves out the writes beyond the response (deallocate, restore, Run Command on the group).

The readiness (glorfindel/readiness.py): M9991 takes the console under EREGION_ACTION_QUEUE=0 (its direct call,
one release) for a reader; M9992 says a write held by any process, the watch included; M9993 holds the
VM for it (a reserve, not information).

The audit (glorfindel/audit.py): M9994 checks a reader console's rights as the watch's — « Grant the response's
role » to an identity that only reads; M9995 no longer says a console that still writes.

The 403 of the direct call: M9996 the console's text asks again to grant it the response's role
(eregion_console/azure_errors.py, out of api.py); M9997 the bot prints the 403 without why (glorfindel/bot.py).

The correction c1 (relecture r1):
- C1, out of Glorfindel's own callers but still the defense's: M9008 never_target no longer reads
  GLORFINDEL_SERVICE_PRINCIPALS — the console's principal a target (eregion_core/never_target.py); M9009 Entra's
  marks no longer read it — a sign-in of the console no longer Glorfindel's identity
  (glorfindel/providers/azure/activity.py).
- C2: M9010 a service without a principal of its own (the VM's managed identity on Imladris, the watch's) taken
  for a reader — the advice to remove the watch's roles.
- C3: M9011 Restore Neutralize among the roles to remove before the restore has a path of its own (TOT1);
  M9012 the restore's rights said as writes to remove.
- C6: M9013 the bot's 403 says « turn the queue back on » with the queue on.

The correction c2 (relecture r2):
- Constat 1: M9014 a watch under a user's token (`az login`) no longer marks the console's and the bot's
  sign-ins — Entra's marks without GLORFINDEL_SERVICE_PRINCIPALS (glorfindel/providers/azure/activity.py).
- Constat 3: M9190 the bot's advice names Session Drain, a role it never held (glorfindel/readiness.py).

Measured by tests/unit/test_reader_identities.py (M9989: tests/unit/test_azure_roles.py)."""
_T = "tests/unit/test_reader_identities.py"
COMPOSE = "docker-compose.yml"
READERS = "glorfindel/providers/azure/readers.py"
READINESS = "glorfindel/readiness.py"
AUDIT = "glorfindel/audit.py"
API = "eregion_console/azure_errors.py"     # out of api.py at the merge of main (its ceiling)
BOT = "glorfindel/bot.py"
NEVER = "eregion_core/never_target.py"
ACTIVITY = "glorfindel/providers/azure/activity.py"

MUTANTS = [
    ("M9989", "the console's and the bot's ids among Glorfindel's own callers: their writes set aside (FS1d)",
     COMPOSE,
     "  GLORFINDEL_OWN_CALLERS: ${GLORFINDEL_OWN_CALLERS:-}\n",
     "  GLORFINDEL_OWN_CALLERS: ${GLORFINDEL_OWN_CALLERS:-},${EREGION_CONSOLE_AZURE_CLIENT_ID:-},"
     "${GLORFINDEL_BOT_AZURE_CLIENT_ID:-}\n"),
    ("M9990", "the needed writes an identity holds no longer counted (FS1d)", READERS,
     "                held |= {action for _, action in needed if allowed(action)}\n",
     ""),
    ("M9991", "a console under its direct call (EREGION_ACTION_QUEUE=0) taken for a reader (FS1d)", READINESS,
     "    return pair if pair in READER_PAIRS and enabled() else \"\"\n",
     "    return pair if pair in READER_PAIRS else \"\"\n"),
    ("M9992", "a write held said for any process, the watch included (FS1d)", READINESS,
     "    if not pair or not isinstance(perms, dict) or not perms.get(\"ok\"):\n",
     "    if not isinstance(perms, dict) or not perms.get(\"ok\"):\n"),
    ("M9993", "a console that still writes holds the VM (a reserve, not information) (FS1d)", READINESS,
     "            \"service_still_writes\", \"info\",\n",
     "            \"service_still_writes\", \"reserve\",\n"),
    ("M9994", "a reader console's rights checked as the watch's: a write role to grant it (FS1d)", AUDIT,
     "    if pair:\n        return AuditCheck(action, name, \"skip\",\n",
     "    if False:\n        return AuditCheck(action, name, \"skip\",\n"),
    ("M9995", "a console that still writes no longer said by the audit (FS1d)", AUDIT,
     "    if held:                # FS1d: a console or a bot that still writes, said — never a role to grant it\n",
     "    if False:\n"),
    ("M9996", "the console's 403 asks again to grant it the response's role (FS1d)", API,
     "    \"Permission denied (Azure 403) — the console's identity only reads since FS1d: never grant it a write \"\n"
     "    \"role. The watch runs this action from the signed queue: turn it back on (EREGION_ACTION_QUEUE empty \"\n",
     "    \"Permission denied — the service principal lacks the Azure role to perform this action. Grant the \"\n"
     "    \"console's principal the role it needs on the resource group — \\\"Eregion Glorfindel Response\\\" \"\n"),
    ("M9997", "the bot's 403 printed without why (FS1d)", BOT,
     "    if result.returncode and _AUTH_GAP.search(out):     # FS1d: the bot's direct call meets a 403, said\n",
     "    if False:\n"),
    ("M9998", "the writes beyond the response left out of what an identity holds (FS1d)", READERS,
     "                    \"beyond\": beyond, \"held\": sorted(held | set(beyond))}\n",
     "                    \"beyond\": beyond, \"held\": sorted(held)}\n"),
    ("M9008", "the console's and the bot's principals a target again: never_target no longer reads "
     "GLORFINDEL_SERVICE_PRINCIPALS (FS1d, C1)", NEVER,
     "LOOSE_ENVS = (\"GLORFINDEL_OWN_CALLERS\", \"AZURE_CLIENT_ID\", SERVICE_PRINCIPALS_ENV)\n",
     "LOOSE_ENVS = (\"GLORFINDEL_OWN_CALLERS\", \"AZURE_CLIENT_ID\")\n"),
    ("M9009", "a sign-in of the console no longer marked as Glorfindel's identity in Entra's rows (FS1d, C1)",
     ACTIVITY,
     "                return ids | service_identities()\n",
     "                return ids\n"),
    ("M9010", "a service sharing the watch's identity taken for a reader: the watch's roles to remove (FS1d, C2)",
     READINESS,
     "    return pair if pair and own_principal() else \"\"\n",
     "    return pair\n"),
    ("M9011", "Restore Neutralize among the roles to remove before the restore has a path of its own (FS1d, C3)",
     READINESS,
     "REMOVE_ROLES = (\"Eregion Glorfindel Response\", \"Eregion Glorfindel Session Drain\")\n",
     "REMOVE_ROLES = (\"Eregion Glorfindel Response\", \"Eregion Glorfindel Session Drain\", "
     "\"Eregion Glorfindel Restore Neutralize\")\n"),
    ("M9012", "the restore's rights said as writes to remove (FS1d, C3)", READINESS,
     "    return pair, [a for a in held if a not in RESTORE_ACTIONS]\n",
     "    return pair, held\n"),
    ("M9013", "the bot's 403 says « turn the queue back on » with the queue on (FS1d, C6)", BOT,
     "    return \"\" if enabled() else \"\\n\" + READER_403\n",
     "    return \"\\n\" + READER_403\n"),
    ("M9014", "a watch under a user's token no longer marks the console's and the bot's sign-ins (FS1d, r2)",
     ACTIVITY,
     "        return configured_identities() | service_identities()\n",
     "        return configured_identities()\n"),
    ("M9190", "the bot's advice names Session Drain, a role it never held (FS1d, r2)", READINESS,
     "    return REMOVE_ROLES if pair == \"console\" else tuple(r for r in REMOVE_ROLES if \"Session Drain\" not in r)\n",
     "    return REMOVE_ROLES\n"),
]
# Each mutant's test by its file — no method call: the night's guard reads this file (scripts/night_guard.py).
_BY_FILE = {COMPOSE: "tests/unit/test_azure_roles.py", READERS: _T, READINESS: _T, AUDIT: _T, API: _T, BOT: _T,
            NEVER: _T, ACTIVITY: _T}
TESTS = {m[0]: _BY_FILE[m[2]] for m in MUTANTS}
