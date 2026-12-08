"""EPH1b (#1887): a blank in TOPO refused like an empty element. make splits the list of topologies on
every blank (a tab, a newline, \\r, \\v, \\f too), the recipes' awk on commas alone: `TOPO=$'ephemeral\\t'`
passed the check of EPH1 (a space only), gave ephemeral's -target, and topo_filter=["ephemeral\\t"]
turned the topology off: with the disposable VMs alive, the targeted apply planned their destruction (the
third review of EPH1). M6025-M6027, measured by tests/unit/test_bench_ephemeral.py on the calls a fake
terraform and a fake az record (`calls == []`), never a marker.
"""
MK = "Makefile"
_T = "tests/unit/test_bench_ephemeral.py"
_ARG = f"{_T}::test_a_topo_with_an_empty_element_is_refused_before_terraform"
_ENV = f"{_T}::test_a_blank_topo_from_the_environment_is_refused_before_terraform"
_CHECK = ("TOPO_EMPTY_ELEMENT = $(if $(TOPO),$(if $(and $(findstring $(TOPO),$(TOPO_CANON)),"
          "$(findstring $(TOPO_CANON),$(TOPO))),,x))\n")

MUTANTS = [
    ("M6025", "the check of EPH1 again, a space only: a tab in TOPO passes it, ephemeral's -target go out with "
     "topo_filter=[\"ephemeral\\t\"], the topology off, and the targeted apply destroys the live disposable "
     "VMs (EPH1b)", MK, _CHECK,
     "TOPO_EMPTY_ELEMENT = $(if $(TOPO),$(or $(findstring $(comma)$(comma),$(comma)$(TOPO)$(comma)),"
     "$(findstring $(space),$(TOPO))))\n"),
    ("M6026", "the comparison one way only (the words found in TOPO, not TOPO in its words): any TOPO that "
     "ends with a blank, `ephemeral\\t` among them, passes as well formed (EPH1b)", MK, _CHECK,
     "TOPO_EMPTY_ELEMENT = $(if $(TOPO),$(if $(findstring $(TOPO_CANON),$(TOPO)),,x))\n"),
    ("M6027", "the refusal writes TOPO into its recipe: make cuts the command at a newline in it, and the "
     "operator reads a shell syntax error instead of the reason (EPH1b)", MK,
     "\t$(if $(TOPO_EMPTY_ELEMENT),$(TOPO_BLANK_REFUSAL))\n",
     "\t$(if $(TOPO_EMPTY_ELEMENT),@echo \"!! TOPO='$(TOPO)' holds an empty or blank element: the command "
     "would lose its targets. terraform is not run.\" >&2; exit 1)\n"),
]
TESTS = {
    "M6025": _ARG,
    "M6026": _ARG,
    "M6027": _ENV,
}
