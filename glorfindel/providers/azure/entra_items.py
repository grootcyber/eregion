"""The items of an identity card's plan (IR1a): the ids a command may hold, the reads of Graph,
and the verbs on a credential, a principal, a user's sessions (entra_plan.py says what a plan is;
entra_grants.py, a consent and a role)."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from glorfindel.own_channel import json_of
from glorfindel.providers.azure.graph import Unreadable
from glorfindel.response.policy import identity_weight

PLAN_VERSION = 1
_GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_GRAPH_ID = re.compile(r"[A-Za-z0-9_-]{1,200}")
_SCOPE_ID = re.compile(r"/(administrativeUnits/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})?")
_WORDS = re.compile(r"[A-Za-z0-9._ -]{0,2000}")
_WHEN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?")
_KEY_ID = re.compile(r"KeyIdentifier=([0-9A-Fa-f-]{36})")
_KEY_TYPE = re.compile(r"KeyType=([A-Za-z0-9]+)")
_FIC_NAME = re.compile(r"""["']?Name["']?\s*[:=]\s*["']?([A-Za-z0-9._-]{1,120})""")
GRAPH_URL = "https://graph.microsoft.com/v1.0"
_GLORFINDEL = ("Glorfindel's identity, actor or target: never a verb of the executor, so that an "
               "attacker can never have Eregion disable the watch (§3.5)")
_NO_EXECUTOR = "no identity executor before IR1c: each verb is done by hand"
_USER = "a user is enrolled only with IDI1b (§3.6): never a verb of the executor, a step"
_ROLE = "removing a role: never by Eregion (the right lets its holder grant itself privileges, §3.4)"
_CONSENT = ("removing a consent: never by Eregion (the right lets its holder grant itself "
            "privileges, §3.4)")


def guid(value) -> str:
    """`value` in lower case if it is an object id, else ""."""
    v = str(value or "").strip().lower()
    return v if _GUID.fullmatch(v) else ""


def graph_id(value) -> str:
    """A grant's or an assignment's id (not a GUID: Graph's own base64url), else ""."""
    v = str(value or "").strip()
    return v if _GRAPH_ID.fullmatch(v) else ""


def scope_id(value) -> str:
    v = str(value or "").strip()
    return v if _SCOPE_ID.fullmatch(v) else ""


def words(value) -> str:
    """A permission's words (`Mail.Read offline_access`), else "" — never a quote in a command."""
    v = str(value or "").strip()
    return v if _WORDS.fullmatch(v) else ""


# The names a directory role goes by: Global Administrator's former name, still read in some logs
# (entra.PRIVILEGED_ROLES keeps it) — on Graph, the new one. Lowercase.
ROLE_ALIASES = {"company administrator": "global administrator"}


def role_key(name) -> str:
    """A role's name as compared: lowercase, its alias folded."""
    n = str(name or "").strip().lower()
    return ROLE_ALIASES.get(n, n)


def _utc(dt: datetime) -> str:
    dt = (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + (f".{dt.microsecond:06d}" if dt.microsecond else "") + "Z"


def when(value) -> str:
    """An instant as a command or a check holds it, else "". ISO, with its `T`, as written; and as
    `azure-monitor-query` gives `TimeGenerated` (IR1f, E-3: measured on the bench of 14/11) — a
    `datetime`, read by its `str()` as after a round trip through JSON: a space for the `T` —,
    written again in UTC, `Z` (a KQL `datetime(…)` reads it). A naive instant is UTC (Log
    Analytics')."""
    v = str(value or "").strip()
    if _WHEN.fullmatch(v):
        return v
    spaced = v.replace(" ", "T", 1)
    if " " not in v or not _WHEN.fullmatch(spaced):
        return ""
    try:
        return _utc(datetime.fromisoformat(spaced.replace("Z", "+00:00")))
    except ValueError:
        return ""


# ── Reading Graph: what was read, and why not ──────────────────────────────────────────────

class _Unread:
    """A read that could not be made (sentinel), distinct from None (Graph: no such object)."""

    def __bool__(self):
        return False


UNREAD = _Unread()


# The plan is written in `decide`, on the queue of the card's anchor VM: its reads of Graph have one
# budget in all (a real detection on that VM waits behind it), and stop at the first delay or right
# missing — the next read would only wait or be refused the same way.
PLAN_BUDGET_S = 20.0


class _Reads:
    def __init__(self, reader, budget_s: float = PLAN_BUDGET_S):
        import time
        self.reader = reader
        self.why = ""
        self.done = 0
        self.stopped = False
        self._clock = time.monotonic
        self.deadline = self._clock() + budget_s

    def _call(self, how: str, path: str, params=None):
        if self.reader is None:
            self.why = self.why or "Graph not read (no reader)"
            return UNREAD
        if self.stopped:
            return UNREAD
        if self._clock() >= self.deadline:
            self.stopped = True
            self.why = self.why or f"the plan's read budget is spent ({PLAN_BUDGET_S:.0f} s)"
            return UNREAD
        try:
            out = getattr(self.reader, how)(path, params, deadline=self.deadline)
            self.done += 1
            return out
        except Unreadable as exc:
            self.why = self.why or str(exc)
            if exc.kind in ("delay", "right", "off"):
                self.stopped = True
            return UNREAD
        except Exception as exc:        # a reader's bug is said, never taken for an answer
            self.why = self.why or f"Graph: {type(exc).__name__}"
            return UNREAD

    def get(self, path, params=None):
        return self._call("get", path, params)

    def list(self, path, params=None):
        return self._call("list", path, params)


# ── Items ──────────────────────────────────────────────────────────────────────────────────

def _param(name: str, value: str, source: str, why: str = "") -> dict:
    if value:
        return {"name": name, "value": value, "from": source, "read": True, "note": why}
    return {"name": name, "value": "", "from": "", "read": False, "why": why or "not read"}


def placeholder(name: str) -> str:
    """What a command holds in place of a parameter not read (C2b): `<grant-id>` (`<id-de-l-octroi>`
    before ENG1m) — it says what to replace, and stays inert pasted as it is: no space nor quote (a
    quote of « l'octroi » left the shell waiting); bare in a command, the shell refuses its `<`; between quotes (the body
    of an `adminRemove`, a `find` in double quotes), Graph refuses it (400) — never a call on an
    empty id (an empty one left `…/roleAssignments//…`). Never an id: a template."""
    slug = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode()
    return "<" + (re.sub(r"[^A-Za-z0-9]+", "-", slug).strip("-") or "value") + ">"


def _v(p: dict) -> str:
    return p["value"] if p["read"] else placeholder(p["name"])


def _item(what: str, *, verb: str = "", target: dict | None = None, params: list | None = None,
          command: str = "", before: str = "", side_effect: str = "", rollback: str = "",
          check: dict | None = None, optional: bool = False, by: str = "executor", why_human: str = "",
          find: str = "", verifiable: bool = False, unchecked: str = "", credential: str = "") -> dict:
    """`verifiable`: what Verify reads afterwards, even when its check could not be written (a
    parameter not read: then « unreadable », never « held »). `unchecked`: a step of the
    remediation Graph cannot check, and why — counted in the verdict, always « unreadable ».
    `weight` (IR1ca, §3.2): how a human approves the verb — `heavy` (the operator's key, the target's
    name typed) or `light` (one click); `credential`, the type a removal is about."""
    params = params or []
    return {"verb": verb, "by": by if verb else "human", "why_human": why_human, "what": what,
            "weight": identity_weight(verb, credential),
            "target": target or {}, "params": params, "command": command,
            "complete": bool(command) and all(p["read"] for p in params),
            "find": find, "before": before, "side_effect": side_effect, "rollback": rollback,
            "check": check, "verifiable": verifiable or check is not None or bool(unchecked),
            "unchecked": unchecked, "optional": optional}


def _target(kind: str, oid: str, name) -> dict:
    return {"type": kind, "id": oid, "name": str(name or "").strip()[:200]}


def _object_param(row_id, label: str) -> dict:
    oid = guid(row_id)
    if oid:
        return _param(label, oid, "log")
    return _param(label, "", "", "the log gives no object id (a GUID)"
                  if not str(row_id or "").strip() else "the log gives what is not an object id")


def _user_actor(row: dict) -> str:
    """The actor's object id when the actor is a user (an application has an `ActorAppId`)."""
    if str(row.get("ActorAppId") or "").strip():
        return ""
    return guid(row.get("ActorId"))


def _revoke_sessions(user: str, after: str, who: str, *, optional: bool = False) -> dict:
    p = _param("user id", user, "log")
    return _item(
        f"Revoke the sessions of {who}" + (", if the author is not expected" if optional else ""),
        verb="entra_revoke_sessions", by="human", why_human=_USER, target=_target("user", user, who),
        params=[p],
        command=f"az rest --method POST --url {GRAPH_URL}/users/{_v(p)}/revokeSignInSessions",
        side_effect=("the user signs in again everywhere, with MFA; an access token already issued "
                     "lives until it expires (60 to 90 min)"),
        rollback="none, nothing to put back: the user signs in again",
        check={"kind": "sessions_revoked", "id": user, "after": after} if user else None,
        optional=optional, verifiable=True)


# ── A credential: added (C2's first rule), or used by an unusual sign-in ───────────────────

def _credential_type(added: str) -> str:
    kt = _KEY_TYPE.search(added or "")
    if kt:
        return "password" if kt.group(1).lower() == "password" else "certificate"
    if re.search(r"issuer|subject|audiences", added or "", re.IGNORECASE):
        return "federated"
    return ""


def _find_key(obj, key_id: str) -> str:
    """'password' or 'certificate' if `key_id` is on the object Graph returned, else ""."""
    if not isinstance(obj, dict):
        return ""
    for field, kind in (("passwordCredentials", "password"), ("keyCredentials", "certificate")):
        for c in obj.get(field) or []:
            if isinstance(c, dict) and guid(c.get("keyId")) == key_id:
                return kind
    return ""


def _candidates(obj) -> list[dict]:
    out = []
    if isinstance(obj, dict):
        for field, kind in (("passwordCredentials", "password"), ("keyCredentials", "certificate")):
            for c in obj.get(field) or []:
                if isinstance(c, dict) and guid(c.get("keyId")):
                    out.append({"keyId": guid(c.get("keyId")), "type": kind,
                                "name": str(c.get("displayName") or "")[:120],
                                "start": when(c.get("startDateTime"))})
    return out[:20]


def _remove_credential(coll: str, oid_p: dict, key_p: dict, ctype: str, name, *, fic_p: dict | None = None,
                       note: str = "", used: bool = False) -> dict:
    """The verb `entra_remove_credential`, on an application or a service principal. `used`: the
    credential a sign-in used (CRD1), not one added."""
    cli = "app" if coll == "applications" else "sp"
    oid = _v(oid_p)
    label = "the application" if coll == "applications" else "the service principal"
    target = _target("application" if coll == "applications" else "servicePrincipal", oid_p["value"], name)
    if ctype == "federated":
        fic = fic_p or _param("federated credential id", "", "", "not read")
        return _item(
            f"Remove the federated credential added to {label} {target['name'] or oid}" + note,
            verb="entra_remove_credential", target=target, params=[oid_p, fic],
            command=f"az ad app federated-credential delete --id {oid} --federated-credential-id {_v(fic)}",
            before=(f"keep its definition: az ad app federated-credential show --id {oid} "
                    f"--federated-credential-id {_v(fic)} > fic-{_v(fic)}.json"),
            side_effect="a federated pipeline (a CI) that uses it stops",
            rollback=f"az ad app federated-credential create --id {oid} --parameters fic-{_v(fic)}.json",
            check=({"kind": "federated_gone", "id": oid_p["value"], "fic_id": fic["value"]}
                   if oid_p["read"] and fic["read"] else None),
            verifiable=True,
            credential="federated",
            find=f"az ad app federated-credential list --id {oid}" if not fic["read"] else "")
    cert = ctype == "certificate"
    secret = ctype == "password"
    what = (("the certificate" if cert else "the secret" if secret else "the credential")
            + (" the sign-in used" if used else " added"))
    return _item(
        f"Remove {what} on {label} {target['name'] or oid}" + note,
        verb="entra_remove_credential", target=target, params=[oid_p, key_p],
        command=f"az ad {cli} credential delete --id {oid} --key-id {_v(key_p)}" + (" --cert" if cert else ""),
        before=(f"keep the public part: az rest --method GET --url \"{GRAPH_URL}/{coll}/{oid}"
                f"?\\$select=keyCredentials\" > keycredentials-{oid}.json" if cert else ""),
        side_effect=("if it is the credential of a legitimate use (a rotation), the application fails at "
                     "its next token; the other credentials stay"),
        rollback=(f"az ad {cli} credential reset --id {oid} --cert @<cert.pem> --append, the public "
                  f"part taken from keycredentials-{oid}.json (a hypothesis, to measure)" if cert
                  else "none: a removed secret never comes back. The owner creates another "
                       f"(az ad {cli} credential reset --id {oid} --append) and hands it out" if secret
                  else "by its type: a secret never comes back; a certificate is put back from its public "
                       "part kept before"),
        check=({"kind": "credential_gone", "collection": coll, "id": oid_p["value"], "key_id": key_p["value"]}
               if oid_p["read"] and key_p["read"] else None),
        verifiable=True,
        credential=ctype,
        find=f"az ad {cli} credential list --id {oid}" + (" --cert" if cert else "") if not key_p["read"] else "")


def _credential_items(row: dict, reads: _Reads) -> list[dict]:
    ttype = str(row.get("TargetType") or "").strip().lower()
    coll = "servicePrincipals" if ttype == "serviceprincipal" else "applications"
    name = row.get("TargetName")
    oid_p = _object_param(row.get("TargetId"), "object id")
    added = str(row.get("CredentialAdded") or "")
    ctype = _credential_type(added)
    key = guid(m.group(1)) if (m := _KEY_ID.search(added)) else ""
    items: list[dict] = []
    note = ""
    obj = UNREAD
    if oid_p["read"]:
        obj = reads.get(f"/{coll}/{oid_p['value']}",
                        {"$select": "id,appId,displayName,passwordCredentials,keyCredentials"})
    if obj is None:
        note = ": the object no longer exists in Graph (deleted?)"
    if ctype == "federated":
        fic_p = _param("federated credential id", "", "", "the log does not give it")
        fic_name = m.group(1) if (m := _FIC_NAME.search(added)) else ""
        if oid_p["read"] and coll == "applications" and fic_name:
            fics = reads.list(f"/applications/{oid_p['value']}/federatedIdentityCredentials")
            if isinstance(fics, list):
                hit = [guid(f.get("id")) for f in fics if str(f.get("name") or "") == fic_name and guid(f.get("id"))]
                fic_p = (_param("federated credential id", hit[0], "graph") if len(hit) == 1 else
                         _param("federated credential id", "", "", f"no federated credential “{fic_name}” "
                                "read on the application (already removed?)"))
            else:
                fic_p = _param("federated credential id", "", "", reads.why or "not read")
        items.append(_remove_credential(coll, oid_p, {}, "federated", name, fic_p=fic_p, note=note))
    else:
        if not key:
            key_p = _param("keyId", "", "", "the log does not name the keyId of the credential added")
        elif isinstance(obj, dict):
            on = _find_key(obj, key)
            ctype = on or ctype
            key_p = (_param("keyId", key, "graph") if on else
                     _param("keyId", key, "log", "not on the object in Graph: already removed?"))
        else:
            key_p = _param("keyId", key, "log", "" if obj is None else
                           f"not confirmed in Graph: {reads.why or 'not read'}")
        it = _remove_credential(coll, oid_p, key_p, ctype, name, note=note)
        if not key_p["read"] and isinstance(obj, dict):
            it["candidates"] = _candidates(obj)
        items.append(it)
    cli = "app" if coll == "applications" else "sp"
    items.append(_item(
        "If the author is not expected: renew the object's other credentials (the attacker may have "
        "read or added others)",
        command=f"az ad {cli} credential list --id {_v(oid_p)}", params=[oid_p], optional=True,
        side_effect="each renewed credential is handed out again to its uses"))
    return items


# CRD1 (#1011): the credentials a card's sign-ins used, as `entra-sp-unusual-signin` keeps them —
# `make_set(ServicePrincipalCredentialKeyId, 5)` by principal and address, projected under this name —,
# and how many of them were made with a federated identity credential (`countif(isnotempty(
# FederatedCredentialId))`): such a sign-in names a keyId that is no credential of the application
# (measured on the canary, 11/11), whose removal would contain nothing.
USED_CREDENTIALS = "CredentialKeyIds"
FEDERATED_SIGNINS = "FederatedSignIns"
_SET_BOUND = 5


def used_credential(row: dict) -> tuple[str, str]:
    """CRD1 (#1011): the one credential the sign-ins of a card used — its keyId — else "" and why.

    The rule keeps the keyIds of the group's sign-ins (`USED_CREDENTIALS`, a set of at most 5): a
    ``dynamic`` column, which the SDK hands on as its JSON text (SLF1b) — decoded by
    `own_channel.json_of`, bounded, never raising (a list, as a test may hold it, read as it is).
    A single value, a GUID: that credential, and its removal is proposed. Two or more (one removed,
    the other still signs in — an empty value counts: a sign-in that named none), none, a value
    that is no GUID (a field of the log is never trusted), an illegible text, the column absent:
    "" — the principal is disabled, as before CRD1. And a sign-in made with a federated identity
    credential, or a count of them not read as zero (`FEDERATED_SIGNINS`): its keyId is no credential
    to remove — the principal is disabled too (review of CRD1)."""
    federated = row.get(FEDERATED_SIGNINS)
    if isinstance(federated, bool) or not isinstance(federated, int):
        return "", "the log does not say whether the sign-in was federated (the column absent or unreadable)"
    if federated != 0:
        return "", ("a sign-in with a federated credential: its keyId is no credential of the "
                    "application, removing it would contain nothing")
    value = row.get(USED_CREDENTIALS)
    if isinstance(value, str):
        value = json_of(value)
    if not isinstance(value, list):
        return "", "the credential used is not read (the column absent or unreadable)"
    if len(value) > 1:
        count = f"at least {_SET_BOUND}" if len(value) >= _SET_BOUND else str(len(value))
        return "", f"these sign-ins used {count} credentials: removing one would not be enough"
    first = value[0] if value else None
    if first is None or not str(first).strip():
        return "", "the log names no credential used"
    key = guid(first) if isinstance(first, str) else ""
    return (key, "") if key else ("", "the log gives as the credential used what is not a keyId")


def _signin_items(row: dict, reads: _Reads) -> list[dict]:
    sp_p = _object_param(row.get("ActorId"), "service principal id")
    name = row.get("ActorName")
    app_id = guid(row.get("ActorAppId"))
    used, why_not = used_credential(row)
    items: list[dict] = []
    sp = UNREAD
    if sp_p["read"]:
        sp = reads.get(f"/servicePrincipals/{sp_p['value']}",
                       {"$select": "id,appId,displayName,accountEnabled,passwordCredentials,keyCredentials"})
    if used:
        app = UNREAD
        if app_id:
            app = reads.get(f"/applications(appId='{app_id}')",
                            {"$select": "id,appId,displayName,passwordCredentials,keyCredentials"})
        on_app, on_sp = _find_key(app, used), _find_key(sp, used)
        key_p = _param("keyId", used, "log", "the credential the sign-in used")
        if on_app and isinstance(app, dict):
            items.append(_remove_credential("applications", _param("object id", guid(app.get("id")), "graph"),
                                            {**key_p, "from": "graph"}, on_app, app.get("displayName") or name,
                                            used=True))
        elif on_sp:
            items.append(_remove_credential("servicePrincipals", sp_p, {**key_p, "from": "graph"}, on_sp, name,
                                            used=True))
        elif app is UNREAD or sp is UNREAD:
            items.append(_remove_credential("applications", _param("object id", "", "", reads.why or "not read"),
                                            key_p, "", name, used=True))
        else:
            # CRD1: Graph read, the keyId on neither object — a federated sign-in names a keyId that is no
            # credential of the application (measured, 11/11), or it is already removed: nothing to remove
            # by it, the principal disabled as before.
            used, why_not = "", ("neither the application nor the principal carries in Graph the keyId the "
                                 "sign-in used (a federated credential, or already removed)")
    if not used:
        items.append(_disable_principal(sp_p, sp, name, "the service principal", note=f": {why_not}"))
    items.append(_item(
        "Renew its other credentials with its owner, if the address is not expected",
        command=f"az ad sp credential list --id {_v(sp_p)}" + (f" ; az ad app credential list --id {app_id}"
                                                                if app_id else ""),
        params=[sp_p], optional=True, side_effect="each renewed credential is handed out again to its uses"))
    return items


def _of(label: str) -> str:
    """« of » before a label (E-6, CRD1; ENG1m: before it, the French contraction « du principal de
    service »): « of the service principal », « of the client application »."""
    return "of " + label


def _disable_principal(sp_p: dict, sp, name, label: str, note: str = "") -> dict:
    enabled = sp.get("accountEnabled") if isinstance(sp, dict) else None
    state = ("it is enabled (read in Graph)" if enabled is True else
             "it is already disabled (read in Graph): nothing to do" if enabled is False else
             "its state is not read: enable it again only if it was enabled before")
    return _item(
        f"Block the sign-in {_of(label)} {str(name or '').strip() or _v(sp_p)}, for the time of the enquiry" + note,
        verb="entra_disable_principal", target=_target("servicePrincipal", sp_p["value"], name), params=[sp_p],
        command=f"az ad sp update --id {_v(sp_p)} --set accountEnabled=false",
        side_effect=("the application stops entirely, for all its users and workloads: "
                     "the legitimate use stops too, the owner decides"),
        rollback=f"az ad sp update --id {_v(sp_p)} --set accountEnabled=true — {state}",
        check={"kind": "disabled", "collection": "servicePrincipals", "id": sp_p["value"]} if sp_p["read"] else None, verifiable=True)
