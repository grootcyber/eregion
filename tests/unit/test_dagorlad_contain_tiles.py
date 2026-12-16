"""DAG1 (#2034): the tiles of the time to contain never say a time nobody counted.

Dagorlad (Runs), every T0 of the 30 days not believed: the tile said `detect 0s` — `detect_s` null, written
`dur(Number(null))`, a perfect detection — and `— nothing contained alone` beside a tile that said `1 of 5`, the run
contained alone giving no time since its T0 is not believed. Now:

- `detect` and `decide` said only for a median there is; none: `no time counted`;
- `nothing contained alone` only when none was; contained without a time: said, counted, and its reason
  (`T0 not believed`) only when it is sure — every detected run's T0 refused;
- the same on the overview (`TIME TO CONTAIN · REAL`) and on a campaign's RESPONSE line.

The page's own functions run (`tests/unit/js_engine.py`): `renderIndicators`, `renderContainment` (injector.js),
`indicators` (overview.js), with `dur` (exercises.js) as the pages load it. Mutants M1606–M1609
(`scripts/mutants/DAG1.py`); JUG12's (DAG1's relecture), M2983–M2986: Runs reads the server's count of the runs
contained alone without a time whose T0 is refused (`untimed_refused`), and RESPONSE counts them without a median. No network, no Azure, no model.
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.unit import js_engine

STATIC = Path(__file__).resolve().parents[2] / "eregion_console" / "static"
INJ = (STATIC / "injector.js").read_text()
OV = (STATIC / "overview.js").read_text()
EX = (STATIC / "exercises.js").read_text()

_ESC = """const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g,
  ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
"""


def _contain(**over) -> dict:
    base = {"detect_s": None, "decide_s": None, "contain_s": None, "detected": 5, "decided": 0, "contained": 0,
            "t0_refused": 0, "t0_purged": 0, "t0_request_unread": 0, "t0_confronted": True}
    return {**base, **over}


def _alone(**over) -> dict:
    base = {"contained": 0, "shadow": 0, "of": 5, "attacks": 5, "faults_mistaken": 0, "disruptive_on_faults": 0}
    return {**base, **over}


def _exercises_tile(contain: dict, alone: dict) -> str:
    """The first tile of Dagorlad's Runs, as renderIndicators writes it."""
    ind = {"window_days": 30, "contain": contain, "alone": alone}
    html = js_engine.run(_ESC + "const _el = { innerHTML: '' };\nconst $ = () => _el;\n"
                         + f"const S = {{ errors: {{}}, ind: {json.dumps(ind)} }};\n"
                         + js_engine.take(EX, "dur") + js_engine.take(INJ, "renderIndicators")
                         + "renderIndicators();\nemit(_el.innerHTML);")
    tiles = html.split('<div class="ind ')
    assert len(tiles) == 3, html
    return tiles[1]


def _real_tile(contain: dict, alone: dict) -> str:
    """The overview's TIME TO CONTAIN · REAL, as indicators() writes it."""
    ind = {"window_days": 30, "t0": "detection", "contain": contain, "alone": alone,
           "wrong": {"days_30": {"judged": 0}, "days_7": {"judged": 0}},
           "coverage": {"implemented_detected": 0, "implemented": 0, "catalog_detected": 0, "catalog": 0,
                        "faults": 0, "regressed": []},
           "last_proof": None, "stalest": []}
    html = js_engine.run(_ESC + f"const D = {{ ind: {json.dumps(ind)} }};\n"
                         + js_engine.take(EX, "dur") + js_engine.take(OV, "box", "pc", "indicators")
                         + "emit(indicators());")
    tiles = html.split('<div class="ind ')
    assert len(tiles) == 6, html
    return tiles[1]


def _response(summary: dict, incidents: list[dict]) -> str:
    """A campaign's RESPONSE line, as renderContainment writes it."""
    camp = {"summary": summary, "incidents": incidents, "faults": [], "notes": []}
    html = js_engine.run(_ESC + "const vmName = rid => String(rid || '').split('/').pop();\n"
                         "const pct = c => (typeof c === 'number' ? `${Math.round(c * 100)}%` : '');\n"
                         + js_engine.take(INJ, "secs", "renderContainment")
                         + f"emit(renderContainment({json.dumps(camp)}));")
    return html.split('<div class="dtitle">', 1)[1].split("</div>", 1)[0]


