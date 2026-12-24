"""MBC3 (#1863): a price of 0 $ believed for a local model alone; the option « local model » (N calls a day); the
line at the watch's start (its model, local or not, the price read and its source). No LiteLLM: fakes alone, no
network, no call to a model (glorfindel/model_price.py, eregion_core/models.py)."""
from __future__ import annotations

import socket
import sys
import threading
from unittest.mock import MagicMock

import pytest

from eregion_core import model_spend, models
from glorfindel import decision_queue as dq
from glorfindel import model_budget as mb
from glorfindel import model_price

from .test_model_budget import _call, _ledger, _LiteLLM

_OPTION = model_price.LOCAL_CALLS_ENV


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for name in (models.BASE_URL, _OPTION, "GLORFINDEL_MODEL_REAL_USD_PER_DAY", "GLORFINDEL_MODEL_UNKNOWN_CALL_USD",
                 "GLORFINDEL_LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    dq._SEEN.clear()
    yield
    dq._SEEN.clear()


class _Map:
    """A fake LiteLLM for the start line: prices a million tokens in and out per model, raises for one unmapped."""

    def __init__(self, rates: dict) -> None:
        self.rates = rates

    def cost_per_token(self, model="", prompt_tokens=0, completion_tokens=0):
        if model not in self.rates:
            raise ValueError("model not mapped")
        inp, out = self.rates[model]
        return inp * prompt_tokens / 1e6, out * completion_tokens / 1e6


# ── a local model, decided once (eregion_core.models.is_local) ─────────────────────────────────

@pytest.mark.parametrize("model,base", [
    ("ollama/llama3", ""), ("ollama_chat/qwen3", ""), ("ollama/llama3", "https://api.example.com"),
    ("openai/served", "http://localhost:8000/v1"), ("openai/served", "http://host.docker.internal:11434"),
    ("openai/served", "http://127.0.0.1:8000"), ("openai/served", "http://[::1]:8000/v1"),
    ("openai/served", "http://10.0.0.5:8000"), ("openai/served", "http://172.16.3.4"),
    ("openai/served", "http://172.31.255.1"), ("openai/served", "http://192.168.1.20:8080"),
    ("openai/served", "http://[fd00::12]:8000"), ("openai/served", "http://[fe80::1]"),
    ("openai/served", "http://169.254.10.10"), ("openai/served", "http://[::ffff:10.0.0.1]"),
    ("openai/served", "10.0.0.5:8000"), ("openai/served", "LOCALHOST:11434"), ("openai/served", "localhost."),
])
def test_a_local_model(model, base):
    assert models.is_local(model, base)


@pytest.mark.parametrize("model,base", [
    ("anthropic/claude-sonnet-5-5", ""), ("openai/served", ""), ("hosted_vllm/served", ""),
    ("openai/served", "https://api.example.com/v1"), ("openai/served", "http://203.0.113.7:8000"),
    ("openai/served", "http://172.32.0.1"), ("openai/served", "http://[2001:db8::1]"),
    ("openai/served", "http://llm.internal.example:8000"), ("openai/served", "http://[::ffff:203.0.113.7]"),
    ("openai/served", "http://[not-an-ip"), ("openai/served", "   "), ("ollama-like/x", ""),
    ("my-ollama/x", "http://example.com"),
])
def test_not_a_local_model(model, base):
    """Anything else — a public address, a DNS name (never looked up), an address that does not read — is not."""
    assert not models.is_local(model, base)


def test_a_name_is_never_looked_up(monkeypatch):
    def _no(*a, **k):
        raise AssertionError("a DNS lookup")
    monkeypatch.setattr(socket, "getaddrinfo", _no)
    monkeypatch.setattr(socket, "gethostbyname", _no)
    assert not models.is_local("openai/served", "http://llm.internal.example:8000")


# ── a price of 0 $: believed for a local model alone (M5591) ──────────────────────────────────

def test_a_zero_outside_a_local_model_is_unknown(monkeypatch):
    """M5591: LiteLLM's shipped map prices 0 a model it lists without a price — unknown, never 0."""
    fake = _LiteLLM(cost=0.0)
    assert mb.price(fake, {}, "anthropic/claude-sonnet-5-5") is None
    assert mb.price(fake, {}, "openai/served", base_url="https://api.example.com") is None
    monkeypatch.setenv(models.BASE_URL, "http://203.0.113.7:8000")
    assert mb.price(fake, {}, "openai/served") is None


def test_a_zero_of_a_local_model_stays_zero(monkeypatch):
    fake = _LiteLLM(cost=0.0)
    assert mb.price(fake, {}, "ollama/llama3") == 0.0
    assert mb.price(fake, {}, "ollama_chat/qwen3") == 0.0
    assert mb.price(fake, {}, "openai/served", base_url="http://192.168.1.20:8000") == 0.0
    monkeypatch.setenv(models.BASE_URL, "http://host.docker.internal:8000/v1")
    assert mb.price(fake, {}, "openai/served") == 0.0
    assert mb.price(_LiteLLM(cost=0.02), {}, "anthropic/claude-sonnet-5-5") == pytest.approx(0.02)


def test_a_local_model_litellm_cannot_price_counts_zero(monkeypatch):
    """r1 (measured on LiteLLM 1.100.4): `completion_cost` raises for ollama_chat/llama3 and for openai/<x> at
    http://localhost:8000 — for a local model, 0 as a 0 read; for any other, unknown. A price above 0 read for a
    local model stays that price."""
    raising = _LiteLLM(cost=None)
    assert mb.price(raising, {}, "ollama_chat/llama3") == 0.0
    assert mb.price(raising, {}, "openai/served", base_url="http://localhost:8000") == 0.0
    monkeypatch.setenv(models.BASE_URL, "http://localhost:8000/v1")
    assert mb.price(raising, {}, "openai/served") == 0.0
    assert mb.price(raising, {}, "openai/served", base_url="https://api.example.com") is None
    assert mb.price(raising, {}, "hosted_vllm/served", base_url="") is None
    assert mb.price(_LiteLLM(cost=0.004), {}, "ollama_chat/llama3") == pytest.approx(0.004)
    response = {"usage": {"prompt_tokens": 10, "completion_tokens": 2}}
    assert model_spend.cost(raising, response, "ollama_chat/llama3") == 0.0
    assert model_spend.cost(raising, response, "openai/served", base_url="http://localhost:8000") == 0.0
    assert model_spend.cost(raising, response, "anthropic/claude-opus-5-5") is None


def test_the_ledger_keeps_a_local_model_litellm_cannot_price_at_zero(tmp_path, monkeypatch):
    """r1: a hundred calls of a vLLM at localhost that LiteLLM cannot price — never a breaker tripped at ~100 calls
    on a spend that never was (the ceiling per minute bounds them)."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.10")
    monkeypatch.setenv(models.BASE_URL, "http://localhost:8000/v1")
    ledger = _ledger(tmp_path)
    for _ in range(5):
        _call(_LiteLLM(cost=None))
    assert ledger._state["spent"]["real"] == 0.0 and not ledger._state["unknown"].get("real")


def test_the_ledger_counts_a_zero_outside_a_local_model_at_the_unknown(tmp_path, monkeypatch):
    """M5591: two calls priced 0 by a model that is not local exhaust a real of 0.10 $ — the breaker is not blind."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.10")
    ledger = _ledger(tmp_path)
    _call(_LiteLLM(cost=0.0))
    _call(_LiteLLM(cost=0.0))
    assert ledger._state["spent"]["real"] == pytest.approx(2 * mb.UNKNOWN_USD)
    assert ledger._state["unknown"]["real"] == 2
    fake = _LiteLLM(cost=0.0)
    with pytest.raises(mb.Refused):
        _call(fake)
    assert fake.calls == 0


