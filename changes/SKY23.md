### Fixed
- **The details window follows the browser's window** (SKY23, #2023; `docs/design/console.md`). Jonathan, from a
  34-inch screen to half of it and back, the details window open: « pas de rescaling des modales ? ». It read the
  lists' factor (SKY17) at its opening only: opened at x1.5 on the 34-inch screen then moved to half of it, it kept
  x1.5 and covered everything; opened at 1 there, it stayed small on the 34-inch screen. At each resize, the details
  window open now takes the lists' factor again, its 92vh bound with it; out of the full sky, 1. Closed, or a window
  never at the lists' factor (a confirmation from the table), a resize leaves it as it is. Measured in Chromium on the
  sample: x1.5 at 3423 x 1260, 1 at 1711 x 1260, x1.5 again, 1 in full HD.
  - Tests: `tests/unit/test_console_sky_labels.py` (the window across sizes; the resize handler itself, in and out
    of the full sky, the lists placed before the details window takes their zoom); mutants M7949–M7952 and M7956 (`scripts/mutants/SKY23.py`).
