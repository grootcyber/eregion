### Changed
- **What the dossier read, said on the card** (DOS11, #2030; `docs/design/console.md`,
  `docs/design/dossier-isolation.md` §4.2). Jonathan on the card of ephemeral-b: its dossier's line said « Platform:
  unreadable (1 of 10) » while the dossier had ruled out the backup — no job of the vault at T —, and Happened still
  said « vault_jobs (en_attente) … rien n'en est dit » a quarter of an hour after the dossier read the vault's jobs.
  Decided on a mockup (« Ce que le dossier a lu »), two choices:
  - **the line: the fact, then what lacks.** Each family's lead fact speaks first — the first of its declared order
    that applies, read or empty: « no job of the vault » is a fact, drawn in the text's color, never dimmed —, its
    first sentence; then what the family lacks, counted by state and named when one or two (« · 1 of 10 unreadable
    (guest_context) »), in its worst state's color. Its lead itself missing, the family says its state as before; no
    fact further on speaks in its place. The folded card's line and the chip's title say the same.
  - **Happened: a block « since the decision » under the watch's notes.** Each read the card's enquiry left open
    (`enquete.trous`) faces the dossier's fact that reads the same source on a window that holds the enquiry's, by a
    short table declared in the code (`SINCE`: `vault_jobs` → `backup_job`, `perf_minute_series` → `guest_series`,
    `successful_auth_from_ip` → `ssh_accepted`, each pair checked one by one); a read without one says « not read by the
    dossier » (the vault's activity: the dossier reads the VM's log, never the vault's), a fact still missing says
    « dossier: still waiting » or « dossier: unreadable », never an absence. A fact that reads wider than the enquiry's
    read (`WIDER`: sshd's `Accepted` lines of every address over 24 h, where the enquiry kept the detection's address
    over 5 min) answers when empty; read, it says its reach, never « the IP logged in ». Its header says when the
    dossier settled against the card's last decision (`updated_at` of a card fired again, which replaced its reason and
    its enquiry; else its first): « settled 15 min later »; a card written after the dossier settled: « beside the
    decision · … before », never « since ». No dossier composed, no gap: no block. The watch's text is never rewritten;
    Discord's notice (`dossier_notice.py`) is unchanged.
  - Tests: `tests/unit/test_dossier_console.py`, `tests/unit/test_judge_console.py`; mutants M1471–M1479
    (`scripts/mutants/DOS11.py`); M2252's anchor follows Happened's new line.
