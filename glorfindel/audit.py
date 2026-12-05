from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from glorfindel.dedicated_backends import is_dedicated

AuditStatus = Literal["ok", "warn", "fail", "skip"]


@dataclass
class AuditCheck:
    action: str       # remediation action this check covers
    name: str         # what was checked
    status: AuditStatus
    message: str
    fix: str = ""     # actionable CLI command to resolve the gap
    # Structured extras so the War Room doesn't have to parse `message`.
    # NSG check → {"nsg": "rg/name", "nsg_scope": "nic"|"subnet", "nsgs": [...]}; failed on a VM
    # without NSG (IPS2a) → {"nsgs": [...]} only: still a failure, never an NSG that reads.
    # Backup check → {"points": int, "protected": bool} (when available).
    data: dict = field(default_factory=dict)


@dataclass
class AuditResult:
    resource_id: str
    timestamp: str
    checks: list[AuditCheck] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return not any(c.status == "fail" for c in self.checks)

    def to_dict(self) -> dict:
        return {
            "resource_id": self.resource_id,
            "timestamp": self.timestamp,
            "ready": self.ready,
            "checks": [
                {
                    "action": c.action,
                    "name": c.name,
                    "status": c.status,
                    "message": c.message,
                    "fix": c.fix,
                    "data": c.data,
                }
                for c in self.checks
            ],
        }


def run(
    resource_id: str,
    connector,
    vault: str = "",
    vault_rg: str = "",
    staging_storage: str = "",
    workspace_id: str | None = None,
) -> AuditResult:
    """Check that Glorfindel can execute all remediation actions on this resource.

    vault_rg: the vault's own resource group (a central vault protects VMs across many
    RGs). Falls back to the VM's RG when empty (sandbox: vault and VM co-located).
    staging_storage: the SA where Azure stages recovered disks during a restore (see
    _check_restore_staging). Empty → surfaced as a readiness gap, not a live failure.

    Covers: NSG (isolate_vm, block_suspicious_ip), Azure Backup (restore_from_backup),
    and Compute (snapshot). Detects both IAM gaps and missing infrastructure.
    """
    result = AuditResult(
        resource_id=resource_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    if getattr(connector, "dry_run", False):
        result.checks = [
            AuditCheck("all", "dry-run", "skip",
                       "Audit skipped in dry-run — no Azure API calls made")
        ]
        return result

    # Read-only credentials: remediation actions cannot execute by design. The
    # checks below still run — they confirm READ access (needed for detection) —
    # but write capability is not verifiable without performing a write.
    # `is True` (not truthy): MagicMock connectors in tests have an auto-truthy
    # read_only attribute — only a real bool True should trigger this branch.
    if getattr(connector, "read_only", False) is True:
        result.checks.append(AuditCheck(
            action="all",
            name="Credentials",
            status="warn",
            message=(
                "Read-only credentials (GLORFINDEL_READ_ONLY) — Glorfindel detects "
                "and recommends but cannot execute remediation. Checks below confirm "
                "READ access only; write capability is not verifiable."
            ),
            fix="Use a service principal with write roles to enable autonomous actions.",
        ))

    # Run the three Azure checks concurrently. The RSV backup check
    # (recovery_points.list) is the slow leg (several seconds); running it in
    # parallel with the fast NSG/Compute checks means the whole result returns at
    # the speed of the slowest single check instead of their sum. Order is
    # preserved (NSG, backup, compute) — futures are read in submission order.
    from concurrent.futures import ThreadPoolExecutor

    # Import the Azure SDK once, on THIS thread, before spawning the 3 parallel
    # checks — otherwise their concurrent first-import of azure.core deadlocks the
    # import system (_ModuleLock) / yields a half-init module. No-op after the first
    # call. Covers the War Room API process too (it calls audit.run via to_thread).
    from glorfindel.actions import warm_up_azure_sdk
    warm_up_azure_sdk()

    jobs = [
        (_check_nsg, (resource_id, connector)),
        (_check_backup, (resource_id, connector, vault, vault_rg)),
        (_check_compute, (resource_id, connector)),
        (_check_permissions, (resource_id, connector)),
    ]
    ws = _workspace_id() if workspace_id is None else workspace_id
    if ws:
        jobs.append((_check_perf_sampling, (resource_id, ws)))
        jobs.append((_check_syslog, (resource_id, ws)))
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(fn, *args) for fn, args in jobs]
        for f in futures:
            out = f.result()
            # _check_nsg may return two checks (access + precedence).
            result.checks.extend(out if isinstance(out, list) else [out])
    if ws:
        # From what the two telemetry checks just read — no Azure call of its own.
        result.checks.append(_check_rule_coverage(resource_id, result.checks))
    _align_precedence(result.checks, resource_id)

    # Restore staging SA — pure config check (no Azure call), so it runs outside the pool.
    result.checks.append(_check_restore_staging(staging_storage))
    return result


