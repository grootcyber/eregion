"""ISO5 (#1534, R-D17, R-D18): our denies read strictly. Each mutant takes back one guard: the source ports of an
isolation deny (M9281) or of a block (M9282) no longer read; the quarantine's signature without the source ports
(M9283) or the groups (M9284); a group beside a prefix no longer decides (M9285); « may cover » again for the
addresses our deny names (M9286), no prefix read as « anyone » again (M9287); a block's attacker side read as « may
cover » (M9288), an isolation's own side (M9289), a perimeter block's own side as « may be anyone » (M9290).
Measured by tests/unit/test_strict_denies.py. The invariants (`a_deny_narrowed_at_its_source`, `a_deny_made_a_group`)
catch M9281, M9282, M9288 and M9289 at 200 sequences, M9283 and M9290 on some seeds (02/12, measured with TESTS
emptied); M9284 to M9287 need a group beside a prefix, a tag or no prefix on our deny's side, which the machine
never draws (Azure refuses such a side: a hypothesis, docs/design/registre-isolation.md, R-D18)."""
NSG = "glorfindel/providers/azure/nsg.py"
ADDR = "glorfindel/providers/azure/nsg_addresses.py"   # ISO4b: the address fields moved out of nsg.py
_UNIT = "tests/unit/test_strict_denies.py"
_INV = "tests/unit/test_invariants.py"
_TI = _INV
_VBL = "glorfindel/providers/azure/verify_block.py"
_HOLD = "tests/unit/invariant_hold.py"
_FAKE = "tests/unit/fake_azure.py"

