"""The watch's `dossier` thread: the reads of Azure of each dossier, after step 0 (DOS4, #1138;
`docs/design/dossier-isolation.md` §4.5, §7, §12).

**The steps** (§4.5), at the watch's housekeeping (every ~60 s), one pass at a time, in a thread of its own
— never the VM's, never under its lock, never in the queue of decisions:
  1      the first pass after step 0: the five reads of `glorfindel/enquiry/platform.py`;
  1 bis  at T + 5, T + 15 min, and when its last read is complete (`SETTLE_S`: the activity log's window
         to T + 30 min and its latency, T + 35 min), the reads whose window was still open or whose
         source had not delivered (`a_relire`) — read again, their facts replaced;
  2      the drain settled (DRN1: cut, refused, or never confirmed): F5b read again (local) and the
         activity log (F5a, Glorfindel's own gestures and their duration);
  réglé  after that last reading: what is still `en_attente` becomes `illisible`, with why — the source
         delivered nothing in its window and its latency, or its window was still open at its last
         reading and the budget did not let it be read again — and the dossier is read no more.

**Never for a detection attributed to no VM** (the decision of 23/11): its dossier keeps its local facts
and says « pas de lecture d'Azure, aucune VM attribuée » (written at step 0, `glorfindel/dossier.py`).

**The budget** (the decisions of 24/11): each step takes its calls from the ARM budget, the dossier's own
(`glorfindel/read_budget.py`, `ARM`) — never from Log Analytics', the detection's. The dossiers wait in
their order — a real one before an exercise, a critical object (`critique`) before the others, the oldest
first — and a dossier refused never lets one behind it read (strict order). A dossier whose step 1 has not
found room by `SETTLE_S` says « non composé » on its card, with what held the budget; a critical object
never: it waits until the budget lets it read. A dossier written before DOS4 (no `lectures`) is left as it is.

**The reads of KQL** (DOS5, #1309; `glorfindel/dossier_guest.py`): the five reads of Log Analytics of
`glorfindel/enquiry/guest.py`, on their own steps (`due_kql`: all at the first pass; those their budget held,
`kql_tenues`, at every pass it has room; those whose window was open, `kql_a_relire`, at each mark) and **their
own budget** (`read_budget.DOSSIER_LA`; the maintainer's decision of
29/11, « un budget à lui »), apart from ARM's: the strict order of ARM never holds them, and a fact of KQL never
says « not composed » for ARM. In a pass, after the reads of ARM of the same dossier (whose vault's jobs and
VM's system they read), before its settling. A query held by its budget is « not composed », said, and read
again at the next pass with room: the budget bounds the load, the settling (T + SETTLE_S) the time. F1's
summary is recomposed after them, when ARM's reads are made. Their runner is the watch's (`glorfindel/watch/dossier_tasks.py`: the workspace of the
configuration); none given, each is refused, said. F2's ratio, the host beside the guest, is composed once both
series are in the dossier.

Facts only, for the human: nothing here reaches the model, the signal, the memory or a gate.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from glorfindel import dossier, dossier_guest, read_budget
from glorfindel.dossier import EN_ATTENTE, ILLISIBLE, ISOLATION, LU, _dict, fact
from glorfindel.dossier_platform import (
    ALL_READS, MARKS_S, SETTLE_S, complete, done_at, platform_facts, system_of, with_system,
)
from glorfindel.enquiry import catalog
from glorfindel.enquiry.guest import GUEST_READS
from glorfindel.enquiry.platform import PLATFORM_READS
# The calls each read makes when its log holds one page (the budget is taken before; the pages past it
# are noted after): the activity log reads the VM and its group, the instance view the model and the view.
CALLS = {"activity_window": 2, "backup_jobs": 1, "instance_view": 2, "host_metrics": 1, "resource_health": 1}
STEP2_READS = ("activity_window",)
NOTHING = "the source delivered nothing: its window closed and its latency passed"
NOT_READ_AGAIN = "its window was not closed at its last reading, and the budget did not let it be read again"
LAST_FAILED = "its window was not closed at its last reading, whose query failed, and it was not read again"
FAULT_SEP = " - "
DRAIN_OPEN = "the cut is still pending on Azure when the dossier is settled"
WAITING, NOT_COMPOSED, DONE, SETTLED = "attente_budget", "non_composees", "faites", "reglees"
_SUMMARY = ("F1", "platform_reads")
SETTLING = "settled"         # the step of the settling, as `due` names it (« réglé » before ENG1m)
UNANCHORED = "the signal's time cannot be read: the window cannot be anchored"


def _when(text) -> datetime | None:
    return catalog._when(text)


def _priority(doc: dict) -> tuple:
    """A real dossier before an exercise; a critical object first; the oldest first."""
    return (doc.get("source") == "exercise", not doc.get("critique", True), str(doc.get("T") or ""))


def _drain_now(doc: dict, now: datetime) -> dict:
    from glorfindel.dossier_local import _drain
    return _drain({"signal": {"resource_id": doc.get("resource_id")}, "outcome": {}}, ISOLATION, now.isoformat())


def _facts_of(doc: dict) -> dict:
    return {(f.get("code"), f.get("id")): f for f in doc.get("faits") or [] if isinstance(f, dict)}


def due(doc: dict, now: datetime) -> tuple[str, list[str]]:
    """(the step due now — "1", "1 bis", "2", "settled" or "" — and the reads it makes)."""
    lec = doc.get("lectures")
    if not doc.get("compose") or not isinstance(lec, dict) or lec.get("etat") in (NOT_COMPOSED, SETTLED, "sans_lecture"):
        return "", []
    t = _when(doc.get("T"))
    if not lec.get("faites_a"):
        return "1", list(PLATFORM_READS)
    last = _when(lec.get("faites_a"))
    if t is None or last is None:
        return SETTLING, []
    drain = _facts_of(doc).get(("F5b", "drain"))
    if doc.get("perimetre") == ISOLATION and drain and drain.get("etat") == EN_ATTENTE \
            and _drain_now(doc, now).get("etat") != EN_ATTENTE:
        return "2", list(STEP2_READS)
    again = [i for i in lec.get("a_relire") or [] if i in PLATFORM_READS]
    if again and any(last < t + timedelta(seconds=m) <= now for m in MARKS_S):
        return "1 bis", again
    if now >= t + timedelta(seconds=SETTLE_S):
        return SETTLING, []
    return "", []


def due_kql(doc: dict, now: datetime, room: bool = True) -> list[str]:
    """DOS5: the reads of Log Analytics due now, whatever the steps of ARM — all at their first pass; those
    their budget held (`kql_tenues`) at every pass it leaves `room` (the budget bounds the load, the settling
    at T + SETTLE_S the time: no read waits for a mark); those whose window was open (`kql_a_relire`) at a mark
    past their last reading."""
    lec = doc.get("lectures")
    if not doc.get("compose") or not isinstance(lec, dict) or lec.get("etat") in (NOT_COMPOSED, SETTLED, "sans_lecture"):
        return []
    if not lec.get("kql_faites_a"):
        return list(GUEST_READS)
    t, last = _when(doc.get("T")), _when(lec.get("kql_faites_a"))
    if t is None or last is None:
        return []
    held = set(lec.get("kql_tenues") or []) if room else set()
    if any(last < t + timedelta(seconds=m) <= now for m in MARKS_S):
        held |= set(lec.get("kql_a_relire") or [])
    return [i for i in GUEST_READS if i in held]


def _summary(etat: str, dit: str, now: datetime, pourquoi: str = "", valeurs=None) -> dict:
    return fact(*_SUMMARY, etat=etat, dit=dit, pourquoi=pourquoi, valeurs=valeurs, lu_a=now.isoformat(),
                source="the watch (the dossier thread)", lecture="the dossier's reads of Azure (DOS4)")


def _merged(doc: dict, new: list[dict]) -> list[dict]:
    """The facts of `doc` with each of `new` in place of the one of its code and id, the others kept."""
    by = {(f["code"], f["id"]): f for f in new}
    kept = [by.pop((f.get("code"), f.get("id")), f) for f in doc.get("faits") or [] if isinstance(f, dict)]
    return kept + list(by.values())


def _with_ratio(facts: list[dict], now: datetime) -> list[dict]:
    """DOS5: F2's ratio, the host beside the guest, once both series are in the dossier."""
    by = {(f.get("code"), f.get("id")): f for f in facts}
    ratio = dossier_guest.host_vs_guest(by.get(("F2", "guest_series")), by.get(("F2", "host_metric")), now)
    return _merged({"faits": facts}, [ratio]) if ratio else facts


