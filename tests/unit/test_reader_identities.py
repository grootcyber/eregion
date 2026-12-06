"""FS1d (#1598): the console and the bot only read — their gestures are signed requests, the watch writes.

What the code says of it, before and after the maintainer's gesture (their write roles removed):
- `check_permissions` names the writes an identity holds (``held``): what it needs and what goes beyond;
- the readiness of a console or a bot that still writes says so (``service_still_writes``, information,
  never a hold), and the audit too, with the roles to remove (Response, Session Drain) — never a role to
  grant, never a restore's role before the restore has a path of its own (TOT1): those it keeps, said apart;
- under a reader console, the audit no longer advises granting it the response's role: not checked here;
- a console or a bot without a principal of its own (Imladris: the VM's managed identity, the watch's) is
  no reader: nothing to remove — said, information;
- the direct call (EREGION_ACTION_QUEUE=0) that meets a 403 says why, in the console and in the bot; the
  queue on, never « turn it back on »; a restore's 403, its own sentence;
- the console's and the bot's ids are no longer Glorfindel's own callers (tests/unit/test_azure_roles.py),
  but still the defense's: never a target, marked in Entra's and the Activity Log's rows.

No Azure, no model: the rights API and the CLI are stubbed.
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import types
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

_RID = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm"
_DEALLOCATE = "Microsoft.Compute/virtualMachines/deallocate/action"
_RUN_COMMAND = "Microsoft.Compute/virtualMachines/runCommand/action"
_RULES = "Microsoft.Network/networkSecurityGroups/securityRules/write"
# Placeholders, never real ids.
CONSOLE_APP = "00000000-0000-0000-0000-0000000000a1"   # the console's client id
CONSOLE_SP = "00000000-0000-0000-0000-0000000000a2"    # its service principal
BOT_APP = "00000000-0000-0000-0000-0000000000a3"
WATCH_APP = "00000000-0000-0000-0000-0000000000a4"
WATCH_OID = "00000000-0000-0000-0000-0000000000a5"
ADMIN = "00000000-0000-0000-0000-0000000000a6"
_403 = ("(AuthorizationFailed) The client 'x' with object id 'y' does not have authorization to perform "
        "action 'Microsoft.Network/networkSecurityGroups/securityRules/write'")


def _own_pair(monkeypatch, client_id: str = CONSOLE_APP) -> None:
    """A principal of its own in this process's environment: a complete pair (placeholders)."""
    monkeypatch.setenv("AZURE_CLIENT_ID", client_id)
    monkeypatch.setenv("AZURE_CLIENT_SECRET", "placeholder")
    monkeypatch.setenv("AZURE_TENANT_ID", "00000000-0000-0000-0000-0000000000ff")


def _no_pair(monkeypatch) -> None:
    for name in ("AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_CLIENT_CERTIFICATE_PATH", "AZURE_TENANT_ID"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def console_pair(monkeypatch):
    """This process under the console's own pair, the queue on (its default)."""
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", "console")
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)
    _own_pair(monkeypatch)


@pytest.fixture
def shared_console(monkeypatch):
    """The console on Imladris: the queue on, no pair of its own — the VM's managed identity, the watch's."""
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", "console")
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)
    _no_pair(monkeypatch)


def _connector(monkeypatch, actions: list[str]):
    """An Azure connector whose rights API grants `actions` on every scope."""
    from glorfindel.actions import AzureConnector

    def get(url, params=None, **k):
        return types.SimpleNamespace(ok=True, json=lambda: {"value": [{"actions": actions, "notActions": []}]},
                                     status_code=200, text="")
    fake = types.ModuleType("requests")
    fake.get = get
    monkeypatch.setitem(sys.modules, "requests", fake)
    connector = AzureConnector(dry_run=False)
    monkeypatch.setattr(connector, "_ensure_clients", lambda: None)
    monkeypatch.setattr(connector, "_quarantine_settings", lambda: (True, "rg-sec"))
    monkeypatch.setattr(connector, "_get_vm_nic_targets", lambda rg, vm, **_k: [])
    connector._network = MagicMock()
    connector._credential = MagicMock()
    connector._subscription_id = "s"
    return connector


