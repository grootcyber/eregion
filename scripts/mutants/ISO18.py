"""ISO18 (#1719, suite of ISO16's r1): a partial release's keys (`quarantines_left`, I3R; `nsgs_left`, ISO16)
of another shape than Glorfindel writes make the isolation state unreadable, said — never dropped in silence,
« verified » and `released` with the pair left on the NSG the NIC left. Absent, or of the written shape, they
read as before. M381–M385, measured by tests/unit/test_release_left_nsg.py."""
STA = "glorfindel/response/state.py"
SHP = "glorfindel/response/state_files.py"
_L = "tests/unit/test_release_left_nsg.py"

MUTANTS = [
    ("M381", "the partial release's keys no longer checked: one of another shape dropped in silence by its "
             "reader, « verified » and `released`, the pair left on the NSG the NIC left (ISO18)", STA,
     "    if not isinstance(data, dict) or not _release_keys_readable(data):\n",
     "    if not isinstance(data, dict):\n"),
    ("M382", "`nsgs_left`'s NSGs no longer checked as pairs (a group and a name): a short pair, a name not a "
             "text, read and dropped — `released` with the pair left (ISO18)", SHP,
     "                                            and all(_nsg_pair(x) for x in v) for k, v in n.items()))\n",
     "                                            for k, v in n.items()))\n"),
    ("M383", "an absent `nsgs_left` refused: every state written before ISO16, or without a partial release, "
             "unreadable — no release ever lifts it (ISO18)", SHP,
     "    q, n = data.get(\"quarantines_left\", {}), data.get(\"nsgs_left\", {})\n",
     "    q, n = data.get(\"quarantines_left\", {}), data.get(\"nsgs_left\")\n"),
    ("M384", "`quarantines_left` checked as `nsgs_left`'s shape (a list of pairs): the pair I3R writes "
             "refused, its state unreadable, the retry never lifts; a list of pairs read and dropped (ISO18)",
     SHP,
     "    return (isinstance(q, dict) and all(isinstance(k, str) and k and _nsg_pair(v) for k, v in q.items())\n",
     "    return (isinstance(q, dict) and all(isinstance(k, str) and k and isinstance(v, list)\n"
     "                                        and all(_nsg_pair(x) for x in v) for k, v in q.items())\n"),
    ("M385", "the keys checked only beside placements: a partial release's state without them (no state "
             "before, an older version's) keeps a key of another shape, dropped in silence (ISO18)", STA,
     "    if not isinstance(data, dict) or not _release_keys_readable(data):\n",
     "    if not isinstance(data, dict) or \"placements\" in data and not _release_keys_readable(data):\n"),
]
TESTS = {m[0]: _L for m in MUTANTS}
