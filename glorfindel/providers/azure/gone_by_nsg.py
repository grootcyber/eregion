"""The rules a block's check read gone, by NSG (INV3, #1468): `rules_gone`, beside `rules_seen`.

A merged entry names one rule on two NSGs (the subnet's, where the block moved, and its NIC's own). Said gone by
name on one, the other's — intact at the card — turned since read « no worse » by the name, its signature read there
both times, in silence. Each rule a check reads gone — absent, or there and no longer a deny of the IP for its NIC
(`_block_pair_state`) — is noted in its listing cache, by NSG, never by name.
"""
from __future__ import annotations

# Where a check notes each rule it read gone, in its listing cache: never an NSG's key.
_GONE = "rules_gone"


def note_gone(cache: dict, nsg_rg: str, nsg_name: str, names: list[str]) -> None:
    """The rules of a pair a check read gone on this NSG — absent, or altered."""
    cache.setdefault(_GONE, set()).update(f"{nsg_rg}/{nsg_name}/{n}".lower() for n in names)


def with_rules_gone(cache: dict, seen: dict) -> dict:
    """`rules_seen` (a check's), and `rules_gone`: those of them it read gone. Nothing read: nothing."""
    if seen:
        gone = cache.get(_GONE) or set()
        seen["rules_gone"] = sorted(k for k in seen["rules_seen"] if k in gone)
    return seen
