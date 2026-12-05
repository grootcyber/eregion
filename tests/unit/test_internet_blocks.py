"""BLK1 (#1479; decision of Jonathan, 02/12): a block of an Internet address expires 7 days after the last
detection of that address; each new detection renews it; a cap of guard of 200 blocks per NSG, the oldest
lifted past it; the watch lifts them itself, said in the VM's thread and traced. The exposed zone's 24 h
(SEC2c) unchanged.

The block and its lift go through the Azure connector on the in-memory Azure (tests/unit/fake_azure.py):
the lift takes off the block's rules, and only them. Every identifier is made up (repository public):
documentation addresses (RFC 5737), example names. No Azure, no model.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from glorfindel import config, internet_blocks, internet_lift, internet_seen, vm_notices
from glorfindel.exposed_zone import EXPIRY_S as EXPOSED_EXPIRY_S

from .fake_azure import FakeAzure, key, vm_id

A, B, C = "192.0.2.10", "192.0.2.20", "192.0.2.30"           # addresses of the Internet (RFC 5737)
WEEK = timedelta(seconds=internet_seen.EXPIRY_S)
WEB = vm_id("rg-app", "web")
LONG_AGO = datetime(2020, 1, 1, tzinfo=timezone.utc)


def _store(since: datetime = LONG_AGO, seen: dict | None = None) -> None:
    """The store of detections as written: its floor `since`, its addresses."""
    internet_seen.SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    internet_seen.SEEN_FILE.write_text(json.dumps({"since": since.isoformat(), "seen": seen or {}}))


@pytest.fixture(autouse=True)
def store(isolated_glorfindel_home):
    """A store that notes since long ago: an address absent from it was not seen since then."""
    _store()


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    path = tmp_path / "glorfindel-config.yaml"
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    path.write_text("")
    return path


@pytest.fixture
def azure(monkeypatch, cfg_file):
    """A VM behind its NIC's NSG on the in-memory Azure, and the connector on it."""
    from glorfindel.actions import AzureConnector
    f = FakeAzure()
    nsg = f.add_nsg("rg-app", "nsg-web")
    subnet = f.add_subnet("rg-net", "vnet", "app", None)
    f.add_vm("rg-app", "web", [{"rg": "rg-app", "name": "web-nic", "ips": ["10.0.0.4"], "subnet": subnet,
                                 "nsg": nsg}])
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "s")
    c = AzureConnector(dry_run=False, read_only=False)
    c._network, c._compute, c._subscription_id = f.network, f.compute, "s"
    return f, c, nsg


def _rules(f, nsg) -> set[str]:
    return set(f.nsgs[key(nsg)]["rules"])


def _entry(ip: str) -> dict:
    from glorfindel.actions import _load_block_entries
    return next((e for e in _load_block_entries(WEB) if e["ip"] == ip), {})


def _blocked_at(ip: str) -> datetime:
    return datetime.fromisoformat(_entry(ip)["blocked_at"])


def _set_blocked_at(ip: str, at: datetime) -> None:
    _set_blocked_at_text(ip, at.isoformat())


def _set_blocked_at_text(ip: str, text: str) -> None:
    from glorfindel.actions import _update_block_entry
    _update_block_entry(WEB, ip, blocked_at=text)


def _detection(ip: str, at: datetime | None, column: str = "SourceIP") -> dict:
    row = {column: ip, **({"TimeGenerated": at.isoformat()} if at else {})}
    return {"signal_id": "s", "event": "detection", "resource_id": WEB, "raw_signal": {"first_result_row": row},
            "context": {}}


def _notices(kind: str) -> list[dict]:
    return [n for n in vm_notices._read() if n.get("kind") == kind]


def _trace() -> list[dict]:
    if not internet_lift.TRACE_FILE.exists():
        return []
    return [json.loads(line) for line in internet_lift.TRACE_FILE.read_text().splitlines() if line]


# ── The expiry: 7 days after the last detection ──────────────────────────────────────────────

