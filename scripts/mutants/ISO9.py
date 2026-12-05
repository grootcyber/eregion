"""ISO9 (#1678, the register of the isolation path, R-B05 and R-B06). Each mutant takes a piece back: an address
proven by a table the VM cannot write again (M290); the breaker's replay of a held block back to the statuses that
pass, its flows unasked (M291); a proof of flows about another address standing for this one (M292); a block held
whose address became protected since never judged again (M293); its card said at every pass (M294); the reassertion
judging by its own rule, the exposed zone said protected (M295); a judgement that fails taking the pass down with
it, the blocks after it never reasserted (M312, review r1); the address judged before the rule's ceiling again, a block
lowered to the snapshot left with nothing to run (M218, CI c3). M290–M295, M312 and M218, measured by
tests/unit/test_corroboration_address.py, tests/unit/test_action_breaker.py, tests/unit/test_reassert_protected.py and
tests/unit/test_rule_ceiling.py."""
CORE = "glorfindel/corroboration.py"
PROTECTED = "glorfindel/reassert_protected.py"
_A = "tests/unit/test_corroboration_address.py::"
_B = "tests/unit/test_action_breaker.py::"
_R = "tests/unit/test_reassert_protected.py::"

MUTANTS = [
    ("M290", "a table the VM cannot write proves an address again: a block alone without its flows (ISO9, R-B05)", CORE,
     "    if FLOW_SOURCES & set(str(v.get(\"source\") or \"\").split(\"+\")):\n        return \"\"\n",
     "    if True:\n        return \"\"\n"),
    ("M291", "the breaker's replay back to the statuses that pass: a held block given back without its flows "
             "(ISO9, R-B05)", "glorfindel/action_breaker.py",
     "    if not why and not corroboration.passes(action, corr, ip):\n",
     "    if not why and corr.get(\"status\") not in corroboration.PASSES:\n"),
    ("M292", "a proof of flows about another address stands for this one (ISO9, R-B05)", CORE,
     "    return action not in ADDRESS_ACTIONS or not ip or _canon_ip(ip) == v.get(\"ip\")\n",
     "    return True\n"),
    ("M293", "a block held whose address became protected since never judged again: kept in silence (ISO9, R-B06)",
     "glorfindel/reassert.py",
     "                protected.judge(snapshot[\"vm_name\"], snapshot[\"resource_id\"], snapshot.get(\"ip\", \"\"), report)\n",
     "                pass\n"),
    ("M294", "the card of a protected block said at every pass, its fact never compared with its mark (ISO9, R-B06)",
     PROTECTED,
     "        if now == (entry.get(MARK) or \"\"):\n            return\n",
     "        if not now and not entry.get(MARK):\n            return\n"),
    ("M295", "the reassertion judges by its own rule: one host of the exposed zone said protected (ISO9, R-B06)",
     PROTECTED,
     "    return f\"{protection.layer} {protection.entry}\" if refuses_block(protection) else \"\"\n",
     "    return f\"{protection.layer} {protection.entry}\" if protection.entry else \"\"\n"),
    ("M312", "a judgement of a held block that fails takes the pass down: the blocks after it never reasserted, the "
             "cards « sautée » never settled (ISO9, review r1)", PROTECTED,
     "        except OSError:\n            raise\n        except Exception as exc:\n",
     "        except OSError:\n            raise\n        except ZeroDivisionError as exc:\n"),
    ("M218", "the address judged before the rule's ceiling again: a block the rule does not allow, lowered to the "
             "snapshot, held with nothing written (ISO9, CI c3)", CORE,
     "    if status in PASSES or _address_only(d[\"action\"], why, v):\n",
     "    if status in PASSES:\n"),
]
TESTS = {
    "M290": f"{_A}test_a_block_on_a_table_a_vm_cannot_write_is_a_card_without_its_flows",
    "M291": f"{_B}test_a_block_given_back_runs_on_its_flows_alone",
    "M292": f"{_A}test_passes_asks_a_block_for_its_flows_about_its_address {_B}test_a_block_given_back_runs_on_its_flows_alone",
    "M293": f"{_R}test_never_block_added_after_the_block_is_said_once_and_nothing_lifted",
    "M294": f"{_R}test_never_block_added_after_the_block_is_said_once_and_nothing_lifted",
    "M295": f"{_R}test_the_reassertion_judges_by_the_rule_of_the_guard_at_the_write",
    "M312": f"{_R}test_a_judgement_that_fails_fails_alone_the_pass_goes_on",
    "M218": "tests/unit/test_rule_ceiling.py::test_a_block_proposed_above_the_ceiling_leaves_nothing_to_approve",
}
