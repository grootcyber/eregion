"""BLK1c (#1623): the lift of a block of the Internet held in doubt, and said — the address noted at its own
row's moment, the store's notes and the lifts under one family of locks (the address's stripe, then the
file), the floor bounding every moment, a block placed by hand never lifted by Glorfindel alone, nothing
deleted on what can't be read, the policy read again under the VM's lock, the cap counting a shared pair
once and taking it off whole, a lift said whatever raises after it, the first pass lifting nothing.
M9828–M9837, measured by tests/unit/test_internet_lift_held.py."""
BLOCKS = "glorfindel/internet_blocks.py"
SEEN = "glorfindel/internet_seen.py"
LIFT = "glorfindel/internet_lift.py"
GESTURES = "glorfindel/gestures.py"
_T = "tests/unit/test_internet_lift_held.py"

MUTANTS = [
    ("M9828", "an address noted at another row's moment: a search's address dated by the query's first row, "
     "its block renewed days back (BLK1c)", SEEN,
     '    return {ip: min(dated.get(ip, now), now) for ip in found - {""}}\n',
     '    return {ip: min(max(dated.values(), default=now), now) for ip in found - {""}}\n'),
    ("M9829", "a note's read and write of the store under no lock of the file: two writers, one note lost "
     "(BLK1c)", SEEN, "            with _store_lock():\n", "            with contextlib.nullcontext():\n"),
    ("M9830", "a lift without its address's lock: a detection noted between the reading and the deletion "
     "(BLK1c)", LIFT,
     "        with actions._vm_lock(vm, timeout=_LOCK_WAIT_S), internet_seen.address_lock(ip, "
     "timeout=_LOCK_WAIT_S):\n",
     "        with actions._vm_lock(vm, timeout=_LOCK_WAIT_S):\n"),
    ("M9831", "a noted moment older than the store's floor read as such: a migrated or rewritten store lifts "
     "sooner than its floor allows (BLK1c)", SEEN,
     '    return min(max(at, floor), now), ""\n', '    return min(at, now), ""\n'),
    ("M9832", "a block placed by hand lifted by Glorfindel alone once judged again (BLK1c)", LIFT,
     '        return "kept", "placed by hand"\n', "        pass\n"),
    ("M9833", "a lift that deletes on what it can't read: the VM or an NSG unreadable, rules taken off all "
     "the same (BLK1c)", LIFT,
     "        why = connector.lift_unreadable(ip, rid)\n", '        why = ""\n'),
    ("M9834", "the policy never read again under the VM's lock: an address put in never_block while the "
     "lift waits, lifted all the same (BLK1c)", LIFT,
     "        if not internet_blocks.of_internet(cur, load_glorfindel_config(), load(now)):\n",
     "        if False:\n"),
    ("M9835", "the cap lifts a block alone when its pair is shared: an NSG left over its cap, or one pair "
     "more taken than its excess (BLK1c)", BLOCKS,
     "    unit, todo = {id(e): e}, [e]\n", "    unit, todo = {id(e): e}, []\n"),
    ("M9836", "a lift that raises cuts the pass: the lifts done before it never said, the next ones never "
     "tried (BLK1c)", LIFT,
     "                r = lift(connector, entry, why, kind, now, nsg)\n            except Exception as exc:\n",
     "                r = lift(connector, entry, why, kind, now, nsg)\n            except LookupError as exc:\n"),
    ("M9837", "the pass that writes the store's floor lifts for the cap: a first deployment past the cap "
     "lifts at once (BLK1c)", BLOCKS,
     '    if seen is not None and seen.get("born"):\n', "    if False:\n"),
]
TESTS = {
    "M9828": f"{_T}::test_a_searched_row_dates_its_own_address",
    "M9829": f"{_T}::test_two_writers_never_lose_a_note",
    "M9830": f"{_T}::test_a_detection_noted_during_the_lift_waits_for_the_deletion",
    "M9831": f"{_T}::test_a_store_of_the_former_shape_naming_the_address_lifts_nothing_at_its_migration "
             f"{_T}::test_an_old_moment_rewritten_under_a_recent_floor_lifts_nothing_sooner",
    "M9832": f"{_T}::test_a_block_marked_by_hand_since_the_judgement_is_never_lifted",
    "M9833": f"{_T}::test_a_vm_that_can_t_be_read_keeps_its_rules",
    "M9834": f"{_T}::test_an_address_put_in_never_block_while_the_lift_waits_is_kept",
    "M9835": f"{_T}::test_the_cap_never_takes_one_pair_more_than_its_excess",
    "M9836": f"{_T}::test_a_lift_that_raises_never_hides_the_ones_before "
             f"{_T}::test_a_store_unreadable_after_a_lift_never_hides_it",
    "M9837": f"{_T}::test_a_first_pass_lifts_nothing_not_even_for_the_cap",
}
