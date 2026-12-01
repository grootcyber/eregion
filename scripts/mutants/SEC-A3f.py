"""SEC-A3f (#1405, Partie de #632): the proof of a connection by the blobs of the VNet flow logs
(docs/design/corroboration.md, §3.10, §7). Each mutant takes a piece back: the VM's address read in the line
(`HostIP`) instead of the registry's (M4534); the threshold by connection taken off — a handshake proves (M4583);
a 5-tuple denied, or to another port, counted (M4586); the check of the account's writers taken off — an account
a VM can write is a proof (M4587), reserved by the design; from the first review, M8920–M8922. Measured by
tests/unit/test_flow_blobs.py."""
SOURCE = "glorfindel/providers/azure/flow_blobs.py"
RECORDS = "glorfindel/providers/azure/flow_records.py"
ACCESS = "glorfindel/providers/azure/flow_access.py"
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
]
TESTS = {
    "M4534": f"{_T}test_only_the_registry_s_addresses_count_never_the_line_s_computer_nor_host_ip",
    "M4583": f"{_T}test_a_handshake_proves_nothing",
    "M4586": f"{_T}test_a_tuple_that_is_not_a_connection_of_the_address_to_sshd_proves_nothing",
    "M4587": f"{_T}test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source",
    "M8920": f"{_T}test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source",
    "M8921": f"{_T}test_a_role_rewritten_since_the_last_check_is_read_as_it_is_now",
    "M8922": f"{_T}test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source",
}
