"""PRT2 (#1160): the breaker in dollars — two envelopes, three buckets, the criticality in the config (the
maintainer's decisions of 23/11 and 24/11; docs/raisonnement.md §2.5, docs/operations.md, « Le budget du
modèle »).

PRT1's gate (glorfindel/decision_queue.py) bounds how many calls a minute; this bounds what they cost, a day
at a time (UTC). It never changes what PRT1 holds: it is judged before the gate takes a reserve, and the
gate's bounds stay whole behind it.

**Two envelopes, each with its general breaker**, both reset at midnight UTC:
- **the real**: `REAL_USD` a day (5 $, `GLORFINDEL_MODEL_REAL_USD_PER_DAY`);
- **the exercises** (Annatar, Gothmog, the drill): `EXERCISE_USD` a day for all of them (5 $,
  `GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY`), and `CAMPAIGN_USD` for one campaign — one exercise's run (2 $,
  `GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN`). Exhausted, the exercise is paused — a card, no call —,
  never the real. Annatar's planner stays out of the gate: its own process, no guard.

**The envelope by the source of the event** (`_cycle_source`, B2): an exercise only when an injector's
window covers the VM *and* the VM's zone, as the watch reads it, is `bench` or `twin`. Anything else is the
real: a brute force from the Internet on a bench VM outside a window, a source unknown, a zone unread — and
in zone `production`, a source « exercise » is never believed. The real never waits on an exercise.

**Three buckets.**
- **The graves** (`call_class` critical or grave: a compromise, a technique of `GRAVE_TTPS`, the release
  after a restore): a reserve (`reserve`) the ordinaries never take — a floor of `GRAVE_FLOOR_USD` (1 $), and
  `CRITICAL_USD` (0.50 $) more per critical object — an entry of `assets.list` that says
  `priority: essential` (PRI2a; `critical: true` in the former `autonomy:`), a VM essential by `level_of`
  (glorfindel/config.py) —, up to `RESERVE_MAX_USD` (2.50 $; the maintainer's decision of
  24/11). The floor serves every grave; the part the critical objects bring (`critical_part`) serves the
  graves of the critical objects alone (the maintainer's decision of 24/11): a burst of graves on VMs that are
  not critical stops before it (`real/noncritical`). A grave on a critical object draws on the whole
  envelope: it never waits for money; only the general breaker sends it to the code's path, at once.
  **A share per VM for the graves of VMs not critical** (SEC-O, #1998; the maintainer's decisions of 11/12): each
  at most `VM_USD` a day (the same variable as the ordinaries', `GLORFINDEL_MODEL_VM_USD_PER_DAY`), in a bucket
  of its own (`real/grave/vm/<vm>`), apart from the same VM's ordinaries' (`real/vm/<vm>`): a noisy VM never
  empties the graves' envelope of the others, its ordinaries never eat its graves' share, nor the reverse. Spent,
  the next grave of that VM goes the code's path, no call; the graves of critical objects have no such share,
  nor the release after a restore (`recovery_complete`; the maintainer's decision of 16/12, « Exempter la
  levée »): the restore always comes from the operator, never a noisy source, and the loop restore → release
  alone stays as before — held by the graves' envelope and the general breaker alone, as a grave on a critical
  object. Its limits: the share is keyed by the VM's name (the last segment of its `resource_id`, lowercased;
  « ? » without one), so two VMs of the same name in two groups share one; and a config that raises on
  `is_critical` counts the VM as not critical — its graves then under the share.
- **The ordinaries**: each VM at most `VM_USD` a day (3 $, `GLORFINDEL_MODEL_VM_USD_PER_DAY`; MBC2, the maintainer's
  decision of 02/12), together what the reserve leaves (`real/rest`) — never the reserve.
- **The exercises**: their own envelope.

**The count.** Each call at its real cost — LiteLLM's price for its tokens (`litellm.completion_cost`, as
HRN1's meter). Checked before each call (`before`, the guard of eregion_core/llm_call.py): a call refused is
never made (`Refused`). A cost unknown (a model LiteLLM cannot price, a call that failed) is charged
`UNKNOWN_USD` (0.05 $: about five calls as measured on 24/11, `GLORFINDEL_MODEL_UNKNOWN_CALL_USD`, never
0) — a possible overrun, never 0; a call the provider refused for its limit (a 429) is charged 0: it was not
served. **A price of 0** (MBC3, #1863, glorfindel/model_price.py) is a price for a local model alone (`ollama/…`,
`ollama_chat/…`, `GLORFINDEL_LLM_BASE_URL` at a local address: `eregion_core.models.is_local`) — bounded then by the
ceiling per minute alone; anywhere else it counts `UNKNOWN_USD`: LiteLLM's shipped map prices 0 a model it lists
without a price, and LiteLLM falls back on it without a word. **The option « local model »**
(`GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY=N`): every call counted `REAL_USD / N` (an unknown one too, and each call of a
share), whatever the price read — N calls a day for the real, each bound below so many calls; malformed, 0 or less,
above 10**9: off, said. A line of Annatar's planner of a price unknown keeps `UNKNOWN_USD` configured. A local
model LiteLLM cannot price (it raises) counts 0, as a 0 read. The watch says its model, the price read and its source at its start (`price_said`).

**The overrun is bounded by the share of a decision admitted.** A decision is admitted (`judge`) only when
its share — the calls it may make (`DecisionGate.share`), each priced `UNKNOWN_USD` — fits in every bucket it
draws on, beside the shares of the decisions in flight. Admitted, its share's calls pass whatever the count;
beyond its share, a call passes only when one more at `UNKNOWN_USD` fits. A call outside any decision is the
real's, and checked the same way — but for one made under `llm_call.exercise_charge(<campaign>)` (SEC-L: the
report of a campaign pulled from the exercise channel, analysis/hosted_report.py), the exercises' — `exercise` and
`exercise/run/<campaign>`, never the real's —, held in flight while it runs.

**It survives the watch's restart**: `~/.glorfindel/model_budget.json` (docs/fichiers-cles.md), written after
each call; a file of a day of before (a valid ISO day, earlier than today) is a new day, from zero; a file of a day
absent, unreadable or to come is a count lost (MBC2c, P1), as an unreadable one below. **Never from zero in
silence** (PRT3b, #1316): each call is also a line of the journal of the day (glorfindel/model_journal.py,
`runs/glorfindel/model_calls/`), and the count read at the start is the larger of the two, bucket by bucket. The count deleted or unreadable: rebuilt from
the journal of the day, said by a card, once (`count`); unreadable and no journal of the day: counted **full until
midnight UTC but for the graves' reserve** (`_fill`, a card `count/full`) — the ordinaries become cards, the
exercises pause, the graves keep their reserve: the overrun is bounded by the reserve (2.50 $ at most), never the
graves without the model for a file. No count and no journal at all is a first start (or both deleted), said on
the start line.

**The account shared** (PRT3b): the journal of the day is common to the watches that name the same directory
(`GLORFINDEL_MODEL_JOURNAL_DIR`, on one host), under a lock; each reads the others' lines before each decision and
each call (`_sync`). Annatar's planner journals its calls in its own directory (eregion_core/model_spend.py),
read here into the exercises' envelope alone. What cannot be counted is said (docs/operations.md, « Ce que le
disjoncteur ne borne pas »): another host, the shares in flight of another watch, the harness and the sessions
run by hand.

**Exhausted.** A grave goes the code's path (`code_decision`: what a refused call already had — the snapshot,
under the VM's mode and the attribution's guard, SEC4a's card beside it; B3a's floor proposing the
isolation; the release after a restore left to a human); an ordinary becomes a card; an exercise, a card that
says the pause. An alert — a card `model_budget_tripped` — says a breaker tripped, once a day for each.

**The provider's limits** (a 429, a quota, a credit spent): after LiteLLM's own retries, the decision goes the
code's path instead of failing its cycle, and the breaker slows: for a cool-down (`COOLDOWN_S`, doubled at each
limit again, at most `COOLDOWN_MAX_S`) a grave waits in its queue (a grave on a critical object never: the
code's path), an ordinary or an exercise is a card; limited again, a grave goes the code's path at once. A call
that succeeds ends the episode; one alert an episode.

**On Eregion's side, this breaker is the watch's only bound**, unless the operator sets a limit at the
provider's; Eregion requires none (DOC9). It does not bound the harness and the sessions run by hand (each its
own ceiling); Annatar's planner and a second watch, it counts on one host only (PRT3b, above), and never refuses
the planner's call (its own process, no guard); a price LiteLLM does not know counts `UNKNOWN_USD` a call. The provider always
caps at the organisation's tier (its monthly spend cap: a 429 of type `rate_limit_error`, its
`error.details.error_code` `enforced_spend_limit_reached`), or lower where the operator set a limit (a 400
« You have reached your specified [workspace] API usage limits ») — which docs/operations.md recommends,
against abuse, never requires: both read by `provider_limited`, by the status and by the words.
"""
from __future__ import annotations

