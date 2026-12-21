"""ISO10b (R-A10, #1829; the maintainer's decision of 07/12, Q14 B): a declared forensic source that is the
signal's own address, withdrawn from the forensic access of THIS isolation only.

The quarantine NSG is one per region, shared by every NIC isolated there: its forensic allow
(`glorfindel-quarantine-forensic-in`) is not rewritten. A deny of that address to this NIC's own addresses
(`glorfindel-quarantine-withheld-<NIC mark>`), evaluated before the allow, takes it out for this VM alone —
a write that tightens; the other forensic sources stay open, and so does the address for the other VMs in
quarantine — but for one in another VNet that carries one of the same addresses: an NSG compares addresses
without their VNet, the deny cuts the address from it too, unsaid (R-A08's mechanism, written as a limit). The
rules fallback carries no forensic allow: nothing to withdraw there, its deny pair holds
against the address. The drain no longer spares the address's sessions (`drain_filter`). Recorded in the
isolation's state (`forensic_withheld`) and carried by every re-isolation of the VM (the reassertion's
put-back, an isolation asked again — a partial one included: its state names the addresses asked) until its
release, which takes the deny off: the address back with the
other forensic sources (`put_back_withheld`). Nothing withdrawn on a NIC (no address to aim the deny at, no
free priority before the allow, a refused write): said, never hidden — there the isolation does not hold
against the address.
"""
from __future__ import annotations

import ipaddress
import logging

from glorfindel.providers.azure.nsg import _nic_mark, _prefixes, _rule_name
from glorfindel.providers.azure.quarantine_layout import QUARANTINE_FORENSIC_PRIORITY
from glorfindel.providers.azure.sdk import _enum_text, _finished
from glorfindel.response.locks import _quarantine_lock
from glorfindel.response.policy import _ERR_MAX, PartialActionError, _first_line

KEY = "forensic_withheld"
WITHHELD_PREFIX = "glorfindel-quarantine-withheld-"
# Before the forensic allow (120), never at its priority: the first free one going down from just under it, 119 to
# 100 — never under Azure's floor (QPR1: Azure refuses 90, « Allowed range 100-4096 », measured on 21/12/2026).
WITHHELD_PRIORITIES = range(QUARANTINE_FORENSIC_PRIORITY - 1, QUARANTINE_FORENSIC_PRIORITY - 21, -1)


def _exact(values) -> list[str]:
    """The exact addresses among `values`, canonical, each once — a prefix is never withdrawn."""
    out: list[str] = []
    for value in values if isinstance(values, (list, tuple)) else []:
        try:
            addr = str(ipaddress.ip_address(str(value).strip()))
        except ValueError:
            continue
        if addr not in out:
            out.append(addr)
    return out


def carried(prior, asked) -> list[str]:
    """The addresses this isolation withholds: those asked now, then those its state already withholds (a
    re-isolation of the same VM keeps them until the release)."""
    kept = (prior or {}).get(KEY) if isinstance(prior, dict) else None
    return _exact(list(asked or ()) + list((kept or {}).get("addresses") or [] if isinstance(kept, dict) else []))


def asked_noted(resource_id: str, asked) -> None:
    """A partial isolation (r1, 3): the addresses it was asked to withhold, named in the state it wrote — the next
    whole isolation of the VM (`isolate_vm` with none asked) carries them and writes their deny. Never raises:
    the partial isolation's own error is the one said."""
    from glorfindel.response.state import _load_isolation_state, _save_isolation_state
    try:
        state = _load_isolation_state(resource_id)
        if isinstance(state, dict) and state.get("partial") and (addresses := carried(state, asked)):
            kept = state.get(KEY) if isinstance(state.get(KEY), dict) else {}
            _save_isolation_state(resource_id, {**state, KEY: {**kept, "addresses": addresses}})
    except Exception as exc:                     # noqa: BLE001 — said in the log, the partial error raised
        logging.getLogger(__name__).warning("isolate_vm %s: the forensic source asked not noted in its partial "
                                            "state (%s)", resource_id, _first_line(exc)[:_ERR_MAX])


