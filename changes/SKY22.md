### Changed
- **On a wide screen, the sky's lists never grow past the circle's own scale** (SKY22, #2016;
  `docs/design/console.md`). Jonathan on a 34-inch screen: To judge and the live feed written too big beside the
  names drawn in the circle. SKY15's factor followed the room beside the circle (x1.5 at most), the circle only its
  height (its scale, the box's height / 920): on a 34-inch window the lists at x1.5 beside names at x1.26.
  `InfraSky.listZoom` now takes the least of x1.5, the room / 440 and the circle's scale: x1.26 there, the columns at
  554 px, the text of To judge and the feed at 13.9 px (16.5 before); a 4K window (3840 x 1800) still x1.5; nothing
  changes on a full HD screen. The details window (SKY17) follows the same factor.
  - Tests: `tests/unit/test_console_sky_lists.py`; mutant M7585 (`scripts/mutants/SKY22.py`), SKY15's M5527
    following the line.

### Fixed
- **A satellite that serves nothing stands on the side the others' lines leave free** (SKY22, #2016;
  `docs/design/console.md`). Grouped by resource group, a directory's workspace that served nothing (« 0 watched »)
  stood at the end of DETECT's arc, as every satellite serving nothing since SKY20: it pushed the watch's workspace to
  the other end, away from all it serves, its lines over the directory to its VMs. Each tile a module's satellites
  serve now counts on the side of the arc where it stands (never its satellite's mean): more of them towards the end,
  the one serving nothing goes first; otherwise at the end, as before. The others keep their order.
  - Tests: `tests/unit/test_console_sky.py` (`facing` alone: first, last, as many each way),
    `tests/unit/test_console_sky_labels.py` (SKY17's crowd, its places kept); mutants M7582–M7584
    (`scripts/mutants/SKY22.py`).
