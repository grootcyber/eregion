"""What a block card of the reassertion says, from Azure's reading (out of reassert.py, I3P):
what is gone, and NIC by NIC what still holds — the perimeter included — what is open,
and what couldn't be read.
"""
from __future__ import annotations


def behind_a_group(v: dict) -> str:
    """The sentence the « uncovered » card adds for the NICs whose own perimeter rule an allow of an application
    security group precedes (`perimeter_group`, N1228b): the allow and the group by name. "" for any other check."""
    group = v.get("perimeter_group") or {}
    return (f" Whether the IP reaches {', '.join(sorted(group))} is not known: "
            + "; ".join(dict.fromkeys(group[n] for n in sorted(group))) + ".") if group else ""


def _block_drift(ip: str, vm: str, v: dict, again: bool = False, said: bool = False, partial: bool = False) -> str:
    """What a block's verification says is gone, and what still holds (RB1). Never « n'est
    plus bloquée » of an IP our perimeter (or the quarantine) still cuts off, nor of a NIC
    whose perimeter couldn't be read: that is said as unknown. `said`: the tail of a card
    whose head is already written (after a re-application); `partial`: no write of it failed, the
    provider said one partial (RW2, #555) — never « une écriture a échoué ».

    No NIC open nor unknown (I3P, #366): the IP is not said « plus bloquée » of the whole VM —
    where the perimeter holds, it « reste bloquée » (its own rules gone or passed by an
    allow, said beside it); NICs that couldn't be read — or whose own rules couldn't — it is
    not known, by name."""
    gone = [str(n) for n in (v.get("missing_rules") or v.get("held_missing") or [])]
    names = f" ({', '.join(gone)})" if gone else ""
    held, open_, unsure = (v.get("held_by_perimeter") or [], v.get("open_nics") or [],
                           v.get("perimeter_unread") or [])
    group = v.get("perimeter_group") or {}       # of `unsure`, those read, an allow of a group before (N1228b)
    behind = "; ".join(dict.fromkeys(group[n] for n in unsure if n in group))
    unknown = v.get("nics_unknown") or []        # their own rules unread: never left unsaid (I3P, review)
    by = f" by the perimeter rule {v.get('perimeter_rule')}" if held else ""
    twice = " a second time" if again else ""
    if v.get("verified") is True:
        where = f" on {', '.join(held)}{by}" if held else ""
        # Its perimeter pair among what is gone (I3W, #778): the VM held by its own block — « reste
        # bloquée » said of it, never of the subnet the pair was to cut off; the way lost, and where
        # (its NSG: another perimeter may hold a NIC by a rule of the same name, I3W's review).
        where += (f"{'' if held else f' on {vm}'}; on the other VMs behind {v.get('perimeter_nsg') or 'its NSG'}"
                  f", the perimeter rule no longer holds{_way(v['perimeter_gone'])}"
                  ) if v.get("perimeter_gone") else ""
        if said:
            return (f"the IP stays blocked{where}, but still missing{names}." if gone else
                    "Azure reads it back whole, but the provider said it was partial: check it." if partial else
                    "Azure reads it back whole, but a write failed: check it.")
        return f"The block of {ip} on {vm} is gone from Azure in part{twice}{names} — the IP stays blocked{where}."
    if v.get("verified") is None or (v.get("shadowed_by") and not gone):
        what = ("bypassed: an allow rule of a third party passes before (a card of its own)"
                if v.get("shadowed_by") else f"not checkable ({v.get('error') or 'unreadable'})")
        return (what + ".") if said else f"The block of {ip} on {vm} is gone from Azure{twice} — {what}."
    head = "" if said else f"The block of {ip} on {vm} is gone from Azure{twice}{names} — "
    if open_:
        tail = f"the IP is no longer blocked on {', '.join(open_)}"
    elif unsure or unknown:
        tail = f"whether the IP is still blocked is not known on {', '.join(unsure + unknown)}"
        tail += f" ({behind})" if behind else ""
        unsure, unknown = [], []
    elif held:
        tail = f"the IP stays blocked on {', '.join(held)}{by}" + (
            ", its own rules bypassed (a card of its own)" if v.get("shadowed_by") else "")
        held = []
    elif v.get("nics_unread"):
        tail = f"whether the IP is still blocked is not known: NICs unreadable ({v['nics_unread']})"
    else:
        tail = "the IP is no longer blocked"
    tail += f"; it still is on {', '.join(held)}{by}" if held else ""
    blind, by_group = [n for n in unsure if n not in group], [n for n in unsure if n in group]
    tail += (f"; on {', '.join(blind)}, its block no longer holds and the perimeter rule could not be read"
             if blind else "")
    tail += (f"; on {', '.join(by_group)}, its block no longer holds and whether the perimeter rule does is not known "
             f"({behind})" if by_group else "")
    tail += f"; on {', '.join(unknown)}, its rules could not be read" if unknown else ""
    return head + tail + (f"{names}." if said else ".")


