"""DEP7 (#2171): the harness over several models — each model under its own ceiling, the pass under its total
(scripts/harness_meter.py, Pass), the candidates named in one place (scripts/harness_candidates.py), a model
whose key is missing skipped and said, never the whole pass failed; and, offline, what LiteLLM 1.114.2 knows
of each candidate — its price, its tools, the forced choice and the temperature decide sends.

No call to a model, no network: litellm.completion is a fake that runs LiteLLM's own check of the parameters
(`get_optional_params`, what it raises before any request), on LiteLLM's shipped map of prices — the map the
conftest keeps (LITELLM_LOCAL_MODEL_COST_MAP: no thread of LiteLLM fetches its online map in the tests). In
service, the online map replaces it a second after the import, and differs for five of these models
(docs/raisonnement.md, §7.5): what is measured here is what the shipped map guarantees."""
from __future__ import annotations

import importlib.resources
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
SMOKE = ROOT / "scripts" / "llm_smoke.py"
KEYS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "MISTRAL_API_KEY", "GEMINI_API_KEY")


@pytest.fixture(scope="module")
def smoke():
    spec = importlib.util.spec_from_file_location("llm_smoke_dep7", SMOKE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def hc(smoke):
    return smoke._load_meter("harness_candidates")


@pytest.fixture
def hm(smoke):
    return smoke.hm


def _response(action="snapshot", confidence=0.9):
    args = {"reasoning": f"r — {action}", "confidence": confidence, "action": action, "reversible": True,
            "explanation": "e", "escalate": False, "escalation_reason": "", "suggested_steps": []}
    call = SimpleNamespace(function=SimpleNamespace(arguments=json.dumps(args)))
    used = SimpleNamespace(prompt_tokens=4200, completion_tokens=510, cache_read_input_tokens=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))], usage=used)


def _result(model):
    return {"model": model, "integration": 3, "judgment": 3, "slots": 3, "overconf": 0, "cases": []}


# ── The ceilings: each model's, the pass's ──────────────────────────────────────────────────────

def test_each_model_stops_at_its_own_ceiling_and_the_next_one_plays(hm):
    """M10002: 1 $ each, a pass of 10 $ — the first model stopped at its own 1 $, said so; the second plays."""
    p = hm.Pass(10.0, 1.0, None, 3)
    first = p.budget(100)
    assert first.max_usd == 1.0 and first.within is p.total and p.total.max_usd == 10.0
    for _ in range(2):
        assert first.admit()
        first.settle(0.5)
    assert not first.admit() and first.stopped.startswith("the ceiling of $1.00 reached")
    assert p.reached() == ""
    second = p.budget(100)
    assert second.admit() and second.stopped == ""
    assert p.total.calls == 3 and p.total.known_usd == pytest.approx(1.0)


def test_the_pass_keeps_its_total_and_plays_no_model_more(hm):
    """The pass's 1.5 $ reached inside the second model: it stops, said the pass's; the third is not played."""
    p = hm.Pass(1.5, 1.0, None, 3)
    a = p.budget(100)
    while a.admit():
        a.settle(0.5)
    b = p.budget(100)
    assert b.admit()
    b.settle(0.5)
    assert not b.admit() and b.stopped.startswith("the pass's ceiling — the ceiling of $1.50 reached")
    assert p.reached().startswith("the pass's ceiling — the ceiling of $1.50 reached")


def test_without_a_total_the_pass_is_each_models_ceiling_times_the_models(hm):
    p = hm.Pass(None, 3.0, None, 13)
    b = p.budget(162)
    assert p.max_usd == pytest.approx(39.0) and b.max_usd == 3.0 and b.max_calls == 162
    assert p.total.max_calls == 162 * 13
    # A total below a model's own: the model is held to the total.
    assert hm.Pass(2.0, 3.0, None, 2).budget(10).max_usd == 2.0
    with pytest.raises(ValueError):
        hm.Pass(None, None, None, 2)


def test_an_unknown_cost_is_charged_in_both_ceilings_never_zero(hm):
    p = hm.Pass(4.0, 2.0, 10, 2)
    b = p.budget(999)
    assert b.max_calls == 10
    assert b.admit()
    b.settle(None)
    assert b.unknown == 1 and p.total.unknown == 1
    assert b.charged() == pytest.approx(0.2) and p.total.charged() == pytest.approx(0.2)


