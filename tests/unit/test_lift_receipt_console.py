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


def test_receipt_said_is_bounded_and_takes_text_only():
    lines = lift_view.receipt_said({"lift": ["a", 3, None], "taken_off": [f"rg/nsg/r{i}" for i in range(20)],
                                    "left": ["x" * 1000], "probation": {"not": "text"}})
    said = lines["said"]
    assert len(said) == lift_view.SAID_LINES and said[-1] == "… and 11 more", said
    assert said[0] == "a" and lines["gone"] is False
    assert lift_view.receipt_said({"status": "released"}) == {} and lift_view.receipt_said(None) == {}
    long = lift_view.receipt_said({"left": ["y" * 1000]})["said"][0]
    assert len(long) == lift_view.SAID_CHARS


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


def test_the_page_says_a_release_without_lines_as_before():
    assert _toasts({"ok": True})[-1] == ["✓ Isolation released — vm-l is back online", 3000]
    assert _toasts({"error": "nope — detail"})[-1][0] == "✗ Release failed: nope — detail"


def test_the_page_says_a_reset_line_by_line():
    toasts = _toasts({"ok": True, "gone": True, "said": [NO_PROBATION]}, gesture="doRevert")
    assert toasts[-1][0] == f"✓ Revert complete — vm-l (VM deleted)\n• {NO_PROBATION}", toasts
    toasts = _toasts({"error": "reset incomplete — rg/nsg/a left: why", "said": ["rg/nsg/a left: why"]},
                     gesture="doRevert")
    assert toasts[-1][0] == "✗ Revert failed: reset incomplete\n• rg/nsg/a left: why", toasts
