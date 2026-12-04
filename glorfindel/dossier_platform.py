"""The dossier's facts of the platform (DOS4, #1138; `docs/design/dossier-isolation.md` §3.2, §3.3, §3.6): what
the reads of Azure (`glorfindel/enquiry/platform.py`, made by the provider's adapter) said, as facts in the
form of `glorfindel/dossier.py` — F1a (the vault's job), F1b (the extensions: their writes in the log, the
platform's; their state in the instance view, the guest's), F1c (a start, a restart, a redeploy), F1d
(the health: its events, the availability now, the planned maintenance; `ServiceHealth` without object),
F2 (the host's series, for DOS5 to set against the guest's), F5a (Glorfindel's own gestures, their
duration by `operationId`), and F6g once the system is read in the VM's model.

**A fact says the state of its read.** A read `echec` or `refusee` makes every fact drawn from it
`illisible`, with the read's reason — never `vide`. A read that answered: a fact with rows is `lu`; with
none, `vide` only once its window is closed and its source's latency passed, `en_attente` before
(`complete`). Each fact names its read's author (`Read.author`: the first code to read it) and its
measure (`à mesurer`, with its DH). Composed by the code, never a verdict; nothing here reaches the
model, the signal or a gate. No call: the readings are given.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

from glorfindel.dossier import (
    EN_ATTENTE, ILLISIBLE, LISTED, LU, SANS_OBJET, VIDE, WINDOWS_ONLY, _cut, _dict, fact,
)
from glorfindel.enquiry import catalog
from glorfindel.enquiry.guest import GUEST_READS
from glorfindel.enquiry.platform import PLATFORM_READS

# DOS5: the dossier's reads of Log Analytics (glorfindel/enquiry/guest.py) beside those of ARM — one window,
# one latency, one settling for both.
ALL_READS = {**PLATFORM_READS, **GUEST_READS}
POINTS_KEPT = 60              # DOS5: the host's points kept in F2 for the guest's series beside them

MEASURE = {"activity_window": "to measure (DH1)", "backup_jobs": "to measure (DH2)",
           "instance_view": "to measure (DH3)", "host_metrics": "to measure (DH4, DH13)",
           "resource_health": "to measure (DH7)"}
_SOURCE = {"activity_window": "the activity log (ARM)", "backup_jobs": "the vault's jobs (ARM)",
           "instance_view": "the VM's model and instance view (ARM)",
           "host_metrics": "Azure Monitor, the host's metrics (ARM)",
           "resource_health": "Resource Health (ARM)"}
_OWN_ENV = ("AZURE_CLIENT_ID", "GLORFINDEL_OWN_CALLERS")
_EXTENSION_OPS = ("microsoft.compute/virtualmachines/extensions/write",
                  "microsoft.compute/virtualmachines/extensions/delete")
_BOOT_OPS = tuple(f"microsoft.compute/virtualmachines/{op}/action"
                  for op in ("start", "restart", "redeploy", "deallocate", "poweroff", "reapply"))
JOB_BEFORE, JOB_AFTER = timedelta(minutes=30), timedelta(minutes=10)      # F1a's window, §3.2


def done_at(read_id: str, t: datetime) -> datetime:
    """When `read_id`'s window is closed and its source's latency passed: the end of its window anchored
    on T, plus its latency. What it has not given then, it will not give."""
    read = ALL_READS[read_id]
    return catalog.window(read, t)[1] + timedelta(seconds=read.latency_s)


def complete(read_id: str, t: datetime, now: datetime) -> bool:
    """Whether `read_id` is complete at `now` (`done_at`)."""
    return now >= done_at(read_id, t)


# DOS4 (review): the dossier is settled when its LAST read is complete — the activity log, its window to
# T + 30 min and its latency of 300 s: T + 35 min. Its last reading again is then, so a log with no event
# is said empty, never left waiting; the marks before it (T + 5, T + 15 min, §4.5) catch what arrives
# sooner. One mark derived from the reads, rather than a fixed one: a read whose window or latency
# changes moves it with it.
SETTLE_S = max(int(r.ahead.total_seconds()) + r.latency_s for r in PLATFORM_READS.values())
MARKS_S = (300, 900, SETTLE_S)


def next_mark(t: datetime, now: datetime) -> datetime | None:
    """The next moment the reads still open are read again (a mark of MARKS_S after `now`), or None."""
    return next((t + timedelta(seconds=m) for m in MARKS_S if t + timedelta(seconds=m) > now), None)


def own_ids(reading=None) -> tuple[frozenset[str], str]:
    """Who Glorfindel is on Azure, as the door reads it (LEV2): AZURE_CLIENT_ID, GLORFINDEL_OWN_CALLERS, read
    here, and its token's ids, which the provider's reading of the activity log gives (DOS10, `Reading.own` —
    on Imladris a managed identity, no AZURE_CLIENT_ID). With why its token could not be read ("" when it was,
    or when the provider says nothing): the configured ids then alone, never erased."""
    why = str(getattr(reading, "own_why", "") or "")
    out: set[str] = set()
    for name in _OWN_ENV:
        out |= {p.strip().lower() for p in (os.environ.get(name) or "").split(",") if p.strip()}
    out |= {str(i).strip().lower() for i in getattr(reading, "own", None) or () if str(i).strip()}
    return frozenset(out), why


def _when(text) -> datetime | None:
    return catalog._when(text)


def _of(read_id: str, f: dict) -> dict:
    """The fact, with the read it comes from (`lecture_id`): the settling tells by it whether its window
    was closed at its last reading."""
    f["lecture_id"] = read_id
    return f


class _Facts:
    """The facts drawn from one pass's readings."""

    def __init__(self, readings: dict, t: datetime, now: datetime) -> None:
        self.readings, self.t, self.now, self.lu_a = readings, t, now, now.isoformat()

    def _common(self, read_id: str, reading) -> dict:
        read = PLATFORM_READS[read_id]
        return dict(source=_SOURCE[read_id], lecture=_cut(read.query, 400), lu_a=self.lu_a,
                    auteur=read.author, mesure=MEASURE[read_id])

    def drawn(self, code: str, id_: str, read_id: str, rows: list, dit, valeurs=None, auteur: str = "",
              also: str = "") -> dict:
        """A fact drawn from `rows` of `read_id`'s reading: its read's state when it said nothing. `also`:
        what its `dit` says after, whatever its rows (DOS10: the token unreadable), a read not made aside."""
        reading = self.readings[read_id]
        common = self._common(read_id, reading)
        if auteur:
            common["auteur"] = auteur
        if reading.etat in (catalog.ECHEC, catalog.REFUSEE, catalog.NON_PERMISE, catalog.SANS_OBJET):
            return fact(code, id_, etat=catalog.CARD_STATE[reading.etat], etat_lecture=reading.etat,
                        dit=f"{_SOURCE[read_id]}: not read", pourquoi=reading.why, **common)
        listed = rows[:LISTED]
        vals = {"nombre": len(rows), "liste": listed, **(valeurs or {})}
        if rows:
            again = None if complete(read_id, self.t, self.now) else next_mark(self.t, self.now)
            open_ = f" (window still open: read again around {again:%H:%M} UTC)" if again else ""
            return _of(read_id, fact(code, id_, etat=LU, etat_lecture=catalog.LIGNES, dit=dit(rows) + open_ + also,
                                     valeurs=vals, **common))
        if complete(read_id, self.t, self.now):
            return _of(read_id, fact(code, id_, etat=VIDE, etat_lecture=catalog.VIDE, dit=dit(rows) + also, valeurs=vals,
                                     **common))
        latency = PLATFORM_READS[read_id].latency_s
        return _of(read_id, fact(code, id_, etat=EN_ATTENTE, etat_lecture=catalog.EN_ATTENTE, valeurs=vals, **common,
                                 dit=f"{_SOURCE[read_id]}: nothing yet, its window not closed or its latency "
                                     f"({latency} s) not passed" + also))

    def events(self, ops=(), category: str = "") -> list:
        rows = self.readings["activity_window"].rows if "activity_window" in self.readings else []
        return [r for r in rows if (not ops or str(r.get("operation") or "").lower() in ops)
                and (not category or str(r.get("category") or "").lower() == category)]


