"""NTC1 (#2179): the decision asked again when the model answered without its tool.

claude-sonnet-5-5 refuses a forced tool (`eregion_core/llm_call.py` then asks with `tool_choice="auto"`),
and sometimes answers in prose: on 22/12, 8 draws of the harness out of 54 came back without a decision,
where none did on 09/12, on both dependency locks. A decision without its tool is an escalation
(`agent._parse_decision`): safe, but a card where Glorfindel would have contained.

`ask` makes the call of a decision (`agent.decide`, and each confirming draw of D-1). An answer with **no
tool call at all** is asked again — the same call, the same arguments —, `MAX_ASKS` calls in all. A tool call
that is there, whatever it holds (broken JSON, another name), is never asked again: it is read, and
escalated, as before. Annatar's planner, the rule author and the enquiry's turns do not come here.

Every ask is a whole `llm_call.completion_with_tool`: it goes through the process's guard (the breaker in
dollars, `glorfindel/model_budget.py`), before and after, and through the harness's meter. The first call's
failure is the caller's, as before. An ask again that is refused by the guard, or that fails, stops there:
the answer without a tool stands, so the decision is empty and escalates.

What it says (`said`, the state's `decision_asks`, on the cycle's debug line by `glorfindel/cycle_line.py`):
one entry per draw that got an answer — `asks`, the calls made; `finish_reasons`, one per answer;
`recovered`; `without_tool`, for each answer without the tool its finish reason and the first `TEXT` characters of
what it said; `stopped`, why no more was asked. **The text is the model's, on what the logs said: data, never
shown raw (#254), never in the memory, the signal, the message to the model nor the harness's files.**

    docker exec eregion-watch python -m glorfindel.decision_call     # the line of `make imladris-status`
"""
from __future__ import annotations

import contextvars
import re

MAX_ASKS = 3                # one call, and two more at most (the maintainer, 22/12)
TEXT = 200                  # what is kept of an answer without the tool, in characters
STATUS_HOURS = 24
_REASON = re.compile(r"[A-Za-z0-9_-]{1,40}")
# The number of the ask in flight, read by the harness's meter: an ask again is not a confirming draw.
_ASK: contextvars.ContextVar[int] = contextvars.ContextVar("glorfindel_decision_ask", default=1)


def current_ask() -> int:
    """1 for a call made for the first time, 2 or 3 when it is asked again."""
    return _ASK.get()


def _message(response):
    return getattr((getattr(response, "choices", None) or [None])[0], "message", None)


def has_tool_call(response) -> bool:
    """Whether the answer holds a tool call — readable or not, that is the parser's (`_parse_decision`)."""
    return bool(getattr(_message(response), "tool_calls", None))


def finish_reason(response) -> str:
    """Why the provider says the answer ended: a plain word (« stop », « tool_calls »), else « unknown »."""
    reason = getattr((getattr(response, "choices", None) or [None])[0], "finish_reason", None)
    return reason if isinstance(reason, str) and _REASON.fullmatch(reason) else "unknown"


def _text(response) -> str:
    """The first characters of what an answer without the tool said, on one line, printable ones only."""
    content = getattr(_message(response), "content", None)
    if isinstance(content, list):               # content blocks
        content = " ".join(str(b.get("text") or "") for b in content if isinstance(b, dict))
    if not isinstance(content, str):
        return ""
    return "".join(c if c.isprintable() else " " for c in content[:TEXT])


class Asked:
    """What `ask` returns: the answers of one draw, read as the last of them (`choices`)."""

    def __init__(self, answers: list, asks: int, stopped: str = ""):
        self.answers, self.asks, self.stopped = answers, asks, stopped

    @property
    def choices(self):
        return self.answers[-1].choices

    def said(self) -> dict:
        without = [a for a in self.answers if not has_tool_call(a)]
        return {"asks": self.asks, "finish_reasons": [finish_reason(a) for a in self.answers],
                "recovered": bool(without) and len(without) < len(self.answers),
                "without_tool": [{"finish_reason": finish_reason(a), "text": _text(a)} for a in without],
                "stopped": self.stopped}


