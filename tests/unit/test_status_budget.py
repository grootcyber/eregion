"""STB1 (#1962): `make imladris-status` says the model's budget as the watch holds it on the VM
(eregion_console/budget_status.py, called by infra/glorfindel-host/status.sh in the watch's container).

Frozen states only — the watch's count written by hand in the test's throwaway ~/.glorfindel, no VM, no Azure, no
model: empty, a partial spend, the bound reached, the breaker open, the reserve touched, unreadable. The reading is
the console's (`config_state.model_budget`, `priorities`), never a second one; nothing is written.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

from eregion_console import budget_status as bs
from eregion_console import config_state
from glorfindel.config import _parse_config

ROOT = Path(__file__).resolve().parents[2]
STATUS = ROOT / "infra" / "glorfindel-host" / "status.sh"
TODAY = "2026-12-10"
CONFIG = """
    assets:
      default_mode: human_only
      list:
        - match: vm-db-prod
          priority: essential
          reason: the ERP database
        - match: "vm-erp-*"
          priority: essential
        - match: "vm-dev-*"
          priority: quiet
"""
NAMES = ["vm-db-prod", "vm-erp-01", "vm-erp-02", "vm-dev-01", "vm-web-01"]
PROVIDER_REASON = ("Model breaker on 2026-12-10 (UTC): the model provider's limit (HTTP 429, rate limit) reached, a "
                   "cool-down of 30 s. The watch slows down; provider-said-SECRET-WORDS")


def _autonomy(text: str = CONFIG):
    return _parse_config(yaml.safe_load(textwrap.dedent(text)) or {}).autonomy


def _write(**over) -> Path:
    """The watch's count as `Ledger._save` writes it, in the throwaway ~/.glorfindel (conftest)."""
    from glorfindel import model_budget as mb
    raw = {"version": 1, "day": TODAY, "spent": {"real": 1.9, "real/rest": 1.9, "exercise": 0.4},
           "calls": {"real": 40, "exercise": 3}, "unknown": {}, "tripped": {},
           "limits": {"real": 5.0, "exercise": 5.0, "campaign": 2.0}, **over}
    path = mb._default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(raw))
    return path


def _section(cards=None, autonomy="default", names=NAMES) -> list[str]:
    """The section on the file written, as `main` reads it — the essentials designated over ``names``."""
    autonomy = _autonomy() if autonomy == "default" else autonomy
    prio = config_state.priorities(autonomy, names) if autonomy is not None else None
    count = prio["essential_count"] if prio is not None else 0
    return bs.lines(config_state.model_budget(TODAY), prio, count, [] if cards is None else cards, TODAY)


def _line(out: list[str], start: str) -> str:
    hit = [x for x in out if x.lstrip("  ✓⚠✗·").startswith(start)]
    assert len(hit) == 1, out
    return hit[0]


# ── empty, partial ────────────────────────────────────────────────────────────────────────────────

def test_empty_no_count_on_the_vm_is_said_and_the_breaker_not_claimed_closed():
    out = _section()
    assert out[0] == f"== Model budget, {TODAY} (UTC)"
    assert out[1] == ("  ⚠ model budget: no count written today — the watch has not called the model yet, or does "
                      "not run")
    assert "  · model breaker: not known (its count not read)" in out
    assert not any("closed" in x for x in out)


def test_a_count_of_a_day_before_is_no_call_counted_yet_today():
    """M6089: a count of a day before is no call counted yet today, never « unreadable » — nor a spend proved nil (the
    day's journal is not read: ·, not ✓); a day to come is unreadable."""
    _write(day="2026-12-09")
    assert _section()[1] == ("  · model budget: no call counted by the watch yet today (its count is of 2026-12-09; the "
                             "day's journal not read)")
    _write(day="2026-12-11")
    assert _section()[1] == "  ✗ model budget: unreadable — its count is of another day (2026-12-11)"
    _write(day="yesterday")
    assert _section()[1].startswith("  ✗ model budget: unreadable")


def test_a_day_begun_without_a_call_says_no_spend_yet():
    _write(spent={}, calls={})
    out = _section()
    assert "  · no spend yet today" in out
    assert out[1] == "  ✓ model budget real: $0.00 of $5.00 today (0 %)"


