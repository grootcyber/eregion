"""IR1d (#1651; docs/design/reponse-identite.md §9.17): a write of Entra ID made under the identity of
``identity`` (the identity executor, IR1cf) with no receipt of its own opens a critical card — decided by the
code, never by the model. With its right receipt, nothing.

What is held:
  - a write of identity's (disable, enable) with its receipt — signed by identity's key, ``done``, its verb,
    its principal, in its window — makes no card, and is counted;
  - in doubt, the card opens, critical: no receipt, a receipt badly signed or tampered with, of another verb,
    of another principal, out of its window, not ``done``, already accounting for another write; a write that
    is not ``AccountEnabled``, its properties unreadable, its time unreadable; identity's key not pinned;
    the receipts unreadable, too many of them; the judgment itself failing;
  - another application's write in the test tenant is set aside, counted, no card;
  - identity's application not configured (unset, no GUID): whose write a row is cannot be said — every row a
    critical card, said in the rule's status and once in the log;
  - a row read again at the next pass is counted once; a binding outlives the receipt, then goes;
  - the card says why, its plan holds no verb, its decision is the code's (no model);
  - the bench's rule: on the ``dir_tenant`` backend, the columns the code reads, no id of identity's in it;
  - the receipts are read by ``identity_receipts.said`` — the executor's own verification, never a second one.
On receipts signed in a temporary directory and a faked workspace: no Azure, no Graph, no network, no model.
Every id is a placeholder; the keys come from fixed seeds. Mutants M9901–M9906 (scripts/mutants/IR1d.py).
"""
from __future__ import annotations

import io
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

import eregion_core.identity_receipts as ir
import eregion_core.watch_key as watch_key
from glorfindel.config import _parse_config
from glorfindel.detection_rules import (
    RECEIPTS_STATUS,
    UNRECEIPTED,
    RulePoller,
    _grave,
    _row_identity,
    executor_receipts_counts,
    load_config,
)
from glorfindel.providers.azure import entra, entra_receipts as er
from glorfindel.providers.azure.monitor import AzureMonitorDetector

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "infra/glorfindel-host/client_rules.bench.yaml"
WATCH = {"name": "law-watch", "type": "azure_monitor", "workspace_id": "ws-watch"}
DEDICATED = {"name": "dir_tenant", "type": "azure_monitor", "workspace_id": "ws-dedicated"}
# Placeholders, never real ids.
APP = "00000000-0000-0000-0000-0000000000e1"          # identity's application (its client id)
OTHER_APP = "00000000-0000-0000-0000-0000000000e9"    # another application of the test tenant
SP = "00000000-0000-0000-0000-0000000000e2"           # the principal identity disabled
OTHER_SP = "00000000-0000-0000-0000-0000000000e3"
IDENTITY = watch_key.Signer(bytes(range(200, 232)))   # identity's own key (as in test_identity_executor)
STRANGER = watch_key.Signer(bytes(range(120, 152)))
ENV = {er.VARIABLE: APP, ir.KEY_ENV: watch_key.public_text(IDENTITY.public)}
WROTE = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc)      # the write, as Entra logs it
SIGNED = WROTE + timedelta(seconds=2, milliseconds=345)           # its receipt, signed after Graph's read
NOW = WROTE + timedelta(minutes=20)                               # the pass that reads it
DISABLE, ENABLE = "entra_disable_principal", "entra_enable_principal"


def _props(new="[false]", old="[true]", name="AccountEnabled") -> str:
    """``ModifiedProperties`` as the rule projects it: the JSON text of Entra's ``modifiedProperties``."""
    return json.dumps([{"displayName": name, "oldValue": old, "newValue": new}])


def _write(corr="c-1", at=WROTE, target=SP, actor=APP, props=None, **extra) -> dict:
    """A row of the bench's rule: a write of identity's application on a principal of the test tenant."""
    row = {"TimeGenerated": at.isoformat().replace("+00:00", "Z") if isinstance(at, datetime) else at,
           "EntraKind": er.KIND, "EntraOperation": "Update service principal", "Result": "success",
           "ActorName": "eregion-identity", "ActorId": "00000000-0000-0000-0000-0000000000e4",
           "ActorAppId": actor, "TargetName": "app-target", "TargetId": target, "TargetType": "ServicePrincipal",
           "ModifiedProperties": _props() if props is None else props, "CorrelationId": corr}
    row["EventId"] = f"{corr}|{target}"
    row.update(extra)
    return row


