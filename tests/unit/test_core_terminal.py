"""What the core prints of the outside reaches the terminal as text, never as a command (SEC-Fb, #855).

``eregion_core/`` prints by Python's own ``print``, by a ``say`` its caller hands it (``print`` by default),
by ``sys.stderr`` (``store_guard``) and by ``logging`` (``model_spend``). None of them reads markup, but a
terminal obeys an escape sequence: an exception, a file name or a blob's name that carries ESC or a C1
control (0x9b, a one-byte CSI) could recolour the screen, clear it or write over a line. ``literal``
(``eregion_core/terminal.py``) shows them as ``\\x1b``; ``outside`` also escapes markup, for a sink that
reads it (Rich).

The behaviour tests run the real function, with an exception or a name carrying ``[/`` and ESC: nothing
raises, the text is printed literal, the gesture goes on; a witness with normal values prints as before.
The oracles read what reaches the terminal (A0), never a marker of the code. The last test reads the
sources: every call that prints an f-string with an outside value goes through the helper.
"""
from __future__ import annotations

import ast
import io
import json
import logging
from pathlib import Path

import pytest
from rich.console import Console

from eregion_core import terminal
from eregion_core.terminal import literal, outside

EVIL = "[/x] \x1b[31mred\x9b2J"
# A file name cannot hold "/": the same controls, and markup a Rich sink would obey.
EVIL_NAME = "k[bold]\x1b[31m\x9bJ"
RAW = ("\x1b", "\x9b")


def held(out: str, markup: str = "[/x]") -> None:
    """The controls shown, never written; the brackets kept as they were."""
    for c in RAW:
        assert c not in out, repr(out)
    assert "\\x1b[31m" in out and "\\x9b" in out, repr(out)
    assert markup in out, repr(out)


def _rich(text: str) -> str:
    buf = io.StringIO()
    Console(file=buf, force_terminal=False, width=200, color_system=None).print(text)
    return buf.getvalue()


# ── The helper ───────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("c, shown", [("\x1b", "\\x1b"), ("\x9b", "\\x9b"), ("\x7f", "\\x7f"),
                                      ("\r", "\\x0d"), ("\x00", "\\x00"), ("\x85", "\\x85"),
                                      ("\x07", "\\x07"), ("\x0b", "\\x0b")])
def test_literal_shows_each_control_never_writes_it(c, shown):
    assert literal(f"a{c}b") == f"a{shown}b"


def test_literal_leaves_normal_text_as_it_is():
    text = "[exercise] window run-1 — ✗ refusé : élan\tcol\n[bold]next[/bold] 100% {x}"
    assert literal(text) == text
    assert literal(None) == ""
    assert literal(ValueError("x [/y]")) == "x [/y]"
    assert literal(42) == "42"


def test_outside_reaches_a_rich_sink_as_text():
    """``[/x]`` would raise in Rich, ``[bold]`` be obeyed: through ``outside`` both print as written."""
    with pytest.raises(Exception):
        _rich("[/x] closes nothing")
    out = _rich(outside(EVIL))
    held(out)
    assert _rich(outside("[bold]x[/bold]")).strip() == "[bold]x[/bold]"
    assert _rich(outside("plain — é ✗")).strip() == "plain — é ✗"


class _Unsayable(Exception):
    """An exception from a library that cannot say itself: its ``str()`` raises."""
    def __str__(self):
        raise RuntimeError("no str")


def test_literal_and_outside_never_raise_on_a_value_that_cannot_say_itself():
    """Never more disruptive: a value whose ``str()`` raises is said by its type — the line still
    prints; a type's name carrying controls has them shown too."""
    assert literal(_Unsayable()) == "<_Unsayable: unprintable>"
    assert outside(_Unsayable()) == "<_Unsayable: unprintable>"
    assert _rich(outside(_Unsayable())).strip() == "<_Unsayable: unprintable>"
    evil_type = type("E[/x]\x1b[31m\x9b", (_Unsayable,), {})
    held(literal(evil_type()))
    held(_rich(outside(evil_type())))


def test_the_helper_imports_no_component():
    """D1: the core's helper never borrows Glorfindel's or Annatar's."""
    src = Path(terminal.__file__).read_text()
    tree = ast.parse(src)
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert not [m for m in names if m.split(".")[0] in ("glorfindel", "annatar", "gothmog",
                                                         "eregion_console")]


