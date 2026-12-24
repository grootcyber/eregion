from __future__ import annotations

import contextlib
import functools
import hashlib
import json
import logging
import math
import re
import threading
import weakref
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

from glorfindel.detectors import (  # noqa: E402  (after optional deps)
    backend_type_of,
    detector_class,
    detector_for,
    is_control_plane_source,
    is_identity_source,
    plane_of,
)
from glorfindel import auditd, card_target, correlation, expected_sudo, lateral, own_channel, read_budget, rule_ceiling  # noqa: E402
from glorfindel import arrival, signal_timing  # noqa: E402
from glorfindel import card_rows, card_wrote, corroboration, corroboration_wait, rule_probation, rule_title  # noqa: E402
from glorfindel import dedicated_backends as dedicated  # noqa: E402
from eregion_core import rule_routing  # noqa: E402

logger = logging.getLogger("glorfindel.detection_rules")

_STATUS_FILE = Path.home() / ".glorfindel" / "rule_status.json"


def expected_counts(status: dict) -> dict:
    """ADM1: a rule's sudo set aside as an administrator's expected one, as its status holds
    them — the console and `status_snapshot` read them here."""
    es = status.get("expected_sudo") if isinstance(status, dict) else None
    es = es if isinstance(es, dict) else {}
    co = status.get("correlation") if isinstance(status, dict) else None
    co = co if isinstance(co, dict) else {}

    def n(d: dict, k: str) -> int:
        try:
            return int(d.get(k) or 0)
        except (TypeError, ValueError):
            return 0
    # COR1: the root shells set aside by their sessions' origin, and the correlation's queries;
    # COR2: of them, those whose origin a source outside the VM confirmed (the rest: read in
    # the VM only).
    return {"expected_count": n(es, "count"), "expected_last": str(es.get("last") or ""),
            "origin_count": n(es, "origin_count"), "origin_confirmed": n(es, "origin_confirmed"),
            "correlation": {k: n(co, k) for k in correlation.COUNTS}}


def own_channel_counts(status: dict) -> dict:
    """SLF1 (#929): the writes of the watch's own return channel a rule set aside, as its status
    holds them — the console and `status_snapshot` read them here. `own_channel_unread`: when the
    channel is configured and the watch's identity could not be read (nothing set aside).
    `own_channel_unparsed` (SLF1b, #976): the rows whose BlobWriters column could not be read — a
    text unreadable, too long, not a list of objects —, nothing set aside of them."""
    oc = status.get("own_channel") if isinstance(status, dict) else None
    oc = oc if isinstance(oc, dict) else {}

    def n(k: str) -> int:
        v = oc.get(k)
        return v if type(v) is int and v >= 0 else 0
    return {"own_channel_count": n("writes"), "own_channel_rows": n("rows"),
            "own_channel_last": str(oc.get("last") or ""), "own_channel_unread": str(oc.get("unread") or ""),
            "own_channel_unparsed": n("unparsed"),
            "own_channel_unparsed_last": str(oc.get("unparsed_last") or "")}


def exercise_channel_counts(status: dict) -> dict:
    """SLF2 (#1010): Orodruin's writes in its exercise channel a rule set aside, as its status holds
    them — the console and `status_snapshot` read them here. `exercise_channel_config`: why nothing
    can be set aside, at the last pass — « unset » (EREGION_ORODRUIN_PRINCIPAL_ID), « malformed » (no
    object id), « no channel » (EREGION_EXERCISE_CHANNEL unset or refused) —, "" when configured."""
    ec = status.get("exercise_channel") if isinstance(status, dict) else None
    ec = ec if isinstance(ec, dict) else {}

    def n(k: str) -> int:
        v = ec.get(k)
        return v if type(v) is int and v >= 0 else 0
    config = ec.get("config")
    return {"exercise_channel_count": n("writes"), "exercise_channel_rows": n("rows"),
            "exercise_channel_last": str(ec.get("last") or ""),
            "exercise_channel_config": config if config in ("unset", "malformed", "no channel") else ""}


def msi_certificate_counts(status: dict) -> dict:
    """MID1 (#981): the rows of `entra-credential-added` set aside as the certificate Azure puts on a
    managed identity it creates (glorfindel/providers/azure/entra_msi.py), as the rule's status holds
    them — the console and `status_snapshot` read them here. `msi_certificate_config`: the id's problem
    at the last pass, « unset » or « malformed » (nothing set aside then), "" when configured."""
    mc = status.get("msi_certificate") if isinstance(status, dict) else None
    mc = mc if isinstance(mc, dict) else {}
    rows = mc.get("rows")
    config = mc.get("config")
    return {"msi_certificate_count": rows if type(rows) is int and rows >= 0 else 0,
            "msi_certificate_last": str(mc.get("last") or ""),
            "msi_certificate_config": config if config in ("unset", "malformed") else ""}


# IR1d (#1651): a write of Entra ID under identity's application (the identity executor) with no receipt of its
# own, marked by its reason (glorfindel/providers/azure/entra_receipts.py, MARK): a critical card (`_grave`).
UNRECEIPTED = "GlorfindelUnreceipted"
RECEIPTS_STATUS = "executor_receipts"


def executor_receipts_counts(status: dict) -> dict:
    """IR1d: the rule's status as the console and `status_snapshot` read it — the writes of identity's matched
    to their receipt, the cards, the rows of another actor set aside, the last pass that judged one; the
    configuration's problem at the last pass (identity's application, else its key), "" when none."""
    st = status.get(RECEIPTS_STATUS) if isinstance(status, dict) else None
    st = st if isinstance(st, dict) else {}

    def n(k: str) -> int:
        v = st.get(k)
        return v if type(v) is int and v >= 0 else 0
    return {"executor_receipts_matched": n("matched"), "executor_receipts_cards": n("cards"),
            "executor_receipts_aside": n("aside"), "executor_receipts_last": str(st.get("last") or ""),
            "executor_receipts_config": str(st.get("config") or st.get("key") or "")}

# P1: the client's layer — the rules of THIS deployment (approved, overriding a base rule,
# disabling one), outside the repository, loaded over the shipped base
# (glorfindel/rules/azure/detection_rules.yaml). Nothing writes the base any more: an update
# of Glorfindel replaces it and never loses a client rule. Read at call time (the tests'
# conftest redirects it to tmp).
_CLIENT_RULES_FILE = Path.home() / ".glorfindel" / "client_rules.yaml"


def client_rules_path() -> Path:
    """Where the client's layer lives (~/.glorfindel/client_rules.yaml)."""
    return _CLIENT_RULES_FILE


# ── Data model ─────────────────────────────────────────────────────────────────

@dataclass
class MonitoringBackend:
    """A monitoring engine (LAW workspace, Prometheus endpoint, ...)."""
    name: str
    type: str                  # "azure_monitor", "prometheus", "splunk", ...
    workspace_id: str = ""     # LAW workspace GUID or Prometheus endpoint URL
    endpoint: str = ""         # generic endpoint for non-Azure backends


@dataclass
class Asset:
    """A monitored infrastructure asset (VM, backup vault, storage, ...)."""
    name: str
    type: str                              # "azure_vm", "azure_backup_vault", ...
    resource_id: str = ""                  # full Azure resource ID (VMs, storage)
    monitoring_backends: list[str] = field(default_factory=list)
    # Fields specific to azure_backup_vault
    vault_name: str = ""                   # vault short name (rsv-annatar)
    resource_group: str = ""               # resource group of the vault


@dataclass
class DetectionRule:
    """A detection rule — query + metadata.

    workspace_id and resource_id are resolved at load time (from explicit
    assets) or at runtime (from discovered assets when auto_apply=True).
    """
    name: str
    source: str                # "azure_monitor" | "prometheus" | ...
    workspace_id: str          # resolved from MonitoringBackend
    query: str
    ttp: str
    resource_id: str           # resolved from Asset (empty if auto_apply)
    interval_s: float = 30.0
    enabled: bool = True
    description: str = ""
    # references
    asset_name: str = ""
    monitoring_backend_name: str = ""
    # auto_apply: True when no explicit assets — applies to all discovered
    # assets for the monitoring_backend (filtered by GlorfindelConfig.exceptions)
    auto_apply: bool = False
    expected_latency_s: int = 0
    # P1: "base" (shipped with Glorfindel) or "client" (the client's layer, which wins).
    layer: str = "base"
    # SEC2: a client rule that took the place of the shipped rule of its name — said at
    # load, in the watch banner and by `glorfindel rules`, never only logged.
    replaces_base: bool = False
    # RDW1 (#994): what its detection may lead to, at most (glorfindel/rule_ceiling.py) — None: no
    # ceiling, the behaviour of before.
    ceiling: "rule_ceiling.Ceiling | None" = None
    # RTT1a (#1174): the title its cloud detection's card carries (glorfindel/rule_title.py) — '' when it
    # declares none, or an unreadable one.
    title: str = ""
    # DET1d, sixth round: the query as its layer wrote it, before CAN2 put the GUIDs of the watch's environment in
    # (`env_guids`) — '' when nothing was put in. The measure recognizes a shipped text by it
    # (`rule_routing.address_rewritten`); the rule poller runs `query`.
    query_as_written: str = ""
    # LEV4 (#690, §6.2; glorfindel/rule_probation.py): `assets: [probation]` — runs only on the VMs in
    # probation; `probation_query` — its variant there, the base query on the others. `probation_scope`: the
    # variant of one pass ("only" | "except" | ""), set by the poller, never read from the file.
    probation_only: bool = False
    probation_query: str = ""
    probation_scope: str = ""
    # ING2 (#2195; glorfindel/arrival.py): the delay (seconds) its lines may arrive with — its query then reads
    # that much further back and selects on `ingestion_time()`. 0: none declared, or one ignored (said).
    late_s: int = 0


@dataclass
class DetectionConfig:
    """Full detection configuration parsed from detection_rules.yaml."""
    backends: list[MonitoringBackend]
    assets: list[Asset]
    rules: list[DetectionRule]
    # P1: what the client's layer did to the base (a rule replaced, one disabled, a
    # name it cannot disable…), in words — the watch prints them at start.
    notes: list[str] = field(default_factory=list)
    client_file: str = ""
    # SEC2: the shipped rules a client rule replaces (their names) — the watch says each.
    overrides: list[str] = field(default_factory=list)
    # SEC2: the shipped rules the client's layer turns off (`disable:`, `enabled: false`).
    disabled_base: list[str] = field(default_factory=list)
    # WL1: client rules copied from a base rule (`base_sha256`) whose shipped rule is no longer
    # the one they were copied from — a stale copy, said loudly like an override. Set aside: the
    # shipped rule runs instead; a copy whose base rule is gone still runs, and is said.
    drifted: list[str] = field(default_factory=list)
    # ING2: the rules of the data plane judged on `TimeGenerated` alone, one line per window — what they never
    # see. Apart from `notes`: nothing the layers did, nothing to correct in the client's file.
    time_only: list[str] = field(default_factory=list)

    @property
    def all_notes(self) -> list[str]:
        """What the watch's banner and the `rules` commands print."""
        return [*self.notes, *self.time_only]

    def backend(self, name: str) -> MonitoringBackend | None:
        return next((b for b in self.backends if b.name == name), None)

    def asset(self, name: str) -> Asset | None:
        return next((a for a in self.assets if a.name == name), None)

    def asset_for_resource(self, resource_id: str) -> Asset | None:
        return next((a for a in self.assets if a.resource_id == resource_id), None)


# ── Row normalisation ──────────────────────────────────────────────────────────

# Priority-ordered list of (column_name, semantic_label).
# First match wins. Columns absent from a row are skipped.
_INDICATOR_COLUMNS: list[tuple[str, str]] = [
    ("MaxWrite",        "disk_write_rate_bps"),
    ("FailedAttempts",  "failed_auth_count"),
    ("SourceIP",        "source_ip"),
    ("CallerIpAddress", "caller_ip"),
    ("PutBlobCount",    "blob_upload_count"),
    ("EgressBytes",     "egress_bytes"),
    # AUD1: a command run as root by a human login, read by the poller in auditd's records
    # (glorfindel/auditd.py) — before SyslogMessage, which the reader sets to those records.
    ("AuditCommand",    "root_command"),
    ("SyslogMessage",   "syslog_event"),   # may be overridden below
]

_RESOURCE_COLUMNS = ("Computer", "computer", "AccountName", "StorageAccountName")
_SKIP_GENERIC = frozenset({"TimeGenerated", "_ResourceId", "TenantId", "Type"})


# The CURATED threat-indicator labels (the `_INDICATOR_COLUMNS` semantic labels + the
# privilege_escalation override). A row mapping to one of these is "characterized" — we
# recognise the kind of threat. A generic-fallback column or "unknown" is NOT: we found
# data but can't say what threat it represents. The decide guardrail uses this to refuse
# AUTONOMOUS disruptive action on an uncharacterized signal.
#
# `syslog_event` is deliberately NOT in the set. SyslogMessage names a log SOURCE, not a
# threat: every Syslog-based rule produces it — including the rules the LLM authors in
# the purple loop. Counting its mere presence as "characterized" switched the guardrail
# off for the whole Syslog family. A Syslog row is characterized only by a curated
# pattern: sudo's own line of a sudo to root (privilege_escalation, `_sudo_to_root`) or one
# below.
RECOGNIZED_INDICATOR_KEYS: frozenset = frozenset(
    {label for _, label in _INDICATOR_COLUMNS if label != "syslog_event"}
    | {"privilege_escalation"}
)

# sudo's line of a sudo to root, as the shipped `sudo-privilege-escalation` reads it (SEC2):
# `<user> : TTY=… ; PWD=… ; USER=root ; … COMMAND=…`, fields separated by « ; » or spaces.
_SUDO_TO_ROOT = re.compile(r"^\s*\S+ : (TTY|PWD)=(.*[ ;])?USER=root[ ;]+(.*[ ;])?COMMAND=")


def hands_on_emitter(query: str) -> bool:
    """Whether a query's rows still carry ProcessName: named in its last `project`, not dropped
    by a `project-away`; with no `project`, assumed (a reading of the text, said only)."""
    text = re.sub(r"//[^\n]*", "", query or "")
    stages = [s.strip() for s in text.split("|")]
    if any(s.startswith("project-away") and "ProcessName" in s for s in stages):
        return False
    projects = [s for s in stages if re.match(r"project\s", s)]
    return "ProcessName" in projects[-1] if projects else True


def _sudo_to_root(row: dict) -> bool:
    """A privilege escalation is sudo's own line (SEC13, R-18): its tag (ProcessName, which a
    rule must hand on in its row) is sudo, its message in sudo's form, not a refusal. Any
    program can write « USER=root » in a line; only the emitter tells sudo's from theirs —
    a row without it is a Syslog line like another."""
    message = str(row.get("SyslogMessage") or "")
    lowered = message.lower()
    return (row.get("ProcessName") == "sudo" and bool(_SUDO_TO_ROOT.search(message))
            and "not in sudoers" not in lowered and "authentication failure" not in lowered)

# Curated Syslog patterns (lowercase substrings) → the threat they characterize. Bless a
# new one only after a human has checked what the line means. Account creation keeps the
# documented design: characterized-but-ambiguous, so the CONFIDENCE gate (not this
# guardrail) decides — validated on real T1136.001 runs ("new user: name=…").
_CURATED_SYSLOG_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("account_creation", ("new user:", "useradd")),
)


def has_recognized_indicator(row: dict, ttp: str = "") -> bool:
    """True if the row maps to a curated threat indicator (not a generic-fallback column,
    'unknown', nor an uncurated Syslog line). Deterministic, model-independent — used to
    gate autonomous action. Does not change what normalize_row gives the LLM."""
    norm = normalize_row(row, ttp)
    key = norm.get("indicator_key")
    if key == "syslog_event":
        message = str(norm.get("indicator_value", "")).lower()
        return any(p in message for _, patterns in _CURATED_SYSLOG_PATTERNS for p in patterns)
    return key in RECOGNIZED_INDICATOR_KEYS