def test_an_unknown_cost_weighs_on_the_total_what_it_weighs_on_its_model(hm):
    """M10015: a total (2 $) below each model's ceiling × the models (3 × 3 $): a call of unknown cost is charged to
    the total its model's share (2 $ / 10 calls), never the total's smaller one (2 $ / 30) — the first model's ten
    unpriced calls reach the total, no model more is played."""
    p = hm.Pass(2.0, 3.0, 10, 3)
    first = p.budget(999)
    assert first.per_unknown == pytest.approx(0.2) and p.total.per_unknown == pytest.approx(0.2)
    while first.admit():
        first.settle(None)
    assert first.calls == 10 and p.total.charged() == pytest.approx(2.0)
    assert p.reached().startswith("the pass's ceiling — the ceiling of $2.00 reached")


def test_the_pass_s_bound_of_calls_is_the_widest_of_its_models(hm):
    """RFS1's bound differs by model (twice with a fallback after a refusal): a narrow model played first does not cut
    the next one at the pass's total."""
    p = hm.Pass(None, 3.0, None, 2)
    narrow, wide = p.budget(162), p.budget(324)
    assert (narrow.max_calls, wide.max_calls, p.total.max_calls) == (162, 324, 648)
    p.budget(162)
    assert p.total.max_calls == 648


def test_one_model_keeps_hrn2s_single_ceiling(hm):
    """The probe of Imladris and the attestation's refresh: one model, --max-usd alone — one Budget, as before."""
    b = hm.Pass(3.0, None, None, 1).budget(162)
    assert b.within is None and (b.max_usd, b.max_calls) == (3.0, 162)


def test_the_harness_stops_each_model_at_its_ceiling_and_the_pass_at_its_total(smoke, monkeypatch, tmp_path, capsys):
    """The real decide, 0.50 $ a call (a snapshot: no confirming draws), three models, 1 $ each, a pass of
    1.5 $: the first stopped at its own after two calls, the second at the pass's after one, the third not
    played — each said, the models played compared, --json written, exit 3."""
    monkeypatch.setattr("litellm.completion", lambda **kw: _response("snapshot", 0.9))
    monkeypatch.setattr("litellm.completion_cost", lambda completion_response, model: 0.5)
    monkeypatch.setattr(smoke, "_launchable_ttps", lambda: set())
    monkeypatch.delenv("GLORFINDEL_DECISION_DRAWS", raising=False)
    out = tmp_path / "run.json"
    models = "anthropic/claude-a,anthropic/claude-b,anthropic/claude-c"
    monkeypatch.setattr(sys, "argv", ["llm_smoke.py", "--models", models, "--runs", "3", "--max-usd", "1.5",
                                      "--max-usd-per-model", "1", "--json", str(out)])
    assert smoke.main() == 3
    a, b = json.loads(out.read_text())["models"]
    assert (a["model"], a["budget"]["calls"]) == ("anthropic/claude-a", 2)
    assert a["stopped"].startswith("the ceiling of $1.00 reached")
    assert (b["model"], b["budget"]["calls"]) == ("anthropic/claude-b", 1)
    assert b["stopped"].startswith("the pass's ceiling — the ceiling of $1.50 reached")
    said = capsys.readouterr().out
    assert "→ anthropic/claude-c: not played — the pass's ceiling" in said
    assert "LEADERBOARD" in said and "(stopped)" in said


# ── The candidates, the keys ─────────────────────────────────────────────────────────────────────

def test_the_candidates_are_named_once_the_reference_first(hc, smoke):
    from eregion_core.models import DEFAULT_LLM_MODEL
    assert hc.REFERENCE == DEFAULT_LLM_MODEL
    assert len(hc.CANDIDATES) == 12 and len(set(hc.CANDIDATES)) == 12
    assert not set(hc.CITED) & set(hc.CANDIDATES) and hc.REFERENCE not in hc.CANDIDATES
    assert hc.expand(["ollama/x", hc.TOKEN, hc.CANDIDATES[0]]) == ["ollama/x", hc.REFERENCE, *hc.CANDIDATES]
    assert hc.TOKEN in SMOKE.read_text(encoding="utf-8")   # the token llm_smoke reads, the same


