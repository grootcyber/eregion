"""WHO3 (#2063; Jonathan 17/12, on a mockup, « Qui a fait l'exercice », A): a card of the control plane says who made
the exercise, from what the watch writes (WHO2, WSUB1: glorfindel/caller_who.py).

  1. the badges named: « injector », purple, never green (`known: injector`); « ⚠ not the injector », « ⚠ not the
     Stratus engine », amber (the marks `not_by_injector`, `not_stratus_exercise`) — never raw any more;
  2. folded, a line Window under Who when the watch wrote `who.window`: the run, a link to its page, and the watch's
     phrase as it wrote it — kept in the sky's narrow list, as Who is;
  3. « ⚠ outside any window », amber: an injector made it, the cycle's source is `real`, and no window — `who_outside`,
     computed by the console (eregion_console/who_view.py), True only then; nothing said else, never a guess.

Everything from the store through _attr (#254, #257); the console reads no name, never the card's phrase.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import pytest

from eregion_console import who_view as wv
from tests.unit.test_console_judge_who import HTML, _run

EVIL = "<img src=x onerror=alert(1)>"
OID = "0c0ffee0-0000-4000-8000-0000000000aa"


def test_the_injector_purple_its_marks_amber_never_raw_never_green():
    """M2162: the injector raw again, grey (WHO2's word, « unknown to this page »). M2163: the marks raw."""
    got = _run(r"""
const b = (w, o) => _whoBadges(Object.assign({}, WHO, w), o);
emit(JSON.stringify({
  inj: b({ known: 'injector', name: 'sp-orodruin-example' }),
  op: b({ marks: ['not_by_injector'] }),
  engine: b({ known: '', marks: ['not_stratus_exercise'] }),
  outside: b({ known: 'injector' }, { who_outside: true }),
  notTrue: b({ known: 'injector' }, { who_outside: 'yes' }),
  author: _whoAuthor({ known: 'injector', name: 'sp-orodruin-example' }, 'k') }));""")
    assert got["inj"].count("jw-badge") == 1 and '<span class="jw-badge jw-inj" title="One of an injector' in got["inj"]
    assert ">injector</span>" in got["inj"] and "jw-raw" not in "".join(got.values())
    assert '<span class="jw-badge jw-me"' in got["op"] and ">⚠ not the injector</span>" in got["op"]
    assert '<span class="jw-badge jw-amb" title="An exercise window covered it, but the injector did not make' in got["op"]
    assert got["engine"].count("jw-badge") == 1 and '<span class="jw-badge jw-amb"' in got["engine"]
    assert ">⚠ not the Stratus engine</span>" in got["engine"]
    out = got["outside"]
    assert '<span class="jw-badge jw-amb" title="An injector made it, and the watch says no exercise window' in out
    assert out.index("jw-inj") < out.index(">⚠ outside any window</span>")
    assert "outside any window" not in got["notTrue"] and "outside any window" not in got["inj"]   # True only
    assert got["author"] == '<span class="jw-badge jw-inj">injector</span>'
    css = re.search(r"\.jw-inj \{([^}]*)\}", HTML).group(1)
    assert "var(--purple)" in css and "--green" not in css


def test_a_window_its_run_a_link_and_the_watchs_phrase_under_who_kept_in_the_sky():
    """M2164: the line Window gone — the run and why the card is real only in the grey phrase, unfolded."""
    got = _run(r"""
const win = { run: 'run-20261216-1840', why: 'not_injector', said: 'in an exercise window, not by the injector: real' };
emit(JSON.stringify({
  h: _jcHtml(CARD({}, { marks: ['not_by_injector'], window: win }), 'list', { line: true }),
  noRun: _whoLine(CARD({}, { window: { run: '', why: 'x', said: 'said only' } })),
  keyOnly: _whoLine(CARD({}, { window: { run: 'r1', why: 'not_engine' } })),
  empty: _whoLine(CARD({}, { window: {} })), arr: _whoLine(CARD({}, { window: ['r1'] })),
  str: _whoLine(CARD({}, { window: 'r1' })), none: _whoLine(CARD()) }));""")
    h = got["h"]
    win = re.search(r'<div class="judge-why judge-target jw-line jw-win"><span class="jw-lab">window</span>(.*?)</div>',
                    h).group(1)
    said = "in an exercise window, not by the injector: real"
    assert win == ('run <a href="/runs/run-20261216-1840" data-on-click="stop">run-20261216-1840</a> '
                   f'<span class="jw-dim" title="{said}">— {said}</span>')     # cut at two lines, whole in its title
    kept = re.findall(r'<div class="judge-why judge-target jw-line[^"]*"><span class="jw-lab">(\w+)</span>', h)
    assert kept == ["who", "window", "what"]
    assert '<span class="jw-lab">window</span><span class="jw-dim" title="said only">said only</span></div>' in got["noRun"]
    assert '>r1</a> <span class="jw-dim" title="not_engine">— not_engine</span></div>' in got["keyOnly"]   # its key
    for k in ("empty", "arr", "str", "none"):
        assert "jw-win" not in got[k] and "jw-who" in got[k], k


def test_everything_of_the_window_is_escaped():
    """M2165: the watch's phrase written raw (#254, #257). Its run escaped in the link, its key too."""
    got = _run(r"""
const E = '""" + EVIL + r"""';
const c = CARD({ id: 'e1', who_outside: true }, { known: 'injector', marks: ['not_by_injector', 'not_stratus_exercise'],
  window: { run: E, why: E, said: E } });
const out = [_jcHtml(c, 'list', { line: true }), _whoLine(CARD({}, { window: { run: '', why: E } }))];
_jcOpen.add('w|e1'); out.push(_jcHtml(c, 'w', {}));
out.push(_judgeGroupHead('k', [c, CARD({ id: 'e2' }, { known: 'injector' })], new Set()));
emit(JSON.stringify(out));""")
    for h in got:
        assert "<img" not in h, h
    assert 'href="/runs/%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E"' in got[0]
    assert "&lt;img src=x onerror=alert(1)&gt;</a>" in got[0] and "— &lt;img src=x onerror=alert(1)&gt;</span>" in got[0]
    assert '<span class="jw-dim" title="&lt;img src=x onerror=alert(1)&gt;">&lt;img src=x onerror=alert(1)&gt;</span>' \
        in got[1]
    assert '<span class="jw-badge jw-inj">injector</span> ×2' in got[3]
    assert '>⚠ 1 outside any window</span>' in got[3]                         # the review: the group says it too


def test_a_group_line_says_how_many_of_its_cards_are_outside_any_window():
    """M2168 (the review of WHO3): a folded group of real cards, an injector's out of any window, showed the purple
    « injector ×2 » alone — the amber only inside. As « ⚠ N new address » (JUG8): counted, its cards that say it.
    M2311 (WHO4): right after the authors, before the addresses — a loaded group's two lines never cut it."""
    got = _run(r"""
const inj = (id, o) => CARD(Object.assign({ id }, o), { known: 'injector' });
emit(JSON.stringify({
  two: _judgeGroupHead('k', [inj('e1', { who_outside: true }), inj('e2', { who_outside: true })], new Set()),
  one: _judgeGroupHead('k', [inj('e1', { who_outside: true }), inj('e2', { who_outside: null })], new Set()),
  none: _judgeGroupHead('k', [inj('e1', { who_outside: 'yes' }), inj('e2', {})], new Set()) }));""")
    assert '<span class="jw-new" title="An injector made it, and the watch says no exercise window covered it' in got["two"]
    assert ">⚠ 2 outside any window</span>" in got["two"] and ">⚠ 1 outside any window</span>" in got["one"]
    assert "outside any window" not in got["none"]                                          # True only
    assert re.search(r'<span class="jw-lab">who</span><span class="jw-badge jw-inj">injector</span> ×2 '
                     r'<span class="jw-new" title="[^"]*">⚠ 2 outside any window</span> <span class="jw-dim">· ', got["two"])

# ── who_outside: the console's one deduction ──────────────────────────────────────────────────────────────

def _who(**k) -> dict:
    return {"name": "sp-orodruin-example", "read_in": "caller", "oid": OID, "app": "", "ip": "10.20.0.4",
            "at": "2026-12-16T19:02:11+00:00", "status": "Succeeded", "marks": [], "known": "injector", **k}


def test_outside_only_an_injector_on_a_real_cycle_without_a_window():
    """M2166: the source not read — an exercise of the injector, in its window, said « outside any window »."""
    def card(source, **w):
        return {"id": "c1", "source": source, "who": _who(**w)}
    assert wv.outside(card("real"), {}) is True
    for c in (card("exercise"), card("unknown"), card(""), card(None), card("real", known="operator"),
              card("real", known=""), card("real", window={"run": "r1", "why": "not_engine", "said": "…"}),
              card("real", marks=["several_callers"]), {"id": "c1", "source": "real"},
              {"id": "c1", "source": "real", "who": "injector"}):
        assert wv.outside(c, {}) is None, c


def test_a_card_without_its_source_reads_its_line_in_the_store():
    """M2167: To judge's cards carry `exercise`, not `source` — without the store's line, never said there."""
    c = {"id": "c1", "who": _who()}
    assert wv.outside(c, wv.sources([{"id": "c1", "source": "real"}])) is True
    assert wv.outside(c, wv.sources([{"id": "c1", "source": "exercise"}])) is None
    assert wv.outside(c, wv.sources([{"id": "c2", "source": "real"}, "a line", {"source": "real"}])) is None
    assert wv.outside({**c, "source": "exercise"}, wv.sources([{"id": "c1", "source": "real"}])) is None   # its own first


pytest.importorskip("fastapi")


@pytest.fixture
def _cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runs").mkdir()


def test_to_judge_and_the_state_say_outside_any_window(_cwd):
    """The two ways the page reads its cards: To judge (no `source` on a card, the store's) and /api/state."""
    from glorfindel import escalations

    from .console_client import console

    vm = "/subscriptions/s/resourceGroups/rg-app/providers/Microsoft.Compute/virtualMachines/web"
    at = datetime.now(timezone.utc).isoformat()
    for sid, source, run in (("rule-role-0001", "real", ""), ("rule-role-0002", "exercise", "run-1"),
                             ("rule-role-0003", "unknown", "")):
        escalations.record(sid, vm, "", "control_plane_change", "Role assigned", severity="high",
                           rule_name="role-assigned", who=_who(at=at), source=source, exercise_run=run)
    want = {"rule-role-0001": True, "rule-role-0002": None, "rule-role-0003": None}
    cards = console().get("/api/to-judge").json()["cards"]
    assert {c["signal_id"]: c["who_outside"] for c in cards} == want
    state = console().get("/api/state").json()["escalations"]
    assert {e["signal_id"]: e["who_outside"] for e in state} == want
