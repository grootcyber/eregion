"""DRL1g (#1520, part of #613): the drill's template written in the form Azure keeps of the deployment, so
that a second plan after the apply says no change (measured on the bench on 02/12: the types' case and the
root metadata made every plan update the deployment, and every orodruin-lock redeploy the Logic App, back
Disabled; docs/design/drill-banc.md §6.2, §14). M9227–M9229, each caught by
tests/unit/test_drill_autostart.py.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids); its paths
as plain strings.
"""
TPL = "infra/orodruin/drill_autostart.json"
T = "tests/unit/test_drill_autostart.py::"

_FORM = T + "test_the_template_is_written_as_azure_keeps_it"
_ROOT = '  "contentVersion": "1.0.0.0",\n  "parameters": {\n'

MUTANTS = [
    ("M9227", "a parameter's type in lowercase (« object »): Azure keeps « Object », every plan updates the "
     "deployment and every apply redeploys the Logic App Disabled (DRL1g)", TPL,
     '      "type": "Object"\n', '      "type": "object"\n'),
    ("M9228", "an output's type in lowercase (« string »): the same drift, on the outputs (DRL1g)", TPL,
     '    "workflowId": {\n      "type": "String",\n', '    "workflowId": {\n      "type": "string",\n'),
    ("M9229", "the description back in a root metadata: the deployment read back does not return it, a "
     "drift at every plan (DRL1g)", TPL, _ROOT,
     '  "contentVersion": "1.0.0.0",\n  "metadata": {\n    "description": "the drill\'s scheduled start"\n'
     '  },\n  "parameters": {\n'),
]
TESTS = {
    "M9227": _FORM,
    "M9228": _FORM,
    "M9229": _FORM,
}