def _ops_of(rows: list) -> list[dict]:
    """Events grouped by `operationId`: the first `Started`, the last state, the duration between."""
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r.get("operation_id") or f"{r.get('operation')}|{r.get('at')}", []).append(r)
    out = []
    for op_id, group in by.items():
        group.sort(key=lambda r: r.get("at") or "")
        started = next((r for r in group if str(r.get("status")).lower() == "started"), group[0])
        last = group[-1]
        a, b = _when(started.get("at")), _when(last.get("at"))
        out.append({"operation": started.get("operation"), "resource": _cut(started.get("resource")),
                    "operation_id": str(op_id)[:80], "debut": started.get("at"), "fin": last.get("at"),
                    "statut": last.get("status"), "ids": last.get("ids") or [],
                    **({"duree_s": round((b - a).total_seconds())} if a and b else {})})
    return sorted(out, key=lambda o: o["debut"] or "")


def platform_facts(readings: dict, t: datetime, now: datetime) -> list[dict]:
    """The facts of the platform from `readings` ({read id: catalog.Reading}, those of this pass)."""
    f, out = _Facts(readings, t, now), []
    if "backup_jobs" in readings:
        jobs = readings["backup_jobs"].rows
        near = [dict(j, ecart_s=round((_when(j["start"]) - t).total_seconds())) for j in jobs
                if _when(j.get("start")) and t - JOB_BEFORE <= _when(j["start"]) <= t + JOB_AFTER]
        backups = [j["start"] for j in jobs if str(j.get("operation")).lower() == "backup"]
        out.append(f.drawn("F1a", "backup_job", "backup_jobs", near, valeurs={"sauvegardes_10j": backups[-40:]},
                           dit=lambda r: (f"{len(r)} job(s) of the vault from T − 30 min to T + 10 min: "
                                          + "; ".join(f"{j['operation']} {j['status']} started at {j['start']} "
                                                      f"({j['ecart_s']:+d} s from T)" for j in r[:3]))
                           if r else "no job of the vault from T − 30 min to T + 10 min. A backup's time "
                                     "is predictable: an attack can fit itself to it"))
    if "activity_window" in readings:
        ext = _ops_of(f.events(_EXTENSION_OPS))
        out.append(f.drawn("F1b", "extensions_log", "activity_window", ext,
                           dit=lambda r: f"{len(r)} extension write(s) in the activity log in the window"
                           if r else "no extension write in the activity log from T − 30 to T + 30 min"))
        boots = _ops_of(f.events(_BOOT_OPS))
        out.append(f.drawn("F1c", "reboot", "activity_window", boots,
                           dit=lambda r: "; ".join(f"{o['operation'].rsplit('/', 2)[-2]} {o['statut']} at {o['debut']}"
                                                   for o in r[:3]) if r else
                           "no start, restart nor redeploy in the activity log in the window"))
        health = _ops_of(f.events(category="resourcehealth"))
        out.append(f.drawn("F1d", "health_events", "activity_window", health,
                           dit=lambda r: f"{len(r)} health event(s) of the VM in the window" if r
                           else "no health event of the VM in the activity log in the window"))
        out.append(_own_operations(f))
    if "instance_view" in readings:
        view = (readings["instance_view"].rows or [{}])[0]
        exts = view.get("extensions") or []
        out.append(f.drawn("F1b", "extensions_view", "instance_view", exts,
                           dit=lambda r: "the extensions' state, said by the VM's agent (the guest): "
                                         + "; ".join(f"{e['name']} {(e['states'] or [{}])[-1].get('code', '?')}"
                                                     for e in r[:4]) if r else
                           "no extension in the instance view (said by the VM's agent)"))
        m = view.get("maintenance")
        out.append(f.drawn("F1d", "maintenance", "instance_view", [m] if m else [], auteur=catalog.PLATFORM,
                           dit=lambda r: f"planned maintenance: {r[0]}" if r
                           else "no planned maintenance in the instance view"))
    if "resource_health" in readings:
        out.append(f.drawn("F1d", "availability", "resource_health", readings["resource_health"].rows,
                           dit=lambda r: f"availability according to Azure: {r[0]['etat']}"
                                         + (f" ({r[0]['raison']})" if r[0].get("raison") else "") if r
                           else "Resource Health says nothing of the VM"))
        out.append(fact("F1d", "service_health", etat=SANS_OBJET, source="ServiceHealth (subscription)",
                        lecture="none", lu_a=f.lu_a, auteur=catalog.PLATFORM, mesure=MEASURE["resource_health"],
                        dit="ServiceHealth lives at the subscription's level: not applicable under the group's Reader, "
                            "no right is asked (§3.2)"))
    if "host_metrics" in readings:
        points = readings["host_metrics"].rows
        out.append(f.drawn("F2", "host_metric", "host_metrics", points, valeurs={"serie": points[:POINTS_KEPT]},
                           dit=lambda r: f"{len(r)} point(s) of the host, by the minute, from T − 5 to T + 3 min (the "
                                         "ratio to the guest, a minute shifted: DOS5)" if r
                           else "the host gives no disk write point from T − 5 to T + 3 min"))
    return out


