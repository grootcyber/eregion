"""PRT3b (#1316): the watch's journal of its calls to the model — what rebuilds its count lost, and what it
counts of the others on the same provider's account (glorfindel/model_budget.py; the files and their lines,
eregion_core/model_spend.py).

- **Its own calls**: a line each, appended under a lock to the journal of the day (`GLORFINDEL_MODEL_JOURNAL_DIR`,
  by default `runs/glorfindel/model_calls/<day>.jsonl`: the watch's own directory, which no other service writes,
  SEC18 — never beside the count in `~/.glorfindel`, which the console, the bot and the restore executor write: a
  line forged there would pause the real).
- **Another watch's**: two watches on one host that name the same directory write the same journal; each reads
  the other's lines as they come (`sync`, its own skipped by its token) and counts them in their buckets.
- **Annatar's planner's**: its own journal, in its directory (`runs/annatar/model_spend/`), read-only here —
  every line counted in the exercises' envelope (`exercise`), whatever it says: a line forged there pauses the
  exercises, never the real.
- **A line that does not read**: one call at the unknown price, the safe side — on the real in the watches'
  journal, on the exercises in the planner's.
"""
from __future__ import annotations

import os
import socket
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from eregion_core import model_spend

JOURNAL_ENV = "GLORFINDEL_MODEL_JOURNAL_DIR"
_PLANNER_KEYS = ("exercise",)
_BAD_WATCH_KEYS = ("real",)


@dataclass
class Read:
    """What a read of the journals brought: each call (its buckets, its price or None), the lines that did not
    read, and whether the watches' journal of the day is there."""
    calls: list = field(default_factory=list)
    bad: int = 0
    present: bool = False


def token() -> str:
    """This watch's token on its lines: its host, its process, a draw — never the same for two."""
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


class Journal:
    """The watch's journal and the others' it reads (module docstring)."""

    def __init__(self, directory, planner=None, *, me: str | None = None) -> None:
        self.directory = Path(directory)
        self.planner = Path(planner) if planner is not None else None
        self.me = me or token()
        self._day = ""
        self._tails: dict[str, model_spend.Tail] = {}

    def known(self) -> bool:
        """The journals' directory is there: the watch has run here before (a first start has none)."""
        return self.directory.is_dir()

    def _open(self, day: str) -> None:
        if day != self._day:
            self._day = day
            self._tails = {"watch": model_spend.Tail(model_spend.day_file(self.directory, day))}
            if self.planner is not None:
                self._tails["planner"] = model_spend.Tail(model_spend.day_file(self.planner, day))

    def rebuild(self, day: str) -> Read:
        """Every line of the day, from the start of each journal — its own (a former run of this watch)
        included; the older days' journals pruned."""
        self._day = ""
        self._open(day)
        model_spend.prune(self.directory, day)
        return self._read(skip_me=False)

    def sync(self, day: str) -> Read:
        """The lines written since the last read by the others — its own already counted."""
        self._open(day)
        return self._read(skip_me=True)

    def _read(self, *, skip_me: bool) -> Read:
        out = Read()
        for kind, tail in self._tails.items():
            lines, present = tail.read()
            if kind == "watch":
                out.present = present
            for text in lines:
                if not text.strip():
                    continue
                parsed = model_spend.parse(text)
                if kind == "planner":           # the red's directory: the exercises' envelope only
                    out.calls.append((_PLANNER_KEYS, parsed[2] if parsed else None))
                    out.bad += parsed is None
                elif parsed is None:
                    out.calls.append((_BAD_WATCH_KEYS, None))
                    out.bad += 1
                elif not (skip_me and parsed[0] == self.me):
                    out.calls.append((parsed[1], parsed[2]))
        return out

    def write(self, day: str, keys, usd: float | None, ts: float) -> str:
        """Its call, a line in the journal of the day; "" when written, else why not (said by the caller)."""
        try:
            model_spend.append(model_spend.day_file(self.directory, day), model_spend.entry(self.me, keys, usd, ts))
        except OSError as exc:
            return f"{type(exc).__name__}: {exc}"
        return ""


def directory_of() -> Path:
    """The watches' journal: `GLORFINDEL_MODEL_JOURNAL_DIR` when set, else the watch's own directory of runs/
    (`model_spend.watch_dir`)."""
    raw = os.environ.get(JOURNAL_ENV, "").strip()
    return Path(raw).expanduser() if raw else model_spend.watch_dir()
