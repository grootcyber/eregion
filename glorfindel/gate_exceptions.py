"""PRT3 (#1308): the gate's exceptions — proposed by Glorfindel, accepted by a human, dated, broken by
themselves; and the detections they set aside, said, never silent (decisions of Jonathan, 23/11 and 29/11).

**The motif** (`motif_of`): « exclude the alert if it is exactly the same, else it is a card » (Jonathan, 30/11) —
an allowlist, narrow by construction (decision of Jonathan, 30/11, « Une liste blanche »). **Only the shipped sudo
rule gives one** (`sudo-privilege-escalation`, T1548.003, a row whose emitter is sudo, read by ADM1's
`expected_sudo.parse`), and only when all of this holds:
- **no terminal**: ``TTY=unknown`` or none — a job planned; a real TTY, no motif;
- **sudo's fields** (`_how`), an allowlist too, cut only on sudo's own separator (`` ; ``, or the one space before
  ``KEY=``): ``TTY=unknown``, ``PWD`` an allowed path (glorfindel/gate_allowlist.py), ``USER`` and ``GROUP`` plain
  names; ``CHROOT``, ``CWD``, ``TSID``, ``ENV`` or any other key, no motif; none that ends or starts with a blank or
  holds « ; »; kept as they are, ``TTY=unknown`` aside;
- **the command is admitted by the allowlist** (`gate_allowlist.admitted`): the program an absolute path in normal
  form right under ``/usr/bin``, ``/usr/sbin``, ``/bin``, ``/sbin``, one of `gate_allowlist.PROGRAMS` (programs
  that open no shell and run none); only the options its entry lists (never one that takes a program); every
  argument an absolute path under an allowed root (`gate_allowlist.ALLOWED_ROOTS`: the data and the backups), never in a tree of the system; an option's value never
  starting with « - » nor holding « : », « @ » or « = »; never a script — the line does not say what it does;
  ``journalctl`` under its narrow form only, each value at its floor (`gate_allowlist.journal_vacuum`, PRT3c):
  it has a motif when the rest of the line holds. The bench's real line of 29/11, ``journalctl --vacuum-time=14d``
  from the admin's cron, carries ``PWD=/home/…`` (cron starts in the account's home) and stays a card, by the
  limit of the ``PWD`` (`_how`); the bench's client layer (WL1) sets it aside already;
- **ADM1's sensitive list** (`expected_sudo.sensitive`, the config's `sensitive_commands`; the config unreadable,
  no motif) holds behind it, a defense more — its « logs » aside for journalctl's narrow form only (Jonathan,
  30/11, « forme étroite + plancher »), the client's list and every other category kept;
- **the whole message** is ASCII, with no blank but the space, no two spaces together.
**Only a date may change**: ``YYYYMMDD``, ``YYYY-MM-DD`` or ``YYYYMMDDHHMM``, a valid one, in the last part of a
path, read ``<date>``; everything else — the VM, the rule, the account, sudo's fields, the command, any other number —
must be the same to the character. auditd's rows and a client's rule have no motif. So the bench's nightly
``sudo /usr/bin/tar czf /var/backups/vm-01-20261127.tgz /srv``, without a terminal, is one motif.

**Proposed** (`refresh`, the watch's pass every minute): after `PROPOSE_AFTER` (3) verdicts « False
alarm » — a « wrong » whose cause is ``false_alarm`` (VRD1) — on three cards of one VM, one rule, one
motif, never two; real cards only (an exercise's never counts), each card one motif (a card that
folded detections of two motifs counts for none), never a grave technique nor a critical card. A card
`gate_exception_proposed` before a human; nothing changes until they answer (`escalations.answer_exception`:
the console, `glorfindel exception accept <card>`, `glorfindel exception refuse <card>`). Refused, it is proposed again only after three new
false alarms; so after an end.

**Accepted**, it lives `LIFETIME_S` (seven days) from the moment the watch takes the answer — never from a
date the card says. It is the watch's: written here alone (`STORE`, in its state, ~/.glorfindel/), from
the proposal the watch itself made — a card it did not propose is never taken —, never in the seed the
release ships (glorfindel/rules/), nor in glorfindel-config.yaml.

**What it does** (`screen`, before the budget and the gate of the calls, glorfindel/decision_queue.py): a
real detection of its VM, its rule and its motif is **set aside** — no call to the model, no card; its
facts still go to the VM's incident (B3a) — and **counted**: the exception's count and the watch's
total (`STORE`), a line of the journal (`JOURNAL`), a line of the watch's console; `/api/state`, the
console and `glorfindel report` say them. Never silent.

**It breaks by itself**, said by a card `gate_exception_broken`, the detection that broke it going on to
the model:
- **a grave technique** on its VM — any detection of the critical or the grave class
  (`decision_queue.gravity`): a grave one is never set aside, and the VM's exceptions end;
- **a different motif** of its rule on its VM — another command, another account, or a row read not
  whole;
- **a jump of volume**: more than `VOLUME_FACTOR` (3) times its base in a sliding hour
  (`VOLUME_WINDOW_S`) — the base, the lowest hourly rate of its three false alarms (a card's `occurrences`
  over its life in hours, first seen to last seen; at least 1, at most its `occurrences`): a card judged a
  week after it opened counts its week, never a burst. The factor and the hour, Jonathan's to settle.
It ends at its term too (`expired`), said in the journal and on the console. An unreadable state sets
nothing aside, is never rewritten, and is said once per process.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

STORE = Path.home() / ".glorfindel" / "gate_exceptions.json"
JOURNAL = Path.home() / ".glorfindel" / "gate_exceptions.jsonl"
PROPOSE_AFTER = 3                      # false alarms on one VM, one rule, one motif — never two (29/11)
LIFETIME_S = 7 * 24 * 3600             # seven days (29/11)
VOLUME_FACTOR = 3                      # beyond 3 × the base in an hour: a jump of volume
VOLUME_WINDOW_S = 3600
COMMAND_KEPT = 300                     # a longer command is not read whole: no motif
ACCOUNT_KEPT = 128
ENDED_KEPT = 50                        # the ends listed; the last end of each key is kept apart, never cut
_JOURNAL_MAX_BYTES = 2 * 1024 * 1024
PROPOSAL_TYPE = "gate_exception_proposed"
BROKEN_TYPE = "gate_exception_broken"
# What the watch's console says of a detection set aside (glorfindel/watch/dispatch.py reads it).
SET_ASIDE = "set aside by the exception"
WHY_SAID = {"expired": "its seven days are over", "grave": "a grave technique on its VM",
            "motif": "a different motif of its rule on its VM", "volume": "a jump of volume",
            "refused": "refused by a human", "card_gone": "its proposal card is gone",
            "closed": "its proposal card closed without an answer: refused"}

MOTIF_KEYS = ("rule", "account", "how", "command")
# The one reader that gives a motif: the shipped sudo rule, its rows sudo's own (decision of Jonathan, 30/11; the
# review of PRT3). auditd's rows, a client's rule, any other reading: no motif.
SUDO_RULE = "sudo-privilege-escalation"
# The only word a run of digits is read « # » in: an absolute path, ASCII, no « // », no « . » nor « .. » segment —
# outside the system's own trees.
_PATH = re.compile(r"/[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*")
_SYSTEM = ("/dev/", "/proc/", "/sys/", "/etc/", "/net/", "/run/")
# The only thing that may change (Jonathan, 30/11: « exclure l'alerte si c'est exactement la même »): a date in a
# file's name — YYYYMMDD, YYYY-MM-DD or YYYYMMDDHHMM, a valid one, no digit on either side. Any other run of digits
# (a number, a size, a counter) stays as it is.
_DATE = re.compile(r"(?<![0-9])(?:[0-9]{12}|[0-9]{8}|[0-9]{4}-[0-9]{2}-[0-9]{2})(?![0-9])")
DATE = "<date>"
_ADDRESS = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+")     # an IPv4 in a file's name: kept whole
# sudo's fields before COMMAND=, cut only where sudo writes them apart: the literal « ; », or — as the agent writes
# them — the one space before the next KEY=.
_AGENT_SPLIT = re.compile(r" (?=[A-Z][A-Z_]*=)")
_KEY = re.compile(r"[A-Z][A-Z_]*")
FIELD_KEYS = ("PWD", "USER", "GROUP")       # with TTY=unknown: the only fields of sudo a motif may carry
_ACCOUNT = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")

_LOCK = threading.Lock()
_UNREADABLE_SAID: set[str] = set()
# The motif of the detection whose decision is in flight in this context (`in_flight`): None, none; {}, a
# detection without a motif; else its motif and its VM — what `stamp` writes on the card it makes.
_IN_FLIGHT: contextvars.ContextVar = contextvars.ContextVar("prt3_motif", default=None)


# ── the motif ─────────────────────────────────────────────────────────────────────────────────────

def _a_date(text: str) -> bool:
    """YYYYMMDD, YYYY-MM-DD or YYYYMMDDHHMM that is a real date (and time)."""
    digits = text.replace("-", "")
    try:
        datetime(int(digits[:4]), int(digits[4:6]), int(digits[6:8]),
                 int(digits[8:10] or 0), int(digits[10:12] or 0))
    except ValueError:
        return False
    return len(text) != 10 or (text[4] == "-" and text[7] == "-")


def _dated(name: str) -> str:
    return _DATE.sub(lambda m: DATE if _a_date(m.group()) else m.group(), name)


def _word(token: str) -> str:
    """One word of a command: a date read as ``<date>`` in a file's name only (module docstring)."""
    if not _PATH.fullmatch(token) or token.startswith(_SYSTEM):
        return token
    head, _, name = token.rpartition("/")
    if any(part in (".", "..") for part in token.split("/")[1:]) or _ADDRESS.search(name):
        return token
    return f"{head}/{_dated(name)}"


