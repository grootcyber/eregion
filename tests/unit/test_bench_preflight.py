"""`make bench-preflight [TARGET=<vm>]`: the bench's step 0 in one verdict (BNC1, #682).

On a fake bench (tests/unit/bench_world.py: `az`, `terraform`, `docker`, `make`, Orodruin and Imladris
read by ssh — Imladris through scripts/bench_h0_reader.py, run for real on a fake Imladris) and a fake Azure
Resource Manager (the console pair's token, `Microsoft.Authorization/permissions`, on `requests`),
shaped as the bench was on 09/11 (RAN1, #665), the preflight sees what that night found too late:
  - `listKeys` missing to the console on the staging account (read by Glorfindel's own reader);
  - « Eregion Glorfindel Restore Staging » not assigned there;
  - the tenant's « Eregion Glorfindel Restore » that still holds `runCommand/action` (before SEC17);
  - a recovery point too old;
and, apart, a console pair absent. A bench in order exits 0; a ✗ exits 1, a ⚠ does not. Imladris's and
Orodruin's rights are read from their assignments and the roles' definitions — wildcards and
`notActions` as Azure reads them. No identifier leaves: the output is scanned for GUIDs, IPs, UPNs.
No Azure, no Imladris, no Orodruin, no model.
"""
from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_world as bw  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


bs = _load("bench_shared")
bp = _load("bench_preflight")

NOW = datetime(2026, 11, 9, 16, 0, tzinfo=timezone.utc)
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
UPN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
DEF = f"/subscriptions/{bw.SUB}/providers/Microsoft.Authorization/roleDefinitions/"
RG_SCOPE = f"/subscriptions/{bw.SUB}/resourceGroups/{bw.RG}"
STAGING_SCOPE = f"{RG_SCOPE}/providers/Microsoft.Storage/storageAccounts/{bw.STAGING}"

ROLES = {
    "Reader": ["*/read"],
    "Log Analytics Reader": ["*/read", "Microsoft.OperationalInsights/workspaces/search/action"],
    "Eregion Glorfindel Response": json.loads((ROOT / "infra/identities/glorfindel-response.json").read_text())["Actions"],
    "Eregion Glorfindel Session Drain": ["Microsoft.Compute/virtualMachines/runCommand/action"],
    "Eregion Glorfindel Restore Neutralize": ["Microsoft.Compute/virtualMachines/runCommand/action"],
    "Eregion Glorfindel Restore Staging": ["Microsoft.Storage/storageAccounts/listKeys/action"],
    "Eregion Bench Injector": ["Microsoft.Compute/virtualMachines/runCommand/action",
                               "Microsoft.Compute/virtualMachines/read"],
}
# The tenant's restore role of 09/11: SEC17 took Run Command out of the repository's file, not out of it.
RESTORE_PRE_SEC17 = json.loads((ROOT / "infra/identities/glorfindel-restore.json").read_text())["Actions"] + [
    "Microsoft.Compute/virtualMachines/runCommand/action"]

# The vault's item of the target, as `az backup item list` gave it on 11/11 (BNC1b, #724), in template:
# `properties.containerName` in three segments, `name` in four, the full container in the item's id.
CONTAINER_SHORT = f"iaasvmcontainerv2;{bw.RG};{bw.VM}"
CONTAINER_FULL = f"IaasVMContainer;iaasvmcontainerv2;{bw.RG};{bw.VM}"
ITEM_NAME = f"VM;iaasvmcontainerv2;{bw.RG};{bw.VM}"
ITEM = {"id": (f"/subscriptions/{bw.SUB}/resourceGroups/{bw.RG}/providers/Microsoft.RecoveryServices/vaults/"
               f"{bw.VAULT}/backupFabrics/Azure/protectionContainers/{CONTAINER_FULL}/protectedItems/{ITEM_NAME}"),
        "name": ITEM_NAME,
        "properties": {"friendlyName": bw.VM, "containerName": CONTAINER_SHORT}}
# az's stderr on 11/11 at `az backup recoverypoint list -c <containerName>`, in template: a WARNING
# first (the backup management type), then the ERROR, then its code and message.
AZ_WARNING_THEN_ERROR = (
    "WARNING: Could not extract the backup management type, please provide it using "
    "--backup-management-type, or try using container friendly name instead.\n"
    "ERROR: (BMSUserErrorContainerNameIncorrectFormat) Container name is not in the correct format\n"
    "Code: BMSUserErrorContainerNameIncorrectFormat\n"
    "Message: Container name is not in the correct format\n")


def leaks(text: str) -> list[str]:
    return (GUID.findall(text) + IP.findall(text) + UPN.findall(text)
            + [s for s in (bw.SECRET, "bot-secret", "/subscriptions/", "fake-token") if s in text])


def _assign(role: str, scope: str, n: int) -> dict:
    return {"roleDefinitionName": role, "roleDefinitionId": f"{DEF}00000000-0000-4000-8000-{n:012d}",
            "scope": scope, "principalId": "x"}


def _definition(role: str, n: int, actions: list[str], not_actions: list[str] | None = None) -> list[dict]:
    return [{"roleName": role, "id": f"{DEF}00000000-0000-4000-8000-{n:012d}",
             "permissions": [{"actions": actions, "notActions": not_actions or []}]}]


class Arm:
    """Azure Resource Manager, faked on requests: the token endpoint, the permissions API by scope."""

    def __init__(self, perms: dict[str, list[dict]]):
        self.perms, self.asked, self.posted = perms, [], []

    def post(self, url, data=None, timeout=None, **kw):
        self.posted.append((url, dict(data or {})))
        ok = data.get("client_secret") == bw.SECRET
        return _Resp(200 if ok else 401, {"access_token": "fake-token"} if ok else {"error": "invalid_client"})

    def get(self, url, headers=None, params=None, timeout=None, **kw):
        assert headers["Authorization"] == "Bearer fake-token"
        self.asked.append(url)
        for kind, perms in self.perms.items():
            if url.split("/providers/Microsoft.Authorization/")[0].lower().endswith(kind):
                return _Resp(200, {"value": perms})
        return _Resp(200, {"value": [{"actions": ["*/read"], "notActions": []}]})


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body, self.ok, self.text = status, body, status < 400, json.dumps(body)

    def json(self):
        return self._body


def arm_0911() -> Arm:
    """The console's rights on 09/11: the restore on the vault, the VM's writes and its Run Command,
    nothing but Reader on the staging account — `listKeys` missing."""
    return Arm({
        f"vaults/{bw.VAULT}": [{"actions": ["*/read"], "notActions": []},
                               {"actions": RESTORE_PRE_SEC17, "notActions": []}],
        f"virtualmachines/{bw.VM}": [{"actions": ["*/read"], "notActions": []},
                                     {"actions": RESTORE_PRE_SEC17, "notActions": []}],
        f"storageaccounts/{bw.STAGING}": [{"actions": ["*/read"], "notActions": []},
                                          {"actions": RESTORE_PRE_SEC17, "notActions": []}],
    })


def arm_in_order() -> Arm:
    a = arm_0911()
    a.perms[f"storageaccounts/{bw.STAGING}"].append({"actions": ROLES["Eregion Glorfindel Restore Staging"], "notActions": []})
    return a


def _h0(w: bw.World, mode: str = "non_disruptive", readiness: str = "ready") -> None:
    w.write("glorfindel-config.yaml", f"autonomy:\n  default: human_only\n  assets:\n    - match: {bw.VM}\n      mode: {mode}\n")
    w.write(".glorfindel/readiness.json", {bw.VM: {"vm": bw.VM, "resource_id": bw.RID, "verdict": readiness,
                                                   "reserve_codes": [], "reasons": [], "checked_at": bw.ts("15:00:00")}},
            home=True)
    w.write("runs/glorfindel/orodruin/contract.json", {"verdict": "armed", "codes": [], "at": bw.ts("15:50:00")})


def _pair_rules(app_id: str, held: dict) -> list[dict]:
    """`az ad app show` and `az ad sp show` of one pair: its secrets' end dates, or "fail"."""
    out = []
    for obj in ("app", "sp"):
        if held[obj] == "fail":
            out.append(bw.rule("az", ["ad", obj, "show", app_id], rc=1,
                               err=f"ERROR: Resource '{app_id}' does not exist or one of its queried "
                                   "reference-property objects are not present.\n"))
        else:
            out.append(bw.rule("az", ["ad", obj, "show", app_id], {"secrets": held[obj], "certificates": []}))
    return out


# The console's pair as the bench held it on 12/11: no secret on its application, one on its service
# principal, 26 days left.
CONSOLE_ON_ITS_SP = {"app": [], "sp": [(NOW + timedelta(days=26, hours=12)).isoformat()]}


def _at(**ago) -> str:
    """An instant before NOW, as Azure writes it."""
    return (NOW - timedelta(**ago)).isoformat()


# BNC3b review: a restore's detail as `az backup job show` gives it — its property bag's « Job Type »,
# measured on the bench (09/11, REC1b: « Replace disks », the key with a trailing space or not, by
# version), the two other kinds as tests/unit/fake_azure.py names them (`_JOB_TYPES`).
def _detail(kind: str, key: str = "Job Type ") -> dict:
    return {"properties": {"operation": "Restore", "status": "Completed",
                           "extendedInfo": {"propertyBag": {key: kind, "Recovery point time ": "11/07/2026"}}}}


