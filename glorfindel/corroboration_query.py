"""SEC-A3b (#1391, Q4; docs/design/corroboration.md, §3.1): which detections need a proof from another
source — judged by the shape of the rule's query, in a closed list, never by the rule's name.

A query is `not_required` only when both conditions hold, read statically on its text (comments and
strings set apart), before any query and without any read:

- **every table it reads is in the safe list** (`SAFE_TABLES`: tables a local user of a VM cannot write).
  A table read is any identifier that opens a tabular expression, wherever it is: at the head of a
  statement or of a parenthesised expression, just before a `|`, as the operand of `join`, `lookup`,
  `union`, the first token inside the parentheses of `join (`, `lookup (`, `union (`, `in (`, `!in (`,
  `in~ (`, `has_any (`, `has_all (`, `toscalar(`, `materialize(`. Each one is a safe table, or a name a
  `let` bound earlier to a tabular expression (itself read by the same rule);
- **every operator and every function is in a closed list** (`OPERATORS`, `FUNCTIONS`: those of the
  shipped rules, and the common scalar ones). Anything else makes the proof required, without trying to
  understand it: `search`, `find`, `print`, `evaluate`, `mv-apply`, `partition`, `facet`, `fork`, `as`,
  `invoke`, `table(`, `workspace(`, `app(`, `datatable`, `externaldata`, a function stored in the
  workspace (a name followed by `(` that is no function of the list, or a head that is neither a safe
  table nor a `let`), a lambda (`{`), a control command (`.show`), a string that never ends, a character
  the reader does not know — or a query that reads no table at all.

The second condition catches what the first would miss: a sub-query in a shape the reader does not know
fails the closed list, so the exemption. A mere mention of a safe table exempts nothing (M4580): it is
the shape of each tabular head that is read, `Perf | where Computer in (Syslog | …)` reads Syslog. The
regexes of `_reads_activity_table` and `_reads_entra_table`, which find a name anywhere in the text,
harden a plan; they never exempt.
"""
from __future__ import annotations

import re

# The tables a local user of a VM cannot write (§3.1): the agent's counters of the kernel (Perf, CR3), what
# Azure Storage writes (StorageBlobLogs), traffic analytics (NTANetAnalytics), and the tables of the control
# plane and of the identities — never autonomous anyway (AL1, C2). Never the audit channel's table: measured on
# 01/12 (CR17), it is no proof (Jonathan, 01/12). Its name stays the contract's (`infra/terraform/audit_channel.yaml`).
AUDIT_TABLE = "EregionAudit_CL"
SAFE_TABLES = frozenset({
    "Perf", "StorageBlobLogs", "NTANetAnalytics",
    "AzureActivity",
    "AuditLogs", "SigninLogs", "AADServicePrincipalSignInLogs", "AADNonInteractiveUserSignInLogs",
    "AADManagedIdentitySignInLogs",
})

