"""MBC3 (#1863): the price the watch reads for its model, and the option « local model » — said at its start.

The breaker in dollars (PRT2, glorfindel/model_budget.py) counts each call at LiteLLM's price
(`litellm.completion_cost`). Three cases, measured on 07/12 with LiteLLM 1.100.4 (docs/raisonnement.md, docs/
operations.md, « Le budget du modèle »):
- **a model LiteLLM prices** above 0: counted at that price;
- **a local model** (`eregion_core.models.is_local`: `ollama/…`, `ollama_chat/…`, or `GLORFINDEL_LLM_BASE_URL` at a
  local address, read as written, never a DNS lookup): a price of 0 $ read, or a price LiteLLM cannot read (it
  raises: `ollama_chat/llama3`, `openai/<model>` at `http://localhost:8000`, measured on LiteLLM 1.100.4), counts
  0 — bounded by the ceiling per minute (PRT1) alone, the option below for a bound a day. A price above 0 read
  for a local model stays that price;
- **a model that is not local**: a 0 is a price unknown, `UNKNOWN_USD` a call — LiteLLM's shipped map prices 0 a
  model it lists without a price (anthropic/claude-sonnet-5-5 on 07/12), and LiteLLM falls back on that map
  without a word when its online map is not loaded at import: the breaker was blind. A model it cannot price
  (`openai/<model>` at a public or internal name, `hosted_vllm/…`): unknown too — about a hundred calls a day at
  the defaults, then the breaker trips; the option is its remedy.

**The option « local model »** (`LOCAL_CALLS_ENV`, `GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY=N`): N calls a day in the
place of dollars, whatever the price read — the way for a model served at an address this module does not read
as local (an internal name). Each call is counted the real's day divided by N (`REAL_USD / N`, the price of an
unknown call too): the machinery stays whole — the envelopes, a VM's share, the graves' reserve, the exercises —
each bound now so many calls (a VM's 3 $ of 5 $: 3/5 of N). Unset, it is off; malformed, 0 or less, not a whole
number, above `LOCAL_CALLS_MAX`: off, and said at the start — never a bound of 0 in silence, never none, never a
start that falls. It never raises the ceiling per minute (PRT1, glorfindel/decision_queue.py). The calls of
Annatar's planner it reads in its journal keep the price of the unknown configured (another model, billed).

**The line at the start** (`said`): the model, whether it is local, the price read (`$X/M in, $Y/M out`) and its
source — LiteLLM's online map or its shipped map, as LiteLLM says it loaded (`get_model_cost_map_source_info`,
read in this process: no request of ours, no call to the model) —, and how the breaker counts it. A price per
token comes from `litellm.cost_per_token`, which reads the map loaded, never the network.

**The map's refresh** (DEP7, #2171): from LiteLLM 1.114.2 its import installs its shipped map, then a thread of its
own (`REFRESH_THREAD`) fetches the online map and puts it in its place, about a second later (1.100.4 loaded it
during the import). The line waits for that thread, `REFRESH_WAIT_S` at most, before it reads the price and its
source: the price said is the one the breaker will count. Still loading past that wait: `loading`, said so — the
shipped map's price, until the online one replaces it. The two differ (docs/raisonnement.md, §7.5): on 22/12 the
shipped map of 1.114.2 prices anthropic/claude-sonnet-5-5 2 $ / 10 $ per million tokens — counted at that price,
no longer as an unknown.
"""
from __future__ import annotations

import math
import os
import threading
import time

from eregion_core import models

LOCAL_CALLS_ENV = "GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY"
LOCAL_CALLS_MAX = 10**9          # MBC3 r1: beyond, off — a whole number past a float's range would fail the start
ONLINE, SHIPPED, LOADING, UNREAD = "online", "shipped", "loading", "unread"
REFRESH_THREAD = "litellm-model-cost-map-refresh"     # DEP7: LiteLLM 1.114.2's thread that loads its online map
REFRESH_WAIT_S = 5.0                                  # the most the start waits for it
_SOURCES = {"remote": ONLINE, "local": SHIPPED}
_MILLION = 1_000_000


def local_calls(environ=None) -> tuple[int | None, str]:
    """(N, "") with the option on; (None, "") unset; (None, why) malformed, 0 or less, not a whole number, above
    `LOCAL_CALLS_MAX` — off, and the reason the start says. Never a bound of 0, never none in silence."""
    raw = str((os.environ if environ is None else environ).get(LOCAL_CALLS_ENV) or "").strip()
    if not raw:
        return None, ""
    try:
        n = int(raw)
    except ValueError:
        return None, (f"{LOCAL_CALLS_ENV} unreadable (a whole number of calls above 0 expected): the option "
                      "'local model' is off")
    if n <= 0:
        return None, (f"{LOCAL_CALLS_ENV} at {n} (a whole number of calls above 0 expected): the option 'local "
                      "model' is off")
    if n > LOCAL_CALLS_MAX:
        return None, (f"{LOCAL_CALLS_ENV} above {LOCAL_CALLS_MAX:,} calls a day (no bound at all): the option 'local "
                      "model' is off")
    return n, ""