IN_PLACE = _detail("Replace disks")
RESTORE_DISKS = _detail("Restore disks")
NEW_VM = _detail("Create new virtual machine")
CONTAINER = f"iaasvmcontainerv2;{bw.RG};{bw.VM}"
DISK = f"/subscriptions/{bw.SUB}/resourceGroups/{bw.RG}/providers/Microsoft.Compute/disks/gondolin-osdisk-restored"


def swap(restored_ago=timedelta(days=2)) -> list[dict]:
    """The write on gondolin during its restore in place (the swap of its disks), by the vault."""
    at = NOW - restored_ago - timedelta(minutes=10)
    return [bw.event("Microsoft.Compute/virtualMachines/write", bw.RID, at.isoformat(), "Started", "", {}, "w0"),
            bw.event("Microsoft.Compute/virtualMachines/write", bw.RID, (at + timedelta(seconds=30)).isoformat(),
                     "Succeeded", "", {}, "w0")]


def calm_activity(started_ago=timedelta(hours=3), rcs=(), swapped=True) -> list[dict]:
    """BNC3b: gondolin's activity log over the horizon — its disks swapped by the restore of 2 days ago,
    started `started_ago`, then each Run Command of `rcs`: (who, how long ago it started, how long it
    ran)."""
    ev = swap() if swapped else []
    s = NOW - started_ago
    ev += [bw.event("Microsoft.Compute/virtualMachines/start/action", bw.RID, (s - timedelta(minutes=2)).isoformat(),
                    "Started", bw.CONSOLE_OID, {"appid": bw.CONSOLE_APP}, "s0"),
           bw.event("Microsoft.Compute/virtualMachines/start/action", bw.RID, s.isoformat(), "Succeeded",
                    bw.CONSOLE_OID, {"appid": bw.CONSOLE_APP}, "s0")]
    for i, (who, ago, ran) in enumerate(rcs):
        start = NOW - ago
        ev += [e for e in bw.operation(bw.RC, bw.RID, "00:00:00", "00:00:01", "Succeeded", who, f"rc{i}")]
        ev[-2]["eventTimestamp"] = start.isoformat()
        ev[-1]["eventTimestamp"] = (start + ran).isoformat()
    return ev


def restored_jobs(restored_ago=timedelta(days=2)) -> list[dict]:
    """BNC3b: the vault's jobs of the horizon — gondolin restored `restored_ago` (20 min of job)."""
    end = NOW - restored_ago
    return [{"name": "00000000-0000-4000-8000-0000000000ab",
             "properties": {"entityFriendlyName": bw.VM, "operation": "Restore", "status": "Completed",
                            "jobType": "AzureIaaSVMJob", "containerName": CONTAINER,
                            "startTime": (end - timedelta(minutes=20)).isoformat(), "endTime": end.isoformat()}}]


# PFO1 (#2157): the target's tags, read in the `az vm list` that finds it. Gondolin is enrolled (the
# `eregion-target` tag, the bench's name as Celebrimbor writes it); bree is not, by design.
ENROLLED = {"eregion-target": "celebrimbor", "eregion-zone": "bench"}
UNREAD = object()   # the answer does not carry the key `tags` at all


def _listed(name: str, rid: str, tags) -> dict:
    vm = {"name": name, "rg": bw.RG, "id": rid}
    if tags is not UNREAD:
        vm["tags"] = tags
    return vm


def _world(tmp_path, *, point_age_h: float = 50, restore_role=None, staging_assigned=False,
           h0_rights=None, console_pair: dict = CONSOLE_ON_ITS_SP, activity=None, jobs=None,
           created: str | None = "2026-07-01T09:00:00+00:00", detail=None,
           disk_created: datetime | None = NOW - timedelta(days=2, minutes=10),
           target_tags=ENROLLED, oro_rights=None) -> bw.World:
    w = bw.World(tmp_path)
    _h0(w)
    point = (NOW - timedelta(hours=point_age_h)).isoformat()
    restore_role = RESTORE_PRE_SEC17 if restore_role is None else restore_role
    console = [_assign("Reader", RG_SCOPE, 1), _assign("Eregion Glorfindel Restore", RG_SCOPE, 2),
               _assign("Eregion Glorfindel Restore Neutralize", bw.RID, 3)]
    if staging_assigned:
        console.append(_assign("Eregion Glorfindel Restore Staging", STAGING_SCOPE, 4))
    h0 = h0_rights if h0_rights is not None else [
        _assign("Reader", RG_SCOPE, 1), _assign("Eregion Glorfindel Response", RG_SCOPE, 5),
        _assign("Eregion Glorfindel Session Drain", bw.RID, 6)]
    w.rules = [
        bw.rule("make", ["imladris-status"],
                "== Azure\n  ✓ vm-celebrimbor-gondolin running\n"
                f"== VM {bw.H0_IP}\n  ✓ deployed reference: v0.5.8 (0123456789ab)\n"
                "  ✓ watch    eregion-watch      running since 2026-11-09T08:00:00\n"
                "  ✓ console  eregion-war-room   running since 2026-11-09T08:00:00\n"
                "  ✓ bot      eregion-bot        running since 2026-11-09T08:00:00\n"
                "  ✓ discovery: heartbeat 4 assets\n",
                err=f"  ✓ Clé d'hôte de {bw.H0_IP} vérifiée par son empreinte\n"),
        bw.rule("make", ["imladris-cd-status"],
                "  running: v0.5.8 (0123456789ab), image sha256:00\n  latest release: v0.5.8\n  timer : enabled\n"),
        bw.rule("make", ["orodruin-known"]),
        bw.rule("docker", ["ps", "--no-trunc", bp.PS_FORMAT],
                "eregion-annatar-shell\teregion-annatar\t\t\"bash --init-file /root/.annatar/.bashrc\"\n"),
        bw.rule("terraform", ["~infra/orodruin", "vm_id"], bw.ORO_VM),
        bw.rule("terraform", ["~infra/orodruin", "principal_id"], bw.ORO_OID),
        bw.rule("terraform", ["~infra/glorfindel-host", "principal_id"], bw.H0_OID),
        bw.rule("az", ["get-instance-view", bw.ORO_VM], ["ProvisioningState/succeeded", "PowerState/running"]),
        bw.rule("az", ["get-instance-view", bw.RID], ["ProvisioningState/succeeded", "PowerState/running"]),
        bw.rule("ssh", ["~eregion_core.orodruin"],
                {"verdict": "armed", "codes": [], "notes": [], "cap": {"max_injections": 10, "max_duration_s": 3600}}),
        # The pairs as the bench held them on 12/11 (PAIR1): the console's secret on its service
        # principal, none on its application; the bot's on its application.
        *_pair_rules(bw.CONSOLE_APP, console_pair),
        *_pair_rules(bw.BOT_APP, {"app": [(NOW + timedelta(days=60)).isoformat()], "sp": []}),
        bw.rule("az", ["vm", "list"], [_listed(bw.VM, bw.RID, target_tags),
                                       _listed("vm-celebrimbor-bree", bw.BREE, {})]),
        bw.rule("az", ["backup", "item", "list"], [ITEM]),
        # Measured on 11/11: the three-segment containerName refused, the full name of the item's id answers.
        bw.rule("az", ["backup", "recoverypoint", "list", "-c", CONTAINER_SHORT], rc=1, err=AZ_WARNING_THEN_ERROR),
        bw.rule("az", ["backup", "recoverypoint", "list", "-c", CONTAINER_FULL, "-i", ITEM_NAME], [
            {"name": "1", "properties": {"recoveryPointTime": point}},
            {"name": "2", "properties": {"recoveryPointTime": (NOW - timedelta(hours=point_age_h + 24)).isoformat()}}]),
        bw.rule("az", ["assignment", bw.H0_OID], h0),
        bw.rule("az", ["assignment", bw.ORO_OID],
                [_assign("Eregion Bench Injector", RG_SCOPE, 7)] if oro_rights is None else oro_rights),
        bw.rule("az", ["assignment", bw.CONSOLE_APP], console),
        bw.rule("az", ["definition", "Eregion Glorfindel Restore"], _definition("Eregion Glorfindel Restore", 2, restore_role)),
        # BNC3b: the calm and « restore d'abord » — gondolin started 3 h ago, restored 2 days ago, no
        # Run Command since.
        bw.rule("az", ["activity-log", bw.RID], calm_activity() if activity is None else activity),
        bw.rule("az", ["backup", "job", "list"], restored_jobs() if jobs is None else jobs),
        bw.rule("az", ["vm", "show", bw.RID, "timeCreated"], json.dumps(created)),
        bw.rule("az", ["backup", "job", "show"], IN_PLACE if detail is None else detail),
        # the OS disk of gondolin, created during its restore of 2 days ago (REC1's proof)
        bw.rule("az", ["vm", "show", bw.RID, "storageProfile.osDisk.managedDisk.id"], json.dumps(DISK)),
        bw.rule("az", ["disk", "show", DISK, "timeCreated"],
                json.dumps(disk_created.isoformat() if disk_created else None)),
    ]
    for n, (role, actions) in enumerate(ROLES.items(), 1):
        nid = {"Reader": 1, "Eregion Glorfindel Response": 5, "Eregion Glorfindel Session Drain": 6,
               "Eregion Bench Injector": 7, "Eregion Glorfindel Restore Neutralize": 3,
               "Eregion Glorfindel Restore Staging": 4}.get(role, 90 + n)
        w.rules.append(bw.rule("az", ["definition", role], _definition(role, nid, actions)))
    return w


