"""ISO23d (#1874, the cross-review of ISO23c): `reset --from-azure` refuses a plan that reads the VM deleted once
its sweep reads it (a VM created again under the id, lifted without probation); `vm_gone` answers « can't tell »
for an id that is no standalone VM's, before any read, and takes the trailing slash off — the CLI and the queue
lift `…/web/` as web; the queue's reset says the rules it took off; the bot masks a rule left before cutting it.
M5605 (the sweep's check deaf to a plan « deleted »), M5606 (`vm_gone` reading any id's last segment), M5607 (the
queue's lift of `…/web/` under that id), M5608 (`taken_off` off the queue's reset receipt), M5609 (the bot's cut
of a rule left before its mask), M5610 (the CLI's lift of `…/web/` under that id); the review r1: M5611 (the
queue's reset of `…/web/` under that id), M5612 (`taken_off` off the queue's partial reset receipt)."""
_X = "tests/unit/test_gone_vm_crossreview.py"
_R = "tests/unit/test_gone_vm_recreated.py"
_C = "tests/unit/test_lift_receipt_console.py"

MUTANTS = [
    ("M5605", "`reset --from-azure` lifting on a plan that reads the VM deleted while its sweep reads it: a VM "
              "created again under the id, lifted without probation (ISO23d, B1)", "glorfindel/human_lift.py",
     "    if lift.get(\"restore\") == \"gone\":\n",
     "    if False:\n"),
    ("M5606", "`vm_gone` reading the last segment of any id as a VM's name: a NIC's id, an id without its leading "
              "slash, `…/web/` said « deleted » — a VM there lifted without probation (ISO23d, B2)",
     "glorfindel/providers/azure/connector.py",
     "AzureConnector.vm_gone = _a_vm_id_or_unknown(AzureConnector.vm_gone)",
     "AzureConnector.vm_gone = AzureConnector.vm_gone"),
    ("M5607", "the queue's release of `…/web/` keeps the slash: its probation kept under another id, its ports "
              "read on « virtualMachines/ » (unreadable: left open, accepted) (ISO23d, B2)",
     "glorfindel/queue_watch.py",
     "    return dataclasses.replace(req, resource_id=rid[:-1]) if rid.startswith(\"/\") and rid.endswith(\"/\") "
     "else req\n",
     "    return req\n"),
    ("M5608", "the queue's reset of a deleted VM silent on the rules its release took off (`taken_off`), as "
              "before (ISO23d, B4)", "glorfindel/queue_watch.py",
     ", **({\"taken_off\": taken} if taken else {})}\n",
     "}\n"),
    ("M5609", "the bot cuts a rule left at 400 characters before masking it: a subscription's id cut in its "
              "middle no longer read, its first characters shown (ISO23d, P1)", "glorfindel/bot.py",
     "masking.cut(s, 400)",
     "s[:400]"),
    ("M5610", "the CLI's `glorfindel release …/web/ --yes` keeps the slash: its probation kept under another id, "
              "its ports read on « virtualMachines/ » (ISO23d, B2)", "glorfindel/cli.py",
     "        return text[:-1] if text.startswith(\"/\") and text.endswith(\"/\") else arg\n",
     "        return arg\n"),
    ("M5611", "the queue's reset of `…/web/` keeps the slash: its state not found under that id, « clean, nothing "
              "to reset » while the isolation stays on Azure, no probation (ISO23d, the review r1, finding 1)",
     "glorfindel/queue_watch.py",
     "        req = _one_slash_off(req)            # ISO23d (B2): a reset lifts too\n",
     "        pass\n"),
    ("M5612", "the queue's partial reset of a deleted VM silent on the rules its release took off (`taken_off`) "
              "and on its plan (ISO23d, the review r1, finding 4)", "glorfindel/queue_watch.py",
     "            return \"failed\", {\"status\": \"partial\", \"failed\": leftovers, **said}, \\\n",
     "            return \"failed\", {\"status\": \"partial\", \"failed\": leftovers}, \\\n"),
]

TESTS = {"M5605": f"{_X} {_R} -k plan_read_deleted",
         "M5606": f"{_X} -k vm_gone",
         "M5607": f"{_X} -k queue_release_of_a_vm_there_given_a_trailing_slash",
         "M5608": f"{_X} {_C} -k took_off",
         "M5609": f"{_X} -k bots_line",
         "M5610": f"{_X} -k cli_release_of_a_vm_there_given_a_trailing_slash",
         "M5611": f"{_X} -k queue_reset_of_a_vm_there_given_a_trailing_slash",
         "M5612": f"{_X} -k queue_reset_left_partial"}
