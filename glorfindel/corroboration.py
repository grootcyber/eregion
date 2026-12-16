"""SEC-A3b (#1391, Partie de #632): the corroboration, its core — an action that disrupts, decided on a line a
local user of the VM could have written, waits for a proof from another source (docs/design/corroboration.md).

The code judges, never the model (§3.1):

- **Which lines need a proof** — by the shape of the rule's query, in a closed list (Q4,
  `glorfindel/corroboration_query.py`). A query that reads only `Perf`, `StorageBlobLogs`, `NTANetAnalytics`,
  the audit table (or the control plane's, the identities') is `not_required`; `Syslog`, a table unknown, a
  rule of the client or a proposed one, a shape the reader does not know: required.
- **The step** (`settle`) runs in the RulePoller's pass, outside its lock, after the routing (and on the path
  of `respond`, `judge_signal`: the same judgment). It asks each declared source (`glorfindel/proof_source.py`,
  the interface SEC-A3f and SEC-A3e fill) one read per VM for every line of the pass, under a ceiling of
  reads per rule and per pass. A fault never stops the pass: its lines are `unknown`.
- **The verdict travels beside the signal, never in it** (§3.3): on the signal's object (`carry`, a `dict`
  whose attribute `json.dumps` never writes), then in `GlorfindelState["corroboration"]` (`respond`), never a
  key of the signal nor a column of the row — `_build_user_message` writes the whole signal, and what the
  model reads does not change by a byte. A key `corroboration` coming in (a line of `runs/`, a row, a
  signal copied by `resolve_attack_started`) is taken off and never read (`strip`).
- **The verdict is bound to its target**: the VM of the registry and the address read in the line. The guard
  of `decide` (`guard`, `_apply_corroboration_guard`) compares them with what the action would aim at — the
  address `block_suspicious_ip` would block, the VM `isolate_vm` would isolate — and holds every disruptive
  action whose verdict is neither `corroborated` nor `not_required` for that target. An absent verdict is
  `uncorroborated` (fail closed). **An action that names an address** (`ADDRESS_ACTIONS`, ISO9 R-B05) has one
  proof of it, its flows (`flow_blobs`): a verdict `not_required` (a table the VM cannot write), or corroborated
  by no flow source, is `unknown` for it — a card, approvable in one click (`address_unproven`).
- **Two cards** (Q8): `corroboration_pending` (`pending`, `unknown`: the proof not there yet, or not read —
  approvable in one click) and `uncorroborated_signal` (a live source said no — never in one click).
- **The snapshot** (Q2) stays autonomous without a proof, capped: one not corroborated per VM and per hour.
- **The wait** (SEC-A3c, Q3, `glorfindel/corroboration_wait.py`): a card `corroboration_pending` on a proof that
  may still come opens an entry (`held`); the RulePoller reads it again in the same read per VM (`settle`'s
  `windows`), and the proof arrived in time makes one second signal, which goes the whole way again.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import math
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import MappingProxyType

from glorfindel import corroboration_query, proof_source

logger = logging.getLogger(__name__)

KEY = "corroboration"
STATUSES = ("corroborated", "uncorroborated", "pending", "unknown", "not_required")
PASSES = ("corroborated", "not_required")
# `held_by` of `decide`, and the type of each card (`agent._HELD_BY_TYPE`; Q8).
HELD_PENDING, HELD_REFUSED = "corroboration", "uncorroborated"
PENDING_TYPE, REFUSED_TYPE = "corroboration_pending", "uncorroborated_signal"
DISRUPTIVE = frozenset({"isolate_vm", "block_suspicious_ip"})
# ISO9 (#1678, R-B05): an action that names an address has one proof of it, its flows — per connection, outside
# the VM (§3.10: the aggregated table proves no origin). A table the VM cannot write dispenses with the proof of
# what the VM did, never with that of an address: its verdict `not_required`, or `corroborated` by no flow source,
# does not stand for a block — a card, approvable in one click (`unknown`).
ADDRESS_ACTIONS = frozenset({"block_suspicious_ip"})
FLOW_SOURCES = frozenset({"flow_blobs"})
# One read per VM and per source, at most this many per rule and per pass (apart from the correlation's).
READS_PER_PASS = 8
# Q2: one snapshot run alone without a proof, per VM and per hour — 24 a day and a VM.
SNAPSHOT_EVERY_S = 3600
_SNAPSHOTS_LOCK = threading.Lock()
EVIDENCE_KEYS_MAX = 8
WHY_MAX = proof_source.WHY_MAX
# The columns a line names its address by — the reading of `agent._extract_suspicious_ip`, without
# `context.suspicious_ip`: the step proves the address of the line, never the one the context names.
from glorfindel.action_target import IP_COLUMNS  # noqa: E402  (the same columns as the block reads)
# A line of synthesis names others (`detection_rules._data_summary`, `auditd.fold`): never corroborated.
SUMMARY_COLUMNS = ("OmittedRows", "OmittedCount", "AuditCommands", "AuditCount")
COUNTS = ("required", "corroborated", "uncorroborated", "pending", "unknown", "reads")


# ── The verdict, and how it travels ──────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _canon_ip(value) -> str:
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        return ""


def line_ip(row) -> str:
    """The address the line names (canonical), or "" — never the context's."""
    if not isinstance(row, dict):
        return ""
    for key in IP_COLUMNS:
        if row.get(key):
            return _canon_ip(row[key])
    return ""