def _apply(doc: dict, readings: dict, calls: int, step: str, t: datetime, now: datetime) -> dict:
    new = platform_facts(readings, t, now)
    if system := system_of(readings):
        f6g = _facts_of(doc).get(("F6g", "model_inputs"))
        if f6g:
            new.append(with_system(f6g, system))
    if step == "2":
        new.append(_drain_now(doc, now))
    lec = dict(doc.get("lectures") or {})
    etats = {**(lec.get("etats") or {}), **{i: r.etat for i, r in readings.items()}}
    open_ = [i for i, r in readings.items() if r.etat == catalog.EN_ATTENTE
             or (r.etat == catalog.LIGNES and not complete(i, t, now))]
    again = sorted((set(lec.get("a_relire") or []) - set(readings)) | set(open_)) if lec.get("faites_a") else sorted(open_)
    lec.update(etat=DONE, faites_a=now.isoformat(), etats=etats, a_relire=again,
               appels=int(lec.get("appels") or 0) + calls, passes=[*(lec.get("passes") or []), now.isoformat()][-8:])
    lec.pop("attente_budget_depuis", None)
    new.append(_done(lec, now))
    merged = _merged(doc, new)
    if "host_metrics" in readings:                       # DOS5: F2, the host beside the guest
        merged = _with_ratio(merged, now)
    step_key = "1" if step == "1 bis" else step
    return {**doc, "faits": merged, "lectures": lec, "etape": max(int(doc.get("etape") or 0), int(step_key)),
            "etapes": {**(doc.get("etapes") or {}), step.replace(" ", "_"): now.isoformat()}}


