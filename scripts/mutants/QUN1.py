"""QUN1 (#2120): `quarantine_unowned` (N1220a) said on every path that reads an isolation's check — the graph after
`isolate_vm` (its notification), a human's approval of an isolation, the reassertion's pass before a put-back (once
while the list does not change) — in the re-read's words, one place (`glorfindel/isolation_note.py`). A note only:
`verified` and the escalation as without it.

M4836–M4838 of the lot's range."""
NOTE = "glorfindel/isolation_note.py"
APPROVAL = "glorfindel/approval.py"
REASSERT = "glorfindel/reassert.py"
_T = "tests/unit/test_quarantine_unowned_said.py"

MUTANTS = [
    ("M4836", "the graph's notification never names a NIC held on our untagged quarantine NSG: its DNS/IMDS unjudged "
     "unsaid after isolate_vm (QUN1)", NOTE,
     "    notes += [unowned] if (unowned := quarantine_unowned_said(outcome)) else []\n",
     ""),
    ("M4837", "a human's approval of an isolation keeps quiet on a NIC held on our untagged quarantine NSG (QUN1)",
     APPROVAL,
     "    if action == \"isolate_vm\" and (unowned := quarantine_unowned_said(verification)):\n",
     "    if False and (unowned := quarantine_unowned_said(verification)):\n"),
    ("M4838", "the pass says a NIC on our untagged quarantine NSG at every pass, one line a minute, its list unchanged "
     "(QUN1)", REASSERT,
     "    if unowned != state.get(\"quarantine_unowned\"):\n",
     "    if unowned:\n"),
]

TESTS = {
    "M4836": f"{_T}::test_the_graph_says_it_in_the_notification_and_keeps_its_verdict",
    "M4837": f"{_T}::test_the_approval_says_it_in_its_answer_and_keeps_its_verdict",
    "M4838": f"{_T}::test_the_pass_does_not_say_it_again_while_it_does_not_change",
}
