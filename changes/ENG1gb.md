### Changed
- **Glorfindel watch startup, logs and channel diagnostics in English** (ENG1gb, #1449). The S6 ceiling drops from 179 to 94. The reader accepts existing and new channel records. The dossier status values and the channel rate counter key keep their original spelling.
  - Tests: `tests/unit/test_watch_loop.py`, `tests/unit/test_runs_channel.py`, the console and bot channel tests, and the cycle and enquiry fingerprints.
  - Mutation: M773, M3002, M3142, M3146, M3226, M5301, M5445, M5703, M6273, M6275 and M7005 retain their original faults with English anchors. M9023 checks that the console deduplicates link refusals in both languages.
