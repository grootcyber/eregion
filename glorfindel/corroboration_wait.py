"""SEC-A3c (#1399, Partie de #632): the wait for a proof — the card first, the action when the proof arrives,
within a bound per source (docs/design/corroboration.md, §3.6, Q3).

A line a local user of the VM could have written, decided without its proof, is held by the guard of `decide`
(glorfindel/corroboration.py): its card `corroboration_pending` goes at once. When the source said the proof may
still come (`pending`), the card opens a **wait** here (`held`, from `escalate_to_human`):

- **One entry per (VM, rule, address)** (`key_of`), bounded in time — the source's `wait_s` (declared in
  `corroboration.sources`, else `WAIT_DEFAULT_S` of its kind; at most `WAIT_MAX_S`; never past the source's own
  `until`) — and in number (`PENDING_MAX` waiting a VM: a new one chases the oldest, whose card says it).
- **Read again at most each minute** (`REREAD_S`), in the RulePoller's pass of its rule, in the same read per VM
  as the pass's own lines (`Pass`: its rows join the step's plan, each in the window of its own pass).
- **The proof in time: one second signal at most**, `corroborated`, which goes the whole way again — the decision
  queue, the model, the gates, the mode, the draws. It is keyed by its entry in the queue's dedup (never folded
  into the first's decision, SEC-A2) and waits in the low class, a compromise excepted
  (`glorfindel/decision_queue.py`). Its card follows: « Corroborated at 10:21 UTC: autonomous action executed ».
- **A human first**: a card closed (acknowledged, approved, rejected), judged, or whose approval waits in the
  signed action queue, before the proof — the entry is cancelled, no second signal.
- **The deadline past without a proof**: the card turns `uncorroborated_signal` and says « No proof before
  10:45 UTC » (never in one click); one whose source could not be read at its last read stays
  `corroboration_pending` and says so (Q8: `unknown` is approvable). The turned card takes the place of the
  waiting one (`replaces`): one card per event, the waiting one out of TO JUDGE (HLD1, #1486) — and a card
  written past its deadline already (a decision that ended after its entry turned) turns at once, never waits.
- **It survives a restart**: `~/.glorfindel/corroboration_pending.json`, rewritten whole (temporary file and
  rename), under a thread lock and an flock (the watch's threads, any other process). A second signal is marked
  sent before it is sent, then taken when its decision begins (`claim`), and the entry closed when it ends
  (`done`): a signal sent by a watch that stopped before its decision began is sent again by the next one (it
  died with that watch's queue: nothing lost); one taken by a watch that stopped is never sent again (it may have
  acted: never twice) — its card says to look at the VM.

The respond path (`attack_started`) never waits (§3.2, point 2): only the RulePoller's detections open a wait.
"""
from __future__ import annotations

import contextlib
import json
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone

from glorfindel import corroboration, proof_source

logger = logging.getLogger(__name__)

# The key of a second signal's verdict (beside the signal, never in it): its entry, its nonce, its cards.
SECOND = "second"
# How long a proof may still arrive, by kind, when the declaration gives no `wait_s`: the audit channel was
# measured at about one minute, 1 min 30 at most (bench, 30/11, #632); the flows' blobs, measured by CR5 on
# the bench (01/12, #632: a block appended each minute; from a record's own time to its blob, p50 100 s,
# p95 131 s, at most 138 s over 315 records) — 180 s covers the most with a margin. Too short costs only a
# card, never an action: a proof come after the wait leaves the detection uncorroborated.
WAIT_DEFAULT_S = {"flow_blobs": 180.0, "audit": 180.0}
WAIT_MAX_S = 3600.0                   # as `corroboration.sources[].wait_s` (config_corroboration.WAIT_MAX_S)
REREAD_S = 60.0                       # an entry read again at most each minute
PENDING_MAX = 8                       # entries waiting per VM
ROW_MAX_BYTES = 8192                  # the line kept for the second signal
CARDS_MAX = 4                         # the cards one entry follows
SENT_MAX_S = 3600.0                   # a second signal sent, never taken by this watch: given up, said
WAITING, SENT, TAKEN, EXPIRED = "waiting", "sent", "taken", "expired"
_INSTANCE = uuid.uuid4().hex          # this watch: a signal it sent died with it only if it is another's
_LOCK = threading.RLock()


# ── The state, on disk ───────────────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _at(value) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo is not None else None


def _hm(value) -> str:
    t = _at(value) if not isinstance(value, datetime) else value
    return f"{t.astimezone(timezone.utc):%H:%M}" if t else "?"


