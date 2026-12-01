"""ENQ6c (#1407): a misleading refusal title, a silent fixed startup, mixed-language startup,
ignored --learned with precedents and an expired synthetic lesson in capture replays."""
SW = "glorfindel/enquiry/interrupteur.py"
SMOKE = "scripts/llm_smoke.py"
HARNESS = "scripts/harness_enquete.py"
_SWITCH_TEST = "tests/unit/test_enquiry_learned_model.py"
_HARNESS_TEST = "tests/unit/test_harness_enquete.py"

MUTANTS = [
    ("M8914", "the refusal title names the mode switch even when learned is refused (ENQ6c)", SW,
     '        console.print(f"[bold red]Enquiry configuration refused[/bold red] — the watch cannot start.\\n"\n',
     '        console.print(f"[bold red]{SWITCH} refused[/bold red] — the watch cannot start.\\n"\n'),
    ("M8915", "learned is silently ignored with precedents (ENQ6c)", SMOKE,
     '    if args.learned and args.precedents:\n'
     '        ap.error("--learned cannot be used with --precedents")\n',
     ''),
    ("M8916", "capture replays keep the synthetic lesson's original dates (ENQ6c)", HARNESS,
     '    if captured:\n'
     '        # A synthetic acceptance in force at the replay\'s decision time.\n'
     '        acceptee = {"at": (now - timedelta(days=1)).isoformat(), "echeance": (now + timedelta(days=6)).isoformat()}\n'
     '        carte = dict(carte, lecon=dict(_LECON, acceptee=acceptee))\n',
     ''),
    ("M8917", "learned has no startup notice in fixed mode (ENQ6c)", SW,
     '        return f"{LEARNED_SWITCH}={ON}: no effect in {FIXED} mode" if learned else ""\n',
     '        return ""\n'),
    ("M8918", "the loop sentence mixes French and English (ENQ6c)", SW,
     '    return (f"{SWITCH}={LOOP}: the enquiry loop allows up to {n(env)} model-selected reads within "\n'
     '            f"{t(env):g} s, with the sheet\'s required reads first"\n',
     '    return (f"{SWITCH}={LOOP} : la boucle de l\'enquête — au plus {n(env)} lecture(s) choisies par le modèle, "\n'
     '            f"en {t(env):g} s, les obligatoires de la fiche d\'abord"\n'),
    ("M8919", "the English loop sentence has a French console label (ENQ6c)", SW,
     '        console.print(f"[bold]Enquiry:[/bold] [cyan]{escape(said)}[/cyan]")\n',
     '        console.print(f"[bold]Enquête :[/bold] [cyan]{escape(said)}[/cyan]")\n'),
]

TESTS = {
    "M8914": f"{_SWITCH_TEST}::test_the_learned_refusal_has_a_neutral_title_and_names_the_variable",
    "M8915": f"{_HARNESS_TEST}::test_learned_and_precedents_are_refused_before_any_call",
    "M8916": f"{_HARNESS_TEST}::test_learned_replay_shows_the_layer_at_each_capture_s_decision_time",
    "M8917": f"{_SWITCH_TEST}::test_the_start_says_learned_has_no_effect_in_fixed",
    "M8918": f"{_SWITCH_TEST}::test_the_loop_start_is_entirely_in_english",
    "M8919": f"{_SWITCH_TEST}::test_the_loop_start_is_entirely_in_english",
}