def normalized(command) -> str | None:
    """The command as a motif reads it (module docstring): the program's words as they are, a file's name with
    its digits read « # »; None when it is not read whole, or empty."""
    from glorfindel.expected_sudo import _programs
    text = str(command or "")
    if not text or len(text) > COMMAND_KEPT or not text.isascii() or not text.isprintable() or "  " in text:
        return None
    tokens = text.split(" ")
    program = set(_programs(tokens))
    return " ".join(t if i in program else _word(t) for i, t in enumerate(tokens))


def _how(fields: str) -> str | None:
    """sudo's fields before COMMAND=, an allowlist too (review of PRT3, tour 4): ``TTY`` only when « unknown » (a job
    planned has no terminal), ``PWD`` an allowed path (`gate_allowlist.allowed_path`), ``USER`` and ``GROUP`` a plain
    name (`_ACCOUNT`); any other key — ``CHROOT`` (another root runs the program), ``CWD`` (another directory reads a
    relative path), ``TSID``, ``ENV``, one unknown — no motif; a field not KEY=value, a value that ends or starts with
    a blank or holds « ; », no PWD: none. Kept as they are, one « ; » between, TTY=unknown aside. Its characters,
    ASCII and no blank but the space, are held on the whole message (`motif_of`)."""
    from glorfindel.gate_allowlist import allowed_path
    text = fields[:-3] if fields.endswith(" ; ") else fields[:-1] if fields.endswith(" ") else None
    if not text:
        return None
    items, out = [i for part in text.split(" ; ") for i in _AGENT_SPLIT.split(part)], []
    for item in items:
        key, eq, value = item.partition("=")
        if not eq or not _KEY.fullmatch(key) or value != value.strip() or ";" in value or key == "ENV":
            return None
        if key == "TTY":
            if value != "unknown":
                return None                     # a terminal: never a job planned
            continue
        if key == "PWD" and not allowed_path(value):
            return None
        if key not in FIELD_KEYS:
            return None                         # CHROOT, CWD, TSID, ENV, a key unknown: never one motif
        if key in ("USER", "GROUP") and not _ACCOUNT.fullmatch(value):
            return None
        out.append(item)
    if not any(i.startswith("PWD=") for i in out):
        return None
    return " ; ".join(out)


