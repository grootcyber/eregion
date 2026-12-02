"""APR1 (#1480): « Approve & execute » in the details window approved, then closed the window — a block's approval
opens its scope's choice in that same window, shut at once: nothing deposited. M9051 puts the old order back.
Measured by tests/unit/test_console.py."""
MUTANTS = [
    ("M9051", "the details window closed after the approval: a block's scope choice shut at once, nothing deposited (APR1)",
     "eregion_console/static/glorfindel.js",
     "  approveActionAndClose(id, vm) { closeModal(); doApproveAction(id, vm); },\n",
     "  approveActionAndClose(id, vm) { doApproveAction(id, vm); closeModal(); },\n"),
]
TESTS = {
    "M9051": "tests/unit/test_console.py::test_approving_from_the_window_closes_it_before_the_approval_opens_its_scope",
}
