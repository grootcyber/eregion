"""ISO10a (R-A11, #1691): the session drain says what it sees, and what it does not.

The drain runs `ss -K` through Run Command: it sees the host's network namespace and TCP alone — a session
in a container, in a kernel tunnel or over UDP is neither cut nor counted. Until ISO10a its outcome said
`{"status": "drained"}` and the texts « sessions cut »: affirmed, wider than what it saw. Now the outcome
of a drain that ran `ss` carries its reach (`scope`, `not_seen`), and every text that said the sessions cut
says « host TCP sessions cut; containers, kernel tunnels and UDP not seen ». The drain runs the same.

On the in-memory Azure (tests/unit/fake_azure.py): no cloud call. Every assertion reads what is said (the
outcome, the closure, the dossier, the console's view, the bot's card), never a marker of the code (A0).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from glorfindel import config, readiness
from glorfindel.actions import AzureConnector
from glorfindel.providers.azure import run_command

from .fake_azure import FakeAzure, vm_id

WEB = vm_id("rg-app1", "web")
SCOPE = {"scope": "host TCP", "not_seen": ["containers", "kernel tunnels", "UDP"]}
CUT = "host TCP sessions cut; containers, kernel tunnels and UDP not seen"


@pytest.fixture(autouse=True)
def no_drain_followed():
    run_command._FOLLOWED.clear()
    yield
    run_command._FOLLOWED.clear()


@pytest.fixture
def azure(tmp_path, monkeypatch):
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text("isolation:\n  quarantine_nsg: false\n")
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [cfg])
    f = FakeAzure()
    subnet = f.add_subnet("rg-net", "vnet-hub", "app", None)
    nsg = f.add_nsg("rg-app1", "nsg-web")
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic", "ips": ["10.0.0.4"],
                                 "subnet": subnet, "nsg": nsg}])
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute = f.network, f.compute
    c._subscription_id = "s"
    c.recent_changes = lambda *a, **k: []
    readiness.record_assessment(readiness._verdict("web", []), WEB)
    return f, c


def _output(text: str):
    return SimpleNamespace(value=[SimpleNamespace(message=f"Enable succeeded:\n[stdout]\n{text}\n[stderr]\n")])


def test_a_drain_that_ran_says_its_reach_cut_or_left():
    assert run_command.drain_outcome(_output("glorfindel-drain-remaining=0")) == {"status": "drained", **SCOPE}
    left = run_command.drain_outcome(_output("glorfindel-drain-remaining=2"))
    assert left["status"] == "partial" and left["remaining"] == 2 and left["scope"] == "host TCP"
    assert left["not_seen"] == SCOPE["not_seen"]


def test_a_drain_that_saw_nothing_claims_no_reach():
    for text in ("glorfindel-drain-remaining=error", "nothing printed"):
        out = run_command.drain_outcome(_output(text))
        assert out["status"] == "failed" and "scope" not in out and "not_seen" not in out


def test_the_isolation_s_outcome_carries_its_drain_s_reach(azure):
    f, c = azure
    out = c.isolate_vm(WEB)
    assert out["drain"] == {"status": "drained", **SCOPE}


def test_a_drain_pending_and_followed_says_its_reach(azure):
    f, c = azure
    f.hold_run_commands = True
    out = c.isolate_vm(WEB)
    assert out["drain"]["status"] == "pending" and out["drain"]["not_seen"] == SCOPE["not_seen"]
    followed = c.follow_drain(WEB)
    assert followed["status"] == "pending" and followed["scope"] == "host TCP"
    f.end_run_commands()
    assert {k: v for k, v in c.follow_drain(WEB).items() if k != "after_s"} == {"status": "drained", **SCOPE}


def test_the_pending_card_closes_with_the_reach():
    from glorfindel import drain_watch
    report: list[dict] = []
    drain_watch._say_ended("web", WEB, {"status": "drained", "after_s": 12, **SCOPE}, report)
    assert report[-1]["detail"] == f"Cut done on Azure in 12 s: {CUT}; isolation checked."


def test_the_dossier_says_the_reach():
    from glorfindel import dossier, dossier_local
    f = dossier_local._drain({"signal": {"resource_id": WEB}, "outcome": {"drain": {"status": "drained"}}},
                             dossier.ISOLATION, "2026-12-05T09:00:00+00:00")
    assert f["etat"] == "lu" and f["dit"] == f"drain done: {CUT}"


@pytest.mark.parametrize("drain, etat, dit", [
    ({"status": "unavailable", "reason": "no session cut on AWS"}, "lu",
     "no session cut: unavailable (no session cut on AWS)"),
    ({"status": "dry_run"}, "sans_objet", "no session cut: dry_run"),
    ({"status": "skipped"}, "illisible", "drain unknown"),
])
def test_the_dossier_says_the_cut_only_of_a_drain_that_cut(drain, etat, dit):
    """No drain on the provider (AWS), a dry run, a status it does not know: never « drain done », never a
    cut it did not make (review r1)."""
    from glorfindel import dossier, dossier_local
    f = dossier_local._drain({"signal": {"resource_id": WEB}, "outcome": {"drain": drain}},
                             dossier.ISOLATION, "2026-12-05T09:00:00+00:00")
    assert (f["etat"], f["dit"]) == (etat, dit)
    assert "cut;" not in f["dit"] and "drain done" not in f["dit"]


def test_the_bot_s_card_says_the_cut_was_host_tcp():
    pytest.importorskip("discord")
    from glorfindel import bot
    fields = dict((n, v) for n, v, _ in bot._executed_fields(
        {"mode": "non_disruptive", "verification": {"verified": True, "method": "nsg", "drain": "drained"}},
        "isolate_vm"))
    # ISO10c: the label, then its status — « host TCP cut: <status> », the console's chip the same.
    assert "host TCP cut: drained" in fields["Check"] and "session cut" not in fields["Check"]