MUTANTS = [
    ("M9281", "an isolation deny narrowed to some source ports still said to isolate (ISO5, R-D17)", NSG,
     "    if not _covers_all_ports(rule) or not _every_source_port(rule):\n        return False\n    own, peer",
     "    if not _covers_all_ports(rule):\n        return False\n    own, peer"),
    ("M9282", "a block deny narrowed to some source ports still said to block (ISO5, R-D17)", NSG,
     "            or not (_covers_all_ports(rule) and _every_source_port(rule))):\n",
     "            or not _covers_all_ports(rule)):\n"),
    ("M9283", "the quarantine's signature without the source ports: a deny narrowed to some read intact (ISO5, "
              "R-D17)", NSG,
     "            tuple(sorted({str(p).strip().lower() for p in sources if p})), *groups)\n",
     "            *groups)\n"),
    ("M9284", "the quarantine's signature without the groups: a side made a group beside its prefix read intact "
              "(ISO5, R-D18)", NSG,
     "            tuple(sorted({str(p).strip().lower() for p in sources if p})), *groups)\n",
     "            tuple(sorted({str(p).strip().lower() for p in sources if p})))\n"),
    ("M9285", "a group beside a prefix on our deny's side no longer decides: the prefix proves it (ISO5, R-D18)",
     ADDR,
     "    if getattr(rule, f\"{side}_application_security_groups\", None):\n        return False\n    if ips:\n",
     "    if ips:\n"),
    ("M9286", "« may cover » again for the addresses our deny names: no prefix, or a tag (VirtualNetwork, Internet), "
              "proves it — a group still stopped by the guard before (M9285) (ISO5, R-D18)", ADDR,
     "        return all(_names_the_address(rule, side, ip) for ip in ips)\n",
     "        return all(_side_covers(rule, side, [ip]) for ip in ips)\n"),
    ("M9287", "no prefix on our deny's side read as « anyone » again (ISO5, R-D18)", ADDR,
     "    return any(str(v or \"\").strip().lower() in whole for v in values)\n",
     "    return not values or any(str(v or \"\").strip().lower() in whole for v in values)\n"),
    ("M9288", "a block's attacker side read as « may cover »: a group, a tag, no prefix in place of the address "
              "(ISO5, R-D18)", NSG,
     "    if not _names_every(rule, attacker, [ip]):\n",
     "    if not _side_covers(rule, attacker, [ip]):\n"),
    ("M9289", "an isolation's own side read as « may cover »: the NIC's addresses made a group (ISO5, R-D18)", NSG,
     "    return _names_every(rule, own, ips)\n",
     "    return all(_side_covers(rule, own, [ip]) for ip in ips) if ips else _side_is_any(rule, own)\n"),
    ("M9290", "a perimeter block's own side read as « may be anyone »: a group, or no prefix, in place of `*` (ISO5, "
              "R-D18)", NSG,
     "    return all(_names_every(rule, own, [a]) for a in ips) if ips else _names_every(rule, own, None)\n",
     "    return all(_names_every(rule, own, [a]) for a in ips) if ips else _side_is_any(rule, own)\n"),
    # The review (Opus, Codex's cross-review, 02/12).
    ("M9360", "a block's check without state keeps the first pair present by name when none is proven by its "
              "content: one narrowed to some source ports, or made a group, said verified (ISO5's review)", _VBL,
     "            hit = next((h for h, st in zip(present, states) if st == \"present\"), None)\n",
     "            hit = next((h for h, st in zip(present, states) if st == \"present\"), present[0] if present "
     "else None)\n"),
    ("M9361", "a block's check without state reads a NIC whose rules can't be read « not covered »: a claim on "
              "nothing read (ISO5's review, A0)", _VBL,
     "                (unread if \"unknown\" in states else uncovered).append(t0[\"nic_short\"])\n",
     "                uncovered.append(t0[\"nic_short\"])\n"),
    ("M9362", "a block's check without state reads its precedence on a second listing: a deny narrowed since the "
              "first kept its number (ISO5's review)", _VBL,
     "            for t in targets], pair_cache)\n", "            for t in targets])\n"),
    ("M9363", "a perimeter block alone reads its precedence on a second listing: a deny narrowed since the first "
              "kept its number (ISO5's review)", "glorfindel/providers/azure/perimeter.py",
     "                                                       \"outbound_dst\": [ip], \"port\": entry.get(\"threat_port\")})],\n"
     "                    pair_cache)\n",
     "                                                       \"outbound_dst\": [ip], \"port\": entry.get(\"threat_port\")})])\n"),
    ("M9364", "`0.0.0.0/0` (or `::/0`) « any peer » whatever the NIC's addresses: a dual-stack NIC reaches IPv6 "
              "past an isolation said whole (ISO5's review)", ADDR,
     "                            if family and all((\":\" in a) == v6 for a in family)}\n",
     "                            if True}\n"),
    ("M9365", "a perimeter block's universal side bound to the attacker's family: `0.0.0.0/0` for every NIC of "
              "the subnet, its IPv6 ones open (ISO5's review)", NSG,
     "    return all(_names_every(rule, own, [a]) for a in ips) if ips else _names_every(rule, own, None)\n",
     "    return all(_names_every(rule, own, [a]) for a in ips) if ips else _names_every(rule, own, None, [ip])\n"),
    ("M9366", "the oracle's restatement of our perimeter blind to its source ports again: a deny narrowed read "
              "ours, whole, a true « no longer blocked » judged false (ISO5's review, seed 144700772)", _TI,
     "                    or r.get(\"source_port_range\") not in (\"*\", None) or r.get(\"source_port_ranges\")\n", ""),
    ("M9367", "the hold's oracle reads any source ports written as all of them, never their union (ISO5's "
              "review)", _HOLD,
     "    return not spans or reach >= 65535\n", "    return True\n"),
    ("M9368", "the in-memory Azure probes from its two usual source ports alone: a deny of exactly those two read "
              "whole by the flows (ISO5's review)", _FAKE,
     "    return tuple(sorted(set(SOURCE_PORTS) | {p for p in edges if 0 <= p <= 65535}))\n",
     "    return SOURCE_PORTS\n"),
    ("M9369", "I4 admits any group in place of a NIC's addresses: a deny of ours aimed at another NIC's group, "
              "that NIC cut off, read scoped (ISO5's review)", _TI,
     "        return bool(groups) and all(any(m in r[\"name\"] for m in _nic_marks(c[\"id\"])) for c in members)\n",
     "        return bool(groups)\n"),
]
_REVIEW = "tests/unit/test_strict_denies_review.py"
TESTS = {mid: _UNIT for mid in ("M9281", "M9282", "M9283", "M9284", "M9285", "M9286", "M9287", "M9288", "M9289",
                                "M9290")}
TESTS.update({mid: _REVIEW for mid in ("M9360", "M9361", "M9362", "M9363", "M9364", "M9365", "M9367", "M9368",
                                       "M9369")})
TESTS["M9366"] = ("tests/unit/test_invariant_regressions.py::"
                  "test_iso5_a_perimeter_deny_narrowed_to_some_source_ports_is_no_longer_ours_for_the_oracle")
