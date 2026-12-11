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

**The watch's rights, judged before it reads** (V28a, #1946; `WatchReader`, `watch_refusal`): its
token, at the first read and at each new token (a right added while the watch runs is seen at the
renewal), from its claims, no call — an application's token (no `scp`), its app roles within
`WATCH_READS` and `WATCH_ALSO` (LOGF2's `AuditLog.Read.All`), no directory role (`wids` beyond
`APP_DEFAULT_WIDS`). Anything else — a write, any other read, a user's token, claims of no list, a
token not readable — and Graph is not read with that token: each read `Unreadable` (`right`), the
rights beyond named, said in the watch's log once at each change of token, by reader (a card, a pass
of Verify, the freshness); the watch runs on. A token not readable is any that is no compact JWT —
exactly three segments of base64url, its header and its claims JSON objects in UTF-8 with no member's
name repeated (V28d), its signature one that decodes to some byte (V28b, #1955, V28c, #1968, `compact_claims`; not verified: Graph does it): the
empty token too, judged as any other. A read of `WATCH_READS` the token lacks
refuses nothing (its read already says « unreadable »): it is said, only. The readers of the identity
executor and of the test tenant judge their own tokens (`identity_contract.py`, `dir_reader.py`):
`GraphReader` itself judges none.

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

import base64
import json
import logging
import re

from eregion_core.inscription import graph_error_code
from eregion_core.never_target import guid
from eregion_core.next_link import GRAPH_KEY, NotALink, next_link
from eregion_core.orodruin import APP_DEFAULT_WIDS

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPE = "https://graph.microsoft.com/.default"
# Connection in 5 s, an answer in 15 s: a button the operator waits on, and a card being written.
# The 15 s bound each wait on the socket (requests' read timeout), not the whole answer; getting
# the token (azure.identity) has no bound of its own. A caller's `deadline` bounds its reads in all.
TIMEOUT_S = (5, 15)
MAX_PAGES = 5
# V28a (#1946): the one list of what the watch's own Graph token may carry — the reads of a card's plan
# and of Verify (IR1a, docs/operations.md, « La lecture de Microsoft Graph par la watch »), expected; and
# the date of Entra's last event (LOGF2, #1233), allowed, never expected. Nothing else: no write, no
# other read, no directory role (`watch_refusal`).
WATCH_READS = frozenset({"Application.Read.All", "DelegatedPermissionGrant.Read.All",
                         "RoleManagement.Read.Directory", "User.Read.All"})
WATCH_ALSO = frozenset({"AuditLog.Read.All"})
_RIGHT_NAME = re.compile(r"[A-Za-z0-9._]{1,80}")
_B64URL = re.compile(r"[A-Za-z0-9_-]*")      # a JWT's segment: base64url, unpadded (RFC 7515)
_log = logging.getLogger(__name__)


class Unreadable(Exception):
    """Graph could not be read. `kind`: `right` (401, 403), `error`, `delay`, `off` (no reader:
    a dry run, the tests). Never read as « held ». When Graph answered: its `status`, its error
    `code` (filtered: `graph_error_code`), and the `page` of a list it answered so (0 the first).
    `refused`: why the watch's own token was refused (V28a, `watch_refusal`: built by the code, the
    rights it names filtered), "" otherwise."""

    def __init__(self, why: str, kind: str = "error", *, status: int = 0, code: str = "", page: int = 0,
                 refused: str = ""):
        super().__init__(why)
        self.kind = kind
        self.status, self.code, self.page = status, code, page
        self.refused = refused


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
    identity on Imladris, a service principal or `az login` elsewhere). It judges no token: its callers
    do — the watch's (`WatchReader`, which refuses a user's token, `az login`'s), the test tenant's reader,
    the identity executor's contract."""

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


def said_rights(names) -> str:
    """Rights a token names, as they may be said: Graph's permission names, nothing else copied (five at most)."""
    every = {str(x) for x in names}
    shown = sorted(n for n in every if _RIGHT_NAME.fullmatch(n))[:5]
    rest = len(every) - len(shown)
    return ", ".join(shown) + (f" and {rest} other(s)" if rest else "")


def watch_refusal(claims) -> str:
    """Why the watch's own Graph token is refused (one reason, the rights beyond named), "" when it is taken: an
    application's token (no `scp`, even empty), its app roles within `WATCH_READS` and `WATCH_ALSO`, no directory
    role (`wids` beyond `APP_DEFAULT_WIDS`). Read from its claims, no call (as `dir_reader.refusal`, IDI1's
    `assess_graph`)."""
    if not isinstance(claims, dict):
        return "its token is not readable"
    if "scp" in claims:
        return "a user's token (scopes), not an application's"
    roles, wids = claims.get("roles", []), claims.get("wids", [])
    if not isinstance(roles, list) or not isinstance(wids, list):
        return "its token's roles are not lists"
    more = {str(r) for r in roles} - WATCH_READS - WATCH_ALSO
    if more:
        return f"its token carries more than the watch's reads ({said_rights(more)}): a right beyond reading"
    directory = {str(w).lower() for w in wids} - APP_DEFAULT_WIDS
    if directory:
        shown = sorted(filter(None, map(guid, directory)))[:3]
        return (f"its token carries a directory role ({', '.join(shown) or 'not an object id'}): a right beyond "
                "reading")
    return ""


