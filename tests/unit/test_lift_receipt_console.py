"""ISO23c (#1853, the review of ISO23b): the console says a lift's receipt — what the watch did of a release or
a reset by a button: the plan's lines (« VM deleted: no probation »), the rules a deleted VM's release took off
(`taken_off`) and those it left (`left`, on a partial release too), what stays in place, the probation's line.
Before, the page said « released — back online » or the receipt's reason cut at 600 characters, and nothing of
`taken_off`.

The receipts are the watch's own, on the in-memory Azure (fake_azure.py); the page's functions run as they are
(js_engine). No Azure, no network, no model.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

import eregion_console.api as api  # noqa: E402
from eregion_console import lift_view  # noqa: E402
from glorfindel import human_lift  # noqa: E402
from glorfindel.response import state as st  # noqa: E402

from . import js_engine  # noqa: E402
from .test_action_queue_watch import WEB, _ask, _receipt  # noqa: E402
from .test_gone_vm_no_probation import NO_PROBATION  # noqa: E402
from .test_gone_vm_recreated import _refused  # noqa: E402
from .test_gone_vm_release import _ours, _world  # noqa: E402

JS = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")


def _answered(w, verb: str) -> dict:
    """The console's answer to the watch's receipt of `verb` (``_queue_answer``, what ``_settle`` returns)."""
    doc = _ask(w, verb)
    w["q"].poll()
    r = _receipt(w, doc)
    return api._queue_answer({"request": doc["id"], "state": r["state"], "receipt": r})


# ── The server: the receipt said, line by line ──────────────────────────────────────────────────────

def test_a_deleted_vms_release_says_each_rule_it_took_off(tmp_path, monkeypatch):
    """Its state lost: the release finds its rules by their mark and takes them off — the answer says each
    « <rg>/<nsg>/<rule> taken off » and « VM deleted: no probation », and that the VM is deleted. (The queue
    lifts only an isolation the watch holds: the receipt is the release's own result, as the watch writes it.)"""
    w = _world(tmp_path, monkeypatch)
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).unlink()
    lift = human_lift.plan(w["conn"], WEB)
    result = {**w["conn"].release_isolation(WEB), "lift": lift["said"][:4], "probation": ""}
    assert result["status"] == "released" and result.get("taken_off"), result
    got = api._queue_answer({"request": "r", "state": "done", "receipt": {
        "state": "done", "verb": "release_isolation", "resource_id": WEB, "result": result}})
    assert got.get("ok") and got["gone"] is True, got
    taken = [s for s in got["said"] if s.endswith(" taken off")]
    assert names and sorted(s.removesuffix(" taken off").rsplit("/", 1)[-1] for s in taken) == names, got["said"]
    assert any(s.startswith(NO_PROBATION) for s in got["said"]), got["said"]


def test_a_deleted_vms_partial_release_says_each_rule_it_left(tmp_path, monkeypatch):
    """Its state unreadable: nothing taken off on a guess — a failure whose answer says each rule left, out of
    the raw result (the receipt's reason was cut at 600 characters)."""
    w = _world(tmp_path, monkeypatch)
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text("{ not json")
    got = _answered(w, "release_isolation")
    assert not got.get("ok") and got["error"].startswith("released in part"), got
    said = " ".join(got["said"])
    assert names and all(f"{n} left:" in said for n in names), got["said"]


def test_a_deleted_vms_reset_says_its_plan(tmp_path, monkeypatch):
    w = _world(tmp_path, monkeypatch)
    got = _answered(w, "reset")
    assert got.get("ok") and got["gone"] is True and any(s.startswith(NO_PROBATION) for s in got["said"]), got


def test_a_deleted_vms_partial_reset_says_what_stays_and_its_plan(tmp_path, monkeypatch):
    w = _world(tmp_path, monkeypatch)
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text("{ not json")
    got = _answered(w, "reset")
    assert any(s.startswith(NO_PROBATION) for s in got["said"]), got["said"]
    assert not got.get("ok") and got["error"].startswith("reset incomplete"), got
    assert all(any(f"{n} left:" in s for s in got["said"]) for n in names), got["said"]


