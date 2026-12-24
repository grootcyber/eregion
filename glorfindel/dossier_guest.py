"""The dossier's facts of KQL (DOS5, #1309; `docs/design/dossier-isolation.md` §3.2 F1e, §3.3 F2, §3.4 F3a and
F3b, §3.5 F4a and F4b, §7, §11): the reads of Log Analytics of `glorfindel/enquiry/guest.py`, run by the
watch's `dossier` thread after DOS4's reads of ARM (`glorfindel/dossier_pass.py`), and the facts drawn from them.

**The queries** (`run`):
- **their window is absolute**, anchored on the signal's hour T: two `datetime()` literals written by the code
  (`catalog.window(read, T)`, its end never past the moment of the read), never an `ago()` read back from the
  moment the query runs; the query's own timespan is that window, a minute wider each side;
- **their values are checked literals** (SEC4c): the VM's id through `catalog.PARAMS["vm"]`, then
  `kql.literal`; T − 24 h, the hour of T and the vault's starts are written by the code from times it parsed;
- **their budget is their own** (`read_budget.DOSSIER_LA`, `GLORFINDEL_DOSSIER_LA_BUDGET_PER_MIN`; the
  maintainer's decision of 29/11, « un budget à lui »: the rule of 24/11, one budget per service, extended to
  the dossier's KQL): counted apart from the detection's, which never waits on it, as it never waits on the
  detection. One `take` a query; refused, the read is `refusee` with why (« not composed: … », the budget's
  variable and cap), the fact unreadable, never absent — and read again at the next pass its budget has room
  (`retry`), never left for a mark. 20 a minute by default, its floor one pass (5 queries); 0: the dossier
  reads nothing of Log Analytics, said;
- a query that fails is `echec` with why, never rows — why its first line and what the service said beneath
  it (`_failure`: the codes of its inner errors, the deepest one's message, its line, each on one line;
  DOS9, #1485: the first line alone, « (BadArgumentError) The request had some invalid properties », named
  no fault) —, unless the failure may pass (`passing`: a 429, a 5xx, no status — a timeout, the network)
  while its window is open, or its source's latency has not passed: then `en_attente` with why, read again
  at the next mark like a read that found nothing yet, and unreadable only when it fails once its window
  is closed, or still waits at the settling. A 4xx (a 400 « BadArgumentError ») fails the same at every
  mark: unreadable at once, its fault named. An answer of another shape is `echec`. No runner given (no
  workspace configured: the watch builds it, `glorfindel/watch/dossier_tasks.py`): `refusee`, said. A
  Windows VM: the reads of Syslog `sans_objet`, not run.

**The facts** (`facts`, `host_vs_guest`): F1e `guest_context`, F2 `guest_series` and `host_vs_guest`, F3a
`recurrence`, F3b `recurrence_vs_backup`, F4a `ssh_accepted`, F4b `ssh_failed`. Each says its state — `lu`,
`vide`, `sans_objet`, `illisible` with why (« not composed » when the budget held it), `en_attente` while its
window is open or its source's latency has not passed (with why when a passing failure held it then) —, its
author (Perf: the guest, provocable; Syslog: the guest, forgeable), its query as sent and its measure (« à mesurer », with its DH). **Never a verdict**: F4a
says « no `Accepted` line in Syslog », never « nobody logged in »; F1e « not seen: not collected, or nothing
written », never « no update »; F2 says the host's minute beside the guest's, shifted by the minute DH5
measured (DH13, its stability, to measure). Nothing here reaches the model, the signal, the memory or a gate.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from glorfindel import kql, read_budget
from glorfindel.dossier import EN_ATTENTE, ILLISIBLE, LISTED, LU, SANS_OBJET, VIDE, _cut, _dict, fact
from glorfindel.enquiry import catalog
from glorfindel.enquiry.guest import (
    BACKUP_AFTER_MIN, GUEST_READS, LOGIN_HOURS, RECURRENCE_DAYS, STARTS_MAX,
)
from glorfindel.rule_check import status_of

WHO = read_budget.DOSSIER
MARGIN = timedelta(minutes=1)
SERIE = "perf_minute_series"
HORIZON_AFTER = timedelta(minutes=10)     # the horizon of the guest's series reads this far past its window
# DH5 (measured 12/11, three points on two VMs): the host's minute m + 1 is the guest's minute m. DH13 —
# whether that shift holds from one VM and one disk to the next — stays to measure (more than two VMs, more
# than three minutes): the fact keeps the same minute's ratio too, so a change shows.
HOST_SHIFT = timedelta(minutes=1)
# A guest's volume tied to the host's metrics by a closed table (§3.3): `/` is the OS disk (measured 12/11 on
# bree); the guest's total, the host's OS and data disks together. Any other mount point ties to no LUN by
# itself (DH5): its series is kept, never paired.
PAIRS = {"/": ("OS Disk Write Bytes/sec",),
         "_Total": ("OS Disk Write Bytes/sec", "Data Disk Write Bytes/sec")}
SERIES_KEPT = 48              # guest minutes kept (eight minutes, six volumes; `_kept`), the rest counted
FACILITIES = ("auth", "authpriv", "cron", "daemon", "syslog", "user", "local6")
FAMILIES = {"agent": "the Azure agent (waagent)", "cron": "cron",
            "mises_a_jour": "the package updates (apt, unattended-upgrades)"}
MEASURE = {"perf_minute_series": "to measure (DH13)", "perf_recurrence": "to measure (DH9)",
           "backup_writes": "to measure (DH2, DH9)", "guest_context": "to measure (F1e: each family's facility)",
           "ssh_logins": "to measure (DH8)", "host_vs_guest": "to measure (DH5 measured 12/11 on three points; DH13)"}
SOURCE = {"perf_minute_series": "Perf (the guest's agent)", "perf_recurrence": "Perf (the guest's agent)",
          "backup_writes": "Perf (the guest's agent), the vault's jobs (ARM)",
          "guest_context": "Syslog (the guest)", "ssh_logins": "Syslog (the guest)"}
NO_WORKSPACE = "no Log Analytics workspace configured (monitoring_backends): nothing is read"
BUDGET_HELD = ("not composed: the dossier's Log Analytics budget of the minute is held ({used} of {cap} queries, "
               "{env}); read again at the next pass with room")
BUDGET_OFF = "not composed: the dossier's queries of Log Analytics are off ({env}=0)"
UNKNOWN_SYSTEM = ("the VM's system is not read: under Windows, Syslog says nothing - an absence there is "
                  "never said empty")
FAILED = "the query did not complete: {}"
FAILED_LEAD = FAILED.split("{")[0]
WAITING_FAILED = ("{}: not read yet - its query failed while its window is open, a passing failure (throttled, the "
                  "service, a timeout); read again at the next mark")
SERVICE_SAYS = "{first} - the service says: {inner}"
# A why is kept to 300 characters (`dossier.fact`): FAILED's words, the first line, the service's inner error.
FIRST_CUT, FIRST_CUT_INNER, INNER_CUT, INNER_DEPTH = 200, 90, 160, 8
CODES_CUT, WHERE_CUT = 60, 30      # within INNER_CUT: the message keeps 65 characters at least
SHAPE = "the answer is not of the shape the query writes"
_MARK = re.compile(r"\{([a-z]+)\}")


# ── The queries ──────────────────────────────────────────────────────────────────────────────────────

def _utc(t: datetime) -> datetime:
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def bounds(read_id: str, t: datetime, now: datetime) -> tuple[datetime, datetime]:
    """The window of `read_id`, anchored on T: [T − lookback, T + ahead], its end never past `now`."""
    start, end = catalog.window(GUEST_READS[read_id], _utc(t))
    return start, min(end, _utc(now))


def _datetime(t: datetime) -> str:
    """A KQL datetime literal the code writes from a time it parsed, in UTC, to the second."""
    return f"datetime({_utc(t).strftime('%Y-%m-%dT%H:%M:%SZ')})"


def _horizon(rows: list) -> tuple[list, datetime | None]:
    """`perf_minute_series`' answer: its minutes, and its `Horizon` row — how far the table ingested this
    VM's samples (EH10), as the loop's reader reads it (`enquiry/lecteur.py`, `serie`)."""
    minutes, horizon = [], None
    for row in rows:
        if row.get("Minute") in (None, ""):
            horizon = catalog._when(row.get("Horizon")) or horizon
        else:
            minutes.append(row)
    return minutes, horizon


def _fill(query: str, marks: dict) -> str:
    """`query` with each `{mark}` the code wrote; a mark it did not write raises (never a hole)."""
    return _MARK.sub(lambda m: marks[m.group(1)], query)


def starts_of(jobs) -> list[datetime]:
    """The starts of the vault's `Backup` jobs, parsed (a text that is not a time is dropped), the last
    STARTS_MAX, in their order."""
    out = sorted({at for at in (catalog._when(j) for j in jobs or []) if at is not None})
    return out[-STARTS_MAX:]


def text(read_id: str, vm: str, t: datetime, now: datetime, starts=()) -> tuple[str, tuple[datetime, datetime]]:
    """(the KQL of `read_id` for the VM `vm`, its timespan): the VM's id checked then a literal (SEC4c), the
    window absolute. Raises kql.UnsafeValue when the VM's id is not one."""
    vm_lit = kql.literal(catalog.PARAMS["vm"].check(vm))
    read = GUEST_READS[read_id]
    start, end = bounds(read_id, t, now)
    if read_id == "backup_writes" and starts:
        start, end = max(start, starts[0] - MARGIN), min(end, starts[-1] + timedelta(minutes=BACKUP_AFTER_MIN + 1))
    marks = {"vm": vm_lit, "debut": _datetime(start), "fin": _datetime(end), "heure": str(_utc(t).hour),
             "jour": _datetime(_utc(t) - timedelta(hours=LOGIN_HOURS)), "apres": f"{BACKUP_AFTER_MIN}m",
             "departs": ", ".join(_datetime(s) for s in starts)}
    # The enquiry's own read (ENQ5a) is written as the loop's reader writes it; its horizon reads past its window.
    after = HORIZON_AFTER if read_id == SERIE else timedelta(0)
    return _fill(read.query, marks).strip(), (start - MARGIN, end + MARGIN + after)


