"""WTH1b (#1424): serve the watch-card title on both routes and render it in the console."""
API = "eregion_console/api.py"
JS = "eregion_console/static/glorfindel.js"
_API_TEST = "tests/unit/test_bot_watch_thread.py::test_the_api_serves_each_watch_title"
_JS_TEST = "tests/unit/test_console_watch_cards.py::test_the_watch_modal_displays_the_served_title_escaped"

MUTANTS = [
    ("M8969", "the state serves cards without the watch title (WTH1b)", API,
     "_with_watch_titles(who_view.with_seen(dossier_view.with_dossiers(pending_escalations, isolations, docs=dossiers)))",
     "who_view.with_seen(dossier_view.with_dossiers(pending_escalations, isolations, docs=dossiers))"),
    ("M8970", "the console ignores the title served with the card (WTH1b)", JS,
     "return e.title || _ESC_TITLES[e.escalation_type]", "return _ESC_TITLES[e.escalation_type]"),
    ("M8971", "the API leaves out the title of the logs-silent card (WTH1b)", API,
     'title = WATCH_TITLES.get(str(card.get("escalation_type") or ""))',
     'title = WATCH_TITLES.get(str(card.get("escalation_type") or "")) if '
     'card.get("escalation_type") != "logs_silent" else None'),
    ("M8972", "To judge serves cards without the watch title (WTH1b)", API,
     "_with_watch_titles(with_seen(with_dossiers(esc_module.to_judge(start))))",
     "with_seen(with_dossiers(esc_module.to_judge(start)))"),
]
TESTS = {"M8969": _API_TEST, "M8970": _JS_TEST, "M8971": _API_TEST, "M8972": _API_TEST}
