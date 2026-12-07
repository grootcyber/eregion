"""The locks across processes (L27): the watch, the War Room and the CLI are separate
processes; only the flock part of `_vm_lock` / `_quarantine_lock` keeps them apart. The
invariant machine runs threads of one process — this is the other half."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="flock: POSIX only")

_WORKER = textwrap.dedent("""
    import sys, time
    from pathlib import Path
    from glorfindel import actions
    home, kind, name, log, hold = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4]), float(sys.argv[5])
    actions._ISOLATION_STATE_DIR = home / "isolation"
    lock = actions._vm_lock(name) if kind == "vm" else actions._quarantine_lock(name)
    with lock:
        with log.open("a") as fh:
            fh.write(f"in {time.monotonic():.6f}\\n")
        time.sleep(hold)
        with log.open("a") as fh:
            fh.write(f"out {time.monotonic():.6f}\\n")
""")


def _run_workers(tmp_path: Path, kind: str, name: str, n: int = 4, hold: float = 0.15) -> list[str]:
    log = tmp_path / f"{kind}.log"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    procs = [subprocess.Popen([sys.executable, "-c", _WORKER, str(tmp_path), kind, name, str(log), str(hold)],
                              env=env) for _ in range(n)]
    for p in procs:
        assert p.wait(timeout=60) == 0
    return log.read_text().split()[0::2]


@pytest.mark.parametrize("kind,name", [("vm", "web"), ("quarantine", "rg-sec/nsg-glorfindel-quarantine-westeurope")])
def test_one_process_at_a_time(tmp_path, kind, name):
    """Four processes take the same lock: their critical sections never overlap — every
    `in` is followed by its own `out` before the next `in`."""
    marks = _run_workers(tmp_path, kind, name)
    assert marks == ["in", "out"] * 4, marks


def test_the_vm_lock_is_by_name_whatever_the_case(tmp_path):
    """The canonical id and Log Analytics' lowercase id reach the same lock."""
    log = tmp_path / "vm.log"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    procs = [subprocess.Popen([sys.executable, "-c", _WORKER, str(tmp_path), "vm", vm, str(log), "0.15"], env=env)
             for vm in ("Db--01", "db--01", "DB--01")]
    for p in procs:
        assert p.wait(timeout=60) == 0
    assert log.read_text().split()[0::2] == ["in", "out"] * 3


def test_a_background_task_gives_up_on_a_lock_held_by_another_process(tmp_path):
    """The reassertion waits a bounded time (timeout) behind a write in another process,
    then lets it be — it doesn't queue behind a release that can take minutes."""
    from glorfindel import actions
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    holder = subprocess.Popen([sys.executable, "-c", _WORKER, str(tmp_path), "vm", "web",
                               str(tmp_path / "h.log"), "3"], env=env)
    try:
        deadline = time.monotonic() + 30
        while not (tmp_path / "h.log").exists():
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.05)
        old = actions._ISOLATION_STATE_DIR
        actions._ISOLATION_STATE_DIR = tmp_path / "isolation"
        try:
            started = time.monotonic()
            with pytest.raises(TimeoutError):
                with actions._vm_lock("web", timeout=0.5):
                    pass
            assert time.monotonic() - started < 2.5
        finally:
            actions._ISOLATION_STATE_DIR = old
    finally:
        holder.wait(timeout=60)


# ── SEC3 (V-10): the escalations store, written by several processes ──────────────────

_STORE_WRITER = textwrap.dedent("""
    import sys
    from pathlib import Path
    from glorfindel import escalations
    store, me, n = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    escalations._STORE = store
    for i in range(n):
        cid = escalations.record(signal_id=f"{me}-{i}", resource_id=f"/subscriptions/s/vm/{me}-{i}",
                                 action="isolate_vm", escalation_type="mode_hold", reason="r")
        if i % 3 == 0:
            escalations.resolve(cid, note="done")
        elif i % 3 == 1:
            escalations.set_verdict(cid, "right")
""")

_STORE_READER = textwrap.dedent("""
    import json, sys
    from pathlib import Path
    store, stop, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    reads = bad = 0
    while not stop.exists():
        try:
            text = store.read_text()
        except FileNotFoundError:
            continue
        reads += 1
        for line in text.splitlines():
            try:
                json.loads(line)
            except ValueError:
                bad += 1
        if text and not text.endswith("\\n"):
            bad += 1
    out.write_text(json.dumps({"reads": reads, "bad": bad}))
""")


