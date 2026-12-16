"""OSSL1 (#1784): openssl, libssl3t64 and openssl-provider-legacy installed at their exact fixed version in both
images, the first written and dated exception to « no apt-get upgrade » since the base moved to Debian 13.8 (whose
fixes made ZLIB1's and LIBC1's layers leave). Since LIBC2 (#1918), its packages share the one exception layer with
libc6 and libc-bin, and since SHD1 (#2019) with passwd and login.defs. M1853–M1857: the layer dropped from one
Dockerfile, a package left to apt-get's choice, another exact version, the way out (when to remove them) lost,
LIBC1's layer kept beside it."""
GLOR = "glorfindel/Dockerfile"
ANNA = "annatar/Dockerfile"
_I = "tests/unit/test_image_cves.py::"

_V = "3.5.10-1~deb13u1"
_PINS = f"openssl={_V} libssl3t64={_V} openssl-provider-legacy={_V}"
_LIBC2 = "libc6=2.41-12+deb13u6 libc-bin=2.41-12+deb13u6"
_SHD1 = "passwd=1:4.17.5-0+deb13u1 login.defs=1:4.17.5-0+deb13u1"
_RUN = ("RUN apt-get update && \\\n"
        f"    apt-get install -y --no-install-recommends {_PINS} {_LIBC2} {_SHD1} && \\\n"
        "    rm -rf /var/lib/apt/lists/*\n")
_REMOVE = ("# Remove these three packages from the layer as soon as the base digest carries openssl, libssl3t64 and\n"
           "# openssl-provider-legacy 3.5.10-1~deb13u1 or newer: in the very PR of Dependabot's bump that brings it\n")
_LIBC1 = ("RUN apt-get update && \\\n"
          "    apt-get install -y --no-install-recommends libc6=2.41-12+deb13u5 libc-bin=2.41-12+deb13u5 && \\\n"
          "    rm -rf /var/lib/apt/lists/*\n")

MUTANTS = [
    ("M1853", "the injectors' image no longer installs the fixed openssl: the seven CVEs back in it alone (OSSL1)",
     ANNA, _RUN, ""),
    ("M1854", "openssl-provider-legacy left out of the layer: it stays at the base's vulnerable version (OSSL1)",
     GLOR, f" openssl-provider-legacy={_V} libc6=", " libc6="),
    ("M1855", "the layer installs the three packages at another exact version than the one decided (OSSL1)", ANNA,
     f"--no-install-recommends {_PINS} ", "--no-install-recommends " + _PINS.replace(_V, "3.5.9-1~deb13u1") + " "),
    ("M1856", "the exception's way out lost: nobody says when to remove the pin, it stays forever (OSSL1)", GLOR,
     _REMOVE, ""),
    ("M1857", "LIBC1's layer kept beside OSSL1's: a pin on what the base already carries, chased at every bump "
     "(OSSL1)", ANNA, _RUN, _RUN + _LIBC1),
]
TESTS = {
    "M1853": _I + "test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version",
    "M1854": _I + "test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version",
    "M1855": _I + "test_both_dockerfiles_carry_the_same_exception_byte_for_byte_with_the_exact_version",
    "M1856": _I + "test_the_exception_says_its_reason_its_date_and_when_to_remove_it",
    "M1857": _I + "test_the_written_exceptions_are_the_only_packages_installed_and_the_earlier_ones_left",
}
