"""Planner — deterministic kill-chain composition. No LLM call in tests."""

from annatar.campaign.catalog import load_catalog, tactic_rank
from annatar.campaign.planner import plan_campaign
from eregion_core.experiment import is_ready


def test_deterministic_plan_orders_by_killchain():
    plan = plan_campaign(use_llm=False, max_scenarios=10)
    ttps = [t.ttp for t in plan.techniques]
    # only ready techniques (is_ready: implemented or proven, STM1 ; SPV1 turned one proven)
    cat = load_catalog()
    impl = {k for k, v in cat.items() if is_ready(v.get("status"))}
    assert set(ttps) <= impl
    # ordered by canonical tactic rank (non-decreasing)
    ranks = [tactic_rank(t.tactic) for t in plan.techniques]
    assert ranks == sorted(ranks)


def test_plan_respects_max_scenarios():
    plan = plan_campaign(use_llm=False, max_scenarios=2)
    assert len(plan.techniques) == 2


def test_plan_zero_budget_empty():
    plan = plan_campaign(use_llm=False, max_scenarios=0)
    assert plan.techniques == []


def test_impact_comes_after_credential_access():
    # T1486 (impact) must sort after T1110.001 (credential-access) in a full plan
    plan = plan_campaign(use_llm=False, max_scenarios=10)
    ttps = [t.ttp for t in plan.techniques]
    if "T1486" in ttps and "T1110.001" in ttps:
        assert ttps.index("T1110.001") < ttps.index("T1486")


def test_the_planner_s_tool_is_the_one_the_spend_journal_names():
    """PRT3b (#1316): the planner's call, without a guard, is journaled for the watch to count in the exercises'
    envelope by its tool's name (eregion_core/model_spend.py, `PLANNER_TOOLS`): renamed here, it would go
    uncounted."""
    from annatar.campaign.planner import _PLAN_TOOL
    from eregion_core.model_spend import PLANNER_TOOLS
    assert _PLAN_TOOL["function"]["name"] in PLANNER_TOOLS
