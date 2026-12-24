"""DEP7 (#2171): the candidate models of the harness, named in one place.

`make llm-compare MODELS=candidates` (scripts/llm_smoke.py --models candidates) plays the reference — the
model in service on Imladris, Glorfindel's default — then each candidate, in one pass under its ceilings
(harness_meter.Pass: each model's, the pass's total). A candidate whose provider's key is missing is skipped
with its reason, never the whole pass failed. A comparison only: never an attestation (H3 attests the model
in service, by its name).

The strings are LiteLLM's (provider/model). What LiteLLM 1.114.2 knows of each — its price, its tools, its
forced choice, our parameters — is read offline on its shipped map by tests/unit/test_harness_candidates.py; in
service its online map replaces the shipped one, and differs for some; docs/raisonnement.md says both. Loaded only for the token `candidates`: the probe of Imladris copies llm_smoke.py and
harness_meter.py alone (infra/glorfindel-host/cd/harness_probe.py, HARNESS)."""
from __future__ import annotations

from eregion_core.models import DEFAULT_LLM_MODEL

TOKEN = "candidates"

# The model in service, Glorfindel's default (Imladris runs it): every candidate is read against it.
REFERENCE = DEFAULT_LLM_MODEL

# The candidates of 22/12 (Jonathan's decision, DEP7).
CANDIDATES = (
    "anthropic/claude-sonnet-5-6",
    "anthropic/claude-opus-5-6",
    "openai/gpt-6.2-sol",
    "openai/gpt-6.1-terra",
    "openai/gpt-6-luna",
    "gemini/gemini-4-neon",
    "gemini/gemini-4-hydrogen",
    "gemini/gemini-4-carbon",
    "gemini/gemma-4-31b-it",
    "mistral/mistral-5-flash",
    "mistral/mistral-5-nano",
    "mistral/mistral-large-4",
)

# Cited, out of the default list: its price (8 / 40 $ per million tokens, in / out). LiteLLM 1.114.2's shipped map
# refuses `tool_choice` for it — decide forces its tool —; its online map, which replaces the shipped one in
# service, accepts it (22/12, docs/raisonnement.md, §7.5). Named explicitly to be played (MODELS=…).
CITED = ("openai/gpt-6.3-astra",)


def expand(models: list[str]) -> list[str]:
    """`models` with the token `candidates` replaced by the reference then the candidates — each model
    once, in the order first given."""
    out: list[str] = []
    for m in models:
        for name in ((REFERENCE, *CANDIDATES) if m == TOKEN else (m,)):
            if name not in out:
                out.append(name)
    return out
