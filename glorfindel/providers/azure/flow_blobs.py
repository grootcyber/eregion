"""SEC-A3f (#1405, Partie de #632): the source of proof `flow_blobs` — a connection of an address to port 22 of the
VM, read connection by connection in the blobs of the VNet flow logs (docs/design/corroboration.md, §3.10, Q5;
the contract it fills: §3.11, `glorfindel/proof_source.py`). Read-only, by the watch's identity.

For one VM of the registry, one read for every line of the pass (`judge`):

1. **The account's writers** (CR15, `flow_access.writers`): no identity of a VM of the registry may write the
   account, on it, above it or below it. Checked at the first read after the watch starts, at each reading of
   the configuration (a new declaration), when the registry changes, and at least every `WRITERS_TTL_S` (a check
   whose read failed: again after `WRITERS_RETRY_S`). One that can: the source is refused — every line
   `unknown`, a card (« compte des flux écrit depuis une VM »).
2. **The VM's cards** (`flow_access.interfaces`): every private address of every network card of the VM **of
   the registry**, and their MACs (their blobs) — never `Computer` nor `HostIP` of the line.
3. **The ports sshd wrote** (CR13, measured at the bench on 30/11, #632: « c'est le port source relié à la ligne
   de sshd qui fait la preuve »): one query of the rule's workspace, `Syslog` of that VM, the failures of sshd the
   rule counts (`auth`, `Failed password`, `Invalid user`) that end `from <address> port <n>`, in the windows. No
   port read for an address: `unknown`. It narrows the proof, it does not change its nature: any local account
   reads the source ports of the connections established, and a forger who watches them can name one (open
   until the audit, SEC-A3e).
4. **The blobs** (`flow_store`): each hour the windows touch, of each card, its new blocks only.
5. **The test of life** (CR6): no record for the VM's cards in `silent_s`: the source is silent, `unknown`.
6. **Each line** (`flow_records.connections`): a connection proves the address — `corroborated`. None, while the
   blobs are not yet written past the window and the wait (`wait_s`) is not over: `pending`, until then
   (SEC-A3c waits for it). Otherwise: `uncorroborated`.

It judges the brute forces (`covers`: an address, a technique of T1110): the flows prove that an address spoke to
sshd, never a login nor root (B3a's facts are the audit's, SEC-A3e).
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from glorfindel import kql, proof_source
from glorfindel.providers.azure import flow_access, flow_store
from glorfindel.providers.azure.flow_records import SSH_PORT, Thresholds, canon_ip, connections

logger = logging.getLogger(__name__)

KIND = "flow_blobs"
SKEW_S = 120                    # the two clocks, the VM's and Azure's (§3.4; correlation.PROOF_SKEW_S)
SILENT_S = 600.0                # no record for the VM's cards this long: silent (CR6: one each minute at the bench)
HOURS_MAX = 4                   # the hours one read covers at most (the windows, the test of life)
WRITERS_TTL_S = 3600.0          # a check that read everything: kept an hour (or to the next reading of the config)
WRITERS_RETRY_S = 90.0          # a check whose read failed (a 429, a timeout): read again soon, never an hour
CARDS_TTL_S = 300.0
PORT_ROWS_MAX = 2000
WHY = proof_source.WHY_MAX
_LOCK = threading.Lock()
_CHECK: dict = {}               # the last check of the writers: its declaration, its VMs, when, its answer
_CARDS: dict[str, tuple[float, list]] = {}
_clock = time.monotonic

# The ports sshd wrote for these addresses on this VM, in the lines the shipped rule counts only — a failure
# (`Failed password`, `Invalid user`) under `auth`, never an `Accepted` nor another line of sshd: a real login
# must not lend its port to failures forged in its name. The end of its line, as the rule reads it (SEC2).
# By the minute (constat 3, Jonathan, 01/12): each line keeps its instant, never the extent of a port over the
# windows of several lines — a port with no line in the rule's window pairs with nothing.
_PORTS_Q = """Syslog
| where TimeGenerated between (datetime(%(start)s) .. datetime(%(end)s))
| where _ResourceId =~ %(rid)s
| where Facility == "auth" and ProcessName in ("sshd", "sshd-session")
| where SyslogMessage has "Failed password" or SyslogMessage has "Invalid user"
| extend SourceIP = extract(@"from (\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}) port \\d+( ssh2)?( \\[preauth\\])?\\]?\\s*$", 1, SyslogMessage),
         SourcePort = toint(extract(@"from \\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3} port (\\d+)( ssh2)?( \\[preauth\\])?\\]?\\s*$", 1, SyslogMessage))
