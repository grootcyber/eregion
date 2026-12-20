### Fixed
- **A NoMeasure copied or pickled keeps its `why`** (DOC25, #2114; `scripts/mutation_check.py`). The exception kept only `said` in its args: rebuilt as `cls(*args)` by `copy` or by a process pool's pickle, it would raise a TypeError and lose what pytest found (latent: the harness's pool is threads, nothing copies it today). Both are its args now; its text stays `said`.
  - Tests: `tests/unit/test_mutant_timeout.py`; mutant M4519.
- **Two guards of a NIC not read whole, held by a test** (DOC25, #2114; `docs/design/preuves.md`, INV17). A NIC whose subnet is unreadable never claims its pair gone, under our altered quarantine (N1220c's branch) or not found beside an uncovered NIC (INV17's): no test caught either guard taken off. No behaviour changes.
  - Tests: `tests/unit/test_glorfindel.py`; mutants M4518, M1754.

### Changed
- **`docs/design/reaffirmation.md`**: the references to `reassert_cards.py` and `verify.py` recalibrated on main; N1220a's defect « seen since RW3's re-read », its example named `web-nic-0` as the test says (reviews of INV15, N1220a, N1220c).
- **`docs/design/preuves.md`**: INV15's limit completed (on the uncovered path, a covered NIC bypassed gets neither its drift nor the fallback's gaps; the put-back compensates); INV17's limits written (the guard now held, the listings' cache keyed by case, a card said once more after its deployment); INV16's asymmetry written (the release leaves the isolation pair on an NSG that governs nothing, where the reset would take it off) and its unwritten mutant said « not catchable by the frozen world », in `scripts/mutants/INV16.py` too.
- **`docs/design/registre-isolation.md`**: R-C17's reference to `verify_release` recalibrated.
- **`docs/azure.md`**: N1219a's defect dated by reading (old, not measured) and its limit written (no targeted test of another VM's rule on the perimeter NSG taken off); CPW1's three unmeasured readings grouped as such, only the bodies measured on the bench.
- **`docs/glorfindel.md`, `docs/design/console.md`**: DOS13's limit written (`decided_at` can stand beside an older enquiry, or not move for a new one); CHN1's `why` named (the twelve the engine's window can give, their list in the test kept by hand).
- **`docs/sessions.md`, `scripts/night/eregion-night.service`, `changes/NGT3.md`**: the night's wait for its subagents is bounded by `TimeoutStartSec` alone, an idle wait spending nothing; MTN4's second limit names a machine file named whole (pytest exit 2) beside one named by node (exit 4).
- **`ROADMAP.md`**: the 0.8.10 line says INV15 of network cards (NICs), and MTN3's catch as a collection error the mutant caused.
- **`changes/N1220a.md`**: « seen since RW3's re-read ».
  - Tests: `tests/unit/test_docs_budget.py`, `tests/unit/test_manuel.py`.
