"""Where a probation's ports rule stayed when it is out of its place (INV6b, #1828; docs/design/levee-probation.md
§7.3; Jonathan's decision of 07/12, Q12, A « say true »).

LEV4 r2 leaves the rule where it stood when a card of the VM changes its address: `displaced`, said by the
reassertion, never moved. INV6 (#1672) found three things said wrong of it; here, the one source of what is
read and said of it, nothing more placed nor moved:
- `read`: through the adapter's declared reads only (never a write) — each placement whose card is proven gone
  from an address the rule aims at (`nic_left_addresses`), that old address, and the VM that holds it now
  (`private_ip_owners`: none read alone, or not read, is said so — never « nobody » on a failed read);
- `facts`: what a card said of it — another card only for a fact not said yet (an old address, a VM holding it:
  the card comes in general before another VM takes the address, the reassertion reads it again each pass);
- `ports_said`: the probation's line (the console's lift card, `glorfindel list`, the bot, `glorfindel
  probation status`) — never « closed » once the rule is said displaced;
- `card_said`: the card's sentence, the old address and its holder named.
"""
from __future__ import annotations

import ipaddress


def _last(resource_id) -> str:
    return str(resource_id or "").rstrip("/").rsplit("/", 1)[-1] or "?"


def _ip(text) -> str:
    try:
        return str(ipaddress.ip_address(str(text).strip()))
    except ValueError:
        return str(text).strip().lower()


def _left(left, p: dict, ip: str, resource_id: str) -> bool:
    """The card proven gone from `ip` — a read that fails, or says anything else, proves nothing."""
    try:
        return left(str(p.get("nic_id") or ""), [ip], resource_id) is True
    except Exception:                                        # noqa: BLE001 — unproven: not said moved
        return False


def _owners(connector):
    """{address: the VM's id} as the adapter lists them; a str (why) when they can't be read."""
    from glorfindel.providers.interface import provided
    owners = provided(connector, "private_ip_owners")
    if owners is None:
        return "the adapter does not list who holds an address"
    try:
        found = owners()
    except Exception as exc:                                 # noqa: BLE001 — said « not read », never « nobody »
        return (str(exc).strip().splitlines() or [type(exc).__name__])[0][:200]
    if not isinstance(found, dict):
        return "the listing of the addresses answered nothing readable"
    return {_ip(ip): str(vm) for ip, vm in found.items()}


def _holder(owner: str) -> str:
    from glorfindel.detection_rules import appliance_of
    return appliance_of(owner) or owner


def read(connector, resource_id: str, placements) -> dict:
    """Where the rule stayed (read only): {"moved": [{"nic", "nsg", "priority", "old", "taken_by" |
    "taken_by_unread"}]} — `moved` empty when no card is proven gone from an address of its rule (the rule
    out of its place for another reason: an allow before it, a card added, a subnet changed)."""
    from glorfindel.providers.interface import provided
    left = provided(connector, "nic_left_addresses")
    if left is None:
        return {}
    moved, owners = [], None
    for p in placements or []:
        old = [_ip(ip) for ip in p.get("ips") or [] if _left(left, p, str(ip), resource_id)]
        if not old:
            continue
        if owners is None:
            owners = _owners(connector)
        entry = {"nic": _last(p.get("nic_id")), "nsg": str(p.get("nsg_name") or "?"),
                 "priority": str(p.get("priority") or "?"), "old": old}
        if isinstance(owners, str):
            entry["taken_by_unread"] = owners
        else:
            mine = str(resource_id or "").rstrip("/").lower()
            entry["taken_by"] = [{"ip": ip, "vm": _last(_holder(owners[ip]))} for ip in old
                                 if ip in owners and _holder(owners[ip]).rstrip("/").lower() != mine]
        moved.append(entry)
    return {"moved": moved} if moved else {}


def _moved(record) -> list[dict]:
    """The moved entries a record holds, each of the form `read` writes; anything else read as none."""
    moved = (record or {}).get("moved") if isinstance(record, dict) else None
    return [m for m in moved if isinstance(m, dict) and isinstance(m.get("old"), list) and m["old"]] \
        if isinstance(moved, list) else []


def facts(record) -> set[str]:
    """What a record says: each old address of a card, each VM holding one now."""
    out = set()
    for m in _moved(record):
        out |= {f"old {m.get('nic')} {ip}".lower() for ip in m["old"]}
        out |= {f"taken {t.get('vm')} {t.get('ip')}".lower() for t in m.get("taken_by") or [] if isinstance(t, dict)}
    return out


def _who(m: dict) -> str:
    taken = [t for t in m.get("taken_by") or [] if isinstance(t, dict)]
    if taken:
        return ", held by " + ", ".join(f"{t.get('vm')}" for t in taken)
    if m.get("taken_by_unread"):
        return ", its holder not read"
    return ", held by no VM alone"


def ports_said(rule: dict, where: str) -> str:
    """The rule said displaced: its ports « not known closed », never « closed »; the old address and who holds
    it, when a card is proven gone from it."""
    moved = _moved(rule.get("displaced"))
    if not moved:
        return f"ports not known closed: the rule is no longer in its place ({where})"
    return "ports not known closed: the rule stayed on the old address " + "; ".join(
        f"{', '.join(m['old'])} ({m.get('nsg')}@{m.get('priority')}{_who(m)})" for m in moved)


def card_said(vm: str, record) -> str:
    """The card's sentence: each card's old address the rule stayed on, and the VM that holds it now."""
    out = []
    for m in _moved(record):
        old = ", ".join(m["old"])
        line = (f"{vm}'s card {m.get('nic')} left {old}: the rule stayed on that address, on {m.get('nsg')} at "
                f"{m.get('priority')}, and no longer closes that card's administration ports.")
        taken = [t for t in m.get("taken_by") or [] if isinstance(t, dict)]
        if taken:
            line += " " + "; ".join(f"{t.get('ip')} is now held by {t.get('vm')}" for t in taken) + (
                f": behind {m.get('nsg')}, the rule denies the Internet its administration ports until the "
                "probation ends.")
        elif m.get("taken_by_unread"):
            line += f" Who holds {old} now is not known ({m['taken_by_unread']})."
        else:
            line += (f" No VM is read holding {old} alone now (nobody, or VMs of several networks); one that takes "
                     f"it behind {m.get('nsg')} is cut by the rule until the probation ends.")
        out.append(line)
    return " ".join(out)
