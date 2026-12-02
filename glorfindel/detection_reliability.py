"""DET1 (#1518): reliable detection on the targeted VMs — the measure of the 1.0's criterion 5, defined
here and computed read-only, without the model (`docs/design/detection-fiable.md`, the page).

**The targeted VMs**: every VM the watch's discovery holds (`~/.glorfindel/discovered_assets.json`, its
Heartbeat; a dedicated backend's never — another tenant's), and every VM a rule names by its resource id;
`names` narrows them (`--vm`). A scale-set instance is not measured (counted apart).

**The rules that concern a VM**: each rule loaded as the watch loads it (the shipped base, the client's
layer) that would route a line to it, as `RulePoller._targets` reads it — a rule applied to every VM the
discovery holds on its backend (`assets: [auto]`: its backend named, the VM discovered on it; a VM named by
a rule only is not in the registry, and no `auto` rule routes to it), or one written for its id; a rule of the
identity plane (Entra ID) concerns the tenant, no VM (listed apart). A VM excluded from a rule
(`exceptions[]`) has that cell `set_aside`: the operator's choice, said, never counted as watched.

**A cell (VM × rule)** is read from what the watch already writes, and one read of Log Analytics:

- **working** (`rule_status.json`): `ok`; `degraded` (its query ran, a reading step after it failed — the
  rows read as they came, `RulePoller.poll_once`); `error` (its last query failed); `stalled` (no poll for
  `STALL_FACTOR` of its intervals, `STALL_FLOOR_S` at least: the watch stopped, or its thread); `never`
  (never polled); `unbound` (no workspace: it polls nothing);
- **fed**: for a table the VM sends itself (the data plane, routed by `_ResourceId`: Perf, Syslog), the
  VM's own last line — the watch's freshness (LOGF1) is per table and per workspace, a line from another
  VM keeps it fresh: only a read by `_ResourceId` says this VM is fed (`--live`, one query per table and
  workspace, `live_query`). `fresh` (a line within `fresh_h`, an hour by default: P4's audit), `silent`,
  `unknown` (the read failed), `unverified` (not read: no `--live`). For a table the VM does not send
  (the control plane, a storage log routed by the caller's address), the watch's freshness of the table
  (`log_freshness.json`, its own threshold, `GLORFINDEL_LOG_SILENT_HOURS`);
- **attributed** (`proven_keys`, SEC-A4, L21): `resource` (each line names its VM by the id Azure wrote),
  `address` (by the caller's private address — an address two VMs hold is no VM's: unattributed, said,
  L21), `none` (the rule's lines name no VM: it never routes one to this VM);
- **fired**: its last card on this VM, outside an exercise; **proof**: its last card on this VM inside a
  declared exercise window (B2, `source: exercise`) — the rule fired on an injection, and the watch wrote
  it; its age in days, against `PROOF_DAYS`. Neither makes a cell blind: a calm VM fires nothing.

A cell is `blind` when it cannot route a line to the VM (attribution `none`), does not poll (`error`,
`stalled`, `never`, `unbound`), or reads a table silent for the VM; `unknown` when its feed could not be
read, or was not (`unverified`); `watched` otherwise.

**A VM whose last Heartbeat is older than `OFF_AFTER_S`** is told by its power state (the maintainer's
decision of 02/12, « lire l'alimentation »), read with `--live` through the adapter (`vm_power`, the instance
view, the Reader role's `instanceView/read`): stopped or deallocated, `off` — no line, no attack, said apart,
never reliable; running, `blind` (its agent or its DCR stopped); unreadable, or not read (no `--live`),
`unknown`. An Arc machine (`microsoft.hybridcompute/machines`) is `blind`: the rule poller routes a line by
a VM's id only (SEC-A4), never an Arc machine's. Otherwise a VM is `blind` when it has no resource id (no
rule routes a line to it), no rule that watches it, or a cell blind; `unknown` when a cell is; `reliable`
otherwise. **The measure** is `reliable` when at least one
targeted VM is on and every VM on is reliable — `nothing` when none is on. Exit codes: 0 reliable, 3
unknown only, 1 otherwise.
"""
from __future__ import annotations

import math
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable

