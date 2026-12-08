"""ISO23d (#1874): the follow-ups of the cross-review of ISO23c — each finding reproduced first on the in-memory
Azure (fake_azure.py) with the real AzureConnector, by the CLI or by the queue.

- B1: `reset --from-azure` read its plan again under the lock, but a plan that read the VM deleted twice (the plan,
  then `again`) lifted the VM created again before the sweep — without probation. The sweep reads the VM (its
  preview did, before the confirmation): a plan « deleted » that reaches the write is never this VM's. Refused.
- B2: `vm_gone` read the last segment of any id as a VM's name: a NIC's id, an id without its leading slash (the
  subscription's guard saw none in it) or `…/web/` (no name: a 404) said « deleted » — a lift of a VM there,
  without probation. Now an id that is not a standalone VM's answers None (« can't tell »), before any read; the
  trailing slash is taken off.
- B4: the queue's reset of a deleted VM said the rules its release left, never those it took off: `taken_off` on
  its receipt, as a release's.
- P1: the bot cut a rule left at 400 characters before masking it: a subscription's id cut in its middle was no
  longer read, and its first characters showed. Now `masking.cut` (MSK3).

No Azure call, no model. Oracles: the rules on the in-memory Azure, its journal of writes, the probation on disk,
the receipt, the note written in the test's directory — never a marker of the code (A0).
"""
from __future__ import annotations

import json

import pytest
from click.testing import CliRunner
from rich.console import Console

from glorfindel import bot, cli, probation
from glorfindel.response import state as st
from glorfindel.response.state import _load_isolation_state

from .fake_azure import key, nic_id, subnet_id
from .test_action_queue_watch import WEB, _ask, _receipt, make_world
from .test_gone_vm_no_probation import NO_PROBATION
from .test_gone_vm_release import _ours, _world

DELETED_PLAN = "the plan reads the VM deleted, the sweep reads it: nothing lifted, run it again"


def _flat(text: str) -> str:
    return " ".join(text.split())


def _cli(w, monkeypatch, *args):
    import glorfindel.actions as actions
    monkeypatch.setattr(actions, "AzureConnector", lambda **_k: w["conn"])
    monkeypatch.setattr(cli, "console", Console(width=1000))
    return CliRunner().invoke(cli.cli, list(args))


def _writes(w) -> list[str]:
    """Each write the in-memory Azure sees from now on, by its operation."""
    seen: list[str] = []
    w["fake"].chaos = lambda op, phase, write: seen.append(op) if write and phase == "before" else None
    return seen


def _reads(w) -> list[str]:
    """Each call the in-memory Azure answers from now on, read or write."""
    seen: list[str] = []
    w["fake"].chaos = lambda op, phase, write: seen.append(op) if phase == "before" else None
    return seen


def _isolated(tmp_path, monkeypatch) -> dict:
    w = make_world(tmp_path, monkeypatch)
    assert w["conn"].isolate_vm(WEB)["status"] == "isolated"
    assert _ours(w), "the isolation's rules are on the in-memory Azure"
    return w


# ── B1: a plan « deleted » never lifts ───────────────────────────────────────────────────────────────

def _deleted_at(w, reads: set[int]) -> list[str]:
    """The VM deleted on the in-memory Azure for `vm_gone`'s reads numbered in `reads` (1: the plan, 2: the plan read
    again under the lock), there for every other read — the sweep's preview before the confirmation, and its preview
    under the lock: deleted, then created again under its id while the gesture runs (Codex's sequence)."""
    f, real, order = w["fake"], w["conn"].vm_gone, []
    vm = f.vms[key(WEB)]

    def vm_gone(rid):
        order.append(len(order) + 1)
        if order[-1] in reads:
            f.vms.pop(key(WEB), None)
        try:
            return real(rid)                 # the real connector's read, on the in-memory Azure
        finally:
            f.vms[key(WEB)] = vm
    w["conn"].vm_gone = vm_gone
    return order