# ── Per-action checks ──────────────────────────────────────────────────────────

def _workspace_id() -> str:
    """The Log Analytics workspace of the first azure_monitor backend in the config."""
    try:
        from glorfindel.config import load_glorfindel_config
        for b in load_glorfindel_config().monitoring_backends:
            if getattr(b, "workspace_id", ""):
                return b.workspace_id
    except Exception:
        pass
    return ""


_COARSE_STEP_S = 25

# The rows each telemetry check reads, before it is scoped to the VM by its resource id.
_PERF_ROWS = ("Perf | where TimeGenerated > ago(1h)"
              ' | where ObjectName == "Logical Disk" or ObjectName == "LogicalDisk"'
              ' | where CounterName == "Disk Write Bytes/sec"')
_SYSLOG_ROWS = "Syslog | where TimeGenerated > ago(1h)"


def _unattributed(detector, rows: str, name: str) -> int:
    """How many of `rows` carry the VM's name as their host name but no resource id (SEC-Ib).

    Hypothesis SI5 (SEC-I): some agents leave `_ResourceId` empty on Perf or Syslog. Such
    rows may be this VM's — or any host of the workspace named like it: they are never
    counted as the VM's, only told, so the operator looks at the agent rather than only at
    the DCR. A row under the name with another resource id is another VM, not counted.
    Unreadable → 0: the check stays « absent », its reason unsaid."""
    try:
        out = detector.run_query(f"{rows} | where isempty(_ResourceId) and Computer =~ {name}"
                                 " | summarize n = count()")
        return int((out[0].get("n") if out else 0) or 0)
    except Exception:
        return 0


def _absent(name: str, message: str, fix: str, unattributed: int, unit: str) -> AuditCheck:
    """The VM sends nothing under its resource id: absent — the rules route a row by its
    resource id only (SEC-A4), so for them this VM is blind, whatever its host name carries.
    Lines under its host name without a resource id are said, never taken for the VM's."""
    data: dict = {"present": False}
    if unattributed:
        data["unattributed"] = unattributed
        message += (f" {unattributed} {unit} carry this hostname with no resource ID "
                    "(`_ResourceId` is empty). The audit and the rules cannot attribute them to this VM. "
                    "They may come from its agent or another host with the same name in the workspace.")
        fix = (fix + " Verify that the VM agent populates `_ResourceId` (Azure Monitor Agent, "
               "VM associated with the DCR).")
    return AuditCheck("detection", name, "warn", message, fix, data=data)


def _query_scope(resource_id: str) -> tuple[str, str] | str:
    """(the resource id, the VM's name) as KQL literals, each checked for what it is
    (SEC4c) — or, when one is not, why the query is not run.

    A telemetry check says a VM present by its resource id only, never by its host name
    (SEC-Ib, #910, V-09): `Computer` is written by whichever host sends the line, and a
    host of the same workspace named like the VM made a blind VM look ready. The name
    serves only to say why a VM is absent (`_unattributed`), never that it is present."""
    from glorfindel import kql
    try:
        rid = kql.resource_id(resource_id)
        return kql.literal(rid), kql.literal(kql.name(rid.rstrip("/").split("/")[-1]))
    except kql.UnsafeValue as exc:
        return f"Query not run: {exc}."


