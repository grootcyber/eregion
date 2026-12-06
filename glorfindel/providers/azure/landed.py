"""One deny of ours written and counted, a write that raised read again (PRB2, #1804).

An isolation (isolation.py) and a block (blocks.py) count each rule they write in `applied`: what their
partial state names, so that the release, the unblock, the reset — and, for a block, its expiry by
Glorfindel alone, read from its entry — find it. A write can land on the NSG and still raise (a 429 after
it, its answer lost): counted only once answered, the first such write of a NIC left `applied` empty, no
state written at all, the rule on the NSG with nothing naming it — found again only by its name, at an
operator's release, unblock or reset; never by the expiry of a block of the Internet, never seen by the
console. The same family as PRB1's probation rule (probation_rule.py): a write that raised is read; read
not absent — present, or the read failing too —, it is counted, and the error raised as before.

Only what nothing names yet is counted:
- a rule already on the NSG when the plan read it (`existing`) was there before the write — a refused
  re-application of a rule of ours, an earlier hold's (its state names it still, or its name finds it, as
  before) —, not counted (L1V's sequence, #864);
- a write that fails on the first NIC whose rules counted are all named already by the state on that NSG
  (`named_already`: the VM's isolation, the address's block entry) — the reassertion putting back a rule
  gone, its write landed under a 429 — leaves that state as it is, the error raised bare: written partial,
  a whole hold was never reasserted again (`_held_by_an_operation`), its next disappearance neither put
  back nor said (the review of PRB2).
Not more: a failure on a later NIC, after others were written, still writes the state partial (as on
main); and a write refused before it lands whose read fails too (a 429, then a 429 on the read) is
counted, though absent — the safe side, a release deleting a rule that is not there changes nothing.
"""
from __future__ import annotations


def put_counted(conn, applied: list, existing: list, nsg_rg: str, nsg_name: str, name: str,
                *args, **kwargs) -> None:
    """Write the deny `name` (`conn._put_deny_rule`), then add it to `applied`. The write raises: a rule
    not among `existing` (the NSG's rules as the plan read them) is read (`conn._rule_state`); not absent,
    it is added all the same, then the error raised."""
    try:
        conn._put_deny_rule(nsg_rg, nsg_name, name, *args, **kwargs)
    except Exception:
        had = any((getattr(r, "name", "") or "").lower() == name.lower() for r in existing)
        if not had and conn._rule_state(nsg_rg, nsg_name, name) != "absent":
            applied.append(name)
        raise
    applied.append(name)


def named_already(applied: list, placements: list, nsg_rg: str, nsg_name: str) -> bool:
    """Every rule of `applied` named already, on this NSG, by a placement of the state as it stands — an
    isolation's (`rule_in`, `rule_out`, `applied`), a block's (`rule`, its `-out`). Nothing counted: False."""
    here = ((nsg_rg or "").lower(), (nsg_name or "").lower())
    names: set[str] = set()
    for p in placements or []:
        if ((p.get("nsg_rg") or "").lower(), (p.get("nsg_name") or "").lower()) != here:
            continue
        names.update(n.lower() for n in (p.get("rule_in"), p.get("rule_out"), *(p.get("applied") or [])) if n)
        if p.get("rule"):
            names.update({p["rule"].lower(), f'{p["rule"]}-out'.lower()})
    return bool(applied) and all(n.lower() in names for n in applied)
