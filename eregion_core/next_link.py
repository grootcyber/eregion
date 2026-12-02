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
"""
from __future__ import annotations

ARM_KEY = "nextLink"
GRAPH_KEY = "@odata.nextLink"


class NotALink(RuntimeError):
    """A page's link to the next one is neither the end of its list nor an address: the list is not
    read whole."""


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
