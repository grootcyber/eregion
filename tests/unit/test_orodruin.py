"""O1: Orodruin arms itself only if its contract holds — otherwise the injector touches
nothing; every injector call is journaled before it runs; the kill revokes before it
stops. Mutants M64–M66 (scripts/mutation_check.py) are measured here."""
import base64
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import eregion_core.orodruin as orodruin
from eregion_core.next_link import MAX_PAGES, NotALink
from annatar.runner.engine import Engine
from tests.unit.test_engine import EXFIL_YAML, _make_collector, _make_executor

SUB = "sub-123"
BENCH = f"/subscriptions/{SUB}/resourceGroups/rg-celebrimbor"
HOLDS = {
    "identity": lambda: [],
    "graph": lambda: [],
    "network": lambda: [],
    "cap": lambda: ([], {"max_injections": 20, "max_run_s": 3600}),
}


def _readers(**overrides):
    return {**HOLDS, **overrides}


# ── check: armed only if every guarantee holds, fail closed ─────────────────────

def test_a_contract_that_holds_is_armed():
    verdict = orodruin.check(HOLDS)
    assert verdict.armed and verdict.missing == []
    assert verdict.cap["max_injections"] == 20


@pytest.mark.parametrize("name, result, code", [
    ("identity", [orodruin._miss("identity_outside_bench", "x")], "identity_outside_bench"),
    ("graph", [orodruin._miss("graph_unlisted_right", "x")], "graph_unlisted_right"),
    ("network", [orodruin._miss("network_open", "1.1.1.1:443")], "network_open"),
    ("cap", ([orodruin._miss("cap_missing", "x")], {}), "cap_missing"),
])
def test_one_missing_guarantee_makes_it_passive(name, result, code):
    verdict = orodruin.check(_readers(**{name: lambda: result}))
    assert verdict.verdict == orodruin.PASSIVE
    assert [m["code"] for m in verdict.missing] == [code]


@pytest.mark.parametrize("name", ["identity", "graph", "network", "cap"])
def test_a_contract_that_cannot_be_read_is_passive(name):
    def boom():
        raise RuntimeError("API unreachable")
    verdict = orodruin.check(_readers(**{name: boom}))
    assert not verdict.armed
    assert verdict.missing[0]["code"] == f"{name}_unreadable"


# ── #1003: the Stratus guarantees gate only an arming FOR Stratus ────────────────

def _readers_stratus_fail():
    """The current READERS with the four base guarantees holding and the two Stratus guarantees
    failing — a run with EREGION_STRATUS_SUBSCRIPTION set but no assertion/proof mounted (Gothmog's
    case, found at the bench, G1)."""
    return {**HOLDS,
            "stratus": lambda: [orodruin._miss("stratus_unreadable", "no assertion")],
            "sandbox": lambda: [orodruin._miss("stratus_sandbox_unreadable", "no proof")]}


def test_the_stratus_guarantees_gate_only_an_arming_for_stratus(monkeypatch):
    """#1003: with the Stratus guarantees failing (the subscription set, no assertion), the default
    check — Gothmog, an Annatar VM run, the drill, orodruin-check — arms on the base contract; only
    check(for_stratus=True) judges them."""
    monkeypatch.setattr(orodruin, "READERS", _readers_stratus_fail())
    assert orodruin.check().armed                       # the base contract (Gothmog &c.)
    assert orodruin.check(for_stratus=False).armed      # same, explicit
    strat = orodruin.check(for_stratus=True)            # a Stratus arming judges them
    assert strat.verdict == orodruin.PASSIVE
    assert {m["code"] for m in strat.missing} == {"stratus_unreadable", "stratus_sandbox_unreadable"}


def test_the_base_set_is_derived_from_the_current_readers(monkeypatch):
    """The base set is taken from READERS at check time, not a snapshot — a swap of a base reader
    reaches the default check, never a stale un-swapped one."""
    monkeypatch.setattr(orodruin, "READERS",
                        _readers(identity=lambda: [orodruin._miss("identity_outside_bench", "x")],
                                 stratus=lambda: [], sandbox=lambda: []))
    verdict = orodruin.check()
    assert verdict.verdict == orodruin.PASSIVE
    assert [m["code"] for m in verdict.missing] == ["identity_outside_bench"]


def test_arm_judges_the_stratus_guarantees_only_for_stratus(monkeypatch):
    """#1003: arm(for_stratus=True) judges the Stratus guarantees (passive when they fail); the
    default (Gothmog &c.) skips them and arms on the base contract, with for_stratus False."""
    monkeypatch.setattr(orodruin, "READERS", _readers_stratus_fail())
    verdict, base = orodruin.arm("r", "gothmog")
    assert base is not None and base.for_stratus is False
    verdict, strat = orodruin.arm("r", "annatar", for_stratus=True)
    assert strat is None and verdict.verdict == orodruin.PASSIVE


def test_arm_for_stratus_marks_the_session_when_the_guarantees_hold(monkeypatch):
    """A Stratus arming whose guarantees hold marks the session for_stratus, so the executor lets
    the phase run (stratus_host.py)."""
    monkeypatch.setattr(orodruin, "READERS", _readers(stratus=lambda: [], sandbox=lambda: []))
    _, session = orodruin.arm("r", "annatar", for_stratus=True)
    assert session is not None and session.for_stratus is True


def test_a_session_built_without_the_flag_is_not_for_stratus():
    """The Session field defaults to False — a session built without the flag never carries the
    Stratus guarantees, so the executor refuses its phases (fail closed by omission, #1003)."""
    assert orodruin.Session("r", "gothmog", 5).for_stratus is False


def test_a_supplied_base_verdict_cannot_mark_a_stratus_session(monkeypatch):
    """#1003: a for_stratus arming judges the guarantees itself — a caller's pre-computed base
    verdict (the drill passes one) can never mark a Stratus session when the guarantees are
    unproven; arm recomputes for Stratus rather than trusting the two arguments to agree."""
    monkeypatch.setattr(orodruin, "READERS", _readers_stratus_fail())
    base = orodruin.check()                              # an armed base verdict (guarantees unjudged)
    assert base.armed
    verdict, session = orodruin.arm("r", "annatar", verdict=base, for_stratus=True)
    assert session is None and verdict.verdict == orodruin.PASSIVE


# ── STG1 (#1980): the Stratus guarantees READ, never assumed; the base never reads them ──

def _never(name):
    def reader():
        raise AssertionError(f"the base contract read {name}")
    return reader


@pytest.mark.parametrize("subscription", [None, "11111111-1111-1111-1111-111111111111"])
def test_the_base_contract_never_reads_the_stratus_guarantees(monkeypatch, subscription):
    """STG1 (#1980), point 3: Gothmog, a VM run, the drill, orodruin-check arm on the base contract
    and call neither read_stratus nor read_sandbox — with EREGION_STRATUS_SUBSCRIPTION set or not.
    A reader that raises would turn into ``*_unreadable`` (passive): armed proves it was not
    called."""
    if subscription is None:
        monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION", raising=False)
    else:
        monkeypatch.setenv("EREGION_STRATUS_SUBSCRIPTION", subscription)
    monkeypatch.setattr(orodruin, "READERS",
                        _readers(stratus=_never("stratus"), sandbox=_never("sandbox")))
    verdict = orodruin.check()
    assert verdict.armed and verdict.missing == []
    verdict, session = orodruin.arm("r", "gothmog")
    assert session is not None and session.guarantees == frozenset()


def test_a_stratus_arming_without_the_dedicated_subscription_is_passive(monkeypatch):
    """STG1 (#1980), point 1: the real read_stratus, EREGION_STRATUS_SUBSCRIPTION unset, makes the
    Stratus guarantee MISSING — never inert, so the run never arms and never falls back to the
    host's identity. The reason names the variable; the sandbox is read all the same (point 2)."""
    monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION", raising=False)
    sandbox_read: list = []

    def sandbox():
        sandbox_read.append(1)
        return []
    monkeypatch.setattr(orodruin, "READERS",
                        _readers(stratus=orodruin.read_stratus, sandbox=sandbox))
    verdict = orodruin.check(for_stratus=True)
    assert verdict.verdict == orodruin.PASSIVE
    assert [m["code"] for m in verdict.missing] == ["stratus_subscription_unset"]
    assert "EREGION_STRATUS_SUBSCRIPTION" in verdict.missing[0]["detail"]
    assert sandbox_read == [1]
    _, session = orodruin.arm("r", "annatar", for_stratus=True)
    assert session is None


def test_a_directory_arming_reads_the_real_sandbox_without_the_subscription(monkeypatch, tmp_path):
    """STG1 (#1980), point 2: a directory arming names no dedicated subscription, yet the real
    read_sandbox reads its proof — no proof file here, so the directory run stays passive."""
    monkeypatch.delenv("EREGION_STRATUS_SUBSCRIPTION", raising=False)
    monkeypatch.setattr(orodruin, "SANDBOX_PROOF", str(tmp_path / "absent-proof"))
    monkeypatch.setattr(orodruin, "READERS",
                        _readers(stratus=_never("stratus"), sandbox=orodruin.read_sandbox))
    verdict = orodruin.check(for_directory=True)
    assert [m["code"] for m in verdict.missing] == ["stratus_sandbox_unreadable"]


