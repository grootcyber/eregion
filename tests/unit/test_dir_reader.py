"""IR1cg (#1509; docs/design/reponse-identite.md §9.3, §9.5, Q9.7): the watch reads the test tenant's directory
with the certificate of its reader, and with it alone.

What is held:
  - a card of the test tenant (`dir_tenant`) is read by the test tenant's reader and by it alone: its plan
    (the application, its principal) and its « Verify » (`accountEnabled` read again: « held » or « not
    held »); the watch's own reader, the real tenant's, never sees one of its ids; a card of the watch's own
    tenant, or of any other, is never read with the test tenant's reader;
  - the reader takes its certificate alone (`CertificateCredential`), never `DefaultAzureCredential` nor an
    `AZURE_*` variable, for the test tenant, under its own client id;
  - its token is checked before any read: of the test tenant, of the reader's application, an application's
    (no `scp`), `Application.Read.All` and nothing else, no directory role — else « unreadable », why said,
    never « held »;
  - not configured (a variable absent, empty or not an id, the two tenants equal, no certificate file), it
    reads nothing and says why — never the watch's reader in its place.
No Azure, no Graph, no model: a fake credential, a fake HTTP session over a fake Graph
(tests/unit/fake_graph.py). Every id is a placeholder. Mutants M9197–M9208 (scripts/mutants/IR1cg.py).
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import azure.identity
import pytest

from eregion_core import never_target
from eregion_core.identity_tenant import REAL_TENANT_ENV, TEST_TENANT_ENV
from glorfindel.providers.azure import dir_reader, entra, graph
from glorfindel.providers.azure.graph import GRAPH, NoGraph, Unreadable
from tests.unit.fake_graph import FakeGraph

ROOT = Path(__file__).resolve().parents[2]
# Placeholders, never real ids.
TENANT = "00000000-0000-0000-0000-00000000e001"       # the test tenant
REAL = "00000000-0000-0000-0000-00000000e002"         # the real tenant
CLIENT = "00000000-0000-0000-0000-00000000e003"       # the reader's application (client) id
OTHER = "00000000-0000-0000-0000-00000000e004"
APP = "00000000-0000-0000-0000-0000000000c1"          # the target application (its object)
APP_ID = "00000000-0000-0000-0000-0000000000c9"       # its client id
SP = "00000000-0000-0000-0000-0000000000c2"           # its service principal
AUTHOR = "00000000-0000-0000-0000-0000000000b1"       # window B's account
OPERATOR = "00000000-0000-0000-0000-0000000000b9"
KEY = "00000000-0000-0000-0000-000000000001"
GLOBAL_READER = "f2ef992c-3afb-46b9-b7cf-a126ee74c451"  # a directory role's template id (Microsoft's)
READ = dir_reader.READ_RIGHT
SDK_CERTIFICATE_CREDENTIAL = azure.identity.CertificateCredential      # the SDK's own, before the fixture fakes it


def _jwt(claims: dict) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64(claims)}.sig"


class _Cert:
    """A fake `CertificateCredential`: what it was asked for, and a token for the tenant and the client
    it was given — the claims of `claims` laid over it."""
    made: list = []
    claims: dict = {}

    def __init__(self, tenant_id, client_id, certificate_path=None, **kw):
        _Cert.made.append((tenant_id, client_id, certificate_path, kw))
        self.tenant, self.client = tenant_id, client_id
        self._regional_authority, self._client_applications, self._cae_client_applications = None, {}, {}  # as the SDK's, for central_only (CERT2)

    def get_token(self, *scopes):
        assert scopes == (graph.SCOPE,), scopes
        claims = {"tid": self.tenant, "appid": self.client, "oid": OTHER, "roles": [READ]}
        claims.update(_Cert.claims)
        return SimpleNamespace(token=_jwt({k: v for k, v in claims.items() if v is not None}))


class _Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class _Session:
    """HTTP over the fake Graph: every GET recorded with its bearer, answered as Graph would."""

    def __init__(self, fake: FakeGraph):
        self.fake, self.calls = fake, []

    def get(self, url, headers=None, params=None, timeout=None, allow_redirects=True):
        assert url.startswith(GRAPH + "/") and allow_redirects is False
        path = url[len(GRAPH):]
        self.calls.append((path, (headers or {}).get("Authorization", "")))
        if path.endswith("/federatedIdentityCredentials"):       # a collection: one page of it
            items = self.fake.list(path, params)
            return _Resp(404) if items is None else _Resp(200, {"value": items})
        obj = self.fake.get(path, params)
        return _Resp(404) if obj is None else _Resp(200, obj)


def _test_graph(enabled=True) -> FakeGraph:
    """The test tenant's directory: the target application and its principal."""
    g = FakeGraph()
    g.apps[APP] = {"id": APP, "appId": APP_ID, "displayName": "app-target",
                   "passwordCredentials": [{"keyId": KEY}], "keyCredentials": []}
    g.sps[SP] = {"id": SP, "appId": APP_ID, "displayName": "app-target", "accountEnabled": enabled}
    return g