def _row_of(signal: dict) -> dict:
    raw = signal.get("raw_signal") or {}
    for row in (raw.get("detected_data"), raw.get("first_result_row")):
        if isinstance(row, dict) and row:
            return row
    return {}


def bounded_evidence(evidence, facts=proof_source.B3A_FACTS) -> dict:
    """Numbers and instants only, at most EVIDENCE_KEYS_MAX keys (rule 4 of the interface); `facts`, the B3a
    facts the finding proves, those of the closed list `facts` only (its kind's: `proof_source.FACTS`)."""
    out: dict = {}
    if not isinstance(evidence, dict):
        return out
    for k, v in evidence.items():
        if len(out) >= EVIDENCE_KEYS_MAX or not isinstance(k, str) or len(k) > 40:
            continue
        if k == "facts":
            named = sorted({f for f in v if isinstance(f, str) and f in facts}) if isinstance(v, (list, tuple)) else []
            if named:
                out[k] = named
            continue
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)) and math.isfinite(v):
            out[k] = v
        elif isinstance(v, str) and len(v) <= 40:
            try:
                datetime.fromisoformat(v)
            except ValueError:
                continue
            out[k] = v
    return out


def _said(text) -> str:
    """One line, bounded: what a source says never brings a line break nor a control character."""
    return " ".join(str(text or "").split())[:WHY_MAX]


def verdict(status: str, *, required: bool, resource_id: str, ip: str = "", source: str = "none",
            window=None, evidence=None, why: str = "", until: str = "") -> dict:
    """A verdict, bound to its VM and its address (§3.3)."""
    if status not in STATUSES:
        status = "unknown"
    start, end = window or (None, None)
    return {"required": bool(required), "resource_id": str(resource_id or ""), "ip": _canon_ip(ip) if ip else "",
            "status": status, "source": source,
            "window": [start.isoformat() if start else "", end.isoformat() if end else ""],
            "evidence": bounded_evidence(evidence), "why": _said(why), **({"until": until} if until else {})}


class Carried(dict):
    """A signal carrying its verdict beside it: an attribute, never a key — `json.dumps` writes the keys
    only, and a copy (`{**signal}`) loses it (fail closed: no verdict, `uncorroborated`). UND1: the logins the
    correlation read for its rows too (`login_checks`, glorfindel/card_rows.py), for its card alone."""

    __slots__ = ("corroboration", "login_checks")


def carry(signal: dict, v: dict | None) -> dict:
    """The signal, its verdict beside it (the RulePoller's, `resolve_attack_started`'s)."""
    out = Carried(strip(signal))
    out.corroboration = json.loads(json.dumps(v, default=str)) if isinstance(v, dict) else None
    return out