def _path():
    from glorfindel import actions          # beside the isolation state: a test's home redirects it
    return actions._ISOLATION_STATE_DIR.parent / "corroboration_pending.json"


@contextlib.contextmanager
def _locked():
    """The watch's threads, then every process that writes the state."""
    from glorfindel.response.locks import _file_lock
    path = _path()
    with _LOCK, _file_lock(path.with_name(path.name + ".lock")):
        yield


def _load() -> dict:
    """{key: entry}. Unreadable: raises — never an empty wait written over entries it could not read."""
    path = _path()
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(e, dict) for e in data.values()):
        raise ValueError(f"{path.name} is no table of entries")
    return data


def _save(data: dict) -> None:
    from glorfindel.response.state import _atomic_write_text
    _atomic_write_text(_path(), json.dumps(data, sort_keys=True, default=str))


def entries() -> dict:
    """The entries as they stand (the tests, `glorfindel` support): {key: entry}."""
    with _locked():
        return _load()


def key_of(vm: str, rule: str, ip: str) -> str:
    """One entry per (VM, rule, address) — "" for a fact of the VM."""
    return "|".join((str(vm or "").rstrip("/").lower(), str(rule or ""), str(ip or "")))


def wait_s(source: str, cfg=None) -> float:
    """How long a proof read from `source` (« flow_blobs », « flow_blobs+audit ») may still arrive: the longest of
    its sources' `wait_s` (declared, else the default of its kind), at most WAIT_MAX_S."""
    declared: dict = {}
    try:
        if cfg is None:
            from glorfindel.config import load_glorfindel_config
            cfg = load_glorfindel_config()
        declared = {d.kind: float(d.wait_s or 0.0) for d in getattr(cfg.corroboration, "sources", ()) or ()}
    except Exception:
        declared = {}
    kinds = [k for k in str(source or "").split("+") if k in proof_source.KINDS] or list(proof_source.KINDS)
    return min(WAIT_MAX_S, max(declared.get(k) or WAIT_DEFAULT_S[k] for k in kinds))


# ── The cards ────────────────────────────────────────────────────────────────────────────────────

def _note(card_id: str, phrase: str, *, close: bool = False, field: dict | None = None) -> bool:
    """A pending card's reason gains `phrase` (and its verdict `field`); `close`: then resolved, `phrase` its
    resolution. False when the card no longer waits. Never raises."""
    from glorfindel import escalations
    try:
        card = escalations.card_of(card_id)
        if card.get("status") != "pending":
            return False
        reason = f"{card.get('reason') or ''} — {phrase}".lstrip(" —")
        escalations.refresh(card_id, reason, **({corroboration.KEY: dict(field)} if field else {}))
        if close:
            escalations.resolve(card_id, note=phrase)
        return True
    except Exception as exc:
        logger.warning("corroboration wait: card %s not updated (%s)", str(card_id)[:8], exc)
        return False


def _requested(cards) -> bool:
    """A request of the signed action queue (FS1) that names one of these cards waits: a human approved it."""
    from eregion_core import action_queue
    want = set(cards)
    for service in action_queue.SERVICES:
        folder = action_queue.request_dir(service)
        if not folder.is_dir():
            continue
        for path in folder.glob("*.json"):
            try:
                doc = json.loads(action_queue.read_request(path))
            except Exception:
                continue                    # refused by the watch's queue as well: it approves nothing
            card = doc.get("card") if isinstance(doc, dict) else None
            if isinstance(card, dict) and card.get("id") in want:
                return True
    return False


def taken_by_human(cards) -> str:
    """Why a human took one of the entry's cards before the proof — closed (acknowledged, approved, rejected),
    judged, or its approval waiting in the signed action queue —, "" when none did. Raises when unreadable."""
    from glorfindel import escalations
    for cid in cards:
        try:
            card = escalations.card_of(cid)
        except KeyError:
            return f"its card {str(cid)[:8]} is gone"
        if card.get("status") != "pending":
            return f"its card {str(cid)[:8]} was closed (acknowledged, approved or rejected)"
        if card.get("verdict"):
            return f"its card {str(cid)[:8]} was judged ({card['verdict']})"
    if _requested(cards):
        return "an approval of its card waits in the action queue"
    return ""


