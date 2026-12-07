"""FS1i (#1770, docs/design/file-actions-signee.md §16): the console and the bot mount ~/.glorfindel
read-only — the watch alone writes Glorfindel's local state. What they wrote of their own moved to
their directory of runs/ (``state/``): the bot carries its former files there at its start, the watch
reads them where they lay while the bot has not started since; the restore by the CLI, which writes
that state, is refused where it is read-only, with the way that remains.

A throwaway HOME and a tmp working directory, no Azure, no network, no model. Mutants of
scripts/mutants/FS1i.py are measured here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from eregion_core import restore_queue as rq
from glorfindel import bot_beat, vm_notices

pytestmark = pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0,
                                reason="root writes through a read-only mode")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A HOME of the test's: its ~/.glorfindel, where the bot's files lay before FS1i."""
    h = tmp_path / "home"
    (h / ".glorfindel").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.chdir(tmp_path)
    return h


@pytest.fixture
def read_only(home):
    """~/.glorfindel mounted read-only, as the console and the bot have it since FS1i."""
    state = home / ".glorfindel"
    state.chmod(0o500)
    yield state
    state.chmod(0o700)


# ── The bot carries its former files ─────────────────────────────────────────────────

def test_the_bot_carries_each_of_its_files_absent_from_its_directory(home, tmp_path):
    """Its posted cards, its threads: copied from ~/.glorfindel at its start — nothing posted twice after the
    upgrade. The former file is never touched."""
    (home / ".glorfindel" / "bot_posted.json").write_text('["card-1"]')
    (home / ".glorfindel" / "bot_threads.json").write_text('{"vm-a": 7}')
    state = tmp_path / "runs" / "bot" / "state"
    assert sorted(bot_beat.carry_legacy(state)) == ["bot_posted.json", "bot_threads.json"]
    assert json.loads((state / "bot_posted.json").read_text()) == ["card-1"]
    assert json.loads((state / "bot_threads.json").read_text()) == {"vm-a": 7}
    assert (home / ".glorfindel" / "bot_posted.json").read_text() == '["card-1"]'
    assert bot_beat.carry_legacy(state) == []                       # once: what is there stays


def test_a_file_already_in_its_directory_is_never_replaced(home, tmp_path):
    """The bot wrote it since: the former one, older, never comes back over it."""
    (home / ".glorfindel" / "bot_posted.json").write_text('["card-old"]')
    state = tmp_path / "runs" / "bot" / "state"
    state.mkdir(parents=True)
    (state / "bot_posted.json").write_text('["card-new"]')
    assert bot_beat.carry_legacy(state) == []
    assert (state / "bot_posted.json").read_text() == '["card-new"]'


def test_the_carry_reads_a_read_only_glorfindel_and_writes_nothing_there(home, tmp_path):
    (home / ".glorfindel" / "bot_notices_posted.json").write_text('{"n-1": 1}')
    (home / ".glorfindel").chmod(0o500)                             # the bot's mount, since FS1i
    try:
        state = tmp_path / "runs" / "bot" / "state"
        assert bot_beat.carry_legacy(state) == ["bot_notices_posted.json"]
        assert sorted(p.name for p in (home / ".glorfindel").iterdir()) == ["bot_notices_posted.json"]
    finally:
        (home / ".glorfindel").chmod(0o700)


def test_the_beat_is_never_carried():
    """A beat carried would say the bot alive before it beats: absent, the webhook speaks (never silent)."""
    assert "bot_heartbeat.json" not in bot_beat.STORES


# ── The watch reads what the bot posted ──────────────────────────────────────────────

def test_the_watch_reads_what_the_bot_posted_where_it_lay_until_the_bot_starts_again(home, tmp_path, monkeypatch):
    """The bot not started since FS1i: its file in runs/bot/state absent — the watch reads the former one,
    and never says again on the webhook a card the bot posted."""
    new = Path("runs") / "bot" / "state" / "bot_posted.json"           # the module's, from the tmp cwd
    monkeypatch.setattr(vm_notices, "_BOT_CARDS_POSTED", new)
    (home / ".glorfindel" / "bot_posted.json").write_text('["card-1"]')
    assert vm_notices._card_posted("card-1")
    new.parent.mkdir(parents=True)
    new.write_text('["card-2"]')                                     # the bot started: its own file wins
    assert vm_notices._card_posted("card-2") and not vm_notices._card_posted("card-1")


def test_neither_file_reads_as_nothing_posted(home, monkeypatch):
    monkeypatch.setattr(vm_notices, "_BOT_CARDS_POSTED", Path("runs") / "bot" / "state" / "bot_posted.json")
    monkeypatch.setattr(vm_notices, "_BOT_NOTICES_POSTED", Path("runs") / "bot" / "state" / "bot_notices_posted.json")
    assert not vm_notices._card_posted("card-1")
    assert vm_notices._bot_posted_notices() == set()


