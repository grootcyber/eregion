"""JUG6 (#1304; Jonathan 29/11, on a mockup, one question at a time): the Skip — a card seen and never judged, out of
To judge, never a verdict, the memory reading nothing of it —, one window per VM (« details ») where each card is
judged, and the card to judge drawn one way, there and in To judge, with what helps answer: its question, a
« Glorfindel » line, what each answer means, its rule's record. M8344–M8373; the review, M8374–M8379. Measured by tests/unit/test_skip.py,
tests/unit/test_console_judge_card.py, tests/unit/test_console_judge_batch.py and
tests/unit/test_console_phone_verdicts.py."""
ESC = "glorfindel/escalations.py"
KEYS = "glorfindel/memory_keys.py"
ROUTE = "eregion_console/judging.py"
BOT = "glorfindel/bot.py"
BOT_VERDICT = "glorfindel/bot_verdict.py"
JC = "eregion_console/static/judge_card.js"
GJS = "eregion_console/static/glorfindel.js"
HTML = "eregion_console/static/glorfindel.html"
_S = "tests/unit/test_skip.py::"
_C = "tests/unit/test_console_judge_card.py::"
_B = "tests/unit/test_console_judge_batch.py::"
_P = "tests/unit/test_console_phone_verdicts.py::"

MUTANTS = [
    # ── the store, the report, the memory, the route ──
    ("M8344", "a skip that writes nothing: the card still in To judge (JUG6)", ESC,
     '    e[SKIPPED_FIELD] = {"at": now, "note": str(note or "")[:300]}\n', "    pass\n"),
    ("M8345", "a skip that leaves the card pending: the next detection piles onto it (JUG6)", ESC,
     '    if e.get("status") == "pending":\n        e["status"], e["resolved_at"] = "resolved", now\n',
     '    if False:\n        e["status"], e["resolved_at"] = "resolved", now\n'),
    ("M8346", "To judge keeps a skipped card (JUG6)", ESC,
     '        if not is_decision(e) or e.get("verdict") in VERDICTS or e.get(SKIPPED_FIELD):\n',
     '        if not is_decision(e) or e.get("verdict") in VERDICTS:\n'),
    ("M8347", "a skip written over a verdict: the judged card said skipped (JUG6)", ESC,
     '        raise ValueError(f"the card is judged already ({e[\'verdict\']})")\n    if not is_decision(e):\n',
     '        pass\n    if not is_decision(e):\n'),
    ("M8348", "a posture card « skipped », though nothing on it was ever to judge (JUG6)", ESC,
     '    if not is_decision(e):\n        raise ValueError("the card carries no decision',
     '    if False:\n        raise ValueError("the card carries no decision'),
    ("M8349", "a verdict given after a skip leaves the card said skipped: counted twice (JUG6)", ESC,
     "    e.pop(SKIPPED_FIELD, None)          # JUG6: a verdict given after a Skip (the CLI) takes its place\n", ""),
    ("M8350", "the report forgets the skipped: none said (JUG6)", ESC,
     '        skipped += v == "unjudged" and bool(e.get(SKIPPED_FIELD))       # JUG6: unjudged, said apart\n', ""),
    ("M8351", "the memory takes a skip for a verdict: a precedent said judged, never judged (JUG6, MEM2)", KEYS,
     "        if not isinstance(sid, str) or not sid or verdict not in escalations.VERDICTS:\n",
     '        if not isinstance(sid, str) or not sid or (verdict not in escalations.VERDICTS and not e.get("skipped")):\n'),
    ("M8352", "a card to judge without its rule's record (JUG6)", ESC,
     '        card["rule_record"] = records.get(rule_of(e)) if rule_of(e) else None\n', '        card["rule_record"] = None\n'),
    # re-anchored by FS1i (#1770): the console asks, the watch writes the Skip (glorfindel/state_requests.py)
    ("M8353", "the console's Skip writes nothing (JUG6)", "glorfindel/state_requests.py",
     '    e = escalations.skip(a["card"], a["note"])\n',
     '    e = {escalations.SKIPPED_FIELD: {"at": ""}}\n'),
    # ── the card to judge (judge_card.js) ──
    ("M8354", "the question that never says what was done: an isolation taken alone asked « a real threat? » (JUG6)", JC,
     "  if (k === 'done') return Object.hasOwn(_JC_DONE_Q, c.action) ? _JC_DONE_Q[c.action] : 'Was acting alone right?';\n", ""),
    ("M8355", "an answer without what it means under its name (JUG6)", JC,
     ">${label}<small>${_attr(meaning)}</small></button>`;", ">${label}</button>`;"),
    ("M8356", "the Ack taken out of the card's answers (JUG6)", JC,
     "      : a('', '⏸ Ack', 'seen, judge later', 'Acknowledged, never judged: it stays to judge', _on('click', 'ackIn', where, id)))\n",
     "      : '')\n"),
    ("M8357", "the Skip that sends a verdict (JUG6)", JC,
     "_on('click', 'skipIn', where, id))", "_on('click', 'judgeIn', where, id, 'unsure'))"),
    ("M8358", "an acknowledged card offered its Ack again (JUG6)", JC,
     "  const seen = c.status && c.status !== 'pending';\n", "  const seen = false;\n"),
    ("M8359", "the rule's record adding the unjudged to the verdicts (JUG6)", JC,
     "this rule so far: ${Number(r.right)} right", "this rule so far: ${Number(r.right) + Number(r.unjudged)} right"),
    ("M8360", "a detection that says nothing of Glorfindel: the operator left to guess whether it acted (JUG6)", JC,
     "  return 'Did nothing: this card only detects — no action taken, none proposed.' + ceiling;\n", "  return ceiling;\n"),
    ("M8361", "« ▸ more » that unfolds nothing (JUG6)", JC,
     "  const body = open ? _jcKnown(c, o.vmName || '', !!o.oor)", "  const body = false ? _jcKnown(c, o.vmName || '', !!o.oor)"),
    ("M8362", "the rule's record counting the exercises the report leaves out (JUG6)", ESC,
     '    records = rule_counts([x for x in escs if is_decision(x) and x.get("source") != "exercise"])\n',
     '    records = rule_counts([x for x in escs if is_decision(x)])\n'),
    # ── the bot (bot_verdict.py, bot.py) ──
    ("M8363", "the bot's Skip that writes a verdict (JUG6)", BOT_VERDICT,     # re-anchored by FS1i (#1770, r1)
     'bot_state.ask("skip", {"card": self.esc["id"], "note": "", "ack": True}, interaction.user,',
     'bot_state.ask("verdict", {"card": self.esc["id"], "verdict": "unsure", "note": "", "cause": "", "ack": True}, '
     'interaction.user,'),
    ("M8364", "the bot offers no Skip (JUG6)", BOT_VERDICT,
     "    out.append(SkipButton(esc))         # JUG6: never a verdict — the card leaves TO JUDGE unjudged\n", ""),
    ("M8365", "a skipped card's buttons live again after a restart (JUG6)", BOT,
     '        if esc.get(esc_module.SKIPPED_FIELD):           # JUG6: left unjudged, out of TO JUDGE\n            return "skipped, never judged"\n', ""),
    ("M8366", "Monday's summary forgets the skipped (JUG6)", BOT,
     """        + (f" · {report['skipped']} skipped (no verdict)" if report.get("skipped") else ""),   # JUG6""",
     """        + "",   # JUG6"""),
    # ── the window, the batch, the bubble, the tile ──
    ("M8367", "the batch's Skip that posts a verdict (JUG6)", GJS,
     "await _asked(`/api/escalations/${_seg(id)}/skip`, { note, ack: true })",       # re-anchored by FS1i (#1770, r1)
     "await _asked(`/api/escalations/${_seg(id)}/verdict`, { verdict: 'unsure', note })"),
    ("M8368", "a VM's window never redrawn with the state: an Ack unsaid in it (JUG6)", GJS,
     "    _escWindowAgain();                            // JUG6: a VM's window, open, on its cards as they are now\n", ""),
    ("M8369", "a tile's cards to judge open its window on no card (JUG6)", GJS,
     "_on('click', 'showEscModal', tile ? tile.key : vmName, toJudgeHere[0].id)", "_on('click', 'showEscModal', tile ? tile.key : vmName)"),
    ("M8370", "the bubble's cards to judge open their window on no card (JUG6)", GJS,
     "_on('click', 'showEscModal', r.key, judge[0].id)", "_on('click', 'showEscModal', r.key)"),
    ("M8371", "a group's Ack where a card is to judge: acknowledged unread, by the group (JUG6)", GJS,
     "  const ack = group.some(_isDecisionCard) ? '' :", "  const ack = false ? '' :"),
    ("M8372", "on a phone « Acknowledged » too small for a finger: 27 px (JUG6, measured)", HTML,
     "    .jc-answers .jc-seen { display: flex; flex-direction: column; justify-content: center; min-height: 44px; font-size: 13px; }\n", ""),
    ("M8373", "a card handled in its VM's window gone from it, unsaid (JUG6)", GJS,
     "  const gone = [..._escWin.seen.values()].filter(c => !now.has(c.id));\n", "  const gone = [];\n"),
]
TESTS = {
    "M8344": f"{_S}test_a_skip_acknowledges_the_card_and_takes_it_out_of_to_judge_never_a_verdict",
    "M8345": f"{_S}test_a_skip_acknowledges_the_card_and_takes_it_out_of_to_judge_never_a_verdict",
    "M8346": f"{_S}test_a_skip_acknowledges_the_card_and_takes_it_out_of_to_judge_never_a_verdict",
    "M8347": f"{_S}test_a_skip_is_refused_on_a_judged_card_and_on_a_card_without_a_decision",
    "M8348": f"{_S}test_a_skip_is_refused_on_a_judged_card_and_on_a_card_without_a_decision",
    "M8349": f"{_S}test_a_verdict_given_after_a_skip_takes_its_place",
    "M8350": f"{_S}test_the_report_counts_a_skipped_card_unjudged_and_says_how_many",
    "M8351": f"{_S}test_the_memory_reads_nothing_of_a_skip",
    "M8352": f"{_S}test_each_card_to_judge_carries_its_rules_record_as_the_report_counts_it",
    "M8353": f"{_S}test_the_consoles_route_skips_and_refuses_as_the_store_does",
    "M8354": f"{_C}test_each_card_asks_its_question_by_what_glorfindel_did_on_it",
    "M8355": f"{_C}test_the_answers_in_one_row_each_saying_what_it_means_ack_and_skip_past_the_rule",
    "M8356": f"{_C}test_the_answers_in_one_row_each_saying_what_it_means_ack_and_skip_past_the_rule",
    "M8357": f"{_C}test_the_answers_in_one_row_each_saying_what_it_means_ack_and_skip_past_the_rule",
    "M8358": f"{_C}test_a_card_acknowledged_says_so_in_its_acks_place",
    "M8359": f"{_C}test_the_rules_record_said_as_the_report_counts_it_never_judged_for_the_operator",
    "M8360": f"{_C}test_glorfindel_says_what_it_did_even_nothing",
    "M8361": f"{_C}test_folded_the_head_the_question_and_the_answers_unfolded_what_is_known_ranged",
    "M8362": f"{_S}test_each_card_to_judge_carries_its_rules_record_as_the_report_counts_it",
    "M8363": f"{_S}test_the_bot_skips_greys_and_says_who_never_a_verdict",
    "M8364": f"{_S}test_the_bot_skips_greys_and_says_who_never_a_verdict",
    "M8365": f"{_S}test_the_bot_skips_greys_and_says_who_never_a_verdict",
    "M8366": f"{_S}test_the_monday_summary_says_the_skipped",
    "M8367": f"{_B}test_ack_and_skip_for_all_never_a_verdict",
    "M8368": f"{_B}test_the_vms_window_is_written_only_while_it_is_the_one_open",
    "M8369": f"{_B}test_a_tile_opens_its_vms_window_on_its_first_card_to_judge",
    "M8370": "tests/unit/test_console_sky_lists.py::test_the_bubble_shows_what_waits_with_the_tile_s_buttons_and_the_card_s_guards",
    "M8371": f"{_B}test_a_groups_ack_only_where_nothing_is_to_judge",
    "M8372": f"{_P}test_on_a_phone_the_answers_go_three_a_row_ack_and_skip_on_their_own",
    "M8373": f"{_B}test_the_vms_window_holds_its_cards_and_says_what_was_done_in_it",
}

