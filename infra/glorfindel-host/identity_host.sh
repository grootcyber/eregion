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
#                         `keep` (the default) keeps a key already drawn and prints its certificate again;
#                         `rotate` draws new ones (the application then refuses the old certificate until the
#                         new public part is applied: make dir-tenant-plan, then make dir-tenant-apply).
#   start                 the identity executor under its compose profile, on its network without the VM's
#                         token point (docker-compose.yml, `notoken`): its directories made as the operator
#                         first; refused without its key, when the image running here holds no executor, or
#                         when the VM's token point (169.254.169.254) answers from that network — the host's
#                         DOCKER-USER rule not laid yet (IR1cj, #1502): its container is created, the point
#                         probed from a throwaway container on the same network, and removed if it answers.
#
# What it prints on its standard output is read by the workstation: for `certs`, one section per key, a
# marker line `-----EREGION <name>-----` and that certificate, nothing else. Its messages go to stderr.
# A key never leaves: `openssl x509` prints a certificate only, and the workstation refuses a private key.
set -euo pipefail
umask 077

# The certificate's life (dir-tenant reads its end from the certificate itself, IR1cc).
DAYS=90
IDENTITY_DIR="$HOME/.eregion/identity"
READER_DIR="$HOME/.eregion/dir-reader"

die() { echo "✗ $*" >&2; exit 1; }

# A directory of ours: never a link (docker would mount where it points), never a file, owned by this user
# (made by docker as root, the container could not read it). Made 0700 when missing.
own_dir() {
  local d=$1
  [ ! -L "$d" ] || die "$d is a symbolic link: nothing drawn nor started. Remove it by hand (IR1ci)."
  [ ! -e "$d" ] || [ -d "$d" ] || die "$d is not a directory: nothing drawn nor started. Remove it by hand (IR1ci)."
  mkdir -p "$d"
  [ -O "$d" ] || die "$d is not owned by $(id -un) (made by Docker as root, before this gesture?): sudo chown -R \"\$(id -u):\$(id -g)\" $d, then retry (IR1ci)."
  chmod 700 "$d"
}

# A file of key and certificate that openssl reads both ways.
readable() { openssl x509 -in "$1" -noout 2>/dev/null && openssl pkey -in "$1" -noout 2>/dev/null; }

draw() {   # <name> <directory> <file> <common name> <keep|rotate>
  local name=$1 dir=$2 file=$3 cn=$4 mode=$5 pem tmp
  own_dir "$dir"
  pem="$dir/$file"
  [ ! -L "$pem" ] || die "$pem is a symbolic link: nothing drawn (IR1ci)."
  if [ "$mode" = keep ] && [ -e "$pem" ]; then
    readable "$pem" || die "$pem exists but openssl does not read a key and a certificate in it: nothing drawn. ROTATE=1 draws a new one (the application's certificate then changes)."
    chmod 600 "$pem"
    echo "  ✓ $name: its key is kept ($pem, mode 600)" >&2
  else
    tmp=$(mktemp -d "$dir/.draw.XXXXXX")
    if ! openssl req -x509 -newkey rsa:3072 -nodes -days "$DAYS" -subj "/CN=$cn" \
         -keyout "$tmp/key.pem" -out "$tmp/cert.pem" >/dev/null 2>&1; then
      rm -rf "$tmp"
      die "$name: openssl could not draw the key: nothing changed."
    fi
    cat "$tmp/key.pem" "$tmp/cert.pem" > "$tmp/$file"
    chmod 600 "$tmp/$file"
    mv -f "$tmp/$file" "$pem"
    rm -rf "$tmp"
    echo "  ✓ $name: a new key drawn on Imladris ($pem, mode 600, $DAYS days)" >&2
  fi
  echo "-----EREGION $name-----"
  openssl x509 -in "$pem" -outform PEM
}

certs() {
  local mode=${1:-keep}
  case "$mode" in keep|rotate) ;; *) die "certs: keep or rotate, not “$mode”." ;; esac
  command -v openssl >/dev/null 2>&1 || die "openssl is not installed on Imladris: nothing drawn."
  draw identity "$IDENTITY_DIR" identity.pem eregion-identity "$mode"
  draw reader "$READER_DIR" reader.pem eregion-dir-reader "$mode"
}

start() {
  [ -f "$HOME/.eregion-host-ready" ] || die "Imladris is not ready (~/.eregion-host-ready missing): nothing started."
  cd "$HOME/eregion" || die "~/eregion is missing: nothing started."
  local d
  # Its receipts (runs/identity), and the console's requests it reads (runs/console/identity): never a link.
  for d in runs/identity runs/console/identity; do
    [ ! -L "$d" ] && { [ ! -e "$d" ] || [ -d "$d" ]; } || die "$d is not a directory (a link?): nothing started (IR1ci)."
  done
  mkdir -p runs/identity runs/console/identity
  own_dir "$IDENTITY_DIR"
  [ -s "$IDENTITY_DIR/identity.pem" ] || die "no key for identity ($IDENTITY_DIR/identity.pem): make imladris-identity-certs first, then the apply of window B (docs/operations.md, “L'exécuteur d'identité sur Imladris”). Nothing started."
  # The image that runs here must hold the executor (IR1cf): otherwise its container would restart forever.
  docker run --rm --network none --entrypoint python eregion-glorfindel \
    -c 'import importlib.util as u, sys; sys.exit(u.find_spec("glorfindel.identity_executor") is None)' \
    || die "the image running on Imladris holds no identity executor (IR1cf, in a release after it): nothing started."
  # The network without the token point, made by compose with identity's container, not started; then the
  # VM's token point probed from a throwaway container on it: 3 if it answers (the DOCKER-USER rule missing,
  # IR1cj), 0 if not. Anything but 0 removes the container made and refuses — the probe that could not run too.
  docker compose --profile identity up --no-start --no-deps identity
  local rc=0
  docker run --rm --network eregion-notoken --entrypoint python eregion-glorfindel -c '
import socket, sys
s = socket.socket()
s.settimeout(3)
try:
    s.connect(("169.254.169.254", 80))
except OSError:
    sys.exit(0)
sys.exit(3)' || rc=$?
  if [ "$rc" != 0 ]; then
    docker compose --profile identity rm -f -s identity >/dev/null 2>&1 || true
    [ "$rc" != 3 ] || die "the VM's token point (169.254.169.254) answers from the network eregion-notoken: the host's DOCKER-USER rule is not laid (IR1cj, #1502). identity would reach the watch's identity in the real tenant: nothing started."
    die "the probe of the token point could not run from eregion-notoken (exit $rc): nothing started."
  fi
  docker compose --profile identity up -d --no-deps identity
  echo "  ✓ identity started on its network without the token point; it reads its contract, then arms or stays passive: docker compose logs identity" >&2
}

case "${1:-}" in
  certs) certs "${2:-keep}" ;;
  start) start ;;
  *) die "identity_host.sh: certs [keep|rotate], or start — not “${1:-}”." ;;
esac
