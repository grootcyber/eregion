"""release_contracts — the public contracts at the release (CTR6, #1653).

Read by scripts/release.py, nothing else: pure functions over texts it reads from Git itself (the
tags, and each contract's table, tests/contracts/<name>/empreintes.json, at HEAD and at the tag
before the version). No process, no file, no network: what the tag held is read from the
repository, never from GitHub.

The rule (Q11, Q12 of docs/design/contrats-publics.md; docs/sessions.md, « Les contrats publics »):
- a contract whose table changed since the previous tag is said; before the freeze (a 0.x), said
  only, « contract `<name>` changed (0.x, not frozen) », never refused;
- from the release 1.0.0 on (the freeze), a contract changed without its line
  « Contract `<name>` X.Y » in the version's section — X.Y its table's highest number — is refused,
  named; so is a table removed or unreadable, and a release with no tag before it to compare to;
- the version's notes end with the table of the contracts' numbers, and the link to the site
  where each one's schema and page are published (docs/contrats/).
"""
from __future__ import annotations

import json
import re

SITE = "https://grootcyber.github.io/eregion/contrats/"
CONTRACTS_DIR = "tests/contracts"
TABLE = "empreintes.json"
RULE = 'docs/sessions.md, "Les contrats publics"'
NAME = re.compile(r"[a-z][a-z0-9_-]*")
TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
NUMBER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
# « - **Contract `experience` 1.0 (rewritten before the freeze): … », with or without the bold.
LINE = re.compile(r"(?m)^[ \t]*[-*][ \t]+(?:\*\*)?Contract `([A-Za-z0-9_-]+)` ((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))(?![0-9.])")

UNCHANGED, CHANGED, NEW, REMOVED, UNREADABLE = "unchanged", "changed", "new", "removed", "unreadable"


def _triple(version: str) -> tuple[int, int, int] | None:
    m = TAG.fullmatch(f"v{version}")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def frozen(version: str) -> bool:
    """Frozen from the release 1.0.0 on (Q12): a 0.x is not."""
    v = _triple(version)
    return v is not None and v[0] >= 1


def previous_tag(tags, version: str) -> str:
    """The greatest tag vX.Y.Z below the version, "" when there is none. A tag not vX.Y.Z (v1.0,
    v0.7.6-rc1) is no release's."""
    new = _triple(version)
    if new is None:
        return ""
    found = [(t, _triple(t[1:])) for t in tags if TAG.fullmatch(t)]
    below = [(v, t) for t, v in found if v < new]
    return max(below)[1] if below else ""


def number_key(text: str) -> tuple[int, int]:
    major, minor = text.split(".")
    return int(major), int(minor)


def versions(name: str, text: str | None) -> dict[str, str] | None:
    """The contract's table, {number: fingerprint}, from its file's text; None when it is not one."""
    if text is None:
        return None
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    if not isinstance(doc, dict) or doc.get("contract") != name or not isinstance(doc.get("versions"), dict):
        return None
    table = doc["versions"]
    if not table or not all(isinstance(k, str) and NUMBER.fullmatch(k) and isinstance(v, str) and v
                            for k, v in table.items()):
        return None
    return dict(table)


def highest(table: dict[str, str]) -> str:
    return max(table, key=number_key)


def compare(now: dict[str, str | None], before: dict[str, str | None]) -> list[tuple[str, str, str]]:
    """Each contract, by name: (name, its state since the previous tag, its number now — "" when it
    has none). `now` and `before` map each contract's directory to its table's text (None: no table,
    or none that reads)."""
    out = []
    for name in sorted(set(now) | set(before)):
        old = versions(name, before.get(name)) if name in before else None
        if name not in now:
            out.append((name, REMOVED, ""))
            continue
        table = versions(name, now[name])
        if table is None:
            out.append((name, UNREADABLE, ""))
        elif name not in before or old is None:
            out.append((name, NEW, highest(table)))
        else:
            out.append((name, UNCHANGED if table == old else CHANGED, highest(table)))
    return out


def lines(section: str) -> dict[str, set[str]]:
    """The « Contract `<name>` X.Y » lines of the version's section: {name: {numbers}}."""
    found: dict[str, set[str]] = {}
    for name, number in LINE.findall(section or ""):
        found.setdefault(name, set()).add(number)
    return found


def gate(changes, section: str, version: str, previous: str) -> tuple[list[str], list[str]]:
    """What the release says of the contracts, and what it refuses: ([said], [refused]). Before the
    freeze, nothing is ever refused."""
    said: list[str] = []
    refused: list[str] = []
    if not changes:
        return said, refused
    if not previous:
        if frozen(version):
            refused.append(f"contracts: no tag vX.Y.Z before v{version}, nothing to compare their "
                           f"tables to — at the freeze, a release says what changed ({RULE})")
        else:
            said.append(f"contracts: no tag vX.Y.Z before v{version}, nothing compared (0.x, not frozen)")
        return said, refused
    seen = lines(section)
    for name, state, number in changes:
        if state == UNCHANGED:
            continue
        has_line = bool(number) and number in seen.get(name, set())
        if not frozen(version):
            said.append(f"contract `{name}` {state} (0.x, not frozen)"
                        + (f" — its line \"Contract `{name}` {number}\" is there" if has_line else
                           f" — no line \"Contract `{name}` {number}\" in [{version}]" if number else ""))
            continue
        if state in (REMOVED, UNREADABLE):
            refused.append(f"contract `{name}` {state} since {previous}: its table "
                           f"{CONTRACTS_DIR}/{name}/{TABLE} is the record of its numbers ({RULE})")
        elif not has_line:
            refused.append(f"contract `{name}` {state} since {previous} without its line "
                           f"\"Contract `{name}` {number}\" in [{version}]: add it to the lot's fragment ({RULE})")
        else:
            said.append(f"contract `{name}` {number} {state} since {previous}, its line is there")
    return said, refused


def table_md(changes, previous: str) -> str:
    """The contracts' numbers for the release's notes, "" when there is no contract."""
    if not changes:
        return ""
    since = f"Since {previous}" if previous else "Since —"
    rows = [f"| `{name}` | {number or '—'} | {state if previous else '—'} |" for name, state, number in changes]
    return ("### Contracts\n\n"
            f"| Contract | Version | {since} |\n|---|---|---|\n" + "\n".join(rows) + "\n\n"
            f"Each one's schema and page: {SITE}")
