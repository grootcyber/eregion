"""The dossier of an isolation, as the console shows it (DOS6, #1320; `docs/design/dossier-isolation.md` §4.2, §11).

The watch writes the dossier (`glorfindel/dossier.py`, its reads `glorfindel/dossier_pass.py`); the console reads it,
never writes it. Here, a dossier becomes what a card shows:
- **a line at a glance**, composed by the code: one segment per family of facts (F1 the platform, F2 the host, F3
  the recurrence, F4 the logins, F5 after the action, F6 the decision), each with its state. Its lead fact speaks
  first — the first of its declared order that applies, read or empty: « no job of the vault » is a fact —, its first
  sentence, then what the family lacks, counted and named (« 1 of 10 unreadable (guest_context) », DOS11). Its lead
  itself missing, the family says its worst state: « unreadable », « waiting » and for how long since the signal,
  « not composed: ceiling reached »;
- **since the decision** (DOS11): beside each read the card's enquiry left open, what the dossier read of the same
  source since (`since_decision`) — the watch's text is never rewritten;
- **the detail**: each fact, its sentence, its source, its query, its author, its state, the time of its reading,
  and « to measure » when it is;
- **its reads**: where the reads of Azure are (to make, waiting for their budget, not composed, made, settled, none
  for a detection attributed to no VM).

**The states, said as they are** — read, empty, not applicable, unreadable (with why), waiting, not composed. An
unknown state, an entry of another shape, a file that cannot be read: unreadable, never empty, never absent.

**Where.** On the isolated state of `/api/state` (`for_isolation`: the dossier of that isolation), and on each card
of the cycle (`with_dossiers`: by the card's signal and VM; a card of the drain followed by the reassertion, by its
VM's isolation). `None` when there is no dossier: a card never breaks on one absent.

Everything here is data for the page, which writes it through its escape (`_attr`, #254): a fact's sentence holds
what Azure or the guest wrote. Out of `eregion_console/api.py`, which holds its ceiling (WCH1).
"""
from __future__ import annotations

import os
import re
import stat
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from glorfindel import dossier
from glorfindel.dossier import EN_ATTENTE, ILLISIBLE, LU, SANS_OBJET, VIDE
from glorfindel.enquiry.catalog import GUEST_FORGEABLE, GUEST_PROVOCABLE, PLATFORM

# The states a fact can have (the dossier's keys, §3.1), and the console's word for each.
NOT_COMPOSED = "non_compose"
WORDS = {LU: "read", VIDE: "empty", SANS_OBJET: "not applicable", ILLISIBLE: "unreadable", EN_ATTENTE: "waiting",
         NOT_COMPOSED: "not composed"}
# In a segment, the state that speaks for its family: what a human must not miss first.
RANK = (ILLISIBLE, NOT_COMPOSED, EN_ATTENTE, LU, VIDE, SANS_OBJET)
FAMILIES = (("F1", "Platform"), ("F2", "Host"), ("F3", "Recurrence"), ("F4", "Logins"), ("F5", "After the action"),
            ("F6", "Decision"))
# The fact that speaks for its family when all is read (§4.2's line on bree): the backup, the host beside the
# guest, the recurrence, the accepted logins, the drain, the decision.
LEADS = {"F1": ("backup_job", "reboot", "health_events", "extensions_log", "availability", "guest_context"),
         "F2": ("host_vs_guest", "host_metric", "guest_series"),
         "F3": ("recurrence", "recurrence_vs_backup", "past_cards"),
         "F4": ("ssh_accepted", "ssh_failed", "model_saw_auth"),
         "F5": ("drain", "own_operations", "verification"),
         "F6": ("decision", "model", "gates")}
# DOS11 (Jonathan 16/12, the card of ephemeral-b): one fact unreadable out of ten hid the one that settles, the vault's
# job « empty ». The lead speaks first, its first sentence; what the family lacks follows, counted by state, named
# when one or two.
MISSING = (ILLISIBLE, NOT_COMPOSED, EN_ATTENTE)
MISSING_NAMED, MISSING_MAX = 2, 120
_SENTENCE = re.compile(r"\.\s+(?=[A-Z\u00c0-\u00d6\u00d8-\u00de])")
AUTHORS = {"glorfindel": "Glorfindel", PLATFORM: "the platform", GUEST_PROVOCABLE: "the guest, provocable",
           GUEST_FORGEABLE: "the guest, forgeable"}
