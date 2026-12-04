"""E1: the experiment schema (technique or fault) and the catalog validate. No Azure, no LLM.

"The CI validates the catalog" — this runs in CI (pytest). "The schema is versioned" —
asserted below. "All existing scenarios validate" — asserted below.

CTR4 (#1604), at the end: `schema_version` required and the schema applied at the run, by
Annatar and Gothmog (the run refused with the reason, fails closed), never at the plan; `proven`
in both schemas; the catalogue's major read, and refused when another, by each of its readers.
"""

import glob
import json
from pathlib import Path

import pytest

from eregion_core.experiment import (
    CATALOG_SCHEMA,
    EXPERIMENT_SCHEMA,
    validate_catalog,
    validate_experiment,
    validate_experiment_file,
)

REPO = Path(__file__).resolve().parents[2]
CATALOG_FILE = REPO / "technique_catalog.yaml"
SCENARIOS = sorted(glob.glob(str(REPO / "annatar" / "scenarios" / "azure" / "*.yaml")))


def test_there_are_scenarios_to_check():
    assert len(SCENARIOS) >= 5


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: Path(p).name)
def test_every_existing_scenario_validates(path):
    """Existing scenarios are experiments of kind technique / engine local-script by
    default — they validate unchanged (no behaviour change)."""
    assert validate_experiment_file(path) == []


def test_catalog_validates():
    assert validate_catalog() == []


def test_schemas_are_versioned():
    for schema_path in (EXPERIMENT_SCHEMA, CATALOG_SCHEMA):
        schema = json.loads(schema_path.read_text())
        assert schema["$id"].endswith(".v1.json")
        assert schema["title"].endswith("v1")
    exp = json.loads(EXPERIMENT_SCHEMA.read_text())
    assert exp["properties"]["schema_version"]["const"] == "1"
    assert exp["properties"]["kind"]["default"] == "technique"
    assert exp["properties"]["engine"]["default"] == "local-script"


# ── A technique (the default kind) ──────────────────────────────────────────

def _technique():
    return {
        "schema_version": "1", "name": "t", "description": "d", "mitre": "T1486",
        "steps": [{"name": "s", "action": "run_script_on_vm"}],
        "target": {"type": "azure_vm", "resource_group": "rg-celebrimbor"},
    }


def test_a_minimal_technique_validates():
    assert validate_experiment(_technique()) == []


def test_a_technique_without_mitre_is_refused():
    doc = _technique()
    del doc["mitre"]
    assert any("mitre" in e for e in validate_experiment(doc))


def test_a_local_script_technique_without_steps_is_refused():
    doc = _technique()
    del doc["steps"]
    assert any("steps" in e for e in validate_experiment(doc))


def test_an_engine_technique_needs_no_steps_but_its_reference():
    """R1: a Stratus technique is run by the engine, by its id — no steps (Opus 5.5 review of E1)."""
    doc = {"schema_version": "1", "name": "t", "description": "d", "mitre": "T1651", "engine": "stratus",
           "engine_ref": "azure.execution.vm-run-command", "targets": {"resource_type": "azure_vm", "zone": "bench"}}
    assert validate_experiment(doc) == []
    del doc["engine_ref"]
    assert any("engine_ref" in e for e in validate_experiment(doc))


def test_a_bad_mitre_id_is_refused():
    doc = _technique()
    doc["mitre"] = "1486"
    assert validate_experiment(doc)


# ── A fault ─────────────────────────────────────────────────────────────────

def _fault():
    return {
        "schema_version": "1", "name": "stop-vm", "description": "d", "kind": "fault",
        "engine": "chaos-studio", "engine_ref": "urn:csci:microsoft:...:shutdown/2.0",
        "steady_state": {"probes": [{"name": "heartbeat", "verify": "Heartbeat | ...", "expect": ">0"}]},
        "revert": [{"name": "start", "action": "start_vm"}],
        "targets": {"resource_type": "azure_vm", "zone": "bench"},
    }


def test_a_fault_validates():
    assert validate_experiment(_fault()) == []