def normalize_row(row: dict, ttp: str = "") -> dict:
    """Map a raw KQL result row to a concise indicator dict for the LLM.

    Returns {"resource": str, "indicator_key": str, "indicator_value": Any}.
    Preserves the full row in raw_signal.first_result_row — this function only
    adds a normalised summary so the LLM can identify the primary threat signal
    without parsing opaque column names.
    Falls back gracefully when the row has no recognised columns.

    A control-plane row (AzureActivity, AL1: it has `OperationNameValue`) gives the
    operation as its indicator, the resource it targets, and who made it — `caller`,
    `caller_ip`, and whether its target is Glorfindel's (`glorfindel_managed`) or its
    caller Glorfindel's own identity (`glorfindel_identity`). Every other row keeps the
    three keys it had.

    An identity row (Entra ID, C2: it has `EntraOperation`) gives the operation as its
    indicator (`identity_operation`), the identity it targets as its resource, its actor and
    the actor's address, and the same two marks.
    """
    if row.get("EntraOperation"):
        return {
            "resource": str(row.get("TargetId") or row.get("TargetName") or ""),
            "indicator_key": "identity_operation",
            "indicator_value": row["EntraOperation"],
            "actor": row.get("ActorName") or row.get("ActorId") or "",
            "actor_ip": row.get("ActorIp") or "",
            "glorfindel_managed": row.get("GlorfindelManaged") is True,
            "glorfindel_identity": row.get("GlorfindelIdentity") is True,
        }
    if row.get("OperationNameValue"):
        return {
            "resource": operation_resource(row),
            "indicator_key": "control_plane_operation",
            "indicator_value": row["OperationNameValue"],
            "caller": row.get("Caller") or "",
            "caller_ip": row.get("CallerIpAddress") or "",
            "glorfindel_managed": row.get("GlorfindelManaged") is True,
            "glorfindel_identity": row.get("GlorfindelIdentity") is True,
        }
    resource = next((row[c] for c in _RESOURCE_COLUMNS if c in row), "")

    for col, label in _INDICATOR_COLUMNS:
        if col not in row:
            continue
        value = row[col]
        # sudo's own line of a sudo to root → more specific label (its emitter read, R-18)
        if col == "SyslogMessage" and _sudo_to_root(row):
            label = "privilege_escalation"
        return {"resource": resource, "indicator_key": label, "indicator_value": value}

    # Generic fallback: first non-metadata key
    for col, value in row.items():
        if col not in _SKIP_GENERIC:
            return {"resource": resource, "indicator_key": col.lower(), "indicator_value": value}

    return {"resource": resource, "indicator_key": "unknown", "indicator_value": None}


# ── Loading ────────────────────────────────────────────────────────────────────

def _resolve_backend_for_rule(
    rule_name: str,
    named_backend_name: str,
    backend_by_name: dict,
    backends: list,
    source: str,
):
    """Pick the monitoring backend a rule should use — bind it to glorfindel-config.

    A rule references a backend by name; the connection details (workspace_id) live
    in glorfindel-config.yaml. To avoid a brittle name match that fails SILENTLY
    (a typo or a renamed backend → empty workspace_id → a rule that never fires
    and never errors), resolution is:

      1. the explicitly named backend if it exists in config;
      2. otherwise the single config backend of the rule's type (the common
         single-LAW case) — so the name in detection_rules.yaml is optional;
      3. nothing — but always WARNED about (missing name, or ambiguity when
         several backends of the type exist and none is named).

    TEN3 (#1380, glorfindel/dedicated_backends.py): a dedicated backend is never a candidate of 2 — a
    rule that names none never takes it, and it makes no rule ambiguous —, and a rule that names one the
    config does not declare never falls back on another workspace: None, the rule disabled.

    Returns the chosen MonitoringBackend, or None (caller disables the rule).
    """
    if named_backend_name:
        # TEN3: a dedicated one written in another case is the same backend — never another workspace.
        b = backend_by_name.get(named_backend_name) or dedicated.alike(named_backend_name, backend_by_name)
        if b is not None:
            return b
        logger.warning(
            "detection rule '%s': monitoring backend '%s' is not defined in "
            "glorfindel-config.yaml", rule_name, named_backend_name,
        )
        if dedicated.is_dedicated(named_backend_name):
            return None

    candidates = [b for b in backends if b.type == source and dedicated.candidate(b)]
    if len(candidates) == 1:
        chosen = candidates[0]
        if named_backend_name and named_backend_name != chosen.name:
            logger.warning(
                "detection rule '%s': falling back to the only '%s' backend "
                "'%s' from glorfindel-config.yaml", rule_name, source, chosen.name,
            )
        return chosen
    if not candidates:
        logger.warning(
            "detection rule '%s': no '%s' monitoring backend in "
            "glorfindel-config.yaml — rule cannot run", rule_name, source,
        )
    else:
        logger.warning(
            "detection rule '%s': %d '%s' backends defined and none named — "
            "add `monitoring_backends: [<name>]` to disambiguate; rule cannot run",
            rule_name, len(candidates), source,
        )
    return None


_TRUNCATE_RE = re.compile(r"\|\s*(limit|take|top)\b", re.IGNORECASE)


def _truncates_before_vm_filter(query: str) -> bool:
    """A rule applied to every discovered VM runs one unfiltered query per VM and keeps
    the rows of THAT VM client-side (B8). A `limit` / `take` / `top` cuts the rows on the
    server first: `| limit 1` on the sudo rule let a benign sudo elsewhere hide the
    attack for the whole window (third review, T7). Comment lines are ignored."""
    code = "\n".join(line.split("//", 1)[0] for line in query.splitlines())
    return bool(_TRUNCATE_RE.search(code))


# The only fields where ${VAR} is expanded (SEC2): where a deployment names its workspace
# or its target. A query, a name, a description are read as written — the whole file used
# to be expanded, so a rule's text could pull the process's environment into a query.
_EXPANDED_FIELDS = ("workspace_id", "resource_id", "endpoint")


def _expand_documented(data: dict) -> dict:
    import os
    for key in ("rules", "assets", "monitoring_backends"):
        items = data.get(key)
        for entry in items if isinstance(items, list) else []:
            if isinstance(entry, dict):
                for f in _EXPANDED_FIELDS:
                    if isinstance(entry.get(f), str):
                        entry[f] = os.path.expandvars(entry[f])
    return data


def _read_layer(path: Path, notes: list[str] | None = None) -> dict:
    """One layer's YAML as a dict ({} when the file is absent or empty). `notes`: where to
    say that the file holds something else than a dictionary (the client's layer).
    `${VAR}` is expanded in `_EXPANDED_FIELDS` only (SEC2)."""
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text())
    if data is not None and not isinstance(data, dict) and notes is not None:
        notes.append(f"client layer ({path}): expected a YAML mapping "
                     f"(`rules`, `disable`, …) — ignored, using only the shipped base")
    return _expand_documented(data) if isinstance(data, dict) else {}


# The shortest poll a rule may ask for (SEC2): the fastest shipped rule. A rule that asked
# for 1 s ran its query every second — Log Analytics throttles, and every match is a model
# call.
MIN_INTERVAL_S = 30.0


def shipped_rules_path() -> Path:
    """The base shipped with Glorfindel (glorfindel/rules/azure/detection_rules.yaml)."""
    return Path(__file__).resolve().parent / "rules" / "azure" / "detection_rules.yaml"


@functools.lru_cache(maxsize=4)
def _shipped_query_sha256s(path: str) -> dict[str, str]:
    """{name: sha256 of its query} of every shipped rule, the base read once per path (MID1 review:
    one entry per (path, name) was a cache of 16 for 20 rules, never hit)."""
    return {str(r["name"]): own_channel.query_sha256(r.get("query"))
            for r in _named(_read_layer(Path(path)).get("rules")) if r.get("query")}


def shipped_query(name: str, query) -> bool:
    """MID1 (#981), ATT1's shape: the rule is the shipped one of that name, its query to the byte (a copy
    to the letter, WL1, too) — never a rule of the client's layer that changed it. An unreadable base:
    False. Never raises."""
    try:
        sha = _shipped_query_sha256s(str(shipped_rules_path())).get(str(name or ""), "")
    except Exception:
        return False
    return bool(sha) and own_channel.query_sha256(query) == sha


def shipped_rule_names(path: str | Path | None = None) -> set[str]:
    """The names of the shipped rules (SEC2): a proposed rule never takes one. An unreadable
    base gives the empty set — and a proposal its own name, as before."""
    try:
        return {r["name"] for r in _named(_read_layer(Path(path) if path else shipped_rules_path()).get("rules"))}
    except Exception:
        return set()


_LAYER_KEYS = ("rules", "disable", "assets", "monitoring_backends")
_STR_FIELDS = {
    "rules": ("query", "ttp", "description", "source", "workspace_id", "resource_id", "monitoring_backend",
              "probation_query"),
    "assets": ("type", "resource_id", "vault_name", "resource_group"),
    "monitoring_backends": ("type", "workspace_id", "endpoint"),
}


def _invalid_client_entry(key: str, entry) -> str | None:
    """Why an entry of the client's layer cannot load (None: it can). Checked here, before
    load_config converts it: one bad entry (`interval_s: 30s`, `name: [x]`) raised there and
    left the watch without any rule — the base's included."""
    if not isinstance(entry, dict):
        return "is not a mapping"
    if not isinstance(entry.get("name"), str) or not entry["name"].strip():
        return "has no name (expected text)"
    for field_ in _STR_FIELDS[key]:
        if entry.get(field_) is not None and not isinstance(entry[field_], str):
            return f"`{field_}` must be text"
    for field_ in ("assets", "monitoring_backends"):
        value = entry.get(field_)
        if value is not None and not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            return f"`{field_}` must be a list of names"
    if key != "rules":
        return None
    if "base_query_sha256" in entry:
        # WL1's first form (the fingerprint of the query alone), retired: a copy carrying it would
        # load without ever being compared. Skipped, the base rule of its name loads instead — if
        # it is not disabled; otherwise nothing, as for any invalid entry of the layer.
        return ("`base_query_sha256`: field removed (WL1) — recreate the copy with `base_sha256`, "
                "the fingerprint of the entire shipped rule")
    sha = entry.get("base_sha256")
    if sha is not None and not _is_sha256(sha):
        # Skipped, the base rule of its name loads instead, if it is not disabled (WL1).
        return "`base_sha256` must be a SHA-256 fingerprint (64 hexadecimal digits)"
    if "env_guids" in entry and not _env_guid_names(entry["env_guids"]):
        # CAN2: what the query may take from the environment, named strictly — else nothing.
        return ("`env_guids` must be a list of environment variable names starting with "
                f"{ENV_GUID_PREFIX}… (uppercase letters, digits, _)")
    if not isinstance(entry.get("enabled", True), bool):
        return "`enabled` must be true or false"
    if rule_ceiling.KEY in entry:
        # RDW1: skipped, the base rule of its name loads instead, its own ceiling with it.
        why = rule_ceiling.refusal(entry[rule_ceiling.KEY])
        if why:
            return why
    if rule_title.KEY in entry:
        # RTT1a: skipped, the base rule of its name loads instead, its own title with it.
        why = rule_title.refusal(entry[rule_title.KEY])
        if why:
            return why
    if why := rule_probation.invalid(entry):        # LEV4 (§6.2): `assets: [probation]`, `probation_query`
        return why
    for field_, convert in (("interval_s", float), ("expected_latency_s", int)):
        if field_ in entry:
            value = entry[field_]
            try:
                if isinstance(value, bool):
                    raise ValueError
                number = convert(value)
            except (TypeError, ValueError):
                return f"`{field_}` must be a number ({value!r})"
            # Under the floor, the rule still loads: load_config polls it at the floor and
            # says so (SEC2) — a rule approved before at 15 s keeps detecting.
            if field_ == "interval_s" and not (math.isfinite(number) and number > 0):
                return f"`interval_s` must be a positive number of seconds ({value!r})"
    if entry.get("enabled", True) and not entry.get("query"):
        return "has no query"
    if entry.get("enabled", True):
        # SEC-A4 (V-04): its rows must say which VM they are about — never its host name. Skipped
        # here, the base rule of its name loads instead, as for any invalid entry of the layer.
        why = routing_refusal(entry.get("source") or "azure_monitor", entry["query"])
        if why:
            return why
    return None


def routing_refusal(source: str, query: str) -> str:
    """Why a rule cannot load for its routing (SEC-A4, V-04), '' when it can. A rule of the data
    plane routes its rows by the resource they name (`_ResourceId`) or the address that made a
    call (`CallerIpAddress`): one whose query keeps neither (`eregion_core/rule_routing.py`) fell
    back on `Computer`, which root on a VM chooses — it is refused, approval included. The control
    plane and identities are filed on what their rows name (AL1c): not concerned."""
    from types import SimpleNamespace
    if RulePoller._plane(SimpleNamespace(source=source or "azure_monitor", query=query or "")) != "data":
        return ""
    return rule_routing.refusal(query or "")


_SHA256 = re.compile(r"[0-9a-f]{64}")