def _receipt(root, n=1, *, verb=DISABLE, target=SP, state="done", at=SIGNED, signer=IDENTITY, service="console",
             tamper=None) -> dict:
    """A receipt of identity's, written where the executor writes it (``runs/identity/<service>-<id>.json``)."""
    rid = f"{n:032x}"
    body = {"request": rid, "service": service, "card": f"card-{n}", "verb": verb, "target": target,
            "state": state, "code": "", "from": "", "reason": "",
            "result": {"held": True, "before": True, "after": verb == ENABLE},
            "at": at.isoformat(timespec="milliseconds") if isinstance(at, datetime) else at}
    doc = ir.sign("receipt", body, signer)
    if tamper:
        doc.update(tamper)
    path = ir.receipt_path(service, rid, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
    return doc


def _judge(rows, root, *, bound=None, seen=None, environ=ENV, now=NOW):
    b = {} if bound is None else bound
    out, judged = er.judge(rows, bound=b, seen=seen, row_identity=_row_identity, now=now, environ=environ,
                           root=root)
    return out, judged


# ── Fini quand: with its receipt, nothing; without, a critical card ────────────────────────────────────

def test_a_write_with_its_receipt_says_nothing_and_is_counted(tmp_path):
    """M9901, M9903: the receipt believed (signed by identity's key, done, its verb, its principal, its
    window): no row left, the write counted as matched, the receipt bound to it."""
    doc = _receipt(tmp_path)
    out, judged = _judge([_write()], tmp_path)
    assert out == [] and (judged["matched"], judged["cards"], judged["aside"]) == (1, 0, 0)
    assert judged["bound"] == {f"console-{doc['request']}": {"row": _row_identity(_write()), "at": NOW.isoformat()}}


def test_an_enabling_with_its_receipt_says_nothing(tmp_path):
    _receipt(tmp_path, verb=ENABLE)
    out, judged = _judge([_write(props=_props(new="[true]", old="[false]"))], tmp_path)
    assert out == [] and judged["matched"] == 1


def test_a_write_without_a_receipt_is_a_critical_card(tmp_path):
    out, judged = _judge([_write()], tmp_path)
    assert len(out) == 1 and judged["cards"] == 1 and judged["matched"] == 0
    assert out[0][er.MARK] == "no receipt of identity for this principal"
    assert out[0]["AccountEnabled"] == "false"
    assert _grave(out[0])           # the RulePoller's critical


def test_a_receipt_signed_by_another_key_is_not_believed(tmp_path):
    """M9902: the signature is identity_receipts' own (`said`): another key's receipt is none."""
    _receipt(tmp_path, signer=STRANGER)
    out, _ = _judge([_write()], tmp_path)
    assert len(out) == 1
    assert out[0][er.MARK].startswith("no receipt of identity for this principal; 1 receipt(s) there not believed")
    assert "not signed by the identity executor's key" in out[0][er.MARK]


@pytest.mark.parametrize("tamper", [{"verb": ENABLE}, {"target": OTHER_SP}, {"state": "done", "at": "2026-12-05T10:00:01.000+00:00"},
                                    {"sig": "x"}, {"key": "SHA256:x"}, {"v": 2}, {"kind": "status"}],
                         ids=["verb", "target", "at", "sig", "key", "version", "kind"])
def test_a_receipt_tampered_with_after_its_signature_is_not_believed(tmp_path, tamper):
    _receipt(tmp_path, tamper=tamper)
    out, judged = _judge([_write()], tmp_path)
    assert len(out) == 1 and judged["matched"] == 0 and "not believed" in out[0][er.MARK]


def test_a_receipt_of_another_verb_is_a_critical_card(tmp_path):
    """M9903: identity enabled, the log says disabled (or the other way): no receipt of its own."""
    _receipt(tmp_path, verb=ENABLE)
    out, _ = _judge([_write()], tmp_path)
    assert len(out) == 1 and out[0][er.MARK].startswith("the receipt of identity for this principal is of another verb")
    _receipt(tmp_path / "b", 2, verb=DISABLE)
    out, _ = _judge([_write(props=_props(new="[true]"))], tmp_path / "b")
    assert len(out) == 1 and "another verb" in out[0][er.MARK]


def test_a_receipt_of_another_principal_is_a_critical_card(tmp_path):
    """M9904: the receipt's target is the row's TargetId, or it accounts for nothing."""
    _receipt(tmp_path, target=OTHER_SP)
    out, _ = _judge([_write()], tmp_path)
    assert len(out) == 1 and out[0][er.MARK] == "no receipt of identity for this principal"


def test_the_principal_is_compared_without_case(tmp_path):
    _receipt(tmp_path, target=SP.upper())
    out, _ = _judge([_write(target=SP)], tmp_path)
    assert out == []


def test_a_write_with_no_target_is_a_card_even_beside_a_receipt_with_none(tmp_path):
    _receipt(tmp_path, target="")
    out, _ = _judge([_write(target="")], tmp_path)
    assert len(out) == 1


@pytest.mark.parametrize("offset, card", [
    (-er.AFTER_S - 1, True), (-er.AFTER_S, False), (0, False), (er.BEFORE_S, False), (er.BEFORE_S + 1, True),
    (3600, True), (-3600, True)])
def test_the_receipt_s_window_around_the_write(tmp_path, offset, card):
    """M9905: the write logged at most BEFORE_S before the receipt was signed, at most AFTER_S after."""
    _receipt(tmp_path, at=WROTE + timedelta(seconds=offset))
    out, _ = _judge([_write()], tmp_path)
    assert bool(out) is card, offset
    if card:
        assert out[0][er.MARK] == "the receipts of identity for this principal are out of the write's window"


@pytest.mark.parametrize("state", ["received", "refused", "failed"])
def test_a_receipt_not_done_is_a_critical_card(tmp_path, state):
    """A verb received and not finished, refused, failed — and the log says it wrote: in doubt, the card."""
    _receipt(tmp_path, state=state)
    out, _ = _judge([_write()], tmp_path)
    assert len(out) == 1 and out[0][er.MARK] == f"the receipt of identity for this write says {state}, not done"


def test_one_receipt_accounts_for_one_write(tmp_path):
    """M9906: the second write of the same verb on the same principal, with one receipt, is a card; the first
    write read again at the next pass stays matched (its own binding), counted once."""
    _receipt(tmp_path)
    bound: dict = {}
    first, second = _write("c-1"), _write("c-2", at=WROTE + timedelta(seconds=30))
    out, judged = _judge([first, second], tmp_path, bound=bound)
    assert [r["CorrelationId"] for r in out] == ["c-2"]
    assert out[0][er.MARK] == "its receipt already accounts for another write"
    seen = judged["seen"]
    out, again = _judge([second, first], tmp_path, bound=judged["bound"], seen=seen)
    assert [r["CorrelationId"] for r in out] == ["c-2"]
    assert (again["matched"], again["cards"]) == (0, 0)       # read again: no count, no new log


def test_two_receipts_account_for_two_writes(tmp_path):
    _receipt(tmp_path, 1)
    _receipt(tmp_path, 2, at=SIGNED + timedelta(seconds=40))
    out, judged = _judge([_write("c-1"), _write("c-2", at=WROTE + timedelta(seconds=40))], tmp_path)
    assert out == [] and judged["matched"] == 2 and len(judged["bound"]) == 2


def test_a_binding_outlives_the_rule_s_window_then_goes(tmp_path):
    _receipt(tmp_path)
    old = {"console-" + f"{1:032x}": {"row": "entra:another|row", "at": (NOW - timedelta(hours=5)).isoformat()}}
    out, judged = _judge([_write()], tmp_path, bound=dict(old))
    assert len(out) == 1 and "already accounts" in out[0][er.MARK]
    out, judged = _judge([_write()], tmp_path, bound=dict(old), now=NOW + timedelta(hours=1, seconds=1))
    assert out == []      # 6 h later, the binding is gone; the receipt itself is swept after 2 h


# ── the write's own reading ────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("props", [
    "", "not json", "{}", "[]", json.dumps([{"displayName": "DisplayName", "newValue": "x"}]),
    _props(new="[\"maybe\"]"), json.dumps([{"displayName": "AccountEnabled", "newValue": "[false]"}] * 2),
    "[" * 5000, "x" * (er.PROPERTIES_MAX + 1)])
