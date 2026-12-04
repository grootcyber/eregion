"""What a detection rule's rows can be routed by, read in its query (SEC-A4, V-04).

A row of the data plane goes to the VM it names: its `_ResourceId`, which Azure writes, or the
private address that made a storage call (`CallerIpAddress`, which the storage service writes).
Never by `Computer`: root on a VM chooses its host name, and a row routed by it made Glorfindel
isolate or block in another VM's name (V-04). A rule whose rows carry neither key would route
nothing: refused at load, approval included.

`explain(query)` reads the query's text, the strictest reading — it refuses at the slightest
doubt rather than follow a value:

- a key is kept only while it holds the value Azure wrote. A table carries `_ResourceId`; a
  storage table (`STORAGE_TABLES`) carries `CallerIpAddress` too; `union`: what every operand
  carries. `project`, `distinct`, `summarize … by`, `arg_max`/`arg_min` keep a key only if they
  name it and it is still there; `project-away`, `project-keep`, `project-rename` drop it;
- a query that **writes** a key anywhere — whatever the case: `extend`, `project X = …`,
  `project-rename`, `summarize X = …`, a named output of `arg_*`, `parse … with … X:string`,
  `print`, `datatable`, a `let` — is refused, whatever it writes from. One form only is read as
  no write: the port taken off the storage caller's address, exactly
  `CallerIpAddress = tostring(split(CallerIpAddress, ":")[0])` (`data-exfiltration-blob`), the whole of its
  assignment (DET1d: not `… == ""`);
- an assignment of a form it does not read (a bracketed name `['…']`, a tuple `(a, b) = …`, any
  top-level `=` whose left is not a bare name), an operator it does not know, a source it cannot
  read (a `datatable`, a `print`, an `evaluate`, `union withsource=`), a string not closed: the
  empty set — refused, never assumed.
- SEC-A4c: a routing key **named in brackets**, wherever it stands and whatever its form and case (prefixed
  `[h'…']`, verbatim `[@'…']`, several strings `['…' '…']`, glued to an option or a word, a `let` comprised),
  and a name in brackets that is no plain identifier (an escape KQL may decode): refused — the names
  `_bracket_names` reads for the measure, read as it reads them (`_bracket_name`). Never taken for a name: the
  elements of a `dynamic(…)` literal, an expression's index glued to its `)` or `]` (`parse_json(x)[@'a-b']`),
  whatever its form; an index after a blank (`Properties ['a b']`) is read as a name, refused if it is no plain
  identifier;
- a `join`, a `lookup`: read as the measure reads them (`_joined`, every table of the other side carrying a
  key) — kept when the kind keeps only the left rows (`leftanti`, `leftsemi`), or, `inner`/`innerunique`/
  `leftouter` (a `lookup`'s default), when the other side, read, carries none: a whole table there carries
  `_ResourceId`, refused — project the other side without a key (`(Heartbeat | project Computer, OSType)`); any
  other kind (`fullouter`, `rightouter`…), refused, the kinds read told; another side that may bring a key:
  refused;
- a query of more than one tabular expression (`T1 | …; T2 | …`): refused — the rule poller reads every table the
  query returns, the reading proves one; a `let` and the real forms of a `set`, a `declare`, an `alias`
  (`_NO_RESULT`) are no result, any other statement is one. The measure reads it by the same rule (`_one_result`,
  DET1e): its keys and its source not told.

A reading of the text, not KQL's parser: a query it refuses can be one Log Analytics would run
(rewrite it so the last `project` or `summarize … by` names `_ResourceId` as the table wrote it).
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import re

# What a row is routed by (detection_rules.RowAttribution): the resource Azure wrote, then the
# address that made the call. `ResourceId` is read by the row's attribution, never counted here.
RESOURCE_COLUMNS = ("_ResourceId", "ResourceId")
CALLER_COLUMNS = ("CallerIpAddress",)
ROUTING_COLUMNS = frozenset(RESOURCE_COLUMNS + CALLER_COLUMNS)
_ROUTING_LOWER = frozenset(c.lower() for c in ROUTING_COLUMNS)

# The tables where the storage service writes the caller's address (C1): anywhere else — a
# custom table fed from the VM — a `CallerIpAddress` would be root's word.
STORAGE_TABLES = frozenset({"StorageBlobLogs", "StorageFileLogs", "StorageQueueLogs", "StorageTableLogs"})

# Every table of Log Analytics carries `_ResourceId`, its standard column.
_TABLE = frozenset({"_ResourceId"})
_STORAGE = frozenset({"_ResourceId", "CallerIpAddress"})
_NONE: frozenset = frozenset()

# Stages that keep every column (they filter, order, add). A `join`, a `lookup`: read as the measure reads them
# (`_joined`, SEC-A4c), never kept on trust.
_KEEP = frozenset({
    "where", "filter", "order", "sort", "take", "limit", "top", "sample", "as", "render",
    "project-reorder",
})
# Stages that may write a column named in them (`parse … with * "x" _ResourceId:string`,
# `mv-expand _ResourceId`): refused when one names a key, or a name in brackets.
_WRITES = frozenset({"parse", "parse-where", "parse-kv", "mv-expand", "mv-apply", "serialize"})
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_OP = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_-]*)")
# A key written anywhere in the query, whatever the case: `Key = …` (not `==`, `=~`) or
# `Key:type` (parse, datatable, a function's parameter).
_KEY_WRITTEN = re.compile(
    r"(?<![\w.$])(" + "|".join(sorted(ROUTING_COLUMNS)) + r")\s*(=(?![=~])|:)", re.IGNORECASE)
_KEY_NAMED = re.compile(r"(?<![\w.$])(" + "|".join(sorted(ROUTING_COLUMNS)) + r")\b", re.IGNORECASE)
# The opening of a string in brackets, masked: `['x']`, `[@'x']` (`["<n>"`), prefixed `[h'x']` (`[h"<n>"`) — one
# fragment for the load (`_BRACKETED`, in a stage of `_WRITES`) and the measure (`_BRACKET`), SEC-A4c.
_OPEN = r'\[\s*(?:[hH]\s*)?"'
_BRACKETED = re.compile(_OPEN)
# A string in brackets (`['_ResourceId']`, `["x"]`, masked to `["<n>"]`): a column's name, or an index
# (`Properties["a"]`) — a number's index (`split(x, ":")[0]`) holds no string. `_bracket_names` tells which.
# DET1d, sixth round: a string prefixed (`[h'x']`, masked `[h"<n>"]`; `@` absorbed by the mask, read by its lexeme) or
# several strings (`['a' 'b']`) too (`parse … with [h'x']`, `mv-expand [h'x'] = …`): the name, its strings joined —
# glued to a word or a `)` too, since the seventh round (`_bracket_names`).
_BRACKET = re.compile(_OPEN + r'\d+"(?:\s*(?:[hH]\s*)?"\d+")*\s*\]')
# The word glued to a bracket: an operator's (`project-away['x']`) makes it a name, an expression's an index.
_WORD_BEFORE = re.compile(r"(?<![\w.$-])([A-Za-z][A-Za-z0-9_-]*)$")
_OPERATOR_WORDS = frozenset({
    "project", "project-away", "project-keep", "project-rename", "project-reorder", "extend", "distinct",
    "summarize", "by", "on", "where", "filter", "sort", "order", "top", "serialize", "mv-expand", "mv-apply",
    "parse", "parse-where", "parse-kv", "make-series", "lookup", "join", "and", "or", "in", "with",
})
# DET1d, seventh round: the end of an operator's options (`mv-expand kind=array`, `with_itemindex=i`,
# `bagexpansion=bag`, `parse kind=regex flags=U`): a bracket glued to it opens the operator's name, never an index.
_OPTIONS_END = re.compile(
    r"(?:^|[|(])\s*(?:mv-expand|mv-apply|parse|parse-where|parse-kv|summarize|make-series)"
    r"(?:\s+[A-Za-z_][\w.]*\s*=\s*[A-Za-z_]\w*)+$", re.IGNORECASE)
_JOIN_KIND = re.compile(r"\bkind\s*=\s*(\w+)", re.IGNORECASE)
# An assignment read whole (DET1d): its expression ends where the item does — a `,`, a `|`, a `;`, the end of the
# text —, never the start of an expression that goes on (`… == ""`, `… in ("10.0.0.4")`).
_WHOLE = r"(?=\s*(?:,|\||;|$))"
# The port taken off the storage caller's address: the one rewrite read as none (masked text,
# its delimiter checked to be ":" in the strings kept aside), the whole of its assignment.
_PORT_OFF = re.compile(
    r"(?<![\w.$])CallerIpAddress\s*=\s*tostring\(\s*split\(\s*CallerIpAddress\s*,\s*\"(\d+)\"\s*\)"
    r"\s*\[\s*0\s*\]\s*\)" + _WHOLE)


class Unreadable(ValueError):
    """The query's text cannot be read (a string or a comment not closed)."""


