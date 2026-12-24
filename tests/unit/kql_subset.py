"""A KQL subset, evaluated in Python over rows in memory — the shipped Syslog rules run
as written, on lines the test writes (SEC2). No Log Analytics, no Azure.

Only what the Syslog and AzureActivity rules use: a table, then `where`, `extend`, `summarize`
(`arg_max(col, *)`, alone or among named aggregations in any order — AL2, AL1d —, `name = count()`,
`countif(p)`, `min(col)`, `max(col)`, `take_any(col)`, `take_anyif(col, p)` — AL2, AL1d —,
`make_set_if(col, p, n)` — AUD1 —, `dcountif(col, p)` — AL1d, exact here, an estimate in Log
Analytics, exact at the few values a rule counts —, several of them), `project`, `order by`, `limit`; predicates
`==`, `!=`, `=~`, `<`, `<=`, `>`, `>=`, `has`, `!has`, `in (…)`, `!in (…)`, `in~ (…)`, `!in~ (…)`
(case-insensitive on strings — AL2, AL1d), `matches regex`, `startswith`, `endswith` (both
case-insensitive, as in KQL — WL1), `contains`, `!contains` (case-insensitive — CAN2), `and`, `or`, `not(…)`; functions `ago()`, `extract()`,
`iif()` (or `iff()`), `isempty()`, `isnotempty()`, `isnotnull()`, `strcat()`, `toint()`,
`tolong()`, `tostring()`, `parse_json()`; a member (`.appid`) or an index (`["…"]`) on a column or on what a
function returns — the Activity Log's `Claims`, AL2, AL1d. For the Entra sign-in rule (CAN3):
`let name = <tabular>;` statements, a let's name as a source, `distinct`, `join kind=inner` and
`kind=leftanti` on a let's name (`on col, …`; a right column the left already has is suffixed
`1`, as in KQL), `between (a .. b)` (both ends included), `project Name = expr`, the
aggregations `dcount(f)` and `make_set(f[, n])`, the functions `bin(t, span)` (a datetime
floored to the span, from the epoch) and `strcat_array(a, sep)`. For a rule that selects on arrival (ING2): `ingestion_time()`, read on a
table's own row (its `ARRIVED` key, never a column of the answer). For the exfiltration rule (SLF1, SEC-I): `split(s, sep)` and an index
(`[0]`, `[2]`) on the array it returns (null past its end), `bag_pack(k, v, …)`, the aggregations
`sum(f)` and `make_list(f[, n])`, and a `summarize` over what a `summarize` returned. For the bench's
auditd copy (WL2): `array_length(a)`, and an index (`[0]`) on a `make_set_if` column. For WRT1's reader:
a datetime literal, `datetime(<ISO, UTC>)`. For the enquiry's reads (ORD1): `a - b`, `abs()`, an `order by` on
several columns. Anything
else raises NotImplementedError: a rule this reader cannot follow fails its test, never
passes it by accident. `has` is KQL's term match (case-insensitive, at term boundaries);
regexes are read by Python's `re` in ASCII mode (`\\d` is 0–9 only, as in RE2: AUD1's review —
`²` is a digit to Python's default `re`, not to Log Analytics). `$` also matches before a final
line break in Python, never in RE2: an exclusion anchored by `$` reads here as wider than in Log
Analytics, never narrower (WL1).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

# When a test's row reached Log Analytics (ING2): a datetime, hidden as `ingestion_time()`'s own value is.
ARRIVED = "$arrived"
_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>//[^\n]*)
  | (?P<vstr>@"[^"]*"|@'[^']*')
  | (?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<dt>datetime\([0-9T:.Z+-]+\))
  | (?P<span>\d+(?:\.\d+)?(?:d|h|m|s|ms|min|days?|hours?|minutes?|seconds?)\b)
  | (?P<num>\d+(?:\.\d+)?)
  | (?P<op>==|!=|>=|<=|=~|!has\b|!contains\b|!in~|!in\b|in~|\.\.|[|(),=<>*.\[\];-])
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
""", re.VERBOSE)

_UNITS = {"d": 86400, "day": 86400, "days": 86400, "h": 3600, "hour": 3600, "hours": 3600,
          "m": 60, "min": 60, "minute": 60, "minutes": 60, "s": 1, "second": 1, "seconds": 1,
          "ms": 0.001}