import contextvars
import json
import logging
import math
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from eregion_core import llm_call, models
from glorfindel import model_journal, model_price

log = logging.getLogger(__name__)

REAL, EXERCISE = "real", "exercise"
REAL_USD = 5.0
EXERCISE_USD = 5.0
CAMPAIGN_USD = 2.0
# MBC2 (#1463; the maintainer's decision of 02/12): a VM's share 3 $ a day, no longer 1 $. A decision on a real brute
# force cost about 0.63 $ on 01/12 (its enquiry and its draws): at 1 $, an exposed VM blocked one attacker a day alone,
# the next a card; at 3 $, about five (admitted while 2.60 $ at most are spent: at 0, 0.63, 1.26, 1.89 and 2.52 $; the
# sixth, at 3.15 $, a card), each block still decided by the model, the real's 5 $ a day unchanged. About five is the
# VM's share alone (MBC2c, P6): the room of all the ordinaries, the real itself and the shares in flight may close the
# admission sooner — four with three essential objects or more (a room of 2.50 $).
VM_USD = 3.0
UNKNOWN_USD = 0.05
# The graves' reserve (the maintainer's decision of 24/11): a floor of 1 $ the ordinaries never take, and
# 0.50 $ more per critical object — about ten decisions with an enquiry (0.051 $ measured on 24/11) —, up to
# 2.50 $: reserve = min(2.50 $, 1 $ + 0.50 $ × critical objects), never more than the real itself.
GRAVE_FLOOR_USD = 1.0
CRITICAL_USD = 0.50
RESERVE_MAX_USD = 2.50
COOLDOWN_S = 30.0
COOLDOWN_MAX_S = 300.0
VERSION = 1
TYPE = "model_budget_tripped"
_ZONES = ("bench", "twin")
_ENV = {"real": "GLORFINDEL_MODEL_REAL_USD_PER_DAY", "exercise": "GLORFINDEL_MODEL_EXERCISE_USD_PER_DAY",
        "campaign": "GLORFINDEL_MODEL_EXERCISE_USD_PER_CAMPAIGN", "vm": "GLORFINDEL_MODEL_VM_USD_PER_DAY",
        "unknown": "GLORFINDEL_MODEL_UNKNOWN_CALL_USD"}
_LIMIT_WORDS = ("rate limit", "rate_limit", "ratelimit", "quota", "credit balance", "usage limit", "spend limit")


class Refused(llm_call.Refused):
    """A call to the model the budget refused (PRT2): never made. Its text, `str()`, is what the code's path reads
    back — French, to the byte (ENG1d, ENG1e). MBC2c (P7, P8): beside it, what only a card says — `said`, in English
    (what this call asked, counted, held, and its bound: `figures`), and `card`, the words a card says in the place
    of the text when the text carries the provider's own (never on a card: text from outside)."""

    def __init__(self, why: str = "", *, said: str = "", card: str = "", figures: dict | None = None) -> None:
        super().__init__(why)
        self.said, self.card, self.figures = str(said or ""), str(card or ""), dict(figures or {})

    @classmethod
    def of(cls, why: str, kept) -> "Refused":
        """A refusal read back from the state (`kept`, an enquiry's turn refused), its fields checked."""
        kept = kept if isinstance(kept, dict) else {}
        figures = kept.get("figures") if isinstance(kept.get("figures"), dict) else {}
        return cls(why, said=str(kept.get("said") or "")[:400], card=str(kept.get("card") or "")[:200],
                   figures={str(k)[:60]: v for k, v in figures.items() if _counted(v) or isinstance(v, str)})


def provider_limited(exc) -> bool:
    """The provider refused for its limit — what slows the breaker. Two readings: the status 429 (its rate,
    or the tier's monthly spend cap: type `rate_limit_error`, code `enforced_spend_limit_reached` in
    `error.details.error_code`), and the words of the message (`_LIMIT_WORDS`): a quota, a credit spent, a
    limit the operator set on the organisation or a workspace (a 400 « You have reached your specified
    [workspace] API usage limits »: the words `usage limit`)."""
    if exc is None or isinstance(exc, Refused):
        return False
    if getattr(exc, "status_code", None) == 429 or type(exc).__name__ == "RateLimitError":
        return True
    msg = str(exc).lower()
    return any(w in msg for w in _LIMIT_WORDS)


# MBC2c (P8): the provider's refusal by its kind — read in this order, the first that matches.
_LIMIT_KINDS = ((("enforced_spend_limit_reached", "spend limit"), "spend limit"), (("usage limit",), "usage limit"),
                (("credit balance",), "credit spent"), (("quota",), "quota"),
                (("rate limit", "rate_limit", "ratelimit"), "rate limit"))


def provider_said(exc) -> str:
    """MBC2c (P8): the provider's refusal as a card says it — its status and its kind, never its words: the body of
    an error is the provider's text (two lines of a 429 were copied into the alert), never a card's. « the model
    provider's limit (HTTP 429, rate limit) »."""
    msg = str(exc).lower()
    status = getattr(exc, "status_code", None)
    status = status if isinstance(status, int) and not isinstance(status, bool) else None
    kind = next((k for words, k in _LIMIT_KINDS if any(w in msg for w in words)),
                "rate limit" if status == 429 or type(exc).__name__ == "RateLimitError" else "limit")
    return f"the model provider's limit ({f'HTTP {status}, ' if status else ''}{kind})"


def kept(exc) -> dict:
    """MBC2c (P7, P8): what the state keeps of a refused call beside its text (an enquiry's turn refused, read back by
    `decide`, `Refused.of`): the card's English and figures of a refusal of the budget; the provider's limit by
    `provider_said`."""
    if isinstance(exc, Refused):
        return {"said": exc.said, "card": exc.card, "figures": exc.figures}
    return {"said": "", "card": provider_said(exc) if provider_limited(exc) else "", "figures": {}}


def refused(exc) -> bool:
    """`decide`'s question on a call that raised: refused by the budget, or — under the watch's guard only —
    by the provider's limit: the code's path, never a failed cycle. Without the guard (the harness, `glorfindel
    respond` by hand), a limit stays a failed cycle: the harness counts it as no valid decision."""
    from eregion_core import llm_call
    return isinstance(exc, Refused) or (llm_call._GUARD is not None and provider_limited(exc))


