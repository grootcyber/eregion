### Changed
- **Glorfindel's CLI, manual actions, audit, readiness and restore messages in English** (ENG1f, #1414). The S5 ceiling drops from 202 to 8. The readiness gate's hold messages and the blocking details they include retain their French wording because they enter the escalation reason that cycle memory returns to the model.
  - Tests: `tests/unit/test_french_output.py`, the CLI, audit, readiness, jobs and restore tests, and the cycle and enquiry fingerprints.
  - Mutation: M8931 protects the wording of the readiness hold returned to the model.