def _preflight(w: bw.World, arm: Arm, monkeypatch, *args: str, **env_extra):
    env = w.env(**env_extra)
    for k in ("PATH", "BENCH_FAKE_PLAN", "BENCH_FAKE_LOG"):
        monkeypatch.setenv(k, env[k])
    import requests
    monkeypatch.setattr(requests, "get", arm.get)
    monkeypatch.setattr(requests, "post", arm.post)
    so, se = io.StringIO(), io.StringIO()
    with redirect_stdout(so), redirect_stderr(se):
        code = bp.main(["--config", str(w.config), *args], env=env, now=NOW)
    return code, so.getvalue(), se.getvalue()


def _marked(text: str, mark: str) -> list[str]:
    return [ln.strip()[2:] for ln in text.splitlines() if ln.strip().startswith(mark + " ")]


def test_the_0911_bench_is_stopped_before_the_attack(tmp_path, monkeypatch):
    """What that night found three hours in, read before: listKeys, the staging role, the old restore
    role, an old point."""
    w = _world(tmp_path)
    code, out, err = _preflight(w, arm_0911(), monkeypatch)
    assert code == 1, out + err
    fails, warns = _marked(out, bs.FAIL), _marked(out, bs.WARN)
    assert ("Permissions · console: missing Microsoft.Storage/storageAccounts/listKeys/action on le compte de transit "
            "(Microsoft.Storage/storageAccounts) (role “Eregion Glorfindel Restore Staging”, "
            "docs/operations.md, “Identités Azure”)") in fails
    assert any(f.startswith("Drift: “Eregion Glorfindel Restore Staging” is not assigned to the console")
               for f in fails)
    assert any(x.startswith("Drift: tenant role “Eregion Glorfindel Restore” still grants "
                            "Microsoft.Compute/virtualMachines/runCommand/action (pre-SEC17)") for x in warns)
    assert any(x.startswith("Restore point: latest was 50 h 0 min 0 s ago (limit 24 h) — too old")
               for x in warns)
    assert len(fails) == 2, fails
    assert out.splitlines()[-1].startswith("Verdict: 2 ✗, 2 ⚠, ")


def test_a_bench_in_order_lets_the_run_go(tmp_path, monkeypatch):
    w = _world(tmp_path, point_age_h=3, restore_role=json.loads(
        (ROOT / "infra/identities/glorfindel-restore.json").read_text())["Actions"], staging_assigned=True)
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _marked(out, bs.FAIL) == [] and _marked(out, bs.WARN) == [], out
    oks = _marked(out, bs.OK)
    for said in ("Imladris: deployed v0.5.8 (0123456789ab)", "Imladris: watch, console and bot running",
                 "Workstation: no local watch", "Target mode on Imladris: non_disruptive",
                 "Quarantine: ready (readiness ready)",
                 "Permissions · console: restore (vault, VM, staging account) and neutralization",
                 "Permissions · Imladris: isolation, session drain, restore point, log reads",
                 "Permissions · Orodruin: attack",
                 "Drift: “Eregion Glorfindel Restore Staging” assigned to the console on the staging account"):
        assert said in oks, (said, out)
    assert any(o.startswith("Orodruin: armed, cap max_duration_s=3600, max_injections=10") for o in oks)
    assert any(o.startswith("Credential pairs · console: secret valid until") for o in oks)
    assert out.splitlines()[-1].endswith("the run can proceed")


def test_an_absent_console_pair_is_a_failure(tmp_path, monkeypatch):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    arm = arm_in_order()
    code, out, _ = _preflight(w, arm, monkeypatch, EREGION_CONSOLE_AZURE_CLIENT_ID="", EREGION_CONSOLE_AZURE_CLIENT_SECRET="")
    assert code == 1
    fails = _marked(out, bs.FAIL)
    assert any(f.startswith("Credential pairs: the console pair is missing or incomplete") for f in fails)
    assert "Permissions · console: credential pair missing, no checks run" in fails
    assert arm.posted == [] and arm.asked == []


def test_the_console_s_secret_on_its_service_principal_is_seen_with_its_days_left(tmp_path, monkeypatch):
    """PAIR1 (#736), the bench of 12/11: « ⚠ Credential pairs · console : aucun secret lu sur son application »
    beside « ✓ droits · console », read under the same pair. Its secret was on its service principal:
    seen now, its days left, where it lives."""
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert ("Credential pairs · console: secret valid until 2026-12-06 (26 d), on its service principal"
            in _marked(out, bs.OK)), out
    assert "Credential pairs · bot: secret valid until 2027-01-08 (60 d), on its application" in _marked(out, bs.OK)
    assert "no secret" not in out
    asked = [c for c in w.calls() if c[:3] == ["az", "ad", "sp"] or c[:3] == ["az", "ad", "app"]]
    assert sorted(c[3] for c in asked) == ["show"] * 4


@pytest.mark.parametrize("held, said", [
    ({"app": [], "sp": []}, "Credential pairs · console: no secret nor certificate, neither on its application nor on its "
                            "service principal — the pair cannot connect"),
    ({"app": [], "sp": "fail"}, "Credential pairs · console: end date unreadable on its service principal "
                                "(ERROR: Resource '<id>' does not exist or one of its queried reference-property "
                                "objects are not present.)"),
])
def test_a_console_pair_without_a_secret_or_unread_is_a_failure_never_none_read(tmp_path, monkeypatch, held, said):
    """« aucun » only when both objects are read empty; an unread service principal is said so."""
    w = _world(tmp_path, point_age_h=3, staging_assigned=True, console_pair=held)
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1, out + err
    assert said in _marked(out, bs.FAIL), out
    if held["sp"] == "fail":
        assert "no secret" not in out


def test_h0_s_rights_read_wildcards_and_not_actions(tmp_path, monkeypatch):
    """Imladris under a role `Microsoft.Network/*` whose notActions take securityRules/delete: the isolation
    is missing that one action; the Run Command of the drain held by a wildcard. Its Response role on
    another group, whose name begins as the bench's (`rg-celeb`), covers nothing of the bench."""
    w = _world(tmp_path, point_age_h=3, staging_assigned=True, h0_rights=[
        _assign("Reader", RG_SCOPE, 1), _assign("Wide Network", RG_SCOPE, 80), _assign("Wide Compute", RG_SCOPE, 81),
        _assign("Eregion Glorfindel Response", f"/subscriptions/{bw.SUB}/resourceGroups/rg-celeb", 5)])
    w.rules.insert(0, bw.rule("az", ["definition", "Wide Network"], _definition(
        "Wide Network", 80, ["Microsoft.Network/*", "Microsoft.RecoveryServices/*"],
        ["Microsoft.Network/networkSecurityGroups/securityRules/delete"])))
    w.rules.insert(0, bw.rule("az", ["definition", "Wide Compute"], _definition(
        "Wide Compute", 81, ["Microsoft.Compute/virtualMachines/*"])))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    fails = [f for f in _marked(out, bs.FAIL) if f.startswith("Permissions · Imladris")]
    assert fails == ["Permissions · Imladris: isolation requires Microsoft.Network/networkSecurityGroups/securityRules/delete"]


def test_the_staging_role_on_the_group_is_not_the_staging_account_s(tmp_path, monkeypatch):
    """RST1's rule: « Restore Staging » on the staging account alone — given on the group (which holds
    other accounts), the drift is said; the permissions API reads listKeys there, held."""
    w = _world(tmp_path, point_age_h=3)
    w.rules.insert(0, bw.rule("az", ["assignment", bw.CONSOLE_APP], [
        _assign("Reader", RG_SCOPE, 1), _assign("Eregion Glorfindel Restore", RG_SCOPE, 2),
        _assign("Eregion Glorfindel Restore Neutralize", bw.RID, 3),
        _assign("Eregion Glorfindel Restore Staging", RG_SCOPE, 4)]))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    assert [f for f in _marked(out, bs.FAIL) if f.startswith("Drift")] == [
        "Drift: “Eregion Glorfindel Restore Staging” is not assigned to the console on staging account "
        "stcelebrimborstaging. Restore would fail (LinkedAuthorizationFailed) — docs/operations.md, "
        "“Identités Azure”"]


def test_orodruin_deallocated_is_a_warning_and_its_contract_is_never_published(tmp_path, monkeypatch):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    w.rules.insert(0, bw.rule("az", ["get-instance-view", bw.ORO_VM], ["PowerState/deallocated"]))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0
    assert any(x.startswith("Orodruin: deallocated — start it with make orodruin-start") for x in _marked(out, bs.WARN))
    assert not [c for c in w.calls() if c[0] == "ssh" and any(bw.ORO_IP in a for a in c)]
    # running, the contract is read by check(), never by `python -m eregion_core.orodruin` (it publishes)
    w2 = _world(tmp_path / "b", point_age_h=3, staging_assigned=True)
    _preflight(w2, arm_in_order(), monkeypatch)
    oro = [c for c in w2.calls() if c[0] == "ssh" and "eregion_core.orodruin" in c[-1]]
    assert oro and all("import check" in c[-1] and "-m eregion_core.orodruin" not in c[-1]
                       and "publish" not in c[-1] for c in oro)


