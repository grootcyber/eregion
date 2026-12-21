"""CPW1 (#2024): the cards « Azure role assigned » and « NSG changed outside Glorfindel » show what was written.

The measure of 18/12 (the bench): the operation's Start line carries its request (`Properties_d.requestbody`:
for a role, `roleDefinitionId` and `principalId`, `principalType` on half of them), a NSG's Accept line its
response (`Properties_d.responseBody`), its Success line neither; Terraform writes a NSG with all its rules,
one PUT. Held here, no real id (zero GUIDs, the public GUIDs of built-in roles):
  - the two shipped queries take the body on the operation's own lines, never when they name several callers;
  - a role: its name (built-in without a read, a custom one read and cached, a 404 said, never a name), the
    privileged mark (`PRIVILEGED_ROLES`, the one place), the principal's type as written (never guessed), the
    principal named when known (Glorfindel, an operator, an injector, a VM's identity), else unknown — never
    named from the row's mark, which is its caller's —, the scope read in the assignment's id;
  - a NSG: each rule, a rule open to any source marked (inbound, not a Deny), those first, the list bounded;
  - display only: the dedup, the severity and the action do not read it; the row the signal carries is
    without the bodies; the card (escalations, TO JUDGE) carries `wrote`, its reason says « Wrote: … »;
  - what cannot be read is said (A0): an unreadable body shown at its start, cleaned.
Mutants M6132–M6139 (scripts/mutants/CPW1.py).
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from glorfindel import card_wrote
from glorfindel.card_target import Topology
from glorfindel.card_wrote import (BUILTIN_ROLES, IDENTITIES_UNREAD, NO_BODY, NO_TYPE, NOT_CARRIED,
                                   PRIVILEGED_ROLES, ROLE_GONE, ROLE_NO_READER, RULES_MAX, SEVERAL,
                                   UNKNOWN_PRINCIPAL, UNREADABLE, WHOLE_LIST, RoleNames, of_row, said)
from glorfindel.detection_rules import RulePoller, _row_identity
from . import test_activity_operation_read as op_read
from .test_activity_logs import _graph, _initial, _llm
from .test_card_target import (AZURE, BREE, GONDOLIN, GROUP, NSG, NSG_OP, ROLE, ROLE_OP, SUB, _activity,
                               _low, _Registry, _shipped, _Workspace)

OWNER = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635"
CONTRIBUTOR = "b24988ac-6180-42a0-ab88-20f7382dd24c"
UAA = "18d7d88d-d35e-4fb5-a5c3-7773c20a72d9"
RBAC_ADMIN = "f58310d9-a9f6-439a-9e8d-f62e7b41a168"
READER = "acdd72a7-3385-48ef-bd42-f606fba81ae7"
METRICS_PUBLISHER = "3913510d-42f4-4e42-8a64-420c390055eb"
CUSTOM = "00000000-0000-0000-0000-0000000000d1"
PRINCIPAL = "00000000-0000-0000-0000-0000000000e1"
VM_PRINCIPAL = "00000000-0000-0000-0000-0000000000e2"
OPERATOR = "00000000-0000-0000-0000-0000000000e3"
INJECTOR = "00000000-0000-0000-0000-0000000000e4"
OWN = "00000000-0000-0000-0000-0000000000e5"
RESTORER = "00000000-0000-0000-0000-0000000000e6"     # WHO6: one of GLORFINDEL_RESTORE_PRINCIPALS
DCR = f"{GROUP}/providers/Microsoft.Insights/dataCollectionRules/dcr-example"
NSG_WRITE = "MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/WRITE"


def _role_def(guid, at=SUB):
    return f"{at}/providers/Microsoft.Authorization/roleDefinitions/{guid}"


def _assignment(scope):
    return f"{scope}/providers/Microsoft.Authorization/roleAssignments/00000000-0000-0000-0000-0000000000a1"


def _role_body(guid=OWNER, principal=PRINCIPAL, ptype="ServicePrincipal", **extra):
    props = {"roleDefinitionId": _role_def(guid), "principalId": principal, **extra}
    if ptype is not None:
        props["principalType"] = ptype
    return json.dumps({"properties": props})


def _role_row(body=None, scope=GROUP, **extra):
    row = _activity(ROLE_OP, _assignment(scope), Callers=1, **extra)
    row["WriteRequest"] = _role_body() if body is None else body
    return row


def _rule(name, source="10.0.0.0/8", access="Allow", direction="Inbound", priority=100, **extra):
    props = {"access": access, "direction": direction, "priority": priority, "protocol": "Tcp",
             "destinationPortRange": "22", "sourceAddressPrefix": source, "destinationAddressPrefix": "*",
             "sourcePortRange": "*", **extra}
    return {"name": name, "properties": props}


def _nsg_body(*rules):
    return json.dumps({"location": "westeurope", "properties": {"securityRules": list(rules)}})


def _nsg_row(request="", response="", op=NSG_WRITE, rid=NSG, **extra):
    row = _activity(op, rid, Callers=1, **extra)
    row["WriteRequest"], row["WriteResponse"] = request, response
    return row


@pytest.fixture(autouse=True)
def _no_ambient_identity(monkeypatch):
    for name in ("AZURE_CLIENT_ID", "GLORFINDEL_OWN_CALLERS", "EREGION_OPERATOR_OBJECT_ID",
                 "EREGION_INJECTOR_OBJECT_ID", "EREGION_STRATUS_OBJECT_ID", "EREGION_STRATUS_CLIENT_ID",
                 "EREGION_SERVICE_PRINCIPALS"):
        monkeypatch.delenv(name, raising=False)


def _topology(identity_vms=None):
    return Topology(lambda: {**AZURE, "identity_vms": identity_vms or {}})


# ── the shipped queries: the body on the operation's own lines ──────────────────

def _lines(rule, status_bodies, corr="c-1", caller=op_read.OUTSIDER, oid=op_read.OUTSIDER_OID):
    out = []
    for i, (status, props) in enumerate(status_bodies):
        line = op_read._line(rule, status, 5 - i, corr=corr, caller=caller, oid=oid)
        if props is not None:
            line["Properties_d"] = props
        out.append(line)
    return out


def test_the_role_query_takes_the_request_on_the_start_line():
    body = _role_body()
    [row] = op_read._run("role-assignment-write", _lines("role-assignment-write", [
        ("Start", {"requestbody": body}), ("Success", {})]))
    assert row["WriteRequest"] == body
    assert "WriteResponse" not in row


def test_the_nsg_query_takes_the_request_and_the_response_on_their_lines():
    request, response = _nsg_body(_rule("a")), _nsg_body(_rule("a"), _rule("b"))
    [row] = op_read._run("nsg-change-outside-glorfindel", _lines("nsg-change-outside-glorfindel", [
        ("Start", {"requestbody": request}), ("Accept", {"responseBody": response}), ("Success", {})]))
    assert row["WriteRequest"] == request and row["WriteResponse"] == response


def test_lines_of_several_callers_carry_no_body():
    rule = "role-assignment-write"
    lines = _lines(rule, [("Start", {"requestbody": _role_body()})])
    lines += _lines(rule, [("Success", None)], caller="other@example.org",
                    oid="00000000-0000-0000-0000-0000000000f9")
    [row] = op_read._run(rule, lines)
    assert row["Callers"] == 2 and not row["WriteRequest"]
    # And the reader says so, even when a copy of the rule would carry one (M6137).
    w = of_row({**_role_row(), "Callers": 2})
    assert w["limits"] == [SEVERAL] and not w["role_id"] and not w["privileged"]


# ── a role: its name, its mark ──────────────────────────────────────────────────

def test_the_privileged_roles_live_in_one_place():
    """M6132: the list, whole — every right, or the right to grant one."""
    assert set(PRIVILEGED_ROLES) == {OWNER, CONTRIBUTOR, UAA, RBAC_ADMIN}
    assert set(PRIVILEGED_ROLES) <= set(BUILTIN_ROLES)
    for guid in PRIVILEGED_ROLES:
        w = of_row(_role_row(_role_body(guid)))
        assert w["privileged"] is True and w["role_name"] == PRIVILEGED_ROLES[guid]
        assert w["role_name_from"] == "builtin"


def test_a_built_in_role_is_named_without_a_read_and_not_privileged():
    reads = []
    w = of_row(_role_row(_role_body(READER)), role_names=reads.append)
    assert w["role_name"] == "Reader" and w["role_name_from"] == "builtin" and not w["privileged"]
    assert reads == []


def test_a_type_not_written_is_said_never_guessed():
    """The bench: Monitoring Metrics Publisher given by Terraform without its principal's type (M6138)."""
    w = of_row(_role_row(_role_body(METRICS_PUBLISHER, ptype=None)))
    assert w["principal_type"] == "" and NO_TYPE in w["limits"]
    assert " to principal " in said(w)
    w = of_row(_role_row(_role_body(METRICS_PUBLISHER, ptype="ServicePrincipal")))
    assert w["principal_type"] == "ServicePrincipal" and NO_TYPE not in w["limits"]