def test_a_partial_spend_each_envelope_against_its_bound_the_breaker_closed():
    _write()
    out = _section()
    assert out[1] == "  ✓ model budget real: $1.90 of $5.00 today (38 %), 40 calls"
    assert out[2] == "  ✓ model budget exercises: $0.40 of $5.00 today (8 %), 3 calls, a campaign at most $2.00"
    assert "  · no spend yet today" not in out
    assert out[-1] == "  ✓ model breaker: closed"


def test_a_bound_the_watch_did_not_write_is_unknown_never_this_process_s():
    _write(limits=None)
    out = _section()
    assert out[1] == "  · model budget real: $1.90 today, its bound unknown (the watch did not write it), 40 calls"
    assert _line(out, "graves' reserve") == "  · graves' reserve: not known (the real's bound or its spent not read)"


# ── the bound ─────────────────────────────────────────────────────────────────────────────────────

def test_the_bound_reached_is_red_near_it_orange():
    """M6090: at its bound, ✗ even before the breaker's trip is written; 60 % of it, ⚠."""
    _write(spent={"real": 5.0, "exercise": 3.0})
    out = _section()
    assert out[1].startswith("  ✗ model budget real: $5.00 of $5.00 today (100 %)")
    assert out[2].startswith("  ⚠ model budget exercises: $3.00 of $5.00 today (60 %)")
    _write(spent={"real": 2.99, "exercise": 0.0}, limits={"real": 5.0, "exercise": 0.0, "campaign": 2.0})
    out = _section()
    assert out[1].startswith("  ✓ model budget real: $2.99 of $5.00 today (60 %)")    # 59.8 %: under
    assert out[2].startswith("  ✗ model budget exercises: $0.00 of $0.00 today,")      # a bound of $0: nothing passes


# ── the breaker ───────────────────────────────────────────────────────────────────────────────────

def test_the_breaker_open_since_when_and_its_scope():
    """M6091: an envelope tripped is the breaker open — since when, what it holds; never « closed »."""
    _write(spent={"real": 3.6, "real/rest": 3.6}, tripped={"real/rest": "2026-12-10T14:03:27.5+00:00"})
    out = _section()
    assert out[1].startswith("  ✗ model budget real: $3.60 of $5.00 today")
    assert ("  ✗ model breaker open, real, since 14:03 UTC: an ordinary detection becomes a card; the graves keep "
            "their reserve, until 00:00 UTC") in out
    assert not any("closed" in x for x in out)
    _write(spent={"real": 5.0}, tripped={"real": "2026-12-10T16:00:00+00:00", "exercise": "2026-12-10T09:05:00+00:00"})
    out = _section()
    assert ("  ✗ model breaker open, real, since 16:00 UTC: no detection reaches the model: a grave goes the code's "
            "path, an ordinary becomes a card, until 00:00 UTC") in out
    assert ("  ✗ model breaker open, exercises, since 09:05 UTC: the exercises pause; the real keeps its own budget, "
            "until 00:00 UTC") in out


def test_a_count_lost_counted_full_is_said_beside_the_breaker():
    _write(spent={"real": 3.5, "real/rest": 3.5, "exercise": 5.0}, filled="2026-12-10T07:00:00+00:00")
    out = _section()
    assert ("  ✗ model breaker open, real, since 07:00 UTC: an ordinary detection becomes a card; the graves keep "
            "their reserve, until 00:00 UTC — its count was lost: counted full but for the graves' reserve") in out


def test_a_share_spent_names_its_vm_the_others_go_on():
    _write(tripped={"real/vm/vm-web-01": "2026-12-10T09:00:00+00:00", "exercise/run/r1": "2026-12-10T11:00:00+00:00"})
    out = _section()
    assert out[1].startswith("  ⚠ model budget real: $1.90 of $5.00")
    assert ("  ⚠ model breaker on a share, VM vm-web-01: its ordinary detections become cards until 00:00 UTC; the "
            "others go on") in out
    assert "  ⚠ model breaker on a share, campaign r1: it is paused until 00:00 UTC; the others go on" in out
    assert not any("closed" in x for x in out)