def carried(signal) -> dict | None:
    """The verdict a signal carries beside it — never a key of it (a key coming in is never read)."""
    v = getattr(signal, "corroboration", None) if isinstance(signal, Carried) else None
    return dict(v) if isinstance(v, dict) and v.get("status") in STATUSES else None


def strip(signal) -> dict:
    """The signal as a plain dict, its key `corroboration` taken off (§3.2, point 3): a line of `runs/` (not
    trusted), a signal copied by `resolve_attack_started` ({**signal, …}) never brings a verdict."""
    if not isinstance(signal, dict):
        return signal
    return {k: v for k, v in signal.items() if k != KEY}


# ── The step: the pass's lines, each its verdict ─────────────────────────────────────────────────

def _sources(cfg) -> list:
    """[(declaration, reader | None, error)] of the declared sources (`corroboration.sources`)."""
    if cfg is None:
        from glorfindel.config import load_glorfindel_config
        cfg = load_glorfindel_config()
    out = []
    for decl in getattr(getattr(cfg, "corroboration", None), "sources", ()) or ():
        try:
            out.append((decl, proof_source.load(decl), ""))
        except Exception as exc:
            out.append((decl, None, f"{type(exc).__name__}: {_said(exc)}"))
    return out


def _covering(claim, sources) -> list:
    out = []
    for decl, reader, error in sources:
        if claim.family not in proof_source.FAMILIES.get(decl.kind, ()):
            continue
        try:
            if reader is not None and not reader.covers(claim):
                continue
        except Exception:
            pass                    # unreadable: it is asked, and its fault is the line's `unknown`
        out.append((decl, reader, error))
    return out


_WORST = {"uncorroborated": 3, "unknown": 2, "pending": 1, "corroborated": 0}


def _combine(findings: list[tuple[str, proof_source.Finding]]) -> tuple[str, str, dict, str, str]:
    """Every covering source must corroborate (§2.1: « en plus, là où le canal d'audit existe »): the worst
    status wins — a source that says no, one unread, one still waiting —, its `why` said."""
    status = max((f.status for _, f in findings), key=_WORST.__getitem__)
    names = "+".join(k for k, _ in findings)
    why = "; ".join(f"{k}: {f.why}" for k, f in findings if f.why)
    evidence = next((dict(f.evidence or {}) for _, f in findings if f.status == "corroborated"), {})
    named = sorted({x for _, f in findings if f.status == "corroborated" for x in (f.evidence or {}).get("facts", [])})
    if named:
        evidence["facts"] = named                       # each source's own facts, its kind's only (_checked)
    until = max((f.until for _, f in findings if f.status == "pending" and f.until), default="")
    return status, names, evidence, why, until


def _checked(findings, n: int, kind: str = "") -> list:
    """A reply of a source, checked (rule 4, 5): n findings, each of a known status — else all unknown."""
    if not isinstance(findings, (list, tuple)) or len(findings) != n:
        raise ValueError(f"the source answered {len(findings) if isinstance(findings, (list, tuple)) else '?'} "
                         f"finding(s) for {n} line(s)")
    out = []
    for f in findings:
        if not isinstance(f, proof_source.Finding) or f.status not in proof_source.FINDING_STATUSES:
            f = proof_source.Finding("unknown", why="a finding the core does not read")
        out.append(proof_source.Finding(f.status, why=_said(f.why),
                                        evidence=bounded_evidence(f.evidence, proof_source.FACTS.get(kind, ())),
                                        until=str(f.until or "")[:40]))
    return out


