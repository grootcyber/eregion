"""Lot SBM1 (#1982) — la chaîne de l'injecteur du plan de contrôle dite (un SBOM) et jugée (un scan
daté) sur le poste, avant que l'image qui la porte ne le quitte ; décisions de Jonathan du 17/12 :
local seulement, seul le binaire que nous construisons refuse ; troisième décision : l'acceptation
datée. M2156–M2161 : le seuil limité à ce binaire, la fraîcheur en âge et en sha, le refus sans scan,
le rapport illisible, la garde avant le docker build de make orodruin-push-dev. M2306–M2309 :
l'acceptation qui expire, liée au sha du PIN, relue par la garde ; l'attribution qui échoue fermée.
M2310 : une acceptation datée d'un jour à venir, qui porterait les 30 jours au-delà de leur borne.

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et TESTS
(ses ids → le test qui l'attrape) ; chemins en chaînes.
"""
SBOM = "scripts/stratus_sbom.py"
MAKE = "Makefile"

_T = "tests/unit/test_stratus_sbom.py::"

MUTANTS = [
    ("M2156", "the scan refuses on Terraform and the providers and lets the binary we build through: the "
     "threshold no longer limited to the Stratus binary (SBM1)",
     SBOM, '        ours = "ours" in {_whose(p, chain_at) for p in paths}',
     '        ours = "ours" not in {_whose(p, chain_at) for p in paths}'),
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
    ("M2306", "an expired acceptance still accepts: a High of the Stratus binary passes past the day Jonathan "
     "set (SBM1)",
     SBOM, '        if acc and now < _day(acc["expires"]):', "        if acc:"),
    ("M2307", "an acceptance bound to another binary still holds: moving the pin keeps the old acceptances "
     "(SBM1)",
     SBOM, '        if e["binary_sha256"] != binary_sha:\n', "        if False:\n"),
    ("M2308", "the gate no longer reads the expiry of the acceptances the scan relied on: a scan of last week "
     "opens the image past their end (SBM1)",
     SBOM, "    if lapsed:\n", "    if False:\n"),
    ("M2309", "a match in a path of no pinned piece is taken for the chain's, where nothing refuses: the "
     "attribution no longer fails closed (SBM1)",
     SBOM, '    raise ic.Unreadable(f"a match in {path[:80]}, no piece of the chain: whose binary is unknown")',
     '    return "chain"'),
    ("M2310", "an acceptance dated a day still to come reads: its 30 days start whenever the file says, the "
     "bound no longer holds (SBM1)",
     SBOM, '        if _day(e["accepted_on"]) > now:\n', "        if False:\n"),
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
    "M2306": _T + "test_an_expired_acceptance_refuses_and_says_so",
    "M2307": _T + "test_an_acceptance_file_that_does_not_read_refuses_before_any_tool",
    "M2308": _T + "test_the_gate_refuses_once_an_acceptance_the_scan_relied_on_expires",
    "M2309": _T + "test_a_path_of_no_pinned_piece_never_passes_for_the_chain " + _T
    + "test_an_unreadable_report_refuses_and_leaves_no_scan",
    "M2310": _T + "test_an_acceptance_file_that_does_not_read_refuses_before_any_tool",
}
