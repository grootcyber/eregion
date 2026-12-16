"""JUG7 (#1817; Jonathan 07/12, on a mockup, one question at a time, each answer the recommended one): To judge's
repeated cards on one line — one action, one kind, one rule, the real and the exercises apart; from 2 cards; folded at
the opening, what is unfolded kept. Each mutant takes a piece back: two cards without a rule grouped as if they said
the same thing (M2138); the exercises mixed with the real (M2139); a card alone drawn as a group of one, folded
(M2140); a group unfolded in the sky, the lists placed again only at the next refresh (M2141, SKY14's lesson); ?card=
on a folded group, nothing to scroll to (M2142); « critical » said only when the first card is (M2143); a group's box
half checked drawn empty (M2144); a group's box checking its cards the action breaker's filter hides (M2145).
The review's first round (r1) took four more: « critical » at the end of the second line, which a narrow corner of
the sky cuts (M2596); the ▸ a span, a folded group's cards out of the keyboard's reach (M2597); a group of identities
said « 2 VMs » (M2598); a fold from the ▸, the focus lost (M2599). M2138–M2145, M2596–M2599, measured by
tests/unit/test_console_judge_group.py."""
JG_JS = "eregion_console/static/judge_group.js"
GF_JS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_judge_group.py::"

MUTANTS = [
    ("M2138", "two cards without a rule grouped as if they said the same thing (JUG7)", JG_JS,
     "  if (!c.rule_name) return '';\n  return JSON.stringify([", "  return JSON.stringify(["),
    ("M2139", "the exercises grouped with the real (JUG7)", JG_JS,
     "c.rule_name, c.exercise || c.source === 'exercise' ? 'exercise' : 'real']);",
     "c.rule_name]);"),
    ("M2140", "a card alone drawn as a group of one, folded (JUG7)", JG_JS,
     "  if (cs.length < 2) return '';\n  const c = cs[0], open", "  if (cs.length < 1) return '';\n  const c = cs[0], open"),
    ("M2141", "a group unfolded in the sky: the lists placed again only at the next refresh (JUG7)", GF_JS,
     "_judgeGroupOpen.add(k); renderToJudge(); if (_skyFull()) { _skyLists(); _skyPlaceAll(); } if",
     "_judgeGroupOpen.add(k); renderToJudge(); if"),
    ("M2142", "?card= on a folded group: its card is not there to scroll to (JUG7)", GF_JS,
     "  _judgeGroupFocus(shown, _focusCard);\n", ""),
    ("M2143", "« critical » said on a group's line only when its first card is (JUG7)", JG_JS,
     "(cs.some(x => x.severity === 'critical') ?", "(c.severity === 'critical' ?"),
    ("M2144", "a group's box half checked drawn empty (JUG7)", GF_JS,
     "  list.querySelectorAll('input[data-some]').forEach(i => { i.indeterminate = true; });", ""),
    ("M2145", "a group's box checks its cards the action breaker's filter hides (JUG7)", GF_JS,
     "for (const c of _judgeGroupCards(_judgeShown(), k))", "for (const c of _judgeGroupCards(_toJudge, k))"),
    ("M2596", "« critical » back at the end of the second line, which a narrow corner cuts (JUG7 r1)", JG_JS,
     '    + (cs.some(x => x.severity === \'critical\') ? \'<span class="grp-crit">critical</span>\' : \'\')\n    + (c.exercise || c.source === \'exercise\' ? \'<span class="chip-exercise">EXERCISE</span>\' : \'\')\n    + (who ? _WHO_DETECT : \'\')\n    + `<span style="flex:1"></span><span class="judge-ts">${_attr(when)}</span></div>`\n    + (who ? who.line : \'\')\n    + `<div class="judge-why judge-target" style="-webkit-line-clamp:1;color:var(--text)">`\n    + (n && n < cs.length ? `<b style="color:var(--blue)">${Number(n)} checked</b> · ` : \'\') + _attr(spread)\n',
     '    + (c.exercise || c.source === \'exercise\' ? \'<span class="chip-exercise">EXERCISE</span>\' : \'\')\n    + (who ? _WHO_DETECT : \'\')\n    + `<span style="flex:1"></span><span class="judge-ts">${_attr(when)}</span></div>`\n    + (who ? who.line : \'\')\n    + `<div class="judge-why judge-target" style="-webkit-line-clamp:1;color:var(--text)">`\n    + (n && n < cs.length ? `<b style="color:var(--blue)">${Number(n)} checked</b> · ` : \'\') + _attr(spread)\n    + (cs.some(x => x.severity === \'critical\') ? \' · <b style="color:var(--red)">critical</b>\' : \'\')\n'),
    ("M2597", "the group's ▸ a span: its cards out of the keyboard's reach (JUG7 r1)", JG_JS,
     '  const fold = `<button type="button" class="grp-fold" aria-expanded="${open}" aria-label="${open ? \'Fold\' : \'Unfold\'} its ${Number(cs.length)} cards" ${_on(\'click\', \'foldJudgeGroup\', k)}>${open ? \'▾\' : \'▸\'}</button>`;',
     '  const fold = `<span class="grp-fold">${open ? \'▾\' : \'▸\'}</span>`;'),
    ("M2598", "a group's targets counted as VMs whatever their kind (JUG7 r1)", JG_JS,
     "  return `${ts.size} ${(kinds.length === 1 && _JUDGE_GROUP_PLURAL[kinds[0]]) || 'targets'}`;",
     "  return `${ts.size} VMs`;"),
    ("M2599", "a fold from its ▸: the focus lost to the page's top (JUG7 r1)", GF_JS,
     " if (fromFold) _judgeGroupRefocus(document.getElementById('judge-list'), k); },",
     " },"),
]
TESTS = {
    "M2138": _T + "test_two_cards_without_a_rule_are_two_lines",
    "M2139": _T + "test_one_action_one_kind_one_rule_the_real_and_the_exercises_apart_from_two_cards",
    "M2140": _T + "test_a_card_alone_is_drawn_as_it_is",
    "M2141": _T + "test_a_group_unfolded_in_the_sky_places_the_lists_again_at_once",
    "M2142": _T + "test_card_unfolds_its_group_the_count_in_cards_the_cards_keep_their_clicks",
    "M2143": _T + "test_the_line_says_its_action_its_count_what_it_covers_and_critical",
    "M2144": _T + "test_card_unfolds_its_group_the_count_in_cards_the_cards_keep_their_clicks",
    "M2145": _T + "test_the_group_box_checks_its_cards_among_those_shown",
    "M2596": _T + "test_the_line_says_its_action_its_count_what_it_covers_and_critical",
    "M2597": _T + "test_its_fold_is_a_button_the_keyboard_reaches",
    "M2598": _T + "test_the_targets_counted_by_their_kind_as_a_card_names_them",
    "M2599": _T + "test_a_group_unfolded_in_the_sky_places_the_lists_again_at_once",
}
