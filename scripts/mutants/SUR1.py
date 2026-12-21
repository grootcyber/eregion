"""Lot SUR1 (#2155) — les suites de SRX1 et de SPV1 : le masque de sortie lit chaque fin de ligne
(``\\n``, ``\\r\\n``, un ``\\r`` seul) et les clés ``passphrase`` et ``credential`` ; le chemin
d'exception du détonateur reste masqué ; ce qu'une VM cible répond à Run Command est masqué avant
d'être affiché. Puis les suites de la relecture (M7843–M7847) : l'option de ligne de commande, la
valeur seule après une clé vide, le contrôle d'intégrité masqué, l'ordre « masquer puis couper » de
Run Command, la clé ``passphrase``.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plages M7175–M7178, M7843–M7847.
"""
MASK = "annatar/engines/stratus_output.py"
DET = "annatar/executors/stratus_detonator.py"
VM = "annatar/executors/azure_vm.py"
_T = "tests/unit/test_annatar_stratus_output.py"

MUTANTS = [
    ("M7175", "a carriage return no longer ends a line for the mask: a value after a lone \\r, or on "
     "a line that carries one, is shown as it was printed (SUR1)", MASK,
     '_LINE_END = re.compile(r"(\\r\\n|\\r|\\n)")\n', '_LINE_END = re.compile(r"(\\n)")\n'),
    ("M7176", "credential is no longer a key: the value of a client_credential line is shown (SUR1)",
     MASK,
     '               r"|(?<![a-z])credentials?"\n', ""),
    ("M7177", "a phase that crashes in the detonator answers its exception unmasked: a password it "
     "quoted leaves the sandbox, written in the run's box (SUR1)", DET,
     '                resp["stderr"] = mask_output(resp["stderr"])   # SRX1: an exception may quote it\n',
     ""),
    ("M7178", "what a target VM answers to Run Command is shown unmasked: a password it printed on "
     "the operator's terminal (SUR1)", VM,
     'console.print(f"  [dim]{outside(mask_output(output).strip()[-200:])}[/dim]")',
     'console.print(f"  [dim]{outside(output.strip()[-200:])}[/dim]")'),
    ("M7843", "a command-line option named by a key keeps its value: the --password an az login "
     "takes after a tab is shown (SUR1)", MASK,
     "        masked.append(_KEYED.sub(_mask_value, _OPTION.sub(_mask_option, line)))\n",
     "        masked.append(_KEYED.sub(_mask_value, line))\n"),
    ("M7844", "a value alone on the line after an empty key is shown: the token printed after "
     "'token:' (SUR1)", MASK,
     "        waiting = _ends_on_an_empty_key(line)\n",
     "        waiting = False\n"),
    ("M7845", "a failed integrity check shows the VM's output unmasked: a password it printed on "
     "the operator's terminal (SUR1)", VM,
     'console.print(f"  [dim]{outside(mask_output(output).strip())}[/dim]")',
     'console.print(f"  [dim]{outside(output.strip())}[/dim]")'),
    ("M7846", "Run Command's answer is cut to its last 200 characters before it is masked: a value "
     "whose key was cut away is shown (SUR1)", VM,
     'console.print(f"  [dim]{outside(mask_output(output).strip()[-200:])}[/dim]")',
     'console.print(f"  [dim]{outside(mask_output(output.strip()[-200:]))}[/dim]")'),
    ("M7847", "passphrase is no longer a key: the value of an ssh_key_passphrase line is shown "
     "(SUR1)", MASK,
     '_SECRET_KEY = (r"(?:pass(?:word|wd|phrase)|',
     '_SECRET_KEY = (r"(?:pass(?:word|wd)|'),
]
TESTS = {
    "M7175": f"{_T}::test_a_carriage_return_ends_a_line_for_the_mask_and_stays",
    "M7176": f"{_T}::test_a_line_whose_key_says_a_credential_has_its_value_masked",
    "M7177": f"{_T}::test_a_crashed_phase_answers_rc_1_its_error_masked_and_counts_as_played",
    "M7178": f"{_T}::test_what_a_vm_answers_is_shown_masked_and_returned_as_it_is",
    "M7843": f"{_T}::test_a_command_line_option_named_by_a_key_has_its_value_masked",
    "M7844": f"{_T}::test_a_value_alone_on_the_line_after_an_empty_key_is_masked",
    "M7845": f"{_T}::test_a_failed_integrity_check_shows_the_vm_s_output_masked",
    "M7846": f"{_T}::test_what_a_vm_answers_is_masked_before_it_is_cut",
    "M7847": f"{_T}::test_a_line_whose_key_says_a_credential_has_its_value_masked",
}
