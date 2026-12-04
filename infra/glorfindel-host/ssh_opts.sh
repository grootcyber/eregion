#!/usr/bin/env bash
# ssh_opts.sh — the SSH options toward Imladris (V-32, SEC7, SEC-C), owned by .github/CODEOWNERS
# (CDI2, #922; Jonathan's decision of 19/11).
#
#   bash infra/glorfindel-host/ssh_opts.sh print <known_hosts> [<key>]
#   bash infra/glorfindel-host/ssh_opts.sh check <address> <user> <options>
#
# print: what the Makefile's HOST_SSH_OPTS holds — Imladris's key pinned, nothing accepted at first
#   contact: no configuration file read (-F none: neither ~/.ssh/config nor /etc/ssh/ssh_config — no
#   ProxyCommand, KnownHostsCommand or Match slipped in; IR1cj, #1502), StrictHostKeyChecking=yes on the
#   dedicated known_hosts alone (the one known_host.sh writes from HOST_SSH_FINGERPRINT), no global
#   known_hosts (GlobalKnownHostsFile=/dev/null: ssh reads /etc/ssh/ssh_known_hosts beside it otherwise), no
#   key learned from the host (UpdateHostKeys=no), ed25519, then the maintainer's key and IdentitiesOnly
#   when HOST_SSH_KEY is set (the trailing blank without a key kept). Every target toward Imladris, the
#   tunnel and identity's gestures included, takes these. Exit 1, nothing printed, for a path that is not
#   one (the Makefile then stops: $(error)).
# check: what an owned script runs before any gesture toward Imladris (install_from_workstation.sh,
#   sudo_from_workstation.sh), so as never to believe the Makefile, which is not owned:
#   - the address, an IPv4 address; the user, a Unix user name — « user@address » is ssh's last word
#     before the command, and a user « -oProxyCommand=… » would arrive as an option (review of CDI1);
#   - the options, the form print gives, word for word: ssh keeps the first value of an option, so a
#     check for « =yes » somewhere let « -o StrictHostKeyChecking=no » before it through (review of
#     CDI1), and so would any other option added (-F, ProxyCommand, ProxyJump, KnownHostsCommand…);
#   - the known_hosts they name: a regular file (never /dev/null), not empty, not the account's own or
#     the system's (~/.ssh/known_hosts, /etc/ssh/ssh_known_hosts: keys accepted elsewhere, for other
#     hosts), and holding a key for this address — the one imladris-known checked by its fingerprint;
#     IR1cj (point 6 of IR1ck, #1507): holding that key alone — no marker line (@cert-authority,
#     @revoked), every key in it of one fingerprint, HOST_SSH_FINGERPRINT's when the caller has it: ssh
#     takes any key its file names for the host.
#   Exit 0: go on; 1: refused, said on stderr, nothing ran.
# What it holds: a drift of the options, seen here. Not a hostile Makefile: it may not call this
# script, nor the owned scripts that call it (docs/design/modele-de-menace.md, §7).
# tests/unit/test_host_ssh_owned.py keeps it, against a fake ssh.
set -u
set -f          # the options are split on blanks, never globbed: as the Makefile split them

# A path: never an option, never ssh's %-tokens; letters, digits and -_./~@+ (ASCII, whatever the locale).
plain_path() { case "$1" in '' | -* | *[!-[:alnum:]_./~@+]*) return 1 ;; esac; }

case "${1:-}" in
  print)
    known=${2:-}
    key=${3:-}
    plain_path "$known" || { echo "✗ ssh_opts.sh: HOST_KNOWN_HOSTS “$known” is not a valid path. Nothing is sent to Imladris" >&2; exit 1; }
    [ -z "$key" ] || plain_path "$key" || { echo "✗ ssh_opts.sh: HOST_SSH_KEY “$key” is not a valid path. Nothing is sent to Imladris" >&2; exit 1; }
    printf '%s\n' "-F none -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$known -o GlobalKnownHostsFile=/dev/null -o UpdateHostKeys=no -o HostKeyAlgorithms=ssh-ed25519 ${key:+-i $key -o IdentitiesOnly=yes}"
    exit 0 ;;
  check) ;;
  *) echo "✗ ssh_opts.sh: expected print or check, got “${1:-}”" >&2; exit 1 ;;
esac