def test_a_graves_share_spent_names_its_vm_its_graves_go_the_code_s_path():
    """SEC-O (#1998; review of Driver, 16/12): a VM not essential that spent its graves' share — said apart from an
    ordinary's share, its grave detections going the code's path, never « become cards »; the envelope still open."""
    _write(tripped={"real/grave/vm/vm-web-01": "2026-12-10T09:00:00+00:00"})
    out = _section()
    assert out[1].startswith("  ⚠ model budget real: $1.90 of $5.00")
    assert ("  ⚠ model breaker on a graves' share, VM vm-web-01: its grave detections go the code's path (the snapshot, "
            "a card) until 00:00 UTC; the others go on") in out
    assert not any("ordinary detections become cards" in x or "closed" in x for x in out)
    _write(tripped={f"real/grave/vm/vm-{c}": "2026-12-10T09:00:00+00:00" for c in "abcd"})
    assert ("  ⚠ model breaker on a graves' share, VMs vm-a, vm-b, vm-c and 1 more: their grave detections go the "
            "code's path (the snapshot, a card) until 00:00 UTC; the others go on") in _section()


def test_the_provider_s_limit_its_status_and_kind_never_its_words():
    """M6092: the provider's limit today — when, its status and its kind; never the card's other words."""
    _write()
    card = {"escalation_type": "model_budget_tripped", "signal_id": "model-provider-limit-1765375000",
            "first_seen": "2026-12-10T13:55:00+00:00", "status": "pending", "reason": PROVIDER_REASON}
    old = {**card, "first_seen": "2026-12-09T23:00:00+00:00"}
    other = {**card, "signal_id": "model-budget-2026-12-10-real", "reason": "Model breaker tripped …"}
    out = _section(cards=[old, other, card])
    want = ("  ⚠ model provider's limit reached at 13:55 UTC (HTTP 429, rate limit): the watch slowed down until a call "
            "is served; its card open")
    assert want in out and not any("SECRET" in x for x in out)
    assert not any("closed" in x for x in out)
    later = {**card, "first_seen": "2026-12-10T15:10:00+00:00", "status": "resolved",
             "reason": "Model breaker on …: the model provider's limit (credit spent) reached, a cool-down of 30 s."}
    assert ("  ⚠ model provider's limit reached at 15:10 UTC (credit spent): the watch slowed down until a call is "
            "served; 2 times today") in _section(cards=[card, later])
    bad = {**card, "reason": "the provider said: quota exceeded for org-SECRET"}
    assert any("(its kind unreadable)" in x for x in _section(cards=[bad]))
    assert _section(cards=[old])[-1] == "  ✓ model breaker: closed"
    assert "  ⚠ model provider's limit: the cards not read" in bs.lines(
        config_state.model_budget(TODAY), None, 0, None, TODAY)


# ── the reserve ───────────────────────────────────────────────────────────────────────────────────

def test_the_reserve_whole_with_its_essential_vms():
    _write()
    out = _section()
    # 2 essential entries: $1.00 floor + 2 × $0.50.
    assert _line(out, "graves' reserve") == ("  ✓ graves' reserve: $2.00 left of $2.00 (floor $1.00 + $1.00 for 2 "
                                             "essential entries, their graves alone)")
    assert _line(out, "essential VMs") == ("  · essential VMs: vm-db-prod (found by the discovery); vm-erp-* (2 VMs "
                                           "today: vm-erp-01, vm-erp-02)")


def test_the_reserve_touched_then_spent():
    """M6093: what is left of the reserve — the real's bound less what is spent, at most the reserve."""
    _write(spent={"real": 3.4, "real/rest": 3.0})
    assert _line(_section(), "graves' reserve") == (
        "  ⚠ graves' reserve: $1.60 left of $2.00 (floor $1.00 + $1.00 for 2 essential entries, their graves alone) "
        "— touched: the real's spend is past what the ordinaries may take")
    _write(spent={"real": 5.0, "real/rest": 3.0})
    assert _line(_section(), "graves' reserve").startswith("  ✗ graves' reserve: $0.00 left of $2.00")
    _write(spent={"real": 2.0, "real/rest": 2.0})
    assert _line(_section(), "graves' reserve").startswith("  ✓ graves' reserve: $2.00 left of $2.00")