def _check_perf_sampling(resource_id: str, workspace_id: str, detector=None) -> AuditCheck:
    """What the ransomware rule actually receives for this VM (third review, T6/L14).

    Read from the data, not the DCR: it also catches a DCR that doesn't collect the
    counter at all — the rule is then blind, without any error. At Azure's default
    60-s sampling the rule used to never fire; it now uses a coarse mode whose
    threshold is provisional."""
    name = "Disk write sampling"
    scope = _query_scope(resource_id)
    if isinstance(scope, str):
        return AuditCheck("detection", name, "warn", scope, data={"present": None})
    query = (
        _PERF_ROWS
        + f" | where _ResourceId =~ {scope[0]}"
        # The cadence is the smallest gap between two seconds that each carry ONE sample of
        # the series. A second with several is an agent batch: its first upload after a boot
        # sends them under one timestamp (measured, 15/10) — read as a 0-s step, it claimed
        # the fine mode. Gaps above the cadence are samples the agent skipped under load.
        " | summarize c = count() by InstanceName, s = bin(TimeGenerated, 1s)"
        " | order by InstanceName asc, s asc"
        " | extend gap = iff(prev(InstanceName) == InstanceName and c == 1 and prev(c) == 1,"
        " datetime_diff('second', s, prev(s)), long(null))"
        " | summarize n = sum(c), step = min(gap), gaps = countif(isnotnull(gap)) by InstanceName"
        " | order by n desc | take 1"
    )
    try:
        if detector is None:
            from glorfindel.detectors import detector_for
            detector = detector_for("azure_monitor", workspace_id=workspace_id)
        rows = detector.run_query(query)
    except Exception as e:
        return AuditCheck("detection", name, "warn", f"Sampling data unreadable ({str(e)[:160]}).",
                          data={"present": None})
    fix = r"Collect \LogicalDisk(*)\Disk Write Bytes/sec in the Perf DCR every 10 to 15 s."
    if not rows or int(rows[0].get("n") or 0) < 2:
        message = ("No “Disk Write Bytes/sec” samples in the past hour: ransomware detection is blind "
                   "for this VM (the DCR lacks the counter, or the VM is off).")
        return _absent(name, message, fix, _unattributed(detector, _PERF_ROWS, scope[1]), "samples")
    n = int(rows[0]["n"])
    if not int(rows[0].get("gaps") or 0) or rows[0].get("step") is None:
        return AuditCheck(
            "detection", name, "warn",
            f"Counter present, sampling interval not yet measurable: {n} samples, with fewer than two "
            "distinct timestamps (the agent's first upload after startup). Retry in a few minutes.",
            data={"present": True, "samples": n, "step_s": None})
    step = float(rows[0]["step"])
    data = {"present": True, "samples": n, "step_s": round(step)}
    if step <= _COARSE_STEP_S:
        return AuditCheck("detection", name, "ok",
                          f"Sampling every ~{step:.0f} s: ransomware rule in fine mode "
                          "(2 samples > 45 MB/s, calibrated on the bench).", data=data)
    return AuditCheck(
        "detection", name, "warn",
        f"Sampling every ~{step:.0f} s: ransomware rule in coarse mode (1 sample > 25 MB/s). "
        "The threshold is provisional and the margin is narrow. A brief attack or slow disk "
        "may stay below the threshold.", fix, data=data)


def _check_syslog(resource_id: str, workspace_id: str, detector=None) -> AuditCheck:
    """Does this VM send Syslog? Most shipped rules read it (brute force, sudo, account
    creation): without it they are blind for this VM, without any error (P4)."""
    name = "Syslog"
    scope = _query_scope(resource_id)
    if isinstance(scope, str):
        return AuditCheck("detection", name, "warn", scope, data={"present": None})
    query = (
        _SYSLOG_ROWS
        + f" | where _ResourceId =~ {scope[0]}"
        " | summarize n = count(), facilities = strcat_array(make_set(Facility, 12), ', ')"
    )
    try:
        if detector is None:
            from glorfindel.detectors import detector_for
            detector = detector_for("azure_monitor", workspace_id=workspace_id)
        rows = detector.run_query(query)
    except Exception as e:
        return AuditCheck("detection", name, "warn", f"Syslog unreadable ({str(e)[:160]}).",
                          data={"present": None})
    n = int((rows[0].get("n") if rows else 0) or 0)
    if not n:
        return _absent(
            name,
            "No Syslog rows in the past hour: Syslog rules are blind for this VM "
            "(Syslog DCR missing or VM powered off).",
            "Associate the VM with a Syslog DCR (at least the auth and authpriv facilities).",
            _unattributed(detector, _SYSLOG_ROWS, scope[1]), "rows")
    facilities = str(rows[0].get("facilities") or "")
    return AuditCheck("detection", name, "ok",
                      f"{n} Syslog rows in the past hour" + (f" ({facilities})" if facilities else "") + ".",
                      data={"present": True, "rows": n, "facilities": facilities})


# Tables a rule can read, in the order they are looked for in its query.
_RULE_TABLES = ("Perf", "Syslog", "StorageBlobLogs", "AzureActivity", "SigninLogs", "AuditLogs",
               "AADServicePrincipalSignInLogs", "Heartbeat")
# Tables whose rows the VM itself sends: a rule on them is blind if the VM sends none.
_VM_TELEMETRY = {"Perf": "perf", "Syslog": "syslog"}


def rule_table(query: str) -> str:
    """The table a detection rule reads: the first known table its query names."""
    found = [(m.start(), tbl) for tbl in _RULE_TABLES
             for m in [re.search(rf"\b{tbl}\b", query or "")] if m]
    return min(found)[1] if found else ""


