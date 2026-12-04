#!/bin/bash
# notoken.sh — IR1cj (#1502; docs/design/reponse-identite.md, §9.3, the lock 2): the host rule that cuts the
# network `notoken` (docker-compose.yml: bridge eregion-notoken, 172.30.251.0/24, the identity executor's) from
# the VM's token point (IMDS, 169.254.169.254). Without it, a container there asks the VM's managed identity —
# the watch's, in the real tenant — for a token. The mechanism of Orodruin's sandbox (infra/orodruin/main.tf,
# 172.30.250.0/24), first in the chain here.
#
#   notoken.sh apply   as root (the unit eregion-notoken.service, at the host's start then every minute by its
#                      timer): the rule laid FIRST in DOCKER-USER — removed wherever else it stands, inserted at
#                      the top: a rule another hand put before it (an ACCEPT) never lets the token point answer —
#                      then checked, then the chain written to the proof, /run/eregion-notoken-rules (0644).
#                      Docker absent (no DOCKER-USER chain): exit 1, nothing written, the proof left to age.
#   notoken.sh check   as anyone (identity_host.sh start, before its probe; install.sh, after the install): the
#                      proof is a regular file of root, at most PROOF_MAX_AGE seconds old, and its first rule of
#                      DOCKER-USER is this one. Exit 0: laid; 1: not, said on stderr.
#
# Installed by `make imladris-cd-install` (cd/install.sh) as /usr/local/libexec/eregion-notoken.sh, root's,
# 0755: systemd runs that copy as root, never the one in ~/.eregion-cd, which the VM's user can write. Owned
# by .github/CODEOWNERS (/infra/glorfindel-host/cd/). tests/unit/test_host_notoken.py keeps it, against a fake
# iptables. The probe from the network itself (glorfindel/token_point.py) stays the proof that the point is
# silent: this file proves the rule is laid, never that nothing else opens the way.
set -euo pipefail

SUBNET=172.30.251.0/24
TOKEN_POINT=169.254.169.254/32
RULE=(-s "$SUBNET" -d "$TOKEN_POINT" -j DROP)
LINE="-A DOCKER-USER -s $SUBNET -d $TOKEN_POINT -j DROP"
PROOF="${EREGION_NOTOKEN_PROOF:-/run/eregion-notoken-rules}"
# The proof's owner: root. Both overrides are the tests' (tests/unit/test_host_notoken.py): `check` guards an
# omission, never the operator, who could unset the rule himself — the probe from the network stays the proof.
PROOF_OWNER="${EREGION_NOTOKEN_OWNER:-0}"
# The timer lays it every 60 s: a proof older than three passes is a rule no longer seen.
PROOF_MAX_AGE=180

die() { echo "✗ notoken.sh: $*" >&2; exit 1; }

# The first rule of DOCKER-USER, as iptables -S writes it (its first line declares the chain); read to the end.
first_rule() { awk '/^-A DOCKER-USER / && !seen { print; seen = 1 }'; }

apply() {
  [ "$(id -u)" = 0 ] || die "run as root (eregion-notoken.service): nothing laid."
  local rules
  rules=$(iptables -S DOCKER-USER 2>/dev/null) || die "no DOCKER-USER chain (Docker not started?): nothing laid."
  if [ "$(printf '%s\n' "$rules" | first_rule)" != "$LINE" ]; then
    while iptables -C DOCKER-USER "${RULE[@]}" 2>/dev/null; do
      iptables -D DOCKER-USER "${RULE[@]}"
    done
    iptables -I DOCKER-USER 1 "${RULE[@]}"
  fi
  rules=$(iptables -S DOCKER-USER)
  [ "$(printf '%s\n' "$rules" | first_rule)" = "$LINE" ] || die "the rule is not first in DOCKER-USER after it was laid."
  umask 022
  printf '%s\n' "$rules" > "$PROOF.tmp"
  chmod 0644 "$PROOF.tmp"
  mv -f "$PROOF.tmp" "$PROOF"
  echo "✓ $SUBNET cut from the token point (first rule of DOCKER-USER)"
}

check() {
  local now made
  [ -f "$PROOF" ] && [ ! -L "$PROOF" ] \
    || die "no proof of the rule ($PROOF): the host's rule is not laid — make imladris-cd-install (IR1cj)."
  [ "$(stat -c %u "$PROOF")" = "$PROOF_OWNER" ] || die "$PROOF is not root's: not the rule's proof."
  now=$(date +%s)
  made=$(stat -c %Y "$PROOF")
  [ $((now - made)) -le "$PROOF_MAX_AGE" ] \
    || die "the proof of the rule is $((now - made)) s old (more than $PROOF_MAX_AGE): its timer no longer lays it — systemctl status eregion-notoken.timer (IR1cj)."
  [ "$(first_rule < "$PROOF")" = "$LINE" ] \
    || die "the first rule of DOCKER-USER is not the cut of $SUBNET from the token point: identity would reach the watch's identity (IR1cj)."
}

case "${1:-}" in
  apply) apply ;;
  check) check ;;
  *) die "apply or check — not another word." ;;
esac
