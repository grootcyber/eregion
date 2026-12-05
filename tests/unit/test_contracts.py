"""CTR2 (#1350): the public contracts — their numbers, the fingerprint of each one, its samples. No
Azure, no LLM.

docs/design/contrats-publics.md (§3, the answers of 30/11 in §6, the lot in §7); the register, the
canonical form and the readers: tests/unit/contracts.py. Held here:
- a contract's shape changed without its table following: red, naming the contract and the rule;
- a number with no line in its table, below one of its lines, or not MAJOR.MINOR: red;
- until the freeze (the release 1.0.0, Q12): every contract at 1.0, its table that line only;
- every sample read by its readers, none left aside; no contract directory that nothing reads;
- the fingerprint ignores descriptions, titles, comments and orders, and sees every other change:
  a required field, an enum value, a method turned abstract, a default, a bound.
The signals' number is read since CTR3 (#1360): Annatar writes its major, the watch refuses another; the
experiment's since CTR4 (#1604): ``schema_version`` required, the schema applied at the run by each
injector; the catalogue's major too, read by each of its readers, another refused; a sample
``*.refus.yaml`` is a form its readers refuse, saying why. The published signal schema is held equal to
the admission (CTR3).
"""
from __future__ import annotations

import copy
import json
import shutil
from abc import ABC, abstractmethod

import pytest

from tests.unit import contracts as ct

RELEASE_0X = "0.6.14"
RELEASE_1X = "1.0.0"


def _names():
    return [c.name for c in ct.CONTRACTS]


# ── the register ─────────────────────────────────────────────────────────────────────────────────

def test_the_four_contracts_of_the_roadmap():
    """Q1: the four of the ROADMAP (signals, experiment schema, catalogue, provider interface)."""
    assert _names() == ["signaux", "experience", "catalogue", "fournisseur"]


@pytest.mark.parametrize("name", _names())
def test_each_contract_agrees_with_its_table(name):
    """Its number has its line, the highest of its table, and its shape is that line's."""
    assert ct.drift(ct.by_name(name)) == ""


@pytest.mark.parametrize("name", _names())
def test_until_the_freeze_each_contract_stays_at_1_0(name):
    """Q12: before the release 1.0.0, the table holds the line 1.0 only, rewritten, never a new one."""
    if ct.frozen(ct.package_version()):
        pytest.skip("frozen since the release 1.0.0: the rule of the numbers holds instead")
    assert ct.unfrozen_refusal(ct.by_name(name)) == ""


def test_the_freeze_is_the_release_1_0_0():
    assert not ct.frozen(RELEASE_0X)
    assert not ct.frozen("0.99.0")
    assert ct.frozen(RELEASE_1X)
    assert ct.frozen("1.2.3")
    assert not ct.frozen("")


