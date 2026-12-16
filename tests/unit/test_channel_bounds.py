"""SEC-L (#1985): what the channels may cost this host, in bytes read and in files kept.

- V-20: one read of a run's detections (``watch_channel.read_named``) holds a budget for its
  listing pages and its blobs together; past it, the read raises — the run is unknown, never a
  miss.
- V-08: what the pulls of the campaigns, the run reports and Orodruin's word keep here is held
  like the windows (SEC-A1b): a ceiling, said once while it lasts, and a purge of what the channel
  no longer lists, 120 days after it came — after a listing seen whole only, never a file of this
  host's own, never through a link.
"""
from __future__ import annotations

import json
import os
import time

import pytest

import eregion_core.exercise_channel as channel
import eregion_core.pulled_room as room
import eregion_core.watch_channel as wc
from tests.unit.fake_container import CRED, URL, FakeContainer

WATCH_URL = "https://exampleaccount.blob.core.windows.net/watch"


def _detections(c: FakeContainer, run_id: str, n: int, size: int) -> None:
    for i in range(n):
        c.put(f"{WATCH_URL}/detections/{run_id}/s{i:03d}.json",
              data=json.dumps({"signal_id": f"s{i:03d}", "pad": "x" * size}).encode())


# ── V-20: the detections of a run, read within one budget ─────────────────────────────

def test_a_run_s_detections_are_read_whole_within_the_budget():
    c = FakeContainer(WATCH_URL)
    _detections(c, "R1", 3, 100)
    got = wc.read_named("R1", channel=WATCH_URL, credential=CRED, get=c.get)
    assert [name for name, _ in got] == ["s000", "s001", "s002"]


def test_a_read_past_its_budget_raises_and_stops_downloading(monkeypatch):
    """M5324: each blob is under MAX_BLOB_BYTES, but together they pass the read's budget —
    the read raises (unknown, never a miss) and downloads no more."""
    monkeypatch.setattr(wc, "MAX_DETECTIONS_BYTES", 4096)
    c = FakeContainer(WATCH_URL)
    _detections(c, "R1", 10, 1000)
    with pytest.raises(channel.Spent):
        wc.read_named("R1", channel=WATCH_URL, credential=CRED, get=c.get)
    assert 0 < len(c.gets) < 10


def test_the_budget_is_one_read_s_not_the_process_s(monkeypatch):
    """Each read starts its own budget: two runs read one after the other both pass."""
    monkeypatch.setattr(wc, "MAX_DETECTIONS_BYTES", 4096)
    c = FakeContainer(WATCH_URL)
    _detections(c, "R1", 2, 1000)
    _detections(c, "R2", 2, 1000)
    for run_id in ("R1", "R2", "R1"):
        assert len(wc.read_named(run_id, channel=WATCH_URL, credential=CRED, get=c.get)) == 2


# ── V-08: the ceiling where the campaigns, the run reports and Orodruin's word are pulled ──

OLD = time.time() - room.KEEP_S - 86400      # pulled more than 120 days ago


@pytest.fixture(autouse=True)
def _fresh_said():
    channel._full_dirs.clear()
    room._unpurged.clear()
    yield
    channel._full_dirs.clear()
    room._unpurged.clear()


def _campaign(c: FakeContainer, cid: str, runs=("R1",)) -> None:
    for rid in runs:
        c.put(f"{URL}/campaigns/{cid}/runs/{rid}.json", data=json.dumps({"run_id": rid}).encode())
    c.put(f"{URL}/campaigns/{cid}/manifest.json",
          data=json.dumps({"campaign_id": cid, "state": "done"}).encode())


def _pulled_here(root, cid: str, at: float | None = None) -> None:
    """A campaign pulled before: its manifest and its PULLED marker, written ``at``."""
    (root / cid).mkdir(parents=True)
    for name in ("manifest.json", channel.PULLED):
        (root / cid / name).write_text("{}")
        if at is not None:
            os.utime(root / cid / name, (at, at))


def _pull_campaigns(root, c, say=print):
    return channel.pull_campaigns(root, channel=URL, credential=CRED, get=c.get, say=say)