def test_a_block_of_the_internet_expires_7_days_after_its_last_detection(azure):
    """M9735: lifted at 7 days, not before — its rules gone, only them; said in its VM's thread, traced."""
    f, c, nsg = azure
    before = _rules(f, nsg)
    c.block_suspicious_ip(A, WEB)
    assert _rules(f, nsg) > before
    blocked = _blocked_at(A)
    assert internet_blocks.expiry_pass(c, blocked + WEEK - timedelta(minutes=1)) == []
    assert _entry(A)
    [r] = internet_blocks.expiry_pass(c, blocked + WEEK + timedelta(seconds=1))
    assert (r["outcome"], r["kind"]) == ("lifted", "expiry") and "7 days without a detection" in r["why"]
    assert _entry(A) == {} and _rules(f, nsg) == before
    [notice] = _notices(internet_lift.LIFTED_KIND)
    assert notice["resource_id"] == WEB and notice["level"] == "ok"
    assert f"lifted alone 1 block(s) of Internet addresses on web: {A}" in notice["text"]
    assert notice["detail"]["lifted"] == [{"ip": A, "kind": "expiry", "why": r["why"]}]
    [line] = _trace()
    assert (line["ip"], line["vm"], line["outcome"], line["kind"]) == (A, "web", "lifted", "expiry")


def test_the_exposed_zone_keeps_its_24_hours():
    assert EXPOSED_EXPIRY_S == 24 * 3600 and internet_seen.EXPIRY_S == 7 * 24 * 3600


@pytest.mark.parametrize("entry", [
    {"ip": A, "resource_id": WEB, "exposed": {"zone": "203.0.113.0/26"}},          # the exposed zone's: SEC2c
    {"ip": "10.1.2.3", "resource_id": WEB},                                       # a private address
    {"ip": "168.63.129.16", "resource_id": WEB},                                  # the platform
    {"ip": A, "resource_id": "arn:aws:ec2:eu-west-1:000000000000:instance/i-0"},  # AWS: nothing read there
    {"ip": "not-an-address", "resource_id": WEB},
    {"ip": A, "resource_id": ""},
])
def test_only_a_block_of_the_internet_is_judged(entry, cfg_file):
    """M9736: never an internal address, never the exposed zone's, never off Azure."""
    from glorfindel.client_network import load
    assert internet_blocks.of_internet(entry, config.load_glorfindel_config(), load()) is False
    assert internet_blocks.of_internet({"ip": A, "resource_id": WEB}, config.load_glorfindel_config(), load())


def test_an_address_of_never_block_is_never_lifted_as_one_of_the_internet(cfg_file):
    from glorfindel.client_network import load
    cfg_file.write_text(f"never_block: [{A}/32]\n")
    assert internet_blocks.of_internet({"ip": A, "resource_id": WEB}, config.load_glorfindel_config(), load()) is False


# ── The renewal: each detection ──────────────────────────────────────────────────────────────

def test_a_detection_of_the_address_renews_its_block(azure):
    """M9737: a detection 5 days in moves the expiry to 12 days — wherever it is seen, by its own moment."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    blocked = _blocked_at(A)
    seen = blocked + timedelta(days=5)
    other = _detection(A, seen, column="DestinationIp")
    other["resource_id"] = vm_id("rg-app", "other")
    assert internet_seen.note(other, now=seen + timedelta(minutes=3)) == [A]
    assert internet_blocks.expiry_pass(c, blocked + WEEK + timedelta(minutes=1)) == []
    assert internet_blocks.expiry_pass(c, seen + WEEK - timedelta(minutes=1)) == []
    [r] = internet_blocks.expiry_pass(c, seen + WEEK + timedelta(minutes=1))
    assert r["outcome"] == "lifted" and seen.isoformat()[:16].replace("T", " ") in r["why"]


def test_a_detection_noted_after_the_judgement_keeps_the_block(azure):
    """M9738: judged due, then — before its VM's lock — a detection noted: under the lock the store is read
    again, the block kept."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    late = _blocked_at(A) + WEEK + timedelta(hours=1)
    [entry] = internet_blocks.recorded()
    assert internet_blocks.due(entry, internet_seen.table(), late)
    internet_seen.note(_detection(A, late - timedelta(minutes=1)), now=late)
    r = internet_lift.lift(c, entry, "due", "expiry", late)
    assert (r["outcome"], r["detail"]) == ("renewed", "a detection of the address since") and _entry(A)