def measure_store(tmp_path: Path, writers: int = 6, cards: int = 50) -> dict:
    """`writers` processes each record `cards` cards (one VM each), resolving a third and
    judging a third, while a reader reads the store in a loop: what is lost, what was read
    half-written. The writer imports `glorfindel.escalations` from PYTHONPATH — pointed at
    an older checkout, it measures that version (SEC3's report: before and after)."""
    store = tmp_path / "escalations.jsonl"
    stop, out = tmp_path / "stop", tmp_path / "reader.json"
    env = {**os.environ, "PYTHONPATH": os.environ.get("SEC3_STORE_PYTHONPATH")
           or str(Path(__file__).resolve().parents[2])}
    reader = subprocess.Popen([sys.executable, "-c", _STORE_READER, str(store), str(stop), str(out)], env=env)
    procs = [subprocess.Popen([sys.executable, "-c", _STORE_WRITER, str(store), f"w{k}", str(cards)], env=env)
             for k in range(writers)]
    try:
        codes = [p.wait(timeout=120) for p in procs]
    finally:
        stop.touch()
        reader.wait(timeout=60)
    entries = []
    for line in store.read_text().splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            pass
    by_id = {e["signal_id"]: e for e in entries}
    want = {f"w{k}-{i}" for k in range(writers) for i in range(cards)}
    resolved = {s for s in want if int(s.rsplit("-", 1)[1]) % 3 == 0}
    judged = {s for s in want if int(s.rsplit("-", 1)[1]) % 3 == 1}
    return {
        "codes": codes, "written": writers * cards, "lost": len(want - set(by_id)),
        "duplicated": len(entries) - len(by_id),
        "resolve_lost": len({s for s in resolved if s in by_id and by_id[s]["status"] != "resolved"}),
        "verdict_lost": len({s for s in judged if s in by_id and by_id[s].get("verdict") != "right"}),
        **json.loads(out.read_text()),
    }


def test_concurrent_writers_lose_no_card_and_no_reader_sees_half_a_store(tmp_path):
    """Lab L-12 measured 76 cards lost out of 301 concurrent writes, and a truncated read:
    each write read the store, changed it, and wrote it back over the others'. Under the
    store's lock, rewritten whole: nothing lost, nothing read half-written."""
    got = measure_store(tmp_path)
    assert got["codes"] == [0] * 6
    assert got["reads"] > 0
    assert {k: got[k] for k in ("lost", "duplicated", "resolve_lost", "verdict_lost", "bad")} == {
        "lost": 0, "duplicated": 0, "resolve_lost": 0, "verdict_lost": 0, "bad": 0}, got


class _ReadMidWrite:
    """A file being written, a reader reading the store (`look`) at several cuts of each write — a
    quarter, a half, three quarters, and one character before its end: never only on a line's edge,
    where a store rewritten in place would read as the one before (CI6e, review: two cards of one
    length, cut at the half, read whole). The moments a reader in another process may fall on."""

    def __init__(self, f, look):
        self._f, self._look = f, look

    def write(self, text):
        cuts = sorted({c for c in (len(text) // 4, len(text) // 2, 3 * len(text) // 4, len(text) - 1)
                       if 0 < c < len(text)})
        done, n = 0, 0
        for cut in cuts:
            n += self._f.write(text[done:cut])
            self._f.flush()
            self._look()
            done = cut
        return n + self._f.write(text[done:])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return self._f.__exit__(*exc)

    def __getattr__(self, name):
        return getattr(self._f, name)


def test_a_concurrent_reader_mid_write_reads_the_store_whole_never_half(monkeypatch):
    """CI6e (#553, M1223, M1224): the race above reads half a store only at times. Here the reader
    reads at the worst moments, at every write: a quarter, a half, three quarters of it done, and
    all but its last character. The store is rewritten whole, through a temporary file — the reader
    reads it as it was, whole: never a store cut short (rewritten in place, M1223), nor half a line
    (a card appended, M1224). The two cards differ in length: no cut falls on the first's end."""
    import builtins
    import io
    from glorfindel import escalations
    store = escalations._STORE                       # the conftest's: in this test's tmp_path
    escalations.record(signal_id="s-1", resource_id="/subscriptions/s/vm/a", action="isolate_vm",
                       escalation_type="mode_hold", reason="r")
    before, seen, real_open = store.read_text(), [], io.open

    def opening(file, mode="r", *args, **kwargs):
        f = real_open(file, mode, *args, **kwargs)
        here = isinstance(file, int) or str(file).startswith(str(store.parent))
        return _ReadMidWrite(f, lambda: seen.append(store.read_text())) if here and set(mode) & set("wa") else f
    with monkeypatch.context() as m:
        m.setattr(io, "open", opening)               # Path.open, os.fdopen
        m.setattr(builtins, "open", opening)         # open()
        escalations.record(signal_id="s-2", resource_id="/subscriptions/s/vm/b-of-another-length",
                           action="isolate_vm", escalation_type="mode_hold", reason="r, said at more length")
    after = store.read_text()
    assert seen, "no write of the store went through open: nothing was read mid-write"
    assert after.startswith(before) and len(after.splitlines()) == 2
    assert len(seen) >= 4 and len(after) != 2 * len(before)
    assert all(text in (before, after) for text in seen), seen


_HOLDER_UNTIL = textwrap.dedent("""
    import fcntl, sys, time
    from pathlib import Path
    lock_file, ready, stop = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    with open(lock_file, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        ready.write_text("in")
        deadline = time.monotonic() + 60
        while not stop.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
""")


def _waits_for_another_process(tmp_path: Path, lock_file: Path, write) -> None:
    """Another process holds `lock_file`'s flock (as any version of the code takes it: flock on
    the file): `write`, in a thread of this one, waits — and goes through once it lets go."""
    import threading
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    ready, stop = tmp_path / "held", tmp_path / "let-go"
    holder = subprocess.Popen([sys.executable, "-c", _HOLDER_UNTIL, str(lock_file), str(ready), str(stop)],
                              env=env)
    done = threading.Event()
    try:
        deadline = time.monotonic() + 30
        while not ready.exists():
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.05)
        threading.Thread(target=lambda: (write(), done.set()), daemon=True).start()
        assert not done.wait(0.6), "written while another process held the lock"
    finally:
        stop.touch()
        assert holder.wait(timeout=60) == 0
    assert done.wait(30), "never written once the other process let go"