def _tokens(query: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    while pos < len(query):
        m = _TOKEN.match(query, pos)
        if not m:
            raise NotImplementedError(f"KQL subset: cannot read {query[pos:pos + 30]!r}")
        pos = m.end()
        kind = m.lastgroup
        if kind in ("ws", "comment"):
            continue
        text = m.group()
        if kind == "vstr":
            out.append(("str", text[2:-1]))
        elif kind == "str":
            out.append(("str", bytes(text[1:-1], "utf-8").decode("unicode_escape")))
        else:
            out.append((kind, text))
    return out


def _stages(tokens):
    stages, cur, depth = [], [], 0
    for tok in tokens:
        if tok == ("op", "("):
            depth += 1
        elif tok == ("op", ")"):
            depth -= 1
        if tok == ("op", "|") and depth == 0:
            stages.append(cur)
            cur = []
        else:
            cur.append(tok)
    stages.append(cur)
    return stages


def _has(hay, needle) -> bool:
    # A term boundary where the needle starts or ends with a term's character only: the
    # needle `new user: name=` ends on a separator, and the account's name follows it
    # (SEC4c, the T1136 rule — live on the bench, so Log Analytics reads it so).
    needle = str(needle)
    head = r"(?<![A-Za-z0-9])" if needle[:1].isalnum() else ""
    tail = r"(?![A-Za-z0-9])" if needle[-1:].isalnum() else ""
    return re.search(head + re.escape(needle) + tail, str(hay or ""), re.IGNORECASE) is not None


def _or(a, b):
    return lambda r: bool(a(r)) or bool(b(r))


def _and(a, b):
    return lambda r: bool(a(r)) and bool(b(r))


class _Parser:
    def __init__(self, tokens, now):
        self.t, self.i, self.now = tokens, 0, now

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else ("eof", "")

    def take(self, kind=None, text=None):
        tok = self.peek()
        if (kind and tok[0] != kind) or (text and tok[1] != text):
            raise NotImplementedError(f"KQL subset: expected {text or kind}, got {tok}")
        self.i += 1
        return tok

    def at(self, text):
        return self.peek()[1] == text and self.peek()[0] in ("op", "ident")

    def done(self):
        return self.i >= len(self.t)

    # expr := and ("or" and)*
    def expr(self):
        left = self.conj()
        while self.at("or"):
            self.take()
            a, b = left, self.conj()
            left = _or(a, b)
        return left

    def conj(self):
        left = self.cmp()
        while self.at("and"):
            self.take()
            a, b = left, self.cmp()
            left = _and(a, b)
        return left

    def terme(self):
        """A difference, `a - b` (ORD1: a row's hour minus the signal's): null when a side is."""
        left = self.primary()
        while self.at("-"):
            self.take()
            a, b = left, self.primary()
            left = (lambda a, b: lambda r: None if a(r) is None or b(r) is None else a(r) - b(r))(a, b)
        return left

    def cmp(self):
        left = self.terme()
        tok = self.peek()
        op = tok[1]
        if op in ("==", "!=", "=~", ">=", "<=", ">", "<") and tok[0] == "op":
            self.take()
            right = self.primary()
            ops = {"==": lambda a, b: a == b, "!=": lambda a, b: a != b,
                   # KQL's case-insensitive equality, on strings (COR2: a resource id).
                   "=~": lambda a, b: isinstance(a, str) and isinstance(b, str) and a.lower() == b.lower(),
                   ">=": lambda a, b: a is not None and a >= b, "<=": lambda a, b: a is not None and a <= b,
                   ">": lambda a, b: a is not None and a > b, "<": lambda a, b: a is not None and a < b}
            f = ops[op]
            return lambda r: f(left(r), right(r))
        if op in ("has", "!has"):
            self.take()
            right = self.primary()
            neg = op == "!has"
            return lambda r: _has(left(r), right(r)) != neg
        if op == "startswith" and tok[0] == "ident":
            self.take()
            right = self.primary()
            return lambda r: str(left(r) or "").lower().startswith(str(right(r)).lower())
        if op == "endswith" and tok[0] == "ident":
            self.take()
            right = self.primary()
            return lambda r: str(left(r) or "").lower().endswith(str(right(r)).lower())
        if op in ("contains", "!contains") and tok[0] in ("ident", "op"):
            # KQL's substring match, case-insensitive (CAN2: no user's name as the caller).
            self.take()
            right = self.primary()
            neg = op == "!contains"
            return lambda r: (str(right(r)).lower() in str(left(r) or "").lower()) != neg
        if (op == "in" and tok[0] == "ident") or (op in ("!in", "in~", "!in~") and tok[0] == "op"):
            self.take()
            self.take("op", "(")
            items = [self.primary()]
            while self.at(","):
                self.take()
                items.append(self.primary())
            self.take("op", ")")
            neg, fold = op.startswith("!"), op.endswith("~")

            def norm(v):            # in~: KQL's case-insensitive membership, on strings (AL2, AL1d)
                return v.lower() if fold and isinstance(v, str) else v

            return lambda r: (norm(left(r)) in [norm(f(r)) for f in items]) != neg
        if op == "matches" and tok[0] == "ident":
            self.take()
            self.take("ident", "regex")
            pattern = re.compile(self.take("str")[1], re.ASCII)
            return lambda r: pattern.search(str(left(r) or "")) is not None
        if op == "between" and tok[0] == "ident":
            # KQL's range, both ends included (CAN3: the sign-in rule's baseline).
            self.take()
            self.take("op", "(")
            low = self.expr()
            self.take("op", "..")
            high = self.expr()
            self.take("op", ")")
            return lambda r: left(r) is not None and low(r) <= left(r) <= high(r)
        return left

    def primary(self):
        kind, text = self.peek()
        if kind == "str":
            self.take()
            return lambda r, v=text: v
        if kind == "num":
            self.take()
            v = float(text) if "." in text else int(text)
            return lambda r, v=v: v
        if kind == "dt":
            # A datetime literal the code writes (WRT1: `datetime(2026-11-10T02:34:10Z)`), UTC.
            self.take()
            v = datetime.fromisoformat(text[len("datetime("):-1].replace("Z", "+00:00"))
            v = v if v.tzinfo else v.replace(tzinfo=timezone.utc)
            return lambda r, v=v: v
        if (kind, text) == ("op", "("):
            self.take()
            inner = self.expr()
            self.take("op", ")")
            return inner
        if kind == "ident":
            self.take()
            if self.at("("):
                return self.postfix(self.call(text))
            return self.postfix(lambda r, c=text: r.get(c))
        raise NotImplementedError(f"KQL subset: unexpected {text!r}")

    def postfix(self, f):
        """A dynamic value's member, `.name` or `["name"]` (AL1d: `parse_json(Claims).appid`):
        null when the value is not an object or has no such member, as in KQL."""
        while self.peek() in (("op", "."), ("op", "[")):
            if self.take()[1] == ".":
                key = self.take("ident")[1]
            elif self.peek()[0] == "num":
                # An index on an array (SLF1: `split(ObjectKey, "/")[2]`; SEC-I:
                # `split(CallerIpAddress, ":")[0]`): null past its end, as in KQL.
                i = int(self.take("num")[1])
                self.take("op", "]")
                f = (lambda inner, i: lambda r: (inner(r)[i] if isinstance(inner(r), list)
                                                 and -len(inner(r)) <= i < len(inner(r)) else None))(f, i)
                continue
            else:
                key = self.take("str")[1]
                self.take("op", "]")
            f = (lambda inner, k: lambda r: (inner(r).get(k) if isinstance(inner(r), dict) else None))(f, key)
        return f

    def args(self):
        self.take("op", "(")
        out = []
        while not self.at(")"):
            if self.peek()[0] == "span":
                n, unit = re.match(r"(\d+(?:\.\d+)?)(\w+)", self.take()[1]).groups()
                out.append(("span", float(n) * _UNITS[unit]))
            else:
                out.append(("expr", self.expr()))
            if self.at(","):
                self.take()
        self.take("op", ")")
        return out

    def call(self, name):
        args = self.args()
        if name == "ago":
            (_, seconds), = args
            t = self.now - timedelta(seconds=seconds)
            return lambda r: t
        if name == "not":
            (_, f), = args
            return lambda r: not f(r)
        if name == "isnotempty":
            (_, f), = args
            return lambda r: f(r) not in (None, "")
        if name == "isempty":
            (_, f), = args
            return lambda r: f(r) in (None, "")
        if name in ("iif", "iff"):
            # KQL's conditional (AL2, AL1d: the row names the caller that decided it).
            (_, cond), (_, then), (_, other) = args
            return lambda r: then(r) if cond(r) else other(r)
        if name == "abs":                     # a number or a timespan (ORD1)
            (_, f), = args
            return lambda r: None if f(r) is None else abs(f(r))
        if name == "isnotnull":
            (_, f), = args
            return lambda r: f(r) is not None
        if name == "extract":
            (_, pat), (_, grp), (_, src) = args

            def extract(r):
                m = re.search(pat(r), str(src(r) or ""), re.ASCII)
                return (m.group(grp(r)) or "") if m else ""
            return extract
        if name in ("toint", "tolong"):
            (_, f), = args

            def toint(r):
                try:
                    return int(f(r))
                except (TypeError, ValueError):
                    return None
            return toint
        if name == "strcat":
            # KQL's strcat: its arguments as strings, a null as "" (AL1d: an operation's caller,
            # its three ids as one value).
            fs = [f for _, f in args]
            return lambda r: "".join("" if f(r) is None else str(f(r)) for f in fs)
        if name == "bin":
            # KQL's bin on a datetime: floored to the span, counted from the epoch (CAN3: a day).
            (_, f), (_, seconds) = args
            epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)

            def floor(r):
                t = f(r)
                if t is None:
                    return None
                return epoch + timedelta(seconds=((t - epoch).total_seconds() // seconds) * seconds)
            return floor
        if name == "array_length":
            # KQL's array_length (WL2): an array's length, null for anything else.
            (_, f), = args
            return lambda r: len(f(r)) if isinstance(f(r), list) else None
        if name == "strcat_array":
            (_, f), (_, sep) = args
            return lambda r: str(sep(r)).join("" if v is None else str(v) for v in (f(r) or []))
        if name == "split":
            # KQL's split (SLF1): the string cut at each delimiter, an array — a null as "".
            (_, f), (_, sep) = args
            return lambda r: str("" if f(r) is None else f(r)).split(str(sep(r)))
        if name == "bag_pack":
            # KQL's bag_pack (SLF1): a property bag of its key, value pairs.
            fs = [f for _, f in args]
            if len(fs) % 2:
                raise NotImplementedError("KQL subset: bag_pack() with an odd number of arguments")
            return lambda r: {str(fs[i](r)): fs[i + 1](r) for i in range(0, len(fs), 2)}
        if name == "tostring":
            (_, f), = args
            return lambda r: "" if f(r) is None else str(f(r))
        if name == "parse_json":
            (_, f), = args

            def parse_json(r):
                v = f(r)
                if not isinstance(v, str):
                    return v
                try:
                    return json.loads(v)
                except ValueError:
                    return v        # KQL: a string that is not JSON stays that string
            return parse_json
        if name == "ingestion_time" and not args:
            def arrived(r):                   # a row a `project` or a `summarize` made has none
                if ARRIVED not in r:
                    raise NotImplementedError("KQL subset: ingestion_time() on a row without its arrival")
                return r[ARRIVED]
            return arrived
        raise NotImplementedError(f"KQL subset: function {name}()")


def run(query: str, rows: list[dict], now: datetime | None = None) -> list[dict]:
    """The rows `query` returns over `rows` (dicts; TimeGenerated a datetime)."""
    now = now or datetime.now(timezone.utc)
    statements, cur, depth = [], [], 0
    for tok in _tokens(query):
        depth += (tok == ("op", "(")) - (tok == ("op", ")"))
        if tok == ("op", ";") and depth == 0:
            statements.append(cur)
            cur = []
        else:
            cur.append(tok)
    lets: dict[str, list[dict]] = {}
    for st in statements:
        # `let name = <tabular>;` (CAN3): a table the later statements read by its name.
        if len(st) < 3 or st[0] != ("ident", "let") or st[1][0] != "ident" or st[2] != ("op", "="):
            raise NotImplementedError(f"KQL subset: a statement other than `let name = …`: {st[:3]}")
        lets[st[1][1]] = _pipeline(st[3:], rows, now, lets)
    return [{k: v for k, v in r.items() if k != ARRIVED} for r in _pipeline(cur, rows, now, lets)]


def _pipeline(tokens, rows: list[dict], now: datetime, lets: dict[str, list[dict]]) -> list[dict]:
    stages = _stages(tokens)
    table = stages[0]
    if len(table) != 1 or table[0][0] != "ident":
        raise NotImplementedError(f"KQL subset: a table first, not {table}")
    if table[0][1] in lets:
        out = [dict(r) for r in lets[table[0][1]]]
    else:
        out = [dict(r) for r in rows if r.get("Type", table[0][1]) == table[0][1]]
    for stage in stages[1:]:
        p = _Parser(stage, now)
        verb = p.take("ident")[1]
        if verb == "where":
            pred = p.expr()
            out = [r for r in out if pred(r)]
        elif verb == "extend":
            while True:
                col = p.take("ident")[1]
                p.take("op", "=")
                f = p.expr()
                out = [{**r, col: f(r)} for r in out]
                if not p.at(","):
                    break
                p.take()
        elif verb == "project":
            # A column as it is, or `Name = expr` (CAN3: the sign-in rule names its columns).
            cols = []
            while True:
                col = p.take("ident")[1]
                if p.peek() == ("op", "="):
                    p.take()
                    cols.append((col, p.expr()))
                else:
                    cols.append((col, (lambda c: lambda r: r.get(c))(col)))
                if not p.at(","):
                    break
                p.take()
            out = [{c: f(r) for c, f in cols} for r in out]
        elif verb == "distinct":
            cols = [p.take("ident")[1]]
            while p.at(","):
                p.take()
                cols.append(p.take("ident")[1])
            seen = dict.fromkeys(tuple(r.get(c) for c in cols) for r in out)
            out = [dict(zip(cols, k)) for k in seen]
        elif verb == "join":
            out = _join(p, out, lets)
        elif verb in ("limit", "take"):
            out = out[:int(p.take("num")[1])]
        elif verb == "summarize":
            out = _summarize(p, out)
        elif verb == "order":
            p.take("ident", "by")
            keys = []                       # `order by a asc, b desc` (ORD1): the first column decides first
            while True:
                col, desc = p.take("ident")[1], True                     # KQL's default
                if p.at("asc") or p.at("desc"):
                    desc = p.take()[1] == "desc"
                keys.append((col, desc))
                if not p.at(","):
                    break
                p.take()
            for col, desc in reversed(keys):
                out = sorted(out, key=lambda r: (r.get(col) is not None, r.get(col)), reverse=desc)
        else:
            raise NotImplementedError(f"KQL subset: operator {verb}")
        if not p.done():
            raise NotImplementedError(f"KQL subset: left unread in `{verb}`: {p.t[p.i:]}")
    return out


def _join(p: _Parser, left: list[dict], lets: dict[str, list[dict]]) -> list[dict]:
    """`join kind=inner|leftanti <a let's name> on col, …` (CAN3): equality on the named columns.
    inner: each matching pair, the right's columns added — one the left already has suffixed
    `1`, as in KQL; leftanti: the left's rows that match none."""
    p.take("ident", "kind")
    p.take("op", "=")
    kind = p.take("ident")[1]
    if kind not in ("inner", "leftanti"):
        raise NotImplementedError(f"KQL subset: join kind={kind}")
    name = p.take("ident")[1]
    if name not in lets:
        raise NotImplementedError(f"KQL subset: join on {name!r}, not a let's name")
    p.take("ident", "on")
    keys = [p.take("ident")[1]]
    while p.at(","):
        p.take()
        keys.append(p.take("ident")[1])
    index: dict[tuple, list[dict]] = {}
    for r in lets[name]:
        index.setdefault(tuple(r.get(k) for k in keys), []).append(r)
    out = []
    for row in left:
        matches = index.get(tuple(row.get(k) for k in keys), [])
        if kind == "leftanti":
            if not matches:
                out.append(dict(row))
            continue
        for m in matches:
            merged = dict(row)
            for col, v in m.items():
                merged[col + "1" if col in row else col] = v
            out.append(merged)
    return out


def _summarize(p: _Parser, rows: list[dict]) -> list[dict]:
    # `arg_max(col, *)` (at most once: the row it keeps) and `name = agg(…)`, in any order
    # (AL2, AL1d: `arg_max(TimeGenerated, *), Succeeded = countif(…)`).
    arg_max, aggs = None, []
    while True:
        if p.peek() == ("ident", "arg_max") and p.peek(1) == ("op", "("):
            if arg_max is not None:
                raise NotImplementedError("KQL subset: arg_max() twice")
            p.take()
            p.take("op", "(")
            arg_max = p.take("ident")[1]
            p.take("op", ",")
            p.take("op", "*")
            p.take("op", ")")
        else:
            name = p.take("ident")[1]
            p.take("op", "=")
            fn = p.take("ident")[1]
            if fn not in _AGGREGATES:
                raise NotImplementedError(f"KQL subset: aggregation {fn}()")
            aggs.append((name, fn, [f for _, f in p.args()]))
        if not p.at(","):
            break
        p.take()
    p.take("ident", "by")
    by = [p.take("ident")[1]]
    while p.at(","):
        p.take()
        by.append(p.take("ident")[1])
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault(tuple(r.get(c) for c in by), []).append(r)
    out = []
    for k, members in groups.items():
        best = max(members, key=lambda r: r.get(arg_max)) if arg_max is not None else {}
        out.append({**best, **dict(zip(by, k)),
                    **{name: _AGGREGATES[fn](members, *fs) for name, fn, fs in aggs}})
    return out


def _min(members, f):
    vals = [v for v in (f(r) for r in members) if v is not None]
    return min(vals) if vals else None


def _max(members, f):
    vals = [v for v in (f(r) for r in members) if v is not None]
    return max(vals) if vals else None


def _make_set_if(members, f, pred, n):
    """KQL's make_set_if: the distinct values (nulls left out) of the rows the predicate keeps,
    at most n (AUD1)."""
    out = []
    for r in members:
        v = f(r)
        if pred(r) and v is not None and v not in out and len(out) < n(r):
            out.append(v)
    return out


def _make_set(members, f, n=None):
    """KQL's make_set: the distinct values (nulls left out), at most n (CAN3)."""
    limit = n(members[0]) if n is not None and members else None
    out = []
    for r in members:
        v = f(r)
        if v is not None and v not in out and (limit is None or len(out) < limit):
            out.append(v)
    return out


def _sum(members, f):
    """KQL's sum: nulls left out (SLF1: the bytes of the writes)."""
    return sum(v for v in (f(r) for r in members) if v is not None)


def _make_list(members, f, n=None):
    """KQL's make_list: every value, nulls left out, in the members' order, at most n (SLF1)."""
    limit = n(members[0]) if n is not None and members else None
    out = [v for v in (f(r) for r in members) if v is not None]
    return out if limit is None else out[:limit]


_AGGREGATES = {
    "count": lambda members: len(members),
    "sum": _sum,
    "make_list": _make_list,
    # KQL's dcount (an estimate in Log Analytics, exact at the few values a rule counts): how many
    # distinct values, nulls left out (CAN3: the days a principal was seen).
    "dcount": lambda members, f: len({f(r) for r in members if f(r) is not None}),
    "make_set": _make_set,
    "countif": lambda members, pred: sum(1 for r in members if pred(r)),
    "min": _min,
    "max": _max,
    "take_any": lambda members, f: next((f(r) for r in members if f(r) is not None), None),
    # KQL's dcountif: how many distinct values (nulls left out) on the rows the predicate keeps
    # (AL1d: how many callers an operation's lines name).
    "dcountif": lambda members, f, pred: len({f(r) for r in members if pred(r) and f(r) is not None}),
    "make_set_if": _make_set_if,
    # Log Analytics picks any row the predicate keeps (no order): this reader takes the first.
    # A rule that reads it holds for any choice — its predicate keeps only what may be taken
    # (AL2, AL1d). Nulls left out, as take_any; null when no row is kept.
    "take_anyif": lambda members, f, pred: next(
        (f(r) for r in members if pred(r) and f(r) is not None), None),
}
