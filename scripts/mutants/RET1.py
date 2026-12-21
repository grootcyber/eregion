"""RET1 (#2132): every reader of `_bare_nic_original` says the configuration unreadable, as the release does since
SUI1 — and the release says our quarantine NSG of the region found without our tag (Q6), never read.

M3162, M3163, M3164, M3380: the verification of a release, the reset, the unblock (`_original_away`, and the unblock
handing it its `failed`) read a bare NIC's tag in the VM's group alone, the config unreadable, and said « done » on a
read that did not happen (verified, `swept`, `unblocked`). M3381: the isolation's note (its verdict never changes).
M3382: the region's quarantine NSG without our tag passed by in silence, the release `released` while a pair of ours
may stay there (it is never read, never touched: only said).

The review r1: M3037, that line a failure again — every release of every VM of the region `release_partial`, its
probation never confirmed (a note, `older_left`, the verdict `released` kept). M3038, M2538: the release whose only
gap is the config unreadable, nothing of ours on a NIC, goes on — a probation prepared, an isolation state written
for a VM never isolated (`release_needed` refuses; the queue says the refusal on its receipt, the CLI's boundary
says any exception in one line). M3039: the lift of the exposed zone by its deadline not held on the config
unreadable — a card « lift failed », high, false.

M3162–M3164, M3380–M3382, M3037–M3039, M2538, the lot's whole range."""
VERIFY = "glorfindel/providers/azure/verify.py"
RESET = "glorfindel/providers/azure/reset_bare.py"
AWAY = "glorfindel/providers/azure/unblock_away.py"
UNBLOCK = "glorfindel/providers/azure/unblock.py"
QUARANTINE = "glorfindel/providers/azure/quarantine.py"
ORIGIN = "glorfindel/providers/azure/quarantine_origin.py"
RELEASE = "glorfindel/providers/azure/release.py"
GESTURES = "glorfindel/gestures.py"
QUEUE = "glorfindel/queue_watch.py"
EXPOSED = "glorfindel/exposed_blocks.py"
_B = "tests/unit/test_release_bare_nic.py::"
_Q = "tests/unit/test_release_regional_quarantine.py::test_a_quarantine_nsg_not_ours_is_never_touched"

MUTANTS = [
    ("M3162", "the verification of a release reads a bare NIC's tag in the VM's group alone, the config unreadable, "
     "in silence: verified on a read that did not happen (RET1)", VERIFY,
     "                    tagged = self._bare_nic_original(t0, rg, unknown)[0]     # the config unreadable: said (RET1)\n",
     "                    tagged = self._bare_nic_original(t0, rg)[0]\n"),
    ("M3163", "the reset of a bare NIC reads its tag in the VM's group alone, the config unreadable, in silence: "
     "`swept` on a read that did not happen (RET1)", RESET,
     "                original, q_bare = self._bare_nic_original(t0, rg, failed_early)   # the config unreadable: said (RET1)\n",
     "                original, q_bare = self._bare_nic_original(t0, rg)\n"),
    ("M3164", "the unblock's `_original_away` reads a bare NIC's tag in the VM's group alone, the config unreadable, "
     "in silence: `unblocked` on a read that did not happen (RET1)", AWAY,
     "        tagged, q_bare = self._bare_nic_original(t0, vm_rg, failed)     # the config unreadable: said (RET1)\n",
     "        tagged, q_bare = self._bare_nic_original(t0, vm_rg)\n"),
    ("M3380", "the unblock does not hand `_original_away` its `failed`: the config unreadable never reaches its "
     "verdict, `unblocked` (RET1)", UNBLOCK,
     "                original = self._original_away(t0, rg, failed)\n",
     "                original = self._original_away(t0, rg)\n"),
    ("M3381", "the isolation of a bare NIC reads its tag in the VM's group alone, the config unreadable, and notes "
     "nothing (RET1)", QUARANTINE,
     "                        prior = self._bare_nic_original(t, default_rg, said)[0]     # config unreadable: noted (RET1)\n",
     "                        prior = self._bare_nic_original(t, default_rg)[0]\n"),
    ("M3382", "the region's quarantine NSG without our tag passed by in silence: `released` while a pair of ours may "
     "stay there (RET1, Q6)", ORIGIN,
     "            failed.append(Note(f\"{q_rg}/{name}: the region's quarantine NSG is {QUARANTINE_UNOWNED}, never read \"\n"
     "                               \"(Q6): a pair of ours there is not looked for\"))      # RET1: said, untouched, a note\n",
     "            pass\n"),
    ("M3037", "the Q6 line a failure again: every release of every VM of the region `release_partial`, its probation "
     "never confirmed, its state kept (RET1, the review r1, 1)", RELEASE,
     "        r_failed = [s for s in r_failed if not isinstance(s, Note)]\n",
     "        pass\n"),
    ("M3038", "the release whose only gap is the config unreadable, nothing of ours on a NIC, goes on: a probation "
     "prepared, an isolation state written for a VM never isolated (RET1, the review r1, 2)", GESTURES,
     "    if unread and all(CONFIG_UNREAD in u for u in unread) and not verification.get(\"still_isolated\") \\\n"
     "            and not verification.get(\"original_unknown\"):\n",
     "    if False:\n"),
    ("M2538", "the queue does not say the refusal: a receipt `failed` on an exception, never `refused` with its "
     "reason (RET1, the review r1, 2)", QUEUE,
     "            raise aq.Refused(\"guard\", str(exc)) from None\n",
     "            raise\n"),
    ("M3039", "the lift of the exposed zone by its deadline not held on the config unreadable: `unblock_partial`, a "
     "card « lift failed », high, false, at each pass (RET1, the review r1, 3)", EXPOSED,
     "            if held := _config_unread():         # RET1 (the review r1, 3): as the Internet's lift, never a card\n"
     "                return _said_held(entry, why, held)\n",
     ""),
]

TESTS = {
    "M3162": f"{_B}test_the_verification_of_a_release_says_an_unreadable_config_never_verified",
    "M3163": f"{_B}test_the_reset_of_bare_nics_says_an_unreadable_config_partial",
    "M3164": f"{_B}test_the_unblock_of_bare_nics_says_an_unreadable_config_partial",
    "M3380": f"{_B}test_the_unblock_of_bare_nics_says_an_unreadable_config_partial",
    "M3381": f"{_B}test_the_isolation_notes_an_unreadable_config_its_verdict_unchanged",
    "M3382": f"{_Q}[tags0] {_Q}[tags1]",
    "M3037": f"{_Q}[tags0] {_Q}[tags1] tests/unit/test_release_regional_quarantine.py::"
             "test_the_lift_on_recovery_complete_beside_a_quarantine_nsg_not_ours_ends_its_probation",
    "M3038": f"{_B}test_the_cli_refuses_a_release_only_the_unreadable_config_keeps_from_verified "
             f"{_B}test_the_queue_refuses_it_too_and_says_why_on_its_receipt",
    "M2538": f"{_B}test_the_queue_refuses_it_too_and_says_why_on_its_receipt",
    "M3039": "tests/unit/test_exposed_lift_kept.py::"
             "test_the_config_unreadable_holds_the_lift_never_a_card_of_a_failed_lift",
}