def test_the_incident_registry_waits_for_another_process_s_write(tmp_path):
    """CI6e (#553, M2915): the race below loses an incident between two processes only at times.
    Here, every time: while another process holds the registry's flock, a write of this one waits —
    its thread lock alone would let it through."""
    from glorfindel.incidents import IncidentRegistry
    path = tmp_path / "incidents.jsonl"
    reg = IncidentRegistry(path=path, ttl_s=3600)
    _waits_for_another_process(tmp_path, path.with_name(path.name + ".lock"),
                               lambda: reg.get_or_create("/subscriptions/s/vm/a", ttp="T1486"))
    assert reg.get_active("/subscriptions/s/vm/a") is not None


_FILE_HOLDER = textwrap.dedent("""
    import sys, time
    from pathlib import Path
    from glorfindel.response.locks import _file_lock
    lock_file, ready, hold = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
    with _file_lock(lock_file):
        ready.write_text("in")
        time.sleep(hold)
""")


def test_the_store_lock_gives_up_within_its_timeout(tmp_path):
    """`_file_lock(timeout=…)` (I3F, #292), what the invariant machine's scheduler takes it
    with: behind another process's flock, or another thread of this one, it raises
    TimeoutError within its bound and holds nothing — the lock is free again after."""
    import threading
    from glorfindel.response.locks import _file_lock
    lock_file = tmp_path / "escalations.jsonl.lock"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    holder = subprocess.Popen([sys.executable, "-c", _FILE_HOLDER, str(lock_file),
                               str(tmp_path / "ready"), "3"], env=env)
    try:
        deadline = time.monotonic() + 30
        while not (tmp_path / "ready").exists():
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.05)
        for timeout in (0, 0.5):
            started = time.monotonic()
            with pytest.raises(TimeoutError):
                with _file_lock(lock_file, timeout=timeout):
                    pass
            assert time.monotonic() - started < 2.5
    finally:
        holder.wait(timeout=60)
    with _file_lock(lock_file, timeout=0):          # the other process gone: free, nothing held here
        pass

    taken, release = threading.Event(), threading.Event()

    def hold():
        with _file_lock(lock_file):
            taken.set()
            release.wait(10)

    th = threading.Thread(target=hold)
    th.start()
    try:
        assert taken.wait(10)
        with pytest.raises(TimeoutError):
            with _file_lock(lock_file, timeout=0):
                pass
    finally:
        release.set()
        th.join(10)
    with _file_lock(lock_file, timeout=0):
        with _file_lock(lock_file, timeout=0):      # re-entrant within a thread
            pass


# ── SEC4b: the proposed rules' store, written by several processes ────────────────────

_PROPOSALS_WRITER = textwrap.dedent("""
    import sys
    from pathlib import Path
    from glorfindel import proposed_rules
    store, me, n, base = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
    proposed_rules._STORE = store
    for i in range(n):
        pid = proposed_rules.record(
            run_id=f"{me}-{i}", ttp="T1486", resource_id=f"/subscriptions/s/vm/{me}-{i}",
            rule_name=f"rule-{me}-{i}", source="azure_monitor", workspace_id="", query="Perf",
            interval_s=60, explanation="e", confidence=0.5, analysis="a")
        if i % 3 == 0:
            proposed_rules.reject(pid)
        elif i % 3 == 1:
            proposed_rules.approve(pid, base)
""")