def rule_coverage(rules, resource_id: str, telemetry: dict, status: dict, is_excluded=None) -> list[dict]:
    """What each rule that applies to this VM can see (P4).

    ``telemetry`` maps "perf"/"syslog" to True (the VM sends it), False (it doesn't) or
    None (unreadable). State per rule: ``covered`` · ``blind`` (its table gets nothing from
    this VM) · ``unknown`` · ``error`` (its last poll failed) · ``not_vm`` (its rows don't
    come from the VM — storage, identity) · ``excluded`` · ``disabled``."""
    vm = resource_id.rstrip("/").split("/")[-1]
    out = []
    for r in rules:
        if is_dedicated(getattr(r, "monitoring_backend_name", "")):
            continue        # TEN3: a rule of a dedicated backend watches none of the watch's VMs
        rid = getattr(r, "resource_id", "") or ""
        if not getattr(r, "auto_apply", False) and rid.lower() != resource_id.lower():
            continue
        table = rule_table(getattr(r, "query", ""))
        row = {"name": r.name, "ttp": getattr(r, "ttp", ""), "table": table}
        error = (status.get(r.name) or {}).get("last_error", "")
        if not getattr(r, "enabled", True):
            row["state"] = "disabled"
        # CFG2: an exclusion takes a VM out of the rules applied to every VM only — a rule written for
        # it still watches it (RulePoller._targets), never counted « exclue ».
        elif is_excluded is not None and getattr(r, "auto_apply", False) and is_excluded(vm, r.name):
            row["state"] = "excluded"
        elif error:
            row["state"], row["error"] = "error", str(error)[:200]
        elif table not in _VM_TELEMETRY:
            row["state"] = "not_vm"
        else:
            seen = telemetry.get(_VM_TELEMETRY[table])
            row["state"] = "covered" if seen is True else "blind" if seen is False else "unknown"
        out.append(row)
    return out


# Labels for a single rule and for multiple rules.
_COVERAGE_LABEL = {
    "covered": ("sees data", "see data"), "blind": ("blind", "blind"),
    "unknown": ("unknown", "unknown"), "error": ("in error", "in error"),
    "not_vm": ("outside VM", "outside VM"), "excluded": ("excluded", "excluded"),
    "disabled": ("disabled", "disabled"),
}


def _load_rules():
    """The detection rules, resolved against glorfindel-config.yaml, and that config (its exceptions)."""
    from glorfindel.config import load_glorfindel_config
    from glorfindel.detection_rules import load_config

    candidates = [Path("glorfindel/rules/azure/detection_rules.yaml"),
                  Path(__file__).parent / "rules" / "azure" / "detection_rules.yaml"]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        return [], None
    cfg = load_glorfindel_config()
    return load_config(path, glorfindel_cfg=cfg).rules, cfg


def _check_rule_coverage(resource_id: str, checks: list) -> AuditCheck:
    """The rules that cover this VM, and whether each one sees anything (P4)."""
    name = "Detection rules"
    by_name = {c.name: c for c in checks}
    telemetry = {"perf": (by_name.get("Disk write sampling") or AuditCheck("", "", "skip", "")).data.get("present"),
                 "syslog": (by_name.get("Syslog") or AuditCheck("", "", "skip", "")).data.get("present")}
    try:
        from glorfindel.detection_rules import _load_status
        rules, cfg = _load_rules()
        cov = rule_coverage(rules, resource_id, telemetry, _load_status(), getattr(cfg, "is_excluded", None))
    except Exception as e:
        return AuditCheck("detection", name, "warn", f"Rules unreadable ({str(e)[:160]}).")
    data = {"rules": cov}
    if not cov:
        return AuditCheck("detection", name, "warn", "No detection rules apply to this VM.",
                          data=data)
    counts: dict[str, int] = {}
    for r in cov:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    summary = ", ".join(f"{n} {_COVERAGE_LABEL[s][n > 1]}" for s, n in counts.items())
    weak = [r for r in cov if r["state"] in ("blind", "unknown", "error")]
    excluded = _excluded_said(cov, cfg, resource_id)
    if not weak and not excluded:
        return AuditCheck("detection", name, "ok", f"{len(cov)} rules: {summary}.", data=data)
    detail = "; ".join(f"{r['name']} ({r['table'] or '?'}) {_COVERAGE_LABEL[r['state']][0]}" for r in weak)
    fix = ("See “Disk write sampling” and “Syslog” above. The VM's DCR must collect the data its rules read."
           if weak else "Remove the exclusion from `exceptions[]` in `glorfindel-config.yaml`. "
           "The watch reads the change at its next pass (every minute), without a restart, "
           "the posture checks with it.")
    return AuditCheck("detection", name, "warn",
                      f"{len(cov)} rules: {summary}" + "".join(f" — {x}" for x in (detail, excluded) if x) + ".",
                      fix, data=data)


