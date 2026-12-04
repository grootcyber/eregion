### Fixed
- **The guide's « How we prove it » counts the tests pytest collects, about 20,000** (CNT1, #1612; `docs/guide/proofs.md`). It said « ~12,000 », the count of test functions; the suite went past 12,000 functions (12,024), and `test_every_count_of_tests_is_about_right`, which wants a count between the functions and twice as many, failed on every CI. The count is now the one pytest collects (20,308 in the CI of 04/12), right while the functions stay between 10,000 and 20,000.
  - Tests: `tests/unit/test_readme.py`.
