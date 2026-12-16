### Changed
- **A duplicate judged without opening it** (UND2, #2044; Jonathan, 16/12, on a mockup, « Un doublon jugé seul »;
  `docs/design/console.md`). A card « Detection not decided by the model » said neither the address, nor whether it
  logged in, nor what was decided before. From the facts the watch now writes on it (UND1, `rows`, `rows_omitted`,
  `rows_since`, `dedup_of`), it says, folded or not, **two lines under its head**: **source** — the address, its failed
  attempts, the login the correlation saw (« logged in: account, method, time » in red with « account maybe
  compromised », « login not checked » in amber, « no login from it seen (checked) » in grey); several addresses,
  **one line that sums them up** (Q2: B): how many, their attempts, the logins seen and not checked with their
  addresses named, those with none counted — unfolded, each address on its line at the head of Happened, the graver
  first; **decided** — when (« 93 s before » the latest detection when it was a duplicate, else its time), for which
  address, its action and whether it ran, « ▸ its card » (its VM's window, on it) and its verdict; « another address »
  in amber when the decision was about another address. The card decided is found by its id or its signal among the
  page's cards, else by the console's server in the store (`eregion_console/undecided_view.py`, `dedup_card` on
  `/api/to-judge` and `/api/state`, the store read only when a card carries `dedup_of`); found nowhere, « its card:
  not found », grey, never a link. Never a number that is not true: a decision's time outside the day before the
  latest detection says « at a time not placed »; a watch restarted during the card's life says « since HH:MM:SS
  UTC », never a total. Facts, never a verdict. A card from before UND1 is drawn as before
  (`eregion_console/static/judge_undecided.js`).
  - Tests: `tests/unit/test_console_judge_undecided.py`, `tests/unit/test_undecided_view.py`; mutants M2378–M2381
    and M2395 (`scripts/mutants/UND2.py`); M2252, M2254 (JUG10) re-anchored.
