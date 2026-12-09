### Added
- **The move into the grouped block pair, behind its switch, still off** (BLK2b4, ref. #1822;
  `docs/design/blocage-groupe.md` §7, §8, §10, §11, §14). The maintainer's answer of 07/12 (BLK2-Q1,
  « Watch partout »), written: the watch's reassertion pass first moves every VM's pairs per address into
  its NIC's grouped pair, whatever its mode, `human_only` included — the form only, never a new block, said
  in the report (`glorfindel/response/grouped_migration.py`): each half of the grouped pair gets what Azure
  holds in it now, plus the moved address, at its number — never the state's members (one Azure no longer
  holds is not written again), never the union of both halves (a foreign address held one way stays one
  way), the grouped pair never moved up past an allow. The migration runs in its own `try`, before the
  reassertion's: an exception of it never skips the reassertion. An address the guard refuses now is moved
  anyway, still held on Azure, and said on the card (ISO9). The grouped pair is written and read back
  before the old pair is taken off; the grouped placement is persisted with the old one kept, so a crash
  anywhere leaves both placements named and the next pass ends the move; it runs under the VM's lock
  (`glorfindel/providers/azure/grouped_migrate.py`). An old pair an allow separates from the grouped pair
  stays, said (I4D, its second name included, and the other way: a grouped pair numbered before it with an
  allow between keeps the old pair, nothing written); a kept pair is neither counted as moved nor chosen
  again at the next pass; an old pair gone from Azure, a half alone or a turned pair is
  left as it is, and so is a grouped pair someone narrowed to a protocol or a port: never rewritten at every
  port, and a resumed move never takes the old pair off behind it. A promotion (« Extend to subnet ») takes an address out of the grouped pair only once the
  perimeter's two rules read back as a block of it and no allow lies between (`grouped_cover.py`);
  otherwise the address stays in the grouped pair, said. The admission counts by NSG and by direction:
  an NSG past its rules or a side past its addresses refuses the grouped pair before anything is written
  (`grouped_limits.py`); past 200 addresses, BLK1's room is counted first (an address it would lift makes
  room), and BLK1 counts an address on its old pair and on the grouped pair of the same NSG once. A
  refusal held one way by a half alone stays that way, only its entry kept (C3); the unblock's sweep
  keeps a grouped pair whose NIC is another VM's now, read again before any write (C4, in part: a pair
  aiming past the VM's current addresses is still taken off, as I4C says; holding it is left to BLK2b5).
  The fake Azure refuses past each limit of Azure's page (priority 100-4096, 2,000 rules per NSG, 6,000
  addresses per side), each a HYPOTHESIS to measure on the bench; the floor spares the quarantine's
  forensic rules by name (ISO10b writes them at 70-90, unmeasured, R-A10). The watch's journal type
  `grouped_migrated` is not a decision, mirrored in the console. Nothing turns on: the switch (`grouped_names.GROUPED`) stays off until BLK2b5.
  - Tests: `tests/unit/test_grouped_migrate.py`, `tests/unit/test_invariants_grouped.py` (two rules: a
    block per address with the switch off, and the migration under a drawn fault, no attacker flow opened nor
    closed); mutants M2570, M2571, M2572, M2576, M2577, M2588, M2591, M2595, M5565, M5570 to M5573 and M5613 to
    M5622 (`scripts/mutants/BLK2b4.py`).

### Changed
- **Contract `fournisseur` 1.0 (rewritten before the freeze): the hook `migrate_grouped` declared** (BLK2b4,
  ref. #1822; `docs/design/contrats-publics.md`). Eighteen hooks: by default not provided, nothing moves,
  the pairs per address stay (the form of an adapter without a grouped pair); the 1.0 line of
  `tests/contracts/fournisseur/empreintes.json` and its sample are rewritten.
  - Tests: `tests/unit/test_provider_interface.py`, `tests/unit/test_contracts.py`, `tests/unit/test_release_contracts.py`.

### Fixed
- **The rules per NSG said by Azure's page, 2,000, no longer 1000** (BLK2b4, ref. #1822; `docs/azure.md`,
  `docs/design/registre-isolation.md`). Azure's limits page, read on 07/12, says 2,000 rules per NSG;
  the texts said 1000. Not measured on the bench.
  - Tests: none (a text); the docs checks hold (`tests/unit/test_docs_budget.py`, `tests/unit/test_doc_anchors.py`).
