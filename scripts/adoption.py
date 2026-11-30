#!/usr/bin/env python3
"""adoption — the role sheets on the project's site, every figure dated and sourced (ADO2, #671).

  python3 scripts/adoption.py check    docs/proofs.json and the pages that show its figures

`docs/proofs.json` is the one source of the figures the site shows. Each figure has its value,
what it says, its date (the day or the month of the measure, or, when the source dates no
measure, the day the source states it), its kind (measured, an estimate, a setting of the code, or
a measure to take again) and its source: a file of the repository, the sentence of that file that
gives the figure (`quote`, or several, `quotes`), and the heading it sits under (`anchor`, a GitHub
heading id) or the run it comes from (`run`). Held here, by `problems`:
- a figure without its date, its kind or its source is refused; so is a date to come;
- a source the repository does not hold, a heading its file does not have, a run it does not name,
  a quote its file (or its section) no longer says, is refused; so is a number of the figure's
  value, of what it says or of its note that no quote gives (in digits, or from two to ten in
  words): an edit that moves the figure in its source fails here, and says which;
- on a page (`docs/adoption/index.html`), a figure is shown in an element `data-proof="<key>"`,
  whose value, text, date and source are the proof's own, and which says nothing outside its
  fields (`data-f`) but separators; any digit elsewhere — in the text, a title, a label, an image's
  text or a meta's content (the description), but a technique's id (`T1486`), the license
  (`Apache 2.0`) and an issue's number in brackets — is a figure that is not in the source, and is
  refused; a proof no page shows is refused too.
On a failure, `check` says where to fix it: docs/proofs.json and the page, in the same pull request.

The page's other rules (its content policy, no script, its links) are in tests/unit/test_adoption.py.
Runs on python3 alone, without a library.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOFS = "docs/proofs.json"
PAGES = ("docs/adoption/index.html",)
REPO_URL = "https://github.com/grootcyber/eregion/blob/main/"

# kind → the label the page shows beside the date ("" for a measure: nothing more to say).
KINDS = {"measured": "", "estimate": "estimate", "setting": "a setting", "to-remeasure": "to be re-measured"}
PROOF_KEYS = {"value", "says", "date", "kind", "source", "note"}
SOURCE_KEYS = {"path", "quote", "quotes", "anchor", "run"}
DATE = re.compile(r"(\d{4})-(\d{2})(?:-(\d{2}))?")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# A source may write a small number in words (« cinq adresses »); not « un » nor « one », articles too.
NUMBER_WORDS = {w: n for n, ws in enumerate(((), (), ("deux", "two"), ("trois", "three"), ("quatre", "four"),
                                             ("cinq", "five"), ("six",), ("sept", "seven"), ("huit", "eight"),
                                             ("neuf", "nine"), ("dix", "ten"))) for w in ws}
# Not a figure: a technique's id, the license, an issue's number in brackets. Anything else with a digit is.
FREE = re.compile(r"\bT\d{4}(?:\.\d{3})?\b|\bApache 2\.0\b|\(#\d+\)")
# What a page tells about the place of each fix (scripts/adoption.py check prints it on a failure).
HINT = ("update docs/proofs.json and the page in the same pull request "
        "(docs/sessions.md, “Les fiches d'adoption”)")
FIELDS = ("value", "says", "date", "source", "kind", "note")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def norm(text: str) -> str:
    return " ".join(text.split())


def numbers(text: str, words: bool = False) -> list[str]:
    """The numbers a text writes in digits; with `words`, those it writes in words too (« cinq »)."""
    found = re.findall(r"\d+", text)
    if words:
        found += [str(NUMBER_WORDS[w.lower()]) for w in re.findall(r"\w+", text) if w.lower() in NUMBER_WORDS]
    return found


def quotes(src: dict) -> list:
    """The sentences a source cites: its `quote`, or each of its `quotes`."""
    if "quotes" in src:
        return src["quotes"] if isinstance(src["quotes"], list) else []
    return [src.get("quote")]


def parse_date(value) -> dt.date | None:
    """A day (2026-11-02) or a month (2026-10, read as its first day); None if neither."""
    m = DATE.fullmatch(value) if isinstance(value, str) else None
    if not m:
        return None
    try:
        return dt.date(int(m[1]), int(m[2]), int(m[3] or 1))
    except ValueError:
        return None


def show_date(value: str) -> str:
    """What the page shows: « 2 Nov 2026 », or « Oct 2026 » for a month."""
    d = parse_date(value)
    month = f"{MONTHS[d.month - 1]} {d.year}"
    return month if value.count("-") == 1 else f"{d.day} {month}"


def slug(heading: str) -> str:
    """The id GitHub gives a Markdown heading: lower case, punctuation dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def section(text: str, anchor: str) -> str | None:
    """The text under the heading whose id is `anchor`, up to the next heading of its level or above."""
    lines = text.splitlines()
    fence = False
    heads = []
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else HEADING.match(line)
        if m:
            heads.append((i, len(m[1]), slug(m[2])))
    for n, (i, level, sid) in enumerate(heads):
        if sid == anchor:
            end = next((j for j, lv, _ in heads[n + 1:] if lv <= level), len(lines))
            return "\n".join(lines[i + 1:end])
    return None


