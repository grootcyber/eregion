"""IR1cb (#1492): the identity executor's contract and the enrolment scope, for the test tenant
(docs/design/reponse-identite.md §9.3, §9.4, §9.7). The test tenant is named apart from the real one
— each variable refused absent, empty or malformed, the two tenants refused equal —; the test tenant's
scope has a bench of its own, ``dir-tenant``, that no Celebrimbor instance can take; and the ARM half of
an enrolment is checked at the executor's start, one read of its own Azure roles at the audit
workspace's group. A fake Graph (tests/unit/fake_graph.py), a fake ARM (tests/unit/fake_identity_arm.py),
a fake HTTP session: no network, no Azure, no Graph; every id is a placeholder. Mutants M9080–M9091
(scripts/mutants/IR1cb.py).
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from eregion_core import identity_tenant as it
from eregion_core import inscription
from eregion_core.inscription import GraphEnrollment, IdentityScope, Scope, identity_enrollment
from eregion_core.never_target import STRICT_ENVS, NeverTarget
from glorfindel.providers.azure import identity_arm as arm
from glorfindel.providers.azure import identity_contract as ic

from .fake_identity_arm import CONTRIBUTOR, FakeArm, assignment, unreadable
from .test_identity_contract import CLIENT, ENV, OID, REAL_TENANT, TENANT, TEST_SUB, _Credential, _claims, _graph

ROOT = Path(__file__).resolve().parents[2]
RG = "rg-audit-annuaire"
GROUP = f"/subscriptions/{TEST_SUB}/resourceGroups/{RG}"
OPERATOR = "00000000-0000-0000-0000-0000000000ee"
APP = "00000000-0000-0000-0000-0000000000c1"        # the target application (object id)
APP_ID = "00000000-0000-0000-0000-0000000000c2"
SP = "00000000-0000-0000-0000-0000000000c3"
TENANT_VARS = (it.TEST_TENANT_ENV, it.REAL_TENANT_ENV, it.SUBSCRIPTION_ENV, it.GROUP_ENV)


def _assess(env=None, fake_arm=None, graph=None):
    env = ENV if env is None else env
    return ic.assess(_claims(), _graph() if graph is None else graph, env=env,
                     never=NeverTarget.from_env(env), arm=FakeArm() if fake_arm is None else fake_arm)


def _codes(v) -> set[str]:
    return {m["code"] for m in v.missing}


# ── The two tenants, apart (§9.3, the fourth lock) ───────────────────────────────────────────

def test_the_test_tenant_is_read_whole_from_its_own_variables():
    got, why = it.read(ENV)
    assert why == [] and got == it.TestTenant(TENANT, REAL_TENANT, TEST_SUB, RG)
    assert got.group_scope == GROUP
    assert ic.TENANT_ENV == "EREGION_IDENTITY_TENANT_ID" and ic.REAL_TENANT_ENV == "EREGION_TENANT_ID"


@pytest.mark.parametrize("name", TENANT_VARS)
def test_a_variable_absent_is_refused_and_said(name):
    """M9080: absent, said so — never taken from another variable."""
    got, why = it.read({k: v for k, v in ENV.items() if k != name})
    assert got is None and f"{name} is absent" in why


@pytest.mark.parametrize("name", TENANT_VARS)
@pytest.mark.parametrize("value", ["", "   "])
def test_a_variable_empty_is_refused_and_said(name, value):
    """M9081."""
    got, why = it.read({**ENV, name: value})
    assert got is None and f"{name} is empty" in why


@pytest.mark.parametrize("name, value", [(it.TEST_TENANT_ENV, "contoso.onmicrosoft.com"),
                                         (it.REAL_TENANT_ENV, "tenant"), (it.SUBSCRIPTION_ENV, "sub-test"),
                                         (it.GROUP_ENV, "rg/../other"), (it.GROUP_ENV, "x" * 91),
                                         (it.GROUP_ENV, "."), (it.GROUP_ENV, ".."), (it.GROUP_ENV, "(..)"),
                                         (it.GROUP_ENV, "rg-audit.")])
def test_a_variable_malformed_is_refused(name, value):
    """M9081: a group named `.` or `..` would be folded by the HTTP client into the scope above."""
    got, why = it.read({**ENV, name: value})
    assert got is None and any(w.startswith(name) for w in why)


@pytest.mark.parametrize("group", ["rg-audit-annuaire", "rg_a.b(c)", "x" * 90, "a"])
def test_a_group_s_name_azure_admits_is_read(group):
    assert it.read({**ENV, it.GROUP_ENV: group})[0].group == group


@pytest.mark.parametrize("real", [TENANT, TENANT.upper(), f"  {TENANT} "])
def test_the_two_tenants_equal_are_refused(real):
    """M9082: the test tenant is never the real one — in any case, whatever spaces around it."""
    got, why = it.read({**ENV, it.REAL_TENANT_ENV: real})
    assert got is None and any("same tenant" in w for w in why)


def test_its_subscription_is_never_the_one_every_process_reads():
    """M9083: AZURE_SUBSCRIPTION_ID is the real tenant's subscription — never the test tenant's."""
    real_sub = "00000000-0000-0000-0000-0000000000f9"
    assert it.SUBSCRIPTION_ENV != inscription.SUBSCRIPTION_ENV
    got, _ = it.read({**ENV, "AZURE_SUBSCRIPTION_ID": real_sub})
    assert got.subscription == TEST_SUB
    no_own = {k: v for k, v in ENV.items() if k != it.SUBSCRIPTION_ENV}
    got, why = it.read({**no_own, "AZURE_SUBSCRIPTION_ID": real_sub})
    assert got is None and f"{it.SUBSCRIPTION_ENV} is absent" in why
    got, why = it.read({**ENV, "AZURE_SUBSCRIPTION_ID": TEST_SUB.upper()})
    assert got is None and any("never the real one's" in w for w in why)


@pytest.mark.parametrize("over", [{it.REAL_TENANT_ENV: TENANT}, {it.TEST_TENANT_ENV: ""}, {it.GROUP_ENV: ""}])
def test_the_contract_refuses_before_graph_and_arm_are_read(over):
    graph, fake = _graph(), FakeArm()
    v = _assess({**ENV, **over}, fake, graph)
    assert not v.armed and _codes(v) == {ic.UNREADABLE}
    assert graph.calls == [] and fake.calls == []


def test_an_absent_test_tenant_leaves_it_passive_even_with_the_real_tenant_named():
    """The tenant of today's single variable is never taken for the one it acts in."""
    env = {k: v for k, v in ENV.items() if k != it.TEST_TENANT_ENV}
    v = _assess(env)
    assert not v.armed and f"{it.TEST_TENANT_ENV} is absent" in v.reasons()


