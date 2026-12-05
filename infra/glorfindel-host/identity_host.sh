#!/usr/bin/env bash
# IR1ci (#1495; docs/design/reponse-identite.md, §9.3 and §9.6, gestures 2 and 5): the identity executor and
# the watch's directory reader on Imladris. Run ON Imladris, as the VM's user — never root, no sudo —, sent
# from the workstation through the pinned SSH (make imladris-identity-certs, make imladris-identity-start:
# `bash -s -- <command>` on its standard input, as deploy.sh is). Nothing here reaches Azure, Entra ID or a
# model: the keys are drawn by openssl on the host, the executor started by docker compose.
#
#   certs [keep|rotate]   draw the two keys, each in its own directory, then print their PUBLIC parts only:
#                           identity  ~/.eregion/identity/identity.pem    (mounted by the identity container alone)
#                           reader    ~/.eregion/dir-reader/reader.pem    (mounted read-only by the watch alone)
#                         Both places are checked before anything changes (no link from ~ down, directories
#                         and files of this user, regular files). `keep` (the default) keeps a key already
#                         drawn, put back to 0600, and prints its certificate again; `rotate` draws two new
#                         keys, both, before either replaces its old one (the old one put back if the second
#                         cannot be placed) — the application then refuses the old certificate until the new
#                         public part is applied (make dir-tenant-plan, then make dir-tenant-apply).
#   start                 the identity executor under its compose profile, on its network without the VM's
#                         token point (docker-compose.yml, `notoken`). In order: one gesture at a time (a
#                         lock); a running identity stopped, and seen stopped (`docker compose ps` failing is
#                         no sight of it); the two key directories apart; the mounts as Compose resolves
#                         them (EREGION_RUNS included), under ~ with no link at any level, made as the
#                         operator; its key a regular file of this user, 0600; the image holding the
#                         executor; its old container removed, a new one created unstarted, then read by its
#                         id (created, on eregion-notoken alone, never restarted by Docker, its three mounts);
#                         the network's subnet read; the VM's token point probed from a throwaway container on
#                         that network (glorfindel/token_point.py: silent, or nothing starts), once the host's
#                         DOCKER-USER rule is seen laid (IR1cj, #1502: its proof, notoken.sh check); then that
#                         very container started by its id, and its ✓ said only once the executor has said
#                         it started (its start line, STARTED below: its entry guard and its own refusals
#                         passed, its contract read and armed), the container still running (IDS1, #1661) —
#                         exited before, or silent for START_WAIT seconds: its last 50 lines shown, then
#                         removed. Any refusal leaves identity stopped.
#   watch                 the watch recreated with its new environment (gesture 5): the two key directories
#                         apart, the watch's mounts as Compose resolves them (bind or tmpfs only; its reader's
#                         directory ~/.eregion/dir-reader, read-only; none showing ~/.eregion/identity,
#                         through a link or not); then `docker compose up -d --no-deps watch`, and its reader's variables read.
#   watch-check           those checks of the watch alone, from the current directory, nothing recreated: what
#                         deploy.sh runs before it brings the watch up (IR1cj, #1502), by hand or by the CD.
#
# What it prints on its standard output is read by the workstation: for `certs`, one section per key, a
# marker line `-----EREGION <name>-----` and that certificate, nothing else. Its messages go to stderr.
# A key never leaves: `openssl x509` prints a certificate only; the workstation parses the answer strictly and
# rewrites the certificates alone (infra/glorfindel-host/identity_certs.py) — what it can refuse, it refuses,
# but only this side's construction keeps a key from travelling.
set -euo pipefail
umask 077