def _gesture(rule: str) -> str:
    return f"(az network nsg rule delete -g rg-app1 --nsg-name nsg-web-nic -n {rule})"


def test_a_deleted_vms_reset_by_the_queue_says_each_rule_it_took_off(tmp_path, monkeypatch):
    """ISO23d (B4): the queue's reset of a deleted VM whose state names none of its NICs — its release takes its
    rules off by their mark; the watch's own receipt carries them (`taken_off`), the answer says each, as a
    release's. Oracle: the in-memory Azure's rules before and after."""
    w = _world(tmp_path, monkeypatch)
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text(json.dumps({"resource_id": WEB}))
    names = sorted(_ours(w))
    got = _answered(w, "reset")
    assert got.get("ok") and got["gone"] is True and _ours(w) == [], got
    taken = [s for s in got["said"] if s.endswith(" taken off")]
    assert names and sorted(s.removesuffix(" taken off").rsplit("/", 1)[-1] for s in taken) == names, got["said"]


def test_a_deleted_vms_reset_with_rules_left_says_each_with_its_gesture_whole(tmp_path, monkeypatch):
    """Released, Azure refusing the deletes (Q31 A: the reset done): each rule left said — its lines run past
    the toast's bound, cut in the middle (the why, « … »), never at the end: the command that takes it off whole
    (the review r1 of ISO23c, finding 2). The lines are the watch's own, out of the in-memory Azure."""
    w = _world(tmp_path, monkeypatch)
    names = _refused(w)
    doc = _ask(w, "reset")
    w["q"].poll()
    r = _receipt(w, doc)
    raw = r["result"]["left"]
    assert names and all(len(" ".join(x.split())) > 300 for x in raw), raw   # the bound bites (ISO23d m1: the documented bound, written)
    got = api._queue_answer({"request": doc["id"], "state": r["state"], "receipt": r})
    assert got.get("ok") and got["gone"] is True, got
    for n in names:
        line = next(s for s in got["said"] if s.startswith(f"rg-app1/nsg-web-nic/{n} left: "))
        assert " … " in line and line.endswith(_gesture(n) + ", or run the release again"), line
        assert len(line) <= 300, line


def test_a_deleted_vms_partial_reset_keeps_each_rules_gesture_whole(tmp_path, monkeypatch):
    w = _world(tmp_path, monkeypatch)
    names = sorted(_ours(w))
    st._state_file(st._ISOLATION_STATE_DIR, WEB).write_text("{ not json")
    got = _answered(w, "reset")
    for n in names:
        line = next(s for s in got["said"] if s.startswith(f"rg-app1/nsg-web-nic/{n} left: "))
        assert _gesture(n) in line, line


def test_receipt_said_is_bounded_and_takes_text_only():
    lines = lift_view.receipt_said({"lift": ["a", 3, None], "taken_off": [f"rg/nsg/r{i}" for i in range(20)],
                                    "left": ["x" * 1000], "probation": {"not": "text"}})
    said = lines["said"]
    assert len(said) == 12 and said[-1] == "… and 11 more", said
    assert said[0] == "a" and lines["gone"] is False
    assert lift_view.receipt_said({"status": "released"}) == {} and lift_view.receipt_said(None) == {}
    long = lift_view.receipt_said({"left": ["y" * 1000]})["said"][0]
    assert len(long) == 300 and long.endswith("…"), long     # a line cut says it
    assert lift_view.receipt_said({"left": ["z" * 300]})["said"][0] == "z" * 300   # whole: never marked


_NIC = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Network/networkInterfaces/web-nic"
_AGAIN = ", or run the release again"         # what gone_left._left writes after the gesture


