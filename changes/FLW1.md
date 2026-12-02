### Fixed
- **The flows' storage account refuses local users, SFTP, a hierarchical namespace and NFS v3** (FLW1, #1477; `infra/terraform/storage.tf`). Azure's default lets local users write beside the roles, so the watch's guard (CR15) refused the account as a proof, and a real brute force stayed a pending card instead of a block, as seen on Imladris on 02/12. The four features are now off, held by the plan's test. The maintainer's apply follows.
  - Tests: `infra/terraform/tests/flow_logs.tftest.hcl`, `tests/unit/test_bench_flow_logs.py`.
