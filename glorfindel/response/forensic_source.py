"""ISO10a (R-A10, #1691): a source of the signal that is a declared forensic source, said when its VM is
isolated.

The isolation lets the declared forensic sources in (`isolation.forensic_sources` on
`isolation.forensic_ports`: the quarantine's allow before its deny), and its session drain spares their
sessions to those ports. When the incident comes from one of them, the isolation does not hold against
it: said in the isolation's outcome (`forensic_signal_sources`, `forensic_note`), the watch's journal and
the card — nothing else changes, no rule nor session (what the isolation does with such a source is the
maintainer's question Q14, docs/design/registre-isolation.md, R-A10). A forensic source that cannot be read
counts as « perhaps », the prudent side. The comparison is made here, beside the call of `isolate_vm`,
from the configuration the providers read (Azure and AWS): the provider interface is unchanged.
"""
from __future__ import annotations

import ipaddress

from glorfindel.action_target import IP_COLUMNS

NOT_HELD = "the signal's source {ip} is a declared forensic source: the isolation does not hold against it"
PERHAPS = ("the forensic sources could not be read ({why}): the signal's source {ips} may be one, and the "
           "isolation may not hold against it")


def signal_addresses(signal: dict) -> list[str]:
    """Every address the signal names — its explicit suspicious address, then the address columns of its
    rows (`action_target.IP_COLUMNS`) —, each once, valid addresses only."""
    signal = signal if isinstance(signal, dict) else {}
    ctx = signal.get("context") if isinstance(signal.get("context"), dict) else {}
    raw = signal.get("raw_signal") if isinstance(signal.get("raw_signal"), dict) else {}
    found = [ctx.get("suspicious_ip")]
    for row in (raw.get("detected_data"), raw.get("first_result_row")):
        if isinstance(row, dict):
            found += [row.get(k) for k in IP_COLUMNS]
    out: list[str] = []
    for value in found:
        try:
            addr = str(ipaddress.ip_address(str(value or "").strip()))
        except ValueError:
            continue
        if addr not in out:
            out.append(addr)
    return out


def forensic_among(addresses: list[str]) -> tuple[list[str], str]:
    """(the addresses within a declared forensic source, "") — an address in a declared prefix counts; no
    forensic port, nothing is let in. The configuration unreadable: (every address, why) — perhaps."""
    if not addresses:
        return [], ""
    try:
        from glorfindel.config import load_glorfindel_config, validate_forensic_sources
        iso = load_glorfindel_config().isolation
        sources = validate_forensic_sources(iso.forensic_sources)[0]
        ports = list(iso.forensic_ports)
    except Exception as exc:                     # noqa: BLE001 — unread: perhaps, never « none »
        return list(addresses), f"{type(exc).__name__}: {str(exc).strip()[:160]}"
    if not ports:
        return [], ""
    nets = [ipaddress.ip_network(s, strict=False) for s in sources]
    return [a for a in addresses if any(ipaddress.ip_address(a) in n for n in nets)], ""


def said(signal: dict, outcome, say=None):
    """The isolation's outcome with the signal's forensic sources said (`forensic_signal_sources`,
    `forensic_note`, and `forensic_sources_unread` when the sources could not be read), the note given to
    `say` (the journal); the outcome as it is when none is, or when nothing was isolated (a dry run)."""
    if not isinstance(outcome, dict) or outcome.get("status") != "isolated":
        return outcome
    found, why = forensic_among(signal_addresses(signal))
    if not found:
        return outcome
    note = (PERHAPS.format(why=why, ips=", ".join(found)) if why
            else "; ".join(NOT_HELD.format(ip=ip) for ip in found))
    if say is not None:
        try:
            say(f"isolate_vm: {note}")
        except Exception:                        # noqa: BLE001 — the journal never stops the cycle
            pass
    return {**outcome, "forensic_signal_sources": found, "forensic_note": note,
            **({"forensic_sources_unread": why} if why else {})}
