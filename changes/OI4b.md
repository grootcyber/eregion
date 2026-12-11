### Fixed
- **The test that ties each Terraform lock to its Makefile target reads the tracked files outside a checkout too** (OI4b, #1974; `tests/unit/tracked_files.py`, MUT1). It asked `git ls-files` with `check=True`, which fails in the mutation harness's copy (no `.git`): the unmutated code failed, and two shards of the 0.8.6 release gate measured nothing. No behaviour changes.