def kept_withheld(state) -> dict:
    """The state's withdrawal, as it is, for a state written anew (a partial isolation): {} when none."""
    kept = state.get(KEY) if isinstance(state, dict) else None
    return {KEY: kept} if isinstance(kept, dict) and kept else {}


def withheld_rules(state) -> list[dict]:
    """The denies the state's withdrawal names, well formed ones only."""
    kept = state.get(KEY) if isinstance(state, dict) else None
    rules = kept.get("rules") if isinstance(kept, dict) else None
    return [r for r in rules or [] if isinstance(r, dict) and all(r.get(k) for k in ("nsg_rg", "nsg_name", "rule"))]


def drain_filter(flt: str, sources: list[str], ports: list[int], withheld: list[str]) -> str:
    """The drain's `ss` filter with the investigation sessions spared — TCP from a forensic source to a
    forensic port of the VM, i.e. the session's LOCAL port (sixth review, S8) —, but never those of an
    address this isolation withholds (ISO10b): its sessions are cut like the rest. Any other session with a
    forensic host — another port, or one the VM opened towards it — is cut too. Validated networks and ports
    only (Q5): the raw value went into the shell command as is."""
    local = " or ".join(f"sport = :{int(port)}" for port in ports)
    for cidr in (sources if ports else []):
        net = ipaddress.ip_network(cidr, strict=False)
        out = "".join(f" and not dst {_ss_host(a)}" for a in withheld if ipaddress.ip_address(a) in net)
        flt = flt[:-1] + f"and not ( dst {cidr} and ( {local} ){out} ) )"
    return flt


def _ss_host(addr: str) -> str:
    """An address as `ss` reads it: an IPv6 one in brackets."""
    return f"[{addr}]" if ":" in addr else addr


