"""The client's network, read for the guard of the blocks (SEC2b, #1089): read-only, on the watch's
subscription, what the identity's Reader role sees — paged listings, nothing written.

- `virtualNetworks.listAll`: each VNet's address space and its subnets' prefixes;
- `publicIPAddresses.listAll`: every public IP allocated, and what holds it (a NIC, a NAT gateway, a
  load balancer's frontend, a gateway, none);
- `publicIPPrefixes.listAll`: every public prefix (a NAT gateway's, for one);
- `loadBalancers.listAll`: the frontends' private addresses (their public ones are above);
- `networkInterfaces.listAll` (SEC2c, #1107): each NIC's VM, its private addresses, and whether it
  forwards packets (`enable_ip_forwarding`: an appliance, as `private_ip_owners` reads it, SEC-A4) — what
  tells one host of the exposed zone from an appliance, and who holds an address (glorfindel/exposed_zone.py).

The client's sites (ISO15, #1709, R-B16): what the subscription declares of the networks beyond Azure.
- `localNetworkGateways.list`, by resource group (the network SDK lists them by group only): each gateway's
  VPN device address (`gateway_ip_address`), its address space (`local_network_address_space`), its BGP
  peer's address unless a shipped private range holds it (`bgp_settings`). The groups read (ISO15c, #1831):
  those the subscription's resource listing filtered on the type `Microsoft.Network/localNetworkGateways`
  names (azure-mgmt-resource, `resources.list`, Reader: one request a read, paged) — a gateway alone in its
  group is seen —, and those of every resource the listings above hold. A group refused is said; the
  listing by type refused or failing (a 403, a 429) is said too, and so are the groups a listing above not
  read leaves unknown: a hole said, never a gateway's address blockable without a word (docs/azure.md);
- `vpnSites.list` (a Virtual WAN's sites): each site's address, its address space, its BGP peer's
  address and each link's address (and its BGP peer's), under the same rule;
- `expressRouteCircuits.listAll`: the public prefixes a Microsoft peering advertises (IPv4 and IPv6).
  The routes a private peering learns by BGP are not read: Reader does not list them (docs/azure.md).
A site declared by its FQDN alone has no address read: no name is resolved.

A listing refused or failing never fails the others: it is said (`unread`, its code and its reason,
as the audit says a public IP it can't read, IPS2a) and the list is partial — a list that can't be
trusted (glorfindel/client_network.py). What a Reader role scoped below the subscription does not see,
Azure leaves out of a listing without a word: the read lists what the watch can see, never more.
"""
from __future__ import annotations

import ipaddress

from glorfindel.providers.azure.public_ips import _read_failure

GATEWAY_TYPE = "Microsoft.Network/localNetworkGateways"


def _pip_kind(pip) -> str:
    """What holds a public IP: a NIC's, a NAT gateway's, a load balancer's frontend, a gateway's."""
    if getattr(getattr(pip, "nat_gateway", None), "id", None):
        return "nat_gateway"
    holder = str(getattr(getattr(pip, "ip_configuration", None), "id", None) or "").lower()
    if not holder:
        return "unattached"
    for marker, kind in (("/networkinterfaces/", "nic"), ("/loadbalancers/", "load_balancer"),
                         ("gateways/", "gateway"), ("/bastionhosts/", "gateway"), ("/azurefirewalls/", "gateway")):
        if marker in holder:
            return kind
    return "other"


def _pip_holder(pip) -> str:
    """The resource that holds a public IP (its NIC, its gateway, its load balancer), "" when none."""
    nat = getattr(getattr(pip, "nat_gateway", None), "id", None)
    held = str(getattr(getattr(pip, "ip_configuration", None), "id", None) or "")
    for part in ("/ipConfigurations/", "/frontendIPConfigurations/", "/ipconfigurations/",
                 "/frontendipconfigurations/"):
        held = held.split(part, 1)[0]
    return str(nat or held)


def _space_prefixes(obj) -> list[str]:
    """An address space's or a subnet's prefixes, each once, in their order."""
    space = getattr(obj, "address_space", None)
    out = list(getattr(space, "address_prefixes", None) or []) if space is not None else []
    out += [getattr(obj, "address_prefix", None)] + list(getattr(obj, "address_prefixes", None) or [])
    return list(dict.fromkeys(p for p in out if p))


def _read_vnets(network, _seen=None, _resources=None) -> list[dict]:
    return [{"id": v.id, "name": v.name, "prefixes": _space_prefixes(v),
             "subnets": [{"name": s.name, "prefixes": _space_prefixes(s)} for s in getattr(v, "subnets", None) or []]}
            for v in network.virtual_networks.list_all()]


