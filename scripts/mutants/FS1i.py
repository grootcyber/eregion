"""FS1i (#1770): the watch alone writes Glorfindel's local state — the console and the bot ask their gestures on it
through the signed queue (a request of the local state, eregion_core/state_queue.py), mount ``~/.glorfindel``
read-only, keep their own files in ``runs/``; the watch's register of its cards and what it signed survive its restart
(docs/design/file-actions-signee.md §16). Each mutant takes a piece back:

- the queue: M702 the bot asks a gesture its buttons never offered (an approval of a rule); M703 what the store refuses
  taken as written — no ``guard`` refusal, its words lost; M704 the bot's click refused said « done »;
- read-only: M705 the restore by the CLI let run where ``~/.glorfindel`` is read-only (it fails half-way, unsaid);
  M706 the bot's restore without its refusal; M708 the bot's carry replaces a file already in its directory (what it
  posted since said again);
- the watch's memory: M707 the dedup folds into a card another hand wrote (§2.4, « Une nuance », open again); M709
  what the watch signed forgotten at its restart (its cards refused until re-decided).
M702–M709."""
_SQ = "tests/unit/test_state_queue.py::"
_RO = "tests/unit/test_state_read_only.py::"
_AP = "tests/unit/test_action_proposal.py::"

MUTANTS = [
    ("M702", "the bot asks any operation of the local state, its buttons' or not (FS1i)", "eregion_core/state_queue.py",
     "    if op not in SERVICE_OPS.get(service, frozenset()):\n",
     "    if op not in OPS:\n"),
    ("M703", "what the store refuses taken as written: no guard refusal, its words lost (FS1i)",
     "glorfindel/queue_watch.py",
     "            if state == \"refused\":\n                raise aq.Refused(\"guard\", reason)\n",
     "            if False:\n                raise aq.Refused(\"guard\", reason)\n"),
    ("M704", "the bot's click refused by the watch said done (FS1i)", "glorfindel/bot_state.py",
     "    if r.get(\"state\") == \"done\":\n",
     "    if r.get(\"state\") in (\"done\", \"refused\"):\n"),
    ("M705", "the restore by the CLI let run where ~/.glorfindel is read-only (FS1i)", "eregion_core/restore_queue.py",
     "    if not state.is_dir() or os.access(state, os.W_OK):\n",
     "    if True:\n"),
    ("M706", "the bot's restore runs the CLI past its refusal (FS1i)", "glorfindel/bot_restore.py",
     "        refusal = rq.cli_refusal(\"bot\")\n        if not refusal:\n",
     "        refusal = rq.cli_refusal(\"bot\")\n        if True:\n"),
    ("M707", "the dedup folds the watch's decision into a card another hand wrote (FS1i, §2.4)",
     "glorfindel/own_cards.py",
     "    return not _ON or str(cid or \"\") in _IDS\n",
     "    return True\n"),
    ("M708", "the bot's carry replaces a file already in its directory (FS1i)", "glorfindel/bot_beat.py",
     "        if target.exists():\n            continue\n",
     ""),
    ("M709", "what the watch signed forgotten at its restart (FS1i)", "glorfindel/escalations.py",
     "        _SIGNED.update(_signed_read())\n",
     "        pass\n"),
]

TESTS = {
    "M702": f"{_SQ}test_the_bot_may_not_ask_a_rule_its_click_never_offered",
    "M703": f"{_SQ}test_what_the_store_refuses_is_the_requests_refusal_with_its_words",
    "M704": f"{_SQ}test_the_bots_click_refused_says_the_watchs_reason_never_done",
    "M705": f"{_RO}test_the_restore_by_the_cli_is_refused_where_the_state_is_read_only",
    "M706": f"{_RO}test_the_bot_says_the_refusal_and_the_card_stays_open",
    "M707": f"{_AP}test_a_decision_never_folds_into_a_card_another_hand_wrote",
    "M708": f"{_RO}test_a_file_already_in_its_directory_is_never_replaced",
    "M709": f"{_AP}test_after_a_restart_a_refresh_signs_again_what_the_watch_signed",
}
