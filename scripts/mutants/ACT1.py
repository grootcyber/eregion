"""ACT1 (#1377; Jonathan 30/11, on a mockup, « B+ »): the console answers on the click — a mode asked of the watch.
The window closes on the click; a toast and the tile (its row folded, its menus unfolded) say it is under way, its
outcome a toast; one not applied stays written on the tile — the server's reason and its time — until asked again or
let go; one request at a time a VM; the default mode the same, in Config. Each mutant takes a piece back:
- said at once: the click's toast (M8801), the tile's pill (M8803), the row's (M8813);
- one at a time: a second click deposits a second request (M8802), the activation opened again while it goes (M8809),
  the unfolded menu open meanwhile (M8811);
- the state read again before the pill goes (M8804); the window closed at once (M8808);
- not applied: the refusal in a toast only (M8805), its reason not the server's (M8806), written raw (M8807), off the
  tile (M8810), without « Review & turn on » (M8814); the default's menu left on the mode not applied (M8812).
M8801–M8814, measured by tests/unit/test_console_mode_ask.py."""
GJS = "eregion_console/static/glorfindel.js"
VC = "eregion_console/static/vm_card.js"
_T = "tests/unit/test_console_mode_ask.py::"

MUTANTS = [
    ("M8801", "nothing said on the click: the toast comes only with the watch's receipt (ACT1)", GJS,
     "  toast(`⏳ ${_askWords(what)[1]} ${vm ? `for ${vm}` : 'as the default mode'} — the watch applies it`, 4000);\n", ""),
    ("M8802", "a second click while it goes deposits a second request (ACT1)", GJS,
     "  if (_askPending(vm)) { toast(`⏳ ${vm || 'The default mode'}:", "  if (false) { toast(`⏳ ${vm || 'The default mode'}:"),
    ("M8803", "the tile without its pill while the request goes (ACT1)", GJS,
     "  if (!a || !a.pending) return '';\n  return `<span class=\"mode-asking\"", "  return '';\n  return `<span class=\"mode-asking\""),
    ("M8804", "the pill taken off before the state is read again: the old mode said a moment (ACT1)", GJS,
     "  await refreshState();                            // the mode as the server says it now, before the pill goes\n  if (!d.error) _modeAsk.delete(vm);\n",
     "  if (!d.error) _modeAsk.delete(vm);\n  await refreshState();\n"),
    ("M8805", "a request not applied said in a toast only, gone after 6 s (ACT1)", GJS,
     "    _modeAsk.set(vm, { what, at: new Date().toISOString(), pending: false, why: String(d.error) });", "    _modeAsk.delete(vm);"),
    ("M8806", "the reason of a request not applied not the server's (ACT1)", GJS,
     "pending: false, why: String(d.error) });", "pending: false, why: 'refused' });"),
    ("M8807", "the server's reason written raw on the tile (ACT1)", GJS,
     "(${_attr(fmtTime(a.at))}): ${_attr(a.why)}${again}", "(${_attr(fmtTime(a.at))}): ${a.why}${again}"),
    ("M8808", "the activation's window left open until the watch's receipt (ACT1)", GJS,
     "    closeModal();                                  // ACT1: at once — the tile says the rest\n", ""),
    ("M8809", "the activation opened again while its request goes: a second one possible (ACT1)", GJS,
     "  if (_askPending(vmName)) { toast(`⏳ ${vmName}: a change is already under way — the watch applies it`); return; }   // ACT1\n", ""),
    ("M8810", "the line of a request not applied left off the tile (ACT1)", GJS,
     "      ${_handledLines(resource_id, vm_name)}\n      ${_askLine(vm_name)}\n", "      ${_handledLines(resource_id, vm_name)}\n"),
    ("M8811", "the unfolded tile's mode menu open while a request for it goes (ACT1)", VC,
     "    : busy ? ' disabled title=\"A mode asked of the watch is under way: it applies it in a few seconds\"'\n", ""),
    ("M8812", "the default's menu left on the mode not applied: a default the watch never took (ACT1)", GJS,
     "  if (!_askPending('') && _state) sel.value = _state.autonomy_default || 'human_only';   // never the one not applied\n", ""),
    ("M8813", "a folded row silent while its request goes and once refused (ACT1)", GJS,
     "${mark}${_askRowMark(r.vm_name)}</span>", "${mark}</span>"),
    ("M8814", "an activation not applied without its « Review & turn on » (ACT1)", GJS,
     "  const again = vm && a.what === 'activation' ?", "  const again = false ?"),
]
TESTS = {
    "M8801": f"{_T}test_the_click_is_said_at_once_and_a_second_click_sends_nothing",
    "M8802": f"{_T}test_the_click_is_said_at_once_and_a_second_click_sends_nothing",
    "M8803": f"{_T}test_the_click_is_said_at_once_and_a_second_click_sends_nothing",
    "M8804": f"{_T}test_applied_the_pill_goes_once_the_state_is_read_again",
    "M8805": f"{_T}test_not_applied_its_reason_the_server_s_stays_on_the_tile",
    "M8806": f"{_T}test_not_applied_its_reason_the_server_s_stays_on_the_tile",
    "M8807": f"{_T}test_what_comes_from_outside_is_never_written_raw_and_each_says_its_own",
    "M8808": f"{_T}test_the_three_requests_go_through_it",
    "M8809": f"{_T}test_activation_is_not_opened_again_while_it_goes",
    "M8810": f"{_T}test_the_tile_says_it_folded_and_unfolded",
    "M8811": f"{_T}test_the_tile_says_it_folded_and_unfolded",
    "M8812": f"{_T}test_the_default_mode_locked_while_it_goes_then_back_to_the_real_one",
    "M8813": f"{_T}test_a_folded_row_says_it_too",
    "M8814": f"{_T}test_not_applied_its_reason_the_server_s_stays_on_the_tile",
}
