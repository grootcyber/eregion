"""IR1ca (#1491; docs/design/reponse-identite.md §9.2, §9.5, §9.7): the card of the test tenant, and its plan.

What is held:
  - a card of a rule on the dedicated backend `dir_tenant` says its tenant (`context.tenant`, then the
    plan's `tenant`); a card of the watch's own rules says none;
  - its plan never reads the real tenant's Graph — the watch's reader — for it: the reader of the
    card's tenant (`graph.reader_for`; the test tenant's own reader since IR1cg, tests/unit/test_dir_reader.py),
    and while it reads nothing, every parameter not read is marked so,
    never made up; Verify neither (a 404 there would read a disabling « held »);
  - a credential added to an application of the test tenant: the executor's verb is the disabling of
    its principal, `entra_disable_principal`, heavy (the operator's key, IR1ch); removing the credential
    stays a human's step; the plan says window B;
  - never_target of the test tenant read beside the real tenant's, closed when it cannot be read, and an
    application listed by its object id protects its principal;
  - the names of the steps' text never draw a command nor a line of their own (§6).
No Azure, no Graph, no model: a fake Graph (tests/unit/fake_graph.py), the workspace faked. Every id is a
placeholder. Mutants M9068–M9079 (scripts/mutants/IR1ca.py).
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from eregion_core import never_target
from glorfindel.config import _parse_config
from glorfindel.detection_rules import RulePoller, load_config
from glorfindel.providers.azure import entra, entra_plan, entra_tenant, graph
from glorfindel.providers.azure.monitor import AzureMonitorDetector
from glorfindel.response.policy import IDENTITY_ACTIONS, identity_weight
from tests.unit.fake_graph import FakeGraph

ROOT = Path(__file__).resolve().parents[2]
BENCH_RULES = ROOT / "infra/glorfindel-host/client_rules.bench.yaml"
WATCH = {"name": "law-watch", "type": "azure_monitor", "workspace_id": "ws-watch"}
DEDICATED = {"name": "dir_tenant", "type": "azure_monitor", "workspace_id": "ws-dedicated"}
# Placeholders, never real ids.
APP = "00000000-0000-0000-0000-0000000000c1"          # the target application (its object)
APP_ID = "00000000-0000-0000-0000-0000000000c9"       # its client id
SP = "00000000-0000-0000-0000-0000000000c2"           # its service principal
OTHER_SP = "00000000-0000-0000-0000-0000000000c3"
AUTHOR = "00000000-0000-0000-0000-0000000000b1"       # window B's account
OPERATOR = "00000000-0000-0000-0000-0000000000b9"     # the real tenant's operator
KEY = "00000000-0000-0000-0000-000000000001"
OWN_APP = "00000000-0000-0000-0000-0000000000a1"
OWN_OID = "00000000-0000-0000-0000-0000000000a2"
NOW = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc)
TENANT_ENV = never_target.TENANT_ENVS["dir_tenant"]


def _row(**extra):
    row = {"TimeGenerated": "2026-12-02T10:00:00Z", "EntraKind": "credential", "Result": "success",
           "CorrelationId": "c-1", "EntraOperation": "Update application – Certificates and secrets management ",
           "ActorName": "operator-b@example.org", "ActorId": AUTHOR, "ActorAppId": "", "ActorIp": "203.0.113.7",
           "TargetName": "app-target", "TargetId": APP, "TargetType": "Application",
           "CredentialAdded": f'["[KeyIdentifier={KEY},KeyType=Password,KeyUsage=Verify,DisplayName=b]"]'}
    row["EventId"] = f"c-1|{row['TargetId']}"
    row.update(extra)
    return row


def _test_graph():
    """The test tenant's directory: the target application and its principal."""
    g = FakeGraph()
    g.apps[APP] = {"id": APP, "appId": APP_ID, "displayName": "app-target",
                   "passwordCredentials": [{"keyId": KEY}], "keyCredentials": []}
    g.sps[SP] = {"id": SP, "appId": APP_ID, "displayName": "app-target", "accountEnabled": True,
                 "passwordCredentials": [], "keyCredentials": []}
    return g


def _env(**extra):
    return {"EREGION_OPERATOR_OBJECT_ID": OPERATOR, TENANT_ENV: AUTHOR, **extra}


def _plan(row=None, reader=None, env=None, tenant="dir_tenant"):
    protected = entra_plan.never_target_protected(_env() if env is None else env, tenant=tenant)
    return entra_plan.build(row or _row(), reader, protected=protected, now=NOW, tenant=tenant)


