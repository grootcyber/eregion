"""SEC-A3f (#1405, Partie de #632): the blobs of the VNet flow logs, read strictly, and the proof of a connection
(docs/design/corroboration.md, §3.10, Q5) — pure: no Azure, no network, a body of bytes in, records out.

**The blob** (CR14, read at the bench on 30/11, #632): one per hour and per network card, its records under
`records[].flowRecords.flows[].flowGroups[].flowTuples[]`, each tuple a line of 13 fields — the instant (ms), the
5-tuple (source, destination, their ports, the protocol), the direction (`I`, `O`), the state (`B`egin,
`C`ontinuing, `E`nd, `D`enied), the encryption, then the packets and bytes of each way: from the source to the
destination, then back. Network Watcher appends a record about each minute: a block before the closing `]}`,
whose prefix never changes. So a blob is read once whole, then **only its new blocks** (`Blob.more`, a range from
the end of its last record): what was read is never read again.

**Strict.** A document that is not `{"records":[…]}`, a record of a version this reader does not know
(`flowLogVersion`, `KNOWN_VERSIONS`), of another card than its blob's, a tuple that is not 13 fields each of its
form: `Unreadable` — the source says `unknown`, a card, never a proof read in a shape it does not know.

**The proof** (`connections`): for one address, the 5-tuples of that address to port 22 of one of the VM's
addresses — **the registry's**, never `Computer` nor `HostIP` of the line —, TCP, inbound, allowed
(`_may_prove`), with a record in the window; whose source port is one sshd wrote for that address (CR13, the
bench on 30/11: 590 addresses made established connections to port 22 with no failure in Syslog — banner
readers; « c'est le port source relié à la ligne de sshd qui fait la preuve »); and **more than a handshake each
way** (`Thresholds`): at least `MIN_PACKETS` packets, and a mean size of packet at or above the threshold, from
the VM (its banner and its `KEXINIT`: a source with a spoofed address never receives the VM's sequence numbers,
never makes sshd answer) and from the source. SYN-ACKs retransmitted, RSTs in number, a SYN alone (~40 to
74 bytes each) stay below.
"""
from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass, field, replace
from typing import Iterable, NamedTuple

CONTAINER = "insights-logs-flowlogflowevent"
KNOWN_VERSIONS = frozenset({4})          # the VNet flow logs' format (CR14): another, a card
SSH_PORT = 22
TCP = 6
DENIED = "D"
STATES = frozenset({"B", "C", "E", DENIED})
FIELDS = 13
MIN_PACKETS = 2                          # each way: a SYN-ACK and a banner, a SYN and its ACK
TUPLES_MAX = 300_000                     # what one blob may hold, its new blocks with it
KEPT_MAX = 50_000                        # the tuples kept of one blob (those that may prove)
TAIL = 64                                # the bytes before the end of the last record, read again to check
_ENC = re.compile(r"^[A-Z][A-Z0-9_]{0,40}$")
_DIGITS = re.compile(r"^[0-9]{1,20}$")
_MAC = re.compile(r"[^0-9A-F]")
_DECODER = json.JSONDecoder()


class Unreadable(ValueError):
    """A blob this reader does not read: its lines say `unknown`, never a proof."""


class Tuple(NamedTuple):
    at_ms: int
    src: str
    dst: str
    sport: int
    dport: int
    proto: int
    direction: str
    state: str
    pkts_out: int        # from the source to the destination
    bytes_out: int
    pkts_in: int         # from the destination back to the source
    bytes_in: int


@dataclass(frozen=True)
class Thresholds:
    """More than a handshake, each way (CR13): the mean size of a packet from the VM and from the source."""

    vm_mean_bytes: float = 75.0
    peer_mean_bytes: float = 75.0


def mac(value) -> str:
    """A card's MAC as the blobs write it: twelve hex digits, upper case, no separator ("" when it is not one)."""
    text = _MAC.sub("", str(value or "").upper())
    return text if len(text) == 12 else ""


def canon_ip(value) -> str:
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        return ""


def _count(text: str, state: str) -> int:
    if text == "" and state == DENIED:
        return 0                         # a denied flow may carry no count
    if not _DIGITS.match(text):
        raise Unreadable(f"a count that is not a number ({text[:20]!r})")
    return int(text)


