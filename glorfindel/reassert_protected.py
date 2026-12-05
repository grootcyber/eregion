"""ISO9 (#1678, R-B06): a block held whose address became protected since — said on a card, never lifted alone.

The guard at the write (`policy.blockable_ip`, the funnel of every block) judges an address once, when its block is
written. An address put in `never_block` after, or become the client's (a VNet, a public IP the discovery has read
since), stayed blocked without a word. At each pass of the reassertion, under its VM's lock, every block held is
judged again by the same rule (`policy.refuses_block`, on `policy.protection`): glorfindel-config.yaml and the
client's network as the discovery last wrote it (glorfindel/client_network.py) — read once a pass, on disk: no read
nor write at Azure for it.

- **Protected now**: one card `protected_block` (`CARD_TYPE`) on the block's VM, which says the address, why it is
  protected (its range, its layer) and the lift as the CLI takes it — `glorfindel unblock <ip>
  <group>/<vm> --yes`. No button: no decision on a detection, nothing approved — the block holds until a human
  lifts it, Glorfindel never lifts it alone.
- **Once while the fact lasts**: the fact said (its layer and its range) is written on the block's entry (`MARK`),
  after its card: a pass that reads the same fact says nothing; a fact that changes (another range, another layer)
  says its card again, which replaces the one before; an address no longer protected has its mark taken off —
  protected again, said again. A card that can't be written (a full disk) leaves no mark, said in the log: said at the next pass, the
  pass going on with the other blocks.
- **Nothing judged on what can't be read**: glorfindel-config.yaml unreadable — said in the watch's log once a
  pass, no card (the watch says its config elsewhere; nothing is lifted either way), the marks kept as they are.
- **A card of information fails alone**: an error the judgement did not foresee is said in the log
  (`reassert: protected judge failed …`); the pass goes on exactly as without it.
"""
from __future__ import annotations

import logging

logger = logging.getLogger("glorfindel.reassert_protected")

CARD_TYPE = "protected_block"
MARK = "protected_said"


def card_id(rid: str, ip: str) -> str:
    """One card per block: its VM by its whole id, its address."""
    from glorfindel.actions import _rid_hash
    return f"protected-block-{_rid_hash(rid)}-{ip}".lower()


def fact(protection) -> str:
    """What protects the address now, as written on its mark ("" when the guard at the write would block it)."""
    from glorfindel.response.policy import refuses_block
    return f"{protection.layer} {protection.entry}" if refuses_block(protection) else ""


def reason(ip: str, vm: str, rid: str, protection) -> str:
    """The card's text: the address, why it is protected (its range, its layer), the lift. What declares the range
    (`protection.source`) stays out: written in French by the layers, for the French refusals; no English rendering
    of it exists, and the card is in English."""
    from glorfindel.vm_command import group_and_name
    return (f"The block of {ip} on {vm} is held, but {ip} is now a protected address ({protection.entry}, "
            f"{protection.layer}) — the guard at the write would refuse it today. Glorfindel "
            f"never lifts a block alone: `glorfindel unblock {ip} {group_and_name(rid)} --yes` if the block must "
            "go; else it stays, said once while this lasts.")


class Reading:
    """The policy's layers for one pass of the reassertion: glorfindel-config.yaml and the client's network, read
    on the first block judged, once (`judge`)."""

    def __init__(self) -> None:
        self._read: tuple | None = None

    def _layers(self) -> tuple:
        if self._read is None:
            from glorfindel.client_network import load
            from glorfindel.config import load_glorfindel_config
            try:
                self._read = (load_glorfindel_config(), load(), "")
            except Exception as exc:
                why = f"{type(exc).__name__}: {' '.join(str(exc).split())[:200]}"
                logger.warning("blocks held not judged again against the protected addresses: "
                               "glorfindel-config.yaml unreadable (%s)", why)
                self._read = (None, None, why)
        return self._read

    def judge(self, vm: str, rid: str, ip: str, report: list[dict]) -> None:
        """`_judge`, a card of information: an error it did not foresee fails it alone (ISO9, review) — said in the
        log, the pass going on exactly as without it (the blocks after it reasserted, the cards « sautée » settled).
        An OSError stays the caller's: a state not written, said as the pass says it (`unrecorded`)."""
        try:
            self._judge(vm, rid, ip, report)
        except OSError:
            raise
        except Exception as exc:
            logger.warning("reassert: protected judge failed for the block of %s on %s (%s)", ip, vm,
                           f"{type(exc).__name__}: {' '.join(str(exc).split())[:200]}")

    def _judge(self, vm: str, rid: str, ip: str, report: list[dict]) -> None:
        """The block of `ip` on `rid`, read again from its entry (under its VM's lock, the caller's), judged by the
        guard at the write's rule; its card said when its fact changes to protected."""
        from glorfindel.actions import _load_block_entries, _update_block_entry
        from glorfindel.response.policy import exposed_applies, protection
        if not rid or not ip:
            return
        entry = next((e for e in _load_block_entries(rid) if e.get("ip") == ip), None)
        if entry is None:
            return
        cfg, snap, unread = self._layers()
        if unread:
            return
        held = protection(ip, cfg, snap, exposed=exposed_applies(rid))
        now = fact(held)
        if now == (entry.get(MARK) or ""):
            return
        if now:
            said = reason(ip, vm, rid, held)
            try:
                _record(rid, ip, said)
            except Exception as exc:        # a full disk: no mark, said at the next pass; the other blocks judged
                logger.warning("the block of %s on %s, its address protected now (%s): card not written (%s)",
                               ip, vm, now, f"{type(exc).__name__}: {exc}")
                return
            report.append({"kind": "block", "vm": vm, "ip": ip, "outcome": "protected", "detail": said})
        _update_block_entry(rid, ip, **{MARK: now or None})


def _record(rid: str, ip: str, said: str) -> None:
    """The card, replacing the one of an earlier fact still pending (in the same write, L1A)."""
    from glorfindel import escalations
    from glorfindel.vm_command import group_and_name
    sid = card_id(rid, ip)
    replaced = {e["id"]: "Replaced: the protection of its address changed." for e in escalations.pending()
                if e.get("signal_id") == sid and e.get("escalation_type") == CARD_TYPE}
    escalations.record(signal_id=sid, resource_id=rid, action="none", escalation_type=CARD_TYPE, severity="high",
                       source="real", reason=said, action_params={"ip": ip}, replaces=replaced or None,
                       suggested_steps=[f"Lift it by hand: glorfindel unblock {ip} {group_and_name(rid)} --yes",
                                        "Or keep it: Glorfindel says nothing more while its protection stays the same"])