def _jwt(claims: dict) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64(claims)}.sig"


class _Credential:
    def get_token(self, _scope):
        return SimpleNamespace(token=_jwt({"appid": OWN_APP, "oid": OWN_OID}))


class _Registry:
    def for_backend(self, _name):
        return []


@pytest.fixture(autouse=True)
def _env_of_the_watch(monkeypatch):
    for name in ("AZURE_CLIENT_ID", "GLORFINDEL_OWN_CALLERS", "EREGION_PROTECTED_IDENTITIES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EREGION_OPERATOR_OBJECT_ID", OPERATOR)
    monkeypatch.setenv(TENANT_ENV, AUTHOR)


@pytest.fixture()
def real_graph(monkeypatch):
    """The watch's own reader — the real tenant's Graph. It knows nothing of the test tenant: a read of
    the target there is a 404. Every call to it is counted."""
    g = FakeGraph()
    monkeypatch.setattr(graph, "default_reader", lambda: g)
    return g


def _signal(tmp_path, monkeypatch, rule_name):
    """What the RulePoller sends for one row of the bench's rule `rule_name` (the dedicated tenant's) or of
    the shipped one, read on a faked workspace."""
    bench = yaml.safe_load(BENCH_RULES.read_text(encoding="utf-8"))
    shipped = yaml.safe_load((ROOT / "glorfindel/rules/azure/detection_rules.yaml").read_text(encoding="utf-8"))
    rule = next(r for r in (bench.get("rules") or []) + shipped["rules"] if r["name"] == rule_name)
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump({"rules": [rule]}, sort_keys=False), encoding="utf-8")
    [loaded] = load_config(path, glorfindel_cfg=_parse_config({"monitoring_backends": [WATCH, DEDICATED]}),
                           client_layer=False).rules
    monkeypatch.setattr(AzureMonitorDetector, "run_query", lambda self, query, timespan=None: [_row()])
    from glorfindel.detectors import AzureEntraDetector
    sent: list = []
    p = RulePoller([loaded], sent.append)
    p._detector = lambda _rule: AzureEntraDetector(loaded.workspace_id, credential=_Credential())
    p._registry = _Registry()
    p.poll_once(loaded)
    assert len(sent) == 1, sent
    return loaded, sent[0]


# ── the card says its tenant ──────────────────────────────────────────────────────────────────────

def test_a_card_of_the_dedicated_tenant_says_its_tenant(tmp_path, monkeypatch):
    rule, sig = _signal(tmp_path, monkeypatch, "entra-credential-added-dir-tenant")
    assert rule.monitoring_backend_name == "dir_tenant" and rule.workspace_id == "ws-dedicated"
    assert sig["context"]["plane"] == "identity" and sig["context"]["tenant"] == "dir_tenant"


def test_a_card_of_the_watchs_own_rule_says_no_tenant(tmp_path, monkeypatch):
    rule, sig = _signal(tmp_path, monkeypatch, "entra-credential-added")
    assert rule.monitoring_backend_name == "law-watch" and "tenant" not in sig["context"]


def test_the_tenant_of_a_rule_is_its_dedicated_backend_and_nothing_else():
    from glorfindel import dedicated_backends as dedicated
    assert dedicated.card_tenant(SimpleNamespace(monitoring_backend_name=" DIR_Tenant ")) == "dir_tenant"
    assert dedicated.card_tenant(SimpleNamespace(monitoring_backend_name="law-watch")) == ""
    assert dedicated.card_tenant(SimpleNamespace()) == ""


# ── its plan never reads the real tenant's Graph ──────────────────────────────────────────────────

