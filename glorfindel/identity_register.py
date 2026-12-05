"""IR1cf (#1603; docs/design/reponse-identite.md §9.2, §9.4, §9.14): identity's register of executions —
``~/.eregion/identity/executions.json``, beside its register of nonces, in the directory it alone mounts.

One entry per verb taken, by ``identity_queue.consumed_key`` (``sha256:<the proposal>|<the verb>``): the card,
the verb, the target, the request and its service (IR1cn), the principal's state just before (``before``:
``accountEnabled`` read in Graph), the time, and how it ended (``state``):

        claimed       written durably (the file fsync'd, then its directory) before the call to Graph
        done          the call answered; ``held``: Graph read again says the state the verb leaves
        failed        the call failed — the verb stays taken: Graph may have acted, a human checks
        interrupted   a stop between the claim and its end (``recover``): never run again

A verb is written here before Graph is called, never after: a crash between the two leaves it taken, and the
proposal is never acted on twice (``consumed``). A verb whose guard of state refuses (``nothing_to_do``: the
principal disabled already) writes nothing — it burns neither itself nor its way back, which asks a ``done``
of the verb it undoes, seen active before (§9.2: identity enables only what it disabled itself).

**The rate** (§9.4, option C, Jonathan 04/12): one verb per card — its way back aside — and **one verb per hour
for the whole test tenant**, the way back included: a way back after a disabling waits for the end of the hour.
Judged after the critical guards (the enrolment, read in Graph, and the evidence read already), before the
principal is read in Graph (``rate_refusal``), and again in the claim's lock (``claim``).

Entries older than ``KEEP_DAYS`` are forgotten: a proposal is acted on within ``PROPOSAL_MAX_AGE_S`` of its
signature, and a way back past them is a human's step. Unreadable, of another form, too large: ``Unavailable``
— nothing runs (``register_unavailable``).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from pathlib import Path

from eregion_core import action_queue as aq
from eregion_core import identity_queue as iq

NAME = "executions.json"
MAX_BYTES = 512 * 1024
KEEP_DAYS = 30
PER_CARD = 1                # verbs per card, its way back aside
PER_HOUR = 1                # verbs per hour for the whole test tenant, the way back included
HOUR = timedelta(hours=1)
STATES = ("claimed", "done", "failed", "interrupted")
WAY_BACK = frozenset(iq.UNDO.values())


class Unavailable(Exception):
    """The register cannot be read or written: nothing runs."""


class Taken(Exception):
    """The register refuses a verb: ``code`` one of ``identity_queue.REFUSALS``."""

    def __init__(self, code: str, detail: str = ""):
        self.code, self.detail = code, detail
        super().__init__(f"{code}: {detail}")


def _iso(at: datetime) -> str:
    return aq._iso(at)


class Register:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else iq.executor_dir() / NAME
        self._lock = threading.Lock()

    # ── Read, write ────────────────────────────────────────────────────────────────────

    def _read(self) -> dict[str, dict]:
        from eregion_core import channel_reader
        try:
            data = channel_reader.read_file(self.path, MAX_BYTES)
        except FileNotFoundError:
            return {}
        except OSError as e:
            raise Unavailable(f"{self.path}: {type(e).__name__}") from None
        try:
            doc = json.loads(data.decode("utf-8"))
            entries = doc["executions"]
            if set(doc) != {"executions"} or not isinstance(entries, dict):
                raise ValueError
            for key, e in entries.items():
                if not isinstance(e, dict) or e.get("state") not in STATES:
                    raise ValueError
                when = datetime.fromisoformat(e["at"])
                if when.tzinfo is None or not isinstance(key, str):
                    raise ValueError
        except Exception:
            raise Unavailable(f"{self.path} is not a register of executions") from None
        return entries

    def _write(self, entries: dict[str, dict]) -> None:
        from eregion_core import channel_reader
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            channel_reader.write_file(self.path, json.dumps({"executions": entries}, sort_keys=True),
                                      mode=0o600, sync=True)
        except OSError as e:
            raise Unavailable(f"{self.path} not written: {type(e).__name__}") from None

    def _locked(self):
        return _Both(self._lock, self.path)

    # ── What it says ───────────────────────────────────────────────────────────────────

    def consumed(self) -> frozenset[str]:
        """The verbs taken, each by its ``consumed_key`` — whatever their end: a verb is never taken twice."""
        with self._locked():
            return frozenset(self._read())

    def entry(self, key: str) -> dict | None:
        with self._locked():
            e = self._read().get(key)
        return dict(e) if e else None

    def of_request(self, request: str, service: str, at: str) -> dict | None:
        """IR1cn: the entry of the verb a request took — its card, its verb, its target, written from the request
        verified, and kept ``KEEP_DAYS`` once the request is gone. Only the entry of **this** judgement: the same
        request, claimed at ``at`` — the time of the receipt ``received`` the judgement wrote, ``claim`` written
        with the same ``now`` — and from the same ``service`` (an entry of an identity of before IR1cn names none:
        its ``at`` alone says it). Never the entry of another judgement of the same id: another service's request,
        or the same name come again once its receipt was swept (IR1cn r1, finding 1). None when it took none (or,
        never seen, more than one entry names it: whose it is cannot be said)."""
        with self._locked():
            found = [e for e in self._read().values() if e.get("request") == request
                     and e.get("at") == at
                     and e.get("service", service) == service]
        return dict(found[0]) if len(found) == 1 else None

    def last(self) -> datetime | None:
        """When the last verb was taken — the hour's rate starts from it."""
        with self._locked():
            ats = [datetime.fromisoformat(e["at"]) for e in self._read().values()]
        return max(ats) if ats else None

    @staticmethod
    def _rate(entries: dict[str, dict], card: str, verb: str, now: datetime) -> Taken | None:
        if verb not in WAY_BACK:
            ran = [e for e in entries.values() if e.get("card") == card and e.get("verb") not in WAY_BACK]
            if len(ran) >= PER_CARD:
                return Taken("card_rate", f"{iq.REFUSALS['card_rate']} ({ran[0].get('verb')})")
        recent = sorted(datetime.fromisoformat(e["at"]) for e in entries.values()
                        if datetime.fromisoformat(e["at"]) > now - HOUR)
        if len(recent) >= PER_HOUR:
            nxt = recent[-PER_HOUR] + HOUR
            return Taken("tenant_rate", f"{iq.REFUSALS['tenant_rate']} — the next verb at {_iso(nxt)}, in "
                                        f"{max(0, int((nxt - now).total_seconds()) // 60) + 1} min")
        return None

    def rate_refusal(self, card: str, verb: str, now: datetime) -> Taken | None:
        """The rate, read before the principal is read in Graph — the claim judges it again, in its lock."""
        with self._locked():
            return self._rate(self._read(), card, verb, now)

    # ── Write ──────────────────────────────────────────────────────────────────────────

    def claim(self, key: str, *, card: str, verb: str, target: str, request: str, service: str, before: bool,
              now: datetime) -> None:
        """The verb taken, written durably — before the call to Graph. ``Taken`` when it was already
        (``proposal_consumed``) or the rate refuses; ``Unavailable`` when it cannot be written."""
        with self._locked():
            entries = self._read()
            if key in entries:
                raise Taken("proposal_consumed", iq.REFUSALS["proposal_consumed"])
            refused = self._rate(entries, card, verb, now)
            if refused:
                raise refused
            cutoff = now - timedelta(days=KEEP_DAYS)
            entries = {k: e for k, e in entries.items() if datetime.fromisoformat(e["at"]) > cutoff}
            entries[key] = {"card": card, "verb": verb, "target": target, "request": request, "service": service,
                            "before": bool(before), "at": _iso(now), "state": "claimed", "held": None}
            self._write(entries)

    def settle(self, key: str, state: str, *, held: bool | None = None) -> None:
        """How a claimed verb ended (``done``, ``failed``, ``interrupted``) — never unclaimed."""
        if state not in STATES[1:]:
            raise ValueError(f"not an end of a verb: {state!r}")
        with self._locked():
            entries = self._read()
            if key not in entries:
                raise Unavailable(f"{key[:20]}… is not in the register: its end is not written")
            entries[key] = dict(entries[key], state=state, held=held)
            self._write(entries)

    def interrupted(self) -> list[str]:
        """At the start: every verb still ``claimed`` was cut by a stop — said ``interrupted``, never run
        again. Their keys."""
        with self._locked():
            entries = self._read()
            cut = [k for k, e in entries.items() if e["state"] == "claimed"]
            if cut:
                for k in cut:
                    entries[k] = dict(entries[k], state="interrupted")
                self._write(entries)
        return cut

    def undone_by_me(self, proposal: str, verb: str) -> str:
        """Why the way back of ``verb`` on ``proposal`` would enable what identity did not disable itself —
        "" when it may (§9.2): its verb ``done``, held, the principal seen active just before."""
        e = self.entry(f"{proposal}|{verb}")
        if e is None:
            return "identity never took this verb on this proposal"
        if e["state"] != "done":
            return (f"its verb ended {e['state']}: whether identity disabled the principal is not known — "
                    "enable it by hand, once checked")
        if not e.get("before"):
            return "the principal was disabled before identity's verb: identity never enables what it did not disable"
        if e.get("held") is not True:
            return "Graph never said the principal disabled after identity's verb"
        return ""


class _Both:
    """The register's thread lock, then its lock between processes (``<register>.lock``, flock)."""

    def __init__(self, lock: threading.Lock, path: Path):
        self.lock, self.path, self._cm = lock, path, None

    def __enter__(self):
        self.lock.acquire()
        try:
            self._cm = aq._between_processes(self.path)
            self._cm.__enter__()
        except OSError as e:
            self.lock.release()
            raise Unavailable(f"{self.path}: its lock not taken ({type(e).__name__})") from None
        return self

    def __exit__(self, *exc):
        try:
            self._cm.__exit__(*exc)
        finally:
            self.lock.release()
        return False
