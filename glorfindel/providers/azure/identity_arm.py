"""The ARM half of an enrolment in the test tenant, checked at the identity executor's start (IR1cb,
#1492; docs/design/reponse-identite.md §9.3, §9.4, Q9.3; hypothesis H-l of §9.9).

An application of the test tenant is enrolled by two halves (eregion_core/inscription.py,
``identity_enrollment``): its own tags, in Entra ID, and the tags of the audit workspace's group, in
ARM. `identity` owns the target application: it can write its tags. The ARM half holds only if it
cannot write the group's. Its contract (identity_contract) reads Graph alone; here, one read, at the
group's scope, of its own Azure role assignments, ``$filter=assignedTo('<its object id>')`` — those of
the group, of its resources and of the subscription above (H-l) — and, of what that read sees, nothing
is admitted but Log Analytics Reader at the group itself. A read that fails, or that gives anything
else — another role, another scope, another principal (a group it would be a member of), none at all —
leaves it passive. What the read does not see — a role on another group of the subscription — does
not reach this group's tags, and is not judged here.

        what the read gives                        the verdict
        Log Analytics Reader, at the group         held: it reads the evidence there, writes nothing
        another role, anywhere                     beyond_contract: it could write the group's tags
        Log Analytics Reader at another scope      beyond_contract: the subscription, or a resource
        an assignment to another principal         beyond_contract
        nothing                                    contract_unreadable: the read itself rests on
                                                   Log Analytics Reader (H-l), so nothing is not
                                                   what it holds
        a failure (401, 403, 5xx, a delay), an     contract_unreadable
        entry not read as one, a nextLink that
        is neither absent, null nor a page of ARM

A role is known by its definition's id — a built-in role's is the same in every tenant
(Microsoft's « Azure built-in roles », to read at IR1e) — never by its name.

Read only, by construction: a GET on Azure Resource Manager's host, nothing else; a next page on that
host only (SEC8), at most ``MAX_PAGES``. The token is the executor's own (``executor_credential``,
its certificate), never ``DefaultAzureCredential``.
"""
from __future__ import annotations

from eregion_core.identity_tenant import TestTenant
from eregion_core.never_target import guid

ARM = "https://management.azure.com"
ARM_SCOPE = f"{ARM}/.default"
ASSIGNMENTS_API = "2022-04-01"
# Log Analytics Reader, as Azure defines it: the one role `identity` holds in ARM (§9.3).
LOG_ANALYTICS_READER = "73c42c96-874c-492b-b04d-ab87d138a893"
MAX_PAGES = 5
TIMEOUT_S = (5, 15)

BEYOND = "beyond_contract"
UNREADABLE = "contract_unreadable"


class ArmUnreadable(RuntimeError):
    """Its role assignments could not be read: the ARM half is not known."""


def _miss(code: str, detail: str) -> dict:
    return {"code": code, "detail": detail[:300]}


def assignments_url(tenant: TestTenant) -> str:
    """Where its assignments are read: at the audit workspace's group."""
    return f"{ARM}{tenant.group_scope}/providers/Microsoft.Authorization/roleAssignments"


