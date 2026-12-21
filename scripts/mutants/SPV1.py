"""Lot SPV1 (#2147) — la technique Stratus du lien Bastion partageable passe ``proven`` : le run
réel du 21/12 et sa détection sont relevés dans #281, et le catalogue les cite sur sa ligne de
statut. La garde lit le texte brut du catalogue : une entrée Stratus ``proven`` sans la citation
d'un commentaire de #281 ou #857 la fait tomber ; l'entrée ``proven`` reste sur la liste fermée
(``is_ready``, seule porte).

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et
TESTS (ses ids → le test qui l'attrape) ; chemins en chaînes. Plage M2553–M2554. « is_ready
n'accepte plus proven » existe déjà (M7133, STM1 ; le tuple READY_STATUSES, STM1g) : SPV1 ne le
double pas, il tient la liste fermée de Stratus elle-même.
"""
CATALOG = "technique_catalog.yaml"
STRATUS_ENGINE = "annatar/engines/stratus.py"

_TH = "tests/unit/test_stratus_hardening.py"

MUTANTS = [
    ("M2553", "a Stratus entry is proven without its bench proof cited on its status line — the "
     "link to the comment of #281 is gone, the catalog vouches for nothing (SPV1)",
     CATALOG,
     "        status: proven   # 21/12, run 20261221T102732Z, détecté en 461 s (600 attendues) : "
     "https://github.com/grootcyber/eregion/issues/281#issuecomment-7909841072\n",
     "        status: proven   # 21/12, run 20261221T102732Z, détecté en 461 s (600 attendues)\n"),
    ("M2554", "the closed Stratus allow-list drops a proven entry — the technique measured at the "
     "bench is refused as if it were planned, no longer run (SPV1)",
     STRATUS_ENGINE,
     '            if is_ready(entry.get("status"))}\n',
     '            if is_ready(entry.get("status")) and entry.get("status") != "proven"}\n'),
]

TESTS = {
    "M2553": f"{_TH}::test_a_proven_stratus_entry_cites_its_bench_proof_on_its_status_line",
    "M2554": f"{_TH}::test_the_proven_bastion_link_still_runs_through_the_real_catalog",
}