def base_url(environ=None) -> str:
    """The address the watch's calls go to (`GLORFINDEL_LLM_BASE_URL`, glorfindel/agent.py), or ""."""
    return str((os.environ if environ is None else environ).get(models.BASE_URL) or "")


def _refreshed(wait_s: float) -> bool:
    """True once no thread of LiteLLM refreshes its map (`REFRESH_THREAD`), each waited for within `wait_s` in all —
    never longer; False when one still runs past it."""
    deadline = time.monotonic() + max(0.0, wait_s)
    for thread in threading.enumerate():
        if thread.name == REFRESH_THREAD:
            thread.join(max(0.0, deadline - time.monotonic()))
            if thread.is_alive():
                return False
    return True


def map_source(wait_s: float | None = None) -> str:
    """Where LiteLLM's map of prices came from, as LiteLLM recorded it: `online`, `shipped` (forced by
    LITELLM_LOCAL_MODEL_COST_MAP, or its fallback when the online map did not load), `loading` (the shipped map, its
    online map still loading after the wait), `unread` (a LiteLLM that does not say). Its refresh waited for first,
    `wait_s` at most (`REFRESH_WAIT_S` by default, DEP7). Read in this process: no request of ours."""
    try:
        from litellm.litellm_core_utils.get_model_cost_map import get_model_cost_map_source_info
        settled = _refreshed(REFRESH_WAIT_S if wait_s is None else wait_s)
        source = _SOURCES.get(str(get_model_cost_map_source_info().get("source")), UNREAD)
    except Exception:
        return UNREAD
    return LOADING if source == SHIPPED and not settled else source


def rates(litellm, model: str) -> tuple[float, float] | None:
    """($ per million tokens in, $ per million out) as LiteLLM prices `model` from its map loaded; None when it cannot
    (a model it has not mapped)."""
    try:
        read = litellm.cost_per_token(model=model, prompt_tokens=_MILLION, completion_tokens=_MILLION)
        inp, out = read
    except Exception:
        return None
    ok = all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in (inp, out))
    return (float(inp), float(out)) if ok else None


def _map(source: str) -> str:
    if source == LOADING:
        return "LiteLLM's shipped map, its online map still loading"
    return f"LiteLLM's {source} map" if source in (ONLINE, SHIPPED) else "LiteLLM's map (its source unread)"


def _counted(read, local: bool, source: str, *, calls, per_call, real_usd, unknown_usd) -> tuple[str, bool]:
    """How the breaker counts a call of this model, and whether it is said loud: a price unknown; the option on a
    model LiteLLM prices above 0 that is not local (calls stand in for dollars really spent)."""
    priced = read is not None and read != (0.0, 0.0)
    if calls:
        return (f"local model: {calls} calls a day — each counted ${per_call:.4f} (the real's ${real_usd:.2f} / "
                f"{calls}), whatever the price read"
                + ("; LiteLLM prices this model above $0 and it is not local: calls stand in for dollars really "
                   "spent" if priced and not local else ""), priced and not local)
    if priced:
        return "counted at this price", False
    if local:              # a 0 read, or a price LiteLLM cannot read: 0 for a local model (MBC3 r1)
        return (f"local ($0, bounded by the ceiling per minute) — for a bound a day: {LOCAL_CALLS_ENV}=N", False)
    if read is None:
        return f"unknown — each call counted ${unknown_usd:.2f}", True
    return (f"unknown — $0 for a model that is not local: each call counted ${unknown_usd:.2f}"
            + (" (the shipped map lists it without a price; LiteLLM did not load its online map)"
               if source == SHIPPED else ""), True)


def said(model: str, litellm, *, base: str, calls: int | None, off: str, per_call: float | None, real_usd: float,
         unknown_usd: float, source: str | None = None) -> tuple[str, bool]:
    """The line at the watch's start, and whether it is said loud (a call counted at the price of the unknown):
    « model price: <model> (not local) — $2.00/M in, $10.00/M out (LiteLLM's online map): counted at this price »."""
    local = models.is_local(model, base)
    source = map_source() if source is None else source
    read = rates(litellm, model) if litellm is not None else None
    price = (f"${read[0]:.2f}/M in, ${read[1]:.2f}/M out ({_map(source)})" if read is not None
             else "no price LiteLLM knows")
    counted, loud = _counted(read, local, source, calls=calls, per_call=per_call, real_usd=real_usd,
                             unknown_usd=unknown_usd)
    line = f"model price: {model} ({'local' if local else 'not local'}) — {price}: {counted}"
    return line + (f"; {off}" if off else ""), loud or bool(off)
