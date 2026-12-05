"""SEC-A1c (#1695): the remainders of SEC-A1b's review, each held by what the code does.

1. A window whose blob is first written already closed (its opening never published): the blob is
   born at its close, so the watch takes that moment for its creation — in its record as in
   ``window_refusal`` — and a window that started long before is refused (antedated), never
   written down. The fake container dates such a blob from its end, the earliest an honest writer
   closing it can first write it — Azure takes the real moment of that write (it dated it from
   its start, and so made such a window look believed). A local window first seen closed is bounded
   by when the watch first saw it, the same way.
2. The kill's close step says how many blobs the channel lists and how many it left unread, by why:
   « no window open » is never said as if it had read what it left; « never believed by the
   watch » only of a blob not named as a window — one named as a window it could not read may be
   the rewrite of a window the watch pulled and still believes open: said, bounded.
3. The bound of a pulled window by its blob's creation (``window_refusal``): a window started long
   after its blob was created is refused by the watch — the bound the kill relies on to leave an old
   blob unread.

Mutants M390–M393, M325–M326 (scripts/mutants/SEC-A1c.py) are measured here. No Azure call: the channel is in
memory (tests/unit/fake_container.py).
"""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from eregion_core import exercise
from eregion_core import exercise_channel as channel
from eregion_core.exercise import load_windows
from tests.unit.fake_container import CRED, URL, FakeContainer

VM = "/subscriptions/s/resourcegroups/rg-celebrimbor/providers/microsoft.compute/virtualmachines/vm-celebrimbor-gondolin"
KILL = Path(__file__).resolve().parents[2] / "infra" / "orodruin" / "kill.py"


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _window(rid="r1", *, start=None, end=None, lasts=3600):
    start = start or _now() - timedelta(minutes=1)
    return {"run_id": rid, "injector": "annatar", "kind": "technique", "experiment": "T1110.001",
            "targets": [VM], "start": start.isoformat(), "end": end.isoformat() if end else None,
            "expires": (start + timedelta(seconds=lasts)).isoformat(), "destructive": False}


@pytest.fixture
def record(tmp_path):
    return tmp_path / "glorfindel" / "exercise_seen.json"


def _pulled(c, tmp_path, record, now):
    d = tmp_path / "own"
    channel.pull(d, channel=URL, credential=CRED, get=c.get, seen=record)
    return load_windows(d, now=now, seen=record)


# ── 1. A window whose first write already carries its end ───────────────────────────────────

def test_a_blob_first_written_closed_is_born_at_its_end():
    """The fake container, as Azure: a blob's Creation-Time is its first write — a window written
    open, at its start; one first written closed, at its end; closed later, its creation kept."""
    now = _now()
    c = FakeContainer()
    opened = _window("o1", start=now - timedelta(minutes=40))
    c.put(f"{URL}/o1.json", data=json.dumps(opened).encode())
    c.put(f"{URL}/o1.json", data=json.dumps({**opened, "end": now.isoformat()}).encode())
    c.put(f"{URL}/c1.json", data=json.dumps(_window("c1", start=now - timedelta(minutes=40),
                                                     end=now)).encode())
    assert c.created["o1.json"] == now - timedelta(minutes=40)
    assert c.created["c1.json"] == now
    # An end that does not read: dated from its start, never from the container's clock (2020).
    c.put(f"{URL}/u1.json", data=json.dumps({**_window("u1", start=now - timedelta(minutes=40)),
                                             "end": "not a date"}).encode())
    assert c.created["u1.json"] == now - timedelta(minutes=40)


def test_a_window_first_published_closed_long_after_its_start_is_refused(tmp_path, record, capsys):
    """Its opening never published, a window comes first closed, 40 min after its start: the watch
    takes its blob's creation — its close — for the moment it was written, refuses it as antedated,
    and never writes it down. It labels nothing: its cycles count as real (the safe side)."""
    now = _now()
    c = FakeContainer()
    w = _window(start=now - timedelta(minutes=40), end=now - timedelta(minutes=1))
    c.put(f"{URL}/r1.json", data=json.dumps(w).encode())
    assert _pulled(c, tmp_path, record, now) == []
    assert "antedated" in capsys.readouterr().out
    assert not record.exists() or "r1" not in json.loads(record.read_text())


def test_a_window_first_published_closed_soon_after_its_start_is_believed(tmp_path, record):
    """Closed within FUTURE_SKEW_S of its start, the same window is believed — and the watch's
    record keeps its blob's creation, its close, for when it was written."""
    now = _now()
    c = FakeContainer()
    end = now - timedelta(minutes=1)
    c.put(f"{URL}/r1.json", data=json.dumps(_window(start=now - timedelta(minutes=3), end=end)).encode())
    assert [w["run_id"] for w in _pulled(c, tmp_path, record, now)] == ["r1"]
    entry = json.loads(record.read_text())["r1"]
    assert entry["channel"] is True and entry["seen"] == end.isoformat()