def _incident(run_id: str, outcome: str, t: float | None, refused: str = "") -> dict:
    return {"run_id": run_id, "ttp": "T1486", "target": "vm-dag1", "outcome": outcome, "label": outcome,
            "action": "isolate_vm", "confidence": 0.9, "time_to_contain_s": t, "t0_refused": refused}


# ── Dagorlad, Runs: TIME TO CONTAIN · EXERCISES ──────────────────────────────────────────────


def test_every_t0_refused_says_no_time_never_a_perfect_detection():
    """The case of the issue: 5 detected, every T0 refused, one contained alone — no `detect 0s`, no `nothing
    contained alone`; no time counted, and why (M1606, M1607)."""
    tile = _exercises_tile(_contain(t0_refused=5), _alone(contained=1))
    assert "0s" not in tile
    assert "no time counted (5 detected attack runs, 30 d)" in tile
    assert '<span class="val">— no time counted: T0 not believed</span>' in tile
    assert "1 contained alone without a time" in tile
    assert "nothing contained alone" not in tile
    assert tile.startswith('warn"')


def test_a_median_of_zero_is_a_median_and_is_said():
    """A real median of 0 s is said: the fix reads null, not a falsy number."""
    tile = _exercises_tile(_contain(detect_s=0, decide_s=4, contain_s=30, contained=1), _alone(contained=1))
    assert "detect 0s · decide 4s (median, 5 detected attack runs, 30 d)" in tile
    assert '<span class="val">30s</span>' in tile


def test_a_decision_timed_without_a_detection_time_says_only_the_decision():
    tile = _exercises_tile(_contain(decide_s=40, t0_refused=1), _alone())
    assert '<span class="sub">decide 40s (median, 5 detected attack runs, 30 d)' in tile


def test_contained_without_a_time_some_t0_believed_gives_no_reason_it_cannot_be_sure_of():
    """Two T0 refused of five, one run contained alone and untimed: its T0 may be believed (a read-back without its
    hour) — `no time counted`, never `T0 not believed` (M1608)."""
    tile = _exercises_tile(_contain(detect_s=30, decide_s=40, t0_refused=2), _alone(contained=1))
    assert "detect 30s · decide 40s (median, 5 detected attack runs, 30 d)" in tile
    assert '<span class="val">— no time counted</span>' in tile
    assert "1 contained alone without a time" in tile
    assert "nothing contained alone" not in tile


def test_the_reason_read_from_the_servers_count_of_the_runs_contained_without_a_time():
    """M2985 (JUG12, DAG1's relecture): two T0 refused of five, the one run contained alone without a time among them —
    the server counts it (`untimed_refused`), so Runs says why, as RESPONSE does; one of two without a time not refused:
    no reason. A host from before the count: the rule of before (every detected run's T0 refused)."""
    sure = _exercises_tile(_contain(detect_s=30, t0_refused=2, untimed_refused=1), _alone(contained=1))
    assert '<span class="val">— no time counted: T0 not believed</span>' in sure
    assert "1 contained alone without a time" in sure
    half = _exercises_tile(_contain(detect_s=30, t0_refused=2, untimed_refused=1), _alone(contained=2))
    assert '<span class="val">— no time counted</span>' in half and "2 contained alone without a time" in half
    before = _exercises_tile(_contain(detect_s=30, t0_refused=2), _alone(contained=1))
    assert '<span class="val">— no time counted</span>' in before


def test_nothing_contained_says_so():
    tile = _exercises_tile(_contain(detect_s=30, decide_s=40), _alone())
    assert '<span class="val">— nothing contained alone</span>' in tile
    assert "without a time" not in tile
    assert tile.startswith('"')


def test_a_median_with_every_run_timed_is_quiet():
    tile = _exercises_tile(_contain(detect_s=30, decide_s=40, contain_s=120, contained=2), _alone(contained=2))
    assert '<span class="val">2m00</span>' in tile
    assert "without a time" not in tile
    assert tile.startswith('"')


