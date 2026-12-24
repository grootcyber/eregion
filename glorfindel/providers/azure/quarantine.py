"""Glorfindel's quarantine NSG (L4): attached to a NIC for the time of its isolation,
the NIC's own NSG recorded in state and as a tag; its content checked against what it
must hold (moved from actions.py, A1).
"""
from __future__ import annotations

import os

from glorfindel.providers.azure.nsg import _rule_name, _rule_signature
from glorfindel.providers.azure.quarantine_layout import (  # noqa: F401 — QPR1: the layout, read through here too
    _opens_quarantine, LEGACY_IN_PRIORITY, legacy_said, QUARANTINE_FORENSIC_PRIORITY, QUARANTINE_FORENSIC_RULE,
    QUARANTINE_IN_PRIORITY, QUARANTINE_OUT_PRIORITY, QUARANTINE_PLATFORM_RULES, QUARANTINE_RULE_IN, QUARANTINE_RULE_OUT,
)
from glorfindel.providers.azure.quarantine_origin import OriginalConflict, OriginMixin
from glorfindel.providers.azure.sdk import _finished, _is_not_found
from glorfindel.response.ids import _parse_nsg_resource_id, _same_id
from glorfindel.response.locks import _quarantine_lock
from glorfindel.response.policy import _ERR_MAX
from glorfindel.response.state import (
    _held_or_unreadable, _quarantine_placements, _recorded_or_unknown, _UNKNOWN,
)


# Lot L4 — Glorfindel's own quarantine NSG, attached to a NIC that has none of its own. Its rules' names and
# priorities: quarantine_layout.py (QPR1, in Azure's range 100-4096).
QUARANTINE_NSG_PREFIX = "nsg-glorfindel-quarantine"
# `_set_nic_nsg(..., expect=BARE_NIC)`: only on a NIC that carries no NSG — never `expect=None`, no condition (R-C16).
BARE_NIC = ""
# The rules fallback can't deny them for one VM: Azure refuses a rule to these service
# tags unless its source is "*" (InvalidDNSExfilSourceTag, measured on the bench
# 2026-10-08, DNS and IMDS alike) — on a shared NSG that would cut every VM behind it.
# The fallback says they stay reachable (fourth review, Q15); only the quarantine NSG,
# attached to the isolated NIC alone, denies them.
# Not on a NIC NSG that looks dedicated either (decision 19/10, docs/azure.md): a "*"
# rule reaches every NIC on that NSG, now or later — a NIC away in quarantine (L24) or one
# attached during the isolation would lose DNS/IMDS. Don't add it.
PLATFORM_OPEN_NOTE = ("DNS et IMDS d'Azure encore joignables : le repli par règles ne peut "
                      "pas les refuser à une seule VM (Azure exige la source « * »)")
# A NIC held by our pairs on an NSG of our quarantine's name without our tag (N1220a, #2104; `quarantine_unowned`
# of `verify_isolation`): its own denies of DNS and IMDS are what closes them there, never judged — said so, in
# these words, by every reader of the check (QUN1, #2120: `glorfindel/isolation_note.py`).
QUARANTINE_UNOWNED = "an NSG named as Glorfindel's quarantine but without its tag managed-by: glorfindel"
QUARANTINE_UNOWNED_NOTE = f"on {QUARANTINE_UNOWNED}, its denies of Azure's DNS and IMDS not judged"   # RET1: shared words


def _is_quarantine_nsg(nsg_id_or_name: str) -> bool:
    name = (nsg_id_or_name or "").rstrip("/").split("/")[-1].lower()
    return name.startswith(QUARANTINE_NSG_PREFIX)


class OriginalUnknown(RuntimeError):
    """The NSG a NIC carried before its quarantine is not known: neither the state nor
    the quarantine NSG's tag says. The NIC stays in quarantine — putting "no NSG" back
    on a guess left NICs without their NSG (fourth review, Q7)."""


