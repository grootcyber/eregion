"""IR1cb (#1492): the identity executor's contract and the enrolment scope, for the test tenant
(docs/design/reponse-identite.md §9.3, §9.4, §9.12).

The test tenant, read from its own variables apart from the real one (eregion_core/identity_tenant.py):
M9081 admits a group named `.` or `..` (folded into the scope above by an HTTP client), M9082 the two
tenants equal, M9083 takes the test tenant's subscription from AZURE_SUBSCRIPTION_ID, M9117 lets an empty
group through to the reads, M9119 admits the real tenant's subscription value.

The scope (eregion_core/inscription.py): M9084 admits the test tenant's bench in a scope that does not
name two distinct tenants, M9085 gives that bench a name a Celebrimbor instance can take, M9086 drops
Celebrimbor's group pattern for every bench, M9115 enrolls a VM under the test tenant's bench.

The ARM half, at the executor's start (glorfindel/providers/azure/identity_arm.py, identity_contract.py):
M9080 admits an assignment to another principal, M9087 another role at the group, M9088 Log Analytics
Reader at another scope, M9089 takes a failed read for the role held, M9090 none as held, M9091 reads the
ARM half and drops its verdict, M9114 takes a nextLink that is no page (a list, false, 0) for the end of
the list, M9116 stops at the first page, M9118 judges an entry not read as one.

The refusals of a variable absent or empty are stacked (a mutant of one is caught by the next, by its
reason only): measured by their reasons in the tests, without a mutant of their own (review 1).
Measured by tests/unit/test_identity_tenant.py (a fake Graph, a fake ARM, a fake HTTP session)."""
_T = "tests/unit/test_identity_tenant.py"
TT = "eregion_core/identity_tenant.py"
INS = "eregion_core/inscription.py"
ARM = "glorfindel/providers/azure/identity_arm.py"
IC = "glorfindel/providers/azure/identity_contract.py"

MUTANTS = [
    ("M9080", "an Azure role assigned to another principal (a group it is in) admitted at its start (IR1cb r1)",
     ARM,
     '        if guid(props.get("principalId")) != oid:\n',
     "        if False:\n"),
    ("M9081", "the audit group named `.` or `..` admitted: the HTTP client reads the subscription instead (IR1cb r1)",
     TT,
     '_GROUP = re.compile(r"[A-Za-z0-9_](?:[A-Za-z0-9._()-]{0,88}[A-Za-z0-9_()-])?")\n',
     '_GROUP = re.compile(r"[A-Za-z0-9._()-]{1,90}")\n'),
    ("M9082", "the test tenant equal to the real one admitted: identity would act in the real tenant (IR1cb)", TT,
     "    if tenant and tenant == real:\n",
     "    if False:\n"),
    ("M9083", "the test tenant's subscription read from AZURE_SUBSCRIPTION_ID, the real tenant's (IR1cb)", TT,
     'SUBSCRIPTION_ENV = "EREGION_IDENTITY_SUBSCRIPTION_ID"\n',
     'SUBSCRIPTION_ENV = "AZURE_SUBSCRIPTION_ID"\n'),
    ("M9084", "the test tenant's bench admitted in a scope without two distinct tenants (IR1cb r1)", INS,
     "        if not tenant or not real or tenant == real:\n",
     "        if False:\n"),
    ("M9085", "the test tenant's bench named so a Celebrimbor instance can take it (IR1cb)", TT,
     'TEST_TENANT_BENCH = "dir-tenant"\n',
     'TEST_TENANT_BENCH = "celebrimbor-dir-tenant"\n'),
    ("M9086", "the group's pattern dropped for every bench, not only the test tenant's pinned one (IR1cb)", INS,
     "        pinned = self.scope.bench == TEST_TENANT_BENCH\n",
     "        pinned = True\n"),
    ("M9087", "another Azure role at the audit workspace's group admitted: identity writes both halves (IR1cb)",
     ARM,
     "        elif role != LOG_ANALYTICS_READER:\n",
     "        elif not role:\n"),
    ("M9088", "Log Analytics Reader admitted at any scope: the subscription, a resource of the group (IR1cb)", ARM,
     "        elif scope != group:\n",
     "        elif not scope:\n"),
    ("M9089", "a read of its Azure roles that fails taken for Log Analytics Reader held (IR1cb r1)", ARM,
     "        why = str(e) if isinstance(e, ArmUnreadable) else f\"{type(e).__name__}: {e}\"\n"
     "        return [_miss(UNREADABLE, f\"its Azure roles not read: {why}\")], set()\n",
     "        return [], {\"Log Analytics Reader\"}\n"),
    ("M9090", "no Azure role read at all taken for the contract held (IR1cb)", ARM,
     "    if not assignments:\n",
     "    if False:\n"),
    ("M9091", "the ARM half read at its start, its verdict dropped (IR1cb)", IC,
     '    missing += m + r + assess_member_of(got["member_of"]) + o + a\n',
     '    missing += m + r + assess_member_of(got["member_of"]) + o\n'),
    ("M9114", "a nextLink that is no page (a list, an object, false, 0) taken for the end of the list (IR1cb r1)",
     ARM,
     '            if nxt is None or nxt == "":\n',
     "            if not nxt:\n"),
    ("M9115", "a VM enrolled under the test tenant's bench when its tags say so (IR1cb r1)", INS,
     "    if bench.strip() == TEST_TENANT_BENCH:\n",
     "    if False:\n"),
    ("M9116", "its role assignments read on the first page only: a role on the second never judged (IR1cb r1)",
     ARM,
     "            url, params = nxt, None\n",
     "            return out\n"),
    ("M9117", "an empty audit group let through to the reads: ARM read at the subscription's groups (IR1cb r1)", TT,
     '        refused = f"{GROUP_ENV} is not a resource group\'s name"\n    if refused:\n        why.append(refused)\n',
     '        refused = f"{GROUP_ENV} is not a resource group\'s name"\n'),
    ("M9118", "an Azure role assignment not read as one judged all the same: the start stops on an error (IR1cb r1)",
     ARM,
     "        if props is None:\n",
     "        if False:\n"),
    ("M9119", "the test tenant's subscription equal to AZURE_SUBSCRIPTION_ID's value admitted (IR1cb r1)", TT,
     "    if sub and sub == guid(env.get(REAL_SUBSCRIPTION_ENV)):\n",
     "    if False:\n"),
]
TESTS = {m[0]: _T for m in MUTANTS}