SCHEMA = "eregion.detection-reliability/1"
VM_FRESH_H = 1.0            # a VM's own lines: one in the last hour (P4's audit reads the past hour)
OFF_AFTER_S = 900.0         # no Heartbeat for 15 min: the VM is off (Heartbeat every minute, 2–5 min late)
STALL_FACTOR = 3            # a rule not polled for three of its intervals…
STALL_FLOOR_S = 300.0       # …and five minutes at least: stalled
PROOF_DAYS = 30             # the indicator « age of the last proof »
LIVE_WINDOW_H = 24          # the per-VM read's window: older, « none in 24 h »
LIVE_KEY = "ResourceKey"
# A reading step's fault (RulePoller.poll_once, corroboration_wait): the query ran and the rows were read as
# they came — the rule still reads. A failed query writes its own error alone, never one of these.
_STEP_FAULT = re.compile(r"(own_channel|set_aside|auditd|expected_sudo|expected_origins|correlation"
                         r"|corroboration_wait): ")
_VM_SEGMENT = "/providers/microsoft.compute/virtualmachines/"
_ARC_SEGMENT = "/providers/microsoft.hybridcompute/machines/"
OFF_STATES = ("stopped", "deallocated")      # the power states that make a VM without Heartbeat off

WATCHED, BLIND, UNKNOWN, SET_ASIDE = "watched", "blind", "unknown", "set_aside"
RELIABLE, OFF, NOTHING = "reliable", "off", "nothing"
EXIT_OK, EXIT_BLIND, EXIT_UNKNOWN = 0, 1, 3
NOT_POLLING = ("error", "stalled", "never", "unbound")


# ── reading helpers ───────────────────────────────────────────────────────────────────────────

def _epoch(value) -> float | None:
    """An ISO time with its time zone, as an epoch; None when absent, unreadable or without a zone —
    never guessed (VP1c)."""
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.timestamp() if dt.tzinfo is not None else None