def test_a_write_that_is_not_a_principal_disabled_or_enabled_is_a_card(tmp_path, props):
    _receipt(tmp_path)
    out, _ = _judge([_write(props=props)], tmp_path)
    assert len(out) == 1
    assert out[0][er.MARK] == "a write of identity that is not a principal disabled or enabled (AccountEnabled)"
    assert out[0]["AccountEnabled"] == "not set"


def test_a_write_without_its_properties_is_a_card(tmp_path):
    _receipt(tmp_path)
    row = _write()
    del row["ModifiedProperties"]
    out, _ = _judge([row], tmp_path)
    assert len(out) == 1


@pytest.mark.parametrize("value, said", [
    ("[false]", "false"), ("[true]", "true"), ("false", "false"), ("\"False\"", "false"), ("[\"true\"]", "true"),
    (["false"], "false"), (True, "true"), (False, "false"), ("", ""), (None, ""), ("[]", ""),
    (["true", "false"], ""), ("yes", ""), ("[false, true]", "")])
def test_account_enabled_as_entra_writes_it(value, said):
    assert er.account_enabled(value) == said


def test_the_property_s_name_is_read_without_case():
    assert er.enabled_set({"ModifiedProperties": _props(name=" accountEnabled ")}) == "false"


@pytest.mark.parametrize("ts", ["", "yesterday", None, "2026-13-45T00:00:00Z"])
def test_a_write_whose_time_is_unreadable_is_a_card(tmp_path, ts):
    _receipt(tmp_path)
    out, _ = _judge([_write(at=ts)], tmp_path)
    assert len(out) == 1 and out[0][er.MARK] == "the write's time is unreadable"