# The tabular operators a pipe may lead to (those of the shipped rules, and their plain kin). `order` and
# `sort` take `by`; hyphenated ones are read whole (`project-away`).
OPERATORS = frozenset({
    "where", "filter", "extend", "project", "project-away", "project-rename", "project-reorder",
    "project-keep", "summarize", "join", "lookup", "union", "order", "sort", "take", "limit", "top",
    "distinct", "count", "mv-expand", "serialize",
})
# The scalar and aggregation functions a call may name (the shipped rules', and common pure ones). None
# reads a table: `toscalar` and `materialize` are read apart (their argument is tabular).
FUNCTIONS = frozenset({
    # scalar
    "ago", "now", "bin", "datetime", "timespan", "dynamic", "real", "int", "long", "bool", "string",
    "double", "decimal", "guid",
    "iff", "iif", "case", "coalesce", "not", "isempty", "isnotempty", "isnull", "isnotnull",
    "tolower", "toupper", "tostring", "toint", "tolong", "todouble", "toreal", "todatetime", "totimespan",
    "tobool", "todynamic", "todecimal", "parse_json", "extract", "extract_all", "split", "strcat",
    "strcat_delim", "strcat_array", "strlen", "substring", "trim", "trim_start", "trim_end",
    "replace_string", "replace_regex", "indexof", "countof", "reverse", "array_length", "array_concat",
    "array_slice", "set_has_element", "set_union", "set_intersect", "set_difference", "bag_keys",
    "bag_pack", "pack", "pack_array", "prev", "next", "row_number", "max_of", "min_of", "round", "abs",
    "floor", "ceiling", "log", "log10", "exp", "pow", "sqrt", "hash", "hash_sha256",
    "ipv4_is_private", "ipv4_is_in_range", "ipv4_is_match", "parse_ipv4", "ipv6_is_match",
    "format_datetime", "format_timespan", "startofday", "endofday", "startofhour", "datetime_diff",
    "datetime_add", "unixtime_seconds_todatetime", "unixtime_milliseconds_todatetime",
    "dayofweek", "hourofday", "typeof", "gettype", "column_ifexists",
    # aggregation
    "count", "countif", "dcount", "dcountif", "sum", "sumif", "min", "max", "minif", "maxif", "avg",
    "avgif", "make_set", "make_set_if", "make_list", "make_list_if", "make_bag", "make_bag_if",
    "arg_max", "arg_min", "take_any", "take_anyif", "any", "anyif", "percentile", "percentiles", "stdev",
    "variance",
})
# A tabular expression starts right after these, inside their parentheses (or as their operand).
_TABULAR_CALLS = frozenset({"toscalar", "materialize"})
# A list of values, or a tabular expression, inside their parentheses.
_LIST_OPS = frozenset({"in", "has_any", "has_all"})
# What may follow a table at a tabular head: a pipe, the end of its parentheses, of its statement, the next
# operand of a union, or the `on` of a join or a lookup — never a joker (`Perf*`).
_AFTER_HEAD = frozenset({"|", ")", ",", ";", "", "on"})
# Words that may come before `(` without being a call: the operators' own keywords.
_KEYWORDS = frozenset({"where", "filter", "and", "or", "by", "on", "between", "extend", "project",
                       "summarize", "let", "kind", "join", "lookup", "union"})

_IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_NUMBER = re.compile(r"[0-9][0-9.]*[A-Za-z]*")
_PUNCT = ("==", "!=", "=~", "!~", "<=", ">=", "<>", "..",
          "|", "(", ")", "[", "]", ",", ";", "=", "<", ">", "+", "-", "*", "/", "%", ".", ":", "!", "~", "?")
_STRING_PREFIX = re.compile(r"(@|[hH]@?|@[hH])?(\"|')")


class Refused(ValueError):
    """The reader does not know this shape: the proof is required (fail closed)."""


def _string_end(text: str, i: int) -> int:
    """The index right after the string literal that starts at `i` (its prefix included)."""
    if text.startswith("```", i) or text.startswith("~~~", i):
        fence = text[i:i + 3]
        end = text.find(fence, i + 3)
        if end < 0:
            raise Refused("a multi-line string never ends")
        return end + 3
    m = _STRING_PREFIX.match(text, i)
    verbatim = "@" in (m.group(1) or "")
    quote = m.group(2)
    j = m.end()
    while j < len(text):
        c = text[j]
        if c == "\n" and not verbatim:
            raise Refused("a string runs past its line")
        if c == "\\" and not verbatim:
            j += 2
            continue
        if c == quote:
            if verbatim and text.startswith(quote * 2, j):
                j += 2
                continue
            return j + 1
        j += 1
    raise Refused("a string never ends")


