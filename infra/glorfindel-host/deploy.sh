#!/bin/bash
# deploy.sh — on Glorfindel's VM (H0), in ~/eregion: deploy a named reference (M-3, #183).
#
#   make imladris-start REF=v0.3.1|<commit>      # verifies on the workstation, sends this script over ssh
#
#   deploy.sh REF COMMIT             fetch, check out COMMIT detached — the commit the workstation
#                                    verified for REF (SEC-C): REF resolving to another commit here
#                                    is refused —, build the image, start
#   deploy.sh --checkout-only REF [COMMIT]   fetch and check out, nothing built or started
#   deploy.sh --show                 the reference the running watch was built from
#   deploy.sh --build-only REF [TAG] build eregion-glorfindel:REF (or :TAG) from the current
#                                    directory, which must be checked out at REF (the CD's own
#                                    worktree, H1): the running image and the checkout of
#                                    ~/eregion are not touched
#   deploy.sh --activate REF         check out REF, make eregion-glorfindel:REF the running
#                                    image and restart the services — no build: the image must
#                                    be there (a candidate the CD built, or the one before:
#                                    the rollback, H1). No pruning: until the health is green,
#                                    the image to go back to must stay. A failed git fetch is
#                                    tolerated: the reference is resolved locally (the rollback
#                                    must not depend on the network)
#   deploy.sh --prune REF...         remove the old images, keeping REF... and the three newest
#                                    (the CD calls it once the health is green: the new and the
#                                    one before)
#
# REF is a tag or a commit, never a branch: a branch moves, and H0 ran whatever had just
# been merged into main. REF is required (SEC14, V-22): this path builds on H0 — the emergency
# path — so it builds only what the operator names, never « the latest tag » it found (a tag
# pushed by anyone with write access). And only what the workstation verified (SEC-C, audit of
# 06/11, V-29): `make imladris-start` reads REF's commit on origin/main there, proves the signature
# and the provenance of the image the CI published for that commit (scripts/published_image.py
# proven, the pinned cosign — as the CD does), then hands this script REF and that commit. Here,
# REF must resolve to that very commit, or nothing moves; the commit is checked out, never a name
# resolved here. The CD (H1) never builds here: it pulls the published image, signature and
# provenance verified. The image carries
# the reference (labels org.opencontainers.image.version / .revision) — `--show`, and so
# `make imladris-status`, read it back from the running container. Each image is also
# tagged by its reference, and the three newest are kept, with the one running and the one
# before it: going back is a retag, not a build.
#
# The script comes from the operator's checkout, not the VM's: deploying an old tag (one
# from before this script) works the same. The CD (H1) runs its own installed copy, and
# holds ~/.eregion-deploy.lock for its whole pass: a deployment by hand meanwhile is refused.
set -euo pipefail
shopt -s inherit_errexit   # a failure inside $(…) stops the script, not only the subshell

IMAGE="${EREGION_IMAGE:-eregion-glorfindel}"
LABEL_REF="org.opencontainers.image.version"
LABEL_REV="org.opencontainers.image.revision"
KEEP_IMAGES=3
# SEC-C (audit of 06/11, V-29): the repository's current name. The VM was cloned under the former one
# (variables.tf, eregion_repo: changed at the next rebuild only); origin is pointed here before every
# fetch, said when it changes. The CD passes its own (EREGION_REPO_URL); the tests, a local origin.
REPO_URL="${EREGION_REPO_URL:-https://github.com/grootcyber/eregion.git}"

die() { echo "✗ $*" >&2; exit 1; }

# Origin at the repository's current name, before any fetch — said once, when it changes.
point_origin() {
  local have
  have=$(git remote get-url origin 2>/dev/null || true)
  [ "$have" = "$REPO_URL" ] && return 0
  if [ -n "$have" ]; then
    git remote set-url origin "$REPO_URL" || die "git remote set-url failed: nothing deployed"
  else
    git remote add origin "$REPO_URL" || die "git remote add failed: nothing deployed"
  fi
  echo "  ↪ Imladris repository origin: ${have:-none} → $REPO_URL (SEC-C)" >&2
}