def _room(budget) -> tuple[bool, str]:
    """One query on the dossier's own budget of Log Analytics (`read_budget.DOSSIER_LA`): taken, or refused
    with what held it — its count, its cap, its variable; 0: off, said."""
    if budget.take(1, WHO):
        return True, ""
    cap = budget.per_min()
    if not cap:
        return False, BUDGET_OFF.format(env=budget.env)
    return False, BUDGET_HELD.format(used=sum(budget.used().values()), cap=cap, env=budget.env)


def retry(reading: catalog.Reading) -> bool:
    """A read the budget held: read again at the next pass its budget has room (`dossier_pass.due_kql`)."""
    return reading.etat == catalog.REFUSEE and reading.why.startswith("not composed:")


def failed_open(reading: catalog.Reading) -> bool:
    """A read whose query failed while its window was open: waiting, read again at the next mark (DOS9) —
    never one the catalog found waiting on rows not yet ingested."""
    return reading.etat == catalog.EN_ATTENTE and reading.why.startswith(FAILED_LEAD)


def _rows(value) -> list | None:
    return value if isinstance(value, list) and all(isinstance(r, dict) for r in value) else None


def _one(read_id: str, vm: str, t: datetime, now: datetime, kql_run, budget, starts, system: str):
    read = GUEST_READS[read_id]
    if system and (why := catalog.says(read, system)):
        return catalog.Reading(read_id, catalog.SANS_OBJET, why=why), 0
    if read_id == "backup_writes" and not starts:
        return None, 0                        # nothing to cross: said by the fact, from the vault's state
    try:
        query, span = text(read_id, vm, t, now, starts)
    except kql.UnsafeValue as exc:
        return catalog.Reading(read_id, catalog.REFUSEE, why=f"the VM refused: {exc}"), 0
    ok, why = _room(budget)
    if not ok:
        return catalog.Reading(read_id, catalog.REFUSEE, why=why), 0
    try:
        rows = _rows(kql_run(query, span))
    except Exception as exc:
        if _utc(now) < done_at(read_id, t) and passing(exc):   # open, a passing failure: the next mark (DOS9)
            return catalog.Reading(read_id, catalog.EN_ATTENTE, why=FAILED.format(_failure(exc))), 1
        return catalog.Reading(read_id, catalog.ECHEC, why=FAILED.format(_failure(exc))), 1
    if rows is None:
        return catalog.Reading(read_id, catalog.ECHEC, why=SHAPE), 1
    if read_id == SERIE:
        minutes, ingested = _horizon(rows)
        got = catalog.outcome(read, minutes, system=system, at=_utc(t), now=_utc(now), ingere=ingested)
    else:
        got = catalog.outcome(read, rows, system=system, at=_utc(t), now=_utc(now))
    if got.etat == catalog.SANS_OBJET and got.why == catalog.UNKNOWN_SYSTEM:      # one wording, the dossier's
        got = catalog.Reading(read_id, catalog.SANS_OBJET, why=UNKNOWN_SYSTEM)
    return got, 1


