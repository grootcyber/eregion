"""What an isolation notes of the VM, for the lift after a restore (LEV2, #690;
docs/design/levee-probation.md §8, Q16): its disks, the original ones a restore in place leaves as
evidence, and the rules of each customer NSG the isolation read — both from the reads the isolation
made anyway, never a call more (the machine of the invariants counts its faults by call)."""
from __future__ import annotations


def disks_at_isolation(vm, previous: dict | None) -> dict:
    """The VM's managed disks, noted at its isolation (LEV2, docs/design/levee-probation.md §8):
    {"os": id, "data": [ids], "ids": [all]} — or {"ids": [], "why"} when the VM read names none.
    A state that already notes them keeps its own: a VM isolated again before its release has the
    disks of its first isolation, those a restore in place leaves as evidence. Read from the VM
    the isolation already read, never written to (Glorfindel never touches them)."""
    kept = (previous or {}).get("disks_at_isolation")
    if isinstance(kept, dict) and kept.get("ids"):
        return kept
    storage = getattr(vm, "storage_profile", None)
    os_disk = str(getattr(getattr(getattr(storage, "os_disk", None), "managed_disk", None), "id", "") or "")
    data = [str(getattr(getattr(d, "managed_disk", None), "id", "") or "")
            for d in getattr(storage, "data_disks", None) or []]
    data = [d for d in data if d]
    if not os_disk and not data:
        return {"ids": [], "why": "la VM lue à l'isolement ne nomme aucun disque managé"}
    return {"os": os_disk, "data": data, "ids": [d for d in [os_disk, *data] if d]}


def zone_at_isolation(vm, previous: dict | None) -> str:
    """The VM's zone as its tags say it in the read the isolation made (LEV3, §5.1): ``bench``, ``twin``,
    ``production``, or "" when its tag is absent or none of the three (read later as ``production``). An
    isolation again keeps the most prudent of this and the zone already noted: tags changed between
    two isolations never make a VM of production pass for one of the bench."""
    from eregion_core.inscription import ZONE_TAG
    from glorfindel.response.lift import prudent_zone
    tags = getattr(vm, "tags", None) or {}
    zone = str(tags.get(ZONE_TAG) or "") if isinstance(tags, dict) else ""
    zone = zone if zone in ("bench", "twin", "production") else ""
    if isinstance(previous, dict) and "zone_at_isolation" in previous:
        return prudent_zone(previous.get("zone_at_isolation"), zone)
    return zone


class RulesSeen(dict):
    """`rules_seen` of an isolation, {(group, NSG): its rules as the plan listed them}, and when each was
    put here — just after its listing (ISO14): `listed_at`. A list is the rules' content before a gesture
    only when read before it; the moment on the host's clock, its distance to Azure's under SKEW."""

    def __init__(self):
        super().__init__()
        self.listed_at: dict = {}

    def __setitem__(self, key, value):
        from datetime import datetime, timezone
        self.listed_at[key] = datetime.now(timezone.utc).isoformat()
        super().__setitem__(key, value)


def nsg_rules_at_isolation(seen: dict, previous: dict | None, resource_id: str) -> dict:
    """The rules of each customer NSG the isolation read, noted with it (Q16, LEV2): {NSG id,
    lowercase: {rule name, lowercase: rule_record, LISTED_AT: when it was read}}. A rule of a shared NSG
    written or DELETED later is judged on what it covered before (glorfindel/providers/azure/door.py,
    ISO14): this list, when read before the gesture. An NSG the state already notes keeps its first list
    and its moment. Read by the plan anyway: no call more."""
    from glorfindel.providers.azure.door_rules import LISTED_AT, rule_record
    from glorfindel.response.ids import _subscription_of
    sub = _subscription_of(resource_id)
    out: dict = {}
    for (rg, name), rules in seen.items():
        if not rg or not name:
            continue
        nid = f"/subscriptions/{sub}/resourceGroups/{rg}/providers/Microsoft.Network/networkSecurityGroups/{name}"
        out[nid.lower()] = {str(getattr(r, "name", "") or "").lower(): rule_record(r) for r in rules or []}
        if (rg, name) in getattr(seen, "listed_at", {}):
            out[nid.lower()][LISTED_AT] = seen.listed_at[(rg, name)]
    kept = (previous or {}).get("nsg_rules_at_isolation")
    if isinstance(kept, dict):
        out.update({k: v for k, v in kept.items() if isinstance(v, dict)})
    return out