| where SourceIP in (%(ips)s) and isnotnull(SourcePort)
| summarize First = min(TimeGenerated), Last = max(TimeGenerated) by SourceIP, SourcePort, bin(TimeGenerated, 1m)
| take %(limit)d"""


def source(declaration: proof_source.Declaration) -> "FlowBlobs":
    """The reader of a declared `flow_blobs` (rule 1 of the contract)."""
    return FlowBlobs(declaration)


def _hm(when: datetime) -> str:
    return f"{when.astimezone(timezone.utc):%H:%M}"


def _at(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        got = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return got if got.tzinfo else got.replace(tzinfo=timezone.utc)


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat(timespec="seconds")


def _registry() -> list[str]:
    from glorfindel import discovery
    return [a.resource_id for a in discovery.get_registry().all() if getattr(a, "resource_id", "")]


def _number(params, key: str, default: float) -> float:
    try:
        return float(params.get(key, default))
    except (TypeError, ValueError):
        return default


class FlowBlobs:
    """The source `flow_blobs` (proof_source.ProofSource). `arm`, `store`, `registry`: a test's."""

    kind = KIND

    def __init__(self, declaration: proof_source.Declaration, *, arm=None, store=None, registry=None) -> None:
        self.decl = declaration
        self.storage_id = str(declaration.params.get("storage_account_id") or "")
        self.arm = arm or flow_access.Arm()
        self.store = store or flow_store.store(self.storage_id)
        self.registry = registry or _registry
        p = declaration.params
        self.thresholds = Thresholds(_number(p, "vm_mean_bytes", Thresholds.vm_mean_bytes),
                                     _number(p, "peer_mean_bytes", Thresholds.peer_mean_bytes))
        self.silent_s = _number(p, "silent_s", SILENT_S)
        from glorfindel.corroboration_wait import WAIT_DEFAULT_S
        self.wait_s = float(declaration.wait_s or WAIT_DEFAULT_S[KIND])

    def covers(self, claim: proof_source.Claim) -> bool:
        """An address, a brute force (T1110 and its sub-techniques): the flows prove it spoke to sshd."""
        return claim.family == "address" and str(claim.ttp or "").upper().split(".")[0] == "T1110"

    # ── 1. the writers of the account (CR15) ──

    def refusal(self, resource_id: str) -> str:
        """Why the account is no proof now — "" when no identity of a VM of the registry can write it."""
        vms = frozenset(r.rstrip("/").lower() for r in [*self.registry(), resource_id] if r)
        with _LOCK:
            c = dict(_CHECK)
            if c.get("decl") is self.decl and c.get("vms") == vms and _clock() - c.get("at", 0.0) < c.get("ttl", 0):
                return c["why"]
            ttl = WRITERS_TTL_S
            try:
                principals: dict = {}
                for rid in sorted(vms):
                    principals.update(flow_access.identities(self.arm, rid))
                why = flow_access.writers(self.arm, self.storage_id, principals)
            except flow_access.AccessError as exc:
                why, ttl = f"the account's writers not checked: {exc}", WRITERS_RETRY_S
            _CHECK.clear()
            _CHECK.update(decl=self.decl, vms=vms, at=_clock(), ttl=ttl, why=why)
        if why:
            logger.warning("corroboration: the source flow_blobs refused — %s", why)
        return why

    # ── 2. the VM's cards ──

    def cards(self, resource_id: str) -> list:
        key = resource_id.rstrip("/").lower()
        with _LOCK:
            at, got = _CARDS.get(key, (0.0, []))
        if got and _clock() - at < CARDS_TTL_S:
            return got
        got = flow_access.interfaces(self.arm, resource_id)
        with _LOCK:
            _CARDS[key] = (_clock(), got)
        return got

    # ── 3. the ports sshd wrote ──

    def ports(self, resource_id: str, claims, context) -> dict[str, list]:
        """{address: [(port, first, last)]}: the failures sshd wrote on this VM in the rules' windows, each port
        by the minute — the instants of its lines, never an extent that spans windows."""
        if context.run_query is None:
            raise flow_access.AccessError("the ports sshd wrote are not read here (no query of the rule)")
        ips = sorted({c.ip for c in claims if canon_ip(c.ip) and ":" not in c.ip})
        if not ips:
            return {}
        lo = min(c.window[0] for c in claims).astimezone(timezone.utc)
        hi = max(c.window[1] for c in claims).astimezone(timezone.utc)
        query = _PORTS_Q % {"start": f"{lo:%Y-%m-%dT%H:%M:%SZ}", "end": f"{hi:%Y-%m-%dT%H:%M:%SZ}",
                            "rid": kql.literal(kql.resource_id(resource_id)),
                            "ips": ", ".join(kql.literal(kql.ip(i)) for i in ips), "limit": PORT_ROWS_MAX + 1}
        try:
            rows = context.run_query(query, timespan=(lo - timedelta(minutes=5), hi + timedelta(minutes=1)))
        except Exception as exc:
            raise flow_access.AccessError(f"the ports sshd wrote unread ({type(exc).__name__}: "
                                          f"{str(exc)[:100]})") from None
        if not isinstance(rows, list) or len(rows) > PORT_ROWS_MAX:
            raise flow_access.AccessError("the ports sshd wrote: an answer unreadable or past its bound")
        out: dict[str, list] = {}
        for row in rows:
            ip, first, last = canon_ip((row or {}).get("SourceIP")), _at(row.get("First")), _at(row.get("Last"))
            try:
                port = int(row.get("SourcePort"))
            except (TypeError, ValueError):
                continue
            if ip and first and last and 0 < port <= 65535:
                out.setdefault(ip, []).append((port, first, last))
        return out

    # ── the read ──

    def judge(self, resource_id: str, claims, context) -> list[proof_source.Finding]:
        """One read for this VM: one finding per claim, in their order (rule 2)."""
        def all_(status: str, why: str) -> list:
            return [proof_source.Finding(status, why=why[:WHY])] * len(claims)

        refusal = self.refusal(resource_id)                    # M4587
        if refusal:
            return all_("unknown", refusal)
        vm = resource_id.rstrip("/").rsplit("/", 1)[-1]
        now = context.now
        skew = timedelta(seconds=SKEW_S)
        try:
            cards = self.cards(resource_id)
            sshd = self.ports(resource_id, claims, context)
            start = min([c.window[0] - skew for c in claims] + [now - timedelta(seconds=self.silent_s)])
            if len(flow_store.hours(start, now)) > HOURS_MAX:
                return all_("unknown", f"the windows span more than {HOURS_MAX} hours of flows: not read")
            blobs = self.store.read([card for card, _ips in cards], start, now)
        except (flow_access.AccessError, flow_store.StoreError, kql.UnsafeValue) as exc:
            return all_("unknown", f"the flows not read: {exc}")
        newest = max((b.newest_ms for b in blobs), default=0)
        if not newest or (now - datetime.fromtimestamp(newest / 1000, tz=timezone.utc)).total_seconds() > \
                self.silent_s:
            since = f"since {_hm(datetime.fromtimestamp(newest / 1000, tz=timezone.utc))} UTC" if newest else \
                f"in the last {int(self.silent_s // 60)} min"
            return all_("unknown", f"the source is silent: no flow of {vm}'s network cards {since} (CR6)")
        newest_at = datetime.fromtimestamp(newest / 1000, tz=timezone.utc)
        kept = [t for b in blobs for t in b.kept]
        return [self._one(claim, cards, sshd, kept, now, newest_at, vm) for claim in claims]

    def _one(self, claim, cards, sshd, kept, now: datetime, newest_at: datetime, vm: str) -> proof_source.Finding:
        skew = timedelta(seconds=SKEW_S)
        lo, hi = claim.window[0] - skew, claim.window[1] + skew
        between = f"between {_hm(lo)} and {_hm(hi)} UTC"
        to = frozenset(a for _card, ips in cards for a in ips)    # the registry's addresses (M4534)
        # The failures the rule counted, in its own window only (constat 3): each its port and its instant.
        start, end = claim.window
        lines = [(p, int(first.timestamp() * 1000), int(last.timestamp() * 1000))
                 for p, first, last in sshd.get(claim.ip, ()) if first <= end and last >= start]
        if not lines:
            return proof_source.Finding("unknown", why=(
                f"no failure that sshd wrote for {claim.ip} on {vm} between {_hm(start)} and {_hm(end)} UTC: "
                "the proof by port cannot be read")[:WHY])
        found = connections(kept, claim.ip, to, lines, int(lo.timestamp() * 1000), int(hi.timestamp() * 1000),
                            self.thresholds)
        if found:
            first, last = min(f for f, _ in found), max(x for _, x in found)
            return proof_source.Finding("corroborated", why=(
                f"{len(found)} established connection(s) of {claim.ip} to port {SSH_PORT} of {vm} {between}, "
                "each paired with a failure sshd wrote, its port and its instant")[:WHY],
                evidence={"connections": len(found), "first": _iso(first), "last": _iso(last)})
        until = hi + timedelta(seconds=self.wait_s)
        if newest_at < hi and now < until:
            return proof_source.Finding("pending", why=(
                f"no established connection of {claim.ip} to port {SSH_PORT} of {vm} yet (flows read up to "
                f"{_hm(newest_at)} UTC)")[:WHY], until=until.isoformat())
        return proof_source.Finding("uncorroborated", why=(
            f"no established connection of {claim.ip} to port {SSH_PORT} of {vm} {between} (flows read up to "
            f"{_hm(newest_at)} UTC)")[:WHY])