class _Refused(Exception):
    """A query refused for its routing: what it does, in words."""


def mask(query: str) -> tuple[str, list[str]]:
    """(the query without its comments, each string replaced by `"<n>"`; the strings, in order):
    a `|`, a `;`, a column's name inside a string or a regex is never read as the query's."""
    text, strings, _ = _scan(query)
    return text, strings


def _scan(query: str) -> tuple[str, list[str], list[str]]:
    """`mask`, and each string's lexeme as written — its notation (`@`), its quotes, its fences —, which the
    fingerprint keeps (DET1d, sixth round: `"\\n"` and `@"\\n"` are two strings)."""
    out: list[str] = []
    strings: list[str] = []
    lexemes: list[str] = []
    i, n = 0, len(query)

    def keep(text: str, start: int, end: int) -> None:
        out.append(f'"{len(strings)}"')
        strings.append(text)
        lexemes.append(query[start:end])

    while i < n:
        c = query[i]
        if query.startswith("//", i):
            end = query.find("\n", i)
            i = n if end < 0 else end
            continue
        fence = query[i:i + 3]
        if fence in ("```", "~~~"):            # a multi-line literal (DET1d: `~~~` too, as log_freshness reads it)
            end = query.find(fence, i + 3)
            if end < 0:
                raise Unreadable(f"{fence} string not closed")
            keep(query[i + 3:end], i, end + 3)
            i = end + 3
            continue
        if c == "@" and i + 1 < n and query[i + 1] in "\"'":
            q, j = query[i + 1], i + 2
            while True:
                end = query.find(q, j)
                if end < 0:
                    raise Unreadable("verbatim string not closed")
                if end + 1 < n and query[end + 1] == q:     # a doubled quote, inside
                    j = end + 2
                    continue
                break
            keep(query[i + 2:end].replace(q + q, q), i, end + 1)
            i = end + 1
            continue
        if c in "\"'":
            j = i + 1
            while j < n and query[j] != c:
                if query[j] == "\\":
                    j += 1
                elif query[j] == "\n":
                    raise Unreadable("string not closed")
                j += 1
            if j >= n:
                raise Unreadable("string not closed")
            keep(query[i + 1:j], i, j + 1)
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out), strings, lexemes