def test_its_token_must_be_of_the_test_tenant():
    v = ic.assess(_claims(tid=REAL_TENANT), _graph(), env=ENV, never=NeverTarget.from_env(ENV), arm=FakeArm())
    assert not v.armed and "another tenant" in v.reasons()


def test_its_credential_asks_for_the_test_tenant(monkeypatch, tmp_path):
    import azure.identity
    got = {}

    class Cert:
        def __init__(self, tenant, client, certificate_path, authority=None):
            got.update(tenant=tenant, client=client)
            self._regional_authority, self._client_applications, self._cae_client_applications = None, {}, {}   # as the SDK's (CERT2)
    monkeypatch.setattr(azure.identity, "CertificateCredential", Cert)
    ic.executor_credential({**ENV, ic.CERTIFICATE_ENV: str(tmp_path / "identity.pem")})
    assert got == {"tenant": TENANT, "client": CLIENT}


def test_its_client_id_is_the_one_the_watch_reads_for_never_target():
    """The first reserve (§9.7): one name, the application of the tenant it acts in."""
    assert ic.CLIENT_ENV in STRICT_ENVS
    assert NeverTarget.from_env({**ENV, ic.CLIENT_ENV: CLIENT}).covers(CLIENT)


# ── The ARM half, at its start (Q9.3, H-l) ──────────────────────────────────────────────────