class ArmReader:
    """GET on Azure Resource Manager with the executor's credential (its certificate)."""

    def __init__(self, credential, session=None, timeout=TIMEOUT_S):
        self._credential = credential
        self._session = session
        self._timeout = timeout

    def role_assignments(self, tenant: TestTenant, oid: str) -> list:
        """Its role assignments at the group, the group's resources and the subscription above, every
        page — or ``ArmUnreadable``."""
        import requests
        session = self._session or requests
        try:
            token = self._credential.get_token(ARM_SCOPE).token
        except Exception as exc:
            raise ArmUnreadable(f"its ARM token not had ({type(exc).__name__})") from None
        url: str = assignments_url(tenant)
        params: dict | None = {"api-version": ASSIGNMENTS_API, "$filter": f"assignedTo('{oid}')"}
        out: list = []
        for _ in range(MAX_PAGES):
            try:
                r = session.get(url, headers={"Authorization": f"Bearer {token}"}, params=params,
                                timeout=self._timeout, allow_redirects=False)
            except requests.RequestException as exc:
                raise ArmUnreadable(f"ARM not read ({type(exc).__name__})") from None
            status = getattr(r, "status_code", 0)
            if status != 200:
                raise ArmUnreadable(f"ARM answered {status}")
            try:
                body = r.json()
            except Exception:
                raise ArmUnreadable("ARM's answer unreadable (not JSON)") from None
            if not isinstance(body, dict) or not isinstance(body.get("value"), list):
                raise ArmUnreadable("ARM's answer is not a list of role assignments")
            out += body["value"]
            # The end of the list, as ARM writes it: no nextLink, or null (an empty text read so too).
            # Any other value — a list, an object, false, 0 — is an answer not read: never « the end ».
            nxt = body.get("nextLink")
            if nxt is None or nxt == "":
                return out
            # Its token goes to Azure Resource Manager only: a next page elsewhere is refused.
            if not isinstance(nxt, str) or not nxt.startswith(ARM + "/"):
                raise ArmUnreadable("a next page outside Azure Resource Manager: refused")
            url, params = nxt, None
        raise ArmUnreadable(f"its role assignments beyond {MAX_PAGES} pages: not read whole")


_FIELDS = ("scope", "roleDefinitionId", "principalId")


def _properties(assignment) -> dict | None:
    """An assignment's properties, when it is one as ARM writes it — its scope, role and principal
    each a text —, else None."""
    props = assignment.get("properties") if isinstance(assignment, dict) else None
    if not isinstance(props, dict) or not all(isinstance(props.get(k), str) for k in _FIELDS):
        return None
    return props


def _role(props: dict) -> str:
    """The id of an assignment's role definition (its last segment), or ""."""
    return guid(props["roleDefinitionId"].rstrip("/").rsplit("/", 1)[-1])


def assess(assignments: list, tenant: TestTenant, oid: str) -> tuple[list[dict], set[str]]:
    """Its Azure role assignments, judged: (what is beyond or unreadable, what is held)."""
    if not assignments:
        return [_miss(UNREADABLE, "its Azure roles read none, not even Log Analytics Reader at the audit "
                                  "workspace's group, by which it reads them (H-l)")], set()
    missing, held = [], set()
    group = tenant.group_scope.lower()
    for a in assignments:
        props = _properties(a)
        if props is None:
            missing.append(_miss(UNREADABLE, "an Azure role assignment not read as one (its scope, role or "
                                             "principal not given)"))
            continue
        scope = props["scope"].rstrip("/").lower()
        role = _role(props)
        where = "the group" if scope == group else ("a resource of the group" if scope.startswith(group + "/")
                                                    else "another scope (the subscription, or above)")
        if guid(props.get("principalId")) != oid:
            missing.append(_miss(BEYOND, f"an Azure role at {where} assigned to another principal than its "
                                         "own (a group it is a member of): outside the contract"))
        elif role != LOG_ANALYTICS_READER:
            missing.append(_miss(BEYOND, f"Azure role {role or '?'} at {where}: it could write the group's "
                                         "tags, the ARM half of an enrolment"))
        elif scope != group:
            missing.append(_miss(BEYOND, f"Log Analytics Reader at {where}: outside the one scope it is "
                                         "admitted at, the audit workspace's group"))
        else:
            held.add("Log Analytics Reader")
    return missing, held


def check(reader, tenant: TestTenant, oid: str) -> tuple[list[dict], set[str]]:
    """The ARM half, read now: one read, judged. Any failure is unreadable — passive."""
    try:
        got = reader.role_assignments(tenant, oid)
    except Exception as e:         # a right missing, an error, a delay, a bug
        why = str(e) if isinstance(e, ArmUnreadable) else f"{type(e).__name__}: {e}"
        return [_miss(UNREADABLE, f"its Azure roles not read: {why}")], set()
    if not isinstance(got, list):
        return [_miss(UNREADABLE, "its Azure roles not read: not a list")], set()
    return assess(got, tenant, oid)
