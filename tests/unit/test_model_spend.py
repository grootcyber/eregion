"""PRT3b (#1316): the model's spending journaled, one line per call — the contract between the processes that
share a provider's account on one host (eregion_core/model_spend.py), and the planner's calls journaled by
eregion_core/llm_call.py without a guard.

No model, no Azure: a fake LiteLLM. The journals in tmp (`EREGION_MODEL_SPEND_ROOT`, tests/unit/conftest.py).
"""
from __future__ import annotations

import json
import multiprocessing

from eregion_core import llm_call, model_spend


class _LiteLLM:
    def __init__(self, cost=0.02, raises=None) -> None:
        self.cost, self.raises, self.calls = cost, raises, 0
        self.suppress_debug_info = False

    def completion(self, **kwargs):
        self.calls += 1
        if self.raises is not None:
            raise self.raises
        return {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 3}}

    def completion_cost(self, completion_response=None, model=""):
        if self.cost is None:
            raise ValueError("model not mapped")
        return self.cost


class _Limit(Exception):
    status_code = 429


def _lines(directory) -> list[dict]:
    return [json.loads(line) for f in sorted(directory.glob("*.jsonl")) for line in f.read_text().splitlines()]


def test_a_line_reads_back_and_a_line_out_of_the_two_envelopes_never_does(tmp_path):
    path = tmp_path / "2026-11-18.jsonl"
    model_spend.append(path, model_spend.entry("w1", ("real", "real/rest"), 0.01, 1.0))
    model_spend.append(path, model_spend.entry("w1", ("exercise",), None, 2.0))
    lines = path.read_text().splitlines()
    assert model_spend.parse(lines[0]) == ("w1", ("real", "real/rest"), 0.01)
    assert model_spend.parse(lines[1]) == ("w1", ("exercise",), None)
    for bad in ('{"v": 1, "who": "w", "keys": ["console"], "usd": 0.1}',
                '{"v": 1, "who": "w", "keys": ["real"], "usd": -1}',
                '{"v": 1, "who": "w", "keys": [], "usd": 0.1}',
                '{"v": 2, "who": "w", "keys": ["real"], "usd": 0.1}',
                '{"v": 1, "who": "w", "keys": ["real"], "usd": true}', "{not json"):
        assert model_spend.parse(bad) is None, bad


def test_a_tail_reads_complete_lines_only_and_a_file_replaced_from_its_start(tmp_path):
    path = tmp_path / "j.jsonl"
    tail = model_spend.Tail(path)
    assert tail.read() == ([], False)
    path.write_text('{"a": 1}\n{"b": 2')                 # a line still being written: not read yet
    assert tail.read() == (['{"a": 1}'], True)
    with open(path, "a") as fh:
        fh.write("}\n")
    assert tail.read() == (['{"b": 2}'], True)
    assert tail.read() == ([], True)
    path.unlink()
    path.write_text('{"c": 3}\n')                        # deleted, written again: its start
    assert tail.read() == (['{"c": 3}'], True)


def _write_many(path: str, who: str, n: int) -> None:
    for i in range(n):
        model_spend.append(path, model_spend.entry(who, ("real",), 0.001, float(i)))


def test_two_processes_append_to_one_journal_without_a_line_lost_or_mixed(tmp_path):
    """Two writers on one host, under the lock: every line whole, none lost."""
    path = tmp_path / "shared.jsonl"
    ctx = multiprocessing.get_context("fork")
    procs = [ctx.Process(target=_write_many, args=(str(path), who, 150)) for who in ("w1", "w2")]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
    assert all(p.exitcode == 0 for p in procs)
    parsed = [model_spend.parse(line) for line in path.read_text().splitlines()]
    assert len(parsed) == 300 and None not in parsed
    assert sorted(who for who, _, _ in parsed).count("w1") == 150


def test_the_planner_s_call_is_journaled_in_annatar_s_directory_and_no_other_call_is(tmp_path):
    """The planner's tool (`PLANNER_TOOLS`), without a guard: one line in runs/annatar/model_spend/ at its
    price — the harness' and a session's calls by hand are not journaled."""
    assert llm_call._GUARD is None
    llm_call.completion_with_tool(_LiteLLM(cost=0.02), "campaign_plan", model="example/model")
    llm_call.completion_with_tool(_LiteLLM(cost=0.5), "security_decision", model="example/model")
    lines = _lines(model_spend.planner_dir())
    assert [(r["who"], r["keys"], r["usd"]) for r in lines] == [(model_spend.PLANNER, ["exercise"], 0.02)]
    assert model_spend.planner_dir().parent.name == "annatar"


def test_the_planner_s_failed_call_is_journaled_unknown_and_its_429_at_zero(tmp_path):
    for raises in (RuntimeError("boom"), _Limit("rate limit")):
        try:
            llm_call.completion_with_tool(_LiteLLM(raises=raises), "campaign_plan", model="example/model")
        except Exception:
            pass
    assert [r["usd"] for r in _lines(model_spend.planner_dir())] == [None, 0.0]


def test_the_planner_s_journal_never_breaks_its_call(tmp_path, monkeypatch):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x")
    monkeypatch.setenv(model_spend.ROOT_ENV, str(blocker))
    response = llm_call.completion_with_tool(_LiteLLM(), "campaign_plan", model="example/model")
    assert response["usage"]["prompt_tokens"] == 12


def test_old_journals_are_pruned_and_today_s_kept(tmp_path):
    for day in ("2026-11-01", "2026-11-17", "2026-11-18"):
        (tmp_path / f"{day}.jsonl").write_text("")
    model_spend.prune(tmp_path, "2026-11-18")
    assert sorted(f.stem for f in tmp_path.glob("*.jsonl")) == ["2026-11-17", "2026-11-18"]