def test_log_analytics_reader_at_the_group_alone_arms_it_and_is_read_there():
    fake = FakeArm()
    v = _assess(fake_arm=fake)
    assert v.armed and "Log Analytics Reader" in v.held
    assert fake.calls == [(GROUP, OID)]


def test_another_role_at_the_group_is_beyond_the_contract():
    """M9087: Contributor writes the group's tags — both halves in one hand."""
    v = _assess(fake_arm=FakeArm([assignment(OID, GROUP), assignment(OID, GROUP, CONTRIBUTOR)]))
    assert not v.armed and ic.BEYOND in _codes(v) and "write the group's tags" in v.reasons()


@pytest.mark.parametrize("scope, words", [(f"/subscriptions/{TEST_SUB}", "another scope"),
                                          (f"{GROUP}/providers/Microsoft.OperationalInsights/workspaces/w",
                                           "a resource of the group")])
def test_log_analytics_reader_at_another_scope_is_beyond_the_contract(scope, words):
    """M9088."""
    v = _assess(fake_arm=FakeArm([assignment(OID, GROUP), assignment(OID, scope)]))
    assert not v.armed and ic.BEYOND in _codes(v) and words in v.reasons()


def test_an_assignment_to_another_principal_is_beyond_the_contract():
    """M9080."""
    group_it_is_in = "00000000-0000-0000-0000-0000000000e9"
    v = _assess(fake_arm=FakeArm([assignment(OID, GROUP), assignment(group_it_is_in, GROUP)]))
    assert not v.armed and "another principal" in v.reasons()


@pytest.mark.parametrize("fake", [unreadable(), FakeArm(fail=RuntimeError("a reader's bug"))])
def test_a_read_of_arm_that_fails_leaves_it_passive(fake):
    """M9089: a failure is never a role held."""
    v = _assess(fake_arm=fake)
    assert not v.armed and _codes(v) == {ic.UNREADABLE} and "Azure roles not read" in v.reasons()
    assert "Log Analytics Reader" not in v.held


def test_no_role_read_at_all_leaves_it_passive():
    """M9090: the read rests on Log Analytics Reader (H-l) — none is not what it holds."""
    v = _assess(fake_arm=FakeArm([]))
    assert not v.armed and _codes(v) == {ic.UNREADABLE} and "read none" in v.reasons()


def test_its_start_reads_the_arm_half_and_refuses_on_it(monkeypatch):
    """M9091: the ARM half is part of the verdict, not only read."""
    for k, val in ENV.items():
        monkeypatch.setenv(k, val)
    with pytest.raises(ic.Passive, match="write the group's tags"):
        ic.start(credential=_Credential(_claims()), reader=_graph(),
                 arm=FakeArm([assignment(OID, GROUP, CONTRIBUTOR)]))
    assert not ic.assess(_claims(), _graph(), env=ENV, never=NeverTarget.from_env(ENV)).armed
    assert ic.start(credential=_Credential(_claims()), reader=_graph(), arm=FakeArm()).armed


class _Session:
    """ARM as the reader asks it: each URL answered by its page."""

    def __init__(self, pages: dict, status: int = 200, statuses: dict | None = None):
        self.pages, self.status, self.statuses, self.calls = pages, status, statuses or {}, []

    def get(self, url, headers=None, params=None, timeout=None, allow_redirects=True):
        self.calls.append((url, params, headers["Authorization"], allow_redirects))
        return SimpleNamespace(status_code=self.statuses.get(url, self.status), json=lambda: self.pages[url])


