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

# Review of c177f6e9 (round 1): the file written beside host.env ignored by git and never through a link, a
# CRLF host.env kept to the byte. M9708–M9710.
MUTANTS += [
    ("M9708", "the file --add writes beside host.env not ignored by git: a SIGKILL before its rename leaves the "
     "whole host.env in the checkout of a public repository (INJ1, review)", ".gitignore",
     "infra/glorfindel-host/.host.env.add\n", ""),
    ("M9709", "a CRLF host.env read with newline translation: --add drops the `\\r` of every other line (INJ1, "
     "review)", HOST_ENV,
     "    lines = path.read_bytes().decode(\"utf-8\").splitlines(keepends=True)",
     "    lines = path.read_text(encoding=\"utf-8\").splitlines(keepends=True)"),
    ("M9710", "a file left beside host.env by an interrupted run, or planted as a link, no longer removed first: "
     "--add refuses forever, or writes host.env's secrets through the link (INJ1, review)", HOST_ENV,
     "    tmp.unlink(missing_ok=True)\n    fd = os.open(tmp,",
     "    fd = os.open(tmp,"),
]
TESTS.update({
    "M9708": f"{_H}::test_the_file_written_beside_host_env_is_ignored_by_git",
    "M9709": f"{_H}::test_add_keeps_a_crlf_file_to_the_byte",
    "M9710": f"{_H}::test_add_removes_a_leftover_and_never_writes_through_a_link",
})
