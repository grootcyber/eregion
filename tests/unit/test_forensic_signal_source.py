"""ISO10a (R-A10, #1691): a source of the signal that is a declared forensic source, said at the isolation.

The isolation lets the declared forensic sources in (`isolation.forensic_sources` on `forensic_ports`), and
its drain spares their sessions to those ports. Until ISO10a nothing compared the signal's addresses to them:
an incident that came from a forensic source was said isolated and verified without reserve. Now the
isolation's outcome (`forensic_signal_sources`, `forensic_note`), the watch's journal, the card « executed »
and the announcement say it — and nothing else changes: the same rules on Azure, the same drain. A forensic
source that cannot be read counts as « perhaps ».

The cycles go through the real graph, on the in-memory Azure (tests/unit/fake_azure.py), the model patched, a
fake webhook: no cloud call, no model call, nothing sent. Every assertion reads what is said (the outcome, the
card, the posts, the journal), never a marker of the code (A0).
"""
from __future__ import annotations

import json

import pytest

from glorfindel import config, escalations, readiness
from glorfindel.actions import AzureConnector

from .fake_azure import FakeAzure, vm_id
from . import test_judge_card as _jug1
from .test_judge_card import _cards, _ransomware, _respond

# The set-up of the cards of an action taken alone (JUG1): the hermetic run (autouse), the fake webhook.
hermetic, posts = _jug1.hermetic, _jug1.posts

WEB = vm_id("rg-app1", "web")
FORENSIC = "198.51.100.7"          # within the declared 198.51.100.0/28: a prefix counts, not equality
OUTSIDE = "203.0.113.9"
NOT_HELD = f"the signal's source {FORENSIC} is a declared forensic source: the isolation does not hold against it"


def _azure(tmp_path, monkeypatch, isolation: str):
    """web on its own NSG, isolation by rules, its drain ended at once; the configuration's isolation block."""
    monkeypatch.setenv("GLORFINDEL_QUARANTINE_NSG", "0")
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text("isolation:\n  quarantine_nsg: false\n" + isolation)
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
    scripts: list[list[str]] = []
    run = f.compute.virtual_machines.begin_run_command

    def caught(rg, name, command):
        scripts.append(list(getattr(command, "script", None) or []))
        return run(rg, name, command)
    monkeypatch.setattr(f.compute.virtual_machines, "begin_run_command", caught)
    return f, c, scripts


DECLARED = "  forensic_sources: [\"198.51.100.0/28\"]\n  forensic_ports: [22]\n"


def _signal(ip: str) -> dict:
    """The ransomware of the bench, its row naming the address it came from."""
    s = _ransomware()
    s["raw_signal"]["first_result_row"]["SourceIP"] = ip
    return s


def _said(final, posts, capsys) -> dict:
    [card] = _cards()
    return {"outcome": final["outcome"], "card": card["reason"], "posts": json.dumps(posts, ensure_ascii=False),
            "journal": " ".join(capsys.readouterr().out.split())}


def _rules(f) -> list:
    nsg = f.network.network_security_groups.get("rg-app1", "nsg-web")
    return sorted((r.name, r.priority, r.access, r.direction, str(r.source_address_prefix),
                   str(getattr(r, "source_address_prefixes", None))) for r in nsg.security_rules)


def test_a_signal_from_a_declared_forensic_source_is_said_never_held_against_it(tmp_path, monkeypatch, posts,
                                                                                  capsys):
    """Its address within the declared prefix: the outcome names it apart, the journal, the card executed
    and the announcement say the isolation does not hold against it — the isolation itself verified."""
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    said = _said(_respond(c, _signal(FORENSIC), "isolate_vm"), posts, capsys)
    out = said["outcome"]
    assert out["executed"] is True and out["verified"] is True
    assert out["forensic_signal_sources"] == [FORENSIC] and out["forensic_note"] == NOT_HELD
    assert "forensic_sources_unread" not in out
    assert NOT_HELD in said["card"], said["card"]
    assert NOT_HELD in said["posts"], said["posts"]
    assert f"isolate_vm: {NOT_HELD}" in said["journal"], said["journal"]


