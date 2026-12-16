"""ZLIB1 (#962): the first of the exceptions to « no apt-get upgrade », a package at its exact fixed version in
both images, written and dated until a digest of the base carries the fix. Its zlib1g layer left with the bump
to Debian 13.8 (OSSL1, #1784); the rules it set hold every exception written, so these mutants now act on the
one layer in both Dockerfiles (OSSL1's, LIBC2's and SHD1's): a package left at a free version, an upgrade
slipped in, the layer run after USER, the header's exception unsaid, recommended packages let in at free versions.
M6626, M6627, M6631, M6633 and M6634 (zlib1g's own layer, its way out, its doc) left with it."""
GLOR = "glorfindel/Dockerfile"
ANNA = "annatar/Dockerfile"
_I = "tests/unit/test_image_cves.py::"

_PINS = ("openssl=3.5.10-1~deb13u1 libssl3t64=3.5.10-1~deb13u1 openssl-provider-legacy=3.5.10-1~deb13u1 "
         "libc6=2.41-12+deb13u6 libc-bin=2.41-12+deb13u6 passwd=1:4.17.5-0+deb13u1 login.defs=1:4.17.5-0+deb13u1")
_RUN = ("RUN apt-get update && \\\n"
        f"    apt-get install -y --no-install-recommends {_PINS} && \\\n"
        "    rm -rf /var/lib/apt/lists/*\n")
_HEADER = ("# (scripts/image_cves.py) — no apt-get upgrade here: the image stays what its digest says, but for\n"
           "# the three exceptions written and dated below (OSSL1, LIBC2, SHD1), each package at its exact version.\n")

MUTANTS = [
    ("M6628", "a package of the exception installed at a free version: whatever the mirrors serve the day of the "
     "build (ZLIB1)", GLOR, f"--no-install-recommends {_PINS} && ",
     "--no-install-recommends " + _PINS.replace("openssl=3.5.10-1~deb13u1", "openssl", 1) + " && "),
    ("M6629", "an apt-get upgrade slipped into the exception: the image no longer what its digest says (ZLIB1)",
     ANNA, _RUN, _RUN.replace("RUN apt-get update && \\\n", "RUN apt-get update && apt-get upgrade -y && \\\n", 1)),
    ("M6630", "the exception run after USER: as the operator's UID, apt-get never installs it (ZLIB1)", GLOR,
     (_RUN, "USER app\n"), ("", "USER app\n" + _RUN)),
    ("M6632", "the header still says « no apt-get upgrade here », its exception unsaid (ZLIB1)", GLOR,
     _HEADER, "# (scripts/image_cves.py) — no apt-get upgrade here: the image stays what its digest says.\n"),
    ("M6635", "the exception lets apt-get bring its recommended packages, at whatever version the mirrors serve "
     "(ZLIB1)", GLOR, f"    apt-get install -y --no-install-recommends {_PINS} && ",
     f"    apt-get install -y {_PINS} && "),
]
TESTS = {
    "M6628": _I + "test_every_apt_get_install_names_each_package_at_an_exact_version " + _I
    + "test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version",
    "M6629": _I + "test_no_dockerfile_upgrades_its_packages_at_build " + _I
    + "test_every_apt_get_install_names_each_package_at_an_exact_version",
    "M6630": _I + "test_the_exception_is_the_first_layer_after_from_run_as_root_before_any_user",
    "M6632": _I + "test_the_header_says_the_exception_once",
    "M6635": _I + "test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version",
}