def split_top(text: str, sep: str) -> list[str]:
    """`text` split on `sep` outside any parenthesis, bracket or brace."""
    parts, depth, start = [], 0, 0
    for i, c in enumerate(text):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == sep and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return parts


def _assignment(item: str) -> tuple[str, str] | None:
    """(name, expression) of `Name = expr` at the top level, None when the item assigns nothing
    (`==`, `!=`, `=~`, `!~`, `<=` and `>=` are no assignment). An assignment whose left is not a
    bare name (`['_ResourceId'] = …`, `(a, b) = …`, `hint.x = …`) is refused (B2)."""
    depth = 0
    for i, c in enumerate(item):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "=" and depth == 0:
            before = item[i - 1] if i else ""
            after = item[i + 1] if i + 1 < len(item) else ""
            if before in "=!<>~" or after in "=~":
                continue
            name = item[:i].strip()
            if not _IDENT.match(name):
                raise _Refused(f"an assignment of an unreadable form (“{name[:40]} = …”)")
            return name, item[i + 1:].strip()
    return None


def _named(items: list[str], have: frozenset) -> tuple[set[str], bool]:
    """(the keys these items keep — named bare, and still there; whether one of them is `*`).
    An assignment keeps nothing: one of a key was refused before (`_KEY_WRITTEN`)."""
    out, star = set(), False
    for raw in items:
        item = raw.strip()
        if item == "*":
            star = True
            continue
        if _assignment(item) is None and item in have:
            out.add(item)
    return out, star


def _by(rest: str) -> tuple[str, str]:
    """A summarize's aggregates and its `by` keys."""
    depth = 0
    for m in re.finditer(r"[()\[\]{}]|\bby\b", rest):
        t = m.group(0)
        if t in "([{":
            depth += 1
        elif t in ")]}":
            depth -= 1
        elif depth == 0:
            return rest[:m.start()], rest[m.end():]
    return rest, ""


_KEEP_ALL_AGG = re.compile(r"^(arg_max|arg_min|take_any|any)\s*\((.*)\)\s*$", re.S)


def _summarize(rest: str, have: frozenset, ctx: dict | None = None) -> frozenset:
    aggs, keys = _by(rest)
    out, _ = _named(split_top(keys, ",") if keys.strip() else [], have)
    for raw in split_top(aggs, ","):
        item = raw.strip()
        if _assignment(item) is not None:
            continue                          # a column of its own name: never a key (refused before)
        m = _KEEP_ALL_AGG.match(item)
        if not m:
            continue                          # count(), max(x)…: a column of its own name
        args = [x.strip() for x in split_top(m.group(2), ",")]
        kept = args[1:] if m.group(1).startswith("arg_") else args
        for a in kept:
            _assignment(a)                    # a named output of an unreadable form: refused
        if "*" in kept:
            out |= have                       # every column of the row it picks, as it is
        if m.group(1).startswith("arg_"):     # arg_max(T, _ResourceId): named as it is, if there
            out |= {k for k in kept if k in have}
            if ctx is not None and args and args[0] in have:
                out.add(args[0])              # arg_max(_ResourceId, T): the column it maximizes, kept too
    return frozenset(out)


def _matching(patterns: list[str], have: frozenset) -> set[str]:
    pats = [p.strip() for p in patterns if p.strip()]
    return {c for c in have for p in pats if fnmatch.fnmatchcase(c, p)}


def _unread(ctx: dict | None) -> frozenset:
    """A part the reading does not read: no key — and, for `carried_columns` (`ctx`), said not told."""
    if ctx is not None:
        ctx["unread"] = True
    return _NONE


def _table(name: str, lets: dict[str, str], depth: int, ctx: dict | None = None) -> frozenset:
    if name in lets:
        return _columns(lets[name], lets, depth + 1, ctx)
    if ctx is not None:
        return ctx["base"]
    return _STORAGE if name in STORAGE_TABLES else _TABLE