# One deployment at a time: the CD (H1) takes the lock for its pass and tells this script
# so (EREGION_DEPLOY_LOCKED=1); by hand, the lock is taken here, or refused.
lock() {
  [ -n "${EREGION_DEPLOY_LOCKED:-}" ] && return 0
  exec 9>"$HOME/.eregion-deploy.lock"
  flock -n 9 || die "a deployment is in progress (Imladris CD, H1): no changes made. Retry later or run make imladris-cd-status."
}

# The ref to deploy → "<ref> <full commit>", or die. A tag (refs/tags/REF) or a full commit id (40
# hexadecimal digits — SEC-G, audit of 13/11, V-38: a prefix names whichever commit of the VM's
# repository starts with it, one off every branch included). Anything else — a prefix, main,
# origin/main, HEAD, HEAD~1, a name that is both — is refused. With a second argument (--activate
# only: the revision label of the image already on the VM), a prefix of 7 to 39 digits is taken when
# that revision has 40 and starts with it, and the VM has its commit: an image deployed by hand under a
# prefix before SEC-G stays a way back. Nothing is resolved by the prefix: the image names its commit.
resolve() {
  local ref="$1" image_rev="${2:-}" commit
  case "$ref" in
    "" | -* | .* | *[!A-Za-z0-9._-]*) die "invalid reference: “$ref” (expected a tag or commit)" ;;
  esac
  if commit=$(git rev-parse -q --verify "refs/tags/$ref^{commit}" 2>/dev/null); then
    echo "$ref $commit"
    return
  fi
  if [[ "$ref" =~ ^[0-9a-f]{40}$ ]] \
      && commit=$(git rev-parse -q --verify "$ref^{commit}" 2>/dev/null) \
      && [ "$commit" = "$ref" ]; then
    echo "$ref $commit"
    return
  fi
  if git show-ref -q --verify "refs/heads/$ref" || git show-ref -q --verify "refs/remotes/origin/$ref"; then
    die "“$ref” is a branch and can move. Deploy a tag (v*) or a commit."
  fi
  if [ -n "$image_rev" ] && [[ "$ref" =~ ^[0-9a-f]{7,39}$ ]] && [[ "$image_rev" =~ ^[0-9a-f]{40}$ ]] \
      && [[ "$image_rev" == "$ref"* ]] && git cat-file -e "$image_rev^{commit}" 2>/dev/null; then
    echo "$ref $image_rev"
    return
  fi
  if [[ "$ref" =~ ^[0-9a-f]{1,39}$ ]]; then
    die "“$ref” is a commit prefix: use the full commit (40 characters) or a tag. A prefix can refer to a different commit (SEC-G)."
  fi
  die "“$ref” is not a known tag or commit after git fetch."
}

