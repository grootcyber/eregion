### Changed
- **The relectures' remarks of JUG9, JUG10 and SKY22** (JUG11, #2032; `docs/design/console.md`). **« ▸ all » only
  where a note is cut**: two lines depend on the window's width (a 34" screen, half of it), so the page measures the
  watch's notes once drawn and again on a resize; where every note holds in its two lines, no « ▸ all » that would
  show nothing more (`_jcNotesFit`, `_jcFitSoon`); in full, or not laid out (a tab hidden), as drawn. **An
  explanation with a space or a line feed on its edges** that the reason holds is said once, in a card and in a
  tile's details (`_jcFact`, `_cardBody`). A limit pinned by a test: a quotation holding « . — » then a capital is cut
  there too, its text whole and in order. The comment of the sky's satellites (`infra_sky.js`): those that serve no
  body go together at one end of the arc.
  - Tests: `tests/unit/test_console_judge_card.py`; mutants M1602–M1605 (`scripts/mutants/JUG11.py`; M1603 the
    pendant in `glorfindel.js` of M7955).
