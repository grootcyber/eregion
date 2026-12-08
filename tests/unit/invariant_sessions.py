"""The sessions a VM holds open, read in the test's world (ISO6, #1535): I3K and I4K of the invariant machine.

The fake opens a session when the NSGs let it in and never closes one for a rule; only a `ss -K` it ran in the
VM does (tests/unit/fake_sessions.py, the bench's measure of 08/12). The oracles read those sessions — which
the test opened, which are still open — never the code's outcome for what they are (A0); the code's words are
what they judge:

- I3K: what a block's cut counts left (`session_cut`: drained, none; partial, `remaining`) is what is left of the
  attacker's sessions on its VM — none when it says them cut; a block whose login was seen, its check verified (`block_cut.verdict`), leaves none either; a block with no login seen
  says « new connections only » (`block_cut.said_done`) — and the attacker's sessions it left open are then
  what it says. An isolation whose drain says its sessions cut leaves none but those the operator's forensic
  access spares on purpose (a source configured, its port 22 or 3389) and the VM's own links the test opened
  (`fake_sessions.OWN_LINKS`: the WireServer, IMDS, the loopback), which a drain leaves on purpose.
- I4K: a block's cut closes the attacker's sessions on its VM, nothing else — not the operator's, not anyone
  else's, not another VM's; an isolation's drain closes none on another VM.
"""
from __future__ import annotations

import ipaddress

from glorfindel import block_cut

from . import fake_sessions
from .fake_azure import ATTACKER

FORENSIC_PORTS = (22, 3389)


def opened(az, vms) -> dict[str, dict[int, str]]:
    """Each VM's sessions open now: their number, their peer."""
    return {vm: {s["n"]: s["peer"] for s in fake_sessions.held(az, vm)} for vm in vms}


def _closed(before: dict, after: dict) -> dict[str, dict[int, str]]:
    return {vm: {n: p for n, p in ns.items() if n not in after[vm]} for vm, ns in before.items() if vm in after}


def only_the_attackers_closed(before: dict, after: dict, vm: str, what: str) -> None:
    """I4K: what a block (and its cut) closed — the attacker's sessions on its VM, nothing else."""
    for v, gone in _closed(before, after).items():
        wrong = sorted(p for p in gone.values() if v != vm or p != ATTACKER)
        assert not wrong, f"I4K: {what} on {vm} closed sessions of {wrong} on {v}"


def none_closed_elsewhere(before: dict, after: dict, vm: str, what: str) -> None:
    """I4K: an isolation's drain closes sessions on its own VM alone."""
    for v, gone in _closed(before, after).items():
        assert v == vm or not gone, f"I4K: {what} on {vm} closed sessions of {sorted(gone.values())} on {v}"


def block_said(az, vm: str, out, check, seen: bool, what: str) -> None:
    """I3K: what a block says of the attacker's sessions on its VM, judged on the sessions still open."""
    if not isinstance(out, dict) or out.get("status") != "blocked":
        return
    left = [s for s in fake_sessions.held(az, vm) if s["peer"] == ATTACKER]
    forms = sorted({s["form"] for s in left})
    cut = out.get("session_cut")
    if isinstance(cut, dict) and cut.get("status") in ("drained", "partial"):
        # What its count says is left of the attacker's sessions is what is left: none when it says them cut.
        said_left = int(cut.get("remaining") or 0)
        assert said_left == len(left), (
            f"I3K: {what} on {vm}: its cut says {said_left} session(s) of the attacker left ({cut['status']}), "
            f"{len(left)} open {forms}")
    if not left:
        return
    if seen:
        assert (check or {}).get("verified") is not True, (
            f"I3K: {what}: a login seen, the block verified, {len(left)} session(s) of the attacker still open "
            f"on {vm} {forms}: {check}")
    else:
        said = block_cut.said_done("block_suspicious_ip", out)
        assert said.startswith(block_cut.NEW_ONLY.rstrip(".")), (
            f"I3K: {what}: no login seen, the attacker's sessions open on {vm}, not said new connections only: {said!r}")


def isolation_said(az, vm: str, out, spared) -> None:
    """I3K: an isolation whose drain says its sessions cut leaves none open but the forensic access's and the
    VM's own links — their peers from the test's own list (`fake_sessions.OWN_LINKS`), never the code's filter."""
    drain = out.get("drain") if isinstance(out, dict) else None
    if not (isinstance(drain, dict) and drain.get("status") == "drained"):
        return
    left = [s for s in fake_sessions.held(az, vm)
            if (s["peer"], s["form"]) not in fake_sessions.OWN_LINKS
            and not (s["lport"] in FORENSIC_PORTS and any(ipaddress.ip_address(s["peer"]) in n for n in spared))]
    assert not left, f"I3K: isolate_vm said the sessions of {vm} cut, {sorted(s['peer'] for s in left)} still open"