def test_no_new_campaign_is_pulled_past_the_ceiling_said_once(tmp_path, monkeypatch):
    """M5325: the campaigns pulled already fill the directory — a new campaign is not written,
    it waits (failed), said once while it lasts."""
    monkeypatch.setattr(room, "MAX_PULLED_FILES", 4)
    root = tmp_path / "campaigns"
    _pulled_here(root, "C0")                    # 3 entries: C0, its manifest, its marker
    c, said = FakeContainer(), []
    _campaign(c, "C1")
    assert _pull_campaigns(root, c, said.append) == (1, {"C1"})   # its run only, then full
    assert not (root / "C1" / "manifest.json").exists()
    assert _pull_campaigns(root, c, said.append) == (0, {"C1"})
    full = [s for s in said if "MAX_PULLED_FILES" in s]
    assert len(full) == 1 and "the campaigns pulled hold" in full[0]


def test_a_campaign_here_is_still_pulled_again_past_the_ceiling(tmp_path, monkeypatch):
    """The ceiling holds new files only: a manifest changed on the channel replaces its copy."""
    monkeypatch.setattr(room, "MAX_PULLED_FILES", 1)
    root = tmp_path / "campaigns"
    c = FakeContainer()
    _campaign(c, "C1", runs=())
    _pulled_here(root, "C1", at=0)
    assert _pull_campaigns(root, c) == (1, set())
    assert json.loads((root / "C1" / "manifest.json").read_text())["state"] == "done"


def test_no_new_run_report_is_pulled_past_the_ceiling_said_once_not_by_run(tmp_path, monkeypatch):
    monkeypatch.setattr(room, "MAX_PULLED_FILES", 2)
    runs = tmp_path / "glorfindel"
    (runs / channel.PULLED_RUNS).mkdir(parents=True)
    for rid in ("A", "B"):
        (runs / channel.PULLED_RUNS / rid).touch()
        (runs / f"{rid}.json").write_text("{}")
    c, said = FakeContainer(), []
    for rid in ("C", "D"):
        c.put(f"{URL}/runs/{rid}.json", data=b"{}")
    written, skipped = channel.pull_runs(runs, refusal=lambda r, rid: "", channel=URL,
                                         credential=CRED, get=c.get, say=said.append)
    assert (written, skipped) == (0, {}) and not (runs / "C.json").exists()
    assert len(said) == 1 and "the run reports pulled hold 2 files" in said[0]


def test_the_run_reports_pulled_are_counted_not_the_watch_s_own_files(tmp_path, monkeypatch):
    monkeypatch.setattr(room, "MAX_PULLED_FILES", 2)
    runs = tmp_path / "glorfindel"
    runs.mkdir()
    for i in range(5):
        (runs / f"watch-{i}_debug.jsonl").write_text("{}")
    c = FakeContainer()
    c.put(f"{URL}/runs/C.json", data=b"{}")
    assert channel.pull_runs(runs, refusal=lambda r, rid: "", channel=URL, credential=CRED,
                             get=c.get, say=print) == (1, {})


def test_a_room_counts_bytes_too_and_never_through_a_link(tmp_path, monkeypatch):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    for i in range(10):
        (elsewhere / f"{i}").write_text("x")
    d = tmp_path / "d"
    d.mkdir()
    (d / "big").write_bytes(b"x" * 300)
    (d / "link").symlink_to(elsewhere)
    assert room.held(d) == (2, 300 + os.lstat(d / "link").st_size)
    monkeypatch.setattr(room, "MAX_PULLED_BYTES", 300)
    said = []
    assert not room.Room(d, "x", said.append).admits() and len(said) == 1


# ── V-08: the purge of what the channel no longer lists ─────────────────────────────────

