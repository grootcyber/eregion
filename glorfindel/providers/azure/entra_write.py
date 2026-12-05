"""IR1cf (#1603; docs/design/reponse-identite.md §9.2, §9.14): the one write of the identity executor in
Microsoft Graph — a service principal's ``accountEnabled``, and the reads around it.

        principal(id)        GET   /servicePrincipals/{id}    id, appId, displayName, accountEnabled
        named(name)          GET   /servicePrincipals?$filter=displayName eq '<name>'   (every page)
        set_enabled(id, on)  PATCH /servicePrincipals/{id}    {"accountEnabled": on} — 204 expected

Under the executor's own credential only (its certificate, ``identity_contract.executor_credential``): never
``DefaultAzureCredential``, whose chain reaches the VM's managed identity — the watch's. Its reads go through
``graph.GraphReader`` (Graph's host only, never a redirection followed); its write is built here, on Graph's
host, from an object id checked first, and never follows a redirection either. Nothing else is written: no
credential, no role, no group, no user (§9.10: the 1.0 has one verb and its way back).

The executor calls it only after its guards (glorfindel/identity_executor.py) and after its register says the
verb taken (glorfindel/identity_register.py): a crash between the two never replays it.
"""
from __future__ import annotations

import re

from glorfindel.providers.azure.graph import GRAPH, TIMEOUT_S, GraphReader, Unreadable

_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
SELECT = "id,appId,displayName,accountEnabled"
NAME_MAX = 256                   # an Entra display name holds at most 256 characters


class WriteFailed(Exception):
    """Graph did not say the write done: ``status`` its answer (0 when none). Graph may still have acted."""

    def __init__(self, why: str, status: int = 0):
        super().__init__(why)
        self.status = status


def _oid(object_id) -> str:
    text = str(object_id or "")
    if not _GUID.fullmatch(text):
        raise Unreadable("not an object id: refused before any read", "error")
    return text.lower()


class GraphWriter:
    """The executor's Graph: two reads and one write, on a service principal."""

    def __init__(self, credential, session=None, timeout=TIMEOUT_S):
        self._credential = credential
        self._session = session
        self._timeout = timeout
        self.reader = GraphReader(credential=credential, session=session, timeout=timeout)

    def principal(self, object_id: str) -> dict | None:
        """The principal as Graph says it now — None when Graph says it does not exist, else Unreadable."""
        return self.reader.get(f"/servicePrincipals/{_oid(object_id)}", {"$select": SELECT})

    def named(self, name: str) -> list[dict]:
        """Every principal of the tenant whose display name is ``name`` — one is a name that names one. The
        name is the one Graph gave (``principal``), its quotes doubled (OData), never one typed."""
        text = str(name or "")
        if not text or len(text) > NAME_MAX or any(ord(c) < 32 for c in text):
            raise Unreadable("a display name that cannot be searched for", "error")
        found = self.reader.list("/servicePrincipals", {
            "$filter": "displayName eq '" + text.replace("'", "''") + "'", "$select": "id,appId,displayName"})
        return list(found or [])

    def set_enabled(self, object_id: str, enabled: bool) -> None:
        """``accountEnabled`` set — Graph answered 204, or ``WriteFailed`` (said, Graph may have acted)."""
        import requests
        if not isinstance(enabled, bool):
            raise TypeError("accountEnabled is true or false")
        url = f"{GRAPH}/servicePrincipals/{_oid(object_id)}"
        try:
            token = self.reader._token()
        except Unreadable as e:
            raise WriteFailed(str(e)) from None
        session = self._session or requests
        try:
            r = session.patch(url, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                              json={"accountEnabled": enabled}, timeout=self._timeout, allow_redirects=False)
        except requests.RequestException as e:
            raise WriteFailed(f"Graph not reached for the write ({type(e).__name__}): it may have acted") from None
        status = getattr(r, "status_code", 0)
        if status != 204:
            raise WriteFailed(f"Graph answered {status} to the write, not 204", status)