# The certificate's life (dir-tenant reads its end from the certificate itself, IR1cc).
DAYS=90
EREGION_HOME="$HOME/.eregion"
IDENTITY_DIR="$EREGION_HOME/identity"
READER_DIR="$EREGION_HOME/dir-reader"
LOCK="$EREGION_HOME/.identity.lock"
SUBNET=172.30.251.0/24
NETWORK=eregion-notoken
# IR1cj (#1502): the host's rule, laid as root by eregion-notoken.service (infra/glorfindel-host/cd/notoken.sh,
# installed by make imladris-cd-install); `check` reads its proof. The tests point it at a fake, under their
# explicit flag EREGION_NOTOKEN_TEST=1 only: an EREGION_NOTOKEN_SH inherited from a shell is never run.
NOTOKEN=/usr/local/libexec/eregion-notoken.sh
[ "${EREGION_NOTOKEN_TEST:-}" != 1 ] || NOTOKEN="${EREGION_NOTOKEN_SH:-$NOTOKEN}"
# IDS1 (#1661): the line the executor prints on its standard output once it has started, at the start of a line
# (glorfindel/identity_executor.py, main): its entry guard passed (glorfindel/token_point.py, guard), then its own
# refusals (startup_refusal, a second probe), its contract read and armed (a passive contract exits) — before it
# loops. Its refusals go to stderr, « ✗ identity: … ». tests/unit/test_identity_host.py ties the two texts.
STARTED='identity: runs/console/identity → runs/identity (key '
# The seconds identity has to say it started (IDS1): a look at once, then one after each second slept —
# START_WAIT + 1 looks, START_WAIT pauses; its start line said, or it exited — else a refusal. It covers, in
# order: the two probes of the token point (the entry guard's, then startup_refusal's, each
# token_point.TIMEOUT_S = 3 s when the point is silent); the contract's reads in Graph, which the executor
# bounds itself (identity_contract.READ_BUDGET_S = 60 s: no read starts past it, each wait on the socket cut to
# what is left; spent, its contract is passive and it exits — an exit this loop sees); and a margin of 20 s for
# what that budget does not count: Python's start and imports (about 0.5 s), its two tokens from its certificate
# (Graph's, ARM's: azure.identity bounds neither), the one read of its Azure roles in ARM after Graph's (each
# wait on the socket 15 s at most, identity_arm.TIMEOUT_S). 2 × 3 + 60 + 20 = 86, kept so by
# tests/unit/test_identity_host.py (a TIMEOUT_S or a READ_BUDGET_S raised fails there). The looks themselves
# (docker logs, docker inspect) add to the seconds slept: the wait lasts a little longer, never shorter. Its
# cost: a silent executor is refused after 86 s, not 20 — and a redeployment (deploy.sh) waits as long, well
# under the CD's pass (TimeoutStartSec=45min). Still to measure at the bench (IR1e): a slower start is refused,
# the safe side, and this bound is raised.
START_WAIT=86

die() { echo "✗ $*" >&2; exit 1; }