def _source(head: str, lets: dict[str, str], depth: int, ctx: dict | None = None) -> frozenset:
    head = head.strip()
    if head.startswith("(") and head.endswith(")"):
        return _columns(head[1:-1], lets, depth + 1, ctx)
    if _IDENT.match(head):
        return _table(head, lets, depth, ctx)
    m = _OP.match(head)
    if m and m.group(1) == "union":
        rest = head[m.end():]
        if re.search(r"\bwithsource\b", rest, re.IGNORECASE):
            return _unread(ctx)               # a column it names and writes: never read
        rest = re.sub(r"^\s*((kind|isfuzzy)\s*=\s*\w+\s*)+", "", rest, flags=re.IGNORECASE)
        operands = [x.strip() for x in split_top(rest, ",")]
        if operands and all(_IDENT.match(x) for x in operands):
            out = None
            for x in operands:                # what EVERY operand carries
                cols = _table(x, lets, depth, ctx)
                if ctx is not None and out is not None and cols != out:
                    return _unread(ctx)       # some rows carry a key, others not: not told, never none
                out = cols if out is None else out & cols
            return frozenset(out or ())
    return _unread(ctx)


def _right_side(rest: str) -> str:
    """A join's right side: `(…)` or a name before `on`; '' when it is of another form."""
    body = re.sub(r"^\s*((kind|hint\.\w+)\s*=\s*\w+\s*)*", "", rest, flags=re.IGNORECASE)
    if body.startswith("("):
        depth = 0
        for i, c in enumerate(body):
            depth += (c in "([{") - (c in ")]}")
            if depth == 0:
                return body[:i + 1] if re.match(r"\s*on\b", body[i + 1:]) else ""
        return ""
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s+on\b", body)
    return m.group(1) if m else ""


# The kinds of a `join`, a `lookup` the reading reads (`_joined`), and what the refusal of another kind says.
_KINDS_READ = frozenset({"inner", "innerunique", "leftouter", "leftanti", "anti", "leftantisemi", "leftsemi"})
_KINDS_TOLD = {"join": "inner, innerunique, leftouter, leftanti or leftsemi", "lookup": "leftouter or inner"}


def _join_kind(op: str, rest: str) -> str:
    """The kind of a `join`, a `lookup` (its options, before the other side), its default when none is said."""
    kind = _JOIN_KIND.search(rest.split("(", 1)[0])
    return kind.group(1).lower() if kind else ("innerunique" if op == "join" else "leftouter")


def _joined(op: str, rest: str, have: frozenset, lets: dict[str, str], depth: int, ctx: dict) -> bool:
    """`carried_columns` (DET1d): does a `join` or `lookup` keep the left side's keys as they are — its kind
    keeps only the left side's columns (`leftanti`, `leftsemi`), or every left row stays and no key of the right
    side reaches the left's name (the left side carrying every key, the right's then suffixed; the right side,
    read, carrying none). Anything else not read: a key of the right side may name a line."""
    kind = _join_kind(op, rest)
    if kind in ("leftanti", "anti", "leftantisemi", "leftsemi"):
        return True
    if kind not in _KINDS_READ:
        return False
    if have >= ctx["base"]:
        return True
    right = _right_side(rest)
    if not right:
        return False
    side = {"base": ctx["base"], "unread": False}
    keys = _source(right, lets, depth, side)
    return not side["unread"] and not keys


def _columns(expr: str, lets: dict[str, str], depth: int = 0, ctx: dict | None = None) -> frozenset:
    """The keys every row of `expr` carries. `ctx` (`carried_columns`): each table carries `ctx["base"]`, and
    a part not read sets `ctx["unread"]` — without it, the data plane's reading, unchanged."""
    if depth > 8:
        return _unread(ctx)
    stages = split_top(expr, "|")
    have = _source(stages[0], lets, depth, ctx)
    for stage in stages[1:]:
        m = _OP.match(stage)
        if not m:
            return _unread(ctx)
        op, rest = m.group(1).lower(), stage[m.end():]
        if op == "join" and re.search(r"\bkind\s*=\s*right(anti|semi)\b", rest, re.IGNORECASE):
            return _unread(ctx)               # the right side's rows: not read
        if op in ("join", "lookup"):
            # SEC-A4c: the data plane reads it as the measure does, every table of the other side carrying any key.
            if _joined(op, rest, have, lets, depth, ctx or {"base": ROUTING_COLUMNS, "unread": False}):
                continue
            if ctx is None and _join_kind(op, rest) not in _KINDS_READ:
                raise _Refused(f"a `{op}` of a kind it does not read: use {_KINDS_TOLD[op]}")
            if ctx is None:
                raise _Refused(f"a `{op}` whose other side may bring a routing key "
                               "(project the other side without a routing key, e.g. "
                               "`(Heartbeat | project Computer, OSType)`)")
            return _unread(ctx)               # the right side may bring a key: not read
        if op == "extend":
            for raw in split_top(rest, ","):
                _assignment(raw.strip())      # an unreadable form refused; a key, refused before
            continue
        if op in _WRITES:
            if _KEY_NAMED.search(rest) or _BRACKETED.search(rest):
                raise _Refused(f"`{op}` names a routing key or a bracketed name")
            continue
        if op in _KEEP:
            continue
        if op == "project":
            have = frozenset(_named(split_top(rest, ","), have)[0])
        elif op == "project-away":
            have = have - _matching(split_top(rest, ","), have)
        elif op == "project-keep":
            have = have & _matching(split_top(rest, ","), have)
        elif op == "project-rename":
            for raw in split_top(rest, ","):
                a = _assignment(raw.strip())
                if a is None:
                    raise _Refused("an unreadable `project-rename`")
                have = have - {a[1]}
        elif op == "summarize":
            have = _summarize(rest, have, ctx)
        elif op == "distinct":
            named, star = _named(split_top(rest, ","), have)
            have = have if star else frozenset(named)
        else:
            return _unread(ctx)               # count, make-series, evaluate, invoke…: not read
    return frozenset(have)


