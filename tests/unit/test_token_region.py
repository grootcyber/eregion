"""CERT2 (#1531; docs/design/reponse-identite.md §9.16): where the first token of Eregion's own principals is
asked for — the public cloud's central service, never a regional one.

azure-identity 1.26 hands MSAL `azure_region=<what it read of AZURE_REGIONAL_AUTHORITY_NAME at construction>`,
None when the variable is absent; MSAL 1.39 then reads `MSAL_FORCE_REGION` itself, at its first token, and
asks `<region>.login.microsoft.com`. The only switch that turns this off is `azure_region=False` (« the user opts
out of ESTS-R »), which azure-identity does not expose: `authority.central_only` sets it on the credential
built. Here, the four paths — the restore executor by certificate and by secret, the identity executor, the
test tenant's reader — build the SDK's own classes (no name of them replaced) with a throwaway certificate,
and ask for their first token through an HTTP transport in memory (no socket): the request goes to
`login.microsoftonline.com`, with `MSAL_FORCE_REGION` set before the credential is built or after it, and
`REGION_NAME` set so that no region is detected through IMDS. Should a version of azure-identity rename what it
hands MSAL, the request goes regional again and these tests fail — never a silent success.

No Azure, no Graph, no model, no network: the transport answers in memory, every id a placeholder.
Mutants M9390–M9395 (scripts/mutants/CERT2.py).
"""
from __future__ import annotations

import base64
import datetime
import io
import json
import os
from urllib.parse import urlsplit

import pytest
import requests
import urllib3

from eregion_core.identity_tenant import REAL_TENANT_ENV, TEST_TENANT_ENV
from glorfindel.providers.azure import authority, connector, dir_reader
from glorfindel.providers.azure import identity_contract as ic
from glorfindel.providers.azure.graph import Unreadable

TENANT = "00000000-0000-0000-0000-00000000c201"      # placeholders, never real ids
REAL = "00000000-0000-0000-0000-00000000c202"
CLIENT = "00000000-0000-0000-0000-00000000c203"
SUB = "00000000-0000-0000-0000-00000000c204"
CENTRAL = "login.microsoftonline.com"
FORCE = "MSAL_FORCE_REGION"                   # read by MSAL itself, at its first token
REGIONAL = "AZURE_REGIONAL_AUTHORITY_NAME"    # read by azure-identity, as it builds the credential
ARM_SCOPE = "https://management.azure.com/.default"


def _jwt(claims: dict) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64(claims)}.sig"


