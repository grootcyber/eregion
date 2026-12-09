"""The sessions of a blocked address cut on its VM (ISO6b, #1824): `ss -K`, through Run Command,
limited to that address — never every session of the VM.

Why. A deny rule stops the NEW connections only (measured 2026-10-05, L7): a session already open from
the blocked address stays open. The maintainer's decision of 07/12 (Q1, option 3, « couper si vu
réussi »): the core (glorfindel/block_cut.py) asks this cut only when the watch saw a sshd « Accepted »
line from that address (the correlation, COR1); else the card says « new connections only » (and, ISO6c, what
isolating the VM would cut by its system: this cut's `unsupported` under Windows is read as the VM's system).

What it cuts. The established TCP sessions whose remote end is the address (`dst`: what the VM sees on the
other side, a session it accepted from the address or one it opened towards it), an IPv4 also in its IPv6
form (`::ffff:a.b.c.d`, how a dual-stack socket writes it). The rest of the VM is untouched: the filter
names that address alone, validated as one host before it reaches the shell. What `ss` does not see —
containers, kernel tunnels, UDP — is said as for the isolation's drain (`policy.drain_scope`, ISO10a).

Its trace (SID1). The time the cut is asked is written on the block's entry (`drains_at`), just before its
Run Command: the watch over Glorfindel's own identity (own_run_command.py) reads it, as an isolation's, and
never takes this cut for a command outside a drain.

What it does not do. It is not followed past its first wait (the isolation's drain is, DRN1: its poller is
kept by VM, and this one must never replace it): still running then, `pending`, and the verdict says it was
not followed (block_cut.verdict). A refused Run Command (the « Session Drain » role, VM by VM) is said; the
block stays in place either way. Never raises.
"""
from __future__ import annotations

import ipaddress
import shlex
import time
from datetime import datetime, timezone

from glorfindel.providers.azure import run_command
from glorfindel.providers.azure.sdk import _enum_text, _is_iam_error
from glorfindel.response.ids import _parse_vm_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line, drain_scope, single_host_ip

# The refusal of the Run Command, said as the isolation's (SEC11, R-03): the role is given VM by VM.
CUT_REFUSED = ("Run Command refused on this VM: the role \"Eregion Glorfindel Session Drain\" is not there "
           "(it is given VM by VM, to the VMs Glorfindel defends: session_drain_vms) — ")


def address_filter(ip: str) -> str:
    """The `ss` filter of one address, quoted for the shell: the address, and an IPv4 in its IPv6 form too.
    Raises ValueError when `ip` is not one host's address (nothing else ever reaches the shell, nor `ss`'s
    grammar): the approval's judge (`policy.single_host_ip`: no range, nor an unspecified, loopback, multicast
    or link-local address), and never an IPv6 zone (`%<scope>`: its text would be written inside the filter)."""
    if "%" in str(ip):
        raise ValueError(f"an IPv6 zone is refused: {str(ip)[:60]!r}")
    addr = ipaddress.ip_address(single_host_ip(str(ip)))
    if addr.version == 4:
        flt = f"( dst {addr} or dst [::ffff:{addr}] )"
    else:
        flt = f"( dst [{addr}] )"
    return shlex.quote(flt)


def cut_script(ip: str) -> list[str]:
    """The Run Command's lines: cut, then count what is left from that address (loudly, as L7's)."""
    flt = address_filter(ip)
    return [
        f"ss -K state established {flt} >/dev/null 2>&1",
        f"if out=$(ss -Htn state established {flt} 2>/dev/null); "
        f"then echo \"glorfindel-drain-remaining=$(printf '%s\\n' \"$out\" | grep -c .)\"; "
        f"else echo glorfindel-drain-remaining=error; fi",
    ]


def _note_asked(resource_id: str, ip: str) -> None:
    """The cut's time on the block's entry (SID1), the last DRAINS_KEPT; never raises (the cut goes on)."""
    try:
        from glorfindel.providers.azure.own_run_command import DRAINS_KEPT
        from glorfindel.response.state import _load_block_entries, _update_block_entry
        entry = next((e for e in _load_block_entries(resource_id) if e.get("ip") == ip), None)
        if entry is None:
            return
        kept = entry.get("drains_at")
        times = [t for t in kept if isinstance(t, str)] if isinstance(kept, list) else []
        at = datetime.now(timezone.utc).isoformat()
        _update_block_entry(resource_id, ip, drains_at=[*times, at][-DRAINS_KEPT:])
    except Exception:
        pass


class BlockDrainMixin:
    """drain_blocked_ip (part of AzureConnector)."""

    def drain_blocked_ip(self, resource_id: str, ip: str) -> dict:
        """Cut the VM's established TCP sessions with `ip` alone (`ss -K`, Run Command). Never raises."""
        if self.dry_run:
            return {"status": "dry_run", "ip": ip}
        try:
            script = cut_script(ip)
            self._guard_write("drain_blocked_ip")
            self._ensure_clients()
            from azure.mgmt.compute.models import RunCommandInput
            rg, vm_name = _parse_vm_resource_id(resource_id)
            vm = self._compute.virtual_machines.get(rg, vm_name)
            os_type = _enum_text(getattr(getattr(vm.storage_profile, "os_disk", None), "os_type", "") or "")
            if "windows" in os_type.lower():
                return {"status": "unsupported", "ip": ip,
                        "note": "Windows: the sessions already open from this address are not cut"}
            _note_asked(resource_id, ip)
            asked = time.time()
            poller = self._compute.virtual_machines.begin_run_command(
                rg, vm_name, RunCommandInput(command_id="RunShellScript", script=script))
            done, res = run_command.wait(poller, run_command.DRAIN_FIRST_WAIT_S)
            if not done:
                return {"status": "pending", "ip": ip, "waited_s": round(time.time() - asked), **drain_scope(),
                        "note": "Run Command still running on Azure after its first wait — not followed"}
            return {**run_command.drain_outcome(res), "ip": ip}
        except Exception as e:
            if _is_iam_error(str(e)):
                return {"status": "failed", "refused": True, "ip": ip,
                        "error": (CUT_REFUSED + _first_line(e))[:_ERR_MAX]}
            return {"status": "failed", "ip": ip, "error": _first_line(e)[:_ERR_MAX]}
