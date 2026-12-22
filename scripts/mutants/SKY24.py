"""SKY24 (#2151): To judge as wide as the circle lets it at its left (COL), and a card's head that cuts its time,
never the list scrolled sideways — eregion_console/static/infra_sky.js (`skyLists`), glorfindel.html (the sky's
rules of To judge). M7344–M7346: To judge held to 300 px again at the left of the circle; the time no longer gives
way (out of the list again); the head no longer held in its line.
Measured by tests/unit/test_console_sky_lists.py."""
SKY = "eregion_console/static/infra_sky.js"
HTML = "eregion_console/static/glorfindel.html"
_T = "tests/unit/test_console_sky_lists.py"

MUTANTS = [
    ("M7344", "To judge held to 300 px at the left of the circle, as before (SKY24)", SKY,
     "jd = corner('judge', true, COL, 10, 200, Math.floor(box.h * 0.45));",
     "jd = corner('judge', true, 300, 10, 200, Math.floor(box.h * 0.45));"),
    ("M7345", "a card's time no longer gives way in the sky: out of a narrow To judge, a bar to scroll it (SKY24)", HTML,
     "  body.sky-full #judge-list .judge-ts { flex-shrink: 1; min-width: 0; overflow: hidden;",
     "  body.sky-full #judge-list .judge-ts { flex-shrink: 0; min-width: 0; overflow: hidden;"),
    ("M7346", "the head no longer held in its line in the sky: what passes its edge shown out of the list (SKY24)", HTML,
     "  body.sky-full #judge-list .judge-head { min-width: 0; overflow: clip; overflow-clip-margin: 3px; }\n",
     "  body.sky-full #judge-list .judge-head { min-width: 0; }\n"),
]

TESTS = {f"M{n}": _T for n in range(7344, 7347)}
