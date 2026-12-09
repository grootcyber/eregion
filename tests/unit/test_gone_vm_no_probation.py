"""ISO23b (#1833, LEV3 changed): the lift of a VM proven deleted opens no probation.

Before, the lift of a deleted VM went through the plan of any lift: its restore could not be read (there is no
VM), it went into probation for 24 h, its ports rule not placed (said) — `glorfindel reset` did the same — and
a VM created again under the same id within the day inherited that probation. Jonathan's decision of 07/12
(Q33, B): no probation when the deletion is PROVEN — ISO23's proof, the VM's own read answering not found
(`vm_gone`, `reassert_gone._is_gone`). Every other case keeps the probation: a NIC's 404 under a VM that is
there, a read refused (403) or throttled (429), a VM created again under its id (its read finds it). The
receipt, the card and the CLI say « VM deleted: no probation »; the reset follows the same rule (one plan).

And the reviews of ISO22b: what a deleted VM's release took off (`taken_off`) and left (`left`) said one per
line by the CLI, not in the raw result; `left` said on a partial release too.

On the in-memory Azure (fake_azure.py): no Azure call, no model. Oracles: the probation's state on disk, the
writes the fake journals, what the gesture says (exit code, output, receipt) — never a marker of the code (A0).
"""
from __future__ import annotations

from click.testing import CliRunner
from rich.console import Console
from azure.core.exceptions import HttpResponseError

from glorfindel import cli, human_lift, probation, reassert_gone
from glorfindel.response import state as st
from glorfindel.response.state import _load_isolation_state

from .fake_azure import _error, throttled
from .test_action_queue_watch import WEB, _ask, _receipt, make_world
from .test_gone_vm_release import _cards, _fail_vm_get, _isolated_nic_gone, _ours, _release, _world

NO_PROBATION = "VM deleted: no probation"


def _probation_writes(w) -> list[str]:
    """The rules of a probation the fake saw written (its journal)."""
    return [e["rule"] for e in w["fake"].journal if e.get("op") == "rule.write"
            and e["rule"].startswith("glorfindel-probation-")]


def _reset(w, *args):
    import glorfindel.actions as actions
    w["mp"].setattr(actions, "AzureConnector", lambda **_k: w["conn"])
    w["mp"].setattr(cli, "_record_manual_action", lambda *a, **k: None)
    return CliRunner().invoke(cli.cli, ["reset", WEB, "--yes", *args])


# ── Proven deleted: no probation, by every path ───────────────────────────────────────────────────────

def test_the_cli_release_of_a_vm_proven_deleted_opens_no_probation(tmp_path, monkeypatch):
    """`glorfindel release <vm> --yes`, the card's gesture: released, NO probation written — none on disk, no
    ports rule of a probation on Azure — and it says so before the gesture."""
    w = _world(tmp_path, monkeypatch)
    journal = len(w["fake"].journal)
    res = _release(w)
    assert res.exit_code == 0 and "Isolation released" in res.output, (res.output, res.exception)
    assert NO_PROBATION in res.output, res.output
    assert "into probation" not in res.output and "In probation" not in res.output, res.output
    assert probation.load(WEB) is None, "no probation written for a VM proven deleted"
    assert _probation_writes(w) == [] and w["fake"].journal[journal:], "its rules deleted, no probation rule"
    assert _ours(w) == [] and _load_isolation_state(WEB) is None


def test_the_queue_release_of_a_vm_proven_deleted_says_it_on_the_receipt(tmp_path, monkeypatch):
    """The console's (or the bot's) release: done, its receipt says « VM deleted: no probation », no probation
    written, nothing said of one."""
    w = _world(tmp_path, monkeypatch)
    doc = _ask(w, "release_isolation")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "released", r
    assert any(NO_PROBATION in line for line in r["result"]["lift"]), r["result"]
    assert not r["result"].get("probation"), r["result"]
    assert probation.load(WEB) is None and _probation_writes(w) == []


def test_the_reset_of_a_vm_proven_deleted_follows_the_same_rule(tmp_path, monkeypatch):
    """`glorfindel reset <vm> --yes` lifts too (LEV3): the same plan — no probation, said."""
    w = _world(tmp_path, monkeypatch)
    res = _reset(w)
    assert res.exit_code == 0 and "Reset complete" in res.output, (res.output, res.exception)
    assert NO_PROBATION in res.output, res.output
    assert probation.load(WEB) is None and _probation_writes(w) == []
    assert _load_isolation_state(WEB) is None and _ours(w) == []


def test_the_queue_reset_of_a_vm_proven_deleted_says_it_on_the_receipt(tmp_path, monkeypatch):
    w = _world(tmp_path, monkeypatch)
    doc = _ask(w, "reset")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "clean", r
    assert any(NO_PROBATION in line for line in r["result"]["lift"]), r["result"]
    assert probation.load(WEB) is None and _probation_writes(w) == []


def test_the_card_of_a_vm_gone_says_its_lift_opens_no_probation(tmp_path, monkeypatch):
    """The card vm_gone gives the gesture and says what it will do: no probation, nothing inherited."""
    _world(tmp_path, monkeypatch)
    card = _cards(reassert_gone.GONE_TYPE)[0]
    assert NO_PROBATION in card["reason"] and "same id" in card["reason"], card["reason"]


