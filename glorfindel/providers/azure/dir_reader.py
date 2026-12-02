"""The watch's reader of the test tenant's directory (IR1cg, #1509; docs/design/reponse-identite.md §9.3,
§9.5, Q9.7): Microsoft Graph of the test tenant, read only, with the certificate of the reader's own
application — never the watch's identity, which is the real tenant's.

Lighthouse delegates Azure roles, nothing of Entra ID (hypothesis H-a): the watch reads the test tenant's
`AuditLogs` through it, never its Graph. A card of a rule on the dedicated backend `dir_tenant` (IR1ca)
is read here alone (`graph.reader_for`): its plan (the application, its principal, `accountEnabled`) and
its « Verify » (`accountEnabled` read again after the act: « held » or « not held »).

        variable                          what it names
        EREGION_DIR_READER_CLIENT_ID      the reader's application (client) id, in the test tenant
        EREGION_DIR_READER_CERTIFICATE    the file of its key and its certificate (default: the path the
                                          compose mounts, read only, in the watch alone — IR1ci)
        EREGION_IDENTITY_TENANT_ID        the test tenant, the one it reads (IR1cb, eregion_core/identity_tenant.py)
        EREGION_TENANT_ID                 the real tenant: compared, never read with this certificate

Its locks (§9.3): the tenant boundary (1, Microsoft's: H-b), the two tenants compared (4: absent, empty,
not an object id, or equal — refused, `identity_tenant.tenants`), and half of the third: it takes its
certificate alone (`CertificateCredential` of azure.identity — the `ClientCertificateCredential` of other
languages' SDKs), never `DefaultAzureCredential` nor an `AZURE_*` variable. Not the second: it lives in
the watch, which the VM's token point answers, by design.

**Its token, checked at every read** (`refusal`), before any call to Graph: an application's token (no
`scp`), of the test tenant (`tid`), of the reader's application (`appid`, `azp`), carrying
`Application.Read.All` and nothing else (`roles`; H-m: enough to read an application, its principal and
`accountEnabled`, no write), and no directory role beyond the defaults every application has (`wids`).
Anything else — another tenant, another application, a right wider than reading, a user's token — and
the read is `Unreadable` (`right`), why said: the plan marks each parameter « not read », Verify says
« unreadable », never « held ».

What is not configured — a variable absent, empty or not an id, the tenants equal, no certificate file —
gives no reader: `NoGraph`, each reason said. Never a fallback on the watch's reader.

A new credential for each reader (a card's plan, one Verify): its token is asked for each time, a card of
the test tenant is rare. Paged lists are `GraphReader.list`'s, a page whose next link is no address
refused (PGN1's rule, `TenantReader._get`).
"""
from __future__ import annotations

import os
import re

from eregion_core.identity_tenant import TEST_TENANT_ENV, tenants
from eregion_core.inscription import token_claims
from eregion_core.never_target import guid
from eregion_core.orodruin import APP_DEFAULT_WIDS

from glorfindel.providers.azure.graph import SCOPE, GraphReader, NoGraph, Unreadable

CLIENT_ENV = "EREGION_DIR_READER_CLIENT_ID"
CERTIFICATE_ENV = "EREGION_DIR_READER_CERTIFICATE"
CERTIFICATE_DEFAULT = "/root/.eregion/dir-reader/reader.pem"    # docker-compose.yml, IR1ci
NEXT_LINK = "@odata.nextLink"
READ_RIGHT = "Application.Read.All"         # the one right its token carries (§9.3, H-m)
_RIGHT_NAME = re.compile(r"[A-Za-z0-9._]{1,80}")


def _said(names) -> str:
    """Rights a token names, as they may be said: Graph's permission names, nothing else copied."""
    shown = sorted({n for n in (str(x) for x in names) if _RIGHT_NAME.fullmatch(n)})
    rest = len({str(x) for x in names}) - len(shown)
    return ", ".join(shown[:5]) + (f" and {rest} other(s)" if rest else "")


