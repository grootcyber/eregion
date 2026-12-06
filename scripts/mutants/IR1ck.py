"""Lot IR1ck (#1507; docs/operations.md, « L'exécuteur d'identité sur Imladris »; docs/design/reponse-identite.md,
§9.3) — what the placing of identity on Imladris still let through after IR1ci: a listing that fails read as
identity stopped; a container started without reading what Compose created; a start that dies told as running;
a key with a second name; a watch recreated with a mount that shows identity's keys, or identity's runs showing
the reader's; a draw whose second key cannot be placed; destinations refused only after the keys are drawn; a
public part replaced, the other refused, the first never put back; a resource group's name identity never takes.
The review's second round (M9681–M9688): an old container judged instead of a new one; an exited identity's
last lines lost with it; a watch mount neither bind nor tmpfs unjudged; and the guards of the first round
that had none (--check's comment, `$` and subscription; the destinations' absolute path and real parent).

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids → the
test that catches it); paths as strings. Range M9629–M9638, M9681–M9688.
"""
IDENTITY_HOST = "infra/glorfindel-host/identity_host.sh"
CERTS_PY = "infra/glorfindel-host/identity_certs.py"
HOST_ENV = "infra/glorfindel-host/host_env.py"

# ── The tests that catch them (TOGETHER: test_identity_host.py) ──
_T = "tests/unit/test_identity_host.py"

MUTANTS = [
    ("M9629", "make imladris-identity-start reads a `docker compose ps` that failed as identity stopped — an "
     "instance still running through the probe, unseen (IR1ck)", IDENTITY_HOST,
     '  [ "$lrc" = 0 ] || die "docker compose ps failed after the stop (exit $lrc): identity not seen stopped, '
     'nothing started (IR1ck)."\n',
     ""),
    ("M9630", "make imladris-identity-start starts the container without reading it — another network, Docker's "
     "restart or a mount more, from an override, started unprobed (IR1ck)", IDENTITY_HOST,
     '  created_as_checked "$seen" "$cid" "${dirs[0]}" "${dirs[1]}" || { rm -f "$seen"; drop "its container is '
     'not the one checked"; }\n',
     '  true || { rm -f "$seen"; drop "its container is not the one checked"; }\n'),
    ("M9631", "an identity whose entry guard refused, or that failed, is told running — the operator reads a tick "
     "for an executor that never ran (IR1ck)", IDENTITY_HOST,
     '    if [ "$status" != running ]; then\n',          # IDS1: in the loop of looks that replaced the fixed delay
     "    if false; then\n"),
    ("M9632", "a key with a second name (a hard link) is accepted — the reader's key reachable through a path "
     "another mount shows (IR1ck)", IDENTITY_HOST,
     '    [ ! -f "$f" ] || [ "$(stat -c %h "$f")" = 1 ] || die "$f has another name (a hard link): nothing done '
     '(IR1ck)."\n',
     ""),
    ("M9633", "make imladris-identity-watch recreates the watch with a mount that shows identity's key directory "
     "(IR1ck)", IDENTITY_HOST,
     '    if src == key or src.startswith(key + "/") or key.startswith(src.rstrip("/") + "/"):\n',
     "    if False:\n"),
    ("M9634", "make imladris-identity-start mounts a runs directory that shows the reader's keys in identity "
     "(IR1ck) — defence in depth: this guard doubles below_home, which refuses any link under ~ (a mount made "
     "by root would be the only path past it), so the test catches it by its message", IDENTITY_HOST,
     '    if src == reader or src.startswith(reader + "/") or reader.startswith(src.rstrip("/") + "/"):\n',
     "    if False:\n"),
    ("M9635", "a rotation whose reader's key cannot be placed keeps identity's new key — the two halves of two "
     "draws, one public part never brought back (IR1ck)", IDENTITY_HOST,
     '      if [ -z "$new_i" ] || put_back "$new_i" "$pem_i"; then\n',
     "      if true; then\n"),
    ("M9636", "make imladris-identity-certs draws the keys before checking where their public parts go — a key "
     "rotated on Imladris, its public part refused on the workstation (IR1ck)", CERTS_PY,
     "        prepare(destinations(env, home))\n",
     "        pass\n"),
    ("M9637", "the reader's public part refused, identity's stays replaced — the workstation holds one new part "
     "and one old (IR1ck)", CERTS_PY,
     "                os.replace(old, first) if old else first.unlink()\n",
     "                pass\n"),
    ("M9638", "--check lets through a resource group's name identity never takes — identity passive, said only on "
     "Imladris (IR1ck)", HOST_ENV,
     '    if (group := env.get(IDENTITY_GROUP, "")) and not group_name(group):\n',
     "    if False:\n"),
    # ── The review's second round ──
    ("M9681", "make imladris-identity-start judges the container Compose kept — exited after the gesture's own "
     "stop or a restart of Imladris, refused: « make imladris-identity-start again » fails one time in two "
     "(IR1ck)", IDENTITY_HOST,
     '  docker compose --profile identity rm -f -s identity >/dev/null \\\n'
     '    || die "identity\'s old container could not be removed: nothing started — see docker compose ps."\n',
     ""),
    ("M9682", "an identity that exited after its start is removed with its logs — the operator never reads why "
     "its entry guard refused (IR1ck)", IDENTITY_HOST,
     '  docker logs --tail 50 "$1" >&2 || true\n',       # IDS1: last_lines, shared by both refusals
     ""),
    ("M9683", "make imladris-identity-watch lets a named volume through — its driver's device could be "
     "~/.eregion/identity, never read (IR1ck)", IDENTITY_HOST,
     '    if v.get("type") not in ("bind", "tmpfs"):\n',
     "    if False:\n"),
    ("M9684", "--check lets a value that is only a comment through — Compose gives « # … » to the container "
     "(IR1ck)", HOST_ENV,
     '    out = [f"{n} holds only a comment, which Compose takes as its value — leave it empty, the comment on '
     'its "\n           "own line" for n in names if env.get(n, "").lstrip().startswith("#")]\n',
     "    out = []\n"),
    ("M9685", "--check lets a `$` through — Compose replaces what follows it, identity reads another value "
     "(IR1ck)", HOST_ENV,
     '    out += [f"{n} holds a “$”: Compose would replace what follows it" for n in names if "$" in '
     'env.get(n, "")]\n',
     ""),
    ("M9686", "--check lets the test tenant's subscription equal AZURE_SUBSCRIPTION_ID — identity never "
     "receives it, its contract cannot compare (IR1ck)", HOST_ENV,
     "        if sub and sub == real_sub:\n",
     "        if False:\n"),
    ("M9687", "a relative destination is taken — written where make runs (IR1ck); doubled by the real-parent "
     "guard (a relative parent's real path is never itself), so the test catches it by its message", CERTS_PY,
     "        if not dest.is_absolute():\n",
     "        if False:\n"),
    ("M9688", "a destination reached through a link or `..` is taken — a public part written elsewhere than "
     "named (IR1ck)", CERTS_PY,
     "        if os.path.realpath(dest.parent) != str(dest.parent):\n",
     "        if False:\n"),
]

