"""WTH1 (#1401; Jonathan's first model breaker on Discord, 30/11): a card of the watch — about no resource — where the
bot posts it: its thread « the watch », the old « 🔴 unknown » renamed at its next use (its key "", its messages in
it); no « Action — » nor « Resource ? »; the console's title (`WATCH_TITLES`, equal to glorfindel.js `_ESC_TITLES`);
Context without its type. Each mutant takes a piece back: the thread « unknown » (M8907), the old thread kept so
(M8908), the fields that say nothing (M8909), the bot's own title (M8910). M8907–M8910, measured by
tests/unit/test_bot_watch_thread.py."""
BOT = "glorfindel/bot.py"
THREADS = "glorfindel/bot_threads.py"
_T = "tests/unit/test_bot_watch_thread.py::"

MUTANTS = [
    ("M8907", "a card of the watch in a thread « unknown »: the name of no resource (WTH1)", THREADS,
     "    if not key.strip():                                  # WTH1: the watch's cards\n        return _WATCH_THREAD_NAME\n", ""),
    ("M8908", "the watch's thread of before kept « unknown » (WTH1)", THREADS,
     "    legacy = not key.strip() and name == _OLD_WATCH_THREAD", "    legacy = False"),
    ("M8909", "« Action — » and « Resource ? » on a card of the watch: fields that say nothing (WTH1)", BOT,
     "    watch = _is_watch_card(esc) and not esc.get(\"action\")", "    watch = False"),
    ("M8910", "a card of the watch titled by the bot's own label, never the console's (WTH1)", BOT,
     "    if _is_watch_card(esc) and etype in WATCH_TITLES:   # WTH1: the console's title, to the byte\n"
     "        return f\"🚨 {WATCH_TITLES[etype]}\"\n", ""),
]
TESTS = {
    "M8907": f"{_T}test_a_card_of_the_watch_has_its_thread_the_watch",
    "M8908": f"{_T}test_the_old_unknown_thread_is_renamed_its_messages_kept_in_it",
    "M8909": f"{_T}test_no_field_that_says_nothing_nor_the_title_again",
    "M8910": f"{_T}test_the_title_is_the_console_s_to_the_byte",
}