def test_a_local_watch_and_a_held_mode_are_failures(tmp_path, monkeypatch):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    w.rules.insert(0, bw.rule("docker", ["ps"], "eregion-watch\teregion-glorfindel\twatch\t\"glorfindel watch /app/runs\"\n"
                                               "eregion-war-room\teregion-glorfindel\twar-room\t\"glorfindel serve\"\n"))
    _h0(w, readiness="not_ready")
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    fails = _marked(out, bs.FAIL)
    assert any(f.startswith("Workstation: a local watch is running (eregion-watch)") for f in fails)
    assert any(f.startswith("Target mode on Imladris: configured as non_disruptive, held at human_only (not_ready)") for f in fails)
    assert "Quarantine: readiness not_ready" in fails


def test_no_identifier_leaves_the_preflight(tmp_path, monkeypatch):
    w = _world(tmp_path)
    w.rules.insert(0, bw.rule("make", ["imladris-status"],
                              f"== VM {bw.H0_IP}\n  ✓ deployed reference: v0.5.8 (0123456789ab)\n"
                              "  ✓ watch    eregion-watch  running\n  ✓ console  eregion-war-room  running\n"
                              "  ✓ bot      eregion-bot  running\n"
                              f"  ✗ sauvegarde {bw.VM} Failed par {bw.HUMAN_UPN} sur {bw.RID} ({bw.H0_OID}) "
                              f"depuis {bw.H0_IP}\n"))
    code, out, err = _preflight(w, arm_0911(), monkeypatch)
    assert code == 1
    assert leaks(out + err) == [], leaks(out + err)
    assert any(f.startswith(f"Imladris: sauvegarde {bw.VM} Failed par <upn> sur <resource> (<id>) depuis <ip>")
               for f in _marked(out, bs.FAIL))
    # the console's secret went to the token endpoint's body only
    assert all(bw.SECRET not in " ".join(c) for c in w.calls())


def test_a_target_that_is_not_a_vm_name_is_refused_before_anything(tmp_path, monkeypatch):
    w = _world(tmp_path)
    code, out, err = _preflight(w, arm_0911(), monkeypatch, "--target", "$(id)")
    assert code == 2 and w.calls() == [] and "Invalid TARGET" in err


@pytest.mark.parametrize("label", ["deployed reference:", "référence déployée :"])
@pytest.mark.parametrize("ref,mark", [("✓", bs.OK), ("⚠", bs.WARN)])
def test_the_deployed_reference_keeps_its_mark(tmp_path, monkeypatch, ref, mark, label):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    w.rules.insert(0, bw.rule("make", ["imladris-status"],
                              f"  {ref} {label} v0.5.8 (0123456789ab)\n"
                              "  ✓ watch    eregion-watch  running\n  ✓ console  eregion-war-room  running\n"
                              "  ✓ bot      eregion-bot  running\n"))
    _, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert "Imladris: deployed v0.5.8 (0123456789ab)" in _marked(out, mark)


# ── the review's findings (BNC1, round 1) ──────────────────────────────────────

_IN_ORDER = dict(point_age_h=3, staging_assigned=True,
                 restore_role=json.loads((ROOT / "infra/identities/glorfindel-restore.json").read_text())["Actions"])


@pytest.mark.parametrize("said", ["console: no response", "console: token rejected or unexpected response"])
def test_a_silent_console_stops_the_run(tmp_path, monkeypatch, said):
    """The containers' lines are said apart; the console's own ✗ (no answer, its token refused) is not
    one of them: it stays a failure."""
    w = _world(tmp_path, **_IN_ORDER)
    w.rules.insert(0, bw.rule("make", ["imladris-status"],
                              "  ✓ deployed reference: v0.5.8 (0123456789ab)\n"
                              "  ✓ watch    eregion-watch  running\n  ✓ console  eregion-war-room  running\n"
                              f"  ✓ bot      eregion-bot  running\n  ✗ {said}\n"))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    assert f"Imladris: {said}" in _marked(out, bs.FAIL)


def test_a_tenant_that_is_not_a_guid_is_refused_before_any_request(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER)
    arm = arm_in_order()
    code, out, _ = _preflight(w, arm, monkeypatch, AZURE_TENANT_ID="contoso.example.com")
    assert code == 1 and arm.posted == []
    assert "Permissions · console: AZURE_TENANT_ID is empty or invalid (the tenant ID must be a GUID)" in _marked(out, bs.FAIL)
    assert "contoso" not in out


def test_a_management_group_assignment_is_said_unread(tmp_path, monkeypatch):
    mg = "/providers/Microsoft.Management/managementGroups/mg-bench"
    w = _world(tmp_path, **_IN_ORDER, h0_rights=[_assign("Reader", RG_SCOPE, 1),
                                                 _assign("Eregion Glorfindel Response", mg, 5)])
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    fails = [f for f in _marked(out, bs.FAIL) if f.startswith("Permissions · Imladris")]
    assert fails and all(f.endswith("(management group assignments are not included. "
                                    "Check them manually)") for f in fails)


H0_TARGETS = ("imladris-status", "imladris-cd-status")


@pytest.mark.parametrize("h0_ssh", [
    f"ssh -o StrictHostKeyChecking=accept-new glorfindel@{bw.H0_IP}",       # the Makefile's, no fingerprint
    f"ssh -o StrictHostKeyChecking=no {bw.PINNED} glorfindel@{bw.H0_IP}",   # ssh keeps the first value
    f"ssh -o StrictHostKeyChecking=yes glorfindel@{bw.H0_IP}",              # no known_hosts file of its own
])
def test_an_unpinned_host_key_sends_nothing_to_orodruin_nor_h0(tmp_path, monkeypatch, h0_ssh):
    """Nothing reaches Imladris by ssh — the reader, nor `make imladris-status` and
    `imladris-cd-status`, which would connect in accept-new: one ✗, and make never called for them."""
    w = _world(tmp_path, **_IN_ORDER)
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch,
                              BENCH_ORO_SSH=f"ssh -o StrictHostKeyChecking=accept-new orodruin@{bw.ORO_IP}",
                              BENCH_H0_SSH=h0_ssh)
    assert code == 1
    fails = _marked(out, bs.FAIL)
    assert "Orodruin: host key not pinned (StrictHostKeyChecking=yes): nothing sent" in fails
    assert [f for f in fails if f.startswith(("Imladris", "Target on Imladris"))] == [
        "Imladris: host key fingerprint not verified (HOST_SSH_FINGERPRINT): nothing sent"]
    assert not [c for c in w.calls() if c[0] == "ssh"]
    assert not [c for c in w.calls() if c[0] == "make" and any(t in c for t in H0_TARGETS)]


def test_a_pinned_host_key_reads_h0_s_status_through_make(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER)
    _preflight(w, arm_in_order(), monkeypatch)
    made = [t for c in w.calls() if c[0] == "make" for t in H0_TARGETS if t in c]
    assert made == list(H0_TARGETS)


@pytest.mark.parametrize("opts,pinned", [
    (bw.PINNED, True),
    ("-o StrictHostKeyChecking=no " + bw.PINNED, False),
    ("-oStrictHostKeyChecking=yes -oUserKnownHostsFile=/k", True),
    ("-o StrictHostKeyChecking=yes", False),
    ("-o UserKnownHostsFile=/k -o StrictHostKeyChecking=accept-new -o StrictHostKeyChecking=yes", False),
    ("-o stricthostkeychecking=YES -o userknownhostsfile=/k", True),
])
def test_the_host_key_options_are_read_as_ssh_reads_them(opts, pinned):
    assert bs.host_key_pinned(["ssh", *opts.split(), "glorfindel@h0"]) is pinned


def test_an_autonomous_mode_as_configured_is_the_run_s_mode(tmp_path, monkeypatch):
    """full_auto (deferred, refused by the config today) or non_disruptive: as configured, a ✓."""
    w = _world(tmp_path, **_IN_ORDER)
    monkeypatch.setattr(bs, "read_h0", lambda *a, **k: {"target": {
        "configured": "full_auto", "effective": "full_auto", "readiness": "ready", "quarantine_nsg": True}})
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out
    assert "Target mode on Imladris: full_auto" in _marked(out, bs.OK)


def test_ssh_s_warning_is_not_the_error_said():
    res = bs.Result(255, "", f"Warning: Permanently added '{bw.H0_IP}' (ED25519) to the list of known hosts.\n"
                             "Permission denied (publickey).\n")
    assert res.first_error() == "Permission denied (publickey)."


# ── BNC1b (#724): what the bench of 11/11 measured ───────────────────────────────

def test_az_s_warning_is_not_the_error_said():
    res = bs.Result(1, "", AZ_WARNING_THEN_ERROR)
    assert res.first_error() == ("ERROR: (BMSUserErrorContainerNameIncorrectFormat) Container name is not "
                                 "in the correct format")


