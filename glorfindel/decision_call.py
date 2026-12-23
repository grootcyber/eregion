"""NTC1 (#2179): the decision asked again when the model answered without its tool.

claude-sonnet-5-5 refuses a forced tool (`eregion_core/llm_call.py` then asks with `tool_choice="auto"`): an
answer may come without it. A decision without its tool is an escalation (`agent._parse_decision`): safe, but a
card where Glorfindel would have contained. (NTC1 read so the 8 draws out of 54 the harness lost on 22/12; the next
run kept the finish reasons: they were refusals — below, RFS1.)

`ask` makes the call of a decision (`agent.decide`, and each confirming draw of D-1). An answer with **no
tool call at all** is asked again — the same call, the same arguments —, `MAX_ASKS` calls in all. A tool call
that is there, whatever it holds (broken JSON, another name), is never asked again: it is read, and
escalated, as before — unless the answer was stopped (below). Annatar's planner, the rule author and the enquiry's turns do not come here.

Every ask is a whole `llm_call.completion_with_tool`: it goes through the process's guard (the breaker in
dollars, `glorfindel/model_budget.py`), before and after, and through the harness's meter. The first call's
failure is the caller's, as before. An ask again that is refused by the guard, or that fails, stops there:
the answer without a tool stands, so the decision is empty and escalates.

**An answer the provider stopped decides nothing (RFS1, #2183).** On 22/12 a third of the harness's calls ended in
`content_filter`: LiteLLM's word for `stop_reason: refusal`, the provider's classifiers — not the model forgetting
its tool. A refusal can come in the middle of the tool call: its arguments are cut, sometimes still readable, and the
provider says never to act on a refused turn. So an answer that was **refused** (`REFUSALS`) or **cut** at its length
(`CUTS`) is never read as a decision, whatever it holds: `choices` shows no tool call. A cut answer escalates. A
refusal is never asked again to the same model: the same call is made **once** to the fallback the table names
(`eregion_core.models.REFUSAL_FALLBACK`), and what that model answers is the draw's answer — read by the same gates,
at the same thresholds or tighter (`glorfindel/decision_refusal.py`). No fallback — a human decides — when the model
is not in the table, when the refusal's category is known and is not one of `FALLBACK_CATEGORIES`, when the guard
refuses the fallback's price, when the fallback fails, refuses, is cut, or answers without the tool. Never a third
model. A refusal of category `reasoning_extraction` is the request's fault, not the signal's: no fallback, the request
is corrected (RSN1, #2185: a short justification asked, never the model's reasoning). **At most `MAX_CALLS` calls a draw**: `MAX_ASKS` to the model, one to its fallback.

What it says (`said`, the state's `decision_asks`, on the cycle's debug line by `glorfindel/cycle_line.py`):
one entry per draw that got an answer — `asks`, the calls made; `finish_reasons`, one per answer;
`models`, one per call; `recovered`, by asking again; `without_tool`, for each answer without the tool its finish
reason and the first `TEXT` characters of what it said (never those of a refused or cut answer); `stopped`, why no
more was asked; after a refusal, `refusal` — its `category` ("" when the provider said none) and what the
`fallback` did. **The text is the model's, on what the logs said: data, never
shown raw (#254), never in the memory, the signal, the message to the model nor the harness's files.**

    docker exec eregion-watch python -m glorfindel.decision_call     # the line of `make imladris-status`
"""
from __future__ import annotations

import contextvars
import re
from types import SimpleNamespace

MAX_ASKS = 3                # one call, and two more at most (the maintainer, 22/12)
MAX_CALLS = MAX_ASKS + 1    # RFS1: and one to the fallback model, after a refusal
REFUSALS = frozenset({"content_filter", "refusal"})       # RFS1: LiteLLM's word, and the provider's own
CUTS = frozenset({"length", "max_tokens"})
# RFS1: the refusals another model may answer (the provider's documentation); an unsaid category is one of them.
FALLBACK_CATEGORIES = frozenset({"cyber", "frontier_llm"})
# What the fallback did after a refusal (`Asked.fallback`).
DECIDED, REFUSED, CUT, NO_TOOL, BUDGET, FAILED, NO_FALLBACK, CATEGORY = FALLBACKS = (
    "decided", "refused", "cut", "no_tool", "budget", "failed", "no_fallback", "category")
