"""The orphan rules (seventh review, U1; A3): a Glorfindel deny left by a NIC that no
longer exists, aimed at an address Azure has handed to another VM since — that VM is cut
off by a rule nobody owns.

Every minute, in the watch's reassertion pass (reassert.py), whatever discovery does:
one card per rule; then the rule is taken off, alone, when the connector found it
removable (it cuts a live VM behind its NSG, nothing says its NIC may still exist, the VM
it cuts is not one Glorfindel isolates or blocks) AND the VM it cuts runs in
`non_disruptive` or `full_auto` — taking off a rule of ours that cuts a VM by mistake
disrupts nothing. In `human_only` the card is all: no write, it says what to run (D-A,
27/10). A rule said is not said again while it stands (orphan_alerts.json): its card
stays, or, acknowledged, stays closed; it closes once the rule is no longer an orphan. Its
card gone from the escalation store altogether (emptied or deleted by the operator), the rule
is said again, once (ISO29) — never on a store that does not read whole; a pass that skips a rule
(busy) leaves it as it stood, its card and what it cut, to the next (ISO31, ISO32). A card says
what the rule cuts — every VM, its NIC —: once that changes (an address passed to another VM or
to nobody, a second VM cut later, the NSG no longer governing the VM), the card is replaced, the
rule said again for what it cuts now (U1O). What comes is said at once; a VM leaving it stays
named until the NIC that held the address proves it left (gone, or read without it) — a partial
NIC listing never lets go of a VM still cut.
"""
from __future__ import annotations

import contextlib
import json
import logging

from glorfindel.orphan_alerts import _SAID, _alerts_path as _alerts_path, _load_alerts, _save_alerts, hold_odd
from glorfindel.providers.interface import provided   # a hook read so: never the interface's default (CTR5)

log = logging.getLogger(__name__)

_LOCK_WAIT_S = 30
_ALONE = ("non_disruptive", "full_auto")


def _configured_mode(autonomy, name: str) -> str:
    """The mode the operator gave the VM. Not the readiness-held one (readiness.py): that
    hold asks whether Glorfindel can isolate and release the VM safely (a backup, its
    NSG reachable) — nothing a rule of ours taken off needs; and a VM that just got a
    deleted VM's address was never checked, so it would always be held. An unreadable
    configuration (autonomy None) is human_only: the card, no write."""
    try:
        return "human_only" if autonomy is None else autonomy.resolve(name)
    except Exception:
        return "human_only"


# ISO29 (R-C09): the rules held back from being said again while the store does not read whole, logged once.
_UNREAD_SAID: set[str] = set()
AGAIN = " Said again: the escalation store no longer holds its card (ISO29)."


def _store_cards() -> tuple[set[str], bool]:
    """The ids of the cards the escalation store holds, pending or resolved, and whether it was read
    whole: a line that is not a card, a card without an id, a read that fails — absence there proves
    nothing. No store at all: emptied, read whole."""
    from glorfindel import escalations
    try:
        if not escalations._STORE.exists():
            return set(), True
        lines = escalations._read_lines()
    except OSError:
        return set(), False
    ids, whole = set(), True
    for line in lines:
        if not line.strip():
            continue
        e = escalations._card_of(line)            # a line that is not a card: said once by the store
        if e is None or not isinstance(e.get("id"), str):
            whole = False
        else:
            ids.add(e["id"])
    return ids, whole


def _gone_from_store(alerts: dict, orphans: list[dict]) -> set[str]:
    """ISO29 (R-C09): the rules said, orphans still, whose card the escalation store no longer holds at
    all — neither pending nor resolved: the operator emptied it, or deleted it. Each is said again, once
    (its new card holds it said). Recognised by the id of the card orphan_alerts.json keeps for the rule,
    never by its words; an id that does not read (not a string) counts as held. A store that does not
    read whole is never « emptied »: nothing is said again on it, the log says so once."""
    keys = {f"orphan-{o['nsg_id']}/{o['rule']}".lower() for o in orphans}
    asked = {k for k in keys if isinstance(alerts.get(k), str) and alerts[k]}
    if not asked:
        return set()
    ids, whole = _store_cards()
    gone = {k for k in asked if alerts[k] not in ids}
    if whole:
        _UNREAD_SAID.clear()
        return gone
    if gone - _UNREAD_SAID:
        log.warning("orphans: the escalation store does not read whole — %d rule(s) said whose card it may "
                    "no longer hold are not said again until it does (ISO29)", len(gone))
        _UNREAD_SAID.update(gone)
    return set()