def _env(tmp_path, **over) -> dict:
    pem = tmp_path / "reader.pem"
    pem.write_text("a placeholder: the credential is faked\n", encoding="utf-8")
    env = {TEST_TENANT_ENV: TENANT, REAL_TENANT_ENV: REAL, dir_reader.CLIENT_ENV: CLIENT,
           dir_reader.CERTIFICATE_ENV: str(pem)}
    env.update(over)
    return {k: v for k, v in env.items() if v is not None}


@pytest.fixture(autouse=True)
def _credentials(monkeypatch):
    """The reader's certificate faked; the default chain must never be reached."""
    import azure.identity

    def chain(*a, **kw):
        raise AssertionError("DefaultAzureCredential reached: the watch's identity, the real tenant's")
    _Cert.made, _Cert.claims = [], {}
    monkeypatch.setattr(azure.identity, "CertificateCredential", _Cert)
    monkeypatch.setattr(azure.identity, "DefaultAzureCredential", chain)
    for name in ("AZURE_CLIENT_ID", "GLORFINDEL_OWN_CALLERS", "EREGION_PROTECTED_IDENTITIES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EREGION_OPERATOR_OBJECT_ID", OPERATOR)
    monkeypatch.setenv(never_target.TENANT_ENVS["dir_tenant"], AUTHOR)


@pytest.fixture()
def real_graph(monkeypatch):
    """The watch's own reader, the real tenant's Graph: every call to it counted."""
    g = FakeGraph()
    monkeypatch.setattr(graph, "default_reader", lambda: g)
    return g


@pytest.fixture()
def test_tenant(monkeypatch, tmp_path):
    """The test tenant's reader, built as the watch builds it (`dir_reader.reader`), over a fake Graph."""
    fake = _test_graph()
    session = _Session(fake)
    env = _env(tmp_path)

    def made():
        r = dir_reader.reader(env)
        if isinstance(r, dir_reader.TenantReader):
            r._session = session
        return r
    monkeypatch.setattr(graph, "test_tenant_reader", made)
    return SimpleNamespace(fake=fake, session=session, env=env)


def _row(**extra):
    row = {"TimeGenerated": "2026-12-02T10:00:00Z", "EntraKind": "credential", "Result": "success",
           "CorrelationId": "c-1", "EntraOperation": "Update application – Certificates and secrets management ",
           "ActorName": "operator-b@example.org", "ActorId": AUTHOR, "ActorAppId": "", "ActorIp": "203.0.113.7",
           "TargetName": "app-target", "TargetId": APP, "TargetType": "Application",
           "CredentialAdded": f'["[KeyIdentifier={KEY},KeyType=Password,KeyUsage=Verify,DisplayName=b]"]'}
    row["EventId"] = f"c-1|{row['TargetId']}"
    row.update(extra)
    return row


def _signal(tenant="dir_tenant"):
    context = {"plane": "identity", **({"tenant": tenant} if tenant else {})}
    return {"signal_id": "s-1", "resource_id": "entra:application:" + APP, "severity": "high", "ttp": "T1098.001",
            "context": context,
            "raw_signal": {"detection_source": "azure_entra",
                           "first_result_row": entra.prepare_rows([_row()], set())[0]}}