def settle(rule: str, ttp: str, query: str, plan, window_s: float, run_query=None, cfg=None, *,
           data: bool = True, now: datetime | None = None, windows: dict | None = None) -> tuple[dict, dict]:
    """The step (§3.2): `plan` the pass's (key, target, rows, extra rows); returns ({id(row): verdict},
    counts). Never raises: a fault makes its lines `unknown` (the pass goes on, as `faults`). `windows`
    (SEC-A3c): {id(row): (start, end)} — the lines awaiting their proof, read again in the same read per VM,
    each in the window of its own pass, never counted twice (only their reads are)."""
    windows = windows or {}
    try:
        return _settle(rule, ttp, query, plan, window_s, run_query, cfg, data=data, now=now, windows=windows)
    except Exception as exc:          # every line of the pass a card: never an action on a fault
        logger.warning("corroboration of '%s': %s — its lines unknown", rule, exc, exc_info=True)
        out, counts = {}, Counter()
        for _key, tgt, send, extra in plan:
            for row in list(send) + list(extra):
                out[id(row)] = verdict("unknown", required=True, resource_id=tgt[0] if tgt else "",
                                       ip=line_ip(row), why=f"corroboration impossible ({type(exc).__name__}): "
                                                             "failed closed")
                if id(row) not in windows:
                    counts["required"] += 1
                    counts["unknown"] += 1
        return out, dict(counts)


def _settle(rule, ttp, query, plan, window_s, run_query, cfg, *, data, now, windows):
    if not data:
        return {}, {}                 # the control plane, the identities: never autonomous (AL1, C2)
    now = now or _now()
    window = (now - timedelta(seconds=max(0.0, float(window_s))), now)
    lines = [(tgt, row) for _key, tgt, send, extra in plan for row in list(send) + list(extra)]
    if not lines:
        return {}, {}
    needed, shape = corroboration_query.judge(query)
    out: dict = {}
    counts: Counter = Counter()
    if not needed:
        for tgt, row in lines:
            out[id(row)] = verdict("not_required", required=False, resource_id=tgt[0] if tgt else "",
                                   ip=line_ip(row), window=windows.get(id(row), window), why=f"the query {shape}")
        return out, {}
    try:
        sources, unread = _sources(cfg), ""
    except Exception as exc:
        sources, unread = [], f"{type(exc).__name__}: {_said(exc)}"
    asks: dict[tuple[str, int], list] = {}
    for tgt, row in lines:
        counts["required"] += id(row) not in windows
        rid, ip = (tgt[0] if tgt else ""), line_ip(row)
        base = dict(required=True, resource_id=rid, ip=ip, window=windows.get(id(row), window))
        if unread:
            out[id(row)] = verdict("unknown", **base, why=f"the sources of proof unreadable ({unread})")
        elif tgt is None:
            out[id(row)] = verdict("unknown", **base, why="a detection attributed to no VM: nothing to prove")
        elif any(c in row for c in SUMMARY_COLUMNS):
            out[id(row)] = verdict("unknown", **base, why="a line of synthesis: it names several lines, "
                                                          "never corroborated")
        else:
            claim = proof_source.Claim(resource_id=rid, ip=ip, rule=rule, ttp=ttp, window=base["window"],
                                       row=MappingProxyType(dict(row)))
            covering = _covering(claim, sources)
            if not covering:
                # No source declared for its family (Jonathan, 30/11): not read, `unknown` — a card a human approves
                # in one click; never in one click is left to a live source that said no (Q8), and to a verdict
                # about another target.
                out[id(row)] = verdict(
                    "unknown", **base,
                    why=f"no source corroborates this rule ({rule}: {shape}) — a line the VM writes never "
                        "makes Glorfindel act alone")
                continue
            for i, src in enumerate(sources):
                if src in covering:
                    asks.setdefault((rid.lower(), i), []).append((row, claim))
    _ask(asks, sources, out, counts, run_query, now)
    for k, v in out.items():
        counts[v["status"]] += k not in windows
    return out, dict(counts)


