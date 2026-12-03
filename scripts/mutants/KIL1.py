"""KIL1 (#1510): orodruin-kill cuts every chaos experiment it read, whatever one of them raises, then fails
naming what it could not cut (infra/orodruin/kill.py, the cancel step). One mutant per case, each putting
back a way the loop stopped, or stayed silent, before KIL1: M9398 an `az` in error on one experiment's
cancel stops the loop, the next ones left running; M9399 the executions' reader catches only a malformed
end (PGN1), an `az` in error on them stops their experiment uncut; M9400 a next page of executions outside
Azure Resource Manager read as the end of the list, the experiment left running, the step done; M9401 an
experiment without an id skipped in silence; M9402 an experiment whose executions are not read whole, none
read running, named but not cancelled (the design point of the lot); M9403 the step said done when it cut
something, the experiments it did not cut unreported; M9404 (review 1) a cause cut before the
subscription is redacted, a prefix of it printed (M124). Measured by tests/unit/test_orodruin_kill_cancel.py."""
KILL = "infra/orodruin/kill.py"
_T = "tests/unit/test_orodruin_kill_cancel.py"

MUTANTS = [
    ("M9398", "orodruin-kill stops at the first experiment whose cancel `az` fails: the next ones left "
     "running (KIL1)", KILL,
     "                except Exception as e:\n                    not_cut.append(f\"{name} ({_cause(e, subs)})\")\n",
     "                except ValueError as e:\n                    not_cut.append(f\"{name} ({_cause(e, subs)})\")\n"),
    ("M9399", "orodruin-kill's executions reader catches only a malformed end: an `az` in error on them "
     "leaves their experiment uncut (KIL1)", KILL,
     "        except Exception as exc:        # KIL1: whatever left them unread, the experiment is still cut\n",
     "        except __import__(\"eregion_core.next_link\", fromlist=[\"NotALink\"]).NotALink as exc:\n"),
    ("M9400", "orodruin-kill reads a next page outside Azure Resource Manager as the end of its list: the "
     "experiment left running, the step done (KIL1)", KILL,
     "                raise RuntimeError(\"a listing's next page outside Azure Resource Manager: refused\")\n",
     "                return\n"),
    ("M9401", "orodruin-kill skips an experiment without an id in silence (KIL1)", KILL,
     "            raise LookupError(\"no id in the listing\")\n",
     "            return False, None\n"),
    ("M9402", "orodruin-kill names an experiment whose executions are not read whole, none read running, "
     "without cancelling it (KIL1)", KILL,
     "        if live or unread is not None:\n",
     "        if live:\n"),
    ("M9403", "orodruin-kill says the cancel step done when it cut something: the experiments it did not cut "
     "unreported, exit 0 (KIL1)", KILL,
     "        if not_cut:\n",
     "        if not_cut and not cancelled:\n"),
    ("M9404", "orodruin-kill cuts a cause at 300 characters before the subscription is redacted: a prefix of "
     "it printed (KIL1 r1, M124)", KILL,
     "    return redact(f\"{type(e).__name__}: {e}\", subs)[:300]\n",
     "    return f\"{type(e).__name__}: {e}\"[:300]\n"),
]
TESTS = {
    "M9398": f"{_T} -k az_error_on_one_cancel",
    "M9399": f"{_T} -k az_error_on_ones_executions",
    "M9400": f"{_T} -k next_page_of_executions_outside_arm",
    "M9401": f"{_T} -k without_an_id",
    "M9402": f"{_T} -k none_running_are_cancelled",
    "M9403": f"{_T} -k main_exits_1",
    "M9404": f"{_T} -k long_cause",
}