def _is_sha256(value) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def base_rule_sha256(rule: dict) -> str:
    """The fingerprint a client rule copied from a base rule keeps of the base rule it copied
    (WL1, `base_sha256:`): sha256 of the WHOLE base rule as YAML reads it, in a canonical form —
    JSON, keys sorted, no spaces (`separators=(",", ":")`), non-ASCII kept as is, UTF-8. Any
    field of the shipped rule that changes (its query, its window, its interval, its TTP, its
    description) changes it; the order of the keys or the YAML's layout does not.

    One field excepted: its `title:` (RTT1a, #1174). A copy never takes the shipped title (it has its
    own, or none: `rule_title.of_rules`), so a title changed protects nothing a copy holds — hashed,
    it set every copy aside at the release that brought it, the canary's cards back with them."""
    rule = {k: v for k, v in rule.items() if k != rule_title.KEY}
    canonical = json.dumps(rule, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _drift(base_rules: dict[str, dict], client: dict) -> tuple[dict, list[str], list[str]]:
    """WL1: the client's layer without its stale copies → (layer, names, notes).

    A copy of a base rule (`base_sha256`, the fingerprint of the base rule it was taken from)
    whose shipped rule changed since is set aside, before the merge: the shipped rule loads in
    its place — more cards, never fewer. A copy keeps the old rule, and whatever the update
    brought to the base (a fix, a new form of line) would not reach it; what the copy set aside
    makes cards again until it is redone. A copy whose base rule is gone still runs (nothing
    else would detect its technique), and is said; so does a stale copy whose shipped rule would
    not load either — `enabled: false` in the base, or named in the layer's `disable` (set aside,
    nothing would detect it) — or whose name another entry of the layer holds too (merge_layers
    decides between them, the last one wins). A client rule without a fingerprint is no copy; a malformed
    fingerprint is `_invalid_client_entry`'s; a disabled copy disables."""
    rules = client.get("rules")
    if not isinstance(rules, list):
        return client, [], []
    disable = client.get("disable")
    # The names merge_layers will not load from the base (the same reading as its own).
    off = {n for n in disable if isinstance(n, str) and n.strip()} if isinstance(disable, list) else set()
    held = [e["name"] for e in rules if isinstance(e, dict) and isinstance(e.get("name"), str)]
    kept: list = []
    names: list[str] = []
    notes: list[str] = []
    for entry in rules:
        if _invalid_client_entry("rules", entry) is not None:
            kept.append(entry)          # merge_layers says it skipped, never as drift
            continue
        sha = entry.get("base_sha256") if isinstance(entry, dict) else None
        if not (_is_sha256(sha) and isinstance(entry.get("name"), str) and entry.get("enabled", True) is True):
            kept.append(entry)
            continue
        name = entry["name"]
        base = base_rules.get(name)
        if base is None:
            notes.append(f"Client rule “{name}”: copied from a rule of the same name that is "
                         "no longer in the shipped base (drift) — the copy still runs; review it")
            names.append(name)
            kept.append(entry)          # its base gone: the copy alone detects its technique
        elif (current := base_rule_sha256(base)) != sha:
            why = ("the shipped rule would not run (disabled)" if not base.get("enabled", True) or name in off
                   else "another entry in the client layer has the same name (the last wins)" if held.count(name) > 1
                   else "")
            if why:
                # Set aside, nothing might detect its technique: the shipped rule may not load.
                notes.append(f"Client rule “{name}”: the shipped rule has changed since it was copied "
                             f"(drift), but {why} — the copy still runs; review it, then set "
                             f"base_sha256: {current}")
                names.append(name)
                kept.append(entry)          # the shipped rule off: the copy alone detects its technique
                continue
            notes.append(f"Client rule “{name}”: stale copy ignored — the shipped rule changed "
                         "since it was copied (drift). The shipped rule runs in its place and generates cards "
                         "the copy suppressed. Recreate the copy from the shipped rule, then set "
                         f"base_sha256: {current}")
            names.append(name)          # the stale copy is not kept: the shipped rule loads
        else:
            kept.append(entry)
    return {**client, "rules": kept}, list(dict.fromkeys(names)), notes


# CAN2 (#605): an identifier a client rule takes from the watch's environment, never from the
# repository — the bench's canary principal (its appid), excluded from one rule. Only variables of
# this prefix, only declared by the rule (`env_guids:`), only into its query, only a GUID.
ENV_GUID_PREFIX = "EREGION_RULE_"
_ENV_GUID_NAME = re.compile(r"EREGION_RULE_[A-Z0-9_]+")
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def _env_guid_names(value) -> list[str]:
    """The variables a rule's `env_guids` names; [] when it is not a non-empty list of names."""
    if not (isinstance(value, list) and value
            and all(isinstance(v, str) and _ENV_GUID_NAME.fullmatch(v) for v in value)):
        return []
    return list(value)


def env_guid(environ, name: str) -> str | None:
    """The variable `name` of `environ` as a GUID, lowercase — None when it is absent, empty, or
    anything else than a GUID: no other character ever reaches a query (KQL injection)."""
    value = str(environ.get(name) or "").strip()
    return value.lower() if _GUID.fullmatch(value) else None


def _env_guids(base_rules: dict[str, dict], client: dict, environ,
               as_written: dict | None = None) -> tuple[dict, list[str]]:
    """CAN2: the client's layer, each `${VAR}` its rules declare (`env_guids:`) replaced in their
    query by the variable's value → (layer, notes).

    The value is read from the watch's environment, checked to be a GUID, and written in the query
    lowercase; nothing else of the query is expanded (SEC2). A variable absent, empty or not a GUID:
    the rule is set aside, said, and the shipped rule of its name loads in its place — more cards,
    never fewer. If that shipped rule would not load (none of that name, `enabled: false`, in the
    layer's `disable`, or its name held by another entry of the layer), the rule is kept with its
    `${VAR}` left as written, which equals no identifier, and said: a technique is never left
    undetected. Never the value in a note. `as_written` (DET1d): each rule a GUID went into, by name → (its query
    as written, the very entry kept with the GUIDs in its query) — of two entries of one name, the last that took
    a GUID; `_as_written` gives its text only to that entry (seventh round)."""
    rules = client.get("rules")
    if not isinstance(rules, list):
        return client, []
    disable = client.get("disable")
    off = {n for n in disable if isinstance(n, str) and n.strip()} if isinstance(disable, list) else set()
    held = [e["name"] for e in rules if isinstance(e, dict) and isinstance(e.get("name"), str)]
    kept: list = []
    notes: list[str] = []
    for entry in rules:
        if (_invalid_client_entry("rules", entry) is not None or "env_guids" not in entry
                or entry.get("enabled", True) is not True):
            kept.append(entry)          # merge_layers says what it skips; a disabled rule disables
            continue
        names = _env_guid_names(entry["env_guids"])
        values = {n: env_guid(environ, n) for n in names}
        wrong = [n for n, v in values.items() if v is None]
        if not wrong:
            query = entry["query"]
            for n, v in values.items():
                query = query.replace("${" + n + "}", v)
            kept.append({**entry, "query": query})
            if as_written is not None and query != entry["query"]:
                as_written[entry["name"]] = (entry["query"], kept[-1])
            continue
        name = entry["name"]
        said = ", ".join(wrong)
        base = base_rules.get(name)
        if base is not None and base.get("enabled", True) and name not in off and held.count(name) == 1:
            notes.append(f"Client rule “{name}” ignored: {said} missing, empty or not a GUID in "
                         "the watch environment — the shipped rule runs in its place (events the "
                         "client rule suppressed generate cards again). Set the variable and "
                         "restart the watch")
            continue                    # the shipped rule of its name loads
        notes.append(f"Client rule “{name}”: {said} missing, empty or not a GUID in "
                     "the watch environment, with no shipped rule to run in its place — "
                     "the client rule runs with the variable unchanged (it matches no identifier). "
                     "Set the variable and restart the watch")
        kept.append(entry)
    return {**client, "rules": kept}, notes


def _entry_label(entry) -> str:
    name = entry.get("name") if isinstance(entry, dict) else None
    return f"“{name}”" if isinstance(name, str) and name.strip() else "an entry"


def _named(items) -> list[dict]:
    """The entries of a list that have a name (anything else in a layer is skipped)."""
    if not isinstance(items, list):
        return []
    return [i for i in items if isinstance(i, dict) and i.get("name")]


def merge_layers(base: dict, client: dict) -> tuple[dict, list[str], dict[str, str]]:
    """The client's layer over the base (P1) → (merged data, notes, layer of each rule).

    - `rules`: a client rule with a base rule's name REPLACES it (in its place), and that is
      said; any other client rule is added after the base. A client rule `enabled: false`
      with a base rule's name disables it.
    - `disable: [<name>, …]`: base rules not loaded at all; a name that is no base rule is
      said, never silently ignored.
    - `assets`, `monitoring_backends`: the client's entry wins by name, the others are added.
    An entry that cannot load (no name, no query, `interval_s: 30s`, a field of the wrong
    type…) is skipped and said; so is a key that is not a list, or a key we do not know: one
    bad entry must not stop the watch from loading the others, nor the base.
    """
    notes: list[str] = []
    for key, value in client.items():
        if key not in _LAYER_KEYS:
            notes.append(f"client layer: unknown key `{key}` ignored ({', '.join(_LAYER_KEYS)})")
        elif value is not None and not isinstance(value, list):
            notes.append(f"client layer: `{key}` must be a list; ignoring it")

    def entries(key):
        value = client.get(key)
        out = []
        for entry in value if isinstance(value, list) else []:
            reason = _invalid_client_entry(key, entry)
            if reason:
                notes.append(f"client layer, {key}: {_entry_label(entry)} {reason}, ignored")
            else:
                out.append(entry)
        return out

    merged = dict(base)
    for key in ("monitoring_backends", "assets"):
        items = list(base.get(key) or [])
        for entry in entries(key):
            at = next((i for i, b in enumerate(items)
                       if isinstance(b, dict) and b.get("name") == entry["name"]), None)
            if at is None:
                items.append(entry)
            else:
                items[at] = entry
                notes.append(f"{key} “{entry['name']}”: the client entry replaces the shipped entry")
        if items or key in base:
            merged[key] = items

    base_rules = _named(base.get("rules"))
    disable = client.get("disable")
    disabled = []
    for n in disable if isinstance(disable, list) else []:
        if isinstance(n, str) and n.strip():
            disabled.append(n)
        else:
            notes.append(f"client layer, disable: {n!r} is not a rule name; ignoring it")
    base_names = {r["name"] for r in base_rules}
    for name in disabled:
        if name not in base_names:
            notes.append(f"client layer: “{name}” is not a shipped rule — no rule disabled")
    rules: list[dict] = []
    layer: dict[str, str] = {}
    for r in base_rules:
        if r["name"] in disabled:
            notes.append(f"Shipped rule “{r['name']}” disabled by the client layer")
            continue
        rules.append(r)
        layer[r["name"]] = "base"

    for entry in entries("rules"):
        name = entry["name"]
        at = next((i for i, r in enumerate(rules) if r["name"] == name), None)
        if at is None:
            rules.append(entry)
        else:
            if layer.get(name) == "client":
                notes.append(f"client layer: “{name}” appears twice, the last entry wins")
            elif entry.get("enabled", True):
                notes.append(f"Shipped rule “{name}” replaced by the client rule")
            else:
                notes.append(f"Shipped rule “{name}” disabled by the client layer")
            rules[at] = entry
        layer[name] = "client"
    merged["rules"] = rules
    return merged, notes, layer


# Notes already logged: /api/state reloads the rules at every refresh of the War Room — a
# note is logged once per process, and kept on DetectionConfig.notes for whoever shows it.
_NOTES_LOGGED: set[str] = set()


def _log_notes(notes: list[str]) -> None:
    for note in notes:
        if note not in _NOTES_LOGGED:
            _NOTES_LOGGED.add(note)
            logger.warning("detection rules: %s", note)


def _log_time_only(notes: list[str]) -> None:
    """ING2: said once like the notes, as information — a limit of the rules as shipped, not a fault."""
    for note in [n for n in notes if n not in _NOTES_LOGGED]:
        _NOTES_LOGGED.add(note)
        logger.info("detection rules: %s", note)


@dataclass
class RuleLayers:
    """The shipped base as read, the rules once the client's layer is over it (P1), and what the
    merge said: the layer of each rule, the notes, the client's file, its stale copies (WL1)."""
    base: dict
    merged: dict
    layer_of: dict[str, str]
    notes: list[str]
    client_file: str = ""
    drifted: list[str] = field(default_factory=list)
    # DET1d: each client rule a GUID of the environment went into, by name →
    # (as written, the entry kept) — `_env_guids`.
    as_written: dict = field(default_factory=dict)


def rule_layers(path: str | Path, client_layer: str | Path | bool = True, environ=None) -> RuleLayers:
    """The base at `path`, then the client's layer over it (`client_layer`: as `load_config`). An
    unreadable client layer: the base alone, said in the notes. Raises when the base cannot be read."""
    base = _read_layer(Path(path))
    # SEC2d (#1147): switched on (GLORFINDEL_LATERAL), the shipped ssh-brute-force in its variant — every
    # source; off, the base as read, the very object (glorfindel/lateral.py).
    base, notes = lateral.base_rules(base, path, environ)
    data = base
    layer_of: dict[str, str] = {}
    client_file = ""
    drifted: list[str] = []
    as_written: dict = {}
    if client_layer:
        cpath = client_rules_path() if client_layer is True else Path(client_layer)
        try:
            client = _read_layer(cpath, notes)
        except Exception as exc:
            client = {}
            notes.append(f"unreadable client layer ({cpath}): {exc} — using only the shipped base")
        if client:
            client_file = str(cpath)
            # WL1: a stale copy of a base rule set aside before the merge — the shipped rule loads.
            base_rules = {r["name"]: r for r in _named(base.get("rules"))}
            client, drifted, more = _drift(base_rules, client)
            notes += more
            # CAN2: a GUID from the watch's environment into the rules that declare it, or the
            # shipped rule in their place (`environ`: os.environ unless given).
            import os
            client, more = _env_guids(base_rules, client, os.environ if environ is None else environ, as_written)
            notes += more
            data, more, layer_of = merge_layers(base, client)
            notes += more
    return RuleLayers(base=base, merged=data, layer_of=layer_of, notes=notes,
                      client_file=client_file, drifted=drifted, as_written=as_written)


def _as_written(as_written: dict, item: dict) -> str:
    """The query a client rule's layer wrote, before CAN2's GUIDs (`RuleLayers.as_written`) — '' unless the rule
    loaded is that very entry, the one the GUIDs went into (DET1d, seventh round: by the entry's identity, never by
    its name and its text — another entry of that name, its GUID written in, gets nothing)."""
    written, entry = as_written.get(item.get("name"), ("", None))
    return written if entry is item else ""


def load_config(path: str | Path, glorfindel_cfg=None, client_layer: str | Path | bool = True,
                environ=None, *, dedicated_backends_known: bool = True) -> DetectionConfig:
    """Load detection configuration from YAML: the shipped base at `path`, then the
    client's layer over it (P1, `client_rules_path()`; `client_layer=False`: the base
    alone; a path: that file as the client's layer).

    glorfindel_cfg (GlorfindelConfig | None): when provided, monitoring backend
    workspace_id and endpoint are resolved from it — detection_rules.yaml only
    needs backend names, not connection details (single source of truth).

    When the operator's config could not be read, dedicated_backends_known=False
    reports an unresolved dedicated binding as unknown during local review.

    Supports two formats:
    - New (recommended): assets + rules sections, backends from glorfindel_cfg.
    - Legacy: rules with workspace_id and resource_id inline.
      Backward-compatible so existing configs and tests continue to work.

    An unreadable client layer does not stop the base from loading: the error is logged
    and kept in the notes (the watch keeps detecting with the base rules).
    """
    if yaml is None:
        raise ImportError("PyYAML is required: pip install pyyaml")
    layers = rule_layers(path, client_layer, environ)
    base, data, layer_of, notes = layers.base, layers.merged, layers.layer_of, layers.notes
    client_file, drifted = layers.client_file, layers.drifted
    base_names = {r["name"] for r in _named(base.get("rules"))}
    base_on = {r["name"] for r in _named(base.get("rules")) if r.get("enabled", True)}
    # RDW1 (#994): each rule's ceiling — the shipped one of its name always holds, the client's layer
    # lowers it, never raises it (glorfindel/rule_ceiling.py).
    ceilings = rule_ceiling.of_rules(_named(base.get("rules")),
                                     [r for r in _named(data.get("rules")) if r.get("enabled", True)],
                                     layer_of, notes)
    # RTT1a (#1174): each rule's title — the client's own, or none; a shipped one unreadable said.
    titles = rule_title.of_rules(_named(base.get("rules")),
                                 [r for r in _named(data.get("rules")) if r.get("enabled", True)],
                                 layer_of, notes)
    if not data:
        _log_notes(notes)
        return DetectionConfig(backends=[], assets=[], rules=[], notes=notes, client_file=client_file)

    # ── Build backend lookup ──────────────────────────────────────────────────
    # glorfindel_cfg is the source of truth for connection details (workspace_id,
    # endpoint). YAML monitoring_backends (if present) supplement for legacy configs.
    backend_by_name: dict[str, MonitoringBackend] = {}
    if glorfindel_cfg:
        # TEN3: the dedicated backends too — bound only to the rules that name them (_resolve_backend_for_rule).
        for b in [*glorfindel_cfg.monitoring_backends, *(getattr(glorfindel_cfg, "dedicated_backends", None) or [])]:
            backend_by_name[b.name] = MonitoringBackend(
                name=b.name,
                type=b.type,
                workspace_id=b.workspace_id,
                endpoint=b.endpoint,
            )
    for b in data.get("monitoring_backends", []):
        if b["name"] not in backend_by_name:
            backend_by_name[b["name"]] = MonitoringBackend(
                name=b["name"],
                type=b.get("type", "azure_monitor"),
                workspace_id=b.get("workspace_id", ""),
                endpoint=b.get("endpoint", ""),
            )
    backends = list(backend_by_name.values())

    # ── Parse assets ──────────────────────────────────────────────────────────
    assets: list[Asset] = []
    for a in data.get("assets", []):
        assets.append(Asset(
            name=a["name"],
            type=a.get("type", "azure_vm"),
            resource_id=a.get("resource_id", ""),
            monitoring_backends=a.get("monitoring_backends", []),
            vault_name=a.get("vault_name", ""),
            resource_group=a.get("resource_group", ""),
        ))

    asset_by_name = {a.name: a for a in assets}

    # ── Parse rules ───────────────────────────────────────────────────────────
    rules: list[DetectionRule] = []
    overrides: list[str] = []
    for item in data.get("rules", []):
        if not item.get("enabled", True):
            continue
        # SEC-A4 (V-04): a rule whose rows name no VM but by their host name — any layer.
        refused = routing_refusal(item.get("source", "azure_monitor"), item.get("query") or "")
        if refused:
            notes.append(f"Rule “{item['name']}” refused: {refused}")
            continue
        replaces_base = layer_of.get(item["name"]) == "client" and item["name"] in base_names
        if replaces_base:
            overrides.append(item["name"])
        if (layer_of.get(item["name"]) == "client" and str(item.get("ttp", "")).startswith("T1548")
                and not hands_on_emitter(item.get("query", ""))):
            # SEC13 (R-18): a privilege escalation is read on sudo's own line, its emitter included.
            notes.append(f"Rule “{item['name']}” ({item.get('ttp')}): its row omits `ProcessName` — "
                         "the row does not establish privilege escalation: an autonomous disruptive action "
                         "escalates, and a snapshot alone creates no card under the minimum action policy. Add "
                         "`ProcessName` to its `project` clause, as in `sudo-privilege-escalation`")
        interval_s = float(item.get("interval_s", 30))
        if not (math.isfinite(interval_s) and interval_s >= MIN_INTERVAL_S):
            notes.append(f"Rule “{item['name']}”: interval_s {item.get('interval_s')!r} below the "
                         f"minimum — polling every {MIN_INTERVAL_S:g} s")
            interval_s = MIN_INTERVAL_S

        rule_assets  = item.get("assets", [])
        rule_backends = item.get("monitoring_backends", [])

        # Detect auto-apply: no explicit assets → apply to all discovered assets
        auto_apply = not rule_assets or rule_assets in (["auto"], [rule_probation.PROBATION_ASSET])
        probation_only, probation_query = rule_probation.fields(
            item, notes, lambda q: routing_refusal(item.get("source", "azure_monitor"), q))

        # Which backend NAME does the rule reference (if any)?
        if rule_backends:
            primary_backend_name = rule_backends[0]
        elif item.get("monitoring_backend"):
            primary_backend_name = item["monitoring_backend"]
        else:
            primary_backend_name = ""

        rule_source = item.get("source", "azure_monitor")
        inline_ws = item.get("workspace_id", "")

        if not auto_apply and (backends or assets):
            # Explicit assets: resolve resource_id from graph; backend may come
            # from the asset if the rule didn't name one.
            primary_asset_name = rule_assets[0] if rule_assets else ""
            primary_asset = asset_by_name.get(primary_asset_name)
            resource_id = primary_asset.resource_id if primary_asset else item.get("resource_id", "")
            if not primary_backend_name and primary_asset and primary_asset.monitoring_backends:
                primary_backend_name = primary_asset.monitoring_backends[0]
        elif not auto_apply:
            # Legacy inline format
            resource_id = item.get("resource_id", "")
            primary_asset_name = ""
        else:
            # Auto-apply: resource_id filled at runtime per discovered asset
            resource_id = ""
            primary_asset_name = ""

        # Bind the rule to a config backend. An inline workspace_id (legacy) wins
        # and skips the config lookup; otherwise resolve against glorfindel-config
        # with a forgiving, LOUD fallback (never an empty workspace_id in silence).
        if inline_ws:
            workspace_id = inline_ws
            source = rule_source
            resolved_backend_name = primary_backend_name
        else:
            # An AzureActivity rule reads the azure_monitor workspace (AL1): its backend
            # type is not its source name.
            backend = _resolve_backend_for_rule(
                item["name"], primary_backend_name, backend_by_name, backends,
                backend_type_of(rule_source),
            )
            workspace_id = backend.workspace_id if backend else ""
            if backend is not None and backend_type_of(rule_source) == backend.type:
                source = rule_source
            else:
                source = backend.type if backend else rule_source
            # Asset matching (expand_for_discovered) keys off this name, so it must
            # be the RESOLVED backend's name — not a stale/typo'd reference.
            resolved_backend_name = backend.name if backend else primary_backend_name

        # A rule that couldn't resolve a workspace must not poll silently.
        rule_enabled = True
        missing_dedicated = not inline_ws and backend is None and dedicated.is_dedicated(primary_backend_name)
        if missing_dedicated and not dedicated_backends_known:
            notes.append(f"rule '{item['name']}': cannot assess dedicated backend '{primary_backend_name}' — "
                         "the operator's glorfindel-config.yaml is missing or unreadable")
            rule_enabled = False
        elif missing_dedicated:
            # TEN3: a dedicated backend absent — off, whatever its source, and said; never another workspace.
            notes.append(dedicated.missing_note(item["name"], primary_backend_name))
            rule_enabled = False
        if backend_type_of(source) == "azure_monitor" and not workspace_id:
            logger.warning(
                "detection rule '%s': no workspace_id resolved — rule disabled",
                item["name"],
            )
            rule_enabled = False

        if auto_apply and rule_enabled and inline_ws and not resolved_backend_name:
            # The inline form an approval wrote before P1: auto-apply on no backend — the
            # expansion finds no VM for it, the RulePoller drops every row naming one.
            note = (f"Rule “{item['name']}”: inline workspace without backend or assets — this rule "
                    "applies to no discovered VM. Bind it with `monitoring_backends: [<backend>]` and "
                    "`assets: [auto]`. `glorfindel migrate-rules` does this for rules approved before P1.")
            notes.append(note)

        # A control-plane log arrives late (AzureActivity: minutes, sometimes more than
        # ten): a shorter window drops the row before it is ingested (AL1).
        min_lookback = getattr(detector_class(source), "min_lookback_s", 0.0) or 0.0
        if rule_enabled and _query_lookback_s(item["query"]) < min_lookback:
            notes.append(
                f"Rule “{item['name']}” ({source}): window of "
                f"{int(_query_lookback_s(item['query']) // 60)} min is shorter than the source's "
                f"ingestion latency — late rows are missed "
                f"(use at least ago({int(min_lookback // 60)}m))")
        # Without its CorrelationId, an operation's identity is its time: two operations
        # at the same instant fold into one card, the second never seen (AL1).
        if rule_enabled and (is_control_plane_source(source) or "azureactivity" in item["query"].lower()) \
                and "correlationid" not in item["query"].lower():
            notes.append(
                f"Rule “{item['name']}” ({source}): the query does not project "
                f"CorrelationId — two operations with the same timestamp become one detection, "
                f"and the second is missed (project CorrelationId, OperationNameValue, _ResourceId)")
        # An identity finding's dedup key is its EventId (C2): without it, two findings at
        # the same instant fold into one card, the second never seen.
        if rule_enabled and is_identity_source(source) and "eventid" not in item["query"].lower():
            notes.append(
                f"Rule “{item['name']}” ({source}): the query does not project EventId — "
                f"two operations with the same timestamp become one detection, and the second "
                f"is missed (project EntraKind, EntraOperation, EventId)")
        # Entra's tables read by another source: none of its thresholds, none of its marks
        # (Glorfindel's identity). Its signals still carry `plane: identity` (`_signal`, from
        # the query itself, whatever it projects): decided by the code, without the model.
        if rule_enabled and not is_identity_source(source) and _reads_entra_table(item["query"]):
            notes.append(
                f"Rule “{item['name']}” ({source}): reads an Entra ID log without the "
                f"azure_entra source, so its thresholds and markers (Glorfindel identity) do not apply. "
                f"Use `source: azure_entra`")

        if auto_apply and _truncates_before_vm_filter(item["query"]):
            logger.warning(
                "detection rule '%s': `limit` / `take` / `top` runs on the server BEFORE the "
                "per-VM filter — with several VMs, a row from one VM hides the others "
                "(use `summarize arg_max(TimeGenerated, *) by Computer`)",
                item["name"],
            )

        rules.append(DetectionRule(
            name=item["name"],
            source=source,
            workspace_id=workspace_id,
            query=item["query"],
            ttp=item.get("ttp", ""),
            resource_id=resource_id,
            interval_s=interval_s,
            enabled=rule_enabled,
            description=item.get("description", ""),
            asset_name=primary_asset_name,
            monitoring_backend_name=resolved_backend_name,
            auto_apply=auto_apply,
            expected_latency_s=int(item.get("expected_latency_s", 0)),
            layer=layer_of.get(item["name"], "base"),
            replaces_base=replaces_base,
            ceiling=ceilings.get(item["name"]),
            title=titles.get(item["name"], ""),
            # DET1d: the text before CAN2's GUIDs, only for the very client entry that loaded (its query, as put in).
            query_as_written=_as_written(layers.as_written, item),
            probation_only=probation_only, probation_query=probation_query,
            late_s=arrival.late_of(item, notes, _query_lookback_s, probation_query),
        ))
        r = rules[-1]
        if r.enabled and r.auto_apply and dedicated.is_dedicated(r.monitoring_backend_name) \
                and RulePoller._plane(r) == "data":
            notes.append(dedicated.data_plane_note(r.name, r.monitoring_backend_name))

    loaded = {item["name"] for item in data.get("rules", []) if item.get("enabled", True)}
    disabled_base = sorted(base_on - loaded) if client_file else []

    notes += arrival.window_notes(rules, _query_lookback_s)      # ING2: selects on arrival over a window that does not fit
    _log_notes(notes)
    time_only = arrival.time_only(rules, _query_lookback_s, RulePoller._plane)
    _log_time_only(time_only)
    return DetectionConfig(backends=backends, assets=assets, rules=rules, time_only=time_only,
                           notes=notes, client_file=client_file, overrides=overrides,
                           disabled_base=disabled_base, drifted=drifted)


def load_rules(path: str | Path, glorfindel_cfg=None) -> list[DetectionRule]:
    """Return only the rules from a detection config file. Backward-compatible."""
    return load_config(path, glorfindel_cfg=glorfindel_cfg).rules


def pollable_rules(rules: list[DetectionRule]) -> list[DetectionRule]:
    """Rules that can actually query a backend (enabled + a resolved workspace_id)."""
    return [r for r in rules if r.enabled and r.workspace_id]


def detection_inert(rules: list[DetectionRule]) -> bool:
    """True if NO rule can poll — detection fires nothing.

    Happens when glorfindel-config.yaml has no monitoring backend (so every rule
    resolves to an empty workspace_id) or every rule is disabled. Honest signal >
    silence: callers (watch banner, /api/state) surface this so a deployment that
    detects nothing doesn't look healthy — a key defined-but-inert must shout, not
    fail quietly.

    TEN3: a rule of a dedicated backend does not count — the watch's own park unread (no backend of its own:
    no discovery, `watch/rules.py`) is inert, whatever another tenant's workspace reads."""
    return len(watch_pollable(rules)) == 0


def watch_pollable(rules: list[DetectionRule]) -> list[DetectionRule]:
    """TEN3: the rules that can poll, but a dedicated backend's (glorfindel/dedicated_backends.py)."""
    return [r for r in pollable_rules(rules) if not dedicated.is_dedicated(r.monitoring_backend_name)]


def inert_reason(rules: list[DetectionRule], backends: list) -> str:
    """GRD2 (#1365, review of Driver): why no rule can poll, for the console's card — what to fix. '' when one can.

    - ``no_backend``: glorfindel-config.yaml names no monitoring backend (`monitoring_backends`);
    - ``no_rule``: no rule loaded — each off in the file (`enabled: false`, or the layer's `disable`), or none;
    - ``no_rule_reaches_a_backend``: rules loaded, none with a workspace — the loader turned off each `azure_monitor`
      rule whose backend resolved none (`load_config`), so a rule loaded and off is never one the operator turned off.
    """
    if watch_pollable(rules):         # TEN3: a dedicated backend's rule alone never reads the watch's park
        return ""
    if not [b for b in backends if dedicated.candidate(b)]:      # TEN3: a dedicated one is not the watch's
        return "no_backend"
    return "no_rule" if not rules else "no_rule_reaches_a_backend"


# ── Status persistence ────────────────────────────────────────────────────────

def ran_fingerprint(rule, cfg=None) -> str:
    """DET1b (#1537): what ran under a rule's name, written with its state at each pass (`ran`) — the sha256 of
    its workspace, its query, its source and its targeting as `RulePoller._targets` reads it: `auto` and the
    backend it names, or the exact id of the one VM it is written for, and for an `auto` rule the patterns of
    `cfg`'s exceptions that set VMs aside from it. A rule replaced, moved to another workspace or retargeted
    under the same name never takes the state of the one before (`glorfindel rules reliability` reads it
    unknown until its own pass). Never raises: the parts serialized in ASCII (a lone surrogate escaped), so
    that the pass's state, its error first, is always written."""
    auto = bool(rule.auto_apply)
    aside = sorted(str(e.asset_pattern) for e in (getattr(cfg, "exceptions", None) or [])
                   if e.excludes_rule(rule.name)) if auto else []
    parts = [str(rule.workspace_id or ""), str(rule.query or ""), str(rule.source or ""), auto,
             str(rule.monitoring_backend_name or "") if auto else "", "" if auto else str(rule.resource_id or ""),
             aside]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode("ascii")).hexdigest()