def test_reset_from_azure_on_a_plan_read_deleted_twice_lifts_nothing(tmp_path, monkeypatch):
    """Codex's sequence: deleted at the plan and at its read under the lock, created again before the sweep's
    preview under the lock. The VM is there at the write: the plan of a deleted one is not its own — nothing
    taken off, nothing written, no probation, said; exit ≠ 0."""
    w = _isolated(tmp_path, monkeypatch)
    before, state = _ours(w), _load_isolation_state(WEB)
    order = _deleted_at(w, {1, 2})
    noted = []
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: noted.append(a))
    writes = _writes(w)
    res = _cli(w, monkeypatch, "reset", WEB, "--from-azure", "--yes")
    assert res.exit_code != 0, (res.output, res.exception)
    assert DELETED_PLAN in _flat(res.output), res.output
    assert len(order) == 2, "both plans read the VM deleted"
    assert _ours(w) == before and writes == [], (writes, _ours(w))
    assert probation.load(WEB) is None and _load_isolation_state(WEB) == state
    assert noted == [], "nothing done, nothing noted"
    assert "rule(s) removed" not in res.output


def test_reset_from_azure_on_a_plan_read_deleted_once_lifts_nothing_either(tmp_path, monkeypatch):
    """Deleted at the plan only: the plan read again under the lock finds it — « changed since the plan »."""
    w = _isolated(tmp_path, monkeypatch)
    before = _ours(w)
    _deleted_at(w, {1})
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    writes = _writes(w)
    res = _cli(w, monkeypatch, "reset", WEB, "--from-azure", "--yes")
    assert res.exit_code != 0 and "changed since the plan" in _flat(res.output), (res.output, res.exception)
    assert _ours(w) == before and writes == [] and probation.load(WEB) is None


def test_reset_from_azure_of_a_vm_really_deleted_writes_nothing(tmp_path, monkeypatch):
    """Deleted for good: the sweep's preview, before any plan, reads it — its error said, nothing written: a reset
    from Azure never reaches its write on a VM deleted, so a plan « deleted » there is never its own."""
    w = _isolated(tmp_path, monkeypatch)
    before = _ours(w)
    w["fake"].vms.pop(key(WEB))
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    writes = _writes(w)
    res = _cli(w, monkeypatch, "reset", WEB, "--from-azure", "--yes")
    assert res.exit_code != 0 and "not found" in res.output, (res.output, res.exception)
    assert _ours(w) == before and writes == []


