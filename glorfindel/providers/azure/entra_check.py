"""The check of an identity card's plan (IR1a, the « Verify » button): Graph read again, read only,
and for each item of the plan with a check, « held », « not held » or « unreadable ».

Never « held » without Graph's answer: a right missing, an error, a delay — every `Unreadable` —
is « unreadable », and so is a check the plan could not write (a parameter not read). The verdict
of the card:
  - `not_held` if one item (not optional) is not held: a fact, whatever the others;
  - else `unreadable` if one is unreadable, or if nothing could be checked;
  - else `held`.
An optional item (the author's sessions, « if the author is not expected ») is checked and said,
never counted in the verdict; a review (« review what the member did ») is neither. A step of the
remediation Graph cannot check (identify a consent's client, renew Glorfindel's credentials) is
counted, `unreadable` with its own reason: the card is never held while it waits.

On a card of another tenant than the watch's (the test tenant's, IR1cg), a principal's disabling is held
only on `accountEnabled: false` read: the principal gone (a 404) is « unreadable » there — a deleted
principal can be restored for 30 days, enabled; Verify checks the act, nothing less.

Each path is built again from ids checked again here (`entra_plan.guid`, `graph_id`): a plan is
read from the card's store, never trusted to name a path.
"""
from __future__ import annotations

from datetime import datetime, timezone

from glorfindel.providers.azure.entra_items import graph_id, guid, role_key, when
from glorfindel.providers.azure.graph import Unreadable

HELD, NOT_HELD, UNREADABLE = "held", "not_held", "unreadable"
_COLLECTIONS = ("applications", "servicePrincipals")


def _r(state: str, why: str) -> dict:
    return {"state": state, "why": why}


def _parse(value: str) -> datetime | None:
    v = when(value)
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _credential_gone(c: dict, reader) -> dict:
    coll, oid, key = c.get("collection"), guid(c.get("id")), guid(c.get("key_id"))
    if coll not in _COLLECTIONS or not (oid and key):
        return _r(UNREADABLE, "malformed check")
    obj = reader.get(f"/{coll}/{oid}", {"$select": "id,passwordCredentials,keyCredentials"})
    if not isinstance(obj, dict):
        return _r(UNREADABLE, "Graph does not return the object (deleted?): nothing says the credential "
                              "is removed")
    fields = [obj.get(f) for f in ("passwordCredentials", "keyCredentials")]
    if not all(isinstance(f, list) for f in fields):
        return _r(UNREADABLE, "passwordCredentials or keyCredentials not returned by Graph")
    keys = {guid(k.get("keyId")) for f in fields for k in f if isinstance(k, dict)}
    return _r(NOT_HELD, f"keyId {key} is still on the object") if key in keys else \
        _r(HELD, f"keyId {key} is no longer on the object")


def _federated_gone(c: dict, reader) -> dict:
    oid, fic = guid(c.get("id")), guid(c.get("fic_id"))
    if not (oid and fic):
        return _r(UNREADABLE, "malformed check")
    fics = reader.list(f"/applications/{oid}/federatedIdentityCredentials")
    if not isinstance(fics, list):      # deleted, an application is restored for 30 days, credentials too
        return _r(UNREADABLE, "Graph does not return the application (deleted? it can be restored for 30 days, "
                              "with its credentials)")
    return _r(NOT_HELD, "the federated credential is still on the application") \
        if fic in {guid(f.get("id")) for f in fics} else _r(HELD, "the federated credential is gone")


GONE_NOT_DISABLED = ("the principal no longer exists in the test tenant's Graph: accountEnabled not read, nothing "
                     "says it was disabled — a deleted principal can be restored for 30 days, enabled")