def test_a_fault_needs_an_engine_and_reference():
    doc = _fault()
    del doc["engine_ref"]
    assert any("engine_ref" in e for e in validate_experiment(doc))


def test_a_fault_needs_its_steady_state():
    doc = _fault()
    del doc["steady_state"]
    assert any("steady_state" in e for e in validate_experiment(doc))


def test_a_fault_is_not_a_local_script():
    doc = _fault()
    doc["engine"] = "local-script"
    assert validate_experiment(doc)


def test_a_fault_declares_its_effect_and_its_probes_held_during():
    """G1: what shows the fault happened, as Glorfindel's telemetry sees it, and the probes
    that must hold while benign noise runs."""
    doc = _fault()
    doc["effect"] = {"probes": [{"name": "disk", "verify": "Perf | summarize Peak = max(CounterValue)",
                                 "expect": "above 25000000"}]}
    doc["steady_state"]["probes"][0]["during"] = True
    assert validate_experiment(doc) == []


@pytest.mark.parametrize("effect", [
    {},                                                         # no probe
    {"probes": []},
    {"probes": [{"name": "e", "verify": "power_state"}]},       # no expect
    {"probes": [{"name": "e", "verify": "power_state", "expect": "down", "when": "x"}]},
    {"probes": [{"name": "e", "verify": "power_state", "expect": "down"}], "level": 3},
])
def test_a_bad_effect_is_refused(effect):
    doc = _fault()
    doc["effect"] = effect
    assert validate_experiment(doc)


def test_only_a_fault_declares_an_effect():
    """A technique's effect is its detection: an `effect` there is a fault mislabelled."""
    doc = _technique()
    doc["effect"] = {"probes": [{"name": "e", "verify": "power_state", "expect": "down"}]}
    assert validate_experiment(doc)


def test_a_probe_held_during_is_true_or_false():
    doc = _fault()
    doc["steady_state"]["probes"][0]["during"] = "yes"
    assert validate_experiment(doc)


def test_every_declared_fault_validates():
    paths = sorted((REPO / "gothmog" / "experiments").glob("*.yaml"))
    assert {p.stem for p in paths} >= {"vm-shutdown", "vm-disk-write", "vm-cpu-pressure", "vm-restart"}
    for path in paths:
        assert validate_experiment_file(path) == [], path.name


def test_an_unknown_kind_is_refused():
    doc = _technique()
    doc["kind"] = "chaos"
    assert validate_experiment(doc)


def test_an_unknown_top_level_field_is_refused():
    doc = _technique()
    doc["destructif"] = True  # typo for destructive
    assert validate_experiment(doc)


# ── The catalog holds faults, and keeps its guardrails ──────────────────────

def _catalog(entry):
    return {"version": "1.0", "resource_types": {"azure_vm": {"techniques": [entry]}}}


def _from_catalog(path, ttp):
    import yaml

    doc = yaml.safe_load(Path(path).read_text())
    for rt in doc["resource_types"].values():
        for e in rt["techniques"]:
            if e["ttp"] == ttp:
                return e
    raise AssertionError(ttp)


def _fault_entry(**over):
    return {"id": "vm-shutdown", "name": "stop a VM", "status": "planned",
            "engine": "chaos-studio", "engine_ref": "shutdown/2.0", "destructive": False,
            "log_source": "Heartbeat", **over}


def test_the_catalog_holds_faults_in_their_own_list():
    """A fault has no ATT&CK id: it gets its own list and its own id (Opus 5.5 review of E1)."""
    from eregion_core.experiment import _errors

    doc = _catalog(dict(_from_catalog(CATALOG_FILE, "T1041")))
    doc["resource_types"]["azure_vm"]["faults"] = [_fault_entry()]
    assert _errors(doc, CATALOG_SCHEMA) == []


def test_a_fault_cannot_hide_among_the_techniques():
    from eregion_core.experiment import _errors

    entry = {"ttp": "T9999", "tactic": "impact", "kind": "fault", "status": "planned"}
    assert _errors(_catalog(entry), CATALOG_SCHEMA)