def _keys(monkeypatch, missing=()):
    for k in KEYS:
        if k in missing:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, "test-not-a-key")


def test_a_candidate_without_its_key_is_skipped_said_never_the_whole_pass(smoke, hc, monkeypatch, capsys):
    """M10003: GEMINI_API_KEY absent — the four Gemini models skipped, each said; the nine others played."""
    _keys(monkeypatch, missing=("GEMINI_API_KEY",))
    played = []
    monkeypatch.setattr(smoke, "_launchable_ttps", lambda: set())
    monkeypatch.setattr(smoke, "_run_one", lambda model, runs, kinds: played.append(model) or _result(model))
    monkeypatch.setattr(sys, "argv", ["llm_smoke.py", "--models", "candidates", "--runs", "3"])
    assert smoke.main() == 0
    gemini = [m for m in hc.CANDIDATES if m.startswith("gemini/")]
    assert len(gemini) == 4 and played == [m for m in hc.expand([hc.TOKEN]) if m not in gemini]
    said = capsys.readouterr().out
    for m in gemini:
        assert f"→ {m}: skipped — GEMINI_API_KEY absente" in said


@pytest.mark.parametrize("option", ["--pass-out", "--attest", "--reference"])
def test_an_attestation_never_drops_its_model_nor_plays_the_candidates(smoke, monkeypatch, tmp_path, capsys, option):
    """Each of the attestation's three options (H3): a missing key stops everything (exit 2), `candidates` refused
    — before the attestation's own checks, nothing read nor run."""
    _keys(monkeypatch, missing=("ANTHROPIC_API_KEY",))
    monkeypatch.setattr(smoke, "_run_one", lambda *a, **k: pytest.fail("nothing is run"))
    monkeypatch.setattr(smoke, "read_reference", lambda *a, **k: pytest.fail("nothing is read"))
    from eregion_core.models import DEFAULT_LLM_MODEL
    for models in (["--model", DEFAULT_LLM_MODEL], ["--models", "candidates"]):
        monkeypatch.setattr(sys, "argv", ["llm_smoke.py", *models, "--runs", "3", option, str(tmp_path / "p.json")])
        assert smoke.main() == 2
    said = capsys.readouterr().out
    assert "ANTHROPIC_API_KEY absente — nothing run" in said and "never an attestation" in said
    # No model left to play: nothing run either.
    monkeypatch.setattr(sys, "argv", ["llm_smoke.py", "--models", "anthropic/claude-a", "--runs", "1"])
    assert smoke.main() == 2
    assert "no model left to play" in capsys.readouterr().out


def test_a_local_model_or_an_unknown_provider_is_never_skipped(smoke, monkeypatch):
    _keys(monkeypatch, missing=KEYS)
    monkeypatch.delenv("GLORFINDEL_LLM_BASE_URL", raising=False)
    args = SimpleNamespace(models="ollama/llama3.1,m/a", model="", attest="", pass_out="", reference="")
    assert smoke._models(args) == (["ollama/llama3.1", "m/a"], "")


def test_make_llm_compare_bounds_the_simple_mode(monkeypatch):
    """M10001: the simple mode is never without its ceiling — each model's (3 $ by default, MAX_USD_MODEL), the
    pass's total (MAX_USD) and each model's calls (MAX_CALLS) passed on."""
    if shutil.which("make") is None:
        pytest.skip("make not installed")

    def dry(*args):
        return subprocess.run(["make", "-n", "--no-print-directory", "-C", str(ROOT), "llm-compare", *args],
                              capture_output=True, text=True, timeout=60).stdout
    assert "scripts/llm_smoke.py --models candidates --runs 3 --max-usd-per-model 3\n" in dry("MODELS=candidates")
    out = dry("MODELS=candidates", "MAX_USD=20", "MAX_USD_MODEL=2", "MAX_CALLS=40")
    assert "--max-usd-per-model 2 --max-usd 20 --max-calls 40" in out
    assert "--max-usd-per-model 4" in dry("MODELS=m/a", "ENQUETE=1", "MAX_USD_MODEL=4")
    assert "--max-usd-per-model 4" in dry("MODELS=m/a", "PRECEDENTS=1", "MAX_USD_MODEL=4")


