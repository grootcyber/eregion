"""V31 (#889): the control-plane executor, hardened. No process, no cloud, no model.

- the subprocess inherits a CLOSED list of names (PATH, the locale, the CA bundle, TMPDIR) plus
  the run's identity, on both paths — never the model key, the channels, the watch key;
- only a ready catalog entry (``implemented`` or ``proven``) runs; a ``planned`` one is refused,
  and the dry run says so;
- the resource group path is built from a GUID subscription and a valid group name only
  (``eregion_core.inscription.group_path``), before any read;
- the target is the subscription the subprocess acts on (STS1: the dedicated one, the whole of it,
  no tag read); a scenario naming another, or a resource group, is refused before any phase;
- neither the campaign synthesizer nor the scheduled drill takes a Stratus technique.

The Makefile side (the detonator gets a filtered file, never all of orodruin.env) is in
tests/unit/test_makefile_orodruin_run.py.
"""
from __future__ import annotations

import pytest

from annatar.campaign.catalog import load_catalog
from annatar.campaign.scope import Scope
from annatar.campaign.synthesizer import synthesize
from annatar.engines.stratus import StratusError, allowed_techniques, describe, resolve
from annatar.runner.engine import Engine
from eregion_core import exercise_runner as er
from eregion_core.drill import eligible
from eregion_core.exercise_plan import Experiment
from eregion_core.inscription import GROUP_NAME_RULE, group_path

from .test_annatar_stratus import (
    DEDICATED_SUB,
    DIR_ENV,
    TID,
    _catalog,
    _dir_executor,
    _executor,
    _fake_binary,
    _fake_executor,
    _federate,
    _on_dedicated,
    _scenario,
    _session,
    _stratus_dir,
)

OTHER_SUB = "55555555-5555-5555-5555-555555555555"

# What an Orodruin's environment carries and the subprocess must never see.
_NEVER = {"ANTHROPIC_API_KEY": "sk-model", "OPENAI_API_KEY": "sk-other",
          "EREGION_WATCH_KEY": "watch-key", "EREGION_EXERCISE_CHANNEL": "https://channel.invalid",
          "EREGION_WATCH_CHANNEL": "https://watch.invalid", "EREGION_OPERATOR_OBJECT_ID": "oid",
          "EREGION_INHERITED_PROBE": "not-handed"}


def _leaky_env(monkeypatch):
    for k, v in _NEVER.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("LANG", "C.UTF-8")


# ── 1. A closed list of inherited names, on both paths ─────────────────────────────────

def test_the_control_plane_subprocess_never_inherits_the_model_key(tmp_path, monkeypatch):
    _leaky_env(monkeypatch)
    _federate(monkeypatch)
    env = _executor(tmp_path, dry_run=True)._env()
    assert not set(_NEVER) & set(env), set(_NEVER) & set(env)
    assert env["PATH"] == "/usr/bin:/bin" and env["LANG"] == "C.UTF-8"
    assert env["ARM_SUBSCRIPTION_ID"] == DEDICATED_SUB   # the identity is layered on the list


def test_the_directory_subprocess_never_inherits_the_model_key(tmp_path, monkeypatch):
    _leaky_env(monkeypatch)
    for k, v in DIR_ENV.items():
        monkeypatch.setenv(k, v)
    env = _dir_executor(tmp_path, dry_run=True)._env()
    assert not set(_NEVER) & set(env), set(_NEVER) & set(env)
    assert env["PATH"] == "/usr/bin:/bin"
    assert env["AZURE_CLIENT_SECRET"] == "a-secret"   # its credential, and only that


# ── 3. Only a ready entry runs; the dry run says the status ────────────────────────────

def test_a_planned_entry_is_off_the_allow_list_and_refused(tmp_path):
    planned = _catalog(status="planned")
    assert TID not in allowed_techniques(planned)
    assert TID in allowed_techniques(_catalog(status="proven"))
    binary, digest = _fake_binary(tmp_path)
    with pytest.raises(StratusError, match="has status 'planned' in the catalog"):
        resolve(TID, binary_path=binary, stratus_dir=_stratus_dir(tmp_path, digest),
                catalog=planned)


def test_describe_says_the_status_and_the_refusal():
    info = describe(TID, catalog=_catalog(status="planned"))
    assert info["status"] == "planned" and "only an 'implemented' or 'proven'" in info["refused"]
    info = describe(TID, catalog=_catalog())
    assert info["status"] == "implemented" and info["refused"] == ""


