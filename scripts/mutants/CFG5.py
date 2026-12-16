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
     "        out = edit_config(cfg_path, op, base=req.base, by=author(req), request=req.id)\n",
     "        out = edit_config(cfg_path, op, base=None, by=author(req), request=req.id)\n"),
    ("M8470", "a request of the configuration before an isolation: first in the wait list (CFG5)", QW,
     "    if verb == aq.KIND_CONFIG:\n        return 2\n", "    if verb == aq.KIND_CONFIG:\n        return 0\n"),
    # re-anchored by FS1f (#1600): the console never writes the file any more — the mode asked through the queue
    # whenever it is on; the mutant now refuses it there, as if the queue were off
    ("M8471", "the mode broken under the read-only mount: the console refuses it, the queue on (CFG5, FS1f)",
     ROUTES, "    return _api()._queue_on()\n", "    return False\n"),
    ("M8472", "an exclusion not reloaded: the poller keeps the configuration of its start (CFG5)", RULES,
     "            self._rule_poller._cfg = cfg\n", "            pass\n"),
    ("M8473", "an edit by hand without its line: seen by the watch, never said in the history (CFG5, Q9)", APPLIED,
     "            _note_outside(seen.get(\"text\", \"\"), text, lines, say)\n", "            pass\n"),
    ("M8474", "the CLI without its history: `glorfindel activate` writes the file and no line (CFG5)", CLI,
     "        written = set_asset_mode(a[\"vm\"], \"non_disruptive\", by=\"cli\")\n",
     "        written = set_asset_mode(a[\"vm\"], \"non_disruptive\")\n"),
    ("M8475", "a relaxation other than the mode accepted before CFG6: an exclusion through the queue (CFG5, L2)", REQ,
     "    if said[\"class\"] == \"relax\" and req.op not in MODE_OPS:", "    if False:"),
    ("M8476", "a relaxation by hand applied at once: nothing held until confirmed (CFG5, 26/11)", APPLIED,
     "        if hold:\n            if op is not None and file_after",
     "        if False:\n            if op is not None and file_after"),
    ("M8477", "the applied configuration lost and the file taken for reference in its place (CFG5, §3.3)", APPLIED,
     "    if installed() and hold:\n", "    if False:\n"),
    ("M8478", "a backend removed without its trace in the history (CFG5, CFG3b)", HIST,
     "        \"backends_removed\": backends_removed(rb, ra),\n", "        \"backends_removed\": [],\n"),
    ("M8479", "a reader of the file instead of the applied configuration: a relaxation held reaches decide (CFG5)",
     CFG, "    applied = _applied_text() if path is None else None\n", "    applied = None\n"),
]

# The review of 30/11 (Opus 5.5, PR #1326): M8539–M8546 — a request of the mode confirming the file's entry whole
# (a relaxation held on it let through, the review's P2); an edit by hand after the write taken for confirmed;
# applied.json lost handing the file to the readers (P3, P8); the author of a line taken from the request (P4);
# a confirmation at the CLI by name, every unit of it; a request replayed, or expired, taken (P9); the mounts
# inverted with the configuration's flag alone.
CLIC = "glorfindel/config_cli.py"
AQ = "eregion_core/action_queue.py"
MAKE = "Makefile"
MUTANTS += [
    ("M8539", "an edit by hand between the write and the pass taken for confirmed by the request (CFG5 review)",
     APPLIED, "            if op is not None and file_after is not None and fdigest == file_after:\n",
     "            if op is not None:\n"),
    ("M8540", "a request of the mode confirms the file's entry whole: a priority lowered by hand let through "
              "(CFG5 review, L2)", APPLIED,
     "                text_a, op_applied = _with_op(text_a, op, say)\n",
     "                confirmed, op_applied = set(confirmed) | units_of_op(op, _load(text)), True\n"),
    ("M8541", "applied.json lost once installed: the readers read the file, its relaxations with it (CFG5 review)",
     APPLIED, "    return \"\" if installed() else None", "    return None"),
    ("M8542", "the author of a line taken from what the request says of itself: the console writes as the CLI "
              "(CFG5 review)", REQ,
     "    return {\"via\": VIA[req.service], **{k:", "    return {\"via\": said.get(\"via\", \"\"), **{k:"),
    ("M8543", "a confirmation at the CLI by a name: every unit of that name, a mode and an exclusion (CFG5 review)",
     CLIC, "if str(h.get(\"unit\", \"\")).lower() == unit.lower()]",
     "if unit.lower() in (str(h.get(\"unit\", \"\")).lower(), str(h.get(\"name\", \"\")).lower())]"),
    ("M8544", "a request of the configuration replayed taken again (CFG5 review, P9)", AQ,
     "    if claimed is not True:\n", "    if False:\n"),
    ("M8545", "a request of the configuration expired taken (CFG5 review, P9)", AQ,
     "    if expires <= now:\n        raise Refused(\"expired\")\n", "    if False:\n        raise Refused(\"expired\")\n"),
    # re-anchored by FS1f (#1600): Make no longer inverts the mounts — compose's defaults are FS1f's, the watch rw
    ("M8546", "the watch's mount of the file read-only by default: every mode the console asks refused (CFG5 review, "
              "FS1f)", "docker-compose.yml",
     ":/app/glorfindel-config.yaml:${EREGION_CONFIG_WATCH_MOUNT:-rw}\n",
     ":/app/glorfindel-config.yaml:${EREGION_CONFIG_WATCH_MOUNT:-ro}\n"),
]

