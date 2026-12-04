"""INJ1 (#1586): Orodruin's identity for the lift set in one gesture — copied into host.env from the operator's
environment, a list that is no object ids refused, the one line added on an Imladris in place with every other
byte kept, printed lowercase from Orodruin's state. M9663–M9666, measured by tests/unit/test_glorfindel_host.py
and tests/unit/test_host_ssh.py."""
HOST_ENV = "infra/glorfindel-host/host_env.py"
MAKEFILE = "Makefile"
_H = "tests/unit/test_glorfindel_host.py"
_S = "tests/unit/test_host_ssh.py"

MUTANTS = [
    ("M9663", "Orodruin's identity for the lift no longer copied into host.env: the watch never proves an "
     "exercise, in silence (INJ1)", HOST_ENV,
     "          \"GLORFINDEL_INJECTOR_PRINCIPALS\",\n",
     ""),
    ("M9664", "one object id in the list is enough: an entry that is no object id goes to the watch (INJ1)",
     HOST_ENV,
     "    if entries and all(_GUID.fullmatch(e) for e in entries):\n",
     "    if entries and any(_GUID.fullmatch(e) for e in entries):\n"),
    ("M9665", "the line added on an Imladris in place drops the comments and blank lines of host.env: the "
     "file is no longer kept to the byte (INJ1)", HOST_ENV,
     "        if _key_of(line) != name:\n",
     "        if _key_of(line) != name and _key_of(line):\n"),
    ("M9666", "Orodruin's principal printed as the state gives it, never lowercased (INJ1)", MAKEFILE,
     "printf '%s' \"$$EREGION_ORO_PRINCIPAL\" | tr A-F a-f",
     "printf '%s' \"$$EREGION_ORO_PRINCIPAL\" | cat"),
]
TESTS = {
    "M9663": f"{_H}::test_orodruin_s_identity_for_the_lift_reaches_the_watch_alone",
    "M9664": f"{_H}::test_check_refuses_an_injector_list_that_is_no_object_ids_never_its_value",
    "M9665": f"{_H}::test_add_appends_the_one_line_and_keeps_every_other_byte",
    "M9666": f"{_S}::test_orodruin_s_principal_is_printed_lowercase_as_the_line_for_envrc",
}