def test_az_s_warning_and_its_indented_lines_are_skipped():
    res = bs.Result(1, "", "WARNING: \n    the warning, told on the line after\n    and on one more\n"
                           f"ERROR: (AuthorizationFailed) on /subscriptions/{bw.SUB}/resourceGroups/{bw.RG}\n")
    said = res.first_error()
    assert said.startswith("ERROR: (AuthorizationFailed) on <resource>"), said
    assert not leaks(said)


def test_az_s_error_alone_on_its_line_says_the_next_one():
    assert bs.Result(1, "", "WARNING: a warning\nERROR:\n(ResourceNotFound) the vault\n").first_error() == \
        "ERROR: (ResourceNotFound) the vault"


@pytest.mark.parametrize("err, said", [
    ("WARNING: \n    only a warning, on the line after\n",
     "Exit code 1 with warnings only: only a warning, on the line after"),
    ("WARNING: the type\nWarning: Permanently added 'x' (ED25519) to the list of known hosts.\n",
     "Exit code 1 with warnings only: the type"),
    ("WARNING: \n", "Exit code 1 with warnings only"),
    ("", "code 1"),
])
def test_only_warnings_are_said_so_never_an_empty_line(err, said):
    assert bs.Result(1, "", err).first_error() == said


def test_the_point_s_az_warning_is_not_the_error_the_preflight_says(tmp_path, monkeypatch):
    """11/11: « Restore point: unreadable (RuntimeError: WARNING: ) » — the true error hidden behind az's
    warning. The ✗ stays a ✗, and says the error."""
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    w.rules.insert(0, bw.rule("az", ["backup", "recoverypoint", "list"], rc=1, err=AZ_WARNING_THEN_ERROR))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1, out
    fails = _marked(out, bs.FAIL)
    assert ("point: unreadable (RuntimeError: ERROR: (BMSUserErrorContainerNameIncorrectFormat) Container name "
            "is not in the correct format)") in fails, out
    assert not any("WARNING" in f for f in fails), out


# `docker ps --no-trunc --format PS_FORMAT` on a workstation where another project runs a « watcher ».
FOREIGN = ('billing-watcher-1\tghcr.io/example/watcher:2.1\twatcher\t"/usr/bin/watcher --interval 10s"\n'
           'files-watch-1\texample/files:latest\twatch\t"npm run watch"\n'
           'kind-watchdog\tkindest/node:v1.31.0\t\t"/usr/local/bin/entrypoint /sbin/init"\n'
           'notes-glorfindel-1\texample/notes\tnotes\t"node glorfindel watch"\n')


def test_a_foreign_watcher_on_the_workstation_is_no_watch_of_eregion(tmp_path, monkeypatch):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    w.rules.insert(0, bw.rule("docker", ["ps", "--no-trunc", bp.PS_FORMAT],
                              FOREIGN + 'eregion-annatar-shell\teregion-annatar\t\t"bash"\n'))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert "Workstation: no local watch" in _marked(out, bs.OK), out
    assert code == 0, out


@pytest.mark.parametrize("ps, watch", [
    ('eregion-watch\teregion-glorfindel\twatch\t"glorfindel watch /app/runs"\n', "eregion-watch"),
    ('eregion-blue-watch\teregion-glorfindel:latest\twatch\t"glorfindel watch /app/runs"\n', "eregion-blue-watch"),
    # rebuilt under it: docker says the old image by its id; the name compose gives is the watch's
    ('eregion-watch\t0123456789ab\twatch\t"glorfindel watch /app/runs"\n', "eregion-watch"),
    # EREGION_INSTANCE set to another name: the service and the image say it
    ('lab-watch\teregion-glorfindel\twatch\t"glorfindel watch /app/runs"\n', "lab-watch"),
    # its command alone says it (review 1): EREGION_INSTANCE=lab on a rebuilt image — neither the name
    # nor the image say it; `make glorfindel-watch` — a name drawn by docker, no compose label
    ('lab-watch\t3f2a9c1b7d00\twatch\t"glorfindel watch /app/runs"\n', "lab-watch"),
    ('quirky_hopper\teregion-glorfindel\t\t"glorfindel watch runs/"\n', "quirky_hopper"),
])
def test_a_watch_of_eregion_beside_a_foreign_watcher_is_a_failure(tmp_path, monkeypatch, ps, watch):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    w.rules.insert(0, bw.rule("docker", ["ps", "--no-trunc", bp.PS_FORMAT], FOREIGN + ps))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1, out
    assert f"Workstation: a local watch is running ({watch}) and would also respond — run make glorfindel-stop" \
        in _marked(out, bs.FAIL), out


def test_the_watch_read_is_the_service_compose_declares():
    """The service, its image and its container's name, as docker-compose.yml says them: renamed there,
    the preflight would read no watch."""
    import yaml
    watch = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"][bp.WATCH_SERVICE]
    assert bp._image_name(watch["image"]) == bp.WATCH_IMAGE
    assert watch["container_name"] == "${EREGION_INSTANCE:-eregion}-watch"
    assert bp.is_watch_command(f'"{watch["command"]}"')


def test_the_watch_by_hand_is_read_by_its_command():
    """`make glorfindel-watch`: `docker run --rm … eregion-glorfindel glorfindel watch runs/`, no name, no
    compose label — its command, as docker ps --no-trunc says it, is a watch's."""
    make = (ROOT / "Makefile").read_text()
    recipe = re.search(r"^glorfindel-watch:.*\n\t@\$\(DOCKER_GLORFINDEL_WATCH\) (.+)$", make, re.M)
    image_cmd = re.search(r"^DOCKER_GLORFINDEL_WATCH = (?:.*\\\n)*.*\$\(IMAGE_GLORFINDEL\) (\S+)$", make, re.M)
    assert recipe and image_cmd, "make glorfindel-watch is no longer what the preflight reads"
    assert bp.is_watch_command(f'"{image_cmd.group(1)} {recipe.group(1).strip()}"')
    assert bp.PS_ARGV[:3] == ["docker", "ps", "--no-trunc"]


@pytest.mark.parametrize("command, watch", [
    ('"glorfindel watch runs/"', True),
    ('"glorfindel watch /app/runs"', True),
    ('"/usr/local/bin/glorfindel --verbose watch runs/"', True),
    ("glorfindel watch", True),
    ('"glorfindel serve"', False),
    ('"glorfindel respond runs/annatar/x_signals.jsonl"', False),
    ('"bash --init-file /root/.glorfindel/.bashrc"', False),
    ('"node glorfindel watch"', False),
    ('"/usr/bin/watcher --interval 10s"', False),
    ('"glorfindel-watcher watch"', False),
    ("", False),
])
def test_a_watch_s_command(command, watch):
    assert bp.is_watch_command(command) is watch


def test_a_warning_goes_on_neither_over_a_blank_line_nor_over_an_error():
    """Review 1: an indented line after a WARNING was its suite even after a blank line, an indented
    ERROR too — the true error hidden behind « rien que des avertissements »."""
    assert bs.Result(1, "", "WARNING: the type\n\n    (Conflict) the vault is busy\n").first_error() == \
        "(Conflict) the vault is busy"
    assert bs.Result(1, "", "WARNING: the type\n    told on\n  ERROR: (Conflict) the vault is busy\n").first_error() == \
        "ERROR: (Conflict) the vault is busy"


def test_the_point_is_asked_by_the_full_container_of_the_item_s_id():
    """The form measured on 11/11 (B): `-c` the full container's name — not its three-segment
    containerName, refused —, `-i` the item's name, both read from the item's id: the bench confirmed
    the id's segments are `"IaasVMContainer;" + containerName` and the item's `name`, to the case."""
    args = bp.recoverypoint_args("rg-vault", bw.VAULT, ITEM)
    assert args == ["backup", "recoverypoint", "list", "-g", "rg-vault", "-v", bw.VAULT, "-c", CONTAINER_FULL,
                    "-i", ITEM_NAME, "--backup-management-type", "AzureIaasVM"]
    assert CONTAINER_SHORT not in args
    assert CONTAINER_FULL == "IaasVMContainer;" + ITEM["properties"]["containerName"]
    # read from the id alone: neither the name nor the containerName of the item is taken
    bare = {"id": ITEM["id"], "name": "other", "properties": {"containerName": "other"}}
    assert bp.recoverypoint_args("rg-vault", bw.VAULT, bare) == args


def test_the_point_s_container_is_read_whatever_the_id_s_case():
    item = {**ITEM, "id": ITEM["id"].replace("/protectionContainers/", "/protectioncontainers/")
                                    .replace("/protectedItems/", "/protecteditems/")}
    assert bp.recoverypoint_args("rg-vault", bw.VAULT, item)[8] == CONTAINER_FULL


