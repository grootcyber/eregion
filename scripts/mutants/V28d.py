"""V28d (#1971, after V28c #1968): the watch's own Graph token, a member's name repeated in its header or claims at
any depth, is refused before any request (glorfindel/providers/azure/graph.py, `_json_object`, `_unique_members`).
M6195 reads the segments without the check (`json.loads` keeps the last value: `roles` said with a write, then
empty, is taken), M6196 keeps the first value of a name repeated (a write said last is taken), M6197 checks only
`roles`, `wids` and `scp` (a header or a nested object with a name repeated taken), M6198 makes an object with a
name repeated null rather than refused (the token's claims refused, a nested object's repetition taken). Measured
by tests/unit/test_watch_graph_rights.py (a fake credential, a fake HTTP session that holds every request): each
killed by a request that left, at the first read or at the renewal. M6199 is kept free."""
_T = "tests/unit/test_watch_graph_rights.py"
G = "glorfindel/providers/azure/graph.py"
_REPEATED = f"{_T}::test_a_members_name_repeated_is_refused_before_any_request"
_RENEWAL = f"{_T}::test_a_members_name_repeated_at_the_renewal_sends_no_request_more"

MUTANTS = [
    ("M6195", "the watch's token read without the repetition check: a name repeated keeps its last value (V28d)", G,
     '        out = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_members)\n',
     '        out = json.loads(raw.decode("utf-8"))\n'),
    ("M6196", "the watch's token, a name repeated, read with its first value: a right said last is taken (V28d)", G,
     "    out = dict(pairs)\n    if len(out) != len(pairs):\n        raise ValueError(\"a member's name repeated\")\n",
     "    out = dict(reversed(pairs))\n"),
    ("M6197", "the watch's token checked for a repetition of `roles`, `wids` and `scp` alone: the header, a nested "
              "object taken (V28d)", G,
     "    if len(out) != len(pairs):\n",
     '    if len(out) != len(pairs) and {"roles", "wids", "scp"} & set(out):\n'),
    ("M6198", "the watch's token, an object with a name repeated read as null, not refused: nested, it is taken "
              "(V28d)", G,
     "        raise ValueError(\"a member's name repeated\")\n    return out\n",
     "        return None\n    return out\n"),
]

TESTS = {
    "M6195": f"{_REPEATED} {_RENEWAL}",
    "M6196": f"{_REPEATED} {_RENEWAL}",
    "M6197": f"{_REPEATED} {_RENEWAL}",
    "M6198": f"{_REPEATED} {_RENEWAL}",
}
