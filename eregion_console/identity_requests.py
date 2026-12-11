"""IR1ce (#1652; docs/design/reponse-identite.md §9.5, §9.14): the console's side of the identity queue — behind
``EREGION_IDENTITY_QUEUE=1`` only (eregion_core/identity_queue.py). Out of api.py (its ceiling, WCH1).

**The click** on a proposal of an identity card deposits a request, signed by the console's key, in
``runs/console/identity/`` (``identity_queue.deposit``) — for ``identity`` (glorfindel/identity_executor.py), never
the watch. The console never acts: it holds no right on Entra ID, signs no operator's approval and never waits.
The proposal is the card's own, taken by its digest from the card as the store holds it, never from the page;
the verb, the proposal's or its way back (``UNDO``: ``entra_enable_principal`` after ``entra_disable_principal``).
A heavy verb waits for the operator's gesture on his workstation: the answer, and the card, give the command
to type, ``make identity-act REQUEST=<id>`` (IR1ch, IR1cl) — the signature stays there.

**A read-only deployment** (``GLORFINDEL_READ_ONLY``, read as the connector and the banner read it; IR1cp, #1825,
Jonathan's option A of 07/12): the banner says « nothing is executed », and no click leads to a write in Entra ID.
The server refuses every request first, before anything is read or deposited (``READ_ONLY``, said to the page);
the card's view says it (``read_only``): the page greys the buttons, the reason on hover, and says it above them.

**What the console refuses at once**, its reason said by the server (the page shows it as it is): read-only, the
switch off, a card that does not wait or is not an identity card, a proposal the card does not carry, a verb it does
not propose, any request of this card that waits already (whatever its proposal and its verb), a verb
``identity`` took already on this card (``card_rate``: its way back alone remains), a way back with no receipt
of ``identity`` read for its verb done (before it, or past ``DONE_KEEP_S``, 30 days — as long as identity's register
keeps the verb, IR1cq —: a human's gesture then), and a way back identity would refuse (IR1cq r1): its receipt
``done`` never saying Graph held the verb (``NOT_HELD``), or its evidence older than identity reads it again
(``identity_queue.EVIDENCE_DAYS``, 3 days, less ``EVIDENCE_MARGIN_S``: ``EVIDENCE_GONE``) — the card says it in
place of the button. *Taken*
as ``identity``'s register counts it (``TAKEN_FAILED``): done, or failed once claimed. A receipt says the card
and the verb of its request once ``identity`` verified it (IR1cn): bound to that card alone. A receipt naming no
card — ``received`` as ``judge`` writes it first, ``interrupted`` of a request cut before it was verified, or left
by an ``identity`` of before IR1cn — is bound to the console's request by its id. The rest is ``identity``'s:
its receipt says why (``runs/identity/``, read here read-only, signed by its key, pinned in
``EREGION_IDENTITY_KEY``) — the rate of the tenant (``tenant_rate``: one verb an hour, the way back included)
among them, on the card.

**A card resolved** — acknowledged, closed, replaced, expired, gone — leaves no request behind it
(``identity_queue.withdraw_cards``): withdrawn with each read of the page's state, by the acknowledgement, and
every ``SETTLE_EVERY_S`` while the console runs. The expired requests are swept as the console deposits (IR1cf,
``identity_queue.sweep_requests``).
"""
from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter

from eregion_core import action_queue as aq
from eregion_core import identity_queue as iq
from eregion_core import identity_receipts as ir