def _ago(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 86400} d" if s >= 86400 else f"{s // 3600} h" if s >= 3600 else f"{s // 60} min"


def _said(text) -> str:
    from glorfindel.log_freshness import _scrubbed
    return _scrubbed(str(text or ""))[:160]


def vm_id_of(resource_id: str) -> str:
    """The machine's own id (lowercase) in a resource id — an Azure VM's, or an Arc machine's (`is_arc`);
    '' when it names none."""
    rid = str(resource_id or "").rstrip("/").lower()
    for segment in (_VM_SEGMENT, _ARC_SEGMENT):
        at = rid.find(segment)
        if at >= 0:
            rest = rid[at + len(segment):].split("/", 1)[0]
            return rid[:at + len(segment)] + rest if rest else ""
    return ""


def is_arc(resource_id: str) -> bool:
    return _ARC_SEGMENT in str(resource_id or "").lower()


def plane(rule) -> str:
    from glorfindel.detection_rules import RulePoller
    return RulePoller._plane(rule)


def table_and_by(rule) -> tuple[str, str]:
    """(the table its query reads, `vm` when the VM sends its lines — the data plane routed by
    `_ResourceId` —, else `workspace`)."""
    from glorfindel.detection_rules import proven_keys
    from glorfindel.log_freshness import table_of
    table = table_of(rule) or ""
    by = "vm" if plane(rule) == "data" and "_ResourceId" in proven_keys(rule.query) else "workspace"
    return table, by


def attribution(rule) -> str:
    """`resource`, `address` or `none` — how a line of this rule names its VM (SEC-A4, L21, AL1c)."""
    from glorfindel.detection_rules import proven_keys
    if plane(rule) != "data":
        return "resource"                 # the control plane: by the resource the operation names (AL1c)
    keys = proven_keys(rule.query)
    if "_ResourceId" in keys:
        return "resource"
    if "CallerIpAddress" in keys:
        return "address"
    return "none"


def working(rule, status: dict, now: float) -> tuple[str, str]:
    """(state, why) — whether the rule reads, from the watch's `rule_status.json`."""
    if not rule.enabled or not rule.workspace_id:
        return "unbound", "no workspace resolved: it polls nothing"
    st = status.get(rule.name) if isinstance(status, dict) else None
    st = st if isinstance(st, dict) else {}
    last = _epoch(st.get("last_poll"))
    if last is None:
        return "never", "never polled by the watch"
    limit = max(STALL_FACTOR * float(rule.interval_s or 0), STALL_FLOOR_S)
    if now - last > limit:
        return "stalled", f"last poll {_ago(now - last)} ago (the watch, or its thread, stopped)"
    err = str(st.get("last_error") or "")
    if err and not _STEP_FAULT.match(err):
        return "error", f"its last query failed: {_said(err)}"
    if err:
        return "degraded", f"a reading step failed, the rows read as they came: {_said(err)}"
    return "ok", ""


def fed_by_vm(rule, table: str, vm_rid: str, live: dict | None, now: float, fresh_h: float):
    """(state, last line, why) for a table the VM sends itself."""
    if live is None:
        return "unverified", None, "not read for this VM (--live reads it)"
    read = live.get((rule.workspace_id, table))
    if not isinstance(read, dict):
        return "unknown", None, "not read for this VM"
    if read.get("error"):
        return "unknown", None, f"the read of {table} failed: {_said(read['error'])}"
    last = (read.get("last") or {}).get(vm_id_of(vm_rid))
    at = _epoch(last)
    if at is None:
        return "silent", None, f"no {table} line from this VM in {LIVE_WINDOW_H} h"
    if now - at > fresh_h * 3600:
        return "silent", last, f"its last {table} line {_ago(now - at)} ago"
    return "fresh", last, ""


def fed_by_workspace(table: str, freshness: dict | None, now: float):
    """(state, last log, why) for a table the VM does not send — the watch's freshness (LOGF1)."""
    if not isinstance(freshness, dict) or not isinstance(freshness.get("tables"), dict):
        return "unknown", None, "the watch's freshness (log_freshness.json) absent or unreadable"
    e = freshness["tables"].get(table)
    if not isinstance(e, dict):
        return "unknown", None, f"{table or 'its table'} not followed by the watch's freshness yet"
    last = e.get("last")
    if e.get("error") and not (e.get("deferred") and last):
        return "unknown", None, f"the watch's read of {table} failed: {_said(e['error'])}"
    at = _epoch(last)
    if at is None:
        return "silent", None, f"no {table} log in the watch's window"
    h = freshness.get("silent_after_hours")
    h = float(h) if isinstance(h, (int, float)) and not isinstance(h, bool) and math.isfinite(h) else 24.0
    if now - at > h * 3600:
        return "silent", last, f"the last {table} log {_ago(now - at)} ago (silent after {h:g} h)"
    return "fresh", last, ""


# ── the cards: last fired, last proof ─────────────────────────────────────────────────────────

def card_vms(e: dict) -> set[str]:
    """The VMs a card is about: its resource when a VM, and the VMs its target covers (AL1c)."""
    out = {vm_id_of(e.get("resource_id"))}
    target = e.get("target") if isinstance(e.get("target"), dict) else {}
    out |= {vm_id_of(v) for v in (target.get("vms") or []) if isinstance(v, str)}
    return {v for v in out if v}


def card_times(cards: list[dict]) -> dict[tuple[str, str], dict[str, str]]:
    """(rule, VM id) → {"fired": ISO, "proof": ISO}: the latest card of the rule on the VM, outside an
    exercise, and inside one (B2). A card whose time carries no zone is never placed (VP1c)."""
    from glorfindel.escalations import is_decision, rule_of
    out: dict[tuple[str, str], dict[str, str]] = {}
    for e in cards or []:
        if not isinstance(e, dict) or not is_decision(e):
            continue
        rule = rule_of(e)
        when = next((w for w in (e.get("last_seen"), e.get("first_seen"), e.get("timestamp"))
                     if _epoch(w) is not None), None)
        if not rule or when is None:
            continue
        kind = "proof" if e.get("source") == "exercise" else "fired"
        for vm in card_vms(e):
            slot = out.setdefault((rule, vm), {})
            if kind not in slot or _epoch(when) > _epoch(slot[kind]):
                slot[kind] = when
    return out


# ── the targeted VMs and their rules ──────────────────────────────────────────────────────────

def targeted(assets, rules, names=None) -> tuple[list[dict], int, list[str]]:
    """(the targeted VMs, the scale-set instances left out, the names asked that match none)."""
    from glorfindel.dedicated_backends import is_dedicated
    vms: dict[str, dict] = {}
    instances = 0
    for a in assets or []:
        if is_dedicated(getattr(a, "monitoring_backend", "")):
            continue
        if getattr(a, "kind", "vm") != "vm":
            instances += 1
            continue
        rid = vm_id_of(a.resource_id) or str(a.resource_id or "").lower()
        vms[rid or f"name:{a.name}"] = {"name": a.name, "resource_id": a.resource_id or "",
                                        "backend": a.monitoring_backend, "heartbeat": a.last_seen,
                                        "discovered": True}
    for r in rules or []:
        rid = vm_id_of(r.resource_id) if not r.auto_apply else ""
        if rid and rid not in vms and not is_dedicated(r.monitoring_backend_name):
            vms[rid] = {"name": r.asset_name or rid.rsplit("/", 1)[-1], "resource_id": r.resource_id,
                        "backend": r.monitoring_backend_name, "heartbeat": None, "discovered": False}
    out = sorted(vms.values(), key=lambda v: (v["name"].lower(), v["resource_id"].lower()))
    if names:
        wanted = {n.lower() for n in names}
        missing = sorted(n for n in names if n.lower() not in {v["name"].lower() for v in out})
        return [v for v in out if v["name"].lower() in wanted], instances, missing
    return out, instances, []


def concerns(rule, vm: dict) -> bool:
    """Would this rule route a line to this VM — `RulePoller._targets`, exclusions aside: an `auto` rule only to
    a VM the discovery holds on the backend it names (`registry.for_backend`), a rule written for a VM's id to
    that VM."""
    from glorfindel.dedicated_backends import is_dedicated
    if is_dedicated(rule.monitoring_backend_name) or plane(rule) == "identity":
        return False
    if rule.auto_apply:
        return bool(rule.monitoring_backend_name) and bool(vm.get("discovered")) \
            and rule.monitoring_backend_name == vm["backend"]
    rid = vm_id_of(rule.resource_id)
    return bool(rid) and rid == vm_id_of(vm["resource_id"])


# ── the measure ───────────────────────────────────────────────────────────────────────────────

def cell(rule, vm: dict, ctx: dict) -> dict:
    """One VM × one rule: working, fed, attributed, fired, proven — and its state."""
    now = ctx["now"]
    table, by = table_and_by(rule)
    out = {"rule": rule.name, "ttp": rule.ttp, "table": table, "by": by}
    times = ctx["times"].get((rule.name, vm_id_of(vm["resource_id"])), {})
    out["fired"], out["proof"] = times.get("fired"), times.get("proof")
    proof_at = _epoch(out["proof"])
    out["proof_age_days"] = None if proof_at is None else round((now - proof_at) / 86400, 1)
    cfg = ctx.get("cfg")
    if rule.auto_apply and cfg is not None and cfg.is_excluded(vm["name"], rule.name):
        return {**out, "state": SET_ASIDE, "why": ["excluded from this VM (exceptions[])"]}
    out["working"], why_working = ctx["working"][rule.name]
    out["attribution"] = attribution(rule)
    if by == "vm":
        out["fed"], out["last_log"], why_fed = fed_by_vm(rule, table, vm["resource_id"], ctx["live"], now,
                                                         ctx["fresh_h"])
    else:
        out["fed"], out["last_log"], why_fed = fed_by_workspace(table, ctx["freshness"], now)
    why = []
    if out["attribution"] == "none":
        why.append("its lines name no VM: none is ever routed to this one")
    if out["working"] in NOT_POLLING:
        why.append(why_working)
    if out["fed"] == "silent":
        why.append(why_fed)
    if why:
        return {**out, "state": BLIND, "why": why}
    if out["fed"] in ("unknown", "unverified"):
        return {**out, "state": UNKNOWN, "why": [why_fed]}
    return {**out, "state": WATCHED, "why": [why_working] if why_working else []}


def without_heartbeat(vm: dict, age_s: float, power: dict | None) -> tuple[str, list[str]]:
    """A VM whose last Heartbeat is older than OFF_AFTER_S, told by its power state (the maintainer's decision
    of 02/12): stopped or deallocated, off; running, blind; unreadable or not read, unknown — never reliable."""
    gone = f"no Heartbeat for {_ago(age_s)} in the discovery"
    if power is None:
        return UNKNOWN, [f"{gone}: off, or its agent / its DCR stopped (or the watch's discovery no longer reads "
                         "Heartbeat): run with --live to tell"]
    read = power.get(vm_id_of(vm["resource_id"]))
    state = read.get("state") if isinstance(read, dict) and not read.get("error") else None
    if not state:
        why = _said(read["error"]) if isinstance(read, dict) and read.get("error") else "not read"
        return UNKNOWN, [f"{gone}; its power state unreadable ({why}): off, or its agent / its DCR stopped — "
                         "not told"]
    if state in OFF_STATES:
        return OFF, [f"{gone}; power state {state}: off, said apart"]
    if state == "running":
        return BLIND, [f"{gone}; running, no Heartbeat: its agent or its DCR stopped (or the watch's discovery "
                       "no longer reads Heartbeat)"]
    return UNKNOWN, [f"{gone}; power state {_said(state)}: not told"]


def judge_vm(vm: dict, cells: list[dict], now: float, power: dict | None = None) -> tuple[str, list[str]]:
    if not vm_id_of(vm["resource_id"]):
        return BLIND, ["no resource id: no rule routes a line to it (SEC-A4)"]
    if is_arc(vm["resource_id"]):
        return BLIND, ["an Arc machine: the rule poller routes a line by an Azure VM's id only (SEC-A4), never "
                       "an Arc machine's; its power state is not read"]
    beat = _epoch(vm.get("heartbeat"))
    if beat is not None and now - beat > OFF_AFTER_S:
        return without_heartbeat(vm, now - beat, power)
    watching = [c for c in cells if c["state"] != SET_ASIDE]
    if not watching:
        return BLIND, ["no rule watches it"]
    blind = [f"{c['rule']}: {'; '.join(c['why'])}" for c in watching if c["state"] == BLIND]
    if blind:
        return BLIND, blind
    unknown = [f"{c['rule']}: {'; '.join(c['why'])}" for c in watching if c["state"] == UNKNOWN]
    return (UNKNOWN, unknown) if unknown else (RELIABLE, [])


def overall(vms: list[dict]) -> str:
    on = [v for v in vms if v["verdict"] != OFF]
    if not on:
        return NOTHING
    if any(v["verdict"] == BLIND for v in on):
        return BLIND
    return UNKNOWN if any(v["verdict"] == UNKNOWN for v in on) else RELIABLE


def exit_code(report: dict) -> int:
    if report.get("load_error") or report.get("missing"):
        return EXIT_BLIND
    return {RELIABLE: EXIT_OK, UNKNOWN: EXIT_UNKNOWN}.get(report.get("verdict"), EXIT_BLIND)


def measure(rules, *, cfg=None, assets=(), status=None, freshness=None, cards=(), live=None, power=None,
            now: float, fresh_h: float = VM_FRESH_H, names=None, notes=(), disabled_base=()) -> dict:
    """The measure, from what was read — nothing read here. `live` and `power` None: not read (no --live)."""
    status = status if isinstance(status, dict) else {}
    vms, instances, missing = targeted(assets, rules, names)
    ctx = {"now": now, "cfg": cfg, "live": live, "freshness": freshness, "fresh_h": fresh_h,
           "times": card_times(list(cards or [])),
           "working": {r.name: working(r, status, now) for r in rules}}
    for vm in vms:
        vm["rules"] = [cell(r, vm, ctx) for r in rules if concerns(r, vm)]
        read = (power or {}).get(vm_id_of(vm["resource_id"]))
        vm["power"] = read.get("state") if isinstance(read, dict) else None
        vm["verdict"], vm["why"] = judge_vm(vm, vm["rules"], now, power)
    rule_rows = []
    for r in rules:
        st = status.get(r.name) if isinstance(status.get(r.name), dict) else {}
        table, by = table_and_by(r)
        rule_rows.append({"name": r.name, "ttp": r.ttp, "plane": plane(r), "table": table, "by": by,
                          "working": ctx["working"][r.name][0], "why": ctx["working"][r.name][1],
                          "attribution": attribution(r), "last_poll": st.get("last_poll") or None,
                          "last_match": st.get("last_match") or None,
                          "unattributed_rows": len((st.get("dispatched") or {}).get("unattributed") or {})})
    counts = {k: sum(1 for v in vms if v["verdict"] == k) for k in (RELIABLE, BLIND, UNKNOWN, OFF)}
    return {"schema": SCHEMA, "measured_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
            "live": live is not None, "fresh_hours": fresh_h,
            "silent_after_hours": (freshness or {}).get("silent_after_hours") if isinstance(freshness, dict) else None,
            "verdict": overall(vms), "counts": {"vms": len(vms), **counts}, "vms": vms, "rules": rule_rows,
            "tenant_rules": [r.name for r in rules if plane(r) == "identity"],
            # A rule that routes a line to no targeted VM (an `auto` rule on no backend, another backend's).
            "unrouted_rules": [r.name for r in rules if plane(r) != "identity" and vms
                               and not any(concerns(r, vm) for vm in vms)],
            "instances_left_out": instances, "missing": missing,
            "disabled_by_client": list(disabled_base), "notes": list(notes), "proof_days": PROOF_DAYS}


# ── the per-VM read (--live) ──────────────────────────────────────────────────────────────────

def live_query(table: str, window_h: int = LIVE_WINDOW_H) -> str:
    """Fixed by the code: each VM's last line of `table` (its ingestion), by its resource id."""
    from glorfindel.log_freshness import COLUMN, _IDENT
    if not _IDENT.match(table or ""):
        raise ValueError(f"not a table name: {table!r}")
    return (f"{table}\n| where TimeGenerated > ago({int(window_h)}h)\n"
            f"| summarize {COLUMN} = max(ingestion_time()) by {LIVE_KEY} = tolower(_ResourceId)")


def live_pairs(rules, vms: list[dict]) -> list[tuple[str, str]]:
    """(workspace, table) for each table a VM sends itself, read by a rule that concerns a targeted VM."""
    out: list[tuple[str, str]] = []
    for r in rules:
        table, by = table_and_by(r)
        if by == "vm" and table and r.workspace_id and any(concerns(r, vm) for vm in vms):
            if (r.workspace_id, table) not in out:
                out.append((r.workspace_id, table))
    return out


def read_live(pairs, client_for: Callable, now: float, timeout_s: float = 30.0) -> dict:
    """(workspace, table) → {"error": text | None, "last": {VM id: ISO}} — each query once, in a thread of
    its own, waited for `timeout_s`. A read that fails, or does not answer, is an error: never « no line »."""
    from glorfindel.log_freshness import COLUMN, _iso, short_error
    end = datetime.fromtimestamp(now, timezone.utc)
    out: dict = {}
    for ws, table in pairs:
        box: dict = {}

        def work(ws=ws, table=table, box=box) -> None:
            try:
                box["rows"] = client_for(ws).run_query(
                    live_query(table), timespan=(end - timedelta(hours=LIVE_WINDOW_H), end + timedelta(minutes=1)))
            except BaseException as exc:     # noqa: BLE001 — every failure is the read's result
                box["exc"] = exc

        t = threading.Thread(target=work, daemon=True, name=f"det1-{table}")
        t.start()
        t.join(timeout_s)
        if t.is_alive():
            out[(ws, table)] = {"error": f"no response within {timeout_s:g} s", "last": {}}
            continue
        if "exc" in box:
            out[(ws, table)] = {"error": short_error(box["exc"]), "last": {}}
            continue
        last: dict[str, str] = {}
        for row in box.get("rows") or []:
            if not isinstance(row, dict):
                continue
            rid, at = vm_id_of(row.get(LIVE_KEY)), _iso(row.get(COLUMN))
            if rid and at and (rid not in last or at > last[rid]):
                last[rid] = at
        out[(ws, table)] = {"error": None, "last": last}
    return out


def read_power(vms: list[dict], reader: Callable, timeout_s: float = 30.0) -> dict:
    """VM id → {"state": its power state (`running`, `stopped`, `deallocated`…) | None, "error": text | None},
    read once per targeted Azure VM through the adapter (`vm_power`, the instance view), each in a thread of its
    own waited for `timeout_s`. An Arc machine is not read (no instance view). A read that fails, or does not
    answer, is an error: never « off »."""
    from glorfindel.log_freshness import short_error
    out: dict = {}
    for vm in vms:
        rid = vm_id_of(vm["resource_id"])
        if not rid or is_arc(rid) or rid in out:
            continue
        box: dict = {}

        def work(resource_id=vm["resource_id"], box=box) -> None:
            try:
                box["state"] = reader(resource_id)
            except BaseException as exc:     # noqa: BLE001 — every failure is the read's result
                box["exc"] = exc

        t = threading.Thread(target=work, daemon=True, name="det1-power")
        t.start()
        t.join(timeout_s)
        if t.is_alive():
            out[rid] = {"state": None, "error": f"no response within {timeout_s:g} s"}
        elif "exc" in box:
            out[rid] = {"state": None, "error": short_error(box["exc"])}
        else:
            state = str(box.get("state") or "").strip().lower()
            out[rid] = {"state": state or None, "error": None if state else "no power state in the instance view"}
    return out