checkout() {
  local want="${1:-}" tolerant="${2:-}" expect="${3:-}" verified="${4:-}" pair dirty rules
  point_origin
  # The lock's descriptor (9) closed for the fetch alone (HDT1, #1654): git fetch leaves its automatic
  # maintenance running detached (gc --auto, maintenance --auto), which would inherit it and keep the lock
  # after this script has exited — the next deployment refused, « in progress », with none running. This
  # script still holds the lock throughout: only the child's copy is closed.
  if ! git fetch -q --tags --force origin 9>&-; then
    [ -n "$tolerant" ] || die "git fetch failed: nothing deployed"
    echo "⚠ git fetch failed: resolving the reference on the VM" >&2
  fi
  # V-22 (SEC14): named, or nothing moves — never « the latest tag ».
  [ -n "$want" ] || die "REF required: supply a tag or commit (make imladris-start REF=<tag-or-commit>). Nothing deployed"
  pair=$(resolve "$want" "$expect")
  # SEC-C: the commit the workstation verified, or nothing moves — never a name resolved here alone.
  if [ -n "$verified" ] && [ "${pair#* }" != "$verified" ]; then
    die "“$want” points to ${pair#* } on the VM, but the workstation verified $verified: nothing deployed (tag rewritten or different repository?)"
  fi
  # The image was built from one commit (H1): a tag rewritten since names another — its compose,
  # its rules, its catalogue beside the old image. The image's own commit is checked out
  # instead, said; refused if the VM does not have it.
  if [ -n "$expect" ] && [ "${pair#* }" != "$expect" ]; then
    git cat-file -e "$expect^{commit}" 2>/dev/null || die "“$want” now points to ${pair#* }. Its image was built from $expect, which is missing on the VM (tag rewritten): no changes made"
    echo "⚠ “$want” now points to ${pair#* } (tag rewritten): checking out its image commit, $expect" >&2
    pair="${pair% *} $expect"
  fi
  # A tracked file changed on the VM would ride along into the image: refused. The detection
  # rules too (P1): the containers no longer write them (mounted read-only) — approved rules
  # live in the client's layer, ~/.glorfindel/client_rules.yaml, which no checkout touches.
  # A rules file modified on the VM holds rules approved before P1: to migrate first, said
  # with what to do, before anything moves.
  dirty=$(git status --porcelain --untracked-files=no | awk '{print $NF}')
  rules=$(echo "$dirty" | grep '^glorfindel/rules/' || true)
  [ -z "$rules" ] || die "$(echo "$rules" | tr '\n' ' ')— modified on the VM (rules approved before P1): nothing deployed. Migrate them to the client layer (~/.glorfindel/client_rules.yaml): infra/glorfindel-host/README.md, “Migrer les règles approuvées vers la couche du client”. Never run git checkout -- glorfindel/rules: it discards those changes."
  [ -z "$dirty" ] || die "tracked files modified on the VM (nothing deployed): $(echo "$dirty" | tr '\n' ' ')"
  git -c advice.detachedHead=false checkout -q --detach "${pair#* }"
  echo "$pair"
}

# Build from the current directory, tagged by its reference (or by NAME); `latest` also makes
# it the image compose runs (the deployment by hand), never for the CD's candidate.
build() {
  local ref="$1" commit="$2" latest="${3:-}" name="${4:-$1}"
  local tags=(-t "$IMAGE:$name")
  [ -n "$latest" ] && tags+=(-t "$IMAGE")
  # The labels for `--show`; the build-args so the console can say what it runs (its header).
  docker build --build-arg UID="$(id -u)" --build-arg GID="$(id -g)" \
    --build-arg "EREGION_REF=$ref" --build-arg "EREGION_REVISION=$commit" \
    --label "$LABEL_REF=$ref" --label "$LABEL_REV=$commit" \
    -f glorfindel/Dockerfile "${tags[@]}" .
}

# IR1cj (#1502): the identity executor's script in this checkout (IR1ci), and whether it holds a command.
IDENTITY_HOST=infra/glorfindel-host/identity_host.sh
identity_has() { [ -f "$IDENTITY_HOST" ] && grep -q "^  $1) " "$IDENTITY_HOST"; }

# IR1cj: identity's container, running before the deployment — by its compose label, whatever this checkout's
# compose holds (a release from before IR1ci knows no identity). A listing that fails is said, never a sight:
# nothing is known of identity then — neither stopped nor started here, it may still run, on the image before.
identity_running() {
  docker ps -q --filter label=com.docker.compose.service=identity --filter status=running \
    || echo "⚠ identity's state is not known: docker ps failed before the deployment, and identity is neither stopped nor started here (it may still run, on the image before) — read it: docker ps --filter label=com.docker.compose.service=identity; then make imladris-identity-start (IR1cj)" >&2
}