def _sensitive(command: str) -> bool:
    """ADM1's list — a root shell, the shipped categories, the config's `sensitive_commands`: never excepted,
    journalctl's narrow form aside (PRT3c: its « logs » only, the rest still read) (decision of Jonathan, 30/11, « Jamais »). The config unreadable: sensitive, the safe side."""
    from glorfindel import expected_sudo
    from glorfindel.gate_allowlist import journal_vacuum
    try:
        from glorfindel.config import load_glorfindel_config
        extra = load_glorfindel_config().expected_sudo.sensitive_commands
    except Exception:
        return True
    category = expected_sudo.sensitive(command, extra)
    if category == "logs" and journal_vacuum(command):
        # PRT3c (Jonathan, 30/11, « forme étroite + plancher »): « logs » no longer holds journalctl's narrow form,
        # for the motif only; every other category, and the client's list, still does.
        category = expected_sudo.sensitive(command, extra, skip=("logs",))
    return category is not None


def motif_of(data) -> dict | None:
    """The motif of a detection of the shipped sudo rule — {"rule", "account", "how", "command"} —, or None
    (module docstring): in doubt, none."""
    from glorfindel.decision_queue import _context, _row, from_rulepoller
    from glorfindel.expected_sudo import SUDO_TTP, parse
    if not isinstance(data, dict) or data.get("event") != "detection" or not from_rulepoller(data):
        return None
    rule, row = str(_context(data).get("rule_name") or ""), _row(data)
    if rule != SUDO_RULE or str(data.get("ttp") or "") != SUDO_TTP or not row or row.get("OmittedRows"):
        return None
    msg = row.get("SyslogMessage")
    if row.get("ProcessName") != "sudo" or not isinstance(msg, str) or not msg.isascii() \
            or any(c.isspace() and c != " " for c in msg):
        return None
    line = parse(msg)
    if line is None:
        return None
    from glorfindel.gate_allowlist import admitted
    how, command = _how(line.fields), normalized(line.command)
    if how is None or command is None or not admitted(line.command) or _sensitive(line.command):
        return None
    if not line.account or len(line.account) > ACCOUNT_KEPT or not line.account.isprintable():
        return None
    return {"rule": rule, "account": line.account, "how": how, "command": command}


