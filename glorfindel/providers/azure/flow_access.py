"""SEC-A3f (#1405, Partie de #632): what the reader of the flows' blobs reads on Azure Resource Manager, in REST,
read-only, with the watch's identity (`Reader` suffices) — docs/design/corroboration.md, §3.5, §3.10, CR15.

- **The VM's cards** (`interfaces`): the VM of the registry, by its resource id, never what the line writes —
  each of its network cards, its MAC (its blob) and every private address of its configurations (§3.10:
  « l'une des adresses de l'une des interfaces de la VM du registre », as the isolation reads them). A card
  that names another VM, an address or a MAC that does not read: `AccessError`, the line `unknown`.
- **The writers of the account** (`writers`, CR15): the account's own `allowSharedKeyAccess` (a key or a SAS
  put on a VM would write) and its features that write beside the roles (`FEATURES`: POSIX ACLs, SFTP, local
  users, NFS v3), then every role assignment on the account, **above it** (its group, its subscription, the
  management groups) **and below it** (a container, a blob: the listing without a filter) given to an identity
  of a VM of the registry (its system-assigned identity, each user-assigned one), whose role writes the data or
  leads to it: a write of the blobs, `listKeys`, a SAS, the account rewritten, a local user, a role assignment
  or a role definition written. One: the source is refused — « compte des flux écrit depuis une VM ». A read
  that fails (`AccessError`): refused too, for a short while (the caller retries).

What is left open, said in the threat model: an identity of a VM that is a member of an Entra group which
writes (Graph is not read here), and a condition on an assignment (read as no condition: refused).
"""
from __future__ import annotations

import re
from urllib.parse import quote

from eregion_core.next_link import NotALink, next_link
from glorfindel.providers.azure.flow_records import canon_ip, mac
from glorfindel.providers.azure.sdk import REST_TIMEOUT_S
from glorfindel.providers.azure.subscriptions import ARM, ArmReadError

API = {"vm": "2024-07-01", "vmss": "2024-07-01", "nic": "2024-05-01", "storage": "2023-05-01",
       "authorization": "2022-04-01", "arc": "2022-12-27"}
PAGES_MAX = 20                  # the pages of role assignments read at most (past them: refused, unread)
_SEG = r"[A-Za-z0-9_.()-]{1,90}"
_SUB = r"/subscriptions/[0-9a-fA-F-]{36}"
_VM = re.compile(rf"^{_SUB}/resourceGroups/{_SEG}/providers/Microsoft\.Compute/virtualMachines/{_SEG}$", re.I)
_VMSS_VM = re.compile(rf"^({_SUB}/resourceGroups/{_SEG}/providers/Microsoft\.Compute/virtualMachineScaleSets/"
                      rf"{_SEG})/virtualMachines/[0-9A-Za-z_-]{{1,90}}$", re.I)
_ARC = re.compile(rf"^{_SUB}/resourceGroups/{_SEG}/providers/Microsoft\.HybridCompute/machines/{_SEG}$", re.I)
_NIC = re.compile(rf"^{_SUB}/resourceGroups/{_SEG}/providers/Microsoft\.Network/networkInterfaces/{_SEG}$", re.I)
_ROLE = re.compile(r"^(/subscriptions/[0-9a-fA-F-]{36}|/providers/Microsoft\.Management/managementGroups/"
                   r"[A-Za-z0-9_.()-]{1,90})?/providers/Microsoft\.Authorization/roleDefinitions/[0-9a-fA-F-]{36}$",
                   re.I)
# What writes the blobs, or leads to it (CR15): « une écriture de données ou `listKeys` », and the ways to either.
WRITE_DATA = (
    "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/write",
    "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/add/action",
    "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/move/action",
)
WRITE_PLANE = (
    "Microsoft.Storage/storageAccounts/listKeys/action",
    "Microsoft.Storage/storageAccounts/regenerateKey/action",
    "Microsoft.Storage/storageAccounts/ListAccountSas/action",
    "Microsoft.Storage/storageAccounts/ListServiceSas/action",
    "Microsoft.Storage/storageAccounts/write",
    "Microsoft.Storage/storageAccounts/localusers/write",
    "Microsoft.Storage/storageAccounts/localusers/regeneratePassword/action",
    "Microsoft.Storage/storageAccounts/localusers/listKeys/action",
    "Microsoft.Authorization/roleAssignments/write",
    "Microsoft.Authorization/roleDefinitions/write",       # a role it holds, rewritten to write
)


