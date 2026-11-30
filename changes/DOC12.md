### Changed
- **The ROADMAP says the 0.7 as it comes out, and the proof in production after the 1.0** (DOC12, #1354; `ROADMAP.md`). No code changes.
  - The proof in production (J1, J2: shadow mode, non-destructive detection, the sentinel VM) moves after the 1.0, like the three other criteria that need a real fleet (the maintainer's decision of 30/11). The 1.0 is proven on the bench and by the tests; the proof stays open and is ticked only once observed.
  - The 0.7 line says what is on `main` since `v0.6.14`, CFG5, MAN7, FLK7, ENQ6b, CTR1 and CTR2 among it; ENQ6b stays off by default, switched on only after the harness's session and the maintainer's end-to-end run.
  - The 1.0 criterion « public contracts frozen and versioned » links to `docs/design/contrats-publics.md` and says where it stands: the design and the register are done (CTR1, CTR2), CTR3 to CTR6 are to come, the freeze is at the release 1.0.0.
  - Tests: `tests/unit/test_docs_budget.py`, `tests/unit/test_doc_anchors.py`, `tests/unit/test_manuel.py`, `tests/unit/test_readme.py`, `tests/unit/test_release.py`.
