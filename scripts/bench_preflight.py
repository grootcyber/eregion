#!/usr/bin/env python3
"""bench_preflight — the bench's step 0 in one verdict: `make bench-preflight [TARGET=<vm>]` (BNC1, #682).

On 09/11 (RAN1, #665) every check of the step 0 of docs/banc-t1486.md was typed by hand, and a
missing right (`listKeys` on the staging account) was seen only at the restore, three hours in.
Here each check is one line, ✓, ⚠ or ✗, then a summary; exit 0 when nothing is ✗ (a ⚠ does not
stop the run), 1 otherwise. Everything is read, nothing is written — on Azure, on Imladris, on Orodruin:

  Imladris            its deployed reference, its three containers and what `make imladris-status`
                marks ✗; its CD (`make imladris-cd-status`): the timer, the release it runs;
  the workstation  no local watch (`docker ps`);
  Orodruin      its contract read on it without being published (`check()` in its hardened
                container), armed or passive, and its cap; deallocated, a ⚠: read once it runs;
  the pairs     `scripts/credential_expiry.py` (RST1): each secret's end, read on the application and
                on the service principal, said where it lives (PAIR1) — the console's pair, which
                restores, is required;
  the target    its group (one VM of that name), its power; on Imladris: its mode (configured, effective),
                its readiness and the quarantine, no isolation already;
  the calm      BNC3b (#770): started 10 min ago at least, no Run Command on it for 10 min, read in its
                activity log — a ✗ that says the minutes left, never a wait (scripts/bench_history.py);
  restore first BNC3b: no Run Command on it since its last restore that may be destructive (Q3b) — every
                caller counts, but a drain of Imladris at the start of a verified isolation and a run of
                Orodruin whose technique reads as non-destructive; a read that fails or is cut, a ✗;
  the point     the newest recovery point of the target in the vault, its age (⚠ past POINT_MAX_H,
                24 h by default);
  the rights    the console, under its own pair, by `Microsoft.Authorization/permissions` (Glorfindel's
                reader, glorfindel/providers/azure/restore_rights.py): what a restore reads, and the
                neutralization's Run Command; Imladris and Orodruin by their role assignments and the roles'
                definitions (wildcards and `notActions` read as Azure reads them, the same
                `action_held`), their ids from Terraform's outputs, read locally; an assignment
                at a management group is not read (a missing right then says so: a false ✗,
                never a false ✓); Orodruin's only on an enrolled target (PFO1, #2157): it gets them
                VM by VM, on the VMs that carry the `eregion-target` tag (infra/orodruin, `vm_injector`,
                read again at each `make orodruin-lock`), so a target without the tag — read in the
                same `az vm list` that finds it — is said, named, and needs none; an enrolled target
                without them, a ✗ that says the gesture (`make orodruin-lock YES=1`, by the
                maintainer); its tags unread, or the old tag alone (`annatar-test=true`, which the
                injectors' guard still accepts), the rights read as before, without the gesture;
  the drifts    « Eregion Glorfindel Restore » that still holds `runCommand/action` (before SEC17): ⚠;
                « Eregion Glorfindel Restore Staging » not on the console at the staging account: ✗.

No identifier is printed, in any form: each line says a role, a kind of scope, or a name of the
bench already public; and every line goes through bench_shared.scrub before it is printed.
It runs under the operator's `az login` and the pairs of their environment (`.envrc`).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE.parent), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bench_history as bh  # noqa: E402
import bench_shared as bs  # noqa: E402
import credential_expiry  # noqa: E402
from eregion_core.inscription import LEGACY_TAG, TARGET_TAG  # noqa: E402

DEFAULT_TARGET = "vm-celebrimbor-gondolin"
POINT_MAX_H = 24.0
RESTORE_ROLE = "Eregion Glorfindel Restore"
STAGING_ROLE = "Eregion Glorfindel Restore Staging"
TOKEN_SCOPE = "https://management.azure.com/.default"
OPERATIONS = "docs/operations.md, “Identités Azure”"
PRE_SEC17 = "docs/operations.md, “Depuis un rôle Restore d'avant SEC17”"
# The contract read on Orodruin without being published: the verdict, its codes, the cap.
ORO_CHECK = ("import json; from eregion_core.orodruin import check; v = check(); "
             "print(json.dumps({'verdict': v.verdict, 'codes': sorted({m['code'] for m in v.missing}), "
             "'notes': sorted({m['code'] for m in v.notes}), 'cap': v.cap}))")


def line(mark: str, text: str) -> tuple[str, str]:
    return (mark, text)


# ── what each principal needs ─────────────────────────────────────────────────
# (what for, where, action). `where`: "vm", "rg" (the target's group), "vault".

def h0_needs() -> list[tuple[str, str, str]]:
    """Imladris's watch: isolate (the quarantine and the deny rules: Glorfindel's own capabilities, MC0),
    drain the sessions, take the clean point, read the activity log and the vault's jobs (REC1)."""
    from glorfindel.providers.azure.capabilities import CAPABILITIES
    from glorfindel.providers.interface import NETWORK_QUARANTINE, NETWORK_RULES, SESSION_DRAIN
    by = {c.name: sorted(c.rights) for c in CAPABILITIES.capabilities}
    needs = [("isolation", "rg", a) for a in by[NETWORK_QUARANTINE] + by[NETWORK_RULES]]
    needs += [("session drain", "vm", a) for a in by[SESSION_DRAIN]]
    needs += [("restore point", "vault",
               "Microsoft.RecoveryServices/Vaults/backupFabrics/protectionContainers/protectedItems/backup/action"),
              ("log reads", "rg", "Microsoft.Insights/eventtypes/values/read"),
              ("log reads", "vault", "Microsoft.RecoveryServices/Vaults/backupJobs/read")]
    return needs


