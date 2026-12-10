"""MKI1 (#1933): make -i is refused by the Makefile, as it is read, before anything runs.

Under make -i (typed, --ignore-errors, or an i in an exported MAKEFLAGS or GNUMAKEFLAGS), make ignores the
error of a recipe line and of a prerequisite: a guard's exit 1 on a line of its own, or a guard that is a
prerequisite, no longer stops the command it protects. DRL2g found 116 such pairs besides the drill's;
Jonathan's decision (10/12): refuse -i everywhere, at the head of the Makefile, rather than rework the
targets one by one. The refusal reads the first word of MAKEFLAGS, the one-letter flags (empty without
them, hence the - before it): an i in a long option, in an option's argument or in a typed value does not
count. .IGNORE, which would do the same from the Makefile itself, is declared nowhere; nor is any assignment
of MAKEFLAGS or GNUMAKEFLAGS, which would give -i after the head.

MAKEFLAGS or GNUMAKEFLAGS given on the command line (typed, or after the "--" of an exported MAKEFLAGS or
GNUMAKEFLAGS) is refused first, in its own words (MKI1 r1): such a MAKEFLAGS replaces the value the -i
refusal reads while make keeps its -i, and such a GNUMAKEFLAGS=i gives make -i without writing it in
MAKEFLAGS; a MAKEFLAGS=--no-print-directory typed was refused with -i's words. An exported MAKEFLAGS is no
assignment: make reads it as its flags, the -i refusal judges them.

The oracle is the journal of a fake python (PYTHON=), which logs every call — the recipes' and the read
$(shell …) of the drill's exports (drill_ops.py autostart-id, retention) alike: under -i it stays empty,
and the refusal's words are in stderr; never the exit code alone. Neutral targets only: the drill with a
fake python and a fake terraform (an address from the documentation range, its throwaway host key pinned
beforehand: no ssh-keyscan; OI4 refuses an empty one), the disarming, a local read (report-eval), the default goal. Measured under make 4.3 (the workstation) and
4.4.1 (the CI's runner, the python:3.12 image).

MKI2 (#1938): make --eval (or -E), typed or exported, whatever its value, is refused first, before MKI1's
blocks: its text is read before the Makefile and could undo its guards (--eval=MAKEFLAGS= emptied, under make
4.3, the MAKEFLAGS MKI1's head reads: MKI1 r2).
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
CMDLINE_SAID = "given on the command line would hide make's own flags from the -i check: nothing done"
EVAL_SAID = "puts text before the Makefile and could undo its guards: nothing done"
# The drill's guard's own words (DRL2e, DRL2f, DRL2g): never reached under -i.
DRILL_SAID = ("comes from the environment: nothing done", "in an exported MAKEFLAGS or GNUMAKEFLAGS: nothing done",
              "nothing armed")

pytestmark = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


ORO_IP = "192.0.2.10"


def _pin(tmp_path: Path) -> str:
    """A throwaway ed25519 host key for ORO_IP, in the known_hosts orodruin-known reads by default
    ($HOME/.eregion/orodruin_known_hosts): its fingerprint."""
    key = tmp_path / "oro_host_key"
    if not key.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    pub = key.with_suffix(".pub")
    kind, blob = pub.read_text().split()[:2]
    known = tmp_path / ".eregion" / "orodruin_known_hosts"
    known.parent.mkdir(exist_ok=True)
    known.write_text(f"{ORO_IP} {kind} {blob}\n")
    return subprocess.run(["ssh-keygen", "-lf", str(pub)], capture_output=True, text=True,
                          check=True).stdout.split()[1]


def _make(tmp_path: Path, *args: str, environ: dict | None = None, makefile: Path | None = None):
    """``make -C <root> PYTHON=<fake> <args>``, a fake terraform (its outputs: an address, nothing else)
    first on the PATH, Orodruin's host key pinned (OI4: an empty address refuses orodruin-known), a make
    typed in a shell (none of the test's own MAKEFLAGS, MAKELEVEL); returns make's result and the fake
    python's journal, every call."""
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    tf = bindir / "terraform"
    tf.write_text(f'#!/bin/sh\ncase "$*" in *-json*) echo "{{}}";; *public_ip*) echo {ORO_IP};; *) exit 1;; esac\n')
    tf.chmod(0o755)
    keyscan = bindir / "ssh-keyscan"                 # never reached: the key is pinned
    keyscan.write_text("#!/bin/sh\nexit 1\n")
    keyscan.chmod(0o755)
    fingerprint = _pin(tmp_path)
    log = tmp_path / "python.log"
    fake_py = bindir / "python"
    fake_py.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {log}\n")
    fake_py.chmod(0o755)
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKEFLAGS", "GNUMAKEFLAGS", "MAKELEVEL", "MFLAGS", "MAKEFILES", "DRILL", "TARGETS", "DAYS",
                        "AT", "RETENTION")}
    env.pop("ORO_KNOWN_HOSTS", None)
    env.update({"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path),
                "ORO_SSH_FINGERPRINT": fingerprint, **(environ or {})})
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