def test_check_permissions_names_the_writes_the_identity_holds(monkeypatch):
    """M9990, M9998: what it needs and holds, and what goes beyond — a reader holds none."""
    nsg = "Microsoft.Network/networkSecurityGroups/write"         # needed: the quarantine's NSG
    res = _connector(monkeypatch, [nsg, _DEALLOCATE, "Microsoft.Network/*/read"]).check_permissions(_RID)
    assert res["ok"] and res["held"] == sorted([nsg, _DEALLOCATE])   # _DEALLOCATE: beyond the response
    reader = _connector(monkeypatch, ["*/read"]).check_permissions(_RID)
    assert reader["ok"] and reader["held"] == [] and reader["missing"]


def _assess(perms: dict) -> dict:
    from glorfindel.readiness import assess
    c = MagicMock(read_only=False, _subscription_id=None)
    c.vm_os.return_value = "linux"
    c.check_nsg_access.return_value = {"ok": True, "precedence": []}
    c.check_permissions.return_value = perms
    return assess(_RID, c)


def _still(a: dict) -> list[dict]:
    return [r for r in a["reasons"] if r["code"] == "service_still_writes"]


def _removed(fix: str) -> set[str]:
    """The roles a fix asks to remove: those it names in « Remove the …'s write roles (…) »."""
    m = re.search(r"Remove the \w+'s write roles? \(([^)]*)\)", fix)
    assert m, fix
    return {r.strip() for r in m.group(1).split(",")}


_RESTORE_ROLES = {"Eregion Glorfindel Restore", "Eregion Glorfindel Restore Neutralize",
                  "Eregion Glorfindel Restore Staging"}


def test_a_console_that_still_writes_is_said_never_held(console_pair):
    """M9992, M9993: the console's identity holding writes, the queue on — said (information), with the roles
    to remove; the verdict is the one a lean identity gets."""
    perms = {"ok": True, "missing": [], "beyond": [], "held": [_RULES]}
    a = _assess(perms)
    said = _still(a)
    assert said and said[0]["level"] == "info" and _RULES in said[0]["message"]
    assert "console" in said[0]["message"] and "az role assignment delete" in said[0]["fix"]
    assert _removed(said[0]["fix"]) == {"Eregion Glorfindel Response", "Eregion Glorfindel Session Drain"}
    assert "create" not in said[0]["fix"]
    assert a["verdict"] == _assess({"ok": True, "missing": [], "beyond": [], "held": []})["verdict"]
    assert not _still(_assess({"ok": True, "missing": [], "beyond": [], "held": []}))


@pytest.mark.parametrize("pair, flag", [("", ""), ("watch", ""), ("console", "0"), ("bot", "0")])
def test_the_watch_or_the_direct_call_kept_is_not_a_reader(monkeypatch, pair, flag):
    """M9991: the watch writes — never said; with EREGION_ACTION_QUEUE=0 the direct call needs the writes, one
    release (FSD1): not said either — even under a principal of its own."""
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", pair)
    monkeypatch.setenv("EREGION_ACTION_QUEUE", flag)
    _own_pair(monkeypatch)
    assert not _still(_assess({"ok": True, "missing": [], "beyond": [], "held": [_RULES]}))


def test_the_bot_that_still_writes_is_said_with_its_own_variable(monkeypatch):
    from glorfindel.readiness import still_writes
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", "bot")
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)
    _own_pair(monkeypatch, BOT_APP)
    a = _assess({"ok": True, "missing": [], "beyond": [_DEALLOCATE], "held": [_DEALLOCATE, _RULES]})
    assert "GLORFINDEL_BOT_AZURE_CLIENT_ID" in _still(a)[0]["fix"]
    # Said once, as the bot's: never « keep only the response's role » for an identity that only reads.
    assert not [r for r in a["reasons"] if r["code"] == "identity_beyond_response"]
    assert still_writes({"ok": False, "error": "x"}) == ("", [])


def _audit_check(perms: dict):
    from glorfindel.audit import _check_permissions
    c = MagicMock(read_only=False)
    c.check_permissions.return_value = perms
    return _check_permissions(_RID, c)


def test_the_audit_says_a_console_that_still_writes(console_pair):
    """M9995: a warning, the roles to remove — never « Grant »."""
    check = _audit_check({"ok": True, "missing": [], "beyond": [], "held": [_RULES]})
    assert check.status == "warn" and "still writes" in check.message and _RULES in check.message
    assert "az role assignment delete" in check.fix and "Grant" not in check.fix
    assert check.data["held_writes"] == [_RULES]