# IR1cj: identity, if it ran before, started again on the image just made the running one — by its own gesture
# (identity_host.sh start: its mounts, its key, the host's rule, the probe, its container read by its id), never
# by compose alone. A refusal leaves it stopped (the safe side), said, and the deployment goes on: the watch's
# release never hangs on identity's. A checkout without that gesture (a release from before IR1ci) stops it.
# Every line of a refused gesture is marked « ⚠ (identity_host.sh start) »: the CD copies the « ⚠ » lines of a
# deployment that succeeds to its journal (eregion_cd.said_on_its_way); to #deploy, it says its own text for each
# of the three « ⚠ identity… » messages below, recognized word for word (keep them in step: IDENTITY_SAID).
identity_again() {
  local ran=$1 out rc=0
  [ -n "$ran" ] || return 0
  if identity_has start; then
    out=$(bash "$IDENTITY_HOST" start 2>&1) || rc=$?
    if [ "$rc" = 0 ]; then
      [ -z "$out" ] || printf '%s\n' "$out" >&2
    else
      [ -z "$out" ] || printf '%s\n' "$out" | sed 's/^/⚠ (identity_host.sh start) /' >&2
      echo "⚠ identity ran before the deployment and was not started again (its gesture refused, above): it stays stopped — make imladris-identity-start (IR1cj)" >&2
    fi
  else
    # shellcheck disable=SC2086  # container ids, one per word
    docker stop $ran >/dev/null || true
    echo "⚠ identity ran before the deployment; this release has no gesture to start it again: stopped (IR1cj)" >&2
  fi
}

# TOT1 (#685): the restore executor (compose profile `restore`, FS1g), on the network without the token point
# (`notoken`) — the host's rule seen laid first, by its proof (the root-owned copy of cd/notoken.sh, installed by
# make imladris-cd-install; IR1cj), as identity_host.sh reads it. Its own guard probes the token point again at its
# start and refuses it when the point answers (glorfindel/restore_executor.py, startup_refusal). The tests point
# the proof at a fake under their explicit flag only (EREGION_NOTOKEN_TEST=1).
NOTOKEN=/usr/local/libexec/eregion-notoken.sh
[ "${EREGION_NOTOKEN_TEST:-}" != 1 ] || NOTOKEN="${EREGION_NOTOKEN_SH:-$NOTOKEN}"

# Its container, running before the deployment — by its compose label. A listing that fails is said: nothing is
# known of it then, neither stopped nor started here.
restore_running() {
  docker ps -q --filter label=com.docker.compose.service=restore --filter status=running \
    || echo "⚠ restore's state is not known: docker ps failed before the deployment, and the restore executor is neither stopped nor started here — read it: docker ps --filter label=com.docker.compose.service=restore; then make imladris-restore-start (TOT1)" >&2
}

# Its flag (TOT1 r1, #685; TOT1b): on only where the last line that names it is `=1` in a form compose reads alike
# (measured with docker compose config: tests/unit/test_host_notoken.py) — a variable of this shell first (compose
# prefers it to .env, even empty); else, of the host's .env (host.env, make imladris-push), the last line that is
# no comment line (« # » after ASCII blanks, as compose skips it) and names it anywhere: its name, not inside a
# longer name, then `=` or `:` after anything but a letter of a name. Wider than compose, on the safe side: a name
# after a blank beyond ASCII, after `export`, after another variable's closing quote (`FOO="x" KEY=0`, which compose
# reads as setting it), or inside another's value or comment (`FOO=x KEY=0`, which it does not) is taken alike.
# That line is on only in a form compose and this reading take alike: `1`, `"1"` or `'1'`, blanks around, a
# comment after (« #» unquoted, « # » after the quotes), a CRLF end. Any other line that names it is off, whatever
# compose makes of it (`" 1"`, `1"`, `1#c`, a tab before « # », `KEY: 1`, `$X`, `FOO="x" KEY=1`, a character
# beyond ASCII in the value or before the name…): host_env.py --check refuses each before the push. Known limit,
# older than TOT1b: a line inside a value quoted over several lines is part of that value for compose, a line of its
# own here — a `KEY=1` there said on. --check refuses a quote left open at the start of the value of a `KEY="…` or
# `KEY='…` line; it does not see one opened by the form `KEY: "…`, or by a second assignment after a value already
# closed (`FOO="x" BAR="…`). There compose never sets the flag, and the executor, which requires « 1 », refuses to
# start: not a breach. Off, the executor is never started, and stopped when it runs: it refuses to start without
# « 1 », and `restart: unless-stopped` would loop.
RESTORE_ON="^[[:blank:]]*(export[[:blank:]]+)?EREGION_RESTORE_QUEUE[[:blank:]]*=[[:blank:]]*(1[[:blank:]]*( #.*)?|(\"1\"|'1')[[:blank:]]*(#.*)?)\$"
restore_flag() {
  local line
  if [ -n "${EREGION_RESTORE_QUEUE+set}" ]; then [ "$EREGION_RESTORE_QUEUE" = 1 ]; return; fi
  [ -f .env ] || return 1
  # No such line (each grep empty under pipefail): off, never an exit of the script.
  line=$(LC_ALL=C grep -vE '^[[:space:]]*#' .env \
    | LC_ALL=C grep -E '(^|[^A-Za-z0-9_])EREGION_RESTORE_QUEUE[^A-Za-z0-9_]*[=:]' | tail -n 1) || return 1
  printf '%s\n' "${line%$'\r'}" | LC_ALL=C grep -qE "$RESTORE_ON"
}

