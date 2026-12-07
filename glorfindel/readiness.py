"""Can Glorfindel act on this VM? The check behind the activation button (lot L6).

Before a VM leaves `human_only`, the operator sees one verdict and the reasons behind
it — computed from Azure, nothing written:

  ready       — the response will run as designed;
  reserve     — it will run, with a known limitation the operator must acknowledge;
  not_ready   — it cannot run (missing rights, read-only credentials).

Each reason has a stable `code`. Activation (api `/api/activate/<vm>`, `glorfindel
activate`) recomputes the verdict and refuses unless every reserve code it finds was
acknowledged by the caller: no VM is switched to autonomous response without its
reserves having been shown.

The gate (lot L6, second part). Activation covered one VM at a time, but a VM can also
become autonomous through the global default, a pattern in glorfindel-config.yaml or
`watch --mode`, including every VM created later. So the configured mode is only an
intention: a VM acts alone only once its readiness allows it.
  ready                      → autonomous, nothing to confirm;
  reserve, all acknowledged  → autonomous;
  reserve, some not          → held in human_only, one card asks for confirmation;
  not_ready, or not checked  → held in human_only.
The watch checks every VM whose configured mode is autonomous when it is discovered and
again at the posture cadence (`ReadinessTracker`). A reserve that appears after the
activation puts the VM back in human_only, with an alert. `decide` and the reassertion
read the effective mode (`effective_mode`), never the configured one.
"""
from __future__ import annotations

import contextlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from glorfindel.vm_command import group_and_name

log = logging.getLogger(__name__)

_STATE_FILE = Path.home() / ".glorfindel" / "readiness.json"

# Read errors, not limitations: on a VM that was autonomous, one is confirmed on the
# next pass before the VM is held (a throttled API must not flap the mode).
_INCONCLUSIVE = {"permissions_unknown", "nsg_unreadable"}
# Held without a card: read-only credentials (the watch already warns at start-up, one
# card per VM would bury the rest) and resources Glorfindel does not isolate.
_SILENT = {"read_only", "unsupported_asset"}

# The rights each response needs are the provider's (MC0): read from what its adapter
# declares (glorfindel/providers/<name>/capabilities.py), not written here.


def isolation_by_quarantine(quarantine_nsg: bool, missing_actions: set[str], refused: bool = False,
                            connector=None) -> bool:
    """Will an isolation go through the quarantine NSG (JIT)? Then no customer allow can get
    in its way: the NIC carries our deny-all. Not when the swap was refused at the last
    isolation (`refused`, S7), nor when the provider can't (its declared rights are
    missing, or it declares no quarantine). Shared with the audit (seventh review, P2)."""
    from glorfindel.providers.interface import NETWORK_QUARANTINE, capabilities_of
    return (bool(quarantine_nsg) and not refused
            and capabilities_of(connector).available(NETWORK_QUARANTINE, missing_actions))


def quarantine_refusal(resource_id: str) -> dict | None:
    """The refusal the last isolation of this VM met, if any (S7)."""
    rec = _raw(resource_id).get("quarantine_refused")
    return rec if isinstance(rec, dict) else None


def _reason(code: str, level: str, message: str, fix: str = "") -> dict:
    return {"code": code, "level": level, "message": message, "fix": fix}


# FS1d (#1598): the console and the bot only read — they deposit signed requests, the watch writes
# (docs/design/file-actions-signee.md). Their containers name their pair (GLORFINDEL_AZURE_PAIR, a
# constant of docker-compose.yml). The roles they held before: two to remove now, three kept while the
# restore executor is off (TOT1, EREGION_RESTORE_QUEUE; §13, Q-D) — without them the CLI they run does not restore
# (docs/operations.md, « Identités Azure », steps 3 and 4).
READER_PAIRS = ("console", "bot")
REMOVE_ROLES = ("Eregion Glorfindel Response", "Eregion Glorfindel Session Drain")
KEPT_ROLES = ("Eregion Glorfindel Restore", "Eregion Glorfindel Restore Neutralize",
              "Eregion Glorfindel Restore Staging")
# What those kept roles give among what check_permissions reads (``held``): Restore's deallocate and restore,
# and Run Command — Restore Neutralize's on a VM the restore defends, Session Drain's elsewhere: the rights
# API does not say which role gives an action, so a Run Command held is said apart, never as a write to remove.
RESTORE_ACTIONS = frozenset({
    "Microsoft.Compute/virtualMachines/deallocate/action",
    "Microsoft.RecoveryServices/Vaults/backupFabrics/protectionContainers/protectedItems/recoveryPoints/restore/action",
    "Microsoft.Compute/virtualMachines/runCommand/action",
})


def own_principal() -> bool:
    """FS1d (C2): does this process sign in under a principal of its own? Only with a complete pair in its
    environment — AZURE_CLIENT_ID, a secret or a certificate, AZURE_TENANT_ID —, which DefaultAzureCredential
    takes first (the rule `_restore_identity` reads, glorfindel/cli.py). Otherwise it goes down its chain: on
    Imladris the VM's managed identity, the watch's own (host.env sets no AZURE_CLIENT_*); on a workstation
    without the service's pair, whatever comes next — never the service's own principal."""
    import os

    def env(name: str) -> str:
        return os.environ.get(name, "").strip()
    secret = env("AZURE_CLIENT_SECRET") or env("AZURE_CLIENT_CERTIFICATE_PATH")
    return bool(env("AZURE_CLIENT_ID") and secret and env("AZURE_TENANT_ID"))


