"""DRL1b (#613; docs/design/drill-banc.md §4.2): the drill of the week judged on Imladris — each
occurrence's verdict by the code, its alert and its mention exactly as §4.2's table; the absence alarm
armed on its four conditions only; the pull that lists the drill's blobs (the permit judged by the
listing); the bot's thread; the console's « Weekly drill » line and the tile of the last proof.

Built on the drill as this host's image holds it (``drills/banc-hebdo.yaml``): its hour and its
fingerprint are read from it, never written here. What the pull saw, the pulse, Orodruin's status,
the run's report and the watch's cycle are written as Imladris would hold them. No Azure, no model, a
throwaway HOME (the conftest), a false clock (``now``), a false channel (``get``), a false bot.

The table of §4.2, copied: ``MENTIONS`` below — each state, and each refusal code, its mention.
"""
from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from eregion_core import drill as dr
from eregion_core import drill_arming as da
from eregion_core import exercise_channel as xc
from glorfindel import drill_watch as dw

DRILL = "banc-hebdo"
SUB = "00000000-0000-0000-0000-000000000000"
VM = f"/subscriptions/{SUB}/resourceGroups/rg-bench/providers/Microsoft.Compute/virtualMachines/vm-one"
REQ = "r-20261117T190000Z-abc123"
RUN = "20261117T190100Z-ab12"
COPY, SHA = dr.loaded(dr.shipped_dir() / f"{DRILL}.yaml", dr.SHIPPED)
EXPERIMENT = COPY.wires[0].experiment
AT = COPY.schedule.occurrence(datetime(2026, 11, 20, tzinfo=timezone.utc))
ARMED_AT = AT - timedelta(days=5)
OTHER_SHA = "f" * 64

# §4.2, copied: (state, refusal code) → whether its alert mentions the role.
MENTIONS = {
    ("missed", ""): True, ("not_run", ""): True, ("self_disarmed", ""): True,
    ("proof", ""): False, ("skipped", ""): False, ("stopped", ""): False, ("rearm_expected", ""): False,
    **{("refused", c): True for c in ("passive", "not_placed", "not_bench", "off_schedule", "too_soon",
                                      "permit_mismatch", "already_played")},
    **{("refused", c): False for c in ("drill_changed", "no_permit")},
}


class World:
    """What reached Imladris of the drill: the last pull's sight, the pulse kept, Orodruin's status of the
    occurrence's request, its run's report and the watch's decision on it."""

    def __init__(self, root: Path):
        self.root = root
        self.oro = root / "glorfindel" / "orodruin"
        self.oro.mkdir(parents=True)
        self.history: dict = {}
        self.previous: dict = {}
        self.pulled_at: datetime | None = None      # None: the last pull is a minute before the judge
        self.rhythm: dict | None = None             # the rhythm armed (DRL2c): in the permit and the pulse
        self._pulse = None
        self.seen()
        self.pulse()

    def seen(self, *, listed=True, permit=True, permit_doc=None, permit_why="", pulse_listed=True,
             pulse_why="", modified=None, unread_since="", why="", last_listed=None) -> None:
        doc = permit_doc if permit_doc is not None else {"drill": DRILL, "sha256": SHA, "armed_at": ARMED_AT.isoformat(),
                                                         **(self.rhythm or {})}
        self._seen = {"listed": listed, "why": why, "listed_at": "", "unread_since": unread_since,
                      "permit": {"listed": permit, "doc": doc if permit and not permit_why else None,
                                 "why": permit_why, "last_listed": last_listed.isoformat() if last_listed else ""},
                      "pulse": {"listed": pulse_listed, "why": pulse_why,
                                "modified": (modified or AT + timedelta(minutes=20)).isoformat()}}
        self.write(AT + timedelta(hours=1))

    def pulse(self, *, state="armed", reason="", sha=SHA, drill=DRILL, last=None, at=None, rhythm=...) -> None:
        self._pulse = da.pulse(state=state, reason=reason, drill=drill, sha256=sha,
                               next_at=(AT + timedelta(days=7)).isoformat(), last=last, image="commit 0123abc",
                               at=(at or AT + timedelta(minutes=20)).isoformat(),
                               rhythm=self.rhythm if rhythm is ... else rhythm)
        self.write(AT + timedelta(hours=1))

    def no_pulse(self) -> None:
        self._pulse = None
        self.write(AT + timedelta(hours=1))

    def write(self, at: datetime) -> None:
        seen = {**self._seen, "at": at.isoformat(), "pulse": {**self._seen["pulse"], "doc": self._pulse}}
        (self.oro / xc.SEEN_FILE).write_text(json.dumps(seen))

    @staticmethod
    def last(state="played", code="", occurrence=AT, request=REQ) -> dict:
        return {"at": (occurrence + timedelta(minutes=20)).isoformat(), "occurrence": occurrence.isoformat(),
                "state": state, "code": code, "request": request if state not in ("refused",) or request else ""}

    def played(self, *, detection="detected", decision=True, status=True, state="finished") -> None:
        self.pulse(last=self.last())
        if status:
            doc = {"request": REQ, "state": state, "at": (AT + timedelta(minutes=20)).isoformat(), "codes": [],
                   "wires": [{"rank": 1, "state": "done", "code": "", "runs": [RUN], "result": detection}],
                   "drill": {"name": DRILL, "sha256": SHA, "occurrence": AT.isoformat()}}
            (self.oro / "requests").mkdir(exist_ok=True)
            (self.oro / "requests" / f"{REQ}.json").write_text(json.dumps(doc))
        t0 = AT + timedelta(minutes=2)
        m = {"run_format": 1, "kind": "technique", "injector": "annatar", "experiment_id": EXPERIMENT,
             "resource_id": VM, "request": REQ, "attack_time": t0.isoformat(), "detection": detection,
             "detection_latency_s": 120 if detection == "detected" else None}
        (self.root / "glorfindel" / f"{RUN}.json").write_text(json.dumps(
            {"scenario": "s", "run_id": RUN, "mitre": EXPERIMENT, "result": "PASS", "metrics": m,
             "thresholds": {}, "checks": {}}))
        if decision:
            seen_at = t0 + timedelta(seconds=120)
            rec = {"timestamp": seen_at.isoformat(), "action": "snapshot",
                   "signal": {"event": "detection", "ttp": EXPERIMENT, "timestamp": seen_at.isoformat(),
                              "resource_id": VM}}
            path = self.root / "glorfindel" / "watch-rule-1_debug.jsonl"
            path.write_text(json.dumps(rec) + "\n")
            os.utime(path, (seen_at.timestamp() + 30, seen_at.timestamp() + 30))

    def judge(self, now: datetime | None = None, **kw) -> dict:
        now = now or AT + timedelta(hours=4)
        self.write(self.pulled_at or now - timedelta(minutes=1))
        src = dw.Sources(self.root, channel=True, history=self.history, previous=self.previous, **kw)
        return dw.judge(src, now)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path / "runs")


def said(v: dict) -> tuple:
    return v["state"], v["code"], v["mention"]


# ── Each state of §4.2, and its mention ─────────────────────────────────────────────────────

def test_a_proof_detected_and_the_decision_attached_a_line_without_mention(world):
    world.played()
    v = world.judge()
    assert said(v) == ("proof", "", False)
    assert (v["drill"], v["occurrence"], v["armed"], v["request"]) == (DRILL, AT.isoformat(), "armed", REQ)
    assert v["next"] == (AT + timedelta(days=7)).isoformat()


def test_detected_without_the_decision_attached_is_no_proof(world):
    world.played(decision=False)
    assert world.judge(AT + timedelta(hours=1))["state"] == "waiting"     # the decision may still come
    assert said(world.judge()) == ("unknown", "unattached", False)


def test_missed_a_regression_with_a_mention(world):
    world.played(detection="missed", decision=False)
    assert said(world.judge()) == ("missed", "missed", True)


def test_unknown_without_mention_the_first_time_with_one_two_in_a_row(world):
    world.played(detection="unknown", decision=False)
    assert said(world.judge()) == ("unknown", "unknown", False)
    world.history[(AT - timedelta(days=7)).isoformat()] = {"state": "unknown", "code": "unknown"}
    assert said(world.judge()) == ("unknown", "unknown", True)
    world.history[(AT - timedelta(days=7)).isoformat()] = {"state": "proof", "code": ""}
    assert world.judge()["mention"] is False