def explain(query: str) -> tuple[frozenset, str]:
    """(the routing keys every row of `query` carries as Azure wrote them, why none when the
    query writes one or cannot be read — '' otherwise). Raises Unreadable on a string or a
    comment not closed."""
    text, strings, lexemes = _scan(query or "")
    # The one rewrite read as none: the port off the storage caller's address.
    text = _PORT_OFF.sub(lambda m: "CallerIpAddress" if strings[int(m.group(1))] == ":" else m.group(0), text)
    written = _KEY_WRITTEN.search(text)
    if written:
        return _NONE, f"the query writes the routing key `{written.group(1)}`"
    main, lets = _one_result(text)
    if main is None:                          # the rule poller reads every table: one tabular result, read whole
        return _NONE, "more than one tabular result: the watch reads every table"
    try:
        keys = _columns(main, lets) if main else _NONE
    except _Refused as exc:
        return _NONE, str(exc)
    why = _bracketed_key(text, strings, lexemes)
    return (_NONE, why) if why else (keys, "")


# Before a bracket that names no column at load (SEC-A4c, second round): a literal's elements (`dynamic(['x'])`), an
# expression's index glued to its `)` or `]` (`parse_json(x)[@'user-name']`, `x['a'][h'b']`) — never a word's.
_LITERAL_OPEN = re.compile(r"(?<![\w.$])dynamic\s*\(\s*$")
_INDEX_OF = re.compile(r"[)\]]$")


def _bracketed_key(text: str, strings: list[str], lexemes: list[str]) -> str:
    """SEC-A4c: why a name in brackets of the masked `text` is refused — a routing key, whatever its case and form
    (prefixed `h`, verbatim `@`, several strings, glued to an option or a word), or a name not read as a bare
    identifier (an escape KQL may decode) — wherever it stands, a `join`'s other side, a `let` comprised; ''
    otherwise. The names are the measure's (`_bracket_names`), read as it reads them (`_bracket_name`), but for the
    elements of a `dynamic(…)` literal and the index of an expression glued to its `)` or `]`: a value, never a
    column's name (second round)."""
    for m in _bracket_names(text, lexemes):
        before = text[:m.start()]
        if _LITERAL_OPEN.search(before) or _INDEX_OF.search(before):
            continue
        name = _bracket_name(m, strings)
        if not _IDENT.match(name):
            return "a name in brackets that is no plain identifier (KQL may decode it)"
        if name.lower() in _ROUTING_LOWER:
            return f"the query names the routing key `{_CANONICAL[name.lower()]}` in brackets"
    return ""


def _one_result(text: str) -> tuple[str | None, dict[str, str]]:
    """(the query's one tabular result — '' when it has none, None when it has more than one —, its `let`s by name),
    from its masked text. The rule poller reads every table the query returns, their rows flattened: a query of
    several results is read whole or not at all — refused at load (`explain`, SEC-A4c), not told by the measure
    (`carried_columns`, `source_tables`, DET1e), never its last expression alone."""
    results, lets = _results(text)
    return (None if len(results) > 1 else results[0] if results else ""), lets


# The statements that return no table (SEC-A4c, third round), in their real forms only: `set <option>` (dotted or
# not) then nothing or `=`, `declare query_parameters(`, `declare pattern`, `alias database`. Any other statement is
# a result — `alias | take 10`, a `let` named `alias`, `set`, `declare` comprised.
_NO_RESULT = re.compile(
    r"^(?:set\s+[A-Za-z_][\w.]*\s*(?:=|$)|declare\s+query_parameters\s*\(|declare\s+pattern\b|alias\s+database\b)")


def _results(text: str) -> tuple[list[str], dict[str, str]]:
    """(the query's tabular expressions, in order — every statement but a `let` and the real forms of a `set`, a
    `declare`, an `alias` (`_NO_RESULT`) —, its `let`s by name), from its masked text. The rule poller reads every
    table the query returns (SEC-A4c)."""
    statements = [s.strip() for s in split_top(text, ";")]
    statements = [s for s in statements if s]
    lets: dict[str, str] = {}
    results: list[str] = []
    for s in statements:
        m = re.match(r"^let\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", s, re.S)
        if m:
            lets[m.group(1)] = m.group(2)
        elif not _NO_RESULT.match(s):
            results.append(s)
    return results, lets


_CANONICAL = {c.lower(): c for c in ROUTING_COLUMNS}


