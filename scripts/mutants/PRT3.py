"""PRT3 (#1308): the gate that sorts — the order of the grave ones that wait, the exceptions proposed after three
false alarms (glorfindel/decision_queue.py, glorfindel/gate_exceptions.py). Each mutant takes a piece back: the
proposal at the second false alarm (M8390), the seven days that never end (M8391), the jump of volume that never
breaks (M8392), a grave technique neither breaking nor kept from the exception (M8393), a different motif that
never breaks (M8394), an exercise set aside (M8395), an unreadable state taken for an empty one and rewritten
(M8396), the order blind to the level (M8397) or to the already handled (M8398), the level before the gravity
(M8399), a detection set aside unsaid in the journal (M8400), a refusal taken as an acceptance (M8401). And the
review's: an address in a file's name read as « # » (M8428), a sudo line with ENV= given a motif (M8429), the users sudo ran as left
out of the motif (M8430), a waiter back late losing its age (M8431), a card folded outside a decision never mixed
(M8432), a refusal forgotten past fifty ends (M8433), a proposal closed without an answer waiting for ever (M8434),
the base of the volume read on the occurrences, not their hourly rate (M8435). And the narrow motif of the third
review (decision of Jonathan, 30/11): a root shell or ADM1's list given a motif (M8460), a client's rule or another
technique (M8461), how sudo ran dropped (M8462), a program where anyone may write (M8463), the program's word read
« # » (M8464), any word starting with / read as a path (M8465), the system's trees read as file names (M8466), the
config unreadable taken for an empty list (M8467). The fourth review made the motif an allowlist and let only a date
change (decisions of Jonathan, 30/11, glorfindel/gate_allowlist.py): M8428 and M8460 re-anchored (a number that is no
date read « <date> »; ADM1's list behind the allowlist), M8429 and M8430 on the new reading of sudo's fields, M8463 to
M8465 on the allowlist (a relative argument, the program's directory, a tree anyone may write); then the message not
ASCII (M8495), a blank that is no space (M8496), the report by short name (M8497), a terminal (M8498), an unknown
option (M8499), tar -I (M8500), rsync -e (M8501), find -delete (M8502). M8390–M8401, M8428–M8435, M8460–M8467 and
M8495–M8502. The fifth: CHROOT= readmitted (M8531), any other field of sudo (M8532), rsync's remote path not held
(M8533), a value with « : », « @ » or « = » (M8534), or that starts with « - » (M8535), the system's trees not refused
(M8536), journalctl's value not held (M8537), a file's option taking a relative value (M8538); M8496 re-anchored on
USER and GROUP; M8429 retired (ENV= is held by the fields' allowlist too, M8532: equivalent). M8390–M8401, M8428–M8435, M8460–M8467, M8495–M8502 and M8531–M8538, measured by
tests/unit/test_gate_exceptions.py. The sixth (tour 5): /usr's aliases (M8555), dpkg, polkit and the logs (M8556);
M8536 re-anchored; M8537 retired (journalctl left the allowlist, and its value formats with it). The seventh
(tour 6): the paths in an allowlist too — /var as a root (M8557), the prefix without its « / » (M8558), the roots not
checked (M8559), PWD off the roots (M8560); OPEN_TREES's mutants (M8465, M8536, M8555, M8556) now measured as the
second barrier, a root declared under a tree of the system. M8466 retired (`_SYSTEM` in `_word`: no admitted path lies under those trees any more, equivalent). With PRT3b merged: an exercise ranked with the real (M8596).

Form loaded by scripts/mutation_check.py: MUTANTS (id, description, file, old, new) and TESTS (its ids
→ the test that catches it); paths as plain strings.
"""
GX = "glorfindel/gate_exceptions.py"
GA = "glorfindel/gate_allowlist.py"
DQ = "glorfindel/decision_queue.py"

_T = "tests/unit/test_gate_exceptions.py::"

