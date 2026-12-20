"""The original NSG a release puts back on a quarantined NIC, and the NIC seen from it (split out of
release.py, INV18): the plan of the put-back (the state's original, else our tag), the error of an
original gone, an older fixed-name isolation that can't be attributed."""
from __future__ import annotations

from glorfindel.providers.azure.nsg import _deny_applies, _ip_scoped, _rule_name
from glorfindel.providers.azure.quarantine import OriginalUnknown
from glorfindel.providers.azure.sdk import _is_not_found
from glorfindel.response.ids import _parse_nsg_resource_id, _same_id
from glorfindel.response.legacy_state import _legacy_claimed
from glorfindel.response.state import _recorded_original, _UNKNOWN, StateUnreadable


class ReleaseOriginMixin:
    """The original NSG of a NIC the release takes out of quarantine (part of AzureConnector)."""

    def _original_view(self, t0: dict, original: str) -> dict:
        """The NIC as seen from its original NSG (away while in quarantine, or not yet put
        back on a bare NIC), placed as that NSG really is: fixed legacy names count only on
        an NSG that governs one VM — this NIC, away, counted among its NICs (I4F)."""
        o_rg, o_name = _parse_nsg_resource_id(original)
        sharing = self._nsg_sharing(o_rg, o_name, away_nic=t0["nic_id"])
        return {**t0, "nsg_rg": o_rg, "nsg_name": o_name, "scope": "nic", "ip_scoped": sharing is not False,
                "shared_nsg": sharing is not False, **({"sharing_unknown": True} if sharing is None else {})}

    def _unattributable_fixed(self, t: dict, rules: list) -> list[str]:
        """An older version's fixed-name isolation (no VM in its name) that cuts this NIC
        off, on an NSG that isn't its own — shared since, a subnet's, or whose sharing
        can't be read — and that no older single-NSG state names: whose it is can't be
        told. It used to be ignored: the VM was "released" while cut off (A0)."""
        if not (t.get("sharing_unknown") or _ip_scoped(t)):
            return []
        fixed = {self.ISOLATION_RULE_NAME.lower(), f"{self.ISOLATION_RULE_NAME}-out".lower()}
        how = "au partage illisible" if t.get("sharing_unknown") else "partagé"
        # The record of an older isolation written over before I4E is not coming back: the
        # operator is told what to do (I4E, review), or the release says this for ever.
        return [f'{t["nic_short"]}:{_rule_name(r)} (NSG {t["nsg_name"]} {how} : isolation d\'une ancienne '
                "version, VM inconnue ; à retirer à la main si c'est la vôtre : az network nsg rule delete "
                f'-g {t["nsg_rg"]} --nsg-name {t["nsg_name"]} -n {_rule_name(r)})'
                for r in rules if _rule_name(r).lower() in fixed and _deny_applies(r, t.get("private_ips") or None)
                and not _legacy_claimed(t["nsg_rg"], t["nsg_name"], _rule_name(r))]

    def _planned_origin(self, p: dict) -> str | None:
        """The NSG the release puts back on a quarantined NIC — ONE plan, the release's and the lift's door's
        (LEV3, tour 3, Codex B6): the state's original wins; the state saying « none », our tag when it names
        one (I8S); the state saying nothing, our tag. Raises OriginalUnknown (or a read error): unknown."""
        if "original_nsg_id" in p:
            original = p["original_nsg_id"]
            return original if original is not None else self._tag_over_none(p, p["nic_id"])
        return self._original_from_tags(p, p["nic_id"])

    def _tag_over_none(self, q: dict, nic_id: str) -> str | None:
        """The original of a NIC whose local state says it had no NSG: our tag, when it
        names one (I8S). Two hosts keep separate states: the first isolated the NIC bare
        ("none"), its customer gave it an NSG since, the second isolated it and wrote that
        NSG in the tag — the first's release followed its own "none" and left the NIC
        without its NSG. No tag, or our NSG gone: the state's "none" stands. A tag that
        can't be read RAISES: it may name the original, and the release deletes it."""
        try:
            return self._original_from_tags(q, nic_id)
        except OriginalUnknown:
            return None
        except Exception as exc:
            if _is_not_found(exc):
                return None
            raise

    def _original_gone(self, q: dict | None, nic_id: str, original: str | None, exc: Exception) -> Exception:
        """The error of a NIC whose original NSG couldn't be put back — and, when that NSG
        no longer exists (read again by its id: a 404 only), how to get out (ISU, #264):
        recreate it, or, when our tag on `q` names it and no state does, set the tag to
        "none" (the state's original wins over the tag). The NIC stays as it is; it used to
        say only that the NSG wasn't found."""
        if not original:
            return exc
        try:
            self._network.network_security_groups.get(*_parse_nsg_resource_id(original))
            return exc
        except Exception as read:
            if not _is_not_found(read):
                return exc
        try:
            recorded = _recorded_original(nic_id)
        except StateUnreadable:
            recorded = _UNKNOWN
        tag = "" if not q or (isinstance(recorded, str) and _same_id(recorded, original)) else (
            f", ou poser le tag {self._orig_tag(nic_id)}={self._NO_ORIGINAL} sur {q['nsg_name']} "
            "pour qu'elle reste sans NSG")
        return RuntimeError(
            f"le NSG d'origine {'/'.join(_parse_nsg_resource_id(original))} de "
            f"{nic_id.rstrip('/').rsplit('/', 1)[-1]} n'existe plus, la carte reste comme elle est : le "
            f"recréer (même groupe, même nom){tag}, ou poser à la main sur la carte le NSG qu'elle doit "
            "porter, puis relancer")