@pytest.mark.parametrize("text", ["2026-12-05T10:00:00.1234567Z", "2026-12-05T10:00:00Z", "2026-12-05 10:00:00",
                                  "2026-12-05T10:00:00+00:00"])
def test_the_times_are_read_as_entra_and_the_executor_write_them(text):
    assert er.when(text).replace(microsecond=0) == WROTE


# ── another actor; the configuration ──────────────────────────────────────────────────────────────────

def test_another_application_s_write_is_set_aside_and_counted(tmp_path):
    """The test tenant's other writers (Stratus' application): not identity's — set aside, counted; the other
    rules of the test tenant read them. A receipt of identity's for another principal covers none of them."""
    _receipt(tmp_path, target=OTHER_SP)
    out, judged = _judge([_write(actor=OTHER_APP), _write("c-2", actor=OTHER_APP, props=_props(new="[true]"))],
                         tmp_path)
    assert out == [] and judged["aside"] == 2 and judged["cards"] == 0


@pytest.mark.parametrize("actor", ["", "   ", None])
def test_a_write_that_names_no_application_id_is_a_card(tmp_path, actor):
    """M9944, r1: Entra may say the actor by its principal's object id alone (``servicePrincipalId``, ``appId``
    empty): whose write it is cannot be said — a critical card, never set aside in silence."""
    out, judged = _judge([_write(actor=actor)], tmp_path)
    assert len(out) == 1 and judged["cards"] == 1 and judged["aside"] == 0
    assert out[0][er.MARK] == ("the write names no application id, only its principal "
                               "(00000000-0000-0000-0000-0000000000e4): whose write this is cannot be said")
    assert _grave(out[0])


def test_a_write_of_identity_with_no_app_id_is_a_card_even_with_its_receipt(tmp_path):
    """r1: identity's own write, its ``appId`` empty: its receipt does not make it identity's — a card."""
    _receipt(tmp_path)
    out, judged = _judge([_write(actor="")], tmp_path)
    assert len(out) == 1 and judged["matched"] == 0 and "whose write this is cannot be said" in out[0][er.MARK]
    assert judged["bound"] == {}


def test_a_write_a_receipt_accounts_for_is_never_set_aside_as_another_s(tmp_path):
    """M9945, r1: a client id configured wrong but well formed (the principal's object id put for the app id):
    identity's writes read as another application's. One a receipt of identity's would account for (its
    principal, its verb, done, in its window) stays a card — the client id is likely not identity's."""
    _receipt(tmp_path)
    wrong = "00000000-0000-0000-0000-0000000000e4"           # identity's principal object id, not its app id
    out, judged = _judge([_write()], tmp_path, environ={**ENV, er.VARIABLE: wrong})
    assert len(out) == 1 and judged["cards"] == 1 and judged["aside"] == 0 and judged["config"] == ""
    assert out[0][er.MARK] == (f"a write of another application ({APP}) that a receipt of identity accounts for: "
                               "EREGION_IDENTITY_EXECUTOR_CLIENT_ID is likely not identity's application id")
    assert _grave(out[0]) and judged["bound"] == {}


@pytest.mark.parametrize("receipt", [{"verb": ENABLE}, {"target": OTHER_SP}, {"state": "received"},
                                     {"at": SIGNED + timedelta(minutes=10)}])
def test_another_application_s_write_no_receipt_covers_is_set_aside(tmp_path, receipt):
    _receipt(tmp_path, **receipt)
    out, judged = _judge([_write(actor=OTHER_APP)], tmp_path)
    assert out == [] and judged["aside"] == 1


def test_identity_s_application_is_compared_without_case(tmp_path):
    _receipt(tmp_path)
    out, judged = _judge([_write(actor=APP.upper())], tmp_path)
    assert out == [] and judged["matched"] == 1


@pytest.mark.parametrize("value, problem", [("", "unset"), ("   ", "unset"), ("not-a-guid", "malformed"),
                                            (APP + "0", "malformed")])