def _usd(name: str, default: float, *, positive: bool = False) -> float:
    """A variable of dollars: unset, malformed, negative or infinite → the default; 0 is a budget of
    nothing (every call refused) — never for the price of an unknown call (`positive`)."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        return default
    return value


_ROUNDING = 1e-12


def _fits(held: float, asked: float, limit: float) -> bool:
    """MBC2c (P4): ``asked`` fits beside ``held`` under ``limit``. A bound of 0 or less holds nothing (0 is a budget of
    nothing: every call refused); the rounding's leeway is the arithmetic's error alone — relative, never more than
    half what is asked: a price however small never opens a bucket of 0, nor one already full. Before, 1e-9 $
    absolute: a price of 1e-10 $ passed a bound of 0."""
    if limit <= 0:
        return False
    need = held + asked
    return need <= limit + min(_ROUNDING * max(1.0, limit, need), asked / 2)


def _used(response) -> bool:
    """The response says what it read: a `usage` with tokens in (as HRN1's meter) — else its cost is unknown."""
    if response is None:
        return False
    usage = response.get("usage") if isinstance(response, dict) else getattr(response, "usage", None)
    inp = usage.get("prompt_tokens") if isinstance(usage, dict) else getattr(usage, "prompt_tokens", None)
    return isinstance(inp, int) and not isinstance(inp, bool) and inp > 0


def price(litellm, response, model: str, base_url: str | None = None) -> float | None:
    """What LiteLLM prices this call, in dollars; None when it cannot — an unknown cost, never 0. MBC3 (#1863): a 0
    is a price for a local model alone (`models.is_local`, at `base_url`, None: the watch's GLORFINDEL_LLM_BASE_URL);
    anywhere else it is unknown — LiteLLM's shipped map prices 0 a model it lists without a price. For a local
    model, a price LiteLLM cannot read (it raises: ollama_chat/llama3, a vLLM at localhost) counts 0 too (r1)."""
    local = models.is_local(model, model_price.base_url() if base_url is None else base_url)
    try:
        cost = litellm.completion_cost(completion_response=response, model=model)
    except Exception:
        return 0.0 if local else None
    if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not math.isfinite(cost) or cost < 0:
        return None
    if cost == 0 and not local:
        return None
    return float(cost)


def reserve_of(critical_count: int, real_usd: float | None = None) -> tuple[float, float, float]:
    """(the graves' reserve, its floor, the part the critical objects bring above it) for ``critical_count``
    critical objects — the entries that say `essential` (`AutonomyConfig.critical_count`): `GRAVE_FLOOR_USD`,
    and `CRITICAL_USD` more per object, at most `RESERVE_MAX_USD`, never more than the real itself (``real_usd``;
    None: the watch's, from its variable). The one reckoning the ledger, the watch's start and the console read
    (CRT1, #1215): a figure shown is never copied."""
    real = _usd(_ENV["real"], REAL_USD) if real_usd is None else real_usd
    reserve = min(real, RESERVE_MAX_USD, GRAVE_FLOOR_USD + max(0, int(critical_count)) * CRITICAL_USD)
    floor = min(reserve, GRAVE_FLOOR_USD)
    return reserve, floor, reserve - floor


def _default_path():
    from glorfindel import actions
    return actions._ISOLATION_STATE_DIR.parent / "model_budget.json"


def _default_source(data: dict) -> tuple[str, str]:
    from glorfindel.agent import _cycle_source
    return _cycle_source(data)


def _default_zone(resource_id: str) -> str:
    from eregion_core.exercise import zone_of
    return zone_of(resource_id)


def envelope_of(data: dict, read_source=None, read_zone=None) -> tuple[str, str]:
    """(envelope, campaign): an exercise only when its window covers the VM and the zone read is the
    bench's or the twin's — in production, unread, unknown: the real. The one reading the ledger and the
    gate's part per minute make (PRT3b: the exercise never takes the real's calls of a minute)."""
    try:
        source, run = (read_source or _default_source)(data)
    except Exception:
        return REAL, ""
    if source != EXERCISE:
        return REAL, ""
    try:
        zone = (read_zone or _default_zone)(str(data.get("resource_id") or ""))
    except Exception:
        zone = ""
    if zone not in _ZONES:
        return REAL, ""
    return EXERCISE, run


def _default_autonomy():
    """The config's autonomy, read fresh (the console's changes taken at the next decision); unreadable:
    None — no object critical, no reserve."""
    try:
        from glorfindel.config import load_glorfindel_config
        return load_glorfindel_config().autonomy
    except Exception:
        return None


@dataclass(eq=False)
class _Decision:
    """One decision's draw on the budget: its buckets, its share left, its calls in flight."""
    keys: tuple
    share: int
    envelope: str
    refused: str = ""           # the code's path: every call refused, with this reason
    calls: int = 0
    transient: bool = False     # SEC-L: an exercise's call outside any decision — in flight while it runs


@dataclass
class Verdict:
    """`judge`'s word: `model` (admitted, its `decision`), `code` (a grave, the code's path), `card` (its
    kind for the card, `card`), `wait` (a grave, the provider's cool-down: `wait_s`)."""
    kind: str
    why: str = ""
    card: str = ""
    wait_s: float = 0.0
    decision: _Decision | None = None


_CURRENT: contextvars.ContextVar = contextvars.ContextVar("glorfindel_model_budget", default=None)


def _counted(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def _vm(data: dict) -> str:
    return str(data.get("resource_id") or "").rstrip("/").rsplit("/", 1)[-1].lower() or "?"


class Ledger:
    """The watch's breaker in dollars (module docstring): one for the watch, the guard of its calls."""

    def __init__(self, path=None, *, clock=time.time, source=None, zone=None, autonomy=None,
                 dry_run: bool = False, journal: model_journal.Journal | None = None) -> None:
        self._path = path
        self._clock = clock
        self._source = source or _default_source
        self._zone = zone or _default_zone
        self._autonomy = autonomy or _default_autonomy
        self.dry_run = dry_run
        self.real_usd = _usd(_ENV["real"], REAL_USD)
        self.exercise_usd = _usd(_ENV["exercise"], EXERCISE_USD)
        self.campaign_usd = _usd(_ENV["campaign"], CAMPAIGN_USD)
        self.vm_usd = _usd(_ENV["vm"], VM_USD)
        self.unknown_usd = _usd(_ENV["unknown"], UNKNOWN_USD, positive=True)
        # MBC3: the option « local model » — N calls a day, each counted the real's day / N (an unknown call too),
        # whatever the price read; off (unset, malformed, 0 or less, above 10**9), said at the start (`price_said`).
        self.local_calls, self.local_off = model_price.local_calls()
        if self.local_calls and self.real_usd <= 0:
            self.local_calls, self.local_off = None, (f"the real budget at $0 (every call refused): the option 'local "
                                                      f"model' ({model_price.LOCAL_CALLS_ENV}) is off")
        self.per_call = self.real_usd / self.local_calls if self.local_calls else None
        # r1: the price of the unknown configured, for the lines `_merge` reads that the option does not count —
        # Annatar's planner's (another model, billed); `unknown_usd` is this watch's own calls' and their shares'.
        self._unknown_dollars = self.unknown_usd
        if self.per_call is not None:
            self.unknown_usd = self.per_call
        self._lock = threading.Lock()
        self._flight: set[_Decision] = set()
        # A call outside any decision: the real's, checked call by call (no share).
        self._loose = _Decision(keys=("real",), share=0, envelope=REAL)
        self._flight.add(self._loose)
        self._critical_count = 0
        self._strikes = 0
        self._until = 0.0
        self._limit_said = False
        self.note = ""
        self._note_key = "count"
        self._first = False
        self._read_well = False
        self._journal = journal or model_journal.Journal(model_journal.directory_of(), _planner_dir())
        self._state = self._load()
        if self.note:                   # PRT3b: a count lost, rebuilt or counted full — a card, once, beside the log
            self._emit([(self._note_key, self.note)])
        # LIM1 (#1426, 0.7.1 on Imladris: « limit unknown » until the first call): the count written at the start, with
        # the bounds in force, as the first call would — only a count read well (a day of before: today's from zero)
        # or a first start; never a count that does not read, rebuilt or counted full (the breaker never reopened by
        # a start), never in dry-run. At once (`_save`: a file then a replace), under the ledger's lock.
        if self._read_well and not self.dry_run:
            with self._lock:
                self._save()

    # ── the file ──────────────────────────────────────────────────────────────────────────────────

    @property
    def path(self):
        return self._path if self._path is not None else _default_path()

    def _today(self) -> str:
        return datetime.fromtimestamp(self._clock(), timezone.utc).date().isoformat()

    def _fresh(self) -> dict:
        return {"version": VERSION, "day": self._today(), "spent": {}, "calls": {}, "unknown": {}, "tripped": {}}

    def _read_count(self) -> tuple[dict, str]:
        """(the count of the file, or a fresh one; why it was lost: `_ABSENT`, why it does not read, or "")."""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return self._fresh(), _ABSENT
        except (OSError, ValueError) as exc:
            return self._fresh(), f"the model budget's count unreadable ({type(exc).__name__})"
        ok = (isinstance(raw, dict) and raw.get("version") == VERSION
              and all(isinstance(raw.get(k), dict) for k in ("spent", "calls", "unknown", "tripped")))
        if not ok:
            return self._fresh(), "the model budget's count of another form"
        day, today = raw.get("day"), self._today()
        if day != today:
            # MBC2c (P1): only a day of before is a new day, from zero; a day absent, unreadable or to come is a count
            # lost — rebuilt from the day's journal, else counted full (`_load`), never from zero in silence.
            if _iso_day(day) and day < today:
                return self._fresh(), ""
            return self._fresh(), ("the model budget's count without its day" if day is None else
                                   f"the model budget's count of a day to come ({day})" if _iso_day(day) else
                                   "the model budget's count of a day unreadable")
        if not all(_counted(v) for k in ("spent", "calls", "unknown") for v in raw[k].values()):
            return self._fresh(), "the model budget's count with a value unreadable"
        return {**raw, "spent": {k: float(v) for k, v in raw["spent"].items()}}, ""

    def _load(self) -> dict:
        """PRT3b: the count of the file and the journal of the day, the larger of the two by bucket; the count
        lost — rebuilt from the journal, or counted full but for the graves' reserve —, said (module docstring)."""
        known = self._journal.known()
        state, lost = self._read_count()
        read = self._rebuild(state)
        self._read_well = not lost              # LIM1: read as it was written, or a day of before
        if read.bad:
            self.note = (f"{read.bad} line(s) unreadable in the day's journal of calls, each counted at the "
                         f"unknown price ({self._unknown_dollars:.2f} $)")
        if not lost:
            return state
        if read.present:
            self.note = "; ".join(filter(None, (
                f"{lost}: rebuilt from the day's journal of calls ({len(read.calls)} call(s); real "
                f"{state['spent'].get('real', 0.0):.2f} $, exercises {state['spent'].get('exercise', 0.0):.2f} $)",
                self.note)))
        elif lost == _ABSENT and not known:
            self._first = True          # a first start — or the count and its journal deleted together
            self._read_well = True      # LIM1: nothing to keep, as the first call would write it
            return state
        else:
            self._fill(state)
            self._note_key = "count/full"
            self.note = (f"{lost}, and no journal of the day's calls: counted full until midnight UTC, but for "
                         "the graves' reserve")
        log.warning("model budget: %s", self.note)
        return state

    def _rebuild(self, state: dict) -> model_journal.Read:
        """The journal of the day read from its start, merged into ``state`` by the larger of the two."""
        try:
            read = self._journal.rebuild(state["day"])
        except Exception as exc:        # a journal that cannot be read never keeps the watch from starting
            log.warning("model budget: journal not read (%s)", exc)
            return model_journal.Read()
        self._merge(state, read, larger=True)
        return read

    def _fill(self, state: dict) -> None:
        """PRT3b: a count lost with no journal — full until midnight but for the graves' reserve: the ordinaries
        and the exercises stop, the graves keep their reserve (read now), the overrun at most the reserve. MBC2c
        (P2): `filled` itself holds them (`_full`), whatever the reserve read later; written, it holds after a
        restart the same day; midnight drops it with the day."""
        try:
            autonomy = self._autonomy()
            self._critical_count = autonomy.critical_count() if autonomy is not None else 0
        except Exception:
            self._critical_count = 0
        rest = max(0.0, self.real_usd - self.reserve())
        spent = state["spent"]
        for key in ("real", "real/noncritical", "real/rest"):
            spent[key] = max(spent.get(key, 0.0), rest)
        spent["exercise"] = max(spent.get("exercise", 0.0), self.exercise_usd)
        state["filled"] = datetime.fromtimestamp(self._clock(), timezone.utc).isoformat()

    def _merge(self, state: dict, read: model_journal.Read, *, larger: bool = False) -> None:
        """The calls a read brought, each at its price (unknown: `UNKNOWN_USD` — the price configured, never the
        option's `per_call`: a line of Annatar's planner is another model's, billed, MBC3 r1), into ``state``: added,
        or — ``larger``, the count of the file beside the journal — the larger of the two by bucket."""
        tally: dict = {"spent": {}, "calls": {}, "unknown": {}}
        for keys, usd in read.calls:
            for key in keys:
                tally["spent"][key] = tally["spent"].get(key, 0.0) + (self._unknown_dollars if usd is None else usd)
                tally["calls"][key] = tally["calls"].get(key, 0) + 1
                if usd is None:
                    tally["unknown"][key] = tally["unknown"].get(key, 0) + 1
        for kind, values in tally.items():
            for key, v in values.items():
                had = state[kind].get(key, 0)
                state[kind][key] = max(had, v) if larger else had + v

    def _unjournaled(self, why: str) -> list:
        """Under the lock (PRT3b): the day's journal not written (a disk full) — what is spent lives in memory
        alone, a restart would lose it: the day counted full until midnight but for the graves' reserve, said
        once (a card, and the start line's note)."""
        log.warning("model budget: call not journaled (%s)", why)
        if self._state.get("filled"):
            return []
        self._fill(self._state)
        self._save()
        self.note = (f"the day's journal of calls not written ({why[:200]}): counted full until midnight UTC, "
                     "but for the graves' reserve")
        return [("count/journal", self.note)]

    def _sync(self) -> None:
        """Under the lock: the others' calls since the last read — another watch on the same journal, Annatar's
        planner (PRT3b)."""
        try:
            self._merge(self._state, self._journal.sync(self._state["day"]))
        except Exception as exc:
            log.warning("model budget: the others' calls not read (%s)", exc)

    def _save(self) -> None:
        """Under the lock: the day's count, written at once (never half a file). GRD1 (#1364): with the bounds in
        force (`limits`), as `_limit` reads them in the watch's environment — the console's section Guardrails
        reads them there, read only, never its own environment's; each save writes the ones in force."""
        try:
            from glorfindel import actions
            self.path.parent.mkdir(parents=True, exist_ok=True)
            limits = {"real": self.real_usd, "exercise": self.exercise_usd, "campaign": self.campaign_usd}
            actions._atomic_write_text(self.path, json.dumps({**self._state, "limits": limits}, sort_keys=True))
        except Exception as exc:         # counted in memory all the same; said
            log.warning("model budget: count not written (%s)", exc)

    def _roll(self) -> None:
        """Under the lock: midnight UTC passed — a new day, from zero (its breakers rearmed)."""
        if self._state.get("day") != self._today():
            self._state = self._fresh()
            self._rebuild(self._state)      # PRT3b: what the others already spent of the new day

    # ── the buckets ───────────────────────────────────────────────────────────────────────────────

    def reserve(self) -> float:
        """The graves' reserve, which the ordinaries never take (`reserve_of`)."""
        return reserve_of(self._critical_count, self.real_usd)[0]

    def critical_part(self) -> float:
        """What the critical objects bring to the reserve, above the floor: the graves of critical objects'
        alone — never a grave on another VM's, nor an ordinary's."""
        return reserve_of(self._critical_count, self.real_usd)[2]

    def _limit(self, key: str) -> float | None:
        if key == "real":
            return self.real_usd
        if key == "real/rest":                 # the ordinaries': what the graves' reserve leaves
            return self.real_usd - self.reserve()
        if key == "real/noncritical":          # all but the graves of critical objects: never their part
            return self.real_usd - self.critical_part()
        if key.startswith("real/vm/"):
            return self.vm_usd
        if key.startswith("real/grave/vm/"):   # SEC-O: a VM not critical, its graves' share — the same amount
            return self.vm_usd
        if key == "exercise":
            return self.exercise_usd
        if key.startswith("exercise/run/"):
            return self.campaign_usd
        return None                     # real/critical: counted, bounded by the real alone

    @staticmethod
    def _keys(envelope: str, grave: bool, critical: bool, vm: str, campaign: str, lift: bool = False) -> tuple:
        if envelope == EXERCISE:
            return ("exercise", f"exercise/run/{campaign or '?'}")
        if grave and critical:
            return ("real", "real/critical")
        if grave and lift:              # SEC-O, 16/12: the release after a restore, never held by its VM's share
            return ("real", "real/noncritical")
        if grave:                       # SEC-O (#1998): a share per VM, apart from its ordinaries'
            return ("real", "real/noncritical", f"real/grave/vm/{vm}")
        return ("real", "real/noncritical", "real/rest", f"real/vm/{vm}")

    def _pending(self, key: str) -> float:
        return sum((d.share + d.calls) * self.unknown_usd for d in self._flight if key in d.keys)

    def _refusal(self, keys: tuple, calls: int) -> tuple[str, str, str] | None:
        """Under the lock: the first bucket these calls (at `UNKNOWN_USD` each) do not fit in, beside what
        is spent today and the shares in flight — (its key, why for the cards, why for the code's path), or
        None. MBC1 (review of Driver): the cards' — the breaker's, and since MBC2 (#1463) each `undecided_detection` the
        budget held —, in English with what this decision asked; the code's path's, the
        words of before to the byte — a decision's reasoning is what the model reads back of its past cycles
        (memory._cycle_to_text): never changed by a card's translation (ENG1d, ENG1e)."""
        for key in keys:
            limit = self._limit(key)
            if limit is None:
                continue
            spent = self._state["spent"].get(key, 0.0)
            pending = self._pending(key)
            if not _fits(spent + pending, calls * self.unknown_usd, limit):
                # MBC1 (#1394, on Imladris 30/11): what this decision asked, said — « $0.69 counted, at most $1.00 »
                # alone read as a breaker tripped at 69 %.
                return key, (f"{_word(key)}: ${spent:.2f} counted today (UTC) + ${pending:.2f} held by the decisions "
                             f"in flight + ${calls * self.unknown_usd:.2f} asked by this one ({calls} call"
                             f"{'' if calls == 1 else 's'} at ${self.unknown_usd:.2f}) is past its bound, "
                             f"${max(0.0, limit):.2f}"), _read_back(key, spent, pending, limit)
        return None

    def _full(self, keys: tuple, calls: int) -> tuple[str, str, str] | None:
        """Under the lock (MBC2c, P2): the day counted full (`filled`: the count lost with no journal, or the journal
        not written) — an ordinary or an exercise refused until midnight UTC, whatever the reserve read since: fewer
        essential objects lower the reserve, and the ordinaries' bound rose above what was filled. The graves keep
        their reserve. (its key, why for the cards, why for the code's path), or None — never a breaker tripped: the
        count's card said it."""
        if not self._state.get("filled"):
            return None
        key = next((k for k in keys if k in ("real/rest", "exercise")), None)
        if key is None:
            return None
        spent, pending, asked = self._state["spent"].get(key, 0.0), self._pending(key), calls * self.unknown_usd
        return key, (f"{_word(key)}: ${spent:.2f} counted today (UTC) + ${pending:.2f} held by the decisions in flight "
                     f"+ ${asked:.2f} asked by this one ({calls} call{'' if calls == 1 else 's'} at "
                     f"${self.unknown_usd:.2f}) — the day's count was lost: counted full until midnight UTC, but for "
                     "the graves' reserve"), _read_back(key, spent, pending, spent)

    def _figures(self, key: str, calls: int, *, full: bool = False) -> dict:
        """MBC2c (P7): a refusal's figures, apart from its words — for the card of a call refused beyond its share.
        A refusal of the day counted full (`full`, `_full`): its bound is what is counted — the words of the code's
        path say it so (« au plus » the counted), never the limit read now, above it, which read as a call that
        fitted."""
        spent = self._state["spent"].get(key, 0.0)
        limit = spent if full else self._limit(key)
        return {"bucket": key, "counted": round(spent, 6),
                "held": round(self._pending(key), 6), "asked": round(calls * self.unknown_usd, 6), "calls": calls,
                "bound": round(max(0.0, limit), 6) if limit is not None else 0.0}

    def _envelope(self, data: dict) -> tuple[str, str]:
        return envelope_of(data, self._source, self._zone)

    # ── the decision ──────────────────────────────────────────────────────────────────────────────

    def judge(self, data: dict, share: int) -> Verdict:
        """Before the gate takes a reserve: may this decision call the model, and on which buckets."""
        from glorfindel.decision_queue import LOW, call_class
        envelope, campaign = self._envelope(data)
        grave = call_class(data) != LOW
        vm = _vm(data)
        autonomy = self._autonomy()
        try:
            critical = bool(envelope == REAL and grave and autonomy is not None and autonomy.is_critical(vm))
            count = autonomy.critical_count() if autonomy is not None else 0
        except Exception:
            critical, count = False, 0
        lift = data.get("event") == "recovery_complete"     # the operator's restore (SEC-O, the decision of 16/12)
        keys = self._keys(envelope, grave, critical, vm, campaign, lift)
        alerts: list = []
        with self._lock:
            self._critical_count = count
            self._roll()
            self._sync()
            now = self._clock()
            if self._until > now:
                verdict = self._slowed(envelope, grave, critical, keys, now)
            else:
                hit = self._refusal(keys, max(1, int(share)))
                full = None if hit else self._full(keys, max(1, int(share)))
                if hit is None and full is None:
                    decision = _Decision(keys=keys, share=max(1, int(share)), envelope=envelope)
                    self._flight.add(decision)
                    return Verdict("model", decision=decision)
                alerts = self._trip(hit[0], hit[1]) if hit else []
                verdict = self._exhausted(envelope, grave, keys, *(hit or full)[1:])
        self._emit(alerts)
        return verdict

    def _slowed(self, envelope: str, grave: bool, critical: bool, keys: tuple, now: float) -> Verdict:
        """MBC2b (#1644): as `_exhausted` — the card `provider_limit` (an ordinary, an exercise) and the wait of a
        grave (the watch's console alone, `dispatch._say_decided`) say `said`, in English; the code's path of a
        grave, `read_back`, French to the byte (its reasoning, memory._cycle_to_text; ENG1d, ENG1e)."""
        left = int(self._until - now) + 1
        said = (f"the model provider's limit reached ({self._strikes} in a row): the watch slows down for {left} s "
                "more")
        if envelope == EXERCISE or not grave:
            return Verdict("card", why=said, card="provider_limit")
        if critical or self._strikes >= 2:
            read_back = (f"limite du fournisseur du modèle atteinte ({self._strikes} fois de suite) : la watch ralentit "
                         f"encore {left} s")
            return Verdict("code", why=read_back,
                           decision=_Decision(keys=keys, share=0, envelope=envelope, refused=read_back))
        return Verdict("wait", why=said, wait_s=max(0.1, self._until - now))

    @staticmethod
    def _exhausted(envelope: str, grave: bool, keys: tuple, card: str, read_back: str) -> Verdict:
        """MBC2 (#1463): a card `undecided_detection` (an ordinary, an exercise) says `card`, MBC1's English with what
        the decision asked — the model never reads it back; the code's path of a grave, `read_back`, French to the
        byte (its reasoning, memory._cycle_to_text; ENG1d, ENG1e)."""
        if envelope == EXERCISE:
            return Verdict("card", why=f"exercise paused, {card}", card="exercise_budget")
        if grave:
            said = f"budget du modèle épuisé, {read_back}"
            return Verdict("code", why=said, decision=_Decision(keys=keys, share=0, envelope=envelope, refused=said))
        return Verdict("card", why=f"over the model budget, {card}", card="budget")

    def bound(self, verdict: Verdict, respond):
        """`respond` with this decision's draw on the budget while it runs; given back at its end."""
        def run(data):
            token = _CURRENT.set(verdict.decision)
            try:
                return respond(data)
            finally:
                _CURRENT.reset(token)
                self.done(verdict)
        return run

    def done(self, verdict: Verdict) -> None:
        """The decision ended, or was never admitted: its share given back."""
        if verdict.decision is not None:
            with self._lock:
                self._flight.discard(verdict.decision)

    # ── each call (the guard of eregion_core/llm_call.py) ─────────────────────────────────────────

    def before(self, model: str):
        """Before each call: refused (`Refused`, never made) on the code's path, or beyond the decision's
        share when one more call at `UNKNOWN_USD` does not fit."""
        decision = _CURRENT.get() or self._outside()
        alerts: list = []
        why, said, figures, full = "", "", {}, False
        with self._lock:
            self._roll()
            self._sync()
            if decision.transient:
                self._flight.add(decision)
            if decision.refused:
                why = decision.refused
            elif decision.share > 0:
                decision.share -= 1
            else:
                hit = self._refusal(decision.keys, 1)
                if hit is not None:
                    alerts = self._trip(hit[0], hit[1])
                else:
                    hit = self._full(decision.keys, 1)          # MBC2c (P2): the day counted full
                    full = hit is not None
                if hit is not None:
                    why = f"budget du modèle épuisé, {hit[2]}"
                    # MBC2c (P7): the card's English and its figures, beside the text the model reads back.
                    said, figures = hit[1], self._figures(hit[0], 1, full=full)
            if not why:
                decision.calls += 1
            elif decision.transient:
                self._flight.discard(decision)
        self._emit(alerts)
        if why:
            raise Refused(why, said=said, figures=figures)
        return decision, model

    def _outside(self) -> _Decision:
        """A call outside any decision: the real's (`_loose`) — or, under `llm_call.exercise_charge`, the exercise's
        (SEC-L), a draw of its own, never a share."""
        label = llm_call.charge()
        if label is None:
            return self._loose
        return _Decision(keys=self._keys(EXERCISE, False, False, "", label), share=0, envelope=EXERCISE,
                         transient=True)

    def after(self, token, litellm, response, exc) -> None:
        """Once the call returned or failed: counted at its price (unknown: `UNKNOWN_USD`; the provider's
        limit: 0), the day's file written. Never raises. Its price unread (a failure before the lock), an
        unknown cost, never 0 (SEC-L). Its call is no longer in flight whatever fails here — the token
        malformed, the count under the lock: never a pending draw left until a restart."""
        decision, released = None, False
        try:
            decision, model = token
            try:
                limited = provider_limited(exc)
                cost = 0.0 if limited else (price(litellm, response, model) if _used(response) else None)
            except Exception as e:       # unread: an unknown cost, never 0 (SEC-L)
                log.warning("model budget: price unread, counted unknown (%s)", e)
                limited, cost = False, None
            if self.per_call is not None and not limited:      # MBC3: the option « local model »: a call is a call
                cost = self.per_call
            charged = self.unknown_usd if cost is None else cost
            alerts: list = []
            with self._lock:
                self._release(decision)
                released = True
                self._roll()
                state = self._state
                for key in decision.keys:
                    state["spent"][key] = state["spent"].get(key, 0.0) + charged
                    state["calls"][key] = state["calls"].get(key, 0) + 1
                    if cost is None:
                        state["unknown"][key] = state["unknown"].get(key, 0) + 1
                written = self._journal.write(state["day"], decision.keys, cost, self._clock())
                if written:                      # the safe side: the day full but for the graves' reserve
                    alerts += self._unjournaled(written)
                alerts += self._limited(limited, exc)
                for key in decision.keys:        # the widest bucket reached first: one alert, not two
                    limit = self._limit(key)
                    if limit is not None and state["spent"].get(key, 0.0) >= limit:
                        alerts += self._trip(key, f"{_word(key)}: ${state['spent'][key]:.2f} counted today (UTC), "
                                                  f"its bound ${max(0.0, limit):.2f}")
                        break
                self._save()
            self._emit(alerts)
        except Exception as e:           # the count never breaks a call
            log.warning("model budget: call not counted (%s)", e)
        finally:
            if not released and isinstance(decision, _Decision):
                with self._lock:
                    self._release(decision)

    def _release(self, decision: _Decision) -> None:
        """Under the lock: one call of `decision` ended — an exercise's draw outside any decision (SEC-L)
        leaves the flight with its last call."""
        decision.calls = max(0, decision.calls - 1)
        if decision.transient and not decision.calls:
            self._flight.discard(decision)

    def _limited(self, limited: bool, exc) -> list:
        """Under the lock: the provider's limit slows the breaker; a call served ends the episode."""
        if limited:
            self._strikes += 1
            cool = min(COOLDOWN_S * 2 ** (self._strikes - 1), COOLDOWN_MAX_S)
            self._until = self._clock() + cool
            if not self._limit_said:
                self._limit_said = True
                # MBC2c (P8): its status, its kind and the cool-down — never the provider's words.
                return [("provider", f"{provider_said(exc)} reached, a cool-down of {int(cool)} s")]
        elif exc is None:
            self._strikes, self._until, self._limit_said = 0, 0.0, False
        return []

    # ── the alert ─────────────────────────────────────────────────────────────────────────────────

    def _trip(self, key: str, why: str) -> list:
        """Under the lock: a breaker tripped — said once a day (the file keeps it across a restart)."""
        if key in self._state["tripped"]:
            return []
        self._state["tripped"][key] = datetime.fromtimestamp(self._clock(), timezone.utc).isoformat()
        self._save()
        return [(key, why)]

    def _emit(self, alerts: list) -> None:
        """Outside the lock: each breaker tripped, a card `model_budget_tripped` (none in dry-run)."""
        day = self._state.get("day") or self._today()
        for key, why in alerts:
            reason = _alert_reason(key, why, day)
            log.warning("model budget: %s", reason)
            if self.dry_run:
                continue
            try:
                from glorfindel import escalations
                escalations.record(
                    signal_id=f"model-budget-{day}-{key}" if key != "provider"
                    else f"model-provider-limit-{int(self._clock())}",
                    resource_id="", action="", escalation_type=TYPE, reason=reason,
                    suggested_steps=_alert_steps(key))
            except Exception as exc:
                log.warning("model budget: alert not recorded (%s)", exc)

    def said(self) -> str:
        """One line for the watch's start: the two envelopes, what is spent today, the reserve."""
        with self._lock:
            self._roll()
            spent = self._state["spent"]
            return (f"model budget: real ${spent.get('real', 0.0):.2f} / ${self.real_usd:.2f} today (UTC; the graves' "
                    f"reserve ${self.reserve():.2f}, ${self.vm_usd:.2f} a VM), exercises "
                    f"${spent.get('exercise', 0.0):.2f} / ${self.exercise_usd:.2f} (${self.campaign_usd:.2f} a "
                    "campaign) — on Eregion's side, this count is this watch's only bound; the provider caps at the "
                    "organisation's tier, or lower if the operator set a limit there (recommended)"
                    + (f" ; {self.note}" if self.note else "")
                    + ("; no count and no journal of calls: counted from 0 (a first start, or both deleted "
                       "together)" if self._first else ""))

    def price_said(self, model: str | None = None, litellm=None) -> tuple[str, bool]:
        """MBC3: the line at the watch's start — its model, local or not, the price read and its source, how a call
        is counted (glorfindel/model_price.py) —, and whether it is said loud. Never raises: the watch starts."""
        try:
            if litellm is None:
                import litellm
            model = model or models.glorfindel_model()
            return model_price.said(model, litellm, base=model_price.base_url(), calls=self.local_calls,
                                    off=self.local_off, per_call=self.per_call, real_usd=self.real_usd,
                                    unknown_usd=self.unknown_usd)
        except Exception as exc:
            return f"model price: not said ({type(exc).__name__})", True


def _word(key: str) -> str:
    if key == "real":
        return "the real budget"
    if key == "real/rest":
        return "the ordinary detections' share (the real budget but for the graves' reserve)"
    if key == "real/noncritical":
        return "the real budget but for the essential VMs' part"
    if key.startswith("real/vm/"):
        return f"the share of VM {key[len('real/vm/'):]}"
    if key.startswith("real/grave/vm/"):
        return f"the grave detections' share of VM {key[len('real/grave/vm/'):]}"
    if key == "exercise":
        return "the exercises' budget"
    if key.startswith("exercise/run/"):
        return f"the budget of campaign {key[len('exercise/run/'):]}"
    return key


def _iso_day(day) -> bool:
    """MBC2c (P1): a day as the count writes it — `YYYY-MM-DD`, a real date."""
    try:
        return isinstance(day, str) and datetime.strptime(day, "%Y-%m-%d").date().isoformat() == day
    except ValueError:
        return False


def _read_back(key: str, spent: float, pending: float, limit: float) -> str:
    """The code's path's words of a bucket refused — French as before, to the byte (MBC1): read back by the model."""
    return (f"{_word_read_back(key)} : {spent:.2f} $ comptés aujourd'hui (UTC), {pending:.2f} $ "
            f"réservés par les décisions en cours, au plus {max(0.0, limit):.2f} $")


def _word_read_back(key: str) -> str:
    """MBC1: a bucket's words in the code's path's reason — French as before, to the byte: read back by the model in
    its past cycles (`Ledger._refusal`)."""
    if key == "real":
        return "le budget du réel"
    if key == "real/rest":
        return "la part des ordinaires (le réel hors de la réserve des graves)"
    if key == "real/noncritical":
        return "le réel hors de la part des objets critiques"
    if key.startswith("real/vm/"):
        return f"la part de la VM {key[len('real/vm/'):]}"
    if key.startswith("real/grave/vm/"):           # SEC-O: a new key, its words new — none of before changes
        return f"la part des graves de la VM {key[len('real/grave/vm/'):]}"
    if key == "exercise":
        return "le budget des exercices"
    if key.startswith("exercise/run/"):
        return f"le budget de la campagne {key[len('exercise/run/'):]}"
    return key


def _alert_reason(key: str, why: str, day: str) -> str:
    """The alert's text, by the kind of bucket that tripped: what stops, what goes on."""
    if key in ("count", "count/full", "count/journal"):
        said = ("Until midnight UTC, an ordinary detection becomes a card and the exercises are paused; the "
                "graves keep their reserve, the overrun at most that reserve if the count lost was full."
                if key != "count" else
                "What the journal does not hold is not counted: a watch or a planner on another host, or whose "
                "journal is elsewhere.")
        return (f"The model budget's count, on {day} (UTC): {why}. {said} Beyond it, at the provider's, only "
                "the organisation's tier cap holds the watch, or a lower limit if the operator set one "
                "(recommended).")
    if key.startswith("real/vm/"):
        return (f"Model breaker tripped on {day} (UTC): {why}. Until midnight UTC, this VM's ordinary detections "
                "become cards; the other VMs and the grave detections go on.")
    if key.startswith("real/grave/vm/"):
        return (f"Model breaker tripped on {day} (UTC): {why}. Until midnight UTC, this VM's grave detections go the "
                "code's path (the snapshot under the VM's mode, a card); its ordinary detections, the other VMs and the "
                "essential VMs' grave detections go on.")
    if key == "real/rest":
        return (f"Model breaker tripped on {day} (UTC): {why}. Until midnight UTC, an ordinary detection becomes a "
                "card; the grave ones keep their reserve.")
    if key == "real/noncritical":
        return (f"Model breaker tripped on {day} (UTC): {why}. Until midnight UTC, a grave detection on a VM that is "
                "not essential goes the code's path; the essential VMs' grave detections keep their part.")
    if key.startswith("exercise/run/"):
        return (f"Model breaker tripped on {day} (UTC): {why}. This campaign is paused until midnight UTC (a card, "
                "no call); the other exercises and the real go on.")
    if key == "provider":
        return (f"Model breaker on {day} (UTC): {why}. The watch slows down; a grave detection goes the code's path "
                "(a snapshot, a card), an ordinary one becomes a card, until a call is served.")
    if key.startswith("exercise"):
        return (f"Model breaker tripped on {day} (UTC): {why}. The exercises are paused until midnight UTC (a card, "
                "no call); the real goes on.")
    return (f"Model breaker tripped on {day} (UTC): {why}. Until midnight UTC, a grave detection goes the code's path "
            "(the snapshot under the VM's mode, a card), an ordinary one becomes a card.")


# MBC1 (#1394): the cards the model did not see, named as the console shows them (glorfindel.js: the title of an
# `undecided_detection`, the word of an `uncontained_detection`) — never their types.
_UNSEEN = ("Read today's cards the model did not see, in To judge: “Detection not decided by the model — triage by "
           "hand”, and those said “detection not contained (snapshot only)”.")
_ALONE = ("On Eregion's side, this breaker is the watch's only bound; the provider caps at the organisation's tier, or "
          "lower if the operator set a limit on the key's workspace — recommended, against a key that leaks "
          "(docs/operations.md, the model budget's section).")


def _knob(key: str) -> tuple[str, str] | None:
    """MBC1: what sets the bound of the bucket `key` — (its words, the variable the ledger reads, `_ENV`); the
    provider's limit: none of ours. Before, every card said the real's variable — a VM's share is set by its own."""
    if key in ("real", "real/rest", "real/noncritical"):
        return "the real budget (the graves' reserve and the essential VMs' part come out of it)", _ENV["real"]
    if key.startswith("real/vm/"):
        return "each VM's share", _ENV["vm"]
    if key.startswith("real/grave/vm/"):
        return "each VM's share (its grave detections' too)", _ENV["vm"]
    if key == "exercise":
        return "the exercises' budget", _ENV["exercise"]
    if key.startswith("exercise/run/"):
        return "each campaign's budget", _ENV["campaign"]
    return None


def _alert_steps(key: str) -> list[str]:
    """The breaker's card's steps, by the bucket that tripped: the variable that sets it, from `_ENV`."""
    knob = _knob(key)
    raise_it = (f"If that is wanted, raise {knob[0]}: {knob[1]}, then restart the watch (docs/operations.md, the "
                "model budget's section)." if knob else
                "Wait for a call to be served (the watch slows down meanwhile), or raise the limit at the provider's "
                "for the key's workspace.")
    return [_UNSEEN, raise_it, _ALONE]


_ABSENT = "the model budget's count absent"


def _planner_dir():
    from eregion_core import model_spend
    return model_spend.planner_dir()


def install(ledger: Ledger | None):
    """The ledger as the guard of every call of this process (eregion_core/llm_call.py); the previous one
    returned."""
    from eregion_core import llm_call
    return llm_call.set_guard(ledger)


# ── the code's path ───────────────────────────────────────────────────────────────────────────────────

_CODE_STEPS = (
    "Judge the detection: the model did not see it (the day's budget spent, or the provider's limit).",
    "Isolate the VM or block the source by hand if the detection calls for it: the code alone only takes the "
    "snapshot, under the VM's mode.",
)
# MBC2b (#1644): an ordinary on the code's path — what its French reason says, in English, and nothing taken.
_ORDINARY_STEPS = (
    "An ordinary detection the model did not decide (its call refused: the day's budget, or the provider's "
    "limit): no action, human triage.",
    "Judge the detection, and isolate the VM or block the source by hand if it calls for it: the code took no "
    "action.",
)


def _lead(said: str) -> str:
    """The code's path's first words — French to the byte (MBC1): its reasoning, read back by the model."""
    return f"Décision du code, sans appel au modèle (PRT2) — {said}."


def _cap_snapshot(d: dict, signal: dict, verdict, lead: str) -> None:
    """SEC-A3b (Q2): the snapshot of the code's path, on a line without its proof, runs alone once a VM and an
    hour, as the model's would — the flood of forged lines Q2 bounds is the one that spends the budget. Held:
    its card's type the corroboration's; its reason the code's path's own words (`lead`, MBC1: what the model
    reads back of the cycle stays the same to the byte), the ceiling's said in the card's first step."""
    if d["action"] != "snapshot" or d["escalate"]:
        return
    from glorfindel import corroboration
    probe = dict(d)
    corroboration.cap_snapshot(probe, signal, verdict)
    if probe["escalate"]:
        d.update(escalate=True, held_by=probe["held_by"], escalation_reason=lead,
                 suggested_steps=[probe["escalation_reason"], *d["suggested_steps"]])


def _release_by_hand(d: dict, release: bool, lead: str) -> None:
    """The guard `release_by_hand` (POL1, glorfindel/guards.py), after the release's precondition: the release
    after a restore, on the code's path, a card — the VM stays isolated until a human approves it."""
    if release:
        d["escalate"] = True
        d["escalation_reason"] = " ".join(filter(None, (
            lead, d["escalation_reason"], "La levée de l'isolation après le restore reste à un humain : la VM "
            "reste isolée jusqu'à son approbation.")))


def _ordinary_hold(d: dict, ordinary: bool, lead: str) -> None:
    """The guard `ordinary` (POL1): an ordinary detection on the code's path — the provider's limit on its call,
    a call beyond its share, a round of the enquiry refused — no action, a card. MBC2b (#1644): its reason stays
    French to the byte — `escalate_to_human` copies it into the cycle's outcome, which the model reads back
    (memory._cycle_to_text; ENG1d, ENG1e); its steps, which no model reads, say it in English."""
    if ordinary:
        d["escalate"], d["held_by"] = True, "model_budget"
        d["escalation_reason"] = f"{lead} Détection ordinaire : aucune action, triage humain."
        d["suggested_steps"] = list(_ORDINARY_STEPS)


def code_decision(state: dict, exc: BaseException, mode: str, gate: dict, model: str) -> dict:
    """`decide`'s decision when its call is refused (PRT2: the budget, or the provider's limit) — the code's
    path, no call: what a refused call already had. For a grave one, a snapshot, as the model's would be
    judged: the attribution's guard (never on a VM the detection does not name), the VM's mode (human_only:
    proposed on its card); run alone, SEC4a's card beside it says nothing is contained (`_contained_now`: a VM
    already contained has none). B3a's floor proposes the isolation where its pair is confirmed — never runs
    it. The release after a restore: its precondition read (what a restored disk may replay, an origin not
    vouched for), then a card — the VM stays isolated until a human approves it. An ordinary one (the provider's
    limit on its call, a call beyond its share, a round of the enquiry refused): no action, a card. `decision_model` set only when the provider was reached
    (its limit): the gate counts that call."""
    from glorfindel import agent, guards
    from glorfindel.decision_queue import LOW, call_class
    signal = state["signal"]
    limited = provider_limited(exc)
    # MBC1 (review of Driver): the reasoning and the reasons of the code's path, French as before to the byte — what the
    # model reads back of a past cycle (memory._cycle_to_text); its steps and `uncontained` (on its card), in English.
    said = (f"limite du fournisseur du modèle ({agent._first_line(exc)[:200]})" if limited else str(exc)[:400])
    lead = _lead(said)
    # MBC2c (P8): a card says the provider's limit by its status and its kind — the provider's words stay in the
    # cycle (its reasoning, its outcome), read back by the model, never on a card nor in an alert.
    card_lead = _lead(provider_said(exc) if limited else (getattr(exc, "card", "") or said))
    release = signal.get("event") == "recovery_complete"
    ordinary = not release and call_class(signal) == LOW
    d = {"action": "release_isolation" if release else "" if ordinary else "snapshot", "confidence": 0.0,
         "reversible": True, "escalate": False, "reasoning": lead, "explanation": card_lead, "escalation_reason": "",
         "suggested_steps": list(_CODE_STEPS)}
    # POL1 (#1415): the guards of the code's path, in the table's order (glorfindel/guards.py, BUDGET) — the
    # release's precondition (its warnings on the card) and its human, the ordinary's card, the snapshot's
    # ceiling (SEC-A3b, Q2: the code's path too), the attribution, the mode.
    mode_hold = guards.run(guards.BUDGET, {
        "decision": d, "signal": signal, "corroboration": state.get("corroboration"), "lead": lead,
        "release": release, "ordinary": ordinary, "mode": mode, "gate": gate})["mode_hold"]
    if mode_hold:
        d["escalation_reason"] = f"{lead} {d['escalation_reason']}"
    floor = "" if release or ordinary else agent._root_compromise_floor(d, signal, state.get("incident"))
    if floor and d["escalate"]:
        d["escalation_reason"] = f"{floor} — {lead}"
    elif d.get("held_by") == "attribution" and lead not in d["escalation_reason"]:
        d["escalation_reason"] = f"{lead} {d['escalation_reason']}"
    uncontained = ""
    if not (d["escalate"] or floor):
        contained, note = agent._contained_now(signal)
        if not contained:
            uncontained = (f"{card_lead} Only a snapshot answered: the VM is not isolated{note}, the attack may go on. "
                           "Judge whether to isolate the VM or block the source.")
    if ordinary and getattr(exc, "said", ""):       # MBC2c (P7): what the call refused asked, on its card
        d["suggested_steps"] = [*d["suggested_steps"], f"The call refused beyond the decision's share — {exc.said}."]
    reason = d.get("escalation_reason", "")
    return {
        **state,
        "card_reason": {"of": reason, "said": reason.replace(lead, card_lead)} if card_lead != lead and reason else {},
        "reasoning": d["reasoning"], "confidence": 0.0, "action": d["action"], "reversible": True,
        "explanation": d["explanation"], "escalate": d["escalate"],
        "escalation_reason": reason, "suggested_steps": d["suggested_steps"],
        "llm_usage": None, "autonomy_mode": mode, "mode_hold": mode_hold, "held_by": d.get("held_by", ""),
        "autonomy_gate": gate, "decision_temperature": None, "decision_draws": [],
        "decision_model": model if limited else "",
        "uncontained": uncontained, "floor": floor, "floor_card": bool(floor) and not d["escalate"],
        "floor_displaced": d.get("displaced", "") if floor else "", "ceiling": None, "ceiling_card": False,
    }