def parse_tuple(text) -> Tuple:
    """One tuple of 13 fields, each of its form — else `Unreadable`."""
    if not isinstance(text, str) or len(text) > 400:
        raise Unreadable("a tuple that is not a line of text")
    f = text.split(",")
    if len(f) != FIELDS:
        raise Unreadable(f"a tuple of {len(f)} fields, not {FIELDS}")
    src, dst = canon_ip(f[1]), canon_ip(f[2])
    if not src or not dst:
        raise Unreadable("a tuple whose addresses do not read")
    if not all(_DIGITS.match(x) for x in (f[0], f[3], f[4], f[5])):
        raise Unreadable("a tuple whose instant, ports or protocol are not numbers")
    sport, dport = int(f[3]), int(f[4])
    if sport > 65535 or dport > 65535:
        raise Unreadable("a port beyond 65535")
    if f[6] not in ("I", "O") or f[7] not in STATES or not _ENC.match(f[8]):
        raise Unreadable(f"a tuple of a direction, state or encryption unknown ({f[6]!r}, {f[7]!r})")
    return Tuple(int(f[0]), src, dst, sport, dport, int(f[5]), f[6], f[7],
                 _count(f[9], f[7]), _count(f[10], f[7]), _count(f[11], f[7]), _count(f[12], f[7]))


def _may_prove(t: Tuple) -> bool:
    """A record that may prove a connection to sshd: inbound, TCP, to port 22, allowed (M4586)."""
    return t.direction == "I" and t.proto == TCP and t.dport == SSH_PORT and t.state != DENIED


@dataclass
class Blob:
    """What was read of one blob: its records' newest instant (the test of life, CR6), the tuples that may
    prove, and where its last record ends (`off`) — the next read starts there."""

    card: str
    etag: str = ""
    off: int = 0
    tail: bytes = b""
    records: int = 0
    tuples: int = 0
    newest_ms: int = 0
    kept: list = field(default_factory=list)

    def _record(self, rec) -> None:
        if not isinstance(rec, dict):
            raise Unreadable("a record that is not an object")
        version = rec.get("flowLogVersion")
        if type(version) is not int or version not in KNOWN_VERSIONS:
            raise Unreadable(f"a record of version {str(version)[:12]!r}: not one this reader knows "
                             f"({', '.join(str(v) for v in sorted(KNOWN_VERSIONS))})")
        if mac(rec.get("macAddress")) != self.card:
            raise Unreadable("a record of another network card than its blob's")
        flows = (rec.get("flowRecords") or {}).get("flows") if isinstance(rec.get("flowRecords"), dict) else None
        if not isinstance(flows, list):
            raise Unreadable("a record without its flows")
        for flow in flows:
            groups = flow.get("flowGroups") if isinstance(flow, dict) else None
            if not isinstance(groups, list):
                raise Unreadable("a flow without its groups")
            for group in groups:
                tuples = group.get("flowTuples") if isinstance(group, dict) else None
                if not isinstance(tuples, list):
                    raise Unreadable("a group without its tuples")
                for text in tuples:
                    t = parse_tuple(text)
                    self.tuples += 1
                    if self.tuples > TUPLES_MAX:
                        raise Unreadable(f"more than {TUPLES_MAX} tuples in one blob")
                    self.newest_ms = max(self.newest_ms, t.at_ms)
                    if _may_prove(t):
                        if len(self.kept) >= KEPT_MAX:
                            raise Unreadable(f"more than {KEPT_MAX} connections to port 22 in one blob")
                        self.kept.append(t)
        self.records += 1

    def _records(self, text: str, i: int, first: bool) -> int:
        """The records from `i` on, each after its comma (none before the first of the blob), up to `]}`."""
        n = len(text)
        while True:
            while i < n and text[i] in " \t\r\n":
                i += 1
            if i < n and text[i] == "]":
                j = i + 1
                while j < n and text[j] in " \t\r\n":
                    j += 1
                if j >= n or text[j] != "}" or text[j + 1:].strip():
                    raise Unreadable("a document that does not end with ]}")
                return i
            if not first:
                if i >= n or text[i] != ",":
                    raise Unreadable("records not separated by a comma")
                i += 1
                while i < n and text[i] in " \t\r\n":
                    i += 1
            try:
                rec, i = _DECODER.raw_decode(text, i)
            except (ValueError, RecursionError) as exc:     # a JSON nested past Python's stack: unread
                raise Unreadable(f"a record that is not JSON ({type(exc).__name__}: {str(exc)[:60]})") from None
            self._record(rec)
            first = False

    def whole(self, body: bytes, etag: str = "") -> "Blob":
        """The blob read whole: `{"records":[…]}`, ASCII, each record strict."""
        self.etag, self.off, self.tail, self.records, self.tuples, self.newest_ms = etag, 0, b"", 0, 0, 0
        self.kept = []
        if not body.isascii():
            raise Unreadable("a blob that is not ASCII")
        text = body.decode("ascii")
        m = re.match(r'\s*\{\s*"records"\s*:\s*\[', text)
        if not m:
            raise Unreadable('a document that is not {"records":[…]}')
        end = self._records(text, m.end(), True)
        self._mark(body, end)
        return self

    def more(self, body: bytes, etag: str) -> "Blob":
        """The new blocks, read into a copy: `body` starts TAIL bytes before the end of the last record read
        (`off`), and those bytes must be the same — else `Unreadable`, and the caller reads the blob whole again.
        This blob never changes: a read that fails leaves it as it was (nothing counted twice after)."""
        if len(body) < len(self.tail) or body[:len(self.tail)] != self.tail or not body.isascii():
            raise Unreadable("the blob changed before its last record: read again whole")
        got = replace(self, kept=list(self.kept))
        text = body[len(self.tail):].decode("ascii")
        end = got._records(text, 0, got.records == 0)
        got.etag = etag
        got._mark(body[len(self.tail):], end, self.off)
        return got

    def _mark(self, body: bytes, end: int, base: int = 0) -> None:
        self.off = base + end
        whole = (self.tail + body[:end]) if base else body[:end]
        self.tail = whole[-TAIL:]