def test_its_plan_never_reads_the_real_tenants_graph(tmp_path, monkeypatch, real_graph):
    """Fini quand: the plan of a card of the dedicated tenant never reads the watch's Graph — the real
    tenant's —, through the RulePoller and `decide`, and marks what it did not read, never made up."""
    from glorfindel import agent
    from glorfindel.providers.azure import dir_reader
    # the test tenant's reader not configured (IR1cg): it reads nothing, and says why
    monkeypatch.setattr(graph, "test_tenant_reader", lambda: dir_reader.reader({}))
    _, sig = _signal(tmp_path, monkeypatch, "entra-credential-added-dir-tenant")
    d = agent._identity_decision({"signal": sig, "dry_run": False})
    assert real_graph.calls == []
    assert d["action"] == "" and d["escalate"] is True and d["held_by"] == "identity"
    plan = d["identity_plan"]
    assert plan["tenant"] == "dir_tenant" and plan["graph"]["read"] is False
    assert plan["graph"]["why"].startswith("the test tenant's reader is not configured: ")
    first = plan["items"][0]
    # the verb proposed, its weight said; a human's while its ids are not read (never_target cannot judge it)
    assert (first["verb"], first["by"], first["weight"]) == ("entra_disable_principal", "human", "heavy")
    assert first["why_human"] == entra_tenant.UNJUDGED
    assert first["complete"] is False and first["params"][0]["read"] is False
    assert first["command"] == "az ad sp update --id <service-principal-id> --set accountEnabled=false"
    text = " ".join(d["suggested_steps"])
    assert "Graph not read" in text and "never made up" in text and "window B" in text
    assert "Weight: heavy — once the identity executor exists (IR1c)" in text
    assert f"By hand: {entra_tenant.UNJUDGED}" in text


@pytest.mark.parametrize("tenant", ["dir_tenant", "another", "x`; rm -rf /", " "])
def test_no_tenant_but_the_watchs_own_is_read_with_the_watchs_reader(real_graph, tenant):
    reader = graph.reader_for(tenant)
    assert isinstance(reader, graph.NoGraph) and reader is not real_graph
    assert "`" not in reader.why
    assert ("IR1cg" in reader.why) if tenant == "dir_tenant" else ("not read" in reader.why)
    assert graph.reader_for("") is real_graph


def test_the_watchs_own_card_still_reads_its_own_graph(monkeypatch, real_graph):
    from glorfindel import agent
    real_graph.apps[APP] = {"id": APP, "appId": APP_ID, "passwordCredentials": [{"keyId": KEY}],
                            "keyCredentials": []}
    sig = {"resource_id": "entra:application:" + APP, "severity": "high", "context": {"plane": "identity"},
           "raw_signal": {"detection_source": "azure_entra", "first_result_row": entra.prepare_rows([_row()], set())[0]}}
    plan = agent._identity_decision({"signal": sig, "dry_run": False})["identity_plan"]
    assert real_graph.calls and plan["tenant"] == "" and plan["graph"]["read"] is True
    assert (plan["items"][0]["verb"], plan["items"][0]["by"]) == ("entra_remove_credential", "executor")


def test_verify_never_checks_a_card_of_the_test_tenant_on_the_watchs_graph(monkeypatch, real_graph):
    """The real tenant's Graph answers 404 for the test tenant's principal: read there, its disabling would
    be « held ». Verify says « unreadable » and never reads it."""
    from glorfindel import agent, escalations
    from glorfindel.identity_checks import run_requested
    plan = _plan(reader=_test_graph())
    assert plan["items"][0]["check"] == {"kind": "disabled", "collection": "servicePrincipals", "id": SP}
    state = {"signal": {"signal_id": "s-1", "resource_id": "entra:application:" + APP, "severity": "high",
                        "ttp": "T1098.001", "context": {"plane": "identity", "tenant": "dir_tenant"}},
             "escalate": True, "escalation_reason": "r", "action": "", "identity_plan": plan,
             "suggested_steps": [], "dry_run": False, "outcome": None, "held_by": "identity"}
    agent.escalate_to_human(state)
    (card,) = escalations.pending()
    escalations.request_identity_check(card["id"])
    (out,) = run_requested(real_graph)
    assert real_graph.calls == []
    assert out["verdict"] == "unreadable" and "IR1cg" in out["items"][0]["why"]


HOME_APP = "00000000-0000-0000-0000-0000000000d7"     # an application of the real tenant


def _pending_card(plan, rule, n):
    """A card as the watch keeps it, Verify asked — its plan as given (a card written before IR1ca: no
    `tenant`)."""
    from glorfindel import agent, escalations
    state = {"signal": {"signal_id": f"s-{n}", "resource_id": f"entra:application:{n}", "severity": "high",
                        "ttp": "T1098.001", "context": {"plane": "identity", "rule_name": rule}},
             "escalate": True, "escalation_reason": f"r{n}", "action": "", "identity_plan": plan,
             "suggested_steps": [], "dry_run": False, "outcome": None, "held_by": "identity"}
    agent.escalate_to_human(state)
    card = next(c for c in escalations.pending() if c["signal_id"] == f"s-{n}")
    escalations.request_identity_check(card["id"])
    return card["id"]


