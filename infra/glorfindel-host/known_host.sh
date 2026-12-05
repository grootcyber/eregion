#!/usr/bin/env bash
# V-32 (SEC7, SEC14): a host key pinned by its fingerprint — the hosted Glorfindel's (H0), and
# Orodruin's.
#
#   HOST_SSH_FINGERPRINT=SHA256:… bash infra/glorfindel-host/known_host.sh <ip> <known_hosts> \
#       HOST_SSH_FINGERPRINT required
#   ORO_SSH_FINGERPRINT=SHA256:… bash infra/glorfindel-host/known_host.sh <ip> <known_hosts> \
#       ORO_SSH_FINGERPRINT required
#
# The third argument names the variable that holds the fingerprint (HOST_SSH_FINGERPRINT by
# default, or ORO_SSH_FINGERPRINT). Its absence refuses, for both hosts: Orodruin's commands since
# SEC14, Imladris's since SEC-C (audit of 06/11, V-26) — never accept-new. The fourth, « required »,
# is what the callers say: the fingerprint is required whether they say it or not.
# Run by make before every command that reaches Imladris (imladris-known) or Orodruin
# (orodruin-known). The expected fingerprint comes from the operator's environment, never from the
# repository: read on the VM through Azure's control plane, never by SSH (make imladris-fingerprint,
# make orodruin-fingerprint — the first contact).
#   - With it: the dedicated known_hosts must hold, for <ip>, a key of that fingerprint. Absent,
#     the key the host presents is read (ssh-keyscan) and written only if it has that
#     fingerprint. A key of another fingerprint, recorded or presented, refuses: nothing runs.
#     ssh then connects with StrictHostKeyChecking=yes on that file alone (the Makefile's
#     HOST_SSH_OPTS): a key changed afterwards refuses too.
#   - Without it: refused, nothing runs — said with the target that reads it.
#   - A known_hosts that is not a dedicated file (/dev/null, ~/.ssh/known_hosts): refused (CDI2).
#   - IR1cj (point 6 of IR1ck, #1507): a known_hosts that holds anything but keys of that fingerprint — a
#     second key, for this host or another, a marker line (@cert-authority, @revoked) —: refused, whatever it
#     holds for <ip>. ssh takes any key the file names for the host; the file trusts one key, as IR1cl's
#     private copy (scripts/identity_act.py, pinned_copy).
# Owned by .github/CODEOWNERS (CDI2, #922; Jonathan's decision of 19/11): the Makefile, which is not,
# only calls it (imladris-known, orodruin-known) — a change here changes which key ssh trusts.
# Exit 0: go on; 1: refused. No secret here, nothing written but that known_hosts.
set -euo pipefail

ip=${1:-}
file=${2:-}
var=${3:-HOST_SSH_FINGERPRINT}
case "$var" in
  HOST_SSH_FINGERPRINT | ORO_SSH_FINGERPRINT) ;;
  *) echo "✗ known_host.sh: expected HOST_SSH_FINGERPRINT or ORO_SSH_FINGERPRINT, got “$var”" >&2; exit 1 ;;
esac
want=${!var:-}

[ -n "$ip" ] || exit 0          # no VM: the target says so itself
if [ -z "$want" ]; then
  case "$var" in
    ORO_SSH_FINGERPRINT) host="Orodruin"; target="make orodruin-fingerprint" ;;
    *) host="Imladris"; target="make imladris-fingerprint" ;;
  esac
  echo "✗ $var is required: verify the $host host key by its fingerprint. Never use" \
       "accept-new. Read the fingerprint from Azure ($target) and add its export line to your environment" \
       "(.envrc). Nothing started." >&2
  exit 1
fi
case "$want" in
  SHA256:?*) ;;
  *) echo "✗ $var: expected a SHA256:… fingerprint (ssh-keygen -lf …), got “$want”. Nothing started." >&2
     exit 1 ;;
esac
[ -n "$file" ] || { echo "✗ no known_hosts file" >&2; exit 1; }
# CDI2 (#922): the dedicated file, before any ssh-keyscan — never one that keeps nothing (/dev/null: the
# key « written », then nothing pinned), nor the account's or the system's known_hosts, which hold keys
# accepted elsewhere (-ef: the same file, through any link).
if { [ -e "$file" ] && [ ! -f "$file" ]; } || [ "$file" -ef "${HOME:-/nonexistent}/.ssh/known_hosts" ] \
   || [ "$file" -ef /etc/ssh/ssh_known_hosts ]; then
  echo "✗ $file: expected a dedicated known_hosts file (excluding /dev/null, ~/.ssh/known_hosts," \
       "and /etc/ssh/ssh_known_hosts). Nothing started." >&2
  exit 1
fi

# The fingerprint of each key line read on stdin (ssh-keygen -lf - : one line per key).
fingerprints() { ssh-keygen -lf - 2>/dev/null | awk '{print $2}'; }

# IR1cj: the file trusts the pinned key alone — read before it is taken, and before a key is added to it.
alone() {
  local others
  # Read whole, never by grep -q in a pipe: pipefail would take ssh-keygen's broken pipe for « no other key ».
  others=$(fingerprints < "$file" | grep -vxF -- "$want" || true)
  if grep -q '^[[:space:]]*@' "$file" || [ -n "$others" ]; then
    echo "✗ $file holds another key than the one $var names (or a @ marker line): ssh would take it for" \
         "$ip. Nothing started. Remove $file; the next command writes the pinned key alone." >&2
    exit 1
  fi
}

if [ -s "$file" ]; then
  known=$(ssh-keygen -F "$ip" -f "$file" 2>/dev/null | grep -v '^#' || true)
  if [ -n "$known" ]; then
    if printf '%s\n' "$known" | fingerprints | grep -qxF -- "$want"; then
      alone
      exit 0
    fi
    echo "✗ The host key recorded for $ip in $file does not match $var." \
         "Nothing started. Was the VM rebuilt? Read and set its new fingerprint," \
         "then remove $file." >&2
    exit 1
  fi
  alone
fi

scanned=$(ssh-keyscan -T 10 -t ed25519 "$ip" 2>/dev/null || true)
match=""
while IFS= read -r line; do
  case "$line" in ''|\#*) continue ;; esac
  if [ "$(printf '%s\n' "$line" | fingerprints)" = "$want" ]; then
    match=$line
    break
  fi
done <<< "$scanned"
if [ -z "$match" ]; then
  echo "✗ The host key presented by $ip does not match $var, or the host did not respond." \
       "Nothing started. Check whether the address points to another machine and read the fingerprint from the VM." >&2
  exit 1
fi
mkdir -p "$(dirname "$file")"
umask 077
printf '%s\n' "$match" >> "$file"
echo "  ✓ Host key for $ip verified by fingerprint and written to $file" >&2
