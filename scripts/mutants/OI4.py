"""OI4 (#586): an address of Orodruin or Imladris that does not read is said with its cause and its
gesture, read by one script (scripts/tf_ip.py); nothing reaches ssh, ssh-keyscan or scp without an
address, orodruin-start starts nothing without one; a release whose provider lock changed says the init
in its draft (scripts/release.py). M6051–M6056.

The form of a lot's file, as scripts/mutation_check.py loads it: MUTANTS, TESTS (its own ids),
optionally TESTS_ALSO and CONTROL; its paths as plain strings.
"""
MAKE = "Makefile"
TF_IP = "scripts/tf_ip.py"
RELEASE = "scripts/release.py"
T = "tests/unit/test_tf_ip.py::"
R = "tests/unit/test_release.py::"

NO_SSH = T + "test_no_ssh_leaves_without_an_address_and_the_cause_is_said"
AUDIT = T + "test_every_recipe_that_reaches_a_host_refuses_an_empty_address_first"

MUTANTS = [
    ("M6051", "orodruin-known's guard taken out: an empty ORO_IP reaches known_host.sh, which skips its check "
     "(exit 0), and the target goes on to ssh orodruin@ with no host (OI4)", MAKE,
     '@ip="$(ORO_IP)"; [ -n "$$ip" ] || { echo "✗ No Orodruin address (ORO_IP empty): nothing is sent." >&2; '
     'exit 1; }; \\\n',
     '@ip="$(ORO_IP)"; \\\n'),
    ("M6052", "the Imladris pin's guard taken out (HOST_KNOWN_CHECK): an empty HOST_IP skips the pin, and "
     "imladris-cd-check, imladris-known and every pinned ssh or scp go on with no host (OI4)", MAKE,
     '[ -n "$$ip" ] || { echo "✗ No Imladris address (HOST_IP empty): nothing is sent." >&2; exit 1; }; '
     'HOST_SSH_FINGERPRINT=',
     'HOST_SSH_FINGERPRINT='),
    ("M6053", "orodruin-start without its address prerequisite: the VM is started (and paid) for an address "
     "that does not read, and only then refused (OI4)", MAKE,
     "orodruin-start: orodruin-start-address\n", "orodruin-start:\n"),
    ("M6054", "any output of terraform with exit 0 taken for the address, IPv4 or not: a null, an IPv6 or a "
     "warning printed on stdout goes to ssh as the host (OI4)", TF_IP,
     "    if rc == 0 and is_ipv4(value):\n", "    if rc == 0 and value:\n"),
    ("M6055", "plugins missing no longer recognised: a station not initialised after a provider change gets "
     "terraform's raw line, never « make orodruin-init » (OI4)", TF_IP,
     "    if any(m in both for m in _INIT_MARKERS):\n        return NOT_INITIALISED\n", ""),
    ("M6056", "the provider locks never compared to the tag before: a release whose lock changed says no "
     "init in its draft, and a station learns it by an address that no longer reads (OI4)", RELEASE,
     "    if not previous:\n        return []\n    out = git(root, \"diff\"",
     "    if previous or not previous:\n        return []\n    out = git(root, \"diff\""),
]
TESTS = {
    "M6051": NO_SSH + " " + AUDIT,
    "M6052": NO_SSH + " " + AUDIT,
    "M6053": T + "test_orodruin_start_pays_nothing_for_nothing",
    "M6054": T + "test_an_answer_that_is_not_an_ipv4_is_said_as_such_never_empty",
    "M6055": T + "test_plugins_missing_say_the_init_of_this_station",
    "M6056": R + "test_a_provider_lock_changed_since_the_tag_before_ends_the_draft_s_notes_with_its_gesture",
}