# Where the reads of Azure are (`lectures.etat`, glorfindel/dossier_pass.py).
READS = {"a_faire": "reads of Azure: not made yet",
         "attente_budget": "reads of Azure waiting for the dossier's ARM budget",
         "non_composees": "reads of Azure not composed: ceiling reached",
         "faites": "reads of Azure made",
         "reglees": "reads of Azure settled",
         "sans_lecture": "no read of Azure: the detection is attributed to no VM"}
BEFORE_READS = "written before the reads of Azure: the facts of the cycle only"
CEILING = "not composed: ceiling reached"
OFF = "not composed: off"
SAID_MAX, LEAD_MAX, WHY_MAX, QUERY_MAX, FACTS_MAX = 600, 90, 300, 2000, 80
DRAIN_FOLLOW = "reassert-drain:"          # escalations._DRAIN_FOLLOW: a card of the drain the reassertion follows
PROPOSAL_BEFORE_S = 24 * 3600             # an isolation approved from its card: that card's dossier, this far back
# The dossiers read, by their stat — least recently used out first, far above what the retention keeps (30 days
# after a lift, a dossier per isolation or proposal); a file over FILE_MAX is refused at its stat, said.
CACHE_MAX = 2000
FILE_MAX = 1_000_000
_CACHE: OrderedDict[str, tuple[tuple, dict | None]] = OrderedDict()
# SEC-M r2: the console's routes read off its loop, in several threads at once — the cache held under this lock (a
# name evicted between `get` and `move_to_end` was a KeyError, a 500); the file itself read outside it.
_CACHE_LOCK = threading.Lock()


def _text(value, n: int) -> str:
    text = str(value if value is not None else "")
    return text if len(text) <= n else text[: n - 1] + "…"


def _when(text) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo is not None else None


def _off(why: str) -> bool:
    """A budget turned off, not held: its reason names its variable at 0 (`…=0`), or says « off » (DOS4, DOS5)."""
    return bool(re.search(r"=0(?!\d)", str(why or "")) or re.search(r"\boff\b", str(why or ""), re.I))


def _not_composed(why: str) -> str:
    """The word of a read a budget did not let through: « off » when it is turned off, never « ceiling reached »."""
    return OFF if _off(why) else CEILING


def _held(why: str) -> bool:
    """A reason that says a budget held the read: « not composed », as the dossier writes it (DOS5)."""
    return str(why or "").lower().startswith("not composed")


def _measure(value) -> tuple[str, bool]:
    """(what the fact says of its measure, in English; whether it is still to measure). The dossier writes
    `local` for a fact of the cycle, and « to measure » with its DH for the others (DOS4 in French, DOS5 in
    English): any other measure is one still to make, whatever its language — the side that never claims one."""
    text = str(value or "")
    head, _, rest = text.partition("(")
    if head.strip().lower() in ("", "local"):
        return text, False
    return ("to measure (" + rest) if rest else "to measure", True


def fact_view(f, reads_state: str = "") -> dict:
    """One fact as the card shows it. An entry of another shape, an unknown state: unreadable, never empty."""
    if not isinstance(f, dict):
        return {"code": "?", "id": "?", "state": ILLISIBLE, "word": WORDS[ILLISIBLE], "said": "",
                "why": "an entry of the dossier of another shape", "source": "", "query": "", "author": "",
                "read_at": "", "measure": "", "to_measure": False, "read_state": ""}
    etat, why = str(f.get("etat") or ""), _text(f.get("pourquoi"), WHY_MAX)
    if etat not in WORDS or etat == NOT_COMPOSED:
        etat, why = ILLISIBLE, f"unknown state '{_text(etat, 40)}'" + (f": {why}" if why else "")
    elif etat == ILLISIBLE and not why:
        why = "no reason said"
    if etat == ILLISIBLE and (_held(why) or ((f.get("code"), f.get("id")) == ("F1", "platform_reads")
                                              and reads_state == "non_composees")):
        etat = NOT_COMPOSED
    measure, to_measure = _measure(f.get("mesure"))
    author = str(f.get("auteur") or "")
    return {"code": _text(f.get("code"), 12), "id": _text(f.get("id"), 60), "state": etat,
            "word": _not_composed(why) if etat == NOT_COMPOSED else WORDS[etat],
            "said": _text(f.get("dit"), SAID_MAX), "why": why, "source": _text(f.get("source"), 200),
            "query": _text(f.get("lecture"), QUERY_MAX), "author": AUTHORS.get(author, _text(author, 60)),
            "read_at": _text(f.get("lu_a"), 40), "measure": _text(measure, 120), "to_measure": to_measure,
            "read_state": _text(f.get("etat_lecture"), 20)}


