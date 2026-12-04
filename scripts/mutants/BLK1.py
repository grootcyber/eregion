"""BLK1 (#1479): the expiry of a block of an Internet address — 7 days after the last detection of the
address, each new detection renews it, a cap of guard of 200 blocks per NSG (the oldest lifted past it),
lifted by the watch only on what it reads (the block of the Internet, judged again under its VM's lock, the
store of detections readable). M9735–M9740, measured by tests/unit/test_internet_blocks.py."""
BLOCKS = "glorfindel/internet_blocks.py"
_T = "tests/unit/test_internet_blocks.py"

MUTANTS = [
    ("M9735", "a block of the Internet lifted at its first pass: no 7 days after its last detection (BLK1)",
     BLOCKS, "    if last is None or now < last + timedelta(seconds=EXPIRY_S):\n",
     "    if last is None or now < last:\n"),
    ("M9736", "every recorded block judged of the Internet: an internal address lifted by the expiry (BLK1)",
     BLOCKS, '    return protection(ip, cfg, snap).layer == ""\n', "    return True\n"),
    ("M9737", "a detection of the address never renews its block: lifted 7 days after it was placed, the "
     "address still seen (BLK1)", BLOCKS,
     '    known = [at for at in (_when(entry.get("blocked_at")), noted) if at is not None]\n',
     '    known = [at for at in (_when(entry.get("blocked_at")),) if at is not None]\n'),
    ("M9738", "the expiry never judged again under the VM's lock: a detection noted since the judgement, the "
     "block lifted all the same (BLK1)", BLOCKS,
     "                    if not due(cur, table(), now):\n", "                    if False:\n"),
    ("M9739", "a store of detections that can't be read read as empty: every block of the Internet lifted "
     "by its expiry on a fact nobody can read (BLK1)", BLOCKS,
     "        seen = None\n", "        seen = {}\n"),
    ("M9740", "no cap of guard: an NSG past 200 blocks of the Internet keeps them all (BLK1)", BLOCKS,
     "        while len(holders[nsg]) > CAP_PER_NSG:\n", "        while False:\n"),
]
TESTS = {
    "M9735": f"{_T}::test_a_block_of_the_internet_expires_7_days_after_its_last_detection",
    "M9736": f"{_T}::test_only_a_block_of_the_internet_is_judged",
    "M9737": f"{_T}::test_a_detection_of_the_address_renews_its_block",
    "M9738": f"{_T}::test_a_detection_noted_after_the_judgement_keeps_the_block",
    "M9739": f"{_T}::test_a_store_that_can_t_be_read_lifts_nothing_by_expiry_and_is_never_written_over",
    "M9740": f"{_T}::test_past_the_cap_the_oldest_block_of_the_nsg_is_lifted",
}
