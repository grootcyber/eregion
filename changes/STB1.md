### Added
- **`make imladris-status` says the model's budget as the watch holds it on the VM** (STB1, #1962;
  `docs/operations.md`, « Le budget du modèle dans la watch »). A short section, read on the VM over the status's ssh,
  in the watch's container, read only (`eregion_console/budget_status.py`, the console's own reading): each envelope's
  spend today against the bound the watch wrote, the graves' reserve and what is left of it, the essential VMs that
  draw on it, the breaker open (since when, what it holds, a VM's or a campaign's share spent) and the provider's
  limit reached today (its HTTP status and its kind, never the provider's text). A count absent, of a day before
  (« no call counted by the watch yet today », the day's journal not read), unreadable or of another form is said,
  and the rest of the status goes on; a spend that does not read is never « no spend yet today », and the breaker
  is then « not known », never « closed ».
  - Tests: `tests/unit/test_status_budget.py`; mutants M6089–M6094, M6188, M6189 (`scripts/mutants/STB1.py`).
