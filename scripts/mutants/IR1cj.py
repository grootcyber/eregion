"""Lot IR1cj (#1502; docs/operations.md, « L'exécuteur d'identité sur Imladris »; docs/design/reponse-identite.md,
§9.3, the lock 2) — the host rule that cuts the network notoken (identity's) from Imladris's token point, and a
redeployment that knows identity: a rule laid below an ACCEPT another hand put first; a proof its timer no
longer writes, still believed; the rule run from the copy the VM's user writes, or never enabled at the host's
start; identity started while the rule is not seen laid; a watch recreated without its checks; identity left
stopped, or on the old image, after a redeployment. And the point 6 of IR1ck (#1507): a pinned known_hosts that
holds a second key, or a @ marker line, still taken by ssh_opts.sh check or by known_host.sh; HOST_SSH_OPTS whose
first words are not -F none, still taken.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids → the
test that catches it); paths as strings. Ranges M9712–M9715 and M9721–M9726.
"""
NOTOKEN = "infra/glorfindel-host/cd/notoken.sh"
INSTALL = "infra/glorfindel-host/cd/install.sh"
IDENTITY_HOST = "infra/glorfindel-host/identity_host.sh"
DEPLOY = "infra/glorfindel-host/deploy.sh"
SSH_OPTS = "infra/glorfindel-host/ssh_opts.sh"
KNOWN_HOST = "infra/glorfindel-host/known_host.sh"

# ── The tests that catch them (test_host_notoken.py, test_host_ssh_owned.py: Infra; test_identity_place.py: TOGETHER) ──
_N = "tests/unit/test_host_notoken.py"
_P = "tests/unit/test_identity_place.py"
_O = "tests/unit/test_host_ssh_owned.py"

MUTANTS = [
    # ── Point 6 of IR1ck (#1507): the pinned known_hosts holds Imladris's key alone; -F none for every target ──
    ("M9712", "ssh_opts.sh check takes a pinned known_hosts that holds a second key beside Imladris's, or a "
     "@cert-authority line — ssh trusts it for Imladris as well (IR1cj, point 6 of IR1ck)", SSH_OPTS,
     "  ssh-keygen -F \"$HOST_IP\" -f \"$known\" >/dev/null 2>&1 || return 1\n  one_key\n",
     "  ssh-keygen -F \"$HOST_IP\" -f \"$known\" >/dev/null 2>&1 || return 1\n"),
    ("M9713", "make imladris-known keeps a file that holds the pinned key and another beside it — the matching "
     "line seen, the rest never read (IR1cj, point 6 of IR1ck)", KNOWN_HOST,
     "      alone\n      exit 0\n",
     "      exit 0\n"),
    ("M9714", "make imladris-known adds the pinned key to a file that already trusts another key for the address "
     "(IR1cj, point 6 of IR1ck)", KNOWN_HOST,
     "  fi\n  alone\nfi\n",
     "  fi\nfi\n"),
    ("M9715", "HOST_SSH_OPTS taken without -F none first — ~/.ssh/config or /etc/ssh/ssh_config read before the "
     "pinned options, a ProxyCommand or a LocalForward slipped in (IR1cj, point 6 of IR1ck)", SSH_OPTS,
     '  [ "$1 $2" = "-F none" ] || return 1\n',
     ""),
    ("M9721", "the notoken cut appended at the end of DOCKER-USER when it is missing first — an ACCEPT another "
     "hand put before it lets the token point answer identity's network (IR1cj)", NOTOKEN,
     '    iptables -I DOCKER-USER 1 "${RULE[@]}"\n',
     '    iptables -A DOCKER-USER "${RULE[@]}"\n'),
    ("M9722", "a proof of the rule its timer no longer writes is still believed — Docker restarted, the chain "
     "flushed, identity started on a rule long gone (IR1cj)", NOTOKEN,
     '  [ $((now - made)) -le "$PROOF_MAX_AGE" ] \\\n',
     '  [ $((now - made)) -ge 0 ] \\\n'),
    ("M9723", "systemd runs the copy in ~/.eregion-cd, which the VM's user writes — the cut's script replaced "
     "as root by that user (IR1cj)", INSTALL,
     'install -D -o root -g root -m 0755 "$SRC/notoken.sh" "$NOTOKEN"\n',
     'NOTOKEN="$SRC/notoken.sh"\n'),
    ("M9724", "identity started while the host's rule is not seen laid — the probe alone, a verdict of an "
     "instant, before the executor reaches the watch's identity (IR1cj)", IDENTITY_HOST,
     '  "$NOTOKEN" check || drop "the host\'s rule that cuts $NETWORK from the token point is not seen laid '
     '(IR1cj)"\n',
     ""),
    ("M9725", "a redeployment recreates the watch without its checks — a mount showing identity's key, or the "
     "reader's directory writable, brought up by the CD (IR1cj)", DEPLOY,
     '    bash "$IDENTITY_HOST" watch-check || die "the watch\'s mounts are not the ones checked: nothing started '
     '(IR1ck, IR1cj)"\n',
     ""),
    ("M9726", "identity that ran before a redeployment is never started again — left stopped, or on the old "
     "image, silently (IR1cj)", DEPLOY,
     '  identity_again "$identity_ran"\n',
     ""),
]

TESTS = {
    "M9712": f"{_O}::test_a_known_hosts_holding_another_key_beside_imladris_s_is_refused",
    "M9713": f"{_O}::test_imladris_known_refuses_a_file_that_trusts_another_key",
    "M9714": f"{_O}::test_imladris_known_refuses_a_file_that_trusts_another_key",
    "M9715": f"{_O}::test_weakened_options_are_refused_before_any_call",
    "M9721": f"{_N}::test_apply_moves_the_rule_above_whatever_stands_before_it",
    "M9722": f"{_N}::test_check_refuses_a_proof_its_timer_no_longer_writes",
    "M9723": f"{_N}::test_install_lays_the_cut_from_the_root_owned_copy_enabled_at_the_hosts_start",
    "M9724": f"{_P}::test_start_refuses_while_the_hosts_rule_is_not_seen_laid",
    "M9725": f"{_N}::test_the_watch_is_brought_up_only_after_its_checks",
    "M9726": f"{_N}::test_identity_running_before_is_started_again_by_its_own_gesture_after_the_watch",
}
