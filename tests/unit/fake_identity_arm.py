"""A fake Azure Resource Manager for the identity executor's start (IR1cb, #1492): its own role
assignments at the audit workspace's group of the test tenant, as ARM answers them — a list, or a
failure. Read only, as the real reader (glorfindel/providers/azure/identity_arm.py). Every id is a
placeholder.
"""
from __future__ import annotations

from glorfindel.providers.azure.identity_arm import LOG_ANALYTICS_READER, ArmUnreadable

CONTRIBUTOR = "b24988ac-6180-42a0-ab88-20f7382dd24c"


def assignment(oid: str, scope: str, role: str = LOG_ANALYTICS_READER, sub: str = "") -> dict:
    """One role assignment as ARM writes it."""
    root = f"/subscriptions/{sub}" if sub else ""
    return {"id": f"{scope}/providers/Microsoft.Authorization/roleAssignments/x",
            "properties": {"principalId": oid, "scope": scope,
                           "roleDefinitionId": f"{root}/providers/Microsoft.Authorization/roleDefinitions/{role}"}}


class FakeArm:
    """``role_assignments`` gives ``assignments`` (built from the tenant and the principal when
    None: Log Analytics Reader at the group alone), or raises ``fail``."""

    def __init__(self, assignments: list | None = None, fail: Exception | None = None):
        self.assignments = assignments
        self.fail = fail
        self.calls: list[tuple[str, str]] = []

    def role_assignments(self, tenant, oid: str) -> list:
        self.calls.append((tenant.group_scope, oid))
        if self.fail is not None:
            raise self.fail
        if self.assignments is None:
            return [assignment(oid, tenant.group_scope, sub=tenant.subscription)]
        return self.assignments


def unreadable(why: str = "ARM answered 403") -> FakeArm:
    return FakeArm(fail=ArmUnreadable(why))
