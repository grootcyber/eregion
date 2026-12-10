"""NGT2 (#1941): an invariant machine's time budget, and the count of what it played.

Jonathan, 10/12: « Deux tranches bornées » — the night of the invariants plays its 10 000 sequences on
Linux as two jobs of 5 000, each with its own seed, each stopping by itself under its bound and saying
how many it played. A step cut by its `timeout-minutes` loses its end (CI13): its count, its database
save is the job's, and a cut is red although nothing is broken. A budget the machine reads itself
stops it green, before the bound, and says so.

GLORFINDEL_INVARIANT_BUDGET_S (seconds) absent: nothing changes — one Hypothesis run of EXAMPLES
sequences, as before (60 by default, 200 on a pull request, 500 on a push).

Present: the EXAMPLES sequences are played in batches of GLORFINDEL_INVARIANT_BATCH (500 by default),
each a whole Hypothesis run of its own — generation, then shrinking of a failure — and the budget is
read only between two batches: a batch starts only if the time spent plus the longest batch so far
stays under the budget (the first always starts). Hypothesis has no time limit of its own; a stop in
the middle of a run (an exception from a rule, a `stop` of the engine) would either be a failure or
cut a shrink short. Between batches, nothing of Hypothesis is cut: a counterexample is shrunk whole,
red, with its seed.

Determinism: the batches are a function of the run's seed G, EXAMPLES and BATCH only — batch 0 runs
under G itself, batch k under `batch_seed(G, k)`: the first 8 bytes of sha256("G:k"), read big-endian,
modulo 10**9. The clock decides only how many of them run, never what a batch plays: two nights of the
same seed play the same first batches. A red batch k replays alone, without a budget:
EREGION_HYPOTHESIS_SEED=<its seed> GLORFINDEL_INVARIANT_EXAMPLES=<its size> (the line it says) — except a
red of the database (Hypothesis's reuse phase, which every batch begins with): no seed replays it on an
empty database, only that database does (a dispatch of the night). The cost: each batch begins again with
Hypothesis's small examples (at most 50 of a batch's), which a single run of 5 000 would play once.

The machine's database key does not change (the seed is the class's attribute, which Hypothesis reads
on the machine's class, `run_state_machine_as_test`; the key is the class's source and signature): a
counterexample found in any batch is saved where the next push replays it.

At the end, one stable line per machine — in the output and in the GitHub step's summary:
`NGT2 <machine>[, slice N]: <played>/<asked> sequences, budget reached|not reached (<s> s of <B> s),
seed G`, where played counts what was asked of the batches run to their end (their max_examples), not the
valid sequences Hypothesis counts — the machines neither assume nor filter, and the line decides nothing.
A red says, instead of it, its batch, its seed and how to replay it (`a red in batch …`, the line
scripts/nightly_invariants.py reads); the stop at the budget is not a failure.
"""
from __future__ import annotations

import hashlib
import math
import os
import secrets
import time
from dataclasses import dataclass

BUDGET_VAR = "GLORFINDEL_INVARIANT_BUDGET_S"
BATCH_VAR = "GLORFINDEL_INVARIANT_BATCH"
SLICE_VAR = "GLORFINDEL_INVARIANT_SLICE"
SEED_VAR = "EREGION_HYPOTHESIS_SEED"
DEFAULT_BATCH = 500
BOUND = 10**9
_SEED = "_hypothesis_internal_use_seed"
_MISSING = object()


def budget(env) -> float | None:
    """The machine's budget in seconds, or None: none asked. A value that is not a positive number is an
    error, never read as no budget — a typo must not let the night run into its bound."""
    raw = (env.get(BUDGET_VAR) or "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{BUDGET_VAR}={raw!r}: a number of seconds above 0")
    return value


def batch_size(env) -> int:
    """The sequences of one batch (GLORFINDEL_INVARIANT_BATCH, a whole number above 0)."""
    raw = (env.get(BATCH_VAR) or "").strip()
    if not raw:
        return DEFAULT_BATCH
    if not raw.isdigit() or int(raw) <= 0:
        raise ValueError(f"{BATCH_VAR}={raw!r}: a whole number above 0")
    return int(raw)


