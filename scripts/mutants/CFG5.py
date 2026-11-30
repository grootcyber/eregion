"""CFG5 (#1319): the configuration asked through the signed queue — the console asks, the watch writes, the history,
what the watch applies and what it holds until confirmed (glorfindel/config_requests.py, config_applied.py,
config_history.py; eregion_console/config_routes.py). M8468–M8479: the history written outside runs/glorfindel/;
the base ignored by the write; a request of the configuration before an isolation; the mode written by the
console under its read-only mount; an exclusion not reloaded; an edit by hand without its line; the CLI without
its history; a relaxation other than the mode accepted before CFG6; a relaxation by hand applied at once; the
applied configuration lost and the file taken in its place; a backend removed without its trace; a reader of the
file instead of the applied configuration. Measured by tests/unit/test_config_queue.py (and test_cli.py,
test_config_edit.py for the CLI)."""
HIST = "glorfindel/config_history.py"
REQ = "glorfindel/config_requests.py"
APPLIED = "glorfindel/config_applied.py"
QW = "glorfindel/queue_watch.py"
ROUTES = "eregion_console/config_routes.py"
RULES = "glorfindel/watch/rules.py"
CLI = "glorfindel/cli.py"
CFG = "glorfindel/config.py"
_T = "tests/unit/test_config_queue.py"

MUTANTS = [
    ("M8468", "the history written outside runs/glorfindel/: in ~/.glorfindel, which the console writes (CFG5)", HIST,
     "    return runs_layout.dir_of(runs_layout.GLORFINDEL).joinpath(*STORE_PARTS)\n",
     "    return Path.home() / \".glorfindel\" / \"config\"\n"),
    ("M8469", "the base ignored by the write: an edit by hand between the judgement and the write overwritten "
              "(CFG5)", REQ,
     "        out = edit_config(cfg_path, op, base=req.base, by=req.by, request=req.id)\n",
     "        out = edit_config(cfg_path, op, base=None, by=req.by, request=req.id)\n"),
    ("M8470", "a request of the configuration before an isolation: first in the wait list (CFG5)", QW,
     "    if verb == aq.KIND_CONFIG:\n        return 2\n", "    if verb == aq.KIND_CONFIG:\n        return 0\n"),
    ("M8471", "the mode broken under the read-only mount: the console writes the file itself, the flag on (CFG5)",
     ROUTES, "    return config_queue_enabled()\n", "    return False\n"),
    ("M8472", "an exclusion not reloaded: the poller keeps the configuration of its start (CFG5)", RULES,
     "            self._rule_poller._cfg = cfg\n", "            pass\n"),
    ("M8473", "an edit by hand without its line: seen by the watch, never said in the history (CFG5, Q9)", APPLIED,
     "            _note_outside(seen.get(\"text\", \"\"), text, lines, say)\n", "            pass\n"),
    ("M8474", "the CLI without its history: `glorfindel activate` writes the file and no line (CFG5)", CLI,
     "        set_asset_mode(a[\"vm\"], \"non_disruptive\", by=\"cli\")\n",
     "        set_asset_mode(a[\"vm\"], \"non_disruptive\")\n"),
    ("M8475", "a relaxation other than the mode accepted before CFG6: an exclusion through the queue (CFG5, L2)", REQ,
     "    if said[\"class\"] == \"relax\" and req.op not in MODE_OPS:", "    if False:"),
    ("M8476", "a relaxation by hand applied at once: nothing held until confirmed (CFG5, 26/11)", APPLIED,
     "        if hold:\n            fraw = _load(text)\n", "        if False:\n            fraw = _load(text)\n"),
    ("M8477", "the applied configuration lost and the file taken for reference in its place (CFG5, §3.3)", APPLIED,
     "    if installed and hold:\n", "    if False:\n"),
    ("M8478", "a backend removed without its trace in the history (CFG5, CFG3b)", HIST,
     "        \"backends_removed\": backends_removed(rb, ra),\n", "        \"backends_removed\": [],\n"),
    ("M8479", "a reader of the file instead of the applied configuration: a relaxation held reaches decide (CFG5)",
     CFG, "    applied = _applied_text() if path is None else None\n", "    applied = None\n"),
]

TESTS = {f"M{n}": _T for n in range(8468, 8480)}
TESTS["M8474"] = "tests/unit/test_cli.py tests/unit/test_config_edit.py"