def _turn(e: dict) -> None:
    """The deadline past without a proof: each card of the entry turns `uncorroborated_signal` and says it, in
    the same write that closes the old one (`replaces`) — or, the source unread at its last read, stays
    `corroboration_pending` (Q8) and says that."""
    from glorfindel import escalations
    source = e.get("source") or "?"
    unread = e.get("last") == "unknown"
    why = f"no proof before {_hm(e.get('until'))} UTC ({source})"
    for cid in e.get("cards") or []:
        try:
            card = escalations.card_of(cid)
        except Exception:
            continue
        if card.get("status") != "pending":
            continue
        field = {**(card.get(corroboration.KEY) or {}), "status": "unknown" if unread else "uncorroborated",
                 "why": corroboration._said(f"{why}: {e.get('last_why') or ''}" if unread else why)}
        if unread:
            _note(cid, f"No proof read before {_hm(e.get('until'))} UTC: the source could not be read "
                       f"({corroboration._said(e.get('last_why'))[:120]}) — still approvable in one click.",
                  field=field)
            continue
        escalations.record(
            signal_id=str(card.get("signal_id") or ""), resource_id=str(card.get("resource_id") or ""),
            action=str(card.get("action") or ""), escalation_type=corroboration.REFUSED_TYPE,
            reason=corroboration._phrase(str(card.get("action") or "?"), "uncorroborated", why),
            run_id=str(card.get("run_id") or ""), suggested_steps=list(card.get("suggested_steps") or []),
            ttp=str(card.get("ttp") or ""), severity=str(card.get("severity") or ""),
            confidence=float(card.get("confidence") or 0.0), action_params=card.get("action_params") or None,
            rule_name=str(card.get("rule_name") or ""), source=str(card.get("source") or ""),
            exercise_run=str(card.get("exercise_run") or ""), explanation=str(card.get("explanation") or ""),
            target=card.get("target") or None, attribution=card.get("attribution") or None,
            corroboration=field, audit_hint=card.get("audit_hint") or None,     # SEC-A3e: kept, a hint
            replaces={cid: f"No proof before {_hm(e.get('until'))} UTC: not corroborated."},
            forensic=_forensic_of(card), refusal=card.get("refusal") or None)     # RFS1: who decided, kept


def _forensic_of(card: dict) -> dict | None:
    """ISO10c: what the card it replaces said of the signal's forensic source, said on its successor too."""
    from glorfindel.response.forensic_source import NOTE, SOURCES, UNREAD
    return {k: card[k] for k in (SOURCES, NOTE, UNREAD) if k in card} if card.get(NOTE) else None


# ── Opened by a card ─────────────────────────────────────────────────────────────────────────────

def _from_rulepoller(signal: dict) -> bool:
    ctx = signal.get("context") or {}
    return str(ctx.get("run_id") or "").startswith("watch-") and bool(ctx.get("rule_name"))


