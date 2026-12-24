"""ING2 (#2195): a rule selects on arrival and aggregates on `TimeGenerated` (docs/design/mesure-en-retard.md).

A line can reach Log Analytics long after its own time. A rule that says so declares `late_s`, the delay it
accepts, and its query filters on `ingestion_time()`. Two windows then come out of its longest `ago()`: what it
reads (all of it) and what it selects at each pass (`N`, that window less `late_s`). An aggregated row is one
detection for `N`; an event is itself for as long as the query can read it again.

`late_s` shortens how long an aggregated row stays known. Declared on a query that does not filter on arrival, it
would send the same burst again at each pass: `selection_s` reads the query's text and admits only the forms it
knows. What it does not recognize is refused and said, and the rule runs as it did without the field. What it
cannot see: a query that filters, then joins lines it did not filter, passes — a card repeated, never a silence.

The query's own `Ing*` columns (`COLUMNS`) say when the measured lines were written and how late they came. They
are taken off each row before anything reads it (`split`): never routed, never an identity, never in the signal
nor before the model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from fnmatch import fnmatchcase

COLUMNS = ("IngFirstAt", "IngLastAt", "IngMaxDelayS")
LATE_MAX_S = 6 * 3600                  # beyond, the wait costs more than it brings (§3.4)
# What makes a row an event for `detection_rules._row_identity`: its hour, or both columns of a pair. Without them, it
# is an aggregated row.
_EVENT = (frozenset({"TimeGenerated"}), frozenset({"EntraOperation", "EventId"}),
          frozenset({"OperationNameValue", "CorrelationId"}))
_DATED = frozenset().union(*_EVENT)
# The names the forms rest on: one of them redefined by a `let`, and nothing is recognized.
_FUNCTIONS = frozenset({"ingestion_time", "ago", "max", "iff", "iif", "max_of", "prev", "next", "row_cumsum", "toint"})
_TOKEN = re.compile(
    r"""(?P<skip>\s+|//[^\n]*)
      | (?P<text>[hH]?@"(?:[^"]|"")*"|[hH]?@'(?:[^']|'')*'|[hH]?"(?:\\.|[^"\\\n])*"|[hH]?'(?:\\.|[^'\\\n])*')
      | (?P<span>\d+(?:\.\d+)?[A-Za-z]+)
      | (?P<number>\d+(?:\.\d+)?)
      | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
      | (?P<op>==|!=|=~|!~|<=|>=|<>|\.\.|[=<>()\[\]{},;|.+\-*/%:$~!?@])""", re.VERBOSE)
_UNITS = {**dict.fromkeys(("d", "day", "days"), 86400), **dict.fromkeys(("h", "hr", "hrs", "hour", "hours"), 3600),
          **dict.fromkeys(("m", "min", "mins", "minute", "minutes"), 60),
          **dict.fromkeys(("s", "sec", "secs", "second", "seconds"), 1)}
_OPEN, _CLOSE = {"(": ")", "[": "]", "{": "}"}, frozenset(")]}")
# The kinds of `join` / `lookup` whose rows are all rows of the left side, the one read here.
_LEFT_KINDS = frozenset({"", "inner", "innerunique", "leftouter", "leftsemi", "leftanti"})
# The rows stay the ones selected (or parts of them); their columns are no longer read.
_KEEP_ROWS = frozenset({"distinct", "mv-expand", "parse", "parse-where", "project-away", "project-keep",
                        "project-rename", "project-reorder"})


class _Unread(ValueError):
    """The query is not in the part of KQL this reader knows."""


@dataclass(frozen=True)
class _Column:
    """What a column is known to hold: `arrival` (a line's arrival, or the latest of several), `fresh` (1 when it
    arrived within `secs`), `cum` (the running count of a fresh column, per key), `next_cum` and `next_key` (that
    count and that key, `step` rows later). `on`: the columns it was read from — one rewritten, it is forgotten."""
    kind: str
    secs: float = 0.0
    on: tuple = ()
    step: str = ""
    epoch: int = 0


@dataclass(frozen=True)
class _Rows:
    """A tabular expression, read left to right. `selected`: the arrival window its rows passed. `raw`: still the
    table's own lines, on which `ingestion_time()` can be read. `epoch`: the rows and their order, one number per
    step that changes them; `order`: the first column they are sorted by. `held`: the columns of `_DATED` they still
    have, as far as it is read — a table's own hour, an operation's pair; one not seen is taken for gone."""
    columns: dict = field(default_factory=dict)
    selected: float | None = None
    raw: bool = False
    epoch: int = 0
    order: str = ""
    held: frozenset = frozenset()

    def step(self, **changes) -> "_Rows":
        return replace(self, **{"raw": False, "epoch": self.epoch + 1, "order": "", **changes})


def _tokens(query: str) -> list[str]:
    """The query's tokens, comments left out, each text one opaque token. Raises on what it cannot cut."""
    out, at = [], 0
    while at < len(query):
        m = _TOKEN.match(query, at)
        if m is None:
            raise _Unread(query[at:at + 1])
        if m.lastgroup == "text":
            out.append('""')
        elif m.lastgroup != "skip":
            out.append(m.group())
        at = m.end()
    waiting: list[str] = []
    for t in out:
        if t in _OPEN:
            waiting.append(_OPEN[t])
        elif t in _CLOSE and (not waiting or waiting.pop() != t):
            raise _Unread(t)
    if waiting:
        raise _Unread(waiting[-1])
    return out


