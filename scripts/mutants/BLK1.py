"""BLK1 (#1479): the expiry of a block of an Internet address — 7 days after the last detection of the
address, each new detection renews it, a cap of guard of 200 blocks per NSG (the oldest lifted past it),
lifted by the watch only on what it reads (the block of the Internet, judged again under its VM's lock, the
store of detections readable, an absence from it read as its floor, never as "never seen"). M9735–M9740,
M9764–M9771 (the corrections of the first review), measured by tests/unit/test_internet_blocks.py. The lift
judged again under the VM's lock moved to glorfindel/internet_lift.py with BLK1c (#1623)."""
BLOCKS = "glorfindel/internet_blocks.py"
SEEN = "glorfindel/internet_seen.py"
LIFT = "glorfindel/internet_lift.py"
_T = "tests/unit/test_internet_blocks.py"

MUTANTS = [
    ("M9735", "a block of the Internet lifted at its first pass: no 7 days after its last detection (BLK1)",
     BLOCKS, "    if last is None or now < last + timedelta(seconds=EXPIRY_S):\n",
     "    if last is None or now < last:\n"),
    ("M9736", "every recorded block judged of the Internet: an internal address lifted by the expiry (BLK1)",
     BLOCKS, '    return protection(ip, cfg, snap).layer == ""\n', "    return True\n"),
    ("M9737", "a detection of the address never renews its block: lifted 7 days after it was placed, the "
     "address still seen (BLK1)", BLOCKS,
     '    return max(placed, noted), ""\n', '    return placed, ""\n'),
    ("M9738", "the expiry never judged again under the VM's lock: a detection noted since the judgement, the "
     "block lifted all the same (BLK1)", LIFT,
     "            if not internet_blocks.due(cur, table(now), now):\n", "            if False:\n"),
    ("M9739", "a store of detections that can't be read read as an empty one noting since ever: every block "
     "of the Internet lifted by its expiry on a fact nobody can read (BLK1)", BLOCKS,
     "        seen = None\n", '        seen = {"since": "1970-01-01T00:00:00+00:00", "seen": {}}\n'),
    ("M9740", "no cap of guard: an NSG past 200 blocks of the Internet keeps them all (BLK1)", BLOCKS,
     "        while len(holders[nsg]) > CAP_PER_NSG:\n", "        while False:\n"),
    ("M9764", "the store's floor ignored: an address absent from it read as never seen, a first deployment "
     "lifting at its first pass every block older than 7 days (BLK1)", SEEN,
     '        return min(floor, now), ""\n',
     '        return datetime.min.replace(tzinfo=timezone.utc), ""\n'),
    ("M9765", "a block whose own moment can't be read lifted on its address's note alone (BLK1)", BLOCKS,
     '    placed = _when(entry.get("blocked_at"))\n',
     '    placed = _when(entry.get("blocked_at")) or noted\n'),
    ("M9766", "the cap counts only the blocks of the Internet: an NSG past 200 with the exposed zone's "
     "blocks keeps them all (BLK1)", BLOCKS,
     "    capped, stuck = over_cap(every, ours, taken, seen, now)\n",
     "    capped, stuck = over_cap(ours, ours, taken, seen, now)\n"),
    ("M9767", "a block marked of the exposed zone since its judgement lifted as one of the Internet (BLK1)",
     LIFT, '    if "exposed" in cur:\n', "    if False:\n"),
    ("M9768", "the block's moment never read again under the VM's lock: a block placed anew since lifted on "
     "the old judgement (BLK1)", LIFT,
     '    if cur.get("blocked_at") != entry.get("blocked_at"):\n', "    if False:\n"),
    ("M9769", "an address whose noted moment can't be read read as never seen: its block lifted by its "
     "expiry (BLK1)", SEEN,
     '        return None, f"its last detection unreadable ({str(seen.get(ip))[:40]!r})"\n',
     '        return datetime.min.replace(tzinfo=timezone.utc), ""\n'),
    ("M9770", "a detection dated in the future noted as such: its block kept past 7 days from its note "
     "(BLK1)", SEEN, '    return {ip: min(dated.get(ip, now), now) for ip in found - {""}}\n',
     '    return {ip: dated.get(ip, now) for ip in found - {""}}\n'),
    ("M9771", "an eviction for room never raises the store's floor: an address seen hours ago, evicted, "
     "its block lifted as never seen (BLK1)", SEEN,
     "    since = max([since, *evicted])\n", "    since = since\n"),
]
TESTS = {
    "M9735": f"{_T}::test_a_block_of_the_internet_expires_7_days_after_its_last_detection",
    "M9736": f"{_T}::test_only_a_block_of_the_internet_is_judged",
    "M9737": f"{_T}::test_a_detection_of_the_address_renews_its_block",
    "M9738": f"{_T}::test_a_detection_noted_after_the_judgement_keeps_the_block",
    "M9739": f"{_T}::test_a_store_that_can_t_be_read_lifts_nothing_by_expiry_and_is_never_written_over",
    "M9740": f"{_T}::test_past_the_cap_the_oldest_block_of_the_nsg_is_lifted",
    "M9764": f"{_T}::test_a_first_deployment_lifts_nothing_at_its_first_pass_then_7_days_after_it",
    "M9765": f"{_T}::test_a_block_whose_own_moment_can_t_be_read_is_never_lifted_by_expiry_whatever_the_store",
    "M9766": f"{_T}::test_the_cap_counts_the_exposed_zone_s_blocks_and_lifts_only_the_internet_s",
    "M9767": f"{_T}::test_a_block_marked_of_the_exposed_zone_since_the_judgement_is_never_lifted",
    "M9768": f"{_T}::test_a_block_written_anew_since_is_never_lifted_on_the_old_judgement",
    "M9769": f"{_T}::test_an_address_whose_moment_can_t_be_read_is_never_lifted_by_expiry",
    "M9770": f"{_T}::test_a_detection_dated_in_the_future_is_noted_now_and_its_block_expires_7_days_after",
    "M9771": f"{_T}::test_an_eviction_raises_the_floor_to_what_it_forgets",
}