# MAKEFLAGS or GNUMAKEFLAGS given on the command line: typed, or after the "--" of an exported MAKEFLAGS or
# GNUMAKEFLAGS (make reads it as typed). Without the refusal, the first six run every recipe line under -i
# (fault-rate: "Error 1 (ignored)" after its DAYS guard, then the call); the last two were refused with
# -i's words though no -i was given.
_CMDLINE_REFUSED = {
    "-i MAKEFLAGS=": (("-i", "MAKEFLAGS="), {}),
    "-i MAKEFLAGS:=k": (("-i", "MAKEFLAGS:=k"), {}),
    "MAKEFLAGS='i -- MAKEFLAGS=' exported": ((), {"MAKEFLAGS": "i -- MAKEFLAGS="}),
    "GNUMAKEFLAGS='i -- MAKEFLAGS=' exported": ((), {"GNUMAKEFLAGS": "i -- MAKEFLAGS="}),
    "GNUMAKEFLAGS=i": (("GNUMAKEFLAGS=i",), {}),
    "MAKEFLAGS=' -- GNUMAKEFLAGS=i' exported": ((), {"MAKEFLAGS": " -- GNUMAKEFLAGS=i"}),
    "MAKEFLAGS=--no-print-directory": (("MAKEFLAGS=--no-print-directory",), {}),
    "MAKEFLAGS='MAKEFLAGS=--no-print-directory' exported": ((), {"MAKEFLAGS": "MAKEFLAGS=--no-print-directory"}),
    # MKI1 r2: a GNUMAKEFLAGS typed (empty) beside -i, as MAKEFLAGS= beside it.
    "-i GNUMAKEFLAGS=": (("-i", "GNUMAKEFLAGS="), {}),
}
_CMDLINE_TARGETS = {
    "fault-rate, its guard on a line of its own": ("fault-rate", "DAYS=invalid"),
    "drill-check": ("orodruin-drill-check", "DRILL=banc-hebdo", "TARGETS=vm-a"),
    "local-read": ("report-eval",),
}


@pytest.mark.parametrize("target", sorted(_CMDLINE_TARGETS))
@pytest.mark.parametrize("form", sorted(_CMDLINE_REFUSED))
def test_makeflags_given_on_the_command_line_is_refused_before_anything_runs(tmp_path, form, target):
    """MAKEFLAGS or GNUMAKEFLAGS given on the command line hides make's own flags from the -i refusal (or
    gives -i without them): refused first, in its own words — nothing runs, not the fault-rate guard's
    ignored error and its call, not the drill's reads; never -i's words."""
    flags, environ = _CMDLINE_REFUSED[form]
    res, journal = _make(tmp_path, *flags, *_CMDLINE_TARGETS[target], environ=environ)
    assert journal == [], (form, target, journal, res.stderr)
    assert CMDLINE_SAID in res.stderr and res.returncode != 0, res.stderr
    assert "Pass the flags themselves, or export MAKEFLAGS" in res.stderr
    assert SAID not in res.stderr and "(ignored)" not in res.stderr, res.stderr


