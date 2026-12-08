### Fixed
- **A blank in `TOPO` is refused like an empty element, before terraform and before the subscription
  guard** (EPH1b, #1887; `docs/operations.md`, "Les VM jetables du banc (EPH1)"). make splits the list
  of topologies on every blank (a space, a tab, a newline, and `\r`, `\v`, `\f`), the recipes' awk on
  commas alone. `TOPO=$'ephemeral\t'` passed the check of EPH1, which looked for a space only: it gave
  the `-target`s of `ephemeral`, but `topo_filter=["ephemeral\t"]` turned the topology off, so with the
  disposable VMs alive, the targeted `celebrimbor-up` planned their destruction. The check now asks that
  `TOPO` be exactly its words joined by single commas; otherwise `celebrimbor-plan|up|down|init` refuse,
  with no `terraform` and no `az` call. From the environment, a leading blank is refused too (on the
  command line, make strips it itself). The refusal names a tab and a newline (`<tab>`, `<newline>`), and
  says that an element is empty or blank and the command would lose its targets.
  - The texts of Imladris's ephemeral list (`infra/glorfindel-host/variables.tf`, its README, `main.tf`,
    its terraform test, the manual's brick) no longer say that no name is committed: the committed
    example carries the two names of the public Terraform; the filled list holds only on the operator's
    workstation, for the bench, and the CI and every other plan keep it empty.
  - Comments and docs: `terraform state list` takes no lock (the word removed from its failures); an
    empty state exits 0 with nothing, measured (terraform 1.14.9, local backend); the comment of
    `celebrimbor-noise-*` no longer says that a full apply removes Glorfindel's rules from the shared NSG
    (it ignores `security_rule` since NSGB1).
  - Tests: `tests/unit/test_bench_ephemeral.py` (the fake `terraform` and `az` record no call, by
    argument and from the environment), `tests/unit/test_glorfindel_host.py`; mutants M6025 to M6027
    (`scripts/mutants/EPH1b.py`).