def _queued_pair() -> str:
    """« console » or « bot » when this process runs as that service; "" for the watch or a workstation's CLI.
    FS1e (#1599): whatever the queue — off (EREGION_ACTION_QUEUE=0), the service makes no gesture at all, it
    holds no direct call that would need a write."""
    import os
    pair = os.environ.get("GLORFINDEL_AZURE_PAIR", "").strip()
    return pair if pair in READER_PAIRS else ""


def reader_pair() -> str:
    """FS1d: « console » or « bot » when this process runs as that service under a principal of its own
    (`own_principal`) — an identity that should only read (FS1e: the queue off too, no direct call is left);
    "" otherwise: the watch, a workstation's CLI, or a service that shares the watch's identity (`shared_pair`):
    what it holds is the watch's."""
    pair = _queued_pair()
    return pair if pair and own_principal() else ""


def shared_pair() -> str:
    """FS1d (C2): « console » or « bot » when that service has no principal of its own — the
    VM's managed identity on Imladris, shared with the watch; nothing to remove from it (§13, Q-B, Q-C)."""
    pair = _queued_pair()
    return pair if pair and not own_principal() else ""


SHARED_SAID = ("The {pair} has no principal of its own: its identity is shared with the watch (the VM's managed "
               "identity on Imladris), and what it holds is the watch's. Separation pending (FS1d, "
               "docs/design/file-actions-signee.md §13): remove nothing from it.")


def _reader_held(perms) -> tuple[str, list[str]]:
    pair = reader_pair()
    if not pair or not isinstance(perms, dict) or not perms.get("ok"):
        return "", []
    return pair, list(perms.get("held") or [])


def still_writes(perms) -> tuple[str, list[str]]:
    """FS1d: (the reader service, the writes its identity still holds that are not the restore's), read from
    check_permissions (``held``); ("", []) for any other process, or when the read failed."""
    pair, held = _reader_held(perms)
    return pair, [a for a in held if a not in RESTORE_ACTIONS]


def kept_for_restore(perms) -> tuple[str, list[str]]:
    """FS1d (C3): (the reader service, the restore's rights its identity holds — kept while TOT1 is off)."""
    pair, held = _reader_held(perms)
    return pair, [a for a in held if a in RESTORE_ACTIONS]


def kept_said(pair: str, kept: list[str]) -> str:
    """FS1d (C3): what a reader keeps for the restore, said — information, never a role to remove yet."""
    return (f"The {pair}'s own identity keeps the restore's rights — " + ", ".join(kept) + ": "
            "“Eregion Glorfindel Restore” (deallocate, restore) and, on a VM the restore defends, "
            "“Eregion Glorfindel Restore Neutralize” (Run Command; on another VM, Run Command is "
            "“Eregion Glorfindel Session Drain”'s, to remove). Kept until the restore executor is turned on "
            "(TOT1, EREGION_RESTORE_QUEUE=1): it restores under its own pair, and they can go then.")


def removed_roles(pair: str) -> tuple[str, ...]:
    """FS1d (r2): the write roles this reader held before. The bot never held Session Drain — it isolates
    nothing (infra/glorfindel-host/main.tf, `session_drain_principals`: the console's) —, Response alone."""
    return REMOVE_ROLES if pair == "console" else tuple(r for r in REMOVE_ROLES if "Session Drain" not in r)


def remove_roles_fix(pair: str) -> str:
    """FS1d: what to do about a console or a bot that still writes — its write roles removed, never one granted,
    never a restore's role before the restore executor is turned on (TOT1)."""
    var = "EREGION_CONSOLE_AZURE_CLIENT_ID" if pair == "console" else "GLORFINDEL_BOT_AZURE_CLIENT_ID"
    roles = removed_roles(pair)
    them = "those roles" if len(roles) > 1 else "that role"
    return (f"Remove the {pair}'s write {'roles' if len(roles) > 1 else 'role'} ({', '.join(roles)}): "
            f'from a workstation, az role assignment list --assignee "${var}" --all, then az role assignment '
            f"delete --ids <id> for each assignment of {them}. {', '.join(KEPT_ROLES)} stay until the restore "
            "executor is turned "
            "on (TOT1, EREGION_RESTORE_QUEUE=1); besides them, only Reader (and Log Analytics Reader for the console) stays. If the watch "
            f"runs under this same principal, remove nothing: give the {pair} a pair of its own first. "
            "See docs/operations.md, “Identités Azure”.")


def provider_gaps(connector) -> list[dict]:
    """What the connector's adapter leaves to the provider interface's defaults (CTR5, Q9.1), each a
    reserve: the checks it does not verify (« not verifiable », never « ready ») and the hooks it does
    not follow (the pass that would use them does nothing, and nothing else says it). Azure leaves
    nothing: no reason."""
    from glorfindel.providers.interface import FOLLOWS, VERIFIES, capabilities_of, unprovided
    gaps = unprovided(connector)
    if not gaps["verifies"] and not gaps["follows"]:
        return []
    who = capabilities_of(connector).provider
    fix = "Implement them in the adapter (glorfindel/providers/<name>/), against glorfindel/providers/interface.py."
    out = []
    if gaps["verifies"]:
        out.append(_reason(
            "provider_unverified", "reserve",
            f"The “{who}” adapter does not verify: "
            + "; ".join(f"{VERIFIES[n]} (`{n}`)" for n in gaps["verifies"]) + ". Not verifiable, never ready.", fix))
    if gaps["follows"]:
        phrases: dict[str, list[str]] = {}
        for n in gaps["follows"]:
            phrases.setdefault(FOLLOWS[n], []).append(f"`{n}`")
        out.append(_reason(
            "provider_unfollowed", "reserve",
            f"The “{who}” adapter does not follow: "
            + "; ".join(f"{p} ({', '.join(ns)})" for p, ns in phrases.items())
            + ". Nothing is done for it on this VM.", fix))
    return out