ORODRUIN_NEEDS = [("attack", "vm", "Microsoft.Compute/virtualMachines/runCommand/action"),
                  ("attack", "vm", "Microsoft.Compute/virtualMachines/read")]
# What gives Orodruin its rights on a VM newly enrolled: the apply that reads the enrolled VMs again
# (infra/orodruin/main.tf, `vm_injector`), the maintainer's gesture.
ORODRUIN_LOCK = "make orodruin-lock YES=1"


def enrolled(tags: dict | None) -> bool | None:
    """The target carries the enrollment tag (`eregion-target`, any value; Azure compares tag names
    without case); None: its tags unread — never taken for « not enrolled ». None too for the old tag
    alone (`annatar-test=true`, any case): the injectors' guard still aims at it (migration), but
    Orodruin's rights come from `eregion-target` only — read as before, no gesture that grants nothing."""
    if not isinstance(tags, dict):
        return None
    names = {str(k).lower(): v for k, v in tags.items()}
    if TARGET_TAG in names:
        return True
    if str(names.get(LEGACY_TAG) or "").lower() == "true":
        return None
    return False


def applies(assignment_scope: str, scope: str) -> bool:
    a, s = assignment_scope.rstrip("/").lower(), scope.rstrip("/").lower()
    return bool(a) and (s == a or s.startswith(a + "/") or a == "/")


def held_by_assignments(assignments: list[dict], roles: dict[str, list], scope: str, action: str) -> bool:
    """`action` at `scope` by one of the assignments: its scope above or at `scope`, its role holding
    the action (restore_rights.action_held: wildcards, the role's own notActions)."""
    from glorfindel.providers.azure.restore_rights import action_held
    for a in assignments:
        if applies(str(a.get("scope") or ""), scope):
            if action_held(roles.get(str(a.get("roleDefinitionId") or "").lower(), []), action):
                return True
    return False


def role_permissions(assignments: list[dict]) -> dict[str, list]:
    """Each assigned role's permission blocks, by its definition id (lowercase), read once."""
    out: dict[str, list] = {}
    for a in assignments:
        rid = str(a.get("roleDefinitionId") or "").lower()
        if not rid or rid in out:
            continue
        name = str(a.get("roleDefinitionName") or rid.rsplit("/", 1)[-1])
        found = bs.az_json(["role", "definition", "list", "--name", name]) or []
        match = [d for d in found if str(d.get("id") or "").lower() == rid] or found[:1]
        out[rid] = list((match[0].get("permissions") if match else None) or [])
    return out


# ── the checks ────────────────────────────────────────────────────────────────

class Context:
    """What the checks share: the target, its scopes, the vault — read once."""

    def __init__(self, target: str, env: dict, now: datetime, point_max_h: float, config: str):
        self.target, self.env, self.now, self.point_max_h = target, env, now, point_max_h
        self.config = config
        self.sub = (env.get("AZURE_SUBSCRIPTION_ID") or "").strip()
        self.rg = ""
        self.vm_id = ""
        self.enrolled: bool | None = None
        self.vault = self.vault_rg = self.staging = ""
        self.h0: dict | None = None
        self.h0_error = ""
        self.power = ""
        self.reads: bh.Reads | None = None

    def scopes(self) -> dict[str, str]:
        base = f"/subscriptions/{self.sub}/resourceGroups"
        return {"vm": f"{base}/{self.rg}/providers/Microsoft.Compute/virtualMachines/{self.target}",
                "rg": f"{base}/{self.rg}",
                "vault": f"{base}/{self.vault_rg or self.rg}/providers/Microsoft.RecoveryServices/vaults/{self.vault}",
                "staging": f"{base}/{self.rg}/providers/Microsoft.Storage/storageAccounts/{self.staging}"}


