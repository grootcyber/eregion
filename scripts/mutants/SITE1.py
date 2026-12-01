"""SITE1 (#1438; Jonathan 01/12, « on pourrait aussi mettre un screen dans la doc »): Glorfindel's page shown on the
public site and in the README, its captures rendered from the sample bench and the sample's cards. Each mutant takes a
guard back: a card on a VM of no sample — a real one's name — shown on the public site (M9002), the cards written
before the server's refusal, in a HOME that is not its throwaway one (M9003); its relecture: a character no font of
the workstation draws published as a box (M9015). M9002–M9003 and M9015, measured by
tests/unit/test_console_shots_glorfindel.py."""
GS = "scripts/console_shots_glorfindel.py"
CS = "scripts/console_shots.py"
_T = "tests/unit/test_console_shots_glorfindel.py::"

MUTANTS = [
    ("M9002", "a card on a VM of no sample shown on the public site (SITE1)", GS,
     "        if on not in names and on not in groups:\n", "        if not isinstance(on, str):\n"),
    ("M9003", "the cards written before the server's refusal, in a HOME not its own (SITE1)", CS,
     "    reason = serve_refusal(work, os.environ, Path.home(), Path.cwd())\n",
     "    if seed is not None:\n        seed()\n    reason = serve_refusal(work, os.environ, Path.home(), Path.cwd())\n"),
    ("M9015", "a character no font of the workstation draws published as a box on the public site (SITE1, relecture)", GS,
     "    missing = uncovered(shown)\n", "    missing = []\n"),
]
TESTS = {
    "M9002": f"{_T}test_a_card_outside_the_sample_or_with_a_real_identifier_is_refused",
    "M9003": f"{_T}test_the_server_writes_the_cards_only_once_refused_nowhere",
    "M9015": f"{_T}test_nothing_is_written_when_the_page_draws_a_character_no_font_has",
}