def _done(lec: dict, now: datetime) -> dict:
    """F1's summary once the reads of ARM are made: their calls, the queries of KQL, what is unreadable."""
    etats = lec.get("etats") or {}
    unread = sorted(i for i, e in etats.items() if catalog.CARD_STATE.get(e) == ILLISIBLE)
    return _summary(LU, f"reads of Azure made ({lec.get('appels', 0)} ARM call(s), {lec.get('requetes', 0)} KQL query(ies))" + (
        f"; unreadable: {', '.join(unread)}" if unread else ""), now, valeurs={"etats": etats})


def _apply_kql(doc: dict, guest: dict, t: datetime, now: datetime) -> dict:
    """DOS5: the facts of KQL of this pass, and where their reads are — their states in `etats`, beside ARM's;
    `kql_faites_a`, `kql_a_relire` (what is waiting or its window open: read again at the next mark),
    `kql_tenues` (what its budget held: read again at the next pass it has room), `requetes`; F1's summary
    recomposed when ARM's reads are made, so it says the queries and the states of this pass."""
    readings = dict(guest["readings"])
    new = dossier_guest.facts(readings, str(doc.get("resource_id") or ""), t, now, starts=guest["starts"],
                              backup_state=guest["backup"][0], backup_why=guest["backup"][1], system=guest["system"])
    lec = dict(doc.get("lectures") or {})
    open_ = [i for i, r in readings.items() if r.etat == catalog.EN_ATTENTE
             or (r.etat == catalog.LIGNES and not complete(i, t, now))]
    held = [i for i, r in readings.items() if dossier_guest.retry(r)]
    lec.update(etats={**(lec.get("etats") or {}), **{i: r.etat for i, r in readings.items()}},
               kql_faites_a=now.isoformat(),
               kql_a_relire=sorted((set(lec.get("kql_a_relire") or []) - set(readings)) | set(open_)),
               kql_tenues=sorted((set(lec.get("kql_tenues") or []) - set(readings)) | set(held)),
               requetes=int(lec.get("requetes") or 0) + guest["queries"])
    if lec.get("etat") == DONE:
        new.append(_done(lec, now))
    merged = _merged(doc, new)
    if dossier_guest.SERIE in readings:
        merged = _with_ratio(merged, now)
    return {**doc, "faits": merged, "lectures": lec}