def test_a_custom_role_is_read_once_and_kept():
    calls = []

    def reader(role_id):
        calls.append(role_id)
        return "Example Operator"

    now = [0.0]
    names = RoleNames(reader, clock=lambda: now[0])
    w = of_row(_role_row(_role_body(CUSTOM)), role_names=names)
    assert w["role_name"] == "Example Operator" and w["role_name_from"] == "azure" and not w["privileged"]
    of_row(_role_row(_role_body(CUSTOM)), role_names=names)
    assert len(calls) == 1
    now[0] = card_wrote.NAME_TTL_S + 1
    of_row(_role_row(_role_body(CUSTOM)), role_names=names)
    assert len(calls) == 2


def test_a_role_definition_gone_is_said_never_a_name():
    """M6134: a 404 is « no longer exists », its name empty — never « the role exists »."""
    from glorfindel.providers.azure.subscriptions import ArmReadError

    def gone(_):
        raise ArmReadError(404, "RoleDefinitionDoesNotExist")

    now = [0.0]
    names = RoleNames(gone, clock=lambda: now[0])
    assert names(_role_def(CUSTOM)) == ("", ROLE_GONE)
    w = of_row(_role_row(_role_body(CUSTOM)), role_names=names)
    assert w["role_name"] == "" and w["role_name_from"] == "" and ROLE_GONE in w["limits"]
    assert f"role {CUSTOM} " in said(w)


