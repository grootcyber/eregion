"""What the watch does and says of the client's network (SEC2b, #1089): the read at the discovery's
cadence, its cards, and its lines at the start.

- **The read** (`refresh`, from glorfindel/discovery.py every `client_network.READ_INTERVAL_S`): the
  provider's listings written as the list known (glorfindel/client_network.py), or the failure noted
  over the list kept.
- **A list that can't be trusted** (decision 4): one card on the console and on Discord
  (`client_network.CARD_TYPE`, filed on `client-network`), folded while it lasts, closed once the list
  is whole and fresh again; said in the watch's log at each read.
- **A named network's object that changes** (decision 9): what it designates now and before, on a card
  of its own (`client_network.CHANGE_TYPE`, filed on `client-network/<name>`) — a new change replaces
  the card of the one before —, and in the log. A first resolution is no change: said in the log.
- **At the start** (`start_lines`): each name, what it holds, where it serves; the names that serve
  nowhere; the overlaps between the layers (decision 8: said, never refused); the list's state, and what it
  counts — its VNets, its public addresses or ranges, its sites (ISO15b, `sites`).
"""
from __future__ import annotations

import ipaddress
import logging
from datetime import datetime, timezone

from glorfindel import client_network as cn
from glorfindel import lateral
from glorfindel.response.policy import CLIENT, EXPECTED, EXPOSED

logger = logging.getLogger("glorfindel.client_network")

_WHILE = ("Until the inventory is reliable, blocks outside the Internet remain refused for shipped private "
          "ranges, never_block and addresses listed by an earlier read. An address that is neither private nor "
          "known to belong to the client can still be blocked, including an unlisted VNet address outside "
          "the private ranges.")


def refresh(reader, cfg, now: datetime | None = None) -> cn.Snapshot:
    """One read of the client's network: written, its changes and its state said."""
    from glorfindel.response.policy import _first_line
    now = now or datetime.now(timezone.utc)
    before = cn.load(now)
    try:
        read = reader()
    except Exception as exc:
        why = f"{type(exc).__name__}: {_first_line(exc)}"
        snap = _written(lambda: cn.note_failure(why, now), why)
    else:
        snap = _written(lambda: cn.save(read, now, cfg.networks), "")
    if snap.state != "failed":
        _say_changes(before.named, snap.named, cfg)
    _say_state(snap, cfg)
    return snap


def _written(write, why: str) -> cn.Snapshot:
    """The store written — or, when it can't be (a directory docker made as root, a disk full), a
    list failed in memory: a list that can't be written is always a card, never a line of the log alone
    (the review of SEC2b). The store on disk stays as it was; the guard reads it as it is."""
    from glorfindel.response.policy import _first_line
    try:
        snap = write()
    except Exception as exc:
        said = (f"liste non écrite ({cn._STORE} : {type(exc).__name__}: {_first_line(exc)})"
                + (f" ; lecture en échec : {why}" if why else ""))
        cn.unwritten(said)          # SEC2c, reprise 1: the guard of this process reads it back
        return cn.Snapshot(state="failed", error=said)
    cn.unwritten("")
    return snap


def degraded(cfg, snap: cn.Snapshot) -> str:
    """Why the list can't be trusted — its own state, or a named network unresolved — "" when it can."""
    from glorfindel.response.policy import address_layers
    return " ; ".join(address_layers(cfg, snap)[1])


# SEC2c, reprise 6: what the log said of a whole read with no VNet — said once per change, never at each
# read (every 10 min).
_SAID: dict[str, str] = {}


def sites(snap: cn.Snapshot) -> int:
    """ISO15b (#1715): the client's sites the read listed — its local network gateways, its VPN sites, its
    ExpressRoute circuits —, as the inventory line says them."""
    return len(snap.local_gateways) + len(snap.vpn_sites) + len(snap.expressroute)


