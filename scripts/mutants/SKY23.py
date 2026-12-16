"""SKY23 (Jonathan 16/12, from the 34″ to half of it and back, the details window open: « pas de rescaling des
modales ? »): the details window open takes the lists' zoom again at each resize — out of the full sky too, 1 there;
closed, or a window never at the lists' zoom, a resize leaves it. Each mutant takes a piece back: out of the full sky,
the resize returns before the details window, which keeps ×1.5 on a narrow window (M7949); a resize never takes the
details window again, its zoom read at its opening only (M7950); closed, the window still marked, the next one (a
confirmation from the table) zoomed at a resize (M7951); any window open zoomed at a resize, never at the lists' zoom
before (M7952). r1 (relecture 5.5): the details window taken again before the lists, at the zoom they had — one snap to
half the 34″ leaves it at ×1.5 (M7956). M7949–M7952 and M7956, measured by tests/unit/test_console_sky_labels.py."""
GF_JS = "eregion_console/static/glorfindel.js"
_L = "tests/unit/test_console_sky_labels.py::"

MUTANTS = [
    ("M7949", "out of the full sky, a resize returns before the details window (SKY23)", GF_JS,
     "requestAnimationFrame(() => { if (_skyFull()) { _skyLists(); _skyPlaceAll(); } _detailsRezoom(); });",
     "requestAnimationFrame(() => { if (_skyFull()) { _skyLists(); _skyPlaceAll(); _detailsRezoom(); } });"),
    ("M7950", "a resize never takes the details window again (SKY23)", GF_JS,
     "_skyPlaceAll(); } _detailsRezoom(); });", "_skyPlaceAll(); } });"),
    ("M7951", "closed, the details window still marked: the next window followed (SKY23)", GF_JS,
     "  delete document.querySelector('.modal').dataset.lists;                                 // SKY23: no longer followed\n",
     ""),
    ("M7952", "any window open zoomed at a resize (SKY23)", GF_JS,
     "  if (m && m.dataset.lists) _detailsZoom(m);", "  if (m) _detailsZoom(m);"),
    ("M7956", "the details window taken again before the lists, at their old zoom (SKY23 r1)", GF_JS,
     "requestAnimationFrame(() => { if (_skyFull()) { _skyLists(); _skyPlaceAll(); } _detailsRezoom(); });",
     "requestAnimationFrame(() => { _detailsRezoom(); if (_skyFull()) { _skyLists(); _skyPlaceAll(); } });"),
]
TESTS = {
    "M7949": _L + "test_a_resize_takes_the_details_window_again_out_of_the_full_sky_too",
    "M7950": _L + "test_a_resize_takes_the_details_window_again_out_of_the_full_sky_too",
    "M7951": _L + "test_the_details_window_open_follows_each_resize",
    "M7952": _L + "test_the_details_window_open_follows_each_resize",
    "M7956": _L + "test_a_resize_takes_the_details_window_again_out_of_the_full_sky_too",
}
