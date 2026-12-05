"""The rules a deleted VM's isolation left for a NIC no local record names — said, never taken off
(ISO22, R-C07).

A VM gone, its NICs with it: its release looks for the rules named for the NICs its records name
(`_known_nics`, `_gone_vm_rules`, I7S). Its state lost (a crash, a home wiped, another host's
isolation), it knew none: `released`, and the pair one of its NICs left on a shared NSG — aimed at
an address Azure hands to the next VM — stayed unsaid. Here, the NSGs of the subscription are read
once, and each rule named `glorfindel-iso-<vm>-<nic>-<mark>` is said when its mark proves it that
VM's NIC: the 128 bits of the NIC's id (`_nic_mark`), the id rebuilt in the VM's resource group. A
homonym's (another group, `web-2` beside `web`) never meets the mark. Read-only: nothing here writes,
and the release removes nothing more than before — the orphan sweep (U1) acts on such a rule only
when it cuts a live VM.

Not seen (said in docs/azure.md): a NIC in another resource group than its VM's, a name cut to
Azure's 80 characters (the NIC's name dropped), an earlier version's names (6 or 8 hex).
"""
from __future__ import annotations

from glorfindel.providers.azure.nsg import _is_mark, _nic_mark, _rule_name, MARK_SIZE
from glorfindel.providers.azure.sdk import _is_not_found
from glorfindel.response.ids import _parse_nic_resource_id, _parse_nsg_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line


def _nic_of(name: str, vm_name: str, base: str) -> str | None:
    """The NIC id a rule's name proves, or None: `glorfindel-iso-<vm>-<nic>[-b]-<mark>[-out]`, the
    NIC's id rebuilt under `base` (the VM's group) and hashed — its mark, or no proof (A0)."""
    head = f"glorfindel-iso-{vm_name.lower()}-"
    name = name.lower()
    if not name.startswith(head):
        return None
    rest = name[len(head):].removesuffix("-out")
    nic, _, mark = rest.rpartition("-")
    if not nic or len(mark) != MARK_SIZE or not _is_mark(mark):
        return None
    for short in (nic, nic.removesuffix("-b")):        # the second base (I4A): `-b` before the mark
        cid = f"{base}/providers/microsoft.network/networkinterfaces/{short}"
        if short and _nic_mark(cid) == mark:
            return cid
    return None


def _nic_now(network, cid: str, vm_name: str) -> str:
    """Where that NIC is now, as Azure answers: gone, kept on no VM, on another VM, or unread."""
    try:
        nic = network.network_interfaces.get(*_parse_nic_resource_id(cid))
    except Exception as exc:
        return "its NIC is gone too" if _is_not_found(exc) else (
            f"its NIC could not be read: {_first_line(exc)[:_ERR_MAX]}")
    holder = (getattr(getattr(nic, "virtual_machine", None), "id", None) or "").rstrip("/")
    if not holder:
        return "its NIC is kept, on no VM"
    rg, name = holder.split("/")[4], holder.rsplit("/", 1)[-1]
    if name.lower() == vm_name.lower():
        return (f"its NIC is now on VM {rg}/{name}, whose isolation has the same names — if that VM is not "
                "isolated (glorfindel list), these are the deleted VM's")
    return f"its NIC is now on VM {rg}/{name}"


def gone_left(network, resource_id: str, vm_name: str, known: list[str]) -> list[str]:
    """The rules named for a NIC of this deleted VM that no local record names (`known`: those it
    does, looked for by `_gone_vm_rules`), each said with its NSG — never taken off. A listing
    that fails is said: nothing found is not nothing there."""
    cut = resource_id.lower().find("/providers/")
    if cut < 0:
        return []
    base = resource_id[:cut].lower()
    seen = {k.rstrip("/").lower() for k in known}
    try:
        nsgs = list(network.network_security_groups.list_all())
    except Exception as exc:
        return [f"{vm_name} deleted: the rules named for NICs no local record names were not looked for "
                f"(NSG listing unreadable: {_first_line(exc)[:_ERR_MAX]})"]
    said: list[str] = []
    where: dict[str, str] = {}
    for nsg in nsgs:
        n_rg, n_name = _parse_nsg_resource_id(nsg.id)
        for r in (getattr(nsg, "security_rules", None) or []):
            name = _rule_name(r)
            cid = _nic_of(name, vm_name, base)
            if cid is None or cid in seen:
                continue
            if cid not in where:
                where[cid] = _nic_now(network, cid, vm_name)
            said.append(f"{n_rg}/{n_name}/{name} left: named for NIC {cid.rsplit('/', 1)[-1]} of {vm_name}, "
                        f"deleted, which no local record names ({where[cid]}) — not taken off by this release; "
                        f"take it off by hand if it is no longer wanted (az network nsg rule delete -g {n_rg} "
                        f"--nsg-name {n_name} -n {name}); the orphan sweep (U1) acts on it only if it cuts a "
                        "live VM")
    return said
