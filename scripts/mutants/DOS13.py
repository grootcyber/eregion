"""DOS13 (#2076): the time of a card's decision (`decided_at`), written at its creation and by a decision made again,
never by a note — the console's block « since the decision » reads it first (`dossier_view.since`). Each mutant takes
a piece back: the card created without it (M2332); a decision made again leaves it at the first (M2333); a note
(`refresh`) moves it (M2334); TO JUDGE does not serve it (M2335); the block reads `updated_at` first, which a note
moves (M2336); a card of before no longer reads its `updated_at` (M2337). Measured by tests/unit/test_dossier_console.py."""
ESC = "glorfindel/escalations.py"
DV = "eregion_console/dossier_view.py"
_D = "tests/unit/test_dossier_console.py::"
_NOTE = _D + "test_a_note_after_the_dossier_never_moves_the_time_of_the_decision"
_READ = '_when(card.get("decided_at") or card.get("updated_at") or card.get("timestamp"))'

MUTANTS = [
    ("M2332", "A card created without the time of its decision: a note after its dossier says « beside » (DOS13)", ESC,
     '        "decided_at": now,\n', ""),
    ("M2333", "A decision made again leaves the time of the first: « since » said of a dossier before it (DOS13)", ESC,
     '                    e["decided_at"] = now\n', "                    pass\n"),
    ("M2334", "A note (refresh) moves the time of the decision: « beside » said at once (DOS13)", ESC,
     "e.update(fields, reason=reason, updated_at=now, last_seen=now)",
     "e.update(fields, reason=reason, updated_at=now, decided_at=now, last_seen=now)"),
    ("M2335", "TO JUDGE does not serve the time of the decision: its block reads the note's (DOS13)", ESC,
     '            "decided_at",\n', ""),
    ("M2336", "The block reads updated_at before decided_at: a note after the dossier says « beside » (DOS13)", DV,
     _READ, '_when(card.get("updated_at") or card.get("decided_at") or card.get("timestamp"))'),
    ("M2337", "A card of before no longer reads its updated_at: its first time read instead (DOS13)", DV,
     _READ, '_when(card.get("decided_at") or card.get("timestamp"))'),
]
TESTS = {
    "M2332": _NOTE,
    "M2333": _D + "test_a_decision_made_again_after_the_dossier_says_beside_it",
    "M2334": _NOTE,
    "M2335": _NOTE,
    "M2336": _D + "test_since_reads_the_time_of_the_decision_first_never_a_note_after_it",
    "M2337": _D + "test_since_a_card_of_before_without_decided_at_reads_its_updated_at_as_before",
}