def assess(resource_id: str, connector, quarantine_nsg: bool = True) -> dict:
    """Verdict + reasons for one VM. `quarantine_nsg`: the JIT isolation is enabled
    (glorfindel-config.yaml `isolation.quarantine_nsg`)."""
    reasons: list[dict] = []
    vm = resource_id.rstrip("/").split("/")[-1]

    # hold_for embeds not_ready messages in the escalation reason that cycle memory
    # returns to the model. Keep their wording until the model's translation lot.
    from glorfindel.actions import _is_backupable_vm
    if not _is_backupable_vm(resource_id):
        reasons.append(_reason(
            "unsupported_asset", "not_ready",
            "La réponse de Glorfindel vise les VM Azure : ce type de ressource (cluster AKS, "
            "instance de VMSS) n'est pas pris en charge.", ""))
        return _verdict(vm, reasons)

    from glorfindel.actions import _subscription_of
    target = _subscription_of(resource_id)
    mine = getattr(connector, "account_id", None)
    if isinstance(mine, str) and mine and target and target.lower() != mine.lower():
        reasons.append(_reason(
            "other_subscription", "not_ready",
            f"VM dans l'abonnement {target}, Glorfindel agit dans {mine} : toute action "
            "serait refusée.", "Use a Glorfindel instance configured for this subscription."))
        return _verdict(vm, reasons)

    if getattr(connector, "read_only", False) is True:
        reasons.append(_reason(
            "read_only", "not_ready",
            "Identifiants en lecture seule : Glorfindel peut détecter et recommander, pas agir.",
            "Use an identity with write permissions (see permissions below)."))
        return _verdict(vm, reasons)
    reasons += provider_gaps(connector)          # what its adapter leaves to the interface (CTR5)

    # A config that exists but can't be read stops every isolation (sixth review, S1):
    # not ready, said plainly, rather than a crash further down or a guessed default.
    from glorfindel.config import ConfigError, load_glorfindel_config
    try:
        load_glorfindel_config()
    except ConfigError as exc:
        reasons.append(_reason(
            "config_unreadable", "not_ready",
            f"glorfindel-config.yaml illisible ({str(exc)[:200]}) : Glorfindel refuse d'isoler "
            "plutôt que de deviner son groupe de quarantaine.",
            "Fix the file (for example, provide a list for `isolation.forensic_ports`)."))
        return _verdict(vm, reasons)

    # Rights, read from Azure's permissions API, against what the provider declares (MC0).
    from glorfindel.providers.interface import (
        NETWORK_QUARANTINE, NETWORK_RULES, SESSION_DRAIN, capabilities_of)
    caps = capabilities_of(connector)
    iso_rights, rule_rights = caps.rights(NETWORK_QUARANTINE), caps.rights(NETWORK_RULES)
    perms = connector.check_permissions(resource_id)
    if not isinstance(perms, dict) or not perms.get("ok"):
        reasons.append(_reason(
            "permissions_unknown", "reserve",
            f"Cannot verify permissions ({(perms or {}).get('error', '?') if isinstance(perms, dict) else '?'}).",
            "Grant at least Reader on the resource group to read permissions."))
        missing: set[str] = set()
        release_missing: list[dict] = []
    else:
        # What the isolation needs, apart from the release's own right (below).
        missing = {m["action"] for m in perms.get("missing") or [] if m.get("used_by") != "release_isolation"}
        release_missing = [m for m in perms.get("missing") or [] if m.get("used_by") == "release_isolation"]
    # The rights read can't see an Azure Policy (or a deny assignment): an isolation that
    # met a refused swap says so here, until one puts the quarantine on every NIC (S7) —
    # and until then the isolation goes by rules, with what that exposes.
    refusal = quarantine_refusal(resource_id) if quarantine_nsg else None
    jit_ok = isolation_by_quarantine(quarantine_nsg, missing, refused=bool(refusal), connector=connector)
    if refusal:
        reasons.append(_reason(
            "quarantine_refused", "reserve",
            ("The quarantine NSG, refused at its last try (" if refusal.get("not_retried") else
             "The last isolation could not attach the quarantine NSG (refused at runtime, ")
            + f"{str(refusal.get('at') or 'date not kept')[:16]}: {'; '.join(refusal.get('errors') or [])[:200]}). "
            # ISO36: put back, or asked again while it stood, the isolation kept its rules — never dated anew. The
            # mark stays after a release, till the next isolation: said of the last isolation, never of « now ».
            + ("It was not tried again by the last isolation (put back, or asked again while it stood, it kept "
               "its rules). " if refusal.get("not_retried") else "")
            + "An Azure Policy or a permission outside the scope of the check may have blocked the swap. "
            "Isolation uses rules instead: Azure DNS and IMDS remain reachable, and client allow rules can bypass it.",
            "Exempt Glorfindel's quarantine NSG from the policy; once the incident allows it, release: the next "
            "isolation tries it again. Attaching it to every NIC clears this finding."))
    rules_ok = caps.available(NETWORK_RULES, missing)
    if not jit_ok and not rules_ok:
        reasons.append(_reason(
            "cannot_isolate", "not_ready",
            "Ni l'isolation par NSG de quarantaine ni les règles de repli ne sont possibles : "
            "droits manquants (" + ", ".join(sorted(missing & (iso_rights | rule_rights))) + ").",
            "Grant the “Eregion Glorfindel Response” role (`infra/identities/`) on the VM's resource group."))
    elif quarantine_nsg and not jit_ok:
        reasons.append(_reason(
            "rules_fallback", "reserve",
            "Rule-based isolation only (missing permissions for the quarantine NSG): client allow rules "
            "and `terraform apply` can undo containment, and Azure DNS and IMDS remain reachable "
            "(an NSG can deny them only for all its NICs).",
            "Add " + ", ".join(sorted(missing & iso_rights)) + "."))
    elif not quarantine_nsg and rules_ok:
        reasons.append(_reason(
            "platform_open", "reserve",
            "Quarantine NSG disabled (`isolation.quarantine_nsg`): isolation uses rules. Azure DNS and IMDS "
            "remain reachable from the isolated VM (DNS tunneling, managed identity token). Azure can deny "
            "these services only for all NICs on an NSG.",
            "Enable `isolation.quarantine_nsg`."))
    if not rules_ok:
        reasons.append(_reason(
            "no_block", "reserve",
            "IP blocking is unavailable (missing NSG rule permissions).",
            "Add " + ", ".join(sorted(missing & rule_rights)) + "."))
    if release_missing and jit_ok:
        reasons.append(_reason(
            "release_blocked", "reserve",
            "Release cannot restore the NIC's original NSG (missing join/action on "
            + ", ".join(sorted({m["scope"] for m in release_missing}))
            + "). The NIC would stay in quarantine until someone intervenes.",
            "Add `Microsoft.Network/networkSecurityGroups/join/action` on the client NSG's resource group."))
    if not caps.available(SESSION_DRAIN, missing):
        reasons.append(_reason(
            "no_drain", "reserve",
            "Isolation will leave open sessions active (missing Run Command permission). "
            "A connected attacker retains access.",
            f"Add {', '.join(sorted(caps.rights(SESSION_DRAIN)))} by granting the “Eregion Glorfindel "
            "Session Drain” role on this VM. Assign it individually to each VM Glorfindel defends "
            "(`session_drain_vms` on Imladris). See docs/operations.md, “Identités Azure”."))

    # Windows: no session drain (Linux `ss -K` only).
    try:
        if "windows" in (connector.vm_os(resource_id) or "").lower():
            reasons.append(_reason(
                "windows_no_drain", "reserve",
                "Windows VM: isolation leaves existing sessions open.", ""))
    except Exception:
        pass

    # NSGs at rest: precedence for blocks (the JIT isolation has no precedence issue).
    nsg = connector.check_nsg_access(resource_id)
    if isinstance(nsg, dict):
        if not nsg.get("ok"):
            err = str(nsg.get("error", ""))
            if "no NSG" in err:
                reasons.append(_reason(
                    "no_nsg_for_blocks", "reserve",
                    "The NIC and subnet lack an NSG. The quarantine NSG can still isolate the VM. "
                    "IP blocking is unavailable.", "Associate an NSG with the subnet."))
            else:
                reasons.append(_reason("nsg_unreadable", "reserve", f"NSGs unreadable ({err[:160]}).", ""))
        else:
            issues = [i for i in nsg.get("precedence") or [] if not i.get("unreadable")]
            iso = sorted({i["rule"] for i in issues if i.get("action") == "isolate_vm"})
            blk = sorted({i["rule"] for i in issues if i.get("action") == "block_suspicious_ip"})
            if iso and not jit_ok:
                reasons.append(_reason(
                    "isolation_bypassed", "reserve",
                    "Allow rule(s) evaluated before the isolation deny rule: " + ", ".join(iso) + ".",
                    "Move these rules after the 100–999 range, or grant quarantine NSG permissions."))
            # A tag on the attacker's side, its membership unread (ISO4b): the precedence unknown, said by name.
            unsure = sorted({i["rule"] for i in issues
                             if i.get("action") == "block_suspicious_ip" and i.get("precedence_unknown")})
            if blk:
                reasons.append(_reason(
                    "block_may_be_bypassed", "reserve",
                    "Allow rule(s) evaluated before the IP block deny rule: " + ", ".join(blk)
                    + " (a rule bypasses the block only if it opens the attack port)"
                    + (f"; precedence unknown for {', '.join(unsure)} (a service tag whose addresses are not "
                       "read)" if unsure else "") + ".",
                    "Move these rules after the 100–999 range."))

    # Forensic access (Q5): an isolated VM that stays reachable from somewhere is a
    # choice the operator confirms; a source that isn't applied must be said.
    try:
        from glorfindel.config import load_glorfindel_config, validate_forensic_sources
        iso_cfg = load_glorfindel_config().isolation
        accepted, rejected = validate_forensic_sources(iso_cfg.forensic_sources)
        ports = ", ".join(str(p) for p in iso_cfg.forensic_ports) or "none"
    except Exception:
        accepted, rejected, ports = [], [], ""
    if accepted and jit_ok:
        reasons.append(_reason(
            "forensic_access", "reserve",
            f"The isolated VM remains reachable from {', '.join(accepted)} (TCP {ports}) "
            "for investigation via `isolation.forensic_sources`.",
            "Clear `isolation.forensic_sources` if this access is unwanted."))
    if rejected:
        reasons.append(_reason(
            "forensic_rejected", "reserve",
            "Ignored forensic sources: " + "; ".join(f"{v} ({why})" for v, why in rejected) + ".",
            "Use an address or a prefix of at most 256 addresses (Bastion or investigation jump host)."))

    # SEC7 (V-17): more than the response needs, on the VM's group — said, never held for it.
    beyond = (perms.get("beyond") or []) if isinstance(perms, dict) and perms.get("ok") else []
    if beyond and not reader_pair():     # FS1d: a reader service's writes, said below (service_still_writes)
        reasons.append(_reason(
            "identity_beyond_response", "info",
            "The identity checking permissions also holds " + ", ".join(sorted(beyond)) + " on the VM's "
            "resource group, exceeding what response requires. The watch never restores on its own and runs "
            "Run Command only on VMs it defends. Its principal needs only “Eregion Glorfindel Response” on "
            "the group and “Eregion Glorfindel Session Drain” on each VM it defends (`session_drain_vms`).",
            "Keep only “Eregion Glorfindel Response”, per-VM “Eregion Glorfindel Session Drain” and "
            "read permissions for the watch. See docs/operations.md, “Identités Azure”."))
    pair, held = still_writes(perms)
    if held:            # FS1d: said, never held for it — the watch writes, the console no longer does
        reasons.append(_reason(
            "service_still_writes", "info",
            f"The {pair}'s own identity still holds " + ", ".join(held) + ". Since FS1d it only reads: "
            "its gestures are signed requests, which the watch judges and runs with its own identity.",
            remove_roles_fix(pair)))
    kept = kept_for_restore(perms)[1]
    if kept:            # FS1d (C3): the restore's rights, kept while TOT1 is off — said apart, nothing to remove yet
        reasons.append(_reason("service_keeps_restore", "info", kept_said(pair, kept), ""))
    if shared_pair() and isinstance(perms, dict) and perms.get("ok"):   # FS1d (C2): the watch's identity
        reasons.append(_reason("service_identity_shared", "info", SHARED_SAID.format(pair=shared_pair()), ""))
    reasons.append(_reason(
        "unverified_layers", "info",
        "Unchecked: AVNM admin rules (“Always Allow”), Azure Policy that would refuse an NSG swap "
        "(isolation falls back to rules), deny assignments, resource locks and PIM. "
        "Redeploying a NIC with Bicep/ARM or managing it with a continuous reconciler "
        "(Crossplane, Azure Service Operator) removes quarantine. Reassertion alerts but cannot maintain it.", ""))
    return _verdict(vm, reasons)


