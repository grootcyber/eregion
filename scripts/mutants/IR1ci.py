"""Lot IR1ci (#1495; docs/design/reponse-identite.md, §9.3 and §9.6; docs/operations.md, « L'exécuteur
d'identité sur Imladris ») — the place of the identity executor and of the watch's directory reader on
Imladris: identity under its own profile, on the network without the token point (the second lock), with no
other identifier (the third lock), each certificate mounted by its own container alone; the watch given the
reader's variables and the test tenant's never_target list; host_env.py --check holding identity's switch and
its variables together; make imladris-identity-certs bringing back the public parts only.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids → the
test that catches it); paths as strings. Range M9092–M9103, then M9138–M9147 (reviews 1 and 3).
"""
COMPOSE = "docker-compose.yml"
HOST_ENV = "infra/glorfindel-host/host_env.py"
MAKEFILE = "Makefile"
CERTS_PY = "infra/glorfindel-host/identity_certs.py"

# ── The tests that catch them (TOGETHER: test_identity_place.py) ──
_T = "tests/unit/test_identity_place.py"
_PROFILE = f"{_T}::test_identity_runs_under_its_own_profile_hardened_as_restore"
_NETWORK = f"{_T}::test_identity_joins_the_network_without_the_token_point_alone"
_NO_AZURE = f"{_T}::test_identity_holds_no_azure_nor_arm_variable_and_a_closed_environment"
_OWN_MOUNTS = f"{_T}::test_identity_mounts_its_own_and_nothing_of_another_service"
_CERT_MOUNTS = f"{_T}::test_each_certificate_is_mounted_by_its_own_container_alone"
_WATCH = f"{_T}::test_the_watch_gets_the_readers_variables_and_the_test_tenants_list"
_CHECK = f"{_T}::test_check_refuses_identity_that_would_not_read_its_environment"
_LEAK = f"{_T}::test_anything_beside_the_two_certificates_writes_nothing"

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
    ("M9103", "the workstation takes an answer that begins with the two certificates and goes on — bytes after "
     "them (a key, any data of Imladris) written beside or into a public part (IR1ci, review 3)", CERTS_PY,
     "    m = ANSWER.fullmatch(text)\n",
     "    m = ANSWER.match(text)\n"),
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

# ── The reviews' rounds 1 and 3 (be5f96ae, e83dfe40): M9138–M9147 ──
_P = "tests/unit/test_token_point.py"
_BOTH = f"{_T}::test_rotate_checks_both_places_before_changing_either"
_PROBE = f"{_T}::test_start_refuses_while_the_token_point_is_not_silent_from_its_network"
_KEPT = f"{_T}::test_a_second_run_keeps_the_keys_and_rotate_draws_new_ones"
_SILENT = f"{_P}::test_the_probe_tells_silent_reachable_and_error_apart"
_GUARD = f"{_P}::test_the_guard_never_runs_the_command_unless_silent"
_STOPPED = f"{_T}::test_start_refuses_when_identity_does_not_stop"
_SAME = f"{_T}::test_the_same_destination_twice_writes_nothing"
_RESOLVED = f"{_T}::test_start_checks_the_runs_compose_resolves_not_the_default"
_BLANKS = f"{_T}::test_check_refuses_identity_that_would_not_read_its_environment"
IDENTITY_HOST = "infra/glorfindel-host/identity_host.sh"
TOKEN_POINT = "glorfindel/token_point.py"

MUTANTS += [
    ("M9138", "ROTATE=1 no longer checks the reader's place before changing anything — the identity's key in "
     "service replaced, then the reader's refused: a certificate in service lost (IR1ci, review 3)", IDENTITY_HOST,
     '  slot_check "$READER_DIR" "$pem_r" "$mode"\n',
     ""),
    ("M9139", "make imladris-identity-start no longer refuses while the VM's token point is not silent from "
     "notoken — identity started before the host's DOCKER-USER rule (IR1cj), within reach of the watch's "
     "identity in the real tenant (IR1ci, review 1)", IDENTITY_HOST,
     '  [ "$rc" != 3 ] || drop "the VM\'s token point (169.254.169.254) answers from the network $NETWORK: the '
     "host's DOCKER-USER rule is not laid (IR1cj, #1502). identity would reach the watch's identity in the real "
     'tenant"\n  [ "$rc" = 0 ] || drop "the probe of the token point from $NETWORK gave no verdict of silence '
     '(exit $rc)"\n',
     ""),
    ("M9140", "a key kept is no longer put back to mode 0600 — one loosened by hand stays readable on Imladris "
     "(IR1ci, review 1)", IDENTITY_HOST,
     '    chmod 600 "$pem_i" "$pem_r"\n',
     ""),
    ("M9141", "the probe reads every error as the DROP rule's silence — an immediate local error (ENOBUFS, no "
     "route) lets identity start, the cut unproven (IR1ci, review 3)", TOKEN_POINT,
     "        except TimeoutError:\n",
     "        except OSError:\n"),
    ("M9142", "the entry guard runs the executor whatever the probe said — identity started by docker compose by "
     "hand, or brought back, reaches the token point (IR1ci, review 3)", TOKEN_POINT,
     '    if verdict != SILENT or argv[0] == "probe":\n',
     '    if argv[0] == "probe":\n'),
    ("M9143", "make imladris-identity-start no longer sees identity stopped before the probe — an instance "
     "still running through the probe, and after a refusal (IR1ci, review 3)", IDENTITY_HOST,
     '  [ -z "$listed" ] || die "identity still runs after its stop: nothing started — see docker compose ps."\n',
     ""),
    ("M9144", "Docker brings identity back by itself — a daemon or a host restarted before the host's rule is laid "
     "again starts it unprobed (IR1ci, review 3)", COMPOSE,
     '    restart: "no"\n    profiles: ["identity"]\n',
     '    restart: unless-stopped\n    profiles: ["identity"]\n'),
    ("M9145", "the workstation accepts one destination for both public parts — the reader's overwrites the "
     "identity's (IR1ci, review 3)", CERTS_PY,
     '    if os.path.realpath(ident) == os.path.realpath(reader) or (\n',
     "    if False and (\n"),
    ("M9146", "make imladris-identity-start checks the default runs/ instead of what Compose resolves — with "
     "EREGION_RUNS elsewhere, a link there is mounted read-write in identity (IR1ci, review 3)", IDENTITY_HOST,
     '  runs=$(resolved_runs "$cfg") || { rm -f "$cfg"; exit 1; }\n',
     '  runs=$(resolved_runs "$cfg" >/dev/null && printf \'%s\\n\' "$PWD/runs/identity" "$PWD/runs/console/identity")'
     ' || { rm -f "$cfg"; exit 1; }\n'),
    ("M9147", "--check reads identity's values stripped, not as Compose gives them — \" 1 \" passes, and "
     "identity never reads its switch on (IR1ci, review 3)", HOST_ENV,
     "    return value[1:-1] if quoted else value\n",
     "    return value[1:-1].strip() if quoted else value\n"),
]

TESTS |= {"M9138": _BOTH, "M9139": _PROBE, "M9140": _KEPT, "M9141": _SILENT, "M9142": _GUARD,
          "M9143": _STOPPED, "M9144": _PROFILE, "M9145": _SAME, "M9146": _RESOLVED, "M9147": _BLANKS}
