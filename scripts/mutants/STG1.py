"""Lot STG1 (#1980, audit du 04/12, V-07) : un armement pour Stratus n'annonce que des garanties lues.
Sans EREGION_STRATUS_SUBSCRIPTION, `read_stratus` rendait « rien de manquant » et `read_sandbox` ne
lisait pas sa preuve : la session portait des garanties jamais lues. Une phase sans détonateur
partait en local, sur le bridge où l'IMDS répond avec l'identité de l'hôte, et le détonateur sans
identité dédiée retombait sur l'identité managée (MSI1). Désormais : la garantie `stratus` manque
sans l'abonnement dédié, la preuve du bac à sable est toujours lue (et seulement pour un armement
Stratus ou d'annuaire), le moteur et l'exécuteur refusent une phase sans détonateur, et le
détonateur refuse une technique du plan de contrôle sans identité dédiée. M2280–M2285, mesurés par
tests/unit/test_stratus_contract.py, tests/unit/test_orodruin.py et
tests/unit/test_annatar_stratus.py.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes.
"""
ORODRUIN = "eregion_core/orodruin.py"
STRATUS_HOST = "annatar/executors/stratus_host.py"
ENGINE = "annatar/runner/engine.py"

_TSC = "tests/unit/test_stratus_contract.py"
_TAS = "tests/unit/test_annatar_stratus.py"

_UNSET = f"{_TSC}::test_read_stratus_says_the_guarantee_missing_without_its_subscription"
_SANDBOX = f"{_TSC}::test_read_sandbox_reads_its_proof_without_the_dedicated_subscription"
_LOCAL = f"{_TAS}::test_a_phase_without_a_detonator_is_refused_before_it_is_journaled"
_NO_DETONATOR = f"{_TAS}::test_a_stratus_run_without_a_detonator_is_refused_before_any_cloud_call"
_HOST_ID = f"{_TAS}::test_the_detonator_refuses_a_control_plane_phase_on_the_host_identity"

_ENGINE_GUARD = ("            if detonate is None and not self.dry_run:   # STG1: never a phase on "
                 "the bridge\n                return _no_stratus_detonator(run_id)\n"
                 "            executor = StratusExecutor(resolved, session, target=")

MUTANTS = [
    ("M2280", "read_stratus inert again without its subscription — a Stratus session carries a "
     "closed role never read, and the run falls back on the host's identity (STG1)",
     ORODRUIN,
     "        # Refused before any token is asked: nothing to read the closed role on.\n",
     "        return []\n"),
    ("M2281", "read_sandbox inert again without the dedicated subscription — a directory session "
     "carries a sandbox proof never read (STG1)",
     ORODRUIN,
     "    if read_proof is None:\n        def read_proof():\n",
     "    if not stratus_subscription():\n        return []\n"
     "    if read_proof is None:\n        def read_proof():\n"),
    ("M2282", "the executor no longer refuses a phase without its detonator — it is journaled and "
     "counted before failing, instead of refused on the bridge (STG1)",
     STRATUS_HOST,
     "        if self._detonate is None:\n",
     "        if False:\n"),
    ("M2283", "the engine no longer refuses a control-plane run without a detonator — it builds the "
     "executor and plays the phases on the host's identity (STG1; anchor moved by STS1)",
     ENGINE,
     _ENGINE_GUARD + "scope.target,",
     "            executor = StratusExecutor(resolved, session, target=scope.target,"),
    ("M2284", "the engine no longer refuses a directory run without a detonator — it opens the "
     "exercise window and plays the cycle (STG1)",
     ENGINE,
     _ENGINE_GUARD + "target,",
     "            executor = StratusExecutor(resolved, session, target=target,"),
    ("M2285", "the executor falls back on the host's managed identity again (MSI1) — the detonator "
     "plays a control-plane phase without the dedicated identity (STG1)",
     STRATUS_HOST,
     "        identity = stratus_run_env(os.environ)\n        if not identity:\n",
     "        from annatar.engines.stratus import azure_provider_env\n"
     "        identity = stratus_run_env(os.environ) or azure_provider_env(os.environ)\n"
     "        if not identity:\n"),
]

TESTS = {
    "M2280": _UNSET,
    "M2281": _SANDBOX,
    "M2282": _LOCAL,
    "M2283": _NO_DETONATOR,
    "M2284": _NO_DETONATOR,
    "M2285": _HOST_ID,
}