def _verdict(vm: str, reasons: list[dict]) -> dict:
    levels = {r["level"] for r in reasons}
    verdict = "not_ready" if "not_ready" in levels else ("reserve" if "reserve" in levels else "ready")
    return {
        "vm": vm, "verdict": verdict, "reasons": reasons,
        "reserve_codes": sorted(r["code"] for r in reasons if r["level"] == "reserve"),
    }


def activation_refusal(assessment: dict, acknowledged: list[str] | None) -> str | None:
    """Why activation must be refused, or None. Not ready → refused; reserves → each
    one must have been acknowledged (shown to and accepted by the operator)."""
    if assessment["verdict"] == "not_ready":
        return "VM not ready: " + "; ".join(
            r["message"] for r in assessment["reasons"] if r["level"] == "not_ready")
    unacked = set(assessment["reserve_codes"]) - set(acknowledged or [])
    if unacked:
        return "Unconfirmed reserves: " + ", ".join(sorted(unacked))
    return None


# ── Store: last assessment + what the operator acknowledged, per VM ──────────────

def _key(ref: str) -> str:
    """`name--hash(id)` for a resource id, the bare name otherwise. Keyed by name alone,
    a homonym in another resource group inherited the other VM's "ready" verdict and
    acknowledged reserves — never checked itself (fourth review, Q3)."""
    from glorfindel.actions import _rid_hash, _vm_ref
    name, rid = _vm_ref(ref or "")
    return f"{name.lower()}--{_rid_hash(rid)}" if rid else name.lower()


