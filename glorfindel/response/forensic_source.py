"""ISO10a (R-A10, #1691), ISO10b (#1829): a source of the signal that is a declared forensic source,
withdrawn from its isolation and said.

The isolation lets the declared forensic sources in (`isolation.forensic_sources` on
`isolation.forensic_ports`: the quarantine's allow before its deny), and its session drain spares their
sessions to those ports. When the incident comes from one of them (the maintainer's decision of 07/12,
Q14 B): the address is withdrawn from the forensic access of THIS isolation only, through the provider's
`isolate_withholding` (`isolate`) — the other forensic sources stay open, the release gives it back —, and
the drain no longer spares its sessions. Said in the isolation's outcome (`forensic_signal_sources`,
`forensic_note`), the watch's journal and the card: where it was withdrawn, how to give it back before the
release, where it was not (there the isolation does not hold against it), and what the drain cut and does
not see (R-A11). Only an exact address the configuration surely names is withdrawn: a forensic source
that cannot be read, or a comparison that fails, counts as « perhaps », said, nothing withdrawn on a guess
— never an isolation said failed. A provider without the hook isolates as before, the note says the
isolation does not hold against the address.
"""
from __future__ import annotations

import ipaddress

from glorfindel.action_target import IP_COLUMNS
from glorfindel.providers.interface import provided
from glorfindel.response.policy import DRAIN_CUT, drain_case

NOT_HELD = "the signal's address {ip} is a declared forensic source: the isolation does not hold against it"
PERHAPS = ("the forensic sources could not be read ({why}): the signal's address {ips} may be one, and the "
           "isolation may not hold against it")
# The comparison itself failed (c1, review r1): the isolation's outcome kept, its addresses unknown — perhaps.
UNCOMPARED = ("the signal's addresses could not be compared to the forensic sources ({why}): one may be, and "
              "the isolation may not hold against it")
# ISO10c (#1698): the card that proposes the isolation to a human says it before the click — the same comparison,
# said of an isolation not done yet.
CARD_NOT_HELD = ("the signal's source {ip} is a declared forensic source: isolating withdraws it from the forensic "
                 "access of this isolation only, and its drain does not spare its sessions — host TCP only: "
                 "containers, kernel tunnels and UDP not seen; the release gives it back. A provider that cannot "
                 "withdraw it says so: there the isolation does not hold against it")
# ISO10b (#1829): the isolation done, what was withdrawn where, how to give it back, what the drain did.
WITHDRAWN = ("withdrawn from the forensic access of this isolation only, the other forensic sources still let in "
             "({rules}); the release gives it back — or delete that rule to give it back while the VM stays isolated, until a re-isolation writes it again")
BY_RULES = "isolated by deny rules on {nics}: no forensic access to withdraw there"
NOT_WITHDRAWN = "not withdrawn on {nics}: there the isolation does not hold against it"
DRAIN_SAID = "its sessions not spared by the drain: {said}"
WITHHELD = "forensic_withheld"
CARD_PERHAPS = ("the forensic sources could not be read ({why}): the signal's source {ips} may be one, and "
                "isolating may not hold against it")
CARD_UNCOMPARED = ("the signal's addresses could not be compared to the forensic sources ({why}): one may be, and "
                   "isolating may not hold against it")
SOURCES, NOTE, UNREAD = "forensic_signal_sources", "forensic_note", "forensic_sources_unread"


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
        addr = _address(value)
        if addr and addr not in out:
            out.append(addr)
    return out


def _address(value) -> str:
    """The address a column names, canonical: its port taken off (`198.51.100.7:22`, `[2001:db8::1]:22`), an
    IPv4 mapped in IPv6 (`::ffff:198.51.100.7`) said in its IPv4 form; "" when it names none."""
    text = str(value or "").strip()
    if text.startswith("[") and "]" in text:                     # [v6] or [v6]:port
        host, _, port = text[1:].partition("]")
        text = host if not port or (port[:1] == ":" and port[1:].isdigit()) else ""
    elif text.count(":") == 1:                                   # v4:port (a v6 has two colons at least)
        host, _, port = text.partition(":")
        text = host if port.isdigit() else ""
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return ""
    mapped = getattr(addr, "ipv4_mapped", None)
    return str(mapped or addr)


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
        return list(addresses), _why(exc)
    if not ports:
        return [], ""
    nets = [ipaddress.ip_network(s, strict=False) for s in sources]
    return [a for a in addresses if any(ipaddress.ip_address(a) in n for n in nets)], ""


