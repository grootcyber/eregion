"""CTR2 (#1350): the register of the public contracts — their numbers, the canonical fingerprint of
each one's shape, its table, its samples and who reads them. Read by tests/unit/test_contracts.py
(and, tomorrow, by the release gate: CTR6). No Azure, no LLM; nothing here runs in the product.

The four contracts (Q1, docs/design/contrats-publics.md, §3 and the answers of 30/11 in §6), each
reduced to what crosses a boundary:
- ``signaux``: the line of the runs/ channel as the watch admits it (Q5) — the envelope
  (eregion_core/signals.py) and glorfindel/signal_origin.py's events, fields, forms and bounds;
  its number, ``SIGNAL_FORMAT``. Gothmog's lines are out of it (Q6);
- ``experience``: schemas/experiment.schema.json, whole; its number, the schema's ``version``;
- ``catalogue``: the catalogue's form — its schema and the ready statuses (``is_ready``) — never its
  entries (Q8); its number, its schema's ``version``;
- ``fournisseur``: the provider interface (glorfindel/providers/interface.py), what an adapter of the
  repository holds (Q9); its number, ``INTERFACE_VERSION``.

Each number is ``MAJOR.MINOR``, the contract's own (Q2). Its table, tests/contracts/<name>/empreintes.json,
maps each number to the fingerprint of the shape it had: one file per contract, so CTR3, CTR4 and
CTR5, which run side by side, never edit the same one. What a fingerprint ignores: descriptions,
titles, comments, examples, the order of keys and of what is a set (required, enum, allOf…).

The rule (Q3, Q4, Q12; docs/sessions.md, « Les contrats publics »): frozen at the release 1.0.0;
until then a lot that changes a contract rewrites the line 1.0 of its table and its samples, the
number unmoved, and says so in its fragment.
"""
from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import inspect
import json
import re
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_DIR = ROOT / "tests" / "contracts"
TABLE = "empreintes.json"
SAMPLES = "echantillons"
RULE = "docs/sessions.md, « Les contrats publics »"
_VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")

# ── the canonical form of a JSON Schema ──────────────────────────────────────────────────────────

# What says, never what decides: out of the fingerprint.
_ANNOTATIONS = frozenset({"description", "title", "$comment", "examples"})
# A mapping of names to schemas: the names are the shape, each value a schema.
_NAMED = frozenset({"properties", "patternProperties", "definitions", "$defs"})
# A schema, or (``items``) a list of schemas whose order is the shape.
_ONE = frozenset({"items", "additionalProperties", "additionalItems", "contains", "propertyNames",
                  "not", "if", "then", "else"})
# Lists whose order says nothing.
_SCHEMA_SETS = frozenset({"allOf", "anyOf", "oneOf"})
_VALUE_SETS = frozenset({"required", "enum", "type"})


