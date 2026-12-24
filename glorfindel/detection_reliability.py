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
  (the control plane, a storage log routed by the caller's address), the watch's freshness of the rule's
  workspace and table — its raw read of the pair, never the view merged by table (DET1b) —
  (`log_freshness.json`, its own threshold, `GLORFINDEL_LOG_SILENT_HOURS`);
- **attributed** (`proven_keys`, SEC-A4, L21): `resource` (each line names its VM by the id Azure wrote),
  `address` (by the caller's private address — an address two VMs hold is no VM's: unattributed, said,
  L21), `none` (the rule's lines name no VM: it never routes one to this VM); and **routed** (DET1b): asked
  of the rule poller's own reading (`RowAttribution`) over the target it holds and, by address, its
  private-address map (`--live`) — `yes`, `no`, `unknown` (the map not read, or unreadable);
- **working** also says `unmatched` (DET1b): the state written is another query's, or another workspace's
  (`ran`, the watch's fingerprint of what ran) — a rule replaced under its name, unknown until its own pass;
- **fired**: its last card on this VM, outside an exercise; **proof**: its last card on this VM inside a
  declared exercise window (B2, `source: exercise`) — the rule fired on an injection, and the watch wrote
  it; its age in days, against `PROOF_DAYS`. Neither makes a cell blind: a calm VM fires nothing.

A cell is `blind` when it cannot route a line to the VM (attribution `none`, routed `no`), does not poll
(`error`, `stalled`, `never`, `unbound`), or reads a table silent for the VM; `unknown` when its feed could
not be read, or was not (`unverified`), its routing is not told, or its state is `unmatched`; `watched`
otherwise.

**A VM no rule watches** (each rule excluded, its lines naming no VM, or routed none of its lines: `covers`)
is `blind` first, its power said beside (DET1b, DET1c: choice 5 before choice 3; the maintainer's decision of
03/12, « aveugle dans les deux cas »). A VM read stopped whose covering rules' routing is not told (the
private-address map not read) is `unknown`, never off (DET1c).

**A VM whose last Heartbeat is older than `OFF_AFTER_S`** is told by its power state (the maintainer's
decision of 02/12, « lire l'alimentation »), read with `--live` through the adapter (`vm_power`, the instance
view, the Reader role's `instanceView/read`): stopped or deallocated, `off` — no line, no attack, said apart,
never reliable; running, `blind` (its agent or its DCR stopped); unreadable, or not read (no `--live`),
`unknown`. An Arc machine (`microsoft.hybridcompute/machines`) is `blind`: the rule poller routes a line by
a VM's id only (SEC-A4), never an Arc machine's. Otherwise a VM is `blind` when it has no resource id (no
rule routes a line to it), or a cell blind; `unknown` when a cell is; `reliable` otherwise. **The measure**
is `reliable` when at least one targeted VM is on, every VM on is reliable and the scope is the one asked —
the discovery read whole, each VM of `names` found (DET1b), else `unknown` at best —; `nothing` when none is
on. Exit codes, from the verdict alone: 0 reliable, 3 unknown only, 1 otherwise.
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
# they came — the rule still reads. A failed query writes its own error alone, never one of these. `signal_timing`
# (ING2): the hours kept beside the signals could not be written, once the signals had left.
_STEP_FAULT = re.compile(r"(own_channel|set_aside|auditd|expected_sudo|expected_origins|correlation"
                         r"|corroboration_wait|signal_timing): ")
_VM_SEGMENT = "/providers/microsoft.compute/virtualmachines/"
_ARC_SEGMENT = "/providers/microsoft.hybridcompute/machines/"
OFF_STATES = ("stopped", "deallocated")      # the power states that make a VM without Heartbeat off
OFF_SAID = ": off, said apart"

WATCHED, BLIND, UNKNOWN, SET_ASIDE = "watched", "blind", "unknown", "set_aside"
UNMATCHED = "unmatched"     # DET1b: the rule's state is another query's, or another workspace's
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


def own_id(resource_id: str) -> str:
    """The machine's own id in a resource id, its case kept — an Azure VM's, or an Arc machine's (`is_arc`):
    a sub-resource brought back to its machine, a trailing « / » dropped; '' when it names none. The id the
    instance view is read by (DET1b: `_parse_vm_resource_id` takes the last segment, empty after a « / »)."""
    rid = str(resource_id or "").rstrip("/")
    low = rid.lower()
    for segment in (_VM_SEGMENT, _ARC_SEGMENT):
        at = low.find(segment)
        if at >= 0:
            rest = rid[at + len(segment):].split("/", 1)[0]
            return rid[:at + len(segment)] + rest if rest else ""
    return ""


def vm_id_of(resource_id: str) -> str:
    """`own_id`, lowercase: the key a VM is measured by."""
    return own_id(resource_id).lower()


def is_arc(resource_id: str) -> bool:
    return _ARC_SEGMENT in str(resource_id or "").lower()


def plane(rule) -> str:
    from glorfindel.detection_rules import RulePoller
    return RulePoller._plane(rule)


def source_table(rule) -> str | None:
    """The table its lines come from: the source of its query's sole tabular result (`rule_routing.source_tables`).
    A `let` named as the source is read through. Several results leave the query's source unknown, as does a
    union of distinct tables or a source the text does not tell. If the query names no table that
    `log_freshness.first_table` can read, `log_freshness.table_of` can use what its detector reads
    (AzureActivity, Entra's `table("…")`). An unknown table leaves freshness and a storage line's way unknown."""
    from eregion_core.rule_routing import source_tables
    from glorfindel.log_freshness import first_table, table_of
    tables = source_tables(rule.query or "")
    if tables is None and first_table(rule.query) is None:
        return table_of(rule)
    return next(iter(tables)) if tables and len(tables) == 1 else None


def table_and_by(rule) -> tuple[str, str]:
    """(the table its lines come from — '' when not told (`source_table`) —, `vm` when the VM sends its lines —
    the data plane routed by `_ResourceId` —, else `workspace`)."""
    from glorfindel.detection_rules import proven_keys
    table = source_table(rule) or ""
    by = "vm" if plane(rule) == "data" and "_ResourceId" in proven_keys(rule.query) else "workspace"
    return table, by


def route_keys(rule) -> frozenset | None:
    """The routing columns a line of this rule carries, as the rule poller reads them (SEC-A4, AL1c, DET1d): the
    data plane's, proven at load (`proven_keys`, the only ones a row of it is read by); the control plane's, read
    from its query's text (`rule_routing.carried_columns`) — None when that text does not tell them, a name in
    brackets on either plane (`names_in_brackets`: the load's reading does not follow one, SEC-A4)."""
    from eregion_core.rule_routing import names_in_brackets
    from glorfindel.detection_rules import proven_keys
    if plane(rule) == "data":
        return None if names_in_brackets(rule.query or "") else proven_keys(rule.query)
    from eregion_core.rule_routing import carried_columns
    return carried_columns(rule.query or "")


def attribution(rule) -> str:
    """`resource`, `address`, `none` or `unknown` — how a line of this rule names its VM (SEC-A4, L21, AL1c): by
    the resource it names, else by the address that made the call; `none`, by neither; `unknown`, its query's
    text does not tell (DET1d: the control plane's too, never `resource` by default)."""
    keys = route_keys(rule)
    if keys is None:
        return "unknown"
    if "_ResourceId" in keys or "ResourceId" in keys:
        return "resource"
    if "CallerIpAddress" in keys:
        return "address"
    return "none"


def target_of(rule, vm: dict) -> str:
    """The id the rule poller holds this VM by for this rule (`RulePoller._targets`), as written: the rule's
    own for a rule written for one VM, the discovery's for an `auto` rule (`vm`: one of its discovery entries)."""
    return str((vm["resource_id"] if rule.auto_apply else rule.resource_id) or "")


def entries(vm: dict) -> list[dict]:
    """The VM's discovery entries, as the registry keeps them apart (DET1b: `id/` and `id`, two backends)."""
    return [vm] + list(vm.get("aliases") or [])


def routed(rule, vm: dict, owners: dict | None, held: list[dict] | None = None) -> tuple[str, str]:
    """(`yes` | `no` | `unknown` | '', why): does the rule poller route a line of this rule to this VM — asked of
    its own reading (`RowAttribution`), over the targets it holds (`target_of` each entry of `held`, the VM's
    entries the rule targets; the VM by default), by the keys its lines carry (`route_keys`; the control plane
    read as it is) and the private-address map it reads (`owners`: {"owners": map | None, "error": text | None};
    None, not read). Both of its ways (DET1d), as `attribute` takes them: the line by id — this VM's id as Azure
    writes it (DET1b: a target written with a trailing « / » routes none) —, then the line by address — an
    address of the map that routes to this VM; a storage table's line, by its address only (its `_ResourceId`
    names the storage account, never a VM) — each address as the query leaves it: the port taken off
    (`strips_port`) cuts an IPv6 at its first ":" (DET1d, eighth round). None (each held by two VMs, an appliance's,
    or none at all, or each cut): `no`;
    the map not read or unreadable: `unknown`; the keys not told, the source several tables or not told
    (`source_table`), or the address the query writes (`address_rewritten`, the way by address alone): `unknown`.
    '' for a rule whose lines name no VM,
    said by its attribution."""
    from glorfindel.detection_rules import RowAttribution
    keys = route_keys(rule)
    if keys is None:
        return "unknown", "its query's text does not tell which columns its lines carry: whether one names a VM, " \
            "not told"
    if not keys:
        return "", ""
    if source_table(rule) is None:
        return "unknown", "its query's lines come from several tables (a union) or from a source its text does " \
            "not tell: which column names a VM, not told"
    owners_map = owners.get("owners") if isinstance(owners, dict) else None
    att = RowAttribution([(target_of(rule, e), e.get("name") or vm["name"]) for e in held or [vm]],
                         owners=lambda: owners_map or {}, keys=keys if plane(rule) == "data" else None)
    not_by_id = ""
    if by_storage(rule):
        not_by_id = "a line of a storage table names the storage account, never a VM: routed by its address only"
    elif "_ResourceId" in keys or "ResourceId" in keys:
        if att.attribute({"_ResourceId": own_id(vm["resource_id"])})[1] is not None:
            return "yes", ""
        not_by_id = ("the rule poller routes none of this VM's lines to it: the id it holds the VM by is not the "
                     "one its lines carry (a trailing slash?)")
    if "CallerIpAddress" not in keys:
        return "no", not_by_id
    from eregion_core.rule_routing import address_rewritten, strips_port
    # The text as its layer wrote it, before CAN2's GUIDs (DET1d, sixth round): the bench's copy recognized as shipped.
    written = getattr(rule, "query_as_written", "") or rule.query or ""
    if address_rewritten(written):
        return "unknown", "; ".join(w for w in (not_by_id, (
            "its query writes the caller's address (not the port taken off it): what its lines by address name, "
            "not told")) if w)
    if not isinstance(owners, dict) or owners.get("error") or not isinstance(owners_map, dict):
        said = f"unreadable ({_said(owners.get('error') or 'not a map')})" if isinstance(owners, dict) else \
            "not read (--live reads it)"
        return "unknown", f"the private-address map {said}: its lines by address not told"
    # DET1d, eighth round: the port taken off cuts an address at its first ":" — an IPv6 to its first group, which
    # routes to no VM: the address routed as the query leaves it.
    cut = strips_port(written)
    ips = [ip for ip in owners_map if isinstance(ip, str)]
    if any(att.attribute({"CallerIpAddress": ip.split(":")[0] if cut else ip})[1] is not None for ip in ips):
        return "yes", ""
    # DET1d, ninth round: the cut said as the query leaves it, never a family guessed from the ':' it cuts at.
    raw = [ip for ip in ips if cut and att.attribute({"CallerIpAddress": ip})[1] is not None]
    if raw:
        parts = ", ".join(sorted({repr(_said(ip.split(":")[0])) for ip in raw}))
        return "no", "; ".join(w for w in (not_by_id, (
            "its query takes the port off the caller's address, cutting it at its first ':': this VM's address "
            f"comes out as {parts}, which the rule poller does not route to it: none of its lines by address "
            "reaches it")) if w)
    return "no", "; ".join(w for w in (not_by_id, (
        "no private address in the rule poller's map routes to this VM (each held by two VMs, an appliance's, or "
        "none): none of its lines by address reaches it")) if w)


def by_storage(rule) -> bool:
    """A rule whose lines come from a storage table (`source_table` in `STORAGE_TABLES`), whatever the plane the
    watch reads it on (DET1d: a `let` of AzureActivity it only uses makes it the control plane's): its lines'
    `_ResourceId` is the storage account's, so the rule poller routes one by the address that made the call, never
    by an id."""
    from eregion_core.rule_routing import STORAGE_TABLES
    return source_table(rule) in STORAGE_TABLES


def working(rule, status: dict, now: float, cfg=None) -> tuple[str, str]:
    """(state, why) — whether the rule reads, from the watch's `rule_status.json`; `cfg`, the exceptions the
    watch holds (its `ran` covers them, for an `auto` rule)."""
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
    from glorfindel.detection_rules import ran_fingerprint
    if st.get("ran") != ran_fingerprint(rule, cfg):
        # DET1b: the state is the rule's that ran — its query, its workspace, its targeting —, never a
        # namesake's, nor a dry run's (`dry_run:`).
        return UNMATCHED, ("its last pass ran another query, workspace or targeting than this rule (replaced or "
                           "retargeted under its name, exceptions changed), a dry run, or a watch before DET1b: "
                           "its state not told")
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
    last = (read.get("last") if isinstance(read.get("last"), dict) else {}).get(vm_id_of(vm_rid))
    at = _epoch(last)
    if at is None:
        return "silent", None, f"no {table} line from this VM in {LIVE_WINDOW_H} h"
    if now - at > fresh_h * 3600:
        return "silent", last, f"its last {table} line {_ago(now - at)} ago"
    return "fresh", last, ""


def fed_by_workspace(workspace: str, table: str, freshness: dict | None, now: float):
    """(state, last log, why) for a table the VM does not send — the watch's freshness (LOGF1), read for the
    rule's own workspace (DET1b): its raw read of (workspace, table), never the view merged over workspaces,
    where another workspace's read stands for one never read. Missing, or never read (the budget left it out
    before its first read): unknown. A read the budget left out since keeps its last value, read as it is."""
    if not isinstance(freshness, dict) or not isinstance(freshness.get("reads"), dict):
        return "unknown", None, "the watch's freshness (log_freshness.json) absent or unreadable"
    e = freshness["reads"].get(f"{workspace}|{table}")
    if not isinstance(e, dict) or e.get("workspace") != workspace or e.get("table") != table:
        return "unknown", None, f"{table or 'its table'} not read yet by the watch's freshness in its workspace"
    last = e.get("last")
    if e.get("error"):
        return "unknown", None, f"the watch's read of {table} failed: {_said(e['error'])}"
    at = _epoch(last)
    if last is not None and at is None:
        return "unknown", None, f"the watch's last {table} log unreadable"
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
        entry = {"name": a.name, "resource_id": a.resource_id or "", "backend": a.monitoring_backend,
                 "heartbeat": a.last_seen, "discovered": True}
        key = rid or f"name:{a.name}"
        if key in vms:
            # DET1b: two entries the registry keeps apart (`id/` on one backend, `id` on another) are one VM
            # here — the rule poller targets each as written; measured as one, the scope is not told.
            vms[key].setdefault("aliases", []).append({"name": entry["name"], "resource_id": entry["resource_id"],
                                                       "backend": entry["backend"]})
            continue
        vms[key] = entry
    for r in rules or []:
        rid = vm_id_of(r.resource_id) if not r.auto_apply else ""
        if rid and rid not in vms and not is_dedicated(r.monitoring_backend_name):
            vms[rid] = {"name": r.asset_name or rid.rsplit("/", 1)[-1], "resource_id": r.resource_id,
                        "backend": r.monitoring_backend_name, "heartbeat": None, "discovered": False}
    out = sorted(vms.values(), key=lambda v: (v["name"].lower(), v["resource_id"].lower()))
    if names:
        # A VM by each of its names (DET1d): two discovery entries of one VM, asked by either, the VM and all its
        # entries.
        wanted = {n.lower() for n in names}
        known = {e["name"].lower() for v in out for e in entries(v)}
        missing = sorted(n for n in names if n.lower() not in known)
        return [v for v in out if wanted & {e["name"].lower() for e in entries(v)}], instances, missing
    return out, instances, []


def holds(rule, vm: dict, entry: dict) -> bool:
    """Does the rule poller target this entry of the VM for this rule — `RulePoller._targets`, exclusions aside:
    an `auto` rule only an entry the discovery holds on the backend it names (`registry.for_backend`), a rule
    written for a VM's id that VM."""
    from glorfindel.dedicated_backends import is_dedicated
    if is_dedicated(rule.monitoring_backend_name) or plane(rule) == "identity":
        return False
    if rule.auto_apply:
        return bool(rule.monitoring_backend_name) and bool(vm.get("discovered")) \
            and rule.monitoring_backend_name == entry["backend"]
    rid = vm_id_of(rule.resource_id)
    return bool(rid) and rid == vm_id_of(vm["resource_id"])


def eligible(rule, vm: dict) -> list[dict]:
    """The VM's entries this rule targets (`holds`): DET1d, each discovery entry the registry keeps apart, never
    the first only (an `auto` rule); the VM once (a rule written for its id, which holds it by its own)."""
    held = [e for e in entries(vm) if holds(rule, vm, e)]
    return held if rule.auto_apply else held[:1]


def concerns(rule, vm: dict) -> bool:
    """Would this rule route a line to this VM — an entry of it the rule targets (`eligible`)."""
    return bool(eligible(rule, vm))


def needs_owners(rules, vms: list[dict]) -> bool:
    """Whether `--live` reads the private-address map: a rule whose lines may route by address (`CallerIpAddress`
    among its keys — a rule by address, a data rule with two keys, the control plane's) concerns a targeted VM."""
    return any("CallerIpAddress" in (route_keys(r) or ()) and any(concerns(r, vm) for vm in vms) for r in rules)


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
    held = eligible(rule, vm)
    if rule.auto_apply and cfg is not None:
        # DET1d: each entry by its own name, as the rule poller excludes it — set aside when every one is.
        held = [e for e in held if not cfg.is_excluded(e.get("name") or vm["name"], rule.name)]
        if not held:
            return {**out, "state": SET_ASIDE, "why": ["excluded from this VM (exceptions[])"]}
    out["working"], why_working = ctx["working"][rule.name]
    out["attribution"] = attribution(rule)
    out["routed"], why_routed = routed(rule, vm, ctx.get("owners"), held)
    if by == "vm":
        out["fed"], out["last_log"], why_fed = fed_by_vm(rule, table, vm["resource_id"], ctx["live"], now,
                                                         ctx["fresh_h"])
    else:
        out["fed"], out["last_log"], why_fed = fed_by_workspace(rule.workspace_id, table, ctx["freshness"], now)
    why = []
    if out["attribution"] == "none":
        why.append("its lines name no VM: none is ever routed to this one")
    if out["routed"] == "no":
        why.append(why_routed)
    if out["working"] in NOT_POLLING:
        why.append(why_working)
    if out["fed"] == "silent":
        why.append(why_fed)
    if why:
        return {**out, "state": BLIND, "why": why}
    unknown = [w for w, yes in ((why_working, out["working"] == UNMATCHED),
                                (why_routed, out["routed"] == "unknown"),
                                (why_fed, out["fed"] in ("unknown", "unverified"))) if yes]
    if unknown:
        return {**out, "state": UNKNOWN, "why": unknown}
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
        return OFF, [f"{gone}; power state {state}{OFF_SAID}"]
    if state == "running":
        return BLIND, [f"{gone}; running, no Heartbeat: its agent or its DCR stopped (or the watch's discovery "
                       "no longer reads Heartbeat)"]
    return UNKNOWN, [f"{gone}; power state {_said(state)}: not told"]


def covers(c: dict) -> bool:
    """DET1c: would the rule poller route a line of this cell's rule to the VM — not set aside (`exceptions[]`),
    its lines naming a VM (attribution not `none`), its routing not `no` —, and poll it (DET1d, the maintainer's
    decision of 03/12, « Aveugle, les 4 cas »: a rule `unbound`, `error`, `stalled` or `never` covers nothing).
    One criterion, « no rule covers it », for the excluded VM, the VM routed none of its lines and the VM whose
    rules poll nothing alike."""
    return c["state"] != SET_ASIDE and c.get("attribution") != "none" and c.get("routed") != "no" \
        and c.get("working") not in NOT_POLLING


def judge_vm(vm: dict, cells: list[dict], now: float, power: dict | None = None) -> tuple[str, list[str]]:
    if not vm_id_of(vm["resource_id"]):
        return BLIND, ["no resource id: no rule routes a line to it (SEC-A4)"]
    if is_arc(vm["resource_id"]):
        return BLIND, ["an Arc machine: the rule poller routes a line by an Azure VM's id only (SEC-A4), never "
                       "an Arc machine's; its power state is not read"]
    beat = _epoch(vm.get("heartbeat"))
    stale = beat is not None and now - beat > OFF_AFTER_S
    watching = [c for c in cells if c["state"] != SET_ASIDE]
    covering = [c for c in watching if covers(c)]
    if not covering:
        # DET1b, DET1c, DET1d: the want of a rule before the power's leave (choice 5 before choice 3; the
        # maintainer's decisions of 03/12, « aveugle dans les deux cas », « Aveugle, les 4 cas ») — excluded,
        # routed none of its lines, named by no line, or its rules polling nothing: off or not, nothing watches it
        # when it runs again; each rule's reason (a rule set aside: its exception), its power said beside, without
        # the verdict it is not.
        return BLIND, ["no rule watches it"] + [f"{c['rule']}: {'; '.join(c['why'])}" for c in cells] + \
            ([w.removesuffix(OFF_SAID) for w in without_heartbeat(vm, now - beat, power)[1]] if stale else [])
    if stale:
        verdict, why = without_heartbeat(vm, now - beat, power)
        # DET1c, DET1d: off only when a rule is told to route a line to it and to poll — its routing or its state
        # not told (`unmatched`), never off.
        told = [c for c in covering if c.get("routed") != "unknown" and c.get("working") != UNMATCHED]
        if verdict == OFF and not told:
            return UNKNOWN, [w.removesuffix(OFF_SAID) for w in why] + [
                "whether a rule routes a line to it and polls is not told (" +
                "; ".join(f"{c['rule']}: {'; '.join(c['why'])}" for c in covering) + "): unknown, never off"]
        return verdict, why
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
    """From the verdict alone, which holds the scope (DET1b): the text, the JSON and the code agree."""
    if report.get("load_error"):
        return EXIT_BLIND
    return {RELIABLE: EXIT_OK, UNKNOWN: EXIT_UNKNOWN}.get(report.get("verdict"), EXIT_BLIND)


def measure(rules, *, cfg=None, assets=(), status=None, freshness=None, cards=(), live=None, power=None,
            owners=None, now: float, fresh_h: float = VM_FRESH_H, names=None, notes=(), disabled_base=(),
            discovery_error: str = "") -> dict:
    """The measure, from what was read — nothing read here. `live`, `power` and `owners` None: not read (no
    --live). `discovery_error`: the discovery not read whole (DET1b) — like a VM asked for and not found, the
    scope measured is not the one asked: the measure unknown at best."""
    status = status if isinstance(status, dict) else {}
    vms, instances, missing = targeted(assets, rules, names)
    ctx = {"now": now, "cfg": cfg, "live": live, "freshness": freshness, "fresh_h": fresh_h, "owners": owners,
           "times": card_times(list(cards or [])),
           "working": {r.name: working(r, status, now, cfg) for r in rules}}
    for vm in vms:
        vm["rules"] = [cell(r, vm, ctx) for r in rules if concerns(r, vm)]
        read = (power or {}).get(vm_id_of(vm["resource_id"]))
        vm["power"] = read.get("state") if isinstance(read, dict) else None
        vm["power_error"] = _said(read["error"]) if isinstance(read, dict) and read.get("error") else None
        vm["verdict"], vm["why"] = judge_vm(vm, vm["rules"], now, power)
        if vm.get("aliases") and vm["verdict"] in (RELIABLE, OFF):
            # DET1d: neither reliable nor off — which entry the rule poller routes a line to is not told; blind
            # stays (no entry covers it).
            vm["verdict"], vm["why"] = UNKNOWN, [w.removesuffix(OFF_SAID) for w in vm["why"]] + [
                f"{1 + len(vm['aliases'])} discovery entries for this VM, written apart (a trailing slash, two "
                "backends): the rule poller targets each as written, measured here as one — not told"]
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
    scope = [f"no targeted VM named {n}: the scope asked is not the one measured" for n in missing]
    if discovery_error:
        scope.append(f"the watch's discovery not read whole ({_said(discovery_error)}): its VMs not all known")
    scope += [f"{v['name']}: {1 + len(v['aliases'])} discovery entries for one VM — the scope not told"
              for v in vms if v.get("aliases")]
    verdict = overall(vms)
    if scope and verdict == RELIABLE:
        verdict = UNKNOWN
    return {"schema": SCHEMA, "measured_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
            "live": live is not None, "fresh_hours": fresh_h,
            "silent_after_hours": (freshness or {}).get("silent_after_hours") if isinstance(freshness, dict) else None,
            "verdict": verdict, "scope_unknown": scope, "counts": {"vms": len(vms), **counts}, "vms": vms,
            "rules": rule_rows,
            "tenant_rules": [r.name for r in rules if plane(r) == "identity"],
            # A rule that routes a line to no targeted VM (an `auto` rule on no backend, another backend's).
            "unrouted_rules": [r.name for r in rules if plane(r) != "identity" and vms
                               and not any(concerns(r, vm) for vm in vms)],
            "instances_left_out": instances, "missing": missing, "discovery_error": discovery_error or None,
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

        def work(resource_id=own_id(vm["resource_id"]), box=box) -> None:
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


def read_owners(reader: Callable, timeout_s: float = 30.0) -> dict:
    """The private-address map the rule poller reads (`private_ip_owners` through the adapter: IP → VM id, an
    address two VMs hold left out, an appliance's marked), read once, waited for `timeout_s` (DET1b) —
    {"owners": map | None, "error": text | None}. A read that fails, or does not answer, is an error: never an
    empty map."""
    from glorfindel.log_freshness import short_error
    box: dict = {}

    def work() -> None:
        try:
            box["owners"] = reader()
        except BaseException as exc:     # noqa: BLE001 — every failure is the read's result
            box["exc"] = exc

    t = threading.Thread(target=work, daemon=True, name="det1-owners")
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        return {"owners": None, "error": f"no response within {timeout_s:g} s"}
    if "exc" in box:
        return {"owners": None, "error": short_error(box["exc"])}
    owners = box.get("owners")
    if not isinstance(owners, dict):
        return {"owners": None, "error": "not a map of addresses"}
    return {"owners": {str(ip): str(vm).lower() for ip, vm in owners.items()}, "error": None}