# The review of the second round (30/11): M8581–M8584 — a confirmation at the CLI replayed after a tightening
# (not bound to the applied configuration, the review's P11); one dated ahead of the watch's clock taken (P17);
# the CLI writing no applied digest with it (every confirmation then dead: the gesture lost); the Makefile
# taking « 11 » for both flags.
MUTANTS += [
    ("M8581", "a confirmation typed at the CLI replayed after a tightening: not bound to the applied configuration "
              "(CFG5 review, P11)", APPLIED,
     "        if item.get(\"applied\") != applied:\n            continue\n", ""),
    ("M8582", "a confirmation dated ahead of the watch's clock taken, and valid for ever (CFG5 review, P17)", APPLIED,
     "        if at.tzinfo is not None and timedelta(0) <= now - at <= CONFIRM_MAX_AGE:\n",
     "        if at.tzinfo is not None and now - at <= CONFIRM_MAX_AGE:\n"),
    # re-anchored by FSD1 (#1597): the one flag written 11 is gone with the « 1:1 » test; re-anchored by FS1f
    # (#1600): Make no longer decides the mounts — compose's default for the console, read-only; re-anchored by
    # SEC-Ja (#1986): the console's mount is read-only, fixed, no variable left
    ("M8583", "the console's mount of the file writable: a second writer of glorfindel-config.yaml "
              "(CFG5 review, FSD1, FS1f, SEC-Ja)", "docker-compose.yml",
     "still refuses `rw`).\n      - ${EREGION_CONFIG:-./glorfindel-config.yaml}:/app/glorfindel-config.yaml:ro\n",
     "still refuses `rw`).\n      - ${EREGION_CONFIG:-./glorfindel-config.yaml}:/app/glorfindel-config.yaml:rw\n"),
    ("M8584", "the CLI's confirmation written without the applied digest: the gesture never applied (CFG5 review)",
     CLIC, "applied=(state.get(\"applied\") or {}).get(\"digest\", \"\")", "applied=\"\""),
]

# The review of the third round (30/11): M8585 — a confirmation at the CLI not bound to the hold it was typed for
# (its `since`): typed during a loss of applied.json, it lives again after a second loss (the review's Q2b).
MUTANTS += [
    ("M8585", "a confirmation at the CLI not bound to its hold: it lives again after a second loss of applied.json "
              "(CFG5 review, Q2b)", APPLIED,
     "        if not item.get(\"since\") or item.get(\"since\") != held_since.get(unit):\n            continue\n", ""),
]

TESTS = {f"M{n}": _T for n in (*range(8468, 8480), *range(8539, 8546), 8581, 8582, 8584, 8585)}
TESTS["M8583"] = "tests/unit/test_profiles.py"
TESTS["M8474"] = "tests/unit/test_cli.py tests/unit/test_config_edit.py"
TESTS["M8546"] = "tests/unit/test_profiles.py"