def check_h0(ctx: Context) -> list:
    res = bs.run(["make", "-s", "--no-print-directory", "imladris-status"], timeout=300)
    text = res.out + "\n" + res.err
    labels = ("deployed reference:", "référence déployée :")
    ref = re.search(r"([✓⚠✗]) (?:" + "|".join(labels) + r") (\S+)(?: \(([0-9a-f]{7,40})\))?", text)
    up = {name: mark for mark, name in re.findall(r"([✓✗])\s+(watch|console|bot)\s+eregion-", text)}
    failed = [ln.strip()[1:].strip() for ln in text.splitlines()
              if ln.strip().startswith(bs.FAIL) and not any(label in ln for label in labels)]
    if ref is None and not up:
        return [line(bs.FAIL, f"Imladris: cannot read make imladris-status ({res.first_error()})")]
    out = []
    if ref is None:
        out.append(line(bs.FAIL, "Imladris: cannot read the deployed reference"))
    else:
        sha = f" ({ref.group(3)[:12]})" if ref.group(3) else ""
        out.append(line(bs.OK if ref.group(1) == bs.OK else bs.WARN if ref.group(1) == bs.WARN else bs.FAIL,
                        f"Imladris: deployed {ref.group(2)}{sha}"))
    down = [n for n in ("watch", "console", "bot") if up.get(n) != bs.OK]
    out.append(line(bs.FAIL, f"Imladris: stopped or missing container(s): {', '.join(down)}") if down
               else line(bs.OK, "Imladris: watch, console and bot running"))
    others = [f for f in failed if not re.match(r"(watch|console|bot)\s+eregion-", f)]
    if others:
        out.append(line(bs.FAIL, "Imladris: " + "; ".join(others[:4])[:300]))
    return out


def check_cd(ctx: Context) -> list:
    res = bs.run(["make", "-s", "--no-print-directory", "imladris-cd-status"], timeout=120)
    text = res.out + "\n" + res.err
    runs = re.search(r"(?:running:|tourne :) (\S+)", text)
    latest = re.search(r"(?:latest release:|dernière release :) (\S+)", text)
    timer = re.search(r"timer : (\S+)", text)
    if not runs:
        return [line(bs.WARN, f"Imladris CD: unreadable ({res.first_error()})")]
    said = f"Imladris CD: running {runs.group(1)}"
    if latest and latest.group(1) not in ("unreadable", "none", "illisible", "aucune") and latest.group(1) != runs.group(1):
        return [line(bs.WARN, (
            f"{said}, latest release {latest.group(1)}: CD may deploy during the session (make "
            f"imladris-cd-disable)"
        ))]
    state = timer.group(1) if timer else "unreadable"
    if state == "enabled":
        return [line(bs.OK, f"{said}, the latest release. Timer enabled — publish no releases during the session")]
    if state == "disabled":
        return [line(bs.OK, f"{said}; timer paused (make imladris-cd-enable at the end)")]
    return [line(bs.WARN, f"{said}; timer {state}")]


# A watch of Eregion on the workstation, whatever started it (BNC1b, #724), read three ways:
#   - its command, `glorfindel watch …`, whatever its image and its name: compose's service
#     (`glorfindel watch /app/runs`), `make glorfindel-watch` (`docker run --rm … glorfindel watch runs/`,
#     a name drawn by docker, no compose label), an instance of any name on a rebuilt image;
#   - the compose service `watch` of the image `eregion-glorfindel`, as docker-compose.yml declares it;
#   - its container's name, `${EREGION_INSTANCE:-eregion}-watch` (a team's: eregion-<team>-watch).
# Never by a name that only holds « watch »: another project's « …-watcher » is none.
WATCH_SERVICE = "watch"
WATCH_IMAGE = "eregion-glorfindel"
WATCH_NAME = re.compile(r"eregion(?:-[a-z0-9-]+)?-watch")
PS_FORMAT = '{{.Names}}\t{{.Image}}\t{{.Label "com.docker.compose.service"}}\t{{.Command}}'
PS_ARGV = ["docker", "ps", "--no-trunc", "--format", PS_FORMAT]


def _image_name(image: str) -> str:
    """`registry/eregion-glorfindel:tag` → `eregion-glorfindel`."""
    return image.split("@", 1)[0].rsplit("/", 1)[-1].split(":", 1)[0]


def is_watch_command(command: str) -> bool:
    """`"glorfindel watch runs/"` as `docker ps --no-trunc` says it (the command between double quotes):
    the program `glorfindel` (or a path to it), its first word that is no option `watch`."""
    words = command.strip().removeprefix('"').removesuffix('"').split()
    if not words or words[0].rsplit("/", 1)[-1] != "glorfindel":
        return False
    return next((w for w in words[1:] if not w.startswith("-")), "") == "watch"