def passing(exc: BaseException) -> bool:
    """A failure that may pass (DOS9): a 429, a 5xx, or no status at all (a timeout, the network cut) — read by
    its shape, as `_inner` reads its body (`rule_check.status_of`, no SDK imported, MC0). A 4xx other than 429
    (a 400 « BadArgumentError », a 403) fails the same at every mark: unreadable at once, its reason named."""
    status = status_of(exc)
    return status is None or status == 429 or status >= 500


def _first(exc: BaseException) -> str:
    return (str(exc).strip().splitlines() or [type(exc).__name__])[0]


def _inner(exc: BaseException) -> str:
    """What the service said beneath the first line of its refusal: the codes of its inner errors, in their
    order, the deepest one's message, its line and position when it names them — the API's body as azure-core's
    `HttpResponseError` carries it (`exc.error.innererror`), read by its shape, no SDK imported here (MC0).
    Empty when the failure carries none."""
    inner, codes, last = getattr(getattr(exc, "error", None), "innererror", None), [], None
    for _ in range(INNER_DEPTH):
        if not isinstance(inner, dict):
            break
        if inner.get("code"):
            codes.append(_line(inner["code"]))
        last, inner = inner, inner.get("innererror")
    if last is None:
        return ""
    message = _line(last.get("message") or "")
    where = ", ".join(f"{k} {_line(last[k])}" for k in ("line", "pos") if last.get(k) is not None)
    where = f" ({_cut(where, WHERE_CUT)})" if where else ""
    said = _cut(" > ".join(c for c in codes if c), CODES_CUT)
    lead = f"{said}: " if said and message else said            # no « : » with no code before it
    # The message cut, never its line and position: what says where the fault is stays whole (DOS9).
    return (lead + (_cut(message, INNER_CUT - len(lead) - len(where)) if message else "") + where).strip()


