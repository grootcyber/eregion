"""LIBC2 (#1918): libc6 and libc-bin installed at their exact fixed version (2.41-12+deb13u6, from
trixie-security) in both images, the second written and dated exception to « no apt-get upgrade », in the same
layer as OSSL1's (and SHD1's since #2019), until a digest of the base carries the fix. M7393–M7399: libc6 and
libc-bin dropped from one Dockerfile, libc-bin left out, another exact version (the base's), the way out lost, a
second apt-get layer, the header's list of exceptions without LIBC2, the pins slipped in without their dated
exception."""
GLOR = "glorfindel/Dockerfile"
ANNA = "annatar/Dockerfile"
_I = "tests/unit/test_image_cves.py::"

_V = "2.41-12+deb13u6"
_OSSL = "openssl=3.5.10-1~deb13u1 libssl3t64=3.5.10-1~deb13u1 openssl-provider-legacy=3.5.10-1~deb13u1"
_PINS = f"libc6={_V} libc-bin={_V}"
_SHD1 = "passwd=1:4.17.5-0+deb13u1 login.defs=1:4.17.5-0+deb13u1"
_RUN = ("RUN apt-get update && \\\n"
        f"    apt-get install -y --no-install-recommends {_OSSL} {_PINS} {_SHD1} && \\\n"
        "    rm -rf /var/lib/apt/lists/*\n")
_TWO_LAYERS = ("RUN apt-get update && \\\n"
               f"    apt-get install -y --no-install-recommends {_OSSL} && \\\n"
               "    rm -rf /var/lib/apt/lists/*\n"
               "RUN apt-get update && \\\n"
               f"    apt-get install -y --no-install-recommends {_PINS} {_SHD1} && \\\n"
               "    rm -rf /var/lib/apt/lists/*\n")
_REMOVE = ("# Remove libc6 and libc-bin from the layer as soon as the base digest carries them at 2.41-12+deb13u6 or newer:\n"
           "# in the very PR of Dependabot's bump that brings it (docs/operations.md, « Les images publiées »); the layer\n")
_HEADER = "# the three exceptions written and dated below (OSSL1, LIBC2, SHD1), each package at its exact version.\n"

MUTANTS = [
    ("M7393", "the injectors' image no longer installs the fixed libc: its two High CVEs back in it alone (LIBC2)",
     ANNA, f" {_PINS} passwd=", " passwd="),
    ("M7394", "libc-bin left out of the layer: it stays at the base's vulnerable 2.41-12+deb13u5 (LIBC2)",
     GLOR, f" libc-bin={_V} passwd=", " passwd="),
    ("M7395", "the layer installs libc6 and libc-bin at another exact version than the one decided, the base's "
     "(LIBC2)", ANNA, f" {_PINS} passwd=", " " + _PINS.replace(_V, "2.41-12+deb13u5") + " passwd="),
    ("M7396", "LIBC2's way out lost: nobody says when to remove libc6 and libc-bin, they stay pinned forever "
     "(LIBC2)", GLOR, _REMOVE, "# (docs/operations.md, « Les images publiées »); the layer\n"),
    ("M7397", "LIBC2 written as a second apt-get layer beside OSSL1's instead of in the one exception layer (LIBC2)",
     GLOR, _RUN, _TWO_LAYERS),
    ("M7398", "the header no longer names LIBC2: its exception unsaid where the rule is read (LIBC2)", ANNA,
     _HEADER, "# the two exceptions written and dated below (OSSL1, SHD1), each package at its exact version.\n"),
    ("M7399", "libc6 and libc-bin pinned in the layer without their dated exception: no decision, no way out "
     "(LIBC2)", GLOR, "# LIBC2 (#1918) — the second exception, ", "# The second exception, "),
]
TESTS = {
    "M7393": _I + "test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version",
    "M7394": _I + "test_each_exception_installs_its_packages_at_the_exact_version_decided",
    "M7395": _I + "test_each_exception_installs_its_packages_at_the_exact_version_decided",
    "M7396": _I + "test_the_exception_says_its_reason_its_date_and_when_to_remove_it",
    "M7397": _I + "test_the_written_exceptions_are_the_only_packages_installed_and_the_earlier_ones_left",
    "M7398": _I + "test_the_header_says_the_exception_once",
    "M7399": _I + "test_the_written_exceptions_are_the_only_packages_installed_and_the_earlier_ones_left",
}