def _own_operations(f: _Facts) -> dict:
    """F5a: Glorfindel's own gestures on the VM since T − 1 min, their duration by operationId."""
    reading = f.readings["activity_window"]
    mine, why = own_ids(reading)
    if not mine and reading.etat in (catalog.LIGNES, catalog.VIDE, catalog.EN_ATTENTE):
        return fact("F5a", "own_operations", etat=ILLISIBLE, **f._common("activity_window", reading),
                    dit="Glorfindel's gestures not recognised",
                    pourquoi="Glorfindel's identity is not known to the watch (AZURE_CLIENT_ID, "
                             "GLORFINDEL_OWN_CALLERS, its token)" + (f": {why}" if why else ""))
    since = f.t - timedelta(minutes=1)
    rows = [r for r in f.events() if mine & set(r.get("ids") or []) and (_when(r.get("at")) or since) >= since]
    ops = _ops_of(rows)
    # DOS10: a token unreadable leaves the configured ids, alone — said with what they recognise, a read still
    # open included.
    alone = f" ({why}: Glorfindel known by its configured ids alone)" if why else ""
    return f.drawn("F5a", "own_operations", "activity_window", ops, valeurs={"jeton": why} if why else None,
                   dit=lambda r: "; ".join(f"{o['operation']} {o['statut']}"
                                           + (f" in {o['duree_s']} s" if "duree_s" in o else "")
                                           for o in r[:4]) if r else
                   "no gesture of Glorfindel on the VM in the activity log since T", also=alone)


def system_of(readings: dict) -> str:
    """The VM's system, read in its model (the platform's word), or ""."""
    reading = readings.get("instance_view")
    if reading is None or reading.etat != catalog.LIGNES:
        return ""
    return str((reading.rows or [{}])[0].get("systeme") or "")


def with_system(model_inputs: dict, system: str) -> dict:
    """F6g once the VM's system is read (step 0 could not, with no call): each empty read of the Process
    counter said by the catalogue's rule for that system — sans objet under Linux, empty under Windows."""
    if not system or model_inputs.get("code") != "F6g":
        return model_inputs
    vals = _dict(model_inputs.get("valeurs"))
    items = []
    for item in vals.get("requetes") or []:
        item = dict(item)
        if item.get("requete") in WINDOWS_ONLY and not item.get("lignes") and item.get("etat") != ILLISIBLE:
            why = catalog.says(catalog.READS[item["requete"]], system)
            item.update({"etat": SANS_OBJET, "pourquoi": why} if why else {"etat": VIDE})
            if not why:
                item.pop("pourquoi", None)
        items.append(item)
    return {**model_inputs, "valeurs": {**vals, "systeme": system, "systeme_lu_dans": "the VM's model (ARM)",
                                        "requetes": items}}