def refusal(claims, tenant: str, client: str) -> str:
    """Why this token is not the reader's (one reason), "" when it is: the test tenant's, the reader's
    application's, `Application.Read.All` alone. Read from its claims, no call."""
    if not isinstance(claims, dict):
        return "its token is not readable"
    if claims.get("scp"):
        return "a user's token (scopes), not the reader's application"
    if guid(claims.get("tid")) != tenant:
        return f"a token of another tenant than the test tenant ({TEST_TENANT_ENV})"
    if guid(claims.get("appid") or claims.get("azp")) != client:
        return f"a token of another application than the reader ({CLIENT_ENV})"
    roles, wids = claims.get("roles", []), claims.get("wids", [])
    if not isinstance(roles, list) or not isinstance(wids, list):
        return "its token's roles are not lists"
    more = {str(r) for r in roles} - {READ_RIGHT}
    if more:
        return f"its token carries more than {READ_RIGHT} ({_said(more)}): a right wider than reading"
    if READ_RIGHT not in roles:
        return f"its token does not carry {READ_RIGHT}"
    if {str(w).lower() for w in wids} - APP_DEFAULT_WIDS:
        return "its token carries a directory role: a right wider than reading"
    return ""


class TenantReader(GraphReader):
    """GET on the test tenant's Graph, with the reader's certificate; its token checked before any read."""

    def __init__(self, tenant: str, client: str, certificate: str, credential=None, session=None):
        super().__init__(credential=credential, session=session)
        self.tenant, self.client, self.certificate = tenant, client, certificate

    def _token(self) -> str:
        try:
            if self._credential is None:
                from azure.identity import CertificateCredential
                self._credential = CertificateCredential(self.tenant, self.client,
                                                         certificate_path=self.certificate)
            token = self._credential.get_token(SCOPE).token
            claims = token_claims(token)
        except Exception as exc:
            raise Unreadable(f"the test tenant's reader: its token unavailable ({type(exc).__name__})",
                             "right") from None
        why = refusal(claims, self.tenant, self.client)
        if why:
            raise Unreadable(f"the test tenant's reader refused: {why}", "right")
        return token

    def _get(self, url: str, params: dict | None, deadline: float | None = None, page: int = 0):
        """PGN1's rule (#1501), until `GraphReader.list` reads it from eregion_core/next_link.py: a page's
        `@odata.nextLink` absent, null or "" ends its list, a text is the next page; anything else (a
        list, false, 0) is a list not read whole — `Unreadable`, never « the end »."""
        body = super()._get(url, params, deadline, page)
        nxt = body.get(NEXT_LINK) if isinstance(body, dict) else None
        if nxt is not None and not isinstance(nxt, str):
            raise Unreadable(f"a {NEXT_LINK} that is no address ({type(nxt).__name__}): the list not read whole",
                             "error")
        return body


def declared(env=None) -> tuple[tuple[str, str, str] | None, list[str]]:
    """(the test tenant, the reader's client id, its certificate's path), or why it cannot be had."""
    env = os.environ if env is None else env
    tenant, _real, why = tenants(env)
    raw = str(env.get(CLIENT_ENV) or "").strip()
    client = guid(raw)
    if not client:
        why.append(f"{CLIENT_ENV} is {'not an object id' if raw else 'absent or empty'}")
    path = str(env.get(CERTIFICATE_ENV) or "").strip() or CERTIFICATE_DEFAULT
    if not os.path.isfile(path):
        why.append(f"no certificate file where {CERTIFICATE_ENV} says (the gesture 2 of §9.6 not done?)")
    if why:
        return None, why
    return (tenant, client, path), []


def reader(env=None):
    """The watch's reader of the test tenant, or `NoGraph` with why — never the watch's own reader."""
    got, why = declared(env)
    if got is None:
        return NoGraph("the test tenant's reader is not configured: " + "; ".join(why))
    return TenantReader(*got)