# Stopped by compose: 1 when compose failed, said.
restore_stop() {
  docker compose --profile restore stop restore >/dev/null 2>&1 && return 0
  echo "⚠ restore: compose did not stop the restore executor — read it: docker ps --filter label=com.docker.compose.service=restore (TOT1)" >&2
  return 1
}

# Started (make imladris-restore-start, or again after a deployment): its flag on, its key's directory made 0700 as
# the operator (left to docker, root's: no key drawn), the host's rule seen laid, then compose — 1 on a refusal,
# said; 2 when its flag is off: stopped, said.
restore_up() {
  grep -q '^  restore:' docker-compose.yml || { echo "⚠ restore: this release holds no restore executor (FS1g): nothing started (TOT1)" >&2; return 1; }
  restore_flag || { restore_stop; echo "⚠ restore: EREGION_RESTORE_QUEUE is not 1 in ~/eregion/.env (host.env, then make imladris-push): the restore executor is stopped, not started (TOT1, off by default)" >&2; return 2; }
  mkdir -p -m 700 "$HOME/.eregion/restore-executor" runs/restore
  # SEC-Ja: the injectors' heartbeat, which it mounts read-only — made as the operator (left to docker, it
  # would be root's, and the watch could no longer write its heartbeat there).
  mkdir -p "$HOME/.glorfindel/injectors"
  [ -x "$NOTOKEN" ] || { echo "⚠ restore: the host's rule that cuts eregion-notoken from the token point is not installed ($NOTOKEN): make imladris-cd-install, then make imladris-restore-start (TOT1, IR1cj)" >&2; return 1; }
  "$NOTOKEN" check || { echo "⚠ restore: the host's rule that cuts eregion-notoken from the token point is not seen laid: the restore executor is not started — make imladris-restore-start once it is (TOT1, IR1cj)" >&2; return 1; }
  docker compose --profile restore up -d --no-deps restore || { echo "⚠ restore: compose did not start the restore executor (above) — make imladris-restore-start (TOT1)" >&2; return 1; }
}

# The restore executor, if it ran before, started again on the image just made the running one — never left on
# the image before. A refusal stops it (the safe side), said, and the deployment goes on. Its flag off, it is
# stopped whether it ran or not (a container looping on its refusal is not "running"), never started (TOT1 r1);
# compose failing to stop it while it ran, stopped by its container's id, as when its start is refused (TOT1b).
restore_again() {
  local ran=$1
  if ! restore_flag; then
    grep -q '^  restore:' docker-compose.yml 2>/dev/null || return 0
    if restore_stop; then
      [ -z "$ran" ] || echo "⚠ restore ran before the deployment, but EREGION_RESTORE_QUEUE is not 1 in ~/eregion/.env: it is stopped, not started again (TOT1)" >&2
      return 0
    fi
    [ -n "$ran" ] || return 0
    # shellcheck disable=SC2086  # container ids, one per word
    docker stop $ran >/dev/null 2>&1 || true
    echo "⚠ restore ran before the deployment, but EREGION_RESTORE_QUEUE is not 1 in ~/eregion/.env: compose did not stop it (above), docker stop was sent to its container — it stays stopped, not started again (TOT1b)" >&2
    return 0
  fi
  [ -n "$ran" ] || return 0
  restore_up && return 0
  # shellcheck disable=SC2086  # container ids, one per word
  docker stop $ran >/dev/null 2>&1 || true
  echo "⚠ restore ran before the deployment and was not started again (above): it stays stopped (TOT1)" >&2
}