# ── print: the exercise windows and their channel ───────────────────────────────────────────

def test_a_window_not_published_is_said_literal(monkeypatch, capsys):
    from eregion_core import exercise, exercise_channel

    def refuse(window):
        raise RuntimeError(EVIL)
    monkeypatch.setattr(exercise_channel, "publish", refuse)
    exercise._publish({"run_id": "run-1"})              # never raises: the run goes on
    held(capsys.readouterr().out)


def test_a_window_published_says_nothing(monkeypatch, capsys):
    from eregion_core import exercise, exercise_channel
    monkeypatch.setattr(exercise_channel, "publish", lambda window: True)
    exercise._publish({"run_id": "run-1"})
    assert capsys.readouterr().out == ""


def test_a_run_report_not_published_is_said_literal(monkeypatch, capsys):
    from eregion_core import exercise_channel

    def refuse(run_id, runs_dir):
        raise RuntimeError(EVIL)
    monkeypatch.setattr(exercise_channel, "publish_run", refuse)
    assert exercise_channel.carry_run("run-1", "runs") is False
    held(capsys.readouterr().out)


def test_a_run_report_published_is_said_as_before(monkeypatch, capsys):
    from eregion_core import exercise_channel
    monkeypatch.setattr(exercise_channel, "publish_run", lambda run_id, runs_dir: "runs/run-1.json")
    assert exercise_channel.carry_run("run-1", "runs") is True
    assert capsys.readouterr().out == "[exercise-channel] run report published to Imladris: runs/run-1.json\n"


def test_a_pull_that_fails_is_said_literal_and_the_next_one_comes(monkeypatch, tmp_path, capsys):
    from eregion_core import exercise_channel as xc
    pulls = []

    def pull(directory, seen=None):
        pulls.append(directory)
        raise RuntimeError(EVIL)
    monkeypatch.setattr(xc, "channel_url", lambda: "https://example.invalid/c")
    monkeypatch.setattr(xc, "pull", pull)
    monkeypatch.setattr(xc, "_last_pull", -1e9)
    xc.pull_if_due(tmp_path, now=0.0)
    held(capsys.readouterr().out)
    xc.pull_if_due(tmp_path, now=xc.PULL_EVERY_S + 1)    # the lock released: the next pull comes
    assert len(pulls) == 2


# ── print: Orodruin's journal and its verdict ───────────────────────────────────────────────

def test_a_journal_line_not_pushed_off_the_host_is_said_literal(tmp_path, capsys):
    from eregion_core import orodruin

    def offhost(run_id, line, created=False):
        raise OSError(EVIL)
    audit = tmp_path / "audit.jsonl"
    s = orodruin.Session("r1", "annatar", 5, path=audit, offhost=offhost)
    s.before_call("run_command", "vm-1")                  # never raises: the call goes on
    held(capsys.readouterr().out)
    lines = [json.loads(x) for x in audit.read_text().splitlines()]
    assert [x["outcome"] for x in lines] == ["about_to_call", "offhost_failed"]
    assert "\x1b" in lines[1]["detail"]                   # the journal keeps what was said, as data


def test_a_journal_line_pushed_says_nothing(tmp_path, capsys):
    from eregion_core import orodruin
    s = orodruin.Session("r1", "annatar", 5, path=tmp_path / "audit.jsonl",
                         offhost=lambda run_id, line, created=False: None)
    s.before_call("run_command", "vm-1")
    assert capsys.readouterr().out == ""


def test_orodruins_verdict_is_said_literal(monkeypatch, capsys):
    from eregion_core import orodruin
    v = orodruin.Verdict(orodruin.PASSIVE, [{"code": "identity", "detail": EVIL}],
                         {"max_injections": 1}, notes=[{"code": "note", "detail": EVIL}])

    def refuse(verdict):
        raise RuntimeError(EVIL)
    monkeypatch.setattr(orodruin, "check", lambda: v)
    monkeypatch.setattr(orodruin, "publish_contract", refuse)
    assert orodruin.main() == 1
    out = capsys.readouterr().out
    held(out)
    assert out.count("\\x1b[31m") == 3                     # the publication, the missing, the note
    assert "orodruin: passive\n" in out