def test_without_identity_s_application_every_row_is_a_card(tmp_path, value, problem):
    """Whose write a row is cannot be said: every row — another application's too — a critical card."""
    _receipt(tmp_path)
    out, judged = _judge([_write(), _write("c-2", actor=OTHER_APP)], tmp_path,
                         environ={**ENV, er.VARIABLE: value})
    assert len(out) == 2 and judged["config"] == problem and judged["cards"] == 2
    assert all(r[er.MARK].startswith("identity's application is not configured here") for r in out)


@pytest.mark.parametrize("key, problem", [("", "unset"), ("ed25519:short", "malformed"), ("x", "malformed")])
def test_without_identity_s_key_no_receipt_is_believed(tmp_path, key, problem):
    _receipt(tmp_path)
    out, judged = _judge([_write()], tmp_path, environ={**ENV, ir.KEY_ENV: key})
    assert len(out) == 1 and judged["key"] == problem
    assert out[0][er.MARK].startswith("identity's key is not pinned here (EREGION_IDENTITY_KEY")


def test_another_key_pinned_believes_no_receipt_of_identity(tmp_path):
    _receipt(tmp_path)
    out, _ = _judge([_write()], tmp_path, environ={**ENV, ir.KEY_ENV: watch_key.public_text(STRANGER.public)})
    assert len(out) == 1 and "not believed" in out[0][er.MARK]


# ── the receipts' directory ─────────────────────────────────────────────────────────────────────────────

def test_no_directory_no_receipt(tmp_path):
    out, _ = _judge([_write()], tmp_path / "nowhere")
    assert len(out) == 1 and out[0][er.MARK] == "no receipt of identity for this principal"


def test_the_receipts_unreadable_make_every_write_a_card(tmp_path, monkeypatch):
    _receipt(tmp_path)
    monkeypatch.setattr(er, "receipts", lambda *a, **k: (_ for _ in ()).throw(PermissionError("denied")))
    out, _ = _judge([_write()], tmp_path)
    assert len(out) == 1 and out[0][er.MARK] == "identity's receipts could not be read (PermissionError)"


def test_too_many_receipts_none_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(er, "MAX_RECEIPTS", 1)
    _receipt(tmp_path, 1)
    _receipt(tmp_path, 2)
    out, _ = _judge([_write()], tmp_path)
    assert len(out) == 1 and "2 receipts, more than 1: none read" in out[0][er.MARK]


def test_an_unreadable_receipt_is_said(tmp_path):
    path = ir.receipt_path("console", f"{7:032x}", tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    out, _ = _judge([_write()], tmp_path)
    assert len(out) == 1 and "a receipt is there but unreadable" in out[0][er.MARK]


def test_the_status_and_other_names_are_not_receipts(tmp_path):
    d = ir.receipts_dir(tmp_path)
    d.mkdir(parents=True)
    (d / ir.STATUS_NAME).write_text("{}", encoding="utf-8")
    (d / "notes.json").write_text("{}", encoding="utf-8")
    (d / f"stranger-{1:032x}.json").write_text("{}", encoding="utf-8")
    docs, refused = er.receipts(IDENTITY.public, tmp_path)
    assert docs == [] and refused == []


def test_a_bot_s_receipt_counts_as_the_console_s(tmp_path):
    _receipt(tmp_path, service="bot")
    out, _ = _judge([_write()], tmp_path)
    assert out == []


def test_the_receipts_are_read_by_the_executor_s_own_verification(tmp_path, monkeypatch):
    """Never a second verification: each file through `identity_receipts.said`."""
    _receipt(tmp_path)
    calls = []
    real = ir.said
    monkeypatch.setattr(ir, "said", lambda *a, **k: calls.append(a) or real(*a, **k))
    _judge([_write()], tmp_path)
    assert calls == [("console", f"{1:032x}")]
    src = (ROOT / "glorfindel/providers/azure/entra_receipts.py").read_text(encoding="utf-8")
    assert "watch_key.holds" not in src and ".verify(" not in src


# ── through the RulePoller: the card, its severity, its decision ──────────────────────────────────────

class _Registry:
    def for_backend(self, _name):
        return []


def _bench_rule(tmp_path):
    bench = yaml.safe_load(BENCH.read_text(encoding="utf-8"))
    rule = next(r for r in bench["rules"] if r["name"] == er.RULE)
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump({"rules": [rule]}, sort_keys=False), encoding="utf-8")
    [loaded] = load_config(path, glorfindel_cfg=_parse_config({"monitoring_backends": [WATCH, DEDICATED]}),
                           client_layer=False).rules
    return loaded


