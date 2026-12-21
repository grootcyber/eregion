# Pinned Stratus Red Team binary + warmup assets (R2)

Annatar's second adapter toward a public attack library is **[Stratus Red Team](https://github.com/DataDog/stratus-red-team)**
(DataDog, Apache-2.0; issue #79, R2 — after R1 Atomic Red Team). Where Atomic runs a shell test
**inside a target VM**, Stratus attacks the **Azure control plane**: each technique provisions
its own prerequisites, detonates against the cloud API, and tears them down. Its activity shows
up in the **Azure Activity Log** (`azure_activity`, detection lot AL1); the real bench
measurement of that detection is **ID1 (#281)**, with Jonathan.

**Delivered in the code; one technique proven at the bench.** The adapter (R2a), the build from the
official source (R2BW, SPN1: Stratus Red Team v2.39.0 with no local patch), the offline toolchain
(R2BS) and the sandbox that runs it (the engine and the detonator, the run's mailbox of IPC1) are
on `main`. Nothing carries Stratus but an image
built on the operator's workstation (`make orodruin-push-dev`, below); the published image of
`make orodruin-push` never does, the CI stages nothing. The first real run at the bench (ID1,
#281, with Jonathan) took place on 21/12: the shareable Bastion link, detected 461 s after the
detonation ([#281](https://github.com/grootcyber/eregion/issues/281#issuecomment-7909841072)); its
catalog entry is `proven` since (SPV1, #2147), the others stay `implemented` or `planned`
([`docs/design/stratus-cible.md`](../../docs/design/stratus-cible.md)).

## We call Stratus — we never write offensive logic

The adapter [`annatar/engines/stratus.py`](../engines/stratus.py) is the *only* thing that
resolves a technique, and it only ever **invokes the pinned Stratus binary** by its own
technique id, phase by phase. We do not reimplement any attack. Stratus's own cycle maps onto
the injector interface:

| Stratus verb | injector phase | what it does |
|---|---|---|
| `warmup`   | prepare | provision the technique's prerequisites (Terraform) |
| `detonate` | inject  | perform the attack against the Azure control plane |
| `revert`   | revert  | undo the detonation (where the technique supports it) |
| `cleanup`  | clean up | destroy the prerequisites |

Every phase runs from an **armed Orodruin** and is **journaled before it runs and counted
against the contract cap** ([`annatar/executors/stratus_host.py`](../executors/stratus_host.py),
`Session.before_call`), exactly like the VM executor.

## Fail closed

The adapter refuses, before anything runs:

- a technique id not shaped `azure.<tactic>.<name>` — we run **Azure only** (aws/gcp/kubernetes
  ids, a path separator, an option-looking segment, never reach a process argv);
- a technique id **not on the catalog's closed allow-list** — the `engine: stratus` entries of
  [`technique_catalog.yaml`](../../technique_catalog.yaml) are the contract; an id Stratus knows
  but the catalog does not is not ours to run;
- a Stratus binary whose sha256 is not the one in [`PIN`](PIN) — checked at **every** run.

The **read-only Graph probe** a technique declares (`graph_probe`) verifies the initial state
before `detonate` and after `cleanup`. It is held to a **GET of a Microsoft Graph read path** —
the probe can only read the directory, never change it.

## Offline — Orodruin has no Internet

Orodruin has [no Internet egress](../../docs/design/orodruin-contract.md). Stratus's `warmup`
provisions with Terraform, which would otherwise fetch the Terraform binary and the provider
plugins. `make stratus-build` ([`scripts/stratus_build.py`](../../scripts/stratus_build.py), the only
step with Internet, on the operator's workstation) stages them into `annatar/stratus/staged/`
(gitignored), each verified against [`PIN`](PIN):

- the Stratus binary, built from the pinned submodule, its sha256 the one of the PIN;
- the exact Terraform version Stratus auto-installs (`1.3.10`, read from the submodule), under
  `home/`, so Stratus finds it in the run-scoped `HOME` and never downloads one;
- the provider archives the azure techniques pin (azurerm 4.81.0, azuread 2.53.1) and the one they
  use without declaring it (random 3.6.3), in a filesystem mirror; the adapter points
  `terraform init` at it offline via `TF_CLI_CONFIG_FILE` (a `provider_installation {
  filesystem_mirror { … }; direct { exclude = ["*/*"] } }`) and `TF_PLUGIN_CACHE_DIR`
  (`annatar/engines/stratus.py::airgap_env`).

`annatar/Dockerfile` copies the staging whole to `/opt/stratus/`. **Only `make orodruin-push-dev`
carries it to Orodruin**: it builds the image here and loads it there. `make orodruin-push` loads
the image the CI published, built from a tree where nothing is staged. `make build` builds the same
Dockerfile for this workstation's own use, with whatever is staged; it sends nothing.

## The SBOM and the scan (SBM1, #1982)

`make stratus-build` ends with [`scripts/stratus_sbom.py`](../../scripts/stratus_sbom.py) `prove`,
which writes two proofs beside the staging (the image carries them at `/opt/stratus/`):

- **`stratus-sbom.spdx.json`**: the SBOM, SPDX JSON, by the pinned syft (the one the publication
  trusts, `scripts/published_image.py`). It lists the Go modules of the Stratus binary, of Terraform
  and of each provider, plus one package per pinned piece (the Stratus commit, Terraform, each
  provider) with its version and the sha256 of the PIN, verified again before it is written.
- **`stratus-scan.json`**: the scan, by the pinned grype (`scripts/image_cves.py`), its database
  updated in a step of its own, never during the scan. It says its UTC time, grype's version, the
  age of the database, the sha256 of every file staged (the SBOM among them) and the verdict.

**What refuses** (Jonathan's decisions of 17/12): only **the binary we build** (`stratus`, its Go
standard library and its modules) refuses, on a vulnerability rated High or Critical fixed upstream
(a fixed version published). `make stratus-build` then fails, names each one and says what to do:
move the pin (a Stratus Red Team release whose `go.mod` or Go toolchain carries the fix, « Pour
upgrader » in the PIN). A vulnerability without a fix never refuses. A scan that does not read
(no matches, a match whose binary is not said, a severity of an unknown word, no database date)
refuses. The judgment of a match is the release gate's (`image_cves.readings`), not a copy; so is
its limit: a fixed vulnerability that grype rates `Unknown` (or `Negligible`, `Low`, `Medium`)
never refuses, it is counted with the binary's other matches (`ours_other` in the report, every
one listed).
Terraform and the providers are **listed, never refused** (below): their count, then the most
serious named, in the build's output and every one of them in the report.

**Whose binary, failing closed.** Each match is placed by its path: `/stratus` is ours,
`/home/terraform` and the folder of each provider `inventory` found are the chain's; any other
path makes the report unreadable, as does an SBOM that places no package at `/stratus`, and the
staging itself refuses any file `stratus_build` does not stage. A fixture cut from a real grype
v0.121.1 output (`tests/fixtures/grype_stratus_chain.json`) pins the form of those paths.

**A dated acceptance** (Jonathan's decision of 17/12):
[`accepted-vulnerabilities.json`](accepted-vulnerabilities.json) lets a refusal of the binary
through while no Stratus release moves it. Each entry names one vulnerability id, one package and
one version, the sha256 of the binary in the PIN, the reason, the day accepted and the day it
expires, **30 days at most**. It holds for the Stratus binary alone (Terraform and the providers
never refuse), for that sha only: a new pin drops every acceptance. A file that does not read
(a field more or less, another sha, more than 30 days, a day still to come, an entry twice) refuses before any tool
runs. The scan lists what it accepted, with its expiry, apart from what refuses, and the gate
refuses once an acceptance the scan relied on has expired, whatever the scan's age. The gate reads
the expiry copied into the scan, not the acceptances file: an acceptance a PR withdraws still holds
until the next `prove`, 7 days at most. The file is
reviewed as code: an acceptance that expires is met by moving the pin, or renewed by a reviewed
PR, never extended in place. On 17/12: `GO-2026-7051` (`golang.org/x/net` v0.63.0) and
`GHSA-fpmh-frq8-7rj8` (`github.com/klauspost/compress` v1.19.2), both until 2027-01-16.

**The gate before the image.** `make orodruin-push-dev` runs `scripts/stratus_sbom.py gate` before
its `docker build`, and refuses unless the staging carries an accepted scan, **at most 7 days old**
(`MAX_SCAN_AGE`: seven days exactly pass, one second more refuses; a date ahead of the clock
refuses), naming the sha256 of every file staged today. A file changed, added or removed after the
scan refuses; rerun `make stratus-build`. A staging with nothing in it (no Stratus) is not checked:
the image carries none; a staging with files whose scan does not name `stratus` refuses.
`make build` and `make build-annatar` do not go through the gate: the image they build stays on
the workstation, passive (no armed contract outside Orodruin), and goes nowhere.

**Local only** (17/12): nothing of this runs in CI, which stages no Stratus. Building or scanning
the chain in CI, and signing the injector image, are left for later.

## Terraform 1.3.10 and the providers: we follow upstream

Stratus fixes the Terraform version in its code (`TerraformVersion = "1.3.10"`,
`v2/pkg/stratus/runner/terraform.go`) and auto-installs that one; the techniques pin their
providers. Moving Terraform would need a patch of Stratus, and we carry none (SPN1, #2005). We
follow upstream: Terraform and the providers move when a Stratus release moves them.

Terraform 1.3.10 was built with Go 1.19.6 (February 2023) and carries old dependencies; the
providers were built with Go 1.21.3 (azuread 2.53.1), 1.22.7 (random 3.6.3) and 1.26.5
(azurerm 4.81.0). Measured on 17/12 with the pinned syft v1.51.1 and grype v0.121.1 (database built
2026-12-17), on the archives of the PIN, sha256 verified: 320 matches, every one with a fix
published but one.

| Binary | Critical | High | Medium | Low | Unknown |
|---|---|---|---|---|---|
| terraform 1.3.10 (stdlib go1.19.6, x/crypto 0.5.0, x/net 0.5.0, go-getter 1.6.2, grpc 1.47.0…) | 15 | 73 | 56 | 1 | 1 |
| terraform-provider-azuread 2.53.1 (stdlib go1.21.3) | 6 | 39 | 33 | 3 | 0 |
| terraform-provider-azurerm 4.81.0 (stdlib go1.26.5) | 2 | 23 | 7 | 1 | 0 |
| terraform-provider-random 3.6.3 (stdlib go1.22.7) | 5 | 31 | 24 | 0 | 0 |

Why it is listed and not refused (17/12): we cannot move them without patching Stratus, and they
run only inside the Stratus sandbox on Orodruin, with no Internet, against the dedicated
subscription. Which of these vulnerabilities a `warmup` or a `cleanup` can actually reach is not
measured; the list is what the scan says at each build, and the threat model lists it as open
(« Ouvert » of its Orodruin part, [`docs/design/modele-de-menace.md`](../../docs/design/modele-de-menace.md)).

The binary is never committed to the repository.
