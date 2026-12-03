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
languages' SDKs), never `DefaultAzureCredential`. Not the second: it lives in the watch, which the VM's
token point answers, by design.

**What of the environment the SDK still reads, and what is done with it** (azure-identity 1.26,
`MsalCredential`): the authority, from `AZURE_AUTHORITY_HOST` when none is given — pinned here to the
public cloud's (`AUTHORITY`), the one `graph.microsoft.com` trusts, so the watch's environment cannot send
the request of the metadata to another cloud (MSAL posts the token's request where those metadata say,
trusted over TLS: `authority.py`); a regional token service, from `AZURE_REGIONAL_AUTHORITY_NAME` (read
by azure-identity when the credential is built) or `MSAL_FORCE_REGION` (read by MSAL at the first token), with
no argument of the SDK to override either — present, even empty, in the process or in the environment the
reader is declared in, when its credential is about to be built: the reader refuses to ask for a token at
all (`right`, the variable named); and the region turned off on its credential built (`central_only`), so
that one set later — on the next token, the next renewal — is never refused by name but changes nothing:
the request stays central. Both shared with the executors by certificate (`authority.py`, CERT2).
Its tenant, its client id and its certificate come from its own variables only.

**Its token, checked at every read** (`refusal`), before any call to Graph — every page of a list too, each
GET asks for the token again and judges it: an application's token (no `scp`, even empty), of the test
tenant (`tid`), of the reader's application (one client id: `appid` in a v1 token, `azp` in a v2 one, two
that differ refused), carrying
`Application.Read.All` and nothing else (`roles`; H-m: enough to read an application, its principal and
`accountEnabled`, no write), and no directory role beyond the defaults every application has (`wids`).
Anything else — another tenant, another application, a right wider than reading, a user's token — and
the read is `Unreadable` (`right`), why said: the plan marks each parameter « not read », Verify says
« unreadable », never « held ».

What is not configured — a variable absent, empty or not an id, the tenants equal, no certificate file —
gives no reader: `NoGraph`, each reason said. Never a fallback on the watch's reader.

A new credential for each reader (a card's plan, one Verify): its token is asked for each time, a card of
the test tenant is rare. Paged lists are `GraphReader.list`'s, with PGN1's end of a list
(`eregion_core/next_link.py`): a page whose next link is no address is a list not read whole.
"""
from __future__ import annotations

import os
import re

from eregion_core.identity_tenant import TEST_TENANT_ENV, tenants
from eregion_core.inscription import token_claims
from eregion_core.never_target import guid
from eregion_core.orodruin import APP_DEFAULT_WIDS

from glorfindel.providers.azure.authority import REGIONAL_ENV  # noqa: F401 (its tests read it here)
from glorfindel.providers.azure.authority import AUTHORITY, RegionalRefused, central_only, refuse_regional
from glorfindel.providers.azure.graph import SCOPE, GraphReader, NoGraph, Unreadable

CLIENT_ENV = "EREGION_DIR_READER_CLIENT_ID"
CERTIFICATE_ENV = "EREGION_DIR_READER_CERTIFICATE"
CERTIFICATE_DEFAULT = "/root/.eregion/dir-reader/reader.pem"    # docker-compose.yml, IR1ci
READ_RIGHT = "Application.Read.All"         # the one right its token carries (§9.3, H-m)
_RIGHT_NAME = re.compile(r"[A-Za-z0-9._]{1,80}")


def _said(names) -> str:
    """Rights a token names, as they may be said: Graph's permission names, nothing else copied."""
    every = {str(x) for x in names}
    shown = sorted(n for n in every if _RIGHT_NAME.fullmatch(n))[:5]
    rest = len(every) - len(shown)
    return ", ".join(shown) + (f" and {rest} other(s)" if rest else "")


def _client_of(claims: dict) -> str:
    """The one client id the token names, "" when it is not one: the claim its version names (`appid` in v1,
    `azp` in v2) missing, or two that differ."""
    named = {k: guid(claims[k]) for k in ("appid", "azp") if k in claims}
    wanted = {"1.0": "appid", "2.0": "azp"}.get(str(claims.get("ver") or ""))
    if wanted and wanted not in named:
        return ""
    ids = set(named.values())
    return ids.pop() if len(ids) == 1 else ""


def refusal(claims, tenant: str, client: str) -> str:
    """Why this token is not the reader's (one reason), "" when it is: the test tenant's, the reader's
    application's, `Application.Read.All` alone. Read from its claims, no call."""
    if not guid(tenant) or not guid(client):
        return "the reader's tenant or client id is not set: no token is the reader's"
    if not isinstance(claims, dict):
        return "its token is not readable"
    if "scp" in claims:
        return "a user's token (scopes), not the reader's application"
    if guid(claims.get("tid")) != tenant:
        return f"a token of another tenant than the test tenant ({TEST_TENANT_ENV})"
    named = _client_of(claims)
    if not named:
        return "its token names no single client id (appid, azp): not the reader's for sure"
    if named != client:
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

    def __init__(self, tenant: str, client: str, certificate: str, credential=None, session=None, env=None):
        super().__init__(credential=credential, session=session)
        self.tenant, self.client, self.certificate = tenant, client, certificate
        self.env = env          # the environment it was declared in, judged too (XR-CERT2b)

    def _token(self) -> str:
        try:
            if self._credential is None:
                refuse_regional("the test tenant's reader", self.env)
                from azure.identity import CertificateCredential
                self._credential = central_only(
                    CertificateCredential(self.tenant, self.client, authority=AUTHORITY,
                                          certificate_path=self.certificate), "the test tenant's reader")
            token = self._credential.get_token(SCOPE).token
            claims = token_claims(token)
        except Unreadable:
            raise
        except RegionalRefused as exc:
            raise Unreadable(f"{exc} (in the watch, as the reader's credential is built; once built, the region "
                             "stays off on it)", "right") from None
        except Exception as exc:
            raise Unreadable(f"the test tenant's reader: its token unavailable ({type(exc).__name__})",
                             "right") from None
        why = refusal(claims, self.tenant, self.client)
        if why:
            raise Unreadable(f"the test tenant's reader refused: {why}", "right")
        return token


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
    return TenantReader(*got, env=env)
