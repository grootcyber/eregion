"""SHD1 (#2019): passwd and login.defs installed at their exact fixed version (1:4.17.5-0+deb13u1, the epoch
included, from trixie-security) in both images, the third written and dated exception to « no apt-get upgrade »,
in the same layer as OSSL1's and LIBC2's, until a digest of the base carries the fix. M7683–M7689: passwd and
login.defs dropped from one Dockerfile, login.defs left out, another exact version (the base's), the way out
lost, a second apt-get layer, the header's list of exceptions back to OSSL1 and LIBC2, the pins slipped in
without their dated exception."""
GLOR = "glorfindel/Dockerfile"
ANNA = "annatar/Dockerfile"
_I = "tests/unit/test_image_cves.py::"

_V = "1:4.17.5-0+deb13u1"
_EARLIER = ("openssl=3.5.10-1~deb13u1 libssl3t64=3.5.10-1~deb13u1 openssl-provider-legacy=3.5.10-1~deb13u1 "
            "libc6=2.41-12+deb13u6 libc-bin=2.41-12+deb13u6")
_PINS = f"passwd={_V} login.defs={_V}"
_RUN = ("RUN apt-get update && \\\n"
        f"    apt-get install -y --no-install-recommends {_EARLIER} {_PINS} && \\\n"
        "    rm -rf /var/lib/apt/lists/*\n")
_TWO_LAYERS = ("RUN apt-get update && \\\n"
               f"    apt-get install -y --no-install-recommends {_EARLIER} && \\\n"
               "    rm -rf /var/lib/apt/lists/*\n"
               "RUN apt-get update && \\\n"
               f"    apt-get install -y --no-install-recommends {_PINS} && \\\n"
               "    rm -rf /var/lib/apt/lists/*\n")
_REMOVE = ("# Remove passwd and login.defs from the layer as soon as the base digest carries them at 1:4.17.5-0+deb13u1 or\n"
           "# newer: in the very PR of Dependabot's bump that brings it (docs/operations.md, « Les images publiées »); the\n")
_HEADER = "# the three exceptions written and dated below (OSSL1, LIBC2, SHD1), each package at its exact version.\n"

MUTANTS = [
    ("M7683", "the injectors' image no longer installs the fixed passwd: its High CVE back in it alone (SHD1)",
     ANNA, f" {_PINS} && ", " && "),
    ("M7684", "login.defs left out of the layer: it stays at the base's vulnerable 1:4.17.4-2 (SHD1)",
     GLOR, f" login.defs={_V} && ", " && "),
    ("M7685", "the layer installs passwd and login.defs at another exact version than the one decided, the base's "
     "(SHD1)", ANNA, f" {_PINS} && ", " " + _PINS.replace(_V, "1:4.17.4-2") + " && "),
    ("M7686", "SHD1's way out lost: nobody says when to remove passwd and login.defs, they stay pinned forever "
     "(SHD1)", GLOR, _REMOVE, "# (docs/operations.md, « Les images publiées »); the\n"),
    ("M7687", "SHD1 written as a second apt-get layer beside the first one instead of in the one exception layer "
     "(SHD1)", GLOR, _RUN, _TWO_LAYERS),
    ("M7688", "the header still names OSSL1 and LIBC2 alone: SHD1's exception unsaid where the rule is read (SHD1)",
     ANNA, _HEADER, "# the two exceptions written and dated below (OSSL1, LIBC2), each package at its exact version.\n"),
    ("M7689", "passwd and login.defs pinned in the layer without their dated exception: no decision, no way out "
     "(SHD1)", GLOR, "# SHD1 (#2019) — the third exception, ", "# The third exception, "),
]
TESTS = {
    "M7683": _I + "test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version",
    "M7684": _I + "test_each_exception_installs_its_packages_at_the_exact_version_decided",
    "M7685": _I + "test_each_exception_installs_its_packages_at_the_exact_version_decided",
    "M7686": _I + "test_the_exception_says_its_reason_its_date_and_when_to_remove_it",
    "M7687": _I + "test_the_written_exceptions_are_the_only_packages_installed_and_the_earlier_ones_left",
    "M7688": _I + "test_the_header_says_the_exception_once",
    "M7689": _I + "test_the_written_exceptions_are_the_only_packages_installed_and_the_earlier_ones_left",
}