def _card(tenant="dir_tenant"):
    """The card `decide` writes for one row, Verify asked: its id and its plan."""
    from glorfindel import agent, escalations
    d = agent._identity_decision({"signal": _signal(tenant), "dry_run": False})
    state = {"signal": _signal(tenant), "escalate": True, "escalation_reason": "r", "action": "",
             "identity_plan": d["identity_plan"], "suggested_steps": [], "dry_run": False, "outcome": None,
             "held_by": "identity"}
    agent.escalate_to_human(state)
    (card,) = escalations.pending()
    escalations.request_identity_check(card["id"])
    return card["id"], d["identity_plan"]


# ── a card of the test tenant: read by its reader, and by it alone ───────────────────────────────

def test_a_card_of_the_test_tenant_is_read_by_its_reader_and_by_it_alone(real_graph, test_tenant):
    """Fini quand: the card of the test tenant is read by the test tenant's reader and by it alone — its
    plan reads the application and its principal there, the watch's Graph never; the disabling is the
    executor's (every id read, none listed)."""
    _, plan = _card()
    assert real_graph.calls == []
    paths = {p for p, _ in test_tenant.session.calls}
    assert paths == {f"/applications/{APP}", f"/servicePrincipals(appId='{APP_ID}')"}
    assert all(bearer.startswith("Bearer ") for _, bearer in test_tenant.session.calls)
    assert plan["tenant"] == "dir_tenant" and plan["graph"] == {"read": True, "why": ""}
    disable = plan["items"][0]
    assert (disable["verb"], disable["by"], disable["weight"]) == ("entra_disable_principal", "executor", "heavy")
    assert disable["target"]["id"] == SP and disable["target"]["application"] == APP
    assert disable["target"]["app_id"] == APP_ID
    assert disable["check"] == {"kind": "disabled", "collection": "servicePrincipals", "id": SP}
    # its certificate, for the test tenant, under the reader's client id — never the real tenant
    assert [(t, c, p) for t, c, p, _ in _Cert.made] == [(TENANT, CLIENT, test_tenant.env[dir_reader.CERTIFICATE_ENV])]


@pytest.mark.parametrize("enabled, verdict, why", [(False, "held", "accountEnabled: false"),
                                                   (True, "not_held", "accountEnabled: true, still enabled")])
def test_verify_reads_account_enabled_again_on_the_test_tenant(real_graph, test_tenant, enabled, verdict, why):
    """Fini quand: Verify reads `accountEnabled` again, with the test tenant's reader: the card « held » once
    the principal is disabled, « not held » while it is enabled; the watch's Graph never read."""
    from glorfindel import escalations
    from glorfindel.identity_checks import run_requested
    card_id, _ = _card()
    test_tenant.fake.sps[SP]["accountEnabled"] = enabled      # the act, or not yet
    test_tenant.fake.apps[APP]["passwordCredentials"] = []    # the secret removed by hand (§9.2)
    test_tenant.session.calls.clear()
    (out,) = run_requested(real_graph)
    assert real_graph.calls == []
    assert {p for p, _ in test_tenant.session.calls} == {f"/servicePrincipals/{SP}", f"/applications/{APP}"}
    assert ("get", f"/servicePrincipals/{SP}", {"$select": "id,accountEnabled"}) in test_tenant.fake.calls
    first = out["items"][0]
    assert (first["n"], first["state"], first["why"]) == (1, verdict, why)
    assert out["id"] == card_id and out["verdict"] == verdict
    card = next(c for c in escalations.pending() if c["id"] == card_id)
    assert card["identity_checks"][-1]["verdict"] == verdict


def test_verify_of_a_principal_gone_from_the_test_tenant_is_unreadable_never_held(real_graph, test_tenant):
    """Codex's review: on the test tenant, Verify checks the act — `accountEnabled: false` read. A principal
    gone (a 404) is not that: « unreadable », why said; the card is not held on it, whatever the rest."""
    from glorfindel.identity_checks import run_requested
    from glorfindel.providers.azure.entra_check import GONE_NOT_DISABLED
    _card()
    del test_tenant.fake.sps[SP]
    test_tenant.fake.apps[APP]["passwordCredentials"] = []    # the secret removed: held
    (out,) = run_requested(real_graph)
    first = out["items"][0]
    assert (first["state"], first["why"]) == ("unreadable", GONE_NOT_DISABLED)
    assert out["verdict"] == "unreadable" and real_graph.calls == []