def test_the_reserve_without_essential_entry_and_the_config_unread():
    _write()
    none = _autonomy("assets:\n  default_mode: human_only\n")
    out = _section(autonomy=none)
    assert _line(out, "graves' reserve") == "  ✓ graves' reserve: $1.00 left of $1.00 (its floor $1.00, no essential entry)"
    assert _line(out, "essential VMs") == "  · essential VMs: none — the reserve is its floor alone"
    out = _section(autonomy=None)
    assert _line(out, "essential VMs") == ("  ⚠ essential VMs: the config not read — none counted, as the watch counts "
                                           "them then")
    assert _line(out, "graves' reserve").startswith("  ✓ graves' reserve: $1.00 left of $1.00")
    _write(limits={"real": 0.0, "exercise": 5.0, "campaign": 2.0})
    assert _line(_section(), "graves' reserve") == "  ✗ graves' reserve: none (the real's bound is $0.00)"


# ── unreadable ────────────────────────────────────────────────────────────────────────────────────

def test_unreadable_or_of_another_form_is_said_the_rest_goes_on():
    """M6094: a count that does not read is said unreadable — never an envelope, never « closed »."""
    path = _write()
    path.write_text("{not json")
    out = _section()
    assert out[1] == "  ✗ model budget: unreadable — its count unreadable (JSONDecodeError)"
    assert "  · model breaker: not known (its count not read)" in out
    assert _line(out, "essential VMs").startswith("  · essential VMs: vm-db-prod")       # the rest goes on
    _write(version=2)
    assert _section()[1] == "  ✗ model budget: unreadable — its count of another form"
    _write(spent={"real": True, "exercise": 0.1})
    out = _section()
    assert out[1] == "  ✗ model budget real: its spent unreadable"
    assert _line(out, "graves' reserve") == "  · graves' reserve: not known (the real's bound or its spent not read)"


def test_a_spent_unreadable_is_neither_no_spend_nor_the_breaker_closed():
    """M6188, M6189: the real's spent unreadable beside an exercise at $0 — no « no spend yet today », and the breaker
    not claimed closed (the ledger reads that count as lost)."""
    _write(spent={"real": "x", "exercise": 0.0})
    out = _section()
    assert out[1] == "  ✗ model budget real: its spent unreadable"
    assert out[2].startswith("  ✓ model budget exercises: $0.00 of $5.00 today")
    assert "  · no spend yet today" not in out
    assert out[-1] == "  · model breaker: not known (a sum of its count unreadable)"
    assert not any("closed" in x for x in out)
    _write(spent={"real": 0.0, "exercise": 0.0})
    out = _section()
    assert "  · no spend yet today" in out and out[-1] == "  ✓ model breaker: closed"


def test_a_name_with_control_characters_stays_on_its_line():
    _write(tripped={"real/vm/vm-\x1b[31mred\nnext": "2026-12-10T09:00:00+00:00"})
    line = _line(_section(), "model breaker on a share")
    assert "\x1b" not in line and "\n" not in line and "vm-[31mrednext" in line


# ── main: read only, never fails ──────────────────────────────────────────────────────────────────

def test_main_reads_the_watch_s_files_writes_nothing_and_never_fails(monkeypatch, capsys):
    from glorfindel import escalations
    from glorfindel import model_budget as mb
    path = _write(spent={"real": 3.4, "real/rest": 3.0})
    escalations._STORE.parent.mkdir(parents=True, exist_ok=True)
    escalations._STORE.write_text(json.dumps({"id": "x", "escalation_type": "model_budget_tripped", "status": "pending",
                                              "signal_id": "model-provider-limit-1", "first_seen": f"{TODAY}T13:55:00+00:00",
                                              "reason": PROVIDER_REASON}) + "\n")
    monkeypatch.setattr(mb, "_default_autonomy", _autonomy)
    monkeypatch.setattr(config_state, "_discovered", lambda: (NAMES, ""))
    home = path.parent
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    assert bs.main(TODAY) == 0
    out = capsys.readouterr().out.splitlines()
    assert {p: p.read_bytes() for p in home.rglob("*") if p.is_file()} == before          # nothing written
    assert out[0] == f"== Model budget, {TODAY} (UTC)" and out[1].startswith("  ⚠ model budget real: $3.40 of $5.00")
    assert any(x.startswith("  ⚠ graves' reserve: $1.60 left of $2.00") for x in out)
    assert any(x.startswith("  ⚠ model provider's limit reached at 13:55 UTC (HTTP 429, rate limit)") for x in out)
    monkeypatch.setattr(config_state, "model_budget", lambda today: 1 / 0)
    monkeypatch.setattr(escalations, "all_escalations", lambda: 1 / 0)
    assert bs.main(TODAY) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1] == "  ✗ model budget: unreadable — its count unreadable (ZeroDivisionError)"
    assert "  ⚠ model provider's limit: the cards not read" in out
    monkeypatch.setattr(bs, "lines", lambda *a: 1 / 0)
    assert bs.main(TODAY) == 0
    assert capsys.readouterr().out == f"== Model budget, {TODAY} (UTC)\n  ✗ model budget: unreadable (ZeroDivisionError)\n"