def ask(litellm, tool_name: str, **kwargs) -> Asked:
    """One draw of the decision: the call, asked again while the answer holds no tool call (module docstring)."""
    from eregion_core import llm_call                # read at the call: the harness measures it there
    answers: list = []
    for n in range(1, MAX_ASKS + 1):
        token = _ASK.set(n)
        try:
            answer = llm_call.completion_with_tool(litellm, tool_name, **kwargs)
        except Exception as exc:
            if not answers:
                raise
            refused = isinstance(exc, llm_call.Refused)      # never made: not counted
            return Asked(answers, n - 1 if refused else n, "refused" if refused else type(exc).__name__)
        finally:
            _ASK.reset(token)
        answers.append(answer)
        if has_tool_call(answer):
            break
    return Asked(answers, n)


def answers(responses: list) -> list:
    """Every answer of the draws, those without the tool too: the tokens they used were paid."""
    return [a for r in responses for a in getattr(r, "answers", [r])]


def said(responses: list) -> list[dict]:
    """What the state keeps of the asks: one entry per draw, the first draw first."""
    return [r.said() for r in responses if isinstance(r, Asked)]


def asked_again(asks) -> int:
    """The calls made beyond one per draw, read on a state's `decision_asks` (PRT1's count of the calls)."""
    entries = asks if isinstance(asks, list) else []
    return sum(max(0, _count(e.get("asks")) - 1) for e in entries if isinstance(e, dict))


def _count(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


# ── The status: the answers without the tool over 24 hours ───────────────────────────────────────

def day_counts(now=None, root=None) -> dict:
    """What the watch's debug lines of the last 24 hours say: {answers, draws, recovered, unread} — the answers
    without the tool, the draws they were in, those an ask again recovered, the files that could not be read."""
    import json
    from datetime import datetime, timedelta, timezone
    from eregion_core import channel_reader, runs_layout
    since = (now or datetime.now(timezone.utc)) - timedelta(hours=STATUS_HOURS)
    out = {"answers": 0, "draws": 0, "recovered": 0, "unread": 0}
    for path in sorted(runs_layout.dir_of(runs_layout.GLORFINDEL, root).glob("*_debug.jsonl")):
        try:
            if channel_reader.lstat_regular(path).st_mtime < since.timestamp():
                continue
            lines = channel_reader.read_text(path).splitlines()
        except (OSError, UnicodeDecodeError):
            out["unread"] += 1
            continue
        for line in lines:
            if '"decision_asks"' not in line:
                continue
            try:
                record = json.loads(line)
                if datetime.fromisoformat(str(record["timestamp"])) < since:
                    continue
                entries = [e for e in record["decision_asks"] if e["without_tool"]]
                answers_n = sum(len(e["without_tool"]) for e in entries)
                recovered = sum(1 for e in entries if e["recovered"] is True)
            except (ValueError, TypeError, KeyError):
                continue                        # not a line of a decision
            out["answers"] += answers_n
            out["draws"] += len(entries)
            out["recovered"] += recovered
    return out


def status_line(c: dict) -> str:
    """⚠ when a draw stayed without a decision or a file was not read, · when asking again recovered them all."""
    lost = c["draws"] - c["recovered"]
    mark = "⚠" if lost or c["unread"] else "·" if c["answers"] else "✓"
    line = f"  {mark} answers without the decision tool in 24 h: {c['answers']}"
    if c["answers"]:
        line += f", in {c['draws']} draw(s) — {c['recovered']} recovered by asking again, {lost} not"
    return line + (f" ({c['unread']} debug file(s) not read)" if c["unread"] else "")


if __name__ == "__main__":
    print(status_line(day_counts()))