def test_a_guard_on_a_line_of_its_own_stops_its_call_without_make_i(tmp_path):
    """fault-rate's DAYS guard is a recipe line of its own: without -i, its exit 1 stops the call (the fake
    python's journal empty); were -i given from the Makefile itself (a MAKEFLAGS += -i after the head), the
    error would be ignored and the call would run. With a valid DAYS, the same target reaches its call."""
    res, journal = _make(tmp_path, "fault-rate", "DAYS=invalid")
    assert journal == [] and res.returncode != 0, (journal, res.stderr)
    assert "(ignored)" not in res.stderr, res.stderr
    plain = tmp_path / "plain"
    plain.mkdir()
    res, journal = _make(plain, "fault-rate", "DAYS=7")
    assert res.returncode == 0 and journal == ["-m analysis.fault_rate --runs-dir runs --days 7"], (journal, res.stderr)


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
    # An i in an option's argument that does enter MAKEFLAGS under make 4.4.1 (" -Iinfra", " --debug=i"),
    # after its first word; make 4.3 leaves them out of it.
    "-I infra": (("-I", "infra"), {}),
    "--debug=i": (("--debug=i",), {}),
    "an i in a typed value": (("NOTE=ici", "WHY=-i"), {}),
    "an i in MAKEFLAGS' long options": ((), {"MAKEFLAGS": " --no-print-directory --warn-undefined-variables"}),
    # Exported, never typed: no assignment, make reads it as its flags (its origin is not the command line).
    "MAKEFLAGS=--no-print-directory exported": ((), {"MAKEFLAGS": "--no-print-directory"}),
    "GNUMAKEFLAGS=--no-print-directory exported": ((), {"GNUMAKEFLAGS": "--no-print-directory"}),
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
    assert CMDLINE_SAID not in res.stderr and EVAL_SAID not in res.stderr, (form, res.stderr)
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


# ── MKI2 (#1938): make --eval refused, typed or exported, whatever its value ─────────────────────
#
# --eval's text is read before the Makefile: --eval=MAKEFLAGS= emptied, under make 4.3, the MAKEFLAGS MKI1's
# head reads — -i --eval=MAKEFLAGS= typed, or MAKEFLAGS='i --eval=MAKEFLAGS=' exported, ran fault-rate's call
# after its ignored guard (MKI1 r2); make 4.4.1 re-reads MAKEFLAGS after such an assignment, but an override
# or an undefine empties it there too. The refusal reads make's own variable -*-eval-flags-*- (defined, origin
# « automatic », for every --eval, under 4.3 and 4.4.1; no text changes it, neither an override nor an
# undefine), then a --eval=… word among MAKEFLAGS' options (-E is written --eval= there), before its first
# "--" word, should a make to come rename it. The 20 forms below, measured under make 4.3 (the workstation)
# and 4.4.1 (the CI's runner, the python:3.12 image), are accepted by both makes, and refused by the head;
# --eval= (empty) is refused by make itself, in both.
_EVAL_REFUSED = {
    "--eval=X=1": (("--eval=X=1",), {}),
    "--eval X=1 (two words)": (("--eval", "X=1"), {}),
    "-E X=1": (("-E", "X=1"), {}),
    "-sE X=1": (("-sE", "X=1"), {}),
    "-i --eval=MAKEFLAGS=": (("-i", "--eval=MAKEFLAGS="), {}),
    "--eval=MAKEFLAGS=": (("--eval=MAKEFLAGS=",), {}),
    "--eval=.IGNORE:": (("--eval=.IGNORE:",), {}),
    "--eval=MAKEFLAGS+=i": (("--eval=MAKEFLAGS+=i",), {}),
    # Empties MAKEFLAGS under make 4.4.1 too: the head's MAKEFLAGS word alone would miss it.
    "--eval=override MAKEFLAGS=": (("--eval=override MAKEFLAGS=",), {}),
    "-i --eval=undefine MAKEFLAGS": (("-i", "--eval=undefine MAKEFLAGS"), {}),
    # make's own variable outranks any text: neither an undefine nor an override changes it (origin automatic).
    "--eval=override undefine -*-eval-flags-*-": (("--eval=override undefine -*-eval-flags-*-",), {}),
    "--eval=override -*-eval-flags-*-:= and MAKEFLAGS=": (
        ("--eval=override -*-eval-flags-*-:=", "--eval=override MAKEFLAGS="), {}),
    # -i or a MAKEFLAGS typed beside --eval: MKI1's blocks would refuse them too, in their words; --eval's first.
    "-i --eval=X=1": (("-i", "--eval=X=1"), {}),
    "--eval=X=1 MAKEFLAGS=": (("--eval=X=1", "MAKEFLAGS="), {}),
    "MAKEFLAGS='i --eval=X=1' exported": ((), {"MAKEFLAGS": "i --eval=X=1"}),
    "MAKEFLAGS='i --eval=MAKEFLAGS=' exported": ((), {"MAKEFLAGS": "i --eval=MAKEFLAGS="}),
    "MAKEFLAGS=' --eval=X=1' exported": ((), {"MAKEFLAGS": " --eval=X=1"}),
    "MAKEFLAGS='-E X=1' exported": ((), {"MAKEFLAGS": "-E X=1"}),
    "GNUMAKEFLAGS='--eval=MAKEFLAGS=' exported": ((), {"GNUMAKEFLAGS": "--eval=MAKEFLAGS="}),
    "GNUMAKEFLAGS='i --eval=override\\ MAKEFLAGS=' exported": ((), {"GNUMAKEFLAGS": "i --eval=override\\ MAKEFLAGS="}),
}


