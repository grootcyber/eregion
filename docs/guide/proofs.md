# How we prove it

[← Back to the README](../../README.md)

A claim such as "the VM is isolated" must be true, not likely. Each layer of evidence sees what the others can't — the full picture, with what each layer has found, is in [`docs/design/preuves.md`](../design/preuves.md) (French).

```mermaid
flowchart BT
    U["Unit tests<br/>~12,000, 6 min"]
    I["Property-based invariants<br/>in-memory Azure, a moving world,<br/>faults, two writers at once"]
    M["Mutation check<br/>real past bugs re-injected"]
    L["Cross-process locks<br/>real flock"]
    B["Celebrimbor bench<br/>Azure and Terraform behaviour measured"]
    C["azurerm canary<br/>daily on 3.x, 4.x, 5.x"]
    R["Real runs<br/>6 TTPs, measured RTO"]
    U --> I --> M
    L --> I
    B --> C
    B --> R
    classDef data fill:#e9edf3,stroke:#8a96a8,color:#18212b
    classDef blue fill:#2f6fd6,stroke:#1d4a9a,color:#ffffff
    classDef guard fill:#f2b33d,stroke:#b07a12,color:#2b1d00
    classDef azure fill:#7b5cd6,stroke:#4f3a99,color:#ffffff
    classDef human fill:#2e9e6a,stroke:#1d6b47,color:#ffffff
    class U,L data
    class I blue
    class M guard
    class B,C azure
    class R human
```

- **Invariants** — fourteen properties checked after every step of thousands of random sequences: never more reachable than designed, the customer's configuration never changed by Glorfindel (also checked by author, from a journal of every API write), no success claimed on a falsehood, no effect on another VM, the local state always agreeing with Azure, two concurrent writers ending as if one ran after the other, a vanished block put back or reported… The oracles are the test's own — what was released, lost or written, and when — never the markers the code leaves. 500 sequences per push, 10,000 every night.
- **Mutation** — the invariants caught 1 of 17 re-injected bugs before the customer's world moved in the fake Azure; they catch nearly all of them now. A **control set** of 16 plausible bugs, never used to shape the tests, measures how well the suite finds bugs it was not taught: 3 of 16 caught when it was introduced, 10 of 16 now. Over thirty defects that no code review had seen were found this way, and fixed — the worst one emptied the shared quarantine NSG on a second release.
- **Measurement first** — no Azure or Terraform behaviour is assumed: it is measured on the bench (e.g. DNS and IMDS reachable from an "isolated" VM, `terraform apply` not reverting a NIC's NSG swap), and the canary re-checks the provider every day.

## Tests

```bash
make install          # the locked dependencies, hashes checked (requirements/dev.txt) — as CI and the image
pytest
# ~12,000 tests (about six minutes) — 0 Azure calls, 0 LLM calls, 0 writes to ~/.glorfindel
GLORFINDEL_INVARIANT_EXAMPLES=5000 pytest tests/unit/test_invariants.py   # deep run (~8 min)
python scripts/mutation_check.py --examples 500 --rounds 2                # measure the invariants
python scripts/mutation_night.py --list                                   # the mutants only a machine kills, by night
```

The suite is hermetic by construction: `tests/unit/conftest.py` redirects every `~/.glorfindel` path to a temp directory and ignores any local `glorfindel-config.yaml`, and the run fails if a test writes in the repository's folder (a `runs/` left at the root, say), from collection on. What that guard sees, what it does not (a C library's writes once a file is open, a subprocess below the root) and its limits (another process creating a file at the root of the main checkout fails the run wrongly; a `TMPDIR` or `--basetemp` inside the repository; only `tests/unit/` is guarded) are in the docstring of `nothing_written_in_the_repository` and in `docs/operations.md`. CI (`.github/workflows/ci.yml`) installs the locked dependencies (`requirements/dev.txt`, every file checked against its hash — the Glorfindel image installs `requirements/glorfindel.txt`, the injectors' image `requirements/annatar.txt`, the same versions; `make lock` regenerates them, `docs/operations.md`) and runs `ruff check` + `pytest` on Python 3.11 and 3.12, plus the state and identity tests on macOS (case-insensitive file system). When a pull request touches what goes into an image, `.github/workflows/images.yml` builds Glorfindel's image and the injectors' (never pushed) and checks inside each, without network: `--version`, the imports the preflight of Imladris (formerly H0) checks, the example config under the strict reading (`make images-check` locally; `docs/operations.md`, « La CI des images »). On the head of every push to `main`, `.github/workflows/publish.yml` publishes both images to GHCR (`ghcr.io/grootcyber/eregion-glorfindel`, `-annatar`, public), proven before the push, with a SLSA provenance and an SBOM attested and a keyless signature (sigstore, GitHub's OIDC). Imladris's CD no longer builds: it pulls the release's image by its digest once cosign has verified that it was signed and attested by that workflow, on `main`, at the release's commit; Orodruin gets the injectors' image verified the same way on the operator's machine (`docs/operations.md`, « Les images publiées »).

