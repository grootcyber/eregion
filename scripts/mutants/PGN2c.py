"""PGN2c (#1575): secondary readers distinguish unreadable or partial pages from a valid end."""
CHAOS = "gothmog/engines/chaos_studio.py"
ENTRA = "glorfindel/providers/azure/entra_last.py"
LEV2 = "scripts/bench_lev2.py"
READERS = "glorfindel/providers/azure/readers.py"
ORO = "eregion_core/orodruin.py"
DRILL = "eregion_core/drill.py"

MUTANTS = [
    ("M9569", "Chaos Studio executions taken from the first page alone (PGN2c)", CHAOS,
     '            url, params = next_link(body), None\n            executions.extend(body.get("value") or [])\n',
     '            url = None\n            executions.extend(body.get("value") or [])\n'),
    ("M9570", "an empty Graph page with a continuation recorded as no event (PGN2c)", ENTRA,
     '        if continuation is not None:\n'
     '            return {"last": None, "error": "Graph\'s answer unreadable (empty page with a continuation)"}\n',
     ""),
    ("M9571", "falsy non-object ARM pages counted as complete in the measurement (PGN2c)", LEV2,
     '        body = az(["rest", "--method", "get", "--uri", url])\n',
     '        body = az(["rest", "--method", "get", "--uri", url]) or {}\n'),
    ("M9572", "an activity log's first page attached without a partial-read note (PGN2c)", READERS,
     '            return sorted(set(out))[-5:] + (["activity log is partial"] if partial else [])\n',
     '            return sorted(set(out))[-5:]\n'),
    ("M9585", "the experiments listing does not admit its first page (PGN2c)", ORO,
     "    read = PagesRead()\n    read.admit(url, params)\n",
     "    read = PagesRead()\n"),
    ("M9586", "the drill CLI lets an unreadable listing escape (PGN2c)", DRILL,
     "    except (OSError, RuntimeError, ValueError) as e:\n",
     "    except (OSError, ValueError) as e:\n"),
]

TESTS = {
    "M9569": "tests/unit/test_gothmog.py -k execution_listing",
    "M9570": "tests/unit/test_entra_freshness.py -k empty_graph_page",
    "M9571": "tests/unit/test_bench_lev2.py -k falsy_non_object",
    "M9572": "tests/unit/test_reassert.py -k activity_log_is_partial",
    "M9585": "tests/unit/test_orodruin.py -k cycle_to_the_first",
    "M9586": "tests/unit/test_drill.py -k cli_refuses_an_unreadable",
}