def _split(tokens: list[str], sep: str) -> list[list[str]]:
    """The parts between the separators outside any bracket."""
    parts, depth = [[]], 0
    for t in tokens:
        depth += (t in _OPEN) - (t in _CLOSE)
        if t == sep and not depth:
            parts.append([])
        else:
            parts[-1].append(t)
    return parts


def _is_name(token: str) -> bool:
    return token[:1].isalpha() or token[:1] == "_"


def _call(tokens: list[str], *names: str) -> list[list[str]] | None:
    """The arguments of `name(…)` when the tokens are that call and nothing more."""
    if len(tokens) < 3 or tokens[0] not in names or tokens[1] != "(" or tokens[-1] != ")":
        return None
    inner, depth = tokens[2:-1], 0
    for t in inner:
        depth += (t in _OPEN) - (t in _CLOSE)
        if depth < 0:
            return None
    return _split(inner, ",") if inner else []


def _ago(tokens: list[str]) -> float | None:
    args = _call(tokens, "ago")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([A-Za-z]+)", args[0][0]) if args and len(args) == 1 and len(args[0]) == 1 else None
    secs = float(m.group(1)) * _UNITS.get(m.group(2).lower(), 0) if m else 0
    return secs or None


def _is_arrival(tokens: list[str], rows: _Rows) -> bool:
    if len(tokens) == 1:
        col = rows.columns.get(tokens[0])
        return col is not None and col.kind == "arrival"
    if tokens == ["ingestion_time", "(", ")"]:
        return rows.raw
    args = _call(tokens, "iff", "iif")
    if args is None or len(args) != 3 or not _is_arrival(args[2], rows) or len(args[2]) != 1:
        return False
    # The later of a line's arrival and the one's before it: its own when there is no line before.
    return args[1] == ["max_of", "(", *args[2], ",", "prev", "(", *args[2], ")", ")"]


def _after(tokens: list[str], rows: _Rows) -> float | None:
    """`<arrival> > ago(t)`: t, in seconds."""
    for i, t in enumerate(tokens):
        if t in (">", ">="):
            return _ago(tokens[i + 1:]) if _is_arrival(tokens[:i], rows) else None
    return None


def _column(tokens: list[str], rows: _Rows) -> _Column | None:
    """What an assigned expression holds, among the forms known here."""
    if _is_arrival(tokens, rows):
        return _Column("arrival")
    if len(tokens) == 1:
        col = rows.columns.get(tokens[0])
        return col if col is not None and col.kind == "fresh" else None
    if args := _call(tokens, "toint"):
        secs = _after(args[0], rows) if len(args) == 1 else None
        return _Column("fresh", secs) if secs else None
    if (args := _call(tokens, "row_cumsum")) and len(args) == 2 and len(args[0]) == 1:
        fresh, key = rows.columns.get(args[0][0]), args[1][0] if args[1] else ""
        if fresh is not None and fresh.kind == "fresh" and _is_name(key) and rows.order == key \
                and args[1] == [key, "!=", "prev", "(", key, ")"]:
            return _Column("cum", fresh.secs, (args[0][0], key), epoch=rows.epoch)
        return None
    if (args := _call(tokens, "next")) and len(args) == 2 and len(args[0]) == len(args[1]) == 1 \
            and args[1][0].isdigit() and int(args[1][0]) > 0 and _is_name(args[0][0]):
        name, step = args[0][0], args[1][0]
        cum = rows.columns.get(name)
        if cum is not None and cum.kind == "cum":
            same = cum.epoch == rows.epoch
            return _Column("next_cum", cum.secs, (name, *cum.on), step, rows.epoch) if same else None
        return _Column("next_key", 0.0, (name,), step, rows.epoch)
    return None