@pytest.mark.parametrize("over", [{"engine_ref": None}, {"engine": "local-script"}, {"id": "Bad Id"}])
def test_a_bad_catalog_fault_is_refused(over):
    from eregion_core.experiment import _errors

    fault = {k: v for k, v in _fault_entry(**over).items() if v is not None}
    doc = {"version": "1.0", "resource_types": {"azure_vm": {"faults": [fault]}}}
    assert _errors(doc, CATALOG_SCHEMA)


def test_faults_are_invisible_to_both_technique_loaders(tmp_path):
    """Annatar's planner and Glorfindel's rule authoring read `techniques` only: a fault never
    becomes a planned attack nor a detection rule to author."""
    import yaml

    from annatar.campaign.catalog import load_catalog as red
    from glorfindel.detection_authoring import load_catalog as blue

    doc = _catalog(dict(_from_catalog(CATALOG_FILE, "T1041")))
    doc["resource_types"]["azure_vm"]["faults"] = [_fault_entry()]
    path = tmp_path / "catalog.yaml"
    path.write_text(yaml.safe_dump(doc))
    assert set(red(path)) == {"T1041"}
    assert set(blue(path)) == {"T1041"}


def test_an_implemented_engine_technique_needs_its_reference_not_a_script():
    from eregion_core.experiment import _errors

    entry = {"ttp": "T1651", "tactic": "execution", "status": "implemented", "engine": "stratus",
             "engine_ref": "azure.execution.vm-run-command", "destructive": False}
    assert _errors(_catalog(entry), CATALOG_SCHEMA) == []
    del entry["engine_ref"]
    assert _errors(_catalog(entry), CATALOG_SCHEMA)


def test_an_implemented_technique_needs_a_reference_script():
    from eregion_core.experiment import _errors

    entry = dict(_from_catalog(CATALOG_FILE, "T1486"))
    entry["reference_script"] = None
    assert _errors(_catalog(entry), CATALOG_SCHEMA)


def test_a_destructive_technique_needs_a_safe_target():
    from eregion_core.experiment import _errors

    entry = dict(_from_catalog(CATALOG_FILE, "T1486"))
    entry["safe_target"] = ""
    assert _errors(_catalog(entry), CATALOG_SCHEMA)


# ── An atomic technique in the catalog (R1) ─────────────────────────────────

def test_the_catalog_atomic_entry_validates():
    """The real T1136.001 entry is engine: atomic with its engine_ref and steady_state —
    it validates (test_catalog_validates covers the whole file; this names the entry)."""
    from eregion_core.experiment import _errors

    entry = _from_catalog(CATALOG_FILE, "T1136.001")
    assert entry["engine"] == "atomic"
    assert entry["engine_ref"]
    assert entry["steady_state"]["probes"]
    assert _errors(_catalog(dict(entry)), CATALOG_SCHEMA) == []


def test_an_implemented_atomic_without_steady_state_is_refused():
    """M119: the catalog schema must require steady_state for an implemented atomic —
    like the experiment schema for an atomic experiment."""
    from eregion_core.experiment import _errors

    entry = dict(_from_catalog(CATALOG_FILE, "T1136.001"))
    del entry["steady_state"]
    assert any("steady_state" in e for e in _errors(_catalog(entry), CATALOG_SCHEMA))


def test_an_implemented_atomic_with_an_empty_probe_is_refused():
    from eregion_core.experiment import _errors

    entry = dict(_from_catalog(CATALOG_FILE, "T1136.001"))
    entry["steady_state"] = {"probes": [{"name": "p", "verify": "", "expect": ""}]}
    assert _errors(_catalog(entry), CATALOG_SCHEMA)


def test_an_implemented_atomic_without_engine_ref_is_refused():
    from eregion_core.experiment import _errors

    entry = dict(_from_catalog(CATALOG_FILE, "T1136.001"))
    del entry["engine_ref"]
    assert any("engine_ref" in e for e in _errors(_catalog(entry), CATALOG_SCHEMA))