def _ask(asks: dict, sources: list, out: dict, counts: Counter, run_query, now: datetime) -> None:
    """One read per (VM, source), under READS_PER_PASS; each line's findings combined."""
    findings: dict[int, list] = {}
    claims: dict[int, proof_source.Claim] = {}
    for (rid, i), items in asks.items():
        decl, reader, error = sources[i]
        for row, claim in items:
            claims[id(row)] = claim
        if reader is None:
            why = (f"its reader failed ({error})" if error else
                   "a source declared, but its reader is not in this version")
            got = [proof_source.Finding("unknown", why=why)] * len(items)
        elif counts["reads"] >= READS_PER_PASS:
            got = [proof_source.Finding("unknown", why=f"the ceiling of {READS_PER_PASS} reads a pass reached")] \
                * len(items)
        else:
            counts["reads"] += 1
            try:
                got = _checked(reader.judge(items[0][1].resource_id, [c for _, c in items],
                                            proof_source.Context(now=now, run_query=run_query)), len(items),
                               decl.kind)
            except Exception as exc:
                got = [proof_source.Finding("unknown", why=f"its read failed ({type(exc).__name__}: "
                                                           f"{_said(exc)[:120]})")] * len(items)
        for (row, _claim), f in zip(items, got):
            findings.setdefault(id(row), []).append((decl.kind, f))
    for key, found in findings.items():
        claim = claims[key]
        status, names, evidence, why, until = _combine(found)
        out[key] = verdict(status, required=True, resource_id=claim.resource_id, ip=claim.ip, source=names,
                           window=claim.window, evidence=evidence, why=why, until=until)


def judge_signal(query: str, signal: dict, run_query=None, *, data: bool = True, window_s: float = 0.0,
                 cfg=None) -> dict | None:
    """The same judgment on the path of `respond` (§3.2, point 2): the line `poll_alert` found, for the VM the
    attack_started line named — unless the row does not name it (`unattributed`). Never waits for a proof."""
    if not data:
        return None
    rid = str(signal.get("resource_id") or "")
    loose = (signal.get("context") or {}).get("attribution") == "unattributed"
    tgt = None if loose or not rid else (rid, rid.rstrip("/").split("/")[-1])
    row = _row_of(signal)
    detected = (signal.get("raw_signal") or {}).get("detection_time_s") or 0
    try:
        span = min(86400.0, 600.0 + max(0.0, float(detected)))
    except (TypeError, ValueError):
        span = 600.0
    verdicts, _ = settle(str((signal.get("context") or {}).get("rule_name") or "attack_started"),
                         str(signal.get("ttp") or ""), query, [("", tgt, [row], [])], window_s or span,
                         run_query, cfg)
    return verdicts.get(id(row))


def facts_proven(facts, v) -> list[str]:
    """B3a's facts this verdict proves (§3.8): those a finding named (`evidence["facts"]`), of a kind that may
    name them (`proof_source.FACTS`: the audit — `USER_LOGIN res=success` for the login, `USER_CMD` or the
    `execve` at uid = euid = 0 for root). The flows name none: an address spoke to port 22, never more."""
    if not isinstance(v, dict) or v.get("status") != "corroborated":
        return []
    named = (v.get("evidence") or {}).get("facts") or []
    return [f for f in facts if f in named and f in proof_source.B3A_FACTS]


# ── The guard of `decide` ────────────────────────────────────────────────────────────────────────

def _same_vm(a: str, b: str) -> bool:
    return bool(a) and str(a).rstrip("/").lower() == str(b or "").rstrip("/").lower()


def standing(action: str, signal: dict, v) -> tuple[str, str]:
    """(status, why) of the verdict for THIS action's target (§3.2, point 4): absent, malformed, or bound
    to another VM or another address, it does not stand for it; for an action that names an address, one that
    its flows do not prove is `unknown` (ISO9, R-B05)."""
    if not isinstance(v, dict) or v.get("status") not in STATUSES:
        return "uncorroborated", "no verdict of corroboration for this detection: failed closed"
    status, why = v["status"], v.get("why") or ""
    rid = str(signal.get("resource_id") or "")
    if not _same_vm(v.get("resource_id"), rid):
        return "uncorroborated", (f"the verdict is about another VM ({str(v.get('resource_id') or '?')[-60:]}) "
                                  "than the one the action would aim at")
    if status == "corroborated" and action in ADDRESS_ACTIONS:
        from glorfindel.action_target import suspicious_ip     # the address the block would take
        aim = _canon_ip(suspicious_ip(signal))
        if not aim or aim != v.get("ip"):
            return "uncorroborated", (f"the proof is about {v.get('ip') or 'no address'}, the block "
                                      f"would take {aim or 'an unreadable address'}")
    unproven = address_unproven(action, v)
    if unproven:
        return "unknown", unproven                             # R-B05: an address, its flows alone
    return status, why


