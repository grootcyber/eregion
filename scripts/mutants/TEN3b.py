"""TEN3b (#1430): the workstation reviews dedicated bindings against the operator's config."""
HOST = "infra/glorfindel-host/host_client_rules.py"
_T = "tests/unit/test_host_client_rules.py::test_the_cli_reports_dedicated_binding_from_the_operator_config"

MUTANTS = [
    ("M8975", "the workstation ignores the operator's config when resolving dedicated backends (TEN3b)", HOST,
     "glorfindel_cfg=operator_cfg,", "glorfindel_cfg=None,"),
    ("M8976", "an unreadable operator config is treated as proof a dedicated backend is absent (TEN3b)", HOST,
     "dedicated_backends_known=operator_cfg is not None", "dedicated_backends_known=True"),
]
TESTS = {
    "M8975": f"{_T}[declared]",
    "M8976": f"{_T}[unreadable]",
}
