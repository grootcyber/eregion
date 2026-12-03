"""SEC-A4c (#1567): at load (`explain`, the data plane), a routing key named in brackets is refused whatever its
form — prefixed (`[h'x']`, `[H'x']`), verbatim, several strings, glued to an option or a word, in any stage, a
`let` comprised —, a name in brackets that is no plain identifier too, and a `join` or a `lookup` is read as the
measure reads it (`_joined`): kept only when its other side, read, brings no key. Each mutant takes a guard back:
the prefix forgotten — everywhere (M9501) or in the stages that write only (M9502) —, the several strings forgotten
— the name read as its first (M9503), the bracket of several not seen (M9504) —, the join not read on the data
plane (M9505) or read without every table carrying a key (M9506), the refusal of a key in brackets removed
(M9507), the escape read as a name (M9508), the key's case (M9509), the `let` not read (M9510). M9501–M9510,
measured by tests/unit/test_rule_routing_brackets.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the tests that catch it); paths as plain strings.
"""
RR = "eregion_core/rule_routing.py"
_T = "tests/unit/test_rule_routing_brackets.py"

MUTANTS = [
    ("M9501", "a name in brackets prefixed (`[h'x']`) not seen, by the load nor the measure (SEC-A4c)", RR,
     """_OPEN = r'\\[\\s*(?:[hH]\\s*)?"'""", """_OPEN = r'\\[\\s*"'"""),
    ("M9502", "a stage that writes (`mv-expand`) blind to a prefixed name in brackets (SEC-A4c)", RR,
     "_BRACKETED = re.compile(_OPEN)", """_BRACKETED = re.compile(r'\\[\\s*"')"""),
    ("M9503", "a name in several strings (`['_Resource' 'Id']`) read as its first (SEC-A4c)", RR,
     """    return "".join(strings[int(k)] for k in re.findall(r'"(\\d+)"', m.group(0)))""",
     """    return "".join(strings[int(k)] for k in re.findall(r'"(\\d+)"', m.group(0))[:1])"""),
    ("M9504", "a name in several strings not seen as a name in brackets (SEC-A4c)", RR,
     """_BRACKET = re.compile(_OPEN + r'\\d+"(?:\\s*(?:[hH]\\s*)?"\\d+")*\\s*\\]')""",
     """_BRACKET = re.compile(_OPEN + r'\\d+"\\s*\\]')"""),
    ("M9505", "a `join` or a `lookup` kept on trust on the data plane, whatever its other side brings (SEC-A4c)", RR,
     '            if _joined(op, rest, have, lets, depth, ctx or {"base": ROUTING_COLUMNS, "unread": False}):',
     '            if ctx is None or _joined(op, rest, have, lets, depth, ctx):'),
    ("M9506", "a `join` read on the data plane as if no table carried a key (SEC-A4c)", RR,
     '            if _joined(op, rest, have, lets, depth, ctx or {"base": ROUTING_COLUMNS, "unread": False}):',
     '            if _joined(op, rest, have, lets, depth, ctx or {"base": _NONE, "unread": False}):'),
    ("M9507", "a routing key named in brackets no longer refused at load (SEC-A4c)", RR,
     '    return (_NONE, why) if why else (keys, "")', '    return keys, ""'),
    ("M9508", "a name in brackets with an escape KQL may decode read as another name (SEC-A4c)", RR,
     '        if not _IDENT.match(name):\n'
     '            return "a name in brackets that is no plain identifier (KQL may decode it)"\n',
     ""),
    ("M9509", "a routing key in brackets in another case (`[h'_resourceid']`) not seen (SEC-A4c)", RR,
     "        if name.lower() in _ROUTING_LOWER:", "        if name in ROUTING_COLUMNS:"),
    ("M9510", "a routing key in brackets inside a `let` not seen (SEC-A4c)", RR,
     "    why = _bracketed_key(text, strings, lexemes)", "    why = _bracketed_key(main, strings, lexemes)"),
]

TESTS = {mid: _T for mid, *_ in MUTANTS}