def _bracket_names(text: str, lexemes: list[str] | None = None) -> list[re.Match]:
    """The strings in brackets of the masked `text` that name a column (DET1d): one after a space, a `,`, a `(`, a
    `=`, a `|` — or glued to an operator (`project-away['x']`) or to the end of its options (`mv-expand
    kind=array['x']`) —; one prefixed (`[h'x']`, `[@'x']` by its lexeme, `lexemes`) or of several strings (`['a'
    'b']`), wherever it stands, glued to an expression too (seventh round: an index of a dynamic is never written so
    in the rules read; stricter). Never a plain string glued to an expression (an index: `Properties["a"]`,
    `parse_json(x)["a"]`)."""
    out = []
    for m in _BRACKET.finditer(text):
        before = text[:m.start()]
        keys = re.findall(r'"(\d+)"', m.group(0))
        if not before or not (before[-1].isalnum() or before[-1] in "_)].$"):
            out.append(m)
        elif "h" in m.group(0).lower() or len(keys) > 1:
            out.append(m)                     # prefixed or joined: a name, glued or not
        elif lexemes is not None and any(lexemes[int(k)].startswith("@") for k in keys):
            out.append(m)                     # verbatim: a name, glued or not
        elif _OPTIONS_END.search(before):
            out.append(m)                     # glued to an operator's option: its name
        elif (w := _WORD_BEFORE.search(before)) and w.group(1).lower() in _OPERATOR_WORDS:
            out.append(m)
    return out


# A projection's stage, wherever it stands (after a `|`, in a `let`, in parentheses); `project-reorder` is not one.
_PROJECTION = re.compile(r"(?:^|\|)\s*(project-away|project-keep|project-rename|project)(?![\w-])", re.IGNORECASE)
# An operand of `project-away`, `project-keep`: a name, or a pattern with wildcards.
_PATTERN = re.compile(r"^[A-Za-z_*][A-Za-z0-9_*]*$")


def _operand_read(op: str, item: str) -> bool:
    """Whether the measure reads this operand of a projection in full: a name or a pattern (`project-away`,
    `project-keep`), `New = Old` of two names (`project-rename`), a name or `Name = expression` (`project`)."""
    if op in ("project-away", "project-keep"):
        return bool(_PATTERN.match(item))
    try:
        a = _assignment(item)
    except _Refused:
        return False                          # a left side of a form it does not read
    if op == "project-rename":
        return a is not None and bool(_IDENT.match(a[1]))
    return a is not None or bool(_IDENT.match(item))


def _projection_unread(text: str) -> bool:
    """DET1d, fifth round: whether an operand of a `project`, `project-away`, `project-keep` or `project-rename` of
    the masked `text` is one the measure does not read in full (an expression with no name, a string; a name in
    brackets, `[h"0"]`, `["0" "1"]`, is `_bracket_names`' since the sixth round):
    its keys then not told — never an operand passed over, which `project-away` would read as dropping nothing."""
    for m in _PROJECTION.finditer(text):
        op, depth, end = m.group(1).lower(), 0, len(text)
        for i in range(m.end(), len(text)):
            c = text[i]
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if depth == 0:
                    end = i
                    break
                depth -= 1
            elif c in "|;" and depth == 0:
                end = i
                break
        items = [x.strip() for x in split_top(text[m.end():end], ",")]
        if any(item and not _operand_read(op, item) for item in items):
            return True
    return False


def _not_followed(text: str, lexemes: list[str] | None = None) -> bool:
    """A name in brackets, or a projection's operand not read in full (masked `text`, its strings' `lexemes`)."""
    return bool(_bracket_names(text, lexemes)) or _projection_unread(text)


def names_in_brackets(query: str) -> bool:
    """DET1d: whether `query` names a column in brackets (`['_ResourceId']`, `project-away["x"]`; prefixed or in
    several strings, `[h'x']`, `[@'x']`, `['a' 'b']`, wherever it stands, glued to a word too: `parse … with`,
    `mv-expand kind=array[h'x']`, `Properties[h'a']`; a plain one glued to an operator's options,
    `mv-expand kind=array['x']` — `_bracket_names`), or gives a projection
    an operand the measure does not read in full (`project tostring(_ResourceId)`, `project-away @'x'`,
    `_projection_unread`) — the measure's keys then not told (`carried_columns`, and the data plane's in
    `detection_reliability.route_keys`): KQL may decode the name (an escape). `explain` refuses the same names
    when one is a routing key or no plain identifier (SEC-A4c). True when the text cannot be read."""
    try:
        text, _, lexemes = _scan(query or "")
    except Unreadable:
        return True
    return _not_followed(text, lexemes)


def _bracket_name(m: re.Match, strings: list[str]) -> str:
    """The name a bracket of `_bracket_names` reads: its strings joined, as KQL reads adjacent strings (`['Caller'
    'IpAddress']`); `h` only hides it from logs, `@` keeps it as written."""
    return "".join(strings[int(k)] for k in re.findall(r'"(\d+)"', m.group(0)))


def _bare_names(text: str, strings: list[str], lexemes: list[str] | None = None) -> str:
    """A name in brackets read as the bare name, its strings joined (`['_ResourceId']`, `[h'_ResourceId']`,
    `['_Resource' 'Id']` are `_ResourceId`); an index, a name that is not an identifier, kept as masked."""
    out, at = [], 0
    for m in _bracket_names(text, lexemes):
        name = _bracket_name(m, strings)
        out += [text[at:m.start()], " " + name if _IDENT.match(name) else m.group(0)]
        at = m.end()
    return "".join(out) + text[at:]