class ForensicWithholdMixin:
    """The signal's forensic source withdrawn from its isolation (part of AzureConnector)."""

    def isolate_withholding(self, resource_id: str, addresses) -> dict:
        """`isolate_vm`, the given addresses — the signal's, declared forensic sources — withdrawn from the
        forensic access of this isolation and left out of its drain's spared sessions. Partial (a NIC failed,
        nothing withdrawn yet): its state names the addresses asked, the next whole isolation writes their deny."""
        asked = list(addresses or ())
        try:
            return self.isolate_vm(resource_id, withheld=asked)
        except PartialActionError:
            asked_noted(resource_id, asked)
            raise

    def _withheld_cuts(self, q: dict, ip: str, cache: dict, t, resource_id: str) -> bool:
        """Does this VM's isolation withhold the forensic source `ip` (r1, 2)? Its state names the address,
        and the NIC's deny reads on the quarantine NSG as it is: Deny inbound, before the forensic allow, every
        protocol, source and destination port, the address among its sources, every current address of the NIC among its
        destinations. Anything else, or unread: False — the forensic allow lets it in."""
        from glorfindel.response.state import _load_isolation_state
        try:
            addr = str(ipaddress.ip_address(ip))
            own = [str(a).lower() for a in (t or {}).get("private_ips") or []]
            if not own or addr not in carried(_load_isolation_state(resource_id), ()):
                return False
            name = (WITHHELD_PREFIX + _nic_mark(t["nic_id"])).lower()
            r = next(x for x in self._list_rules(cache, q["nsg_rg"], q["nsg_name"]) if _rule_name(x).lower() == name)
            f = {k: getattr(r, k, None) for k in ("access", "direction", "priority", "protocol",
                                                  "source_port_range", "source_port_ranges",
                                                  "destination_port_range", "destination_port_ranges")}
            return (_enum_text(f["access"]) == "deny" and _enum_text(f["direction"]) == "inbound"
                    and int(f["priority"]) < QUARANTINE_FORENSIC_PRIORITY and _enum_text(f["protocol"]) == "*"
                    and str(f["source_port_range"] or "") == "*" and not f["source_port_ranges"]
                    and str(f["destination_port_range"] or "") == "*" and not f["destination_port_ranges"]
                    and addr in _exact(list(_prefixes(r, "source"))) and set(own) <= set(_prefixes(r, "destination")))
        except Exception:                            # noqa: BLE001 — unread, absent or of another form: not withheld
            return False

    def _withhold_forensic(self, placements: list[dict], addresses: list[str]) -> dict:
        """{"forensic_withheld": {"addresses", "rules" (the denies written), "by_rules" (NICs isolated by the
        rules fallback: no forensic allow there), "not_withdrawn" (NIC: why)}}, or {} when nothing is withheld.
        Never raises: the isolation is in place, a deny not written is said."""
        if not addresses:
            return {}
        rules: list[dict] = []
        by_rules: list[str] = []
        not_withdrawn: list[str] = []
        for p in placements:
            short = str(p.get("nic_id") or "").rstrip("/").rsplit("/", 1)[-1]
            if p.get("kind") != "quarantine":
                by_rules.append(short)
                continue
            try:
                rules.append(self._withheld_rule(p, addresses))
            except Exception as exc:                 # noqa: BLE001 — the isolation stands: said, not withdrawn
                not_withdrawn.append(f"{short}: {_first_line(exc)[:_ERR_MAX]}")
        return {KEY: {"addresses": list(addresses), "rules": rules, "by_rules": by_rules,
                      "not_withdrawn": not_withdrawn}}

    def _withheld_rule(self, p: dict, addresses: list[str]) -> dict:
        """The deny of `addresses` to this NIC's own addresses on its quarantine NSG, before the forensic
        allow, written under the NSG's lock (the priority chosen on what is read). The NIC's deny already
        there (a re-isolation) keeps its place and its addresses, the new ones added."""
        from azure.mgmt.network.models import SecurityRule
        ips = [str(a) for a in p.get("ips") or [] if a]
        short = str(p.get("nic_id") or "").rstrip("/").rsplit("/", 1)[-1]
        if not ips:
            raise RuntimeError(f"NIC {short} has no private address to aim the deny at")
        q_rg, q_name = p["nsg_rg"], p["nsg_name"]
        name = WITHHELD_PREFIX + _nic_mark(p["nic_id"])
        with _quarantine_lock(f"{q_rg}/{q_name}"):
            existing = list(self._network.security_rules.list(q_rg, q_name))
            mine = next((r for r in existing if _rule_name(r).lower() == name.lower()), None)
            sources = _exact(list(addresses) + (list(_prefixes(mine, "source")) if mine is not None else []))
            taken = {getattr(r, "priority", None) for r in existing if r is not mine
                     and _enum_text(getattr(r, "direction", "")) == "inbound"}
            kept = getattr(mine, "priority", None)
            priority = kept if kept in WITHHELD_PRIORITIES and kept not in taken else next(
                (x for x in WITHHELD_PRIORITIES if x not in taken), None)
            if priority is None:
                raise RuntimeError(f"no free priority before the forensic allow on {q_name}")
            _finished(self._network.security_rules.begin_create_or_update(q_rg, q_name, name, SecurityRule(
                name=name, priority=priority, direction="Inbound", access="Deny", protocol="*",
                source_address_prefixes=sources, destination_address_prefixes=ips,
                source_port_range="*", destination_port_range="*",
                description="Glorfindel — the signal's forensic source withdrawn from this isolation (ISO10b)")),
                f"rule {name}")
        return {"nsg_rg": q_rg, "nsg_name": q_name, "rule": name, "nic": short, "addresses": sources,
                "priority": priority}

    def put_back_withheld(self, state) -> list[str]:
        """The release (ISO10b): each deny of the state's withdrawal taken off — the address back with the
        other forensic sources. What could not be taken off, said (the release then partial, retried)."""
        failed: list[str] = []
        for r in withheld_rules(state):
            if err := self._delete_rule(r["nsg_rg"], r["nsg_name"], r["rule"]):
                failed.append(f"the forensic source withheld from this isolation not given back ({err})")
        return failed

    def _drain_filter(self, resource_id: str, flt: str) -> str:
        """The drain's filter for this VM: its isolation's withheld addresses read in its state."""
        from glorfindel.response.state import _load_isolation_state
        try:
            withheld = carried(_load_isolation_state(resource_id), ())
        except Exception:                            # noqa: BLE001 — unread: none withheld, as before ISO10b
            withheld = []
        ports = self._forensic_ports()
        return drain_filter(flt, self._forensic_sources() if ports else [], ports, withheld)
