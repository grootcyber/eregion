"""FS1e (#1599): the console and the bot never write on Azure — a gesture is a request of the signed queue, the
watch alone runs it; EREGION_ACTION_QUEUE=0 keeps no direct call, it refuses the gesture and says the way left,
the watch's CLI (docs/design/file-actions-signee.md §4.4, §14; docs/design/modele-de-menace.md §3.3).

The boundary (tests/unit/test_action_boundary.py, a static read of eregion_console/ and glorfindel/bot*.py):
M498 the console's Unblock calls the connector itself, the queue off — the direct call back; M499 the bot's
Revert runs its CLI again (``_run_cli`` with another argv than the restore's).

The queue off, refused (eregion_console/api.py, glorfindel/bot.py, eregion_core/action_queue.py): M500 the bot
draws a Revert the queue off; M504 a route of the console (the snapshot) deposits a request no watch reads; M505
the page takes the queue off for « the watch takes the console's gestures » (its write buttons alive); M506 a
Revert drawn before deposits the queue off; M507 the refusal no longer says the way left (the watch's CLI);
M508 the page greys its write buttons only the queue on (eregion_console/static/glorfindel.js).

What FS1e retires elsewhere, inverted: M501 the readiness says a service that still writes only the queue on
(the inverse of FS1d's M9991, retired); M502 the bot's 403 on another command than the restore says « turn the
queue back on » again (the inverse of FS1d's M9013, retired); M503 the row's Unblock deposits another verb than
``unblock_ip`` (in place of CON-K's M3465, retired); M509 a gesture of the queue no longer noted in runs/console,
the feed and the indicators blind (``_note_queued``, what the direct call noted before).

Correction 5: M866 a queue's line reaches the watch's terminal with its control characters (``Watch._say_queue``
without ``one_line``: an ESC, an OSC, a line break obeyed); M867 SID1's card clears the console and the bot again
(« they do not hold it »), though on Imladris the managed identity stays shared by the three containers."""
API = "eregion_console/api.py"
BOT = "glorfindel/bot.py"
AQ = "eregion_core/action_queue.py"
READINESS = "glorfindel/readiness.py"
GJS = "eregion_console/static/glorfindel.js"
LOOP = "glorfindel/watch/loop.py"
ORC = "glorfindel/providers/azure/own_run_command.py"

_BOUNDARY = "tests/unit/test_action_boundary.py"
_ASYNC = "tests/unit/test_action_queue_async.py"
_WATCH = "tests/unit/test_action_queue_watch.py"
_READERS = "tests/unit/test_reader_identities.py"