def test_the_dry_run_warns_on_a_planned_entry(tmp_path, monkeypatch, capsys):
    import annatar.campaign.catalog as cat
    monkeypatch.setattr(cat, "load_catalog", lambda *a, **k: _catalog(status="planned"))
    _on_dedicated(monkeypatch)
    Engine(dry_run=True)._dry_run_display(_scenario())
    out = capsys.readouterr().out
    assert "status  : planned" in out and "status refused:" in out
    assert "subscription refused" not in out


def test_the_dry_run_warns_on_a_subscription_mismatch(monkeypatch, capsys):
    _on_dedicated(monkeypatch)
    monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", OTHER_SUB)
    Engine(dry_run=True)._dry_run_display(
        _scenario(target={"type": "azure_control_plane", "subscription_id": DEDICATED_SUB}))
    out = capsys.readouterr().out
    assert "status  : implemented" in out and "subscription refused:" in out


# ── 5. The group path: a GUID subscription and a valid group name ──────────────────────

@pytest.mark.parametrize("rg", ["rg-celebrimbor", "a", "A.b_c-(d)", "x" * 90])
def test_group_path_accepts_a_valid_name(rg):
    assert group_path(DEDICATED_SUB, rg) == f"/subscriptions/{DEDICATED_SUB}/resourceGroups/{rg}"


@pytest.mark.parametrize("rg", ["x" * 91, "", "rg/other", "rg/../x", "..", "rg?api-version=1",
                                "rg.", "rg#x", "rg celebrimbor", "rg%2Fx", None])
def test_group_path_refuses_an_invalid_name(rg):
    with pytest.raises(ValueError) as e:
        group_path(DEDICATED_SUB, rg)
    assert str(e.value).startswith(GROUP_NAME_RULE + "; ")
    assert str(e.value).endswith("is not one — no resource group path is built from it")


def test_group_path_says_the_exact_rule():
    assert GROUP_NAME_RULE == ("a resource group name is 1 to 90 characters among ASCII letters, "
                               "digits, '.', '_', '-', '(' and ')', and does not end with '.'")


@pytest.mark.parametrize("sub", ["sub-123", "", "../x", f"{DEDICATED_SUB}/x", None])
def test_group_path_refuses_a_subscription_that_is_not_a_guid(sub):
    with pytest.raises(ValueError, match="is not a GUID"):
        group_path(sub, "rg-celebrimbor")


def test_the_exercise_runner_refuses_a_bad_group_before_any_read(monkeypatch):
    reads: list = []
    monkeypatch.setattr(er, "_arm_get", lambda path, api: reads.append(path) or {})
    bad = f"/subscriptions/{DEDICATED_SUB}/resourceGroups/rg?x=1/providers/Microsoft.Compute/virtualMachines/vm"
    with pytest.raises(ValueError, match="resource group name"):
        er.read_target(bad)
    assert reads == []
    good = f"/subscriptions/{DEDICATED_SUB}/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm"
    er.read_target(good)
    assert reads[0] == f"/subscriptions/{DEDICATED_SUB}/resourceGroups/rg-celebrimbor"


def test_the_engine_refuses_a_bad_group_name(tmp_path, monkeypatch):
    """STS1: a control-plane scenario names no group at all — a bad one is refused with the rest."""
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    fake, r, calls = _fake_executor(tmp_path)
    sc = _scenario(target={"type": "azure_subscription", "resource_group": "rg/../other",
                           "subscription_id": DEDICATED_SUB})
    out = Engine()._run_stratus(sc, "20260101T000040Z", _session(tmp_path), r, executor=fake)
    assert out.refused and "names no resource group" in out.error and calls == []


# ── 6. The target's subscription is the one the subprocess acts on ─────────────────────

