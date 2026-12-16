"""INV13 (#2009): a pair written again in place — its own names, a PUT, nothing set aside — holds the NIC's addresses
and every address of the VM its deny held already: another NIC of the VM given the NIC's old address stays behind the
deny, the block's and the isolation's alike (I5, found by INV11's review).

M5912–M5918 of the lot's range M5912–M5919."""
BLOCKS = "glorfindel/providers/azure/blocks.py"
ISO = "glorfindel/providers/azure/isolation.py"
NSG = "glorfindel/providers/azure/nsg.py"
_R = "tests/unit/test_invariant_regressions.py"
_SEQ = f"{_R}::test_inv13_a_pair_written_again_in_place_keeps_the_vms_address_its_deny_held"
_UNIT = f"{_R}::test_a_pair_written_again_in_place_holds_what_its_deny_held_of_the_vm"

MUTANTS = [
    ("M5912", "the block's inbound deny written again in place on the NIC's addresses alone: the other NIC given its "
     "old address opened (I5, INV13)", BLOCKS,
     "                                src=ip, dsts=plan[\"holds\"][\"inbound\"])      # INV13: what it held of the VM, kept\n",
     "                                src=ip, dsts=ips)\n"),
    ("M5913", "the isolation's inbound deny written again in place on the NIC's addresses alone (I5, INV13)", ISO,
     "                                priority[\"inbound\"], src=\"*\", dsts=plan[\"holds\"][\"inbound\"])     # INV13\n",
     "                                priority[\"inbound\"], src=\"*\", dsts=ips)\n"),
    ("M5914", "the block's outbound deny written again in place on the NIC's addresses alone (I5, INV13)", BLOCKS,
     "                                srcs=plan[\"holds\"][\"outbound\"], dst=ip)\n",
     "                                srcs=ips, dst=ip)\n"),
    ("M5915", "the isolation's outbound deny written again in place on the NIC's addresses alone (I5, INV13)", ISO,
     "                                priority[\"outbound\"], srcs=plan[\"holds\"][\"outbound\"], dst=\"*\")\n",
     "                                priority[\"outbound\"], srcs=ips, dst=\"*\")\n"),
    ("M5916", "what an allow of the pair (turned) held taken for what its deny held (INV13)", NSG,
     "        if rule is None or _enum_text(getattr(rule, \"access\", \"\")) != \"deny\" or direction not in out:\n",
     "        if rule is None or direction not in out:\n"),
    ("M5917", "every address of the VM kept, held by the old deny or not (INV13)", NSG,
     "        out[direction] += [a for a in vm_ips if a.lower() not in {x.lower() for x in out[direction]}\n"
     "                           and _takes_in(values, a)]\n",
     "        out[direction] += [a for a in vm_ips if a.lower() not in {x.lower() for x in out[direction]}]\n"),
    ("M5918", "an outbound deny of the pair read on its destination (INV13)", NSG,
     "        side = \"destination\" if direction == \"inbound\" else \"source\"\n"
     "        values = [v for v in [getattr(rule, f\"{side}_address_prefix\", None)]\n"
     "                  + list(getattr(rule, f\"{side}_address_prefixes\", None) or []) if v]\n"
     "        out[direction] += [",
     "        side = \"destination\"\n"
     "        values = [v for v in [getattr(rule, f\"{side}_address_prefix\", None)]\n"
     "                  + list(getattr(rule, f\"{side}_address_prefixes\", None) or []) if v]\n"
     "        out[direction] += ["),
]

TESTS = {
    "M5912": _SEQ,
    "M5913": _SEQ,
    "M5914": _SEQ,
    "M5915": _SEQ,
    "M5916": _UNIT,
    "M5917": _UNIT,
    "M5918": _UNIT,
}
