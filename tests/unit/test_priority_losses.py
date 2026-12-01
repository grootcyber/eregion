"""PRI2c (#1232): last-read priorities survive restarts and losses are informational."""
from __future__ import annotations

import json
from threading import Lock
from unittest.mock import MagicMock

import pytest

from eregion_core import action_queue
from glorfindel import config, config_history, escalations
from glorfindel.watch import config_tasks, priority_losses

ESSENTIALS = """assets:
  list:
    - {match: VM-DB, priority: essential}
    - {match: vm-erp-*, priority: essential}
"""

LOWERED = """assets:
  list:
    - {match: vm-db, priority: quiet}
"""


class WatchPass(config_tasks.ConfigTasks):
    def __init__(self):
        self.console = MagicMock()
        self._output_lock = Lock()

    def start(self):
        return config_tasks.start_config(self.console)

    def output(self):
        return "\n".join(call.args[0] for call in self.console.print.call_args_list)


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    path = tmp_path / "glorfindel-config.yaml"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])
    monkeypatch.delenv(action_queue.CONFIG_FLAG_ENV, raising=False)
    path.write_text(ESSENTIALS, encoding="utf-8")
    return path


def cards():
    return [card for card in escalations.all_escalations()
            if card["escalation_type"] == escalations.ESSENTIAL_LOSS_TYPE]


def test_an_offline_edit_is_said_at_startup_and_on_each_watch_card(cfg):
    assert WatchPass().start() is not None
    state = json.loads(priority_losses.state_path().read_text())
    assert state["levels"] == {"vm-db": "essential", "vm-erp-*": "essential"}
    cfg.write_text(LOWERED, encoding="utf-8")
    watch = WatchPass()
    assert watch.start() is not None
    for match, level in [("vm-db", "quiet"), ("vm-erp-*", "standard")]:
        reason = (f"Essential priority lost outside the queue for {match!r}: essential → {level}. "
                  "At the lower level, its grave detections lose the graves' reserve.")
        assert reason in watch.output()
        card, = [c for c in cards() if c["reason"] == reason]
        assert card["resource_id"] == card["action"] == ""
        assert not escalations.is_decision(card)
        assert not action_queue.proposable(card)
    watch._reconcile_config()
    assert len(cards()) == 2


def test_a_live_edit_is_reported_even_while_cfg5_holds_it(cfg, monkeypatch):
    monkeypatch.setenv(action_queue.FLAG_ENV, "1")
    monkeypatch.setenv(action_queue.CONFIG_FLAG_ENV, "1")
    watch = WatchPass()
    watch.start()
    cfg.write_text(LOWERED, encoding="utf-8")
    watch._reconcile_config()
    assert len(cards()) == 2
    assert config.load_glorfindel_config().autonomy.level_of("vm-db") == "essential"


@pytest.mark.parametrize("text", [ESSENTIALS, ESSENTIALS.replace("VM-DB", "vm-db"), """autonomy:
  assets:
    - {match: vm-db, mode: human_only, critical: true}
    - {match: vm-erp-*, mode: human_only, critical: true}
"""])
def test_unchanged_levels_make_no_card(cfg, text):
    watch = WatchPass()
    watch.start()
    cfg.write_text(text, encoding="utf-8")
    watch._reconcile_config()
    assert cards() == []


@pytest.mark.parametrize("bad", [None, b"\xff", b'{"v": 1, "levels": []}'])
def test_missing_or_unreadable_state_takes_a_baseline_without_a_burst(cfg, bad):
    WatchPass().start()
    path = priority_losses.state_path()
    if bad is None:
        path.unlink()
    else:
        path.write_bytes(bad)
    cfg.write_text(LOWERED, encoding="utf-8")
    watch = WatchPass()
    assert watch.start() is not None
    assert ("absent" if bad is None else "unreadable") in watch.output()
    assert cards() == []
    watch._reconcile_config()
    assert cards() == []
    assert json.loads(path.read_text())["levels"] == {"vm-db": "quiet"}


def test_a_new_exact_priority_can_lower_a_name_under_a_pattern(cfg):
    watch = WatchPass()
    watch.start()
    cfg.write_text(ESSENTIALS + "    - {match: vm-erp-qa, priority: quiet}\n", encoding="utf-8")
    watch._reconcile_config()
    card, = cards()
    assert "'vm-erp-qa': essential → quiet" in card["reason"]


def test_a_queue_history_line_only_accounts_for_its_own_transition(cfg):
    watch = WatchPass()
    watch.start()
    # The queue's change starts from an already edited file, with the loss present.
    config_history.record(LOWERED, LOWERED + "# queue outcome\n", by={"via": "console-token"}, request="signed")
    cfg.write_text(LOWERED + "# queue outcome\n", encoding="utf-8")
    watch._reconcile_config()
    assert len(cards()) == 2


def test_a_state_write_failure_can_retry_without_duplicate_cards(cfg, monkeypatch):
    watch = WatchPass()
    watch.start()
    cfg.write_text(LOWERED, encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(priority_losses, "_atomic_write_text", MagicMock(side_effect=OSError))
        watch._reconcile_config()
    watch._reconcile_config()
    assert len(cards()) == 2


def test_a_promotion_makes_no_card(cfg):
    cfg.write_text(LOWERED, encoding="utf-8")
    watch = WatchPass()
    watch.start()
    cfg.write_text(ESSENTIALS, encoding="utf-8")
    watch._reconcile_config()
    assert cards() == []


def test_a_signed_transition_already_in_history_is_recognized_at_startup(cfg):
    legacy = """autonomy:
  assets:
    - {match: vm-db, mode: human_only, critical: true}
"""
    cfg.write_text(legacy, encoding="utf-8")
    WatchPass().start()
    config.edit_config(cfg, {"op": "unset_mode", "args": {"vm": "vm-db"}},
                       by={"via": "console-token"}, request="signed", vms=[])
    WatchPass().start()
    assert cards() == []

    # The same bytes written manually after an observed restoration are a new loss.
    lower = cfg.read_text()
    cfg.write_text(legacy, encoding="utf-8")
    WatchPass().start()
    cfg.write_text(lower, encoding="utf-8")
    WatchPass().start()
    assert len(cards()) == 1


def test_refused_config_does_not_replace_the_last_valid_levels(cfg):
    watch = WatchPass()
    watch.start()
    cfg.write_text("assets: [", encoding="utf-8")
    watch._reconcile_config()
    assert cards() == []
    cfg.write_text(LOWERED, encoding="utf-8")
    watch._reconcile_config()
    assert len(cards()) == 2


def test_a_fault_of_the_report_never_stops_the_configuration_pass(cfg, monkeypatch):
    """PRI2c runs inside CFG5's pass, under its lock: whatever it meets, the pass goes on and says it."""
    assert WatchPass().start() is not None
    cfg.write_text(LOWERED, encoding="utf-8")
    monkeypatch.setattr(priority_losses, "_levels", lambda autonomy: (_ for _ in ()).throw(ValueError("boom")))
    watch = WatchPass()
    assert watch.start() is not None
    assert "Asset priority watch failed (ValueError); the configuration pass goes on." in watch.output()
    assert cards() == []