def test_the_engine_refuses_a_target_outside_the_dedicated_subscription(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", OTHER_SUB)
    fake, r, calls = _fake_executor(tmp_path)
    sc = _scenario(target={"type": "azure_control_plane", "subscription_id": DEDICATED_SUB})
    out = Engine()._run_stratus(sc, "20260101T000041Z", _session(tmp_path), r, executor=fake)
    assert out.refused and "not the dedicated Stratus subscription" in out.error
    assert calls == []


def test_the_engine_refuses_without_a_dedicated_subscription(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION")
    fake, r, calls = _fake_executor(tmp_path)
    out = Engine()._run_stratus(_scenario(), "20260101T000042Z", _session(tmp_path), r,
                                executor=fake)
    assert out.refused and "EREGION_STRATUS_SUBSCRIPTION is not set" in out.error
    assert calls == []


def test_the_subscription_comparison_ignores_case(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _on_dedicated(monkeypatch)
    monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", DEDICATED_SUB.upper())
    fake, r, calls = _fake_executor(tmp_path)
    out = Engine()._run_stratus(_scenario(), "20260101T000043Z", _session(tmp_path), r,
                                executor=fake)
    assert not out.refused and "detonate" in calls


# ── 4, 10. Neither the synthesizer nor the drill takes a Stratus technique ─────────────

STRATUS_ENTRIES = sorted(k for k, v in load_catalog().items() if v.get("engine") == "stratus")
# the ready ones (FIC1: T1098 is planned — the synthesizer refuses it by its status first)
STRATUS_READY = [k for k in STRATUS_ENTRIES
                 if load_catalog()[k]["status"] in ("implemented", "proven")]


def test_the_catalog_still_has_implemented_stratus_entries():
    assert STRATUS_ENTRIES, "no stratus entry left in the catalog"
    # FIC1 (#2084, 18/12): the managed-identity technique (T1098) is planned — the closed role
    # cannot play it; every other Stratus entry stays ready.
    planned = [k for k in STRATUS_ENTRIES if load_catalog()[k]["status"] == "planned"]
    assert planned == ["T1098"]
    assert sorted(STRATUS_READY + planned) == STRATUS_ENTRIES


@pytest.mark.parametrize("ttp", STRATUS_READY)
def test_the_synthesizer_refuses_a_stratus_entry_even_implemented(tmp_path, ttp):
    entry = load_catalog()[ttp]
    res = synthesize(entry=entry, target_resource_id=f"/subscriptions/{DEDICATED_SUB}/resourceGroups/"
                     "rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm",
                     scope=Scope(subscription_id=DEDICATED_SUB), out_dir=tmp_path,
                     allow_destructive=True)
    assert not res.ok
    assert "engine 'stratus' is not synthesizable" in res.reason
    assert "runs only through `make orodruin-stratus`" in res.reason
    assert not list(tmp_path.iterdir())   # nothing written


def test_a_plan_of_ten_keeps_its_place_for_the_scripts_and_atomics():
    """Review of V31: the Stratus entries, now ready, took the head of the kill-chain order and
    pushed T1041 and T1486 out of a plan of ten. The planner reads the synthesis's predicate."""
    from annatar.campaign.planner import plan_campaign
    catalog = load_catalog()
    planned = [t.ttp for t in plan_campaign(max_scenarios=10).techniques]
    assert "T1486" in planned and "T1041" in planned
    assert not [t for t in planned if catalog[t].get("engine") == "stratus"]


def test_the_model_that_picks_the_plan_never_sees_a_stratus_entry(monkeypatch):
    """``_llm_pick`` gets the menu the planner built: no Stratus entry in it — and a Stratus id it
    would answer anyway is dropped (only the menu's ids survive)."""
    from annatar.campaign import planner
    seen: list[str] = []

    def pick(objective, impl, model):
        seen.extend(e["ttp"] for e in impl)
        return ["T1651", "T1486"]

    monkeypatch.setattr(planner, "_llm_pick", pick)
    plan = planner.plan_campaign(max_scenarios=10, use_llm=True)
    assert seen and not set(seen) & set(STRATUS_ENTRIES)
    assert [t.ttp for t in plan.techniques] == ["T1486"]


def test_the_planner_and_the_synthesizer_read_one_predicate(tmp_path):
    """Every catalog entry the planner leaves out, the synthesizer refuses with the same reason:
    the two cannot diverge (V31)."""
    from annatar.campaign.catalog import synthesis_refusal, synthesizable_techniques
    catalog = load_catalog()
    kept = {e["ttp"] for e in synthesizable_techniques(catalog)}
    target = (f"/subscriptions/{DEDICATED_SUB}/resourceGroups/rg-celebrimbor/providers/"
              "Microsoft.Compute/virtualMachines/vm")
    for ttp, entry in catalog.items():
        why = synthesis_refusal(entry)
        assert (why is None) == (ttp in kept), ttp
        if why:
            res = synthesize(entry=entry, target_resource_id=target,
                             scope=Scope(subscription_id=DEDICATED_SUB), out_dir=tmp_path,
                             allow_destructive=True)
            assert not res.ok and res.reason == why, (ttp, res.reason)
    assert not kept & set(STRATUS_ENTRIES)


def test_the_drill_refuses_a_stratus_technique():
    exp = Experiment(id="T1651", kind="technique", name="Run Command",
                     resource_type="azure_control_plane", status="implemented",
                     destructive=False, engine="stratus")
    assert eligible(exp) == "T1651: a Stratus technique runs only through `make orodruin-stratus`"
