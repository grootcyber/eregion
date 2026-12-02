"""Lot IR1ci (#1495; docs/design/reponse-identite.md, §9.3 and §9.6; docs/operations.md, « L'exécuteur
d'identité sur Imladris ») — the place of the identity executor and of the watch's directory reader on
Imladris: identity under its own profile, on the network without the token point (the second lock), with no
other identifier (the third lock), each certificate mounted by its own container alone; the watch given the
reader's variables and the test tenant's never_target list; host_env.py --check holding identity's switch and
its variables together; make imladris-identity-certs bringing back the public parts only.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids → the
test that catches it); paths as strings. Range M9092–M9103, then M9138–M9140 (review 1).
"""
COMPOSE = "docker-compose.yml"
HOST_ENV = "infra/glorfindel-host/host_env.py"
MAKEFILE = "Makefile"

# ── The tests that catch them (TOGETHER: test_identity_place.py) ──
_T = "tests/unit/test_identity_place.py"
_PROFILE = f"{_T}::test_identity_runs_under_its_own_profile_hardened_as_restore"
_NETWORK = f"{_T}::test_identity_joins_the_network_without_the_token_point_alone"
_NO_AZURE = f"{_T}::test_identity_holds_no_azure_nor_arm_variable_and_a_closed_environment"
_OWN_MOUNTS = f"{_T}::test_identity_mounts_its_own_and_nothing_of_another_service"
_CERT_MOUNTS = f"{_T}::test_each_certificate_is_mounted_by_its_own_container_alone"
_WATCH = f"{_T}::test_the_watch_gets_the_readers_variables_and_the_test_tenants_list"
_CHECK = f"{_T}::test_check_refuses_identity_that_would_not_read_its_environment"
_LEAK = f"{_T}::test_a_private_key_coming_back_writes_nothing"

MUTANTS = [
    # ── docker-compose.yml: the identity executor's place ──
    ("M9092", "identity loses its profile — it starts with every `docker compose up`, the watch's and the "
     "console's, on a workstation as on Imladris (IR1ci)", COMPOSE,
     '    profiles: ["identity"]\n',
     ""),
    ("M9093", "identity on the default network — the network the VM's token point answers: a token of the "
     "watch's identity in the real tenant within its reach (IR1ci, the second lock)", COMPOSE,
     "    networks: [notoken]\n",
     ""),
    ("M9094", "the network without the token point on Orodruin's sandbox subnet — the host's rule for it "
     "would never match identity's bridge (IR1ci, the second lock)", COMPOSE,
     "        - subnet: 172.30.251.0/24\n",
     "        - subnet: 172.30.250.0/24\n"),
    ("M9095", "identity merges x-env — the real tenant's subscription and workspace (AZURE_*) reach the "
     "executor of the test tenant (IR1ci, the third lock)", COMPOSE,
     '    environment:\n      EREGION_IDENTITY_QUEUE: "${EREGION_IDENTITY_QUEUE:-}"\n',
     '    environment:\n      <<: *env\n      EREGION_IDENTITY_QUEUE: "${EREGION_IDENTITY_QUEUE:-}"\n'),
    ("M9096", "identity given AZURE_TENANT_ID — DefaultAzureCredential's chain would find a tenant to try, "
     "beside its own certificate (IR1ci, the third lock)", COMPOSE,
     '      EREGION_IDENTITY_EXECUTOR_CLIENT_ID: "${EREGION_IDENTITY_EXECUTOR_CLIENT_ID:-}"\n',
     '      EREGION_IDENTITY_EXECUTOR_CLIENT_ID: "${EREGION_IDENTITY_EXECUTOR_CLIENT_ID:-}"\n'
     '      AZURE_TENANT_ID: "${EREGION_IDENTITY_TENANT_ID:-}"\n'),
    ("M9097", "identity mounts ~/.glorfindel — the watch's state, cards and escalations, writable by the "
     "executor of another tenant (IR1ci)", COMPOSE,
     "      - ${HOME}/.eregion/identity:/root/.eregion/identity\n",
     "      - ${HOME}/.eregion/identity:/root/.eregion/identity\n      - ${HOME}/.glorfindel:/root/.glorfindel\n"),
    ("M9098", "the console mounts identity's key directory — a console taken holds the certificate that "
     "writes the test tenant (IR1ci, the bridge 1)", COMPOSE,
     "      - ${HOME}/.eregion/console:/root/.eregion/console\n",
     "      - ${HOME}/.eregion/console:/root/.eregion/console\n      - ${HOME}/.eregion/identity:/root/.eregion/identity:ro\n"),
    ("M9099", "the reader's certificate mounted read-write in the watch — the watch could replace the key it "
     "reads the test tenant with (IR1ci, the bridge 2)", COMPOSE,
     "      - ${HOME}/.eregion/dir-reader:/root/.eregion/dir-reader:ro\n",
     "      - ${HOME}/.eregion/dir-reader:/root/.eregion/dir-reader\n"),
    ("M9100", "the watch never receives the test tenant's never_target list — every identity of the test "
     "tenant refused, each step of a plan a human's, unsaid on Imladris (IR1ca, IR1ci)", COMPOSE,
     "      EREGION_DIR_TENANT_NEVER_TARGET: ${EREGION_DIR_TENANT_NEVER_TARGET:-}\n",
     ""),
    # ── infra/glorfindel-host/host_env.py: --check, identity's switch and its variables ──
    ("M9101", "--check compares the two tenants as written — the same tenant in two cases passes the push, "
     "identity then passive on Imladris, unsaid before (IR1ci)", HOST_ENV,
     '        tenant, real = (env.get(n, "").lower() for n in IDENTITY_IDS[:2])\n',
     '        tenant, real = (env.get(n, "") for n in IDENTITY_IDS[:2])\n'),
    ("M9102", "--check never holds identity's environment — a switch it does not read, an id that is no "
     "GUID, an empty variable, pushed unsaid (IR1ci)", HOST_ENV,
     "    if lacking:\n        raise SystemExit(f\"{dst}: the identity executor would not read",
     "    if False:\n        raise SystemExit(f\"{dst}: the identity executor would not read"),
    # ── Makefile: imladris-identity-certs brings back the public parts only ──
    ("M9103", "imladris-identity-certs writes what came back with a private key — a key of the test tenant "
     "copied to the workstation (IR1ci)", MAKEFILE,
     "\t! printf '%s\\n' \"$$sect\" | grep -q 'PRIVATE KEY' \\\n",
     "\ttrue \\\n"),
]

