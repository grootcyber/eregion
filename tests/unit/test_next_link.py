"""PGN1 (#1501): the end of a paged list, as ARM and Graph write it (eregion_core/next_link.py).

Only an absent link, null and "" end a list; a text is the next page's address; anything else — a
list, an object, false, 0, true, 1 — is a list not read whole, never « the end ». Each reader that
pages is measured end to end in its own tests (a first page that would conclude, its end malformed:
unreadable) and by a mutant of its own (scripts/mutants/PGN1.py)."""
from __future__ import annotations

import pytest

from eregion_core.next_link import ARM_KEY, GRAPH_KEY, NotALink, next_link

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