TEXT = 200                  # what is kept of an answer without the tool, in characters
STATUS_HOURS = 24
_REASON = re.compile(r"[A-Za-z0-9_-]{1,40}")
# The number of the ask in flight, read by the harness's meter: an ask again is not a confirming draw.
_ASK: contextvars.ContextVar[int] = contextvars.ContextVar("glorfindel_decision_ask", default=1)
_FALLBACK: contextvars.ContextVar[bool] = contextvars.ContextVar("glorfindel_decision_fallback", default=False)


def current_ask() -> int:
    """1 for a call made for the first time, 2 or 3 when it is asked again."""
    return _ASK.get()


def on_fallback() -> bool:
    """Whether the call in flight is the fallback's, after a refusal (RFS1): the harness's meter reads it."""
    return _FALLBACK.get()


def _message(response):
    return getattr((getattr(response, "choices", None) or [None])[0], "message", None)


def has_tool_call(response) -> bool:
    """Whether the answer holds a tool call — readable or not, that is the parser's (`_parse_decision`)."""
    return bool(getattr(_message(response), "tool_calls", None))


def finish_reason(response) -> str:
    """Why the provider says the answer ended: a plain word (« stop », « tool_calls »), else « unknown »."""
    reason = getattr((getattr(response, "choices", None) or [None])[0], "finish_reason", None)
    return reason if isinstance(reason, str) and _REASON.fullmatch(reason) else "unknown"


def refused(response) -> bool:
    """The provider refused to answer (RFS1): nothing of the answer is a decision."""
    return finish_reason(response) in REFUSALS


def cut(response) -> bool:
    """The answer was cut at its length (RFS1): nothing of it is a decision."""
    return finish_reason(response) in CUTS


def stopped_answer(response) -> bool:
    return refused(response) or cut(response)


def _field(value, name: str):
    return value.get(name) if isinstance(value, dict) else getattr(value, name, None)


def refusal_category(response) -> str:
    """The category the provider gives a refusal (« cyber »), where LiteLLM carries it: `provider_specific_fields`,
    on the message or the choice (1.114.2; 1.100.4 drops it). "" when none is said; « unreadable » for a value that
    is not a plain word."""
    choice = (getattr(response, "choices", None) or [None])[0]
    for holder in (getattr(choice, "message", None), choice):
        fields = getattr(holder, "provider_specific_fields", None)
        category = _field(_field(fields, "stop_details"), "category") if isinstance(fields, dict) else None
        if category not in (None, ""):
            return category if isinstance(category, str) and _REASON.fullmatch(category) else "unreadable"
    return ""


def _text(response) -> str:
    """The first characters of what an answer without the tool said, on one line, printable ones only."""
    content = getattr(_message(response), "content", None)
    if isinstance(content, list):               # content blocks
        content = " ".join(str(b.get("text") or "") for b in content if isinstance(b, dict))
    if not isinstance(content, str):
        return ""
    return "".join(c if c.isprintable() else " " for c in content[:TEXT])


class Asked:
    """What `ask` returns: the answers of one draw, read as the last of them (`choices`) — never a tool call out
    of an answer that was refused or cut (RFS1).

    `asks`: the calls made; `models`: the model of each; `stopped`: why no more was asked, when a call was refused by
    the guard or failed; `fallback`: what the fallback did after a refusal (`FALLBACKS`), "" without a refusal;
    `category`: the refusal's, when the provider said it."""

    def __init__(self, answers: list, asks: int, stopped: str = "", models: list | None = None,
                 fallback: str = "", category: str = ""):
        self.answers, self.asks, self.stopped = answers, asks, stopped
        self.models = list(models or [])
        self.fallback, self.category = fallback, category

    @property
    def choices(self):
        last = self.answers[-1]
        if not stopped_answer(last):
            return last.choices
        return [SimpleNamespace(finish_reason=finish_reason(last), message=SimpleNamespace(content=None, tool_calls=None))]

    @property
    def model(self) -> str:
        """The model of the answer that is read: the last one that answered."""
        return self.models[len(self.answers) - 1] if len(self.models) >= len(self.answers) else ""

    def said(self) -> dict:
        without = [a for a in self.answers if not has_tool_call(a) and not stopped_answer(a)]
        last = self.answers[-1]
        out = {"asks": self.asks, "finish_reasons": [finish_reason(a) for a in self.answers],
               "models": list(self.models),
               "recovered": bool(without) and not self.fallback and has_tool_call(last) and not stopped_answer(last),
               "without_tool": [{"finish_reason": finish_reason(a), "text": _text(a)} for a in without],
               "stopped": self.stopped}
        if self.fallback:
            out["refusal"] = {"category": self.category, "fallback": self.fallback}
        return out