def _read_public_ips(network, _seen=None, _resources=None) -> list[dict]:
    return [{"id": p.id, "address": p.ip_address, "kind": _pip_kind(p), "attached_to": _pip_holder(p)}
            for p in network.public_ip_addresses.list_all() if getattr(p, "ip_address", None)]


def _read_public_prefixes(network, _seen=None, _resources=None) -> list[dict]:
    return [{"id": p.id, "prefix": p.ip_prefix, "kind": "nat_gateway" if getattr(
                getattr(p, "nat_gateway", None), "id", None) else "other",
             "attached_to": str(getattr(getattr(p, "nat_gateway", None), "id", None) or "")}
            for p in network.public_ip_prefixes.list_all() if getattr(p, "ip_prefix", None)]


def _read_frontends(network, _seen=None, _resources=None) -> list[dict]:
    return [{"id": f.id, "address": f.private_ip_address, "lb": lb.id}
            for lb in network.load_balancers.list_all()
            for f in getattr(lb, "frontend_ip_configurations", None) or []
            if getattr(f, "private_ip_address", None)]


def _read_nics(network, _seen=None, _resources=None) -> list[dict]:
    return [{"id": n.id, "vm": str(getattr(getattr(n, "virtual_machine", None), "id", None) or ""),
             "forwarding": getattr(n, "enable_ip_forwarding", None) is True,
             "private_ips": [a for c in getattr(n, "ip_configurations", None) or []
                             if (a := getattr(c, "private_ip_address", None))]}
            for n in network.network_interfaces.list_all()]


def _public(address) -> str:
    """`address` when no shipped range holds it already (the private ranges, the platform's), "" otherwise:
    a BGP peer's is often private, held as the client's network without it — nothing doubled."""
    from glorfindel.response.policy import NEVER_BLOCK_SHIPPED
    try:
        addr = ipaddress.ip_address(str(address).strip())
    except ValueError:
        return ""
    held = any(addr in ipaddress.ip_network(c) for c in NEVER_BLOCK_SHIPPED)
    return "" if held else str(addr)


def _bgp_peer(settings) -> str:
    return _public(getattr(settings, "bgp_peering_address", None) or "")


def _site(obj, addresses, prefixes) -> dict:
    """A site of the client as the store keeps it: its id, its name, its addresses and its prefixes, each
    once, in their order — an attribute absent reads empty."""
    return {"id": getattr(obj, "id", None) or "", "name": getattr(obj, "name", None) or "",
            "addresses": list(dict.fromkeys(a for a in addresses if a)),
            "prefixes": list(dict.fromkeys(p for p in prefixes or [] if p))}


class _Partial(Exception):
    """A listing read in part: what it read (`items`), and each part it did not (`missed`: (where, why))."""

    def __init__(self, items: list, missed: list):
        super().__init__(f"{len(missed)} part(s) not read")
        self.items, self.missed = items, missed


def _groups_of(ids) -> list[str]:
    """The resource groups of ARM ids, each once (ARM ignores their case), in order."""
    found: dict[str, str] = {}
    for rid in ids:
        parts = str(rid or "").split("/")
        low = [p.lower() for p in parts]
        if "resourcegroups" in low and (i := low.index("resourcegroups") + 1) < len(parts) and parts[i]:
            found.setdefault(parts[i].lower(), parts[i])
    return sorted(found.values(), key=str.lower)


def _groups(seen: dict) -> list[str]:
    """The resource groups of every resource the listings before read, each once."""
    return _groups_of(str(x.get(f) or "") for k in ("vnets", "public_ips", "prefixes", "frontends", "nics")
                      for x in seen.get(k) or [] for f in ("id", "attached_to", "lb", "vm"))


def _gateway_groups(resources) -> list[str]:
    """ISO15c (#1831): the groups that hold a local network gateway, over the whole subscription — its
    resource listing filtered on their type (Reader, `Microsoft.Resources/subscriptions/resources/read`),
    every page. No resource client (azure-mgmt-resource absent): raised, said as a listing not read."""
    if resources is None:
        raise RuntimeError("no resource client (azure-mgmt-resource)")
    return _groups_of(r.id for r in resources.resources.list(filter=f"resourceType eq '{GATEWAY_TYPE}'"))


