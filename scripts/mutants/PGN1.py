"""PGN1 (#1501): a malformed end of a list is never taken for the end of a paged read
(eregion_core/next_link.py: only an absent link, null and "" end a list; anything else — a list, an
object, false, 0, true, 1 — is a list not read whole, the read unreadable).

One mutant per reader, each putting back the end tested by its truth alone (`or ""`, `if not nxt`), each
measured end to end on a first page that would conclude alone, its end malformed:
M9166 Graph's reader (glorfindel/providers/azure/graph.py: a grant « gone » on the first page),
M9167 the bench's VMs (eregion_core/inscription.py, `TagEnrollment.vms`), M9168 the identity's Graph
lists at its enrolment (eregion_core/inscription.py, `GraphEnrollment._pages`), M9169 Orodruin's contract
(eregion_core/orodruin.py, `_arm_pages`: armed on its first page), M9170 orodruin-kill's experiments
(infra/orodruin/kill.py: « nothing left running »), M9171 the writers of the flows' account
(glorfindel/providers/azure/flow_access.py: a proof on the first page), M9172 Glorfindel's rights
(glorfindel/providers/azure/readers.py, `check_permissions`), M9173 Gothmog's preflight rights
(gothmog/engines/chaos_studio.py, `permissions`).

Read by the same rule, measured by a test each and without a mutant of their own (the lot's eight
numbers spent above): the activity log of a restore (recovery.py), the restore's rights
(restore_rights.py), scripts/bench_lev2.py; the rule itself, tests/unit/test_next_link.py."""
GRAPH = "glorfindel/providers/azure/graph.py"
INS = "eregion_core/inscription.py"
ORO = "eregion_core/orodruin.py"
KILL = "infra/orodruin/kill.py"
FLOW = "glorfindel/providers/azure/flow_access.py"
READERS = "glorfindel/providers/azure/readers.py"
CHAOS = "gothmog/engines/chaos_studio.py"

MUTANTS = [
    ("M9166", "Graph's reader takes an @odata.nextLink that is no address ([], false, 0) for the end: a grant "
     "« gone » on the first page (PGN1)", GRAPH,
     "            nxt = _next_page(body)\n",
     '            nxt = body.get("@odata.nextLink") or None\n'),
    ("M9167", "the bench's VMs read on their first page when its nextLink is no address (PGN1)", INS,
     "                url, params = next_link(body), None\n",
     '                url, params = body.get("nextLink") or None, None\n'),
    ("M9168", "an identity's Graph list read on its first page when its @odata.nextLink is no address: "
     "admitted (PGN1)", INS,
     "            url, params = next_link(body, GRAPH_KEY), None\n",
     '            url, params = str(body.get("@odata.nextLink") or "") or None, None\n'),
    ("M9169", "Orodruin's contract armed on its first page of role assignments, its nextLink no address "
     "(PGN1)", ORO,
     "        url, params = next_link(body), None\n",
     '        url, params = body.get("nextLink"), None\n'),
    ("M9170", "orodruin-kill says nothing left running from a first page whose nextLink is no address "
     "(PGN1)", KILL,
     "            url = next_link(body)       # PGN1: a malformed end raises, never « nothing left »\n",
     '            url = body.get("nextLink") or ""\n'),
    ("M9171", "the flows' account a proof on its first page of role assignments, its nextLink no address "
     "(PGN1)", FLOW,
     "            url, params = next_link(body), None\n",
     '            url, params = str(body.get("nextLink") or ""), None\n'),
    ("M9172", "Glorfindel's rights ready on their first page, its nextLink no address: a right beyond "
     "missed (PGN1)", READERS,
     "                    url, params = next_link(body), None   # PGN1: a malformed end, not read whole\n",
     '                    url, params = body.get("nextLink"), None\n'),
    ("M9173", "Gothmog's preflight holds its rights on a page whose nextLink is no address (PGN1)", CHAOS,
     "        next_link(body)                 # PGN1: a malformed end raises, never « one page »\n",
     ""),
]
TESTS = {
    "M9166": "tests/unit/test_identity_plan.py -k grant_list",
    "M9167": "tests/unit/test_exercise_plan.py -k bench_vms",
    "M9168": "tests/unit/test_identity_inscription.py -k end_is_no_address",
    "M9169": "tests/unit/test_orodruin.py -k contract_s_list",
    "M9170": "tests/unit/test_orodruin_kill.py -k experiments_list",
    "M9171": "tests/unit/test_flow_blobs.py -k writers",
    "M9172": "tests/unit/test_glorfindel.py -k check_permissions_whose",
    "M9173": "tests/unit/test_gothmog_readiness.py -k rights_whose",
}
