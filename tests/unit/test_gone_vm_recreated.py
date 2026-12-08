"""ISO23c (#1853): the follow-ups of ISO23b — what the lift of a deleted VM says of a VM created again under its
id, the proof of a deletion read in the right subscription, the reset's race and what it leaves.

- The receipt (the CLI's, the queue's) and the card vm_gone said « a VM created again under the same id starts
  without one » even when the deleted VM's probation was suspended: that probation stays, and a VM created
  again under the id takes it up at its next lift (LEV4 §6.5). Now each says which, by the probation's state.
- `vm_gone` read the id's group and name in the watch's subscription: a VM of another subscription, its
  homonym missing here, was « proven deleted » — lifted without probation. Now refused (`_same_subscription`),
  never gone.
- `reset --from-azure` read the plan once: a VM created again between the plan and the gesture was lifted on
  the plan of a deleted one. Now the plan is read anew under the lock (`again`), as the release's and the reset's.
- The reset of a deleted VM never listed the rules its release left (`left`). Its verdict stays the release's
  (Q31 A, the Orchestra's decision on the review r1): `released` with rules left is a reset done, each rule said
  (its state is cleared, a reset run again says « Nothing to reset »); a partial release (a state unreadable)
  stays incomplete, as before, each rule `left` listed with what `failed`.

On the in-memory Azure (fake_azure.py) or a stand-in connector: no Azure call, no model. Oracles: the probation
on disk, the writes, what the gesture says (exit code, output, receipt) — never a marker of the code (A0).
"""
from __future__ import annotations

import json

import pytest
from click.testing import CliRunner
from rich.console import Console

from glorfindel import cli, human_lift, probation, reassert_gone
from glorfindel.response import state as st
from glorfindel.response.policy import WrongSubscriptionError

from .test_action_queue_watch import WEB, _ask, _receipt, make_world
from .test_gone_vm_no_probation import NO_PROBATION, _probation_writes, _reset
from .test_gone_vm_release import _cards, _delete_vm, _ours, _release, _world
from .test_lift import _Conn

STARTS_WITHOUT = "a VM created again under the same id starts without one"
TAKES_IT_UP = ("the suspended probation applies to any VM created again under this id, until `glorfindel "
               "probation end rg-app1/web`")


def _flat(text: str) -> str:
    return " ".join(text.split())


def _suspend() -> dict:
    """The VM in probation, reisolated: its probation suspended (LEV4 §6.5)."""
    probation.prepare(WEB, verdict={"kind": "probation", "case": 0, "reason": "a restore read"},
                      incident={"isolated_at": "2026-12-07T10:00:00+00:00"})
    probation.confirm(WEB)
    before = probation.suspend(WEB, "reisolated")
    assert before and before["status"] == "suspended"
    return before


# ── 1. The receipt says what a VM created again under the id inherits ─────────────────────────────────

def test_without_a_suspended_probation_the_receipt_says_a_vm_created_again_starts_without_one(tmp_path,
                                                                                            monkeypatch):
    w = _world(tmp_path, monkeypatch)
    res = _release(w)
    assert res.exit_code == 0 and NO_PROBATION in res.output, (res.output, res.exception)
    assert STARTS_WITHOUT in _flat(res.output) and "suspended probation applies" not in _flat(res.output)


def test_with_a_suspended_probation_the_cli_says_it_applies_to_a_vm_created_again(tmp_path, monkeypatch):
    """Reisolated during its probation, then deleted: the lift keeps that probation — and says it is the one a
    VM created again under the id takes up, until `glorfindel probation end` — never « starts without one »."""
    w = _world(tmp_path, monkeypatch)
    before = _suspend()
    res = _release(w)
    assert res.exit_code == 0 and NO_PROBATION in res.output, (res.output, res.exception)
    assert TAKES_IT_UP in _flat(res.output), res.output
    assert STARTS_WITHOUT not in _flat(res.output), res.output
    assert probation.load(WEB) == before, "the suspended probation kept as it was, never resumed"
    assert _probation_writes(w) == []