def _assigned(part: list[str]) -> str:
    return part[0] if len(part) > 2 and part[1] == "=" and _is_name(part[0]) else ""


def _extend(tokens: list[str], rows: _Rows) -> _Rows:
    parts = _split(tokens, ",")
    names = {_assigned(p) for p in parts}
    if any(not _assigned(p) and "=" in p for p in parts):       # `['X'] = …`, `(A, B) = …`: which column, not read
        return replace(rows, columns={})
    # One read from a column this very step rewrites: the old value or the new, not decided here.
    new = {_assigned(p): None if names & set(p[2:]) else _column(p[2:], rows) for p in parts if _assigned(p)}
    kept = {n: c for n, c in rows.columns.items() if n not in new and not set(c.on) & set(new)}
    return replace(rows, columns={**kept, **{n: c for n, c in new.items() if c}}, held=rows.held | names & _DATED)


def _project(tokens: list[str], rows: _Rows) -> _Rows:
    out: dict[str, _Column] = {}
    bare: set[str] = set()
    parts = _split(tokens, ",")
    for part in parts:
        name = _assigned(part) or (part[0] if len(part) == 1 else "")
        col = _column(part[2:] if _assigned(part) else part, rows) if name else None
        if len(part) == 1:
            bare.add(name)
            col = rows.columns.get(name)
        if col:
            out[name] = col
    return replace(rows, raw=False, order=rows.order if rows.order in bare else "",
                   columns={n: c for n, c in out.items() if set(c.on) <= bare},
                   held=_DATED & ({_assigned(p) for p in parts} | rows.held & bare))


def _fresh_within(tokens: list[str], rows: _Rows, all_of: list[list[str]]) -> float | None:
    """`LastCum - (Cum - Fresh) > 0`: a fresh line among those of the window, its last one's key this one's."""
    if len(tokens) != 9 or [tokens[1], tokens[2], tokens[4], *tokens[6:]] != ["-", "(", "-", ")", ">", "0"]:
        return None
    last, cum, fresh = (rows.columns.get(tokens[i]) for i in (0, 3, 5))
    if last is None or cum is None or fresh is None or last.kind != "next_cum" or cum.kind != "cum" \
            or last.on != (tokens[3], tokens[5], cum.on[1]) or cum.on[0] != tokens[5] or last.epoch != cum.epoch:
        return None
    for other in all_of:
        key = rows.columns.get(other[0]) if len(other) == 3 and other[1] == "==" else None
        if key is not None and key == _Column("next_key", 0.0, (cum.on[1],), last.step, last.epoch) \
                and other[2] == cum.on[1]:
            return last.secs
    return None


def _conjuncts(tokens: list[str]) -> list[list[str]]:
    """The conditions that must all hold; none when an `or` binds them."""
    if len(_split(tokens, "or")) > 1:
        return []
    parts = _split(tokens, "and")
    if len(parts) > 1:
        return [c for p in parts for c in _conjuncts(p)]
    inner = _call(["(", *tokens], "(") if tokens[:1] == ["("] else None        # the whole of it in brackets
    return _conjuncts(inner[0]) if inner and len(inner) == 1 else [tokens]


def _where(tokens: list[str], rows: _Rows) -> _Rows:
    parts = _conjuncts(tokens)
    found = [s for p in parts for s in (_after(p, rows), _fresh_within(p, rows, parts)) if s]
    selected = min([*found, *([rows.selected] if rows.selected else [])], default=None)
    return replace(rows, selected=selected, epoch=rows.epoch + 1)


def _summarize(tokens: list[str], rows: _Rows) -> _Rows:
    """A group's latest arrival is kept (`X = max(<arrival>)`); its earliest would drop a group a line joined late."""
    out, clauses = {}, _split(tokens, "by")
    for part in _split(clauses[0], ","):
        args = _call(part[2:], "max") if _assigned(part) else None
        if args and len(args) == 1 and _is_arrival(args[0], rows):
            out[part[0]] = _Column("arrival")
    held = {n for clause in clauses for part in _split(clause, ",") for n in _named(part, rows)}
    return rows.step(columns=out, held=_DATED & held)


def _named(part: list[str], rows: _Rows) -> set[str]:
    """The columns of `_DATED` one part of a `summarize` leaves in the answer; one it renames on its own is left out."""
    if _assigned(part):
        return {part[0]}
    args = [part] if len(part) == 1 else _call(part, "bin", "floor", "arg_max", "arg_min") or []
    of = {a[0] for a in args if len(a) == 1}
    return set(rows.held) if "*" in of else rows.held & of


