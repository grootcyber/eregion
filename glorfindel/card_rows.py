"""UND1 (#2040): what a card `undecided_detection` says of each of its rows — display only.

A human who judges such a card (Right or Unsure) reads, for each detection it names, its source, how many
attempts it made, its VM, and whether a login from it followed (COR1). The card carries them as structured
fields (`decision_queue.record_undecided`: `rows`), for the console (UND2) and `glorfindel pending`. They
are never in the dedup's key, never in what the model reads, never read by a guard: the card's alone.

The card's `rows`: one entry per source address — the latest detection of that address, which takes the
place of the one before when the address comes back, never one more beside it; at most `ROWS_MAX` (10), the
newest first. `rows_omitted`: how many entries the card saw that `rows` does not hold — the addresses the
bound pushed out (an address that comes back is in `rows` again, no longer omitted), and the lines a summary
counted without carrying them (`OmittedCount` past its `OmittedRows`: their addresses unread, each counted).
So a console that adds up `rows` never claims the total: `rows_omitted` says what is left out — since
`rows_since`, the hour the watch began to hold the card's entries (`Kept`, in memory: they start again at the
watch's restart). A card whose `first_seen` comes before `rows_since` saw detections before it that neither
`rows` nor `rows_omitted` counts: the console says « since … » and never a total. When `rows_since` is before
`first_seen` or the same, `rows` and `rows_omitted` cover the whole card, and the card alone: a `Kept` holds
one card's entries (`Kept.card`), and a new card of the same VM, rule and source — opened after the one before
was judged, or of another attribution (SLF1) — starts from its own detection, never from the other's; one thread
at once reads, writes and replaces one key's entries (`decision_queue._key_lock`). A row without
an address (another rule's: a command, a message) is an entry of its own, by its content. `CARD_ROWS` (20)
bounds something else: the lines the card's text names (`reason`, « Most recent »), `glorfindel pending`'s.

Each entry: `{source, attempts, vm, login, logins, kind}`.
  - `source`: the address the row names (`SourceIP`, else `CallerIpAddress`, else `IPAddress`), "" none.
  - `attempts`: `FailedAttempts` as a whole number ≥ 0, else None (a row of another rule).
  - `vm`: `Computer`, else the last segment of `_ResourceId`, "" none — never the id cut short.
  - `login`, written plain, never read from the absence of a field:
      `seen`        the correlation marked the row `Correlation: ssh-login-after-brute-force`: a login from its
                    address on its VM after the brute force; `logins` names them.
      `unchecked`   the correlation tried and could not read the logins (`LoginCheck` unchecked: a query that
                    failed, the cap of queries of a pass, a row that names no VM).
      `none_seen`   the correlation read the logins of the row's VM and found none from its address — said by
                    the RulePoller beside the signal (`carry`), never by a key of the row: the model reads every
                    key of the signal, and what it reads is unchanged.
      `not_checked` none of the above: the correlation never ran on this row — another rule, a row without
                    its address or its count, a fault in `correlation.settle`, a signal that lost what was carried
                    beside it (a copy). The safe side: what nothing said checked is never said checked.
  - `logins`: `[{account, method, at}]`, at most `LOGINS_KEPT` (10), each text at most 64 characters — as
    `SuccessfulLogins`; [] but for `seen` (and `seen` may have none: a row already carded so keeps its mark
    with no query).
  - `kind`: why the model did not decide it (`dedup`, `same_pass`, `ceiling`, `full`, `addresses`,
    `budget`, `exercise_budget`, `provider_limit`, `exercise_share`).
"""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from datetime import datetime, timezone

from glorfindel.correlation import COMPROMISED, LOGINS_KEPT

SEEN, NONE_SEEN, UNCHECKED, NOT_CHECKED = "seen", "none_seen", "unchecked", "not_checked"
LOGIN_STATES = (SEEN, NONE_SEEN, UNCHECKED, NOT_CHECKED)
SOURCE_COLUMNS = ("SourceIP", "CallerIpAddress", "IPAddress")
# A row's texts are written by whoever writes the logs: bounded, as a login's account (64) and a VM's name.
TEXT_KEPT = 64
VM_KEPT = 128
# The card's `rows`: one entry per address, at most this many.
ROWS_MAX = 10
# The rows of one signal read for the card, at most (a summary carries 50 at most, `OmittedRows`).
ROWS_READ_MAX = 100
# The entries pushed out of `rows` remembered, at most: beyond, each one pushed out is counted, an address
# that comes back maybe twice — `rows_omitted` may then count more, never less.
OMITTED_KEPT = 10_000


def _text(v, n: int = TEXT_KEPT) -> str:
    return v.strip()[:n] if isinstance(v, str) else ""


def vm_name(row) -> str:
    """The VM a row names: its `Computer`, else the last segment of its `_ResourceId` — "" when neither."""
    if not isinstance(row, dict):
        return ""
    name = _text(row.get("Computer"), VM_KEPT)
    if name:
        return name
    rid = _text(row.get("_ResourceId"), 1024).rstrip("/")
    return rid.rsplit("/", 1)[-1][:VM_KEPT] if rid else ""


def source_of(row) -> str:
    """The address a row names, "" when none."""
    if not isinstance(row, dict):
        return ""
    for col in SOURCE_COLUMNS:
        if v := _text(row.get(col)):
            return v
    return ""