def eregion_watches(ps_out: str) -> list[str]:
    """The names of the containers of `docker ps --no-trunc --format PS_FORMAT` that are a watch of Eregion."""
    out = []
    for ln in ps_out.splitlines():
        name, image, service, command = ([*ln.split("\t"), "", "", ""])[:4]
        name = name.strip()
        if not name:
            continue
        if (is_watch_command(command)
                or WATCH_NAME.fullmatch(name)
                or (service.strip() == WATCH_SERVICE and _image_name(image.strip()) == WATCH_IMAGE)):
            out.append(name)
    return out


def check_workstation(ctx: Context) -> list:
    res = bs.run(PS_ARGV, timeout=30)
    if not res.ok:
        return [line(bs.WARN, f"Workstation: Docker did not respond ({res.first_error()}) — local watch status unknown")]
    watches = eregion_watches(res.out)
    if watches:
        return [line(bs.FAIL, (
            f"Workstation: a local watch is running ({', '.join(watches)}) and would also respond — run make "
            f"glorfindel-stop"
        ))]
    return [line(bs.OK, "Workstation: no local watch")]


def _power(vm_id: str) -> str:
    codes = bs.az_json(["vm", "get-instance-view", "--ids", vm_id, "--query", "instanceView.statuses[].code"]) or []
    power = [str(c).split("/", 1)[1] for c in codes if str(c).lower().startswith("powerstate/")]
    return power[0].lower() if power else "unknown"


def check_orodruin(ctx: Context) -> list:
    vm_id = bs.tf_output("orodruin", "vm_id")
    if not vm_id:
        return [line(bs.FAIL, "Orodruin: cannot identify its VM (terraform output vm_id in infra/orodruin)")]
    try:
        power = _power(vm_id)
    except RuntimeError as e:
        return [line(bs.FAIL, f"Orodruin: unreadable VM state ({e})")]
    if power != "running":
        return [line(bs.WARN, (
            f"Orodruin: {power} — start it with make orodruin-start, then rerun preflight before "
            f"requesting a run"
        ))]
    known = bs.run(["make", "-s", "--no-print-directory", "orodruin-known"], timeout=60)
    if not known.ok:
        return [line(bs.FAIL, "Orodruin: host key not verified (ORO_SSH_FINGERPRINT, make orodruin-known)")]
    base = bs.ssh_argv("BENCH_ORO_SSH", ctx.env)
    prefix = (ctx.env.get("BENCH_ORO_RUN") or "").strip()
    if not base or not prefix:
        return [line(bs.FAIL, "Orodruin: BENCH_ORO_SSH or BENCH_ORO_RUN is empty (run via make)")]
    if not bs.host_key_pinned(base):
        return [line(bs.FAIL, "Orodruin: host key not pinned (StrictHostKeyChecking=yes): nothing sent")]
    res = bs.run(bs.remote(base, f"{prefix} python -c {shlex.quote(ORO_CHECK)}"), timeout=180)
    try:
        doc = json.loads(res.out.strip().splitlines()[-1])
        verdict = str(doc["verdict"])
    except (ValueError, IndexError, KeyError, TypeError):
        return [line(bs.FAIL, f"Orodruin: cannot read its contract ({res.first_error()})")]
    if verdict != "armed":
        return [line(bs.FAIL, f"Orodruin: {verdict} — missing: {', '.join(doc.get('codes') or ['?'])}")]
    cap = doc.get("cap") or {}
    said = ", ".join(f"{k}={v}" for k, v in sorted(cap.items())) or "unspecified"
    notes = f"; notes: {', '.join(doc['notes'])}" if doc.get("notes") else ""
    return [line(bs.OK if not notes else bs.WARN, f"Orodruin: armed, cap {said}{notes}")]


def check_pairs(ctx: Context) -> list:
    out = []
    cid = (ctx.env.get("EREGION_CONSOLE_AZURE_CLIENT_ID") or "").strip()
    sec = (ctx.env.get("EREGION_CONSOLE_AZURE_CLIENT_SECRET") or "").strip()
    if not cid or not sec:
        out.append(line(bs.FAIL, (
            "Credential pairs: the console pair is missing or incomplete "
            "(EREGION_CONSOLE_AZURE_CLIENT_ID / _SECRET). Restore would silently use "
            "another identity. Set and source .envrc"
        )))
    said, _ = credential_expiry.report(ctx.env, ctx.now)
    for text in said:
        t = text.strip()
        mark = t[:1]
        body = t[1:].strip()
        if mark == "ℹ" and body.startswith("console"):
            continue                      # said above, as a ✗
        mark = {"ℹ": bs.OK, "✓": bs.OK, "⚠": bs.WARN, "✗": bs.FAIL}.get(mark, bs.WARN)
        out.append(line(mark, f"Credential pairs · {body}"))
    return out