def test_the_ledger_keeps_a_local_zero(tmp_path, monkeypatch):
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.10")
    monkeypatch.setenv(models.BASE_URL, "http://127.0.0.1:11434")
    ledger = _ledger(tmp_path)
    for _ in range(5):
        _call(_LiteLLM(cost=0.0))
    assert ledger._state["spent"]["real"] == 0.0


def test_the_planner_s_journal_and_the_harness_take_the_same_rule():
    """model_spend (the planner's line) and the harness (HRN2's ceiling): a 0 outside a local model is unknown."""
    from scripts import harness_meter
    fake = _LiteLLM(cost=0.0)
    response = {"usage": {"prompt_tokens": 10, "completion_tokens": 2}}
    assert model_spend.cost(fake, response, "anthropic/claude-opus-5-5") is None
    assert model_spend.cost(fake, response, "openai/served", base_url="http://10.1.2.3:8000") == 0.0
    assert model_spend.cost(fake, response, "ollama/llama3") == 0.0
    assert harness_meter.litellm_cost(fake, response, "anthropic/claude-sonnet-5-5", base_url="") is None
    assert harness_meter.litellm_cost(fake, response, "ollama_chat/qwen3", base_url="") == 0.0
    assert harness_meter.litellm_cost(fake, response, "openai/served", base_url="http://localhost:8000") == 0.0