# ── The restore by the CLI, refused where the state is read-only ──────────────────────

def test_the_restore_by_the_cli_is_refused_where_the_state_is_read_only(read_only):
    said = rq.cli_refusal("console")
    assert said.startswith("Refused: the console mounts ~/.glorfindel read-only (FS1i)")
    # The way said is the one that restores (r1 FS1i): the workstation, under the restore's pair; never the
    # watch's container (its pair lacks the Restore role), never the executor offered as a way (TOT1).
    assert "from the operator's workstation" in said and "EREGION_CONSOLE_AZURE_CLIENT_*" in said
    assert "only once it is turned on" in said and "TOT1" in said and "REC1" in said
    # FS1k (#1812): no card of the VM on the workstation gives the moment — the CLI then requires --before (with
    # its time zone); make bench-restore reads no card: the run's T0 first, BEFORE= only without it (r2).
    assert "--before <ISO 8601 with time zone>" in said and "no card of the VM on that workstation gives the moment" in said
    assert "`make bench-restore` with the run's T0 (runs/bench/, `RUN=`), else `BEFORE=`" in said
    assert "exec watch" not in said and "where the watch runs" not in said and f"{rq.FLAG_ENV}=1" not in said


def test_the_operators_own_cli_restores_as_before(home, monkeypatch):
    """The workstation: ~/.glorfindel writable, or absent (the CLI makes it) — no hand named, it passes (FS1j)."""
    from eregion_core import runs_layout
    monkeypatch.delenv(runs_layout.WRITER_ENV, raising=False)
    assert rq.cli_refusal("console") == ""
    assert rq.cli_refusal("bot", home / "absent") == ""
    assert rq.cli_refusal("console", home / "absent", environ={runs_layout.WRITER_ENV: ""}) == ""
    assert rq.cli_refusal("console", home / "absent", environ={runs_layout.WRITER_ENV: "glorfindel"}) == ""


# ── FS1j (#1793): closed by default — a container of the console or the bot without its mount ─────────

@pytest.mark.parametrize("service", ["console", "bot"])
def test_a_hand_without_its_state_mount_refuses_the_restore_by_the_cli(home, monkeypatch, service):
    """In the console's or the bot's container (compose names the hand, ``EREGION_RUNS_WRITER``), a ~/.glorfindel
    absent — its read-only mount missing — refuses too: the CLI would restore on Azure, then write its job where the
    watch never reads. The way left is said, as for the read-only mount."""
    from eregion_core import runs_layout
    import shutil
    shutil.rmtree(home / ".glorfindel")
    monkeypatch.setenv(runs_layout.WRITER_ENV, service)
    said = rq.cli_refusal(service)
    assert said.startswith(f"Refused: the {service} has no ~/.glorfindel (its read-only mount is missing, FS1j)")
    assert "nothing is restored" in said and "from the operator's workstation" in said and "TOT1" in said
    assert "--before <ISO 8601 with time zone>" in said                # FS1k: the same way, said whole
    assert not (home / ".glorfindel").exists()                       # nothing made by the refusal
    # The same, named by the caller's environment rather than the process's.
    monkeypatch.delenv(runs_layout.WRITER_ENV)
    assert rq.cli_refusal(service, home / ".glorfindel", environ={runs_layout.WRITER_ENV: service}).startswith(
        f"Refused: the {service} has no ~/.glorfindel")


def test_the_bot_without_its_state_mount_says_the_refusal_never_runs_the_cli(home, monkeypatch):
    from glorfindel import bot_restore
    from eregion_core import runs_layout
    import asyncio
    import shutil
    shutil.rmtree(home / ".glorfindel")
    monkeypatch.delenv(rq.FLAG_ENV, raising=False)
    monkeypatch.setenv(runs_layout.WRITER_ENV, runs_layout.BOT)
    run = bot_restore.arun({"id": "card-1"}, "2026-01-01T00:00:00Z", None)
    assert run is not None                                            # None would run the CLI
    code, said = asyncio.run(run())
    assert code == 1 and said.startswith("Refused: the bot has no ~/.glorfindel")


def test_the_bot_says_the_refusal_and_the_card_stays_open(read_only, monkeypatch):
    from glorfindel import bot_restore
    import asyncio
    monkeypatch.delenv(rq.FLAG_ENV, raising=False)
    run = bot_restore.arun({"id": "card-1"}, "2026-01-01T00:00:00Z", None)
    assert run is not None
    code, said = asyncio.run(run())
    assert code == 1 and said.startswith("Refused: the bot mounts ~/.glorfindel read-only")