def _disabled(c: dict, reader, *, gone_held: bool = True) -> dict:
    coll, oid = c.get("collection"), guid(c.get("id"))
    if coll not in _COLLECTIONS + ("users",) or not oid:
        return _r(UNREADABLE, "malformed check")
    obj = reader.get(f"/{coll}/{oid}", {"$select": "id,accountEnabled"})
    if obj is None:
        # IR1cg: on the test tenant, Verify checks the act — `accountEnabled: false` read, nothing less.
        return _r(HELD, "the object no longer exists in Graph") if gone_held else _r(UNREADABLE, GONE_NOT_DISABLED)
    enabled = obj.get("accountEnabled")
    if enabled is False:
        return _r(HELD, "accountEnabled: false")
    if enabled is True:
        return _r(NOT_HELD, "accountEnabled: true, still enabled")
    return _r(UNREADABLE, "accountEnabled not returned by Graph")


def _sessions_revoked(c: dict, reader) -> dict:
    uid, after = guid(c.get("id")), _parse(c.get("after") or "")
    if not uid:
        return _r(UNREADABLE, "malformed check")
    if after is None:
        return _r(UNREADABLE, "the event's time is not read: no revocation can be compared with it")
    obj = reader.get(f"/users/{uid}", {"$select": "id,signInSessionsValidFromDateTime"})
    if obj is None:
        return _r(HELD, "the user no longer exists in Graph")
    since = _parse(obj.get("signInSessionsValidFromDateTime") or "")
    if since is None:
        return _r(UNREADABLE, "signInSessionsValidFromDateTime not returned by Graph")
    if since >= after:
        return _r(HELD, f"sessions valid since {since.isoformat()}, after the event")
    return _r(NOT_HELD, f"sessions valid since {since.isoformat()}, before the event: not revoked")


class _NotAList(Exception):
    """A collection Graph did not give as a list (or a 404): never read as « empty »."""


def _grants(client: str, reader) -> list:
    grants = reader.list("/oauth2PermissionGrants", {"$filter": f"clientId eq '{client}'"})
    if not isinstance(grants, list):
        raise _NotAList("Graph does not return the client application's grants")
    return grants


def _grant_gone(c: dict, reader) -> dict:
    client, gid = guid(c.get("client")), graph_id(c.get("grant_id"))
    if not (client and gid):
        return _r(UNREADABLE, "malformed check")
    try:
        grants = _grants(client, reader)
    except _NotAList as exc:
        return _r(UNREADABLE, str(exc))
    return _r(NOT_HELD, "the grant is still there") if gid in {str(g.get("id") or "") for g in grants} \
        else _r(HELD, "the grant is gone")


def _assignment_gone(c: dict, reader) -> dict:
    client, aid = guid(c.get("client")), graph_id(c.get("assignment_id"))
    if not (client and aid):
        return _r(UNREADABLE, "malformed check")
    roles = reader.list(f"/servicePrincipals/{client}/appRoleAssignments")
    if not isinstance(roles, list):     # deleted, a principal is restored for 30 days, assignments too
        return _r(UNREADABLE, "Graph does not return the client application (deleted? it can be restored "
                              "for 30 days)")
    return _r(NOT_HELD, "the assignment is still there") if aid in {str(a.get("id") or "") for a in roles} \
        else _r(HELD, "the assignment is gone")


def _consent_gone(c: dict, reader) -> dict:
    client = guid(c.get("client"))
    if not client:
        return _r(UNREADABLE, "malformed check")
    try:
        grants = _grants(client, reader)
    except _NotAList as exc:
        return _r(UNREADABLE, str(exc))
    roles = reader.list(f"/servicePrincipals/{client}/appRoleAssignments")
    if not isinstance(roles, list):
        return _r(UNREADABLE, "Graph does not return the client application's assignments")
    if grants or roles:
        return _r(NOT_HELD, f"{len(grants)} grant(s) and {len(roles)} assignment(s) still there")
    return _r(HELD, "no grant and no assignment left for the client application")


