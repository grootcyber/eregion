### Fixed
- **The night's guard reads each CI job's log through GitHub's API, and says an empty log** (NGL1, #2071;
  `docs/sessions.md`, « La garde »). `gh run view --job … --log` gave 0 byte, exit 0, on the night's host
  (gh 2.45), so every pull request was refused by « pytest's summary line not read ». Each job's log now
  comes from `gh api repos/<owner>/<name>/actions/jobs/<id>/logs` (the repository in the path: `gh api` has
  no `--repo`), cut into its steps on `##[group]Run …` as the API's format was measured; the last summary
  line of each step still counts alone. An empty log, a log without any step's mark, or a call that fails
  is a refusal that says so, by job and side, never taken for a run with nothing to compare.
  - Tests: `tests/unit/test_night_guard.py` (an anonymised extract of a real log frozen).