def source_url(src: dict) -> str:
    return REPO_URL + src["path"] + (f"#{src['anchor']}" if src.get("anchor") else "")


def _source_problems(key: str, src, root: Path) -> list[str]:
    if not isinstance(src, dict):
        return [f"{key}: the source is an object (path, quote, anchor or run)"]
    found = [f"{key}: “{k}” does not exist in a source" for k in sorted(set(src) - SOURCE_KEYS)]
    path = src.get("path")
    if not isinstance(path, str) or not path or path.startswith("/") or ".." in Path(path).parts:
        return found + [f"{key}: the source names a path of the repository"]
    if ("quote" in src) == ("quotes" in src):
        return found + [f"{key}: the source quotes the sentence that gives the figure (quote), or its sentences (quotes)"]
    said = quotes(src)
    if not said or not all(isinstance(q, str) and q.strip() for q in said):
        return found + [f"{key}: the source quotes the sentence that gives the figure (quote), or its sentences (quotes)"]
    file = root / path
    if not file.is_file():
        return found + [f"{key}: {path} does not exist in the repository"]
    text = file.read_text(encoding="utf-8")
    where, scope = text, path
    if src.get("anchor") is not None:
        where = section(text, src["anchor"]) if isinstance(src["anchor"], str) else None
        if where is None:
            return found + [f"{key}: {path} has no heading #{src['anchor']}"]
        scope = f"{path}#{src['anchor']}"
    if src.get("run") is not None and (not isinstance(src["run"], str) or src["run"] not in text):
        found.append(f"{key}: {path} does not name the run {src.get('run')}")
    for quote in said:
        if norm(quote) not in norm(where):
            found.append(f"{key}: {scope} no longer says “{quote}”")
    return found


def proof_problems(proofs: dict, root: Path = ROOT, today: dt.date | None = None) -> list[str]:
    today = today or dt.date.today()
    if not isinstance(proofs, dict) or not proofs:
        return ["proofs.json: “proofs” holds at least one figure"]
    found: list[str] = []
    for key, p in proofs.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*", key) or not isinstance(p, dict):
            found.append(f"{key}: an id in lowercase, and an object")
            continue
        found += [f"{key}: “{k}” does not exist in a proof" for k in sorted(set(p) - PROOF_KEYS)]
        value, says = p.get("value"), p.get("says")
        if not isinstance(value, str) or not numbers(value):
            found.append(f"{key}: the value is a figure, written as the page shows it")
        if not isinstance(says, str) or not says.strip():
            found.append(f"{key}: it says what it measures (says)")
        day = parse_date(p.get("date"))
        if day is None:
            found.append(f"{key}: no date (YYYY-MM-DD, or YYYY-MM for a month)")
        elif day > today:
            found.append(f"{key}: dated {p['date']}, still to come")
        if p.get("kind") not in KINDS:
            found.append(f"{key}: its kind is one of {', '.join(KINDS)}")
        if p.get("kind") == "to-remeasure" and not (isinstance(p.get("note"), str) and p["note"].strip()):
            found.append(f"{key}: a measure to take again says why (note)")
        if "source" not in p:
            found.append(f"{key}: no source")
            continue
        src_found = _source_problems(key, p["source"], root)
        found += src_found
        if not src_found:
            given = {n for q in quotes(p["source"]) for n in numbers(q, words=True)}
            for field in ("value", "says", "note"):
                if not isinstance(p.get(field), str):
                    continue
                missing = sorted(set(numbers(p[field])) - given, key=int)
                if missing:
                    found.append(f"{key}: “{field}” says {', '.join(missing)}, which the quoted sentence does not give")
    return found