def _dump(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(shape) -> str:
    """The sha256 of a shape, its keys sorted, written compact."""
    return hashlib.sha256(_dump(shape).encode("utf-8")).hexdigest()


def canonical_schema(node):
    """What a JSON Schema accepts and refuses, without what it only says. A value that is not a
    schema (``default``, ``const``, ``enum``…) is kept whole: a property named ``description`` is a
    field, never an annotation."""
    if not isinstance(node, dict):
        return node                                   # a boolean schema
    out = {}
    for key, value in node.items():
        if key in _ANNOTATIONS:
            continue
        if key in _NAMED and isinstance(value, dict):
            out[key] = {name: canonical_schema(sub) for name, sub in value.items()}
        elif key in _ONE:
            out[key] = ([canonical_schema(s) for s in value] if isinstance(value, list)
                        else canonical_schema(value))
        elif key in _SCHEMA_SETS and isinstance(value, list):
            out[key] = sorted((canonical_schema(s) for s in value), key=_dump)
        elif key == "dependencies" and isinstance(value, dict):
            out[key] = {name: sorted(dep) if isinstance(dep, list) else canonical_schema(dep)
                        for name, dep in value.items()}
        elif key in _VALUE_SETS and isinstance(value, list):
            out[key] = sorted(value, key=_dump)
        else:
            out[key] = value
    return out


def schema_document(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def schema_shape(doc: dict):
    """A contract's schema without its own number (the root ``version``): the number is the table's
    key, the shape its value."""
    return canonical_schema({k: v for k, v in doc.items() if k != "version"})


# ── the shape of each contract ───────────────────────────────────────────────────────────────────

def _required(f: dataclasses.Field) -> bool:
    return f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING


def _annotation(value):
    """An annotation as it is written: a text under ``from __future__ import annotations`` (every
    module of a contract), None when there is none."""
    if value is inspect.Parameter.empty:
        return None
    return value if isinstance(value, str) else getattr(value, "__name__", repr(value))


def _fields(cls) -> list:
    """A dataclass's fields: each one's name, type, whether it is required, its default."""
    return [[f.name, _annotation(f.type), _required(f), None if _required(f) else
             repr(f.default if f.default is not dataclasses.MISSING else f.default_factory())]
            for f in dataclasses.fields(cls)]


def signal_shape():
    """The line of the runs/ channel, as the watch admits it (Q5): the envelope's fields and which
    are required, the events and what the watch does with each, their fields, the forms, the bounds."""
    from eregion_core.signals import SIGNAL_FORMAT_FIELD, Signal
    from glorfindel import signal_origin as so
    return {
        "envelope": _fields(Signal),
        "events": dict(so.CHANNEL_EVENTS),
        "fields": {event: {part: sorted(names) for part, names in parts.items()}
                   for event, parts in so._FIELDS.items()},
        "top": sorted(so._TOP),
        "severities": sorted(so.SEVERITIES),
        "forms": {"run_id": so._RUN_ID.pattern, "signal_id": so._SIGNAL_ID.pattern,
                  "resource_type": so._RESOURCE_TYPE.pattern},
        "bounds": {"attack_time_max_age_s": so.ATTACK_TIME_MAX_AGE_S,
                   "attack_time_future_s": so.ATTACK_TIME_FUTURE_S,
                   "durations_s": dict(so.DURATION_BOUNDS_S)},
        # CTR3: the number the line carries — its field, what its absence reads as, the majors read.
        "format": {"field": SIGNAL_FORMAT_FIELD, "absent": so.FORMAT_ABSENT, "majors": sorted(so.FORMAT_MAJORS)},
    }


SIGNAL_SCHEMA = ROOT / "schemas" / "signal.schema.json"


def _optional(pattern: str, lookahead: str = "") -> dict:
    """A field of a bounded form that may be absent, null or "" (as `admit` reads it): the form in
    full, anchored."""
    return {"type": ["string", "null"], "pattern": f"^{lookahead}(?:{pattern})?$"}


def signal_schema_from_code() -> dict:
    """What schemas/signal.schema.json must say, built from the admission's constants (CTR3): the
    code stays the source, the published schema is held equal to it (test_contracts.py). What only
    the watch knows at its run — the moment around now, the techniques it knows, the workspaces of
    its config — no schema can say: a type there, and the published schema's descriptions say the rest."""
    from eregion_core.signals import SIGNAL_FORMAT, SIGNAL_FORMAT_FIELD
    from glorfindel import signal_origin as so
    durations = {name: {"type": "number", "exclusiveMinimum": 0, "maximum": bound}
                 for name, bound in so.DURATION_BOUNDS_S.items()}
    run_id = _optional(so._RUN_ID.pattern, lookahead=r"(?!.*\.\.)")
    known = {"attack_time": {"type": "number"}, "run_id": run_id,
             "workspace_id": {"type": ["string", "null"]}, **durations}
    rules = []
    for event, parts in so._FIELDS.items():
        then = {part: {"properties": {name: known.get(name, {}) for name in names}}
                for part, names in parts.items()}
        rules.append({"if": {"required": ["event"], "properties": {"event": {"const": event}}},
                      "then": {"properties": then}})
    top = {name: {} for name in so._TOP}
    top.update({
        "signal_id": _optional(so._SIGNAL_ID.pattern),
        "resource_type": _optional(so._RESOURCE_TYPE.pattern),
        "severity": {"enum": [*so.SEVERITIES, "", None]},
        "resource_id": {"type": "string"},
        "ttp": {"type": "string", "minLength": 1},
        "event": {"enum": list(so.CHANNEL_EVENTS)},
        "raw_signal": {},
        "context": {},
        SIGNAL_FORMAT_FIELD: {"type": "integer", "enum": list(so.FORMAT_MAJORS)},
    })
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$id": "https://github.com/grootcyber/eregion/schemas/signal.schema.v1.json",
        "version": f"{SIGNAL_FORMAT[0]}.{SIGNAL_FORMAT[1]}",
        "type": "object",
        "required": ["event", "ttp"],
        "properties": top,
        "allOf": rules,
    }


def experiment_shape():
    from eregion_core.experiment import EXPERIMENT_SCHEMA
    return schema_shape(schema_document(EXPERIMENT_SCHEMA))


def catalogue_shape():
    """The catalogue's form (Q8): its schema, and the statuses ``is_ready`` takes — never its entries."""
    from eregion_core.experiment import CATALOG_SCHEMA, READY_STATUSES
    return {"schema": schema_shape(schema_document(CATALOG_SCHEMA)), "ready": sorted(READY_STATUSES)}


def _params(fn) -> list:
    """A signature: each parameter, its kind, its type, its default (or none)."""
    return [[p.name, p.kind.name, _annotation(p.annotation), None if p.default is p.empty else repr(p.default)]
            for p in inspect.signature(fn).parameters.values()]


def _returns(fn):
    """What a signature says it returns."""
    return _annotation(inspect.signature(fn).return_annotation)


def class_shape(cls) -> dict:
    """What a class of the interface declares, its own members only: each public method (its kind,
    its signature and what it returns, abstract or not), each public attribute (its type, its
    default), and ``__init__`` when the class declares one (a dataclass's is its fields). What a
    method's body does is not its shape: the defaults are held by the samples (``outcome``)."""
    members = {}
    annotations = vars(cls).get("__annotations__", {})
    for name, raw in vars(cls).items():
        if name.startswith("_") and not (name == "__init__" and not dataclasses.is_dataclass(cls)):
            continue
        if isinstance(raw, (classmethod, staticmethod)):
            fn, kind = raw.__func__, type(raw).__name__
        elif isinstance(raw, property):
            fn, kind = raw.fget, "property"
        elif callable(raw):
            fn, kind = raw, "method"
        else:
            members[name] = {"kind": "attribute", "type": _annotation(annotations.get(name, inspect.Parameter.empty)),
                             "default": repr(raw)}
            continue
        members[name] = {"kind": kind, "params": _params(fn), "returns": _returns(fn),
                         "abstract": bool(getattr(fn, "__isabstractmethod__", False))}
    if dataclasses.is_dataclass(cls):
        names = {f.name for f in dataclasses.fields(cls)}
        members = {k: v for k, v in members.items() if k not in names}
        members["(fields)"] = _fields(cls)
        members["(frozen)"] = cls.__dataclass_params__.frozen
    else:
        # An attribute declared without a value (CTR5: `dry_run`, `read_only`, `account_id`): each instance
        # of an adapter sets it — required, no default.
        for name, kind in annotations.items():
            if not name.startswith("_") and name not in vars(cls):
                members[name] = {"kind": "attribute", "type": _annotation(kind), "default": None, "required": True}
    return members


def interface_classes(cls) -> list:
    """``cls`` and what it inherits from the interface's own modules (CTR5: the verifications and the
    hooks, glorfindel/providers/declared.py), the most basic first."""
    return [k for k in reversed(cls.__mro__) if k.__module__ in INTERFACE_MODULES]


def declared_shape(cls) -> dict:
    """A class of the interface whole: its members and those it inherits from the interface's modules,
    each as ``class_shape`` says it — a member it redeclares, its own."""
    members = {}
    for k in interface_classes(cls):
        members.update(class_shape(k))
    return members


def required_attributes(base) -> list[str]:
    """The attributes of the interface class ``base`` an adapter's instance must set (no default)."""
    return sorted(n for n, m in declared_shape(base).items() if m.get("kind") == "attribute" and m.get("required"))


# The modules the provider interface is written in.
INTERFACE_MODULES = ("glorfindel.providers.interface", "glorfindel.providers.declared")


def interface_shape():
    """The provider interface (Q9): the two connectors whole (CTR5: what they inherit of the interface's
    modules — the verifications, the hooks), the capabilities' form, the common names, how a provider's
    declaration is read, what stays out of the contract, and what the readiness says of a member left
    to its default."""
    from glorfindel.providers import declared
    from glorfindel.providers import interface as itf
    return {
        "cloud": declared_shape(itf.CloudConnector),
        "detection": declared_shape(itf.DetectionConnector),
        "capability": class_shape(itf.Capability),
        "provider_capabilities": class_shape(itf.ProviderCapabilities),
        "common_names": sorted(v for k, v in vars(itf).items() if k.isupper() and isinstance(v, str)),
        "capabilities_of": _params(itf.capabilities_of),
        "out_of_contract": sorted(itf.OUT_OF_CONTRACT),
        "verifies": sorted(declared.VERIFIES),
        "follows": sorted(declared.FOLLOWS),
    }


# ── the numbers ──────────────────────────────────────────────────────────────────────────────────

def version_text(value) -> str:
    """``MAJOR.MINOR`` from a pair of integers or from the text itself; "" when it is neither."""
    if isinstance(value, tuple) and len(value) == 2 and all(
            isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in value):
        return f"{value[0]}.{value[1]}"
    if isinstance(value, str) and _VERSION.fullmatch(value):
        return value
    return ""


def version_key(text: str) -> tuple[int, int]:
    major, minor = text.split(".")
    return int(major), int(minor)


def _signal_version():
    from eregion_core.signals import SIGNAL_FORMAT
    return SIGNAL_FORMAT


def _experiment_version():
    from eregion_core.experiment import EXPERIMENT_SCHEMA
    return schema_document(EXPERIMENT_SCHEMA).get("version")


def _catalogue_version():
    from eregion_core.experiment import CATALOG_SCHEMA
    return schema_document(CATALOG_SCHEMA).get("version")


def _interface_version():
    from glorfindel.providers.interface import INTERFACE_VERSION
    return INTERFACE_VERSION


@dataclasses.dataclass(frozen=True)
class Contract:
    name: str              # its directory under tests/contracts/
    where: str             # where its number lives
    number: Callable       # its number, as written there
    shape: Callable        # its shape today
    samples: tuple         # the patterns of its samples, each read by its own reader


CONTRACTS = (
    Contract("signaux", "eregion_core/signals.py, SIGNAL_FORMAT", _signal_version, signal_shape,
             ("*.jsonl", "*.bornes.json")),
    Contract("experience", "schemas/experiment.schema.json, version", _experiment_version,
             experiment_shape, ("*.yaml",)),
    Contract("catalogue", "schemas/technique_catalog.schema.json, version", _catalogue_version,
             catalogue_shape, ("*.yaml",)),
    Contract("fournisseur", "glorfindel/providers/interface.py, INTERFACE_VERSION", _interface_version,
             interface_shape, ("*.py",)),
)


def by_name(name: str) -> Contract:
    return next(c for c in CONTRACTS if c.name == name)


# ── the freeze (Q12) ─────────────────────────────────────────────────────────────────────────────

def package_version(root: Path = ROOT) -> str:
    import tomllib
    return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def frozen(release: str) -> bool:
    """The contracts are frozen from the release 1.0.0 on (Q12): before, a 0.x."""
    major = re.match(r"\d+", str(release or ""))
    return bool(major) and int(major.group()) >= 1


# ── the table, and what a contract's shape is compared to ────────────────────────────────────────

def table(name: str, contracts_dir: Path = CONTRACTS_DIR) -> dict[str, str]:
    """The contract's table, {number: fingerprint}. Raises when it is not one."""
    doc = json.loads((Path(contracts_dir) / name / TABLE).read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("contract") != name or not isinstance(doc.get("versions"), dict):
        raise ValueError(f"{name}/{TABLE}: not the table of the contract {name}")
    return dict(doc["versions"])


def rule_text(release: str) -> str:
    if not frozen(release):
        return (f"before the freeze (the release 1.0.0, Q12), rewrite the line 1.0 of its table and its "
                f"samples, the number unmoved, and say so in the lot's fragment ({RULE})")
    return (f"an addition takes the next minor, a break the next major, a safety tightening of the "
            f"signals only a minor said « (safety) », under the two conditions of the rule; add its "
            f"line, never rewrite one ({RULE})")


def drift(contract: Contract, contracts_dir: Path = CONTRACTS_DIR, release: str | None = None) -> str:
    """Why the contract's number and shape disagree with its table, or "" when they agree."""
    release = package_version() if release is None else release
    number = version_text(contract.number())
    if not number:
        return (f"contract « {contract.name} »: its number {contract.number()!r} ({contract.where}) is "
                f"not MAJOR.MINOR ({RULE})")
    versions = table(contract.name, contracts_dir)
    bad = [k for k in versions if not version_text(k)]
    if bad:
        return f"contract « {contract.name} »: its table holds {bad!r}, not MAJOR.MINOR ({RULE})"
    if number not in versions:
        return (f"contract « {contract.name} »: its number {number} ({contract.where}) has no line in "
                f"tests/contracts/{contract.name}/{TABLE}; {rule_text(release)}")
    highest = max(versions, key=version_key)
    if number != highest:
        return (f"contract « {contract.name} »: its number {number} is below {highest}, a line of its "
                f"table: a number never goes down ({RULE})")
    seen = fingerprint(contract.shape())
    if versions[number] != seen:
        return (f"contract « {contract.name} » {number}: its shape changed (fingerprint {seen}, its table "
                f"says {versions[number]}); {rule_text(release)}")
    return ""


def unfrozen_refusal(contract: Contract, contracts_dir: Path = CONTRACTS_DIR) -> str:
    """Before the freeze, every contract at 1.0, its table one line (Q12): "" when it is so."""
    number = version_text(contract.number())
    versions = table(contract.name, contracts_dir)
    if number != "1.0" or set(versions) != {"1.0"}:
        return (f"contract « {contract.name} »: number {number}, table {sorted(versions)} — before the "
                f"freeze (the release 1.0.0, Q12) a contract stays 1.0 and its table holds that line "
                f"only, rewritten ({RULE})")
    return ""


# ── the samples ──────────────────────────────────────────────────────────────────────────────────

def samples(contract: Contract, contracts_dir: Path = CONTRACTS_DIR) -> list[Path]:
    """The contract's samples its readers read: every file of its directory of one of its patterns."""
    where = Path(contracts_dir) / contract.name / SAMPLES
    return sorted({path for pattern in contract.samples for path in where.glob(pattern)})


def outcome(call):
    """What a call does, as a sample records it: {"returns": its repr} or {"raises": "Type: message"}."""
    try:
        return {"returns": repr(call())}
    except Exception as exc:                                  # what a default says by raising
        return {"raises": f"{type(exc).__name__}: {exc}"}


def defaults_seen(cls, base, calls: dict) -> dict:
    """What each public method of ``base`` that ``cls`` inherits as is (a default of the interface)
    does on an instance of ``cls``, called with the sample's fixed arguments ``calls[name]``. A
    default the sample gives no arguments for is said as such, never skipped."""
    seen = {}
    for name, member in declared_shape(base).items():
        if member.get("kind") not in ("method", "classmethod") or member.get("abstract") or name == "__init__":
            continue
        if any(name in vars(k) for k in cls.__mro__[:cls.__mro__.index(base)]):
            continue                                          # the adapter's own: not a default
        if name not in calls:
            seen[name] = {"unrecorded": "the sample gives no arguments for this default"}
            continue
        target = getattr(cls if member["kind"] == "classmethod" else cls(), name)
        seen[name] = outcome(lambda: target(**calls[name]))
    return seen


def load_module(path: Path):
    """A sample adapter, loaded as the core would import one."""
    name = f"_contract_sample_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def adapter_refusals(cls, base) -> list[str]:
    """What an adapter of the interface class ``base`` does not hold: an abstract method left out,
    or a call the interface's signature allows that the adapter's refuses — its required parameters
    by position, each optional one by name."""
    out = []
    missing = sorted(getattr(cls, "__abstractmethods__", ()))
    if missing:
        out.append(f"{cls.__name__}: abstract, not implemented: {', '.join(missing)}")
    for name, member in declared_shape(base).items():
        if member.get("kind") not in ("method", "classmethod"):
            continue
        # Read on the class: a method's signature starts with `self`, a classmethod's is bound.
        params = list(inspect.signature(getattr(base, name)).parameters.values())
        lead = [None] if member["kind"] == "method" else []
        if lead:
            params = params[1:]
        positional = [None for p in params if p.default is p.empty
                      and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        named = {p.name: None for p in params if p.default is not p.empty or p.kind is p.KEYWORD_ONLY}
        try:
            inspect.signature(getattr(cls, name)).bind(*lead, *positional, **named)
        except TypeError as exc:
            out.append(f"{cls.__name__}.{name}: refuses a call the interface allows ({exc})")
    return out


def attributes_unset(instance, base) -> list[str]:
    """The attributes the interface class ``base`` declares without a default that ``instance`` does
    not set (CTR5: `dry_run`, `read_only`, `account_id`, which the core reads)."""
    return [f"{type(instance).__name__}: does not set {name}" for name in required_attributes(base)
            if not hasattr(instance, name)]