def test_with_a_suspended_probation_the_queue_receipt_says_it_applies_to_a_vm_created_again(tmp_path,
                                                                                           monkeypatch):
    w = _world(tmp_path, monkeypatch)
    before = _suspend()
    doc = _ask(w, "release_isolation")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "released", r
    said = " ".join(r["result"]["lift"])
    assert NO_PROBATION in said and TAKES_IT_UP in said and STARTS_WITHOUT not in said, said
    assert probation.load(WEB) == before and _probation_writes(w) == []


def test_the_plan_of_a_deleted_vm_never_resumes_its_suspended_probation(tmp_path, monkeypatch):
    """The plan of a deleted VM's lift opens no probation, its suspended one included: nothing to watch."""
    w = _world(tmp_path, monkeypatch)
    _suspend()
    lift = human_lift.plan(w["conn"], WEB)
    assert lift["restore"] == "gone" and lift["probation"] is False, lift


def test_the_card_vm_gone_says_a_suspended_probation_applies_to_a_vm_created_again(tmp_path, monkeypatch):
    w = make_world(tmp_path, monkeypatch)
    assert w["conn"].isolate_vm(WEB)["status"] == "isolated"
    _suspend()
    _delete_vm(w)
    reassert_gone.say_vm_gone("web", WEB, [])
    reason = _flat(_cards(reassert_gone.GONE_TYPE)[0]["reason"])
    assert NO_PROBATION in reason and TAKES_IT_UP in reason and STARTS_WITHOUT not in reason, reason


def test_the_card_vm_gone_without_a_suspended_probation_says_a_vm_created_again_starts_without_one(tmp_path,
                                                                                                  monkeypatch):
    _world(tmp_path, monkeypatch)
    reason = _flat(_cards(reassert_gone.GONE_TYPE)[0]["reason"])
    assert STARTS_WITHOUT in reason and "suspended probation applies" not in reason, reason


def test_recreated_said_reads_the_suspension_or_takes_it_given(tmp_path, monkeypatch):
    make_world(tmp_path, monkeypatch)
    assert human_lift.recreated_said(WEB) == STARTS_WITHOUT
    assert human_lift.recreated_said(WEB, "") == STARTS_WITHOUT
    assert human_lift.recreated_said(WEB, "the VM was reisolated during its probation") == TAKES_IT_UP
    _suspend()
    assert human_lift.recreated_said(WEB) == TAKES_IT_UP


# ── 2. Another subscription's id is never « deleted » ─────────────────────────────────────────────────

OTHER = WEB.replace("/subscriptions/s/", "/subscriptions/other/")


def test_a_vm_of_another_subscription_is_never_read_gone(tmp_path, monkeypatch):
    """web is deleted in the watch's subscription; the same group and name in another one is another VM —
    its read here (the homonym's 404) proves nothing of it: refused, never gone, and its lift's plan keeps the
    probation."""
    w = _world(tmp_path, monkeypatch)
    assert w["conn"].vm_gone(WEB) is True, "deleted in the watch's subscription: proven"
    with pytest.raises(WrongSubscriptionError):
        w["conn"].vm_gone(OTHER)
    assert reassert_gone._is_gone(w["conn"], OTHER) is False
    lift = human_lift.plan(w["conn"], OTHER)
    assert lift["restore"] != "gone" and lift["probation"] is True, lift
    assert not any(NO_PROBATION in s for s in lift["said"]), lift


def test_a_vm_of_another_subscription_there_is_refused_too(tmp_path, monkeypatch):
    """Its homonym there (read): refused all the same — the read of another subscription's VM is never made."""
    w = make_world(tmp_path, monkeypatch)
    reads = []
    w["fake"].chaos = lambda op, phase, write: reads.append(op) if op == "vm.get" else None
    with pytest.raises(WrongSubscriptionError):
        w["conn"].vm_gone(OTHER)
    assert reads == [], "refused before any read"
    assert w["conn"].vm_gone(WEB) is False and reads, "the watch's own VM read as before"


# ── 5. reset --from-azure reads the plan again under the lock ─────────────────────────────────────────