def test_every_address_of_the_signal_is_compared_its_explicit_one_and_its_rows(tmp_path, monkeypatch, posts,
                                                                                capsys):
    """The model's address (`context.suspicious_ip`) and a destination column of the row count as well."""
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    s = _signal(OUTSIDE)
    s["context"]["suspicious_ip"] = "198.51.100.3"
    s["raw_signal"]["first_result_row"]["DestIP_s"] = FORENSIC
    out = _said(_respond(c, s, "isolate_vm"), posts, capsys)["outcome"]
    assert out["forensic_signal_sources"] == ["198.51.100.3", FORENSIC]


@pytest.mark.parametrize("isolation", [
    "",                                                                  # no forensic source declared
    "  forensic_sources: [\"198.51.100.0/28\"]\n  forensic_ports: []\n",  # declared, no port: nothing let in
])
def test_without_a_forensic_source_let_in_nothing_is_said(tmp_path, monkeypatch, posts, capsys, isolation):
    f, c, _ = _azure(tmp_path, monkeypatch, isolation)
    said = _said(_respond(c, _signal(FORENSIC), "isolate_vm"), posts, capsys)
    assert not any(k.startswith("forensic") for k in said["outcome"])
    for where in ("card", "posts", "journal"):
        assert "forensic source" not in said[where], where


def test_a_source_outside_the_forensic_sources_is_said_as_before(tmp_path, monkeypatch, posts, capsys):
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    said = _said(_respond(c, _signal("198.51.100.16"), "isolate_vm"), posts, capsys)   # just past the /28
    assert not any(k.startswith("forensic") for k in said["outcome"])
    for where in ("card", "posts", "journal"):
        assert "forensic source" not in said[where], where


def test_said_or_not_the_isolation_does_the_same_on_azure(tmp_path, monkeypatch, posts):
    """Nothing but what is said changes: the same rules on the NSG, the same drain script, a source of the
    signal forensic or not."""
    seen = []
    for n, ip in enumerate((FORENSIC, OUTSIDE)):
        root = tmp_path / str(n)
        root.mkdir()
        f, c, scripts = _azure(root, monkeypatch, DECLARED)
        _respond(c, _signal(ip), "isolate_vm")
        seen.append((_rules(f), scripts))
        for e in escalations.all_escalations():
            escalations.resolve(e["id"], note="next run")
    assert seen[0] == seen[1]
    rules, scripts = seen[0]
    assert rules and scripts and "dst 198.51.100.0/28 and ( sport = :22 )" in scripts[0][0]


def test_a_forensic_source_unread_counts_as_perhaps(monkeypatch):
    """The configuration unreadable at the comparison: every address of the signal may be one — said so,
    never « none »."""
    from glorfindel.response import forensic_source

    def unreadable():
        raise OSError("glorfindel-config.yaml: permission denied")
    monkeypatch.setattr(config, "load_glorfindel_config", unreadable)
    journal: list[str] = []
    out = forensic_source.said(_signal(OUTSIDE), {"status": "isolated", "verified": True}, say=journal.append)
    assert out["forensic_signal_sources"] == [OUTSIDE]
    assert out["forensic_sources_unread"].startswith("OSError: glorfindel-config.yaml")
    assert out["forensic_note"] == (
        "the forensic sources could not be read (OSError: glorfindel-config.yaml: permission denied): the "
        f"signal's source {OUTSIDE} may be one, and the isolation may not hold against it")
    assert journal == [f"isolate_vm: {out['forensic_note']}"]


def test_nothing_isolated_nothing_said():
    """A dry run, a refusal: no isolation, nothing to say of it."""
    from glorfindel.response import forensic_source
    for outcome in ({"status": "dry_run"}, {"status": "failed"}, None):
        assert forensic_source.said(_signal(FORENSIC), outcome) == outcome
