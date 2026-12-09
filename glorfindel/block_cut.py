"""The sessions of a blocked address, cut when the watch saw it log in (ISO6b, #1824).

Why. A block is a deny rule: it stops the NEW connections from the address, never a session already open
(measured 2026-10-05, L7 — the isolation cuts them, `drain_connections`). The maintainer's decision of
07/12 (Q1, option 3, « couper si vu réussi »): the sessions of the blocked address are cut on its VM
(`ss -K`, that address alone: providers/azure/block_drain.py) only when the watch saw a sshd « Accepted »
line from that address — the correlation's mark on the brute force's row (COR1, glorfindel/correlation.py:
`Correlation`, `SuccessfulLogins`). Else the card, the feed and the docs say it: « new connections only; a
session already open is not cut. » — and what isolating the VM would cut, by the VM's system (ISO6c, #1925,
decision of 08/12): under Linux « Isolating the VM cuts its host TCP sessions (Linux). » (L7's drain), under
Windows « Isolating the VM does not cut it either (Windows). » (the isolation drains nothing there:
providers/azure/isolation.py, `drain_connections`). The system is read in what the watch already holds, never
by a call of its own: the block's drain that said Windows (`unsupported`, its note), else the cycle's enquiry
(`state["enquete"]["systeme"]`, read in the discovery's registry). Known by neither — no enquiry on this cycle,
or a registry that does not carry it: the default, the enquiry runs with GLORFINDEL_ENQUIRY=loop alone —
the sentence promises nothing: « Isolating the VM cuts its host TCP sessions under Linux only, not under
Windows. »

The proof is read in what the watch already holds: the signal's row, marked by the RulePoller — no query of
its own. A login check the correlation could not read (`LoginCheck` unchecked) is no proof: no cut, and the
card says it could not be read.

The mode is the block's: the cut runs with the block, autonomous where the block is (`agent.execute_action`),
proposed on the card where the block is (human_only: the card announces it, the approval runs it —
`queue_watch._do_block_ip`, and the breaker's replay `action_breaker._replay_one`); never by another gesture
(the CLI's `contain`, the reassertion's put-back). A signed proposal carries no proof (eregion_core/
action_queue.PROPOSED_FIELDS), and a card of the store is not to be trusted (the console and the bot can write
it, SEC-B): the proof a card announced is held here, in the watch's memory, by the card's id (`note`, `held`).
A proof this watch no longer holds at the approval — whatever the cause: a watch restarted since the card, a note
past its week (`KEEP_S`), or dropped as the oldest of `KEPT_MAX` — is `lost`: the approval blocks, cuts nothing, and
the check says so (not verified — a card).

Checked as L7's drain (policy.isolation_verdict): sessions left, a cut refused, unsupported or still running
past its first wait (it is not followed: never replaces the isolation's followed drain) — the block in place,
not verified, said (`verdict`), its reason ending on what isolating the VM would do by the same system (`THEN`:
the drain's Windows, else the enquiry's, else no promise; an approval has no enquiry). Outside the outcome when
nothing was cut nor asked: the memory (the model reads `outcome`) gains `session_cut` only when the proof was
seen or could not be read (docs/raisonnement.md) — and of the logins seen, their number and the time of the
last alone (`_seen_said`): an account is a syslog line's text, written by whoever writes to the VM's syslog
(SEC-A3a); it is said on the card, never in the memory. The
sentence of option 1 (`new_only`) is not in the outcome; a check brought down is: its reason (`said`) becomes
`outcome.error` and the card's `outcome.reason` (agent.verify_action, escalate_to_human), read again by the model.
"""
from __future__ import annotations

import threading
import time