def _entry(vm: str, h: dict | None = None) -> dict:
    return {"vm": vm.lower(), "nic": (h or {}).get("nic_id") or "", "ip": (h or {}).get("ip") or ""}


def _said_of(o: dict) -> list[dict]:
    """What a card says the rule cuts (U1O review), each with the NIC at the address: every
    VM it cuts (a NIC no VM holds: its NSG); none cut, the VM at its address — `~`, its NSG
    doesn't govern it —, or `~` the NSG when nobody holds it."""
    cut = o.get("cut", o["now_on"])
    if cut:
        return [_entry(h.get("vm_id") or o["nsg_id"], h) for h in cut]
    hit = (o["now_on"] or [None])[0]
    return [_entry("~" + (hit.get("vm_id") or o["nsg_id"]), hit) if hit else _entry("~" + o["nsg_id"])]


def _valid(said) -> list[dict] | None:
    """An entry of `_said` as read back: a list of VMs (names, or entries with their NIC);
    anything else is no entry — compared as before the review (second review, P8)."""
    if not isinstance(said, list) or not said:
        return None
    out = []
    for e in said:
        if isinstance(e, str):
            e = {"vm": e}
        if not (isinstance(e, dict) and isinstance(e.get("vm"), str)
                and all(isinstance(e.get(x, ""), str) for x in ("nic", "ip"))):
            return None
        out.append({"vm": e["vm"].lower(), "nic": e.get("nic", ""), "ip": e.get("ip", "")})
    return out


def _vms(said: list[dict], nsg: str) -> set[str]:
    return {e["vm"].lstrip("~") for e in said} - {nsg.lower()}


def _proven_left(connector, e: dict, o: dict) -> bool:
    """A VM a card named left the rule's addresses — proven by its NIC only (second review):
    gone (404), read without them, or off the VM (the VM deleted, its NIC kept). A NIC the
    listing missed, a 403, a 429 prove nothing. A card said before the review recorded no
    NIC: the VM gone, or its NICs, prove it."""
    vm = e["vm"].lstrip("~")
    try:
        if e.get("nic"):
            check = provided(connector, "nic_left_addresses")
            return check is not None and check(e["nic"], o["ips"], vm) is True
        check = provided(connector, "vm_left_addresses")
        return check is not None and check(vm, o["ips"]) is True
    except Exception:
        return False


def _with_kept(o: dict, kept: list[dict]) -> list[dict]:
    """What the card says the rule cuts: what it cuts now, and every VM it named that left
    unproven — never let go without a proof (second review)."""
    now = _said_of(o)
    return [e for e in now if e["vm"] != "~" + o["nsg_id"].lower()] + kept if kept else now


def _kept_text(kept: list[dict]) -> str:
    return "".join(f" It also cut {_short(e['vm'].lstrip('~'))}"
                   + (f" (NIC {_short(e['nic'])})" if e.get("nic") else "") + ": not read since."
                   for e in kept)


def _moved(o: dict, was: str, said: list[dict]) -> str:
    """Why a card is replaced (U1O): the rule's address passed to another VM, to nobody, or
    the VMs it cuts changed."""
    cut, res = o.get("cut", o["now_on"]), _resource(o)
    vms = _vms(said, o["nsg_id"])
    if not vms:
        return f"Replaced: {o['rule']} aims at an address no NIC carries any more (U1O)."
    if not cut and len(said) == 1:
        return f"Replaced: {o['rule']} aims at the address of {_short(res)}, which this NSG no longer governs (U1O)."
    if was not in vms:
        return f"Replaced: {o['rule']} aims at an address passed since to {_short(res)} (U1O)."
    unread = vms - {(h.get("vm_id") or "").lower() for h in cut}
    named = [_who(h) for h in cut] + [_short(e["vm"]) + (f" (NIC {_short(e['nic'])})" if e["nic"] else "")
                                      for e in said if e["vm"].lstrip("~") in unread]
    return f"Replaced: {o['rule']} now cuts {', '.join(named)} (U1O)."


def _short(ref: str) -> str:
    return (ref or "").rstrip("/").rsplit("/", 1)[-1]


def _who(h: dict) -> str:
    """What a rule cuts, said (U1O): the VM and its NIC — the NIC alone when no VM holds it."""
    vm, nic = _short(h.get("vm_id") or ""), _short(h.get("nic_id") or "")
    return f"{vm} (NIC {nic})" if vm and nic else vm or nic


