"""PGN1 (#1501): the end of a paged list, as ARM and Graph write it (eregion_core/next_link.py).

Only an absent link, null and "" end a list; a text is the next page's address; anything else — a
list, an object, false, 0, true, 1 — is a list not read whole, never « the end ». Each reader that
pages is measured end to end in its own tests (a first page that would conclude, its end malformed:
unreadable) and by a mutant of its own (scripts/mutants/PGN1.py).

PGN2 (#1572): a listing read whole also ends — at most MAX_PAGES pages, none read twice (PagesRead);
each reader that follows its pages by hand is measured in its own tests (scripts/mutants/PGN2.py)."""
from __future__ import annotations

import pytest

from eregion_core.next_link import ARM_KEY, GRAPH_KEY, MAX_PAGES, NotALink, PagesRead, next_link

MALFORMED = [[], {}, False, 0, True, 1, 0.0, ["https://management.azure.com/next"]]


@pytest.mark.parametrize("key", [ARM_KEY, GRAPH_KEY])
def test_the_end_of_a_list_is_its_link_absent_null_or_empty(key):
    assert next_link({"value": []}, key) is None
    assert next_link({"value": [], key: None}, key) is None
    assert next_link({"value": [], key: ""}, key) is None


@pytest.mark.parametrize("key", [ARM_KEY, GRAPH_KEY])
def test_a_text_is_the_next_page_s_address_its_host_judged_by_the_reader(key):
    for link in ("https://management.azure.com/next?page=2", "https://elsewhere.example/x"):
        assert next_link({key: link}, key) == link


@pytest.mark.parametrize("key", [ARM_KEY, GRAPH_KEY])
@pytest.mark.parametrize("bad", MALFORMED)
def test_any_other_link_is_a_list_not_read_whole(key, bad):
    with pytest.raises(NotALink, match="not read whole") as exc:
        next_link({"value": [], key: bad}, key)
    assert key in str(exc.value)


@pytest.mark.parametrize("page", [None, [], "page", 3])
def test_a_page_that_is_not_an_object_is_not_read_whole(page):
    with pytest.raises(NotALink, match="not read whole"):
        next_link(page)


def test_the_other_api_s_link_is_not_this_one_s():
    """ARM's reader reads `nextLink`, Graph's `@odata.nextLink`: the other key is no link of its own."""
    assert next_link({GRAPH_KEY: "https://graph.microsoft.com/v1.0/x"}) is None
    assert next_link({ARM_KEY: "https://management.azure.com/x"}, GRAPH_KEY) is None


def test_a_link_that_is_no_address_is_a_runtime_error_as_the_readers_raise():
    """The readers that pass a RuntimeError on as « unreadable » do so with this one too."""
    assert issubclass(NotALink, RuntimeError)


# ── PGN2 (#1572): a listing read whole also ends — a ceiling of pages, and no page read twice ────

ARM_URL = "https://management.azure.com/subscriptions/s/providers/Microsoft.Authorization/permissions"


def test_a_listing_is_read_in_at_most_its_ceiling_of_pages_beyond_not_read_whole():
    """M9557: past MAX_PAGES (or the reader's own budget), the listing is not read whole — never what
    was read so far taken for the whole of it."""
    read = PagesRead()
    for page in range(MAX_PAGES):
        read.admit(f"{ARM_URL}?page={page}")
    with pytest.raises(NotALink, match=f"more than {MAX_PAGES} pages: not read whole"):
        read.admit(f"{ARM_URL}?page={MAX_PAGES}")
    budget = PagesRead(1)
    budget.admit(ARM_URL, {"api-version": "2022-04-01"})
    with pytest.raises(NotALink, match="more than 1 pages"):
        budget.admit(f"{ARM_URL}?page=2")


@pytest.mark.parametrize("again", [
    ARM_URL,                                                        # the page names itself
    ARM_URL.upper().replace("HTTPS://", "https://"),                # its host and path in another case
    ARM_URL + "/",
    ARM_URL.replace("Microsoft.Authorization", "Microsoft%2EAuthorization"),
])
def test_a_page_already_read_under_any_of_its_forms_is_a_cycle_not_the_end(again):
    """M9558: a page that names itself, or one before it, would be read on and on: refused at once."""
    read = PagesRead()
    read.admit(ARM_URL)
    with pytest.raises(NotALink, match="already read"):
        read.admit(again)


def test_the_parameters_sent_beside_a_page_are_part_of_it():
    """The first page is asked with its api-version beside it; a link back to it, the api-version in its
    query (in any case, its parameters in any order), is the same page."""
    read = PagesRead()
    read.admit(ARM_URL, {"api-version": "2022-04-01", "$filter": "atScope()"})
    with pytest.raises(NotALink, match="already read"):
        read.admit(f"{ARM_URL}?$filter=atScope()&API-VERSION=2022-04-01")
    other = PagesRead()
    other.admit(f"{ARM_URL}?$skiptoken=Ab")
    other.admit(f"{ARM_URL}?$skiptoken=aB")       # an opaque token keeps its case: another page
    other.admit(ARM_URL, {"api-version": "2022-04-01"})
