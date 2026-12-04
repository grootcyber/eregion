"""KIL3 (#1585): the kill of Orodruin after KIL2's reviews (infra/orodruin/kill.py, kill_bounds.py,
eregion_core/orodruin.py, eregion_core/exercise_channel.py). One mutant per guard, each putting back what the
reviews of KIL2 found:

M9609 a step without its budget — a listing that takes it all, the deletion sent past it, the step never
failed by its own error; M9610 an `az` that waits its 120 s whatever its step has left — the step held past
its budget; M9611 a step's start not noted — a ^C says neither the step it cut nor the ones not done from it;
M9612 a role assignment id judged by its tail alone — « /nimportequoi/providers/…/roleAssignments/texte »
passed to `--ids`; M9613 a nesting too deep not caught — RecursionError out of az_fields, the 404 of a Logic
App gone a failure; M9614 an `az` error read without its « ERROR: » line — a warning's « (Code) » read as
the error's; M9615 the ranks refused said without their listing — « rank 1 » of two subscriptions one rank;
M9616 kill() without the bounded cause — an exception's text printed (a secret, an object id); M9617 a blob
of the channel said by its name — a name its writer chose (a GUID, a key) printed; M9618 the drill's lines
not redacted — the subscription printed.

After KIL3's review (r1): M9677 a ^C that says only the steps not done — a step that failed before it (the
revocation refused) never said, the kill claiming more than it did; M9678 a Failed caught past the budget
said as the overrun alone — which experiments are not cut, which windows still open, lost; M9679 a line of
stderr that waits for stdout without bound — a full pipe holds « !! kill INCOMPLETE »; M9680 a ^C that
stops an `az` not marked — « the running az and its group stopped » never said, or said when none ran.

After its review (r2): M9696 an exit by os._exit before Lines is closed — the help of an empty principal or
VM dropped from a pipe, exit 2 said by nothing.
Measured by tests/unit/test_orodruin_kill_steps.py."""
KILL = "infra/orodruin/kill.py"
BOUNDS = "infra/orodruin/kill_bounds.py"
CORE = "eregion_core/orodruin.py"
CHANNEL = "eregion_core/exercise_channel.py"
_T = "tests/unit/test_orodruin_kill_steps.py"

MUTANTS = [
    ("M9609", "orodruin-kill runs its steps without their budget: a step past it never fails by its own error "
     "(KIL3)", KILL,
     "        kill(**{name: budgeted(step) for name, step in present.items()},\n",
     "        kill(**{name: step for name, step in present.items()},\n"),
    ("M9610", "orodruin-kill's az waits its 120 s whatever its step has left: the step held past its budget "
     "(KIL3)", BOUNDS,
     "    wait = AZ_TIMEOUT_S if rest is None else min(AZ_TIMEOUT_S, rest)\n",
     "    wait = AZ_TIMEOUT_S\n"),
    ("M9611", "orodruin-kill notes no step's start: a ^C says neither the step it cut nor what is not done "
     "(KIL3)", CORE,
     "            started.append(name)\n",
     "            pass\n"),
    ("M9612", "orodruin-kill judges a role assignment id by its tail: a path of another shape passed to --ids "
     "(KIL3)", BOUNDS,
     "ASSIGNMENT_ID = re.compile(_SCOPE + r\"/providers/Microsoft\\.Authorization/roleAssignments\"\n",
     "ASSIGNMENT_ID = re.compile(r\"/\\S*/providers/Microsoft\\.Authorization/roleAssignments/[^/\\s]+\") or "
     "re.compile(_SCOPE + r\"/providers/Microsoft\\.Authorization/roleAssignments\"\n"),
    ("M9613", "orodruin-kill lets a nesting too deep out of az_fields: RecursionError, a 404 a failure (KIL3)",
     BOUNDS,
     "    except (ValueError, RecursionError):\n",
     "    except ValueError:\n"),
    ("M9614", "orodruin-kill reads an az error without its ERROR: line: a warning's code read as the error's "
     "(KIL3)", BOUNDS,
     "    first = _ERROR_LINE.search(text)\n",
     "    first = _ERROR_LINE.search(text) or re.compile(\"\").match(text)\n"),
    ("M9615", "orodruin-kill says the ranks refused without their listing: rank 1 of two subscriptions one rank "
     "(KIL3)", KILL,
     "            refused.append((\"the contract's subscription's listing\" if sub.lower() == contract else "
     "\"the VM's \"\n",
     "            refused.append((\"the listing\" if sub.lower() == contract else \"the \"\n"),
    ("M9616", "kill() says a failure by its exception's text: a secret printed (KIL3)", CORE,
     "            failures.append(f\"{name}: {said(e)}\" if said is not None else f\"{name}: "
     "{type(e).__name__}: {e}\")\n",
     "            failures.append(f\"{name}: {type(e).__name__}: {e}\")\n"),
    ("M9617", "the exercise channel says a refused blob by its name: a name its writer chose printed (KIL3)",
     CHANNEL,
     "    if _PLAIN_NAME.fullmatch(name) and not _ID_LIKE.search(name):\n",
     "    if True:\n"),
    ("M9618", "orodruin-kill prints the drill's lines unredacted: the subscription printed (KIL3)", KILL,
     "                                      say=quiet(lambda line: lines.out(redact(line, subs))))}\n",
     "                                      say=quiet(lambda line: lines.out(line)))}\n"),
    ("M9677", "orodruin-kill's ^C says only the steps not done: a step that failed before it never said (KIL3)",
     KILL,
     "        _said_so_far(lines, inflight, failures, subs)\n",
     "        pass\n"),
    ("M9678", "orodruin-kill says a Failed caught past its budget as the overrun alone: what is not done lost "
     "(KIL3)", BOUNDS,
     "                detail = cause(e) if isinstance(e, Failed) and not isinstance(e, Overrun) else \"\"\n",
     "                detail = \"\"\n"),
    ("M9679", "orodruin-kill's stderr waits for stdout without bound: a full pipe holds « kill INCOMPLETE » "
     "(KIL3)", BOUNDS,
     "                                           or self._queues[other][0][0] > seq, ORDER_WAIT_S):\n",
     "                                           or self._queues[other][0][0] > seq, None):\n"),
    ("M9680", "orodruin-kill marks no az stopped by a ^C: « the running az stopped » never said true (KIL3)",
     BOUNDS,
     "            e.az_stopped = True     # KIL3: the kill says « the running az stopped » only when one ran\n",
     "            pass\n"),
    ("M9696", "orodruin-kill exits by os._exit before its Lines is closed: the help dropped from a pipe (KIL3)",
     KILL,
     "    if _lines.closed and not _lines.drained:\n",
     "    if not _lines.drained:\n"),
]
TESTS = {
    "M9609": f"{_T} -k past_its_budget_fails",
    "M9610": f"{_T} -k waits_no_longer",
    "M9611": f"{_T} -k ctrl_c",
    "M9612": f"{_T} -k counter_example",
    "M9613": f"{_T} -k deeply_nested",
    "M9614": f"{_T} -k errors_form",
    "M9615": f"{_T} -k per_subscription",
    "M9616": f"{_T} -k never_prints_an_errors_text",
    "M9617": f"{_T} -k label",
    "M9618": f"{_T} -k drills_lines",
    "M9677": f"{_T} -k never_hides",
    "M9678": f"{_T} -k overrun",
    "M9679": f"{_T} -k full_stdout",
    "M9680": f"{_T} -k marks_it_stopped",
    "M9696": f"{_T} -k help_reaches",
}