router = APIRouter()
SERVICE = "console"
SETTLE_EVERY_S = 10
COMMAND = "make identity-act REQUEST={id}"
# IR1cp (#1825): the reason of a read-only deployment, the server's — on the refusal and on the card.
READ_ONLY = "read-only deployment: nothing is executed"
# The receipts kept read (their signature checked once), the newest first — as many as the watch reads (IR1cq):
# a receipt ``done`` stays 30 days, and the way back with it, behind every newer receipt.
RECEIPTS_SEEN = ir.READ_MAX
_WAY_BACK = frozenset(iq.UNDO.values())
# A verb identity took, as its register counts it (glorfindel/identity_register.py, glorfindel/identity_executor.py
# ``_run`` and ``recover``): its receipt says ``done``, or ``failed`` once the verb was claimed — the write in Graph
# failed (``write_failed``: Graph may have acted, the verb stays taken), or a stop of identity cut it
# (``interrupted``, said at its next start; a cut before the claim is said so too: counted all the same, the
# console the stricter where it cannot tell, a human checks the principal). ``recover`` writes that receipt with
# the card and the verb of its request (IR1cn, ``_cut``: the register's entry of its own judgement, else its
# ``received`` signed once verified), its request gone or not: ``view`` binds it to that card. Cut before the
# request was verified, or left by an identity of before IR1cn, it names none: bound to the console's request by
# its id, the verb counted the request's — its request swept before identity's restart, bound to nothing. A
# refusal (the rates, the switch, the register unreadable…: no entry written) and a failure while judged (no
# code: nothing done) take nothing.
TAKEN_FAILED = frozenset({"write_failed", "interrupted"})
# IR1cq r1 (#1827): why the way back of a verb done is not offered — said on the card in place of its button, and
# by the server's refusal. identity's register refuses it unless Graph said the verb held (``undone_by_me``); and
# identity reads the evidence again for it, over ``EVIDENCE_DAYS`` days (``evidence_mismatch`` past them, critical).
NOT_HELD = ("Graph never said the principal disabled after identity's verb: a human checks it and enables it again "
            "by hand in the test tenant")
EVIDENCE_GONE = (f"the evidence is no longer read by identity (its line older than {iq.EVIDENCE_DAYS} days, less "
                 f"{iq.EVIDENCE_MARGIN_S // 60} minutes): enabling the principal again is a human's gesture, by "
                 "hand in the test tenant")


def read_only() -> str:
    """``READ_ONLY`` on a read-only deployment (``GLORFINDEL_READ_ONLY`` as the connector reads it, the banner's
    reading), '' otherwise."""
    from glorfindel.config import read_only_requested
    return READ_ONLY if read_only_requested() else ""


def command(request_id: str) -> str:
    """The workstation's command for a heavy verb (IR1ch): the operator signs there, never here."""
    return COMMAND.format(id=request_id)


def proposals(card) -> list[dict]:
    """The watch's signed proposals an identity card carries — none on any other card."""
    if not isinstance(card, dict) or card.get("escalation_type") != iq.CARD_TYPE:
        return []
    found = card.get(iq.CARD_FIELD)
    return [p for p in found if isinstance(p, dict)] if isinstance(found, list) else []


# ── The executor's receipts, read only ───────────────────────────────────────────────────

_SEEN: dict[str, tuple[tuple, dict | None]] = {}


def receipts(root=None, public: bytes | None = None) -> list[dict] | None:
    """The receipts ``identity`` signed for the console's requests (``runs/identity/console-<id>.json``),
    each checked against the key pinned (``EREGION_IDENTITY_KEY``) once per version of its file — None when no
    key is pinned: the console then says nothing of them, never a receipt it cannot believe."""
    import os
    import stat as _stat
    global _SEEN
    public = public if public is not None else ir.pinned_key()
    if public is None:
        return None
    found = []
    try:
        with os.scandir(ir.receipts_dir(root)) as it:
            for n, e in enumerate(it):
                if n >= iq.SCAN_MAX:
                    break
                rid = e.name[len(SERVICE) + 1:-5] if e.name.startswith(f"{SERVICE}-") and e.name.endswith(".json") else ""
                if aq._ID.fullmatch(rid):
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if _stat.S_ISREG(st.st_mode):
                        found.append((st.st_mtime_ns, rid, (st.st_mtime_ns, st.st_size, public)))
    except OSError:
        return []
    found = sorted(found, reverse=True)[:RECEIPTS_SEEN]
    out, seen = [], {}
    for _, rid, version in found:
        held = _SEEN.get(rid)
        if held is None or held[0] != version:
            doc, _why = ir.said(SERVICE, rid, public=public, root=root)
            held = (version, doc)
        seen[rid] = held
        if held[1] is not None:
            out.append(held[1])
    _SEEN = seen                     # one assignment: a reader in another thread sees the old or the new
    return out


# ── What a card says ─────────────────────────────────────────────────────────────────────

def _request_said(req: dict, receipt: dict | None, now: float) -> dict:
    card = req.get("card") if isinstance(req.get("card"), dict) else {}
    out = {"id": str(req.get("id") or ""), "verb": str(req.get("verb") or ""),
           "proposal": str(card.get("proposal") or ""), "at": req.get("at")}
    if receipt is not None:
        result = receipt.get("result") if isinstance(receipt.get("result"), dict) else {}
        out.update(state=str(receipt.get("state") or ""), code=str(receipt.get("code") or ""),
                   reason=str(receipt.get("reason") or ""), held=result.get("held"))
    elif req.get("at") is not None and now - float(req["at"]) > iq.MAX_LIFETIME_S + iq.SKEW_S:
        out.update(state="not_taken", reason="past its life, and no receipt of identity: never taken")
    else:
        out["state"] = "asked"
    # Still able to be taken: written within its life, and nothing final said of it.
    out["live"] = (out["state"] in ("asked", "received") and req.get("at") is not None
                   and now - float(req["at"]) <= iq.MAX_LIFETIME_S + iq.SKEW_S)
    return out