def test_the_audit_never_advises_a_write_role_to_a_reader_console(console_pair):
    """M9994: a reader console misses every write — not a failure to fix by granting it the response's role:
    not checked from here; the watch reads its own rights."""
    missing = [{"scope": "rg", "action": _RULES, "used_by": "block_suspicious_ip"}]
    check = _audit_check({"ok": True, "missing": missing, "beyond": [], "held": []})
    assert check.status == "skip" and "only reads" in check.message and "Grant" not in check.fix


# ── C3 (r1): the restore's roles stay until the restore has a path of its own (TOT1) ──────────────────

@pytest.mark.parametrize("pair", ["console", "bot"])
def test_the_advice_never_removes_a_restore_role_before_tot1(monkeypatch, pair):
    """M9011: the roles to remove are the response's and the drain's — Restore, Restore Neutralize and Restore
    Staging are said to stay (docs/operations.md, step 4), never among those to remove. M9190 (r2, constat 3):
    the bot never held Session Drain (it isolates nothing, infra/glorfindel-host/main.tf) — Response alone."""
    from glorfindel.readiness import remove_roles_fix
    fix = remove_roles_fix(pair)
    held = {"console": {"Eregion Glorfindel Response", "Eregion Glorfindel Session Drain"},
            "bot": {"Eregion Glorfindel Response"}}[pair]
    assert _removed(fix) == held
    assert not _removed(fix) & _RESTORE_ROLES
    assert "stay until the restore has a path of its own (TOT1)" in fix


def test_a_reader_that_keeps_only_the_restore_s_rights_is_not_warned(console_pair):
    """M9012: step 4 not done yet (Restore kept): the audit no longer says « still writes » once Response and
    Session Drain are gone — the restore's rights said apart, information, nothing to remove; the readiness too."""
    perms = {"ok": True, "missing": [], "beyond": [_DEALLOCATE, _RUN_COMMAND], "held": [_DEALLOCATE, _RUN_COMMAND]}
    check = _audit_check(perms)
    assert check.status == "skip" and "still writes" not in check.message
    assert "delete" not in check.fix and check.data == {"kept_until_tot1": [_DEALLOCATE, _RUN_COMMAND]}
    a = _assess(perms)
    assert not _still(a)
    kept = [r for r in a["reasons"] if r["code"] == "service_keeps_restore"]
    assert kept and kept[0]["level"] == "info" and kept[0]["fix"] == "" and _DEALLOCATE in kept[0]["message"]
    # Another write besides: warned for it alone, the restore's rights carried apart.
    mixed = _audit_check({**perms, "held": [_DEALLOCATE, _RULES]})
    assert mixed.status == "warn" and mixed.data == {"held_writes": [_RULES], "kept_until_tot1": [_DEALLOCATE]}


# ── C2 (r1): a service without a principal of its own shares the watch's identity ──────────────────────

def test_a_service_sharing_the_watch_s_identity_gets_no_removal_advice(shared_console):
    """M9010: on Imladris the console runs under the VM's managed identity — the watch's, which holds Response.
    Never « still writes », never a role to remove (the watch would be disarmed), never an empty --assignee:
    checked as the watch's, and the sharing said (information)."""
    perms = {"ok": True, "missing": [], "beyond": [], "held": [_RULES]}
    check = _audit_check(perms)
    assert isinstance(check, list) and [c.status for c in check] == ["ok", "skip"]
    assert all("still writes" not in c.message and "delete" not in c.fix and "--assignee" not in c.fix
               for c in check)
    assert "shared with the watch" in check[1].message and "§13" in check[1].message
    a = _assess(perms)
    assert not _still(a)
    shared = [r for r in a["reasons"] if r["code"] == "service_identity_shared"]
    assert shared and shared[0]["level"] == "info" and shared[0]["fix"] == ""
    # What goes beyond the response is said as before FS1d: the watch's identity.
    beyond = _assess({"ok": True, "missing": [], "beyond": [_DEALLOCATE], "held": [_DEALLOCATE]})
    assert [r for r in beyond["reasons"] if r["code"] == "identity_beyond_response"]


