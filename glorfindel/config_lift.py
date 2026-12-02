"""LEV3 (#690, docs/design/levee-probation.md §3.4, §4.2, §4.3, §4.6): the section `lift:` of
glorfindel-config.yaml, read strictly (A3), and `lift_human` — the VMs whose lift after a restore is
always a human's — beside the modes (`assets.lift_human`, or the former `autonomy.lift_human`).

```yaml
assets:
  lift_human: [vm-db-*]           # a guard: it only holds (fnmatch, case ignored)
lift:
  log_settle_s: 900               # no verdict before the end of the job plus this (Q14)
  settle_s: 600                   # the rights read absent, the watch waits this before it lifts (§4.6)
  lookback_days: 7                # the read starts this long before the point restored (Q4; at most 90)
  expected_callers:               # an expected caller, operation by operation (Q6)
    - operation: Microsoft.Compute/virtualMachines/write
      callers: [<object id or appId>]
```

An expected caller is NEVER declared for a Run Command (v1 or v2) nor for ``beginGetAccess``: code in
the guest or a disk exported are never the routine — the file is refused. An extension write may be
declared; the adapter still never excuses one that gives an access or runs code (VMAccess, the AAD
logins, the Run Command handlers, a custom script) nor one whose type the event does not say.
"""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field

LIFT_KEYS = ("log_settle_s", "settle_s", "lookback_days", "expected_callers")
EXPECTED_KEYS = ("operation", "callers")
# Q6: never an expected caller for these (case folded).
NEVER_DECLARED = frozenset({
    "microsoft.compute/virtualmachines/runcommand/action",
    "microsoft.compute/virtualmachines/runcommands/write",
    "microsoft.compute/virtualmachines/runcommands/delete",
    "microsoft.compute/disks/begingetaccess/action",
})
MAX_SETTLE_S = 86400.0


@dataclass
class LiftConfig:
    log_settle_s: float = 900.0
    settle_s: float = 600.0
    lookback_days: float = 7.0
    # operation (case folded) → the callers' ids (case folded)
    expected_callers: dict = field(default_factory=dict)


def lift_human(patterns, asset_name: str) -> bool:
    """The VM is marked « human lift after restore »: a pattern matches its name, case ignored (as
    `autonomy.assets` resolves a name). A guard: it only holds."""
    name = str(asset_name or "").lower()
    return any(fnmatch.fnmatchcase(name, str(p).lower()) for p in patterns or [])


def check_lift(raw: dict, check) -> LiftConfig:
    """`lift:` (module docstring), every problem said at once."""
    check.keys(raw, "lift", LIFT_KEYS)
    out = LiftConfig()
    for k in ("log_settle_s", "settle_s"):
        value = check.seconds(raw, k, "lift", getattr(out, k))
        if value > MAX_SETTLE_S:
            check.bad(f"lift.{k}", f"au plus {MAX_SETTLE_S:g} secondes, pas {value:g}")
            value = getattr(out, k)
        setattr(out, k, value)
    out.lookback_days = check.days(raw, "lookback_days", "lift", out.lookback_days, 90.0)
    expected: dict[str, set] = {}
    for i, e in enumerate(check.items(raw.get("expected_callers"), "lift.expected_callers")):
        where = f"lift.expected_callers[{i}]"
        if not isinstance(e, dict):
            check.bad(where, "une table (operation, callers) est attendue")
            continue
        check.keys(e, where, EXPECTED_KEYS)
        op = check.text(e, "operation", where, required=True).strip().lower()
        callers = [c.strip().lower() for c in check.texts(e, "callers", where) if c.strip()]
        if op in NEVER_DECLARED:
            check.bad(f"{where}.operation", f"{op} : jamais un appelant attendu (Q6) — du code dans l'invité "
                                            "ou un disque exporté ne sont jamais la routine")
            continue
        if op and callers:
            expected.setdefault(op, set()).update(callers)
    out.expected_callers = {k: sorted(v) for k, v in expected.items()}
    return out