def _line(value) -> str:
    """A value of the service's body on one line, as text: no line break, no escape nor other control character
    (DOS9) — the codes, the message, the line and the position alike."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(value)).split())


def _failure(exc: BaseException) -> str:
    """Why a query failed: its first line (« (BadArgumentError) The request had some invalid properties ») and,
    when the service said more, what it said beneath it (`_inner`) — the fault named, never only its family."""
    inner = _cut(_inner(exc), INNER_CUT)
    if not inner:
        return _cut(_first(exc), FIRST_CUT)
    return SERVICE_SAYS.format(first=_cut(_first(exc), FIRST_CUT_INNER), inner=inner)


def run(ids, vm: str, t: datetime, now: datetime, *, kql_run=None, why_not: str = "", budget=None,
        starts=(), system: str = "") -> tuple[dict, int]:
    """({read id: catalog.Reading}, the queries made) for the reads `ids` of GUEST_READS on the VM `vm`. With
    no runner (`kql_run` None), each read is `refusee` with `why_not`. Never raises. `backup_writes` with no
    start is left out: its fact says the vault's state."""
    budget = budget or read_budget.DOSSIER_LA
    out, made = {}, 0
    for read_id in [i for i in GUEST_READS if i in ids]:
        if kql_run is None:
            out[read_id] = catalog.Reading(read_id, catalog.REFUSEE, why=why_not or NO_WORKSPACE)
            continue
        reading, n = _one(read_id, vm, t, now, kql_run, budget, starts, system)
        made += n
        if reading is not None:
            out[read_id] = reading
    return out, made


# ── The facts ────────────────────────────────────────────────────────────────────────────────────────

def done_at(read_id: str, t: datetime) -> datetime:
    read = GUEST_READS[read_id]
    return catalog.window(read, _utc(t))[1] + timedelta(seconds=read.latency_s)


def _state(reading: catalog.Reading, has: bool, read_id: str, t: datetime, now: datetime) -> str:
    """The state of the read a fact is drawn from: its own when it said nothing that can be read, else rows
    when the fact has something to say, else waiting while the window is open, else empty."""
    if reading.etat in (catalog.ECHEC, catalog.REFUSEE, catalog.NON_PERMISE, catalog.SANS_OBJET, catalog.EN_ATTENTE):
        return reading.etat
    if has:
        return catalog.LIGNES
    return catalog.EN_ATTENTE if _utc(now) < done_at(read_id, t) else catalog.VIDE


def _blind(read_id: str, system: str) -> bool:
    """The VM's system not read, and the read depends on it (`catalog.says`: Syslog, under Windows)."""
    return not system and bool(catalog.says(GUEST_READS[read_id], ""))