def test_a_median_beside_runs_without_a_time_says_of_how_many():
    tile = _exercises_tile(_contain(detect_s=30, decide_s=40, contain_s=120, contained=2), _alone(contained=3))
    assert '<span class="val">2m00</span>' in tile
    assert "1 contained alone without a time (median of 2)" in tile
    assert tile.startswith('warn"')


def test_no_detected_run_says_so():
    tile = _exercises_tile(_contain(detected=0), _alone(of=0, attacks=0))
    assert "no detected attack run in 30 d" in tile
    assert "— nothing contained alone" in tile


# ── The overview: TIME TO CONTAIN · REAL ──────────────────────────────────────────────────────


def test_the_real_tile_says_a_containment_without_a_time_never_nothing():
    """An incident contained alone whose read-back has no hour: counted, never `nothing contained alone` (M1609)."""
    tile = _real_tile(_contain(detected=3, decide_s=12, contained=0), _alone(contained=1, of=3))
    assert '<div class="val">— no time counted</div>' in tile
    assert "1 contained alone without a time" in tile
    assert "nothing contained alone" not in tile
    assert tile.startswith('warn"')


def test_the_real_tile_says_nothing_contained_when_none_was():
    tile = _real_tile(_contain(detected=3, decide_s=12), _alone(of=3))
    assert '<div class="val">— nothing contained alone</div>' in tile
    assert "without a time" not in tile


def test_the_real_tile_keeps_its_median():
    tile = _real_tile(_contain(detected=3, decide_s=12, contain_s=90, contained=2), _alone(contained=2, of=3))
    assert '<div class="val">90s</div>' in tile
    assert "without a time" not in tile


# ── A campaign: RESPONSE ──────────────────────────────────────────────────────────────────────


def test_a_campaign_with_every_containment_untimed_by_a_refused_t0_says_so():
    line = _response({"incidents": 2, "contained": 1, "median_s": None},
                     [_incident("r1", "contained_alone", None, "window refused"), _incident("r2", "escalated", None)])
    assert "time to contain — no time counted: T0 not believed" in line
    assert "nothing contained alone" not in line


def test_a_campaign_untimed_for_another_reason_sends_to_each_incident():
    line = _response({"incidents": 2, "contained": 1, "median_s": None},
                     [_incident("r1", "contained_alone", None), _incident("r2", "escalated", None)])
    assert "time to contain — no time counted (1 contained alone without a time, each incident says why)" in line


def test_a_campaign_without_a_median_counts_those_contained_without_a_time():
    """M2983, M2984 (JUG12, DAG1's relecture): without a median, RESPONSE counts them as beside one; « T0 not believed »
    only when every one has its T0 refused — one of two refused, each incident says why."""
    two = [_incident("r1", "contained_alone", None, "window refused"), _incident("r2", "contained_alone", None, "late")]
    both = _response({"incidents": 2, "contained": 2, "median_s": None}, two)
    assert "time to contain — no time counted: T0 not believed (2 contained alone without a time)" in both
    one = _response({"incidents": 2, "contained": 2, "median_s": None},
                    [two[0], _incident("r2", "contained_alone", None)])
    assert "time to contain — no time counted (2 contained alone without a time, each incident says why)" in one
    bare = _response({"incidents": 1, "contained": 1, "median_s": None}, [])
    assert "time to contain — no time counted (each incident says why)" in bare


def test_a_campaign_median_says_those_left_without_a_time():
    line = _response({"incidents": 3, "contained": 2, "median_s": 75.0},
                     [_incident("r1", "contained_alone", 75.0), _incident("r2", "contained_alone", None, "refused"),
                      _incident("r3", "escalated", None)])
    assert "time to contain 1 min 15 s (median, 1 contained alone without a time)" in line


def test_a_campaign_with_nothing_contained_says_so():
    line = _response({"incidents": 1, "contained": 0, "median_s": None}, [_incident("r1", "escalated", None)])
    assert "time to contain — nothing contained alone" in line