def test_no_contract_directory_nothing_reads():
    """A directory of tests/contracts/ is a contract of the register, holding its table and samples
    only: every file under it, at any depth, is its table or a sample one of its readers reads."""
    on_disk = sorted(p.name for p in ct.CONTRACTS_DIR.iterdir() if p.is_dir() and p.name != "__pycache__")
    assert on_disk == sorted(_names())
    for c in ct.CONTRACTS:
        where = ct.CONTRACTS_DIR / c.name
        assert (where / ct.TABLE).is_file()
        files = sorted(p for p in where.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
        found = ct.samples(c)
        assert found, f"{c.name}: no sample"
        assert files == sorted([where / ct.TABLE, *found]), (
            f"{c.name}: a file nobody reads (its table, and {ct.SAMPLES}/{'|'.join(c.samples)} only)")


# ── red when it must be, and saying why ──────────────────────────────────────────────────────────

@pytest.fixture
def contracts_dir(tmp_path):
    """A copy of tests/contracts/ to break."""
    shutil.copytree(ct.CONTRACTS_DIR, tmp_path / "contracts")
    return tmp_path / "contracts"


def _write_versions(contracts_dir, name, versions):
    path = contracts_dir / name / ct.TABLE
    path.write_text(json.dumps({"contract": name, "versions": versions}))


@pytest.mark.parametrize("name", _names())
def test_a_shape_changed_without_its_table_is_red(contracts_dir, name):
    """The table's line no longer the shape's fingerprint: red, the contract, its number, the rule."""
    _write_versions(contracts_dir, name, {"1.0": "0" * 64})
    why = ct.drift(ct.by_name(name), contracts_dir, release=RELEASE_0X)
    assert f"« {name} » 1.0: its shape changed" in why
    assert "rewrite the line 1.0" in why and ct.RULE in why
    after = ct.drift(ct.by_name(name), contracts_dir, release=RELEASE_1X)
    assert "the next minor" in after and "the next major" in after and ct.RULE in after


@pytest.mark.parametrize("name", _names())
def test_a_number_without_its_line_is_red(contracts_dir, name):
    contract = ct.by_name(name)
    seen = ct.fingerprint(contract.shape())
    _write_versions(contracts_dir, name, {"0.9": seen})
    why = ct.drift(contract, contracts_dir, release=RELEASE_0X)
    assert f"« {name} »: its number 1.0" in why and "has no line" in why and ct.RULE in why


def test_a_number_below_a_line_of_its_table_is_red(contracts_dir):
    contract = ct.by_name("signaux")
    seen = ct.fingerprint(contract.shape())
    _write_versions(contracts_dir, "signaux", {"1.0": seen, "1.1": "1" * 64})
    assert "a number never goes down" in ct.drift(contract, contracts_dir, release=RELEASE_1X)
    assert "table ['1.0', '1.1']" in ct.unfrozen_refusal(contract, contracts_dir)


def test_a_table_of_another_contract_is_refused(contracts_dir):
    shutil.copy(contracts_dir / "catalogue" / ct.TABLE, contracts_dir / "experience" / ct.TABLE)
    with pytest.raises(ValueError, match="not the table of the contract experience"):
        ct.drift(ct.by_name("experience"), contracts_dir)


@pytest.mark.parametrize("value, text", [((1, 0), "1.0"), ((2, 13), "2.13"), ("1.0", "1.0"), ("10.2", "10.2"),
                                         ((1,), ""), ((1, -1), ""), ((True, 0), ""), ("1", ""), ("1.0.0", ""),
                                         ("01.0", ""), ("v1", ""), (None, "")])
def test_a_number_is_major_minor(value, text):
    assert ct.version_text(value) == text


def test_a_number_not_major_minor_is_red():
    contract = ct.by_name("signaux")
    broken = ct.Contract(contract.name, contract.where, lambda: "1", contract.shape, contract.samples)
    assert "is not MAJOR.MINOR" in ct.drift(broken)


# ── the canonical form ───────────────────────────────────────────────────────────────────────────

def _experiment():
    from eregion_core.experiment import EXPERIMENT_SCHEMA
    return ct.schema_document(EXPERIMENT_SCHEMA)


def _reworded(node):
    if isinstance(node, dict):
        out = {}
        for key, value in reversed(list(node.items())):
            if key in ("description", "title", "$comment") and isinstance(value, str):
                out[key] = value + " (reworded)"
            elif key in ("required", "enum") and isinstance(value, list):
                out[key] = list(reversed(value))
            else:
                out[key] = _reworded(value)
        return out
    if isinstance(node, list):
        return [_reworded(v) for v in node]
    return node


def _fp(doc):
    return ct.fingerprint(ct.schema_shape(doc))


def test_what_only_says_never_moves_the_fingerprint():
    """Descriptions, titles, comments, the order of keys and of sets: no false red."""
    doc = _experiment()
    assert _reworded(doc) != doc
    assert _fp(_reworded(doc)) == _fp(doc)
    assert _fp({**doc, "version": "7.3"}) == _fp(doc)          # the number is the table's key


def test_every_change_of_what_is_accepted_moves_the_fingerprint():
    doc = _experiment()
    base = _fp(doc)
    required = copy.deepcopy(doc)
    required["required"].append("mitre")
    assert _fp(required) != base, "a field turned required"
    dropped = copy.deepcopy(doc)
    dropped["required"].remove("description")
    assert _fp(dropped) != base, "a required field no longer required"
    named = copy.deepcopy(doc)
    del named["properties"]["description"]                # a field named « description »
    assert _fp(named) != base, "a property named description is a field, not an annotation"
    enum = copy.deepcopy(doc)
    enum["properties"]["kind"]["enum"].append("drill")
    assert _fp(enum) != base, "an enum value added"
    default = copy.deepcopy(doc)
    default["properties"]["kind"]["default"] = "fault"
    assert _fp(default) != base, "a default changed"
    rule = copy.deepcopy(doc)
    rule["allOf"].pop()
    assert _fp(rule) != base, "a conditional rule removed"


@pytest.mark.parametrize("name, changed, moves", [
    ("_FIELDS", lambda so: {**so._FIELDS, "attack_started": {**so._FIELDS["attack_started"],
                                                             "context": ("run_id", "scenario", "extra")}}, True),
    ("ATTACK_TIME_MAX_AGE_S", lambda so: so.ATTACK_TIME_MAX_AGE_S - 1, True),
    ("DURATION_BOUNDS_S", lambda so: {**so.DURATION_BOUNDS_S, "detection_timeout_s": 7200}, True),
    ("CHANNEL_EVENTS", lambda so: {**so.CHANNEL_EVENTS, "attack_adapted": "poll"}, True),
    ("FORMAT_MAJORS", lambda so: (*so.FORMAT_MAJORS, 2), True),          # CTR3: a major read
    ("FORMAT_ABSENT", lambda so: so.FORMAT_ABSENT + 1, True),            # what an absent number reads as
    ("SEVERITIES", lambda so: tuple(reversed(so.SEVERITIES)), False),     # a set: its order says nothing
    ("_TOP", lambda so: tuple(reversed(so._TOP)), False),
])
def test_the_signal_fingerprint_sees_its_fields_forms_and_bounds(monkeypatch, name, changed, moves):
    from glorfindel import signal_origin as so
    base = ct.fingerprint(ct.signal_shape())
    monkeypatch.setattr(so, name, changed(so))
    assert (ct.fingerprint(ct.signal_shape()) != base) is moves


def test_an_envelope_field_turned_required_moves_the_fingerprint():
    import dataclasses

    @dataclasses.dataclass
    class Before:
        event: str
        context: dict = dataclasses.field(default_factory=dict)

    @dataclasses.dataclass
    class After:
        event: str
        context: dict

    assert ct._fields(Before) != ct._fields(After)


def test_the_interface_fingerprint_sees_abstract_methods_defaults_and_types():
    class Base(ABC):
        @abstractmethod
        def act(self, resource_id: str, scope: str = "vm") -> dict: ...

        def read(self, resource_id: str) -> dict:
            return {}

    class Abstract(ABC):
        @abstractmethod
        def act(self, resource_id: str, scope: str = "vm") -> dict: ...

        @abstractmethod
        def read(self, resource_id: str) -> dict: ...

    class Default(ABC):
        @abstractmethod
        def act(self, resource_id: str, scope: str = "subnet") -> dict: ...

        def read(self, resource_id: str) -> dict:
            return {}

    class Returns(ABC):
        @abstractmethod
        def act(self, resource_id: str, scope: str = "vm") -> str: ...

        def read(self, resource_id: str) -> dict:
            return {}

    class Typed(ABC):
        @abstractmethod
        def act(self, resource_id: float, scope: str = "vm") -> dict: ...

        def read(self, resource_id: str) -> dict:
            return {}

    class Built(ABC):
        def __init__(self, subscription_id: str): ...

        @abstractmethod
        def act(self, resource_id: str, scope: str = "vm") -> dict: ...

        def read(self, resource_id: str) -> dict:
            return {}

    class Said(ABC):
        @abstractmethod
        def act(self, resource_id: str, scope: str = "vm") -> dict:
            """Its docstring says; it never decides."""

        def read(self, resource_id: str) -> dict:
            return {"verified": True}       # a body is no shape: the samples hold the defaults

    assert ct.class_shape(Abstract) != ct.class_shape(Base), "a method turned abstract"
    assert ct.class_shape(Default) != ct.class_shape(Base), "a default changed"
    assert ct.class_shape(Returns) != ct.class_shape(Base), "a return type changed"
    assert ct.class_shape(Typed) != ct.class_shape(Base), "a parameter's type changed"
    assert ct.class_shape(Built) != ct.class_shape(Base), "an __init__ declared"
    assert ct.class_shape(Said) == ct.class_shape(Base)


# ── the samples, read by their readers ───────────────────────────────────────────────────────────

# What the signal samples at a bound hold: each bound, a line admitted at it and one refused past it.
SIGNAL_BOUNDS = ("detection_timeout_s", "detection_max_s", "detection_missed.detection_timeout_s",
                 "attack_time", "run_id", "signal_id", "resource_type", "severity", "signal_format")


def _boundary_cases(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc["now"], frozenset(w.lower() for w in doc["workspaces"]), doc["cases"]


def test_the_signal_samples_at_the_bounds_are_admitted_or_refused_as_recorded():
    """At each bound, form and refusal of the channel, a line admitted just at it and one refused
    just past it, for the reason recorded: a bound or a form tightened turns an admitted sample red,
    one loosened a refused one — what the fingerprint, which sees the constants only, cannot."""
    from glorfindel import signal_origin as so
    found = [p for p in ct.samples(ct.by_name("signaux")) if p.name.endswith(".bornes.json")]
    assert found, "no sample at the bounds read"
    sides: dict[str, set] = {}
    for path in found:
        now, workspaces, cases = _boundary_cases(path)
        for case in cases:
            adm = so.admit(case["line"], now=now, workspaces=workspaces)
            where = f"{path.name}, {case['bound']}"
            if case["refused"]:
                assert adm.signal is None and case["refused"] in adm.refused, f"{where}: {adm.refused or 'admitted'}"
            else:
                assert adm.signal is not None, f"{where}: {adm.refused}"
                assert adm.dropped == [], f"{where}: {adm.dropped}"
            sides.setdefault(case["bound"], set()).add(bool(case["refused"]))
    missing = [b for b in SIGNAL_BOUNDS if sides.get(b) != {True, False}]
    assert not missing, f"a bound without a line admitted at it and one refused past it: {missing}"


def test_the_signal_samples_are_admitted_by_the_watch():
    """Lines written by a real Annatar (its emitter), admitted by the channel as they are: no field
    dropped, each event of the channel among them."""
    from eregion_core.signals import Signal
    from glorfindel import signal_origin as so
    from glorfindel.watch.runs_channel import _parse_signal_line
    read, events = [], set()
    for path in ct.samples(ct.by_name("signaux")):
        if path.name.endswith(".bornes.json"):
            continue                        # the bounds: test_the_signal_samples_at_the_bounds_…
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert lines, path.name
        for line in lines:
            data, sig = _parse_signal_line(line)
            assert isinstance(sig, Signal)
            raw, ctx = data.get("raw_signal") or {}, data.get("context") or {}
            now = float(raw["attack_time"]) + 60 if "attack_time" in raw else None
            workspaces = frozenset({str(ctx["workspace_id"]).lower()}) if ctx.get("workspace_id") else frozenset()
            adm = so.admit(data, now=now, workspaces=workspaces)
            assert adm.signal is not None, f"{path.name}: {adm.refused}"
            assert adm.dropped == [], f"{path.name}: {adm.dropped}"
            assert adm.what == so.CHANNEL_EVENTS[data["event"]]
            events.add(data["event"])
        read.append(path)
    assert read and read == [p for p in ct.samples(ct.by_name("signaux")) if p.suffix == ".jsonl"]
    assert events == set(so.CHANNEL_EVENTS)


def test_the_newest_signal_sample_is_what_annatar_writes_today(tmp_path):
    """The newest lines kept (annatar-ctr3.jsonl) are those of today's emitter, key for key: a field
    the emitter starts to write, or stops writing, turns this red until the samples follow."""
    from annatar.signals.emitter import SignalEmitter

    def keys(node):
        return {k: keys(v) for k, v in node.items()} if isinstance(node, dict) else type(node).__name__

    sample = [json.loads(line) for line in (ct.CONTRACTS_DIR / "signaux" / ct.SAMPLES / "annatar-ctr3.jsonl")
              .read_text(encoding="utf-8").splitlines() if line.strip()]
    emitter = SignalEmitter(run_id="sample-run-1", scenario_name="sample-scenario", scenario_mitre="T1486",
                            target={"type": "azure_vm"}, resource_id=sample[0]["resource_id"], runs_dir=tmp_path)
    for line in sample:
        ctx = {k: v for k, v in line["context"].items() if k not in ("run_id", "scenario")}
        emitter.emit(event=line["event"], raw_signal=line["raw_signal"], metrics=ctx)
    written = [json.loads(line) for line in (tmp_path / "sample-run-1_signals.jsonl").read_text().splitlines()]
    assert [keys(w) for w in written] == [keys(s) for s in sample]
    assert [list(w)[0] for w in written] == ["signal_format"] * len(sample)


# ── the published signal schema (CTR3) ───────────────────────────────────────────────────────────

def _signal_schema():
    return ct.schema_document(ct.SIGNAL_SCHEMA)


def test_the_published_signal_schema_is_the_admissions():
    """schemas/signal.schema.json says what the code admits (`signal_schema_from_code`, built from
    glorfindel/signal_origin.py): the code stays the source, a schema that drifts from it is red."""
    import jsonschema

    from eregion_core.signals import SIGNAL_FORMAT
    published = _signal_schema()
    jsonschema.Draft7Validator.check_schema(published)
    assert ct.canonical_schema(published) == ct.canonical_schema(ct.signal_schema_from_code())
    assert published["version"] == ct.version_text(SIGNAL_FORMAT)


@pytest.mark.parametrize("name, changed", [
    ("_FIELDS", lambda so: {**so._FIELDS, "detection_missed": {**so._FIELDS["detection_missed"],
                                                               "raw_signal": ("failed_query",)}}),
    ("DURATION_BOUNDS_S", lambda so: {**so.DURATION_BOUNDS_S, "detection_max_s": 3600}),
    ("FORMAT_MAJORS", lambda so: (1, 2)),
    ("SEVERITIES", lambda so: so.SEVERITIES[:-1]),
    ("CHANNEL_EVENTS", lambda so: {"attack_started": "poll"}),
])
def test_the_published_signal_schema_follows_every_constant(monkeypatch, name, changed):
    from glorfindel import signal_origin as so
    monkeypatch.setattr(so, name, changed(so))
    assert ct.canonical_schema(_signal_schema()) != ct.canonical_schema(ct.signal_schema_from_code())


def _known_at_run_only(data: dict, refused: str) -> bool:
    """A refusal on what only the watch knows when it reads the line — no schema can say it: the
    moment around now, a technique (a text) it does not know, a workspace (a text) not of its config."""
    ttp = data.get("ttp")
    ws = (data.get("context") or {}).get("workspace_id") if isinstance(data.get("context"), dict) else None
    return (refused.startswith(("attack_time trop ancien", "attack_time dans le futur"))
            or (refused.startswith("technique «") and isinstance(ttp, str) and ttp != "")
            or (refused.startswith("workspace_id «") and isinstance(ws, str)))

_EDGES = [
    {}, {"signal_format": 2}, {"signal_format": 1.0}, {"signal_format": True}, {"signal_format": "1"},
    {"signal_format": None}, {"event": "recovery_complete"}, {"event": "fault_started"}, {"event": None},
    {"severity": "info"}, {"severity": ""}, {"severity": None}, {"severity": 3}, {"signal_id": None},
    {"signal_id": ""}, {"signal_id": 7}, {"signal_id": "a b"}, {"resource_type": "a b"}, {"resource_id": None},
    {"resource_id": 7}, {"ttp": None}, {"ttp": ""}, {"raw_signal": []}, {"context": "x"}, {"unknown": [1]},
    {"context": {"run_id": None}}, {"context": {"run_id": "a..b"}}, {"context": {"run_id": "-a"}},
    {"raw_signal": {"detection_timeout_s": 0}}, {"raw_signal": {"detection_timeout_s": True}},
    {"raw_signal": {"detection_timeout_s": None}}, {"raw_signal": {"detection_max_s": 86400}},
    {"raw_signal": {"attack_time": "now"}}, {"raw_signal": {"attack_time": True}},
]


def _signal_lines():
    """Every signal sample — the lines kept, each case at a bound — and each sample line changed by
    each edge: (line, now, workspaces)."""
    found = ct.samples(ct.by_name("signaux"))
    out = []
    for path in found:
        if path.name.endswith(".bornes.json"):
            now, workspaces, cases = _boundary_cases(path)
            out += [(case["line"], now, workspaces) for case in cases]
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                data = json.loads(line)
                raw, ctx = data.get("raw_signal") or {}, data.get("context") or {}
                now = float(raw["attack_time"]) + 60 if "attack_time" in raw else None
                workspaces = frozenset({str(ctx["workspace_id"]).lower()}) if ctx.get("workspace_id") else frozenset()
                out.append((data, now, workspaces))
                for edge in _EDGES:
                    changed = copy.deepcopy(data)
                    for key, value in edge.items():
                        if isinstance(value, dict) and isinstance(changed.get(key), dict):
                            changed[key] = {**changed[key], **value}
                        else:
                            changed[key] = value
                    out.append((changed, now, workspaces))
    return out


def test_the_published_signal_schema_and_the_admission_say_the_same():
    """On every sample and every edge: the schema takes a line exactly when the admission does —
    but for what only the watch knows at its run (the moment around now, its techniques, its
    workspaces), where the schema takes what the admission may refuse."""
    import jsonschema

    from glorfindel import signal_origin as so
    validator = jsonschema.Draft7Validator(_signal_schema())
    lines = _signal_lines()
    assert len(lines) > 60
    sides = set()
    for data, now, workspaces in lines:
        adm = so.admit(data, now=now, workspaces=workspaces)
        valid = validator.is_valid(data)
        if adm.signal is None and _known_at_run_only(data, adm.refused):
            assert valid, (data, adm.refused)
            continue
        assert valid is (adm.signal is not None), (data, adm.refused or "admitted",
                                                   [e.message for e in validator.iter_errors(data)][:2])
        sides.add(valid)
    assert sides == {True, False}


def _refusal(path) -> bool:
    """A refusal sample (CTR4): ``<name>.refus.yaml``, a form its readers refuse and say why."""
    return path.name.endswith(".refus.yaml")


def test_the_experiment_samples_are_read_by_the_schema_and_the_injectors():
    """Each sample valid under the schema, and read by the injector that plays it: Annatar's parser
    for a technique, Gothmog for a fault. A refusal sample (CTR4: the 0.6.14 technique without its
    ``schema_version``) refused by the schema and by its injector at the run, the reason said."""
    import yaml

    from annatar.runner.parser import ScenarioParser
    from eregion_core.experiment import validate_experiment_file
    from gothmog.runner.engine import load_fault
    kinds, statuses, refused = set(), set(), 0
    for path in ct.samples(ct.by_name("experience")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        kind = doc.get("kind", "technique")
        if _refusal(path):
            errors = validate_experiment_file(path)
            assert errors and errors[0].startswith("schema_version absent"), (path.name, errors)
            reader = load_fault if kind == "fault" else ScenarioParser().load
            with pytest.raises(ValueError, match="schema_version absent"):
                reader(str(path))
            refused += 1
            continue
        assert validate_experiment_file(path) == [], path.name
        if kind == "fault":
            assert load_fault(str(path))["kind"] == "fault"
        else:
            assert ScenarioParser().load(str(path)).name
        kinds.add(kind)
        statuses.add(doc.get("status"))
    assert kinds == {"technique", "fault"}
    assert "proven" in statuses and refused


def test_the_catalogue_samples_are_read_by_their_readers():
    """Each sample valid under its schema, its techniques read alike by Annatar's planner and
    Glorfindel's rule authoring — those of its `techniques:` lists, exactly: its faults by neither."""
    import yaml

    from annatar.campaign.catalog import load_catalog as annatar_catalog
    from eregion_core.experiment import validate_catalog
    from glorfindel.detection_authoring import load_catalog as glorfindel_catalog
    from eregion_core.exercise_plan import load_catalog as plan_catalog
    found = ct.samples(ct.by_name("catalogue"))
    assert found
    statuses, refused = set(), 0
    for path in found:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if _refusal(path):
            # CTR4: a catalogue of another major — every reader refuses it, reads nothing of it.
            (error,) = validate_catalog(path)
            assert error.startswith("technique catalog version"), (path.name, error)
            assert annatar_catalog(path) == {} and glorfindel_catalog(path) == {}, path.name
            with pytest.raises(ValueError, match="technique catalog version"):
                plan_catalog(path)
            refused += 1
            continue
        assert validate_catalog(path) == [], path.name
        written = {e["ttp"] for body in doc["resource_types"].values() for e in body.get("techniques") or []}
        assert any(body.get("faults") for body in doc["resource_types"].values()), f"{path.name}: no fault"
        techniques = annatar_catalog(path)
        assert written and set(techniques) == written, path.name
        assert set(glorfindel_catalog(path)) == written, path.name
        statuses |= {(kind, e.get("status")) for body in doc["resource_types"].values()
                     for kind in ("techniques", "faults") for e in body.get(kind) or []}
    # CTR4: a proven entry and a proven fault, each read; a catalogue of another major, refused.
    assert {("techniques", "proven"), ("faults", "proven")} <= statuses and refused


def test_the_adapter_samples_hold_the_interface():
    """An adapter written against the interface of its day builds, declares in the common
    vocabulary, accepts every call the interface's signatures allow, and each default of the
    interface it inherits does on it what the sample recorded (DEFAULTS): a default that starts to
    say « verified » where it said « no claim » turns it red."""
    from glorfindel.providers import interface as itf
    common = set(ct.interface_shape()["common_names"])
    held = {itf.CloudConnector: 0, itf.DetectionConnector: 0}
    for path in ct.samples(ct.by_name("fournisseur")):
        module = ct.load_module(path)
        for value in vars(module).values():
            for base in held:
                if isinstance(value, type) and issubclass(value, base) and value is not base \
                        and value.__module__ == module.__name__:
                    assert ct.adapter_refusals(value, base) == []
                    value()
                    seen = ct.defaults_seen(value, base, module.CALLS)
                    assert seen and seen == module.DEFAULTS[value.__name__], f"{path.name}, {value.__name__}"
                    held[base] += 1
                    if base is itf.CloudConnector:
                        declared = itf.capabilities_of(value())      # CTR5: its major read, refused if another
                        assert {c.name for c in declared.capabilities} <= common
                        assert ct.attributes_unset(value(), base) == []   # CTR5: what the core reads, set
    assert all(held.values()), held


def test_an_adapter_that_refuses_a_call_of_the_interface_is_said():
    from glorfindel.providers import interface as itf

    class Short(itf.DetectionConnector):
        def poll_alert(self, query, since, timeout_s):          # no interval_s, no match_row
            return None

    class Half(itf.DetectionConnector):
        pass

    said = ct.adapter_refusals(Short, itf.DetectionConnector)
    assert len(said) == 1 and "Short.poll_alert: refuses a call the interface allows" in said[0]
    assert "abstract, not implemented: poll_alert" in ct.adapter_refusals(Half, itf.DetectionConnector)[0]