NO_VAULT_YET = "the vault's jobs are not read yet (the reads of ARM of the dossier)"


def _backup_of(doc: dict, readings: dict, t: datetime, now: datetime) -> tuple[list, str, str]:
    """DOS5, F3b: (the starts of the vault's Backup jobs over ten days, the state of its jobs, why) — from this
    pass's reading of the vault, else from F1a in the dossier, else waiting (ARM has not read it yet); their
    state waiting while their window is open."""
    r = readings.get("backup_jobs")
    if r is not None:
        jobs, state, why = [j.get("start") for j in r.rows if str(j.get("operation")).lower() == "backup"], r.etat, r.why
    elif f := _facts_of(doc).get(("F1a", "backup_job")):
        jobs, state, why = _dict(f.get("valeurs")).get("sauvegardes_10j") or [], f.get("etat_lecture") or "", f.get("pourquoi") or ""
    else:
        jobs, state, why = [], catalog.EN_ATTENTE, NO_VAULT_YET
    if state in (catalog.LIGNES, catalog.VIDE) and not complete("backup_jobs", t, now):
        state = catalog.EN_ATTENTE
    lo, hi = catalog.window(GUEST_READS["backup_writes"], t)
    return [s for s in dossier_guest.starts_of(jobs) if lo <= s <= min(hi, now)], state, why


def _guest(doc: dict, ids: list[str], readings: dict, t: datetime | None, now: datetime, kql) -> dict:
    """DOS5: the reads of Log Analytics of this pass, after those of ARM (their jobs and the VM's system read)."""
    if t is None:
        return {"readings": {i: catalog.Reading(i, catalog.REFUSEE, why=UNANCHORED) for i in ids}, "queries": 0,
                "starts": [], "backup": ("", ""), "system": ""}
    starts, state, why = _backup_of(doc, readings, t, now)
    system = system_of(readings) or str(_dict(_facts_of(doc).get(("F6g", "model_inputs"), {}).get("valeurs")).get("systeme") or "")
    system = system if system in catalog.SYSTEMS else ""      # step 0 writes « inconnu »: not read
    got, queries = dossier_guest.run(ids, str(doc.get("resource_id") or ""), t, now, kql_run=kql[0], why_not=kql[1],
                                     budget=kql[2], starts=starts, system=system)
    return {"readings": got, "queries": queries, "starts": starts, "system": system,
            "backup": (state, why) if "backup_writes" in ids else ("", "")}


def _last_failed(fault: str) -> str:
    """The why of a fact whose query failed, still waiting at the settling: the fault whole — the service's
    words, its line and position, kept at the end of a why of 300 characters —, the lead cut before it (DOS9)."""
    fault = dossier._cut(fault, 300 - len(FAULT_SEP) - 2)
    return dossier._cut(LAST_FAILED, 300 - len(FAULT_SEP) - len(fault)) + FAULT_SEP + fault


def _why_waiting(f: dict, t: datetime | None) -> str:
    """Why a fact still waiting at the settling is unreadable: its source delivered nothing once its read
    was complete, or it was last read before that (the budget did not let it be read again)."""
    if (f.get("code"), f.get("id")) == ("F5b", "drain"):
        return DRAIN_OPEN
    read_id, last = f.get("lecture_id"), _when(f.get("lu_a"))
    if t is not None and read_id in ALL_READS and last is not None and last < done_at(read_id, t):
        why = str(f.get("pourquoi") or "")
        if read_id in GUEST_READS and why.startswith(dossier_guest.FAILED_LEAD):     # DOS9: the failure kept
            return _last_failed(why[len(dossier_guest.FAILED_LEAD):])
        return NOT_READ_AGAIN
    return NOTHING