MUTANTS = [
    ("M498", "the console's Unblock calls the connector itself, the queue off: the direct call back (FS1e)", API,
     "    if not _queue_on():\n        return _queue_off()\n"
     "    return await _queued(\"unblock_ip\", block[\"resource_id\"], ip=block[\"ip\"], extra={\"ip\": block[\"ip\"]})\n",
     "    if not _queue_on():\n        from glorfindel.actions import AzureConnector\n"
     "        return AzureConnector(dry_run=False).unblock_ip(block[\"resource_id\"], block[\"ip\"])\n"
     "    return await _queued(\"unblock_ip\", block[\"resource_id\"], ip=block[\"ip\"], extra={\"ip\": block[\"ip\"]})\n"),
    ("M499", "the bot's Revert runs its CLI again, never the queue (FS1e)", BOT,
     "        asyncio.create_task(_execute_and_report(self.esc, self.cli_args, channel, None, interaction.message,\n"
     "                                                self.view, arun=lambda: _queue_revert(self.esc, user, channel)))\n",
     "        asyncio.create_task(_execute_and_report(self.esc, self.cli_args, channel, lambda: _run_cli(self.cli_args),\n"
     "                                                interaction.message, self.view))\n"),
    ("M500", "the bot draws a Revert with the queue off (FS1e)", BOT,
     "        if not action_queue.enabled():      # FS1e (#1599): the queue off, no Revert — the bot never runs one "
     "itself\n            return None\n",
     ""),
    ("M501", "a service that still writes said only with the queue on — the inverse of M9991 (FS1e)", READINESS,
     "    return pair if pair in READER_PAIRS else \"\"\n",
     "    from eregion_core.action_queue import enabled\n"
     "    return pair if pair in READER_PAIRS and enabled() else \"\"\n"),
    ("M502", "the bot's 403 on another command says « turn the queue back on » again — the inverse of M9013 (FS1e)",
     BOT,
     "    return \"\\n\" + RESTORE_403 if cli_args[:1] == [\"restore\"] else \"\"\n",
     "    return \"\\n\" + RESTORE_403 if cli_args[:1] == [\"restore\"] else (\"\\nPermission denied (Azure 403): turn \"\n"
     "        \"the queue back on (EREGION_ACTION_QUEUE empty or 1).\")\n"),
    ("M503", "the row's Unblock deposits another verb than unblock_ip (FS1e, for CON-K's M3465)", API,
     "    return await _queued(\"unblock_ip\", block[\"resource_id\"], ip=block[\"ip\"],",
     "    return await _queued(\"reset\", block[\"resource_id\"], ip=block[\"ip\"],"),
    ("M504", "the snapshot route deposits with the queue off, a request no watch reads (FS1e)", API,
     "    if not _queue_on():\n        return _queue_off()\n    return await _queued(\"snapshot\",",
     "    return await _queued(\"snapshot\","),
    ("M505", "the page takes the queue off for a watch that takes the gestures: its writes alive (FS1e)", API,
     "        return {\"on\": False, \"ok\": False, \"why\": QUEUE_OFF_WHY}\n",
     "        return {\"on\": False, \"ok\": True, \"why\": QUEUE_OFF_WHY}\n"),
    ("M506", "a Revert drawn before deposits with the queue off (FS1e)", BOT,
     "    if not aq.enabled():\n        return {\"error\": aq.QUEUE_OFF}\n",
     ""),
    ("M507", "the queue off refused without the way left, the watch's CLI (FS1e)", AQ,
     "                 \"run it with the watch's CLI on its host (docker compose exec watch glorfindel …), or "
     "turn the \"\n",
     "                 \"turn the \"\n"),
    ("M508", "the page greys its write buttons only with the queue on (FS1e)", GJS,
     "  if (q && !q.ok && action !== 'confirmRestore')",
     "  if (q && q.on && !q.ok && action !== 'confirmRestore')"),
    ("M509", "a gesture of the queue no longer noted in runs/console: the feed and the indicators blind (FS1e)", API,
     "    if receipt.get(\"state\") not in (\"done\", \"failed\") or receipt.get(\"verb\") in (\"snapshot\", "
     "\"config_request\",\n                                                                                "
     "\"state_request\"):\n        return\n",            # re-anchored by FS1i (#1770): its own kind, never noted
     "    return\n"),
    ("M866", "a queue's line reaches the watch's terminal with its control characters, obeyed (FS1e)", LOOP,
     "            self.console.print(f\"[cyan]{_esc_markup(_one_line(text))}[/cyan]\")\n",
     "            self.console.print(f\"[cyan]{_esc_markup(text)}[/cyan]\")\n"),
    ("M867", "SID1's card clears the console and the bot, though Imladris' identity stays shared (FS1e)", ORC,
     "            \"qui est en cause : l'hôte de Glorfindel l'est peut-être. Sur Imladris, cette identité reste \"\n"
     "            \"partagée par la watch, la console et le bot tant qu'elle n'est pas séparée : la commande \"\n"
     "            \"vient de la watch, ou d'un conteneur de l'hôte compromis (la console, le bot). \"\n",
     "            \"qui est en cause : l'hôte de Glorfindel l'est peut-être (son identité est celle de la watch ; \"\n"
     "            \"la console et le bot ne la tiennent pas). \"\n"),
]
# Each mutant's tests — no method call: the night's guard reads this file (scripts/night_guard.py).
TESTS = {
    "M498": f"{_BOUNDARY}",
    "M499": f"{_BOUNDARY}",
    "M500": f"{_WATCH} -k queue_off",
    "M501": f"{_READERS} -k queue_off",
    "M502": f"{_READERS} -k 403",
    "M503": "tests/unit/test_console_blocks.py -k unblock",
    "M504": f"{_ASYNC} -k queue_off",
    "M505": f"{_ASYNC} -k page_state",
    "M506": f"{_WATCH} -k queue_off",
    "M507": f"{_ASYNC} -k way_left",
    "M508": f"{_ASYNC} -k greys",
    "M509": f"{_ASYNC} -k noted",
    "M866": "tests/unit/test_watch_loop.py -k queue_line",
    "M867": "tests/unit/test_own_run_command.py -k outside_an_isolation",
}