def _rule_left(rg: str, nsg: str, rule: str, why: str = "Azure refused the delete: " + "w" * 400) -> str:
    """A rule `left`, as the watch writes it (gone_left._left, the real code) — never a line built by hand."""
    from glorfindel.providers.azure.gone_left import _left
    return _left(f"{rg}/{nsg}/{rule}", _NIC, "web", why)


def test_a_rule_lefts_line_whose_end_runs_past_the_bound_keeps_it_whole_after_60_characters():
    """ISO23d (m1; the review r1 of ISO23d, finding 2): the bound the doc writes (docs/design/levee-probation.md
    §3.4) — at most 300 characters, save a line whose end from its gesture (the gesture and « , or run the release
    again ») runs past 237 characters: then at most 60 + 3 + that end. Azure's longest names (a group of 90, an
    NSG and a rule of 80): a gesture of 298, an end of 324, a line of 387. Written, never read from the module."""
    line = _rule_left("g" * 90, "n" * 80, "r" * 80)
    gesture = f"(az network nsg rule delete -g {'g' * 90} --nsg-name {'n' * 80} -n {'r' * 80})"
    assert len(gesture) == 298 and line.endswith(gesture + _AGAIN)
    said = lift_view.receipt_said({"left": [line]})["said"][0]
    assert len(said) == 387, len(said)
    assert said == "g" * 60 + " … " + gesture + _AGAIN, said


def test_a_rule_lefts_line_runs_past_300_from_a_gesture_of_212_characters():
    """The threshold, in the real format: a gesture of 211 characters (an end of 237) keeps the line at 300 at most,
    one of 212 (an end of 238) makes it 301 — 60 + 3 + 238."""
    for k, gesture_len, said_len in ((161, 211, 300), (162, 212, 301)):
        line = _rule_left("g", "n", "r" * k)
        tail = line[line.rfind("(az network nsg rule delete"):]
        assert len(tail) == gesture_len + 26 and tail.endswith(_AGAIN), (k, len(tail))
        said = lift_view.receipt_said({"left": [line]})["said"][0]
        assert len(said) == said_len and said.endswith(tail), (k, len(said), said)


def test_a_reason_that_names_the_gesture_bare_ends_on_it_whole():
    """A reason that names the gesture bare (`_gone_nic_check`'s: a NIC on a VM of the same name) has it completed
    in place: the line ends on the gesture — 60 + 3 + 298 with Azure's longest names."""
    line = _rule_left("g" * 90, "n" * 80, "r" * 80, why="kept on rg-x/web, " + "w" * 300 + " (az network nsg rule delete)")
    gesture = f"(az network nsg rule delete -g {'g' * 90} --nsg-name {'n' * 80} -n {'r' * 80})"
    said = lift_view.receipt_said({"left": [line]})["said"][0]
    assert len(said) == 361 and said == "g" * 60 + " … " + gesture, said


# ── The page: doRelease and doRevert run as they are ────────────────────────────────────────────────

_FNS = js_engine.take(JS, "_cliTail", "_liftSaid", "_liftFailed", "doRelease", "doRevert")

_HARNESS = r"""
const toasts = [];
const toast = (t, ms) => toasts.push([t, ms]);
const _guardReadOnly = () => false;
const _pendingActions = new Set();
const renderInfra = () => {}, refreshState = () => {};
const _seg = s => s;
const _post = async url => ({ json: async () => (ANSWER) });
const _settled = async d => d;
FNS
(async () => { await GESTURE('vm-l', ''); emit(JSON.stringify(toasts)); })();
"""


def _toasts(answer: dict, gesture: str = "doRelease") -> list:
    return json.loads(js_engine.run(_HARNESS.replace("ANSWER", json.dumps(answer)).replace("FNS", _FNS)
                                    .replace("GESTURE", gesture)))


