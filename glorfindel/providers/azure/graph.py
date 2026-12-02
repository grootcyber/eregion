"""Microsoft Graph, read only (IR1a, docs/design/reponse-identite.md §3.4) — the one place Eregion
reads Entra ID's objects: the parameters of an identity card's plan (the object's id, a keyId, a
grant's or an assignment's id) and its check after a human's gesture.

Read only by construction: this module has a GET and nothing else — no POST, PATCH, PUT or DELETE
is written here, and tests/unit/test_identity_plan.py keeps it so. The watch's identity reads
Graph with `Application.Read.All`, `DelegatedPermissionGrant.Read.All`,
`RoleManagement.Read.Directory` and `User.Read.All` (docs/operations.md, « Identités Azure »; the
exact rights are hypothesis 10, to measure). Without them — Imladris today —, every read is
`Unreadable`, and says why: the plan keeps what the log gives, each parameter not read marked
so, and a check is never « held ».

What a read answers:
  - the object, a dict;
  - None: Graph says it does not exist (404) — an absence is an answer (a grant removed);
  - `Unreadable`: a right missing (401, 403), an error (429, 5xx, an answer that is no JSON,
    a token that cannot be had), a delay (no connection, no answer in time), or a list
    longer than `MAX_PAGES` (an absence in it could not be told).
    When Graph answered, it says its status and its error code (`error.code`, filtered by
    `eregion_core.inscription.graph_error_code`: letters and `_` only, never copied raw), and the page of
    a list that answered so — a caller may read one exact answer of the first page as « none »
    (IDI1p: a tenant without PIM, `no_pim_license`), never another;
  - `Unreadable` too: a page whose `@odata.nextLink` is neither absent, null, "" nor an address
    (PGN1, `eregion_core/next_link.py`) — never « the end » of the list.

Only Graph's own host is ever called: a path is a path (`/applications/<id>`), a next page is
followed only on that host, and a redirection never (`allow_redirects=False`: a 3xx is an error).
The time: 5 s to connect and 15 s for each wait on the socket (not for the whole answer); the
token's own fetch has no bound here; a plan's reads have one budget in all (`deadline`).
"""
from __future__ import annotations

import re

from eregion_core.inscription import graph_error_code
from eregion_core.next_link import GRAPH_KEY, NotALink, next_link

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPE = "https://graph.microsoft.com/.default"
# Connection in 5 s, an answer in 15 s: a button the operator waits on, and a card being written.
# The 15 s bound each wait on the socket (requests' read timeout), not the whole answer; getting
# the token (azure.identity) has no bound of its own. A caller's `deadline` bounds its reads in all.
TIMEOUT_S = (5, 15)
MAX_PAGES = 5


class Unreadable(Exception):
    """Graph could not be read. `kind`: `right` (401, 403), `error`, `delay`, `off` (no reader:
    a dry run, the tests). Never read as « held ». When Graph answered: its `status`, its error
    `code` (filtered: `graph_error_code`), and the `page` of a list it answered so (0 the first)."""

    def __init__(self, why: str, kind: str = "error", *, status: int = 0, code: str = "", page: int = 0):
        super().__init__(why)
        self.kind = kind
        self.status, self.code, self.page = status, code, page


class NoGraph:
    """A reader that reads nothing, and says why: a dry run, the tests."""

    def __init__(self, why: str):
        self.why = why

    def get(self, path: str, params: dict | None = None, deadline: float | None = None):
        raise Unreadable(self.why, "off")

    def list(self, path: str, params: dict | None = None, deadline: float | None = None):
        raise Unreadable(self.why, "off")


