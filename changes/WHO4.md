### Changed
- **A group's line says « outside any window » right after its authors** (WHO4, #2068; Jonathan, 17/12, « Oui,
  maintenant, pour la 0.8.9 »; a follow-up of WHO3's review). On To judge, the line Who of a group of cards
  (JUG7) ended with « ⚠ N outside any window », after its addresses, « ⚠ N new address » and the cards from
  before: on a loaded group the two lines of the line cut it. It now comes right after the authors, the injector's
  purple and its amber side by side; the rest of the line is unchanged. Display only, nothing in `glorfindel/`.
  Mutant M2311, measured by `tests/unit/test_console_who_window.py`.
- **WSUB1's modop says when the console's line « marks nothing » comes out** (WHO4, #2068, a limit of STP3's
  review). The console reads the engine's config, and writes its refusal in its own logs once per refusal since it
  started, only at a reading of `/api/exercises` that finds at least one exercise window (open, in its grace, or
  started since the `since` asked), whatever the injector filtered: with none, it returns before reading it.
  `docs/operations.md`, WSUB1's modop.
