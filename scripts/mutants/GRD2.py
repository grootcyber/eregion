"""GRD2 (#1365; Jonathan 30/11, on mockups, « E1 au repos, E′ au clic »): Glorfindel's health at the sky's centre, no
longer in a band over it — each module a fault touches, its arc dashed in its own colour; the faults counted on the
heart, in orange; a click (the badge, an arc touched) puts each fault on its module's label and opens the card — the
module's, the centre's for two modules —; the heart's colour the watch's beat alone. M8728–M8740; the review of
Driver, M8751–M8754: why no rule can poll, the server's (detection_rules.inert_reason), never guessed by the page from a
rule off; the fix naming the config's own key. Measured by tests/unit/test_console_sky_health.py and
tests/unit/test_console_sky_card.py."""
RULES = "glorfindel/detection_rules.py"
API = "eregion_console/api.py"
DRAW = "eregion_console/static/infra_sky_draw.js"
GJS = "eregion_console/static/glorfindel.js"
_H = "tests/unit/test_console_sky_health.py::"

MUTANTS = [
    ("M8728", "a module a fault touches drawn whole: nothing on its arc says it (GRD2)", DRAW,
     "L.arc[m].setAttribute('stroke-dasharray', said ? '9 7' : 'none');", "L.arc[m].setAttribute('stroke-dasharray', 'none');"),
    ("M8729", "the badge kept once its card is open: two places say the same fault (GRD2)", DRAW,
     "L.badge.style.display = list.length && !open ? '' : 'none';", "L.badge.style.display = list.length ? '' : 'none';"),
    ("M8730", "the badge that does not count the faults (GRD2)", DRAW,
     "L.badgeN.textContent = `⚠${list.length}`;", "L.badgeN.textContent = '⚠';"),
    ("M8731", "clicked, the module's label without its fault (GRD2)", DRAW,
     "const t = shown ? (m === 'd' ? `${name} · ⚠ ${said}` : `⚠ ${said}`) : '';", "const t = '';"),
    ("M8732", "the audit's reason, from the server or a proxy, written raw in the card (GRD2)", GJS,
     "<span class=\"sky-fault-x\">${_attr(x.why)} — ${kept}", "<span class=\"sky-fault-x\">${x.why} — ${kept}"),
    ("M8733", "one module touched, the badge opening the centre's card instead of the module's (GRD2)", DRAW,
     "      : g ? (mods.length === 1 ? { m: mods[0] } : { g: 1 }) : null;", "      : g ? { g: 1 } : null;"),
    ("M8734", "the heart in the fault's colour: the watch's beat no longer read (GRD2)", DRAW,
     "    const col = C(h.tone);", "    const col = C((M.faults || []).length ? 'orange' : h.tone);"),
    ("M8735", "the detection inert not a fault of Glorfindel's: nothing detected, the centre calm (GRD2)", GJS,
     "  if (det && det.inert) {", "  if (false) {"),
    ("M8736", "the audit kept from before, its read failing, not said: cards of an old read shown as now (GRD2)", GJS,
     "  const audit = _auditStale || (_auditData && _auditData.error);", "  const audit = _auditData && _auditData.error;"),
    ("M8737", "a fault's « since » taken again at each read: always now (GRD2)", GJS,
     "if (!_faultSeen.has(x.key)) _faultSeen.set(x.key, now);", "_faultSeen.set(x.key, now);"),
    ("M8738", "the module's card without its fault: what, since when, how to fix it unsaid (GRD2)", GJS,
     "`<div class=\"sky-panel-name\">${_attr(name)}</div>` + mine.map(_faultBlock).join('')", "`<div class=\"sky-panel-name\">${_attr(name)}</div>`"),
    ("M8739", "the centre's card without the faults it is opened for (GRD2)", GJS,
     "      + faults.map(_faultBlock).join('')\n", "      + ''\n"),  # SKY16: the watch's cards follow
    ("M8740", "the bands of the detection inert and of the audit back over the sky (GRD2)", GJS,
     "_skyWrite(document.getElementById('sky-top'), full ? '' : _groupBar('sky'));",
     "_skyWrite(document.getElementById('sky-top'), full ? '' : _groupBar('sky') + _inertBanner() + _auditBand());"),
    ("M8751", "the page guessing the reason from a rule off: « turn a rule on », which fixes nothing (GRD2, review)", GJS,
     "    const why = Object.hasOwn(_INERT_WHY, det.inert_reason) ? det.inert_reason : '';",
     "    const why = (det.rules || []).every(r => !r.enabled) ? 'no_rule' : det.inert_reason;"),
    ("M8752", "the server taking a rule its loader turned off for one turned off by hand (GRD2, review)", RULES,
     '    return "no_rule" if not rules else "no_rule_reaches_a_backend"',
     '    return "no_rule" if not [r for r in rules if r.enabled] else "no_rule_reaches_a_backend"'),
    ("M8753", "the fix naming a key the config refuses: monitoring.backends (GRD2, review)", GJS,
     "a Log Analytics workspace the watch can read, under monitoring_backends —", "a Log Analytics workspace the watch can read, under monitoring.backends —"),
    ("M8754", "the reason left out of /api/config: the card falls back to its generic words (GRD2, review)", API,
     '            "inert_reason": detection_inert_why,', '            "inert_reason": "",'),
]
TESTS = {
    "M8728": f"{_H}test_at_rest_the_arc_touched_dashed_the_badge_counts_the_heart_keeps_the_beat",
    "M8729": f"{_H}test_a_click_on_the_badge_says_the_fault_on_its_module_s_label_and_opens_its_card",
    "M8730": f"{_H}test_at_rest_the_arc_touched_dashed_the_badge_counts_the_heart_keeps_the_beat",
    "M8731": f"{_H}test_a_click_on_the_badge_says_the_fault_on_its_module_s_label_and_opens_its_card",
    "M8732": f"{_H}test_what_comes_from_outside_is_never_written_raw",
    "M8733": f"{_H}test_a_click_on_the_badge_says_the_fault_on_its_module_s_label_and_opens_its_card",
    "M8734": f"{_H}test_at_rest_the_arc_touched_dashed_the_badge_counts_the_heart_keeps_the_beat",
    "M8735": f"{_H}test_the_detection_inert_and_the_audit_not_read_are_glorfindel_s_faults",
    "M8736": f"{_H}test_the_detection_inert_and_the_audit_not_read_are_glorfindel_s_faults",
    "M8737": f"{_H}test_a_fault_s_since_is_when_this_page_first_saw_it",
    "M8738": f"{_H}test_the_module_s_card_says_what_since_when_how_to_fix_and_what_it_reaches",
    "M8739": f"{_H}test_two_faults_the_centre_s_card_lists_them",
    "M8740": "tests/unit/test_console_sky_card.py::test_no_band_over_the_sky_and_the_card_s_css",
    "M8751": f"{_H}test_the_reason_is_the_server_s_never_guessed_from_a_rule_off",
    "M8752": f"{_H}test_the_server_says_why_no_rule_can_poll",
    "M8753": f"{_H}test_the_module_s_card_says_what_since_when_how_to_fix_and_what_it_reaches",
    "M8754": f"{_H}test_the_console_s_config_carries_the_reason",
}