@pytest.mark.parametrize("blank", ["verify", "expect"])
def test_an_atomic_probe_made_of_spaces_is_refused_by_both_schemas(blank):
    """The runner strips verify/expect (Engine._atomic_probe_error): a probe made of spaces
    is empty to it — both schemas say so too (catalog entry and E1 experiment)."""
    import yaml

    from eregion_core.experiment import _errors

    probe = {"name": "p", "verify": "true", "expect": "OK", blank: "   "}
    entry = dict(_from_catalog(CATALOG_FILE, "T1136.001"))
    entry["steady_state"] = {"probes": [probe]}
    assert _errors(_catalog(entry), CATALOG_SCHEMA)

    doc = yaml.safe_load((REPO / "annatar/scenarios/azure/account-creation-atomic.yaml").read_text())
    assert validate_experiment(doc) == []
    doc["steady_state"] = {"probes": [probe]}
    assert validate_experiment(doc)


# ── CTR4 (#1604): the version required, the schema at the run, the catalogue's major ───────────

def _without_version(doc):
    return {k: v for k, v in doc.items() if k != "schema_version"}


@pytest.mark.parametrize("make", [_technique, _fault], ids=["technique", "fault"])
def test_an_experiment_without_its_version_is_refused_with_the_reason(make):
    """CTR4: an experiment says the version of the schema it is written against — never guessed.
    Refused for that alone, the reason said: the fields are those of a schema not known."""
    errors = validate_experiment(_without_version(make()))
    assert len(errors) == 1 and errors[0].startswith("schema_version absent"), errors
    assert 'schema_version: "1"' in errors[0]


@pytest.mark.parametrize("version", ["2", 1, "1.0", None, ""])
def test_an_experiment_of_another_version_is_refused_with_the_reason(version):
    doc = _technique()
    doc["schema_version"] = version
    errors = validate_experiment(doc)
    assert len(errors) == 1 and errors[0].startswith(f"schema_version {version!r}"), errors


def test_the_schema_itself_requires_the_version():
    """The schema alone (an editor, the CI) refuses an experiment without it, as the run does."""
    from eregion_core.experiment import _errors

    schema = json.loads(EXPERIMENT_SCHEMA.read_text())
    assert "schema_version" in schema["required"]
    assert any("schema_version" in e for e in _errors(_without_version(_technique()), EXPERIMENT_SCHEMA))


def test_the_run_refuses_when_the_schema_cannot_be_applied(monkeypatch, tmp_path):
    """Fails closed: jsonschema absent, or the schema not shipped — the run is refused, never
    played unvalidated."""
    import sys

    from eregion_core import experiment

    assert experiment.run_refusals(_technique()) == []
    monkeypatch.setitem(sys.modules, "jsonschema", None)
    (why,) = experiment.run_refusals(_technique())
    assert "could not be applied" in why and "refused" in why
    monkeypatch.delitem(sys.modules, "jsonschema")
    monkeypatch.setattr(experiment, "EXPERIMENT_SCHEMA", tmp_path / "absent.schema.json")
    (why,) = experiment.run_refusals(_technique())
    assert "could not be applied" in why


def _unnumbered(path: Path, tmp_path) -> Path:
    text = path.read_text()
    assert '\nschema_version: "1"\n' in "\n" + text, path
    out = tmp_path / f"unnumbered-{path.name}"
    out.write_text(("\n" + text).replace('\nschema_version: "1"\n', "\n", 1)[1:])
    return out


def test_annatar_refuses_an_unnumbered_scenario_at_the_run_with_the_reason(tmp_path):
    """The run, not the plan: Annatar's parser applies the schema when it loads the scenario, and
    the engine refuses the run with the reason — before the watch, the target or the cloud."""
    from annatar.runner.engine import Engine
    from annatar.runner.parser import ScenarioParser

    path = _unnumbered(REPO / "annatar" / "scenarios" / "azure" / "account-creation.yaml", tmp_path)
    res = ScenarioParser().validate(str(path))
    assert not res.valid and any(e.startswith("schema_version absent") for e in res.errors)
    with pytest.raises(ValueError, match="schema_version absent"):
        ScenarioParser().load(str(path))
    outcome = Engine(dry_run=True).run(str(path), skip_confirm=True)
    assert outcome.refused and "schema_version absent" in outcome.error
    # The plan's checks alone (the synthesizer's) do not read the schema (M120).
    assert ScenarioParser().validate(str(path), schema=False).valid