def test_the_page_says_a_deleted_vms_release_line_by_line_as_text():
    hostile = '<img src=x onerror="alert(1)">'
    toasts = _toasts({"ok": True, "gone": True, "said": [f"{NO_PROBATION} (its own read answers not found)",
                                                         f"rg/nsg/{hostile} taken off"]})
    text, ms = toasts[-1]
    assert text.startswith("✓ Isolation lifted — vm-l is deleted\n• VM deleted: no probation"), text
    assert f"• rg/nsg/{hostile} taken off" in text.split("\n"), text   # as text: the toast writes textContent
    assert "back online" not in text and ms >= 10000
    toast = JS.split("function toast(msg", 1)[1].split("\n}\n", 1)[0]
    assert "el.textContent = msg" in toast and "innerHTML" not in toast


def test_the_page_says_a_partial_release_its_reason_head_and_each_rule_left():
    toasts = _toasts({"error": "released in part: rules still in place — rg/nsg/a left: why; rg/nsg/b left: why",
                      "said": ["rg/nsg/a left: why", "rg/nsg/b left: why"]})
    text, _ = toasts[-1]
    assert text.split("\n") == ["✗ Release failed: released in part: rules still in place",
                                "• rg/nsg/a left: why", "• rg/nsg/b left: why"], text


def test_the_page_keeps_a_held_lifts_reason_whole(monkeypatch):
    """A lift held before the gesture (`prepare`'s NotPrepared, the queue's `held`: its `said` is the plan): its
    reason carries a « — » of its own, and its end is the gesture — never cut there (finding 5)."""
    from glorfindel import probation

    class Conn:
        dry_run = False
    lift = {"probation": True, "verdict": None, "incident": {}, "said": ["Lift into probation: a restore read"]}
    monkeypatch.setattr(probation, "place_ports", lambda *a, **k: "the ports rule could not be placed (refused)")
    with pytest.raises(human_lift.NotPrepared) as exc:
        human_lift.prepare(WEB, lift, "queue:test", Conn())
    why = str(exc.value)
    assert " — " in why and why.endswith("run it again to read it anew)"), why
    for gesture in ("doRelease", "doRevert"):
        text = _toasts({"error": why, "said": lift["said"]}, gesture=gesture)[-1][0]
        assert text.split("\n")[0].endswith(why) and text.split("\n")[1:] == ["• Lift into probation: a restore read"], text


def test_the_page_says_a_release_without_lines_as_before():
    assert _toasts({"ok": True})[-1] == ["✓ Isolation released — vm-l is back online", 3000]
    assert _toasts({"error": "nope — detail"})[-1][0] == "✗ Release failed: nope — detail"


def test_the_page_says_a_reset_line_by_line():
    toasts = _toasts({"ok": True, "gone": True, "said": [NO_PROBATION]}, gesture="doRevert")
    assert toasts[-1][0] == f"✓ Revert complete — vm-l (VM deleted)\n• {NO_PROBATION}", toasts
    toasts = _toasts({"error": "reset incomplete — rg/nsg/a left: why", "said": ["rg/nsg/a left: why"]},
                     gesture="doRevert")
    assert toasts[-1][0] == "✗ Revert failed: reset incomplete\n• rg/nsg/a left: why", toasts


def test_the_page_never_says_clean_of_a_reset_that_left_rules(tmp_path, monkeypatch):
    """The review r2 of ISO23c, finding 2: rules left, the VM not read deleted by the plan (its read unreadable, or
    deleted after it) — the toast never says « is clean ». The answer is the server's, out of the watch's receipt."""
    w = _world(tmp_path, monkeypatch)
    names = _refused(w)
    got = _answered(w, "reset")
    assert names and got.get("ok") and got["left"] is True, got
    text = _toasts({**got, "gone": False}, gesture="doRevert")[-1][0]
    assert "is clean" not in text and text.startswith("✓ Revert complete — vm-l: the rules said stay in place"), text
    assert _toasts({"ok": True, "said": [NO_PROBATION], "left": False}, gesture="doRevert")[-1][0].startswith(
        "✓ Revert complete — vm-l is clean"), "no rule left: clean, as before"
