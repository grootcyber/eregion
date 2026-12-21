"""The original NSG of a NIC in our quarantine, as our tag on the quarantine NSG keeps it (moved from
quarantine.py, SEC-H): its key (128 bits of the NIC's id; the 48 an earlier version wrote, read only),
what a tag may name, and the lookup of a bare NIC's — in the group our quarantine NSGs are made in only.
"""
from __future__ import annotations

import hashlib
import os

from glorfindel.providers.azure.sdk import _is_not_found
from glorfindel.response.ids import _parse_nsg_resource_id, _subscription_of
from glorfindel.response.state import _UNKNOWN


# RET1 (the review r1, 2): the words `_quarantine_group` says the configured group unknown in — read by
# `gestures.release_needed`, which refuses a release they alone keep from verified.
CONFIG_UNREAD = "configuration unreadable, quarantine group unknown (only the VM's read)"


class Note(str):
    """A line `_regional_quarantines` hands among its failures that is no failure: said beside the verdict, in
    `older_left`, never a reason not to say `released` (RET1, the review r1, 1: Q6)."""


class Listed(tuple):
    """(group, name) of our quarantine NSG of a NIC's region that the subscription's listing found outside the
    configured group (QSB1, the review r1, 2): searched as the configured group's, but only the NIC's hash proves a
    rule its own there — a name without it (an older version's, `glorfindel-iso-<vm>-<nic>`) may be another host's
    VM of that name at that address: said with its command, never written (`_left_quarantine_rules`)."""


def _turned_guard_later(network, nsgs: list):
    """`_turned_guard` over this listing of the subscription's NSGs, made at its first question (QSB1, the review
    r1, 3): `_held_by_turned` reads the listing `_subscription_quarantines` made, never a second one — and the
    NICs it lists only for a turned rule are listed only when a rule is to go, as `_away_split` asks it. A failure
    there is the guard's, said as its own (`_held_by_turned`)."""
    made: list = []

    def why(*args):
        if not made:
            from glorfindel.providers.azure.turned import _turned_guard
            made.append(_turned_guard(network, nsgs))
        return made[0](*args)
    return why