def locate_target(ctx: Context) -> list:
    """The target's group: exactly one VM of that name in the subscription."""
    hits = bs.locate_vm(ctx.target)
    if len(hits) != 1:
        return [line(bs.FAIL, f"Target: found {len(hits)} VM(s) named {ctx.target} in the subscription, expected one")]
    ctx.rg, ctx.vm_id = hits[0]["rg"], hits[0]["id"]
    ctx.enrolled = enrolled(hits[0].get("tags"))
    try:
        power = _power(ctx.vm_id)
    except RuntimeError as e:
        power = f"unreadable ({e})"
    ctx.power = power
    mark = bs.OK if power == "running" else bs.WARN
    hint = "" if power == "running" else " — run make celebrimbor-start VM=… before the quiet period in step 1"
    return [line(mark, f"Target: {ctx.target}, group {ctx.rg}, {power}{hint}")]


def check_target_on_h0(ctx: Context) -> list:
    try:
        ctx.h0 = bs.read_h0("preflight", ctx.target, env=ctx.env)
    except RuntimeError as e:
        ctx.h0_error = str(e)
        return [line(bs.FAIL, f"Target on Imladris: {e}")]
    t = ctx.h0.get("target") or {}
    out = []
    if t.get("config_error"):
        return [line(bs.FAIL, f"Target on Imladris: cannot read its configuration ({t['config_error']})")]
    configured, effective = t.get("configured") or "?", t.get("effective") or "?"
    if effective == configured and effective not in ("human_only", "?"):
        out.append(line(bs.OK, f"Target mode on Imladris: {effective}"))
    elif configured != effective:
        out.append(line(bs.FAIL, (
            f"Target mode on Imladris: configured as {configured}, held at {effective} ({t.get('hold') or 'readiness'}). Containment would "
            f"measure readiness rather than actual isolation"
        )))
    else:
        out.append(line(bs.WARN, (
            f"Target mode on Imladris: {effective} — isolation would wait for human approval, which "
            f"the timing would include"
        )))
    verdict = t.get("readiness") or "never checked"
    codes = f" ({', '.join(t.get('readiness_codes') or [])})" if t.get("readiness_codes") else ""
    if not t.get("quarantine_nsg", True):
        out.append(line(bs.FAIL, "Quarantine: disabled (isolation.quarantine_nsg) on Imladris"))
    elif verdict == "ready":
        out.append(line(bs.OK, "Quarantine: ready (readiness ready)"))
    elif verdict == "reserve":
        out.append(line(bs.WARN, f"Quarantine: readiness reserve{codes}"))
    else:
        out.append(line(bs.FAIL, f"Quarantine: readiness {verdict}{codes}"))
    if t.get("isolation"):
        out.append(line(bs.FAIL, (
            f"Target: already isolated on Imladris (since {t['isolation'].get('isolated_at') or '?'}) — complete step 7, then submit"
            f" a new request"
        )))
    return out


def history(ctx: Context) -> bh.Reads:
    """The target's history (BNC3b), each source read once for the calm and « restore d'abord »."""
    if ctx.reads is None:
        ctx.reads = bh.Reads(ctx.target, ctx.vm_id, ctx.rg, ctx.vault, ctx.vault_rg, ctx.env, ctx.now.timestamp())
    return ctx.reads


def check_calm(ctx: Context) -> list:
    """BNC3b: the calm, verified — a ✗ that says the minutes left, never a wait (Q6)."""
    reads = history(ctx)
    try:
        ops = reads.ops()
    except bh.Unreadable as e:
        return [line(bs.FAIL, f"Quiet period: unreadable ({e}) — cannot pass without this check")]
    return [line(*bh.calm(ops, ctx.power, reads.created(), ctx.now.timestamp(), ctx.target, reads.restored()))]


def check_restore_first(ctx: Context) -> list:
    """BNC3b: « restore d'abord » (Q3b) — a VM that may carry a destructive run without a restore since."""
    reads = history(ctx)
    try:
        return [line(*bh.restore_first(reads.ops(), reads.anchor(), reads.drains, reads.harmless))]
    except bh.Unreadable as e:
        return [line(bs.FAIL, f"Restore first: unreadable ({e}) — fails until a restore can be verified")]


def resolve_vault(ctx: Context) -> None:
    ctx.vault, ctx.vault_rg, ctx.staging = bs.local_vault(ctx.config)


# The item's container and its own name, as its ARM id carries them:
# `…/protectionContainers/<container>/protectedItems/<item>`.
ITEM_SEGMENTS = re.compile(r"/protectionContainers/([^/]+)/protectedItems/([^/]+)/?$", re.IGNORECASE)


