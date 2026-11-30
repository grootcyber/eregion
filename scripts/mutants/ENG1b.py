"""ENG1b (#1332): the Discord bot and the cards' labels in English — `glorfindel/bot.py`, `bot_restore.py`,
`bot_verdict.py`, `escalations.py`, `vm_notices.py`; S1 at 0, out of the ceilings. Each mutant takes a piece
back: the French mark of a compromise no longer read back on a card filed before (M8586), or read on one side
only, so its English twin says it anew (M8587); the week's summary dated `%d/%m` again (M8588); a French
string back in the bot (M8589), a card's label back in French (M8590), the French spacing back in a queue's
receipt (M8591), the webhook's line of a mute bot back in French (M8592). M8586–M8592; M8593–M8595 unused.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
ESC = "glorfindel/escalations.py"
BOT = "glorfindel/bot.py"
NOTICES = "glorfindel/vm_notices.py"

_COR = "tests/unit/test_correlation.py::"
_FO = "tests/unit/test_french_output.py::"

MUTANTS = [
    ("M8586", "a card filed in French no longer read back: a plain re-fire wipes its compromise off (ENG1b)", ESC,
     'COMPROMISE_MARKS = (COMPROMISE_MARK, "Compte peut-être compromis")\n',
     "COMPROMISE_MARKS = (COMPROMISE_MARK,)\n"),
    ("M8587", "the French mark read on the card's side only: the English one says the compromise anew (ENG1b)",
     ESC,
     '                said = _says_compromise(reason) and not _says_compromise(e.get("reason"))\n',
     '                said = _says_compromise(reason) and COMPROMISE_MARK not in (e.get("reason") or "")\n'),
    ("M8588", "the week's summary dated by day and month again, not in ISO (ENG1b)", BOT,
     '    start = (now - timedelta(days=7)).strftime("%Y-%m-%d")\n',
     '    start = (now - timedelta(days=7)).strftime("%d/%m")\n'),
    ("M8589", "a string of the bot back in French, in a surface brought to 0 (ENG1b)", BOT,
     '_COMMAND_HELD = "<the command names a subscription: the card in the console>"\n',
     '_COMMAND_HELD = "<la commande nomme un abonnement : la carte dans la console>"\n'),
    ("M8590", "a card's label back in French (ENG1b)", ESC,
     '    "verification_failed": "check failed",\n',
     '    "verification_failed": "vérification échouée",\n'),
    ("M8591", "the French spacing back in the receipt of the action queue (ENG1b)", BOT,
     "        said += f\": {r['reason']}\"\n",
     "        said += f\" : {r['reason']}\"\n"),
    ("M8592", "the webhook's line of a mute bot back in French (ENG1b)", NOTICES,
     '_RELAY_LINE = ("The Discord bot is silent: announced here by the webhook. The card to judge is in the "\n',
     '_RELAY_LINE = ("Le bot Discord se tait : annoncée ici par le webhook. La carte à juger est dans la "\n'),
]

TESTS = {
    "M8586": f"{_COR}test_a_card_filed_in_french_keeps_its_compromise_on_a_plain_refire",
    "M8587": f"{_COR}test_a_card_filed_in_french_is_no_new_compromise_for_the_english_mark",
    "M8588": "tests/unit/test_bot.py::test_the_weekly_summary_says_the_week",
    "M8589": f"{_FO}test_no_product_file_reads_more_french_than_its_ceiling",
    "M8590": f"{_FO}test_the_bot_and_the_cards_labels_are_in_english",
    "M8591": "tests/unit/test_action_queue_async.py::test_the_bot_says_a_refusal_and_its_card_stays_open",
    "M8592": f"{_FO}test_no_product_file_reads_more_french_than_its_ceiling",
}