# ── What LiteLLM 1.114.2 knows of each candidate, offline ────────────────────────────────────────

def test_litellm_reads_its_shipped_map_in_the_tests():
    """The conftest's LITELLM_LOCAL_MODEL_COST_MAP: LiteLLM loaded its shipped map, forced, and no thread of its own
    fetches the online one (`litellm-model-cost-map-refresh`, from 1.114.2) — by its native transport, which the
    network guard does not see — nor replaces a test's table a second later: the measure below never moves with
    the day's online map."""
    import threading

    import litellm  # noqa: F401
    from litellm.litellm_core_utils.get_model_cost_map import get_model_cost_map_source_info
    info = get_model_cost_map_source_info()
    assert (info["source"], info["is_env_forced"]) == ("local", True), info
    assert not [t for t in threading.enumerate() if t.name == "litellm-model-cost-map-refresh"]


# $ per million tokens (in, out) on LiteLLM's shipped map; None: unknown — not mapped, or mapped at 0 for a model
# that is not local (MBC3: the harness's ceiling then counts each call a possible overrun). The online map, which
# replaces it in service, read on 22/12 (DEP7's review): claude-sonnet-5-6 2 / 10, claude-opus-5-6 4 / 20,
# mistral-5-flash 0.21 / 0.60, mistral-5-nano 0.105 / 0.30, gpt-6.3-astra 8 / 40 (docs/raisonnement.md, §7.5).
PRICES = {
    "anthropic/claude-sonnet-5-5": (2.0, 10.0),
    "anthropic/claude-sonnet-5-6": None,
    "anthropic/claude-opus-5-6": None,
    "openai/gpt-6.2-sol": (2.0, 10.0),
    "openai/gpt-6.1-terra": (1.0, 5.0),
    "openai/gpt-6-luna": (0.1, 0.5),
    "gemini/gemini-4-neon": (3.0, 15.0),
    "gemini/gemini-4-hydrogen": (1.5, 7.5),
    "gemini/gemini-4-carbon": (4.0, 20.0),
    "gemini/gemma-4-31b-it": None,
    "mistral/mistral-5-flash": None,
    "mistral/mistral-5-nano": None,
    "mistral/mistral-large-4": (0.7, 2.1),
    "openai/gpt-6.3-astra": None,
}
# Not in LiteLLM's map at all: what it knows of them is their provider's parameters only.
UNMAPPED = {"mistral/mistral-5-flash", "mistral/mistral-5-nano"}
# The forced choice refused by LiteLLM itself, before any request: decide falls back to "auto" (llm_call).
NO_FORCED_CHOICE = {"anthropic/claude-sonnet-5-5"}
# temperature=0 refused by LiteLLM itself: decide's draws fall back to the provider's default sampling.
NO_TEMPERATURE = {"anthropic/claude-sonnet-5-5", "openai/gpt-6.2-sol", "openai/gpt-6.1-terra", "openai/gpt-6-luna"}
# tool_choice refused outright, forced or "auto", on the shipped map: unusable by decide as it calls (cited, out of
# the list). The online map of 22/12 accepts its tools and forced choice, refuses temperature 0; and refuses the
# forced choice and temperature 0 of claude-sonnet-5-6 and claude-opus-5-6 (decide's fallback: "auto", no
# temperature).
NO_TOOL_CHOICE = {"openai/gpt-6.3-astra"}


@pytest.fixture
def shipped(monkeypatch):
    """LiteLLM's shipped map of prices, set again whatever map its import loaded — the conftest already keeps the
    online one out (`test_litellm_reads_its_shipped_map_in_the_tests`): the measure does not move with the day's
    map."""
    import litellm
    path = importlib.resources.files("litellm") / "model_prices_and_context_window_backup.json"
    monkeypatch.setattr(litellm, "model_cost", json.loads(path.read_text(encoding="utf-8")))
    litellm.utils._invalidate_model_cost_lowercase_map()
    yield litellm
    litellm.utils._invalidate_model_cost_lowercase_map()