def recoverypoint_args(v_rg: str, vault: str, item: dict) -> list[str]:
    """`az backup recoverypoint list`'s arguments for one item of `az backup item list` (BNC1b, #724).

    Measured on the bench, 11/11, read only: `properties.containerName` has three segments
    (`iaasvmcontainerv2;<rg>;<vm>`), and `-c` with it is refused (BMSUserErrorContainerNameIncorrectFormat);
    `-c IaasVMContainer;iaasvmcontainerv2;<rg>;<vm> -i VM;iaasvmcontainerv2;<rg>;<vm>` answers. On the
    item, the id's segment between /protectionContainers/ and /protectedItems/ is that full container,
    to the exact case (`"IaasVMContainer;" + properties.containerName`), and its last segment is the
    item's `name`: both are read from the id — never built by hand, nor a short name, which two groups
    of one vault could share. A segment missing: a RuntimeError, never a fallback to a form not measured."""
    found = ITEM_SEGMENTS.search(str(item.get("id") or ""))
    if not found:
        raise RuntimeError((
            "The item ID does not include its container and name "
            "(/protectionContainers/…/protectedItems/…)"
        ))
    return ["backup", "recoverypoint", "list", "-g", v_rg, "-v", vault, "-c", found.group(1),
            "-i", found.group(2), "--backup-management-type", "AzureIaasVM"]


class NotProtected(RuntimeError):
    """The target is not an item of the vault."""


class ItemUnreadable(RuntimeError):
    """The vault's item does not carry its container and its name."""


def point_times(target: str, v_rg: str, vault: str) -> list[float]:
    """The times of the target's recovery points in the vault (`az backup recoverypoint list`), as the
    restore reads them. Raises NotProtected, or RuntimeError when they can't be read."""
    items = bs.az_json(["backup", "item", "list", "-g", v_rg, "-v", vault,
                        "--backup-management-type", "AzureIaasVM"]) or []
    item = next((i for i in items if str((i.get("properties") or {}).get("friendlyName") or "").lower() == target), None)
    if item is None:
        raise NotProtected(f"{target} is not protected by vault {vault}")
    try:
        args = recoverypoint_args(v_rg, vault, item)
    except RuntimeError as e:
        raise ItemUnreadable(str(e)) from None
    points = bs.az_json(args) or []
    return [t for t in (bs.epoch((p.get("properties") or {}).get("recoveryPointTime")) for p in points) if t is not None]


def check_point(ctx: Context) -> list:
    if not ctx.vault:
        return [line(bs.FAIL, f"Restore point: no vault in {Path(ctx.config).name} (action_backends, type azure_backup_vault)")]
    try:
        times = point_times(ctx.target, ctx.vault_rg or ctx.rg, ctx.vault)
    except NotProtected as e:
        return [line(bs.FAIL, f"Restore point: {e}")]
    except ItemUnreadable as e:
        return [line(bs.FAIL, f"Restore point: unreadable ({e})")]
    if not times:
        return [line(bs.FAIL, "Restore point: no point found for the target")]
    age_h = (ctx.now.timestamp() - max(times)) / 3600
    said = f"Restore point: latest was {bs.duration(age_h * 3600)} ago (limit {ctx.point_max_h:g} h)"
    if age_h > ctx.point_max_h:
        return [line(bs.WARN, (
            f"{said} — too old: make bench-run takes a new one via the 📸 button's route (BNC3b) "
            f"after request confirmation"
        ))]
    return [line(bs.OK, said)]


def pair_token(tenant: str, client_id: str, secret: str, post=None) -> str:
    """A token of the console's pair, for Azure Resource Manager (client credentials); the secret
    goes in the request's body only, never in a line."""
    import requests
    post = post or requests.post
    if not bs.GUID.fullmatch(tenant or ""):
        raise RuntimeError("AZURE_TENANT_ID is empty or invalid (the tenant ID must be a GUID)")
    r = post(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
             data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret,
                   "scope": TOKEN_SCOPE}, timeout=30)
    if not getattr(r, "ok", False):
        try:
            code = str((r.json() or {}).get("error") or "")
        except Exception:  # noqa: BLE001
            code = ""
        raise RuntimeError(f"Pair token rejected: HTTP {getattr(r, 'status_code', '?')} {code}".strip())
    return str(r.json()["access_token"])