def _excluded_said(cov: list[dict], cfg, resource_id: str) -> str:
    """CFG2: the rules exceptions[] takes from this VM, why, and those written for it that still watch
    it — the audit line says it in yellow, never a green « exclue »."""
    gone = [r["name"] for r in cov if r["state"] == "excluded"]
    if not gone:
        return ""
    vm = resource_id.rstrip("/").split("/")[-1]
    reasons = [e.reason for e in getattr(cfg, "exceptions", None) or [] if e.matches(vm) and e.reason]
    why = " · ".join(f"“{r}”" for r in reasons) if reasons else "no reason given"
    return f"excluded by `exceptions[]` ({why}): {', '.join(gone)}"


def _check_permissions(resource_id: str, connector) -> AuditCheck | list:
    """Rights the isolation needs (JIT NSG swap, session drain, fallback rules), read
    from Azure's permissions API — nothing written. Read-only credentials → skipped
    (the observe-only regime is a choice, not a gap)."""
    if getattr(connector, "read_only", False) is True:
        return []
    res = connector.check_permissions(resource_id)
    if not isinstance(res, dict):
        return []
    name, action = "Isolation permissions", "isolate_vm, block_suspicious_ip"
    if not res.get("ok"):
        return AuditCheck(action, name, "warn",
                          f"Cannot verify permissions: {res.get('error', '?')}",
                          fix="Grant at least Reader on the resource group to read permissions.")
    from glorfindel.readiness import (SHARED_SAID, kept_for_restore, kept_said, remove_roles_fix, shared_pair,
                                      still_writes)
    pair, held = still_writes(res)
    kept = kept_for_restore(res)[1]
    if held:                # FS1d: a console or a bot that still writes, said — never a role to grant it
        return AuditCheck(action, name, "warn",
                          f"The {pair}'s own identity still writes — {', '.join(held)}. Since FS1d it only reads: "
                          "the watch runs its gestures, from the signed queue, with its own identity.",
                          fix=remove_roles_fix(pair), data={"held_writes": held, "kept_until_tot1": kept})
    if pair:
        return AuditCheck(action, name, "skip",
                          f"Not checked from the {pair}: its identity only reads (FS1d). The watch reads its own "
                          "rights — its audit at start, its readiness pass."
                          + (" " + kept_said(pair, kept) if kept else ""),
                          data={"kept_until_tot1": kept} if kept else {})
    check = _watch_permissions(action, name, res, connector)
    shared = shared_pair()
    if shared:              # FS1d (C2): the watch's identity, checked as the watch's — nothing to remove from it
        return [check, AuditCheck(action, f"Identity of the {shared}", "skip", SHARED_SAID.format(pair=shared))]
    return check


def _watch_permissions(action: str, name: str, res: dict, connector) -> AuditCheck:
    """The rights read under the watch's identity (its own process, or a service that shares it)."""
    missing = res.get("missing") or []
    if not missing:
        return AuditCheck(action, name, "ok",
                          "Permissions are present for the NSG swap, session drain and fallback rules.")
    by_scope: dict[str, list[str]] = {}
    for m in missing:
        by_scope.setdefault(m["scope"], []).append(m["action"])
    detail = "; ".join(f"{scope}: {', '.join(acts)}" for scope, acts in by_scope.items())
    from glorfindel.providers.interface import SESSION_DRAIN, capabilities_of
    drain = capabilities_of(connector).rights(SESSION_DRAIN)
    if drain and {m["action"] for m in missing} <= drain:
        # SEC11 (R-03): Run Command alone — given VM by VM, to the VMs Glorfindel defends. The isolation
        # holds without it; the sessions already open are not cut, and the card says so.
        return AuditCheck(
            action, name, "warn",
            f"Cannot drain sessions on this VM — {detail}. Isolation still works and existing sessions stay open.",
            fix=("Grant the “Eregion Glorfindel Session Drain” role (`infra/identities/glorfindel-session-drain.json`) "
                 "on this VM if Glorfindel defends it (`session_drain_vms` on Imladris). "
                 "See docs/operations.md, “Identités Azure”."),
            data={"missing_permissions": missing},
        )
    return AuditCheck(
        action, name, "fail",
        f"Missing permissions — {detail}",
        fix=("Grant the “Eregion Glorfindel Response” role (`infra/identities/glorfindel-response.json`) "
             "on the resource group. See docs/operations.md, “Identités Azure”."),
        data={"missing_permissions": missing},
    )