def measure_proposals(tmp_path: Path, writers: int = 4, proposals: int = 15) -> dict:
    """`writers` processes each record `proposals` proposals, rejecting a third and approving
    a third, while a reader reads the store in a loop: what is lost, what was read
    half-written. PYTHONPATH from SEC4B_STORE_PYTHONPATH measures another checkout (before
    and after, in SEC4b's report). Their HOME is the test's: approve writes the client's
    layer there."""
    store = tmp_path / "proposed_rules.jsonl"
    stop, out = tmp_path / "stop", tmp_path / "reader.json"
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "home").mkdir()
    env = {**os.environ, "HOME": str(tmp_path / "home"),
           "PYTHONPATH": os.environ.get("SEC4B_STORE_PYTHONPATH") or str(root)}
    base = str(root / "rules" / "azure" / "detection_rules.yaml")
    reader = subprocess.Popen([sys.executable, "-c", _STORE_READER, str(store), str(stop), str(out)],
                              env=env, cwd=tmp_path)
    procs = [subprocess.Popen([sys.executable, "-c", _PROPOSALS_WRITER, str(store), f"w{k}", str(proposals), base],
                              env=env, cwd=tmp_path) for k in range(writers)]
    try:
        codes = [p.wait(timeout=300) for p in procs]
    finally:
        stop.touch()
        reader.wait(timeout=60)
    entries = []
    for line in store.read_text().splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            pass
    by_run = {e["run_id"]: e for e in entries}
    want = {f"w{k}-{i}" for k in range(writers) for i in range(proposals)}

    def status_lost(mod: int, status: str) -> int:
        return len({r for r in want if int(r.rsplit("-", 1)[1]) % 3 == mod and r in by_run
                    and by_run[r]["status"] != status})
    return {"codes": codes, "written": writers * proposals, "lost": len(want - set(by_run)),
            "duplicated": len(entries) - len(by_run), "reject_lost": status_lost(0, "rejected"),
            "approve_lost": status_lost(1, "approved"), **json.loads(out.read_text())}


def test_concurrent_proposals_lose_none_and_no_reader_sees_half_a_store(tmp_path):
    """record appended, approve and reject read the whole store and wrote it back over the
    others' (as the escalations before SEC3, V-10). Under the store's lock, rewritten
    whole: nothing lost, nothing read half-written."""
    got = measure_proposals(tmp_path)
    assert got["codes"] == [0] * 4
    assert got["reads"] > 0
    assert {k: got[k] for k in ("lost", "duplicated", "reject_lost", "approve_lost", "bad")} == {
        "lost": 0, "duplicated": 0, "reject_lost": 0, "approve_lost": 0, "bad": 0}, got


# ── SEC13 (V-10): the incident registry, written by the watch and `glorfindel respond` ──

_INCIDENTS_WRITER = textwrap.dedent("""
    import sys
    from pathlib import Path
    from glorfindel.incidents import IncidentRegistry
    path, me, n = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    reg = IncidentRegistry(path=path, ttl_s=3600)
    for i in range(n):
        inc = reg.get_or_create(f"/subscriptions/s/vm/{me}-{i}", ttp="T1486")
        reg.record_action(inc.incident_id, "snapshot", "ok")
        if i % 2 == 0:
            reg.resolve(inc.incident_id)
""")


def measure_incidents(tmp_path: Path, writers: int = 2, incidents: int = 60) -> dict:
    """`writers` processes — the watch and `glorfindel respond` are two — each open
    `incidents` incidents (one VM each), record an action on each and resolve one in two,
    while a reader reads the registry in a loop: what is lost, what was read half-written.
    PYTHONPATH from SEC13_INCIDENTS_PYTHONPATH measures another checkout (before and after)."""
    path = tmp_path / "incidents.jsonl"
    stop, out = tmp_path / "stop", tmp_path / "reader.json"
    env = {**os.environ, "PYTHONPATH": os.environ.get("SEC13_INCIDENTS_PYTHONPATH")
           or str(Path(__file__).resolve().parents[2])}
    reader = subprocess.Popen([sys.executable, "-c", _STORE_READER, str(path), str(stop), str(out)], env=env)
    procs = [subprocess.Popen([sys.executable, "-c", _INCIDENTS_WRITER, str(path), f"w{k}", str(incidents)],
                              env=env) for k in range(writers)]
    try:
        codes = [p.wait(timeout=180) for p in procs]
    finally:
        stop.touch()
        reader.wait(timeout=60)
    rows = []
    for line in path.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    by_vm = {r["resource_id"].rsplit("/", 1)[-1]: r for r in rows}
    want = {f"w{k}-{i}" for k in range(writers) for i in range(incidents)}
    return {
        "codes": codes, "lost": len(want - set(by_vm)), "duplicated": len(rows) - len(by_vm),
        "action_lost": len({v for v in want if v in by_vm and not by_vm[v]["actions_taken"]}),
        "resolve_lost": len({v for v in want if int(v.rsplit("-", 1)[1]) % 2 == 0 and v in by_vm
                             and by_vm[v]["state"] != "resolved"}),
        "mode": oct(path.stat().st_mode & 0o777),
        **json.loads(out.read_text()),
    }


