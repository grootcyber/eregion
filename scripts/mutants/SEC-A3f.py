"""SEC-A3f (#1405, Partie de #632): the proof of a connection by the blobs of the VNet flow logs
(docs/design/corroboration.md, §3.10, §7). Each mutant takes a piece back: the VM's address read in the line
(`HostIP`) instead of the registry's (M4534); the threshold by connection taken off — a handshake proves (M4583);
a 5-tuple denied, or to another port, counted (M4586); the check of the account's writers taken off — an account
a VM can write is a proof (M4587), reserved by the design; from the first review, M8920–M8922. Measured by
tests/unit/test_flow_blobs.py."""
SOURCE = "glorfindel/providers/azure/flow_blobs.py"
RECORDS = "glorfindel/providers/azure/flow_records.py"
ACCESS = "glorfindel/providers/azure/flow_access.py"
QUERY = "glorfindel/corroboration_query.py"
CORE = "glorfindel/corroboration.py"
APPROVAL = "glorfindel/approval.py"
WAIT = "glorfindel/corroboration_wait.py"
BREAKER = "glorfindel/action_breaker.py"
_C = "tests/unit/test_corroboration.py::"
_T = "tests/unit/test_flow_blobs.py::"

MUTANTS = [
    ("M4534", "the VM's address read in the line (HostIP), not the registry's (SEC-A3f)", SOURCE,
     "        to = frozenset(a for _card, ips in cards for a in ips)    # the registry's addresses (M4534)\n",
     "        to = frozenset({canon_ip(claim.row.get(\"HostIP\"))})\n"),
    ("M4583", "the threshold by connection taken off: a handshake proves (SEC-A3f)", RECORDS,
     "        if not _beyond_handshake(a, th):        # M4583\n",
     "        if False:\n"),
    ("M4586", "a 5-tuple denied, or to another port, counted (SEC-A3f)", RECORDS,
     "    return t.direction == \"I\" and t.proto == TCP and t.dport == SSH_PORT and t.state != DENIED\n",
     "    return t.direction == \"I\" and t.proto == TCP\n"),
    ("M4587", "the check of the account's writers taken off: an account a VM writes is a proof (SEC-A3f)", SOURCE,
     "        refusal = self.refusal(resource_id)                    # M4587\n",
     "        refusal = \"\"\n"),
    # The first review (B1, B2): the assignments below the account (a container, a blob) left unread; the role
    # definitions kept across checks; a role definition written not counted (M8920–M8922).
    ("M8920", "the account's assignments read at and above it only: one on its container unseen (SEC-A3f)", ACCESS,
     "    url, params, pages = f\"{storage_id}/providers/Microsoft.Authorization/roleAssignments\", {}, 0\n",
     "    url, params, pages = f\"{storage_id}/providers/Microsoft.Authorization/roleAssignments\", "
     "{\"$filter\": \"atScope()\"}, 0\n"),
    ("M8921", "the role definitions kept across checks: a role rewritten since never read (SEC-A3f)", ACCESS,
     "    roles: dict = {}\n",
     "    roles = globals().setdefault(\"_KEPT_ROLES\", {})\n"),
    ("M8922", "a role definition written not counted as a way to write the flows (SEC-A3f)", ACCESS,
     "    \"Microsoft.Authorization/roleDefinitions/write\",       # a role it holds, rewritten to write\n",
     ""),
    # The second review (Codex, then Opus 5.5) and Jonathan's decisions of 01/12 (M8941–M8948).
    ("M8941", "the audit table back among the safe tables: a line a local account writes there acts alone (CR17)",
     QUERY, "    \"Perf\", \"StorageBlobLogs\", \"NTANetAnalytics\",\n",
     "    \"Perf\", \"StorageBlobLogs\", \"NTANetAnalytics\", AUDIT_TABLE,\n"),
    ("M8942", "a source that said no, the decision held before: its gate's card, one click (constat 7)", CORE,
     "            d[\"held_by\"] = HELD_REFUSED\n", "            pass\n"),
    ("M8943", "the one click no longer reads the card's verdict: an uncorroborated card of another type runs",
     APPROVAL, "    if isinstance(corr, dict) and corr.get(\"status\") == \"uncorroborated\":\n",
     "    if False:\n"),
    ("M8944", "a line and a session paired by their port alone, at any instant (constat 3)", RECORDS,
     "        if not any(port == a.sport and first - pair <= a.last_ms and a.first_ms <= last + pair\n",
     "        if not any(port == a.sport\n"),
    ("M8945", "a line out of the claim's own window counted for it (constat 3)", SOURCE,
     "                 for p, first, last in sshd.get(claim.ip, ()) if first <= end and last >= start]\n",
     "                 for p, first, last in sshd.get(claim.ip, ())]\n"),
    ("M8946", "a 5-tuple's sessions summed: an old session's counts lent to a handshake (constat 2)", RECORDS,
     "            if cur is None or t.state == \"B\":\n", "            if cur is None:\n"),
    ("M8947", "a second signal sent long ago by a stopped watch replayed after a restart (constat 4)", WAIT,
     "                elif e.get(\"state\") == SENT and e.get(\"by\") != _INSTANCE and self._stale(e):\n",
     "                elif e.get(\"state\") == SENT and e.get(\"by\") != _INSTANCE and False:\n"),
    ("M8948", "the breaker replays a held card whose proof does not stand (constat 5)", BREAKER,
     "    if not why and corr.get(\"status\") not in corroboration.PASSES:     # constat 5: its proof stands, or a human\n",
     "    if False:\n"),
]
TESTS = {
    "M4534": f"{_T}test_only_the_registry_s_addresses_count_never_the_line_s_computer_nor_host_ip",
    "M4583": f"{_T}test_a_handshake_proves_nothing",
    "M4586": f"{_T}test_a_tuple_that_is_not_a_connection_of_the_address_to_sshd_proves_nothing",
    "M4587": f"{_T}test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source",
    "M8920": f"{_T}test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source",
    "M8921": f"{_T}test_a_role_rewritten_since_the_last_check_is_read_as_it_is_now",
    "M8922": f"{_T}test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source",
    "M8941": f"{_C}test_the_audit_table_is_the_contract_s_and_never_a_proof",
    "M8942": f"{_C}test_a_source_that_said_no_is_never_one_click_whatever_gate_held_first",
    "M8943": f"{_C}test_the_one_click_refuses_any_card_whose_source_said_no",
    "M8944": f"{_T}test_a_line_and_its_session_pair_by_port_and_by_instant",
    "M8945": f"{_T}test_a_line_counts_for_its_own_window_never_for_another_read_with_it",
    "M8946": f"{_T}test_a_session_proves_on_its_own_counts_never_summed_with_an_older_one",
    "M8947": "tests/unit/test_corroboration_wait.py::"
             "test_a_second_signal_sent_long_ago_by_a_watch_that_stopped_is_never_replayed",
    "M8948": "tests/unit/test_action_breaker.py::test_a_card_whose_proof_does_not_stand_is_never_replayed",
}