@pytest.mark.parametrize("env", [
    {},                                                        # Imladris: nothing (the VM's managed identity)
    {"AZURE_CLIENT_ID": CONSOLE_APP},                          # a user-assigned identity, no secret
    {"AZURE_CLIENT_ID": CONSOLE_APP, "AZURE_CLIENT_SECRET": "x"},   # no tenant: the credential's chain goes on
])
def test_only_a_complete_pair_is_a_principal_of_its_own(monkeypatch, env):
    from glorfindel import readiness
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", "console")
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)
    _no_pair(monkeypatch)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert readiness.reader_pair() == "" and readiness.shared_pair() == "console"
    monkeypatch.setenv("AZURE_TENANT_ID", "00000000-0000-0000-0000-0000000000ff")
    monkeypatch.setenv("AZURE_CLIENT_ID", CONSOLE_APP)
    monkeypatch.setenv("AZURE_CLIENT_CERTIFICATE_PATH", "/run/cert.pem")
    assert readiness.reader_pair() == "console" and readiness.shared_pair() == ""


def test_the_watch_s_audit_still_asks_for_the_response_role(monkeypatch):
    monkeypatch.delenv("GLORFINDEL_AZURE_PAIR", raising=False)
    missing = [{"scope": "rg", "action": _RULES, "used_by": "block_suspicious_ip"}]
    check = _audit_check({"ok": True, "missing": missing, "beyond": [], "held": []})
    assert check.status == "fail" and "Eregion Glorfindel Response" in check.fix


def test_the_console_s_direct_call_says_its_403(monkeypatch):
    """M9996: the 403 of the direct call says the console only reads and how the watch takes the action —
    never a role to grant the console; never « the restore principal », false before TOT1 (C6)."""
    pytest.importorskip("fastapi")
    import eregion_console.api as api
    monkeypatch.setenv("EREGION_ACTION_QUEUE", "0")
    out = api._friendly_azure_error(RuntimeError(_403), "block_suspicious_ip")
    assert out["capability_gap"] is True
    assert "only reads" in out["error"] and "EREGION_ACTION_QUEUE" in out["error"]
    assert "never grant it a write role" in out["error"] and "Grant the console" not in out["error"]
    assert "restore principal" not in out["error"]
    cli = api._subprocess_result(subprocess.CompletedProcess([], 1, stdout="", stderr=_403))
    assert cli["capability_gap"] is True and cli["error"] == out["error"]


def test_the_console_s_403_with_the_queue_on_never_asks_to_turn_it_on(monkeypatch):
    """C6: the queue on (its default), a 403 met is not the direct call's — never « turn it back on »."""
    pytest.importorskip("fastapi")
    import eregion_console.api as api
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)
    out = api._friendly_azure_error(RuntimeError(_403), "block_suspicious_ip")
    assert out["capability_gap"] is True and "only reads" in out["error"]
    assert "EREGION_ACTION_QUEUE" not in out["error"] and "turn it back on" not in out["error"]
    cli = api._subprocess_result(subprocess.CompletedProcess([], 1, stdout="", stderr=_403))
    assert cli["error"] == out["error"]


def _cli_meets(monkeypatch, stderr: str) -> None:
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="", stderr=stderr))


def test_the_bot_s_direct_call_says_its_403(monkeypatch):
    """M9997: the CLI the bot runs meets a 403, the queue off (its direct call) — what it prints, then why."""
    from glorfindel import bot
    monkeypatch.setenv("EREGION_ACTION_QUEUE", "0")
    _cli_meets(monkeypatch, _403)
    code, out = bot._run_cli(["reset", _RID, "--yes"])
    assert code == 1 and out.startswith("(AuthorizationFailed)") and out.endswith(bot.READER_403)
    assert "only reads" in bot.READER_403 and "EREGION_ACTION_QUEUE" in bot.READER_403
    assert "restore principal" not in bot.READER_403
    _cli_meets(monkeypatch, "boom")
    assert bot._run_cli(["reset", _RID, "--yes"]) == (1, "boom")