def _tenant():
    return it.read(ENV)[0]


def _verdict_through(session):
    """The whole verdict, its ARM half read through the HTTP reader on ``session``."""
    return _assess(fake_arm=arm.ArmReader(_Credential(_claims()), session))


def test_a_role_on_the_second_page_alone_is_judged():
    """M9116: both pages read, the forbidden role found only on the second."""
    url = arm.assignments_url(_tenant())
    nxt = f"{url}?$skiptoken=2"
    session = _Session({url: {"value": [assignment(OID, GROUP)], "nextLink": nxt},
                        nxt: {"value": [assignment(OID, GROUP, CONTRIBUTOR)]}})
    v = _verdict_through(session)
    assert [c[0] for c in session.calls] == [url, nxt]
    assert not v.armed and ic.BEYOND in _codes(v) and "write the group's tags" in v.reasons()


def test_a_second_page_that_fails_leaves_it_passive():
    url = arm.assignments_url(_tenant())
    nxt = f"{url}?$skiptoken=2"
    session = _Session({url: {"value": [assignment(OID, GROUP)], "nextLink": nxt}, nxt: {}}, statuses={nxt: 503})
    v = _verdict_through(session)
    assert len(session.calls) == 2 and not v.armed and _codes(v) == {ic.UNREADABLE}


@pytest.mark.parametrize("end", [None, ""])
def test_the_end_of_the_list_is_no_next_link_or_null(end):
    url = arm.assignments_url(_tenant())
    body = {"value": [assignment(OID, GROUP)]}
    for page in (body, {**body, "nextLink": end}):
        assert _verdict_through(_Session({url: page})).armed


@pytest.mark.parametrize("marker", [[], {}, False, 0, True, 1])
def test_a_next_link_that_is_no_page_leaves_it_passive(marker):
    """M9114: a list, an object, false, 0 is never « the end of the list » — with an admitted role on page 1."""
    url = arm.assignments_url(_tenant())
    v = _verdict_through(_Session({url: {"value": [assignment(OID, GROUP)], "nextLink": marker}}))
    assert not v.armed and _codes(v) == {ic.UNREADABLE}


@pytest.mark.parametrize("entry", [{"properties": ["invalid"]}, {"properties": None}, "an assignment", None,
                                   {"properties": {"scope": GROUP, "principalId": OID}},
                                   {"properties": {"scope": GROUP, "principalId": OID, "roleDefinitionId": 7}}])
def test_an_entry_not_read_as_an_assignment_leaves_it_passive(entry, monkeypatch):
    """M9118: said, never an error that stops the start without its verdict."""
    v = _assess(fake_arm=FakeArm([assignment(OID, GROUP), entry]))
    assert not v.armed and _codes(v) == {ic.UNREADABLE} and "not read as one" in v.reasons()
    for k, val in ENV.items():
        monkeypatch.setenv(k, val)
    with pytest.raises(ic.Passive, match="not read as one"):
        ic.start(credential=_Credential(_claims()), reader=_graph(), arm=FakeArm([assignment(OID, GROUP), entry]))


def test_the_reader_reads_once_at_the_group_with_its_own_token():
    url = arm.assignments_url(_tenant())
    session = _Session({url: {"value": [assignment(OID, GROUP)]}})
    cred = _Credential(_claims())
    got = arm.ArmReader(cred, session).role_assignments(_tenant(), OID)
    assert got == [assignment(OID, GROUP)] and cred.scopes == [arm.ARM_SCOPE]
    assert session.calls == [(f"https://management.azure.com{GROUP}/providers/Microsoft.Authorization/roleAssignments",
                              {"api-version": arm.ASSIGNMENTS_API, "$filter": f"assignedTo('{OID}')"},
                              session.calls[0][2], False)]


