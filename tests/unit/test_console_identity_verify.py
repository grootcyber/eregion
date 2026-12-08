"""VRF1 (#1894; Jonathan's decision, relayed by Driver on 08/12): the 🔎 Verify of an identity card's plan says what it
reads and what its answer means — a reading of Entra, never a verdict (the card is judged by its answers).

- Its bubble, as the lift's: the watch reads Entra again, read only; is the plan below applied; nothing changed,
  nothing judged.
- Under each answer, and in its toast, a line of meaning: « held », the plan is applied; « NOT held », not yet —
  the expected answer on a credential the operator keeps, legitimate; « unreadable », it cannot tell.
- An « unreadable » for want of a reader of the card's tenant says so in plain words, ahead of the variables its
  reason names.

Run as it is (tests/unit/js_engine.py): the page's own `_identityPlan` and `verifyIdentity`, on cards the watch
wrote and answers the watch gave — its reader chosen by the card's tenant (`identity_checks.card_reader`), never a
result typed by the test (A0). The watch's words for a missing reader are its own: reworded there, this test fails.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import pytest

from glorfindel.providers.azure import entra, graph
from tests.unit import js_engine
from tests.unit.fake_graph import FakeGraph

pytest.importorskip("fastapi")

JS = (Path(__file__).resolve().parents[2] / "eregion_console/static/glorfindel.js").read_text(encoding="utf-8")
VM = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm1"
APP = "00000000-0000-0000-0000-0000000000c1"
KEY = "00000000-0000-0000-0000-000000000001"

_PAGE = js_engine.take(JS, "_attr", "_on", "_CHECK_WORDS", "_CHECK_COLORS", "_CHECK_MEANS", "_NO_READER", "_VERIFY_TIP",
                       "_checkMeaning", "_planLine", "_planItem", "_planCheck", "_identityPlan", "_IDQ_COLORS",
                       "_identityRequest", "_identityQueue")

NOT_HELD = "the plan below is not applied yet — expected if this identity is legitimate and kept"
CANNOT_TELL = "cannot tell whether the plan below is applied"
NO_READER = (CANNOT_TELL + ": the watch is not connected to this card's tenant yet (no reader of its Graph), "
             "so it cannot answer")


@pytest.fixture(autouse=True)
def _no_reader_of_the_test_tenant(monkeypatch):
    """The watch's reader of the test tenant not configured (`dir_reader.declared`): none of its variables, and its
    own reader — the suite's stand-in (conftest) put back: its words are the ones the console must recognise. Not
    configured, it reads nothing (`NoGraph`)."""
    from glorfindel.providers.azure import dir_reader
    for name in ("EREGION_DIR_READER_CLIENT_ID", "EREGION_DIR_READER_CERTIFICATE", "EREGION_IDENTITY_TENANT_ID",
                 "EREGION_TENANT_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(graph, "test_tenant_reader", dir_reader.reader)


def _directory():
    """The watch's own tenant: the application, its credential still there."""
    g = FakeGraph()
    g.apps[APP] = {"id": APP, "appId": APP, "passwordCredentials": [{"keyId": KEY}], "keyCredentials": []}
    return g


def _card(monkeypatch, reader, tenant: str = "") -> dict:
    """An identity card, as the watch writes it — `decide`, then `escalate_to_human` —, of `tenant` ("" the watch's)."""
    from glorfindel import agent, escalations
    monkeypatch.setattr(graph, "default_reader", lambda: reader)
    row = entra.prepare_rows([{
        "TimeGenerated": "2026-11-05T10:00:00Z", "EntraKind": "credential", "Result": "success",
        "EntraOperation": "Update application", "CorrelationId": "c-1", "ActorName": "someone",
        "ActorId": "00000000-0000-0000-0000-0000000000b1", "TargetName": "app-target", "TargetId": APP,
        "TargetType": "Application", "CredentialAdded": f"[KeyIdentifier={KEY},KeyType=Password]"}], set())[0]
    context = {"plane": "identity", "attribution": "unattributed", **({"tenant": tenant} if tenant else {})}
    sig = {"signal_id": "s-1", "resource_id": VM, "severity": "high", "ttp": "T1098.001", "context": context,
           "raw_signal": {"detection_source": "azure_entra", "first_result_row": row}}
    agent.escalate_to_human(agent._identity_decision({"signal": sig, "dry_run": False, "outcome": None}))
    (card,) = escalations.pending()
    return card