class OriginMixin:
    """The original's tag (part of QuarantineMixin, of AzureConnector)."""

    @staticmethod
    def _orig_tag(nic_id: str) -> str:
        """The key of a NIC's original on our quarantine NSG, shared by every NIC of the region:
        128 bits of the NIC's id (SEC-H) — on 48, two NICs that met shared one original."""
        return "glorfindel-orig-" + hashlib.sha256(nic_id.rstrip("/").lower().encode()).hexdigest()[:32]

    @staticmethod
    def _older_orig_tag(nic_id: str) -> str:
        """The key an earlier version wrote (48 bits of SHA-1): read when ours isn't there, never
        written again, removed with ours."""
        return "glorfindel-orig-" + hashlib.sha1(nic_id.rstrip("/").lower().encode()).hexdigest()[:12]

    def _orig_tags(self, nic_id: str) -> set[str]:
        """Both keys of a NIC's original: ours and the earlier version's."""
        return {self._orig_tag(nic_id), self._older_orig_tag(nic_id)}

    def _not_an_original(self, value: str) -> str:
        """Why the NSG a tag names can't be a NIC's original (SEC-H), "" when it can: an NSG's id,
        in the subscription Glorfindel acts in, not one of our quarantine NSGs. Its region is
        Azure's to hold: an NSG of another region is refused on the NIC, and the release says so."""
        from glorfindel.providers.azure.quarantine import _is_quarantine_nsg
        parts = [x.lower() for x in str(value).strip("/").split("/")]
        if (len(parts) != 8 or parts[0] != "subscriptions" or parts[2] != "resourcegroups"
                or parts[4:7] != ["providers", "microsoft.network", "networksecuritygroups"]):
            return "pas l'id d'un NSG"
        mine = (getattr(self, "_subscription_id", "") or os.environ.get("AZURE_SUBSCRIPTION_ID", "")).lower()
        if mine and _subscription_of(value).lower() != mine:
            return f"un NSG de l'abonnement {_subscription_of(value)}, Glorfindel agit dans {mine}"
        if _is_quarantine_nsg(value):
            return "un de nos NSG de quarantaine"
        return ""

    def _bare_nic_original(self, t0: dict, vm_rg: str, failed: list | None = None):
        """A NIC with no NSG at all that was in our quarantine: someone took our NSG off
        and left it bare (seventh review, U2). Our tag still says what it carried — it
        goes only once the original is back. (original or None, the quarantine NSG) when
        a tag is found, (_UNKNOWN, None) otherwise. Looked up on the region's quarantine
        NSG in the group our quarantine NSGs are made in — the configured one, else the
        VM's (`_ensure_quarantine_nsg`) — and nowhere else (SEC-H): searched in the whole
        subscription, an NSG anyone could name and tag like ours, in a group of theirs,
        chose the NSG put back on the NIC, and won over the authentic "none". A tag that
        names an NSG it can't be (another subscription, one of our quarantine NSGs, not an
        NSG's id) counts for none.

        One of another group naming an NSG for this NIC — another host's, configured with
        another quarantine group (I8S), or anyone's decoy — never chooses: OriginalConflict,
        the NIC kept as it is and said, until the operator writes the original on our tag — or, our
        group holding no such NSG (the quarantine off there, our own isolation made in the VM's group
        before `quarantine_rg` was set, its state lost: nothing proves it ours), puts the NSG back on
        the NIC by hand, as the message says (SEC-Hb).

        The config unreadable, the VM's group is read and the configured one is unknown: said once in
        `failed`, as `_regional_quarantines` says it — never a `released` on a read that did not happen (SUI1,
        #2125). Each reader passes its own (RET1, #2132): the release's `failed`, `verify_release`'s `unknown`
        (never verified on it), the reset's `failed_early` (`swept_partial`), the unblock's `failed` through
        `_original_away` (`unblock_partial`), the isolation's note (`quarantine_group_note`, its verdict unchanged)."""
        from glorfindel.providers.azure.quarantine import QUARANTINE_NSG_PREFIX
        if t0.get("quarantine") or t0.get("own_nsg_id"):
            return _UNKNOWN, None
        name = f"{QUARANTINE_NSG_PREFIX}-{(t0.get('location') or 'unknown').lower()}"
        q_rg, unread = self._quarantine_group(vm_rg)
        if unread and failed is not None and unread not in failed:
            failed.append(unread)                 # the configured group never read: never `released` (SUI1)
        found: tuple = (_UNKNOWN, None)
        try:
            nsg = self._network.network_security_groups.get(q_rg, name)
        except Exception as exc:
            if not _is_not_found(exc):
                raise
            nsg = None
        value = self._tagged(nsg, t0["nic_id"]) if nsg is not None else None
        if value:
            q_rg, q_name = _parse_nsg_resource_id(nsg.id)
            found = ((None if value == self._NO_ORIGINAL else value),
                     {"nsg_rg": q_rg, "nsg_name": q_name, "nsg_id": nsg.id})
            if found[0]:
                return found
        own = (nsg.id if nsg is not None else "").rstrip("/").lower()
        elsewhere = [(n.id, v) for n in self._network.network_security_groups.list_all()
                     if (getattr(n, "name", "") or "").lower() == name and n.id.rstrip("/").lower() != own
                     and (v := self._tagged(n, t0["nic_id"])) and v != self._NO_ORIGINAL]
        if elsewhere:
            where, value = elsewhere[0]
            key = self._orig_tag(t0["nic_id"])
            nic_rg, nic_name = _nic_rg_and_name(t0["nic_id"])
            # The way out the operator can take (SEC-Hb): our tag only on an NSG that exists — none in
            # our group (the quarantine turned off there, or never needed), the NSG put back by hand.
            # Never the other group's choice written in: the operator names the NSG. Said first: the
            # release keeps `_ERR_MAX` characters of it, the isolation as much — Azure's names are long
            # (a group 90, a NIC 80), and the way out is all the operator can act on.
            way = (f"poser le tag {key}=<id du NSG> sur {name} ({q_rg})" if nsg is not None else
                   f"le remettre à la main : az network nic update -g {nic_rg} -n {nic_name} "
                   "--network-security-group <id du NSG>")
            said = f"si c'est bien son NSG, {way}, puis relancer."
            why = (f"Le NSG de quarantaine {'/'.join(_parse_nsg_resource_id(where))}, hors du groupe {q_rg}, "
                   f"nomme {value.rstrip('/').rsplit('/', 1)[-1]} comme son NSG d'origine — un autre hôte "
                   "Glorfindel configuré sur un autre groupe, ou un leurre : jamais suivi, la carte reste telle "
                   "quelle.")
            raise OriginalConflict(f"{t0.get('nic_short') or nic_name} : NSG d'origine non suivi ; {said} {why}")
        return found

    def _regional_quarantines(self, targets: list[dict], vm_rg: str, left: dict, cache: dict,
                              guard: dict | None = None, listing: bool = False):
        """The release's (INV18, #2118): our quarantine NSG of each NIC's region, where a pair of its
        isolation may stay that no state names — the NIC taken out of our quarantine by a redeploy or
        by hand, its state lost or written over by a re-isolation that never saw it there (case 3 of
        N1220b): its NSG back, the release swept only what governs it and said `released`. Read by name
        in the group our quarantine NSGs are made in (the configured one, else the VM's, as
        `_bare_nic_original`; the config unreadable, the VM's is read and the release said not verified:
        the configured group unknown, never a `released` on a read that fails) — and, since QSB1, in the
        subscription's listing, below —, and only when its tag says it is ours (Q6), never anyone's of that
        name without our tag; where to look comes from the NIC's region and our tag, never from a block
        entry (RSM3: the release never reads an entry to know where to look). Not read for a NIC that carries
        it now (its rules there may be all that cuts it off), nor for one whose quarantine the release
        already knows (`left`), nor for a bare one (_away_rules looks everywhere). Returns (NIC id,
        lowercase → [(group, name)]; what failed: a read that fails is said, the release not verified).
        One read per region, its rules kept in `cache` for the search (_left_quarantine_rules).

        QSB1 (#2138, the maintainer's decision of 21/12, « search the whole subscription »): the group configured
        at the release is not always the one the NIC sat in — `quarantine_rg` changed during the isolation, the NIC
        taken out of the older quarantine by hand, its NSG back, the state lost: the pair stayed on our quarantine
        NSG of the older group behind a `released`. So, in a release without state (`listing`: no placement, no
        older version's record — the review r1, 1: a release by its state, whatever its form, reads nothing more)
        and for a NIC whose quarantine nothing names (`left` silent), the subscription's NSGs are read too
        (`_subscription_quarantines`, one listing per release, shared with D80's and the turned guard's through
        `guard`), and each NSG of that name with our tag, in any group, is searched — never one the NIC carries
        now, never the configured group's twice, never one not ours (Q6). Those are `Listed`: only the NIC's hash
        proves a rule there (the review r1, 2). A listing that fails is said, never `released`, even when the
        configured group held the pair: it proves nothing of the other groups.

        VRS1 (#2143): `verify_release` and `reset --from-azure` without state read it too, through
        `regional_reads.py` (the same call, `listing=True`): a pair left there is no release verified, and
        the reset takes off what the NIC's hash proves."""
        from glorfindel.providers.azure.quarantine import QUARANTINE_NSG_PREFIX
        q_rg, unread = self._quarantine_group(vm_rg)            # the configured group (INV18)
        guard = {} if guard is None else guard
        out: dict = {}
        failed: list[str] = []
        read: dict = {}
        for t0 in targets:
            if not (t0.get("own_nsg_id") or t0.get("quarantine")):
                continue
            name = f"{QUARANTINE_NSG_PREFIX}-{(t0.get('location') or 'unknown').lower()}"
            key = (q_rg.lower(), name)
            known = left.get(t0["nic_id"].rstrip("/").lower())
            now = {(t["nsg_rg"].lower(), t["nsg_name"].lower()) for t in self._nic_nsg_views(t0)}
            if t0.get("quarantine"):
                now.add((t0["quarantine"]["nsg_rg"].lower(), t0["quarantine"]["nsg_name"].lower()))
            if key in now or (known and (known[0].lower(), known[1].lower()) == key):
                continue
            if unread and unread not in failed:
                failed.append(unread)             # the configured group never read: never `released`
            if key not in read:
                read[key] = self._our_quarantine(q_rg, name, cache, failed)
            mine = out.setdefault(t0["nic_id"].rstrip("/").lower(), [])
            if read[key]:
                mine.append(read[key])
            if known is None and listing:  # no state, nothing names its quarantine: ours of its region in every group
                mine += [Listed(k) for k in self._subscription_quarantines(name, guard, cache, failed)    # (QSB1)
                         if (k[0].lower(), k[1].lower()) not in now | {key}]
        return {k: v for k, v in out.items() if v}, failed

    def _subscription_quarantines(self, name: str, guard: dict, cache: dict, failed: list) -> list[tuple]:
        """_regional_quarantines's (QSB1, #2138): (group, name) of each NSG of the subscription named `name` (without
        case, as Azure names) and tagged ours (`managed-by: glorfindel`), in any group; its rules put in `cache`. The
        listing read once per release: the one `guard` holds (the turned guard's, which D80's `_away_split` reads
        too), else read here and kept there, with the turned guard over it (`_turned_guard_later`, the review r1, 3:
        `_held_by_turned` lists no more). One not ours is passed by unread and unsaid (Q6: RET1's note is the
        configured group's, where our quarantine NSGs are made — said for every homonym of the subscription, a
        note at every release that concerns no NSG of ours). A listing that fails is said once per region — the
        search outside the configured group never made, the release not verified — and not tried again."""
        from glorfindel.response.policy import _ERR_MAX, _first_line
        if "nsgs" not in guard and "nsgs_unread" not in guard:
            try:
                nsgs = list(self._network.network_security_groups.list_all())
                guard["nsgs"] = {tuple(x.lower() for x in _parse_nsg_resource_id(n.id)): n for n in nsgs}
                guard.setdefault("why", _turned_guard_later(self._network, nsgs))     # one listing (review r1, 3)
            except Exception as exc:
                guard["nsgs_unread"] = _first_line(exc)[:_ERR_MAX]
        if "nsgs" not in guard:
            line = (f"{name}: the subscription's NSGs unreadable, our quarantine NSG of this region not looked for "
                    f"in the other groups, release not verified: {guard['nsgs_unread']}")
            if line not in failed:
                failed.append(line)             # never `released` on a listing that did not happen (QSB1)
            return []
        found: list[tuple] = []
        for k, nsg in guard["nsgs"].items():
            if k[1] != name.lower() or (getattr(nsg, "tags", None) or {}).get("managed-by") != "glorfindel":
                continue                        # not ours (Q6): never read beyond its name and tags
            rules = getattr(nsg, "security_rules", None)
            if isinstance(rules, list):
                cache.setdefault(k, list(rules))          # _list_rules's key
            found.append(_parse_nsg_resource_id(nsg.id))
        return found

    def _quarantine_group(self, vm_rg: str) -> tuple[str, str]:
        """The group our quarantine NSGs are made in — the configured one, else the VM's — and "" (INV18); the
        config unreadable, the VM's and the line that says it: the configured group unknown, the release not
        verified (`_regional_quarantines`, `_bare_nic_original`: one line, the same words, SUI1) — said by each
        reader of `_bare_nic_original` once per gesture: the release, its verification, the reset, the unblock,
        the isolation's note (RET1)."""
        from glorfindel.response.policy import _ERR_MAX, _first_line
        try:
            return self._quarantine_settings()[1] or vm_rg, ""
        except Exception as exc:              # the config unreadable: the VM's group read, the rest unknown
            return vm_rg, f"{vm_rg}: {CONFIG_UNREAD}, release not verified: {_first_line(exc)[:_ERR_MAX]}"

    def _our_quarantine(self, q_rg: str, name: str, cache: dict, failed: list) -> tuple | None:
        """_regional_quarantines's read: (group, name) of that NSG when it is there and ours, its rules
        put in `cache`; None when it is not there (a 404) or not ours; a read that fails, said in `failed`.
        There but without our tag (Q6): never read beyond its tags, never touched — said all the same (RET1, #2132), a
        `Note` (the review r1, 1): the release says it in `older_left` at each release it concerns, its verdict
        unchanged — in `failed`, every release of every VM of the region said `release_partial`, its probation
        never confirmed and its state kept, until the tag was put back."""
        from glorfindel.response.policy import _ERR_MAX, _first_line
        try:
            nsg = self._network.network_security_groups.get(q_rg, name)
        except Exception as exc:
            if not _is_not_found(exc):                # a refusal is not « nothing there »
                failed.append(f"{q_rg}/{name}: the region's quarantine NSG unreadable, release not verified: "
                              f"{_first_line(exc)[:_ERR_MAX]}")
            return None
        if (getattr(nsg, "tags", None) or {}).get("managed-by") != "glorfindel":
            from glorfindel.providers.azure.quarantine import QUARANTINE_UNOWNED
            failed.append(Note(f"{q_rg}/{name}: the region's quarantine NSG is {QUARANTINE_UNOWNED}, never read "
                               "(Q6): a pair of ours there is not looked for"))      # RET1: said, untouched, a note
            return None                           # not ours (Q6): never read, never touched
        rules = getattr(nsg, "security_rules", None)
        if isinstance(rules, list):
            cache.setdefault((q_rg.lower(), name.lower()), list(rules))     # _list_rules's key (SUI1)
        return q_rg, name

    def _tagged(self, nsg, nic_id: str) -> str | None:
        """What our tag on this quarantine NSG says of the NIC (an NSG's id, or "none"), only on an NSG
        that says it is ours, and only an original it can be (`_not_an_original`); else None."""
        tags = getattr(nsg, "tags", None) or {}
        if tags.get("managed-by") != "glorfindel":
            return None
        value = tags.get(self._orig_tag(nic_id)) or tags.get(self._older_orig_tag(nic_id))
        if not value or (value != self._NO_ORIGINAL and self._not_an_original(value)):
            return None
        return value


def _nic_rg_and_name(nic_id: str) -> tuple[str, str]:
    """The resource group and the name of a NIC, from its id (…/resourceGroups/<rg>/…/<name>)."""
    parts = nic_id.rstrip("/").split("/")
    low = [p.lower() for p in parts]
    rg = parts[low.index("resourcegroups") + 1] if "resourcegroups" in low[:-1] else ""
    return rg, parts[-1]


class OriginalConflict(RuntimeError):
    """A quarantine NSG outside our group names the original of a bare NIC (SEC-H): never followed,
    the NIC kept as it is until the operator writes the original on our tag."""
