"""SEC-A3f (#1405, Partie de #632): the proof of a connection by the blobs of the VNet flow logs
(docs/design/corroboration.md, §3.10, §7). Each mutant takes a piece back: the VM's address read in the line
(`HostIP`) instead of the registry's (M4534); the threshold by connection taken off — a handshake proves (M4583);
a 5-tuple denied, or to another port, counted (M4586); the check of the account's writers taken off — an account
a VM can write is a proof (M4587). Reserved by the design, measured by tests/unit/test_flow_blobs.py."""
SOURCE = "glorfindel/providers/azure/flow_blobs.py"
RECORDS = "glorfindel/providers/azure/flow_records.py"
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
]
TESTS = {
    "M4534": f"{_T}test_only_the_registry_s_addresses_count_never_the_line_s_computer_nor_host_ip",
    "M4583": f"{_T}test_a_handshake_proves_nothing",
    "M4586": f"{_T}test_a_tuple_that_is_not_a_connection_of_the_address_to_sshd_proves_nothing",
    "M4587": f"{_T}test_an_identity_of_a_vm_that_may_write_the_account_refuses_the_source",
}