def test_the_bot_s_403_with_the_queue_on_adds_nothing_and_a_restore_says_its_own(monkeypatch):
    """M9013 (C6): the queue on (its default), « turn it back on » would be false — nothing added. A restore
    stays out of the queue (Q2): its own sentence, whatever the queue — never « the restore principal »."""
    from glorfindel import bot
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)
    _cli_meets(monkeypatch, _403)
    assert bot._run_cli(["reset", _RID, "--yes"]) == (1, _403)
    for flag in ("", "0"):
        monkeypatch.setenv("EREGION_ACTION_QUEUE", flag)
        code, out = bot._run_cli(["restore", _RID, "--yes", "--before", "2026-11-05T10:00:00Z"])
        assert code == 1 and out == _403 + "\n" + bot.RESTORE_403
    assert "TOT1" in bot.RESTORE_403 and "restore principal" not in bot.RESTORE_403
    assert "EREGION_ACTION_QUEUE" not in bot.RESTORE_403


# ── C1 (r1): out of Glorfindel's own callers, still the defense's identities ─────────────────────────────

def test_never_target_still_covers_the_console_and_the_bot(monkeypatch):
    """M9008: GLORFINDEL_SERVICE_PRINCIPALS (set by docker-compose.yml) keeps the console and the bot never a
    target, now that they left GLORFINDEL_OWN_CALLERS."""
    from eregion_core.never_target import NeverTarget
    env = {"EREGION_OPERATOR_OBJECT_ID": ADMIN, "GLORFINDEL_SERVICE_PRINCIPALS": f",{CONSOLE_APP}, {BOT_APP.upper()},"}
    never = NeverTarget.from_env(env)
    assert never.refusal() == "" and never.covers(CONSOLE_APP) and never.covers(BOT_APP)
    assert not NeverTarget.from_env({"EREGION_OPERATOR_OBJECT_ID": ADMIN}).covers(CONSOLE_APP)


def _jwt(claims: dict) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64(claims)}.sig"


class _Credential:
    def get_token(self, _scope):
        return types.SimpleNamespace(token=_jwt({"appid": WATCH_APP, "oid": WATCH_OID, "idtyp": "app"}))


def _console_signin() -> dict:
    return {"TimeGenerated": "2026-11-05T10:00:00Z", "EntraKind": "signin", "Result": "success",
            "CorrelationId": "c-1", "EntraOperation": "Service principal sign-in", "ActorName": "eregion-console",
            "ActorId": CONSOLE_SP, "ActorAppId": CONSOLE_APP, "ActorIp": "198.51.100.23",
            "TargetName": "Windows Azure Service Management API", "TargetId": "", "BaselineDays": 12}


def test_an_unusual_sign_in_of_the_console_stays_the_defense_s(monkeypatch):
    """M9008, M9009 (the probe of r1): the console's principal signs in from an unusual place. The watch marks it
    as Glorfindel's identity (Entra's marks, from GLORFINDEL_SERVICE_PRINCIPALS), its plan is the defense's —
    its credentials renewed, never cut off by default."""
    from glorfindel.providers.azure import entra, entra_plan
    from glorfindel.providers.azure.entra import AzureEntraDetector
    from tests.unit.fake_graph import FakeGraph
    monkeypatch.delenv("AZURE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GLORFINDEL_OWN_CALLERS", raising=False)
    monkeypatch.setenv("GLORFINDEL_SERVICE_PRINCIPALS", f",{CONSOLE_APP},{BOT_APP}")
    monkeypatch.setenv("EREGION_OPERATOR_OBJECT_ID", ADMIN)
    det = AzureEntraDetector("ws-test", credential=_Credential())
    (row,) = entra.prepare_rows([_console_signin()], det.app_identities())
    assert row["GlorfindelIdentity"] is True
    graph = FakeGraph()
    graph.sps[CONSOLE_SP] = {"id": CONSOLE_SP, "appId": CONSOLE_APP, "displayName": "eregion-console",
                             "accountEnabled": True, "passwordCredentials": [], "keyCredentials": []}
    plan = entra_plan.build(row, graph, protected=entra_plan.never_target_protected(),
                            now=datetime(2026, 11, 5, 10, 30, tzinfo=timezone.utc))
    assert plan["defense"] == "glorfindel"
    assert not [i for i in plan["items"] if i["verb"] in entra_plan._CUTS and not i.get("optional")]
    # Out of the variable: neither marked nor protected — the regression r1 measured.
    monkeypatch.delenv("GLORFINDEL_SERVICE_PRINCIPALS")
    (bare,) = entra.prepare_rows([_console_signin()], det.app_identities())
    assert bare["GlorfindelIdentity"] is False


