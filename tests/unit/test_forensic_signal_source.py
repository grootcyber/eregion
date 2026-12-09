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
NOT_HELD = f"the signal's address {FORENSIC} is a declared forensic source: the isolation does not hold against it"
# ISO10b: isolated by the rules fallback, no forensic allow to withdraw — its sessions no longer spared by the drain.
BY_RULES = (f"the signal's address {FORENSIC} is a declared forensic source: isolated by deny rules on web-nic: no "
            "forensic access to withdraw there; its sessions not spared by the drain: host TCP sessions cut; "
            "containers, kernel tunnels and UDP not seen")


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
    and the announcement say it — by the rules fallback, no forensic access to withdraw, its sessions cut by
    the drain (ISO10b) — the isolation itself verified."""
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    said = _said(_respond(c, _signal(FORENSIC), "isolate_vm"), posts, capsys)
    out = said["outcome"]
    assert out["executed"] is True and out["verified"] is True
    assert out["forensic_signal_sources"] == [FORENSIC] and out["forensic_note"] == BY_RULES
    assert "forensic_sources_unread" not in out
    assert BY_RULES in said["card"], said["card"]
    assert BY_RULES[:BY_RULES.index(" on web-nic")] in said["posts"], said["posts"]   # the post shortened
    assert f"isolate_vm: {BY_RULES}" in said["journal"], said["journal"]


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


def test_said_or_not_the_rules_are_the_same_the_drain_spares_it_no_longer(tmp_path, monkeypatch, posts):
    """By the rules fallback, the same rules on the NSG, a source of the signal forensic or not; the drain
    spares the forensic sessions, but never the signal's own address (ISO10b)."""
    seen = []
    for n, ip in enumerate((OUTSIDE, FORENSIC)):     # the withheld one last: its state is carried after it
        root = tmp_path / str(n)
        root.mkdir()
        f, c, scripts = _azure(root, monkeypatch, DECLARED)
        _respond(c, _signal(ip), "isolate_vm")
        seen.append((_rules(f), scripts))
        for e in escalations.all_escalations():
            escalations.resolve(e["id"], note="next run")
    assert seen[0][0] == seen[1][0]
    (rules, scripts), (_, withheld) = seen[0], seen[1]
    assert rules and scripts and "dst 198.51.100.0/28 and ( sport = :22 ) )" in scripts[0][0]
    assert "dst 198.51.100.0/28 and ( sport = :22 ) and not dst 198.51.100.7 )" in withheld[0][0]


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
        f"signal's address {OUTSIDE} may be one, and the isolation may not hold against it")
    assert journal == [f"isolate_vm: {out['forensic_note']}"]


def test_nothing_isolated_nothing_said():
    """A dry run, a refusal: no isolation, nothing to say of it."""
    from glorfindel.response import forensic_source
    for outcome in ({"status": "dry_run"}, {"status": "failed"}, None):
        assert forensic_source.said(_signal(FORENSIC), outcome) == outcome


@pytest.mark.parametrize("value, said", [
    ("198.51.100.7:22", FORENSIC),                    # an address with its port
    ("::ffff:198.51.100.7", FORENSIC),                # an IPv4 mapped in IPv6
    ("[::ffff:198.51.100.7]:22", FORENSIC),           # both
    ("[2001:db8::1]:22", "2001:db8::1"),              # an IPv6 with its port
    ("2001:db8::1", "2001:db8::1"),                   # an IPv6 alone: its colons are not a port
    ("198.51.100.7:ssh", None),                       # not a port: not an address
    ("[2001:db8::1]x", None),
])
def test_an_address_is_compared_without_its_port_and_in_its_ipv4_form(value, said):
    """A column that carries the port, an IPv4 mapped in IPv6: the same address, compared (review r1)."""
    from glorfindel.response import forensic_source
    s = _signal(OUTSIDE)
    s["raw_signal"]["first_result_row"]["SourceIP"] = value
    assert forensic_source.signal_addresses(s) == ([said] if said else [])


def test_a_mapped_address_or_one_with_its_port_is_said_never_held(tmp_path, monkeypatch, posts, capsys):
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    s = _signal("::ffff:198.51.100.7")
    s["raw_signal"]["first_result_row"]["DestIP_s"] = "198.51.100.7:22"
    said = _said(_respond(c, s, "isolate_vm"), posts, capsys)
    assert said["outcome"]["forensic_signal_sources"] == [FORENSIC]
    assert said["outcome"]["forensic_note"] == BY_RULES and BY_RULES in said["card"]


def test_a_comparison_that_fails_keeps_the_isolation_said_done_perhaps(tmp_path, monkeypatch, posts, capsys):
    """The comparison raising after the NSG is set and the drain done: the isolation stays executed and
    verified, its outcome says « perhaps » (`forensic_sources_unread`) — never `action_failed` (review r1)."""
    from glorfindel.response import forensic_source

    def broken(signal):
        raise RuntimeError("a column of an unexpected shape")
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)
    monkeypatch.setattr(forensic_source, "signal_addresses", broken)
    said = _said(_respond(c, _signal(FORENSIC), "isolate_vm"), posts, capsys)
    out = said["outcome"]
    assert out["status"] == "isolated" and out["executed"] is True and out["verified"] is True
    assert out["forensic_sources_unread"] == "RuntimeError: a column of an unexpected shape"
    assert out["forensic_signal_sources"] == []
    assert out["forensic_note"] == (
        "the signal's addresses could not be compared to the forensic sources (RuntimeError: a column of an "
        "unexpected shape): one may be, and the isolation may not hold against it")
    assert out["forensic_note"] in said["card"] and out["forensic_note"] in said["journal"]


@pytest.mark.parametrize("check, opening", [
    ({"verified": False, "error": "a rule of the isolation removed"}, "executed but verification failed"),
    (RuntimeError("Azure unreadable"), "executed but could not be verified"),
])
def test_the_card_of_a_check_that_fails_says_the_forensic_source_too(tmp_path, monkeypatch, posts, check,
                                                                     opening):
    """The isolation's check failed, or could not be read: its card (the escalation's reason) says the
    signal's forensic source as well (review r1)."""
    f, c, _ = _azure(tmp_path, monkeypatch, DECLARED)

    def verify(resource_id):
        if isinstance(check, Exception):
            raise check
        return check
    monkeypatch.setattr(c, "verify_isolation", verify)
    final = _respond(c, _signal(FORENSIC), "isolate_vm")
    assert final["escalate"] is True and final["outcome"]["executed"] is True
    reasons = [e.get("reason", "") for e in escalations.all_escalations()]
    [card] = [r for r in reasons if opening in r]
    assert card.endswith(f" — {BY_RULES}"), card