def _way(names) -> str:
    """The way a perimeter pair no longer holds, by its rules gone (I3W's review): its rule alone,
    « en entrée » ; its `-out` alone, « en sortie » ; both, nothing — never half said as the whole."""
    out = {str(n).lower().endswith("-out") for n in names or []}
    return "" if out == {True, False} else " outbound" if out == {True} else " inbound"


def _situation(v: dict) -> dict:
    """What a block card said (RB1, 4th review): the rules gone, the NICs still held, open,
    unknown, whether the IP stayed blocked — kept in the entry to tell a worse one. And the rules
    read gone, by NSG (`gone_at`, INV3), when the check says them (`rules_gone`)."""
    said = {"gone": sorted({str(n) for n in (v.get("missing_rules") or []) + (v.get("held_missing") or [])}),
            "held": sorted(v.get("held_by_perimeter") or []), "open": sorted(v.get("open_nics") or []),
            "unsure": sorted((v.get("perimeter_unread") or []) + (v.get("nics_unknown") or [])),
            "blocked": v.get("verified") is True, "rules": dict(v.get("rules_seen") or {})}
    return {**said, "gone_at": sorted(v["rules_gone"])} if v.get("rules_gone") is not None else said


def _read_both(said: dict, now: dict) -> list[tuple]:
    """(as the card's check read it, as now) for each rule both checks read: its signature, None
    when absent (`rules_seen`, L1G). No record — an older entry, a provider that doesn't say: none."""
    before, after = said.get("rules") or {}, now.get("rules") or {}
    return [(before[k], after[k]) for k in sorted(before.keys() & after.keys())]


def _worse(said, now: dict) -> bool:
    """Worse than what the card said: blocked no more, a rule more gone, a NIC more open or
    unknown. Better or the same: nothing said again. No record (an older entry): as before.
    A rule more gone by what Azure holds, not by its name alone (L1G, #461): one the card read
    there — turned, or aimed at an address its NIC no longer has, and named « gone » for it — now
    deleted; said gone by name both times, its deletion went unsaid. And a rule more gone on its own
    NSG (`gone_at`, INV3, #1468): a merged entry names one rule on two NSGs; the card said it gone on
    one, the other's — intact then — turned since read « no worse » by the name, in silence."""
    if not isinstance(said, dict):
        return False
    return bool((said.get("blocked") and not now["blocked"])
                or set(now["gone"]) - set(said.get("gone") or [])
                or set(now["open"]) - set(said.get("open") or [])
                or set(now["unsure"]) - set(said.get("unsure") or []) - set(said.get("open") or [])
                or ("gone_at" in said and set(now.get("gone_at") or []) - set(said["gone_at"]))
                or any(was is not None and is_ is None for was, is_ in _read_both(said, now)))


def _pair_keys(b: dict) -> set[str]:
    """The keys (`rules_seen`) of the entry's perimeter pair — the one rule pair another entry writes
    too: one per IP and subnet, every entry of that IP and subnet names it. None for a VM block
    (`scoped` not False), nor for an entry that doesn't say where its pair is."""
    if b.get("scoped") is not False or not b.get("rule") or "/" not in (b.get("nsg") or ""):
        return set()
    return {f"{b['nsg']}/{b['rule']}{x}".lower() for x in ("", "-out")}