def test_reset_from_azure_of_a_vm_there_still_lifts_into_probation(tmp_path, monkeypatch):
    """The VM read there by every read: the reset goes on, into probation — the refusal is the plan « deleted »'s
    alone."""
    w = _isolated(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    res = _cli(w, monkeypatch, "reset", WEB, "--from-azure", "--yes")
    assert res.exit_code == 0 and "rule(s) removed" in res.output, (res.output, res.exception)
    assert _ours(w) == [] or all(n.startswith("glorfindel-probation-") for n in _ours(w)), _ours(w)
    assert (probation.load(WEB) or {}).get("status") == "active", probation.load(WEB)


# ── B2: `vm_gone` answers for a VM's id only ─────────────────────────────────────────────────────────

OTHER_NO_SLASH = WEB.replace("/subscriptions/s/", "subscriptions/other/")


@pytest.mark.parametrize("rid", [
    nic_id("rg-app1", "web-nic"),                                  # a NIC's id: its name is no VM's
    OTHER_NO_SLASH,                                                # no leading slash: the subscription unread
    OTHER_NO_SLASH.replace("/web", "/ghost"),                      # the same, its homonym missing here
    "subscriptions/s/resourceGroups/rg-app1/providers/Microsoft.Compute/virtualMachines/ghost",
    WEB + "/overview",                                             # a segment after the name
    WEB + "//",
    "", None, 3,
], ids=["nic", "no-slash-other", "no-slash-other-missing", "no-slash-missing", "segment-after", "two-slashes",
        "empty", "none", "not-text"])
def test_vm_gone_of_an_id_that_is_no_vms_cant_tell_and_reads_nothing(tmp_path, monkeypatch, rid):
    """Never « deleted » (A0): None, before any read and before the subscription's guard."""
    w = make_world(tmp_path, monkeypatch)
    reads = _reads(w)
    assert w["conn"].vm_gone(rid) is None
    assert reads == [], reads


def test_vm_gone_takes_the_trailing_slash_off(tmp_path, monkeypatch):
    """`…/web/` names web: read there, False; deleted, True — its own read, never a read of no name."""
    w = make_world(tmp_path, monkeypatch)
    reads = _reads(w)
    assert w["conn"].vm_gone(WEB + "/") is False and reads == ["vm.get"], reads
    w["fake"].vms.pop(key(WEB))
    assert w["conn"].vm_gone(WEB + "/") is True


def _into_probation_under_its_id(w) -> None:
    """Lifted, into probation, kept under the VM's id — its ports read on the VM (none exposed from the Internet
    here: no rule to place), never « the VM's network cards cannot be read » of `…/web/`."""
    p = probation.load(WEB) or {}
    assert p.get("status") == "active" and p.get("resource_id") == WEB, p
    assert p["ports_rule"]["status"] == "not_needed", p["ports_rule"]
    assert _ours(w) == [], "the isolation's rules taken off the in-memory Azure"


def test_the_cli_release_of_a_vm_there_given_a_trailing_slash_lifts_into_probation(tmp_path, monkeypatch):
    """`glorfindel release <id>/ --yes` on an isolated VM there: into probation — never « VM deleted: no
    probation » (the read of `…/web/` named no VM, its 404 read as a deletion)."""
    w = _isolated(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    res = _cli(w, monkeypatch, "release", WEB + "/", "--yes")
    assert res.exit_code == 0, (res.output, res.exception)
    assert NO_PROBATION not in res.output, res.output
    _into_probation_under_its_id(w)


def test_the_queue_release_of_a_vm_there_given_a_trailing_slash_lifts_into_probation(tmp_path, monkeypatch):
    w = _isolated(tmp_path, monkeypatch)
    doc = _ask(w, "release_isolation", resource_id=WEB + "/")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "released", r
    assert not any(NO_PROBATION in s for s in r["result"].get("lift") or []), r["result"]
    _into_probation_under_its_id(w)


def test_the_queue_reset_of_a_vm_there_given_a_trailing_slash_lifts_into_probation(tmp_path, monkeypatch):
    """The queue's reset of `…/web/` on an isolated VM there: its state found under the VM's id, its rules taken
    off, into probation under that id — never « clean, nothing to reset » with the isolation left on Azure (the
    review r1 of ISO23d, finding 1)."""
    w = _isolated(tmp_path, monkeypatch)
    assert probation.load(WEB) is None
    doc = _ask(w, "reset", resource_id=WEB + "/")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "clean", r
    assert r["result"].get("note") != "nothing to reset", r["result"]
    assert _load_isolation_state(WEB) is None, "its state cleared"
    _into_probation_under_its_id(w)


# ── B4: the queue's reset says what it took off ──────────────────────────────────────────────────────

def test_the_queue_reset_of_a_deleted_vm_says_the_rules_it_took_off(tmp_path, monkeypatch):
    """Its state names none of its NICs: the release finds its rules by their mark and takes them off — the
    receipt names each (`taken_off`), as a release's does; the oracle is the in-memory Azure, before and after."""
    w = _world(tmp_path, monkeypatch)
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text(json.dumps({"resource_id": WEB}))
    before = _ours(w)
    doc = _ask(w, "reset")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "clean", r
    gone = sorted(set(before) - set(_ours(w)))
    assert gone and _ours(w) == [], (before, _ours(w))
    assert sorted(x.rsplit("/", 1)[-1] for x in r["result"]["taken_off"]) == gone, r["result"]
    assert all(x.startswith("rg-app1/nsg-web-nic/") for x in r["result"]["taken_off"]), r["result"]
    assert any(NO_PROBATION in s for s in r["result"]["lift"]), r["result"]


def test_the_queue_reset_left_partial_still_says_the_rules_it_took_off(tmp_path, monkeypatch):
    """A deleted VM whose kept state names another NIC of its (`known_nics`, a failed release's), attached since to
    a VM of the same name in another group: that NIC's rules stay, the release is partial — the reset `failed`,
    `partial`. The rules its mark proved on web-nic's NSG were taken off all the same: its receipt names each
    (`taken_off`), the oracle the in-memory Azure before and after (the review r1 of ISO23d, finding 4)."""
    w = _world(tmp_path, monkeypatch)
    f = w["fake"]
    kept = nic_id("rg-app1", "web-nic-old")
    f.add_vm("rg-app2", "web", [{"rg": "rg-app1", "name": "web-nic-old", "ips": ["10.0.0.9"],
                                 "subnet": subnet_id("rg-net", "vnet-hub", "app")}])
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text(json.dumps({"resource_id": WEB, "known_nics": [kept]}))
    before = _ours(w)
    doc = _ask(w, "reset")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "failed" and r["result"]["status"] == "partial", r
    assert any("web-nic-old" in x for x in r["result"]["failed"]), r["result"]
    gone = sorted(set(before) - set(_ours(w)))
    assert gone and _ours(w) == [], (before, _ours(w))
    assert sorted(x.rsplit("/", 1)[-1] for x in r["result"]["taken_off"]) == gone, r["result"]
    assert all(x.startswith("rg-app1/nsg-web-nic/") for x in r["result"]["taken_off"]), r["result"]


def test_the_queue_reset_of_a_vm_there_carries_no_taken_off(tmp_path, monkeypatch):
    """A VM there: its release lifts by its state — nothing taken off by a mark, no `taken_off` invented."""
    w = _isolated(tmp_path, monkeypatch)
    doc = _ask(w, "reset")
    w["q"].poll()
    r = _receipt(w, doc)
    assert r["state"] == "done" and r["result"]["status"] == "clean", r
    assert "taken_off" not in r["result"], r["result"]


def test_the_cli_reset_of_a_deleted_vm_says_the_rules_it_took_off(tmp_path, monkeypatch):
    w = _world(tmp_path, monkeypatch)
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text(json.dumps({"resource_id": WEB}))
    before = _ours(w)
    monkeypatch.setattr(cli, "_record_manual_action", lambda *a, **k: None)
    res = _cli(w, monkeypatch, "reset", WEB, "--yes")
    assert res.exit_code == 0, (res.output, res.exception)
    assert before and _ours(w) == []
    for n in before:
        assert f"rg-app1/nsg-web-nic/{n} taken off" in res.output, res.output


# ── P1: the bot cuts after the mask can read it ──────────────────────────────────────────────────────

GUID = "0123abcd-4567-89ef-0123-456789abcdef"      # a documentation id, no subscription's


def test_the_bots_line_of_a_rule_left_never_shows_a_piece_of_a_subscriptions_id():
    """A rule left that names « The subscription '<id>' could not be found », its cut at 400 characters falling at
    every position: the bot's words, masked as the bot masks them, never show a piece of that id."""
    rid = WEB.replace("/subscriptions/s/", f"/subscriptions/{GUID}/")
    tpl = f"rg/nsg/rule left: Azure refused it: (SubscriptionNotFound) The subscription '{GUID}' could not be found."
    for pad in range(0, 420):
        line = "p" * pad + tpl
        code, said = bot._receipt_text("r-000001-x", {"receipt": {"state": "done", "result": {
            "status": "released_left", "left": [line]}}})
        out = bot._masked(said, {"resource_id": rid})
        assert code == 0 and "rule(s) left in place" in out, out
        pieces = [GUID[i:i + 6] for i in range(len(GUID) - 5)]
        assert not any(p in out for p in pieces), (pad, out[-120:])
