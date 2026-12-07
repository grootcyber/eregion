### Fixed
- **A price of $0 is believed for a local model alone; anywhere else it counts as an unknown price** (MBC3, #1863;
  `docs/operations.md`, « Le prix lu, et le modèle local », `docs/raisonnement.md` §2.5). LiteLLM 1.100.4's shipped
  map lists `anthropic/claude-sonnet-5-5` without a price and prices it $0, and LiteLLM falls back on that map
  without a word when its online map does not load: the watch's dollar breaker (PRT2) then counted nothing and
  never tripped. A $0 is now a price only for `ollama/…`, `ollama_chat/…`, or a model served at a local
  `GLORFINDEL_LLM_BASE_URL` (`localhost`, `host.docker.internal`, a loopback, private RFC 1918, ULA or link-local
  IP, read as written, never a DNS lookup; one pure function, `eregion_core.models.is_local`); anywhere else it is
  charged `GLORFINDEL_MODEL_UNKNOWN_CALL_USD` ($0.05). For a local model, a price LiteLLM cannot read (it raises:
  `ollama_chat/llama3`, `openai/<model>` at `http://localhost:8000`, measured on LiteLLM 1.100.4) counts $0 too, as
  a $0 read; a price above $0 read for a local model stays that price. Annatar's planner journal
  (`eregion_core/model_spend.py`, at the call's own address) takes the same rule; the harness meter
  (`scripts/harness_meter.py`, measuring only) believes a $0 for a local model alone and keeps a price it cannot
  read unknown. Known limit: a paid provider's model sent through a local relay (a LiteLLM proxy at
  `localhost:4000`) counts as local.
  - Tests: `tests/unit/test_model_price.py`; mutants M5591–M5592.

### Changed
- **The option « local model », and the model's price said at the watch's start** (MBC3, #1863;
  `glorfindel/model_price.py`). `GLORFINDEL_MODEL_LOCAL_CALLS_PER_DAY=N` counts each call at the real budget's day
  divided by N, whatever price LiteLLM reads (an unknown one too): N calls a day for a model LiteLLM cannot price
  (`openai/<model>` served by vLLM or LM Studio, `hosted_vllm/…`), each envelope and share then bounding so many
  calls. Malformed, 0 or less, not a whole number, above a billion, or with a real budget of $0, the option is off
  and the start says so in yellow — never a bound of 0, never none, never a start that fails; it never raises the
  ceiling per minute (PRT1). It counts this watch's own calls only: a line of Annatar's planner of an unknown price
  keeps the configured unknown price. At its start
  the watch prints one line: its model, whether it is local, the price read per million tokens in and out, its
  source (LiteLLM's online or shipped map, as LiteLLM recorded it at import: no request) and how the breaker counts
  it — in yellow when a call is counted at the unknown price, or when the option is set on a model that is not
  local and that LiteLLM prices above $0; for a local model at $0 it names the option for a bound a day. Passed to
  the watch's container by
  `docker-compose.yml`. The console's Guardrails section is unchanged: under the option, the dollars it shows are
  exact, each call being the real's day / N.
  - Tests: `tests/unit/test_model_price.py`; mutants M5593–M5594, M5598.
