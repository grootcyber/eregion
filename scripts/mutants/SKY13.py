"""SKY13 (#1483; Jonathan 02/12, on a mockup, the two answers recommended): an NSG, one body in the sky. An NSG's own
tile — a card filed on the NSG — is its satellite of PROTECT, never a second body, in the three views; the satellite
says the NSG's card in its core (blue a verdict waits, purple another card), its line counts the NSG's cards to judge;
DETECT's line goes to the satellite; a click on a satellite whose NSG waits pins the NSG. Each mutant takes a piece
back: the NSG a planet again beside its satellite, grouped (M9056) or not (M9057), its star drawn all the same (M9058),
the satellite's core its module's colour whatever waits on the NSG (M9059), the NSG's line to the centre, not to its
satellite (M9060), a click on a satellite whose NSG waits opening the satellite's card, the NSG's out of reach (M9061),
an NSG that governs no VM taken for a satellite — one that is drawn nowhere (M9062), the satellite silent on the NSG's
own cards (M9063); its relecture: a namesake out of reach the satellite of its tile (M9066), the NSG's card on every
satellite's core, a click on any of them pinning it (M9067). M9056–M9063, M9066 and M9067, measured by
tests/unit/test_console_sky_nsg.py."""
SK_JS = "eregion_console/static/infra_sky.js"
SD_JS = "eregion_console/static/infra_sky_draw.js"
GL_JS = "eregion_console/static/glorfindel.js"
_T = "tests/unit/test_console_sky_nsg.py::"

MUTANTS = [
    ("M9056", "an NSG that is its satellite a planet again beside it, grouped (SKY13)", SK_JS,
     "      const orbit = l.tiles.filter(t => !t.own && !t.sat);", "      const orbit = l.tiles.filter(t => !t.own);"),
    ("M9057", "an NSG that is its satellite a star again beside it, in « none » (SKY13)", SK_JS,
     "for (const t of tiles.filter(x => !x.sat)) out.push({ id: 'star:'", "for (const t of tiles) out.push({ id: 'star:'"),
    ("M9058", "an NSG that is its satellite drawn a star all the same (SKY13)", SD_JS,
     "if (bodyOf.get(t.key)?.self === t.key || t.sat) continue;", "if (bodyOf.get(t.key)?.self === t.key) continue;"),
    ("M9059", "the satellite's core its module's colour whatever waits on its NSG (SKY13)", SD_JS,
     "const tone = t && S.RANK(t.s || {}) ? core(t) : C(S.COLOR[(b || {}).mod]);", "const tone = C(S.COLOR[(b || {}).mod]);"),
    ("M9060", "the NSG's line to the centre, not to its satellite (SKY13)", SD_JS,
     "    if (t.sat) { const s = sats[S.satOf(t.sat, sats)]; if (s) return s.at; }   // SKY13: the NSG, its satellite\n", ""),
    ("M9061", "a click on a satellite whose NSG waits opens the satellite's card: the NSG's out of reach (SKY13)", SD_JS,
     "return t && S.RANK(t.s || {}) ? { a: t.key } : f; }", "return f; }"),
    ("M9062", "an NSG that governs no VM taken for a satellite: drawn nowhere (SKY13)", GL_JS,
     "return satIds.has(id) ? id : ''; };", "return id; };"),
    ("M9063", "the satellite silent on its NSG's own cards (SKY13)", GL_JS,
     "(own.length ? ` · the NSG: ${own.join(' · ')}` : '')", "''"),
    ("M9066", "a namesake out of reach, listed with a VM, the satellite of its tile (SKY13, relecture)", GL_JS,
     "const id = r.is_nsg && !_isOor(r) ? nsgById.get(", "const id = r.is_nsg ? nsgById.get("),
    ("M9067", "the NSG's card on every satellite's core, a click on any pinning the NSG (SKY13, relecture)", SK_JS,
     "if (t.sat && satOfId(t.sat) === id && (", "if (t.sat && ("),
]
TESTS = {
    "M9056": f"{_T}test_an_nsg_that_is_its_satellite_is_never_a_second_body",
    "M9057": f"{_T}test_an_nsg_that_is_its_satellite_is_never_a_second_body",
    "M9058": f"{_T}test_an_nsg_that_is_its_satellite_is_never_a_second_body",
    "M9059": f"{_T}test_the_satellite_s_core_says_the_nsg_s_card_in_the_tone_of_any_body",
    "M9060": f"{_T}test_detect_s_line_goes_to_the_satellite",
    "M9061": f"{_T}test_a_click_on_a_satellite_whose_nsg_waits_pins_the_nsg_a_calm_one_its_card",
    "M9062": f"{_T}test_an_nsg_of_the_inventory_that_governs_a_vm_is_its_satellite",
    "M9063": f"{_T}test_the_satellite_says_the_nsg_s_cards_to_judge_as_to_judge_counts_them",
    "M9066": f"{_T}test_an_nsg_of_the_inventory_that_governs_a_vm_is_its_satellite",
    "M9067": f"{_T}test_the_satellite_s_core_says_the_nsg_s_card_in_the_tone_of_any_body",
}
