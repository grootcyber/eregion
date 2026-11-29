### Fixed
- **A card's « to judge ▸ » in a tile's details opens it to judge, in the sky too** (JUG5, #1303; `docs/design/console.md`). On Imladris the link did nothing in the sky: since SKY6 a line of To judge opened its tile's bubble there, and the details' link took that way too, the bubble opening behind the window. A line of To judge has its own action now; the link opens the card and its verdicts, in the sky as in the table.
  - Tests: `tests/unit/test_console_sky_lists.py`, `tests/unit/test_judge_console.py`; mutants M8341–M8343 (`scripts/mutants/JUG5.py`); M4926 re-anchored.