def _find(data: dict, ref: str) -> str | None:
    """The key of this VM's record. By id: its own key, or an older name-keyed record
    that belongs to it. By name alone: the only record of that name — an ambiguous name
    resolves to nothing, and the VM is held (never a guess)."""
    from glorfindel.actions import _vm_ref
    name, rid = _vm_ref(ref or "")
    name = name.lower()
    if rid:
        if _key(ref) in data:
            return _key(ref)
        legacy = data.get(name)
        if isinstance(legacy, dict) and str(legacy.get("resource_id") or "").rstrip("/").lower() in (
                "", rid.rstrip("/").lower()):
            return name
        return None
    hits = [k for k in data if k == name or k.rsplit("--", 1)[0] == name]   # `web--01` (C3)
    return hits[0] if len(hits) == 1 else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextlib.contextmanager
def _locked():
    """The watch (tracker) and the console (activation) are two processes writing the
    same file: a thread lock plus an flock on `readiness.lock` around every
    read-modify-write — the file every version took (an older console beside a newer
    watch keeps out of its way).

    The shared lock of the local files (`_file_lock`, as the escalations and the proposed
    rules), read at call time: the invariant machine's scheduler drives it. Its own thread
    lock was out of the scheduler's sight: two isolations at once that both recorded a
    quarantine refusal, one stopped at its write inside it, left the other blocked there —
    I11 « op-1 never came back » (seed 43 at 500, I11g, #508)."""
    from glorfindel.response.locks import _file_lock
    with _file_lock(_STATE_FILE.with_suffix(".lock")):
        yield