def tokens(query: str) -> list[tuple[str, str]]:
    """(kind, text) of each token — `ident`, `num`, `str`, `op` —, comments left out. Raises Refused on
    a character it does not know, or a string that never ends."""
    out: list[tuple[str, str]] = []
    text = query or ""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif text.startswith("//", i):
            nl = text.find("\n", i)
            i = n if nl < 0 else nl
        elif text.startswith("```", i) or text.startswith("~~~", i) or _STRING_PREFIX.match(text, i):
            j = _string_end(text, i)
            out.append(("str", text[i:j]))
            i = j
        elif (m := _IDENT.match(text, i)) is not None:
            out.append(("ident", m.group(0)))
            i = m.end()
        elif (m := _NUMBER.match(text, i)) is not None:
            out.append(("num", m.group(0)))
            i = m.end()
        else:
            for p in _PUNCT:
                if text.startswith(p, i):
                    out.append(("op", p))
                    i += len(p)
                    break
            else:
                raise Refused(f"a character the reader does not know ({c!r})")
    return out


class _Reader:
    """One pass over the tokens: every tabular head and every call, judged on its place."""

    def __init__(self, toks: list[tuple[str, str]]) -> None:
        self.t = toks
        self.lets: set[str] = set()         # names bound by `let` to a tabular expression
        self.scalars: set[str] = set()      # names bound by `let` to a scalar
        self.tables: list[str] = []         # every table read

    def kind(self, i: int) -> str:
        return self.t[i][0] if 0 <= i < len(self.t) else ""

    def text(self, i: int) -> str:
        return self.t[i][1] if 0 <= i < len(self.t) else ""

    def head(self, i: int, where: str) -> None:
        """Token `i` opens a tabular expression: a safe table, or a tabular `let`."""
        while self.text(i) == "(":
            i += 1
        if self.kind(i) != "ident":
            raise Refused(f"{where}: no table at the head of a tabular expression ({self.text(i) or 'end'})")
        name = self.text(i)
        if self.text(i + 1) not in _AFTER_HEAD:
            # `union Perf*` reads every table whose name starts so (`Perf…_CL`, a text log a VM fills): a safe
            # name is safe whole, never a prefix, nor followed by anything the reader does not know.
            raise Refused(f"{where}: {name} followed by {self.text(i + 1)!r}, a shape the reader does not know")
        if name in self.lets:
            return
        if name not in SAFE_TABLES:
            raise Refused(f"{where}: reads {name}, which is not in the safe list")
        self.tables.append(name)

    def params_end(self, i: int) -> int:
        """Past an operator's `name=value` parameters (`kind=leftouter`, `hint.strategy=shuffle`)."""
        while self.kind(i) == "ident":
            j = i + 1
            while self.text(j) == "." and self.kind(j + 1) == "ident":
                j += 2
            if self.text(j) != "=" or self.kind(j + 1) not in ("ident", "num", "str"):
                return i
            i = j + 2
        return i

    def statement(self, start: int, end: int) -> None:
        if start >= end:
            return
        if self.text(start) == "let":
            if self.kind(start + 1) != "ident" or self.text(start + 2) != "=":
                raise Refused("a `let` the reader does not know")
            name, body = self.text(start + 1), start + 3
            first = body
            while self.text(first) == "(":
                first += 1
            tabular = (self.kind(first) == "ident" and self.text(first + 1) != "("
                       and self.text(first) not in self.scalars)
            self.expression(body, end, tabular)
            (self.lets if tabular else self.scalars).add(name)
            return
        self.expression(start, end, True)

    def expression(self, start: int, end: int, tabular: bool) -> None:
        if tabular:
            self.head(start, "statement")
        i = start
        while i < end:
            k, s = self.t[i]
            if k == "op" and s in ("{", "}"):
                raise Refused("a lambda or a function body")
            if k == "op" and s == "|":
                self.pipe(i + 1, end)
            elif k == "ident":
                i = self.ident(i, end)
                continue
            i += 1

    def pipe(self, i: int, end: int) -> None:
        """After a `|`: a known operator; its tabular operands judged."""
        if self.kind(i) != "ident":
            raise Refused(f"a pipe leads to no operator ({self.text(i) or 'end'})")
        name = self.text(i)
        j = i + 1
        while self.text(j) == "-" and self.kind(j + 1) == "ident":      # project-away, mv-expand…
            name += "-" + self.text(j + 1)
            j += 2
        if name not in OPERATORS:
            raise Refused(f"an operator outside the closed list ({name})")

    def ident(self, i: int, end: int) -> int:
        """An identifier: a call judged, a tabular operand judged; returns where to go on."""
        name = self.text(i)
        nxt = self.text(i + 1)
        if self.text(i - 1) == "|":
            if name in ("join", "lookup", "union"):
                j = self.params_end(self._skip_hyphen(i) + 1)
                self.operand(j, name)
                if name == "union":
                    self._union_rest(j, end)
                return j
            return self._skip_hyphen(i) + 1
        if nxt == "|" and self.text(i - 1) == "(":
            # `(Syslog | …)` in any place: a sub-query, whatever function or operator holds it.
            self.head(i, "before a pipe")
            return i + 1
        if name in _LIST_OPS:
            # `in (…)`, `in~ (…)`, `!in (…)`, `has_any (…)`: a list of values, or a tabular expression.
            j = i + 1 + (self.text(i + 1) == "~")
            if self.text(j) == "(":
                self.listed(j + 1, name)
            return i + 1
        if nxt == "(" and self.text(i - 1) != ".":
            if name in _TABULAR_CALLS:
                self.head(i + 2, f"{name}(")
            elif name not in FUNCTIONS and name not in _KEYWORDS:
                raise Refused(f"a call outside the closed list ({name})")
        return i + 1

    def listed(self, j: int, op: str) -> None:
        """The first token inside `in (`: a value (a string, a number, a call such as `dynamic(…)`, a
        scalar `let`) — or else a tabular head."""
        k = self.kind(j)
        if k in ("str", "num") or self.text(j) in ("-", "+"):
            return
        if k == "ident" and (self.text(j + 1) == "(" or self.text(j) in self.scalars):
            return
        self.head(j, f"{op} (")

    def operand(self, j: int, op: str) -> None:
        if self.text(j) == "(":
            self.head(j + 1, f"{op} (")
        else:
            self.head(j, op)

    def _skip_hyphen(self, i: int) -> int:
        while self.text(i + 1) == "-" and self.kind(i + 2) == "ident":
            i += 2
        return i

    def _union_rest(self, j: int, end: int) -> None:
        """`union A, B, (C | …)`: each operand a tabular head."""
        depth = 0
        k = j
        while k < end:
            s = self.text(k)
            if s == "(":
                depth += 1
            elif s == ")":
                depth -= 1
            elif s == "|" and depth == 0:
                return
            elif s == "," and depth == 0:
                self.operand(k + 1, "union")
            k += 1


def judge(query: str) -> tuple[bool, str]:
    """(required, why) for a rule's query (Q4). `required` False only when the closed lists hold; any
    shape the reader does not know makes it True (fail closed) — `why` says which."""
    try:
        toks = tokens(query)
        reader = _Reader(toks)
        starts, depth = 0, 0
        for i, (k, s) in enumerate(toks + [("op", ";")]):
            if k == "op" and s in ("(", "["):
                depth += 1
            elif k == "op" and s in (")", "]"):
                depth -= 1
            elif k == "op" and s == ";" and depth == 0:
                reader.statement(starts, i)
                starts = i + 1
        if depth != 0:
            raise Refused("unbalanced brackets")
        if not reader.tables:
            raise Refused("the query reads no table")
    except Refused as exc:
        return True, str(exc)
    return False, "reads only " + ", ".join(sorted(set(reader.tables)))


def required(query: str) -> bool:
    """Does a line of this query need a proof from another source (Q4)?"""
    return judge(query)[0]
