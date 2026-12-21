"""REP1 (#2136; Jonathan's decision of 21/12, « la reprise finit la levée »): the resume of a partial lift finishes it.

The world (test_probation_ports.py's): `web` behind its own NSG, SSH and RDP open to the internet — its probation's
ports rule is placed before a lift. Isolated by rules (the quarantine NSG off), restored, the watch's verdict
`probation` noted; the autonomous lift on its `recovery_complete` takes the isolation rules off, but the read of the
region's quarantine NSG is refused (INV18, a 403): `release_partial`, the probation `pending`, its ports rule on Azure,
a replay of the signal held on a card. Before REP1 the resume — the read given back — found nothing to release and
said so, the probation left `pending` for ever (`probation.due` reads `active` and `ending` only), its ports rule never
taken off. Now each path of the resume (the CLI, the queue, the watch's lift on a new `recovery_complete` whose
verdict prepares none) turns it `active`, its 24 h counted from the resume, closes the card that held the lift; at
its end the ports rule goes. A resume that can't prove the lift done (the verification refused, the config
unreadable: `ReleaseRefused`) leaves it `pending`; a resume with no probation pending is unchanged.

On the in-memory Azure (fake_azure.py): no Azure call, no model. Oracles from the fake's NSGs, the probation's state
and the cards — never a mark of the code.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from glorfindel import escalations, probation, recovery_watch, release_precondition
from glorfindel.response.state import _load_isolation_state

from .test_probation_ports import _ours, _world

QUARANTINE = "nsg-glorfindel-quarantine-westeurope"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.delenv("GLORFINDEL_QUARANTINE_NSG", raising=False)
    monkeypatch.setattr(escalations, "_notify", lambda esc: None)
    monkeypatch.setattr(release_precondition, "door_again", lambda *a: "")   # the door: its own tests


def _iso(f) -> list[str]:
    return sorted(n for g in f.nsgs.values() for n in g["rules"] if n.startswith("glorfindel-iso"))


def _signal(vm, sid: str, kind: str, iso_at: str) -> dict:
    """A recovery_complete Glorfindel emitted, its verdict `kind` noted on the restore of the isolation `iso_at`."""
    from glorfindel.signal_origin import vouch
    start = datetime.fromisoformat(iso_at) + timedelta(minutes=5)
    verdict = {"kind": kind, "case": 8 if kind == "probation" else 4, "reason": "r", "resource_id": vm, "disks": [],
               "incident": {"isolated_at": iso_at, "job": f"j-{sid}", "job_start": start.isoformat(),
                            "job_end": (start + timedelta(minutes=30)).isoformat()}}
    recovery_watch._note(vm, f"j-{sid}", time.time(), {vm.lower()}, signal_id=sid, verdict=verdict)
    return vouch({"signal_id": sid, "event": "recovery_complete", "resource_id": vm,
                  "raw_signal": {"run_command_neutralized": True}})


def _partial(monkeypatch):
    """The lift cut midway (above): returns the world, the connector, the VM, the isolation's moment, the card of
    the replay held, and the hand that gives the region's quarantine read back."""
    from glorfindel.agent import escalate_to_human, execute_action
    f, c, vm = _world()
    c._quarantine_settings = lambda: (False, "")
    assert c.isolate_vm(vm)["status"] == "isolated" and _iso(f)
    iso_at = _load_isolation_state(vm)["isolated_at"]
    sig = _signal(vm, "w-1_recovery_complete", "probation", iso_at)
    real = f.network.network_security_groups.get

    def refused(rg, name):
        if name.lower() == QUARANTINE:
            raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
        return real(rg, name)
    monkeypatch.setattr(f.network.network_security_groups, "get", refused)
    out = execute_action({"signal": sig, "action": "release_isolation"}, connector=c, incidents=MagicMock())
    assert out["outcome"]["status"] == "release_partial", out["outcome"]
    assert _iso(f) == [] and _ours(f), "the isolation rules gone, the probation's ports rule placed"
    assert probation.load(vm)["status"] == "pending"
    escalate_to_human(execute_action({"signal": sig, "action": "release_isolation"}, connector=c,
                                     incidents=MagicMock()))
    [card] = [e["id"] for e in escalations.pending() if "already acted on" in str(e.get("reason"))]
    return f, c, vm, iso_at, card, lambda: monkeypatch.setattr(f.network.network_security_groups, "get", real)


def _at(monkeypatch, when: datetime) -> None:
    """The probation's clock (``probation._now``) set to the resume's moment."""
    monkeypatch.setattr(probation, "_now", lambda now=None: now or when)


