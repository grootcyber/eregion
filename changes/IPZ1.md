### Security
- **The judge of one host address refuses an IPv6 zone** (IPZ1, #1840; `docs/glorfindel.md`). Python reads
  `2001:db8::7%eth0`, and `2001:db8::7%x] or dst any or dst [::1`, as one IPv6 address and writes it back whole:
  `single_host_ip` returned it as it came, to the approval (the console, `glorfindel block`) and to
  `blockable_ip`, the funnel of every block, on every provider. An address that carries a zone (`%<scope>`,
  read on the address as typed: `::ffff:a.b.c.d%x` too, which lost its zone in the IPv4 it is judged as) is now
  refused, said; an address without one is judged as before. The cut's filter keeps its own refusal of a zone,
  in depth.
  - Tests: `tests/unit/test_ipv6_zone.py`, `tests/unit/test_cli_contain.py`, `tests/unit/test_block_cut.py`.