def _keep_rows(head: str, tokens: list[str], rows: _Rows) -> _Rows:
    parts = _split(tokens, ",")
    listed = {n for n in rows.held if any(fnmatchcase(n, "".join(p)) for p in parts)}
    held = {"distinct": listed, "project-keep": listed, "project-away": rows.held - listed,
            "project-rename": (rows.held - {p[2] for p in parts if _assigned(p)}) | {_assigned(p) for p in parts} & _DATED}
    return rows.step(columns={}, held=frozenset(held.get(head, rows.held)))


def _join(tokens: list[str], rows: _Rows) -> _Rows:
    kinds = [tokens[i + 2] for i in range(len(tokens) - 2) if tokens[i:i + 2] == ["kind", "="]]
    kept = len(kinds) < 2 and (kinds or [""])[0] in _LEFT_KINDS
    return rows.step() if kept else _Rows()


def _operator(tokens: list[str], rows: _Rows) -> _Rows:
    head, rest = (tokens[0] if tokens else ""), tokens[1:]
    while len(rest) > 1 and rest[0] == "-" and head in ("project", "mv", "parse"):
        head, rest = f"{head}-{rest[1]}", rest[2:]
    if head in ("where", "filter"):
        return _where(rest, rows)
    if head == "extend":
        return _extend(rest, rows)
    if head == "project":
        return _project(rest, rows)
    if head == "summarize":
        return _summarize(rest, rows)
    if head in ("join", "lookup"):
        return _join(rest, rows)
    if head in ("order", "sort"):
        by = rest[1:] if rest[:1] == ["by"] else []
        first = _split(by, ",")[0]
        named = len(first) in (1, 2) and _is_name(first[0]) and first[1:] in ([], ["asc"], ["desc"])
        return rows.step(order=first[0] if named else "")
    if head in ("top", "take", "limit"):
        return rows.step()
    return _keep_rows(head, rest, rows) if head in _KEEP_ROWS else _Rows()


def _pipeline(tokens: list[str], named: dict[str, _Rows]) -> _Rows:
    source, *operators = _split(tokens, "|")
    if len(source) != 1 or not _is_name(source[0]):
        rows = _Rows()                             # a union, a function, a bracket: its lines are not read here
    elif source[0] in named:
        rows = replace(named[source[0]], raw=False)
    else:
        rows = _Rows(raw=True, held=frozenset({"TimeGenerated"}) | (_EVENT[2] if source[0] == "AzureActivity" else set()))
    for op in operators:
        rows = _operator(op, rows)
    return rows


def selection_s(query: str) -> float | None:
    """The arrival window (seconds) the query's answer passed, or None when no known form says it does."""
    answer = _answer(query)
    return answer.selected if answer else None


def _aggregated(query: str) -> bool:
    """The query's rows are measures, not events: none of what makes an event is left in them."""
    answer = _answer(query)
    return answer is not None and not any(columns <= answer.held for columns in _EVENT)


def _answer(query: str) -> _Rows | None:
    """What the query answers, or None when it is not read. Never raises: it reads every rule at load, and a query too
    deep or a number too long to read is a refusal — not no rule at all."""
    try:
        statements = [s for s in _split(_tokens(query or ""), ";") if s]
        named: dict[str, _Rows] = {}
        for s in statements[:-1]:
            if s[0] != "let" or len(s) < 4 or not _is_name(s[1]) or s[2] != "=" or s[1] in _FUNCTIONS:
                return None
            named[s[1]] = _pipeline(s[3:], named)
        if not statements or statements[-1][0] == "let":
            return None
        return _pipeline(statements[-1], named)
    except (ValueError, RecursionError):       # `_Unread` is a ValueError
        return None


# ── `late_s`, read at load ──────────────────────────────────────────────────────

def _refused(value, query: str, lookback_s: float) -> str:
    """Why `late_s` does not hold on this query; '' when it does."""
    if isinstance(value, bool) or not isinstance(value, int):
        return "not a whole number of seconds"
    if not 0 < value <= LATE_MAX_S:
        return f"not between 1 and {LATE_MAX_S} s"         # its digits left out: they may be too many to write
    if value >= lookback_s:
        return f"{value} s is not under the query's longest ago() ({lookback_s:.0f} s)"
    selected = selection_s(query)
    if selected is None:
        return "the query does not filter on arrival in a form Glorfindel recognizes"
    if selected > lookback_s - value:
        return (f"the query selects on {selected:.0f} s of arrivals, more than its longest ago() less `late_s` "
                f"({lookback_s - value:.0f} s)")
    return ""


