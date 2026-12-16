"""UND1 (Jonathan 16/12, the card « no decision from the model »: say what it holds, not only its text): the card of
an undecided detection carries `rows`, one entry per address (its source, attempts, VM, and the login the
correlation saw, written plain: seen, none_seen, unchecked, not_checked), at most ten, and `dedup_of`, the decision
a duplicate follows. Each mutant takes a piece back: logins read and none found said not checked (M2370); a
detection the correlation never read said none seen (M2371); what the correlation read never reaches the card
(M2372); the decision's address lost (M2373); an address in the dedup key (M2374); an address that comes back takes
a second entry (M2375); what the bound leaves out never counted (M2376); the label without its VM (M2377).
After the review (r1): the decision's hour read from the window's monotonic count, a date of 1970 (M2390); TO JUDGE
without the fields (M2391); a card folded after the watch's restart that never says since when its rows count
(M2392); a fault in saying the decision that keeps the window shut (M2393).
After the review (r2): the entries of a card judged kept for the card opened after it (M2394); a card written that
is another than the entries' — new, or another attribution's — takes them all the same (M2396).
After the review (r3): the worker and the reader of a full queue write one key's card at once, an entry lost or
mixed between two cards (M2397); one lock for every key, two VMs waiting for each other (M2398).
M2370–M2377, M2390–M2394, M2396–M2398, measured by tests/unit/test_undecided_card.py."""
CR = "glorfindel/card_rows.py"
DQ = "glorfindel/decision_queue.py"
COR = "glorfindel/correlation.py"
DR = "glorfindel/detection_rules.py"
ESC = "glorfindel/escalations.py"
_U = "tests/unit/test_undecided_card.py::"

MUTANTS = [
    ("M2370", "logins read, none from the address, said not checked (UND1)", COR,
     "                checked.add(id(row))        # UND1: read, none from its address — beside the row, never in it\n",
     "                pass\n"),
    ("M2371", "a detection the correlation never read said none seen (UND1)", CR,
     '    return {"login": NONE_SEEN if checked else NOT_CHECKED, "logins": []}\n',
     '    return {"login": NONE_SEEN, "logins": []}\n'),
    ("M2372", "what the correlation read never reaches the card (UND1)", DR,
     "                card_rows.carry(sig, card_rows.checks(parts.get(id(row), [row]), checked))   # UND1: its card's\n",
     "                pass\n"),
    ("M2373", "a duplicate's card loses the address of the decision it follows (UND1)", DQ,
     '            "address": source_of(_row(data))}\n',
     '            "address": ""}\n'),
    ("M2374", "an address enters the dedup key (UND1)", DQ,
     "                gravity(data), _source(data))\n",
     '                gravity(data), _source(data), str(_row(data).get("SourceIP") or ""))\n'),
    ("M2375", "an address that comes back takes a second entry (UND1)", CR,
     '        return f"ip:{source}"\n',
     '        return f"ip:{source}:{id(row)}"\n'),
    ("M2376", "what the bound leaves out is never counted (UND1)", CR,
     "                self._omitted.add(key)\n",
     "                pass\n"),
    ("M2377", "the label of a card's row names no VM (UND1)", DQ,
     '                parts.append(f"VM={vm}")\n',
     "                pass\n"),
    ("M2390", "the decision's hour read from the window's monotonic clock (UND1, r1)", DQ,
     "            return decided_of(data, state, self._wall())\n",
     "            return decided_of(data, state, self._clock())\n"),
    ("M2391", "TO JUDGE without the card's entries nor the decision it follows (UND1, r1)", ESC,
     '            "rows", "rows_omitted", "rows_since", "dedup_of",\n',
     "            # (none)\n"),
    ("M2392", "a card folded after the watch's restart never says since when its rows count (UND1, r1)", ESC,
     "                    e[\"rows_since\"] = since                     # UND1: since the watch holds them\n",
     "                    pass\n"),
    ("M2393", "a fault in saying the decision keeps the dedup's window shut (UND1, r1)", DQ,
     '            log.debug("UND1: the decision of a window not said", exc_info=True)\n',
     "            raise\n"),
    ("M2394", "the entries of a card judged go on to the card opened after it (UND1, r2)", DQ,
     "            _SEEN[key] = (latest, counts, fresh)\n",
     "            pass\n"),
    ("M2396", "a card written that is another than its entries' takes them all the same (UND1, r2)", ESC,
     "    if rows_fresh is not None and rows_card and card_id != rows_card:\n",
     "    if False:\n"),
    ("M2397", "one key's card written by two threads at once: an entry lost, or another card's (UND1, r3)", DQ,
     "    with _key_lock(key):\n",
     "    if True:\n"),
    ("M2398", "one lock for every key: a VM's card waits for another VM's (UND1, r3)", DQ,
     "    with _key_lock(key):\n",
     "    with _key_lock(()):\n"),
]
TESTS = {
    "M2370": _U + "test_logins_read_none_from_the_address_is_none_seen",
    "M2371": _U + "test_another_rule_is_not_checked",
    "M2372": _U + "test_logins_read_none_from_the_address_is_none_seen",
    "M2373": _U + "test_a_duplicate_card_carries_rows_and_the_decision_it_follows_another_address",
    "M2374": _U + "test_the_dedup_key_stays_vm_rule_gravity_source",
    "M2375": _U + "test_an_address_that_comes_back_takes_the_place_of_its_entry",
    "M2376": _U + "test_the_rows_are_bounded_and_what_they_leave_out_is_counted",
    "M2377": _U + "test_row_label_names_the_vm_and_the_attempts",
    "M2390": _U + "test_the_decision_s_hour_is_the_wall_clock_s_with_the_default_clocks",
    "M2391": _U + "test_to_judge_gives_rows_rows_omitted_rows_since_and_dedup_of",
    "M2392": _U + "test_after_a_restart_the_card_says_since_when_its_rows_count",
    "M2393": _U + "test_a_fault_in_saying_the_decision_never_touches_the_window",
    "M2394": _U + "test_a_card_opened_after_one_judged_holds_its_own_entries_alone",
    "M2396": _U + "test_two_cards_of_another_attribution_never_take_each_other_s_entries",
    "M2397": (_U + "test_two_threads_at_a_new_card_lose_no_entry "
              + _U + "test_two_threads_of_two_attributions_never_mix_their_entries"),
    "M2398": _U + "test_two_keys_never_wait_for_each_other",
}