def test_the_planner_s_line_reads_the_call_s_address(tmp_path):
    fake = _LiteLLM(cost=0.0)
    response = {"usage": {"prompt_tokens": 10, "completion_tokens": 2}}
    tool = next(iter(model_spend.PLANNER_TOOLS))
    model_spend.record_unguarded(fake, tool, "openai/served", response, None, clock=lambda: mb.time.time(),
                                 root=tmp_path, base_url="http://192.168.0.9:8000")
    model_spend.record_unguarded(fake, tool, "openai/served", response, None, clock=lambda: mb.time.time(),
                                 root=tmp_path, base_url="https://api.example.com")
    lines = [line for f in sorted(model_spend.planner_dir(tmp_path).glob("*")) for line in f.read_text().splitlines()]
    assert '"usd": 0.0' in lines[0] and '"usd": null' in lines[1]


# ── the option « local model »: N calls a day (M5593) ─────────────────────────────────────────

@pytest.mark.parametrize("raw", ["abc", "0", "-3", "inf", "nan", "2.5", "1e3", "four", "1000000001", "1" + "0" * 309])
def test_a_malformed_option_is_off_and_said(raw):
    """M5593: malformed, 0 or less, not a whole number — off, with a reason; never a bound of 0, never none."""
    calls, why = model_price.local_calls({_OPTION: raw})
    assert calls is None and _OPTION in why and "off" in why


def test_the_option_unset_is_off_in_silence():
    assert model_price.local_calls({}) == (None, "")
    assert model_price.local_calls({_OPTION: "  "}) == (None, "")
    assert model_price.local_calls({_OPTION: " 40 "}) == (40, "")
    assert model_price.local_calls({_OPTION: str(model_price.LOCAL_CALLS_MAX)}) == (model_price.LOCAL_CALLS_MAX, "")


def test_the_option_bounds_the_calls_a_day(tmp_path, monkeypatch):
    """M5593: N=4 — four calls pass, whatever LiteLLM prices them (0, unknown, 1 $), the fifth is refused."""
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0.40")
    monkeypatch.setenv(_OPTION, "4")
    ledger = _ledger(tmp_path)
    assert ledger.per_call == pytest.approx(0.10) and ledger.unknown_usd == pytest.approx(0.10)
    for cost in (0.0, None, 1.0, 0.0):
        _call(_LiteLLM(cost=cost))
    assert ledger._state["spent"]["real"] == pytest.approx(0.40)
    fake = _LiteLLM(cost=0.0)
    with pytest.raises(mb.Refused):
        _call(fake)
    assert fake.calls == 0
    line, loud = ledger.price_said("openai/served", _Map({}))
    assert "local model: 4 calls a day" in line and "$0.1000" in line and not loud


@pytest.mark.parametrize("raw", ["abc", "0", "-3", "inf", "1" + "0" * 309])
def test_a_malformed_option_leaves_the_dollars_and_is_said_at_the_start(tmp_path, monkeypatch, raw):
    """r1: a whole number past a float's range (309 digits) — off, said; the start never falls (it raised an
    OverflowError in Ledger.__init__)."""
    monkeypatch.setenv(_OPTION, raw)
    ledger = _ledger(tmp_path)
    assert ledger.local_calls is None and ledger.per_call is None and ledger.unknown_usd == mb.UNKNOWN_USD
    line, loud = ledger.price_said("anthropic/claude-sonnet-5-5", _Map({"anthropic/claude-sonnet-5-5": (3.0, 15.0)}))
    assert loud and f"{_OPTION}" in line and "is off" in line and "counted at this price" in line


def test_the_option_with_a_real_budget_of_nothing_is_off(tmp_path, monkeypatch):
    monkeypatch.setenv("GLORFINDEL_MODEL_REAL_USD_PER_DAY", "0")
    monkeypatch.setenv(_OPTION, "40")
    ledger = _ledger(tmp_path)
    assert ledger.local_calls is None and ledger.per_call is None and "the real budget at $0" in ledger.local_off