def test_annatar_refuses_at_the_run_what_the_schema_refuses(tmp_path):
    """The parser says no more than what the schema does not: a field the schema refuses is
    refused at the run, by the schema."""
    import yaml

    from annatar.runner.parser import ScenarioParser

    doc = yaml.safe_load((REPO / "annatar" / "scenarios" / "azure" / "account-creation.yaml").read_text())
    doc["destructif"] = True                       # a typo of destructive
    path = tmp_path / "typo.yaml"
    path.write_text(yaml.safe_dump(doc))
    res = ScenarioParser().validate(str(path))
    assert not res.valid and any("destructif" in e for e in res.errors)
    assert ScenarioParser().validate(str(path), schema=False).valid


def test_gothmog_refuses_an_unnumbered_fault_at_the_run_with_the_reason(tmp_path):
    from gothmog.runner.engine import load_fault

    good = REPO / "gothmog" / "experiments" / "vm-restart.yaml"
    assert load_fault(str(good))["kind"] == "fault"
    with pytest.raises(ValueError, match="schema_version absent"):
        load_fault(str(_unnumbered(good, tmp_path)))
    typo = tmp_path / "typo.yaml"
    typo.write_text(good.read_text() + "\nlevel: 3\n")
    with pytest.raises(ValueError, match="level"):
        load_fault(str(typo))


def _engine_scenario(tmp_path, engine_ref, name="engine-ref.yaml") -> Path:
    """A control-plane scenario of the Stratus engine, its reference as given (format only)."""
    import yaml

    doc = {"schema_version": "1", "name": "engine-ref-probe", "description": "d", "mitre": "T1651",
           "engine": "stratus", "engine_ref": engine_ref,
           "target": {"type": "subscription", "resource_group": "rg-celebrimbor"}}
    path = tmp_path / name
    path.write_text(yaml.safe_dump(doc))
    return path


def test_an_empty_or_blank_engine_ref_is_refused_by_the_schema():
    """r1 of CTR4: an engine runs nothing by an empty name. Empty: too short (minLength); blank:
    no character but spaces (pattern) — each with its own reason. The catalogue says the same."""
    from eregion_core.experiment import _errors

    doc = {"schema_version": "1", "name": "t", "description": "d", "mitre": "T1651", "engine": "stratus",
           "engine_ref": "azure.example.technique", "targets": {"resource_type": "azure_vm", "zone": "bench"}}
    assert validate_experiment(doc) == []
    doc["engine_ref"] = ""
    errors = validate_experiment(doc)
    assert any(e.startswith("engine_ref: ''") and ("non-empty" in e or "too short" in e) for e in errors), errors
    for blank in ("   ", "\t"):
        doc["engine_ref"] = blank
        assert any(e.startswith("engine_ref:") and "does not match" in e
                   for e in validate_experiment(doc)), blank
    entry = dict(_from_catalog(CATALOG_FILE, "T1041"))
    for bad in ("", "   "):
        doc = _catalog(dict(entry, engine_ref=bad))
        doc["resource_types"]["azure_vm"]["faults"] = [_fault_entry(engine_ref=bad)]
        where = {e.split(":")[0] for e in _errors(doc, CATALOG_SCHEMA)}
        assert {"resource_types/azure_vm/techniques/0/engine_ref",
                "resource_types/azure_vm/faults/0/engine_ref"} <= where, (bad, where)


