"""MAN4 (#1403): the public manual opens on « How it works » and marks a model where the code calls one.
Each mutant takes a piece back: « Investigate » drawn as code again though the code calls the model there
(M8911), a stage of the flow naming a lot the manual does not have (M8912), the flow spilling out of its
frame onto the page (M8913). M8911–M8913, measured by tests/unit/test_manuel_flow.py.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
PAGE = "docs/manuel/index.html"
FLOW = "docs/manuel/flow.json"
CSS = "docs/manuel/manuel.css"
_T = "tests/unit/test_manuel_flow.py::"

MUTANTS = [
    ("M8911", "« Investigate » drawn as code on the diagram, though the code calls the model there (MAN4)", PAGE,
     '<div class="srow k-ia" data-model="glorfindel/enquiry/production.py"><i>3</i>',
     '<div class="srow k-code"><i>3</i>'),
    ("M8912", "a stage of the flow names a lot the manual does not have (MAN4)", FLOW,
     '"lots": ["PRT1", "PRT2", "PRT3", "PRT3b", "PRT3c"],',
     '"lots": ["PRT1", "PRT2", "PRT3", "PRT3b", "PRT9"],'),
    ("M8913", "the flow no longer scrolls in its own frame: it widens the page, on a phone too (MAN4)", CSS,
     ".flow-frame { max-width: 100%; min-width: 0; overflow-x: auto;",
     ".flow-frame { max-width: 100%; min-width: 0; overflow-x: visible;"),
]
TESTS = {
    "M8911": f"{_T}test_the_diagram_marks_a_model_where_the_code_calls_one_and_only_there",
    "M8912": f"{_T}test_every_stage_of_the_flow_names_lots_the_manual_has",
    "M8913": f"{_T}test_the_flow_scrolls_in_its_frame_never_the_page",
}
