"""CFG5 (#1319, docs/design/configuration-console.md §3.3, §4): the configuration asked through the signed queue —
the console asks, the watch writes; the history; what the watch applies, what it holds until confirmed.

The guards of the lot, each with its test:
- the watch alone writes the file and its state (the console's route deposits and never writes; the state lives
  in runs/glorfindel/config/, the console's and the bot's mounts read-only — test_profiles.py holds the mounts);
- a request on a stale version of the file is refused (``config_changed``), nothing written;
- each change has its line (the queue's, the CLI's, an edit from outside, a backend removed);
- the mode works with and without the flag;
- a change applied is held by the watch without a restart (the RulePoller's exclusions reloaded).

And the decision of 26/11: what relaxes is held until confirmed, whoever writes the file; until CFG6, the queue
refuses every relaxation but the mode (L2). Keys from fixed seeds, runs/ and the HOME in tmp, no Azure, no model.
Mutants M8468–M8479 (scripts/mutants/CFG5.py) are measured here.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml

import eregion_core.action_queue as aq
import eregion_core.watch_key as watch_key
from glorfindel import config, config_applied, config_history, config_requests, queue_watch
from glorfindel.config_edit import digest

WATCH = watch_key.Signer(bytes(range(32)))
CONSOLE = watch_key.Signer(bytes(range(40, 72)))
BOT = watch_key.Signer(bytes(range(80, 112)))
PINS = {"console": CONSOLE.public, "bot": BOT.public}
BY = {"via": "console-token", "user": "", "name": "", "session": "0a1b2c3d"}
FLAGS = {aq.FLAG_ENV: "1", aq.CONFIG_FLAG_ENV: "1"}
TEXT = """# the client's file — its comments kept
assets:
  default_mode: human_only
  list:
    - match: vm-a
      mode: human_only
exceptions:
  - asset_pattern: vm-old
    exclude_all: true
"""


@pytest.fixture
def world(tmp_path, monkeypatch):
    for k, v in FLAGS.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("GLORFINDEL_READ_ONLY", raising=False)
    monkeypatch.chdir(tmp_path)
    cfg = tmp_path / "glorfindel-config.yaml"
    cfg.write_text(TEXT, encoding="utf-8")
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [cfg])
    said: list[str] = []
    q = queue_watch.QueueWatch(WATCH, MagicMock(), root=tmp_path / "runs", pins=PINS, say=said.append, inline=True,
                               environ=dict(FLAGS), read_only=False)
    config_applied.reconcile(say=said.append)                  # the watch's first pass: the file applied as it is
    return {"cfg": cfg, "q": q, "root": tmp_path / "runs", "said": said, "tmp": tmp_path}


def _ask(w, op, args, *, base=None, signer=CONSOLE, service="console", **kw) -> dict:
    doc = aq.new_config_request(signer, service=service, base=base or digest(w["cfg"].read_bytes()), op=op,
                                args=args, by=BY, **kw)
    aq.deposit(doc, w["root"])
    w["q"].poll()
    return aq.read_receipt(service, doc["id"], root=w["root"], watch_public=WATCH.public)


def _lines(**match) -> list[dict]:
    return [x for x in config_history.read() if all(x.get(k) == v for k, v in match.items())]


def _applied() -> dict:
    return yaml.safe_load(config_applied.read_state()["applied"]["text"]) or {}


# ── the kind of request: its fields, its domain, its operations ─────────────────────────────────────

def test_a_request_of_the_configuration_is_its_own_kind_under_its_own_domain():
    now = datetime.now(timezone.utc)
    doc = aq.new_config_request(CONSOLE, service="console", base=digest(""), op="set_mode",
                                args={"vm": "vm-a", "mode": "human_only"}, by=BY, now=now)
    assert set(doc) == set(aq.CONFIG_FIELDS) and doc["kind"] == aq.KIND_CONFIG
    assert aq.DOMAIN_CONFIG not in (aq.DOMAIN_REQUEST, aq.DOMAIN_QUEUE)
    req = aq.verify_config_request(json.dumps(doc), service="console", pins=PINS, now=now, seen=aq.MemorySeen(),
                                   rate=aq.Rate())
    assert (req.op, req.args, req.base, req.verb) == ("set_mode", {"vm": "vm-a", "mode": "human_only"}, digest(""),
                                                      aq.KIND_CONFIG)
    assert aq.kind_of(json.dumps(doc)) == aq.KIND_CONFIG
    # signed for an action: never read as a change of the configuration
    forged = dict(doc)
    forged["sig"] = CONSOLE.sign(aq.DOMAIN_REQUEST, forged)
    with pytest.raises(aq.Refused) as r:
        aq.verify_config_request(json.dumps(forged), service="console", pins=PINS, now=now, seen=aq.MemorySeen(),
                                 rate=aq.Rate())
    assert r.value.code == "bad_signature"
    # a field more, a base that is not a digest: malformed
    for bad in ({**doc, "card": None}, {**doc, "base": "yesterday"}):
        with pytest.raises(aq.Refused) as r:
            aq.verify_config_request(json.dumps(bad), service="console", pins=PINS, now=now, seen=aq.MemorySeen(),
                                     rate=aq.Rate())
        assert r.value.code == "malformed"


def test_the_operations_are_a_closed_list_and_the_bot_asks_none():
    now = datetime.now(timezone.utc)
    assert "migrate" not in aq.CONFIG_OPS and aq.SERVICE_CONFIG_OPS["bot"] == frozenset()
    for signer, service, op, code in ((CONSOLE, "console", "write_yaml", "unknown_op"),
                                      (BOT, "bot", "set_mode", "op_not_allowed")):
        doc = aq.new_config_request(signer, service=service, base=digest(""), op=op, args={}, by=BY, now=now)
        with pytest.raises(aq.Refused) as r:
            aq.verify_config_request(json.dumps(doc), service=service, pins=PINS, now=now, seen=aq.MemorySeen(),
                                     rate=aq.Rate())
        assert r.value.code == code
    assert aq.Refused("op_not_allowed").critical


def test_the_flag_is_both_queues_and_off_by_default():
    """CFG5: its own flag, off by default; the action queue's, on by default since FSD1 — « 0 » turns both off."""
    assert not aq.config_queue_enabled({})
    assert aq.config_queue_enabled({aq.CONFIG_FLAG_ENV: "1"})
    assert not aq.config_queue_enabled({aq.FLAG_ENV: "0", aq.CONFIG_FLAG_ENV: "1"})
    assert not aq.config_queue_enabled({aq.FLAG_ENV: "1", aq.CONFIG_FLAG_ENV: "true"})
    assert aq.config_queue_enabled(FLAGS)


def test_a_request_of_the_configuration_waits_after_every_action():
    """§4.2.3: the last place in the wait list — a burst of changes never delays an isolation, nor a lift."""
    import queue as _queue
    pq: _queue.PriorityQueue = _queue.PriorityQueue()
    for n, verb in enumerate((aq.KIND_CONFIG, "release_isolation", "isolate_vm", aq.KIND_CONFIG, "block_ip")):
        pq.put((queue_watch._priority(verb), n, verb))
    order = [pq.get()[2] for _ in range(5)]
    assert order == ["isolate_vm", "block_ip", "release_isolation", aq.KIND_CONFIG, aq.KIND_CONFIG]


# ── the watch applies: the base, the class, the history ──────────────────────────────────────────

def test_the_mode_asked_by_the_queue_is_written_by_the_watch_with_its_line(world):
    r = _ask(world, "set_mode", {"vm": "vm-b", "mode": "human_only"})
    assert r["state"] == "done" and r["result"]["applied"] is True, r
    text = world["cfg"].read_text()
    assert "# the client's file — its comments kept" in text and "vm-b" in text
    [line] = _lines(op="set_mode")
    assert line["by"]["via"] == "console-token" and line["by"]["session"] == "0a1b2c3d"
    assert line["request"] == r["request"] and line["after"] == digest(text) and "+    - match: \"vm-b\"" in line["diff"]
    assert r["config"] == {"op": "set_mode", "args": {"vm": "vm-b", "mode": "human_only"}, "base": line["before"]}
    assert config.load_glorfindel_config().autonomy.resolve("vm-b") == "human_only"


def test_a_request_on_a_stale_version_of_the_file_is_refused_nothing_written(world):
    stale = digest(world["cfg"].read_bytes())
    world["cfg"].write_text(TEXT + "# edited by hand\n", encoding="utf-8")
    before = world["cfg"].read_bytes()
    r = _ask(world, "set_mode", {"vm": "vm-b", "mode": "human_only"}, base=stale)
    assert r["state"] == "refused" and r["code"] == "config_changed"
    assert world["cfg"].read_bytes() == before and not _lines(op="set_mode")


def test_a_file_changed_between_the_judgement_and_the_write_is_refused(world, monkeypatch):
    """The base read again under the file's lock by the write itself: an edit by hand between the watch's
    judgement and its write is never overwritten."""
    real = config_requests.judge

    def judged_then_edited(req, path):
        said = real(req, path)
        path.write_text(TEXT + "# edited by hand meanwhile\n", encoding="utf-8")
        return said
    monkeypatch.setattr(config_requests, "judge", judged_then_edited)
    r = _ask(world, "set_mode", {"vm": "vm-b", "mode": "human_only"})
    assert r["state"] == "refused" and r["code"] == "config_changed"
    assert "vm-b" not in world["cfg"].read_text() and "meanwhile" in world["cfg"].read_text()


def test_a_mode_asked_by_the_queue_never_lets_a_relaxation_held_on_its_entry_through(world):
    """L2 (the review's P2): vm-a's priority lowered by hand (essential to quiet) is held; a request on vm-a's mode
    applies its operation to the applied configuration — the priority held stays held, never taken with it."""
    world["cfg"].write_text("assets:\n  default_mode: human_only\n  list:\n    - match: vm-a\n      mode: human_only\n"
                            "      priority: essential\n", encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    world["cfg"].write_text("assets:\n  default_mode: human_only\n  list:\n    - match: vm-a\n      mode: human_only\n"
                            "      priority: quiet\n", encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert [h["unit"] for h in config_applied.read_state()["held"]] == ["entry:vm-a"]
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "human_only"})
    assert r["state"] == "done" and r["result"]["applied"] is True, r        # its operation, applied
    assert [h["unit"] for h in config_applied.read_state()["held"]] == ["entry:vm-a"]
    assert config.load_glorfindel_config().autonomy.level_of("vm-a") == "essential"
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive"})        # the mode alone goes through
    cfg = config.load_glorfindel_config()
    assert cfg.autonomy.resolve("vm-a") == "non_disruptive" and cfg.autonomy.level_of("vm-a") == "essential"