TESTS = {
    "M9629": f"{_T}::test_a_listing_that_fails_is_no_sight_of_identity_stopped",
    "M9630": f"{_T}::test_a_container_other_than_the_one_checked_is_removed_unprobed",
    "M9631": f"{_T}::test_a_container_that_dies_after_its_start_gets_no_tick",
    "M9632": f"{_T}::test_a_key_with_another_name_is_refused_everywhere",
    "M9633": f"{_T}::test_a_watch_mount_showing_identitys_key_is_never_recreated",
    "M9634": f"{_T}::test_a_runs_directory_showing_the_readers_keys_is_refused",
    "M9635": f"{_T}::test_a_rotation_whose_second_key_cannot_be_placed_keeps_both_old_keys",
    "M9636": f"{_T}::test_destinations_are_refused_before_anything_reaches_imladris",
    "M9637": f"{_T}::test_publish_puts_the_first_destination_back_when_the_second_fails",
    "M9638": f"{_T}::test_check_refuses_what_identity_would_not_take_even_switched_off",
    "M9681": f"{_T}::test_start_again_judges_a_new_container",
    "M9682": f"{_T}::test_a_container_that_dies_after_its_start_gets_no_tick",
    "M9683": f"{_T}::test_a_watch_mount_neither_bind_nor_tmpfs_is_never_recreated",
    "M9684": f"{_T}::test_check_refuses_what_identity_would_not_take_even_switched_off",
    "M9685": f"{_T}::test_check_refuses_what_identity_would_not_take_even_switched_off",
    "M9686": f"{_T}::test_check_refuses_the_real_subscription_as_the_test_tenants",
    "M9687": f"{_T}::test_destinations_are_refused_before_anything_reaches_imladris",
    "M9688": f"{_T}::test_destinations_are_refused_before_anything_reaches_imladris",
}
