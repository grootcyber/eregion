"""The cards of the orphan sweep (orphans.py) its pass replaces, cut out of `_sweep` (ISO33): U1O — the
address a rule aims at passed to another VM, or the VMs it cuts changed — and I5Q — a deny kept behind one of
our rules turned into an allow, said with that rule. Each a function a test calls alone: the pass hands it
what they share (`alerts`, `cut_said`, the cards' VMs `about`, `kept`, `replaced`) and takes back what it
returns; no global. They write no card and nothing to Azure. They update `alerts`, `cut_said`, `replaced` and
`report`, and write to the log. They identify which cards to replace and which rules to say again.
The pass closes a replaced card in the same write as its replacement (L1A).
"""
from __future__ import annotations

import logging

from glorfindel import escalations
from glorfindel.orphans import (_entry, _moved, _names, _pending, _proven_left, _resource, _said_of, _short,
                                _valid, _vms, _with_kept)

log = logging.getLogger("glorfindel.orphans")      # the sweep's: the tests and the operator read it by that name


def unproven_left(connector, orphans: list[dict], alerts: dict, cut_said: dict, about: dict,
                  report: list) -> dict[str, list[dict]]:
    """U1O, second review: every VM a card named that left the rule's addresses with no proof by its NIC
    (the listing may have left it out), by the key of the rule: it stays named, whatever came in its place.
    Said in `report` and the log; `connector` is read for the proof alone (`_proven_left`)."""
    kept: dict[str, list[dict]] = {}
    for o in orphans:
        k = f"orphan-{o['nsg_id']}/{o['rule']}".lower()
        card = alerts.get(k)
        was = _valid(cut_said.get(k))
        if was is None and card in about and about[card] != _resource(o).lower():
            was = [_entry(about[card])]        # said before the review: by the card's VM alone
        if was is None:
            continue
        left = _vms(was, o["nsg_id"]) - _vms(_said_of(o), o["nsg_id"])
        unread = {v for v in left if not all(_proven_left(connector, e, o) for e in was
                                             if e["vm"].lstrip("~") == v)}
        if unread:
            kept[k] = [e for e in was if e["vm"].lstrip("~") in unread]
            gone = ", ".join(sorted(_short(v) for v in unread))
            log.warning("orphans: %s — %s missing from the NIC listing, unproven gone: still named",
                        o["rule"], gone)
            report.append({"kind": "orphan", "vm": gone, "outcome": "unread", "detail": (
                f"Rule {o['rule']}: {gone} stays named — the NIC listing no longer shows it at "
                "this address, and its NIC does not prove it left it (read rights?).")})
    return kept


def replace_moved(orphans: list[dict], alerts: dict, cut_said: dict, about: dict,
                  kept: dict[str, list[dict]]) -> dict[str, tuple[str, set[str]]]:
    """U1O: the cards to replace, the VMs their rule cuts changed. Takes off `alerts` every rule they spoke
    for (said again by the pass), and records in `cut_said` what each card still right says the rule cuts.

    U1O: a card is about the VM the rule cut when it was said (the store merges by VM).
    The address it aims at may pass to another VM since — its holder's IP changed, or
    the holder deleted, and Azure hands the address to the next NIC: the card then says
    a VM is cut that no longer is, and the one cut now is named by none. Replaced: a
    pending card closed and every rule it spoke for said again; an acknowledged one stays
    closed — it was about the other VM —, the rule said again for the one it cuts now.
    Compared: every VM the card said the rule cuts (`cut_said`) — a second VM given another
    of its addresses later is said too (the review). A VM leaving it with no other in its
    place needs a proof: the listing may have left its NIC out, the card is then right.
    Second review: a VM that left unproven stays named (`kept`), whatever came in its place
    — what comes is said at once, what leaves only on a proof by its NIC.

    L1A (#480): a card replaced is closed in the write of the card that replaces it — one of
    the rules it spoke for said again, or a card of its VM, which the store would fold into
    it —, never before: closed first, that write refused (a full disk), no card said the
    rule. Card → (its note, the rules it spoke for); those no card replaced close at the end.
    """
    replaced: dict[str, tuple[str, set[str]]] = {}
    for o in orphans:
        k = f"orphan-{o['nsg_id']}/{o['rule']}".lower()
        card = alerts.get(k)
        if card not in about:
            continue
        now = _with_kept(o, kept.get(k, []))
        was = _valid(cut_said.get(k))
        if was is None:
            if about[card] == _resource(o).lower():
                cut_said[k] = now
                continue
            was = [_entry(about[card])]
        if {e["vm"] for e in was} == {e["vm"] for e in now}:
            cut_said[k] = now
            continue
        spoke_for = [k]
        if _pending(card):
            spoke_for = [x for x, c in alerts.items() if c == card]
            replaced[card] = (_moved(o, about[card], now), set(spoke_for))
        for x in spoke_for:
            del alerts[x]
    return replaced


def replace_unnamed(orphans: list[dict], alerts: dict,
                    replaced: dict[str, tuple[str, set[str]]]) -> dict[str, list[dict]]:
    """I5Q: the cards of a VM's kept denies that do not name every turned rule they wait behind, added to
    `replaced` (a card already there keeps its note) and every rule they spoke for taken off `alerts`.
    Returns the kept denies of each VM, by the VM their card is about: the pass names them all on it."""
    # I5Q: a deny kept behind one of our rules turned into an allow is said with that rule,
    # never with its delete alone. The store merges the cards of a VM (its first reason
    # stays): the card of the VM's kept denies names every turned rule they wait behind.
    # A card said before — in human_only, before the turn, or for another rule of the VM —
    # that doesn't name them all is replaced: closed, and every rule it spoke for said
    # again below, the kept ones first.
    group: dict[str, list[dict]] = {}
    for o in orphans:
        if o.get("turned"):
            group.setdefault(_resource(o).lower(), []).append(o)
    # A kept deny not said yet merges into the VM's pending card too (the store keeps its
    # first reason): that card is read as well (the second review of I5Q).
    said = {e.get("id"): (e.get("reason") or "").lower() for e in escalations.all_escalations()}
    pending_of: dict[str, set] = {}
    for e in escalations.pending():
        if e.get("action") == "remove_orphan_rule":
            pending_of.setdefault((e.get("resource_id") or "").lower(), set()).add(e.get("id"))
    for o in orphans:
        if not o.get("turned"):
            continue
        res = _resource(o).lower()
        for card in ({alerts.get(f"orphan-{o['nsg_id']}/{o['rule']}".lower())} | pending_of.get(res, set())) - {None}:
            if not all(_names(said.get(card, ""), g) for g in group[res]):
                spoke = {k for k, c in alerts.items() if c == card}
                if _pending(card) and card not in replaced:
                    replaced[card] = (f"Replaced: {o['rule']} is kept behind "
                                      f"{o['turned']['rule']}, turned into an allow (I5Q).", spoke)
                for k in spoke:
                    del alerts[k]
    return group
