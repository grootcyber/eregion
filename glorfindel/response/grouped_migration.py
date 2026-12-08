"""The watch's pass of the migration into the grouped pair (BLK2b4, #1822; docs/design/blocage-groupe.md §7).

Behind the switch `grouped_names.GROUPED`, off: with it off, nothing is read. BLK2-Q1 « Watch partout »: before each
reassertion pass, the watch moves the blocks per address of every VM into its grouped pair — in every mode,
`human_only` included (a named exception to I5 and to that mode's contract: the form only, never a block; the
connector's `migrate_grouped` writes no address that its own pair per address doesn't hold on Azure). Never on a
configuration it can't read (the watch then only alerts). Never raises: a VM that fails is said, the next pass
tries again (each step is resumable).
"""
from __future__ import annotations


def migrate_pass(connector, autonomy) -> list[dict]:
    """One pass: a row per VM with a pair per address to move ({kind, vm, outcome, detail})."""
    from glorfindel.providers.azure.grouped_names import grouped_on
    if not grouped_on() or autonomy is None:   # off; or a configuration unreadable: alerts only (U4)
        return []
    from glorfindel.providers.interface import provided
    migrate = provided(connector, "migrate_grouped", on_class=True)   # a hook: an adapter without it moves nothing
    if migrate is None:
        return []
    from glorfindel.providers.azure.grouped_migrate import migratable, old_placements
    from glorfindel.providers.azure.perimeter_list import perimeter_movable
    from glorfindel.response.state import active_blocks
    vms = sorted({str(e.get("resource_id") or "").rstrip("/") for e in active_blocks()
                  if migratable(e) and old_placements(e) or perimeter_movable(e)} - {""})   # BLK2b3: the lists too
    wanted = list(vms)                         # every mode, human_only included (BLK2-Q1: the form only)
    report: list[dict] = []
    for rid in wanted:
        vm = rid.rsplit("/", 1)[-1]
        try:
            out = migrate(resource_id=rid)
        except Exception as exc:
            report.append({"kind": "migrate", "vm": vm, "outcome": "failed", "detail": str(exc)[:300]})
            continue
        if out.get("migrated") or out.get("failed"):
            report.append({"kind": "migrate", "vm": vm, "outcome": out.get("status", ""),
                           "detail": "; ".join([*out.get("migrated", []), *out.get("failed", [])])[:300]})
    return report