def _all(hc):
    return [hc.REFERENCE, *hc.CANDIDATES, *hc.CITED]


def test_litellm_is_the_version_read(shipped):
    from importlib.metadata import version
    assert version("litellm") == "1.114.2"


def test_each_candidates_price_as_the_harness_counts_it(shipped, hc):
    """get_model_info's base price (a call of decide, ~5 000 tokens, is far under any tier); a 0 for a model
    that is not local, or a model not mapped, is unknown — never 0."""
    from eregion_core.models import is_local
    assert set(PRICES) == set(_all(hc))
    for model in _all(hc):
        try:
            info = shipped.get_model_info(model)
            read = (info.get("input_cost_per_token") or 0.0, info.get("output_cost_per_token") or 0.0)
        except Exception:
            read = None
        known = None if read is None or (read == (0.0, 0.0) and not is_local(model, "")) \
            else tuple(round(x * 1e6, 6) for x in read)
        assert known == PRICES[model], model


def test_each_candidate_takes_tools_and_our_parameters(shipped, hc):
    from litellm.utils import get_supported_openai_params
    for model in _all(hc):
        name, provider, _, _ = shipped.get_llm_provider(model)
        params = set(get_supported_openai_params(model=name, custom_llm_provider=provider) or ())
        want = {"tools", "temperature"} | (set() if model in NO_TOOL_CHOICE else {"tool_choice"})
        assert want <= params, (model, want - params)
        if model in NO_TOOL_CHOICE:
            assert "tool_choice" not in params
        if model in UNMAPPED | set(hc.CITED):
            continue
        assert shipped.supports_function_calling(model=model), model
        assert shipped.get_model_info(model).get("supports_tool_choice"), model
    for model in UNMAPPED:
        with pytest.raises(Exception):
            shipped.get_model_info(model)


def _litellm_checks(shipped, sent):
    """litellm.completion as far as LiteLLM's own check of the parameters — what it raises before any request
    — then a decision; each call's tool_choice and temperature noted in `sent`."""
    from litellm.utils import get_optional_params

    def completion(**kw):
        name, provider, _, _ = shipped.get_llm_provider(kw["model"])
        sent.append((kw.get("tool_choice"), kw.get("temperature")))
        get_optional_params(model=name, custom_llm_provider=provider, tools=kw.get("tools"),
                            tool_choice=kw.get("tool_choice"), temperature=kw.get("temperature"))
        return _response("isolate_vm")
    return completion


def test_decide_calls_each_candidate_its_forced_choice_and_temperature_or_their_fallback(shipped, hc, monkeypatch):
    """The call decide makes (eregion_core.llm_call): the tool forced, temperature 0. A refusal LiteLLM raises
    is read as one by llm_call — the temperature dropped, the choice made "auto" — never a failed decision;
    only a model that refuses tool_choice outright cannot be called so."""
    from eregion_core import llm_call
    tools = [{"type": "function", "function": {"name": "security_decision",
                                               "parameters": {"type": "object", "properties": {}}}}]
    forced = {"type": "function", "function": {"name": "security_decision"}}
    for model in _all(hc):
        monkeypatch.setattr(llm_call, "_AUTO_TOOL_CHOICE", set())
        monkeypatch.setattr(llm_call, "_NO_TEMPERATURE", set())
        sent: list = []
        monkeypatch.setattr(shipped, "completion", _litellm_checks(shipped, sent))
        call = lambda m=model: llm_call.completion_with_tool(shipped, "security_decision", temperature=0,  # noqa: E731
                                                             model=m, messages=[{"role": "user", "content": "s"}],
                                                             tools=tools)
        if model in NO_TOOL_CHOICE:
            with pytest.raises(Exception, match="tool_choice"):
                call()
            continue
        assert call().choices[0].message.tool_calls, model
        last = sent[-1]
        assert last[0] == ("auto" if model in NO_FORCED_CHOICE else forced), (model, sent)
        assert last[1] == (None if model in NO_TEMPERATURE else 0), (model, sent)
        assert llm_call.temperature_refused(model) == (model in NO_TEMPERATURE)
