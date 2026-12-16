### Changed
- **The docs take up the reviews' notes of INV11 to INV13, with no behaviour change** (DOC24, #2013).
  - `docs/design/blocage-groupe.md`: §5 and the definitions of `_block_ip_vm` and `_block_ip_subnet`
    recalibrated on `main` (`04e58c87`), a reading rule for the other `file:line` references (they hold
    for the day their paragraph was written; a function is found first by its name); what the address
    kept by an in-place rewrite cuts said (R-A08: nothing more than before the rewrite).
  - `docs/design/reaffirmation.md` and `docs/design/registre-isolation.md`: the `nsg.py` references
    recalibrated on `main`, function name first; the address readers now in
    `glorfindel/providers/azure/nsg_addresses.py`.
  - `docs/glorfindel.md`: the cost of the expiry lift's fallback said — each try at lifting a placed block
    reads the subscription's NSG list once for the I4B guard (`_held_by_turned`), and again where a NIC is
    not placed or the VM is gone (`_unplaced_blocks`, `_gone_vm_blocks`), so a lift that fails (a 403, a
    429…) reads it again on each pass, about sixty times an hour while the failure lasts; a NIC that carries
    our quarantine NSG, its original unknown, is held by `lift_unreadable` without reading the list; a NIC
    left bare, its original unknown, reads it on each pass in `lift_unreadable` itself
    (`_bare_nic_original`) before it is held.
  - `docs/azure.md`: the I4B open point says the lift by expiry no longer reads the list each minute for a
    rule kept on purpose (it rests), but still does for a failed lift.
  - `glorfindel/providers/azure/nsg.py` (docstrings): the I4D guard names the NIC's own pair rewritten in
    place, for a block (`_plan_block`) and an isolation (`_plan_isolation`), held by `_rewrite_holds`;
    `_rewrite_holds` says the address kept cuts nothing beyond what the old deny cut.
  - `tests/unit/test_invariants.py` (docstring): the I3 oracle widens only allows by an unknown tag, and
    reads such a deny as the fake holds it — sound while the machine draws none.
  - `tests/unit/test_invariant_regressions.py` (comment): INV12's two sequences dated by their runs (14/12
    and 15/12) and seeds.
  - Tests: `tests/unit/test_docs_budget.py`, `tests/unit/test_manuel.py`, `tests/unit/test_release.py`,
    `tests/unit/test_contracts.py`, `tests/unit/test_french_output.py`, `tests/unit/test_readme.py`,
    `tests/unit/test_file_sizes.py`, `tests/unit/test_actions_split.py`,
    `tests/unit/test_invariant_regressions.py`; `scripts/manuel.py check`, `scripts/mutant_anchors.py`.
