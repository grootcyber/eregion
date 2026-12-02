### Fixed
- **"Approve & execute" in the details window approves a block again** (APR1, #1480). The window closed right after the approval, so the block's choice of scope, opened in that same window, was shut at once: nothing was deposited and nothing was said. Seen on Imladris on 02/12 with a card held for its proof. The window now closes first.
  - Tests: `tests/unit/test_console.py`; mutant M9051 (`scripts/mutants/APR1.py`).