# The review, round 1 (Driver, 29/11): Dagorlad, the bot's signature, a group's gesture, the proposal. M8374–M8379.
_F = "tests/unit/test_console_dagorlad_follow.py::"
MUTANTS += [
    ("M8374", "Dagorlad counts a skipped card « to judge » (JUG6 review)", "eregion_console/api.py",
     ' and not e.get(esc_module.SKIPPED_FIELD)}', '}'),
    ("M8375", "an acknowledged card skipped keeps its Discord message as it was (JUG6 review)", BOT,
     '    return f"{sig}|skipped" if esc.get(esc_module.SKIPPED_FIELD) else sig     # JUG6: as VP1b, only when skipped\n',
     '    return sig\n'),
    ("M8376", "every card's signature changed by the Skip's suffix: every message edited at once (JUG6 review, VP1b)", BOT,
     '    return f"{sig}|skipped" if esc.get(esc_module.SKIPPED_FIELD) else sig     # JUG6: as VP1b, only when skipped\n',
     '    return f"{sig}|{\'skipped\' if esc.get(esc_module.SKIPPED_FIELD) else \'\'}"\n'),
    ("M8377", "a group of acknowledged cards offers its Snapshot: it would really run (JUG6 review)", GJS,
     "e = group.find(g => Object.hasOwn(_escById, g.id));\n  if (!e) return '';\n", "e = group[0];\n"),
    ("M8378", "a group's gesture aimed at its first card, an acknowledged one, not the one that waits (JUG6 review)", GJS,
     "e = group.find(g => Object.hasOwn(_escById, g.id));\n", "e = group.find(g => Object.hasOwn(_escById, g.id)) && group[0];\n"),
    ("M8379", "a verdict proposed on a skipped exercise card (JUG6 review)", ESC,
     "\n            and not e.get(SKIPPED_FIELD))", ")"),
]
TESTS.update({
    "M8374": f"{_F}test_the_route_says_a_skipped_card_of_the_run_never_to_judge",
    "M8375": f"{_S}test_a_skip_redraws_the_cards_message_and_no_other",
    "M8376": f"{_S}test_a_skip_redraws_the_cards_message_and_no_other",
    "M8377": f"{_C}test_a_groups_gesture_only_while_one_of_its_cards_waits_aimed_at_it",
    "M8378": f"{_C}test_a_groups_gesture_only_while_one_of_its_cards_waits_aimed_at_it",
    "M8379": f"{_S}test_no_verdict_is_proposed_on_a_skipped_exercise_card",
})