def test_two_processes_lose_no_incident_and_no_reader_sees_half_a_registry(tmp_path):
    """The watch and `glorfindel respond` each hold an IncidentRegistry on the same file: its
    thread lock kept their own threads apart, never the two processes — each rewrite read the
    file, changed it and wrote it back over the other's, in place. Under the registry's flock,
    rewritten whole (temporary file, 0600): nothing lost, nothing read half-written."""
    got = measure_incidents(tmp_path)
    assert got["codes"] == [0, 0]
    assert got["reads"] > 0
    assert {k: got[k] for k in ("lost", "duplicated", "action_lost", "resolve_lost", "bad", "mode")} == {
        "lost": 0, "duplicated": 0, "action_lost": 0, "resolve_lost": 0, "bad": 0, "mode": "0o600"}, got


# ── I11g (#508): the readiness file, written by the watch and the console ─────────────

_READINESS_WRITER = textwrap.dedent("""
    import sys
    from pathlib import Path
    from glorfindel import readiness
    readiness._STATE_FILE, me, n = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    for i in range(n):
        readiness.record_quarantine_refusal(f"/subscriptions/s/resourceGroups/rg/providers/"
                                            f"Microsoft.Compute/virtualMachines/{me}-{i}", ["policy"])
""")

# What every version of the readiness lock took: an flock on `readiness.lock`, beside the file.
_READINESS_OLD_HOLDER = textwrap.dedent("""
    import fcntl, sys, time
    from pathlib import Path
    lock_file, ready, hold = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
    with open(lock_file, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        ready.write_text("in")
        time.sleep(hold)
""")


def test_two_processes_lose_no_readiness_record(tmp_path):
    """The watch (the tracker, an isolation's quarantine refusal) and the console (an activation)
    rewrite the readiness file: each read-modify-write under the shared lock of the local files
    (`_file_lock`, I11g) — nothing lost between two processes."""
    path = tmp_path / "readiness.json"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    procs = [subprocess.Popen([sys.executable, "-c", _READINESS_WRITER, str(path), f"w{k}", "40"], env=env)
             for k in range(2)]
    assert [p.wait(timeout=180) for p in procs] == [0, 0]
    got = {k.rsplit("--", 1)[0] for k, rec in json.loads(path.read_text()).items()   # `<name>--<id hash>`
           if rec.get("quarantine_refused")}
    assert got == {f"w{k}-{i}" for k in range(2) for i in range(40)}, sorted(got)


_RID = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/{}"


@pytest.mark.parametrize("watch", ["assessment", "refusal"])
def test_a_console_check_again_beside_a_watchs_write_loses_neither_record(tmp_path, monkeypatch, watch):
    """SRV1 (#1808): since ISO36 (60e23b1a8) a quarantine refusal is recorded under the readiness lock it takes
    itself, around `_update`: the two races of I11g (`_I11G_RACES`, `tests/unit/test_invariant_regressions.py`),
    both through `record_quarantine_refusal`, no longer see the lock of `_update` (M3551 survived the gate of
    the 0.8.0). The other writers rely on it alone: the console's
    « check again » (FS1f), the tracker's assessment. The watch's write held between its read and its write
    until the console has read too, half a second at most: under the lock the console never reads before it,
    and both records stay — without it, both read an empty file and one record is written over (a VM checked
    again never checked, or its verdict gone)."""
    import threading

    from glorfindel import readiness
    monkeypatch.setattr(readiness, "_STATE_FILE", tmp_path / "readiness.json")
    real_read, real_write = readiness._read, readiness._write
    writing, console_read = threading.Event(), threading.Event()

    def read():
        data = real_read()
        if threading.current_thread().name == "console":
            console_read.set()
        return data

    def write(data):
        if threading.current_thread().name == "watch":
            writing.set()
            console_read.wait(timeout=0.5)
        real_write(data)
    monkeypatch.setattr(readiness, "_read", read)
    monkeypatch.setattr(readiness, "_write", write)

    def by_the_watch():
        if watch == "refusal":
            readiness.record_quarantine_refusal(_RID.format("web"), ["policy"])
        else:
            readiness.record_assessment({"vm": "web", "verdict": "ready", "reserve_codes": [], "reasons": []},
                                        _RID.format("web"))
    first = threading.Thread(target=by_the_watch, name="watch", daemon=True)
    first.start()
    assert writing.wait(timeout=10), "the watch never wrote"
    second = threading.Thread(target=readiness.check_again, args=(_RID.format("db"),), name="console", daemon=True)
    second.start()
    first.join(timeout=10)
    second.join(timeout=10)
    assert not first.is_alive() and not second.is_alive()
    got = {k.rsplit("--", 1)[0]: rec for k, rec in json.loads((tmp_path / "readiness.json").read_text()).items()}
    assert set(got) == {"web", "db"}, got
    assert got["db"].get("recheck") is True
    assert got["web"].get("verdict" if watch == "assessment" else "quarantine_refused"), got