def test_a_write_under_the_console_s_identity_is_kept_and_marked(monkeypatch):
    """M9009: the Activity Log never sets a write of the console aside (it is no longer Glorfindel's own caller,
    AL1) — it stays a card, marked as the defense's identity (critical)."""
    from glorfindel.providers.azure import activity
    monkeypatch.setenv("GLORFINDEL_SERVICE_PRINCIPALS", CONSOLE_APP)
    rule = ("/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/networkSecurityGroups/nsg"
            "/securityRules/glorfindel-iso-vm1-nic-vm1-a1b2c3")
    row = {"TimeGenerated": "2026-11-05T10:00:00Z",
           "OperationNameValue": "MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/SECURITYRULES/WRITE",
           "ActivityStatusValue": "Success", "Caller": CONSOLE_APP, "CallerIpAddress": "198.51.100.4",
           "CallerAppId": "", "CallerObjectId": "", "_ResourceId": rule, "ResourceGroup": "rg", "CorrelationId": "c"}
    (kept,) = activity.prepare_rows([row], {WATCH_OID}, frozenset({rule.lower()}))
    assert kept["GlorfindelIdentity"] is True
    other = {**row, "Caller": "00000000-0000-0000-0000-0000000000b9"}
    assert activity.prepare_rows([other], {WATCH_OID}, frozenset({rule.lower()}))[0]["GlorfindelIdentity"] is False


OPERATOR = "00000000-0000-0000-0000-0000000000a7"      # the operator's oid, under `az login`


class _UserCredential:
    """A watch launched from the venv under `az login`: a user's token, its oid the operator's."""
    def get_token(self, _scope):
        return types.SimpleNamespace(token=_jwt({"oid": OPERATOR, "upn": "operator@example.test",
                                                 "scp": "user_impersonation",
                                                 "appid": "00000000-0000-0000-0000-0000000000a8"}))


def test_under_a_user_s_token_the_console_and_the_bot_stay_marked(monkeypatch):
    """M9014 (r2, constat 1): a watch under `az login` — the token's ids are left out of Entra's marks (C2), never
    GLORFINDEL_SERVICE_PRINCIPALS. A sign-in of the console or the bot carries GlorfindelIdentity, the operator's
    own does not; a write under the console's identity stays a card, marked — never set aside."""
    from glorfindel.providers.azure import activity, entra
    from glorfindel.providers.azure.entra import AzureEntraDetector
    monkeypatch.delenv("AZURE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GLORFINDEL_OWN_CALLERS", raising=False)
    monkeypatch.setenv("GLORFINDEL_SERVICE_PRINCIPALS", f"{CONSOLE_APP},{BOT_APP}")
    det = AzureEntraDetector("ws-test", credential=_UserCredential())
    assert det.app_identities() == {CONSOLE_APP, BOT_APP} and OPERATOR in det.own_identities()
    bot_signin = {**_console_signin(), "ActorName": "eregion-bot", "ActorId": "", "ActorAppId": BOT_APP}
    operator = {**_console_signin(), "ActorName": "operator", "ActorId": OPERATOR, "ActorAppId": ""}
    marks = [r["GlorfindelIdentity"] for r in entra.prepare_rows([_console_signin(), bot_signin, operator],
                                                                det.app_identities())]
    assert marks == [True, True, False]
    rule = ("/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/networkSecurityGroups/nsg"
            "/securityRules/glorfindel-iso-vm1-nic-vm1-a1b2c3")
    write = {"TimeGenerated": "2026-11-05T10:00:00Z",
             "OperationNameValue": "MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/SECURITYRULES/WRITE",
             "ActivityStatusValue": "Success", "Caller": CONSOLE_APP, "CallerIpAddress": "198.51.100.4",
             "CallerAppId": "", "CallerObjectId": "", "_ResourceId": rule, "ResourceGroup": "rg", "CorrelationId": "c"}
    (kept,) = activity.prepare_rows([write], det.own_identities(), frozenset({rule.lower()}))
    assert kept["GlorfindelIdentity"] is True
