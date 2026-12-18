"""CPW1 (#2024) : ce que la carte d'une attribution de rôle lit sur Azure, en lecture seule.

- **Le nom d'un rôle personnalisé** (`RoleDefinitionReader`) : `GET <roleDefinitionId>`, son `roleName`, sous
  `Microsoft.Authorization/roleDefinitions/read` — Reader le donne (hypothèse, à mesurer sur le rôle d'Imladris).
  Un rôle intégré se nomme sans lecture (glorfindel/card_wrote.py, `BUILTIN_ROLES`). L'identifiant vient du corps
  de la requête, un texte du dehors : il n'est lu que s'il a la forme d'une définition de rôle (`ROLE_DEFINITION`,
  celle de flow_access.py), jamais collé tel quel dans une URL. Une réponse qui n'est pas un succès lève
  `ArmReadError`, son statut seul (404 : la définition n'existe plus) ; le message d'ARM n'est jamais repris.
- **Les identités des VM** (`identity_vms`) : le `principal_id` de l'identité système de chaque VM, et celui de
  chacune de ses identités assignées, lus par `virtual_machines.list_all()` (le client de calcul de la watch) —
  pour nommer un principal qui est l'identité d'une VM. Une section qu'Azure n'a pas rendue est None, jamais
  une table vide.

Ni l'un ni l'autre n'est une action : hors de la façade `glorfindel.actions`.
"""
from __future__ import annotations

import logging
import re

from glorfindel.providers.azure.subscriptions import ARM, ArmReadError

logger = logging.getLogger(__name__)

API_VERSION = "2022-04-01"
# A short read: the poller waits on it the first time a custom role is seen (then the cache answers).
TIMEOUT_S = (5, 15)
ROLE_DEFINITION = re.compile(
    r"^(/subscriptions/[0-9a-fA-F-]{36}|/providers/Microsoft\.Management/managementGroups/[A-Za-z0-9_.()-]{1,90})?"
    r"/providers/Microsoft\.Authorization/roleDefinitions/[0-9a-fA-F-]{36}$", re.I)


class RoleDefinitionReader:
    """Lit le `roleName` d'une définition de rôle. `credential` : celui de la watch (par défaut, créé à la
    première lecture) ; `get` : le `requests.get` d'un test."""

    def __init__(self, credential=None, get=None) -> None:
        self._credential = credential
        self._get = get

    def _token(self) -> str:
        if self._credential is None:
            from azure.identity import DefaultAzureCredential
            self._credential = DefaultAzureCredential()
        return self._credential.get_token(f"{ARM}/.default").token

    def __call__(self, role_definition_id: str) -> str:
        """Le `roleName` tel qu'ARM le rend. Lève ValueError sur un identifiant d'une autre forme,
        ArmReadError sur un refus (son statut), RuntimeError sur une réponse sans nom."""
        if not ROLE_DEFINITION.match(role_definition_id or ""):
            raise ValueError("not a role definition id")
        get = self._get
        if get is None:
            import requests
            get = requests.get
        r = get(f"{ARM}{role_definition_id}", params={"api-version": API_VERSION},
                headers={"Authorization": f"Bearer {self._token()}"}, timeout=TIMEOUT_S)
        if not r.ok:
            code = ""
            try:
                code = str(((r.json() or {}).get("error") or {}).get("code") or "")
            except (ValueError, AttributeError):
                pass
            raise ArmReadError(r.status_code, code[:60])
        body = r.json()
        props = body.get("properties") if isinstance(body, dict) else None
        name = props.get("roleName") if isinstance(props, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise RuntimeError("ARM's answer has no roleName")
        return name


def identity_vms(compute) -> dict | None:
    """principal id (minuscules) → [[id de la VM (minuscules), "system" | "user"], …] ; None quand Azure n'a
    pas rendu la liste des VM."""
    def low(v) -> str:
        return str(v or "").strip().rstrip("/").lower()
    try:
        out: dict[str, list] = {}
        for vm in compute.virtual_machines.list_all():
            ident = getattr(vm, "identity", None)
            if ident is None or not low(getattr(vm, "id", None)):
                continue
            pairs = [(getattr(ident, "principal_id", None), "system")]
            pairs += [(getattr(u, "principal_id", None), "user")
                      for u in (getattr(ident, "user_assigned_identities", None) or {}).values()]
            for pid, kind in pairs:
                if low(pid) and [low(vm.id), kind] not in out.setdefault(low(pid), []):
                    out[low(pid)].append([low(vm.id), kind])
        return out
    except Exception as e:
        logger.warning("control-plane topology: the VMs' identities unread (%s)", type(e).__name__)
        return None