def test_unknown_twice_in_a_row_across_two_passes_of_the_watch(world, tmp_path):
    world.played(detection="unknown", decision=False)
    world.write(AT + timedelta(hours=4) - timedelta(minutes=1))
    dw.refresh(world.root, now=AT + timedelta(hours=4), channel=True)
    assert dw.load()["current"]["mention"] is False
    later = AT + timedelta(days=7)
    world.seen(modified=later + timedelta(minutes=20))
    world.pulse(last=World.last(occurrence=later), at=later + timedelta(minutes=20))
    doc = json.loads((world.oro / "requests" / f"{REQ}.json").read_text())
    doc["drill"]["occurrence"] = later.isoformat()
    (world.oro / "requests" / f"{REQ}.json").write_text(json.dumps(doc))
    world.write(later + timedelta(hours=4) - timedelta(minutes=1))
    v = dw.refresh(world.root, now=later + timedelta(hours=4), channel=True)
    assert said(v) == ("unknown", "unknown", True)
    assert dw.load()["history"][AT.isoformat()]["state"] == "unknown"


@pytest.mark.parametrize(("code", "mentioned"), [(c, m) for (s, c), m in MENTIONS.items() if s == "refused"]
                         + [("watch", False), ("busy", False), ("not_eligible", True), ("over_cap", True)])
def test_refused_its_mention_by_its_code_as_the_table(world, code, mentioned):
    world.pulse(last=World.last("refused", code))
    assert said(world.judge()) == ("refused", code, mentioned)


@pytest.mark.parametrize(("state", "code"), [("skipped", "isolated"), ("skipped", "not_ready"), ("stopped", "stopped")])
def test_skipped_and_stopped_alert_without_mention(world, state, code):
    world.pulse(last=World.last(state, code))
    assert said(world.judge()) == (state, code, False)


def test_an_occurrence_that_broke_is_unknown_said(world):
    world.pulse(last=World.last("failed", "crashed"))
    assert said(world.judge()) == ("unknown", "crashed", False)


def test_the_table_copied_holds_for_every_state():
    for (state, code), mentioned in MENTIONS.items():
        assert dw.mention(state, code) is mentioned, (state, code)
    assert set(dw.REFUSED_MENTION) <= {c for (s, c), m in MENTIONS.items() if s == "refused" and m}
    assert dw.mention("unknown") is False and dw.mention("unknown", previous="unknown") is True
    # Without a rhythm read, the channel unread mentions after DRL1's eight days (DRL2d: the rhythm's).
    assert dw.mention("channel_unread", unread_s=8 * 86400 - 1) is False
    assert dw.mention("channel_unread", unread_s=8 * 86400) is True


# ── The absence alarm: its four conditions, one by one ───────────────────────────────────────

def test_not_run_when_everything_agrees_and_no_status_two_hours_after(world):
    assert world.judge(AT + timedelta(hours=1, minutes=59))["state"] == "waiting"
    assert said(world.judge(AT + timedelta(hours=2, minutes=1))) == ("not_run", "no_status", True)


def test_orodruin_silent_drill_json_older_than_eight_days(world):
    world.seen(modified=AT - timedelta(days=9))
    assert said(world.judge(AT + timedelta(minutes=30))) == ("not_run", "silent", True)
    world.seen(modified=AT - timedelta(days=7))
    assert world.judge(AT + timedelta(minutes=30))["state"] == "waiting"


def test_the_channel_unread_arms_neither_not_run_nor_rearm_expected(world):
    world.seen(listed=False, why="HTTP 503", unread_since=(AT - timedelta(days=1)).isoformat())
    v = world.judge(AT + timedelta(hours=5))
    assert said(v) == ("channel_unread", "unread", False)
    world.pulse(sha=OTHER_SHA)                          # a fingerprint this host does not have: still unread
    assert world.judge(AT + timedelta(hours=5))["state"] == "channel_unread"


def test_the_channel_unread_eight_days_in_a_row_mentions(world):
    world.seen(listed=False, why="HTTP 503", unread_since=(AT - timedelta(days=8)).isoformat())
    assert said(world.judge(AT + timedelta(hours=1))) == ("channel_unread", "unread", True)


def test_no_permit_listed_and_drill_json_armed_rearm_expected_never_not_run(world):
    world.seen(permit=False)
    (world.oro / "drill-permit.json").write_text(json.dumps(          # a copy on disk: never believed
        {"drill": DRILL, "sha256": SHA, "armed_at": ARMED_AT.isoformat()}))
    assert said(world.judge(AT + timedelta(hours=5))) == ("rearm_expected", "no_permit", False)


def test_drill_json_disarmed_by_the_operator_or_the_kill_says_nothing(world):
    for reason in ("operator", "killed"):
        world.seen(permit=False)
        world.pulse(state="disarmed", reason=reason)
        v = world.judge(AT + timedelta(hours=5))
        assert (v["state"], v["code"]) == ("disarmed", reason) and v["state"] in dw.QUIET


def test_the_permit_present_and_drill_json_disarmed_self_disarmed(world):
    world.pulse(state="disarmed", reason="operator")
    assert said(world.judge(AT + timedelta(hours=5))) == ("self_disarmed", "operator", True)


def test_never_armed_says_nothing(world):
    world.seen(permit=False)
    world.no_pulse()
    v = world.judge(AT + timedelta(hours=5))
    assert (v["state"], v["code"], v["drill"]) == ("disarmed", "never armed", DRILL)


@pytest.mark.parametrize("which", ["permit", "pulse"])
def test_a_fingerprint_imladris_does_not_have_rearm_expected(world, which):
    if which == "permit":
        world.seen(permit_doc={"drill": DRILL, "sha256": OTHER_SHA, "armed_at": ARMED_AT.isoformat()})
    else:
        world.pulse(sha=OTHER_SHA)
    assert said(world.judge(AT + timedelta(hours=5))) == ("rearm_expected", "fingerprint", False)


def test_the_hour_and_the_fingerprint_are_this_hosts_copy_never_the_instances(world, tmp_path, monkeypatch):
    """The copy of this image (``load_file(…, SHIPPED)``), never ``drill.find``: a drill of the console
    named as the shipped one, whose fingerprint the channel announces, never stands in for it."""
    other = tmp_path / "instance"
    other.mkdir()
    body = (dr.shipped_dir() / f"{DRILL}.yaml").read_text().replace("19:00", "07:00")
    (other / f"{DRILL}.yaml").write_text(body)
    monkeypatch.setenv(dr.DRILLS_ENV, str(other))
    fake = dr.fingerprint(body.encode())
    world.seen(permit_doc={"drill": DRILL, "sha256": fake, "armed_at": ARMED_AT.isoformat()})
    world.pulse(sha=fake)
    v = world.judge(AT + timedelta(hours=5))
    assert said(v) == ("rearm_expected", "fingerprint", False)
    assert v["occurrence"] == AT.isoformat()            # 19:00, the shipped copy's hour


def test_a_release_that_changes_the_drill_rearm_expected_not_not_run(world, tmp_path):
    changed = tmp_path / "drills"
    changed.mkdir()
    (changed / f"{DRILL}.yaml").write_text((dr.shipped_dir() / f"{DRILL}.yaml").read_text()
                                           .replace('at: "19:00"', 'at: "20:00"'))
    v = world.judge(AT + timedelta(hours=5), drills_dir=changed)
    assert said(v) == ("rearm_expected", "fingerprint", False)


def test_drill_changed_on_orodruin_rearm_expected_at_once_the_slots_refusal_kept(world):
    """The occurrence refused by drill_changed, the permit still there: « re-arm expected » said at once
    (DRL2d), the slot's own word kept beside it — never a refusal that hides the re-arming."""
    world.pulse(state="disarmed", reason="drill_changed", last=World.last("refused", "drill_changed"))
    v = world.judge(AT + timedelta(hours=5))
    assert said(v) == ("rearm_expected", "drill_changed", False)
    assert v["slot"] == {"state": "refused", "code": "drill_changed"} and "refused · drill_changed" in v["said"]
    world.pulse(state="disarmed", reason="drill_changed")
    v = world.judge(AT + timedelta(hours=5))
    assert said(v) == ("rearm_expected", "drill_changed", False) and v["slot"] is None


def test_armed_after_the_occurrence_waits_for_the_next(world):
    world.seen(permit_doc={"drill": DRILL, "sha256": SHA, "armed_at": (AT + timedelta(minutes=5)).isoformat()})
    world.pulse(at=AT + timedelta(minutes=6))
    assert world.judge(AT + timedelta(hours=5))["state"] == "waiting"


def test_the_arming_s_pulse_not_read_yet_waits_then_unknown(world):
    world.seen(permit_doc={"drill": DRILL, "sha256": SHA, "armed_at": (AT + timedelta(hours=4)).isoformat()})
    world.pulse(state="disarmed", reason="operator", at=AT - timedelta(days=1))   # before this arming
    assert world.judge(AT + timedelta(hours=4, minutes=1))["state"] == "waiting"
    assert said(world.judge(AT + timedelta(hours=6))) == ("unknown", "no_pulse", False)