@pytest.mark.parametrize("broken", ["_designates", "isolable"])
def test_the_essential_entries_not_read_never_say_no_essential_entry(monkeypatch, capsys, broken):
    """M6095: `priorities` in error past `critical_count` (a designation or the isolable VMs that do not read) — the
    essential entries are not read, and the reserve says so: at least its floor, never « no essential entry »."""
    from glorfindel import model_budget as mb
    _write()
    monkeypatch.setattr(mb, "_default_autonomy", _autonomy)
    monkeypatch.setattr(config_state, "_discovered", lambda: (NAMES, ""))
    whole = getattr(config_state, broken)
    monkeypatch.setattr(config_state, broken, lambda *a, **k: 1 / 0)
    assert bs.main(TODAY) == 0
    out = capsys.readouterr().out.splitlines()
    assert _line(out, "graves' reserve") == ("  ⚠ graves' reserve: not known — at least its floor $1.00, the essential "
                                             "entries not read")
    assert not any("no essential entry" in x for x in out)
    assert _line(out, "essential VMs").startswith("  ⚠ essential VMs: not read (ZeroDivisionError")
    # The config read and its priorities whole: the count as before.
    monkeypatch.setattr(config_state, broken, whole)
    assert bs.main(TODAY) == 0
    assert _line(capsys.readouterr().out.splitlines(), "graves' reserve").startswith(
        "  ✓ graves' reserve: $2.00 left of $2.00 (floor $1.00 + $1.00 for 2 essential entries")


def test_the_essential_entries_not_read_still_say_the_reserve_touched_or_spent(monkeypatch, capsys):
    """M6098: the essential entries not read never hide a reserve touched or spent — below its floor, what is left is
    the real's bound less its spend, whatever the count; it is said, the essential entries not read with it."""
    from glorfindel import model_budget as mb
    monkeypatch.setattr(mb, "_default_autonomy", _autonomy)
    monkeypatch.setattr(config_state, "_discovered", lambda: (NAMES, ""))
    monkeypatch.setattr(config_state, "_designates", lambda *a, **k: 1 / 0)
    _write(spent={"real": 4.5, "real/rest": 3.0})
    assert bs.main(TODAY) == 0
    assert _line(capsys.readouterr().out.splitlines(), "graves' reserve") == (
        "  ⚠ graves' reserve: $0.50 left of at least $1.00 (the essential entries not read) — touched: the real's "
        "spend is past what the ordinaries may take")
    _write(spent={"real": 5.0, "real/rest": 3.0})
    assert bs.main(TODAY) == 0
    assert _line(capsys.readouterr().out.splitlines(), "graves' reserve") == (
        "  ✗ graves' reserve: $0.00 left of at least $1.00 (the essential entries not read) — spent: a grave goes the "
        "code's path until 00:00 UTC")
    # At its floor or above, the rest hangs on the count not read: not known, at least its floor.
    _write(spent={"real": 4.0, "real/rest": 3.0})
    assert bs.main(TODAY) == 0
    assert _line(capsys.readouterr().out.splitlines(), "graves' reserve") == (
        "  ⚠ graves' reserve: not known — at least its floor $1.00, the essential entries not read")


def test_the_config_not_read_through_main_counts_no_essential_entry(monkeypatch, capsys):
    """M6099: the config not read (the watch's reading gives None) — no essential entry, as the watch counts them then:
    the reserve is its floor, whole, never « not known »."""
    from glorfindel import model_budget as mb
    _write()
    monkeypatch.setattr(mb, "_default_autonomy", lambda: None)
    monkeypatch.setattr(config_state, "_discovered", lambda: (NAMES, ""))
    assert bs.main(TODAY) == 0
    out = capsys.readouterr().out.splitlines()
    assert _line(out, "graves' reserve") == ("  ✓ graves' reserve: $1.00 left of $1.00 (its floor $1.00, no essential "
                                             "entry)")
    assert not any("not known" in x for x in out)