def test_a_probation_the_deleted_vm_had_stays_as_it_is_its_way_out_said(tmp_path, monkeypatch):
    """Reisolated during its probation, then deleted: the lift opens none and leaves the one it had as it was,
    giving the gesture that ends it (`glorfindel probation end`) — never resumed on a VM that is not there."""
    w = _world(tmp_path, monkeypatch)
    probation.prepare(WEB, verdict={"kind": "probation", "case": 0, "reason": "a restore read"},
                      incident={"isolated_at": "2026-12-07T10:00:00+00:00"})
    probation.confirm(WEB)
    before = probation.suspend(WEB, "reisolated")
    assert before and before["status"] == "suspended"
    res = _release(w)
    assert res.exit_code == 0 and NO_PROBATION in res.output, (res.output, res.exception)
    assert "glorfindel probation end rg-app1/web" in " ".join(res.output.split()), res.output   # ISO23c: wrapped
    assert probation.load(WEB) == before, "the probation it had, untouched"
    assert _probation_writes(w) == []


# ── Not proven: the probation as before ────────────────────────────────────────────────────────────────

def test_a_vm_there_lifted_by_the_cli_still_goes_into_probation(tmp_path, monkeypatch):
    """The VM there (its read finds it), lifted with no restore read (no vault configured): into probation,
    as before — the rule changed only for a deletion proven."""
    w = make_world(tmp_path, monkeypatch)
    w["mp"] = monkeypatch
    assert w["conn"].isolate_vm(WEB)["status"] == "isolated"
    res = _release(w)
    assert res.exit_code == 0 and "Isolation released" in res.output, (res.output, res.exception)
    assert NO_PROBATION not in res.output
    assert probation.load(WEB) is not None, "a VM there lifted without its probation"


def test_a_read_refused_or_throttled_is_no_proof_the_plan_keeps_the_probation(tmp_path, monkeypatch):
    """The VM's read refused (403) or throttled (429): maybe there — the plan of the lift (the CLI's, the
    reset's, the queue's) keeps the probation, never « VM deleted »."""
    for exc in (_error(HttpResponseError, 403, "(AuthorizationFailed) vm.get: no authorization"),
                throttled("vm.get")):
        w = _world(tmp_path, monkeypatch)
        _fail_vm_get(w, exc)
        lift = human_lift.plan(w["conn"], WEB)
        assert lift["probation"] is True and not any(NO_PROBATION in s for s in lift["said"]), (exc, lift)


def test_a_404_on_a_nic_of_a_vm_there_is_no_proof_the_plan_keeps_the_probation(tmp_path, monkeypatch):
    w = _isolated_nic_gone(tmp_path, monkeypatch)
    lift = human_lift.plan(w["conn"], WEB)
    assert lift["probation"] is True and not any(NO_PROBATION in s for s in lift["said"]), lift


def test_a_vm_created_again_under_its_id_is_no_proof_the_plan_keeps_the_probation(tmp_path, monkeypatch):
    """Deleted, then created again under the same id: its read finds it — the plan as for any VM there (the
    one recreated inherits no probation from the deleted one's lift: that lift opened none)."""
    w = _world(tmp_path, monkeypatch)
    f = w["fake"]
    f.add_vm("rg-app1", "web", [{"rg": "rg-app1", "name": "web-nic-2", "ips": ["10.0.0.5"],
                                 "subnet": next(iter(f.subnets.values()))["id"],
                                 "nsg": f.add_nsg("rg-app1", "nsg-web-nic-2")}])
    lift = human_lift.plan(w["conn"], WEB)
    assert lift["probation"] is True and not any(NO_PROBATION in s for s in lift["said"]), lift


# ── The reviews of ISO22b: taken_off and left, one per line ────────────────────────────────────────────

def test_the_cli_says_what_a_deleted_vms_release_took_off_one_per_line(tmp_path, monkeypatch):
    """Its state lost, the release finds its rules by their mark and takes them off (ISO22b): the CLI says
    each « <rg>/<nsg>/<rule> taken off » on its own line — not inside the raw result."""
    w = _world(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "console", Console(width=1000))          # one item, one line
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).unlink()
    res = _release(w)
    assert res.exit_code == 0 and "Isolation released" in res.output, (res.output, res.exception)
    lines = [ln.strip() for ln in res.output.splitlines()]
    assert sorted(ln.split("/")[-1].removesuffix(" taken off") for ln in lines if ln.endswith(" taken off")) == names
    assert "'taken_off'" not in res.output, res.output
    assert _ours(w) == []


def test_a_partial_release_of_a_deleted_vm_says_what_it_left(tmp_path, monkeypatch):
    """Its state unreadable (I3U): nothing taken off on a guess — each rule its mark proves said under `left`,
    now listed by the CLI with the rest of what stays (the review r2 of ISO22b: only `failed` was)."""
    w = _world(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "console", Console(width=1000))          # one item, one line
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text("{ not json")
    res = _release(w)
    assert res.exit_code == 2 and "partially released" in res.output, (res.output, res.exception)
    listed = " ".join(ln for ln in res.output.splitlines() if ln.strip().startswith("• "))
    assert names and all(f"{n} left:" in listed for n in names), (names, res.output)
    assert probation.load(WEB) is None


def test_release_said_takes_the_two_lists_out_of_the_result():
    from glorfindel.gestures import release_said
    rest, lines = release_said({"status": "released", "taken_off": ["rg/nsg/a"], "left": ["rg/nsg/b left: why"],
                                "failed": []})
    assert rest == {"status": "released", "failed": []}
    assert lines == ["rg/nsg/a taken off", "rg/nsg/b left: why"]
    assert release_said({"status": "released"}) == ({"status": "released"}, [])

