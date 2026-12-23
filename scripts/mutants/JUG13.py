"""JUG13 (#2186): To judge's batch bar on two lines — the count, the note and « clear » on one, the buttons on the
next, the verdicts then Ack and Skip, breaking only between them (Jonathan, 23/12) — eregion_console/static/
glorfindel.js (`_batchPanel`), glorfindel.html (the bar's rules). M10042–M10044: the buttons back on the note's
line; « clear » back among the buttons; the two groups made one (the line of the buttons breaks anywhere). M10046:
the note back to a base of 140 px (« clear » alone on a line under a bar of about 275 px, not 185).
Measured by tests/unit/test_console_judge_batch.py."""
JS = "eregion_console/static/glorfindel.js"
HTML = "eregion_console/static/glorfindel.html"
_T = "tests/unit/test_console_judge_batch.py"

MUTANTS = [
    ("M10042", "the buttons back on the line of the count and the note (JUG13)", HTML,
     "  .judge-bar-acts { flex-basis: 100%; display: flex;",
     "  .judge-bar-acts { display: flex;"),
    ("M10043", "« clear » back at the end of the buttons, as before (JUG13)", JS,
     "      <button class=\"action judge-clear\" ${_on('click', 'clearBatch', where)}>clear</button>\n"
     "      <div class=\"judge-bar-acts\"><span class=\"jb-grp\">\n",
     "      <div class=\"judge-bar-acts\"><span class=\"jb-grp\">\n"
     "        <button class=\"action judge-clear\" ${_on('click', 'clearBatch', where)}>clear</button>\n"),
    ("M10044", "the verdicts and Ack and Skip in one group: the line of the buttons breaks anywhere (JUG13)", JS,
     "      </span><span class=\"jb-grp\">\n        <button class=\"action\" title=\"Acknowledged, never judged",
     "        <button class=\"action\" title=\"Acknowledged, never judged"),
    ("M10046", "the note back to a base of 140 px: « clear » falls alone on a line under a bar of about 275 px "
     "(JUG13)", HTML,
     "  .judge-bar input { flex: 1 1 50px; min-width: 0;",
     "  .judge-bar input { flex: 1 1 140px; min-width: 0;"),
]

TESTS = {f"M{n}": _T for n in (*range(10042, 10045), 10046)}
