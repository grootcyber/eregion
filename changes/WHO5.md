### Changed
- **A card says which injector made the operation: « injector · Orodruin » or « injector · Stratus engine »** (WHO5,
  #2079; `docs/glorfindel.md`, `docs/design/console.md`). The watch writes `who.injector` on a card of the control
  plane: the name of the injector's line that recognised the caller, from the very reading that gave `known`
  (`glorfindel/caller_who.py`, `_known`), only when `known` is « injector », else "" — several callers included. The
  rest of `who` is unchanged, its keys in their order. Display only: no guard, no mode, no dedup reads it, nothing of
  it reaches the model. The console's purple badge says the name, on the card and as a group's author; a name it does
  not know is shown raw, grey, escaped beside « injector », never green; a card written before has the badge of before.
  - Tests: `tests/unit/test_who_injector.py`, `tests/unit/test_activity_logs.py`, `tests/unit/test_console_judge_who.py`.