# ── An Imladris older than Orodruin: unknown, said (§4.1) ─────────────────────────────────────

def test_a_status_this_imladris_refused_is_unknown_said(world):
    world.played(status=False)
    assert world.judge(AT + timedelta(hours=1))["state"] == "waiting"
    v = world.judge()
    assert said(v) == ("unknown", "status_unread", False) and "older than Orodruin" in v["said"]


def test_a_pulse_this_imladris_refused_is_unknown_said(world):
    world.seen(pulse_why="refused: the drill's pulse carries a field it never holds: more")
    v = world.judge(AT + timedelta(hours=5))
    assert said(v) == ("unknown", "pulse_unread", False) and "never holds" in v["said"]


# ── The pull: the permit judged by the listing ───────────────────────────────────────────────

URL = "https://acct.blob.core.windows.net/exercises"


class _Resp:
    def __init__(self, status=200, body=b"", headers=None):
        self.status_code, self.content, self.headers = status, body, headers or {}
        self.ok = 200 <= status < 300


def _listing(*names, modified="Tue, 17 Nov 2026 19:20:00 GMT") -> bytes:
    blobs = "".join(f"<Blob><Name>{n}</Name><Properties><Last-Modified>{modified}</Last-Modified></Properties></Blob>"
                    for n in names)
    return f"<?xml version='1.0'?><EnumerationResults><Blobs>{blobs}</Blobs><NextMarker/></EnumerationResults>".encode()


def _channel(names=(xc.DRILL_BLOB, xc.PERMIT_BLOB), *, listing_status=200, pulse=None, permit=None):
    pulse = pulse or da.pulse(state="armed", drill=DRILL, sha256=SHA, at=(AT + timedelta(minutes=20)).isoformat())
    permit = permit or {"drill": DRILL, "sha256": SHA, "armed_at": ARMED_AT.isoformat()}

    def get(url, headers=None, params=None, timeout=None):
        if params and params.get("comp") == "list":
            assert params.get("prefix") == "orodruin/drill"
            return _Resp(listing_status, _listing(*names) if listing_status == 200 else b"")
        if url.endswith(xc.DRILL_BLOB):
            return _Resp(200, json.dumps(pulse).encode())
        if url.endswith(xc.PERMIT_BLOB):
            return _Resp(200, json.dumps(permit).encode())
        return _Resp(404)
    return get


_CRED = SimpleNamespace(get_token=lambda scope: SimpleNamespace(token="t"))


def _pull(directory, get, now=AT + timedelta(hours=1)):
    return xc.pull_drill(directory, channel=URL, credential=_CRED, get=get, now=now)


@pytest.fixture
def pulled(tmp_path, monkeypatch):
    monkeypatch.setenv("EREGION_EXERCISE_CHANNEL", URL)
    d = tmp_path / "runs" / "glorfindel" / "orodruin"
    d.mkdir(parents=True)
    return d


def test_the_pull_lists_the_permit_and_keeps_the_pulse(pulled):
    seen = _pull(pulled, _channel())
    assert seen["listed"] is True and seen["permit"]["listed"] is True
    assert seen["permit"]["doc"]["sha256"] == SHA
    assert {k: seen["pulse"][k] for k in ("listed", "modified", "why")} == {
        "listed": True, "modified": "2026-11-17T19:20:00+00:00", "why": ""}
    assert da.read_pulse(seen["pulse"]["doc"])["state"] == "armed"
    assert seen["permit"]["last_listed"] == (AT + timedelta(hours=1)).isoformat()
    assert xc.read_seen(pulled) == seen
    assert sorted(p.name for p in pulled.iterdir()) == [xc.SEEN_FILE]   # one file; no copy of the permit


def test_the_permit_absent_from_the_listing_is_absent_whatever_was_seen_before(pulled):
    _pull(pulled, _channel())
    seen = _pull(pulled, _channel(names=(xc.DRILL_BLOB,)), now=AT + timedelta(hours=2))
    assert seen["listed"] is True
    assert seen["permit"] == {"listed": False, "doc": None, "why": "",
                              "last_listed": (AT + timedelta(hours=1)).isoformat()}   # when it was last there


def test_a_listing_that_fails_is_unread_never_absent_and_its_first_moment_kept(pulled):
    _pull(pulled, _channel())
    first = _pull(pulled, _channel(listing_status=503), now=AT + timedelta(hours=2))
    assert first["listed"] is False and "503" in first["why"]
    assert first["unread_since"] == (AT + timedelta(hours=2)).isoformat()
    again = _pull(pulled, _channel(listing_status=503), now=AT + timedelta(days=3))
    assert again["unread_since"] == (AT + timedelta(hours=2)).isoformat()
    back = _pull(pulled, _channel(), now=AT + timedelta(days=4))
    assert back["listed"] is True and back["unread_since"] == ""


def test_a_permit_or_a_pulse_refused_by_its_reader_is_said(pulled):
    _pull(pulled, _channel())
    bad = {**da.pulse(state="armed", drill=DRILL, sha256=SHA, at=AT.isoformat()), "more": 1}
    seen = _pull(pulled, _channel(pulse=bad, permit={"drill": DRILL}))
    assert seen["permit"]["listed"] is True and seen["permit"]["doc"] is None and "refused" in seen["permit"]["why"]
    assert seen["pulse"]["listed"] is True and "never holds" in seen["pulse"]["why"]
    assert seen["pulse"]["doc"]["at"] == (AT + timedelta(minutes=20)).isoformat()   # the copy before stays


def test_without_a_channel_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.delenv("EREGION_EXERCISE_CHANNEL", raising=False)
    d = tmp_path / "o"
    assert xc.pull_drill(d) == {} and not d.exists()
    assert dw.judge(dw.Sources(tmp_path / "runs"))["state"] == "off"


def test_the_watch_s_thread_pulls_the_drill_before_the_campaigns(tmp_path, monkeypatch):
    from analysis import hosted_report
    monkeypatch.setenv("EREGION_EXERCISE_CHANNEL", URL)
    runs = tmp_path / "runs" / "glorfindel"
    runs.mkdir(parents=True)
    seen = hosted_report.pull_drill(runs, channel=URL, credential=_CRED, get=_channel())
    assert seen["permit"]["listed"] is True
    assert xc.read_seen(runs / "orodruin")["listed"] is True


def test_the_drills_listing_failing_is_said_once_while_it_lasts(tmp_path, monkeypatch):
    from analysis import hosted_report
    monkeypatch.setenv("EREGION_EXERCISE_CHANNEL", URL)
    runs = tmp_path / "runs" / "glorfindel"
    runs.mkdir(parents=True)
    said: list[str] = []
    for n in range(3):            # its text changes at every call (an object's address): said once
        def fails(url, headers=None, params=None, timeout=None, n=n):
            raise ConnectionError(f"timed out at 0x{n:x}")
        seen = hosted_report.pull_drill(runs, channel=URL, credential=_CRED, get=fails, say=said.append)
        assert seen["listed"] is False
    assert len(said) == 1 and said[0].startswith("the drill's blobs not listed: ConnectionError")
    hosted_report.pull_drill(runs, channel=URL, credential=_CRED, get=_channel(), say=said.append)
    hosted_report.pull_drill(runs, channel=URL, credential=_CRED, get=fails, say=said.append)
    assert len(said) == 2                                  # back after a listing that went through


# ── The second review (DRL1b, round 1): the guards it found untested, the false alerts ───────

def test_last_weeks_word_never_stands_for_this_occurrence_not_run_after_two_hours(world):
    """The pulse's ``last`` is the occurrence of a week before, the permit and the pulse agree: Orodruin
    did not run this one — ``not_run``, never the week before's result."""
    before = AT - timedelta(days=7)
    world.seen(modified=before + timedelta(minutes=20),
               permit_doc={"drill": DRILL, "sha256": SHA, "armed_at": (before - timedelta(days=3)).isoformat()})
    world.pulse(last=World.last("refused", "busy", occurrence=before), at=before + timedelta(minutes=20))
    assert world.judge(AT + timedelta(hours=1))["state"] == "waiting"
    assert said(world.judge(AT + timedelta(hours=2, minutes=1))) == ("not_run", "no_status", True)


def test_a_status_of_another_hour_is_unknown_never_a_proof(world):
    world.played()
    path = world.oro / "requests" / f"{REQ}.json"
    doc = json.loads(path.read_text())
    doc["drill"]["occurrence"] = (AT - timedelta(days=7)).isoformat()
    path.write_text(json.dumps(doc))
    assert said(world.judge()) == ("unknown", "status_drill", False)