def carried_columns(query: str, base: frozenset = ROUTING_COLUMNS) -> frozenset | None:
    """The routing columns every row of `query` carries as the query leaves them, written or not — the reading
    of the control plane, whose rows the rule poller reads as they come (AL1c, DET1d) —, each table it reads
    carrying `base`. The empty set: established, its rows carry none (a `summarize … by OperationNameValue`).
    None when the text does not tell: a string not closed, a source or an operator it does not read, an
    assignment of a form it does not read, a join whose right side may bring a key, a union whose operands carry
    different keys, `_ResourceId` or `ResourceId` written (never the one Azure wrote), the caller's address
    written where the reading lost it or in a union (its type may differ between operands), a name in brackets
    (`['_ResourceId']`, `project-away['x']`: KQL may decode it, `names_in_brackets`), an operand of a projection
    not read in full (`project-away [h'x']`, `['a' 'b']`), a query of several tabular results or of none (DET1e:
    the rule poller reads every table, `_one_result` — never the last expression's keys said of the others').
    `arg_max(_ResourceId, …)` keeps the column it maximizes."""
    try:
        text, _, lexemes = _scan(query or "")
    except Unreadable:
        return None
    if _not_followed(text, lexemes):
        return None                           # a name in brackets, glued or not, an operand not read: not told
    main, lets = _one_result(text)
    if not main:
        return None                           # no result, or several (DET1e): the rule poller reads each
    ctx: dict = {"base": frozenset(base), "unread": False}
    try:
        have = _columns(main, lets, 0, ctx)
    except _Refused:
        return None
    if ctx["unread"]:
        return None
    written = {_CANONICAL[m.group(1).lower()] for m in _KEY_WRITTEN.finditer(text)}
    if written & set(RESOURCE_COLUMNS):
        return None                           # a resource the query wrote: never the one Azure wrote
    if written and re.search(r"\bunion\b", text, re.IGNORECASE):
        return None                           # an address written in one operand: its type may collide
    if written - have:
        return None                           # a key written the reading does not follow (`extend`, `project X = …`)
    return frozenset(have)


# The shipped rules that fill the caller's address from another line of the same operation (DET1d, fifth round):
# `CallerIpAddress = iif(Fill, NamedCallerIp, CallerIpAddress)` or `iif(OtherCaller, CallerIpAddress, NamedIp)`, the
# name taken by a `take_anyif(CallerIpAddress, …)` — an address Azure wrote. Their form is never read: a condition
# bound to `true`, a predicate always false, the name rewritten by `mv-expand` or a `lookup` fill with nothing, the
# form intact. The exception is the whole text of one of them, recognized by its fingerprint (`fingerprint`):
# glorfindel/rules/azure/detection_rules.yaml (7 rules) and the bench's infra/glorfindel-host/client_rules.bench.yaml
# (1) — the bench's copy by its text as written, `${EREGION_RULE_CANARY_APPID}` in it: the measure reads a rule by
# its query before CAN2 put the GUID in (`DetectionRule.query_as_written`, sixth round). Each string is fingerprinted
# with its notation (`"x"`, `@"x"`, a fence: `_scan`). tests/unit/test_detection_reliability_whole.py ties this set
# to both files, and loads the bench's copy with a GUID: a shipped rule changed turns it red, never a fill taken or
# lost in silence.
SHIPPED_ADDRESS_FILLS = frozenset({
    "5f3893602f38977078ee720e599b0b494d8a2b28c7dabcefe7f9cf172abbce4e",   # nsg-change-outside-glorfindel
    "d4c5ee695de8108b8630c06f05ee0271bdbf88380945456e8efb766ac263109c",   # role-assignment-write
    "58e068158395ba82b3c79d1e6540f4d294d25b8916bca8d8563646733e054e6b",   # snapshot-by-unexpected-caller
    "085c331f7f514e4f9ef1ef92789aeb420dc7357a62633274c68911022419e71b",   # restorepoint-by-unexpected-caller
    "5a3a242f46cb0d94be77a57176999ed7cb0d05839c2e4ed50e858a8e911f6e19",   # run-command-by-glorfindel-outside-…
    "0fce917fc16821e16f2cf0ba65cc7234a1467fe5cbeb6abe97631931c49086f2",   # run-command-by-external-caller
    "983ac46b9f50becadb293bb3bf4b815aec9321629dcc06df83de55f801fb839e",   # bastion-shareable-link-created
    "841931cb2323e1c33a5b652808cdf5c859d094bd3b8c8f4b6b59f11d5ffb7163",   # nsg-change-outside-glorfindel (bench)
})


def _fingerprint(text: str, lexemes: list[str]) -> str:
    """The sha256 of a masked text: its blanks reduced to one space, each string's lexeme as written (`_scan`)."""
    return hashlib.sha256(json.dumps([" ".join(text.split()), lexemes]).encode("utf-8")).hexdigest()


def fingerprint(query: str) -> str | None:
    """DET1d: the fingerprint of a query's whole text normalized — its comments taken off, its blanks outside its
    strings reduced to one space, each string kept as written, its notation with it (`"x"`, `'x'`, `@"x"`, a
    ```` ``` ```` or `~~~` fence: four lexemes, four fingerprints; sixth round). Two texts of one fingerprint differ
    by a comment or a blank only. None when the text cannot be read."""
    try:
        text, _, lexemes = _scan(query or "")
    except Unreadable:
        return None
    return _fingerprint(text, lexemes)


