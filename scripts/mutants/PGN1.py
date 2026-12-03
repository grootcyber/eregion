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
(gothmog/engines/chaos_studio.py, `permissions`),
M9194 a restore's activity log (glorfindel/providers/azure/recovery.py: « nothing to neutralize »),
M9195 a restore's rights (glorfindel/providers/azure/restore_rights.py), M9196 scripts/bench_lev2.py.

orodruin-kill cuts all it read, then fails (review 1): M9191 builds the experiments' list before
cutting any (a malformed end, nothing cancelled), M9192 cuts and never fails on executions not read
whole, M9193 stops at the first experiment whose executions are not read whole, the next left
running. The rule itself: tests/unit/test_next_link.py."""
GRAPH = "glorfindel/providers/azure/graph.py"
INS = "eregion_core/inscription.py"
ORO = "eregion_core/orodruin.py"
KILL = "infra/orodruin/kill.py"
FLOW = "glorfindel/providers/azure/flow_access.py"
READERS = "glorfindel/providers/azure/readers.py"
CHAOS = "gothmog/engines/chaos_studio.py"
REC = "glorfindel/providers/azure/recovery.py"
RR = "glorfindel/providers/azure/restore_rights.py"
LEV2 = "scripts/bench_lev2.py"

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
    ("M9191", "orodruin-kill reads every page of the experiments before cutting any: a malformed end, nothing "
     "cancelled (PGN1 r1)", KILL,
     "        for experiment in pages(url):\n",
     "        for experiment in list(pages(url)):\n"),
    ("M9192", "orodruin-kill cuts what it read of executions not read whole and says the step done (PGN1 r1)",
     KILL,
     "            problems.append(f\"executions not read whole: {_cause(unread, subs)}\")\n",
     "            pass\n"),
    ("M9193", "orodruin-kill stops at the first experiment whose executions are not read whole: the next "
     "left running (PGN1 r1)", KILL,
     "            return out, exc\n",
     "            raise exc\n"),
    ("M9194", "a restore's activity log read on its first page when its nextLink is no address: « nothing "
     "to neutralize » (PGN1 r1)", REC,
     "            url, params = next_link(body), None\n            if url is None:\n",
     '            url, params = body.get("nextLink"), None\n            if not url:\n'),
    ("M9195", "a restore's rights read on their first page when its nextLink is no address (PGN1 r1)", RR,
     "        url, params = next_link(body), None      # PGN1: a malformed end raises, never « all read »\n",
     '        url, params = body.get("nextLink"), None\n'),
    ("M9196", "bench_lev2 measures a page whose nextLink is no address as the last one (PGN1 r1)", LEV2,
     "            url = next_link(body)\n",
     '            url = body.get("nextLink")\n'),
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
    "M9191": "tests/unit/test_orodruin_kill.py -k first_page_lists_running",
    "M9192": "tests/unit/test_orodruin_kill.py tests/unit/test_orodruin_kill_cancel.py -k executions_not_read_whole",
    "M9193": "tests/unit/test_orodruin_kill.py -k executions_not_read_whole",
    "M9194": "tests/unit/test_recovery_watch.py -k end_is_no_address",
    "M9195": "tests/unit/test_restore_console.py -k restore_rights",
    "M9196": "tests/unit/test_bench_lev2.py -k never_measured",
}
