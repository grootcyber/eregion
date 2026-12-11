"""SEC-L (#1985): what the channels may cost this host, in bytes read and in files kept.

- V-20: one read of a run's detections (``watch_channel.read_named``) holds a budget for its
  listing pages and its blobs together; past it, the read raises — the run is unknown, never a
  miss.
"""
from __future__ import annotations

import json

import pytest

import eregion_core.exercise_channel as channel
import eregion_core.watch_channel as wc
from tests.unit.fake_container import CRED, FakeContainer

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