def _why(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {str(exc).strip()[:160]}"


def _compared(signal: dict, not_held: str, perhaps: str, uncompared: str) -> dict:
    """The fields that say the signal's forensic sources (`forensic_signal_sources`, `forensic_note`, and
    `forensic_sources_unread` when the sources could not be read or compared), in the words given; {} when none
    is. Never raises: a comparison that fails says « perhaps »."""
    try:
        found, why = forensic_among(signal_addresses(signal))
        if not found:
            return {}
        note = (perhaps.format(why=why, ips=", ".join(found)) if why
                else "; ".join(not_held.format(ip=ip) for ip in found))
    except Exception as exc:                     # noqa: BLE001 — the isolation done stays done: perhaps
        found, why = [], _why(exc)
        note = uncompared.format(why=why)
    return {SOURCES: found, NOTE: note, **({UNREAD: why} if why else {})}


def withheld_of(signal: dict) -> list[str]:
    """ISO10b: the signal's addresses the configuration surely names as forensic sources — withdrawn from its
    isolation. Unread, or uncompared: none, never a guess (the note then says « perhaps »)."""
    try:
        found, why = forensic_among(signal_addresses(signal))
    except Exception:                            # noqa: BLE001 — uncompared: nothing withdrawn, said by `said`
        return []
    return [] if why else list(found)


def withheld_of_card(card) -> list[str]:
    """ISO10b: the same, read on the card a human approves (ISO10c's fields): none when it said « perhaps »."""
    if not isinstance(card, dict) or card.get(UNREAD):
        return []
    return [a for a in (str(v) for v in card.get(SOURCES) or []) if _address(a) == a]


def isolate(connector, resource_id: str, withheld) -> dict:
    """ISO10b: `isolate_vm`, the given addresses withdrawn from this isolation's forensic access through the
    provider's `isolate_withholding` when it has one; a plain `isolate_vm` otherwise (or with none to withhold)."""
    hook = provided(connector, "isolate_withholding") if withheld else None
    outcome = hook(resource_id, list(withheld)) if hook is not None else connector.isolate_vm(resource_id)
    if not withheld or not isinstance(outcome, dict) or outcome.get("status") != "isolated":
        return outcome
    # Said on the outcome itself, for an approval's receipt (the file, the replay) as for the cycle's card.
    return {**outcome, SOURCES: list(withheld), NOTE: _noted(list(withheld), outcome)}


def _noted(ips: list[str], outcome: dict) -> str:
    """The note of the isolation done for each forensic source of the signal: what was withdrawn, where, how to
    give it back, what the drain did — or, withheld nowhere (a provider without the hook), that the isolation
    does not hold against it."""
    return "; ".join(NOT_HELD.format(ip=ip) if not (w := _withdrawal(ip, outcome))
                     else f"the signal's address {ip} is a declared forensic source: {w}" for ip in ips)


def _withdrawal(ip: str, outcome: dict) -> str:
    """What the isolation did with the forensic source `ip` it withheld (ISO10b); "" when it withheld none."""
    w = outcome.get(WITHHELD)
    if not isinstance(w, dict) or ip not in (w.get("addresses") or []):
        return ""
    rules = [r for r in w.get("rules") or [] if isinstance(r, dict) and ip in (r.get("addresses") or [])]
    parts = [WITHDRAWN.format(rules=", ".join(f"rule {r.get('rule')} on {r.get('nsg_rg')}/{r.get('nsg_name')}"
                                             for r in rules))] if rules else []
    if w.get("by_rules"):
        parts.append(BY_RULES.format(nics=", ".join(str(n) for n in w["by_rules"])))
    if w.get("not_withdrawn"):
        parts.append(NOT_WITHDRAWN.format(nics="; ".join(str(n) for n in w["not_withdrawn"])))
    if not parts:
        parts.append(NOT_WITHDRAWN.format(nics="every NIC"))
    return "; ".join(parts + [DRAIN_SAID.format(said=_drain(outcome.get("drain")))])


def _drain(drain) -> str:
    """What the drain cut and what it does not see (R-A11), said of the drain as it ended."""
    status = drain.get("status") if isinstance(drain, dict) else None
    if status == "drained":
        return DRAIN_CUT
    if drain_case(drain) == "pending":
        return f"the cut still runs on Azure ({DRAIN_CUT}, once done)"
    if not status or status == "dry_run":
        return "no cut ran"
    return f"the cut did not end ({status}): its sessions may stay open (containers, kernel tunnels and UDP not seen)"


def said(signal: dict, outcome, say=None):
    """The isolation's outcome with the signal's forensic sources said (`forensic_signal_sources`,
    `forensic_note`, and `forensic_sources_unread` when the sources could not be read or compared), the note
    given to `say` (the journal); the outcome as it is when none is, or when nothing was isolated (a dry run).
    Never raises: the isolation is done, a comparison that fails says « perhaps », never `action_failed`."""
    if not isinstance(outcome, dict) or outcome.get("status") != "isolated":
        return outcome
    fields = _compared(signal, NOT_HELD, PERHAPS, UNCOMPARED)
    if not fields:
        return outcome
    if not fields.get(UNREAD):                   # ISO10b: what was withdrawn, said in its place
        fields[NOTE] = _noted(fields[SOURCES], outcome)
    if say is not None:
        try:
            say(f"isolate_vm: {fields[NOTE]}")
        except Exception:                        # noqa: BLE001 — the journal never stops the cycle
            pass
    return {**outcome, **fields}


def card_field(signal: dict) -> dict:
    """ISO10c (#1698): what the card that proposes `isolate_vm` to a human says of the signal's forensic sources,
    before the click — the same comparison as `said`, the same fields, said of an isolation to come; {} when
    none is (the card then as it was). Read from the configuration alone, never from Azure. Never raises."""
    return _compared(signal, CARD_NOT_HELD, CARD_PERHAPS, CARD_UNCOMPARED)


def card_merged(card: dict, fields: dict) -> dict:
    """The fields of a pending card folded with a new proposal's (`escalations.record`): what it said is kept —
    a source, a note, a « perhaps » never wiped by a re-fire that names another address or none."""
    sources = [str(a) for a in (card.get(SOURCES) or [])]
    sources += [a for a in fields.get(SOURCES) or [] if a not in sources]
    kept, new = str(card.get(NOTE) or ""), str(fields.get(NOTE) or "")
    # Bounded: a card that re-fires all day never grows without end — what it said first stays.
    note = kept if new in kept or len(kept) + len(new) > _NOTE_MAX else f"{kept}; {new}" if kept else new
    unread = fields.get(UNREAD) or card.get(UNREAD)
    return {SOURCES: sources[:_SOURCES_MAX], NOTE: note, **({UNREAD: unread} if unread else {})}


_NOTE_MAX, _SOURCES_MAX = 1500, 32