def test_a_block_written_anew_since_is_never_lifted_on_the_old_judgement(azure):
    """M9768."""
    from glorfindel.actions import _clear_block_state
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    [old] = internet_blocks.recorded()
    c.unblock_ip(A, WEB)
    _clear_block_state(WEB, A)
    c.block_suspicious_ip(A, WEB)
    _set_blocked_at(A, _blocked_at(A) + timedelta(seconds=1))
    r = internet_lift.lift(c, old, "due", "cap", datetime.now(timezone.utc) + 2 * WEEK)
    assert r["outcome"] == "renewed" and _entry(A)


def test_a_block_marked_of_the_exposed_zone_since_the_judgement_is_never_lifted(azure):
    """M9767: judged of the Internet, then written with the exposed zone's mark before the VM's lock (its
    `blocked_at` unchanged): under the lock, kept — the exposed zone keeps its own 24 h."""
    from glorfindel.actions import _update_block_entry
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    [entry] = internet_blocks.recorded()
    _update_block_entry(WEB, A, exposed={"zone": "203.0.113.0/26"})
    r = internet_lift.lift(c, entry, "due", "cap", _blocked_at(A) + 2 * WEEK)
    assert (r["outcome"], r["detail"]) == ("renewed", "of the exposed zone since") and "exposed" in _entry(A)


def test_the_store_notes_the_detection_s_own_moment_never_later_than_now():
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    internet_seen.note(_detection(A, now - timedelta(days=2)), now=now)
    internet_seen.note(_detection(A, now - timedelta(days=3)), now=now)              # an older one: kept the later
    internet_seen.note(_detection(B, now + timedelta(days=30)), now=now)             # in the future: now
    internet_seen.note({"event": "detection", "timestamp": "never", "context": {"suspicious_ip": C}}, now=now)
    table = internet_seen.table(now)
    assert table["seen"] == {A: (now - timedelta(days=2)).isoformat(), B: now.isoformat(), C: now.isoformat()}
    assert table["since"] == LONG_AGO.isoformat()
    assert internet_seen.note({"event": "recovery_complete", "context": {"suspicious_ip": A}}) == []
    later = now + WEEK + timedelta(days=1)
    internet_seen.note(_detection(C, later), now=later)
    table = internet_seen.table(later)
    assert set(table["seen"]) == {C} and table["since"] == LONG_AGO.isoformat()    # forgotten: the floor kept


