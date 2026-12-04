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
  unreadable, the precedence is unknown. A customer's deny counts as cutting the VM off only on explicit proof,
  on each of its sides: on the card's side `*`, an address or a prefix holding the card, or `VirtualNetwork`
  (the card's own address is always its VNet's), never `Internet`, another tag or a group; on the attacker's
  side `*` or a prefix holding the attacker, never a tag; one shared reading with the probation's.
  100.64.0.0/10 (RFC 6598) is internal on both sides. A block bypassed for sure on the NIC's NSG now moves to
  the subnet's NSG when only an unknown precedence remains there. A check of unknown precedence whose perimeter
  pair is gone says it gone (`verified` False, `held_missing`), so the reassertion says it or puts it back.
  Rules read back in place under a precedence unknown end their disappearance's episode, as held or bypassed
  rules do: gone a second time behind an allow by tag, they are said again, never read "already said".
  The readers say it too, never « bypassed »: a promotion to the perimeter behind such an allow says its
  precedence unknown, the rule named, never « the whole subnet », and the perimeter block's note no longer says
  the IP « denied for ALL VMs »; the console's tile shows « ⚠ precedence unknown » and `glorfindel list` a
  « precedence unknown » line, the rule named; the reassertion raises no « contourné » card on it. The
  messages are in English. Known limits, written in `docs/design/registre-isolation.md` (R-B01): on the card's
  side, `VirtualNetwork` holds a card only through `_internal` — a card in a public range a VNet admits, behind
  an allow `* → VirtualNetwork` placed before the isolation, is not seen (older than this lot); on the
  attacker's side, `VirtualNetwork` stays unknown while the discovery is missing, older than an hour or
  partial — the readiness check then flags every allow to `VirtualNetwork`. A bench measurement remains to be
  done.
  - Tests: `tests/unit/test_service_tags.py`, `tests/unit/test_invariants.py` (the VNets' spaces known; the I3
    exemption restricted to the operation's port and the NIC's side, and drawn from the in-memory Azure's
    rules, never from the code's « precedence unknown »; a NIC on another subnet behind the same NSG excused on
    the same terms), `tests/unit/test_invariant_regressions.py` (four sequences the machine found),
    `tests/unit/test_reassert.py` (a second disappearance behind an allow by tag, said),
    `tests/unit/test_console_blocks.py` (the promotion, the tile, the list), `tests/unit/fake_azure.py` (a
    covering and a disjoint regional tag); mutants M8923–M8925, M8937–M8940, M9602–M9608, M9697.
