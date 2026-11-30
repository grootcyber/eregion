"""WL2 (#1370): bree's journalctl routine set aside from `auditd-sensitive-root-command` in the bench's
client layer (infra/glorfindel-host/client_rules.bench.yaml) — one mutant per property the exclusion
holds: the account (its auid), no terminal, the arguments whole (nothing after), bree alone, one
record of each kind, the program by its path. Each one widens the exclusion, and an exec that must
stay a card no longer makes one. M8745–M8750, measured by tests/unit/test_bench_auditd_routine.py."""
BENCH = "infra/glorfindel-host/client_rules.bench.yaml"
_TESTS = "tests/unit/test_bench_auditd_routine.py"

MUTANTS = [
    ("M8745", "the auditd exclusion takes any human account, not celebrimbor's auid alone (WL2)", BENCH,
     "            and tostring(Syscall[0]) matches regex @\" auid=1000 \"\n",
     "            and tostring(Syscall[0]) matches regex @\" auid=[0-9]+ \"\n"),
    ("M8746", "the auditd exclusion takes an exec from a terminal, not cron's alone (WL2)", BENCH,
     "            and tostring(Syscall[0]) matches regex @\" tty=\\(none\\) \"\n",
     "            and tostring(Syscall[0]) matches regex @\" tty=\\S+ \"\n"),
    ("M8747", "the auditd exclusion no longer anchored at the end: an EXECVE record with a field "
     "after its arguments set aside (WL2)", BENCH,
     "a0=\"(/usr/bin/)?journalctl\" a1=\"--vacuum-time=14d\"$')\n",
     "a0=\"(/usr/bin/)?journalctl\" a1=\"--vacuum-time=14d\"')\n"),
    ("M8748", "the auditd exclusion on every VM, not bree alone (WL2)", BENCH,
     "      | where not(Computer == \"vm-celebrimbor-bree\"\n"
     "            and _ResourceId endswith \"/resourcegroups/rg-celebrimbor/providers/microsoft.compute/"
     "virtualmachines/vm-celebrimbor-bree\"\n"
     "            and array_length(Syscall) == 1",
     "      | where not(array_length(Syscall) == 1"),
    ("M8749", "the auditd exclusion reads one record of an event that holds two: a line written at the "
     "routine's serial chosen away (WL2)", BENCH,
     "            and array_length(Syscall) == 1 and array_length(Execve) == 1\n",
     "            and array_length(Syscall) >= 1 and array_length(Execve) >= 1\n"),
    ("M8750", "the auditd exclusion takes journalctl's arguments under any program, not "
     "/usr/bin/journalctl's alone (WL2)", BENCH,
     "                  and tostring(Syscall[0]) matches regex @' exe=\"/usr/bin/journalctl\"'\n",
     ""),
]
TESTS = {
    "M8745": f"{_TESTS}::test_another_account_is_a_card",
    "M8746": f"{_TESTS}::test_a_terminal_is_a_card",
    "M8747": f"{_TESTS}::test_an_execve_record_with_more_after_its_arguments_is_a_card",
    "M8748": f"{_TESTS}::test_another_vm_is_a_card",
    "M8749": f"{_TESTS}::test_two_records_at_one_serial_are_a_card",
    "M8750": f"{_TESTS}::test_another_sensitive_command_of_the_account_is_a_card",
}