def _finished(f, c, vm, card: str, resumed_at: datetime) -> None:
    """The probation active, its 24 h from the resume; the card that held the lift closed; at its end, the ports
    rule taken off — never before."""
    st = probation.load(vm)
    assert st["status"] == "active", st
    assert datetime.fromisoformat(st["started_at"]) == resumed_at, st
    assert datetime.fromisoformat(st["ends_at"]) == resumed_at + timedelta(hours=24), st
    held = escalations.card_of(card)
    assert held.get("status") != "pending" and "Lifted by" in str(held), held
    assert probation.due(resumed_at + timedelta(hours=23)) == [], "never ended by the preparation's clock"
    later = resumed_at + timedelta(hours=25)
    assert [s["resource_id"] for s in probation.due(later)] == [vm]
    assert _ours(f), "the ports rule kept during the probation"
    assert probation.end(c, vm, now=later)["status"] == "ended"
    assert _ours(f) == {} and probation.load(vm) is None


def test_the_cli_resume_finishes_the_lift(monkeypatch):
    """`glorfindel release web --yes`, the read given back: « No active isolation found — state cleared », then the
    resume said (the probation, until when); the lift recorded as a release. Red under M2539."""
    from click.testing import CliRunner
    from glorfindel import actions, cli
    f, c, vm, _, card, give_back = _partial(monkeypatch)
    give_back()
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: c)
    recorded: list = []
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: recorded.append(a))
    resumed_at = datetime.now(timezone.utc) + timedelta(hours=3)
    _at(monkeypatch, resumed_at)
    res = CliRunner().invoke(cli.cli, ["release", vm, "--yes"])
    assert res.exit_code == 0, (res.output, res.exception)
    assert "No active isolation found" in res.output and "a partial lift resumed" in res.output, res.output
    assert "PROBATION" in res.output, res.output
    [(action, rid, outcome)] = recorded
    assert (action, rid, outcome["status"]) == ("release_isolation", vm, "released") and outcome["resumed"]
    assert _load_isolation_state(vm) is None
    _finished(f, c, vm, card, resumed_at)


def test_the_queue_resume_finishes_the_lift(tmp_path, monkeypatch):
    """The same resume asked through the queue (FS1b, the code of the CLI): the receipt `done`, `released`, the
    resume and the probation said on it — never `nothing_to_release`. Red under M5272."""
    import eregion_core.action_queue as aq
    from glorfindel import queue_watch
    from .test_action_queue_watch import ALLOWED, PINS, WATCH, _ask, _receipt
    for var in ("GLORFINDEL_WEBHOOK_URL", "DISCORD_BOT_TOKEN", "GLORFINDEL_READ_ONLY", "DISCORD_ALLOWED_USERS",
                "DISCORD_ALLOWED_ROLES"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
    f, c, vm, _, card, give_back = _partial(monkeypatch)
    give_back()
    escalations.sign_proposals(lambda: WATCH)
    w = {"root": tmp_path / "runs", "q": queue_watch.QueueWatch(WATCH, c, root=tmp_path / "runs", pins=PINS,
                                                                say=[].append, inline=True, environ=ALLOWED)}
    resumed_at = datetime.now(timezone.utc) + timedelta(hours=3)
    _at(monkeypatch, resumed_at)
    doc = _ask(w, "release_isolation", resource_id=vm, lifetime_s=aq.MAX_LIFETIME_S)
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done", r
    assert r["result"]["status"] == "released" and r["result"]["resumed"], r
    assert "PROBATION" in r["result"]["probation"] and "lines" not in r["result"], r
    _finished(f, c, vm, card, resumed_at)


def test_the_watchs_lift_on_a_verdict_that_prepares_none_finishes_it(monkeypatch):
    """The autonomous resume: the watch judges a new restore job, its verdict `exercise` (it prepares no probation);
    its lift finds nothing left, says `released` — and confirms the probation the partial lift prepared, said on its
    outcome (`resumed`) — never « the lift was already done »: this lift may have taken a rule left off itself (the
    review r1, 3). Red under M5273: `after_release` confirmed only on the verdict `probation`; under M5375."""
    from glorfindel.agent import execute_action
    f, c, vm, iso_at, card, give_back = _partial(monkeypatch)
    give_back()
    resumed_at = datetime.now(timezone.utc) + timedelta(hours=3)
    _at(monkeypatch, resumed_at)
    sig = _signal(vm, "w-2_recovery_complete", "exercise", iso_at)
    out = execute_action({"signal": sig, "action": "release_isolation"}, connector=c, incidents=MagicMock())
    outcome = out["outcome"]
    assert outcome["status"] == "released" and outcome.get("resumed"), outcome
    assert "already done" not in outcome["resumed"] and "found still prepared" in outcome["resumed"], outcome
    assert "PROBATION" in outcome["probation"], outcome
    assert _load_isolation_state(vm) is None
    _finished(f, c, vm, card, resumed_at)


def test_a_resume_whose_confirmation_fails_says_the_probation_still_prepared(monkeypatch):
    """The resume proves the lift done, but the probation's write fails (a disk full): the lift said done and the
    probation still prepared — never « now begins » beside « not confirmed » (the review r1, 2); traced as a release,
    the probation left `pending`. Red under M5373."""
    from click.testing import CliRunner
    from glorfindel import actions, cli
    from glorfindel.lift_resume import UNCONFIRMED
    f, c, vm, _, card, give_back = _partial(monkeypatch)
    give_back()
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: c)
    recorded: list = []
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: recorded.append(a))

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(probation, "confirm", full)
    res = CliRunner().invoke(cli.cli, ["release", vm, "--yes"])
    assert res.exit_code == 0, (res.output, res.exception)
    assert "not confirmed" in res.output and "now begins" not in res.output, res.output
    [(action, rid, outcome)] = recorded
    assert (action, outcome["status"], outcome["resumed"], outcome["probation"]) == \
        ("release_isolation", "released", UNCONFIRMED, ""), outcome
    assert probation.load(vm)["status"] == "pending" and _ours(f)