def check_console_rights(ctx: Context) -> list:
    from glorfindel.providers.azure import restore_rights as rr
    cid = (ctx.env.get("EREGION_CONSOLE_AZURE_CLIENT_ID") or "").strip()
    sec = (ctx.env.get("EREGION_CONSOLE_AZURE_CLIENT_SECRET") or "").strip()
    if not cid or not sec:
        return [line(bs.FAIL, "Permissions · console: credential pair missing, no checks run")]
    if not (ctx.vault and ctx.staging):
        return [line(bs.FAIL, (
            "Permissions · console: the vault or staging account is missing from the "
            "workstation config (restore_staging_storage)"
        ))]
    try:
        token = pair_token(ctx.env.get("AZURE_TENANT_ID", ""), cid, sec)
    except Exception as e:  # noqa: BLE001
        return [line(bs.FAIL, f"Permissions · console: {bs.scrub(str(e))[:200]}")]
    got = rr.restore_rights(token, rr.restore_scopes(ctx.sub, ctx.rg, ctx.target, ctx.vault_rg or ctx.rg,
                                                     ctx.vault, ctx.staging))
    if not got.get("readable"):
        return [line(bs.WARN, f"Permissions · console: unreadable ({got.get('error')}) — restore checks them again")]
    out = [line(bs.FAIL, f"Permissions · console: missing {m['action']} on {rr.RESTORE_SCOPE_NAMES.get(m['where'], m['where'])} (role “{m['role']}”, {OPERATIONS})") for m in got.get("missing") or []]
    if not got.get("run_command"):
        out.append(line(bs.FAIL, (
            f"Permissions · console: missing neutralization permission ({rr.RESTORE_RUN_COMMAND} on the target, "
            f"role “Eregion Glorfindel Restore Neutralize”, {PRE_SEC17})"
        )))
    if not out:
        out.append(line(bs.OK, "Permissions · console: restore (vault, VM, staging account) and neutralization"))
    return out


def _principal_rights(ctx: Context, who: str, module: str, needs: list, hint: str = "") -> list:
    oid = bs.tf_output(module, "principal_id")
    if not bs.GUID.fullmatch(oid or ""):
        return [line(bs.FAIL, (
            f"Permissions · {who}: cannot read its identity (terraform output principal_id in "
            f"infra/{module})"
        ))]
    assignments = bs.az_json(["role", "assignment", "list", "--assignee", oid, "--all", "--include-inherited"]) or []
    roles = role_permissions(assignments)
    scopes = ctx.scopes()
    missing: dict[str, list[str]] = {}
    for what, where, action in needs:
        if not held_by_assignments(assignments, roles, scopes[where], action):
            missing.setdefault(what, []).append(action)
    if missing:
        unread = any("/providers/microsoft.management/managementgroups/" in str(a.get("scope") or "").lower()
                     for a in assignments)
        note = (" (management group assignments are not included. Check them manually)"
                if unread else "")
        return [line(bs.FAIL, f"Permissions · {who}: {what} requires {', '.join(actions)}{note}{hint}")
                for what, actions in missing.items()]
    said = ", ".join(dict.fromkeys(w for w, _, _ in needs))
    return [line(bs.OK, f"Permissions · {who}: {said}")]


def check_h0_rights(ctx: Context) -> list:
    return _principal_rights(ctx, "Imladris", "glorfindel-host", h0_needs())


def check_orodruin_rights(ctx: Context) -> list:
    """Orodruin's rights on the target, needed only when it is enrolled (PFO1, #2157): Orodruin gets
    them VM by VM, on the enrolled VMs alone, by design — a VM without the tag (bree, the ephemeral
    ones) never has them, and no injector aims at it. Its tags unread: read as before, never a false ✓."""
    if ctx.enrolled is False:
        return [line(bs.OK, (
            f"Permissions · Orodruin: {ctx.target} not enrolled (no {TARGET_TAG} tag), no injector "
            f"aims at it — its rights are not needed"
        ))]
    hint = (f" — {ctx.target} is enrolled: {ORODRUIN_LOCK} (by the maintainer) reads the enrolled VMs "
            f"again and grants them" if ctx.enrolled else "")
    return _principal_rights(ctx, "Orodruin", "orodruin", ORODRUIN_NEEDS, hint)


def check_drifts(ctx: Context) -> list:
    from glorfindel.providers.azure.restore_rights import RESTORE_RUN_COMMAND, action_held
    out = []
    found = bs.az_json(["role", "definition", "list", "--name", RESTORE_ROLE, "--custom-role-only", "true"]) or []
    role = next((d for d in found if str(d.get("roleName") or "") == RESTORE_ROLE), None)
    if role is None:
        out.append(line(bs.WARN, f"Drift: role “{RESTORE_ROLE}” is missing from the tenant"))
    elif action_held(list(role.get("permissions") or []), RESTORE_RUN_COMMAND):
        out.append(line(bs.WARN, f"Drift: tenant role “{RESTORE_ROLE}” still grants {RESTORE_RUN_COMMAND} (pre-SEC17) — {PRE_SEC17}"))
    else:
        out.append(line(bs.OK, f"Drift: role “{RESTORE_ROLE}” has no Run Command permission (SEC17)"))
    cid = (ctx.env.get("EREGION_CONSOLE_AZURE_CLIENT_ID") or "").strip()
    if not cid or not ctx.staging:
        out.append(line(bs.FAIL, f"Drift: cannot check “{STAGING_ROLE}” (console credential pair or staging account missing)"))
        return out
    mine = bs.az_json(["role", "assignment", "list", "--assignee", cid, "--all"]) or []
    staging = ctx.scopes()["staging"].lower()
    if any(str(a.get("roleDefinitionName") or "") == STAGING_ROLE and str(a.get("scope") or "").rstrip("/").lower() == staging
           for a in mine):
        out.append(line(bs.OK, f"Drift: “{STAGING_ROLE}” assigned to the console on the staging account"))
    else:
        out.append(line(bs.FAIL, (
            f"Drift: “{STAGING_ROLE}” is not assigned to the console on staging account {ctx.staging}. Restore "
            f"would fail (LinkedAuthorizationFailed) — {OPERATIONS}"
        )))
    return out