def test_on_the_watchs_own_tenant_a_principal_gone_is_still_held():
    """The real tenant's Verify keeps IR1a's reading: an object gone from Graph is « held »."""
    from glorfindel.providers.azure import entra_check
    check = {"kind": "disabled", "collection": "servicePrincipals", "id": SP}
    assert entra_check.check_item(check, FakeGraph())["state"] == "held"
    assert entra_check.check_item(check, FakeGraph(), tenant="dir_tenant")["state"] == "unreadable"


@pytest.mark.parametrize("rule", ["entra-credential-added", "entra-credential-added-dir-tenant", "gone"])
def test_a_card_written_before_ir1ca_is_read_by_no_reader_whatever_its_rule_now(monkeypatch, real_graph, rule):
    """Codex's review (blocking): a card whose plan says no tenant was read in a tenant nothing on it names; its
    rule may have moved backend since, under the same name (the watch's to the test tenant's, or back).
    Neither reader is asked for it: « unreadable »."""
    from glorfindel import agent, escalations
    from glorfindel.identity_checks import LEGACY_UNKNOWN, run_requested

    def never():
        raise AssertionError("the test tenant's reader asked for a card that does not say its tenant")
    monkeypatch.setattr(graph, "test_tenant_reader", never)
    plan = {"items": [{"n": 1, "what": "disable", "verifiable": True,
                       "check": {"kind": "disabled", "collection": "servicePrincipals", "id": SP}}]}
    state = {"signal": {"signal_id": "s-9", "resource_id": "entra:application:" + APP, "severity": "high",
                        "ttp": "T1098.001", "context": {"plane": "identity", "rule_name": rule}},
             "escalate": True, "escalation_reason": "r", "action": "", "identity_plan": plan,
             "suggested_steps": [], "dry_run": False, "outcome": None, "held_by": "identity"}
    agent.escalate_to_human(state)
    (card,) = escalations.pending()
    escalations.request_identity_check(card["id"])
    (out,) = run_requested(real_graph)
    assert out["verdict"] == "unreadable" and LEGACY_UNKNOWN in out["items"][0]["why"]
    assert real_graph.calls == []


def test_a_card_of_the_watchs_own_tenant_is_never_read_with_the_test_tenants_reader(monkeypatch, real_graph):
    def never():
        raise AssertionError("the test tenant's reader asked for a card of the watch's own tenant")
    monkeypatch.setattr(graph, "test_tenant_reader", never)
    real_graph.apps[APP] = {"id": APP, "appId": APP_ID, "passwordCredentials": [{"keyId": KEY}],
                            "keyCredentials": []}
    _, plan = _card(tenant="")
    assert real_graph.calls and plan["tenant"] == "" and plan["graph"]["read"] is True
    assert graph.reader_for("") is not None and _Cert.made == []


@pytest.mark.parametrize("tenant", ["another", "dir_tenant2", "DIR_TENANT", " dir_tenant", "x`; rm -rf /"])
def test_no_other_tenant_is_read_with_the_test_tenants_reader(monkeypatch, real_graph, tenant):
    def never():
        raise AssertionError("the test tenant's reader asked for another tenant")
    monkeypatch.setattr(graph, "test_tenant_reader", never)
    reader = graph.reader_for(tenant)
    assert isinstance(reader, NoGraph) and "`" not in reader.why and "not read" in reader.why
    assert real_graph.calls == [] and _Cert.made == []


def test_the_test_tenants_card_is_the_dedicated_backends():
    from glorfindel import dedicated_backends
    assert graph.TEST_TENANT in dedicated_backends.DEDICATED_BACKENDS
    assert dedicated_backends.card_tenant(SimpleNamespace(monitoring_backend_name="dir_tenant")) == graph.TEST_TENANT


# ── its credential: its certificate alone ─────────────────────────────────────────────────────────

