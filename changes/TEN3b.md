### Fixed
- **The workstation checks dedicated rule backends against the operator's configuration** (TEN3b, #1430, `docs/operations.md`). If the file is missing or unreadable, the review reports that the binding cannot be assessed. Missing backend diagnostics name the parsed `dedicated_backends` list.
  - Tests: `tests/unit/test_host_client_rules.py`, `tests/unit/test_dedicated_backend.py`.