def address_unproven(action: str, v) -> str:
    """ISO9 (R-B05): why a verdict that passes does not prove the address `action` names ("" when it does, or when
    the action names none): `not_required` — a table the VM cannot write, yet no flow read —, or `corroborated` by
    no flow source."""
    if action not in ADDRESS_ACTIONS or not isinstance(v, dict) or v.get("status") not in PASSES:
        return ""
    if FLOW_SOURCES & set(str(v.get("source") or "").split("+")):
        return ""
    ip = v.get("ip") or "the address"
    if v.get("status") == "not_required":
        return (f"{v.get('why') or 'the query reads only tables the VM cannot write'} — that proves what the VM did, "
                f"never an address: {ip} is proven by its flows alone (flow_blobs), none read for it")
    return (f"corroborated by {str(v.get('source') or 'no source')[:40]}, not by its flows: {ip} is proven by its "
            "flows alone (flow_blobs)")


def passes(action: str, v, ip: str = "") -> bool:
    """A verdict kept on a card lets `action` run without a human (the breaker's replay, constat 5): `corroborated`
    or `not_required` — for an address, its flows (R-B05), about that address (`ip`, when the card names one)."""
    if not isinstance(v, dict) or v.get("status") not in PASSES or address_unproven(action, v):
        return False
    return action not in ADDRESS_ACTIONS or not ip or _canon_ip(ip) == v.get("ip")


def _phrase(action: str, status: str, why: str, address: bool = False) -> str:
    head = {"uncorroborated": "Not corroborated", "pending": "Awaiting corroboration",
            "unknown": "Corroboration impossible"}.get(status, "Not corroborated")
    tail = (f" An address is proven by its flows alone: '{action}' held for a human." if address else
            " A Syslog line can be written by any user of the VM: "
            f"'{action}' held for a human.")
    if status == "unknown":
        tail += " Failed closed."
    return f"{head}: {why or 'no proof'}.{tail}"


def guard(d: dict, signal: dict, v) -> None:
    """`_apply_corroboration_guard` (§3.2, point 4): after the signal guardrail, before the attribution, the
    mode and the draws. A disruptive action whose verdict is neither `corroborated` nor `not_required` for
    its target (for an address, its flows: R-B05 — judged after the rule's ceiling, `address_guard`) is held — `held_by` « corroboration » (pending, unknown: one click) or « uncorroborated »
    (a live source said no: never in one click). Held already by an earlier gate: its reason gains the
    corroboration's phrase, and that gate keeps its card — unless the source said no: the card is then
    `uncorroborated_signal`, never in one click (Jonathan, 01/12; the attribution, after, prevails). A snapshot: its ceiling (Q2, `cap_snapshot`) — the model's own
    choice; one the rule's ceiling brings back (RDW1) comes from an isolation this guard judged already."""
    if d["action"] == "snapshot":
        cap_snapshot(d, signal, v)
        return
    if d["action"] not in DISRUPTIVE:
        return
    status, why = standing(d["action"], signal, v)
    if status in PASSES or _address_only(d["action"], why, v):
        return                      # R-B05: the address, judged after the rule's ceiling (`address_guard`)
    _hold(d, status, why)


def _address_only(action: str, why: str, v) -> bool:
    """The verdict stands for the VM, not for the address the action names (R-B05, `address_unproven`)."""
    return bool(why) and why == address_unproven(action, v)


def address_guard(d: dict, signal: dict, v) -> None:
    """ISO9 (#1678, R-B05; CI c3): an action that names an address, whose verdict stands for its VM but not for its
    address (`address_unproven`: no flows), is held — `held_by` « corroboration », a card approvable in one click,
    its reason said. After the rule's ceiling (`guards.TABLE`): it judges the action that would run, never the one
    the ceiling brought back — a block the rule does not allow, lowered to the snapshot, keeps its snapshot run
    alone (a snapshot names no address), as before ISO9. Held already by an earlier gate: its reason gains the
    phrase, that gate keeps its card (`guard`'s rule)."""
    if d["action"] not in ADDRESS_ACTIONS:
        return
    status, why = standing(d["action"], signal, v)
    if status != "unknown" or not _address_only(d["action"], why, v):
        return                      # it passes, or `guard` held it already on what its VM's proof lacks
    _hold(d, status, why, address=True)


