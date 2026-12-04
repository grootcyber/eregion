### Fixed
- **A service tag before a block counts as possibly covering the attacker's address** (ISO4, #1533;
  `docs/azure.md`, `docs/design/registre-isolation.md`). A customer's allow naming `AzureCloud`, `Storage` or
  any service tag other than `VirtualNetwork` was read as covering no address: placed before Glorfindel's deny,
  it let the attacker through while the block said `blocked` and its check said verified. For a public address,
  such a tag now counts as possibly covering it: the block reports the bypass, its check never says verified,
  and the readiness check ("NSG precedence") flags the rule. A VM's own private addresses (the isolation) are
  unchanged, as are the platform's tags (`AzureLoadBalancer`, `AzurePlatform*`: never an attacker), and a
  customer's deny by tag still proves nothing. A real measurement of an `AzureCloud` allow
  before a block remains to be done on the bench.
  - Tests: `tests/unit/test_service_tags.py`, `tests/unit/test_invariants.py` (an allow by tag drawn on every
    NSG of the world); mutants M9573–M9580.