def test_another_refusal_says_its_status_and_is_tried_again_later():
    from glorfindel.providers.azure.subscriptions import ArmReadError
    calls = []

    def refused(_):
        calls.append(1)
        raise ArmReadError(403, "AuthorizationFailed")

    now = [0.0]
    names = RoleNames(refused, clock=lambda: now[0])
    assert names(_role_def(CUSTOM)) == ("", "The role's name not read (HTTP 403).")
    names(_role_def(CUSTOM))
    assert len(calls) == 1
    now[0] = card_wrote.ERROR_TTL_S + 1
    names(_role_def(CUSTOM))
    assert len(calls) == 2
    assert RoleNames(lambda _: (_ for _ in ()).throw(TimeoutError()))(_role_def(CUSTOM))[1] == \
        "The role's name not read (TimeoutError)."


def test_a_custom_role_in_a_dry_run_is_said_unread():
    w = of_row(_role_row(_role_body(CUSTOM)))
    assert w["role_name"] == "" and ROLE_NO_READER in w["limits"]


# ── a role: the principal ───────────────────────────────────────────────────────

def test_an_unknown_principal_is_said_unknown_even_under_glorfindel_s_mark():
    """M6135: the row's mark (GlorfindelIdentity) is its caller's, never its principal's."""
    w = of_row(_role_row(GlorfindelIdentity=True), topology=_topology())
    assert w["principal_known"] == "" and w["principal_name"] == "" and UNKNOWN_PRINCIPAL in w["limits"]
    assert w["principal_id"] == PRINCIPAL
    assert f"ServicePrincipal {PRINCIPAL} (unknown principal)" in said(w)


def test_glorfindel_an_operator_an_injector_are_named(monkeypatch):
    """WHO6: a principal that restores (GLORFINDEL_RESTORE_PRINCIPALS) named too, by caller_who's reading."""
    monkeypatch.setenv("GLORFINDEL_OWN_CALLERS", OWN)
    monkeypatch.setenv("EREGION_OPERATOR_OBJECT_ID", OPERATOR)
    monkeypatch.setenv("EREGION_INJECTOR_OBJECT_ID", INJECTOR)
    monkeypatch.setenv("GLORFINDEL_RESTORE_PRINCIPALS", RESTORER.upper())
    for pid, known, name in ((OWN, "glorfindel", "Glorfindel"), (OPERATOR, "operator", "an operator"),
                             (INJECTOR.upper(), "injector", "Orodruin"),
                             (RESTORER, "restore", "a principal that restores")):
        w = of_row(_role_row(_role_body(principal=pid)), topology=_topology())
        assert (w["principal_known"], w["principal_name"]) == (known, name)
        assert UNKNOWN_PRINCIPAL not in w["limits"] and "(unknown principal)" not in said(w)