def attempts_of(row) -> int | None:
    """`FailedAttempts` as a whole number ≥ 0, else None."""
    v = row.get("FailedAttempts") if isinstance(row, dict) else None
    if isinstance(v, bool) or v is None:
        return None
    try:
        n = int(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if n >= 0 else None


def logins_of(row) -> list[dict]:
    """The logins the correlation saw (`SuccessfulLogins`), bounded as the row keeps them."""
    got = row.get("SuccessfulLogins") if isinstance(row, dict) else None
    if not isinstance(got, list):
        return []
    return [{"account": _text(x.get("account")), "method": _text(x.get("method")), "at": _text(x.get("at"))}
            for x in got if isinstance(x, dict)][-LOGINS_KEPT:]


def login_of(row, checked: bool = False) -> dict:
    """{login, logins} of a row: `checked` — the correlation read its VM's logins (`correlation.settle`'s
    `checked`) — is the only way to `none_seen`."""
    if not isinstance(row, dict):
        return {"login": NOT_CHECKED, "logins": []}
    if row.get("Correlation") == COMPROMISED:
        return {"login": SEEN, "logins": logins_of(row)}
    check = row.get("LoginCheck")
    if isinstance(check, dict) and check.get("status") == "unchecked":
        return {"login": UNCHECKED, "logins": []}
    return {"login": NONE_SEEN if checked else NOT_CHECKED, "logins": []}


def checks(rows: list, checked) -> list[dict]:
    """The RulePoller's: each row's {login, logins}, in the order the signal names them."""
    return [login_of(r, id(r) in checked) for r in rows]


def carry(signal, said: list[dict]) -> None:
    """Beside the signal, never a key of it (`corroboration.Carried`): a signal that is no `Carried` carries
    nothing, and its rows say what their own keys say — `none_seen` never."""
    from glorfindel.corroboration import Carried
    if isinstance(signal, Carried):
        signal.login_checks = [dict(c) for c in said]


def carried(signal) -> list[dict] | None:
    """What the RulePoller carried beside the signal, or None."""
    from glorfindel.corroboration import Carried
    got = getattr(signal, "login_checks", None) if isinstance(signal, Carried) else None
    return got if isinstance(got, list) else None


def view(row, check, kind: str) -> dict:
    """One row of the card. `check`: its carried {login, logins}, read only when well formed."""
    if not (isinstance(check, dict) and check.get("login") in LOGIN_STATES and isinstance(check.get("logins"), list)):
        check = login_of(row)
    return {"source": source_of(row), "attempts": attempts_of(row), "vm": vm_name(row),
            "login": check["login"], "logins": [dict(x) for x in check["logins"]][:LOGINS_KEPT], "kind": kind}


def entry_key(row, source: str) -> str:
    """What makes an entry of `rows`: its address; a row without one, its content."""
    if source:
        return f"ip:{source}"
    scalars = {k: v for k, v in row.items() if isinstance(v, (str, int, float, bool))} if isinstance(row, dict) else {}
    return "row:" + hashlib.sha256(json.dumps(scalars, sort_keys=True, default=str).encode()).hexdigest()


def views(row, said: list | None, kind: str) -> tuple[list[tuple[str, dict]], int]:
    """The rows a signal carries — its own, or, a summary (`OmittedRows`), each row it names, at most
    `ROWS_READ_MAX` — each (its entry's key, its view); and how many the signal counts without carrying them."""
    if not isinstance(row, dict):
        return [], 0
    omitted = row.get("OmittedRows")
    if not (isinstance(omitted, list) and omitted):
        return [(entry_key(row, source_of(row)), view(row, (said or [None])[0], kind))], 0
    rows = omitted[:ROWS_READ_MAX]
    said = said or []
    out = [(entry_key(r, source_of(r)), view(r, said[i] if i < len(said) else None, kind)) for i, r in enumerate(rows)]
    try:
        total = max(int(row.get("OmittedCount") or 0), len(omitted))
    except (TypeError, ValueError, OverflowError):
        total = len(omitted)
    return out, total - len(rows)


class Kept:
    """One card's `rows` and `rows_omitted`, held by the watch (`decision_queue._SEEN`) — reset at its restart;
    `since`, when this began (ISO, UTC: `rows_since`), before the card's first write of this run; `card`, the
    id of the card they are (r2): "" until the card is written. Another card — the one before judged, a new
    one opened (`escalations.record`), or one of another attribution — never takes them: it takes a `Kept` of
    its own detection (`decision_queue.record_undecided`). Read, written and replaced by one thread at once: its
    key's lock (`decision_queue._key_lock`, r3) — it holds no lock of its own."""

    def __init__(self) -> None:
        self.since = datetime.now(timezone.utc).isoformat()
        self.card = ""
        self._rows: OrderedDict[str, dict] = OrderedDict()       # the newest first
        self._omitted: set[str] = set()
        self._beyond = 0

    def add(self, entries: list[tuple[str, dict]], unread: int = 0) -> None:
        """A signal's entries, its first the newest: each takes the place of its address's."""
        for key, v in reversed(entries):
            self._rows.pop(key, None)
            self._omitted.discard(key)
            self._rows[key] = v
            self._rows.move_to_end(key, last=False)
        while len(self._rows) > ROWS_MAX:
            key, _v = self._rows.popitem(last=True)
            if len(self._omitted) < OMITTED_KEPT:
                self._omitted.add(key)
            else:
                self._beyond += 1
        self._beyond += max(0, int(unread))

    def rows(self) -> list[dict]:
        return [dict(v) for v in self._rows.values()]

    @property
    def omitted(self) -> int:
        return len(self._omitted) + self._beyond

    def said(self) -> tuple[list[dict], int, str]:
        """(`rows`, `rows_omitted`, `rows_since`), as the card writes them."""
        return self.rows(), self.omitted, self.since