def _check_precedence(issues: list[dict]) -> AuditCheck | None:
    """ALLOW rules evaluated before Glorfindel's denies → isolate/block would be
    bypassed for the traffic they allow, while verification of rule PRESENCE passes.

    Found on the Celebrimbor bench (2026-10-05): allow-ssh at priority 100 on the subnet
    NSG kept SSH open on every isolated VM and let an SSH brute force through a block.
    """
    unreadable = sorted({i["nsg"] for i in issues if i.get("unreadable")})
    issues = [i for i in issues if not i.get("unreadable")]
    if not issues and not unreadable:
        return None
    if not issues:
        # An unreadable rule list is not "no allow before our deny".
        return AuditCheck(
            action="isolate_vm, block_suspicious_ip",
            name="NSG precedence",
            status="warn",
            message="Cannot verify precedence: rules unreadable on " + ", ".join(unreadable),
            fix="Check the `Microsoft.Network/networkSecurityGroups/securityRules/read` permission, "
                "then rerun the audit",
            data={"precedence": [], "precedence_unreadable": unreadable},
        )
    rules: dict[tuple[str, str], dict] = {}
    for i in issues:
        entry = rules.setdefault((i["nsg"], i["rule"]), {**i, "actions": set()})
        entry["actions"].add(i["action"])
    parts, fixes = [], []
    for (nsg, rule), info in rules.items():
        parts.append(
            f"`{rule}` (priority {info['priority']}, {info['direction']}, ports {info['ports']}) "
            f"on {nsg} → bypasses {', '.join(sorted(info['actions']))}"
        )
        rg, name = nsg.split("/", 1)
        fixes.append(f"az network nsg rule update -g {rg} --nsg-name {name} -n {rule} --priority 1000")
    message = "Allow rule(s) evaluated before Glorfindel's deny rules: " + "; ".join(parts)
    if unreadable:
        message += " (unverified because rules could not be read: " + ", ".join(unreadable) + ")"
    return AuditCheck(
        action="isolate_vm, block_suspicious_ip",
        name="NSG precedence",
        status="fail",
        message=message,
        fix="; ".join(fixes) + " — move the allow rules after Glorfindel's range (100–999)",
        data={"precedence": issues, "precedence_unreadable": unreadable},
    )

def _align_precedence(checks: list, resource_id: str = "") -> None:
    """Judge « NSG precedence » as the readiness gate does (seventh review, P2).

    The card showed ✗ NSG where the gate said ready: with the quarantine NSG available,
    an allow before Glorfindel's deny can't get in an isolation's way (the NIC carries our
    deny-all), and for a block it is a reserve — a real bypass only if it opens the attack's
    port. The gate never fails on precedence; neither does the card now. Same inputs as the
    gate: the quarantine setting and the isolation rights the permissions check found
    missing (the release's own rights aside); unreadable permissions count as none missing,
    as the gate does (it shows them as a reserve of their own)."""
    prec = next((c for c in checks if c.name == "NSG precedence" and c.status == "fail"), None)
    if prec is None:
        return
    from glorfindel.readiness import _quarantine_enabled, isolation_by_quarantine, quarantine_refusal

    perm = next((c for c in checks if c.name == "Isolation permissions"), None)
    missing = {m.get("action", "") for m in ((perm.data if perm else {}) or {}).get("missing_permissions") or []
               if m.get("used_by") != "release_isolation"}
    jit = isolation_by_quarantine(_quarantine_enabled(), missing,
                                  refused=bool(resource_id and quarantine_refusal(resource_id)))
    issues = prec.data.get("precedence") or []
    iso = sorted({i["rule"] for i in issues if i.get("action") == "isolate_vm"})
    blk = sorted({i["rule"] for i in issues if i.get("action") == "block_suspicious_ip"})
    reserves = []
    if iso and not jit:
        reserves.append("rule-based isolation bypassed: " + ", ".join(iso))
    if blk:
        reserves.append("IP block bypassed if the allow rule opens the attack port: " + ", ".join(blk))
    prec.data = {**prec.data, "isolation_by_quarantine": jit}
    note = (" Isolation uses the quarantine NSG, whose deny-all rule prevents these allow rules "
            "from bypassing it." if iso and jit else "")
    if not reserves:
        prec.status, prec.action = "ok", "isolate_vm"
        prec.message = prec.message + "." + note
        return
    prec.status = "warn"
    prec.action = ", ".join(a for a, rules in (("isolate_vm", iso and not jit), ("block_suspicious_ip", blk)) if rules)
    prec.message = "Reserve (as in readiness) — " + "; ".join(reserves) + ". " + prec.message + "." + note