def _call(litellm, tool_name: str, kwargs: dict, n: int, fallback: bool = False):
    from eregion_core import llm_call                # read at the call: the harness measures it there
    ask_token, fallback_token = _ASK.set(n), _FALLBACK.set(fallback)
    try:
        return llm_call.completion_with_tool(litellm, tool_name, **kwargs)
    finally:
        _ASK.reset(ask_token)
        _FALLBACK.reset(fallback_token)


def ask(litellm, tool_name: str, **kwargs) -> Asked:
    """One draw of the decision: the call, asked again while the answer holds no tool call; after a refusal, the
    fallback model once (module docstring). `MAX_CALLS` calls at most."""
    from eregion_core import llm_call
    model = str(kwargs.get("model") or "")
    answers: list = []
    for n in range(1, MAX_ASKS + 1):
        try:
            answer = _call(litellm, tool_name, kwargs, n)
        except Exception as exc:
            if not answers:
                raise
            refused_by_guard = isinstance(exc, llm_call.Refused)      # never made: not counted
            made = n - 1 if refused_by_guard else n
            return Asked(answers, made, "refused" if refused_by_guard else type(exc).__name__, [model] * made)
        answers.append(answer)
        if refused(answer):
            return _fall_back(litellm, tool_name, kwargs, model, answers)
        if has_tool_call(answer) or cut(answer):
            break
    return Asked(answers, n, models=[model] * n)


def _fall_back(litellm, tool_name: str, kwargs: dict, model: str, answers: list) -> Asked:
    """After a refusal: the same call, once, to the model of `models.REFUSAL_FALLBACK` — never a third model, never
    the refusing one again. Through the guard, at the fallback's own price."""
    from eregion_core import llm_call, models
    made, category = len(answers), refusal_category(answers[-1])
    called = [model] * made
    if category and category not in FALLBACK_CATEGORIES:
        return Asked(answers, made, models=called, fallback=CATEGORY, category=category)
    other = models.refusal_fallback(model)
    if not other:
        return Asked(answers, made, models=called, fallback=NO_FALLBACK, category=category)
    try:
        answer = _call(litellm, tool_name, {**kwargs, "model": other}, made + 1, fallback=True)
    except llm_call.Refused:                         # never made: not counted
        return Asked(answers, made, "refused", called, BUDGET, category)
    except Exception as exc:
        return Asked(answers, made + 1, type(exc).__name__, [*called, other], FAILED, category)
    became = REFUSED if refused(answer) else CUT if cut(answer) else DECIDED if has_tool_call(answer) else NO_TOOL
    return Asked([*answers, answer], made + 1, models=[*called, other], fallback=became, category=category)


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

def day_asks(now=None, root=None):
    """The `decision_asks` of each decision in the watch's debug lines of the last 24 hours; None for a file that
    could not be read."""
    import json
    from datetime import datetime, timedelta, timezone
    from eregion_core import channel_reader, runs_layout
    since = (now or datetime.now(timezone.utc)) - timedelta(hours=STATUS_HOURS)
    for path in sorted(runs_layout.dir_of(runs_layout.GLORFINDEL, root).glob("*_debug.jsonl")):
        try:
            if channel_reader.lstat_regular(path).st_mtime < since.timestamp():
                continue
            lines = channel_reader.read_text(path).splitlines()
        except (OSError, UnicodeDecodeError):
            yield None
            continue
        for line in lines:
            if '"decision_asks"' not in line:
                continue
            try:
                record = json.loads(line)
                if datetime.fromisoformat(str(record["timestamp"])) < since:
                    continue
                asks = record["decision_asks"]
            except (ValueError, TypeError, KeyError):
                continue                        # not a line of a decision
            if isinstance(asks, list):
                yield asks


def day_counts(now=None, root=None) -> dict:
    """What the watch's debug lines of the last 24 hours say: {answers, draws, recovered, unread} — the answers
    without the tool, the draws they were in, those an ask again recovered, the files that could not be read. A draw
    that was refused is counted apart (RFS1, `decision_refusal.day_counts`), never here."""
    out = {"answers": 0, "draws": 0, "recovered": 0, "unread": 0}
    for asks in day_asks(now, root):
        if asks is None:
            out["unread"] += 1
            continue
        try:
            entries = [e for e in asks if e["without_tool"] and not e.get("refusal")]
            answers_n = sum(len(e["without_tool"]) for e in entries)
            recovered = sum(1 for e in entries if e["recovered"] is True)
        except (TypeError, KeyError, AttributeError):
            continue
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
    from glorfindel import decision_refusal
    print(status_line(day_counts()))
    print(decision_refusal.status_line(decision_refusal.day_counts()))