def test_the_reader_follows_a_next_page_on_arm_only():
    url = arm.assignments_url(_tenant())
    nxt = f"{url}?$skiptoken=2"
    session = _Session({url: {"value": [assignment(OID, GROUP)], "nextLink": nxt}, nxt: {"value": []}})
    assert len(arm.ArmReader(_Credential(_claims()), session).role_assignments(_tenant(), OID)) == 1
    away = _Session({url: {"value": [], "nextLink": "https://example.invalid/next"}})
    with pytest.raises(arm.ArmUnreadable, match="outside Azure Resource Manager"):
        arm.ArmReader(_Credential(_claims()), away).role_assignments(_tenant(), OID)
    looping = _Session({url: {"value": [], "nextLink": url}})
    with pytest.raises(arm.ArmUnreadable, match="pages"):
        arm.ArmReader(_Credential(_claims()), looping).role_assignments(_tenant(), OID)


@pytest.mark.parametrize("status, body", [(403, {}), (500, {}), (200, {"value": "x"}), (200, [])])
def test_an_answer_that_is_not_a_list_is_unreadable(status, body):
    url = arm.assignments_url(_tenant())
    with pytest.raises(arm.ArmUnreadable):
        arm.ArmReader(_Credential(_claims()), _Session({url: body}, status)).role_assignments(_tenant(), OID)


def test_the_arm_half_only_reads():
    src = (ROOT / "glorfindel/providers/azure/identity_arm.py").read_text(encoding="utf-8")
    assert not re.search(r"\.(post|put|patch|delete)\(", src) and "DefaultAzureCredential(" not in src


# ── The test tenant's scope (§9.4) ──────────────────────────────────────────────────────────

def test_the_test_tenant_s_scope_comes_from_its_own_variables():
    scope = IdentityScope.for_test_tenant({**ENV, "EREGION_BENCH": "celebrimbor",
                                           "AZURE_SUBSCRIPTION_ID": "00000000-0000-0000-0000-0000000000f9"})
    assert (scope.bench, scope.tenant_id, scope.real_tenant_id, scope.subscription_id, scope.resource_group) == \
        (it.TEST_TENANT_BENCH, TENANT, REAL_TENANT, TEST_SUB, RG)
    assert inscription._scope_refusal(scope) == ""


def test_a_test_tenant_s_scope_not_named_refuses_and_says_why():
    scope = IdentityScope.for_test_tenant({**ENV, it.REAL_TENANT_ENV: TENANT})
    why = inscription._scope_refusal(scope)
    assert "not named" in why and "same tenant" in why


def test_no_celebrimbor_instance_can_take_the_test_tenant_s_bench():
    """M9085 (the second reserve): Celebrimbor tags `celebrimbor` or `celebrimbor-<workspace>`."""
    locals_tf = (ROOT / "infra/terraform/locals.tf").read_text(encoding="utf-8")
    assert '"eregion-target" = local.instance == "default" ? "celebrimbor" : "celebrimbor-${local.instance}"' \
        in locals_tf
    bench = it.TEST_TENANT_BENCH
    assert bench != "celebrimbor" and not bench.startswith("celebrimbor-")
    assert not inscription._is_known_bench(bench)
    v = Scope(sandbox=bench, subscription_id=TEST_SUB).check(
        f"/subscriptions/{TEST_SUB}/resourceGroups/rg-celebrimbor/providers/Microsoft.Compute/virtualMachines/vm")
    assert not v.allowed and "unknown sandbox" in v.reason


@pytest.mark.parametrize("real", ["", TENANT, TENANT.upper(), f" {TENANT}", "not-a-tenant"])
def test_the_test_tenant_s_bench_in_another_scope_refuses(real):
    """M9084: EREGION_BENCH set to it in a scope of the real tenant — never the test tenant's."""
    env = {"EREGION_BENCH": it.TEST_TENANT_BENCH, "EREGION_TENANT_ID": TENANT,
           "EREGION_OPERATOR_OBJECT_ID": OPERATOR}
    for scope in (IdentityScope.for_bench(env),
                  IdentityScope(bench=it.TEST_TENANT_BENCH, tenant_id=TENANT, real_tenant_id=real,
                                never=NeverTarget.from_env(env))):
        assert "test tenant's" in inscription._scope_refusal(scope)


