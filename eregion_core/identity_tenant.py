"""The test tenant, named apart from the real one (IR1cb, #1492; docs/design/reponse-identite.md
§9.3, the fourth lock) — read by the identity executor's contract
(glorfindel/providers/azure/identity_contract.py) and by the enrolment scope of the test tenant
(eregion_core/inscription.py, ``IdentityScope.for_test_tenant``): one reading, in the shared core (D1).

        variable                              what it names
        EREGION_IDENTITY_TENANT_ID            the test tenant: the one `identity` acts in
        EREGION_TENANT_ID                     the real tenant (IDI1's name): compared, never acted in
        EREGION_IDENTITY_SUBSCRIPTION_ID      the test tenant's subscription — never AZURE_SUBSCRIPTION_ID,
                                              the real one every Eregion process reads
        EREGION_IDENTITY_RG                   the group of the audit workspace, in that subscription: the
                                              ARM half of an application's enrolment (Q9.3)

Until IR1cb, the tenant to act in was ``EREGION_TENANT_ID`` alone: set to the test tenant, nothing
would have been left to compare. Each variable is refused — absent, empty, not an object id (the
group: not a group's name) — and the two tenants equal are refused: then nothing is read, the
executor stays passive. Never a default, never a fallback on another variable.

The bench's name in the test tenant is ``dir-tenant`` (``TEST_TENANT_BENCH``): the value of
``eregion-target`` on the target application and on the audit workspace's group. A Celebrimbor
instance tags its resources ``celebrimbor`` or ``celebrimbor-<workspace>`` (infra/terraform/locals.tf):
it can never take this name; and the VM scope (``inscription._is_known_bench``) does not admit it,
so no VM is ever enrolled under it.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from eregion_core.never_target import guid

TEST_TENANT_ENV = "EREGION_IDENTITY_TENANT_ID"
REAL_TENANT_ENV = "EREGION_TENANT_ID"
SUBSCRIPTION_ENV = "EREGION_IDENTITY_SUBSCRIPTION_ID"
GROUP_ENV = "EREGION_IDENTITY_RG"

# The bench of the test tenant (§9.4, « le banc : un nom à lui »): no Celebrimbor instance's tag.
TEST_TENANT_BENCH = "dir-tenant"
# A resource group's name, as infra/dir-tenant/variables.tf validates it: never a path.
_GROUP = re.compile(r"[A-Za-z0-9._()-]{1,90}")


@dataclass(frozen=True)
class TestTenant:
    """The test tenant as the environment names it: where to act, what to compare it to, and where
    the ARM half of an enrolment lives."""
    __test__ = False        # not a test class (pytest)

    tenant: str
    real_tenant: str
    subscription: str
    group: str

    @property
    def group_scope(self) -> str:
        """The audit workspace's group, as an ARM scope."""
        return f"/subscriptions/{self.subscription}/resourceGroups/{self.group}"


def _named(env, name: str) -> tuple[str, str]:
    """The value of ``name``, stripped, and why it cannot be taken ("" when it can)."""
    if name not in env:
        return "", f"{name} is absent"
    value = str(env.get(name) or "").strip()
    if not value:
        return "", f"{name} is empty"
    return value, ""


def read(env=None) -> tuple[TestTenant | None, list[str]]:
    """The test tenant from the environment, or why it cannot be read (each reason said)."""
    env = os.environ if env is None else env
    why: list[str] = []
    ids: dict[str, str] = {}
    for name in (TEST_TENANT_ENV, REAL_TENANT_ENV, SUBSCRIPTION_ENV):
        value, refused = _named(env, name)
        if not refused and not guid(value):
            refused = f"{name} is not an object id"
        if refused:
            why.append(refused)
        ids[name] = guid(value)
    group, refused = _named(env, GROUP_ENV)
    if not refused and not _GROUP.fullmatch(group):
        refused = f"{GROUP_ENV} is not a resource group's name"
    if refused:
        why.append(refused)
    tenant, real = ids[TEST_TENANT_ENV], ids[REAL_TENANT_ENV]
    if tenant and tenant == real:
        why.append(f"{TEST_TENANT_ENV} and {REAL_TENANT_ENV} name the same tenant: the test tenant is "
                   "never the real one")
    if why:
        return None, why
    return TestTenant(tenant, real, ids[SUBSCRIPTION_ENV], group), []