class _Draw:
    """The facts drawn from one pass's readings of Log Analytics."""

    def __init__(self, readings: dict, vm: str, t: datetime, now: datetime, starts, system: str = "") -> None:
        self.readings, self.vm, self.t, self.now, self.starts = readings, vm, t, now, starts
        self.system, self.lu_a = system, _utc(now).isoformat()

    def query(self, read_id: str) -> str:
        """The query as sent; a read not run (refused, without object) says so."""
        reading = self.readings[read_id]
        if reading.etat in (catalog.REFUSEE, catalog.SANS_OBJET):
            return f"not run: {_cut(reading.why, 300)}"
        try:
            return _cut(text(read_id, self.vm, self.t, self.now, self.starts)[0], 2000)
        except kql.UnsafeValue:
            return "none: the VM's id did not pass its check"

    def fact(self, code: str, id_: str, read_id: str, has: bool, said: str, valeurs=None, auteur: str = "") -> dict:
        reading = self.readings[read_id]
        state = _state(reading, has, read_id, self.t, self.now)
        blind = _blind(read_id, self.system)
        if blind and state == catalog.VIDE:     # catalog.says: an absence on an unknown system is no absence
            reading = catalog.Reading(read_id, catalog.SANS_OBJET, why=UNKNOWN_SYSTEM)     # this fact's: F4a, F4b share
            state = catalog.SANS_OBJET
        word = catalog.CARD_STATE[state]
        if blind and word == LU:                # rows are rows, whatever the system: kept, and said
            said += " (the VM's system not read)"
        common = dict(source=SOURCE[read_id], lecture=self.query(read_id), lu_a=self.lu_a,
                      auteur=auteur or GUEST_READS[read_id].author, mesure=MEASURE[read_id], etat_lecture=state)
        if word in (ILLISIBLE, SANS_OBJET):
            said = f"{SOURCE[read_id]}: not read - {reading.why}" if word == SANS_OBJET else f"{SOURCE[read_id]}: not read"
            out = fact(code, id_, etat=word, dit=said, pourquoi=reading.why, **common)
        elif word == EN_ATTENTE and failed_open(reading):      # its query failed, its window open (DOS9)
            out = fact(code, id_, etat=word, valeurs=valeurs, **common, dit=WAITING_FAILED.format(SOURCE[read_id]))
            out["pourquoi"] = _cut(reading.why, 300)        # `fact` keeps a why for the unreadable alone
        elif word == EN_ATTENTE:
            out = fact(code, id_, etat=word, valeurs=valeurs, **common,
                       dit=f"{SOURCE[read_id]}: nothing yet - its window is not closed, or its latency "
                           f"({GUEST_READS[read_id].latency_s} s) has not passed")
        else:
            open_ = _utc(self.now) < done_at(read_id, self.t)
            out = fact(code, id_, etat=word, valeurs=valeurs, **common,
                       dit=said + (" (window still open: read again)" if open_ and word == LU else ""))
        out["lecture_id"] = read_id
        return out


def _list(value) -> list:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return [value]
    return list(value) if isinstance(value, (list, tuple)) else []


def _num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _kept(serie: list[dict]) -> list[dict]:
    """The SERIES_KEPT minutes the dossier keeps, in their order (the volume that peaked highest first, PIC1):
    those of the volumes tied to the host (PAIRS) always among them — `host_vs_guest` reads them there, and a
    quiet `/` past the cut would say « no minute » of minutes that were read —, the others in the room left."""
    room = SERIES_KEPT - sum(1 for k in serie if k["volume"] in PAIRS)
    out = []
    for k in serie:
        if k["volume"] not in PAIRS:
            if room <= 0:
                continue
            room -= 1
        out.append(k)
    return out[:SERIES_KEPT]


def _series(d: _Draw) -> dict:
    rows = d.readings["perf_minute_series"].rows
    kept = [{"minute": str(r.get("Minute") or ""), "volume": str(r.get("InstanceName") or ""),
             "echantillons": r.get("Echantillons"), "moyenne_mbs": r.get("MoyenneMBs"), "max_mbs": r.get("MaxMBs"),
             "premier_pic": str(r.get("PremierPic") or ""), "pas_s": r.get("PasS")} for r in rows]
    vols = sorted({k["volume"] for k in kept})
    return d.fact("F2", "guest_series", "perf_minute_series", bool(rows),
                  f"guest's disk writes by minute, {len(vols)} volume(s) ({', '.join(vols[:4])}), from T - 5 to "
                  "T + 3 min: the mean of each minute, its peak, its samples" if rows else
                  "no disk-write sample of the guest from T - 5 to T + 3 min",
                  valeurs={"nombre": len(kept), "serie": _kept(kept), "volumes": vols[:SERIES_KEPT],
                           "ingere": d.readings["perf_minute_series"].ingere})


