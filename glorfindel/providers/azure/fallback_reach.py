"""What the isolation by rules (the fallback) covers, and what it says it doesn't (ISO7a, #1690).

The fallback's deny pair is bounded to the NIC's own addresses on an NSG it shares, and sits on
one NSG. Four cases it doesn't cover whole, said rather than written over (no rule more, none
moved, none taken off):
- a NIC that forwards traffic (`enable_ip_forwarding`: an appliance, a hub's firewall, R-A09):
  what it forwards is addressed to others, never to the NIC — a bounded deny lets it through;
- a NIC whose ip-configurations sit in two subnets (R-A12): a subnet's NSG governs only the
  ip-configurations of its subnet — the others pass by it;
- another VNet's NIC that carries the same address behind the same NSG (R-A08): an NSG compares
  addresses without their VNet, the bounded deny cuts that NIC too — said, naming both VMs (the
  placement unchanged: a question open to the maintainer, written in the registry's R-A08);
- the orphan sweep's « partial listing » guard (R-C02): behind a subnet's NSG, a NIC the listing
  misses — its rule taken for an orphan — keeps the rule, said.
`VirtualNetwork` before the deny (R-A07) is read in nsg_addresses.py (`own_vnet`).

Reads only. Nothing here writes to Azure.
"""
from __future__ import annotations

import logging

from glorfindel.providers.azure.nsg_addresses import _side_is_any

FORWARDS = ("the NIC forwards traffic (IP forwarding): the fallback's rules cover only the NIC's own "
            "addresses, what it forwards passes them")
SUBNETS = ("the NIC's ip-configurations sit in several subnets: the rules on {nsg}, a subnet's NSG, "
           "leave the ip-configurations of the other subnets uncovered")


def forwards(nic) -> bool:
    """The NIC forwards packets not addressed to it (`enable_ip_forwarding`), read as the attribution (readers.py,
    SEC-A4) and the client's network snapshot read it: True only."""
    return getattr(nic, "enable_ip_forwarding", None) is True


def reach_of(nic) -> dict:
    """What a target notes of its NIC for the fallback's verdict: whether it forwards, and the subnet of each
    ip-configuration (all of them, not the first only: R-A12)."""
    subnets = sorted({str(sid).rstrip("/") for c in (getattr(nic, "ip_configurations", None) or [])
                      if (sid := getattr(getattr(c, "subnet", None), "id", None))}, key=str.lower)
    return {"forwarding": forwards(nic), "ip_subnets": subnets}


def fallback_gaps(t: dict, nsg_rg: str, nsg_name: str, rule: str, rules: list) -> list[str]:
    """Why a deny pair that holds on this NSG (`rule`, its inbound name; `rules`, the NSG's listing) still
    leaves part of the NIC's traffic through: [] when it covers the NIC whole. Any/any on the NIC's own NSG
    covers everything; bounded to the NIC's addresses, not what it forwards; on a subnet's NSG, not the
    ip-configurations of another subnet."""
    by_name = {(getattr(r, "name", "") or "").lower(): r for r in rules or []}
    r_in, r_out = by_name.get(rule.lower()), by_name.get(f"{rule}-out".lower())
    gaps: list[str] = []
    if t.get("forwarding") and not (r_in is not None and r_out is not None and _side_is_any(r_in, "destination")
                                    and _side_is_any(r_out, "source")):
        gaps.append(FORWARDS)
    own = str(t.get("own_nsg_id") or "").rstrip("/").lower()
    on_own = own.endswith(f"/resourcegroups/{nsg_rg.lower()}/providers/microsoft.network/"
                          f"networksecuritygroups/{nsg_name.lower()}")
    if len({s.lower() for s in t.get("ip_subnets") or []}) > 1 and not on_own:
        gaps.append(SUBNETS.format(nsg=f"{nsg_rg}/{nsg_name}"))
    return gaps


def _vnet(subnet_id: str) -> str:
    return str(subnet_id or "").lower().split("/subnets/", 1)[0]


