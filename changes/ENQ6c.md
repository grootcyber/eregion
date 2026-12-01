### Fixed
- **Clearer enquiry startup and reliable learned-state replays** (ENQ6c, #1407; `docs/operations.md`). Startup messages are in English, refusals identify the invalid setting in their detail, and enabling learned states in fixed mode reports that it has no effect. The harness rejects `--learned` with `--precedents` and dates the synthetic accepted lesson relative to each capture's replay time so that it is in force for matching cases.
  - Tests: `tests/unit/test_enquiry_learned_model.py`, `tests/unit/test_enquiry_production.py`, and `tests/unit/test_harness_enquete.py`.