def _resource(o: dict) -> str:
    """What the card of an orphan rule is about: the VM it cuts (or would), else its NSG."""
    hit = (o.get("cut", o["now_on"]) or o["now_on"] or [None])[0]
    return (hit.get("vm_id") or o["nsg_id"]) if hit else o["nsg_id"]


def _names(text: str, o: dict) -> bool:
    """The card says the turned rule this kept deny waits behind (I5Q) — by the words that
    say it, not a substring: the perimeter's name begins every VM rule of its IP. In either language
    (`OUR_RULE`): the cards filed before, and the provider's words once in English (ENG1c)."""
    return any(f"{our}{o['turned']['rule']} (".lower() in text.lower() for our in OUR_RULE)


# The words that name the turned rule a kept deny waits behind, as glorfindel/providers/azure/turned.py
# writes them on its card (`kept`): French today, English once its lot passes (ENG1n) — read in both.
OUR_RULE = ("notre règle ", "our rule ")


def _put_back(t: dict) -> str:
    from glorfindel.actions import _parse_nsg_resource_id
    rg, name = _parse_nsg_resource_id(t["nsg_id"])
    return (f"Set {t['rule']} back to deny: az network nsg rule update -g {rg} --nsg-name {name} "
            f"-n {t['rule']} --access Deny")


def _remove(connector, orphan: dict, victims: list[str]) -> dict:
    """Under the lock of each VM it cuts: an isolation or a release of that VM runs
    first, and remove_orphan_rule reads the state again after it."""
    from glorfindel.actions import _vm_lock
    try:
        with contextlib.ExitStack() as stack:
            for vm in sorted(set(victims)):
                stack.enter_context(_vm_lock(vm, timeout=_LOCK_WAIT_S))
            out = connector.remove_orphan_rule(orphan)
    except TimeoutError as exc:
        return {"removed": False, "why": f"write in progress ({exc}): at the next pass", "busy": True}
    except Exception as exc:
        return {"removed": False, "why": str(exc)}
    return out if isinstance(out, dict) else {"removed": False, "why": str(out)}


def sweep_orphan_rules(connector, autonomy=None, report: list | None = None, nsgs=None) -> list[dict]:
    """One pass over the orphan rules. `nsgs`: the NSGs the watch's pass already listed.
    Never raises; returns `report`, with one record per rule taken off or said. Then, on the
    same listing, an older version's fixed-name isolation on an NSG that governs nothing — said,
    never taken off (ORPH2, glorfindel/dormant_isolations.py)."""
    from glorfindel.dormant_isolations import say_dormant_isolations
    report = report if report is not None else []
    _orphan_pass(connector, autonomy, report, nsgs)
    return say_dormant_isolations(connector, report, nsgs)


def _orphan_pass(connector, autonomy, report: list, nsgs) -> list[dict]:
    find = provided(connector, "find_orphan_rules")
    if find is None or getattr(connector, "dry_run", False) is True:
        return report
    try:
        orphans = find(nsgs=nsgs) if nsgs is not None else find()
    except Exception as exc:                  # unread: every card stays as it is
        log.warning("orphans: not checked (%s)", exc)
        return report
    if not isinstance(orphans, list):
        return report
    try:
        _sweep(connector, autonomy, orphans, report)
    except Exception as exc:
        log.warning("orphans: pass failed (%s)", exc)
    return report