@pytest.mark.parametrize("target", sorted(_CMDLINE_TARGETS))
@pytest.mark.parametrize("form", sorted(_EVAL_REFUSED))
def test_every_form_of_make_eval_is_refused_before_anything_runs(tmp_path, form, target):
    """Nothing runs, whatever the target: not fault-rate's call after its guard (ignored under -i), not the
    drill's reads, not report-eval — the fake python's journal stays empty — and the words are MKI2's, before
    MKI1's: --eval is judged first, its text could change what MKI1's blocks read."""
    flags, environ = _EVAL_REFUSED[form]
    res, journal = _make(tmp_path, *flags, *_CMDLINE_TARGETS[target], environ=environ)
    assert journal == [], (form, target, journal, res.stderr)
    assert EVAL_SAID in res.stderr and res.returncode != 0, res.stderr
    assert "Run it again without --eval" in res.stderr
    assert SAID not in res.stderr and CMDLINE_SAID not in res.stderr and "(ignored)" not in res.stderr, res.stderr


_OWN_VARIABLE = "$(origin -*-eval-flags-*-)"


@pytest.mark.parametrize("flags, environ", [
    (("--eval=X=1",), {}), (("-E", "X=1"), {}), ((), {"MAKEFLAGS": " --eval=X=1"}),
    ((), {"GNUMAKEFLAGS": "--eval=.IGNORE:"}),
])
def test_without_makes_own_variable_the_makeflags_word_still_refuses(tmp_path, flags, environ):
    """-*-eval-flags-*- is make's internal name, documented nowhere: should a make to come rename it, the
    --eval=… word of MAKEFLAGS still refuses the forms that leave it there. Measured on a copy where the head
    reads a name make never defines; the same copy lets --eval=MAKEFLAGS= through under make 4.3 (and an
    override MAKEFLAGS= under both), which is why the head reads make's own variable first."""
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert text.count(_OWN_VARIABLE) == 1
    copy = tmp_path / "Makefile.renamed"
    copy.write_text(text.replace(_OWN_VARIABLE, "$(origin -*-no-such-flags-*-)"))
    res, journal = _make(tmp_path, *flags, "report-eval", makefile=copy, environ=environ)
    assert journal == [] and EVAL_SAID in res.stderr, (journal, res.stderr)
    plain = tmp_path / "plain"
    plain.mkdir()
    res, journal = _make(plain, "--eval=override MAKEFLAGS=", "report-eval", makefile=copy)
    assert EVAL_SAID not in res.stderr and journal, (journal, res.stderr)