# A path under ~, every component of it below ~ that exists no link: what docker mounts, or openssl writes,
# is then where it is named — never a link at runs/console, ~/.eregion or the last name.
below_home() {
  local p=$1 cur part
  local -a parts
  case "$p" in "$HOME"/*) ;; *) die "$p is not under $HOME: nothing done (IR1ci)." ;; esac
  IFS=/ read -r -a parts <<< "${p#"$HOME"/}"
  cur=$HOME
  for part in "${parts[@]}"; do
    case "$part" in ''|.|..) die "$p is not a plain path: nothing done (IR1ci)." ;; esac
    cur=$cur/$part
    [ ! -L "$cur" ] || die "$cur is a symbolic link: nothing done. Remove it by hand (IR1ci)."
  done
}

# ~/.eregion: under ~, no link, this user's; made when missing. Then the lock: one gesture at a time.
take_lock() {
  below_home "$EREGION_HOME"
  [ ! -e "$EREGION_HOME" ] || [ -d "$EREGION_HOME" ] || die "$EREGION_HOME is not a directory: nothing done (IR1ci)."
  mkdir -p "$EREGION_HOME"
  [ -O "$EREGION_HOME" ] || die "$EREGION_HOME is not owned by $(id -un): nothing done (IR1ci)."
  command -v flock >/dev/null 2>&1 || die "flock is not installed on Imladris: nothing done."
  [ ! -L "$LOCK" ] || die "$LOCK is a symbolic link: nothing done (IR1ci)."
  exec 9>"$LOCK"
  flock -n 9 || die "another gesture of identity runs on Imladris (the lock $LOCK): nothing done."
}

own_dir() {   # checked first by slot_check or below_home: made 0700 when missing
  local d=$1
  mkdir -p "$d"
  [ -d "$d" ] && [ ! -L "$d" ] || die "$d is not a directory: nothing done (IR1ci)."
  [ -O "$d" ] || die "$d is not owned by $(id -un) (made by Docker as root, before this gesture?): sudo chown -R \"\$(id -u):\$(id -g)\" $d, then retry (IR1ci)."
  chmod 700 "$d"
}

# The two key directories apart (IR1ck): each under ~ with no link at any level, never the same directory
# (a mount), each key file a single name (no hard link) — the watch mounts the reader's directory, never
# identity's key; identity mounts its own, never the reader's.
keys_apart() {
  local f
  below_home "$IDENTITY_DIR"
  below_home "$READER_DIR"
  if [ -e "$IDENTITY_DIR" ] && [ -e "$READER_DIR" ] && [ "$IDENTITY_DIR" -ef "$READER_DIR" ]; then
    die "$IDENTITY_DIR and $READER_DIR are one directory (a mount?): nothing done (IR1ck)."
  fi
  for f in "$IDENTITY_DIR/identity.pem" "$READER_DIR/reader.pem"; do
    [ ! -f "$f" ] || [ "$(stat -c %h "$f")" = 1 ] || die "$f has another name (a hard link): nothing done (IR1ck)."
  done
}

# A file of key and certificate that openssl reads both ways.
readable() { openssl x509 -in "$1" -noout 2>/dev/null && openssl pkey -in "$1" -noout 2>/dev/null; }

# Before anything changes: the directory under ~ with no link, a directory of this user if it is there; the
# key file, if there, a regular file of this user — and, kept, one openssl reads.
slot_check() {   # <directory> <file> <keep|rotate>
  local dir=$1 pem=$2 mode=$3
  below_home "$dir"
  if [ -e "$dir" ]; then
    [ -d "$dir" ] || die "$dir is not a directory: nothing drawn (IR1ci)."
    [ -O "$dir" ] || die "$dir is not owned by $(id -un) (made by Docker as root, before this gesture?): sudo chown -R \"\$(id -u):\$(id -g)\" $dir, then retry. Nothing drawn (IR1ci)."
  fi
  [ ! -L "$pem" ] || die "$pem is a symbolic link: nothing drawn (IR1ci)."
  if [ -e "$pem" ]; then
    [ -f "$pem" ] || die "$pem is not a regular file: nothing drawn (IR1ci)."
    [ -O "$pem" ] || die "$pem is not owned by $(id -un): nothing drawn (IR1ci)."
    [ "$mode" = rotate ] || readable "$pem" || die "$pem exists but openssl does not read a key and a certificate in it: nothing drawn. ROTATE=1 draws a new one (the application's certificate then changes)."
  fi
}

# A new key and certificate in a draft directory beside the old one; prints the draft's path.
draw_new() {   # <directory> <common name>
  local dir=$1 cn=$2 tmp
  tmp=$(mktemp -d "$dir/.draw.XXXXXX")
  if ! openssl req -x509 -newkey rsa:3072 -nodes -days "$DAYS" -subj "/CN=$cn" \
       -keyout "$tmp/key.pem" -out "$tmp/cert.pem" >/dev/null 2>&1; then
    rm -rf "$tmp"
    die "openssl could not draw the key for $cn: nothing changed."
  fi
  cat "$tmp/key.pem" "$tmp/cert.pem" > "$tmp/new.pem"
  rm -f "$tmp/key.pem" "$tmp/cert.pem"
  chmod 600 "$tmp/new.pem"
  readable "$tmp/new.pem" || { rm -rf "$tmp"; die "the key drawn for $cn does not read back: nothing changed."; }
  printf '%s\n' "$tmp"
}

# A place put back as it was: its old file, or no file at all.
put_back() {   # <draft directory> <key file>
  if [ -e "$1/prev.pem" ]; then mv -f "$1/prev.pem" "$2"; else rm -f -- "$2"; fi
}

certs() {
  local mode=${1:-keep} pem_i="$IDENTITY_DIR/identity.pem" pem_r="$READER_DIR/reader.pem" new_i new_r
  case "$mode" in keep|rotate) ;; *) die "certs: keep or rotate, not another word." ;; esac
  command -v openssl >/dev/null 2>&1 || die "openssl is not installed on Imladris: nothing drawn."
  take_lock
  # Both places, before anything changes.
  slot_check "$IDENTITY_DIR" "$pem_i" "$mode"
  slot_check "$READER_DIR" "$pem_r" "$mode"
  keys_apart
  own_dir "$IDENTITY_DIR"
  own_dir "$READER_DIR"
  if [ "$mode" = keep ] && [ -e "$pem_i" ] && [ -e "$pem_r" ]; then
    chmod 600 "$pem_i" "$pem_r"
    echo "  ✓ identity, reader: their keys are kept (mode 600)" >&2
  else
    # Keep what is there for a key not drawn yet, draw the others: both drafts made before any replaces.
    new_i="" new_r=""
    if [ "$mode" = rotate ] || [ ! -e "$pem_i" ]; then new_i=$(draw_new "$IDENTITY_DIR" eregion-identity); fi
    if [ "$mode" = rotate ] || [ ! -e "$pem_r" ]; then
      new_r=$(draw_new "$READER_DIR" eregion-dir-reader) || { [ -z "$new_i" ] || rm -rf "$new_i"; exit 1; }
    fi
    # identity's place as it was, kept aside (its old file, or none), before its new key takes it.
    if [ -n "$new_i" ] && [ -e "$pem_i" ] && ! cp -p "$pem_i" "$new_i/prev.pem"; then
      rm -rf "$new_i" "$new_r"
      die "identity's key could not be kept aside: nothing changed."
    fi
    if [ -n "$new_i" ] && ! mv -f "$new_i/new.pem" "$pem_i"; then
      rm -rf "$new_i" "$new_r"
      die "identity's new key could not be placed: nothing changed."
    fi
    if [ -n "$new_r" ] && ! mv -f "$new_r/new.pem" "$pem_r"; then
      rm -rf "$new_r"
      if [ -z "$new_i" ] || put_back "$new_i" "$pem_i"; then
        rm -rf "$new_i"
        die "the reader's new key could not be placed: identity's place is put back as it was (its old key, or none), nothing changed."
      fi
      die "the reader's new key could not be placed, and identity's place could not be put back: $pem_i holds a key drawn now (its old one, if any, in $new_i/prev.pem). Put it back by hand, or make imladris-identity-certs ROTATE=1 again (IR1ck)."
    fi
    [ -z "$new_i" ] || rm -rf "$new_i"
    [ -z "$new_r" ] || rm -rf "$new_r"
    chmod 600 -- "$pem_i" "$pem_r"
    echo "  ✓ new keys drawn on Imladris where there were none, or ROTATE=1 (mode 600, $DAYS days)" >&2
  fi
  echo "-----EREGION identity-----"
  openssl x509 -in "$pem_i" -outform PEM
  echo "-----EREGION reader-----"
  openssl x509 -in "$pem_r" -outform PEM
}

# The mounts of identity as Compose resolves them (its .env, EREGION_RUNS…): exactly its three, the key
# directory ~/.eregion/identity, two runs directories <root>/identity and <root>/console/identity, none in
# another; none showing the watch's reader directory, through a link or not (IR1ck); its network notoken
# alone, its restart "no", no AZURE_* nor ARM_* variable. Prints the two runs directories, one a line.
resolved_runs() {
  local cfg=$1
  python3 - "$cfg" "$IDENTITY_DIR" "$EREGION_HOME" "$READER_DIR" <<'PY'
import json, os, sys
cfg, key_dir, eregion, reader_dir = sys.argv[1:5]
def no(why):
    print(f"✗ identity as Compose resolves it: {why}: nothing started (IR1ci).", file=sys.stderr)
    sys.exit(1)
try:
    svc = json.load(open(cfg, encoding="utf-8"))["services"]["identity"]
except (OSError, ValueError, KeyError, TypeError):
    no("its configuration does not read")
vols = {v.get("target"): v for v in svc.get("volumes") or []}
want = {"/app/runs/console/identity": True, "/app/runs/identity": False, "/root/.eregion/identity": False}
if set(vols) != set(want):
    no("its mounts are not its three")
for target, ro in want.items():
    v = vols[target]
    if v.get("type") != "bind" or bool(v.get("read_only")) != ro or not os.path.isabs(v.get("source") or ""):
        no(f"{target} is not a bind mount of its own")
if vols["/root/.eregion/identity"]["source"] != key_dir:
    no("its key directory is not ~/.eregion/identity")
mine, console = vols["/app/runs/identity"]["source"], vols["/app/runs/console/identity"]["source"]
root = os.path.dirname(mine)
if os.path.basename(mine) != "identity" or console != os.path.join(root, "console", "identity"):
    no("its runs directories are not <runs>/identity and <runs>/console/identity")
for p in (mine, console):
    if p == eregion or p.startswith(eregion + "/"):
        no("a runs directory lies under ~/.eregion")
if set(svc.get("networks") or {}) != {"notoken"} or svc.get("network_mode"):
    no("its network is not notoken alone")
if str(svc.get("restart", "")) != "no":
    no("Docker would restart it by itself")
if [k for k in (svc.get("environment") or {}) if k.startswith(("AZURE_", "ARM_"))]:
    no("an AZURE_* or ARM_* variable reaches it")
reader = os.path.realpath(reader_dir)
for v in vols.values():
    src = os.path.realpath(v["source"])
    if src == reader or src.startswith(reader + "/") or reader.startswith(src.rstrip("/") + "/"):
        no(f"{v['source']} ({v['target']}) would show the watch's reader directory (IR1ck)")
print(mine)
print(console)
PY
}

# The container Compose created for identity, read by its id before anything starts it (IR1ck): created, not
# running; on eregion-notoken alone, as its network mode and as its only network (an override naming another
# network is refused, never probed elsewhere); never restarted by Docker; its bind mounts exactly its three.
created_as_checked() {   # <inspect json> <id> <runs dir> <console runs dir>
  python3 - "$1" "$2" "$NETWORK" "$IDENTITY_DIR" "$3" "$4" <<'PY'
import json, sys
path, cid, network, key_dir, mine, console = sys.argv[1:7]
def no(why):
    print(f"✗ identity's container, as Docker created it: {why} (IR1ck).", file=sys.stderr)
    sys.exit(1)
try:
    [c] = json.load(open(path, encoding="utf-8"))
    state, host = c["State"]["Status"], c["HostConfig"]
    nets = c["NetworkSettings"]["Networks"] or {}
except (OSError, ValueError, KeyError, TypeError):
    no("it does not read")
if not str(c.get("Id", "")).startswith(cid):
    no("it is not the container listed")
if state != "created":
    no(f"it is {state!r}, not created")
if host.get("NetworkMode") != network or set(nets) != {network}:
    no(f"its network is not {network} alone")
if (host.get("RestartPolicy") or {}).get("Name") not in ("no", ""):
    no("Docker would restart it by itself")
want = {(mine, "/app/runs/identity", True), (console, "/app/runs/console/identity", False),
        (key_dir, "/root/.eregion/identity", True)}
got = {(m.get("Source"), m.get("Destination"), bool(m.get("RW"))) for m in c.get("Mounts") or []}
if got != want or len(c.get("Mounts") or []) != 3:
    no("its mounts are not its three")
PY
}

start() {
  [ -f "$HOME/.eregion-host-ready" ] || die "Imladris is not ready (~/.eregion-host-ready missing): nothing started."
  cd "$HOME/eregion" || die "~/eregion is missing: nothing started."
  take_lock
  # A running identity stopped first, and seen stopped — a listing that fails is no sight of it (IR1ck).
  local listed lrc=0
  docker compose --profile identity stop identity >/dev/null \
    || die "identity could not be stopped: nothing started — see docker compose ps."
  listed=$(docker compose --profile identity ps -q --status running identity) || lrc=$?
  [ "$lrc" = 0 ] || die "docker compose ps failed after the stop (exit $lrc): identity not seen stopped, nothing started (IR1ck)."
  [ -z "$listed" ] || die "identity still runs after its stop: nothing started — see docker compose ps."
  # The two key directories apart: the watch's never identity's (IR1ck).
  keys_apart
  # Its mounts, as Compose will mount them.
  local cfg runs d
  local -a dirs
  cfg=$(mktemp)
  docker compose --profile identity config --format json identity > "$cfg" \
    || { rm -f "$cfg"; die "Compose does not render identity's configuration: nothing started."; }
  runs=$(resolved_runs "$cfg") || { rm -f "$cfg"; exit 1; }
  rm -f "$cfg"
  mapfile -t dirs <<< "$runs"
  [ "${#dirs[@]}" = 2 ] || die "identity's runs directories do not read: nothing started (IR1ci)."
  for d in "${dirs[@]}"; do below_home "$d"; done
  below_home "$IDENTITY_DIR"
  for d in "${dirs[@]}"; do mkdir -p "$d"; below_home "$d"; [ -d "$d" ] && [ -O "$d" ] || die "$d is not a directory of $(id -un): nothing started (IR1ci)."; done
  own_dir "$IDENTITY_DIR"
  local pem="$IDENTITY_DIR/identity.pem"
  [ -f "$pem" ] && [ ! -L "$pem" ] && [ -s "$pem" ] \
    || die "no key for identity ($pem, a regular file): make imladris-identity-certs first, then the apply of window B (docs/operations.md, “L'exécuteur d'identité sur Imladris”). Nothing started."
  [ -O "$pem" ] && [ "$(stat -c %a "$pem")" = 600 ] && readable "$pem" \
    || die "$pem is not a key and certificate of $(id -un), mode 600: make imladris-identity-certs again. Nothing started."
  # The image that runs here must hold the executor (IR1cf): otherwise its container would fail at its start.
  docker run --rm --network none --entrypoint python eregion-glorfindel \
    -c 'import importlib.util as u, sys; sys.exit(u.find_spec("glorfindel.identity_executor") is None or u.find_spec("glorfindel.token_point") is None)' \
    || die "the image running on Imladris holds no identity executor (IR1cf, in a release after it): nothing started."
  # Its container (and its network) created, not started; then that container, read by its id, as Docker
  # made it (IR1ck): the network probed below is the one it runs on. The old one removed first: Compose keeps
  # an unchanged container as it is (exited, after a stop or a restart of Imladris) — the one judged is
  # always new, made of the configuration read above, and created.
  docker compose --profile identity rm -f -s identity >/dev/null \
    || die "identity's old container could not be removed: nothing started — see docker compose ps."
  docker compose --profile identity up --no-start --no-deps identity \
    || drop "Compose could not create identity's container"
  local cid seen
  cid=$(docker compose --profile identity ps -a -q identity) || cid=""
  [[ "$cid" =~ ^[0-9a-f]{12,64}$ ]] || drop "Compose does not list one container for identity"
  seen=$(mktemp)
  docker inspect "$cid" > "$seen" || { rm -f "$seen"; drop "Docker does not read identity's container"; }
  created_as_checked "$seen" "$cid" "${dirs[0]}" "${dirs[1]}" || { rm -f "$seen"; drop "its container is not the one checked"; }
  rm -f "$seen"
  # The network's subnet, the one the host's rule names.
  [ "$(docker network inspect -f '{{range .IPAM.Config}}{{.Subnet}}{{end}}' "$NETWORK")" = "$SUBNET" ] \
    || drop "the network $NETWORK is not $SUBNET: the host's rule would not cover it"
  # IR1cj (#1502): the host's rule laid, by its proof (the root-owned copy of cd/notoken.sh, installed by make
  # imladris-cd-install) — then the probe, which alone says the point is silent from that network.
  [ -x "$NOTOKEN" ] || drop "the host's rule that cuts $NETWORK from the token point is not installed ($NOTOKEN): make imladris-cd-install (IR1cj)"
  "$NOTOKEN" check || drop "the host's rule that cuts $NETWORK from the token point is not seen laid (IR1cj)"
  # The token point, probed from a throwaway container on that network: 0 silent, 3 reachable, 4 an error.
  local rc=0
  docker run --rm --network "$NETWORK" --entrypoint python eregion-glorfindel -m glorfindel.token_point probe || rc=$?
  [ "$rc" != 3 ] || drop "the VM's token point (169.254.169.254) answers from the network $NETWORK: the host's DOCKER-USER rule is not laid (IR1cj, #1502). identity would reach the watch's identity in the real tenant"
  [ "$rc" = 0 ] || drop "the probe of the token point from $NETWORK gave no verdict of silence (exit $rc)"
  # That very container, started by its id: its own guard probes again at its entry (glorfindel/token_point.py),
  # then the executor's own refusals and its contract. A ✓ only once it has said it started (STARTED, on its
  # standard output) and still runs (IDS1, #1661) — never of a container that exited (IR1ck), never of one that
  # has said nothing yet. Exited, or silent for START_WAIT seconds: its last lines shown before it is removed
  # (they go with it), nothing else copied. Its logs read first, its state after: a ✓ says « the line was
  # written, and the container still ran after » — never a line read from a container that exited meanwhile.
  docker start "$cid" >/dev/null || drop "Docker could not start identity's container"
  local looks=0 logs status
  while :; do
    logs=$(docker logs "$cid" 2>/dev/null) || logs=""
    status=$(docker inspect -f '{{.State.Status}}' "$cid" 2>/dev/null) || status=""
    if [ "$status" != running ]; then
      last_lines "$cid"
      drop "identity started, then stopped (its entry guard refused, or it failed: its last lines above), and removed"
    fi
    [[ $'\n'"$logs" != *$'\n'"$STARTED"* ]] || break
    if [ "$looks" -ge "$START_WAIT" ]; then
      last_lines "$cid"
      drop "identity did not say it started within $START_WAIT s (its last lines above): stopped and removed (IDS1)"
    fi
    sleep 1
    looks=$((looks + 1))
  done
  echo "  ✓ identity runs on its network without the token point: it said it started, its contract read and armed — docker compose logs identity" >&2
}

# A container's last lines, on stderr, before it is removed (they go with it).
last_lines() {   # <container id>
  echo "  identity's last lines (docker logs --tail 50):" >&2
  docker logs --tail 50 "$1" >&2 || true
}

# A refusal once identity's container exists: removed, whatever state it reached; then the reason.
drop() {
  docker compose --profile identity rm -f -s identity >/dev/null 2>&1 || true
  die "$1: nothing started."
}

# The watch's mounts as Compose resolves them (IR1ck): bind or tmpfs only (a named volume's device is never
# read: refused); its reader's directory ~/.eregion/dir-reader, read-only; no bind mount whose real path is
# identity's key directory, above it or under it.
watch_apart() {   # <config json>
  python3 - "$1" "$READER_DIR" "$IDENTITY_DIR" <<'PY'
import json, os, sys
cfg, reader, key_dir = sys.argv[1:4]
def no(why):
    print(f"✗ the watch as Compose resolves it: {why}: not recreated (IR1ck).", file=sys.stderr)
    sys.exit(1)
try:
    svc = json.load(open(cfg, encoding="utf-8"))["services"]["watch"]
except (OSError, ValueError, KeyError, TypeError):
    no("its configuration does not read")
vols = svc.get("volumes") or []
for v in vols:
    if v.get("type") not in ("bind", "tmpfs"):
        no(f"{v.get('target')} is a {v.get('type')!r} mount, neither bind nor tmpfs: its source is not judged")
binds = [v for v in vols if v.get("type") == "bind"]
mine = [v for v in binds if v.get("target") == "/root/.eregion/dir-reader"]
if len(mine) != 1 or mine[0].get("source") != reader or not mine[0].get("read_only"):
    no("its reader's directory is not ~/.eregion/dir-reader, read-only")
key = os.path.realpath(key_dir)
for v in binds:
    src = os.path.realpath(v.get("source") or "/")
    if src == key or src.startswith(key + "/") or key.startswith(src.rstrip("/") + "/"):
        no(f"{v.get('target')} would show identity's key directory")
PY
}

# The watch's checks, before it is recreated, from the current directory (a checkout): the two key directories
# apart, the watch's mounts as Compose resolves them. IR1cj (#1502): also what deploy.sh runs before it brings
# the watch up — by hand or by the CD —, so the watch is never recreated without them.
watch_check() {
  keys_apart
  local cfg
  cfg=$(mktemp)
  docker compose config --format json watch > "$cfg" \
    || { rm -f "$cfg"; die "Compose does not render the watch's configuration: nothing recreated."; }
  watch_apart "$cfg" || { rm -f "$cfg"; exit 1; }
  rm -f "$cfg"
}

watch() {
  [ -f "$HOME/.eregion-host-ready" ] || die "Imladris is not ready (~/.eregion-host-ready missing): nothing recreated."
  cd "$HOME/eregion" || die "~/eregion is missing: nothing recreated."
  take_lock
  keys_apart
  own_dir "$READER_DIR"
  watch_check
  docker compose up -d --no-deps watch || die "the watch could not be recreated: see docker compose ps."
  # shellcheck disable=SC2016  # expanded in the watch's container, not here
  docker compose exec -T watch sh -c 'test -n "$EREGION_DIR_READER_CLIENT_ID" && test -n "$EREGION_DIR_TENANT_NEVER_TARGET"' \
    || die "the watch runs without its reader's client id or the test tenant's never_target list: host.env (gesture 5), make imladris-push, then this again."
  echo "  ✓ the watch recreated, its reader's directory apart from identity's key; its reader's variables set" >&2
}

case "${1:-}" in
  certs) certs "${2:-keep}" ;;
  start) start ;;
  watch) watch ;;
  watch-check) watch_check ;;
  *) die "identity_host.sh: certs [keep|rotate], start, watch or watch-check — not another word." ;;
esac