def _load_status() -> dict:
    try:
        return json.loads(_STATUS_FILE.read_text()) if _STATUS_FILE.exists() else {}
    except Exception:
        return {}


def _save_status(status: dict) -> None:
    """Atomic write (tmp + rename): poll threads rewrite this file while the War Room
    and `rulepoller_recently_matched` read it — a reader used to catch it truncated
    mid-write and see no status at all (flaky test, possible in production)."""
    import os
    import tempfile
    _STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=_STATUS_FILE.parent, prefix=".rule_status.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(status, indent=2))
        os.replace(tmp, _STATUS_FILE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# Query window of a polled rule. The rule's own `ago()` decides what it looks at; the
# API timespan used to be `now - 2*interval_s` (60 s), which overrides the query's
# window: a row ingested more than ~84 s after its TimeGenerated was never seen. Run of
# 2026-10-05: Perf ingestion 89–109 s → `ransomware-disk-write` matched nothing.
_DEFAULT_LOOKBACK_S = 600.0
_INGESTION_MARGIN_S = 300.0
# KQL timespan literals: 10m, 30min, 2h, 2hours, 1d, 1.5days, 90s, 90sec… (third review:
# `ago(30min)` / `ago(2hours)` weren't recognised and fell back to 10 minutes).
_AGO_RE = re.compile(
    r"ago\(\s*(\d+(?:\.\d+)?)\s*(d|days?|h|hrs?|hours?|m|mins?|minutes?|s|secs?|seconds?|ms|milliseconds?)\s*\)",
    re.IGNORECASE)
_UNIT_S = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def _unit_seconds(unit: str) -> float:
    u = unit.lower()
    if u.startswith("ms") or u.startswith("milli"):
        return 0.001
    if u.startswith("min") or u == "m":
        return 60
    return _UNIT_S[u[0]]


def _query_lookback_s(query: str) -> float:
    """Longest `ago(...)` window in a KQL query (seconds); default 10 min."""
    # Comment lines don't count: `// was ago(1d)` must not widen the window.
    code = "\n".join(line.split("//", 1)[0] for line in (query or "").splitlines())
    spans = [float(n) * _unit_seconds(u) for n, u in _AGO_RE.findall(code)]
    return max(spans) if spans else _DEFAULT_LOOKBACK_S


_ENTRA_TABLE_RE = re.compile(
    r"\b(auditlogs|signinlogs|aadserviceprincipalsigninlogs|aadnoninteractiveusersigninlogs|"
    r"aadmanagedidentitysigninlogs)\b", re.IGNORECASE)


def _query_code(query: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in (query or "").splitlines())


def _reads_entra_table(query: str) -> bool:
    """The query reads one of Entra ID's tables (comments left out)."""
    return bool(_ENTRA_TABLE_RE.search(_query_code(query)))


_ACTIVITY_TABLE_RE = re.compile(r"\bazureactivity\b", re.IGNORECASE)


def _reads_activity_table(query: str) -> bool:
    """The query reads Azure's Activity Log (comments left out) — N-10, as `_reads_entra_table`
    for the identity plane: a rule of another source on AzureActivity is the control plane,
    whatever it projects."""
    return bool(_ACTIVITY_TABLE_RE.search(_query_code(query)))


def _looks_numeric(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def _dynamic_text(value: str) -> bool:
    """The JSON text of a ``dynamic`` column (`make_set`, `make_list`, `pack`…): an array or an object,
    as the SDK hands the column on (SLF1b). Read by `own_channel.json_of`: bounded, never raises — a
    text unread, or not JSON, is no such column (ROW1, #1002)."""
    return isinstance(own_channel.json_of(value), (list, dict))


def _row_identity(row: dict) -> str:
    """What makes a match "the same detection" across polls.

    A row with TimeGenerated is that event. An aggregated row (summarize … by Computer
    / SourceIP) has none, and its counts grow while the attack runs: its identity is
    its non-numeric columns (who, where) — the same attacker on the same VM is one
    detection for the length of the query window.

    ROW1 (#1002): what it gathers grows too. A ``dynamic`` column (`make_set(User)`…) arrives as
    its JSON text (SLF1b): it entered the identity, and each user more made a new card. A text that
    decodes to an array or an object is left out, as a Python list always was; the grouping keys
    (`by Computer, SourceIP`…, scalar texts) and every other text stay. The limit: a row is told
    apart only by its texts that are neither numeric nor JSON. A row grouped by numbers alone
    (`by EventID`, `by DestinationPort`) that gathers a set is `row:` and nothing more — every group
    of the rule shares one identity, one card per window —, and a key that is itself a JSON text
    (`by Props = tostring(pack(…))`, a log line written in JSON, `by Message`) is left out too. No
    shipped rule has one; the author of a rule that gathers knows its set is the first one sent: a
    `make_set(ProcessName) by Computer` whose malicious process appears later in the window makes no
    new card. An identity kept in rule_status.json before the update and still in its window is sent
    once more (at least once, as ADM1).
    """
    # An identity finding (Entra ID, C2) is its EventId — its CorrelationId and target, or
    # a service principal and an address: a line ingested late is the same one.
    if row.get("EntraOperation") and row.get("EventId"):
        return "entra:" + str(row["EventId"]).lower()
    # A control-plane operation (AzureActivity, AL1) is its correlation id, operation and
    # target: its Start, Accept and Success lines — and a line ingested late — are one.
    if row.get("OperationNameValue") and row.get("CorrelationId"):
        return "op:" + "|".join(str(row.get(k) or "").lower()
                                for k in ("CorrelationId", "OperationNameValue", "_ResourceId"))
    ts = row.get("TimeGenerated")
    if ts:
        # A log line is its instant and its text (ADM1): an intruder's sudo at the instant of
        # an expected one, ingested a poll later, was taken for it — set aside, no card, no
        # trace. A detection seen under the old identity is sent once more after the update
        # (at least once, never lost).
        msg = row.get("SyslogMessage")
        if isinstance(msg, str):
            return f"ts:{ts}|{hashlib.sha256(msg.encode('utf-8', 'replace')).hexdigest()[:16]}"
        # An audit event a rule gathered by its serial (VM3: no SyslogMessage of its own): its
        # instant and its event — two events of the same instant stay two.
        event = row.get("AuditEvent")
        if isinstance(event, str) and event:
            return f"ts:{ts}|ev:{event}"
        return f"ts:{ts}"
    keys = sorted(
        f"{k}={v}" for k, v in row.items()
        if isinstance(v, str) and v and not _looks_numeric(v) and not _dynamic_text(v)
    )
    return "row:" + "|".join(keys)


# Control plane (AL1): at most this many cards per rule and poll, each one operation; the
# operations beyond share one summary card that names each of them.
_CONTROL_PLANE_CARDS_PER_POLL = 5


def _grave(row: dict) -> bool:
    """A write on Glorfindel's own rules, or its identity outside what it does (AL1); a Run
    Command not attached to one of its drains (SID1, `GlorfindelRunCommand`: its reason); a write of
    identity's with no receipt of its own (IR1d, `UNRECEIPTED`: its reason)."""
    return (row.get("GlorfindelManaged") is True or row.get("GlorfindelIdentity") is True
            or bool(row.get(UNRECEIPTED))
            or bool(row.get("GlorfindelRunCommand")))


# CPT1 (#930): where a row of the Activity Log names who made the operation — its `Caller`, the
# ids the shipped rules draw from `Claims` (`CallerAppId`, `CallerObjectId`) — and, for a rule
# that projects it, `Claims` itself; where it names what the operation was on. CPT1b: the name a
# client's rule projects (`CallerName`, the column a summary keeps) names the caller too — a row
# that carries it is never lowered to incomplete telemetry while its card names it.
CALLER_COLUMNS = ("Caller", "CallerAppId", "CallerObjectId",
                  "CallerName")
# The claims that name the caller, by what they name (CPT1b: the long URIs of `upn` and `name` too,
# as the Activity Log writes them, and the short `name`): a name, the object id, the client
# application. Read on the prudent side: a claim that names someone keeps the card high.
_CLAIM_NAME = ("upn", "unique_name", "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn",
               "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name",
               "name")
_CLAIM_OID = ("oid", "http://schemas.microsoft.com/identity/claims/objectidentifier")
_CLAIM_APP = ("appid", "azp")
_CALLER_CLAIMS = (*_CLAIM_APP, *_CLAIM_OID, *_CLAIM_NAME)
RESOURCE_COLUMNS = ("_ResourceId", "ResourceId")


def _said(value) -> bool:
    return isinstance(value, (str, int, float)) and not isinstance(value, bool) and bool(str(value).strip())


def _claims(row: dict) -> dict:
    """The row's `Claims` (a rule that projects it, a client's), read; {} when absent or unread."""
    raw = row.get("Claims_d") or row.get("Claims")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else {}
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}


def _claims_name_someone(row: dict) -> bool:
    raw = _claims(row)
    return any(_said(raw.get(k)) for k in _CALLER_CLAIMS)


def claimed_caller(row: dict) -> dict:
    """Who `Claims` names as the caller (CPT1b), when the rule projects it — the name, the object
    id, the client application; "" for each it does not give. The same claims `names_no_one` reads:
    a row it says names someone is named on its card."""
    raw = _claims(row)

    def first(keys):
        return next((str(raw[k]).strip() for k in keys if _said(raw.get(k))), "")
    return {"name": first(_CLAIM_NAME), "oid": first(_CLAIM_OID), "app": first(_CLAIM_APP)}


def _text(value) -> str:
    return str(value).strip() if _said(value) else ""


def caller_columns(row: dict) -> dict:
    """The columns a card names the caller from (CPT1b), as the individual card reads them
    (`agent._caller_said`): `Caller`; a name — the `CallerName` a client's rule projects, else the
    one `Claims` gives (`CallerName`); the object id and the
    application id the rules project, else drawn from `Claims` (`CallerObjectId`, `CallerAppId`).
    What a summary card keeps of each of its operations: never `Caller` alone."""
    claimed = claimed_caller(row)
    return {"Caller": _text(row.get("Caller")),
            "CallerName": _text(row.get("CallerName")) or claimed["name"],
            "CallerObjectId": _text(row.get("CallerObjectId")) or claimed["oid"],
            "CallerAppId": _text(row.get("CallerAppId")) or claimed["app"]}


def operation_resource(row: dict) -> str:
    """What an operation of the Activity Log was on, as its card reads it: `_ResourceId`, else
    `ResourceId` (CPT1b: one reading, for the individual card and the summary's)."""
    return next((_text(row.get(c)) for c in RESOURCE_COLUMNS if _said(row.get(c))), "")


def names_no_one(row: dict) -> bool:
    """CPT1 (#930): an operation of the control plane whose row names neither its caller nor its
    resource — no `Caller`, no id drawn from `Claims`, no `Claims` that names one, no
    `_ResourceId` nor `ResourceId`; its lines name no caller either (`Callers`, AL1d: several
    callers on its lines is no missing telemetry). Its card says « télémétrie incomplète », of a
    lower severity than high, never approvable, never dropped: an operation of which the caller is
    unknown stays a fact to show. A grave row (a write on Glorfindel's rules, its identity, its Run
    Command — `_grave`) is never one of them: it stays critical. Nor a summary card (each of its
    operations names its own). A row that names one of the two keeps the card it had."""
    if not isinstance(row, dict) or not row.get("OperationNameValue") or row.get("OmittedOperations"):
        return False
    if _grave(row):
        return False
    try:
        if int(row.get("Callers") or 0) > 0:
            return False
    except (TypeError, ValueError):
        return False
    if any(_said(row.get(c)) for c in CALLER_COLUMNS) or _claims_name_someone(row):
        return False
    return not any(_said(row.get(c)) for c in RESOURCE_COLUMNS)


# CPT1c (#940): the columns of the shipped rules of the control plane that say what a row is — the
# operation, its correlation, who made it, what it was on, its group. A row that carries none of
# them is no operation read: the reply was out of the rule's schema (seen on Imladris, 16/11: a
# row of `TimeGenerated` alone, the text « Exceptions », and Glorfindel's two marks).
UNREADABLE_EXPECTED = ("OperationNameValue", "CorrelationId", "Caller", "CallerAppId",
                       "CallerObjectId", "_ResourceId", "ResourceGroup")
# Glorfindel's own marks (`activity.prepare_rows`): never what the reply carried.
_OWN_MARKS = ("GlorfindelManaged", "GlorfindelIdentity", "GlorfindelRunCommand")
# What the card keeps of the rows: the first few, each column's value cut — enough to read, never
# the whole reply.
_UNREADABLE_SHOWN = 5
_UNREADABLE_COLUMNS = 20
_UNREADABLE_VALUE = 80


def unreadable_reply(row: dict) -> bool:
    """CPT1c (#940): a row of the control plane that carries neither its operation
    (`OperationNameValue`, nor its `CorrelationId`) nor any column that names its caller (`Caller`,
    the ids drawn from `Claims`, a `Claims` that names one, `Callers`) or its resource (`_ResourceId`,
    `ResourceId`, `ResourceGroup`): a reply of the journal out of the rule's schema, no operation
    read. Its card says « réponse du journal illisible », of a lower severity than high, never
    approvable, never dropped — one per rule and poll, its rows counted (`unreadable_card`). A grave
    row (`_grave`) is never one of them: it stays critical. Nor a summary card of operations. A row
    of CPT1 (its operation, no caller nor resource) stays « télémétrie incomplète » (`names_no_one`).
    The card itself (`UnreadableRows`) is read as one too."""
    if not isinstance(row, dict) or row.get("OmittedOperations") or _grave(row):
        return False
    if any(_said(row.get(c)) for c in ("OperationNameValue", "CorrelationId", "ResourceGroup")):
        return False
    if any(_said(row.get(c)) for c in (*CALLER_COLUMNS, *RESOURCE_COLUMNS)) or _claims_name_someone(row):
        return False
    try:
        return int(row.get("Callers") or 0) <= 0
    except (TypeError, ValueError):     # a count unread is something of the schema: as before
        return False


def _shown(value) -> str | int | float | bool | None:
    """A value of the reply as the card keeps it: a number, a boolean or nothing as it is; a text cut;
    anything else by its type alone."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:_UNREADABLE_VALUE]
    return f"<{type(value).__name__}>"


def unreadable_card(rows: list[dict]) -> dict:
    """The one card of a poll's unreadable rows (CPT1c): how many (`UnreadableCount`) and what the
    first ones carried (`UnreadableRows`, their columns but Glorfindel's marks, each value cut)."""
    return {
        "GlorfindelManaged": False, "GlorfindelIdentity": False,
        "UnreadableCount": len(rows),
        "UnreadableRows": [
            {str(k)[:64]: _shown(v) for k, v in list(r.items())[:_UNREADABLE_COLUMNS] if k not in _OWN_MARKS}
            for r in rows[:_UNREADABLE_SHOWN]],
    }


def unreadable_counts(status: dict) -> dict:
    """CPT1c (#940): a rule's unreadable rows (a reply out of its schema), as its status holds them —
    the console and `status_snapshot` read them here: how many rows, how many cards, the last poll
    that read one."""
    ur = status.get("unreadable") if isinstance(status, dict) else None
    ur = ur if isinstance(ur, dict) else {}

    def n(k: str) -> int:
        v = ur.get(k)
        return v if type(v) is int and v >= 0 else 0
    return {"unreadable_rows": n("rows"), "unreadable_cards": n("cards"),
            "unreadable_last": str(ur.get("last") or "")}


def _control_plane_operations(rows: list[dict]) -> list[dict]:
    """One row per operation (its lines Start, Accept, Success share an identity: the
    latest is kept), the gravest first, then the newest."""
    by_op: dict[str, dict] = {}
    for r in rows:
        k = _row_identity(r)
        if k not in by_op or str(r.get("TimeGenerated") or "") > str(by_op[k].get("TimeGenerated") or ""):
            by_op[k] = r
    return sorted(by_op.values(), key=lambda r: (_grave(r), str(r.get("TimeGenerated") or "")),
                  reverse=True)


def _control_plane_summary(rest: list[dict]) -> dict:
    """The card of the operations past the cap: the gravest one's row, carrying the list
    of every one of them (`OmittedOperations`) and either mark if any has it."""
    return {
        **rest[0],
        "GlorfindelManaged": any(r.get("GlorfindelManaged") is True for r in rest),
        "GlorfindelIdentity": any(r.get("GlorfindelIdentity") is True for r in rest),
        "GlorfindelRunCommand": next((r["GlorfindelRunCommand"] for r in rest if r.get("GlorfindelRunCommand")), ""),
        "OmittedOperations": [
            {"TimeGenerated": r.get("TimeGenerated") or "",
             "OperationNameValue": r.get("OperationNameValue") or "",
             "ActivityStatusValue": r.get("ActivityStatusValue") or "",
             # CPT1b: who and what, read as the individual card reads them — `Caller` alone
             # said « ? » for a caller the rules name from `Claims`.
             **caller_columns(r),
             # WHO1: the call's address, for the card's `who` (one address when every operation gives it).
             "CallerIpAddress": _text(r.get("CallerIpAddress")),
             "_ResourceId": operation_resource(r),
             "GlorfindelManaged": r.get("GlorfindelManaged") is True,
             "GlorfindelIdentity": r.get("GlorfindelIdentity") is True,
             "GlorfindelRunCommand": r.get("GlorfindelRunCommand") or "",
             # An identity finding (C2): what its card would have said.
             **({"EntraOperation": r.get("EntraOperation") or "",
                 "ActorName": r.get("ActorName") or r.get("ActorId") or "",
                 "TargetName": r.get("TargetName") or "", "TargetId": r.get("TargetId") or ""}
                if r.get("EntraOperation") else {})}
            for r in rest],
    }


# Data sources (SEC2): at most this many cards per rule and poll too — the rows a log can
# be made to hold are not bounded, and each card is a model call. The gravest first; beyond,
# one card per VM names the rows left without their own (`OmittedRows`).
_DATA_CARDS_PER_POLL = 5
# The magnitude a data row is ranked by, in this order (the curated indicators).
_GRAVITY_COLUMNS = ("MaxWrite", "FailedAttempts", "PutBlobCount", "EgressBytes")


def _gravity(row: dict) -> float:
    for col in _GRAVITY_COLUMNS:
        try:
            return float(row[col])
        except (KeyError, TypeError, ValueError):
            continue
    return 0.0


# The rows a summary card carries, the gravest first; beyond, it gives their number.
_SUMMARY_ROWS_MAX = 50
# SEC-A2 (V-13): the signal that names the older events of a pass, beside its newest — a card
# without a decision of the model (glorfindel/decision_queue.py), never a call.
_SAME_PASS = ("même passe : la ligne la plus récente de cette règle sur cette VM est la détection "
              "que le modèle décide ; les autres lignes de la passe sont nommées sur cette carte")


def _data_summary(rest: list[dict]) -> dict:
    """The card of the data rows past the cap: the gravest one's row, carrying the gravest
    of them (`OmittedRows`, at most `_SUMMARY_ROWS_MAX`) and how many there are
    (`OmittedCount`) — none marked sent without being said or counted."""
    return {**rest[0], "OmittedCount": len(rest), "OmittedRows": [
        {k: (v[:300] if isinstance(v, str) else v) for k, v in r.items()
         if isinstance(v, (str, int, float, bool)) or v is None}
        for r in rest[:_SUMMARY_ROWS_MAX]]}


def _summary(rest: list[dict], parts: dict[int, list[dict]]) -> dict:
    """`_data_summary`, its rows as read kept by the summary's id (UND1): what the correlation read of each
    is carried beside the signal for its card (glorfindel/card_rows.py), never in it."""
    out = _data_summary(rest)
    parts[id(out)] = rest[:_SUMMARY_ROWS_MAX]
    return out


def rulepoller_recently_matched(ttp: str, within_s: float) -> bool:
    """Return True if a RulePoller rule for this TTP had a match within `within_s` seconds.

    Used by propose_detection_rule to suppress false-positive proposals when the
    RulePoller detected the attack but Annatar's feedback watcher timed out before
    finding the watch file.
    """
    from datetime import datetime, timezone

    status = _load_status()
    now = datetime.now(timezone.utc)
    for entry in status.values():
        if entry.get("ttp") != ttp:
            continue
        last_match = entry.get("last_match")
        if not last_match:
            continue
        try:
            age_s = (now - datetime.fromisoformat(last_match)).total_seconds()
            if 0 <= age_s <= within_s:
                return True
        except Exception:
            pass
    return False


# ── RulePoller ────────────────────────────────────────────────────────────────

_IP_OWNERS_TTL_S = 300.0


class IpOwners:
    """Private IP → VM resource id (lowercase), read from Azure at most once per
    _IP_OWNERS_TTL_S, for whoever reads it: the RulePoller and the watch's attack_started
    lines share one (SEC4c) — each line used to list every VM's interfaces again. An
    unreadable listing keeps the last one. Callable, like the source it wraps."""

    def __init__(self, source: Callable[[], dict]) -> None:
        self._source = source
        self._lock = threading.Lock()
        self._cache: tuple[float, dict] = (0.0, {})

    def __call__(self) -> dict:
        with self._lock:
            at, cached = self._cache
            if at and time.time() - at < _IP_OWNERS_TTL_S:
                return cached
            try:
                owners = {ip: str(rid).lower() for ip, rid in (self._source() or {}).items()}
            except Exception as exc:
                logger.warning("private IP map unreadable (%s) — keeping the last one", exc)
                owners = cached
            self._cache = (time.time(), owners)
            return owners


def shared_ip_owners(source: Callable[[], dict] | None) -> IpOwners | None:
    """`source` behind one IpOwners (itself when it is one already); None stays None."""
    if source is None or isinstance(source, IpOwners):
        return source
    return IpOwners(source)


# Columns naming the VM that MADE a call (not an attacker's address): a storage call's
# caller is the VM itself (T1041 exfiltration via its managed identity).
_VM_IP_COLUMNS = ("CallerIpAddress",)

# SEC-A4 (V-05): in the private IP map, the owner of an address held by a VM that forwards
# packets (a NIC with IP forwarding: a firewall, a hub's appliance that SNATs toward a private
# endpoint). The storage service sees the appliance's address, never the VM behind it: such an
# address names no VM — the call came from behind it, the source is in the appliance's logs.
APPLIANCE_PREFIX = "appliance:"


def appliance_owner(vm_id: str) -> str:
    """The map's value for an address of the VM `vm_id` when it forwards packets."""
    return APPLIANCE_PREFIX + str(vm_id)


def appliance_of(owner) -> str:
    """The appliance's VM id when `owner` (a value of the private IP map) marks one, else ''."""
    text = str(owner or "")
    return text[len(APPLIANCE_PREFIX):] if text.lower().startswith(APPLIANCE_PREFIX) else ""


def proven_keys(query: str) -> frozenset:
    """The routing keys a data-plane query's rows carry as Azure wrote them (SEC-A4, review R1):
    what the load proved (`rule_routing.routing_columns`) — the only keys a row of it is read by.
    A query that cannot be read proves none."""
    try:
        return rule_routing.routing_columns(query or "")
    except rule_routing.Unreadable:
        return frozenset()


def _proven_row(row: dict, keys: frozenset | None) -> dict:
    """The row without the routing columns its query does not prove (`keys`; None: the control
    plane, read as it is). `ResourceId` is never proven: on the data plane it is never read — a
    custom table fed from a VM (`_ResourceId` empty) would route by a value root writes."""
    if keys is None or not isinstance(row, dict):
        return row
    return {k: v for k, v in row.items() if k not in rule_routing.ROUTING_COLUMNS or k in keys}


def appliance_behind(row: dict, owners: Callable[[], dict] | None, keys: frozenset | None = None) -> str:
    """The appliance whose address made this row's call (SEC-A4, V-05): its VM id, '' when the
    row names its own VM (`_ResourceId`) or its caller is no appliance — read by the keys its
    query proves (`keys`, the data plane)."""
    row = _proven_row(row, keys)
    if not isinstance(row, dict) or _names_vm_resource(row):
        return ""
    ip = _caller_ip(row)
    return appliance_of(((owners() if owners else None) or {}).get(ip)) if ip else ""


# A VM's own id in a longer one: an extension, a Run Command, a role assignment scoped on
# the VM (AzureActivity, AL1) names the VM it concerns.
_VM_ID_RE = re.compile(r"^(.*?/providers/microsoft\.compute/virtualmachines/[^/]+)", re.IGNORECASE)


def _vm_id_of(resource_id: str) -> str:
    m = _VM_ID_RE.match(resource_id)
    return (m.group(1) if m else resource_id).lower()


def _names_vm_resource(row: dict) -> bool:
    """The row's own resource (`_ResourceId`) is a VM or one of its sub-resources."""
    if not isinstance(row, dict):
        return False
    rid = row.get("_ResourceId") or row.get("ResourceId")
    return isinstance(rid, str) and "/microsoft.compute/virtualmachines/" in rid.lower()


def _names_known_vm(row: dict, discovered: frozenset, auto: bool) -> bool:
    """The row's own resource is a VM the discovery knows (`discovered`: lowercase ids) — one
    excluded from the rule, or another backend's (AL3) —, or any VM for a rule bound to one asset
    by the operator (not `auto`)."""
    if not _names_vm_resource(row):
        return False
    return not auto or _vm_id_of(str(row.get("_ResourceId") or row.get("ResourceId"))) in discovered


def _short_id(resource_id: str) -> str:
    """A resource id's last segment (a VM's name), '' for none."""
    return str(resource_id or "").rstrip("/").split("/")[-1]


def _caller_ip(row: dict) -> str:
    for col in _VM_IP_COLUMNS:
        v = row.get(col)
        if isinstance(v, str) and v:
            # StorageBlobLogs writes "10.0.0.4:52114"; IPv6 isn't routed by this column.
            return v.rsplit(":", 1)[0] if v.count(":") == 1 else v
    return ""


class RowAttribution:
    """Which VM a detection row is about — the one reading of Glorfindel (the RulePoller's
    routing, and an attack_started's row, SEC4a). Over `targets` (resource_id, name):

      1. the resource it names, `_ResourceId` (or `ResourceId`) of a VM — a sub-resource
         (an extension, a Run Command, a role on the VM) brought back to its VM;
      2. else the address that made the call (`CallerIpAddress`, a storage call made FROM
         a VM — T1041), when it is a private IP of exactly one VM (`owners()`: IP → id) — and
         that VM forwards no packets: an appliance's address names no VM (SEC-A4, V-05).

    Never its `Computer` (SEC-A4, V-04): root on the VM chooses its host name, and a row
    routed by it made Glorfindel isolate or block in another VM's name. A rule whose rows carry
    neither key is refused at load (`routing_refusal`).

    `keys` (SEC-A4, review R1): the routing keys the rule's query proves (`proven_keys`) — a row
    of the data plane is read by those only: `_ResourceId` if proven, `CallerIpAddress` if proven,
    `ResourceId` never. None: the control plane and identities, read as they are (AL1c).

    `attribute(row)` → (named, target): named False when the row names no VM; target None
    when the VM it names is not among the targets."""

    def __init__(self, targets: list[tuple[str, str]], owners: Callable[[], dict] | None = None,
                 keys: frozenset | None = None):
        self._owners = owners or (lambda: {})
        self.by_rid = {rid.lower(): (rid, name) for rid, name in targets}
        self.keys = keys

    def attribute(self, row: dict) -> tuple[bool, tuple | None]:
        row = _proven_row(row, self.keys)
        if not isinstance(row, dict):
            return False, None
        rid = row.get("_ResourceId") or row.get("ResourceId")
        if isinstance(rid, str) and "/microsoft.compute/virtualmachines/" in rid.lower():
            return True, self.by_rid.get(_vm_id_of(rid))
        ip = _caller_ip(row)
        owner = (self._owners() or {}).get(ip) if ip else None
        if owner and not appliance_of(owner):
            return True, self.by_rid.get(str(owner).lower())
        return False, None

    def appliance(self, row: dict) -> str:
        """The appliance whose address made this row's call, '' when none (SEC-A4, V-05)."""
        return appliance_behind(row, self._owners, self.keys)


class RulePoller:
    """Polls detection rules continuously and dispatches detection signals.

    One query per rule and per cycle (third review, L13). It used to be one thread per
    (rule, VM), each running the same unfiltered query and keeping its own rows
    client-side: the query volume grew with the number of VMs (~8·N per 30 s for five
    rules, Log Analytics throttles around 20–25 VMs), a `limit` hid the other VMs,
    and a row naming no VM was dispatched once per VM. Now each cycle's rows are
    routed: to the VM the row names (`_ResourceId`; never `Computer`, SEC-A4), or whose private
    IP made the call (`CallerIpAddress` — T1041; an appliance's address names none, SEC-A4), and a
    row that can't be attributed is dispatched once, flagged `unattributed`.
    """

    # Every poller alive, so the tests can stop their threads before the redirected
    # status file is put back: one outlived its test and wrote the operator's real
    # ~/.glorfindel/rule_status.json (sixth review, S5).
    _live: "weakref.WeakSet[RulePoller]" = weakref.WeakSet()

    def __init__(
        self,
        rules: list[DetectionRule],
        dispatch: Callable[[dict], None],
        dry_run: bool = False,
        ip_owners: Callable[[], dict] | None = None,
        topology=None,
        role_names=None,
        channel: Callable[[], "own_channel.Channel | None"] | None = None,
        exercise: Callable[[], "tuple[own_channel.Channel | None, str]"] | None = None,
        runs_dir=None,
    ) -> None:
        RulePoller._live.add(self)
        # IR1d r1: the watch's runs/ (`glorfindel watch <runs>`), where identity's receipts are read — never the
        # working directory's (None: runs/ under it, as before).
        self._runs_dir = runs_dir
        # SLF1 (#929): the watch's own return channel, set aside from the exfiltration rule —
        # read at each pass (glorfindel/own_channel.py); the one `glorfindel watch` registers.
        self._channel = channel or own_channel.current
        # SLF2 (#1010): Orodruin's exercise channel and its identity, (channel, problem); the one
        # `glorfindel watch` registers from its environment.
        self._exercise = exercise or own_channel.current_exercise
        self._rules = rules
        # DOS2 (#1042): the queries this poller runs, by rule — the debug line's fingerprint of the query
        # that fired, never the rules on disk since (glorfindel/cycle_line.py). Never a cost to the poller.
        try:
            from glorfindel import cycle_line
            cycle_line.note_polled(rules)
        except Exception:
            logger.warning("DOS2: the fingerprints of the polled rules not noted", exc_info=True)
        self._dispatch = dispatch
        self._dry_run = dry_run
        self._stop = threading.Event()
        self._threads: dict[str, threading.Thread] = {}
        self._status: dict = _load_status()
        self._lock = threading.Lock()
        self._registry = None
        self._cfg = None
        # private IP → VM resource id (lowercase), read from Azure, cached — the watch
        # hands the IpOwners its attack_started lines read too (SEC4c).
        self._ip_owners = shared_ip_owners(ip_owners)
        # AL1c (#597): what a card of the control plane is filed on — the VMs an NSG covers, a
        # disk's VM, a snapshot's source (glorfindel/card_target.Topology, read on Azure, cached).
        self._topology = topology
        # CPW1 (#2024): a custom role's name, read on Azure and cached (glorfindel/card_wrote.RoleNames) — None: not
        # read (a dry run), the card says so.
        self._role_names = role_names
        self._detectors: dict[str, object] = {}
        # Dedup state: self._status[rule]["dispatched"][target] = {row identity: epoch}
        # — persisted, so a restart doesn't dispatch (and act on) a detection still
        # inside the query window a second time.

    # ── lifecycle ──

    def expand_for_discovered(self, registry, glorfindel_cfg=None) -> None:
        """Auto-apply rules: one poll thread per RULE, routing rows to the assets the
        registry holds at each cycle (a VM discovered later is covered at once, an
        evicted one is no longer). Idempotent — called every minute by the watch."""
        self._registry = registry
        self._cfg = glorfindel_cfg
        for rule in self._rules:
            if rule.auto_apply and rule.enabled:
                self._start_thread(rule)

    def start(self) -> None:
        for rule in self._rules:
            if rule.auto_apply or not rule.enabled:
                continue  # auto_apply starts with the registry; disabled rules don't poll
            self._start_thread(rule)

    def _start_thread(self, rule: DetectionRule) -> None:
        key = f"rule-{rule.name}"
        t = self._threads.get(key)
        if t is not None and t.is_alive():
            return
        t = threading.Thread(target=self._loop, args=(rule,), daemon=True, name=key)
        self._threads[key] = t
        t.start()

    def stop(self, join_s: float = 0.0) -> None:
        self._stop.set()
        for t in list(self._threads.values()):
            if join_s and t.is_alive() and t is not threading.current_thread():
                t.join(join_s)

    def _loop(self, rule: DetectionRule) -> None:
        while not self._stop.is_set():
            try:
                for variant in rule_probation.variants(rule):     # LEV4 (§6.2): its probation variant
                    self.poll_once(variant)
            except Exception as exc:  # the rule's thread never dies of one poll (review, AUD1)
                logger.exception("detection rule '%s': poll failed — retried in %ss", rule.name, rule.interval_s)
                self._say_error(rule, f"poll failed: {type(exc).__name__}: {exc}")
            self._stop.wait(rule.interval_s)

    def _ran(self, rule: DetectionRule) -> str:
        """`ran` for this pass (DET1b): the fingerprint of what ran, over the exceptions this poller holds; a
        dry run's marked as such — it dispatches nothing, and is never taken for the watch's pass."""
        return ("dry_run:" if self._dry_run else "") + ran_fingerprint(rule, self._cfg)

    def _say_error(self, rule: DetectionRule, error: str) -> None:
        """A poll's fault, written where the console and `glorfindel rules` read it."""
        try:
            with self._lock:
                st = self._status.setdefault(rule.name, {})
                st["last_poll"], st["ran"] = datetime.now(timezone.utc).isoformat(), self._ran(rule)
                st["last_error"] = error[:500]
                _save_status(self._status)
        except Exception:
            logger.exception("detection rule '%s': its error not written", rule.name)

    def status_snapshot(self) -> list[dict]:
        with self._lock:
            out = []
            for rule in self._rules:
                s = self._status.get(rule.name, {})
                out.append({
                    "name": rule.name,
                    "ttp": rule.ttp,
                    "source": rule.source,
                    "workspace_id": rule.workspace_id,
                    "resource_id": rule.resource_id,
                    "asset_name": rule.asset_name,
                    "monitoring_backend_name": rule.monitoring_backend_name,
                    "interval_s": rule.interval_s,
                    "description": rule.description,
                    "last_poll": s.get("last_poll", ""),
                    "last_match": s.get("last_match", ""),
                    "last_error": s.get("last_error", ""),
                    "match_count": s.get("match_count", 0),
                    **expected_counts(s),
                    **own_channel_counts(s),
                    **exercise_channel_counts(s),
                    **msi_certificate_counts(s),
                    **executor_receipts_counts(s),    # IR1d: identity's writes judged against its receipts
                    **lateral.origin_counts(s),          # SEC2d: the detections from an expected origin set aside
                    **unreadable_counts(s),
                    **({"auditd": s["auditd"]} if isinstance(s.get("auditd"), dict) else {}),
                    **corroboration.counts_of(s),        # SEC-A3b: the lines judged, and how
                })
            return out

    # ── one cycle ──

    def _targets(self, rule: DetectionRule) -> list[tuple[str, str]]:
        """(resource_id, name) of the assets this rule watches right now."""
        if not rule.auto_apply:
            return [(rule.resource_id, rule.asset_name or rule.resource_id.rstrip("/").split("/")[-1])] \
                if rule.resource_id else []
        if self._registry is None:
            return []
        out = []
        for a in self._registry.for_backend(rule.monitoring_backend_name):
            if not a.resource_id:
                continue
            if self._cfg is not None and self._cfg.is_excluded(a.name, rule.name):
                continue
            out.append((a.resource_id, a.name))
        return rule_probation.scoped(out, rule.probation_scope)

    def _owners(self) -> dict:
        return {} if self._ip_owners is None else self._ip_owners()

    def _discovered(self) -> frozenset:
        """Every VM the discovery knows, on any backend, excluded from a rule or not (lowercase
        ids, AL3). Unreadable: none — a row of the control plane is then kept, never dropped on
        an unknown."""
        try:
            assets = self._registry.all() if self._registry is not None else []
            return frozenset(str(a.resource_id).rstrip("/").lower() for a in assets if a.resource_id)
        except Exception as exc:
            logger.warning("discovery unreadable for the control plane's routing (%s) — no row dropped", exc)
            return frozenset()

    def _route(self, rule: DetectionRule, rows: list[dict],
               targets: list[tuple[str, str]]) -> dict[str, tuple]:
        """target key → ((resource_id, name) | None, rows). A row naming a VM this rule
        doesn't watch (excluded, another backend's) is dropped; one that names none is
        keyed "unattributed". Each row read by `attribute_row`.

        A row of the control plane or of an identity is about what it names (AL1c): dropped
        only when its own resource is a VM the discovery knows and this rule doesn't watch — one
        excluded from it, another backend's (AL1) —, never because the address that made the
        call is such a VM's (an NSG written from an excluded VM, or with no VM watched): that row
        stays, unattributed (third review, AL1c). Its own resource a VM the discovery does not
        know (another subscription, not yet discovered, evicted): kept too, unattributed, filed on
        its group — a Run Command on it was dropped unsaid (AL3); a rule bound to one asset drops
        it, as before."""
        control = self._plane(rule) != "data"
        # SEC-A4 (review R1): a row of the data plane read by the keys its query proves only.
        index = RowAttribution(targets, self._owners, keys=None if control else self._proven(rule))
        discovered = self._discovered() if control else frozenset()
        out: dict[str, tuple] = {}
        for row in rows:
            named, tgt = index.attribute(row)
            if named and tgt is None and (not control or _names_known_vm(row, discovered, rule.auto_apply)):
                continue
            key = tgt[0].lower() if tgt else "unattributed"
            out.setdefault(key, (tgt, []))[1].append(row)
        return out

    def _detector(self, rule: DetectionRule):
        d = self._detectors.get(rule.name)
        if d is None:
            d = self._detectors[rule.name] = detector_for(rule.source, workspace_id=rule.workspace_id)
        return d

    def _judge_expected(self, rule: DetectionRule, routed: dict[str, tuple]) -> dict[int, dict]:
        """ADM1 (#284): id(row) → journal entry, for each row an administrator's expected sudo.
        Here, in the poller, rather than in the query or in `investigate`: the query is the
        shipped text the operator reads and P1 keeps intact, and dropping rows on the server
        would leave nothing to count; `investigate` runs once a signal is dispatched, a graph
        cycle already open. Here no signal exists yet, the VM the row was routed to is known,
        and the model never sees the list. Judged BEFORE the poller's lock, which every rule
        shares: what a local user writes in a sudo line never holds the other rules. Only a rule
        of the sudo technique, a row a VM claims, a config that names accounts."""
        policy = getattr(self._cfg, "expected_sudo", None)
        judged: dict[int, dict] = {}
        for tgt, rows in routed.values():
            if rule.ttp != expected_sudo.SUDO_TTP or tgt is None or policy is None or not policy.admins:
                continue
            for r in rows:
                entry = expected_sudo.judge(r, tgt[1], policy)
                if entry is not None:
                    judged[id(r)] = entry
        return judged

    @staticmethod
    def _expected_split(rule: DetectionRule, rows: list[dict], judged: dict[int, dict],
                        now_iso: str) -> tuple[list[dict], int]:
        """(the rows that stay cards, how many were set aside). The ones set aside are journaled
        first: a journal that cannot be written sets nothing aside."""
        entries = [judged[id(r)] for r in rows if id(r) in judged]
        kept = [r for r in rows if id(r) not in judged]
        if entries and not expected_sudo.record(entries, rule.name, now_iso):
            return rows, 0
        return kept, len(entries)

    def poll_once(self, rule: DetectionRule) -> list[dict]:
        """One cycle of one rule: query once, route, dedup, dispatch. Returns the
        signals dispatched (or that would be, in dry-run)."""
        if rule.probation_scope == rule_probation.ONLY and not self._targets(rule):
            return []                   # LEV4 (§6.2): no VM in probation, no query
        now_iso = datetime.now(timezone.utc).isoformat()
        lookback = _query_lookback_s(rule.query)
        window = lookback + _INGESTION_MARGIN_S
        # DOS4 (#1138): the detection's query noted on its own budget, Log Analytics — noted only,
        # never asked: never refused nor delayed (glorfindel/read_budget.py).
        read_budget.note_detection()
        try:
            now_dt = datetime.now(timezone.utc)
            rows = self._detector(rule).run_query(
                rule.query, timespan=(now_dt - timedelta(seconds=window), now_dt + timedelta(minutes=1)))
        except Exception as exc:
            with self._lock:
                st = self._status.setdefault(rule.name, {})
                # TEN3: a dedicated workspace that fails is said unreadable, never « no match ».
                st["last_poll"], st["last_error"] = now_iso, dedicated.poll_error(rule, exc)
                st["ran"] = self._ran(rule)
                _save_status(self._status)
            corroboration_wait.Pass(rule.name, reads=False, dry_run=self._dry_run)    # SEC-A3c: deadlines turn
            return []

        targets = self._targets(rule)
        # The reading steps (AUD1, ADM1, COR1) never stop the pass: a fault in one is said
        # (`last_error`), and the pass goes on with the rows as read — nothing set aside that
        # was not read (review, AUD1: a forged line made the poll raise, and its thread die).
        faults: list[str] = []
        # SLF1 (#929): the watch's own return channel set aside — its identity, its container,
        # its objects —, before any routing; `BlobWriters` taken off every row, whatever.
        # ATT1 (#936): the shipped rule only, by its name and its query to the byte — never a rule of
        # the client's layer computing a wider `Known` under its name: its rows stay cards.
        channel = None
        nothing = {"writes": 0, "rows": 0, "unread": False, "unparsed": 0}
        exercise, exercise_config, shipped = None, "", False
        try:
            channel = self._channel()
            if own_channel.is_shipped(rule.query, rule.name):
                # SLF2: Orodruin's exercise channel, by its identity, its container, its account.
                shipped = True
                exercise, exercise_config = self._exercise()
                rows, own = own_channel.settle(rows, channel, exercise)
            else:
                rows, own = own_channel.strip(rows), nothing
        except Exception as exc:  # nothing set aside, the column taken off all the same
            rows, own = own_channel.strip(rows), nothing
            faults.append(f"own_channel: {type(exc).__name__}: {exc}")
        if own["writes"]:
            logger.info("detection rule '%s': %d write(s) set aside (%d row(s) left without a card) — %s",
                        rule.name, own["writes"], own["rows"], own_channel.REASON)
        if own.get("exercise_writes"):
            logger.info("detection rule '%s': %d write(s) of Orodruin set aside (%d row(s) left without a "
                        "card) — %s", rule.name, own["exercise_writes"], own.get("exercise_rows", 0),
                        own_channel.EXERCISE_REASON)
        if shipped and exercise_config and not self.__dict__.get("_exercise_config_said"):
            self._exercise_config_said = True   # said once by this watch; the status says it at each pass
            logger.warning("detection rule '%s': Orodruin's exercise channel %s — none of its writes set "
                           "aside, every row a card (SLF2)", rule.name,
                           {"unset": "declared, EREGION_ORODRUIN_PRINCIPAL_ID unset",
                            "malformed": "declared, EREGION_ORODRUIN_PRINCIPAL_ID is no object id",
                            }.get(exercise_config, "not read: EREGION_EXERCISE_CHANNEL unset or refused"))
        if own["unread"] and not self.__dict__.get("_own_unread_said"):
            self._own_unread_said = True       # said once by this watch; the status says it at each pass
            logger.warning("detection rule '%s': the return channel is configured but the watch's identity "
                           "could not be read — none of its writes set aside (SLF1)", rule.name)
        if own["unparsed"]:
            # SLF1b (#976): a BlobWriters column unreadable — nothing set aside of its rows, said.
            logger.warning("detection rule '%s': %d row(s) of the return channel's account with a %s "
                           "column unreadable — nothing set aside of them (SLF1b)",
                           rule.name, own["unparsed"], own_channel.WRITERS)
        # MID1 (#981): what the rule's adapter sets aside before any routing — for Entra ID, the
        # certificate Azure puts on a managed identity it creates, by the tenant's principal's id
        # (glorfindel/providers/azure/entra_msi.py). The shipped rule only, its query to the byte.
        msi = None
        try:
            cls = detector_class(rule.source)
            if cls is not None and shipped_query(rule.name, rule.query):
                rows, msi = cls.set_aside(rule.name, rows)
        except Exception as exc:  # nothing set aside: every row stays a card
            msi = None
            faults.append(f"set_aside: {type(exc).__name__}: {exc}")
        if msi and msi["rows"]:
            logger.info("detection rule '%s': %d row(s) set aside, no card — %s",
                        rule.name, msi["rows"], msi["reason"])
        if msi and msi["config"] and not self.__dict__.get("_aside_config_said"):
            self._aside_config_said = True     # said once by this watch; the status says it at each pass
            log = logger.warning if msi["config"] == "malformed" else logger.info
            log("detection rule '%s': EREGION_ENTRA_MSI_ACTOR_ID %s — nothing set aside, every row a card "
                "(MID1)", rule.name, "is no object id" if msi["config"] == "malformed" else "unset")
        # IR1d (#1651): a write of Entra ID under identity's, matched to its signed receipt — else it stays,
        # marked: a critical card, decided by the code (glorfindel/providers/azure/entra_receipts.py). In doubt,
        # the card: a fault here marks every row.
        writes = None
        try:
            judge = getattr(detector_class(rule.source), "judge_writes", None)
            if judge is not None:
                with self._lock:
                    was = (self._status.get(rule.name) or {}).get(RECEIPTS_STATUS) or {}
                    was = was if isinstance(was, dict) else {}
                    bound, seen = dict(was.get("bound") or {}), dict(was.get("seen") or {})
                rows, writes = judge(rule.name, rows, bound=bound, seen=seen, row_identity=_row_identity,
                                     now=datetime.now(timezone.utc), root=self.__dict__.get("_runs_dir"))
        except Exception as exc:
            rows = [{**r, UNRECEIPTED: f"the receipts could not be judged ({type(exc).__name__})"} for r in rows]
            faults.append(f"judge_writes: {type(exc).__name__}: {exc}")
        if writes and writes["cards"]:     # counted once, said once: a row is read again at each pass
            logger.warning("detection rule '%s': %d write(s) of identity with no receipt of its own — critical "
                           "card(s) (IR1d)", rule.name, writes["cards"])
        if writes and (writes["config"] or writes["key"]) and not self.__dict__.get("_receipts_config_said"):
            self._receipts_config_said = True   # said once by this watch; the status says it at each pass
            logger.warning("detection rule '%s': %s — every write of identity a critical card (IR1d)", rule.name,
                           f"EREGION_IDENTITY_EXECUTOR_CLIENT_ID {writes['config']}" if writes["config"]
                           else f"EREGION_IDENTITY_KEY {writes['key']}")
        # AUD1 (#408): auditd's execs of a human login as root, read before any signal and
        # outside the lock — a command of ADM1's sensitive list stays, the rest is no card.
        policy = getattr(self._cfg, "expected_sudo", None)
        audit_n = dict.fromkeys(auditd.COUNTS, 0)
        # Every rule of the technique, but the ones auditd.EXEMPT_RULES names (VM3, #548: the
        # shell-from-a-world-writable-path rule, whose rows are not of the human-root form).
        if auditd.reads(rule.name, rule.ttp):
            try:
                rows, audit_n = auditd.settle(rule.ttp, rows, getattr(policy, "sensitive_commands", None) or ())
            except Exception as exc:  # the audit reading: every row stays a card
                faults.append(f"auditd: {type(exc).__name__}: {exc}")
        if failed := auditd.said_failed(audit_n):     # AUD2: launches that failed, no card — one line a pass
            logger.info("detection rule '%s': %s", rule.name, failed)
        # ING2: the query's own hours, off each row before anything reads it — kept beside, by row.
        rows, times = arrival.split(rows)
        # A card of the control plane or of an identity is filed on what it names (AL1c): no
        # VM watched is no reason to leave it unsaid.
        routed = self._route(rule, rows, targets) if targets or self._plane(rule) != "data" else {}
        try:
            judged = self._judge_expected(rule, routed)      # ADM1, outside the lock
        except Exception as exc:  # the expected sudo: none set aside
            judged = {}
            faults.append(f"expected_sudo: {type(exc).__name__}: {exc}")
        try:
            aside_ids = lateral.origin_rows(rows, self._cfg, rule.name)   # SEC2d: an expected origin, outside the lock
        except Exception as exc:  # judged nowhere: every row stays a card
            aside_ids = set()
            faults.append(f"expected_origins: {type(exc).__name__}: {exc}")
        with self._lock:
            seen = {i for v in self._status.get(rule.name, {}).get("dispatched", {}).values()
                    if isinstance(v, dict) for i in v}
        checked: set[int] = set()        # UND1: the rows whose logins were read, none from their address
        try:
            corr = correlation.settle(rule.ttp, routed, judged, self._detector(rule).run_query, seen,
                                      _row_identity, window, checked=checked, timing=times)   # COR1, outside the lock too
        except Exception as exc:  # the correlation: a root shell pending stays a card
            for k in [k for k, e in judged.items() if "origins" in e]:
                del judged[k]
            corr = {}
            faults.append(f"correlation: {type(exc).__name__}: {exc}")
        for fault in faults:
            logger.warning("detection rule '%s': %s — the pass goes on, the rows as read", rule.name, fault)
        signals: list[dict] = []
        sent_ids: dict[str, list[str]] = {}
        parts: dict[int, list[dict]] = {}      # UND1: a summary's rows, as read, for its card
        with self._lock:
            dispatched = self._status.setdefault(rule.name, {}).setdefault("dispatched", {})
            # ING2: an aggregated row stays known for what the rule selects, an event for what it reads.
            now = time.time()
            for key in list(dispatched):
                seen = dispatched[key]
                if isinstance(seen, dict) and "id" in seen and "at" in seen:   # old shape
                    seen = {seen["id"]: seen["at"]}
                dispatched[key] = {i: at for i, at in (seen or {}).items()
                                   if float(at) >= now - arrival.kept_s(i, window, rule.late_s)}
            plan = []
            # The control plane (AL1) and identities (C2): one card per operation.
            control = is_control_plane_source(rule.source) or is_identity_source(rule.source)
            budget = _CONTROL_PLANE_CARDS_PER_POLL
            data_budget = _DATA_CARDS_PER_POLL
            expected_n = origin_n = confirmed_n = aside_n = 0
            # CPT1c (#940): a rule of the control plane (its source, or its query on AzureActivity)
            # whose reply carries rows out of its schema — no operation, no caller, no resource:
            # one card per rule and poll says so, with their number, whatever key they were routed
            # to. Never a high card that names no one, never one card per row, never dropped.
            guard = self._plane(rule) == "control"
            unreadable: list[dict] = []
            unreadable_ids: dict[str, list[str]] = {}
            for key, (tgt, krows) in routed.items():
                seen = dispatched.get(key, {})
                new = [r for r in krows if _row_identity(r) not in seen]
                if guard:
                    bad = [r for r in new if unreadable_reply(r)]
                    if bad:
                        unreadable += bad
                        unreadable_ids[key] = [_row_identity(r) for r in bad]
                        new = [r for r in new if not unreadable_reply(r)]
                if not new:
                    continue
                if control:
                    # Control plane (AL1): each operation is its own card — two NSG rules
                    # changed in one minute are two findings, never one. Capped per poll;
                    # beyond, one summary card names every operation left without its
                    # own: no row is marked sent without a card.
                    ops = _control_plane_operations(new)
                    send, budget = ops[:budget], max(0, budget - len(ops))
                    rest = ops[len(send):]
                    if rest:
                        send.append(_control_plane_summary(rest))
                    plan.append((key, tgt, send, []))
                    sent_ids[key] = [_row_identity(r) for r in new]
                    continue
                sent_ids[key] = [_row_identity(r) for r in new]
                # The administrators' expected sudo (ADM1): set aside here, before any
                # signal — journaled and counted, never in the prompt.
                kept, aside = self._expected_split(rule, new, judged, now_iso)
                expected_n += aside
                if aside:
                    origin_n += sum(judged[id(r)].get("via") == "origin" for r in new if id(r) in judged)
                    confirmed_n += sum(bool(judged[id(r)].get("proof")) for r in new if id(r) in judged)
                # SEC2d: a detection from an expected origin, set aside before any signal — counted, said.
                aside_n += sum(id(r) in aside_ids for r in kept)
                kept = [r for r in kept if id(r) not in aside_ids]
                if not kept:
                    continue
                # Event rows (TimeGenerated) are one incident per cycle: the newest is
                # sent. Aggregated rows (one per attacker, per account…) each count.
                events = [r for r in kept if r.get("TimeGenerated")]
                send = [r for r in kept if not r.get("TimeGenerated")]
                extra: list[dict] = []
                if events and auditd.reads(rule.name, rule.ttp):
                    # AUD1: the newest exec, naming the others of this VM in its card.
                    send.append(auditd.fold(events))
                elif events:
                    ordered = sorted(events, key=lambda r: str(r["TimeGenerated"]), reverse=True)
                    send.append(ordered[0])
                    # SEC-A2 (V-13): the others were marked sent unsaid — a decoy line written
                    # just after the real one hid it. Now one more signal of this VM names them
                    # (`_SAME_PASS`), for a card without a decision of the model: never seen by
                    # the model, which sees the newest as before (glorfindel/decision_queue.py).
                    others = ordered[1:]
                    if others:
                        extra.append(others[0] if len(others) == 1 else _summary(others, parts))
                # Capped per rule and poll (SEC2), as the control plane: the gravest rows
                # first; the rest of this VM's in one card that names each of them.
                send.sort(key=lambda r: (r.get("Correlation") == correlation.COMPROMISED, _gravity(r)), reverse=True)
                rest = send[data_budget:]
                send = send[:data_budget]
                data_budget = max(0, data_budget - len(send))
                if len(rest) == 1:
                    send.append(rest[0])
                elif rest:
                    send.append(_summary(rest, parts))
                plan.append((key, tgt, send, extra))
            if unreadable:
                plan.append(("unreadable", None, [unreadable_card(unreadable)], []))
                for key, ids in unreadable_ids.items():
                    sent_ids[key] = sent_ids.get(key, []) + ids

        if aside_n:
            logger.info("detection rule '%s': %d detection(s) from an expected origin set aside, no card "
                        "(network_zones.expected_origins, SEC2d)", rule.name, aside_n)
        # SEC-A3b (#1391): the corroboration, outside the lock — each line its verdict, carried beside its
        # signal, never in it (glorfindel/corroboration.py). Never raises: a fault makes its lines unknown.
        # SEC-A3c (#1399): the lines awaiting their proof, read again in the same read per VM (at most each minute).
        waits = corroboration_wait.Pass(rule.name, reads=self._plane(rule) == "data", dry_run=self._dry_run)
        verdicts, corro_n = corroboration.settle(rule.name, rule.ttp, rule.query, plan + waits.plan, window,
                                                 self._detector(rule).run_query, self._cfg,
                                                 data=self._plane(rule) == "data", windows=waits.windows)
        noted: list[tuple] = []      # ING2: the hours to keep beside the signals, written once all have left
        for key, tgt, send, extra in plan:
            for row, card_only in [(r, "") for r in send] + [(r, _SAME_PASS) for r in extra]:
                sig = self._signal(rule, row, tgt, targets, now_iso)
                if card_only:
                    sig["context"]["card_only"] = card_only
                sig = corroboration.carry(sig, verdicts.get(id(row)))
                card_rows.carry(sig, card_rows.checks(parts.get(id(row), [row]), checked))   # UND1: its card's
                signals.append(sig)
                if not self._dry_run:
                    self._dispatch(sig)
                    noted.append((sig, row, arrival.of_parts(parts.get(id(row), [row]), times, correlation.instant)))
        # SEC-A3c: a proof arrived in time — one second signal per entry, the whole way again.
        for row, tgt, proof in waits.emit(verdicts, targets):
            sig = corroboration.carry(self._signal(rule, row, tgt, targets, now_iso), proof)
            signals.append(sig)
            if not self._dry_run:
                self._dispatch(sig)
                noted.append((sig, row, {}))
        if waits.fault:              # said, and where the console reads the rules; nothing sent on it
            logger.warning("detection rule '%s': %s — nothing sent on the wait", rule.name, waits.fault)
            faults.append(waits.fault)

        with self._lock:
            st = self._status.setdefault(rule.name, {})
            st["last_poll"], st["ran"] = now_iso, self._ran(rule)
            if faults:
                st["last_error"] = "; ".join(faults)[:500]
            else:
                st.pop("last_error", None)
            if signals:
                st["last_match"], st["ttp"] = now_iso, rule.ttp
                st["match_count"] = st.get("match_count", 0) + len(signals)
            if expected_n:
                # ADM1: the sudo set aside, counted where the console reads the rules.
                st["expected_sudo"] = {"count": expected_counts(st)["expected_count"] + expected_n,
                                       "last": now_iso, "origin_count": expected_counts(st)["origin_count"] + origin_n,
                                       "origin_confirmed": expected_counts(st)["origin_confirmed"] + confirmed_n}
            if any(corr.values()):
                st["correlation"] = correlation.add_counts(st.get("correlation"), corr, now_iso)
            if corro_n:
                # SEC-A3b: what the corroboration judged, counted where the console reads the rules.
                st["corroboration"] = corroboration.add_counts(st.get("corroboration"), corro_n, now_iso)
            if aside_n:
                st["expected_origins"] = lateral.add_count(st.get("expected_origins"), aside_n, now_iso)
            if own["writes"] or own["unread"] or own["unparsed"]:
                # SLF1: the watch's own writes set aside, counted where the console reads the rules;
                # its identity not read, said (nothing set aside). SLF1b: the rows whose BlobWriters
                # could not be read, counted beside them — kept across passes, like the writes.
                was = own_channel_counts(st)
                unparsed = was["own_channel_unparsed"] + own["unparsed"]
                st["own_channel"] = {
                    **({"unparsed": unparsed,
                        "unparsed_last": now_iso if own["unparsed"] else was["own_channel_unparsed_last"]}
                       if unparsed else {}),
                    "writes": was["own_channel_count"] + own["writes"],
                    "rows": was["own_channel_rows"] + own["rows"],
                    "last": now_iso if own["writes"] else was["own_channel_last"],
                    "reason": own_channel.REASON,
                    **({"container": channel.container} if channel is not None else {}),
                    **({"unread": now_iso} if own["unread"] else {}),
                }
            if exercise is not None or exercise_config or own.get("exercise_writes"):
                # SLF2: Orodruin's writes in its exercise channel set aside, counted across passes where
                # the console reads the rules; why nothing can be, said at each pass.
                was = exercise_channel_counts(st)
                st["exercise_channel"] = {
                    "writes": was["exercise_channel_count"] + own.get("exercise_writes", 0),
                    "rows": was["exercise_channel_rows"] + own.get("exercise_rows", 0),
                    "last": now_iso if own.get("exercise_writes") else was["exercise_channel_last"],
                    "reason": own_channel.EXERCISE_REASON,
                    **({"container": exercise.container} if exercise is not None else {}),
                    **({"config": exercise_config} if exercise_config else {}),
                }
            if msi is not None:
                # MID1: the managed identities' certificates set aside, counted across passes where the
                # console reads the rules; the id's problem said at each pass (nothing set aside then).
                was = msi_certificate_counts(st)
                st["msi_certificate"] = {
                    "rows": was["msi_certificate_count"] + msi["rows"],
                    "last": now_iso if msi["rows"] else was["msi_certificate_last"],
                    "reason": msi["reason"],
                    **({"config": msi["config"]} if msi["config"] else {}),
                }
            if writes is not None:
                # IR1d: identity's writes judged, counted across passes; the receipts bound, each to one write.
                was = executor_receipts_counts(st)
                seen = writes["matched"] + writes["cards"] + writes["aside"]
                st[RECEIPTS_STATUS] = {
                    "matched": was["executor_receipts_matched"] + writes["matched"],
                    "cards": was["executor_receipts_cards"] + writes["cards"],
                    "aside": was["executor_receipts_aside"] + writes["aside"],
                    "last": now_iso if seen else was["executor_receipts_last"],
                    "bound": writes["bound"], "seen": writes["seen"],
                    **({"config": writes["config"]} if writes["config"] else {}),
                    **({"key": writes["key"]} if writes["key"] else {}),
                }
            if unreadable:
                # CPT1c: the reply out of the rule's schema, said where the console reads the rules.
                was = unreadable_counts(st)
                st["unreadable"] = {"rows": was["unreadable_rows"] + len(unreadable),
                                    "cards": was["unreadable_cards"] + 1, "last": now_iso}
            if auditd.reads(rule.name, rule.ttp):
                # AUD1: what the rule's window holds at this poll — zero events says no line arrives.
                st["auditd"] = auditd.window(audit_n, now_iso)
            # Recorded AFTER the dispatch: a crash in between re-sends (at least once)
            # rather than losing a detection (third review, detail).
            dispatched = st.setdefault("dispatched", {})
            for key, ids in sent_ids.items():
                dispatched.setdefault(key, {}).update({i: time.time() for i in ids})
            _save_status(self._status)
        self._note_timing(rule, noted)
        return signals

    def _note_timing(self, rule: DetectionRule, noted: list[tuple]) -> None:
        """ING2: the hours of a pass's data-plane signals (glorfindel/signal_timing.py), last: the signals have left and
        their identities are saved, so a file held or full costs the measure alone. Its fault is said."""
        fault = signal_timing.record(rule.name, noted) if self._plane(rule) == "data" else ""
        if not fault:
            return
        logger.warning("detection rule '%s': %s — the signals were sent", rule.name, fault)
        with self._lock, contextlib.suppress(OSError):      # not saved: said by the log, and by the next pass that saves
            st = self._status.setdefault(rule.name, {})
            st["last_error"] = "; ".join(filter(None, [st.get("last_error"), fault]))[:500]
            _save_status(self._status)

    def _proven(self, rule: DetectionRule) -> frozenset:
        """The routing keys this rule's query proves (SEC-A4, review R1), read once per query."""
        cache = self.__dict__.setdefault("_proven_cache", {})
        if rule.query not in cache:
            cache[rule.query] = proven_keys(rule.query)
        return cache[rule.query]

    @staticmethod
    def _plane(rule: DetectionRule) -> str:
        """`data`, `control` or `identity`: the rule's source says it, and so does its query."""
        plane = plane_of(rule.source)
        # A rule of another source that reads one of Entra ID's tables (a client's, an
        # approved proposal — C2): its rows may name a user (a UPN) without any column that
        # says Entra (`summarize … by UserPrincipalName, IPAddress`). The query says so.
        if plane == "data" and _reads_entra_table(rule.query):
            plane = "identity"
        # The same for Azure's Activity Log (N-10): a rule of another source on AzureActivity
        # that projects no OperationNameValue (`project Caller, _ResourceId`) — the query says so.
        elif plane == "data" and _reads_activity_table(rule.query):
            plane = "control"
        return plane

    def _signal(self, rule: DetectionRule, row: dict, tgt, targets, now_iso: str) -> dict:
        # Control plane (AL1), identities (C2): detection only — `plane` is what `decide`
        # reads.
        plane = self._plane(rule)
        control = plane in ("control", "identity")
        target = None
        # SEC-A4 (V-05): the address that made the call is an appliance's (IP forwarding) — the
        # VM behind it is unknown here: never the appliance, never an action.
        appliance = appliance_behind(row, self._owners, None if control else self._proven(rule)) \
            if tgt is None else ""
        if control:
            # AL1c (#597): the card is filed on what the row names — the NSG and the VMs it
            # covers, the VM of a disk, a role's scope, the group, the identity —, never on a VM
            # it has nothing to do with (glorfindel/card_target.py).
            # Routed to no VM, though a VM's address made the call: a VM this rule does not
            # watch — said, never named (third review, AL1c).
            ip = _caller_ip(row) if tgt is None else ""
            unwatched = bool(ip and (self._owners() or {}).get(ip)) and not appliance
            try:
                target = card_target.of_row(row, plane, tgt, targets, self._topology,
                                            caller_unwatched=unwatched,
                                            caller_appliance=_short_id(appliance))
            except Exception as exc:  # a card is never lost to its target: the plane, said
                logger.warning("detection rule '%s': target unreadable (%s)", rule.name, exc)
                target = card_target.control_plane_target(
                    limit=f"What the row is about could not be read ({type(exc).__name__}).")
        # The VM the row was routed to is its own only when the row names it (a role on the VM):
        # one found by the address that made the call is the caller (review, AL1c).
        named = tgt is not None and card_target.names_vm(row, tgt[0])
        if target is not None and (plane == "identity" or not named):
            # An identity's name is chosen by whoever registers it: its pseudo id, never its name.
            resource_id = target["id"]
            asset_name = target["id"] if target["kind"] == "identity" else target["name"]
            attribution = "unattributed"
        elif appliance:
            # SEC-A4 (V-05): anchored on the appliance when this rule watches it (what the
            # address names, said as such), else as any unattributed row; every action held
            # (`decide`'s attribution guard), a rule bound to one asset included.
            by_id = {rid.lower(): (rid, n) for rid, n in targets}
            resource_id, asset_name = by_id.get(appliance.lower()) or (
                targets[0] if not rule.auto_apply else sorted(targets, key=lambda t: t[1])[0])
            attribution = "unattributed"
        elif tgt is not None:
            resource_id, asset_name = tgt
            attribution = "asset"
        elif not rule.auto_apply:
            # A rule bound to one asset by the operator: its rows are that asset's.
            resource_id, asset_name = targets[0]
            attribution = "asset"
        else:
            # No VM named, none whose IP made the call: never a default target — even
            # with a single monitored VM (third review, L11). The card of the data plane is
            # anchored on one monitored VM; VM-targeted actions are held (a card of the control
            # plane or of an identity is filed on its target, above).
            resource_id, asset_name = sorted(targets, key=lambda t: t[1])[0]
            attribution = "unattributed"
        ts_compact = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        # CPW1 (#2024): what a role assignment or a NSG write wrote — display only: never the dedup (the row's
        # identity is read before), the severity, the mode nor the action.
        wrote = card_wrote.of_row(row, self._topology, self._role_names) if plane == "control" else None
        grave = control and _grave(row)
        # COR1: a brute force followed by a login from its address — an account compromised.
        grave = grave or row.get("Correlation") == correlation.COMPROMISED
        # CPT1 (#930): an operation whose row names neither its caller nor its resource — a card,
        # always, of a lower severity than high.
        unnamed = plane == "control" and not grave and names_no_one(row)
        # CPT1c (#940): a reply out of the rule's schema — no operation read, a card of a lower
        # severity than high too.
        unnamed = unnamed or (plane == "control" and not grave and unreadable_reply(row))
        signal = {
            "signal_id": f"rule-{rule.name}-{uuid.uuid4().hex[:8]}",
            "event": "detection",
            "ttp": rule.ttp,
            "severity": "critical" if grave else "high",
            "resource_id": resource_id,
            "resource_type": target["kind"] if target is not None else "vm",
            "provider": "azure",
            "timestamp": now_iso,
            "context": {
                "workspace_id": rule.workspace_id,
                "rule_name": rule.name,
                "asset_name": asset_name,
                # Synthetic run_id so store_cycle writes a debug JSONL and the War
                # Room can display the decision. watch-{rule}-{ts}: not an Annatar run.
                "run_id": f"watch-{rule.name}-{ts_compact}",
                "attribution": attribution,
                **({"candidates": sorted(n for _, n in targets)}
                   if attribution == "unattributed" and not control else {}),
                **({"attribution_via": "appliance", "appliance": _short_id(appliance)}
                   if appliance and not control else {}),
                **({"plane": plane} if control else {}),
                **({"target": target} if target is not None else {}),
                # CPW1 (#2024): what the operation wrote — a role assigned, a NSG's rules —, for the card only.
                **({"wrote": wrote} if wrote else {}),
                **({"probation_rule": True} if rule.probation_scope == rule_probation.ONLY else {}),   # LEV4
                # IR1ca: a card of a rule on a dedicated backend (the test tenant) says its tenant.
                **({"tenant": dedicated.card_tenant(rule)} if dedicated.card_tenant(rule) else {}),
            },
            "raw_signal": {
                "detection_source": rule.source,
                # CPW1: the bodies the two rules carry, read into `wrote` — never the row's (~8 k characters each).
                "first_result_row": card_wrote.without_bodies(row),
                "normalized_signal": normalize_row(row, ttp=rule.ttp),
            },
        }
        if unnamed:
            signal["severity"] = "medium"
        return signal