def _vm(resource_id) -> str:
    return str(resource_id or "").rstrip("/").lower()


def key_of(resource_id, motif: dict) -> str:
    """One VM, one rule, one motif: the exception's key."""
    raw = json.dumps([_vm(resource_id), motif["rule"], motif["account"], motif["how"], motif["command"]])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _motif_ok(m) -> bool:
    return isinstance(m, dict) and all(isinstance(m.get(k), str) for k in MOTIF_KEYS) \
        and bool(m["rule"]) and bool(m["command"])


# ── the motif on the card (escalations.record) ───────────────────────────────────────────────────

@contextlib.contextmanager
def in_flight(data):
    """The decision of `data` in flight in this context: the cards it writes carry its motif (`stamp`)."""
    try:
        motif = motif_of(data)
        value = {**motif, "vm": _vm(data.get("resource_id"))} if motif else {}
    except Exception:
        value = {}
    token = _IN_FLIGHT.set(value)
    try:
        yield
    finally:
        _IN_FLIGHT.reset(token)


def stamp(card: dict, new: bool) -> None:
    """The motif in flight on the card `escalations.record` writes: a new card takes it; a card that folds
    the detection of another motif — or of none — is mixed, and never counts as a false alarm of one."""
    current = _IN_FLIGHT.get()
    if current is None:
        # Written outside a detection's decision (a queue full, another writer): what it folds is not read.
        if not new and card.get("motif"):
            card["motif_mixed"] = True
        return
    mine = {k: current[k] for k in MOTIF_KEYS} if current else None
    if current and _vm(card.get("resource_id")) != current.get("vm"):
        mine = None
    if new:
        if mine:
            card["motif"] = mine
    elif card.get("motif") and card.get("motif") != mine:
        card["motif_mixed"] = True


# ── the state, the journal ───────────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(at) -> datetime | None:
    try:
        when = datetime.fromisoformat(str(at))
    except (TypeError, ValueError):
        return None
    return when if when.tzinfo is not None else None


def _fresh(now: datetime) -> dict:
    return {"version": 1, "proposals": {}, "exceptions": {}, "ended": [], "last_end": {}, "set_aside_total": 0,
            "since": now.isoformat()}


def _load(now: datetime) -> tuple[dict | None, str]:
    """The watch's state, or (None, why): unreadable — then nothing is set aside, nothing rewritten."""
    if not STORE.exists():
        return _fresh(now), ""
    try:
        state = json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"{type(exc).__name__}"
    if not (isinstance(state, dict) and state.get("version") == 1
            and isinstance(state.get("proposals"), dict) and isinstance(state.get("exceptions"), dict)
            and isinstance(state.get("ended"), list) and type(state.get("set_aside_total")) is int):
        return None, "not a state of PRT3"
    if not isinstance(state.setdefault("last_end", {}), dict):
        return None, "not a state of PRT3"
    return state, ""


