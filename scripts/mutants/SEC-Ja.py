"""Lot SEC-Ja (#1986, one part of #851; docs/operations.md, « Les plafonds des conteneurs » and « Le bac à sable
des unités du CD ») — the containers and the host's units, bounded: the watch without its memory ceiling; the
console without its process ceiling; the restore executor writing the injectors' heartbeat it should only read;
the CD's unit free to gain privileges again (a setuid binary, sudo); Imladris's restore executor started on an
injectors' directory docker makes root's.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids → the
test that catches it); paths as strings. Range M5378–M5382.
"""
COMPOSE = "docker-compose.yml"
CD_UNIT = "infra/glorfindel-host/cd/eregion-cd.service"
DEPLOY = "infra/glorfindel-host/deploy.sh"

_P = "tests/unit/test_profiles.py"
_C = "tests/unit/test_host_cd.py"

MUTANTS = [
    ("M5378", "the watch without its memory ceiling: a leak, or another container's, takes the host and the watch "
     "with it (SEC-Ja, V-28)", COMPOSE,
     "    mem_limit: 2g\n    pids_limit: 512\n",
     "    pids_limit: 512\n"),
    ("M5379", "the console without its process ceiling: a fork in a loop fills the host's process table, the "
     "watch's included (SEC-Ja, V-28)", COMPOSE,
     "« Les plafonds des conteneurs »).\n    mem_limit: 1g\n    pids_limit: 256\n",
     "« Les plafonds des conteneurs »).\n    mem_limit: 1g\n"),
    ("M5380", "the restore executor mounts the injectors' heartbeat writable: a second writer of what lets an "
     "injector act, beside the watch (SEC-Ja, V-01)", COMPOSE,
     "      - ${HOME}/.glorfindel/injectors:/root/.glorfindel/injectors:ro\n      # Sa clé",
     "      - ${HOME}/.glorfindel/injectors:/root/.glorfindel/injectors\n      # Sa clé"),
    ("M5381", "the CD's unit without NoNewPrivileges: a pass that runs a setuid binary (sudo) gains root again "
     "(SEC-Ja, V-29)", CD_UNIT,
     "NoNewPrivileges=yes\nCapabilityBoundingSet=\n",
     "CapabilityBoundingSet=\n"),
    ("M5382", "Imladris's restore executor started without the injectors' directory made first: docker makes it "
     "root's, and the watch can no longer write the injectors' heartbeat (SEC-Ja, V-01, review r1)", DEPLOY,
     '  mkdir -p "$HOME/.glorfindel/injectors"\n  [ -x "$NOTOKEN" ]',
     '  [ -x "$NOTOKEN" ]'),
]

TESTS = {
    "M5378": f"{_P}::test_each_container_has_its_ceilings",
    "M5379": f"{_P}::test_each_container_has_its_ceilings",
    "M5380": f"{_P}::test_what_a_service_does_not_write_is_read_only",
    "M5381": f"{_C}::test_the_cd_and_the_probe_run_in_their_sandbox",
    "M5382": f"{_P}::test_the_injectors_directory_is_made_before_the_restore_executor",
}
