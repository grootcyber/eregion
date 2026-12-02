"""The plan of an identity card of the test tenant (IR1ca, #1491; docs/design/reponse-identite.md §9.2,
§9.5, §9.7): a card of a rule on the dedicated backend `dir_tenant` (TEN3), which says its tenant
(`context.tenant`, `dedicated_backends.card_tenant`).

A credential added to an application of the test tenant: the identity executor's verb (`identity`,
IR1cf) is the disabling of the application's service principal, `entra_disable_principal` (Q9.1,
02/12) — **heavy**: approved with the operator's key, the target's name typed (the gesture IR1ch
designs). It cuts every credential of the application at once — the one the log shows, and any other
the log has not shown yet — and is undone (`entra_enable_principal`, only what `identity` disabled
itself). **Removing the credential stays a human's step**: a secret never comes back (§2.1). The
order: cut (the principal disabled, checked), clean (the credential removed by hand), put back (the
principal enabled again, checked).

Its parameters: the application's object id from the log (`TargetId`); its client id and its
principal read on the Graph of the card's tenant, never the watch's (`graph.reader_for`). Without that
tenant's reader (IR1cg), each is marked « not read », never made up, with the command that finds it —
typed in window B, signed in to the test tenant. A credential added to a principal (`TargetType:
ServicePrincipal`): that principal is disabled. never_target is the test tenant's beside the real
tenant's (`never_target.of_tenant`), and an item that disables a principal is judged on its
application's object id and client id too (`target.application`, `target.app_id`): never_target names
an application by either.

Every other finding of the test tenant keeps the plan of its kind (§3.2), read through the same
reader, each command typed in window B.
"""
from __future__ import annotations

from glorfindel.providers.azure.entra_items import (
    UNREAD, _credential_items, _disable_principal, _object_param, _param, guid,
)

WINDOW_B = ("The test tenant (dir_tenant): every command of this plan is typed in window B, signed in to the "
            "test tenant — never in window A, the real tenant's")
REMOVE_BY_HAND = ("on the test tenant, the executor's verb is the disabling of the principal (§9.2): removing "
                  "the credential stays a human's step — a secret never comes back")
_PRINCIPAL = "service principal id"
_SELECT_SP = {"$select": "id,appId,displayName,accountEnabled"}


def _principal(app_p: dict, app, app_id: str, sp, reads) -> dict:
    """The application's principal, as read on Graph — else « not read », and why."""
    if not app_p["read"]:
        return _param(_PRINCIPAL, "", "", "the log gives no object id of the application")
    if app is UNREAD or (app_id and sp is UNREAD):
        return _param(_PRINCIPAL, "", "", reads.why or "not read")
    if app is None:
        return _param(_PRINCIPAL, "", "", "the application no longer exists in Graph (deleted?)")
    if not app_id:
        return _param(_PRINCIPAL, "", "", "Graph does not return the application's client id (appId)")
    if sp is None:
        return _param(_PRINCIPAL, "", "", "the application has no service principal in the tenant")
    if not isinstance(sp, dict) or guid(sp.get("appId")) != app_id or not guid(sp.get("id")):
        return _param(_PRINCIPAL, "", "", "Graph does not return the application's own principal")
    return _param(_PRINCIPAL, guid(sp.get("id")), "graph")


def credential_items(row: dict, reads) -> list[dict]:
    """A credential added on the test tenant: the principal disabled (the executor's, heavy), then the
    credential removed and the other ones renewed (a human's)."""
    name = row.get("TargetName")
    app_oid, app_id, find = "", "", ""
    if str(row.get("TargetType") or "").strip().lower() == "serviceprincipal":
        sp_p = _object_param(row.get("TargetId"), _PRINCIPAL)
        sp = reads.get(f"/servicePrincipals/{sp_p['value']}", _SELECT_SP) if sp_p["read"] else UNREAD
        label = "the service principal"
    else:
        app_p = _object_param(row.get("TargetId"), "object id")
        app_oid = app_p["value"]
        app = reads.get(f"/applications/{app_oid}", {"$select": "id,appId,displayName"}) if app_oid else UNREAD
        app_id = guid(app.get("appId")) if isinstance(app, dict) else ""
        sp = reads.get(f"/servicePrincipals(appId='{app_id}')", _SELECT_SP) if app_id else UNREAD
        sp_p = _principal(app_p, app, app_id, sp, reads)
        label = "the service principal of the application"
        if not sp_p["read"] and (app_id or app_oid):
            of = app_id or f"$(az ad app show --id {app_oid} --query appId -o tsv)"
            find = f"az ad sp show --id {of} --query id -o tsv"
    disable = _disable_principal(sp_p, sp, name, label)
    disable["target"].update(application=app_oid, app_id=app_id or (guid(sp.get("appId")) if isinstance(sp, dict) else ""))
    disable["find"] = find
    rest = _credential_items(row, reads)
    for i in rest:
        if i["verb"] == "entra_remove_credential":
            i.update(by="human", why_human=REMOVE_BY_HAND)
    return [disable] + rest
