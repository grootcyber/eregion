"""ISO4b (#1582, the cross review of ISO4): a tag's « may hold » reading on the attacker's side of a block only, a
precedence unknown said alike by the three readers. Each mutant takes back one piece: the tag read again on the
VM's side (M8923: an isolation of a card in a public range said bypassed by an allow to `Storage`); `VirtualNetwork`
on the attacker's side read without the known address spaces (M8924: the block verified behind it, the spaces
never read); a customer's deny of `Internet` counted as cutting a card in a public range (M8925); the shared space
100.64.0.0/10 read as public (M8937); a block behind an allow of `AzureCloud` said `blocked` and verified (M8938) —
or said bypassed for sure (M8939); I3's exemption widened past the operation's port (M8940); a perimeter pair
gone beside a block of unknown precedence dropped from its check (M9602); a block bypassed for sure kept on the
NIC's NSG while the subnet's says only « unknown » (M9603). Measured by tests/unit/test_service_tags.py and, for
M9602, tests/unit/test_invariant_regressions.py. The review r1: every allow said unsure, on the perimeter (M9604)
or the VM's block (M9605) — caught by the machine alone, I3's exemption read on the fake's rules, never on the
code's « precedence unknown » (A0); a promotion behind an allow by tag said « the whole subnet » (M9606), the tile
(M9607) and `glorfindel list` (M9608) silent on it — by tests/unit/test_console_blocks.py. The machine r4: rules
read back in place under a precedence unknown read « not back », a second disappearance never said (M9697) — by the
sequence and tests/unit/test_reassert.py."""
NSG = "glorfindel/providers/azure/nsg.py"
ADDR = "glorfindel/providers/azure/nsg_addresses.py"
_INV = "tests/unit/test_invariants.py"
_UNIT = "tests/unit/test_service_tags.py"
VERIFY = "glorfindel/providers/azure/verify_block.py"
_REG = "tests/unit/test_invariant_regressions.py"