class AccessError(RuntimeError):
    """What this reader could not read on Azure: the line `unknown`, never a proof."""


class Arm:
    """GETs on Azure Resource Manager: `credential` the watch's (created at the first read), `get` a test's."""

    def __init__(self, credential=None, get=None) -> None:
        self._credential, self._get = credential, get

    def _token(self) -> str:
        if self._credential is None:
            from azure.identity import DefaultAzureCredential
            self._credential = DefaultAzureCredential()
        return self._credential.get_token(f"{ARM}/.default").token

    def json(self, path: str, api: str, params: dict | None = None) -> dict:
        get = self._get
        if get is None:
            import requests
            get = requests.get
        url = path if path.startswith(ARM + "/") else ARM + quote(path, safe="/()")
        r = get(url, params={"api-version": api, **(params or {})} if not path.startswith(ARM + "/") else None,
                headers={"Authorization": f"Bearer {self._token()}"}, timeout=REST_TIMEOUT_S)
        if not r.ok:
            code = ""
            try:
                code = str(((r.json() or {}).get("error") or {}).get("code") or "")
            except (ValueError, AttributeError):
                pass
            raise ArmReadError(r.status_code, code[:60])
        body = r.json()
        if not isinstance(body, dict):
            raise AccessError("an answer of ARM that is not an object")
        return body


def _said(exc: BaseException) -> str:
    code = getattr(exc, "status_code", None)
    return f"HTTP {code} {exc}" if code else f"{type(exc).__name__}: {str(exc)[:120]}"


# ── The VM's cards ───────────────────────────────────────────────────────────────────────────────

def interfaces(arm: Arm, resource_id: str) -> list[tuple[str, frozenset]]:
    """[(MAC, its private addresses)] of every card of the VM of the registry — never empty."""
    if not _VM.match(resource_id or ""):
        raise AccessError("not a virtual machine's resource id: its cards are not read by this version")
    try:
        vm = arm.json(resource_id, API["vm"])
    except Exception as exc:
        raise AccessError(f"the VM unread ({_said(exc)})") from None
    refs = ((vm.get("properties") or {}).get("networkProfile") or {}).get("networkInterfaces") or []
    out = []
    for ref in refs if isinstance(refs, list) else []:
        nic_id = str((ref or {}).get("id") or "")
        if not _NIC.match(nic_id):
            raise AccessError("a card of the VM whose id does not read")
        try:
            nic = arm.json(nic_id, API["nic"]).get("properties") or {}
        except Exception as exc:
            raise AccessError(f"a card of the VM unread ({_said(exc)})") from None
        owner = str((nic.get("virtualMachine") or {}).get("id") or "")
        if owner.rstrip("/").lower() != resource_id.rstrip("/").lower():
            raise AccessError("a card listed by the VM names another VM")
        card = mac(nic.get("macAddress"))
        ips = frozenset(a for c in nic.get("ipConfigurations") or []
                        if (a := canon_ip(((c or {}).get("properties") or {}).get("privateIPAddress") or "")))
        if not card or not ips:
            raise AccessError("a card of the VM without its MAC or its private addresses")
        out.append((card, ips))
    if not out:
        raise AccessError("the VM has no network card read")
    return out


# ── The writers of the account (CR15) ───────────────────────────────────────────────────────────

def identities(arm: Arm, resource_id: str) -> dict[str, str]:
    """{principal id: what it is} — the system-assigned identity and each user-assigned one of a machine of the
    registry (a VM, a scale set's instance by its set, an Arc machine). A machine gone (404) has none."""
    rid = (resource_id or "").rstrip("/")
    vmss = _VMSS_VM.match(rid)
    if _VM.match(rid):
        path, api = rid, API["vm"]
    elif vmss:
        path, api = vmss.group(1), API["vmss"]
    elif _ARC.match(rid):
        path, api = rid, API["arc"]
    else:
        raise AccessError(f"{rid[-60:] or '?'}: a machine whose identity this version does not read")
    try:
        body = arm.json(path, api)
    except ArmReadError as exc:
        if exc.status_code == 404:
            return {}
        raise AccessError(f"the identity of {rid.rsplit('/', 1)[-1]} unread ({_said(exc)})") from None
    ident = body.get("identity") or {}
    name = rid.rsplit("/", 1)[-1]
    out = {}
    if ident.get("principalId"):
        out[str(ident["principalId"]).lower()] = f"{name} (its identity)"
    for uid, u in (ident.get("userAssignedIdentities") or {}).items():
        if isinstance(u, dict) and u.get("principalId"):
            out[str(u["principalId"]).lower()] = f"{name} ({str(uid).rsplit('/', 1)[-1]})"
    return out