def _direct(**over):
    """The test tenant's scope built directly, as a caller might (IR1cf), not by for_test_tenant."""
    base = {"bench": it.TEST_TENANT_BENCH, "tenant_id": TENANT, "real_tenant_id": REAL_TENANT,
            "subscription_id": TEST_SUB, "resource_group": RG, "never": NeverTarget.from_env(ENV)}
    return IdentityScope(**{**base, **over})


@pytest.mark.parametrize("over", [{"tenant_id": "not-a-tenant"}, {"tenant_id": ""},
                                  {"real_tenant_id": TENANT.upper()}, {"tenant_id": f" {REAL_TENANT.upper()} "},
                                  {"subscription_id": "sub-test"}, {"subscription_id": ""},
                                  {"resource_group": ".."}, {"resource_group": "rg/x"}, {"resource_group": ""}])
def test_a_scope_built_directly_is_judged_as_one_read_from_the_environment(over):
    """M9084: two object ids, canonical and distinct, a subscription and a group named as ones."""
    assert inscription._scope_refusal(_direct()) == ""
    assert inscription._scope_refusal(_direct(real_tenant_id=f" {REAL_TENANT.upper()}")) == ""
    assert inscription._scope_refusal(_direct(**over)) != ""


@pytest.mark.parametrize("tags", [{"eregion-target": "dir-tenant", "eregion-zone": "bench"},
                                  {"eregion-target": "dir-tenant", "eregion-zone": "production"}])
def test_no_vm_is_ever_enrolled_under_the_test_tenant_s_bench(tags):
    """M9115: tags otherwise valid on the VM and its group; ``enrollment`` itself refuses."""
    for bench in (it.TEST_TENANT_BENCH, f" {it.TEST_TENANT_BENCH} "):
        v = inscription.enrollment(tags, tags, bench=bench)
        assert not v.allowed and "no VM" in v.reason
    celebrimbor = {"eregion-target": "celebrimbor", "eregion-zone": "bench"}
    assert inscription.enrollment(celebrimbor, celebrimbor, bench="celebrimbor").allowed


def test_the_dir_tenant_module_validates_the_group_as_the_core_reads_it():
    """The same rule in infra/dir-tenant/variables.tf: never ending in a period."""
    tf = (ROOT / "infra/dir-tenant/variables.tf").read_text(encoding="utf-8")
    rule = "^[A-Za-z0-9_]([A-Za-z0-9._()-]{0,88}[A-Za-z0-9_()-])?$"
    assert f'can(regex("{rule}", var.resource_group_name))' in tf
    for name in ("rg-audit-annuaire", ".", "..", "(..)", "rg-audit.", "a", "x" * 90, "x" * 91):
        assert bool(re.fullmatch(rule[1:-1], name)) == it.group_name(name), name


NEVER = NeverTarget(ids=frozenset({OPERATOR}), operators=frozenset({OPERATOR}))
SCOPE = IdentityScope(bench=it.TEST_TENANT_BENCH, tenant_id=TENANT, subscription_id=TEST_SUB,
                      resource_group=RG, never=NEVER, real_tenant_id=REAL_TENANT)
READER = {"tid": TENANT, "oid": "00000000-0000-0000-0000-0000000000a0", "appid": "00000000-0000-0000-0000-0000000000a1"}


def _identity(tags=("eregion-target=dir-tenant", "eregion-zone=bench")):
    return {"application": {"id": APP, "appId": APP_ID, "signInAudience": "AzureADMyOrg", "tags": list(tags)},
            "service_principal": {"id": SP, "appId": APP_ID, "servicePrincipalType": "Application",
                                  "appOwnerOrganizationId": TENANT},
            "owned": [], "assigned_to": [], "member_of": [], "app_roles_held": [], "directory_roles": []}