def test_a_campaign_the_channel_no_longer_lists_is_purged_120_days_after_it_came(tmp_path):
    """M5326: only the campaign pulled more than KEEP_S ago and no longer listed goes — never one
    pulled lately, one still listed, nor one of this host's own (no PULLED marker)."""
    root = tmp_path / "campaigns"
    _pulled_here(root, "GONE", at=OLD)
    (root / "GONE" / "report.md").write_text("r")
    _pulled_here(root, "RECENT")
    _pulled_here(root, "LISTED", at=OLD)
    (root / "OWN").mkdir()
    (root / "OWN" / "manifest.json").write_text("{}")
    os.utime(root / "OWN" / "manifest.json", (OLD, OLD))
    c, said = FakeContainer(), []
    _campaign(c, "LISTED", runs=())
    _pull_campaigns(root, c, said.append)
    assert sorted(p.name for p in root.iterdir()) == ["LISTED", "OWN", "RECENT"]
    assert any("1 campaign(s)" in s and "purged" in s for s in said)


def test_120_days_keep_what_the_coverage_s_evolution_reads(tmp_path):
    """M5326, Jonathan, 11/12: KEEP_S is 120 days. The coverage's evolution draws 12 weekly points, the
    oldest 77 days back, each reading the 30 days before it (WINDOW_DAYS): a campaign no longer listed,
    pulled 107 days ago, is still here (and a proof past its 30 days reads stale, not never); past 120
    days, purged."""
    assert room.KEEP_S == 120 * 86400
    oldest = (12 - 1) * 7 + 30    # eregion_console/coverage.py: EVOLUTION_WEEKS, WINDOW_DAYS (test_coverage.py)
    root = tmp_path / "campaigns"
    _pulled_here(root, "WEEKS", at=time.time() - oldest * 86400)
    _pulled_here(root, "PAST", at=time.time() - 121 * 86400)
    c = FakeContainer()
    _campaign(c, "OTHER", runs=())
    _pull_campaigns(root, c, lambda _s: None)
    assert sorted(p.name for p in root.iterdir()) == ["OTHER", "WEEKS"]


def test_nothing_is_purged_after_a_listing_cut_short(tmp_path, monkeypatch):
    monkeypatch.setattr(channel, "MAX_BLOBS", 1)
    root = tmp_path / "campaigns"
    _pulled_here(root, "GONE", at=OLD)
    c = FakeContainer()
    _campaign(c, "OTHER", runs=("R1", "R2"))
    _pull_campaigns(root, c)
    assert (root / "GONE" / channel.PULLED).exists()


def test_a_campaign_behind_a_link_is_never_purged(tmp_path):
    root, target = tmp_path / "campaigns", tmp_path / "target"
    _pulled_here(tmp_path, "target", at=OLD)
    root.mkdir()
    (root / "LINK").symlink_to(target)
    room.purge_campaigns(root, set())
    assert (target / channel.PULLED).exists() and (root / "LINK").is_symlink()


def test_a_run_report_the_channel_no_longer_lists_is_purged_with_its_mark(tmp_path):
    runs = tmp_path / "glorfindel"
    marks = runs / channel.PULLED_RUNS
    marks.mkdir(parents=True)
    for rid in ("GONE", "LISTED", "RECENT"):
        (runs / f"{rid}.json").write_text("{}")
        (marks / rid).touch()
    for path in (marks / "GONE", marks / "LISTED"):
        os.utime(path, (OLD, OLD))
    (runs / "OWN.json").write_text("{}")                  # a run of this host: no mark
    os.utime(runs / "OWN.json", (OLD, OLD))
    assert room.purge_runs(runs, marks, {"LISTED"}) == 1
    assert sorted(p.name for p in runs.glob("*.json")) == ["LISTED.json", "OWN.json", "RECENT.json"]
    assert sorted(p.name for p in marks.iterdir()) == ["LISTED", "RECENT"]


def test_orodruin_s_purge_takes_old_statuses_only_never_its_contract(tmp_path):
    d = tmp_path / "orodruin"
    (d / "requests").mkdir(parents=True)
    for name in ("contract.json", "drill-seen.json", "requests/r-old.json", "requests/r-listed.json"):
        (d / name).write_text("{}")
        os.utime(d / name, (OLD, OLD))
    (d / "requests" / "r-new.json").write_text("{}")
    assert room.purge_orodruin(d, {"requests/r-listed.json"}) == 1
    assert sorted(p.name for p in (d / "requests").iterdir()) == ["r-listed.json", "r-new.json"]
    assert (d / "contract.json").exists() and (d / "drill-seen.json").exists()