def late_of(item: dict, notes: list[str], lookback_of, probation_query: str = "") -> int:
    """The rule's `late_s`, or 0: never declared, or ignored — and said. A `probation_query` shares the rule's
    memory of what was sent: it must hold there too, over the same window."""
    if "late_s" not in item:
        return 0
    value, query = item["late_s"], str(item.get("query") or "")
    why = _refused(value, query, lookback_of(query))
    if not why and probation_query:
        why = _refused(value, probation_query, lookback_of(probation_query))
        if not why and lookback_of(probation_query) != lookback_of(query):
            why = "its longest ago() is not the query's"
        why = why and f"in `probation_query`, {why}"
    if not why:
        return value
    notes.append(f"Rule “{item.get('name')}”: `late_s` ignored — {why}. The rule keeps its whole window, "
                 "as without `late_s`")
    return 0


def window_notes(rules, lookback_of) -> list[str]:
    """The rules that select on arrival over a window their other two do not match: no longer than the interval, a line
    is missed between two passes — the wait starts once a pass is over, so they are further apart than it; shorter than
    what an aggregated row stays known for, a second burst is hidden. An event has no burst: it is known by itself."""
    notes = []
    for r in (r for r in rules if r.enabled):
        for query, where in ((r.query, ""), (r.probation_query, "in `probation_query`, ")):
            selected, longest = selection_s(query), lookback_of(query)
            if selected is None:
                continue
            said = f"Rule “{r.name}”: {where}the query selects on {_minutes(selected)} of arrivals"
            if selected <= r.interval_s:
                notes.append(f"{said}, no more than its interval ({_minutes(r.interval_s)}) — a line that arrives between "
                             "two passes may never be judged")
            if selected < longest - r.late_s and _aggregated(query):
                fits = longest - selected
                notes.append(f"{said}, but an aggregated row stays known for over {_minutes(longest - r.late_s)} — "
                             "a second burst in that time makes no card "
                             + (f"(`late_s: {fits:.0f}` matches the query)" if fits <= LATE_MAX_S else
                                f"(its longest ago() is over the {LATE_MAX_S} s `late_s` can cover)"))
    return notes


def time_only(rules, lookback_of, plane_of_rule) -> list[str]:
    """The rules of the data plane judged on `TimeGenerated` alone, one line per window: what they never see."""
    by_window: dict[float, list[str]] = {}
    for r in rules:
        if r.enabled and not r.late_s and plane_of_rule(r) == "data" and selection_s(r.query) is None:
            by_window.setdefault(lookback_of(r.query), []).append(r.name)
    return [f"Judged on TimeGenerated only (no recognized filter on arrival) — a row that arrives more than {_minutes(s)} after its time "
            f"is never judged: {', '.join(sorted(names))}" for s, names in sorted(by_window.items())]


def _minutes(secs: float) -> str:
    return f"{secs / 60:g} min" if secs >= 60 else f"{secs:g} s"


# ── The rows, at each pass ──────────────────────────────────────────────────────

def split(rows: list[dict]) -> tuple[list[dict], dict[int, dict]]:
    """(the rows without their `Ing*` columns, id(row) → those columns). A row that has none is the same object."""
    out, times = [], {}
    for row in rows:
        mine = {k: row[k] for k in COLUMNS if k in row}
        if mine:
            row = {k: v for k, v in row.items() if k not in mine}
            times[id(row)] = mine
        out.append(row)
    return out, times


def strip(row: dict) -> dict:
    return split([row])[0][0]


def kept_s(identity: str, window_s: float, late_s: int) -> float:
    """How long a detection sent stays known: an aggregated row, the selection window and its margin — a second
    burst is a second card; an event, as long as the query can read it again."""
    return window_s - late_s if identity.startswith("row:") else window_s


def of_parts(parts: list[dict], times: dict[int, dict], instant) -> dict:
    """The hours of the lines a card stands for: one row's, or a summary's over the rows it sums up."""
    held = [times[id(r)] for r in parts if id(r) in times]
    if len(held) < 2:
        return dict(held[0]) if held else {}
    out: dict = {}
    for name, pick in (("IngFirstAt", min), ("IngLastAt", max)):
        at: list[datetime] = [t for t in (instant(h.get(name)) for h in held) if t is not None]
        if at:
            out[name] = pick(at)
    delays = [h["IngMaxDelayS"] for h in held if type(h.get("IngMaxDelayS")) in (int, float)]
    return {**out, **({"IngMaxDelayS": max(delays)} if delays else {})}