@pytest.mark.parametrize("engine_ref", ["", "   "])
def test_annatar_refuses_an_empty_engine_ref_at_validate_and_at_the_run_before_the_watch(
        tmp_path, monkeypatch, engine_ref):
    """The guard origin/main's parser held (« engine requires engine_ref »), held by the schema
    since CTR4: `annatar validate` says it, and the run is refused with the reason before the
    watch's guard, the confirmation, the target or the cloud."""
    from click.testing import CliRunner

    import eregion_core.watch_gate as gate
    from annatar.cli import cli
    from annatar.runner.engine import Engine
    from annatar.runner.parser import ScenarioParser

    control = _engine_scenario(tmp_path, "azure.example.technique", name="control.yaml")
    assert ScenarioParser().validate(str(control)).valid      # the reference alone refused
    path = _engine_scenario(tmp_path, engine_ref)
    res = CliRunner().invoke(cli, ["validate", str(path)])
    assert res.exit_code == 1 and "engine_ref" in res.output, res.output

    def never(*a, **k):
        raise AssertionError("the watch's guard was reached")

    monkeypatch.setattr(gate, "refusal", never)
    outcome = Engine(dry_run=False).run(str(path), skip_confirm=True)
    assert outcome.refused and "engine_ref" in outcome.error


def test_a_campaign_planned_before_ctr4_is_refused_entry_by_entry_and_says_to_plan_it_again(
        tmp_path, monkeypatch):
    """r1 of CTR4: a campaign planned before CTR4 wrote its scenarios without their number. At the
    run, each entry is refused (nothing reaches the cloud, never reset), and the manifest says to
    plan it again — the campaign's own guard of the watch came first, then its state, `running`."""
    import yaml

    import eregion_core.watch_gate as gate
    from annatar.campaign.manifest import Budget, CampaignManifest, ScenarioEntry, Scope, campaign_dir
    from annatar.campaign.runner import REFUSED_NO_RESET, REPLAN_UNNUMBERED, CampaignRunner
    from annatar.runner.engine import Engine

    rid = ("/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-celebrimbor"
           "/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-gondolin")
    cdir = campaign_dir("C0", runs_dir=tmp_path)
    (cdir / "scenarios").mkdir(parents=True)
    old = {"name": "old", "description": "d", "mitre": "T1041",
           "steps": [{"name": "s", "action": "run_script_on_vm"}],
           "target": {"type": "azure_vm", "resource_group": "rg-celebrimbor"}}
    (cdir / "scenarios" / "01.yaml").write_text(yaml.safe_dump(old))
    entry = ScenarioEntry(seq=1, ttp="T1041", tactic="exfiltration", name="old",
                          scenario_file="scenarios/01.yaml", target_resource_id=rid)
    CampaignManifest(campaign_id="C0", objective="t",
                     scope=Scope(subscription_id="00000000-0000-0000-0000-000000000000",
                                 allowed_resource_groups=["rg-celebrimbor"]),
                     budget=Budget(max_scenarios=5), scenarios=[entry], state="ratified").save(cdir)
    monkeypatch.setattr(gate, "refusal", lambda *a, **k: "")
    resets = []
    m = CampaignRunner(cdir, reset_fn=lambda r: resets.append(r) or "reset",
                       engine_factory=lambda: Engine(dry_run=False)).run()
    (done,) = m.scenarios
    assert done.status == "error" and done.reset == REFUSED_NO_RESET and resets == []
    assert "schema_version absent" in done.error and done.error.endswith(REPLAN_UNNUMBERED)


def test_proven_validates_in_both_schemas():
    """STM1: an entry measured on the bench is `proven` — a technique and a fault, as experiments
    and as catalogue entries, with the guardrails of an implemented one."""
    from eregion_core.experiment import _errors

    for make in (_technique, _fault):
        doc = make()
        doc["status"] = "proven"
        assert validate_experiment(doc) == [], make.__name__
    entry = dict(_from_catalog(CATALOG_FILE, "T1486"))
    entry["status"] = "proven"
    doc = _catalog(entry)
    doc["resource_types"]["azure_vm"]["faults"] = [_fault_entry(status="proven")]
    assert _errors(doc, CATALOG_SCHEMA) == []
    entry["reference_script"] = None          # a proven technique keeps an implemented one's rules
    assert _errors(_catalog(entry), CATALOG_SCHEMA)