# ── status.sh calls it, in the watch's container ──────────────────────────────────────────────────

_SSH = '''#!/bin/bash
case "${@: -1}" in *--show*) cat > /dev/null; echo "  ✓ deployed reference: fake"; exit 0;; esac
cd "$FAKE_VM_HOME" && exec bash -c "${@: -1}"
'''
# The watch's container: the budget's module run for real (this checkout, the test's HOME), anything else answered.
# Its config is the test's own: the search paths (`glorfindel.config._DEFAULT_PATHS`, the checkout's
# glorfindel-config.yaml among them) set on a file of the tmp before `main` — never the operator's local config.
_RUN = ("import os, pathlib, glorfindel.config as c; c._DEFAULT_PATHS = [pathlib.Path(os.environ['FAKE_CONFIG'])]; "
        "from eregion_console import budget_status as b; raise SystemExit(b.main())")
_DOCKER = '''#!/bin/bash
if [ "$1 $2 $3 $4 $5" = "exec eregion-watch python -m eregion_console.budget_status" ]; then
  [ -n "$FAKE_WATCH_DOWN" ] && { echo "Error: No such container: eregion-watch" >&2; exit 1; }
  cd "$FAKE_REPO" && exec "$FAKE_PYTHON" -c "$FAKE_RUN"
fi
case "$1" in inspect) echo "running since 2026-12-10T08:00:00Z";; exec) echo 0;; esac
exit 0
'''


@pytest.mark.parametrize("down", [False, True])
def test_status_sh_runs_it_in_the_watch_s_container_and_goes_on_without_it(tmp_path, down):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, text in (("ssh", _SSH), ("docker", _DOCKER), ("az", "#!/bin/sh\nexit 0\n"),
                       ("curl", "#!/bin/sh\nexit 0\n")):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    (tmp_path / "vm" / "eregion").mkdir(parents=True)
    # The VM's ~/.glorfindel: an empty count of a day long gone — the module reads it, the day before today.
    (tmp_path / "vm" / ".glorfindel").mkdir()
    (tmp_path / "vm" / ".glorfindel" / "model_budget.json").write_text(json.dumps(
        {"version": 1, "day": "2020-01-01", "spent": {}, "calls": {}, "unknown": {}, "tripped": {}}))
    config = tmp_path / "vm" / "glorfindel-config.yaml"                # the test's config, never the checkout's
    config.write_text("assets:\n  default_mode: human_only\n  list:\n    - match: vm-test-essential\n"
                      "      priority: essential\n")
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOST_IP": "203.0.113.9",
           "HOME": str(tmp_path / "vm"), "FAKE_VM_HOME": str(tmp_path / "vm"), "FAKE_REPO": str(ROOT),
           "FAKE_PYTHON": sys.executable, "FAKE_RUN": _RUN, "FAKE_CONFIG": str(config), "PYTHONPATH": str(ROOT),
           "HOST_BACKUPS": str(tmp_path / "backups")}
    env.pop("EREGION_CONFIG_QUEUE", None)
    if down:
        env["FAKE_WATCH_DOWN"] = "1"
    res = subprocess.run(["bash", str(STATUS)], env=env, capture_output=True, text=True, timeout=120, cwd=tmp_path)
    out = res.stdout
    assert res.returncode == 0, out + res.stderr
    assert "== Model budget" in out and "== Workstation" in out.split("== Model budget", 1)[1]
    if down:
        assert re.search(r"== Model budget, \d{4}-\d{2}-\d{2} \(UTC\)\n  ✗ model budget: unreadable \(the watch did not "
                         r"answer, or its image predates STB1\)\n", out), out
    else:
        assert ("  · model budget: no call counted by the watch yet today (its count is of 2020-01-01; the day's "
                "journal not read)") in out
        assert "  · essential VMs: vm-test-essential (" in out                 # the tmp's config read, not the checkout's
        assert "  · disk " in out.split("== Model budget", 1)[0]                     # the rest of the status before it