def test_a_local_window_first_seen_closed_is_bounded_by_when_the_watch_saw_it(tmp_path, record, capsys):
    """Local, a window first written closed passes its file's mtime (its end is recent), but the
    watch's record takes the moment it first saw it: started 40 min before, it is refused."""
    import os
    now = _now()
    d = tmp_path / "local"
    d.mkdir()
    path = d / "r1.json"
    path.write_text(json.dumps(_window(start=now - timedelta(minutes=40), end=now - timedelta(minutes=1))))
    at = (now - timedelta(minutes=1)).timestamp()
    os.utime(path, (at, at))
    assert load_windows(d, now=now, seen=record) == []
    assert "before the watch first saw it" in capsys.readouterr().out
    assert json.loads(record.read_text())["r1"]["seen"] == now.isoformat()


# ── 3. The bound of a pulled window by its blob's creation ──────────────────────────────────

def test_a_window_started_long_after_its_blob_was_created_is_refused(tmp_path, record, capsys):
    """M390: a blob created 3 h ago carries a window that starts now. The kill leaves such a blob
    unread (``_never_open``); the watch must not believe it either: refused, said."""
    now = _now()
    c = FakeContainer()
    c.put(f"{URL}/r1.json", data=json.dumps(_window(start=now - timedelta(minutes=1))).encode())
    c.created["r1.json"] = now - timedelta(hours=3)
    assert _pulled(c, tmp_path, record, now) == []
    out = capsys.readouterr().out
    assert "blob r1.json refused, not pulled" in out and "after it was declared" in out


# ── 2. What the kill read of the channel ───────────────────────────────────────────────────