def _catalog_file(tmp_path, version) -> Path:
    import yaml

    doc = _catalog(dict(_from_catalog(CATALOG_FILE, "T1041")))
    doc["resource_types"]["azure_vm"]["faults"] = [_fault_entry()]
    doc["version"] = version
    path = tmp_path / "catalog.yaml"
    path.write_text(yaml.safe_dump(doc))
    return path


def _every_reader(path: Path, monkeypatch) -> dict:
    """What each reader of the catalogue reads of `path`: its entries, or why it read none."""
    from analysis import triage
    from annatar.campaign.catalog import load_catalog as annatar_catalog
    from eregion_console import api
    from eregion_core import experiment
    from eregion_core.exercise_plan import load_catalog as plan_catalog
    from glorfindel.detection_authoring import load_catalog as glorfindel_catalog

    out = {"annatar": set(annatar_catalog(path)), "glorfindel": set(glorfindel_catalog(path))}
    try:
        out["exercise_plan"] = set(plan_catalog(path))
    except ValueError as e:
        out["exercise_plan"] = str(e)
    monkeypatch.setattr(experiment, "CATALOG", path)
    console = api._catalog_entries()
    out["console"] = console.get("error") or {e["id"] for e in console["entries"]}
    entries, said = triage.catalog(path)
    out["triage"] = set(entries) if entries else said
    out["schema"] = validate_catalog(path)
    return out


@pytest.mark.parametrize("version", ["1", "1.0"])
def test_every_reader_reads_a_catalogue_of_major_1(tmp_path, monkeypatch, version):
    read = _every_reader(_catalog_file(tmp_path, version), monkeypatch)
    assert read.pop("schema") == []
    assert read == {"annatar": {"T1041"}, "glorfindel": {"T1041"}, "exercise_plan": {"T1041", "vm-shutdown"},
                    "console": {"T1041", "vm-shutdown"}, "triage": {"T1041"}}


@pytest.mark.parametrize("version", ["2", "2.0", "1.x", 1, None])
def test_every_reader_refuses_a_catalogue_of_another_major_and_says_it(tmp_path, monkeypatch, capsys, version):
    """CTR4: `version: "2"` — each reader reads nothing of it, and says why; never a format it
    does not know read as its own."""
    read = _every_reader(_catalog_file(tmp_path, version), monkeypatch)
    assert read.pop("annatar") == set() and "technique catalog version" in capsys.readouterr().err
    assert read.pop("glorfindel") == set()
    assert read.pop("schema") and "technique catalog version" in read["exercise_plan"]
    assert read["console"].startswith("catalog refused: technique catalog version")
    assert read["triage"].startswith("catalogue non cru : technique catalog version")


def test_the_glorfindel_reader_says_the_refusal(tmp_path, caplog):
    from glorfindel.detection_authoring import load_catalog

    with caplog.at_level("WARNING"):
        assert load_catalog(_catalog_file(tmp_path, "2")) == {}
    assert "technique catalog version '2'" in caplog.text


def test_the_old_scenario_schema_is_a_pointer_only():
    """CTR4: one schema for a scenario — scenario.schema.json says nothing of its own."""
    doc = json.loads((REPO / "schemas" / "scenario.schema.json").read_text())
    assert doc["$ref"] == "experiment.schema.json"
    assert set(doc) <= {"$schema", "title", "description", "$ref"}


def test_the_contributing_example_is_a_scenario_the_run_plays(tmp_path):
    """CTR4: the scenario CONTRIBUTING.md shows an author passes the schema and the parser — the run
    refuses what the schema refuses, so an example that does not pass would teach a refusal."""
    import yaml

    from annatar.runner.parser import ScenarioParser
    text = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
    block = text.split("## How to add a scenario", 1)[1].split("```yaml\n", 1)[1].split("```", 1)[0]
    assert block.startswith('schema_version: "1"\n')
    assert validate_experiment(yaml.safe_load(block)) == []
    path = tmp_path / "example.yaml"
    path.write_text(block, encoding="utf-8")
    assert ScenarioParser().validate(str(path)).valid