def test_orodruins_verdict_armed_is_said_as_before(monkeypatch, capsys):
    from eregion_core import orodruin
    v = orodruin.Verdict(orodruin.ARMED, [], {"max_injections": 20})
    monkeypatch.setattr(orodruin, "check", lambda: v)
    monkeypatch.setattr(orodruin, "publish_contract", lambda verdict: None)
    assert orodruin.main() == 0
    assert capsys.readouterr().out == "orodruin: armed\n  cap: {'max_injections': 20}\n"


# ── print: the enrollment read on the bench ─────────────────────────────────────────────────

def test_an_enrollment_unreadable_is_said_literal(capsys):
    from eregion_core.inscription import TagEnrollment
    te = TagEnrollment(bench="celebrimbor")

    def tags(resource_id):
        raise RuntimeError(EVIL)
    te.tags = tags
    assert te("/subscriptions/0/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/vm-1") is False
    out = capsys.readouterr().out
    held(out)
    assert out.startswith("[exercise] vm-1 not enrolled")


# ── print: the watch's local channel and the reports ────────────────────────────────────────

def test_a_local_file_refused_is_said_literal(tmp_path, capsys):
    from eregion_core import watch_channel
    watch_channel._say_local(tmp_path / EVIL_NAME, "a link: refused")
    held(capsys.readouterr().out, markup="[bold]")


def test_a_report_misplaced_is_said_literal(tmp_path, capsys):
    from eregion_core import run_report
    path = tmp_path / "runs" / "annatar" / f"{EVIL_NAME}.json"
    why = run_report._misplaced(path, {"metrics": {"injector": "gothmog", "kind": "fault"}})
    assert why                                             # still refused: never read from there
    held(capsys.readouterr().out, markup="[bold]")


def test_a_report_in_its_place_says_nothing(tmp_path, capsys):
    from eregion_core import run_report
    path = tmp_path / "runs" / "annatar" / "run-1.json"
    assert run_report._misplaced(path, {"metrics": {"injector": "annatar"}}) == ""
    assert capsys.readouterr().out == ""


# ── say: the request run on Orodruin ────────────────────────────────────────────────────────

def _runner(tmp_path, said, **kw):
    from eregion_core import exercise_runner as er
    return er.Runner(check=lambda: None, watch=lambda: "", runs_dir=tmp_path / "runs",
                     say=said.append, **kw)


def test_a_request_status_not_published_is_said_literal(tmp_path):
    from eregion_core import exercise_runner as er

    def refuse(status):
        raise RuntimeError(EVIL)
    said: list[str] = []
    r = _runner(tmp_path, said, publish=refuse)
    r._emit(er.Status("req-1"))                            # never raises: the request goes on
    assert len(said) == 1
    held(said[0])
    kept = json.loads((tmp_path / "runs" / "orodruin" / "requests" / "req-1.json").read_text())
    assert kept["request"] == "req-1"                      # kept on this host all the same


def test_a_target_unreadable_is_said_literal_and_left_out(tmp_path):
    from eregion_core import exercise_request as xr

    def read(rid):
        raise RuntimeError(EVIL)
    said: list[str] = []
    r = _runner(tmp_path, said, read_target=read)
    wire = xr.Wire("T1110.001", "/subscriptions/0/x/virtualMachines/vm-1", 1)
    assert r._read([wire]) == ({}, {})
    held(said[0])
    assert said[0].startswith("[request] vm-1: unreadable (")


def test_a_request_status_published_says_nothing(tmp_path):
    from eregion_core import exercise_runner as er
    said: list[str] = []
    _runner(tmp_path, said, publish=lambda status: None)._emit(er.Status("req-1"))
    assert said == []


# ── stderr: the guard of the stores ─────────────────────────────────────────────────────────

def test_the_store_guard_says_literal(monkeypatch, capsys):
    from eregion_core import store_guard
    monkeypatch.setattr(store_guard, "_said", set())
    store_guard._say(f"refused: {EVIL}")
    store_guard._say(f"refused: {EVIL}")                   # once per line, as before
    err = capsys.readouterr().err
    held(err)
    assert err.count("\n") == 1


