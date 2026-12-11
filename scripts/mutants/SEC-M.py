"""SEC-M (#1990, audit of 04/12, V-18): the state files read as runs/ is read (eregion_core/channel_reader.py) —
a regular file only, never through a link, never waiting on a pipe, bounded —, a file refused said, never a crash
nor a stall; the console's state read off its event loop. M5332–M5337. Measured by
tests/unit/test_state_readers_bounded.py."""
ESC = "glorfindel/escalations.py"
NOTICES = "glorfindel/vm_notices.py"
API = "eregion_console/api.py"
RUNNER = "eregion_core/exercise_runner.py"
_T = "tests/unit/test_state_readers_bounded.py"

MUTANTS = [
    ("M5332", "the cards' store read whole, through a link, on a pipe: a FIFO in its place and the watch, the "
     "console and the bot wait on it for good (SEC-M, V-18)", ESC,
     "        data = channel_reader.read_file(_STORE, channel_reader.CARDS_BYTES)\n",
     "        data = _STORE.read_bytes()\n"),
    ("M5333", "a store past its ceiling rewritten from a read that did not see it: every card in it lost at the "
     "next card (SEC-M)", ESC,
     "    except StoreUnreadable as exc:\n        if exc.replaceable:\n",
     "    except StoreUnreadable as exc:\n        if True:\n"),
    ("M5334", "the console's state read on its event loop: one slow file, or a pipe, stalls every route of the "
     "console (SEC-M, V-18)", API,
     "    return await asyncio.to_thread(_state_now)\n",
     "    return _state_now()\n"),
    ("M5335", "the heartbeat read whole, through a link, on a pipe: the header's every read waits on it (SEC-M)",
     API,
     "        ts = datetime.fromisoformat(read_text(hb, BEAT_BYTES).strip())\n",
     "        ts = datetime.fromisoformat(hb.read_text().strip())\n"),
    ("M5336", "Orodruin's journal it cannot read counted no call: the cap on the request no longer holds (SEC-M)",
     RUNNER,
     "            self.say(literal(f\"  ✗ Orodruin's journal cannot be read ({e.strerror or e}): no call left\"))\n"
     "            return UNREAD_CALLS\n",
     "            self.say(literal(f\"  ✗ Orodruin's journal cannot be read ({e.strerror or e}): no call left\"))\n"
     "            return 0\n"),
    ("M5337", "the notices' store read whole, on a pipe: the watch's notices, and the bot's turn, wait on it "
     "(SEC-M)", NOTICES,
     "        data = channel_reader.read_file(_STORE, NOTICES_BYTES)\n",
     "        data = _STORE.read_bytes()\n"),
]
TESTS = {mid: _T for mid in ("M5332", "M5333", "M5334", "M5335", "M5336", "M5337")}
