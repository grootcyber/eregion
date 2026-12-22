"""SRX1 (#2148): what a Stratus phase printed is masked before it leaves the sandbox, is shown, or
is put in a failed phase's error.

Stratus logs on its standard output (``pkg/stratus/log``, ``os.Stdout``), each line prefixed by the
time. A detonation that makes a credential logs it that way — at the first real run (21/12), the
shareable link of a Bastion, its user name and its password reached the operator's terminal. The
lines below are that output, with FAKE values. None of the values may appear in the detonator's
response, in what the bridge shows, in a failed phase's error, nor in the run's report. No Azure,
no model, no real binary: fakes throughout.
"""
from __future__ import annotations

import io
import json
import tempfile
from pathlib import Path

import pytest

from annatar.console import AnnatarConsole
from annatar.engines.stratus_output import MASK, last_lines, mask_output
from annatar.executors.stratus_detonator import serve
from annatar.runner.engine import Engine, _warmup_group

from .test_annatar_console import _vm_executor
from .test_annatar_stratus import (DEDICATED_SUB, _executor, _fake_executor, _federate, _scenario,
                                   _serve_once, _session)

# FAKE values only — never a real link, user or password.
FAKE_URL = "https://bst-fake.bastion.example.invalid/api/shareable-url/fake-link-token-0000"
FAKE_USER = "fakeadmin-0000"
FAKE_PASSWORD = "Fake-Pass-0000!x"
VALUES = (FAKE_URL, "fake-link-token-0000", FAKE_USER, FAKE_PASSWORD)

# The detonation's last three lines as Stratus writes them (log.Println, the legacy handler's
# "2006/01/02 15:04:05 " prefix), after a line of its own that says nothing secret.
STRATUS_OUT = (
    "2026/12/21 10:41:07 Detonating attack technique\n"
    f"2026/12/21 10:41:09 Bastion shareable link URL: {FAKE_URL}\n"
    f"2026/12/21 10:41:09 Bastion username: {FAKE_USER}\n"
    f"2026/12/21 10:41:09 Bastion password: {FAKE_PASSWORD}\n"
)


# SUR1 (#2155): the end of the directory technique that backdoors a service principal, as its
# ``detonate`` logs it (``entra-id/persistence/backdoor-application-sp/main.go``: a ``log.Println`` of
# a multi-line text), with FAKE values — tenant, app id, secret and object ids invented.
FAKE_TENANT = "00000000-fa4e-0000-0000-000000000000"
FAKE_APP = "11111111-fa4e-1111-1111-111111111111"
FAKE_SECRET = "Fake~Secret.0000_xyz-QQ"
FAKE_SP_OBJ = "22222222-fa4e-2222-2222-222222222222"
SP_OUT = (
    "2026/12/21 13:00:01 Backdooring Entra ID application 33333333-fa4e-3333-3333-333333333333 by"
    " creating a new credential on the associated service principal\n"
    "2026/12/21 13:00:05 Done! You can now retrieve a Microsoft Graph API access token using the"
    " following command:\n"
    "\n"
    f"TENANT_ID={FAKE_TENANT}\n"
    "curl -X POST https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/token  \\\n"
    "   --header 'Content-Type: application/x-www-form-urlencoded' \\\n"
    f"   --data-urlencode 'client_id={FAKE_APP}' \\\n"
    "   --data-urlencode 'scope=https://graph.microsoft.com/.default' \\\n"
    f"   --data-urlencode 'client_secret={FAKE_SECRET}'  \\\n"
    "   --data-urlencode 'grant_type=client_credentials'\n"
    "\n"
    "Or using the Azure CLI:\n"
    "\n"
    "az login --service-principal --allow-no-subscriptions \\\n"
    f"\t--tenant {FAKE_TENANT} \\\n"
    f"\t--username {FAKE_APP} \\\n"
    f"\t--password {FAKE_SECRET}\n"
    "\n"
    "2026/12/21 13:00:05 Note that the Azure portal does not allow you to see the credentials of a"
    " service principal.\n"
    f"2026/12/21 13:00:05 Use 'az ad sp credential list --id {FAKE_SP_OBJ}' to view it.\n"
)

