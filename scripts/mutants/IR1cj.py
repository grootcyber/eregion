"""Lot IR1cj (#1502; docs/operations.md, « L'exécuteur d'identité sur Imladris »; docs/design/reponse-identite.md,
§9.3, the lock 2) — the host rule that cuts the network notoken (identity's) from Imladris's token point, and a
redeployment that knows identity: a rule laid below an ACCEPT another hand put first; a proof its timer no
longer writes, still believed; the rule run from the copy the VM's user writes, or never enabled at the host's
start; identity started while the rule is not seen laid; a watch recreated without its checks; identity left
stopped, or on the old image, after a redeployment. And the point 6 of IR1ck (#1507): a pinned known_hosts that
holds a second key, or a @ marker line, still taken by ssh_opts.sh check or by known_host.sh; HOST_SSH_OPTS whose
first words are not -F none, still taken. After the review r1: a switch that succeeds while identity stays stopped,
said nowhere; the cut's pass that starts a Docker the operator stopped; iptables that does not wait for the
xtables lock; the tests' overrides of the proof read from an inherited environment. After the review r2: a line of
the gesture's output that forges identity's message in #deploy; the line read copied there instead of the CD's
own words.

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids → the
test that catches it); paths as strings. Ranges M9712–M9715, M9721–M9726, M9780–M9783 and M9802–M9803.
"""
NOTOKEN = "infra/glorfindel-host/cd/notoken.sh"
INSTALL = "infra/glorfindel-host/cd/install.sh"
IDENTITY_HOST = "infra/glorfindel-host/identity_host.sh"
DEPLOY = "infra/glorfindel-host/deploy.sh"
SSH_OPTS = "infra/glorfindel-host/ssh_opts.sh"
CD_AGENT = "infra/glorfindel-host/cd/eregion_cd.py"
NOTOKEN_UNIT = "infra/glorfindel-host/cd/eregion-notoken.service"
KNOWN_HOST = "infra/glorfindel-host/known_host.sh"

# ── The tests that catch them (test_host_notoken.py, test_host_ssh_owned.py: Infra; test_identity_place.py: TOGETHER) ──
_N = "tests/unit/test_host_notoken.py"
_P = "tests/unit/test_identity_place.py"
_O = "tests/unit/test_host_ssh_owned.py"
_C = "tests/unit/test_host_cd.py"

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
     '    ipt -I DOCKER-USER 1 "${RULE[@]}"\n',
     '    ipt -A DOCKER-USER "${RULE[@]}"\n'),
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
    # ── After the review r1 ──
    ("M9780", "a switch that succeeds keeps none of what deploy.sh said on its way — identity left stopped, its "
     "gesture's refusal, lost with the output: neither the journal nor #deploy says it (IR1cj, review r1)", CD_AGENT,
     "        ))\n    said_on_its_way(ref, res)\n",
     "        ))\n"),
    ("M9781", "the cut's unit starts Docker — the timer's pass every minute brings back a daemon the operator "
     "stopped, and the watch with it (IR1cj, review r1)", NOTOKEN_UNIT,
     "Requisite=docker.service\n",
     "Requires=docker.service\n"),
    ("M9782", "iptables does not wait for the xtables lock — Docker holding it, the pass is lost and the proof "
     "ages; three in a row and identity is refused (IR1cj, review r1)", NOTOKEN,
     'ipt() { iptables -w 5 "$@"; }\n',
     'ipt() { iptables "$@"; }\n'),
    ("M9783", "the tests' overrides of the proof read from any environment — an EREGION_NOTOKEN_OWNER inherited "
     "from a shell takes a proof the VM's user wrote for root's (IR1cj, review r1)", NOTOKEN,
     'if [ "${EREGION_NOTOKEN_TEST:-}" = 1 ]; then\n',
     "if true; then\n"),
    # ── After the review r2 ──
    ("M9802", "the CD recognizes deploy.sh's message about identity by its start — the gesture's output, a line of "
     "its own cut by a \\r, a NEL or a U+2028, sends its words and its links to #deploy behind it (IR1cj, review r2)",
     CD_AGENT,
     "    said = [text for ln in lines for known, text in IDENTITY_SAID.items() if ln == known]\n",
     "    said = [text for ln in lines for known, text in IDENTITY_SAID.items() if ln.startswith(known)]\n"),
    ("M9803", "the CD copies the line it read to #deploy instead of its own constant text — whatever deploy.sh, or "
     "a gesture that forged it, wrote there (IR1cj, review r2)", CD_AGENT,
     "    said = [text for ln in lines for known, text in IDENTITY_SAID.items() if ln == known]\n",
     "    said = [ln for ln in lines for known, text in IDENTITY_SAID.items() if ln == known]\n"),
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
    "M9780": f"{_C}::test_the_warnings_of_a_switch_that_succeeds_reach_the_journal_and_identitys_deploy",
    "M9781": f"{_N}::test_the_service_lays_the_rule_as_root_from_the_root_owned_copy_after_docker",
    "M9782": f"{_N}::test_every_iptables_call_waits_for_the_xtables_lock",
    "M9783": f"{_N}::test_check_reads_the_tests_overrides_only_under_their_flag",
    "M9802": f"{_C}::test_a_line_of_the_gesture_never_forges_identity_s_message_in_deploy",
    "M9803": f"{_C}::test_each_fixed_message_says_the_cd_s_own_constant_text",
}
