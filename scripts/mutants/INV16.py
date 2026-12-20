"""INV16 (#2101): the release judged on its own rules. `_loose` (tests/unit/test_invariants.py) read every rule of
ours named for a NIC's mark on an NSG off its subnet to tell whether the lift could still reach it: for the release,
a block's pair written beside the isolation's after the state was lost kept that isolation pair in its reach — the
block entry read as the release's trace by another way (RSM3's night, M7571), and a true « released » failed I3 (the
deep run of main of the night of 19/12, run 50469785357, macOS, seed 383861705). The release's reach is now read on
the isolation rules alone (`glorfindel-iso`), the unblock's on every rule of ours, as before.

M1365 puts the defect back; M1366 judges the release on the block's rules; M1367 swaps the two kinds. The unblock
judged on the isolation rules alone is not written: not catchable by the frozen world, where the block entry places
the NIC on that NSG (`traced` takes the NSG out of `loose` before any rule is read). M1365–M1367 of the lot's range
(M1365–M1369)."""
_TI = "tests/unit/test_invariants.py"
_REG = "tests/unit/test_invariant_regressions.py::"
_SEQ = f"{_REG}test_inv16_a_block_written_after_the_loss_is_not_the_releases_trace"
_ORACLE = f"{_REG}test_inv16_the_release_and_the_unblock_are_each_judged_on_their_reach"
_MINE = '        mine = "glorfindel-iso" if kind == "iso" else "glorfindel-"     # the lift\'s own rules (INV16)\n'

MUTANTS = [
    ("M1365", "the release's reach read on every rule of ours: a block's pair written after the loss keeps the "
     "isolation's beside it in the release's reach, a true « released » fails I3 (INV16)", _TI, _MINE,
     '        mine = "glorfindel-"\n'),
    ("M1366", "the release's reach read on the block's rules: the block's pair written after the loss keeps the "
     "isolation's beside it in the release's reach, a true « released » fails I3 (INV16)", _TI, _MINE,
     '        mine = "glorfindel-block" if kind == "iso" else "glorfindel-"\n'),
    ("M1367", "the two reaches swapped: the release judged on every rule of ours, the unblock on the isolation rules "
     "alone (INV16)", _TI, _MINE,
     '        mine = "glorfindel-iso" if kind == "block" else "glorfindel-"\n'),
]

TESTS = {
    "M1365": f"{_SEQ}[shrunk] {_SEQ}[by_hand] {_ORACLE}",
    "M1366": f"{_SEQ}[by_hand] {_ORACLE}",
    "M1367": f"{_SEQ}[by_hand] {_ORACLE}",
}