# SUR1: the end of the FIC techniques (``backdoor-application-fic``, ``backdoor-managed-identity-fic``):
# the token on a line of its own, after ``token:`` and a line that carries the time prefix alone.
FAKE_JWT = "eyJfake0000.eyJfake1111.fakeSignature2222"
FAKE_OIDC = "eyJfakeOidc.eyJfakeOidc.fakeOidcSig"
FIC_OUT = (
    "2026/12/21 13:10:02 Obtained victim application access token via malicious OIDC FIC backdoor\n"
    "2026/12/21 13:10:02 Victim application Microsoft Graph token:\n"
    "2026/12/21 13:10:02 \n"
    f"{FAKE_JWT}\n"
    "2026/12/21 13:10:02 You can now use this token to access Microsoft Graph API as the victim"
    " application:\n"
    "2026/12/21 13:10:02 WARNING: Using this command in your current CLI session will change your"
    " Azure context. You will need to LOG IN AGAIN to clean up this technique.\n"
    "2026/12/21 13:10:02 \n"
    f"az login --service-principal --allow-no-subscriptions --tenant {FAKE_TENANT} --username"
    f' {FAKE_APP} --federated-token "{FAKE_OIDC}"\n'
)


def _no_value(text: str) -> None:
    for value in VALUES:
        assert value not in text, text


def _screen(monkeypatch, *modules: str) -> AnnatarConsole:
    screen = AnnatarConsole(file=io.StringIO(), width=500, record=True, emoji=False)
    for module in modules:
        monkeypatch.setattr(f"{module}.console", screen)
    return screen


# ── The mask itself: pure ────────────────────────────────────────────────────────────────

def test_the_mask_hides_every_value_stratus_logs_and_keeps_each_key():
    masked = mask_output(STRATUS_OUT)
    _no_value(masked)
    assert masked.splitlines() == [
        "2026/12/21 10:41:07 Detonating attack technique",
        f"2026/12/21 10:41:09 Bastion shareable link URL: {MASK}",
        f"2026/12/21 10:41:09 Bastion username: {MASK}",
        f"2026/12/21 10:41:09 Bastion password: {MASK}",
    ]


@pytest.mark.parametrize("line, kept", [
    ("admin_password = fake-0000", "admin_password = "),
    ("adminPassword: fake-0000", "adminPassword: "),
    ('"client_secret": "fake-0000"', '"client_secret": '),
    ("API key: fake-0000", "API key: "),
    ("api_key=fake-0000", "api_key="),
    ("ACCESS_TOKEN=fake-0000", "ACCESS_TOKEN="),
    ("passwd: fake-0000", "passwd: "),
    ("storage access_key = fake-0000", "storage access_key = "),
    ("Bastion shareable-url = fake-0000", "Bastion shareable-url = "),
    # SUR1 (#2155): a passphrase and a credential are keys too
    ("passphrase: fake-0000", "passphrase: "),
    ("ssh_key_passphrase = fake-0000", "ssh_key_passphrase = "),
    ("credential: fake-0000", "credential: "),
    ("client_credential = fake-0000", "client_credential = "),
    ('"Credentials": "fake-0000"', '"Credentials": '),
    # SUR1: the Graph SDK's secretText, and userPWD, in camelCase
    ("secretText: fake-0000", "secretText: "),
    ('"secret_text": "fake-0000"', '"secret_text": '),
    ("userPWD=fake-0000", "userPWD="),
    ("USER_PWD = fake-0000", "USER_PWD = "),
])
def test_a_line_whose_key_says_a_credential_has_its_value_masked(line, kept):
    assert mask_output(line) == kept + MASK


def test_a_shareable_link_url_is_masked_wherever_it_stands():
    said = mask_output(f"open it at {FAKE_URL} within the hour")
    assert said == f"open it at {MASK} within the hour"