def _legacy(plan):
    plan = dict(plan)
    plan.pop("tenant")
    return plan


def test_verify_reads_the_watchs_graph_for_its_own_cards_only_a_mixed_lot(monkeypatch, real_graph):
    """Cards kept across the upgrade (Codex's review): a card of the watch's own tenant, said or written
    before IR1ca, is checked on its Graph; one of the test tenant, said or found by its rule — and one whose
    rule the watch no longer polls — never: the real reader sees no id of theirs."""
    from glorfindel import dedicated_backends as dedicated
    from glorfindel.identity_checks import LEGACY_UNKNOWN, run_requested
    monkeypatch.setattr(dedicated, "_TENANTS", {"entra-credential-added": "",
                                                "entra-credential-added-dir-tenant": "dir_tenant"})
    home = _plan(_row(TargetId=HOME_APP), None, tenant="")
    test = _plan(reader=_test_graph())
    ids = {_pending_card(home, "entra-credential-added", 1): "home",
           _pending_card(_legacy(home), "entra-credential-added", 2): "home, legacy",
           _pending_card(test, "entra-credential-added-dir-tenant", 3): "test",
           _pending_card(_legacy(test), "entra-credential-added-dir-tenant", 4): "test, legacy",
           _pending_card(_legacy(test), "a-rule-no-longer-polled", 5): "unknown, legacy"}
    out = {ids[r["id"]]: r for r in run_requested(real_graph)}
    assert len(out) == 5
    read = [path for _, path, _ in real_graph.calls]
    assert len(read) == 2 and all(HOME_APP in p for p in read), read      # the two cards of the real tenant
    assert not any(SP in p or APP in p for p in read)
    for name in ("test", "test, legacy"):
        assert out[name]["verdict"] == "unreadable" and "IR1cg" in out[name]["items"][0]["why"]
    assert LEGACY_UNKNOWN in out["unknown, legacy"]["items"][0]["why"]


def test_the_poller_remembers_each_rules_tenant(tmp_path, monkeypatch):
    from glorfindel import dedicated_backends as dedicated
    monkeypatch.setattr(dedicated, "_TENANTS", {})
    rule, _ = _signal(tmp_path, monkeypatch, "entra-credential-added-dir-tenant")
    assert dedicated.tenant_of_rule(rule.name) == "dir_tenant" and dedicated.tenant_of_rule("other") is None


# ── the console and Discord say window B and the weight (Codex's review) ──────────────────────────

def _rendered_plan():
    """A plan of the test tenant with a command to find a parameter and one to clean up."""
    plan = _plan(reader=graph.reader_for("dir_tenant"))
    disable, remove = plan["items"][0], plan["items"][1]
    assert disable["find"] and remove["command"]
    return plan


def test_discord_says_window_b_first_and_the_weight():
    from glorfindel import bot
    fields = bot._plan_fields(_rendered_plan())
    (title, value, _), rest = fields[0], fields[1:]
    assert title == "Protected identity" and value.startswith("• The test tenant")     # window B's author listed
    assert "window B" in value and "never in window A" in value
    assert bot._said_title({"window": "w"}) == "The test tenant"
    assert bot._said_title({"window": "w", "defense": "listed"}) == "Protected identity"
    steps = "\n".join(v for _, v, _ in rest)
    assert "Weight: heavy" in steps and "once the identity executor exists" in steps
    assert "to find it" in steps


def test_the_console_says_window_b_and_the_weight():
    js = (ROOT / "eregion_console/static/glorfindel.js").read_text(encoding="utf-8")
    body = js.split("function _identityPlan(e) {")[1].split("\nfunction ")[0]
    assert "plan.window ? " in body and "_attr(plan.window)" in body
    item = js.split("function _planItem(i) {")[1].split("\nfunction ")[0]
    assert "_planLine('approval', i.weight_said, false)" in item
    plan = _rendered_plan()
    assert plan["window"] == entra_tenant.WINDOW_B + "."
    assert plan["items"][0]["weight_said"].startswith("Weight: heavy — once the identity executor exists")


# ── the verb: the principal disabled, heavy; the credential removed by hand ───────────────────────