@dataclass
class _Five:
    """One session of a 5-tuple: from its `B` (or the first record read) to its `E`, its counts its own."""

    sport: int
    first_ms: int
    last_ms: int
    pkts_out: int = 0
    bytes_out: int = 0
    pkts_in: int = 0
    bytes_in: int = 0
    seen: bool = False


PAIR_S = 120                             # a line of failure and its session, at most this apart (§3.4)


def _sessions(kept: Iterable[Tuple], peer: str, addresses: set, lo_ms: int, hi_ms: int) -> list[_Five]:
    """The sessions of each 5-tuple from `peer` to one of `addresses`: a `B` opens one, an `E` closes it — a
    source port used again later is another session, never summed with the first (constat 2)."""
    by: dict[tuple, list] = {}
    for t in kept:
        if t.src == peer and t.dst in addresses:
            by.setdefault((t.src, t.sport, t.dst, t.dport, t.proto), []).append(t)
    out: list[_Five] = []
    for records in by.values():
        cur: _Five | None = None
        for t in sorted(records, key=lambda r: (r.at_ms, "BCE".index(r.state) if r.state in "BCE" else 1)):
            if cur is None or t.state == "B":
                cur = _Five(t.sport, t.at_ms, t.at_ms)
                out.append(cur)
            cur.last_ms = t.at_ms
            cur.pkts_out, cur.bytes_out = cur.pkts_out + t.pkts_out, cur.bytes_out + t.bytes_out
            cur.pkts_in, cur.bytes_in = cur.pkts_in + t.pkts_in, cur.bytes_in + t.bytes_in
            cur.seen = cur.seen or lo_ms <= t.at_ms <= hi_ms
            if t.state == "E":
                cur = None
    return sorted(out, key=lambda a: a.first_ms)


def connections(kept: Iterable[Tuple], peer: str, addresses: set, lines, lo_ms: int, hi_ms: int,
                th: Thresholds) -> list[tuple[int, int]]:
    """(first, last) ms of each session that proves `peer` (§3.10): a session of a 5-tuple from `peer` to one of
    the VM's `addresses` (the registry's, never the line's), with a record in [lo_ms, hi_ms], more than a
    handshake each way **on its own counts**, and paired with one line of failure sshd wrote in the rule's
    window — `lines`, (port, first ms, last ms) of the failures of that address: the same source port, at most
    `PAIR_S` apart (constat 3, Jonathan, 01/12). A port written by no line of the window pairs with nothing."""
    pair = PAIR_S * 1000
    out = []
    for a in _sessions(kept, peer, addresses, lo_ms, hi_ms):
        if not a.seen:
            continue
        if not any(port == a.sport and first - pair <= a.last_ms and a.first_ms <= last + pair
                   for port, first, last in lines):     # M8944
            continue
        if not _beyond_handshake(a, th):        # M4583
            continue
        out.append((a.first_ms, a.last_ms))
    return out


def _beyond_handshake(a: _Five, th: Thresholds) -> bool:
    """More than a handshake each way (CR13): packets enough, and a mean size at or above the threshold."""
    if a.pkts_in < MIN_PACKETS or a.pkts_out < MIN_PACKETS:
        return False
    return a.bytes_in / a.pkts_in >= th.vm_mean_bytes and a.bytes_out / a.pkts_out >= th.peer_mean_bytes