@pytest.fixture()
def watch(tmp_path, monkeypatch):
    """The watch: its working directory (runs/identity under it, as /app on Imladris), its environment, the
    test tenant's workspace faked."""
    monkeypatch.chdir(tmp_path)
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    for name in ("AZURE_CLIENT_ID", "GLORFINDEL_OWN_CALLERS"):
        monkeypatch.delenv(name, raising=False)
    law = {"rows": []}
    monkeypatch.setattr(AzureMonitorDetector, "run_query", lambda self, query, timespan=None: list(law["rows"]))
    from glorfindel.detectors import AzureEntraDetector
    rule = _bench_rule(tmp_path)
    sent: list = []
    p = RulePoller([rule], sent.append)
    p._detector = lambda _rule: AzureEntraDetector(rule.workspace_id, credential=None)
    p._registry = _Registry()
    monkeypatch.setattr(AzureEntraDetector, "app_identities", lambda self: set())
    return {"rule": rule, "poller": p, "sent": sent, "law": law, "root": tmp_path / "runs"}


def test_through_the_poller_a_write_with_its_receipt_makes_no_card(watch):
    _receipt(watch["root"])
    watch["law"]["rows"] = [_write()]
    watch["poller"].poll_once(watch["rule"])
    assert watch["sent"] == []
    st = watch["poller"]._status[er.RULE][RECEIPTS_STATUS]
    assert (st["matched"], st["cards"], st["aside"]) == (1, 0, 0) and st["last"] and len(st["bound"]) == 1


def test_the_receipts_are_read_under_the_watch_s_runs_not_the_working_directory(watch, tmp_path, monkeypatch):
    """r1: the poller reads identity's receipts under the watch's runs/ (`glorfindel watch <runs>`), not under
    the working directory's — a watch started elsewhere still finds them."""
    runs = tmp_path / "elsewhere" / "runs"
    _receipt(runs)
    elsewhere = tmp_path / "cwd"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    p = watch["poller"]
    p._runs_dir = str(runs)
    watch["law"]["rows"] = [_write()]
    p.poll_once(watch["rule"])
    assert watch["sent"] == [] and p._status[er.RULE][RECEIPTS_STATUS]["matched"] == 1


def test_the_watch_hands_its_runs_to_the_poller(monkeypatch):
    """r1: `glorfindel watch <runs>` → Rules → RulePoller(runs_dir=…)."""
    import inspect
    from glorfindel.watch import loop, rules
    assert "runs_dir=self.runs_dir)" in inspect.getsource(loop.Watch)
    kept = {}

    class _Poller:
        _live: set = set()      # the conftest stops the live pollers

        def __init__(self, *a, **kw):
            kept.update(kw)

        def start(self):
            pass
    monkeypatch.setattr("glorfindel.detection_rules.RulePoller", _Poller)
    monkeypatch.setattr("glorfindel.config.load_glorfindel_config", lambda: _parse_config({}))
    rule = type("R", (), {"auto_apply": False, "layer": "base", "resource_id": ""})()
    cfg = type("C", (), {"rules": [rule], "notes": [], "overrides": [], "disabled_base": [], "drifted": [],
                         "client_file": None})()
    monkeypatch.setattr("glorfindel.detection_rules.load_config", lambda path, glorfindel_cfg: cfg)
    monkeypatch.setattr(rules.Rules, "_start_discovery", lambda self, cfg: None)
    from rich.console import Console
    r = rules.Rules(Console(file=io.StringIO()), "rules.yaml", dry_run=True, mode_override=None,
                    runs_dir="/srv/runs")
    r.start(lambda data: None, None)
    assert kept["runs_dir"] == "/srv/runs"


def test_through_the_poller_a_write_without_its_receipt_is_a_critical_card(watch, caplog):
    """Fini quand: the critical card opens, decided by the code — the decision is `_identity_decision`'s, no
    model, no action, no verb in its plan; read again at the next pass, it is not sent nor counted again."""
    caplog.set_level(logging.WARNING, logger="glorfindel.detection_rules")
    watch["law"]["rows"] = [_write(), _write("c-9", actor=OTHER_APP)]
    p = watch["poller"]
    p.poll_once(watch["rule"])
    [sig] = watch["sent"]
    assert sig["severity"] == "critical" and sig["context"]["plane"] == "identity"
    assert sig["context"]["tenant"] == "dir_tenant"
    row = sig["raw_signal"]["first_result_row"]
    assert row[UNRECEIPTED] == "no receipt of identity for this principal"
    from glorfindel import agent
    d = agent._identity_decision({"signal": sig, "dry_run": True})
    assert d["action"] == "" and d["escalate"] is True and d["identity_plan"]["items"] == []
    assert d["llm_usage"] is None and d["held_by"] == "identity"
    assert "Severity: critical" in d["escalation_reason"]
    text = d["escalation_reason"]
    assert "no receipt of its own" in text and "no receipt of identity for this principal" in text
    p.poll_once(watch["rule"])
    assert len(watch["sent"]) == 1
    st = p._status[er.RULE][RECEIPTS_STATUS]
    assert (st["matched"], st["cards"], st["aside"]) == (0, 1, 1)
    said = [r.getMessage() for r in caplog.records if "no receipt of its own" in r.getMessage()]
    assert len(said) == 1 and "1 write(s)" in said[0]
    snap = next(s for s in p.status_snapshot() if s["name"] == er.RULE)
    assert snap["executor_receipts_cards"] == 1 and snap["executor_receipts_aside"] == 1
    assert snap["executor_receipts_config"] == ""