# ── logging: the planner's spend ────────────────────────────────────────────────────────────

def test_a_spend_not_journaled_is_logged_literal(tmp_path, caplog):
    from eregion_core import model_spend

    def clock():
        raise RuntimeError(EVIL)
    with caplog.at_level(logging.WARNING, logger=model_spend.__name__):
        model_spend.record_unguarded(None, "campaign_plan", "m", None, None, clock=clock, root=tmp_path)
    held(caplog.text)


def test_a_spend_not_journaled_whose_error_cannot_say_itself_never_raises(tmp_path, caplog):
    """``record_unguarded`` never raises — not even on an error whose ``str()`` raises: the
    planner's call is never broken by its journal; the log says the error by its type."""
    from eregion_core import model_spend

    def clock():
        raise _Unsayable()
    with caplog.at_level(logging.WARNING, logger=model_spend.__name__):
        model_spend.record_unguarded(None, "campaign_plan", "m", None, None, clock=clock, root=tmp_path)
    assert "not journaled (<_Unsayable: unprintable>)" in caplog.text, caplog.text


# ── The command lines ───────────────────────────────────────────────────────────────────────

def test_the_watch_key_unavailable_is_said_literal(tmp_path, capsys):
    from eregion_core import watch_key
    d = tmp_path / EVIL_NAME
    d.mkdir()
    assert watch_key.main(["public", str(d)]) == 1
    held(capsys.readouterr().out, markup="[bold]")


def test_a_request_file_misnamed_is_said_literal(tmp_path, capsys):
    """The file names a request its content is not: refused before anything runs, its name said literal."""
    from eregion_core import exercise_request as xr
    from eregion_core import exercise_runner as er
    req = xr.new([("T1110.001", "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/"
                                "providers/Microsoft.Compute/virtualMachines/vm-1")])
    path = xr.write(req, tmp_path).rename(tmp_path / f"{EVIL_NAME}.json")
    assert er.main([str(path)]) == 1
    err = capsys.readouterr().err
    held(err, markup="[bold]")
    assert err.startswith("✗ request refused") and req.id in err


# ── Every outside value printed goes through the helper ─────────────────────────────────────

_SAID = {"literal", "shown", "outside"}


def _name(f) -> str:
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def _sink(call: ast.Call) -> bool:
    f = call.func
    if isinstance(f, ast.Name) and f.id in ("print", "say"):
        return True
    if isinstance(f, ast.Attribute) and f.attr == "say":
        return True
    return (isinstance(f, ast.Attribute) and f.attr == "write" and isinstance(f.value, ast.Attribute)
            and f.value.attr in ("stderr", "stdout"))


def _raw(node) -> list:
    """The values of an f-string printed as they came — neither ``!r`` nor through the helper."""
    while isinstance(node, ast.Subscript):
        node = node.value
    if isinstance(node, ast.Call) and _name(node.func) in _SAID:
        return []
    if isinstance(node, ast.BinOp):
        return _raw(node.left) + _raw(node.right)
    if isinstance(node, ast.JoinedStr):
        return [v for v in node.values if isinstance(v, ast.FormattedValue) and v.conversion != ord("r")
                and not (isinstance(v.value, ast.Call) and _name(v.value.func) in _SAID)]
    return []


def test_no_core_print_writes_an_outside_value_raw():
    core = Path(terminal.__file__).parent
    raw = []
    for p in sorted(core.glob("*.py")):
        for n in ast.walk(ast.parse(p.read_text())):
            if isinstance(n, ast.Call) and _sink(n) and any(_raw(a) for a in n.args):
                raw.append(f"{p.name}:{n.lineno}")
    assert raw == []


def test_the_guard_of_the_sources_sees_a_raw_print():
    """The witness of the test above: an f-string printed raw is seen, ``!r`` and the helper are not."""
    seen = [n for n in ast.walk(ast.parse(
        'print(f"a {e}")\nsay(f"b {x!r}")\nself.say(literal(f"c {e}"))\n'
        'sys.stderr.write(f"d {e}" + "\\n")\nprint(f"e {literal(e)}")'))
        if isinstance(n, ast.Call) and _sink(n) and any(_raw(a) for a in n.args)]
    assert [n.lineno for n in seen] == [1, 4]
