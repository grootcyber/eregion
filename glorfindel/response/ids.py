"""Resource ids: comparison, parts, subscription (moved from actions.py, A1).

Every id Glorfindel records today is an Azure resource id.
"""
from __future__ import annotations



def _same_id(a: str, b: str) -> bool:
    return (a or "").rstrip("/").lower() == (b or "").rstrip("/").lower()


def _subscription_of(resource_id: str) -> str:
    parts = (resource_id or "").split("/")
    for i, part in enumerate(parts[:-1]):
        if part.lower() == "subscriptions":
            return parts[i + 1]
    return ""


def _is_backupable_vm(resource_id: str) -> bool:
    """True only for a standalone Microsoft.Compute/virtualMachines.

    Azure Backup IaaS-VM protects standalone VMs only. NOT a backup item (and the
    VM-oriented checks — backup/NSG/compute — don't apply): a VMSS instance, an AKS
    managed cluster (Microsoft.ContainerService/managedClusters — what the AMA heartbeat
    actually reports for AKS nodes, NOT the VMSS-instance id), or any other resource.
    Allowlisting standalone VMs is more robust than denylisting each non-VM type."""
    low = resource_id.lower()
    return (
        "/providers/microsoft.compute/virtualmachines/" in low
        and "/virtualmachinescalesets/" not in low
    )


VM_ID_FORM = "/subscriptions/<subscription>/resourceGroups/<group>/providers/Microsoft.Compute/virtualMachines/<name>"


class NotAVmId(ValueError):
    """An action aimed at a VM given an id that is not a standalone VM's (ISO17, R-A14)."""


def standalone_vm_id(resource_id) -> str:
    """The id given, its one trailing slash taken off, when it is a standalone VM's — `VM_ID_FORM`, case ignored,
    nothing more (no scale set's instance, no extra segment) —; NotAVmId otherwise (ISO17, R-A14). The actions
    aimed at a VM read its last segment as the VM's name (`_parse_vm_resource_id`): a scale set's instance, a
    NIC's or a disk's id named a VM of that name, and that VM was isolated."""
    import re
    if isinstance(resource_id, str) and re.fullmatch(
            r"/subscriptions/[^/]+/resourcegroups/[^/]+/providers/microsoft\.compute/virtualmachines/[^/]+/?",
            resource_id, flags=re.IGNORECASE):
        return resource_id[:-1] if resource_id.endswith("/") else resource_id
    raise NotAVmId(f"not a standalone VM's id: {resource_id!r} — expected {VM_ID_FORM} (no scale set's "
                   "instance, no other resource, nothing after the name): nothing read, nothing written")


def _parse_vm_resource_id(resource_id: str) -> tuple[str, str]:
    parts = resource_id.split("/")
    rg_idx = next(i for i, p in enumerate(parts) if p.lower() == "resourcegroups")
    return parts[rg_idx + 1], parts[-1]


def _parse_nic_resource_id(resource_id: str) -> tuple[str, str]:
    return _parse_vm_resource_id(resource_id)


def _parse_nsg_resource_id(resource_id: str) -> tuple[str, str]:
    return _parse_vm_resource_id(resource_id)


def _subnet_id_of(nic) -> str | None:
    """The id of the subnet the NIC's first IP configuration lies on, as Azure gives it; None without one."""
    sub = getattr(getattr((getattr(nic, "ip_configurations", None) or [None])[0], "subnet", None), "id", None)
    return sub if isinstance(sub, str) and sub else None


def _parse_subnet_resource_id(resource_id: str) -> tuple[str, str, str]:
    """(resource group, virtual network, subnet) of a subnet's id."""
    parts = resource_id.split("/")
    low = [p.lower() for p in parts]
    return parts[low.index("resourcegroups") + 1], parts[low.index("virtualnetworks") + 1], parts[-1]