def address_rewritten(query: str) -> bool:
    """DET1d: whether the query writes the caller's address otherwise than as the shipped rules do — the port taken
    off it (`_PORT_OFF`), or the whole text of a shipped rule that fills it from another line of the same operation
    (`SHIPPED_ADDRESS_FILLS`) —: a line's `CallerIpAddress` then says what the query wrote, not an address that made
    the call, its way by address not told. True when the text cannot be read."""
    try:
        text, strings, lexemes = _scan(query or "")
    except Unreadable:
        return True
    if _fingerprint(text, lexemes) in SHIPPED_ADDRESS_FILLS:
        return False                          # a shipped rule, read whole: the address of another line of it
    text = _bare_names(text, strings, lexemes)
    text = _PORT_OFF.sub(lambda m: "CallerIpAddress" if strings[int(m.group(1))] == ":" else m.group(0), text)
    return any(m.group(1).lower() == "calleripaddress" for m in _KEY_WRITTEN.finditer(text))


def strips_port(query: str) -> bool:
    """DET1d, eighth round: whether the query takes the port off the caller's address (`_PORT_OFF`, anywhere in its
    text): its lines then carry what `split(x, ":")[0]` leaves of the address — an IPv4's whole, an IPv6's first
    group (`fd00::4` → `fd00`), which routes to no VM. True when the text cannot be read."""
    try:
        text, strings, lexemes = _scan(query or "")
    except Unreadable:
        return True
    text = _bare_names(text, strings, lexemes)
    return any(strings[int(m.group(1))] == ":" for m in _PORT_OFF.finditer(text))


def source_tables(query: str) -> frozenset | None:
    """DET1d: the tables the lines of the query's one tabular result come from — its source, a `let` it starts
    from read through, each operand of a leading `union` —, never the table of a `let` it only uses (`in (Known)`).
    None when the text does not tell: a function or a `datatable`, a `union` after a `|` or with `withsource=`, a
    wildcard, a string not closed, several tabular results or none (DET1e, `_one_result`)."""
    try:
        text, _ = mask(query or "")
    except Unreadable:
        return None
    main, lets = _one_result(text)
    return _origin(main, lets, 0) if main else None


def _origin(expr: str, lets: dict[str, str], depth: int) -> frozenset | None:
    if depth > 8:
        return None
    stages = split_top(expr, "|")
    if any((m := _OP.match(s)) and m.group(1).lower() == "union" for s in stages[1:]):
        return None                           # rows of another source mixed in after a `|`: not told
    head = stages[0].strip()
    if head.startswith("(") and head.endswith(")"):
        return _origin(head[1:-1], lets, depth + 1)
    if _IDENT.match(head):
        return _origin(lets[head], lets, depth + 1) if head in lets else frozenset({head})
    m = _OP.match(head)
    if not m or m.group(1) != "union" or re.search(r"\bwithsource\b", head, re.IGNORECASE):
        return None
    rest = re.sub(r"^\s*((kind|isfuzzy)\s*=\s*\w+\s*)+", "", head[m.end():], flags=re.IGNORECASE)
    out: set[str] = set()
    for operand in (x.strip() for x in split_top(rest, ",")):
        got = _origin(operand, lets, depth + 1) if _IDENT.match(operand) or operand.startswith("(") else None
        if got is None:
            return None
        out |= got
    return frozenset(out) or None


def routing_columns(query: str) -> frozenset:
    """The routing keys (`ROUTING_COLUMNS`) every row of `query` carries as Azure wrote them;
    the empty set when it cannot tell. Raises Unreadable on a string or a comment not closed."""
    return explain(query)[0]


# The sources of the planes that are not the data plane, and the tables that make a query of
# another source one of them — Glorfindel's reading (`RulePoller._plane`: the detectors'
# `plane`, `_reads_entra_table`, `_reads_activity_table`), copied for whoever cannot import
# glorfindel (analysis/triage.py). tests/unit/test_rule_routing.py compares both.
NOT_DATA_SOURCES = frozenset({"azure_activity", "azure_entra"})
_NOT_DATA_TABLE = re.compile(
    r"\b(azureactivity|auditlogs|signinlogs|aadserviceprincipalsigninlogs|aadnoninteractiveusersigninlogs|"
    r"aadmanagedidentitysigninlogs)\b", re.IGNORECASE)


def data_plane(source: str, query: str) -> bool:
    """Whether a rule of this source and query is of the data plane (its rows routed to a VM)."""
    if (source or "azure_monitor") in NOT_DATA_SOURCES:
        return False
    code = "\n".join(line.split("//", 1)[0] for line in (query or "").splitlines())
    return not _NOT_DATA_TABLE.search(code)


def refusal(query: str) -> str:
    """Why a rule of the data plane with this query cannot load ('' when it can)."""
    try:
        keys, why = explain(query)
    except Unreadable as exc:
        return f"unreadable query ({exc}): its rows do not say which VM they are about"
    if keys:
        return ""
    return ((f"{why}: " if why else "")
            + "its rows carry neither `_ResourceId` nor `CallerIpAddress` as Azure writes them — "
            "a row is never tied to a VM by its `Computer`, which root on the VM chooses "
            "(SEC-A4): keep `_ResourceId` in the last `project` or `summarize … by`, without rewriting it")
