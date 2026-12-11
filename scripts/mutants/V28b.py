"""V28b (#1955, after V28a #1946): the watch's own Graph token, empty or of no compact JWT form, is refused before
any request (glorfindel/providers/azure/graph.py, `WatchReader`, `compact_claims`). M6057 starts the reader with
the empty token as the one judged last (an empty first token never judged: it goes to Graph), M6058 takes a token
of two or more segments (the second read as its claims: a token of two or five segments whose claims are {}
taken; V28d: a token of two segments asked no signature, as it has none — without, it died by an `IndexError`, not
by the request), M6059 takes a header that is no JSON object. Measured by tests/unit/test_watch_graph_rights.py (a fake
credential, a fake HTTP session that holds every request): each killed by a request that left."""
_T = "tests/unit/test_watch_graph_rights.py"
G = "glorfindel/providers/azure/graph.py"

MUTANTS = [
    ("M6057", "the watch's reader starts with the empty token as judged: an empty first token goes to Graph (V28b)",
     G,
     "        self._judged = None ",
     '        self._judged = ("", "") '),
    ("M6058", "the watch's token of two or five segments read as a JWT: its second segment's claims taken (V28b)",
     G,
     "    if len(parts) != 3 or not all(_B64URL.fullmatch(p) for p in parts):\n        return None\n"
     "    if _decoded(parts[2]) is None:\n",
     "    if len(parts) < 2 or not all(_B64URL.fullmatch(p) for p in parts):\n        return None\n"
     "    if len(parts) > 2 and _decoded(parts[2]) is None:\n"),
    ("M6059", "the watch's token whose header is no JSON object read as a JWT (V28b)", G,
     "    return claims if header is not None else None\n",
     "    return claims\n"),
]

TESTS = {
    "M6057": f"{_T}::test_a_token_of_no_compact_jwt_form_is_refused_and_said_once "
             f"{_T}::test_the_empty_token_is_judged_at_the_first_read_and_again_after_another",
    "M6058": f"{_T}::test_a_token_of_no_compact_jwt_form_is_refused_and_said_once",
    "M6059": f"{_T}::test_a_token_of_no_compact_jwt_form_is_refused_and_said_once",
}
