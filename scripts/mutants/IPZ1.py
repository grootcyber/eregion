"""IPZ1 (#1840): the judge of one host address (`policy.single_host_ip`) refuses an IPv6 zone (`%<scope>`), on
the entry — the approval's judge and `blockable_ip`'s, so every block's. M3825–M3828, measured by
tests/unit/test_ipv6_zone.py."""
POL = "glorfindel/response/policy.py"
_GUARD = "    if \"%\" in str(ip):\n"

MUTANTS = [
    ("M3825", "an IPv6 zone let through the judge of one host: `2001:db8::7%x] or dst any or dst [::1` returned "
              "whole to the approval and to every block, its text in a rule's prefix and the cut's filter (IPZ1)",
     POL, _GUARD, "    if False:\n"),
    ("M3826", "the zone read on the address judged, not on the entry: `::ffff:a.b.c.d%x` loses its zone in the "
              "IPv4 it is judged as, and is blocked as that IPv4 (IPZ1)",
     POL, _GUARD, "    if getattr(addr, \"scope_id\", None):\n"),
    ("M3827", "only a zone with characters a shell or a filter would read refused: `%eth0` taken for one host "
              "(IPZ1: a zone names no host, whatever its text)",
     POL, _GUARD, "    if \"%\" in str(ip) and not str(ip).strip().split(\"%\", 1)[1].isalnum():\n"),
    ("M3828", "the zone dropped and the address kept: `2001:db8::7%eth0` blocked as `2001:db8::7`, a value the "
              "operator never wrote judged in its place (IPZ1: refused, said)",
     POL, _GUARD + "        raise ValueError(",
     "    if \"%\" in str(ip):\n        return str(_as_address(str(ip).split(\"%\", 1)[0]))\n        raise ValueError("),
]
_T = "tests/unit/test_ipv6_zone.py"
TESTS = {"M3825": _T, "M3826": _T, "M3827": _T, "M3828": _T}
