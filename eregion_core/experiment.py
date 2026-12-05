"""Validate experiments and the technique catalog against their versioned schemas (E1).

One schema (``schemas/experiment.schema.json``) describes a technique and a fault with
the same shape: ``kind`` absent means ``technique``, ``engine`` absent means
``local-script``, so the existing Annatar scenarios validate unchanged. The catalog
(``schemas/technique_catalog.schema.json``) now holds faults too, in their own ``faults``
list: a fault has no ATT&CK id, and the technique loaders of Annatar and Glorfindel read
``techniques`` only. A technique on another engine than local-script (Stratus, Atomic) is run
by its ``engine_ref`` and needs no steps.

The contract (CTR4, #1604): every experiment says the version of the schema it is written
against (``schema_version: "1"``, required), and each injector applies the schema **at the
run** — Annatar's parser and Gothmog's ``load_fault`` call ``run_refusals`` before anything
reaches the cloud: an experiment without its number, or of another, is refused with its
reason, never guessed. The schema is **never read at the plan**: the campaign synthesizer
materializes a scenario with the parser's own checks only (``schema=False``), by choice —
the plan does not depend on the schema (M120). ``jsonschema`` is imported lazily; at the run,
a schema that cannot be applied refuses the run (``run_refusals`` fails closed).

The catalogue says its major in ``version`` (``"1"``); every reader asks ``catalog_refusal``
and reads nothing of a catalogue of another major.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"
EXPERIMENT_SCHEMA = SCHEMA_DIR / "experiment.schema.json"
CATALOG_SCHEMA = SCHEMA_DIR / "technique_catalog.schema.json"
CATALOG = SCHEMA_DIR.parent / "technique_catalog.yaml"

# The status of a catalogue entry (STM1g, #894): ``planned`` — nothing runs it yet;
# ``implemented`` — an injector plays it; ``proven`` — measured on the bench (STM1), a notch
# above: a proven entry stays an implementation, never counted less. Every reader of the
# status asks ``is_ready`` — never the word ``implemented`` alone (tests/unit/test_catalog_ready.py
# reads the code for it): an entry turned ``proven`` would otherwise vanish from the coverage,
# the indicators, the board, the drills and the rules proposed.
READY_STATUSES = ("implemented", "proven")


def is_ready(status: Any) -> bool:
    """True when a catalogue entry's status says an injector plays it: ``implemented`` or
    ``proven``. ``planned``, unknown, absent or not a string: False."""
    return isinstance(status, str) and status in READY_STATUSES


@lru_cache(maxsize=None)
def _schema(path: str) -> dict:
    return json.loads(Path(path).read_text())


def _errors(instance: Any, schema_path: Path) -> list[str]:
    from jsonschema import Draft7Validator

    validator = Draft7Validator(_schema(str(schema_path)))
    out = []
    for err in sorted(validator.iter_errors(instance), key=lambda e: list(e.path)):
        where = "/".join(str(p) for p in err.path) or "(root)"
        out.append(f"{where}: {err.message}")
    return out


EXPERIMENT_VERSION_FIELD = "schema_version"
# How the refusal of an experiment without its number begins: a campaign planned before CTR4
# reads it to tell the operator to plan it again (annatar/campaign/runner.py).
UNNUMBERED = "schema_version absent"
# The experiment schema versions this Eregion reads, as written (a quoted text, CTR4).
EXPERIMENT_MAJORS = ("1",)
# The catalogue majors this Eregion reads: ``version`` is "1" (or "1.<minor>", the 0.6.14 form).
CATALOG_MAJORS = ("1",)


def experiment_version_refusal(doc: Any) -> str:
    """Why an experiment's version is refused — "" when it says one this Eregion reads.

    Absent is refused (CTR4): an experiment says the schema it is written against, it is
    never guessed. A number (``schema_version: 1``) is not the text "1"."""
    if not isinstance(doc, dict):
        return "an experiment is a YAML mapping of its fields"
    if EXPERIMENT_VERSION_FIELD not in doc:
        return (
            f"{UNNUMBERED}: an experiment says the version of the experiment schema "
            'it is written against — add schema_version: "1" (CTR4)'
        )
    version = doc.get(EXPERIMENT_VERSION_FIELD)
    if not isinstance(version, str) or version not in EXPERIMENT_MAJORS:
        return (
            f"schema_version {version!r}: this Eregion reads experiments of version '1' "
            "(the text, quoted) — write it so, or update Eregion to read this version"
        )
    return ""


def validate_experiment(doc: Any) -> list[str]:
    """Schema errors for one experiment (a loaded scenario or fault YAML); [] if valid.

    The version first: an experiment of no version, or of another, is refused for that alone
    — its fields are those of a schema this Eregion does not read."""
    refusal = experiment_version_refusal(doc)
    if refusal:
        return [refusal]
    return _errors(doc, EXPERIMENT_SCHEMA)


def run_refusals(doc: Any) -> list[str]:
    """The schema applied at the run (CTR4): its errors, [] when the experiment is valid.

    Fails closed: a schema that cannot be applied (``jsonschema`` absent, ``schemas/`` not
    shipped) refuses the run — an experiment is never played unvalidated."""
    try:
        return validate_experiment(doc)
    except Exception as e:  # noqa: BLE001 — any failure to validate refuses
        return [
            f"the experiment schema could not be applied ({type(e).__name__}: {e}) — "
            "the run is refused, never played unvalidated"
        ]


def catalog_refusal(doc: Any) -> str:
    """Why a technique catalogue is refused by its readers — "" when its major is read.

    ``version`` says the catalogue's major (``"1"``; ``"1.0"``, its 0.6.14 form, is major 1).
    Absent, not a text, or another major: refused — a reader reads nothing of it rather than
    a format it does not know (CTR4)."""
    if not isinstance(doc, dict):
        return "the technique catalog is a YAML mapping"
    version = doc.get("version")
    major = re.fullmatch(r"(0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))?", version) if isinstance(version, str) else None
    if major is None or major.group(1) not in CATALOG_MAJORS:
        return (
            f"technique catalog version {version!r}: this Eregion reads the catalog's major "
            "'1' — write version: \"1\", or update Eregion to read this one"
        )
    return ""


def validate_experiment_file(path: str | Path) -> list[str]:
    try:
        doc = yaml.safe_load(Path(path).read_text())
    except (OSError, yaml.YAMLError) as e:
        return [f"could not read {path}: {e}"]
    return validate_experiment(doc)


def validate_catalog(path: str | Path = CATALOG) -> list[str]:
    """Schema errors for the technique/fault catalog; [] if valid."""
    try:
        doc = yaml.safe_load(Path(path).read_text())
    except (OSError, yaml.YAMLError) as e:
        return [f"could not read {path}: {e}"]
    refusal = catalog_refusal(doc)
    if refusal:
        return [refusal]
    return _errors(doc, CATALOG_SCHEMA)