def test_a_detection_dated_in_the_future_is_noted_now_and_its_block_expires_7_days_after(azure):
    """M9770: a clock ahead never keeps a block past 7 days from its note; a value ahead written by
    another hand reads as now at each pass (kept: the safe way)."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    at = _blocked_at(A) + timedelta(days=1)
    internet_seen.note(_detection(A, at + timedelta(days=30)), now=at)
    assert internet_seen.table(at)["seen"] == {A: at.isoformat()}
    assert internet_blocks.expiry_pass(c, at + WEEK - timedelta(minutes=1)) == []
    [r] = internet_blocks.expiry_pass(c, at + WEEK + timedelta(minutes=1))
    assert r["outcome"] == "lifted"
    c.block_suspicious_ip(B, WEB)
    _store(seen={B: "2999-01-01T00:00:00+00:00"})
    assert internet_blocks.expiry_pass(c, _blocked_at(B) + 52 * WEEK) == [] and _entry(B)


# ── The floor: an address absent from the store, not seen since it notes ─────────────────────

def test_a_first_deployment_lifts_nothing_at_its_first_pass_then_7_days_after_it(azure):
    """M9764: the blocks placed before the store (bree's 51, 19 days old) fall 7 days after the first pass,
    never at it — an absence from a store that noted nothing is no "never seen"."""
    f, c, nsg = azure
    internet_seen.SEEN_FILE.unlink()
    c.block_suspicious_ip(A, WEB)
    first = _blocked_at(A) + timedelta(days=19)
    assert internet_blocks.expiry_pass(c, first) == [] and _entry(A)
    assert internet_seen.table(first + 2 * WEEK)["since"] == first.isoformat()       # written at the first pass
    assert internet_blocks.expiry_pass(c, first + WEEK - timedelta(minutes=1)) == []
    [r] = internet_blocks.expiry_pass(c, first + WEEK + timedelta(minutes=1))
    assert r["outcome"] == "lifted" and _entry(A) == {}


def test_a_first_note_writes_the_floor_at_its_moment():
    internet_seen.SEEN_FILE.unlink()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    internet_seen.note(_detection(A, now - timedelta(hours=1)), now=now)
    assert internet_seen.table(now + WEEK) == {"since": now.isoformat(), "seen": {A: (now - timedelta(hours=1)).isoformat()}}


def test_a_store_deleted_starts_its_floor_again(azure):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    seen = _blocked_at(A) + timedelta(days=3)
    internet_seen.note(_detection(A, seen), now=seen)
    internet_seen.SEEN_FILE.unlink()
    late = _blocked_at(A) + WEEK + timedelta(minutes=1)
    assert internet_blocks.expiry_pass(c, late) == [] and _entry(A)                  # its floor now: kept
    [r] = internet_blocks.expiry_pass(c, late + WEEK)
    assert r["outcome"] == "lifted"


def test_a_store_of_the_former_shape_reads_its_floor_as_now(azure):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    internet_seen.SEEN_FILE.write_text(json.dumps({B: _blocked_at(A).isoformat()}))
    late = _blocked_at(A) + 2 * WEEK
    assert internet_blocks.expiry_pass(c, late) == [] and _entry(A)
    # bounded as every write (BLK1c): B, two weeks old, past the expiry, not carried over
    assert internet_seen.table(late) == {"since": late.isoformat(), "seen": {}}


def test_an_eviction_raises_the_floor_to_what_it_forgets(azure, monkeypatch):
    """M9771: an address evicted for room (`MAX_ADDRESSES`) is not seen since its moment at the latest:
    its block kept 7 days after it."""
    f, c, nsg = azure
    monkeypatch.setattr(internet_seen, "MAX_ADDRESSES", 1)
    c.block_suspicious_ip(A, WEB)
    seen = _blocked_at(A) + timedelta(days=3)
    internet_seen.note(_detection(A, seen), now=seen)
    internet_seen.note(_detection(B, seen + timedelta(hours=1)), now=seen + timedelta(hours=1))
    table = internet_seen.table(seen)
    assert set(table["seen"]) == {B} and table["since"] == seen.isoformat()
    assert internet_blocks.expiry_pass(c, _blocked_at(A) + WEEK + timedelta(minutes=1)) == [] and _entry(A)
    [r] = internet_blocks.expiry_pass(c, seen + WEEK + timedelta(minutes=1))
    assert r["outcome"] == "lifted"


@pytest.mark.parametrize("since", ["yesterday", None])
def test_a_floor_that_can_t_be_read_is_a_store_that_can_t_be_read(since):
    internet_seen.SEEN_FILE.write_text(json.dumps({"since": since, "seen": {}}))
    with pytest.raises(internet_seen.Unreadable):
        internet_seen.table()
    assert internet_seen.note(_detection(A, None)) == []
    assert json.loads(internet_seen.SEEN_FILE.read_text())["since"] == since           # never written over


def test_a_store_that_can_t_be_read_lifts_nothing_by_expiry_and_is_never_written_over(azure):
    """M9739: never a block lifted on a fact nobody can read — held, said by the pass."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    internet_seen.SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    internet_seen.SEEN_FILE.write_text("{not json")
    assert internet_seen.note(_detection(B, None)) == []
    assert internet_seen.SEEN_FILE.read_text() == "{not json"
    [held] = internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK)
    assert held["outcome"] == "held" and "internet_seen.json unreadable" in held["why"] and _entry(A)


def test_an_address_whose_moment_can_t_be_read_is_never_lifted_by_expiry(azure):
    """M9769."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    _store(seen={A: "yesterday"})
    assert internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK) == [] and _entry(A)


def test_a_block_whose_own_moment_can_t_be_read_is_never_lifted_by_expiry_whatever_the_store(azure):
    """M9765: `blocked_at` unreadable, a detection noted 8 days ago — held, never lifted on the note alone."""
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    now = datetime.now(timezone.utc)
    _set_blocked_at_text(A, "garbage")
    _store(seen={A: (now - timedelta(days=8)).isoformat()})
    [entry] = internet_blocks.recorded()
    assert internet_blocks.last_detection(entry, internet_seen.table(now), now) == (None, "its moment unreadable")
    assert internet_blocks.expiry_pass(c, now) == [] and _entry(A)


# ── The cap: 200 per NSG ─────────────────────────────────────────────────────────────────────

def test_past_the_cap_the_oldest_block_of_the_nsg_is_lifted(azure, monkeypatch):
    """M9740: 3 blocks on an NSG capped at 2 — the one whose last detection is the furthest lifted, said."""
    f, c, nsg = azure
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 2)
    for ip in (A, B, C):
        c.block_suspicious_ip(ip, WEB)
    now = datetime.now(timezone.utc)
    _set_blocked_at(A, now - timedelta(days=3))
    _set_blocked_at(B, now - timedelta(days=2))
    _set_blocked_at(C, now - timedelta(days=1))
    internet_seen.note(_detection(A, now - timedelta(hours=1)), now=now)          # A seen again: B the oldest
    [r] = internet_blocks.expiry_pass(c, now)
    assert (r["ip"], r["kind"], r["outcome"]) == (B, "cap", "lifted")
    assert "cap of 2 blocks on NSG rg-app/nsg-web passed (3 placed)" in r["why"]
    assert _entry(B) == {} and _entry(A) and _entry(C)
    [notice] = _notices(internet_lift.LIFTED_KIND)
    assert B in notice["text"] and "an NSG holds at most 2 blocks" in notice["text"]
    assert internet_blocks.expiry_pass(c, now) == []                                # at the cap: kept


def test_the_cap_counts_a_shared_pair_once_and_the_blocks_already_expired():
    def entry(ip, vm, nsg, rule, at):
        return {"ip": ip, "resource_id": vm_id("rg", vm), "vm_name": vm, "nsg": nsg, "rule": rule,
                "blocked_at": at.isoformat(), "placements": [{"nsg_rg": nsg.split("/")[0], "nsg_name": nsg.split("/")[1],
                                                              "rule": rule}]}
    now = datetime.now(timezone.utc)
    shared = [entry(A, "v1", "rg/sub", "glorfindel-block-perimeter", now), entry(A, "v2", "rg/sub", "glorfindel-block-perimeter", now)]
    own = [entry(B, "v1", "rg/sub", "glorfindel-block-v1", now - timedelta(days=1))]
    with patch.object(internet_blocks, "CAP_PER_NSG", 2):
        assert internet_blocks.over_cap(shared + own, shared + own, set(), None, now) == ([], [])
        expired = {id(own[0])}
        assert internet_blocks.over_cap(shared + own, shared, expired, None, now) == ([], [])
    with patch.object(internet_blocks, "CAP_PER_NSG", 1):
        [(victim, why, _nsg)], _ = internet_blocks.over_cap(shared + own, shared + own, set(), None, now)
        assert victim is own[0] and "(2 placed)" in why


def test_the_cap_counts_the_exposed_zone_s_blocks_and_lifts_only_the_internet_s(azure, cfg_file, monkeypatch, caplog):
    """M9766: an NSG capped at 2 holds a block of the exposed zone and two of the Internet — counted 3, the
    oldest of the Internet lifted, never the exposed zone's; an NSG past the cap with none of the
    Internet's left said once until it changes."""
    from glorfindel.actions import _update_block_entry
    f, c, nsg = azure
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 2)
    for ip in (A, B, C):
        c.block_suspicious_ip(ip, WEB)
    now = datetime.now(timezone.utc)
    _update_block_entry(WEB, A, exposed={"zone": "203.0.113.0/26"}, blocked_at=(now - timedelta(days=5)).isoformat())
    _set_blocked_at(B, now - timedelta(days=2))
    _set_blocked_at(C, now - timedelta(days=1))
    [r] = internet_blocks.expiry_pass(c, now)
    assert (r["ip"], r["kind"], r["outcome"]) == (B, "cap", "lifted") and "(3 placed)" in r["why"]
    assert _entry(A) and _entry(C)
    monkeypatch.setattr(internet_blocks, "CAP_PER_NSG", 0)
    cfg_file.write_text(f"never_block: [{C}/32]\n")               # C no longer of the Internet: nothing to lift
    with caplog.at_level("WARNING", logger="glorfindel.internet_blocks"):
        for _ in range(3):
            assert internet_blocks.expiry_pass(c, now) == []
        cfg_file.write_text("")
        [r] = internet_blocks.expiry_pass(c, now)              # C lifted, A the exposed zone's: kept
        internet_blocks.expiry_pass(c, now)
    stuck = [m for m in caplog.messages if "none of the Internet's left to lift" in m]
    assert stuck == [f"NSG over the cap of 0 blocks, none of the Internet's left to lift: rg-app/nsg-web ({n})"
                     for n in (2, 1)]                          # once, until it changes
    assert r["ip"] == C and _entry(A) and _entry(C) == {}


