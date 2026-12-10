"""MIN087 (#1966): the minor points of the reviews of 10/12 — the guard of orodruin-start's ssh-keyscan line, the
tightened init markers of scripts/tf_ip.py (OI4), the graves' reserve when the essential entries are not read (STB1).
M6095–M6099.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
MAKE = "Makefile"
TF_IP = "scripts/tf_ip.py"
BS = "eregion_console/budget_status.py"
T = "tests/unit/test_tf_ip.py::"
S = "tests/unit/test_status_budget.py::"

NOT_READ = S + "test_the_essential_entries_not_read_never_say_no_essential_entry"

MUTANTS = [
    ("M6095", "`priorities` in error read as no essential entry: the graves' reserve said as its floor alone, « no "
     "essential entry », while the entries were not read (MIN087, STB1)", BS,
     "    count = None if (prio or {}).get(\"error\") else n if isinstance(n, int) and not isinstance(n, bool) else 0\n",
     "    count = n if isinstance(n, int) and not isinstance(n, bool) else 0\n"),
    ("M6096", "orodruin-start's guard on the ssh-keyscan line taken out: an address gone after the start sends "
     "ssh-keyscan to an empty host for two minutes (MIN087, OI4)", MAKE,
     ' ip="$(if $(ORO_START_UPDATES),$(ORO_IP))"; [ -n "$$ip" ] || { echo "✗ No Orodruin address (ORO_IP empty): '
     'nothing is sent, nothing is updated. The VM stays started: make orodruin-stop to stop it" >&2; exit 1; }; \\\n',
     ' ip="$(if $(ORO_START_UPDATES),$(ORO_IP))"; \\\n'),
    ("M6097", "the init markers widened back to « terraform init » anywhere: an error that only mentions it sends "
     "the operator to init for nothing (MIN087, OI4)", TF_IP,
     "    \"run \\\"terraform init\\\"\",\n", "    \"terraform init\",\n"),
    ("M6098", "the essential entries not read hiding the reserve touched or spent: « not known — at least its "
     "floor » while the real's spend has eaten into it (MIN087, STB1)", BS,
     "    if count is None and left >= floor - 1e-9:",
     "    if count is None:"),
    ("M6099", "the config not read taken for the essential entries not read: the reserve said « not known » while "
     "the watch counts no essential entry then (MIN087, STB1)", BS,
     "    count = None if (prio or {}).get(\"error\") else n if isinstance(n, int) and not isinstance(n, bool) else 0\n",
     "    count = None if (prio is None or (prio or {}).get(\"error\")) else n if isinstance(n, int) and not "
     "isinstance(n, bool) else 0\n"),
]
TESTS = {
    "M6095": NOT_READ,
    "M6096": T + "test_orodruin_start_refuses_an_address_gone_by_the_ssh_keyscan_line",
    "M6097": T + "test_an_error_that_only_mentions_terraform_init_is_not_said_repaired_by_it",
    "M6098": S + "test_the_essential_entries_not_read_still_say_the_reserve_touched_or_spent",
    "M6099": S + "test_the_config_not_read_through_main_counts_no_essential_entry",
}
