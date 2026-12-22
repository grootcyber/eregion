"""SUI6 (#2166): the follow-ups of the reviews of SKY24, VRS1 and N1221a — in the sky, a card's head held in its line
by a clip that never cuts the focus ring of its box nor of a group's fold (eregion_console/static/glorfindel.html).
M3073: the head a scroll box again (`overflow: hidden`), its edge cutting the rings; M3074: the clip without its
margin, the rings cut as well. Measured by tests/unit/test_console_sky_lists.py."""
HTML = "eregion_console/static/glorfindel.html"
_T = ("tests/unit/test_console_sky_lists.py::"
      "test_in_the_sky_a_card_s_head_never_cuts_the_focus_ring_of_its_box_nor_of_its_fold")

MUTANTS = [
    ("M3073", "a card's head in the sky a scroll box again: its edge cuts the focus ring of its box and of a group's "
     "fold (SUI6)", HTML,
     "  body.sky-full #judge-list .judge-head { min-width: 0; overflow: clip; overflow-clip-margin: 3px; }\n",
     "  body.sky-full #judge-list .judge-head { min-width: 0; overflow: hidden; }\n"),
    ("M3074", "a card's head in the sky clipped at its edge, no margin: the focus rings of its box and of a group's "
     "fold cut (SUI6)", HTML,
     "  body.sky-full #judge-list .judge-head { min-width: 0; overflow: clip; overflow-clip-margin: 3px; }\n",
     "  body.sky-full #judge-list .judge-head { min-width: 0; overflow: clip; }\n"),
]

TESTS = {"M3073": _T, "M3074": _T}
