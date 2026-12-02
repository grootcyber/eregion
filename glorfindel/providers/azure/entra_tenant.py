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

Its parameters: from the log, the object id the credential was added to (`TargetId`: the
application's, or its principal's); on the Graph of the card's tenant — never the watch's
(`graph.reader_for`) —, the rest: an application's client id then its principal, or a principal's
client id then its application (`/applications(appId='…')`), read by the watch's reader of the test
tenant (IR1cg, `dir_reader`). That reader not configured, or its token refused, each is marked « not
read », never made up, with the command that finds it — typed in window B, signed in to the test tenant.

**never_target** is the test tenant's beside the real tenant's (`never_target.of_tenant`): it names an
identity by its application's object id, its client id or its principal's object id. A disabling is
the executor's only when all three are read and none is listed (`entra_plan._application_ids`); one
not read, and never_target could not judge it: a human's step, its reason said (`UNJUDGED`) — never a
cut of `identity`, the watch's reader or the injector by a guess (§3.5, IR1f's E-1).

**Only the principal's verbs** on the test tenant (`confine`): any other verb of the executor a
finding's plan names (a sign-in's credential removed, a user's sessions revoked) is a human's step
there (§9.2); and the rule above holds for every disabling, a consent's client included.
"""
from __future__ import annotations

from glorfindel.providers.azure.entra_items import (
    UNREAD, _credential_items, _disable_principal, _object_param, _param, guid,
)

WINDOW_B = ("The test tenant (dir_tenant): every command of this plan is typed in window B, signed in to the "
            "test tenant — never in window A, the real tenant's")
REMOVE_BY_HAND = ("on the test tenant, the executor's verb is the disabling of the principal (§9.2): removing "
                  "the credential stays a human's step — a secret never comes back")
UNJUDGED = ("the principal's object id, its application's object id and client id are not all read: never_target "
            "(identity, the watch's reader, the injector) could not judge it — a human's step (§3.5)")
ONLY_PRINCIPAL = ("on the test tenant, the executor's verbs are the disabling of a principal and its way back "
                  "(§9.2): any other is a human's step")
SAID = (REMOVE_BY_HAND, UNJUDGED, ONLY_PRINCIPAL)        # the reasons the steps' text says « By hand »
EXECUTOR_VERBS = frozenset({"entra_disable_principal", "entra_enable_principal"})
_PRINCIPAL = "service principal id"
_SELECT_SP = {"$select": "id,appId,displayName,accountEnabled"}
_SELECT_APP = {"$select": "id,appId,displayName"}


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


def _application_of(sp, reads) -> tuple[str, str]:
    """A principal's application, read on Graph: (its object id, its client id) — "" for what is not read."""
    app_id = guid(sp.get("appId")) if isinstance(sp, dict) else ""
    app = reads.get(f"/applications(appId='{app_id}')", _SELECT_APP) if app_id else UNREAD
    ok = isinstance(app, dict) and guid(app.get("appId")) == app_id
    return (guid(app.get("id")) if ok else ""), app_id


def credential_items(row: dict, reads) -> list[dict]:
    """A credential added on the test tenant: the principal disabled (the executor's, heavy), then the
    credential removed and the other ones renewed (a human's)."""
    name = row.get("TargetName")
    find = ""
    if str(row.get("TargetType") or "").strip().lower() == "serviceprincipal":
        sp_p = _object_param(row.get("TargetId"), _PRINCIPAL)
        sp = reads.get(f"/servicePrincipals/{sp_p['value']}", _SELECT_SP) if sp_p["read"] else UNREAD
        app_oid, app_id = _application_of(sp, reads)
        label = "the service principal"
    else:
        app_p = _object_param(row.get("TargetId"), "object id")
        app_oid = app_p["value"]
        app = reads.get(f"/applications/{app_oid}", _SELECT_APP) if app_oid else UNREAD
        app_id = guid(app.get("appId")) if isinstance(app, dict) else ""
        sp = reads.get(f"/servicePrincipals(appId='{app_id}')", _SELECT_SP) if app_id else UNREAD
        sp_p = _principal(app_p, app, app_id, sp, reads)
        label = "the service principal of the application"
        if not sp_p["read"] and (app_id or app_oid):
            of = app_id or f"$(az ad app show --id {app_oid} --query appId -o tsv)"
            find = f"az ad sp show --id {of} --query id -o tsv"
    disable = _disable_principal(sp_p, sp, name, label)
    disable["target"].update(application=app_oid, app_id=app_id)
    disable["find"] = find
    rest = _credential_items(row, reads)
    for i in rest:
        if i["verb"] == "entra_remove_credential":
            i.update(by="human", why_human=REMOVE_BY_HAND)
    return [disable] + rest


def confine(items: list[dict]) -> list[dict]:
    """On the test tenant: the executor keeps only a principal's verbs, and a disabling only when the
    principal, its application's object id and client id are all read — never_target can then judge
    it on each. Every other verb of the executor is a human's step, its reason said."""
    for i in items:
        if i["by"] != "executor":
            continue
        t = i["target"]
        if i["verb"] not in EXECUTOR_VERBS:
            i.update(by="human", why_human=ONLY_PRINCIPAL)
        elif not (t.get("id") and t.get("application") and t.get("app_id")):
            i.update(by="human", why_human=UNJUDGED)
    return items
