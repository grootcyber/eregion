"""The unblock's reach beyond the NIC's own views (moved from unblock.py, BLK2b1: unblock.py at its cap of 500
lines): a block lying where no view of the NIC looks — NICs without NSG, a VM gone with its NICs, the NIC's own
NSG away from it, an older version's rule whose VM is unknown.
"""
from __future__ import annotations

from glorfindel.providers.azure.block_names import v6_base, vm_block_prefix
from glorfindel.providers.azure.nsg import _deny_applies, _nic_hash, _nic_mark, MARK_SIZE, _rule_name
from glorfindel.providers.azure.older_names import older_left
from glorfindel.providers.azure.quarantine import OriginalUnknown
from glorfindel.providers.azure.turned import _held_by_turned
from glorfindel.providers.azure.unblock import _UNVERIFIED
from glorfindel.response.ids import _parse_nsg_resource_id
from glorfindel.response.policy import _ERR_MAX, _first_line
from glorfindel.response.state import (
    _held_in_quarantine,
    _load_block_entries,
    _load_isolation_state,
    _recorded_original,
    _UNKNOWN,
)


class UnblockAwayMixin:
    """The unblock beyond the NIC's views (part of AzureConnector)."""

    def _unplaced_blocks(self, vm_name: str, ip: str, nics: list[dict], seen: set, guard: dict, mates: list,
                         deleted: list, recorded: dict | None = None, said=()) -> list[str]:
        """NICs with no NSG of their own whose NSG nothing records — taken off by someone, no
        entry placing them, or one written again since the state was lost, naming the last NSG only (N1224b,
        #2198: `unblocked` said, the pair left on the NSG their subnet had before): their block lies out of
        their views' sight, and `not_found` was said while it stood on the NSG they carried (the CI's macOS
        run, I4B). A grouped pair held that the views `said` is not said again. Their names
        carry their hash, no other NIC's: looked for on every NSG of the subscription, as a
        deleted VM's are (I7S, I5R), each asked about first (_held_by_turned). `seen`: what
        the views already took off or kept. A listing that fails is said. The failures. Under an earlier version's
        name (SEC-H): never proven here — no entry places these NICs there —, left and said (`older_left`,
        `recorded` for its words); `not_found` was said while it stood on the subnet's NSG the bare NIC had left, the earlier
        version cut off before its entry was written (INV9, #1777)."""
        prefix = self._block_rule_prefix(ip)
        owner = {n.lower(): t0["nic_id"] for t0 in nics
                 for b in self._placement_rule_bases(prefix, vm_name, t0["nic_short"], t0["nic_id"])
                 for n in (b, f"{b}-out")}
        older = {n.lower(): t0["nic_short"] for t0 in nics
                 for b in self._older_rule_bases(prefix, vm_name, t0["nic_short"], t0["nic_id"])
                 for n in (b, f"{b}-out") if n.lower() not in owner}
        try:
            nsgs = list(self._network.network_security_groups.list_all())
        except Exception as exc:
            return [f'{", ".join(t0["nic_short"] for t0 in nics)} : sans NSG à elle, son blocage non cherché sur les '
                    f"NSG de l'abonnement (liste illisible : {_first_line(exc)[:_ERR_MAX]}), déblocage non vérifié"]
        failed: list[str] = []
        for nsg in nsgs:
            n_rg, n_name = _parse_nsg_resource_id(nsg.id)
            for t0 in (t for t in nics if (n_rg.lower(), n_name.lower()) != (str(t.get("nsg_rg") or "").lower(),
                                                                              str(t.get("nsg_name") or "").lower())):
                # BLK2b4c (I7): its grouped pair too, off its view (read there already) — by its content
                took, held = self._sweep_grouped({**t0, "nsg_rg": n_rg, "nsg_name": n_name}, t0,
                                                 getattr(nsg, "security_rules", None) or [], ip, guard, mates)
                deleted += took
                failed += [w for w in held if w not in failed and w not in said]
            for r in getattr(nsg, "security_rules", None) or []:
                name = _rule_name(r)
                if (n_rg.lower(), n_name.lower(), name.lower()) in seen:
                    continue
                if name.lower() in older:
                    failed.append(older_left(n_rg, n_name, r, older[name.lower()], _UNVERIFIED, recorded))
                    continue
                if name.lower() not in owner:
                    continue
                err = (_held_by_turned(self._network, guard, n_rg, n_name, name, owner[name.lower()], mates)
                       or self._delete_rule(n_rg, n_name, name))
                (failed if err else deleted).append(err or name)
        return failed

    def _gone_vm_blocks(self, resource_id: str, vm_name: str, ip: str) -> tuple[list[str], list[str]]:
        """(deleted, failed) for a VM gone, its NICs with it: nothing to sweep NIC by NIC.
        It answered `not_found` without looking (`return [], []`), while a block whose
        entry was lost — a crash before it was written, or written over since — stayed on
        a shared NSG, aimed at an address Azure hands to the next VM (I5R, the unblock's
        side of I7S). The release's way (release.py): the NICs the local records name
        (`_known_nics`: the block's placements, the isolation's), their block rules looked
        for on every NSG of the subscription and taken off (`_gone_vm_rules`) — a NIC kept
        and attached since to another VM of that name is left, and said
        (`_gone_nic_check`); a state that can't be read is said (`_gone_vm_unknown`). Then
        what those don't see: _unnamed_blocks."""
        known = self._known_nics(resource_id, _load_isolation_state(resource_id) or {})
        lost = not any(e.get("ip") == ip for e in _load_block_entries(resource_id))
        deleted: list[str] = []
        failed = self._gone_vm_unknown(resource_id or vm_name, vm_name, "block")
        failed += self._gone_vm_rules(resource_id, vm_name, known, set(), "block",
                                      self._block_rule_prefix(ip), deleted)
        failed += self._unnamed_blocks(vm_name, ip, known, resource_id if lost else None)
        return deleted, failed

    def _unnamed_blocks(self, vm_name: str, ip: str, known: list[str], lost: str | None = None) -> list[str]:
        """A rule of the block named for this gone VM, whose NIC no record names (the entry
        lost, no isolation) and no NIC on Azure carries: it can't be told from a deleted
        homonym's — left, and said; never `not_found` (I5R). A listing that fails is said.
        `lost`: the VM's id when its entry is lost too — then a perimeter block of the IP
        (its plain name) that no other VM's entry records may have been its own: left (it
        covers a whole subnet), and said (RB1). Each says how to take it off, and that the
        unblock says it again while it stays: taken off, the next unblock is done."""
        prefix = self._block_rule_prefix(ip).lower()
        mine = f"{prefix}-{vm_name}".lower()
        # A name too long for the NIC's carries the VM's name cut to its room (SEC-H: the mark takes 32).
        room = 80 - 4 - len(prefix) - 2 - MARK_SIZE
        heads = tuple({f"{mine}-", *([f"{prefix}-{vm_name[:room]}-".lower()] if room >= 1 else [])})
        v6 = v6_base(prefix, "") is not None     # an IPv6's on a NIC names no VM: the address and the mark (ISO19)
        try:
            nsgs = list(self._network.network_security_groups.list_all())
            nics = list(self._network.network_interfaces.list_all())
        except Exception as exc:
            return [f"{vm_name} supprimée : NSG ou cartes de l'abonnement illisibles "
                    f"({_first_line(exc)[:_ERR_MAX]}), déblocage non vérifié"]
        marks = {_nic_mark(n) for n in [*known, *(getattr(c, "id", None) or "" for c in nics)] if n}
        marks |= {_nic_hash(n, size) for n in [*known, *(getattr(c, "id", None) or "" for c in nics)] if n
                 for size in (6, 8)}
        tied = self._perimeters_recorded(ip, lost) if lost else set()
        said: list[str] = []
        for nsg in nsgs:
            n_rg, n_name = _parse_nsg_resource_id(nsg.id)
            for r in getattr(nsg, "security_rules", None) or []:
                name = _rule_name(r).lower()
                how = (f" : laissée — à retirer à la main{{}} : az network nsg rule delete -g {n_rg} "
                       f"--nsg-name {n_name} -n {_rule_name(r)} ; le déblocage la redira tant qu'elle reste")
                if name == mine or (name.startswith(heads)
                                    and name.removesuffix("-out").rsplit("-", 1)[-1] not in marks):
                    said.append(f"{n_name}:{_rule_name(r)} (nommée pour une VM {vm_name} supprimée, carte que "
                                "rien ne nomme plus)" + how.format(" si aucune VM vivante de ce nom ne bloque "
                                                                   f"{ip} (glorfindel list)"))
                elif v6 and vm_block_prefix(name) == prefix and name.removesuffix("-out").rsplit("-", 1)[-1] not in marks:
                    said.append(f"{n_name}:{_rule_name(r)} (a block of {ip} on a NIC nothing names any more, maybe the "
                                f"deleted {vm_name}'s): left — take it off by hand if no live VM blocks {ip} (glorfindel "
                                f"list): az network nsg rule delete -g {n_rg} --nsg-name {n_name} -n {_rule_name(r)}; "
                                "the unblock says it again while it stays")
                elif lost and name.removesuffix("-out") == prefix and (n_rg.lower(), n_name.lower()) not in tied:
                    said.append(f"{n_name}:{_rule_name(r)} (règle de périmètre, ou d'une ancienne version : bloque "
                                f"{ip} pour tout un subnet ou une carte ; "
                                f"l'entrée de {vm_name} perdue, elle peut avoir été la sienne)"
                                + how.format(" si ce blocage n'est plus voulu"))
        return said

    def _original_away(self, t0: dict, vm_rg: str, failed: list | None = None) -> str | None:
        """The NIC's own NSG when it is off the NIC — where a block lies, out of sight
        until the release puts it back: unblocked meanwhile, `not_found` was answered and
        the IP was blocked again at the release. In our quarantine (L27), or left with no
        NSG at all, our quarantine taken off by hand (U3F, #293: a block cut off before
        its state, then isolated and left bare — the sweep only looked behind a
        quarantine). None: nothing away. Unknown RAISES — never "none" on a guess. `failed`: the unblock's —
        a bare NIC's tag read in the VM's group alone, the config unreadable, said there once (RET1)."""
        nic_id, q = t0["nic_id"], t0.get("quarantine")
        if not q and t0.get("own_nsg_id"):
            return None                          # its own NSG is on it: in its views
        original = _recorded_original(nic_id)
        if isinstance(original, str):
            # The state's NSG wins over the tag — never one of our quarantine NSGs (N1224a).
            return self._never_a_quarantine(original, q, nic_id)
        if q:
            # The state's "none" yields to our tag when it names an NSG, as at the
            # release: another host's isolation wrote X there, the block lies on X, and
            # `not_found` was answered (I8S, ISU #264).
            return self._original_from_tags(q, nic_id) if original is _UNKNOWN else self._tag_over_none(q, nic_id)
        # Bare: our tag on the region's quarantine NSG, as the release reads it (U2).
        tagged, q_bare = self._bare_nic_original(t0, vm_rg, failed)     # the config unreadable: said (RET1)
        if q_bare is not None:
            return tagged
        if original is _UNKNOWN and _held_in_quarantine(nic_id):
            raise OriginalUnknown("carte sans NSG, ni l'état local ni le tag ne le disent")
        return None

    def _unattributable_plain_block(self, ip: str, t: dict, rules: list) -> list[str]:
        """An older version's block under the IP's name alone, cutting this NIC off, on
        its own NSG whose sharing can't be read: this VM's, or another's away from it —
        unknown (I4S). Left, and said: it used to be left in silence, `not_found` answered
        while the IP stayed blocked. On a subnet's NSG the name is a perimeter block — and
        on a NIC's NSG that is its subnet's too, it may be one: said so (ISU, #264)."""
        if not (t.get("sharing_unknown") and t.get("scope") == "nic"):
            return []
        plain = {self._block_rule_prefix(ip).lower(), f"{self._block_rule_prefix(ip)}-out".lower()}
        what = "d'une ancienne version ou de périmètre" if t.get("subnet_nsg_too") else "d'une ancienne version"
        return [f'{t["nic_short"]}:{_rule_name(r)} (NSG {t["nsg_name"]} au partage illisible : blocage '
                f"{what}, VM inconnue) : laissée"
                for r in rules if _rule_name(r).lower() in plain and _deny_applies(r, t.get("private_ips") or None)]