HOST_IP=${2:-}
HOST_USER=${3:-}
SSH_OPTS=${4:-}
ip_re='^[[:digit:]]{1,3}(\.[[:digit:]]{1,3}){3}$'
user_re='^[abcdefghijklmnopqrstuvwxyz_][abcdefghijklmnopqrstuvwxyz0123456789_-]*$'
[[ $HOST_IP =~ $ip_re ]] || { echo "✗ HOST_IP is not an IPv4 address. Nothing is sent to Imladris" >&2; exit 1; }
[[ $HOST_USER =~ $user_re ]] || { echo "✗ HOST_USER is not a Unix username. Nothing is sent to Imladris" >&2; exit 1; }

# The form print gives, word for word:
#   -F none -o StrictHostKeyChecking=yes -o UserKnownHostsFile=<path> -o GlobalKnownHostsFile=/dev/null
#   -o UpdateHostKeys=no -o HostKeyAlgorithms=ssh-ed25519 [-i <path> -o IdentitiesOnly=yes]
pinned_form() {
  # shellcheck disable=SC2086
  set -- $SSH_OPTS
  [ "$#" -eq 12 ] || [ "$#" -eq 16 ] || return 1
  [ "$1 $2" = "-F none" ] || return 1
  [ "$3 $4" = "-o StrictHostKeyChecking=yes" ] || return 1
  [ "$5" = -o ] && case "$6" in UserKnownHostsFile=*) plain_path "${6#UserKnownHostsFile=}" ;; *) false ;; esac || return 1
  [ "$7 $8" = "-o GlobalKnownHostsFile=/dev/null" ] || return 1
  [ "$9 ${10}" = "-o UpdateHostKeys=no" ] || return 1
  [ "${11} ${12}" = "-o HostKeyAlgorithms=ssh-ed25519" ] || return 1
  [ "$#" -eq 12 ] || { [ "${13}" = -i ] && plain_path "${14}" && [ "${15} ${16}" = "-o IdentitiesOnly=yes" ]; }
}
if ! pinned_form; then
  echo "✗ SSH_OPTS does not match the form generated by the Makefile (-F none -o StrictHostKeyChecking=yes" \
       "-o UserKnownHostsFile=… -o GlobalKnownHostsFile=/dev/null -o UpdateHostKeys=no" \
       "-o HostKeyAlgorithms=ssh-ed25519, then -i … -o IdentitiesOnly=yes." \
       "Paths may contain ASCII letters, digits and -_./~@+ only in the C locale)." \
       "Nothing is sent to Imladris" >&2
  exit 1
fi

# The known_hosts the options name, as ssh reads it (a leading ~ is the account's home).
# shellcheck disable=SC2086
set -- $SSH_OPTS
known=${6#UserKnownHostsFile=}
case "$known" in "~/"*) known="${HOME:-}/${known#\~/}" ;; esac
dedicated() {
  [ -f "$known" ] && [ -s "$known" ] || return 1
  # -ef: the same file, through any link.
  if [ "$known" -ef "${HOME:-/nonexistent}/.ssh/known_hosts" ] || [ "$known" -ef /etc/ssh/ssh_known_hosts ]; then
    return 1
  fi
  ssh-keygen -F "$HOST_IP" -f "$known" >/dev/null 2>&1 || return 1
  one_key
}
# IR1cj (point 6 of IR1ck, #1507): the file trusts one key — as IR1cl's private copy (scripts/identity_act.py,
# pinned_copy). No marker line (@cert-authority trusts every key its authority signs), and every key in the
# file of one fingerprint — HOST_SSH_FINGERPRINT's, when the caller's environment holds it: a second key for
# Imladris there (files merged, a line added by hand, a wildcard host) would be taken by ssh as well.
one_key() {
  local fps
  ! grep -q '^[[:space:]]*@' "$known" || return 1
  fps=$(ssh-keygen -lf "$known" 2>/dev/null | awk '{print $2}' | sort -u)
  [ -n "$fps" ] && [ "$(printf '%s\n' "$fps" | wc -l)" -eq 1 ] || return 1
  [ -z "${HOST_SSH_FINGERPRINT:-}" ] || [ "$fps" = "$HOST_SSH_FINGERPRINT" ]
}
if ! dedicated; then
  echo "✗ UserKnownHostsFile=$known: expected a dedicated Imladris known_hosts file (nonempty, excluding" \
       "~/.ssh/known_hosts and /etc/ssh/ssh_known_hosts) with the fingerprint-verified host key for $HOST_IP," \
       "and that key alone (no other key, no @ marker line). Remove it, then run make imladris-known to write" \
       "it again. Nothing is sent to Imladris" >&2
  exit 1
fi
exit 0