def held(state: dict, card_id: str, card_type: str, now: datetime | None = None, cfg=None) -> str:
    """A card `corroboration_pending` written on a proof that may still come (`pending`): its entry opened, or
    the card added to its entry (the same key). Its key, or "" when nothing waits. Raises on a state unreadable
    (the caller says it)."""
    v = state.get(corroboration.KEY)
    signal = state.get("signal") or {}
    ctx = signal.get("context") or {}
    if card_type != corroboration.PENDING_TYPE or not card_id or not isinstance(v, dict):
        return ""
    if v.get("status") != "pending" or not v.get("required") or v.get(SECOND):
        return ""
    if not _from_rulepoller(signal) or ctx.get("card_only") or ctx.get("attribution") != "asset":
        return ""                         # the respond path never waits; a line named beside another neither
    rid = str(signal.get("resource_id") or "")
    if not corroboration._same_vm(v.get("resource_id"), rid):
        return ""
    row = corroboration._row_of(signal)
    if len(json.dumps(row, default=str).encode()) > ROW_MAX_BYTES:
        _note(card_id, f"Its line is too long to wait for its proof ({ROW_MAX_BYTES} bytes at most): no action "
                       "will follow the proof.")
        return ""
    now = now or _now()
    until = now + timedelta(seconds=wait_s(v.get("source"), cfg))
    said = _at(v.get("until"))
    if said is not None:
        until = min(until, said)          # never past what the source itself says
    key = key_of(rid, str(ctx.get("rule_name")), v.get("ip") or "")
    chased: list[dict] = []
    with _locked():
        data = _load()
        old = data.get(key)
        if old is not None:               # one entry per key: the card joins it, its deadline unchanged
            if card_id not in old["cards"]:
                old["cards"] = (old["cards"] + [card_id])[-CARDS_MAX:]
                _save(data)
            return key
        entry = {
            "key": key, "vm": rid, "name": str(ctx.get("asset_name") or rid.rstrip("/").rsplit("/", 1)[-1]),
            "rule": str(ctx["rule_name"]), "ip": str(v.get("ip") or ""), "row": row,
            "window": list(v.get("window") or ["", ""]), "source": str(v.get("source") or ""),
            "cards": [card_id], "opened": now.isoformat(), "until": until.isoformat(), "read_at": now.isoformat(),
            "last": "pending", "last_why": str(v.get("why") or ""), "state": WAITING}
        if until > now:
            data[key] = entry
            waiting = sorted((e for e in data.values() if e.get("state") == WAITING
                              and str(e.get("vm") or "").rstrip("/").lower() == rid.rstrip("/").lower()),
                             key=lambda e: str(e.get("opened") or ""))
            while len(waiting) > PENDING_MAX:  # the list full: the oldest chased, its card says it
                gone = waiting.pop(0)
                chased.append(data.pop(gone["key"]))
            _save(data)
    if until <= now:
        # HLD1 (#1486): its deadline past already — the source's own `until`, a decision that ended after it (its
        # entry turned meanwhile, its « Not corroborated » written): no wait, the card turns at once, folded into
        # its successor, never left « Waiting for its proof » beside it.
        _turn(entry)
        return ""
    _note(card_id, f"Waiting for its proof until {_hm(until)} UTC ({v.get('source') or '?'}): if it arrives, a new "
                   "decision follows.", field={**(corroboration.card_field(v) or {}), "until": until.isoformat()})
    for e in chased:
        for cid in e.get("cards") or []:
            _note(cid, f"Wait abandoned: the list of this VM is full ({PENDING_MAX} at most), the oldest leaves — "
                       "a proof arriving now no longer makes Glorfindel act alone.")
    return key


# ── The RulePoller's pass ────────────────────────────────────────────────────────────────────────

