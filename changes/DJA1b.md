### Changed
- **The breaker of the actions: the production sentinel counts to the real** (DJA1b, #1386; the maintainer's
  decision of 30/11; `docs/glorfindel.md`, « Le disjoncteur des actions »). An isolation or a block gone alone
  on a VM of the zone `production` counts to the real, whatever its source, by the model's budget's own rule
  (PRT2: an exercise is believed only on the bench or the twin); a zone unread or unreadable counts to the
  real. Elsewhere, the two counts of DJA1 are unchanged. The card says « an exercise counted to the real »,
  and TO JUDGE files it with the real's cards.
  - Tests: `tests/unit/test_action_breaker.py`.
- **Each alert of the breaker says its perimeter** (DJA1b, #1386). `action_breaker_tripped` says « the whole
  fleet » for the real and « the exercises » for the exercises, in Discord, the webhook and the console.
  - Tests: `tests/unit/test_action_breaker.py`.

### Fixed
- **A breaker's card is bound to its trip** (DJA1b, #1386). Approved after another trip opened, it runs its
  own action but gives nothing back to the incident of the new trip, and the approval's answer says so; its
  other held actions do not go, they are judged again under the current trip.
  - Tests: `tests/unit/test_action_breaker.py`.
- **An unreadable breaker state is said** (DJA1b, #1386). When the state is written over and the cards
  already tried are lost, the alert and the cards say « the breaker's state was unreadable: a new approval is
  needed »; nothing resumes without it.
  - Tests: `tests/unit/test_action_breaker.py`.