start() {
  # IR1cj (#1502): the watch is recreated below with its checks (identity_host.sh watch-check: the two key
  # directories apart, its mounts as Compose resolves them — the reader's ~/.eregion/dir-reader read-only, none
  # showing identity's key), before anything stops; a release from before IR1cj holds no such command.
  if identity_has watch-check; then
    bash "$IDENTITY_HOST" watch-check || die "the watch's mounts are not the ones checked: nothing started (IR1ck, IR1cj)"
  fi
  local identity_ran restore_ran
  identity_ran=$(identity_running)
  restore_ran=$(restore_running)
  # Created as the operator before compose mounts them: left to docker, they would be root's,
  # and the console could not write its requests (DG-b), nor the watch its index (IA0).
  mkdir -p "$HOME/.eregion/analysis" "$HOME/.eregion/console/requests"
  # SEC-A1b: the injectors' heartbeat directory, which the console and the bot mount
  # read-only inside ~/.glorfindel — made here, as the operator (left to docker, it would be root's,
  # and the watch could no longer write its heartbeat there).
  mkdir -p "$HOME/.glorfindel/injectors"
  # SEC19 (N-03): the watch's key, drawn at its first start in a directory only the watch mounts —
  # made here, 0700, as the operator (left to docker, it would be root's: no key, beats unsigned).
  mkdir -p -m 700 "$HOME/.eregion/watch-key"
  # FS1b (#563): the bot's key of the action queue, and the watch's register of it — each in a
  # directory only its service mounts, made here, 0700, as the operator (left to docker, root's:
  # the bot could not draw its key, the watch could not keep its register). MEM2 (#1027): the
  # memory by keys too, the watch's alone (glorfindel/memory_keys.py).
  mkdir -p -m 700 "$HOME/.eregion/bot" "$HOME/.eregion/watch-queue" "$HOME/.eregion/watch-memory"
  # IR1cj (review of IR1ci): the watch's directory reader's key directory, the watch's mount alone (read-only),
  # where make imladris-identity-certs draws its key — made here, 0700, as the operator (left to docker, root's:
  # the key could not be drawn there). Root's already: said, never a stop — the watch reads no key there yet.
  mkdir -p -m 700 "$HOME/.eregion/dir-reader"
  [ -O "$HOME/.eregion/dir-reader" ] || echo "⚠ ~/.eregion/dir-reader is not owned by $(id -un) (created by Docker as root?): the reader's key cannot be drawn there — sudo chown -R \"\$(id -u):\$(id -g)\" ~/.eregion/dir-reader (IR1cj)" >&2
  # MEM2b (#1161): made by docker for its mount (a CD installed before MEM2), the memory's directory is
  # root's, and mkdir leaves it so — the memory by keys could not open there. Said, never a stop: the
  # watch falls back on the memory by distance and says it on a card (glorfindel/memory.py).
  [ -O "$HOME/.eregion/watch-memory" ] || echo "⚠ ~/.eregion/watch-memory is not owned by $(id -un) (created by Docker as root?): keyed memory will not open there. The watch will fall back to distance-based matching — make fix-state-ownership (or sudo chown -R \"\$(id -u):\$(id -g)\" ~/.eregion/watch-memory), then retry (MEM2b)" >&2
  # SEC18 (N-05): runs/ has one directory per writer, each service mounts its own (compose). The
  # former layout (files flat in runs/) is moved to its writers' directories here, on the host —
  # no service mounts the whole of runs/ — and those directories made as the operator. Nothing is
  # deleted; what is not told without ambiguity is left and said. A reference from before SEC18
  # has no runs_layout: its compose mounts runs/ whole, nothing to move.
  # A writer's directory that is a link (or a file) is never mounted: docker would resolve it on the
  # host. The services are stopped first when the former layout holds something to move.
  if [ -f eregion_core/runs_layout.py ]; then
    local d
    # IR1cj: runs/identity too, the identity executor's (IR1ci) — never a link docker would resolve.
    for d in runs/glorfindel runs/console runs/annatar runs/gothmog runs/orodruin runs/verdicts runs/bot runs/restore \
             runs/identity; do
      { [ ! -L "$d" ] && { [ ! -e "$d" ] || [ -d "$d" ]; }; } \
        || die "$d is not a directory (a symlink?): nothing started. Remove it manually (SEC18)"
    done
    if python3 -m eregion_core.runs_layout pending runs; then
      docker compose --profile bot stop watch war-room bot || true
    fi
    python3 -m eregion_core.runs_layout migrate runs || die "runs/: SEC18 migration failed. Nothing started (docs/operations.md, “runs/ : un répertoire par écrivain — le redéploiement coordonné”)"
    # FS1b: the watch's receipts of the action queue, the one subdirectory the bot mounts.
    [ ! -L runs/glorfindel/queue ] || die "runs/glorfindel/queue is a symlink: nothing started (FS1b)"
    # SEC2b: the client's network the watch reads, the bot's other read-only subdirectory.
    [ ! -L runs/glorfindel/network ] || die "runs/glorfindel/network is a symlink: nothing started (SEC2b)"
    # CFG5: the configuration's state (its history, what the watch applies), the bot's third one.
    [ ! -L runs/glorfindel/config ] || die "runs/glorfindel/config is a link: nothing is started (CFG5)"
    mkdir -p runs/glorfindel/queue runs/glorfindel/network runs/glorfindel/config
    # TOT1c: the console's and the bot's restore requests, which the watch and the console mask with an empty
    # tmpfs (docker-compose.yml) — made as the operator before compose: on a read-only mount, docker could not
    # make the point to mask, and the watch would not start. The migration above makes them too, from the
    # release's tree (runs_layout.MASKED): the CD's installed copy of this script, older, still gets them.
    for d in runs/console/restore runs/bot/restore; do
      [ ! -L "$d" ] || die "$d is a link: nothing started (TOT1c)"
    done
    mkdir -p runs/console/restore runs/bot/restore
    # Made by docker for the bot's mount (a CD installed before SEC2b): root's — the watch could never
    # write the client's network there, and every block outside the Internet would stay refused.
    [ -w runs/glorfindel/network ] || die "runs/glorfindel/network is not writable (created by Docker as root?): sudo chown -R \"\$(id -u):\$(id -g)\" runs/glorfindel/network, then retry (SEC2b)"
  fi
  docker compose --profile bot up -d watch war-room bot
  identity_again "$identity_ran"
  restore_again "$restore_ran"
}