def test_its_certificate_alone_never_the_default_chain_nor_azure_variables(monkeypatch, tmp_path):
    """Half of the third lock (§9.3): `CertificateCredential` with the reader's own values, whatever the
    `AZURE_*` variables of the watch say; `DefaultAzureCredential` never reached (the fixture fails it)."""
    for name, value in (("AZURE_TENANT_ID", REAL), ("AZURE_CLIENT_ID", OTHER),
                        ("AZURE_CLIENT_CERTIFICATE_PATH", "/elsewhere.pem")):
        monkeypatch.setenv(name, value)
    env = _env(tmp_path)
    r = dir_reader.reader(env)
    assert isinstance(r, dir_reader.TenantReader)
    r._session = _Session(_test_graph())
    assert r.get(f"/servicePrincipals/{SP}")["accountEnabled"] is True
    assert [(t, c, p) for t, c, p, _ in _Cert.made] == [(TENANT, CLIENT, env[dir_reader.CERTIFICATE_ENV])]
    assert _Cert.made[0][3] == {"authority": dir_reader.AUTHORITY}


def _self_signed(path: Path) -> None:
    """A throwaway key and certificate, drawn here: never a real one."""
    import datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "placeholder")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=1))
            .sign(key, hashes.SHA256()))
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()) + cert.public_bytes(serialization.Encoding.PEM))


def test_the_watchs_authority_host_never_moves_the_readers_token_request(monkeypatch, tmp_path):
    """Codex's review: azure-identity takes its authority from AZURE_AUTHORITY_HOST when none is given. The
    SDK's own class, built as the reader builds it, keeps the public cloud's — no network: only built."""
    monkeypatch.setenv("AZURE_AUTHORITY_HOST", "login.chinacloudapi.cn")
    monkeypatch.delenv(dir_reader.REGIONAL_ENV, raising=False)
    pem = tmp_path / "drawn.pem"
    _self_signed(pem)
    built = []

    def sdk(*a, **kw):
        built.append(SDK_CERTIFICATE_CREDENTIAL(*a, **kw))
        return _Cert(*a, **kw)
    monkeypatch.setattr(azure.identity, "CertificateCredential", sdk)
    r = dir_reader.reader(_env(tmp_path, **{dir_reader.CERTIFICATE_ENV: str(pem)}))
    r._session = _Session(_test_graph())
    assert r.get(f"/servicePrincipals/{SP}")["id"] == SP
    assert built[0]._authority == "https://" + dir_reader.AUTHORITY
    # the SDK's default, for the record: the variable would have moved it
    assert SDK_CERTIFICATE_CREDENTIAL(TENANT, CLIENT, certificate_path=str(pem))._authority == \
        "https://login.chinacloudapi.cn"


@pytest.mark.parametrize("name", ["AZURE_REGIONAL_AUTHORITY_NAME", "MSAL_FORCE_REGION"])
@pytest.mark.parametrize("value", ["westus", "tryautodetect", ""])
def test_a_regional_token_service_named_in_the_environment_is_refused(monkeypatch, tmp_path, name, value):
    """azure-identity reads AZURE_REGIONAL_AUTHORITY_NAME as it builds the credential, MSAL reads
    MSAL_FORCE_REGION at the first token, with no argument to override either: present, an empty value too
    (CERT2, M9391, M9392; « its token unavailable (ClientAuthenticationError) » before), the reader asks for no
    token at all, and names the variable to unset — its value never."""
    for other in ("AZURE_REGIONAL_AUTHORITY_NAME", "MSAL_FORCE_REGION"):
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv(name, value)
    r = dir_reader.reader(_env(tmp_path))
    session = _Session(_test_graph())
    r._session = session
    with pytest.raises(Unreadable) as exc:
        r.get(f"/servicePrincipals/{SP}")
    assert exc.value.kind == "right" and name in str(exc.value) and (not value or value not in str(exc.value))
    assert "as the reader's credential is built" in str(exc.value)      # its moment said (XR-CERT2b)
    assert _Cert.made == [] and session.calls == []


def test_the_certificate_path_by_default_is_the_one_the_compose_mounts(monkeypatch, tmp_path):
    pem = tmp_path / "default.pem"
    pem.write_text("x", encoding="utf-8")
    monkeypatch.setattr(dir_reader, "CERTIFICATE_DEFAULT", str(pem))
    got, why = dir_reader.declared(_env(tmp_path, **{dir_reader.CERTIFICATE_ENV: None}))
    assert why == [] and got == (TENANT, CLIENT, str(pem))
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "${EREGION_DIR_READER_CERTIFICATE:-/root/.eregion/dir-reader/reader.pem}" in compose


