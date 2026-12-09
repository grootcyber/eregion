### Fixed
- **The drill's arming and disarming, hardened before the first two-day re-arming** (DRL2e, #1916;
  `docs/design/drill-rythme.md`, « DRL2e »; `infra/orodruin/README.md`; `docs/operations.md`;
  `docs/design/drill-banc.md` §2.1). `make orodruin-drill-disarm` reads neither `DRILL` nor
  `TARGETS` (nor `DAYS`, `AT`, `RETENTION`): a `TARGETS=all`, a `DRILL=` that is no name, or either
  exported in the shell no longer stops it — the permit removed, the scheduled start disabled, the
  timer stopped. An arming that fails once `armed.json` is written (a 403 on the permit, the scheduled
  start, the pulse, the units, the timer) now stops the timer (`systemctl disable --now`) before saying
  the arming is partial and the command of the disarming; a timer that does not stop is said after the
  first failure, never in its place. The channel's retention is Terraform's output
  `channel_retention_days` first: `RETENTION=` is taken only when the state does not read, and, the
  output read, a different `RETENTION=` is said, never judged — before, a value typed too high replaced
  the output and armed a permit the channel deletes before the next slot. `RETENTION=²` (a digit out of
  ASCII) is refused as `RETENTION=0`, never an exception. A `MAKEFLAGS` or a `GNUMAKEFLAGS` exported in
  the shell carrying `DRILL`, `TARGETS`, `DAYS`, `AT` or `RETENTION` is refused by the check and the
  arming (the guard reads the environment make received; Linux only, a recursive make or a `MAKELEVEL`
  exported in the shell not judged; flags alone, `make -C` and `make -n` go on). The guards of origin
  and the arming's refusal are in English, and the help and the refusals give `TARGETS=VM_NAME`, never
  `<vm>`. Without `DAYS`, the arming is DRL1's to the byte.
  - Tests: `tests/unit/test_drill_ops.py` (the disarming by its command and its Make target with
    `TARGETS=all`, a bad `DRILL=`, the variables exported; a re-arming of DRL1 failing at each step after
    its file, the timer stopped, the permit left the old one; the timer that does not stop; the
    DAYS-less arming's bytes, at a fixed clock, DRL1's; the retention's output first, `RETENTION=`
    apart, digits out of ASCII; `MAKEFLAGS` and `GNUMAKEFLAGS` exported refused, flags alone, a sub-make
    and `make -n` going on), `tests/unit/test_drill_autostart.py` (each value
    handed to the template checked against its parameter's declared type; `weekDays` an `Array`) and
    `infra/orodruin/tests/drill_autostart.tftest.hcl`; mutants M7691 to M7695
    (`scripts/mutants/DRL2e.py`); M6157 (DRL2b) re-anchored: the disarming has no guard of origin left.
