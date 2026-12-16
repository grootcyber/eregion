"""PRT3b (#1316): the model's spending journaled, one line per call — what rebuilds a watch's count lost, and
what the processes that share a provider's account on one host count of each other (docs/operations.md,
« Ce que le disjoncteur ne borne pas »). The contract between them is this module and its files, never an
import of one component in another (D1).

Two kinds of writer, never one in another's file:
- **the watches** (glorfindel/model_budget.py, glorfindel/model_journal.py): each call, a line in the
  journal of its day (``<directory>/<day>.jsonl``, by default ``runs/glorfindel/model_calls/``: the watch's own
  directory, which no other service writes — SEC18; never ``~/.glorfindel``, which the console, the bot and the
  restore executor write), appended under a lock (``flock``) — two watches on one host that name the same
  directory share it, each counts the other's lines;
- **Annatar's planner** (``annatar campaign plan --llm``): its call has no guard (eregion_core/llm_call.py).
  A call of a tool of ``PLANNER_TOOLS`` is journaled in Annatar's own directory (``runs/annatar/model_spend/``,
  SEC18: one directory per writer), which the watch mounts read-only and counts in the exercises' envelope
  alone, whatever the line says: a line the red forges pauses the exercises, never the real.

A line: ``{"v": 1, "who": <its writer's token>, "ts": <epoch>, "keys": [<the buckets>], "usd": <its price,
or null when unknown>}``. The reader prices an unknown call (the watch: ``GLORFINDEL_MODEL_UNKNOWN_CALL_USD``),
never this module. A price above ``LINE_MAX_USD`` counts ``LINE_MAX_USD``: a forged line never weighs more
than one call can, and a sum of lines is never infinite. A line torn by a full disk never
sticks to the next one (``append``). Standard library only, but for what LiteLLM prices.
"""
from __future__ import annotations

import fcntl
import json
import logging
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from eregion_core import models
from eregion_core.terminal import literal

log = logging.getLogger(__name__)

VERSION = 1
PLANNER = "annatar-planner"
# The tools whose calls, without a guard, are Annatar's planner (annatar/campaign/planner.py, `_PLAN_TOOL`).
PLANNER_TOOLS = frozenset({"campaign_plan"})
# The root of runs/ where the journals are — the watches' and Annatar's (runs/ from the working directory by
# default).
ROOT_ENV = "EREGION_MODEL_SPEND_ROOT"
# What one call counts at most, on a line: far above any call of the models in use (cents; an enquiry's turn,
# about five), far below what would trip a budget of a day on its own (5 $).
LINE_MAX_USD = 2.0
KEEP_DAYS = 7
READ_MAX = 1 << 20          # what one read of a journal takes at most: the rest at the next one