def view(card: dict, *, root=None, mine=None, read=None, now: float | None = None) -> dict:
    """What an identity card says of its proposals and of the requests made on them: each proposal (its digest,
    its verb and its way back, its weight, the principal's object id and name), each request (its state, its
    code and its reason as ``identity`` said them, the command to type for a heavy verb), and whether the way
    back can be asked. ``mine``/``read``: the console's requests and the receipts, read once for every card."""
    now = time.time() if now is None else now
    card_id = str(card.get("id") or "")
    mine = iq.requests_of(SERVICE, root) if mine is None else mine
    read = receipts(root) if read is None else read
    # The receipts by their request: those naming this card, and those naming none — ``received`` written before
    # identity verifies the request, ``interrupted`` of a request cut before it, or of an identity of before IR1cn:
    # bound to a request of this card by its id alone (signed with the receipt, random, unique), the verb counted
    # the request's. A receipt naming another card never reaches this one.
    by_id = {str(r.get("request") or ""): r for r in (read or []) if r.get("card") in (card_id, "")}
    requests = [_request_said(q, by_id.pop(str(q["id"]), None), now) for q in mine
                if (q.get("card") or {}).get("id") == card_id]
    # Swept or withdrawn since (an hour after its writing): its receipt alone says what came of it — one that
    # names this card (IR1cn: ``interrupted`` too, written at a restart past the request's sweep); a receipt
    # naming none, its request gone, is bound to no card.
    requests += [_request_said({"id": rid, "verb": r.get("verb"), "card": {}}, r, now) for rid, r in by_id.items()
                 if card_id and r.get("card") == card_id]
    held = _taken(requests, forward=True)       # one verb per card, its way back aside (identity's PER_CARD)
    shown = []
    for p in proposals(card):
        d, verb = aq.digest(p), str(p.get("verb") or "")
        mine_p = [q for q in requests if q["proposal"] in (d, "")]
        heavy = p.get("weight") == "heavy"
        for q in mine_p:
            if q["verb"] == verb and heavy and q["live"]:
                q["command"] = command(q["id"])
        target = p.get("target") if isinstance(p.get("target"), dict) else {}
        shown.append({"digest": d, "item": p.get("item"), "verb": verb, "undo": iq.UNDO.get(verb, ""),
                      "weight": str(p.get("weight") or ""), "target_id": str(target.get("id") or ""),
                      "target_name": str(target.get("name") or ""),
                      "done": _done(mine_p, verb), "taken": held["verb"] if held else "",
                      "undone": _taken(mine_p, iq.UNDO.get(verb, "-")) is not None,
                      "undo_why": _way_back_why(card, p, mine_p, verb, now) if verb in iq.UNDO else ""})
    # Any request of the card still able to be taken holds every button of the card: its receipt comes first.
    # Read-only (IR1cp): the page greys every button, this reason on hover — the server refuses the click too.
    return {"on": iq.enabled(), "receipts": read is not None, "proposals": shown, "requests": requests,
            "waits": any(q["live"] for q in requests), "read_only": read_only()}


def _done(requests: list[dict], verb: str) -> bool:
    return any(q["verb"] == verb and q.get("state") == "done" for q in requests)