SEEN, UNREADABLE, NOT_SEEN, LOST = "seen", "unreadable", "not_seen", "lost"
# Option 1's text (Q1, 07/12): what a block alone does, said on the card, the feed and the docs — its start;
# what isolating the VM would cut follows, by the VM's system (ISO6c, `new_only`).
NEW_ONLY = "Blocked: new connections only; a session already open is not cut."
LINUX, WINDOWS = "linux", "windows"
ISOLATING = {
    LINUX: "Isolating the VM cuts its host TCP sessions (Linux).",
    WINDOWS: "Isolating the VM does not cut it either (Windows).",
    "": "Isolating the VM cuts its host TCP sessions under Linux only, not under Windows.",  # unknown: no promise
}
# What a check that brought the block down tells to do, by the same system (`said`): never a promise unknown.
THEN = {
    LINUX: "isolate the VM to cut them",
    WINDOWS: "isolating the VM does not cut them either (Windows)",
    "": "isolating the VM cuts them under Linux only, not under Windows",
}
# How a card announces the cut: the approval of a card that says it, without the proof held here, is `lost`.
ANNOUNCED = "Approving the block also cuts the sessions already open from"
SCOPE = "host TCP sessions of that address only; containers, kernel tunnels and UDP not seen"
KEEP_S = 7 * 24 * 3600.0          # a proof is held a week: approved later, it is said lost
KEPT_MAX = 500                    # the notes held, the oldest dropped first
LOGINS_SAID = 3

_NOTES: dict[str, dict] = {}
_LOCK = threading.Lock()


def system_of(state) -> str:
    """The VM's system, as the cycle's enquiry read it (`systeme`, the discovery's registry), or "" (unknown).
    No call: what the watch already holds."""
    enquete = state.get("enquete") if isinstance(state, dict) else None
    system = enquete.get("systeme") if isinstance(enquete, dict) else None
    system = system.strip().lower() if isinstance(system, str) else ""
    return system if system in (LINUX, WINDOWS) else ""


def _drain_says_windows(cut) -> bool:
    """The block's drain answered Windows (`unsupported`, its note — a text, nothing else): the VM's system, said
    by the drain itself."""
    note = cut.get("note") if isinstance(cut, dict) else None
    return isinstance(note, str) and cut.get("status") == "unsupported" and "windows" in note.lower()


def _system(cut, system: str) -> str:
    """The VM's system for a block's text: its drain's Windows first, else `system` (the enquiry's), else "" ."""
    if _drain_says_windows(cut):
        return WINDOWS
    return system if isinstance(system, str) and system in (LINUX, WINDOWS) else ""


def new_only(system: str = "") -> str:
    """Option 1's text, with what isolating the VM would cut under `system` (ISO6c): never a promise when the
    system is unknown."""
    return f"{NEW_ONLY} {ISOLATING.get(system, ISOLATING[''])}"


def _row(signal: dict) -> dict:
    raw = (signal or {}).get("raw_signal") or {}
    for r in (raw.get("first_result_row"), raw.get("detected_data")):
        if isinstance(r, dict):
            return r
    return {}


def _same(a, b) -> bool:
    from glorfindel.correlation import address
    x = address(a)
    return x is not None and x == address(b)


def proof(signal: dict, ip: str) -> dict:
    """Did the watch see the address log in, on the signal's row? `seen` (with its last logins),
    `unreadable` (the correlation could not read the logins: no proof), `not_seen`."""
    from glorfindel.correlation import COMPROMISED
    row = _row(signal)
    if not _same(row.get("SourceIP"), ip):
        return {"status": NOT_SEEN}
    if row.get("Correlation") == COMPROMISED:
        logins = [x for x in (row.get("SuccessfulLogins") or []) if isinstance(x, dict)]
        return {"status": SEEN, "logins": logins[-LOGINS_SAID:], "count": len(logins)}
    check = row.get("LoginCheck")
    if isinstance(check, dict) and check.get("status") == "unchecked":
        return {"status": UNREADABLE, "why": str(check.get("why") or "?")[:200]}
    return {"status": NOT_SEEN}


