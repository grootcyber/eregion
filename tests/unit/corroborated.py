"""SEC-A3b (#1391): a detection whose proof from another source stands — for the tests written before the
corroboration, whose subject is another gate, the mode, the check or the card of an action run alone.

Since SEC-A3b, an isolation or a block decided on a line the VM writes, without a verdict `corroborated` for its
very target, is held (glorfindel/corroboration.py). These helpers say so explicitly: the signal carries, beside
it, the verdict the RulePoller would have given it — `corroborated` by a source bound to its VM and to the
address its block would take; for a line that names no address (a disk's write rate, a sudo), `not_required`
(the shape of a `Perf` query) unless a status is asked. Never a key of the signal: what the model reads stays
the same.
"""
from __future__ import annotations

from glorfindel import corroboration


def verdict(signal: dict, status: str = "", source: str = "flow_blobs", **over) -> dict:
    """The verdict for this signal's VM and for the address its block would take."""
    ip = corroboration.line_ip(corroboration._row_of(signal))      # the line's address, as in production
    status = status or ("corroborated" if ip else "not_required")
    v = corroboration.verdict(status, required=status != "not_required",
                              resource_id=str(signal.get("resource_id") or ""), ip=ip,
                              source=source if status != "not_required" else "none",
                              evidence={"connections": 3}, why="proof of a test")
    return {**v, **over}


def proven(signal: dict, **kw) -> dict:
    """The signal, its verdict beside it (as the RulePoller hands it to its queue)."""
    return corroboration.carry(signal, verdict(signal, **kw))


def proven_state(state: dict, **kw) -> dict:
    """A graph state whose signal's proof stands (as `respond` sets it)."""
    return {**state, "corroboration": verdict(state["signal"], **kw)}