def _instant(value) -> float | None:
    """An ISO instant as epoch seconds (naive: UTC, as Log Analytics writes it) — None when it is none."""
    from datetime import datetime, timezone
    try:
        dt = datetime.fromisoformat(str(value or "").strip().replace(" ", "T", 1).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp()


def evidence_until(card: dict, proposal: dict) -> float | None:
    """IR1cq r1: until when the way back of ``proposal`` may be asked — identity reads its evidence again over
    ``EVIDENCE_DAYS`` days, less ``EVIDENCE_MARGIN_S``. From the earliest instant read: the line's own time on the
    card (``identity_plan.event_at``, the ``TimeGenerated`` the workspace's window counts — the tightest), and the
    proposal's ``issued_at``, signed by the watch (the line precedes it: a card's field later than it never widens
    the offer). The line's time not read: ``issued_at`` less the rule's window (``EVIDENCE_LEAD_S``). None when
    nothing is read: never offered."""
    plan = card.get("identity_plan") if isinstance(card.get("identity_plan"), dict) else {}
    issued, line = _instant(proposal.get("issued_at")), _instant(plan.get("event_at"))
    if issued is None:
        return None
    start = min(line, issued) if line is not None else issued - iq.EVIDENCE_LEAD_S
    return start + iq.EVIDENCE_DAYS * 86400 - iq.EVIDENCE_MARGIN_S


def _way_back_why(card: dict, proposal: dict, requests: list[dict], verb: str, now: float) -> str:
    """'' when the way back of ``verb`` may be asked from here, as identity would take it — else why not (IR1cq
    r1): its receipt ``done`` never said Graph held it (``NOT_HELD``, as ``identity_register.undone_by_me``
    counts), or its evidence past what identity reads again (``EVIDENCE_GONE``)."""
    done = [q for q in requests if q["verb"] == verb and q.get("state") == "done"]
    if done and not any(q.get("held") is True for q in done):
        return NOT_HELD
    until = evidence_until(card, proposal)
    if until is None or now >= until:
        return EVIDENCE_GONE
    return ""


def _taken(requests: list[dict], verb: str = "", *, forward: bool = False) -> dict | None:
    """The first request whose verb identity took (``TAKEN_FAILED``): of ``verb``, or of any verb but a way
    back (``forward``) — None when none."""
    for q in requests:
        if (q["verb"] not in _WAY_BACK if forward else q["verb"] == verb) and (
                q.get("state") == "done" or (q.get("state") == "failed" and q.get("code") in TAKEN_FAILED)):
            return q
    return None


def with_views(cards: list, root=None) -> list:
    """Each identity card of ``cards`` with what it says of the queue (``identity_queue``), the console's
    requests and the receipts read once; the other cards as they are."""
    if not any(isinstance(c, dict) and c.get("escalation_type") == iq.CARD_TYPE for c in cards):
        return cards
    mine, read = iq.requests_of(SERVICE, root), receipts(root)
    return [{**c, "identity_queue": view(c, root=root, mine=mine, read=read)}
            if isinstance(c, dict) and c.get("escalation_type") == iq.CARD_TYPE else c for c in cards]


# ── The click ─────────────────────────────────────────────────────────────────────────────

def ask(card_id: str, digest: str, verb: str = "", *, root, by: dict, now: float | None = None) -> dict:
    """The click on a proposal of an identity card, deposited for ``identity`` and never awaited:
    ``{"request", "verb", "command"?}``, or ``{"error": why}`` — the server's reason, the page shows it."""
    from glorfindel import escalations
    # IR1cp: a read-only deployment executes nothing — refused before anything is read or deposited.
    if why := read_only():
        return {"error": f"{why} — no verb of identity is asked from here"}
    if not iq.enabled():
        return {"error": iq.REFUSALS["queue_off"]}
    try:
        card = escalations.card_of(card_id)
    except (KeyError, ValueError):
        card = None
    if not isinstance(card, dict) or card.get("id") != card_id or card.get("status") != "pending":
        return {"error": f"no identity card {card_id[:40]!r} waits: {iq.REFUSALS['card_not_pending']}"}
    proposal = next((p for p in proposals(card) if aq.digest(p) == digest), None)
    if proposal is None:
        return {"error": f"{iq.REFUSALS['proposal_missing']}: this card carries no such proposal of the watch"}
    said = str(proposal.get("verb") or "")
    verb = verb or said
    if verb not in (said, iq.UNDO.get(said)):
        return {"error": f"the card proposes no {verb[:40]!r}"}
    now = time.time() if now is None else now
    seen = view(card, root=root, now=now)
    # Any request of the card that waits, whatever its proposal and its verb: its receipt comes first — identity
    # counts one verb per card, a second would be refused once the first is taken.
    waiting = [q for q in seen["requests"] if q["live"]]
    if waiting:
        return {"error": f"a request of this card for {waiting[0]['verb']} waits already ({waiting[0]['id'][:8]}): "
                         "its receipt comes first", "request": waiting[0]["id"]}
    # One verb per card, as identity counts it (glorfindel/identity_register.py; §9.4, Jonathan's option C of
    # 04/12): a verb taken on the card (``TAKEN_FAILED``), whatever its proposal, holds the card; the way back
    # apart, once per proposal.
    if verb == said:
        ran = _taken(seen["requests"], forward=True)
    else:
        ran = _taken([q for q in seen["requests"] if q["proposal"] in (digest, "")], verb)
    if ran is not None:
        how = ran["state"] + (f", {ran['code']}" if ran.get("code") else "")
        return {"error": f"{iq.REFUSALS['card_rate']} — {ran['verb']} is taken on this card ({how})"}
    # The way back once a receipt of identity says its verb done here. None read — never asked, or its receipt
    # gone (``DONE_KEEP_S``: 30 days, as long as identity's register keeps the verb; IR1cq): not asked from here.
    # ``said`` is a verb of ``UNDO`` (the way back, its value): nothing of the outside in the reason.
    if verb != said and seen["receipts"] and not _done(seen["requests"], said):
        return {"error": f"no receipt of identity read saying {said} done on this card: the way back is not asked "
                         "from here — if identity disabled the principal (its receipt done goes 30 days after its "
                         "writing, as its register forgets the verb; any other, two hours after, once its request "
                         "is gone), a human checks it and enables it again by hand in the test tenant"}
    # IR1cq r1: a way back identity would refuse — not held, or its evidence no longer read (``evidence_mismatch``,
    # a critical card): refused here, its reason said.
    if verb != said and (why := _way_back_why(card, proposal, [q for q in seen["requests"]
                                                              if q["proposal"] in (digest, "")], said, now)):
        return {"error": f"{why} — the way back is not asked from here"}
    asked = iq.deposit(SERVICE, card_id=card_id, proposal=proposal, by=by, verb=verb, root=root)
    if "error" in asked:
        return {"error": asked["error"]}
    out = {"status": "requested", "via": "identity-queue", "request": asked["request"], "verb": verb}
    if verb == said and proposal.get("weight") == "heavy":
        out["command"] = command(asked["request"])
        out["said"] = "deposited — identity waits for your gesture on the workstation: type the command"
    else:
        out["said"] = "deposited — identity takes it (its receipt comes on the card)"
    return out


def state(cards: list, root=None) -> list:
    """The page's state of the pending ``cards``: the requests of the cards resolved since withdrawn, then each
    identity card with what it says of the queue."""
    settle(cards, root)
    return with_views(cards, root)


def _ids(cards) -> set[str]:
    return {str(c.get("id") or "") for c in cards if isinstance(c, dict)}


def settle(cards=None, root=None) -> int:
    """The requests of every card that no longer waits, withdrawn (``withdraw_cards``): how many. ``cards``,
    the pending cards read once already (a photo): a card among them keeps its requests. A card not among them
    loses them only if the store, read again once the requests are listed, says it no longer waits — a card
    born after the photo, a request deposited on it since, stays. Never raises."""
    from glorfindel import escalations
    photo, now = (_ids(cards) if cards is not None else set()), None

    def keep(card_id: str) -> bool:
        nonlocal now
        if card_id in photo:
            return True
        if now is None:                  # read after the listing: every request listed was on a card then
            now = _ids(escalations.pending(strict=True))   # SEC-M r3: a store refused withdraws nothing
        return card_id in now
    try:
        return iq.withdraw_cards(SERVICE, keep, root)
    except Exception:
        return 0


@router.post("/api/identity/request/{esc_id}")
async def identity_request(esc_id: str, body: dict) -> dict:
    """The click on a proposal of an identity card: the request deposited (``ask``) — a gesture of its own
    slot, as every write of the console; nothing written in Entra ID nor in Azure by the console."""
    from eregion_console import api
    body = body if isinstance(body, dict) else {}
    digest, verb = str(body.get("proposal") or "")[:80], str(body.get("verb") or "")[:60]
    by = {"via": "console-token", "session": api._SESSION_TAG.get()}
    return await api._gesture(ask, esc_id, digest, verb, root=api._RUNS, by=by)


@router.on_event("startup")
async def _settle_while_running() -> None:
    """Behind the switch only: the requests of the resolved cards withdrawn every ``SETTLE_EVERY_S`` — a card
    resolved by the watch, the bot or the CLI, with no page open, leaves nothing behind it either."""
    if not iq.enabled():
        return
    from eregion_console import api

    async def loop():
        while True:
            await asyncio.to_thread(settle, None, api._RUNS)
            await asyncio.sleep(SETTLE_EVERY_S)
    asyncio.get_running_loop().create_task(loop())