# The three newest images by reference stay, and every one named (the running one, the one
# before): going back is a retag. Older ones go, then the dangling layers.
prune() {
  local n=0 tag k kept
  while read -r tag; do
    [ -z "$tag" ] || [ "$tag" = "latest" ] || [ "$tag" = "<none>" ] && continue
    n=$((n + 1))
    kept=""
    for k in "$@"; do [ "$tag" = "$k" ] && kept=1; done
    [ -n "$kept" ] && continue
    [ "$n" -le "$KEEP_IMAGES" ] && continue
    docker image rm "$IMAGE:$tag" >/dev/null 2>&1 || true
  done < <(docker image ls "$IMAGE" --format '{{.CreatedAt}}\t{{.Tag}}' | sort -r | cut -f2)
  docker image prune -f >/dev/null
}

running_ref() {
  docker inspect -f "{{index .Config.Labels \"$LABEL_REF\"}}" eregion-watch 2>/dev/null || true
}

show() {
  local ref rev head notes="" mark="✓"
  ref=$(docker inspect -f "{{index .Config.Labels \"$LABEL_REF\"}}" eregion-watch 2>/dev/null || true)
  rev=$(docker inspect -f "{{index .Config.Labels \"$LABEL_REV\"}}" eregion-watch 2>/dev/null || true)
  head=$(git rev-parse HEAD 2>/dev/null || true)
  if [ -z "$ref" ] || [ "$ref" = "<no value>" ]; then
    echo "  ⚠ deployed reference: unknown (image has no reference) — checkout ${head:0:12}"
    return 0
  fi
  if [ "$rev" != "$head" ]; then
    mark="⚠"; notes=" — checkout is at a different commit (${head:0:12}): redeploy"
  fi
  if git symbolic-ref -q HEAD >/dev/null; then
    mark="⚠"; notes="$notes — checkout is on a branch"
  fi
  echo "  $mark deployed reference: $ref (${rev:0:12})$notes"
}