def after_block(connector, resource_id: str, ip: str, outcome, seen: dict | None):
    """The block's outcome, with its cut (`session_cut`) when the proof was seen — or why none ran
    (unreadable, lost). A block that did not land cuts nothing. Never raises."""
    if not isinstance(outcome, dict) or outcome.get("status") not in ("blocked", "dry_run"):
        return outcome
    status = (seen or {}).get("status")
    if status == UNREADABLE:
        return {**outcome, "session_cut": {"status": "not_run", "proof": UNREADABLE, "ip": ip,
                                           "why": (seen or {}).get("why", "?")}}
    if status == LOST:
        return {**outcome, "session_cut": {"status": "not_run", "proof": LOST, "ip": ip}}
    if status != SEEN:
        return outcome
    logins = _seen_said(seen)
    if outcome.get("status") == "dry_run" or getattr(connector, "dry_run", True) is not False:
        return {**outcome, "session_cut": {"status": "dry_run", "ip": ip, **logins}}
    from glorfindel.providers.interface import provided
    cut = provided(connector, "drain_blocked_ip")
    if cut is None:
        res = {"status": "unsupported", "note": "this provider does not cut a blocked address's sessions"}
    else:
        try:
            res = cut(resource_id, str(outcome.get("ip") or ip))
        except Exception as exc:
            res = {"status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
    if not isinstance(res, dict):
        res = {"status": "failed", "error": "the cut's answer could not be read"}
    return {**outcome, "session_cut": {**res, "ip": ip, **logins}}


def _seen_said(seen) -> dict:
    """What the outcome keeps of the logins seen: their number and the time of the last, never an account — the
    outcome goes to the memory the model reads again (memory._cycle_to_text), and an account is a syslog line's
    text (SEC-A3a). The accounts are said on the card alone (`on_card`)."""
    from glorfindel.correlation import instant
    logins = [x for x in (seen or {}).get("logins") or [] if isinstance(x, dict)]
    count = (seen or {}).get("count")
    times = [t for t in (instant(x.get("at")) for x in logins) if t is not None]
    return {"logins_seen": count if type(count) is int and count >= len(logins) else len(logins),
            "last_login_at": max(times).isoformat() if times else ""}


def case(cut) -> str:
    """The case of a cut that did not hold ("" when it cut, did not run, or ran dry)."""
    from glorfindel.response.policy import drain_case
    if not isinstance(cut, dict):
        return ""
    if cut.get("status") == "not_run":
        return LOST if cut.get("proof") == LOST else ""
    return drain_case(cut)


def said(cut: dict, system: str = "") -> str:
    """What a card says of a cut that did not hold, the block in place — and what isolating the VM would do, by
    the system its drain said (Windows), else `system` (the enquiry's, `system_of`): unknown, no promise."""
    ip = cut.get("ip") or "the address"
    which = case(cut)
    then = THEN[_system(cut, system)]
    if which == LOST:
        return (f"block in place, but the sessions already open from {ip} were not cut: the proof of the login "
                "its card announced is no longer held by this watch (a restart, or a proof expired or dropped "
                f"since the card) — {then}")
    if which == "pending":                          # its `ss -K` ran: the VM is a Linux one
        return (f"block in place, but the cut of the sessions already open from {ip} was still running on Azure "
                "after its first wait, and is not followed — an attacker logged in from it may keep the hand: "
                f"{THEN[LINUX]}")
    why = cut.get("error") or cut.get("note") or cut.get("status")
    return (f"block in place, but the sessions already open from {ip} were not cut ({why}) — an attacker "
            f"logged in from it keeps the hand: {then}")


def verdict(verification: dict, outcome, system: str = "") -> dict:
    """The block's check, brought down when its cut did not hold (as `policy.isolation_verdict`); its reason
    says what isolating the VM would do under `system` (the enquiry's; "" at an approval, which has none)."""
    cut = (outcome or {}).get("session_cut") if isinstance(outcome, dict) else None
    which = case(cut)
    if verification.get("verified") is not True or not which:
        return verification
    return {**verification, "verified": False, "session_cut": cut, "session_cut_case": which,
            "error": said(cut, system)}


def said_done(action: str, outcome, system: str = "") -> str:
    """The feed's and the executed card's sentence of a block: its cut, or option 1's text — what isolating
    the VM would cut by the system its drain said (Windows), else `system` (the enquiry's, `system_of`)."""
    if action != "block_suspicious_ip":
        return ""
    cut = (outcome or {}).get("session_cut") if isinstance(outcome, dict) else None
    if not isinstance(cut, dict):
        return new_only(system).rstrip(".")           # the card adds its period
    if _drain_says_windows(cut):
        return new_only(WINDOWS).rstrip(".")
    ip = cut.get("ip") or "the address"
    if cut.get("status") == "drained":
        return f"The sessions already open from {ip} were cut too: a login from it was seen ({SCOPE})"
    if cut.get("status") == "dry_run":
        return f"Dry run: the sessions already open from {ip} would be cut (a login from it was seen)"
    if cut.get("proof") == UNREADABLE:
        return (f"{new_only(system)} The logins from {ip} could not be read ({cut.get('why', '?')}): "
                "its sessions are not cut")
    return ""


def _logins_said(logins) -> str:
    seen = [f"{x.get('account', '?')} at {x.get('at', '?')}" for x in logins or [] if isinstance(x, dict)]
    return f" ({', '.join(seen)})" if seen else ""


def on_card(signal: dict, ip: str, outcome, system: str = "") -> dict:
    """A card that proposes the block: its step (the cut announced, or option 1's text, by the VM's `system`:
    the enquiry's, `system_of`) and its proof. A block already run (a card after it) announces nothing: its
    outcome says it."""
    seen = proof(signal, ip)
    if isinstance(outcome, dict) and outcome.get("executed"):
        return {"steps": [], "proof": {"status": NOT_SEEN}}
    if seen["status"] == SEEN:
        text = (f"{ANNOUNCED} {ip} on the VM (`ss -K`, {SCOPE}): a login from it was seen"
                f"{_logins_said(seen.get('logins'))}.")
    elif seen["status"] == UNREADABLE:
        text = (f"{new_only(system)} The logins from {ip} could not be read ({seen['why']}): "
                "its sessions will not be cut.")
    else:
        text = new_only(system)
    return {"steps": [text], "proof": seen}


def note(card_id: str, resource_id: str, ip: str, cut) -> None:
    """The proof a card announced, held by its id for its approval (a seen one only)."""
    seen = (cut or {}).get("proof") if isinstance(cut, dict) else None
    if not card_id or not isinstance(seen, dict) or seen.get("status") != SEEN:
        return
    now = time.time()
    with _LOCK:
        for k in [k for k, v in _NOTES.items() if now - v["at"] >= KEEP_S]:
            del _NOTES[k]
        _NOTES[card_id] = {"rid": str(resource_id).rstrip("/").lower(), "ip": ip, "proof": seen, "at": now}
        while len(_NOTES) > KEPT_MAX:
            del _NOTES[min(_NOTES, key=lambda k: _NOTES[k]["at"])]


def held(card, resource_id: str, ip: str) -> dict:
    """At a card's approval: the proof it announced, held here for that VM and that address; `lost` when the
    card announces a cut this watch no longer holds; else `not_seen` (nothing announced, nothing cut)."""
    card = card if isinstance(card, dict) else {}
    with _LOCK:
        entry = _NOTES.get(str(card.get("id") or ""))
    if (entry and time.time() - entry["at"] < KEEP_S and entry["rid"] == str(resource_id).rstrip("/").lower()
            and _same(entry["ip"], ip)):
        return entry["proof"]
    steps = card.get("suggested_steps") if isinstance(card.get("suggested_steps"), list) else []
    if any(str(s).startswith(ANNOUNCED) for s in steps):
        return {"status": LOST}
    return {"status": NOT_SEEN}


def forget() -> None:
    """Tests: the notes dropped."""
    with _LOCK:
        _NOTES.clear()