def _throwaway(path) -> str:
    """A self-signed certificate and its key, drawn here: never a real one."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "cert2.example.invalid")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=1))
            .sign(key, hashes.SHA256()))
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()) + cert.public_bytes(serialization.Encoding.PEM))
    return str(path)


class Wire:
    """The HTTP transport in memory, under azure-core's requests session: every request recorded, answered
    as Entra's metadata and token service would — wherever it is sent, so the destination is the SDK's."""

    def __init__(self, token_endpoint: str | None = None):
        self.sent: list[tuple[str, str]] = []
        self.token_endpoint = token_endpoint      # the metadata's `token_endpoint`, altered when given

    def send(self, adapter, request, **kw):
        url = urlsplit(request.url)
        self.sent.append((request.method, f"{url.scheme}://{url.netloc}{url.path}"))
        base = f"https://{url.netloc}/{TENANT}"
        if url.netloc.startswith("169.254."):
            raise AssertionError("IMDS reached: REGION_NAME should have spared it")
        if "openid-configuration" in url.path:
            body = {"authorization_endpoint": f"{base}/oauth2/v2.0/authorize",
                    "token_endpoint": self.token_endpoint or f"{base}/oauth2/v2.0/token",
                    "device_authorization_endpoint": f"{base}/oauth2/v2.0/devicecode",
                    "issuer": f"https://{url.netloc}/{TENANT}/v2.0"}
        elif "/discovery/instance" in url.path:
            body = {"tenant_discovery_endpoint": f"{base}/v2.0/.well-known/openid-configuration",
                    "api-version": "1.1", "metadata": []}
        elif request.method == "POST":        # every POST answered as a token, wherever it goes: all counted
            body = {"token_type": "Bearer", "expires_in": 3600, "ext_expires_in": 3600,
                    "access_token": _jwt({"tid": TENANT, "appid": CLIENT, "ver": "1.0",
                                          "roles": [dir_reader.READ_RIGHT], "wids": []})}
        else:
            raise AssertionError(f"an unexpected request: {request.method} {request.url}")
        content = json.dumps(body).encode()
        raw = urllib3.HTTPResponse(body=io.BytesIO(content), status=200, preload_content=False,
                                   headers={"Content-Type": "application/json"})
        response = requests.adapters.HTTPAdapter.build_response(adapter, request, raw)
        response._content = content
        return response

    def token_hosts(self) -> set[str]:
        """The hosts of every POST of acquisition — not only those whose path ends in `/token` (XR-CERT2b)."""
        return {urlsplit(u).netloc for m, u in self.sent if m == "POST"}

    def discovery_hosts(self) -> set[str]:
        """The hosts the metadata are asked of: every GET."""
        return {urlsplit(u).netloc for m, u in self.sent if m == "GET"}


@pytest.fixture()
def wire(monkeypatch):
    """No socket: every HTTP request of the SDK answered in memory; IMDS never reached (REGION_NAME)."""
    import socket
    w = Wire()

    def offline(*a, **k):
        raise AssertionError("the network was reached")
    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", lambda adapter, request, **kw: w.send(adapter, request, **kw))
    for name in (REGIONAL, FORCE, "AZURE_AUTHORITY_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("REGION_NAME", "westus")
    return w



# Each path: what it is given, then its first token asked for — the credential built inside, as in the
# executor and in the watch. A refusal raises (RegionalRefused for the executors, Unreadable for the reader).

def _restore_cert(tmp_path):
    env = {"AZURE_TENANT_ID": TENANT, "AZURE_CLIENT_ID": CLIENT,
           "AZURE_CLIENT_CERTIFICATE_PATH": _throwaway(tmp_path / "restore.pem")}
    return lambda: connector.explicit_credential(env).get_token(ARM_SCOPE).token


def _restore_secret(tmp_path):
    env = {"AZURE_TENANT_ID": TENANT, "AZURE_CLIENT_ID": CLIENT, "AZURE_CLIENT_SECRET": "placeholder"}
    return lambda: connector.explicit_credential(env).get_token(ARM_SCOPE).token


def _identity(tmp_path):
    env = {ic.TENANT_ENV: TENANT, ic.REAL_TENANT_ENV: REAL, ic.SUBSCRIPTION_ENV: SUB, ic.GROUP_ENV: "rg-placeholder",
           ic.CLIENT_ENV: CLIENT, ic.CERTIFICATE_ENV: _throwaway(tmp_path / "identity.pem")}
    return lambda: ic.executor_credential(env).get_token("https://graph.microsoft.com/.default").token


def _reader(tmp_path):
    env = {TEST_TENANT_ENV: TENANT, REAL_TENANT_ENV: REAL, dir_reader.CLIENT_ENV: CLIENT,
           dir_reader.CERTIFICATE_ENV: _throwaway(tmp_path / "reader.pem")}
    r = dir_reader.reader(env)
    assert isinstance(r, dir_reader.TenantReader)
    return r._token          # its credential built at its first token, its claims judged


PATHS = {"restore-certificate": _restore_cert, "restore-secret": _restore_secret,
         "identity-executor": _identity, "test-tenant-reader": _reader}


@pytest.mark.parametrize("path", sorted(PATHS))
def test_without_any_regional_setting_the_token_is_asked_of_the_central_service(wire, tmp_path, path):
    token = PATHS[path](tmp_path)()
    assert token and wire.token_hosts() == {CENTRAL} and wire.discovery_hosts() == {CENTRAL}, wire.sent


@pytest.mark.parametrize("path", sorted(PATHS))
def test_the_token_s_post_goes_where_the_metadata_asked_of_the_central_authority_say(wire, tmp_path, path):
    """What CERT2 guarantees, and what it does not (XR-CERT2b, docs/design/reponse-identite.md §9.16): the
    metadata are asked of `login.microsoftonline.com`, pinned, the region off — but MSAL sends the token's POST
    to the `token_endpoint` those metadata give. Metadata altered (here, in memory) send it elsewhere: that
    takes a TLS to login.microsoftonline.com broken, outside the threat model; no guard in the transport. Should
    a guard come, this test fails and the doc changes with it."""
    wire.token_endpoint = f"https://alternate.example.invalid/{TENANT}/oauth2/v2.0/issue"
    assert PATHS[path](tmp_path)()
    assert wire.discovery_hosts() == {CENTRAL}
    assert wire.token_hosts() == {"alternate.example.invalid"}, wire.sent


@pytest.mark.parametrize("path", sorted(PATHS))
def test_msal_force_region_set_at_the_first_token_never_sends_it_to_a_region(wire, monkeypatch, tmp_path, path):
    """M9390, M9394: MSAL reads MSAL_FORCE_REGION as it builds its application, at the first token — after
    every guard of ours and after the credential is built. Set then, the request still goes to the central
    service: the region is turned off on the credential (`azure_region=False`). Without it, the request goes
    to `westus.login.microsoft.com` (measured on this branch before the fix)."""
    import msal
    built = msal.ConfidentialClientApplication.__init__

    def late(app, *a, **k):
        monkeypatch.setenv(FORCE, "westus")
        built(app, *a, **k)
    monkeypatch.setattr(msal.ConfidentialClientApplication, "__init__", late)
    token = PATHS[path](tmp_path)()
    assert os.environ[FORCE] == "westus"
    assert token and wire.token_hosts() == {CENTRAL} and wire.discovery_hosts() == {CENTRAL}, wire.sent


@pytest.mark.parametrize("path", sorted(PATHS))
def test_azure_regional_authority_name_set_after_the_guard_never_sends_the_token_to_a_region(
        wire, monkeypatch, tmp_path, path):
    """M9390, M9394: azure-identity reads AZURE_REGIONAL_AUTHORITY_NAME as it builds the credential, after our
    guard (another thread may set it in between). Read there, it changes nothing: the region is turned off on
    the credential built, before its first token."""
    from azure.identity._internal.msal_credentials import MsalCredential
    built = MsalCredential.__init__

    def late(cred, *a, **k):
        monkeypatch.setenv(REGIONAL, "westus")
        built(cred, *a, **k)
    monkeypatch.setattr(MsalCredential, "__init__", late)
    token = PATHS[path](tmp_path)()
    assert os.environ[REGIONAL] == "westus"
    assert token and wire.token_hosts() == {CENTRAL} and wire.discovery_hosts() == {CENTRAL}, wire.sent


@pytest.mark.parametrize("path", sorted(PATHS))
@pytest.mark.parametrize("name", [REGIONAL, FORCE])
@pytest.mark.parametrize("value", ["westus", "tryautodetect", ""])
def test_a_regional_setting_present_even_empty_is_refused_by_its_name_and_no_request_is_sent(
        wire, monkeypatch, tmp_path, path, name, value):
    """M9391, M9392: either variable present in the process before the credential — an empty value too
    (MSAL would refuse '' only at the first token, as « Invalid azure_region », the variable unnamed) —:
    refused, the variable named, its value never, and no request sent at all."""
    first_token = PATHS[path](tmp_path)
    monkeypatch.setenv(name, value)
    with pytest.raises((authority.RegionalRefused, Unreadable)) as exc:
        first_token()
    said = str(exc.value)
    assert name in said and "refused" in said and (not value or value not in said)
    if path == "test-tenant-reader":
        assert exc.value.kind == "right"
    assert wire.sent == []


@pytest.mark.parametrize("name", [REGIONAL, FORCE])
@pytest.mark.parametrize("value", ["", "westus"])
def test_the_reader_judges_the_environment_it_is_given_not_only_the_process(wire, tmp_path, name, value):
    """M9412, M9413 (XR-CERT2b): `reader(env)` reads its declaration in `env`; its guard reads `env` too — a
    regional setting there, empty or not, the process clean: refused by its name, `kind="right"`, no request."""
    env = {TEST_TENANT_ENV: TENANT, REAL_TENANT_ENV: REAL, dir_reader.CLIENT_ENV: CLIENT,
           dir_reader.CERTIFICATE_ENV: _throwaway(tmp_path / "reader.pem"), name: value}
    assert name not in os.environ
    r = dir_reader.reader(env)
    assert isinstance(r, dir_reader.TenantReader)
    with pytest.raises(Unreadable) as exc:
        r._token()
    assert exc.value.kind == "right" and name in str(exc.value) and (not value or value not in str(exc.value))
    assert wire.sent == []


def test_both_present_both_named_and_the_environment_given_read_too():
    why = authority.regional_refusal({REGIONAL: "westus", FORCE: ""})
    assert REGIONAL in why and FORCE in why and "westus" not in why
    assert authority.regional_names({}) == [] and authority.regional_refusal({}) == ""


class _Renamed:
    """A credential of a future azure-identity: what it hands MSAL no longer under that name."""
    closed = False

    def __init__(self, **attrs):
        self.__dict__.update(attrs)

    def close(self):
        self.closed = True


@pytest.mark.parametrize("attrs", [{"_client_applications": {}, "_cae_client_applications": {}},
                                   {"_regional_authority": None, "_client_applications": {"t": object()},
                                    "_cae_client_applications": {}},
                                   {"_regional_authority": None, "_client_applications": {},
                                    "_cae_client_applications": {"t": object()}},
                                   {"_regional_authority": None, "_client_applications": {}},
                                   {"_regional_authority": None}])
def test_the_region_that_cannot_be_turned_off_refuses_the_credential_never_silently(attrs):
    """M9395: azure-identity no longer holds `_regional_authority`, or has already built its MSAL application
    (the region read): the credential refused and closed — never published with the region left to MSAL."""
    cred = _Renamed(**attrs)
    with pytest.raises(authority.RegionalRefused, match="cannot be turned off"):
        authority.central_only(cred, "a credential")
    assert cred.closed and getattr(cred, "_regional_authority", None) is not False


def test_a_credential_whose_only_application_built_is_cae_s_is_refused(wire, monkeypatch):
    """M9411 (XR-CERT2b): the SDK's own credential, its first token asked for with CAE under MSAL_FORCE_REGION —
    its application built (regional) in `_cae_client_applications`, `_client_applications` still empty. Turning
    its attribute off would not reach that application, cached: refused and closed, never published."""
    from azure.identity import ClientSecretCredential
    monkeypatch.setenv(FORCE, "westus")
    cred = ClientSecretCredential(TENANT, CLIENT, "placeholder", authority=authority.AUTHORITY)
    cred.get_token_info(ARM_SCOPE, options={"enable_cae": True})
    assert cred._client_applications == {} and cred._cae_client_applications
    closed = []
    monkeypatch.setattr(cred, "close", lambda: closed.append(True))
    with pytest.raises(authority.RegionalRefused, match="cannot be turned off"):
        authority.central_only(cred, "a credential")
    assert closed and cred._regional_authority is not False


def test_the_region_is_turned_off_on_the_sdk_s_own_credential(tmp_path):
    from azure.identity import CertificateCredential
    cred = CertificateCredential(TENANT, CLIENT, authority=authority.AUTHORITY,
                                 certificate_path=_throwaway(tmp_path / "c.pem"))
    assert authority.central_only(cred) is cred and cred._regional_authority is False
    cred.close()
