"""CTR4 (#1604): the experiment contract and the catalogue contract, read where they are used.

An experiment says its ``schema_version`` (required), and the schema is applied at the run — by
Annatar's parser and by Gothmog's ``load_fault`` — failing closed when it cannot be applied; never
at the plan (M120 stays). The catalogue says its major, and each of its readers refuses another.
``proven`` is a status the experiment schema takes. The injectors' image carries ``schemas/``.

M9788: Annatar's parser that skips the schema at the run; M9789: Gothmog's that skips it;
M9790: a schema that cannot be applied lets the run through; M9791: an experiment without its
number accepted; M9792: a catalogue of major 2 read as its own; M9793–M9795: Annatar's planner,
Glorfindel's rule authoring and the console's `/api/catalog` that read it all the same; M9796:
`proven` refused by the experiment schema; M9797: the image without ``schemas/``.

After the review r1: M9826: an empty ``engine_ref`` accepted by the schema (the guard the parser held
before CTR4, lost); M9827: a blank one (spaces only) accepted."""
EXP = "eregion_core/experiment.py"
_S = "tests/unit/test_experiment_schema.py::"
_MAJOR = f"{_S}test_every_reader_refuses_a_catalogue_of_another_major_and_says_it"

MUTANTS = [
    ("M9788", "Annatar's parser never applies the schema at the run: a scenario without its "
              "schema_version played (CTR4)",
     "annatar/runner/parser.py",
     "        if schema:\n            errors.extend(run_refusals(data))\n",
     "        if False:\n            errors.extend(run_refusals(data))\n"),
    ("M9789", "Gothmog's load_fault never applies the schema at the run: a fault without its "
              "schema_version played (CTR4)",
     "gothmog/runner/engine.py",
     "    errors = run_refusals(doc) + fault_errors(doc)\n",
     "    errors = fault_errors(doc)\n"),
    ("M9790", "a schema that cannot be applied (jsonschema or schemas/ absent) lets the run through "
              "unvalidated (CTR4)",
     EXP,
     "    except Exception as e:  # noqa: BLE001 — any failure to validate refuses\n        return [\n",
     "    except Exception as e:  # noqa: BLE001 — any failure to validate refuses\n"
     "        return [] if True else [\n"),
    ("M9791", "an experiment without its schema_version is not refused for that, its reason never "
              "said (CTR4)",
     EXP,
     "    if EXPERIMENT_VERSION_FIELD not in doc:\n        return (\n",
     "    if EXPERIMENT_VERSION_FIELD not in doc:\n        return \"\" and (\n"),
    ("M9792", "a catalogue of another major read as major 1 by every reader (CTR4)",
     EXP,
     "    if major is None or major.group(1) not in CATALOG_MAJORS:\n",
     "    if major is None:\n"),
    ("M9793", "Annatar's planner reads a catalogue of another major as its own (CTR4)",
     "annatar/campaign/catalog.py",
     "        refusal = catalog_refusal(data)\n        if refusal:\n",
     "        refusal = catalog_refusal(data)\n        if False:\n"),
    ("M9794", "Glorfindel's rule authoring reads a catalogue of another major as its own (CTR4)",
     "glorfindel/detection_authoring.py",
     "        refusal = catalog_refusal(data)\n        if refusal:\n",
     "        refusal = catalog_refusal(data)\n        if False:\n"),
    ("M9795", "the console's /api/catalog lists a catalogue of another major as its own (CTR4)",
     "eregion_console/catalog_view.py",
     "    refusal = catalog_refusal(data)      # CTR4: another major, nothing of it read\n    if refusal:\n",
     "    refusal = catalog_refusal(data)      # CTR4: another major, nothing of it read\n    if False:\n"),
    ("M9796", "the experiment schema refuses a proven experiment (CTR4)",
     "schemas/experiment.schema.json",
     '"enum": ["implemented", "planned", "proven"] }',
     '"enum": ["implemented", "planned"] }'),
    ("M9797", "the injectors' image without schemas/: every run refused there, found only at the "
              "build (CTR4)",
     "annatar/Dockerfile",
     "COPY schemas/ schemas/\n",
     "# schemas/ not copied\n"),
    ("M9826", "the experiment schema accepts an empty engine_ref: a run reaches the watch's gate and "
              "the confirmation with an engine that runs nothing (CTR4, r1)",
     "schemas/experiment.schema.json",
     '      "minLength": 1,\n      "pattern": "\\\\S",\n      "description": "The engine\'s identifier',
     '      "description": "The engine\'s identifier'),
    ("M9827", "the experiment schema accepts a blank engine_ref, spaces only (CTR4, r1)",
     "schemas/experiment.schema.json",
     '      "minLength": 1,\n      "pattern": "\\\\S",\n      "description": "The engine\'s identifier',
     '      "minLength": 1,\n      "description": "The engine\'s identifier'),
]

TESTS = {
    "M9788": f"{_S}test_annatar_refuses_an_unnumbered_scenario_at_the_run_with_the_reason "
             f"{_S}test_annatar_refuses_at_the_run_what_the_schema_refuses",
    "M9789": f"{_S}test_gothmog_refuses_an_unnumbered_fault_at_the_run_with_the_reason",
    "M9790": f"{_S}test_the_run_refuses_when_the_schema_cannot_be_applied",
    "M9791": f"{_S}test_an_experiment_without_its_version_is_refused_with_the_reason",
    "M9792": _MAJOR,
    "M9793": _MAJOR,
    "M9794": f"{_MAJOR} {_S}test_the_glorfindel_reader_says_the_refusal",
    "M9795": _MAJOR,
    "M9796": f"{_S}test_proven_validates_in_both_schemas",
    "M9797": "tests/unit/test_image_check.py::test_the_injectors_image_copies_the_schemas",
    "M9826": f"{_S}test_an_empty_or_blank_engine_ref_is_refused_by_the_schema "
             f"{_S}test_annatar_refuses_an_empty_engine_ref_at_validate_and_at_the_run_before_the_watch",
    "M9827": f"{_S}test_an_empty_or_blank_engine_ref_is_refused_by_the_schema "
             f"{_S}test_annatar_refuses_an_empty_engine_ref_at_validate_and_at_the_run_before_the_watch",
}