def _hold(d: dict, status: str, why: str, address: bool = False) -> None:
    phrase = _phrase(d["action"], status, why, address=address)
    if d["escalate"]:
        d["escalation_reason"] = f"{d.get('escalation_reason') or ''} — {phrase}".lstrip(" —")
        if status == "uncorroborated":
            # Constat 7 (Jonathan, 01/12): a live source said no — never in one click, whatever gate held the
            # decision before (its reason kept in the text). The attribution, after, still prevails (ATT1).
            d["held_by"] = HELD_REFUSED
        return
    d["escalate"] = True
    d["held_by"] = HELD_REFUSED if status == "uncorroborated" else HELD_PENDING
    d["escalation_reason"] = phrase


def held(state: dict, card_id: str, card_type: str) -> None:
    """SEC-A3c (#1399, §3.6): a card `corroboration_pending` just written on a proof that may still come — its
    wait opened (glorfindel/corroboration_wait.py). Never raises: a wait not opened is said on its card."""
    from glorfindel import corroboration_wait
    try:
        corroboration_wait.held(state, card_id, card_type)
    except Exception as exc:
        logger.warning("corroboration: the wait for a proof not opened (%s)", exc)
        corroboration_wait._note(card_id, f"Its wait for a proof could not be opened ({type(exc).__name__}): no "
                                          "action will follow the proof.")


# ── The snapshot's ceiling (Q2) ──────────────────────────────────────────────────────────────────

def _snapshots_path():
    from glorfindel import actions          # beside the isolation state: a test's home redirects it
    return actions._ISOLATION_STATE_DIR.parent / "corroboration_snapshots.json"


def _snapshots() -> dict:
    path = _snapshots_path()
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("corroboration_snapshots.json is no table")
    return data


def cap_snapshot(d: dict, signal: dict, v, now: datetime | None = None) -> None:
    """Q2: a snapshot decided without a proof runs alone at most once per VM and per hour; the next ones are
    held, their card says why. The state unreadable: said, let go — the next note writes it anew (a snapshot
    contains nothing: Q2 bounds a cost, never held for ever on a file)."""
    if d["escalate"] or d["action"] != "snapshot":
        return
    status, why = standing("snapshot", signal, v)
    if status in PASSES:
        return
    now = now or _now()
    rid = str(signal.get("resource_id") or "").rstrip("/").lower()
    try:
        at = _snapshots().get(rid)
    except Exception as exc:          # said, and let go: the next note writes the file anew (never held for ever)
        logger.warning("corroboration: the snapshots' ceiling unreadable (%s) — this one let go, the file "
                       "written anew at the next", type(exc).__name__)
        return
    last = _when(at)
    # None on this VM, unreadable, or a date ahead of this clock (ignored, purged at the next note): no ceiling.
    if last is None or not 0 <= (now - last).total_seconds() < SNAPSHOT_EVERY_S:
        return
    said = f"the last at {last.astimezone(timezone.utc):%H:%M} UTC"
    d["escalate"] = True
    d["held_by"] = HELD_REFUSED if status == "uncorroborated" else HELD_PENDING
    d["escalation_reason"] = (f"Ceiling of the snapshots without a proof (Q2): one per VM and per hour, {said}. "
                              f"{_phrase('snapshot', status, why)}")


def _when(at) -> datetime | None:
    try:
        when = datetime.fromisoformat(str(at))
    except (TypeError, ValueError):
        return None
    return when if when.tzinfo is not None else None


