"""ISO13 (#1706): the original NSG put back on a bare NIC only while it is still bare (R-C16) — an NSG not
ours put on it since kept, ours back said, never written over; an infinite TTL refused (R-F11).
M347–M350, measured by tests/unit/test_release_bare_nic.py and tests/unit/test_isolation_ttl.py."""
QUAR = "glorfindel/providers/azure/quarantine.py"
RESET = "glorfindel/providers/azure/reset_bare.py"
CONFIG = "glorfindel/config.py"
_B = "tests/unit/test_release_bare_nic.py"
_T = "tests/unit/test_isolation_ttl.py"

MUTANTS = [
    ("M347", "the original put back on a bare NIC with no condition again (`expect=None`): an NSG the customer "
             "put on it since is written over (R-C16, ISO13)", QUAR,
     "        if self._set_nic_nsg(nic_id, original, expect=BARE_NIC):\n",
     "        if self._set_nic_nsg(nic_id, original, expect=None):\n"),
    ("M348", "our quarantine NSG back on the NIC taken for the customer's: the original forgotten, the NIC "
             "said released while it stays cut off (R-C16, ISO13)", QUAR,
     "        if now and not _is_quarantine_nsg(now):\n",
     "        if now:\n"),
    ("M349", "the reset says « remettre <original> » for a NIC it left on the customer's NSG: the kept NSG "
             "unsaid (R-C16, ISO13)", RESET,
     "                deleted.append(label if put else ",
     "                deleted.append(label if True else "),
    ("M350", "an infinite TTL (`inf`, `1e999`) accepted again: no isolation ever reaches its card "
             "(R-F11, ISO13)", CONFIG,
     "    if math.isinf(value):\n",
     "    if False:\n"),
]
TESTS = {"M347": _B, "M348": _B, "M349": _B, "M350": _T}