def _settled(doc: dict, now: datetime) -> dict:
    """After the last reading: what is still waiting is unreadable, with why (`_why_waiting`)."""
    facts, t = [], _when(doc.get("T"))
    for f in doc.get("faits") or []:
        if isinstance(f, dict) and (f.get("code"), f.get("id")) == ("F5b", "drain") and f.get("etat") == EN_ATTENTE:
            f = _drain_now(doc, now)
        if isinstance(f, dict) and f.get("etat") == EN_ATTENTE:
            f = {**f, "etat": ILLISIBLE, "pourquoi": _why_waiting(f, t), "lu_a": now.isoformat()}
            f.pop("etat_lecture", None)
        facts.append(f)
    return {**doc, "faits": facts, "lectures": {**(doc.get("lectures") or {}), "etat": SETTLED},
            "regle_a": now.isoformat()}


def _settle_kql(f: dict, t: datetime | None, now: datetime) -> dict:
    """DOS5: a fact of KQL still waiting once the reads of ARM are not composed: unreadable, with why — F3b,
    whose vault ARM never read, says that."""
    if not isinstance(f, dict) or f.get("etat") != EN_ATTENTE or f.get("lecture_id") not in GUEST_READS:
        return f
    why = NO_VAULT_YET if f.get("lecture_id") == "backup_writes" else _why_waiting(f, t)
    f = {**f, "etat": ILLISIBLE, "pourquoi": why, "lu_a": now.isoformat()}
    f.pop("etat_lecture", None)
    return f


def _budget_why(budget) -> str:
    """What held the ARM budget, as its count says it — never a guess."""
    cap, used = budget.per_min(), budget.used()
    if not cap:
        return f"the dossier's reads of Azure off ({budget.env}=0)"
    return (f"the dossier's {budget.service} budget held: {sum(used.values())} call(s) in the minute "
            f"({', '.join(f'{k} {v}' for k, v in sorted(used.items())) or 'none'}) of {cap} ({budget.env})")


def _waiting(doc: dict, now: datetime, t: datetime | None, why: str) -> dict | None:
    """Step 1 refused by the budget: the dossier waits, said; past SETTLE_S, not composed — a critical
    object never: it waits."""
    lec = dict(doc.get("lectures") or {})
    since = lec.get("attente_budget_depuis") or now.isoformat()
    if not doc.get("critique", True) and (t is None or now >= t + timedelta(seconds=SETTLE_S)):
        lec.update(etat=NOT_COMPOSED, pourquoi=why, attente_budget_depuis=since)
        summary = _summary(ILLISIBLE, "reads of Azure not composed", now, pourquoi=why)
        # DOS5: the facts of KQL, read on their own budget, are settled with it — each still waiting says why,
        # never « not composed » for ARM.
        return {**doc, "lectures": lec, "faits": [_settle_kql(f, t, now) for f in _merged(doc, [summary])]}
    else:
        if lec.get("etat") == WAITING:
            return None                       # said already: nothing to write
        lec.update(etat=WAITING, pourquoi=why, attente_budget_depuis=since)
        summary = _summary(EN_ATTENTE, "reads of Azure waiting for the dossier's ARM budget", now, pourquoi=why)
    return {**doc, "lectures": lec, "faits": _merged(doc, [summary])}


def _read(connector, doc: dict, ids: list[str], t: datetime | None, now: datetime, vault: tuple) -> tuple[dict, int]:
    if t is None:
        why = UNANCHORED
        return {i: catalog.Reading(i, catalog.REFUSEE, why=why) for i in ids}, 0
    try:
        return connector.dossier_reads(str(doc.get("resource_id") or ""), t, vault=vault[0], vault_rg=vault[1],
                                       only=ids, now=now)
    except NotImplementedError:
        why = "the provider does not read the dossier"
    except Exception as exc:
        why = f"read failed: {dossier._first_line(exc)}"
    return {i: catalog.Reading(i, catalog.ECHEC, why=why) for i in ids}, 0


def _room_left(budget) -> bool:
    """DOS5: the dossier's budget of Log Analytics leaves a query this minute."""
    cap = budget.per_min()
    return bool(cap) and sum(budget.used().values()) < cap


