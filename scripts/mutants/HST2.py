"""HST2 (#1646): the history of the configuration read whole while a writer turns it; an empty journal never
turned; the rotation's journal closed once. M9897 takes the second look at the names away (a read during a
rotation takes the turned generation twice, or one alone); M9898 turns an empty journal over history.1 (its
lines lost); M9899 closes the old journal's number again when its close raised (another file's, perhaps);
M9900 reads history.1 after a history.jsonl cut by READ_MAX (a gap: the cut line missing between them).
Measured by tests/unit/test_config_queue.py -k hst2."""
HISTORY = "glorfindel/config_history.py"

MUTANTS = [
    ("M9897", "the history read without its second look at the names: a rotation between the two openings "
     "reads a generation twice, or the turned lines never (HST2)", HISTORY,
     "        if not (_names(path, cur) and _names(path.with_name(OLD_NAME), prev)):\n",
     "        if False:\n"),
    ("M9898", "an empty journal turned by a line past MAX_BYTES: renamed over history.1, its lines lost (HST2)",
     HISTORY,
     "        if size and size + len(data) > MAX_BYTES:",
     "        if size + len(data) > MAX_BYTES:"),
    ("M9899", "the rotation's journal closed again when its close raised: a number perhaps given to another "
     "file since (HST2)", HISTORY,
     "            old, fd = fd, -1                               # closed once, raise or not: never a number reused\n"
     "            os.close(old)\n",
     "            os.close(fd)\n            fd = -1\n"),
    ("M9900", "history.1 read after a history.jsonl cut by READ_MAX: its lines, then a gap where the cut line "
     "was (HST2, r1)", HISTORY,
     "        return _tail(prev, 0 if cut else READ_MAX - len(now))[0], now\n",
     "        return _tail(prev, READ_MAX - len(now))[0], now\n"),
]
TESTS = {
    "M9897": "tests/unit/test_config_queue.py -k hst2",
    "M9898": "tests/unit/test_config_queue.py -k hst2",
    "M9899": "tests/unit/test_config_queue.py -k hst2",
    "M9900": "tests/unit/test_config_queue.py -k hst2",
}