def _sweep(connector, autonomy, orphans: list[dict], report: list) -> None:
    from glorfindel import escalations
    from glorfindel.actions import _parse_nsg_resource_id

    can_write = getattr(connector, "read_only", False) is False
    alerts = _load_alerts()
    before = json.dumps(alerts, sort_keys=True)
    cut_said = alerts.pop(_SAID, None)
    cut_said = cut_said if isinstance(cut_said, dict) else {}
    odd = hold_odd(alerts)                    # ISO31: an id of another shape held as said (None), the log once
    current: set[str] = set()
    # ISO29: a card gone from the store is no card said — the rule is said again below, what it cut kept
    # (`cut_said`: a VM that left unproven stays named). ISO31: put back if the pass skips the rule (busy).
    again = {k: alerts.pop(k) for k in _gone_from_store(alerts, orphans)}
    start, skipped, closed = {**alerts, **again}, set(), set()     # ISO32: a rule skipped (busy) as it stood

    def _pending(card: str) -> bool:                # an id held that does not read: never a card (ISO31)
        return isinstance(card, str) and any(e.get("id") == card for e in escalations.pending())

    # U1O: a card is about the VM the rule cut when it was said (the store merges by VM).
    # The address it aims at may pass to another VM since — its holder's IP changed, or
    # the holder deleted, and Azure hands the address to the next NIC: the card then says
    # a VM is cut that no longer is, and the one cut now is named by none. Replaced: a
    # pending card closed and every rule it spoke for said again; an acknowledged one stays
    # closed — it was about the other VM —, the rule said again for the one it cuts now.
    # Compared: every VM the card said the rule cuts (`cut_said`) — a second VM given another
    # of its addresses later is said too (the review). A VM leaving it with no other in its
    # place needs a proof: the listing may have left its NIC out, the card is then right.
    # Second review: a VM that left unproven stays named (`kept`), whatever came in its place
    # — what comes is said at once, what leaves only on a proof by its NIC.
    about = {e["id"]: (e.get("resource_id") or "").lower() for e in escalations.all_escalations()
             if isinstance(e.get("id"), str)}
    kept: dict[str, list[dict]] = {}
    # L1A (#480): a card replaced is closed in the write of the card that replaces it — one of
    # the rules it spoke for said again, or a card of its VM, which the store would fold into
    # it —, never before: closed first, that write refused (a full disk), no card said the
    # rule. Card → (its note, the rules it spoke for); those no card replaced close at the end.
    replaced: dict[str, tuple[str, set[str]]] = {}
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
    orphans = sorted(orphans, key=lambda o: not o.get("turned"))

    for o in orphans:
        sid = f"orphan-{o['nsg_id']}/{o['rule']}"
        k = sid.lower()
        current.add(k)
        nsg_rg, nsg_name = _parse_nsg_resource_id(o["nsg_id"])
        # `cut`: the holders this NSG governs now. A connector that doesn't say counts
        # every holder as cut.
        cut = o.get("cut", o["now_on"])
        hit = (cut or o["now_on"] or [None])[0]
        # Narrowed (U1G): the mode is that of the VMs it frees — a VM Glorfindel holds
        # keeps its addresses, nothing of it changes; every VM it cuts is locked still.
        narrow = o.get("narrow") or []
        freed = [h for h in cut if (h.get("ip") or "") not in narrow] if narrow else cut
        locked = [_short(h.get("vm_id") or h.get("nic_id") or "") for h in cut]
        victims = [_short(h.get("vm_id") or h.get("nic_id") or "") for h in freed]
        modes = {v: _configured_mode(autonomy, v) for v in victims}
        alone = (can_write and o.get("removable") is True and bool(modes)
                 and all(m in _ALONE for m in modes.values()))
        delete = f"az network nsg rule delete -g {nsg_rg} --nsg-name {nsg_name} -n {o['rule']}"
        if narrow:
            delete = (f"az network nsg rule update -g {nsg_rg} --nsg-name {nsg_name} -n {o['rule']} "
                      f"--{o.get('side') or 'destination'}-address-prefixes {' '.join(narrow)}")
        out: dict = {}
        note = ""
        if alone:
            out = _remove(connector, o, locked)
            if out.get("busy"):                   # a write on that VM: the next pass — said again then (ISO31)
                alerts.update({k: start[k]} if k in start else {})       # its card, what it cut, kept (ISO32)
                skipped.add(k)
                continue
            if out.get("narrowed") is True:
                out = {**out, "removed": True}    # for the VMs it freed: as taken off
            if out.get("removed") is True:
                card = alerts.pop(k, None)
                note = (f"Rule {o['rule']} narrowed by Glorfindel to {', '.join(narrow)}: "
                        f"{', '.join(_who(h) for h in freed)} freed; {o.get('held') or ''} (U1G)."
                        if narrow else f"Rule {o['rule']} removed by Glorfindel (A3).")
                if card and _pending(card) and card not in alerts.values():   # shared: still said (I5Q)
                    escalations.resolve(card, note=note)
                    report.append({"kind": "orphan", "vm": victims[0], "outcome": "removed", "detail": note})
                    continue
        if k in alerts:
            continue                              # said: its card pending, or acknowledged
        if hit:
            reason = (f"Rule {o['rule']} ({nsg_name}): left by a NIC that no longer exists, it "
                      f"aims at {hit['ip']} — the address of {_who(hit)} today, "
                      + ("which is therefore cut off." if cut else
                         "which this NSG does not govern: cut off if it goes behind it."))
            reason += "".join(f" It also cuts {h['ip']}, the address of {_who(h)}." for h in cut[1:])
        else:
            reason = (f"Rule {o['rule']} ({nsg_name}): left by a NIC that no longer exists "
                      f"(aims at {', '.join(o['ips']) or '*'}). No NIC carries this address today.")
        reason += _kept_text(kept.get(k, []))
        steps = [delete]
        mates = group.get(_resource(o).lower(), []) if o.get("turned") else []
        if mates:
            steps = list(dict.fromkeys(_put_back(g["turned"]) for g in mates)) + [
                f"Only then does the watch remove {', '.join(g['rule'] for g in mates)} at its next "
                "pass (mode non_disruptive) — never before: the VM would be open."]
        if out.get("removed") is True:
            reason += (f" Glorfindel narrowed it to {', '.join(narrow)}: {o.get('held') or ''}."
                       if narrow else " Glorfindel removed it.")
        elif out:
            reason += f" Glorfindel could not remove it: {out.get('why') or 'failed'}."
        elif o.get("removable") is not True:
            reason += f" Kept: {o.get('kept') or 'not removable'}."
            reason += "".join(f" Kept too, {g['rule']}: {g['kept']}." for g in mates if g is not o)
        elif not can_write:
            reason += " Read-only rights: Glorfindel does not remove it."
        else:
            held = ", ".join(f"{v} ({m})" for v, m in modes.items() if m not in _ALONE)
            if narrow:
                reason += (f" Mode {held}: Glorfindel does not narrow it alone — narrow it to "
                           f"{', '.join(narrow)} (`{delete}`), never remove it whole: "
                           f"{o.get('held') or ''}; or give the VM the mode non_disruptive: the watch "
                           "then narrows it at its next pass (U1G).")
            else:
                reason += (f" Mode {held}: Glorfindel does not remove it alone — remove it "
                           f"(`{delete}`), or give the VM the mode non_disruptive: the watch then "
                           "removes it at its next pass.")
            steps.append(f"Or give {victims[0]} the mode non_disruptive (autonomy.assets of "
                         "glorfindel-config.yaml, or the console): the watch "
                         + ("narrows it alone." if narrow else "removes the rule alone."))
        if k in again and out.get("removed") is not True:      # never on a card closed at once (ISO31)
            reason += AGAIN
        takes = {c: note for c, (note, spoke) in replaced.items()
                 if k in spoke or about.get(c) == _resource(o).lower()}
        card = escalations.record(
            signal_id=sid,
            resource_id=_resource(o),
            action="remove_orphan_rule",
            escalation_type="orphan_rule",
            reason=reason,
            suggested_steps=steps,
            severity="high" if cut else "medium",
            replaces=takes,
        )
        for c in takes:
            del replaced[c]                       # closed in that write
        closed.update(takes)
        if out.get("removed") is True:
            # A card of another rule of that VM, still pending, took this one in (the
            # store merges by VM): it stays open for that rule.
            if card not in alerts.values():
                escalations.resolve(card, note=note)       # « réduite » when narrowed (U1G)
            report.append({"kind": "orphan", "vm": victims[0], "outcome": "removed", "detail": reason})
            continue
        if out:
            log.warning("orphans: rule %s not removed (%s)", o["rule"], out.get("why"))
        alerts[k] = card
        cut_said[k] = _with_kept(o, kept.get(k, []))
        report.append({"kind": "orphan", "vm": victims[0] if victims else nsg_name,
                       "outcome": "failed" if out else "escalated", "detail": reason})
    for c, (note, spoke) in replaced.items():       # replaced by no card of this pass, held by no rule skipped
        if not spoke & skipped and _pending(c):
            escalations.resolve(c, note=note)
    for k in [k for k in skipped if alerts.get(k) in closed]:
        del alerts[k]                               # its card closed in another's write: said at the next (ISO32)
    # A rule said that is no longer an orphan (gone, or its NIC is back): its card closes.
    # The store merges the cards of one VM: a card another standing rule shares stays.
    for k in [k for k in alerts if k not in current]:
        card = alerts.pop(k)
        if card not in alerts.values() and _pending(card):
            escalations.resolve(card, note="The rule is no longer an orphan (removed, or its NIC came back).")
    cuts = {k: v for k, v in cut_said.items() if k in alerts or k in skipped}
    doc = {**alerts, **({_SAID: cuts} if cuts else {})}
    doc.update({k: v for k, v in odd.items() if k in doc and doc[k] is None})     # written back as read (ISO31)
    if json.dumps(doc, sort_keys=True) != before:
        _save_alerts(doc)
