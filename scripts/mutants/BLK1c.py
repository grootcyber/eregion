"""BLK1c (#1623): the lift of a block of the Internet held in doubt, and said — the address noted at its own
row's moment, the store's notes and the lifts under one family of locks (the address's stripe, then the
file), the floor bounding every moment, a block placed by hand never lifted by Glorfindel alone, nothing
deleted on what can't be read, the policy read again under the VM's lock, the cap counting a shared pair
once and taking it off whole, a lift said whatever raises after it, the first pass lifting nothing; after the review r1, a pair shared with a block placed by hand or not yet due
kept, a note never waiting for another address's lift, the cap's unit stopped at its first member not lifted,
an adapter without the read holding every lift; after the review r2, a block file that can't be read holding
the lift, a note writing at once the addresses no lift holds. M9828–M9837, M9858–M9861, M9881–M9882, measured by tests/unit/test_internet_lift_held.py."""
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
     "(BLK1c)", SEEN,
     "            with _store_lock():                # a lift reads the store under it too: before it, or after it\n",
     "            with contextlib.nullcontext():\n"),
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
     "        if not internet_blocks.of_internet(cur, cfg, snap):\n",
     "        if False:\n"),
    ("M9835", "the cap lifts a block alone when its pair is shared: an NSG left over its cap, or one pair "
     "more taken than its excess (BLK1c)", BLOCKS,
     "    unit, todo = {id(e): e}, [e]\n", "    unit, todo = {id(e): e}, []\n"),
    ("M9836", "a lift that raises cuts the pass: the lifts done before it never said, the next ones never "
     "tried (BLK1c)", LIFT,
     "                    r = lift(connector, entry, why, kind, now, nsg)\n                except Exception as exc:\n",
     "                    r = lift(connector, entry, why, kind, now, nsg)\n                except LookupError as exc:\n"),
    ("M9837", "the pass that writes the store's floor lifts for the cap: a first deployment past the cap "
     "lifts at once (BLK1c)", BLOCKS,
     '    if seen is not None and seen.get("born"):\n', "    if False:\n"),
    ("M9858", "a pair shared with a block placed by hand, or not yet due, taken off by the other holder's expiry "
     "(BLK1c, review r1)", LIFT, '    if shared:\n        return "kept", shared\n',
     '    if False:\n        return "kept", shared\n'),
    ("M9859", "a note waits for the lift of another address of its stripe: the RulePoller held for minutes "
     "(BLK1c, review r1)", SEEN,
     '                lifting = [ip for ip in found if _lifting(_stripe(ip)) in (ip, "?")]\n',
     '                lifting = [ip for ip in found if _lifting(_stripe(ip)) != ""]\n'),
    ("M9860", "the cap's unit lifted on past a member not lifted: the shared pair taken off by the one after "
     "(BLK1c, review r1)", LIFT, "            if pairs & stuck:\n", "            if False:\n"),
    ("M9861", "an adapter without the read of what a lift deletes read as readable: an expiry lifted blind "
     "(BLK1c, review r1)", "glorfindel/providers/declared.py",
     '        return not_done(self, "lift_unreadable")\n', '        return ""\n'),
    ("M9881", "a block file that can't be read read as no holder: a pair shared with a block placed by hand, "
     "its file unreadable or set aside, taken off by the other holder's expiry (BLK1c, review r2)", LIFT,
     "    if _blocks_unread():", "    if False:"),
    ("M9882", "a note waits whole while one of its addresses is being lifted: another address it names, due, "
     "lifted meanwhile (BLK1c, review r2)", SEEN,
     "                ready = {ip: at for ip, at in found.items() if ip not in lifting}\n"
     "                if ready:                      # each address not being lifted written at once (review r2, 2)\n"
     "                    noted.update(_noted(ready, now))\n"
     "                found = {ip: found[ip] for ip in lifting}\n",
     "                ready = {} if lifting else found\n"
     "                if ready:\n"
     "                    noted.update(_noted(ready, now))\n"
     "                found = found if lifting else {}\n"),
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
    "M9858": f"{_T}::test_a_pair_shared_with_a_block_placed_by_hand_stays_when_the_other_holder_expires "
             f"{_T}::test_a_pair_shared_with_a_block_not_yet_due_stays_until_both_are",
    "M9859": f"{_T}::test_a_note_of_another_address_never_waits_for_a_lift",
    "M9860": f"{_T}::test_the_cap_s_unit_stops_at_its_first_member_not_lifted",
    "M9861": f"{_T}::test_an_adapter_without_the_read_holds_every_lift_by_expiry",
    "M9881": f"{_T}::test_a_holder_whose_file_can_t_be_read_holds_the_lift",
    "M9882": f"{_T}::test_a_note_naming_two_addresses_writes_at_once_the_one_not_being_lifted",
}