@pytest.mark.parametrize("line", [
    "2026/12/21 10:40:00 Warming up the attack technique",
    "Apply complete! Resources: 12 added, 0 changed, 0 destroyed.",
    "Error: creating service principal: unexpected status 403 Authorization_RequestDenied",
    "passwordless: true",
    "password:",
    # SUR1: a type name that ends in Credential is not a key — the error after it stays readable
    "DefaultAzureCredential: failed to acquire a token",
    "2026/12/21 10:40:52 Credentials loaded from the environment",
    # SUR1: the shell's working directory is not a user's password
    "PWD=/home/fakeuser",
    "OLDPWD=/tmp",
    # SUR1, a choice: one camelCase word that ends in Credential is not a key (the Stratus boundary,
    # « Ce qui reste »), like the SDK's type names above
    "clientCredential=fake-0000",
    # SUR1: a sentence where credential(s) is not right before the colon keeps its cause
    "could not create credential on associated service principal: unexpected status 403",
])
def test_the_rest_is_kept_as_it_is(line):
    assert mask_output(line) == line


def test_a_go_error_whose_credential_stands_before_its_colon_loses_its_cause():
    """SUR1: the mask leans to the safe side — the docstring says so."""
    assert mask_output("failed to create credential: unexpected status 403") == (
        f"failed to create credential: {MASK}")


# ── The option form, and the value on the next line (SUR1, #2155) ───────────────────────────

@pytest.mark.parametrize("line, masked", [
    ("--password fake-0000", f"--password {MASK}"),
    ("az login --username fake-user --password fake-0000",
     f"az login --username {MASK} --password {MASK}"),
    ("\t--password\tfake-0000", f"\t--password\t{MASK}"),
    ("\t--username fake-user \\", f"\t--username {MASK} \\"),
    ("--client-secret 'fake 0000' --tenant fake-tenant", f"--client-secret '{MASK}' --tenant fake-tenant"),
    ('--federated-token "fake.jwt.0000" -o none', f'--federated-token "{MASK}" -o none'),
    ("useradd --PASSPHRASE fake-0000 bob", f"useradd --PASSPHRASE {MASK} bob"),
    ("--client_credential fake-0000", f"--client_credential {MASK}"),
], ids=["password", "two", "tab", "continued", "single-quotes", "double-quotes", "upper", "credential"])
def test_a_command_line_option_named_by_a_key_has_its_value_masked(line, masked):
    assert mask_output(line) == masked


@pytest.mark.parametrize("line", [
    "--password",                              # no value
    "\t--password \\",                         # the command goes on on the next line
    "--password-file /etc/fake",               # a key in the middle of the option's name
    "--token-lifetime 3600",
    "--tenant fake-tenant --allow-no-subscriptions",
    "-password fake-0000",                     # one dash: not an option this mask knows
    "--password ''",                           # an empty quoted value: nothing to hide
])
def test_an_option_that_carries_no_secret_value_is_kept(line):
    assert mask_output(line) == line


@pytest.mark.parametrize("text, masked", [
    (f"token:\n{FAKE_JWT}\n", f"token:\n{MASK}\n"),
    (f"2026/12/21 13:10:02 Graph token:\n2026/12/21 13:10:02 \n\n  {FAKE_JWT}  \nnext line\n",
     f"2026/12/21 13:10:02 Graph token:\n2026/12/21 13:10:02 \n\n  {MASK}  \nnext line\n"),
    (f"password =\r\n2026/12/21 13:10:02 {FAKE_PASSWORD}\r\n",
     f"password =\r\n2026/12/21 13:10:02 {MASK}\r\n"),
], ids=["next-line", "skips-blank-and-time-alone", "crlf-time-prefix"])
def test_a_value_alone_on_the_line_after_an_empty_key_is_masked(text, masked):
    assert mask_output(text) == masked


@pytest.mark.parametrize("text", [
    "password:\nthis is a sentence, not a value\nlone\n",       # several words: kept, the wait ends
    "Graph token:\n",                                            # nothing after it
    "token: x\nalone\n",                                         # the key has its value
    "Warming up\nalone\n",                                       # no empty key before
])
def test_a_line_after_an_empty_key_that_is_not_a_value_alone_is_kept(text):
    masked = mask_output(text)
    assert masked.splitlines()[-1] == text.splitlines()[-1]
    assert "\n".join(masked.splitlines()[1:]) == "\n".join(text.splitlines()[1:])