class QuarantineMixin(OriginMixin):
    """The quarantine NSG: placement, original NSG, content (part of AzureConnector)."""

    def _quarantine_placement(self, t: dict, default_rg: str, said: list | None = None) -> dict:
        """Put the quarantine NSG on this NIC (JIT); the placement to record.

        A NIC with no NSG gets ours attached (L4). A NIC with its own NSG gets ours IN
        PLACE of it, for the time of the isolation: the customer's NSG and its rules are
        left untouched, and go back on release. Measured on the bench (2026-10-06,
        azurerm 4.81.0): `terraform plan` sees no change and `apply` reverts nothing —
        the NIC resource doesn't hold its NSG, the association only checks that the NIC
        has one. Only a forced replacement of the association, or a Bicep/ARM redeploy
        of the NIC, puts the customer's NSG back (L5 notices). The original is recorded
        in state and, before the swap, as a tag on our NSG — Azure keeps the answer even
        if the local state is lost. `said`: a bare NIC's tag read in the VM's group alone, the config
        unreadable — its line put there once (`_bare_nic_original`), a note of the isolation, never its verdict (RET1)."""
        current = t.get("quarantine")
        # The NIC already carries one of Glorfindel's quarantine NSGs — whichever: a
        # changed `quarantine_rg`, a config unreadable then read again, another region
        # setting. It is a RE-application on THAT NSG. Taken for a first placement, the
        # NIC's "own" NSG read as none, "none" was recorded, the old placement that knew
        # the real original was replaced, and the release left the NIC without its NSG
        # while verify_release said verified (sixth review, S1).
        q = (self._ensure_quarantine_nsg(t.get("location"), default_rg, at=current) if current
             else self._ensure_quarantine_nsg(t.get("location"), default_rg))
        conflict_said = ""                      # another group's original, kept for the release (SEC-H)
        if current:
            # The state knows the original; the tag is the fallback. Neither says →
            # unknown, never recorded as "none" (the placement then carries no
            # original, and the release keeps the NIC in quarantine rather than guess).
            original = _recorded_or_unknown(t["nic_id"])
            if original is _UNKNOWN:
                try:
                    original = self._original_from_tags(q, t["nic_id"])
                except OriginalUnknown:
                    original = _UNKNOWN
            if original is _UNKNOWN:
                # Still unknown: why, as the first isolation met it, stays on the new placement (SEC-H).
                conflict_said = next((str(p["original_conflict"]) for p in _quarantine_placements(t["nic_id"])
                                      if p.get("original_conflict")), "")
        else:
            original = t.get("own_nsg_id") or None
            tag_unread = False
            was_ours, behind, why = self._origin_behind(original or "", t["nic_id"])
            if original is None:
                # A bare NIC may have been in our quarantine before, and left bare by
                # someone else: what was recorded then (state, or our tag) still stands.
                # Re-isolating it recorded "none" over it, and the release then left it
                # with no NSG (seventh review, U2).
                recorded = prior = _recorded_or_unknown(t["nic_id"])
                unread = conflict = False
                if prior is _UNKNOWN or prior is None:
                    try:
                        prior = self._bare_nic_original(t, default_rg, said)[0]     # config unreadable: noted (RET1)
                    except OriginalConflict as exc:
                        # A quarantine NSG of another group names its original (SEC-H): never
                        # followed, nor our "none" kept over it — unknown, our stale tag taken off
                        # (read back): the release keeps the NIC in quarantine and says why.
                        self._forget_original(q, t["nic_id"], strict=True)
                        prior, conflict, conflict_said = _UNKNOWN, True, str(exc)[:_ERR_MAX]
                    except Exception:
                        # Our tag unreadable (a 429): what it says is unknown. Read as
                        # "none", it was written over the tag — a valid original lost
                        # with the state, the NIC released bare (I8F). The state's own
                        # explicit "none" still holds.
                        prior, unread = _UNKNOWN, True
                if prior and prior is not _UNKNOWN:
                    original = prior
                elif conflict:
                    original = _UNKNOWN
                elif unread and recorded is _UNKNOWN:
                    original = _UNKNOWN
                elif unread and recorded is None:
                    # Nor is the state's "none" written over it: another host may have
                    # recorded there the NSG the NIC got since — the release reads it (I8S).
                    tag_unread = True
                elif recorded is _UNKNOWN and prior is _UNKNOWN and _held_or_unreadable(t["nic_id"]):
                    # Our state has it in quarantine, its original unknown (state and
                    # tags lost before a re-isolation), and someone left it bare: the
                    # bare NIC is theirs, not its design. Recorded "none", the release
                    # left it with no NSG and said released — an old isolation still on
                    # its own NSG, and nothing recorded it any more (I8F).
                    original = _UNKNOWN
            if was_ours:
                # Our own quarantine, its tag gone: never the NIC's original (N1224a), what was recorded stands.
                original, conflict_said = behind, why
            # Recorded even when the NIC had no NSG: "none" said explicitly, so a tag
            # that is missing means unknown (Q7), not "put no NSG back". An unknown is
            # left unwritten: the missing tag says it.
            if original is not _UNKNOWN and not tag_unread:
                self._record_original(q, t["nic_id"], original)
            # The swap only happens if the NIC still carries what was read: its return
            # was ignored, and a NIC changed in between was reported isolated (S1).
            if not self._set_nic_nsg(t["nic_id"], q["nsg_id"], expect=t.get("own_nsg_id") or ""):
                raise RuntimeError(f"{t['nic_short']} changed since it was read — quarantine NSG "
                                   "not attached")
            # Read back, as the release does: another host's write right after ours (a
            # pipeline, another watch — our lock is per host) left the NIC elsewhere, and
            # it was reported isolated (A0). Unreadable: the swap was accepted, the
            # verification decides.
            try:
                now = self._nic_nsg_id(t["nic_id"])
            except Exception:
                now = q["nsg_id"]
            if not _same_id(now or "", q["nsg_id"]):
                raise RuntimeError(f"{t['nic_short']} changed right after the swap "
                                   f"({(now or 'no NSG').rsplit('/', 1)[-1]}) — not isolated by quarantine")
        return {
            "nic_id": t["nic_id"], "kind": "quarantine", "scope": "quarantine",
            "nsg_rg": q["nsg_rg"], "nsg_name": q["nsg_name"], "nsg_id": q["nsg_id"],
            **({} if original is _UNKNOWN else {"original_nsg_id": original}),
            **({"original_conflict": conflict_said} if conflict_said and original is _UNKNOWN else {}),
            "shared_nsg": False, "ips": t["private_ips"], "priority": QUARANTINE_IN_PRIORITY,
            "rule_in": QUARANTINE_RULE_IN, "rule_out": QUARANTINE_RULE_OUT,
            "bumped": [], "applied": ["nic-attach"], "shadowed_by": [],
        }

    def _quarantine_tags(self, q: dict) -> dict:
        nsg = self._network.network_security_groups.get(q["nsg_rg"], q["nsg_name"])
        return dict(getattr(nsg, "tags", None) or {})

    def _write_quarantine_tags(self, q: dict, tags: dict) -> None:
        from azure.mgmt.network.models import TagsObject
        self._network.network_security_groups.update_tags(q["nsg_rg"], q["nsg_name"], TagsObject(tags=tags))

    _NO_ORIGINAL = "none"

    def _record_original(self, q: dict, nic_id: str, original_id: str | None) -> None:
        """NIC → its own NSG (or "none"), kept as a tag on our quarantine NSG (not on
        the NIC: a `terraform apply` rewrites the NIC's tags — measured).

        The quarantine NSG is shared by every isolation in the region: the tags are
        rewritten whole, so two isolations at once (N VMs on one rule, the War Room next
        to the watch) erased each other's tag. Read-modify-write under a lock, then read
        back: a tag that didn't land raises, and the NIC is not swapped."""
        key = self._orig_tag(nic_id)
        value = original_id or self._NO_ORIGINAL
        with _quarantine_lock(q["nsg_id"]):
            tags = self._quarantine_tags(q)
            tags[key] = value
            tags.pop(self._older_orig_tag(nic_id), None)      # superseded: never read over ours (SEC-H)
            self._write_quarantine_tags(q, tags)
            if self._quarantine_tags(q).get(key) != value:
                raise RuntimeError(f"original NSG of {nic_id.rsplit('/', 1)[-1]} not recorded "
                                   "on the quarantine NSG (tag overwritten)")

    def _original_from_tags(self, q: dict, nic_id: str) -> str | None:
        """The NIC's original NSG from our tag; None if the tag says the NIC had none.
        A read error RAISES (it used to read as "no original", and the release left the
        NIC with no NSG while verify_release said verified), and so does a MISSING tag
        (OriginalUnknown): written for every NIC since the fourth review (Q7), its
        absence is an unknown — a lost write, a hand edit — not "none"."""
        key = self._orig_tag(nic_id)
        tags = self._quarantine_tags(q)
        # The tag an earlier version wrote (48 bits of the NIC's id), read when ours isn't there (SEC-H).
        value = tags.get(key) or tags.get(self._older_orig_tag(nic_id))
        if not value:
            raise OriginalUnknown(
                f"NSG d'origine de {nic_id.rstrip('/').rsplit('/', 1)[-1]} inconnu : ni l'état local "
                f"ni le tag {key} de {q['nsg_name']} ne le disent. La carte reste en quarantaine — "
                f"poser le tag ({key}=<id du NSG> ou {key}={self._NO_ORIGINAL}) puis relancer la levée.")
        if value == self._NO_ORIGINAL:
            return None
        if why := self._not_an_original(value):
            raise OriginalUnknown(
                f"le tag {key} de {q['nsg_name']} ne nomme pas un NSG d'origine possible ({why}) : la carte "
                f"{nic_id.rstrip('/').rsplit('/', 1)[-1]} reste en quarantaine — corriger le tag "
                f"({key}=<id du NSG> ou {key}={self._NO_ORIGINAL}) puis relancer la levée.")
        return value

    def _forget_original(self, q: dict, nic_id: str, strict: bool = False) -> None:
        """Our tag of this NIC's original taken off. `strict` (SEC-H): read back, and raises when it
        is still there — a stale "none" left would be read as the original."""
        try:
            with _quarantine_lock(q["nsg_id"]):
                tags = self._quarantine_tags(q)
                if [k for k in self._orig_tags(nic_id) if tags.pop(k, None) is not None]:
                    self._write_quarantine_tags(q, tags)
                    if strict and set(self._quarantine_tags(q)) & self._orig_tags(nic_id):
                        raise RuntimeError(f"tag d'origine de {nic_id.rsplit('/', 1)[-1]} non retiré de {q['nsg_name']}")
        except Exception:
            if strict:
                raise
            # a stale tag is harmless: it is only read for a NIC carrying our NSG

    def _managed_by_glorfindel(self, nsg_id: str) -> bool:
        """A customer NSG whose name happens to start like ours is not ours: a stateless
        release would have detached it (third review, details). Our quarantine NSGs carry
        `managed-by: glorfindel`. Unreadable → treated as ours: the release then needs
        our tags to proceed, and fails safely rather than detach anything."""
        try:
            nsg_rg, nsg_name = _parse_nsg_resource_id(nsg_id)
            tags = getattr(self._network.network_security_groups.get(nsg_rg, nsg_name), "tags", None) or {}
            return tags.get("managed-by") == "glorfindel"
        except Exception:
            return True

    def _unquarantine(self, nic_id: str, q: dict, original: str | None) -> None:
        """Put the NIC's own NSG back (or none), only if it still carries OURS, then read
        the NIC back: release is done when the ORIGINAL is on it, not when ours is gone
        (verify_release only checks the latter). An original gone says how to get out."""
        try:
            changed = self._set_nic_nsg(nic_id, original, expect=q["nsg_id"])
        except Exception as exc:
            raise self._original_gone(q, nic_id, original, exc)
        if changed:
            now = self._nic_nsg_id(nic_id)
            if not _same_id(now or "", original or ""):
                raise RuntimeError(
                    f"NSG d'origine non remis sur {nic_id.rsplit('/', 1)[-1]} : la carte porte "
                    f"{(now or 'aucun NSG').rsplit('/', 1)[-1]} au lieu de "
                    f"{(original or 'aucun NSG').rsplit('/', 1)[-1]}")
        self._forget_original(q, nic_id)

    def _put_back_bare(self, nic_id: str, original: str) -> bool:
        """Put `original` back on a NIC read bare (U2) — only while it is still bare (R-C16): written with no
        condition, an NSG another hand put on it since (the customer's IaC) was written over, and the read back
        confirmed ours. True: written. False: an NSG not ours came on it — kept, as when the release finds it
        there (nothing to put back). Ours back, or bare again: nothing written, raised for the caller to say
        (each caller says an original gone, `_original_gone`, as before R-C16)."""
        if self._set_nic_nsg(nic_id, original, expect=BARE_NIC):
            return True
        now = self._nic_nsg_id(nic_id)                 # unreadable: raised, said by the caller
        if now and not _is_quarantine_nsg(now):
            return False
        raise RuntimeError(f"{nic_id.rstrip('/').rsplit('/', 1)[-1]} changed since it was read (bare then, now "
                           f"{(now or 'no NSG').rsplit('/', 1)[-1]}): nothing written, run it again")

    # ── L4: Glorfindel's quarantine NSG ─────────────────────────────────────────

    def _quarantine_settings(self) -> tuple[bool, str]:
        """(enabled, resource group) from glorfindel-config.yaml `isolation:` — enabled
        by default; GLORFINDEL_QUARANTINE_NSG=0 turns it off."""
        if os.environ.get("GLORFINDEL_QUARANTINE_NSG", "").strip() in ("0", "false", "no"):
            return False, ""
        # An unreadable config RAISES (ConfigError): the defaults used to stand in for
        # it — another quarantine group, `quarantine_nsg: false` ignored — and a
        # re-isolation then recorded "no NSG" as the NIC's original (sixth review, S1).
        from glorfindel.config import load_glorfindel_config
        iso = load_glorfindel_config().isolation
        return bool(iso.quarantine_nsg), iso.quarantine_rg or ""

    def _ensure_quarantine_nsg(self, location: str, default_rg: str, at: dict | None = None) -> dict:
        """Get or create Glorfindel's quarantine NSG for this region: deny-all in (130)
        and out (100), deny to Azure's DNS and IMDS (not filtered otherwise), and the
        operator's forensic sources allowed in (`isolation.forensic_sources`, 120), placed
        before the deny (QPR1: quarantine_layout.py). One per region (a NIC only takes an NSG
        of its own region and subscription), created on first need; an older one gets the
        missing rules — one laid out before QPR1 is rewritten in place, by the same names."""
        from azure.mgmt.network.models import NetworkSecurityGroup
        if at:                                  # the quarantine NSG a NIC already carries
            q_rg, name = at["nsg_rg"], at["nsg_name"]
        else:
            _, cfg_rg = self._quarantine_settings()
            q_rg = cfg_rg or default_rg
            name = f"{QUARANTINE_NSG_PREFIX}-{(location or 'unknown').lower()}"
        wanted = self._quarantine_wanted()
        # One creator at a time (Q7): two isolations in the region both read "not found"
        # and both created it — the second creation rewrote the tags, erasing the
        # original NSG the first had just recorded.
        with _quarantine_lock(f"{q_rg}/{name}"):
            try:
                nsg = self._network.network_security_groups.get(q_rg, name)
            except Exception as exc:
                if not _is_not_found(exc):
                    raise
                nsg = _finished(self._network.network_security_groups.begin_create_or_update(q_rg, name, NetworkSecurityGroup(
                    location=location,
                    tags={"managed-by": "glorfindel", "purpose": "incident-quarantine"},
                    security_rules=list(wanted.values()),
                )), f"NSG {name}")
        # Never adopt an NSG that only has our name (Q6): our rules would land in a
        # customer's NSG, and its own rules would be removed below.
        if (getattr(nsg, "tags", None) or {}).get("managed-by") != "glorfindel":
            raise RuntimeError(f"NSG {q_rg}/{name} exists without the managed-by=glorfindel tag — "
                               "not Glorfindel's quarantine NSG, not adopted")
        rules = {_rule_name(r).lower(): r for r in (getattr(nsg, "security_rules", None) or [])}
        # A rule that isn't ours goes only if it could let traffic through before our
        # denies — an allow ahead of them (an allow added by hand, the forensic rule the
        # config no longer wants). A policy's deny (DINE / Modify) is left alone: removed
        # at every isolation, put back by the policy, it read as "removed a second time"
        # (sixth review, S6). Taken off before ours are written (QPR1): an allow at 101-130,
        # behind the deny-all in at 100 of a quarantine laid out before, never passes once
        # that deny moves to 130, nor holds the priority it moves to.
        for low, current in rules.items():
            if low not in {w.lower() for w in wanted} and _opens_quarantine(current):
                _finished(self._network.security_rules.begin_delete(q_rg, name, _rule_name(current)),
                          f"retrait de {_rule_name(current)}")
        for rule_name, rule in wanted.items():
            current = rules.get(rule_name.lower())
            # Missing, or changed — turned into an allow, moved, narrowed (Q6), the
            # forensic sources changed in the config, or laid out before QPR1 (the deny-all
            # in at 100, rewritten at 130 in place): put it back as it must be.
            if current is None or _rule_signature(current) != _rule_signature(rule):
                _finished(self._network.security_rules.begin_create_or_update(q_rg, name, rule_name, rule),
                          f"règle {rule_name}")
        return {"nsg_rg": q_rg, "nsg_name": name, "nsg_id": nsg.id}

    def _quarantine_wanted(self, with_forensic: bool = True, in_priority: int = QUARANTINE_IN_PRIORITY) -> dict:
        """The rules Glorfindel's quarantine NSG carries, by name: deny-all in (130) and
        out (100), deny to Azure's DNS and IMDS (not filtered otherwise), and the validated
        forensic sources allowed in before the deny (120), on their ports only (Q5). Every
        priority from quarantine_layout.py (QPR1); `in_priority`: the layout before it, read."""
        from azure.mgmt.network.models import SecurityRule

        def _deny(rule_name: str, direction: str, priority: int) -> SecurityRule:
            return SecurityRule(
                name=rule_name, priority=priority, direction=direction, access="Deny",
                protocol="*", source_address_prefix="*", destination_address_prefix="*",
                source_port_range="*", destination_port_range="*",
                description="Glorfindel — incident quarantine (attached only while a VM is isolated)",
            )
        wanted = {QUARANTINE_RULE_IN: _deny(QUARANTINE_RULE_IN, "Inbound", in_priority),
                  QUARANTINE_RULE_OUT: _deny(QUARANTINE_RULE_OUT, "Outbound", QUARANTINE_OUT_PRIORITY)}
        for rule_name, priority, tag in QUARANTINE_PLATFORM_RULES:
            wanted[rule_name] = SecurityRule(
                name=rule_name, priority=priority, direction="Outbound", access="Deny",
                protocol="*", source_address_prefix="*", destination_address_prefix=tag,
                source_port_range="*", destination_port_range="*",
                description=f"Glorfindel — quarantine: {tag} is not filtered by a deny-all")
        if not with_forensic:
            return wanted                    # the denies only: they don't depend on the config
        forensic, ports = self._forensic_sources(), self._forensic_ports()
        if forensic and ports:
            wanted[QUARANTINE_FORENSIC_RULE] = SecurityRule(
                name=QUARANTINE_FORENSIC_RULE, priority=QUARANTINE_FORENSIC_PRIORITY, direction="Inbound", access="Allow",
                protocol="Tcp", source_address_prefixes=forensic, destination_address_prefix="*",
                source_port_range="*", destination_port_ranges=[str(p) for p in ports],
                description="Glorfindel — quarantine: investigation access (isolation.forensic_sources)")
        return wanted

    def _quarantine_blocks(self, q: dict, ip: str, cache: dict, t=None, resource_id: str = "") -> str:
        """'blocks' | 'open' | 'unknown': does our quarantine NSG, intact, cut `ip` off
        from the NIC `t` of `resource_id`? It denies everything but the operator's forensic sources —
        and a forensic source this VM's isolation withholds, its deny read on the NSG (ISO10b)."""
        import ipaddress
        try:
            st, _ = self._quarantine_state(q, cache)
            if st != "ok":
                return "unknown" if st == "unknown" else "open"
            addr = ipaddress.ip_address(ip)
            if any(addr in ipaddress.ip_network(s, strict=False) for s in self._forensic_sources()):
                if self._legacy_layout(self._list_rules(cache, q["nsg_rg"], q["nsg_name"])):
                    return "blocks"         # laid out before QPR1: its deny-all in comes first (QPR1)
                return "blocks" if self._withheld_cuts(q, ip, cache, t, resource_id) else "open"
            return "blocks"
        except Exception:
            return "unknown"

    def _quarantine_state(self, q: dict, cache: dict) -> tuple[str, list[str]]:
        """('ok' | 'altered' | 'unknown', what differs) — our quarantine NSG read by its
        content, not by the names of its rules (Q6)."""
        rules = self._list_rules(cache, q["nsg_rg"], q["nsg_name"])
        if rules is None:
            return "unknown", []
        by_name = {_rule_name(r).lower(): r for r in rules}
        from glorfindel.config import ConfigError
        try:
            wanted = self._quarantine_wanted()
            forensic_known = True
        except ConfigError:
            # The forensic allow comes from the config; our denies don't. An emptied
            # quarantine NSG went unseen while the config couldn't be read (seventh
            # review, U4): check the denies, and say the rest is unknown.
            wanted = self._quarantine_wanted(with_forensic=False)
            forensic_known = False
        if legacy := self._legacy_layout(rules):
            # Laid out before QPR1: its deny-all in at 100 comes before everything — the forensic access too,
            # which it never carried (Azure refused it at 90). Intact, the forensic sources cut; said, a note.
            wanted = {**{n: w for n, w in wanted.items() if n != QUARANTINE_FORENSIC_RULE}, QUARANTINE_RULE_IN: legacy}
        diff = [n for n, w in wanted.items()
                if n.lower() not in by_name or _rule_signature(by_name[n.lower()]) != _rule_signature(w)]
        if legacy and not diff:
            legacy_said(q["nsg_name"])
        if not forensic_known and not diff:
            return "unknown", ["config illisible : accès forensique non vérifiable"]
        diff += [_rule_name(r) for low, r in by_name.items()
                 if low not in {w.lower() for w in wanted} and _opens_quarantine(r)]
        return ("altered" if diff else "ok"), diff

    def _legacy_layout(self, rules):
        """Our deny-all in as laid out before QPR1 (at 100, else as ours) among `rules`: it, or None (QPR1)."""
        old = self._quarantine_wanted(with_forensic=False, in_priority=LEGACY_IN_PRIORITY)[QUARANTINE_RULE_IN]
        have = next((r for r in rules or [] if _rule_name(r).lower() == QUARANTINE_RULE_IN.lower()), None)
        return old if have is not None and _rule_signature(have) == _rule_signature(old) else None

    def find_altered_quarantines(self, nsgs: list | None = None) -> list[dict]:
        """Glorfindel's quarantine NSGs as they read now, with the NICs they hold (I1F).
        The reassertion reads each isolation from its state: a NIC whose state was lost
        stays in a quarantine nobody checked — its deny turned to Udp by hand, the VM was
        reachable on TCP again, in silence.

        [{"nsg_id", "nics", "status": "altered" | "ok" | "unknown", "diff"}] — every
        quarantine NSG of the subscription, each read by content as verify_isolation
        reads it (Q6); "unknown" when the configuration can't be read and our denies
        hold (the forensic access can't be checked). An NSG that only has our name is not
        ours. The whole subscription, always: listed in `quarantine_rg` only, an NSG made
        in another group before the setting changed went unseen (I1F, second review).
        Raises if the NSGs can't be listed: none altered is not unknown. `nsgs`: the
        NSGs the watch's pass already listed (shared with the orphan sweep, A3)."""
        if self.dry_run:
            return []
        self._ensure_clients()
        out: list[dict] = []
        for nsg in (self._network.network_security_groups.list_all() if nsgs is None else nsgs):
            nsg_id = getattr(nsg, "id", "") or ""
            if (not _is_quarantine_nsg(nsg_id)
                    or (getattr(nsg, "tags", None) or {}).get("managed-by") != "glorfindel"):
                continue
            out.append(self._quarantine_as_read(nsg))
        return out

    def _quarantine_as_read(self, nsg) -> dict:
        nsg_id = getattr(nsg, "id", "") or ""
        nics = [n.id for n in (getattr(nsg, "network_interfaces", None) or []) if getattr(n, "id", None)]
        q_rg, q_name = _parse_nsg_resource_id(nsg_id)
        cache = {(q_rg, q_name): list(getattr(nsg, "security_rules", None) or [])}
        st, diff = self._quarantine_state({"nsg_rg": q_rg, "nsg_name": q_name}, cache)
        return {"nsg_id": nsg_id, "nics": nics, "status": st, "diff": diff}

    def _forensic_sources(self) -> list[str]:
        """isolation.forensic_sources as validate_forensic_sources keeps them (Q5). An
        unreadable config raises (S1) — no source is guessed."""
        from glorfindel.config import load_glorfindel_config, validate_forensic_sources
        return validate_forensic_sources(load_glorfindel_config().isolation.forensic_sources)[0]

    def _forensic_ports(self) -> list[int]:
        from glorfindel.config import load_glorfindel_config
        return list(load_glorfindel_config().isolation.forensic_ports)
