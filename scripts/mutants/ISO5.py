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
_UNIT = "tests/unit/test_strict_denies.py"
_INV = "tests/unit/test_invariants.py"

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
     NSG,
     "    if getattr(rule, f\"{side}_application_security_groups\", None):\n        return False\n    if ips:\n",
     "    if ips:\n"),
    ("M9286", "« may cover » again for the addresses our deny names: a group, no prefix, a tag prove it (ISO5, "
              "R-D18)", NSG,
     "        return all(_names_the_address(rule, side, ip) for ip in ips)\n",
     "        return all(_side_covers(rule, side, [ip]) for ip in ips)\n"),
    ("M9287", "no prefix on our deny's side read as « anyone » again (ISO5, R-D18)", NSG,
     "    return any(str(v or \"\").strip().lower() in (\"*\", \"any\", \"0.0.0.0/0\") for v in values)\n",
     "    return not values or any(str(v or \"\").strip().lower() in (\"*\", \"any\", \"0.0.0.0/0\") for v in values)\n"),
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
]
TESTS = {mid: _UNIT for mid in ("M9281", "M9282", "M9283", "M9284", "M9285", "M9286", "M9287", "M9288", "M9289",
                                "M9290")}
