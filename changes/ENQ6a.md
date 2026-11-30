### Added
- **The enquiry's base learns from what happened, and shows it to the human only** (ENQ6a, #1312;
  `docs/design/enquete-raisonnee.md` §3.3, §3.4, §8; `docs/raisonnement.md` §10.5). The watch alone appends
  events to `~/.glorfindel/enquiry/knowledge.sqlite`, never rewritten: at the end of a cycle with an enquiry, the
  model's citations (0.1, never counted) and the code's verdicts, weighed by the weakest author of the readings
  they rest on (0.5 the platform's, 0.2 the guest's or an unknown one); at its housekeeping, a verdict per
  hypothesis and a card's verdict read as the truth it says (0.8), an exercise card whose proposed verdict was
  confirmed (the bench, 1.0) and the dossier's vault job (F1a, by its author). Only the bench and a human change a
  hypothesis's state; a fact of the guest, the model and the code's verdict on the guest's rows never do. On an
  exercise's card no human word is a lesson, neither its card verdict nor a verdict on one of its hypotheses: an
  exercise never teaches that it is an exercise. A word withdrawn (back to « unsure », a hypothesis no longer
  settled) is said as a withdrawal that takes the former word's place, never counted, and the card of a lesson
  whose verdicts were withdrawn is closed. The learned states are on the card and in the console
  (`/api/enquiry/learned`, read only); the model is still shown the seed, its message bound to the byte with a
  base that learned (ENQ6b brings the rest, after its harness session and the maintainer's end-to-end run).
  - Tests: `tests/unit/test_enquiry_learning.py` (mutants M8410–M8419 and M8456–M8459, `scripts/mutants/ENQ6a.py`).
- **A verdict per hypothesis, in the console and on Discord** (ENQ6a, #1312). Right, wrong or unsure on each
  hypothesis a card's enquiry shows, in its own field (`hypothesis_verdicts`), by the cards' path
  (`glorfindel/hypothesis_verdict.py`) — never a write to Azure; the card's verdict, the report and the memory
  unchanged. The console's three buttons per hypothesis, in a VM's details window; the bot's field (at most 1,024
  characters) and menu (`glorfindel/bot_hypotheses.py`, out of `bot.py`), the card's signature carrying the
  verdicts per hypothesis when there are some. Escaped everywhere.
  - Tests: `tests/unit/test_enquiry_learning.py`.
- **What relaxes is proposed, by its two paths** (ENQ6a, #1312; `glorfindel/enquiry/relache.py`). Only a human
  verdict or the bench proposes. A general lesson (the bench's) becomes the text of a PR on the seed, shown in the
  console, never pushed; a lesson proper to the environment (human verdicts on one VM's cards for one rule)
  becomes a card of the client's layer (`lesson_proposal`), narrow — one VM, one rule, one hypothesis — and dated
  (7 days proposed, 30 at most), accepted in the console, held again to its narrowness and its deadline whenever
  it is read. Tightening applies alone, relaxing is always confirmed; a grave technique is never relaxed: the floor
  that proposes the containment reads neither the base nor the layer.
  - Tests: `tests/unit/test_enquiry_learning.py`.