def test_a_run_without_glorfindel_is_no_proof(world):
    world.played()
    path = world.root / "glorfindel" / f"{RUN}.json"
    doc = json.loads(path.read_text())
    doc["metrics"]["without_glorfindel"] = True
    path.write_text(json.dumps(doc))
    assert said(world.judge()) == ("unknown", "unknown", False)


def test_one_run_missed_among_two_is_missed(world):
    world.played()
    other = "20261117T190500Z-cd34"
    path = world.oro / "requests" / f"{REQ}.json"
    doc = json.loads(path.read_text())
    doc["wires"].append({"rank": 2, "state": "done", "code": "", "runs": [other], "result": "missed"})
    path.write_text(json.dumps(doc))
    report = json.loads((world.root / "glorfindel" / f"{RUN}.json").read_text())
    report["run_id"] = other
    report["metrics"].update(detection="missed", detection_latency_s=None)
    (world.root / "glorfindel" / f"{other}.json").write_text(json.dumps(report))
    assert said(world.judge()) == ("missed", "missed", True)


def test_a_permit_listed_but_refused_by_its_reader_is_unknown_said(world):
    world.seen(permit_why="refused: the permit lacks armed_at")
    v = world.judge(AT + timedelta(hours=5))
    assert said(v) == ("unknown", "permit_unread", False) and "lacks armed_at" in v["said"]


def test_the_permit_just_gone_while_drill_json_still_says_armed_is_quiet_a_while(world):
    world.seen(permit=False, last_listed=AT + timedelta(hours=4, minutes=50))
    v = world.judge(AT + timedelta(hours=5))
    assert (v["state"], v["code"]) == ("waiting", "disarming") and not dw.alerts(v)
    assert said(world.judge(AT + timedelta(hours=5, minutes=21))) == ("rearm_expected", "no_permit", False)


@pytest.mark.parametrize(("reason", "late"), [("operator", 1), ("killed", 8)])
def test_a_disarming_or_a_kill_seen_by_the_pull_says_nothing_at_any_moment(pulled, reason, late):
    """The disarming and the kill remove the permit, then write the pulse — the kill after it closed
    the windows, minutes later. Every pull between them, judged: never an alert (§4.2)."""
    root = pulled.parents[1]
    t = AT + timedelta(minutes=30)
    armed = da.pulse(state="armed", drill=DRILL, sha256=SHA, at=(AT + timedelta(minutes=20)).isoformat())
    disarmed = da.pulse(state="disarmed", reason=reason, drill=DRILL, sha256=SHA,
                        at=(t + timedelta(minutes=late)).isoformat())
    steps = [(t, _channel(pulse=armed)),                                      # armed
             (t + timedelta(seconds=30), _channel(names=(xc.DRILL_BLOB,), pulse=armed)),   # the permit removed
             (t + timedelta(minutes=late, seconds=30), _channel(names=(xc.DRILL_BLOB,), pulse=disarmed))]
    verdicts = []
    for when, get in steps:
        _pull(pulled, get, now=when)
        verdicts.append(dw.judge(dw.Sources(root, channel=True), when + timedelta(seconds=10)))
    assert [v["state"] for v in verdicts] == ["waiting", "waiting", "disarmed"]
    assert not any(dw.alerts(v) for v in verdicts)


def test_never_pulled_is_quiet_a_while_then_said_unread(tmp_path):
    root = tmp_path / "runs"
    first = dw.judge(dw.Sources(root, channel=True), AT)
    assert (first["state"], first["code"]) == ("waiting", "not_pulled")
    v = dw.judge(dw.Sources(root, channel=True, previous=first), AT + timedelta(minutes=16))
    assert said(v) == ("channel_unread", "not_pulled", False) and v["since"] == AT.isoformat()


def test_a_since_to_come_in_a_forged_store_never_holds_never_pulled_quiet(tmp_path):
    root = tmp_path / "runs"
    forged = {"state": "waiting", "code": "not_pulled", "since": (AT + timedelta(days=365)).isoformat()}
    first = dw.judge(dw.Sources(root, channel=True, previous=forged), AT)
    assert (first["state"], first["code"], first["since"]) == ("waiting", "not_pulled", AT.isoformat())
    v = dw.judge(dw.Sources(root, channel=True, previous=first), AT + timedelta(minutes=16))
    assert (v["state"], v["code"]) == ("channel_unread", "not_pulled")


def test_a_pull_that_stopped_is_unread_never_its_last_word(world):
    world.played()
    world.pulled_at = AT + timedelta(hours=1)
    v = world.judge(AT + timedelta(hours=4))
    assert said(v) == ("channel_unread", "stale", False)


def test_the_unread_said_names_the_error_never_its_text(world):
    world.seen(listed=False, why="ConnectionError: HTTPSConnectionPool(host='acct.blob.core.windows.net') "
               "HTTP 503", unread_since=AT.isoformat())
    v = world.judge(AT + timedelta(hours=1))
    assert "ConnectionError HTTP 503" in v["said"] and "acct" not in v["said"]


@pytest.mark.parametrize("code", dw.REFUSED_REPEAT)
def test_watch_and_busy_twice_in_a_row_mention(world, code):
    world.pulse(last=World.last("refused", code))
    assert said(world.judge()) == ("refused", code, False)
    world.history[(AT - timedelta(days=7)).isoformat()] = {"state": "refused", "code": "watch"}
    assert said(world.judge()) == ("refused", code, True)


def test_a_second_pass_without_change_reads_nothing_again(world, monkeypatch):
    world.played()
    assert world.judge()["state"] == "proof"
    reads = []
    real = dw.channel_reader.read_text
    monkeypatch.setattr(dw.channel_reader, "read_text",
                        lambda *a, **k: (reads.append(a) if str(a[0]).endswith("_debug.jsonl") else None) or real(*a, **k))
    assert world.judge()["state"] == "proof"
    assert reads == []                                      # the cycles not read again
    (world.root / "glorfindel" / "watch-rule-2_debug.jsonl").write_text("")
    os.utime(world.root / "glorfindel" / "watch-rule-2_debug.jsonl",
             (AT.timestamp() + 600, AT.timestamp() + 600))
    world.judge()
    assert reads                                            # a cycle file more: measured again


def test_the_cycles_read_are_those_the_console_reads(world):
    """The five fields kept of a cycle (``Sources.cycles``) give C1's ``decision_of`` what the console's
    own reading gives it (``api._slim_cycle``), line for line."""
    pytest.importorskip("fastapi")
    import eregion_console.api as api
    from eregion_console.indicators import decision_of
    world.played()
    other = {"timestamp": (AT + timedelta(minutes=4)).isoformat(), "action": "",
             "signal": {"event": "detection", "ttp": EXPERIMENT, "timestamp": (AT + timedelta(minutes=4)).isoformat(),
                        "resource_id": VM}}
    path = world.root / "glorfindel" / "watch-rule-1_debug.jsonl"
    path.write_text(path.read_text() + json.dumps(other) + "\n")
    os.utime(path, (AT.timestamp() + 600, AT.timestamp() + 600))
    lines = [json.loads(x) for x in path.read_text().splitlines()]
    console = [c for rec in lines if (c := api._slim_cycle(rec))]
    ours = dw.Sources(world.root).cycles(AT)
    run = dw.Sources(world.root).report(RUN)
    assert decision_of(run, console) == decision_of(run, console) is not None
    assert {k: decision_of(run, ours)[k] for k in ours[0]} == {k: decision_of(run, console)[k] for k in ours[0]}
    for field in ("event", "action", "signal_at", "ttp", "resource_id"):
        assert [c[field] for c in ours] == [c[field] for c in console]


# ── The bot: its own thread, its text by chat_text, the mention §4.2 gives ───────────────────

ROLE = 4242


class _Thread:
    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, content=None, **kw):
        self.sent.append({"content": content, **kw})
        return MagicMock(id=len(self.sent))


def _bot(threads: dict):
    pytest.importorskip("discord")
    from glorfindel import bot
    b = bot.GlorfindelBot(channel_id=1, ping_role=ROLE)

    async def thread(channel, key, ping=True):
        assert ping is False                              # never « Incident opened »
        threads.setdefault(key, _Thread())
        return threads[key]
    b._get_or_create_thread = thread
    return b


def _store(v: dict) -> None:
    dw._STORE.parent.mkdir(parents=True, exist_ok=True)
    dw._STORE.write_text(json.dumps({"current": v, "history": {}}))


def _verdict(world, **kw) -> dict:
    world.played(detection="missed", decision=False)
    return {**world.judge(), **kw}