def watch_missing(claims) -> list[str]:
    """The watch's reads its token does not carry: said, never refused (without one, its read says
    « unreadable »)."""
    roles = claims.get("roles", []) if isinstance(claims, dict) else []
    return sorted(WATCH_READS - {str(r) for r in roles}) if isinstance(roles, list) else []


class WatchReader(GraphReader):
    """The watch's reader of its own tenant (V28a, #1946): `GraphReader`, its token judged before any read
    (`watch_refusal`) — the first, and each new one: a right added while the watch runs is seen at the renewal,
    a right taken away gives the reads back. Refused, no request leaves: each read `Unreadable` (`right`), why
    said in the watch's log once at each change of token, by reader (a card, a pass of Verify, the freshness): a
    token refused, then another, then the first again, is said twice. The watch runs on: only Graph is not read.
    The first token is judged whatever it is, the empty one too (V28b: no token judged yet is `None`)."""

    def __init__(self, credential=None, session=None, timeout=TIMEOUT_S):
        super().__init__(credential=credential, session=session, timeout=timeout)
        self._judged = None             # (the token judged last, why it was refused: "" taken); None: none yet

    def _token(self) -> str:
        token = super()._token()
        # judged in a local, kept once: a reader shared by two threads never applies the other's token's verdict
        judged = self._judged
        if judged is None or token != judged[0]:
            judged = (token, _judge(token))
            self._judged = judged
        why = judged[1]
        if why:
            raise Unreadable(f"the watch's Graph token refused: {why}", "right", refused=why)
        return token


def _decoded(segment: str) -> bytes | None:
    """A JWT's segment (its alphabet already base64url) decoded, None when it decodes to no byte: empty, or of a
    length one more than a multiple of 4, which no byte encodes (V28c); trailing bits not canonical are taken
    (Python's decoding is not strict), and the signature is not verified here: Graph verifies it."""
    try:
        raw = base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))
    except ValueError:                  # binascii.Error
        return None
    return raw or None


def _unique_members(pairs: list) -> dict:
    """A JSON object whose members' names are each said once (V28d): a name repeated raises, at any depth —
    `json.loads` would keep the last value, and `"roles": [a right], "roles": []` would hide the right (RFC 7515
    §4, RFC 7519 §4: rejected)."""
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a member's name repeated")
    return out


def _json_object(segment: str) -> dict | None:
    """A JWT's segment read: the JSON object it encodes in base64url, in UTF-8 as JOSE asks (V28c: no UTF-16 nor
    UTF-32, which `json.loads` would guess from bytes; no byte order mark either, Entra writes none), no member's
    name repeated in it at any depth (V28d), None for anything else."""
    raw = _decoded(segment)
    if raw is None:
        return None
    try:
        out = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_members)
    except Exception:                   # not UTF-8, not JSON, a name repeated, nested too deep (RecursionError)
        return None
    return out if isinstance(out, dict) else None


def compact_claims(token) -> dict | None:
    """The claims of a compact JWT, read, not verified (Graph verifies its signature and its expiry); None for
    any token of another form (V28b, #1955): not exactly three segments, a segment not base64url, a header or
    claims that are no JSON objects in UTF-8, a member's name repeated in them at any depth (V28d), a signature
    that decodes to no byte (V28c: empty, or of a length one more than a multiple of 4) — the empty token too.
    `eregion_core.inscription.token_claims` reads the second segment of anything, for its own readers: the
    watch's judgement asks the form first."""
    parts = token.split(".") if isinstance(token, str) else []
    if len(parts) != 3 or not all(_B64URL.fullmatch(p) for p in parts):
        return None
    if _decoded(parts[2]) is None:
        return None
    header, claims = _json_object(parts[0]), _json_object(parts[1])
    return claims if header is not None else None


def _judge(token: str) -> str:
    """A new token of the watch judged, and said: refused (why), or the reads it lacks."""
    claims = compact_claims(token)
    why = watch_refusal(claims)
    if why:
        _log.warning("watch: Microsoft Graph not read with its token, refused (V28a): %s — the plan keeps what "
                     "the log gives, Verify says unreadable, until a token within its reads", why)
    elif missing := watch_missing(claims):
        _log.warning("watch: its Graph token lacks %s — those reads say unreadable (V28a)", ", ".join(missing))
    return why


def default_reader():
    """The watch's reader, its token judged (`WatchReader`; tests/unit/conftest.py replaces it: no test ever
    reads Graph)."""
    return WatchReader()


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
