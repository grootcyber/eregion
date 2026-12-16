"""Lot SPN1 (#2005) — le pin Stratus monte vers v2.39.0, qui porte en amont notre ancien patch de
SKU (DataDog/stratus-red-team#1044) : plus aucun patch appliqué, mais le mécanisme reste (chaque
patch du répertoire, zéro accepté) ; la toolchain passe à go1.27.5 (v2/go.mod exige go 1.27.0),
épinglée par digest, et un EREGION_GO local qui n'est pas cette version est refusé. M7578–M7581.
La garde du sha construit contre le PIN reste mesurée par M5681 (R2BW), le digest de l'image par
M5691 (R2BX, réancré), le sha enregistré par M5671 (R2BV, réancré).

Forme chargée par scripts/mutation_check.py : MUTANTS (id, description, fichier, old, new) et TESTS
(ses ids → le test qui l'attrape) ; chemins en chaînes.
"""
BUILD = "scripts/stratus_build.py"

_T = "tests/unit/test_stratus_build.py::"

MUTANTS = [
    ("M7578", "the Go version the build requires diverges from the pinned golang image — a local "
     "EREGION_GO is held to another toolchain than the one the PIN's sha was built with (SPN1)",
     BUILD, 'GO_VERSION = "go1.27.5"', 'GO_VERSION = "go1.26.11"'),
    ("M7579", "a local EREGION_GO of another version is not refused — it builds another sha, "
     "refused only after the whole build (SPN1)",
     BUILD, "    if got != GO_VERSION:", "    if False:"),
    ("M7580", "the build no longer checks the local EREGION_GO's version before building (SPN1)",
     BUILD, "        check_local_go(go)", "        pass"),
    ("M7581", "a reviewed patch of the directory is ignored by the build — the binary no longer "
     "carries what the PIN's provenance says (SPN1)",
     BUILD, "    for patch in patch_files(patches):", "    for patch in patch_files(patches)[1:]:"),
]

TESTS = {
    "M7578": _T + "test_go_image_matches_the_required_version",
    "M7579": _T + "test_check_local_go_refuses_another_version",
    "M7580": _T + "test_default_build_refuses_a_local_go_of_another_version",
    "M7581": _T + "test_prepare_source_applies_every_patch_of_the_directory",
}
