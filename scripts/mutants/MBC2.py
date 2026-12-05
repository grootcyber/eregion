"""MBC2 (#1463; a real brute force not decided on a VM's share, Imladris 01/12; the maintainer's decision of 02/12): a
VM's share is 3 $ a day by default (`VM_USD`), the card of a detection the budget held says MBC1's English — counted,
held, asked by this one, its bound —, and what the model reads back stays the words of before, to the byte. Each
mutant takes a piece back: the share at 1 $ again (M9852), the card of an ordinary in the code's French (M9853), the
card of an exercise paused in it (M9854), the card's English in a grave's reasoning, read back by the model (M9855),
and in the reasoning of a call refused beyond its share (M9856). M9852–M9856, measured by
tests/unit/test_model_budget.py."""
MB = "glorfindel/model_budget.py"
_B = "tests/unit/test_model_budget.py::"

MUTANTS = [
    ("M9852", "a VM's share at 1 $ a day again: an exposed VM blocks one attacker a day alone (MBC2)", MB,
     "VM_USD = 3.0", "VM_USD = 1.0"),
    ("M9853", "the card of a detection the budget held in the code's French, silent on what it asked (MBC2)", MB,
     'return Verdict("card", why=f"over the model budget, {card}", card="budget")',
     'return Verdict("card", why=f"over the model budget, {read_back}", card="budget")'),
    ("M9854", "the card of an exercise paused in the code's French, silent on what it asked (MBC2)", MB,
     'return Verdict("card", why=f"exercise paused, {card}", card="exercise_budget")',
     'return Verdict("card", why=f"exercise paused, {read_back}", card="exercise_budget")'),
    ("M9855", "the card's English in a grave's reasoning: what the model reads back changes (MBC2)", MB,
     'said = f"budget du modèle épuisé, {read_back}"', 'said = f"budget du modèle épuisé, {card}"'),
    ("M9856", "the card's English in the reasoning of a call refused beyond its share: read back changed (MBC2)", MB,
     'why = f"budget du modèle épuisé, {hit[2]}"', 'why = f"budget du modèle épuisé, {hit[1]}"'),
]
TESTS = {
    "M9852": f"{_B}test_a_vm_s_share_is_three_dollars_a_day",
    "M9853": f"{_B}test_the_card_of_a_detection_the_budget_held_says_what_it_asked",
    "M9854": f"{_B}test_the_card_of_an_exercise_paused_says_what_it_asked",
    "M9855": f"{_B}test_a_grave_held_by_the_budget_keeps_the_words_the_model_reads_back",
    "M9856": f"{_B}test_what_the_model_reads_back_of_a_call_beyond_its_share_is_unchanged",
}
