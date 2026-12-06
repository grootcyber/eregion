"""FS1f (#1600): the watch alone writes the mode — the console asks it through the signed queue whatever CFG5's flag,
mounts glorfindel-config.yaml read-only, and writes no readiness: the reserves the operator accepted travel in the
signed request, the watch notes them once the mode written (docs/design/file-actions-signee.md §14,
docs/design/configuration-console.md §4.2.5).

The watch (glorfindel/config_requests.py, eregion_core/action_queue.py): M1443 the mode taken behind CFG5's flag
alone — without it, every mode the console asks refused; M1444 the reserves acknowledged under another VM's
resource id taken (its leaf not checked); M1445 the watch takes the console's verdict (no check of its own after
the activation); M1446 back to human_only, the reserves kept — a later activation not shown them again.

The console (eregion_console/config_routes.py): M1447 the queue off, the mode deposited for no watch (FS1e's
refusal lost on the mode's routes); M1448 the activation's request without the reserves accepted — the VM held in
human_only for ever, the readiness never noted.

Compose's defaults (the watch rw, the console ro) are measured by CFG5's M8546 and M8583, re-anchored by FS1f."""
AQ = "eregion_core/action_queue.py"
REQ = "glorfindel/config_requests.py"
ROUTES = "eregion_console/config_routes.py"

_CONFIG = "tests/unit/test_config_queue.py"

MUTANTS = [
    ("M1443", "the mode taken from the queue behind CFG5's flag alone: without it, every mode the console asks "
              "refused (FS1f)", AQ,
     "    return enabled(env) and (op in MODE_OPS or config_queue_enabled(env))\n",
     "    return config_queue_enabled(env)\n"),
    ("M1444", "the reserves acknowledged under another VM's resource id taken: its leaf not checked (FS1f)", REQ,
     "                or rid.rstrip(\"/\").rsplit(\"/\", 1)[-1].lower() != vm.lower()):\n",
     "                or False):\n"),
    ("M1445", "the watch keeps the verdict it had before the activation, never checks the VM again itself (FS1f)",
     REQ, "            readiness.check_again(ref)                # the watch's own verdict, never the console's\n", ""),
    ("M1446", "back to human_only, the reserves acknowledged kept: a later activation never shows them again (FS1f)",
     REQ, "            readiness.revoke(vm)                      # a later activation shows the reserves again\n", ""),
    ("M1447", "the queue off, the console deposits the mode for no watch: FS1e's refusal lost on the mode (FS1f)",
     ROUTES, "    if not _queue_on():\n        return api._queue_off()\n", ""),
    ("M1448", "the activation asked without the reserves accepted: the readiness never noted by the watch (FS1f)",
     ROUTES, "                                  \"acknowledged\": {\"resource_id\": rid, \"codes\": codes}},\n",
     "                                  },\n"),
]

TESTS = {
    "M1443": f"{_CONFIG} -k mode_alone",
    "M1444": f"{_CONFIG} -k acknowledged_are_checked",
    "M1445": f"{_CONFIG} -k carries_the_reserves",
    "M1446": f"{_CONFIG} -k carries_the_reserves",
    "M1447": f"{_CONFIG} -k asks_the_mode_through",
    "M1448": f"{_CONFIG} -k carries_the_reserves",
}
