"""A VM's power state, read from its instance view (DET1, #1518): what tells a VM without a Heartbeat off
(stopped, deallocated) from one that runs with its agent or its DCR stopped — blind. Read only: the Reader
role's `Microsoft.Compute/virtualMachines/instanceView/read`.
"""
from __future__ import annotations

from glorfindel.response.ids import _parse_vm_resource_id


def power_of(view) -> str:
    """The instance view's `PowerState/<state>`, lowercase (`running`, `stopped`, `deallocated`, `starting`,
    `stopping`, `deallocating`) — '' when it says none."""
    for s in getattr(view, "statuses", None) or []:
        code = str(getattr(s, "code", "") or "")
        if code.lower().startswith("powerstate/"):
            return code.split("/", 1)[1].lower()
    return ""


class PowerMixin:
    def vm_power(self, resource_id: str) -> str:
        """The VM's power state, read from its instance view: '' when the view says none. Raises when it
        cannot be read (a 403, a VM gone, the network): never « stopped »."""
        if self.dry_run:
            return ""
        self._ensure_clients()
        rg, vm_name = _parse_vm_resource_id(resource_id)
        return power_of(self._compute.virtual_machines.instance_view(rg, vm_name))