class Pass:
    """The wait in one pass of a rule (the RulePoller's, outside its lock): its entries past their deadline
    turned; those due read again (`plan`, `windows`: they join the step's read per VM); after the step, `emit`
    the second signals. Never raises: a fault is said (`fault`), and nothing is sent. `dry_run` (a watch run
    with --dry-run): it reads, never writes — no state rewritten, no card turned, no entry taken off (another
    watch, alive on the same home, may be deciding it); the state is rewritten only when it changed."""

    def __init__(self, rule: str, *, reads: bool = True, dry_run: bool = False, now: datetime | None = None) -> None:
        self.rule, self.now, self.fault, self.dry_run = rule, now or _now(), "", dry_run
        self.plan: list = []
        self.windows: dict = {}
        self._due: dict[int, dict] = {}
        self._again: list[dict] = []
        try:
            self._open(reads)
        except Exception as exc:
            self.plan, self.windows, self._due, self._again = [], {}, {}, []
            self.fault = f"corroboration_wait: {type(exc).__name__}: {corroboration._said(exc)[:200]}"

    def _open(self, reads: bool) -> None:
        turned, stopped = [], []
        with _locked():
            data = _load()
            changed = False
            for key, e in list(data.items()):
                if e.get("rule") != self.rule:
                    continue
                until = _at(e.get("until"))
                if e.get("state") == WAITING and (until is None or self.now >= until):
                    if self.dry_run:
                        continue                      # past its deadline: the watch that writes turns it
                    e["state"], changed = EXPIRED, True   # past its deadline: its cards turn (below)
                if e.get("state") == EXPIRED:
                    if not self.dry_run:
                        turned.append(dict(e))
                elif e.get("state") == TAKEN and e.get("by") != _INSTANCE:
                    if not self.dry_run:              # its decision began in a watch that stopped: never again
                        stopped.append(data.pop(key))
                        changed = True
                elif e.get("state") == SENT and e.get("by") != _INSTANCE and self._stale(e):
                    if not self.dry_run:              # sent long ago by a watch that stopped (constat 4): never
                        stopped.append(data.pop(key))   # replayed past its bound — its cards say to look at the VM
                        changed = True
                elif e.get("state") == SENT and e.get("by") != _INSTANCE and reads:
                    if not self.dry_run:              # sent by a watch that stopped: it died with its queue
                        self._again.append(dict(e))
                elif e.get("state") == SENT and e.get("by") == _INSTANCE and \
                        (self.now - (_at(e.get("queued_at")) or self.now)).total_seconds() > SENT_MAX_S:
                    if not self.dry_run:              # never taken by this watch: given up, said
                        stopped.append(data.pop(key))
                        changed = True
                elif e.get("state") == WAITING and reads and \
                        (self.now - (_at(e.get("read_at")) or self.now)).total_seconds() >= REREAD_S:
                    row = dict(e.get("row") or {})
                    start, end = (_at(t) for t in (list(e.get("window") or []) + ["", ""])[:2])
                    self.plan.append(("corroboration-wait", (e["vm"], e.get("name") or ""), [row], []))
                    self.windows[id(row)] = (start or self.now, end or self.now)
                    self._due[id(row)] = dict(e)
            if changed:
                _save(data)
        for e in turned:
            _turn(e)
            with _locked():
                data = _load()
                if (data.get(e["key"]) or {}).get("state") == EXPIRED:
                    del data[e["key"]]
                    _save(data)
        for e in stopped:
            for cid in e.get("cards") or []:
                _note(cid, f"Corroborated at {_hm(e.get('sent_at'))} UTC, but its new decision never ended (the "
                           "watch stopped, or it never left its queue): nothing is replayed — look at the VM's "
                           "state.")

    def _stale(self, e: dict) -> bool:
        """A second signal sent by another watch, past its bound (constat 4): more than SENT_MAX_S since it was
        sent, or past its entry's deadline — or a date that does not read. Never sent again."""
        sent, until = _at(e.get("sent_at") or e.get("queued_at")), _at(e.get("until"))
        if sent is None or until is None:
            return True
        return (self.now - sent).total_seconds() > SENT_MAX_S or self.now >= until

    def emit(self, verdicts: dict, targets, *, dry_run: bool | None = None) -> list[tuple[dict, tuple, dict]]:
        """(row, target, verdict) of each second signal to send now — the entries whose proof arrived in time,
        and those a stopped watch had sent —, each marked sent before it is (one at most per entry). Never
        raises: a fault is said, nothing sent."""
        try:
            return self._emit(verdicts, targets, self.dry_run if dry_run is None else dry_run)
        except Exception as exc:
            self.fault = self.fault or f"corroboration_wait: {type(exc).__name__}: {corroboration._said(exc)[:200]}"
            return []

    def _emit(self, verdicts: dict, targets, dry_run: bool) -> list[tuple[dict, tuple, dict]]:
        watched = {str(t[0]).rstrip("/").lower() for t in targets or ()}
        found = [(e, verdicts.get(i)) for i, e in self._due.items()]
        ready = [(e, v) for e, v in found if isinstance(v, dict) and v.get("status") == "corroborated"]
        ready += [(e, e.get("proof")) for e in self._again if isinstance(e.get("proof"), dict)]
        again = {e["key"] for e in self._again}
        refused: dict[str, str] = {}
        for e, _v in ready:
            if str(e["vm"]).rstrip("/").lower() not in watched:
                refused[e["key"]] = "its VM is no longer watched by this rule"
                continue
            refused[e["key"]] = taken_by_human(e["cards"])       # a human first (outside the wait's lock)
        if dry_run:
            return [(dict(e["row"]), (e["vm"], e.get("name") or ""), v) for e, v in ready if not refused[e["key"]]]
        if not found and not ready:
            return []                                         # nothing read, nothing to send: nothing written
        out, cancelled = [], []
        with _locked():
            data = _load()
            for e, v in found:
                cur = data.get(e["key"])
                if cur is not None and cur.get("state") == WAITING and isinstance(v, dict):
                    cur["read_at"], cur["last"], cur["last_why"] = self.now.isoformat(), v.get("status"), v.get("why")
            for e, v in ready:
                cur = data.get(e["key"])
                sent = e["key"] in again
                if cur is None or cur.get("state") != (SENT if sent else WAITING):
                    continue
                if refused[e["key"]]:
                    cancelled.append((data.pop(e["key"]), refused[e["key"]]))
                    continue
                if not sent and self.now >= (_at(cur.get("until")) or self.now):
                    continue                                  # past its deadline: the next pass turns it
                nonce = uuid.uuid4().hex
                proof = {k: x for k, x in v.items() if k != SECOND}
                cur.update(state=SENT, by=_INSTANCE, nonce=nonce, proof=proof, queued_at=self.now.isoformat(),
                           sent_at=cur.get("sent_at") if sent else self.now.isoformat())
                second = {**proof, SECOND: {"key": e["key"], "nonce": nonce, "cards": list(cur["cards"])}}
                out.append((dict(cur["row"]), (cur["vm"], cur.get("name") or ""), second, cur))
            _save(data)
        for e, why in cancelled:
            logger.info("corroboration wait %s: cancelled — %s", e["key"], why)
            for cid in e.get("cards") or []:
                _note(cid, f"The proof arrived at {_hm(self.now)} UTC, but {why}: no new decision.")
        for _row, _tgt, second, cur in out:
            for cid in cur["cards"]:
                _note(cid, f"Proof read at {_hm(cur['sent_at'])} UTC.{corroboration.said_after(second)} A new "
                           "decision follows.", field=corroboration.card_field(second))
        return [(row, tgt, second) for row, tgt, second, _cur in out]


