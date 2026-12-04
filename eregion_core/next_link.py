"""The end of a paged list, as Azure Resource Manager and Microsoft Graph write it (PGN1, #1501).

A page ends its list when its link to the next one is absent, ``null``, or an empty text — and only
then. Any other value — a list, an object, ``false``, ``0``, ``true``, ``1`` — is no address: the reader
cannot tell whether pages are left, so the list is not read whole, and the read is unreadable, never
« the end ». A text is the next page's address; each reader checks its host as before (SEC8: a token
goes to its own host only, a next page elsewhere is refused).

        the next page's link            what the reader does
        absent, null, ""                the list ends here
        a text                          the next page, on the reader's own host, or refused
        anything else                   NotALink: the list not read whole, the read unreadable

The defect this closes: an end tested by its truth alone (``if not nxt``, ``or ""``) takes ``[]``,
``{}``, ``false`` or ``0`` for the end, and a first page, partial, for the whole list — an absence in
it, a role not listed, a window not seen, read as a fact. The review of IR1cb found it there (#1493,
``glorfindel/providers/azure/identity_arm.py``, where the same rule is written in place) and in the
other readers of the repository, which read it here.

ARM writes ``nextLink``, Graph ``@odata.nextLink``. Shared by every component (eregion_core): no SDK,
no I/O, nothing read but the page given.

A listing read whole also ends (PGN2, #1572): a reader that follows its pages by hand admits each one
through ``PagesRead`` before its GET — at most ``MAX_PAGES`` pages, each once under any of its forms (a
page that names itself, a ring of pages). Past the ceiling, or on a page already read, the listing is
not read whole: ``NotALink``, the read unreadable, never what was read so far for the whole. A page is
validated (``next_link``) before its items are read: one that is not an object is ``NotALink`` too,
never an ``AttributeError`` on its ``value``.
"""
from __future__ import annotations

from urllib.parse import parse_qsl, unquote, urlsplit

ARM_KEY = "nextLink"
GRAPH_KEY = "@odata.nextLink"


MAX_PAGES = 20         # the pages of one listing a reader follows: past them, not read whole (PGN2)


class NotALink(RuntimeError):
    """A page's link to the next one is neither the end of its list nor an address — or a listing past
    its ceiling of pages, or one that comes back to a page already read: the list is not read whole."""


def next_link(body, key: str = ARM_KEY) -> str | None:
    """The address of the page after ``body``, or None when its list ends there (``key`` absent,
    null or ""). Any other value, or a page that is not an object, raises ``NotALink``."""
    if not isinstance(body, dict):
        raise NotALink("a page that is not an object: the list not read whole")
    nxt = body.get(key)
    if nxt is None or nxt == "":
        return None
    if not isinstance(nxt, str):
        raise NotALink(f"a {key} that is no address ({type(nxt).__name__}): the list not read whole")
    return nxt


def page_key(url: str, params: dict | None = None) -> tuple:
    """A page's destination, normalised as orodruin-kill's (KIL2): its host and path in lower case and
    unquoted, its query — and the parameters sent beside it — by names in lower case, sorted, the
    api-version in lower case, any other value as given (an opaque token keeps its case)."""
    parts = urlsplit(url)
    query = [(str(k).lower(), str(v)) for k, v in
             [*parse_qsl(parts.query, keep_blank_values=True), *(params or {}).items()]]
    query = [(k, v.lower() if k == "api-version" else v) for k, v in query]
    return parts.netloc.lower(), unquote(parts.path).lower().rstrip("/"), tuple(sorted(query))


class PagesRead:
    """The pages one listing has read (PGN2): each admitted before its GET — once, and at most
    ``max_pages`` of them. Raises ``NotALink`` on a page already read (a cycle) or one past the
    ceiling: the listing not read whole, never its pages so far for the whole of it."""

    def __init__(self, max_pages: int = MAX_PAGES):
        self.max_pages, self.read = max_pages, set()

    def admit(self, url: str, params: dict | None = None) -> None:
        key = page_key(url, params)
        if key in self.read:
            raise NotALink("a listing's next page already read (a cycle): not read whole")
        if len(self.read) >= self.max_pages:
            raise NotALink(f"a listing of more than {self.max_pages} pages: not read whole")
        self.read.add(key)
