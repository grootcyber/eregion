"""KIL2 (#1560): what orodruin-kill prints is bounded, its `az` is timed, its listings end
(infra/orodruin/kill.py, infra/orodruin/kill_bounds.py). One mutant per guard, each putting back what the
cross reviews of KIL1 found (XR-KIL1 4 and 7, XR-KIL1b 1 to 3) or an `az` without a time:

M9424 a next page with a fragment followed — the page read again, never sent as named; M9425 a page known by
its raw text — one page under another form read again, a loop held by the fake; M9426 a listing without end
read without end; M9427 an execution without a status to read skipped — its experiment, ended on the rest,
not cancelled, the step done; M9428 an `az` error copying its stderr — a third-party subscription, a tenant,
an object id, a secret printed; M9429 a listing's name printed as given — an object id in the lines in
flight; M9430 a command line printed as given — a next page's token and role assignment ids; M9431 a line in
flight not written stopping the loop — the next experiment's cancel never sent; M9432 an `az` without a
time — the kill held by one that does not answer; M9433 an unexpected error's text copied — a secret
printed.

After the review (KIL2 r1): M9442 an `az rest` error's code not read — azure-cli writes it in a JSON body,
an AuthorizationFailed said as no code; M9443 the drill's scheduled start gone read as a failure — the kill
INCOMPLETE where it is « no scheduled start »; M9444 a window's fields printed as the channel gives them —
escapes and false lines printed; M9445 a line not written holding the next `az` — the deallocation never
sent.

After the second review (KIL2 r2): M9449 an `az rest` error's code read in its message — a 403 that
writes « (ResourceNotFound) » said so; M9450 not_found without its HTTP branch — a resource group gone a
failure; M9451 not_found without its typed branch — a typed ResourceNotFound a failure; M9452 the POST
/disable's 404 a failure — the kill INCOMPLETE on a Logic App gone since its read; M9453 a role assignment
id unchecked — an option of the answer passed to `--ids` and printed. Measured by
tests/unit/test_orodruin_kill_bounds.py."""
KILL = "infra/orodruin/kill.py"
BOUNDS = "infra/orodruin/kill_bounds.py"
_T = "tests/unit/test_orodruin_kill_bounds.py"