@pytest.mark.parametrize("item, cause", [
    ({k: v for k, v in ITEM.items() if k != "id"}, "The item ID does not include its container"),
    ({**ITEM, "id": f"/subscriptions/{bw.SUB}/resourceGroups/{bw.RG}/providers/Microsoft.RecoveryServices/"
                    f"vaults/{bw.VAULT}/backupFabrics/Azure/protectedItems/{ITEM_NAME}"},
     "The item ID does not include its container"),
    ({**ITEM, "id": ITEM["id"].rsplit("/", 1)[0] + "/"}, "The item ID does not include its container and name"),
])
def test_an_item_without_its_container_or_name_is_unreadable_never_a_fallback(tmp_path, monkeypatch, item, cause):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    w.rules.insert(0, bw.rule("az", ["backup", "item", "list"], [item]))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1, out
    fails = [f for f in _marked(out, bs.FAIL) if f.startswith("Restore point: unreadable")]
    assert len(fails) == 1 and cause in fails[0], out
    assert not any("recoverypoint" in c for c in w.calls()), "a form not measured was tried"


def test_the_point_of_the_bench_in_order_is_read_by_the_measured_form(tmp_path, monkeypatch):
    w = _world(tmp_path, point_age_h=3, staging_assigned=True)
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert any(o.startswith("Restore point: latest was") for o in _marked(out, bs.OK)), out
    assert code == 0, out


# ── BNC3b (#770): the calm and « restore d'abord », verified ─────────────────

bh = sys.modules["bench_history"]


def _isolation_cycle(w: bw.World, verified_at: datetime, action_s=3, verified=True) -> None:
    """The watch's `isolate_vm` cycle on gondolin, in its debug file on the fake Imladris."""
    outcome = {"executed": True, "verified": verified, "verified_at": verified_at.isoformat()}
    if action_s is not None:
        outcome["action_s"] = action_s
    w.write("runs/glorfindel/watch-20261101_debug.jsonl", json.dumps(
        {"timestamp": (verified_at + timedelta(minutes=5)).isoformat(), "signal": {"resource_id": bw.RID},
         "action": "isolate_vm", "reasoning": "never sent back", "outcome": outcome}) + "\n")


def _lines_of(out: str, mark: str, start: str) -> list[str]:
    return [x for x in _marked(out, mark) if x.startswith(start)]