# ── identity: inside the bench, and the rights the injectors need ───────────────

# SEC5 (V-29): the effective rights on the group are reads; the writes come from an assignment
# on each enrolled VM and each experiment.
ALL_RIGHTS = [{"actions": list(orodruin.READ_ACTIONS), "notActions": []}]
VM = BENCH + "/providers/Microsoft.Compute/virtualMachines/vm-celebrimbor-gondolin"
EXPERIMENT = BENCH + "/providers/Microsoft.Chaos/experiments/exp-celebrimbor-gondolin-shutdown"
READ_ROLE, VM_ROLE, CHAOS_ROLE = "/defs/read", "/defs/vm", "/defs/chaos"
ROLES = {READ_ROLE: list(orodruin.READ_ACTIONS), VM_ROLE: list(orodruin.VM_ACTIONS),
         CHAOS_ROLE: list(orodruin.CHAOS_ACTIONS)}


def _assignment(scope, role="/providers/Microsoft.Authorization/roleDefinitions/r1"):
    return {"properties": {"scope": scope, "roleDefinitionId": role}}


def _enrolled():
    """What infra/orodruin/main.tf assigns: reads on the group, writes per enrolled resource."""
    return [_assignment(BENCH, READ_ROLE), _assignment(VM, VM_ROLE),
            _assignment(EXPERIMENT, CHAOS_ROLE)]


def _roles(other=None):
    return lambda r: ROLES.get(r, other if other is not None else ["*"])


def test_assignments_inside_the_bench_with_the_rights_hold():
    missing = orodruin.assess_identity(_enrolled(), _roles(), ALL_RIGHTS, BENCH,
                                       sees_subscription=True)
    assert missing == []