# ACK1 (#1810): an activation's acknowledgment (`glorfindel activate`, or the watch noting the reserves a signed
# request carries) beside another writer of the same VM's record, in another process — and (r2, P1) an erase
# that reads before it writes beside an old record's migration. The first holds after its first read of the file
# until the second has returned (`second-done`), half a second at most: under the lock, the second waits for the
# first's write; without it, the second runs whole between the first's read and its write.
_ACK_RACER = textwrap.dedent("""
    import sys, time
    from pathlib import Path
    import glorfindel.actions  # noqa: F401  (revoke's import, done before the race)
    from glorfindel import readiness
    state, me, op, codes, sync = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], Path(sys.argv[5])
    readiness._STATE_FILE = state
    rid = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/web"

    def until(f, limit):
        deadline = time.monotonic() + limit
        while not f.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        return f.exists()
    if me == "first":
        real, held = readiness._read, []

        def read():
            data = real()
            if not held:
                held.append(True)
                (sync / "first-read").touch()
                until(sync / "second-done", 0.5)
            return data
        readiness._read = read
    else:
        (sync / "second-ready").touch()
        assert until(sync / "first-read", 120), "the first never read"
    if op == "acknowledge":
        readiness.acknowledge(rid, codes.split(","), me)
    elif op == "revoke":
        readiness.revoke(rid)
    elif op == "clear":
        readiness.clear_quarantine_refusal(rid)
    else:                   # "assess-other": a homonym in another group checked, an old record by name migrated
        readiness.record_assessment({"vm": "web", "verdict": "ready", "reserve_codes": [], "reasons": []},
                                    rid.replace("/rg/", "/rg2/"))
    (sync / f"{me}-done").touch()
""")


def _ack_race(tmp_path: Path, first: list[str], second: list[str]) -> dict:
    """`first` and `second` (an operation, its codes) in two processes on the same VM's record; the file
    after both."""
    sync = tmp_path / "sync"
    sync.mkdir()
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}

    def start(me, op):
        return subprocess.Popen([sys.executable, "-c", _ACK_RACER, str(tmp_path / "readiness.json"), me,
                                 op[0], ",".join(op[1:]) or "-", str(sync)], env=env)
    procs = [start("second", second)]
    deadline = time.monotonic() + 120
    while not (sync / "second-ready").exists():
        assert time.monotonic() < deadline and procs[0].poll() is None, "the second never got ready"
        time.sleep(0.02)
    procs.insert(0, start("first", first))
    assert [p.wait(timeout=180) for p in procs] == [0, 0]
    return json.loads((tmp_path / "readiness.json").read_text())


def test_two_activations_at_once_keep_both_sets_of_acknowledged_reserves(tmp_path):
    """ACK1 (#1810): `acknowledge` read the codes acknowledged out of the lock, then wrote their merge under
    `_update`'s: two activations at once each merged into an empty set, and the last one written dropped the
    other's codes. Read under the lock that writes the merge, both sets stay."""
    (rec,) = _ack_race(tmp_path, ["acknowledge", "c1"], ["acknowledge", "c2"]).values()
    assert rec.get("acknowledged") == ["c1", "c2"], rec


def test_a_revoke_beside_an_activation_is_never_written_over_by_the_set_read_before_it(tmp_path, monkeypatch):
    """ACK1 (#1810), the case that counts: the watch puts the VM back in human_only (`revoke`) while an
    activation acknowledges more reserves. Out of the lock, the activation's read came before the revoke and
    its write after: the codes revoked written back, merged with the new ones under this write's date and author
    (`first`) — a VM back in human_only keeping reserves accepted. Under the lock, after both, either the VM is
    revoked (nothing acknowledged), or the acknowledgment came after the revoke whole (its new codes alone),
    never the codes read before it. The whole disarm (the mode written, then `revoke`) beside an activation's two
    steps: `test_a_disarm_beside_an_activation_never_leaves_its_reserves_acknowledged` (B1, test_config_queue.py)."""
    from glorfindel import readiness
    monkeypatch.setattr(readiness, "_STATE_FILE", tmp_path / "readiness.json")
    readiness.record_assessment({"vm": "web", "verdict": "reserve", "reserve_codes": ["c1", "c2"], "reasons": []},
                                _RID.format("web"))
    readiness.acknowledge(_RID.format("web"), ["c1"], "before")
    (rec,) = _ack_race(tmp_path, ["acknowledge", "c2"], ["revoke"]).values()
    if "acknowledged" not in rec:
        assert not {"acknowledged_at", "acknowledged_by"} & set(rec), rec
    else:
        assert rec["acknowledged"] == ["c2"] and rec["acknowledged_by"] == "first", rec
    assert rec.get("verdict") == "reserve", rec