def test_the_backdoored_service_principal_s_secret_survives_nowhere():
    """SUR1 (#2155): the output of ``backdoor-application-sp`` — the secret, in a curl line keyed
    ``client_secret=`` and in an ``az login`` whose ``--password`` takes it after a tab. Neither the
    masked text nor its last three lines (what the bridge shows) carry the secret, nor the
    ``--username`` value. The tenant and the client id are identifiers, not keys: kept."""
    masked = mask_output(SP_OUT)
    assert FAKE_SECRET not in masked
    shown = last_lines(masked)
    assert shown == [f"\t--password {MASK}",
                     "2026/12/21 13:00:05 Note that the Azure portal does not allow you to see the"
                     " credentials of a service principal.",
                     f"2026/12/21 13:00:05 Use 'az ad sp credential list --id {FAKE_SP_OBJ}' to view it."]
    assert f"\t--username {MASK} \\\n" in masked
    assert f"   --data-urlencode 'client_secret={MASK}\n" in masked
    assert f"\t--tenant {FAKE_TENANT} \\\n" in masked                  # an identifier, kept
    assert len(masked.splitlines()) == len(SP_OUT.splitlines())


def test_the_fic_token_survives_nowhere():
    """SUR1: the FIC techniques' token, alone on its line after ``token:``, and the attacker's
    OIDC token after ``--federated-token``."""
    masked = mask_output(FIC_OUT)
    for value in (FAKE_JWT, FAKE_OIDC, FAKE_APP):
        assert value not in masked
        assert value not in "\n".join(last_lines(masked, 10))
    assert masked.splitlines()[3] == MASK
    assert masked.splitlines()[4] == FIC_OUT.splitlines()[4]          # the sentence after: kept


def test_the_warmup_s_resource_group_stays_readable():
    """The engine reads the warmup's group by its ARM path (``_warmup_group``): masking keeps it."""
    group = "stratus-red-team-bsl-abcd"
    out = ("2026/12/21 10:40:00 Warming up the attack technique\n"
           f"2026/12/21 10:40:52 resource_group = /subscriptions/{DEDICATED_SUB}/resourceGroups/{group}\n"
           "2026/12/21 10:40:52 Warmup complete\n")
    assert mask_output(out) == out
    assert _warmup_group(mask_output(out), DEDICATED_SUB) == group


@pytest.mark.parametrize("text, masked", [
    (f"Bastion password: {FAKE_PASSWORD}\rnext", f"Bastion password: {MASK}\rnext"),
    (f"progress 10%\rBastion password: {FAKE_PASSWORD}", f"progress 10%\rBastion password: {MASK}"),
    (f"Bastion password: {FAKE_PASSWORD}\r\nBastion username: {FAKE_USER}\r\n",
     f"Bastion password: {MASK}\r\nBastion username: {MASK}\r\n"),
    (f"a\rtoken={FAKE_PASSWORD}\nb\r\nc", f"a\rtoken={MASK}\nb\r\nc"),
], ids=["cr-after", "cr-before", "crlf", "mixed"])
def test_a_carriage_return_ends_a_line_for_the_mask_and_stays(text, masked):
    """SUR1 (#2155): a line that carries a \\r no longer escapes the mask; every line end — \\n,
    \\r\\n or a lone \\r — is kept where it was, nothing replaced but the values."""
    assert mask_output(text) == masked
    _no_value(mask_output(text))


def test_a_text_without_a_carriage_return_nor_a_secret_is_kept_to_the_byte():
    text = ("2026/12/21 10:40:00 Warming up the attack technique\n"
            "\tApply complete! Resources: 12 added, 0 changed, 0 destroyed.  \n\n"
            "Plan: 3 to add — été, 東京\n"
            f"resource_group = /subscriptions/{DEDICATED_SUB}/resourceGroups/stratus-red-team-bsl-abcd")
    assert mask_output(text) == text
    assert mask_output(text + "\n") == text + "\n"
    assert mask_output("") == ""


