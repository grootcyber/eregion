"""MIN084 (#1934): the check of the packages installed by the exception layer reads the layer from the Dockerfile,
before comparing it with the written instruction. M5168: a package slipped into the layer without an exception of
its own; the check of the packages installed fails first, and names it."""
ANNA = "annatar/Dockerfile"
_I = "tests/unit/test_image_cves.py::"

MUTANTS = [
    ("M5168", "a package slipped into the exception layer without a written and dated exception of its own (MIN084)",
     ANNA, " login.defs=1:4.17.5-0+deb13u1 && ", " login.defs=1:4.17.5-0+deb13u1 curl=8.14.1-2 && "),
]
TESTS = {
    "M5168": _I + "test_the_written_exceptions_are_the_only_packages_installed_and_the_earlier_ones_left",
}