@pytest.fixture(scope="module")
def kill_script():
    spec = importlib.util.spec_from_file_location("orodruin_kill_a1c", KILL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _close(kill_script, c, said, now):
    *_, close = kill_script.steps("oid-1", VM, subscription="s", channel=URL, run=lambda a: "[]",
                                  credential=CRED, get=c.get, put=c.put, say=said.append,
                                  inflight=[], now=now)
    return close


def _opened_then_closed(c, rid, now):
    """A window published when it opened, then closed: its blob born at its start."""
    opened = _window(rid, start=now - timedelta(minutes=30))
    c.put(f"{URL}/{rid}.json", data=json.dumps(opened).encode())
    closed = {**opened, "end": (now - timedelta(minutes=20)).isoformat()}
    c.put(f"{URL}/{rid}.json", data=json.dumps(closed).encode())


def _channel_with_leftovers(now):
    """A channel of six blobs: one window closed, one too old to be open, one not named as a
    window, one past WINDOW_BYTES, one not JSON, one of another form."""
    c = FakeContainer()
    _opened_then_closed(c, "a1", now)
    old = now - timedelta(seconds=exercise.MAX_DURATION_S + exercise.FUTURE_SKEW_S
                          + channel.KILL_MARGIN_S + 60)
    c.put(f"{URL}/old.json", data=json.dumps(_window("old", start=old)).encode())
    c.put(f"{URL}/notes.txt", data=b"x")
    big = {**_window("big"), "padding": "x" * (exercise.WINDOW_BYTES + 1)}
    c.put(f"{URL}/big.json", data=json.dumps(big).encode())
    c.put(f"{URL}/junk.json", data=b"not json")
    c.put(f"{URL}/shape.json", data=json.dumps({"run_id": "shape"}).encode())
    for name in ("notes.txt", "junk.json", "shape.json"):   # written now, not by the fake's clock
        c.created[name] = now
    return c


def test_the_kill_says_what_it_listed_and_what_it_left(kill_script):
    """M391, M392: the close step said « no exercise window open in the channel (1 read: the whole
    channel) » over a channel where four blobs were never taken for a window. It says how many blobs
    it listed, how many it left and why, and that those it set aside were closed by none: the one
    not named as a window never believed by the watch, the three named as one not read, with the
    reserve on a copy the watch may have pulled before (M325)."""
    now = _now()
    said: list[str] = []
    _close(kill_script, _channel_with_leftovers(now), said, now)()
    assert ("the channel lists 6 blob(s), read whole: 1 window(s) downloaded, 1 believed; left: "
            "1 created too long ago to carry an open window, 1 not named as a window, 1 past "
            f"{exercise.WINDOW_BYTES} bytes, 1 unreadable, 1 out of a window's form") in said
    assert ("no exercise window open among the windows read — 3 blob(s) named as a window not read "
            "(too large, unreadable or out of a window's form), none of them closed: a copy the watch "
            f"pulled before stays open until its expiry, at most {exercise.MAX_DURATION_S // 3600} h "
            f"after it opened, plus {exercise.GRACE_AFTER_S // 60} min; 1 blob(s) not named as a "
            "window: never believed by the watch, none of them closed") in said
    assert not any("no exercise window open in the channel" in s for s in said)


def test_the_kill_says_no_window_open_when_it_read_every_blob_that_can_carry_one(kill_script):
    """Only a window closed: every blob that can carry an open window was read — said so, and
    only then."""
    now = _now()
    c = FakeContainer()
    _opened_then_closed(c, "a1", now)
    said: list[str] = []
    _close(kill_script, c, said, now)()
    assert said[-1] == "no exercise window open in the channel (every blob that can carry one read)"
    assert any(s.startswith("the channel lists 1 blob(s), read whole: 1 window(s) downloaded")
               for s in said)


def test_the_kill_says_what_it_read_beside_the_windows_it_closes(kill_script):
    """With an open window, the count is said too, and no « no window open »."""
    now = _now()
    c = FakeContainer()
    c.put(f"{URL}/z9.json", data=json.dumps(_window("z9", start=now - timedelta(minutes=5))).encode())
    said: list[str] = []
    _close(kill_script, c, said, now)()
    assert any(s.startswith("the channel lists 1 blob(s)") for s in said)
    assert json.loads(c.body("z9.json"))["closed_by"] == "orodruin-kill"
    assert not any("no exercise window open" in s for s in said)


_JUNK = {
    "unreadable": b"not json",
    "large": json.dumps({**_window("w1"), "padding": "x" * (exercise.WINDOW_BYTES + 1)}).encode(),
    "shape": json.dumps({**_window("w1"), "run_id": "other"}).encode(),
}


@pytest.mark.parametrize("kind", sorted(_JUNK))
def test_the_kill_never_says_never_believed_of_a_window_the_watch_pulled_then_rewritten(
        kill_script, tmp_path, record, kind):
    """M325: a window pulled by the watch, its blob then rewritten as junk (not JSON, past
    WINDOW_BYTES, out of a window's form). The watch's pull refuses the rewrite and keeps its first
    copy, open: it still believes it. The kill, which cannot read the blob, never says it « never
    believed by the watch »: it says the blob was not read and that a copy pulled before stays open
    until its expiry, bounded. A blob not named as a window stays « never believed »."""
    now = _now()
    c = FakeContainer()
    opened = _window("w1", start=now - timedelta(minutes=5))
    c.put(f"{URL}/w1.json", data=json.dumps(opened).encode())
    own = tmp_path / "own"
    channel.pull(own, channel=URL, credential=CRED, get=c.get, seen=record)
    c.clock = datetime.now(timezone.utc) + timedelta(minutes=1)   # newer than the watch's copy
    c.put(f"{URL}/w1.json", data=_JUNK[kind])           # rewritten: its creation kept
    c.put(f"{URL}/notes.txt", data=b"x")
    c.created["notes.txt"] = now
    channel.pull(own, channel=URL, credential=CRED, get=c.get, seen=record)
    believed = load_windows(own, now=now, seen=record)
    assert [(w["run_id"], w.get("end")) for w in believed] == [("w1", None)]   # still open
    said: list[str] = []
    _close(kill_script, c, said, now)()
    no_window = [s for s in said if "no exercise window open" in s]
    assert len(no_window) == 1
    reserve = (f"1 blob(s) named as a window not read (too large, unreadable or out of a window's "
               "form), none of them closed: a copy the watch pulled before stays open until its "
               f"expiry, at most {exercise.MAX_DURATION_S // 3600} h after it opened, plus "
               f"{exercise.GRACE_AFTER_S // 60} min")
    assert reserve in no_window[0]
    assert no_window[0].startswith("no exercise window open among the windows read — ")
    assert "never believed" not in no_window[0].split(";")[0]
    assert "1 blob(s) not named as a window: never believed by the watch" in no_window[0]


def test_the_kill_says_the_reserve_beside_the_windows_it_closes(kill_script):
    """M326: a window open is closed, and a blob named as a window cannot be read: the kill says
    the reserve too, never only the windows it closed."""
    now = _now()
    c = FakeContainer()
    c.put(f"{URL}/z9.json", data=json.dumps(_window("z9", start=now - timedelta(minutes=5))).encode())
    c.put(f"{URL}/junk.json", data=b"not json")
    c.created["junk.json"] = now
    said: list[str] = []
    _close(kill_script, c, said, now)()
    assert json.loads(c.body("z9.json"))["closed_by"] == "orodruin-kill"
    assert not any("no exercise window open" in s for s in said)
    assert any("a copy the watch pulled before stays open until its expiry" in s for s in said)


def test_pull_whole_counts_each_blob_once(tmp_path):
    """The tally: every blob listed counted once, in exactly one of its outcomes."""
    now = _now()
    tally: dict = {}
    (tmp_path / "w").mkdir()
    read = channel.pull_whole(tmp_path / "w", channel=URL, credential=CRED,
                              get=_channel_with_leftovers(now).get, say=lambda line: None,
                              now=now, tally=tally)
    assert read == 1
    assert tally == {"listed": 6, "old": 1, "name": 1, "large": 1, "unreadable": 1, "shape": 1}
    assert tally["listed"] == read + sum(v for k, v in tally.items() if k != "listed")