def _from_azure(monkeypatch, answers: list[bool]) -> tuple:
    vm = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-r"
    swept = []
    asked = list(answers)

    class Conn(_Conn):
        def vm_gone(self, rid):
            return asked.pop(0) if len(asked) > 1 else asked[0]

        def sweep_vm_rules(self, rid, dry_run=False):
            if not dry_run:
                swept.append(rid)
            return {"deleted": ["nic-r: retirer nsg-glorfindel-quarantine"], "failed": [], "kept_perimeter": [],
                    "note": "", "status": "dry_run" if dry_run else "swept",
                    "lifts": ["nic-r: retirer nsg-glorfindel-quarantine"]}
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    monkeypatch.setattr("glorfindel.actions.AzureConnector", lambda **k: Conn(error="HTTP 500"))
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    return vm, swept, CliRunner().invoke(cli.cli, ["reset", vm, "--from-azure", "--yes"])


def test_reset_from_azure_of_a_plan_read_deleted_lifts_nothing(monkeypatch):
    """ISO23d (B1, the cross-review of ISO23c): read deleted at the plan AND under the lock, but its sweep reads
    the VM (its preview did, before the confirmation) — a plan « deleted » that reaches the write is never this
    VM's (created again under its id). Refused: nothing swept, no probation; run again, the plan reads it there.
    A VM really deleted never gets that far: its preview cannot read its NICs (test_gone_vm_crossreview.py)."""
    vm, swept, r = _from_azure(monkeypatch, [True])
    assert r.exit_code != 0 and swept == [], (r.output, r.exception)
    assert "the plan reads the VM deleted, the sweep reads it: nothing lifted, run it again" in _flat(r.output), \
        r.output
    assert probation.load(vm) is None


def test_reset_from_azure_of_a_vm_deleted_after_its_plan_lifts_nothing(monkeypatch):
    """There at the plan, read deleted under the lock: the plan changed — nothing swept, said."""
    vm, swept, r = _from_azure(monkeypatch, [False, True])
    assert r.exit_code != 0 and swept == [], (r.output, r.exception)
    assert "changed since the plan" in _flat(r.output), r.output
    assert probation.load(vm) is None


def test_reset_from_azure_of_a_vm_created_again_after_its_plan_lifts_nothing(monkeypatch):
    """Read deleted at the plan, there again at the gesture (created again under its id): the plan of a
    deleted VM is not this VM's — nothing swept, nothing written, said; run again, it goes into probation."""
    vm, swept, r = _from_azure(monkeypatch, [True, False])
    assert r.exit_code != 0 and swept == [], (r.output, r.exception)
    assert "changed since the plan" in _flat(r.output), r.output
    assert probation.load(vm) is None


# ── The reset of a deleted VM lists what its release left, its verdict the release's (Q31 A) ──────────

def _refused(w) -> list[str]:
    """web's state names none of its NICs (only its id): the release finds its rules by their mark (ISO22b),
    and Azure refuses each delete (a lock, the role removed) — `released`, each rule said under `left`."""
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text(json.dumps({"resource_id": WEB}))
    w["fake"].write_denied = True
    return _ours(w)


def test_the_reset_of_a_deleted_vm_released_with_rules_left_is_done_and_lists_them(tmp_path, monkeypatch):
    """As `glorfindel release` says « released » (Q31 A): the reset is complete (code 0), never « clean » — each
    rule Azure would not take off listed, its gesture whole; they stay on the NSG. Its state is cleared: a reset
    left failed would never be settled (run again: « Nothing to reset »)."""
    w = _world(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "console", Console(width=1000))
    names = _refused(w)
    res = _reset(w)
    assert res.exit_code == 0 and "Reset complete" in res.output, (res.output, res.exception)
    assert "Reset incomplete" not in res.output and "is clean" not in res.output, res.output
    listed = [ln.strip() for ln in res.output.splitlines() if " left: " in ln]
    assert names and len(listed) == len(names), (names, res.output)
    for n in names:
        line = next(x for x in listed if x.startswith(f"• rg-app1/nsg-web-nic/{n} left: "))
        assert "Azure refused the delete" in line and f"(az network nsg rule delete -g rg-app1 --nsg-name " \
            f"nsg-web-nic -n {n})" in line, line
    assert _ours(w) == names, "Azure refused: the rules stay"
    assert "Nothing to reset" in _reset(w).output