def test_an_edit_by_hand_after_the_write_is_never_taken_for_confirmed(world, monkeypatch):
    """The request confirms its operation only while the file is the one the watch wrote: an edit by hand between
    the write and the watch's pass leaves the mode bolder held, as any relaxation."""
    real = config.edit_config

    def written_then_edited(path, op, **kw):
        out = real(path, op, **kw)
        path.write_text(path.read_text() + "  - asset_pattern: vm-dev\n    exclude_all: true\n", encoding="utf-8")
        return out
    monkeypatch.setattr(config, "edit_config", written_then_edited)
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive"})
    assert r["state"] == "done" and r["result"]["applied"] is False, r
    assert {h["unit"] for h in config_applied.read_state()["held"]} == {"entry:vm-a", "exceptions:vm-dev"}
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "human_only"


def test_the_author_of_a_line_is_the_service_the_queue_verified(world):
    """The review's P4: a request of the console that says it comes from the CLI is written as the console's."""
    doc = aq.new_config_request(CONSOLE, service="console", base=digest(world["cfg"].read_bytes()), op="set_mode",
                                args={"vm": "vm-b", "mode": "human_only"}, by={**BY, "via": "cli"})
    aq.deposit(doc, world["root"])
    world["q"].poll()
    [line] = _lines(op="set_mode")
    assert line["by"] == {"via": "console-token", "user": "", "name": "", "session": "0a1b2c3d"}
    assert line["request"] == doc["id"]


def test_until_cfg6_the_queue_refuses_every_relaxation_but_the_mode(world):
    """L2: an exclusion relaxes — refused, nothing written; one removed tightens — applied; a mode bolder
    passes (the readiness shown first by the console, the watch's gate after)."""
    before = world["cfg"].read_bytes()
    r = _ask(world, "exclude", {"vm": "vm-dev", "rules": "all", "reason": "dev"})
    assert r["state"] == "refused" and r["code"] == "confirmation_missing"
    assert world["cfg"].read_bytes() == before
    r = _ask(world, "never_block_add", {"address": "203.0.113.9"})              # public: relaxes (Q10)
    assert r["code"] == "confirmation_missing"
    assert _ask(world, "unexclude", {"vm": "vm-old"})["state"] == "done"
    assert "vm-old" not in world["cfg"].read_text()
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive"})
    assert r["state"] == "done" and r["result"]["class"] == "relax" and r["result"]["applied"] is True
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "non_disruptive"


def test_the_watch_without_the_flag_takes_the_mode_alone(world, monkeypatch):
    """FS1f (#1600): without CFG5's flag the watch takes the mode from the queue — the console's only way to ask it
    — and nothing else (an exclusion, the addresses never blocked: refused, nothing written)."""
    world["q"].environ = {aq.FLAG_ENV: "1"}
    before = world["cfg"].read_bytes()
    r = _ask(world, "unexclude", {"vm": "vm-old"})
    assert r["state"] == "refused" and r["code"] == "guard" and aq.CONFIG_FLAG_ENV in r["reason"]
    assert world["cfg"].read_bytes() == before
    assert _ask(world, "set_mode", {"vm": "vm-b", "mode": "human_only"})["state"] == "done"
    assert _ask(world, "set_default_mode", {"mode": "human_only"})["state"] == "done"
    assert "vm-b" in world["cfg"].read_text()


def test_the_mode_is_taken_when_the_queue_is_on_never_off():
    """FS1f: the mode whenever the queue is on, CFG5's flag or not; the queue off (« 0 »), nothing."""
    for op in aq.MODE_OPS:
        assert aq.config_op_enabled(op, {}) and aq.config_op_enabled(op, {aq.FLAG_ENV: "1"})
        assert not aq.config_op_enabled(op, {aq.FLAG_ENV: "0", aq.CONFIG_FLAG_ENV: "1"})
    for op in set(aq.CONFIG_OPS) - aq.MODE_OPS:
        assert not aq.config_op_enabled(op, {}) and aq.config_op_enabled(op, {aq.CONFIG_FLAG_ENV: "1"})
    assert aq.MODE_OPS == {"set_mode", "unset_mode", "set_default_mode"} and aq.MODE_OPS <= set(aq.CONFIG_OPS)


def test_a_watch_read_only_takes_no_change(world):
    world["q"].read_only = True
    r = _ask(world, "set_mode", {"vm": "vm-b", "mode": "human_only"})
    assert r["state"] == "refused" and r["code"] == "read_only"


def test_a_file_the_watch_cannot_write_refuses_and_says_the_mount(world, monkeypatch):
    monkeypatch.setattr(config_requests, "writable", lambda path: False)
    r = _ask(world, "set_mode", {"vm": "vm-b", "mode": "human_only"})
    assert r["state"] == "refused" and "EREGION_CONFIG_WATCH_MOUNT=rw" in r["reason"]


def test_five_vms_to_human_only_within_ten_minutes_is_said_loud(world):
    """Q11 over time (Jonathan, 24/11): over several requests of the console."""
    text = "assets:\n  default_mode: human_only\n  list:\n" + "".join(
        f"    - match: vm-{i}\n      mode: non_disruptive\n" for i in range(5))
    world["cfg"].write_text(text, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append, confirmed=frozenset(f"entry:vm-{i}" for i in range(5)))
    loud = [_ask(world, "set_mode", {"vm": f"vm-{i}", "mode": "human_only"})["result"]["loud"] for i in range(5)]
    assert loud[:4] == [None] * 4 and loud[4] == "response disarmed on 5 VMs within 10 minutes"


# ── the history: each change its line ────────────────────────────────────────────────────────────

def test_the_cli_writes_its_line(world):
    config.set_asset_mode("vm-c", "non_disruptive", by="cli")
    [line] = _lines(op="set_mode")
    assert line["by"]["via"] == "cli" and line["class"] == "relax" and line["args"] == {"vm": "vm-c",
                                                                                         "mode": "non_disruptive"}
    config_applied.reconcile(say=world["said"].append)
    assert not _lines(**{"kind": "change"})[1:], "the CLI's write is never taken for an edit from outside"