def note_snapshot(state: dict, now: datetime | None = None) -> None:
    """A snapshot ran alone on a line without its proof: counted for the ceiling — never in dry-run; the entries
    older than the hour, ahead of this clock or unreadable dropped; an unreadable file written anew. Never raises."""
    try:
        if state.get("action") != "snapshot" or state.get("dry_run"):
            return
        if standing("snapshot", state["signal"], state.get(KEY))[0] in PASSES:
            return
        from glorfindel.response.state import _atomic_write_text
        now = now or _now()
        with _SNAPSHOTS_LOCK:           # the VMs' threads of one watch: never an entry lost to another's write
            try:
                data = _snapshots()
            except Exception as exc:
                logger.warning("corroboration: the snapshots' ceiling unreadable (%s) — written anew",
                               type(exc).__name__)
                data = {}
            data[str(state["signal"].get("resource_id") or "").rstrip("/").lower()] = now.isoformat()
            cutoff = now - timedelta(seconds=SNAPSHOT_EVERY_S)
            kept = {k: at for k, at in data.items() if (w := _when(at)) is not None and cutoff <= w <= now}
            _atomic_write_text(_snapshots_path(), json.dumps(kept, sort_keys=True))
    except Exception as exc:
        logger.warning("corroboration: the snapshot's ceiling not noted (%s)", exc)


# ── Said: the card, the notification, the counts, the report ─────────────────────────────────────

def said_after(v) -> str:
    """After an action run alone: the proof it ran on (§3.7)."""
    if not isinstance(v, dict) or v.get("status") != "corroborated":
        return ""
    ev = v.get("evidence") or {}
    n = ev.get("connections") or ev.get("records")
    span = f", {str(ev.get('first'))[11:16]}–{str(ev.get('last'))[11:16]} UTC" if ev.get("first") and ev.get("last") else ""
    return f" Corroborated by {v.get('source') or '?'}{f' ({n} proof(s){span})' if n else ''}."


def card_field(v) -> dict | None:
    """The structured field of a card (the console, the bot): the verdict, never more."""
    if not isinstance(v, dict) or v.get("status") not in STATUSES:
        return None
    return {k: v[k] for k in ("status", "required", "source", "ip", "why", "window", "evidence", "until") if k in v}


def counts_of(status: dict) -> dict:
    """A rule's counts as its status holds them (`rule_status.json`, `corroboration`) — the console reads them."""
    c = status.get(KEY) if isinstance(status, dict) else None
    c = c if isinstance(c, dict) else {}
    out = {f"corroboration_{k}": (c.get(k) if type(c.get(k)) is int and c.get(k) >= 0 else 0) for k in COUNTS}
    out["corroboration_last"] = str(c.get("last") or "")
    return out


def add_counts(old, new: dict, now_iso: str) -> dict:
    was = counts_of({KEY: old})
    return {**{k: was[f"corroboration_{k}"] + int(new.get(k) or 0) for k in COUNTS}, "last": now_iso}


def summary(since: datetime | None = None) -> dict:
    """`glorfindel report`: the actions run alone on a line that needed a proof, and whether each had it; the
    cards the guard held, by type."""
    from glorfindel import escalations
    out = {"autonomous_required": 0, "autonomous_corroborated": 0, PENDING_TYPE: 0, REFUSED_TYPE: 0}
    for e in escalations.all_escalations():
        when = escalations._zoned(e)
        if since is not None and (when is None or when < since):
            continue
        v = e.get(KEY) if isinstance(e.get(KEY), dict) else {}
        if e.get("escalation_type") == escalations.EXECUTED_TYPE and v.get("required"):
            out["autonomous_required"] += 1
            out["autonomous_corroborated"] += v.get("status") == "corroborated"
        elif e.get("escalation_type") in (PENDING_TYPE, REFUSED_TYPE):
            out[e["escalation_type"]] += 1
    return out


def summary_lines(s: dict) -> list[str]:
    n, ok = s.get("autonomous_required", 0), s.get("autonomous_corroborated", 0)
    head = (f"Corroboration (SEC-A3): {n} autonomous action(s) on lines another source must prove"
            + (", all corroborated" if n == ok else f", {n - ok} NOT corroborated — report it"))
    return [head, f"  held for a proof: {s.get(PENDING_TYPE, 0)} awaiting or unread (one click) · "
                  f"{s.get(REFUSED_TYPE, 0)} uncorroborated (never in one click)"]