**Invariant tests** (`tests/unit/test_invariants.py`, Hypothesis): random customer networks in an in-memory Azure (`tests/unit/fake_azure.py` — NSG evaluation, policies, regions, case-insensitive names) and random sequences of isolate / release / block (VM and perimeter) / unblock / reassert / verify / `reset --from-azure`, with faults anywhere — a throttled call or API, a crash before a write or after it, a lost role (every write refused), a full disk — while the customer's world moves: rules added, narrowed or removed, an NSG deleted, an IP changed, a policy set, a VM deleted, a `terraform apply`, a NIC redeployed, a VM created on a deleted VM's address, Glorfindel's own rules or tags edited by hand (narrowed, or turned into an allow, moved behind a customer allow, given another protocol or target), another host writing a NIC right after Glorfindel did, an isolation left by an older version, the configuration changed or unreadable, the clock moving on, the local state lost. Fourteen properties must hold whatever happens: no VM more reachable than its owner designed it; the customer's configuration is what the customer last wrote, and Glorfindel only writes what is its own; no success claimed on a falsehood (every verification is checked at every step); an operation on one VM changes nothing for another (homonyms included); the reassertion never opens anything; one state file per VM; from any state, release brings every VM back to its design, or keeps it in quarantine and says what is unknown; what an operation leaves on Azure is in its state; a release that has started is never undone; the configuration is honoured; two operations at once end as one after the other; a VM of another subscription is never acted on; a vanished block is put back or reported; an orphan rule cutting a live VM off is reported, then taken off by the watch's pass when that VM runs in `non_disruptive` (a card only in `human_only`) — nothing else moves, and after it every live VM is back to its design. 500 sequences per push (failing sequences found at night are replayed first), 10,000 every night on Linux and macOS (`.github/workflows/invariants.yml`); the sequences found are kept as fixed examples (`tests/unit/test_invariant_regressions.py`).

**Mutation check** (`scripts/mutation_check.py`, weekly in `.github/workflows/mutants.yml` for the mutants whose target runs an invariant machine and the control set (CI10b), red as soon as a counted mutant survives a round outside the known survivors, each with its written reason — CI6e): re-introduces, one at a time, 41 bugs Glorfindel really had and checks the invariants catch each of them — plus, for each lot since the eighth pass, the bugs its specification names, measured by that lot's own tests (the six of the inscription, O0, and the two of the `CLAUDE.md` budget, DX1: all caught). At the push budget, 22 are caught by the random sequences in every round and the others by their fixed sequence at every push (one is covered by a unit test, two are equivalent since the code changed). `--control` measures the 16 bugs of the control set, never used to shape the generation: 10 caught in every round. Before each release, the **release gate** (`.github/workflows/release-gate.yml`, CI6) runs every test with 2 000 invariant sequences, every mutant at 500 sequences, control set included — two rounds where chance plays (Hypothesis, the races), one elsewhere, the CD's mutants on the tests that catch them (`scripts/mutants/narrowed.json`, `--narrow FILE`; CI10a) — in shards cut on the durations the gate measured (`--shard K/N`, then `--total`; `scripts/mutants/durations.json`, `--update-durations`, `--plan N`), the Terraform tests, and macOS, which informs and never blocks (the total no longer waits for it, CI10b); `make release-draft` refuses until it is green on main's tree (`docs/operations.md`, « La porte de release »). Every night, `.github/workflows/mutants-night.yml` measures a seventh of the mutants only an invariant machine kills (`scripts/mutation_night.py`: those whose target reaches a machine's test and nothing else, or whose fixed tests miss them) at the gate's 500 sequences on three seeds drawn, says each `CAUGHT n/n`, `flaky` or `SURVIVES`, and opens an issue for a fragile one with the command that replays it (MUT7; `docs/design/preuves.md`, « Les mutants fragiles, de la nuit à la séquence figée »).

Coverage: the 10 LangGraph nodes (incl. confirm_facts and the propose_detection_rule branch), routing rules, signal schema, safety guard, YAML parser, ChromaDB memory, CLI escalation flow, detection rules (RulePoller + auto-apply + eviction), proposed rules lifecycle, grounded detection authoring, campaign planner/synthesizer/runner + replay, audit readiness checks, GlorfindelConfig + ExceptionConfig, AssetRegistry + DiscoveryService (replace-on-refresh, self-evicting threads), PostureChecker (dedup, re-escalation).

[← Back to the README](../../README.md)