def test_the_option_leaves_the_planner_s_unknown_at_its_price(tmp_path, monkeypatch):
    """M5598 (r1): under the option, the watch's own calls count the real / N; a line of Annatar's planner of a price
    unknown (`usd: null` — another model, billed) keeps the price of the unknown configured, never $0.0005."""
    monkeypatch.setenv(_OPTION, "10000")
    ledger = _ledger(tmp_path)
    assert ledger.per_call == pytest.approx(0.0005) and ledger._unknown_dollars == pytest.approx(mb.UNKNOWN_USD)
    path = model_spend.day_file(tmp_path / "planner", ledger._state["day"])
    model_spend.append(path, model_spend.entry(model_spend.PLANNER, ("exercise",), None, ledger._clock()))
    _call(_LiteLLM(cost=None))
    spent = ledger._state["spent"]
    assert spent["exercise"] == pytest.approx(mb.UNKNOWN_USD) and spent["real"] == pytest.approx(0.0005)


def test_the_option_never_raises_the_ceiling_per_minute(tmp_path, monkeypatch):
    """PRT1 stays whole: the option counts the day, never the calls a minute."""
    before = dq.DecisionGate(clock=lambda: 0.0).per_min
    monkeypatch.setenv(_OPTION, "100000")
    _ledger(tmp_path)
    assert dq.DecisionGate(clock=lambda: 0.0).per_min == before


# ── the line at the start (M5594) ─────────────────────────────────────────────────────────────

_SONNET = "anthropic/claude-sonnet-5-5"


def _said(model, rates, *, base="", calls=None, off="", per_call=None, source=model_price.ONLINE):
    return model_price.said(model, _Map(rates), base=base, calls=calls, off=off, per_call=per_call, real_usd=5.0,
                            unknown_usd=0.05, source=source)


def test_the_start_says_the_price_read_and_its_source():
    line, loud = _said(_SONNET, {_SONNET: (3.0, 15.0)})
    assert line == (f"model price: {_SONNET} (not local) — $3.00/M in, $15.00/M out (LiteLLM's online map): counted "
                    "at this price")
    assert not loud
    line, _ = _said(_SONNET, {_SONNET: (3.0, 15.0)}, source=model_price.SHIPPED)
    assert "(LiteLLM's shipped map)" in line


def test_the_start_says_a_zero_outside_a_local_model_loud():
    """M5594: the shipped map's 0 for a model it lists without a price — said unknown, loud, and why."""
    line, loud = _said(_SONNET, {_SONNET: (0.0, 0.0)}, source=model_price.SHIPPED)
    assert loud
    assert "(not local)" in line and "LiteLLM's shipped map" in line and "online" not in line.split(":")[1]
    assert "each call counted $0.05" in line and "did not load its online map" in line


def test_the_start_says_a_local_model():
    line, loud = _said("ollama/llama3", {"ollama/llama3": (0.0, 0.0)})
    assert "(local)" in line and "local ($0, bounded by the ceiling per minute)" in line and not loud
    line, loud = _said("openai/served", {"openai/served": (0.0, 0.0)}, base="http://10.0.0.5:8000")
    assert "(local)" in line and not loud


def test_the_start_says_a_local_model_litellm_cannot_price():
    """r1: no price LiteLLM knows for a local model — local, $0, and the option named for a bound a day; not loud."""
    for model, base in (("ollama_chat/llama3", ""), ("openai/served", "http://localhost:8000")):
        line, loud = _said(model, {}, base=base)
        assert "(local)" in line and "no price LiteLLM knows" in line and not loud
        assert f"local ($0, bounded by the ceiling per minute) — for a bound a day: {_OPTION}=N" in line
    line, loud = _said("ollama/llama3", {"ollama/llama3": (0.5, 1.0)})
    assert "counted at this price" in line and not loud


def test_the_start_says_a_model_without_a_price():
    line, loud = _said("hosted_vllm/served", {})
    assert loud and "no price LiteLLM knows" in line and "unknown — each call counted $0.05" in line


def test_the_start_says_the_option():
    line, loud = _said("openai/served", {}, calls=40, per_call=0.125)
    assert "local model: 40 calls a day — each counted $0.1250 (the real's $5.00 / 40)" in line and not loud


def test_the_start_says_the_option_on_a_model_priced_loud():
    """r1: the option on a model that is not local and that LiteLLM prices above 0 — calls stand in for dollars
    really spent: said loud. On a local model, or a model without a price, it is not."""
    line, loud = _said(_SONNET, {_SONNET: (2.0, 10.0)}, calls=40, per_call=0.125)
    assert loud and "local model: 40 calls a day" in line and "calls stand in for dollars really spent" in line
    line, loud = _said("ollama/llama3", {"ollama/llama3": (2.0, 10.0)}, calls=40, per_call=0.125)
    assert not loud and "stand in" not in line
    line, loud = _said(_SONNET, {_SONNET: (0.0, 0.0)}, calls=40, per_call=0.125)
    assert not loud