def test_the_bot_posts_in_the_drills_own_thread_once_mentioning_the_role(world):
    _store(_verdict(world))
    threads: dict = {}
    b = _bot(threads)
    assert asyncio.run(b._post_drill(None)) is True
    assert list(threads) == [f"drill:{DRILL}"]
    [m] = threads[f"drill:{DRILL}"].sent
    assert m["content"].startswith(f"<@&{ROLE}> ") and "missed" in m["content"]
    assert [r.id for r in m["allowed_mentions"].roles] == [ROLE] and m["allowed_mentions"].everyone is False
    assert asyncio.run(_bot(threads)._post_drill(None)) is False      # restarted: never twice


def test_the_bot_mentions_no_one_where_the_table_does_not(world):
    _store(_verdict(world, state="rearm_expected", code="fingerprint", mention=False))
    threads: dict = {}
    assert asyncio.run(_bot(threads)._post_drill(None)) is True
    [m] = threads[f"drill:{DRILL}"].sent
    assert "<@&" not in m["content"] and not m["allowed_mentions"].roles and not m["allowed_mentions"].everyone


def test_a_quiet_verdict_is_never_posted(world):
    _store({**world.judge(AT + timedelta(hours=1)), "state": "waiting"})
    threads: dict = {}
    assert asyncio.run(_bot(threads)._post_drill(None)) is False and threads == {}


def test_the_bots_text_passes_by_chat_text(world):
    v = _verdict(world, said="see [here](https://example.invalid) @everyone **now**", code="x_y")
    text = dw.bot_message(v)
    assert "\\[here\\]\\(https://example.invalid\\)" in text and "@​everyone" in text
    assert "\\*\\*now\\*\\*" in text and "`x_y`" in text


def test_the_bots_text_is_in_english_its_dates_in_iso(world):
    """ENG1c: the verdict's label and the occurrence's date as the conventions write them — `YYYY-MM-DD`,
    never `%d/%m` (CONTRIBUTING.md, « The product's output, in English »)."""
    v = {**_verdict(world), "occurrence": "2026-11-25T10:00:00+00:00", "next": "2026-12-02T10:00:00+00:00"}
    text = dw.bot_message(v)
    assert "· ❌ missed**" in text and "occurrence `Wed 2026-11-25 10:00 UTC`" in text, text
    assert "\nnext: `Wed 2026-12-02 10:00 UTC`" in text and "25/11" not in text, text
    assert all(not fo_reads(label) for label in dw._LABELS.values()), dw._LABELS


def fo_reads(text: str) -> bool:
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "french_output_dw", Path(__file__).resolve().parents[2] / "scripts" / "french_output.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.reads_french(text)


def test_a_store_naming_no_drill_opens_no_thread(world):
    _store(_verdict(world, drill="../../a thread"))
    threads: dict = {}
    assert asyncio.run(_bot(threads)._post_drill(None)) is False and threads == {}


def test_the_thread_is_named_after_the_drill():
    pytest.importorskip("discord")
    from glorfindel import bot
    assert bot._thread_name(dw.thread_key(DRILL)) == f"drill · {DRILL}"


# ── The tile of the last proof: from the drill ───────────────────────────────────────────────

def test_a_run_of_the_drill_is_said_from_the_drill(world):
    world.played()
    assert dw.drill_of_run(world.root, RUN, REQ) == DRILL
    assert dw.drill_of_run(world.root, "another-run", REQ) == ""
    assert dw.drill_of_run(world.root, RUN, "r-20261117T190000Z-ffffff") == ""


# ── The console: « Drill » and the tile ─────────────────────────────────────────────────────

def test_the_console_shows_the_weekly_drill_as_the_watch_judged_it(world):
    pytest.importorskip("fastapi")
    from .console_client import console
    world.played(detection="missed", decision=False)
    world.write(AT + timedelta(hours=4) - timedelta(minutes=1))
    dw.refresh(world.root, now=AT + timedelta(hours=4), channel=True)
    with console() as c:
        d = c.get("/api/dagorlad/drill").json()
    v = d["verdict"]
    assert (v["drill"], v["state"], v["mention"], v["occurrence"]) == (DRILL, "missed", True, AT.isoformat())
    assert d["alerts"] is True
    assert d["history"] == [{"occurrence": AT.isoformat(), "state": "missed", "code": "missed"}]


def test_the_console_without_a_verdict_says_not_judged_yet():
    pytest.importorskip("fastapi")
    from .console_client import console
    with console() as c:
        assert c.get("/api/dagorlad/drill").json() == {"verdict": None, "alerts": False, "commands": [],
                                                       "rearm": [], "history": []}


def test_the_tile_of_the_last_proof_says_the_drill(world, monkeypatch):
    pytest.importorskip("fastapi")
    import eregion_console.api as api
    world.played()
    monkeypatch.setattr(api, "_RUNS", world.root)
    monkeypatch.setattr(api, "_run_reports", lambda: {RUN: world.root / "glorfindel" / f"{RUN}.json"})
    assert api._drill_of_proof({"run_id": RUN}) == DRILL
    assert api._drill_of_proof({"run_id": "other"}) == ""
    assert api._drill_of_proof(None) == ""


# ── DRL2c (#1911): the rhythm armed, read in the permit, held to the pulse ───────────────────

TUE_FRI = {"days": ["tue", "fri"], "at": "19:00"}
FRI = AT + timedelta(days=3)                       # the Friday of a ``tue,fri 19:00`` rhythm


def _armed(world, rhythm=TUE_FRI) -> None:
    """The permit and the pulse of an arming with this rhythm (DRL2a's fields), Tuesday's occurrence played."""
    world.rhythm = rhythm
    world.seen()
    world.played()


def test_without_a_rhythm_armed_everything_is_drl1s(world):
    """A DRL1 permit and pulse (no ``days``, no ``rhythm``): the file's Tuesday 19:00, a week apart, the
    silence after eight days, the bot's text as it was."""
    world.played()
    v = world.judge()
    assert (v["occurrence"], v["next"]) == (AT.isoformat(), (AT + timedelta(days=7)).isoformat())
    assert v["rhythm"] == {"days": ["tue"], "at": "19:00", "from": "file"} and v["allowed"] == ""
    assert world.judge(FRI + timedelta(hours=3))["occurrence"] == AT.isoformat()   # Friday: nothing expected
    assert said(world.judge(FRI + timedelta(hours=3))) == ("proof", "", False)
    assert dw.silent_after_s(COPY.schedule) == dw.SILENT_AFTER_S == 8 * 86400
    assert "rhythm" not in dw.bot_message(v) and dw.bot_message(v).endswith("\nnext: `Tue 2026-11-24 19:00 UTC`")


def test_tue_fri_armed_friday_is_expected_and_its_absence_is_not_run_on_friday(world):
    _armed(world)
    for day in range(3):                            # Tuesday to Thursday: Tuesday's proof, never an alarm
        v = world.judge(AT + timedelta(days=day, hours=4))
        assert said(v) == ("proof", "", False) and v["next"] == FRI.isoformat(), day
    v = world.judge(FRI + timedelta(hours=1, minutes=59))
    assert (v["state"], v["code"], v["occurrence"]) == ("waiting", "due", FRI.isoformat())
    v = world.judge(FRI + timedelta(hours=2, minutes=1))
    assert said(v) == ("not_run", "no_status", True) and v["occurrence"] == FRI.isoformat()
    assert v["next"] == (AT + timedelta(days=7)).isoformat()
    assert v["rhythm"] == {**TUE_FRI, "from": "permit"}


def test_a_day_not_armed_never_alerts_wednesday_of_a_tue_fri_rhythm(world):
    world.rhythm = TUE_FRI
    world.seen(permit_doc={"drill": DRILL, "sha256": SHA, "armed_at": (AT + timedelta(hours=1)).isoformat(), **TUE_FRI})
    world.pulse(at=AT + timedelta(hours=1, minutes=1))   # the arming's pulse, after Tuesday's hour
    for hours in (24 + 3, 48 + 3):                       # Wednesday and Thursday 22:00
        assert world.judge(AT + timedelta(hours=hours))["state"] == "waiting"
    assert said(world.judge(FRI + timedelta(hours=3))) == ("not_run", "no_status", True)


def test_two_unknown_in_a_row_are_tuesday_then_friday_the_slot_armed_before(world):
    _armed(world)
    world.history[AT.isoformat()] = {"state": "unknown", "code": "unknown"}
    world.pulse(last=World.last("failed", "crashed", occurrence=FRI), at=FRI + timedelta(minutes=20))
    world.seen(modified=FRI + timedelta(minutes=20))
    assert said(world.judge(FRI + timedelta(hours=4))) == ("unknown", "crashed", True)
    world.history = {(FRI - timedelta(days=7)).isoformat(): {"state": "unknown", "code": "unknown"}}
    assert said(world.judge(FRI + timedelta(hours=4))) == ("unknown", "crashed", False)