def day_of(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat()


def day_file(directory, day: str) -> Path:
    return Path(directory) / f"{day}.jsonl"


def _runs(writer: str, root) -> Path:
    from eregion_core import runs_layout
    base = root if root is not None else (os.environ.get(ROOT_ENV) or None)
    return runs_layout.dir_of(writer, base)


def planner_dir(root=None) -> Path:
    """Annatar's journal of its planner's calls: ``<runs>/annatar/model_spend``."""
    return _runs("annatar", root) / "model_spend"


def watch_dir(root=None) -> Path:
    """The watches' journal of their calls: ``<runs>/glorfindel/model_calls`` — the watch's own directory."""
    return _runs("glorfindel", root) / "model_calls"


def entry(who: str, keys, usd: float | None, ts: float) -> dict:
    return {"v": VERSION, "who": str(who), "ts": float(ts), "keys": [str(k) for k in keys],
            "usd": None if usd is None else float(usd)}


def append(path, line: dict) -> None:
    """One line at the end of the journal, under its lock (two writers never interleave): raises OSError.
    Written whole (a short write goes on); a line torn before (a disk full) ends first, so it never sticks
    to this one — it reads as one line that does not, counted as an unknown call."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(line, sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            size = os.fstat(fd).st_size
            if size and os.pread(fd, 1, size - 1) != b"\n":
                data = b"\n" + data
            while data:
                data = data[os.write(fd, data):]
            os.fsync(fd)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _key(k) -> bool:
    return isinstance(k, str) and (k in ("real", "exercise") or k.startswith(("real/", "exercise/")))


def parse(text: str):
    """(who, keys, usd) of one line, or None when it does not read — never a key outside the two
    envelopes, never a price negative or infinite."""
    try:
        raw = json.loads(text)
    except ValueError:
        return None
    if not isinstance(raw, dict) or raw.get("v") != VERSION:
        return None
    keys, usd = raw.get("keys"), raw.get("usd")
    if not isinstance(keys, list) or not keys or not all(_key(k) for k in keys):
        return None
    if usd is not None and (isinstance(usd, bool) or not isinstance(usd, (int, float))
                            or not math.isfinite(usd) or usd < 0):
        return None
    return str(raw.get("who") or ""), tuple(keys), None if usd is None else min(float(usd), LINE_MAX_USD)


class Tail:
    """A journal read as it grows: its complete lines only, from where the last read stopped; a file
    replaced (another inode) or cut shorter, from its start again."""

    def __init__(self, path) -> None:
        self.path = Path(path)
        self._ino = None
        self._offset = 0

    def read(self) -> tuple[list[str], bool]:
        """(the new complete lines, whether the file is there)."""
        try:
            st = os.lstat(self.path)        # SEC-M: the entry itself — a link never followed
        except FileNotFoundError:
            self._ino, self._offset = None, 0
            return [], False
        except OSError:
            return [], False
        if st.st_ino != self._ino or st.st_size < self._offset:
            self._ino, self._offset = st.st_ino, 0
        if st.st_size == self._offset:
            return [], True
        try:        # SEC-M: a regular file only, never through a link nor waiting on a pipe (channel_reader)
            from eregion_core.channel_reader import open_regular
            with os.fdopen(open_regular(self.path), "rb") as fh:
                fh.seek(self._offset)
                chunk = fh.read(READ_MAX)
        except OSError:
            return [], True
        end = chunk.rfind(b"\n")
        if end < 0:
            return [], True
        self._offset += end + 1
        return chunk[:end].decode("utf-8", errors="replace").splitlines(), True


def prune(directory, today: str, keep: int = KEEP_DAYS) -> None:
    """The journals older than ``keep`` days removed (a writer's own directory only). Never raises."""
    try:
        cut = datetime.fromisoformat(today).toordinal() - keep
        for f in Path(directory).glob("*.jsonl"):
            try:
                if datetime.fromisoformat(f.stem).toordinal() < cut:
                    f.unlink()
            except (ValueError, OSError):
                continue
    except (ValueError, OSError):
        return


def cost(litellm, response, model: str, exc=None, base_url: str = "") -> float | None:
    """What LiteLLM prices one call; 0 for a call the provider refused for its limit (a 429: not served);
    None when it cannot be priced — a failed call, a response that says no tokens read. MBC3 (#1863): a price of 0
    for a model that is not local (`models.is_local`, at the call's `base_url`) is unknown too — LiteLLM's shipped
    map prices 0 a model it lists without a price; the planner's line then pauses the exercises sooner, never
    later. For a local model, a price LiteLLM cannot read (it raises: ollama_chat/llama3) counts 0, as the watch's
    breaker counts it (glorfindel/model_budget.py, `price`)."""
    if exc is not None:
        limited = getattr(exc, "status_code", None) == 429 or type(exc).__name__ == "RateLimitError"
        return 0.0 if limited else None
    usage = response.get("usage") if isinstance(response, dict) else getattr(response, "usage", None)
    inp = usage.get("prompt_tokens") if isinstance(usage, dict) else getattr(usage, "prompt_tokens", None)
    if not isinstance(inp, int) or isinstance(inp, bool) or inp <= 0:
        return None
    try:
        usd = litellm.completion_cost(completion_response=response, model=model)
    except Exception:
        return 0.0 if models.is_local(model, base_url) else None
    if isinstance(usd, bool) or not isinstance(usd, (int, float)) or not math.isfinite(usd) or usd < 0:
        return None
    if usd == 0 and not models.is_local(model, base_url):
        return None
    return float(usd)


def record_unguarded(litellm, tool_name: str, model: str, response, exc, *, clock=time.time,
                     root=None, base_url: str = "") -> None:
    """A call made without a guard: journaled when it is Annatar's planner's (``PLANNER_TOOLS``), in its own
    directory, for the watch to count in the exercises' envelope. Any other (the harness, a session by hand)
    is not. Never raises: the planner's call is never broken by its journal."""
    if tool_name not in PLANNER_TOOLS:
        return
    try:
        now = clock()
        usd = cost(litellm, response, model, exc, base_url)
        append(day_file(planner_dir(root), day_of(now)), entry(PLANNER, ("exercise",), usd, now))
        prune(planner_dir(root), day_of(now))          # its own directory only (SEC18)
    except Exception as e:
        log.warning("model spend: the planner's call not journaled (%s)", literal(e))