def _check_nsg(resource_id: str, connector) -> AuditCheck:
    rg = _rg(resource_id)
    res = connector.check_nsg_access(resource_id)

    if res.get("ok"):
        nsg = res.get("nsg", "")
        rules = res.get("rules", "?")
        nsgs = res.get("nsgs", [])
        # Multi-NIC: a VM with several NICs has several NSGs. Surface them all so the
        # War Room shows full coverage at rest (data.nsg = primary, kept for back-compat).
        extra = f" (+{len(nsgs) - 1} more NIC)" if len(nsgs) > 1 else ""
        access = AuditCheck(
            action="isolate_vm, block_suspicious_ip",
            name="NSG access",
            status="ok",
            message=f"NSG {nsg} readable ({rules} rules){extra}",
            data={"nsg": nsg, "nsg_scope": res.get("scope", ""), "nsgs": nsgs},
        )
        precedence = _check_precedence(res.get("precedence") or [])
        return [access, precedence] if precedence else access

    err = res.get("error", "")[:120]
    # A NIC without NSG (IPS2a, #950): the check fails as before and carries the addresses read
    # (`nsgs`, that NIC `nsg_scope: "none"`) — never ok, never a transient warn nor an IAM fix,
    # whatever the NIC's name (`no_nsg`: the failure written by the reader, data or not). Those
    # data never say an NSG is readable.
    bare = res.get("nsgs") or []
    no_nsg = bool(res.get("no_nsg") or bare)
    if res.get("iam") and not no_nsg:
        return AuditCheck(
            action="isolate_vm, block_suspicious_ip",
            name="NSG access",
            status="fail",
            message=f"IAM: no permission on NSG — {err}",
            # A read failed: Reader is what it lacks (SEC7) — the response's writes are
            # checked apart (_check_permissions).
            fix=(
                f"az role assignment create --assignee $AZURE_CLIENT_ID "
                f"--role Reader "
                f"--scope /subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/{rg}"
            ),
        )
    if _is_transient_error(err) and not no_nsg:
        return _transient_check("isolate_vm, block_suspicious_ip", "NSG access", err)
    return AuditCheck(
        action="isolate_vm, block_suspicious_ip",
        name="NSG access",
        status="fail",
        message=f"NSG not found or VM has no NSG — {err}",
        fix=f"Attach an NSG to the VM's NIC in resource group {rg}",
        data={"nsgs": bare} if bare else {},
    )


def _check_backup(resource_id: str, connector, vault: str, vault_rg: str = "") -> AuditCheck:
    if not vault and not getattr(connector, "dry_run", False):
        from glorfindel.config import NO_VAULT_MSG
        return AuditCheck("restore_from_backup", "Backup vault", "fail",
                          "Cannot restore: " + NO_VAULT_MSG,
                          "Declare the vault in `action_backends` in `glorfindel-config.yaml`.")
    rg = _rg(resource_id)
    vm = resource_id.split("/")[-1]
    # az backup commands are scoped to the VAULT's resource group, not the VM's.
    vrg = vault_rg or rg
    res = connector.check_backup_points(resource_id, vault, vault_rg)

    if res.get("dry_run"):
        return AuditCheck("restore_from_backup", "Backup vault", "skip", "Skipped in dry-run")

    if res.get("not_backupable"):
        # VMSS instance (e.g. AKS node) — IaaS-VM backup doesn't apply. Not a gap.
        return AuditCheck(
            action="restore_from_backup", name="Backup vault", status="skip",
            message=f"{vm} is a VMSS instance (e.g. AKS node) — not an IaaS-VM backup item",
            data={"not_backupable": True},
        )

    if res.get("ok"):
        points = res.get("points", 0)
        age_h = res.get("latest_age_h", 0)
        status: AuditStatus = "ok" if age_h < 48 else "warn"
        return AuditCheck(
            action="restore_from_backup",
            name="Backup vault",
            status=status,
            message=f"Vault '{vault}': {points} point(s), latest {age_h}h ago",
            fix=(
                "" if status == "ok" else
                f"az backup protection backup-now -g {vrg} -v {vault} "
                f"-c {vm} -i {vm} --backup-management-type AzureIaasVM"
            ),
            data={"protected": True, "points": points, "latest_age_h": age_h},
        )

    err = res.get("error", "")[:120]
    if res.get("iam"):
        return AuditCheck(
            action="restore_from_backup",
            name="Backup vault",
            status="fail",
            message=f"IAM: no access to vault '{vault}' — {err}",
            # A read failed: Reader on the vault's group. The restore itself is never this
            # identity's to take (the audit runs in the watch): « Eregion Glorfindel Restore »
            # goes to the console's and the bot's principals only (SEC7).
            fix=(
                "az role assignment create --assignee $AZURE_CLIENT_ID --role Reader "
                f"--scope /subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/{vrg} "
                "— for restore, grant “Eregion Glorfindel Restore” only to the console and bot "
                "(docs/operations.md, “Identités Azure”)"
            ),
        )
    if _is_transient_error(err):
        return _transient_check("restore_from_backup", "Backup vault", err)
    if res.get("protected"):
        # Protected but no recovery point yet — restore not yet possible, but the VM
        # IS linked. Warn (not fail), and the fix is to trigger the first backup.
        return AuditCheck(
            action="restore_from_backup",
            name="Backup vault",
            status="warn",
            message=f"{vm} protected in '{vault}' but no recovery point yet (first backup pending)",
            fix=(
                f"az backup protection backup-now -g {vrg} -v {vault} "
                f"-c {vm} -i {vm} --backup-management-type AzureIaasVM"
            ),
            data={"protected": True, "points": 0},
        )
    return AuditCheck(
        action="restore_from_backup",
        name="Backup vault",
        status="fail",
        message=f"Backup not configured for {vm} in '{vault}' — {err}",
        fix=(
            f"az backup protection enable-for-vm -g {vrg} -v {vault} "
            f"--vm {vm} --policy-name DefaultPolicy"
        ),
        data={"protected": False, "points": 0},
    )