TESTS = {
    "M9092": _PROFILE,
    "M9093": _NETWORK,
    "M9094": _NETWORK,
    "M9095": _NO_AZURE,
    "M9096": _NO_AZURE,
    "M9097": _OWN_MOUNTS,
    "M9098": _CERT_MOUNTS,
    "M9099": _CERT_MOUNTS,
    "M9100": _WATCH,
    "M9101": _CHECK,
    "M9102": _CHECK,
    "M9103": _LEAK,
}

# ── The review's round 1 (be5f96ae): M9138–M9140 ──
_BOTH = f"{_T}::test_the_two_public_parts_are_checked_before_either_is_written"
_PROBE = f"{_T}::test_start_refuses_while_the_token_point_answers_from_its_network"
_KEPT = f"{_T}::test_a_second_run_keeps_the_keys_and_rotate_draws_new_ones"
IDENTITY_HOST = "infra/glorfindel-host/identity_host.sh"

MUTANTS += [
    ("M9138", "imladris-identity-certs writes the identity's public part before checking the reader's — a "
     "reader's key that came back leaves one file written, half a gesture (IR1ci, review 1)", MAKEFILE,
     "\t $(call IDENTITY_CERT_CHECK,reader,$(READER_CERT_OUT)); \\\n"
     "\t $(call IDENTITY_CERT_WRITE,identity,$(IDENTITY_CERT_OUT)); \\\n",
     "\t $(call IDENTITY_CERT_WRITE,identity,$(IDENTITY_CERT_OUT)); \\\n"
     "\t $(call IDENTITY_CERT_CHECK,reader,$(READER_CERT_OUT)); \\\n"),
    ("M9139", "make imladris-identity-start no longer refuses while the VM's token point answers from notoken — "
     "identity started before the host's DOCKER-USER rule (IR1cj), within reach of the watch's identity in "
     "the real tenant (IR1ci, review 1)", IDENTITY_HOST,
     '  if [ "$rc" != 0 ]; then\n',
     "  if false; then\n"),
    ("M9140", "a key kept is no longer put back to mode 0600 — one loosened by hand stays readable on Imladris "
     "(IR1ci, review 1)", IDENTITY_HOST,
     '    chmod 600 "$pem"\n',
     ""),
]

TESTS |= {"M9138": _BOTH, "M9139": _PROBE, "M9140": _KEPT}
