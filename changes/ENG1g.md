### Changed
- **Glorfindel's configuration editor and rule validation messages in English** (ENG1g, #1444). The S6 ceiling drops from 313 to 179. Strict configuration errors that cycle memory returns to the model retain their French wording, as do the same-pass signal text and the missing-base error used in the rule ceiling's escalation reason.
  - Tests: `tests/unit/test_french_output.py`, the configuration, rule and console tests, and the cycle and enquiry fingerprints.
  - Mutation: M674, M677, M696, M1131, M1512, M5299 and M7536 retain their original faults with English anchors. M9007 protects the original wording of a configuration refusal in cycle memory.