def test_a_value_that_is_not_text_is_returned_as_it_is():
    assert mask_output(None) is None
    assert last_lines(None) == []


def test_the_last_lines_are_whole():
    text = "one\n\ntwo   \n  three is a long line that is never cut\nfour\n"
    assert last_lines(text, 3) == ["two", "  three is a long line that is never cut", "four"]
    assert last_lines(text, 0) == []


# ── 1. The detonator: masked before the response, the secret never leaves the sandbox ──────

@pytest.mark.parametrize("out, err", [(STRATUS_OUT, ""), ("", STRATUS_OUT)], ids=["stdout", "stderr"])
def test_the_detonator_answers_with_the_output_masked(out, err):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "request.json").write_text(json.dumps({"id": 1, "phase": "warmup"}),
                                              encoding="utf-8")
        journal: list[str] = []
        serve(d, lambda phase: (out, err, 0), poll=0.0, max_idle_s=0.0, journal=journal.append)
        raw = (Path(d) / "response.json").read_text(encoding="utf-8")
    _no_value(raw)
    _no_value("\n".join(journal))
    resp = json.loads(raw)
    assert resp["rc"] == 0
    assert f"Bastion password: {MASK}" in resp["stdout"] + resp["stderr"]


def test_a_crashed_phase_answers_rc_1_its_error_masked_and_counts_as_played(tmp_path):
    """SUR1 (#2155): the detonator's ``except Exception`` path. A phase whose exception quotes a
    secret: the response says rc=1, its stderr masked; the phase counts as played (a second warmup,
    or a detonate after this failed warmup, is refused); the journal names the type alone."""
    def run_one(phase):
        raise RuntimeError(f"terraform said\nBastion password: {FAKE_PASSWORD}\nopen {FAKE_URL}")

    answers, ran, lines = _serve_once(
        tmp_path, [{"id": 1, "phase": "warmup"}, {"id": 2, "phase": "warmup"},
                   {"id": 3, "phase": "detonate"}], run_one=run_one)
    raw = json.dumps(answers)
    _no_value(raw)
    _no_value("\n".join(lines))
    crashed = answers[0]
    assert crashed["id"] == 1 and crashed["rc"] == 1 and crashed["stdout"] == ""
    assert crashed["stderr"].startswith("detonator: RuntimeError: terraform said")
    assert f"Bastion password: {MASK}" in crashed["stderr"] and f"open {MASK}" in crashed["stderr"]
    assert ran == ["warmup"]                                     # the crashed phase, once
    assert [a["rc"] for a in answers] == [1, 3, 3]
    assert answers[1]["stderr"].endswith("already played in this run")
    assert answers[2]["stderr"].endswith("detonate only after a warmup that passed")
    assert lines[0] == 'T detonator request=1 phase="warmup" rc=1 crashed: RuntimeError'


# ── 2. The bridge: masked again before it shows, its last lines whole ──────────────────────

def test_the_bridge_shows_the_last_lines_masked_and_whole(tmp_path, monkeypatch):
    _federate(monkeypatch)
    screen = _screen(monkeypatch, "annatar.executors.stratus_host")
    ex = _executor(tmp_path, session=_session(tmp_path), detonate=lambda name: (STRATUS_OUT, "", 0))
    answered = ex.detonate()
    ex.close()
    text = screen.export_text()
    _no_value(text)
    _no_value(answered)
    shown = [line.strip() for line in text.splitlines()]
    # the last three lines, each whole — never the last 200 characters cut in the middle of one
    assert shown[-3:] == [f"2026/12/21 10:41:09 Bastion shareable link URL: {MASK}",
                          f"2026/12/21 10:41:09 Bastion username: {MASK}",
                          f"2026/12/21 10:41:09 Bastion password: {MASK}"]
    assert "Detonating attack technique" not in text


# ── 3. A failed phase: its error, then the run's report, carry no value ────────────────────