@pytest.mark.parametrize("first", ["clear", "revoke"])
def test_an_erase_beside_an_old_records_migration_never_leaves_an_empty_record(tmp_path, first):
    """ACK1 r2 (P1): `clear_quarantine_refusal` and `revoke` by id read the record out of the lock (« is there
    anything to erase? »), then erase under `_update`'s. An old record keyed by name alone (`web`, no resource id,
    before Q3) belongs to the first id that writes it: migrated meanwhile to a homonym in another group (its
    assessment, in the other process), the erase found no record of its own any more and created one, empty —
    `web` now two records, its name ambiguous, `get("web")` None. Read under the lock that erases, either the
    erase took the old record (its fields kept, the one erased gone) or it finds nothing and writes nothing."""
    old = {"vm": "web", "verdict": "reserve", "reserve_codes": ["c1"], "reasons": [], "checked_at": "t",
           "acknowledged": ["c1"], "quarantine_refused": {"at": "t", "errors": ["denied"]}}
    (tmp_path / "readiness.json").write_text(json.dumps({"web": old}))
    data = _ack_race(tmp_path, [first], ["assess-other"])
    assert all(data.values()), data                                   # never a record created empty
    erased = "quarantine_refused" if first == "clear" else "acknowledged"
    mine = [r for r in data.values() if "resource_id" not in r]       # the old record, taken by the erase
    assert all(r.get("verdict") == "reserve" and erased not in r for r in mine), data


def test_the_readiness_lock_is_the_file_every_version_took(tmp_path, monkeypatch):
    """`readiness.lock` beside `readiness.json`, as before I11g: a console of the version before,
    holding it, keeps a newer watch's write waiting until it lets go — never two writers at once
    during an upgrade, one of each version."""
    from glorfindel import readiness
    monkeypatch.setattr(readiness, "_STATE_FILE", tmp_path / "readiness.json")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    holder = subprocess.Popen([sys.executable, "-c", _READINESS_OLD_HOLDER, str(tmp_path / "readiness.lock"),
                               str(tmp_path / "ready"), "1.5"], env=env)
    try:
        deadline = time.monotonic() + 30
        while not (tmp_path / "ready").exists():
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.05)
        started = time.monotonic()
        readiness.record_quarantine_refusal("/subscriptions/s/resourceGroups/rg/providers/"
                                            "Microsoft.Compute/virtualMachines/web", ["policy"])
        assert time.monotonic() - started > 0.8, "written while the other version held readiness.lock"
    finally:
        holder.wait(timeout=60)


# SEC-B (audit du 06/11, V-10): the watch's registers of the action queue — the nonces seen, the
# proposals consumed — read, changed and written back by two processes on one HOME (a second watch,
# the CLI): each claim kept, none lost. The read is slowed, so that without the lock between
# processes two writers would read the same register and the last would drop the other's claim.
_REGISTER_WRITER = textwrap.dedent("""
    import sys, time
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    from eregion_core import action_queue as aq
    path, kind, who, n = Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4])
    register = aq.SeenFile(path) if kind == "seen" else aq.ConsumedFile(path)
    real = type(register)._read

    def slow(self):
        got = real(self)
        time.sleep(0.02)
        return got
    type(register)._read = slow
    now = datetime.now(timezone.utc)
    for k in range(n):
        if kind == "seen":
            nonce = (who * 32)[:24] + f"{k:08x}"
            assert register.claim(nonce, now + timedelta(days=1), now)
        else:
            digest = "sha256:" + (who * 64)[:56] + f"{k:08x}"
            assert register.consume(digest, f"card-{who}-{k}", now)
""")


def _two_processes_on_one_register(tmp_path: Path, kind: str, writers: int = 3, each: int = 12) -> dict:
    path = tmp_path / "watch-queue" / f"{kind}.json"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    procs = [subprocess.Popen([sys.executable, "-c", _REGISTER_WRITER, str(path), kind, "abcdef"[w], str(each)],
                              env=env) for w in range(writers)]
    for p in procs:
        assert p.wait(timeout=120) == 0
    return json.loads(path.read_text())


@pytest.mark.parametrize("kind", ["seen", "consumed"])
def test_two_watches_on_one_home_lose_no_claim_of_a_register(tmp_path, kind):
    """M5437, M5438: three processes claim nonces (``SeenFile.claim``) or consume proposals
    (``ConsumedFile.consume``) in the same register at once — every one of them is kept."""
    kept = _two_processes_on_one_register(tmp_path, kind)
    assert len(kept) == 3 * 12, sorted(kept)


_WATCH_HOLDER = textwrap.dedent("""
    import sys, time
    from pathlib import Path
    from glorfindel import queue_watch
    directory, ready, stop = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    queue_watch.hold_the_queue(directory)
    ready.write_text("held")
    deadline = time.monotonic() + 60
    while not stop.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
""")


def test_a_second_watch_on_one_home_is_refused_while_the_first_runs(tmp_path):
    """SEC-B: one watch per HOME picks the queue up — while another process holds it, a second is
    refused and told its pid; once the first is gone (its process ended, a crash as well), the next
    one takes it."""
    from glorfindel import queue_watch
    directory, ready, stop = tmp_path / "watch-queue", tmp_path / "ready", tmp_path / "stop"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    holder = subprocess.Popen([sys.executable, "-c", _WATCH_HOLDER, str(directory), str(ready), str(stop)], env=env)
    try:
        deadline = time.monotonic() + 30
        while not ready.exists():
            assert time.monotonic() < deadline, "the first watch never took the queue"
            time.sleep(0.05)
        with pytest.raises(queue_watch.SecondWatch) as refused:
            queue_watch.hold_the_queue(directory)
        assert f"pid {holder.pid}" in str(refused.value)
    finally:
        stop.write_text("stop")
        assert holder.wait(timeout=60) == 0
    fd = queue_watch.hold_the_queue(directory)
    os.close(fd)


