"""Lot SBM1 (#1982) — la chaîne de l'injecteur du plan de contrôle dite (un SBOM) et jugée (un scan
daté) sur le poste, avant que l'image qui la porte ne le quitte ; décisions de Jonathan du 17/12 :
local seulement, seul le binaire que nous construisons refuse. M2156–M2161 : le seuil limité à ce
binaire, la fraîcheur en âge et en sha, le refus sans scan, le rapport illisible, la garde avant le
docker build de make orodruin-push-dev.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et TESTS
(ses ids → le test qui l'attrape) ; chemins en chaînes.
"""
SBOM = "scripts/stratus_sbom.py"
MAKE = "Makefile"

_T = "tests/unit/test_stratus_sbom.py::"

MUTANTS = [
    ("M2156", "the scan refuses on Terraform and the providers and lets the binary we build through: the "
     "threshold no longer limited to the Stratus binary (SBM1)",
     SBOM, "        ours = OURS in paths", "        ours = OURS not in paths"),
    ("M2157", "a scan of any age opens the image: the freshness in age no longer checked (SBM1)",
     SBOM, "    if age > MAX_SCAN_AGE or age < timedelta(0):", "    if age < timedelta(0):"),
    ("M2158", "the gate compares the names of the files scanned, not their sha256: a staged file changed "
     "after the scan goes into the image (SBM1)",
     SBOM, "    if files != present:", "    if set(files) != set(present):"),
    ("M2159", "a staging without a scan is taken for an empty one: Stratus goes into the image unjudged (SBM1)",
     SBOM, "    if not present and not report_path.exists():", "    if not present or not report_path.exists():"),
    ("M2160", "a match whose binary is not said is taken for the chain's, never a refusal: a report that "
     "does not read passes (SBM1)",
     SBOM, "        if not paths or not all(paths):\n            raise ic.Unreadable(",
     "        if False:\n            raise ic.Unreadable("),
    ("M2161", "make orodruin-push-dev builds the image that carries the staging without the gate (SBM1)",
     MAKE, "\t@python3 scripts/stratus_sbom.py gate\n", ""),
]

TESTS = {
    "M2156": _T + "test_a_high_cve_fixed_upstream_in_the_stratus_binary_refuses " + _T
    + "test_the_same_cve_in_terraform_or_a_provider_is_accepted_and_listed",
    "M2157": _T + "test_seven_days_exactly_pass_one_second_more_refuses " + _T
    + "test_the_gate_refuses_a_stale_scan_and_one_from_the_future",
    "M2158": _T + "test_a_changed_sha_refuses",
    "M2159": _T + "test_the_gate_refuses_a_staging_without_a_scan",
    "M2160": _T + "test_an_unreadable_report_refuses_and_leaves_no_scan",
    "M2161": _T + "test_the_image_that_carries_stratus_is_gated_before_its_docker_build",
}