# ── V-08: the purge reached by the pulls of the run reports and of Orodruin's word ────────

R_OLD, R_LISTED = "r-20251101T000000Z-0a0a0a", "r-20261201T000000Z-0b0b0b"


def _cut(monkeypatch, how: str) -> None:
    """A listing cut short: past MAX_BLOBS names, or its pull's budget spent on a page
    (``skipped["listing"]``)."""
    if how == "blobs":
        monkeypatch.setattr(channel, "MAX_BLOBS", 1)
    else:
        monkeypatch.setattr(channel, "MAX_PULL_BYTES", 1)


def _runs_here(tmp_path):
    runs = tmp_path / "glorfindel"
    marks = runs / channel.PULLED_RUNS
    marks.mkdir(parents=True)
    (runs / "GONE.json").write_text("{}")
    (marks / "GONE").touch()
    os.utime(marks / "GONE", (OLD, OLD))
    c = FakeContainer()
    for rid in ("LISTED", "OTHER"):
        c.put(f"{URL}/runs/{rid}.json", data=b"{}")
    return runs, marks, c


def _pull_runs(runs, c, said):
    return channel.pull_runs(runs, refusal=lambda r, rid: "", channel=URL, credential=CRED,
                             get=c.get, say=said.append)


def test_a_pull_of_the_run_reports_seen_whole_purges_the_old_one_it_no_longer_lists(tmp_path):
    """M5338: the pull itself purges — a report pulled more than KEEP_S ago, no longer listed."""
    runs, marks, c = _runs_here(tmp_path)
    said = []
    assert _pull_runs(runs, c, said) == (2, {})
    assert not (runs / "GONE.json").exists() and not (marks / "GONE").exists()
    assert (runs / "LISTED.json").exists()
    assert any("1 run report(s)" in s and "purged" in s for s in said)


@pytest.mark.parametrize("how", ["blobs", "budget"])
def test_a_pull_of_the_run_reports_cut_short_purges_nothing(tmp_path, monkeypatch, how):
    """M5340: a listing not seen whole never says what the channel no longer holds."""
    _cut(monkeypatch, how)
    runs, marks, c = _runs_here(tmp_path)
    said = []
    written, skipped = _pull_runs(runs, c, said)
    assert ("listing" in skipped) == (how == "budget")
    assert (runs / "GONE.json").exists() and (marks / "GONE").exists()
    assert not any("purged" in s for s in said)


def _orodruin_here(tmp_path):
    d = tmp_path / "orodruin"
    (d / "requests").mkdir(parents=True)
    for name in ("contract.json", f"requests/{R_OLD}.json"):
        (d / name).write_text("{}")
        os.utime(d / name, (OLD, OLD))
    c = FakeContainer()
    for rid in (R_LISTED, "r-20261202T000000Z-0c0c0c"):
        c.put(f"{URL}/orodruin/requests/{rid}.json", data=b"{}")
    return d, c


def _pull_orodruin(d, c, said):
    return channel.pull_orodruin(d, channel=URL, credential=CRED, get=c.get, say=said.append)


def test_a_pull_of_orodruin_s_word_seen_whole_purges_the_old_status_it_no_longer_lists(tmp_path):
    """M5339: the pull itself purges a status written more than KEEP_S ago, no longer listed —
    never Orodruin's contract, old as it is and unlisted."""
    d, c = _orodruin_here(tmp_path)
    said = []
    _pull_orodruin(d, c, said)
    assert not (d / "requests" / f"{R_OLD}.json").exists()
    assert (d / "contract.json").exists()
    assert any("1 request status(es)" in s and "purged" in s for s in said)


@pytest.mark.parametrize("how", ["blobs", "budget"])
def test_a_pull_of_orodruin_s_word_cut_short_purges_nothing(tmp_path, monkeypatch, how):
    """M5340: a listing not seen whole never says what the channel no longer holds."""
    _cut(monkeypatch, how)
    d, c = _orodruin_here(tmp_path)
    said = []
    _, skipped = _pull_orodruin(d, c, said)
    assert ("listing" in skipped) == (how == "budget")
    assert (d / "requests" / f"{R_OLD}.json").exists()
    assert not any("purged" in s for s in said)
