"""ENG1i (#1340), its first half: the operator's scripts in English — `scripts/{doctor,mobile,pair_rotate,
console_rotate,agent_token,identity_map,adoption,credential_expiry,operator_cidr}.py`; S8 from 796 to 343 (the
Makefile, infra/terraform/, and the four parts of bench_shared's French sentence). Each mutant takes back what
reads a text in both languages, or a string the lot put in English: the CD's reminders read in French only, in
English only, or with the French spacing only (M8655–M8657); the console's token said unknown to an English CD
(M8658); the identity map's English sources, headings or planned mark no longer read as their French
(M8659–M8661); the pin's line written in other words than the dry run leaves out (M8662); the tunnel's hours in
`%d/%m` again (M8663); a string of `make doctor` back in French (M8664); the identity map's French sources
counted as a debt (M8665); a reminder's pair read without its bound, the console's token said with the
console's (M8666). M8655–M8666.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
PAIR = "scripts/pair_rotate.py"
ROTATE = "scripts/console_rotate.py"
MAP = "scripts/identity_map.py"
MOBILE = "scripts/mobile.py"
DOCTOR = "scripts/doctor.py"
GUARD = "scripts/french_output.py"

_PAIR = "tests/unit/test_pair_rotate.py::test_eng1i_the_cd_s_reminders_are_read_in_either_language"
_ROTATE = "tests/unit/test_console_rotate.py::test_eng1i_the_cd_s_reminder_of_the_token_is_read_in_either_language"
_MAP = "tests/unit/test_identity_map.py::"
_MOBILE = "tests/unit/test_mobile.py::"
_FO = "tests/unit/test_french_output.py::test_the_operator_s_scripts_are_in_english"

MUTANTS = [
    ("M8655", "the CD's reminders read in English only: a CD not reinstalled since ENG1h, in French, says none "
     "(ENG1i)", PAIR,
     'REMINDERS = ("rappels", "reminders")\n', 'REMINDERS = ("reminders",)\n'),
    ("M8656", "the CD's reminders read in French only: a CD reinstalled after ENG1h says none (ENG1i)", PAIR,
     'REMINDERS = ("rappels", "reminders")\n', 'REMINDERS = ("rappels",)\n'),
    ("M8657", "a reminder's pair read with the French spacing only: « reminders · console: … » not the console's "
     "(ENG1i)", PAIR,
     're.search(rf" {re.escape(pair)}(?: |:)", line)', 're.search(rf" {re.escape(pair)} ", line)'),
    ("M8666", "a reminder's pair read without its bound: `PAIR=console` says the reminders of `console-token` "
     "too (ENG1i)", PAIR,
     're.search(rf" {re.escape(pair)}(?: |:)", line)', 're.search(rf" {re.escape(pair)}", line)'),
    ("M8658", "the console's token read in the CD's French line only: an English CD said « from before ROT2 » "
     "(ENG1i)", ROTATE,
     "    if ok and not any(pr.reminder_of(s, NAME) for s in said[1:]):\n",
     '    if ok and not any(f" {NAME} " in s for s in said[1:]):\n'),
    ("M8659", "a source of the identity map written in English read as unknown (ENG1i)", MAP,
     "        source = SOURCE_WORDS.get(cells[-1], cells[-1])\n", "        source = cells[-1]\n"),
    ("M8660", "a heading of the identity map written in English: its matrix or its register read empty (ENG1i)",
     MAP,
     "    lines = [HEADINGS.get(line, line) for line in text.splitlines()]\n",
     "    lines = text.splitlines()\n"),
    ("M8661", "a planned identity marked « planned » said unmarked: the map refused for its language (ENG1i)",
     MAP,
     "        elif SOURCE_WORDS.get(matrix[ident][-1], matrix[ident][-1]) != PLANNED_SOURCE:\n",
     "        elif matrix[ident][-1] != PLANNED_SOURCE:\n"),
    ("M8662", "the pin's line written in other words than the dry run leaves out: a dry run before known_host.sh "
     "refused (ENG1i)", MOBILE,
     '        lines.append((FAIL, f"{PIN_MISSING} — {why}: make imladris-tunnel-install"))\n',
     '        lines.append((FAIL, f"tunnel: the host key isn\'t pinned — {why}: make imladris-tunnel-install"))\n'),
    ("M8663", "the tunnel's hours said « dd/mm » again, not ISO (ENG1i)", MOBILE,
     '    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(t))\n',
     '    return time.strftime("%d/%m %H:%M UTC", time.gmtime(t))\n'),
    ("M8664", "make doctor's verdict back in French: a script at 0 reads French again (ENG1i)", DOCTOR,
     '    lines.append("Everything is ready." if not failed', '    lines.append("Tout est prêt." if not failed'),
    ("M8665", "the identity map's French sources counted as a debt: the docs' words to translate (ENG1i)", GUARD,
     '    ("scripts/identity_map.py", "dépôt", "a source of the identity map in docs/, which stays French"),\n', ""),
]

TESTS = {
    "M8655": _PAIR,
    "M8656": _PAIR,
    "M8657": _PAIR,
    "M8666": _PAIR,
    "M8658": _ROTATE,
    "M8659": f"{_MAP}test_eng1i_a_source_written_in_english_is_read_as_its_french",
    "M8660": f"{_MAP}test_eng1i_a_heading_written_in_english_is_read_as_its_french",
    "M8661": f"{_MAP}test_eng1i_a_source_written_in_english_is_read_as_its_french",
    "M8662": f"{_MOBILE}test_eng1i_a_dry_run_before_known_host_sh_leaves_out_the_pin_s_line_alone",
    "M8663": f"{_MOBILE}test_the_hours_of_the_tunnel_are_said_in_utc_whatever_the_workstation_s_zone",
    "M8664": _FO,
    "M8665": _FO,
}