def test_a_lift_that_fails_is_kept_said_once_and_tried_again(azure):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    late = _blocked_at(A) + WEEK + timedelta(hours=1)
    f.write_denied = True
    for _ in range(2):
        [r] = internet_blocks.expiry_pass(c, late)
        assert r["outcome"] == "failed"
    assert _entry(A)
    [notice] = _notices(internet_lift.FAILED_KIND)
    assert notice["level"] == "failed" and f"glorfindel unblock {A}" in notice["text"]
    assert [t["outcome"] for t in _trace()] == ["failed", "failed"]
    f.write_denied = False
    [r] = internet_blocks.expiry_pass(c, late)
    assert r["outcome"] == "lifted" and _entry(A) == {}


def test_config_unreadable_judges_nothing(azure, cfg_file):
    f, c, nsg = azure
    c.block_suspicious_ip(A, WEB)
    cfg_file.write_text("never_block: [not, a, list\n")
    [held] = internet_blocks.expiry_pass(c, _blocked_at(A) + 2 * WEEK)
    assert held["outcome"] == "held" and "glorfindel-config.yaml unreadable" in held["why"] and _entry(A)


# ── The watch: a pass every minute, in its own thread; each detection noted ──────────────────

def _hk(**over):
    from glorfindel.watch.housekeeping import Housekeeping
    hk = Housekeeping.__new__(Housekeeping)
    hk.dry_run, hk.console, hk._output_lock = False, None, None
    hk.ttl_connector = SimpleNamespace(read_only=False)
    hk._internet_held = ""
    started: list = []
    hk._internet_thread = SimpleNamespace(busy=lambda: False, start=started.append)
    for k, v in over.items():
        setattr(hk, k, v)
    return hk, started