def test_a_credential_added_on_the_test_tenant_disables_its_principal_heavy():
    """Fini quand: the verb and its weight are proposed — `entra_disable_principal` on the application's
    principal, read on the test tenant's Graph, heavy; the credential's removal a human's step."""
    plan = _plan(reader=_test_graph())
    assert plan["tenant"] == "dir_tenant" and plan["graph"] == {"read": True, "why": ""}
    disable, remove, renew = plan["items"]
    assert (disable["verb"], disable["by"], disable["weight"]) == ("entra_disable_principal", "executor", "heavy")
    assert disable["command"] == f"az ad sp update --id {SP} --set accountEnabled=false" and disable["complete"]
    assert disable["target"] == {"type": "servicePrincipal", "id": SP, "name": "app-target", "application": APP,
                                 "app_id": APP_ID}
    assert {p["name"]: p["from"] for p in disable["params"]} == {"service principal id": "graph"}
    assert "it is enabled (read in Graph)" in disable["rollback"] and disable["find"] == ""
    assert (remove["verb"], remove["by"], remove["why_human"]) == \
        ("entra_remove_credential", "human", entra_tenant.REMOVE_BY_HAND)
    assert remove["command"] == f"az ad app credential delete --id {APP} --key-id {KEY}"
    assert renew["by"] == "human" and renew["optional"] and [i["n"] for i in plan["items"]] == [1, 2, 3]
    text = entra_plan.steps_text(plan)
    assert entra_tenant.WINDOW_B + "." in text
    line = next(s for s in text if s.startswith("1. [entra_disable_principal]"))
    assert "Weight: heavy" in line and "the operator's key" in line
    second = next(s for s in text if s.startswith("2. "))
    assert "Weight" not in second and f"By hand: {entra_tenant.REMOVE_BY_HAND}" in second


def test_the_real_tenants_plan_keeps_its_verb():
    plan = _plan(reader=_test_graph(), tenant="")
    assert plan["tenant"] == "" and (plan["items"][0]["verb"], plan["items"][0]["by"]) == \
        ("entra_remove_credential", "executor")
    assert not any("window B" in s for s in entra_plan.steps_text(plan))


def test_without_the_test_tenants_reader_the_principal_is_marked_not_read_never_made_up():
    plan = _plan(reader=graph.reader_for("dir_tenant"))
    disable = plan["items"][0]
    assert disable["verb"] == "entra_disable_principal" and disable["complete"] is False
    assert disable["target"]["id"] == "" and disable["target"]["application"] == APP
    assert disable["find"] == f"az ad sp show --id $(az ad app show --id {APP} --query appId -o tsv) --query id -o tsv"
    assert disable["check"] is None and "its state is not read" in disable["rollback"]


class _OtherPrincipal(FakeGraph):
    """A Graph that answers an application's principal with another application's."""

    def get(self, path, params=None, deadline=None):
        out = super().get(path, params, deadline)
        if path.startswith("/servicePrincipals(") and isinstance(out, dict):
            return {**out, "id": OTHER_SP, "appId": "00000000-0000-0000-0000-0000000000ff"}
        return out


def test_another_applications_principal_is_never_taken():
    g = _OtherPrincipal()
    g.apps, g.sps = _test_graph().apps, _test_graph().sps
    disable = _plan(reader=g)["items"][0]
    assert disable["target"]["id"] == "" and not disable["complete"]
    assert "not return the application's own principal" in disable["params"][0]["why"]


@pytest.mark.parametrize("change, why", [
    (lambda g: g.sps.clear(), "has no service principal"),
    (lambda g: g.apps.clear(), "no longer exists in Graph"),
    (lambda g: g.apps[APP].pop("appId"), "client id (appId)"),
    (lambda g: setattr(g, "fail", "right"), "missing right on Graph"),
])
def test_a_principal_not_the_applications_own_is_never_taken(change, why):
    g = _test_graph()
    change(g)
    disable = _plan(reader=g)["items"][0]
    assert disable["target"]["id"] == "" and not disable["complete"] and why in disable["params"][0]["why"]


def test_a_credential_added_to_a_principal_disables_that_principal():
    plan = _plan(_row(TargetId=SP, TargetType="ServicePrincipal"), _test_graph())
    disable = plan["items"][0]
    assert (disable["verb"], disable["target"]["id"], disable["by"]) == ("entra_disable_principal", SP, "executor")
    assert (disable["target"]["application"], disable["target"]["app_id"]) == (APP, APP_ID) and disable["complete"]
    assert plan["items"][1]["by"] == "human" and plan["items"][1]["verb"] == "entra_remove_credential"


