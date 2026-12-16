"""Lot STS1 (#1993) — le périmètre Stratus : la souscription dédiée entière
(EREGION_STRATUS_SUBSCRIPTION), jamais AZURE_SUBSCRIPTION_ID ni une souscription protégée, des
techniques seulement, zone bench imposée sans lire d'étiquette ; la fenêtre d'exercice vise la
souscription et dit son confinement (``confinement: stratus-subscription``) ; le chemin des VM garde
le périmètre du banc.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M6246–M6253.
"""
INSCRIPTION = "eregion_core/inscription.py"
ENGINE = "annatar/runner/engine.py"

_TI = "tests/unit/test_inscription.py"
_TS = "tests/unit/test_annatar_stratus.py"

MUTANTS = [
    ("M6246", "the Stratus scope falls back to AZURE_SUBSCRIPTION_ID when the dedicated "
     "subscription is unset — the run acts where the operator's identity lives (STS1)",
     INSCRIPTION,
     "        sub = stratus_subscription(env).lower()\n",
     "        sub = (stratus_subscription(env) or (os.environ if env is None else env)"
     ".get(\"AZURE_SUBSCRIPTION_ID\", \"\")).strip().lower()\n"),
    ("M6247", "a protected subscription (Orodruin's own, the operator's list) is accepted as the "
     "Stratus scope (STS1)",
     INSCRIPTION,
     "        if sub in protected_subscriptions(env):\n",
     "        if False:\n"),
    ("M6248", "a fault is accepted in the Stratus subscription — only techniques run there (STS1)",
     INSCRIPTION,
     '        if kind != "technique":\n            return GuardResult(False, f"a {literal(kind)!r} never runs',
     '        if kind not in ("technique", "fault"):\n            return GuardResult(False, f"a {literal(kind)!r} never runs'),
    ("M6249", "the Stratus scope accepts any subscription — a target outside the dedicated one "
     "passes (STS1)",
     INSCRIPTION,
     '        if rid != self.target and not rid.startswith(self.target + "/"):',
     '        if not rid.startswith("/subscriptions/"):'),
    ("M6250", "a scenario naming another subscription than the dedicated one is no longer refused "
     "(STS1)",
     ENGINE,
     "    if named and str(named).strip().lower() != scope.subscription_id:\n",
     "    if False:\n"),
    ("M6251", "the exercise window no longer targets the dedicated subscription — it names a group "
     "of it instead (STS1)",
     ENGINE,
     "targets=[scope.target], destructive=destructive",
     'targets=[scope.target + "/resourceGroups/rg-celebrimbor"], destructive=destructive'),
    ("M6252", "the exercise window of a Stratus run no longer says its confinement (STS1)",
     ENGINE,
     "                    confinement=STRATUS_SUBSCRIPTION, **self._window_bound())",
     "                    **self._window_bound())"),
    ("M6253", "the VM path takes the Stratus scope — the bench's Scope reads "
     "EREGION_STRATUS_SUBSCRIPTION first (STS1)",
     INSCRIPTION,
     '                   subscription_id=(os.environ.get(SUBSCRIPTION_ENV) or "").strip())',
     '                   subscription_id=(os.environ.get("EREGION_STRATUS_SUBSCRIPTION")\n'
     '                                    or os.environ.get(SUBSCRIPTION_ENV) or "").strip())'),
]

TESTS = {
    "M6246": f"{_TI}::test_the_stratus_scope_never_reads_azure_subscription_id",
    "M6247": f"{_TI}::test_the_stratus_scope_refuses_an_unusable_subscription",
    "M6248": f"{_TI}::test_the_stratus_scope_runs_techniques_only_in_zone_bench",
    "M6249": f"{_TI}::test_the_stratus_scope_refuses_anything_outside_its_subscription",
    "M6250": f"{_TS}::test_run_stratus_refuses_a_scenario_aimed_elsewhere",
    "M6251": f"{_TS}::test_run_stratus_runs_in_the_dedicated_subscription_without_any_tag",
    "M6252": f"{_TS}::test_run_stratus_runs_in_the_dedicated_subscription_without_any_tag",
    "M6253": f"{_TI}::test_the_vm_path_keeps_the_bench_scope_in_the_stratus_subscription",
}