def test_through_the_poller_a_badly_signed_receipt_is_a_critical_card(watch):
    _receipt(watch["root"], signer=STRANGER)
    watch["law"]["rows"] = [_write()]
    watch["poller"].poll_once(watch["rule"])
    [sig] = watch["sent"]
    assert sig["severity"] == "critical" and "not believed" in sig["raw_signal"]["first_result_row"][UNRECEIPTED]


def test_through_the_poller_a_receipt_of_another_verb_is_a_critical_card(watch):
    _receipt(watch["root"], verb=ENABLE)
    watch["law"]["rows"] = [_write()]
    watch["poller"].poll_once(watch["rule"])
    [sig] = watch["sent"]
    assert sig["severity"] == "critical" and "another verb" in sig["raw_signal"]["first_result_row"][UNRECEIPTED]


def test_a_judgment_that_fails_marks_every_row(watch, monkeypatch):
    """In doubt, the card: a fault in the judgment leaves every row of the pass a critical card, said."""
    _receipt(watch["root"])
    monkeypatch.setattr(er, "judge", lambda *a, **k: 1 / 0)
    watch["law"]["rows"] = [_write()]
    watch["poller"].poll_once(watch["rule"])
    [sig] = watch["sent"]
    assert sig["severity"] == "critical"
    assert sig["raw_signal"]["first_result_row"][UNRECEIPTED] == "the receipts could not be judged (ZeroDivisionError)"


def test_the_configuration_s_problem_is_in_the_status_and_said_once(watch, monkeypatch, caplog):
    caplog.set_level(logging.WARNING, logger="glorfindel.detection_rules")
    monkeypatch.delenv(er.VARIABLE)
    p = watch["poller"]
    watch["law"]["rows"] = [_write()]
    p.poll_once(watch["rule"])
    watch["law"]["rows"] = [_write("c-2")]
    p.poll_once(watch["rule"])
    assert [s["severity"] for s in watch["sent"]] == ["critical", "critical"]
    assert p._status[er.RULE][RECEIPTS_STATUS]["config"] == "unset"
    said = [r.getMessage() for r in caplog.records if "every write of identity a critical card" in r.getMessage()]
    assert said == [f"detection rule '{er.RULE}': EREGION_IDENTITY_EXECUTOR_CLIENT_ID unset — every write of "
                    "identity a critical card (IR1d)"]
    snap = next(s for s in p.status_snapshot() if s["name"] == er.RULE)
    assert snap["executor_receipts_config"] == "unset"


def test_the_key_s_problem_is_in_the_status(watch, monkeypatch):
    monkeypatch.delenv(ir.KEY_ENV)
    watch["law"]["rows"] = [_write()]
    watch["poller"].poll_once(watch["rule"])
    assert watch["poller"]._status[er.RULE][RECEIPTS_STATUS]["key"] == "unset"
    snap = next(s for s in watch["poller"].status_snapshot() if s["name"] == er.RULE)
    assert snap["executor_receipts_config"] == "unset"


def test_only_this_rule_is_judged():
    from glorfindel.detectors import AzureEntraDetector
    rows = [_write()]
    assert AzureEntraDetector.judge_writes("entra-credential-added-dir-tenant", rows, bound={},
                                           row_identity=_row_identity, now=NOW) == (rows, None)


def test_the_names_shared_by_the_core_and_the_adapter():
    assert er.MARK == UNRECEIPTED and er.STATUS == RECEIPTS_STATUS
    assert executor_receipts_counts({}) == {"executor_receipts_matched": 0, "executor_receipts_cards": 0,
                                            "executor_receipts_aside": 0, "executor_receipts_last": "",
                                            "executor_receipts_config": ""}
    assert executor_receipts_counts({RECEIPTS_STATUS: {"matched": -1, "cards": "3", "key": "malformed"}}) == {
        "executor_receipts_matched": 0, "executor_receipts_cards": 0, "executor_receipts_aside": 0,
        "executor_receipts_last": "", "executor_receipts_config": "malformed"}


