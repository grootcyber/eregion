"""The address an action aims at — read once, the same for the action, its card and the guard that judges it
(out of glorfindel/agent.py, SEC-A3b: the agent at its ceiling, WCH1; the corroboration's guard compares its
verdict with this very address, `glorfindel/corroboration.py`)."""
from __future__ import annotations

# The columns a line names its address by, in this order (the corroboration reads the same, without the context).
IP_COLUMNS = ("SourceIP", "DestIP_s", "DestinationIp", "DestinationIPAddress")


def suspicious_ip(signal: dict) -> str:
    """Best-effort extraction of the suspicious IP for block_suspicious_ip.

    Checks an explicit context override, then both the detected row (detected_data)
    and the raw source row (first_result_row) for the common source/destination IP
    fields. Shared by execute_action (to act) and escalate_to_human (to carry the IP
    in the escalation payload so the console can approve & execute in one click), and by
    the corroboration's guard (SEC-A3b: the address its verdict must prove).
    """
    raw = signal.get("raw_signal", {})
    explicit = signal.get("context", {}).get("suspicious_ip")
    if explicit:
        return explicit
    for row in (raw.get("detected_data") or {}, raw.get("first_result_row") or {}):
        for key in IP_COLUMNS:
            value = row.get(key)
            if value:
                return value
    return ""