def _check_compute(resource_id: str, connector) -> AuditCheck:
    rg = _rg(resource_id)
    vm = resource_id.split("/")[-1]
    res = connector.check_compute_access(resource_id)

    if res.get("dry_run"):
        return AuditCheck("snapshot", "Compute access", "skip", "Skipped in dry-run")

    if res.get("ok"):
        disks = res.get("disks", [])
        return AuditCheck(
            action="snapshot",
            name="Compute access",
            status="ok",
            message=f"VM {vm}: {len(disks)} disk(s) — {', '.join(disks[:2])}",
        )

    err = res.get("error", "")[:120]
    if res.get("iam"):
        return AuditCheck(
            action="snapshot",
            name="Compute access",
            status="fail",
            message=f"IAM: no access to VM {vm} — {err}",
            fix=(
                f"az role assignment create --assignee $AZURE_CLIENT_ID "
                f"--role Reader "
                f"--scope /subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/{rg}"
            ),
        )
    if _is_transient_error(err):
        return _transient_check("snapshot", "Compute access", err)
    return AuditCheck(
        action="snapshot",
        name="Compute access",
        status="fail",
        message=f"VM {vm} not found in {rg} — {err}",
        fix=f"Verify the VM exists: az vm show -g {rg} -n {vm}",
    )


def _check_restore_staging(staging_storage: str) -> AuditCheck:
    """Restore readiness: is a staging storage account configured?

    Azure restores a VM by first writing the recovered disks to a throwaway storage
    account (not the vault's storage), then attaching them — required to restore from
    the immutable vault tier. Surfaced as a readiness gap at rest so the operator learns
    WHY it's needed *before* a ransomware incident, not mid-restore. Config-presence only
    (no Azure call) — verifying the SA exists/region is a follow-up.
    """
    if staging_storage:
        return AuditCheck(
            action="restore_from_backup",
            name="Restore staging",
            status="ok",
            message=f"staging account '{staging_storage}' configured",
            data={"staging_storage": staging_storage},
        )
    return AuditCheck(
        action="restore_from_backup",
        name="Restore staging",
        status="warn",
        message=(
            "No staging storage account — restore will stop. Azure needs a throwaway "
            "account to stage recovered disks when restoring from the immutable vault "
            "tier (not the vault's own storage). Detection/isolation are unaffected."
        ),
        fix=(
            "Set 'restore_staging_storage: <account>' on the azure_backup_vault backend "
            "in glorfindel-config.yaml (any Standard LRS account in the VM's region)."
        ),
        data={"staging_storage": ""},
    )


def _is_transient_error(err: str) -> bool:
    """True for an SDK/transport error (not a real IAM or config gap).

    A transient error must NOT be reported as "no NSG / not configured / not found"
    — that sends the operator chasing a phantom infra fix. Covers the lazy-import
    race and common transport failures.
    """
    markers = (
        "cannot import name", "_modulelock", "partially initialized",
        "connectionerror", "connection aborted", "timeout", "timed out",
        "temporarily unavailable", "service unavailable",
    )
    e = err.lower()
    return any(m in e for m in markers)


def _transient_check(action: str, name: str, err: str) -> AuditCheck:
    return AuditCheck(
        action=action,
        name=name,
        status="warn",
        message=f"Could not verify (transient SDK/transport error) — {err}",
        fix="Retry; if it persists, check the Azure SDK install and connectivity.",
    )


def _rg(resource_id: str) -> str:
    parts = resource_id.split("/")
    try:
        idx = next(i for i, p in enumerate(parts) if p.lower() == "resourcegroups")
        return parts[idx + 1]
    except StopIteration:
        return "?"