def _verified(monkeypatch, reader, tenant: str = "") -> tuple[dict, dict]:
    """The card before Verify, and after: asked from the console, answered by the watch on `reader` (its own)."""
    from glorfindel import escalations
    from glorfindel.identity_checks import run_requested
    from tests.unit.console_client import console
    before = _card(monkeypatch, reader, tenant)
    assert console().post(f"/api/identity/verify/{before['id']}", json={}).json()["ok"] is True
    (out,) = run_requested(reader)
    (after,) = escalations.pending()
    assert after["identity_checks"][-1]["verdict"] == out["verdict"]
    return before, after


def _rendered(card: dict) -> str:
    return js_engine.run(_PAGE + f"emit(_identityPlan({json.dumps(card)}));")


def _meaning(page: str) -> str:
    """The line of meaning under the last answer (the newest is shown first)."""
    return html.unescape(re.search(r'<div class="vrf-means"[^>]*>([^<]*)</div>', page).group(1))


def test_verify_says_in_its_bubble_what_it_reads_and_that_it_judges_nothing(monkeypatch):
    """M6032: the button without its bubble."""
    page = _rendered(_card(monkeypatch, _directory()))
    tip = re.search(r'<button[^>]*data-on-click="verifyIdentity"[^>]*?(?: title="([^"]*)")?>🔎 Verify</button>', page)
    assert tip, page
    assert html.unescape(tip.group(1) or "") == ("The watch reads Entra again (read only): is the plan below applied? "
                                                 "Nothing changed, nothing judged — the verdict stays with the card's answers")


@pytest.mark.parametrize("case", ["not_held", "held", "unreadable"])
def test_each_answer_says_under_it_what_it_means(monkeypatch, case):
    """M6033: « NOT held » said without its meaning — read as an alarm on a credential the operator keeps."""
    reader = _directory()
    if case == "held":
        reader.apps[APP]["passwordCredentials"] = []          # the human's gesture
    elif case == "unreadable":
        reader.fail = "right"                                 # a right missing on Graph: not a missing reader
    _, card = _verified(monkeypatch, reader)
    assert card["identity_checks"][-1]["verdict"] == case
    assert _meaning(_rendered(card)) == {"not_held": NOT_HELD, "held": "the plan below is applied",
                                         "unreadable": CANNOT_TELL}[case]


@pytest.mark.parametrize("tenant", ["dir_tenant", "elsewhere"])
def test_an_unreadable_for_want_of_a_reader_of_its_tenant_says_so_in_plain_words(monkeypatch, tenant):
    """M6034: the watch's words for a missing reader no longer recognised — only the variables it names are left.
    The test tenant's reader not configured, or a tenant the watch has no reader of: the watch's reason, as it
    writes it, still under the plain sentence."""
    _, card = _verified(monkeypatch, _directory(), tenant)
    check = card["identity_checks"][-1]
    assert check["verdict"] == "unreadable"
    page = _rendered(card)
    assert _meaning(page) == NO_READER
    said = {"dir_tenant": "EREGION_DIR_READER_CLIENT_ID is absent or empty",
            "elsewhere": "Graph of the card&#39;s tenant (elsewhere) not read"}[tenant]
    assert said in page                                        # the reason, as the watch said it, kept


def test_the_toast_says_the_answer_and_what_it_means(monkeypatch):
    """M6035: the toast without its meaning — « Verify: NOT held » alone."""
    before, after = _verified(monkeypatch, _directory())
    # In a scope of its own, the page's verifyIdentity among the harness's stubs (a browser's `document` stays its own).
    harness = _PAGE + f"""(function () {{
const toasts = [], _escById = {{ [{json.dumps(before['id'])}]: {json.dumps(before)} }};
const _asked = async () => ({{ ok: true }}), _seg = s => s, _cardTile = () => null, showEscModal = () => null;
const refreshState = async () => {{ _escById[{json.dumps(after['id'])}] = {json.dumps(after)}; }};
const toast = m => toasts.push(m), setTimeout = f => f();
const document = {{ getElementById: () => ({{ classList: {{ contains: () => false }} }}) }};
""" + js_engine.take(JS, "verifyIdentity") + f"""
verifyIdentity({json.dumps(before['id'])}).then(() => emit(JSON.stringify(toasts)));
}})();
"""
    toasts = json.loads(js_engine.run(harness))
    assert toasts[-1] == "Verify: NOT held — " + NOT_HELD