MUTANTS = [
    ("M8923", "a service tag read as possibly holding the card's address again: an isolation of a VM in a public "
              "range said bypassed by an allow to Storage (ISO4b)", NSG,
     "        if reach and _side_covers(r, card, near, own_vnet=own_vnet):\n",
     "        if reach and _side_covers(r, card, near, tags=True, own_vnet=own_vnet):\n"),
    ("M8924", "VirtualNetwork on the attacker's side read as leaving a public address out while the address spaces "
              "were never read: the block verified behind it (ISO4b)", ADDR,
     "    return \"maybe\" if held.degraded else \"\"\n",
     "    return \"\"\n"),
    ("M8925", "a customer's deny of Internet read as cutting a card in a public range: the allow after it taken as "
              "never reached, the isolation said held (ISO4b)", ADDR,
     "    if low in (\"*\", \"any\", \"virtualnetwork\"):\n",
     "    if low in (\"*\", \"any\", \"virtualnetwork\", \"internet\"):\n"),
    ("M8937", "the shared address space 100.64.0.0/10 read as public: a card there taken out of VirtualNetwork, "
              "its isolation verified behind an allow to it (ISO4b)", ADDR,
     "    return addr.is_private or (addr.version == 4 and addr in _SHARED)\n",
     "    return addr.is_private\n"),
    ("M8938", "an allow by tag whose membership is unknown dropped from the findings: the block said blocked, "
              "its check verified (ISO4b)", NSG,
     "        if reach and _side_covers(r, card, near, own_vnet=own_vnet):\n",
     "        if reach == \"yes\" and _side_covers(r, card, near, own_vnet=own_vnet):\n"),
    ("M8939", "an allow by tag on the threat's port said a certain bypass: the block said bypassed, its check "
              "false, the precedence unknown unsaid (ISO4b)", NSG,
     "    return [x for x in shadowed if x.get(\"threat_port_open\", True) and not x.get(\"precedence_unknown\")]\n",
     "    return [x for x in shadowed if x.get(\"threat_port_open\", True)]\n"),
    ("M8940", "I3's exemption widened past the operation's port: an allow by tag on another port excuses a card "
              "« no longer blocked » the perimeter still cuts off (ISO4b)", _INV,
     "                and (port is None or direction == \"outbound\" or _port(r, port)))\n",
     "                and True)\n"),
    ("M9602", "a perimeter pair gone beside a block whose precedence is unknown dropped from the check: nothing "
              "said, nothing put back (ISO4b, L1)", VERIFY,
     "                if held_missing:\n",
     "                if False:\n"),
    ("M9603", "a block bypassed for sure on the NIC's NSG kept there while the subnet's says only its precedence "
              "unknown: the attacker through, said bypassed, where the subnet's NSG might have held (ISO4b)",
     "glorfindel/providers/azure/blocks.py",
     "                    if not alt_plan[\"certain\"] and (plan[\"certain\"] or not alt_plan[\"bypassed\"]):  "
     "# better (ISO4b)\n",
     "                    if not alt_plan[\"bypassed\"]:\n"),
    ("M9604", "every allow before the perimeter block said unsure: an explicit allow of the attacker, a certain "
              "bypass, said « precedence unknown » — the old I3 excused it on that word alone (ISO4b, review r1)",
     "glorfindel/providers/azure/blocks.py",
     "        _report_block_shadowing(out, ip, shadowed)\n",
     "        _report_block_shadowing(out, ip, [{**s, \"precedence_unknown\": True} for s in shadowed])\n"),
    ("M9605", "every allow before the VM's block said unsure: an explicit allow of the attacker, a certain bypass, "
              "said « precedence unknown » — the old I3 asked only that its check not say verified (ISO4b, r1)",
     "glorfindel/providers/azure/blocks.py",
     "        _report_block_shadowing(out, ip, [s for p in placements for k in (\"shadowed_by\", "
     "\"maybe_shadowed_by\")\n",
     "        _report_block_shadowing(out, ip, [{**s, \"precedence_unknown\": True} for p in placements for k in "
     "(\"shadowed_by\", \"maybe_shadowed_by\")\n"),
    ("M9606", "a promotion behind an allow by tag on the threat's port said « the whole subnet »: its precedence "
              "unknown unread by the console (ISO4b, review r1)", "eregion_console/api.py",
     "    if result.get(\"precedence_unknown\"):    # never « the whole subnet » when it may be passed (ISO4b)\n",
     "    if False:\n"),
    ("M9607", "the tile silent on a block of unknown precedence: `maybe_shadowed_by` unread (ISO4b, review r1)",
     "eregion_console/api.py",
     "        \"precedence_unknown\": [s for p in placements for s in (p.get(\"maybe_shadowed_by\") or [])],\n",
     "        \"precedence_unknown\": [],\n"),
    ("M9608", "`glorfindel list` silent on a block of unknown precedence: `maybe_shadowed_by` unread (ISO4b, r1)",
     "glorfindel/cli.py",
     "    if maybe := [s for p in entry.get(\"placements\") or [] for s in (p.get(\"maybe_shadowed_by\") or [])]:  "
     "# ISO4b\n",
     "    if maybe := []:\n"),
    ("M9697", "rules read back in place under a precedence unknown (`verified` None) read « not back »: the episode "
              "kept open, the rules gone a second time « already said », never said (ISO4b, the machine r4, L1)",
     "glorfindel/reassert.py",
     "    return bool(verification.get(\"precedence_unknown\")) and not any(verification.get(k) for k in (\n",
     "    return False and not any(verification.get(k) for k in (\n"),
]
TESTS = {**{mid: _UNIT for mid in ("M8923", "M8924", "M8925", "M8937", "M8938", "M8939", "M8940", "M9603")}, "M9602": _REG,
         **{mid: "tests/unit/test_console_blocks.py" for mid in ("M9606", "M9607", "M9608")},
         "M9697": f"{_REG} tests/unit/test_reassert.py -k behind_an_allow_by_tag"}
