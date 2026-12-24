### Fixed
- **A test of the mutation harness no longer goes red because the machine is busy** (TPS1, #2203). `test_every_mutant_of_the_tree_applies_and_says_a_reason_it_reads` bounded the clock at 30 s: on a loaded runner it took 30.6 s where an idle machine takes 4, and `main` was red on a commit that had nothing to do with it. The bound, still 30 s, is now on the process's own computing time: on one core shared with six busy loops, 96 s by the clock, 8.5 s of computing.
  - Tests: `tests/unit/test_mutant_anchors.py`.
