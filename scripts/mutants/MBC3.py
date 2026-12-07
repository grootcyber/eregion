"""MBC3 (#1863): a price of 0 $ believed for a local model alone (eregion_core/models.py, glorfindel/model_budget.py),
the option « local model » and the line at the watch's start (glorfindel/model_price.py). M5591–M5594 and M5598 (r1), measured by
tests/unit/test_model_price.py."""
MB = "glorfindel/model_budget.py"
MODELS = "eregion_core/models.py"
PRICE = "glorfindel/model_price.py"
_T = "tests/unit/test_model_price.py"

MUTANTS = [
    ("M5591", "a 0 $ outside a local model believed: LiteLLM's shipped map prices 0 a model it lists without a "
     "price, the breaker counts nothing and never trips (MBC3)", MB,
     "    if cost == 0 and not local:\n"
     "        return None\n",
     "    if False:\n"
     "        return None\n"),
    ("M5592", "a model served at a private address no longer local: its 0 $ counted unknown, a vLLM on the LAN "
     "spends the day in a hundred calls (MBC3)", MODELS,
     "    return ip.is_loopback or ip.is_link_local or any(ip in net for net in _PRIVATE if net.version == ip.version)\n",
     "    return ip.is_loopback or ip.is_link_local\n"),
    ("M5593", "the option read as a number, not a whole count: « inf » counts each call 0 $ — no bound at all — and "
     "« 2.5 » half a call, never said off (MBC3)", PRICE,
     "        n = int(raw)\n",
     "        n = float(raw)\n"),
    ("M5594", "the start says LiteLLM's online map when its shipped map is loaded: the operator reads a price "
     "fresh that is not (MBC3)", PRICE,
     '_SOURCES = {"remote": ONLINE, "local": SHIPPED}\n',
     '_SOURCES = {"remote": ONLINE, "local": ONLINE}\n'),
    ("M5598", "under the option, a line of Annatar's planner of a price unknown counted at the watch's price of a call "
     "(the real / N): with N=10 000, $0.0005 for a call of another model, billed — the exercises' envelope "
     "a hundred times too wide (MBC3 r1)", MB,
     "(self._unknown_dollars if usd is None else usd)",
     "(self.unknown_usd if usd is None else usd)"),
]
TESTS = {
    "M5591": f"{_T}::test_a_zero_outside_a_local_model_is_unknown "
             f"{_T}::test_the_ledger_counts_a_zero_outside_a_local_model_at_the_unknown",
    "M5592": f"{_T}::test_a_local_model {_T}::test_a_zero_of_a_local_model_stays_zero",
    "M5593": f"{_T}::test_a_malformed_option_is_off_and_said "
             f"{_T}::test_a_malformed_option_leaves_the_dollars_and_is_said_at_the_start",
    "M5594": f"{_T}::test_the_map_s_source_is_read_from_litellm_s_record",
    "M5598": f"{_T}::test_the_option_leaves_the_planner_s_unknown_at_its_price",
}
