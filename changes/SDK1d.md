### Fixed
- **SDK capture anonymization covers legacy Glorfindel rule names, older quarantine tag marks, and IPv6 block names** (SDK1d, #1529, `docs/design/preuves.md`). It replaces unseen VM and NIC names, substitutes stable marks, and uses documentation addresses for IPv6 block names. The capture check rejects real values and ambiguous rule names.
  - Tests: `tests/unit/test_sdk_anonymize_forms.py`, mutants M9270–M9280.