# The head's MAKEFLAGS word, read among make's options only: what the fallback sees, its own variable aside.
# make 4.4.1 writes the typed assignments after a "--" word, a blank of their value escaped (NOTE=a\ --eval=b):
# a filter of the whole MAKEFLAGS would take --eval=b for an option (MKI2 r1).
_OPTIONS_SEEN = {
    "s --eval=X=1": True, " --eval=X=1": True, "k --eval=X=1 -- NOTE=a": True, "s --eval=X=1 --": True,
    "s -Ia\\ --\\ b --eval=X=1": True, " --eval=A=1\\ --\\ B -- N=1": True, "i --eval=MAKEFLAGS=": True,
    "s -- NOTE=some\\ --eval=X=1": False, " -- NOTE=x\\ --eval=X=1": False, "-- NOTE=--eval=X=1": False,
    "s -- NOTE=a\\ --\\ --eval=b": False, "s -- NOTE=--eval": False, "": False, "s": False,
    " --no-print-directory": False,
}


@pytest.mark.parametrize("flags", sorted(_OPTIONS_SEEN))
def test_the_makeflags_word_is_read_among_makes_options_only(tmp_path, flags):
    """The head's own condition, its MAKEFLAGS replaced by a value of the test's (make's own variable read
    under a name make never defines): an --eval=… option before the first "--" word refuses, an --eval=…
    inside a typed assignment after it never does — whatever the make, 4.3 or 4.4.1."""
    head = next(line for line in (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
                if line.startswith("ifneq") and _OWN_VARIABLE in line)
    assert head.count("$(MAKEFLAGS)") == 1, head
    probe = tmp_path / "head.mk"
    probe.write_text(head.replace(_OWN_VARIABLE, "$(origin -*-no-such-flags-*-)").replace(
        "$(MAKEFLAGS)", "$(MKI2_FLAGS)") + "\n$(info refused)\nendif\nall: ; @:\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "GNUMAKEFLAGS", "MAKELEVEL", "MFLAGS")}
    res = subprocess.run(["make", "-s", "-f", str(probe)], capture_output=True, text=True, timeout=60,
                         env={**env, "HOME": str(tmp_path), "MKI2_FLAGS": flags})
    assert res.returncode == 0, res.stderr
    assert ("refused" in res.stdout) is _OPTIONS_SEEN[flags], (flags, res.stdout)


# A value holding --eval, typed, or after the "--" of an exported MAKEFLAGS, or handed to a sub-make: with a
# blank before it (NOTE='some --eval=X=1'), make 4.4.1 writes it NOTE=some\ --eval=X=1 in MAKEFLAGS, which a
# filter of the whole MAKEFLAGS took for an option (MKI2 r1).
@pytest.mark.parametrize("args, environ", [
    (("NOTE=--eval",), {}), (("NOTE=--eval=X=1",), {}), (("NOTE=-E",), {}), ((), {"MAKEFLAGS": " -- NOTE=--eval"}),
    (("NOTE=some --eval=X=1",), {}), ((), {"MAKEFLAGS": " -- NOTE=some\\ --eval=X=1"}),
    ((), {"MAKELEVEL": "1", "MAKEFLAGS": "s -- NOTE=some\\ --eval=X=1"}),
])
def test_a_value_holding_eval_is_no_eval(tmp_path, args, environ):
    """A typed value that holds --eval (NOTE=--eval, NOTE='some --eval=X=1': words of MAKEFLAGS under make
    4.4.1, after its --) is no --eval: report-eval and fault-rate reach their call. The drill's own guard is
    more prudent: its findstring of MAKEFLAGS refuses it, in its own words (DRL2f r1), drill_ops.py never
    called."""
    value = " ".join(args) + environ.get("MAKEFLAGS", "")
    res, journal = _make(tmp_path, *args, "report-eval", environ=environ)
    assert res.returncode == 0 and EVAL_SAID not in res.stderr, res.stderr
    assert any(line.startswith("scripts/report_eval.py") for line in journal), journal
    plain = tmp_path / "plain"
    plain.mkdir()
    res, journal = _make(plain, *args, "fault-rate", "DAYS=7", environ=environ)
    assert res.returncode == 0 and journal == ["-m analysis.fault_rate --runs-dir runs --days 7"], (journal, res.stderr)
    drill = tmp_path / "drill"
    drill.mkdir()
    res, journal = _make(drill, *args, "orodruin-drill-check", "DRILL=banc-hebdo", "TARGETS=vm-a", environ=environ)
    if "--eval" in value:
        assert EVAL_SAID not in res.stderr and "make -e or --eval would put other values" in res.stderr, res.stderr
        assert not any(line.startswith("infra/orodruin/drill_ops.py check") for line in journal), journal
    else:
        assert res.returncode == 0, res.stderr
        assert any(line.startswith("infra/orodruin/drill_ops.py check") for line in journal), journal


def test_a_real_sub_make_handed_a_value_holding_eval_goes_on(tmp_path):
    """A parent make, NOTE='some --eval=X=1' typed to it, running $(MAKE) -C <root>: its sub-make reads the
    value in the MAKEFLAGS it is handed (after its --, under make 4.4.1), no --eval; the call goes on. The
    same parent given --eval itself hands it on: the sub-make refuses."""
    parent = tmp_path / "parent.mk"
    parent.write_text(f"all:\n\t+$(MAKE) -C {ROOT} report-eval\n")
    res, journal = _make(tmp_path, "-s", "-f", str(parent), "NOTE=some --eval=X=1")
    assert EVAL_SAID not in res.stderr and res.returncode == 0, res.stderr
    assert any(line.startswith("scripts/report_eval.py") for line in journal), journal
    plain = tmp_path / "plain"
    plain.mkdir()
    res, journal = _make(plain, "-s", "-f", str(parent), "--eval=X=1")
    assert journal == [] and EVAL_SAID in res.stderr, (journal, res.stderr)


@pytest.mark.parametrize("environ, flags", [({}, ("--eval=X=1",)), ({"MAKEFLAGS": "i --eval=MAKEFLAGS="}, ())])
def test_a_read_shell_after_the_head_never_runs_under_make_eval(tmp_path, environ, flags):
    """The refusal of --eval comes before the Makefile's first definition: a read-time $(shell …) right
    after PYTHON := — where an include or an $(eval) would sit — never runs under --eval, typed or exported.
    The same copy without --eval runs it: the probe works."""
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    anchor = "PYTHON := .venv/bin/python\n"
    assert text.count(anchor) == 1
    probe = tmp_path / "Makefile.probe"
    probe.write_text(text.replace(anchor, anchor + "_MKI2_PROBE := $(shell $(PYTHON) read-probe)\n"))
    res, journal = _make(tmp_path, *flags, "report-eval", makefile=probe, environ=environ)
    assert journal == [] and EVAL_SAID in res.stderr, (journal, res.stderr)
    plain = tmp_path / "plain"
    plain.mkdir()
    res, journal = _make(plain, "report-eval", makefile=probe)
    assert res.returncode == 0 and journal[0] == "read-probe", (journal, res.stderr)


def test_no_recipe_hands_make_an_eval():
    """No line of the Makefile that runs a sub-make ($(MAKE), $(ORO_SUBMAKE)) hands it --eval or -E: it would
    be refused. Comments aside."""
    lines = [line for line in _code().splitlines() if re.search(r"\$\((MAKE|ORO_SUBMAKE)\)", line)]
    assert len(lines) > 10
    for line in lines:
        assert not re.search(r"(?<![\w-])(--eval\b|-[a-zA-Z]*E\b)", line), line


def _code() -> str:
    """The Makefile without its comment lines."""
    return "\n".join(line for line in (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
                     if not line.lstrip().startswith("#"))


def test_the_makefile_declares_no_ignore():
    """.IGNORE (with or without prerequisites) would ignore recipe errors from the Makefile itself, as -i
    does: it is declared nowhere, comments aside."""
    assert not re.search(r"(?<![\w.-])\.IGNORE(?![\w.-])", _code())


# An assignment of MAKEFLAGS or GNUMAKEFLAGS: global (export, override, private, define included) at the
# start of a logical line, target-specific after a rule's colon, or by an $(eval …). Measured under make
# 4.3 and 4.4.1: MAKEFLAGS += -i, = i, := i $(MAKEFLAGS), override, export, define, $(eval …) and
# GNUMAKEFLAGS = i all give -i after the head has read MAKEFLAGS (MAKEFLAGS += i too, when its first word is
# free: under make 4.3 and -C, a w comes first); a target-specific one does not, forbidden all the same (it
# reaches a sub-make's environment).
_OP = r"\s*(?::::?=|::=|[:+?!]?=|$)"
_FLAGS = r"(?:GNU)?MAKEFLAGS"
_MODIFIERS = r"(?:(?:export|override|private|define|unexport)\s+)*"
_ASSIGNMENTS = (
    re.compile(rf"^\s*{_MODIFIERS}{_FLAGS}{_OP}", re.M),                       # global
    re.compile(rf"^[^\t=#\n][^=\n]*?:\s*{_MODIFIERS}{_FLAGS}{_OP}", re.M),       # target-specific
    re.compile(rf"[$][({{]eval\b[^\n]*?\b{_FLAGS}\s*(?:::?:?|[+?!])?="),        # $(eval …)
)


def _assignments(code: str) -> list[str]:
    joined = code.replace("\\\n", " ")       # a definition's continuation lines: one logical line
    return [m.group(0) for pattern in _ASSIGNMENTS for m in pattern.finditer(joined)]


@pytest.mark.parametrize("line", [
    "MAKEFLAGS += i", "MAKEFLAGS = i", "MAKEFLAGS := $(MAKEFLAGS) i", "override MAKEFLAGS += i",
    "export MAKEFLAGS += -i", "export override GNUMAKEFLAGS ?= i", "GNUMAKEFLAGS = i", "define MAKEFLAGS",
    "MAKEFLAGS::=i", "fault-rate: MAKEFLAGS += i", "a b: export GNUMAKEFLAGS = i", "$(eval MAKEFLAGS += i)",
    "X := $(shell true)$(eval MAKEFLAGS+=i)", "X = a \\\n  $(eval GNUMAKEFLAGS = i)",
])
def test_an_assignment_of_makeflags_is_seen(line):
    """The scan of the next test sees every form of assignment: global, target-specific or by $(eval)."""
    assert _assignments(f"PYTHON := x\n{line}\nall:\n\techo\n"), line


@pytest.mark.parametrize("line", [
    "ifneq (,$(findstring i,$(firstword -$(MAKEFLAGS))))", "\t@echo $(MAKEFLAGS)",
    "X = $(if $(findstring e,$(MAKEFLAGS)),a)", "\tsed -n 's/^\\(GNU\\)\\{0,1\\}MAKEFLAGS=//p'",
    "Y = a \\\n\tsed -n 's/^MAKEFLAGS=//p'",
])
def test_a_read_of_makeflags_is_no_assignment(line):
    """Reading MAKEFLAGS (the head, the drill's guard and its sed) is no assignment: the scan stays quiet."""
    assert _assignments(f"PYTHON := x\n{line}\nall:\n\techo\n") == [], line


def test_the_makefile_assigns_no_makeflags():
    """MAKEFLAGS or GNUMAKEFLAGS assigned in the Makefile (a MAKEFLAGS += -i after the head) would give -i
    that the head never read: no assignment of either, global, target-specific or by $(eval), comments
    aside; the scan reads the real Makefile (the head reads MAKEFLAGS)."""
    code = _code()
    assert "$(origin MAKEFLAGS)" in code
    assert _assignments(code) == []
