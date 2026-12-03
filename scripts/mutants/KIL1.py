"""KIL1 (#1510): orodruin-kill cuts every chaos experiment it read, whatever one of them raises, then fails
naming what it could not cut (infra/orodruin/kill.py, the cancel step). One mutant per case, each putting
back a way the loop stopped, or stayed silent, before KIL1: M9398 an `az` in error on one experiment's
cancel stops the loop, the next ones left running; M9399 the executions' reader catches only a malformed
end (PGN1), an `az` in error on them stops their experiment uncut; M9400 a next page of executions outside
Azure Resource Manager read as the end of the list, the experiment left running, the step done; M9401 an
experiment without an id skipped in silence; M9402 an experiment whose executions are not read whole, none
read running, named but not cancelled (the design point of the lot); M9403 the step said done when it cut
something, the experiments it did not cut unreported; M9404 (review 1) a cause cut before the
subscription is redacted, a prefix of it printed (M124).

Review 2, one mutant per guard added: M9405 an experiment of another subscription or group of the listing
called (its read, its cancel); M9406 a next page in another collection followed; M9407 a page that holds no
list read as an empty one (« no chaos experiment running »); M9408 arm_relative's reason copying the id
(eregion_core/held.py), a prefix of the subscription printed; M9409 a next page already read followed again,
a loop; M9410 a cancel accepted said « cancelled » without its executions read again, a read again in error
unreported. Measured by tests/unit/test_orodruin_kill_cancel.py."""
KILL = "infra/orodruin/kill.py"
HELD = "eregion_core/held.py"
_T = "tests/unit/test_orodruin_kill_cancel.py"

MUTANTS = [
    ("M9398", "orodruin-kill stops at the first experiment whose cancel `az` fails: the next ones left "
     "running (KIL1)", KILL,
     "                except Exception as e:\n                    problems.append(_cause(e, subs))\n",
     "                except ValueError as e:\n                    problems.append(_cause(e, subs))\n"),
    ("M9399", "orodruin-kill's executions reader catches only a malformed end: an `az` in error on them "
     "leaves their experiment uncut (KIL1)", KILL,
     "        except Exception as exc:        # KIL1: whatever left them unread, the experiment is still cut\n",
     "        except __import__(\"eregion_core.next_link\", fromlist=[\"NotALink\"]).NotALink as exc:\n"),
    ("M9400", "orodruin-kill takes a next page of executions outside Azure Resource Manager for the end of the "
     "list: its experiment, ended on the page read, not cancelled, the listing's defect lost (KIL1, KIL2)", KILL,
     "                raise Unread(\"a listing's next page outside Azure Resource Manager: refused\")\n",
     "                return\n"),
    ("M9401", "orodruin-kill skips an experiment without an id: no failure of the step, no line (KIL1, KIL2)",
     KILL,
     "            raise Refused(\"no id in the listing\")\n",
     "            return None\n"),
    ("M9402", "orodruin-kill names an experiment whose executions are not read whole, none read running, "
     "without cancelling it (KIL1)", KILL,
     "        if live or unread is not None:\n",
     "        if live:\n"),
    ("M9403", "orodruin-kill says the cancel step done when it cut something: the experiments it did not cut "
     "unreported, exit 0 (KIL1)", KILL,
     "        if not_cut:\n",
     "        if not_cut and not sent:\n"),
    ("M9404", "orodruin-kill cuts a cause at 300 characters before the subscription is redacted: a prefix of "
     "it printed (KIL1 r1, M124)", KILL,
     "    return redact(cause(e), subs)[:300]\n",
     "    return f\"{type(e).__name__}: {e}\"[:300]\n"),
    ("M9405", "orodruin-kill reads and cancels an experiment of another subscription or group than the one "
     "listed (KIL1 r2)", KILL,
     "        if (m[\"sub\"].lower(), m[\"rg\"].lower()) != (subs[0].lower(), bench_rg.lower()):\n",
     "        if False:\n"),
    ("M9406", "orodruin-kill follows a next page in another collection than its listing's (KIL1 r2)", KILL,
     "            if url.split(\"?\")[0].lower() != collection:\n",
     "            if False:\n"),
    ("M9407", "orodruin-kill reads a page that holds no list of items as an empty one: « no chaos experiment "
     "running » (KIL1 r2)", KILL,
     "                raise Unread(\"a page that holds no list of items: not read whole\")\n",
     "                items = []\n"),
    ("M9408", "arm_relative's reason copies the id, cut at 200 characters: a prefix of the subscription "
     "printed by orodruin-kill (KIL1 r2, M124)", HELD,
     "        raise ValueError(\"not a path under Azure Resource Manager\")\n",
     "        raise ValueError(f\"not a path under Azure Resource Manager: {str(path)[:200]!r}\")\n"),
    ("M9409", "orodruin-kill follows a next page it already read: a loop (KIL1 r2)", KILL,
     "            if key in read:\n",
     "            if False:\n"),
    ("M9410", "orodruin-kill says « cancelled » on an accepted cancel alone, its executions not read again: "
     "a read again in error unreported (KIL1 r2)", KILL,
     "        after, unread_after = running(eid)\n",
     "        after, unread_after = [], None\n"),
]
TESTS = {
    "M9398": f"{_T} -k az_error_on_one_cancel",
    "M9399": f"{_T} -k az_error_on_ones_executions",
    "M9400": f"{_T} -k next_page_of_executions_outside_arm",
    "M9401": f"{_T} -k without_an_id",
    "M9402": f"{_T} -k none_running_are_cancelled",
    "M9403": f"{_T} -k main_exits_1",
    "M9404": f"{_T} -k long_cause",
    "M9405": f"{_T} -k outside_the_listed_scope",
    "M9406": f"{_T} -k in_another_collection",
    "M9407": f"{_T} -k no_list_is_never_an_empty_one",
    "M9408": f"{_T} -k invalid_id_never_prints",
    "M9409": f"{_T} -k cycle",
    "M9410": f"{_T} -k read_again_in_error",
}
