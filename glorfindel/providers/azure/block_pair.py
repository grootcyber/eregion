"""A block's rule pair read on Azure by content: its state, what is left of it passed by an allow, the rules
its check saw (split out of verify_block.py, ISO4b: its 500 lines, A1 — moved without change).
"""
from __future__ import annotations

import hashlib

from glorfindel.providers.azure.gone_by_nsg import altered_sides, note_gone as _note_gone, with_rules_gone
from glorfindel.providers.azure.nsg import (_bypass_certain, _deny_blocks, _deny_slot, _rule_name, _rule_signature,
                                            _shadowing_rules)


class BlockPairMixin:
    """Reading a block's pair (part of AzureConnector, through VerifyBlockMixin)."""

    def _block_pair_state(self, cache: dict, nsg_rg: str, nsg_name: str, rule: str, ip: str,
                          ips: list[str] | None) -> tuple[str, list[str]]:
        """('present' | 'absent' | 'altered' | 'unknown', rule names concerned) for a
        block's rule pair, read from the NSG's listing by content (S2)."""
        names = [rule, f"{rule}-out"]
        rules = self._list_rules(cache, nsg_rg, nsg_name)
        if rules is None:
            return "unknown", names
        by_name = {_rule_name(r).lower(): r for r in rules}
        found = [by_name.get(n.lower()) for n in names]
        missing = [n for n, r in zip(names, found) if r is None]
        if missing:
            _note_gone(cache, nsg_rg, nsg_name, missing + altered_sides(names, found, ip, ips))   # its other side too
            return "absent", missing
        altered = [n for n, r, d in zip(names, found, ("inbound", "outbound")) if not _deny_blocks(r, d, ip, ips)]
        _note_gone(cache, nsg_rg, nsg_name, altered)
        return ("altered", altered) if altered else ("present", [])

    def _half_bypassed(self, cache: dict, p: dict, ip: str, ips: list[str] | None, port) -> list[dict]:
        """A pair gone or altered: each of its denies still there — a block of `ip`, or
        altered — passed by an allow before it that lets the threat through; [] otherwise
        (L1C, #369). Only a deny that still blocked was read: the inbound one narrowed to
        another port, the allow before it was never read (L1R, #381)."""
        rules = self._list_rules(cache, p["nsg_rg"], p["nsg_name"]) or []
        by_name = {_rule_name(r).lower(): r for r in rules}
        prio = {}
        for direction, name in (("inbound", p["rule"]), ("outbound", f'{p["rule"]}-out')):
            slot = _deny_slot(by_name.get(name.lower()), direction)
            if slot is not None:
                prio[direction] = slot
        found = [{**f, "nsg": f'{p["nsg_rg"]}/{p["nsg_name"]}'} for f in _shadowing_rules(
            rules, prio, inbound_src=[ip], inbound_dst=ips, outbound_src=ips, outbound_dst=[ip], port=port)] if prio else []
        return found if _bypass_certain(found) else []    # a tag's, membership unknown: not said bypassed (ISO4b)


    @staticmethod
    def _rules_seen(cache: dict, entry: dict) -> dict:
        """`rules_seen` (`_rules_read`), and `rules_gone`: those this check read gone, by NSG (INV3, gone_by_nsg.py)."""
        return with_rules_gone(cache, BlockPairMixin._rules_read(cache, entry))

    @staticmethod
    def _rules_read(cache: dict, entry: dict) -> dict:
        """`rules_seen`: each rule the entry names, as this check read it — what it does (its
        signature), None when absent — from the listings already made, no read more; an NSG not
        listed, or unreadable, leaves its rules out. A drift card the operator acknowledged holds
        only while they stay so (L1G, #461): a rule said gone that came back (another VM's
        perimeter wrote the pair), or one aimed at the old address since deleted, read « no
        worse » by the names alone — the change went unsaid."""
        named = [(p.get("nsg_rg"), p.get("nsg_name"), p.get("rule")) for p in entry.get("placements") or []]
        if entry.get("nsg") and entry.get("rule") and "/" in entry["nsg"]:
            named.append((*entry["nsg"].split("/", 1), entry["rule"]))
        seen: dict = {}
        for rg, nsg, rule in named:
            rules = cache.get((rg.lower(), nsg.lower())) if rg and nsg and rule else None   # _list_rules's key
            if rules is None:
                continue
            by_name = {_rule_name(r).lower(): r for r in rules}
            for n in (rule, f"{rule}-out"):
                r = by_name.get(n.lower())
                seen[f"{rg}/{nsg}/{n}".lower()] = None if r is None else hashlib.sha1(
                    repr(_rule_signature(r)).encode()).hexdigest()[:12]
        return {"rules_seen": seen} if seen else {}