def test_the_map_s_source_is_read_from_litellm_s_record(monkeypatch):
    """M5594: online only when LiteLLM says it loaded its remote map; shipped when it says local."""
    import types
    for said, want in (("remote", model_price.ONLINE), ("local", model_price.SHIPPED), ("?", model_price.UNREAD)):
        module = types.ModuleType("litellm.litellm_core_utils.get_model_cost_map")
        module.get_model_cost_map_source_info = lambda s=said: {"source": s}
        monkeypatch.setitem(sys.modules, "litellm.litellm_core_utils.get_model_cost_map", module)
        assert model_price.map_source() == want


def _source_module(monkeypatch, said: dict):
    import types
    module = types.ModuleType("litellm.litellm_core_utils.get_model_cost_map")
    module.get_model_cost_map_source_info = lambda: dict(said)
    monkeypatch.setitem(sys.modules, "litellm.litellm_core_utils.get_model_cost_map", module)


def test_the_map_s_source_is_read_once_litellm_s_refresh_has_run(monkeypatch):
    """M10004 (DEP7): LiteLLM 1.114.2 installs its shipped map at its import, then its own thread puts the online
    one in its place — the start waits for that thread before it reads the source (and the price): `online`, never
    `shipped` read a moment too early."""
    said = {"source": "local"}
    _source_module(monkeypatch, said)
    go = threading.Event()

    def _refresh():
        go.wait(5)
        said["source"] = "remote"
    thread = threading.Thread(target=_refresh, name=model_price.REFRESH_THREAD, daemon=True)
    thread.start()
    threading.Timer(0.2, go.set).start()
    assert model_price.map_source() == model_price.ONLINE
    assert not thread.is_alive()


def test_a_refresh_still_running_past_the_wait_is_said_loading(monkeypatch):
    """Never longer than its wait: the shipped map said, its online map still loading — the line says so."""
    _source_module(monkeypatch, {"source": "local"})
    hold = threading.Event()
    thread = threading.Thread(target=hold.wait, args=(5,), name=model_price.REFRESH_THREAD, daemon=True)
    thread.start()
    monkeypatch.setattr(model_price, "REFRESH_WAIT_S", 0.05)
    try:
        assert model_price.map_source() == model_price.LOADING
        line, _ = _said(_SONNET, {_SONNET: (2.0, 10.0)}, source=None)
        assert "(LiteLLM's shipped map, its online map still loading): counted at this price" in line
    finally:
        hold.set()
        thread.join(5)
    # No refresh running: the source as LiteLLM says it, at once.
    assert model_price.map_source(wait_s=0.0) == model_price.SHIPPED


def test_the_start_line_makes_no_request(monkeypatch):
    def _no(*a, **k):
        raise AssertionError("a request")
    monkeypatch.setattr(socket.socket, "connect", _no)
    monkeypatch.setattr(socket, "create_connection", _no)
    line, _ = _said(_SONNET, {_SONNET: (3.0, 15.0)}, source=None)
    assert line.startswith(f"model price: {_SONNET} (not local)")


def test_a_rate_that_does_not_read_is_no_price():
    class _Odd:
        def cost_per_token(self, **kw):
            return float("nan"), 1.0
    assert model_price.rates(_Odd(), "x") is None
    assert model_price.rates(_Map({"m": (1.0, 2.0)}), "m") == (1.0, 2.0)


def test_the_price_said_never_breaks_the_start(tmp_path):
    class _Broken:
        def cost_per_token(self, **kw):
            raise RuntimeError("boom")
    ledger = _ledger(tmp_path)
    line, loud = ledger.price_said(_SONNET, _Broken())
    assert loud and "no price LiteLLM knows" in line


def test_the_watch_says_its_price_at_its_start(monkeypatch):
    """The Dispatcher prints the line at its start — a fake LiteLLM in place of the real: no request."""
    from glorfindel.watch.dispatch import Dispatcher
    fake = _Map({_SONNET: (0.0, 0.0)})
    monkeypatch.setitem(sys.modules, "litellm", fake)
    monkeypatch.setenv("GLORFINDEL_LLM_MODEL", _SONNET)
    console = MagicMock()
    Dispatcher(console, threading.Lock(), MagicMock(), dry_run=True, show_signal=lambda s: None,
               show_decision=lambda s, d: None)
    said = [str(c.args[0]) for c in console.print.call_args_list]
    line = next(s for s in said if "model price:" in s)
    assert "[bold yellow]" in line and _SONNET in line and "(not local)" in line