def _back(said, now: dict, pair: set[str] = frozenset()) -> bool:
    """A rule the card's check read absent is on Azure again (L1G): someone wrote it under our
    name since — Glorfindel itself, mostly: one VM's perimeter block writes the pair every entry
    of that IP and subnet names. And a rule of the perimeter pair (`pair`, its keys) the card said
    gone though it read it there — turned —, holding now in another form (L1H, #483): another
    entry's perimeter block wrote the pair over the turned one, the card had read it on Azure, and
    presence alone read nothing back. A VM's own rules are written by its own block alone, which
    ends the episode on its own (L1Q): turned, then set right in place, still nothing (RB1)."""
    if not isinstance(said, dict):
        return False
    before, after = said.get("rules") or {}, now.get("rules") or {}
    gone_then = {str(n).lower() for n in said.get("gone") or []}
    gone_now = {str(n).lower() for n in now.get("gone") or []}
    for k in sorted(before.keys() & after.keys()):
        was, is_ = before[k], after[k]
        if was is None and is_ is not None:
            return True
        # The pair's rules are judged by what they do alone (no address of a NIC): said gone while
        # read there, holding now, it was written again in another form.
        # Read the same then and now, it was never written again: what tells « gone » from « holds »
        # changed beside it, not the rule (L1W, L1H's review).
        if k in pair and k.rsplit("/", 1)[-1] in gone_then - gone_now and was != is_:
            return True
    return False


def _acknowledged_card(sid: str) -> dict | None:
    """The latest card of this alert (`sid`, exact), when the operator closed it — Glorfindel's own
    closures carry a note."""
    from glorfindel.reassert_cards import _history, same_sid
    last = next((e for e in reversed(_history()) if same_sid(e.get("signal_id"), sid)), None)
    return last if last is not None and last.get("status") == "resolved" and not last.get("resolution") else None


def _acknowledged(sid: str) -> bool:
    """The latest card of this alert (`sid`, exact) was closed by the operator."""
    return _acknowledged_card(sid) is not None


def _written_since(b: dict, said, sid: str) -> bool:
    """The entry's perimeter pair, said gone by its card (absent, or there and turned) and never
    seen back since (`said`, the baseline), written by Glorfindel since the operator acknowledged
    that card (L1W, #492) — another VM's perimeter block, or the reassertion of another entry: the
    pair every entry of that IP and subnet names. Written, then gone again before any pass, it reads
    as the card read it: only Glorfindel's own journal of its writes (`pair_written_since`) shows
    the episode is over. A pair held at the card, written again, ends nothing — it was never said
    gone —, nor does a write before the acknowledgement, nor anything under a pending card."""
    from glorfindel.response.pair_journal import pair_written_since
    pair = _pair_keys(b)
    if not pair or not isinstance(said, dict):
        return False
    gone = {str(n).lower() for n in said.get("gone") or []}
    rules = said.get("rules") or {}
    if not any(k.rsplit("/", 1)[-1] in gone or (k in rules and rules[k] is None) for k in pair):
        return False
    from glorfindel.providers.azure.grouped_names import is_perimeter_list
    # BLK2b3: the NSG's perimeter list holds every address of the subnet's perimeters — written again for
    # this entry only where its write held this address (`after`, pair_journal._names), never another's.
    pair = {f"{k}|{b.get('ip') or ''}".lower() if is_perimeter_list(k.rsplit("/", 1)[-1]) else k for k in pair}
    card = _acknowledged_card(sid)
    return card is not None and pair_written_since(pair, card.get("resolved_at") or "")


def still_said(b: dict, key: str, ip: str, sid: str, baseline, now: dict) -> bool:
    """A block's disappearance already said, nothing to write nor to say: its mark, its card pending
    or acknowledged (`drift_said`), no worse than the baseline — and, acknowledged, no rule of it
    written again since (L1G, #461). The operator acknowledged what the card said; another VM's
    perimeter block wrote the pair both entries name, the VM's own rules still gone: read « better,
    not worse », the disappearance stayed unsaid. A rule written again ends the episode, as a block
    written again does (L1Q): what is still gone is said anew — the pair the card read turned too,
    holding again (L1H, #483). Written again, then gone again before any pass, no reading shows it:
    Glorfindel's own journal of its pair writes does (L1W, #492). A VM's own rule set right by hand,
    without being deleted, still says nothing (RB1); under a pending card, what came back narrows the
    baseline (L1Q), as before."""
    from glorfindel.reassert_cards import drift_said
    return (bool(b.get("drift_alerted_at")) and not _worse(baseline, now)
            and not _written_since(b, baseline, sid)
            and not (_back(baseline, now, _pair_keys(b)) and _acknowledged(sid)) and drift_said(key, ip, sid))
