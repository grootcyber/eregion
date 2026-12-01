"""ENG1g (#1444): M9007 translates a configuration refusal that cycle memory returns to the model."""

MUTANTS = [
    ("M9007", "a strict configuration refusal translated in the cycle's outcome (ENG1g)", "glorfindel/config.py",
     '        raise ConfigError(f"{cfg_path} refusé — {exc}") from exc\n',
     '        raise ConfigError(f"{cfg_path} rejected — {exc}") from exc\n'),
]

TESTS = {
    "M9007": "tests/unit/test_french_output.py::test_configuration_refusal_reaches_cycle_memory_verbatim",
}