def test_a_vm_s_identity_is_named_by_its_vm():
    vms = {VM_PRINCIPAL: [[_low(BREE), "system"], [_low(GONDOLIN), "user"]]}
    w = of_row(_role_row(_role_body(principal=VM_PRINCIPAL)), topology=_topology(vms))
    assert w["principal_known"] == "vm"
    assert w["principal_vms"] == [{"id": _low(BREE), "name": "vm-celebrimbor-bree", "identity": "system"},
                                  {"id": _low(GONDOLIN), "name": "vm-celebrimbor-gondolin", "identity": "user"}]
    assert w["principal_name"] == "vm-celebrimbor-bree and 1 more VM(s)"


def test_identities_not_read_are_said():
    w = of_row(_role_row(), topology=Topology(lambda: {**AZURE, "identity_vms": None}))
    assert w["principal_known"] == "" and IDENTITIES_UNREAD in w["limits"]
    w = of_row(_role_row(), topology=None)
    assert IDENTITIES_UNREAD in w["limits"]


# ── a role: the scope ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("scope,kind,name,typ", [
    (SUB, "subscription", "00000000-0000-0000-0000-000000000000", ""),
    (GROUP, "resource_group", "rg-celebrimbor", ""),
    (DCR, "resource", "dcr-example", "microsoft.insights/datacollectionrules"),
    ("/providers/Microsoft.Management/managementGroups/mg-example", "management_group", "mg-example", ""),
    ("", "root", "/", ""),
])
def test_the_scope_is_read_in_the_assignment_s_id(scope, kind, name, typ):
    w = of_row(_role_row(scope=scope))
    assert (w["scope_kind"], w["scope_name"], w["scope_type"]) == (kind, name, typ)
    assert f"at {kind.replace('_', ' ')} {name}." in said(w)


def test_a_scope_not_in_the_id_is_read_in_the_body_and_says_so():
    row = _role_row(_role_body(scope=GROUP))
    row["_ResourceId"] = "not-an-assignment"
    w = of_row(row)
    assert w["scope_kind"] == "resource_group" and card_wrote.SCOPE_FROM_BODY in w["limits"]


# ── what cannot be read ─────────────────────────────────────────────────────────

def test_a_copy_of_the_rule_without_the_columns_says_so():
    row = _role_row()
    del row["WriteRequest"]
    w = of_row(row)
    assert w["limits"][0] == NOT_CARRIED and not w["role_id"]
    assert said(w) == f" What was written is not read: {NOT_CARRIED}"


def test_no_body_is_said():
    w = of_row(_role_row(""))
    assert NO_BODY in w["limits"]
    w = of_row(_nsg_row())
    assert w["limits"] == [NO_BODY] and w["rules"] == [] and "not read" in said(w)


def test_an_unreadable_body_is_shown_at_its_start_cleaned():
    w = of_row(_role_row('{"properties": {"roleDefinitionId"\u202e\x07 cut'))
    assert UNREADABLE in w["limits"]
    assert w["body_unread"].startswith('{"properties": {"roleDefinitionId"')
    assert "\u202e" not in w["body_unread"] and "\x07" not in w["body_unread"]
    w = of_row(_nsg_row("x" * (card_wrote.BODY_MAX + 1)))
    assert w["limits"] == [card_wrote.TOO_LONG] and len(w["body_unread"]) == card_wrote.RAW_MAX


def test_another_operation_and_a_summary_card_carry_nothing():
    assert of_row(_activity("MICROSOFT.COMPUTE/SNAPSHOTS/WRITE", GROUP)) is None
    assert of_row({**_role_row(), "OmittedOperations": "[]"}) is None
    assert said(None) == ""


# ── a NSG: its rules ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("source", ["*", "Internet", "0.0.0.0/0", "Any"])
def test_a_rule_open_to_any_source_is_marked(source):
    """M6136: `*` (Azure's any), Internet, 0.0.0.0/0."""
    w = of_row(_nsg_row(_nsg_body(_rule("allow-ssh-any", source=source))))
    [rule] = w["rules"]
    assert rule["open_source"] is True and rule["sources"] == [source]
    assert "open to any source: allow-ssh-any." in said(w)