def _role_gone(c: dict, reader) -> dict:
    """The member holds no assignment of this role: by the role definition's ids (its id, its
    template's), or by its name, its alias folded (« Company Administrator » is Global
    Administrator). An assignment whose role is not read — its definition not expanded, no name —
    while only the name can tell: unreadable, never held."""
    member = guid(c.get("member"))
    ids = {guid(c.get("role_definition_id")), guid(c.get("template_id"))} - {""}
    name = role_key(c.get("role_name"))
    if not member or not (ids or name):
        return _r(UNREADABLE, "malformed check")
    coll = "roleEligibilitySchedules" if c.get("eligible") else "roleAssignments"
    found = reader.list(f"/roleManagement/directory/{coll}",
                        {"$filter": f"principalId eq '{member}'", "$expand": "roleDefinition"})
    # A filtered collection: an unknown member is a 200 and an empty list, never a 404 — a 404 says
    # nothing of the member.
    if not isinstance(found, list):
        return _r(UNREADABLE, "Graph does not return the member's assignments")
    left, unsure = 0, 0
    for a in found:
        if not isinstance(a, dict):
            unsure += 1
            continue
        rd = a.get("roleDefinition") if isinstance(a.get("roleDefinition"), dict) else {}
        theirs = {guid(a.get("roleDefinitionId")), guid(rd.get("id")), guid(rd.get("templateId"))} - {""}
        if ids & theirs or (name and rd.get("displayName") and role_key(rd.get("displayName")) == name):
            left += 1
        elif not ids and not rd.get("displayName"):
            unsure += 1                  # only the name could tell, and it is not read
    if left:
        return _r(NOT_HELD, f"{left} assignment(s) of this role still there")
    if unsure:
        return _r(UNREADABLE, f"{unsure} assignment(s) of the member with no readable role name: nothing says "
                              "they are not this role")
    return _r(HELD, "the member no longer holds this role")


CHECKS = {"credential_gone": _credential_gone, "federated_gone": _federated_gone, "disabled": _disabled,
          "sessions_revoked": _sessions_revoked, "grant_gone": _grant_gone, "assignment_gone": _assignment_gone,
          "consent_gone": _consent_gone, "role_gone": _role_gone}


def check_item(check: dict | None, reader, *, tenant: str = "") -> dict:
    """One check: held, not held, or unreadable — never held on an error. `tenant`: the card's ("" the
    watch's own); on another (the test tenant's, IR1cg), a principal's disabling is held only when
    `accountEnabled: false` is read — a principal gone is not the act checked."""
    if not isinstance(check, dict):
        return _r(UNREADABLE, "nothing to check: a parameter was not read")
    fn = CHECKS.get(str(check.get("kind") or ""))
    if fn is None:
        return _r(UNREADABLE, "unknown check")
    if reader is None:
        return _r(UNREADABLE, "Graph not read (no reader)")
    try:
        if fn is _disabled:
            return _disabled(check, reader, gone_held=not tenant)
        return fn(check, reader)
    except Unreadable as exc:
        return _r(UNREADABLE, str(exc))
    except Exception as exc:          # a reader's bug, an answer of the wrong shape: never « held »
        return _r(UNREADABLE, f"Graph: {type(exc).__name__}")


def verify(plan: dict, reader, *, requested_at: str = "", now: datetime | None = None) -> dict:
    """The check of every item of the plan that has one, and the card's verdict."""
    now = now or datetime.now(timezone.utc)
    tenant = (plan or {}).get("tenant")
    tenant = tenant if isinstance(tenant, str) else ""
    items, counted = [], []
    for i in (plan or {}).get("items") or []:
        if not isinstance(i, dict) or not i.get("verifiable"):
            continue                      # a step nothing can check (« review what the member did »)
        state = (check_item(i.get("check"), reader, tenant=tenant) if i.get("check") or not i.get("unchecked")
                 else _r(UNREADABLE, str(i["unchecked"])))
        r = {"n": i.get("n"), "what": str(i.get("what") or "")[:300], **state,
             "optional": bool(i.get("optional"))}
        items.append(r)
        if not r["optional"]:
            counted.append(r["state"])
    if NOT_HELD in counted:
        verdict = NOT_HELD
    elif UNREADABLE in counted or not counted:
        verdict = UNREADABLE
    else:
        verdict = HELD
    why = "" if counted else "nothing in this plan that Graph can check"
    return {"at": now.isoformat(), "requested_at": requested_at, "verdict": verdict, "why": why,
            "items": items}