# ── never_target judges a disabling only on ids all read (review 1, finding 1) ────────────────────

@pytest.mark.parametrize("graph_read", [True, False], ids=["graph", "no_graph"])
@pytest.mark.parametrize("listed", [APP, APP_ID, SP], ids=["app_object_id", "client_id", "principal_id"])
@pytest.mark.parametrize("target", ["Application", "ServicePrincipal"])
def test_a_listed_identity_is_never_disabled_by_the_executor_whatever_is_read(target, listed, graph_read):
    """identity, the watch's reader, the injector: listed by any of their ids, whatever object the credential
    was added to, Graph read or not — their principal is never the executor's to disable, its reason said."""
    row = _row(TargetId=SP, TargetType="ServicePrincipal") if target == "ServicePrincipal" else _row()
    plan = _plan(row, _test_graph() if graph_read else graph.reader_for("dir_tenant"),
                 env=_env(**{TENANT_ENV: f"{AUTHOR},{listed}"}))
    disable = next(i for i in plan["items"] if i["verb"] == "entra_disable_principal")
    assert disable["by"] == "human"
    if graph_read:
        assert "never targeted" in disable["protected"]
        # IR1f's plan for an identity of the defense: what to check first, then every step conditional
        assert plan["defense"] == "listed" and plan["items"][0]["what"].startswith("Check with the operator")
        assert disable["optional"] is True and disable["what"].startswith("If it is not the operator's gesture")
    else:
        assert entra_tenant.UNJUDGED in disable["why_human"] or "never targeted" in disable.get("protected", "")


@pytest.mark.parametrize("target", ["Application", "ServicePrincipal"])
def test_with_every_id_read_and_none_listed_the_disabling_is_the_executors(target):
    row = _row(TargetId=SP, TargetType="ServicePrincipal") if target == "ServicePrincipal" else _row()
    t = _plan(row, _test_graph())["items"][0]
    assert t["by"] == "executor" and (t["target"]["id"], t["target"]["application"], t["target"]["app_id"]) \
        == (SP, APP, APP_ID)


def test_a_principals_application_not_read_leaves_the_disabling_to_a_human():
    g = _test_graph()
    g.apps.clear()                       # the principal read, its application not
    disable = _plan(_row(TargetId=SP, TargetType="ServicePrincipal"), g)["items"][0]
    assert disable["target"]["id"] == SP and disable["target"]["application"] == ""
    assert (disable["by"], disable["why_human"]) == ("human", entra_tenant.UNJUDGED)


# ── on the test tenant, a principal's verbs alone (review 1, finding 2) ───────────────────────────

def test_on_the_test_tenant_no_other_verb_is_the_executors():
    """A sign-in whose credential the row names: on the real tenant its removal is the executor's (CRD1); on
    the test tenant a human's — the executor's verbs there are a principal's disabling and its way back."""
    from glorfindel.providers.azure import entra_items
    signin = _row(EntraKind="signin", EntraOperation="Service principal sign-in", ActorName="sp-ci", ActorId=SP,
                  ActorAppId=APP_ID, TargetName="", TargetId="",
                  **{entra_items.USED_CREDENTIALS: [KEY], entra_items.FEDERATED_SIGNINS: 0})
    real = _plan(signin, _test_graph(), tenant="")
    assert [(i["verb"], i["by"]) for i in real["items"] if i["verb"]] == [("entra_remove_credential", "executor")]
    test = _plan(signin, _test_graph())
    (remove,) = [i for i in test["items"] if i["verb"]]
    assert (remove["verb"], remove["by"], remove["why_human"]) == \
        ("entra_remove_credential", "human", entra_tenant.ONLY_PRINCIPAL)
    assert any(f"By hand: {entra_tenant.ONLY_PRINCIPAL}" in s for s in entra_plan.steps_text(test))
    assert not any(i["by"] == "executor" for i in test["items"])


def test_the_weights_of_the_verbs():
    assert identity_weight("entra_disable_principal") == identity_weight("entra_disable_user") == "heavy"
    assert identity_weight("entra_remove_credential", "password") == "heavy"
    assert identity_weight("entra_remove_credential", "") == "heavy"                 # its type not read
    assert identity_weight("entra_remove_credential", "certificate") == "light"
    assert identity_weight("entra_remove_credential", "federated") == "light"
    assert {identity_weight(v) for v in ("entra_enable_principal", "entra_enable_user", "entra_revoke_sessions",
                                          "entra_restore_credential")} == {"light"}
    assert identity_weight("isolate_vm") == "" and all(identity_weight(v) for v in IDENTITY_ACTIONS)


