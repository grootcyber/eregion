# Usage profiles

[← Back to the README](../../README.md)

Eregion is self-hosted, on your machine or in a VM of yours. **Glorfindel is always there**: it is the product. A profile is what you add to it. Annatar and Gothmog never run without it: they check its watch is alive before acting.

Each profile has a `docker compose` profile, a Make target and a page in [`docs/profils/`](../profils/README.md) (in French).

| Profile | The question | Runs | Start |
|---|---|---|---|
| Discover | be defended first, in observation | Glorfindel (watch + console) | `make profile-discover` |
| Does my detection work? | is a real attack seen? | + Annatar | `make profile-detection` |
| Does my infrastructure hold? | is a fault lived through? | + Gothmog | `make profile-resilience` |
| Proven defense | the proof at any time (like Imladris, formerly H0, the bench's hosted Glorfindel) | everything | `make profile-proven` |
| Several teams | one defense per team, nothing mixed | one Glorfindel per team | `make team-start TEAM=<name>` |

**Where the injectors act.** They act only from an armed Orodruin, the disposable host of the injectors. On your machine they stay passive: validate, list, `--dry-run`, and `gothmog preflight`.

**Each component runs alone in CI.** This is a technical separation, not a product sold alone. Glorfindel, Annatar, Gothmog and the shared core are each tested with the other components absent ([`components.yml`](../../.github/workflows/components.yml), `make components-check`).

[← Back to the README](../../README.md)