def test_the_watch_runs_the_expiry_every_minute_in_its_own_thread(cfg_file):
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    assert "hk._expire_internet," in (root / "glorfindel" / "watch" / "loop.py").read_text()
    hk, started = _hk()
    hk._expire_internet()
    assert started == []                                        # nothing recorded: no thread, no Azure call
    with patch.object(internet_blocks, "recorded", return_value=[{"ip": A}]):
        hk._expire_internet()
        assert started == [hk._internet_run]
        for over in ({"dry_run": True}, {"ttl_connector": SimpleNamespace(read_only=True)}):
            hk2, started2 = _hk(**over)
            hk2._expire_internet()
            assert started2 == []


def test_the_watch_says_a_hold_once_until_it_changes():
    import io
    import threading
    from rich.console import Console
    buf = io.StringIO()
    hk, _ = _hk(console=Console(file=buf, width=300), _output_lock=threading.Lock())
    held = [{"vm": "", "ip": "", "why": "store unreadable", "kind": "held", "outcome": "held", "detail": ""}]
    with patch.object(internet_blocks, "expiry_pass", return_value=held):
        hk._internet_run()
        hk._internet_run()
    assert buf.getvalue().count("Internet blocks: held") == 1


def test_each_detection_the_watch_dispatches_is_noted(monkeypatch):
    from glorfindel.watch.dispatch import Dispatcher
    noted: list = []
    monkeypatch.setattr(internet_seen, "note", lambda data: noted.append(data["signal_id"]))
    d = Dispatcher.__new__(Dispatcher)
    d.watch_channel = None
    monkeypatch.setattr(d, "_dispatch", lambda data, sig, source="": None, raising=False)
    d._rule_dispatch({"signal_id": "rule-1", "event": "detection", "resource_id": WEB})
    assert noted == ["rule-1"]