class _Page(HTMLParser):
    """The figures a page shows (each element data-proof, its fields data-f) and its text outside them."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stats: list[dict] = []
        self.outside: list[str] = []
        self._stack: list[tuple[str, str | None]] = []   # (tag, field opened by it)
        self._stat: dict | None = None
        self._depth = 0          # depth of the open stat, in self._stack
        self._skip = 0           # inside <style> or <script>

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        # What a reader is told without it being a field of a figure: a title, a label, an image's
        # text, in a card or not; a meta's content (the description), but the viewport's.
        self.outside += [a[k] for k in ("alt", "title", "aria-label") if a.get(k)]
        if tag == "meta" and a.get("name", "").lower() != "viewport":
            self.outside.append(a.get("content", ""))
        if tag in VOID:
            return
        field = None
        if self._stat is None and "data-proof" in a:
            self._stat = {"key": a["data-proof"], "fields": {}, "attrs": {}, "loose": ""}
            self._depth = len(self._stack) + 1
        elif self._stat is not None and a.get("data-f") in FIELDS:
            field = a["data-f"]
            self._stat["fields"].setdefault(field, "")
            self._stat["attrs"][field] = a
        self._skip += tag in ("style", "script")
        self._stack.append((tag, field))

    def handle_endtag(self, tag):
        if tag in VOID or not any(t == tag for t, _ in self._stack):
            return
        while self._stack:
            t, _ = self._stack.pop()
            self._skip -= t in ("style", "script")
            if self._stat is not None and len(self._stack) < self._depth:
                self.stats.append(self._stat)
                self._stat = None
            if t == tag:
                break

    def handle_data(self, data):
        if self._skip:
            return
        if self._stat is None:
            self.outside.append(data)
            return
        for _, field in reversed(self._stack):
            if field:
                self._stat["fields"][field] += data
                break
        else:   # in the card, outside its fields: only the separators may be there
            self._stat["loose"] += data


def read_page(html: str) -> _Page:
    page = _Page()
    page.feed(html)
    page.close()
    return page


def page_problems(proofs: dict, html: str, name: str = "the page") -> tuple[list[str], set[str]]:
    """What a page shows that its source does not say; and the proofs it shows."""
    page = read_page(html)
    found: list[str] = []
    shown: set[str] = set()
    for s in page.stats:
        key, f, attrs = s["key"], {k: norm(v) for k, v in s["fields"].items()}, s["attrs"]
        p = proofs.get(key)
        if not isinstance(p, dict):
            found.append(f"{name}: data-proof=“{key}” is not in {PROOFS}")
            continue
        shown.add(key)
        if s["loose"].replace("·", "").strip():
            found.append(f"{name}: {key} says “{norm(s['loose'])}” outside its fields: a text the source does not say")
        if f.get("value") != norm(str(p.get("value"))):
            found.append(f"{name}: {key} shows “{f.get('value')}”, the source says “{p.get('value')}”")
        if f.get("says") != norm(str(p.get("says"))):
            found.append(f"{name}: {key} does not say what the source says")
        if parse_date(p.get("date")) and (attrs.get("date", {}).get("datetime") != p["date"]
                                          or f.get("date") != show_date(p["date"])):
            found.append(f"{name}: {key} does not have the source's date ({p['date']})")
        src = p.get("source") if isinstance(p.get("source"), dict) else {}
        if src.get("path") and (attrs.get("source", {}).get("href") != source_url(src) or f.get("source") != src["path"]):
            found.append(f"{name}: {key} does not lead to its source ({source_url(src)})")
        if f.get("kind", "") != KINDS.get(p.get("kind"), ""):
            found.append(f"{name}: {key} does not say its kind (“{KINDS.get(p.get('kind'), '')}”)")
        if f.get("note", "") != norm(str(p.get("note") or "")):
            found.append(f"{name}: {key} does not carry the source's note")
    for text in page.outside:
        bare = FREE.sub("", text)
        if re.search(r"\d", bare):
            m = re.search(r"\d", bare)
            found.append(f"{name}: a figure outside {PROOFS}: “{norm(bare[max(0, m.start() - 30):m.end() + 30])}”")
    return found, shown


def problems(root: Path = ROOT, today: dt.date | None = None) -> list[str]:
    try:
        data = json.loads((root / PROOFS).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{PROOFS}: unreadable ({exc})"]
    proofs = data.get("proofs") if isinstance(data, dict) else None
    found = proof_problems(proofs, root, today)
    if not isinstance(proofs, dict):
        return found
    shown: set[str] = set()
    for rel in PAGES:
        page_found, page_shown = page_problems(proofs, (root / rel).read_text(encoding="utf-8"), rel)
        found += page_found
        shown |= page_shown
    found += [f"{key}: no page shows it" for key in proofs if key not in shown]
    return found


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args != ["check"]:
        print(__doc__)
        return 2
    found = problems()
    for p in found:
        print(f"✗ {p}")
    if found:
        print(f"→ {HINT}")
    else:
        print(f"✓ {PROOFS}: every figure dated and sourced, every page shows it as it is")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
