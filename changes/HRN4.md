### Added
- **A fixed anchor for the harness's attestation: the 1.0's** (HRN4, #1500; `docs/operations.md`, "Rafraîchir
  l'attestation, le verrou inchangé"). `make harness-anchor REF=<a release tag> [PINNED=…]` writes
  `requirements/harness-anchor.json`, to be committed: the release's tag and the sha256 of the harness
  attestation it carries, believed signed by the maintainer's key as the previous one. It is designated once:
  it never replaces an anchor already there, and once the release in service carries it, a checkout without it
  or with another one refuses to refresh — the latest release too, so a `BASE=` older than the designation
  never judges without it. An anchor file of another schema is said unreadable, never "unchanged"; `--anchor`
  with `--refresh` is refused. No model call, free.

### Changed
- **The refresh (`make llm-compare … ATTEST=1 REFRESH=1`) is judged against the previous signed attestation
  and the fixed anchor** (HRN4, #1500). A drift from either one writes nothing, the cases named; the tolerance
  of the deployment's rule no longer adds up from one refresh to the next. Until an anchor is designated, the
  refresh says so before the paid call and at the end, and is judged against the previous one alone. A run that
  shares no case with the previous one or the anchor writes nothing, said with the other reasons, never sent back
  to the two-lock mode (the lock is unchanged).
- **A case new to the harness enters the reference only right on every draw** (HRN4, #1500). It was said, never
  judged; now one draw that misses its expected action (the `floor` case, at the next refresh) writes nothing
  and names it.
  - Tests: `tests/unit/test_harness_refresh.py`; mutants M9655–M9662, M9671–M9674.