def _read() -> dict:
    try:
        data = json.loads(_STATE_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as exc:
        # Unreadable = nothing checked: every autonomous VM is held until re-checked.
        log.warning("readiness: %s unreadable (%s) — VMs held until re-checked", _STATE_FILE, exc)
        return {}


def _write(data: dict) -> None:
    """Written whole, owner-only (0600), as every state (SEC13, V-27)."""
    from glorfindel.response.state import _atomic_write_text
    _atomic_write_text(_STATE_FILE, json.dumps(data, indent=2, default=str))


def _update(ref: str, /, **fields) -> dict:
    """Merge `fields` into the VM's record (None removes a field). Returns the record.
    Written under the id key when `ref` is a resource id (an older name-keyed record
    of the same VM is moved there)."""
    with _locked():
        data = _read()
        found = _find(data, ref)
        rec = dict(data.get(found) or {}) if found else {}
        target = _key(ref) if "/" in (ref or "") else (found or _key(ref))
        if found and found != target:
            data.pop(found, None)
        for k, v in fields.items():
            if v is None:
                rec.pop(k, None)
            else:
                rec[k] = v
        data[target] = rec
        _write(data)
        return rec


def _raw(ref: str) -> dict:
    data = _read()
    found = _find(data, ref)
    rec = data.get(found) if found else None
    return rec if isinstance(rec, dict) else {}


def get(vm: str) -> dict | None:
    """The VM's last assessment (with what was acknowledged), or None if never checked."""
    rec = _raw(vm)
    return rec if rec.get("verdict") else None


def all_records() -> dict:
    return {k: v for k, v in _read().items() if isinstance(v, dict) and v.get("verdict")}


def record_assessment(assessment: dict, resource_id: str = "") -> dict:
    return _update(
        resource_id or assessment["vm"], vm=assessment["vm"], resource_id=resource_id or None,
        verdict=assessment["verdict"], reserve_codes=list(assessment["reserve_codes"]),
        reasons=assessment["reasons"], checked_at=_now(), recheck=None)


def record_quarantine_refusal(resource_id: str, errors: list, tried: bool = True) -> dict:
    """The last isolation could not put the quarantine NSG on the VM (S7): its reasons. ISO36: a refusal only read
    again (`tried=False`: the isolation standing, put back or asked again, its quarantine not tried) keeps the
    date of the last try — none kept, none said — and is marked `not_retried`; a try refused anew is dated now."""
    with _locked():             # the last try's date read under the lock that writes it (r1; re-entrant)
        last = {} if tried else (quarantine_refusal(resource_id) or {})
        return _update(resource_id, quarantine_refused={
            "at": _now() if tried else last.get("at"), "errors": [str(e)[:200] for e in (errors or [])][:3],
            **({} if tried else {"not_retried": True})})


def clear_quarantine_refusal(resource_id: str) -> None:
    """A later isolation put the quarantine on every NIC: the refusal is no longer true. ACK1 r2 (P1): read under
    the lock that erases it (re-entrant) — an old record by name, migrated meanwhile to a homonym, is never
    followed by an empty record of this VM's (`get` by name then ambiguous)."""
    with _locked():
        if _raw(resource_id).get("quarantine_refused"):
            _update(resource_id, quarantine_refused=None)


def acknowledge(vm: str, codes: list[str], by: str) -> dict:
    """The operator was shown these reserves and accepted them for this VM. ACK1 (#1810): the codes acknowledged
    read under the lock that writes their merge (re-entrant): two activations at once keep both sets, and a
    `revoke` (the VM put back in human_only) is never written over by the set read before it."""
    with _locked():
        merged = sorted(set(_raw(vm).get("acknowledged") or []) | set(codes or []))
        return _update(vm, acknowledged=merged, acknowledged_at=_now(), acknowledged_by=by)


PUT_BACK = "the VM was put back in human_only meanwhile: its reserves are not noted"


def acknowledge_while_autonomous(ref: str, codes: list[str], by: str, cfg_path) -> bool:
    """ACK1 r2 (B1): the reserves accepted noted only while the file the mode was written in (``cfg_path``) still
    says the VM autonomous, read again under the readiness lock — the watch's queue (``config_requests``) and
    `glorfindel activate` write the mode, then note the reserves, in two steps. A disarm between the two (the
    file written human_only, then `revoke`, which waits for this lock) is never followed by an older
    acknowledgment: written before, the mode read here says human_only and nothing is noted (False, the caller
    says PUT_BACK); written after, this note comes before its `revoke`. The file read as the watch reads it
    (`AutonomyConfig.resolve`), a shared read lock under ours — nothing takes ours under the file's lock;
    unreadable → not noted, the VM held by the gate (never more open)."""
    from glorfindel.actions import _vm_ref
    from glorfindel.config import load_glorfindel_config
    with _locked():
        try:
            configured = load_glorfindel_config(cfg_path).autonomy.resolve(_vm_ref(ref or "")[0])
        except Exception as exc:
            log.warning("readiness: %s — the mode could not be read again (%s): reserves not noted", ref, exc)
            configured = "human_only"
        if configured == "human_only":
            return False
        acknowledge(ref, codes, by)
        return True


def check_again(ref: str) -> dict:
    """FS1f (#1600): the watch's next pass checks this VM again (``ReadinessTracker._due``) — after an activation
    the console asked, whose verdict the watch never takes: its own, within a minute; until then the last one it
    recorded, or none (the gate checks it on demand, ``ReadinessGate``)."""
    return _update(ref, recheck=True)


def revoke(ref: str) -> None:
    """The VM was put back in human_only: a later activation shows the reserves again.
    By name, EVERY VM of that name — `set_asset_mode` applies to all of them by name too
    (fifth review, C4: on an ambiguous name it used to revoke nothing)."""
    from glorfindel.actions import _vm_ref
    name, rid = _vm_ref(ref or "")
    if rid:
        with _locked():                # ACK1 r2 (P1): read under the lock that erases, as clear_quarantine_refusal
            if _raw(ref):
                _update(ref, acknowledged=None, acknowledged_at=None, acknowledged_by=None,
                        active_since=None, alerted=None)
        return
    with _locked():
        data = _read()
        for k, rec in data.items():
            if isinstance(rec, dict) and (k == name.lower() or k.rsplit("--", 1)[0] == name.lower()):
                for f in ("acknowledged", "acknowledged_at", "acknowledged_by", "active_since", "alerted"):
                    rec.pop(f, None)
        _write(data)


# ── The gate ───────────────────────────────────────────────────────────────────

def hold_for(vm: str, configured: str) -> dict:
    """Why a VM configured autonomous stays in human_only, or {} when it may act alone.
    {"reason": not_checked | not_ready | unconfirmed_reserves, "codes", "message"}."""
    if configured == "human_only":
        return {}
    return _hold_of(get(vm))


def _hold_of(rec: dict | None) -> dict:
    # The agent copies this message to escalation_reason, then to the cycle outcome.
    if rec is None:
        return {"reason": "not_checked", "codes": [],
                "message": "préparation pas encore contrôlée"}
    if rec["verdict"] == "not_ready":
        blocking = [r for r in rec.get("reasons") or [] if r.get("level") == "not_ready"]
        return {"reason": "not_ready", "codes": [r["code"] for r in blocking],
                "message": "pas prête : " + " ; ".join(r["message"] for r in blocking)}
    unacked = sorted(set(rec.get("reserve_codes") or []) - set(rec.get("acknowledged") or []))
    if unacked:
        return {"reason": "unconfirmed_reserves", "codes": unacked,
                "message": "réserves non confirmées : " + ", ".join(unacked)}
    return {}


def effective_mode(vm: str, configured: str) -> tuple[str, dict]:
    """The mode the VM actually runs in: the configured one, or human_only while held."""
    hold = hold_for(vm, configured)
    return ("human_only", {**hold, "configured": configured}) if hold else (configured, {})


def _quarantine_enabled() -> bool:
    try:
        from glorfindel.config import load_glorfindel_config
        return load_glorfindel_config().isolation.quarantine_nsg
    except Exception:
        return True


class ReadinessGate:
    """`decide`'s view of the mode. A VM never checked (a signal before the first
    discovery pass, a VM outside discovery) is checked now: a few seconds, once."""

    def __init__(self, connector) -> None:
        self._connector = connector

    def __call__(self, vm: str, resource_id: str, configured: str) -> tuple[str, dict]:
        ref = resource_id or vm
        if configured == "human_only":
            return effective_mode(ref, configured)
        rec = get(ref)
        # FS1f r1: a VM not acting yet whose record is marked to check again (``check_again``: an activation the
        # console asked, over an older verdict of the watch's) is never taken as it is — checked now, or held in
        # human_only: never more open. An active VM marked by the tracker (a read error to confirm) keeps its pass.
        if rec is None or (rec.get("recheck") and not rec.get("active_since")):
            if resource_id:
                try:
                    record_assessment(
                        assess(resource_id, self._connector, _quarantine_enabled()), resource_id)
                    return effective_mode(ref, configured)
                except Exception as exc:
                    log.warning("readiness: %s not checked (%s) — held in human_only", vm, exc)
            if rec is not None:
                return "human_only", {**_hold_of(None), "configured": configured}
        return effective_mode(ref, configured)


# ── The tracker: checks VMs as they are discovered, then at the posture cadence ──

def _card_id(vm: str) -> str:
    return f"readiness-{_key(vm)}"


def resolve_card(ref: str) -> None:
    """Close the VM's pending 'autonomous response held' card, if any — matched on the
    resource id when given (a homonym's card stays open), else on the name."""
    from glorfindel import escalations
    from glorfindel.actions import _vm_ref
    name, rid = _vm_ref(ref or "")
    for e in escalations.pending():
        if e.get("escalation_type") != "readiness_hold":
            continue
        erid = (e.get("resource_id") or "").rstrip("/")
        if (rid and erid.lower() == rid.rstrip("/").lower()) or (
                not rid and erid.rsplit("/", 1)[-1].lower() == name.lower()):
            escalations.resolve(e["id"])


class ReadinessTracker:
    """Run by the discovery service after every discovery pass (60 s). Only VMs whose
    configured mode is autonomous are checked: the gate matters for them alone, and a
    VM in human_only is checked on demand by the activation screen."""

    def __init__(self, connector, interval_s: float = 1800,
                 autonomy_override: str | None = None, config_loader=None) -> None:
        self._connector = connector
        self._interval_s = interval_s
        self._override = autonomy_override
        self._load_config = config_loader

    def _config(self):
        if self._load_config is not None:
            return self._load_config()
        from glorfindel.config import load_glorfindel_config
        return load_glorfindel_config()

    def _due(self, rec: dict) -> bool:
        if not rec.get("verdict") or rec.get("recheck"):
            return True
        try:
            checked = datetime.fromisoformat(rec["checked_at"])
        except Exception:
            return True
        return (datetime.now(timezone.utc) - checked).total_seconds() >= self._interval_s

    def refresh(self, assets) -> list[dict]:
        """Check what is due and apply the transitions. Returns one event per
        transition: {"vm", "event": "activated" | "held" | "demoted", "hold"?}."""
        cfg = self._config()           # fresh: a console mode change applies
        autonomy = cfg.autonomy
        if self._override:
            autonomy.default = self._override
        quarantine = cfg.isolation.quarantine_nsg
        events: list[dict] = []
        for asset in assets:
            rid = getattr(asset, "resource_id", "") or ""
            if not rid:
                continue
            vm = rid.rstrip("/").split("/")[-1]
            configured = autonomy.resolve(vm)
            if configured == "human_only":
                self._stand_down(rid)
                continue
            rec = _raw(rid)
            if self._due(rec):
                try:
                    assessment = assess(rid, self._connector, quarantine_nsg=quarantine)
                except Exception as exc:
                    log.warning("readiness: %s not checked (%s)", vm, exc)
                    continue
                self._store(assessment, rid, rec)
                self._say_beyond(assessment)
            ev = self._transition(vm, rid, configured)
            if ev:
                events.append(ev)
        return events

    _beyond_said = False

    def _say_beyond(self, assessment: dict) -> None:
        """Once per watch (SEC7, V-17): its principal holds what only a restore needs."""
        if ReadinessTracker._beyond_said:
            return
        for r in assessment.get("reasons") or []:
            if r.get("code") == "identity_beyond_response":
                ReadinessTracker._beyond_said = True
                log.warning("identity: the watch's principal holds more than its response — %s", r["message"])
                return

    def _store(self, assessment: dict, rid: str, prev: dict) -> None:
        new = set(assessment["reserve_codes"]) - set(prev.get("acknowledged") or [])
        if (prev.get("active_since") and assessment["verdict"] == "reserve"
                and new and new <= _INCONCLUSIVE and not prev.get("recheck")):
            _update(rid, recheck=True)      # confirm on the next pass
            return
        record_assessment(assessment, rid)

    def _stand_down(self, vm: str) -> None:
        """Configured human_only again: nothing held any more, no card to keep open."""
        rec = _raw(vm)
        if rec.get("alerted") or rec.get("active_since"):
            resolve_card(vm)
            _update(vm, alerted=None, active_since=None)

    def _transition(self, vm: str, rid: str, configured: str) -> dict | None:
        rec = _raw(rid)
        hold = hold_for(rid, configured)
        if not hold:
            if rec.get("active_since"):
                return None
            resolve_card(rid)
            _update(rid, active_since=_now(), alerted=None)
            log.info("readiness: %s now acts autonomously (%s)", vm,
                     "ready" if rec.get("verdict") == "ready" else "reserves confirmed")
            return {"vm": vm, "event": "activated"}
        was_active = bool(rec.get("active_since"))
        signature = hold["reason"] + ":" + ",".join(hold["codes"])
        if rec.get("alerted") == signature and not was_active:
            return None                      # one card per situation, not one per pass
        if was_active:
            _update(rid, active_since=None, demoted_at=_now())
        if hold["reason"] != "not_checked" and not set(hold["codes"]) & _SILENT:
            self._alert(vm, rid, hold, rec, was_active)
        _update(rid, alerted=signature)
        log.warning("readiness: %s held in human_only (%s)", vm, hold["message"])
        return {"vm": vm, "event": "demoted" if was_active else "held", "hold": hold}

    def _alert(self, vm: str, rid: str, hold: dict, rec: dict, was_active: bool) -> None:
        from glorfindel import escalations
        reasons = [r for r in rec.get("reasons") or [] if r.get("code") in hold["codes"]]
        detail = " ".join(f"[{r['code']}] {r['message']}" for r in reasons)
        if hold["reason"] == "not_ready":
            lead = (f"{vm}: autonomous response is configured but unavailable. "
                    "The VM remains in observation (human_only).")
        elif was_active:
            lead = (f"{vm} returns to observation (human_only): a reserve was found after activation.")
        else:
            lead = (f"{vm}: autonomous response is configured. The VM stays in observation (human_only) "
                    "until its reserves are confirmed.")
        steps = [r["fix"] for r in reasons if r.get("fix")]
        if hold["reason"] != "not_ready":
            steps.append("Read and confirm the reserves on the console's Glorfindel page (“Review & turn on”) "
                         f"or with `glorfindel activate {group_and_name(rid)}`.")
        resolve_card(rid)       # a new situation is a new card (and a new notification)
        escalations.record(
            signal_id=_card_id(vm), resource_id=rid, action="activate_autonomy",
            escalation_type="readiness_hold", reason=f"{lead} {detail}".strip(),
            suggested_steps=steps,
            action_params={"verdict": rec.get("verdict", ""), "codes": hold["codes"]})
