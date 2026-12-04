"""PGN2b (#1574): the bench's Entra script creates nothing until its duplicate search is read whole."""
ENTRA_UNIT = "infra/terraform/scripts/entra_bench_unit.py"

MUTANTS = [
    ("M9567", "the unit created though the duplicate search has a next page not read (PGN2b)", ENTRA_UNIT,
     "            url = nxt\n",
     "            url = None\n"),
    ("M9568", "the duplicate search's page not validated: a next link that is no address taken for the end (PGN2b)",
     ENTRA_UNIT,
     "            nxt = next_link(page, GRAPH_KEY)\n",
     "            nxt = page.get(GRAPH_KEY) or None\n"),
    ("M9587", "az erring on a page of the duplicate search said raw, never « could not finish » (PGN2b)",
     ENTRA_UNIT,
     "    except (NotALink, Refused) as e:",
     "    except NotALink as e:"),
]

TESTS = {
    "M9567": "tests/unit/test_bench_users.py -k follows_graph_s_next_pages",
    "M9568": "tests/unit/test_bench_users.py -k duplicate_search_that_cannot_finish",
    "M9587": "tests/unit/test_bench_users.py -k next_page_that_cannot_be_read",
}