@pytest.mark.parametrize(("days", "gap"), [(["tue"], 7), (["mon", "sun"], 6), (["tue", "fri"], 4),
                                           (list(dr.DAYS), 1)])
def test_orodruin_silent_after_the_largest_gap_of_the_rhythm_and_a_day(days, gap):
    assert dw.silent_after_s(COPY.schedule.with_rhythm(days, "19:00")) == (gap + 1) * 86400


def test_orodruin_silent_follows_the_rhythm_armed_five_days_for_tue_fri(world):
    _armed(world)
    world.seen(modified=FRI - timedelta(days=4))
    assert world.judge(FRI + timedelta(minutes=30))["state"] == "waiting"
    world.seen(modified=FRI - timedelta(days=5, hours=1))
    assert said(world.judge(FRI + timedelta(minutes=30))) == ("not_run", "silent", True)


@pytest.mark.parametrize(("permit", "pulse"), [(TUE_FRI, {"days": ["tue"], "at": "19:00"}),
                                               (TUE_FRI, {"days": ["tue", "fri"], "at": "20:00"}),
                                               (None, TUE_FRI)])
def test_the_permit_and_the_pulse_of_two_rhythms_rearm_expected_said(world, permit, pulse):
    """The arming's own pulse (no occurrence) of another rhythm than its permit: the arming does not
    agree — said so, never as an occurrence's word (DRL2d)."""
    world.rhythm = permit
    world.seen()
    world.pulse(rhythm=pulse)
    v = world.judge(AT + timedelta(hours=3))
    assert said(v) == ("rearm_expected", "arming_rhythm", False) and dw.alerts(v)
    assert "the arming does not agree" in v["said"] and "occurrence: " not in v["said"]
    assert da.said(permit) in v["said"] and da.said(pulse) in v["said"]
    assert v["rhythm"]["from"] == ("permit" if permit else "file")     # the permit's, never the pulse's
    assert v["slot"] is None


def test_an_occurrence_said_without_a_rhythm_under_a_permit_that_holds_one_rearm_expected(world):
    """An image that plays the file's Tuesday (its pulse holds no rhythm) under a ``tue,fri`` permit:
    Friday is never played — said, never a quiet wait."""
    world.rhythm = TUE_FRI
    world.seen()
    world.pulse(last=World.last(), rhythm=None)
    assert said(world.judge(FRI + timedelta(minutes=30))) == ("rearm_expected", "rhythm", False)


def test_the_armings_pulse_without_a_rhythm_says_no_occurrence_and_is_tolerated(world):
    world.rhythm = TUE_FRI
    world.seen(permit_doc={"drill": DRILL, "sha256": SHA, "armed_at": (AT + timedelta(hours=1)).isoformat(), **TUE_FRI})
    world.pulse(at=AT + timedelta(hours=1, minutes=1), rhythm=None)
    v = world.judge(AT + timedelta(hours=3))
    assert (v["state"], v["code"]) == ("waiting", "first") and v["next"] == FRI.isoformat()


def test_without_a_permit_the_rhythm_is_never_the_pulses(world):
    """The permit gone, the pulse armed at ``tue,fri`` with Friday played: Imladris expects the file's
    Tuesday, never Friday from the pulse alone — « re-arm expected »."""
    world.rhythm = TUE_FRI
    world.seen(permit=False)
    world.pulse(last=World.last(occurrence=FRI), at=FRI + timedelta(minutes=20))
    v = world.judge(FRI + timedelta(hours=4))
    assert said(v) == ("rearm_expected", "no_permit", False)
    assert v["occurrence"] == AT.isoformat() and v["rhythm"]["from"] == "file"


def test_a_rhythm_rearmed_too_close_says_when_the_next_one_is_allowed(world):
    """Tuesday 19:00 played, then re-armed at ``wed 08:00``: Wednesday's slot is 13 h later, under the
    image's 23 h — the verdict says from when one plays (too_soon before)."""
    world.history[AT.isoformat()] = {"state": "proof", "code": ""}
    world.rhythm = {"days": ["wed"], "at": "08:00"}
    world.seen(permit_doc={"drill": DRILL, "sha256": SHA, "armed_at": (AT + timedelta(hours=2)).isoformat(),
                           **world.rhythm})
    world.pulse(at=AT + timedelta(hours=2, minutes=1))
    v = world.judge(AT + timedelta(hours=3))
    assert v["next"] == (AT + timedelta(hours=13)).isoformat()
    assert v["allowed"] == (AT + timedelta(hours=23, minutes=30)).isoformat()
    world.history[AT.isoformat()] = {"state": "refused", "code": "too_soon"}      # nothing marked played
    assert world.judge(AT + timedelta(hours=3))["allowed"] == ""


def test_the_states_kept_are_those_of_ninety_days_whatever_their_number(world):
    _armed(world)
    old = {(AT - timedelta(days=d)).isoformat(): {"state": "proof", "code": ""} for d in range(1, 120, 3)}
    dw._STORE.parent.mkdir(parents=True, exist_ok=True)
    dw._STORE.write_text(json.dumps({"current": {}, "history": old}))
    world.write(AT + timedelta(hours=4) - timedelta(minutes=1))
    dw.refresh(world.root, now=AT + timedelta(hours=4), channel=True)
    kept = dw.load()["history"]
    floor = AT + timedelta(hours=4) - timedelta(days=90)
    assert sorted(kept) == sorted([k for k in old if datetime.fromisoformat(k) >= floor] + [AT.isoformat()])
    assert len(kept) > 12


def test_already_played_is_said_with_a_mention(world):
    world.pulse(last=World.last("refused", "already_played"))
    assert said(world.judge()) == ("refused", "already_played", True)
    assert "already_played" in dw.REFUSED_MENTION


def test_the_bot_says_the_rhythm_armed_beside_the_next_one(world):
    _armed(world)
    v = world.judge(AT + timedelta(hours=4))
    text = dw.bot_message(v)
    assert text.endswith("\nnext: `Fri 2026-11-20 19:00 UTC` · rhythm `tue,fri 19:00` UTC"), text
    assert "week" not in text.lower()


def test_the_images_cap_is_the_runners():
    from eregion_core import scheduled_drill as sd
    assert (dw.MIN_GAP_S, dw.WINDOW_S) == (sd.MIN_GAP_S, sd.WINDOW_S)
    assert set(dw.UNMARKED) == set(sd.EARLY) - {"not_placed"}


# ── DRL2c: Imladris reads DRL1's documents and DRL2's — never « unknown » for a well-formed one ──

@pytest.mark.parametrize("rhythm", [None, TUE_FRI])
def test_the_pull_reads_the_permit_and_the_pulse_of_drl1_and_of_drl2(pulled, rhythm):
    root = pulled.parents[1]
    permit = {"drill": DRILL, "sha256": SHA, "armed_at": ARMED_AT.isoformat(), **(rhythm or {})}
    pulse = da.pulse(state="armed", drill=DRILL, sha256=SHA, at=(AT + timedelta(minutes=20)).isoformat(),
                     last=World.last("refused", "busy"), rhythm=rhythm)
    seen = _pull(pulled, _channel(pulse=pulse, permit=permit))
    assert (seen["permit"]["why"], seen["pulse"]["why"]) == ("", "")
    assert seen["permit"]["doc"] == permit and seen["pulse"]["doc"] == pulse
    assert xc.read_seen(pulled) == seen
    v = dw.judge(dw.Sources(root, channel=True), AT + timedelta(hours=1, minutes=1))
    assert said(v) == ("refused", "busy", False)
    assert v["rhythm"]["from"] == ("permit" if rhythm else "file")


# ── DRL2c: the console shows the rhythm armed and the commands that set another — never sets one ──