def _read_local_gateways(network, seen: dict, resources=None) -> list[dict]:
    """By group: the groups the listing by type names, and those the listings before hold. The listing by
    type not read (a gateway alone in its group unseen), a group refused, or — the listing by type not
    read — the groups a listing before left unknown: the listing partial, each part said."""
    items: list[dict] = []
    missed: list = []
    try:
        typed = _gateway_groups(resources)
    except Exception as exc:
        typed = []
        missed.append(("the subscription's listing by type", exc))
        missed += [("groups unknown", f"{u.get('what')} not read") for u in seen.get("unread") or []]
    for group in _groups_of(f"/resourceGroups/{g}" for g in typed + _groups(seen)):
        try:
            items += [_site(g, [getattr(g, "gateway_ip_address", None), _bgp_peer(getattr(g, "bgp_settings", None))],
                            getattr(getattr(g, "local_network_address_space", None), "address_prefixes", None))
                      for g in network.local_network_gateways.list(group)]
        except Exception as exc:
            missed.append((f"group {group}", exc))
    if missed:
        raise _Partial(items, missed)
    return items


def _read_vpn_sites(network, _seen=None, _resources=None) -> list[dict]:
    out = []
    for s in network.vpn_sites.list():
        links = getattr(s, "vpn_site_links", None) or []
        addresses = [getattr(s, "ip_address", None), _bgp_peer(getattr(s, "bgp_properties", None))]
        addresses += [a for k in links for a in (getattr(k, "ip_address", None),
                                                 _bgp_peer(getattr(k, "bgp_properties", None)))]
        out.append(_site(s, addresses, getattr(getattr(s, "address_space", None), "address_prefixes", None)))
    return out


def _read_expressroute(network, _seen=None, _resources=None) -> list[dict]:
    out = []
    for c in network.express_route_circuits.list_all():
        configs = [cfg for p in getattr(c, "peerings", None) or [] for cfg in (
            getattr(p, "microsoft_peering_config", None),
            getattr(getattr(p, "ipv6_peering_config", None), "microsoft_peering_config", None)) if cfg is not None]
        out.append(_site(c, [], [x for cfg in configs for x in getattr(cfg, "advertised_public_prefixes", None) or []]))
    return out


CLIENT_NETWORK_READS = (("vnets", "VNet", _read_vnets), ("public_ips", "IP publiques", _read_public_ips),
                        ("prefixes", "préfixes d'IP publiques", _read_public_prefixes),
                        ("frontends", "frontaux d'équilibreur", _read_frontends),
                        ("nics", "cartes réseau", _read_nics),
                        # ISO15: the client's sites — the local gateways after the listings whose groups they read.
                        ("local_gateways", "local network gateways", _read_local_gateways),
                        ("vpn_sites", "VPN sites", _read_vpn_sites),
                        ("expressroute", "ExpressRoute circuits", _read_expressroute))


def _unread(key: str, what: str, why) -> dict:
    code, reason = _read_failure(why) if isinstance(why, BaseException) else ("incomplete", str(why))
    return {"what": what, "key": key, "code": code, "error": reason}


def read_client_network(network, resources=None) -> dict:
    """`{"vnets", "public_ips", "prefixes", "frontends", "nics", "local_gateways", "vpn_sites", "expressroute":
    [...], "unread": [{what, key, code, error}]}` — each listing on its own: one refused is said, the others
    read; one read in part (a group of the local gateways refused) keeps what it read, each part missed said.
    `resources`: azure-mgmt-resource's client (ISO15c), which names the groups that hold a local gateway."""
    out: dict = {"unread": []}
    for key, what, read in CLIENT_NETWORK_READS:
        try:
            out[key] = read(network, out, resources)
        except _Partial as part:
            out[key] = part.items
            out["unread"] += [_unread(key, f"{what} ({where})", why) for where, why in part.missed]
        except Exception as exc:
            out[key] = []
            out["unread"].append(_unread(key, what, exc))
    return out


class ClientNetworkMixin:
    """The client's network (part of AzureConnector)."""

    def client_network(self) -> dict:
        """`read_client_network` on the subscription; {} in a dry run (nothing read)."""
        if self.dry_run:
            return {}
        self._ensure_clients()
        return read_client_network(self._network, _resource_client(self))


def _resource_client(connector):
    """ISO15c: azure-mgmt-resource's client on the connector's credential and subscription, built once;
    None when it can't be (the package absent): the listing by type is then said not read."""
    if getattr(connector, "_resources", None) is None:
        try:
            from azure.mgmt.resource.resources import ResourceManagementClient
        except ImportError:
            return None
        connector._resources = ResourceManagementClient(connector._credential, connector._subscription_id)
    return connector._resources