def _say_state(snap: cn.Snapshot, cfg) -> None:
    from glorfindel import escalations
    why = degraded(cfg, snap)
    if not why:
        logger.info("Client network inventory read: %d VNets, %d public addresses or ranges, %d client sites",
                    len(snap.vnets), len(snap.public_ips) + len(snap.prefixes), sites(snap))
        empty = _empty_read(snap)
        if empty and _SAID.get("empty") != empty:
            logger.warning("Client network: %s", empty)
        _SAID["empty"] = empty
        if any(e.get("resource_id") == cn.CARD_RESOURCE and e.get("escalation_type") == cn.CARD_TYPE
               for e in escalations.pending()):
            escalations.resolve_by_resource(cn.CARD_RESOURCE, "none")
        return
    logger.warning("Client network inventory is unreliable: %s", why)
    escalations.record(signal_id="client-network-unreadable", resource_id=cn.CARD_RESOURCE, action="none",
                       escalation_type=cn.CARD_TYPE, severity="high", source="real",
                       reason=f"Client network inventory is unreliable: {why}. {_WHILE}",
                       suggested_steps=["Check the watch's read permissions (Reader on the subscription)",
                                        "Correct the name of any named network that could not be found",
                                        "The card closes automatically after the next complete read"])


def _say_changes(before: dict, after: dict, cfg) -> None:
    """Each named network whose object designates other ranges than at the read before."""
    from glorfindel import escalations
    for name, now_ranges in sorted(after.items()):
        if name not in before:
            logger.info("Named network “%s”: %s", name, ", ".join(now_ranges or []) or "not found")
            continue
        if before.get(name) == now_ranges:
            continue
        net = cfg.networks.get(name)
        where = ", ".join(cfg.network_uses.get(name) or []) or "no keys (client network only)"
        said = (f"Named network “{name}” ({net.written() if net else '?'}) now resolves to "
                f"{', '.join(now_ranges or []) or 'nothing (not found)'} — previously: "
                f"{', '.join(before.get(name) or []) or 'nothing (not found)'}. Used by: {where}.")
        logger.warning("%s", said)
        rid = f"{cn.CARD_RESOURCE}/{name}"
        replaced = {e["id"]: "replaced: the named network resolved to different ranges again"
                    for e in escalations.pending()
                    if e.get("resource_id") == rid and e.get("escalation_type") == cn.CHANGE_TYPE}
        escalations.record(signal_id=f"network-changed-{name}", resource_id=rid, action="none",
                           escalation_type=cn.CHANGE_TYPE, severity="medium", source="real", reason=said,
                           replaces=replaced or None)


def _overlaps(entries) -> list[str]:
    """Each pair of ranges of two different layers, or of two named networks, that overlap."""
    out: list[str] = []
    nets = []
    for cidr, layer, source in entries:
        try:
            nets.append((ipaddress.ip_network(cidr, strict=False), layer, source))
        except ValueError:
            continue
    def name(source: str) -> str:
        for marker in ("réseau nommé", "named network"):
            if marker in source:
                return source.rsplit(marker, 1)[-1].strip().strip("«»“”").strip()
        return ""
    for i, (a, la, sa) in enumerate(nets):
        for b, lb, sb in nets[i + 1:]:
            if name(sa) and name(sa) == name(sb):
                continue            # one name in two layers (never_block, and the client's network)
            if {la, lb} in ({EXPOSED, CLIENT}, {EXPECTED, CLIENT}) and not (name(sa) and name(sb)):
                continue            # SEC2c, SEC2d: a zone, an origin inside the client's network — said on its own
            named = bool(name(sa) and name(sb))
            if (la != lb or named) and a.version == b.version and a.overlaps(b):
                winner = sa if la != lb else "the more restrictive layer"
                out.append(f"{a} ({sa}) overlaps {b} ({sb}) — {winner} takes precedence")
    return out


def _empty_read(snap: cn.Snapshot) -> str:
    """A whole read that lists no VNet while the registry knows Azure VMs: perhaps the Reader role does
    not see their groups — Azure leaves them out of a listing without a word. Said, never refused."""
    if snap.state not in ("fresh", "stale") or snap.vnets:
        return ""
    try:
        from glorfindel.discovery import AssetRegistry
        vms = [a for a in AssetRegistry().all() if "/providers/microsoft.compute/" in a.resource_id.lower()]
    except Exception:
        return ""
    return (f"The client network inventory is complete but lists no VNets, and the registry has "
            f"{len(vms)} Azure VMs. Can the watch’s Reader role see their resource groups?"
            if vms else "")


_DECISION_6 = ("The shipped `ssh-brute-force` rule still filters private ranges in phase 1. Automatic blocking "
               "in these ranges requires phase 2 (SEC2d, with `GLORFINDEL_LATERAL` enabled in 0.7). Until then "
               "the zone applies to manual actions (approval and CLI) and client rules.")