def test_an_edit_from_outside_is_seen_said_and_written(world):
    world["cfg"].write_text(TEXT.replace("vm-old", "vm-older"), encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    [line] = [x for x in config_history.read() if x["by"]["via"] == "outside"]
    assert line["class"] == "relax" and "-  - asset_pattern: vm-old" in line["diff"]
    assert any("changed outside the console" in s for s in world["said"])
    config_applied.reconcile(say=world["said"].append)
    assert len([x for x in config_history.read() if x["by"]["via"] == "outside"]) == 1      # said once


def test_a_backend_removed_has_its_line_classed_relax(world):
    with_backend = TEXT + "monitoring_backends:\n  - name: law-main\n    type: azure_monitor\n    workspace_id: w-1\n"
    world["cfg"].write_text(with_backend, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    world["cfg"].write_text(TEXT, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    line = [x for x in config_history.read() if x["by"]["via"] == "outside"][-1]
    assert line["backends_removed"] == ["law-main"] and line["class"] == "relax" and line["at"]


def test_the_history_is_written_in_the_watchs_directory_only(world):
    assert config_history.history_path().parent == world["tmp"] / "runs" / "glorfindel" / "config"
    assert config_applied.applied_path().parent == config_history.history_path().parent
    from eregion_core import runs_layout
    assert config_history.STORE_PARTS == ("config",) and "config" in runs_layout._DIRS[runs_layout.GLORFINDEL]
    # where the module writes outside the tests: the watch's directory of runs/, never ~/.glorfindel
    from pathlib import Path
    assert config_history.default_dir() == Path("runs") / "glorfindel" / "config"


_REAL_WRITE = config_history.os.write


def _short_write(monkeypatch, then: str) -> list[int]:
    """`os.write` that takes half of a line without raising (a full disk), then nothing: a 0 returned, or
    ENOSPC raised; « taken again »: half at each call."""
    real, calls = _REAL_WRITE, []

    def write(fd, data):
        calls.append(fd)
        if len(calls) == 1 or then == "taken again":
            return real(fd, bytes(data)[: max(1, len(data) // 2)])
        if then == "enospc":
            raise OSError(28, "No space left on device")
        return 0
    monkeypatch.setattr(config_history.os, "write", write)
    return calls


@pytest.mark.parametrize("then", ["zero", "enospc"])
def test_atw2_a_history_line_cut_short_raises_and_never_takes_the_next(tmp_path, monkeypatch, then):
    """ATW2 (#1624): a line cut by a full disk raises (the writer says it), what it left taken off, and the next
    line reads — before ATW2 the next one was glued to the cut one and the reader skipped both."""
    path = tmp_path / "history.jsonl"
    config_history.append({"after": "a", "n": 1}, path)
    _short_write(monkeypatch, then)
    with pytest.raises(OSError):
        config_history.append({"after": "b", "n": 2}, path)
    monkeypatch.setattr(config_history.os, "write", _REAL_WRITE)
    config_history.append({"after": "c", "n": 3}, path)
    assert [x["n"] for x in config_history.read(path=path)] == [1, 3]
    assert len(path.read_text().splitlines()) == 2                   # the first, the next one: the cut one off


def test_atw2_a_history_line_taken_again_is_whole_and_a_cut_change_is_said(tmp_path, monkeypatch):
    path = tmp_path / "history.jsonl"
    calls = _short_write(monkeypatch, "taken again")
    config_history.append({"after": "a", "n": 1}, path)
    assert len(calls) > 1 and [x["n"] for x in config_history.read(path=path)] == [1]
    monkeypatch.setattr(config_history.os, "write", _REAL_WRITE)
    _short_write(monkeypatch, "zero")
    monkeypatch.setattr(config_history, "_DIR", tmp_path)
    said = config._history_line("a: 1\n", "a: 2\n", by="cli")        # what edit_config gives back
    assert list(said) == ["history_error"]
    assert said["history_error"].startswith("the history could not be written (short write: ")
    assert said["history_error"].endswith(" bytes written)")


def test_atw2_a_line_raised_is_taken_off_and_never_read_after(tmp_path, monkeypatch, caplog):
    """ATW2's review (finding 3): a line written whole but its break, then a write that takes nothing — raised,
    the author told « not written » (`glorfindel config confirm`). The next line's break made it readable: a
    confirmation applied that the CLI said failed. Raised now means nothing written: truncated under the lock."""
    path = tmp_path / "history.jsonl"
    config_history.append({"after": "a", "n": 1}, path)
    size, calls = path.stat().st_size, []

    def write(fd, data):
        calls.append(fd)
        return _REAL_WRITE(fd, bytes(data)[:-1]) if len(calls) == 1 else 0      # all but its break, then none
    monkeypatch.setattr(config_history.os, "write", write)
    with pytest.raises(OSError, match="short write"):
        config_history.append({"after": "b", "n": 2}, path)
    monkeypatch.setattr(config_history.os, "write", _REAL_WRITE)
    assert path.stat().st_size == size
    config_history.append({"after": "c", "n": 3}, path)
    assert [x["n"] for x in config_history.read(path=path)] == [1, 3]
    _short_write(monkeypatch, "zero")                                # the truncation refused too: said, raised,
    monkeypatch.setattr(config_history.os, "ftruncate", lambda fd, n: (_ for _ in ()).throw(OSError(5, "EIO")))
    with caplog.at_level("WARNING"), pytest.raises(OSError, match="short write"):
        config_history.append({"after": "d", "n": 4}, path)
    assert f"history {path}: a cut line could not be taken off (EIO)" in caplog.text
    monkeypatch.setattr(config_history.os, "write", _REAL_WRITE)
    config_history.append({"after": "e", "n": 5}, path)              # and the half line left never takes the next
    assert [x["n"] for x in config_history.read(path=path)] == [1, 3, 5]


@pytest.mark.parametrize("kind", ["first", "lost"])
def test_atw2_the_watchs_own_history_line_cut_short_is_said_and_the_watch_goes_on(world, monkeypatch, kind):
    """ATW2's review (finding 1): the watch's own lines (« first », « lost ») a full disk cuts — swallowed by
    `_line` in silence. Said now, the line and the file named; the pass goes on, nothing of the line left."""
    config_applied.applied_path().unlink()
    if kind == "first":                                              # never installed: a first reading
        for marker in (config_applied.marker_path(), config_history.store_dir() / config_applied.RUNS_MARKER):
            marker.unlink(missing_ok=True)
    before = config_history.history_path().read_bytes()
    _short_write(monkeypatch, "zero")
    state = config_applied.reconcile(say=world["said"].append)
    monkeypatch.setattr(config_history.os, "write", _REAL_WRITE)
    assert state["lost"] is (kind == "lost")
    (said,) = [s for s in world["said"] if "its line" in s]
    assert said.startswith(f"configuration: the history could not be written, its line '{kind}' lost "
                           f"({config_history.history_path()}: short write: "), said
    assert config_history.history_path().read_bytes() == before                    # nothing of it left
    config_applied.reconcile(say=world["said"].append)                             # the watch goes on


# ── HST1 (#1631): a rotation between two writers loses no generation ─────────────────────────────

def _between_open_and_lock(monkeypatch, at: dict):
    """`fcntl.flock` that runs ``at[n]`` — another writer — just before the n-th exclusive lock asked, the file
    already opened: the order forced, no sleep. What the other writer locks passes straight through."""
    import fcntl
    real, asked, busy = fcntl.flock, [], []

    def flock(fd, op):
        if not busy and op == fcntl.LOCK_EX:
            asked.append(fd)
            if (other := at.get(len(asked))) is not None:
                busy.append(fd)
                try:
                    other()
                finally:
                    busy.pop()
        return real(fd, op)
    monkeypatch.setattr(fcntl, "flock", flock)
    return asked


def _ns(path):
    return [json.loads(t)["n"] for t in path.read_text().splitlines()] if path.exists() else []


def _three_lines(tmp_path, monkeypatch):
    """history.jsonl full with 1, 2, 3: a fourth line turns it (a line 23 or 24 bytes, MAX_BYTES 75)."""
    monkeypatch.setattr(config_history, "MAX_BYTES", 75)
    path = tmp_path / "history.jsonl"
    for n in (1, 2, 3):
        config_history.append({"after": "a", "n": n}, path)
    assert _ns(path) == [1, 2, 3] and not (tmp_path / "history.1.jsonl").exists()
    return path, tmp_path / "history.1.jsonl"


@pytest.mark.parametrize("other", ["turned and begun again", "turned, not yet begun"])
def test_hst1_a_rotation_between_the_opening_and_the_lock_loses_no_generation(tmp_path, monkeypatch, other):
    """HST1 (#1631): B opens history.jsonl (X, full); before B's lock, A turns X into history.1 and begins a new
    history.jsonl (Y) with its line — or has only renamed X. Before HST1, B locked X, saw it full and renamed
    `path` — Y — over history.1: X and its three lines lost (or, Y not yet begun, B raised). B now sees the file
    it holds is no longer the one `path` names, and opens it again."""
    path, old = _three_lines(tmp_path, monkeypatch)

    def a():
        if other == "turned and begun again":
            config_history.append({"after": "a", "n": 20}, path)
        else:
            path.rename(old)
    _between_open_and_lock(monkeypatch, {1: a})
    config_history.append({"after": "b", "n": 10}, path)
    assert _ns(old) == [1, 2, 3]                                      # the generation X, kept whole
    assert _ns(path) == ([20, 10] if other == "turned and begun again" else [10])
    assert [x["n"] for x in config_history.read(path=path)] == _ns(old) + _ns(path)   # both generations (HST2)


def test_hst1_the_journal_begun_again_is_checked_too(tmp_path, monkeypatch):
    """HST1: B turns X and opens the new journal Z; before B's lock, others fill Z and turn it (one generation
    kept: X goes, by design). Unchecked, B wrote its line into Z — now history.1, turned out at the next
    rotation: a `confirm` the watch soon never sees. Checked, it goes into the journal that is."""
    path, old = _three_lines(tmp_path, monkeypatch)

    def others():
        for n in (20, 21, 22, 23):
            config_history.append({"after": "a", "n": n}, path)
    _between_open_and_lock(monkeypatch, {2: others})
    config_history.append({"after": "b", "n": 10}, path)
    assert _ns(old) == [20, 21, 22]
    assert [x["n"] for x in config_history.read(path=path)] == [20, 21, 22, 23, 10]


def test_hst1_a_journal_turned_at_each_opening_raises_and_never_loops(tmp_path, monkeypatch):
    """HST1: the reopening is bounded — a journal turned before every lock raises OSError (raised: not written),
    its line never written."""
    path, old = _three_lines(tmp_path, monkeypatch)
    asked = _between_open_and_lock(monkeypatch, dict.fromkeys(range(1, 50), lambda: path.rename(old)))
    with pytest.raises(OSError, match="turned by another writer"):
        config_history.append({"after": "b", "n": 10}, path)
    assert len(asked) == config_history.REOPEN_MAX
    assert 10 not in _ns(path) + _ns(old)


# ── HST2 (#1646): the history read whole while a writer turns it; an empty journal never turned ──────────

def _six_lines(tmp_path, monkeypatch):
    """history.1 with 1, 2, 3 and history.jsonl full with 4, 5, 6: the next line turns it again."""
    path, old = _three_lines(tmp_path, monkeypatch)
    for n in (4, 5, 6):
        config_history.append({"after": "a", "n": n}, path)
    assert (_ns(old), _ns(path)) == ([1, 2, 3], [4, 5, 6])
    return path, old


def test_hst2_a_read_in_the_instant_of_a_rotation_reads_the_history_whole(tmp_path, monkeypatch):
    """HST2 (#1646): between the writer's `os.replace(history.jsonl → history.1)` and its `O_CREAT`, no
    history.jsonl. Before HST2, `read` read that file alone: [] — a `confirm` just turned never seen. Now it
    reads both generations, and never creates the journal (the console and the bot mount it read-only)."""
    path, old = _three_lines(tmp_path, monkeypatch)
    real, seen = config_history.os.replace, []

    def replace(src, dst):
        real(src, dst)
        if Path(dst) == old:                                            # the window: turned, not yet begun
            seen.append(([x["n"] for x in config_history.read(path=path)], path.exists()))
    monkeypatch.setattr(config_history.os, "replace", replace)
    config_history.append({"after": "a", "n": 4}, path)
    assert seen == [([1, 2, 3], False)]                                  # whole, and history.jsonl not created
    assert [x["n"] for x in config_history.read(path=path)] == [1, 2, 3, 4]


def test_hst2_a_line_cut_by_the_bound_reads_nothing_older_never_a_gap(tmp_path, monkeypatch):
    """HST2 (r1): READ_MAX bytes in all from the end, never a gap. A long line of history.jsonl cut by the bound
    is skipped; history.1 is older than it, so none of history.1 is read — before, its short lines were read
    from the budget left, the cut line missing between them and 11, 12 (a « 3 then 11 » with no 10 between)."""
    path, old = tmp_path / "history.jsonl", tmp_path / "history.1.jsonl"

    def lines(*items):
        return "".join(json.dumps(i) + "\n" for i in items).encode()
    old.write_bytes(lines(*({"after": "a", "n": n} for n in (1, 2, 3))))
    tail = lines({"after": "a", "n": 11}, {"after": "a", "n": 12})
    path.write_bytes(lines({"after": "a", "n": 10, "pad": "x" * 500}) + tail)
    monkeypatch.setattr(config_history, "READ_MAX", len(tail) + 200)      # cuts line 10; history.1 would fit
    assert [x["n"] for x in config_history.read(path=path)] == [11, 12]
    monkeypatch.setattr(config_history, "READ_MAX", 10 ** 6)              # the bound beyond both: read whole
    assert [x["n"] for x in config_history.read(path=path)] == [1, 2, 3, 10, 11, 12]


def _turned_at_open(monkeypatch, path, turn, times):
    """`open_regular` that runs ``turn`` — a writer turning the journal — just after history.jsonl is opened
    for a read, the first ``times`` times: the order forced, no sleep. Returns the openings of history.jsonl."""
    from eregion_core import channel_reader
    real, opened = channel_reader.open_regular, []

    def open_regular(p):
        fd = real(p)
        if Path(p) == path:
            opened.append(fd)
            if len(opened) <= times:
                turn()
        return fd
    monkeypatch.setattr(channel_reader, "open_regular", open_regular)
    return opened


def test_hst2_a_rotation_during_a_read_is_read_again(tmp_path, monkeypatch):
    """HST2: the reader opened history.jsonl (X: 4, 5, 6); a writer turns X into history.1 and begins Y with 20
    before the reader opens history.1 — X again. Before HST2, X's lines alone ([4, 5, 6], 20 unread); read
    unchecked, X twice. Both names looked at again after the openings: the read is taken again, whole."""
    path, old = _six_lines(tmp_path, monkeypatch)
    opened = _turned_at_open(monkeypatch, path, lambda: config_history.append({"after": "a", "n": 20}, path), 1)
    assert [x["n"] for x in config_history.read(path=path)] == [4, 5, 6, 20]
    assert len(opened) == 2                                              # read once more, no more
    assert (_ns(old), _ns(path)) == ([4, 5, 6], [20])


def test_hst2_a_read_turned_each_time_raises_never_an_empty_history(tmp_path, monkeypatch):
    """HST2: the reread is bounded — a journal turned during each of REREAD_MAX reads raises OSError, never []
    nor a generation half read; the reader holds no lock: the writers were never held back."""
    path, old = _six_lines(tmp_path, monkeypatch)

    def turn():
        config_history.os.replace(path, old)
        path.write_text(json.dumps({"after": "a", "n": 30}) + "\n")
    opened = _turned_at_open(monkeypatch, path, turn, 99)
    with pytest.raises(OSError, match="turned by a writer each of 8 times it was read"):
        config_history.read(path=path)
    assert len(opened) == config_history.REREAD_MAX


def test_hst2_the_readers_say_a_history_they_could_not_read(world, monkeypatch):
    """HST2: `glorfindel config history` says it and exits non-zero, never « no history »; `window_loud` — the
    count of the VMs the console turned human_only within WINDOW — says it loud in the receipt (a fixed text,
    no path), it never raises: that count never fails a request after its change was written. The watch's
    pass raises it to its callers (the loop, the start), which say it."""
    from types import SimpleNamespace

    from click.testing import CliRunner

    from glorfindel.cli import cli

    def unsettled(*a, **k):
        raise OSError(11, "turned by a writer each of 8 times it was read")
    monkeypatch.setattr(config_history, "read", unsettled)
    res = CliRunner().invoke(cli, ["config", "history"])
    assert res.exit_code != 0 and "the history could not be read (turned by a writer" in res.output, res.output
    req = SimpleNamespace(op="set_mode", args={"vm": "vm-a", "mode": "human_only"})
    assert config_requests.window_loud(req).startswith("the history could not be read (turned by a writer at each read)")
    with pytest.raises(OSError):
        config_applied.reconcile(say=world["said"].append)


@pytest.mark.parametrize("journal", ["empty", "absent"])
def test_hst2_an_empty_journal_never_turns_over_the_generation_kept(tmp_path, monkeypatch, journal):
    """HST2: a line longer than MAX_BYTES on an empty journal — before HST2, the empty file renamed over
    history.1, its lines lost. It is written into the journal, history.1 kept whole."""
    path, old = _three_lines(tmp_path, monkeypatch)
    path.rename(old)
    if journal == "empty":
        path.write_bytes(b"")
    config_history.append({"after": "a", "n": 10, "pad": "x" * 100}, path)
    assert (_ns(old), _ns(path)) == ([1, 2, 3], [10])


def test_hst2_the_rotation_closes_its_journal_once(tmp_path, monkeypatch):
    """HST2: `os.close` that raises in the rotation (EIO: the number freed all the same) — before HST2, the
    `finally` closed that number again, perhaps another file's since. Closed once now; raised: not written."""
    path, old = _three_lines(tmp_path, monkeypatch)
    real, closed = config_history.os.close, []

    def close(fd):
        closed.append(fd)
        real(fd)
        if len(closed) == 1:
            raise OSError(5, "Input/output error")
    monkeypatch.setattr(config_history.os, "close", close)
    with pytest.raises(OSError, match="Input/output error"):
        config_history.append({"after": "b", "n": 10}, path)
    monkeypatch.setattr(config_history.os, "close", real)
    assert len(closed) == 1
    assert (_ns(old), _ns(path)) == ([1, 2, 3], [])


# ── what relaxes is held until confirmed, whoever writes ─────────────────────────────────────────

def test_a_relaxation_by_hand_is_held_and_what_tightens_applies_at_once(world):
    """One edit by hand, mixed: vm-a bolder and vm-dev excluded (both relax: held, the old values applied), vm-old's
    exclusion removed (it tightens: applied at once)."""
    world["cfg"].write_text("""assets:
  default_mode: human_only
  list:
    - match: vm-a
      mode: non_disruptive
exceptions:
  - asset_pattern: vm-dev
    exclude_all: true
""", encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    held = {h["unit"] for h in config_applied.read_state()["held"]}
    assert held == {"entry:vm-a", "exceptions:vm-dev"}
    cfg = config.load_glorfindel_config()
    assert cfg.autonomy.resolve("vm-a") == "human_only"                       # the old value stays applied
    assert not cfg.is_excluded("vm-dev", "any-rule") and not cfg.is_excluded("vm-old", "any-rule")   # vm-old: tightened
    assert any("2 relaxation(s) held until confirmed" in x for x in world["said"])


def test_a_relaxation_is_applied_once_confirmed_at_the_cli(world):
    from click.testing import CliRunner
    from glorfindel.cli import cli
    world["cfg"].write_text(TEXT.replace("      mode: human_only", "      mode: non_disruptive"), encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert CliRunner().invoke(cli, ["config", "held"]).output.startswith("entry:vm-a")
    assert CliRunner().invoke(cli, ["config", "confirm", "vm-a", "--reason", "x"]).exit_code != 0   # its unit, typed
    res = CliRunner().invoke(cli, ["config", "confirm", "entry:vm-a", "--reason", "on call tonight"])
    assert res.exit_code == 0, res.output
    config_applied.reconcile(say=world["said"].append)
    assert config_applied.read_state()["held"] == []
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "non_disruptive"
    assert CliRunner().invoke(cli, ["config", "confirm", "entry:vm-z", "--reason", "x"]).exit_code != 0


def test_a_confirmation_at_the_cli_confirms_one_unit_never_every_unit_of_a_name(world):
    """vm-a bolder and vm-a excluded, both held: confirming the mode leaves the exclusion held."""
    from click.testing import CliRunner
    from glorfindel.cli import cli
    world["cfg"].write_text(TEXT.replace("      mode: human_only", "      mode: non_disruptive")
                            + "  - asset_pattern: vm-a\n    exclude_all: true\n", encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert {h["unit"] for h in config_applied.read_state()["held"]} == {"entry:vm-a", "exceptions:vm-a"}
    assert CliRunner().invoke(cli, ["config", "confirm", "entry:vm-a", "--reason", "on call"]).exit_code == 0
    config_applied.reconcile(say=world["said"].append)
    assert [h["unit"] for h in config_applied.read_state()["held"]] == ["exceptions:vm-a"]
    cfg = config.load_glorfindel_config()
    assert cfg.autonomy.resolve("vm-a") == "non_disruptive" and not cfg.is_excluded("vm-a", "r")


def _confirm(unit: str) -> None:
    from click.testing import CliRunner
    from glorfindel.cli import cli
    res = CliRunner().invoke(cli, ["config", "confirm", unit, "--reason", "wanted"])
    assert res.exit_code == 0, res.output


def test_a_confirmation_never_replays_after_a_tightening_of_its_mode(world):
    """The review's P11: vm-a bolder by hand, confirmed at the CLI, applied; then the emergency gesture to human_only
    by the console; then the file put back to the confirmed bytes, within the hour — held again, never applied by
    the old confirmation: it was bound to the applied configuration it was typed for."""
    bold = TEXT.replace("      mode: human_only", "      mode: non_disruptive")
    world["cfg"].write_text(bold, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    _confirm("entry:vm-a")
    config_applied.reconcile(say=world["said"].append)
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "non_disruptive"
    assert _ask(world, "set_mode", {"vm": "vm-a", "mode": "human_only"})["state"] == "done"
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "human_only"
    world["cfg"].write_text(bold, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert [h["unit"] for h in config_applied.read_state()["held"]] == ["entry:vm-a"]
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "human_only"


def test_a_confirmed_exclusion_removed_then_written_back_is_held_again(world):
    with_dev = TEXT + "  - asset_pattern: vm-dev\n    exclude_all: true\n"
    world["cfg"].write_text(with_dev, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    _confirm("exceptions:vm-dev")
    config_applied.reconcile(say=world["said"].append)
    assert config.load_glorfindel_config().is_excluded("vm-dev", "r")
    assert _ask(world, "unexclude", {"vm": "vm-dev"})["state"] == "done"
    assert not config.load_glorfindel_config().is_excluded("vm-dev", "r")
    world["cfg"].write_text(with_dev, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert [h["unit"] for h in config_applied.read_state()["held"]] == ["exceptions:vm-dev"]
    assert not config.load_glorfindel_config().is_excluded("vm-dev", "r")


def test_a_confirmation_typed_during_a_loss_never_lives_again_after_a_second_loss(world):
    """The review's Q2b: confirmed during a loss of applied.json, applied, tightened by the console, the file put back
    by hand; then applied.json lost again within the hour — the prudent default gives the same applied digest,
    but the unit is held anew (a new `since`): the old confirmation is dead, two passes after too."""
    bold = TEXT.replace("      mode: human_only", "      mode: non_disruptive")
    world["cfg"].write_text(bold, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append, confirmed=frozenset({"entry:vm-a"}))
    config_applied.applied_path().unlink()
    config_applied.reconcile(say=world["said"].append)
    lost_digest = config_applied.read_state()["applied"]["digest"]
    _confirm("entry:vm-a")
    config_applied.reconcile(say=world["said"].append)
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "non_disruptive"
    assert _ask(world, "set_mode", {"vm": "vm-a", "mode": "human_only"})["state"] == "done"
    world["cfg"].write_text(bold, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    config_applied.applied_path().unlink()
    config_applied.reconcile(say=world["said"].append)
    assert config_applied.read_state()["applied"]["digest"] == lost_digest      # the same applied digest again
    config_applied.reconcile(say=world["said"].append)
    assert "entry:vm-a" in {h["unit"] for h in config_applied.read_state()["held"]}
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "human_only"


def test_a_confirmation_is_for_the_applied_configuration_the_human_saw(world):
    """Bound to the applied configuration it was typed for: vm-a held and confirmed; before the watch's pass, the file
    changes (vm-old's exclusion removed: it tightens, applied) — vm-a still held, the same `since`; then the file put
    back to the confirmed bytes. The applied configuration is no longer the one the human saw: vm-a stays held."""
    bold = TEXT.replace("      mode: human_only", "      mode: non_disruptive")
    world["cfg"].write_text(bold, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    _confirm("entry:vm-a")
    world["cfg"].write_text(bold.replace("  - asset_pattern: vm-old\n    exclude_all: true\n", ""), encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert "entry:vm-a" in {h["unit"] for h in config_applied.read_state()["held"]}
    world["cfg"].write_text(bold, encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert "entry:vm-a" in {h["unit"] for h in config_applied.read_state()["held"]}
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "human_only"


def test_a_confirmation_dated_ahead_of_the_watchs_clock_is_never_taken(world):
    """The review's P17: a line `confirm` dated ten years ahead is no confirmation, now nor in a month."""
    from datetime import timedelta
    world["cfg"].write_text(TEXT.replace("      mode: human_only", "      mode: non_disruptive"), encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    state = config_applied.read_state()
    text = world["cfg"].read_text()
    config_history.append(config_history.line(
        by="cli", before_text=text, after_text=text, kind="confirm", now=datetime.now(timezone.utc) + timedelta(days=3650),
        op={"op": "", "args": {"unit": "entry:vm-a", "reason": "x"}}, applied=state["applied"]["digest"],
        since=state["held"][0]["since"]))
    config_applied.reconcile(say=world["said"].append, now=datetime.now(timezone.utc) + timedelta(days=30))
    assert [h["unit"] for h in config_applied.read_state()["held"]] == ["entry:vm-a"]
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "human_only"


def test_without_the_flag_nothing_is_held_and_the_change_is_still_said(world, monkeypatch):
    monkeypatch.delenv(aq.CONFIG_FLAG_ENV)
    world["cfg"].write_text(TEXT.replace("      mode: human_only", "      mode: non_disruptive"), encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert config_applied.read_state()["held"] == [] and config_applied.applied_text() is None
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "non_disruptive"      # read from the file
    assert [x["class"] for x in config_history.read() if x["by"]["via"] == "outside"] == ["relax"]


def test_the_applied_configuration_lost_is_never_replaced_by_the_file(world):
    world["cfg"].write_text(TEXT.replace("default_mode: human_only", "default_mode: non_disruptive"), encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    config_applied.applied_path().unlink()
    config_applied.reconcile(say=world["said"].append)
    state = config_applied.read_state()
    assert state["lost"] and "key:assets.default_mode" in {h["unit"] for h in state["held"]}
    assert config.load_glorfindel_config().autonomy.default == "human_only"
    assert any("applied configuration is lost" in s for s in world["said"])
    assert [x["kind"] for x in config_history.read() if x["kind"] in ("first", "lost")] == ["first", "lost"]


@pytest.mark.parametrize("damage", ["removed", "corrupted", "unwritable"])
def test_without_the_applied_configuration_the_readers_take_the_prudent_default(world, monkeypatch, damage):
    """The review's P3 and P8: once installed, an applied.json removed or unreadable — or one the watch cannot write
    again — never hands the file to the readers: the prudent default, never the relaxation of the file."""
    world["cfg"].write_text(TEXT.replace("default_mode: human_only", "default_mode: non_disruptive"), encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert config.load_glorfindel_config().autonomy.default == "human_only"            # held
    if damage == "corrupted":
        config_applied.applied_path().write_text("{not json", encoding="utf-8")
    else:
        config_applied.applied_path().unlink()
    if damage == "unwritable":
        def refused(*a, **k):
            raise PermissionError(13, "Permission denied")
        monkeypatch.setattr(config_applied, "_write", refused)
        with pytest.raises(OSError):
            config_applied.reconcile(say=world["said"].append)
    assert config.load_glorfindel_config().autonomy.default == "human_only"
    assert config_applied.applied_text() == ""
    for p in (config_applied.marker_path(), config_history.store_dir() / config_applied.RUNS_MARKER):
        p.unlink()
    assert config_applied.applied_text() is None             # never installed: the file, as at the first reading


def test_a_file_refused_falls_to_the_prudent_side_as_before(world):
    world["cfg"].write_text("assets: [\n", encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    assert config_applied.read_state()["file"]["state"] == "refused"
    with pytest.raises(config.ConfigError):
        config.load_glorfindel_config()


# ── held without a restart: the RulePoller's exclusions reloaded ─────────────────────────────────

def test_a_change_applied_reloads_the_pollers_exclusions(world):
    from glorfindel.watch.rules import Rules
    rules = Rules(MagicMock(), None, dry_run=True, mode_override=None)
    rules._rule_poller = MagicMock(_registry=object(), _cfg=config.load_glorfindel_config())
    config_applied.on_change(rules.reload)
    assert rules._rule_poller._cfg.is_excluded("vm-old", "r")
    assert _ask(world, "unexclude", {"vm": "vm-old"})["state"] == "done"
    assert not rules._rule_poller._cfg.is_excluded("vm-old", "r") and not rules.cfg.is_excluded("vm-old", "r")


# ── EXC3 (#1633): the posture checks, too, take an exclusion changed without a restart ──────────────────────────

def _watch_posture(monkeypatch, between=None):
    """The PostureChecker the watch's start builds (``Rules._start_discovery``), Azure and the discovery stubbed —
    the one its pass then reloads (through ``Rules.reload``, listened as the start does), or not. ``between``: a
    change told after the start read the configuration, before the PostureChecker is built (EXC3b). Returns
    ``checks(*vms)``: the VMs a posture pass checks."""
    from types import SimpleNamespace
    import glorfindel.actions
    import glorfindel.discovery
    import glorfindel.readiness
    from glorfindel.watch.rules import Rules
    built: dict = {}
    monkeypatch.setattr(glorfindel.actions, "AzureConnector", MagicMock())
    monkeypatch.setattr(glorfindel.readiness, "ReadinessTracker", MagicMock())
    monkeypatch.setattr(glorfindel.discovery, "AssetRegistry", MagicMock())
    monkeypatch.setattr(glorfindel.discovery, "get_registry", MagicMock())
    monkeypatch.setattr(glorfindel.discovery, "start_discovery", lambda cfg, **kw: built.update(kw))
    monkeypatch.setattr(Rules, "_expand_loop", lambda self, registry, cfg: None)
    rules = Rules(MagicMock(), "rules.yaml", dry_run=False, mode_override=None)
    config_applied.on_change(rules.reload)                   # as the watch's start: listened, then read
    start = rules.cfg = config.load_glorfindel_config()
    start.monitoring_backends = [SimpleNamespace(discovery=SimpleNamespace(interval_s=600))]
    if between is not None:
        between()                                             # the queue's thread runs before Rules.start ends
    rules._start_discovery(start)
    posture, checked = built["posture_checker"], []
    posture._connector = None                     # no vault, no orphan sweep: the exclusions alone are read
    posture._check_asset = lambda asset: checked.append(asset.name) or []

    def checks(*vms) -> list[str]:
        checked.clear()
        posture.check_and_escalate([SimpleNamespace(
            name=vm, resource_id=f"/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/{vm}")
            for vm in vms])
        return list(checked)
    return checks


def _with_exceptions(w, exceptions: list) -> None:
    raw = yaml.safe_load(w["cfg"].read_text(encoding="utf-8")) or {}
    raw["exceptions"] = exceptions
    w["cfg"].write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")


def test_an_exclusion_changed_by_hand_is_taken_by_the_posture_at_the_watchs_next_pass(world, monkeypatch):
    monkeypatch.delenv(aq.CONFIG_FLAG_ENV)                   # the flag off: the file applies as it is read
    checks = _watch_posture(monkeypatch)
    assert checks("vm-old", "vm-b") == ["vm-b"]              # the exclusion of the watch's start
    _with_exceptions(world, [{"asset_pattern": "vm-b", "exclude_rules": ["posture"]}])   # the watch alive
    config_applied.reconcile(say=world["said"].append)       # its next pass — no restart
    assert checks("vm-old", "vm-b") == ["vm-old"]
    _with_exceptions(world, [{"asset_pattern": "vm-b", "exclude_rules": ["ssh-brute-force"]}])
    config_applied.reconcile(say=world["said"].append)       # a rule named, not the posture: checked again
    assert checks("vm-old", "vm-b") == ["vm-old", "vm-b"]


def test_behind_the_flag_the_posture_reads_the_applied_configuration_never_a_held_relaxation(world, monkeypatch):
    checks = _watch_posture(monkeypatch)
    assert checks("vm-old", "vm-b") == ["vm-b"]
    assert _ask(world, "unexclude", {"vm": "vm-old"})["state"] == "done"      # tightens: applied at once
    assert checks("vm-old", "vm-b") == ["vm-old", "vm-b"]
    _with_exceptions(world, [{"asset_pattern": "vm-b", "exclude_all": True}])   # relaxes: held
    config_applied.reconcile(say=world["said"].append)
    assert [h["unit"] for h in config_applied.read_state()["held"]] == ["exceptions:vm-b"]
    assert checks("vm-old", "vm-b") == ["vm-old", "vm-b"]
    config_applied.reconcile(say=world["said"].append, confirmed={"exceptions:vm-b"})    # confirmed: applied
    assert checks("vm-old", "vm-b") == ["vm-old"]


# ── EXC3b (#1643): the posture misses no change told while the watch starts ────────────────────────────────────

def test_exc3b_a_change_told_before_the_posture_listened_is_the_posture_s_at_its_first_pass(world, monkeypatch):
    """The queue's thread runs before ``Rules.start``: a change told after the start read the configuration, before
    the PostureChecker was built, went to the RulePoller — the posture takes it too, at its first pass."""
    checks = _watch_posture(monkeypatch, between=lambda: _ask(world, "unexclude", {"vm": "vm-old"}))
    assert checks("vm-old", "vm-b") == ["vm-old", "vm-b"]


def test_exc3b_a_change_told_while_the_start_reads_the_configuration_is_kept(world, monkeypatch):
    """``Rules.start`` listens before it reads: a change told during its reading is kept, never the older reading
    over it — the configuration the posture then starts from."""
    from glorfindel.watch.rules import Rules
    real, told = config.load_glorfindel_config, []

    def reading():
        cfg = real()                                           # the start's reading: vm-old excluded
        if not told:
            told.append(_ask(world, "unexclude", {"vm": "vm-old"})["state"])    # the queue's thread, meanwhile
        return cfg
    monkeypatch.setattr(config, "load_glorfindel_config", reading)
    rules = Rules(MagicMock(), str(world["tmp"] / "no-rules.yaml"), dry_run=True, mode_override=None)
    rules.start(MagicMock(), {})
    assert told == ["done"]
    assert rules.cfg is not None and not rules.cfg.is_excluded("vm-old", "r")


# ── the console: it asks, never writes ───────────────────────────────────────────────────────────

@pytest.fixture
def console(world, monkeypatch):
    from fastapi.testclient import TestClient
    from eregion_console import api
    from .console_client import console as _console
    monkeypatch.setattr(api, "_RUNS", world["root"])
    monkeypatch.setattr(aq, "load_service_key", lambda service: CONSOLE)
    monkeypatch.setenv("GLORFINDEL_READ_ONLY", "0")
    assert TestClient
    return _console()


def test_the_console_with_the_flag_deposits_and_never_writes_the_file(world, console, monkeypatch):
    monkeypatch.setattr("glorfindel.config.set_asset_mode", lambda *a, **k: pytest.fail("the console wrote the file"))
    before = world["cfg"].read_bytes()
    d = console.post("/api/autonomy/vm-b", json={"mode": "human_only"}).json()
    assert d["pending"] and d["via"] == "queue", d
    assert world["cfg"].read_bytes() == before
    [doc] = [json.loads(p.read_text()) for p in (world["root"] / "console" / "queue").glob("*.json")]
    assert doc["kind"] == aq.KIND_CONFIG and doc["base"] == digest(before) and doc["op"] == "set_mode"
    world["q"].poll()                                               # the watch takes it: the watch writes
    assert "vm-b" in world["cfg"].read_text()
    got = console.get(f"/api/queue/{d['request']}").json()
    assert got["ok"] and got["result"]["applied"], got
    h = console.get("/api/config/history").json()
    assert h["queue"]["on"] and h["lines"][0]["op"] == "set_mode" and h["lines"][0]["via"] == "console-token"


def _unsettled_history(monkeypatch):
    def unsettled(*a, **k):
        raise OSError(11, "turned by a writer each of 8 times it was read")
    monkeypatch.setattr(config_history, "read", unsettled)


def test_hst2_the_consoles_history_said_unreadable_never_a_500(world, console, monkeypatch):
    """HST2: `read` raises where it returned [] — a history turned at each read. The console's view says it in
    `said` (shown escaped, like its other warnings), its lines empty: never a 500, the rest of the view kept."""
    _unsettled_history(monkeypatch)
    r = console.get("/api/config/history")
    assert r.status_code == 200, r.text
    h = r.json()
    assert h["said"] == "the history could not be read (turned by a writer at each read): reload in a moment"
    assert h["lines"] == [] and h["queue"]["on"] and h["applied"] is not None


@pytest.mark.parametrize("err", [11, 13, 0])
def test_hst2_the_consoles_history_never_shows_the_journals_path(world, console, monkeypatch, err):
    """HST2 (r1): the error `read` raises carries the journal's absolute path — the console says a fixed text,
    never that path (EAGAIN: turned at each read; another errno: its name; none: the error's type)."""
    def unsettled(*a, **k):
        raise OSError(err, "/srv/secret-tenant/runs/glorfindel/config/history.jsonl: turned by a writer each of 8 times it was read")
    monkeypatch.setattr(config_history, "read", unsettled)
    h = console.get("/api/config/history").json()
    assert "/srv" not in h["said"] and "secret-tenant" not in h["said"], h["said"]
    why = {11: "turned by a writer at each read", 13: os.strerror(13), 0: "OSError"}[err]
    assert h["said"] == f"the history could not be read ({why}): reload in a moment"


def test_hst2_the_consoles_start_never_fails_on_an_unreadable_history(world, monkeypatch, capsys):
    """HST2: the console's start reads the view (`_say_the_config_mount`, the flag on) — a history unreadable
    never fails it: it says the mount as before (the file in tmp is writable)."""
    import asyncio

    from eregion_console import config_routes
    _unsettled_history(monkeypatch)
    asyncio.run(config_routes._say_the_config_mount())                  # raised before the catch: the start failed
    assert "✗ the console still mounts glorfindel-config.yaml writable" in capsys.readouterr().out


def test_the_console_without_the_flag_asks_the_mode_through_the_queue(world, console, monkeypatch):
    """FS1f (#1600): without CFG5's flag too, the console deposits the mode and never writes the file — the watch
    writes it; the queue off (« 0 »), the mode is refused, said with the server's reason (FS1e), nothing written."""
    monkeypatch.delenv(aq.CONFIG_FLAG_ENV)
    world["q"].environ = {aq.FLAG_ENV: "1"}
    monkeypatch.setattr("glorfindel.config.set_asset_mode", lambda *a, **k: pytest.fail("the console wrote the file"))
    monkeypatch.setattr("glorfindel.config.set_default_mode", lambda *a, **k: pytest.fail("the console wrote the file"))
    before = world["cfg"].read_bytes()
    d = console.post("/api/autonomy/vm-b", json={"mode": "human_only"}).json()
    assert d["pending"] and d["via"] == "queue" and "ok" not in d, d
    assert world["cfg"].read_bytes() == before
    world["q"].poll()
    assert "vm-b" in world["cfg"].read_text()
    assert [x["by"]["via"] for x in config_history.read() if x["kind"] == "change"] == ["console-token"]
    assert console.patch("/api/config/autonomy/default", json={"mode": "human_only"}).json()["pending"]
    monkeypatch.setenv(aq.FLAG_ENV, "0")
    after = world["cfg"].read_bytes()
    for r in (console.post("/api/autonomy/vm-c", json={"mode": "human_only"}).json(),
              console.post("/api/activate/vm-c", json={"acknowledged": []}).json(),
              console.patch("/api/config/autonomy/default", json={"mode": "non_disruptive"}).json()):
        assert r == {"error": aq.QUEUE_OFF, "queue_off": True}, r
    assert world["cfg"].read_bytes() == after


RID_A = "/subscriptions/s/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-a"


def _assessed(monkeypatch, codes=("no_drain",)):
    from eregion_console import api
    from glorfindel import readiness
    assessment = readiness._verdict("vm-a", [readiness._reason(c, "reserve", "shown") for c in codes])
    monkeypatch.setattr(api, "_assess_vm", lambda vm: assessment)
    monkeypatch.setattr(api, "_resolve_vm", lambda vm: RID_A)
    return assessment


def test_an_activation_carries_the_reserves_shown_and_the_watch_notes_them(world, console, monkeypatch):
    """FS1f: the console writes no readiness — the reserves accepted travel in the signed request; the watch, the mode
    written, notes them, closes the card, and has its next pass check the VM itself: until then the gate holds it
    (never the console's verdict). Back to human_only, the watch revokes them: shown again next time."""
    from glorfindel import escalations, readiness
    assessment = _assessed(monkeypatch)
    escalations.record(signal_id="s", resource_id=RID_A, action="", escalation_type="readiness_hold", reason="r")
    assert "no_drain" in console.post("/api/activate/vm-a", json={"acknowledged": []}).json()["error"]
    d = console.post("/api/activate/vm-a", json={"acknowledged": ["no_drain"]}).json()
    assert d["pending"] and d["acknowledged"] == ["no_drain"], d
    [doc] = [json.loads(p.read_text()) for p in (world["root"] / "console" / "queue").glob("*.json")]
    assert doc["args"] == {"vm": "vm-a", "mode": "non_disruptive",
                           "acknowledged": {"resource_id": RID_A, "codes": ["no_drain"]}}
    assert readiness._raw(RID_A) == {} and readiness._raw("vm-a") == {}           # the console wrote nothing
    assert escalations.pending()                                                   # nor closed the card
    world["q"].poll()
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "non_disruptive"
    rec = readiness._raw(RID_A)
    assert rec["acknowledged"] == ["no_drain"] and rec["recheck"] is True, rec
    assert rec["acknowledged_by"].startswith("console-token:")                    # the console's session tag
    assert not escalations.pending()
    assert readiness.effective_mode(RID_A, "non_disruptive")[0] == "human_only"    # held until the watch checks
    readiness.record_assessment(assessment, RID_A)                                 # the watch's own pass
    assert readiness.effective_mode(RID_A, "non_disruptive")[0] == "non_disruptive"
    assert console.post("/api/autonomy/vm-a", json={"mode": "human_only"}).json()["pending"]
    assert readiness._raw(RID_A)["acknowledged"] == ["no_drain"]                   # not before the watch writes
    world["q"].poll()
    assert "acknowledged" not in readiness._raw(RID_A)
    assert readiness.effective_mode(RID_A, "non_disruptive")[0] == "human_only"    # shown again next time


@pytest.mark.parametrize("op, args, why", [
    ("set_mode", {"vm": "vm-a", "mode": "human_only", "acknowledged": {"resource_id": "", "codes": []}},
     "only with set_mode to non_disruptive"),
    ("set_default_mode", {"mode": "non_disruptive", "acknowledged": {"resource_id": "", "codes": []}},
     "only with set_mode to non_disruptive"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive", "acknowledged": {"codes": []}}, "not exactly"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive", "acknowledged": {"resource_id": "", "codes": [],
                                                                         "verdict": "ready"}}, "not exactly"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive", "acknowledged": ["no_drain"]}, "not exactly"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive", "acknowledged": {"resource_id": "", "codes": "no_drain"}},
     "codes"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive", "acknowledged": {"resource_id": "", "codes": ["No Drain"]}},
     "codes"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                  "acknowledged": {"resource_id": "", "codes": [f"c{i}" for i in range(33)]}}, "codes"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                  "acknowledged": {"resource_id": RID_A.replace("vm-a", "vm-b"), "codes": []}}, "not this VM's"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                  "acknowledged": {"resource_id": "/tenants/t/vm-a", "codes": []}}, "not this VM's"),
    ("set_mode", {"vm": "vm-a", "mode": "non_disruptive", "acknowledged": {"resource_id": 7, "codes": []}},
     "a string"),
])
def test_the_reserves_acknowledged_are_checked_by_the_watch(world, op, args, why):
    """FS1f: what the request says was acknowledged is read strictly — its fields exact, its codes bounded, the
    resource this VM's — else refused, nothing written, nothing noted."""
    from glorfindel import readiness
    before = world["cfg"].read_bytes()
    r = _ask(world, op, args)
    assert r["state"] == "refused" and r["code"] == "config_refused" and why in r["reason"], r
    assert world["cfg"].read_bytes() == before
    assert readiness._raw(RID_A) == {} and readiness._raw("vm-a") == {}


def test_the_reserves_by_name_when_the_console_has_no_resource_id(world):
    """A VM the console could not resolve: the reserves noted under its name, as the console noted them before."""
    from glorfindel import readiness
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                                 "acknowledged": {"resource_id": "", "codes": ["no_drain", "no_drain"]}})
    assert r["state"] == "done" and not r["reason"], r
    assert readiness._raw("vm-a")["acknowledged"] == ["no_drain"] and readiness._raw("vm-a")["recheck"] is True


def test_a_readiness_the_watch_cannot_note_is_said_and_never_opens(world, monkeypatch):
    """FS1f: the mode written, the readiness not noted (its file unwritable) — said on the receipt; the gate holds the
    VM in human_only until the watch checks it (never more open)."""
    from glorfindel import readiness

    def broken(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(readiness, "acknowledge", broken)
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                                 "acknowledged": {"resource_id": RID_A, "codes": ["no_drain"]}})
    assert r["state"] == "done" and "the readiness could not be noted" in r["reason"], r
    assert readiness.effective_mode(RID_A, "non_disruptive")[0] == "human_only"


def test_a_readiness_error_never_puts_a_path_on_the_receipt(world, monkeypatch):
    """FS1f r1: the receipt says why the readiness could not be noted — its reason, never the file's path."""
    from glorfindel import readiness

    def broken(*a, **k):
        raise OSError(13, "Permission denied", "/home/someone/.glorfindel/readiness.json")
    monkeypatch.setattr(readiness, "acknowledge", broken)
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                                 "acknowledged": {"resource_id": RID_A, "codes": ["no_drain"]}})
    assert r["state"] == "done" and "(Permission denied)" in r["reason"], r
    assert "readiness.json" not in r["reason"] and "/home" not in r["reason"] and "OSError" not in r["reason"], r

    def odd(*a, **k):
        raise ValueError("/a/path")
    monkeypatch.setattr(readiness, "acknowledge", odd)
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                                 "acknowledged": {"resource_id": RID_A, "codes": ["no_drain"]}})
    assert "(ValueError)" in r["reason"] and "/a/path" not in r["reason"], r


def test_an_activation_without_cfg5s_flag_is_written_and_its_reserves_noted(world, monkeypatch):
    """FS1f r1 (the review's 8): CFG5's flag off, an activation with its reserves accepted is done — the mode written,
    the reserves noted by the watch, checked again — never held behind the flag."""
    from glorfindel import readiness
    monkeypatch.delenv(aq.CONFIG_FLAG_ENV)
    world["q"].environ = {aq.FLAG_ENV: "1"}
    r = _ask(world, "set_mode", {"vm": "vm-a", "mode": "non_disruptive",
                                 "acknowledged": {"resource_id": RID_A, "codes": ["no_drain"]}})
    assert r["state"] == "done" and r["result"]["applied"] and not r["reason"], r
    assert config.load_glorfindel_config().autonomy.resolve("vm-a") == "non_disruptive"
    rec = readiness._raw(RID_A)
    assert rec["acknowledged"] == ["no_drain"] and rec["recheck"] is True, rec


def _config_req(world, args: dict) -> aq.ConfigRequest:
    """A request of the configuration as the queue verified it, on the file as it is now."""
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    return aq.ConfigRequest(id=os.urandom(16).hex(), service="console", by=BY, base=digest(world["cfg"].read_bytes()),
                            op="set_mode", args=args, confirm={}, issued_at=now, expires_at=now + timedelta(minutes=5),
                            key="")


@pytest.mark.parametrize("held", ["before", "inside"])
def test_a_disarm_beside_an_activation_never_leaves_its_reserves_acknowledged(world, monkeypatch, held):
    """ACK1 r2 (B1): the queue's workers run requests of the configuration at once, with no lock by VM. An activation
    (A: its mode written, then its reserves noted) and a disarm of the same VM (B: human_only written, then
    `revoke`): B whole between A's write and A's note left the reserves acknowledged under a file that says
    human_only — a later activation without them passed the gate, never shown again. A's note is taken only while
    the file still says the VM autonomous, read again under the readiness lock that `revoke` waits for: A held
    `before` its note until B is done → not noted, said on its receipt; held `inside` it, the mode read and the lock
    taken, until B is done (half a second at most: B's `revoke` waits for A's lock) → A's note before B's revoke.
    After both, nothing acknowledged; a third activation without the reserves stays held by the gate."""
    import threading
    from glorfindel import config_requests, readiness
    readiness.record_assessment(readiness._verdict("vm-a", [readiness._reason("no_drain", "reserve", "shown")]), RID_A)
    a = _config_req(world, {"vm": "vm-a", "mode": "non_disruptive",
                            "acknowledged": {"resource_id": RID_A, "codes": ["no_drain"]}})
    entered, at_hold, b_done, mine, out = threading.Event(), threading.Event(), threading.Event(), [], {}

    def hold():
        if threading.current_thread() is mine[0] and not at_hold.is_set():
            at_hold.set()
            b_done.wait(10 if held == "before" else 0.5)     # before: A holds no lock, nothing waits for it
    real_after, real_load = config_requests.readiness_after, config.load_glorfindel_config

    def after(req, ack, *path):
        if threading.current_thread() is mine[0]:
            entered.set()
            if held == "before":
                hold()
        return real_after(req, ack, *path)

    def load(*args, **kw):
        cfg = real_load(*args, **kw)
        if held == "inside" and entered.is_set():
            hold()
        return cfg
    monkeypatch.setattr(config_requests, "readiness_after", after)
    monkeypatch.setattr(config, "load_glorfindel_config", load)
    mine.append(threading.Thread(target=lambda: out.setdefault("a", config_requests.run(a, cfg_path=world["cfg"]))))
    mine[0].start()
    try:
        assert at_hold.wait(10), "the activation never reached its hold"
        out["b"] = config_requests.run(_config_req(world, {"vm": "vm-a", "mode": "human_only"}), cfg_path=world["cfg"])
    finally:
        b_done.set()
        mine[0].join(30)
    assert out["a"][0] == out["b"][0] == "done", out
    assert real_load(world["cfg"]).autonomy.resolve("vm-a") == "human_only"
    assert "acknowledged" not in readiness._raw(RID_A), readiness._raw(RID_A)
    if held == "before":
        assert "put back in human_only meanwhile" in out["a"][3], out["a"]
    c = config_requests.run(_config_req(world, {"vm": "vm-a", "mode": "non_disruptive"}), cfg_path=world["cfg"])
    assert c[0] == "done", c
    assert readiness.effective_mode(RID_A, "non_disruptive")[0] == "human_only"    # its reserves shown again


_MODE_SAID = r"""
const toasts = [];
const toast = t => toasts.push(t);
const _seg = s => s;
let receipt = null;
(async function (setTimeout, fetch) {
  FNS
  const out = {};
  for (const [name, first, rec, what] of CASES) {
    receipt = rec;
    const d = await _settled(first, 0, 60000);
    out[name] = { said: _modeSaid(d, what), note: d.note || '' };
  }
  emit(JSON.stringify(out));
})(f => f(), async () => ({ json: async () => receipt }));
"""


def _mode_said(cases: list) -> dict:
    from . import js_engine
    static = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
    fns = (js_engine.take((static / "glorfindel.js").read_text(encoding="utf-8"), "_QUEUE_SAID", "_settled")
           + js_engine.take((static / "config_changes.js").read_text(encoding="utf-8"), "_modeSaid"))
    return json.loads(js_engine.run(_MODE_SAID.replace("FNS", fns).replace("CASES", json.dumps(cases))))


def test_the_page_says_a_readiness_the_watch_could_not_note_as_a_warning(world, console, monkeypatch):
    """FS1f r1 (the review's 1): the mode written, the readiness not noted — the page says it with a ⚠ and the
    server's reason (the VM stays in human_only), never « ✓ Autonomous response on »; the receipt read as the route
    gives it (GET /api/queue/<id>)."""
    from glorfindel import readiness
    _assessed(monkeypatch)

    def broken(*a, **k):
        raise OSError(28, "No space left")
    monkeypatch.setattr(readiness, "acknowledge", broken)
    first = console.post("/api/activate/vm-a", json={"acknowledged": ["no_drain"]}).json()
    world["q"].poll()
    receipt = console.get(f"/api/queue/{first['request']}").json()
    assert receipt["ok"] and "the readiness could not be noted" in receipt["note"], receipt
    applied = {**receipt, "note": ""}
    got = _mode_said([["not_noted", first, receipt, "Autonomous response on for vm-a"],
                      ["noted", first, applied, "Autonomous response on for vm-a"]])
    said = got["not_noted"]["said"]
    assert said.startswith("⚠ Autonomous response on for vm-a") and "✓" not in said, said
    assert "the readiness could not be noted (No space left)" in said and "stays in human_only" in said, said
    assert got["noted"]["said"] == "✓ Autonomous response on for vm-a — applied by the watch", got


def test_the_default_modes_note_outlives_an_empty_receipt_note():
    """FS1f r1 (the review's 2): the route's note (« Ready VMs act alone… ») is kept when the receipt says none —
    never wiped by its empty note; a note of the receipt said in its place."""
    note = "Ready VMs act alone within a minute; VMs with reserves stay in human-only and ask for confirmation."
    first = {"via": "queue", "request": "r1", "pending": True, "op": "set_default_mode", "note": note}
    done = {"via": "queue", "request": "r1", "ok": True, "result": {"applied": True}, "note": ""}
    held = {**done, "result": {"applied": False}, "note": "written, and held: default"}
    got = _mode_said([["empty", first, done, "Default mode set to non_disruptive"],
                      ["held", first, held, "Default mode set to non_disruptive"]])
    assert got["empty"] == {"said": "✓ Default mode set to non_disruptive — applied by the watch", "note": note}, got
    assert got["held"]["note"] == "written, and held: default" and got["held"]["said"].startswith("⏸"), got


def test_the_default_mode_through_the_queue(world, console):
    d = console.patch("/api/config/autonomy/default", json={"mode": "human_only"}).json()
    assert d["pending"] and d["op"] == "set_default_mode", d
    assert console.patch("/api/config/autonomy/default", json={"mode": "full_auto"}).json()["error"]


def test_the_page_state_says_whether_the_configuration_goes_through_the_queue(world, console, monkeypatch):
    """FSD1, cross-review: the queue's state the page reads says CFG5 (``config``) — its default-mode menu follows
    the queue's posture only then; the queue off says it (FS1e: ok false, no gesture), never CFG5."""
    assert console.get("/api/state").json()["queue"]["config"] is True
    monkeypatch.setenv(aq.CONFIG_FLAG_ENV, "")
    assert console.get("/api/state").json()["queue"]["config"] is False
    monkeypatch.setenv(aq.FLAG_ENV, "0")
    assert console.get("/api/state").json()["queue"] == {"on": False, "ok": False, "why": aq.QUEUE_OFF_WHY}


_DEFAULT_MENU = r"""
let _state = null;
const sel = { disabled: false, value: '', title: '' };
const els = { 'default-mode': sel, 'default-ask': { innerHTML: '' } };
const D = typeof document !== 'undefined' ? document : (globalThis.document = {});
D.getElementById = id => els[id] || null;
const _askPending = () => false, _askChip = () => '', _askLine = () => '';
FNS
const out = {};
for (const [name, state] of [
    ['blocked', { read_only: false, queue: { on: true, config: true, ok: false, why: 'no key pinned for the console' } }],
    ['cfg5_off', { read_only: false, queue: { on: true, config: false, ok: false, why: 'no key pinned for the console' } }],
    ['taken', { read_only: false, queue: { on: true, config: true, ok: true, why: '' } }],
    ['queue_off', { read_only: false, queue: { on: false, ok: false, why: 'the action queue is off' } }]]) {
  _state = state;
  _defaultAskPaint();
  out[name] = [sel.disabled, sel.title];
}
emit(JSON.stringify(out));
"""


def test_the_default_mode_menu_follows_the_queue_when_the_configuration_goes_through_it():
    """FSD1, cross-review; FS1f (#1600): the watch not taking the console's gestures (a key not pinned) — the
    default mode's menu greyed, the reason the server's in its title, CFG5 on or off (the mode goes through the
    queue whatever CFG5); the queue off (FS1e): greyed too, no gesture then."""
    from . import js_engine
    js = (Path(__file__).resolve().parents[2] / "eregion_console" / "static" / "glorfindel.js").read_text(encoding="utf-8")
    fns = js_engine.take(js, "_writesBlocked", "_defaultAskPaint")
    got = json.loads(js_engine.run(_DEFAULT_MENU.replace("FNS", fns)))
    assert got["blocked"][0] is True and "no key pinned for the console" in got["blocked"][1], got
    assert got["cfg5_off"][0] is True and "no key pinned for the console" in got["cfg5_off"][1], got
    assert got["queue_off"][0] is True and "the action queue is off" in got["queue_off"][1], got
    assert got["taken"] == [False, ""], got


def test_the_configurations_directory_is_made_before_compose_mounts_it():
    """Left to docker, the bot's mount would make runs/glorfindel/config as root: the watch could no longer write
    its history there. Made by the operator first — on a workstation, for a team, on Imladris."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    make = (root / "Makefile").read_text(encoding="utf-8")
    deploy = (root / "infra" / "glorfindel-host" / "deploy.sh").read_text(encoding="utf-8")
    start = deploy.split("\nstart() {", 1)[1].split("\n}", 1)[0]
    assert start.index("runs/glorfindel/config") < start.index("docker compose --profile bot up")
    assert "runs/glorfindel/config" in make.split("RUNS_DIRS =", 1)[1].split("\n#", 1)[0]
    team = make.split("\nteam-start:", 1)[1].split("\n\n", 1)[0]
    assert team.index('mkdir -p "$(TEAM_DIR)/runs/glorfindel/config"') < team.index("up -d watch war-room")


def test_the_page_follows_the_mode_through_the_queue_and_shows_the_changes():
    """The page: each change of the mode followed to its receipt (`_settled`), the section « Changes » drawn from
    the route, each value through `_attr` (test_console_escaping.py reads every line)."""
    from pathlib import Path
    static = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
    js = (static / "glorfindel.js").read_text(encoding="utf-8")
    # ACT1 (#1377): each through _askMode — said at once, one at a time a VM —, which follows its receipt.
    ask = js.split("async function _askMode(", 1)[1].split("\n}\n", 1)[0]
    assert "try { d = await _settled(await send()); }" in ask
    for route in ("/api/autonomy/", "/api/activate/", "/api/config/autonomy/default"):
        before, after = js.split(route, 1)
        around = before[-160:] + after[:300]
        assert "_askMode(" in around and "_modeSaid(d," in around, route
    page = (static / "config_changes.js").read_text(encoding="utf-8")
    assert "fetch('/api/config/history?limit=30')" in page
    assert '<script src="/static/config_changes.js"></script>' in (static / "glorfindel.html").read_text()


# ── the review's P9: each refusal of a request of the configuration ────────────────────────────────

def _verify(doc, service="console", seen=None, rate=None, now=None):
    try:
        aq.verify_config_request(doc if isinstance(doc, (bytes, str)) else json.dumps(doc), service=service, pins=PINS,
                                 now=now or datetime.now(timezone.utc), seen=seen or aq.MemorySeen(),
                                 rate=rate or aq.Rate())
        return "ok"
    except aq.Refused as r:
        return r.code


def _signed(**kw):
    from datetime import timedelta
    signer = kw.pop("signer", CONSOLE)
    if "ago" in kw:
        kw["now"] = datetime.now(timezone.utc) - timedelta(seconds=kw.pop("ago"))
    return aq.new_config_request(signer, service=kw.pop("service", "console"), base=digest(""), op="set_mode",
                                 args=kw.pop("args", {"vm": "vm-a", "mode": "human_only"}), by=BY, **kw)


@pytest.mark.parametrize("case, code", [
    ("replayed", "replayed"), ("unknown_key", "unknown_key"), ("wrong_service", "wrong_service"),
    ("expired", "expired"), ("too_long", "too_long"), ("rate_limited", "rate_limited"),
    ("too_large", "malformed"), ("args_changed", "bad_signature"), ("unsigned", "unsigned"),
    ("read_as_an_action", "malformed"),
])
def test_each_refusal_of_a_request_of_the_configuration(case, code):
    seen, rate = aq.MemorySeen(), aq.Rate()
    if case == "replayed":
        doc = _signed()
        assert _verify(doc, seen=seen) == "ok"
        got = _verify(doc, seen=seen)
    elif case == "unknown_key":
        got = _verify(_signed(signer=watch_key.Signer(bytes(range(120, 152)))))
    elif case == "wrong_service":
        got = _verify(_signed(signer=BOT, service="bot"), service="console")
    elif case == "expired":
        got = _verify(_signed(ago=200))
    elif case == "too_long":
        got = _verify(_signed(lifetime_s=600))
    elif case == "rate_limited":
        one = aq.Rate(per_min=1)
        assert _verify(_signed(), rate=one) == "ok"
        got = _verify(_signed(), rate=one)
    elif case == "too_large":
        got = _verify(_signed(args={"vm": "x" * 5000, "mode": "human_only"}))
    elif case == "args_changed":
        doc = _signed()
        doc["args"] = {"vm": "vm-a", "mode": "non_disruptive"}
        got = _verify(doc)
    elif case == "unsigned":
        got = _verify({k: v for k, v in _signed().items() if k != "sig"})
    else:
        try:
            aq.verify_request(json.dumps(_signed()), service="console", pins=PINS, now=datetime.now(timezone.utc),
                              seen=seen, rate=rate)
            got = "ok"
        except aq.Refused as r:
            got = r.code
    assert got == code


def test_a_signed_unset_mode_can_remove_legacy_essential_without_an_outside_card(world):
    from glorfindel import escalations

    world["cfg"].write_text("""autonomy:
  assets:
    - {match: vm-db, mode: human_only, critical: true}
""", encoding="utf-8")
    config_applied.reconcile(say=world["said"].append)
    receipt = _ask(world, "unset_mode", {"vm": "vm-db"})
    assert receipt["state"] == "done"
    assert config._parse_config(yaml.safe_load(world["cfg"].read_text())).autonomy.level_of("vm-db") == "standard"
    assert not any(c["escalation_type"] == escalations.ESSENTIAL_LOSS_TYPE for c in escalations.all_escalations())
    assert not any("Essential priority lost outside the queue" in text for text in world["said"])
