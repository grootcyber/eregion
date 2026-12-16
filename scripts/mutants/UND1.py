"""UND1 (Jonathan 16/12, the card « no decision from the model »: say what it holds, not only its text): the card of
an undecided detection carries `rows`, one entry per address (its source, attempts, VM, and the login the
correlation saw, written plain: seen, none_seen, unchecked, not_checked), at most ten, and `dedup_of`, the decision
a duplicate follows. Each mutant takes a piece back: logins read and none found said not checked (M2370); a
detection the correlation never read said none seen (M2371); what the correlation read never reaches the card
(M2372); the decision's address lost (M2373); an address in the dedup key (M2374); an address that comes back takes
a second entry (M2375); what the bound leaves out never counted (M2376); the label without its VM (M2377).
M2370–M2377, measured by tests/unit/test_undecided_card.py."""
CR = "glorfindel/card_rows.py"
DQ = "glorfindel/decision_queue.py"
COR = "glorfindel/correlation.py"
DR = "glorfindel/detection_rules.py"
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
}