MUTANTS = [
    ("M8390", "an exception proposed at the second false alarm, not the third (PRT3, 29/11)", GX,
     "            if len(judged) < PROPOSE_AFTER:\n",
     "            if len(judged) < PROPOSE_AFTER - 1:\n"),
    ("M8391", "the seven days never end at the gate: an exception sets aside past its term (PRT3)", GX,
     '        expired = [k for k, x in mine.items() if now >= _parse(x["expires_at"])]\n',
     "        expired = []\n"),
    ("M8392", "a jump of volume never breaks it: a burst of the same command is set aside (PRT3)", GX,
     '            if len(recent) + 1 > VOLUME_FACTOR * x["base"]:\n',
     "            if False:\n"),
    ("M8393", "a grave technique neither breaks the VM's exceptions nor is kept from them (PRT3)", GX,
     "        if gravity(data) != LOW:\n",
     "        if False:\n"),
    ("M8394", "a different motif of its rule never breaks it: another command passes as the job's (PRT3)", GX,
     "        elif same and key not in same:\n",
     "        elif False:\n"),
    ("M8395", "an exercise's detection set aside: the injector's run measured with the exceptions (PRT3)", GX,
     '        elif key in same and _source(data) == "real":\n',
     "        elif key in same:\n"),
    ("M8396", "an unreadable state taken for an empty one: rewritten, what a human must read lost (PRT3)", GX,
     '        return None, f"{type(exc).__name__}"\n',
     '        return _fresh(now), ""\n'),
    ("M8397", "the order blind to the level: an essential VM's grave one waits behind a standard one (PRT3)", DQ,
     "        level = 0 if autonomy.level_of(vm) == ESSENTIAL else 1\n",
     "        level = 1\n"),
    ("M8398", "the order blind to the already handled: an incident's follow-up passes before a new one (PRT3)", DQ,
     "        handled = 1 if inc is not None and ttp and ttp in (inc.ttps or []) else 0\n",
     "        handled = 0\n"),
    ("M8399", "the level before the gravity: a grave one on an essential VM passes before a compromise (PRT3)", DQ,
     "        return (cls, level, handled, seq), first\n",
     "        return (level, cls, handled, seq), first\n"),
    ("M8400", "a detection set aside unsaid: no line of the journal, the report counts nothing (PRT3)", GX,
     '                _journal("set_aside", {**x, "key": key}, now, signal_id=str(data.get("signal_id") or ""))\n',
     ""),
    ("M8401", "a refusal taken as an acceptance: the exception lives seven days all the same (PRT3)", GX,
     '        elif answer == "accepted":\n',
     '        elif answer in ("accepted", "refused"):\n'),
    ("M8428", "a number that is no valid date read as « <date> »: dump-12345678 passes as another (PRT3 review, "
     "Jonathan 30/11)", GX,
     "    return _DATE.sub(lambda m: DATE if _a_date(m.group()) else m.group(), name)\n",
     "    return _DATE.sub(DATE, name)\n"),
    ("M8430", "the users sudo ran as left out of the motif: USER=postgres passes as USER=root (PRT3 review)", GX,
     "        out.append(item)\n", '        if key != "USER":\n            out.append(item)\n'),
    ("M8431", "a waiter back late loses its arrival and its age: the 120 s no longer hold (PRT3 review)", DQ,
     "        for k in [k for k, w in self._waiting.items() if now > w[1] + ORDER_STALE_S + ORDER_AGE_S]:\n",
     "        for k in [k for k, w in self._waiting.items() if now > w[1] + ORDER_STALE_S]:\n"),
    ("M8432", "a card folded outside a decision never mixed: a queue full folds a line of another motif (PRT3 review)",
     GX, '        if not new and card.get("motif"):\n            card["motif_mixed"] = True\n', ""),
    ("M8433", "a refusal forgotten past fifty ends: the same exception proposed again at once (PRT3 review)", GX,
     '    return _parse(state["last_end"].get(key))\n',
     '    ends = [at for x in state["ended"] if x.get("key") == key and (at := _parse(x.get("ended_at")))]\n'
     "    return max(ends) if ends else None\n"),
    ("M8434", "a proposal closed without an answer waits for ever: never refused, never proposed again (PRT3 review)",
     GX, '        elif card.get("status") != "pending":\n', "        elif False:\n"),
    ("M8435", "the base read on the occurrences: a card judged a week late lifts the jump to 21 an hour (PRT3 review)",
     GX, "    base = min(hourly(e) for e in cards)\n",
     '    base = max(1, min(int(e.get("occurrences") or 1) for e in cards))\n'),
    ("M8460", "ADM1's list no longer held behind the allowlist: cat /etc/shadow given a motif (decision of 30/11, "
     "« Jamais »)", GX,
     "    if how is None or command is None or not admitted(line.command) or _sensitive(line.command):\n",
     "    if how is None or command is None or not admitted(line.command):\n"),
    ("M8461", "a client's rule, another technique given a motif: only the shipped sudo reader may (PRT3 review)", GX,
     '    if rule != SUDO_RULE or str(data.get("ttp") or "") != SUDO_TTP or not row or row.get("OmittedRows"):\n',
     '    if not rule or not row or row.get("OmittedRows"):\n'),
    ("M8462", "how sudo ran left out of the motif: another PWD, a terminal, another user pass as the cron (PRT3 "
     "review)", GX,
     '    return {"rule": rule, "account": line.account, "how": how, "command": command}\n',
     '    return {"rule": rule, "account": line.account, "how": "", "command": command}\n'),
    ("M8463", "a relative argument admitted: tar … data, read from wherever sudo ran (PRT3 review, the allowlist)",
     GA, "    return (allowed_path(word) or (spec.remote and _remote(word))\n",
     '    return (allowed_path(word) or not word.startswith("/") or (spec.remote and _remote(word))\n'),
    ("M8464", "the program's directory not checked: /usr/local/bin/tar admitted as tar (PRT3 review, the allowlist)",
     GA, "    if folder not in PROGRAM_DIRS or posixpath.normpath(program) != program or name not in PROGRAMS:\n",
     "    if posixpath.normpath(program) != program or name not in PROGRAMS:\n"),
    ("M8465", "an argument in a tree anyone may write admitted: tar czf /tmp/a.tgz, a PWD in /home (PRT3 review, "
     "the allowlist)", GA,
     '    return not any(bare == t or bare.startswith(t + "/") for t in OPEN_TREES)\n', "    return True\n"),
    ("M8467", "the config unreadable taken for no sensitive command: its own list lost, a motif given (PRT3 "
     "review)", GX,
     "    except Exception:\n        return True\n    category = expected_sudo.sensitive(command, extra)\n",
     "    except Exception:\n        extra = ()\n    category = expected_sudo.sensitive(command, extra)\n"),
    ("M8495", "the message not held to ASCII: an account in another alphabet given a motif (PRT3 review)", GX,
     '    if row.get("ProcessName") != "sudo" or not isinstance(msg, str) or not msg.isascii() \\\n',
     '    if row.get("ProcessName") != "sudo" or not isinstance(msg, str) \\\n'),
    ("M8496", "a USER or a GROUP of sudo not held to a plain name: USER=#0 given a motif (PRT3 review; the blank of "
     "tour 4 is now held by the fields' allowlist too)", GX,
     '        if key in ("USER", "GROUP") and not _ACCOUNT.fullmatch(value):\n            return None\n', ""),
    ("M8497", "the report counts by the VM's short name: two VMs of one name in two groups added up (PRT3 review)",
     GX, '            vm = str(e.get("vm") or "")             # by the VM\'s full id: two VMs of one name apart\n',
     '            vm = str(e.get("vm") or "").rsplit("/", 1)[-1]\n'),
    ("M8498", "a terminal admitted: an interactive sudo, a pager, given a motif (decision of 30/11, the allowlist)",
     GX, '            if value != "unknown":\n                return None                     # a terminal: never a job '
         'planned\n', ""),
    ("M8499", "an unknown option of a listed program admitted (PRT3 review, the allowlist)", GA,
     "                return False                    # an unknown long option: no motif\n",
     "                pass\n"),
    ("M8500", "tar -I admitted: a compressor of one's own runs as root (PRT3 review, the allowlist)", GA,
     '                flags="cxtzjJavpkhW", valued="fC", old_style=True, paths="fC",\n',
     '                flags="cxtzjJavpkhW", valued="fCI", old_style=True, paths="fC",\n'),
    ("M8501", "rsync -e admitted: a remote shell of one's own runs as root (PRT3 review, the allowlist)", GA,
     '                  "--rsync-path)", flags="avzrlptgoDHAXhPnuWSxqc", remote=True,\n',
     '                  "--rsync-path)", flags="avzrlptgoDHAXhPnuWSxqc", valued="e", remote=True,\n'),
    ("M8502", "find -delete admitted: a walk that removes what it finds (PRT3 review, the allowlist)", GA,
     '_FIND_FLAGS = _f("-print", "-print0", "-prune", "-o", "-a", "-not", "-xdev", "-mount", "-daystart", "-empty", "-L",\n',
     '_FIND_FLAGS = _f("-delete", "-print", "-print0", "-prune", "-o", "-a", "-not", "-xdev", "-mount", "-daystart", "-empty", "-L",\n'),
    ("M8531", "CHROOT= readmitted: another root runs the program, given the cron's motif (PRT3 review, tour 4)", GX,
     'FIELD_KEYS = ("PWD", "USER", "GROUP")       # with TTY=unknown: the only fields of sudo a motif may carry\n',
     'FIELD_KEYS = ("PWD", "USER", "GROUP", "CHROOT")\n'),
    ("M8532", "any other field of sudo admitted: CWD=, TSID= kept in the motif (PRT3 review, tour 4)", GX,
     "        if key not in FIELD_KEYS:\n            return None                         # CHROOT, CWD, TSID, ENV, a key "
     "unknown: never one motif\n", ""),
    ("M8533", "rsync's remote path not held: localhost:/home/…, localhost: given a motif (PRT3 review, tour 4)", GA,
     "    return m is not None and allowed_path(m.group(1))\n", "    return m is not None\n"),
    ("M8534", "an option's value with « : », « @ » or « = »: tar --file=evil:x given a motif (PRT3 review, tour 4)", GA,
     '    if any(c in value for c in ":@="):\n        return False\n', ""),
    ("M8535", "an option's value that starts with « - »: find -newer -exec given a motif (PRT3 review, tour 4)", GA,
     '    if not value or value.startswith("-"):\n', "    if not value:\n"),
    ("M8536", "the system's own trees not refused: /etc/ssh, /usr/local/bin read or written (PRT3 review, tour 4)", GA,
     '              "/etc", "/usr", "/boot", "/var/lib/waagent", "/var/mail", "/var/spool",\n', ""),
    ("M8538", "an option that names a file takes a relative value: tar -C etc, pg_dump -f x.sql (PRT3 review, tour 4)",
     GA, "    return (all(allowed_path(v) if path else _value(v) for path, v in values)\n",
     "    return (all(_value(v) for path, v in values)\n"),
    ("M8555", "/usr's aliases not refused: cp /srv/x /bin/tar, a udev rule under /lib given a motif (PRT3 review, "
     "tour 5)", GA, '              "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32",\n', ""),
    ("M8556", "what runs as root later and the logs not refused: dpkg's maintainer scripts, /var/log/auth.log "
     "overwritten (PRT3 review, tour 5)", GA,
     '              "/var/lib/dpkg", "/var/lib/polkit-1", "/var/log")\n', "              )\n"),
    ("M8557", "a path off the roots admitted: /var as a root, /var/lib/dpkg written by cp -r (PRT3 review, tour 6)", GA,
     'ALLOWED_ROOTS = ("/srv", "/var/backups", "/backup", "/backups", "/data", "/mnt", "/media")\n',
     'ALLOWED_ROOTS = ("/srv", "/var/backups", "/backup", "/backups", "/data", "/mnt", "/media", "/var")\n'),
    ("M8558", "the root's prefix without its « / »: /srvx, /mntfoo, /var/backupsx admitted (PRT3 review, tour 6)", GA,
     '    return path == tree or path.startswith(tree + "/")\n', "    return path.startswith(tree)\n"),
    ("M8559", "the roots not checked: any path outside the trees refused admitted again, /opt, /var/lib (PRT3 review, "
     "tour 6)", GA, "    if not any(_under(bare, r) for r in ALLOWED_ROOTS):\n        return False                            "
     "# / , /var, /var/lib, /opt, /var/www…: a card\n", ""),
    ("M8560", "sudo's PWD not held to the roots: PWD=/var, PWD=/opt/app given a motif (PRT3 review, tour 6)", GX,
     '        if key == "PWD" and not allowed_path(value):\n', '        if key == "PWD" and not value.startswith("/"):\n'),
    ("M8596", "an exercise ranked with the real: it enters the waiting ones, the order of PRT3 rules its lane (PRT3 "
     "with PRT3b)", DQ, "                ordered = cls != LOW and not exercise\n", "                ordered = cls != LOW\n"),
]
TESTS = {
    "M8390": _T + "test_two_false_alarms_propose_nothing_the_third_does",
    "M8391": _T + "test_the_seven_days_end_it_and_the_detection_goes_to_the_model",
    "M8392": _T + "test_a_jump_of_volume_breaks_it_beyond_three_times_its_base_in_an_hour",
    "M8393": _T + "test_a_grave_technique_is_never_set_aside_whatever_the_state_says",
    "M8394": _T + "test_a_different_motif_of_its_rule_breaks_it_and_goes_to_the_model",
    "M8395": _T + "test_an_exercise_detection_is_never_set_aside",
    "M8396": _T + "test_an_unreadable_state_sets_nothing_aside_is_never_rewritten_and_is_said",
    "M8397": _T + "test_the_level_ranks_the_grave_ones_that_wait_essential_first",
    "M8398": _T + "test_the_new_before_the_already_handled_at_equal_level",
    "M8399": _T + "test_the_gravity_first_always_a_compromise_on_a_standard_vm_before_a_grave_one_on_an_essential",
    "M8400": _T + "test_accepted_it_sets_aside_the_motif_seven_days_counted_never_silent",
    "M8401": _T + "test_refused_nothing_changes_and_it_is_proposed_again_only_after_three_new_false_alarms",
    "M8428": _T + "test_a_number_that_is_no_date_is_never_normalized",
    "M8430": _T + "test_sudo_keeps_every_field_before_the_command_tty_unknown_is_none",
    "M8431": _T + "test_a_late_waiter_keeps_its_age_the_120_s_hold_even_when_it_comes_back_late",
    "M8432": _T + "test_a_card_folded_outside_a_decision_in_flight_is_mixed",
    "M8433": _T + "test_a_refusal_is_never_forgotten_after_fifty_other_ends",
    "M8434": _T + "test_a_proposal_closed_without_an_answer_is_a_refusal_said_and_listed_with_its_card",
    "M8435": _T + "test_the_base_is_the_lowest_hourly_rate_of_the_false_alarms",
    "M8460": _T + "test_adm1s_list_still_holds_behind_the_allowlist",
    "M8461": _T + "test_only_the_shipped_sudo_reader_gives_a_motif_never_auditd_nor_a_clients_rule",
    "M8462": _T + "test_sudo_keeps_every_field_before_the_command_tty_unknown_is_none",
    "M8463": _T + "test_never_a_motif_outside_the_allowlist",
    "M8464": _T + "test_never_a_motif_outside_the_allowlist",
    "M8465": _T + "test_the_systems_own_trees_are_refused_as_a_source_and_as_a_destination",
    "M8467": _T + "test_the_configs_sensitive_commands_too_and_an_unreadable_config_gives_no_motif",
    "M8495": _T + "test_only_the_shipped_sudo_reader_gives_a_motif_never_auditd_nor_a_clients_rule",
    "M8496": _T + "test_never_a_motif_outside_the_allowlist",
    "M8497": _T + "test_the_report_counts_by_the_vms_full_id_two_vms_of_one_name_apart",
    "M8498": _T + "test_sudo_keeps_every_field_before_the_command_tty_unknown_is_none",
    "M8499": _T + "test_never_a_motif_outside_the_allowlist",
    "M8500": _T + "test_never_a_motif_outside_the_allowlist",
    "M8501": _T + "test_never_a_motif_outside_the_allowlist",
    "M8502": _T + "test_never_a_motif_outside_the_allowlist",
    "M8531": _T + "test_never_a_motif_outside_the_allowlist",
    "M8532": _T + "test_never_a_motif_outside_the_allowlist",
    "M8533": _T + "test_never_a_motif_outside_the_allowlist",
    "M8534": _T + "test_never_a_motif_outside_the_allowlist",
    "M8535": _T + "test_never_a_motif_outside_the_allowlist",
    "M8536": _T + "test_the_systems_own_trees_are_refused_as_a_source_and_as_a_destination",
    "M8538": _T + "test_never_a_motif_outside_the_allowlist",
    "M8555": _T + "test_the_systems_own_trees_are_refused_as_a_source_and_as_a_destination",
    "M8556": _T + "test_the_systems_own_trees_are_refused_as_a_source_and_as_a_destination",
    "M8557": _T + "test_never_a_motif_outside_the_allowlist",
    "M8558": _T + "test_a_path_under_an_allowed_root_has_a_motif",
    "M8559": _T + "test_never_a_motif_outside_the_allowlist",
    "M8560": _T + "test_never_a_motif_outside_the_allowlist",
    "M8596": _T + "test_an_exercise_is_never_ranked_it_keeps_its_lane_and_its_part_the_real_keeps_its_order",
}