MUTANTS = [
    ("M9424", "orodruin-kill follows a next page with a fragment: the page read again, never the one named "
     "(KIL2)", KILL,
     "            if \"#\" in url:      # KIL2: a fragment is never sent; the page it names is not the one read\n",
     "            if False:\n"),
    ("M9425", "orodruin-kill knows a page read by its raw text: one page under another form read again, a "
     "loop (KIL2)", KILL,
     "            key = page_key(url)     # KIL2: one page under another form (case, order, quoting) is one page\n",
     "            key = url\n"),
    ("M9426", "orodruin-kill reads a listing without end without end: the next steps held (KIL2)", KILL,
     "            if len(read) >= MAX_PAGES:\n",
     "            if False:\n"),
    ("M9427", "orodruin-kill skips an execution without a status to read: its experiment not cancelled, the "
     "step done (KIL2)", KILL,
     "                    illegible += 1\n",
     "                    pass\n"),
    ("M9428", "orodruin-kill copies an `az` error's stderr: a third-party subscription, a tenant, an object id, "
     "a secret printed (KIL2)", BOUNDS,
     "        super().__init__(self._said())\n",
     "        super().__init__(f\"{self._said()} {(stderr or '').strip()[-300:]}\")\n"),
    ("M9429", "orodruin-kill prints a listing's name as given: an object id in the lines in flight (KIL2)",
     BOUNDS,
     "    if isinstance(name, str) and NAME.fullmatch(name) and not _GUID.search(name) and not _RUN.search(name):\n",
     "    if isinstance(name, str):\n"),
    ("M9430", "orodruin-kill prints its command lines as given: a next page's token and role assignment ids "
     "(KIL2)", BOUNDS,
     "    line = (\"[dry-run] az \" if dry_run else \"az \") + \" \".join(out)\n",
     "    line = (\"[dry-run] az \" if dry_run else \"az \") + \" \".join(args)\n"),
    ("M9431", "orodruin-kill stops its loop on a line in flight it cannot write: the next experiment's cancel "
     "never sent (KIL2)", KILL,
     "            except Exception:\n                unsaid.append(name)\n",
     "            except ():\n                unsaid.append(name)\n"),
    ("M9432", "orodruin-kill's `az` has no time: one that does not answer holds the kill (KIL2)", BOUNDS,
     "        out, err = p.communicate(timeout=wait)\n",
     "        out, err = p.communicate()\n"),
    ("M9433", "orodruin-kill copies an unexpected error's text: a secret printed (KIL2)", BOUNDS,
     "    return f\"{type(e).__name__} (its text not printed)\"\n",
     "    return f\"{type(e).__name__}: {e}\"\n"),
    ("M9442", "orodruin-kill reads no `az rest` error's code: an AuthorizationFailed said as no code (KIL2 r1)",
     BOUNDS,
     "        return _outer_code(text[rest.end():]), reason, None\n",
     "        return None, reason, None\n"),
    ("M9443", "the drill's scheduled start gone (a 404 of `az rest`) is a failure of the kill: INCOMPLETE "
     "(KIL2 r1)", "infra/orodruin/drill_ops.py",
     "        if not_found(e):\n",
     "        if False:\n"),
    ("M9444", "orodruin-kill prints a window's fields as the channel gives them: escapes and false lines "
     "printed (KIL2 r1)", BOUNDS,
     "    return (shown(window.get(\"run_id\"), \"a window\"), shown(window.get(\"injector\"), \"an injector\"),\n"
     "            text_shown(window.get(\"experiment\"), \"an experiment\"))\n",
     "    return (window.get(\"run_id\"), window.get(\"injector\"), window.get(\"experiment\"))\n"),
    ("M9445", "a line orodruin-kill cannot write holds its next `az`: the deallocation never sent (KIL2 r1)",
     KILL,
     "    run, say = run or az, quiet(say)     # KIL2 r1: a line not written never holds the next `az`\n",
     "    run = run or az\n"),
    ("M9449", "orodruin-kill reads an `az rest` error's code in its message: a 403 that writes « (ResourceNotFound) » "
     "said ResourceNotFound (KIL2 r2)", BOUNDS,
     "        return _outer_code(text[rest.end():]), reason, None\n",
     "        return next((c for c in _CODE.findall(text) if c in AZURE_CODES), None), reason, None\n"),
    ("M9450", "not_found reads no HTTP reason: the drill's resource group gone (a 404 of `az rest`) is a failure "
     "of the kill (KIL2 r2)", BOUNDS,
     "    if reason is not None:\n        return reason == \"Not Found\"\n",
     "    if False:\n        return reason == \"Not Found\"\n"),
    ("M9451", "not_found reads no typed command's prefix: its ResourceNotFound is a failure of the kill (KIL2 r2)",
     BOUNDS,
     "    return getattr(e, \"head_code\", None) in NOT_FOUND_CODES\n",
     "    return False\n"),
    ("M9452", "the drill's Logic App gone between its read and the POST /disable: the kill INCOMPLETE (KIL2 r2)",
     "infra/orodruin/drill_ops.py",
     "            if not not_found(e):\n",
     "            if True:\n"),
    ("M9453", "orodruin-kill passes a role assignment's id to `--ids` unchecked: an option of the answer passed "
     "and printed (KIL2 r2)", BOUNDS,
     "        if isinstance(i, str) and ASSIGNMENT_ID.fullmatch(i):\n",
     "        if isinstance(i, str):\n"),
]
TESTS = {
    "M9424": f"{_T} -k fragment",
    "M9425": f"{_T} -k another_form",
    "M9426": f"{_T} -k without_end",
    "M9427": f"{_T} -k before_the_cancel",
    "M9428": f"{_T} -k az_error_carries",
    "M9429": f"{_T} -k names_targets_and_statuses",
    "M9430": f"{_T} -k next_link_and_role",
    "M9431": f"{_T} -k never_stops_a_cancel",
    "M9432": f"{_T} -k az_that_does_not_answer",
    "M9433": f"{_T} -k unexpected_error",
    "M9442": f"{_T} -k az_rest_error",
    "M9443": f"{_T} -k drill_start_gone",
    "M9444": f"{_T} -k hostile_windows",
    "M9445": f"{_T} -k closed_stdout_holds_no_az_of_the_kill",
    "M9449": f"{_T} -k decided_by_the_errors_form",
    "M9450": f"{_T} -k resource_group_gone",
    "M9451": f"{_T} -k typed_commands_not_found",
    "M9452": f"{_T} -k gone_before_its_disable",
    "M9453": f"{_T} -k assignment_id_that_is_not_one",
}