class GraphReader:
    """GET on Microsoft Graph, with the process's identity (DefaultAzureCredential: the managed
    identity on Imladris, a service principal or `az login` elsewhere)."""

    def __init__(self, credential=None, session=None, timeout=TIMEOUT_S):
        self._credential = credential
        self._session = session
        self._timeout = timeout

    def _token(self) -> str:
        try:
            if self._credential is None:
                from azure.identity import DefaultAzureCredential
                self._credential = DefaultAzureCredential()
            return self._credential.get_token(SCOPE).token
        except Exception as exc:
            raise Unreadable(f"Graph token unavailable ({type(exc).__name__})", "right") from None

    def _get(self, url: str, params: dict | None, deadline: float | None = None, page: int = 0):
        if not url.startswith(GRAPH + "/"):
            raise Unreadable("an address outside Graph, refused", "error")
        import time

        import requests
        session = self._session or requests
        timeout = self._timeout
        if deadline is not None:        # the caller's budget in all (a plan: entra_items.PLAN_BUDGET_S)
            left = deadline - time.monotonic()
            if left <= 0:
                raise Unreadable("Graph read budget spent", "delay")
            timeout = (min(timeout[0], left), min(timeout[1], left))
        try:
            r = session.get(url, headers={"Authorization": f"Bearer {self._token()}"},
                            params=params, timeout=timeout, allow_redirects=False)
        except requests.Timeout:
            raise Unreadable(f"Graph did not answer in time ({self._timeout[1]} s)", "delay") from None
        except requests.ConnectionError:
            raise Unreadable(f"Graph unreachable in {self._timeout[0]} s", "delay") from None
        except requests.RequestException as exc:
            raise Unreadable(f"Graph: {type(exc).__name__}", "error") from None
        status = getattr(r, "status_code", 0)
        if status == 404:
            return None
        code = graph_error_code(r) if status != 200 else ""
        said = f"{status}{' ' + code if code else ''}"
        if status in (401, 403):
            raise Unreadable(f"missing right on Graph ({said})", "right", status=status, code=code, page=page)
        if 300 <= status < 400:         # never followed: Graph's answer is on Graph's host, or none
            raise Unreadable(f"Graph answered with a redirection ({said}): not followed", "error",
                             status=status, code=code, page=page)
        if status != 200:
            raise Unreadable(f"Graph answered {said}", "error", status=status, code=code, page=page)
        try:
            body = r.json()
        except Exception:
            raise Unreadable("Graph's answer unreadable (not JSON)", "error") from None
        if not isinstance(body, dict):
            raise Unreadable("Graph's answer unreadable (not an object)", "error")
        return body

    def get(self, path: str, params: dict | None = None, deadline: float | None = None):
        """The object at `path`, None if Graph says it does not exist, else `Unreadable`.
        `deadline` (time.monotonic): no read past it, each socket wait bounded by what is left."""
        if not path.startswith("/") or "://" in path:
            raise Unreadable("Graph path refused", "error")
        return self._get(GRAPH + path, params, deadline)

    def list(self, path: str, params: dict | None = None, deadline: float | None = None) -> list[dict] | None:
        """Every item of a collection (its pages followed, at most `MAX_PAGES`), None if the
        collection's owner does not exist."""
        body = self.get(path, params, deadline)
        if body is None:
            return None
        items = list(body.get("value") or [])
        for page in range(1, MAX_PAGES):
            nxt = _next_page(body)
            if nxt is None:
                return [i for i in items if isinstance(i, dict)]
            body = self._get(str(nxt), None, deadline, page)
            if body is None:
                return None
            items += list(body.get("value") or [])
        if _next_page(body) is not None:
            raise Unreadable(f"a Graph list beyond {MAX_PAGES} pages: an absence in it would not be sure",
                             "error")
        return [i for i in items if isinstance(i, dict)]


def _next_page(body: dict) -> str | None:
    """The next page's address, None at the end of the list (PGN1: absent, null or "", nothing else);
    a link that is no address — a list, false, 0 — is a list not read whole: `Unreadable`."""
    try:
        return next_link(body, GRAPH_KEY)
    except NotALink as exc:
        raise Unreadable(str(exc), "error") from None


def default_reader():
    """The watch's reader (tests/unit/conftest.py replaces it: no test ever reads Graph)."""
    return GraphReader()


_TENANT_NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")
TEST_TENANT = "dir_tenant"      # the test tenant's card (IR1ca): read by its own reader alone (IR1cg)


def test_tenant_reader():
    """The watch's reader of the test tenant's directory (IR1cg, `dir_reader.reader`): its certificate, never
    the watch's identity; `NoGraph`, why said, when it is not configured (tests/unit/conftest.py replaces
    it: no test ever reads Graph)."""
    from glorfindel.providers.azure import dir_reader
    return dir_reader.reader()


def reader_for(tenant: str = ""):
    """IR1ca (#1491), IR1cg (#1509; docs/design/reponse-identite.md §9.3, §9.5): the reader of Graph for a
    card's tenant.

    The watch's own tenant (`""`): its reader, `default_reader()`, as before. The test tenant (`dir_tenant`,
    a card of a rule on that dedicated backend: `dedicated_backends.card_tenant`): its own reader, and it
    alone, `test_tenant_reader()` — never the watch's, whose Graph is the real tenant's, where an object of
    the test tenant is a 404 (read « deleted », and a principal's disabling « held »:
    `entra_check._disabled`). Any other: none — `NoGraph`, the reason said: every parameter of the plan not
    read is marked so, never made up, and Verify says « unreadable »."""
    if tenant == "":
        return default_reader()
    if tenant == TEST_TENANT:
        return test_tenant_reader()
    said = tenant if isinstance(tenant, str) and _TENANT_NAME.fullmatch(tenant) else "another tenant"
    return NoGraph(f"Graph of the card's tenant ({said}) not read: the watch has a reader of its own tenant "
                   f"and of the test tenant ({TEST_TENANT}) only")