def test_the_card_says_why_and_its_plan_holds_no_verb():
    row = {**_write(), er.MARK: "no receipt of identity for this principal", "AccountEnabled": "false"}
    from glorfindel.providers.azure import entra_plan
    plan = entra_plan.build(row, None)
    assert plan["items"] == []
    what, _ = entra.describe(row, plan)
    assert what.startswith("Entra ID: a write of the identity executor (identity) with no receipt of its own")
    assert "AccountEnabled false" in what and "Why: no receipt of identity for this principal." in what


# ── the bench's rule ───────────────────────────────────────────────────────────────────────────────────

def test_the_bench_s_rule_reads_the_columns_the_code_reads():
    bench = yaml.safe_load(BENCH.read_text(encoding="utf-8"))
    rule = next(r for r in bench["rules"] if r["name"] == er.RULE)
    assert rule["monitoring_backend"] == "dir_tenant" and rule["source"] == "azure_entra"
    assert rule["enabled"] is True and "base_sha256" not in rule
    q = rule["query"]
    assert "AuditLogs" in q and f'EntraKind = "{er.KIND}"' in q and 'Result =~ "success"' in q
    for column in ("ActorAppId", "ActorId", "TargetId", "ModifiedProperties", "EventId", "TimeGenerated",
                   "CorrelationId"):
        assert column in q, column
    # M9946, r1: the row of an application whose appId is empty but whose principal is said stays (the code
    # makes it a card) — never dropped by the query in silence; no filter of operation.
    assert "ActorId = tostring(InitiatedBy.app.servicePrincipalId)" in q
    assert "| where isnotempty(ActorAppId) or isnotempty(ActorId)\n" in q
    assert "OperationName ==" not in q and "OperationName in" not in q
    # identity's application id is never in the repository: the watch reads it from its environment
    assert "appId ==" not in q and "00000000-" not in BENCH.read_text(encoding="utf-8")


def test_the_bench_s_rule_is_disabled_without_its_dedicated_backend(tmp_path):
    bench = yaml.safe_load(BENCH.read_text(encoding="utf-8"))
    rule = next(r for r in bench["rules"] if r["name"] == er.RULE)
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump({"rules": [rule]}, sort_keys=False), encoding="utf-8")
    cfg = load_config(path, glorfindel_cfg=_parse_config({"monitoring_backends": [WATCH]}), client_layer=False)
    assert [r.enabled for r in cfg.rules if r.name == er.RULE] in ([], [False])


# ── identity's public key, for the watch to pin (make imladris-identity-key) ───────────────────────────

def _drawn(tmp_path) -> tuple[Path, bytes]:
    d = tmp_path / "identity"
    d.mkdir(mode=0o700)
    signer = watch_key.load_or_create(d, name=watch_key.IDENTITY_KEY_FILE)
    return d, signer.public


def test_the_key_s_line_is_its_public_half_and_never_its_private_one(tmp_path, capsys):
    """r1: `python -m eregion_core.identity_receipts public` (make imladris-identity-key) prints the line the
    watch pins, on stdout alone — and nothing of the private half, in any encoding."""
    import base64
    d, public = _drawn(tmp_path)
    private = (d / watch_key.IDENTITY_KEY_FILE).read_bytes()
    assert ir.main(["public", str(d)]) == 0
    out, err = capsys.readouterr()
    assert out == f"{ir.KEY_ENV}={watch_key.public_text(public)}\n"
    assert ir.pinned_key({ir.KEY_ENV: out.strip().split("=", 1)[1]}) == public
    assert err == f"# fingerprint: {watch_key.fingerprint(public)}\n"
    for form in (private.hex(), base64.b64encode(private).decode(), base64.urlsafe_b64encode(private).decode(),
                 base64.b64encode(private).decode().rstrip("=")):
        assert form not in out + err
    assert private not in (out + err).encode("latin-1", "replace")


def test_the_key_s_line_draws_no_key(tmp_path, capsys):
    """Never drawn here: no key, nothing printed on stdout, the reason said, and no file written."""
    d = tmp_path / "identity"
    d.mkdir(mode=0o700)
    assert ir.main(["public", str(d)]) == 1
    out, err = capsys.readouterr()
    assert out == "" and "no key of identity" in err and "make imladris-identity-start" in err
    assert list(d.iterdir()) == []
    assert ir.main([]) == 2 and ir.main(["private"]) == 2


def test_identity_says_the_same_line_at_its_start():
    """r1: identity's start log says the line, its public half alone (the private never leaves the Signer)."""
    import inspect
    from glorfindel import identity_executor
    src = inspect.getsource(identity_executor.main)
    assert "{ir.KEY_ENV}={watch_key.public_text(signer.public)}" in src
    assert "private" not in src.split("to pin at the watch", 1)[1].split("\n", 1)[0]