def _recurrence(d: _Draw) -> dict:
    rows = d.readings["perf_recurrence"].rows
    part = {p: [r for r in rows if r.get("Part") == p] for p in ("pic", "meme_heure", "couverture")}
    cover = (part["couverture"] or [{}])[0]
    peaks = sorted(part["pic"], key=lambda r: str(r.get("Heure") or ""))
    nights = sorted(part["meme_heure"], key=lambda r: str(r.get("Heure") or ""))
    samples = int(_num(cover.get("Echantillons")))
    vals = {"nombre": len(peaks), "liste": [{"heure": str(r.get("Heure") or ""), "volume": r.get("InstanceName"),
                                             "fenetres": r.get("Fenetres"), "max_mbs": r.get("MaxMBs")}
                                            for r in peaks[-LISTED:]],
            "meme_heure": [{"jour": str(r.get("Heure") or ""), "volume": r.get("InstanceName"),
                            "fenetres": r.get("Fenetres"), "max_mbs": r.get("MaxMBs")} for r in nights[-3 * LISTED:]],
            "couvert": {"de": str(cover.get("Premier") or ""), "a": str(cover.get("Dernier") or ""),
                        "echantillons": samples}, "jours": RECURRENCE_DAYS, "heure_utc": _utc(d.t).hour}
    reading = d.readings["perf_recurrence"]
    if reading.etat == catalog.LIGNES and (not part["couverture"] or "Echantillons" not in cover):
        d.readings["perf_recurrence"] = catalog.Reading("perf_recurrence", catalog.ECHEC, why=SHAPE)
    elif reading.etat == catalog.LIGNES and not samples:
        d.readings["perf_recurrence"] = catalog.Reading(
            "perf_recurrence", catalog.SANS_OBJET,
            why="no disk-write sample of this VM in Perf over the window: the counter is not collected")
    hours = {str(r.get("Heure"))[:13] for r in peaks}
    said = (f"over {RECURRENCE_DAYS} days, the rule would have fired on this VM in {len(hours)} hour(s)"
            + (f" (last: {peaks[-1].get('Heure')} on {peaks[-1].get('InstanceName')})" if peaks else "")
            + f"; the same hour ({_utc(d.t).hour:02d}h UTC) day after day: "
            + (", ".join(f"{str(r.get('Heure'))[:10]} {r.get('MaxMBs')} MB/s" for r in nights[-4:]) or "no sample")
            + f"; covered from {vals['couvert']['de'] or '?'} to {vals['couvert']['a'] or '?'}")
    return d.fact("F3a", "recurrence", "perf_recurrence", samples > 0, said, valeurs=vals)


def _vs_backup(d: _Draw, backup_state: str, backup_why: str) -> dict:
    if "backup_writes" not in d.readings:       # no start to cross: the vault's state says the fact's
        state = {catalog.LIGNES: catalog.VIDE, catalog.VIDE: catalog.VIDE}.get(backup_state, backup_state or catalog.REFUSEE)
        why = backup_why or "the vault's jobs are not read"
        if state in (catalog.ECHEC, catalog.REFUSEE, catalog.NON_PERMISE, catalog.SANS_OBJET):
            why = f"the vault's jobs are not read: {why}"
        d.readings["backup_writes"] = catalog.Reading("backup_writes", state, why=why)
    rows = d.readings["backup_writes"].rows
    by: dict[str, dict] = {}
    for r in rows:
        at = str(r.get("Depart") or "")
        cur = by.setdefault(at, {"depart": at, "max_mbs": None, "volume": ""})
        if _num(r.get("MaxMBs")) >= _num(cur["max_mbs"]):
            cur.update(max_mbs=r.get("MaxMBs"), volume=r.get("InstanceName"))
    crossed = [by[k] for k in sorted(by)]
    said = (f"{len(d.starts)} Backup job(s) of the vault over {RECURRENCE_DAYS} days, {len(crossed)} with guest samples "
            f"in the {BACKUP_AFTER_MIN} minutes after their start: "
            + "; ".join(f"{c['depart']} {c['max_mbs']} MB/s on {c['volume']}" for c in crossed[-4:])
            if crossed else f"no guest sample in the {BACKUP_AFTER_MIN} minutes after any Backup job of the vault "
                            f"over {RECURRENCE_DAYS} days")
    if not d.starts and "backup_writes" in d.readings and not rows:
        said = f"no Backup job of the vault over {RECURRENCE_DAYS} days: nothing to cross"
    return d.fact("F3b", "recurrence_vs_backup", "backup_writes", bool(crossed), said,
                  valeurs={"nombre": len(crossed), "liste": crossed[-LISTED:], "departs": len(d.starts)})


