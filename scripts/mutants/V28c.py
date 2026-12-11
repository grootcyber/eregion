"""V28c (#1968, after V28b #1955): the watch's own Graph token, its header or claims JSON in another encoding than
UTF-8, or its signature decoding to no byte, is refused before any request (glorfindel/providers/azure/graph.py,
`compact_claims`, `_json_object`, `_decoded`). M6190 lets `json.loads` read the bytes (UTF-16 and UTF-32 guessed),
M6191 reads them as UTF-8 with a byte order mark, M6192 checks no signature at all, M6193 takes an empty segment
as decoded, M6194 asks the signature only not to be empty (a single character taken). Measured by
tests/unit/test_watch_graph_rights.py (a fake credential, a fake HTTP session that holds every request): each
killed by a request that left."""
_T = "tests/unit/test_watch_graph_rights.py"
G = "glorfindel/providers/azure/graph.py"
_FORM = f"{_T}::test_a_token_of_no_compact_jwt_form_is_refused_and_said_once"

MUTANTS = [
    ("M6190", "the watch's token's header or claims read from bytes: JSON in UTF-16 or UTF-32 taken (V28c)", G,
     '        out = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_members)\n',
     "        out = json.loads(raw, object_pairs_hook=_unique_members)\n"),
    ("M6191", "the watch's token's header or claims read with a UTF-8 byte order mark (V28c)", G,
     '        out = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_members)\n',
     '        out = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_members)\n'),
    ("M6192", "the watch's token's signature not checked: empty or of one character, it goes to Graph (V28c)", G,
     "    if _decoded(parts[2]) is None:\n        return None\n",
     ""),
    ("M6193", "a JWT's empty segment read as decoded: the empty signature goes to Graph (V28c)", G,
     "    return raw or None\n",
     "    return raw\n"),
    ("M6194", "the watch's token's signature asked only not to be empty: one character goes to Graph (V28c)", G,
     "    if _decoded(parts[2]) is None:\n",
     "    if not parts[2]:\n"),
]

TESTS = {
    "M6190": _FORM,
    "M6191": _FORM,
    "M6192": _FORM,
    "M6193": _FORM,
    "M6194": _FORM,
}