CHECKS = (check_h0, check_cd, check_workstation, check_orodruin, check_pairs)
TARGET_CHECKS = (check_target_on_h0, check_calm, check_restore_first, check_point, check_console_rights,
                 check_h0_rights, check_orodruin_rights, check_drifts)


def _safe(check, ctx: Context) -> list:
    try:
        return check(ctx)
    except Exception as e:  # noqa: BLE001 — a check that breaks is a ✗, never a success
        name = check.__name__.removeprefix("check_").replace("_", " ")
        return [line(bs.FAIL, f"{name}: unreadable ({type(e).__name__}: {bs.scrub(str(e))[:200]})")]


H0_UNPINNED = "Imladris: host key fingerprint not verified (HOST_SSH_FINGERPRINT): nothing sent"
# What reaches Imladris by ssh: none of it without its host key verified (the make targets included). Through
# make, `bench-preflight` waits on `imladris-known` (SEC-C): without HOST_SSH_FINGERPRINT it does not start,
# and the options are always pinned. This check stays for the script run by hand with options of its own,
# as in bench_shared.read_h0, bench_run and bench_snapshot.
H0_CHECKS = ("check_h0", "check_cd", "check_target_on_h0")


def preflight(ctx: Context) -> list:
    lines: list = []
    h0_pinned = bs.host_key_pinned(bs.ssh_argv("BENCH_H0_SSH", ctx.env))
    if not h0_pinned:
        lines.append(line(bs.FAIL, H0_UNPINNED))
    for check in CHECKS:
        if h0_pinned or check.__name__ not in H0_CHECKS:
            lines += _safe(check, ctx)
    if not ctx.sub:
        lines.append(line(bs.FAIL, "Target: AZURE_SUBSCRIPTION_ID is empty (.envrc)"))
        return lines
    try:
        resolve_vault(ctx)
    except Exception as e:  # noqa: BLE001
        lines.append(line(bs.FAIL, f"Workstation config: unreadable ({type(e).__name__})"))
    located = _safe(locate_target, ctx)
    lines += located
    if not ctx.rg:
        lines.append(line(bs.FAIL, "Target checks: skipped because the VM could not be located"))
        return lines
    for check in TARGET_CHECKS:
        if h0_pinned or check.__name__ not in H0_CHECKS:
            lines += _safe(check, ctx)
    return lines


def render(target: str, lines: list) -> tuple[str, int]:
    n = {m: sum(1 for mk, _ in lines if mk == m) for m in (bs.OK, bs.WARN, bs.FAIL)}
    out = [f"Bench preflight — {target}"]
    out += [f"  {mark} {text}" for mark, text in lines]
    verdict = ("the run can proceed" if not n[bs.FAIL] else "the run is blocked until every ✗ is resolved")
    out.append(f"Verdict: {n[bs.FAIL]} ✗, {n[bs.WARN]} ⚠, {n[bs.OK]} ✓ — {verdict}")
    return "\n".join(bs.scrub(x) for x in out), 1 if n[bs.FAIL] else 0


def main(argv: list[str] | None = None, env: dict | None = None, now: datetime | None = None) -> int:
    env = dict(os.environ) if env is None else env
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("--target", default=env.get("BENCH_TARGET") or DEFAULT_TARGET)
    p.add_argument("--point-max-h", type=float,
                   default=float(env.get("BENCH_POINT_MAX_H") or POINT_MAX_H))
    p.add_argument("--config", default=str(bs.REPO / "glorfindel-config.yaml"))
    args = p.parse_args(argv)
    target = args.target.strip().lower()
    if not bs.VM_NAME.fullmatch(target):
        print("Invalid TARGET: enter the name of a bench VM", file=sys.stderr)
        return 2
    ctx = Context(target, env, now or datetime.now(timezone.utc), args.point_max_h, args.config)
    text, code = render(target, preflight(ctx))
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