def test_a_deny_an_outbound_a_narrow_rule_are_not_open():
    w = of_row(_nsg_row(_nsg_body(_rule("deny-any", source="*", access="Deny"),
                                  _rule("out-any", source="*", direction="Outbound"),
                                  _rule("narrow", source="10.0.0.0/8"))))
    assert [r["open_source"] for r in w["rules"]] == [False, False, False]
    assert "open to any source" not in said(w)


def test_a_nsg_write_shows_its_whole_list_open_rules_first():
    body = _nsg_body(_rule("narrow", priority=200), _rule("allow-web-any", source="*", priority=300,
                                                          destinationPortRanges=["80", "443"]),
                     _rule("asg", sourceApplicationSecurityGroups=[{"id": f"{GROUP}/providers/Microsoft.Network/"
                                                                           "applicationSecurityGroups/asg-web"}]))
    w = of_row(_nsg_row(response=body))
    assert w["from"] == "response" and w["changed"] == "all" and WHOLE_LIST in w["limits"]
    assert [r["name"] for r in w["rules"]] == ["allow-web-any", "narrow", "asg"]
    first = w["rules"][0]
    assert first == {"name": "allow-web-any", "direction": "Inbound", "access": "Allow", "priority": 300,
                     "protocol": "Tcp", "ports": ["22", "80", "443"], "sources": ["*"], "destinations": ["*"],
                     "open_source": True}
    assert w["rules"][2]["sources"] == ["10.0.0.0/8", "asg:asg-web"]
    assert said(w) == (" Wrote: 3 rule(s), the whole list (what changed is not known); "
                       "open to any source: allow-web-any.")
    # The request first, when its line carries it.
    assert of_row(_nsg_row(_nsg_body(_rule("a")), body))["from"] == "request"


def test_the_list_is_bounded_and_never_leaves_an_open_rule_out():
    rules = [_rule(f"r{i}", priority=100 + i) for i in range(RULES_MAX + 5)] + [_rule("last-open", source="*")]
    w = of_row(_nsg_row(_nsg_body(*rules)))
    assert len(w["rules"]) == RULES_MAX and w["rules_omitted"] == 6
    assert w["rules"][0]["name"] == "last-open"
    assert said(w).startswith(f" Wrote: {RULES_MAX + 6} rule(s)")


def test_one_rule_written_alone_and_the_deletions():
    rid = f"{NSG}/securityRules/allow-rdp"
    body = json.dumps({"properties": _rule("", source="*")["properties"]})
    w = of_row(_nsg_row(body, op=NSG_OP, rid=rid))
    assert w["changed"] == "rule" and w["rule"] == "allow-rdp" and WHOLE_LIST not in w["limits"]
    assert w["rules"][0]["name"] == "allow-rdp" and w["rules"][0]["open_source"]
    assert said(w) == " Wrote: 1 rule(s); open to any source: allow-rdp."
    for op, r in (("MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/SECURITYRULES/DELETE", rid),
                  ("MICROSOFT.NETWORK/NETWORKSECURITYGROUPS/DELETE", NSG)):
        w = of_row(_nsg_row(op=op, rid=r))
        assert w["deleted"] is True and w["rules"] == [] and w["limits"] == [] and said(w) == ""


def test_a_body_with_no_rule_says_so():
    w = of_row(_nsg_row(json.dumps({"properties": {"provisioningState": "Updating"}})))
    assert w["rules"] == [] and card_wrote.NO_RULE in w["limits"]


# ── through the RulePoller and the card: display only ───────────────────────────

def _poll(rule_name, rows, identity_vms=None, role_names=None):
    rule = _shipped(rule_name)
    sent: list = []
    p = RulePoller([rule], sent.append, topology=_topology(identity_vms), role_names=role_names)
    p._status = {}
    p._detector = lambda _rule: _Workspace(rows)
    p._registry = _Registry(BREE, GONDOLIN)
    p.poll_once(rule)
    p.stop()
    return sent


def test_the_signal_carries_wrote_and_its_row_no_body():
    [sig] = _poll("role-assignment-write", [_role_row()])
    w = sig["context"]["wrote"]
    assert w["kind"] == "role_assignment" and w["role_name"] == "Owner" and w["privileged"]
    row = sig["raw_signal"]["first_result_row"]
    assert "WriteRequest" not in row and row["CorrelationId"] == "c-1"


