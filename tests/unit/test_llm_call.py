"""A model that refuses a forced tool choice is asked again with "auto" (19/10).

claude-sonnet-5-5 rejected every decision call: « tool_choice: type "tool" and "any" are not
supported for this model ». A model that accepts the forced choice is called as before.
"""
import pytest

from eregion_core import llm_call


_ANTHROPIC_REFUSAL = 'AnthropicException - tool_choice: type "tool" and "any" are not supported for this model.'
# DEP7 (#2171): LiteLLM 1.114.2's own check, before any request — its words, without the name of its class.
_LITELLM_1_114_2_REFUSAL = ("claude-sonnet-5-5 does not support forced tool use (tool_choice='required' or a named "
                            "tool). Use tool_choice='auto' and tell the model in the prompt when to call the tool, or "
                            "set `litellm.drop_params = True` to downgrade to 'auto' automatically.")


class _Litellm:
    def __init__(self, refuse_forced: bool, error: str = "", refusal: str = _ANTHROPIC_REFUSAL):
        self.refuse_forced, self.error, self.refusal, self.calls = refuse_forced, error, refusal, []

    def completion(self, **kw):
        self.calls.append(kw["tool_choice"])
        if self.error:
            raise RuntimeError(self.error)
        if self.refuse_forced and kw["tool_choice"] != "auto":
            raise RuntimeError(self.refusal)
        return "response"


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch):
    monkeypatch.setattr(llm_call, "_AUTO_TOOL_CHOICE", set())


def test_a_model_that_accepts_the_forced_choice_is_called_as_before():
    lm = _Litellm(refuse_forced=False)
    assert llm_call.completion_with_tool(lm, "security_decision", model="anthropic/claude-sonnet-4-6") == "response"
    assert lm.calls == [{"type": "function", "function": {"name": "security_decision"}}]


def test_a_refusal_is_retried_with_auto_and_remembered():
    lm = _Litellm(refuse_forced=True)
    assert llm_call.completion_with_tool(lm, "security_decision", model="anthropic/claude-sonnet-5-5") == "response"
    assert lm.calls[-1] == "auto" and len(lm.calls) == 2
    llm_call.completion_with_tool(lm, "security_decision", model="anthropic/claude-sonnet-5-5")
    assert lm.calls[-1] == "auto" and len(lm.calls) == 3          # straight to auto next time


def test_any_other_failure_is_not_retried():
    lm = _Litellm(refuse_forced=False, error="rate limit exceeded")
    with pytest.raises(RuntimeError, match="rate limit"):
        llm_call.completion_with_tool(lm, "security_decision", model="m")
    assert len(lm.calls) == 1


def test_litellm_1_114_2_s_own_refusal_is_read_by_its_words():
    """M10012 (DEP7): LiteLLM 1.114.2 refuses the forced choice of claude-sonnet-5-5 itself, before any request;
    its message says « does not support forced tool use (tool_choice=…) » — read as the refusal it is, the choice
    made "auto", even without « UnsupportedParamsError » in the text."""
    assert llm_call._refuses_forced_choice(RuntimeError(_LITELLM_1_114_2_REFUSAL))
    lm = _Litellm(refuse_forced=True, refusal=_LITELLM_1_114_2_REFUSAL)
    assert llm_call.completion_with_tool(lm, "security_decision", model="anthropic/claude-sonnet-5-5") == "response"
    assert lm.calls == [{"type": "function", "function": {"name": "security_decision"}}, "auto"]
