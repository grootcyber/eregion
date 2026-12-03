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
printed. Measured by tests/unit/test_orodruin_kill_bounds.py."""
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
     "        out, err = p.communicate(timeout=AZ_TIMEOUT_S)\n",
     "        out, err = p.communicate()\n"),
    ("M9433", "orodruin-kill copies an unexpected error's text: a secret printed (KIL2)", BOUNDS,
     "    return f\"{type(e).__name__} (its text not printed)\"\n",
     "    return f\"{type(e).__name__}: {e}\"\n"),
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
}
