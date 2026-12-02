"""IR1cb (#1492): the identity executor's contract and the enrolment scope, for the test tenant
(docs/design/reponse-identite.md §9.3, §9.4). The test tenant is read from its own variables, apart from
the real one (eregion_core/identity_tenant.py): M9080 lets an absent variable through as an empty one,
M9081 an empty one as malformed, M9082 the two tenants equal, M9083 takes the test tenant's subscription
from AZURE_SUBSCRIPTION_ID. The scope (eregion_core/inscription.py): M9084 admits the test tenant's bench in
a scope of the real tenant, M9085 gives it a name a Celebrimbor instance can take, M9086 drops Celebrimbor's
group pattern for every bench. The ARM half, at the executor's start
(glorfindel/providers/azure/identity_arm.py, identity_contract.py): M9087 admits another role at the group,
M9088 Log Analytics Reader at another scope, M9089 a failed read as none, M9090 none as held, M9091 reads
the ARM half and drops its verdict. Measured by tests/unit/test_identity_tenant.py (a fake Graph, a fake
ARM)."""
_T = "tests/unit/test_identity_tenant.py"
TT = "eregion_core/identity_tenant.py"
INS = "eregion_core/inscription.py"
ARM = "glorfindel/providers/azure/identity_arm.py"
IC = "glorfindel/providers/azure/identity_contract.py"

MUTANTS = [
    ("M9080", "a variable of the test tenant absent is not said so: taken as empty (IR1cb)", TT,
     '    if name not in env:\n        return "", f"{name} is absent"\n',
     ""),
    ("M9081", "a variable of the test tenant empty is not said so: taken as malformed (IR1cb)", TT,
     '    if not value:\n        return "", f"{name} is empty"\n',
     ""),
    ("M9082", "the test tenant equal to the real one admitted: identity would act in the real tenant (IR1cb)", TT,
     "    if tenant and tenant == real:\n",
     "    if False:\n"),
    ("M9083", "the test tenant's subscription read from AZURE_SUBSCRIPTION_ID, the real tenant's (IR1cb)", TT,
     'SUBSCRIPTION_ENV = "EREGION_IDENTITY_SUBSCRIPTION_ID"\n',
     'SUBSCRIPTION_ENV = "AZURE_SUBSCRIPTION_ID"\n'),
    ("M9084", "the test tenant's bench admitted in a scope of the real tenant: EREGION_BENCH=dir-tenant (IR1cb)",
     INS,
     "        if not scope.real_tenant_id or scope.real_tenant_id == scope.tenant_id:\n",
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
    ("M9089", "a read of its Azure roles that fails taken as none read (IR1cb)", ARM,
     "        why = str(e) if isinstance(e, ArmUnreadable) else f\"{type(e).__name__}: {e}\"\n"
     "        return [_miss(UNREADABLE, f\"its Azure roles not read: {why}\")], set()\n",
     "        got = []\n        return assess(got, tenant, oid)\n"),
    ("M9090", "no Azure role read at all taken for the contract held (IR1cb)", ARM,
     "    if not assignments:\n",
     "    if False:\n"),
    ("M9091", "the ARM half read at its start, its verdict dropped (IR1cb)", IC,
     '    missing += m + r + assess_member_of(got["member_of"]) + o + a\n',
     '    missing += m + r + assess_member_of(got["member_of"]) + o\n'),
]
TESTS = {m[0]: _T for m in MUTANTS}