def _matches(pattern: str, action: str) -> bool:
    rx = "^" + ".*".join(re.escape(p) for p in str(pattern).split("*")) + "$"
    return re.match(rx, action, re.I) is not None


def grants(permissions) -> list[str]:
    """The actions of WRITE_DATA and WRITE_PLANE a role's permissions allow (its `not` lists taken off)."""
    out = []
    for p in permissions if isinstance(permissions, list) else []:
        if not isinstance(p, dict):
            continue
        for allowed, denied, wanted in (("actions", "notActions", WRITE_PLANE),
                                        ("dataActions", "notDataActions", WRITE_DATA)):
            for action in wanted:
                if any(_matches(x, action) for x in p.get(allowed) or []) and \
                        not any(_matches(x, action) for x in p.get(denied) or []):
                    out.append(action)
    return sorted(set(out))


# The account's features through which a principal writes beside RBAC (CR15): POSIX ACLs (a hierarchical
# namespace), SFTP and its local users, NFS v3 — each one on: the account is no proof.
FEATURES = ("isHnsEnabled", "isSftpEnabled", "isLocalUserEnabled", "isNfsV3Enabled")


def writers(arm: Arm, storage_id: str, principals: dict[str, str]) -> str:
    """Why the account cannot be a proof — "" when no identity of a VM of the registry can write it (CR15). Every
    assignment on the account, above it (its group, the subscription, the management groups) **and below it** (a
    container, a blob): the listing without a filter. The role definitions read anew at each check (a custom role
    rewritten since is read as it is now). A read that fails: `AccessError` (the caller retries soon)."""
    try:
        acct = arm.json(storage_id, API["storage"]).get("properties") or {}
    except Exception as exc:
        raise AccessError(f"the account of the flows unread ({_said(exc)})") from None
    if acct.get("allowSharedKeyAccess") is not False:
        return ("the account of the flows allows its shared keys (allowSharedKeyAccess): a key or a SAS put on a "
                "VM would write it")
    on = [f for f in FEATURES if acct.get(f) is True]
    if on:
        return f"the account of the flows lets write beside its roles ({', '.join(on)})"
    roles: dict = {}
    url, params, pages = f"{storage_id}/providers/Microsoft.Authorization/roleAssignments", {}, 0
    while url:
        pages += 1
        if pages > PAGES_MAX:
            return f"more than {PAGES_MAX} pages of role assignments: not all read"
        try:
            body = arm.json(url, API["authorization"], params)
        except Exception as exc:
            raise AccessError(f"the role assignments of the account unread ({_said(exc)})") from None
        for a in body.get("value") or []:
            props = (a or {}).get("properties") or {}
            who = principals.get(str(props.get("principalId") or "").lower())
            if not who:
                continue
            role_id = str(props.get("roleDefinitionId") or "")
            if not _ROLE.match(role_id):
                return f"{who}: a role assignment whose role does not read"
            if role_id.lower() not in roles:
                try:
                    roles[role_id.lower()] = arm.json(role_id, API["authorization"]).get("properties") or {}
                except Exception as exc:
                    raise AccessError(f"{who}: its role unread ({_said(exc)})") from None
            role = roles[role_id.lower()]
            found = grants(role.get("permissions"))
            if found:
                scope = str(props.get("scope") or "?")
                return (f"the account of the flows written from a VM: {who} holds "
                        f"'{str(role.get('roleName') or role_id.rsplit('/', 1)[-1])[:60]}' at "
                        f"{'/'.join(scope.split('/')[-2:])[:80]} ({found[0].rsplit('/', 2)[-2]}/"
                        f"{found[0].rsplit('/', 1)[-1]})")
        try:                            # the end: no nextLink, null or "" — nothing else (PGN1)
            url, params = next_link(body), None
        except NotALink:
            return "a page of role assignments whose nextLink is no address: not all read"
        if url and not url.startswith(ARM + "/"):
            return "a page of role assignments outside Azure Resource Manager"
    return ""
