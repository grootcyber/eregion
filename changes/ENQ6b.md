### Added
- **What the enquiry's base learned, shown to the model behind `GLORFINDEL_ENQUIRY_LEARNED`, off by default**
  (ENQ6b, #1349; `docs/design/enquete-raisonnee.md` §5.4, §13; `docs/raisonnement.md` §10.6; `docs/operations.md`,
  « L'enquête en production »). Off (unset, empty or `off`): the model is shown the seed, to the byte, and nothing
  of the base is read. On, in `loop` only: the base is read once per cycle and kept in the cycle's enquiry, and
  the enquiry's turns and the decision are shown the same sheet — each hypothesis's learned state, and one line
  that sums up only the sources that can change a state, the bench and a human verdict, each with its count and
  its last date (« contradicted by 2 human verdicts, last 2026-11-28 »), at most 120 characters. Never a weight
  nor a weighted sum; nothing of the model, of the guest, of the code on the guest's rows nor of the dossier; a
  lesson that relaxes without a human's accord is not counted. The client's layer accepted for this VM and this
  rule, in force, is shown under its own title with its deadline (« accepted by a human until <date>; on a grave
  technique it never relaxes the containment »); the extended floor V-11 still reads neither. Nothing free from
  the store reaches the model. Any other value is refused at the start, and the watch does not start. The
  harness's session plays it with `make llm-compare … ENQUETE=1 LEARNED=1`; it is switched on only after that
  session and the maintainer's end-to-end run.
  - Tests: `tests/unit/test_enquiry_learned_model.py` (mutants M8673–M8684, `scripts/mutants/ENQ6b.py`).
