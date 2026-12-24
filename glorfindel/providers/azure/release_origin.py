"""The original NSG a release puts back on a quarantined NIC, and the NIC seen from it (split out of
release.py, INV18): the plan of the put-back (the state's original, else our tag), the error of an
original gone, an older fixed-name isolation that can't be attributed."""
from __future__ import annotations

from glorfindel.providers.azure.nsg import _deny_applies, _ip_scoped, _rule_name
from glorfindel.providers.azure.quarantine import _is_quarantine_nsg, OriginalUnknown
from glorfindel.providers.azure.sdk import _is_not_found
from glorfindel.response.ids import _parse_nsg_resource_id, _same_id
from glorfindel.response.legacy_state import _legacy_claimed
from glorfindel.response.state import (
    _quarantine_placements, _recorded_or_unknown, _recorded_original, _UNKNOWN, StateUnreadable,
)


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
        if _is_quarantine_nsg(p.get("original_nsg_id") or ""):
            return self._never_a_quarantine(p["original_nsg_id"], p, p["nic_id"])      # N1224a
        if "original_nsg_id" in p:
            original = p["original_nsg_id"]
            return original if original is not None else self._tag_over_none(p, p["nic_id"])
        return self._original_from_tags(p, p["nic_id"])

    def _never_a_quarantine(self, original: str, q: dict | None, nic_id: str) -> str | None:
        """The original the local state records — never one of our quarantine NSGs (N1224a, #2197). An earlier
        version wrote one there: a NIC in our quarantine whose tag `managed-by` was gone for a moment, isolated
        again while the configuration named another group, had that quarantine read as the NSG it carried. The
        release put the NIC back on it and said `released`, the VM still cut off. Such a record says nothing of
        the original: our tag on `q` (the quarantine the NIC is in, None when bare) does, else our tag on the
        NSG named, when it says it is ours. Neither: OriginalUnknown, the NIC kept as it is. One without
        `managed-by` that still carries this NIC's original was ours too: never put back, its word never
        followed (SEC-H). One of that name without either is the customer's (Q6): put back, as before. Raises
        when the NSG named can't be read; gone (a 404), it is returned: the caller says it (`_original_gone`)."""
        if not _is_quarantine_nsg(original):
            return original
        rg, name = _parse_nsg_resource_id(original)
        past = {"nsg_rg": rg, "nsg_name": name, "nsg_id": original}
        try:
            tags = self._quarantine_tags(past)
        except Exception as exc:
            if _is_not_found(exc):
                return original
            raise
        ours = tags.get("managed-by") == "glorfindel"
        if not ours and not self._orig_tags(nic_id) & set(tags):
            return original
        why = ""
        for at in ([q] if q else []) + ([past] if ours else []):
            try:
                return self._original_from_tags(at, nic_id)
            except Exception as exc:
                if not (isinstance(exc, OriginalUnknown) or _is_not_found(exc)):
                    raise
                why = why or str(exc)
        raise OriginalUnknown(why or (
            f"original NSG of {nic_id.rstrip('/').rsplit('/', 1)[-1]} unknown: the local state names {rg}/{name}, one "
            "of our quarantine NSGs — put the NSG it must carry on the NIC by hand, then run it again"))

    def _origin_behind(self, own_id: str, nic_id: str) -> tuple:
        """For an isolation (N1224a): the original of a NIC read as carrying `own_id`, an NSG of our quarantine's
        name without our tag. The local state records this NIC in quarantine on that very NSG: it is ours, its
        tag gone — (True, the original as the release plans it, ""); neither the state nor our tag there says
        it: (True, _UNKNOWN, why, as the isolation met it: SEC-H). Else (False, None, ""): the customer's own
        NSG (Q6), the original itself."""
        held = _quarantine_placements(nic_id) if _is_quarantine_nsg(own_id) else []
        if not any(_same_id(p.get("nsg_id") or "", own_id) for p in held):
            return False, None, ""
        rg, name = _parse_nsg_resource_id(own_id)
        recorded = _recorded_or_unknown(nic_id)
        try:
            return True, self._planned_origin({
                "nsg_rg": rg, "nsg_name": name, "nsg_id": own_id, "nic_id": nic_id,
                **({} if recorded is _UNKNOWN else {"original_nsg_id": recorded})}), ""
        except Exception:              # it never stops an isolation: unknown, the release keeps the NIC and says it
            return True, _UNKNOWN, next((str(p["original_conflict"]) for p in held if p.get("original_conflict")), "")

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