def test_a_write_on_the_whole_bench_group_is_missing():
    """SEC5 (V-29, #182): runCommand on the group reaches every VM of it, enrolled or not —
    the pre-observation's too. Passive, whether the listing shows it or the rights do."""
    missing = orodruin.assess_identity(
        [_assignment(BENCH, "/defs/old-injector"), *_enrolled()[1:]],
        lambda r: ROLES.get(r, list(orodruin.REQUIRED_ACTIONS)), ALL_RIGHTS, BENCH,
        sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_group_wide"]
    assert "runCommand" in missing[0]["detail"]
    wide = [{"actions": list(orodruin.REQUIRED_ACTIONS), "notActions": []}]
    missing = orodruin.assess_identity(_enrolled(), _roles(), wide, BENCH, sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_group_wide"]


def test_a_write_granted_on_no_enrolled_resource_is_missing():
    """With an experiment in the group, its rights are asked; without one (Celebrimbor's chaos
    off, the default), they are not — Annatar stays armed (SEC5, after the 5.5 review)."""
    missing = orodruin.assess_identity(_enrolled()[:2], _roles(), ALL_RIGHTS, BENCH,
                                       sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_missing_right"] * 2
    assert all("Microsoft.Chaos/experiments" in m["detail"] for m in missing)
    assert orodruin.assess_identity(_enrolled()[:2], _roles(), ALL_RIGHTS, BENCH,
                                    sees_subscription=True, experiments=False) == []
    # The VM's writes are asked whatever the experiments.
    missing = orodruin.assess_identity(_enrolled()[:1], _roles(), ALL_RIGHTS, BENCH,
                                       sees_subscription=True, experiments=False)
    assert [m["code"] for m in missing] == ["identity_missing_right"] * 2
    assert all("virtualMachines" in m["detail"] for m in missing)
    # A VM's write right on a NIC (not a VM) grants nothing on a VM — and is not a right the
    # injectors hold there (SEC11, V-29).
    nic = BENCH + "/providers/Microsoft.Network/networkInterfaces/nic-1"
    missing = orodruin.assess_identity(
        [_assignment(BENCH, READ_ROLE), _assignment(nic, VM_ROLE), _assignment(EXPERIMENT, CHAOS_ROLE)],
        _roles(), ALL_RIGHTS, BENCH, sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_unlisted_right"] + ["identity_missing_right"] * 2


@pytest.mark.parametrize("scope", [
    f"/subscriptions/{SUB}",
    f"/subscriptions/{SUB}/resourceGroups/rg-glorfindel",
    BENCH + "-other",  # a prefix of the name is not the group
])
def test_an_assignment_outside_the_bench_is_missing(scope):
    missing = orodruin.assess_identity([*_enrolled(), _assignment(scope)], _roles(), ALL_RIGHTS, BENCH,
                                       sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_outside_bench"]


def test_only_a_role_assignment_read_may_sit_outside_the_bench():
    read_only = ["Microsoft.Authorization/roleAssignments/read"]
    assert orodruin.assess_identity(
        [*_enrolled(), _assignment(f"/subscriptions/{SUB}")], _roles(read_only), ALL_RIGHTS, BENCH,
        sees_subscription=True) == []
    write = read_only + ["Microsoft.Authorization/roleAssignments/write"]
    assert orodruin.assess_identity(
        [*_enrolled(), _assignment(f"/subscriptions/{SUB}")], _roles(write), ALL_RIGHTS, BENCH,
        sees_subscription=True)
    # an unreadable role definition proves nothing: outside
    assert orodruin.assess_identity(
        [*_enrolled(), _assignment(f"/subscriptions/{SUB}")], _roles([]), ALL_RIGHTS, BENCH,
        sees_subscription=True)


def test_a_right_the_injectors_need_is_missing():
    perms = [{"actions": list(orodruin.READ_ACTIONS),
              "notActions": ["Microsoft.Network/networkSecurityGroups/read"]}]
    missing = orodruin.assess_identity(_enrolled(), _roles(), perms, BENCH, sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_missing_right"]
    assert "networkSecurityGroups" in missing[0]["detail"]


def test_a_listing_the_identity_cannot_fully_read_proves_nothing():
    """Measured 19/10: with read rights on the workspace only, Azure listed that
    assignment and hid the bench's — an assignment elsewhere would hide the same way."""
    missing = orodruin.assess_identity(_enrolled(), _roles(), ALL_RIGHTS, BENCH,
                                       sees_subscription=False)
    assert [m["code"] for m in missing] == ["identity_unprovable"]


# ── SEC11 (V-29): what the identity holds in the bench is an allow-list ─────────

WORKSPACE = BENCH + "/providers/Microsoft.OperationalInsights/workspaces/law-celebrimbor"
LOGS_ROLE = "/defs/log-analytics-reader"
# Network Contributor as Azure defines it: none of the injectors' writes, the whole network.
NETWORK_CONTRIBUTOR = ["Microsoft.Authorization/*/read", "Microsoft.Insights/alertRules/*",
                       "Microsoft.Network/*", "Microsoft.ResourceHealth/availabilityStatuses/read",
                       "Microsoft.Resources/deployments/*",
                       "Microsoft.Resources/subscriptions/resourceGroups/read", "Microsoft.Support/*"]


# Log Analytics Reader's definition as Azure publishes it (the built-in role's JSON, its id
# 73c42c96-…): its data action and its notAction included — never rebuilt from the allow-list.
LOGS_READER_DEFINITION = {"properties": {"roleName": "Log Analytics Reader", "permissions": [{
    "actions": ["*/read", "Microsoft.OperationalInsights/workspaces/analytics/query/action",
                "Microsoft.OperationalInsights/workspaces/search/action", "Microsoft.Support/*"],
    "notActions": ["Microsoft.OperationalInsights/workspaces/sharedKeys/read"],
    "dataActions": ["Microsoft.OperationalInsights/workspaces/jobs/export/action"],
    "notDataActions": []}]}}
# What read_identity's role_actions makes of it: the actions, then each data action marked.
LOGS_AS_READ = ([*LOGS_READER_DEFINITION["properties"]["permissions"][0]["actions"]]
                + [f"data:{x}" for x in LOGS_READER_DEFINITION["properties"]["permissions"][0]["dataActions"]])


def _with_logs():
    """infra/orodruin/main.tf's assignments: the injector's three roles and Log Analytics
    Reader on the bench's workspace."""
    return [*_enrolled(), _assignment(WORKSPACE, LOGS_ROLE)]


def _logs_roles(other=None):
    roles = {**ROLES, LOGS_ROLE: LOGS_AS_READ}
    return lambda r: roles.get(r, other if other is not None else ["*"])


def test_the_assignments_terraform_gives_hold_with_the_logs_reader():
    assert orodruin.assess_identity(_with_logs(), _logs_roles(), ALL_RIGHTS, BENCH,
                                    sees_subscription=True) == []


def test_network_contributor_on_the_bench_arms_nothing():
    """SEC11 (V-29): the contract refused four writes and let the rest through — Network
    Contributor on the group (no start, no Run Command, no experiment) armed Orodruin. What it
    holds is now a list of what the injectors need; anything else is passive."""
    missing = orodruin.assess_identity(
        [*_with_logs(), _assignment(BENCH, "/defs/network-contributor")],
        _logs_roles(NETWORK_CONTRIBUTOR), ALL_RIGHTS, BENCH, sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_unlisted_right"]
    assert "Microsoft.Network/*".lower() in missing[0]["detail"]
    verdict = orodruin.check(_readers(identity=lambda: missing))
    assert verdict.verdict == orodruin.PASSIVE
    # Effective on the group, from an assignment the listing did not show: the same.
    effective = [*ALL_RIGHTS, {"actions": NETWORK_CONTRIBUTOR, "notActions": []}]
    missing = orodruin.assess_identity(_with_logs(), _logs_roles(), effective, BENCH, sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_unlisted_right"]
    assert "Microsoft.Network/*" in missing[0]["detail"]


@pytest.mark.parametrize("scope, actions", [
    (VM, ["Microsoft.Compute/virtualMachines/*"]),                      # a wildcard is not expanded
    (VM, [*orodruin.VM_ACTIONS, "Microsoft.Compute/virtualMachines/delete"]),
    (VM, [*orodruin.VM_ACTIONS, "data:Microsoft.Compute/virtualMachines/login/action"]),
    (VM, list(orodruin.CHAOS_ACTIONS)),                                  # an experiment's, on a VM
    (EXPERIMENT, [*orodruin.CHAOS_ACTIONS, "Microsoft.Chaos/experiments/write"]),
    (WORKSPACE, ["Microsoft.OperationalInsights/workspaces/write"]),
    (WORKSPACE, ["Microsoft.OperationalInsights/workspaces/sharedKeys/action"]),
    (BENCH, LOGS_AS_READ),                                              # the logs reader on the group
    (VM, LOGS_AS_READ),                                                 # the logs reader on a VM
    (VM + "/extensions/RunCommandLinux", list(orodruin.VM_ACTIONS)),    # below a VM: not a VM
    (BENCH, []),                                                        # a role that cannot be read
])
def test_a_right_the_injectors_do_not_need_there_is_passive(scope, actions):
    missing = orodruin.assess_identity([*_with_logs(), _assignment(scope, "/defs/extra")],
                                       _logs_roles(actions), ALL_RIGHTS, BENCH, sees_subscription=True)
    assert "identity_unlisted_right" in [m["code"] for m in missing], missing


def test_a_data_action_effective_on_the_group_is_passive():
    effective = [*ALL_RIGHTS, {"actions": [], "dataActions": ["Microsoft.Storage/storageAccounts/blobServices/containers/blobs/read"]}]
    missing = orodruin.assess_identity(_with_logs(), _logs_roles(), effective, BENCH, sees_subscription=True)
    assert [m["code"] for m in missing] == ["identity_unlisted_right"]


def test_the_contracts_own_read_of_assignments_is_held_on_the_group():
    """contract_reader, on the subscription, is effective on the group too: held."""
    effective = [*ALL_RIGHTS, {"actions": ["Microsoft.Authorization/roleAssignments/read",
                                           "Microsoft.Authorization/roleDefinitions/read"]}]
    assert orodruin.assess_identity(_with_logs(), _logs_roles(), effective, BENCH, sees_subscription=True) == []


def test_what_each_scope_may_hold():
    reads = {a.lower() for a in orodruin.READ_ACTIONS}
    assert orodruin.allowed_at(BENCH, BENCH) == reads
    assert orodruin.allowed_at(BENCH + "/", BENCH.upper()) == reads
    assert orodruin.allowed_at(VM, BENCH) == reads | {a.lower() for a in orodruin.VM_ACTIONS}
    assert orodruin.allowed_at(EXPERIMENT, BENCH) == reads | {a.lower() for a in orodruin.CHAOS_ACTIONS}
    assert orodruin.allowed_at(WORKSPACE, BENCH) == reads | {a.lower() for a in LOGS_AS_READ}
    assert orodruin.allowed_at(BENCH + "/providers/Microsoft.Compute/virtualMachines/", BENCH) == reads


def test_log_analytics_reader_as_azure_defines_it_holds_through_the_real_reader(monkeypatch):
    """The 5.5 review of SEC11: the allow-list missed the role's data action (jobs/export), which
    role_actions marks « data: » — Orodruin, given what main.tf gives, went passive. Read here
    through read_identity itself, from the role's published JSON: armed; one more data action
    on the workspace, passive."""
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", SUB)
    credential = MagicMock()
    credential.get_token.return_value.token = _token("oid-orodruin")
    definitions = {READ_ROLE: {"properties": {"permissions": [{"actions": list(orodruin.READ_ACTIONS)}]}},
                   VM_ROLE: {"properties": {"permissions": [{"actions": list(orodruin.VM_ACTIONS)}]}},
                   CHAOS_ROLE: {"properties": {"permissions": [{"actions": list(orodruin.CHAOS_ACTIONS)}]}},
                   LOGS_ROLE: LOGS_READER_DEFINITION}

    def get(url, headers, params, timeout):
        r = MagicMock(ok=True)
        path = url[len(orodruin.ARM):]
        if url.endswith("/roleAssignments"):
            r.json.return_value = {"value": _with_logs()}
        elif url.endswith(f"/subscriptions/{SUB}/providers/Microsoft.Authorization/permissions"):
            r.json.return_value = {"value": [{"actions": sorted(orodruin.AUTHZ_READ_ONLY)}]}
        elif url.endswith("/permissions"):
            r.json.return_value = {"value": ALL_RIGHTS}
        elif url.endswith("/providers/Microsoft.Chaos/experiments"):
            r.json.return_value = {"value": [{"id": EXPERIMENT}]}
        else:
            r.json.return_value = definitions[path]
        return r

    assert orodruin.read_identity(credential=credential, get=get) == []
    perms = LOGS_READER_DEFINITION["properties"]["permissions"][0]
    definitions[LOGS_ROLE] = {"properties": {"permissions": [{
        **perms, "dataActions": [*perms["dataActions"], "Microsoft.OperationalInsights/workspaces/tables/data/read"]}]}}
    missing = orodruin.read_identity(credential=credential, get=get)
    assert [m["code"] for m in missing] == ["identity_unlisted_right"]
    assert "data:microsoft.operationalinsights/workspaces/tables/data/read" in missing[0]["detail"]


def test_the_logs_reader_is_the_role_terraform_gives_on_the_workspace():
    """The allow-list names Log Analytics Reader's actions because infra/orodruin/main.tf gives
    that built-in role, on the bench's workspace and nowhere else."""
    tf = (Path(__file__).resolve().parents[2] / "infra" / "orodruin" / "main.tf").read_text(encoding="utf-8")
    block = tf.split('resource "azurerm_role_assignment" "bench_logs_reader"', 1)[1].split("}", 1)[0]
    assert 'role_definition_name = "Log Analytics Reader"' in block
    assert "data.azurerm_log_analytics_workspace.bench.id" in block
    assert tf.count('"Log Analytics Reader"') == 1


def _token(oid):
    payload = base64.urlsafe_b64encode(json.dumps({"oid": oid}).encode()).decode().rstrip("=")
    return f"h.{payload}.s"


def test_read_identity_asks_for_its_own_assignments_at_every_scope(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", SUB)
    credential = MagicMock()
    credential.get_token.return_value.token = _token("oid-orodruin")
    calls = []

    def get(url, headers, params, timeout):
        calls.append((url, params))
        r = MagicMock(ok=True)
        if url.endswith("/roleAssignments"):
            r.json.return_value = {"value": _enrolled(), "nextLink": url + "?page=2"}
        elif "page=2" in url:
            r.json.return_value = {"value": [_assignment(f"/subscriptions/{SUB}")]}
        elif url.endswith(f"/subscriptions/{SUB}/providers/Microsoft.Authorization/permissions"):
            r.json.return_value = {"value": [{"actions": ["Microsoft.Authorization/roleAssignments/read"]}]}
        elif url.endswith("/permissions"):
            r.json.return_value = {"value": ALL_RIGHTS}
        elif url.endswith(tuple(ROLES)):
            r.json.return_value = {"properties": {"permissions": [{"actions": ROLES[url[len(orodruin.ARM):]]}]}}
        else:  # the role definition of the subscription-wide assignment
            r.json.return_value = {"properties": {"permissions": [{"actions": ["*"]}]}}
        return r

    missing = orodruin.read_identity(credential=credential, get=get)
    assert calls[0][1]["$filter"] == "assignedTo('oid-orodruin')"
    assert calls[0][0] == f"{orodruin.ARM}/subscriptions/{SUB}/providers/Microsoft.Authorization/roleAssignments"
    assert [m["code"] for m in missing] == ["identity_outside_bench"]  # page 2 counted


def _identity_on_one_page(monkeypatch, end):
    """Orodruin's contract read end to end, its role assignments on one page that would hold it alone
    (every one inside the bench), that page's nextLink `end` (PGN1, #1501)."""
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", SUB)
    credential = MagicMock()
    credential.get_token.return_value.token = _token("oid-orodruin")

    def get(url, headers, params, timeout):
        r = MagicMock(ok=True)
        if url.endswith("/roleAssignments"):
            r.json.return_value = {"value": _enrolled(), "nextLink": end}
        elif url.endswith(f"/subscriptions/{SUB}/providers/Microsoft.Authorization/permissions"):
            r.json.return_value = {"value": [{"actions": ["Microsoft.Authorization/roleAssignments/read"]}]}
        elif url.endswith("/permissions"):
            r.json.return_value = {"value": ALL_RIGHTS}
        elif url.endswith("/Microsoft.Chaos/experiments"):
            r.json.return_value = {"value": [{"id": EXPERIMENT}]}
        else:
            r.json.return_value = {"properties": {"permissions": [{"actions": ROLES[url[len(orodruin.ARM):]]}]}}
        return r
    return orodruin.check(_readers(identity=lambda: orodruin.read_identity(credential=credential, get=get)))


@pytest.mark.parametrize("end", [None, ""])
def test_a_contract_s_list_that_ends_as_arm_writes_it_holds_on_its_page(monkeypatch, end):
    assert _identity_on_one_page(monkeypatch, end).armed


@pytest.mark.parametrize("end", [[], {}, False, 0, True, 1])
def test_a_contract_s_list_whose_end_is_no_address_is_unreadable_never_held(monkeypatch, end):
    """PGN1 (M9169): a nextLink that is neither absent, null, "" nor an address — the list not read
    whole: a role on the page after it would be missed. Passive, never armed on the first page."""
    verdict = _identity_on_one_page(monkeypatch, end)
    assert not verdict.armed and [m["code"] for m in verdict.missing] == ["identity_unreadable"]
    assert "NotALink" in verdict.missing[0]["detail"]


# ── PGN2 (#1572): a listing read whole ends — its pages followed, bounded, none twice ───────────

ASSIGNMENTS_URL = f"{orodruin.ARM}/subscriptions/{SUB}/providers/Microsoft.Authorization/roleAssignments"
EXPERIMENTS_URL = f"{orodruin.ARM}{BENCH}/providers/Microsoft.Chaos/experiments"


def _contract_over(monkeypatch, pages: dict, assignments=None):
    """Orodruin's contract read end to end over a fake ARM: `pages` (URL → body) answers first, then the
    identity's assignments — reads on the group, a VM's writes, no chaos role unless given — its rights,
    its roles. Every GET is counted, and past 100 the transport stops the read: on a reader without a
    ceiling, a listing without end reads on and on."""
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", SUB)
    credential = MagicMock()
    credential.get_token.return_value.token = _token("oid-orodruin")
    calls: list[str] = []

    def get(url, headers, params, timeout):
        calls.append(url)
        if len(calls) > 100:
            raise AssertionError("a listing read on and on: no ceiling")
        r = MagicMock(ok=True, status_code=200)
        if url in pages:
            r.json.return_value = pages[url]
        elif url.endswith("/roleAssignments"):
            r.json.return_value = {"value": assignments or [_assignment(BENCH, READ_ROLE), _assignment(VM, VM_ROLE)]}
        elif url.endswith(f"/subscriptions/{SUB}/providers/Microsoft.Authorization/permissions"):
            r.json.return_value = {"value": [{"actions": ["Microsoft.Authorization/roleAssignments/read"]}]}
        elif url.endswith("/permissions"):
            r.json.return_value = {"value": ALL_RIGHTS}
        else:
            r.json.return_value = {"properties": {"permissions": [{"actions": ROLES[url[len(orodruin.ARM):]]}]}}
        return r
    return (lambda: orodruin.read_identity(credential=credential, get=get)), calls


def _chaos_asked(missing) -> bool:
    return any(m["code"] == "identity_missing_right" and a in m["detail"]
               for m in missing for a in orodruin.CHAOS_ACTIONS)


def test_experiments_on_a_page_after_an_empty_first_one_ask_the_chaos_rights(monkeypatch):
    """PGN2 (M9563): the first page of experiments empty, a next one announced — reading it alone, no
    experiment: the chaos rights spared, the contract armed without them. The pages are followed: the
    experiment on the second asks them (here missing: passive)."""
    nxt = f"{EXPERIMENTS_URL}?api-version=2024-01-01&$skiptoken=2"
    read, _ = _contract_over(monkeypatch, {EXPERIMENTS_URL: {"value": [], "nextLink": nxt},
                                           nxt: {"value": [{"id": EXPERIMENT}]}})
    assert _chaos_asked(read())
    # The second page empty too, the listing ended as ARM ends it: no experiment, nothing asked.
    read, _ = _contract_over(monkeypatch, {EXPERIMENTS_URL: {"value": [], "nextLink": nxt},
                                           nxt: {"value": [], "nextLink": None}})
    assert read() == []


@pytest.mark.parametrize("end", [[], {}, False, 0, True, 1])
def test_experiments_whose_end_is_no_address_are_unreadable_never_none(monkeypatch, end):
    """PGN2 (M9564): an empty first page whose nextLink is no address is a listing not read whole —
    never « no experiment »: the contract unreadable, passive, no chaos right spared."""
    read, _ = _contract_over(monkeypatch, {EXPERIMENTS_URL: {"value": [], "nextLink": end}})
    with pytest.raises(NotALink, match="not read whole"):
        read()
    verdict = orodruin.check(_readers(identity=read))
    assert not verdict.armed and [m["code"] for m in verdict.missing] == ["identity_unreadable"]


def test_an_unregistered_provider_or_no_collection_answered_first_is_still_no_experiment(monkeypatch):
    """The two answers of « none » kept as read before PGN2 — on the first page only."""
    for answer in (MagicMock(ok=False, status_code=404),
                   MagicMock(ok=False, status_code=409, **{"json.return_value": {
                       "error": {"code": "MissingSubscriptionRegistration"}}})):
        assert orodruin._has_experiments(lambda *a, **k: answer, {}, BENCH) is False


@pytest.mark.parametrize("listing", ["assignments", "experiments"])
def test_a_contract_s_listing_that_comes_back_on_itself_is_unreadable_and_ends(monkeypatch, listing):
    """PGN2 (M9559): a page that names itself as the next one — read once, then refused: the contract
    unreadable, never read on and on."""
    url = ASSIGNMENTS_URL if listing == "assignments" else EXPERIMENTS_URL
    loop = f"{url}?page=2"
    read, calls = _contract_over(monkeypatch, {url: {"value": [], "nextLink": loop},
                                               loop: {"value": [], "nextLink": loop}})
    with pytest.raises(NotALink, match="already read"):
        read()
    assert calls.count(loop) == 1


def test_a_contract_s_listing_without_end_is_read_in_max_pages_then_unreadable(monkeypatch):
    """PGN2 (M9559): each page names a new one — at most MAX_PAGES are read, then the listing is not
    read whole: unreadable, the timeout of each GET bounding none of it."""
    pages = {ASSIGNMENTS_URL: {"value": [], "nextLink": f"{ASSIGNMENTS_URL}?page=1"}}
    pages |= {f"{ASSIGNMENTS_URL}?page={i}": {"value": [], "nextLink": f"{ASSIGNMENTS_URL}?page={i + 1}"}
              for i in range(1, 60)}
    read, calls = _contract_over(monkeypatch, pages)
    with pytest.raises(NotALink, match=f"more than {MAX_PAGES} pages"):
        read()
    assert sum(u.startswith(ASSIGNMENTS_URL) for u in calls) == MAX_PAGES


@pytest.mark.parametrize("listing", ["assignments", "experiments"])
def test_a_contract_s_page_that_is_not_an_object_is_a_listing_not_read_whole(monkeypatch, listing):
    """PGN2 (M9565): a page `[]` is said as what it is — a listing not read whole (NotALink) — never an
    AttributeError on its items."""
    read, _ = _contract_over(monkeypatch, {ASSIGNMENTS_URL if listing == "assignments" else EXPERIMENTS_URL: []})
    with pytest.raises(NotALink, match="not an object"):
        read()


# ── graph: Application.Read.All and nothing else in Microsoft Graph (IDI1) ──────

def _graph_token(**claims):
    body = {"aud": "https://graph.microsoft.com", "oid": "00000000-0000-0000-0000-0000000000a0",
            "idtyp": "app", **claims}
    payload = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    return f"h.{payload}.s"


class _GraphCredential:
    def __init__(self, token):
        self.token, self.scopes = token, []

    def get_token(self, scope):
        self.scopes.append(scope)
        return MagicMock(token=self.token)


DECLARED = {"EREGION_TENANT_ID": "00000000-0000-0000-0000-0000000000f0"}
UNDECLARED: dict = {}


@pytest.mark.parametrize("env", [DECLARED, UNDECLARED])
def test_no_graph_right_holds_declared_or_not(env):
    """IDI1: graph_read_enabled off, the token carries no role — armed, either way."""
    cred = _GraphCredential(_graph_token())
    assert orodruin.read_graph(credential=cred, env=env) == []
    assert cred.scopes == ["https://graph.microsoft.com/.default"]


@pytest.mark.parametrize("claims", [
    {"roles": ["Application.Read.All"]},
    {"roles": ["Application.Read.All", "RoleManagement.Read.Directory"]},
    {"roles": ["RoleManagement.Read.Directory", "Application.Read.All"],
     "wids": ["0997a1d0-0d1d-4acb-b408-d5ca73121e90"]},
])
def test_declared_the_guard_s_graph_reads_alone_hold(claims):
    """Declared (orodruin.env names the tenant), the identity guard's reads alone — and the token
    is the host's own, asked for Graph (no Graph call)."""
    assert orodruin.read_graph(credential=_GraphCredential(_graph_token(**claims)), env=DECLARED) == []


@pytest.mark.parametrize("claims, code", [
    ({"roles": ["Application.ReadWrite.All"]}, "graph_unlisted_right"),
    ({"roles": ["Application.Read.All", "Application.ReadWrite.OwnedBy"]}, "graph_unlisted_right"),
    ({"roles": ["Directory.Read.All"]}, "graph_unlisted_right"),
    ({"roles": ["Application.Read.All", "RoleManagement.ReadWrite.Directory"]}, "graph_unlisted_right"),
    ({"roles": ["RoleManagement.Read.All"]}, "graph_unlisted_right"),
    ({"roles": ["User.ReadWrite.All"]}, "graph_unlisted_right"),
    ({"roles": ["application.read.all"]}, "graph_unlisted_right"),     # not as Graph writes it
    ({"wids": ["62e90394-69f5-4237-9190-012177145e10"]}, "graph_directory_role"),
    ({"scp": "Application.Read.All"}, "graph_unlisted_right"),         # a user's token
    ({"roles": "Application.Read.All"}, "graph_unlisted_right"),       # not a list
])
def test_declared_any_other_graph_right_makes_it_passive(claims, code):
    """IDI1, declared: one more Graph right — a write, a wider read, a directory role, a user's
    token — and the contract falls, as an ARM assignment outside the bench makes it fall (M3860,
    M3861, M3906)."""
    missing = orodruin.read_graph(credential=_GraphCredential(_graph_token(**claims)), env=DECLARED)
    assert [m["code"] for m in missing] == [code]
    verdict = orodruin.check(_readers(graph=lambda: missing))
    assert verdict.verdict == orodruin.PASSIVE


def test_declared_a_graph_token_that_cannot_be_had_is_passive():
    class NoToken:
        def get_token(self, scope):
            raise RuntimeError("IMDS unreachable")
    verdict = orodruin.check(_readers(graph=lambda: orodruin.read_graph(credential=NoToken(), env=DECLARED)))
    assert [m["code"] for m in verdict.missing] == ["graph_unreadable"]


@pytest.mark.parametrize("roles", [["Application.Read.All"], ["Application.ReadWrite.All"], ["Mail.Send"]])
def test_undeclared_any_graph_role_is_a_right_nobody_declared(roles):
    """Undeclared (every Orodruin before IDI1's gestures): an app role in the token, even the
    guard's own read, is passive — graph_undeclared_right (M3940)."""
    missing = orodruin.read_graph(credential=_GraphCredential(_graph_token(roles=roles)), env=UNDECLARED)
    assert "graph_undeclared_right" in [m["code"] for m in missing]
    assert not orodruin.check(_readers(graph=lambda: missing)).armed


@pytest.mark.parametrize("env", [DECLARED, UNDECLARED])
@pytest.mark.parametrize("wid", [
    "00000000-0000-0000-0000-0000000000e7",            # a value nobody knows
    "62e90394-69f5-4237-9190-012177145e10",            # a built-in role's template id
    "62E90394-69F5-4237-9190-012177145E10",            # the same, as another writer would case it
])
def test_a_graph_directory_role_is_passive_declared_or_not(env, wid, capsys, monkeypatch):
    """IDI1s (#559): the wids hypothesis measured on 05/11, a value outside APP_DEFAULT_WIDS is a
    directory role — passive with or without EREGION_TENANT_ID, never only said; its value in the
    detail, its code published (M4225, M4228, M4229)."""
    result = orodruin.read_graph(credential=_GraphCredential(_graph_token(wids=[wid])), env=env)
    verdict = orodruin.check(_readers(graph=lambda: result))
    assert verdict.verdict == orodruin.PASSIVE and verdict.notes == []
    assert [m["code"] for m in verdict.missing] == ["graph_directory_role"]
    assert wid.lower() in verdict.missing[0]["detail"]
    assert orodruin.contract_doc(verdict)["codes"] == ["graph_directory_role"]
    monkeypatch.setattr(orodruin, "check", lambda: verdict)
    monkeypatch.setattr(orodruin, "publish_contract", lambda v: True)
    assert orodruin.main() != 0
    out = capsys.readouterr().out
    assert "orodruin: passive" in out and "⚠ graph_directory_role" not in out


@pytest.mark.parametrize("env", [DECLARED, UNDECLARED])
@pytest.mark.parametrize("wids", [[], ["0997a1d0-0d1d-4acb-b408-d5ca73121e90"],
                                  ["0997A1D0-0D1D-4ACB-B408-D5CA73121E90"]])
def test_the_measured_graph_wids_holds_declared_or_not(env, wids):
    """What the 05/11 measure saw (no note, armed): no wids, or the value of a principal without a
    role — whatever its case. The list is that value alone, never emptied (M4229, M4240)."""
    assert orodruin.APP_DEFAULT_WIDS == frozenset({"0997a1d0-0d1d-4acb-b408-d5ca73121e90"})
    claims = {"wids": wids} if wids else {}
    assert orodruin.read_graph(credential=_GraphCredential(_graph_token(**claims)), env=env) == []


def test_undeclared_a_graph_token_that_cannot_be_had_is_said_not_passive(capsys, monkeypatch):
    """Undeclared, a Graph token that cannot be had is only said (IDI1s, #559): an Orodruin without
    a Graph right must not fall over a Graph it never reads, and having no token is no privilege.
    Said, never published (M4226)."""
    class NoToken:
        def get_token(self, scope):
            raise RuntimeError("IMDS unreachable")
    verdict = orodruin.check(_readers(graph=lambda: orodruin.read_graph(credential=NoToken(), env=UNDECLARED)))
    assert verdict.armed and verdict.missing == []
    assert [n["code"] for n in verdict.notes] == ["graph_unreadable"]
    assert "IMDS unreachable" in verdict.notes[0]["detail"] and "no privilege" in verdict.notes[0]["detail"]
    assert orodruin.contract_doc(verdict)["codes"] == []
    monkeypatch.setattr(orodruin, "check", lambda: verdict)
    monkeypatch.setattr(orodruin, "publish_contract", lambda v: True)
    assert orodruin.main() == 0
    out = capsys.readouterr().out
    assert "orodruin: armed" in out and "⚠ graph_unreadable" in out


def test_the_graph_read_is_declared_by_the_tenant_in_orodruin_env():
    assert orodruin.graph_declared(DECLARED) and not orodruin.graph_declared({"EREGION_TENANT_ID": "  "})
    assert not orodruin.graph_declared({})
    assert orodruin.GRAPH_DECLARED_ENV == "EREGION_TENANT_ID"


# ── network and cap ────────────────────────────────────────────────────────────

def test_a_probe_that_connects_means_the_egress_is_open():
    def connect(addr, timeout):
        if addr[0] == "1.1.1.1":
            return MagicMock()
        raise TimeoutError
    missing = orodruin.read_network(connect=connect)
    assert [m["detail"] for m in missing] == ["1.1.1.1:443 reachable"]


def test_probes_that_fail_hold():
    def connect(addr, timeout):
        raise ConnectionRefusedError
    assert orodruin.read_network(connect=connect) == []


def test_the_cap_is_read_and_compared_to_its_ceiling():
    assert orodruin.read_cap({})[0][0]["code"] == "cap_missing"
    missing, _ = orodruin.read_cap({"EREGION_MAX_INJECTIONS": "500", "EREGION_MAX_RUN_S": "60"})
    assert [m["code"] for m in missing] == ["cap_exceeded"]
    assert orodruin.read_cap({"EREGION_MAX_INJECTIONS": "5", "EREGION_MAX_RUN_S": "60"}) == (
        [], {"max_injections": 5, "max_run_s": 60})


# ── M64: contract not verified → the run stays passive ─────────────────────────

def test_a_passive_contract_touches_no_target(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(orodruin, "READERS",
                        _readers(network=lambda: [orodruin._miss("network_open", "x")]))
    executor = _make_executor()
    engine = Engine()
    with patch.object(engine, "_get_executor_collector",
                      return_value=(executor, _make_collector())) as build, \
         patch.object(engine, "_wait_and_emit_feedback"):
        outcome = engine.run(EXFIL_YAML, skip_confirm=True)
    assert outcome.error.startswith("passive:") and "network_open" in outcome.error
    build.assert_not_called()          # not even read: no executor built
    executor.run_script.assert_not_called()
    assert not (tmp_path / "runs").exists()  # no signal, no exercise window


def test_an_armed_contract_hands_its_session_to_the_executor(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine = Engine()
    with patch.object(engine, "_get_executor_collector",
                      return_value=(_make_executor(), _make_collector())) as build, \
         patch.object(engine, "_wait_and_emit_feedback"):
        engine.run(EXFIL_YAML, skip_confirm=True)
    session = build.call_args.args[1]
    assert isinstance(session, orodruin.Session) and session.injector == "annatar"


def test_clean_stays_passive_without_the_contract(monkeypatch):
    from annatar.runner import initializer
    monkeypatch.setattr(orodruin, "READERS",
                        _readers(identity=lambda: [orodruin._miss("identity_outside_bench", "x")]))
    built = MagicMock()
    monkeypatch.setattr("annatar.executors.azure_vm.AzureVMExecutor", built)
    with pytest.raises(RuntimeError, match="Orodruin passive"):
        initializer.InitRunner().clean(EXFIL_YAML)
    built.assert_not_called()


# ── M65: the journal precedes the call ─────────────────────────────────────────

TARGET = {"resource_group": "rg-celebrimbor", "vm_name": "vm-celebrimbor-gondolin",
          "subscription_id": SUB}


def _executor(session, tmp_path):
    from annatar.executors.azure_vm import AzureVMExecutor
    ex = AzureVMExecutor(TARGET, session)
    ex._compute = MagicMock()
    running = MagicMock(code="PowerState/running")
    ex._compute.virtual_machines.get.return_value.instance_view.statuses = [running]
    script = tmp_path / "s.sh"
    script.write_text("echo hi\n")
    return ex, str(script)


def _lines(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def test_the_journal_is_on_disk_before_run_command(tmp_path):
    audit = tmp_path / "audit.jsonl"
    session = orodruin.Session("r1", "annatar", 5, path=audit)
    ex, script = _executor(session, tmp_path)
    seen_at_call = []

    def run_command(*a, **k):
        seen_at_call.append(_lines(audit))
        return MagicMock()

    ex._compute.virtual_machines.begin_run_command.side_effect = run_command
    ex.run_script(script)
    assert seen_at_call and len(seen_at_call[0]) == 1
    rec = seen_at_call[0][0]
    assert rec["action"] == "run_script" and rec["outcome"] == "about_to_call"
    assert rec["target"].endswith("/virtualMachines/vm-celebrimbor-gondolin")
    assert rec["run_id"] == "r1" and rec["injector"] == "annatar"


def test_the_journal_precedes_even_the_start_of_a_stopped_vm(tmp_path):
    audit = tmp_path / "audit.jsonl"
    ex, script = _executor(orodruin.Session("r1", "annatar", 5, path=audit), tmp_path)
    ex._compute.virtual_machines.get.return_value.instance_view.statuses = []
    seen = []
    ex._compute.virtual_machines.begin_start.side_effect = lambda *a: seen.append(_lines(audit)) or MagicMock()
    ex.run_script(script)
    assert seen and len(seen[0]) == 1


def test_an_executor_without_a_session_writes_nothing(tmp_path):
    ex, script = _executor(None, tmp_path)
    with pytest.raises(orodruin.Passive):
        ex.run_script(script)
    ex._compute.virtual_machines.begin_run_command.assert_not_called()
    ex._compute.virtual_machines.begin_start.assert_not_called()


def test_the_cap_refuses_the_call_past_it(tmp_path):
    audit = tmp_path / "audit.jsonl"
    ex, script = _executor(orodruin.Session("r1", "annatar", 1, path=audit), tmp_path)
    ex.run_script(script)
    with pytest.raises(orodruin.CapReached):
        ex.run_script(script)
    assert ex._compute.virtual_machines.begin_run_command.call_count == 1
    assert [r["outcome"] for r in _lines(audit)] == ["about_to_call", "refused_cap"]


# ── run_command (R1 atomic adapter): the same gate as run_script (X1, X6) ──────────

def test_run_command_journals_before_calling(tmp_path):
    """R1's run_command goes through _before_call too — journalled before Azure (X1)."""
    audit = tmp_path / "audit.jsonl"
    ex, _ = _executor(orodruin.Session("r1", "annatar", 5, path=audit), tmp_path)
    seen = []
    ex._compute.virtual_machines.begin_run_command.side_effect = (
        lambda *a: seen.append(_lines(audit)) or MagicMock())
    ex.run_command("id", label="atomic g1")
    assert seen and len(seen[0]) == 1
    rec = seen[0][0]
    assert rec["action"] == "run_command" and rec["outcome"] == "about_to_call"
    assert rec["detail"] == "atomic g1"
    assert rec["target"].endswith("/virtualMachines/vm-celebrimbor-gondolin")


def test_run_command_journals_before_starting_a_stopped_vm(tmp_path):
    """The journal precedes even the start of a stopped VM on the run_command path (X6)."""
    audit = tmp_path / "audit.jsonl"
    ex, _ = _executor(orodruin.Session("r1", "annatar", 5, path=audit), tmp_path)
    ex._compute.virtual_machines.get.return_value.instance_view.statuses = []
    seen = []
    ex._compute.virtual_machines.begin_start.side_effect = (
        lambda *a: seen.append(_lines(audit)) or MagicMock())
    ex.run_command("id")
    assert seen and len(seen[0]) == 1


def test_run_command_is_passive_without_a_session(tmp_path):
    ex, _ = _executor(None, tmp_path)
    with pytest.raises(orodruin.Passive):
        ex.run_command("id")
    ex._compute.virtual_machines.begin_run_command.assert_not_called()
    ex._compute.virtual_machines.begin_start.assert_not_called()


# ── M194: what the contract shows never names the subscription ─────────────────────

def test_a_missing_guarantee_never_names_the_subscription():
    """Seen on the bench (26/10): an unreadable listing printed its URL, subscription and all."""
    def unreadable():
        raise RuntimeError(f"HTTP 403 on https://management.azure.com/subscriptions/{SUB}"
                           "/providers/Microsoft.Authorization/roleAssignments")
    verdict = orodruin.check(_readers(identity=unreadable))
    outside = orodruin.assess_identity(
        [_assignment(f"/subscriptions/{SUB}/resourceGroups/rg-other")], lambda _: [], [], BENCH,
        sees_subscription=True)
    shown = verdict.reasons() + " ".join(m["detail"] for m in outside)
    assert "identity_unreadable" in shown and "/subscriptions/…/providers" in shown
    assert SUB not in shown


# ── M66: the kill revokes first, then cancels, stops, closes ─────────────────────

def _step(order, name, error=None):
    def step():
        order.append(name)
        if error:
            raise error
    return step


def test_kill_revokes_then_cancels_stops_and_closes():
    order = []
    failures = orodruin.kill(*(_step(order, n) for n in ("revoke", "cancel", "stop", "close")))
    assert order == ["revoke", "cancel", "stop", "close"] and failures == []


def test_a_failed_revocation_still_runs_the_rest_and_is_reported():
    order = []
    failures = orodruin.kill(_step(order, "revoke", RuntimeError("403")),
                             *(_step(order, n) for n in ("cancel", "stop", "close")))
    assert order == ["revoke", "cancel", "stop", "close"]
    assert len(failures) == 1 and failures[0].startswith("revoke:")


# ── R2c: the operator cuts the Stratus identity's role too, right after the revocation ──

def test_revoke_stratus_runs_right_after_the_revocation_when_given():
    """stratus-cible.md §1: the Stratus identity is cut right after Orodruin's own, so a
    running warmup loses its rights before the rest of the kill drags."""
    order = []
    orodruin.kill(*(_step(order, n) for n in ("revoke", "cancel", "stop", "close")),
                  revoke_stratus=_step(order, "revoke_stratus"))
    assert order == ["revoke", "revoke_stratus", "cancel", "stop", "close"]


def test_revoke_stratus_absent_is_simply_skipped():
    order = []
    failures = orodruin.kill(*(_step(order, n) for n in ("revoke", "cancel", "stop", "close")),
                             revoke_stratus=None)
    assert order == ["revoke", "cancel", "stop", "close"] and failures == []


def test_a_failed_stratus_revocation_still_runs_the_rest_and_is_reported():
    order = []
    failures = orodruin.kill(
        *(_step(order, n) for n in ("revoke", "cancel", "stop", "close")),
        revoke_stratus=_step(order, "revoke_stratus", RuntimeError("403")))
    assert order == ["revoke", "revoke_stratus", "cancel", "stop", "close"]
    assert len(failures) == 1 and failures[0].startswith("revoke_stratus:")


# ── The Terraform module (the kill script: test_orodruin_kill.py) ─────────────

import re  # noqa: E402

ORODRUIN = Path(__file__).resolve().parents[2] / "infra" / "orodruin"


def _tf() -> str:
    return (ORODRUIN / "main.tf").read_text(encoding="utf-8")


def _block(kind: str, name: str) -> str:
    return _tf().split(f'resource "{kind}" "{name}"')[1].split("\n}\n")[0]


def test_the_stratus_sandbox_is_posed_at_startup():
    """R2c pièce 3 (decision A): Orodruin's cloud-init creates a dedicated docker network for
    Stratus and a systemd service (after docker) that drops its traffic to the IMDS — so a Stratus
    container on it cannot reach Orodruin's managed-identity token (M4). The service also WRITES the
    proof (`iptables -S DOCKER-USER` to the file the contract reads, since the contract cannot read
    live iptables), and a timer re-poses the rule and rewrites the proof so read_sandbox sees it
    fresh. The rule uses the same network and IMDS address the contract reads."""
    tf = _tf()
    assert "docker network create --subnet 172.30.250.0/24 eregion-stratus-sandbox" in tf
    assert "eregion-stratus-sandbox.service" in tf
    assert "After=docker.service" in tf
    assert "DOCKER-USER -s 172.30.250.0/24 -d 169.254.169.254/32 -j DROP" in tf
    assert orodruin.SANDBOX_NET in tf and orodruin.IMDS_ADDR in tf
    # decision A: the proof the contract reads, written by the root service and refreshed by a timer.
    assert f"iptables -S DOCKER-USER > {orodruin.SANDBOX_PROOF}" in tf
    assert "eregion-stratus-sandbox.timer" in tf
    assert "OnUnitActiveSec=" in tf
    assert "systemctl enable --now eregion-stratus-sandbox.timer" in tf


def test_the_injector_roles_grant_exactly_what_the_contract_checks():
    """SEC5 (V-29): three roles — the reads, the VM's writes, the experiment's — each one the
    contract's list, nothing more."""
    for name, expected in (("injector_read", orodruin.READ_ACTIONS),
                           ("injector_vm", orodruin.VM_ACTIONS),
                           ("injector_chaos", orodruin.CHAOS_ACTIONS)):
        block = _block("azurerm_role_definition", name)
        actions = re.findall(r'"(Microsoft\.[^"]+)"', block.split("actions = [")[1].split("]")[0])
        assert tuple(actions) == expected, name
    assert 'resource "azurerm_role_definition" "injector"' not in _tf()


def test_the_writes_go_to_each_enrolled_vm_never_to_the_group():
    """SEC5 (V-29, #182): the group gets the reads; each VM tagged eregion-target, and each
    experiment, gets the writes at its own scope."""
    reader = _block("azurerm_role_assignment", "bench_reader")
    assert "data.azurerm_resource_group.bench.id" in reader
    assert "azurerm_role_definition.injector_read." in reader
    vm = _block("azurerm_role_assignment", "vm_injector")
    assert "for_each" in vm and "data.azurerm_resources.enrolled_vms.resources" in vm
    assert "scope              = each.value" in vm and "injector_vm" in vm
    enrolled = _tf().split('data "azurerm_resources" "enrolled_vms"')[1].split("\n}\n")[0]
    assert 'required_tags       = { "eregion-target" = local.bench_id }' in enrolled
    # The tag Celebrimbor sets: celebrimbor, or celebrimbor-<instance> for a named instance.
    assert ('bench_id = var.bench_id != "" ? var.bench_id : trimprefix(var.bench_resource_group, "rg-")'
            in _tf())
    chaos = _block("azurerm_role_assignment", "experiment_injector")
    assert "data.azurerm_resources.experiments.resources" in chaos and "injector_chaos" in chaos
    # No assignment of a write role at the group's scope.
    for name in ("vm_injector", "experiment_injector"):
        assert "data.azurerm_resource_group.bench.id" not in _block("azurerm_role_assignment", name)


def test_the_channel_account_is_closed_to_all_but_orodruin_and_h0():
    """M1261, SEC5 (V-31): the account's firewall denies by default; the two hosts' subnets come in by a
    service endpoint (an IP rule has no effect from the account's region), their IPs and the
    operator's too."""
    account = _block("azurerm_storage_account", "channel")
    assert 'default_action             = "Deny"' in account
    assert "azurerm_subnet.host.id, var.watch_subnet_id" in account
    assert "azurerm_public_ip.host.ip_address, var.watch_public_ip, local.operator_ip" in account
    assert 'service_endpoints = ["Microsoft.Storage"]' in _block("azurerm_subnet", "host")
    host = (ORODRUIN.parent / "glorfindel-host" / "main.tf").read_text(encoding="utf-8")
    assert 'service_endpoints = ["Microsoft.Storage"]' in host
    outputs = (ORODRUIN.parent / "glorfindel-host" / "outputs.tf").read_text(encoding="utf-8")
    assert 'output "subnet_id"' in outputs
    # A hosted watch declared without its subnet: refused at the plan, never cut off silently.
    assert 'condition     = var.watch_principal_id == "" || var.watch_subnet_id != ""' in account


def test_the_return_channel_is_written_by_the_listed_watches_only():
    """WC1 (#523): without H0, the watch of a workstation or a team writes the return channel. By
    default (watch_principal_ids null) the hosted watch alone, at the addresses it had — its plan
    unchanged; each watch listed reads `exercises` and writes `watch`, nothing more, never
    Orodruin's own identity. Its behaviour: infra/orodruin/tests/watch_writers.tftest.hcl
    (`terraform test`). Mutants M3660–M3663, M3669, M3695."""
    variables = (ORODRUIN / "variables.tf").read_text(encoding="utf-8")
    ids = variables.split('variable "watch_principal_ids"')[1].split("\n}\n")[0]
    assert "type        = list(string)" in ids and "default     = null" in ids
    assert ('can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", id))'
            in ids)
    assert "length(distinct([for id in var.watch_principal_ids : lower(id)]))" in ids
    tf = _tf()
    assert ("watch_writers       = var.watch_principal_ids == null ? compact([lower(var.watch_principal_id)])"
            in tf)
    assert ("hosted_watch_writes = var.watch_principal_id != \"\" && "
            "contains(local.watch_writers, lower(var.watch_principal_id))") in tf
    assert ("station_watches     = toset([for id in local.watch_writers : id if id != "
            "lower(var.watch_principal_id)])") in tf
    # H0: the same two assignments, at the same addresses (count), the same identity.
    for name in ("channel_watch_reader", "watch_channel_writer"):
        hosted = _block("azurerm_role_assignment", name)
        assert "count                = local.hosted_watch_writes ? 1 : 0" in hosted
        assert "principal_id         = var.watch_principal_id" in hosted
    # A workstation's or a team's: one assignment each, the same role at the same container.
    for name, role, container in (
            ("channel_station_watch_reader", "Storage Blob Data Reader", "exercises"),
            ("watch_channel_station_writer", "Storage Blob Data Contributor", "watch")):
        station = _block("azurerm_role_assignment", name)
        assert "for_each             = local.station_watches" in station
        assert f'role_definition_name = "{role}"' in station
        assert f"scope                = azurerm_storage_container.{container}.id" in station
        assert "principal_id         = each.value" in station
        assert 'principal_type       = "ServicePrincipal"' in station
        assert ("condition     = each.value != lower(azurerm_linux_virtual_machine.host.identity[0].principal_id)"
                in station)
        # Nor the operator who applies (their az login); Annatar's, Terraform does not know.
        assert "condition     = each.value != lower(data.azurerm_client_config.operator.object_id)" in station
    tftest = (ORODRUIN / "tests" / "watch_writers.tftest.hcl").read_text(encoding="utf-8")
    for run in ("by_default_the_hosted_watch_alone_as_before", "a_station_watch_alone_writes_watch_and_reads_exercises",
                "several_watches_one_assignment_each_h0_kept_where_it_was", "a_list_without_h0_leaves_h0_out",
                "orodruins_own_identity_never_writes_the_watch_channel", "an_identity_named_twice_is_refused",
                "the_operators_own_login_never_writes_the_watch_channel"):
        assert f'run "{run}"' in tftest, run


def test_the_channel_keeps_its_blobs_for_a_bounded_time():
    """SEC5 (V-21): without a retention, the listing — alphabetical, the run_ids timestamps —
    would pass MAX_BLOBS and leave out the newest windows. The block blobs go once older than
    the watch's purge plus a margin; Orodruin's journal is kept longer."""
    from eregion_core.exercise import GRACE_AFTER_S, MAX_DURATION_S, PURGE_AFTER_S
    policy = _block("azurerm_storage_management_policy", "channel")
    assert "azurerm_storage_account.channel.id" in policy
    blocks, journal = policy.split("rule {")[1], policy.split("rule {")[2]
    assert 'blob_types = ["blockBlob"]' in blocks and "var.channel_retention_days" in blocks
    assert 'prefix_match = ["exercises/audit/"]' in journal and "var.journal_retention_days" in journal
    variables = (ORODRUIN / "variables.tf").read_text(encoding="utf-8")
    days = int(re.search(r'variable "channel_retention_days" \{.*?default     = (\d+)', variables, re.S)[1])
    floor = int(re.search(r"var.channel_retention_days >= (\d+)", variables)[1])
    assert floor * 86400 > PURGE_AFTER_S + MAX_DURATION_S + GRACE_AFTER_S and days >= floor
    journal_days = int(re.search(r'variable "journal_retention_days" \{.*?default     = (\d+)', variables, re.S)[1])
    assert journal_days > days


def test_every_read_write_and_delete_of_the_channel_is_journaled_to_the_bench_workspace():
    """SEC-G (audit of 13/11, V-39): the channel account's data plane journaled — its blob service, the
    three categories, toward the bench's workspace, where the identities admitted to the channel only
    read (Log Analytics Reader). Planned in infra/orodruin/tests/channel_journal.tftest.hcl."""
    diag = _block("azurerm_monitor_diagnostic_setting", "channel_blobs")
    assert 'target_resource_id         = "${azurerm_storage_account.channel.id}/blobServices/default"' in diag
    assert "log_analytics_workspace_id = data.azurerm_log_analytics_workspace.bench.id" in diag
    assert sorted(re.findall(r'category = "(\w+)"', diag)) == ["StorageDelete", "StorageRead", "StorageWrite"]
    assert not re.search(r"^\s*(count|for_each)\s*=", diag, re.M)               # always posed
    reader = _block("azurerm_role_assignment", "bench_logs_reader")
    assert 'role_definition_name = "Log Analytics Reader"' in reader


def test_the_host_acts_on_the_bench_only_and_is_no_target():
    tf = _tf()
    scopes = re.findall(r'resource "azurerm_role_assignment" "(\w+)" \{\n(?:.*\n)*?\s+scope\s+=\s+(\S+)', tf)
    assert dict(scopes) == {
        "bench_reader": "data.azurerm_resource_group.bench.id",
        "vm_injector": "each.value",
        "experiment_injector": "each.value",
        "bench_logs_reader": "data.azurerm_log_analytics_workspace.bench.id",
        "contract_reader": "data.azurerm_subscription.current.id",
        "channel_writer": "azurerm_storage_container.exercises.id",
        "channel_watch_reader": "azurerm_storage_container.exercises.id",
        "channel_operator": "azurerm_storage_container.exercises.id",
        "watch_channel_reader": "azurerm_storage_container.watch.id",
        "watch_channel_writer": "azurerm_storage_container.watch.id",
        "channel_station_watch_reader": "azurerm_storage_container.exercises.id",
        "watch_channel_station_writer": "azurerm_storage_container.watch.id",
    }
    # The return channel (#159): Orodruin reads it, the hosted watch writes it.
    reader_of_watch = tf.split('resource "azurerm_role_assignment" "watch_channel_reader"')[1].split("\n}\n")[0]
    assert '"Storage Blob Data Reader"' in reader_of_watch
    assert "azurerm_linux_virtual_machine.host.identity[0].principal_id" in reader_of_watch
    writer_of_watch = tf.split('resource "azurerm_role_assignment" "watch_channel_writer"')[1].split("\n}\n")[0]
    assert "var.watch_principal_id" in writer_of_watch
    # The kill (M-1) closes the open windows as the operator: writer on `exercises` alone.
    operator = tf.split('resource "azurerm_role_assignment" "channel_operator"')[1].split("\n}\n")[0]
    assert '"Storage Blob Data Contributor"' in operator
    assert "data.azurerm_client_config.operator.object_id" in operator
    reader = tf.split('resource "azurerm_role_definition" "contract_reader"')[1].split("\n}\n")[0]
    assert set(re.findall(r'"(Microsoft\.[^"]+)"', reader)) <= {
        "Microsoft.Authorization/roleAssignments/read", "Microsoft.Authorization/roleDefinitions/read"}
    assert "count       = var.contract_reader ? 1 : 0" in reader
    # Orodruin is no target: its own tags never enroll it (the enrolled VMs' filter aside).
    assert "eregion-target" not in tf.replace("PAS de `eregion-target`", "").replace(
        'required_tags       = { "eregion-target" = local.bench_id }', "").replace(
        "La lecture porte sur le groupe", "")


def test_the_egress_is_closed_by_default_and_the_state_is_its_own():
    tf = _tf()
    deny = tf.split('resource "azurerm_network_security_rule" "egress_deny_internet"')[1].split("\n}\n")[0]
    assert 'access                      = "Deny"' in deny
    assert 'destination_address_prefix  = "Internet"' in deny
    variables = (ORODRUIN / "variables.tf").read_text(encoding="utf-8")
    locked = variables.split('variable "egress_locked"')[1].split("\n}\n")[0]
    assert "default     = true" in locked
    assert "backend" not in tf  # local state in infra/orodruin, never Celebrimbor's


def test_the_graph_rights_are_the_two_reads_off_by_default():
    """IDI1 (#546): two Microsoft Graph app roles, Application.Read.All and RoleManagement.Read.Directory —
    the contract's own list — to Orodruin's identity, on Graph's principal found by its published id,
    off by default; no other azuread resource in the module (M3862, M3863). Its plan:
    tests/graph_read.tftest.hcl."""
    tf = _tf()
    assert set(re.findall(r'resource "(azuread_\w+)" "(\w+)"', tf)) == {("azuread_app_role_assignment", "graph_read")}
    grant = tf.split('resource "azuread_app_role_assignment" "graph_read"')[1].split("\n}\n")[0]
    assert "for_each            = local.graph_read_roles" in grant
    roles = re.search(r'graph_read_roles = var\.graph_read_enabled \? toset\(\[([^\]]*)\]\) : toset\(\[\]\)', tf)
    assert roles and set(re.findall(r'"([^"]+)"', roles.group(1))) == orodruin.GRAPH_READ_ONLY
    assert "app_role_ids[each.value]" in grant
    assert "principal_object_id = azurerm_linux_virtual_machine.host.identity[0].principal_id" in grant
    assert "resource_object_id  = data.azuread_service_principal.msgraph[0].object_id" in grant
    assert 'result["MicrosoftGraph"]' in tf
    variables = (ORODRUIN / "variables.tf").read_text(encoding="utf-8")
    flag = variables.split('variable "graph_read_enabled"')[1].split("\n}\n")[0]
    assert "default     = false" in flag and "nullable    = false" in flag
    outputs = (ORODRUIN / "outputs.tf").read_text(encoding="utf-8")
    for name in ("tenant_id", "operator_object_id", "protected_identities"):
        assert f'output "{name}"' in outputs, name
    assert "data.azurerm_client_config.operator.object_id" in outputs.split('output "operator_object_id"')[1]
    protected = outputs.split('output "protected_identities"')[1].split("\n}\n")[0]
    assert "azurerm_linux_virtual_machine.host.identity[0].principal_id" in protected
    assert "local.watch_writers" in protected
    env = (ORODRUIN / "orodruin.env.example").read_text(encoding="utf-8")
    for var in ("EREGION_TENANT_ID=", "EREGION_OPERATOR_OBJECT_ID=", "EREGION_PROTECTED_IDENTITIES="):
        assert f"\n{var}\n" in env, var
    tftest = (ORODRUIN / "tests" / "graph_read.tftest.hcl").read_text(encoding="utf-8")
    for run in ("by_default_no_right_in_microsoft_graph", "enabled_the_two_reads_alone_to_orodruin",
                "what_the_guard_knows_before_reading", "the_listed_watches_are_protected_too"):
        assert f'run "{run}"' in tftest, run


def test_experiments_cycle_to_the_first_page_is_refused_before_get():
    first = f"{EXPERIMENTS_URL}?api-version={orodruin.CHAOS_API}"
    second = f"{first}&$skiptoken=2"
    get = MagicMock(side_effect=[
        MagicMock(ok=True, status_code=200, **{"json.return_value": {"value": [], "nextLink": second}}),
        MagicMock(ok=True, status_code=200, **{"json.return_value": {"value": [], "nextLink": first}}),
    ])
    with pytest.raises(NotALink, match="already read"):
        orodruin._has_experiments(get, {}, BENCH)
    assert [call.args[0] for call in get.call_args_list] == [EXPERIMENTS_URL, second]