def test_the_default_certificate_path_is_the_composes():
    assert dir_reader.CERTIFICATE_DEFAULT == "/root/.eregion/dir-reader/reader.pem"


# ── its token: the test tenant's, the reader's, Application.Read.All alone ─────────────────────────

REFUSED_TOKENS = {
    "another tenant (the real one)": ({"tid": REAL}, "another tenant than the test tenant"),
    "another tenant": ({"tid": OTHER}, "another tenant than the test tenant"),
    "no tenant": ({"tid": None}, "another tenant than the test tenant"),
    "another application": ({"appid": OTHER}, "another application than the reader"),
    "another application (v2)": ({"appid": None, "azp": OTHER}, "another application than the reader"),
    "a user's token": ({"scp": "Application.Read.All"}, "a user's token"),
    "an empty scope": ({"scp": ""}, "a user's token"),
    "no client id": ({"appid": None}, "no single client id"),
    "two client ids that differ": ({"azp": OTHER}, "no single client id"),
    "a v2 token naming its client in appid only": ({"ver": "2.0"}, "no single client id"),
    "a v1 token naming its client in azp only": ({"ver": "1.0", "appid": None, "azp": CLIENT}, "no single client id"),
    "a write right beside": ({"roles": [READ, "Application.ReadWrite.All"]}, "more than Application.Read.All"),
    "a wider read": ({"roles": [READ, "Directory.Read.All"]}, "more than Application.Read.All"),
    "a write right alone": ({"roles": ["Application.ReadWrite.OwnedBy"]}, "more than Application.Read.All"),
    "no right": ({"roles": []}, f"does not carry {READ}"),
    "no roles at all": ({"roles": None}, f"does not carry {READ}"),
    "a directory role": ({"wids": [GLOBAL_READER]}, "a directory role"),
    "roles not a list": ({"roles": READ}, "not lists"),
}


@pytest.mark.parametrize("case", sorted(REFUSED_TOKENS))
def test_a_token_not_the_readers_reads_nothing(tmp_path, case):
    """Fini quand: the reader refuses a token of another tenant, or with wider rights — before any call to
    Graph, « unreadable » (`right`), why said."""
    over, why = REFUSED_TOKENS[case]
    _Cert.claims = over
    r = dir_reader.reader(_env(tmp_path))
    session = _Session(_test_graph())
    r._session = session
    with pytest.raises(Unreadable) as exc:
        r.get(f"/servicePrincipals/{SP}")
    assert exc.value.kind == "right" and why in str(exc.value) and "refused" in str(exc.value)
    assert session.calls == []


def test_a_token_with_the_default_directory_role_of_every_application_is_the_readers(tmp_path):
    from eregion_core.orodruin import APP_DEFAULT_WIDS
    _Cert.claims = {"wids": sorted(APP_DEFAULT_WIDS), "appid": None, "azp": CLIENT}
    r = dir_reader.reader(_env(tmp_path))
    r._session = _Session(_test_graph())
    assert r.get(f"/servicePrincipals/{SP}")["id"] == SP


@pytest.mark.parametrize("claims", [{"ver": "1.0", "appid": CLIENT}, {"ver": "2.0", "azp": CLIENT, "appid": None},
                                    {"appid": CLIENT, "azp": CLIENT}],
                         ids=["v1, appid", "v2, azp alone", "both, the same"])
def test_a_token_naming_the_reader_once_by_its_versions_claim_is_the_readers(tmp_path, claims):
    _Cert.claims = claims
    r = dir_reader.reader(_env(tmp_path))
    r._session = _Session(_test_graph())
    assert r.get(f"/servicePrincipals/{SP}")["id"] == SP


@pytest.mark.parametrize("tenant, client", [("", CLIENT), (TENANT, ""), ("", "")])
def test_no_token_is_the_readers_without_its_tenant_and_its_client(tenant, client):
    """Claims with neither `tid` nor a client id never match an unset tenant or client."""
    assert "not set" in dir_reader.refusal({"roles": [READ]}, tenant, client)


