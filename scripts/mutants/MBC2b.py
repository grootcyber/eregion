"""MBC2b (#1644; the two cards MBC2 left in French): the card of the provider's limit (`Ledger._slowed`, card
`provider_limit`, and a grave's wait) says it in English, and an ordinary held by the code (`_ordinary_hold`) says in
English on its steps what its reason says — its reason itself, which the model reads back in the cycle's outcome,
French to the byte, as the code's path of a grave slowed by the provider. Each mutant takes a piece back: the card of
the provider's limit in the code's French (M9892), the card's English in a slowed grave's reasoning, read back by the
model (M9893), the ordinary's steps the snapshot's again (M9894). M9892–M9894, measured by
tests/unit/test_model_budget.py."""
MB = "glorfindel/model_budget.py"
_B = "tests/unit/test_model_budget.py::"

MUTANTS = [
    ("M9892", "the card of the provider's limit in the code's French again (MBC2b)", MB,
     'return Verdict("card", why=said, card="provider_limit")',
     'return Verdict("card", why=f"limite du fournisseur du modèle atteinte ({self._strikes} fois de suite) : la '
     'watch ralentit encore {left} s", card="provider_limit")'),
    ("M9893", "the card's English in a slowed grave's reasoning: what the model reads back changes (MBC2b)", MB,
     "decision=_Decision(keys=keys, share=0, envelope=envelope, refused=read_back))",
     "decision=_Decision(keys=keys, share=0, envelope=envelope, refused=said))"),
    ("M9894", "an ordinary held by the code has the snapshot's steps again, no word in English of why (MBC2b)", MB,
     'd["suggested_steps"] = list(_ORDINARY_STEPS)', 'd["suggested_steps"] = list(d["suggested_steps"])'),
]
TESTS = {
    "M9892": f"{_B}test_the_card_of_the_provider_s_limit_says_it_in_english",
    "M9893": f"{_B}test_what_the_model_reads_back_of_a_grave_slowed_by_the_provider_is_unchanged",
    "M9894": f"{_B}test_an_ordinary_held_by_the_code_says_it_in_english_its_reason_read_back_unchanged",
}