def _waited(t: datetime | None, now: datetime) -> str:
    if t is None:
        return ""
    minutes = int(max(0.0, (now - t).total_seconds()) // 60)
    return f", {minutes} min"


def _sentence(text) -> str:
    """A fact's first sentence: what the line takes of it — the rest stays in the detail (DOS11)."""
    return _SENTENCE.split(str(text or ""), maxsplit=1)[0].strip()


def _lead(code: str, facts: list[dict]) -> dict | None:
    """The fact that speaks for its family (DOS11, Jonathan 16/12): the first of its declared order (LEADS, then the
    others as the dossier holds them) that applies. Read or empty, it speaks — empty is a fact, « no job of the
    vault »; missing (unreadable, waiting, not composed), none does: no fact further on speaks in its place."""
    order = [f for i in LEADS.get(code, ()) for f in facts if f["id"] == i]
    order += [f for f in facts if all(f is not o for o in order)]
    first = next((f for f in order if f["state"] != SANS_OBJET), None)
    return first if first is not None and first["state"] in (LU, VIDE) else None


def _missing(facts: list[dict], t: datetime | None, now: datetime) -> str:
    """What the family lacks, after its lead (DOS11): counted by state, each with its word; named when one or two."""
    out = []
    for state in MISSING:
        mine = [f for f in facts if f["state"] == state]
        if not mine:
            continue
        word = WORDS[state]
        if state == NOT_COMPOSED:
            held = [f["word"] for f in mine]
            word = CEILING if CEILING in held else held[0]
        elif state == EN_ATTENTE:
            word += _waited(t, now).replace(",", "")
        count = f"{len(mine)} of {len(facts)}" if not out else str(len(mine))
        names = f" ({', '.join(f['id'] for f in mine)})" if len(mine) <= MISSING_NAMED else ""
        out.append(f"{count} {word}{names}")
    return _text(", ".join(out), MISSING_MAX)


def _segment(code: str, label: str, facts: list[dict], t: datetime | None, now: datetime) -> dict:
    """One family's segment of the line at a glance: the state that speaks for it, and what it says — its lead
    fact's first sentence then what it lacks (DOS11), or, its lead missing, its worst state as it is."""
    states = [f["state"] for f in facts]
    state = next(s for s in RANK if s in states)
    lead = _lead(code, facts)
    if lead is not None:
        said = _text(_sentence(lead["said"]), LEAD_MAX) or WORDS[lead["state"]]
        return {"family": code, "label": label, "state": state, "said": said, "lead": lead["state"],
                "missing": _missing(facts, t, now)}
    if state == ILLISIBLE:
        n = states.count(ILLISIBLE)
        said = WORDS[ILLISIBLE] + (f" ({n} of {len(facts)})" if len(facts) > 1 else "")
    elif state == NOT_COMPOSED:          # held by a ceiling, or the budget turned off: as its facts say
        held = [f["word"] for f in facts if f["state"] == NOT_COMPOSED]
        said = CEILING if CEILING in held else held[0]
    elif state == EN_ATTENTE:
        said = WORDS[EN_ATTENTE] + _waited(t, now)
    else:
        said = WORDS[state]
    return {"family": code, "label": label, "state": state, "said": said, "lead": "", "missing": ""}


def glance(facts: list[dict], t: datetime | None, now: datetime) -> list[dict]:
    """The line at a glance: one segment per family the dossier holds, in their order."""
    out = []
    for code, label in FAMILIES:
        mine = [f for f in facts if str(f.get("code") or "").startswith(code)]
        if mine:
            out.append(_segment(code, label, mine, t, now))
    loose = [f for f in facts if not str(f.get("code") or "").startswith(tuple(c for c, _ in FAMILIES))]
    if loose:
        out.append(_segment("?", "Other", loose, t, now))
    return out


# DOS11 (Jonathan 16/12): since the decision. Happened says the decision's words, never rewritten: « vault_jobs
# (en_attente) … rien n'en est dit », while the dossier, settled 15 min later, read the vault's jobs. Each read the
# card's enquiry left open (its `trous`) faces the fact of the dossier that reads the same source on a window that
# holds the enquiry's — checked one by one (16/12):
SINCE = {"vault_jobs": "backup_job",                # the vault's jobs of the VM (ARM): T − 30 → T + 10 min ⊇ T − 30 → T
         "perf_minute_series": "guest_series",      # the same read (glorfindel/dossier_guest.py, its SERIE)
         "successful_auth_from_ip": "ssh_accepted"}  # sshd's « Accepted » lines in Syslog: 24 h ⊇ the 5 min of the IP
# A pair whose fact reads more than the enquiry's read — every address, where the enquiry kept the detection's (the
# relecture of DOS11): its fact empty answers (no « Accepted » at all, so none from the IP); read, it is no answer — its
# reach said in its place, never « the IP logged in » (its addresses, cut on the line, stay in the dossier's fact).
WIDER = {"successful_auth_from_ip": "dossier: 'Accepted' lines over 24 h from every address — the IP's not told apart"}
# Left out, « not read by the dossier »: vault_activity (the dossier reads the VM's activity log, never the vault's),
# heartbeat_gap (no Heartbeat), top_write_processes and backup_agent_check (the Process counter), root_commands (sudo;
# guest_context reads the agent, cron, the updates), disk_write_after_escalation (Perf over T − 10 → T + 5 min: the
# dossier's series holds T − 5 → T + 3 only, a narrower window — never said as its answer).
WAS = {"en_attente": "pending at the decision", "echec": "failed at the decision", "refusee": "refused at the decision"}
NOT_READ = "not read by the dossier"
SINCE_MAX = 10


def _since_said(gap: str, f: dict | None) -> tuple[str, str]:
    """(the dossier's state, what it says) of the fact that faces a gap: its first sentence when read or empty — read
    on a wider reach (WIDER), that reach; its state when it is still missing, never an absence; none, « not read by
    the dossier »."""
    if f is None:
        return "", NOT_READ
    if f["state"] == LU and gap in WIDER:
        return f["state"], WIDER[gap]
    if f["state"] in (LU, VIDE):
        return f["state"], _text(_sentence(f["said"]), LEAD_MAX) or WORDS[f["state"]]
    if f["state"] == EN_ATTENTE:
        return f["state"], "dossier: still waiting"
    return f["state"], "dossier: " + str(f["word"])


def since(card: dict, d: dict | None) -> dict | None:
    """What the dossier read since the decision of each read the card's enquiry left open — None without a gap,
    without a dossier composed. Its header says when the dossier settled, against the time of the card's decision:
    `decided_at` (DOS13), written at its creation and by a decision made again (a card fired again that replaced its
    reason and its enquiry), never moved by a note; on a card of before, `updated_at`, else `timestamp`."""
    q = card.get("enquete")
    gaps = q.get("trous") if isinstance(q, dict) else None
    if not isinstance(d, dict) or d.get("status") != "composed" or not isinstance(gaps, list) or not gaps:
        return None
    states = {str(x.get("id")): str(x.get("etat") or "") for x in q.get("lectures") or [] if isinstance(x, dict)}
    by_id = {f["id"]: f for f in d.get("facts") or [] if isinstance(f, dict) and "id" in f}
    rows = []
    for gap in gaps[:SINCE_MAX]:
        gap = _text(gap, 60)
        state, said = _since_said(gap, by_id.get(SINCE.get(gap, "")))
        was = states.get(gap, "")
        rows.append({"id": gap, "was": WAS.get(was, f"{_text(was or '?', 20)} at the decision"), "state": state,
                     "said": said})
    settled = _when(d.get("settled_at"))
    decided = _when(card.get("decided_at") or card.get("updated_at") or card.get("timestamp"))
    if settled is None:
        head = "since the decision · the dossier, not settled yet"
    elif decided is None:
        head = f"since the decision · the dossier, settled {_text(d.get('settled_at'), 40)}"
    elif settled >= decided:
        head = f"since the decision · the dossier, settled {int((settled - decided).total_seconds() // 60)} min later"
    else:                                 # a card written again after the dossier settled: never « since »
        head = f"beside the decision · the dossier, settled {int((decided - settled).total_seconds() // 60)} min before"
    return {"head": head, "rows": rows}


def _int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _reads(doc: dict) -> dict:
    lec = doc.get("lectures")
    if lec is None:
        return {"state": "", "said": BEFORE_READS, "why": ""}
    if not isinstance(lec, dict):
        return {"state": "", "said": "reads of Azure: of another shape, unreadable", "why": ""}
    state = str(lec.get("etat") or "")
    said = READS.get(state, f"reads of Azure: state unknown '{_text(state, 40)}'")
    if state == "non_composees":
        said = "reads of Azure " + _not_composed(lec.get("pourquoi"))      # off, or its ceiling reached
    if state in ("faites", "reglees"):
        said += f" ({_int(lec.get('appels'))} ARM call(s), {_int(lec.get('requetes'))} KQL query(ies))"
    return {"state": state, "said": said, "why": _text(lec.get("pourquoi"), WHY_MAX)}


def view(doc: dict, name: str = "", now: datetime | None = None) -> dict:
    """A dossier as the card shows it: its header, its reads, its line at a glance and its facts."""
    now = now or datetime.now(timezone.utc)
    reads = _reads(doc)
    raw = doc.get("faits", [])
    raw = raw if isinstance(raw, list) else [raw]          # facts of another shape: one unreadable entry, said
    facts = [fact_view(f, reads["state"]) for f in raw[:FACTS_MAX]]
    if len(raw) > FACTS_MAX:
        facts.append({**fact_view(None), "why": f"{len(raw) - FACTS_MAX} more fact(s) not shown"})
    t = _when(doc.get("T"))
    out = {"file": _text(name, 120), "vm": _text(doc.get("vm"), 80), "signal_id": _text(doc.get("signal_id"), 120),
           "T": _text(doc.get("T"), 40), "T_from": _text(doc.get("T_lu_dans"), 40),
           "scope": _text(doc.get("perimetre"), 20), "action": _text(doc.get("action"), 40),
           "executed": bool(doc.get("executee")), "step": _text(doc.get("etape"), 10),
           "critical": bool(doc.get("critique")), "exercise": doc.get("source") == "exercise",
           "settled_at": _text(doc.get("regle_a"), 40), "reads": reads, "facts": facts,
           "counts": {s: n for s in WORDS if (n := sum(f["state"] == s for f in facts))}}
    if doc.get("compose") is False:
        # DOS3's hourly ceiling, before DOS4 took it out: a dossier of then says it, its reason as written.
        why = _text(doc.get("pourquoi"), WHY_MAX) or "no reason said"
        return {**out, "status": "not_composed", "said": f"{_not_composed(why)} — {why}", "glance": []}
    return {**out, "status": "composed", "said": reads["said"], "glance": glance(facts, t, now)}


def unreadable(name: str, why: str) -> dict:
    """A dossier whose file is there and cannot be read: said, never taken for an absent one."""
    return {"file": _text(name, 120), "status": "unreadable", "said": f"the dossier cannot be read: {_text(why, WHY_MAX)}",
            "reads": {"state": "", "said": "", "why": ""}, "glance": [], "facts": [], "counts": {}}


def _doc(path: Path) -> tuple[bool, dict | None, str]:
    """(there, its document or None, why it cannot be read) — never through a link, nor a file over FILE_MAX
    (refused at its stat, never read whole); cached by its stat, the least recently used out first."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False, None, ""
    except OSError as exc:
        return True, None, type(exc).__name__
    if not stat.S_ISREG(st.st_mode):
        return True, None, "not a regular file (a link is never followed)"
    if st.st_size > FILE_MAX:
        return True, None, f"larger than {FILE_MAX // 1_000_000} MB ({st.st_size} bytes): not read"
    key, name = (st.st_mtime_ns, st.st_size, st.st_ino), str(path)
    with _CACHE_LOCK:
        hit = _CACHE.get(name)
        if hit and hit[0] == key:
            _CACHE.move_to_end(name)
    if hit and hit[0] == key:
        doc = hit[1]
    else:
        doc = dossier._read(path)
        with _CACHE_LOCK:
            _CACHE[name] = (key, doc)
            _CACHE.move_to_end(name)
            while len(_CACHE) > CACHE_MAX:
                _CACHE.popitem(last=False)      # the least recently used: never the whole cache at once
    return True, doc, "" if doc is not None else "not a dossier (unreadable JSON, or of another shape)"


def _same(a, b) -> bool:
    return str(a or "").rstrip("/").lower() == str(b or "").rstrip("/").lower()


def for_signal(resource_id: str, signal_id: str, now: datetime | None = None) -> dict | None:
    """The dossier of this VM and signal as the card shows it; None when there is none."""
    path = dossier.file_for(resource_id, signal_id)
    there, doc, why = _doc(path)
    if not there:
        return None
    if doc is None:
        return unreadable(path.name, why)
    if not _same(doc.get("resource_id"), resource_id):
        return None                         # another VM's (a clash of the hash): not this card's
    return view(doc, path.name, now)


def scan() -> list[tuple[Path, dict]]:
    """Every readable dossier of the directory, read once for a request and given to each VM that needs it."""
    try:
        entries = sorted(os.scandir(dossier.DOSSIER_DIR), key=lambda e: e.name)
    except OSError:
        return []
    out = []
    for e in entries:
        if e.name.endswith(".json"):
            there, doc, _ = _doc(Path(e.path))
            if doc is not None:
                out.append((Path(e.path), doc))
    return out


def for_isolation(resource_id: str, iso: dict, now: datetime | None = None, docs=None) -> dict | None:
    """The dossier of this VM's isolation: the one composed for it (its `isolated_at`), else — an isolation
    approved from a card — the latest dossier of a card of the VM that proposed it, up to a day before it: a
    proposal only, never the dossier of another isolation (one with an `isolated_at` of its own, lifted since).
    `docs`: the request's `scan()` (read here when not given)."""
    at, iso_at = _when((iso or {}).get("isolated_at")), str((iso or {}).get("isolated_at") or "")
    mine = [(p, d) for p, d in (scan() if docs is None else docs) if _same(d.get("resource_id"), resource_id)]
    exact = [(p, d) for p, d in mine if d.get("perimetre") == "isolation"
             and str(d.get("isolated_at") or "") == iso_at != ""]
    if not exact and at is not None:
        exact = [(p, d) for p, d in mine if d.get("perimetre") == "proposition" and d.get("action") == "isolate_vm"
                 and str(d.get("isolated_at") or "") in ("", iso_at)
                 and (t := _when(d.get("T"))) is not None
                 and at.timestamp() - PROPOSAL_BEFORE_S <= t.timestamp() <= at.timestamp() + 60]
    if not exact:
        return None
    path, doc = max(exact, key=lambda pd: str(pd[1].get("T") or ""))
    return view(doc, path.name, now)


def _failed(exc: BaseException) -> dict:
    return unreadable("", (str(exc).strip().splitlines() or [type(exc).__name__])[0])


def with_dossiers(cards: list[dict], isolations: dict | None = None, now: datetime | None = None,
                  docs=None) -> list[dict]:
    """Each card with its `dossier` (None: none). A card that fails to show it says so: never the state.
    `docs`: the request's `scan()`, read at most once here when a card needs it and none is given."""
    out = []
    for c in cards:
        try:
            rid, sid = str(c.get("resource_id") or ""), str(c.get("signal_id") or "")
            if sid.lower().startswith(DRAIN_FOLLOW):
                if isolations is None:
                    from glorfindel.actions import active_isolations
                    isolations = {i["resource_id"]: i for i in active_isolations()}
                iso = next((i for r, i in isolations.items() if _same(r, rid)), None)
                if iso and docs is None:
                    docs = scan()
                d = for_isolation(rid, iso, now, docs) if iso else None
            else:
                d = for_signal(rid, sid, now) if rid and sid else None
        except Exception as exc:          # information: never a reason to fail the state
            d = _failed(exc)
        try:
            after = since(c, d)
        except Exception:                 # information: an enquiry of another shape draws no block, never fails
            after = None
        out.append({**c, "dossier": d, "since_decision": after})
    return out


def isolation_view(resource_id: str, iso: dict, docs=None) -> dict | None:
    """The isolated state's `dossier` (`/api/state`), or None; a failure said, never the state's."""
    try:
        return for_isolation(resource_id, iso, docs=docs)
    except Exception as exc:
        return _failed(exc)


def door_view(resource_id: str) -> dict | None:
    """The door's facts of an isolated VM as the watch last wrote them (LEV2), or None — a file that can't be read
    is None too: information, never a reason to fail the state. Moved here from api.py (its ceiling, WCH1)."""
    try:
        from glorfindel.door_facts import card_view
        return card_view(resource_id)
    except Exception:
        return None