def test_a_refused_rights_name_is_said_only_as_a_permissions_name():
    why = dir_reader.refusal({"tid": TENANT, "appid": CLIENT, "roles": [READ, "x`; rm -rf /", "A.B"]},
                             TENANT, CLIENT)
    assert "A.B" in why and "`" not in why and "1 other(s)" in why
    many = [f"Right{i}.Read.All" for i in range(8)]
    why = dir_reader.refusal({"tid": TENANT, "appid": CLIENT, "roles": [READ, *many, "x`"]}, TENANT, CLIENT)
    assert why.count("Right") == 5 and "4 other(s)" in why       # 3 names cut, 1 never said: all counted


class _Seq:
    """One credential whose tokens follow each other: the first the reader's, the next another tenant's."""

    def __init__(self, *claims):
        self.claims, self.asked = list(claims), 0

    def get_token(self, *scopes):
        self.asked += 1
        c = self.claims.pop(0) if len(self.claims) > 1 else self.claims[0]
        return SimpleNamespace(token=_jwt(c))


def test_every_get_judges_its_token_again_a_second_page_included(tmp_path):
    """Codex's review: the token is judged at each GET, never remembered — a list whose second page would
    go with a token of another tenant stops there, « unreadable », the second page never asked for."""
    good = {"tid": TENANT, "appid": CLIENT, "roles": [READ]}
    fake = _test_graph()
    fake.fics[APP] = [{"id": KEY}]

    class _Two(_Session):
        def get(self, url, headers=None, params=None, timeout=None, allow_redirects=True):
            if url.endswith("/page2"):
                self.calls.append(("/page2", (headers or {}).get("Authorization", "")))
                return _Resp(200, {"value": [{"id": OTHER}]})
            r = super().get(url, headers, params, timeout, allow_redirects)
            r._body = {**r._body, "@odata.nextLink": f"{GRAPH}/page2"}
            return r
    cred = _Seq(good, {**good, "tid": REAL})
    r = dir_reader.TenantReader(TENANT, CLIENT, "/unused.pem", credential=cred, session=_Two(fake))
    with pytest.raises(Unreadable) as exc:
        r.list(f"/applications/{APP}/federatedIdentityCredentials")
    assert "another tenant than the test tenant" in str(exc.value) and cred.asked == 2
    assert [p for p, _ in r._session.calls] == [f"/applications/{APP}/federatedIdentityCredentials"]
    both = dir_reader.TenantReader(TENANT, CLIENT, "/unused.pem", credential=_Seq(good), session=_Two(fake))
    assert both.list(f"/applications/{APP}/federatedIdentityCredentials") == [{"id": KEY}, {"id": OTHER}]


@pytest.mark.parametrize("case", ["another tenant (the real one)", "a write right beside", "a directory role"])
def test_verify_with_a_refused_token_says_unreadable_never_held(real_graph, test_tenant, case):
    """The principal is disabled in the fake directory: a refused token still never reads it « held »."""
    from glorfindel.identity_checks import run_requested
    _card()
    test_tenant.fake.sps[SP]["accountEnabled"] = False
    test_tenant.session.calls.clear()
    _Cert.claims = REFUSED_TOKENS[case][0]
    (out,) = run_requested(real_graph)
    assert out["verdict"] == "unreadable" and REFUSED_TOKENS[case][1] in out["items"][0]["why"]
    assert test_tenant.session.calls == [] and real_graph.calls == []


def test_a_token_that_cannot_be_had_is_unreadable(monkeypatch, tmp_path):
    def broken(self, *scopes):
        raise RuntimeError("AADSTS700027: secret-looking text")
    monkeypatch.setattr(_Cert, "get_token", broken)
    r = dir_reader.reader(_env(tmp_path))
    with pytest.raises(Unreadable) as exc:
        r.get(f"/servicePrincipals/{SP}")
    assert exc.value.kind == "right" and "RuntimeError" in str(exc.value) and "AADSTS" not in str(exc.value)


# ── not configured: nothing read, why said, never the watch's reader ───────────────────────────────