def test_the_console_says_the_rhythm_armed_and_the_commands_to_copy(world):
    pytest.importorskip("fastapi")
    from .console_client import console
    _armed(world)
    world.write(AT + timedelta(hours=4) - timedelta(minutes=1))
    dw.refresh(world.root, now=AT + timedelta(hours=4), channel=True)
    with console() as c:
        d = c.get("/api/dagorlad/drill").json()
        assert c.post("/api/dagorlad/drill", json={"days": ["mon"], "at": "08:00"}).status_code in (404, 405)
    assert d["verdict"]["rhythm"] == {**TUE_FRI, "from": "permit"} and d["verdict"]["next"] == FRI.isoformat()
    args = f"DRILL={DRILL} TARGETS=VM_NAME DAYS=tue,fri AT=19:00"
    check, arm = f"make orodruin-drill-check {args}", f"make orodruin-drill-arm {args}"
    assert d["commands"] == [check, "make orodruin-plan", "make orodruin-lock", arm]      # DRL2f: the apply
    assert d["rearm"] == [check, arm]                                                    # the same rhythm: DRL2c's
    html = _line(d)
    assert (f"(drill_autostart_at in your .tfvars, as the check says): <code>{check}</code>, then "
            f"<code>make orodruin-plan</code>, then <code>make orodruin-lock</code>, then <code>{arm}</code>. "
            "This page sets nothing.") in html, html
    # A proof: nothing waits for a re-arming, the same rhythm's line is not shown (it would read as an
    # order, DRL2f r1); under « re-arm expected », it is.
    assert d["verdict"]["state"] == "proof" and "the same rhythm" not in html and "no apply" not in html, html
    rearm = _line({**d, "verdict": {**d["verdict"], "state": "rearm_expected", "code": "rhythm"}})
    assert f"the same rhythm, re-armed: <code>{check}</code>, then <code>{arm}</code>. The check says" in rearm, rearm
    assert "terraform" not in html + rearm


def test_the_same_rhythm_s_re_arming_leaves_the_apply_to_the_check_never_promises_none(world):
    """DRL2g: the permit says tue,fri 19:00, the Logic App may wake Orodruin on Tuesday alone — the check
    then answers « apply first, drill_autostart_at = … » (drill_ops._read_start). The console never knows
    the Logic App: under « re-arm expected », the same rhythm's line leaves the apply to the check, and
    names it, never « no apply »."""
    pytest.importorskip("fastapi")
    from .console_client import console
    _armed(world)
    world.write(AT + timedelta(hours=4) - timedelta(minutes=1))
    dw.refresh(world.root, now=AT + timedelta(hours=4), channel=True)
    with console() as c:
        d = c.get("/api/dagorlad/drill").json()
    rearm = _line({**d, "verdict": {**d["verdict"], "state": "rearm_expected", "code": "rhythm"}})
    args = f"DRILL={DRILL} TARGETS=VM_NAME DAYS=tue,fri AT=19:00"
    check, arm = f"make orodruin-drill-check {args}", f"make orodruin-drill-arm {args}"
    assert d["rearm"] == [check, arm]                    # the commands: DRL2c's, to the byte
    assert (f"the same rhythm, re-armed: <code>{check}</code>, then <code>{arm}</code>. The check says whether the "
            "Logic App needs its apply first (it may wake Orodruin on other days than the permit's) — if it says "
            '"apply first": <code>make orodruin-plan</code>, then <code>make orodruin-lock</code>, before the '
            "arming.") in rearm, rearm
    assert "no apply" not in rearm and "without apply" not in rearm, rearm
    assert all(f"<code>{c}</code>" in rearm for c in dw.APPLY_COMMANDS), rearm


@pytest.mark.parametrize("v", [None, {"drill": DRILL}, {"drill": DRILL, "rhythm": {"days": ["tue"], "at": "7pm"}},
                               {"drill": "a b; rm -rf ~", "rhythm": TUE_FRI},
                               {"drill": DRILL, "rhythm": {"days": ["tue", "fri; reboot"], "at": "19:00"}}])
def test_no_command_from_a_rhythm_or_a_name_imladris_cannot_read(v):
    assert dw.arm_commands(v) == [] and dw.arm_commands(v, another=False) == []


STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"


def _console_esc() -> str:
    """The console's own escaping (console.js ``esc``, which dagorlad.html loads first and exercises.js
    names ``Console.esc``), taken from the page — never a copy (DRL2d)."""
    import re
    import textwrap
    assert re.search(r"^const esc = Console\.esc;$", (STATIC / "exercises.js").read_text(), re.M)
    page = (STATIC / "dagorlad.html").read_text()
    assert page.index("console.js") < page.index("exercises.js") < page.index("dagorlad.js")
    m = re.search(r"^  function esc\(s\) \{\n.*?^  \}\n", (STATIC / "console.js").read_text(), re.M | re.S)
    assert m, "console.js: its esc, as the IIFE holds it"
    return textwrap.dedent(m.group(0))


def _line(d: dict) -> str:
    from . import js_engine
    fns = js_engine.take((STATIC / "dagorlad.js").read_text(), "WEEKLY_CLASS", "weeklyLine")
    return js_engine.run(_console_esc() + fns + f"\nemit(weeklyLine({json.dumps(d)}));")


def test_the_drill_line_says_drill_its_rhythm_the_next_allowed_and_the_commands_escaped():
    v = {"drill": DRILL, "state": "waiting", "code": "first", "said": "x", "occurrence": AT.isoformat(),
         "next": (AT + timedelta(hours=13)).isoformat(), "allowed": (AT + timedelta(hours=23, minutes=30)).isoformat(),
         "armed": "armed", "rhythm": {"days": ["wed"], "at": "08:00", "from": "permit"}}
    commands = dw.arm_commands(v)
    html = _line({"verdict": v, "commands": commands + ["make x TARGETS=<vm> AT='<b>'"]})
    assert "<b>DRILL</b>" in html and "WEEKLY" not in html.upper()
    assert "rhythm wed 08:00 UTC (armed)" in html
    assert "next allowed after 2026-11-18 18:30 UTC" in html
    assert f"<code>make orodruin-drill-check DRILL={DRILL} TARGETS=VM_NAME DAYS=wed AT=08:00</code>" in html
    assert "<code>make x TARGETS=&lt;vm&gt; AT=&#39;&lt;b&gt;&#39;</code>" in html     # the console's esc
    assert "<vm>" not in html and "<button" not in html and "onclick" not in html
    file = _line({"verdict": {**v, "allowed": "", "rhythm": {"days": ["tue"], "at": "19:00", "from": "file"}},
                  "commands": []})
    assert "rhythm tue 19:00 UTC (the drill file's)" in file and "next allowed" not in file
    assert "<code>" not in file
    assert "<b>DRILL</b>" in _line({"verdict": None}) and "WEEKLY" not in _line({"verdict": None}).upper()


def test_the_commands_to_copy_paste_in_zsh_as_they_are():
    """What the console shows to copy is one word per argument to a shell — no redirection, no glob, no
    expansion (zsh read ``TARGETS=<vm>`` as a redirection from a file named vm, DRL2d)."""
    import shlex
    for rhythm in (TUE_FRI, {"days": list(dr.DAYS), "at": "23:50"}):
        v = {"drill": DRILL, "rhythm": rhythm}
        for cmd in dw.arm_commands(v) + dw.arm_commands(v, another=False):
            assert not set(cmd) & set("<>|&;$`\\\"'*?[]{}()~#!"), cmd
            words = shlex.split(cmd)
            if words in (["make", "orodruin-plan"], ["make", "orodruin-lock"]):     # the apply (DRL2f)
                continue
            assert words[:2] in (["make", "orodruin-drill-check"], ["make", "orodruin-drill-arm"])
            assert "TARGETS=VM_NAME" in words and all("=" in w for w in words[2:]), words


# ── DRL2d (#1915): the rests of DRL2 — said at once, the mark kept, the mention at the rhythm's silence ──

EVERY_DAY = {"days": list(dr.DAYS), "at": "19:00"}
TUE = {"days": ["tue"], "at": "19:00"}


def _refresh(world, now: datetime) -> dict:
    world.write(now - timedelta(minutes=1))
    return dw.refresh(world.root, now=now, channel=True)


@pytest.mark.parametrize(("rhythm", "days"), [(None, 8), (TUE, 8), (TUE_FRI, 5), (EVERY_DAY, 2)])
def test_the_channel_unread_mentions_after_the_silence_of_the_rhythm_armed(world, rhythm, days):
    """Jonathan's decision (09/12): the channel unread is mentioned when Orodruin could have been silent
    as long at the rhythm armed — the largest gap and a day: 8 days for Tuesday alone, 2 for every day."""
    world.rhythm = rhythm
    now = AT + timedelta(hours=1)
    world.seen(listed=False, why="HTTP 503", unread_since=(now - timedelta(days=days, seconds=-60)).isoformat())
    assert said(world.judge(now)) == ("channel_unread", "unread", False)
    world.seen(listed=False, why="HTTP 503", unread_since=(now - timedelta(days=days)).isoformat())
    assert said(world.judge(now)) == ("channel_unread", "unread", True)


def test_the_channel_unread_follows_the_permits_rhythm_never_the_pulses_alone(world):
    """A pulse that says every day under a permit without a rhythm: the file's Tuesday, eight days."""
    world.seen(listed=False, why="HTTP 503", unread_since=(AT - timedelta(days=3)).isoformat())
    world.pulse(rhythm=EVERY_DAY)
    v = world.judge(AT + timedelta(hours=1))
    assert said(v) == ("channel_unread", "unread", False) and v["rhythm"]["from"] == "file"


