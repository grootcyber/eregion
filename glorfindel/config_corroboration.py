"""SEC-A3b (#1391): `corroboration:` of `glorfindel-config.yaml` — the sources of proof a deployment declares
(docs/design/corroboration.md, §3.11), read as strictly as the rest of the file (A3).

```yaml
corroboration:
  sources:
    - kind: flow_blobs        # the VNet flow logs' blobs (SEC-A3f)
      storage_account_id: /subscriptions/<id>/resourceGroups/<rg>/providers/Microsoft.Storage/storageAccounts/<name>
      wait_s: 180             # optional: how long a proof may still arrive (SEC-A3c; CR5, measured)
      vm_mean_bytes: 75       # optional (SEC-A3f): the mean size of a packet from the VM, at least (CR13)
      peer_mean_bytes: 75     # optional: the same from the address
      silent_s: 600           # optional: no flow of the VM's cards this long, the source is silent (CR6)
    - kind: audit             # the audit channel's table (SEC-A3e): a hint on a card, never a proof (CR17)
      table: EregionAudit_CL
      sudo_without_user_cmd: false   # optional: true on an image whose sudo writes no USER_CMD (CR8, §3.9)
```

No source declared: a detection that needs a proof is a card (`uncorroborated`, « aucune source ») — there
is no opt-out (§3.1, « Aucune dérogation »). A source declared whose reader this version does not hold is
`unknown`: a card too, approvable in one click. The `audit` source covers no line (SEC-A3e): it never enters a
verdict, it only shows a hint on a card.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import MappingProxyType

from glorfindel import proof_source
from glorfindel.corroboration_query import AUDIT_TABLE

SECTION_KEYS = ("sources",)
WAIT_MAX_S = 3600.0
# The account by its full resource id, never by its name (§5.4).
_STORAGE_ID = re.compile(r"^/subscriptions/[0-9a-fA-F-]{36}/resourceGroups/[-\w.()]{1,90}/providers/"
                         r"Microsoft\.Storage/storageAccounts/[a-z0-9]{3,24}$", re.IGNORECASE)
_TABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,60}_CL$")
# SEC-A3f: the thresholds of the flows' proof may be raised (M1b), never lowered under a handshake — SYN-ACKs
# retransmitted and RSTs make 40 to 74 bytes a packet (CR13); the test of life, from two minutes to an hour (CR6).
FLOW_BOUNDS = {"vm_mean_bytes": (75.0, 1500.0), "peer_mean_bytes": (75.0, 1500.0), "silent_s": (120.0, 3600.0)}


@dataclass
class CorroborationConfig:
    sources: tuple = field(default_factory=tuple)      # proof_source.Declaration, one per kind


def check_corroboration(raw: dict, check) -> CorroborationConfig:
    """The section, read by `config._Checker`: every problem said, all at once."""
    check.keys(raw, "corroboration", SECTION_KEYS)
    out, seen = [], set()
    for i, s in enumerate(check.items(raw.get("sources"), "corroboration.sources")):
        where = f"corroboration.sources[{i}]"
        if not isinstance(s, dict):
            check.bad(where, f"a table (kind, …) is expected, not {s!r}")
            continue
        kind = check.choice(s, "kind", where, proof_source.KINDS, default="")
        if not kind:
            if s.get("kind") is None:
                check.bad(f"{where}.kind", "required")
            continue
        if kind in seen:
            check.bad(f"{where}.kind", f"'{kind}' is declared already: one source per kind")
            continue
        seen.add(kind)
        check.keys(s, where, proof_source.COMMON_KEYS + proof_source.KIND_KEYS[kind])
        wait_s = check.seconds(s, "wait_s", where, 0.0) if s.get("wait_s") is not None else 0.0
        if wait_s > WAIT_MAX_S:
            check.bad(f"{where}.wait_s", f"at most {WAIT_MAX_S:g} seconds, not {wait_s:g}")
        params = _params(kind, s, where, check)
        out.append(proof_source.Declaration(kind=kind, wait_s=wait_s, params=MappingProxyType(params)))
    return CorroborationConfig(sources=tuple(out))


def _params(kind: str, s: dict, where: str, check) -> dict:
    if kind == "flow_blobs":
        sid = check.text(s, "storage_account_id", where, required=True).strip()
        if sid and not _STORAGE_ID.match(sid):
            check.bad(f"{where}.storage_account_id", "the full resource id of the storage account is expected "
                      "(/subscriptions/…/providers/Microsoft.Storage/storageAccounts/<name>), never its name alone")
        out = {"storage_account_id": sid}
        for key, (low, high) in FLOW_BOUNDS.items():
            if s.get(key) is None:
                continue
            value = s[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                check.bad(f"{where}.{key}", f"a number is expected (no quotes, no unit), not {value!r}"[:200])
                continue
            value = float(value)
            if not low <= value <= high:      # NaN and the infinities fail here too
                check.bad(f"{where}.{key}", f"between {low:g} and {high:g}, not {value:g}"
                          + (" — never below a handshake (CR13)" if key != "silent_s" and value < low else ""))
            out[key] = value
        return out
    table = check.text(s, "table", where, default=AUDIT_TABLE).strip()
    if not _TABLE.match(table):
        check.bad(f"{where}.table", f"the name of a custom table (…_CL) is expected, not {table!r}")
    out = {"table": table}
    if s.get("sudo_without_user_cmd") is not None:     # SEC-A3e: the image's sudo writes no USER_CMD (CR8)
        out["sudo_without_user_cmd"] = check.flag(s, "sudo_without_user_cmd", where, default=False)
    return out