def note_same_address(network, guard: dict, t: dict, nsg_rg: str, nsg_name: str, ips: list[str],
                      mates: list[str]) -> None:
    """After a deny bounded to `ips` on this NSG is written (the reads never delay it): the NICs it governs in
    another VNet that carry one of the same addresses (R-A08) — noted in `guard["same_address"]`, never a reason
    to place it elsewhere (a question open to the maintainer, the registry's R-A08). The NSG read once; the
    subscription's NICs listed (once per isolation) as soon as it governs another NIC than the VM's, the same VNet
    included, or a subnet of another VNet. A read that fails is said (`guard["same_address_unread"]`), never
    « nobody »."""
    try:
        nsg = network.network_security_groups.get(nsg_rg, nsg_name)
        subnets = {str(s.id).rstrip("/").lower() for s in (getattr(nsg, "subnets", None) or []) if getattr(s, "id", None)}
        attached = {str(n.id).rstrip("/").lower() for n in (getattr(nsg, "network_interfaces", None) or [])
                    if getattr(n, "id", None)}
        own_vnets = {_vnet(s) for s in t.get("ip_subnets") or [t.get("subnet_id") or ""]}
        ours = {m.rstrip("/").lower() for m in mates}
        if not attached - ours and all(_vnet(s) in own_vnets for s in subnets):
            return
        if "nics_listed" not in guard:
            guard["nics_listed"] = list(network.network_interfaces.list_all())
        wanted = {ip.lower() for ip in ips}
        for nic in guard["nics_listed"]:
            nid = str(nic.id).rstrip("/").lower()
            if nid in ours:
                continue
            for c in getattr(nic, "ip_configurations", None) or []:
                ip = getattr(c, "private_ip_address", None)
                sid = str(getattr(getattr(c, "subnet", None), "id", None) or "").rstrip("/").lower()
                if ip and ip.lower() in wanted and (nid in attached or sid in subnets):
                    vm = str(getattr(getattr(nic, "virtual_machine", None), "id", None) or "")
                    guard.setdefault("same_address", []).append({
                        "ip": ip, "nsg": f"{nsg_rg}/{nsg_name}", "nic": nid.rsplit("/", 1)[-1],
                        "vm": vm.rstrip("/").rsplit("/", 1)[-1] or "?", "for": t["nic_short"]})
    except Exception as exc:
        guard.setdefault("same_address_unread", []).append(
            f"{nsg_rg}/{nsg_name}: {(str(exc).strip().splitlines() or [type(exc).__name__])[0][:200]}")


def said_same_address(vm_name: str, guard: dict) -> dict:
    """What the isolation's outcome says of `note_same_address`'s findings (R-A08): `same_address` and its
    note, in the journal too — both VMs named. Nothing found, nothing said."""
    found, unread = guard.get("same_address") or [], guard.get("same_address_unread") or []
    out: dict = {}
    if found:
        out["same_address"] = found
        out["same_address_note"] = "; ".join(
            f"the fallback's deny for {vm_name} (NIC {f['for']}) on {f['nsg']} also cuts {f['vm']} (NIC {f['nic']}), "
            f"which carries the same address {f['ip']} in another VNet" for f in found)
    if unread:
        out["same_address_unread"] = unread
        out["same_address_note"] = "; ".join(x for x in (
            out.get("same_address_note"), "whether the fallback's deny for " + vm_name + " also cuts a NIC of "
            "another VNet with the same address is not known (" + "; ".join(unread) + ")") if x)
    if out:
        logging.getLogger(__name__).warning("isolate_vm %s: %s", vm_name, out["same_address_note"])
    return out


def unlisted_behind(network, listed: set[str]):
    """The orphan sweep's « partial listing » guard for a subnet's NSG (R-C02): `why(subnets)` — the NICs whose
    ip-configurations sit in these subnets (read from each subnet, once), one missing from the NIC listing:
    the listing is partial, nothing taken off. A subnet that can't be read keeps the rule too. "": all listed."""
    seen: dict[str, str] = {}

    def why(subnets: set[str]) -> str:
        from glorfindel.providers.azure.sdk import _is_not_found
        for sid in sorted(subnets):
            if sid not in seen:
                parts = sid.split("/")
                try:
                    sub = network.subnets.get(parts[parts.index("resourcegroups") + 1],
                                              parts[parts.index("virtualnetworks") + 1], parts[-1])
                    nics = {str(c.id).lower().split("/ipconfigurations/", 1)[0]
                            for c in (getattr(sub, "ip_configurations", None) or []) if getattr(c, "id", None)}
                    # A scale set's NIC (`…/virtualmachinescalesets/<vmss>/virtualmachines/<n>/networkinterfaces/…`,
                    # an AKS node pool's) is never in the NIC listing, and never ours: Glorfindel isolates
                    # standalone VMs only (response/ids.py, `_is_backupable_vm`). Out of the comparison.
                    missing = sorted(n for n in nics if "/networkinterfaces/" in n and n not in listed
                                     and "/virtualmachinescalesets/" not in n)
                    seen[sid] = (f"a NIC of the subnet {parts[-1]} behind this NSG is missing from the NIC listing "
                                 f"({missing[0].rsplit('/', 1)[-1]}; read rights?): the listing is partial"
                                 if missing else "")
                except Exception as exc:
                    seen[sid] = "" if _is_not_found(exc) else (
                        f"the subnet {parts[-1]} behind this NSG could not be read "
                        f"({(str(exc).strip().splitlines() or [type(exc).__name__])[0][:200]}): its NICs are unknown")
            if seen[sid]:
                return seen[sid]
        return ""
    return why
