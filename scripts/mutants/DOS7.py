"""DOS7 (#1321): the dossier of an isolation in its VM's thread — a notice at each settled step (0, 1, 2, the
settling), once per key (the dossier and its step), the line at a glance and the unreadable first, each line made
inert at its post, the whole within one Discord message (glorfindel/dossier_notice.py, glorfindel/vm_notices.py,
glorfindel/dossier_pass.py). M6998–M6999 (the two of §11), M8484–M8486 and, from the review, M8527–M8530,
measured by
tests/unit/test_dossier_notice.py."""
NOTICE = "glorfindel/dossier_notice.py"
NOTICES = "glorfindel/vm_notices.py"
_T = "tests/unit/test_dossier_notice.py"

MUTANTS = [
    ("M6998", "a step said twice, or never: the key without the step — the dossier's step 1 and its settling taken "
     "for its step 0, already said (DOS7, §11)", NOTICE,
     '    return f"dossier:{name}:{composed}:{step}"\n',
     '    return f"dossier:{name}:{composed}"\n'),
    ("M6999", "the message past Discord's limit: every fact kept whatever its length once escaped, the post refused "
     "by Discord (DOS7, §11)", NOTICE,
     "        if len(msg) <= limit:\n            return msg\n",
     "        return msg\n"),
    ("M8484", "the facts said in the order of their codes, the unreadable no longer first: a dossier's step says "
     "what it read and leaves its unreadable to the console (DOS7)", NOTICE,
     "                    key=lambda f: (RANK.index(state_of(f, doc)[0]), not (own and str(f.get(\"code\")).startswith(own)),\n",
     "                    key=lambda f: (not (own and str(f.get(\"code\")).startswith(own)),\n"),
    ("M8485", "a fact of a state the dossier does not know left out of its step: hidden, as if it said nothing "
     "(DOS7)", NOTICE,
     "    if not _known(f):\n        return True",
     "    if not _known(f):\n        return False"),
    ("M8486", "the dossier's lines posted raw: what Azure and the guest wrote — an account, a masked link, "
     "@everyone — read by Discord as Markdown and mentions (DOS7, SEC6)", NOTICE,
     '        return head + "".join("\\n> " + esc(q) for q in quoted)\n',
     '        return head + "".join("\\n> " + q for q in quoted)\n'),
    ("M8527", "each step says only the facts of its own pass: what a pass of KQL alone wrote before step 1, what "
     "« 1 bis » and the KQL wrote between 1 and 2, never said (DOS7, review)", NOTICE,
     "    return (max(marks), True) if marks else (None, False)\n",
     "    return (_when(at), False)\n"),
    ("M8528", "the dossier's notices relayed by the webhook when the bot is mute: said in the channel, out of the "
     "VM's thread (DOS7, review)", NOTICES,
     "RELAY_KINDS = (ACTION_KIND, CLOSURE_KIND)\n",
     "RELAY_KINDS = (ACTION_KIND, CLOSURE_KIND, \"dossier\")\n"),
    ("M8529", "a notice the store refused taken for a step said: its facts never said by the next step (DOS7, "
     "review)", NOTICE,
     "\n             and vm_notices.said(key(name, doc, p)) is not None]\n",
     "]\n"),
    ("M8530", "a budget turned off said « ceiling reached », as the console never says it (DOS7, DOS6's words)",
     NOTICE,
     "    return OFF if _off(why) else CEILING\n",
     "    return CEILING\n"),
]

TESTS = {
    "M6998": f"{_T}::test_each_settled_step_is_said_once_its_own_key_never_twice",
    "M6999": f"{_T}::test_the_message_never_passes_discord_s_limit_and_counts_what_it_drops",
    "M8484": f"{_T}::test_the_notice_says_the_glance_line_then_the_unreadable_first_then_what_its_step_read",
    "M8485": f"{_T}::test_each_state_is_said_as_it_is_an_unknown_one_unreadable_never_shown_empty",
    "M8486": f"{_T}::test_nothing_from_outside_is_written_raw_nor_a_subscription_s_id",
    "M8527": f"{_T}::test_what_a_pass_of_kql_alone_wrote_before_step_1_is_said_at_step_1 "
             f"{_T}::test_what_1_bis_read_again_before_step_2_is_said_at_step_2",
    "M8528": f"{_T}::test_the_bot_mute_a_dossier_s_notice_is_never_relayed_by_the_webhook",
    "M8529": f"{_T}::test_a_notice_lost_has_its_facts_said_by_the_next_step",
    "M8530": f"{_T}::test_a_query_its_budget_off_or_held_is_said_not_composed_never_empty",
}