def reads_pass(connector, now: datetime | None = None, budget=None, kql=None, kql_why: str = "",
               la_budget=None) -> list[dict]:
    """One pass of the `dossier` thread over every dossier on disk, in their order. Returns
    [{"vm", "dossier", "etape", "issue"}] — `issue`: `lu`, `attente_budget`, `non_compose`, `regle`.
    DOS5: `kql(query, timespan)` runs a query of Log Analytics (its rows; it raises when it fails) — the reader
    of the workspace Glorfindel's configuration names, built by the watch (`glorfindel/watch/dossier_tasks.py`);
    None: each read of KQL refused, with `kql_why`. `la_budget`: the dossier's own on Log Analytics
    (`read_budget.DOSSIER_LA`), never the detection's. A pass of KQL alone reports `etape` « kql »."""
    from glorfindel.config import resolve_backup_vault
    now = now or datetime.now(timezone.utc)
    budget = budget or read_budget.ARM
    try:
        vault = resolve_backup_vault(None)[:2]
    except Exception:
        vault = ("", "")
    report, blocked = [], False
    runner = (kql, kql_why, la_budget or read_budget.DOSSIER_LA)
    for path, doc in sorted(dossier.dossiers(), key=lambda p: _priority(p[1])):
        step, ids = due(doc, now)
        kql_ids = due_kql(doc, now, room=_room_left(runner[2]))
        if not step and not kql_ids:
            continue
        line = {"vm": str(doc.get("vm") or ""), "dossier": path.name, "etape": step or "kql"}
        t = _when(doc.get("T"))
        readings, refused, last = {}, False, None     # DOS7: `last`, the dossier as this pass wrote it
        if step and step != SETTLING:
            need = sum(CALLS[i] for i in ids) if t is not None else 0
            # Strict order, on ARM only: a step that takes nothing of ARM (KQL) never waits behind it.
            if need and (blocked or not budget.take(need)):
                blocked = True                   # strict order: no dossier behind it reads in this pass
                refused = True
            else:
                readings, calls = _read(connector, doc, ids, t, now, vault)
                if calls > need:
                    budget.spend(calls - need, read_budget.DOSSIER)
                last = dossier.update(path, lambda d: _apply(d, readings, calls, step, t or now, now))
        if kql_ids:                              # DOS5: on their own budget, whatever ARM's
            guest = _guest(dossier._read(path) or doc, kql_ids, readings, t, now, runner)
            last = dossier.update(path, lambda d: _apply_kql(d, guest, t or now, now)) or last
        said = ""                                # DOS7: the step this pass settled, said in the VM's thread
        if step == SETTLING:
            last = dossier.update(path, lambda d: _settled(d, now))
            report.append({**line, "issue": "regle"})
            said = SAID_SETTLED
        elif refused and step == "1":
            why = _budget_why(budget)
            written = dossier.update(path, lambda d: _waiting(d, now, t, why))
            issue = (written or dossier._read(path) or doc).get("lectures", {}).get("etat")
            report.append({**line, "issue": "non_compose" if issue == NOT_COMPOSED else "attente_budget"})
            said, last = (SAID_SETTLED if written is not None and issue == NOT_COMPOSED else ""), written or last
        elif refused:
            if t is not None and now >= t + timedelta(seconds=SETTLE_S):
                # Its last reading refused: settled all the same, each fact still open saying why.
                last = dossier.update(path, lambda d: _settled(d, now))
                report.append({**line, "issue": "regle"})
                said = SAID_SETTLED
        else:
            report.append({**line, "issue": "lu"})
            said = step if step in SAID_STEPS else ""
        if said and last is not None:
            _say(path, last, said, now)
    return report


# DOS7 (#1321): the steps said in the VM's thread — 1 and 2 once made, the settling (or the reads of Azure not
# composed) once; « 1 bis » and a pass of KQL alone have no notice of their own: what they write is said by the
# next step, which says every fact written since the last step said (glorfindel/dossier_notice.py, `since_of`).
SAID_STEPS = ("1", "2")
SAID_SETTLED = "settled"


def _say(path, doc: dict, step: str, now: datetime) -> None:
    """DOS7: the notice of `step` of the dossier as this pass wrote it (`doc`, never read again: another pass's
    write is never said for this one), once per key, from this thread — never waiting for a webhook
    (`vm_notices.deferred`: queued for the watch's relay pass); never raises."""
    from glorfindel import dossier_notice, vm_notices
    with vm_notices.deferred():
        dossier_notice.say(path, doc, step, now.isoformat())
