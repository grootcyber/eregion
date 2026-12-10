"""MKI1 (#1933): make -i is refused by the Makefile, as it is read, before anything runs.

Under make -i (typed, --ignore-errors, or an i in an exported MAKEFLAGS or GNUMAKEFLAGS), make ignores the
error of a recipe line and of a prerequisite: a guard's exit 1 on a line of its own, or a guard that is a
prerequisite, no longer stops the command it protects. DRL2g found 116 such pairs besides the drill's;
Jonathan's decision (10/12): refuse -i everywhere, at the head of the Makefile, rather than rework the
targets one by one. The refusal reads the first word of MAKEFLAGS, the one-letter flags (empty without
them, hence the - before it): an i in a long option, in an option's argument or in a typed value does not
count. .IGNORE, which would do the same from the Makefile itself, is declared nowhere.

The oracle is the journal of a fake python (PYTHON=), which logs every call — the recipes' and the read
$(shell …) of the drill's exports (drill_ops.py autostart-id, retention) alike: under -i it stays empty,
and the refusal's words are in stderr; never the exit code alone. Neutral targets only: the drill with a
fake python and a fake terraform (no host key read: no address, known_host.sh says so and stops), the
disarming, a local read (report-eval), the default goal. Measured under make 4.3 (the workstation) and
4.4.1 (the CI's runner, the python:3.12 image).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SAID = "would ignore the guards' refusals: nothing done"
# The drill's guard's own words (DRL2e, DRL2f, DRL2g): never reached under -i.
DRILL_SAID = ("comes from the environment: nothing done", "in an exported MAKEFLAGS or GNUMAKEFLAGS: nothing done",
              "nothing armed")

pytestmark = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


def _make(tmp_path: Path, *args: str, environ: dict | None = None, makefile: Path | None = None):
    """``make -C <root> PYTHON=<fake> <args>``, a fake terraform (its outputs: none) first on the PATH, a
    make typed in a shell (none of the test's own MAKEFLAGS, MAKELEVEL); returns make's result and the
    fake python's journal, every call."""
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    tf = bindir / "terraform"
    tf.write_text('#!/bin/sh\ncase "$*" in *-json*) echo "{}";; *) exit 1;; esac\n')
    tf.chmod(0o755)
    log = tmp_path / "python.log"
    fake_py = bindir / "python"
    fake_py.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {log}\n")
    fake_py.chmod(0o755)
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKEFLAGS", "GNUMAKEFLAGS", "MAKELEVEL", "MFLAGS", "MAKEFILES", "DRILL", "TARGETS", "DAYS",
                        "AT", "RETENTION")}
    env.update({"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path), **(environ or {})})
    cmd = ["make", "-C", str(ROOT), *(["-f", str(makefile)] if makefile else []), f"PYTHON={fake_py}", *args]
    res = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120)
    return res, (log.read_text().splitlines() if log.exists() else [])


# Every form of -i: typed, long, with other flags, exported in MAKEFLAGS or GNUMAKEFLAGS. The assignment in
# MAKEFLAGS after its "--": a form make 4.3 and make 4.4.1 both read (4.4 makes a goal of a word that is no
# assignment, and refuses an invalid option from the environment).
_REFUSED = {
    "-i": (("-i",), {}),
    "--ignore-errors": (("--ignore-errors",), {}),
    "-ki": (("-ki",), {}),
    "-ni": (("-ni",), {}),
    "-i -j4": (("-i", "-j4"), {}),
    "MAKEFLAGS=i": ((), {"MAKEFLAGS": "i"}),
    "MAKEFLAGS=ik": ((), {"MAKEFLAGS": "ik"}),
    "MAKEFLAGS=i -- X=1": ((), {"MAKEFLAGS": "i -- X=1"}),
    "GNUMAKEFLAGS=i": ((), {"GNUMAKEFLAGS": "i"}),
}
_ANY_TARGET = {
    "drill-arm": ("orodruin-drill-arm", "DRILL=banc-hebdo", "TARGETS=vm-a"),
    "drill-check": ("orodruin-drill-check", "DRILL=banc-hebdo", "TARGETS=vm-a"),
    "drill-disarm": ("orodruin-drill-disarm",),
    "local-read": ("report-eval",),
    "default-goal": (),
}


@pytest.mark.parametrize("target", sorted(_ANY_TARGET))
@pytest.mark.parametrize("form", sorted(_REFUSED))
def test_every_form_of_make_i_is_refused_before_anything_runs(tmp_path, form, target):
    """Nothing runs, whatever the target: no recipe, no prerequisite (orodruin-known, not skipped here),
    no read $(shell …) — the fake python's journal stays empty — and the refusal says why."""
    flags, environ = _REFUSED[form]
    res, journal = _make(tmp_path, *flags, *_ANY_TARGET[target], environ=environ)
    assert journal == [], (form, target, journal)
    assert SAID in res.stderr and res.returncode != 0, res.stderr
    assert "Run it again without -i" in res.stderr


@pytest.mark.parametrize("ignore", [(("-i",), {}), ((), {"MAKEFLAGS": "i"}), ((), {"GNUMAKEFLAGS": "i"})])
@pytest.mark.parametrize("case", ["legitimate", "days_exported", "arming_without_targets"])
def test_under_make_i_the_drill_is_refused_before_its_own_guard(tmp_path, ignore, case):
    """Under -i, the drill's arming is refused before its guard of origin is ever read: a legitimate
    arming, a DAYS exported, an arming without TARGETS — none reaches drill_ops.py, not even its reads
    (autostart-id, retention), and the words are MKI1's, never the guard's (DRL2g's one shell stays,
    defence in depth: tests/unit/test_drill_ops.py measures it on a copy without this head)."""
    flags, environ = ignore
    args = ["orodruin-drill-arm", "DRILL=banc-hebdo", "TARGETS=vm-a"]
    if case == "days_exported":
        environ = {**environ, "DAYS": "tue,fri"}
    elif case == "arming_without_targets":
        args.remove("TARGETS=vm-a")
    res, journal = _make(tmp_path, *flags, *args, environ=environ)
    assert journal == [], journal
    assert SAID in res.stderr, res.stderr
    assert not any(words in res.stderr for words in DRILL_SAID), res.stderr


# The legitimate calls, as before: their call reaches the fake python, and no refusal is said. A real
# sub-make (a parent make running $(MAKE)) hands its own MAKEFLAGS — flags and long options alike.
_LEGITIMATE = {
    "bare": ((), {}),
    "-k": (("-k",), {}),
    "-j4": (("-j4",), {}),
    "-n": (("-n",), {}),
    "-s": (("-s",), {}),
    "--no-print-directory": (("--no-print-directory",), {}),
    "-o orodruin-known": (("-o", "orodruin-known"), {}),
    "an i in a typed value": (("NOTE=ici", "WHY=-i"), {}),
    "an i in MAKEFLAGS' long options": ((), {"MAKEFLAGS": " --no-print-directory --warn-undefined-variables"}),
    "a sub-make": ((), {"MAKELEVEL": "1", "MAKEFLAGS": "s -- NOTE=ici"}),
}
_CALLED = {"orodruin-drill-check": "infra/orodruin/drill_ops.py check", "report-eval": "scripts/report_eval.py"}


@pytest.mark.parametrize("target", sorted(_CALLED))
@pytest.mark.parametrize("form", sorted(_LEGITIMATE))
def test_the_legitimate_calls_go_on_as_before(tmp_path, form, target):
    """-k, -j4, -n, -s, -C (always given), --no-print-directory, -o with an i in its argument, an i in a
    typed value or in MAKEFLAGS' long options, a sub-make (MAKELEVEL=1, whose MAKEFLAGS assignment the
    drill's guard leaves to its parent, DRL2e): no refusal, the call goes on."""
    flags, environ = _LEGITIMATE[form]
    extra = ("DRILL=banc-hebdo", "TARGETS=vm-a") if target == "orodruin-drill-check" else ()
    res, journal = _make(tmp_path, *flags, target, *extra, environ=environ)
    assert SAID not in res.stderr and res.returncode == 0, (form, res.stderr)
    if "-n" in flags:
        assert _CALLED[target] in res.stdout, res.stdout
    else:
        assert any(line.startswith(_CALLED[target]) for line in journal), journal


def test_a_real_sub_make_with_its_parents_flags_goes_on(tmp_path):
    """A parent make running $(MAKE) -C <root> hands its MAKEFLAGS (-k, -s, --no-print-directory, a value
    with an i): the child is no make -i."""
    parent = tmp_path / "parent.mk"
    parent.write_text(f"all:\n\t+$(MAKE) -C {ROOT} report-eval\n")
    res, journal = _make(tmp_path, "-k", "-s", "--no-print-directory", "-f", str(parent), "NOTE=ici")
    assert SAID not in res.stderr and res.returncode == 0, res.stderr
    assert any(line.startswith("scripts/report_eval.py") for line in journal), journal


def test_a_parent_make_i_refuses_its_sub_make_too(tmp_path):
    """make -i on a parent makefile outside the repository: its sub-make into the repository reads the i
    in the MAKEFLAGS it is handed, and refuses before anything."""
    parent = tmp_path / "parent.mk"
    parent.write_text(f"all:\n\t+$(MAKE) -C {ROOT} report-eval\n")
    res, journal = _make(tmp_path, "-i", "-f", str(parent))
    assert journal == [] and SAID in res.stderr, (journal, res.stderr)


def test_a_read_shell_after_the_head_never_runs_under_make_i(tmp_path):
    """The refusal is the Makefile's first statement: a read-time $(shell …) right after the first
    definition (PYTHON :=) — where an include, a $(shell) or an $(eval) would sit — never runs under -i.
    The same copy without -i runs it: the probe works."""
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    anchor = "PYTHON := .venv/bin/python\n"
    assert text.count(anchor) == 1
    probe = tmp_path / "Makefile.probe"
    probe.write_text(text.replace(anchor, anchor + "_MKI1_PROBE := $(shell $(PYTHON) read-probe)\n"))
    res, journal = _make(tmp_path, "-i", "report-eval", makefile=probe)
    assert journal == [] and SAID in res.stderr, (journal, res.stderr)
    plain = tmp_path / "plain"
    plain.mkdir()
    res, journal = _make(plain, "report-eval", makefile=probe)
    assert res.returncode == 0 and journal[0] == "read-probe", (journal, res.stderr)


def test_the_makefile_declares_no_ignore():
    """.IGNORE (with or without prerequisites) would ignore recipe errors from the Makefile itself, as -i
    does: it is declared nowhere, comments aside."""
    code = "\n".join(line for line in (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
                     if not line.lstrip().startswith("#"))
    assert not re.search(r"(?<![\w.-])\.IGNORE(?![\w.-])", code)