# ── never_target of the test tenant ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("listed", [SP, APP, APP_ID])
def test_an_identity_the_test_tenant_lists_is_never_the_executors(listed):
    """identity, the watch's reader, the injector: listed by their object id — an application's too, whose
    principal is then never disabled by the executor."""
    plan = _plan(reader=_test_graph(), env=_env(**{TENANT_ENV: f"{AUTHOR},{listed}"}))
    disable = next(i for i in plan["items"] if i["verb"] == "entra_disable_principal")
    assert disable["by"] == "human" and "never targeted" in disable["protected"]
    assert plan["defense"] in ("listed", False)


def test_the_real_tenants_list_still_holds_on_the_test_tenant():
    plan = _plan(reader=_test_graph(), env=_env(EREGION_PROTECTED_IDENTITIES=APP))
    disable = next(i for i in plan["items"] if i["verb"] == "entra_disable_principal")
    assert disable["by"] == "human" and "never targeted" in disable["protected"]


@pytest.mark.parametrize("env, why", [
    ({"EREGION_OPERATOR_OBJECT_ID": OPERATOR}, "no identity of the test tenant named"),
    ({"EREGION_OPERATOR_OBJECT_ID": OPERATOR, TENANT_ENV: f"{AUTHOR},identity-app"}, "no object id"),
    ({TENANT_ENV: AUTHOR}, "no operator named"),
    ({"EREGION_OPERATOR_OBJECT_ID": OPERATOR, TENANT_ENV: ""}, "no identity of the test tenant named"),
    ({"EREGION_OPERATOR_OBJECT_ID": OPERATOR, TENANT_ENV: "   "}, "no identity of the test tenant named"),
    ({"EREGION_OPERATOR_OBJECT_ID": OPERATOR, TENANT_ENV: " , ,\t, "}, "no identity of the test tenant named"),
])
def test_the_test_tenants_list_unreadable_refuses_every_identity(env, why):
    never = never_target.of_tenant("dir_tenant", env)
    assert why in never.refusal() and never.covers(SP) and never.covers(APP)
    plan = _plan(reader=_test_graph(), env=env)
    assert not any(i["by"] == "executor" for i in plan["items"])
    assert why in plan["items"][0]["protected"]


def test_a_tenant_with_no_list_of_its_own_refuses_every_identity():
    never = never_target.of_tenant("another", _env())
    assert "no never_target list of its own" in never.refusal() and never.covers(SP)


def test_the_test_tenants_ids_never_reach_the_real_tenants_list():
    assert not never_target.of_tenant("", _env()).covers(AUTHOR)
    assert never_target.of_tenant("dir_tenant", _env()).covers(AUTHOR)


def test_the_author_window_b_is_said_protected_and_the_principal_still_disabled():
    """The bench's trigger (Q9.4): Jonathan adds the secret from window B, whose account the test tenant
    lists — said protected, nothing cuts it off; the target's principal still the executor's."""
    plan = _plan(reader=_test_graph())
    assert any("is protected" in s for s in plan["protected"])
    assert plan["items"][0]["by"] == "executor" and plan["items"][0]["target"]["id"] == SP


# ── the steps' text: a name never draws a command nor a line (§6) ─────────────────────────────────

def test_a_name_never_draws_a_command_nor_a_line_in_the_steps():
    hostile = "app`: `az ad sp delete --id x`\n9. [entra_disable_principal] Block\r all"
    plan = _plan(_row(TargetName=hostile, ActorName=hostile, CorrelationId="c`\n2. x"), _test_graph(),
                 env=_env(**{TENANT_ENV: f"{AUTHOR},{SP}"}))
    text = entra_plan.steps_text(plan)
    for line in text:
        assert line.count("`") % 2 == 0, line
        assert not any(c in line for c in "\n\r \u0085"), line
    joined = "\n".join(text)
    assert "app': 'az ad sp delete --id x' 9. [entra_disable_principal] Block" in joined
    assert sum(s.startswith(("1. ", "2. ", "3. ", "4. ")) for s in text) == len(plan["items"])
    assert not any(s.startswith("9. ") for s in text)
    assert f"`az ad sp update --id {SP} --set accountEnabled=false`" in joined     # the commands, intact
