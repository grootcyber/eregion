"""PRI2c (#1232): reporting an essential priority lost outside the signed queue."""
_W = "glorfindel/watch/priority_losses.py"
_T = "tests/unit/test_priority_losses.py"
_Q = "tests/unit/test_config_queue.py"

MUTANTS = [
    ("M8926", "forget the priorities read before a watch restart (PRI2c)", _W,
     "    prior = _read(path, say)\n",
     "    prior = None\n"),
    ("M8927", "report a promotion as an essential loss (PRI2c)", _W,
     "        if old != ESSENTIAL or new == ESSENTIAL:\n",
     "        if old == new:\n"),
    ("M8928", "a corrupt priority state aborts the configuration pass (PRI2c)", _W,
     '        problem = "unreadable"\n',
     "        raise\n"),
    ("M8929", "report a priority loss written by the signed queue as an outside edit (PRI2c)", _W,
     "        if prior is not None and not _queue_wrote(prior, file_digest, lines, queue_write):\n",
     "        if prior is not None:\n"),
    ("M8930", "a fault of the report stops CFG5's configuration pass (PRI2c, Driver's review)", _W,
     "    except Exception as exc:  # noqa: BLE001 — a report never breaks the configuration pass\n",
     "    except OSError as exc:  # noqa: BLE001 — a report never breaks the configuration pass\n"),
]

TESTS = {
    "M8926": f"{_T}::test_an_offline_edit_is_said_at_startup_and_on_each_watch_card",
    "M8927": f"{_T}::test_a_promotion_makes_no_card",
    "M8928": f"{_T}::test_missing_or_unreadable_state_takes_a_baseline_without_a_burst",
    "M8929": f"{_Q}::test_a_signed_unset_mode_can_remove_legacy_essential_without_an_outside_card",
    "M8930": f"{_T}::test_a_fault_of_the_report_never_stops_the_configuration_pass",
}
