### Changed
- **A card of the control plane says who made the exercise** (WHO3, #2063; Jonathan, 17/12, on a mockup, « Qui a
  fait l'exercice », A; `docs/design/console.md`). Since WHO2 and WSUB1 the watch writes, on `who`, whether an
  injector made the operation (`known: injector`) and, when an exercise window covered it but the card stays real, a
  mark and the window (`who.window`: its run and why). The console showed these as raw grey words (« injector »,
  « not_by_injector », « unknown to this page »), the run and the reason only in the grey phrase, unfolded. Now:
  **« injector »** in purple, never green — a fact, not a verdict, like the operator's blue; **« ⚠ not the
  injector »** and **« ⚠ not the Stratus engine »** in amber for the marks `not_by_injector` and
  `not_stratus_exercise`; folded, a line **window** under Who when the watch wrote one: the run, a link to its page,
  and the watch's phrase as it wrote it (its key, raw, when it wrote no phrase) — kept in the sky's narrow list, as
  Who is. **« ⚠ outside any window »** in amber when an injector made the operation and no window covered it: the
  watch's `known` is « injector » (one caller), the cycle's source is `real` and no window is said — an injector's
  identity used out of its window. The console computes it (`eregion_console/who_view.py`, `who_outside` on
  `/api/to-judge` and `/api/state`), from the card's own source or, on To judge, from its line in the store; an
  exercise, a window said or a source unreadable (`unknown`) say nothing. To judge's group line names an injector
  the same way, and says « ⚠ N outside any window » in amber, its cards that say it. Display only. The console does not say which injector (Orodruin or the Stratus engine): the name is
  only in the card's phrase, which it never reads; the window's phrase says « on its subscription » for the engine.
  - Tests: `tests/unit/test_console_who_window.py`, `tests/unit/test_console_judge_who.py`,
    `tests/unit/test_who_view.py`; mutants M2162 to M2168 (`scripts/mutants/WHO3.py`).
