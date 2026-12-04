### Fixed
- **An allow by service tag before a block makes its precedence unknown, on the attacker's side only** (ISO4b,
  #1582; `docs/azure.md`, `docs/design/registre-isolation.md`). ISO4 read a tag as possibly holding any public
  address, on both sides of a rule: a VM in a VNet with a public address range, behind an allow to `Storage`,
  was said not isolated, and an allow of `AzureCloud` was reported as a certain bypass. The "may hold" reading
  now applies only to the attacker's side of a block; the VM's side and the isolation read as before ISO4. On
  the threat's port, such an allow makes the block's precedence unknown: the readiness check, the block and its
  check all say `precedence_unknown` and name the rule (never `bypass`, never verified); on another port it is
  exposure, the block holding; an explicit allow of the address stays a certain bypass. `VirtualNetwork` on the
  attacker's side is read through the known address spaces (the discovery, no new call): never read, stale or
  unreadable, the precedence is unknown. A customer's deny counts as cutting the VM off only on explicit proof
  (an address, a prefix holding it, `*`), never `Internet`, a tag or a group; one shared reading with the
  probation's. 100.64.0.0/10 (RFC 6598) is internal on both sides. A block bypassed for sure on the NIC's NSG
  now moves to the subnet's NSG when only an unknown precedence remains there. A check of unknown precedence
  whose perimeter pair is gone says it gone (`verified` False, `held_missing`), so the reassertion says it or
  puts it back. A bench measurement remains to be done.
  - Tests: `tests/unit/test_service_tags.py`, `tests/unit/test_invariants.py` (the VNets' spaces known; the I3
    exemption restricted to the operation's port and the NIC's side), `tests/unit/test_invariant_regressions.py`
    (two sequences the machine found), `tests/unit/fake_azure.py` (a covering and a disjoint regional tag);
    mutants M8923–M8925, M8937–M8940, M9602, M9603.
