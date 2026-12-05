"""ISO17 (#1713): one NSG's lock around a free priority chosen on it (R-A13) — two isolations or two blocks on one
shared NSG at once both hold; an id that is no standalone VM's refused before any call (R-A14).
M371–M375, measured by tests/unit/test_isolation_shared_nsg.py."""
LOCK = "glorfindel/providers/azure/nsg_lock.py"
BLOCKS = "glorfindel/providers/azure/blocks.py"
CONNECTOR = "glorfindel/providers/azure/connector.py"
IDS = "glorfindel/response/ids.py"
_S = "tests/unit/test_isolation_shared_nsg.py"

MUTANTS = [
    ("M371", "the isolation by rules plans without its NSG's lock: two VMs behind one subnet's NSG take the same "
             "free priority, Azure refuses the second deny — an isolation fails (R-A13, ISO17)", LOCK,
     "        held.take(rg, name)\n",
     "        pass\n"),
    ("M372", "the block by rules plans without its NSG's lock: two blocks on one shared NSG at once, the second "
             "refused by Azure (R-A13, ISO17)", BLOCKS,
     "                # other NSG (its subnet's) holds the deny instead.\n"
     "                held.take(nsg_rg, nsg_name)\n",
     "                # other NSG (its subnet's) holds the deny instead.\n"
     "                pass\n"),
    ("M373", "the id given passed on unchecked: a scale set's instance, a NIC's or a disk's id names the VM of "
             "its last segment, and that VM is isolated (R-A14, ISO17)", CONNECTOR,
     "            bound.arguments[\"resource_id\"] = standalone_vm_id(given)\n",
     "            pass\n"),
    ("M374", "the VM's id matched at its start only: an extension's id, or one with segments after the name, "
             "isolates the VM it starts with (R-A14, ISO17)", IDS,
     "    if isinstance(resource_id, str) and re.fullmatch(\n",
     "    if isinstance(resource_id, str) and re.match(\n"),
    ("M375", "a VM's id passed on with its trailing slash: its last segment empty, no VM found — a valid id "
             "refused by Azure (R-A14, ISO17)", IDS,
     "        return resource_id[:-1] if resource_id.endswith(\"/\") else resource_id\n",
     "        return resource_id\n"),
]
TESTS = {"M371": _S, "M372": _S, "M373": _S, "M374": _S, "M375": _S}