def _said_unreadable(why: str) -> None:
    if why not in _UNREADABLE_SAID:
        _UNREADABLE_SAID.add(why)
        log.warning("PRT3: %s unreadable (%s) — no exception applies, nothing rewritten", STORE, why)


def _save(state: dict) -> None:
    from glorfindel.response.state_files import _atomic_write_text
    _atomic_write_text(STORE, json.dumps(state, indent=1, sort_keys=True, default=str))


def _journal(event: str, x: dict, now: datetime, **more) -> None:
    """One line of the journal: when, what, the VM, the rule, the motif. Raises when it cannot be written:
    a detection is never set aside unsaid."""
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    line = {"at": now.isoformat(), "event": event, "key": x.get("key", ""), "vm": x.get("vm", ""),
            "rule": x.get("rule", ""), "account": x.get("account", ""), "command": x.get("command", ""), **more}
    with open(JOURNAL, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, default=str) + "\n")
    try:
        if JOURNAL.stat().st_size > _JOURNAL_MAX_BYTES:
            lines = JOURNAL.read_text(encoding="utf-8").splitlines()
            JOURNAL.write_text("\n".join(lines[len(lines) // 2:]) + "\n", encoding="utf-8")
    except OSError:
        pass


@contextlib.contextmanager
def _locked():
    """The watch's threads (its VMs' workers, its pass), then every process that writes the state."""
    from glorfindel.response.locks import _file_lock
    with _LOCK, _file_lock(STORE.with_name(STORE.name + ".lock")):
        yield


def _live(x) -> bool:
    return isinstance(x, dict) and _motif_ok(x) and isinstance(x.get("vm"), str) \
        and _parse(x.get("expires_at")) is not None and type(x.get("base")) is int and x["base"] >= 1 \
        and isinstance(x.get("recent"), list) and type(x.get("set_aside")) is int


def _end(state: dict, key: str, why: str, now: datetime) -> dict:
    x = state["exceptions"].pop(key, None) or state["proposals"].pop(key, None) or {}
    ended = {**{k: x.get(k) for k in ("vm", "rule", "account", "how", "command", "set_aside", "accepted_at", "card")},
             "key": key, "why": why, "ended_at": now.isoformat()}
    state["ended"] = (state["ended"] + [ended])[-ENDED_KEPT:]
    state["last_end"][key] = ended["ended_at"]          # never cut: a refusal is never forgotten
    return ended


# ── the gate: a detection set aside, or an exception broken ──────────────────────────────────────

def screen(data, *, now: datetime | None = None, dry_run: bool = False) -> str:
    """Before the budget and the gate (decision_queue.decide_or_card): "" — the detection goes on —, or the
    sentence of its setting aside (module docstring). What breaks is ended, journaled, and said by a card."""
    if not isinstance(data, dict) or data.get("event") != "detection" or not STORE.exists():
        return ""
    from glorfindel.decision_queue import LOW, _context, _source, calls_model, gravity
    # A grave one of any plane (the control plane's too) breaks the VM's exceptions; it is never set aside.
    if not calls_model(data) and gravity(data) == LOW:
        return ""
    now = now or _now()
    vm, rule = _vm(data.get("resource_id")), str(_context(data).get("rule_name") or "")
    broken: list[dict] = []
    said = ""
    with _locked():
        state, why = _load(now)
        if state is None:
            _said_unreadable(why)
            return ""
        mine = {k: x for k, x in state["exceptions"].items() if _live(x) and x["vm"] == vm}
        if not mine:
            return ""
        expired = [k for k, x in mine.items() if now >= _parse(x["expires_at"])]
        for k in expired:
            _journal("expired", {**mine.pop(k), "key": k}, now)
            _end(state, k, "expired", now)
        same = {k: x for k, x in mine.items() if x["rule"] == rule}
        motif = motif_of(data)
        key = key_of(vm, motif) if motif else ""
        if gravity(data) != LOW:
            breaking = dict.fromkeys(mine, "grave")
        elif not calls_model(data):
            breaking = {}
        elif same and key not in same:
            breaking = dict.fromkeys(same, "motif")
        elif key in same and _source(data) == "real":
            x = same[key]
            recent = [t for t in x["recent"] if (at := _parse(t)) is not None and (now - at).total_seconds() < VOLUME_WINDOW_S]
            if len(recent) + 1 > VOLUME_FACTOR * x["base"]:
                breaking = {key: "volume"}
            else:
                breaking = {}
                _journal("set_aside", {**x, "key": key}, now, signal_id=str(data.get("signal_id") or ""))
                x["recent"], x["set_aside"] = recent + [now.isoformat()], x["set_aside"] + 1
                state["set_aside_total"] += 1
                said = (f"{SET_ASIDE} {key[:8]} (rule {rule}, account {x['account'] or '—'}, command "
                        f"{x['command'] or '—'}): {x['set_aside']} set aside since it was accepted, until "
                        f"{x['expires_at'][:16]} UTC; no call to the model, no card")
        else:
            breaking = {}
        for k, why_broken in breaking.items():
            _journal("broken", {**mine[k], "key": k}, now, why=why_broken, signal_id=str(data.get("signal_id") or ""))
            broken.append({**mine[k], **_end(state, k, why_broken, now)})
        if broken or said or expired:
            _save(state)
    if not dry_run:
        for b in broken:
            _card_broken(b, data)
    return said


def _card_broken(b: dict, data: dict) -> None:
    from glorfindel import escalations
    escalations.record(
        signal_id=f"gate-exception-broken-{b['key']}-{b['ended_at']}", resource_id=str(data.get("resource_id") or ""),
        action="", escalation_type=BROKEN_TYPE, rule_name=b.get("rule") or "", ttp=str(data.get("ttp") or ""),
        severity=str(data.get("severity") or ""), source="real",
        reason=(f"The exception accepted on {str(b.get('accepted_at') or '?')[:16]} UTC is broken: "
                f"{WHY_SAID.get(b['why'], b['why'])}. Rule {b.get('rule')}, account {b.get('account') or '—'}, "
                f"command {b.get('command') or '—'}; {int(b.get('set_aside') or 0)} detection(s) set aside while it "
                "lived. This detection goes to the model, as every later one; an exception is proposed again only "
                "after three new false alarms."),
        suggested_steps=["Read the detection that broke it: its card follows, decided as any other.",
                         "If the change is expected (a new command of the job, a new account), judge the next "
                         "cards; three false alarms make a new proposal."])


# ── the watch's pass: the answers taken, the proposals made ──────────────────────────────────────

def _false_alarms(cards: list[dict]) -> dict[str, list[tuple[datetime, dict]]]:
    """Each VM, rule and motif: its real decision cards judged « False alarm », with their verdict's time."""
    from glorfindel import escalations, verdict_cause
    from glorfindel.decision_queue import grave_technique
    out: dict[str, list] = {}
    for e in cards:
        m = e.get("motif")
        if (e.get("source") == "exercise" or not escalations.is_decision(e) or e.get("motif_mixed")
                or e.get("verdict") != "wrong" or verdict_cause.of(e) != verdict_cause.FALSE_ALARM
                or not _motif_ok(m) or m["rule"] != escalations.rule_of(e)
                or grave_technique({"ttp": e.get("ttp")}) or str(e.get("severity") or "").lower() == "critical"):
            continue
        at = _parse(e.get("verdict_at"))
        if at is not None:
            out.setdefault(key_of(e.get("resource_id"), m), []).append((at, e))
    return out


def _last_end(state: dict, key: str) -> datetime | None:
    return _parse(state["last_end"].get(key))


def _take_answers(state: dict, cards: list[dict], now: datetime, say) -> None:
    by_id = {str(e.get("id") or ""): e for e in cards}
    for key, p in list(state["proposals"].items()):
        card = by_id.get(str((p or {}).get("card") or ""))
        answer = ((card or {}).get("gate_exception") or {}).get("answer") if card else None
        if card is None:
            _journal("card_gone", {**p, "key": key}, now)
            _end(state, key, "card_gone", now)
        elif answer == "accepted":
            x = {**{k: p[k] for k in ("vm", "resource_id", *MOTIF_KEYS, "base", "cards", "card")},
                 "accepted_at": now.isoformat(), "expires_at": (now + timedelta(seconds=LIFETIME_S)).isoformat(),
                 "set_aside": 0, "recent": []}
            state["proposals"].pop(key)
            state["exceptions"][key] = x
            _journal("accepted", {**x, "key": key}, now)
            say(f"exception {key[:8]} accepted: rule {x['rule']}, until {x['expires_at'][:16]} UTC")
        elif answer == "refused":
            _journal("refused", {**p, "key": key}, now)
            _end(state, key, "refused", now)
        elif card.get("status") != "pending":
            _journal("refused", {**p, "key": key}, now, why="closed without an answer")
            _end(state, key, "closed", now)
            say(f"exception {key[:8]}: its card closed without an answer, counted as a refusal")


def refresh(*, now: datetime | None = None, say=None, dry_run: bool = False) -> int:
    """The watch's pass, every minute: the exceptions at their term ended, the answers taken, a proposal
    made where three false alarms stand. The proposals made; nothing in dry-run, nothing on an unreadable state."""
    if dry_run:
        return 0
    from glorfindel import escalations
    now, say = now or _now(), say or (lambda text: None)
    made = 0
    with _locked():
        state, why = _load(now)
        if state is None:
            _said_unreadable(why)
            return 0
        for k, x in list(state["exceptions"].items()):
            if not _live(x) or now >= _parse(x["expires_at"]):
                _journal("expired", {**(x if isinstance(x, dict) else {}), "key": k}, now)
                _end(state, k, "expired", now)
                say(f"exception {k[:8]} expired")
        cards = escalations.all_escalations()
        _take_answers(state, cards, now, say)
        for key, judged in sorted(_false_alarms(cards).items()):
            if key in state["exceptions"] or key in state["proposals"]:
                continue
            after = _last_end(state, key)
            judged = sorted((at, e) for at, e in judged if after is None or at > after)
            if len(judged) < PROPOSE_AFTER:
                continue
            made += 1
            _propose(state, key, [e for _, e in judged], now)
            say(f"exception {key[:8]} proposed: {len(judged)} false alarms, rule {judged[0][1].get('rule_name')}")
        _save(state)
    return made


def hourly(card: dict) -> int:
    """A false alarm's rate: its `occurrences` over its life in hours (first seen to last seen) — at least 1, at
    most its `occurrences`; unreadable, 1 (the safe side: a jump comes sooner)."""
    try:
        occ = max(1, int(card.get("occurrences") or 1))
    except (TypeError, ValueError):
        return 1
    first, last = _parse(card.get("first_seen")), _parse(card.get("last_seen"))
    if first is None or last is None:
        return 1
    hours = (last - first).total_seconds() / 3600
    return occ if hours <= 1 else max(1, min(occ, int(occ / hours)))


def _propose(state: dict, key: str, cards: list[dict], now: datetime) -> None:
    from glorfindel import escalations
    m, last = cards[-1]["motif"], cards[-1]
    base = min(hourly(e) for e in cards)
    vm = _vm(last.get("resource_id"))
    seen = [str(e.get("first_seen") or e.get("timestamp") or "?")[:16].replace("T", " ") + " UTC" for e in cards]
    p = {**{k: m[k] for k in MOTIF_KEYS}, "vm": vm, "resource_id": str(last.get("resource_id")),
         "base": base, "cards": [str(e.get("id")) for e in cards], "seen": seen, "proposed_at": now.isoformat()}
    line = " ".join((m["account"], ":", m["how"], ";", "COMMAND=" + m["command"]))     # sudo's own line
    p["card"] = escalations.record(
        signal_id=f"gate-exception-{key}-{now.strftime('%Y%m%dT%H%M%S')}", resource_id=p["resource_id"], action="",
        escalation_type=PROPOSAL_TYPE, rule_name=m["rule"], ttp=str(last.get("ttp") or ""), severity="low", source="real",
        reason=(f"{len(cards)} false alarms on this VM, rule {m['rule']}, at {', '.join(seen)}. Glorfindel proposes an "
                f"exception for seven days: exactly this sudo line is set aside — no call to the model, no card — and "
                f"counted: \"{line}\", where only {DATE} may change (a valid date in a file's name). Everything else "
                "always alerts: another command, another argument, another account, another field of sudo (PWD, "
                "USER…), a terminal, a script. It breaks by itself on a grave technique on the VM, a different motif "
                f"of the rule, or more than {VOLUME_FACTOR * base} in an hour. Never a grave technique."),
        suggested_steps=["Accept: the exception lives seven days from now, the detections it sets aside are counted.",
                         "Refuse: nothing changes; it is proposed again only after three new false alarms.",
                         "Nothing until you answer: every detection still goes to the model."],
        gate_exception={**p, "key": key, "line": line, "lifetime_days": LIFETIME_S // 86400,
                        "volume_max": VOLUME_FACTOR * base})
    state["proposals"][key] = p
    _journal("proposed", {**p, "key": key}, now, cards=p["cards"])


# ── what the console, the report and the CLI read ────────────────────────────────────────────────

def view(now: datetime | None = None) -> dict:
    """For /api/state: each VM's live exceptions and what they set aside, the proposals waiting, the last
    ends, the watch's total — read from the watch's state, never written here."""
    now = now or _now()
    state, why = _load(now)
    if state is None:
        return {"error": f"~/.glorfindel/gate_exceptions.json unreadable ({why}): no exception applies",
                "vms": {}, "total": 0, "proposals": 0, "ended": []}
    vms: dict[str, dict] = {}
    for k, x in state["exceptions"].items():
        if not _live(x) or now >= _parse(x["expires_at"]):
            continue
        v = vms.setdefault(x["vm"], {"name": x["vm"].rsplit("/", 1)[-1], "live": [], "set_aside": 0})
        v["live"].append({"key": k, **{f: x.get(f) for f in ("rule", "account", "how", "command", "accepted_at",
                                                               "expires_at", "set_aside", "card")}})
        v["set_aside"] += x["set_aside"]
    for v in vms.values():
        v["said"] = said(v)
    waiting = [{"key": k, "card": p.get("card"), "vm": p.get("vm"), **{f: p.get(f) for f in MOTIF_KEYS}}
               for k, p in state["proposals"].items() if isinstance(p, dict)]
    return {"vms": vms, "total": state["set_aside_total"], "since": state["since"],
            "proposals": len(state["proposals"]), "waiting": waiting, "ended": state["ended"][-10:]}


def said(v: dict) -> str:
    """One VM's band: what its accepted exceptions set aside, and until when — the console writes it escaped."""
    parts = [f"{x['rule']} ({x.get('account') or '—'} · {x.get('command') or '—'}) until "
             f"{str(x.get('expires_at') or '')[:16]} UTC: {int(x.get('set_aside') or 0)}" for x in v["live"]]
    n = len(v["live"])
    return (f"SET ASIDE {int(v['set_aside'])} detection(s) by {n} accepted exception{'s' if n != 1 else ''} — "
            + " · ".join(parts) + " — never a grave technique; counted, never silent")


def summary(since: datetime | None = None) -> dict:
    """For `glorfindel report`: the journal's events in the period, counted — and the live exceptions."""
    out = {"set_aside": 0, "by_vm": {}, "by_rule": {}, "proposed": 0, "accepted": 0, "refused": 0,
           "expired": 0, "broken": {}, "live": 0, "journal_from": "", "unreadable": 0, "error": ""}
    state, why = _load(_now())
    now = _now()
    out["live"] = 0 if state is None else sum(1 for x in state["exceptions"].values()
                                               if _live(x) and now < _parse(x["expires_at"]))
    out["error"] = "" if state is not None else f"state unreadable ({why})"
    try:
        lines = JOURNAL.read_text(encoding="utf-8").splitlines() if JOURNAL.exists() else []
    except OSError as exc:
        out["error"] = f"journal unreadable ({type(exc).__name__})"
        return out
    for line in lines:
        try:
            e = json.loads(line)
            at = _parse(e.get("at"))
        except (ValueError, AttributeError):
            out["unreadable"] += 1
            continue
        if at is None:
            out["unreadable"] += 1
            continue
        out["journal_from"] = out["journal_from"] or e["at"]
        if since is not None and at < since:
            continue
        event = e.get("event")
        if event == "set_aside":
            out["set_aside"] += 1
            vm = str(e.get("vm") or "")             # by the VM's full id: two VMs of one name apart
            out["by_vm"][vm] = out["by_vm"].get(vm, 0) + 1
            out["by_rule"][str(e.get("rule"))] = out["by_rule"].get(str(e.get("rule")), 0) + 1
        elif event == "broken":
            out["broken"][str(e.get("why"))] = out["broken"].get(str(e.get("why")), 0) + 1
        elif event in ("proposed", "accepted", "refused", "expired"):
            out[event] += 1
    return out