def _context(d: _Draw) -> dict:
    rows = d.readings["guest_context"].rows
    fams = {str(r.get("Famille")): r for r in rows if r.get("Famille")}
    cover = next((r for r in rows if not r.get("Famille") and "Facilites" in r), None)
    if d.readings["guest_context"].etat == catalog.LIGNES and cover is None:
        d.readings["guest_context"] = catalog.Reading("guest_context", catalog.ECHEC, why=SHAPE)
    cover = cover or {}
    read = sorted(str(f) for f in _list(cover.get("Facilites")))
    total = int(_num(cover.get("Total")))
    unseen = [FAMILIES[f] for f in FAMILIES if f not in fams]
    vals = {"familles": {f: {"lignes": r.get("Lignes"), "de": str(r.get("Premiere") or ""), "a": str(r.get("Derniere") or ""),
                             "exemples": [_cut(x, 160) for x in _list(r.get("Exemples"))[:3]]} for f, r in fams.items()},
            "facilites_lues": read[:20], "facilites_non_lues": [f for f in FACILITIES if f not in read],
            "non_vues": unseen, "lignes": total}
    said = ("said by the guest, forgeable: "
            + ("; ".join(f"{FAMILIES.get(f, f)} {r.get('Lignes')} line(s)" for f, r in fams.items()) or "none of its families")
            + (f"; not seen (not collected, or nothing written - never 'no update'): {', '.join(unseen)}" if unseen else "")
            + f"; facilities read: {', '.join(read) or 'none'}; not read: {', '.join(vals['facilites_non_lues']) or 'none'}")
    return d.fact("F1e", "guest_context", "guest_context", total > 0, said, valeurs=vals)


def _logins(d: _Draw) -> list[dict]:
    row = (d.readings["ssh_logins"].rows or [{}])[0]
    if d.readings["ssh_logins"].etat == catalog.LIGNES and "Acceptees" not in row:
        d.readings["ssh_logins"] = catalog.Reading("ssh_logins", catalog.ECHEC, why=SHAPE)
    accepted, n24, nn = int(_num(row.get("Acceptees"))), int(_num(row.get("Echecs24h"))), int(_num(row.get("EchecsNj")))
    accounts, addresses = _list(row.get("Comptes"))[:LISTED], _list(row.get("AdressesAcceptees"))[:LISTED]
    a = d.fact("F4a", "ssh_accepted", "ssh_logins", accepted > 0,
               (f"{accepted} 'Accepted' line(s) of sshd in Syslog over the last {LOGIN_HOURS} h, accounts "
                f"{', '.join(map(str, accounts))}, from {int(_num(row.get('SourcesAcceptees')))} address(es) "
                f"({', '.join(map(str, addresses))})") if accepted else
               f"no 'Accepted' line of sshd in Syslog from T - {LOGIN_HOURS} h to T - not 'nobody logged in'",
               valeurs={"nombre": accepted, "comptes": accounts, "adresses": addresses,
                        "sources": int(_num(row.get("SourcesAcceptees"))),
                        "de": str(row.get("PremiereAcceptee") or ""), "a": str(row.get("DerniereAcceptee") or "")})
    b = d.fact("F4b", "ssh_failed", "ssh_logins", bool(n24 or nn),
               f"sshd failures in Syslog: {n24} over the last {LOGIN_HOURS} h from {int(_num(row.get('Sources24h')))} "
               f"source(s); {nn} over {RECURRENCE_DAYS} days from {int(_num(row.get('SourcesNj')))} source(s)",
               valeurs={"24h": n24, "sources_24h": int(_num(row.get("Sources24h"))), "jours": RECURRENCE_DAYS,
                        "nombre": nn, "sources": int(_num(row.get("SourcesNj")))})
    return [a, b]


def facts(readings: dict, vm: str, t: datetime, now: datetime, *, starts=(), backup_state: str = "",
          backup_why: str = "", system: str = "") -> list[dict]:
    """The facts of KQL drawn from `readings` (those of this pass): only those whose read is among them.
    `backup_state`, `backup_why`: the state of the vault's jobs, which F3b says when it has no start to cross.
    A reading found to say nothing (an answer of another shape, a counter not collected, no start to cross)
    is replaced in `readings` by what it is: the pass keeps the state the fact says. `system`: the VM's, as
    the platform wrote it — unknown (""), a read that depends on it keeps its rows, said, and an absence there
    is `sans_objet`, never empty (`catalog.says`)."""
    d, out = _Draw(readings, vm, t, now, list(starts), system), []
    if SERIE in readings:
        out.append(_series(d))
    if "perf_recurrence" in readings:
        out.append(_recurrence(d))
    if "backup_writes" in readings or backup_state:
        out.append(_vs_backup(d, backup_state, backup_why))
    if "guest_context" in readings:
        out.append(_context(d))
    if "ssh_logins" in readings:
        out += _logins(d)
    return out


