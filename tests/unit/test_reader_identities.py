"""FS1d (#1598): the console and the bot only read — their gestures are signed requests, the watch writes.

What the code says of it, before and after the maintainer's gesture (their write roles removed):
- `check_permissions` names the writes an identity holds (``held``): what it needs and what goes beyond;
- the readiness of a console or a bot that still writes says so (``service_still_writes``, information,
  never a hold), and the audit too, with the roles to remove — never a role to grant;
- under a reader console, the audit no longer advises granting it the response's role: not checked here;
- the direct call (EREGION_ACTION_QUEUE=0) that meets a 403 says why, in the console and in the bot;
- the console's and the bot's ids are no longer Glorfindel's own callers (tests/unit/test_azure_roles.py).

No Azure, no model: the rights API and the CLI are stubbed.
"""
from __future__ import annotations

import subprocess
import sys
import types
from unittest.mock import MagicMock

import pytest

_RID = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm"
_DEALLOCATE = "Microsoft.Compute/virtualMachines/deallocate/action"
_RULES = "Microsoft.Network/networkSecurityGroups/securityRules/write"
_403 = ("(AuthorizationFailed) The client 'x' with object id 'y' does not have authorization to perform "
        "action 'Microsoft.Network/networkSecurityGroups/securityRules/write'")


@pytest.fixture
def console_pair(monkeypatch):
    """This process under the console's pair, the queue on (its default)."""
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", "console")
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)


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


def test_a_console_that_still_writes_is_said_never_held(console_pair):
    """M9992, M9993: the console's identity holding writes, the queue on — said (information), with the roles
    to remove; the verdict is the one a lean identity gets."""
    perms = {"ok": True, "missing": [], "beyond": [], "held": [_RULES]}
    a = _assess(perms)
    said = _still(a)
    assert said and said[0]["level"] == "info" and _RULES in said[0]["message"]
    assert "console" in said[0]["message"] and "az role assignment delete" in said[0]["fix"]
    assert "Eregion Glorfindel Restore Neutralize" in said[0]["fix"] and "create" not in said[0]["fix"]
    assert a["verdict"] == _assess({"ok": True, "missing": [], "beyond": [], "held": []})["verdict"]
    assert not _still(_assess({"ok": True, "missing": [], "beyond": [], "held": []}))


@pytest.mark.parametrize("pair, flag", [("", ""), ("watch", ""), ("console", "0"), ("bot", "0")])
def test_the_watch_or_the_direct_call_kept_is_not_a_reader(monkeypatch, pair, flag):
    """M9991: the watch writes — never said; with EREGION_ACTION_QUEUE=0 the direct call needs the writes, one
    release (FSD1): not said either."""
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", pair)
    monkeypatch.setenv("EREGION_ACTION_QUEUE", flag)
    assert not _still(_assess({"ok": True, "missing": [], "beyond": [], "held": [_RULES]}))


def test_the_bot_that_still_writes_is_said_with_its_own_variable(monkeypatch):
    from glorfindel.readiness import still_writes
    monkeypatch.setenv("GLORFINDEL_AZURE_PAIR", "bot")
    monkeypatch.delenv("EREGION_ACTION_QUEUE", raising=False)
    a = _assess({"ok": True, "missing": [], "beyond": [_DEALLOCATE], "held": [_DEALLOCATE]})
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


def test_the_watch_s_audit_still_asks_for_the_response_role(monkeypatch):
    monkeypatch.delenv("GLORFINDEL_AZURE_PAIR", raising=False)
    missing = [{"scope": "rg", "action": _RULES, "used_by": "block_suspicious_ip"}]
    check = _audit_check({"ok": True, "missing": missing, "beyond": [], "held": []})
    assert check.status == "fail" and "Eregion Glorfindel Response" in check.fix


def test_the_console_s_direct_call_says_its_403():
    """M9996: the 403 of the direct call says the console only reads and how the watch takes the action —
    never a role to grant the console."""
    pytest.importorskip("fastapi")
    import eregion_console.api as api
    out = api._friendly_azure_error(RuntimeError(_403), "block_suspicious_ip")
    assert out["capability_gap"] is True
    assert "only reads" in out["error"] and "EREGION_ACTION_QUEUE" in out["error"]
    assert "never grant it a write role" in out["error"] and "Grant the console" not in out["error"]
    cli = api._subprocess_result(subprocess.CompletedProcess([], 1, stdout="", stderr=_403))
    assert cli["capability_gap"] is True and cli["error"] == out["error"]


def test_the_bot_s_direct_call_says_its_403(monkeypatch):
    """M9997: the CLI the bot runs meets a 403 — what it prints, then why."""
    from glorfindel import bot
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="", stderr=_403))
    code, out = bot._run_cli(["reset", _RID, "--yes"])
    assert code == 1 and out.startswith("(AuthorizationFailed)") and out.endswith(bot.READER_403)
    assert "only reads" in bot.READER_403 and "EREGION_ACTION_QUEUE" in bot.READER_403
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="", stderr="boom"))
    assert bot._run_cli(["reset", _RID, "--yes"]) == (1, "boom")