NOT_CONFIGURED = {
    "the client absent": ({dir_reader.CLIENT_ENV: None}, "EREGION_DIR_READER_CLIENT_ID is absent or empty"),
    "the client empty": ({dir_reader.CLIENT_ENV: "  "}, "EREGION_DIR_READER_CLIENT_ID is absent or empty"),
    "the client no id": ({dir_reader.CLIENT_ENV: "reader-app"}, "EREGION_DIR_READER_CLIENT_ID is not an object id"),
    "the test tenant absent": ({TEST_TENANT_ENV: None}, f"{TEST_TENANT_ENV} is absent"),
    "the real tenant empty": ({REAL_TENANT_ENV: ""}, f"{REAL_TENANT_ENV} is empty"),
    "the test tenant no id": ({TEST_TENANT_ENV: "contoso"}, f"{TEST_TENANT_ENV} is not an object id"),
    "the two tenants equal": ({REAL_TENANT_ENV: TENANT.upper()}, "name the same tenant"),
    "no certificate file": ({dir_reader.CERTIFICATE_ENV: "/nowhere/reader.pem"}, "no certificate file"),
}


@pytest.mark.parametrize("case", sorted(NOT_CONFIGURED))
def test_not_configured_it_reads_nothing_and_says_why(tmp_path, monkeypatch, real_graph, case):
    over, why = NOT_CONFIGURED[case]
    r = dir_reader.reader(_env(tmp_path, **over))
    assert isinstance(r, NoGraph) and r is not real_graph and why in r.why
    assert r.why.startswith("the test tenant's reader is not configured: ")
    with pytest.raises(Unreadable):
        r.get(f"/servicePrincipals/{SP}")
    assert _Cert.made == [] and real_graph.calls == []


def test_the_plan_of_a_card_with_the_reader_not_configured_is_marked_not_read(monkeypatch, real_graph):
    monkeypatch.setattr(graph, "test_tenant_reader", lambda: dir_reader.reader({}))
    _, plan = _card()
    assert real_graph.calls == [] and plan["graph"]["read"] is False
    assert "EREGION_DIR_READER_CLIENT_ID is absent or empty" in plan["graph"]["why"]
    first = plan["items"][0]
    assert first["by"] == "human" and first["target"]["id"] == "" and first["check"] is None


# ── read only, in the adapter ─────────────────────────────────────────────────────────────────────

def test_the_reader_writes_nothing():
    src = (ROOT / "glorfindel/providers/azure/dir_reader.py").read_text(encoding="utf-8")
    for verb in (".post(", ".patch(", ".put(", ".delete(", "DefaultAzureCredential("):
        assert verb not in src


@pytest.mark.parametrize("link", [[], False, 0, {}, True, 1])
def test_a_page_whose_next_link_is_no_address_is_a_list_not_read_whole(tmp_path, link):
    """PGN1's rule (#1501, eregion_core/next_link.py), which `GraphReader.list` holds for the test tenant's reader too:
    a federated credential's absence in a first page is never read « gone » when the list may go on."""
    from glorfindel.providers.azure import entra_check
    fake = _test_graph()
    fake.fics[APP] = []

    class _Paged(_Session):
        def get(self, url, headers=None, params=None, timeout=None, allow_redirects=True):
            r = super().get(url, headers, params, timeout, allow_redirects)
            if isinstance(r._body, dict) and "value" in r._body:
                r._body = {**r._body, "@odata.nextLink": link}
            return r
    r = dir_reader.reader(_env(tmp_path))
    r._session = _Paged(fake)
    with pytest.raises(Unreadable) as exc:
        r.list(f"/applications/{APP}/federatedIdentityCredentials")
    assert "not read whole" in str(exc.value)
    out = entra_check.check_item({"kind": "federated_gone", "id": APP, "fic_id": KEY}, r)
    assert out["state"] == "unreadable"


@pytest.mark.parametrize("link", [None, ""])
def test_a_page_whose_next_link_is_absent_null_or_empty_ends_its_list(tmp_path, link):
    fake = _test_graph()
    fake.fics[APP] = [{"id": KEY}]

    class _Last(_Session):
        def get(self, url, headers=None, params=None, timeout=None, allow_redirects=True):
            r = super().get(url, headers, params, timeout, allow_redirects)
            if isinstance(r._body, dict) and "value" in r._body:
                r._body = {**r._body, "@odata.nextLink": link}
            return r
    r = dir_reader.reader(_env(tmp_path))
    r._session = _Last(fake)
    assert r.list(f"/applications/{APP}/federatedIdentityCredentials") == [{"id": KEY}]
