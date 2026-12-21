"""SUI3 (#2144): the follow-ups of the reviews of QUN1, DOC25, SUI1 and N1221a — no behaviour changes.

The two fixes of QUN1's review had their mutant since SUI1 (M3649: `_SAID_BENEATH` emptied; M3696: the executed
card's join without the note of quarantine_unowned). Three more, on what those two left unmeasured, each caught by
an existing test:
M3537: the watch prints the sentence beneath its row unescaped — what Azure named (a NIC, an NSG) read as markup.
M3538: the breaker's executed card writes a `note` into `executed` even when nothing is to be said.
M3539: the breaker's executed card leaves the note out of its reason (its `executed` note kept).

M3537–M3539, the lot's whole range."""
PASSES = "glorfindel/watch/passes.py"
BREAKER = "glorfindel/action_breaker.py"
_U = "tests/unit/test_quarantine_unowned_said.py"

MUTANTS = [
    ("M3537", "the watch prints the sentence of quarantine_unowned beneath its row unescaped: a name Azure gave read "
     "as markup (QUN1, SUI3)", PASSES,
     "    beneath = f\"\\n  {_esc_markup(str(r['detail']))}\" if r[\"outcome\"] in _SAID_BENEATH and r.get(\"detail\") else \"\"\n",
     "    beneath = f\"\\n  {str(r['detail'])}\" if r[\"outcome\"] in _SAID_BENEATH and r.get(\"detail\") else \"\"\n"),
    ("M3538", "the breaker's executed card writes an empty note into `executed` when nothing is to be said (QUN1, "
     "SUI3)", BREAKER,
     "                      \"at\": verification.get(\"verified_at\") or \"\", **({\"note\": note} if note else {})},\n",
     "                      \"at\": verification.get(\"verified_at\") or \"\", **{\"note\": note}},\n"),
    ("M3539", "the breaker's executed card leaves the note out of its reason, its `executed` note kept (ISO28, QUN1, "
     "SUI3)", BREAKER,
     "                    + (f\" {note}.\" if note else \"\")\n",
     "                    + \"\"\n"),
]

TESTS = {
    "M3537": f"{_U}::test_the_watch_prints_the_sentence_beneath_its_line",
    "M3538": f"{_U}::test_the_breakers_executed_card_says_it_beside_the_same_address",
    "M3539": f"{_U}::test_the_breakers_executed_card_says_it_beside_the_same_address",
}
