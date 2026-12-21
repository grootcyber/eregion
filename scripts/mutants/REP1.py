"""REP1 (#2136; Jonathan's decision of 21/12, « la reprise finit la levée »): the resume of a partial lift finishes it.

M2539, M5272: the resume by the CLI, by the queue, finds nothing to release and says so — the probation the partial
lift prepared left `pending` for ever, its ports rule never taken off, the card that held the lift open. M5273: the
watch's lift on a new restore whose verdict prepares none (`exercise`) confirms no probation found `pending`
(`release_precondition.settle` reads the verdict alone). M5274 (RET1's review, tour 2): the exposed zone's
`_held_said` never emptied — a memory that grows with each block ever held, for the watch's life.

M2539, M5272–M5274, the lot's whole range."""
CLI = "glorfindel/cli.py"
QUEUE = "glorfindel/queue_watch.py"
PRECONDITION = "glorfindel/release_precondition.py"
EXPOSED = "glorfindel/exposed_blocks.py"
_R = "tests/unit/test_lift_resumed.py::"

MUTANTS = [
    ("M2539", "the CLI's resume of a partial lift finishes nothing: the probation left pending for ever, its ports rule "
     "never taken off (REP1)", CLI,
     ' for x in finish(resource_id, "cli", _record_manual_action).get("lines", [])]))\n',
     ' for x in []]))\n'),
    ("M5272", "the queue's resume of a partial lift finishes nothing: the receipt `nothing_to_release`, the probation "
     "left pending (REP1)", QUEUE,
     '            if done := finish(req.resource_id, f"queue:{req.service}"):\n',
     '            if done := {}:\n'),
    ("M5273", "the watch's lift on a verdict that prepares no probation confirms none found pending: the partial "
     "lift's probation left pending (REP1)", PRECONDITION,
     '    resumed = verdict.get("kind") != "probation" and lift_resume.pending(resource_id) is not None\n',
     '    resumed = False\n'),
    ("M5274", "the exposed zone's hold said never forgotten: `_held_said` grows with each block ever held (REP1, "
     "RET1's review)", EXPOSED,
     '        _held_said.pop(_held_key(entry), None)\n',
     '        pass\n'),
]

TESTS = {
    "M2539": f"{_R}test_the_cli_resume_finishes_the_lift",
    "M5272": f"{_R}test_the_queue_resume_finishes_the_lift",
    "M5273": f"{_R}test_the_watchs_lift_on_a_verdict_that_prepares_none_finishes_it",
    "M5274": "tests/unit/test_exposed_lift_kept.py::test_a_hold_said_is_forgotten_once_the_lift_is_no_longer_held",
}