def _exposed_lines(cfg, snap: cn.Snapshot) -> list[tuple[str, str]]:
    """SEC2c: each range of the exposed zone said loud (`strong`) — what it allows, its deadline, what it
    holds that is no single host —, the note of decision 6 for a range in the private ranges, a named
    object's range left out (too wide, the platform's), and the zone off while the list can't be trusted."""
    from glorfindel.config_zones import usable
    from glorfindel.exposed_zone import EXPIRY_S, contents
    from glorfindel.response.policy import _PLATFORM_SHIPPED, NEVER_BLOCK_SHIPPED, address_layers
    entries, degraded_list = address_layers(cfg, snap)
    zones = [(c, s) for c, layer, s in entries if layer == EXPOSED]
    private = [ipaddress.ip_network(p) for p in NEVER_BLOCK_SHIPPED if p not in _PLATFORM_SHIPPED]   # the private ranges
    out: list[tuple[str, str]] = []
    for cidr, source in zones:
        net = ipaddress.ip_network(cidr, strict=False)
        out.append(("strong", f"Exposed zone {cidr} ({source}) — `network_zones.exposed` allows automatic "
                              "blocking of a single host if the attacked VM's mode permits it (`human_only`: "
                              f"a card). Blocks are lifted after {EXPIRY_S / 3600:.0f} h or as soon as the "
                              "address moves to another VM. NAT gateways, load balancer frontends, appliances, "
                              "shared public IPs, the devices and ExpressRoute prefixes of the client's sites the "
                              "watch reads, and "
                              "addresses held by no known NIC remain protected."))
        if held := contents(cidr, snap):
            out.append(("note", f"Exposed zone {cidr}: shared or unverifiable addresses stay protected — {'; '.join(held)}"))
        if not lateral.on() and any(p.version == net.version and net.overlaps(p) for p in private):
            out.append(("note", f"Exposed zone {cidr} in a private range: {_DECISION_6}"))
    for name in cfg.exposed_names:
        net = cfg.networks.get(name)
        for cidr in (snap.resolve(net)[0] if net is not None and net.is_object else []):
            if why := usable(cidr):
                out.append(("note", f"Exposed zone, named network “{name}”: {cidr} excluded — {why}. It remains part of "
                                    "the client network and stays protected from blocks"))
    if (zones or cfg.exposed_names) and degraded_list:
        out.append(("loud", "Exposed zone inactive while the client network inventory is unreliable: "
                            "its addresses remain protected like the rest of the client network"))
    return out


def start_lines(cfg, snap: cn.Snapshot | None = None) -> list[tuple[str, str]]:
    """(level, text) the watch prints at its start: `info`, `note` (said, never refused) or `loud`."""
    from glorfindel.response.policy import address_layers
    snap = cn.load() if snap is None else snap
    lines: list[tuple[str, str]] = []
    for name, net in cfg.networks.items():
        held = (", ".join(snap.resolve(net)[0]) or snap.resolve(net)[1]) if net.is_object else ""
        where = ", ".join(cfg.network_uses.get(name) or []) or "no keys"
        lines.append(("info", f"Named network “{name}”: {net.written()}" + (f" → {held}" if held else "")
                      + f" — used by: {where}"))
    lines += [("note", n) for n in cfg.notes]
    lines += _exposed_lines(cfg, snap)
    lines += lateral.start_lines(cfg, snap)         # SEC2d: the switch, the expected origins
    entries, _ = address_layers(cfg, snap)
    lines += [("note", f"Overlap: {o}") for o in _overlaps(entries)
              if "never_block" in o
              or not any(marker in o for marker in ("plage privée livrée", "shipped private range"))]
    why = degraded(cfg, snap)
    if empty := _empty_read(snap):
        lines.append(("note", empty))
    if why:
        lines.append(("loud", f"Client network inventory is unreliable: {why}. {_WHILE}"))
    else:
        lines.append(("info", f"Client network inventory read at {snap.read_at[:16]} — {len(snap.vnets)} VNets, "
                              f"{len(snap.public_ips) + len(snap.prefixes)} public addresses or ranges, "
                              f"{sites(snap)} client sites. "
                              "The client network is protected from blocks"))
    return lines