# ISO8, r1 (4): the recoveries' record (~/.glorfindel/recoveries.json), read, changed and written back by the
# watch (its notes of each job) and by the gesture (the mark « acted on » of a recovery_complete), which may
# run in another process: a mark is never lost under the watch's write. The read is slowed, so that without
# the lock between processes the watch would read the record before a mark and write it back without it.
_RECOVERY_WRITER = textwrap.dedent("""
    import sys, time
    from pathlib import Path
    from glorfindel import recovery_watch as rw
    path, kind, n = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    rw.RECOVERIES_FILE = path
    real = rw._load

    def slow(*args, **kwargs):          # ISO8c: consume reads strictly (_load(strict=True))
        got = real(*args, **kwargs)
        time.sleep(0.02)
        return got
    rw._load = slow
    vm = "/subscriptions/s/resourcegroups/rg/providers/microsoft.compute/virtualmachines/web"
    for k in range(n):
        if kind == "watch":
            rw._note(vm, f"job-w{k}", time.time(), {vm}, said="wait")
        else:
            assert rw.consume(f"sig-{k}") == "", k
""")


def test_a_mark_acted_on_is_never_lost_under_the_watch_s_note(tmp_path, monkeypatch):
    """ISO8, r1 (4): the watch notes its jobs (``_note``) while the gesture, in another process, marks
    recovery_completes acted on (``consume``) in the same record at once — every mark is kept (a replay
    of one is held), and every note of the watch too."""
    from glorfindel import recovery_watch as rw
    path = tmp_path / "recoveries.json"
    monkeypatch.setattr(rw, "RECOVERIES_FILE", path)
    vm = "/subscriptions/s/resourcegroups/rg/providers/microsoft.compute/virtualmachines/web"
    for k in range(12):
        rw._note(vm, f"job-{k}", time.time(), {vm}, signal_id=f"sig-{k}", verdict={"kind": "exercise"})
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    procs = [subprocess.Popen([sys.executable, "-c", _RECOVERY_WRITER, str(path), kind, str(n)], env=env)
             for kind, n in (("watch", 24), ("gesture", 12))]
    for p in procs:
        assert p.wait(timeout=120) == 0
    assert [k for k in range(12) if not rw.consumed(f"sig-{k}")] == [], "a mark acted on was lost"
    data = json.loads(path.read_text())
    assert all(f"{vm}|job-w{k}" in data for k in range(24)), "a note of the watch was lost"


def test_a_recoveries_lock_that_cannot_be_taken_holds_the_lift(tmp_path, monkeypatch):
    """ISO8, r1 (4): the record's lock held by another process past its wait, or one that can't be
    opened — the mark is not written, ``consume`` says why: the gesture holds the lift (never more open).
    ISO8c r1 (1): why is Q17's — the record cannot be read (``RECORD_UNREADABLE``, the head the card's
    « REJUDGED » and ``close_held`` read) —, never the write's « cannot be marked acted on »."""
    from glorfindel import recovery_watch as rw
    path = tmp_path / "recoveries.json"
    monkeypatch.setattr(rw, "RECOVERIES_FILE", path)
    monkeypatch.setattr(rw, "_LOCK_WAIT_S", 0.3)
    vm = "/subscriptions/s/resourcegroups/rg/providers/microsoft.compute/virtualmachines/web"
    rw._note(vm, "job-1", time.time(), {vm}, signal_id="sig-1", verdict={"kind": "exercise"})
    lock = path.with_name(path.name + ".lock")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    holder = subprocess.Popen([sys.executable, "-c", _FILE_HOLDER, str(lock), str(tmp_path / "ready"), "3"], env=env)
    try:
        deadline = time.monotonic() + 30
        while not (tmp_path / "ready").exists():
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.05)
        why = rw.consume("sig-1")
    finally:
        holder.wait(timeout=60)
    assert why.startswith(rw.RECORD_UNREADABLE + " (") and "cannot be marked" not in why, why
    assert "consumed" not in json.loads(path.read_text())[f"{vm}|job-1"], "marked under another's lock"
    lock.unlink()
    lock.mkdir()                                    # a lock that can't be opened
    why = rw.consume("sig-1")
    assert why.startswith(rw.RECORD_UNREADABLE + " (") and "cannot be marked" not in why, why
    assert "consumed" not in json.loads(path.read_text())[f"{vm}|job-1"], "marked with no lock"
    lock.rmdir()
    assert rw.consume("sig-1") == "" and rw.consumed("sig-1"), "the lock free again: marked"