# ── F2: the host beside the guest, on the same minute ───────────────────────────────────────────────

def _minute(text) -> datetime | None:
    at = catalog._when(text)
    return at.replace(second=0, microsecond=0) if at is not None else None


def _host_at(host: list, metrics: tuple, minute: datetime) -> float | None:
    """The host's write at `minute`, in MB/s: the sum of `metrics`' averages there; None when none says it."""
    values = [_num(p.get("moyenne")) for p in host if p.get("metrique") in metrics and _minute(p.get("minute")) == minute
              and p.get("moyenne") is not None]
    return round(sum(values) / 1e6, 1) if values else None


def host_vs_guest(guest: dict | None, host: dict | None, now: datetime) -> dict | None:
    """F2's ratio, composed by the code from the guest's series (F2 `guest_series`) and the host's (DOS4's F2
    `host_metric`): for each minute m of a volume the closed table ties to the host (PAIRS), the guest's mean
    of the minute beside the host's mean of minute m + 1 (HOST_SHIFT, DH5) and their ratio — and the same
    minute's ratio, so a change of the shift shows (DH13). The same whatever the order the series came in
    (PIC1): the paired minutes are always kept (`_kept`), sorted here, and the volumes tied to no disk read on
    all their names (`volumes`). None when neither is in the dossier yet."""
    if not guest or not host:
        return None
    common = dict(source="the guest's series (Perf) and the host's (Azure Monitor)", auteur="glorfindel",
                  lecture="composed from F2 guest_series and F2 host_metric", lu_a=_utc(now).isoformat(),
                  mesure=MEASURE["host_vs_guest"])
    for side, f in (("guest", guest), ("host", host)):
        if f.get("etat") in (ILLISIBLE, SANS_OBJET):
            return {**fact("F2", "host_vs_guest", etat=ILLISIBLE, dit="host beside guest: not composed",
                           pourquoi=f"the {side}'s series is not read: {f.get('pourquoi') or f.get('dit')}", **common),
                    "lecture_id": "perf_minute_series"}
    if EN_ATTENTE in (guest.get("etat"), host.get("etat")):
        return {**fact("F2", "host_vs_guest", etat=EN_ATTENTE, dit="host beside guest: a series is not complete yet",
                       **common), "lecture_id": "perf_minute_series"}
    points = _dict(host.get("valeurs")).get("serie") or []
    serie = _dict(guest.get("valeurs")).get("serie") or []
    names = _dict(guest.get("valeurs")).get("volumes") or [g.get("volume") for g in serie]   # before PIC1: no names
    pairs, unpaired = [], {str(v) for v in names} - set(PAIRS)
    for g in serie:
        metrics, m = PAIRS.get(str(g.get("volume"))), _minute(g.get("minute"))
        if not metrics or m is None:
            continue
        mean = _num(g.get("moyenne_mbs"))
        shifted, same = _host_at(points, metrics, m + HOST_SHIFT), _host_at(points, metrics, m)
        pairs.append({"volume": g.get("volume"), "minute_invite": m.isoformat(), "moyenne_invite_mbs": mean,
                      "max_invite_mbs": g.get("max_mbs"), "minute_hote": (m + HOST_SHIFT).isoformat(),
                      "moyenne_hote_mbs": shifted,
                      "rapport": round(shifted / mean, 2) if shifted is not None and mean > 0 else None,
                      "rapport_meme_minute": round(same / mean, 2) if same is not None and mean > 0 else None})
    pairs.sort(key=lambda p: (p["volume"], p["minute_invite"]))
    both = [p for p in pairs if p["rapport"] is not None]
    said = ("host beside guest, the host's minute one after the guest's (DH5; its stability, DH13, to measure): "
            + "; ".join(f"{p['volume']} {p['minute_invite'][11:16]} guest {p['moyenne_invite_mbs']} MB/s, host "
                        f"{p['minute_hote'][11:16]} {p['moyenne_hote_mbs']} MB/s (x{p['rapport']})"
                        for p in sorted(both, key=lambda p: -p["moyenne_invite_mbs"])[:3])
            if both else "host beside guest: no minute where both say a write")
    if unpaired:
        said += f"; tied to no disk of the host (DH5): {', '.join(sorted(unpaired))}"
    return {**fact("F2", "host_vs_guest", etat=LU if both else VIDE, dit=said,
                   valeurs={"nombre": len(both), "minutes": pairs[:SERIES_KEPT], "decalage_s": int(HOST_SHIFT.total_seconds()),
                            "sans_lien": sorted(unpaired)}, **common), "lecture_id": "perf_minute_series"}