def test_the_reset_of_a_deleted_vm_released_with_rules_left_is_noted_with_them_never_clean(tmp_path, monkeypatch):
    """The review r2 of ISO23c, finding 1: the CLI's note (manual_actions.jsonl, read by the feed) says the rules
    left, never « clean ». ISO23d (m1): the line written, read in the test's directory — its status the one a
    rule left says (`released_left`), never only « not clean »."""
    import glorfindel.actions as actions
    from eregion_core import runs_layout
    w = _world(tmp_path, monkeypatch)
    names = _refused(w)
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: w["conn"])
    res = CliRunner().invoke(cli.cli, ["reset", WEB, "--yes"])
    assert res.exit_code == 0, (res.output, res.exception)
    note = runs_layout.dir_of(runs_layout.CONSOLE).resolve() / "manual_actions.jsonl"
    assert note.is_relative_to(tmp_path.resolve()), note
    (line,) = [json.loads(x) for x in note.read_text().splitlines() if x.strip()]
    outcome = line["outcome"]
    assert line["action"] == "reset" and line["signal"]["resource_id"] == WEB, line
    assert outcome["status"] == "released_left", outcome
    assert names and sorted(x.split(" left:")[0].rsplit("/", 1)[-1] for x in outcome["left"]) == names, outcome


def test_the_queue_reset_of_a_deleted_vm_released_with_rules_left_is_done_and_says_them(tmp_path, monkeypatch):
    """Done (Q31 A), never « clean » (the review r2 of ISO23c, finding 1): the receipt's status says rules were
    left, each listed — and the bot's words of that receipt name them, never « clean »."""
    from glorfindel import bot
    w = _world(tmp_path, monkeypatch)
    names = _refused(w)
    doc = _ask(w, "reset")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "released_left", r
    left = r["result"]["left"]
    assert names and sorted(x.split(" left:")[0].rsplit("/", 1)[-1] for x in left) == names, left
    assert all("Azure refused the delete" in x for x in left), left
    assert "failed" not in r["result"] and any(NO_PROBATION in s for s in r["result"]["lift"]), r["result"]
    code, said = bot._receipt_text(doc["id"], {"receipt": r})
    assert code == 0 and "clean" not in said, said
    assert f"{len(names)} rule(s) left in place" in said and "console or the CLI" in said, said
    for n in names[:3]:
        assert any(ln.startswith(f"• rg-app1/nsg-web-nic/{n} left: ") and "Azure refused the delete" in ln
                   for ln in said.splitlines()), said


def test_the_reset_of_a_deleted_vm_says_the_rules_its_release_left(tmp_path, monkeypatch):
    """Its state unreadable: the release takes nothing off on a guess (`release_partial`), each rule said under
    `left` — still in place. The reset was already incomplete (the release's `failed`); now it lists each rule
    too."""
    w = _world(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "console", Console(width=1000))
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text("{ not json")
    res = _reset(w)
    assert res.exit_code == 2 and "Reset incomplete" in res.output, (res.output, res.exception)
    assert "is clean" not in res.output
    listed = " ".join(ln for ln in res.output.splitlines() if ln.strip().startswith("• "))
    assert names and all(f"{n} left:" in listed for n in names), (names, res.output)


def test_the_queue_reset_of_a_deleted_vm_fails_on_the_rules_its_release_left(tmp_path, monkeypatch):
    w = _world(tmp_path, monkeypatch)
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text("{ not json")
    doc = _ask(w, "reset")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "failed" and r["result"]["status"] == "partial", r
    failed = " ".join(r["result"]["failed"])
    assert names and all(f"{n} left:" in failed for n in names), r["result"]
    assert any(NO_PROBATION in line for line in r["result"]["lift"]), r["result"]


def test_the_reset_of_a_deleted_vm_says_its_suspended_probation_once(tmp_path, monkeypatch):
    """The plan says the suspended probation and its way out, once — its other line points to it; the end of the
    reset no longer says it again."""
    w = _world(tmp_path, monkeypatch)
    _suspend()
    res = _reset(w)
    assert res.exit_code == 0 and "Reset complete" in res.output, (res.output, res.exception)
    assert _flat(res.output).count("glorfindel probation end rg-app1/web") == 1, res.output
