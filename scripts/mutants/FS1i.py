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
  what the watch signed forgotten at its restart (its cards refused until re-decided);
- the review, round 1: M712 the local state's requests counted on the actions' budget (a batch of verdicts, then a
  containment refused ``rate_limited``); M717 the local state's own budget unbounded; M718 « Ack all » asks every card
  at once (past the console's gestures in flight); M719 the route drops the page's ``ack`` (a verdict judged, the card
  left waiting — or two requests a card again);
- the review, round 2: M624 the Ack's toast given a flag for its duration (the watch's refusal gone in 1 ms, unread);
  M625 the same for « Ack all »; M626 a rule's answer written over by « ✓ Acknowledged » (its refusal unread); M627
  the Skip acknowledged a second time (a failure of that write says « not acknowledged » on a skipped card);
- the review, round 3 (Codex's): M628 an argument holding a control character taken (said back on the watch's
  terminal and in Discord); M646 the Ack of a card the store does not know said done; M647 a judgement asked by a
  prefix acknowledges the prefix (the card judged, left waiting, unsaid); M648 the bot's withdrawal failing hides the
  watch's answer.
M702–M709, M712, M717–M719, M624–M628, M646–M648."""
_SQ = "tests/unit/test_state_queue.py::"
_RO = "tests/unit/test_state_read_only.py::"
_AP = "tests/unit/test_action_proposal.py::"
_JB = "tests/unit/test_console_judge_batch.py::"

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
    ("M712", "the local state's requests counted on the actions' budget: a batch of verdicts, a containment refused "
     "(FS1i r1)", "glorfindel/queue_watch.py",
     "rate=self.state_rate)", "rate=self.rate)"),
    ("M717", "the local state's own budget unbounded: a key taken floods the watch's store (FS1i r1)",
     "eregion_core/state_queue.py",
     "    return aq.Rate(RATE_PER_MIN, \"requests of the local state\")\n",
     "    return aq.Rate(10 ** 6, \"requests of the local state\")\n"),
    ("M718", "« Ack all » asks every card at once, past the console's gestures in flight (FS1i r1)",
     "eregion_console/static/glorfindel.js",
     "    for (const id of ids) {\n      const d = await _asked(`/api/action/ack/${_seg(id)}`);\n      if (d.error) said.push(d);\n"
     "      else if (d.receipt_note) noted.push(d);\n    }\n",
     "    said.push(...(await Promise.all(ids.map(id => _asked(`/api/action/ack/${_seg(id)}`)))).filter(d => d.error));\n"),
    ("M719", "the route drops the page's ack: a verdict judged, its card left waiting (FS1i r1)",
     "eregion_console/judging.py",
     "    return (body or {}).get(\"ack\") is True\n",
     "    return False\n"),
    ("M624", "the Ack's toast given a flag for its duration: the watch's refusal gone before it is painted (FS1i r2)",
     "eregion_console/static/glorfindel.js",
     "    toast(said + ack, d.error || bad || d.receipt_note ? 8000 : 3000);\n",
     "    toast(said + ack, !!d.error);\n"),
    ("M625", "« Ack all »'s toast given a flag for its duration: its refusals gone unread (FS1i r2)",
     "eregion_console/static/glorfindel.js",
     "                      : _stateSaid(`✓ Acknowledged (${ids.length})`, noted[0]), "
     "said.length || noted.length ? 8000 : 3000);\n",
     "                      : _stateSaid(`✓ Acknowledged (${ids.length})`, noted[0]), !!said.length);\n"),
    ("M626", "a rule's answer written over by « ✓ Acknowledged »: its refusal unread (FS1i r2)",
     "eregion_console/static/glorfindel.js",
     "    await doAck(escId, _stateSaid(said, d), !d.ok || d.rule_bound === false || !!d.receipt_note);\n",
     "    toast(said, 8000);\n    await doAck(escId);\n"),
    ("M627", "the Skip acknowledged a second time: « not acknowledged » said on a card it acknowledged (FS1i r2)",
     "glorfindel/state_requests.py",
     "    return {\"ok\": True, \"skipped\": e[escalations.SKIPPED_FIELD][\"at\"]}\n",
     "    return {\"ok\": True, \"skipped\": e[escalations.SKIPPED_FIELD][\"at\"], **_ack_after(a[\"card\"], True)}\n"),
    ("M628", "an argument holding a control character taken, said back on the watch's terminal (FS1i r3)",
     "eregion_core/state_queue.py",
     "        if kind is str and name != \"note\" and not value.isprintable():\n",
     "        if False:\n"),
    ("M646", "the Ack of a card the store does not know said done (FS1i r3)", "glorfindel/state_requests.py",
     "    if not any(e.get(\"id\") == a[\"card\"] for e in escalations.all_escalations()):\n",
     "    if False:\n"),
    ("M647", "a judgement asked by a prefix acknowledges the prefix: the card judged, left waiting (FS1i r3)",
     "glorfindel/state_requests.py",
     "            **_ack_after(e[\"id\"], a[\"ack\"])}\n",
     "            **_ack_after(a[\"card\"], a[\"ack\"])}\n"),
    ("M648", "the bot's withdrawal failing hides the watch's answer (FS1i r3)", "glorfindel/bot_state.py",
     "            _withdraw(rid)\n            return _said(followed)\n",
     "            aq.withdraw(\"bot\", rid)\n            return _said(followed)\n"),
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
    "M712": f"{_SQ}test_a_batch_of_the_local_state_leaves_the_actions_budget_whole",
    "M717": f"{_SQ}test_the_local_state_is_bounded_on_its_own_its_refusal_said",
    "M718": f"{_JB}test_the_ack_of_all_one_card_after_the_other_each_answer_read",
    "M719": f"{_SQ}test_the_page_asks_the_ack_with_the_verdict_in_one_request",
    "M624": f"{_JB}test_a_refused_ack_stays_long_enough_to_be_read_the_rules_answer_never_written_over",
    "M625": f"{_JB}test_a_refused_ack_stays_long_enough_to_be_read_the_rules_answer_never_written_over",
    "M626": f"{_JB}test_a_refused_ack_stays_long_enough_to_be_read_the_rules_answer_never_written_over",
    "M627": f"{_SQ}test_a_skip_acknowledges_its_card_itself_never_a_second_ack_to_fail",
    "M628": f"{_SQ}test_an_argument_that_is_not_printable_is_refused_never_quoted",
    "M646": f"{_SQ}test_an_ack_of_a_card_the_store_does_not_know_is_refused_never_done",
    "M647": f"{_SQ}test_a_judgement_asked_by_a_prefix_acknowledges_the_card_it_judged",
    "M648": f"{_SQ}test_a_withdrawal_that_fails_never_hides_the_watchs_answer",
}