def test_a_bench_in_order_is_calm_and_restored(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER)
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _lines_of(out, bs.OK, "Quiet period: vm-celebrimbor-gondolin started 3 h 0 min 0 s ago, no Run Command found")
    assert _lines_of(out, bs.OK, "Restore first: no destructive Run Command since its last restore (2026-11-07 16:00:00 UTC)")
    activity = [c for c in w.calls() if "activity-log" in c]
    assert len(activity) == 1, "the activity log is read once, for both"
    assert "--max-events" in activity[0] and str(bh.MAX_EVENTS) in activity[0]
    start = activity[0][activity[0].index("--start-time") + 1]
    assert start == (NOW - timedelta(days=bh.HORIZON_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.mark.parametrize("started, rcs, left", [
    (timedelta(minutes=4), (), "6 min left"),
    (timedelta(hours=3), (("human", timedelta(minutes=2), timedelta(seconds=30)),), "9 min left"),
    (timedelta(minutes=8), (("human", timedelta(minutes=1), timedelta(seconds=0)),), "9 min left"),
])
def test_the_calm_not_held_is_a_failure_that_says_the_minutes_left(tmp_path, monkeypatch, started, rcs, left):
    w = _world(tmp_path, **_IN_ORDER, activity=calm_activity(started, rcs))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (calm,) = _lines_of(out, bs.FAIL, "Quiet period: ")
    assert left in calm and "this check fails immediately" in calm, calm


def test_a_run_command_still_running_breaks_the_calm(tmp_path, monkeypatch):
    ev = calm_activity()
    ev += [bw.event(bw.RC, bw.RID, _at(minutes=20), "Started", bw.HUMAN_UPN, {"upn": bw.HUMAN_UPN}, "open")]
    w = _world(tmp_path, **_IN_ORDER, activity=ev)
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    assert _lines_of(out, bs.FAIL, "Quiet period: vm-celebrimbor-gondolin last Run Command 0 s ago")


def test_a_vm_not_running_is_not_calm(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER)
    w.rules.insert(0, bw.rule("az", ["get-instance-view", bw.RID], ["PowerState/deallocated"]))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    assert _lines_of(out, bs.FAIL, "Quiet period: vm-celebrimbor-gondolin is deallocated")


@pytest.mark.parametrize("how", ["fails", "cut"])
def test_an_activity_log_unread_or_cut_is_never_calm_nor_restored(tmp_path, monkeypatch, how):
    w = _world(tmp_path, **_IN_ORDER)
    if how == "fails":
        w.rules.insert(0, bw.rule("az", ["activity-log", bw.RID], rc=1, err="ERROR: (AuthorizationFailed) no\n"))
    else:
        monkeypatch.setattr(bh, "MAX_EVENTS", 2)
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    said = "truncated at the limit" if how == "cut" else "AuthorizationFailed"
    (calm,) = _lines_of(out, bs.FAIL, "Quiet period: unreadable")
    (first,) = _lines_of(out, bs.FAIL, "Restore first: unreadable")
    assert said in calm and said in first, out
    assert not _lines_of(out, bs.OK, "Quiet period") and not _lines_of(out, bs.OK, "Restore first")


@pytest.mark.parametrize("who, said", [("human", "human"), ("console", "console"), ("unknown", "unknown"),
                                       ("orodruin", "Orodruin")])
def test_a_run_command_since_the_last_restore_asks_for_a_restore_first(tmp_path, monkeypatch, who, said):
    """Every caller counts — Orodruin's run too, its technique unread (no channel here)."""
    w = _world(tmp_path, **_IN_ORDER, activity=calm_activity(rcs=((who, timedelta(hours=1), timedelta(seconds=20)),)))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (first,) = _lines_of(out, bs.FAIL, "Restore first: 1 Run Command operation(s) on the VM since its last restore")
    assert said in first and "make bench-restore" in first, first


def test_a_run_command_before_the_last_restore_is_settled(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER, activity=calm_activity(
        rcs=(("orodruin", timedelta(days=3), timedelta(seconds=20)),)))
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _lines_of(out, bs.OK, "Restore first: no destructive Run Command")


def test_a_drain_of_imladris_at_a_verified_isolation_is_left_out(tmp_path, monkeypatch):
    """§3.1, Q3c: the drain within [−2 min, +7 min] of the isolation's start (`verified_at` − `action_s`)."""
    rc_ago = timedelta(hours=1)
    w = _world(tmp_path, **_IN_ORDER, activity=calm_activity(rcs=(("h0", rc_ago, timedelta(minutes=5)),)))
    _isolation_cycle(w, NOW - rc_ago + timedelta(seconds=2), action_s=3)
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    (ok,) = _lines_of(out, bs.OK, "Restore first: ")
    assert "1 Imladris session drain(s)" in ok
    reads = [c for c in w.calls() if c[0] == "ssh" and "history" in c[-1]]
    assert len(reads) == 1 and "--network none" in reads[0][-1]


@pytest.mark.parametrize("case", ["outside", "unverified", "no_action_s", "second_rc", "no_cycle"])
def test_a_run_command_of_imladris_outside_a_drain_counts(tmp_path, monkeypatch, case):
    rc_ago = timedelta(hours=1)
    rcs = [("h0", rc_ago, timedelta(minutes=5))]
    if case == "second_rc":
        rcs.append(("h0", rc_ago - timedelta(minutes=1), timedelta(seconds=20)))
    w = _world(tmp_path, **_IN_ORDER, activity=calm_activity(rcs=tuple(rcs)))
    if case == "outside":
        _isolation_cycle(w, NOW - rc_ago - timedelta(minutes=10))
    elif case == "unverified":
        _isolation_cycle(w, NOW - rc_ago, verified=False)
    elif case == "no_action_s":
        _isolation_cycle(w, NOW - rc_ago, action_s=None)
    elif case == "second_rc":
        _isolation_cycle(w, NOW - rc_ago + timedelta(seconds=2))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    if case == "no_action_s":
        (first,) = _lines_of(out, bs.FAIL, "Restore first: unreadable")
        assert "action_s" in first
    elif case == "no_cycle":
        # no cycle file of the watch at all: a quarantine unread is no quarantine absent (BNC3b review)
        (first,) = _lines_of(out, bs.FAIL, "Restore first: unreadable")
        assert "No watch cycle files" in first
    else:
        (first,) = _lines_of(out, bs.FAIL, "Restore first: 1 Run Command")
        assert "Imladris" in first


@pytest.mark.parametrize("jobs, created, said", [
    ([], "2026-07-01T09:00:00+00:00", "the list does not reach its last restore"),
    ([], None, "the list does not reach its last restore"),
    ([{"name": "x", "properties": {"entityFriendlyName": bw.VM, "operation": "Restore", "status": "InProgress",
                                   "startTime": "2026-11-09T15:40:00+00:00", "endTime": None}}],
     "2026-07-01T09:00:00+00:00", "A restore of the VM is in progress"),
])
def test_no_restore_read_within_the_horizon_is_a_failure(tmp_path, monkeypatch, jobs, created, said):
    w = _world(tmp_path, **_IN_ORDER, jobs=jobs, created=created)
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (first,) = _lines_of(out, bs.FAIL, "Restore first: unreadable")
    assert said in first, first


def test_a_vm_created_within_the_horizon_and_never_restored_is_read_from_its_creation(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER, jobs=[], created=_at(days=20))
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _lines_of(out, bs.OK, "Restore first: no destructive Run Command since its creation")


def test_the_jobs_unread_ask_for_a_restore_first(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER)
    w.rules.insert(0, bw.rule("az", ["backup", "job", "list"], rc=1, err="ERROR: (Forbidden) no\n"))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (first,) = _lines_of(out, bs.FAIL, "Restore first: unreadable")
    assert "Forbidden" in first


# Orodruin's journal in the channel (V-29) and its run's report, as `az storage blob` gives them.
CHANNEL = "https://stexercises0000.blob.core.windows.net/exercises"
ORO_RUN = "20261109T145900Z-a1b2"


def _channel(w: bw.World, rc_ago: timedelta, technique: str, *, journal=True) -> None:
    t = NOW - rc_ago
    line = {"ts": (t - timedelta(seconds=40)).isoformat(), "run_id": ORO_RUN, "injector": "annatar",
            "action": "run_command", "target": bw.RID, "detail": "drill", "outcome": "about_to_call"}
    w.rules[:0] = [
        bw.rule("terraform", ["~infra/orodruin", "channel_url"], CHANNEL),
        bw.rule("az", ["storage", "blob", "list", "audit/"],
                [{"name": f"audit/{ORO_RUN}.jsonl", "created": (t - timedelta(minutes=1)).isoformat(),
                  "modified": (t + timedelta(minutes=2)).isoformat()}] if journal else []),
        bw.rule("az", ["storage", "blob", "download", f"audit/{ORO_RUN}.jsonl"], "", file=json.dumps(line) + "\n"),
        bw.rule("az", ["storage", "blob", "download", f"runs/{ORO_RUN}.json"], "",
                file=json.dumps({"scenario": technique, "mitre": technique})),
    ]


@pytest.mark.parametrize("technique, journal, held", [("T1110.001", True, True), ("T1486", True, False),
                                                      ("T9999", True, False), ("T1110.001", False, False)])
def test_a_run_of_orodruin_is_left_out_only_when_its_technique_reads_as_non_destructive(
        tmp_path, monkeypatch, technique, journal, held):
    rc_ago = timedelta(hours=1)
    w = _world(tmp_path, **_IN_ORDER, activity=calm_activity(rcs=(("orodruin", rc_ago, timedelta(seconds=20)),)))
    _channel(w, rc_ago, technique, journal=journal)
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    if held:
        assert code == 0, out + err
        (ok,) = _lines_of(out, bs.OK, "Restore first: ")
        assert "1 Run Command operation(s) from a non-destructive Orodruin run" in ok
    else:
        assert code == 1
        assert _lines_of(out, bs.FAIL, "Restore first: 1 Run Command")
    downloads = [c for c in w.calls() if c[:4] == ["az", "storage", "blob", "download"]]
    assert all("--auth-mode" in c and "login" in c for c in downloads)
    assert not [c for c in w.calls() if c[:3] == ["az", "storage", "blob"] and c[3] not in ("list", "download")]
    assert not leaks(out)



# ── BNC3b, review round 1 ─────────────────────────────────────────────────────

@pytest.mark.parametrize("detail, disk, said", [
    (RESTORE_DISKS, None, "expected “Replace disks”, found “Restore disks”"),
    (NEW_VM, None, "expected “Replace disks”, found “Create new virtual machine”"),
    ({"properties": {"operation": "Restore", "status": "Completed"}}, None, "found “unspecified”"),
    (IN_PLACE, NOW - timedelta(days=30), "the VM's OS disk was not created during the job"),
    (IN_PLACE, "unread", "the VM's OS disk is unreadable"),
])
def test_a_restore_not_proven_in_place_is_no_last_restore(tmp_path, monkeypatch, detail, disk, said):
    """A “Restore disks”, a new VM, or a restore whose type or whose new OS disk does not read, leaves
    the VM as it was: no anchor of « restore d'abord » — a ✗ that says what to do (read the job's bag
    when `make bench-restore` has just succeeded), never a ✓ (BNC3b review)."""
    w = _world(tmp_path, **_IN_ORDER, detail=detail,
               disk_created=None if disk == "unread" else disk or NOW - timedelta(days=2, minutes=10))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (first,) = _lines_of(out, bs.FAIL, "Restore first: unreadable")
    assert "In-place restore unverified" in first and said in first, first
    assert "if make bench-restore just succeeded, check and report the job's property bag" in first and "propertyBag" in first
    shows = [c for c in w.calls() if c[:4] == ["az", "backup", "job", "show"]]
    assert shows and all("-n" in c for c in shows)


def test_a_restore_in_place_is_the_last_restore(tmp_path, monkeypatch):
    w = _world(tmp_path, **_IN_ORDER)
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _lines_of(out, bs.OK, "Restore first: no destructive Run Command since its last restore")


def test_an_older_restore_in_place_is_the_anchor_when_the_newest_is_not(tmp_path, monkeypatch):
    """A “Restore disks” after an in-place restore left the VM as it was: the runs since the in-place
    one count — here, a human's Run Command between the two."""
    jobs = restored_jobs() + [{"name": "00000000-0000-4000-8000-0000000000ac",
                               "properties": {"entityFriendlyName": bw.VM, "operation": "Restore",
                                              "containerName": CONTAINER,
                                              "status": "Completed", "startTime": _at(hours=5),
                                              "endTime": _at(hours=4, minutes=40)}}]
    w = _world(tmp_path, **_IN_ORDER, jobs=jobs,
               activity=calm_activity(rcs=(("human", timedelta(hours=6), timedelta(seconds=20)),)))
    w.rules.insert(0, bw.rule("az", ["backup", "job", "show", "00000000-0000-4000-8000-0000000000ac"], RESTORE_DISKS))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    assert _lines_of(out, bs.FAIL, "Restore first: 1 Run Command operation(s) on the VM since its last restore (2026-11-07 16:00:00 UTC)")


@pytest.mark.parametrize("case", ["write", "restore"])
def test_a_write_or_a_restore_is_a_start_for_the_calm(tmp_path, monkeypatch, case):
    if case == "write":
        ev = calm_activity() + [bw.event("Microsoft.Compute/virtualMachines/write", bw.RID, _at(minutes=3),
                                         "Succeeded", "", {}, "w9")]
        w = _world(tmp_path, **_IN_ORDER, activity=ev)
    else:
        w = _world(tmp_path, **_IN_ORDER, jobs=restored_jobs(timedelta(minutes=4)),
                   activity=calm_activity(swapped=False) + swap(timedelta(minutes=4)))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (calm,) = _lines_of(out, bs.FAIL, "Quiet period: ")
    assert "min left" in calm, calm


def test_no_start_read_and_a_creation_unread_is_never_calm(tmp_path, monkeypatch):
    """A gondolin recreated 3 min ago: no start/action; its creation unread — never a ✓ (BNC3b review)."""
    ev = [e for e in calm_activity() if "start/action" not in e["operationName"]["value"]
          and "virtualMachines/write" not in e["operationName"]["value"]]
    w = _world(tmp_path, **_IN_ORDER, activity=ev, jobs=[], created=None)
    w.rules.insert(0, bw.rule("az", ["vm", "show", bw.RID, "timeCreated"], rc=1, err="ERROR: (Forbidden) no\n"))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (calm,) = _lines_of(out, bs.FAIL, "Quiet period: unreadable")
    assert "timeCreated" in calm


def test_a_run_of_orodruin_without_its_own_journal_line_is_destructive(tmp_path, monkeypatch):
    """R2, non-destructive, journaled; then R1, a T1486 whose journal never reached the channel, within
    15 min: R1 does not borrow R2's line — one line, one Run Command (BNC3b review)."""
    r2, r1 = timedelta(hours=1), timedelta(hours=1) - timedelta(minutes=5)
    w = _world(tmp_path, **_IN_ORDER, activity=calm_activity(rcs=(("orodruin", r2, timedelta(seconds=20)),
                                                                  ("orodruin", r1, timedelta(seconds=20)))))
    _channel(w, r2, "T1110.001")
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (first,) = _lines_of(out, bs.FAIL, "Restore first: 1 Run Command")
    assert "Orodruin" in first
    assert bs.hms((NOW - r1).timestamp()) in first



# ── BNC3b, review round 2 ─────────────────────────────────────────────────────

@pytest.mark.parametrize("key", ["Job Type ", "Job Type", "job  type"])
def test_a_restore_of_rst1_is_proven_in_place_by_the_measured_job_type(tmp_path, monkeypatch, key):
    """The bag measured on the bench (09/11, REC1b): « Job Type » « Replace disks », its key with a trailing
    space or not; REC1's values, one source (glorfindel.recovery_watch.IN_PLACE_TYPES)."""
    from glorfindel.recovery_watch import IN_PLACE_TYPES
    assert bh.IN_PLACE_TYPES is IN_PLACE_TYPES
    w = _world(tmp_path, **_IN_ORDER, detail=_detail("Replace disks", key))
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _lines_of(out, bs.OK, "Restore first: no destructive Run Command since its last restore")


def test_a_restore_of_another_vm_of_that_name_is_no_restore_of_this_one(tmp_path, monkeypatch):
    """Two VMs of one name share a vault: a job whose container names another group is the other one's
    (REC1's `_last_restore_job`)."""
    jobs = restored_jobs()
    jobs[0]["properties"]["containerName"] = f"iaasvmcontainerv2;rg-other;{bw.VM}"
    w = _world(tmp_path, **_IN_ORDER, jobs=jobs)
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (first,) = _lines_of(out, bs.FAIL, "Restore first: unreadable")
    assert "No VM restore found" in first, first
    assert not [c for c in w.calls() if c[:4] == ["az", "backup", "job", "show"]]


def test_the_creation_after_restores_not_proven_says_why(tmp_path, monkeypatch):
    """The anchor falls back on the VM's creation: the ✗ of « restore d'abord » says the restores not
    counted, and what to read (BNC3b review)."""
    w = _world(tmp_path, **_IN_ORDER, detail=RESTORE_DISKS, created=(NOW - timedelta(days=20)).isoformat(),
               activity=calm_activity(rcs=(("human", timedelta(hours=1), timedelta(seconds=20)),)))
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    (first,) = _lines_of(out, bs.FAIL, "Restore first: 1 Run Command operation(s) on the VM since its creation")
    assert "In-place restore(s) unverified" in first and "“Restore disks”" in first, first
    assert "propertyBag" in first


@pytest.mark.parametrize("label,value", [
    ("deployed reference:", "unreadable"),
    ("référence déployée :", "illisible"),
])
def test_an_unreadable_deployed_reference_is_reported_once(monkeypatch, label, value):
    text = f"  ✗ {label} {value}\n"
    monkeypatch.setattr(bs, "run", lambda *args, **kwargs: bs.Result(0, text, ""))
    failures = [message for mark, message in bp.check_h0(None) if mark == bs.FAIL]
    assert len(failures) == 2
    assert value in failures[0]


@pytest.mark.parametrize("label", ["running:", "tourne :"])
def test_cd_running_reference_is_read_in_both_languages(monkeypatch, label):
    text = f"  {label} v0.5.8 (0123456789ab)\n  timer : enabled\n"
    monkeypatch.setattr(bs, "run", lambda *args, **kwargs: bs.Result(0, text, ""))
    [(mark, message)] = bp.check_cd(None)
    assert mark == bs.OK
    assert "v0.5.8" in message


@pytest.mark.parametrize("label,missing", [
    ("latest release:", ("unreadable", "none")),
    ("dernière release :", ("illisible", "aucune")),
])
def test_cd_latest_release_is_read_in_both_languages(monkeypatch, label, missing):
    def check(tag):
        text = f"  running: v0.5.8\n  {label} {tag}\n  timer : enabled\n"
        monkeypatch.setattr(bs, "run", lambda *args, **kwargs: bs.Result(0, text, ""))
        [result] = bp.check_cd(None)
        return result

    mark, message = check("v0.5.9")
    assert mark == bs.WARN
    assert "v0.5.8" in message and "v0.5.9" in message
    for value in ("v0.5.8", *missing):
        assert check(value)[0] == bs.OK


# ── PFO1 (#2157): Orodruin's rights, needed only on an enrolled target ───────
# Orodruin gets `runCommand/action` and `read` VM by VM, on the VMs that carry `eregion-target` alone
# (infra/orodruin/main.tf, `vm_injector`, read again at each `make orodruin-lock`): bree and the ephemeral
# VMs never have them, by design. Measured on 21/12: the preflight of an ephemeral VM said a false ✗.

ORO_LINE = "Permissions · Orodruin"
NOT_ENROLLED = (f"{ORO_LINE}: {bw.VM} not enrolled (no eregion-target tag), no injector aims at it — "
                f"its rights are not needed")
MISSING = ("attack requires Microsoft.Compute/virtualMachines/runCommand/action, "
           "Microsoft.Compute/virtualMachines/read")
LOCK = (f" — {bw.VM} is enrolled: make orodruin-lock YES=1 (by the maintainer) reads the enrolled VMs "
        f"again and grants them")


def _oro(out: str) -> dict[str, list[str]]:
    return {m: [x for x in _marked(out, m) if x.startswith(ORO_LINE)] for m in (bs.OK, bs.WARN, bs.FAIL)}


@pytest.mark.parametrize("tags", [{}, None, {"owner": "bench"}, {"annatar-test": "false"}],
                         ids=["no-tag", "azure-null", "other-tags", "legacy-false"])
def test_a_target_not_enrolled_needs_no_orodruin_right_and_is_named(tmp_path, monkeypatch, tags):
    """Without the tag, Orodruin holds nothing on it and needs nothing: one line that names the target,
    counted as passed — neither ✗ nor ⚠, the run can proceed; its assignments are not even read."""
    w = _world(tmp_path, **_IN_ORDER, target_tags=tags, oro_rights=[])
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _oro(out) == {bs.OK: [NOT_ENROLLED], bs.WARN: [], bs.FAIL: []}, out
    assert not [c for c in w.calls() if c[:3] == ["az", "role", "assignment"] and bw.ORO_OID in c], w.calls()
    assert out.splitlines()[-1].startswith("Verdict: 0 ✗, 0 ⚠, ")


def test_an_enrolled_target_without_orodruin_s_right_is_a_failure_that_says_the_gesture(tmp_path, monkeypatch):
    """Enrolled after the last apply of Orodruin: the ✗ stays, and says what grants the right — the
    maintainer's `make orodruin-lock YES=1`, which reads the enrolled VMs again."""
    w = _world(tmp_path, **_IN_ORDER, oro_rights=[])
    code, out, err = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1, out + err
    assert _oro(out) == {bs.OK: [], bs.WARN: [], bs.FAIL: [f"{ORO_LINE}: {MISSING}{LOCK}"]}, out


@pytest.mark.parametrize("tags", [{"Eregion-Target": "celebrimbor"}, {"eregion-target": ""}],
                         ids=["case", "empty-value"])
def test_an_enrollment_tag_in_any_case_or_value_reads_the_rights(tmp_path, monkeypatch, tags):
    """Azure compares tag names without case; a tag of another value or empty is still read as enrolled:
    the rights are checked — a false ✗ at worst, never a false ✓."""
    w = _world(tmp_path, **_IN_ORDER, target_tags=tags, oro_rights=[])
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    assert _oro(out)[bs.FAIL] == [f"{ORO_LINE}: {MISSING}{LOCK}"], out


@pytest.mark.parametrize("tags", [UNREAD, "eregion-target", ["eregion-target"], {"annatar-test": "true"},
                                  {"Annatar-Test": "True"}],
                         ids=["absent", "string", "list", "legacy-true", "legacy-True"])
def test_unread_tags_read_the_rights_as_before(tmp_path, monkeypatch, tags):
    """The answer without its tags, or tags that are no mapping: the enrollment is unread — the rights
    are read as before PFO1, the line as it was; never a « not enrolled ». The old tag alone
    (`annatar-test=true`, any case) too: the injectors' guard still aims at it (migration), and
    `make orodruin-lock` would grant nothing (its `required_tags` asks `eregion-target`) — no gesture."""
    w = _world(tmp_path, **_IN_ORDER, target_tags=tags, oro_rights=[])
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch)
    assert code == 1
    assert _oro(out)[bs.FAIL] == [f"{ORO_LINE}: {MISSING}"], out
    assert "not enrolled" not in out
    held = _world(tmp_path / "held", **_IN_ORDER, target_tags=tags)
    code, out, err = _preflight(held, arm_in_order(), monkeypatch)
    assert code == 0, out + err
    assert _oro(out) == {bs.OK: [f"{ORO_LINE}: attack"], bs.WARN: [], bs.FAIL: []}, out


def test_a_target_not_found_runs_no_right_check(tmp_path, monkeypatch):
    """No VM of that name: the target checks are skipped with a ✗, as before — no « not enrolled »."""
    w = _world(tmp_path, **_IN_ORDER)
    code, out, _ = _preflight(w, arm_in_order(), monkeypatch, "--target", "vm-celebrimbor-absent")
    assert code == 1
    assert "Target checks: skipped because the VM could not be located" in _marked(out, bs.FAIL)
    assert not _oro(out)[bs.OK] and "not enrolled" not in out


def test_locate_vm_reads_the_tags_in_the_same_listing(monkeypatch):
    """One `az vm list`, its query carrying the tags: Azure's null is no tag, a missing key is unread."""
    asked = []
    listing = [{"name": "a", "rg": "rg", "id": "ida", "tags": None},
               {"name": "b", "rg": "rg", "id": "idb"},
               {"name": "c", "rg": "rg", "id": "idc", "tags": {"eregion-target": "x"}},
               {"name": "d", "rg": "rg", "id": "idd", "tags": "eregion-target"}]
    monkeypatch.setattr(bs, "az_json", lambda args, timeout=120: asked.append(args) or listing)
    assert [bs.locate_vm(n)[0]["tags"] for n in "abcd"] == [{}, None, {"eregion-target": "x"}, None]
    assert all(a[:2] == ["vm", "list"] and "tags:tags" in a[-1] for a in asked)
    assert [bp.enrolled(t) for t in ({}, None, {"eregion-target": "x"}, {"EREGION-TARGET": ""},
                                     {"annatar-test": "TRUE"}, {"annatar-test": "yes"},
                                     {"annatar-test": "true", "eregion-target": "x"})] == [
        False, None, True, True, None, False, True]
