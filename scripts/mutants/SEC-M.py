"""SEC-M (#1990, audit of 04/12, V-18): the state files read as runs/ is read (eregion_core/channel_reader.py) —
a regular file only, never through a link, never waiting on a pipe, bounded —, a file refused said, never a crash
nor a stall; the console's state read off its event loop. M5332–M5337; r2 (the guards that fail closed on a store
refused, the action routes off the loop): M5383–M5385, M6331–M6334; r3 (the identity requests, the approval, the
posture, the restore failures): M6245, M6319, M6348, M6349. Measured by tests/unit/test_state_readers_bounded.py,
and M6245 by tests/unit/test_console_identity_requests.py."""
ESC = "glorfindel/escalations.py"
NOTICES = "glorfindel/vm_notices.py"
API = "eregion_console/api.py"
RUNNER = "eregion_core/exercise_runner.py"
DOOR = "glorfindel/lift_door.py"
BREAKER = "glorfindel/action_breaker.py"
DOSSIERS = "eregion_console/dossier_view.py"
IDENTITY = "eregion_console/identity_requests.py"
POSTURE = "glorfindel/posture.py"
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
    ("M5383", "a cards' store refused read « no card » by the lift's door: the card lift_door_open gone, the door "
     "« not read », the lift one click (SEC-M r2)", DOOR,
     "        cards = [e for e in (escalations.pending(strict=True) if once is None else once[\"pending\"])\n",
     "        cards = [e for e in (escalations.pending() if once is None else once[\"pending\"])\n"),
    ("M5384", "a cards' store refused read « no card » by the breaker's witness: its file gone, the breaker started "
     "afresh though the card it held may be there (SEC-M r2)", BREAKER,
     "        if any(e.get(\"escalation_type\") == HELD_TYPE for e in escalations.pending(strict=True)):\n",
     "        if any(e.get(\"escalation_type\") == HELD_TYPE for e in escalations.pending()):\n"),
    ("M5385", "an action route resolves its VM on the console's loop: a pipe in the isolations, the blocks, the "
     "cards or the discovery holds every route at the first click (SEC-M r2)", API,
     "    return await asyncio.to_thread(_find_resource_id, vm_name)\n",
     "    return _find_resource_id(vm_name)\n"),
    ("M6331", "a restore's card checked on the console's loop (the cards' store read there) (SEC-M r2)", API,
     "    refusal, resource_id = await asyncio.to_thread(_restore_refusal, escalation, vm_name)   # SEC-M r2\n",
     "    refusal, resource_id = _restore_refusal(escalation, vm_name)\n"),
    ("M6332", "a VM's job read on the console's loop (SEC-M r2)", API,
     "    job = await asyncio.to_thread(get_job, vm_name)       # SEC-M r2: the job's file read off the loop\n",
     "    job = get_job(vm_name)\n"),
    ("M6333", "a store refused at the register's first start adopted as no card: the register written empty, every "
     "card of the store then another hand's — a second card beside each (SEC-M r2)", ESC,
     "    lines = _read_lines() if _STORE.exists() else []\n    return [str(e.get(\"id\") or \"\")",
     "    lines = _readable_lines() if _STORE.exists() else []\n    return [str(e.get(\"id\") or \"\")"),
    ("M6334", "the dossiers' cache unlocked, read by the console's threads: a name evicted between get and "
     "move_to_end, a KeyError, a 500 (SEC-M r2)", DOSSIERS,
     "_CACHE_LOCK = threading.Lock()\n",
     "_CACHE_LOCK = __import__(\"contextlib\").nullcontext()\n"),
    ("M6245", "a cards' store refused read « no card » by the identity requests' settle: every request withdrawn, "
     "the operator's approval with it (SEC-M r3)", IDENTITY,
     "            now = _ids(escalations.pending(strict=True))",
     "            now = _ids(escalations.pending())"),
    ("M6319", "an approval's refusal read on the console's loop: its card's restore record, a lift's door (the "
     "isolations, the reprises, the cards) — a pipe there froze the console at the click (SEC-M r3)", API,
     "    refusal = await asyncio.to_thread(_approval_refusal, esc, vm_name)",
     "    refusal = _approval_refusal(esc, vm_name)"),
    ("M6348", "a cards' store refused read « no card » by the posture: a gap whose card waits recorded "
     "acknowledged, never raised again while it lasts (SEC-M r3)", POSTURE,
     "    return any(e.get(\"id\") == escalation_id for e in escalations.pending(strict=True))",
     "    return any(e.get(\"id\") == escalation_id for e in escalations.pending())"),
    ("M6349", "a cards' store refused read « no card » by the restore failures' note: every failure kept for a "
     "pending card purged (SEC-M r3)", API,
     "            pending = {e.get(\"id\") for e in _esc.pending(strict=True)}",
     "            pending = {e.get(\"id\") for e in _esc.pending()}"),
]
TESTS = {mid: _T for mid in ("M5332", "M5333", "M5334", "M5335", "M5336", "M5337",
                             "M5383", "M5384", "M5385", "M6331", "M6332", "M6333", "M6334", "M6319", "M6348", "M6349")}
TESTS["M6245"] = "tests/unit/test_console_identity_requests.py"
