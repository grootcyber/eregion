"""Lot FIC1 (#2084) — une entrée Stratus du plan de contrôle que le rôle fermé ne permet pas de
jouer repasse ``planned`` (décision de Jonathan du 18/12) : sa sonde Graph est retirée, et la garde
de statut de V31 refuse son run au ``resolve``, avant le binaire, l'armement d'Orodruin,
l'exécuteur et tout appel au cloud.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M5201–M5204. Le mutant
« is_ready accepte planned » existe déjà (M2294, V31) : FIC1 ne le double pas.
"""
CATALOG = "technique_catalog.yaml"
STRATUS_ENGINE = "annatar/engines/stratus.py"
ENGINE_RUN = "annatar/runner/engine.py"

_TAS = "tests/unit/test_annatar_stratus.py"
_REFUSED = f"{_TAS}::test_the_shipped_fic_scenario_is_refused_by_its_status_before_any_cloud_call"
_PLANNED = f"{_TAS}::test_fic_identity_scenario_is_valid_and_planned_in_the_catalog"

MUTANTS = [
    ("M5201", "the catalog entry the closed role cannot play is read as ready again — its run "
     "passes the status guard and goes on to the binary (FIC1)",
     CATALOG,
     "        status: planned   # FIC1 (#2084, 18/12) : injouable, refusée avant tout appel au cloud\n",
     "        status: implemented   # FIC1 (#2084, 18/12) : injouable, refusée avant tout appel au cloud\n"),
    ("M5202", "the removed Graph probe comes back on the planned entry — a read of the directory "
     "that was wrong since R2a (FIC1, stratus-cible.md § 5)",
     CATALOG,
     "        engine_ref: azure.persistence.backdoor-managed-identity-fic\n",
     "        engine_ref: azure.persistence.backdoor-managed-identity-fic\n"
     "        graph_probe:\n"
     "          name: stratus-fic-app-absent\n"
     "          read: \"/v1.0/applications?$filter=startswith(displayName,'stratus-red-team')"
     "&$select=id\"\n"
     "          expect_absent: true\n"),
    ("M5203", "the resolve reads the binary before the status — a planned technique is refused "
     "after the binary is read, by another reason, no longer by its status (FIC1)",
     STRATUS_ENGINE,
     "    why = _not_ready(tid, entry)\n"
     "    if why:\n"
     "        raise StratusError(why)   # V31: refused before the binary, the arming, any phase\n"
     "    digest = verify_binary(binary_path, stratus_dir)\n",
     "    digest = verify_binary(binary_path, stratus_dir)\n"
     "    why = _not_ready(tid, entry)\n"
     "    if why:\n"
     "        raise StratusError(why)   # V31: refused before the binary, the arming, any phase\n"),
    ("M5204", "the resolve's refusal no longer stops the run — a planned technique goes on to "
     "Orodruin's arming and the executor, refused later if at all (FIC1)",
     ENGINE_RUN,
     '                console.print(f"[red]Stratus unresolved:[/red] {outside(e)}")\n'
     '                return RunOutcome(run_id, "unknown", error=f"stratus: {e}", refused=True)\n',
     '                console.print(f"[red]Stratus unresolved:[/red] {outside(e)}")\n'
     "                stratus_resolved = None\n"),
]

TESTS = {
    "M5201": _REFUSED,
    "M5202": _PLANNED,
    "M5203": _REFUSED,
    "M5204": _REFUSED,
}