def test_a_privileged_role_is_a_mark_never_the_severity():
    """M6139: Owner and Reader, the same severity."""
    owner = _poll("role-assignment-write", [_role_row()])[0]
    reader = _poll("role-assignment-write", [_role_row(_role_body(READER))])[0]
    assert owner["severity"] == reader["severity"]
    assert owner["context"]["wrote"]["privileged"] and not reader["context"]["wrote"]["privileged"]


def test_the_body_is_never_in_the_dedup():
    """M6133: the same operation, read again with another body (its Accept line ingested late), is one."""
    a = _role_row()
    b = {**a, "WriteRequest": _role_body(READER)}
    assert _row_identity(a) == _row_identity(b)
    n = _nsg_row(_nsg_body(_rule("a")))
    assert _row_identity(n) == _row_identity({**n, "WriteResponse": _nsg_body(_rule("b"))})


def test_the_card_carries_wrote_and_says_it(tmp_path, monkeypatch):
    from glorfindel import escalations
    [sig] = _poll("role-assignment-write", [_role_row()])
    connector = MagicMock(dry_run=False)
    with patch("litellm.completion", return_value=_llm("isolate_vm")) as llm:
        final = _graph(tmp_path, monkeypatch, connector).invoke(_initial(sig))
    llm.assert_not_called()
    assert final["action"] == ""
    [card] = escalations.pending()
    assert card["wrote"] == sig["context"]["wrote"]
    assert "Wrote: role Owner (privileged) to ServicePrincipal" in card["reason"]
    assert "(unknown principal), at resource group rg-celebrimbor." in card["reason"]
    [judged] = escalations.to_judge()
    assert judged["wrote"] == card["wrote"]


def test_record_keeps_wrote_and_a_card_without_it_has_none():
    from glorfindel import escalations
    wrote = of_row(_nsg_row(_nsg_body(_rule("a", source="*"))))
    eid = escalations.record(signal_id="s", resource_id=NSG, action="", escalation_type="control_plane_change",
                             reason="x", wrote=wrote)
    other = escalations.record(signal_id="t", resource_id=ROLE, action="", escalation_type="control_plane_change",
                               reason="y")
    cards = {c["id"]: c for c in escalations.pending()}
    assert cards[eid]["wrote"] == wrote and "wrote" not in cards[other]


# ── the readers on Azure (fakes) ────────────────────────────────────────────────

def test_identity_vms_reads_system_and_user_identities():
    from glorfindel.providers.azure.role_names import identity_vms
    vm = SimpleNamespace(id=BREE, identity=SimpleNamespace(
        principal_id=VM_PRINCIPAL.upper(),
        user_assigned_identities={"x": SimpleNamespace(principal_id=PRINCIPAL)}))
    bare = SimpleNamespace(id=GONDOLIN, identity=None)
    compute = SimpleNamespace(virtual_machines=SimpleNamespace(list_all=lambda: [vm, bare]))
    assert identity_vms(compute) == {VM_PRINCIPAL: [[_low(BREE), "system"]], PRINCIPAL: [[_low(BREE), "user"]]}

    def boom():
        raise RuntimeError("refused")
    assert identity_vms(SimpleNamespace(virtual_machines=SimpleNamespace(list_all=boom))) is None


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body, self.ok = status, body, 200 <= status < 300

    def json(self):
        return self._body


def test_the_role_definition_reader():
    from glorfindel.providers.azure.role_names import RoleDefinitionReader
    from glorfindel.providers.azure.subscriptions import ArmReadError
    cred = SimpleNamespace(get_token=lambda scope: SimpleNamespace(token="t"))
    calls = []

    def get(url, **kw):
        calls.append(url)
        return answer
    reader = RoleDefinitionReader(credential=cred, get=get)
    with pytest.raises(ValueError):
        reader("https://example.org/x?y")
    assert calls == []
    answer = _Resp(200, {"properties": {"roleName": "Example Operator"}})
    assert reader(_role_def(CUSTOM)) == "Example Operator"
    assert calls[-1].endswith(_role_def(CUSTOM))
    answer = _Resp(404, {"error": {"code": "RoleDefinitionDoesNotExist"}})
    with pytest.raises(ArmReadError) as e:
        reader(_role_def(CUSTOM))
    assert e.value.status_code == 404
    answer = _Resp(200, {"properties": {}})
    with pytest.raises(RuntimeError):
        reader(_role_def(CUSTOM))
