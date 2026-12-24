"""One way to ask a model for a tool call, across models that accept a forced choice or not.

Glorfindel forces its decision tool (`tool_choice` naming it). Some models refuse that:
claude-sonnet-5-5 answers « tool_choice: type "tool" and "any" are not supported for this
model » (measured 19/10) — every decision then failed before the model saw the signal. On
that refusal the call is retried once with `tool_choice="auto"`, and the model remembered.
A model that then answers without the tool gives no decision: Glorfindel's caller asks it
again, twice at most (NTC1, glorfindel/decision_call.py; an answer the provider refused is not
asked again but to a fallback model, once — RFS1), then the defensive parse
(`agent._parse_decision`) makes it an escalation, never an action. A model that accepts the
forced choice (claude-sonnet-4-6, the default until 19/10) is called exactly as before.

A `temperature` (D-1) is sent the same way: as asked, and dropped once for good on a model
that refuses it. claude-sonnet-5-5 answers « `temperature` is deprecated for this model. »
to 0 and accepts only its default (measured 26/10); claude-sonnet-4-6 accepts 0. On such a
model the draw cannot be fixed — `temperature_refused` says so, and the caller writes it.

A process that bounds what its calls cost sets a guard (`set_guard`, PRT2: Glorfindel's watch, its
breaker in dollars, glorfindel/model_budget.py): `guard.before(model)` is asked before each call and
raises when the call is refused — never made —; `guard.after(token, litellm, response, exc)` counts it
once it returned or failed. No guard (Annatar's planner, the harness, `glorfindel respond` by hand): the
call as before — and, for Annatar's planner alone (a tool of `model_spend.PLANNER_TOOLS`), a line in its
own journal once it returned or failed (PRT3b, eregion_core/model_spend.py), which the watch counts in the
exercises' envelope.

A call made for an exercise outside any decision — the report of a campaign pulled from the exercise
channel (analysis/hosted_report.py) — is made under `exercise_charge(<campaign>)` (SEC-L): the guard
reads `charge()` and counts it in the exercises' envelope, never the real's. A guard that refuses a call
raises a `Refused` (glorfindel/model_budget.py's derives from it): the caller can tell a call refused —
never made, nothing spent — from a call that failed.
"""
from __future__ import annotations

import contextlib
import contextvars

from eregion_core import model_spend

_AUTO_TOOL_CHOICE: set[str] = set()
_NO_TEMPERATURE: set[str] = set()
_GUARD = None
# SEC-L: the exercise a call outside any decision is made for (its campaign), or None — read by the guard.
_CHARGE: contextvars.ContextVar = contextvars.ContextVar("eregion_llm_charge", default=None)


class Refused(Exception):
    """A call a guard refused: never made, nothing spent."""


@contextlib.contextmanager
def exercise_charge(label: str):
    """The calls made inside, outside any decision, are the exercise `label`'s (a campaign): its envelope."""
    token = _CHARGE.set(str(label or "?")[:120])
    try:
        yield
    finally:
        _CHARGE.reset(token)


def charge() -> str | None:
    """The exercise the calls of this context are charged to (`exercise_charge`), or None."""
    return _CHARGE.get()


def set_guard(guard):
    """The guard of every call of this process from now on (None: none); the previous one returned."""
    global _GUARD
    previous, _GUARD = _GUARD, guard
    return previous


def _refuses_forced_choice(exc: Exception) -> bool:
    """A forced choice refused: the provider's « tool_choice … not supported », or LiteLLM 1.114.2's own check,
    before any request — « claude-sonnet-5-5 does not support forced tool use (tool_choice='required' or a named
    tool) … » (DEP7: read by its words, not by the name of its class)."""
    msg = str(exc).lower()
    return "tool_choice" in msg and any(w in msg for w in ("not supported", "unsupported", "does not support"))


def _refuses_temperature(exc: Exception) -> bool:
    """Anthropic: « `temperature` is deprecated for this model. »; OpenAI's reasoning models:
    « Unsupported value: 'temperature' does not support 0 … »; LiteLLM's own check:
    « … does not support parameters: ['temperature'] »."""
    msg = str(exc).lower()
    return "temperature" in msg and any(
        w in msg for w in ("deprecated", "not supported", "unsupported", "does not support"))


def temperature_refused(model: str) -> bool:
    """True once `model` has refused a temperature in this process: its draws are the
    provider's default sampling, not the temperature asked."""
    return str(model) in _NO_TEMPERATURE


def _complete(litellm, tool_name: str, **kwargs):
    model = str(kwargs.get("model", ""))
    if model not in _AUTO_TOOL_CHOICE:
        try:
            return litellm.completion(
                tool_choice={"type": "function", "function": {"name": tool_name}}, **kwargs)
        except Exception as exc:
            if not _refuses_forced_choice(exc):
                raise
            _AUTO_TOOL_CHOICE.add(model)
    return litellm.completion(tool_choice="auto", **kwargs)


def completion_with_tool(litellm, tool_name: str, *, temperature: float | None = None, **kwargs):
    guard = _GUARD
    if guard is None and tool_name not in model_spend.PLANNER_TOOLS:
        return _completion(litellm, tool_name, temperature=temperature, **kwargs)
    if guard is None:                     # PRT3b: Annatar's planner, journaled for the watch to count
        return _journaled(litellm, tool_name, temperature=temperature, **kwargs)
    token = guard.before(str(kwargs.get("model", "")))     # PRT2: refused, it raises — never made
    try:
        response = _completion(litellm, tool_name, temperature=temperature, **kwargs)
    except BaseException as exc:
        guard.after(token, litellm, None, exc)
        raise
    guard.after(token, litellm, response, None)
    return response


def _journaled(litellm, tool_name: str, *, temperature: float | None = None, **kwargs):
    model, base = str(kwargs.get("model", "")), str(kwargs.get("base_url") or "")     # MBC3: where it was sent
    try:
        response = _completion(litellm, tool_name, temperature=temperature, **kwargs)
    except BaseException as exc:
        model_spend.record_unguarded(litellm, tool_name, model, None, exc, base_url=base)
        raise
    model_spend.record_unguarded(litellm, tool_name, model, response, None, base_url=base)
    return response


def _completion(litellm, tool_name: str, *, temperature: float | None = None, **kwargs):
    # litellm prints a « Give Feedback / Get Help » banner on every refused call: the expected
    # refusal of a forced choice read as an error in the logs (and in imladris-status).
    litellm.suppress_debug_info = True
    model = str(kwargs.get("model", ""))
    if temperature is not None and model not in _NO_TEMPERATURE:
        try:
            return _complete(litellm, tool_name, temperature=temperature, **kwargs)
        except Exception as exc:
            if not _refuses_temperature(exc):
                raise
            _NO_TEMPERATURE.add(model)
    return _complete(litellm, tool_name, **kwargs)