GROUP_TAGS = {"eregion-target": "dir-tenant", "eregion-zone": "bench", "eregion-identities": APP}


def test_an_application_of_the_test_tenant_is_enrolled_by_both_halves():
    assert identity_enrollment(_identity(), GROUP_TAGS, scope=SCOPE, token=READER).allowed
    assert not identity_enrollment(_identity(), {**GROUP_TAGS, "eregion-identities": ""},
                                   scope=SCOPE, token=READER).allowed
    assert not identity_enrollment(_identity(("eregion-target=celebrimbor", "eregion-zone=bench")),
                                   GROUP_TAGS, scope=SCOPE, token=READER).allowed
    assert not identity_enrollment(_identity(), GROUP_TAGS, scope=SCOPE,
                                   token={**READER, "tid": REAL_TENANT}).allowed


def test_a_celebrimbor_application_is_never_enrolled_for_the_test_tenant():
    tags = {**GROUP_TAGS, "eregion-target": "celebrimbor"}
    celebrimbor = IdentityScope(bench="celebrimbor", tenant_id=TENANT, subscription_id=TEST_SUB,
                                resource_group="rg-celebrimbor", never=NEVER)
    assert not identity_enrollment(_identity(), tags, scope=SCOPE, token=READER).allowed
    assert not identity_enrollment(_identity(), GROUP_TAGS, scope=celebrimbor, token=READER).allowed


class _Graph:
    """Graph and ARM as GraphEnrollment asks them (a `requests.get`): URL → body."""

    def __init__(self):
        g = "https://graph.microsoft.com/v1.0"
        ident = _identity()
        self.calls = []
        self.routes = {f"{g}/applications/{APP}": ident["application"],
                       f"{g}/servicePrincipals(appId='{APP_ID}')": ident["service_principal"],
                       f"https://management.azure.com{GROUP}": {"tags": GROUP_TAGS}}

    def __call__(self, url, headers=None, params=None, timeout=None):
        self.calls.append(url)
        body = self.routes.get(url, {"value": []})
        return SimpleNamespace(ok=True, status_code=200, json=lambda: body)


class _Token:
    def get_token(self, scope):
        import base64
        import json
        claims = base64.urlsafe_b64encode(json.dumps(READER).encode()).decode().rstrip("=")
        return SimpleNamespace(token=f"h.{claims}.s")


def test_the_enrolment_reader_reads_the_test_tenant_s_pinned_group():
    graph = _Graph()
    v = GraphEnrollment(scope=SCOPE, credential=_Token(), get=graph).check(APP, kind="technique", destructive=False)
    assert v.allowed and v.zone == "bench" and graph.calls[-1] == f"https://management.azure.com{GROUP}"


@pytest.mark.parametrize("group", ["..", "."])
def test_the_enrolment_reader_never_reads_a_pinned_group_ending_in_a_period(group):
    graph = _Graph()
    scope = IdentityScope(**{**SCOPE.__dict__, "resource_group": group})
    v = GraphEnrollment(scope=scope, credential=_Token(), get=graph).check(APP, kind="technique", destructive=False)
    assert not v.allowed and graph.calls == []


def test_a_celebrimbor_scope_still_reads_only_celebrimbor_s_groups():
    """M9086: the test tenant's pinned group admits no other group for Celebrimbor's bench."""
    graph = _Graph()
    celebrimbor = IdentityScope(bench="celebrimbor", tenant_id=TENANT, subscription_id=TEST_SUB,
                                resource_group=RG, never=NEVER)
    v = GraphEnrollment(scope=celebrimbor, credential=_Token(), get=graph).check(
        APP, kind="technique", destructive=False)
    assert not v.allowed and "not named as one" in v.reason and graph.calls == []