case "${1:-}" in
  --show)
    show ;;
  --checkout-only)
    lock
    [ -z "${3:-}" ] || [[ "${3:-}" =~ ^[0-9a-f]{40}$ ]] || die "invalid verified commit: “${3:-}” (expected 40 hexadecimal digits)"
    checkout "${2:-}" "" "" "${3:-}" ;;
  --build-only)
    [ -n "${2:-}" ] || die "--build-only REF: reference missing"
    name="${3:-$2}"
    case "$name" in -* | .* | *[!A-Za-z0-9._-]*) die "invalid image name: “$name”" ;; esac
    pair=$(resolve "$2")
    [ "$(git rev-parse HEAD)" = "${pair#* }" ] || die "checkout is not at the commit for “$2”: nothing built"
    build "${pair% *}" "${pair#* }" "" "$name"
    echo "✓ built: $IMAGE:$name (${pair#* }) — nothing activated" ;;
  --activate)
    [ -n "${2:-}" ] || die "--activate REF: reference missing"
    lock
    docker image inspect "$IMAGE:$2" >/dev/null 2>&1 || die "image $IMAGE:$2 is missing on the VM: no changes made"
    rev=$(docker image inspect -f "{{index .Config.Labels \"$LABEL_REV\"}}" "$IMAGE:$2" 2>/dev/null || true)
    [ "$rev" = "<no value>" ] && rev=""
    pair=$(checkout "$2" tolerant "$rev")
    docker tag "$IMAGE:${pair% *}" "$IMAGE"
    start
    echo "✓ activated: ${pair% *} (${pair#* })" ;;
  --restore-start)
    # TOT1 (#685): make imladris-restore-start — the restore executor alone, on the image that runs.
    lock
    rc=0
    restore_up || rc=$?
    if [ "$rc" = 2 ]; then
      echo "✓ the restore executor is stopped: its flag is off (EREGION_RESTORE_QUEUE not 1 in ~/eregion/.env) — the watch, the console and the bot read the flag once recreated (TOT1)"
      exit 0
    fi
    [ "$rc" = 0 ] || die "the restore executor is not started (above)"
    echo "✓ the restore executor runs on the network without the token point — docker compose logs restore: its key, the line to pin (EREGION_RESTORE_KEY), its second factor" ;;
  --prune)
    shift
    lock
    prune "$@"
    echo "✓ images retained: the three newest and $*" ;;
  *)
    lock
    # SEC-C: REF and the commit the workstation verified (make imladris-start), never REF alone.
    [ -n "${1:-}" ] || die "REF required: supply a tag or commit (make imladris-start REF=<tag-or-commit>). Nothing deployed"
    [[ "${2:-}" =~ ^[0-9a-f]{40}$ ]] || die "verified commit missing: this command deploys images whose signatures the workstation verified (make imladris-start REF=${1:-}). Nothing deployed"
    pair=$(checkout "${1:-}" "" "" "$2")
    before=$(running_ref)                  # the containers have not moved yet
    commit="${pair#* }"
    build "${pair% *}" "$commit" latest
    start
    prune "${pair% *}" "$before"
    echo "✓ deployed: ${pair% *} (${commit:0:12})" ;;
esac
