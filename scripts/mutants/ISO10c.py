"""ISO10c (#1698, R-A10): the card that proposes the isolation says, before the click, that the signal's source is a
declared forensic source. Each mutant takes back one saying: the card proposed without the comparison, the human
approving it never told (M258); a card folded by a re-fire whose sources are replaced, what it said wiped (M259);
the console's tile — where « Approve & execute » is — without the note (M323); the bot's check saying « host TCP
session cut unavailable » again, the label run into its status (M324). Measured by tests/unit/test_forensic_card.py
and tests/unit/test_drain_scope.py: each reads what is said (the card, the console's HTML run, the bot's fields),
never a marker of the code (A0)."""
AGENT = "glorfindel/agent.py"
ESC = "glorfindel/escalations.py"
JS = "eregion_console/static/glorfindel.js"
BOT = "glorfindel/bot.py"
_CARD = "tests/unit/test_forensic_card.py"

MUTANTS = [
    ("M258", "the card that proposes the isolation made without the comparison: the human approving it never told "
             "the signal's source is a forensic source (ISO10c, R-A10)", AGENT,
     "            forensic=forensic_source.card_field(signal) if action == \"isolate_vm\"\n"
     "            and not (state.get(\"outcome\") or {}).get(\"forensic_note\") else None,\n",
     "            forensic=None,\n"),
    ("M259", "a card folded by a re-fire takes the new sources in place of its own: what it said wiped (ISO10c, "
             "R-A10)", ESC,
     "                    e.update(card_merged(e, forensic))\n",
     "                    e.update(forensic)\n"),
    ("M323", "the console's tile, where « Approve & execute » is, without the forensic note (ISO10c, R-A10)", JS,
     "    ${_restoreFailure(e)}\n"
     "    ${_forensicNote(group)}\n",
     "    ${_restoreFailure(e)}\n"),
    ("M324", "the bot's check runs the drain's label into its status again: « host TCP session cut unavailable » "
             "(ISO10c)", BOT,
     "f\"host TCP cut: {v['drain']}\" if v.get(\"drain\") else \"\",\n",
     "f\"host TCP session cut {v['drain']}\" if v.get(\"drain\") else \"\",\n"),
]

TESTS = {"M258": f"{_CARD}::test_the_card_to_approve_says_the_forensic_source_before_the_click",
         "M259": f"{_CARD}::test_a_card_that_re_fires_keeps_what_it_said",
         "M323": f"{_CARD}::test_the_console_says_it_on_the_tile_and_in_its_window",
         "M324": "tests/unit/test_drain_scope.py::test_the_bot_s_card_says_the_cut_was_host_tcp"}