def slice_of(env) -> int | None:
    """The night's slice this job plays (GLORFINDEL_INVARIANT_SLICE, set by the workflow's matrix), or None."""
    raw = (env.get(SLICE_VAR) or "").strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else None


def batch_seed(seed: int, index: int) -> int:
    """The seed of batch `index` of a run of seed `seed`: the run's own for the first, derived for the
    others — a function of both, nothing else."""
    if index == 0:
        return seed
    return int.from_bytes(hashlib.sha256(f"{seed}:{index}".encode()).digest()[:8], "big") % BOUND


def batches(asked: int, size: int) -> list[int]:
    """The sizes of the batches of `asked` sequences: `size` each, the last the rest."""
    return [min(size, asked - start) for start in range(0, asked, size)] or [asked]


@dataclass
class Count:
    machine: str
    asked: int
    played: int
    reached: bool
    elapsed: float
    budget: float
    seed: int
    slice: int | None = None

    def where(self) -> str:
        return f"NGT2 {self.machine}" + (f", slice {self.slice}" if self.slice else "")

    def line(self) -> str:
        """The stable line: what the machine played of what it was asked, and why it stopped."""
        return (f"{self.where()}: {self.played}/{self.asked} sequences, "
                f"budget {'reached' if self.reached else 'not reached'} "
                f"({self.elapsed:.0f} s of {self.budget:.0f} s), seed {self.seed}")

    def red(self, index: int, start: int, size: int, seed: int, path: str) -> str:
        """The line of a red batch: where it fell, its seed, and the command that replays it alone — under a
        budget, the batch's seed and size replay it, not the run's seed the SEED1 section of the report
        proposes (tests/unit/conftest.py)."""
        return (f"{self.where()}: a red in batch {index} (sequences {start + 1}-{start + size}) after "
                f"{self.played}/{self.asked} sequences, seed {self.seed} (the run's, said by SEED1; this batch "
                f"replays by its own seed and size) — its batch seed {seed}, {size} "
                f"sequences: replay {SEED_VAR}={seed} GLORFINDEL_INVARIANT_EXAMPLES={size} "
                f"python -m pytest {path} -q -s")


def say(text: str, env=os.environ, out=print) -> None:
    """A line in the output and in the GitHub step's summary, when there is one; never a reason to fail."""
    out(text, flush=True)
    path = env.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as summary:
            summary.write(f"\n**{text}**\n")
    except OSError:
        pass


def budgeted(machine, base, run, *, name: str, path: str, env=os.environ, clock=time.monotonic,
             out=print) -> Count | None:
    """Run the invariant machine `machine` by `run` (`run_state_machine_as_test`) under the settings `base`:
    once, as before, without a budget (None); in batches under it, then its count (module's docstring)."""
    limit = budget(env)
    if limit is None:
        run(machine, settings=base)
        return None
    from hypothesis import settings as Settings

    began = clock()
    seed = getattr(machine, _SEED, None)
    if seed is None:   # no seed asked of this run (a workstation, Hypothesis's own way): one drawn, said
        seed = secrets.randbelow(BOUND)
    sizes = batches(base.max_examples, batch_size(env))
    count = Count(name, base.max_examples, 0, False, 0.0, limit, seed, slice_of(env))
    own = machine.__dict__.get(_SEED, _MISSING)
    longest = 0.0
    start = 0
    try:
        for index, size in enumerate(sizes):
            spent = clock() - began
            if index and spent + longest > limit:
                count.reached = True
                break
            setattr(machine, _SEED, batch_seed(seed, index))
            at = clock()
            try:
                run(machine, settings=Settings(base, max_examples=size))
            except Exception as exc:
                count.elapsed = clock() - began
                text = count.red(index, start, size, batch_seed(seed, index), path)
                say(text, env, out)
                exc.add_note(text)
                raise
            longest = max(longest, clock() - at)
            count.played += size
            start += size
    finally:
        if own is _MISSING:
            if _SEED in machine.__dict__:
                delattr(machine, _SEED)
        else:
            setattr(machine, _SEED, own)
    count.elapsed = clock() - began
    say(count.line(), env, out)
    return count