# ── The second signal, in the decision queue ─────────────────────────────────────────────────────

def second(data) -> dict | None:
    """The entry a second signal answers ({key, nonce, cards}), read from its verdict beside it — never a key of
    the signal (a line of runs/ never names one) —, or None."""
    v = corroboration.carried(data)
    s = v.get(SECOND) if isinstance(v, dict) else None
    return s if isinstance(s, dict) and s.get("key") and s.get("nonce") else None


def claim(data, now: datetime | None = None) -> tuple[bool | None, str]:
    """Before a second signal's decision (`decision_queue.decide_or_card`): (None, "") for any other signal;
    (True, "") — taken: never sent again —; or (False, why) — its wait closed already, or a human took its card
    first: no decision. Never raises: unreadable, no decision (said on its cards)."""
    s = second(data)
    if s is None:
        return None, ""
    try:
        why = taken_by_human(s.get("cards") or [])
        with _locked():
            state = _load()
            e = state.get(s["key"])
            if e is None or e.get("nonce") != s["nonce"] or e.get("by") != _INSTANCE or \
                    e.get("state") not in (SENT, TAKEN):
                return False, "its wait is closed already (decided, cancelled or sent again)"
            if why:
                del state[s["key"]]
                _save(state)
                return False, f"cancelled: {why}"
            e.update(state=TAKEN, taken_at=(now or _now()).isoformat())
            _save(state)
        return True, ""
    except Exception as exc:
        for cid in s.get("cards") or []:
            _note(cid, f"Corroborated, but its wait could not be read ({type(exc).__name__}): no new decision.")
        return False, f"its wait unreadable ({type(exc).__name__})"


def _outcome(state, why: str, at: str) -> tuple[str, bool]:
    """(what the cards of the entry say once the second decision ended, close them?) — closed when the action ran
    alone, or when the new decision put its own card before a human; else kept, approvable as it was: the action
    waits for its human (a low one beyond the model's ceiling, a decision that failed, one that ran nothing)."""
    if not isinstance(state, dict):
        return (f"Corroborated at {at} UTC, but no new decision was made ({why or 'the decision failed'}): the "
                "action waits for a human on this card."), False
    action = str(state.get("action") or "") or "none"
    out = state.get("outcome") or {}
    if out.get("escalation_type") == corroboration.PENDING_TYPE:
        return f"Corroborated at {at} UTC: the new decision ({action}) is held again on this card.", False
    if out.get("status") == "escalated" or state.get("escalate"):
        return (f"Corroborated at {at} UTC: the new decision ({action}) waits for a human on its own card "
                f"({out.get('escalation_type') or '?'})."), True
    if out.get("executed") and action in corroboration.DISRUPTIVE:
        return f"Corroborated at {at} UTC: autonomous action executed ({action}).", True
    return (f"Corroborated at {at} UTC: the new decision ran no disruptive action ({action}) — this card's "
            "proposal waits for a human."), False


def done(data, state, why: str = "") -> None:
    """A second signal's decision ended (`decision_queue.decide_or_card`, never when it waits): its entry closed,
    its cards say what became of it. Never raises."""
    s = second(data)
    if s is None:
        return
    try:
        with _locked():
            entries_ = _load()
            e = entries_.get(s["key"])
            if e is None or e.get("nonce") != s["nonce"]:
                return
            del entries_[s["key"]]
            _save(entries_)
        phrase, close = _outcome(state, why, _hm(e.get("sent_at")))
        for cid in e.get("cards") or []:
            _note(cid, phrase, close=close)
    except Exception as exc:
        logger.warning("corroboration wait: a second decision's end not noted (%s)", exc)