def test_a_failed_phase_says_no_value_in_its_error(tmp_path, monkeypatch):
    _federate(monkeypatch)
    ex = _executor(tmp_path, session=_session(tmp_path), detonate=lambda name: (STRATUS_OUT, "", 1))
    with pytest.raises(RuntimeError) as raised:
        ex.detonate()
    ex.close()
    message = str(raised.value)
    _no_value(message)
    assert message.endswith(f"Bastion password: {MASK}")


def test_a_failed_phase_masks_before_it_cuts(tmp_path, monkeypatch):
    """A value longer than the 600 characters kept: cut first, the key would be gone and the value
    shown. Masked first, nothing of it remains."""
    _federate(monkeypatch)
    long_value = "fake" * 300
    out = f"2026/12/21 10:41:09 Bastion password: {long_value}\n"
    ex = _executor(tmp_path, session=_session(tmp_path), detonate=lambda name: (out, "", 1))
    with pytest.raises(RuntimeError) as raised:
        ex.detonate()
    ex.close()
    assert "fakefake" not in str(raised.value)
    assert str(raised.value).endswith(f"Bastion password: {MASK}")


def test_a_failed_detonation_puts_no_value_on_screen_nor_in_the_report(tmp_path, monkeypatch):
    _federate(monkeypatch)
    monkeypatch.chdir(tmp_path)
    screen = _screen(monkeypatch, "annatar.runner.engine", "annatar.executors.stratus_host")
    fake, resolved, calls = _fake_executor(tmp_path)
    real = _executor(tmp_path, session=_session(tmp_path),
                     detonate=lambda name: (STRATUS_OUT, "", 1))

    def detonate():
        calls.append("detonate")
        return real.detonate()

    fake.detonate = detonate
    with pytest.raises(RuntimeError) as raised:
        Engine()._run_stratus_cycle(_scenario(), fake, "20260101T000050Z", resolved)
    real.close()
    _no_value(str(raised.value))
    _no_value(screen.export_text())
    reports = list((tmp_path / "runs").rglob("*.json"))
    assert reports, "the run's report was written"
    for report in reports:
        _no_value(report.read_text(encoding="utf-8"))


# ── 4. A target VM's Run Command answer: masked on screen, kept for the run (SUR1, #2155) ─────

def test_what_a_vm_answers_is_shown_masked_and_returned_as_it_is(monkeypatch):
    screen = _screen(monkeypatch, "annatar.executors.azure_vm")
    answer = f"[stdout]\nuser created\nadmin username: {FAKE_USER}\nadmin password: {FAKE_PASSWORD}\n"
    assert _vm_executor(answer)._run_shell("true", "probe") == answer   # the run reads it whole
    text = screen.export_text()
    _no_value(text)
    assert f"admin password: {MASK}" in text


def test_a_failed_integrity_check_shows_the_vm_s_output_masked(monkeypatch):
    """SUR1 (#2155): ``verify_restore_integrity`` shows the whole output of a failed check, masked
    first; the check itself reads it whole."""
    screen = _screen(monkeypatch, "annatar.executors.azure_vm")
    answer = f"INTEGRITY_FAIL: 2 files differ\nadmin password: {FAKE_PASSWORD}\n"
    ex = _vm_executor(answer)
    seen = []
    monkeypatch.setattr(ex, "run_script", lambda path: seen.append(path) or answer)
    assert ex.verify_restore_integrity() is False
    text = screen.export_text()
    _no_value(text)
    assert f"admin password: {MASK}" in text and "INTEGRITY_FAIL: 2 files differ" in text


def test_what_a_vm_answers_is_masked_before_it_is_cut(monkeypatch):
    """Only the last 200 characters are shown: cut first, the key would be gone and the end of the
    value shown. Masked first, nothing of it remains."""
    screen = _screen(monkeypatch, "annatar.executors.azure_vm")
    _vm_executor(f"admin password: {'fake' * 100}\n")._run_shell("true", "probe")
    text = screen.export_text()
    assert "fakefake" not in text
    assert f"admin password: {MASK}" in text