def test_a_resume_whose_verification_is_refused_leaves_the_probation_pending(monkeypatch):
    """The resume can't list the rules of the VM's NSGs (a 403 on each list): it never proves the lift done — the
    gesture goes on and is partial again; the probation stays `pending`, its ports rule on Azure, the card open;
    nothing begins on a read that did not happen."""
    from click.testing import CliRunner
    from glorfindel import actions, cli
    f, c, vm, _, card, _give_back = _partial(monkeypatch)

    def refused(*a, **k):
        raise RuntimeError("(AuthorizationFailed) the client does not have authorization")
    monkeypatch.setattr(f.network.security_rules, "list", refused)
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: c)
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    res = CliRunner().invoke(cli.cli, ["release", vm, "--yes"])
    assert res.exit_code == 2 and "partially released" in res.output, (res.output, res.exception)
    assert "a partial lift resumed" not in res.output, res.output
    assert probation.load(vm)["status"] == "pending" and _ours(f)
    assert escalations.card_of(card).get("status") == "pending"


def test_a_resume_on_an_unreadable_config_leaves_the_probation_pending(tmp_path, monkeypatch):
    """The config unreadable, nothing of ours on a NIC (`ReleaseRefused`, RET1): the CLI refuses (code 1) — the
    probation prepared stays `pending`, never confirmed. The queue raises `Refused` before `finish` by the same
    order (its refusal tested by RET1)."""
    from click.testing import CliRunner
    from glorfindel import actions, cli
    from .test_release_bare_nic import WEB, _never_isolated
    f, c, writes = _never_isolated(monkeypatch)
    probation.prepare(WEB, verdict={"kind": "probation"}, incident={"isolated_at": "2026-12-01T10:00:00+00:00"})
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: c)
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    res = CliRunner().invoke(cli.cli, ["release", WEB, "--yes"])
    assert res.exit_code == 1 and "configuration unreadable" in res.output, res.output
    assert probation.load(WEB)["status"] == "pending" and writes == []


def test_a_resume_without_a_probation_pending_is_unchanged(monkeypatch):
    """No probation pending — none at all, or one active since an earlier lift: « nothing to release », as before;
    nothing confirmed, the active one's clock untouched."""
    from click.testing import CliRunner
    from glorfindel import actions, cli
    f, c, vm = _world()
    c._quarantine_settings = lambda: (False, "")
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: c)
    recorded: list = []
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: recorded.append(a))
    res = CliRunner().invoke(cli.cli, ["release", vm, "--yes"])
    assert res.exit_code == 0 and "No active isolation found" in res.output, (res.output, res.exception)
    assert "resumed" not in res.output and recorded == [] and probation.load(vm) is None
    then = datetime.now(timezone.utc) - timedelta(hours=2)
    active = probation.start(vm, verdict={"kind": "probation"}, incident={"job": "j"}, now=then)
    res = CliRunner().invoke(cli.cli, ["release", vm, "--yes"])
    assert res.exit_code == 0 and "resumed" not in res.output and recorded == [], res.output
    assert probation.load(vm) == active

