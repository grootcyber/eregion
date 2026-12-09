### Fixed
- **The mutant the 0.8.3 gate saw survive is caught again, on the line that decides a name's anchor**
  (SRV2, #1920; `docs/design/preuves.md`). M8998 (DETECT's two names at the top centred on each, so
  that they touch) mutated the anchor `build()` passes to `label()`; since SKY17, `keepClear()` rewrites
  every name's anchor from its places right after `build()`, so that anchor never reached the screen and
  `test_detect_s_two_names_apart_one_alone_at_the_top_centred` no longer saw it. It is caught on v0.8.2
  and on SKY15, survives from SKY17 on. Re-anchored on the decision itself (`const side = …`), whose
  value also feeds the places `keepClear()` reads: the same test is red under it, green on the code. No
  mutant retired, no survivor listed, no oracle relaxed; nothing of the console changed.
  - Mutant: M8998 (`scripts/mutants/SKY11.py`), measured with the gate's seed (326279132, 500
    sequences, two rounds): caught.