@pytest.mark.parametrize(("pulse", "code"), [({"rhythm": TUE}, "rhythm"), ({"rhythm": None}, "rhythm"),
                                             ({"sha": OTHER_SHA}, "fingerprint")])
def test_a_disagreement_is_said_on_the_common_slot_its_played_result_kept(world, pulse, code):
    """Permit ``tue,fri 19:00``; the pulse of Tuesday's occurrence, played and proven, of another rhythm
    (or none, or another fingerprint): « re-arm expected » on Tuesday at once, never on Friday only —
    the proof is true and stays beside it (DRL2d)."""
    world.rhythm = TUE_FRI
    world.seen()
    world.played()
    world.pulse(last=World.last(), **pulse)
    v = world.judge(AT + timedelta(hours=4))
    assert said(v) == ("rearm_expected", code, False) and dw.alerts(v)
    assert v["slot"] == {"state": "proof", "code": ""} and "this slot's occurrence: proof" in v["said"]
    assert v["occurrence"] == AT.isoformat() and v["request"] == REQ


def test_a_missed_slot_under_a_disagreement_keeps_its_mention(world):
    world.rhythm = TUE_FRI
    world.seen()
    world.played(detection="missed", decision=False)
    world.pulse(last=World.last(), rhythm=TUE)
    v = world.judge(AT + timedelta(hours=4))
    assert said(v) == ("rearm_expected", "rhythm", True) and v["slot"] == {"state": "missed", "code": "missed"}


def test_the_console_shows_the_rearming_and_the_slots_proof_before_it(world):
    pytest.importorskip("fastapi")
    from .console_client import console
    world.rhythm = TUE_FRI
    world.seen()
    world.played()
    world.pulse(last=World.last(), rhythm=TUE)
    _refresh(world, AT + timedelta(hours=4))
    with console() as c:
        d = c.get("/api/dagorlad/drill").json()
    assert (d["verdict"]["state"], d["verdict"]["code"], d["alerts"]) == ("rearm_expected", "rhythm", True)
    assert d["history"] == [{"occurrence": AT.isoformat(), "state": "proof", "code": ""}]
    html = _line(d)
    assert "rearm_expected · rhythm" in html and "before: 11-17 proof" in html


def test_already_played_after_the_proof_never_erases_allowed(world):
    """Tuesday 19:00 proven, a second start refused already_played at 19:26, re-armed at 21:00 for
    ``wed 08:00`` and its pulse at 21:01: at 22:00 the verdict still says from when one plays (DRL2d)."""
    world.played()
    assert _refresh(world, AT + timedelta(minutes=25))["state"] == "proof"
    world.pulse(last=World.last("refused", "already_played"), at=AT + timedelta(minutes=26))
    v = _refresh(world, AT + timedelta(minutes=27))
    assert (v["state"], v["code"]) == ("refused", "already_played")
    world.rhythm = {"days": ["wed"], "at": "08:00"}
    world.seen(permit_doc={"drill": DRILL, "sha256": SHA, "armed_at": (AT + timedelta(hours=2)).isoformat(),
                           **world.rhythm})
    world.pulse(at=AT + timedelta(hours=2, minutes=1))
    v = _refresh(world, AT + timedelta(hours=3))
    assert v["next"] == (AT + timedelta(hours=13)).isoformat()
    assert v["allowed"] == (AT + timedelta(hours=23, minutes=30)).isoformat()
    assert dw.load()["current"]["allowed"] == v["allowed"]


def test_the_states_kept_are_never_to_come(world):
    _armed(world)
    ahead = {(AT + timedelta(days=d)).isoformat(): {"state": "proof", "code": ""} for d in (1, 30)}
    before = {(AT - timedelta(days=4)).isoformat(): {"state": "proof", "code": ""}}
    dw._STORE.parent.mkdir(parents=True, exist_ok=True)
    dw._STORE.write_text(json.dumps({"current": {}, "history": {**ahead, **before}}))
    _refresh(world, AT + timedelta(hours=4))
    assert sorted(dw.load()["history"]) == [*before, AT.isoformat()]


def test_a_late_slot_tue_fri_23_50_not_run_two_hours_after_the_next_utc_day(world):
    """``tue,fri 23:50``: Friday's slot, without a status, is not run at Saturday 01:51 UTC — for
    Friday's slot, on the next day (DRL2d)."""
    world.rhythm = {"days": ["tue", "fri"], "at": "23:50"}
    world.seen()
    world.pulse()
    slot = FRI.replace(hour=23, minute=50)
    v = world.judge(slot + timedelta(hours=1, minutes=59))
    assert (v["state"], v["code"], v["occurrence"]) == ("waiting", "due", slot.isoformat())
    v = world.judge(slot + timedelta(hours=2, minutes=1))
    assert said(v) == ("not_run", "no_status", True) and v["occurrence"] == slot.isoformat()
    assert datetime.fromisoformat(v["at"]).strftime("%a %H:%M") == "Sat 01:51"


# ── DRL2f (#1929): the slot's result posted once settled, a missed slot in red, the apply said ──

def test_the_bot_posts_the_slots_result_once_settled_never_one_per_waiting_code(world):
    """Under « re-arm expected », this slot's occurrence still waiting when the disagreement was said: one
    message more when its proof comes — never one per code of the wait (status unread, then running)."""
    world.rhythm = TUE_FRI
    world.seen()
    threads: dict = {}
    b = _bot(threads)

    def post(**played) -> bool:
        world.played(**played)
        world.pulse(last=World.last(), rhythm=TUE)
        _refresh(world, AT + timedelta(hours=1))
        return asyncio.run(b._post_drill(None))

    assert post(status=False) is True
    assert post(state="running") is False          # another code of the wait: nothing posted
    assert post() is True                          # the slot's proof: one message more
    assert post() is False and asyncio.run(_bot(threads)._post_drill(None)) is False
    sent = [m["content"] for m in threads[f"drill:{DRILL}"].sent]
    assert len(sent) == 2, sent
    assert "re-arm expected — this slot's occurrence: waiting" in sent[0], sent[0]
    assert "re-arm expected — this slot's occurrence: proof" in sent[1], sent[1]
    assert all("re-arming expected" in m and "<@&" not in m for m in sent), sent


def _missed_under_a_disagreement(world) -> dict:
    world.rhythm = TUE_FRI
    world.seen()
    world.played(detection="missed", decision=False)
    world.pulse(last=World.last(), rhythm=TUE)
    return _refresh(world, AT + timedelta(hours=4))


def test_a_missed_slot_under_a_disagreement_is_said_first_by_the_bot_its_mention_kept(world):
    _missed_under_a_disagreement(world)
    threads: dict = {}
    assert asyncio.run(_bot(threads)._post_drill(None)) is True
    [m] = threads[f"drill:{DRILL}"].sent
    head = f"<@&{ROLE}> **drill `{DRILL}` · ❌ missed on this slot · 🔁 re-arming expected**"
    assert m["content"].startswith(head), m["content"]
    assert [r.id for r in m["allowed_mentions"].roles] == [ROLE]


def test_a_missed_slot_under_a_disagreement_is_red_in_the_console(world):
    pytest.importorskip("fastapi")
    from .console_client import console
    _missed_under_a_disagreement(world)
    with console() as c:
        d = c.get("/api/dagorlad/drill").json()
    html = _line(d)
    assert '<span class="chip c-bad" title=' in html and "rearm_expected · rhythm · @" in html, html
    # A re-arming expected, as the watch judged it: the same rhythm's line is shown, the check saying whether
    # the apply comes first (DRL2g).
    assert d["rearm"] and "the same rhythm, re-armed: <code>make orodruin-drill-check " in html, html
    assert "</code>. The check says whether the Logic App needs its apply first" in html and "no apply" not in html
    proof = _line({**d, "verdict": {**d["verdict"], "slot": {"state": "proof", "code": ""}}})
    assert '<span class="chip c-warn" title=' in proof, proof        # the re-arming alone stays orange
    assert '<span class="chip c-bad" title=' in _line({"verdict": {"state": "missed", "said": "x"}})


def test_the_bots_text_says_the_re_arming_alone_when_the_slot_did_not_miss(world):
    world.rhythm = TUE_FRI
    world.seen()
    world.played()
    world.pulse(last=World.last(), rhythm=TUE)
    text = dw.bot_message(world.judge(AT + timedelta(hours=4)))
    assert f"**drill `{DRILL}` · 🔁 re-arming expected**" in text and "❌" not in text, text
